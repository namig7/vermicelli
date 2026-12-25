"""Repository data: which server a link belongs to, where tokens go, branches and builds of each platform."""
import io
import json
from datetime import timedelta
from email.message import Message
from urllib.error import HTTPError
from urllib.request import Request

import pytest

import test_url  # first: it points the app at the test database
import core
import repositories
from test_release_insights import make_app

client = test_url.client

SHA = 'a' * 40
OTHER = 'b' * 40


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for provider in ('GITHUB', 'GITLAB', 'GITEA', 'BITBUCKET'):
        monkeypatch.delenv(f'{provider}_TOKEN', raising=False)
        monkeypatch.delenv(f'{provider}_URL', raising=False)
    monkeypatch.delenv('VERMICELLI_REPOSITORY_SYNC', raising=False)


class FakeServer:
    """Answers by URL without the query string; anything else is a 404. Remembers every request."""

    def __init__(self, answers):
        self.answers = answers
        self.requests = []

    def open(self, request, timeout=None):
        self.requests.append(request)
        answer = self.answers.get(request.full_url.split('?')[0], 404)
        if isinstance(answer, int):
            headers = Message()
            if answer == 429:
                answer = 403
                headers['X-RateLimit-Remaining'] = '0'
            raise HTTPError(request.full_url, answer, 'refused', headers, None)
        return io.BytesIO(json.dumps(answer).encode())

    def asked(self, part):
        return [request.full_url for request in self.requests if part in request.full_url]


def serve(monkeypatch, answers):
    server = FakeServer(answers)
    monkeypatch.setattr(repositories, '_opener', server)
    return server


def github(check_runs=(), statuses=None, branches=(('main', SHA),)):
    base = 'https://api.github.com/repos/acme/shop'
    answers = {
        base: {'default_branch': 'main'},
        f'{base}/branches': [{'name': name, 'commit': {'sha': sha}, 'protected': False} for name, sha in branches],
    }
    for _, sha in branches:
        answers[f'{base}/commits/{sha}'] = {'commit': {'message': 'Add cart', 'committer': {'date': '2026-12-01T10:00:00Z'}}}
        answers[f'{base}/commits/{sha}/check-runs'] = {'check_runs': list(check_runs)}
        answers[f'{base}/commits/{sha}/status'] = statuses or {'state': 'pending', 'total_count': 0}
    return answers


def run(name, conclusion, started='2026-12-01T10:00:00Z', status='completed'):
    return {'name': name, 'app': {'id': 1}, 'status': status, 'conclusion': conclusion, 'started_at': started}


# --- Servers and tokens ----------------------------------------------------------------------------
@pytest.mark.parametrize('link, provider, api, path', [
    ('https://github.com/acme/shop.git', 'github', 'https://api.github.com', 'acme/shop'),
    ('https://www.github.com/acme/shop/tree/main', 'github', 'https://api.github.com', 'acme/shop'),
    ('https://gitlab.com/group/sub/shop/-/tree/main', 'gitlab', 'https://gitlab.com/api/v4', 'group/sub/shop'),
    ('https://bitbucket.org/acme/shop/src/main/', 'bitbucket', 'https://api.bitbucket.org/2.0', 'acme/shop'),
    ('https://gitlab.acme.test/team/shop', 'gitlab', 'https://gitlab.acme.test/api/v4', 'team/shop'),
])
def test_links_are_matched_to_their_platform(link, provider, api, path):
    found = repositories.repository_candidates(link)
    assert [(item.provider, item.api, item.path) for item in found] == [(provider, api, path)]


@pytest.mark.parametrize('link', ['', 'ftp://github.com/a/b', 'https://github.com/acme', 'https://github.com/../x', 'https://git.test:port/a/b', 'not a link'])
def test_links_that_are_no_repository(link):
    assert repositories.repository_candidates(link) == []
    with pytest.raises(repositories.RepositoryError):
        repositories.fetch_branches(link)


@pytest.mark.parametrize('link', [
    'https://gitlab.evil.test/a/b', 'https://gitlab.com.evil.test/a/b', 'https://gitlab.com@evil.test/a/b',
    'https://evil.test/gitlab.com/b', 'https://git.acme.test.evil.test/a/b', 'https://git.acme.test:8443/a/b',
    'https://github.com.evil.test/a/b', 'https://bitbucket.org.evil.test/a/b',
])
def test_a_token_never_goes_to_a_server_it_was_not_given_for(link, monkeypatch):
    for provider in ('GITHUB', 'GITLAB', 'GITEA', 'BITBUCKET'):
        monkeypatch.setenv(f'{provider}_TOKEN', 'secret-token')
    monkeypatch.setenv('GITEA_URL', 'https://git.acme.test')
    server = serve(monkeypatch, {})
    with pytest.raises(repositories.RepositoryError):
        repositories.fetch_branches(link)
    assert server.requests
    for request in server.requests:
        assert 'secret-token' not in str(request.header_items())


