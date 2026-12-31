"""이레 뒤 ~ 두 주 뒤의 전력수요 예측(part4_forecast/week_far.py)이 앞날을 미리 보지 않는지, 화면이 읽는 예측에 바르게 이어지는지."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import week_far as model  # noqa: E402
import week_top  # noqa: E402


def world(days=420, seed=1):
    """추울수록, 평일일수록 많이 쓰는 세상. 예보 지도는 그날 기온을 어림해 안다."""
    r = np.random.default_rng(seed)
    d = pd.date_range("2025-01-01", periods=days + 20)
    odd = np.convolve(r.normal(size=len(d) + 4), np.ones(5) / 2, "valid")
    warm = 12 - 14 * np.cos(2 * np.pi * (d.dayofyear.to_numpy() - 15) / 365.25) + 3 * odd
    near = pd.DataFrame({f"기온_{h:02d}": warm + 3 * np.sin((h - 9) / 12 * np.pi) for h in range(0, 24, 3)} | {k: 300. + 5 * odd for k in ("일사_03_09", "일사_09_15", "일사_15_21")}, index=d)
    use = 60000 + 900 * np.maximum(15 - warm, 0) - 9000 * (d.dayofweek >= 5)
    x = pd.Series(np.repeat(use, 24) + 5000 * np.tile(np.sin(np.arange(24) / 24 * 2 * np.pi - 2), len(d)), pd.date_range(d[0], periods=24 * len(d), freq="h"))
    runs = d[:days]
    maps = np.stack([np.repeat((warm[np.arange(days) + a] + r.normal(size=days))[:, None], 4, axis=1) for a in model.spots_far.READ], axis=1)[..., None] + r.normal(size=(days, len(model.spots_far.READ), 4, 36)) * .2
    return x, near, maps, runs


class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x, cls.near, cls.maps, cls.runs = world()
        cls.day = cls.runs[-1] + pd.Timedelta(days=1)
        cls.got = model.predict(cls.x, cls.near, cls.maps, cls.runs, cls.day)["모델"]

    def test_covers_the_second_week(self):
        self.assertEqual((self.got.index[0], len(self.got)), (self.day + pd.Timedelta(days=7), 8 * 24))
        real = self.x.reindex(self.got.index)
        self.assertLess((self.got / real - 1).abs().mean(), .06)

    def test_does_not_see_the_future(self):
        """만든 날의 자정 뒤 수요와 그날 뒤의 하루 뒤 예보를 바꿔도 예측이 그대로여야 한다."""
        x, near = self.x.copy(), self.near.copy()
        x[self.day:] = 1.
        near[self.day + pd.Timedelta(days=1):] = 99.
        pd.testing.assert_series_equal(model.predict(x, near, self.maps, self.runs, self.day)["모델"], self.got)

    def test_last_week_is_a_known_week(self):
        for a, back in ((8, 14), (14, 14), (15, 21)):
            t = model.table(self.x, self.near, self.near, a)
            when = t.index[-1]
            self.assertEqual(t["지난주 같은 시각"].iloc[-1], self.x[when - pd.Timedelta(days=back)])


class Join(unittest.TestCase):
    def test_latest_joins_only_when_asked(self):
        with tempfile.TemporaryDirectory() as d:
            week = Path(d) / "forecast" / "week"
            (week / "far").mkdir(parents=True)
            for path, first, n in ((week, "2027-01-02", 6), (week / "far", "2027-01-08", 8)):
                pd.DataFrame({"모델": 70000}, pd.date_range(first, periods=24 * n, freq="h")).to_csv(path / "2027-01-01.csv", index_label="시각", encoding="utf-8-sig")
            self.assertEqual(len(week_top.latest(d)), 6 * 24)
            both = week_top.latest(d, far=True)
        self.assertEqual(len(both), 14 * 24)
        self.assertTrue(both.notna().all(axis=None) and both.index.is_unique)
        top = week_top.top_days(both)
        self.assertGreater((top["위"] - top["아래"]).iloc[-1], (top["위"] - top["아래"]).iloc[0])


if __name__ == "__main__":
    unittest.main()
