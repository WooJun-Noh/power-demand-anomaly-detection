"""guard/ — 가짜 응답으로 시험."""
import unittest
from datetime import date, datetime, timedelta, timezone

from guard import health

NOW = datetime(2026, 12, 30, 1, tzinfo=timezone.utc)
DAY = date(2026, 12, 29)


class Health(unittest.TestCase):
    def bad(self, ago=0, ends=None, got=None, mark="ok", **seen):
        fresh = {w: NOW for w in ["collect.yml", *health.DAILY]}
        status = {"bike": {"last_ok": (NOW - timedelta(hours=ago)).isoformat()}}
        mark = {"at": NOW, "through": DAY} if mark == "ok" else mark
        got = {s.name for s in health.QUICK} if got is None else got
        return {n for n, b, _ in health.judge(status, {**fresh, **seen}, ends, DAY, got, mark, NOW) if b}

    def test_judge(self):
        self.assertEqual(self.bad(), set())
        self.assertEqual(self.bad(ago=3), {"순간 자료"})
        self.assertEqual(self.bad(got={"bike"}), {"하루 묶음"})
        self.assertEqual(self.bad(**{"places.yml": None}), {"부동산 · 동네 · 인허가"})
        self.assertEqual(self.bad(ends=NOW + timedelta(days=10)), {"STORE_TOKEN"})
        self.assertEqual(self.bad(ends=NOW + timedelta(days=60)), set())

    def test_laptop_must_be_recent_and_complete(self):
        self.assertEqual(self.bad(mark=None), set())  # 표시를 쓰지 않으면 보지 않는다
        self.assertEqual(self.bad(mark={"at": NOW - timedelta(days=4), "through": DAY}), {"노트북 백업"})
        self.assertEqual(self.bad(mark={"at": NOW, "through": DAY - timedelta(days=4)}), {"노트북 백업"})

    def test_reads_last_mark_and_skips_other_comments(self):
        body = '백업 {"at": "2026-12-2%d T21:00:00+09:00", "through": "2026-12-2%d"}'.replace("d T", "dT")
        m = health.laptop([{"body": body % (9, 8)}, {"body": body % (7, 6)}, {"body": "메모"}, {"body": "백업 깨짐"}])
        self.assertEqual(m["through"], date(2026, 12, 28))
        self.assertIsNone(health.laptop([]))

    def test_expiry(self):
        self.assertEqual(health.expiry("HTTP/2 200\nGithub-Authentication-Token-Expiration: 2027-12-26 08:00:00 UTC\n").year, 2027)
        self.assertIsNone(health.expiry("HTTP/2 200\n"))


if __name__ == "__main__":
    unittest.main()
