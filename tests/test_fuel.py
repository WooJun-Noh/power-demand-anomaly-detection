"""지난 발전원 자료: 물을 때만 받는지, 두 기간과 해마다를 견주는지, 파일이 연간 수요와 맞는지."""

import json
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from analyst.ask import data as data_mod, fuel, live, web
from tests.test_ask_page import TODAY, full

HISTORY = data_mod.HISTORY


class FuelTest(unittest.TestCase):
    def answer(self, q):
        return web.reply(q, full(), TODAY)

    def test_two_periods(self):
        r = self.answer("작년과 올해 원전 비중 비교")
        self.assertTrue(r["한줄"].startswith("원자력 비중은 2025년 32.8%에서 2026년 30.8%로 2.0%포인트 낮아졌습니다"), r["한줄"])
        self.assertIn("2025년 11월", self.answer("올해 11월 가스 발전량이 작년보다 늘었어?")["한줄"])
        self.assertIn("가장 크게 달라진 발전원은 석탄", self.answer("작년과 올해 발전원 비교")["한줄"])
        self.assertRegex(self.answer("작년 봄 태양광이 작년 여름보다 많아?")["한줄"], r"에는 평균 [\d,]+MW로 [\d.]+% (많|적)습니다")  # 철이 다르면 늘었다고 하지 않는다

    def test_two_recent_weeks_without_the_old_files(self):
        """지난 자료를 앞서 받지 않았으면 「이번 주랑 지난주 비교」에 두 값만 늘어놓던 것."""
        d = full()
        a = fuel.reply("원전 비중 12월 10일이랑 12월 11일 비교", d, TODAY)
        with mock.patch.object(fuel, "attach"):
            b = fuel.reply("원전 비중 12월 10일이랑 12월 11일 비교", full(), TODAY)
        self.assertTrue(b and b["답"].startswith("원자력 비중은"), b)
        self.assertTrue(a["답"].startswith("원자력 비중은"), a)

    def test_two_periods_have_two_bars(self):
        """두 기간을 견준 그래프에 앞 기간의 막대 하나만 나오고, 이름이 「2026-12-21~2026-12-27」이던 것."""
        g = fuel.reply("원전 비중 12월 10일이랑 12월 11일 비교", full(), TODAY)["그래프"][0]
        self.assertEqual((g["x"], len(g["값"]), len(g["값"][0]["y"])), (["12월 10일", "12월 11일"], 1, 2))
        self.assertEqual(fuel._when(date(2026, 12, 21), date(2026, 12, 27), False), "12월 21일~27일")
        self.assertEqual(fuel._when(date(2026, 11, 30), date(2026, 12, 6), False), "11월 30일~12월 6일")
        self.assertEqual(fuel._when(date(2025, 12, 1), date(2025, 12, 31), True), "2025년 12월")

    def test_years_and_peak(self):
        self.assertIn("2024년 평균 1,261MW에서 2026년", self.answer("태양광 해마다 늘고 있어?")["한줄"])
        self.assertIn("2월 17일 12시", self.answer("올해 원전이 가장 적었던 때는?")["한줄"])

    def test_which_month(self):
        r = self.answer("태양광 제일 많이 나오는 달")
        self.assertIn("태양광 발전량이 가장 많았던 달은 2026년 5월", r["답"])
        self.assertIn("2025년 12월은 744시간 가운데 자료가 있는 489시간", r["답"])  # 덜 찬 달은 밝힌다
        self.assertIn("2025년 2월", self.answer("작년에 원전 제일 많이 돌린 달")["답"])
        self.assertTrue(self.answer("작년 6월 태양광 언제 제일 많았어")["한줄"].startswith("2025년 6월 태양광은 6월 5일 12시에"))
        self.assertIn("원자력은 32.8%", self.answer("원전 비중 작년에 몇 프로였어")["한줄"])

    def test_which_year(self):
        self.assertIn("2024년", self.answer("재작년 원전이 제일 많았던 날은?")["한줄"])
        self.assertIn("2025년 평균 3,", self.answer("신재생 발전 작년보다 늘었나요")["한줄"])
        self.assertIn("2026년", self.answer("신재생 발전 작년보다 늘었나요")["한줄"])

    def test_missing_days_are_said(self):
        r = self.answer("작년 12월 25일과 올해 12월 25일 태양광 비교")
        self.assertFalse(r["됨"])
        self.assertIn("자료가 빠져 있어", r["답"])

    def test_downloaded_only_when_asked(self):
        """화면에는 지난 파일이 없다. 옛 기간의 발전원을 물을 때만 네 파일을 한꺼번에 받는다."""
        d = full()
        d.live = live.Files()
        lost = full()
        lost.live = live.Files()
        with mock.patch.object(data_mod, "HISTORY", Path("/없음")):
            web.reply("어제 원자력 비중은?", d, TODAY)
            web.reply("작년 7월 수요 요약", d, TODAY)
            with self.assertRaises(live.Missing) as need:
                web.reply("작년 원전 비중은?", d, TODAY)
            self.assertEqual(len(need.exception.args), 4)
            for p in need.exception.args:
                d.live.put(p, (HISTORY / Path(p).name).read_text(encoding="utf-8"))
            self.assertIn("32.8%", web.reply("작년 원전 비중은?", d, TODAY)["답"])
            d.live = live.Files()  # 이어 붙인 뒤에는 다시 받지 않는다
            self.assertTrue(web.reply("작년 석탄 비중은?", d, TODAY)["됨"])
            for p in need.exception.args:
                lost.live.put(p, "")
            self.assertFalse(web.reply("작년 원전 비중은?", lost, TODAY)["됨"])  # 못 받았으면 지어내지 않는다

    def test_files_match_demand(self):
        """발전원을 더한 값은 같은 시각의 전국 수요와 1% 안에서 맞는다."""
        d = full()
        fuel.attach("작년 원전", d)
        demand = data_mod.load().demand
        total = d.gen["2023":"2026-10"].dropna(how="all").sum(axis=1)
        gap = (total / demand.reindex(total.index) - 1).abs().dropna()
        self.assertGreater(len(gap), 30000)
        self.assertLess(gap.mean(), .002)
        for f in HISTORY.glob("gen_20??.json"):
            self.assertEqual(len({len(v) for v in json.loads(f.read_text(encoding="utf-8"))["칸"].values()}), 1)


if __name__ == "__main__":
    unittest.main()