@pytest.mark.parametrize('provider, address, link, api', [
    ('GITLAB', 'https://code.acme.test/', 'http://code.acme.test/team/shop', 'https://code.acme.test/api/v4'),
    ('GITEA', 'https://acme.test/git', 'https://acme.test/git/team/shop', 'https://acme.test/git/api/v1'),
    ('GITHUB', 'https://ghe.acme.test', 'https://ghe.acme.test/team/shop', 'https://ghe.acme.test/api/v3'),
])
def test_a_configured_server_gets_its_token_at_the_configured_address(provider, address, link, api, monkeypatch):
    monkeypatch.setenv(f'{provider}_URL', address)
    monkeypatch.setenv(f'{provider}_TOKEN', 'secret-token')
    found = repositories.repository_candidates(link)
    assert [(item.provider, item.api, item.path, item.token) for item in found] == [(provider.lower(), api, 'team/shop', 'secret-token')]


def test_a_token_for_an_own_gitlab_is_not_sent_to_gitlab_com(monkeypatch):
    monkeypatch.setenv('GITLAB_URL', 'https://code.acme.test')
    monkeypatch.setenv('GITLAB_TOKEN', 'secret-token')
    assert [item.token for item in repositories.repository_candidates('https://gitlab.com/a/b')] == ['']


def test_a_redirect_to_another_server_drops_the_token():
    handler = repositories._TokenSafeRedirects()
    for header in ('PRIVATE-TOKEN', 'Authorization'):
        request = Request('https://gitlab.com/api/v4/x', headers={header: 'secret-token', 'Accept': 'application/json'})
        same = handler.redirect_request(request, None, 302, 'Found', Message(), 'https://gitlab.com/api/v4/y')
        other = handler.redirect_request(request, None, 302, 'Found', Message(), 'https://evil.test/y')
        downgrade = handler.redirect_request(request, None, 302, 'Found', Message(), 'http://gitlab.com/api/v4/y')
        assert 'secret-token' in str(same.header_items())
        assert 'secret-token' not in str(other.header_items())
        assert 'secret-token' not in str(downgrade.header_items())


# --- Builds ----------------------------------------------------------------------------------------
@pytest.mark.parametrize('check_runs, statuses, expected', [
    ([], None, 'none'),
    ([run('test', 'success'), run('lint', 'skipped')], None, 'success'),
    ([run('test', 'failure'), run('lint', None, status='in_progress')], None, 'failure'),
    ([run('test', 'success'), run('lint', None, status='queued')], None, 'pending'),
    ([run('nightly', 'failure', '2026-12-01T01:00:00Z'), run('nightly', 'success', '2026-12-02T01:00:00Z')], None, 'success'),
    ([run('test', 'success')], {'state': 'failure', 'total_count': 1}, 'failure'),
    ([], {'state': 'success', 'total_count': 2}, 'success'),
])
def test_github_build_comes_from_checks_and_statuses(check_runs, statuses, expected, monkeypatch):
    serve(monkeypatch, github(check_runs, statuses))
    branch, = repositories.fetch_branches('https://github.com/acme/shop')
    assert branch['build_status'] == expected
    assert (branch['branch_status'], branch['commit_note']) == ('default', 'Add cart')
    assert branch['branch_url'] == 'https://github.com/acme/shop/tree/main'


def test_gitlab_branches_and_pipeline(monkeypatch):
    base = 'https://gitlab.com/api/v4/projects/team%2Fshop/repository'
    serve(monkeypatch, {
        f'{base}/branches': [{'name': 'feature/x', 'commit': {'id': OTHER, 'message': 'Try', 'committed_date': '2026-12-02T12:00:00+02:00'}},
                             {'name': 'main', 'default': True, 'commit': {'id': SHA, 'message': 'Ship', 'committed_date': '2026-12-01T12:00:00Z'}}],
        f'{base}/commits/{SHA}': {'last_pipeline': {'status': 'failed'}},
        f'{base}/commits/{OTHER}': {'last_pipeline': None, 'status': None},
    })
    main, feature = repositories.fetch_branches('https://gitlab.com/team/shop')
    assert (main['branch_name'], main['build_status'], main['is_default']) == ('main', 'failure', True)
    assert (feature['build_status'], feature['last_commit_at'].hour) == ('none', 10)
    assert feature['branch_url'] == 'https://gitlab.com/team/shop/-/tree/feature/x'


