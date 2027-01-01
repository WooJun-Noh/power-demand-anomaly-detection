"""기름값 받기(oil/build.py)와 답(analyst/ask/oil.py). 값은 지어냈다."""

import copy
import json
import tempfile
import unittest
from unittest import mock
from datetime import date, datetime, timedelta
from pathlib import Path

from analyst.ask import live, oil, ready, town, web
from oil import build
from tests.test_ask_page import TODAY, full
from tests.test_town import fake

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
            rows = [r for n, g in enumerate("가나") for r in every({"SIGUNCD": f"{ask['sido']}0{n}", "SIGUNNM": "세종시" if SIDES[int(ask['sido']) - 1] == "세종" and g == "나" else f"{SIDES[int(ask['sido']) - 1]} {g}구"})]  # 세종은 시도 없이 온다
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
        self.assertEqual(min(long["나라"]), "2020-12-29")  # 2021년 첫 주가 걸친 데까지
        self.assertNotIn("비밀", json.dumps(out))

    def test_sejong_comes_without_its_province(self):
        out, wrong, *_ = self.run_once(old={"시군구": {"세종시": {"날": "2026-12-28", "값": [1] * 5}}})
        self.assertFalse(wrong)
        self.assertIn("세종 세종시", out["휘발유"])
        self.assertIn("세종 세종시", out["시군구"])
        self.assertNotIn("세종시", out["시군구"])

    def test_a_surprise_keeps_what_came_before(self):
        with mock.patch.object(build, "station", side_effect=IndexError("비밀")):
            out, wrong, *_ = self.run_once()
        self.assertEqual(wrong, "받다가 멈춤: IndexError")
        self.assertEqual(len(out["시군구"]), 32)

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


def sheet(t):
    """동네 표에 있는 시군구마다 지어낸 값."""
    ks = sorted(oil.keys(t, t.t.index))
    days = [str(date(2026, 10, 1) + timedelta(days=i)) for i in range((TODAY - date(2026, 10, 1)).days + 1)]
    v = lambda x: [x, x - 10, x - 300, x - 600, x + 400]  # noqa: E731
    return {
        "나라": {**{str(TODAY.replace(year=TODAY.year - 1) + timedelta(days=i)): v(1700) for i in range(-6, 1)}, **{d: v(1900 if d < "2026-12" else 1800) for d in days}},
        "시도": {str(TODAY): {k: v(1790 + n) for n, k in enumerate(sorted({k.split()[0] for k in ks}))}},
        "시군구": {k: {"날": str(TODAY), "값": v(1770 + n)} for n, k in enumerate(ks)},
        "휘발유": {k: {"날": str(TODAY), "곳": [[1700 + n, f"{k.split()[1]}주유소", "큰길 1", "송도동"], [1750 + n, "둘째주유소", "큰길 2", "부평동"]]} for n, k in enumerate(ks)},
        "경유": {"인천": {"날": str(TODAY), "곳": [[1690, "연수경유", "큰길 3", "송도동", "연수구"]]}},
        "빈 주": [],
    }


class AnswerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            raw = json.loads(json.dumps(fake(d), allow_nan=False))
        cls.data = full()
        cls.data.town = town.Town(raw)
        cls.data.live = live.Files()
        cls.sheet = sheet(cls.data.town)
        cls.data.live.put(oil.SHEET, json.dumps(cls.sheet))

    def ask(self, q, data=None):
        return web.reply(q, data or self.data, TODAY)

    def check(self, done, *pairs):
        for q, want in pairs:
            r = self.ask(q)
            self.assertEqual(r["됨"], done, (q, r["답"]))
            self.assertIn(want, r["답"], q)

    def test_cheapest(self):
        self.check(True, ("부평구에서 제일 싼 주유소는?", "가장 싼 주유소는 부평구주유소입니다"), ("인천에서 제일 싼 주유소", "인천에서 휘발유가 가장 싼 주유소는"), ("송도 싼 주유소", "스무 곳 가운데"),
                   ("연수구 경유 싼 주유소", "연수경유"), ("부평구 경유 제일 싼 주유소", "인천 전체로 답합니다"), ("차에 기름 넣어야 되는데 부평구 어디가 싸?", "부평구주유소"), ("부평구 LPG 싼 주유소", "평균값으로 답합니다"))
        self.assertIn("오피넷", self.ask("부평구에서 제일 싼 주유소는?")["출처"])
        self.check(True, ("오늘 주유소 기름값", "그곳에서 가장 싼 주유소를 찾아 드립니다"))
        self.check(False, ("주유소 어디가 싸", "어느 지역인지"), ("우리 동네 싼 주유소", "어느 지역인지"), ("부평구 비싼 주유소", "비싼 주유소는 자료에 없고"))

    def test_highway_only_stations_are_not_offered_first(self):
        d, s = copy.copy(self.data), copy.deepcopy(self.sheet)
        s["휘발유"]["인천 부평구"]["곳"].insert(0, [1500, "대보건설(주) 부평(서울방향)주유소", "큰길 9", "부평동"])
        s["휘발유"]["인천 연수구"]["곳"] = [[1500, "연수(서울)주유소", "큰길 9", "송도동"]]
        d.live = live.Files()
        d.live.put(oil.SHEET, json.dumps(s))
        got = self.ask("부평구에서 제일 싼 주유소는?", d)["답"]
        self.assertIn("가장 싼 주유소는 부평구주유소입니다", got)
        self.assertIn("그 가운데 가장 싼 곳은 대보건설(주) 부평(서울방향)주유소(1,500원)", got)
        self.assertIn("다만 고속도로를 달리는 쪽에서만", self.ask("연수구에서 제일 싼 주유소는?", d)["답"])
        self.assertNotIn("고속도로", self.ask("부평구에서 제일 싼 주유소는?")["답"])

    def test_missing_towns_are_told(self):
        d, s = copy.copy(self.data), copy.deepcopy(self.sheet)
        s["휘발유"].pop("인천 부평구")
        d.live = live.Files()
        d.live.put(oil.SHEET, json.dumps(s))
        self.assertIn("인천 부평구의 주유소는 아직 받지 못해", self.ask("인천에서 제일 싼 주유소", d)["답"])
        r = self.ask("부평구 싼 주유소", d)
        self.assertFalse(r["됨"])
        self.assertIn("아직 받지 못했습니다", r["답"])

    def test_average(self):
        self.check(True, ("휘발유 요즘 얼마야?", "평균 1리터에 1,800원"), ("요즘 기름값 어때", "경유는 1,790원"), ("부평구 기름값", "전국 평균(1,800원)"), ("경유가 휘발유보다 비싸?", "경유는 휘발유보다 1리터에 10원 쌉니다"),
                   ("부평구랑 연수구 기름값 어디가 싸?", "쌉니다"), ("인천에서 기름값 제일 싼 구는?", "인천에서 휘발유 평균값이 가장 싼 곳은"), ("기름값 제일 비싼 시도는?", "가장 비싼 시도는"))

    def test_then(self):
        self.check(True, ("기름값 지난달보다 내렸어?", "지난달 평균보다 1리터에 100원 내렸습니다"), ("작년보다 기름값 올랐어?", "1년 전보다 1리터에 100원 올랐습니다"), ("한 달 전보다 경유 올랐어?", "경유는 한 달 전보다"),
                   ("11월 휘발유 얼마였어", "11월에 휘발유는 전국 평균 1리터에 1,900원"), ("부평구 기름값 지난달보다 내렸어?", "지난 값은 없어 전국 평균으로"), ("휘발유 제일 비쌌던 때 언제야", "2026년 10월 1일부터"))
        self.check(False, ("2022년 휘발유 얼마였어", "아직 자료에 없습니다"), ("내일 기름값 오를까", "알 수 없습니다"), ("기름값 왜 내렸어", "왜 움직였는지는"))
        self.check(True, ("휘발유 1850원 넘은 적 있어?", "61일 있습니다. 마지막은 2026년 11월 30일"), ("휘발유 2000원 넘은 적 있어?", "날은 없습니다"), ("기름 5만원 넣으면 몇 리터야", "휘발유 약 27.8리터"), ("디젤 가격", "경유는 평균 1리터에 1,790원"))

    def test_diesel_above_petrol(self):
        s = {"처음": "2026-12-01", "나라": {f"2026-12-{n:02}": [1800, 1790 + (20 if n == 7 else 0), 0, 0, 0] for n in range(1, 20)}}
        with mock.patch.object(oil, "solid", return_value="2026-12-01"), mock.patch.object(oil, "line", return_value=None):
            self.assertIn("경유가 휘발유보다 비싼 날은 1일 있습니다. 마지막은 2026년 12월 7일입니다", oil.crossed("", s)["답"])
            s["나라"]["2026-12-07"][1] = 1795
            self.assertIn("없었습니다", (got := oil.crossed("", s)["답"]))
            self.assertIn("가장 가까웠던 날은 2026년 12월 7일로, 경유가 5원 쌌습니다", got)
        self.check(True, ("경유가 휘발유보다 비싼 적 있어?", "경유가 휘발유보다 비싼 날은"))

    def test_is_it_over_that_price(self):
        """「2000원」을 2000년으로 읽지 않고, 넘는지를 먼저 말한다."""
        self.check(True, ("휘발유 1600원 넘어?", "평균은 1리터에 1,800원으로 1,600원을 넘습니다"), ("휘발유 2000원 넘어?", "2,000원을 넘지 않습니다"), ("휘발유 1900원 아래야?", "1,900원보다 쌉니다"),
                   ("휘발유 1800원 넘어?", "1,800원과 같습니다"), ("부평구 휘발유 2000원 넘어?", "부평구 주유소의 휘발유 평균은"))

    def test_shown_answer_is_made_ahead_from_the_folder(self):
        """첫 화면의 예시 질문은 data 브랜치를 받아 둔 폴더의 파일을 읽어 미리 셈한다."""
        q = "부평구에서 제일 싼 주유소는?"
        with tempfile.TemporaryDirectory() as d:
            for text, want in (("", False), (json.dumps(self.sheet), True)):
                (Path(d) / oil.SHEET).parent.mkdir(exist_ok=True)
                (Path(d) / oil.SHEET).write_text(text, encoding="utf-8")
                self.assertEqual(q in ready.build(copy.copy(self.data), datetime(TODAY.year, TODAY.month, TODAY.day, 12), d)["답"], want)  # 못 한 답은 담지 않는다

    def test_other_questions_are_left_alone(self):
        for q in ("부평구에 주유소 몇 곳 있어?", "주유소가 제일 많은 동네", "석유 발전 비중", "경유지 추천", "기름값이랑 전력수요 관계", "유가 어때", "인천에서 제일 싼 동네"):
            self.assertIsNone(oil.reply(q, self.data, TODAY), q)

    def test_without_the_file_it_says_so(self):
        d = copy.copy(self.data)
        d.live = live.Files()
        d.live.put(oil.SHEET, "")
        self.assertIn("받지 못했습니다", self.ask("휘발유 얼마야", d)["답"])

    def test_offered_questions_and_page(self):
        for q in oil.ASKS:
            self.assertTrue(self.ask(q)["됨"], q)
        self.assertIn('"analyst/ask/oil.py"', Path("site/worker.js").read_text(encoding="utf-8"))
