import base64
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from app import Application
from intel.chat_model import CodexChatModel
from intel.engine import Engine
from intel.knowledge import Knowledge
from intel.news_team import Check, Citation, Delegation, Findings, KnowledgeQueries, Point, Review, Search
from intel.rules import InputError, template
from intel.sources import iso, normalize, now
from intel.store import Database


def sample_pdf(lines):
    writer = PdfWriter()
    for line in lines:
        page = writer.add_blank_page(width=400, height=300)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
        content = DecodedStreamObject()
        content.set_data(f"BT /F1 12 Tf 20 200 Td ({line}) Tj ET".encode())
        page[NameObject("/Contents")] = writer._add_object(content)
    result = BytesIO()
    writer.write(result)
    return result.getvalue()


def upload(library, name, data, scope=None):
    return library.upload(name, base64.b64encode(data).decode(), scope)


class KnowledgeTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"
        self.db = Database(self.path)
        self.library = Knowledge(self.db)

    def test_markdown_short_terms_scope_versions_and_restart(self):
        key = self.db.create(template("跟踪 F1 新闻"), "跟踪 F1 新闻")
        raw = "# 规则\n\nF1 安全车进站。\n\n今日金价样例。".encode()
        first = upload(self.library, "rules.md", raw, key)
        self.assertTrue(upload(self.library, "rules.md", raw, key)["existing"])
        self.assertEqual(self.library.search("金价"), [])
        library = Knowledge(Database(self.path))
        match, = library.search("金价", key)
        self.assertEqual((match["paragraph"], match["section"]), (3, "规则"))
        self.assertEqual(library.search("F1", key)[0]["paragraph"], 2)
        second = upload(library, "rules.md", raw.replace(b"F1",b"F2"), key)
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(library.passage(match["id"])["doc_id"], first["id"])
        self.db.remove_task(key)
        self.assertIsNone(library.passage(match["id"]))

    def test_pdf_pages_and_original_bytes(self):
        raw = sample_pdf(["Opening hours", "Blue gate opens Friday"])
        doc = upload(self.library, "bulletin.pdf", raw)
        hit, = self.library.search("Friday")
        self.assertEqual(hit["page"], 2)
        self.assertIn("Blue gate", self.library.passage(hit["id"])["text"])
        self.assertEqual(self.library.pdf(doc["id"]), raw)
        for invalid in (sample_pdf([""]), b"broken"):
            with self.assertRaises(InputError):
                upload(self.library, "bad.pdf", invalid)
        self.assertEqual(len(self.library.documents()), 1)

    def test_team_calls_knowledge_tool_and_returns_addressable_citation(self):
        app = Application(self.db, Engine(self.db, {}), {}, chat_model_lookup=lambda: CodexChatModel("/fixture", "fixture"))
        upload(self.library, "details.pdf", sample_pdf(["Entry rules", "East gate opens Friday"]))
        news = normalize({"title":"East gate opening", "text":"Gate opening scheduled for Friday",
                          "url":"https://example.test/news", "published_at":iso(now())},default_source="Demo",default_kind="public")
        def ask(settings, schema, prompt, ctx):
            if schema is Delegation:
                return Delegation(member_id=ctx["required_member"],task="Review the opening")
            if schema is KnowledgeQueries:
                return KnowledgeQueries(queries=["East gate", "Friday"])
            if schema is Search:
                return Search(query="Friday")
            if schema is Review:
                k = next(key for key in ctx["sources"] if key.startswith("K"))
                return Review(checks=[Check(claim_id="C1",verdict="supported",reason="Exact notice.",
                                            citations=[Citation(id=k,quote="East gate opens Friday")])])
            return Findings(points=[Point(text="East gate opens Friday",ids=["C1" if "verified" in ctx else "S1"])],limitation="")
        with patch("intel.news_team.ask", side_effect=ask), patch("intel.news_team.collect_sources",return_value=([news],[])):
            team = app.discover({"intent":"Friday gate news","mode":"team"})["team"]
        self.assertTrue(team["points"])
        citation = team["checks"]["C1"]["citations"][0]
        passage = app.handle("GET",["knowledge","passages",str(team["records"][citation["id"]]["passage"])],{})
        self.assertEqual(passage["page"],2)
        self.assertIn(citation["quote"],passage["text"])
