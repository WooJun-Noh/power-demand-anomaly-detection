"""미세먼지 · 범죄 · 인구밀도 · 응급실 · 전기차 · 환율 · 회사 주가. 값은 지어냈다."""

import copy
import json
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import pandas as pd

from analyst.ask import facts, live, town, web
from facts import build
from part5_money import stocks
from tests.test_ask_money import money
from tests.test_ask_page import TODAY, full
from tests.test_live import FILES
from tests.test_live import T as NOW
from tests.test_town import fake as towns

YEARS = [str(y) for y in range(2020, 2026)]
STOCKS = {"날": "2026-12-23", "출처": "금융위원회 주식시세정보", "종목": {
    "삼성전자": ["KOSPI", 100000, 6000000, 1.0, -5.0, 60.0, 130.0], "SK하이닉스": ["KOSPI", 500000, 4000000, 2.0, -6.0, 100.0, 700.0],
    "한국전력": ["KOSPI", 27150, 174293, 9.3, -10.2, -43.8, 45.0], "쪼갠회사": ["KOSDAQ", 1000, 900, None, None, None, None]},
    "발전": {"한국전력": {str(p): (i * 7 % 11) - 5.0 for i, p in enumerate(pd.period_range("2020-02", "2026-11", freq="M"))}}}


def sheet(t):
    """가짜 동네 표에 있는 곳마다 지어낸 값."""
    ks = sorted(set(facts.keys(t)))
    people = t.t.groupby(facts.keys(t))["인구"].sum()
    dust = lambda n: {"측정소": 2, "해": {y: [n - i, 5, 20.0, 40.0, 360] for i, y in enumerate(YEARS)}}  # noqa: E731
    air = {k: dust(20 + i) for i, k in enumerate(sorted({k.split()[0] for k in ks} | {"서울", "부산", "충북"}))} | {"인천 부평구": dust(31), "인천 연수구": dust(28)}
    spots = {f"{r['시도']}|{r['시군구']}|{r['동']}": [126.7 + i / 50, 37.45] for i, r in t.t[t.t["동"].fillna("") != ""].iterrows()}
    months = {k: {y: [[9 - m if m < 6 else m - 6, 20.0] for m in range(12)] for y in YEARS} for k in air if " " not in k}
    months["부산"] = {y: [[20 if m == 2 else 0, 30.0] for m in range(12)] for y in YEARS}
    return {"미세먼지": {"해": YEARS, "곳": air, "달": months}, "면적": {"판": "면적_20251231", "곳": {k: 10.0 + i for i, k in enumerate(ks)}},
            "범죄": {"판": "범죄_20251231", "칸": ["모두", "강력범죄", "절도범죄", "폭력범죄", "지능범죄", "교통범죄"], "곳": {k: [int(people[k] / 50) + 100 * i, 1, 30 + i, 5, 6, 7] for i, k in enumerate(ks)}},
            "응급실": {"판": "응급_20251231", "곳": [["부평큰병원", "권역응급의료센터", "부평구", 126.7, 37.45]]}, "동": {"판": "상가_20260930", "곳": spots},
            "전기차": {"판": "전기차_20251231", "곳": {k: 1000 + i for i, k in enumerate(ks)}},
            "환율": {"판": "환율", "달": {str(p): 1100.0 + 5 * i for i, p in enumerate(pd.period_range("2020-01", "2025-12", freq="M"))}}}


class AnswerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_open import opened, rents  # noqa: PLC0415 — test_open도 이 파일의 값을 쓴다
        cls.data = full()
        with tempfile.TemporaryDirectory() as d:
            cls.data.town = town.Town(json.loads(json.dumps(towns(d))))
        cls.data.money = money()
        cls.data.live = live.Files()
        for k, v in FILES.items():
            cls.data.live.put(k, json.dumps(v))
        cls.data.live.put(facts.SHEET, json.dumps(sheet(cls.data.town)))
        cls.data.live.put("air.json", "")  # 지금 값이 없을 때. 있을 때는 test_air.py
        cls.data.live.put("ev/places.json", "")
        cls.data.live.put("ask/dust_days.json", "")  # 날마다의 값이 없을 때. 있을 때는 test_dust_days.py
        cls.data.live.put(facts.STOCKS, json.dumps(STOCKS))
        cls.data.live.put("ask/firm_ahead.json", "")
        cls.data.live.put("ask/firm_news.json", "")  # 기사와 공시가 없을 때. 있을 때는 test_firm_news.py
        cls.data.live.put("ask/open.json", json.dumps({k: v for k, v in opened().items() if k != "환율"}))
        cls.data.live.put("ask/rent.json", json.dumps(rents()))
        cls.real, web.now_kst = web.now_kst, lambda: NOW

    @classmethod
    def tearDownClass(cls):
        web.now_kst = cls.real

    def ask(self, q, data=None):
        r = web.reply(q, data or self.data, TODAY)
        json.dumps(r, allow_nan=False)
        return r

    def check(self, ok, *pairs):
        for q, want in pairs:
            r = self.ask(q)
            self.assertEqual(r["됨"], ok, f"{q} → {r['답']}")
            self.assertIn(want, r["답"], q)

    def test_air(self):
        self.check(True, ("부평구 미세먼지 줄었어?", "심한 날은 줄었습니다. 「나쁨」인 날이 2020~2022년에는 한 해 평균 30일, 2023~2025년에는 27일"), ("2023년 부평구 미세먼지 나쁨 며칠?", "「나쁨」인 날은 28일"),
                   ("미세먼지가 가장 심한 시도는?", "가장 많았던 곳은"), ("송도 미세먼지 심해?", "인천 연수구 값으로 답합니다"))
        self.check(False, ("어제 미세먼지 어땠어?", "날마다의 미세먼지 값을"), ("2012년 미세먼지", "2012년 미세먼지 자료는 없습니다"), ("2025년 3월 5일 미세먼지", "날마다의 미세먼지 값을"), ("2025년 겨울 미세먼지", "2026년 미세먼지 값이 아직"), ("지난달 미세먼지", "날마다의 미세먼지 값을"), ("지난주 수요랑 미세먼지 관계", "「미세먼지」"))

    def test_air_months(self):
        self.check(True, ("미세먼지 제일 심한 달은?", "가장 많은 달은 1월입니다. 한 해 평균 9일"), ("인천 미세먼지 언제 제일 심해?", "인천에서 초미세먼지가 「나쁨」인 날이 가장 많은 달은 1월"), ("미세먼지 가장 적은 달", "가장 적은 달은 7월"),
                   ("작년 봄에 미세먼지 어땠어", "2025년 봄 서울에서 초미세먼지가 「나쁨」인 날은 18일"), ("2024년 겨울 미세먼지", "「나쁨」인 날은 22일"), ("부평구 3월 미세먼지", "인천 전체로 답합니다. 인천에서 3월에"),
                   ("봄에 미세먼지가 가장 심한 지역은?", "가장 많은 시도는 부산입니다"), ("미세먼지 심한 계절", "가장 많은 계절은 겨울"), ("서울 미세먼지 심한 해가 언제야", "가장 많았던 해는"))
        old = json.loads(self.data.live.get(facts.SHEET)) if isinstance(self.data.live.get(facts.SHEET), str) else dict(self.data.live.get(facts.SHEET))
        air = {k: v for k, v in old["미세먼지"].items() if k != "달"}
        self.assertIn("달이나 계절로는", facts.air("미세먼지 제일 심한 달은?", self.data.town, {"미세먼지": air}, TODAY)["답"])

    def test_cars_said_apart(self):
        self.check(True, ("전기자동차 부평구에 몇 대나 있어", "등록되어 있습니다"), ("전기차 인천에 몇 대 있어?", "인천에 등록된 전기차는"))

    def test_air_two_years(self):
        self.check(True, ("작년이랑 재작년 서울 미세먼지 비교", "보다 1일 적습니다"), ("재작년 부평구 미세먼지", "2024년 인천 부평구에서"))

    def test_crime_does_not_judge_safety(self):
        self.check(True, ("부평구 범죄 얼마나 일어나?", "2025년 인천 부평구에서 일어난 범죄는"), ("연수구랑 부평구 중에 어디가 더 안전해?", "안전하거나 위험한 곳을 가려 드리지는 못하고"), ("송도 치안 어때?", "구와 시까지만 있어 인천 연수구 전체로"))
        self.assertIn("어느 동네가 위험한지는 알 수 없습니다", self.ask("부평구 절도 몇 건?")["답"])
        for q in ("전기 도둑 잡는 법", "가장 안전한 투자 방법은?"):
            self.assertNotIn("범죄", self.ask(q)["답"], q)

    def test_crime_and_density(self):
        r = self.ask("범죄율이랑 인구밀도 관계")
        self.assertTrue(r["됨"], r["답"])
        self.assertEqual(r["그래프"][0]["꼴"], "점")

    def test_density(self):
        people = self.data.town.t.groupby(facts.keys(self.data.town))["인구"].sum()["인천 부평구"]
        area = sheet(self.data.town)["면적"]["곳"]["인천 부평구"]
        self.check(True, ("부평구 인구밀도는?", f"1㎢에 {people / area:,.0f}명꼴로 삽니다(넓이 {area:,.1f}㎢"), ("부평구 면적", f"넓이는 {area:,.1f}㎢"), ("인구밀도가 가장 높은 시군구는?", "인구밀도가 가장 높은 곳은"))
        self.check(False, ("카페 밀도 높은 동네", "「밀도」"))

    def test_emergency(self):
        self.check(True, ("부평구에 응급실 어디 있어?", "부평큰병원(권역응급의료센터)"), ("인천에서 응급실 가기 어려운 지역", "응급실이 가장 먼 동네는"), ("부평1동에서 가까운 응급실", "가장 가까운 응급실은 부평큰병원"),
                   ("인천에서 응급실 가까운 동네", "응급실이 가장 가까운 동네는"))
        self.assertNotIn("0.0km", self.ask("인천에서 응급실 가까운 동네")["답"])
        self.assertIn("119", self.ask("부평구 응급실")["답"])
        self.check(True, ("강남구 응급실 어디 있어?", "서울 강남구에 있는 응급실은 1곳입니다"))

    def test_cars(self):
        self.check(True, ("부평구에 전기차 몇 대 등록돼 있어?", "인천 부평구에 1,0"), ("전기차가 가장 많은 지역은?", "전기차가 가장 많은 곳은"))
        a = self.ask("전기차 제일 많은 구 어디야")
        self.assertIn("전국의 구 가운데", a["답"])
        self.assertTrue(all(row.split("|")[1].strip().endswith("구") for row in a["줄"][2:] if row.startswith("| ")), a["줄"])

    def test_cars_per_people(self):
        """주민 수에 비한 대수. 다른 곳에서 타는 차가 몰려 등록된 곳은 빼고, 실제로 많이 타는 제주와 울릉도는 남긴다."""
        self.check(True, ("전기차 비율 제일 높은 곳", "주민 수에 비해 전기차가 가장 많은 곳은"), ("인구 대비 전기차 많은 시군구", "주민 100명에"), ("주민 수에 비해 전기차가 많은 곳은?", "주민 100명에"), ("전기차 비율 높은 시도", "시도 "))
        self.assertEqual(facts.borrowed({"부산 중구": 7.7, "제주 제주시": 5.9, "경북 울릉군": 7.3, "인천 연수구": 2.1}, 1.1), ["부산 중구"])

    def test_won(self):
        self.check(True, ("2025년 환율은 어땠어?", "2025년 원/달러 환율은"), ("코스피 급락했을 때 환율은 어땠어?", "가장 많이 떨어진"))
        self.check(False, ("지금 환율 얼마야?", "2025년 12월까지만"))
        self.check(False, ("지금 달러 얼마야", "마지막 값은 2025년 12월 마지막 날"))
        self.check(True, ("작년에 달러 제일 비쌌던 때", "2025년 달러가 가장 비쌌던 때는 2025년 12월"), ("2024년에 달러 제일 쌌던 때", "가장 쌌던 때는 2024년 1월"))

    def test_stock(self):
        self.check(True, ("삼성전자랑 하이닉스 중에 1년 수익률 높은 건?", "더 높은 종목은 SK하이닉스입니다"), ("한국전력 주가 어때?", "1년 사이 43.8% 떨어졌습니다. 12월 23일 종가는 27,150원"), ("한전 3년 주가", "3년 사이 45.0% 올랐습니다"),
                   ("삼성전자 사도 될까?", "앞으로 오를지는 알 수 없어"), ("시가총액 제일 큰 회사는?", "가장 큰 회사는 삼성전자"), ("쪼갠회사 주가", "비교하지 못합니다"), ("전력수요 늘면 발전회사 주가도 올라?", "상관계수는"))
        self.assertRegex(self.ask("SK하이닉스 시총 얼마야")["답"], r"^SK하이닉스의 시가총액은 [\d.,]+(?:조|억) 원입니다\. ")  # 물은 것이 첫 문장
        self.check(True, ("삼전 주가 최고가 언제였어", "가장 높거나 낮았던 때가 아니라 1년 사이의 변화로 답합니다"))
        self.check(False, ("한전 채용 언제 해", "「채용」"), ("없는회사 기업 주가", "찾지 못했습니다"))
        for q in ("코스피 요즘 어때?", "코스피랑 전력수요 관계 있어?", "삼성전자 공장 전력 사용"):
            self.assertNotIn("시가총액", self.ask(q)["답"], q)

    def test_without_files_it_says_so(self):
        d = copy.copy(self.data)
        d.live = live.Files()
        for k in (facts.SHEET, "air.json", "ev/places.json"):
            d.live.put(k, "")
        d.live.put(facts.STOCKS, "")
        for q in ("부평구 미세먼지 어때?", "부평구 범죄", "삼성전자 주가", "2025년 환율은?"):
            r = self.ask(q, d)
            self.assertFalse(r["됨"], q)
            self.assertIn("받지 못했습니다", r["답"], q)

    def test_offered_questions_are_answered(self):
        for q in facts.AIR_ASKS + facts.CRIME_ASKS + facts.ER_ASKS + facts.STOCK_ASKS:
            self.assertTrue(self.ask(q)["됨"], q)

    def test_page_loads_the_file(self):
        self.assertIn("analyst/ask/facts.py", re.sub(r"\s", "", Path("site/worker.js").read_text(encoding="utf-8")))

    def test_dust_against_other_places(self):
        """「심해?」에는 다른 곳보다 심한지부터, 「늘었어?」에는 늘었는지부터 답한다."""
        side = facts.standing(sheet(self.data.town)["미세먼지"]["곳"], "서울", "서울", YEARS)
        self.assertRegex(side, r"^서울은 다른 시도와 비교하면 초미세먼지가 .+ 2023~2025년에 한 해 평균 \d+일로, 시도 \d+곳 가운데")
        self.assertTrue(self.ask("서울 미세먼지 심한 편이야?")["한줄"].startswith("서울은 다른 시도와 비교하면"))
        self.assertTrue(self.ask("서울 미세먼지 늘었어?")["한줄"].startswith("서울에서 초미세먼지가 심한 날은"))
        a = self.ask("미세먼지 부평구가 연수구보다 심해?")["답"]
        self.assertTrue(a.startswith("초미세먼지는 인천 부평구가 더 심합니다. 「나쁨」인 날이 2023~2025년에 한 해 평균 인천 부평구 27일, 인천 연수구 24일"), a)
        self.assertIn("가장 많았던 해는 2020년", self.ask("서울 미세먼지 심한 해가 언제야")["한줄"])
        self.assertIn("가장 적었던 해는 2025년", self.ask("서울 미세먼지 제일 좋았던 해")["한줄"])


