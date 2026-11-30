from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from app import Application
from intel.delivery import Delivery
from intel.engine import Engine
from intel.reminder_tools import PriceWatcher
from intel.rules import template
from intel.sources import CST, iso
from intel.store import Database


class GoldReminderTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Database(Path(temp.name) / "demo.db")
        self.app = Application(self.db, Engine(self.db, {}), {}, chat_model_lookup=lambda: None)
        self.task = self.db.create({**template("跟踪黄金走势"), "feeds":["sge-au9999"]}, "跟踪黄金走势")
        self.at = datetime(2026,11,30,16,tzinfo=CST)
        self.watch = PriceWatcher(self.db)

    def ask(self, question, task=None):
        path = ["assistant","chat"] if task is None else ["tasks",task,"chat"]
        with patch("intel.reminder_tools.now",return_value=self.at):
            return self.app.handle("POST", path, {"question":question})["reply"]

    def rules(self):
        with self.db.connect() as conn:
            return [dict(row) for row in conn.execute("SELECT * FROM gold_reminders")]

    def tick(self, prices, at):
        rows = [{"quote":{"day":day, "close":price},"url":"https://www.sge.com.cn/sjzx/quotation_daily_new"} for day,price in prices]
        with patch("intel.reminder_tools.get_gold_feed",return_value=rows), patch("intel.reminder_tools.desktop_available",return_value=True):
            self.watch.tick(at)

    def test_crossing_posts_only_once_and_dispatches_desktop(self):
        self.db.save_delivery_settings({"alerts":True,"daily":False,"time":"20:00","locale":"zh-CN"})
        for _ in range(2):
            self.assertEqual(self.ask("金价到了 700 元/克时提醒我并留言",self.task)["tool"], "create_gold_reminder")
        self.assertEqual(len(self.rules()),1)
        self.tick([("2026-11-28","680"),("2026-11-29","705")],self.at)
        self.assertEqual(self.rules()[0]["status"],"active")
        self.watch = PriceWatcher(Database(self.db.path))
        self.tick([("2026-11-29","705"),("2026-11-30","698")],self.at + timedelta(minutes=16))
        self.tick([("2026-11-30","698")],self.at + timedelta(minutes=32))
        self.assertEqual(self.rules()[0]["status"],"fired")
        messages = [t for t in self.db.chat_history(self.task) if t["reply"]["mode"]=="notification"]
        self.assertEqual(len(messages),1)
        self.assertIn("698",messages[0]["reply"]["text"])
        self.assertEqual(self.db.chat_history(None),[])
        sent = []
        Delivery(self.db,{},notify=lambda *args:sent.append(args)).tick(self.at+timedelta(hours=1))
        self.assertEqual(len(sent),1)

    def test_condition_scope_cancellation_and_source_failure(self):
        self.ask("黄金高于 700 提醒我")
        self.tick([("2026-11-30","700")],self.at)
        self.assertEqual(self.rules()[0]["status"],"active")
        with patch("intel.reminder_tools.get_gold_feed", side_effect=OSError("offline")):
            self.watch.tick(self.at+timedelta(minutes=16))
        row = self.rules()[0]
        self.assertEqual(row["last_error"],"source")
        self.assertEqual(row["next_at"],iso(self.at+timedelta(minutes=21)))
        self.ask("取消提醒 "+row["id"],self.task)
        self.assertEqual(self.rules()[0]["status"],"active")
        self.ask("取消提醒 "+row["id"])
        self.assertEqual(self.rules()[0]["status"],"cancelled")
        self.assertIn("已取消",self.ask("查看提醒")["text"])

    def test_daily_close_and_unambiguous_authorization(self):
        for question in ("不要在金价到700时提醒我", "如果国际金价跌到700美元提醒我", "金价700或680时提醒我",
                         "比如金价到700提醒我", "分析一下为什么上次金价700时没有提醒我"):
            self.ask(question)
        self.assertEqual(self.rules(),[])
        self.ask("不高于 700.00 元/克时提醒我",self.task)
        self.assertEqual(self.rules()[0]["direction"],"le")
        self.tick([("2026-11-30","700")],self.at)
        self.assertEqual(self.rules()[0]["status"],"fired")
        self.assertFalse(self.db.pending_delivery(iso(self.at+timedelta(hours=1))))

    def test_concurrent_registration_is_unique(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _:self.app.handle("POST",["tasks",self.task,"chat"],{"question":"涨到 800 提醒我"}),range(2)))
        self.assertEqual(len(self.rules()),1)

    def test_freeform_plan_requires_user_to_send_validated_command(self):
        from intel.chat_model import CodexChatModel
        self.app.chat_model_lookup = lambda: CodexChatModel("/fixture", "")
        with patch("intel.reminder_tools.codex_reply", return_value={
            "tool":"create_gold_reminder", "direction":"le", "threshold":"700"
        }):
            proposal = self.ask("黄金回落到 700 左右时，麻烦提醒我看看")
        self.assertEqual(self.rules(),[])
        self.assertEqual(self.ask(proposal["suggested_command"])["tool"],"create_gold_reminder")
