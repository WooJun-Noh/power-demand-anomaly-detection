"""guard/ — 가짜 응답으로 시험."""
import unittest
from datetime import date, datetime, timedelta, timezone

from guard import health, wake

NOW = datetime(2026, 12, 30, 1, tzinfo=timezone.utc)
DAY = date(2026, 12, 29)


class Health(unittest.TestCase):
    def bad(self, ago=0, ends=None, got=None, **seen):
        fresh = {w: NOW for w in ["collect.yml", *health.DAILY]}
        status = {"bike": {"last_ok": (NOW - timedelta(hours=ago)).isoformat()}}
        got = {s.name for s in health.QUICK} if got is None else got
        return {n for n, b, _ in health.judge(status, {**fresh, **seen}, ends, DAY, got, NOW) if b}

    def test_judge(self):
        self.assertEqual(self.bad(), set())
        self.assertEqual(self.bad(ago=3), {"순간 자료"})
        self.assertEqual(self.bad(got={"bike"}), {"하루 묶음"})
        self.assertEqual(self.bad(**{"places.yml": None}), {"부동산 · 동네 · 인허가"})
        self.assertEqual(self.bad(ends=NOW + timedelta(days=10)), {"STORE_TOKEN"})
        self.assertEqual(self.bad(ends=NOW + timedelta(days=60)), set())

    def test_wake_only_when_old_and_idle(self):
        run = lambda ago, status="completed", end="success": {"status": status, "conclusion": end, "created_at": (NOW - timedelta(hours=ago)).isoformat()}
        self.assertTrue(wake.due([], 6, NOW))
        self.assertTrue(wake.due([run(7), run(20)], 6, NOW))
        self.assertFalse(wake.due([run(5)], 6, NOW))
        self.assertFalse(wake.due([run(7, "queued")], 6, NOW))
        self.assertTrue(wake.due([run(2, end="failure")], 6, NOW))

    def test_expiry(self):
        self.assertEqual(health.expiry("HTTP/2 200\nGithub-Authentication-Token-Expiration: 2027-12-26 08:00:00 UTC\n").year, 2027)
        self.assertIsNone(health.expiry("HTTP/2 200\n"))


if __name__ == "__main__":
    unittest.main()
