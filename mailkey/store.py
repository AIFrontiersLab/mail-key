"""One local database per shared inbox."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3

from .inputs import archive, Invalid


@contextmanager
def session(path):
    if not path or path == ":memory:":
        raise Invalid("provide a persistent database path")
    prior = archive()
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    try:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        # executescript commits any previous transaction, so begin inside it.
        db.executescript("BEGIN IMMEDIATE;\n" + schema)
        for key, receipt in prior.items():
            row = db.execute("SELECT receipt FROM receipts WHERE request_id=?", (key,)).fetchone()
            if row is None:
                db.execute("INSERT INTO receipts(request_id,receipt,source) VALUES(?,?,?)",
                           (key, receipt, "prior.json"))
                record(db, key, "archive", "imported", "prior.json")
            elif row["receipt"] != receipt:
                raise Invalid("archive conflicts with stored receipt")
        yield db
        db.commit()
    finally:
        db.close()  # rolls back any uncommitted changes


def record(db, key, actor, action, source):
    db.execute("INSERT INTO events(request_id,actor,action,source) VALUES(?,?,?,?)",
               (key, actor, action, source))


def history(db):
    return [dict(row) for row in db.execute("""
        SELECT sequence, request_id, receipt, actor, action, events.source, events.recorded
        FROM events JOIN receipts USING(request_id) ORDER BY sequence
    """)]


def inbox(db):
    return [dict(row) for row in db.execute("""
        SELECT request_id, task, receipt, source FROM tasks JOIN receipts USING(request_id)
        WHERE completed IS NULL ORDER BY position
    """)]
