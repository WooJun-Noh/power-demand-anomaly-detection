"""가게가 닫을 확률: 앞날이 힌트에 섞이지 않는지, 채점이 맞는지, 결과가 정해 둔 자리에만 나오는지."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from part6_ahead import shops as s  # noqa: E402

DAY = pd.Timestamp("2026-01-10")


def raw(n=3000, seed=0):
    """작은 가게일수록, 연 지 얼마 안 될수록 잘 닫는 가짜 인허가 표."""
    r = np.random.default_rng(seed)
    opened = pd.Timestamp("2016-01-01") + pd.to_timedelta(r.integers(0, 3600, n), unit="D")
    area = r.choice([10, 100], n)
    life = pd.to_timedelta((r.exponential(np.where(area == 10, 700, 4000))).astype(int) + 1, unit="D")
    closed = pd.Series(opened + life)
    gone = closed < pd.Timestamp("2026-06-30")
    region = r.choice(["3490000", "3500000"], n)
    return pd.DataFrame({
        "OPN_ATMY_GRP_CD": region, "MNG_NO": [f"m{i}" for i in range(n)], "SALS_STTS_CD": np.where(gone, "03", "01"),
        "DTL_SALS_STTS_NM": np.where(gone, "폐업", "영업"), "LCPMT_YMD": pd.Series(opened).dt.strftime("%Y-%m-%d"),
        "CLSBIZ_YMD": closed.dt.strftime("%Y-%m-%d").where(gone, ""), "BPLC_NM": [f"가게{i % 50} 점" for i in range(n)],
        "BZSTAT_SE_NM": "커피숍", "LCTN_AREA": area.astype(str), "CRD_INFO_X": (170000 + r.integers(0, 3000, n)).astype(str),
        "CRD_INFO_Y": (440000 + r.integers(0, 3000, n)).astype(str), "DONG": [f"인천광역시 구 {i % 3}동" for i in range(n)],
        "LOTNO_ADDR": [f"인천광역시 구 {i % 3}동 {i % 200 + 1}" for i in range(n)]})


class Shops(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = raw()
        cls.d = s.shops(cls.raw)

    def test_hints_do_not_see_the_future(self):
        """그날 뒤에 닫거나 연 가게를 지우고 다시 만들어도 힌트가 같다."""
        a = s.hints(self.d, DAY)
        known = self.d[self.d["opened"] <= DAY].copy()
        known.loc[known["closed"] > DAY, "closed"] = pd.NaT
        b = s.hints(known, DAY)
        cols = [c for c in s.columns(a, True)] + ["id"]
        pd.testing.assert_frame_equal(a[cols], b[cols])

    def test_only_open_shops(self):
        a = s.hints(self.d, DAY)
        self.assertTrue((a["opened"] <= DAY).all())
        self.assertFalse((a["closed"] <= DAY).any())

    def test_changeable_words_stay_out(self):
        """나중에 바뀔 수 있는 상호 · 넓이 · 업태는 「자리만 보기」에 들어가지 않는다."""
        cols = s.columns(s.hints(self.d, DAY), False)
        self.assertFalse([c for c in cols if c.split("_")[0] in s.WORDS])
        self.assertFalse({"opened", "closed", "id"} & set(s.columns(s.hints(self.d, DAY), True)))

    def test_model_learns_what_matters(self):
        p = s.predict("cafe", self.d, DAY)
        r = s.score(p, self.d, DAY)
        self.assertGreater(r["닫음"], 10)
        self.assertLess(r[s.FULL], r[s.SIMPLE])
        self.assertTrue(p[[s.SIMPLE, s.PLACE, s.FULL, "한 해"]].stack().between(0, 1).all())

    def test_score_counts_only_three_months(self):
        old = pd.DataFrame({"region": "1", "id": ["a", "b", "c", "옮김"], s.SIMPLE: .5, s.PLACE: .5, s.FULL: .5})
        d = pd.DataFrame({"region": "1", "id": ["a", "b", "c"], "closed": [DAY + pd.Timedelta(days=30), DAY + pd.Timedelta(days=200), pd.NaT]})
        r = s.score(old, d, DAY)
        self.assertEqual((r["가게"], r["닫음"]), (3, 1))
        self.assertAlmostEqual(r[s.SIMPLE], 100 * np.log(2), 3)

    def test_run_keeps_old_predictions_and_scores_them(self):
        with tempfile.TemporaryDirectory() as t:
            root, out = Path(t, "in"), Path(t, "out")
            (root / "cafe").mkdir(parents=True)
            self.raw.to_csv(root / "cafe" / "3490000.csv.gz", index=False)
            s.run(root, out, DAY, workers=1)
            first = (out / "pred" / "2026-01-10.csv.gz").read_bytes()
            made, scored = s.run(root, out, "2026-01-20", workers=1)
            self.assertEqual((made, scored), ({}, 0))  # 같은 달에는 한 번만
            made, scored = s.run(root, out, "2026-04-25", workers=1)
            self.assertEqual((list(made), scored), (["cafe"], 1))
            self.assertEqual(first, (out / "pred" / "2026-01-10.csv.gz").read_bytes())
            self.assertEqual(len(pd.read_csv(out / "scores.csv")), 1)
            self.assertTrue((pd.read_csv(out / "towns.csv")["가게"] >= s.LEAST).all())


if __name__ == "__main__":
    unittest.main()
