from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import Application
from intel.engine import Engine
from intel.market_topics import MarketTopics, select_topics
from intel.sources import CST, iso
from intel.store import Database


class MarketTopicTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.db = Database(Path(directory.name) / "test.sqlite3")
        self.feed = MarketTopics(self.db)
        self.at = datetime(2026, 11, 30, 7, 59, tzinfo=CST)
        self.event = {"active": True, "slug": "sample", "title": "Will Sample City host the Games?",
                      "createdAt": iso(self.at - timedelta(days=1)), "endDate": iso(self.at + timedelta(days=20)),
                      "volume24hr": 1234, "seriesSlug": "games"}

    def test_daily_boundary_restart_and_failed_refresh(self):
        with patch("intel.market_topics.fetch_events", return_value=[self.event]) as fetch:
            self.feed.refresh_due(self.at)
            self.feed = MarketTopics(Database(self.db.path))
            self.feed.refresh_due(self.at)
            self.assertEqual(fetch.call_count, 2)
            next_tick = self.at + timedelta(minutes=1)
            fetch.side_effect = OSError("offline")
            self.feed.refresh_due(next_tick)
            stale = self.feed.visible(next_tick)
            self.assertEqual(stale["popular"][0]["slug"], "sample")
            self.assertEqual(stale["updated_at"], iso(self.at))
            self.assertEqual(stale["failed_at"], iso(next_tick))
            self.feed.refresh_due(next_tick + timedelta(minutes=14))
            self.assertEqual(fetch.call_count, 3)
            fetch.side_effect = None
            self.feed.refresh_due(next_tick + timedelta(minutes=15))
            self.assertNotIn("failed_at", self.feed.snapshot())
            self.assertEqual(self.feed.visible(next_tick + timedelta(days=21))["popular"], [])

    def test_newest_omits_expired_recurring_and_duplicate_series(self):
        rows = [{**self.event, "closed": True}, {**self.event, "endDate": iso(self.at)},
                {**self.event, "tags": [{"slug": "hide-from-new"}]}, self.event,
                {**self.event, "slug": "similar"}, {**self.event, "slug": "other", "seriesSlug": "other"}]
        topics = select_topics(rows, self.at, diversify=True)
        self.assertEqual([item["slug"] for item in topics], ["sample", "other"])

    def test_home_entry_uses_news_discovery_without_creating_a_task(self):
        app = Application(self.db, Engine(self.db, {}), {})
        topic = select_topics([self.event], self.at)[0]
        with patch.object(app.markets, "visible", return_value={"popular": [topic], "newest": []}), \
                patch.object(app.news, "inspect", return_value=({}, {"items": []})) as search:
            result = app.discover({"marketTopic": "sample", "intent": "Track news about the Games"})
        self.assertIn("preview", result)
        self.assertEqual(search.call_args.args[2][1], "Sample City host Games")
        self.assertEqual(self.db.index(), [])
