"""여러 자료를 엮거나, 없는 자료를 가까운 자료로 바꾸거나, 무엇이 없는지 말해야 하는 질문. 값은 지어냈다."""

import copy
import json
import re
import tempfile
import unittest

import pandas as pd

from analyst.ask import live, topic, town, web
from part5_money import realty
from tests.test_moves import sheet as moved
from tests.test_ask_money import money
from tests.test_ask_page import TODAY, full
from tests.test_company import SHEET as DART
from tests.test_facts import STOCKS, sheet
from tests.test_live import FILES
from tests.test_live import T as NOW
from tests.test_town import DONGS
from tests.test_town import fake as towns
from tests.test_town_stats import sheet as stats_sheet


class TopicTest(unittest.TestCase):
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
        for k in ("parking.json", "library.json", "office.json", "airport.json", "bike.json", "ask/around.json"):
            cls.data.live.put(k, "")
        cls.data.live.put("ask/facts.json", json.dumps(sheet(cls.data.town)))
        cls.data.live.put("dashboard/stocks.json", json.dumps(STOCKS))
        cls.data.live.put("ask/moves.json", json.dumps(moved()))
        cls.data.live.put("ask/town_stats.json", json.dumps(stats_sheet()))
        cls.data.live.put("ask/season.json", "")
        cls.data.live.put("ask/price_week.json", "")
        cls.data.live.put("ask/firm_news.json", "")
        cls.data.live.put("ask/firm_ahead.json", "")
        cls.data.live.put("ask/dart.json", json.dumps(DART))
        cls.data.live.put("ask/open.json", json.dumps(opened()))
        cls.data.live.put("ask/rent.json", json.dumps(rents()))
        cls.real, web.now_kst = web.now_kst, lambda: NOW

    @classmethod
    def tearDownClass(cls):
        web.now_kst = cls.real

    def ask(self, q, today=TODAY):
        r = web.reply(q, self.data, today)
        json.dumps(r, allow_nan=False)
        return r

    def check(self, ok, *pairs):
        for q, want in pairs:
            r = self.ask(q)
            self.assertEqual(r["됨"], ok, f"{q} → {r['답']}")
            self.assertIn(want, r["답"], q)

    def test_competition_is_people_per_shop(self):
        """주민 ÷ 가게. 인천 송도3동은 50,000명에 카페 300곳."""
        n = {d[3]: d[4] / d[7] for d in DONGS if d[1] == "인천광역시" and d[7] and d[4] >= 5000}
        worst = max(n, key=n.get)
        for q in ("인천에서 카페 경쟁이 덜한 동네는?", "인천에 카페 차리려는데 어느 동네가 좋아?", "인천에서 인구 대비 카페가 적은 곳"):
            r = self.ask(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(f"{worst}입니다. 주민 {n[worst]:,.0f}명에 한 곳꼴", r["답"], q)
        self.check(True, ("부평1동에 카페 차리면 괜찮을까?", "부평1동에는 카페가 500곳 있고, 주민은 30,000명입니다. 주민 60명에 한 곳꼴"), ("임대료 싸고 카페 경쟁 덜한 동네 인천에서", "임대료 자료는 없어"))
        self.assertIn("장사가 될지는 이 숫자만으로 알 수 없습니다", self.ask("부평1동에 카페 열면 버틸까?")["답"])

    def test_other_conditions_are_not_swallowed(self):
        """개업 수나 집값을 함께 물으면 경쟁이 덜한 곳으로 답하지 않는다."""
        for q in ("카페 개업 많고 집값 싼 동네", "카페 폐업 많은 동네"):
            self.assertNotIn("한 곳꼴", self.ask(q)["답"], q)

    def test_near_data_is_used_and_said(self):
        self.check(True, ("인천에서 유동인구 많은 동네", "그곳에 사는 사람 수로 답합니다"), ("부평구랑 연수구 중에 40대가 더 많이 유입되는 곳은?", "나이대마다 나눈 값은 없어 모든 나이로 답합니다. 최근 1년 동안 이사로 사람이 더 많이 늘어난 곳은 인천 연수구입니다."),
                   ("어제보다 오늘 홍대에 사람이 더 많아?", "지난 때의 값은 남겨 두지 않아"))
        self.assertIn("그곳에 사는 사람 수로", self.ask("인천에서 유동인구 많은 동네")["알림"])
        self.check(False, ("송도 유동인구", "지나다니는 사람 수는 없습니다"))

    def test_people_introduce_themselves(self):
        self.assertEqual(self.ask("대학생인데 송도에 사람 얼마나 살아?")["한줄"], self.ask("송도에 사람 얼마나 살아?")["한줄"])

    def test_age_edges(self):
        self.check(True, ("고령인구 비율이 가장 높은 시군구는?", "65세 이상 주민의 비율이 가장 높은 곳은"), ("60세 이상 비율이 가장 높은 시군구는?", "60세 이상 비율이 가장 높은 시군구는"), ("송도에 60세 이상 몇 명 살아?", "60세 이상은 12,000명"))

    def test_ward_weather_uses_the_city(self):
        self.check(True, ("강동구 내일 비 와?", "강동구에는 기상청 관측 지점이 없어 서울 값으로 답합니다"), ("내일 우산 필요해? 역삼동이야", "역삼동에는 기상청 관측 지점이 없어 서울 값으로"))
        self.assertNotIn("관측 지점이 없어", self.ask("내일 서울 비 와?")["답"])

    def test_missing_data_is_named(self):
        self.check(False, ("우리 구 복지 예산 적절해?", "어느 곳의 예산인지"), ("대학 등록금 비교해 줘", "등록금과 입학 점수"),
                   ("배당 언제 들어와?", "어느 회사인지"),
                   ("지금 송도에 사람 많이 몰려?", "실시간 인구는 서울시가"), ("지금 부평역 사람 많아?", "실시간 인구는 서울시가"))

    def test_offered_questions_are_answered(self):
        """「대신 이것은 답할 수 있습니다」라고 내민 질문은 정말 답이 나와야 한다."""
        for q in {q for *_, asks in topic.NONE for q in asks if not re.search("강남구|시군구|출국장|공항|월급|물가|휴양림|도서관|박물관|축제|바람|빈집|어린이집|가볼 만한", q)}:
            self.assertTrue(self.ask(q)["됨"], q)

    def test_ideas_say_they_are_general(self):
        self.check(True, ("유동인구 많은 곳이 무조건 좋은 거야?", "일반적인 설명이고"), ("배달집 하려는데 주거인구랑 직장인구 중 뭐가 중요해?", "일반적인 설명이고"), ("코스피랑 코스닥 차이가 뭐야?", "코스닥은 중소기업과 기술 기업"))

    def test_chargers(self):
        r = self.ask("인구에 비해 충전기가 부족한 지역은?")
        people = sum(d[4] for d in DONGS if d[2] == "부평구")
        self.assertTrue(r["됨"], r["답"])
        self.assertIn(f"인천 부평구입니다. 충전기 한 대에 주민 {people:,}명꼴", r["답"])

    def test_power_and_price(self):
        self.check(True, ("이번 겨울 전력수요 제일 높을 때가 언제쯤일까?", "겨울"))
        self.check(True, ("이번 겨울 최대수요 기록 깰까", "기록을 깰지는 아직 예측하지 못합니다"), ("올겨울 최대수요 몇 MW까지 갈까", "겨울 최고는"))
        d = copy.copy(self.data)
        t = pd.date_range("2025-11-01", "2026-11-30 23:00", freq="h")
        d.smp = pd.DataFrame({"SMP": 100.0 + 30 * (t.month == 8) + 10 * (t.month == 9), "예측수요": 61000.0}, index=t)
        self.assertIn("2026년 8월입니다. 한 달 평균이 앞 달의 100.0원/kWh에서 130.0원/kWh로 30.0원 올랐습니다", web.reply("최근 1년 사이 SMP가 가장 많이 오른 달은 언제야?", d, TODAY)["답"])
        self.assertIn("전력수요가 늘어난", self.ask("수요 많은 날은 SMP도 비싸?")["답"])
        r = self.ask("전력수요가 늘면 SMP도 무조건 올라?")
        self.assertIn("평일보다 전력수요가 늘어난", r["답"])
        self.assertIn(re.search(r"오른 날은 (\d+)%", r["답"])[1], r["답"])


def lease(jibun, won, deposit=1000, area=30, contract="신규", day="20261105"):
    return {"ymd": day, "dong": "가동", "jibun": jibun, "apt": "집", "area": str(area), "deposit": str(deposit), "monthly": str(won), "contract": contract}


class RentTest(unittest.TestCase):
    def test_only_small_market_rents(self):
        rows = [lease("1", w) for w in (40, 50, 60)] + [lease("2", 8)] * 3  # 2번은 공공임대로 보이는 단지
        rows += [lease("1", 30, deposit=20000), lease("1", 99, area=60), lease("1", 99, contract="갱신"), lease("1", 0)]
        real, realty.read = realty.read, lambda *_: pd.DataFrame(rows)
        try:
            d = realty.small_rent(None, ["11111"])
        finally:
            realty.read = real
        self.assertEqual(sorted(d["won"]), [40, 50, 60])
        self.assertEqual(realty.rent_middle(d, pd.Period("2026-01", "M"), 3), 50)
        self.assertIsNone(realty.rent_middle(d, pd.Period("2026-01", "M")))

    def test_only_months_that_are_fully_reported(self):
        """계약하고 30일 안에 신고한다. 덜 찬 달을 넣으면 거래가 줄어든 것처럼 보인다."""
        self.assertEqual(str(realty.settled(pd.Timestamp("2026-12-26"))), "2026-10")
        self.assertEqual(str(realty.settled(pd.Timestamp("2026-12-30"))), "2026-11")
        d = pd.DataFrame({"month": pd.PeriodIndex(["2025-08"] * 4 + ["2025-10"] * 2 + ["2026-09"] * 3 + ["2026-11"] * 9, freq="M")})
        self.assertEqual(realty.deals(d, pd.Period("2026-10", "M")), {"석 달 거래": 3, "앞해 석 달 거래": 6})


class DealsAnswer(unittest.TestCase):
    def test_fewer_deals(self):
        m = money()
        n = m["nation"]["인천"]
        n |= {"석 달 거래": 300, "앞해 석 달 거래": 400, "거래 비교": ["2026-08", "2026-10"], "작은 월세(만원)": 45}
        for x, (a, b) in zip(n["구"] + n["동"], ((100, 300), (200, 100), (30, 90), (60, 50), (80, 100))):
            x |= {"석 달 거래": a, "앞해 석 달 거래": b, "작은 월세(만원)": 40}
        data = full()
        data.money = m
        r = web.reply("인천에서 아파트 거래가 가장 많이 줄어든 구는?", data, TODAY)
        self.assertTrue(r["됨"], r["답"])
        self.assertIn("연수구", r["한줄"])
        self.assertIn("300건에서 100건으로 67% 줄었습니다", r["답"])
        r = web.reply("인천 아파트 거래량 늘었어?", data, TODAY)
        self.assertIn("인천 아파트 매매는 1년 사이 400건에서 300건으로 25% 줄었습니다", r["답"])
        self.assertIn("월세가 올랐는지 내렸는지는 아직 계산해 두지 않아", web.reply("인천 월세 얼마나 올랐어?", data, TODAY)["답"])

    def test_before_the_new_numbers_arrive(self):
        """새 칸이 든 자료가 나오기 전에도 멈추지 않고, 없다고 말한다."""
        data = full()
        data.money = money()
        self.assertIn("아직 계산해 두지 않았습니다", web.reply("인천에서 거래가 많이 줄어든 구는?", data, TODAY)["답"])
        self.assertIn("「월세」는 답에 넣지 못했습니다", web.reply("인천 월세 얼마야?", data, TODAY)["알림"])


if __name__ == "__main__":
    unittest.main()
