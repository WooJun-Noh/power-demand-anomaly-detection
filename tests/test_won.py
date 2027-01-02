"""석 달 뒤 환율 시험(part6_ahead/won.py), 지표와 기사의 흐름(flows_lines.py), 적게 다뤄진 기사가 먼저인지(early.small_first)."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from part6_ahead import early, flows_lines, won
from part6_ahead.flows import NAMES

COLS = [f"{a}{b}" for a in ("", "일", "드문", "사실") for b in ("수", "강", "약")]


def days(tmp, rows):
    d = pd.DataFrame(rows)
    for c in COLS:
        d[c] = d[c].astype(float) if c in d else 0.
    d["날"] = pd.to_datetime(d["날"])
    d.to_parquet(tmp / "days_ko_all.parquet")


class Won(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_walk_knows_only_the_past(self):
        """석 달 뒤가 아직 나오지 않은 달은 배우지 않는다. 답을 바꿔도 그보다 앞선 예측은 그대로다."""
        r = np.random.default_rng(0)
        month = pd.period_range("2000-01", periods=160, freq="M")
        fx = pd.DataFrame({c: r.normal(0, .02, 160).cumsum() for c in ("한국", "일본", "영국")}, month)
        d = won.table(fx, {"금리": pd.DataFrame(r.normal(size=(160, 3)), month, fx.columns)})
        cols = [*won.OWN, "금리"]
        a = won.walk(d, cols, first="2008-01", last="2012-12")
        fx2 = fx.copy()
        fx2.loc["2011-01":] += 1
        b = won.walk(won.table(fx2, {"금리": d.pivot(index="달", columns="나라", values="금리")}), cols, first="2008-01", last="2012-12")
        early_ = a["달"] < "2011-01"
        assert early_.sum() > 30 and np.allclose(a["낸 값"][early_], b["낸 값"][early_])

    def test_sides_are_real_flows(self):
        assert not {f for v in flows_lines.SIDES.values() for f in v} - set(NAMES) and not set(won.PUSH) - set(NAMES)

    def test_news_of_the_month_meets_what_was_left(self):
        """기사가 센 달에 나머지가 크도록 지어내면 상관이 높고, 달을 돌리면 사라진다."""
        tmp_path = self.tmp
        r = np.random.default_rng(1)
        month = pd.period_range("2019-10", "2024-12", freq="M")
        hot = r.normal(size=len(month))
        days(tmp_path, [{"날": f"{m}-10", "흐름": k, "수": n, "강": s} for m, h in zip(month, hot) for k, n, s in (("전체", 1000, 0), ("국제 유가", 50, 30 + 8 * h))])
        left = {"휘발유값": {1: pd.Series(hot, month)}}
        news = flows_lines.monthly(tmp_path)
        assert flows_lines.match({"모두": news["모두"]}, left)["상관"][0] > .8
        assert abs(flows_lines.match({"모두": news["모두"]}, left, 17)["상관"][0]) < .4

    def test_official_takes_one_line_for_one_name(self):
        """한국은행의 표에서 고른 꼴에 여러 줄이 걸리면 그 지표는 쓰지 않는다."""
        pd.DataFrame([["가", "총지수", "", "", m, 1.] for m in ("202401", "202402")] + [["가", x, "", "", "202401", 2.] for x in ("옷", "옷감")], columns=["표", "항목", "둘째", "셋째", "달", "값"]).to_parquet(self.tmp / "early_T.parquet")
        got = early.official(self.tmp, {"모두": ("T", "^총지수$", ""), "옷": ("T", "^옷", ""), "없는 표": ("X", "", "")})
        assert list(got) == ["모두"] and got["모두"].tolist() == [1, 1] and str(got.index[1]) == "2024-02"

    def test_gain_finds_a_leader_and_not_noise(self):
        """석 달 먼저 움직이는 지표가 있으면 모은 신호가 오차를 줄이고, 그 지표의 때를 어긋나게 하면 줄이지 못한다."""
        at, rng = pd.period_range("2000-01", "2026-12", freq="M"), np.random.default_rng(0)
        lead = np.convolve(rng.normal(size=len(at) + 11), np.ones(12) / 12, "valid").cumsum() / 20
        d = pd.DataFrame({"앞": np.exp(lead), "뒤": np.exp(np.r_[np.zeros(6), lead[:-6]] + rng.normal(0, .002, len(at)))}, index=at)
        assert early.gain(d).loc["뒤", 1.] < .8 < early.gain(d, slide=77).loc["뒤", 1.]

    def test_watch_keeps_what_it_wrote_and_grades_later(self):
        """한 번 적은 값은 고치지 않고, 답이 나오면 채운다. 신호의 무게는 PICK 뒤의 답을 바꿔도 그대로다."""
        at, rng = pd.period_range("2000-01", "2026-12", freq="M"), np.random.default_rng(0)
        lead = np.convolve(rng.normal(size=len(at) + 11), np.ones(12) / 12, "valid").cumsum() / 20
        d = pd.DataFrame({"앞": np.exp(lead), "서울 실거래가": np.exp(np.r_[np.zeros(6), lead[:-6]])}, index=at)
        K = pd.DataFrame({n: x[1] for n, x in early.table(d).items()}).reindex(at)
        e = early.homes_left(d["서울 실거래가"])
        f = early.taught(e, K)
        q = (at >= "2018-01") & e.notna()
        assert e[q].corr(f[q]) > .3 and (e[q] - f[q]).abs().mean() < e[q].abs().mean()
        changed = e.where(at + 3 <= pd.Period(early.PICK, "M"), 99.)
        assert np.allclose(early.taught(changed, K), f, equal_nan=True)
        homes = {"기준": "2026-11", "시도": {"서울": [2., 1.]}, "지난 예측": []}
        g = {"지표": pd.DataFrame({"t": at, "h": 3, "답": np.r_[rng.normal(size=len(at) - 3), [np.nan] * 3], "낸 값": .1})}
        first = early.watch(d, homes, g, self.tmp / "w.csv", "2027-01-02")
        assert len(first) == 4 and first["답"].isna().all()
        homes = {"기준": "2026-12", "시도": {"서울": [9., 1.]}, "지난 예측": [{"기준": "2026-11", "서울": [2., 3.]}]}
        g["지표"]["낸 값"], g["지표"]["답"] = 7., g["지표"]["답"].fillna(5.)
        second = early.watch(d, homes, g, self.tmp / "w.csv", "2027-02-20")
        assert np.allclose(second.iloc[:4][["낸 값", "고친 값"]], first[["낸 값", "고친 값"]], atol=1e-4) and second.iloc[:4]["답"].tolist() == [3., 5., 5., 5.] and len(second) == 5

    def test_small_news_first(self):
        """적게 다뤄진 기사가 한 주 먼저 느는 꼴을 지어내면 그쪽으로 기운다."""
        tmp_path = self.tmp
        r = np.random.default_rng(2)
        week, a = pd.date_range("2020-01-06", periods=200, freq="7D"), r.poisson(60, 200)
        b = np.r_[60, a[:-1]] + r.poisson(5, 200)
        days(tmp_path, [{"날": w, "흐름": k, "수": n, "드문수": q} for w, x, y in zip(week, a, b) for k, n, q in (("전체", 5000, 0), ("환율", x + y, x))])
        t = early.small_first(tmp_path).loc["환율"]
        assert t["적은 것 → 널리"] > .5 and abs(t["널리 → 적은 것"]) < .25


if __name__ == "__main__":
    unittest.main()