class PlaceTest(unittest.TestCase):
    def test_names(self):
        for a, b in (("경기도 수원시 장안구", "경기 수원시"), ("인천광역시 서구", "인천 서해구·검단구"), ("인천 영종구", "인천 제물포구·영종구"), ("전남광주통합특별시 목포시", "전남광주 목포시"), ("부산 진구", "부산 부산진구"), ("세종특별자치시", "세종 세종시"), ("서울", "")):
            self.assertEqual(facts.place(a), b)


class BuildTest(unittest.TestCase):
    def test_only_stations_with_every_year(self):
        """해마다 있던 측정소만 써야 측정소가 바뀐 것을 공기가 바뀐 것으로 읽지 않는다."""
        sides = ["서울", "부산", "대구", "인천", "대전", "울산", "경기", "강원", "충북", "충남", "전북", "경북"]
        rows = []
        for y in YEARS:
            for t in pd.date_range(f"{y}-01-01", f"{y}-12-31"):
                rows += [(s, s, "중구", str(i), f"{t:%Y%m%d}", 24 * 50.0, 24, 24 * (50.0 if t.month == 1 else 10.0), 24) for i, s in enumerate(sides)]
                if y > "2022":  # 새로 생긴 더러운 측정소
                    rows.append(("서울", "서울", "중구", "99", f"{t:%Y%m%d}", 24 * 200.0, 24, 24 * 200.0, 24))
        got = build.air(pd.DataFrame(rows, columns=["시도", "도시", "군구", "측정소코드", "날", "a", "an", "b", "bn"]))
        self.assertEqual([got["곳"]["서울 중구"]["해"][y][0] for y in YEARS], [31] * 6)
        self.assertEqual(got["곳"]["서울"]["측정소"], 1)
        self.assertEqual([x[0] for x in got["달"]["서울"]["2024"]], [31] + [0] * 11)
        self.assertEqual(got["달"]["서울"]["2025"][0], [31, 50.0])


