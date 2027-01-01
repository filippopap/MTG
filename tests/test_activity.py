"""Activity endpoint visibility with disposable credentials and database."""
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.catalog import DB
from webapp.server import create_app, credential


class ActivityTests(unittest.TestCase):
    def test_activity_reports_only_accessible_decks(self):
        with tempfile.TemporaryDirectory() as directory:
            db = DB(Path(directory) / "activity.sqlite3")
            password = secrets.token_urlsafe(24)
            app = create_app(db, credential(password), auto_bracket=False, api=Mock())
            headers = {"X-MTG-Request": "1"}
            try:
                owner = app.test_client()
                self.assertEqual(owner.post("/api/login", headers=headers, json={"password": password}).status_code, 200)
                def make(name, public):
                    return owner.post("/api/decks", headers=headers, json={"name": name, "format": "Commander", "public": public}).get_json()["id"]
                private = make("Private activity", False)
                public = make("Public activity", True)
                auto = app.extensions["studio_auto_bracket"]
                with patch.object(auto, "activity", return_value=[(private,"queued"), (public,"running"), (99999,"queued")]):
                    own = owner.get("/api/activity").get_json()["tasks"]
                    self.assertEqual({(t["detail"],t["state"]) for t in own if t["key"].startswith("auto-")},
                                     {("Private activity","queued"), ("Public activity","running")})
                    guest = app.test_client().get("/api/activity").get_json()["tasks"]
                    self.assertEqual({t["detail"] for t in guest if t["key"].startswith("auto-")}, {"Public activity"})
                    self.assertFalse(any(t["key"] == "spellbook-batch" for t in guest))
            finally:
                app.extensions["studio_preview"].shutdown()
                app.extensions["studio_auto_bracket"].shutdown()
                app.extensions["studio_batch_spellbook"].shutdown()
