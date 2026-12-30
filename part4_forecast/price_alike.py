"""닮은 날을 찾아 내일 전력가격을 맞히는 모델. 나무 모델의 예측에 30%를 섞는다(learn_ways.PRICE_NEAR). 셈은 수요의 것(alike.py)과 같다.

하루를 한 줄로 보고, 가격 모델과 같은 힌트로 「기준값에서 얼마나 달라질지」를 24시간 한꺼번에 맞힌다.
가격은 가끔 0원 근처로 뚝 떨어진다. 그런 하루가 모두를 끌고 가지 않도록, 배울 때는 달라진 폭을 흔한 크기의 1.5배에서 자른다.

    python part4_forecast/price_alike.py    # 묶음마다의 무게(price_alike.csv)를 다시 정함, 1분 안
"""

import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

import alike  # noqa: E402
import price  # noqa: E402

FILE = Path(__file__).with_name("price_alike.csv")
EARLY, LATE = "2024년 6월까지", "2025년 6월까지"  # 무게를 정할 때 본 자료. 시험 기간(price.TEST)부터는 뒤의 것을 쓴다
CUT = 1.5  # 달라진 폭의 열에 아홉이 드는 크기의 몇 배에서 자르나
KINDS = ("요일", "날 종류", "휴일 종류", "어제 날 종류")  # 크기가 아니라 이름인 힌트
GROUPS = [("요일", "^요일|날 종류"), ("휴일", "쉰|쉴|휴일|명절"), ("때", "계절|며칟날"), ("햇빛", "일사"), ("기온", "기온"), ("어제", "어제"),
          ("흐름", "흩어짐|최저"), ("지난 가격", "")]


def by_day(t: pd.DataFrame) -> tuple:
    """price.make_table()의 표 → (하루 한 줄의 힌트, 기준값에서 달라진 24시간, 기준값, 칸마다의 묶음)."""
    parts, groups = [], []
    for c in price.hints_of(t, flow=True):
        if c == "시각":
            continue
        w = t[c].unstack().astype(float)
        if c in KINDS:
            w = pd.DataFrame({f"{c} {v:g}": (w[0] == v).astype(float) for v in sorted(w[0].dropna().unique())})
        elif c == "연중 며칠째":
            turn = w[0] / 365.25 * 2 * np.pi
            w = pd.DataFrame({f"계절 {f.__name__}{k}": f(k * turn) for k in (1, 2) for f in (np.sin, np.cos)})
        elif ((w.max(axis=1) - w.min(axis=1)).fillna(0) < 1e-9).mean() > .99:
            w = w[[0]].set_axis([c], axis=1)
        else:
            w = pd.DataFrame(w.to_numpy().reshape(len(w), 12, 2).mean(axis=2), w.index, [f"{c}_{h}" for h in range(0, 24, 2)])
        w = w.loc[:, w.nunique() > 1]
        parts.append(w)
        groups += [next(g for g, words in GROUPS if re.search(words, c if c != "연중 며칠째" else "계절"))] * w.shape[1]
    base = t[price.BASE].unstack()
    return pd.concat(parts, axis=1), t["가격"].unstack() - base, base, np.array(groups)


def _targets(y: pd.DataFrame) -> tuple:
    most = CUT * y.stack().abs().quantile(.9)
    y = y.clip(-most, most)
    return ((y - y.mean()) / y.std().mean()).to_numpy(), y.mean().to_numpy(), y.std().mean()


def fit_predict(table: pd.DataFrame, days: pd.DatetimeIndex) -> pd.Series:
    """days[0]보다 앞선 날로 배워 days의 가격을 낸다. 힌트가 빈 날은 빈 값이다. table에 days 뒤의 날이 있어도 보지 않는다."""
    when = table.index.get_level_values("날짜")
    table = table[(when >= price.START) & (when <= days[-1])]
    x, y, base, groups = by_day(table)
    full = x.notna().all(axis=1) & base.notna().all(axis=1)
    known, now = full & (x.index < days[0]) & y.notna().all(axis=1), full & x.index.isin(days)
    out = pd.Series(np.nan, table.index[table.index.get_level_values("날짜").isin(days)])
    if now.any():
        z, (target, middle, size) = alike._scaled(x, known), _targets(y[known])
        w = pd.read_csv(FILE, index_col="이름")[LATE if days[0] >= pd.Timestamp(price.TEST[0]) else EARLY]
        got = alike.answer(z[known], target, z[now], groups, w) * size + middle + base[now].to_numpy()
        out.update(pd.DataFrame(got, x.index[now], range(24)).clip(lower=0).stack())
    return out


def main():
    t = price.make_table(price.load_prices(), price.load_weather(), None)
    t = t[t.index.get_level_values("날짜") >= price.START]
    out = {}
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for name, end in ((EARLY, price.VALID[0]), (LATE, price.TEST[0])):
            x, y, _, groups = by_day(t[t.index.get_level_values("날짜") < end])
            known = x.notna().all(axis=1) & y.notna().all(axis=1)
            out[name] = alike.weigh(alike._scaled(x, known)[known], _targets(y[known])[0], groups, pool, .1)
    out = pd.DataFrame(out)
    out.round(4).to_csv(FILE, index_label="이름", encoding="utf-8")
    print(out.round(3).to_string())


if __name__ == "__main__":
    main()
