from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from main import app, require_writable_data_paths, run_migrations, test_database_connection


def main():
    require_writable_data_paths()
    test_database_connection()
    with app.app_context():
        if not run_migrations():
            raise SystemExit("Database migration failed; see the log above.")
    print("Database is up to date.")


if __name__ == "__main__":
    main()
