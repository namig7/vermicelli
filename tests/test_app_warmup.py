from datetime import timedelta
from types import SimpleNamespace

import test_url  # first: it points the app at the test database
from test_url import app
from blueprints.apps import application_warmup, APP_WARMUP_MINUTES
from core import utc_now


def fake_app(age_minutes, urls=()):
    now = utc_now()
    return now, SimpleNamespace(created_at=now - timedelta(minutes=age_minutes),
                                deployments=[SimpleNamespace(base_url=url) for url in urls])


def test_new_application_gets_the_banner():
    with app.app_context():
        now, app_obj = fake_app(3, ['https://a.example', ''])
        info = application_warmup(app_obj, now)
        assert info['seconds_left'] == (APP_WARMUP_MINUTES - 3) * 60
        assert info['deployments'] == 1


def test_banner_ends_after_ten_minutes():
    with app.app_context():
        now, app_obj = fake_app(APP_WARMUP_MINUTES)
        assert application_warmup(app_obj, now) is None
        assert application_warmup(SimpleNamespace(created_at=None, deployments=[])) is None
