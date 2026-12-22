import os
import tempfile
from pathlib import Path

from cryptography.fernet import Fernet


_test_data = tempfile.TemporaryDirectory(prefix="leadpilot-tests-")
_database_file = Path(_test_data.name) / "test.sqlite"

os.environ["PYTHON_DOTENV_DISABLED"] = "1"
os.environ["DATABASE_URL"] = f"sqlite:///{_database_file.as_posix()}"
os.environ["LEADPILOT_ENCRYPTION_KEY"] = Fernet.generate_key().decode("ascii")
os.environ["LEADPILOT_SESSION_SECRET"] = "test-session-secret-" + ("x" * 40)
os.environ["LEADPILOT_SESSION_COOKIE_SECURE"] = "true"


def pytest_configure():
    from backend.db import initialize_database

    initialize_database()


def pytest_sessionfinish(session, exitstatus):
    db_module = __import__("sys").modules.get("backend.db")
    if db_module is not None:
        db_module.engine.dispose()
    _test_data._finalizer.detach()
