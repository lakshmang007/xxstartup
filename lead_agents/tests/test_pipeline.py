"""End to end on fake local websites: Agents 1-3 for real, Agent 4 with Claude's HTTP endpoint faked."""
import support

import contextlib
import io
import json
import os
import unittest
from unittest import mock

import anthropic
import httpx

import agent1_scout
import agent2_analyst
import agent3_ranker
import agent4_reviewer
import config
from common import read_rows, write_rows

state = {}


def by_name():
    return {r["business_name"]: r for r in read_rows()}


def setUpModule():
    support.reset_data()
    leads, state["urls"], state["servers"] = support.start_fake_sites()
    with contextlib.redirect_stdout(io.StringIO()):
        agent1_scout.main(["import", str(leads), "--source", "test"])
        agent1_scout.main(["inspect", "--workers", "3"])
        state["eligible_before_agent2"] = [r["business_name"] for r in agent3_ranker.rank(read_rows())
                                           if r["eligible"] == "yes"]
        agent2_analyst.main(["--workers", "3"])
        agent3_ranker.main([])


def tearDownModule():
    for srv in state.get("servers", []):
        srv.shutdown()
        srv.server_close()


class PipelineTests(unittest.TestCase):
    def test_duplicate_website_is_imported_once(self):
        self.assertNotIn("Duplicate Bakery", by_name())
        self.assertEqual(len(by_name()), 7)

    def test_platforms(self):
        got = {name: r["platform"] for name, r in by_name().items()}
        self.assertEqual(got, {
            "Sweet Crumbs Bakery": "WordPress", "Ananya Boutique": "Shopify", "Smile Dental Clinic": "Wix",
            "Parked Co": "None", "Robots Blocked": "Unknown", "Insta Only Salon": "None", "Dead Site": "None"})

    def test_manual_work_and_automation_signals(self):
        rows = by_name()
        bakery, boutique, clinic = rows["Sweet Crumbs Bakery"], rows["Ananya Boutique"], rows["Smile Dental Clinic"]
        for col in ("has_whatsapp", "has_phone_ordering", "has_pdf_catalog", "has_upi_manual"):
            self.assertEqual(bakery[col], "yes", col)
        self.assertEqual(boutique["has_online_cart"], "yes")
        self.assertEqual(clinic["has_form_or_sheet_ordering"], "yes")

    def test_identity_and_freshness(self):
        bakery = by_name()["Sweet Crumbs Bakery"]
        self.assertEqual(bakery["named_person"], "Priya Sharma")
        self.assertIn("+91 98450 12345", bakery["phone_on_site"])
        self.assertIn("/diwali-hampers/", bakery["last_update_what"])
        self.assertEqual(bakery["score_recent_update"], "5")

    def test_ranking(self):
        ranked = sorted((r for r in read_rows() if r["eligible"] == "yes"), key=lambda r: int(r["rank_overall"]))
        self.assertEqual([r["business_name"] for r in ranked],
                         ["Sweet Crumbs Bakery", "Smile Dental Clinic", "Ananya Boutique"])
        self.assertTrue((support.DATA / "shortlist.md").exists())

    def test_nothing_is_eligible_before_agent2_reads_the_sites(self):
        self.assertEqual(state["eligible_before_agent2"], [])


class ReviewerTests(unittest.TestCase):
    """Agent 4. Claude's API is replaced by a local function, so no key or money is needed."""

    def setUp(self):
        rows = read_rows()
        for r in rows:
            for col in ("ai_demo_fit", "ai_review", "ai_category_check", "ai_reviewed_at"):
                r[col] = ""
            r["notes"] = "Called owner, call back Monday" if r["business_name"] == "Ananya Boutique" else ""
        write_rows(rows)
        self.sent = []
        out = contextlib.redirect_stdout(io.StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def run_with(self, handler):
        real = anthropic.Anthropic
        client = lambda **kw: real(api_key="test", http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kw)
        with mock.patch.object(agent4_reviewer.anthropic, "Anthropic", client):
            agent4_reviewer.main(["--top", "5", "--workers", "2"])

    def reply(self, request, refusal=False, text=None):
        body = json.loads(request.content)
        self.sent.append((request.headers, body))
        review = {"manual_work": ["takes cake orders on WhatsApp"], "demo_ideas": ["online order form with Razorpay"],
                  "red_flags": [], "category_ok": True, "suggested_category": "", "demo_fit": 5,
                  "summary": "Busy bakery taking orders by WhatsApp and phone."}
        content = [] if refusal else [{"type": "text", "text": text if text is not None else json.dumps(review)}]
        return httpx.Response(200, json={
            "id": "msg_test", "type": "message", "role": "assistant", "model": body["model"], "content": content,
            "stop_reason": "refusal" if refusal else "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 3000, "output_tokens": 250}})

    def test_request_shape_refusal_and_own_notes(self):
        self.run_with(lambda req: self.reply(req, refusal="Smile Dental" in req.content.decode()))
        headers, body = next((h, b) for h, b in self.sent if "Sweet Crumbs" in b["messages"][0]["content"])
        self.assertIn(agent4_reviewer.FALLBACK_BETA, headers.get("anthropic-beta", ""))
        self.assertEqual(body["model"], config.REVIEW_MODEL)
        self.assertEqual(body["fallbacks"], "default")
        self.assertEqual(body["output_config"]["effort"], config.REVIEW_EFFORT)
        self.assertIn("<page url=", body["messages"][0]["content"])

        rows = by_name()
        self.assertEqual(rows["Sweet Crumbs Bakery"]["ai_demo_fit"], "5")
        self.assertTrue(rows["Sweet Crumbs Bakery"]["notes"].startswith("AI: "))
        self.assertTrue(rows["Smile Dental Clinic"]["ai_review"].startswith("No review (stop reason: refusal)"))
        self.assertEqual(rows["Ananya Boutique"]["notes"], "Called owner, call back Monday")
        self.assertEqual(len(self.sent), 3)  # only the eligible sites

    def test_a_bad_reply_skips_the_site_and_the_run_finishes(self):
        self.run_with(lambda req: self.reply(req, text="this is not JSON"))
        self.assertTrue(all(not r["ai_demo_fit"] for r in read_rows()))

    def test_missing_api_key_stops_with_a_clear_message(self):
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(SystemExit) as stop:
            agent4_reviewer.main(["--top", "5", "--workers", "2"])
        self.assertIn("ANTHROPIC_API_KEY", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
