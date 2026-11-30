from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import Application
from intel.engine import Engine
from intel.rules import InputError
from intel.sources import feeds, iso, normalize, now
from intel.store import Database


class AgnoWorkflowTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "workspace.sqlite3"

    def workspace(self):
        db = Database(self.path)
        catalog = feeds()
        return Application(db, Engine(db, catalog), catalog)

    def test_preview_survives_restart_and_concurrent_confirmation(self):
        app = self.workspace()
        report = normalize({"title": "NBA playoff update", "text": "NBA playoffs",
                            "url": "https://example.test/nba", "published_at": iso(now())},
                           default_source="Sample", default_kind="public")
        with patch("intel.sources.get_feed", return_value=[report]):
            result = app.discover({"intent": "NBA 新闻"})
        payload = {"preview_id": result["preview"]["id"], "plan": result["plan"]}
        restarted = self.workspace()
        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = list(pool.map(lambda _: restarted.handle("POST", ["news", "confirm"], payload), range(2)))
        self.assertEqual(tasks[0]["id"], tasks[1]["id"])
        self.assertEqual(len(restarted.database.index()), 1)
        self.assertTrue(restarted.database.records(tasks[0]["id"]))

    def test_failed_step_preserves_input_error_and_stops_before_collection(self):
        app = self.workspace()
        with patch.object(app.news, "inspect") as collect:
            with self.assertRaises(InputError):
                app.discover({"intent": "News about this market", "marketTopic": "missing"})
            collect.assert_not_called()
        self.assertEqual(app.database.index(), [])
