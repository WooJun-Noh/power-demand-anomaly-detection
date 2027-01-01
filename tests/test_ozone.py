"""part4_forecast/ozone.py와 analyst/ask/ozone.py — 지어낸 예보로 입력과 출력의 모양을, 지어낸 예측으로 답을 시험."""

import json
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast"), str(ROOT / "tests")]
import dust  # noqa: E402
import ozone as model  # noqa: E402
from test_dust import RUN, fake  # noqa: E402

from analyst.ask import ozone  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402

NOW = datetime(2027, 6, 10, 9)


def light(level=300.0):
    x = np.zeros((1, 7, 3, 2, len(dust.LATS), len(dust.LONS)), "f4")
    x[:, :, :, 0], x[:, :, :, 1] = level, 20
    return x


def rows(level=300.0, hot=0.0):
    x = fake()
    x[:, :, :, 4] += hot
    return dust.hints(x, RUN).join(model.extra(x, light(level), RUN))


class Model(unittest.TestCase):
    def test_hints(self):
        t, past = rows(), model.load_past()
        self.assertEqual(len(t), 17 * 7)
        self.assertEqual(set(past.columns) - set(t.columns), {"실제", "최고"})
        self.assertFalse(model.full(t).isna().any().any())
        self.assertEqual(list(model.full(past).columns), list(model.full(t).columns))
        x = light()
        x[:, 1, 1, 0] = 800
        f = model.full(dust.hints(fake(), RUN).join(model.extra(fake(), x, RUN)))
        self.assertAlmostEqual(f.loc[("서울", 3, pd.Timestamp("2027-01-01")), "전날 햇빛"], 800, 2)
        self.assertEqual(set(model.day_rows(f)[1]), {g for g, _ in model.GROUPS})

    def test_alike_days(self):
        try:
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("scipy가 없음")
        past = model.load_past()
        mild, hot = (model.alike_days(past, rows(hot=v), 2) for v in (0, 20))
        self.assertEqual(len(mild), 17)
        self.assertTrue((hot > mild).all())
        self.assertIn(dust.years(past), pd.read_csv(model.ALIKE).columns)

    def test_table_and_sheet(self):
        at = pd.MultiIndex.from_product([["서울", "부산"], [1, 2], [pd.Timestamp("2027-06-10")]], names=model.KEY)
        t = model.table(pd.Series([5., 10.5, 7., 7.], at), pd.read_csv(model.WIDTH, index_col="자리"), pd.read_csv(model.RISK, index_col="이름"))
        self.assertTrue((t["아래"] < t["오존"]).all() and (t["오존"] < t["위"]).all())
        self.assertLess(t["주의보"].iloc[0], 2)
        self.assertGreater(t["주의보"].iloc[1], 30)
        s = model.sheet(t.reset_index().loc[lambda v: v["며칠 뒤"] == 1], pd.Timestamp("2027-06-10"))
        self.assertEqual(s["날"]["2027-06-10"]["서울"][0], 25.0)
        self.assertEqual((len(s["빗나감"]), len(s["달마다"]["서울"]), s["넘은 날"]["서울"]["2025"]), (7, 12, 16))


class Answer(unittest.TestCase):
    def setUp(self):
        self.live = Files()
        day = {"서울": [95.2, 70, 120, 42], "부산": [60., 45, 75, 3], "인천": [40., 30, 50, 0], "전남": [55., 40, 70, 2]}
        low = {k: [28., 20, 40, 0] for k in day}
        self.sheet = {"만든 날": "2027-06-10", "날": {f"2027-06-{d}": day if d == 11 else low for d in range(10, 17)}, "빗나감": [6., 6.4, 6.8, 7.4, 8., 8.4, 8.8]} | json.loads(model.YEARS.read_text(encoding="utf-8"))
        self.live.put(ozone.SHEET, json.dumps(self.sheet))
        self.live.put("ev/places.json", "")
        self.data = SimpleNamespace(live=self.live)

    def ask(self, q):
        return ozone.reply(q, self.data, NOW)

    def test_ahead(self):
        for q, want in (("내일 서울 오존 어때?", ("0.095ppm", "「나쁨」", "0.070~0.120ppm", "42%입니다", "오후 2시부터")), ("오늘 부산 오존", ("0.028ppm", "「좋음」")), ("서울 오존 지금 얼마야?", ("지금 잰 오존은 자료에 없어", "0.028ppm")),
                        ("내일 오존 어때?", ("가장 높을 곳은 서울",)), ("내일 서울이랑 부산 오존 어디가 높아?", ("서울 0.095ppm, 부산 0.060ppm",)), ("내일 인천 오존주의보 뜰까?", ("1%가 되지 않습니다",)), ("내일 전남 오존", ("전남의 오존", "0.055ppm"))):
            text = self.ask(q)["답"]
            for part in want:
                self.assertIn(part, text, q)
        self.assertEqual(len(self.ask("이번 주 서울 오존")["그래프"][0]["x"]), 7)
        self.assertIn("까지만 있습니다", self.ask("6월 25일 서울 오존")["답"])

    def test_past_and_meaning(self):
        self.assertIn("2025년 16일", self.ask("2025년 서울 오존 심한 날 며칠이야?")["답"])
        self.assertIn("2026년의 확정된 오존 값은 아직", self.ask("작년 서울 오존주의보 몇 번?")["답"])
        self.assertIn("6월에 가장 높습니다", self.ask("오존 몇 월에 제일 높아?")["답"])
        self.assertIn("0.12ppm 이상이면 오존주의보", self.ask("오존주의보 기준이 뭐야?")["답"])
        self.assertFalse(self.ask("어제 오존 높았어?")["됨"])
        self.assertIsNone(self.ask("오존층 파괴"))
        self.assertIsNone(self.ask("내일 미세먼지 어때?"))

    def test_old_or_missing(self):
        self.live.put(ozone.SHEET, json.dumps(self.sheet | {"만든 날": "2027-06-01"}))
        self.assertFalse(self.ask("내일 서울 오존 어때?")["됨"])
        self.data.live = Files()
        with self.assertRaises(Missing):
            self.ask("내일 서울 오존 어때?")


if __name__ == "__main__":
    unittest.main()
