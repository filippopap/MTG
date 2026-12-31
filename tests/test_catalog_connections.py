"""SQLite connections must commit/rollback and close, including on Windows."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from core.catalog import DB


class CatalogConnectionTests(unittest.TestCase):
    def test_commit_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"studio.sqlite3"
            db = DB(path)
            with db.connect() as con:
                con.execute("INSERT INTO decks(name,format) VALUES('Saved','Commander')")
            self.assertEqual(db.rows("SELECT name FROM decks")[0]["name"], "Saved")
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")
            # Leave referenced connections in scope: Windows must permit deletion.
            path.unlink()

    def test_rollback_and_close(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = DB(Path(tmp)/"studio.sqlite3")
            with self.assertRaisesRegex(ValueError, "rollback"):
                with db.connect() as con:
                    con.execute("INSERT INTO decks(name,format) VALUES('Rejected','Commander')")
                    raise ValueError("rollback")
            self.assertEqual(db.rows("SELECT name FROM decks"), [])
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
