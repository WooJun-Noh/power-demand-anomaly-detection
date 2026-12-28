"""기름값 받기(oil/build.py)와 답(analyst/ask/oil.py). 값은 지어냈다."""

import copy
import json
import re
import unittest
from datetime import date, timedelta
from pathlib import Path

from analyst.ask import live, oil, town, web
from oil import build
from tests.test_ask_page import TODAY
from tests.test_topic import TopicTest

SIDES = ["서울", "경기", "강원", "충북", "충남", "전북", "경북", "경남", "부산", "제주", "대구", "인천", "대전", "울산", "세종", "전남광주"]


class Fake:
    """오피넷 흉내. 시도 열여섯에 시군구 두 곳씩."""

    def __init__(self, day, blank=()):
        self.day, self.blank, self.asked = day, blank, []

    def __call__(self, path, ask):
        self.asked.append((path, ask))
        every = lambda head: [head | {"PRODCD": k, "PRICE": 1800 + n} for n, k in enumerate(build.KINDS)]  # noqa: E731
        shop = {"UNI_ID": "A1", "PRICE": 1739, "POLL_DIV_CD": "SKE", "OS_NM": "가나  주유소", "VAN_ADR": "인천 가구 십정동 1-2", "NEW_ADR": "인천 가구 백범로 567"}
        if path in self.blank:
            rows = []
        elif path == "avgSidoPrice":
            rows = [r for n, s in enumerate(["전국", *SIDES]) for r in every({"SIDOCD": f"{n:02}", "SIDONM": s})]
        elif path == "avgSigunPrice":
            rows = [r for n, g in enumerate("가나") for r in every({"SIGUNCD": f"{ask['sido']}0{n}", "SIGUNNM": f"{SIDES[int(ask['sido']) - 1]} {g}구"})]
        elif path == "dateAvgRecentPrice":
            end = date.fromisoformat(f"{ask['date'][:4]}-{ask['date'][4:6]}-{ask['date'][6:]}")
            rows = [r for i in range(7) for r in every({"DATE": f"{end - timedelta(days=i):%Y%m%d}"})]
        else:
            rows = [shop]
        return json.dumps({"RESULT": {"OIL": rows}})


class BuildTest(unittest.TestCase):
    day = date(2026, 12, 29)

    def run_once(self, old=None, limit=285, day=None, **kw):
        got = Fake(day or self.day, **kw)
        api = build.Opinet("비밀", limit, got, rest=0)
        return *build.build(api, old or {}, day or self.day), api, got

    def test_first_day(self):
        out, wrong, api, _ = self.run_once()
        self.assertFalse(wrong)
        self.assertEqual((len(out["시군구"]), len(out["휘발유"]), len(out["경유"])), (32, 32, 16))
        self.assertEqual(out["휘발유"]["인천 가구"]["곳"][0], [1739, "가나 주유소", "백범로 567", "십정동"])
        self.assertEqual(out["나라"]["2026-12-29"], [1800, 1801, 1802, 1803, 1804])
        self.assertGreater(len(out["나라"]), 7 * 150)
        long, *_ = self.run_once(limit=500)
        self.assertEqual(min(long["나라"]), "2021-01-01" if "2021-01-01" in long["나라"] else "")
        self.assertNotIn("비밀", json.dumps(out))

    def test_never_calls_more_than_allowed(self):
        out, _, api, got = self.run_once(limit=60)
        self.assertEqual((api.used, len(got.asked)), (60, 60))
        ready = {k for k, v in out["휘발유"].items()}
        out, _, _, got = self.run_once(out, 60, self.day + timedelta(days=1))  # 못 받은 곳이 먼저다
        self.assertEqual({v["날"] for k, v in out["휘발유"].items() if k not in ready}, {"2026-12-30"})

    def test_recent_weeks_and_a_year_ago_come_first(self):
        got = build.weeks({}, [], self.day)
        self.assertEqual(got[0], date(2026, 12, 28))
        self.assertTrue(any(358 <= (self.day - e).days <= 372 for e in got[9:12]))
        self.assertEqual(build.weeks({}, [str(got[0])], self.day)[0], got[1])

    def test_over_the_limit_keeps_what_was_there(self):
        old, *_ = self.run_once()
        out, wrong, api, _ = self.run_once(old, blank=("avgSidoPrice",))
        self.assertTrue(wrong)
        self.assertEqual(out["휘발유"], old["휘발유"])
        out, wrong, api, _ = self.run_once(old, blank=("lowTop10",), day=self.day + timedelta(days=1))
        self.assertIn("하루 한도", wrong)
        self.assertEqual(out["휘발유"], old["휘발유"])
        self.assertLess(api.used, 70)

    def test_broken_answers_do_not_show_the_key(self):
        api = build.Opinet("비밀", 5, lambda *a: "<html>", rest=0)
        self.assertIsNone(api.rows("avgSidoPrice"))
        self.assertEqual(api.used, 2)
