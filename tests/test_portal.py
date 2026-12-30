"""포털 자료를 떠보는 도구가 키를 찍지 않고, 정해 둔 곳만 부르는지."""

import unittest
from datetime import datetime

from facts import portal


class PortalTest(unittest.TestCase):
    def test_key_is_never_printed(self):
        for bad in ("비밀+키/=", "abc"):
            self.assertNotIn(bad, portal.look("apis:a/b?x=1", bad, get=lambda url, params, tries: f"{url} {params['serviceKey']} 끝"))

        def fail(url, params, tries):
            raise RuntimeError(f"HTTP 500 {params['serviceKey']}")
        self.assertNotIn("abc", portal.look("a/b", "abc", get=fail))

    def test_only_known_hosts(self):
        self.assertEqual(portal.split("odcloud:X/v1/y?page=1&cond[A::GTE]=2"), ("https://api.odcloud.kr/api/X/v1/y", {"page": "1", "cond[A::GTE]": "2"}))
        for bad in ("https://example.com/a", "other:a/b", "apis:../a", "a b"):
            self.assertRaises(ValueError, portal.split, bad)

    def test_known_ones_can_be_read(self):
        for spec in portal.known(datetime(2026, 12, 30, 1)).values():
            self.assertTrue(portal.split(spec)[1])


if __name__ == "__main__":
    unittest.main()
