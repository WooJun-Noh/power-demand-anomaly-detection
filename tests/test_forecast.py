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
        day = pd.Timestamp("2025-03-20")

        x2, w2 = x.copy(), w.copy()
        x2[day:] += 12345
        w2.loc[day:, "기온"] += 30
        a = train.make_table(x, w).loc["2025-03-20"].drop(columns="수요")
        b = train.make_table(x2, w2).loc["2025-03-20"].drop(columns="수요")
        self.assertEqual(len(a), 24)
        pd.testing.assert_frame_equal(a, b)


if __name__ == "__main__":
    unittest.main()
