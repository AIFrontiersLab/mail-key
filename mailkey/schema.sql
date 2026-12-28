CREATE TABLE IF NOT EXISTS receipts (
    request_id TEXT PRIMARY KEY NOT NULL,
    receipt TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,
    recorded TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
    position INTEGER PRIMARY KEY,
    request_id TEXT UNIQUE NOT NULL REFERENCES receipts(request_id),
    task TEXT NOT NULL,
    completed TEXT
);
CREATE TABLE IF NOT EXISTS events (
    sequence INTEGER PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES receipts(request_id),
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    source TEXT NOT NULL,
    recorded TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
