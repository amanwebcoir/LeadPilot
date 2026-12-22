import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _subprocess_env(database_path: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHON_DOTENV_DISABLED"] = "1"
    env["DATABASE_URL"] = f"sqlite:///{database_path.as_posix()}"
    return env


def test_importing_database_models_does_not_create_or_migrate_database():
    with tempfile.TemporaryDirectory(prefix="leadpilot-import-") as directory:
        database_path = Path(directory) / "not-created.sqlite"
        result = subprocess.run(
            [
                sys.executable,
                "-c",
                "import backend.db",
            ],
            cwd=PROJECT_ROOT,
            env=_subprocess_env(database_path),
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        assert not database_path.exists()


def test_versioned_migration_preserves_existing_rows_and_adds_schema():
    with tempfile.TemporaryDirectory(prefix="leadpilot-migration-") as directory:
        database_path = Path(directory) / "legacy.sqlite"
        connection = sqlite3.connect(database_path)
        try:
            connection.execute(
                """
                CREATE TABLE email_campaigns (
                    id INTEGER PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    subject VARCHAR(500),
                    body TEXT,
                    status VARCHAR(30),
                    total_leads INTEGER,
                    queued_count INTEGER,
                    sent_count INTEGER,
                    failed_count INTEGER,
                    created_at DATETIME,
                    started_at DATETIME,
                    finished_at DATETIME
                )
                """
            )
            connection.execute(
                """
                INSERT INTO email_campaigns
                    (id, name, subject, body, status, total_leads, queued_count,
                     sent_count, failed_count)
                VALUES (7, 'Existing campaign', 'Subject', 'Body', 'paused', 4, 2, 1, 1)
                """
            )
            connection.commit()
        finally:
            connection.close()

        result = subprocess.run(
            [
                sys.executable,
                "-c",
                """
from sqlalchemy import inspect, text
from backend.db import engine, initialize_database
initialize_database()
columns = {column['name'] for column in inspect(engine).get_columns('email_campaigns')}
with engine.connect() as connection:
    row = connection.execute(
        text('SELECT id, name, status FROM email_campaigns WHERE id=7')
    ).one()
    versions = connection.execute(
        text('SELECT version FROM leadpilot_schema_migrations')
    ).scalars().all()
assert {'source_campaign_id', 'skipped_count', 'no_email_count'} <= columns
assert row == (7, 'Existing campaign', 'paused')
assert versions == [1]
""",
            ],
            cwd=PROJECT_ROOT,
            env=_subprocess_env(database_path),
            capture_output=True,
            text=True,
            check=False,
        )

        assert result.returncode == 0, result.stderr
        connection = sqlite3.connect(database_path)
        try:
            row = connection.execute(
                "SELECT id, name, status, total_leads, queued_count FROM email_campaigns WHERE id=7"
            ).fetchone()
            migration_versions = connection.execute(
                "SELECT version FROM leadpilot_schema_migrations"
            ).fetchall()
        finally:
            connection.close()
        assert row == (7, "Existing campaign", "paused", 4, 2)
        assert migration_versions == [(1,)]
