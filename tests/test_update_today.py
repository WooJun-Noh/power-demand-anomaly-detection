"""하루 중간에 예측을 고치기(part4_forecast/update_today.py)와 그것을 싣는 첫 화면 요약."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analyst import today
from part4_forecast import update_today

DAY = pd.date_range("2027-01-05", periods=24, freq="h", name="시각")


class UpdateTodayTest(unittest.TestCase):
    def setUp(self):
        self.guess = pd.Series(60000.0, DAY)
        self.coef = update_today.load()

    def test_follows_what_happened(self):
        up = update_today.update(self.guess, self.guess[:12] * 1.05, self.coef)
        self.assertEqual([t.hour for t in up.index], list(range(12, 24)))
        self.assertTrue(up["예측"].between(60000, 63600).all(), up)  # 더 쓴 만큼까지만 따라간다
        self.assertTrue((up["범위 아래"] < up["예측"]).all() and (up["예측"] < up["범위 위"]).all())
        same = update_today.update(self.guess, self.guess[:12], self.coef)
        self.assertTrue(np.allclose(same["예측"], 60000, rtol=.01))
        up2 = update_today.update(self.guess, pd.concat([self.guess.shift(-24, freq="h") * 1.05, self.guess[:12]]), self.coef, self.guess.shift(-24, freq="h"))
        self.assertFalse(np.allclose(up2["예측"], same["예측"]))  # 어제 빗나간 것도 본다

    def test_too_early_too_late_and_gaps(self):
        self.assertTrue(update_today.update(self.guess, self.guess[:2], self.coef).empty)
        self.assertTrue(update_today.update(self.guess, self.guess, self.coef).empty)
        self.assertTrue(update_today.update(self.guess, self.guess[:0], self.coef).empty)
        real = (self.guess[:12] * 1.05).drop(DAY[[4, 9]])
        self.assertFalse(update_today.update(self.guess, real, self.coef).isna().any().any())

    def test_range_is_wider_on_a_day_that_goes_wrong(self):
        width = lambda real: ((u := update_today.update(self.guess, real, self.coef))["범위 위"] / u["예측"] - 1).to_numpy()  # noqa: E731
        calm, wild = self.guess[:9] * 1.002, self.guess[:9] * (1 + .03 * np.sin(np.arange(9)))
        self.assertTrue((width(wild) > width(calm) * 1.1).all())
        self.assertTrue((width(calm) > 0).all())

    def test_learns_a_steady_miss(self):
        rng = np.random.default_rng(0)
        rate = pd.DataFrame(rng.normal(0, .03, (300, 1)) + rng.normal(0, .002, (300, 24)))
        old, new = update_today.errors(rate * 0 + 60000, rate, update_today.fit(rate), 11)
        self.assertLess(new.to_numpy().mean(), old.to_numpy().mean() / 4)

    def test_noon_copy_is_kept_and_scored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "forecast").mkdir()
            self.guess.rename("모델").to_csv(root / "forecast" / "2027-01-05.csv")
            real = self.guess * 1.05
            today.keep_noon(root, today.updated(root, real[:10]))  # 오전 9시까지: 아직 남기지 않는다
            self.assertFalse((root / "forecast" / "update").exists())
            today.keep_noon(root, today.updated(root, real[:12]))
            first = (root / "forecast" / "update" / "2027-01-05.csv").read_text()
            today.keep_noon(root, today.updated(root, real[:13] * 1.1))
            self.assertEqual(first, (root / "forecast" / "update" / "2027-01-05.csv").read_text())
            self.assertTrue(today.score_noon(root, real[:20]).empty)
            s = today.score_noon(root, real).iloc[0]
            self.assertEqual((s["고친 때"], s["그대로"]), ("12시", 3000))
            self.assertLess(s["고침"], s["그대로"])


if __name__ == "__main__":
    unittest.main()
