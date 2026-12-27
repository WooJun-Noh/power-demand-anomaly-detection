"""전력가격 예측(price.py · price_live.py): 미래 값이 섞이지 않는지, 채점이 맞는지."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part4_forecast"))

try:
    import price
    import price_live
except ModuleNotFoundError as e:
    if e.name != "sklearn":
        raise
    price = None

DAY = pd.Timestamp("2026-03-10")  # 화요일


def before(n):
    return DAY - pd.Timedelta(days=n)


@unittest.skipIf(price is None, "scikit-learn 없음")
class Price(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = price.load_prices()["2025-12":"2026-03-20"]
        cls.gfs = price.load_weather()["2025-12":"2026-03-20"]

    def rows(self, p, gfs, demand=None):
        t = price.make_table(p, gfs, demand)
        return t[t.index.get_level_values("날짜") == DAY].drop(columns="가격")

    def test_hints_do_not_use_the_day_or_later(self):
        p, gfs = self.p.copy(), self.gfs.copy()
        p.loc[DAY:] = 9999.0
        gfs.loc[DAY + pd.Timedelta(days=1):] = 9999.0
        pd.testing.assert_frame_equal(self.rows(self.p, self.gfs), self.rows(p, gfs))

    def test_demand_hints_stop_two_days_before(self):
        q = pd.DataFrame(np.arange(len(self.p) * 24.0).reshape(-1, 24), index=self.p.index)
        changed = q.copy()
        changed.loc[before(1):] = -1
        pd.testing.assert_frame_equal(self.rows(self.p, self.gfs, q), self.rows(self.p, self.gfs, changed))

    def test_yesterday_and_base(self):
        r = self.rows(self.p, self.gfs)
        self.assertEqual(r["어제 같은 시각"].tolist(), self.p.loc[before(1)].tolist())
        self.assertTrue(np.allclose(r[price.BASE], r[price.SIMPLE[:4]].mean(axis=1)))

    def test_same_type_skips_other_days(self):
        got = price.same_type(self.p, price.day_type(self.p.index), 1)
        self.assertEqual(got.loc[before(1)].tolist(), self.p.loc[before(4)].tolist())  # 월요일의 비슷한 날은 금요일

    def test_live_ignores_known_answer_and_needs_yesterday(self):
        changed = self.p.copy()
        changed.loc[DAY:] = 9999.0
        with mock.patch.object(price, "START", "2026-01-10"):
            a = price_live.predict(price_live.table(self.p, self.gfs, DAY), DAY)
            b = price_live.predict(price_live.table(changed, self.gfs, DAY), DAY)
        pd.testing.assert_frame_equal(a, b)
        self.assertEqual(len(a), 24)
        self.assertTrue((a["모델"] >= 0).all())
        with self.assertRaises(SystemExit):
            price_live.table(self.p[self.p.index < before(1)], self.gfs, DAY)

    def test_all_prices_drops_partial_days(self):
        last = price.load_prices().index[-1]
        t = pd.date_range(last + pd.Timedelta(days=1), periods=30, freq="h")
        self.assertEqual(price_live.all_prices(pd.Series(100.0, index=t)).index[-1], t[0])

    def test_score(self):
        t = pd.date_range(DAY, periods=24, freq="h", name="시각")
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            pd.DataFrame({"모델": 110.0, price.BASE: 120.0, "지난주 같은 시각": 90.0, "만든 시각": "x"}, index=t).to_csv(
                d / "2026-03-10.csv")
            s = price_live.score(d, pd.Series(100.0, index=t))
            self.assertEqual(s.loc[0, price_live.WAYS].tolist(), [10, 20, 10])
            price_live.write_scores(d, s)
            self.assertIn("2026-03-10", (d / "README.md").read_text(encoding="utf-8"))
            self.assertTrue(price_live.score(d, pd.Series(100.0, index=t[:20])).empty)


if __name__ == "__main__":
    unittest.main()
