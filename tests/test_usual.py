"""「평년보다 추워?」의 답(analyst/ask/usual.py)과 그맘때 값(part4_forecast/usual_days.py)이 자료와 맞는지."""

import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

from analyst.ask import far, months, usual, words
from analyst.ask.live import Files
from part4_forecast import usual_days

TODAY = date(2026, 12, 31)


def year_round(days):
    """겨울에 0도, 여름에 28도."""
    return 14 - 14 * np.cos(2 * np.pi * (np.asarray(days.dayofyear) - 1) / 365.25)


class Curve(unittest.TestCase):
    def test_learns_the_season(self):
        """해마다 다른 날씨를 고르고, 아직 안 끝난 해는 쓰지 않는다."""
        days = pd.date_range("2020-01-01", "2024-12-30")
        warm = year_round(days) + np.where(days.year == 2024, 50, np.where(days.dayofyear % 2 == 0, 2, -2))
        t = pd.DataFrame({"평균": warm, "최저": warm - 5, "최고": warm + 5, "강수": np.where(days.dayofyear % 4 == 0, 8., 0)}, index=pd.MultiIndex.from_arrays([days, ["108"] * len(days)], names=["날짜", "지점"]))
        out = usual_days.fit(t)
        self.assertEqual((out["첫해"][0], out["끝해"][0], set(out["지점"])), (2020, 2023, {"서울"}))
        fitted = out.set_index(["값", "지점"]).filter(regex=r"^c\d"), 2020, 2023
        with mock.patch.object(usual, "fitted", lambda: fitted):
            when = pd.date_range("2026-01-01", "2026-12-31")
            self.assertLess(abs(usual.values("평균", when)["서울"].to_numpy() - year_round(when)).max(), .5)
            self.assertAlmostEqual(usual.values("비", when)["서울"].mean(), .25, 2)
            self.assertAlmostEqual(usual.values("강수", when)["서울"].mean(), 2, 1)


class FarMonths(unittest.TestCase):
    def test_past_years_instead_of_a_guess(self):
        t = months.table().loc["평균"].xs(2, level="달").mean()
        r = months.reply("다음 달 추울까?", None, date(2027, 1, 2))
        self.assertTrue(r["답"].startswith("2월 전체의 날씨는 아직 예상하지 못합니다."))
        self.assertIn(f"평균 {t.mean():.1f}°C였습니다. 가장 추웠던 해는 {t.idxmin()}년({t.min():.1f}°C)", r["답"])
        for q, want in (("다음 달 서울 비 많이 올까?", "서울의 2월 비와 눈의 양은"), ("올여름 더울까?", "가장 더웠던 해는"), ("내년 여름 더울까?", "2028년 여름 전체의 날씨는"), ("7월 비 많이 올까?", "전국의 7월 비의 양은"), ("2월 부산 평균기온 예상", "부산의 2월 평균기온은")):
            with self.subTest(q):
                self.assertIn(want, months.reply(q, None, date(2027, 1, 2))["답"])
        self.assertFalse(months.reply("다음 달 눈 많이 와?", None, date(2027, 1, 2))["됨"])

    def test_leaves_the_rest(self):
        for q in ("다음 달 전기 얼마나 쓸까?", "2월 서울 보통 몇 도야?", "2월 서울 추웠어?", "작년 2월 추웠어?", "이번 달 추울까?", "이번 겨울 추울까?", "1월 15일 추울까?", "2월에 추우면 전기 더 써?", "다음 달 집값 오를까?", "2월에 따뜻한 곳 어디야?", "내일 추울까?"):
            with self.subTest(q):
                self.assertIsNone(months.reply(q, None, date(2027, 1, 2)))

    def test_table_counts_full_months(self):
        days = pd.date_range("2021-01-01", "2024-12-31")
        t = pd.DataFrame({"평균": np.tile(days.month * 1., 2), "최저": 0., "최고": 9., "강수": 1.}, index=pd.MultiIndex.from_product([["108", "112"], days], names=["지점", "날짜"]).swaplevel())
        t.loc[(t.index.get_level_values(1) == "112") & (t.index.get_level_values(0) >= "2022-03-05") & (t.index.get_level_values(0) <= "2022-03-31"), "평균"] = np.nan
        got = usual_days.months(t.sort_index())
        self.assertEqual((got.loc[("평균", "서울", 5), 2023], got.loc[("강수", "서울", 2), 2024]), (5, 29))
        self.assertTrue(np.isnan(got.loc[("평균", "인천", 3), 2022]))


class YearsAgo(unittest.TestCase):
    def test_the_day_is_named(self):
        """「5년 전 오늘 날씨」에 오늘 날씨로 답하던 것."""
        for q, want in (("5년 전 오늘 날씨", "2021년 12월 31일 날씨"), ("2020년 어제 날씨", "2020년 12월 30일 날씨"), ("작년 오늘 날씨", "작년 오늘 날씨"), ("5년 전 오늘보다 추워?", "5년 전 오늘보다 추워?"), ("오늘 날씨", "오늘 날씨")):
            self.assertEqual(words.twice_ago(q, TODAY), want)
        self.assertIn("2024-12-25 ~ 2024-12-31", words.twice_ago("2년 전 이맘때 기온", TODAY))


