"""Regression: backup SQLite handles must be closed even with live Python references."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from server_admin import snapshot_db, backup, restore

class SnapshotHandles(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.source=self.root/'studio.sqlite3'
        self.connect=sqlite3.connect
        with closing(self.connect(self.source)) as con:
            con.executescript("CREATE TABLE decks(name); INSERT INTO decks VALUES('test'); CREATE TABLE cards(id); CREATE TABLE entries(id); CREATE TABLE meta(key);")
            con.commit()
    def tearDown(self):
        self.temp.cleanup()
    def track(self, connections):
        def factory(*args,**kwargs):
            con=self.connect(*args,**kwargs)
            connections.append(con)
            return con
        return patch('server_admin.sqlite3.connect',side_effect=factory)
    def assert_closed(self, connections):
        self.assertGreaterEqual(len(connections),2)
        for con in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                con.execute('SELECT 1')
    def test_snapshot_closes_both_connections(self):
        connections=[]
        target=self.root/'snapshot.sqlite3'
        with self.track(connections):
            snapshot_db(self.source,target)
        self.assert_closed(connections)
        target.unlink()
    def test_validation_failure_closes_both_connections(self):
        connections=[]
        invalid=self.root/'invalid.sqlite3'
        with closing(self.connect(invalid)) as con:
            con.execute('CREATE TABLE unrelated(id)')
        target=self.root/'snapshot.sqlite3'
        with self.track(connections):
            with self.assertRaises(ValueError):
                snapshot_db(invalid,target)
        self.assert_closed(connections)
        target.unlink()
    def test_backup_restore_no_open_handles(self):
        connections=[]
        with self.track(connections):
            archive=backup(self.root)
            target=restore(self.root/'restored',archive)
        self.assert_closed(connections)
        with closing(self.connect(target)) as con:
            self.assertEqual(con.execute('SELECT name FROM decks').fetchone()[0],'test')
        self.assertEqual(list((self.root/'backups').glob('tmp*')),[])
