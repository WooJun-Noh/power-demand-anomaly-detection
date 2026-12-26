"""cafe/ — 답을 아는 지어낸 가게로 시험."""
import unittest

import numpy as np
import pandas as pd

from cafe import answer, run, shops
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
            self.assertAlmostEqual(sv.left(h, y), np.exp(-0.02 * (12 * y - 1)), delta=0.015)  # 한 달을 넘긴 가게만
        shut = d.dropna(subset=["closed"])  # 닫은 가게만 보면 짧게 나온다
        self.assertLess(((shut.closed - shut.opened).dt.days > 3 * 365).mean(), np.exp(-0.72) - 0.05)

    def test_window_counts_only_what_was_watched(self):
        d = pd.DataFrame({"opened": pd.to_datetime(["2020-01-01", "2020-01-01", "2026-06-01", "2015-01-01", "2026-06-01", "2026-06-01"]),
                          "closed": pd.to_datetime([None, "2021-01-01", "2026-08-01", None, "2027-01-01", "2026-06-20"])})
        s = sv.spans(d, "2022-01-01", self.END)
        self.assertEqual(s.index.tolist(), [0, 2, 4])  # 창 전에 닫은 곳 · 다섯 해가 지난 곳 · 한 달 안에 닫은 곳은 없다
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


class Shops(unittest.TestCase):
    def test_reads_lot_from_address(self):
        for a, want in (("인천광역시 부평구 부평동 70-127 1층", ("부평동", "70-127")), ("인천광역시 연수구 송도동 3-2 102동 1호", ("송도동", "3-2")),
                        ("인천광역시 강화군 삼산면 매음리 산 647-5", ("삼산면 매음리", "산 647-5")), ("인천광역시 중구 중앙동1가 12", ("중앙동1가", "12")),
                        ("인천광역시 남동구 구월동 1131-3번지 (1,2층)", ("구월동", "1131-3")), ("인천광역시 서구 101동 5", ("", "")), ("", ("", ""))):
            self.assertEqual(shops.jibun(a), want)

    def test_picks_cafes(self):
        t = pd.DataFrame([("빽다방", "커피숍"), ("동네카페", "기타 휴게음식점"), ("스터디카페", "기타 휴게음식점"), ("김밥집", "기타 휴게음식점"),
                          ("편한커피", "편의점"), ("애견카페", "커피숍")], columns=["BPLC_NM", "BZSTAT_SE_NM"])
        self.assertEqual(shops.is_cafe(t, "cafe").tolist(), [True, True, False, False, False, False])


class Answer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        n = [600, 600, 8]
        d = made(sum(n), np.repeat([0.01, 0.03, 0.02], n))
        d["dong"] = np.repeat(["28200521", "28200522", "28200530"], n)
        d["how"], d["gone"] = "번지", d["closed"].notna()
        d.loc[0, ["closed", "gone"]] = [pd.NaT, True]
        people = pd.DataFrame({"dong": ["28200521", "28200522", "28200530"], "sigungu": "남동구", "name": ["구월3동", "구월4동", "간석1동"],
                               "total": 10000, "members": 3000})
        cls.r = answer.summary(d, people, "2026-12-01", "인천")
        cls.shares = pd.DataFrame({"sigungu": "남동구", "bjd_name": ["구월동", "구월동", "간석동"], "dong": people["dong"], "bjd": ["1", "1", "2"]})

    def test_numbers(self):
        a, b, small = (next(r for r in self.r["동"] if r["동"] == n) for n in ("구월3동", "구월4동", "간석1동"))
        self.assertEqual(self.r["닫은 날 모름"], 1)
        self.assertAlmostEqual(a["남는 비율"]["3"], 70, delta=6)
        self.assertAlmostEqual(b["남는 비율"]["3"], 34, delta=6)
        self.assertTrue(b["3년 범위"][0] <= b["남는 비율"]["3"] <= b["3년 범위"][1])
        self.assertIn("오래", answer.verdict(a))
        self.assertIn("빨리", answer.verdict(b))
        self.assertIn("알 수 없습니다", answer.verdict(small))

    def test_table_has_every_place(self):
        t = run.table({**self.r, "아직 없는 자료": []})
        self.assertEqual(t.count("| 구월") + t.count("| 간석"), 3)
        self.assertIn("표본 적음", t)

    def test_finds_place(self):
        names = lambda q: [r["동"] for r in answer.find(self.r, self.shares, q)[0]]
        self.assertEqual(names("구월3동에 카페를 열면 버틸까?"), ["구월3동"])
        self.assertEqual(sorted(names("구월동에 카페 열면?")), ["구월3동", "구월4동"])
        self.assertEqual(names("해운대에 카페 열면?"), [])
        self.assertIn("찾지 못했습니다", answer.text(self.r, self.shares, "해운대에 카페 열면?"))
        t = answer.text(self.r, self.shares, "구월동에 카페 열면 버틸까?")
        self.assertIn("행정동 2곳", t)
        self.assertIn("예측이 아닙니다", t)
        self.assertIn("인천 전체", t)
        self.assertIn("받은 1개 구", answer.text({**self.r, "아직 없는 구": ["연수구"]}, self.shares, "구월3동 카페"))


if __name__ == "__main__":
    unittest.main()
