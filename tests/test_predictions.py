from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from intel.predictions import Predictions
from intel.rules import InputError
from intel.sources import iso, now
from intel.store import Database


class PredictionTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Database(Path(temp.name)/"test.db")
        self.portfolio = Predictions(self.db)
        self.market = dict(id="123", question="Will the rate fall?", updatedAt=iso(now()),
                           endDate=iso(now()+timedelta(days=1)), outcomes=["Yes","No"],
                           outcomePrices=[0.4,0.6], acceptingOrders=True)
        self.feed = patch("intel.predictions.fetch").start()
        self.addCleanup(patch.stopall)

    def quote(self):
        self.feed.return_value = {"slug":"rates","markets":[self.market]}
        return self.portfolio.quotes("rates")["choices"]

    def test_fill_mark_and_settle_once(self):
        key = self.quote()[0]["id"]
        body = dict(quote=key, points=100)
        for _ in range(2):
            self.portfolio.open(body,"en")
        self.assertEqual(self.portfolio.snapshot()["points"], 9900)
        self.feed.return_value = {**self.market,"outcomePrices":[0.5,0.5]}
        for _ in range(2):
            self.portfolio.paper_update("123")
        self.assertEqual(len(self.portfolio.today_alerts()), 1)
        self.feed.return_value.update(closed=True,umaResolutionStatus="resolved",outcomePrices=[1,0])
        self.portfolio.paper_update("123")
        snapshot = self.portfolio.snapshot()
        self.assertEqual(snapshot["points"],10150)
        self.assertFalse(self.db.task(snapshot["positions"][0]["task"])["active"])

    def test_overdraw_and_stale(self):
        key = self.quote()[0]["id"]
        with self.assertRaises(InputError):
            self.portfolio.open(dict(quote=key,points=10001),"en")
        self.market["updatedAt"] = iso(now()-timedelta(hours=1))
        self.assertEqual(self.quote(), [])
        self.assertEqual(self.portfolio.snapshot()["positions"], [])

    def test_failed_wallet_refresh_keeps_snapshot(self):
        address = "0x"+"1"*40
        row = dict(proxy_wallet=address,token_id="777",title="Rate cut?",outcome="Yes",
                   current_size=4,avg_price=.5,current_price=.6,condition_id="abc",event_slug="rates")
        self.feed.return_value = {"pagination":{"next_cursor":None},"data":[row]}
        self.portfolio.wallet(address,"en")
        self.feed.return_value = {"data":[]}
        with self.assertRaises(InputError):
            self.portfolio.wallet(address,"en")
        self.assertEqual(self.portfolio.snapshot()["positions"][0]["status"],"open")
        self.assertEqual(self.portfolio.snapshot()["points"],10000)
        self.portfolio.disconnect(address)
        self.assertFalse(self.portfolio.snapshot()["wallets"])
