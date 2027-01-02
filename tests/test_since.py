"""예측이 맞기 시작한 때를 알아보는 기준(part6_ahead/since.py)."""

import numpy as np
import pandas as pd

from part6_ahead import since


def rows(d):
    """d만큼 나은 예측과 그대로의 오차."""
    return pd.DataFrame({"날": pd.date_range("2027-01-01", periods=len(d), freq="MS").astype(str), "예측": 1 - np.asarray(d), "그대로": 1 + np.asarray(d)})


def test_no_luck():
    """나을 것이 없는 예측이 언제 보아도 20배를 넘는 일은 스무 번에 한 번보다 드물다."""
    r = np.random.default_rng(0)
    assert np.mean([since.purse(np.clip(r.normal(0, .3, 100), -1, 1))[0].max() >= 20 for _ in range(200)]) <= .05


def test_when_it_began():
    d = np.r_[np.full(20, -.1), np.full(60, .3)]
    got = since.judge(rows(d), fields=10)
    assert got["판정"] == "맞기 시작함"
    assert "2028-07-01" <= got["시작한 때"] <= "2028-11-01"  # 스물한째 달이 2028년 9월이다
    assert got["알아본 때"] > got["시작한 때"]
    assert since.judge(rows(d[:25]), fields=10)["판정"] == "아직 모름"
    assert since.judge(rows([]))["겨룸"] == 0


def test_apart():
    """겹치는 기간을 내다본 것은 한 번만 센다."""
    assert since.apart(pd.date_range("2027-01-01", periods=60), 28) == [0, 28, 56]


def test_duel():
    assert since.duel([1, 0, 2], [1, 0, 1]).tolist()[:2] == [0, 0]
    assert since.duel([2], [1])[0] < 0
