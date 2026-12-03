"""Agent 1's Google Places search with the API faked: paging, skips, duplicates, retries, resume."""
import support

import contextlib
import io
import os
import unittest
from unittest import mock

import agent1_scout
from common import read_rows

PAGE_1 = {"places": [
    {"id": "p1", "displayName": {"text": "Glow Salon"}, "formattedAddress": "1 CMH Rd, Indiranagar, Bengaluru 560038",
     "nationalPhoneNumber": "098450 11111", "websiteUri": "https://glowsalon.in/", "rating": 4.5,
     "userRatingCount": 120, "types": ["beauty_salon"], "businessStatus": "OPERATIONAL"},
    {"id": "p2", "displayName": {"text": "Glow Salon HSR"}, "websiteUri": "http://www.glowsalon.in/hsr"},  # same site
    {"id": "p3", "displayName": {"text": "No Site Salon"}},                                                  # no website
    {"id": "p4", "displayName": {"text": "Closed Salon"}, "websiteUri": "https://closed.in",
     "businessStatus": "CLOSED_PERMANENTLY"},
], "nextPageToken": "T2"}
PAGE_2 = {"places": [{"id": "p5", "displayName": {"text": "Page Two Spa"}, "websiteUri": "https://pagetwospa.com",
                      "formattedAddress": "HSR Layout, Bengaluru", "nationalPhoneNumber": "080 2222 3333"}]}
SEARCH = ["search", "--localities", "1", "--categories", "Salon & Spa", "--pages", "2", "--target", "10"]


class FakeResponse:
    def __init__(self, status, data=None):
        self.status_code, self._data, self.text = status, data or {}, "" if status == 200 else "busy"

    def json(self):
        return self._data


class PlacesSearchTests(unittest.TestCase):
    def setUp(self):
        support.reset_data()
        self.calls, self.sleeps, self.errors = [], [], []
        for p in (mock.patch.object(agent1_scout.requests, "post", self.fake_post),
                  mock.patch.object(agent1_scout.time, "sleep", self.sleeps.append),
                  mock.patch.dict(os.environ, {"GOOGLE_PLACES_API_KEY": "fake"}),
                  contextlib.redirect_stdout(io.StringIO())):
            p.__enter__()
            self.addCleanup(p.__exit__, None, None, None)

    def fake_post(self, url, json=None, timeout=None, headers=None):
        self.calls.append(json.get("pageToken"))
        if self.errors:
            return FakeResponse(self.errors.pop(0))
        return FakeResponse(200, PAGE_2 if json.get("pageToken") == "T2" else PAGE_1)

    def test_pages_skips_and_duplicates(self):
        agent1_scout.main(SEARCH)
        rows = read_rows()
        self.assertEqual([r["business_name"] for r in rows], ["Glow Salon", "Page Two Spa"])
        self.assertEqual(rows[0]["phone"], "+91 98450 11111")
        self.assertEqual(rows[0]["data_valid"], "yes")
        self.assertEqual(self.calls, [None, "T2"])

    def test_rerun_does_not_repeat_finished_queries(self):
        agent1_scout.main(SEARCH)
        self.calls.clear()
        agent1_scout.main(SEARCH)
        self.assertEqual(self.calls, [])                 # nothing paid for twice
        self.assertEqual(len(read_rows()), 2)

    def test_busy_api_is_retried(self):
        self.errors = [429, 503]
        agent1_scout.main(SEARCH)
        self.assertEqual(len(read_rows()), 2)
        self.assertEqual(self.sleeps[:2], [2, 4])

    def test_api_down_saves_and_stops_without_marking_the_query_done(self):
        self.errors = [503] * 10
        with self.assertRaises(SystemExit) as stop:
            agent1_scout.main(SEARCH)
        self.assertIn("run the same command again", str(stop.exception))
        self.assertEqual(self.sleeps, [2, 4, 8])
        self.assertFalse(agent1_scout.DONE_QUERIES.exists())
        self.errors = []
        agent1_scout.main(SEARCH)                        # the rerun picks the query up again
        self.assertEqual(len(read_rows()), 2)


if __name__ == "__main__":
    unittest.main()
