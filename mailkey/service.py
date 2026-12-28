"""Operations run within a store.session transaction."""
from .inputs import Invalid, identifier, task_text
from .store import record


def deliver(db, message, source):
    key = identifier(message.get("request_id"))
    if message.keys() - {"request_id", "task"}:
        raise Invalid("unexpected message field")
    prior = db.execute("""
        SELECT receipt, task FROM receipts LEFT JOIN tasks USING(request_id)
        WHERE request_id=?
    """, (key,)).fetchone()
    if prior:
        receipt = prior["receipt"]
        action = "replayed"
        if "task" in message and prior["task"] is not None and message["task"] != prior["task"]:
            action = "conflict"
    else:
        task = task_text(message.get("task"))
        receipt = "local-" + key
        db.execute("INSERT INTO receipts(request_id,receipt,source) VALUES(?,?,?)",
                   (key, receipt, source))
        db.execute("INSERT INTO tasks(request_id,task) VALUES(?,?)", (key, task))
        action = "delivered"
    record(db, key, "triage", action, source)
    return dict(action=action, request_id=key, receipt=receipt)


def complete(db, key):
    identifier(key)
    result = db.execute("""
        UPDATE tasks SET completed=CURRENT_TIMESTAMP
        WHERE request_id=? AND completed IS NULL
    """, (key,))
    if not result.rowcount:
        raise Invalid("no pending task for " + key)
    record(db, key, "specialist", "completed", "cli")
    return dict(action="completed", request_id=key)
