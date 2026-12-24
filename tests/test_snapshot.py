import os
import sqlite3
import tempfile
import unittest
from unittest import mock

from app import database

# Puerto 1: rechaza la conexión al momento, como Neon sin cuota.
DEAD = "postgresql://u:c@127.0.0.1:1/base"


class SnapshotFallbackTest(unittest.TestCase):
    def test_serverless_uses_snapshot_when_database_is_down(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(
            os.environ, {"VERCEL": "1"}
        ), mock.patch("tempfile.gettempdir", return_value=folder):
            url = database.with_snapshot_fallback(DEAD)
            self.assertTrue(url.startswith("sqlite:///"))
            connection = sqlite3.connect(url.removeprefix("sqlite:///"))
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
            trades = connection.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
            connection.close()
        self.assertGreater(trades, 0)
        self.assertFalse(tables & {"users", "sessions", "follows", "login_attempts"})

    def test_outside_serverless_the_error_is_not_hidden(self):
        with mock.patch.object(database, "is_serverless", return_value=False):
            self.assertEqual(database.with_snapshot_fallback(DEAD), DEAD)


if __name__ == "__main__":
    unittest.main()
