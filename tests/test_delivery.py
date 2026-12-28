from concurrent.futures import ThreadPoolExecutor

from .helper import InboxCase


class DeliveryTest(InboxCase):
    def test_archive_has_receipt_without_pending_task(self):
        result = self.custom('{"request_id":"req-1"}')
        self.assertEqual(result, dict(action="replayed", request_id="req-1", receipt="archive-17"))
        self.assertEqual(self.cli("inbox"), [])
        self.assertEqual([e["action"] for e in self.cli("history")], ["imported", "replayed"])

    def test_replay_and_conflict_preserve_original(self):
        first = self.send("calibration")
        original = self.cli("inbox")
        self.assertEqual(first["action"], "delivered")
        for name, action in [("retry", "replayed"), ("calibration", "replayed"), ("reused", "conflict")]:
            self.assertEqual(self.send(name), dict(first, action=action))
        self.assertEqual(self.cli("inbox"), original)
        self.assertEqual([e["source"] for e in self.cli("history")],
                         ["prior.json", "calibration.json", "retry.json", "calibration.json", "reused.json"])

    def test_completion_keeps_receipt(self):
        first = self.send("calibration")
        self.send("followup")
        self.assertEqual([r["request_id"] for r in self.cli("inbox")], ["req-2", "req-3"])
        self.cli("complete", "req-2")
        self.cli("complete", "req-2", status=2)
        self.assertEqual(self.send("retry"), dict(first, action="replayed"))
        self.assertEqual([r["request_id"] for r in self.cli("inbox")], ["req-3"])
        self.assertEqual(self.cli("history")[-2]["actor"], "specialist")

    def test_competing_processes(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(self.send, ["calibration"] * 4))
        self.assertCountEqual([r["action"] for r in results], ["delivered"] + ["replayed"] * 3)
        self.assertEqual(len({r["receipt"] for r in results}), 1)
        self.assertEqual(len(self.cli("inbox")), 1)
        self.assertEqual(len(self.cli("history")), 5)
