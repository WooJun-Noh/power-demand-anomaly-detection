"""예측이 맞기 시작한 때를 알아보는 기준(part6_ahead/since.py)."""

import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from part6_ahead import since


def rows(d):
    """d만큼 나은 예측과 그대로의 오차."""
    return pd.DataFrame({"날": pd.date_range("2027-01-01", periods=len(d), freq="MS").astype(str), "예측": 1 - np.asarray(d), "그대로": 1 + np.asarray(d)})


class Since(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_no_luck(self):
        """나을 것이 없는 예측이 언제 보아도 20배를 넘는 일은 스무 번에 한 번보다 드물다."""
        r = np.random.default_rng(0)
        assert np.mean([since.purse(np.clip(r.normal(0, .3, 100), -1, 1))[0].max() >= 20 for _ in range(200)]) <= .05

    def test_when_it_began(self):
        d = np.r_[np.full(20, -.1), np.full(60, .3)]
        got = since.judge(rows(d), fields=10)
        assert got["판정"] == "맞기 시작함"
        assert "2028-07-01" <= got["시작한 때"] <= "2028-11-01"  # 스물한째 달이 2028년 9월이다
        assert got["알아본 때"] > got["시작한 때"]
        assert since.judge(rows(d[:25]), fields=10)["판정"] == "아직 모름"
        assert since.judge(rows([]))["겨룸"] == 0

    def test_apart(self):
        """겹치는 기간을 내다본 것은 한 번만 센다."""
        assert since.apart(pd.date_range("2027-01-01", periods=60), 28) == [0, 28, 56]

    def test_duel(self):
        assert since.duel([1, 0, 2], [1, 0, 1]).tolist()[:2] == [0, 0]
        assert since.duel([2], [1])[0] < 0

    def test_only_what_was_told_before(self):
        """되짚어 낸 것과 아직 끝나지 않은 달은 세지 않고, 겹치는 기간은 한 번만 센다."""
        tmp_path = self.tmp
        f = tmp_path / "learn/집값"
        f.mkdir(parents=True)
        (f / "state.json").write_text(json.dumps({"지금": "새것", "부터": "2027-03-01", "전": "옛것", "되짚음": "2026-10-01"}), encoding="utf-8")
        pd.DataFrame({"날짜": [f"2026-{m:02d}-01" for m in (9, 10, 11, 12)] + [f"2027-{m:02d}-01" for m in (1, 2, 3)], "새것": 1., "옛것": 2., "그대로": 3.}).to_csv(f / "scores.csv", index=False)
        (tmp_path / "learn/앞날").mkdir()
        (tmp_path / "ask").mkdir()
        pd.DataFrame([["2027-01-02", "금", "2026-12", "2027-01", 11., 0, 0], ["2027-02-02", "금", "2027-01", "2027-02", 11., 0, 0]], columns=["만든 날", "이름", "때", "달", "가운데", "아래", "위"]).to_csv(tmp_path / "learn/앞날/made.csv", index=False)
        (tmp_path / "ask/lines_ahead.json").write_text(json.dumps({"만든 때": "2027-02-10T00:00+09:00", "지표": [{"이름": "금", "갈래": "모델", "때": "2027-01", "앞": [], "지난": ["2026-12", [10., 12., 13.]]}]}), encoding="utf-8")
        got = since.gather(tmp_path)
        assert got["석 달 뒤 집값"].to_numpy().tolist() == [["2026-11-01", 2., 3.], ["2027-02-01", 2., 3.]]
        assert got["한 달 뒤 금"].to_numpy().tolist() == [["2026-12-01", 1., 2.]]


if __name__ == "__main__":
    unittest.main()
