"""Point every test at the throwaway test database before the app is imported.

core.py binds its database engine at import time from DB_ENGINE / DB (and .env).
If a test module imported core before these were set, the fixtures' drop_all()
would run against the real database, so they are set here, ahead of any test module.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ['SECRET_KEY'] = 'test'
os.environ['SESSION_TYPE'] = 'filesystem'
os.environ['DB_ENGINE'] = 'sqlite'
os.environ['DB'] = 'testdb'
os.environ['VERMICELLI_SCHEDULER'] = '0'
# Never let settings written to .env by initial setup replace the test database above.
os.environ['VERMICELLI_SETUP_ENV'] = '0'