def test_bitbucket_branches_and_statuses(monkeypatch):
    monkeypatch.setenv('BITBUCKET_TOKEN', 'secret-token')
    base = 'https://api.bitbucket.org/2.0/repositories/acme/shop'
    server = serve(monkeypatch, {
        base: {'mainbranch': {'name': 'main'}},
        f'{base}/refs/branches': {'values': [{'name': 'main', 'target': {'hash': SHA, 'message': 'Ship', 'date': '2026-12-01T12:00:00+00:00'}}]},
        f'{base}/commit/{SHA}/statuses': {'values': [{'state': 'SUCCESSFUL'}, {'state': 'INPROGRESS'}]},
    })
    branch, = repositories.fetch_branches('https://bitbucket.org/acme/shop')
    assert (branch['provider'], branch['is_default'], branch['build_status']) == ('bitbucket', True, 'pending')
    assert branch['branch_url'] == 'https://bitbucket.org/acme/shop/branch/main'
    assert all(request.get_header('Authorization') == 'Bearer secret-token' for request in server.requests)


def test_gitea_branches_and_status(monkeypatch):
    base = 'https://git.acme.test/api/v1/repos/team/shop'
    serve(monkeypatch, {
        base: {'default_branch': 'main'},
        f'{base}/branches': [{'name': 'main', 'commit': {'id': SHA, 'message': 'Ship', 'timestamp': '2026-12-01T12:00:00Z'}}],
        f'{base}/commits/{SHA}/status': {'state': 'success', 'total_count': 2},
    })
    branch, = repositories.fetch_branches('https://git.acme.test/team/shop')
    assert (branch['provider'], branch['build_status']) == ('gitea', 'success')


def test_an_unknown_server_is_also_tried_as_gitlab(monkeypatch):
    base = 'https://code.acme.test/api/v4/projects/team%2Fshop/repository'
    serve(monkeypatch, {
        f'{base}/branches': [{'name': 'main', 'default': True, 'commit': {'id': SHA, 'committed_date': '2026-12-01T12:00:00Z'}}],
        f'{base}/commits/{SHA}': {'last_pipeline': {'status': 'success'}},
    })
    branch, = repositories.fetch_branches('https://code.acme.test/team/shop')
    assert (branch['provider'], branch['build_status']) == ('gitlab', 'success')


# --- Few requests ------------------------------------------------------------------------------------
def test_settled_commits_are_not_read_again(monkeypatch):
    server = serve(monkeypatch, github([run('test', 'success')], branches=(('main', SHA), ('old', OTHER))))
    first = repositories.fetch_branches('https://github.com/acme/shop')
    server.requests.clear()
    again = repositories.fetch_branches('https://github.com/acme/shop', {branch['branch_name']: branch for branch in first})
    assert again == first
    assert server.asked(OTHER) == []
    assert all('check-runs' in url or url.endswith('/status') for url in server.asked(SHA))


def test_a_wrong_pending_from_before_is_corrected(monkeypatch):
    serve(monkeypatch, github([run('test', 'success')], branches=(('main', SHA), ('old', OTHER))))
    known = {'old': {'commit_sha': OTHER, 'commit_note': 'Add cart', 'last_commit_at': core.utc_now() - timedelta(days=300), 'build_status': 'pending'}}
    branches = repositories.fetch_branches('https://github.com/acme/shop', known)
    assert [branch['build_status'] for branch in branches] == ['success', 'success']


def test_a_large_repository_is_read_in_parts(monkeypatch):
    names = [('main', SHA)] + [(f'topic-{index}', f'{index:040x}') for index in range(60)]
    server = serve(monkeypatch, github([run('test', 'success')], branches=names))
    known = {}
    for _ in range(6):
        server.requests.clear()
        known = {branch['branch_name']: branch for branch in repositories.fetch_branches('https://github.com/acme/shop', known)}
        assert len(server.requests) <= repositories.MAX_REQUESTS
    assert len(known) == 61
    assert {branch['build_status'] for branch in known.values()} == {'success'}
    assert all(branch['last_commit_at'] for branch in known.values())


