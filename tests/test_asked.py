"""공개 화면을 써 보며 물은 것과 다르게 답한 질문들. 고친 뒤 다시 어긋나지 않게 둔다."""

import unittest
from dataclasses import replace
from datetime import date, timedelta

import pandas as pd

from analyst.ask import analyses, data, money, spots, web
from part5_money import market
from tests.test_ask_page import TODAY, full

GU = {"1년 거래": 100, "3달(%)": 0.1, "3년(%)": 1.0, "5년(%)": 1.0, "10년(%)": 1.0, "지수": {}}
DONG = {"거래": 100, "84㎡(만원)": 50000, "3년(%)": 1.0}
NATION = {"인천": {"지역": "인천", "마지막 거래": "2026-12-24", "1년(%)": 0.9, "3달(%)": 0.4, "5년(%)": -22.6, "지수": {},
                 "구": [GU | {"구": "부평구", "㎡당(만원)": 535, "1년(%)": 1.7, "전세 1년(%)": 6.4, "전세가율(%)": 73},
                       GU | {"구": "남동구", "㎡당(만원)": 480, "1년(%)": -0.2, "전세 1년(%)": 4.5, "전세가율(%)": 76}],
                 "동": [DONG | {"구": "연수구", "동": "송도동", "㎡당(만원)": 889, "1년(%)": 3.4, "전세가율(%)": 60},
                       DONG | {"구": "서해구", "동": "청라동", "㎡당(만원)": 776, "1년(%)": 0.9, "전세가율(%)": 58}]}}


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

    def test_much_or_little_is_compared(self):
        self.assertIn("한 주 전 같은 요일보다 평균", self.answer("작년 설날에 전기 덜 썼어?")["한줄"])
        self.assertIn("2025년 12월 25일보다", self.answer("작년 크리스마스랑 비교하면?")["한줄"])
        self.assertIn("「비교」는 답에 넣지 못했습니다", self.answer("작년 설날이랑 비교하면?")["알림"])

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
        self.assertTrue(say("부평구랑 남동구 중 어디가 더 올랐어?").startswith("1년 사이 아파트값 변화는 부평구가 +1.7%"))
        self.assertTrue(say("송도랑 청라 어디가 더 비싸?").startswith("아파트 1㎡ 값은 연수구 송도동이 가장 비싸 889만 원"))
        self.assertTrue(say("청라 전세 얼마").startswith("서해구 청라동 아파트 전세금은"))
        self.assertTrue(say("부평구 전세 올랐어?").startswith("부평구 전세는 1년 사이 6.4% 올랐습니다"))
        self.assertIsNone(money.reply("부평구 전기 많이 썼어?", {"nation": NATION}))

    def test_about_this_site(self):
        for q in ("누가 만들었어?", "너 뭐할 줄 알아?", "너 누구야?", "자료 어디서 가져와?"):
            self.assertTrue(self.answer(q)["됨"], q)
        self.assertIn("집값", self.answer("금값")["답"])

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
            self.assertIn("240시간만 견주었습니다", r["답"], q)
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
        self.assertTrue(web.reply("오늘 전력 사용량 어제보다 많아?", d, TODAY)["답"].startswith("오늘 실제로 쓴 양은 아직"))
        self.assertEqual(web.human(f"{TODAY}에 18시에", TODAY, True), "오늘 18시에")

    def test_tomorrow_price_before_it_is_made(self):
        """첫 화면의 예시 질문이다. 자정부터 아침까지 「자료가 없습니다」로 끝나지 않아야 한다."""
        p = pd.Series(100.0, index=pd.date_range(TODAY, periods=24, freq="h"))
        r = web.reply("내일 도매가격 예측은?", replace(self.data, price_model=p), TODAY)
        self.assertTrue(r["됨"])
        self.assertTrue(r["답"].startswith("내일 가격 예측은 아직 없습니다"))

    def test_places_in_order(self):
        say = lambda q: money.reply(q, {"nation": NATION})["답"]  # noqa: E731
        self.assertIn("1㎡ 값이 가장 비싼 동은 연수구 송도동(889만 원)", say("인천에서 제일 비싼 동네 어디야?"))
        self.assertIn("가장 싼 동은 서해구 청라동", say("인천에서 제일 싼 동네는?"))
        self.assertIn("가장 싼 동은 서해구 청라동", say("집값 제일 낮은 동네"))
        self.assertIn("가장 비싼 구는 부평구(535만 원)", say("인천에서 어느 구가 제일 비싸?"))
        self.assertIn("전세가율이 가장 높은 동은 연수구 송도동(60%)", say("전세가율 높은 동네"))
        self.assertIn("가장 많이 내린 구는 남동구(-0.2%)", say("집값 하락한 구"))
        self.assertIn("5억 원 이하인 동은 2곳 가운데 2곳", say("5억으로 살 수 있는 동네"))
        self.assertIn("없습니다", say("3억대 아파트 어디 있어?"))
        self.assertEqual([money.budget(q) for q in ("2억 5천으로", "3억대", "1.5억", "3억 2천대", "집값")],
                         [(0, 25000), (30000, 39999), (0, 15000), (32000, 32999), None])

    def test_index_peak_and_year(self):
        s = pd.Series([100., 300, 200, 150], index=pd.to_datetime(["2025-12-30", "2026-03-02", "2026-11-20", "2026-12-23"]))
        x = market.state(s)
        m = {"market": {"지수": {"코스피": x, "코스닥": x}}}
        say = lambda q: money.reply(q, m)["답"]  # noqa: E731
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
        for q in ("내일 비 와?", "비 오나?", "작년 7월 비 많이 왔어?", "눈 온 날 전기 많이 써?", "서울 전기 얼마나 써?"):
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
        self.assertIn("오늘 하루치는 아직 들어오지 않아", late["알림"])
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
        self.assertIn("한 주 전 같은 시각", a)
        self.assertIn("가장 최근 값은 오늘 1시", a)
        self.assertNotIn("가장 적게 쓴 때", a)
        self.assertNotIn("시간만 본 값", a)

    def test_than_last_year_starts_from_now(self):
        head = self.answer("작년보다 이번 겨울 전기 많이 써?")["한줄"]
        self.assertRegex(head, r"^12월.*2025년 12월보다 평균")

    def test_hello_and_thanks(self):
        for q in ("안녕하세요 처음인데요", "안녕 반가워", "고마워", "감사해요 잘 봤어요"):
            self.assertTrue(self.answer(q)["됨"], q)


if __name__ == "__main__":
    unittest.main()