class Answer(unittest.TestCase):
    def setUp(self):
        days = pd.date_range("2026-11-01", "2026-12-30")
        at = pd.MultiIndex.from_product([days, ["서울", "부산"]])
        base = lambda d: usual.values("평균", d, ["서울", "부산"])[["서울", "부산"]]  # noqa: E731
        near = pd.date_range(TODAY, periods=7)
        seen = (base(days) + [-2., 3.]).to_numpy().ravel()
        self.data = SimpleNamespace(live=Files(), spot_years=[2026], spots=pd.DataFrame({"기온": seen, "최저": seen - 5, "최고": seen + 5, "강수": 1.}, index=at),
                                    spots_ahead=base(near) + 4., sky=pd.DataFrame({"최저": -5., "최고": 5., "비": 10.}, index=pd.MultiIndex.from_product([near, ["서울", "부산"]])))
        self.data.live.put("ask/spots_2026.json", "")
        late = pd.date_range("2027-01-07", periods=8)
        v = (base(late) - 3).round(2).to_numpy().tolist()
        self.data.live.put(far.SHEET, json.dumps({"만든 날": "2026-12-31", "지점": ["서울", "부산"], "날": [f"{d:%Y-%m-%d}" for d in late], "폭": {"평균": [2.4] * 8},
                                                  "값": {"평균": v, "최저": v, "최고": v, "비": [[10, 10]] * 8, "그맘때": v, "그맘때 비": [[20, 20]] * 8}}))

    def ask(self, q):
        return usual.reply(q, self.data, TODAY)

    def test_past(self):
        for q, want in (("지난달 서울 평년보다 추웠어?", r"(1\.9|2\.[01])°C 낮은 값"), ("이번 달 부산 예년보다 따뜻했어?", r"(2\.9|3\.[01])°C 높은 값"), ("어제 서울 평소보다 추웠어?", "2026년 12월 30일 서울 평균기온은"), ("요즘 서울 평년보다 추워?", "12월 24일~12월 30일")):
            self.assertRegex(self.ask(q)["답"], want, q)
        self.assertIn("추운 날은 30일, 따뜻한 날은 0일", self.ask("지난달 서울 평년보다 추웠어?")["답"])

    def test_ahead(self):
        self.assertRegex(self.ask("내일 서울 평년보다 추워?")["답"], r"(3\.9|4\.[01])°C 높은 값")
        r = self.ask("다음 주말 서울 평년보다 추워?")["답"]
        self.assertRegex(r, r"(2\.9|3\.[01])°C 낮은 값")  # 곡선을 다시 맞추면 반올림이 달라진다
        self.assertIn("많이 바뀔 수", r)

    def test_no_minus_zero(self):
        self.assertIn(" 0.0°C입니다", usual._out("평균은 -0.0°C입니다", "")["답"])

    def test_says_which_years(self):
        first, last = usual.fitted()[1:]
        r = self.ask("서울 평년보다 추워?")
        self.assertIn(f"{first}~{last}년 같은 때의 평균", r["답"])
        self.assertIn("기상청 평년값(서른 해의 평균)이 아니라서", " ".join(r["메모"]))

    def test_usual_only(self):
        r = self.ask("1월 서울 보통 몇 도야?")["답"]
        self.assertRegex(r, r"1월 서울의 하루 평균기온은 보통 -\d\.\d°C")
        self.assertIn("8월 부산에는 비나 눈이 보통 31일 가운데", self.ask("8월 부산 강수량 평년값")["답"])

    def test_peak(self):
        self.assertRegex(self.ask("서울은 보통 언제 제일 추워?")["답"], r"가장 추운 때는 보통 (1월|2월|12월) \d+일 무렵")
        self.assertRegex(self.ask("부산 보통 언제 가장 더워?")["답"], r"가장 더운 때는 보통 (7|8)월 \d+일 무렵")

    def test_rain(self):
        self.assertIn("서울에 내린 비와 눈은 30mm로", self.ask("지난달 서울 비 평년보다 많이 왔어?")["답"])
        self.assertFalse(self.ask("내일 비 평년보다 많이 와?")["됨"])
        self.assertFalse(self.ask("어제 비 평년보다 많이 왔어?")["됨"])

    def test_leaves_others(self):
        for q in ("전기 평소보다 많이 써?", "오늘 추워?", "작년보다 추워?", "요즘 미세먼지 평소보다 심해?", "바람 평소보다 세?", "서울이랑 부산 어디가 평년보다 추워?", "지하철 평소보다 붐벼?", "추위 보통 언제 풀려?", "작년 이맘때 기온", "2024년 이맘때 서울 몇 도였어?", "이번 달 평년보다 제일 추운 날"):
            self.assertIsNone(self.ask(q), q)


if __name__ == "__main__":
    unittest.main()
