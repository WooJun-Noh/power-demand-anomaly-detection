"""달마다의 지표를 기사로 고쳐 보는 것(part6_ahead/flows_lines.py)."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from part6_ahead import flows_lines as F
from part6_ahead.flows import NAMES


def made(strong=2.):
    at = pd.period_range("2020-01", periods=40, freq="M")
    v = pd.DataFrame(0., at, NAMES)
    v["물가"] = np.where(np.arange(40) % 2, strong, -strong)
    return v


class FlowsLines(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def test_calm_is_left_alone(self):
        v = made(1.)
        assert (F.signal(v, "소비자물가", F.CALM) == 0).all() and (F.signal(v, "소비자물가") != 0).all()

    def test_lean_uses_only_known_errors(self):
        """나머지가 흐름의 쪽과 같으면 오차가 줄고, 앞으로의 나머지를 바꿔도 지난 달의 고친 값은 그대로다."""
        v = made(3.)
        e = pd.Series(np.sign(v["물가"].to_numpy()) * .5, v.index)
        a = F.lean(v, {"소비자물가": {1: e}}, "2020-01", "2023-04")
        assert F.better(a).loc["소비자물가", 1] < 1
        late = e.copy()
        late.iloc[-3:] *= 9
        b = F.lean(v, {"소비자물가": {1: late}}, "2020-01", "2023-04")
        assert np.allclose(a["고친"][:-3], b["고친"][:-3])

    def test_watch_keeps_what_was_written(self):
        tmp_path = self.tmp
        v, at = made(3.), pd.period_range("2022-01", periods=14, freq="M")
        d = pd.DataFrame({"t": at, "h": 1, "답": [.1] * 13 + [np.nan], "낸 값": 0.})
        first = F.watch(v, {"소비자물가": d}, tmp_path / "w.csv")
        assert len(first) == 1 and first["고친 값"][0] != 0
        again = F.watch(v, {"소비자물가": d.assign(**{"답": .1, "낸 값": .05})}, tmp_path / "w.csv")
        assert len(again) == 1 and again["낸 값"][0] == 0


if __name__ == "__main__":
    unittest.main()
