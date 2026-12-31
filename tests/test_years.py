"""해를 나란히 놓은 날씨(analyst/ask/years.py)와 정해 두지 않은 기간의 주가지수(money.since)."""

import unittest
from datetime import date

import pandas as pd

from analyst.ask import money, words, years
from analyst.ask.data import Data

TODAY = date(2027, 1, 5)


def data(first="2024-01-01", last="2027-01-04"):
    days = pd.date_range(first, last)
    w = pd.DataFrame({"기온": [float(t.year - 2010) for t in days], "일조": 5.0, "강수": 2.0, "비온곳": [97 if t.day <= 3 else 0 for t in days], "곳": 97}, index=days)
    s = pd.DataFrame({"기온": [float(t.month) for t in days for _ in "ab"], "강수": [1.0 if t.day == 1 else 0.0 for t in days for _ in "ab"]},
                     index=pd.MultiIndex.from_product([days, ["서울", "부산"]]))
    return Data(pd.Series(dtype=float), w, spots=s)


class YearsTest(unittest.TestCase):
    def test_each_year_side_by_side(self):
        for q in ("해마다 평균기온 추이", "연도별 평균기온", "최근 3년간 기온", "날씨가 갈수록 더워져?"):
            r = years.reply(q, data(), TODAY)
            self.assertTrue(r["답"].startswith("전국 평균기온은 2024년 14.0°C, 2025년 15.0°C, 2026년 16.0°C입니다. 아직 끝나지 않은 올해는 넣지 않았습니다. 세 해의 기록뿐이라"), r["답"])
        self.assertEqual(r["그래프"][0]["값"][0]["y"], [14.0, 15.0, 16.0])

    def test_year_almost_over_says_until_when(self):
        self.assertIn("2026년 16.0°C입니다. 2026년은 12월 29일까지의 값입니다.", years.reply("해마다 평균기온", data(last="2026-12-29"), date(2026, 12, 30))["답"])

    def test_season_month_and_place(self):
        self.assertTrue(years.reply("여름이 점점 더워져?", data(), TODAY)["답"].startswith("여름(6~8월) 전국 평균기온은 2024년 14.0°C, "))
        self.assertTrue(years.reply("서울 7월 기온 해마다", data(), TODAY)["답"].startswith("7월 서울 평균기온은 2024년 7.0°C, 2025년 7.0°C, "))
        winter = years.reply("매년 겨울 추워지나", data(), TODAY)["답"]  # 2023년 12월이 없는 겨울과 아직 안 끝난 겨울은 뺀다
        self.assertTrue(winter.startswith("겨울(12~2월) 전국 평균기온은 2024~2025년 "), winter)
        self.assertIn("아직 끝나지 않은 올겨울은 넣지 않았습니다. 두 해의 기록뿐이라", winter)

    def test_rain(self):
        self.assertTrue(years.reply("해마다 강수량", data(), TODAY)["답"].startswith("전국에 온 비와 눈은 2024년 732mm, 2025년 730mm, 2026년 730mm입니다. 지점의 절반이 넘는 곳에 비나 눈이 온 날은 2024년 36일, "))
        self.assertIn("비나 눈이 온 날은 2024년 12일, 2025년 12일, 2026년 12일입니다.", years.reply("서울 해마다 비 며칠이나 왔어", data(), TODAY)["답"])

    def test_others_answer_the_rest(self):
        for q in ("해마다 전기 사용량", "해마다 평균기온 전기 사용량", "해마다 가장 더웠던 도시", "올해 평균기온", "해마다 습도", "서울 부산 해마다 기온", "해마다 집값 추이", "내일 더워?"):
            self.assertIsNone(years.reply(q, data(), TODAY), q)
        self.assertTrue(years.reply("최근 2년간 기온", data(), TODAY)["답"].startswith("전국 평균기온은 2025년 15.0°C, 2026년 16.0°C입니다."))
        self.assertIn("날씨 자료는 2024년부터 있습니다.", years.reply("최근 5년간 기온", data(), TODAY)["답"])
        r = years.reply("날씨가 갈수록 더워져?", data(first="2019-01-01"), TODAY)["답"]
        self.assertIn("앞의 네 해(2019년부터 2022년까지)는 평균 10.5°C, 최근 네 해(2023년부터 2026년까지)는 14.5°C로 4.0°C 높아졌습니다. 다만 여덟 해는 짧아", r)
        self.assertIn("거의 같습니다.", years.reply("해마다 강수량", data(first="2019-01-01"), TODAY)["답"])
        self.assertIsNone(years.reply("해마다 평균기온", data(first="2026-01-01"), TODAY))  # 견줄 해가 하나뿐이다


class IndexSpanTest(unittest.TestCase):
    X = {"날": "2026-12-28", "종가": 5000.0, "1년(%)": 24.4, "1년 최고": 9000.0, "최고에서(%)": -44.4, "달마다": {"2020-01": 2000.0, "2024-12": 2500.0, "2025-06": 4000.0, "2026-10": 6250.0, "2026-12": 5000.0}}

    def test_any_span_from_month_ends(self):
        for said, want in (("2년", "코스피는 2년 사이 100.0% 올랐습니다. 2024년 12월의 마지막 종가는 2,500.00이고, "), ("1년 6개월", "코스피는 1년 6개월 사이 25.0% 올랐습니다. "), ("두 달", "코스피는 두 달 사이 20.0% 내렸습니다. 2026년 10월")):
            self.assertTrue(money.since("코스피", self.X, said).startswith(want), money.since("코스피", self.X, said))
        self.assertIn("10년 전의 값은 자료에 없어 1년 사이로 답합니다. 코스피는 1년 사이 24.4% 올랐습니다. ", money.since("코스피", self.X, "10년"))
        self.assertIn("2020년 1월부터 있고, 그때보다는 150.0% 올랐습니다.", money.since("코스피", self.X, "10년"))
        self.assertEqual(money.asked_span("1년 6개월 동안", {"1년(%)": 1}), (None, "1년 6개월"))
        self.assertEqual(words.typo("코스닥 1년 반 전보다"), "코스닥 1년 6개월 전보다")

    def test_since_a_named_month(self):
        x = {**self.X, "달마다": {"2020-01": 2000.0, "2023-12": 2000.0, "2024-05": 4000.0, "2025-03": 2500.0, "2026-05": 8000.0, "2026-12": 5000.0}}
        for q, want in (("코스피 2024년 6월부터 얼마나 올랐어", "코스피는 2024년 6월부터 25.0% 올랐습니다. 2024년 5월의 마지막 종가는 4,000.00이고"), ("2024년부터 코스피", "코스피는 2024년부터 150.0% 올랐습니다. 2023년 12월"),
                        ("코스피 작년 3월보다 올랐어?", "코스피는 2025년 3월 말보다 100.0% 올랐습니다."), ("코스피 6월부터 떨어졌어?", "코스피는 2026년 6월부터 37.5% 내렸습니다."), ("코스피 2019년부터", "2019년의 값은 자료에 없어 2020년 1월부터 답합니다. 코스피는 그때보다 150.0% 올랐습니다.")):
            self.assertTrue(money.from_month("코스피", x, q, date(2026, 12, 30)).startswith(want), money.from_month("코스피", x, q, date(2026, 12, 30)))
        for q in ("코스피 작년보다 올랐어?", "코스피 2년 동안 올랐어?", "코스피 올해 얼마나 올랐어", "코스피 2025년 6월에 얼마였어"):
            self.assertEqual(money.from_month("코스피", x, q, date(2026, 12, 30)), "", q)


if __name__ == "__main__":
    unittest.main()
