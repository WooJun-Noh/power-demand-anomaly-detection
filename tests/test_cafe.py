"""cafe/ — 답을 아는 지어낸 가게로 시험."""
import unittest

import numpy as np
import pandas as pd

from cafe import survival as sv


def made(n, monthly, seed=0, start="2010-01-01", end="2026-12-01", place=None):
    """한 달에 monthly만큼씩 닫는 가게들."""
    r = np.random.default_rng(seed)
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    opened = first + pd.to_timedelta(r.integers(0, (last - first).days, n), unit="D")
    closed = pd.Series(opened + pd.to_timedelta(np.ceil(r.exponential(1 / np.broadcast_to(monthly, n)) * sv.MONTH), unit="D"))
    return pd.DataFrame({"opened": opened, "closed": closed.where(closed <= last)})


class Survival(unittest.TestCase):
    END = "2026-12-01"

    def test_recovers_known_rate_with_shops_still_open(self):
        d = made(20000, 0.02)
        h = sv.hazard(sv.spans(d, "2021-12-01", self.END))
        for y in (1, 3, 5):
            self.assertAlmostEqual(sv.left(h, y), np.exp(-0.02 * 12 * y), delta=0.015)
        shut = d.dropna(subset=["closed"])  # 닫은 가게만 보면 짧게 나온다
        self.assertLess(((shut.closed - shut.opened).dt.days > 3 * 365).mean(), np.exp(-0.72) - 0.05)

    def test_window_counts_only_what_was_watched(self):
        d = pd.DataFrame({"opened": pd.to_datetime(["2020-01-01", "2020-01-01", "2026-06-01", "2015-01-01", "2026-06-01"]),
                          "closed": pd.to_datetime([None, "2021-01-01", "2026-06-01", None, "2027-01-01"])})
        s = sv.spans(d, "2022-01-01", self.END)
        self.assertEqual(s.index.tolist(), [0, 2, 4])  # 창 전에 닫은 곳 · 다섯 해가 지난 곳은 없다
        self.assertAlmostEqual(s.enter[0], 24, delta=.1)
        self.assertEqual((s.leave[0], s.shut[0], s.shut[2], s.shut[4]), (60, False, True, False))

    def test_age_not_seen_gives_no_answer(self):
        d = pd.DataFrame({"opened": pd.to_datetime(["2025-12-01"]), "closed": pd.to_datetime([None])})
        h = sv.hazard(sv.spans(d, "2021-12-01", self.END))
        self.assertEqual((sv.left(h, 1), sv.left(h, 3)), (None, None) if np.isnan(h[11]) else (1.0, None))

    def test_small_places_are_pulled_to_the_city(self):
        r = np.random.default_rng(1)
        size = np.r_[np.full(40, 400), np.full(40, 6)]
        true = r.gamma(10, 1 / 10, 80)
        place = pd.Series(np.repeat(np.arange(80), size))
        d = made(len(place), 0.015 * true[place], seed=2)
        s = sv.spans(d, "2021-12-01", self.END)
        t, var = sv.by_place(s, place.reindex(s.index), sv.hazard(s))
        self.assertAlmostEqual(var, 0.1, delta=0.06)
        big, small = t.loc[t.index < 40], t.loc[t.index >= 40]
        self.assertLess((small.ratio - 1).abs().mean(), (small.raw - 1).abs().mean() / 2)
        self.assertGreater(np.corrcoef(big.ratio, true[big.index])[0, 1], 0.8)
        inside = ((t.low <= true[t.index]) & (true[t.index] <= t.high)).mean()
        self.assertGreater(inside, 0.65)
        c = sv.check(d, place, "2023-12-01", self.END)
        self.assertLess(c["당김"], c["모두 같음"])
        self.assertLess(c["당김"], c["날것"])

    def test_same_places_are_not_told_apart(self):
        place = pd.Series(np.repeat(np.arange(100), 30))
        got = []
        for seed in range(5):
            d = made(3000, 0.015, seed=seed)
            s = sv.spans(d, "2021-12-01", self.END)
            t, _ = sv.by_place(s, place.reindex(s.index), sv.hazard(s))
            got.append((t.ratio - 1).abs().max())
        self.assertLess(np.median(got), 0.15)


if __name__ == "__main__":
    unittest.main()
