"""firms.py의 방법을 지난 때로 되짚어 간단한 규칙과 견준다. 쓰는 코드는 날마다 예측할 때와 같다.

    python -W ignore -m part6_ahead.firms_check --stocks 폴더 --what width --begin 2022-07 --end 2024-12    # 고르는 기간
    python -W ignore -m part6_ahead.firms_check --stocks 폴더 --what width --begin 2025-01 --end 2026-12    # 시험 기간. 본 횟수를 README.md에 적을 것

배울 때는 판단하는 날까지 정답이 나온 표본만 쓴다.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .firms import AHEAD, SIDES, STEP, Profit, Width, came, clues, load, look, pinball, quarters, table, wanted

EVERY = 3  # 판단하는 날 셋마다 다시 배운다. 날마다 하면 오래 걸리고 결과는 거의 같다


def width(folder, begin, end):
    days, w, names = load(folder)
    codes, got = wanted(names), []
    at = [i for i in range(len(days) - 2 - AHEAD, 0, -STEP) if begin <= days[i] <= end][::-1]
    for n in range(0, len(at), EVERY):
        m = Width(table(w, codes, at[n]))
        for i in at[n:n + EVERY]:
            x = look(w, i, codes)
            got.append(m(x).join(x[["v21"]]).join(came(w, i).rename(columns={"s": "정답"})).assign(날=days[i]))
    return pd.concat(got).dropna(subset=["y", "정답"])


def tell_width(d):
    t, by = np.log(d["정답"].clip(lower=.002)), d["날"]
    e = {k: t - np.log(d[c].clip(lower=.002)) for k, c in (("모델", "s"), ("지난 석 달만큼", "규칙"), ("지난 한 달만큼", "v21"))}
    print(f"판단한 날 {by.nunique()}번, 회사 × 날 {len(d):,}줄")
    for k, v in e.items():
        q = np.exp(2 * v)
        print(f"  {k}: 로그 오차 {np.sqrt((v ** 2).mean()):.4f}, QLIKE {(q - 2 * v - 1).mean():.4f}, 설명한 몫 {1 - (v ** 2).mean() / t.var():.3f}, 모델이 더 나은 때 {((e['모델'] ** 2).groupby(by).mean() < (v ** 2).groupby(by).mean()).mean():.0%}")
    for k, a, b in (("모델", "아래", "위"), ("지난 석 달만큼", "규칙아래", "규칙위")):
        lose = (pinball(d["y"], d[a], SIDES[0]) + pinball(d["y"], d[b], SIDES[1])) / 2
        hit = d["y"].between(d[a], d[b])
        print(f"  {k} 범위: 안에 든 비율 {hit.mean():.1%}(때마다 {hit.groupby(by).mean().min():.0%}~{hit.groupby(by).mean().max():.0%}), 벌점 {lose.mean() * 100:.3f}, 폭의 가운데 {(d[b] - d[a]).median():.3f}")
    same = [d["y"].quantile(q) for q in SIDES]
    print(f"  모두 같은 범위(나중에 안 값으로): 벌점 {np.mean([pinball(d['y'], q, a).mean() for q, a in zip(same, SIDES)]) * 100:.3f}")
    print("  해마다", {int(y): [round(float(np.sqrt((v[by.dt.year == y] ** 2).mean())), 3) for v in e.values()] for y in sorted(by.dt.year.unique())})


def profit(folder, begin, end):
    from sklearn.metrics import roc_auc_score
    x, got = clues(quarters(folder)), []
    at = x.index.get_level_values(1)
    for t in sorted(at.unique()):
        now = x[(at == t) & x["d0"].notna() & x["ago"].notna() & x["up"].notna() & x["known"]]
        if len(now) < 200 or not begin <= now["day"].iloc[0] <= end:
            continue
        got.append(Profit(x, t)(now).join(now["up"]).assign(t=t + 1))
    d = pd.concat(got)
    print(f"분기 {d['t'].nunique()}번, 회사 × 분기 {len(d):,}줄, 실제로 는 비율 {d['up'].mean():.3f}")
    first = None
    for k in ("p", "한 줄", "규칙"):
        p = d[k].clip(.01, .99)
        lose = -(d["up"] * np.log(p) + (1 - d["up"]) * np.log(1 - p))
        by = lose.groupby(d["t"].to_numpy()).mean()
        first = by if k == "p" else first
        print(f"  {k}: 맞힘 {((p > .5) == (d['up'] > 0)).mean():.4f}, 로그 손실 {lose.mean():.4f}, AUC {roc_auc_score(d['up'], p):.3f}, 모델이 더 나은 분기 {(first < by).sum()}")
    print(d.assign(말한=pd.cut(d["p"], [0, .3, .45, .55, .7, 1])).groupby("말한", observed=True).agg(말한_평균=("p", "mean"), 실제=("up", "mean"), 수=("up", "size")).round(3).to_string())
    print("  해마다 맞힘", {int(y): [round(float(((g[k] > .5) == (g["up"] > 0)).mean()), 3) for k in ("p", "규칙")] for y, g in d.groupby(d["t"] // 4)})
    return d


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--stocks", type=Path, required=True)
    p.add_argument("--what", choices=("width", "profit"), required=True)
    p.add_argument("--begin", required=True)
    p.add_argument("--end", required=True)
    a = p.parse_args(argv)
    begin, end = pd.Timestamp(a.begin), pd.Timestamp(a.end) + pd.offsets.MonthEnd(1)
    if a.what == "profit":
        profit(a.stocks, begin, end)
    else:
        tell_width(width(a.stocks, begin, end))


if __name__ == "__main__":
    main()
