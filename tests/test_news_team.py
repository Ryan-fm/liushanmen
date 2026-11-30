from unittest import TestCase
from unittest.mock import patch

from intel.chat_model import CodexChatModel
from intel.news_team import Check, Citation, Delegation, Findings, NewsTeam, Point, Review, Search
from intel.rules import InputError
from intel.sources import normalize, iso, now


class NewsTeamTests(TestCase):
    def run_team(self, *, quote="Gate B opens", empty=False, bad_summary=False):
        stages = []
        record = normalize({"title": "Gate B opens", "text": "The venue confirmed Gate B opens on Friday.",
                            "url": "https://example.test/venue", "published_at": iso(now())},
                           default_source="Venue bulletin", default_kind="public")
        def generate(settings, schema, instructions, context):
            if schema is Delegation:
                return Delegation(member_id=context["required_member"], task="Investigate gate opening")
            if schema is Search:
                return Search(query="venue gate B")
            if schema is Review:
                return Review(checks=[Check(claim_id="C1", verdict="supported", reason="The bulletin explicitly says so.",
                                            citations=[Citation(id="S1", quote=quote)])])
            if "verified" in context:
                return Findings(points=[Point(text="Gate B opens.", ids=["bad" if bad_summary else "C1"])], limitation="")
            return Findings(points=[Point(text="Gate B opens.", ids=["S1"])], limitation="")
        with patch("intel.news_team.ask", side_effect=generate), patch("intel.news_team.collect_sources",
                   return_value=([] if empty else [record], [])) as search:
            team = NewsTeam(CodexChatModel("/fixture", "fixture"), {}, "Venue news", "en",
                            lambda event, data: stages.append(data["phase"]) if event == "team_stage" else None)
            result = team.run()
            search.assert_called_once()
        return result, stages

    def test_native_team_delegates_and_synthesizes_cited_claim(self):
        result, stages = self.run_team()
        self.assertEqual(stages, ["reporter", "verifier", "synthesis"])
        self.assertEqual(result["points"][0]["ids"], ["C1"])
        self.assertEqual(result["checks"]["C1"]["citations"][0]["id"], "S1")

    def test_invalid_excerpt_cannot_feed_synthesis(self):
        result, _ = self.run_team(quote="made up quote")
        self.assertEqual(result["points"], [])
        self.assertEqual(result["checks"]["C1"]["verdict"], "insufficient")

    def test_empty_search_produces_evidence_gap(self):
        result, stages = self.run_team(empty=True)
        self.assertEqual(result["points"], [])
        self.assertNotIn("verifier", stages)
        self.assertTrue(result["limitation"])

    def test_unknown_final_claim_is_rejected(self):
        with self.assertRaises(InputError):
            self.run_team(bad_summary=True)
