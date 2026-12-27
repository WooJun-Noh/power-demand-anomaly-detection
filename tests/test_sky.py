"""앞날의 비 · 눈과 최저 · 최고기온: 고칠 값(part4_forecast/spots_sky.py)과 답(analyst/ask/sky.py)."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.ask import data, web
from part4_forecast import spots_sky
from tests.test_ask_page import TODAY, full


def grid(days, temp=5.0, mm=0.0):
    """download()가 내는 꼴. mm는 하루 내내 고르게 온다."""
    x = np.full((days, 9, 4, len(spots_sky.GRID)), temp)
    x[:, :, 3] = np.linspace(0, mm, 9)[None, :, None] + 100  # 앞선 날에 쌓인 양은 빼고 읽어야 한다
    return x


class SkyTest(unittest.TestCase):
    def setUp(self):
        self.d = full()
        self.d.sky = data.unpack(data.pack(self.d)).sky  # 화면이 받는 파일을 거친 값으로

    def say(self, q):
        return web.reply(q, self.d, TODAY)

    def test_fitted_numbers(self):
        fit, names = spots_sky.load_fit(), set(pd.read_csv(spots_sky.NAMES)["stnNm"])
        self.assertEqual(set(fit[0].index.get_level_values(1)), names)
        days = pd.date_range("2026-12-27", periods=7)
        v = spots_sky.look(grid(7, mm=16.0))
        self.assertTrue(np.allclose(v["비"], 4.0))
        wet, dry = spots_sky.predict(v, list(range(1, 8)), days, fit), spots_sky.predict(spots_sky.look(grid(7)), list(range(1, 8)), days, fit)
        self.assertEqual(len(wet), 7 * len(names))
        self.assertFalse(wet.isna().any().any())
        self.assertGreater(wet.loc[days[0], "비"].min(), 60)
        self.assertLess(dry.loc[days[0], "비"].mean(), 15)
        self.assertGreater(wet.loc[days[0], "비"].mean(), wet.loc[days[6], "비"].mean())  # 먼 날일수록 덜 자신한다
        for t in (wet, dry):
            self.assertTrue((t["최저"] <= t["최고"]).all() and (t["적게"] <= t["많게"]).all() and t["비"].between(0, 100).all())
            self.assertTrue((t["비"] >= t[spots_sky.PARTS].max(axis=1) - 1e-9).all())
        self.assertGreater(wet.loc[days[6], "최고폭"].mean(), wet.loc[days[0], "최고폭"].mean())

    def test_reads_only_the_newest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(spots_sky.latest(tmp).empty)
            folder = Path(tmp) / "forecast" / "sky"
            folder.mkdir(parents=True)
            t = self.d.sky.rename_axis(["날짜", "지점"])
            t.to_csv(folder / "2026-12-25.csv")
            t.assign(비=7.0).to_csv(folder / "2026-12-26.csv")
            got = spots_sky.latest(tmp)
        self.assertEqual(got.index.get_level_values(0).min(), pd.Timestamp("2026-12-26"))
        self.assertTrue((got["비"] == 7).all())

    def test_rain(self):
        for q in ("내일 서울 비 와?", "서울 내일 비 올까?", "내일 서울 비 예보", "서울 내일 강수 확률은?"):
            self.assertEqual(self.say(q)["한줄"], "내일 서울에 눈이 올 것으로 예상합니다.", q)
            self.assertIn("확률은 80%", self.say(q)["답"], q)
        self.assertIn("오후에 올 가능성이 가장 높습니다", self.say("내일 서울 비 와?")["답"])
        self.assertIn("오늘 서울에 비나 눈이 오지 않을", self.say("서울 비 와?")["한줄"])
        self.assertIn("내일 밤 서울에 비나 눈이 올 가능성은 낮습니다", self.say("내일 저녁에 서울 비 와?")["한줄"])
        self.assertIn("눈이 아니라 비", self.say("내일 부산 눈 와?")["답"])
        self.assertIn("서울 80%, 부산 10%", self.say("내일 비 와?")["답"])
        self.assertIn("가장 높은 곳은 대관령(90%)", self.say("내일 비 제일 많이 오는 곳은 어디야?")["한줄"])
        self.assertIn("서울이 더 높습니다", self.say("내일 서울이랑 부산 비 와?")["한줄"])
        self.assertIn("내일(80%), 2027년 1월 1일(60%)", self.say("서울 언제 비 와?")["한줄"])
        self.assertIn("그 뒤는 아직 예상이 없습니다", self.say("다음 주 서울 비 와?")["답"])

    def test_umbrella_and_laundry(self):
        self.assertEqual(self.say("내일 서울 우산 챙겨야 해?")["한줄"], "내일 서울은 우산을 챙기는 것이 좋습니다.")
        self.assertEqual(self.say("서울 우산 필요해?")["한줄"], "오늘 서울은 우산이 없어도 될 것 같습니다.")
        self.assertIn("말리지 않는 것이 좋습니다", self.say("내일 서울 빨래 널어도 돼?")["한줄"])
        self.assertIn("세차를 해도 될 것", self.say("내일 부산 세차해도 돼?")["한줄"])

    def test_low_and_high(self):
        for q, want in (("내일 서울 최저기온", "내일 서울 최저기온은 -8.0°C쯤"), ("내일 서울 최고기온은 몇 도야?", "내일 서울 최고기온은 1.0°C쯤"), ("오늘 서울 최고기온", "오늘 서울 최고기온은 4.0°C쯤"),
                        ("내일 서울 영하로 떨어져?", "내일 서울은 영하로 내려갈"), ("내일 부산 영하야?", "내일 부산은 영하로 내려가지 않을"), ("내일 서울 일교차", "내일 서울 일교차는 9.0°C쯤"),
                        ("내일 최저기온 제일 낮은 곳", "최저기온이 가장 낮을 곳은 대관령(-14.0°C)"), ("내일 전국 최저기온", "내일 전국 최저기온은")):
            self.assertIn(want, self.say(q)["한줄"], q)
        self.assertIn("최저기온이 2.0°C, 최고기온이 2.5°C 넘게 빗나가지", self.say("내일 서울 최저기온")["답"])
        self.assertIn("최저기온은 -8.0°C, 최고기온은 1.0°C쯤입니다", self.say("내일 서울 추워?")["답"])

    def test_not_taken(self):
        for q in ("열흘 뒤 비 와?", "내일 강남구 비 와?", "내일 비 오면 전기 덜 써?", "내일 습도 높아?"):
            self.assertFalse(self.say(q)["됨"], q)
        self.assertIn("「강남구」 날씨는 따로 없습니다", self.say("내일 강남구 비 와?")["답"])
        self.assertIn("어제 서울에 비나 눈은 오지 않았습니다", self.say("어제 서울 비 왔어?")["답"])
        self.d.sky = pd.DataFrame()
        self.assertIn("아직 받지 못했습니다", self.say("내일 비 와?")["답"])


if __name__ == "__main__":
    unittest.main()
