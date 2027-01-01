"""part4_forecast/dust.py — 지어낸 예보로 입력과 출력의 모양을 시험."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part4_forecast"))
import dust  # noqa: E402

RUN = pd.DatetimeIndex(["2026-12-29"])


def fake(level=20.0):
    x = np.zeros((1, 7, 4, 10, len(dust.LATS), len(dust.LONS)), "f4")
    x[:, :, :, 0], x[:, :, :, 1] = level, 1
    x[:, :, :, 2:4], x[:, :, :, 4], x[:, :, :, 5], x[:, :, :, 6] = 2, 280, 50, 275
    return x


class Dust(unittest.TestCase):
    def test_hints(self):
        x = fake()
        x[:, 1, :, 0] = 50  # 이틀째에만 먼지가 짙다
        t = dust.hints(x, RUN)
        self.assertEqual(len(t), 17 * 7)
        self.assertFalse(t.isna().any().any())
        f = dust.full(t)
        third = f.loc[("서울", 3, pd.Timestamp("2027-01-01"))]
        self.assertAlmostEqual(third["전날 먼지"], np.log1p(50), 4)
        first = f.loc[("서울", 1, pd.Timestamp("2026-12-30"))]
        self.assertAlmostEqual(first["전날 먼지"], first["먼지"], 6)  # 전날 값이 없는 첫날
        self.assertEqual(f[list(dust.PLACES)].sum(axis=1).unique().tolist(), [1.0])
        self.assertEqual(list(t.columns), [c for c in dust.load_past().columns if c != "실제"])

    def test_carry(self):
        """에어로졸 예보가 끝난 뒤는 마지막 값을 잇는다. 날씨는 건드리지 않는다."""
        x = fake()
        x[:, 4, 2, 0], x[:, 4, 3, :2], x[:, 5:, :, :2] = 33, np.nan, np.nan
        y = dust.carry(x)
        self.assertEqual({float(y[0, 4, 3, 0, 0, 0]), float(y[0, 6, 3, 0, 0, 0])}, {33.0})
        self.assertTrue((y[:, :, :, 2:] == x[:, :, :, 2:]).all() and np.isnan(x[0, 6, 0, 0]).all())
        self.assertFalse(dust.hints(x, RUN).isna().any().any())

    def test_alike_days(self):
        """닮은 날 모델은 17곳을 모두 내고, 먼지 예보가 짙으면 높게 낸다."""
        try:
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("scipy가 없음")
        past = dust.load_past()
        low, high = (dust.alike_days(past, dust.hints(fake(v), RUN), 2) for v in (5, 40))
        self.assertEqual(len(low), 17)
        self.assertEqual(low.index.get_level_values("날짜").unique().tolist(), [pd.Timestamp("2026-12-31")])
        self.assertTrue((high > low).all())
        self.assertIn(dust.years(past), pd.read_csv(dust.ALIKE).columns)

    def test_spread_goes_up_with_the_forecast(self):
        w = pd.read_csv(dust.WIDTH, index_col="자리")
        s = dust.spread(pd.Series([10.0, 30.0, 60.0]), w["2"])
        self.assertTrue((s["아래"] < s["초미세먼지"]).all() and (s["초미세먼지"] < s["위"]).all())
        self.assertTrue(s["나쁨"].is_monotonic_increasing and s["나쁨"].iloc[0] < 5 and s["나쁨"].iloc[2] > 90)

    def test_writes_once(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(dust, "download", return_value=fake()) as got, mock.patch.object(sys, "argv", ["dust.py", "--store", d, "--date", "2026-12-30"]), \
                mock.patch.object(dust, "predict", side_effect=lambda x, run: pd.DataFrame({"날짜": run + pd.Timedelta(days=1), "곳": ["서울"], "초미세먼지": [20.0], "아래": [12.0], "위": [31.0], "나쁨": [2.0]})):
            dust.main()
            dust.main()
            self.assertEqual(got.call_count, 1)
            self.assertIn('"2026-12-30":{"서울":[20.0,12,31,2]}', (Path(d) / "ask" / "dust.json").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