class SaveTest(unittest.TestCase):
    def test_one_failure_keeps_the_rest(self):
        """한 자료를 못 받아도 옛것은 남고, 나머지는 그때그때 파일에 쓰인다."""
        seen = []
        with tempfile.TemporaryDirectory() as d:
            out, old = Path(d) / "out.json", Path(d) / "old.json"
            old.write_text(json.dumps({"나": {"판": "나_1", "값": 1}, "미세먼지": {"판": "먼지_20251231", "달": {}}}), encoding="utf-8")

            def get(pk, uddi, path):
                seen.append(out.exists())
                if pk == "2":
                    raise RuntimeError("막힘")
                Path(path).write_text("x", encoding="utf-8")
                return path

            plan = {"가": ("1", lambda f: {"값": 9}, "", 1), "나": ("2", lambda f: {"값": 9}, "", 1)}
            versions = lambda pk: [("먼지_20251231" if pk == build.AIR else f"판_{pk}", "u")]  # noqa: E731
            with mock.patch.object(build, "PLAN", plan), mock.patch.object(build.portal, "versions", versions), mock.patch.object(build.portal, "download", get), mock.patch.object(build.portal, "reachable", lambda: True):
                self.assertEqual(build.main(["--old", str(old), "--out", str(out)]), 1)
            got = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual((got["가"]["값"], got["나"]["값"], seen), (9, 1, [False, True]))


    def test_unreachable_machine_writes_nothing(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(build.portal, "reachable", lambda: False):
            out, old = Path(d) / "out.json", Path(d) / "old.json"
            for day, code in ((date.today(), 0), (date.today() - timedelta(days=20), 1)):
                old.write_text(json.dumps({"닿은 날": day.isoformat()}), encoding="utf-8")
                self.assertEqual(build.main(["--old", str(old), "--out", str(out)]), code)
            self.assertFalse(out.exists())


class StockBuildTest(unittest.TestCase):
    def test_split_is_not_a_fall(self):
        a = {"clpr": "50", "lstgStCnt": "1000"}
        self.assertEqual(stocks.change({"clpr": "60", "lstgStCnt": "1000"}, a), 20.0)
        self.assertIsNone(stocks.change({"clpr": "12", "lstgStCnt": "5000"}, a))
        self.assertIsNone(stocks.change(a, None))

    def test_monthly_skips_the_unfinished_month(self):
        d = pd.DataFrame({"값": [100.0, 110.0, 99.0, 50.0], "수": [10.0] * 4}, index=pd.to_datetime(["2026-09-30", "2026-10-30", "2026-11-30", "2026-12-10"]))
        self.assertEqual(stocks.monthly(d), {"2026-10": 10.0, "2026-11": -10.0})

    def test_year_range_and_weeks(self):
        days = pd.bdate_range("2025-12-29", "2026-12-29")
        d = pd.DataFrame({"값": [100.0] * len(days), "수": [10.0] * len(days)}, index=days)
        d.loc["2026-03-03", "값"], d.loc["2026-05-06", "값"] = 80.0, 150.0
        self.assertEqual(stocks.year_range(d), [150, "2026-05-06", 80, "2026-03-03"])
        d.loc["2026-12-01":, "수"] = 50.0  # 주식을 쪼갠 종목은 비운다
        self.assertIsNone(stocks.year_range(d))
        self.assertEqual([str(x.date()) for x in stocks.week_ends(days[days != "2026-12-25"])], ["2026-12-24", "2026-12-18"])
        x = lambda won: {"itmsNm": "가", "clpr": str(won), "lstgStCnt": "10"}  # noqa: E731
        self.assertEqual(stocks.weekly({"1": x(110)}, {"1": x(100)}, {"1": x(80)}), {"가": [10.0, 25.0]})
        self.assertEqual(stocks.weekly({"1": x(110)}, {}, {}), {"가": [None, None]})


if __name__ == "__main__":
    unittest.main()
