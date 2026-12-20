import sqlite3
from contextlib import contextmanager

from config import settings


@contextmanager
def connect():
    db = sqlite3.connect(settings.DB, timeout=8)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def initialize() -> None:
    settings.DB.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.executescript((settings.ROOT / "database/schema.sql").read_text("utf8"))
