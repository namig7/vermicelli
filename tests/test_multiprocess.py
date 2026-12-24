"""Behaviour that matters when gunicorn runs several worker processes of one installation."""
import multiprocessing
import os
import time

import test_url  # first: it points the app at the test database

import core
from main import app

client = test_url.client


def test_initial_setup_keeps_an_existing_secret_key(monkeypatch):
    monkeypatch.setenv('SECRET_KEY', 'shared-by-every-worker')
    values = core.generated_setup_env_values({'DB_ENGINE': 'sqlite', 'DB': 'verdb'})
    assert values['SECRET_KEY'] == 'shared-by-every-worker'


def test_initial_setup_makes_a_key_when_there_is_none(monkeypatch):
    monkeypatch.delenv('SECRET_KEY', raising=False)
    values = core.generated_setup_env_values({'DB_ENGINE': 'sqlite', 'DB': 'verdb'})
    assert len(values['SECRET_KEY']) > 40


def test_read_setup_env_needs_the_setup_stamp(tmp_path):
    env = tmp_path / '.env'
    env.write_text('SECRET_KEY=abc\nDB=verdb\nGITHUB_TOKEN=x\n')
    assert core.read_setup_env(env) == {}
    env.write_text('SECRET_KEY=abc\nDB=verdb\nGITHUB_TOKEN=x\nVERMICELLI_SETUP_AT=20261212T010000Z\n')
    assert core.read_setup_env(env) == {'SECRET_KEY': 'abc', 'DB': 'verdb', 'VERMICELLI_SETUP_AT': '20261212T010000Z'}


def test_other_workers_pick_up_what_setup_wrote(tmp_path, monkeypatch):
    """Setup ran in another worker: this one applies the new key on its next request."""
    env = tmp_path / '.env'
    env.write_text('SECRET_KEY=old\n')
    monkeypatch.setattr(core, 'ENV_PATH', env)
    monkeypatch.setattr(core, '_ENV_FILE_MTIME', None)
    monkeypatch.setattr(core, '_APPLIED_SETUP_STAMP', '')
    monkeypatch.setattr(app, 'secret_key', 'old')
    monkeypatch.setitem(app.config, 'ALLOW_SETUP_CONFIG_SYNC', True)

    assert core.sync_setup_config() is False  # no setup stamp yet
    env.write_text('SECRET_KEY=from-setup\nVERMICELLI_SETUP_AT=20261212T010000Z\n')
    os.utime(env, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
    assert core.sync_setup_config() is True
    assert app.secret_key == 'from-setup'
    os.utime(env, ns=(time.time_ns() + 2 * 10**9, time.time_ns() + 2 * 10**9))
    assert core.sync_setup_config() is False  # the same setup is applied once


def test_unwritable_data_paths_names_what_cannot_be_written(tmp_path, monkeypatch):
    locked = tmp_path / 'instance'
    locked.mkdir()
    monkeypatch.setattr(app, 'instance_path', str(locked))
    monkeypatch.setitem(app.config, 'SQLALCHEMY_DATABASE_URI', 'sqlite:///verdb.db')
    assert core.unwritable_data_paths() == []
    locked.chmod(0o500)
    try:
        if os.access(locked, os.W_OK):  # running as root: permissions do not apply
            return
        assert str(locked) in core.unwritable_data_paths()
    finally:
        locked.chmod(0o700)


def _hold_lock(instance_path, name, ready, release):
    app.instance_path = instance_path
    with core.interprocess_lock(name):
        ready.set()
        release.wait(10)


def test_interprocess_lock_is_shared_between_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(app, 'instance_path', str(tmp_path))
    context = multiprocessing.get_context('fork')
    ready, release = context.Event(), context.Event()
    other = context.Process(target=_hold_lock, args=(str(tmp_path), 'migrations', ready, release))
    other.start()
    try:
        assert ready.wait(10)
        with core.interprocess_lock('migrations', blocking=False) as held:
            assert held is False
    finally:
        release.set()
        other.join(10)
    with core.interprocess_lock('migrations', blocking=False) as held:
        assert held is True


def _scheduler_owner(instance_path, result):
    app.instance_path = instance_path
    core._scheduler_lock_handle = None
    result.put(core.holds_scheduler_lock())
    time.sleep(1)


def test_only_one_process_runs_the_scheduled_checks(tmp_path):
    context = multiprocessing.get_context('fork')
    result = context.Queue()
    workers = [context.Process(target=_scheduler_owner, args=(str(tmp_path), result)) for _ in range(3)]
    for worker in workers:
        worker.start()
    answers = sorted(result.get(timeout=10) for _ in workers)
    for worker in workers:
        worker.join(10)
    assert answers == [False, False, True]


def test_a_database_in_a_folder_is_relative_to_the_app(monkeypatch, tmp_path):
    monkeypatch.setattr(core, 'BASE_DIR', tmp_path)
    monkeypatch.setattr(app, 'instance_path', str(tmp_path / 'instance'))
    assert core.sqlite_uri('verdb') == 'sqlite:///verdb.db'
    assert core.sqlite_uri('/srv/verdb') == 'sqlite:////srv/verdb.db'
    assert core.sqlite_uri('data/verdb') == f'sqlite:///{tmp_path}/data/verdb.db'
    assert (tmp_path / 'data').is_dir()
    # a database that already works from instance/ stays where it is
    (tmp_path / 'instance' / 'old').mkdir(parents=True)
    (tmp_path / 'instance' / 'old' / 'verdb.db').touch()
    assert core.sqlite_uri('old/verdb') == 'sqlite:///old/verdb.db'
