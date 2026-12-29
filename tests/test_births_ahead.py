"""앞으로 열두 달의 출생 예측: 앞날을 미리 보지 않는지, 예측을 고치지 않는지, 화면이 읽는 값이 맞는지."""

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from part6_ahead import births as b  # noqa: E402


def fake(last="2026-10"):
    """혼인이 변하고 한 해 뒤에 출생이 따라 변하는 가짜 자료."""
    months = pd.period_range("1981-01", last, freq="M")
    out = {"출생아": {}, "혼인": {}}
    for k in range(12):
        r = np.random.default_rng(k)
        wed = np.cumsum(np.convolve(r.normal(0, .02, 700), np.ones(12) / 12, "same"))[:len(months)]
        born = np.r_[np.zeros(12), wed[:-12]] + .05 * np.sin(2 * np.pi * months.month / 12)
        name = "전국" if k == 0 else f"곳{k}"
        out["혼인"][name] = {f"{m.year}{m.month:02d}": round(20000 * np.exp(v)) for m, v in zip(months, wed)}
        out["출생아"][name] = {f"{m.year}{m.month:02d}": round(30000 * np.exp(v)) for m, v in zip(months, born)}
    return out


class Births(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.long = fake()

    def test_prediction_does_not_see_the_future(self):
        """기준 달 뒤의 값을 지워도 그 달의 예측이 같다."""
        day = pd.Period("2015-06", "M")
        born, wed = (b.table(self.long[k]) for k in ("출생아", "혼인"))
        full = b.predict(b.hints(born, wed), b.answers(born), day)
        cut = b.predict(b.hints(born[:day], wed[:day]), b.answers(born[:day]), day)
        pd.testing.assert_frame_equal(full, cut)

    def test_run_scores_and_keeps_old_predictions(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            b.run(fake("2025-10"), folder)
            old = {p.name: p.read_bytes() for p in folder.glob("20*.csv")}
            day, guess, real, born = b.run(self.long, folder)
            self.assertEqual(str(day), "2026-10")
            self.assertTrue(all((folder / n).read_bytes() == v for n, v in old.items()))
            s = b.sheet(folder, day, guess, real, born, datetime(2026, 12, 29))
            self.assertLess(s["오차"][b.WED], s["오차"][b.SAME])  # 혼인을 따라가는 자료에서는 배운 것이 이긴다
            self.assertEqual((s["기준"], s["끝"], s["잰 달"]), ("2026-10", "2027-10", 120))
            v = s["곳"]["전국"]
            self.assertAlmostEqual(v["앞으로 열두 달"] / v["지난 열두 달"], 1 + v["예상(%)"] / 100, 2)
            self.assertEqual(v["지난 열두 달"], sum(list(self.long["출생아"]["전국"].values())[-12:]))
            self.assertEqual(s["지난 예측"][-1][0], "2025-10")

    def test_missing_month_is_not_skipped_over(self):
        """빠진 달이 있으면 그 열두 달은 세지 않는다."""
        rows = {k: dict(v) for k, v in self.long["출생아"].items()}
        del rows["전국"]["202005"]
        self.assertTrue(b.table(rows)["전국"].rolling(12, min_periods=12).sum()["2020-05":"2021-04"].isna().all())


if __name__ == "__main__":
    unittest.main()
