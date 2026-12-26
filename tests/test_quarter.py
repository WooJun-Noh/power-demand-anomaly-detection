"""15분 값 읽기: 더하기 · 최대수요 · 구간 끝 시각 · 시간별 파일은 전과 같은지."""

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))

import detect  # noqa: E402

T = pd.date_range("2026-01-01", periods=96 * 20, freq="15min")
V = np.random.default_rng(0).uniform(1, 9, len(T)).round(2)
USE = pd.Series(V, T).resample("h").sum()
TOP = pd.Series(V, T).resample("h").max() * 4


class QuarterTest(unittest.TestCase):
    def check(self, times, name="사용량(kWh)", v=V, use=USE, top=TOP):
        raw = pd.DataFrame({"시각": times, name: v})
        pd.testing.assert_series_equal(detect.to_series(raw), use, check_names=False, check_freq=False)
        pd.testing.assert_series_equal(detect.to_peak(raw), top, check_names=False, check_freq=False)

    def test_start_labels(self):
        self.check(T.strftime("%Y-%m-%d %H:%M"))

    def test_end_labels(self):
        self.check((T + pd.Timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M"))
        self.check([f"{t:%Y-%m-%d} " + ("24:00" if e.hour == e.minute == 0 else f"{e:%H:%M}")
                    for t, e in zip(T, T + pd.Timedelta(minutes=15))])
        # 광양 철강 공장 파일: 일/월/년, 마지막 구간은 같은 날짜의 00:00
        self.check([f"{t:%d/%m/%Y} {e:%H:%M}" for t, e in zip(T, T + pd.Timedelta(minutes=15))])

    def test_kw_column(self):
        self.check(T.strftime("%Y-%m-%d %H:%M"), "전력(kW)", V * 4)

    def test_missing_quarter_blanks_the_hour(self):
        raw = pd.DataFrame({"시각": T, "값": V}).drop(index=5)
        x = detect.to_series(raw)
        self.assertTrue(np.isnan(x.iloc[1]))
        self.assertEqual(x.isna().sum(), 1)

    def test_hourly_unchanged(self):
        raw = pd.DataFrame({"시각": USE.index, "값": USE.to_numpy()})
        pd.testing.assert_series_equal(detect.to_series(raw), USE, check_names=False, check_freq=False)
        pd.testing.assert_series_equal(detect.to_peak(raw), USE, check_names=False, check_freq=False)


if __name__ == "__main__":
    unittest.main()
