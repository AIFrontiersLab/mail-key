import sqlite3

from .helper import InboxCase


class FailureTest(InboxCase):
    def test_invalid_envelopes(self):
        for text in ["[1]", "{", '{"request_id":"a","request_id":"b","task":"go"}',
                     '{"request_id":1}', '{"request_id":" x","task":"go"}',
                     '{"request_id":"x","task":" "}', '{"request_id":"x","task":"go","extra":1}']:
            with self.subTest(text=text):
                self.assertIn("error:", self.custom(text, status=2))
        self.assertEqual(self.send("missing", status=2), "error: invalid or missing request_id")
        self.send("retry", status=2)
        self.assertEqual(self.cli("inbox"), [])
        self.assertEqual(len(self.cli("history")), 1)

    def test_unreadable_inputs_and_database(self):
        self.send("absent", status=1)
        self.db.write_bytes(b"invalid database contents")
        self.assertIn("storage error:", self.send("calibration", status=1))
        self.assertEqual(self.db.read_bytes(), b"invalid database contents")

    def test_event_failure_rolls_back_delivery(self):
        self.cli("inbox")
        db = sqlite3.connect(self.db)
        self.addCleanup(db.close)
        db.execute("""CREATE TRIGGER reject BEFORE INSERT ON events
                      BEGIN SELECT RAISE(ABORT, 'audit unavailable'); END""")
        self.assertIn("audit unavailable", self.send("calibration", status=1))
        self.assertEqual(self.cli("inbox"), [])
        self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone()[0], 1)
        db.execute("DROP TRIGGER reject")
        self.assertEqual(self.send("calibration")["action"], "delivered")
