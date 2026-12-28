import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class InboxCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "queue.db"

    def cli(self, *args, status=0):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "mailkey", "--db", self.db, *args],
            cwd=ROOT, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, status, result.stderr)
        if status:
            self.assertEqual(result.stdout, "")
            return result.stderr.strip()
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def send(self, name, status=0):
        return self.cli("deliver", "fixtures/" + name + ".json", status=status)

    def custom(self, text, status=0):
        path = self.db.with_suffix(".json")
        path.write_text(text, encoding="utf-8")
        return self.cli("deliver", path, status=status)
