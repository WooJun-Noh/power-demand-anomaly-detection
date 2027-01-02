"""공개 화면을 써 보며 물은 것과 다르게 답한 질문들. 고친 뒤 다시 어긋나지 않게 둔다."""

import json
import re
import tempfile
import time
import unittest
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pandas as pd

from analyst.ask import ahead, air, analyses, aside, basket, bill, births, closed, data, days, easy, etf, ever, facts, feast, figures, fuel, habit, landmark, left, live, money, narrator, oil, old_air, past, planner, prices, recap, rooms, sky, spots, sun, talk, topic, town, together, usual, versus, web, words, years
from part5_money import market
from tests.test_ask_page import TODAY, full

GU = {"1년 거래": 100, "3달(%)": 0.1, "3년(%)": 1.0, "5년(%)": 1.0, "10년(%)": 1.0, "지수": {}}
DONG = {"거래": 100, "84㎡(만원)": 50000, "3년(%)": 1.0}
NATION = {"인천": {"지역": "인천", "마지막 거래": "2026-12-24", "1년(%)": 0.9, "3달(%)": 0.4, "5년(%)": -22.6, "지수": {},
                 "구": [GU | {"구": "부평구", "㎡당(만원)": 535, "1년(%)": 1.7, "전세 1년(%)": 6.4, "전세가율(%)": 73},
                       GU | {"구": "남동구", "㎡당(만원)": 480, "1년(%)": -0.2, "전세 1년(%)": 4.5, "전세가율(%)": 76}],
                 "동": [DONG | {"구": "연수구", "동": "송도동", "㎡당(만원)": 889, "1년(%)": 3.4, "전세가율(%)": 60},
                       DONG | {"구": "서해구", "동": "청라동", "㎡당(만원)": 776, "1년(%)": 0.9, "전세가율(%)": 58}]}}

PLACE_COLS = ["인구", "남자", "10세미만", "10대", "20대", "30대", "40대", "50대", "60대", "70대", "80세이상", "앞인구", "가게", "음식", "소매", "수리·개인", "교육", "과학·기술", "시설관리·임대", "예술·스포츠", "부동산", "숙박", "보건의료", "비알코올", "한식", "중식", "일식", "서양식", "동남아시아", "기타 간이", "주점", "종합 소매", "식료품 소매", "섬유·의복·신발 소매", "의약·화장품 소매", "식물 소매", "안경·정밀기기 소매", "애완동물·용품 소매", "연료 소매", "의원", "병원", "수의", "이용·미용", "세탁", "욕탕·신체관리", "자동차 수리·세차", "일반 교육", "기타 교육", "스포츠 서비스", "유원지·오락", "일반 숙박", "철물·건설자재 소매", "일자리"]


class AskedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()
        days = pd.date_range("2026-12-15", "2026-12-25")
        now = pd.DataFrame({"기온": 5.0, "일조": 6.0}, index=days)
        then = pd.DataFrame({"기온": 3.0, "일조": 6.0}, index=[d.replace(year=2025) for d in days])
        w = cls.data.weather
        cls.data.weather = pd.concat([w[~w.index.isin(now.index.union(then.index))], now, then]).sort_index()

    def answer(self, q, today=TODAY):
        return web.reply(q, self.data, today)

    def test_last_day_and_whole_city_lease(self):
        self.assertEqual([words.last_day(q) for q in ("12월 마지막날 밤에 추울까", "작년 마지막 날 환율", "4월 말일", "자료 마지막 날이 언제야")],
                         ["12월 31일 밤에 추울까", "작년 12월 31일 환율", "4월 30일", "자료 마지막 날이 언제야"])
        say = lambda n: money.reply("인천 전세 작년보다 올랐어?", {"nation": n})["답"]  # noqa: E731
        self.assertIn("1년 사이 모든 구에서 올랐습니다. 부평구가", say(NATION))
        self.assertIn("1년 사이 6.3% 올랐습니다. 구별로 보면 부평구가", say({"인천": NATION["인천"] | {"전세 1년(%)": 6.3}}))

    def test_asks_if_it_learns(self):
        for q in ("너 학습하고 있어?", "AI가 스스로 학습하고 있어?", "매일 배우고 있니"):
            self.assertIn("날마다 스스로 배웁니다", self.answer(q)["답"], q)

    def test_much_or_little_is_compared(self):
        self.assertIn("일주일 전 같은 요일보다 전기를 평균", self.answer("작년 설날에 전기 덜 썼어?")["한줄"])
        self.assertIn("2025년 12월 25일보다", self.answer("작년 크리스마스랑 비교하면?")["한줄"])
        self.assertIn("2025년 1월 28일~1월 30일보다", self.answer("작년 설날이랑 비교하면?")["한줄"])  # 2026년 설날과 견준다

    def test_colder_than_last_year(self):
        self.assertIn("2.0°C 덜 추웠습니다", self.answer("이번 겨울 작년보다 추워?")["한줄"])
        self.assertTrue(self.answer("어제 작년보다 추웠어?")["한줄"].startswith("어제는 작년 같은 날보다"))
        self.assertFalse(self.answer("평소보다 추워?")["됨"])
        self.assertFalse(self.answer("작년 여름이 올해보다 더웠어?", date(2026, 12, 26))["됨"])

    def test_two_sources(self):
        head = self.answer("원전이 석탄보다 많아?")["한줄"]
        self.assertRegex(head, "(석탄이 원자력|원자력이 석탄)보다 많습니다")

    def test_two_places_and_lease_first(self):
        say = lambda q: money.reply(q, {"nation": NATION})["답"]  # noqa: E731
        self.assertTrue(say("부평구랑 남동구 중 어디가 더 올랐어?").startswith("지난 1년 아파트값 변화는 부평구가 +1.7%"))
        self.assertTrue(say("송도랑 청라 어디가 더 비싸?").startswith("아파트값은 1㎡로 치면 연수구 송도동이 889만 원으로 더 비쌉니다"))
        self.assertTrue(say("청라 전세 얼마").startswith("서해구 청라동 아파트 전세금은"))
        self.assertTrue(say("부평구 전세 올랐어?").startswith("부평구 전세는 1년 사이 6.4% 올랐습니다"))
        self.assertIsNone(money.reply("부평구 전기 많이 썼어?", {"nation": NATION}))

    def test_about_this_site(self):
        for q in ("누가 만들었어?", "너 뭐할 줄 알아?", "너 누구야?", "자료 어디서 가져와?"):
            self.assertTrue(self.answer(q)["됨"], q)
        self.assertIn("집값", self.answer("금값")["답"])
        for q in ("시리우스넛이 뭐야?", "시리우스넛", "시리우스넛은 뭐하는 곳이야?", "Siriusnaut이 뭐야?", "시리우스넛 누가 만들었어?", "누가 만들었어?"):
            self.assertTrue(self.answer(q)["답"].startswith("Siriusnaut은 "), q)  # 한글로 물어도 알아듣고, 답은 영어 표기로만

    def test_partial_year_is_compared_with_the_same_days(self):
        """며칠뿐인 올해를 지난해 전체와 견주지 않는다. 올해 값을 작년 같은 요일 · 시각의 1.1배로 두면 답도 10%여야 한다."""
        d = replace(self.data)
        x = d.demand.dropna()
        x = x[x.index < "2026-01-01"]
        now = x["2025-12-17":"2025-12-26"] * 1.1
        now.index = now.index + pd.Timedelta(days=364)
        d.demand = pd.concat([x, now]).asfreq("h")
        for q in ("작년보다 전기 많이 써?", "올해가 작년보다 전기 더 써?", "이번 달이랑 작년 12월 전기 비교", "요새 전기 사용 작년에 비해 늘었어?"):
            r = web.reply(q, d, date(2026, 12, 26))
            self.assertIn("10.0%", r["한줄"], q)
            self.assertIn(f"{216 if '올해' in q else 240}시간만 비교했습니다", r["답"], q)  # 「올해」는 1월 1일부터 작년 같은 날짜까지라, 요일을 맞추면 하루가 빠진다
        two = analyses.pair(x, date(2025, 6, 1), date(2025, 8, 31), date(2024, 6, 1), date(2024, 8, 31))
        self.assertEqual((len(two[0]), len(two[1]), two[2]), (92 * 24, 92 * 24, ""))

    def test_weekday_month_season(self):
        self.assertRegex(self.answer("전기 제일 많이 쓰는 요일은?")["한줄"], "가장 많이 쓴 요일은 .요일")
        self.assertRegex(self.answer("무슨 요일에 전기를 제일 적게 써?")["한줄"], "가장 적게 쓴 요일은 일요일")
        self.assertRegex(self.answer("전기 제일 많이 쓰는 달은?")["한줄"], r"많이 쓴 달은 \d+월")
        self.assertRegex(self.answer("어느 계절에 전기를 가장 많이 써?")["한줄"], "많이 쓴 계절은 여름")
        self.assertRegex(self.answer("전력가격 제일 싼 요일")["한줄"], "가장 쌌던 요일은 .요일")
        self.assertIn("시간대별로 평균", self.answer("전기 가격 제일 싼 시간")["답"])

    def test_nothing_yet_today(self):
        d = replace(self.data, demand=self.data.demand[:f"{TODAY - timedelta(days=1)} 23:00"])
        self.assertTrue(web.reply("오늘 전력 사용량 어제보다 많아?", d, TODAY)["답"].startswith("오늘 자료는 아직"))
        self.assertEqual(web.human(f"{TODAY}에 18시에", TODAY, True), "오늘 18시에")

    def test_tomorrow_price_before_it_is_made(self):
        """첫 화면의 예시 질문이다. 자정부터 아침까지 「자료가 없습니다」로 끝나지 않아야 한다."""
        p = pd.Series(100.0, index=pd.date_range(TODAY, periods=24, freq="h"))
        r = web.reply("내일 도매가격 예측은?", replace(self.data, price_model=p), TODAY)
        self.assertTrue(r["됨"])
        self.assertTrue(r["답"].startswith("내일 가격 예측은 아직 없습니다"))

    def test_tomorrow_price_with_range(self):
        at = pd.date_range(TODAY + timedelta(days=1), periods=24, freq="h")
        p = pd.Series([100.0 + h for h in range(24)], at)
        d = replace(self.data, price_model=p, price_range=pd.DataFrame({"범위 아래": p - 20, "범위 위": p + 30}))
        self.assertIn("대개 23시는 103~153원, 0시는 80~130원 사이에 듭니다.", web.reply("내일 도매가격 예측은?", d, TODAY)["답"])
        self.assertNotIn("대개", web.reply("내일 도매가격 예측은?", replace(d, price_range=pd.DataFrame()), TODAY)["답"])

    def test_places_in_order(self):
        say = lambda q: money.reply(q, {"nation": NATION})["답"]  # noqa: E731
        self.assertIn("1㎡ 값이 가장 비싼 동은 연수구 송도동(889만 원)", say("인천에서 제일 비싼 동네 어디야?"))
        self.assertIn("가장 싼 동은 서해구 청라동", say("인천에서 제일 싼 동네는?"))
        self.assertIn("가장 싼 동은 서해구 청라동", say("집값 제일 낮은 동네"))
        self.assertIn("가장 비싼 구는 부평구(535만 원)", say("인천에서 어느 구가 제일 비싸?"))
        self.assertIn("전세가율이 가장 높은 동은 연수구 송도동(60%)", say("전세가율 높은 동네"))
        self.assertIn("내린 구는 남동구(-0.2%) 하나뿐입니다. 나머지 구 1곳은 모두 올랐습니다.", say("집값 하락한 구"))
        self.assertIn("5억 원 이하인 동은 2곳 가운데 2곳", say("5억으로 살 수 있는 동네"))
        self.assertIn("없습니다", say("3억대 아파트 어디 있어?"))
        self.assertEqual([money.budget(q) for q in ("2억 5천으로", "3억대", "1.5억", "3억 2천대", "집값")],
                         [(0, 25000), (30000, 39999), (0, 15000), (32000, 32999), None])

    def test_index_peak_and_year(self):
        s = pd.Series([100., 300, 200, 150], index=pd.to_datetime(["2025-12-30", "2026-03-02", "2026-11-20", "2026-12-23"]))
        x = market.state(s)
        m = {"market": {"지수": {"코스피": x, "코스닥": x}}}
        say = lambda q: money.reply(q, m, today=date(2026, 12, 24))["답"]  # noqa: E731. 해가 바뀌면 「올해」의 답이 달라지므로 날을 정해 둔다
        self.assertIn("가장 높았던 날은 2026-03-02, 300.00", say("코스피 최고점이 언제야?"))
        self.assertIn("가장 낮았던 날은 2025-12-30", say("주가 바닥이 언제였어?"))
        self.assertTrue(say("코스피 올해 얼마나 올랐어?").startswith("코스피는 올해 들어 50.0% 올랐습니다"))

    def test_rain_and_low(self):
        w = self.data.weather.copy()
        for c, v in {"최저": -3.3, "최고": 6.0, "강수": 2.0, "비온곳": 55.0, "눈쌓인곳": 14.0, "곳": 97.0}.items():
            w.loc["2026-12-24":"2026-12-25", c] = v
        d, day = replace(self.data, weather=w), date(2026, 12, 26)
        say = lambda q: web.reply(q, d, day)  # noqa: E731
        self.assertIn("97개 지점 가운데 55곳에 비나 눈이 왔습니다", say("어제 비 왔어?")["답"])
        self.assertIn("눈이 쌓여 있던 곳은 14곳", say("크리스마스에 눈 왔어?")["답"])
        self.assertIn("최저기온은 -3.3°C", say("어제 최저기온 몇 도였어?")["답"])
        self.assertIn("최저 · 최고기온 자료는 없습니다", say("작년 1월 9일 최저기온")["답"])
        for q in ("작년 7월 비 많이 왔어?", "눈 온 날 전기 많이 써?", "서울 전기 얼마나 써?"):
            self.assertFalse(say(q)["됨"], q)
        again = data.unpack(data.pack(d)).weather  # 화면이 받는 파일에도 들어 있어야 한다
        self.assertEqual(again.loc["2026-12-25", "비온곳"], 55)

    def test_weather_of_a_place(self):
        """곳을 말한 지난 날씨. 전국 값으로 답하지 않는다."""
        at = pd.MultiIndex.from_product([pd.to_datetime(["2026-12-24", "2026-12-25"]), ["서울", "부산", "제주", "성산", "대관령", "김해시"]])
        s = pd.DataFrame({"일조": 5.0, "기온": [1, 7, 9, 9, -4, 6, -1, 5, 8, 6, -9, 4], "최저": -8.0, "최고": 9.0, "강수": [0.0] * 7 + [3.5, 10, 20, 0, 0], "눈": [None] * 10 + [31.0, None]}, index=at, dtype=float)
        d = data.unpack(data.pack(replace(self.data, spots=s, outlook=pd.DataFrame())))  # 화면이 받는 파일을 거친 값으로
        say = lambda q, day=TODAY: web.reply(q, d, day)  # noqa: E731
        self.assertIn("어제 서울 평균기온은 -1.0°C", say("어제 서울 추웠어?")["한줄"])
        self.assertIn("어제 부산에 비나 눈이 3.5mm 왔습니다", say("부산 어제 비 왔어?")["한줄"])
        self.assertIn("2개 지점 가운데 2곳에 비나 눈이 왔고, 평균 15.0mm", say("제주도 어제 비 왔어?")["한줄"])
        self.assertIn("가장 추웠던 곳은 대관령(-9.0°C)", say("어제 제일 추운 곳은 어디야?")["한줄"])
        self.assertIn("비나 눈이 가장 많이 온 곳은 성산(20.0mm)", say("어제 비 제일 많이 온 지역")["한줄"])
        self.assertIn("눈이 가장 깊이 쌓인 곳은 대관령(31.0cm)", say("눈 제일 많이 온 곳")["한줄"])
        self.assertIn("서울이 더 추웠습니다", say("서울이랑 부산 중 어디가 더 추웠어?")["한줄"])
        self.assertIn("김해 평균기온은 5.0°C", say("이번 주 김해 기온")["한줄"])
        late = say("오늘 서울 날씨")
        self.assertIn("오늘 자료가 아직 다 들어오지 않아", late["알림"])
        self.assertIn("어제 서울", late["한줄"])
        for q in ("서울 전기 얼마나 써?", "작년보다 서울 추워?", "송도 어제 추웠어?", "서울 12월 3일 날씨"):
            self.assertFalse(say(q)["됨"], q)
        for q in ("서울 집값", "최고로 비싼 동네 어디", "집값 제일 낮은 동네"):
            self.assertIsNone(spots.reply(q, d, TODAY), q)
        self.assertIsNone(spots.reply("추운 날 전기를 더 써?", d, TODAY))

    def test_first_hours_of_the_day(self):
        """자정부터 새벽까지: 두 시간치로 가장 많이 · 적게 쓴 때를 말하지 않는다."""
        d = replace(self.data, demand=self.data.demand[:f"{TODAY} 01:00"])
        a = web.reply("오늘 전기 얼마나 쓰고 있어?", d, TODAY)["답"]
        self.assertIn("일주일 전 같은 시각", a)
        self.assertIn("가장 최근 값은 오늘 1시", a)
        self.assertNotIn("가장 적었습니다", a)
        self.assertNotIn("시간으로 계산했습니다", a)

    def test_than_last_year_starts_from_now(self):
        head = self.answer("작년보다 이번 겨울 전기 많이 써?")["한줄"]
        self.assertRegex(head, r"^올해 12월.*2025년 12월 1일~12월 \d+일보다 전기를 평균")

    def test_winter_runs_into_the_next_year(self):
        """겨울은 12월부터 이듬해 2월까지다. 12월만 보고 「겨울」이라 답하지 않는다."""
        self.assertIn("2025년 12월~2026년 2월보다", self.answer("작년 여름과 겨울 비교")["한줄"])
        both = [(date(2024, 12, 1), date(2025, 2, 28)), (date(2025, 12, 1), date(2026, 2, 28))]
        s = pd.Series(1.0, index=pd.date_range("2024-01-01", "2026-12-26"))
        self.assertEqual(planner.winters(both, s, TODAY), both)
        gone = s[(s.index < "2026-01-01") | (s.index >= "2026-12-16")]  # 2026년 1~11월 자료가 없으면
        self.assertEqual(planner.winters(both[1:], gone, TODAY), both[:1])
        self.assertEqual(planner.winters(both, gone, TODAY), [(date(y, 12, 1), date(y, 12, 31)) for y in (2024, 2025)])
        self.assertEqual(planner.winters([(date(2024, 12, 1), date(2024, 12, 31))], gone, TODAY), [(date(2024, 12, 1), date(2024, 12, 31))])

    def test_last_season(self):
        say = lambda q, day: words.plain(q, day, self.data.demand.dropna(), self.data.demand.dropna())  # noqa: E731
        self.assertIn("2025년 겨울", say("지난 겨울 수요", date(2026, 12, 27)))
        self.assertIn("2025년 겨울", say("지난겨울 수요", date(2027, 1, 5)))
        self.assertIn("2026년 겨울", say("지난겨울 수요", date(2027, 4, 5)))
        self.assertIn("2025년 여름", say("지난 여름 수요", date(2026, 8, 5)))

    def test_holidays_are_not_workdays(self):
        """설 연휴를 평일로 세면 추운 날 전기를 덜 쓴 것처럼 보인다(2025년 1~2월 상관 -0.37, 빼면 -0.78)."""
        days = pd.date_range("2025-01-27", "2025-02-02")
        self.assertEqual(list(analyses.workdays(days)), [False, False, False, False, True, False, False])
        self.assertIn("평일 38일(공휴일 제외)", self.answer("추우면 전기 많이 써?")["답"])
        self.assertIn("공휴일을 뺀 평일에는", self.answer("2025년 1월 전기 얼마나 썼어?")["답"])

    def test_weekend_price(self):
        self.assertRegex(self.answer("작년 주말 도매가격이 평일보다 싸?")["한줄"], r"주말이 평일\(공휴일 제외\)보다 평균 .*(쌌|비쌌)습니다")

    def test_year_with_missing_days(self):
        s = pd.Series(1.0, index=pd.date_range("2026-01-01", "2026-12-26 23:00", freq="h"))
        self.assertEqual(analyses._part(s), "(12월 26일까지)")
        self.assertEqual(analyses._part(s[s.index.month != 10]), "(12월 26일까지, 자료가 있는 329일)")

    def test_wind_is_inside_renewables(self):
        self.assertIn("신재생", self.answer("풍력은 얼마나 돼?")["답"])
        self.assertIn("「바람」", self.answer("제주 바람 많이 불어?")["답"])

    def test_than_the_week_before(self):
        """「지난주보다」만 말하면 이번 주를 지난주의 같은 요일들과 견준다. 지난주 값만 말하지 않는다."""
        d, day = replace(self.data), date(2026, 12, 23)  # 수요일
        x = pd.Series(50000.0, index=pd.date_range("2026-12-14", "2026-12-23 23:00", freq="h"))
        x["2026-12-21":] = 55000
        x["2026-12-17":"2026-12-20"] = 90000  # 아직 견줄 수 없는 요일
        d.demand = x
        d.smp = pd.DataFrame({"SMP": x / 500, "예측수요": x})
        self.assertIn("평균 10.0%(5,000MW) 더 썼습니다", web.reply("전기 지난주보다 많이 써?", d, day)["한줄"])
        self.assertIn("평균 10.00원/kWh 비쌌습니다", web.reply("전기 도매가격 지난주보다 올랐어?", d, day)["한줄"])
        self.assertIn("오늘은 어제만큼 전기를 썼습니다", web.reply("어제보다 전기 많이 써?", d, day)["한줄"])
        self.assertIn("11월에는 수요 자료가 없어 비교하지 못했습니다", web.reply("지난달보다 전기 많이 썼어?", d, day)["답"])

    def test_two_months_are_of_the_same_year(self):
        """올해 11월 자료가 없을 때 작년 11월을 올해 12월과 견주지 않는다."""
        x = self.data.demand
        d = replace(self.data, demand=x[(x.index < "2026-11-01") | (x.index >= "2026-12-01")])
        self.assertIn("2025년 11월에는 2025년 12월보다", web.reply("11월이랑 12월 전기 어느 쪽이 많아?", d, TODAY)["한줄"])

    def test_this_weekend_is_what_is_left(self):
        d = replace(self.data, demand=self.data.demand[:"2025-12-31"])
        for day in (date(2026, 12, 26), date(2026, 12, 27)):
            r = web.reply("이번 주말 전기 사용량 예상", d, day)
            self.assertNotIn("요약", r.get("읽은 뜻", ""), day)

    def test_price_and_deals_of_a_place(self):
        n = json.loads(json.dumps(NATION))
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        self.assertTrue(say("부평구 아파트 평균 가격").startswith("부평구 아파트는 1㎡에 535만 원입니다"))
        self.assertIn("전세금이 얼마인지는 아직", say("3억 전세 가능한 동네"))
        n["인천"]["구"][0] |= {"84㎡(만원)": 45000, "1년 거래": 300}
        n["인천"]["동"][0] |= {"전세 84㎡(만원)": 42000, "거래": 3061}
        n["인천"]["동"][1] |= {"전세 84㎡(만원)": 29000}
        self.assertTrue(say("부평구 집 얼마야").startswith("부평구의 84㎡ 안팎 아파트는 중간값이 4억 5,000만 원입니다"))
        self.assertTrue(say("부평구 아파트 얼마나 올랐어?").startswith("부평구 아파트값은 1년 사이"))
        self.assertIn("2곳 가운데 1곳입니다. 서해구 청라동(2억 9,000만 원)", say("3억 전세 가능한 동네"))
        self.assertTrue(say("송도 전세 얼마야").startswith("연수구 송도동 아파트 전세금은 84㎡ 안팎의 중간값이 4억 2,000만 원"))
        self.assertIn("가장 많은 동은 연수구 송도동(3,061건)", say("인천에서 거래 제일 많은 동네"))
        self.assertIn("가장 많은 구는 부평구(300건)", say("인천 거래량 많은 구"))
        self.assertIn("100건 팔렸습니다. 인천의 구 2곳 가운데 2번째로", say("남동구 거래 많아?"))
        self.assertNotIn("건)", say("실거래가 많이 오른 동네"))
        self.assertIn("「거래량」", say("인천 아파트 거래량 늘었어?"))

    def test_big_moves_of_the_market(self):
        days = pd.bdate_range("2024-01-01", "2024-06-28")
        s = pd.Series(100.0, index=days)
        s["2024-03-13":] = 80
        s["2024-05-15":] = 92
        x = market.state(s)
        m = {"market": {"지수": {"코스피": x | market.moves(s), "코스닥": x}}}
        self.assertIn("하루에 가장 많이 내린 날은 2024-03-13입니다. 20.00% 내려 80.00으로", money.reply("주식 언제 제일 많이 떨어졌어?", m)["답"])
        self.assertIn("하루에 가장 많이 오른 날은 2024-05-15입니다. 15.00% 올라", money.reply("코스피 제일 많이 오른 날", m)["답"])
        self.assertIn("한 달에 가장 많이 내린 때는 2024년 3월", money.reply("코스닥 폭락한 날", m)["답"])  # 예전 자료
        self.assertTrue(money.reply("코스피 어제 올랐어?", m, date(2024, 7, 3))["답"].startswith("자료에 있는 마지막 거래일인 2024-06-28에 코스피는"))
        self.assertTrue(money.reply("코스피 어제 왜 떨어졌어", m, date(2027, 1, 2))["답"].startswith("어제는 새해 첫날이라 주식시장이 열리지 않았습니다. 자료에 있는 마지막 거래일인"))
        self.assertTrue(money.reply("오늘 코스피 올랐어?", m, date(2027, 1, 2))["답"].startswith("오늘은 토요일이라 주식시장이 열리지 않는 날입니다."))

    def test_was_there_ever(self):
        """있었는지를 물으면 평균이나 비중이 아니라 있었는지부터 답한다."""
        d = replace(self.data)
        t = pd.date_range("2024-12-30", "2025-01-02 23:00", freq="h")
        smp = pd.Series(100.0, index=t)
        smp["2024-12-31 12:00":"2024-12-31 13:00"] = 0
        smp["2025-01-02 09:00"] = 310.5
        d.smp = pd.DataFrame({"SMP": smp, "예측수요": 50000.0})
        d.demand = pd.Series(60000.0, index=t)
        d.demand["2025-01-01 18:00"] = 91000
        d.gen = pd.DataFrame({k: 0.0 for k in d.gen.columns}, index=t) + 10
        d.gen["원자력"], d.gen["태양광"] = 20000.0, 5000.0
        d.gen_full = True  # 지어낸 값에 지난 자료를 잇지 않는다
        d.gen.loc["2025-01-01 12:00", "태양광"] = 21000
        say = lambda q: web.reply(q, d, date(2025, 1, 2))  # noqa: E731
        r = say("전기 도매가격 0원이었던 적 있어?")
        self.assertEqual("도매가격(SMP)이 0원이었던 적이 있습니다.", r["한줄"])
        self.assertIn("자료가 있는 96시간 가운데 2시간입니다. 처음은 2024년 12월 31일 12시", r["답"])
        self.assertIn("한 시간뿐입니다. 가장 비쌌던 때는 오늘 9시, 310.50원/kWh", say("도매가격 300원 넘은 적 있어?")["답"])
        self.assertIn("500원을 넘은 적은 없습니다", say("도매가격 500원 넘은 적 있어?")["한줄"])
        self.assertIn("50원보다 쌌던 적은 없습니다", say("올해 SMP 50원 아래로 떨어진 적 있어?")["한줄"])
        self.assertIn("90,000MW를 넘은 적이 있습니다", say("전력수요 9만MW 넘은 적 있어?")["한줄"])
        self.assertIn("100,000MW를 넘은 적은 없습니다", say("전기 100GW 넘은 적 있어?")["한줄"])
        self.assertEqual("태양광이 원자력보다 많았던 때가 있습니다.", say("태양광이 원전보다 많을 때도 있어?")["한줄"])
        self.assertIn("원자력이 태양광보다 적었던 때가 있습니다", say("태양광보다 원전이 적은 날도 있어?")["한줄"])
        self.assertFalse(say("전기요금 10만원 넘은 적 있어?")["됨"])

    def test_older_years_come_as_days(self):
        """2023년까지는 줄여 둔 하루 값(days_<해>.csv.gz)을 잇는다. 바람 · 눈 · 안개는 시간자료가 있는 해부터 답한다."""
        from analyst.ask import old_air
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "history").mkdir()
            days = pd.date_range("2023-12-20", "2023-12-31")
            pd.DataFrame({"날짜": days, "지점": "108", "평균": [None, *[-3.0] * 11], "최저": -7.0, "최고": 1.0, "아침": -7.0, "강수": 2.0, "바람": 3.0}).to_csv(Path(tmp) / "history" / "days_2023.csv.gz", index=False)
            hours = pd.date_range("2024-01-01", "2024-01-31 23:00", freq="h", name="시각")
            for k, v in (("기온", 1.0), ("강수", 0.0)):
                pd.DataFrame({"108": v}, index=hours).to_csv(Path(tmp) / "history" / f"asos_2024_{k}.csv.gz")
            self.assertEqual(past.load(tmp).index.get_level_values(0).min(), pd.Timestamp("2024-01-01"))
            got = data.load_collected(tmp)
        self.assertEqual(got.spots.loc[(pd.Timestamp("2023-12-31"), "서울"), ["기온", "최저", "최고", "강수"]].tolist(), [-3.0, -7.0, 1.0, 2.0])
        self.assertNotIn(pd.Timestamp("2023-12-20"), got.weather.index)
        self.assertEqual(got.weather.loc["2023-12-31", ["기온", "비온곳", "곳"]].tolist(), [-3.0, 1.0, 1.0])
        d = data.unpack(json.loads(json.dumps(data.pack(got))))
        self.assertEqual((d.spot_years, old_air.since(d)), ([2023, 2024], [2024]))

    def test_weather_of_past_years(self):
        """지난 해의 날씨. 시간자료를 하루로 모으고, 화면은 지난 해의 지역 날씨를 물을 때만 받는다."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "history").mkdir()
            for y, base in ((2025, 10.0), (2026, 12.0)):
                hours = pd.date_range(f"{y}-01-01", f"{y}-12-24 23:00", freq="h", name="시각")
                ta = pd.DataFrame({"108": base, "159": base + 4}, index=hours)
                ta.loc[f"{y}-01-20", "108"] = -15.0
                ta.loc[f"{y}-03-03 05:00":f"{y}-03-03 23:00", "108"] = None  # 다섯 시간뿐인 날은 쓰지 않는다
                rn = pd.DataFrame({"108": float("nan"), "159": float("nan")}, index=hours)
                rn.loc[f"{y}-07-10 03:00", "108"], rn.loc[f"{y}-07-11 03:00", ["108", "159"]] = y - 1965.0, 5.0
                for k, t in (("기온", ta), ("강수", rn)):
                    t.to_csv(Path(tmp) / "history" / f"asos_{y}_{k}.csv.gz")
            got = data.load_collected(tmp)
            past.write_years(got.spots, tmp)
            files = {f"ask/{f.name}": f.read_text(encoding="utf-8") for f in Path(tmp).glob("spots_*.json")}
        self.assertNotIn((pd.Timestamp("2026-03-03"), "서울"), got.spots.index)
        self.assertEqual(got.weather.loc["2026-07-11", ["강수", "비온곳", "곳"]].tolist(), [5.0, 2.0, 2.0])
        d = data.unpack(json.loads(json.dumps(data.pack(got))))
        self.assertEqual(d.spot_years, [2025, 2026])
        self.assertEqual(d.spots.index.get_level_values(0).nunique(), data.SPOT_DAYS)
        d.live, asked = live.Files(), []

        def say(q):
            while True:
                try:
                    return web.reply(q, d, date(2026, 12, 25))
                except live.Missing as need:
                    asked.append(need.args[0])
                    for p in need.args:
                        d.live.put(p, files.get(p))
        self.assertIn("어제 서울 평균기온은 12.0°C", say("어제 서울 날씨")["한줄"])
        self.assertEqual(asked, [])  # 최근 것만 물으면 더 받지 않는다
        self.assertIn("서울에서 가장 추웠던 날은 1월 20일(-15.0°C)", say("올해 서울 제일 추웠던 날은?")["한줄"])
        self.assertEqual(asked, ["ask/spots_2026.json"])
        self.assertIn("비나 눈이 가장 많이 온 날은 7월 10일", say("올해 비 가장 많이 온 날은?")["한줄"])
        self.assertIn("2.0°C 더웠습니다", say("서울 여름 작년보다 더웠어?")["한줄"])
        self.assertIn("2.0°C 따뜻했습니다", say("올봄 작년보다 따뜻했어?")["한줄"])
        self.assertIn("각각 66.0mm와 65.0mm", say("올해 비가 서울에 작년보다 많이 왔어?")["답"])
        self.assertIn("31일 가운데 2일", say("서울 7월에 며칠이나 비 왔어?")["한줄"])
        self.assertFalse(say("작년 7월에 눈 많이 왔어?")["됨"])  # 눈은 ask/air_<해>.json에서 답한다(test_old_air.py)
        self.assertFalse(say("작년에 눈 제일 많이 쌓인 곳은?")["됨"])
        self.assertIn("2025년 12월 24일 서울", say("작년 12월 24일 서울 날씨")["한줄"])
        self.assertIn("2025년 1월 1일부터", say("2023년 여름 더웠어?")["답"])

    def test_below_zero_and_the_hottest_day(self):
        d = replace(self.data)
        t = pd.date_range("2025-01-01", "2025-12-31")
        d.weather = pd.DataFrame({"기온": 10.0, "일조": 6.0}, index=t)
        d.weather.loc["2025-01-09", "기온"], d.weather.loc["2025-07-27", "기온"] = -6.8, 29.4
        say = lambda q: web.reply(q, d, date(2025, 12, 31))["답"]  # noqa: E731
        self.assertTrue(say("올해 영하로 떨어진 날 있어?").startswith("전국의 하루 평균기온이 영하로 내려간 날이 있습니다."))
        self.assertIn("365일 가운데 1일입니다. 가장 낮았던 날은 1월 9일(-6.8°C)입니다.", say("영하로 떨어진 적 있어?"))
        self.assertIn("-10°C보다 낮았던 날은 없습니다", say("영하 10도 밑으로 떨어진 적 있어?"))
        self.assertIn("30°C를 넘은 날은 없습니다", say("기온 30도 넘은 적 있어?"))
        r = web.reply("작년에 제일 더울 때 전기 얼마나 썼어?", d, date(2026, 1, 5))
        self.assertTrue(r["한줄"].startswith("2025년에 가장 더웠던 날은 7월 27일(일), 전국 평균기온 29.4°C입니다."))
        self.assertIn("이날 전기를 평균", r["답"])
        self.assertIn("주말이나 공휴일은", r["답"])
        self.assertNotIn("7월 27일", self.answer("더운 날 전기 많이 써?")["답"])

    def test_sentence_that_ends_with_brackets(self):
        r = self.answer("전기 도매가격 비싼 시간은 언제야")
        self.assertTrue(r["한줄"].endswith("원/kWh)."), r["한줄"])
        self.assertNotIn("원/kWh). ", r["한줄"])  # 다음 문장이 큰 글씨에 붙지 않는다
        names = [v["이름"] for v in self.answer("작년 크리스마스랑 비교하면?")["그래프"][0]["값"]]
        self.assertIn("2025년 12월 25일", names)

    def test_part_of_day(self):
        self.assertIn("퇴근 시간에는 하루 평균", self.answer("퇴근 시간에 전기 많이 써?")["한줄"])
        self.assertIn("밤(20~23시)만 본 값입니다", self.answer("어젯밤에 전기 얼마나 썼어?")["답"])
        self.assertIn("퇴근 시간(17~19시)만", self.answer("퇴근길 도매가격")["답"])
        both = self.answer("출퇴근 시간에 전기 많이 써?")
        self.assertIn("출근 시간과 퇴근 시간을 나누어 답합니다.", both["알림"])
        self.assertRegex(both["답"], r"출근 시간에는 하루 평균.+퇴근 시간에는 하루 평균")
        r = self.answer("전기 언제 쓰는 게 이득이야?")
        self.assertIn("전기요금 자료는 없어", r["알림"])
        self.assertIn("시가 가장 쌉니다", r["한줄"])

    def test_this_month_and_last_year(self):
        r = self.answer("이번 달 전기 작년이랑 비교")
        self.assertRegex(r["한줄"], r"^올해 12월 1일~12월 \d+일에는 2025년 12월 1일~.*보다 전기를 평균")
        self.assertEqual("", r["알림"])
        self.assertIn("2025년 12월 25일보다 전기를 평균", self.answer("12월 25일 작년보다 전기 많이 썼어?")["한줄"])
        self.assertIn("올해 12월 25일에는 2025년 12월 25일보다", self.answer("크리스마스에 작년보다 전기 더 썼어?", date(2026, 12, 27))["한줄"])
        self.assertRegex(self.answer("어제 작년보다 전기 많이 썼어?")["한줄"], "^어제는 2025년 12월 .*보다 전기를 평균")
        self.assertIn("2025년 12월 25일보다 평균", self.answer("12월 25일 도매가격 작년보다 비쌌어?")["한줄"])
        self.assertEqual("2025년 12월 1일에는 올해 12월 1일보다", web.human("2025-12-01에는 2026-12-01보다", TODAY))
        self.assertEqual("2024년 1월 1일~2025년 2월 1일 중 2025년 1월 3일 9시", web.human("2024-01-01~2025-02-01 중 2025-01-03 09시", TODAY))

    def test_level_of_the_market(self):
        days = pd.bdate_range("2024-01-01", "2024-06-28")
        s = pd.Series(4000.0, index=days)
        s["2024-03-13":] = 5200
        s["2024-05-15":] = 4800
        x = market.state(s)
        say = lambda q: money.reply(q, {"market": {"지수": {"코스피": x, "코스닥": x}}})["답"]  # noqa: E731
        self.assertTrue(say("코스피가 5000 넘은 적 있어?").startswith("코스피가 5,000을 넘은 적이 있습니다."))
        self.assertIn("2024년 3월(5,200.00)에 처음 넘었습니다", say("코스피 5천 넘은 적 있어?"))
        self.assertTrue(say("코스피 언제 5000 넘었어?").startswith("코스피가 5,000을 처음 넘은 때는"))
        self.assertTrue(say("코스피 1만 돌파한 적 있어?").startswith("코스피가 10,000을 넘은 적은 없습니다."))
        self.assertTrue(say("코스닥 3000 아래로 떨어진 적 있어?").startswith("코스닥이 3,000보다 낮았던 적은 없습니다."))
        self.assertTrue(say("코스피 6000 넘을까?").startswith(money.NOT_AHEAD))
        self.assertIn("가상자산의 값은 모으지 않습니다", say("비트코인 1억 원 넘은 적 있어?"))

    def test_price_of_a_past_year_and_lease_rank(self):
        n = json.loads(json.dumps(NATION))
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        self.assertIn("그때 얼마였는지는 아직", say("부평구 아파트 5년 전에는 얼마였어?"))  # 해마다의 값을 셈하기 전 자료
        self.assertIn("전세금은 아직 계산해 두지 않아", say("인천에서 전세 제일 싼 동네는 어디야?"))
        n["인천"]["구"][0] |= {"84㎡(만원)": 44000, "해마다 84㎡(만원)": {"2016": 30000, "2021": 40000}}
        text = say("부평구 아파트 5년 전에는 얼마였어?")
        self.assertTrue(text.startswith("2021년에 팔린 부평구의 84㎡ 안팎 아파트는 중간값이 4억 원이었습니다."))
        self.assertIn("그때보다 10.0% 높습니다", text)
        self.assertIn("같은 면적끼리만 비교하면 5년 전보다 1.0% 올랐습니다", text)
        self.assertTrue(say("2016년 부평구 아파트 가격").startswith("2016년에 팔린"))
        self.assertIn("「7년」은 답에 넣지 못했습니다. 계산해 둔 석 달, 1년, 3년, 5년, 10년 변화로 답합니다.", say("부평구 아파트 7년 전보다 올랐어?"))
        self.assertIn("「5년」은", say("송도 아파트 5년 전보다 올랐어?"))
        self.assertTrue(say("부평구 아파트 5년 전보다 올랐어?").startswith("부평구 아파트값은"))
        n["인천"]["동"][0] |= {"전세 84㎡(만원)": 42000}
        n["인천"]["동"][1] |= {"전세 84㎡(만원)": 29000}
        self.assertIn("전세금이 가장 싼 동은 서해구 청라동(2억 9,000만 원)", say("인천에서 전세 제일 싼 동네는 어디야?"))

    def test_gap_of_two_places(self):
        self.assertIn("「어제 서울 날씨 어땠어?」", planner.cannot("서울 추운데 놀러가도 돼?"))
        self.assertIn("전국을 합친 값뿐", planner.cannot("서울 전기 얼마나 써?"))

    def test_hello_and_thanks(self):
        for q in ("안녕하세요 처음인데요", "안녕 반가워", "고마워", "감사해요 잘 봤어요"):
            self.assertTrue(self.answer(q)["됨"], q)

    def test_misspelt_ss(self):
        self.assertEqual(words.typo("어제 전기 얼마나 썻어? 집값 올랏어 추웟나 왓어 됬어"), "어제 전기 얼마나 썼어? 집값 올랐어 추웠나 왔어 됐어")
        same = "못 본 햇빛 옷 갓난아기 엇나간 맛나는 이웃은"
        self.assertEqual(words.typo(same), same)
        self.assertEqual(self.answer("어제 전기 얼마나 썻어?")["답"], self.answer("어제 전기 얼마나 썼어?")["답"])

    def test_haeundae_is_not_daegu(self):
        self.assertIn("부산 집값 자료는", money.reply("부산 해운대구 아파트 얼마야", {"nation": NATION})["답"])
        self.assertNotIn("「대구」", planner.cannot("해운대구 전기 얼마나 써?"))

    def test_price_of_a_town_comes_first(self):
        text = money.reply("송도 아파트 사려면 얼마 필요해", {"nation": NATION})["답"]
        self.assertTrue(text.startswith("연수구 송도동의 84㎡ 안팎 아파트는 중간값이 5억 원입니다."), text)
        self.assertIn("1년 사이 3.4% 올랐습니다", text)
        self.assertTrue(money.reply("송도 아파트 올랐어?", {"nation": NATION})["답"].startswith("연수구 송도동 아파트값은 1년 사이"))

    def test_gap_between_lease_and_price(self):
        d = replace(self.data, money={"nation": NATION})
        self.assertIn("전세가율이 가장 높은 동은 연수구 송도동(60%)", web.reply("전세랑 매매 차이 제일 적은 동네는?", d, TODAY)["답"])
        self.assertIn("전세가율이 가장 낮은 구는 부평구(73%)", web.reply("인천에서 갭 제일 큰 구", d, TODAY)["답"])

    def test_rain_and_power(self):
        """기온이 같은 평일끼리 비교하므로, 비 온 날에만 5%를 더하면 5%가 나와야 한다."""
        days = pd.date_range("2025-01-01", "2025-12-31")
        w = pd.DataFrame({"기온": 10.0, "일조": 5.0, "강수": 0.0, "비온곳": 0.0, "곳": 97.0}, index=days)
        w.loc[days[::6], ["강수", "비온곳"]] = [10.0, 90.0]
        s = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h"))
        s[s.index.normalize().isin(days[::6])] *= 1.05
        d = replace(self.data, demand=s, weather=w)
        for q in ("비 오는 날 전기 더 써?", "눈 온 날 전기 더 썼어?", "장마철에 전기 더 써?"):
            r = web.reply(q, d, TODAY)
            self.assertIn("전기를 평균 5.0% 더 씁니다", r["한줄"], q)
        self.assertIn("눈만 따로 잰 자료가 없어", web.reply("눈 온 날 전기 더 썼어?", d, TODAY)["알림"])
        self.assertNotIn("평균 5.0%", web.reply("비 오는 날 태양광 발전 많아?", d, TODAY)["답"])

    def test_rainy_season(self):
        days = pd.date_range("2025-01-01", "2026-12-25")
        w = pd.DataFrame({"기온": 10.0, "일조": 5.0, "강수": 0.0, "비온곳": 0.0, "곳": 97.0, "눈쌓인곳": 0.0}, index=days)
        w.loc["2025-06-18":"2025-06-19", ["강수", "비온곳"]] = [30.0, 90.0]  # 하루는 장마철 바로 앞
        w.loc["2026-07-26":"2026-07-27", ["강수", "비온곳"]] = [70.0, 90.0]
        d = replace(self.data, weather=w)
        for q, mm in (("작년 장마 때 비 얼마나 왔어?", "모두 30mm"), ("장마철에 비 얼마나 왔어", "모두 70mm")):
            r = web.reply(q, d, TODAY)
            self.assertIn(mm, r["한줄"], q)
            self.assertIn("6월 19일~7월 26일로 답합니다", r["알림"], q)

    def test_two_weekdays_mean_every_week(self):
        """「월요일이 일요일보다」를 지난주의 두 날짜로 답하지 않는다. 일요일만 10% 낮은 자료면 11.1%가 나와야 한다."""
        s = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h"))
        s[s.index.dayofweek == 6] = 54000.0
        s[s.index.hour == 12] *= .9
        d = replace(self.data, demand=s, smp=pd.DataFrame({"SMP": 100.0 + 5 * (s.index.dayofweek == 4), "예측수요": s}, index=s.index))
        for q in ("월요일이 일요일보다 전기 많이 써?", "일요일보다 월요일에 전기 더 많이 쓰나", "월요일이랑 일요일 전기 비교"):
            self.assertTrue(web.reply(q, d, TODAY)["한줄"].startswith("월요일에는 일요일보다 전기를 평균 11.1%"), q)
        self.assertIn("금요일 도매가격(SMP)은 토요일보다 평균 5.0원/kWh 비쌉니다", web.reply("금요일이 토요일보다 도매가격 비싸?", d, TODAY)["한줄"])
        self.assertNotIn("하루 평균은", web.reply("지난주 월요일이랑 일요일 전기 비교", d, TODAY)["답"])  # 날짜를 말한 것이다
        r = web.reply("점심시간에 전기 줄어들어?", d, TODAY)
        self.assertIn("앞뒤 시간보다 전기를 평균 10.0% 덜 씁니다", r["한줄"])
        self.assertEqual(24, len(r["그래프"][0]["x"]))

    def test_part_of_a_past_day_is_over(self):
        for q in ("작년 7월 1일 새벽에 전기 얼마나 썼어", "작년 7월 1일 점심시간에 전기 얼마나 썼어"):
            r = self.answer(q)
            self.assertIn("전기는 평균", r["한줄"], q)
            self.assertNotIn("가장 최근 값", r["답"], q)

    def test_when_was_the_record(self):
        self.assertIn("가장 많이 쓴 때는", self.answer("최대수요 기록 언제 깨졌어")["한줄"])

    def test_gap_of_a_day(self):
        days = pd.date_range("2025-01-01", "2026-12-25")
        w = pd.DataFrame({"기온": 10.0, "일조": 5.0, "최저": 5.0, "최고": 15.0}, index=days)
        w.loc["2025-04-16", ["최저", "최고"]] = [2.0, 22.0]
        w.loc["2026-04-25", ["최저", "최고"]] = [1.0, 22.0]
        d = replace(self.data, weather=w)
        self.assertIn("가장 컸던 날은 2025년 4월 16일(20.0°C)", web.reply("작년에 일교차 제일 컸던 날은", d, TODAY)["한줄"])
        self.assertIn("가장 컸던 날은 2026년 4월 25일(21.0°C)", web.reply("일교차 제일 큰 날", d, TODAY)["한줄"])
        self.assertIn("서울 일교차는 17.0°C였습니다", self.answer("어제 서울 일교차 얼마나 났어")["한줄"])
        r = self.answer("이번 주 일교차 커?", date(2026, 12, 26))
        self.assertIn("일교차가 가장 클 날은", r["한줄"])
        self.assertTrue(all(v["점선"] for g in r["그래프"] for v in g["값"]))

    def test_going_on_a_trip(self):
        self.assertIn("부산", self.answer("부산 놀러가는데 이번주 날씨 어때")["답"])

    def test_this_year_means_the_whole_year(self):
        """「올해 작년보다」를 최근 4주만으로 답하지 않는다. 앞 열한 달을 작년보다 5% 줄이고 12월만 5% 늘리면 답은 「덜 썼습니다」여야 한다."""
        x = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2026-12-25 23:00", freq="h"))
        x["2026-01-01":"2026-11-30 23:00"] *= .95
        x["2026-12-01":] *= 1.05
        d = replace(self.data, demand=x)
        for q in ("올해 전체 전기 사용량 작년보다 늘었어", "올해가 작년보다 더 써?"):
            self.assertRegex(web.reply(q, d, date(2026, 12, 26))["한줄"], r"^올해 1월 1일~12월 25일에는 2025년 1월 1일~12월 25일보다 전기를 평균 4\.\d%.*덜 썼습니다", q)
        self.assertRegex(web.reply("요즘 작년보다 전기 더 써?", d, date(2026, 12, 26))["한줄"], r"^11월 28일~12월 25일에는.*더 썼습니다")
        same = replace(self.data, demand=pd.Series(60000.0, index=x.index))
        self.assertIn("12월 25일만큼 전기를 썼습니다", web.reply("올해가 작년보다 더 써?", same, date(2026, 12, 26))["한줄"])

    def test_missing_half_month_is_not_averaged_with_a_whole_one(self):
        """비싼 12월 보름이 빠진 올해 가격을, 12월이 온전한 작년과 그대로 견주지 않는다."""
        x = pd.Series(100.0, index=pd.date_range("2025-01-01", "2026-12-28 23:00", freq="h"))
        x[x.index.month == 12] = 200.0
        a, b, note = analyses.pair(x.drop(x["2026-12-01":"2026-12-15"].index).asfreq("h"), date(2026, 1, 1), date(2026, 12, 28), date(2025, 1, 1), date(2025, 12, 28))
        self.assertEqual(len(a), len(b))
        self.assertLess(abs(a.mean() - b.mean()), 1)
        self.assertIn("요일과 시각을 맞춰", note)

    def test_one_weekday_as_a_habit(self):
        s = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h"))
        s[s.index.dayofweek == 6] = 54000.0
        d = replace(self.data, demand=s, smp=pd.DataFrame({"SMP": 100.0 - 20 * ((s.index.dayofweek == 6) & (s.index.hour < 6)), "예측수요": s}, index=s.index))
        self.assertIn("일요일에는 전기를 평균 54,000MW 씁니다", web.reply("일요일에 전기 보통 얼마나 써", d, TODAY)["한줄"])
        self.assertIn("일요일 새벽 도매가격(SMP)은 평균 80.0원/kWh입니다", web.reply("일요일 새벽 전기 도매가격 얼마정도 해", d, TODAY)["한줄"])
        self.assertNotIn("보통", web.reply("지난주 일요일 전기 평균", d, TODAY)["답"])
        for q in ("일요일에 전기 얼마나 덜 써", "일요일 전기 사용량이 평일보다 얼마나 적어", "일요일이랑 평일 전기 차이"):  # 어제를 일주일 전과 비교하지 않는다
            self.assertTrue(web.reply(q, d, TODAY)["답"].startswith("일요일에는 평일보다 전기를 평균 10.0%(6,000MW) 덜 씁니다"), q)
        self.assertIn("일요일 새벽 도매가격(SMP)은 평일보다 평균 20.0원/kWh(20.0%) 쌉니다", web.reply("일요일 새벽 도매가격 평일보다 싸?", d, TODAY)["한줄"])
        self.assertIn("다른 평일과 거의 같은 양", web.reply("월요일에 전기 많이 써?", d, TODAY)["한줄"])
        self.assertNotIn("평일보다", web.reply("지난 일요일 전기 얼마나 썼어", d, TODAY)["답"])

    def test_short_name_is_the_gu(self):
        """「서초」는 서초동이 아니라 서초구다. 시도가 다른 두 곳도 비교한다."""
        n = json.loads(json.dumps(NATION))
        n["인천"]["동"].append(DONG | {"구": "부평구", "동": "부평동", "㎡당(만원)": 619, "1년(%)": -0.3, "전세가율(%)": 70})
        gu = lambda k, v, y, z: GU | {"구": k, "㎡당(만원)": v, "1년(%)": y, "전세 1년(%)": 3.0, "전세가율(%)": 45, "전세 84㎡(만원)": z}  # noqa: E731
        n["서울"] = NATION["인천"] | {"지역": "서울", "구": [gu("강남구", 3705, -1.0, 105000), gu("송파구", 2543, 11.4, 80000)],
                                 "동": [DONG | {"구": "송파구", "동": "송파동", "㎡당(만원)": 2000, "1년(%)": 1.0, "전세가율(%)": 50}]}
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        self.assertTrue(say("부평 집값").startswith("부평구"))
        self.assertTrue(say("부평동 집값").startswith("부평구 부평동"))
        self.assertTrue(say("부평역 근처 아파트 얼마").startswith("부평역 둘레만 따로 계산한 값은 없어 부평동으로 답합니다. 부평구 부평동"))
        self.assertTrue(say("송파랑 강남 중에 어디가 더 비싸").startswith("아파트값은 1㎡로 치면 강남구가 3,705만 원으로 더 비쌉니다. 송파구는"))
        self.assertTrue(say("송파랑 강남 어디가 더 올랐어").startswith("지난 1년 아파트값 변화는 송파구가 +11.4%"))
        self.assertTrue(say("송파랑 강남 중에 전세 어디가 싸").startswith("전세는 송파구가 더 쌉니다. 84㎡ 안팎 아파트 전세금의 중간값은 송파구 8억 원, 강남구 10억 5,000만 원"))
        self.assertIn("연수구 송도동은 889만 원", say("송도랑 강남 어디가 비싸"))
        self.assertIsNone(money.reply("송파랑 강남 중에 사람 어디가 많아", {"nation": n}))

    def test_pandemic(self):
        x = {"종가": 5000.0, "날": "2026-12-23", "달마다": {"2020-01": 2000.0, "2020-03": 1700.0, "2020-12": 2800.0}, "통틀어 최저": ["2020-03-19", 1500.0]}
        a = money.stock("코로나 때 코스피 얼마나 떨어졌어", {"지수": {"코스피": x}})["답"]
        self.assertIn("2020-03-19에 1,500.00까지 내려 1월 말(2,000.00)보다 25.0% 낮았습니다", a)
        self.assertIn("2020년의 전기 자료는 없습니다", self.answer("코로나 때 전기 덜 썼어?")["답"])

    def test_old_gu_of_incheon(self):
        n = json.loads(json.dumps(NATION))
        n["인천"]["구"] += [GU | {"구": k, "㎡당(만원)": v, "1년(%)": 0.3, "전세 1년(%)": 3.0, "전세가율(%)": 66} for k, v in (("서해구", 660), ("검단구", 602), ("제물포구", 361))]
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        a = say("인천 서구 아파트값 얼마야")
        self.assertTrue(a.startswith("인천 서구는 2026년 7월에 서해구와 검단구로 나뉘어 두 곳으로 답합니다. 아파트값은 1㎡로 치면 서해구가 660만 원"), a)
        self.assertIn("제물포구 아파트값은", say("인천 동구 집값"))
        self.assertIn("검단구", say("부평구랑 서구 중에 집값 어디가 더 올랐어"))
        self.assertNotIn("서해구와 검단구로 나뉘어", say("서구 아파트값"))  # 어느 도시의 서구인지 모른다

    def test_most_sold(self):
        n = json.loads(json.dumps(NATION))
        n["인천"]["동"][0]["거래"] = 3000
        self.assertIn("매매가 가장 많은 동은 연수구 송도동(3,000건)", money.reply("인천에서 아파트 제일 많이 팔린 동네", {"nation": n})["답"])
        self.assertIn("매매가 가장 적은 동은 서해구 청라동(100건)", money.reply("인천에서 제일 안 팔린 동네", {"nation": n})["답"])

    def test_percent_said_shortly(self):
        for q in ("인천 집값 1년 동안 몇 프로 올랐어", "인천 집값 1년 전이랑 비교"):
            self.assertNotIn("넣지 못했습니다", money.reply(q, {"nation": NATION})["답"], q)

    def test_sunrise(self):
        for day, name, up in ((date(2026, 1, 1), "독도", (7, 26)), (date(2026, 1, 1), "간절곶", (7, 31)), (date(2026, 1, 1), "서울", (7, 47))):  # 한국천문연구원이 발표한 새해 일출
            self.assertEqual(divmod(round(sun.times(day, *sun.AT[name])[0]), 60), up, name)
        a = self.answer("새해에 해 몇시에 떠")
        self.assertIn(f"{TODAY.year + 1}년 1월 1일 서울에서는 오전 7시 47분에 해가 뜹니다", a["한줄"])
        self.assertIn("서울 시각으로 답합니다", a["알림"])
        self.assertIn("부산에서는 오후 5시", self.answer("내일 부산 일몰은?")["한줄"])
        self.assertIn("낮이 가장 짧은 날은 12월 22일", self.answer("밤이 제일 긴 날")["한줄"])
        self.assertIn("부산에서 먼저 뜹니다(오전 7시 3", self.answer("부산이랑 강릉 중에 해 어디가 먼저 떠")["한줄"])
        for q in ("올해 지나면 뭐가 달라져", "해마다 수요가 늘고 있어?", "어느 해가 제일 더웠어", "해가 바뀌면 집값 오를까", "작년 한 해 전기 제일 많이 쓴 날", "추운 날 해가 지면 전기 더 써?"):
            self.assertIsNone(sun.reply(q, TODAY), q)

    def test_two_past_years(self):
        """「재작년보다 작년이」를 올해와 작년의 요즘 두 주로 답하지 않는다."""
        days = pd.date_range("2024-01-01", "2026-12-25")
        w = pd.DataFrame({"기온": days.year.map({2024: 15.0, 2025: 14.0, 2026: 14.5}).astype(float), "일조": 6.0}, index=days)
        d = replace(self.data, weather=w)
        self.assertTrue(web.reply("재작년보다 작년이 더 더웠어?", d, date(2026, 12, 26))["한줄"].startswith("2025년은 2024년보다 평균 1.0°C 덜 더웠습니다"))
        self.assertIn("0.5°C", web.reply("2024년이랑 올해 중에 언제가 더 더웠어", d, date(2026, 12, 26))["한줄"])

    def test_year_is_said_when_many_years(self):
        say = lambda t: web.human(t, date(2026, 12, 28))  # noqa: E731
        self.assertIn("때는 2026년 3월 28일 12시", say("2023-03-28~2026-12-27에 가까웠던 때는 2026-03-28 12시입니다."))
        self.assertIn("날은 12월 31일", say("2026-12-28~2027-01-03에 따뜻할 날은 2026-12-31입니다."))

    def test_index_in_a_week(self):
        s = pd.Series([100.0] * 400 + [110.0] * 5 + [99.0] * 3, index=pd.bdate_range(end="2026-12-23", periods=408))
        got = market.weeks(s)
        self.assertEqual(got, {"주(%)": -10.0, "앞 주(%)": 10.0, "주 시작": "2026-12-21"})
        m = {"지수": {k: {**market.state(s), **got} for k in ("코스피", "코스닥", "코스피 200")}}
        say = lambda q, day: money.reply(q, {"market": m}, day)["답"]  # noqa: E731
        self.assertTrue(say("코스피 이번주에 올랐어 내렸어", date(2026, 12, 24)).startswith("코스피는 이번 주에 10.0% 내렸습니다"))
        self.assertTrue(say("코스피 지난주에 어땠어", date(2026, 12, 24)).startswith("코스피는 지난주에 10.0% 올랐습니다"))
        self.assertTrue(say("코스피 이번주에 올랐어?", date(2026, 12, 28)).startswith("이번 주 종가는 아직 들어오지 않아 지난주로 답합니다. 코스피는 지난주에 10.0% 내렸습니다"))

    def test_clear_days_use_less(self):
        t = pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h")
        clear = (t.dayofyear // 3) % 2 == 0
        s = pd.Series(60000.0, index=t) - 6000 * (clear & (t.hour >= 10) & (t.hour < 16))
        days = t.normalize().unique()
        w = pd.DataFrame({"기온": 10.0, "일조": [9.5 if d.dayofyear // 3 % 2 == 0 else 1.0 for d in days]}, index=days)
        d = replace(self.data, demand=s, weather=w)
        a = web.reply("맑은 날 전기 덜 써?", d, TODAY)
        self.assertIn("흐린 평일보다 전기를 평균 2.5% 덜 썼습니다", a["한줄"])
        self.assertIn("낮(10~16시)만 보면 평균 10.0% 덜", a["답"])
        self.assertIn("맑은 평일보다 전기를 평균 2.6% 더 썼습니다", web.reply("흐린 날 전기 더 쓰나", d, TODAY)["한줄"])

    def test_price_of_a_city_we_do_not_have(self):
        """「수원 집값」에 인천 값을 답하면 틀린 답이다."""
        t = Places()
        for q, name in (("수원 집값", "경기 수원시"), ("전주 집값", "전북 전주시"), ("천안 아파트 시세", "충남 천안시")):
            a = money.reply(q, {"nation": NATION}, TODAY, t)
            self.assertFalse(a["됨"], q)
            self.assertIn(f"{name} 집값 자료는 아직", a["답"])
        self.assertIn("인천으로 답합니다", money.reply("요즘 집값 어때", {"nation": NATION}, TODAY, t)["답"])
        self.assertIn("부평구 아파트값은", money.reply("부평구 집값", {"nation": NATION}, TODAY, t)["답"])
        self.assertIsNone(money.reply("공장 돌리는데 도매가격 제일 싼 시간대 언제야", {"nation": NATION}, TODAY, t))

    def test_without_a_place(self):
        t = Places()
        say = lambda q: town.reply(q, t)["답"]  # noqa: E731
        self.assertTrue(say("경기 말고 인구 제일 많은 도시").startswith("경기를 뺀 전국에서 사람이 가장 많이 사는 도시는 전북 전주시"), say("경기 말고 인구 제일 많은 도시"))
        self.assertTrue(say("인구 제일 많은 도시").startswith("전국에서 사람이 가장 많이 사는 도시는 경기 수원시"))
        self.assertEqual(town.without(t, "수원이랑 전주 빼고 인구 많은 시")[1:], ("경기 수원시와 전북 전주시", "인구 많은 시"))
        self.assertEqual(town.without(t, "수원 인구")[1:], ("", "수원 인구"))

    def test_electricity_of_a_day_and_a_degree(self):
        for q in ("대한민국 하루 전기 사용량 얼마야", "고등학생 과제인데 우리나라 하루 전기 사용량 얼마야"):
            self.assertRegex(self.answer(q)["한줄"], r"하루에 전기를 평균 \d+만 MWh 씁니다")
        self.assertNotIn("MWh", self.answer("어제 하루 전기 얼마나 썼어")["한줄"])
        self.assertIn("MW", self.answer("어제 최대부하 몇 메가와트였어")["한줄"])
        days = pd.date_range("2024-01-01", "2025-12-31")
        temp = pd.Series([-3.0 if d.month in (12, 1, 2) else 27.0 if d.month in (6, 7, 8) else 15.0 for d in days], days) + pd.Series(range(len(days)), days) % 5
        use = pd.Series([70000 - 700 * v if d.month in (12, 1, 2) else 20000 + 2000 * v if d.month in (6, 7, 8) else 60000 for d, v in temp.items()], days)
        d = replace(self.data, demand=use.repeat(24).set_axis(pd.date_range("2024-01-01", "2025-12-31 23:00", freq="h")), weather=pd.DataFrame({"기온": temp, "일조": 5.0}))
        a = web.reply("기온이 1도 내려가면 전기 얼마나 더 써", d, TODAY)
        self.assertIn("(700MW) 더 씁니다", a["한줄"])
        self.assertIn("(2,000MW) 더 씁니다", web.reply("더워지면 전기 얼마나 더 써", d, TODAY)["한줄"])

    def test_hot_days_are_counted_by_the_afternoon(self):
        days = pd.date_range("2025-01-01", "2025-12-31")
        w = pd.DataFrame({"기온": 20.0, "최고": [31.0 if d.month == 7 else 25.0 for d in days], "최저": [-1.0 if d.month == 1 else 10.0 for d in days], "일조": 5.0}, index=days)
        d = replace(self.data, weather=w)
        self.assertIn("전국 평균 최고기온이 30°C를 넘은 날은 31일", web.reply("작년에 30도 넘는 날 며칠이었어", d, TODAY)["답"])
        self.assertIn("영하로 내려간 날은 31일", web.reply("작년에 영하로 떨어진 날 며칠이나 돼", d, TODAY)["답"])

    def test_heat_waves(self):
        at = pd.MultiIndex.from_product([pd.date_range("2025-01-01", "2025-12-31"), ["서울", "대구"]])
        hot = [(34.0 if t.month == 8 and (s == "대구" or t.day <= 11) else 20.0) for t, s in at]
        d = replace(self.data, spots=pd.DataFrame({"기온": 20.0, "최고": hot, "최저": 15.0, "강수": 0.0}, index=at))
        self.assertIn("평균 21.0일", web.reply("폭염 며칠 있었어 작년에", d, TODAY)["답"])
        self.assertIn("2025년 서울에서 낮 기온이 33°C 이상 오른 날은 11일", web.reply("작년 서울 폭염일수", d, TODAY)["답"])
        self.assertFalse(web.reply("내년 폭염 며칠일까", d, TODAY)["됨"])

    def test_tomorrow_morning(self):
        a = self.answer("내일 아침에 많이 추워?", date(2026, 12, 26))
        self.assertIn("아침 기온은 하루 최저기온으로 답합니다", a["알림"])
        self.assertIn("최저기온", a["한줄"])


    def test_as_people_say_it(self):
        day = date(2026, 12, 26)
        self.assertTrue(self.answer("연말에 비 와?", day)["됨"])
        self.assertTrue(self.answer("연말에 추워?", day)["됨"])
        self.assertIn("2025년 12월 21일~12월 31일", self.answer("작년 연말에 전기 얼마나 썼어", day)["답"])
        for q in ("전기 많이 쓰는 도시", "어느 동네가 전기 제일 많이 써", "전기 제일 많이쓰는 지역 어디"):
            self.assertFalse(self.answer(q)["됨"], q)  # 전국 수요로 답하지 않는다
            self.assertIn("어느 지역이 많이 쓰는지는 알 수 없습니다", self.answer(q)["답"])
        want = self.answer("전기 제일 많이 쓰는 시간 언제야")["한줄"]
        for q in ("전기 많이 쓰는 시간 언제야", "사람들이 전기 언제 제일 많이 써", "전기 언제 많이 써"):
            self.assertEqual(self.answer(q)["한줄"], want, q)
        self.assertIn("가장 많이 쓴 달은", self.answer("아파트 관리사무소인데 전기 많이 쓰는 달이 언제야")["한줄"])
        self.assertIn("지금 이 시각의 날씨는 자료에 없어", self.answer("지금 밖에 추워", day)["알림"])

    def test_this_week_is_compared_with_the_same_days(self):
        """이번 주는 아직 안 끝났다. 평일 며칠을 주말까지 든 지난주 전체와 견주면 늘 더 쓴 것으로 나온다."""
        plan = lambda q, day: planner.RulePlanner().plan(q, self.data, day)["분석"][0]  # noqa: E731
        for q in ("이번 주 전기 지난주보다 많이 썼어?", "이번 주랑 지난주 전기 비교", "지난주보다 전기 많이 썼어?"):
            st = plan(q, date(2026, 12, 23))
            self.assertEqual((st["시작"], st["끝"], st["비교_시작"], st["비교_끝"]), ("2026-12-21", "2026-12-23", "2026-12-14", "2026-12-16"), q)
        monday = self.answer("이번 주 전기 지난주보다 많이 썼어?", date(2026, 12, 21))
        self.assertIn("지난주 월요일과 비교해 답합니다", monday["알림"])
        a = self.answer("이번 주 날씨 지난주보다 추웠어?", date(2026, 12, 26))
        self.assertRegex(a["한줄"], "12월 21일~12월 25일은 12월 1[45]일~12월 18일")  # 두 쪽 모두 잰 날까지만

    def test_going_home_and_this_morning(self):
        day = date(2026, 12, 26)
        self.assertTrue(self.answer("퇴근하고 집에 가는데 오늘 저녁 비 와?", day)["됨"])
        self.assertIn("전국", self.answer("출근하는데 오늘 추워?", day)["한줄"])  # 「하는데」를 「…하는 곳」으로 읽지 않는다
        self.assertIn("최저기온", self.answer("오늘 새벽에 몇 도까지 떨어졌어", day)["한줄"])
        for q in ("서울에서 대구까지 얼마나 걸려", "인천에서 부산까지 거리"):
            self.assertIn("거리, 걸리는 시간은 자료에 없습니다", self.answer(q)["답"])
        self.assertTrue(self.answer("1월부터 3월까지 전기 얼마나 썼어")["됨"])

    def test_dry_days_are_not_the_wettest(self):
        """「비 안 오는 날」에 비가 가장 널리 올 날을 답하지 않는다."""
        day = date(2026, 12, 26)
        a = self.answer("이번 주말 서울 비 안 오는 날 언제야", day)
        self.assertRegex(a["한줄"], "오지 않을 것으로 예상하는 날은|확률이 가장 낮은 날은")
        for q in ("아기랑 산책하기 좋은 날 언제야", "빨래하기 좋은 날 언제야", "날씨 좋은 날 언제야"):
            a = self.answer(q, day)
            self.assertIn("비나 눈이 올 확률이 낮은지로 답합니다", a["알림"], q)
            self.assertNotIn("가장 널리", a["답"], q)

    def test_grade_and_snow_and_minus(self):
        want = self.answer("작년에 전기 제일 많이 쓴 날은?")["한줄"]
        for who in ("고3인데", "초등학교 3학년인데", "중2라서"):
            self.assertEqual(self.answer(f"{who} 작년에 전기 제일 많이 쓴 날은?")["한줄"], want, who)
        for q in ("첫눈 언제 왔어", "눈 언제 왔어"):
            self.assertIn("눈이 온 때를 찾지 못했습니다", self.answer(q)["답"])
        self.assertIn("0원 아래로 내려간 적은 없", self.answer("도매가격 마이너스 된 적 있어?")["답"])

    def test_gap_between_sale_and_lease(self):
        nation = {"인천": NATION["인천"] | {"84㎡(만원)": 49500, "전세 84㎡(만원)": 34000}}
        for q in ("집값이 전세보다 얼마나 비싸 인천", "인천 매매가랑 전세가 차이"):
            a = money.reply(q, {"nation": nation})["답"]
            self.assertTrue(a.startswith("인천의 84㎡ 안팎 아파트는 매매가가 전세금보다 1억 5,500만 원 비쌉니다"), a)

    def test_thirty_pyeong_is_84(self):
        nation = {"인천": NATION["인천"] | {"84㎡(만원)": 49500}}
        for q in ("송도 34평 시세", "송도 30평대 아파트 얼마"):
            a = money.reply(q, {"nation": nation})["답"]
            self.assertTrue(a.startswith("30평대는 전용면적 84㎡ 안팎으로 보고 답합니다. "), a)
            self.assertNotIn("넣지 못했습니다", a)
        self.assertIn("넣지 못했습니다", money.reply("송도 25평 아파트 얼마", {"nation": nation})["답"])

    def test_same_dong_in_other_gu(self):
        """「강남구 논현동」을 인천 논현동으로, 「강남구 신사동」을 은평구 신사동으로 답하지 않는다."""
        n = json.loads(json.dumps(NATION))
        dong = lambda gu, name, many: DONG | {"구": gu, "동": name, "거래": many, "㎡당(만원)": 1000, "1년(%)": 1.0, "전세가율(%)": 50}  # noqa: E731
        n["인천"]["동"].append(dong("남동구", "논현동", 845))
        n["서울"] = NATION["인천"] | {"지역": "서울", "구": [GU | {"구": k, "㎡당(만원)": 1000, "1년(%)": 1.0, "전세 1년(%)": 3.0, "전세가율(%)": 45} for k in ("강남구", "은평구", "관악구")],
                                 "동": [dong("강남구", "논현동", 129), dong("은평구", "신사동", 273), dong("강남구", "신사동", 29), dong("강남구", "역삼동", 272)]}
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        for q in ("강남구 논현동 집값", "강남 논현동 집값", "서울 논현동 집값"):
            self.assertTrue(say(q).startswith("강남구 논현동"), q)
        self.assertTrue(say("강남구 신사동 집값").startswith("강남구 신사동"))
        self.assertTrue(say("남동구 논현동 집값").startswith("남동구 논현동"))
        self.assertTrue(say("논현동 집값").startswith("같은 이름이 서울 강남구에도 있지만, 인천 남동구로 답합니다. 남동구 논현동"))
        self.assertTrue(say("신사동 집값").startswith("같은 이름이 서울 강남구에도 있지만, 서울 은평구로 답합니다. 은평구 신사동"))
        self.assertIn("관악구 신사동은 최근 1년 거래가 적어", say("관악구 신사동 집값"))
        a = say("강남구 논현동이랑 역삼동 집값 비교")
        self.assertIn("강남구 논현동", a)
        self.assertIn("강남구 역삼동", a)

    def test_new_year_in_december_is_ahead(self):
        """12월 말에 말하는 새해 첫날은 지난 1월 1일이 아니다."""
        day = date(2026, 12, 28)
        for q in ("새해에 전기 예측", "새해 첫날 전기 얼마나 쓸까", "신정에 전기 얼마나 써", "내년 첫날 전기 얼마나 쓸까"):
            got = ahead.find(q, day)
            self.assertEqual(got and got[:2], (date(2027, 1, 1),) * 2, q)
        self.assertEqual(ahead.find("새해 전날 전기 예측", day)[:2], (date(2026, 12, 31),) * 2)
        for q in ("작년 새해 첫날 전기 얼마나 썼어", "올해 신정에 전기 얼마나 썼어"):
            self.assertIsNone(ahead.find(q, day), q)
        self.assertIsNone(ahead.find("신정에 전기 얼마나 써", date(2026, 12, 5)))  # 아직 예측이 없는 때에는 지난 신정으로 답한다
        self.assertIsNone(ahead.find("새해 첫날 전기 얼마나 썼어", date(2027, 1, 3)))

    def test_unfinished_month_is_cut_in_both_years(self):
        days = pd.date_range("2025-12-01", "2025-12-31").union(pd.date_range("2026-12-01", "2026-12-25"))
        w = pd.DataFrame({"기온": [5.0 if d.year == 2026 else -20.0 if d.day > 25 else 3.0 for d in days], "일조": 6.0}, index=days)
        a = web.reply("작년 12월이랑 올해 12월 기온 차이", replace(self.data, weather=w), TODAY)["답"]
        self.assertIn("평균 2.0°C 낮았습니다", a)
        self.assertIn("두 해 모두 그날까지만 비교했습니다", a)

    def test_opening_a_shop_where_fewest(self):
        """「차리려는데」가 붙어도 물은 것은 가게가 적은 동네의 순서다."""
        for q, rest in (("미용실 차리려는데 연수구에서 미용실 제일 적은 동네", "연수구에서 미용실 제일 적은 동네"), ("카페 차리려는데 인천에서 제일 적은 동네", "인천에서 카페 제일 적은 동네"),
                        ("연수구에서 미용실 차리려는데 제일 적은 동네", "연수구에서 미용실 제일 적은 동네")):
            asked = []
            topic.reply(q, self.data, TODAY, None, lambda x: asked.append(x) or {"됨": True, "답": ""})
            self.assertEqual([" ".join(x.split()) for x in asked], [rest], q)

    def test_business_and_weather(self):
        r = topic.swap("내일 장사 잘될까 비 와?", lambda x: {"됨": True, "답": x, "알림": ""})
        self.assertEqual(r["답"], "장사가 어떨지는 이 자료로 알 수 없어 날씨로만 답합니다. 내일 비 와?")

    def test_day_without_month(self):
        """달을 말하지 않은 날짜는 앞일이면 엿새 안의 그 날, 지난 일이면 가장 최근의 그 날이다."""
        day = date(2026, 12, 28)
        for q, a in (("31일 저녁에 서울 눈 와?", "12월 31일 저녁에 서울 눈 와?"), ("31일 전기 얼마나 쓸까", "12월 31일 전기 얼마나 쓸까"), ("2일에 부산 추워?", "1월 2일에 부산 추워?"),
                     ("25일 전기 얼마나 썼어", "12월 25일 전기 얼마나 썼어")):
            self.assertEqual(words.bare_day(q, day), a)
        for q in ("12일 동안 전기 얼마나 썼어", "폭염 30일 넘었어?", "3일 전 날씨 어땠어", "3일 전에 비 왔어?", "3일 예측", "12월 25일 전기", "15일에 서울 추워?", "25일부터 28일까지 전기 얼마나 썼어"):
            self.assertEqual(words.bare_day(q, day), q)

    def test_dong_split_into_ga(self):
        n = json.loads(json.dumps(NATION))
        dong = lambda name, many: DONG | {"구": "성동구", "동": name, "거래": many, "㎡당(만원)": 2601, "1년(%)": 7.5, "전세가율(%)": 44}  # noqa: E731
        n["서울"] = NATION["인천"] | {"지역": "서울", "구": [GU | {"구": "성동구", "㎡당(만원)": 2385, "1년(%)": 10.8, "전세 1년(%)": 3.0, "전세가율(%)": 45}], "동": [dong("성수동2가", 71), dong("성수동1가", 85)]}
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        self.assertTrue(say("성수동 집값").startswith("성수동은 1가·2가로 나뉘어 있어, 거래가 가장 많은 성수동1가로 답합니다. 성동구 성수동1가"))
        self.assertTrue(say("성수동2가 집값").startswith("성동구 성수동2가"))

    def test_month_of_last_year_alone(self):
        q = words._than_last_year("작년 11월이랑 비교하면 전기 더 썼어?", date(2026, 12, 25), date(2026, 12, 25))
        self.assertTrue(q.startswith("2026-11-01 ~ 2026-11-30 비교 2025-11-01 ~ 2025-11-30"), q)


def two_sidos():
    """구가 여럿인 도시(수원), 흔한 말과 같은 구(동안구), 이름이 겹치는 동(중동)이 있는 경기와 인천 · 서울."""
    n = json.loads(json.dumps(NATION))
    gu = lambda name, up, m2, **k: GU | {"구": name, "1년(%)": up, "㎡당(만원)": m2, "84㎡(만원)": m2 * 80, "전세 84㎡(만원)": m2 * 50, "전세 1년(%)": 2.0, "3달(%)": 1.0, "5년(%)": 3.0, "전세가율(%)": 60, **k}  # noqa: E731
    dong = lambda g, name, many, m2=700: DONG | {"구": g, "동": name, "거래": many, "㎡당(만원)": m2, "1년(%)": 7.5, "3년(%)": 9.0, "전세가율(%)": 60}  # noqa: E731
    whole = {"3달(%)": 1.0, "3년(%)": 5.0, "10년(%)": 20.0, "84㎡(만원)": 57200, "전세 84㎡(만원)": 38000}
    n["인천"] |= whole | {"1년(%)": .9, "5년(%)": -22.6, "84㎡(만원)": 49500, "전세 84㎡(만원)": 34000}
    n["서울"] = NATION["인천"] | whole | {"지역": "서울", "1년(%)": 15.2, "5년(%)": 9.6, "84㎡(만원)": 109000, "구": [gu("마포구", 8.0, 2000), gu("중구", 8.0, 1900)], "동": [dong("마포구", "중동", 76)]}
    none = {"3달(%)": None, "1년(%)": None, "5년(%)": None}
    n["경기"] = NATION["인천"] | whole | {"지역": "경기", "1년(%)": 9.2, "5년(%)": -11.6, "구": [gu("수원 영통구", 22.6, 881), gu("수원 장안구", 14.2, 748), gu("안양 동안구", 25.8, 1237), gu("시흥시", -.7, 579), gu("과천시", None, 2918, **none), gu("부천 원미구", 11.3, 760)],
                                   "동": [dong("부천 원미구", "중동", 2246), dong("수원 영통구", "이의동", 473, 1465), dong("수원 영통구", "하동", 359, 1283), dong("수원 장안구", "정자동", 300), dong("시흥시", "지금동", 90)]}
    return n


def many_sidos():
    """시도 일곱 곳이 찬 때. 김해시 안동과 안동시, 구미시 거의동, 고령군이 있다."""
    n = two_sidos()
    base = n["서울"]
    gu = lambda name, up, rate=60: base["구"][0] | {"구": name, "1년(%)": up, "전세가율(%)": rate, "1년 거래": 500, "안": [name]}  # noqa: E731
    dong = lambda g, name: base["동"][0] | {"구": g, "동": name}  # noqa: E731
    for k, up, gus, dongs in (("부산", .3, [gu("해운대구", 2.0), gu("연제구", 2.9)], []), ("대구", -3.0, [gu("수성구", -2.0), gu("남구", -5.0)], []),
                              ("경남", 2.3, [gu("김해시", -9.0), gu("거제시", 1.0)], [dong("김해시", "안동"), dong("김해시", "내동")]),
                              ("경북", -.4, [gu("안동시", 2.6, 80), gu("구미시", 1.0), gu("고령군", -1.0)], [dong("구미시", "거의동"), dong("구미시", "옥계동")])):
        n[k] = base | {"지역": k, "1년(%)": up, "구": gus, "동": dongs}
    return n


class NationAskedTest(unittest.TestCase):
    """경기 집값이 들어온 날(12/28) 「부천 집값」 「수원 집값」에 인천 값을 답하던 것."""

    def say(self, q, n=None):
        return money.reply(q, {"nation": n or two_sidos()})

    def test_city_with_several_gu(self):
        a = self.say("수원 집값")["답"]
        self.assertTrue(a.startswith("수원시에서 84㎡ 안팎 아파트의 중간값은 영통구 7억 480만 원, 장안구 5억 9,840만 원입니다. 아파트값은 1년 사이 영통구가 가장 많이 올랐고(+22.6%), 장안구가 가장 적게 올랐습니다(+14.2%)."), a)
        self.assertIn("전체를 합친 값은 아직", a)
        a = self.say("수원 전세 얼마")["답"]
        self.assertTrue(a.startswith("수원시에서 84㎡ 안팎 아파트 전세금의 중간값은 영통구 4억 4,050만 원, 장안구 3억 7,400만 원입니다."), a)
        self.assertTrue(self.say("수원 사는데 집값 얼마야")["답"].startswith("수원시에서 84㎡ 안팎 아파트의 중간값은 영통구"))
        self.assertEqual(self.say("서울 84제곱 얼마야"), self.say("서울 84㎡ 아파트 얼마야"))
        self.assertTrue(self.say("서울 84제곱 얼마야")["됨"])
        self.assertTrue(self.say("수원에서 제일 비싼 동네")["답"].startswith("수원시에서 아파트 1㎡ 값이 가장 비싼 동은 수원 영통구 이의동"))
        self.assertTrue(self.say("수원 장안구 집값")["답"].startswith("수원 장안구의 84㎡"))
        self.assertTrue(self.say("수원이랑 시흥 집값 비교")["답"].startswith("수원시는 한데 합친 값이 없어 영통구, 장안구로 나누어 답합니다. "), self.say("수원이랑 시흥 집값 비교")["답"])

    def test_city_with_its_own_value(self):
        n = two_sidos()
        n["경기"]["시"] = [n["경기"]["구"][0] | {"구": "수원시", "1년(%)": 18.0, "㎡당(만원)": 820}]
        a = self.say("수원 집값", n)["답"]
        self.assertTrue(a.startswith("수원시의 84㎡ 안팎 아파트는 중간값이 7억 480만 원입니다."), a)
        self.assertIn("수원시 아파트값은 1년 사이 18.0% 올랐습니다.", a)
        self.assertIn("영통구가 가장 많이 올랐고(+22.6%)", a)
        self.assertNotIn("아직", a)
        self.assertTrue(self.say("수원이랑 시흥 집값 비교", n)["답"].startswith("지난 1년 아파트값 변화는 수원시가 +18.0%로 더 높습니다."))

    def test_names_that_are_common_words(self):
        for q in ("인천 3년 동안 집값 얼마나 떨어졌어", "지금 집값 어때", "3년 동안 집값"):
            a = self.say(q)["답"]
            self.assertNotIn("동안구", a, q)
            self.assertNotIn("지금동", a, q)
        self.assertIn("안양 동안구 아파트값", self.say("동안구 집값")["답"])

    def test_same_dong_in_other_sido(self):
        self.assertTrue(self.say("부천 중동 집값")["답"].startswith("부천 원미구 중동"))
        self.assertTrue(self.say("중동 집값")["답"].startswith("같은 이름이 서울 마포구에도 있지만, 경기 부천 원미구로 답합니다."))
        self.assertTrue(self.say("마포 중동 집값")["답"].startswith("마포구 중동"))

    def test_sidos_side_by_side(self):
        for q in ("수도권 집값", "서울 경기 인천 중에 집값 어디가 제일 올랐어", "서울 인천 경기 어디가 제일 많이 올랐어"):
            self.assertTrue(self.say(q)["답"].startswith("1년 사이 아파트값이 가장 많이 오른 곳은 서울(+15.2%)입니다. 경기는 +9.2%, 인천은 +0.9%입니다."), q)
        self.assertTrue(self.say("서울이랑 인천 전세 어디가 싸")["답"].startswith("84㎡ 안팎 아파트의 전세금은 인천이 더 쌉니다."))
        self.assertTrue(self.say("전국 집값")["답"].startswith("전국 집값은 아직 다 모으지 못해, 지금까지 모은 인천·서울·경기로 답합니다."))
        a = self.say("서울이랑 부산 집값 비교")
        self.assertFalse(a["됨"])
        self.assertIn("부산 집값 자료는 아직", a["답"])
        self.assertIsNone(self.say("서울이랑 인천 중에 인구 어디가 더 많이 올랐어"))

    def test_no_place_means_the_nation(self):
        """시도가 여섯 넘게 찼는데도 「집값 어때?」에 인천으로만 답하던 것(우준 12/31 「집값은 수도권만 적용되어있는 거 같은데」)."""
        n = many_sidos()
        for q in ("요즘 집값 어때?", "전국 집값"):
            a = self.say(q, n)["답"]
            self.assertTrue(a.startswith("전국 집값은 아직 다 모으지 못해, 대전·세종·울산·광주·충남·충북·강원·전북·전남·제주를 뺀 7개 시도로 답합니다. 1년 사이 시도 7곳 가운데 5곳에서"), a)
            self.assertIn("가장 많이 오른 곳은 서울(+15.2%)이고", a)
            self.assertIn("가장 많이 내린 곳은 대구(-3.0%)입니다", a)
            self.assertNotIn("인천으로 답합니다", a)
        self.assertIn("전세가율이 가장 높은 시·군·구는 경북 안동시(80%)", self.say("전세가율 높은 곳", n)["답"])
        self.assertIn("매매가 가장 많은 시·군·구는", self.say("아파트 거래 제일 많은 곳", n)["답"])
        self.assertIn("가장 많이 내린 시·군·구는 경남 김해시", self.say("안 오른 구", n)["답"])
        self.assertTrue(self.say("인천 집값", n)["답"].startswith("인천의 84㎡"))
        self.assertTrue(self.say("요즘 집값 어때?")["답"].startswith("지역 이름이 없어 인천으로 답합니다."))  # 몇 곳만 찼을 때는 그대로
        full_ = {k: n.get(k) or n["대구"] | {"지역": k} for k in money.SIDO}
        self.assertTrue(self.say("요즘 집값 어때?", full_)["답"].startswith("지역 이름이 없어 전국으로 답합니다. 1년 사이 시도 17곳"))

    def test_tried_but_not_predicted(self):
        self.assertTrue(self.say("부산 집값 오를까?", many_sidos())["답"].startswith("부산은 앞날을 예상해 봐도 「지금 그대로일 것」이라고"))
        self.assertTrue(self.say("부산 집 사도 될까?", many_sidos())["답"].startswith("앞으로 오를지 내릴지는"))

    def test_town_names_that_are_words(self):
        """새 시도의 동 이름이 흔한 말이거나 더 이름난 시군과 같아 엉뚱한 곳으로 답하던 것."""
        n = many_sidos()
        self.assertTrue(self.say("안동 집값", n)["답"].startswith("안동시의 84㎡"))
        self.assertTrue(self.say("김해 안동 집값", n)["답"].startswith("김해시 안동의 84㎡"))
        self.assertNotIn("거의동", self.say("집값 거의 안 오른 동네는?", n)["답"].replace("경북 구미시 거의동", ""))
        self.assertIn("고령군", self.say("고령 집값", n)["답"])
        for q in ("고령 인구 많은 동네 집값", "고령자 많은 동네 집값"):
            self.assertNotIn("고령군", self.say(q, n)["답"][:120], q)

    def test_new_town_names(self):
        self.assertTrue(self.say("광교 집값")["답"].startswith("광교는 이의동, 하동에 걸쳐 있어, 거래가 가장 많은 수원 영통구 이의동으로 답합니다."))

    def test_few_deals(self):
        a = self.say("과천 집값")["답"]
        self.assertNotIn("모자랍니다", a)
        self.assertIn("최근 거래가 적어 값이 얼마나 올랐는지는 계산하지 못했습니다.", a)

    def test_price_per_pyeong(self):
        self.assertIn("3.3㎡(한 평)로 치면 4,843만 원입니다", self.say("이의동 평당 얼마")["답"])
        a = self.say("경기에서 제일 비싼 동네 평당 얼마야")["답"]
        self.assertTrue(a.startswith("경기에서 아파트 3.3㎡(한 평) 값이 가장 비싼 동은 수원 영통구 이의동(4,843만 원)"), a)

    def test_many_dongs_stay_fast(self):
        """전국의 동 수천 곳을 정규식으로 하나씩 찾으면 답 하나에 5초 넘게 걸린다."""
        n = two_sidos()
        n["경기"]["동"] += [DONG | {"구": "시흥시", "동": f"{a}{b}{c}동", "거래": 30} for a in "가나다라마바사아자차카타" for b in "고노도로모보소오조초" for c in "구누두루무부수우주추"]
        t = time.perf_counter()
        self.say("수원 집값", n)
        self.assertLess(time.perf_counter() - t, 1.5)


class ComingDayTest(unittest.TestCase):
    def test_weekday_of_weather(self):
        """「수요일에 대구 추워?」의 수요일은 다가오는 수요일이다. 「목요일에 대구 추워?」에 지난주 날씨를 답했다."""
        day = date(2026, 12, 28)
        for q, a in (("수요일에 대구 추워?", "12월 30일에 대구 추워?"), ("목요일 대구 기온", "12월 31일 대구 기온"), ("월요일 비 와?", "오늘 비 와?"), ("이번 주 수요일에 비 와?", "12월 30일에 비 와?"),
                     ("다음 주 화요일에 부산 추워?", "1월 5일에 부산 추워?")):
            self.assertEqual(words.coming_day(q, day), a)
        for q in ("토요일에 대구 추웠어?", "수요일 전기 얼마나 써", "지난 수요일 날씨", "토요일이 일요일보다 추워?", "수요일에 집값"):
            self.assertEqual(words.coming_day(q, day), q)

    def test_clothes_get_the_forecast(self):
        ask = lambda x: {"됨": True, "답": x, "알림": ""}  # noqa: E731
        front = "무엇을 입을지 고르실 수 있게 예상 기온으로 답합니다. "
        for q, a in (("내일 뭐 입지?", "내일 추워?"), ("내일 패딩 입어야 돼?", "내일 추워?"), ("대구 내일 옷 어떻게 입어", "대구 내일 추워?"), ("제주 가는데 반팔 입어도 돼?", "오늘 제주 가는데 추워?")):
            self.assertEqual(aside.clothes(q, date(2026, 12, 28), ask)["답"], front + a, q)
        self.assertEqual(aside.clothes("내일 뭐 입지?", date(2026, 7, 28), ask)["답"], front + "내일 더워?")
        self.assertIsNone(aside.clothes("옷가게 제일 많은 동네", date(2026, 12, 28), ask))

    def test_today_against_the_record(self):
        x = pd.Series([50000.0] * 48, index=pd.date_range("2026-12-27", periods=48, freq="h"))
        x.iloc[5], x.iloc[30] = 90000.0, 81000.0
        a = ever.record("역대 최대수요랑 오늘 비교하면", SimpleNamespace(demand=x), date(2026, 12, 28))["답"]
        self.assertIn("6시, 81,000MW", a)
        self.assertIn("9,000MW(10.0%) 적습니다", a)
        self.assertIsNone(ever.record("역대 최대수요는 언제야", SimpleNamespace(demand=x), date(2026, 12, 28)))

    def test_usual_winter_is_the_last_one(self):
        """「울릉도 겨울에 눈 많이 와?」에 오늘 눈이 올지로 답하던 것."""
        ask = lambda x: {"됨": True, "답": x, "알림": ""}  # noqa: E731
        self.assertTrue(aside.snowy("울릉도 겨울에 눈 많이 와?", ask)["답"].endswith("답합니다. 울릉도 지난겨울에 눈 많이 와?"))
        for q in ("올겨울 눈 많이 와?", "울릉도 내일 눈 많이 와?", "작년 겨울에 눈 많이 왔어?", "겨울에 전기 많이 써?", "이번 겨울에 눈 많이 올까"):
            self.assertIsNone(aside.snowy(q, ask), q)

    def test_students_are_counted_by_age(self):
        """동네마다 학생을 센 자료는 없다. 10대로 답하면서 그 말을 하지 않던 것."""
        for q, age in (("수원 학생 몇 명 살아", "10대"), ("고등학생 많은 도시", "10대"), ("대학생 많은 도시", "20대")):
            a = town.reply(q, Places())["답"]
            self.assertTrue(a.startswith(f"학교에 다니는 학생을 센 자료는 동네마다 없어 그곳에 사는 {age}로 답합니다. "), (q, a))
        self.assertNotIn("학교에 다니는", town.reply("수원 10대 몇 명 살아", Places())["답"])

    def test_next_asks_stay_in_the_field(self):
        """미세먼지를 물은 사람에게 「지금 홍대 붐벼?」를 권하던 것."""
        for note, mean, want in (("출처: 에어코리아", "미세먼지", "미세먼지"), ("출처: 서울 실시간 도시데이터", "붐비는 곳", "붐비|붐벼|한산")):
            for q in easy.next_asks({"메모": [note], "읽은 뜻": mean})[:2]:
                self.assertRegex(q, want)

    def test_won_over_a_line(self):
        months = [str(p) for p in pd.period_range("2024-01", "2025-12", freq="M")]
        sheet = {"환율": {"달": dict(zip(months, [1300.0] * 20 + [1410.0, 1470.0, 1430.0, 1435.0]))}}
        say = lambda q: facts.won(q, sheet, {}, date(2026, 12, 28))["답"]  # noqa: E731
        self.assertIn("1,500원을 넘은 적은 없습니다. 가장 높았던 때는 2025년 10월(1,470.0원)", say("환율 1500원 넘은 적 있어?"))
        self.assertIn("1,400원을 넘은 적은 4번 있습니다. 처음은 2025년 9월, 마지막은 2025년 12월", say("환율 1400원 넘은 적 있어?"))


class NightAskedTest(unittest.TestCase):
    """12/29 새벽에 물은 것. 신촌 · 이대 앞 월세에 인천 값을, 재생에너지 비중에 유연탄 비중을 답하던 것."""

    @classmethod
    def setUpClass(cls):
        cls.data = full()

    def answer(self, q, today=TODAY, **k):
        return web.reply(q, replace(self.data, **k), today)

    def seoul(self):
        n = json.loads(json.dumps(NATION))
        gu = lambda name, rent: GU | {"구": name, "㎡당(만원)": 1500, "1년(%)": 10.0, "전세 1년(%)": 3.0, "전세가율(%)": 50, money.RENT: rent}  # noqa: E731
        dong = lambda g, name, many, rent: DONG | {"구": g, "동": name, "거래": many, "㎡당(만원)": 1500, "1년(%)": 9.0, "전세가율(%)": 50, money.RENT: rent}  # noqa: E731
        n["서울"] = NATION["인천"] | {"지역": "서울", "구": [gu("서대문구", 90), gu("마포구", 110), gu("노원구", 45), gu("동작구", 80)],
                                 "동": [dong("서대문구", "대현동", 80, 110), dong("마포구", "노고산동", 40, 100), dong("마포구", "서교동", 60, 120), dong("동작구", "사당동", 200, 58), dong("노원구", "월계동", 90, 30)]}
        return n

    def test_places_known_by_station_or_school(self):
        n = self.seoul()
        say = lambda q: money.reply(q, {"nation": n})  # noqa: E731
        self.assertTrue(say("신촌 집값")["답"].startswith("신촌은 서대문구 대현동, 마포구 노고산동에 걸쳐 있어, 거래가 가장 많은 서대문구 대현동으로 답합니다."), say("신촌 집값")["답"])
        for q in ("이대 앞 집값", "이대역 집값", "홍대입구역 집값", "홍대 근처 집값"):
            self.assertRegex(say(q)["답"], r"^(이대 앞은|이대역은|홍대는) (서대문구 대현동으로|마포구 서교동으로) 답합니다\. ", q)
        self.assertNotIn("대현동", say("이대로 가면 집값 오를까")["답"])
        self.assertNotIn("대현동", say("부산 신촌 집값")["답"])
        for q, a in (("한양대 앞 아파트 전세", "「한양대」가 어느 동네인지"), ("백석역 집값", "「백석역」이 어느 동네인지")):
            r = money.home(q, n, Places())
            self.assertFalse(r["됨"], q)
            self.assertIn(a, r["답"])
        for q in ("지하철역 근처 전세 싼 동네", "해당 지역 집값"):
            self.assertNotIn("어느 동네인지", money.home(q, n, Places())["답"], q)

    def test_rent_by_gu(self):
        n = self.seoul()
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        for q in ("서울에서 월세 제일 싼 구 어디야", "서울 월세 가장 싼 시 어디"):
            self.assertIn("가장 싼 구는 노원구(월 45만 원)입니다", say(q), q)
        self.assertIn("가장 비싼 구는 마포구(월 110만 원)", say("서울 월세 제일 비싼 구"))
        self.assertIn("말씀하신 50만 원보다 8만 원 비쌉니다", say("사당동 월세 50만원 이하"))
        self.assertIn("말씀하신 60만 원을 넘지 않습니다", say("사당동 월세 60만원 이하"))

    def test_renewables(self):
        a = self.answer("재생에너지 비중 얼마나 돼")["답"]
        self.assertIn("신재생은", a)
        self.assertIn("신재생에는 태양광이 들어 있지 않습니다", a)
        self.assertNotIn("유연탄", a)
        a = self.answer("태양광이랑 풍력 합치면 몇 프로야")["답"]
        self.assertIn("풍력이 들어 있는 「신재생」으로 답합니다", a)
        self.assertRegex(a, r"합치면 전체 발전량의 [\d.]+%")

    def test_before_the_morning_data(self):
        """새벽에는 어제 발전량과 오늘 가격이 아직 없다. 못 한다고만 하지 않고 가장 가까운 값으로 답하고 밝힌다."""
        last = self.data.gen.dropna().index.max().date()
        a = self.answer("어제 원전 비중", last + timedelta(days=2))
        self.assertTrue(a["됨"], a["답"])
        self.assertIn("어제 발전량은 아직 들어오지 않아 가장 최근 날로 답합니다", a["알림"])
        self.assertIn(f"{last.month}월 {last.day}일", a["답"])
        self.assertIn("자료가 있는 마지막 이틀을 비교해 답합니다", self.answer("어제랑 오늘 원전 비중 비교", last + timedelta(days=2))["알림"])
        day = date(2026, 12, 27)
        smp = self.data.smp
        a = self.answer("오늘 도매가격 제일 비싼 시간", day, smp=smp[smp.index < pd.Timestamp(day)])
        self.assertIn("오늘 가격은 아직 들어오지 않아 우리 모델의 예측으로 답합니다", a["알림"])
        self.assertIn("예측했습니다", a["답"])

    def test_mountains(self):
        asked = []
        ask = lambda x: asked.append(" ".join(x.split())) or {"됨": True, "답": "0.", "알림": "", "본문": []}  # noqa: E731
        a = topic.mountain("한라산 눈 왔어?", ask)
        self.assertTrue(a["답"].startswith("한라산 위에서 잰 값은 없어 가까운 제주의 값으로 답합니다. "))
        topic.mountain("북한산 등산 가는데 내일 눈 와?", ask)
        self.assertEqual(asked, ["제주 눈 왔어?", "서울 내일 눈 와?"])
        self.assertIsNone(topic.mountain("관악산 근처 아파트 집값 비교", ask))

    def test_bigger_means_people(self):
        ask = lambda x: {"됨": True, "답": x, "알림": ""}  # noqa: E731
        d = SimpleNamespace(town=SimpleNamespace(at={"광주": 1, "대전": 1}))
        self.assertEqual(topic.bigger("광주가 대전보다 커?", d, ask)["답"], "어느 쪽이 큰지는 사는 사람 수로 답합니다. 광주이랑 대전 인구 비교")
        self.assertIsNone(topic.bigger("원전이 석탄보다 커?", d, ask))

    def test_company_beside_the_index(self):
        d = {"날": "2026-12-23", "출처": "", "종목": {"삼성전자": ["005930", 100, 1e6, 1.0, 2.0, 50.0, 60.0], "카카오": ["035720", 100, 1e5, 1.0, 2.0, -30.0, 6.0], "NAVER": ["035420", 100, 1e5, 1.0, 2.0, -10.0, 6.0]}}
        m = {"지수": {"코스피": {"날": "2026-12-23", "1달(%)": 3.0, "3달(%)": 4.0, "1년(%)": 70.0, "3년(%)": 80.0}}}
        a = facts.beside_index("삼성전자랑 코스피 중에 뭐가 더 많이 올랐어", d, m)["답"]
        self.assertTrue(a.startswith("1년 사이 코스피가 더 많이 올랐습니다. 코스피는 +70.0%, 삼성전자는 +50.0%입니다."), a)
        a = facts.stock("카카오랑 네이버 중에 뭐가 더 떨어졌어", d)["답"]
        self.assertTrue(a.startswith("1년 사이 더 많이 떨어진 종목은 카카오입니다."), a)

    def test_year_end(self):
        x = pd.Series(70000.0, index=pd.date_range("2021-12-01", "2026-12-27 23:00", freq="h"))
        x[(x.index.month == 12) & (x.index.day >= 29) & (x.index.year != 2021)] = 63000.0
        a = habit.year_end("연말에 전기 왜 이렇게 적게 써", SimpleNamespace(demand=x), date(2026, 12, 28))["답"]
        self.assertIn("덜 쓴 해가 다섯 해 가운데 네 해였습니다", a)
        self.assertIn("2025년에는 12월 29~31일의 평일에 평균 63,000MW를 써서 1~24일의 평일(70,000MW)보다 10.0% 적었습니다", a)
        self.assertIsNone(habit.year_end("올해 연말 전기 예측", SimpleNamespace(demand=x), date(2026, 12, 28)))

    def test_names_inside_other_words(self):
        n = json.loads(json.dumps(NATION))
        n["인천"]["동"].append(DONG | {"구": "부평구", "동": "마정동", "㎡당(만원)": 500, "1년(%)": 1.0, "전세가율(%)": 60})
        self.assertNotIn("「얼」", money.reply("부평 아파트 얼마정도 해", {"nation": n})["답"])

    def test_part_of_day_price(self):
        """「새벽에 더 싸?」에 새벽의 값만 늘어놓지 않고 나머지 시간과 비교한다."""
        x = pd.Series(120.0, index=pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h"))
        x[x.index.hour < 6] = 90.0
        d = SimpleNamespace(smp={"SMP": x}, demand=x)
        a = habit.reply("야간 근무인데 새벽에 전기 쓰면 도매가격 더 싸?", d, date(2026, 12, 29))["답"]
        self.assertTrue(a.startswith("새벽의 도매가격(SMP)은 나머지 시간보다 평균 30.0원/kWh(25.0%) 쌉니다."), a)
        for q in ("새벽에 도매가격 제일 싼 시간", "어제 새벽 도매가격 비쌌어?", "내일 새벽 도매가격 싸?"):
            self.assertIsNone(habit.reply(q, d, date(2026, 12, 29)), q)

    def test_frost(self):
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        self.assertEqual(aside.freeze("이번 주에 서리 내릴까", ask)["답"], "서리나 동파를 알리는 예보는 자료에 없어 최저기온으로 답합니다. 이번 주에 최저기온은?")
        self.assertTrue(aside.freeze("수도관 얼까", ask)["답"].endswith("이번 주 최저기온은?"))
        for q in ("부평 아파트 얼마야", "전기 얼마나 써", "어제 서리 내렸어?", "비율이 얼마지"):
            self.assertIsNone(aside.freeze(q, ask), q)

    def test_rain_compared(self):
        self.assertIn("비 온 비교", talk.rain_last("작년 12월이랑 올해 12월 비 비교"))

    def test_two_parts_of_day(self):
        """「아침이 저녁보다」를 물으면 한 해 전과 비교하지 않고 두 때를 비교한다."""
        x = pd.Series(100.0, index=pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h"))
        x[x.index.hour < 9] = 80.0
        d = SimpleNamespace(smp={"SMP": x}, demand=x)
        say = lambda q: habit.reply(q, d, date(2026, 12, 29))["답"]  # noqa: E731
        self.assertTrue(say("아침이 저녁보다 전기 많이 써?").startswith("아침에는 저녁보다 전기를 평균 20.0%(20MW) 덜 씁니다."))
        self.assertTrue(say("밤이 낮보다 도매가격 싸?").startswith("밤의 도매가격(SMP)은 낮보다 평균 12.0원/kWh(12.0%) 쌉니다."))
        self.assertIn("밤은 20시부터 다음 날 5시까지", say("밤에 전기 쓰는 양이 낮보다 적어?"))
        self.assertIsNone(habit.two_parts("새벽 3시가 저녁 7시보다 싸?", d, date(2026, 12, 29)))

    def test_whole_year(self):
        x = pd.Series(50000.0, index=pd.date_range("2024-01-01", "2025-12-31 23:00", freq="h"))
        d = SimpleNamespace(smp={"SMP": x}, demand=x)
        a = habit.reply("작년 우리나라 전기 총 사용량 알려줘", d, date(2026, 12, 29))["답"]
        self.assertTrue(a.startswith("2025년 한 해 동안 우리나라가 쓴 전기는 모두 4,380억 kWh쯤입니다. 2024년(4,392억 kWh)보다 0.3% 적습니다."), a)
        for q in ("작년 8월 총 사용량", "올해 총 사용량", "하루 총 사용량"):
            self.assertIsNone(habit.whole_year(q, d, date(2026, 12, 29)), q)

    def test_top_days(self):
        x = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2026-12-28 23:00", freq="h"))
        x["2025-08-25 17:00"], x["2026-08-07 18:00"], x["2026-08-06 16:00"] = 95000.0, 94000.0, 93000.0
        d = SimpleNamespace(smp={"SMP": x}, demand=x)
        a = habit.reply("전기 1년 중에 제일 많이 쓴 날 톱2", d, date(2026, 12, 29))["답"]
        self.assertIn("가장 많이 쓴 날은 2026년 8월 7일(금)입니다. 18시에 94,000MW였습니다. 그다음은 2026년 8월 6일(목) 93,000MW입니다.", a)
        self.assertIn("2025년 8월 25일(월)", habit.reply("작년에 전기 많이 쓴 날 다섯 개", d, date(2026, 12, 29))["답"])
        self.assertIsNone(habit.top_days("8월 5일 전기 많이 쓴 날", d, date(2026, 12, 29)))

    def test_landmarks(self):
        """「경북대」를 경북으로, 「서면」을 순천시 서면으로 읽지 않는다."""
        t = Places()
        turn = lambda q: landmark.turn(q, t)  # noqa: E731
        self.assertEqual(turn("경북대 근처 원룸")[0], "대구 북구 원룸")
        self.assertEqual(turn("서면 월세 얼마야")[0], "부산 부산진구 부전동 월세 얼마야")
        self.assertEqual(turn("수원역 근처 집값")[1], "경기 수원시 팔달구 집값")
        self.assertEqual(turn("인하대학교 근처 월세")[0], "인천 미추홀구 용현동 월세")
        for q in ("서울대 경쟁률", "부산대 병원 어디야", "지금 서울역 사람 많아?", "순천 서면 인구", "천안 서면 인구", "부대찌개 가게", "수원역 충전기"):
            self.assertIsNone(turn(q) if "순천" not in q else None, q)
        self.assertEqual(landmark.tell(turn("경성대 부경대 월세")[2], True), "경성대와 부경대는 부산 남구 대연동으로 답합니다. ")
        self.assertEqual(landmark.tell(turn("서울대입구 월세")[2], True), "서울대입구는 서울 관악구 봉천동으로 답합니다. ")
        gone = {"됨": True, "답": "최근 거래가 적어 값이 얼마나 올랐는지는 계산하지 못했습니다.", "알림": ""}
        ask = lambda q: gone if "매산로" in q else {"됨": True, "답": q, "알림": ""}  # noqa: E731
        self.assertEqual(landmark.reply("수원역 집값", SimpleNamespace(town=t), ask)["답"], "수원역은 경기 수원시 팔달구로 답합니다. 경기 수원시 팔달구 집값")

    def test_landmark_places_exist(self):
        """적어 둔 곳의 시도와 구 이름 꼴. 구 이름이 틀리면 엉뚱한 곳으로 답한다."""
        for k, (side, gu, dong) in landmark.SPOT.items():
            self.assertRegex(gu, r"^(?:[가-힣]+시(?: [가-힣]+구)?|[가-힣]+구)$", k)
            self.assertIn(side, set(town.SIDO) | {"광주", "전남"}, k)
            self.assertTrue(not dong or dong.endswith(("동", "가")), k)

    def test_sell_dollars_and_waves(self):
        """「달러 팔까」와 「파도 높아?」를 모르는 말이라고 거절하던 것."""
        for q in ("달러 팔까", "달러 지금 팔아야 하나", "엔화 지금 살까", "유로 팔 때 됐어"):
            self.assertTrue(re.search(facts.WON, q) and re.search(facts.CHEAP, q), q)
        for q in ("주말에 강릉 가는데 파도 높아?", "대천 물때 알려줘", "속초 바다 수온"):
            self.assertIn("파도의 높이와 물때", topic.none(q)["답"], q)

    def test_won_level(self):
        """「쌀 때야?」에 여덟 해의 변화가 아니라 지금 값이 어디쯤인지로 답한다."""
        s = pd.Series([1000.0 + i for i in range(48)], index=pd.period_range("2023-01", periods=48, freq="M"))
        a = facts.won_level({"2026-12-28": {"엔": 1047.0}}, s, "엔", 100)["답"]
        self.assertTrue(a.startswith("엔화는 지금 비싼 편입니다. 2023년 1월부터 달마다 마지막 날의 값과 비교하면 지금이 가장 비쌉니다."), a)
        self.assertIn("그전까지 가장 비쌌던 때는 2026년 11월", a)
        s.iloc[-1] = 1010.0
        self.assertTrue(facts.won_level({"2026-12-28": {"달러": 1010.5}}, s, "달러", 1)["답"].startswith("달러는 지금 싼 편입니다. 2023년 1월부터 달마다 마지막 날의 값 47개 가운데 36개가 지금보다 비쌉니다."))
        for q in ("일본 여행 가는데 엔화 쌀 때야?", "유로 비싼 편이야?", "달러 비싼가", "엔화 비싸?", "달러 지금 살 때야?"):
            self.assertRegex(q, facts.CHEAP)
            self.assertRegex(q, facts.WON)
        for q in ("환율이 제일 비쌌던 달", "오늘 환율 얼마야"):
            self.assertNotRegex(q, facts.CHEAP)

    def test_index_of_past_year(self):
        x = {"달마다": {"2024-12": 2400.0, "2025-02": 2500.0, "2025-03": 2450.0, "2025-12": 4200.0}, "날": "2026-12-24", "종가": 5246.43}
        say = lambda q: (money.back_then("코스피", x, q, date(2026, 12, 29)) or {}).get("답")  # noqa: E731
        self.assertTrue(say("코스피 작년에 얼마나 올랐어?").startswith("2025년에 코스피가 75.0% 올랐습니다. 2024년 마지막 날 2,400.00에서"))
        self.assertTrue(say("코스피 작년 3월 어땠어").startswith("2025년 3월에 코스피가 2.0% 내렸습니다."))
        for q in ("코스피 작년보다 올랐어?", "코스피 올해 올랐어", "코스피 재작년에 어땠어", "코스피 12월에 올랐어?"):
            self.assertIsNone(say(q), q)

    def test_coming_month(self):
        steps = [{"종류": "가격", "끝": "2026-01-31"}]
        self.assertIn("가장 최근의 1월 값으로 답합니다", web.coming_month("1월에 도매가격 오를까", steps, date(2026, 12, 29)))
        self.assertIn("1월", web.coming_month("1월에 전기 도매가격 비싸질까", steps, date(2026, 12, 29)))
        for q in ("1월에 도매가격 올랐어?", "작년 1월에 많이 썼을까", "1월 도매가격"):
            self.assertEqual(web.coming_month(q, steps, date(2026, 12, 29)), "", q)

    def test_homework(self):
        self.assertEqual(aside.homework("중학생인데 숙제로 우리나라 전기 뭘로 만들어"), "우리나라 전기 뭘로 만들어")
        self.assertEqual(aside.homework("리포트 써야 되는데 2025년 월별 전력수요 정리해줘"), "2025년 월별 전력수요 정리해줘")
        self.assertEqual(aside.homework("회사 과제 때문에 작년 전기 최대수요 알려줘"), "작년 전기 최대수요 알려줘")
        for q in ("부평 과제 많은 학원", "보고서 뭐야", "어제 전기 사용량 보고서"):
            self.assertEqual(aside.homework(q), q)

    def test_made_of(self):
        """「뭘로 만드는지」는 발전원을 묻는 말이고, 지난 자료도 받아야 한 달 치로 답한다."""
        self.assertEqual(words.spell("우리나라 전기 뭘로 제일 많이 만드는지"), "우리나라 발전원 비중")
        self.assertRegex(words.spell("우리나라 전기 뭘로 제일 많이 만드는지"), fuel.NAMES)
        self.assertEqual(left.power_left("석탄 아직도 많이 써?", ["발전원"]), [])

    def test_window_and_births(self):
        self.assertTrue(air.asks("지금 창문 열어도 돼? 인천"))
        self.assertTrue(air.asks("환기해도 돼?"))
        for q in ("추운데 창문 열어도 돼?", "창문 청소 가게", "작년 미세먼지 어땠어"):
            self.assertFalse(air.asks(q), q)
        for q in ("결혼 제일 많이 하는 지역", "이혼 많이 하는 시도 어디"):
            self.assertRegex(q, births.PAT)

    def test_swing_ahead(self):
        i = pd.MultiIndex.from_product([[pd.Timestamp("2026-12-30")], ["의령", "서울"]])
        d = SimpleNamespace(sky=pd.DataFrame({"최저": [-6.0, -4.0], "최고": [8.0, 2.0]}, index=i), spots=pd.DataFrame(index=i), spots_ahead=pd.DataFrame())
        a = talk.swing_ahead("내일 일교차 큰 곳 어디야", d, date(2026, 12, 29))["답"]
        self.assertTrue(a.startswith("2026-12-30 일교차가 가장 클 곳은 의령(14.0°C)로 예상합니다."), a)
        self.assertIsNone(talk.swing_ahead("내일 일교차", d, date(2026, 12, 29)))

    def test_year_ago_and_beach(self):
        """「1년 전보다」는 작년보다와 같은 뜻이고, 「오늘」의 「늘」 때문에 제 사정을 못 떼는 일이 없다."""
        x = pd.Series(100.0, index=pd.date_range("2025-01-01", "2026-12-28 23:00", freq="h"))
        say = lambda q: words.plain(q, date(2026, 12, 29), x, x)  # noqa: E731
        self.assertEqual(say("전기 도매가격 1년 전보다 비싸?"), say("전기 도매가격 작년보다 비싸?"))
        self.assertNotIn("작년", say("전기 도매가격 11년 전보다 비싸?"))
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        self.assertEqual(aside.alone("오늘 부산 보러 가는데 비 와?", SimpleNamespace(town=SimpleNamespace(at={"부산": 1})), ask)["답"], "오늘 부산 비 와?")
        for q in ("올해 결혼 작년보다 많이 했어?", "이혼 작년보다 줄었어?"):
            self.assertRegex(q, births.PAT)

    def test_shrinking_fast(self):
        """빨리 주는 곳은 사람 수가 아니라 비율로 줄 세운다."""
        self.assertEqual(town.unread("제일 빨리 줄어드는 시도"), [])
        for q, hit in (("인구가 제일 빨리 줄어드는 시도", True), ("인구 감소율 높은 군", True), ("인구가 많이 준 시도", False)):
            self.assertEqual(bool(re.search(town.FAST, q)), hit, q)


    def test_two_days_are_both_said(self):
        """이틀이면 날마다의 값을 말하고, 해가 바뀌어도 「2027년」을 되풀이하거나 앞날에 「올해」를 붙이지 않는다."""
        d = pd.DataFrame(index=pd.date_range("2027-01-02", periods=2))
        self.assertEqual(talk._day(d.index[0], d, date(2026, 12, 29)), "1월 2일")
        self.assertEqual(talk._day(d.index[0], d, date(2027, 1, 1)), "2027-01-02")
        say = lambda t: web.human(t, date(2026, 12, 29))  # noqa: E731
        self.assertEqual(say("2027-01-02~2027-01-03에 가장 추울 날은 1월 2일(-1.6°C)입니다."), "2027년 1월 2일~1월 3일에 가장 추울 날은 1월 2일(-1.6°C)입니다.")
        self.assertIn("올해 12월 1일", say("2025-12-01 기온은 2026-12-01보다 낮았습니다."))
        a = self.answer("이번 주말 추워?")["한줄"]
        self.assertRegex(a, r"평균기온|예상")

    def test_price_of_a_year(self):
        """「2020년 집값」 「2020년이랑 2025년 집값 차이」는 그해에 팔린 값으로. 같은 집끼리는 내렸으면 그것도 함께 말한다."""
        n = {"인천": NATION["인천"] | {"84㎡(만원)": 49500, money.YEARS: {"2020": 31600, "2021": 40000, "2025": 45500, "2026": 49500}}}
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        a = say("2020년이랑 2025년 인천 집값 차이")
        self.assertIn("중간값이 3억 1,600만 원, 2025년에 팔린 것은 4억 5,500만 원입니다. 2025년이 1억 3,900만 원(44.0%) 높습니다.", a)
        self.assertIn("같은 면적끼리만 비교하면 최근 5년 동안은 22.6% 내렸습니다", a)
        self.assertIn("2020년에 팔린 인천의 84㎡ 안팎 아파트는 중간값이 3억 1,600만 원", say("2020년 인천 집값"))
        self.assertIsNone(money.then_year("2020년부터 집값 많이 올랐어?", 2026))
        self.assertIsNone(money.then_year("5년 전보다 집값 올랐어?", 2026))

    def test_whose_town_is_dropped(self):
        town_ = SimpleNamespace(town=SimpleNamespace(at={"원주": 1, "순천": 1}))
        for q, want in (("우리 손자 사는 원주 내일 춥나", "원주 내일 춥나"), ("부모님 계신 순천 주말 비 와?", "순천 주말 비 와?"), ("친구 사는 동네 카페 많아?", "친구 사는 동네 카페 많아?"), ("아들딸 많은 원주 동네", "아들딸 많은 원주 동네")):
            self.assertEqual(aside.kin(q, town_), want)

    def test_air_of_two_places_and_vague_places(self):
        for q in ("울산이랑 포항 공기 어디가 나빠", "울산 포항 공기 비교", "인천이랑 서울 공기 어디가 더 나빠"):
            self.assertRegex(q, facts.AIR)
        self.assertNotRegex("공기 청정기 가게", facts.AIR)
        for q, hit in (("살기 좋은 동네 인천", True), ("혼자 살기 좋은 동네 추천", True), ("은퇴하고 살기 좋은 동네", False), ("병원 많고 살기 좋은 동네 인천", False)):
            self.assertEqual(bool((r := topic.none(q)) and "사람마다 기준이 달라" in r["답"]), hit, q)
        self.assertNotIn("전기 자료", planner.cannot("인천에서 재미있는 데"))
        self.assertIn("전기 자료", planner.cannot("인천 전기 사용량"))

    def test_lately_and_places_called_de(self):
        self.assertEqual(air.asks("청주 공기 요즘 나빠?"), "어때")
        for q, hit in (("애기 제일 적게 낳는 데", True), ("아기 제일 많이 낳는 데는?", True), ("아기 제일 많이 낳는데?", True), ("아기 많이 낳는데 왜 줄어", False), ("아기 제일 많이 태어난 해", False)):
            self.assertEqual(bool(re.search(births.WHERE, q)), hit, q)

    def test_market_names(self):
        for q in ("부평시장 근처 병원 몇개야", "부평시장역 병원 많아?"):
            self.assertEqual(landmark.NAME.search(q)[1], "부평시장", q)

    def test_either_or(self):
        """「A 아니면 B」는 둘을 비교하는 말로 고쳐 읽는다."""
        for q, want in (("2월에 전기 많이 써 아니면 8월에 많이 써", "2월이랑 8월 중에 어느 게 전기 많이 써"), ("서울이 추워 아니면 인천이 추워?", "서울이랑 인천 중에 어느 게 추워"),
                        ("부평 아니면 계양 어디가 싸", "부평이랑 계양 어디가 싸"), ("내일 우산 필요해 아니면 필요없어", "내일 우산 필요해"), ("내일 비 와?", "내일 비 와?")):
            self.assertEqual(words.either(q), want)
        for q, want in (("치킨집 할건데 사람 많은데", "치킨집 차리려는데 사람 많은데"), ("카페 차릴 건데 어디가 좋아", "카페 차리려는데 어디가 좋아"), ("이사할 건데 부평 전세", "이사할 건데 부평 전세")):
            self.assertEqual(words.typo(q), want)

    def test_bare_winter_is_a_whole_one(self):
        """해를 말하지 않은 「겨울」은 며칠 안 지난 올겨울이 아니라 다 지난 겨울로 답한다."""
        s = pd.Series(1.0, pd.date_range("2025-01-01", "2026-12-29", freq="h"))
        for today, want in ((date(2026, 12, 29), "2025년 겨울"), (date(2027, 1, 20), "2025년 겨울")):
            self.assertIn(want, words.plain("여름이랑 겨울 중 언제 전기 더 써?", today, s, s))
        self.assertNotIn("2025년 겨울", words.plain("올겨울 전기 얼마나 썼어", date(2026, 12, 29), s, s))
        self.assertNotIn("년 겨울", words.plain("겨울에 전기 얼마나 써", date(2026, 7, 1), s, s))

    def test_same_time_last_year(self):
        """「이번 달 … 작년 이맘때보다」를 지난해의 이레하고만 비교하지 않는다."""
        s = pd.Series(1.0, pd.date_range("2025-01-01", "2026-12-29", freq="h"))
        say = lambda q: words.plain(q, date(2026, 12, 29), s, s)  # noqa: E731
        for q in ("이번달 전기 {}보다 많이 쓰나", "올해 도매가격 {}보다 비싸", "최근 전기 {}보다 많이 써", "이번 주 전기 {}보다 많이 썼어"):
            self.assertEqual(say(q.format("작년 이맘때")), say(q.format("작년")), q)
        self.assertIn("2025-12-23 ~ 2025-12-29", say("작년 이맘때 전기 얼마나 썼어"))

    def test_day_of_most_power(self):
        a = self.answer("전기 제일 많이 쓴 날 온도는 몇도였어")
        self.assertRegex(a["한줄"], r"전기를 가장 많이 쓴 날은 .+이고, 이날 전국 평균기온은 -?[\d.]+°C였습니다")

    def test_no_shop(self):
        """「카페 없는 동네」는 가게가 몇 곳 있는지가 아니라, 한 곳도 없는 동네를 답한다."""
        t = Places()
        self.assertIn("전국에 카페가 한 곳도 없는 동네는 없습니다. ", town.reply("카페 없는 동네", t)["답"])
        t.t.loc[t.t.index[1], "비알코올"] = 0.0
        self.assertIn("전국에서 카페가 한 곳도 없는 동네는 읍, 면, 동 3곳 가운데 1곳입니다.", town.reply("카페 없는 동네", t)["답"])

    def test_names_inside_names(self):
        """「강남구」를 남구로, 「남동구」를 동구로 읽어 「여러 도시에 같은 이름의 구가 있다」며 막던 것."""
        row = lambda n, p: GU | {"구": n, "㎡당(만원)": 500, "84㎡(만원)": p, "전세 84㎡(만원)": 30000, "1년(%)": 1.0, "전세 1년(%)": 2.0, "전세가율(%)": 60}  # noqa: E731
        side = lambda k, *gus: NATION["인천"] | {"지역": k, "구": list(gus), "동": []}  # noqa: E731
        n = {"서울": side("서울", row("강남구", 200000)), "인천": side("인천", row("남동구", 40000), row("부평구", 45000)), "부산": side("부산", row("남구", 60000), row("동구", 35000), row("부산진구", 50000)),
             "대구": side("대구", row("남구", 38000), row("동구", 37000) | {"1년(%)": None})}
        say = lambda q: money.reply(q, {"nation": n})  # noqa: E731
        for q, gu in (("강남구 집값", "강남구"), ("남동구 집값", "남동구"), ("부산진구 집값", "부산진구"), ("부산남구 집값", "남구"), ("부산광역시 남구 집값", "남구"), ("부평구 집값", "부평구")):
            got = say(q)
            self.assertTrue(got["됨"], q)
            self.assertIn(gu, got["답"], q)
            self.assertNotRegex(got["답"], "여러 도시|대구", q)
        got = say("남구 집값")["답"]
        self.assertIn("남구는 부산, 대구에 모두 있어 나란히 답합니다. 84㎡ 안팎 아파트 매매가의 중간값은 부산 남구 6억 원, 대구 남구 3억 8,000만 원입니다.", got)
        self.assertIn("대구 동구는 거래가 모자라 변화를 계산하지 못했습니다", say("동구 집값")["답"])

    def test_won_is_the_other_side_of_the_dollar(self):
        with mock.patch.object(facts, "reply", side_effect=lambda q, *_: {"됨": True, "답": q}):
            for q, want in (("원화 가치 떨어졌어?", "달러 환율 올랐어"), ("원화 가치 올해 올랐어?", "달러 환율 올해 내렸어")):
                self.assertTrue(topic.reply(q, self.data, TODAY, None, None)["답"].rstrip("?").endswith("그래서 달러 환율로 답합니다. " + want), q)

    def test_place_said_last_and_coasts(self):
        with mock.patch.object(topic, "swap", side_effect=lambda q, _: {"됨": True, "답": q}):
            self.assertEqual(topic.reply("내일 눈 와? 여기 춘천", self.data, TODAY, None, None)["답"], "춘천 내일 눈 와?")
        for q, want in (("동해안 날씨 내일", "강릉"), ("내일 서해안에 눈 와?", "서산"), ("남해안은 내일 추워?", "여수")):
            self.assertTrue(any(re.search(p, q) and to == want for p, to, _ in topic.SWAP), q)

    def test_said_another_way(self):
        for q, want in (("공항 지금 줄 길어?", "인천공항 출국장 지금 줄 길어?"), ("이번 달 눈비 온 날 며칠이야?", "이번 달 비 온 날 며칠이야?"), ("김포공항 지금 줄 길어?", "김포공항 지금 줄 길어?")):
            self.assertEqual(words.typo(q), want)
        self.assertIn("2027년 최저임금은 한 시간에 10,700원입니다. 2026년(10,320원)보다 3.7% 오릅니다.", self.answer("내년 최저임금 얼마야?")["답"])
        w = self.data.weather.copy()
        for days, mm in ((slice("2025-04-01", "2025-04-30"), 1.0), (slice("2025-05-01", "2025-05-31"), 3.0), (slice("2025-06-01", "2025-06-30"), 2.0)):
            for c, v in {"강수": mm, "비온곳": 55.0, "눈쌓인곳": 0.0, "곳": 97.0}.items():
                w.loc[days, c] = v
        rain = lambda q: web.reply(q, replace(self.data, weather=w), date(2025, 7, 1))["답"]  # noqa: E731
        self.assertIn("비나 눈이 가장 많이 온 달은 5월입니다. 전국 평균으로 93mm 왔습니다", rain("비 가장 많이 온 달은?"))
        self.assertIn("비나 눈이 가장 적게 온 달은 4월입니다", rain("비 제일 적게 온 달은?"))
        self.assertRegex(self.answer("어제 평소보다 전기 많이 썼어?")["답"], r"평소(?:보다 평균 [\d.]+% (?:많이|적게)|와 비슷하게) 썼습니다|이상")

    def test_younger(self):
        """「어디가 더 젊어」는 사람 수가 아니라 비율로 답하고, 두 비율이 엇갈리면 잘라 말하지 않는다."""
        t = Places()
        n = t.t.index
        t.t["인구"] = 1000.0
        for i, (young, old) in enumerate(((300, 200), (200, 300), (400, 300))):
            t.t.loc[n[i], town.AGES] = 0.0
            t.t.loc[n[i], ["20대", "60대"]] = [float(young), float(old)]
        say = lambda q: town.reply(q, t)["답"]  # noqa: E731
        self.assertTrue(say("수원이랑 전주 어디가 더 젊어").startswith("경기 수원시가 더 젊습니다. 60세 이상의 비율은 경기 수원시 20.0%, 전북 전주시 30.0%"))
        self.assertIn("전북 전주시의 나이가 더 많은 편입니다", say("수원이랑 전주 어디가 나이 많아"))
        self.assertIn("잘라 말하기 어렵습니다", say("수원이랑 천안 중에 어디가 더 젊어"))
        self.assertIn("20~30대 비율이 가장 높은 시군구는 충남 천안시(40.0%)", say("가장 젊은 시군구"))
        self.assertIn("60세 이상 비율이 가장 높은", say("어디가 제일 나이 많은 도시"))


def Places():
    """시군구 셋만 있는 동네 자료."""
    where = [("경기도", "수원시"), ("전북특별자치도", "전주시"), ("충청남도", "천안시")]
    cols = ["인구", "앞인구", "남자", *town.AGES, "일자리", "가게", *town.BIG, *dict.fromkeys(c for k in town.KINDS for c in k[2])]
    cols = list(dict.fromkeys(cols))
    return town.Town({"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"}, "칸": cols, "시군구": where, "못견줌": [],
                      "동": [[i, f"가{i}나동", *[(3 - i) * 100000.0 if c == "인구" else 10.0 for c in cols]] for i in range(3)]})


class SpokenAskedTest(unittest.TestCase):
    """12/30 새벽에 물은 것."""

    @classmethod
    def setUpClass(cls):
        cls.data = full()

    def test_newlywed_home_between_two_places(self):
        for q in ("신혼집 수원이랑 인천 중에 어디가 싸", "수원이랑 인천 중에 신혼집 어디가 싸"):
            got = topic.swap(q, lambda t: {"됨": True, "답": t, "알림": ""})["답"]
            self.assertIn("아파트", got, q)
            self.assertNotIn("30대", got, q)
        self.assertIn("30대", topic.swap("신혼집 어디가 좋아", lambda t: {"됨": True, "답": t, "알림": ""})["답"])

    def test_spelled_amounts(self):
        self.assertEqual(facts.spelled("십만엔이면 얼마"), "100000엔이면 얼마")
        self.assertEqual(facts.spelled("3만 위안 얼마"), "3만 위안 얼마")


class HourAndHabitTest(unittest.TestCase):
    """12/30 새벽 2시 회차에 물은 것."""

    @classmethod
    def setUpClass(cls):
        cls.data = full()

    def answer(self, q):
        return web.reply(q, self.data, TODAY)

    def test_fuel_by_hour_and_weekend(self):
        for q, start in (("새벽에 석탄발전 얼마나 돌려", "새벽에 석탄은 평균 "), ("새벽 3시에 원자력 비중 얼마나 돼", "3시에 원자력은 평균 "), ("밤에 태양광 나와?", "밤에는 태양광이 나오지 않습니다."),
                         ("작년에 석탄 발전 주말에 덜 해?", "석탄 발전량은 주말이 평일보다 "), ("작년에 주말보다 평일에 석탄 더 써?", "석탄 발전량은 평일이 주말보다 "), ("태양광은 몇 시에 제일 많이 나와?", "태양광은 1"),
                         ("작년에 토요일 낮에 가스 발전 줄어?", "가스 발전량은 토요일 낮이 평일 낮보다 "), ("작년 낮보다 밤에 석탄 비중 높아?", "석탄 발전량은 밤"),
                         ("원전 밤낮 비교", "원자력 발전량은 낮")):
            r = self.answer(q)
            self.assertTrue(r["됨"], q)
            self.assertTrue(r["한줄"].startswith(start), (q, r["한줄"]))
            self.assertNotIn("넣지 못했습니다", r["답"], q)
            for g in r["그래프"]:
                self.assertTrue(all(len(s["y"]) == len(g["x"]) for s in g["값"]), q)
        self.assertEqual(len(self.answer("작년에 토요일 낮에 가스 발전 줄어?")["그래프"][0]["x"]), 9)

    def test_fuel_hours_leaves_others_alone(self):
        from analyst.ask import fuel_hours
        for q in ("내일 새벽 석탄 발전 많이 할까?", "가스비 저녁에 더 나와?", "어제 원자력 비중은?", "낮에 미세먼지 심해?", "작년에 태양광 제일 많이 나온 시간"):
            self.assertIsNone(fuel_hours.reply(q, self.data, TODAY), q)

    def test_last_holiday(self):
        self.assertEqual(self.answer("지난 추석에 전기 얼마나 썼어")["한줄"], self.answer("추석에 전기 얼마나 썼어")["한줄"])
        self.assertEqual(self.answer("지난해 추석에 전기 얼마나 썼어")["한줄"], self.answer("작년 추석에 전기 얼마나 썼어")["한줄"])

    def test_was_that_day_a_holiday(self):
        self.assertTrue(self.answer("올해 전기 제일 적게 쓴 날이 설날이지?")["한줄"].startswith("하루 평균으로 보면 아닙니다. 가장 적게 쓴 한 시간은 설날 연휴에 있었습니다. "))  # 가장 적게 쓴 날은 4월 26일, 가장 적은 한 시간은 2월 17일
        self.assertTrue(self.answer("2022년에 전기 제일 적게 쓴 날이 추석이야?")["한줄"].startswith("맞습니다. 추석 연휴였습니다. "))
        self.assertTrue(self.answer("작년에 전기 제일 많이 쓴 날이 크리스마스야?")["한줄"].startswith("아닙니다. 다른 날이었습니다. "))

    def test_reason_is_not_the_question(self):
        self.assertIn("8월", self.answer("작년 여름에 에어컨 때문에 전기 최대 찍은 날 언제야")["답"])

    def test_very_cold_means_today(self):
        self.assertEqual(aside.today_sky("대전 많이 추워?"), "오늘 대전 많이 추워?")
        self.assertEqual(aside.today_sky("비 많이 오는 곳 추워?"), "비 많이 오는 곳 추워?")

    def test_commute_words(self):
        self.assertEqual(words.typo("내일 아침 출근할 때 서울 영하야?"), "내일 아침에 서울 영하야?")

    def test_months_split_inside_one_name(self):
        t = town.Town({"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"}, "칸": (cols := list(dict.fromkeys(["인구", "앞인구", "남자", *town.AGES, "일자리", "가게", *town.BIG, *dict.fromkeys(c for k in town.KINDS for c in k[2])]))),
                       "시군구": [("인천광역시", "연수구")], "못견줌": [], "동": [[0, f"송도{i}동", *[i * 10000.0 if c == "인구" else i * 10.0 for c in cols]] for i in (1, 2, 3)]})
        self.assertIn("송도3동", town.reply("송도에서 카페 제일 많은 동네", t)["답"])
        self.assertIn("합친 수로 답합니다", town.reply("송도에 20대 여자 몇 명 살아?", t)["답"])

    def test_two_places_without_a_time_means_today(self):
        for q in ("대구가 부산보다 추워?", "대구랑 부산 중에 어디가 더 추워", "대구가 부산보다 많이 추워?"):
            self.assertEqual(aside.today_sky(q).rstrip("?"), "오늘 대구랑 부산 중에 어디가 더 추워", q)
        for q in ("올겨울이 작년보다 추워?", "어제 대구가 부산보다 추웠어?", "대구가 어제보다 추워?"):
            self.assertEqual(aside.today_sky(q), q)

    def test_apartment_lease_is_only_the_lease(self):
        from analyst.ask import match
        self.assertEqual([x[0] for x in match.scan("서울 아파트 전세 5억 이하 동네")[0]], ["전세"])
        self.assertEqual([x[0] for x in match.scan("서울 아파트 5억 이하이고 전세 3억 이하인 동네")[0]], ["집값", "전세"])

    def test_plants_words_and_sun(self):
        self.assertIn("발전량으로 답합니다", self.answer("석탄 발전소 요즘 줄이고 있는 거 맞아?")["답"])
        self.assertIn("몇 곳인지", self.answer("원전 요즘 몇 개 돌아가")["답"])
        self.assertTrue(self.answer("전력거래소가 뭐야")["한줄"].startswith("한국전력거래소는"))
        self.assertTrue(self.answer("한전이 뭐야")["한줄"].startswith("한국전력공사(한전)는"))
        self.assertTrue(self.answer("작년에 태양광 하루에 몇 시간이나 나와?")["한줄"].startswith("태양광은 하루에 "))
        r = self.answer("새해 첫날 동해 해 뜨는 거 볼 수 있을까 구름 껴?")
        self.assertIn("구름이 낄지는 자료에 없어", r["답"])
        self.assertIn("오전 7시 38분", r["답"])
        self.assertEqual(words.typo("강아지 병원 인천에 몇 개"), "동물병원 인천에 몇 개")

    def test_money_over_under_and_between(self):
        from analyst.ask import money
        for q, want, said in (("서울 10억 넘는 동네", (100000.5, money.INF), "10억 원을 넘는"), ("5억 이상 동네", (50000, money.INF), "5억 원 이상인"), ("5억 안 넘는 동네", (0, 50000), "5억 원 이하인"), ("3억 미만 동네", (0, 29999.5), "3억 원 미만인"),
                              ("5억대 아파트", (50000, 59999), "5억 원대인"), ("5억에서 7억 사이", (50000, 70000), "5억에서 7억 원 사이인"), ("5~7억 아파트", (50000, 70000), "5억에서 7억 원 사이인"), ("3억 넘고 5억 이하인 동네", (30000.5, 50000), "3억에서 5억 원 사이인"),
                              ("10억보다 비싼 동네", (100000.5, money.INF), "10억 원을 넘는"), ("5억으로 살 수 있는 동네", (0, 50000), "5억 원 이하인"), ("2억 5천 이하", (0, 25000), "2억 5,000만 원 이하인")):
            self.assertEqual(money.budget(q), want, q)
            self.assertEqual(money.limits(want), said, q)
        self.assertEqual([money.edge(x) for x in ("만원 넘는", "만 원 이상", "만원 이하", " 미만", "")], ["초과", "이상", "이하", "미만", "이하"])

    def test_which_fuel_is_more_and_least_hour(self):
        self.assertRegex(self.answer("작년 밤에 석탄이랑 가스 중에 뭐가 더 많아")["한줄"], r"^밤에는 \S+ \S+보다 많습니다|거의 같습니다")
        self.assertNotIn("공휴일", self.answer("작년 주말에 석탄이랑 원전 중에 뭐가 많아")["답"])

    def test_two_districts_under_one_name_are_compared_side_by_side(self):
        from analyst.ask import money
        gu = lambda n, v: {"구": n, "1년(%)": 1.0, "㎡당(만원)": v, "전세가율(%)": 60.0, "전세 1년(%)": 2.0}  # noqa: E731
        east, west, other = gu("고양 일산동구", 589), gu("고양 일산서구", 504), gu("성남 분당구", 2196)
        whole = {"구": "일산", "안": ["고양 일산동구", "고양 일산서구"], "1년(%)": None, "㎡당(만원)": None, "전세가율(%)": None}
        a = money._pair([("구", whole), ("구", other)], "일산이랑 분당 집값 어디가 비싸", {"지역": "경기", "구": [east, west, other], "동": []})
        self.assertTrue(a["됨"])
        self.assertTrue(a["답"].startswith("일산은 한데 합친 값이 없어 일산동구, 일산서구로 나누어 답합니다. "), a["답"])
        self.assertIn("성남 분당구가 2,196만 원으로 가장 비쌉니다", a["답"])
        self.assertFalse(money._pair([("구", whole), ("구", other)], "일산이랑 분당 집값 어디가 비싸", None)["됨"])

    def test_which_day_and_long_ago(self):
        self.assertEqual(words.typo("올해 제일 추웠던 날 며칠이야"), "올해 제일 추웠던 날 언제야")
        self.assertEqual(words.typo("이번 달 비 온 날 며칠이야"), "이번 달 비 온 날 며칠이야")
        self.assertEqual(words.typo("10년 전엔 얼마였어"), "10년 전에는 얼마였어")
        self.assertEqual(words.typo("미용실 하려는데 부평 어때"), "미용실 차리려는데 부평 어때")

    def test_everyday_words_are_not_neighborhoods(self):
        """대전 자료가 들어온 뒤 「집값 가장 비싼 동네」를 서구 가장동으로 읽던 것."""
        from analyst.ask import money
        dong = lambda n: {"구": "서구", "동": n, "1년(%)": None, "거래": 89}  # noqa: E731
        nation = {"대전": {"지역": "대전", "구": [], "동": [dong("가장동"), dong("둔산동")]}}
        for q, want in (("집값 가장 비싼 동네", []), ("전세가율 가장 높은 동네는?", []), ("가장동 집값", ["가장동"]), ("둔산 집값", ["둔산동"])):
            self.assertEqual([h[2]["동"] for h in money.found(q, nation)], want, q)

    def test_less_sun_on_rainy_days(self):
        """「비 오면 태양광 줄어?」에 해마다의 변화를 답하던 것. 같은 때의 날끼리 비교하므로 계절과 늘어난 설비는 섞이지 않는다."""
        from types import SimpleNamespace
        import pandas as pd
        from analyst.ask import mix, topic
        days = pd.date_range("2025-01-01", "2025-12-31")
        wet = pd.Series(days.day % 5 == 0, days)
        level = pd.Series(range(1000, 1000 + len(days)), days) * wet.map({True: .4, False: 1.0})
        weather = pd.DataFrame({"기온": 10.0, "일조": wet.map({True: 0.5, False: 8.9}), "비온곳": wet.map({True: 90, False: 0}), "곳": 97}, days)
        data = SimpleNamespace(gen=pd.DataFrame({"태양광": level.repeat(24).to_numpy()}, pd.date_range("2025-01-01", periods=len(days) * 24, freq="h")), weather=weather, gen_full=True, live=None)
        self.assertIn("비가 거의 오지 않은 날보다 태양광 발전이 평균 60% 적습니다.", topic.power("비 오면 태양광 줄어?", data, date(2026, 1, 5))["답"])
        self.assertIn("눈만 따로 가른 자료가 없어", topic.power("눈 오면 태양광 줄어?", data, date(2026, 1, 5))["답"])
        self.assertIn("흐린 날의 2.5배쯤", mix.solar_sky(data, "맑은")["답"])
        self.assertNotIn("널리 온 날", str(topic.power("내일 비 오면 태양광 줄어?", data, date(2026, 1, 5))))

    def test_does_not_suggest_what_was_just_asked(self):
        from analyst.ask import easy
        r = {"됨": True, "답": "휘발유는 내렸습니다.", "메모": [], "예시": ["기름값 지난달보다 내렸어?", "휘발유 요즘 얼마야?"]}
        self.assertEqual(easy.finish(r, "기름값 지난 달보다 내렸어")["예시"], ["휘발유 요즘 얼마야?"])

    def test_my_time_of_day_and_alone(self):
        """「새벽에 배달하는데 내일 추워?」는 내일 새벽을, 「할머니 혼자 사시는데 … 춥나요」는 날씨를 물은 것이다."""
        from types import SimpleNamespace
        from analyst.ask import aside
        data = SimpleNamespace(town=SimpleNamespace(at={"제천": [0]}))
        ask = lambda q: {"됨": True, "답": q, "알림": "", "출처": "기상청"}  # noqa: E731
        for q, want in (("새벽에 배달하는데 내일 추워?", "내일 새벽에 추워?"), ("저녁에 산책하는데 부산 추워?", "오늘 저녁에 부산 추워?"), ("새벽에 배달하는데 내일 새벽에 추워?", "내일 새벽에 추워?")):
            self.assertEqual(aside.alone(q, data, ask)["답"], want)
        plain = lambda q: {"됨": True, "답": "혼자 사는 집의 비율", "알림": "", "출처": "KOSIS"}  # noqa: E731
        self.assertEqual(aside.answer("할머니 혼자 사시는데 제천 많이 춥나요", data, ask, plain, date(2026, 12, 30))["출처"], "기상청")


    def test_two_weeks_ago_and_new_year(self):
        from analyst.ask import aside, words
        from types import SimpleNamespace
        ago = lambda q: words.twice_ago(q, date(2026, 12, 30))  # noqa: E731
        for q, want in (("지지난주 날씨", "12월 14일~12월 20일 날씨"), ("지지난 주말 추웠어?", "12월 19일~12월 20일 추웠어?"), ("저저번 달 전기", "10월 전기"), ("그그저께 비 왔어?", "12월 27일 비 왔어?"), ("엊그제 비", "엊그제 비"), ("지난주 날씨", "지난주 날씨")):
            self.assertEqual(ago(q), want)
        for q, want in (("퇴근할 때 추워?", "오늘 저녁에 추워?"), ("오늘 퇴근길 추워요?", "오늘 저녁에 추워요?"), ("새해에 울산 추워?", "새해 첫날 울산 추워?"), ("어제 퇴근길 추웠어?", "어제 퇴근길 추웠어?")):
            self.assertEqual(words.typo(q), want)
        data = SimpleNamespace(town=SimpleNamespace(at={"울산": [0]}))
        got = aside.alone("새해에 해돋이 보러 가는데 울산 추워?", data, lambda q: {"됨": True, "답": q, "알림": ""})
        self.assertEqual((" ".join(got["답"].split()), got["알림"]), ("새해에 울산 추워?", ""))

    def test_fuels_against_each_other_are_not_two_years(self):
        """「작년에 가스가 석탄보다 많았어?」가 작년과 올해를 견주던 것."""
        from analyst.ask import words
        self.assertEqual(words.which_fuel("작년에 가스가 석탄보다 많았어?"), "작년 가스랑 석탄 뭐가 더 많아?")
        self.assertEqual(words.which_fuel("LNG가 석탄보다 몇 배 많아 작년"), "작년 석탄이랑 LNG 몇 배 뭐가 더 많아?")
        for q in ("원전 비중 작년보다 늘었어?", "가스가 석탄보다 많아?", "올해 석탄 작년보다 많이 썼어?"):
            self.assertEqual(words.which_fuel(q), q)

    def test_how_many_times(self):
        from analyst.ask import aside
        r = lambda text: lambda q: {"됨": True, "답": text, "한줄": text, "본문": [], "알림": ""}  # noqa: E731
        for text, want in (("원자력은 30.0%(20,000MW), 태양광은 3.0%(2,000MW)입니다.", "원자력이 태양광의 10배쯤입니다."), ("전기차는 인천에 36,571대, 부산에 34,849대 등록되어 있습니다.", "인천이 부산의 1.05배로 거의 같습니다."),
                           ("서울은 10억 5,000만 원, 인천은 3억 5,000만 원입니다.", "서울이 인천의 3.0배쯤입니다.")):
            self.assertTrue(aside.times("둘이 몇 배 차이야?", r(text))["답"].startswith(want), aside.times("둘이 몇 배 차이야?", r(text))["답"])
        self.assertIsNone(aside.times("서울이 더 비싸?", r("")))

    def test_unfinished_month_is_matched(self):
        """「이번 달 전기 작년 12월보다」가 다 지나지 않은 달을 꽉 찬 달과 견주던 것."""
        from analyst.ask.analyses import pair
        idx = pd.date_range("2025-11-01", "2026-12-20 23:00", freq="h")
        s1, s2, _ = pair(pd.Series(1.0, idx), date(2026, 12, 1), date(2026, 12, 20), date(2025, 12, 1), date(2025, 12, 31))
        self.assertEqual(len(s1), len(s2))

    def test_asked_span_comes_first(self):
        from analyst.ask import money
        self.assertEqual(money.span_first("대구 아파트값은 1년 사이 1.0% 올랐습니다. 5년 전보다는 30.6% 내렸습니다.", "5년(%)", -30.6), "대구 아파트값은 5년 전보다 30.6% 내렸습니다. 1년 사이에는 1.0% 올랐습니다.")


    def test_same_holiday_of_two_years(self):
        """「크리스마스에 전기 작년 크리스마스보다 많이 썼어?」가 둘 다 작년으로 읽히던 것."""
        from analyst.ask import words
        days = {date(2024, 1, 1) + timedelta(days=n) for n in range(1094)}
        got = words._holidays("크리스마스에 전기 작년 크리스마스보다 많이 썼어?", date(2026, 12, 30), days)
        self.assertLess(got.index("2026-12-25"), got.index("2025-12-25"))
        self.assertNotIn("2026", words._holidays("작년 크리스마스 전기 얼마나 썼어?", date(2026, 12, 30), days))

    def test_todays_peak_looks_ahead(self):
        """아침에 「오늘 전기 언제 제일 많이 써?」를 물으면 지나간 0시가 아니라 앞으로 올 때를 말한다."""
        from analyst.ask import narrator
        day = date(2026, 12, 30)
        fixed = {"부터": 6, "가장 많이 쓸 시각": "08시", "예측": 83240, "아래": 80840, "위": 85641, "가장 적게 쓸 시각": "12시", "가장 적은 예측": 69428}
        sections = [({"종류": "요약", "시작": day, "끝": day}, {"최대": 68541, "최대 시각": "2026-12-30 00시", "최소": 63522, "최소 시각": "2026-12-30 03시", "평균": 65360}, []),
                    ({"종류": "예측", "시작": day, "끝": day}, {"우리 모델": {"고친 예측": fixed}}, [])]
        self.assertTrue(narrator.rest_of_day("오늘 전기 언제 제일 많이 써?", sections).startswith("2026-12-30에 전기를 가장 많이 쓸 때는 8시, 83,240MW로 예측합니다."))
        self.assertIn("남은 시간에도 이보다 덜 쓰지 않을 것으로", narrator.rest_of_day("오늘 전기 언제 제일 적게 써?", sections))
        self.assertEqual(narrator.rest_of_day("오늘 전기 가장 많이 쓴 시간은?", sections), "")

    def test_said_in_other_words(self):
        """12/30 10시 회차에서 새로 물은 말. 거절하거나 다른 것을 답하던 것들."""
        from analyst.ask import aside, words
        for q, want in (("새벽 3시에 전기 쓰는 양 얼마나 돼", "새벽 3시에 전기 얼마나 써"), ("전세 2억 밑으로 구할 수 있는 동네", "전세 2억 아래로 구할 수 있는 동네"),
                        ("우리 동네 부산 연제구 아파트 요새 얼마씩 해?", "부산 연제구 아파트 요새 얼마 해?"), ("우리 동네 인구 몇 명이야", "우리 동네 인구 몇 명이야"),
                        ("태양광은 겨울에 얼마나 줄어", "태양광 겨울이랑 여름 비교"), ("태양광 작년 겨울에 줄었어?", "태양광 작년 겨울에 줄었어?"),
                        ("올겨울 최대전력 신기록 났어?", "올겨울 최대전력 기록 깼어?"), ("고령화 제일 심한 시군구", "60세 이상 비율이 가장 높은 시군구"),
                        ("인구 만 명도 안 되는 군 있어?", "인구 1만 명도 안 되는 군 있어?"), ("부평구에 사람 몇만 명 살아", "부평구에 사람 몇만 명 살아"), ("인구 5만 명 넘는 시", "인구 5만 명 넘는 시")):
            self.assertEqual(words.typo(q), want)
        got = []
        aside.clothes("내일 출근할 때 장갑 껴야 할 정도로 추워?", date(2026, 12, 30), lambda q: got.append(q) or {"됨": True, "답": "", "알림": ""})
        self.assertEqual(got, ["내일 출근할 때 추워?"])

    def test_was_the_record_broken(self):
        """「올겨울 최대전력 신기록 났어?」. 그 기간의 최고만 말하고 기록을 넘었는지는 말하지 않던 것."""
        from types import SimpleNamespace
        from analyst.ask import ever
        x = pd.Series(60000.0, pd.date_range("2024-01-01", "2026-12-30 09:00", freq="h"))
        x["2024-08-20 16:00"], x["2025-01-09 10:00"], x["2026-12-28 09:00"] = 97000, 90000, 87000
        data = SimpleNamespace(demand=x, smp=pd.DataFrame({"SMP": x * 0 + 100}))
        ask = lambda q: ever.broke(q, data, date(2026, 12, 30))  # noqa: E731
        got = ask("올겨울 최대전력 기록 깼어?")["답"]
        self.assertTrue(got.startswith("아니요"), got)
        self.assertIn("겨울끼리만 보아도 2025-01-09 10시(90,000MW)가 더 많았습니다", got)
        x["2026-12-28 09:00"] = 98000
        self.assertIn("그 앞의 가장 높은 때였던 2024-08-20 16시(97,000MW)보다 1,000MW 많습니다", ask("이번 달 전기 기록 깼어?")["답"])
        for q in ("역대 최대수요 기록 언제 깼어?", "이번 겨울 최대수요 기록 깰까?", "올여름 최고기온 기록 깼어?"):
            self.assertIsNone(ask(q))

    def test_first_time_over_a_level(self):
        """「코스피 3000 언제 처음 넘었어」에 한 달 사이의 변화를 답하던 것."""
        from analyst.ask import money
        for q in ("코스피 3000 언제 처음 넘었어", "코스피 3000 처음 넘은 날", "코스피 3000을 언제 넘었어"):
            m = re.search(money.LEVEL, q)
            self.assertEqual((m[1], m[3]), ("3000", "넘"))

    def test_service_area_without_its_road(self):
        from analyst.ask import oil
        self.assertTrue(oil.on_highway("㈜에이치앤디이 만남의광장주유소", "양재대로12길 73-71"))
        self.assertTrue(oil.on_highway("정읍주유소 천안방향", "북면 하북1길 227-23"))
        self.assertFalse(oil.on_highway("만남의주유소", "가산면 경북대로 1883"))

    def test_said_at_the_end_of_the_year(self):
        """12/30 낮에 새로 지은 질문 40개 가운데 거절하거나 지난 평균으로 답하던 것."""
        from analyst.ask import air, topic, words
        for q, want in (("이번 주에 이불 빨래 언제 하면 좋아", "이번 주에 이불 빨래하기 좋은 날"), ("광주 세차 언제 하면 좋을까", "광주 세차하기 좋은 날"), ("전기 언제 쓰면 좋아", "전기 언제 쓰면 좋아"),
                        ("원자력 지금 몇 기가와트 나오고 있어", "원자력 지금 얼마나 나오고 있어"), ("밤 9시에 전기 얼마나 쓸까", "오늘 밤 9시에 전기 얼마나 쓸까"),
                        ("내일 밤 9시에 전기 얼마나 쓸까", "내일 밤 9시에 전기 얼마나 쓸까"), ("밤 9시에 전기 얼마나 써", "밤 9시에 전기 얼마나 써"),
                        ("내일 모레 눈 온다는데 진짜야? 대전", "내일 모레 눈 와? 대전")):
            self.assertEqual(words.typo(q), want)
        got = []
        yes = lambda q: got.append(q) or {"됨": True, "답": "", "알림": ""}  # noqa: E731
        zero = next(x for x in topic.SWAP if x[2].startswith("0원까지"))
        self.assertEqual(re.sub(zero[0], zero[1], "어제 낮에 전기 도매가격 0원까지 떨어졌어?"), "어제 낮에 전기 도매가격 제일 싼 시간")
        self.assertIsNone(re.search(zero[0], "내일 도매가격 0원까지 떨어질까?"))
        for q, want in (("제주 내일 비행기 뜰까 바람", "제주 내일 바람 세?"), ("울릉도 배 뜰까 모레", "울릉도 바람 세? 모레")):
            aside.turned(q, yes)
            self.assertEqual(got[-1], want)
        self.assertIn("가까운 강릉", aside.coast("신정에 정동진 많이 추울까", yes)["답"])
        self.assertEqual(got[-1], "신정에 강릉 많이 추울까")
        for q in ("정동진 해돋이 날씨 추워?", "정동진 1월 1일 해 몇 시에 떠", "간절곶 카페"):  # 해가 뜨는 때는 그 자리로 답한다
            self.assertIsNone(aside.coast(q, yes))
        self.assertRegex("미세먼지 때문에 애 밖에 내보내도 되나", air.OUT)

    def test_left_out_words_are_told_once(self):
        from analyst.ask import web
        r = web._said_once({"답": "「연말이라」는 답에 넣지 못했습니다. 나머지만 답합니다. 「피하고」, 「싶은데」는 답에 넣지 못했습니다. 나머지만 답합니다. 명동은 한산합니다.", "알림": "", "예시": []})
        self.assertEqual(r["답"], "「연말이라」, 「피하고」, 「싶은데」는 답에 넣지 못했습니다. 나머지만 답합니다. 명동은 한산합니다.")

    def test_stock_changes_read_as_speech(self):
        """「1달 사이 -0.2%, 3달 사이 -33.8%」처럼 부호로 늘어놓던 것."""
        from analyst.ask import facts
        d = {"날": "2026-12-28", "출처": "금융위원회", "종목": {"삼성전자": ["005930", 178700, 10447000, -.2, -33.8, 52.7, 127.6]}}
        self.assertIn("한 달 사이에는 0.2%, 석 달 사이에는 33.8% 내렸고, 3년 사이에는 127.6% 올랐습니다. ", facts.stock("삼성전자 주가 1년 동안 얼마나 올랐어?", d)["답"])
        self.assertIn("삼성전자는 석 달 사이 33.8% 떨어졌습니다. ", facts.stock("삼성전자 주가 석 달 동안 어땠어", d)["답"])

    def test_days_ahead_against_days_past(self):
        """「이번 주말 전기 지난 주말보다 많이 써?」에 예측만 말하고 비교하지 못한다던 것."""
        from analyst.ask import versus
        d, today = full(), date(2026, 12, 30)
        hours = pd.date_range("2025-12-01", "2026-12-30 10:00", freq="h")
        ahead = pd.date_range("2026-12-30", "2027-01-05 23:00", freq="h")
        d.demand = pd.Series(50000.0, hours)
        d.fixed = d.model = pd.Series(dtype=float)
        d.week = pd.DataFrame({"예측": 55000.0, "오차율(%)": 2.5}, index=ahead)
        got = versus.reply("이번 주말 전기 지난 주말보다 많이 써?", d, today)["답"]
        self.assertTrue(got.startswith("이번 주말에는 지난 주말보다 전기를 평균 10.0% 더 쓸 것으로 예측합니다. 평균은 2027년 1월 2~3일 예측이 약 55,000MW, 2026년 12월 26~27일 실제가 50,000MW입니다."), got)
        self.assertIn("1년 전 같은 주말보다", versus.reply("이번 주말 전기 작년보다 많이 쓸까?", d, today)["답"])
        self.assertIn("일만, 같은 요일끼리 비교했습니다", versus.reply("다음 주 전기 이번 주보다 많이 쓸까?", d, today)["답"])
        for q in ("지난 주말 전기 작년보다 많이 썼어?", "이번 주 전기 지난주보다 많이 썼어?", "이번 주말 도매가격 지난 주말보다 비싸?", "이번 주말 전기 얼마나 써?"):
            self.assertIsNone(versus.reply(q, d, today), q)
        d.outlook = pd.DataFrame({"기온": -3.0, "폭": 1.0}, index=pd.date_range("2026-12-30", periods=7))
        d.weather = pd.DataFrame({"기온": 1.0}, index=pd.date_range("2025-12-01", "2026-12-29"))
        d.spots_ahead = pd.DataFrame({"부산": 2.0, "서울": -5.0}, index=d.outlook.index)
        self.assertTrue(versus.reply("이번 주말 지난 주말보다 추워?", d, today)["답"].startswith("이번 주말은 지난 주말보다 평균 4.0°C 추울 것으로 예상합니다."))
        self.assertIn("12월 21~27일 1.0°C", versus.reply("이번 주 지난주보다 추워?", d, today)["답"])
        for q in ("내일 오늘보다 추워?", "이번 주말 작년보다 비 많이 와?", "이번 주말 추워?"):
            self.assertIsNone(versus.reply(q, d, today), q)

    def test_snow_this_week_looks_ahead(self):
        """「이번 주에 눈 와?」에 지나간 월요일에 쌓인 눈을 말하던 것."""
        from analyst.ask import old_air
        for q in ("이번 주에 눈 와?", "금주 서울 눈 오나"):
            self.assertIsNone(old_air.snow(q, full(), date(2026, 12, 30)))
        d = full()
        d.sky["쌓임"] = 70.0
        a = web.reply("이번 주에 서울 눈 와?", d, date(2026, 12, 26))["답"]
        self.assertIn("눈이 쌓일 가능성이 가장 높은 날은", a)
        d.sky["쌓임"] = 0.0
        a = web.reply("이번 주말에 서울 눈 와?", d, date(2026, 12, 26))["답"]
        self.assertIn("니다. 눈이 쌓이지 않을 것으로 예상합니다.", a)

    def test_tonight_exam_day_and_two_cities(self):
        same = lambda f, *a: f(*a)  # noqa: E731
        today = date(2026, 12, 30)
        for q, want in (("서울이 부산보다 몇 도 추워?", "오늘 서울이랑 부산 중에 어디가 더 추워"), ("서울하고 부산 기온 차이 얼마야", "오늘 서울이랑 부산 중에 어디가 더 추워"),
                        ("오늘 서울이 대관령보다 얼마나 따뜻해?", "오늘 서울이랑 대관령 중에 어디가 더 따뜻해"), ("서울이랑 부산 집값 차이", None), ("서울이 부산보다 집값 얼마나 높아?", None), ("요즘이 작년보다 얼마나 추워?", None)):
            self.assertEqual(same(aside.today_sky, q), want or q)
        for q, want in (("작년 수능 때 추웠어?", "2025년 11월 13일 추웠어?"), ("수능 날 추웠어?", "2026년 11월 19일 추웠어?"), ("수능 끝나고 12월에 비 온 날 며칠", None), ("수능 끝난 딸이랑 갈 대학", None), ("수능 최저등급이 뭐야?", None)):
            self.assertEqual(aside.exam(q, today), want or q)
        a = web.reply("오늘 밤에 서울 몇 도까지 떨어져", full(), date(2026, 12, 26))
        self.assertIn("서울 최저기온은 오늘 -5.0°C, 내일 -8.0°C쯤으로 예상합니다", a["답"])
        self.assertTrue(a["알림"].endswith("이틀의 최저기온으로 답합니다."))

    def test_hottest_day_of_each_year(self):
        """「해마다 가장 더웠던 날」에 어제 날씨로 답하던 것."""
        from analyst.ask import years
        days = pd.date_range("2024-01-01", "2026-12-29")
        w = pd.DataFrame({"기온": 10.0, "최저": 5.0, "최고": 15.0, "강수": 0.0, "비온곳": 0, "곳": 97}, index=days)
        w.loc["2024-08-03", "기온"], w.loc["2025-07-27", "기온"], w.loc["2026-08-01", "기온"] = 30.0, 29.4, 30.2
        d = SimpleNamespace(weather=w, spots=pd.DataFrame(), spot_years=[], spots_ahead=pd.DataFrame(), sky=pd.DataFrame())
        with mock.patch.object(spots, "names", lambda _: []):
            say = lambda q: years.reply(q, d, date(2026, 12, 30))  # noqa: E731
            self.assertTrue(say("해마다 가장 더웠던 날")["답"].startswith("해마다 전국에서 가장 더웠던 날은 2024년 8월 3일(30.0°C), 2025년 7월 27일(29.4°C), 2026년 8월 1일(30.2°C)입니다."))
            self.assertTrue(say("최근 2년 동안 가장 더웠던 날")["답"].startswith("2025년부터 2026년까지 전국에서 가장 더웠던 날은 2026년 8월 1일(30.2°C)입니다. 해마다 보면 2025년"))
            for q in ("올해 가장 더웠던 날", "해마다 가장 더운 도시", "해마다 전기 가장 많이 쓴 날"):
                self.assertIsNone(say(q), q)

    def test_day_is_picked_by_its_average(self):
        """날을 물어도 가장 낮았던 한 시간으로 답하던 것."""
        from analyst.ask import by_day
        d, today = full(), date(2026, 12, 26)
        x = pd.DataFrame({"SMP": 100.0}, pd.date_range("2026-11-25", "2026-12-25 23:00", freq="h"))
        x.loc["2026-12-10", "SMP"] = 80.0
        x.loc["2026-12-20 12:00", "SMP"] = 0.0
        d.smp = x
        got = by_day.reply("이번 달 도매가격 가장 싼 날", d, today)["답"]
        self.assertIn("가장 쌌던 날은 2026-12-10(목)입니다. 하루 평균 80.00원/kWh였습니다.", got)
        self.assertIn("한 시간으로 보면 2026-12-20 12시의 0.00원/kWh가 가장 쌌습니다.", got)
        self.assertIn("전기를 가장 적게 쓴 날은", by_day.reply("작년에 전기 가장 적게 쓴 날은?", d, today)["답"])
        for q in ("작년에 전기 제일 많이 쓴 날은?", "도매가격 가장 싼 시간", "도매가격 제일 싼 요일", "올해 가장 추웠던 날", "가장 싼 날", "이번 달 도매가격 가장 비싼 날이랑 가장 싼 날"):
            self.assertIsNone(by_day.reply(q, d, today), q)

    def test_sources_by_month_and_by_day(self):
        """「달마다 원전 비중」을 최근 4주로, 「태양광 하루에 얼마나」를 평균 MW로 답하던 것."""
        from analyst.ask import by_day
        d, today = full(), date(2026, 12, 26)
        got = by_day.reply("2025년 월별 원전 비중", d, today)
        self.assertRegex(got["답"], r"^2025년 1월~12월에 원자력 비중이 가장 높았던 달은 .*달마다 보면 1월 [\d.]+%, 2월 ")
        self.assertEqual(len(got["줄"]), 14)
        self.assertIn("달마다 비중이 가장 컸던 발전원은", by_day.reply("월별 발전원 비중", d, today)["답"])
        got = by_day.reply("요즘 태양광 하루에 얼마나", d, today)["답"]
        self.assertRegex(got, r"^태양광은 \S+에 하루 평균 [\d,]+MWh를 만들었습니다\. 전체 발전량의 [\d.]+%입니다\.")
        for q in ("어제 태양광 얼마나 나왔어", "태양광 하루에 몇 시간 나와", "내일 태양광 하루에 얼마나 나올까", "월별 전기 사용량", "달마다 집값"):
            self.assertIsNone(by_day.reply(q, d, today), q)
        self.assertEqual(words.typo("요즘 원전 하루에 몇 MWh 만들어"), "요즘 원전 하루에 몇 MWh 만들어")
        self.assertIn("달마다 보면 1월 ", web.reply("2025년 월별 전력수요 정리해줘", d, today)["답"])

    def test_price_before_it_is_out(self):
        """자정이 막 지나 오늘 값이 없을 때의 도매가격과 발전원, 새해 첫날의 도매가격."""
        from analyst.ask import by_day
        d = full()
        d.smp = pd.DataFrame({"SMP": 100.0}, pd.date_range("2026-12-01", "2026-12-26 23:00", freq="h"))
        d.price_model = pd.Series(110.0, pd.date_range("2026-12-27", periods=24, freq="h"))
        self.assertIn("어제보다 평균 10.0원/kWh 비쌀 것으로 예측합니다", by_day.reply("전기 도매가격 어제랑 오늘 비교", d, date(2026, 12, 27))["답"])
        self.assertIsNone(by_day.reply("전기 도매가격 어제랑 오늘 비교", d, date(2026, 12, 26)))
        got = []
        yes = lambda q: got.append(q) or {"됨": True, "답": "", "알림": ""}  # noqa: E731
        self.assertIn("마지막 이틀을 비교해", aside.days_with("어제랑 오늘 원전 비중 비교", d, date(2026, 12, 27), yes)["답"])
        self.assertRegex(got[-1], r"^2026년 12월 \d+일이랑 2026년 12월 \d+일 원전 비중 비교$")
        self.assertIn("내일까지만 예측해, 지난 새해 첫날로", aside.days_with("신정 도매가격", d, date(2026, 12, 27), yes)["답"])
        self.assertEqual(got[-1], "2026년 1월 1일 도매가격")
        d.price_model = pd.Series(110.0, pd.date_range("2027-01-01", periods=24, freq="h"))
        aside.days_with("신정 도매가격", d, date(2026, 12, 31), yes)
        self.assertEqual(got[-1], "내일 도매가격")
        for q in ("작년 신정 도매가격", "신정 날씨"):
            self.assertIsNone(aside.days_with(q, d, date(2026, 12, 27), yes), q)
        for q in ("전기요금 싼 시간 언제야", "내일 전기세 아끼려면 언제 써야 해"):
            self.assertIn("어느 시간에 써도 값이 같아", aside.cheap(q, yes)["답"], q)
        for q in ("전기세 줄이려면 어떻게 해", "전기요금 얼마야", "전기세 아끼려면 몇 시에 세탁기 돌려"):
            self.assertIsNone(aside.cheap(q, yes), q)

    def test_spans_small_flats_and_covid(self):
        """「2년 전보다」를 1년으로, 「25평」을 84㎡로, 「코로나 전」을 1년 사이로 답하던 것."""
        n = two_sidos()
        flat = {"59㎡(만원)": 41000, "전세 59㎡(만원)": 29000, "1년 6개월(%)": 4.4, "2년(%)": 6.6, "코로나 전(%)": 21.5}
        n["경기"] |= flat
        n["경기"]["구"][0] |= flat
        n["경기"]["동"][1] |= {"59㎡(만원)": 77000, "해마다": [None, None, 60000, 61000]}
        say = lambda q: money.reply(q, {"nation": n})["답"]  # noqa: E731
        self.assertIn("4.4%", say("수원 영통구 집값 1년 6개월 전보다 올랐어?"))
        self.assertIn("6.6%", say("수원 영통구 집값 2년 전보다 올랐어?"))
        got = say("수원 영통구 25평 아파트 얼마야")
        self.assertIn("20평대 중반은 전용면적 59㎡ 안팎으로 보고 답합니다.", got)
        self.assertIn("4억 1,000만 원", got)
        self.assertNotIn("84㎡", got)
        self.assertIn("코로나19가 번지기 전보다 21.5% 올랐습니다", say("코로나 전보다 수원 영통구 집값 얼마나 올랐어"))
        self.assertEqual(money.dated(n["경기"]["동"][1])[money.YEARS], {"2018": 60000, "2019": 61000})

    def test_two_places_without_a_word_between(self):
        n = two_sidos()
        self.assertEqual(money.beside_each("시흥 과천 집값 비교", n), "시흥이랑 과천 집값 비교")
        for q in ("마포 중동 집값 비교", "수원 영통구 집값 비교", "인천 부평구 집값"):
            self.assertEqual(money.beside_each(q, n), q)

    def test_week_and_year_of_a_stock(self):
        """「이번 주에 올랐어?」 「1년 최고가」에 하루 변화부터 말하던 것."""
        from analyst.ask import facts
        d = {"날": "2026-12-30", "주": {"시작": "2026-12-28", "지난주 끝": "2026-12-24", "그 앞 주 끝": "2026-12-18", "변화": {"네이버": [2.5, -1.0]}}, "1년": {"네이버": [300000, "2026-06-01", 200000, "2026-01-05"]}}
        x = [1, 270000]
        self.assertRegex(facts.week_of("네이버", x, d, "네이버 이번 주에 올랐어?"), r"^네이버는 이번 주 들어 \S+ \S+까지 2\.5% 올랐습니다\. 지난주에는 1\.0% 떨어졌습니다\. $")
        self.assertRegex(facts.week_of("네이버", x, d, "네이버 지난주에 올랐어?"), r"^네이버는 지난주\(\S+ \S+까지\)에 1\.0% 떨어졌습니다\.")
        self.assertRegex(facts.year_ends("네이버", x, d, "네이버 1년 최고가"), r"^네이버의 지난 1년 최고가는 300,000원\(.*지금은 그보다 10\.0% 낮습니다\.")
        self.assertRegex(facts.year_ends("네이버", x, d, "네이버 신저가"), r"^네이버의 지난 1년 최저가는 200,000원")
        self.assertEqual(facts.week_of("네이버", x, {"날": "2026-12-30"}, "네이버 이번 주에 올랐어?"), "")
        self.assertEqual(facts.year_ends("네이버", x, d, "네이버 얼마야"), "")

    def test_over_is_not_at_least(self):
        """「5억 넘는」에 딱 5억인 곳을 넣고 「이상인」이라 하던 것."""
        from analyst.ask import match
        read = lambda q: match.scan(q)[0][0][2]  # noqa: E731
        self.assertIsInstance(read("집값 5억 넘는 동네")[1], match.Over)
        self.assertNotIsInstance(read("집값 5억 이상인 동네")[1], match.Over)
        self.assertEqual(read("집값 5억 이하인 동네")[1:], (None, 50000))
        self.assertEqual(match.both(["인구가 1만 명을 넘는", "아파트값이 싼"]), "인구가 1만 명을 넘고 아파트값이 싼")
        got = town.reply("20대 비율 10% 넘는 시군구", Places())
        self.assertNotIn("%을", got["답"])
        self.assertEqual(town.part_bar("20대 비율이 20% 넘는 동네"), (20.0, "20", True))
        self.assertEqual(town.part_bar("노인 비율 5% 이하인 동네"), (5.0, "5", False))
        self.assertIsNone(town.part_bar("20대 넘는 사람 많은 동네"))

    def test_same_gu_in_many_cities(self):
        """「중구에서 카페 제일 많은 동」에 도시를 말하라고만 하던 것과 우산동을 우산으로 읽던 것."""
        t = Places()
        got = town.tops(t, [("시군구", frozenset([i])) for i in range(2)], ("인구", "인구", ["인구"], ""), "사람 제일 많은 동")["답"]
        self.assertIn("2개 도시에 있어 도시마다 사는 사람이 가장 많은 동을 답합니다.", got)
        self.assertRegex("우산 챙겨야 해?", r"우산(?!동)")
        d = full()
        self.assertNotIn("비", web.reply("광주 우산동 집값", d, date(2026, 12, 26))["답"][:12])

    def test_students_and_a_year_of_jobless(self):
        """「학생 수」를 사는 10대로, 시도 실업률 순서를 들쭉날쭉한 한 달 값으로 답하던 것."""
        from analyst.ask import figures
        year = {k: float(v) for k, v in {"2025": 100, "2026": 90}.items()}
        kids = {k: {"단위": "명", "때": "년", "전국": year, "시도": {"인천": year}} for k in figures.SCHOOL}
        self.assertEqual(figures.together(list(kids.values()))["시도"]["인천"], {"2025": 300.0, "2026": 270.0})
        months = [f"2025{m:02d}" for m in range(12, 13)] + [f"2026{m:02d}" for m in range(1, 12)]
        side = lambda v, last: {m: v for m in months[:-1]} | {months[-1]: last}  # noqa: E731
        names = ["서울", "부산", "대구", "인천", "대전", "울산", "세종", "경기", "강원", "충북", "충남"]
        jobs = {"단위": "%", "때": "월", "전국": side(3.0, 3.0), "시도": {k: side(4.0 if k == "대구" else 2.0, 5.0 if k == "부산" else 2.0) for k in names}}
        d = {"실업률": jobs} | kids
        got = figures.ranking(d, "실업률", "실업률 제일 높은 도시", None, None, "")["답"]
        self.assertTrue(got.startswith("최근 1년(2025년 12월~2026년 11월) 평균 실업률이 가장 높은 시도는 대구(3.8%)입니다."), got)
        self.assertIn("2026년 11월 한 달만 보면 부산(5.0%)의 값이 가장 높습니다.", got)
        same = {"중학교": {"단위": "곳", "때": "년", "전국": {"2025": 171.0, "2026": 171.0}, "시도": {}}}
        self.assertIn("2025년(171곳)과 같습니다.", figures.basic(same, "중학교", "전국", None, None, None, "중학교 몇 곳이야", "", date(2026, 12, 26))["답"])

    def test_new_town_over_three_cities(self):
        """「위례에 빈 충전기」. 위례는 세 시에 걸쳐 있다."""
        from analyst.ask import live
        self.assertIsNone(live.across("송도에 빈 충전기 있어?", {}, None))
        self.assertEqual(len(live.WIDE["위례"]), 3)

    def test_cheapest_city_and_both_indexes(self):
        """「집값 제일 싼 시」에 인천의 동을, 「코스피랑 코스닥 2024년부터」에 1년 사이를, 「원전 밤에도 똑같이」에 거절하던 것."""
        n = two_sidos()
        self.assertIn("비싼 시부터", money.reply("집값 제일 비싼 시", {"nation": n})["그래프"][0]["제목"])
        got = money.reply("집값 제일 비싼 시", {"nation": n})["답"]
        self.assertNotIn("인천으로 답합니다", got.split(". ")[0])
        self.assertRegex(got, r"아파트의 중간값이 가장 비싼 시는 경기 과천시\(")
        self.assertIn("특별시와 광역시는 통째로 한 곳으로 셌습니다.", got)
        self.assertRegex(money.reply("경기도에서 전세 제일 싼 시", {"nation": n})["답"], r"^경기에서 84㎡ 안팎 아파트 전세금이 가장 싼 시는 \S+시\(")
        self.assertIsNone(money.towns("서울에서 제일 싼 구", n))
        x = {"달마다": {"2023-12": 100.0, "2024-05": 200.0}}
        self.assertEqual(money.month_of(x, "코스피랑 코스닥 2024년부터 비교"), (100.0, "2023년 12월", "2024년부터"))
        self.assertEqual(money.month_of(x, "코스피랑 코스닥 2024년 6월부터 비교"), (200.0, "2024년 5월", "2024년 6월부터"))
        self.assertIsNone(money.month_of(x, "코스피랑 코스닥 비교"))
        d = full()
        self.assertIn("일교차", web.reply("서울 낮밤 기온 차이", d, date(2026, 12, 26))["답"])
        self.assertIn("원자력 발전량은", web.reply("원전 밤에도 똑같이 돌아가?", d, date(2026, 12, 26))["답"])

    def test_spoken_before_the_question(self):
        """12/30 밤에 새로 물은 80개 가운데 어긋난 것. 앞에 붙은 제 사정과 입말."""
        for q, want in (("작년 여름 폭염때 전기 최고 몇이었지", "작년 여름 전기 최고 얼마였지"), ("내일 새벽 다섯시에 김장배추 싣고 나가는데 길 얼까", "내일 새벽 다섯시 길 얼까"),
                        ("대구 여름에 진짜 제일 더워?", "대구 여름에 제일 더워"), ("경기도에서 제일 추운 시", "경기도에서 제일 추운 곳"), ("편의점 하나 내려는데 어디가 덜 몰려있어", "편의점 경쟁이 덜한 동네"),
                        ("인천에서 미용실 차릴 건데 어디가 안 겹쳐", "인천에서 미용실 경쟁이 덜한 동네"), ("내일 눈 온대", "내일 눈 와?"), ("다음주에 한파 온대?", "다음주에 많이 추워??"),
                        ("우리집 강아지 산책 내일 언제가 덜 추워", "내일 몇 시에 제일 따뜻해"), ("양양 서핑 내일 날씨", "양양 내일 날씨")):
            self.assertEqual(" ".join(words.typo(q).split()), want, q)
        for q in ("새벽 5시에 대전 가는데 추워?", "캠핑하기 좋은 날 이번 주", "강원도에서 집값 제일 싼 군", "이번 여름 폭염 며칠이었어"):
            self.assertEqual(words.typo(q), q)
        self.assertEqual(words.coming_day("내년 1월에 전기 얼마나 쓸 것 같아", TODAY), "1월에 전기 얼마나 쓸 것 같아")
        self.assertEqual(words.coming_day("내년 1월 전기요금 오를까", TODAY), "내년 1월 전기요금 오를까")
        self.assertRegex("서른다섯 살인데 보금자리 구하려고요 하남이랑 구리 중 어디가 덜 비싸요", topic.ME)
        self.assertEqual(" ".join(re.sub(topic.ME, " ", "서른다섯 살인데 보금자리 구하려고요 하남이랑 구리 중 어디가 덜 비싸요").split()), "하남이랑 구리 중 어디가 덜 비싸요")

    def test_two_nicknames_and_why(self):
        d = {"날": "2026-12-29", "출처": "출처", "종목": {k: ["코스피", 1000, 50000, 1.0, -33.0, y, 100.0] for k, y in (("삼성전자", 51.5), ("SK하이닉스", 80.8))}}
        self.assertTrue(facts.stock("삼전 하닉 누가 더 많이 올랐어", d)["답"].startswith("1년 수익률이 더 높은 종목은 SK하이닉스입니다."))
        self.assertTrue(facts.stock("요즘 삼성전자 왜 떨어져", d)["답"].startswith("주가가 왜 움직였는지는 알 수 없어"))

    def test_raw_fish_is_korean_food(self):
        """상가 자료는 표준산업분류를 따라 횟집을 한식(해산물 요리)에 넣는다. 일식집 수로 답하던 것."""
        kind = lambda q: next(k[1] for k in town.KINDS if re.search(k[0], q))  # noqa: E731
        self.assertEqual([kind(q) for q in ("속초 횟집 몇 개야", "춘천 닭갈비집 몇 군데", "초밥집 많은 동네")], ["한식집", "한식집", "일식집"])

    def test_new_province_dong_names(self):
        """경남이 들어오며 「소주」 「회원」 「반지하」 「이동」이 동 이름으로, 「마산」이 김포로 읽히던 것."""
        def row(name, key, more=None):
            return {key: name, "1년(%)": 1.0, "㎡당(만원)": 300, "84㎡(만원)": 25000, "1년 거래": 300} | (more or {})
        n = {"경기": {"구": [row("김포시", "구")], "동": [row("마산동", "동", {"구": "김포시"})]},
             "경남": {"구": [row(g, "구") for g in ("창원 마산합포구", "창원 마산회원구", "창원 진해구", "양산시")],
                    "동": [row(d, "동", {"구": g}) for d, g in (("소주동", "양산시"), ("명동", "양산시"), ("회원동", "창원 마산회원구"), ("반지동", "창원 진해구"), ("이동", "창원 진해구"))]}}
        for q in ("소주 마시기 좋은 동네 집값", "아파트 회원 집값", "반지하 전세 얼마야", "집값 이동 어디로", "명동 아파트 얼마야", "마산 집값"):
            for r in n.values():
                self.assertNotEqual(money.place(q, r)[0], "동", q)
        for q, d in (("소주동 집값", "소주동"), ("진해 이동 집값", "이동"), ("양산 명동 집값", "명동")):
            self.assertEqual(money.place(q, n["경남"])[1]["동"], d, q)
        self.assertEqual(money.place("김포 마산동 집값", n["경기"])[1]["동"], "마산동")
        self.assertIn("마산", money.names(n))
        self.assertNotIn("소주", money.names(n))

    def test_year_of_the_low(self):
        """「삼성전자 1년 최저가」의 날이 지난해 12월 29일인데 해를 말하지 않아 어제로 읽히던 것."""
        d = {"날": "2026-12-29", "1년": {"삼성전자": [362500, "2026-06-18", 119500, "2025-12-29"]}}
        got = facts.year_ends("삼성전자", [0, 181100], d, "삼성전자 1년 최저가")
        self.assertIn("119,500원(2025년 12월 29일)", got)
        self.assertIn("362,500원(6월 18일)", got)

    def test_said_another_way(self):
        """12/30 22시에 새로 물은 100개 가운데 어긋난 것. 입말과 제 사정."""
        for q, want in (("낼 대전 추워?", "내일 대전 추워?"), ("낼 수 있는 돈", "낼 수 있는 돈"), ("첫 월급 받았는데 230이면 적은 편인가", "월급 230이면 적은 편인가"),
                        ("원자력이랑 석탄 중에 누가 더 많이 만들어", "원자력이랑 석탄 중에 뭐가 더 많아"), ("올겨울 전력수급 괜찮아?", "올겨울 전기 부족해"), ("미세먼지 없는 도시", "미세먼지 적은 도시"),
                        ("학원 차리려는데 동탄에 학생 많아?", "동탄에 학생 많아?")):
            self.assertEqual(" ".join(words.typo(q).split()), want, q)
        self.assertIn("부산에서는 오전 7시 32분에 해가 뜹니다", sun.reply("새해 첫 해돋이 부산에서 몇 시", TODAY)["답"])
        self.assertRegex(sun.reply("일주일 동안 해 뜨는 시간 얼마나 빨라졌어", TODAY)["답"], r"\d+분")
        self.assertRegex(bill.reply("아이폰 충전하면 전기세 얼마나 나와", TODAY)["답"], r"원")
        self.assertIn("5일", days.reply("올해 며칠 남았어", date(2026, 12, 26))["답"])

    def test_asked_for_a_place_in_the_order(self):
        ask = lambda q: {"됨": True, "알림": "", "답": "서울에서 집값이 가장 비싼 구는 강남구(3,704만 원)입니다. 그다음은 서초구(2,691만 원), 송파구(2,300만 원)입니다.", "한줄": "", "본문": []}  # noqa: E731
        for q, want in (("서울에서 두 번째로 비싼 구", "서초구"), ("서울에서 강남 다음으로 비싼 구", "서초구"), ("서울에서 세 번째로 비싼 구", "송파구")):
            self.assertIn(want, aside.nth(q, ask)["답"].split("입니다")[0], q)
        for q in ("다음 주 비싼 구", "서울에서 비싼 구"):
            self.assertIsNone(aside.nth(q, ask), q)

    def test_dearer_than_another_place(self):
        """「창원 집값 부산보다 싸?」에 부산이 얼마나 올랐는지만 말하던 것."""
        got = []
        ask = lambda q: got.append(q) or {"됨": True, "답": "", "알림": ""}  # noqa: E731
        for q, want in (("창원 집값 부산보다 싸?", "창원이랑 부산 집값 어디가 더 싸?"), ("제주 아파트 가격 울산보다 높아?", "제주이랑 울산 아파트 가격 어디가 더 비싸?")):
            aside.turned(q, ask)
            self.assertEqual(got[-1], want)
        self.assertIsNone(re.search(aside.TURN[2][0], "버스 많이 다니는 동네 인천에서 어디야"))
        self.assertTrue(re.search(aside.TURN[2][0], "집앞에 버스 몇 대 다녀 주안동"))
        got.clear()
        for q in ("서울 집값 작년보다 비싸?", "인천 집값 전세보다 비싸?", "서울 집값 전국보다 비싸?"):
            aside.turned(q, ask)
        self.assertEqual(got, [])

    def test_no_numbers_for_one_side(self):
        """「천안이랑 대전 집값 비교」에 대전 값만 내밀던 것."""
        t = pd.DataFrame({"시도": ["충남", "전남광주"], "시군구": ["천안시", "광산구"]})
        find = lambda q: ([[("시군구", {0} if "천안" in q else {1})]] if re.search("천안|광산", q) else [], q)  # noqa: E731
        at = SimpleNamespace(t=t, find=find, label=lambda *a: "충남 천안시")
        nation = {"대전": {"지역": "대전", "구": [{"구": "중구"}]}, "광주": {"지역": "광주", "구": [{"구": "광산구"}, {"구": "북구"}]}}
        self.assertIn("충남 천안시 집값 자료는 아직 모으지 못해 비교하지 못합니다", money.elsewhere("천안이랑 대전 집값 비교", nation, at))
        self.assertEqual(money.elsewhere("광주 북구랑 광산구 중에 전세 싼 데 어디", nation, at), "")
        self.assertEqual(money.elsewhere("대전 집값", nation, at), "")

    def test_fair_price(self):
        say = lambda q: money.fair(q, "간석동", 26000, "전세")  # noqa: E731
        self.assertIn("중간값(2억 6,000만 원)과 비슷합니다", say("간석동 전세 2억 5천 적당한가요"))
        self.assertIn("1억 4,000만 원(54%) 비쌉니다", say("간석동 전세 4억이면 비싼 거야?"))
        self.assertEqual(say("간석동 전세 2억 5천 이하 동네"), "")

    def test_holidays_against_workdays(self):
        x = pd.Series(60000.0, index=pd.date_range("2025-01-01", "2026-12-28 23:00", freq="h"))
        for d in days.calendar(2025):
            x[str(d[0])[:10]] = 48000.0
        d = SimpleNamespace(smp={"SMP": x}, demand=x)
        self.assertTrue(habit.red_days("작년 공휴일에 전기 덜 써?", d, TODAY)["답"].startswith("2025년 공휴일에는 같은 요일의 평일보다 전기를 평균 20.0%(12,000MW) 덜 썼습니다."))
        names = habit.red_days("공휴일에 전기 덜 써?", SimpleNamespace(demand=pd.Series(60000.0, index=pd.date_range("2021-01-01", "2026-12-28 23:00", freq="h"))), TODAY)["그래프"][0]["x"]
        self.assertEqual(len({n.replace(" ", "") for n in names}), len(names), names)
        self.assertIsNone(habit.red_days("공휴일 언제야", d, TODAY))

    def test_midnight_is_not_twelve_in_the_morning(self):
        """자정을 넘긴 값에 「오전 12시 21분」이라 적어 낮으로 읽히던 것."""
        self.assertEqual([easy.oclock(0, 21), easy.oclock(7), easy.oclock(12, 5), easy.oclock(23, 50)], ["0시 21분", "오전 7시", "낮 12시 5분", "오후 11시 50분"])
        now = datetime(2026, 12, 31, 0, 25)
        self.assertEqual([live.clock(datetime(2026, 12, 30, 23, 50), now), live.clock(datetime(2026, 12, 31, 0, 21), now)], ["어제 오후 11시 50분", "0시 21분"])
        self.assertEqual([words.spell("자정에 전기 얼마나 써"), words.spell("정오에 전기 얼마나 써")], ["0시에 전기 얼마나 써", "12시에 전기 얼마나 써"])

    def test_rent_fraud(self):
        """「전세 사기 많은 동네」에 아파트값이 많이 오른 동을 내밀던 것."""
        asked = []
        again = lambda q: asked.append(q) or {"됨": True, "답": "답.", "알림": ""}  # noqa: E731
        for q in ("전세 사기 많은 동네 어디", "서울에서 전세 사기 많은 동네 어디야", "깡통전세 많은 동네", "전세 위험한 동네"):
            self.assertIn("전세가율이 높은 곳)으로 답합니다", topic.swap(q, again)["답"], q)
        self.assertEqual(asked[:2], ["전세가율이 높은 구는?", "서울에서 전세가율이 높은 구는?"])
        none = lambda q: any(re.search(p, q) for p, *_ in topic.NONE[:1])  # noqa: E731
        self.assertTrue(none("전세 사기 안 당하려면"))
        self.assertFalse(none("서울에서 전세 사기 많은 동네 어디야"))

    def test_two_forecasts_on_the_same_hours(self):
        """우리 예측의 이틀과 전력거래소의 열흘을 나란히 적어, 어느 쪽이 나은지 잘못 읽히던 것."""
        t = pd.date_range("2026-12-21", periods=240, freq="h")
        real, gov = pd.Series(70000.0, index=t), pd.Series(63000.0, index=t)
        gov[-48:] = 69300.0
        d = SimpleNamespace(demand=real, model=real[-48:] * .98, fixed=pd.DataFrame(), smp=pd.DataFrame({"예측수요": gov}))
        a, b = date(2026, 12, 21), date(2026, 12, 30)
        f, _ = analyses.forecast(d, a, b)
        self.assertEqual((f["같은 시간"]["시간"], f["같은 시간"]["모두"], f["같은 시간"]["평균 절대 오차"]), (48, True, 700))
        said = narrator.direct("전기 예측은 얼마나 맞아?", {"종류": "예측", "시작": a, "끝": b}, f)
        self.assertIn("우리 모델의 예측은 평균 1,400MW(2.0%) 빗나갔습니다. 같은 시간에 전력거래소가 하루 전에 낸 예측은 평균 700MW(1.0%) 빗나갔습니다.", said)

    def test_lease_is_not_the_electric_bill(self):
        """「깃」을 없어도 되는 글자로 두어 「전세」가 「전깃세」로 읽히던 것. 아파트 전세를 물으면 전기요금으로 답했다."""
        for q in ("의정부 아파트 전세 얼마나 해", "서울 아파트 전세 얼마야", "아파트 전세금 얼마", "우리 집 전세 얼마 나올까"):
            self.assertIsNone(bill.reply(q, TODAY), q)
        self.assertIn("몇 kWh를 썼는지", bill.reply("전깃세 얼마야", TODAY)["답"])
        self.assertIn("아파트 전세", money.reply("부평 아파트 전세 얼마야", {"nation": {"인천": NATION["인천"] | {"구": [g | {"전세 84㎡(만원)": 31000} for g in NATION["인천"]["구"]]}}})["답"])

    def test_same_month_last_year(self):
        q = words.plain("지난달 도매가격 평균이 작년 같은 달보다 비싸?", TODAY, *[pd.Series(1.0, pd.date_range("2025-01-01", "2026-12-28 23:00", freq="h"))] * 2)
        self.assertIn("2026-11-01 ~ 2026-11-30 비교 2025-11-01 ~ 2025-11-30", q)
        self.assertEqual(words.year_round("일년 중에 전기 제일 많이 쓴 날"), "최근 1년 동안 전기 제일 많이 쓴 날")
        self.assertEqual(words.year_round("작년 한 해 중 전기 제일 많이 쓴 날"), "작년 한 해 중 전기 제일 많이 쓴 날")

    def test_first_week_of_the_year(self):
        """「새해 첫 주에 추워진대?」에 하루만 답하던 것. 예상이 있는 날까지만 본다."""
        self.assertEqual(words.new_week("새해 첫 주에 추워진대?", date(2026, 12, 31)), "1월 1일부터 1월 6일까지  추워진대?")
        self.assertEqual(words.new_week("1월 첫째 주 날씨", date(2027, 1, 3)), "1월 3일부터 1월 7일까지  날씨")
        for q, day in (("새해 첫 주 날씨", date(2026, 12, 20)), ("올해 첫 주에 추웠어?", date(2027, 1, 3)), ("새해 첫 주식 거래일", date(2026, 12, 31)), ("11월 첫째 주 미세먼지", date(2026, 12, 31))):
            self.assertEqual(words.new_week(q, day), q)

    def test_dates_from_and_to(self):
        t = date(2026, 12, 31)
        for q in ("1월 1일부터 6일까지 서울 비 와?", "1월 1일부터 1월 6일까지 서울 비 와?"):
            self.assertEqual(sky.days(q, t)[:2], (date(2027, 1, 1), date(2027, 1, 6)), q)

    def test_peak_and_the_temperature_then(self):
        """「그때 몇 도였어」를 말없이 빼던 것."""
        d = replace(self.data, weather=pd.DataFrame({"기온": 5.0}, index=pd.date_range("2026-12-15", "2026-12-25")))
        r = ever.peak_and_warm("12월 20일 전기 제일 많이 쓴 시간이랑 그때 몇 도였어", d, TODAY)
        self.assertIn("그날 전국 평균기온은 5.0°C였습니다", r["답"])
        d = replace(d, weather=d.weather[:"2026-12-18"])
        self.assertIn("아직 들어오지 않았습니다", ever.peak_and_warm("12월 20일 전기 제일 많이 쓴 시간이랑 그때 기온", d, TODAY)["답"])
        self.assertIsNone(ever.peak_and_warm("어제 전기 제일 많이 쓴 시간", self.data, TODAY))

    def test_index_high_and_ahead(self):
        self.assertEqual(left.money_left("코스피 앞으로 어떻게 돼", [], stock=True), [])
        self.assertTrue(re.search(old_air.MONTH, "눈 많이 온 달은"))
        for w in ("습도 지난달", "지난달 습도", "이번달은"):
            self.assertIsNone(re.search(old_air.MONTH, w), w)

    def test_oil_high_on_the_first_day(self):
        """받아 둔 첫날이 가장 비쌌으면, 그 앞이 더 비쌌을 수 있다고 밝힌다."""
        s = {"나라": {f"2026-06-{d:02d}": [2010.0 - d, 1900.0, 1, 1, 1] for d in range(3, 30)}, "빈 주": []}
        with mock.patch.object(oil, "line", return_value=None):
            self.assertIn("6월 3일이 그 첫날이라, 앞서 더 비쌌던 날이 있었을 수 있습니다", oil.peak("휘발유 제일 비쌌던 날", s, oil.KINDS[0], TODAY)["답"])
            self.assertNotIn("첫날이라", oil.peak("휘발유 제일 쌌던 날", s, oil.KINDS[0], TODAY)["답"])

    def test_today_by_its_date(self):
        """「12월 31일에 대전 눈 와?」를 그날 물으면 지난 날로 읽어 그저께 날씨를 말하던 것."""
        t = date(2026, 12, 31)
        for q, want in (("12월 31일에 대전 눈 와?", "오늘 대전 눈 와?"), ("12월 31일 서울 추워?", "오늘 서울 추워?"), ("12월 31일에 눈 왔어?", None), ("12월 31일 작년보다 추워?", None), ("1월 1일에 눈 와?", None), ("12월 31일 전기 얼마나 써?", None), ("12월 30일부터 12월 31일까지 비 와?", None)):
            self.assertEqual(words.today_said(q, t), want or q)

    def test_house_that_is_not_a_flat(self):
        """「빌라 매매 얼마」에 아파트 값을 말하면서 빌라 값이 없다고 하지 않던 것."""
        asked = []
        ask = lambda q: asked.append(q) or {"됨": True, "답": "값입니다.", "알림": ""}  # noqa: E731
        for q, want in (("아파트 말고 빌라 매매 얼마야 인천", "아파트 매매 얼마야 인천"), ("부평구 단독주택 얼마야", "부평구 아파트 얼마야"), ("인천 다세대주택 실거래가", "인천 아파트 실거래가")):
            self.assertTrue(aside.villa(q, ask)["답"].startswith("빌라나 단독주택이 팔린 값은 자료에 없어"), q)
            self.assertEqual(asked[-1], want)
        for q in ("인천 빌라 월세 얼마", "인천 빌라 얼마야", "인천 빌라 전세 매매 비율", "빌라 많은 동네 어디야", "인천 아파트 매매"):
            self.assertIsNone(aside.villa(q, ask), q)

    def test_how_much_less_on_a_holiday(self):
        for q in ("작년 설 연휴에 전기 얼마나 줄었어", "작년 설날에 전기 많이 줄어?", "작년 설 연휴 전기 사용량 얼마나 줄어"):
            self.assertIn("일주일 전 같은 요일보다 전기를 평균", self.answer(q)["답"], q)

    def test_closed_or_open(self):
        """「내일 은행 문 열어?」. 쉬는 날이 정해진 곳은 여는지 말하고, 가게는 자료가 없다고 하되 공휴일인지는 말한다."""
        t = date(2026, 12, 31)
        say = lambda q, day=t: (closed.reply(q, day) or {}).get("답", "")  # noqa: E731
        self.assertTrue(say("1월 1일 은행 문 열어?").startswith("은행은 내일 쉽니다. 내일은 2027년 1월 1일(금)이고, 공휴일(새해 첫날)입니다."))
        self.assertIn("다음으로 여는 날은 1월 4일(월)", say("내일 은행 문 열어?"))
        self.assertTrue(say("오늘 은행 해?").startswith("은행은 오늘 문을 엽니다"))
        self.assertTrue(say("주식시장 언제 열어").startswith("주식시장은 오늘 쉽니다"))  # 12월 31일은 휴장
        self.assertIn("오전 10시에 시작합니다", say("내일 주식 하나"))
        self.assertTrue(say("모레 주식시장 여나", date(2027, 1, 5)).startswith("주식시장은 모레 엽니다"))
        self.assertIn("2월 10일(수)", say("설날에 주민센터 여나"))
        r = closed.reply("내일 새해 첫날인데 마트 문 열어?", t)
        self.assertFalse(r["됨"])
        self.assertIn("공휴일(새해 첫날)", r["답"])
        for q in ("은행지주 영업이익", "배달 음식점을 하려는데 인구랑 직장인 중에 뭘 봐야 해", "은행 이자 얼마나 해", "내일 부평구에 여는 약국", "인천에 마트 몇 개야", "코스피 얼마나 올랐어", "카페 차리면 잘돼?", "버스 정류장 몇 개야", "시장 장날 언제야"):
            self.assertIsNone(closed.reply(q, t), q)

    def test_day_off_and_long_break(self):
        t = date(2026, 12, 31)
        self.assertIn("2027년 1월 2일(토)은 공휴일이 아닌 토요일입니다", days.reply("1월 2일 쉬는 날이야?", t)["답"])
        self.assertIn("2027년 3월 1일(월)은 공휴일(삼일절)입니다", days.reply("3월 1일 쉬는 날이야?", t)["답"])
        for q in ("내년에 연휴 긴 거 언제야", "내년 황금연휴 언제", "2027년 제일 긴 연휴"):
            self.assertIn("설날 연휴(2월 6일(토)부터 2월 9일(화)까지)이고, 나흘을 이어서 쉽니다", days.reply(q, t)["답"], q)

    def test_korean_number_words_for_people(self):
        for q, want in (("인구 십만 안되는 시 몇 개야", "10만 안"), ("인구 백만 넘는 도시", "100만 넘"), ("인구가 오십만이 넘는 구", "50만이 넘")):
            self.assertIn(want, words.spell(words.typo(q)), q)
        self.assertIn("몇 십만", words.typo("인구 몇 십만 넘어?"))

    def test_mountain_wind_and_region_before_it(self):
        """「설악산 바람 세?」를 모르는 말이라 하던 것."""
        asked = []
        ask = lambda q: asked.append(q) or {"됨": True, "답": "값입니다.", "알림": "", "본문": []}  # noqa: E731
        for q, want in (("내일 등산 가는데 설악산 바람 세?", "내일 속초 바람 세?"), ("제주도 한라산 눈 왔어?", "제주 눈 왔어?"), ("한라산 정상 추워?", "제주 추워?")):
            self.assertTrue(topic.mountain(q, ask), q)
            self.assertEqual(" ".join(asked[-1].split()), want)

    def test_turned_questions(self):
        """바꾸어 다시 묻는 말들."""
        asked = []
        ask = lambda q: asked.append(q) or {"됨": True, "답": "값입니다.", "알림": ""}  # noqa: E731
        for q, want in (("강남 3구 집값", "강남구랑 서초구랑 송파구 집값 비교"), ("강남구 서초구 송파구 집값 비교", "강남구랑 서초구랑 송파구 집값 비교"), ("냉방이랑 난방 중에 전기 더 쓰는 게 뭐야", "여름이랑 겨울 중에 언제 전기 더 써"),
                        ("내년 여름 덥나", "올해 여름 평균기온은"), ("올해 마지막 해넘이 어디서 봐", "해넘이 행사 어디서 해"), ("해돋이 어디서 봐", "해돋이 보기 좋은 곳"), ("제야의 종 칠 때 보신각 붐빌까", "보신각 붐빌까")):
            self.assertTrue(aside.turned(q, ask), q)
            self.assertEqual(asked[-1], want)
        for q in ("내일 해돋이 축제 있어?", "수원시 영통구 집값", "내일 비 와?", "오늘 저녁 7시에 비 와?", "에어컨 전기요금 얼마", "해넘이 몇 시야", "새해 해돋이 어디가 제일 빨라"):
            self.assertIsNone(aside.turned(q, ask), q)

    def test_hottest_and_coldest_together(self):
        """둘을 물었는데 하나만 답하던 것."""
        say = {"올해 가장 더웠던 날은?": "가장 더웠던 날은 8월 1일(30.2°C)입니다.", "올해 가장 추웠던 날은?": "가장 추웠던 날은 1월 22일(-6.3°C)입니다.", "오늘 전국 추워?": "오늘 전국 평균기온은 2.5°C쯤으로 예상합니다."}
        ask = lambda q: {"됨": True, "답": say[q], "한줄": say[q], "본문": [], "알림": "", "줄": []}  # noqa: E731
        r = aside.both_ends("올해 가장 더웠던 날이랑 가장 추웠던 날", ask)
        self.assertIn("8월 1일(30.2°C)입니다. 가장 추웠던 날은 1월 22일", r["답"])
        self.assertTrue(aside.record_day("오늘이 올해 제일 추운 날이야?", ask)["답"].startswith("오늘이 올해 가장 추운 날은 아닐 것으로 봅니다"))
        self.assertIsNone(aside.both_ends("올해 가장 더웠던 날 전기", ask))

    def test_sum_of_this_year_and_month(self):
        x = pd.Series(50000.0, pd.date_range("2025-01-01", "2026-12-24 23:00", freq="h"))
        d = replace(self.data, demand=x)
        r = habit.so_far("올해 전기 총 얼마나 썼어", d, TODAY)["답"]
        self.assertIn("올해 1월 1일부터 12월 24일까지 우리나라가 쓴 전기는 모두 4,296억 kWh", r)
        self.assertIn("거의 같습니다", r)
        self.assertIn("2026년 11월 우리나라가 쓴 전기는 모두 360억 kWh", habit.so_far("11월 전기 총 사용량", d, TODAY)["답"])
        for q in ("작년 전기 총 사용량", "올해 전기 얼마나 썼어", "올해 총 전기요금 얼마"):
            self.assertIsNone(habit.so_far(q, d, TODAY), q)

    def test_price_with_only_the_amount(self):
        for q in ("계란 30개", "배추 한포기", "한우 등심 100그램", "쌀 20키로"):
            self.assertTrue(basket.priced(q).endswith("얼마"), q)
        for q in ("사과", "계란 30개 삶는 법", "오이 농사"):
            self.assertEqual(basket.priced(q), q)

    def test_this_year_prices_say_one_year(self):
        r = money.reply("올해 인천 집값 얼마나 올랐어", {"nation": NATION})["답"]
        self.assertTrue(r.startswith("올해 들어서의 변화는 따로 계산해 두지 않아 지난 1년의 변화로 답합니다."), r)
        self.assertNotIn("「올해」", r)

    def test_break_weather_turns_into_dates(self):
        """「이번 연휴 평창 추워?」에 지난 날씨로 답하던 것."""
        d = date(2026, 12, 31)
        for q, want in (("이번 연휴 평창 추워?", "1월 1일부터 1월 3일까지 평창 추워?"), ("연휴에 제주 비 와?", "1월 1일부터 1월 3일까지 제주 비 와?"), ("연휴 동안 부산 미세먼지 어때", "내일 부산 미세먼지 어때"),
                        ("이번 연휴에 부산 놀러 가는데 비 와?", "부산 놀러 가는데 1월 1일부터 1월 3일까지 비 와?"), ("내일 등산 갈건데 추워?", "내일 추워?"), ("이번 연휴에 스키장 갈건데 평창 추워?", "1월 1일부터 1월 3일까지 스키장 평창 추워?")):
            self.assertEqual(words.this_break(q, d), want)
        for q in ("주말에 서울 나들이 갈 건데 혼잡도랑 날씨 보고 추천해 줘", "설 연휴 추워?", "지난 연휴 추웠어?", "연휴에 전기 덜 써?", "연휴 언제야", "크리스마스 연휴 날씨"):
            self.assertEqual(words.this_break(q, d), q)
        self.assertEqual(words.this_break("연휴에 추워?", date(2026, 12, 14)), "연휴에 추워?")
        self.assertTrue(days.reply("이번 연휴 언제까지야", d)["답"].startswith("이번 연휴는 2027년 1월 1일(금)부터 1월 3일(일)까지이고, 사흘을 이어서 쉽니다."))
        self.assertIn("오늘을 넣어 2일 남았습니다.", days.reply("이번 연휴 며칠이야", date(2027, 1, 2))["답"])
        self.assertTrue(days.reply("다음 연휴 언제야", date(2027, 1, 5))["답"].startswith("가장 가까운 연휴는 2027년 2월 6일(토)부터 2월 9일(화)까지"))

    def test_dearest_month_within_the_year(self):
        """「올해 배추값 언제 제일 비쌌어」에 열 해 가운데 최고로 답하던 것."""
        months = [f"{y}{m:02d}" for y in (2025, 2026) for m in range(1, 13)][:23]
        v = {t: 100 + n for n, t in enumerate(months)}
        v["202503"], v["202602"] = 300, 90

        class S:
            at = {"배추": ("A021", "배추")}
            m = staticmethod(lambda k: v)
            y = staticmethod(lambda k: {"2025": 115.0})
        r = lambda q, inside: prices.one(q, S, "배추", "배추값", 1, None, None, "", inside)["답"]  # noqa: E731
        self.assertTrue(r("올해 배추값 언제 제일 비쌌어", 2026).startswith("2026년에 배추값이 가장 비쌌던 달은 2026년 11월, 가장 쌌던 달은 2026년 2월입니다."))
        self.assertIn("가장 비쌌던 때는 2025년 3월", r("배추값 언제 제일 비쌌어", None))

    def test_hourly_pay_in_words(self):
        """「시급 만원 넘었지?」를 거절하고, 「주휴수당 포함 월급」에 직장인 평균 월급으로 답하던 것."""
        d = date(2026, 12, 31)
        for q, v in (("시급 만원 넘었지?", 10000), ("시급 만 오천원이면", 15000), ("시급 만2천원이면", 12000), ("시급 12,500원", 12500), ("최저임금 9천원 넘은 게 언제", 9000), ("시급 1만 3000원", 13000), ("시급 얼마야", None), ("최저임금 10년 전", None)):
            self.assertEqual(figures.paid(q), v, q)
        for q, said in (("시급 만원 넘었지?", "최저임금은 2025년(10,030원)부터 10,000원을 넘었습니다. "), ("최저임금 만오천원 넘어?", "최저임금은 2027년(10,700원)까지도 15,000원을 넘지 않습니다. "), ("시급 12000원이면 월급 얼마", "시급 12,000원으로 일주일에 40시간 일하면 한 달 월급은 2,508,000원입니다. "),
                        ("주휴수당 포함 월급 얼마야", "최저임금으로 일주일에 40시간 일하면 주휴수당을 넣은 월급은 2,156,880원입니다. "), ("주휴수당 포함 시급", "주휴수당까지 넣은 시급은 12,384원입니다. "), ("알바 시급 얼마", "2026년 최저임금은 한 시간에 10,320원입니다. ")):
            self.assertRegex(q, figures.WAGE)
            self.assertTrue(figures.wage(q, d)["답"].startswith(said), f"{q}: {figures.wage(q, d)['답']}")
        self.assertNotRegex("시급한 문제가 뭐야", figures.WAGE)

    def test_samsung_alone_is_the_electronics_company(self):
        """「하이닉스랑 삼성 누가 더 올랐냐」에 하이닉스만 답하던 것."""
        firms = {k: [] for k in ("삼성전자", "SK하이닉스", "삼성SDI", "삼성전기", "LG전자")}
        for q, want in (("하이닉스랑 삼성 올해 누가 더 올랐냐", ["SK하이닉스", "삼성전자"]), ("삼성 SDI 주가", ["삼성SDI"]), ("삼성 전기 주가", ["삼성전기"]), ("삼성 주가", ["삼성전자"]), ("삼성동 집값", []), ("삼성전자 주가", ["삼성전자"])):
            self.assertEqual(facts.named(q, firms), want, q)
        self.assertIsNone(re.search(facts.BIG, "삼성역 근처 카페"))

    def test_riding_outside(self):
        """「오토바이 타기에 바람 괜찮아 오늘?」을 모르는 말이라 거절하던 것."""
        said = lambda q: aside.outing(q, lambda x: {"됨": True, "답": x, "알림": ""})  # noqa: E731
        for q, want in (("오토바이 타기에 바람 괜찮아 오늘?", "오늘 바람 세?"), ("내일 자전거 타기에 바람 세?", "내일 바람 세?"), ("오늘 킥보드 타기에 추워?", "오늘 추워?"), ("산책하기 좋아 내일?", "내일 날씨 어때?")):
            self.assertTrue(said(q)["답"].endswith(want), f"{q}: {said(q)['답']}")
        self.assertIsNone(said("오토바이 얼마야"))

    def test_shares_and_longer_days(self):
        """「삼성전자 100주 있으면 얼마야」에 값을 곱하지 않고, 「해가 언제부터 길어져」를 거절하던 것. 낮의 길이는 적는 값과 차이가 맞아야 한다."""
        d = {"날": "2026-12-29", "출처": "금융위원회", "종목": {"삼성전자": ["005930", 181100, 10588000, 1.1, -33.5, 51.5, 130.7]}}
        for q, said in (("삼성전자 100주 있으면 얼마야", "삼성전자 100주는 1,811만 원입니다. "), ("삼성 1000주 얼마", "삼성전자 1,000주는 1억 8,110만 원입니다. "), ("삼성전자 2주 얼마", "삼성전자 2주는 362,200원입니다. "), ("삼성전자 3주 전보다 얼마나 올랐어", "삼성전자의 12월 29일 종가는")):
            self.assertTrue(facts.stock(q, d)["답"].startswith(said), f"{q}: {facts.stock(q, d)['답']}")
        said = lambda q: aside.turned(q, lambda x: {"됨": True, "답": x, "알림": ""})["답"]  # noqa: E731
        self.assertTrue(said("해가 언제부터 길어져").endswith("낮이 가장 짧은 날은 언제야?"))
        self.assertEqual(said("원자력이랑 태양광 누가 더 만들어"), "원자력이랑 태양광 뭐가 더 만들어")
        got = sun.reply("일주일 전보다 낮 길어졌어", date(2026, 12, 31), None)["답"]
        self.assertIn("9시간 34분에서 9시간 37분으로 3분 길어졌습니다", got)

    def test_not_an_apartment(self):
        """「아파트 말고 오피스텔 월세」에 오피스텔 월세가 있는데도 작은 아파트의 월세로 답하던 것."""
        said = lambda q: aside.turned(q, lambda x: {"됨": True, "답": x, "알림": ""})  # noqa: E731
        for q, want in (("아파트 말고 오피스텔 월세 주안동", "오피스텔 월세 주안동"), ("아파트 말고 부평동 빌라 월세", "부평동 빌라 월세")):
            self.assertEqual(said(q)["답"], want)

    def test_new_year_bell_and_sunrise(self):
        """제야의 종과 해돋이를 보러 가는 때의 기온. 행사가 없다고 답하거나 알아듣지 못하던 것."""
        said = lambda q: aside.turned(q, lambda x: {"됨": True, "답": x, "알림": ""})  # noqa: E731
        for q, want in (("제야의 종 칠 때 서울 몇 도야", "12월 31일 밤 12시에 서울 몇 도야"), ("제야의 종 보러 가는데 추워?", "12월 31일 밤 12시에 서울 추워?"), ("새해 카운트다운 할 때 부산 추울까", "12월 31일 밤 12시에 부산 추울까"),
                        ("내일 해돋이 볼 때 강릉 몇 도야", "해 뜰 때만 따로 본 기온은 없어 아침 기온으로 답합니다. 내일 아침 강릉 몇 도야"), ("해 뜰 때 정동진 추워?", "해 뜰 때만 따로 본 기온은 없어 아침 기온으로 답합니다. 아침 정동진 추워?")):
            self.assertEqual(said(q)["답"], want)
        for q in ("제야의 종 몇 시에 쳐", "내일 해 뜨는 시간", "내일 부산 일출 시각"):
            self.assertIsNone(said(q), q)

    def test_last_trading_day_of_the_year(self):
        """「올해 마지막 날 코스피 얼마로 끝났어」. 12월 31일에는 시장이 쉬므로 그 앞의 거래일이 마지막이다."""
        x = {"날": "2026-12-29", "종가": 5238.44, "올해(%)": 24.3}
        say = lambda q, x=x, d=date(2026, 12, 31): money.year_end("코스피", x, q, d)  # noqa: E731
        self.assertIn("올해 마지막 거래일은 2026-12-30이고, 그날의 코스피 종가는 아직", say("올해 마지막 날 코스피 얼마로 끝났어"))
        self.assertIn("2026-12-30에 5,300.00로 끝났습니다", say("코스피 폐장 얼마", x | {"날": "2026-12-30", "종가": 5300.0}))
        self.assertIn("2026-12-30까지 열립니다", say("올해 코스피 마지막 종가", d=date(2026, 12, 30)))
        for q in ("코스피 작년 어떻게 끝났어", "오늘 코스피 얼마야", "지난주 코스피 얼마로 마감했어", "올해 코스피 얼마나 올랐어"):
            self.assertIsNone(say(q), q)

    def test_reasons_and_this_winter(self):
        """겨울방학을 앞둔 부모의 말로 물은 것(12/31). 「이유가」의 「유가」를 기름값으로 읽던 것도."""
        said = lambda q: aside.turned(q, lambda x: {"됨": True, "답": x, "알림": ""})  # noqa: E731
        for q, want in (("작년 겨울이랑 올 겨울 어디가 더 추워?", "올겨울 작년 겨울보다 추워?"), ("서울 1월에 눈 제일 많이 오는 날이 언제였어", "서울 1월에 눈 제일 많이 온 날이 언제였어"),
                        ("주말에 전기 덜 쓰는 이유가 뭐야?", "주말에 전기 덜 쓰는 건 왜 그래"), ("내일 새해인데 전기 덜 쓰겠지?", "내일 전기 덜 쓰겠지?"), ("설에 전기 확 줄어?", "설에 전기 줄어?")):
            self.assertEqual(said(q)["답"], want)
        cannot = lambda q: next((why for how, why in planner.CANNOT if re.search(how, q)), "")  # noqa: E731
        self.assertNotIn("원유", cannot("전기 덜 쓰는 이유가 궁금해"))
        self.assertIn("원유", cannot("유가 오르면 전기 덜 써?"))
        self.assertIsNone(said("내일 눈 오는 날이야?"))

    def test_only_one_of_two_places_is_counted(self):
        """「부평역이랑 강남역 어디가 더 붐벼」에, 재고 있는 강남역을 두고 모른다고 하던 것."""
        spot = lambda *a: [(a[0], frozenset({a[1]}))]  # noqa: E731
        town_ = SimpleNamespace(at={"부평동": [("동", frozenset({1}))], "부평": [("시군구", frozenset({1}))], "강남": [("시군구", frozenset({2}))]}, t=pd.DataFrame({"시도": ["인천", "서울"]}, index=[1, 2]),
                                find=lambda q: ([spot("시군구", 1)] + ([spot("시군구", 2)] if "강남" in q else []), ""), label=lambda *a, **k: "부평구")
        d = SimpleNamespace(town=town_, live={"seoul.json": {"곳": [["강남역", "보통", 1, 2, "", []]]}})
        got = topic.crowded("부평역이랑 강남역 어디가 더 붐벼", d, lambda q: {"됨": True, "답": q, "알림": ""})
        self.assertEqual(got["답"], "부평은 실시간 인구를 재는 곳이 없어 강남역만 답합니다. 지금 강남역 붐벼?")
        self.assertFalse(topic.crowded("부평역 지금 붐벼", d, None)["됨"])

    def test_same_day_last_year_is_a_like_day(self):
        """12월 31일을 364일 전인 1월 1일(공휴일)과 견주어 전기를 20% 더 쓴다고 하던 것(12/31)."""
        for d, want in ((date(2026, 12, 31), date(2025, 12, 31)), (date(2026, 12, 30), date(2025, 12, 31)), (date(2027, 1, 1), date(2026, 1, 1)), (date(2026, 11, 18), date(2025, 11, 19))):
            self.assertEqual(words.year_ago(d), want)
        s = pd.Series(50000., index=pd.date_range("2024-12-01", "2026-12-31 13:00", freq="h"))
        far = lambda q: words._than_last_year(q, date(2026, 12, 31), date(2026, 12, 31))  # noqa: E731
        self.assertIn("2026-12-31 비교 2025-12-31", far("오늘 전기 작년보다 많이 써?"))
        self.assertIn("2026-12-25 ~ 2026-12-31 비교 2025-12-26 ~ 2026-01-01", far("최근 일주일 전기 작년보다 많이 썼어?"))
        self.assertIn("2026-12-04 ~ 2026-12-31", far("전기 작년보다 많이 썼어?"))
        d = SimpleNamespace(demand=s)
        text = lambda *a: narrator.sentence({"종류": "비교", "시작": a[0], "끝": a[1], "비교_시작": a[2], "비교_끝": a[3]}, analyses.compare(d, *a)[0], [])  # noqa: E731
        self.assertIn("(12월 25일), 다른 쪽은 2일(12월 25일, 1월 1일)이라 그 차이도", text("2026-12-24", "2026-12-31", "2025-12-25", "2026-01-01"))
        self.assertNotIn("공휴일", text("2026-12-04", "2026-12-31", "2025-12-05", "2026-01-01"))
        self.assertIn("12월 25일은 공휴일이라", text("2026-12-25", "2026-12-25", "2026-12-30", "2026-12-30"))
        self.assertNotIn("공휴일", text("2026-11-02", "2026-11-08", "2025-11-03", "2025-11-09"))

    def test_today_against_a_day_last_year(self):
        """「작년 마지막 날이랑 오늘이랑 어디가 더 추워」를 가장 추운 곳으로, 「오늘 작년보다 추워?」를 자료가 없다고 답하던 것(12/31)."""
        day = date(2026, 12, 31)
        for q, want in (("작년 12월 31일이랑 오늘이랑 어디가 더 추워", day.replace(year=2025)), ("오늘이 작년보다 추워?", day.replace(year=2025)), ("2024년 12월 31일보다 오늘 추워?", day.replace(year=2024)), ("12월 31일에 서울 작년보다 추워?", day.replace(year=2025)), ("오늘 작년 1월 3일보다 추워?", date(2025, 1, 3))):
            got = versus._one_day(q, day)
            self.assertEqual((got[0][0], got[0][1]), ([day], [want]), q)
        self.assertEqual(versus._one_day("오늘 서울 작년 이날보다 추워?", day)[1], "서울 추워?")
        for q in ("작년보다 추워?", "어제 작년보다 추웠어?", "오늘 추워?", "작년 오늘 추웠어?"):
            self.assertIsNone(versus._one_day(q, day), q)
        w = pd.DataFrame({"기온": -2.0}, index=pd.date_range("2025-12-01", "2026-12-30"))
        d = SimpleNamespace(spots_ahead=pd.DataFrame(), sky=pd.DataFrame(), outlook=pd.DataFrame({"기온": [2.5]}, index=[pd.Timestamp(day)]), weather=w, spots=pd.DataFrame({"기온": [1.0]}, index=pd.MultiIndex.from_tuples([(pd.Timestamp("2026-12-30"), "서울")])))
        self.assertIn("오늘은 작년 12월 31일보다 4.5°C 따뜻할 것으로 예상합니다. 전국 평균기온은 2026년 12월 31일 2.5°C쯤, 2025년 12월 31일 -2.0°C입니다.", versus.weather("오늘이 작년보다 추워?", d, day)["답"])

    def test_new_year_bill_and_timetables(self):
        """설을 앞둔 어르신과 학생의 말로 물은 것(12/31)."""
        day = date(2026, 12, 31)
        for q in ("새해에 전기요금 올라?", "내년에 전기요금 오를까", "1월에 전기요금 인상돼?", "전기세 앞으로 오를까"):
            self.assertIn("2027년 1월부터 3월까지는 전기요금이 그대로입니다", bill.reply(q, day)["답"], q)
        for q in ("전기요금 작년보다 올랐어?", "1월에 전기요금 올랐어?", "내일 전기 도매가격 오를까", "새해에 공장 전기요금 올라?"):
            self.assertIsNone(bill.ahead(q, day), q)
        self.assertIsNone(bill.ahead("다음 달에 전기요금 오를까", date(2027, 4, 1)))
        self.assertIn("2027년 최저임금은", figures.wage("새해에 최저임금 받으면 월급 얼마", day)["답"])
        for q in ("내일 지하철 몇 시까지 해", "지하철 막차 몇 시야", "버스 언제 와"):
            self.assertIn("시간표는 자료에 없습니다", closed.reply(q, day)["답"], q)
        self.assertIn("공휴일(새해 첫날)", closed.reply("내일 지하철 몇 시까지 해", day)["답"])
        self.assertIn("몇 시에 열고 닫는지는", closed.reply("다이소 몇 시까지 해", day)["답"])
        for q in ("버스 정류장 많은 동네", "지하철 요금 얼마나 올랐어", "지하철 몇 시에 제일 붐벼", "스타벅스 많은 동네", "버스 몇 대 있어"):
            self.assertIsNone(closed.reply(q, day), q)

    def test_side_talk_of_the_old_and_the_out_goers(self):
        self.assertEqual([words.typo(q) for q in ("인구 제일 빨리 주는 데가 어디야", "사람 제일 많이 느는 구", "월급 많이 주는 회사", "상 주는 곳")],
                         ["인구 제일 빨리 줄어든 데가 어디야", "인구 제일 많이 늘어난 구", "월급 많이 주는 회사", "상 주는 곳"])
        d = SimpleNamespace(town=SimpleNamespace(at={"정읍": 1, "부평": 1}))
        self.assertEqual([aside.kin(q, d) for q in ("할머니 댁이 정읍인데 거기 눈 왔어?", "집이 부평인데 추워?", "우리 동네 부평인데 치킨집 몇 개야", "집이 부평인데 직장은 강남이야")],
                         ["정읍 눈 왔어?", "부평 추워?", "부평 치킨집 몇 개야", "집이 부평인데 직장은 강남이야"])
        said = lambda q: {"됨": True, "답": q, "알림": "", "한줄": q, "본문": [], "줄": [], "그래프": []}  # noqa: E731
        self.assertEqual(aside.outing("일요일 낮에 등산 가도 될까 춥나", said)["답"], "일요일 낮에 추워?")
        self.assertEqual(aside.outing("내일 골프 쳐도 될까 추울까", said)["답"], "내일 추워?")
        self.assertIn("서울 값으로 답합니다. 오늘 저녁에 서울 많이 추워?", aside.turned("오늘 저녁에 한강 나가려는데 많이 추워?", said)["답"])
        for q in ("한강공원 지금 붐벼?", "한강 근처 아파트 비싸?"):
            self.assertIsNone(aside.turned(q, said), q)
        self.assertEqual(aside.sunrise_too("내일 정동진 해 뜨는 시간이랑 날씨", said)["답"], "내일 정동진 해 뜨는 시각 내일 정동진 날씨 어때?")
        self.assertIsNone(aside.sunrise_too("내일 정동진 해 뜨는 시간", said))
        self.assertIn("오전 7시 47분", sun.reply("내일 아침 서울 해 몇 시에 떠", date(2026, 12, 31))["답"])

    def test_last_night_of_the_year(self):
        """12월 31일 저녁에 자취생, 부모, 투자자의 말로 물은 것."""
        day = date(2026, 12, 31)
        typo = lambda q: bill.reply(words.typo(q), day)  # noqa: E731
        for q in ("한 달에 전기 200 쓰면 얼마야", "혼자 사는데 한 달 전기 200 쓰면 요금 얼마", "전기 한 달 200 정도 쓰면 얼마"):
            self.assertIn("200kWh를 쓰면 전기요금은", typo(q)["답"], q)
        for q in ("2024년에 전기 얼마나 썼어?", "작년에 전기 2024 썼어?", "전기 2025 쓰면 얼마"):
            self.assertEqual(words.typo(q), q)
        self.assertEqual([words.typo(q) for q in ("인구 젤 많은 구", "카페 제일 만은 동네", "나만은 추워")], ["인구 제일 많은 구", "카페 제일 많은 동네", "나만은 추워"])

        def turn(q):
            for t in aside.TURN[38:43]:
                q = re.sub(t[0], t[1], q)
            return " ".join(q.split())
        self.assertEqual([turn(q) for q in ("밤에 애가 열나는데 수원에 문 연 데 있어?", "아이가 아픈데 부평구 병원 어디", "병원 가까운 아파트가 비싸?", "아이 많은 동네 병원 몇 개야", "새해 첫날 공장 쉬면 전기 얼마나 줄어?", "공장 많은 동네", "연말에 서울에서 제일 안 붐비는 데")],
                         ["밤에 수원에 문 연 소아과 있어?", "부평구 문 연 소아과 어디", "병원 가까운 아파트가 비싸?", "아이 많은 동네 병원 몇 개야", "새해 첫날 전기 얼마나 줄어?", "공장 많은 동네", "지금 서울에서 제일 안 붐비는 데"])

        self.assertIn(("요즘 기름값 올랐어?", "내일 부산 날씨 어때?"), [tuple(re.sub(t[0], t[1], q) for q, t in zip(("요즘 유가 올랐어?", "내일 부산 등산하기 좋은 날씨야?"), (aside.TURN[42], aside.TURN[41])))])
        d = {"날": "2026-12-29", "출처": "", "종목": {"삼성전자": ["KOSPI", 181100, 10587611, 1.1, -33.5, 51.5, 130.7]}, "주": {"시작": "2026-12-28", "지난주 끝": "2026-12-24", "그 앞 주 끝": "2026-12-18", "변화": {"삼성전자": [-1.4, 2.0]}}}
        late = "자료는 12월 29일까지 있고, 그 뒤의 값은 하루나 이틀 뒤에 들어옵니다. "
        self.assertTrue(facts.stock("삼성전자 오늘 올랐어?", d)["답"].startswith("삼성전자는 이번 주 들어 12월 29일까지 1.4% 떨어졌습니다. " + late))
        d["하루"] = {"앞 거래일": "2026-12-28", "변화": {"삼성전자": 0.6}}
        self.assertTrue(facts.stock("삼성전자 어제 올랐어?", d)["답"].startswith("삼성전자는 12월 29일에 그 앞 거래일보다 0.6% 올라 181,100원으로 마쳤습니다. " + late))
        for q in ("삼성전자 내일 오를까?", "삼성전자 주가 얼마야?", "삼성전자 한 달 하루도 안 빠지고 올랐어?"):
            self.assertNotIn(late, facts.stock(q, d)["답"], q)

        d = SimpleNamespace(town=SimpleNamespace(at={"부천": 1}))
        said = lambda q: {"됨": True, "답": q, "알림": "", "한줄": q, "본문": [], "줄": [], "그래프": []}  # noqa: E731
        self.assertEqual(aside.answer("새해에 이사 가는데 부천 아파트 전세 얼마야", d, said, said, day)["답"], "부천 아파트 전세 얼마야")
        self.assertEqual(web._said_once({"답": "전국 평균은 -0.0°C이고 부산은 -0.4°C, 변화는 -0.0%입니다."})["답"], "전국 평균은 0.0°C이고 부산은 -0.4°C, 변화는 0.0%입니다.")

    def test_early_january(self):
        """해가 막 바뀐 때. 2027년 1월 1일과 2일의 자료로 12월 31일에 미리 물어본 것."""
        d, new = full(), date(2027, 1, 2)
        idx = pd.date_range("2026-12-27", "2027-01-02 17:00", freq="h")
        d.demand = pd.concat([d.demand[:"2026-12-26"], pd.Series(70000.0, idx)])
        d.smp = pd.concat([d.smp, pd.DataFrame({"SMP": 130.0, "예측수요": 61000.0}, index=idx)])
        days_ = pd.date_range("2025-01-01", "2027-01-01")
        d.weather = pd.DataFrame({"기온": [t.month - 12.0 if t.year == 2025 else t.month - 10.0 for t in days_], "일조": 5.0}, index=days_)
        d.weather.loc["2026-01-22", "기온"] = -20.0
        say = lambda q, day=new: web.reply(q, d, day)["답"]  # noqa: E731
        self.assertIn("2026년 12월 전국 평균기온은 2.0°C", say("12월 평균기온"))  # 2027년 12월로 읽어 자료가 없다고 하던 것
        self.assertIn("2026년 12월은 2025년 12월보다 평균 2.0°C 덜 추웠습니다", say("12월 작년보다 추웠어?"))
        self.assertIn("2026년 12월 1일~2027년 1월 1일은", say("이번 겨울 작년보다 추워?"))
        self.assertNotIn("2027년 12월", say("12월 25일 날씨"))
        cold = say("올해 제일 추웠던 날")
        self.assertTrue(cold.startswith("올해는 이제 막 시작해 아직 자료가 모자랍니다. 지난해로 답합니다."), cold)
        self.assertIn("2026년 1월 22일", cold)
        self.assertIn("지난해로 답합니다. 2026년에 전기를 가장 많이 쓴 때는", say("올해 전기 제일 많이 쓴 날"))
        self.assertIn("올해 1월 1일~1월 2일에는 2026년 1월 1일~1월 2일보다", say("올해랑 작년 전기 비교"))  # 며칠을 지난해 전체와 견주던 것
        self.assertTrue(say("지난달 전기 얼마나 썼어", date(2027, 1, 1)).startswith("2026년 12월 전국에서"))
        self.assertTrue(say("연말에 전기 얼마나 썼어").startswith("2026년 12월 25일~12월 31일"))
        self.assertIn("1월 1일~1월 2일", say("2027년 전기 사용량"))

    def test_new_year_words(self):
        eve, first = date(2026, 12, 31), date(2027, 1, 1)
        for q in ("새해 첫 출근날 추워?", "새해 첫 월요일 추워?", "새해 첫 평일에 추워?"):  # 쉬는 날인 1월 1일로 답하던 것
            self.assertIn("1월 4일", words.new_day(q, eve), q)
        self.assertEqual(words.new_day("새해 첫날 추웠어?", first), "오늘 추웠어?")
        for q in ("새해 첫날 여는 약국", "2026년 1월 1일 날씨", "1월 1일부터 전기"):
            self.assertEqual(words.new_day(q, first), q)
        self.assertEqual(words.new_day("새해 첫 출근날 추워?", TODAY.replace(month=6)), "새해 첫 출근날 추워?")
        self.assertIn("첫 평일은 1월 4일(월)입니다", days.reply("새해 첫 출근 언제야", eve)["답"])
        self.assertEqual(sun.when("1월 1일 일출 몇 시야", date(2027, 1, 2), gone=30)[0], first)  # 이틀 지나면 2028년으로 답하던 것
        self.assertEqual(sun.when("3월 1일 일출", eve)[0], date(2027, 3, 1))
        self.assertEqual(planner._periods("12월", date(2027, 1, 2), first), [(date(2026, 12, 1), eve)])
        self.assertEqual(planner._periods("1월 5일", date(2027, 1, 2), first), [(date(2027, 1, 5),) * 2])
        self.assertEqual(planner._periods("3월에 더울까", date(2027, 1, 2), first), [(date(2027, 3, 1), date(2027, 3, 31))])

    def test_index_before_the_first_trading_day(self):
        a = {"됨": True, "답": "코스피는 올해 들어 24.3% 올랐습니다.", "표": ["| 올해 | 24.3% |"]}
        got = money.last_year(a, "2026-12-30", date(2027, 1, 1))
        self.assertEqual(got["답"], "올해 거래된 값은 아직 자료에 없어 지난해로 답합니다. 코스피는 2026년 들어 24.3% 올랐습니다.")
        self.assertEqual(got["표"], ["| 2026년 | 24.3% |"])
        self.assertIs(money.last_year(a, "2027-01-04", date(2027, 1, 5)), a)
        x = {"날": "2026-12-30", "종가": 5200.0, "달마다": {"2025-12": 4000.0, "2026-12": 5200.0}}
        self.assertIn("지난해 마지막 거래일인 2026-12-30에 5,200.00", money.year_end("코스피", x, "코스피 작년 마지막 날 얼마로 끝났어", date(2027, 1, 2)))
        self.assertIn("아직 들어오지 않았습니다", money.year_end("코스피", x | {"날": "2026-12-29"}, "코스피 작년 마지막 날 얼마로 끝났어", date(2027, 1, 1)))

    def test_party_goer_factory_and_home_hunter(self):
        """12월 31일 저녁에 물은 스무 개 가운데 어긋난 것."""
        self.assertIn("전기를 가장 많이 쓴 때를 비교하면 2025년에는", self.answer("작년 피크랑 올해 피크 비교")["한줄"])  # 평균으로 답하던 것
        for q in ("올해랑 작년 전기 비교", "전기 비중"):  # 「전기 비」를 전기요금으로 읽던 것
            self.assertIsNone(re.search(prices.BILL, q), q)
        self.assertTrue(re.search(prices.BILL, "전기비 얼마나 올랐어"))
        self.assertIn("50만원", words.typo("월세 50으로 살 만한 데 대전"))
        self.assertIn("24평 아파트 얼마야", words.typo("청주에서 24평 사려면 얼마"))
        self.assertIn("공기 어때", words.typo("부산 요새 공기 왜이래"))
        eve = date(2026, 12, 31)
        for q in ("기름값 한 달 새 내렸어?", "한달 동안 휘발유값 얼마나 올랐어"):  # 한 주 전과만 견주던 것
            self.assertEqual(oil.back(eve, q, eve), ("한 달 전", ["2026-11-30"]), q)
        self.assertEqual(oil.back(eve, "일주일 동안 기름값", eve), ("한 주 전", ["2026-12-24"]))

    def test_hours_already_gone_mean_tomorrow(self):
        """밤 10시에 물은 「새벽 3시 서울 몇 도야」를 지나간 오늘 새벽으로 답하던 것."""
        night, noon = datetime(2026, 12, 31, 22, 30), datetime(2026, 12, 31, 13, 0)
        for q, want in (("야간 근무인데 새벽 3시 서울 몇 도야", "야간 근무인데 내일 새벽 3시 서울 몇 도야"), ("아침에 서울 추워?", "내일 아침에 서울 추워?"), ("출근길 눈 와?", "내일 출근길 눈 와?"),
                        ("서울 오후 2시 기온", "서울 내일 오후 2시 기온"), ("아침에 안개 껴?", "내일 아침에 안개 껴?")):
            self.assertEqual(words.coming_hour(q, night), want)
        for q in ("오늘 아침 서울 추웠어?", "밤 11시 인천 몇 도", "밤 12시 서울 기온", "밤에 추워?", "퇴근인데 대전 많이 추워?", "아침에 전기 얼마나 써", "모레 아침 추워?", "아침마다 추워", "아침에 추웠어?", "겨울 아침 기온", "강남 출근하기 좋은 동네"):
            self.assertEqual(words.coming_hour(q, night), q)
        for q in ("이틀 뒤 아침 서울 추워?", "열흘 뒤 서울 아침에 추워?", "3일 후 아침 추워?"):  # 밤에 물으면 내일부터의 아침을 늘어놓던 것
            self.assertEqual(words.coming_hour(q, night), q)
        self.assertEqual(words.coming_hour("저녁에 추워?", noon), "저녁에 추워?")
        self.assertEqual(words.coming_hour("아침에 나가서 저녁에 오는데 추워?", noon), "아침에 나가서 저녁에 오는데 추워?")

    def test_this_year_of_stocks(self):
        eve = date(2026, 12, 31)
        self.assertEqual(words.this_year("2026년 코스피", eve), "올해 코스피")
        for q in ("2025년 코스피", "2026년 3월 코스피", "2025년이랑 2026년 코스피", "2026년 전기 사용량", "2026년부터 코스피"):
            self.assertEqual(words.this_year(q, eve), q)

    def test_a_year_in_review(self):
        eve = date(2026, 12, 31)
        for q, y in (("2026년 한 해 요약해줘", 2026), ("올해 어땠어", 2026), ("작년 정리해줘", 2025), ("2023년에 무슨 일 있었어?", 2023), ("올 한 해 돌아보기", 2026)):
            self.assertEqual(recap.year(q, eve), y, q)
        for q in ("올해 날씨 어땠어", "올해 전기 요약", "올해 삼성전자 어땠어", "올해랑 작년 요약", "올해 서울 어땠어", "2026년 전기 사용량"):
            self.assertIsNone(recap.year(q, eve), q)
        asked = []

        def ask(q):
            asked.append(q)
            return {"됨": "아파트" not in q, "한줄": f"{q}의 답입니다.", "본문": ["평균기온은 14.2°C였습니다.", "다른 말입니다."], "출처": "기상청"}
        r = recap.reply("올해 어땠어", SimpleNamespace(demand=pd.Series(dtype=float)), ask, date(2027, 1, 5))  # 며칠뿐인 해는 돌아볼 것이 없다
        self.assertTrue(r["답"].startswith("올해는 이제 막 시작해 지난해로 답합니다. 2026년을 7가지로 돌아봅니다."), r["답"])
        self.assertTrue(all("올해" not in q for q in asked), asked)
        self.assertNotIn("다른 말", r["답"])
        self.assertNotIn("아파트", r["답"])
        self.assertEqual(len(r["본문"]), 7)

    def test_snow_that_fell_today(self):
        """「천안 눈 많이 왔나」에 어제만 답하면 오늘 온 눈을 안 왔다고 하게 된다."""
        def ask(q):
            return {"됨": True, "알림": "", "한줄": f"{q}의 답입니다.", "본문": ["확률은 80%입니다.", "최저기온은 -6.4°C입니다."]}
        for q in ("천안 눈 많이 왔나", "오늘 천안 눈 왔어?", "아까 천안에 눈 왔나요"):
            r = aside.came(q, ask)
            self.assertEqual((r["한줄"], r["본문"]), ("오늘 천안 눈 와?의 답입니다.", ["확률은 80%입니다.", "어제 천안 눈 왔어?의 답입니다."]), q)
        for q in ("어제 천안 눈 왔어?", "올해 눈 왔어?", "12월에 서울 눈 왔어?", "눈 많이 왔던 날", "크리스마스에 눈 왔어?", "서울에 눈 언제 왔어?", "지난주 비 왔어?"):
            self.assertIsNone(aside.came(q, ask), q)

    def test_commute_and_bill_shock(self):
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        for q, want in (("광명에서 출퇴근하기 좋은 동네", "광명 지하철역 가까운 동네는?"), ("인천 교통 편한 동네 추천", "인천 지하철역 가까운 동네는?")):
            self.assertTrue(aside.by_rail(q, ask)["답"].endswith(f"지하철역이 가까운 동네로 답합니다. {want}"), q)
        self.assertFalse(aside.by_rail("강남 출근하기 좋은 동네", ask)["됨"])  # 다닐 곳만 말했다
        self.assertIsNone(aside.by_rail("아이 키우기 좋은 동네", ask))
        for q in ("1월에 전기요금 폭탄 맞을까", "전기요금 왜 이렇게 많이 나왔어", "겨울에 전기요금 많이 나와?"):
            self.assertIn("300kWh를 쓰면 57,760원", bill.reply(q, date(2026, 12, 31))["답"], q)
        for q in ("전기요금 왜 올랐어", "작년보다 전기요금 많이 나왔어", "공장 전기요금 많이 나와?"):
            self.assertIsNone(bill.scare(q, date(2026, 12, 31)), q)

    def test_hottest_month_and_christmas(self):
        """「서울에서 몇 월에 제일 더웠어」를 어제 날씨로, 「크리스마스보다 새해가 더 추워?」를 내일만으로 답하던 것."""
        eve, t = date(2026, 12, 31), pd.date_range("2025-01-01", "2026-12-30")
        d = replace(self.data, weather=pd.DataFrame({"기온": [30.0 if x.month == 8 else -5.0 if x.month == 2 else float(x.month) for x in t]}, index=t))
        for q in ("올해 가장 더웠던 달은?", "올해 몇 월이 제일 더웠어", "제일 더운 달이 언제야"):
            self.assertIn("2026년에 전국에서 가장 더웠던 달은 8월입니다. 평균기온이 30.0°C", years.month(q, d, eve)["답"], q)
        self.assertIn("2025년에 전국에서 가장 추웠던 달은 2월", years.month("2025년 몇 월이 제일 추웠어", d, eve)["답"])
        self.assertIn("최근 1년(2025년 6월부터 2026년 5월까지)", years.month("몇 월이 제일 더웠어", d, date(2026, 6, 10))["답"])
        for q in ("올해 가장 더웠던 날은?", "이번 달 제일 추웠던 날", "올해 비 가장 많이 온 달은?", "전기 제일 많이 쓴 달", "올해 8월 중 제일 더웠던 날"):
            self.assertIsNone(years.month(q, d, eve), q)
        for q, name in (("크리스마스보다 새해가 더 추워?", "새해"), ("12월 25일보다 내일 더 추워?", "내일"), ("1월 1일이 12월 25일보다 추워?", "1월 1일")):
            (new, old, called, _), _ = versus._than_day(q, eve)
            self.assertEqual((new, old), ([date(2027, 1, 1)], [date(2026, 12, 25)]), q)
            self.assertTrue(called.startswith(name), q)
        for q in ("작년 12월 25일보다 오늘 추워?", "크리스마스에 추웠어?", "어제보다 내일 추워?", "8월 1일보다 내일 추워?"):
            self.assertIsNone(versus._than_day(q, eve), q)

    def test_last_year_asked_in_january(self):
        """새해가 되면 「작년」은 막 끝난 한 해다. 「넣지 못했습니다」라고 하거나 마지막 한 달만 답하던 것."""
        jan, months = date(2027, 1, 1), [f"{y}{m:02d}" for y in (2025, 2026) for m in range(1, 13) if (y, m) <= (2026, 11)]
        row = lambda unit, now, was: {"단위": unit, "때": "월", "전국": {t: now if t[:4] == "2026" else was for t in months}}  # noqa: E731
        sheet = {"본 날": "2027-01-01", "지표": {"실업률": row("%", 3.0, 2.0), "수출": row("억달러", 100.0, 80.0), "수입": row("억달러", 60.0, 70.0),
                                              "교통사고 사망자": {"단위": "명", "때": "년", "전국": {"2024": 2521, "2025": 2549}}}}
        say = lambda q, day=jan: figures.reply(q, SimpleNamespace(live={figures.SHEET: sheet}, town=None), day)["답"]  # noqa: E731
        self.assertIn("2026년 실업률은 1월부터 11월까지 평균 3.0%입니다. 2025년 같은 때(2.0%)보다 1.0%p 올랐습니다", say("작년 실업률"))
        self.assertIn("2026년 수출은 1월부터 11월까지 모두 1,100억 달러입니다. 2025년 같은 때(880억 달러)보다 25.0% 늘었습니다", say("작년 수출 얼마나 했어"))
        self.assertIn("2026년 무역수지는 1월부터 11월까지 440억 달러 흑자입니다. 수출은 1,100억 달러, 수입은 660억 달러입니다", say("작년 무역수지"))
        self.assertIn("2025년 무역수지는 120억 달러 흑자입니다", say("2025년 무역수지"))
        self.assertTrue(say("작년 교통사고 사망자").startswith("2026년 값은 아직 나오지 않아 가장 최근인 2025년 값으로 답합니다. 2025년 교통사고 사망자는 2,549명"))
        self.assertTrue(say("올해 실업률").startswith("2026년 11월 실업률은"))
        self.assertTrue(say("2026년 실업률", date(2026, 12, 29)).startswith("2026년 11월 실업률은"))  # 아직 그해일 때는 요즘 값
        with mock.patch.object(money, "now_kst", return_value=datetime(2027, 1, 1, 9)):
            self.assertTrue(money.home("작년 인천 집값 얼마나 올랐어", NATION)["답"].startswith("지난해 한 해는 최근 1년과 거의 겹쳐, 1년 사이의 변화로 답합니다. 인천"))
        with mock.patch.object(money, "now_kst", return_value=datetime(2026, 6, 1, 9)):
            self.assertTrue(money.home("작년 인천 집값 얼마나 올랐어", NATION)["답"].startswith("「작년」은 답에 넣지 못했습니다"))

    def test_peak_of_a_year(self):
        months = {f"{y}-{m:02d}": 1000.0 + y + (500 if m == 6 else -500 if m == 2 else 0) for y in (2025, 2026) for m in range(1, 13)}
        x = {"날": "2026-12-29", "종가": 3026.0, "처음": "2020-01-02", "달마다": months, "1년 최고 날": "2026-06-22", "1년 최고": 3999.0, "1년 최저 날": "2026-02-03", "1년 최저": 2400.0,
             "통틀어 최고": ["2026-06-22", 3999.0], "통틀어 최저": ["2020-03-19", 1457.64]}
        self.assertIn("코스피가 2026년에 가장 높았던 날은 2026-06-22, 3,999.00입니다", money.peak_of("코스피", x, False, 2026)["답"])
        self.assertIn("코스피가 2020년에 가장 낮았던 날은 2020-03-19", money.peak_of("코스피", x, True, 2020)["답"])
        self.assertIn("코스피가 2025년에 가장 높았던 때는 6월이고, 그달 마지막 날 3,525.00으로 마쳤습니다", money.peak_of("코스피", x, False, 2025)["답"])
        self.assertIsNone(money.peak_of("코스피", x, False, 2020))  # 그해의 최고는 모른다
        late = x | {"날": "2027-02-20", "통틀어 최고": ["2027-02-01", 4100.0]}
        self.assertIn("가장 높았던 때는 6월이고", money.peak_of("코스피", late, False, 2026)["답"])  # 최근 1년에 그해의 1월이 빠졌다
        jan = date(2027, 1, 1)
        for q, y in (("작년 코스피 최고점", 2026), ("재작년 코스피 최고점", 2025), ("2024년 코스닥 최저점", 2024), ("올해 코스피 최고점", None), ("작년부터 최고점", None), ("작년 3월 최고점", None), ("2년 전 최고점", None)):
            self.assertEqual(money.said_year(q, jan), y, q)

    def test_first_trading_day(self):
        jan = date(2027, 1, 1)
        for q, said in (("올해 첫 거래일 언제야", "2027년 첫 거래일은 1월 4일(월)입니다. 이날은 보통 한 시간 늦은"), ("올해 첫 주식시장 언제 열어", "2027년 첫 거래일은 1월 4일(월)"), ("작년 마지막 거래일 언제였어", "2026년 마지막 거래일은 12월 30일(수)이었습니다. 정규"),
                        ("내년 첫 거래일은?", "2028년 첫 거래일은 1월 3일(월)")):
            self.assertTrue(closed.reply(q, jan)["답"].startswith(said), closed.reply(q, jan)["답"])
        self.assertTrue(closed.edge("새해 첫 거래일 언제야", date(2026, 12, 31))["답"].startswith("2027년 첫 거래일은"))
        for q in ("작년 마지막 거래일 코스피 얼마", "첫 거래일 추워?", "마지막 거래일 종가"):
            self.assertIsNone(closed.edge(q, jan), q)

    def test_whole_month_ahead(self):
        """「이번 달 날씨 어떨까」는 모르는 말이라 거절하고, 「올해 여름 더울까」는 이번 주의 추위로 답하던 것."""
        jan, seen = date(2027, 1, 1), []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        for q, want in (("이번 달 날씨 어떨까", "앞으로 2주 날씨 어때?"), ("이번 달 부산 날씨 어떨 것 같아", "앞으로 2주 부산 날씨 어때?"), ("1월 추울까", "앞으로 2주 날씨 어때?"), ("올겨울 어떨까", "앞으로 2주 날씨 어때?"),
                        ("이번 달 날씨 어때", "앞으로 2주 날씨 어때?"), ("이번 달 언제 제일 추울까", "앞으로 2주 날씨 어때?"), ("1월에 강릉 눈 올까", "앞으로 열흘 강릉 눈 와?"), ("이번 달 비 많이 올까", "앞으로 열흘 비 와?"),
                        ("부산 올여름 얼마나 더울까", "부산 지난여름 날씨 어땠어?"), ("이번 달 전기 많이 쓸까", "앞으로 2주 전기 얼마나 쓸까")):
            self.assertIn("두 주 뒤까지만" if "열흘" not in want else "열흘 뒤까지만", aside.long_sky(words.typo(q), jan, ask)["답"], q)
            self.assertEqual(" ".join(seen[-1].split()), want, q)
        for q in ("내일 날씨 어떨까", "올해 집값 오를까", "1월 전기 많이 쓸까", "올겨울 작년보다 추울까", "이번 달 도매가격 오를까", "1월 3일 추울까", "새해 첫날 추울까", "2월 추울까", "올겨울 추워?"):
            self.assertIsNone(aside.long_sky(words.typo(q), jan, ask), q)
        self.assertIsNone(aside.long_sky("이번 달 날씨 어때", date(2027, 1, 20), ask))  # 지난 날이 있으면 그것으로 답한다
        for q, want in (("내일 날씨 어떨까", "내일 날씨 어때"), ("다음 주 부산 날씨 어떨 것 같아", "다음 주 부산 날씨 어때"), ("서울 집값 어떨까?", "서울 집값 어떻게 될까?"), ("삼성전자 앞으로 어떨까?", "삼성전자 앞으로 어떨까?")):
            self.assertEqual(words.typo(q), want)

    def test_when_spring_comes(self):
        """「봄 언제 와」에 지난봄의 전기 사용량으로 답하던 것."""
        jan = date(2027, 1, 1)
        r = usual.season("봄 언제 와?", self.data, jan)
        self.assertRegex(r["답"], r"^봄은 보통 [23]월 \d+일 무렵에 시작됩니다\. 오늘부터 \d+일쯤 남았습니다")
        self.assertIn("5°C 이상으로 올라가", r["답"])
        self.assertRegex(usual.season("겨울 언제 끝나?", self.data, jan)["답"], r"^겨울은 보통 [23]월 \d+일 무렵에 끝나고 봄이 시작됩니다")
        self.assertIn("지금은 이미 겨울입니다", usual.season("겨울 언제 와", self.data, jan)["답"])
        self.assertIn("20°C 아래로 내려가", usual.season("여름 언제 끝나", self.data, jan)["답"])
        self.assertNotIn("지금은 이미", usual.season("가을 언제 와", self.data, date(2027, 8, 1))["답"])
        for q in ("봄 전기 언제 제일 적게 써", "겨울에 언제 제일 추워?", "지난봄 언제 제일 더웠어", "봄 되면 전기 덜 써?", "축제 언제 해"):
            self.assertIsNone(usual.season(q, self.data, jan), q)

    def test_new_year_greeting(self):
        for q in ("새해 복 많이 받아", "새해 복 많이 받으세요!", "안녕 새해 복 많이 받아", "해피 뉴 이어"):
            self.assertIn("새해 복 많이 받으세요", talk.reply(q, self.data, date(2027, 1, 1))["답"], q)
        self.assertIn("성탄", talk.reply("메리 크리스마스", self.data, date(2026, 12, 25))["답"])

    def test_home_of_someone_and_after_the_break(self):
        """「할머니 댁 전주 내일 길 미끄러울까」에 예순 넘은 사람 수로 답하던 것."""
        towns = SimpleNamespace(town=SimpleNamespace(at={"전주": 1, "광주": 1, "부산": 1}))
        for q, want in (("할머니 댁 전주 내일 길 미끄러울까", "전주 내일 길 미끄러울까"), ("시댁 광주 내일 눈 와?", "광주 내일 눈 와?"), ("친정 집값 올랐어?", "친정 집값 올랐어?"),
                        ("내일 부산 어때?", "내일 부산 날씨 어때?"), ("부산 이번 주말 어떨까", "이번 주말 부산 날씨 어때?"), ("부산 어때?", "부산 어때?"), ("내일 코스피 어때?", "내일 코스피 어때?")):
            self.assertEqual(aside.kin(q, towns), want)
        jan = date(2027, 1, 1)
        for q, want in (("연휴 끝나고 월요일 출근길 추워?", "월요일 출근길 추워?"), ("연휴 끝나고 추워?", "1월 4일 추워?"), ("설 연휴 끝나고 추워?", "설 연휴 끝나고 추워?")):
            self.assertEqual(words.this_break(q, jan), want)

    def test_month_said_with_the_heating_bill(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        aside.heating("2월 난방비 걱정인데 추워?", ask)
        self.assertEqual(seen[-1], "2월 추워?")
        self.assertIn("두 주보다 먼", aside.far_month("2월 추워?", date(2027, 1, 1), ask)["답"])
        self.assertEqual(seen[-1], "2026년 2월 평균기온은?")
        self.assertIsNone(aside.far_month("8월에 더워?", date(2027, 1, 1), ask))
        for q in ("2026년에 문 닫은 회사 많아?", "요즘 망하는 회사 많아?"):
            self.assertIn("문을 닫았는지는 자료에 없습니다", planner.cannot(q)[1] if isinstance(planner.cannot(q), tuple) else str(planner.cannot(q)), q)

    def test_dearest_day_on_new_years_day(self):
        """1월 1일에 「올해 휘발유 제일 비쌌던 때」를 물으면 고를 값이 없어 멈추던 것. 답을 못 하면 web이 지난해로 다시 묻는다."""
        days = pd.date_range("2026-06-03", "2026-12-31").strftime("%Y-%m-%d")
        s = {"나라": {d: [1900.0 if d == "2026-06-10" else 1800.0] * len(oil.KINDS) for d in days}}
        self.assertFalse(oil.peak("올해 휘발유 제일 비쌌던 때", s, oil.KINDS[0], date(2027, 1, 1))["됨"])
        got = oil.peak("작년 휘발유 제일 비쌌던 때", s, oil.KINDS[0], date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("2026년 6월 3일 앞의 값은 아직 다 받지 못해 그 뒤의 값으로 답합니다. "), got)
        self.assertIn("2026년 6월 10일", got)

    def test_company_names_with_a_space(self):
        """「LS ELECTRIC 주가」에 LS의 주가로, 「삼성전기 1년 새 얼마나 올랐어」에 전국의 전기 사용량으로 답하던 것."""
        names = ["LS", "LS ELECTRIC", "CJ", "CJ ENM", "CJ제일제당", "CJ제일제당 우", "NHN", "NHN KCP", "JYP Ent.", "신세계", "신세계 I&C", "삼성전기", "제룡전기", "메타랩스", "타이거일렉", "하나마이크론", "알테오젠", "태양", "삼성전자"]
        stocks = {k: ["KOSPI", 1000 + i, 5000, 1.0, 2.0, 3.0, 4.0, 5.0] for i, k in enumerate(names)}
        for q, want in (("LS ELECTRIC 주가", ["LS ELECTRIC"]), ("ls electric은 얼마", ["LS ELECTRIC"]), ("LS일렉트릭 주가", ["LS ELECTRIC"]), ("LS 주가", ["LS"]), ("CJ ENM이랑 CJ 주가", ["CJ ENM", "CJ"]), ("CJ제일제당 우 주가", ["CJ제일제당 우"]), ("CJ제일제당 우리 회사 주가", ["CJ제일제당"]),
                        ("NHN KCP 주가", ["NHN KCP"]), ("JYP Ent. 주가", ["JYP Ent."]), ("jyp 주가", ["JYP Ent."]), ("신세계 I&C 주가", ["신세계 I&C"]), ("신세계 주가", ["신세계"])):
            self.assertEqual(facts.named(q, stocks), want, q)
        for q, want in (("삼성전기 1년 새 얼마나 올랐어", "삼성전기 주가 1년 새 얼마나 올랐어"), ("삼성전기랑 제룡전기 중에 뭐가 더 올랐어", "주가 삼성전기랑 제룡전기 중에 뭐가 더 올랐어"), ("삼성전기 요금 얼마", "삼성전기 요금 얼마"), ("삼성전자 얼마야", "삼성전자 얼마야"), ("전기 얼마나 올랐어", "전기 얼마나 올랐어")):
            self.assertEqual(facts.as_share(q, stocks), want)
        self.assertEqual(facts.as_share("알테오젠 얼마야", stocks, True), "알테오젠 주가 얼마야")
        self.assertEqual(facts.as_share("태양 어때", stocks, True), "태양 어때")
        live = SimpleNamespace(live={facts.STOCKS: {"종목": stocks, "날": "2026-12-29"}})
        for q in ("메타랩스 주가", "타이거일렉 주가", "하나마이크론 주가"):
            self.assertIsNone(etf.reply(q, live, date(2027, 1, 1)), q)

    def test_sky_said_before_the_day(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        for q, want in (("서울 하늘 내일", "내일 서울 하늘 어때?"), ("부산 하늘 내일 어때", "내일 부산 하늘 어때?"), ("내일 하늘 부산", "내일 부산 하늘 어때?"), ("오늘 점심에 나들이 가려는데 여수 바람 세?", "오늘 여수 바람 세?")):
            self.assertTrue(aside.turned(q, ask)["됨"], q)
            self.assertEqual(seen[-1], want)

    def test_first_sun_that_already_rose(self):
        got = sun.reply("새해 첫 해 어디서 제일 먼저 떴어", date(2027, 1, 1))["답"]
        self.assertIn("해가 가장 먼저 뜬 곳은 독도입니다(오전 7시 26분)", got)
        self.assertIn("먼저 뜨는 곳은", sun.reply("내일 해 어디서 제일 먼저 떠", date(2027, 1, 1))["답"])

    def test_deposit_and_price_from_different_homes(self):
        """84㎡의 전세가 매매보다 비싸게 나오면서 전세가율은 60%대인 구가 있다. 까닭을 함께 말한다."""
        self.assertIn("전세가 매매보다 높습니다. 팔린 집과 전세로 나온 집이 서로 달라", money.apart({"84㎡(만원)": 30000, money.LEASE: 33000, "전세가율(%)": 65.0}))
        self.assertIn("전세가 매매의 40%입니다", money.apart({"84㎡(만원)": 50000, money.LEASE: 20000, "전세가율(%)": 66.0}))
        for p in ({"84㎡(만원)": 50000, money.LEASE: 33000, "전세가율(%)": 65.0}, {"84㎡(만원)": 50000, money.LEASE: None, "전세가율(%)": 65.0}, {}):
            self.assertEqual(money.apart(p), "")

    def test_how_much_and_against_the_usual(self):
        """「어제 전기 얼마나 썼어? 평소보다 많아?」에 앞의 물음을 빼놓던 것."""
        f = {"이상 시간": 0, "공휴일(정상) 시간": 0, "전체 시간": 24, "평소보다(%)": 2.3, "평균": 72132}
        st = {"종류": "이상", "시작": "2026-12-31", "끝": "2026-12-31"}
        got = narrator.sentence(st, f | {"물은 말": "어제 전기 얼마나 썼어 평소보다 많아"}, [""])
        self.assertIn("평균 72,132MW입니다.", got)
        self.assertIn("평소보다 평균 2.3% 많이", got)
        self.assertNotIn("72,132", narrator.sentence(st, f | {"물은 말": "어제 전기 평소보다 많이 썼어"}, [""]))

    def test_won_against_last_year_on_new_years_day(self):
        """1월 1일의 「작년보다」가 열한 달 전과 비교하고, 「사도 돼?」에는 답하지 않던 것."""
        fresh = {"달": {str(m): {"엔": 900.0 + i} for i, m in enumerate(pd.period_range("2019-01", "2026-11", freq="M"))}, "날": {"2026-12-30": {"엔": 820.0}, "2026-12-31": {"엔": 822.0}}}
        got = facts.won("엔화 지금 사도 돼? 작년보다 싸?", {}, None, date(2027, 1, 1), fresh)["답"]
        self.assertTrue(got.startswith("엔 환율은 2025년 12월 마지막 날("), got)
        self.assertIn("엔화는 지금 싼 편입니다.", got)
        self.assertIn("엔 환율은 11월 마지막 날(994.0원)보다 172.0원", facts.won("엔화 많이 내렸어?", {}, None, date(2027, 1, 1), fresh)["답"])  # 이번 달 값이 없다고 2019년부터의 변화를 말하던 것

    def test_words_of_the_new_year(self):
        """2027년 1월 1일에 물은 것: 앞날의 전기를 지난 며칠로, 「출근길 대구」를 날씨가 아닌 것으로 읽던 것."""
        self.assertEqual(words.typo("새해 첫 주 전기 사용량 어떨 것 같아?").strip(), "새해 첫 주 전기 사용량 예상")
        self.assertNotIn("예상", words.typo("지난주 전기 사용량 어땠어?"))
        find, put = aside.TURN[46][:2]
        self.assertEqual(re.sub(find, put, "내일 출근길 대구 미끄러워?"), "내일 대구 출근길 미끄러워?")
        self.assertIsNone(re.search(find, "내일 출근길 미끄러워?"))
        for q in ("설날 언제야? 며칠 쉬어?", "설날 언제고 며칠 쉬어?"):
            self.assertTrue(days.reply(q, date(2027, 1, 1))["답"].startswith("2027년 설날은 2월 7일(일)입니다."), q)
        for q in ("올해 전기 사용량 늘까?", "올해 전기 얼마나 쓸까?"):  # 오늘 값으로 답하던 것
            self.assertIn("올해 한 해 동안 쓸 전기는 예측하지 않습니다", web.reply(q, self.data, TODAY)["답"], q)
        self.assertNotIn("올해 한 해", web.reply("올해 전기 작년보다 더 썼어?", self.data, TODAY)["답"])
        self.assertEqual(births.sides("부산 1인 가구 비율", None)[1], "")

    def test_rates_this_year_and_pump_price(self):
        self.assertTrue(bill.ahead("올해 전기요금 오를까", date(2027, 1, 1))["답"].startswith("3월까지는 전기요금이 그대로입니다"))
        self.assertIsNone(bill.ahead("올해 전기요금 올랐어", date(2027, 1, 1)))
        self.assertIsNone(bill.ahead("올해 전기요금 오를까", date(2026, 12, 20)))

    def test_price_already_set_for_hours_to_come(self):
        """도매가격은 하루 전에 정해진다. 아직 오지 않은 17시를 「비쌌고」라고 하고, 「왜 이렇게 싸」에 정말 싼지를 말하지 않던 것."""
        t = pd.date_range("2025-12-01", "2027-01-01 23:00", freq="h")
        smp = pd.DataFrame({"SMP": [100.0 if x.dayofweek >= 5 or (x.month, x.day) == (1, 1) else 130.0 for x in t]}, index=t)
        d = SimpleNamespace(smp=smp, demand=pd.Series(60000.0, index=pd.date_range("2026-12-01", "2027-01-01 05:00", freq="h")))
        day = date(2027, 1, 1)
        f, lines = analyses.price(d, day, day)
        st = {"종류": "가격", "시작": day, "끝": day}
        self.assertIn("가장 비싸고", narrator.sentence(st, f, lines))
        why = narrator.extra("오늘 도매가격 왜 이렇게 싸", st, f)
        self.assertIn("지난 네 주 평균", why)
        self.assertIn("공휴일(새해 첫날)이라 전기를 덜 쓰는 날입니다", why)
        self.assertEqual(narrator.extra("오늘 도매가격 얼마야", st, f), "")
        day = date(2026, 12, 31)
        f, lines = analyses.price(d, day, day)
        self.assertIn("가장 비쌌고", narrator.sentence(st | {"시작": day, "끝": day}, f, lines))
        self.assertNotIn("덜 쓰는 날", narrator.extra("어제 도매가격 왜 이렇게 싸", st | {"시작": day, "끝": day}, f))
        a, b = date(2026, 12, 5), date(2027, 1, 1)
        f, _ = analyses.price(d, a, b)
        st = {"종류": "가격", "시작": a, "끝": b}
        self.assertTrue(narrator.lately("요즘 도매가격 싼 편이야", st, f).startswith("요즘 도매가격(SMP)은 지난 1년 평균("))
        self.assertEqual(narrator.lately("요즘 도매가격 제일 싼 시간", st, f), "")
        self.assertNotIn("지난 1년과", analyses.price(d, date(2026, 11, 1), date(2026, 11, 30))[0])  # 지난 달은 요즘이 아니다

    def test_a_day_off_against_workdays(self):
        """새해 첫날의 「평일보다 덜 써?」를 한 주 전 크리스마스와 비교하던 것."""
        t = pd.date_range("2026-12-01", "2027-01-01 05:00", freq="h")
        x = pd.Series([50000.0 if x.dayofweek >= 5 or (x.month, x.day) in ((12, 25), (1, 1)) else 60000.0 for x in t], index=t)
        got = habit.rest_today("오늘같은 날 전기 얼마나 덜 써 평일보다", SimpleNamespace(demand=x), date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("2027-01-01은 5시까지 앞선 평일 닷새의 같은 시각보다 전기를 평균 16.7%(10,000MW) 덜 썼습니다."), got)  # 첫 문장이 크게 보이므로 결론이 먼저다
        self.assertIn("오늘은 공휴일(새해 첫날)입니다.", got)
        self.assertIsNone(habit.rest_today("오늘 전기 평일보다 적게 써?", SimpleNamespace(demand=x[:"2026-12-30 05:00"]), date(2026, 12, 30)))  # 평일에 물었다
        self.assertIsNone(habit.rest_today("공휴일에 전기 얼마나 덜 써", SimpleNamespace(demand=x), date(2027, 1, 1)))

    def test_weekly_hours_pay(self):
        """「주 20시간 일하면 얼마 받아」에 주휴수당과 한 달 치를 말하지 않던 것."""
        day = date(2027, 1, 1)
        self.assertTrue(figures.wage("최저시급으로 주 20시간 일하면 얼마 받아", day)["답"].startswith("2027년 최저임금(10,700원)으로 일주일에 20시간 일하면 주휴수당까지 넣어 한 주에 256,800원, 한 달에 111만 6,000원쯤 받습니다"))
        got = figures.wage("최저시급 주 14시간 한 달 얼마", day)["답"]
        self.assertIn("한 주에 149,800원", got)
        self.assertIn("주휴수당은 없습니다", got)
        self.assertRegex("주 20시간 알바 한 달 월급 얼마", figures.WAGE)

    def test_words_before_the_question(self):
        """제 사정으로 한 말이 물음을 바꾸던 것: 「부동산 하는 사람인데」가 인구로, 「퇴직금으로」가 어르신으로, 「신혼집 구하는데」가 신혼부부로."""
        for q, want in (("신혼집 구하는데 하남 전세 얼마나 해", "하남 전세 얼마나 해"),
                        ("포항 바다 보러 가는데 해 언제 져", "포항 해 언제 져"), ("미새먼지 어때", "미세먼지 어때"), ("초미새먼지 인천", "초미세먼지 인천")):
            self.assertEqual(words.typo(q), want)
        self.assertTrue(words.typo("퇴직금으로 치킨집 하려는데 대전 어디가 나아").startswith("치킨집"))
        d = SimpleNamespace(town=SimpleNamespace(at={"부산": 1}))
        self.assertEqual(aside.kin("부동산 하는 사람인데 작년에 거래 제일 많았던 구 어디야", d), "작년에 거래 제일 많았던 구 어디야")
        self.assertEqual(aside.kin("부산에서 장사하는 사람인데 내일 많이 추워?", d), "부산 내일 많이 추워?")
        self.assertEqual(aside.kin("부산 사는 사람인데 내일 추워?", d), "부산 사는 사람인데 내일 추워?")
        self.assertIn("예상", words.typo("태양광 오늘 발전 잘 되나"))

    def test_turns_of_new_years_morning(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        for q, want in (("첫차 타고 해돋이 보러 정동진 가는데 지금 출발하면 늦어?", "오늘 정동진 해 뜨는 시각"), ("원룸 월세 싼 대학가 어디야", "원룸 월세 싼 곳 어디야"), ("대학교 근처 월세 싼 곳", "월세 싼 곳"),
                        ("부천에서 병원 가까운 동네", "부천에서 병원 많은 동네")):
            self.assertTrue(aside.turned(q, ask)["됨"], q)
            self.assertEqual(seen[-1], want)

    def test_new_year_break_with_its_spare_day(self):
        got = days.reply("올해 공휴일 며칠이야", date(2027, 1, 1))["답"]
        self.assertIn("설날 연휴는 2월 6일(토)부터 2월 8일(월)까지이고, 2월 9일(화)은 대체공휴일입니다. 추석 연휴는 9월 14일(화)부터 9월 16일(목)까지입니다.", got)
        self.assertIn("2월 9일(화)은 대체공휴일", days.reply("설날 대체공휴일 있어?", date(2027, 1, 1))["답"])

    def test_won_against_years_ago(self):
        """「2년 전보다 달러 비싸졌어?」에 자료의 첫 달부터의 변화를 말하던 것(내렸는데 올랐다고 함)."""
        fresh = {"달": {str(m): {"달러": 1000.0 + i} for i, m in enumerate(pd.period_range("2019-01", "2026-11", freq="M"))}, "날": {"2026-12-30": {"달러": 1052.0}, "2026-12-31": {"달러": 1050.0}}}
        won = lambda q: facts.won(q, {}, None, date(2027, 1, 1), fresh)["답"]  # noqa: E731
        self.assertTrue(won("2년 전보다 달러 얼마나 비싸졌어").startswith("달러 환율은 2024년 12월 마지막 날(1,071.0원)보다 21.0원(2.0%) 내렸습니다."), won("2년 전보다 달러 얼마나 비싸졌어"))
        self.assertIn("2026년 7월 마지막 날(1,090.0원)보다 40.0원", won("다섯 달 전보다 달러 올랐어?"))
        self.assertIn("2023년 12월 마지막 날(1,059.0원)보다 9.0원", won("달러 3년 동안 얼마나 올랐어"))
        self.assertTrue(won("10년 전보다 달러 올랐어?").startswith("달러 환율은 2019년 1월 값부터 있어, 그때와 비교해 답합니다."))

    def test_two_indexes_in_a_past_year(self):
        """「코스닥이 코스피보다 작년에 더 올랐어?」에 최근 1년과 한 달로만 답하던 것."""
        one = lambda a, b, day: {"날": "2026-12-29", "종가": b, "달마다": {"2025-12": a, "2026-10": a, "2026-11": a * 1.1, "2026-12": b}}  # noqa: E731
        m = {"지수": {"코스피": one(4000, 5000, 1), "코스닥": one(900, 720, 1)}}
        got = money.both_then(m, "코스닥이 코스피보다 작년에 더 올랐어?", date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("2026년에는 코스피가 더 올랐습니다. 코스피는 4,000.00에서"), got)
        self.assertIn("25.0% 올랐습니다. 코스닥은 900.00에서", got)
        self.assertIn("20.0% 내렸습니다.", got)
        m["지수"]["코스피"]["종가"] = m["지수"]["코스피"]["달마다"]["2026-12"] = 4321
        bars = money.both_then(m, "코스닥이 코스피보다 작년에 더 올랐어?", date(2027, 1, 1))["그래프"][0]["값"][0]["y"]
        self.assertEqual(bars, [8.0, -20.0])  # 막대 끝에 8.024999999999999처럼 적히던 것
        self.assertIsNone(money.both_then(m, "코스피랑 코스닥 요즘 어때?", date(2027, 1, 1)))

    def test_same_place_once_in_a_ranking(self):
        """고창에는 기상청 지점이 둘이라 「고창, 고창」으로 나오던 것."""
        self.assertEqual(list(spots.once(pd.Series({"태백": 11., "고창": 10.8, "고창군": 9.5, "영광군": 8.})).index), ["태백", "고창", "영광군"])

    def test_best_day_off(self):
        """「연차 언제 쓰면 길게 쉬어?」"""
        got = days.reply("연차 언제 쓰면 길게 쉬어", date(2027, 1, 1))["답"]
        self.assertIn("추석에 붙여 9월 13일(월)에 쓸 때 가장 길게 쉽니다. 9월 11일(토)부터 9월 16일(목)까지 엿새를", got)
        self.assertIn("이틀을 쓴다면 9월 13일(월)과 9월 17일(금)에 쓸 때 9월 11일(토)부터 9월 19일(일)까지 9일을", got)
        self.assertIn("2027년 1월에 연차를 하루만 쓴다면 새해 첫날에 붙여 1월 4일(월)에", days.reply("이번달에 연차 하루 쓰면 언제가 좋아", date(2027, 1, 1))["답"])
        self.assertIn("2027년 11월에는 연차를 붙여 길게 쉴 공휴일이 없습니다.", days.reply("11월에 연차 언제 쓰는 게 좋아", date(2027, 1, 1))["답"])
        for q in ("연차수당 얼마야", "여름 휴가 언제 가는 게 좋아", "휴가 때 날씨 좋아?"):
            self.assertIsNone(days.reply(q, date(2027, 1, 1)), q)

    def test_groups_of_stocks_and_other_turns(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        for q, want in (("반도체 주식 요즘 어때", "KODEX 반도체 요즘 어때"), ("2차전지주 많이 떨어졌어?", "KODEX 2차전지산업 많이 떨어졌어?"), ("방산 관련주 올해 올랐어?", "PLUS K방산 올해 올랐어?"), ("은행주 1년 동안 얼마나 올랐어", "KODEX 은행 1년 동안 얼마나 올랐어"),
                        ("청년 취업률 어때 요즘", "청년 고용률 어때 요즘"), ("1월에 눈 제일 많이 오는 도시", "1월에 눈 제일 많이 온 도시")):
            self.assertTrue(aside.turned(q, ask)["됨"], q)
            self.assertEqual(seen[-1], want)
        for q in ("반도체 주식 사도 돼?", "반도체 관련주 추천해줘", "은행 주말에 열어?", "자동차 주차 어디 해"):  # 무엇을 살지는 답하지 않는다
            self.assertIsNone(re.search(aside.GROUP + r"(?=.*(?:어때|올랐))", q), q)
        for q, want in (("시어머니 모시고 온천 가는데 내일 아산 추워?", "내일 아산 추워?"), ("퇴사하고 카페 차릴 건데 카페 적은 동네 수원", "카페 차리려는데 카페 적은 동네 수원"), ("새해 첫 해 봤는데 내일은 몇 시에 떠", "내일 해 몇 시에 떠")):
            self.assertEqual(words.typo(q), want)

    def test_sun_of_today_is_past_once_it_rose(self):
        """새해 첫날 아침 열 시에 「해 떴어?」를 물었는데 「뜹니다」라고 하던 것."""
        day = date(2027, 1, 1)
        self.assertIn("해가 떴습니다", sun.reply("새해 첫날 해 떴어?", day, now=datetime(2027, 1, 1, 10, 0))["답"])
        self.assertIn("해가 뜹니다", sun.reply("오늘 해 언제 떠?", day, now=datetime(2027, 1, 1, 5, 0))["답"])
        self.assertIn("해가 집니다", sun.reply("오늘 해 언제 져?", day, now=datetime(2027, 1, 1, 10, 0))["답"])
        self.assertIn("해가 졌습니다", sun.reply("오늘 해 언제 져?", day, now=datetime(2027, 1, 1, 19, 0))["답"])

    def test_worry_first_and_size_alone(self):
        for q, want in (("전세 사기 무서운데 전세가율 높은 동네 인천", "전세가율 높은 동네 인천"), ("서울 84㎡ 작년보다 얼마나 올랐어", "서울 84㎡ 아파트 작년보다 얼마나 올랐어"), ("수원 국평 얼마야", "수원 국평 아파트 얼마야"),
                        ("전세 사기 많이 나는 동네", "전세 사기 많이 나는 동네"), ("서울 84㎡ 전세 얼마야", "서울 84㎡ 전세 얼마야")):
            self.assertEqual(words.typo(q), want)

    def test_new_or_old_homes_are_counted_together(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        for q, want in (("의정부 신축 말고 그냥 아파트 얼마야", "의정부 아파트 얼마야"), ("부평 신축 아파트 얼마야", "부평 아파트 얼마야")):
            got = aside.turned(q, ask)
            self.assertIn("나누어 계산하지 않아", str(got), q)
            self.assertEqual(seen[-1], want)

    def test_then_alone_is_compared_with_now(self):
        """「도매가격 재작년보다 싸졌어?」에 2025년 값만 말하던 것. 지난 때만 말했으면 지금(1월에는 작년, 달은 최근 한 달)과 견준다."""
        jan, may = date(2027, 1, 1), date(2027, 5, 1)
        for q, day, want in (("전기 도매가격 2025년보다 싸졌어", jan, "작년 전기 도매가격 2025년보다 싸졌어"), ("전기 2025년보다 많이 써", may, "올해 전기 2025년보다 많이 써"), ("작년 10월보다 도매가격 비싸", jan, "최근 한 달 작년 10월보다 도매가격 비싸"), ("작년 여름보다 도매가격 올랐어", jan, "최근 한 달 작년 여름보다 도매가격 올랐어")):
            self.assertEqual(words._than_then(q, day), want)
        for q in ("2026년 도매가격이 2025년보다 싸", "작년 12월 전기 2025년 12월보다 많이 썼어", "전기 2026년보다 많이 써", "작년 12월보다 전기 더 썼어", "작년 겨울보다 전기 더 써", "전기차 2025년보다 늘었어", "전기요금 2024년보다 올랐어", "아파트값 2024년보다 올랐어", "전기 작년보다 많이 써"):
            self.assertEqual(words._than_then(q, jan), q)

    def test_gaps_between_days_and_towns(self):
        for q, want in (("요일마다 전기 얼마나 다르게 써", "요일별 전기 사용량"), ("계절별로 전기 많이 달라", "계절별 전기 사용량"), ("부산에서 제일 비싼 동네랑 제일 싼 동네 몇 배 차이", "부산에서 제일 비싼 동네랑 제일 싼 동네 차이"), ("인천 구마다 집값 차이 얼마나 나", "인천 구별 집값 차이 얼마나 나"),
                        ("원전이 태양광보다 몇 배 많아", "원전이 태양광보다 몇 배 많아"), ("전기 평소랑 다르게 쓴 날", "전기 평소랑 다르게 쓴 날"),
                        ("코스닥 작년 마지막 날 얼마였어", "코스닥 작년 마지막 거래일 종가"), ("전기 언제 제일 싸", "전기 하루 중에 언제 제일 싸"), ("전기 몇 시에 가장 비싸", "전기 하루 중에 언제 제일 비싸"), ("내일 전기 언제 제일 싸", "내일 전기 언제 제일 싸"), ("전기 언제 제일 쌌어", "전기 언제 제일 쌌어")):
            self.assertEqual(words.typo(q), want)

    def test_holidays_ahead_are_told_by_their_time_of_year(self):
        """「설 연휴에 추울까?」에 오늘의 예보로, 「설날 전기 얼마나 쓸까?」에 올해 전체로 답하던 것."""
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다. 비나 눈은 열흘에 사흘꼴로 왔습니다.", "한줄": "서울의 하루 평균기온은 보통 영하 1도입니다.", "본문": ["비나 눈은 열흘에 사흘꼴로 왔습니다."], "알림": ""}
        new = date(2027, 1, 1)
        for q, want, front in (("설 연휴에 추울까?", "2월 7일쯤 보통 몇 도야?", "설 연휴(2월 6일~2월 8일)의 날씨는 아직 알 수 없습니다."), ("이번 추석에 부산 더울까?", "9월 15일쯤 부산 보통 몇 도야?", "추석 연휴(9월 14일~9월 16일)"),
                               ("어버이날 날씨 어때?", "5월 8일쯤 보통 몇 도야?", "어버이날(5월 8일)"), ("설날 전기 얼마나 쓸까?", "2026년 2월 16일부터 2월 18일까지 전기 얼마나 썼어?", "지난 설 연휴로 답합니다.")):
            got = feast.reply(q, new, ask)
            self.assertEqual(seen[-1], want, q)
            self.assertIn(front, got["답"], q)
        self.assertEqual(feast.reply("설 연휴에 눈 올까?", new, ask)["한줄"], "서울에는 비나 눈이 열흘에 사흘꼴로 왔습니다.")  # 비를 물었으면 비부터
        feast.reply("설 연휴에 추울까?", date(2027, 1, 30), ask)  # 두 주 안이면 예상으로 답한다
        self.assertEqual(seen[-1], "2월 6일부터 2월 8일까지 추울까?")
        for q in ("작년 설에 추웠어?", "설 선물 뭐가 좋아?", "추석 기차표 언제 예매해?", "설 언제야?", "설날에 병원 여나?", "추석에 전기 얼마나 써?", "크리스마스 연휴 날씨", "설비 전기 얼마나 쓸까?"):
            self.assertIsNone(feast.reply(q, new, ask), q)

    def test_last_break_is_dated(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "알림": ""}
        self.assertEqual(feast.last_break(date(2027, 1, 1)), (date(2026, 12, 25), date(2026, 12, 27)))  # 금요일인 오늘부터의 연휴는 아직 지나지 않았다
        self.assertIn("지난 연휴는 12월 25일~12월 27일로 보았습니다.", feast.reply("지난 연휴 추웠어?", date(2027, 1, 1), ask)["답"])
        self.assertEqual(seen[-1], "2026년 12월 25일부터 12월 27일까지 추웠어?")
        self.assertIn("추석 연휴로 답합니다", feast.reply("연휴에 전기 덜 써?", date(2027, 1, 1), ask)["답"])
        self.assertEqual(seen[-1], "추석 연휴에 전기 덜 써?")
        self.assertIsNone(feast.reply("지난 추석 연휴 추웠어?", date(2027, 1, 1), ask))

    def test_rain_then_dust_and_last_winter(self):
        seen = []

        def ask(q):
            seen.append(q)
            return {"됨": True, "답": "답입니다.", "한줄": "내일은 비가 오지 않습니다.", "본문": [], "알림": ""}
        self.assertEqual(aside.washed("내일 비 오면 미세먼지 줄어?", ask)["답"], "답입니다. 내일은 비가 오지 않습니다.")
        self.assertEqual(seen, ["비 오면 미세먼지 줄어?", "내일 전국 비 와?"])
        self.assertIsNone(aside.washed("비 오면 미세먼지 줄어?", ask))
        self.assertTrue(aside.this_winter("작년 겨울보다 전기 더 써?", date(2027, 1, 1), ask)["됨"])
        self.assertEqual(seen[-1], "올겨울 전기 작년 겨울보다 더 써?")
        for q, day in (("작년 겨울보다 전기 더 써?", date(2027, 5, 1)), ("작년 여름보다 전기 더 써?", date(2027, 1, 1)), ("작년 겨울보다 전기요금 올랐어?", date(2027, 1, 1))):
            self.assertIsNone(aside.this_winter(q, day, ask), q)

    def test_same_weekday_is_today(self):
        """금요일에 「금요일 추워?」를 물었는데 한 해 전의 그날로 답하던 것."""
        fri = date(2027, 1, 1)
        for q, want in (("금요일 추워?", "오늘 추워?"), ("금요일에 서울 비 와?", "오늘 서울 비 와?"), ("이번 주 금요일에 바람 세?", "오늘 바람 세?")):
            self.assertEqual(words.coming_day(q, fri), want)
        for q in ("다음 주 금요일 추워?", "지난 금요일 추웠어?", "금요일마다 비 와?"):
            self.assertNotIn("오늘", str(words.coming_day(q, fri)), q)

    def test_cheaper_than_another_city_and_few_that_fell(self):
        dong = DONG | {"㎡당(만원)": 500, "1년(%)": 1.0, "전세가율(%)": 60}
        a = {**NATION["인천"], "84㎡(만원)": 49500, "동": [dong | {"구": "연수구", "동": "송도동", "84㎡(만원)": 70000}, dong | {"구": "부평구", "동": "부평동", "84㎡(만원)": 30000}, dong | {"구": "남동구", "동": "간석동", "84㎡(만원)": 25000}]}
        nation = {"인천": a, "부산": {**a, "지역": "부산", "84㎡(만원)": 40000}}
        got = money.cheaper_than("인천에서 부산보다 집 싼 동네", nation)["답"]
        self.assertIn("인천의 동 3곳 가운데 2곳이 부산 전체(4억 원)보다 쌉니다. 가장 싼 곳부터 남동구 간석동(2억 5,000만 원)", got)
        self.assertIn("송도동(7억 원)입니다", money.cheaper_than("인천에서 부산보다 집 비싼 동네", nation)["답"])
        for q in ("작년 겨울보다 전기 더 써?", "인천에서 집 싼 동네", "인천에서 부산보다 병원 많은 동네"):
            self.assertIsNone(money.cheaper_than(q, nation), q)
        fell = money.reply("인천에서 집값 떨어진 구", {"nation": NATION})["답"]
        self.assertIn("남동구(-0.2%) 하나뿐입니다", fell)
        self.assertNotIn("그다음", fell)

    def test_factory_bill_beside_a_home(self):
        got = bill.reply("공장 전기요금이 집보다 싸?", date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("전기를 400kWh 넘게 많이 쓰는 집보다는 공장이 싸고"), got)
        self.assertIsNone(bill.mill("공장 전기요금 주말에 싸?", date(2027, 1, 1)))
        self.assertIsNone(bill.mill("공장 많은 동네 전기요금 얼마야", date(2027, 1, 1)))

    def test_two_figures_of_towns_move_together(self):
        """「혼인율 높은 동네는 집값도 비싸?」에 혼인율 순위만 말하던 것. 시군구끼리의 두 값을 견준다."""
        names = [f"경기 {chr(0xAC00 + i * 28)}시" for i in range(60)]
        sheet = {"해": [2025], "값": {"혼인": {"해": [2025], "값": {n: [[100], [3 + i / 20]] for i, n in enumerate(names)} | {"경기 가시 나구": [[1], [9.0]]}},
                                     "이혼": {"해": [2025], "값": {n: [[100], [(i * 37 % 60) / 20]] for i, n in enumerate(names)}}}}
        nation = {"경기": {"구": [{"구": n.split()[1], "84㎡(만원)": 30000 + 500 * i} for i, n in enumerate(names)]}}
        it = SimpleNamespace(live=SimpleNamespace(get=lambda f: sheet), money={"nation": nation}, town=None)
        got = together.reply("혼인율 높은 동네는 집값도 비싸?", it)
        self.assertIn("혼인율이 높은 시군구는 아파트값도 비싼 편입니다. 시군구 60곳을", got["답"])  # 시 안의 구는 두 번 세지 않는다
        self.assertIn("원인이라는 뜻은 아닙니다", got["답"])
        self.assertIn("아파트값이 비싼 시군구는 혼인율도 높은 편입니다.", together.reply("아파트 비싼 곳은 혼인율 높아?", it)["답"])
        self.assertIn("혼인율이 낮은 시군구는 아파트값도 싼 편입니다.", together.reply("혼인율 낮은 동네는 집값이 싸?", it)["답"])
        self.assertIn("이혼율이 높은 시군구라고 아파트값이 더 비싸지는 않았습니다.", together.reply("이혼율이랑 집값 관계 있어?", it)["답"])
        for q in ("혼인율 제일 높은 동네", "집값 비싼 동네", "노인 많은 동네는 집값 싸?", "노인 많은 동네는 병원도 많아?", "어르신 많고 병원 많은 동네 부산"):
            self.assertIsNone(together.reply(q, it), q)

    def test_towns_that_meet_two_figures(self):
        """「의사 많고 집값 싼 동네」에 의사를 빼고 집값 순위만 말하던 것. 시군구에서 두 조건을 모두 넘는 곳을 찾는다."""
        names = [f"경기 {chr(0xAC00 + i * 28)}{'군' if i % 3 == 0 else '시'}" for i in range(60)] + ["서울 종로구"]
        sheet = {"해": [2025], "값": {"의사": {"해": [2025], "값": {n: [[100], [3 + i / 20]] for i, n in enumerate(names)}}, "이혼": {"해": [2025], "값": {n: [[100], [1 + i / 20]] for i, n in enumerate(names)}}}}
        nation = {"경기": {"구": [{"구": n.split()[1], "84㎡(만원)": 30000 + 500 * i} for i, n in enumerate(names[:-1])]}, "서울": {"구": [{"구": "종로구", "84㎡(만원)": 20000}]}}
        it = SimpleNamespace(live=SimpleNamespace(get=lambda f: sheet), money={"nation": nation}, town=None)
        say = lambda q: together.reply(q, it)["답"]  # noqa: E731
        self.assertTrue(say("의사 많고 집값 싼 동네").startswith("주민 수에 비해 의사가 많고 아파트값이 싼 시군구 가운데 가장 잘 맞는 곳은 서울 종로구입니다."), say("의사 많고 집값 싼 동네"))
        self.assertIn("경기에서 이혼율이 낮고 주민 수에 비해 의사가 적은 군", say("이혼율 낮고 의사 적은 군 경기"))
        self.assertIn("군 가운데 가장 잘 맞는 곳은 가군입니다.", say("이혼율 낮고 의사 적은 군 경기"))
        self.assertIn("서울에서 이혼율이 낮고 주민 수에 비해 의사가 많은 구는 없습니다.", say("이혼율 낮고 의사 많은 구 서울"))
        self.assertIn("강원은 집값을 아직 다 모으지 못해", say("의사 많고 집값 싼 동네 강원"))
        for q in ("의사 많고 카페 많은 동네", "노인 많고 집값 싼 동네", "노인 많고 병원 적은 동네", "이혼율 낮고 월세 싼 동네", "의사 많은 동네"):
            self.assertIsNone(together.reply(q, it), q)

    def test_turns_of_january_second(self):
        for q, want in (("오늘 낮이 몇 시간이야?", "오늘 낮의 길이는?"), ("강아지 미용실 많은 동네 인천", "동물병원 많은 동네 인천"), ("삼십 년 된 아파트 많은 동네", "30년 된 아파트 많은 동네"), ("전기 많이 쓰는 시간 피하려면 언제야?", "내일 전기 제일 많이 쓰는 시간은?"),
                        ("화이트 크리스마스 될까?", "크리스마스에 눈 올까?"), ("다음 주 설이야?", "설 언제야?"), ("오늘 금요일인데 강릉 바람 세?", "오늘 강릉 바람 세?"), ("국제유가 올랐어?", "기름값 올랐어?")):
            hit = [re.sub(t[0], t[1], q) for t in aside.TURN if re.search(t[0], q)]
            self.assertIn(want, [" ".join(h.split()) for h in hit], q)
        self.assertEqual(aside.kin("할머니 모시고 갈 병원 많은 동네 대전", SimpleNamespace(town=None)), "병원 많은 동네 대전")

    def test_who_asks_before_the_question(self):
        """「퇴직하고 공인중개사 준비하는데 거래 많은 동네」에 어르신이 살기 좋은 동네로, 「보일러랑 온풍기 중에」에 말없이 온풍기만 답하던 것."""
        it = SimpleNamespace(town=None)
        self.assertEqual(aside.kin("퇴직하고 공인중개사 준비하는데 요즘 거래 많이 되는 동네 경기도에서 어디야", it), "요즘 거래 많이 되는 동네 경기도에서 어디야")
        self.assertEqual(aside.kin("공무원 시험 준비하는데 신림동 원룸 월세 얼마야", it), "신림동 원룸 월세 얼마야")
        for q in ("결혼 준비하는데 전세 싼 동네 인천", "퇴직하고 살기 좋은 동네 강원도", "카페 창업 준비하는데 카페 적은 동네"):
            self.assertEqual(aside.kin(q, it), q)
        day = date(2027, 1, 1)
        self.assertTrue(bill.reply("보일러랑 온풍기 중에 뭐가 싸 전기세", day)["답"].startswith("가스보일러에 드는 돈은 자료에 없어"))
        self.assertTrue(bill.reply("온풍기 하루 3시간 틀면 전기요금 얼마야", day)["답"].startswith("온풍기의 소비전력을"))

    def test_times_around_new_year(self):
        """「주말에 전기 얼마나 썼어」에 네 주의 평균을, 「새해 연휴에 비 왔어?」에 어제 하루를, 「새해 들어」에 지난 네 주를 답하던 것."""
        fri, mon = date(2027, 1, 1), date(2027, 1, 4)
        for q, day, want in (("주말에 전기 얼마나 썼어", mon, "지난 주말에 전기 얼마나 썼어"), ("주말 날씨 어땠어", mon, "지난 주말 날씨 어땠어"), ("주말에 추웠어?", date(2027, 1, 3), "이번 주말에 추웠어?"),
                             ("주말에 비 왔어?", mon, "2027-01-02 ~ 2027-01-03 비 왔어?"), ("지난 주말에 부산 눈 많이 왔어?", fri, "2026-12-26 ~ 2026-12-27 부산 눈 많이 왔어?")):
            self.assertEqual(" ".join(words.past_weekend(q, day).split()), want)
        for q in ("주말에 전기 덜 썼어?", "주말에 전기 얼마나 써", "주말이 평일보다 추웠어?", "주말에 비 와?", "주말에 카페 많이 갔어", "지난 주말에 전기 얼마나 썼어"):
            self.assertEqual(words.past_weekend(q, mon), q)
        for q, day, want in (("새해 연휴에 비 왔어?", mon, "1월 1일부터 1월 3일까지 비 왔어?"), ("새해 연휴 전기 얼마나 썼어", fri, "1월 1일 전기 얼마나 썼어"), ("새해 연휴 전기 얼마나 쓸까", fri, "1월 1일부터 1월 3일까지 전기 얼마나 쓸까"),
                             ("새해 연휴에 비 와?", fri, "새해 연휴에 비 와?"), ("새해 연휴에 비 왔어?", date(2029, 1, 4), "새해 연휴에 비 왔어?")):  # 2029년 1월 1일은 월요일이라 사흘 연휴
            got = words.past_break(q, day)
            self.assertEqual(got, want if day.year == 2027 else "2028년 12월 30일부터 1월 1일까지 비 왔어?")
        for q, day, want in (("새해 들어 전기 얼마나 썼어", mon, "1월 1일부터 1월 4일까지 전기 얼마나 썼어"), ("새해 들어 추워졌어?", fri, "오늘 추워졌어?"), ("새해 들어 코스피 올랐어?", mon, "올해 들어 코스피 올랐어?"), ("올 3월 추웠어?", mon, "올해 3월 추웠어?"), ("올 들어 집값", mon, "올해 들어 집값")):
            self.assertEqual(words.since_new_year(q, day), want)
        self.assertIn("서울 최저기온은?", words.typo("어제 서울 몇 도까지 내려갔어"))
        self.assertIn("부산 어제 최고기온은?", words.typo("부산 어제 몇 도까지 올랐어"))
        self.assertIn("몇 도까지", words.typo("오늘 새벽에 몇 도까지 떨어졌어"))

    def test_same_day_last_year(self):
        """「어제 전기 작년 같은 날보다」에 견주지 않고 어제 값만 말하던 것."""
        x = pd.Series(1.0, pd.date_range("2024-01-01", "2027-01-03 23:00", freq="h"))
        for q in ("어제 전기 작년 같은 날보다", "어제 전기 작년 이맘때보다 많이 썼어"):
            self.assertTrue(words.plain(q, date(2027, 1, 4), x, x).startswith("2027-01-03 비교 2026-01-04"), q)

    def test_wide_area_and_last_break(self):
        """「수도권에서 월세 제일 싼 데」에 서울만, 「지난 연휴에 눈 왔어?」에 거절, 「엄마가 당뇨인데 내과」에 당뇨병 비율을 답하던 것."""
        from analyst.ask import feast, rooms
        v = lambda won: {"모두 작은": [50, won, 500, 20, 9000], "오피스텔 작은": [50, won, 500, 20, 9000]}  # noqa: E731
        side = lambda gu, dongs: {"모두": v(60), "구": {gu: v(60), f"새{gu}": v(65)}, "동": {gu: {d: v(w) for d, w in dongs.items()}}}  # noqa: E731
        sheet = {"시도": {"서울": side("마포구", {"가동": 40, "나동": 70}), "인천": side("부평구", {"다동": 35}), "경기": side("시흥시", {"라동": 30}), "부산": side("남구", {"마동": 20})}}
        it = SimpleNamespace(live=SimpleNamespace(get=lambda f: sheet), money={}, town=None)
        got = rooms.reply("수도권에서 월세 제일 싼 데", it, date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("수도권에서 오피스텔과 빌라 월세가 가장 싼 동은 경기 시흥시 라동(30만 원)입니다. 그다음은 인천 부평구 다동(35만 원), 서울 마포구 가동(40만 원)"), got)
        self.assertIn("4곳을 비교했습니다", got)
        asked = []
        feast.gone("지난 연휴에 강원도 눈 많이 왔어?", date(2027, 1, 1), lambda q: asked.append(q) or {"됨": False})
        self.assertEqual(asked, ["2026-12-25 ~ 2026-12-27 강원도 눈 많이 왔어?"])
        self.assertEqual(words.vacation("작년 여름 휴가철에 전기 얼마나 썼어"), "작년 7월 25일부터 8월 10일까지 전기 얼마나 썼어")
        self.assertEqual(aside.kin("엄마가 당뇨인데 내과 많은 동네 대구", SimpleNamespace(town=None)), "내과 많은 동네 대구")

    def test_old_city_names_weekdays_and_marts(self):
        """1/1 저녁에 물은 것. 「마산 날씨」에 파주, 「일요일이 제일 싸?」에 하루의 예상, 「마트 휴무일」에 엉뚱한 값, 「부산 가는데 부산 날씨」에 두 도시의 비교를 답하던 것."""
        from analyst.ask import closed, heed
        for q, said in (("삼천포 날씨 내일", "사천 날씨 내일"), ("도매가격 일요일이 제일 싸?", "도매가격 제일 싼 요일은?"), ("일요일이 전기 제일 적게 써?", "전기 제일 적게 쓰는 요일은?"), ("전기 도매가격 월요일이 제일 비싸?", "도매가격 제일 비싼 요일은?"),
                        ("주말에 서울에서 부산 가는데 부산 날씨 어때", "주말에 부산 날씨 어때"), ("시골 땅 사려는데 요즘 어디가 많이 떨어졌어", "땅값 요즘 어디가 많이 떨어졌어")):
            self.assertEqual(words.typo(q), said)
        self.assertIn("삼천포로 빠", words.typo("얘기가 삼천포로 빠졌네"))
        self.assertEqual(heed.missed("서울에서 부산 가는데 부산 날씨 어때", "부산 평균기온은"), [])
        self.assertTrue(closed.reply("마트 휴무일 언제야", date(2027, 1, 1))["답"].startswith("마트가 언제 쉬는지는 자료에 없습니다."))
        self.assertIsNone(closed.mart("마트 매출 언제 쉬는 날보다 많아", date(2027, 1, 1)))

    def test_wordy_questions_of_new_years_night(self):
        """1/1 밤에 물은 것. 제 사정을 길게 말하면 여는 병원이나 월세, 에어컨값으로 답하던 것."""
        from analyst.ask import heed
        for q, said in (("우리 아부지 모시고 내일 병원 가는데 청주 길 미끄럽나", "내일 청주 길 미끄럽나"), ("가게 월세 말고 강릉에 카페 몇 개나 있어", "강릉에 카페 몇 개나 있어"), ("새해 첫 출근이 월요일인데 그날 아침 서울 몇 도야", "월요일 아침 서울 몇 도야"),
                        ("담주 수욜 대전 비 오나", "다음 주 수요일 대전 비 오나"), ("의정부랑 양주 중에 애 키우기 어디가 나아", "의정부랑 양주 중에 애 키우기 좋은 곳은"), ("해운대구랑 수영구 살기 어디가 좋아", "해운대구랑 수영구 살기 어디가 좋아"),
                        ("주말에 군산 놀러가는데 뭐 볼 거 있어", "주말에 군산 놀러가는데 가볼 만한 곳"), ("강남구랑 마포구 중에 일하는 사람 어디가 많아", "강남구랑 마포구 중에 직장인 어디가 많아"), ("장항 날씨 내일", "서천 날씨 내일"), ("아침 7시에 퇴근인데 대전 많이 추워?", "아침에 대전 많이 추워?"),
                        ("사천 삼천포 내일 배 뜰까", "사천 내일 배 뜰까"), ("주말 내내 눈 온다는데 진짜야?", "주말 눈 와?"), ("태양광 겨울에는 얼마나 덜 나와", "태양광 겨울이랑 여름 차이"),
                        # 그대로 두어야 하는 것
                        ("고양 장항동 날씨", "고양 장항동 날씨"), ("마니산 날씨", "마니산 날씨"), ("월세 말고 전세로 살면 얼마야", "월세 말고 전세로 살면 얼마야"), ("내일 병원 여는 데 있어 청주", "내일 병원 여는 데 있어 청주"), ("요즘 볼 만한 영화 있어?", "요즘 볼 만한 영화 있어?"), ("목욜에 서울 추워?", "목요일에 서울 추워?")):
            self.assertEqual(words.wordy(q), said)
        self.assertEqual(heed.missed(words.wordy("가게 월세 말고 강릉에 카페 몇 개나 있어"), "강원 강릉시에는 카페가 923곳 있습니다"), [])

    def test_part_time_hours_a_day(self):
        """「하루 6시간 주5일 하면 한 달 얼마」에 하루치만 답하던 것. 30시간 + 주휴 6시간 = 한 주 36시간."""
        for q in ("편의점 알바 하루 6시간 주5일 하면 한달 얼마 받아", "알바 하루에 6시간씩 일주일에 5일 하면 한 달 얼마"):
            self.assertIn("일주일에 30시간 일하면 주휴수당까지 넣어 한 주에 385,200원", figures.wage(words.wordy(q), date(2027, 1, 1))["답"], q)
        self.assertEqual(words.wordy("알바 하루 8시간 주5일 한 달 얼마"), "알바 주 40시간 한 달 얼마")
        self.assertEqual(words.wordy("하루 10시간 주6일 일하면"), "하루 10시간 주6일 일하면")

    def test_hot_days_asked_in_winter(self):
        """「더우면 전기 많이 써?」를 겨울에 물으면 최근 네 주로 「추울수록 많이 쓴다」고 거꾸로 답하던 것."""
        jan, aug = date(2027, 1, 1), date(2027, 8, 1)
        self.assertEqual(words.other_season("더우면 전기 많이 써?", jan), "지난여름 더우면 전기 많이 써?")
        self.assertEqual(words.other_season("추운 날 전기 더 써?", aug), "지난겨울 추운 날 전기 더 써?")
        for q, day in (("추우면 전기 더 써?", jan), ("더우면 전기 많이 써?", aug), ("작년에 더운 날 전기 많이 썼어?", jan), ("더워지면 전기 얼마나 더 써", jan), ("더우면 전기요금 많이 나와?", jan), ("제일 더운 날 전기 얼마나 써", jan)):
            self.assertEqual(words.other_season(q, day), q)

    def test_hours_and_reason_by_season(self):
        """「많이 쓰는 시간이 겨울이랑 여름이랑 달라?」에 평균 사용량을, 「여름에 전기 왜 많이 써」에 까닭은 모른다고 답하던 것."""
        from analyst.ask import habit
        t = pd.date_range("2025-09-01", "2026-12-31 23:00", freq="h")
        days = pd.date_range("2025-09-01", "2026-12-31")
        warm = pd.Series([25 + d.day % 7 if d.month in (6, 7, 8) else -d.day % 7 - 5 if d.month in (12, 1, 2) else 15 for d in days], days, dtype=float)
        x = pd.Series([60000 + 5000 * (h.hour == (19 if h.month in (6, 7, 8) else 18)) + (1000 * warm[h.normalize()] if h.month in (6, 7, 8) else 0) for h in t], t, dtype=float)
        it = SimpleNamespace(demand=x, weather=pd.DataFrame({"기온": warm}))
        got = habit.reply("전기 제일 많이 쓰는 시간이 겨울이랑 여름이랑 달라?", it, date(2027, 1, 1))["답"]
        self.assertTrue(got.startswith("전기를 가장 많이 쓰는 시각은 겨울 18시, 여름 19시로 서로 다릅니다."), got)
        got = habit.reply("여름에 전기 왜 많이 써", it, date(2027, 1, 1))["답"]
        self.assertIn("1°C 높을 때마다 평균 1,000MW를 더 썼습니다", got)
        self.assertIn("확인한 것은 아니지만", got)
        for q in ("여름이랑 겨울 중에 전기 언제 더 많이 써?", "여름에 전기 제일 많이 쓴 날", "겨울 도매가격 왜 비싸"):
            self.assertIsNone(habit.season_hours(q, it, date(2027, 1, 1)) or habit.why_season(q, it, date(2027, 1, 1)), q)

    def test_air_conditioner_household_and_silver(self):
        """「에어컨 계속 틀면 한 달에 얼마」에 에어컨값이 오른 만큼을, 「은값」 「4인 가구 평균 전기요금」에 모르는 말이라고 답하던 것."""
        from analyst.ask import bill, gold
        jan = date(2027, 1, 1)
        pay = lambda k: bill.cost(300 + k, True, False)["청구"] - bill.cost(300, True, False)["청구"]  # noqa: E731
        got = bill.reply("에어컨 24도로 계속 틀면 한달에 얼마 나와", jan)["답"]
        self.assertTrue(got.startswith(f"에어컨을 하루 24시간씩 한 달 틀면 8월 전기요금이 적게는 {pay(360):,}원, 많게는 {pay(1296):,}원쯤 늘어납니다."), got)
        self.assertIn("맞춘 온도에 따라", got)
        self.assertIn(f"{pay(120):,}원", bill.reply("에어컨 하루 8시간 틀면 한 달 전기요금 얼마야", jan)["답"])
        self.assertIn("1,800W를 하루 8시간씩", bill.reply("1.8kW 에어컨 하루 8시간 켜면 8월 전기요금 얼마 늘어?", jan)["답"])
        self.assertIsNone(bill.cooler("에어컨값 얼마나 올랐어", jan))
        self.assertTrue(bill.reply("4인 가구 평균 전기요금", jan)["답"].startswith("식구 수에 따라"))
        self.assertIn("온풍기의 소비전력을 1,500W로", bill.reply("온풍기 전기 많이 먹어?", jan)["답"])
        self.assertFalse(bill.reply("전기밥솥 전기 많이 먹어?", jan)["됨"])
        self.assertIsNone(bill.eats("우리나라 전기 많이 써?", jan))
        self.assertIn("은값은 자료에 없습니다", gold.reply("은 지금 팔까", None, jan)["답"])
        self.assertIsNone(gold.reply("서울은 지금 살까", None, jan))


    def test_outing_home_size_and_last_trading_day(self):
        """「놀이공원 가는데」에 공지로 답하고, 「겨울에 전기세 얼마나 나올까 30평」을 거절하고, 아직 받지 못한 마지막 거래일의 주가를 한 해 변화로 답하던 것."""
        from analyst.ask import bill, facts, words
        self.assertNotIn("놀이공원", words.wordy("오늘 놀이공원 가는데 많이 추워?"))
        self.assertNotIn("수목원", words.wordy("내일 수목원 가는데 비 와?"))
        self.assertNotIn("30평", words.wordy("원주 겨울에 전기세 얼마나 나올까 30평"))
        self.assertEqual("다음 공휴일 언제야", words.wordy("공휴일 다음에 언제야"))
        self.assertIn("30평", words.wordy("송도 아파트 30평"))  # 집값의 넓이는 그대로 둔다
        self.assertIsNotNone(bill.reply("겨울에 전기세 얼마나 나올까", date(2027, 1, 2)))
        self.assertIsNone(bill.reply("전기세 나라마다 얼마야", date(2027, 1, 2)))
        old, new = {"날": "2026-12-29"}, {"날": "2027-01-06", "올해": {"삼성전자": 25.0}}
        ask = lambda q, d, t: facts.asked_day("삼성전자", (0, 100000), d, q, t)  # noqa: E731
        self.assertIn("2026-12-30이고, 그날의 삼성전자 종가는 아직 들어오지", ask("작년 마지막 거래일 삼성전자 얼마였어", old, date(2027, 1, 2)))
        self.assertIn("2026-12-30에 100,000원으로 마쳤습니다", ask("12월 30일 삼성전자 주가", {"날": "2026-12-30"}, date(2027, 1, 2)))
        self.assertIn("2026-12-30에 80,000원쯤으로", ask("작년 마지막 거래일 삼성전자", new, date(2027, 1, 7)))
        self.assertEqual("", ask("작년보다 삼성전자 올랐어?", old, date(2027, 1, 2)))

    def test_lease_against_price_and_town_names(self):
        """「광진구 집값」을 「비싸진 구」로 읽어 동네 순위로, 「전국 전세 얼마나 올랐어」에 전세금이 비싼 곳으로, 「전세가 매매보다 더 올랐어」에 매매만 답하던 것."""
        gu = lambda name, **k: GU | {"구": name, "㎡당(만원)": 500, "84㎡(만원)": 42000, "전세 84㎡(만원)": 30000, "1년(%)": 2.0, "전세 1년(%)": 4.0, "전세가율(%)": 70} | k  # noqa: E731
        side = lambda name, a, b, gus=(), dongs=(): {"지역": name, "마지막 거래": "2026-12-30", "84㎡(만원)": 40000, "전세 84㎡(만원)": 30000, "1년(%)": a, "전세 1년(%)": b, "3달(%)": 0.1, "3년(%)": 1.0, "5년(%)": 1.0, "10년(%)": 1.0,  # noqa: E731
                                                     "지수": {}, "구": list(gus) or [gu(f"{name}가구"), gu(f"{name}나구")], "동": list(dongs)}
        seoul = side("서울", 15.1, 11.0, [gu("광진구", **{"1년(%)": 9.6, "전세 1년(%)": 9.1}), gu("강남구", **{"1년(%)": -1.2, "전세 1년(%)": 7.2})], [DONG | {"구": "광진구", "동": d, "㎡당(만원)": 900, "1년(%)": v, "전세가율(%)": 50} for d, v in (("자양동", 19.8), ("광장동", 8.9))])
        few = {"84㎡(만원)": 22000, "1년(%)": None, "3달(%)": None, "5년(%)": None, "전세 1년(%)": None, "전세 84㎡(만원)": None, "전세가율(%)": None}
        nation = {"서울": seoul, "인천": side("인천", 0.7, 6.3, [gu("부평구"), gu("옹진군", **few | {"84㎡(만원)": None, "㎡당(만원)": None})]), "경기": side("경기", 9.2, 9.7), "부산": side("부산", 0.3, 4.9, [gu("부산진구"), gu("남구")]),
                  "광주": side("광주", -3.1, -3.2), "충남": side("충남", -1.5, 2.4, [gu("당진시"), gu("태안군", **few)])}
        say = lambda q: money.reply(q, {"nation": nation})["답"]  # noqa: E731
        for name in ("광진구", "부산진구", "당진시"):
            self.assertIn(f"{name}의 84㎡ 안팎 아파트는 중간값이 4억 2,000만 원", say(f"{name} 아파트 얼마야"))
        self.assertIn("광진구 아파트값은 1년 사이 9.6% 올랐습니다", say("광진구 집값 올랐어?"))
        self.assertTrue(say("서울에서 제일 비싸진 구").startswith("서울에서 아파트 1㎡ 값이 가장 비싼 구는"))
        self.assertTrue(say("서울 전세가 매매보다 더 올랐어?").startswith("서울에서는 집값이 전세보다 더 올랐습니다. 전세는 1년 사이 11.0% 올랐고, 아파트값은 15.1% 올랐습니다."))
        self.assertTrue(say("강남구 전세가 매매보다 더 올랐어?").startswith("강남구에서는 전세는 오르고 집값은 내렸습니다."))
        self.assertTrue(say("광주 전세랑 집값 중에 뭐가 더 내렸어").startswith("광주에서는 전세가 집값보다 더 내렸습니다."))
        both = say("집값이랑 전세 중에 뭐가 더 올랐어")
        self.assertIn("시도 6곳 가운데 4곳에서 전세가 집값보다", both)
        self.assertIn("집값 쪽이 앞선 곳은 서울(전세 +11.0%, 집값 +15.1%), 광주(전세 -3.2%, 집값 -3.1%)", both)
        for q in ("전국 전세 얼마나 올랐어", "전세 많이 올랐어?"):
            self.assertIn("5곳에서 전세가 올랐습니다. 가장 많이 오른 곳은 서울(+11.0%)", say(q))
        self.assertIn("전세금이 가장 비싼 곳은", say("전국 전세 얼마야"))
        self.assertTrue(say("태안 전세 얼마야").startswith("태안군은 최근 1년 동안 새로 맺은 아파트 전세 계약이 적어"))
        self.assertTrue(say("옹진 아파트 얼마야").startswith("옹진군은 최근 1년 동안 팔린 아파트가 적어"))

    def test_buying_stocks_on_a_day_off_sunrise_trip_and_cheap_hour(self):
        """「오늘 토요일인데 주식 사져?」에 코스피 값을, 「일출 보러 간절곶 가는데」 「도매가격 제일 쌀 때」에 모르는 말이라고 답하던 것."""
        sat = date(2027, 1, 2)
        for q in ("오늘 토요일인데 주식 사져?", "오늘 주식 살 수 있어?", "지금 주식 되나", "주말에도 주식 사고팔 수 있어?"):
            self.assertTrue(closed.reply(q, sat)["답"].startswith("주식시장은 오늘 쉽니다."), q)
        self.assertTrue(closed.reply("월요일에 주식 거래돼?", sat)["답"].startswith("주식시장은 모레 엽니다."))
        for q in ("삼성전자 주식 사도 돼?", "백만원으로 오늘 주식 살 수 있어?", "주식 얼마야"):
            self.assertIsNone(closed.reply(q, sat), q)
        self.assertTrue(sun.reply("일출 보러 간절곶 가는데 오늘 몇 시에 떠", sat)["답"].startswith("2027-01-02 간절곶에서는"))
        self.assertIn("가장 먼저 뜨는 곳은", sun.reply("해 제일 먼저 뜨는 데 어디야", sat)["답"])
        self.assertEqual("도매가격 제일 싼 때 몇 시야", words.wordy("도매가격 제일 쌀 때 몇 시야"))
        self.assertEqual("쌀 때문에 걱정", words.wordy("쌀 때문에 걱정"))

    def test_where_lease_rose_more_and_office_hours(self):
        """「전세가 집값보다 더 오른 구」에 둘 다 오른 동을, 「은행 몇 시에 열어」에 모르는 말이라고 답하던 것."""
        gu = lambda name, a, b: GU | {"구": name, "전세 1년(%)": a, "1년(%)": b}  # noqa: E731
        one = lambda name, *rows: {"지역": name, "구": [gu(*r) for r in rows], "동": []}  # noqa: E731
        d = {"nation": {"서울": one("서울", ("강남구", 7.2, -1.2), ("노원구", 23.0, 20.1), ("광진구", 9.1, 9.6), ("중구", None, 3.0)), "경기": one("경기", ("평택시", 8.5, -1.8), ("가평군", -1.0, -4.0)),
                        **{k: one(k, ("남구", 1.0, 2.0)) for k in ("부산", "대구", "울산", "광주")}}}
        said = lambda q: money.side_rank(q, d)["답"]  # noqa: E731
        self.assertTrue(said("서울에서 전세가 집값보다 더 오른 구").startswith("서울에서 1년 사이 전세가 집값보다 가장 크게 앞서 오른 곳은 강남구(전세 +7.2%, 집값 -1.2%)입니다. 그다음은 노원구(전세 +23.0%, 집값 +20.1%)입니다. 구 3곳 가운데 2곳에서 전세가 집값보다 더 올랐습니다."))
        self.assertIn("집값이 전세보다 가장 크게 앞서 오른 곳은 광진구", said("서울에서 전세보다 집값이 더 많이 오른 구 어디야"))
        self.assertTrue(said("전세가 매매보다 더 오른 동네").startswith("동마다 나눈 전세 변화는 없어 구와 시, 군으로 답합니다. 전국에서"))
        self.assertIn("더 오른 군은 없습니다", said("경기도에서 전세가 집값보다 더 오른 군"))
        for q in ("전세가 집값보다 더 올랐어?", "전세가 오른 구", "집값 오르고 전세 내린 동네", "광진구 전세가 집값보다 더 올랐어?"):
            self.assertIsNone(money.side_rank(q, d), q)
        sat = date(2027, 1, 2)
        for q in ("월요일에 은행 몇 시에 열어", "국민은행 몇 시에 문 열어", "은행 영업시간"):
            self.assertTrue(closed.reply(q, sat)["답"].startswith("은행 창구는 보통 평일 오전 9시에 열어 오후 4시에 닫습니다. 2027년 4월부터는"), q)
        self.assertTrue(closed.reply("은행 몇 시에 열어", date(2027, 4, 1))["답"].startswith("은행 창구는 보통 평일 오전 9시 30분에 열어 오후 4시에 닫습니다. 지점마다"))
        self.assertIn("이날은 쉬고, 다음으로 여는 날은 1월 4일(월)입니다.", closed.reply("내일 주민센터 몇 시까지 해", sat)["답"])
        for q in ("은행 금리 얼마야", "근처 은행 어디야", "은행 몇 개야", "은행 많은 동네"):
            self.assertIsNone(closed.desk(q, sat), q)
        self.assertEqual("오늘 밤 수원 몇 도까지 떨어져", words.wordy("당직 서는데 오늘 밤 수원 몇 도까지 떨어져"))
        self.assertEqual("지금 전기 얼마나 쓰고 있어", words.wordy("새벽 세 시인데 지금 전기 얼마나 쓰고 있어"))

    def test_a_city_against_last_year_in_january(self):
        """1월에 「서울 작년보다 추워?」라고 물으면 최근 두 주의 한 해 전(재작년 12월)이 없어 자료가 없다고 하던 것."""
        days = pd.date_range("2025-12-01", "2026-12-31")
        d = pd.DataFrame({"기온": [(-3.0 if t.year == 2026 else 2.0) for t in days], "강수": 0.0}, index=pd.MultiIndex.from_product([days, ["서울"]]))
        cut = lambda _, a, b: d[(d.index.get_level_values(0) >= pd.Timestamp(a)) & (d.index.get_level_values(0) <= pd.Timestamp(b))]  # noqa: E731
        with mock.patch.object(spots, "during", cut):
            r = spots.against("작년보다 추워?", "서울 작년보다 추워?", [(date(2026, 1, 1), date(2026, 12, 31))], ("서울", ["서울"]), None, date(2027, 1, 2), date(2026, 12, 31), False)
        self.assertIn("2026-12-18~2026-12-31 서울은 2025-12-18~2025-12-31보다 평균 5.0°C 추웠습니다", r["답"])

    def test_flat_rents_went_up(self):
        """「서울 아파트 월세 작년보다 올랐어?」. 계산해 둔 변화가 있으면 그것으로, 없으면 전처럼 지금 값으로 답한다."""
        gu = lambda name, v: {"구": name, "작은 월세(만원)": 50, "월세 변화": {"모두": [v, 100, .7]}}  # noqa: E731
        one = lambda name, v, *rows: {"지역": name, "마지막 거래": "2026-12-27", "작은 월세(만원)": 50, "월세 변화": {"모두": [v, 900, .3], "작은": [2.0, 90, .5], "까지": "202611"}, "동": [{"구": rows[0]["구"], "동": "상계동", "작은 월세(만원)": 40}], "구": list(rows)}  # noqa: E731
        n = {"서울": one("서울", 7.7, gu("노원구", 15.3), gu("강남구", 4.6), gu("종로구", 4.0)), **{k: one(k, v, gu("남구", v), gu("동구", -1.0), gu("북구", .2)) for k, v in (("부산", 6.5), ("대구", -2.0), ("울산", 3.0), ("대전", 1.2), ("광주", 1.1))}}
        said = lambda q, now=n: money._home(q, now, [])["답"]  # noqa: E731
        self.assertTrue(said("서울 아파트 월세 작년보다 올랐어?").startswith("서울 아파트 월세는 1년 사이 7.7% 올랐습니다. 전용 40㎡ 이하로 작은 아파트는 2.0% 올랐습니다. 구별로 보면 노원구(+15.3%)에서 가장 많이 올랐고, 종로구(+4.0%)에서 가장 적게 올랐습니다. 2025년 12월부터 열두 달과"))
        self.assertTrue(said("강남구 아파트 월세 올랐어?").startswith("강남구 아파트 월세는 1년 사이 4.6% 올랐습니다. 서울 전체로는 7.7% 올랐습니다."))
        self.assertTrue(said("서울에서 아파트 월세 가장 많이 오른 구").startswith("서울에서 1년 사이 아파트 월세가 가장 많이 오른 구는 노원구(+15.3%)입니다."))
        self.assertTrue(said("서울에서 아파트 월세 내린 구 어디야").startswith("서울에서 1년 사이 아파트 월세가 내린 구는 없습니다. 가장 적게 오른 곳은 종로구(+4.0%)이고"))
        self.assertIn("1년 사이 아파트 월세는 시도 6곳 가운데 5곳에서 올랐습니다. 서울은 7.7% 올랐고, 부산은 6.5% 올랐습니다. 가장 많이 오른 곳은 서울(+7.7%), 가장 많이 내린 곳은 대구(-2.0%)입니다.", said("아파트 월세 작년보다 올랐어?"))
        self.assertIn("까닭은 이 자료로 알 수 없어", said("아파트 월세 왜 올랐어?"))
        old = {"서울": n["서울"] | {"월세 변화": {}}}
        self.assertTrue(said("서울 아파트 월세 올랐어?", old).startswith("월세가 올랐는지 내렸는지는 아직 계산해 두지 않아"))

    def test_short_of_doctors_and_split_cities(self):
        """「의사 부족한 지역」에 사람이 적은 군을, 「일산 집값 5년 전보다」에 구마다의 값이 있는데도 거래가 모자라다고 답하던 것."""
        for q, want in (("의사 부족한 지역", "의사 비율 가장 낮은 시군구"), ("의사가 부족한 곳 어디야", "의사 비율 가장 낮은 시군구 어디야"), ("의사 부족한 군", "의사 비율 가장 낮은 군"), ("경기도에서 의사 부족한 시", "경기도에서 의사 비율 가장 낮은 시"),
                        ("병원 부족한 군", "주민 수에 비해 병원 가장 적은 군"), ("약국 부족한 동네", "약국 적은 동네"), ("의사가 부족하대", "의사가 부족하대"), ("제주도 인구당 의사 수", "제주도 의사 비율"), ("서울 인구 천 명당 의사 수는", "서울 의사 비율는")):
            self.assertEqual(words.typo(q), want)
        gs = [{"구": "고양 일산동구", "5년(%)": -23.9, "1년(%)": -2.2}, {"구": "고양 일산서구", "5년(%)": -26.6, "1년(%)": -2.2}]
        self.assertEqual(money.each(gs, "5년(%)"), "일산동구 23.9%, 일산서구 26.6% 내렸습니다")
        self.assertEqual(money.each([gs[0], gs[1] | {"5년(%)": 1.0}], "5년(%)"), "일산동구 -23.9%, 일산서구 +1.0%입니다")
        self.assertEqual(money.ends(gs, "1년(%)"), "고양 일산동구, 고양 일산서구 모두 2.2% 내렸습니다.")

    def test_bakeries_counted_with_other_shops(self):
        """「빵집 많은 동네」의 첫 문장이 간이 음식점 수만 말해 빵집과 무슨 사이인지 끝까지 읽어야 알던 것."""
        r = {"됨": True, "답": "대구에서 간이 음식점이 가장 많은 동네는 다사읍입니다. 간이 음식점은 9월 자료입니다."}
        self.assertTrue(town.named(r, "빵집 많은 동네 대구")["답"].startswith("대구에서 간이 음식점(빵집 포함)이 가장 많은 동네는"))
        self.assertEqual(town.named(town.named(r, "빵집 많은 동네"), "빵집 많은 동네")["답"].count("포함"), 1)
        self.assertEqual(town.named(r, "간이 음식점 많은 동네"), r)
        self.assertIsNone(town.named(None, "빵집"))

    def test_when_homes_were_dearest(self):
        """「대구 집값 제일 비쌌던 때」에 1년 · 3년 · 5년 변화만 늘어놓던 것."""
        for q in ("대구 집값 제일 비쌌던 때", "대구 아파트 몇 년 전이 제일 비쌌어", "인천 집값 고점 언제야", "전고점 회복한 지역", "서울 아파트 언제가 제일 비쌌어"):
            self.assertTrue(money.asks_peak(q), q)
        for q in ("대구에서 제일 비싼 아파트", "전세 제일 비쌌던 때", "작년에 제일 비쌌던 동네", "서울 아파트 최고가 얼마야", "대구 집값"):
            self.assertFalse(money.asks_peak(q), q)
        top = lambda v: {"때": ["2026-10", "2026-12"] if not v else ["2021-11", "2022-01"], "그때보다(%)": v}  # noqa: E731
        r = {"지역": "대구", "최고": top(-27.2), "구": [{"구": k, "최고": top(v)} for k, v in (("중구", 0.0), ("동구", -30.1), ("서구", -.4))]}
        a = money.peak_time("대구 집값 제일 비쌌던 때", r, "대구", r)["답"]
        self.assertTrue(a.startswith("대구 아파트값이 가장 비쌌던 때는 2021년 11월~2022년 1월입니다. 지금은 그때보다 27.2% 낮습니다. 구별로 보면 중구는 지금이 가장 비쌉니다. 최고점에서 가장 멀리 떨어진 곳은 동구("), a)
        self.assertTrue(money.peak_time("중구 전고점 회복했어?", r["구"][0], "중구", r)["답"].startswith("중구 아파트값은 앞선 최고점을 넘었습니다."))
        self.assertIsNone(money.peak_time("대구 집값 제일 비쌌던 때", {"구": []}, "대구", r))
        a = money.peak_near("중구 대신동 집값 고점 언제", "동", {"구": "중구", "동": "대신동"}, "대구", r)["답"]
        self.assertTrue(a.startswith("집값이 가장 비쌌던 때는 동마다 계산해 두지 않아 중구 전체로 답합니다. 중구 아파트값은 지금이"), a)
        a = money.peak_near("군위군 집값 고점 언제", "구", {"구": "군위군", "최고": None}, "군위군", r)["답"]
        self.assertTrue(a.startswith("군위군은 거래가 적어 가장 비쌌던 때를 가려내지 못했습니다. 대구 전체로 답합니다. 대구 아파트값이"), a)
        self.assertIsNone(money.peak_near("군위군 집값 고점 언제", "구", {"구": "군위군"}, "군위군", {"지역": "대구", "구": []}))

    def test_dearest_in_other_words(self):
        """「부천 집값 꼭지」 「세종 아파트 반토막 났어?」에 1년 변화만, 「집값 폭락한 곳」에 많이 오른 곳부터 말하던 것."""
        self.assertEqual(words.typo("부천 집값 꼭지가 언제였어"), "부천 집값 꼭대기가 언제였어")
        self.assertEqual(words.typo("세종 아파트 반토막 났어?"), "세종 아파트 반토막?")
        self.assertEqual(words.typo("집값 폭락한 곳 어디야"), "집값 많이 떨어진 곳 어디야")
        self.assertIn("유성구 아파트값 최고점 대비", words.typo("대전 유성구 최고점 대비 얼마나 떨어졌어"))
        self.assertNotIn("아파트값", words.typo("미국증시 고점 대비 얼마나 떨어졌어"))
        g = {"지역": "세종", "최고": {"때": ["2021-07", "2021-09"], "그때보다(%)": -25.0}, "구": []}
        self.assertTrue(money.peak_time("세종 아파트 반토막?", g, "세종시", g)["답"].startswith("절반까지 내리지는 않았습니다. 세종시 아파트값이 가장 비쌌던 때는 2021년 7~9월입니다."))

    def test_city_rent_when_one_kind_is_scarce(self):
        """「청주 빌라 월세 작년보다 비싸졌어?」에 계산해 두지 않았다고 하던 것. 오피스텔과 합친 값은 있다."""
        gu = {"청주 흥덕구": {}, "청주 청원구": {}}
        v = {"모두 작은": [4.5, 58, .8, None, 6, None], "오피스텔 작은": [4.6, 54, .8, None, 6, None]}
        sheet = {"시도": {"충북": {"구": gu, "동": {}, "모두": {}, "변화": {"까지": "202612", "모두": v, "구": {"청주 흥덕구": v}, "동": {}}}}}
        a = rooms.drift("청주 빌라 월세 작년보다 비싸졌어?", sheet, [("충북", "청주시", "")], ["빌라"], "빌라", "작은", "빌라", False)["답"]
        self.assertTrue(a.startswith("청주시에는 두 해에 모두 계약된 빌라가 모자라 오피스텔과 빌라를 합친 값으로 답합니다. 충북 청주시의 오피스텔과 빌라 월세는 1년 사이 흥덕구는 4.5% 올랐습니다."), a)

    def test_which_province(self):
        """「인구 제일 많은 도」에 읍면동 순위로 답하던 것."""
        for q, want in (("인구 제일 많은 도", "인구 제일 많은 시도"), ("노인 제일 적은 도는 어디야", "노인 제일 적은 시도는 어디야"), ("도별 인구 순위", "시도별 인구 순위"), ("제일 추운 도 어디야", "제일 추운 곳 어디야"), ("오늘 제일 더운 시도는", "오늘 제일 더운 곳은")):
            self.assertEqual(words.typo(q), want)
        for q in ("인구 제일 많은 도시", "가게 많은 도로", "차 많은 도심", "기온 높은 도시는"):
            self.assertNotIn("시도", words.typo(q), q)

    def test_dearest_where_several_gu_make_one_name(self):
        """「일산」은 구 둘이다. 거래가 적다고 하지 않고 구마다 말한다."""
        top = lambda v: {"때": ["2021-10", "2021-12"] if v else ["2026-10", "2026-12"], "그때보다(%)": v}  # noqa: E731
        r = {"지역": "경기", "최고": top(-9.0), "구": [{"구": "고양 일산동구", "최고": top(-20.0)}, {"구": "고양 일산서구", "최고": top(0.0)}]}
        a = money.peak_near("일산 집값 고점", "구", {"구": "일산", "안": ["고양 일산동구", "고양 일산서구"]}, "일산", r)
        self.assertTrue(a["답"].startswith("일산 전체를 합친 값은 없어 구마다 답합니다. 고양 일산동구는 2021년 10~12월이 가장 비쌌고, 지금은 그때보다 20.0% 낮습니다. 고양 일산서구는 지금이 가장 비쌉니다."), a["답"])

    def test_stock_on_the_day_after_a_holiday(self):
        """「삼성전자 어제 종가」를 1월 2일에 물으면 어제 시장이 쉬었다는 말이 먼저다."""
        self.assertEqual(money.no_deal("삼성전자 어제 종가", date(2027, 1, 2)), "어제는 새해 첫날이라 주식시장이 열리지 않았습니다. ")
        self.assertEqual(money.no_deal("오늘 삼성전자 주가", date(2027, 1, 2)), "오늘은 토요일이라 주식시장이 열리지 않는 날입니다. ")
        self.assertEqual(money.no_deal("삼성전자 어제 종가", date(2027, 1, 6)), "")
        self.assertEqual(money.no_deal("삼성전자 얼마야", date(2027, 1, 2)), "")

    def test_rent_compared_with_last_year(self):
        """「은평구 빌라 전세 작년과 비교」에 지금 값만 말하던 것."""
        for q in ("은평구 빌라 전세 작년과 비교", "서울 원룸 월세 작년이랑 비교해줘", "빌라 전세 1년 전이랑 비교", "월세 작년하고 얼마나 비교돼"):
            self.assertRegex(q, rooms.MOVE)
        for q in ("은평구 빌라 전세 마포구와 비교", "작년에 지은 빌라 월세"):
            self.assertNotRegex(q, rooms.MOVE)

    def test_air_of_the_capital_area(self):
        """「수도권 미세먼지」를 찾지 못했다고 하던 것. 서울과 인천, 경기를 한 문장씩 답한다."""
        ask = lambda q: {"됨": True, "답": f"{q}은 「좋음」입니다(오전 4시 기준). 뒤의 말입니다.", "알림": ""}  # noqa: E731
        got = aside.turned("수도권 미세먼지 지금 어때", ask)
        self.assertEqual([got["한줄"], *got["본문"][:2]], [f"{k} 미세먼지 지금 어때은 「좋음」입니다(오전 4시 기준)." for k in ("서울", "인천", "경기")])
        self.assertIn(" ".join([got["한줄"], *got["본문"]]), got["답"])
        self.assertIsNone(aside.capital_air("수도권 내일 추워?", ask))
        self.assertIsNone(aside.capital_air("수도권 미세먼지", lambda q: ask(q) | {"됨": "인천" not in q}))

    def test_what_was_left_on_january_second(self):
        """「고령군 인구」를 나이 많은 사람으로, 「금 지금 쌀 때야」를 모르는 말로 읽던 것. 고속도로와 전남광주는 바꿔 묻고 밝힌다."""
        self.assertFalse(re.search(town.WHO[0][0], "고령군 인구"))
        self.assertTrue(re.search(town.WHO[0][0], "고령 인구"))
        from analyst.ask import gold
        for q in ("금 지금 쌀 때야?", "금 싼 편이야?", "금 비싼 편이야"):
            self.assertRegex(q, gold.GOLD)
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        for q, want in (("서해안 고속도로 눈길이야?", "충남 길 미끄러워?"), ("내일 영동고속도로 눈 와?", "내일 강원 눈 와?"), ("전남광주 화재", "광주 화재")):
            self.assertTrue(aside.turned(q, ask)["답"].endswith(f"답합니다. {want}") or aside.turned(q, ask)["답"].endswith(f"물어보세요. {want}"), aside.turned(q, ask))
        self.assertIsNone(aside.turned("영동고속도로 막혀?", ask))

    def test_years_ago_is_a_comparison(self):
        """「전기 5년 전보다 많이 써?」에 2022년 값만 말하던 것. 자료가 그해까지 없으면 첫해와 비교하고 밝힌다."""
        asked = []
        ask = lambda q: (asked.append(q), {"됨": True, "답": f"2026년에는 {re.search('20[01][0-9]년보다|202[0-5]년보다', q)[0]} 더 썼습니다.", "알림": ""})[1]  # noqa: E731
        for q, today, want, front in (("전기 5년 전보다 많이 써?", date(2027, 1, 2), "2021년보다 전기 많이 써?", ""), ("전기 사용량 10년 전보다 늘었어", date(2027, 1, 2), "2021년보다 전기 사용량 늘었어", "전기 사용량 자료는 2021년부터"),
                                      ("석탄 비중 5년 전보다 줄었어?", date(2027, 1, 2), "2026년 석탄 비중 줄었어 2024년보다", "발전원 자료는 2024년부터"), ("도매가격 3년 전보다 올랐어?", date(2026, 8, 2), "2023년보다 도매가격 올랐어?", "")):
            got = aside.since(q, today, ask)
            self.assertEqual(asked[-1], want)
            self.assertTrue(got["답"].startswith(front or "2026년에는"), got["답"])
        for q in ("전기요금 5년 전보다 올랐어?", "부산 인구 10년 전보다 줄었어", "전기 1년 전보다 늘었어?", "작년 여름 전기 3년 전보다 많이 썼어?", "전기차 3년 전보다 늘었어?", "가스공사 주가 3년 전보다 올랐어?"):
            self.assertIsNone(aside.since(q, date(2027, 1, 2), ask), q)

    def test_safe_town_is_about_crime(self):
        """「혼자 사는 여자 안전한 동네 서울」에 혼자 사는 집의 비율을 답하던 것."""
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        for q in ("혼자 사는 여자 안전한 동네 서울", "여자 혼자 살기 안전한 동네 서울"):
            self.assertEqual(aside.safe(q, ask)["답"], "안전한 동네 서울")
        for q in ("서울 안전한 동네", "혼자 사는 여자 많은 동네", "혼자 사는 노인 비율"):
            self.assertIsNone(aside.safe(q, ask), q)
        self.assertRegex("부산에서 어디가 안전해?", facts.CRIME)

    def test_golf_with_the_place_at_the_end(self):
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        self.assertTrue(aside.outing("내일 골프 쳐도 돼 여주", ask)["답"].endswith("내일 여주 날씨 어때?"))
        self.assertTrue(aside.outing("대전 산책해도 돼 내일", ask)["답"].endswith("내일 대전 날씨 어때?"))

    def test_index_day_of_that_year(self):
        """「코스닥 작년에 제일 많이 떨어진 날」에 한 해의 변화를 말하던 것."""
        x = {"날": "2026-12-29", "종가": 761.8, "처음": "2020-01-02", "달마다": {"2026-11": 736.5, "2026-12": 761.8}, "가장 내린 날": ["2026-03-04", -14.0, 978.44], "가장 오른 날": ["2020-03-20", 9.2, 467.75]}
        q, today = "코스닥 작년에 제일 많이 떨어진 날", date(2027, 1, 2)
        self.assertTrue(money.big_day("코스닥", x, q, today)["답"].startswith("2026년에 코스닥이 하루에 가장 많이 내린 날은 2026-03-04입니다. 14.00% 내려 978.44로 마감했습니다. 2020년부터의 자료를 통틀어서도"))
        self.assertIsNone(money.big_day("코스닥", x, "코스닥 작년에 제일 많이 오른 날", today))  # 그해의 날을 아직 모른다
        x["해마다"] = {"2026": {"가장 오른 날": ["2026-03-05", 14.1, 1116.41]}}
        self.assertNotIn("통틀어서도", money.big_day("코스닥", x, "코스닥 작년에 제일 많이 오른 날", today)["답"])
        self.assertIsNone(money.big_day("코스닥", x, "코스닥 작년에 얼마나 떨어졌어", today))

    def test_cheapest_oil_in_any_order(self):
        for q in ("기름 어디가 제일 싸 경기도", "기름 제일 싼 데", "기름 어디서 넣는 게 싸"):
            self.assertRegex(q, oil.OIL)

    def test_name_only_asks_the_price(self):
        """「부평구 전세」에 얼마인지는 말하지 않고 1년 변화만 말하던 것. 올랐는지를 물으면 그대로 변화부터 말한다."""
        for q in ("부평구 전세", "서울 집값", "송도 아파트", "수원 아파트 시세?", "해운대 아파트 매매가는?"):
            self.assertRegex(q, money.JUST_NAME)
        for q in ("부평구 전세 올랐어?", "서울 집값 요즘 어때", "인천 아파트 단지"):
            self.assertNotRegex(q, money.JUST_NAME)
        g = GU | {"구": "부평구", "㎡당(만원)": 534, "1년(%)": 1.5, "전세 1년(%)": 6.6, "전세가율(%)": 73.1, "전세 84㎡(만원)": 31000}
        self.assertTrue(money._gu(g, {"지역": "인천", "구": [g], "지수": {"2026-12": 100.0}}, True, True)["답"].startswith("부평구 아파트 전세금은 84㎡ 안팎의 중간값이 3억 1,000만 원입니다."))

    def test_is_this_town_safe(self):
        """「노원구 안전해?」를 모르는 말이라고 하던 것. 아는 지역 이름일 때만 범죄 통계로 답한다."""
        data = SimpleNamespace(town=SimpleNamespace(at={"노원구": 1, "해운대": 1, "부산": 1}))
        ask = lambda q: {"됨": True, "답": q, "알림": ""}  # noqa: E731
        for q, want in (("노원구 안전해?", "노원구 범죄 얼마나 일어나?"), ("부산 해운대 살기 안전한가", "부산 해운대 범죄 얼마나 일어나?")):
            self.assertTrue(aside.near_safe(q, data, ask)["답"].endswith(want))
        for q in ("석촌호수 안전해?", "전기차 안전해?", "노원구 안전한 동네 어디야 추천", "노원구 눈길 안전해?"):
            self.assertIsNone(aside.near_safe(q, data, ask), q)

    def test_trip_weather_and_mask(self):
        from analyst.ask import words
        for q, want in (("이번 주말 제주 여행 날씨 어때", "이번 주말 제주 날씨 어때"), ("내일 마스크 필요해", "내일 마스크 써야 돼"),
                        ("마스크 챙겨야 돼?", "오늘 마스크 써야 돼")):
            self.assertEqual(words.typo(q), want)

    def test_least_and_fees(self):
        """「제일 조금 썼어」는 가장 적게. 관리비에는 집값을 말하지 않고 자료가 없다고 한다."""
        self.assertIn("제일 적게 썼어", words.typo("전기 어제 몇 시에 제일 조금 썼어"))
        data = SimpleNamespace(town=None)
        for q in ("아파트 관리비 평균 얼마야", "관리비 얼마야", "송도 아파트 관리비"):
            self.assertEqual(aside.answer(q, data, None, None, date(2027, 1, 2))["답"], aside.NO_FEES)

    def test_half_or_twice_of_other_home_price(self):
        """「은평구 집값 마포구 반값이야?」에 「반값」을 못 넣었다고 하던 것."""
        said = {"은평구랑 마포구 집값 비교": "지난 1년 아파트값 변화는 은평구가 더 높습니다. 1㎡ 값은 은평구 1,125만 원, 마포구 1,871만 원입니다.",
                "강남구랑 노원구 집값 비교": "1㎡ 값은 노원구 1,075만 원, 강남구 3,700만 원입니다.",
                "부산랑 서울 집값 비교": "84㎡ 안팎 아파트의 중간값은 서울 10억 9,000만 원, 부산 4억 6,800만 원입니다."}
        ask = lambda q: {"됨": True, "답": said[q], "알림": "", "한줄": said[q], "본문": []}  # noqa: E731
        for q, want in (("은평구 집값 마포구 반값이야?", "은평구 아파트값은 1㎡로 치면 마포구의 60%쯤입니다."), ("강남구 집값 노원구 두 배야?", "강남구 아파트값은 1㎡로 치면 노원구의 3.4배쯤입니다."),
                        ("부산 집값이 서울 반이야?", "부산 아파트값은 84㎡ 안팎의 중간값으로 보면 서울의 43%쯤입니다.")):
            r = aside.half(q, ask)
            self.assertEqual(r["한줄"], want)
            self.assertTrue(r["답"].startswith(want) and r["본문"], q)
        for q in ("은평구랑 마포구 집값 비교", "서울 아파트 반값 분양", "집값 반토막 났어?"):
            self.assertIsNone(aside.half(q, ask), q)

    def test_stock_over_half_a_year(self):
        """「삼성전자 반년 전보다」에 1년 사이의 변화를 말하던 것."""
        code = "005930"
        n = 0
        for c in code:
            n = (n * 7 + ord(c)) % 64
        files = {"dashboard/chart/names.json": {"회사": [["삼성전자", code]]},
                 f"dashboard/chart/s{n}.json": {"날짜": "2026-12-29", "축": {"주": ["2026-06-19", "2026-06-26", "2026-07-03"], "날": ["2026-12-29"], "달": ["2024-12", "2026-12"]},
                                                "종목": {code: {"값": 120, "주": [90, 100, 110], "날": [120], "달": [60, 120]}}}}
        live = SimpleNamespace(get=files.get)
        say = lambda q: facts.months_back("삼성전자", None, {}, q, live)  # noqa: E731
        self.assertEqual(say("삼성전자 6개월 전보다 올랐어?"), "삼성전자는 6개월 사이 20.0% 올랐습니다. 2026년 6월 26일 종가는 100원이었고, 2026년 12월 29일 종가는 120원입니다. ")
        self.assertIn("2년 사이 100.0% 올랐습니다. 2024년 12월의 마지막 종가는 60원", say("삼성전자 2년 사이"))
        for q in ("삼성전자 1년 전보다", "삼성전자 3개월 전보다", "삼성전자 주가", "삼성전자 4년 전보다"):  # 재어 둔 기간이거나 그때 값이 없다
            self.assertEqual(say(q), "", q)

    def test_first_sunrise_of_the_year(self):
        from analyst.ask import sun
        for q in ("올해 첫 일출 몇 시였어 울산", "새해 첫 해돋이 울산"):
            self.assertIn("오전 7시 32분", sun.reply(q, date(2027, 1, 2))["답"], q)

    def test_icy_road_in_a_town_without_a_station(self):
        from analyst.ask import nearby
        for q in ("내일 길 얼었을까 의정부", "내일 의정부 길 미끄러워?"):
            self.assertRegex(q, nearby.SKY)

    def test_home_tax_and_places_to_live(self):
        """「종부세 내려면 집값 얼마부터야」에 시도마다의 집값을 말하던 것, 「어디 살 수 있어」를 앞날을 묻는 말로 읽던 것."""
        data = SimpleNamespace(town=None)
        for q, want in (("종부세 내려면 집값 얼마부터야", "hometax"), ("재산세 얼마야", "wetax")):
            r = aside.answer(q, data, None, None, date(2027, 1, 2))
            self.assertFalse(r["됨"])
            self.assertIn(want, r["답"])
        self.assertNotRegex("전세 2억으로 수원에서 어디 살 수 있어", money.AHEAD)
        self.assertRegex("서울에서 어디 살까", money.AHEAD)

    def test_names_read_as_other_words(self):
        """「삼성1동 인구」를 회사로, 「한산면 카페」를 붐비는 정도로, 「금사면 인구」를 금값으로, 「거제1동」을 「거1동」으로 읽던 것. 「남구 용호동」은 남구가 여러 곳이어도 하나다."""
        rows = [(0, "삼성1동", 120, 9), (1, "금사면", 50, 1), (2, "한산면", 40, 5), (3, "거제1동", 90, 7), (4, "용호1동", 300, 20), (5, "봉덕1동", 290, 0), (6, "중흥1동", 200, 4), (7, "상무1동", 210, 3)]
        raw = {"달": {"인구": "2026-11", "앞인구": "", "가게": "2026-09", "일자리": "2026-11"}, "칸": PLACE_COLS,
               "시군구": [["서울특별시", "강남구"], ["경기도", "여주시"], ["충청남도", "서천군"], ["부산광역시", "연제구"], ["부산광역시", "남구"], ["대구광역시", "남구"], ["전남광주통합특별시", "북구"], ["전남광주통합특별시", "서구"], ["전남광주통합특별시", "순천시"]],
               "동": [[i, d, *(n if c == "인구" else k if c == "비알코올" else 1 for c in PLACE_COLS)] for i, d, n, k in rows], "못견줌": []}
        raw["동"] += [[i, "다른동", *(1 for _ in PLACE_COLS)] for i in range(9)]
        t = town.Town(raw)
        for q, want in (("삼성1동 인구", "강남구 삼성1동에는 120명"), ("여주시 금사면 인구", "금사면에는 50명"), ("서천군 한산면 카페 몇 개야", "한산면에는 카페가 5곳"),
                        ("거제1동 인구", "연제구 거제1동에는 90명"), ("남구 봉덕1동 카페 몇 개야", "대구 남구 봉덕1동에는 카페가 없습니다"), ("전남 북구 중흥1동 인구", "북구 중흥1동에는 200명")):
            self.assertIn(want, (town.exact(q, t) or {}).get("답", ""), q)
        for q in ("삼성전자 인구", "연제구 삼성1동 인구", "삼성1동 집값", "한산한 동네 어디야", "강남구 인구"):  # 그 구에 없는 동이거나 동 이름이 아니다
            self.assertIsNone(town.exact(q, t), q)
        self.assertIn("부산 남구 용호1동에는 300명", town.reply("남구 용호동 인구", t)["답"])
        self.assertIn("이름이 같은 곳이 2곳", town.reply("남구 인구", t)["답"])

    def test_names_written_another_way(self):
        """「성화·개신·죽림동」처럼 점을 찍은 것과, 읍이 된 뒤에도 「구지면」이라 부르는 것."""
        raw = {"달": {"인구": "2026-11", "앞인구": "", "가게": "2026-09", "일자리": "2026-11"}, "칸": PLACE_COLS, "시군구": [["충청북도", "청주시 서원구"], ["대구광역시", "달성군"], ["경기도", "남양주시"], ["인천광역시", "강화군"]],
               "동": [[i, d, *(n if c == "인구" else 1 for c in PLACE_COLS)] for i, d, n in ((0, "성화개신죽림동", 70), (1, "구지읍", 80), (2, "화도읍", 90), (3, "화도면", 10), *((i, "다른동", 1) for i in range(4)))], "못견줌": []}
        t = town.Town(raw)
        for q, want in (("성화·개신·죽림동 인구", "70명"), ("구지면 인구", "구지읍에는 80명"), ("화도면 인구", "화도면에는 10명")):
            self.assertIn(want, town.reply(q, t)["답"], q)

    def test_company_names_with_other_words(self):
        """「영원무역 매출」을 무역 통계로, 「경보제약 영업이익」을 기상특보로 읽어 답하지 못하던 것."""
        from analyst.ask import company
        firm = lambda n: ["0", None, [2025, [n, 1, 1], [1, 1, 1], [1, 1, 1], 1, 1], None]  # noqa: E731
        files = {company.SHEET: {"해": 2025, "올해": 2026, "회사": {"영원무역": firm(41000), "경보제약": firm(2641)}},
                 company.STOCKS: {"날": "2026-12-29", "종목": {"영원무역": [1], "경보제약": [1]}}}
        d = SimpleNamespace(live=SimpleNamespace(get=files.get), town=None)
        self.assertIn("4.1조 원", company.exact("영원무역 2025년 매출", d, date(2027, 1, 2))["답"])
        self.assertIn("2,641억 원", company.exact("경보제약 매출 얼마야?", d, date(2027, 1, 2))["답"])
        for q in ("무역 매출", "카페 매출 얼마야", "매출 제일 많은 회사", "영원무역 주가"):
            self.assertIsNone(company.exact(q, d, date(2027, 1, 2)), q)

    def test_rent_raise_limit(self):
        for q in ("전세 사는데 집주인이 5% 올려달래", "전월세 상한제 몇 퍼센트", "전세 갱신할 때 얼마까지 올릴 수 있어"):
            self.assertIn("5%까지만", aside.lease(q)["한줄"], q)
        self.assertIn("한 번 쓸 수 있고", aside.lease("계약갱신청구권 몇 번 쓸 수 있어")["한줄"])
        self.assertEqual(words.typo("월급날인데 삼겹살값 얼마"), "삼겹살값 얼마")
        self.assertIn("10%는 법의 한도를 넘습니다", aside.lease("집주인이 월세 10% 올려달래")["한줄"])
        for q in ("서울 전세 1년 사이 5% 올랐어?", "전세 오를까", "상가 월세 올려달래", "집주인이 월세 올려달래 부평 시세 얼마야", "월세 많이 오른 동네"):
            self.assertIsNone(aside.lease(q), q)

    def test_wholesale_per_kwh_and_snow(self):
        self.assertIn("도매가격 얼마야", words.typo("전기 1kWh에 얼마야 요즘 도매로"))
        self.assertEqual(words.typo("강릉 눈 오나"), "강릉 눈 와")
        self.assertIn("300kWh", words.typo("300kWh 쓰면 도매가격으로 얼마야"))

    def test_hottest_single_day_by_place(self):
        """「작년에 제일 더운 날 어디였어」에 한 해의 평균기온이 높은 곳을 말하던 것."""
        at = pd.MultiIndex.from_product([pd.date_range("2026-01-01", "2026-12-31"), ["양산", "서귀포"]])
        d = pd.DataFrame({"기온": [10.0, 18.0] * 365, "최저": [5.0, 14.0] * 365, "최고": [15.0, 22.0] * 365, "강수": 0.0, "눈": 0.0}, index=at)
        d.loc[(pd.Timestamp("2026-08-02"), "양산"), "최고"] = 41.2
        say = lambda q: spots.rank(q, d, "작년에", None)[0]  # noqa: E731
        self.assertIn("높이 올라간 곳은 양산입니다. 2026-08-02에 41.2°C", say("제일 더운 날 어디였어"))
        self.assertIn("평균기온으로 가장 따뜻했던 곳은 서귀포", say("제일 더웠던 곳 어디야"))
        self.assertIn("서귀포(14.0°C)", say("최저기온 제일 높았던 곳"))

    def test_home_price_of_a_past_year(self):
        self.assertEqual(money.then_year("안양 동안구 2021년 집값", 2027), 2021)
        self.assertIsNone(money.then_year("2021년 동안 집값", 2027))
        r = money.past({money.YEARS: {"2021": 22601}, "㎡당(만원)": 178}, "남해군", 2021, 6)
        self.assertIn("2억 2,601만 원이었습니다. 최근 1년에는 그 크기가 거의 팔리지 않아", r["답"])

    def test_population_before_2015(self):
        from analyst.ask import long_ago
        d = SimpleNamespace(live=SimpleNamespace(get={long_ago.LONG: {"인구": {"서울특별시": ["201101", list(range(1, 61))]}}}.get))
        self.assertEqual(long_ago.older(d, "서울", [2015, 2016], [100, 101]), ([2011, 2012, 2013, 2014, 2015, 2016], [12, 24, 36, 48, 100, 101]))
        self.assertEqual(long_ago.older(d, "인천 부평구", [2015], [1]), ([2015], [1]))

    def test_young_month_and_mountain_names(self):
        """1월 2일에 「1월에 전기 제일 많이 쓰는 시간」을 물으면 쉬는 날 이틀로 답하던 것, 「북한산」을 북한으로 읽던 것."""
        self.assertEqual(words.young_month("1월에 전기 제일 많이 쓰는 시간", date(2027, 1, 2)), "2026년 1월에 전기 제일 많이 쓰는 시간")
        for q in ("올해 1월에 전기 많이 쓰는 시간", "11월에 전기 제일 많이 쓰는 시간", "1월 추워?"):
            self.assertEqual(words.young_month(q, date(2027, 1, 2)), q)
        self.assertEqual(words.young_month("1월에 전기 제일 많이 쓰는 시간", date(2027, 1, 20)), "1월에 전기 제일 많이 쓰는 시간")
        self.assertNotIn("우리나라 자료만", planner.cannot("북한산"))
        self.assertNotRegex("북한산", live.CALM)
        self.assertRegex("지금 한산한 곳", live.CALM)

    def test_loan_rate_without_a_percent_sign(self):
        """「대출 2억 금리 4.5」에서 금리를 놓치고 평균 금리로 계산하던 것."""
        for q, a in (("대출 2억 금리 4.5", "대출 2억 금리 4.5%"), ("3억 금리 4로 30년 대출", "3억 금리 4%로 30년 대출"), ("금리 4.5에 2억 대출", "금리 4.5%에 2억 대출")):
            self.assertEqual(words.typo(q), a)
        for q in ("대출 2억 금리 4.5%", "금리 4.5 %", "금리 2025년 1월", "금리 12월", "이자 50만 원", "금리 0.25%p 오르면", "금리 3번 올랐어", "대출 금리 2 프로"):
            self.assertEqual(words.typo(q), q)

    def test_park_by_the_apartment(self):
        """「우리 아파트 단지 옆에 공원 있나 목동」에 집값으로 답하던 것."""
        self.assertEqual(words.typo("우리 아파트 단지 옆에 공원 있나 목동"), "공원 있나 목동")
        self.assertEqual(words.typo("아파트 근처에 공원 있어? 송도"), "공원 있어? 송도")
        for q in ("아파트 단지 옆 공원이 집값에 영향 줘?", "목동 아파트 얼마야"):
            self.assertIn("아파트", words.typo(q))

    def test_home_price_from_two_years_ago(self):
        self.assertEqual(words.typo("세종 아파트 재작년보다 떨어졌어?"), "세종 아파트 2년 전보다 떨어졌어?")
        self.assertIn("재작년", words.typo("코스피 재작년보다 올랐어?"))

    def test_how_many_days_the_index_rose(self):
        """「작년에 코스피 오른 날이 많아 내린 날이 많아」에 한 해의 변화만 말하던 것."""
        days = pd.bdate_range("2024-12-31", "2026-12-29")
        s = pd.Series([100 + (i % 3) for i in range(len(days))], days, dtype=float)
        x = market.moves(s) | {"날": "2026-12-29", "종가": 101.0, "달마다": {"2026-11": 101.0, "2026-12": 102.0}}
        g, today = x["해마다"]["2026"], date(2027, 1, 2)
        up = int((s.pct_change()["2026"] > 0).sum())
        self.assertEqual(g["오른 날수"], up)
        for q in ("코스피 작년에 며칠 올랐어", "작년에 코스피 오른 날이 많아 내린 날이 많아", "코스피 올해 며칠 올랐어"):
            self.assertTrue(money.how_often("코스피", x, q, today)["답"].startswith(f"2026년에 코스피가 오른 날은 {up}일, 내린 날은 {g['내린 날수']}일입니다."), q)
        for q in ("코스피 작년에 제일 많이 오른 날", "코스피 며칠 연속 올랐어", "코스피 작년에 얼마나 올랐어"):
            self.assertIsNone(money.how_often("코스피", x, q, today), q)
        del g["오른 날수"]  # 날수를 세기 전에 만든 자료
        self.assertIsNone(money.how_often("코스피", x, "코스피 작년에 며칠 올랐어", today))


    def test_part_of_a_city_is_not_compared_with_it(self):
        """「부산 서면 카페 많아?」에 「부산에 카페가 더 많습니다」라고 하던 것, 「홍대 카페」를 모르던 것."""
        t = Places()
        full_ = lambda q: landmark.turn(q, t)[0]  # noqa: E731
        self.assertEqual(full_("부산 서면 카페 많아?"), "부산 부산진구 부전동 카페 많아?")
        self.assertEqual(full_("서울 홍대 카페 많아?"), "서울 마포구 서교동 카페 많아?")
        self.assertEqual(full_("경기 수원 수원역 근처 카페 몇 개"), "경기 수원시 팔달구 매산동 카페 몇 개")
        self.assertEqual(full_("경주 여행 가는데 황리단길 카페 몇 개야"), "경북 경주시 황남동 카페 몇 개야")
        self.assertEqual(full_("부산이랑 서면 카페 비교"), "부산이랑 부산 부산진구 부전동 카페 비교")
        self.assertEqual(full_("전주 한옥마을 카페 몇 개"), "전북 전주시 완산구 풍남동 카페 몇 개")
        for q in ("홍대 아파트 얼마", "한옥마을 카페 몇 개", "안목 있는 카페"):  # 집값은 money.NICK이 걸친 동까지 밝힌다. 어느 도시인지 모르는 이름은 바꾸지 않는다
            self.assertIsNone(landmark.turn(q, t), q)
        for k, (side, gu, dong) in landmark.HERE.items():
            self.assertRegex(gu, r"^(?:[가-힣]+시(?: [가-힣]+구)?|[가-힣]+구)$", k)
            self.assertIn(side, set(town.SIDO) | {"광주", "전남"}, k)
            self.assertTrue(dong.endswith("동"), k)

    def test_station_and_address_names(self):
        """「서현역 카페 몇 개」를 모르고, 「수원 율전동 카페」에 이름이 같은 다른 도시의 동을 답하던 것."""
        t = Places()
        ask = lambda q: {"됨": "가0나동" in q or "나동" not in q, "답": q, "알림": ""}  # noqa: E731
        rows = next(c[1] for c in t.at["가0나동"])
        with mock.patch.object(landmark.around, "attach", return_value=True), mock.patch.object(landmark.around, "stop", return_value=rows):
            d = SimpleNamespace(town=t, live=object(), money={})
            self.assertIn("가나역이 있는 경기 수원시 가0나동으로 답합니다.", landmark.reply("가나역 근처 카페 몇 개", d, ask)["답"])
            for q in ("가나역 아파트 얼마", "가나역이랑 다라역 카페 비교", "지금 가나역 카페 붐벼?"):
                self.assertIsNone(landmark.reply(q, d, ask), q)
        nation = {"경기": {"동": [{"구": "수원시", "동": "율전동"}]}, "충남": {"동": [{"구": "천안시", "동": "봉명동"}]}, "충북": {"동": [{"구": "청주 흥덕구", "동": "봉명동"}]}}
        d = SimpleNamespace(town=t, live=None, money={"nation": nation})
        for q in ("수원 율전동 카페 몇 개", "율전동 카페 몇 개"):
            self.assertEqual(landmark.reply(q, d, ask)["답"], "율전동은 주소에만 쓰는 이름이라 따로 센 값이 없어, 그 동이 있는 경기 수원시로 답합니다. 경기 수원시 카페 몇 개", q)
        for q in ("봉명동 카페 몇 개", "전주 율전동 카페 몇 개", "율전동 아파트 얼마"):  # 여러 곳이거나, 적은 도시에 없거나, 집값을 물은 것
            self.assertIsNone(landmark.reply(q, d, ask), q)

    def test_not_this_but_that(self):
        """「휘발유 말고 경유」 「네이버 말고 카카오 주가」에 둘을 비교하던 것, 「두바이유」의 「이유」를 까닭으로 읽던 것."""
        for q, a in (("휘발유 말고 경유 얼마야", "경유 얼마야"), ("두바이유 말고 그냥 동네 경유값 얼마야 김해", "경유값 얼마야 김해"), ("네이버 말고 카카오 주가", "카카오 주가"), ("삼성전자 말고 SK하이닉스 시총", "SK하이닉스 시총"), ("택시 기사인데 경유 말고 LPG 얼마야", "LPG 얼마야")):
            self.assertEqual(words.wordy(q), a)
        for q in ("LPG 얼마야", "김해 등유 가격"):  # 주유소 값이 있는데 「몇 원인지는 자료에 없어」라고 하던 것
            self.assertIsNone(prices.reply(q, SimpleNamespace(live=SimpleNamespace(get=self.fail)), date(2027, 1, 2)), q)
        for q in ("삼성전자 말고 제일 많이 오른 주식", "서울 말고 부산 집값", "삼성전자 말고 배당 많은 회사"):
            self.assertEqual(words.wordy(q), q)

    def test_shorter_loan(self):
        """「30년 4.2%인데 20년으로 줄이면」에 30년만 답하던 것."""
        self.assertEqual(words.wordy("대출 3억 30년 4.2%인데 20년으로 줄이면 한 달에 얼마야"), "대출 3억 4.2% 30년에서 20년으로 바꾸면 한 달에 얼마야")
        self.assertIn("30년에서 20년으로 바꾸면", words.wordy("3억 30년 4%인데 기간을 20년으로 줄이면?"))
        for q in ("인구 10년 전보다 5년으로 줄이면", "3억 30년 갚으면 한 달에 얼마"):
            self.assertEqual(words.wordy(q), q)

    def test_own_story_first(self):
        self.assertEqual(words.wordy("치과 개원하려는데 세종에 치과 몇 개나 있어"), "세종에 치과 몇 개나 있어")
        self.assertEqual(words.wordy("보일러 얼까봐 그러는데 이번 주 제일 추운 날 언제야"), "보일러 얼까봐 이번 주 제일 추운 날 언제야")
        turn = lambda q: next(f"{t[2]}{re.sub(t[0], t[1], q, count=1)}" for t in aside.TURN if re.search(t[0], q))  # noqa: E731
        self.assertEqual(" ".join(turn("가습기 틀어야 돼 서울").split()), "집 안의 습도는 자료에 없어 바깥 습도로 답합니다. 습도 서울")
        self.assertEqual(" ".join(turn("가습기 틀어야 돼? 오늘 서울 건조해?").split()), "집 안의 습도는 자료에 없어 바깥 습도로 답합니다. 오늘 서울 건조해?")

    def test_errand_and_job_before_the_weather(self):
        """「교회 가는 길 추워?」가 여는 교회를, 「온천 가는데 아산」이 부산 온천동을 찾던 것."""
        for q, want in (("내일 새벽기도 가는 길 추울까", "추울까"), ("온천 가는데 아산 길 미끄러울까", "아산 길 미끄러울까"), ("치킨집 사장인데 이번 주말 비 오나 의정부", "이번 주말 비 오나 의정부"),
                        ("소한인데 얼마나 추워 서울", "얼마나 추워 서울")):
            got = words.wordy(q)
            self.assertTrue(got.endswith(want), (q, got))
            self.assertIsNone(re.search("교회|기도|온천|사장|소한", got), got)
        self.assertEqual(words.wordy("소한 언제야"), "소한 언제야")

    def test_turned_questions_of_january(self):
        turn = lambda q: " ".join(next((f"{t[2]}{re.sub(t[0], t[1], q, count=1)}" for t in aside.TURN if re.search(t[0], q)), q).split())  # noqa: E731
        self.assertEqual(turn("아파트 거래 많아졌나 수원 영통"), "아파트 거래량 늘었어 수원 영통")
        self.assertEqual(turn("산책하기 좋은 동네 서울"), "산책하기 좋은지는 자료에 없어 공원이 많은 동네로 답합니다. 공원 많은 동네 서울")
        self.assertEqual(turn("공원 많은 동네 산책하기 좋은 서울"), "산책하기 좋은지는 자료에 없어 공원이 많은 동네로 답합니다. 공원 많은 동네 서울")
        self.assertEqual(turn("밤에 집 전기 쓰면 싸?"), "집 전기요금 밤에 싸?")
        self.assertTrue(turn("경매로 살 만한 아파트 인천").startswith("경매에 나온 집과 낙찰된 값은 자료에 없어"))
        self.assertTrue(turn("원자력 비중 역대 최고 언제야").endswith("원자력 비중 가장 높았던 날 언제야"))
        for q in ("주식 거래 많아졌어?", "경매 절차 어떻게 돼 아파트", "원자력 비중 얼마야", "산책하기 좋은 날 언제야"):
            self.assertEqual(turn(q), q)

    def test_holidays_on_chosen_weekdays(self):
        say = lambda q: days.reply(q, date(2027, 1, 2))["답"]  # noqa: E731
        self.assertIn("2월 8일(월)", say("올해 금요일이나 월요일에 쉬는 공휴일 언제야"))
        self.assertNotIn("(수)", say("올해 금요일이나 월요일에 쉬는 공휴일 언제야"))

    def test_first_days_of_a_month_use_the_usual_month(self):
        """1월 2일의 「1월 제주 추워?」에 1월 1일 하루로 답하던 것."""
        asked = []
        def ask(q):
            asked.append(q)
            text = "1월 제주의 하루 평균기온은 보통 6.4°C입니다." if "평년" in q else "앞으로 두 주는 춥습니다."
            return {"됨": True, "답": text, "한줄": text, "본문": []}
        got = aside.young_sky("1월 제주 추워?", date(2027, 1, 2), ask)
        self.assertEqual((asked, got["본문"]), (["1월 제주 평년 기온", "앞으로 2주 제주 날씨 어때?"], ["앞으로 두 주는 춥습니다."]))
        self.assertTrue(aside.young_sky("1월 날씨 제주", date(2027, 1, 2), ask))
        self.assertEqual(asked[2], "1월 제주 평년 기온")
        for q, d in (("1월 제주 추워?", 20), ("작년 1월 제주 추웠어?", 2), ("2월 제주 추워?", 2), ("1월 5일 제주 추워?", 2), ("1월 들어 기온", 2), ("1월 둘째 주 날씨 어때", 2)):
            self.assertIsNone(aside.young_sky(q, date(2027, 1, d), ask), q)

    def test_month_habit_counts_years(self):
        """「코스피 1월에 보통 올라?」에 지난해 1월 하나만 답하던 것."""
        s = {"2023-12": 100, "2024-01": 110, "2024-12": 100, "2025-01": 120, "2025-12": 100, "2026-01": 95}
        x = {"날": "2026-12-29", "종가": 100, "달마다": s}
        got = money.month_habit("코스피", x, "코스피 1월에 보통 올라?", date(2027, 1, 2))["답"]
        self.assertIn("코스피는 1월에 오른 해가 더 많았습니다. 2024년부터 2026년까지 3번의 1월 가운데 2번 올랐고, 평균은 8.3%입니다.", got)
        self.assertIn("가장 좋았던 해는 2025년(+20.0%), 가장 나빴던 해는 2026년(-5.0%)", got)
        for q in ("코스피 작년 1월에 보통 얼마였어", "코스피 1월에 올랐어?", "코스피 3월에 보통 올라?"):
            self.assertIsNone(money.month_habit("코스피", x, q, date(2027, 1, 2)), q)

    def test_sunrise_before_an_hour(self):
        """「해 7시 전에 떠?」에 답하지 못하던 것."""
        say = lambda q: sun.reply(q, date(2027, 1, 2))["답"]  # noqa: E731
        self.assertTrue(say("내일 부산 해 7시 전에 떠?").startswith("오전 7시보다 32분 늦게 뜹니다. "))
        self.assertTrue(say("내일 서울 해 6시 전에 져?").startswith("오후 6시보다 34분 먼저 집니다. "))
        self.assertTrue(say("내일 강릉 일출 7시 반 이후야?").startswith("오전 7시 30분보다 10분 늦게 뜹니다. "))
        self.assertIsNone(sun.before("내일 부산 일출 시각", date(2027, 1, 2), None, None))


    def test_all_years_at_once(self):
        """지난 날씨가 열세 해 치가 되자 하나씩 받다가 화면의 끝(열두 번)에 걸려 「서울 영하 10도 아래로 떨어진 날 있어?」가 멈추던 것."""
        now = pd.DataFrame({"기온": [1.0]}, pd.MultiIndex.from_tuples([(pd.Timestamp("2026-11-01"), "서울")]))
        d = SimpleNamespace(live=live.Files(), spots=now, spot_years=list(range(2014, 2027)))
        with self.assertRaises(live.Missing) as got:
            spots.during(d, date(2014, 1, 1), date(2027, 1, 1))
        self.assertEqual(got.exception.args, tuple(f"ask/spots_{y}.json" for y in range(2014, 2027)))

    def test_last_winter_in_january(self):
        """1~2월의 「작년 겨울」을 아직 안 끝난 올겨울로 읽던 것. 11월에는 그대로 둔다."""
        x = pd.Series([1.0] * 24 * 1100, pd.date_range("2024-01-01", periods=24 * 1100, freq="h"))
        say = lambda q, d=date(2027, 1, 2): words.plain(q, d, x, x)  # noqa: E731
        self.assertIn("2025년 겨울", say("작년 겨울 서울 추웠어?"))
        self.assertIn("2024년 겨울", say("재작년 겨울 서울 추웠어?"))
        self.assertIn("작년 겨울", say("작년 겨울 서울 추웠어?", date(2026, 11, 2)))
        both = say("작년 겨울이랑 여름 중 언제 더 많이 썼어?")
        self.assertIn("작년 여름", both)
        self.assertIn("2025년 겨울", both)
        self.assertIn("2025년 여름이랑 2025년 겨울", say("2025년 여름이랑 작년 겨울 중 언제 더 많이 썼어?"))
        self.assertIn("2025년 12월 25일", say("서울 12월 25일 재작년에 몇 도였어"))
        self.assertEqual(words.spell("부평구 집값 일년새 얼마나 변했어"), "부평구 집값 1년 사이 얼마나 변했어")

    def test_open_in_the_past(self):
        """「크리스마스 때 코스피 열렸어?」에 지수의 값을 답하던 것."""
        say = lambda q: (closed.reply(q, date(2027, 1, 2)) or {}).get("답", "")  # noqa: E731
        self.assertTrue(say("크리스마스 때 코스피 열렸어?").startswith("한국 주식시장은 2026년 12월 25일(금)에 쉬었습니다. 공휴일(크리스마스)이었습니다. 그 뒤로 처음 여는 날은 2026년 12월 28일(월)입니다."))
        self.assertTrue(say("12월 31일에 주식시장 열렸어?").startswith("한국 주식시장은 그제 쉬었습니다. 2026년 12월 31일(목)은 한 해의 마지막 날이었습니다."))
        self.assertTrue(say("12월 31일에 은행 열었어?").startswith("은행은 그제 열었습니다."))
        self.assertTrue(say("지난 월요일에 구청 쉬었어?").startswith("구청은 2026년 12월 28일(월)에 열었습니다."))
        self.assertTrue(say("은행 오늘 열어?").startswith("은행은 오늘 쉽니다."))
        for q in ("어제 나스닥 열렸어?", "어제 코스피 왜 쉬었어?", "어제 코스피 얼마에 장 마감했어?"):
            self.assertEqual(closed.past(q, date(2027, 1, 2)), None, q)

    def test_words_inside_place_names(self):
        """평택시를 택시로, 물금읍을 금리로, 귤현동을 귤로 읽던 것."""
        from analyst.ask import rates
        for q in ("평택시 아파트 얼마야", "귤현동 아파트 얼마야"):
            self.assertFalse(any(re.search(p[0], q) for p in prices.ALIAS), q)
        self.assertTrue(any(re.search(p[0], "택시 요금 얼마나 올랐어") for p in prices.ALIAS))
        self.assertTrue(any(re.search(p[0], "감귤값 올랐어?") for p in prices.ALIAS))
        self.assertIsNone(re.search(rates.PAT, "물금리 집값"))
        self.assertTrue(re.search(rates.PAT, "대출 금리"))
        self.assertIsNone(re.search(money.BOUGHT, "선유리 집값"))
        self.assertIsNone(re.search(money.SIDO["부산"], "오산시 부산동 집값"))
        self.assertTrue(re.search(money.SIDO["부산"], "부산동래구 집값"))

    def test_gwangju_in_gyeonggi(self):
        """「광주시 경안동」을 광주광역시에서 찾던 것."""
        nation = {"경기": {"동": [{"구": "광주시", "동": "경안동"}, {"구": "광주시", "동": "송정동"}]}, "광주": {"동": [{"구": "광산구", "동": "송정동"}]}}
        self.assertEqual(money.near_gwangju("광주시 경안동 전세", nation), "경기 광주시 경안동 전세")
        self.assertEqual(money.near_gwangju("광주 송정동 전세", nation), "광주 송정동 전세")

    def test_two_topics_of_a_place(self):
        """「구미 인구랑 집값 같이 알려줘」에 한 가지만 답하던 것."""
        asked = []
        def ask(q):
            asked.append(q)
            return {"됨": True, "답": q, "알림": "", "한줄": q + "입니다.", "본문": [], "줄": [], "그래프": []}
        got = aside.two_topics("구미 인구랑 집값 같이 알려줘", ask)
        self.assertEqual((asked, got["한줄"], got["본문"]), (["구미 인구", "구미 집값"], "구미 인구입니다.", ["구미 집값입니다."]))
        for q in ("구미 집값이랑 전세 알려줘", "인구 많고 집값 싼 곳", "구미 인구 알려줘", "구미랑 포항 인구랑 집값"):
            self.assertIsNone(aside.two_topics(q, ask), q)

    def test_piling_snow_is_not_likelier_than_snow(self):
        """대관령의 쌓일 확률 40%가 비나 눈이 올 확률 35%보다 높게 나오던 것."""
        d = pd.DataFrame({"쌓임": [40.0], "비": [35.0], "최저": [-10.0], "최고": [-3.0], "최저기온": [-10.0], "최고기온": [-3.0]}, pd.MultiIndex.from_tuples([(pd.Timestamp("2027-01-04"), "대관령")]))
        self.assertIn("쌓일 확률은 35%", sky.piled(d, [("대관령", ["대관령"])], "1월 4일", None, "대관령 모레 눈 쌓여?")[0])

    def test_one_thing_instead_of_another(self):
        """「카페 말고 편의점 많은 동네」에 둘 다 많은 곳을 답하던 것."""
        self.assertEqual(words.wordy("카페 말고 편의점 많은 동네 수원"), "편의점 많은 동네 수원")
        self.assertEqual(words.wordy("청라 카페 말고 학원 몇 개"), "청라 학원 몇 개")
        self.assertEqual(words.wordy("카페랑 편의점 많은 동네 수원"), "카페랑 편의점 많은 동네 수원")

    def test_car_wash_follows_the_odds_it_says(self):
        """확률을 40%라고 적고 세차를 해도 된다고 하던 것."""
        self.assertIn("미루는 것이", sky.advice("세차", 38, "내일 광주"))
        self.assertIn("하늘을 살피세요", sky.advice("세차", 25, "내일 광주"))
        self.assertIn("해도 될 것 같습니다", sky.advice("세차", 10, "내일 광주"))

    def test_late_trains(self):
        """「눈 오면 지하철 늦어?」에 전기 자료가 없다고 하던 것."""
        for q, word in (("눈 오면 지하철 늦어?", "눈이 언제"), ("지금 2호선 지연돼?", "2호선이"), ("KTX 지금 연착돼?", "KTX가")):
            self.assertIn(word, closed.late(q)["답"], q)
        for q in ("지하철 막차 몇 시야", "내일 버스 휴일 운행해?", "올해 마지막 날 지하철 연장 운행해?", "지하철역 많은 동네", "버스 요금 올랐어?"):
            self.assertIsNone(closed.late(q), q)

    def test_day_of_the_month_and_spare_days(self):
        day = lambda q: days.reply(q, date(2027, 1, 2))  # noqa: E731
        self.assertEqual(day("카드값 나가는 날이 15일인데 그날 토요일이야?")["답"].strip(), "1월 15일은 금요일이고, 토요일이 아닙니다.")
        self.assertIn("1월 31일(일)입니다", day("31일 무슨 요일이야")["답"])
        self.assertIn("공휴일이 아닌 평일", day("25일 쉬는 날이야?")["답"])
        self.assertIn("2월 9일(화) 설날", day("올해 대체공휴일 며칠")["답"])
        self.assertIn("2월 7일(일)", day("설날 언제야?")["답"])
        for q in ("작년 15일 무슨 요일", "15일 전기 많이 썼어?"):
            self.assertIsNone(days.DAY_ONLY.fullmatch(q), q)

    def test_buying_money_now(self):
        """「엔화 지금 사두는 게 나아?」에 지금 값만 말하던 것."""
        for q in ("엔화 지금 사두는 게 나아?", "유로 사둘까", "환율 지금 바꾸는 게 나을까 기다릴까", "위안화 지금 바꿀까"):
            self.assertTrue(re.search(facts.CHEAP, q) and re.search(facts.WON, q), q)
        self.assertIsNone(re.search(facts.CHEAP, "오늘 환율 얼마야?"))

    def test_two_skies_at_once(self):
        asked = []
        def ask(q):
            asked.append(q)
            return {"됨": True, "답": q, "알림": "", "한줄": q, "본문": [], "줄": [], "그래프": []}
        self.assertEqual(aside.two_skies("서귀포 내일 비 와 바람은?", ask)["답"], "서귀포 내일 비 와? 서귀포 내일 바람 세?")
        for q in ("서귀포 내일 비 와?", "바람 세고 비 오는 날", "내일 비 오면 미세먼지 줄어?"):
            self.assertIsNone(aside.two_skies(q, ask), q)

    def test_half_of_gyeonggi(self):
        """「경기 남부에서 전세 3억」에 파주와 의정부를 답하던 것."""
        gu = [{"구": "파주시"}, {"구": "수원 영통구"}, {"구": "양주시"}]
        data = SimpleNamespace(money={"nation": {"경기": {"지역": "경기", "구": gu, "동": gu}}})
        seen = []
        def ask(q):
            seen.append((q, [d["구"] for d in data.money["nation"]["경기"]["동"]]))
            return {"됨": True, "답": "경기에서 한 곳입니다.", "알림": ""}
        self.assertIn("경기 남부에서 한 곳", aside.half_gyeonggi("경기 남부에서 전세 3억으로 갈 만한 데", data, ask)["답"])
        aside.half_gyeonggi("경기 북부에서 아파트 제일 비싼 동네", data, ask)
        self.assertEqual([s[1] for s in seen], [["수원 영통구"], ["파주시", "양주시"]])
        self.assertEqual(len(data.money["nation"]["경기"]["구"]), 3)
        for q in ("경기 북부 아파트 얼마", "경기 남부 미세먼지", "경기 남부 학원 많은 동네 전세 4억"):
            self.assertIsNone(aside.half_gyeonggi(q, data, ask), q)

    def test_span_starts_with_the_data(self):
        """발전원은 2023년부터인데 「2021년 1월 1일부터의 자료에서 찾았다」고 하던 것."""
        x = pd.Series(1.0, pd.date_range("2023-03-28", "2026-12-31", freq="h"))
        self.assertTrue(ever._span(x, "원자력 가장 많았던 날 언제야", date(2027, 1, 2))[1].startswith("2023-03-28~"))

    def test_city_with_its_ward(self):
        from analyst.ask import heed
        self.assertEqual(heed.missed("수원시 권선구에서 월세 대신 집을 사면?", "권선구에서 월세 대신 사면 한 달에 더 냅니다. 집값"), [])


if __name__ == "__main__":
    unittest.main()
