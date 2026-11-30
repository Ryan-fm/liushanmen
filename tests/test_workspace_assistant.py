from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app import Application
from intel.chat_model import CodexChatModel
from intel.engine import Engine
from intel.rules import template
from intel.store import Database


class WorkspaceAssistantTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Database(Path(temp.name) / "workspace.db")
        self.app = Application(self.db, Engine(self.db, {}), {}, chat_model_lookup=lambda: None)

    def ask(self, question):
        return self.app.handle("POST", ["assistant", "chat"], {"question": question})["reply"]

    def test_memory_is_shared_with_task_chat_and_history_is_independent(self):
        name = self.ask("我叫 Casey，记一下")["memory"]
        key = self.db.create(template("跟踪体育新闻"), "跟踪体育新闻")
        answer = self.app.handle("POST", ["tasks", key, "chat"], {"question": "我叫什么？"})
        self.assertIn("Casey", answer["reply"]["text"])
        self.app.handle("POST", ["tasks", key, "chat"], {"question": "任务记忆：只看联赛公告"})
        self.assertTrue(any("只看联赛公告" in p["text"] for p in self.ask("你记住了什么？")["points"]))
        reopened = Database(self.db.path)
        self.assertEqual([t["question"] for t in reopened.chat_history(None)], ["我叫 Casey，记一下", "你记住了什么？"])
        self.db.remove_workspace_memory(name["id"])
        self.assertNotIn("Casey", self.ask("我叫什么？")["text"])

    def test_model_has_full_saved_notes_with_task_origin_and_no_task_transcript(self):
        key = self.db.create(template("监测示例动态"), "监测示例动态")
        self.db.save_chat_turn(key, "private transcript marker", {"text":"", "points":[], "references":[], "mode":"local"})
        local = self.db.add_memory(key, "关注来源变更")
        for i in range(10):
            self.db.add_workspace_memory(f"preference {i}")
        self.app.chat_model_lookup = lambda: CodexChatModel("/fixture", "")
        ref = f"task_memory:{key}:{local['id']}"
        with patch("intel.task_chat.codex_reply", return_value={"points":[{"text":"关注来源变更", "ids":[ref]}],
                                                              "limitation":""}) as provider:
            answer = self.ask("帮我梳理关注点")
        context = provider.call_args.args[2]
        self.assertEqual(len(context["memories"]), 11)
        self.assertNotIn("private transcript marker", str(context))
        self.assertEqual(answer["references"][0]["task_id"], key)
        with patch("intel.task_chat.codex_reply", return_value={"points":[{"text":"Bad", "ids":["invented"]}]}):
            self.assertEqual(self.ask("帮我梳理关注点")["modelState"], "failed")
