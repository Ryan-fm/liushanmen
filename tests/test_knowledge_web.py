from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from intel.knowledge import Knowledge
from intel.knowledge_web import FIA_CATALOG, PublicDocument, fia_documents
from intel.news_team import NewsTeam
from intel.rules import template
from intel.store import Database


class KnowledgeWebTests(TestCase):
    def test_catalog_uses_matching_season_highest_issue_and_official_host(self):
        base = "https://www.fia.com/system/files/documents/fia_2026_f1_regulations_-_section_b_sporting_-_iss_"
        valid = base + "09_-_2026-10-01.pdf"
        urls = [base+"07_-_2026-05-01.pdf", valid, valid.replace("www.fia.com","untrusted.example"),
                valid.replace("fia_2026","fia_2027").replace("iss_09","iss_10")]
        html = "".join(f'<a href="{u}">PDF</a>' for u in urls).encode()
        with patch("intel.knowledge_web.fetch", side_effect=[html, b"pdf"]) as fetch:
            doc, = fia_documents("2026年 F1 安全车")
        self.assertEqual(fetch.call_args_list[0].args[0], FIA_CATALOG)
        self.assertEqual(fetch.call_args.args[0], valid)
        self.assertEqual(doc.publisher, "FIA")

    def test_online_fill_dedup_scope_provenance_and_partial_failure(self):
        with TemporaryDirectory() as temp:
            db = Database(Path(temp)/"kb.db")
            kb = Knowledge(db)
            task = db.create(template("F1 安全车"), "F1 安全车")
            doc = PublicDocument("Guide.md", b"# Safety car\n\nDeployment is ordered by the race director.",
                                 "https://en.wikipedia.org/w/index.php?oldid=1", "Wikipedia contributors")
            team = NewsTeam(None, {}, "F1 安全车", "en", None, knowledge=kb, scope=task)
            with patch("intel.knowledge.fia_documents", side_effect=OSError("offline")), \
                 patch("intel.knowledge.wikipedia_documents", return_value=[doc]) as search:
                team.search_knowledge(["deployment"])
                self.assertEqual(search.call_count, 1)
                self.assertEqual(team.online_sources[0]["status"], "failed")
                self.assertTrue(kb.discover("F1 安全车",task)["documents"][0]["existing"])
                team.search_knowledge(["deployment"])
                self.assertEqual(search.call_count, 2)
            record, = team.records.values()
            self.assertEqual(kb.passage(record["passage"])["source_url"], doc.url)
            self.assertEqual(kb.search("deployment"), [])
            self.assertEqual(len(kb.documents(task)), 1)
