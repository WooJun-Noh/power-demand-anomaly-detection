"""예측 모델: 힌트에 미래 값이 섞이지 않는지 본다."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part4_forecast"))

try:
    import train
except ModuleNotFoundError as e:
    if e.name != "sklearn":
        raise
    train = None


@unittest.skipIf(train is None, "scikit-learn 없음")
class NoFuture(unittest.TestCase):
    def test_hints_unchanged_when_future_changes(self):
        """예측할 날 0시부터의 수요 · 기온을 모두 바꿔도 그날 힌트는 그대로여야 한다."""
        idx = pd.date_range("2025-03-01", periods=24 * 30, freq="h")
        rng = np.random.default_rng(0)
        x = pd.Series(rng.uniform(40000, 90000, len(idx)), index=idx)
        days = pd.date_range("2025-03-01", periods=30, freq="D")
        w = pd.DataFrame({"기온": rng.uniform(-5, 20, 30)}, index=days)
        g = pd.DataFrame(rng.uniform(0, 20, (30, 9)), index=days,
                         columns=[f"기온_{h:02d}" for h in range(0, 24, 3)] + ["일사_09_15"])
        day = pd.Timestamp("2025-03-20")

        x2, w2, g2 = x.copy(), w.copy(), g.copy()
        x2[day:] += 12345
        w2.loc[day:, "기온"] += 30
        g2.loc[day + pd.Timedelta(days=1):] += 30  # 그날 예보는 전날 나오므로 알 수 있고, 다음 날 예보부터가 미래다
        a = train.make_table(x, w, g).loc["2025-03-20"].drop(columns="수요")
        b = train.make_table(x2, w2, g2).loc["2025-03-20"].drop(columns="수요")
        self.assertEqual(len(a), 24)
        pd.testing.assert_frame_equal(a, b)

    def test_live_forecast_ignores_target_day(self):
        """매일 돌리는 예측은 그날 수요가 이미 들어와 있어도 보지 않는다."""
        import live
        idx = pd.date_range("2025-03-01", periods=24 * 40, freq="h")
        rng = np.random.default_rng(0)
        x = pd.Series(60000 + 9000 * np.sin(idx.hour / 24 * 6.28) + rng.normal(0, 500, len(idx)), index=idx)
        x.iloc[24 * 30 + 19:24 * 31] = np.nan  # 저녁이 빠진 날
        days = pd.date_range("2025-03-01", periods=40, freq="D")
        g = pd.DataFrame(rng.uniform(0, 20, (40, 9)), index=days,
                         columns=[f"기온_{h:02d}" for h in range(0, 24, 3)] + ["일사_09_15"])
        day = pd.Timestamp("2025-04-01")
        x2 = x.copy()
        x2[day:] *= 2
        a, b = live.predict(*live.rows(x, g, day)), live.predict(*live.rows(x2, g, day))
        self.assertEqual(len(a), 24)
        pd.testing.assert_frame_equal(a, b)
        self.assertTrue(((a["범위 아래"] < a["모델"]) & (a["모델"] < a["범위 위"])).all())

    def test_range_uses_hour_and_holiday(self):
        import error_range
        w = error_range.load()
        idx = pd.date_range("2025-12-24", periods=48, freq="h")
        s = error_range.spread(idx, w)
        self.assertEqual(s.iloc[12], w["12"])
        self.assertTrue((s["2025-12-25"] == w[error_range.HOLIDAY]).all())
        self.assertFalse(s.isna().any())

    def test_range_follows_the_day(self):
        """그날 사정으로 폭을 정한다: 공휴일은 넓게, 처음 보는 날씨에도 배운 끝을 넘지 않게, 힌트가 없으면 시각마다의 폭 그대로."""
        import error_range
        w, how = error_range.load(), error_range.load_days()
        idx = pd.date_range("2025-12-24", periods=48, freq="h")
        t = pd.DataFrame(0.0, idx, error_range.NEEDS).assign(**{"명절까지 날수": 10.0, "햇빛 이은": 180.0, "예보 하루 평균 기온": 12.0})
        s = error_range.spread_days(t, w, how)
        self.assertGreater(s["2025-12-25"].mean(), s["2025-12-24"].mean() * 1.2)
        self.assertGreater(s.iloc[12], s.iloc[0] * 3)
        wild = error_range.spread_days(t.assign(**{"햇빛 하루 - 어제": 1e6}), w, how)
        self.assertAlmostEqual(wild.iloc[12], w["12"] * how.loc["배수", "가운데"] * np.exp(how.loc["끝", "흩어짐"]))
        plain = error_range.spread(idx, w)
        for lacking in (t.drop(columns="햇빛 이은"), t.assign(**{"햇빛 이은": np.nan})):
            pd.testing.assert_series_equal(error_range.spread_days(lacking, w, how), plain)

    def test_fill_gaps_keeps_real_values(self):
        import live
        idx = pd.date_range("2025-03-01", periods=24 * 10, freq="h")
        x = pd.Series(np.arange(len(idx)) % 24 + 100.0, index=idx)
        y = x.copy()
        y.iloc[24 * 8 + 18:24 * 9] = np.nan
        pd.testing.assert_series_equal(live.fill_gaps(y), x, check_freq=False)


if __name__ == "__main__":
    unittest.main()
