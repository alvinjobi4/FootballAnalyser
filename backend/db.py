import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
STORE = Path(os.getenv("TACTI_STORAGE", ROOT / "storage")).resolve()


@contextmanager
def database():
    connection = sqlite3.connect(STORE / "projects.sqlite", timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize():
    STORE.mkdir(parents=True, exist_ok=True)
    with database() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY, name TEXT NOT NULL, ext TEXT NOT NULL,
            status TEXT DEFAULT 'queued', progress INTEGER DEFAULT 0,
            duration REAL, error TEXT, frames TEXT DEFAULT '[]',
            created TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS calibrations (
            project TEXT NOT NULL, start INTEGER NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(project,start)
        );
        CREATE TABLE IF NOT EXISTS answers (
            project TEXT, model TEXT, question TEXT, body TEXT,
            PRIMARY KEY(project, model, question)
        );
        """)


        present = {row["name"] for row in db.execute("PRAGMA table_info(projects)")}
        for column, definition in (("vision_status","TEXT DEFAULT 'unprocessed'"),
                                   ("vision_progress","INTEGER DEFAULT 0"),("vision_error","TEXT"),
                                   ("vision_meta","TEXT")):
            if column not in present:
                db.execute(f"ALTER TABLE projects ADD COLUMN {column} {definition}")
