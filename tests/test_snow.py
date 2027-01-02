"""눈이 쌓일 확률: 셈(part4_forecast/snow_ahead.py)과 답(analyst/ask/sky.py의 piled)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.ask import talk
from part4_forecast import snow_ahead, spots_sky
from tests.test_ask_page import full

DAYS = pd.date_range("2026-12-26", periods=7)
SPOTS = len(spots_sky.GRID)


def view(mm, temp):
    x = np.full((7, SPOTS), float(temp))
    return {"비": np.full((7, 4, SPOTS), mm / 4), "평균": x, "최저": x - 3, "최고": x + 3}


class Model(unittest.TestCase):
    def ask(self, mm, temp, days=DAYS):
        names = pd.read_csv(snow_ahead.PLACES)["지점"]
        t = pd.DataFrame({"최저": temp - 3.0, "최고": temp + 3.0, "비": 90.0 if mm else 2.0}, index=pd.MultiIndex.from_product([days, names]))
        return snow_ahead.predict({n: view(mm, temp) for n in (*snow_ahead.OTHERS, "미국")}, t, days)

    def test_cold_and_wet_piles(self):
        deep, warm, dry = self.ask(15, -4), self.ask(15, 8), self.ask(0, -4)
        self.assertGreater(deep["쌓임"].mean(), 60)
        self.assertLess(warm["쌓임"].max(), 10)
        self.assertLess(dry["쌓임"].max(), 5)
        self.assertLessEqual(deep["쌓임"].max(), 90)  # 비나 눈이 올 확률보다 높지 않다
        self.assertEqual(deep.index.names, ["날짜", "지점"])
        self.assertTrue(deep["쌓임"].notna().all())
        less = self.ask(3, -4)  # 덜 오면 쌓일 깊이도 얕게 말한다
        self.assertGreater(deep["깊게"].mean(), less["깊게"].mean() + 1)
        self.assertTrue((deep["얕게"] >= 1).all() and (deep["깊게"] > deep["얕게"]).all())

    def test_only_in_snow_season(self):
        got = self.ask(15, -4, pd.date_range("2027-03-29", periods=7))
        self.assertEqual(got.index.get_level_values(0).max(), pd.Timestamp("2027-03-31"))

    def test_new_snow_is_only_what_was_added(self):
        hours = pd.date_range("2026-01-01", periods=72, freq="h")
        depth = pd.DataFrame({"가": np.r_[np.full(24, np.nan), np.full(24, 5.0), np.full(24, 4.0)]}, index=hours)
        same = lambda v: pd.DataFrame(float(v), hours, ["가"])  # noqa: E731
        self.assertEqual(snow_ahead.new_snow(depth, same(-1), same(1))["가"].tolist(), [0, 5, 0])
        self.assertTrue(snow_ahead.new_snow(depth, same("nan"), same(1))["가"].isna().all())
        self.assertEqual(snow_ahead.new_snow(depth, same(9), same(1))["가"].sum(), 0)  # 따뜻한 날과 비나 눈이 없던 날의 값은 기계가 튄 것이다
        self.assertEqual(snow_ahead.new_snow(depth, same(-1), same(0))["가"].sum(), 0)

    def test_score(self):
        ids = pd.read_csv(spots_sky.NAMES, dtype=str)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "raw" / "kma_asos").mkdir(parents=True)
            (root / "forecast" / "snow").mkdir(parents=True)
            for d, deep in (("2026-12-25", ""), ("2026-12-26", "3.0")):
                rows = [{"stnId": i, "items": [{"tm": f"{d} {h:02d}:00", "ta": "-2", "dsnw": deep, "rn": "0.5"} for h in range(24)]} for i in ids["stnId"]]
                (root / "raw" / "kma_asos" / f"{d}.jsonl").write_text(json.dumps({"stations": rows}), encoding="utf-8")
            pd.DataFrame({"날짜": "2026-12-26", "지점": ids["stnNm"], "쌓임": 80, "얕게": 2.0, "깊게": 6.0}).to_csv(root / "forecast" / "snow" / "2026-12-26.csv", index=False)
            s = snow_ahead.score(root).iloc[0]
        self.assertEqual((s["며칠 뒤"], s["쌓인 곳"], s["그 가운데 쌓인 곳"]), (0, s["지점 수"], s["지점 수"]))
        self.assertAlmostEqual(s["확률 점수"], .04)
        self.assertEqual(s["깊이가 말한 사이에 든 곳"], s["쌓인 곳"])


class Answer(unittest.TestCase):
    def setUp(self):
        self.d = full()
        chance = {"서울": 70.0, "대관령": 90.0, "부산": np.nan}
        self.d.sky["쌓임"] = [chance[k] if day == DAYS[1] else chance[k] * 0 for day, k in self.d.sky.index]

    def say(self, q):
        return talk.reply(q, self.d, date(2026, 12, 26))

    def test_one_place(self):
        self.assertIn("2026-12-27 서울에 눈이 쌓일 것으로 예상합니다. 1cm 넘게 새로 쌓일 확률은 70%", self.say("내일 서울 눈 쌓여?")["답"])
        self.assertIn("몇 cm가 쌓일지는", self.say("내일 서울 눈 얼마나 쌓일까?")["답"])
        self.assertIn("쌓이지 않을", self.say("모레 서울 눈 쌓여?")["답"])

    def test_country(self):
        for q in ("내일 눈 쌓여?", "내일 눈 제일 많이 쌓이는 곳은?", "내일 눈사람 만들 수 있어?", "내일 폭설 와?"):
            self.assertIn("대관령(90%)", self.say(q)["답"], q)

    def test_how_deep(self):
        self.d.sky["얕게"], self.d.sky["깊게"] = 2.2, [9.4 if k == "대관령" else 5.6 for _, k in self.d.sky.index]
        for q in ("내일 서울 눈 몇 cm 와?", "내일 서울 눈 몇 센치 쌓일까?", "내일 서울 눈 얼마나 쌓여?", "내일 서울 눈 와?", "이번 주에 서울 눈 쌓여?"):
            self.assertIn("쌓인다면 2~6cm쯤", self.say(q)["답"], q)
        self.assertIn("가장 깊을 것으로 보는 곳은 대관령(2~9cm)", self.say("내일 눈 몇 cm 와?")["답"])
        self.assertIn("서울 2~6cm", self.say("내일 서울이랑 대관령 눈 얼마나 쌓여?")["답"])
        self.assertNotIn("cm쯤", self.say("모레 서울 눈 쌓여?")["답"])  # 쌓일 확률이 없는 날

    def test_no_record(self):
        self.assertIn("부산에는 쌓인 눈을 재는 곳이 없", self.say("내일 부산 눈 쌓여?")["답"])
        self.assertIn("부산에는 쌓인 눈을 재는 곳이 없어 값이", self.say("내일 서울이랑 부산 중 눈 더 많이 쌓이는 곳은?")["답"])

    def test_without_numbers(self):
        self.d.sky = self.d.sky.drop(columns="쌓임")
        self.assertFalse(self.say("내일 서울 눈 쌓여?")["됨"])
        self.assertIn("눈이 올 것으로", self.say("내일 서울 눈 와?")["답"])


if __name__ == "__main__":
    unittest.main()
