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

    def test_alike_does_not_see_the_day_or_later(self):
        import alike
        import price_alike
        p = price.load_prices()["2024-12":"2026-03-20"]
        gfs = price.load_weather()["2024-12":"2026-03-20"]
        changed = p.copy()
        changed.loc[DAY:] = 9999.0
        days = pd.DatetimeIndex([DAY])
        a, b = (price_alike.fit_predict(price.make_table(q, gfs, None), days) for q in (p, changed))
        pd.testing.assert_series_equal(a, b)
        self.assertEqual(len(a), 24)
        self.assertLess((a - p.loc[DAY].to_numpy()).abs().mean(), 40)
        gfs.loc[DAY] = np.nan
        self.assertTrue(price_alike.fit_predict(price.make_table(p, gfs, None), days).isna().all())  # 예보가 없으면 나무만 쓴다
        self.assertEqual(set(pd.read_csv(price_alike.FILE, index_col=0).index), {*(g for g, _ in price_alike.GROUPS), *alike.MODEL})

    def test_flow_hints(self):
        """요즘 가격의 흐름은 어제까지의 값이고, 달라고 할 때만 모델에 준다."""
        r, y = self.rows(self.p, self.gfs), self.p.loc[before(1)]
        self.assertTrue(np.allclose(r["어제 한 시간 앞"][1:] + r[price.BASE][1:], y[:-1]))
        self.assertTrue(np.allclose(r["어제 한 시간 뒤"][:-1] + r[price.BASE][:-1], y[1:]))
        self.assertTrue(np.allclose(r["최근 7일 최저"] + r[price.BASE], self.p.loc[before(7):before(1)].min()))
        self.assertFalse(set(price.FLOW_HINTS) & set(price.hints_of(r)))
        self.assertTrue(set(price.FLOW_HINTS) <= set(price.hints_of(r, flow=True)))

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

    def test_pretrained_is_mixed_only_when_there(self):
        import learn_ways
        import pretrained
        hour = pd.date_range("2026-01-01", periods=24 * 10, freq="h")
        w, = pretrained.windows(pd.Series(range(240), hour, dtype=float), [hour[24 * 5]], long=48)
        self.assertEqual((w[0], w[-1], len(w)), (72, 119, 48))  # 그날의 값은 들어가지 않는다
        big = pd.Series(100.0, pd.date_range(DAY, periods=24, freq="h"))
        ways = [learn_ways.FLOW, learn_ways.PRICE_BIG]
        with mock.patch.object(price, "START", "2026-01-10"):
            none, some = (learn_ways.price(price_live.table(self.p, self.gfs, DAY, b), DAY, ways, None) for b in (None, big))
        self.assertTrue(np.allclose(none[ways[0]], none[ways[1]]))
        self.assertTrue(np.allclose(none[ways[0]], some[ways[0]]))  # 힌트로는 쓰지 않는다
        self.assertTrue(np.allclose(some[ways[1]], .7 * some[ways[0]] + 30))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(pretrained.load(Path(tmp), DAY))

    def test_range(self):
        """범위는 예측을 품고 0원 아래로 내려가지 않으며, 모자란 만큼 늘리면 열에 아홉이 들어온다."""
        import price_range
        rng = np.random.default_rng(0)
        at = pd.MultiIndex.from_product([pd.date_range("2026-01-01", periods=200), range(24)], names=["날짜", "시각"])
        real = pd.Series(rng.normal(100, 20, len(at)), at)
        raw = pd.DataFrame({"범위 아래": 90.0, "범위 위": 110.0}, at)
        out = price_range.widen(raw, price_range.fit(raw, real))
        self.assertAlmostEqual(real.between(out["범위 아래"], out["범위 위"]).mean(), .9, delta=.01)
        low = price_range.widen(pd.DataFrame({"범위 아래": 1.0, "범위 위": 90.0}, at[:24]), pd.read_csv(price_range.FILE, index_col="시각"))
        self.assertGreaterEqual(low.min().min(), 0)
        with mock.patch.object(price_range, "ends", lambda *a: raw[:24]):
            got = price_range.predict(None, None, np.full(24, 300.0))
        self.assertTrue((got["범위 위"] == 300).all() and (got["범위 아래"] < 110).all())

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
