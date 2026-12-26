"""guard/ — 가짜 응답으로 시험."""
import json
import unittest
from datetime import datetime, timedelta, timezone

from guard import health


class Health(unittest.TestCase):
    now = datetime(2026, 12, 26, 12, tzinfo=timezone.utc)

    def judge(self, ago=0, ends=None, **seen):
        fresh = {w: self.now for w in ["collect.yml", *health.DAILY]}
        status = {"bike": {"last_ok": (self.now - timedelta(hours=ago)).isoformat()}}
        return health.judge(status, {**fresh, **seen}, ends, self.now)

    def test_judge(self):
        self.assertFalse(any(self.judge().values()))
        self.assertTrue(self.judge(ago=3)["snapshots"])
        self.assertIn("places.yml", self.judge(**{"places.yml": None})["daily"])
        self.assertTrue(self.judge(ends=self.now + timedelta(days=10))["keys"])
        self.assertFalse(self.judge(ends=self.now + timedelta(days=60))["keys"])

    def test_expiry(self):
        self.assertEqual(health.expiry("HTTP/2 200\nGithub-Authentication-Token-Expiration: 2027-12-26 08:00:00 UTC\n").year, 2027)
        self.assertIsNone(health.expiry("HTTP/2 200\n"))

    def test_send_fails_loudly_only_on_problem(self):
        seen = []

        def call(url, body=None, key=None):
            seen.append(url)
            return json.dumps({"ping_url": "https://hc-ping.com/1"})
        health.send({"keys": "", "daily": "실패"}, "k", call)
        self.assertEqual([u for u in seen if "ping" in u], ["https://hc-ping.com/1", "https://hc-ping.com/1/fail"])


if __name__ == "__main__":
    unittest.main()