def test_a_refused_detail_keeps_the_stored_build(monkeypatch):
    answers = github()
    base = f'https://api.github.com/repos/acme/shop/commits/{SHA}'
    answers[f'{base}/check-runs'] = answers[f'{base}/status'] = 429
    serve(monkeypatch, answers)
    known = {'main': {'commit_sha': SHA, 'commit_note': 'Add cart', 'last_commit_at': core.utc_now(), 'build_status': 'failure'}}
    assert repositories.fetch_branches('https://github.com/acme/shop', known)[0]['build_status'] == 'failure'
    assert repositories.fetch_branches('https://github.com/acme/shop')[0]['build_status'] == 'unknown'


# --- In the app ----------------------------------------------------------------------------------------
def linked_app(name='shop', link='https://github.com/acme/shop'):
    app_obj = make_app(name, versions=['1.0.0'])
    app_obj.link = link
    core.db.session.commit()
    return app_obj


def test_sync_updates_adds_and_removes_branches(client, monkeypatch):
    app_obj = linked_app()
    serve(monkeypatch, github([run('test', 'failure')], branches=(('main', SHA), ('old', OTHER))))
    assert core.sync_application_repository_branches(app_obj) == (True, None)
    core.db.session.commit()
    main_id = next(branch.id for branch in app_obj.repository_branches if branch.is_default)

    serve(monkeypatch, github([run('test', 'success')], branches=(('main', OTHER), ('new', SHA))))
    assert core.sync_application_repository_branches(app_obj) == (True, None)
    core.db.session.commit()
    stored = {branch.branch_name: branch for branch in core.ApplicationRepositoryBranch.query.all()}
    assert set(stored) == {'main', 'new'}
    assert (stored['main'].id, stored['main'].commit_sha, stored['main'].build_status) == (main_id, OTHER, 'success')
    assert core.repository_build_status_label(stored['main'].build_status) == 'Passing'


def test_a_failed_sync_keeps_what_is_stored_and_says_why(client, monkeypatch):
    app_obj = linked_app()
    serve(monkeypatch, github([run('test', 'success')]))
    core.sync_application_repository_branches(app_obj)
    core.db.session.commit()
    serve(monkeypatch, {})
    ok, error = core.sync_application_repository_branches(app_obj)
    assert not ok and 'GITHUB_TOKEN' in error
    serve(monkeypatch, {'https://api.github.com/repos/acme/shop': 429})
    assert 'rate limit' in core.sync_application_repository_branches(app_obj)[1]
    assert len(app_obj.repository_branches) == 1


def test_scheduled_sync_runs_once_per_interval_and_survives_a_broken_repository(client, monkeypatch):
    broken = linked_app('broken', 'https://github.com/acme/missing')
    good = linked_app('good')
    linked_app('none', '')
    server = serve(monkeypatch, github([run('test', 'success')]))
    now = core.utc_now()
    assert core.run_scheduled_repository_sync(now) == 1
    assert len(good.repository_branches) == 1 and broken.repository_branches == []

    server.requests.clear()
    assert core.run_scheduled_repository_sync(now + timedelta(minutes=10)) == 0
    assert server.requests == []
    assert core.run_scheduled_repository_sync(now + timedelta(minutes=61)) == 1

    monkeypatch.setenv('VERMICELLI_REPOSITORY_SYNC', '0')
    assert core.run_scheduled_repository_sync(now + timedelta(days=2)) == 0


def test_commit_links_follow_the_configured_server(client, monkeypatch):
    app_obj = linked_app(link='https://code.acme.test/team/shop')
    monkeypatch.setenv('GITLAB_URL', 'https://code.acme.test')
    assert core.commit_url(app_obj, SHA) == f'https://code.acme.test/team/shop/-/commit/{SHA}'
    app_obj.link = 'https://bitbucket.acme.test/team/shop'
    assert core.commit_url(app_obj, SHA) == f'https://bitbucket.acme.test/team/shop/commits/{SHA}'


def test_branches_stored_by_another_tab_during_the_read_are_updated(client, monkeypatch):
    app_obj = core.Application(name='two-tabs', link='https://github.com/acme/shop')
    core.db.session.add(app_obj)
    core.db.session.commit()
    assert app_obj.repository_branches == []

    def read(link, known):
        with core.db.engine.begin() as other_tab:
            other_tab.execute(core.ApplicationRepositoryBranch.__table__.insert().values(
                application_id=app_obj.id, provider='github', branch_name='main', branch_url='', commit_sha=OTHER))
        return [{'branch_name': 'main', 'provider': 'github', 'commit_sha': SHA}]
    monkeypatch.setattr(core, 'fetch_branches', read)
    assert core.sync_application_repository_branches(app_obj) == (True, None)
    core.db.session.commit()
    assert [(b.branch_name, b.commit_sha) for b in app_obj.repository_branches] == [('main', SHA)]
