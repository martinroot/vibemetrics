"""Contract tests for the agent stats country report. No real ClickHouse needed."""
import pathlib
import sys
import unittest
from unittest import mock
from urllib.parse import urlsplit

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import app  # noqa: E402

REGISTRY = [{"id": "demo-site", "name": "Demo Site", "url": "https://demo.test"}]
METRICS = {
    "demo-site": {
        "events": 10, "pageviews": 8, "sessions": 6, "visitors": 5,
        "countries": [
            {"country_code": "US", "visitors": 3, "pageviews": 5, "sessions": 4},
            {"country_code": "DE", "visitors": 2, "pageviews": 3, "sessions": 2},
        ],
    }
}


class TestAgentCountryReport(unittest.TestCase):
    def setUp(self):
        self.projects_patch = mock.patch.object(app, "projects", return_value=REGISTRY)
        self.stats_patch = mock.patch.object(app.warehouse, "domain_stats", return_value=METRICS)
        self.stats_mock = self.stats_patch.start()
        self.projects_patch.start()
        self.addCleanup(self.projects_patch.stop)
        self.addCleanup(self.stats_patch.stop)

    def test_countries_per_domain_and_aggregate(self):
        result = app.agent_stats_query(urlsplit("/api/agent/stats?domains=demo.test&days=7"))
        item = result["stats"][0]
        self.assertEqual(item["countries"][0]["country_code"], "US")
        self.assertEqual(result["countries"][0]["country_code"], "US")
        self.assertEqual(result["countries"][0]["visitors"], 3)
        self.assertEqual(result["countries"][1]["visitors"], 2)

    def test_period_is_honoured(self):
        result = app.agent_stats_query(urlsplit(
            "/api/agent/stats?domains=demo.test&from=2026-11-01&to=2026-11-07"))
        self.assertEqual(result["period"], {"from": "2026-11-01", "to": "2026-11-07"})
        args = self.stats_mock.call_args.args
        self.assertEqual(args[1].isoformat(), "2026-11-01")
        self.assertEqual(args[2].isoformat(), "2026-11-07")

    def test_countries_can_be_omitted(self):
        result = app.agent_stats_query(urlsplit(
            "/api/agent/stats?domains=demo.test&days=7&countries=0"))
        self.assertNotIn("countries", result["stats"][0])
        self.assertNotIn("countries", result)


if __name__ == "__main__":
    unittest.main()
