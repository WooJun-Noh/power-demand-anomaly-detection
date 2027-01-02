"""learn.py의 기준값이 알맞은지 지난 자료로 확인한다.

1) 2024-01 ~ 2025-10을 다달이 앞선 자료로만 학습해 방법마다 예측한다(시험 기간은 쓰지 않는다)
2) 일부러 다른 방법에서 시작시켜, 스스로 더 나은 방법을 찾아가는지 본다
3) 진짜 차이가 없게 만든 점수(차이의 평균을 0으로 맞추고 두 주 묶음마다 앞뒤를 무작위로 뒤집음)에서 한 해 동안 몇 번이나 속는지 센다

    OMP_NUM_THREADS=1 python part4_forecast/learn_check.py --keep 폴더    # 처음은 25분쯤. 예측을 폴더에 두고 다시 쓴다
"""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import learn
import learn_ways
import sun_hints
import train

FIRST = pd.Timestamp("2022-01-01")
OLD = "반년 묵힌 모델"


def part(job):
    from threadpoolctl import threadpool_limits
    table, kind, start, cut, a, b = job
    with threadpool_limits(1):
        return learn_ways._demand_part((kind, table[(table.index >= start) & (table.index < cut)], table[(table.index >= a) & (table.index < b)]))


def guesses() -> pd.DataFrame:
    plain = sun_hints.load_table()
    table = plain.join(sun_hints.smart_hints(plain.index, sun_hints.load_wide().asfreq("D")))
    months = pd.date_range("2024-01-01", "2025-11-01", freq="MS")
    jobs, names = [], []
    for a, b in zip(months, months[1:]):
        for name, start, cut in (("모두", FIRST, a), ("최근", a - pd.DateOffset(months=18), a), ("반년", FIRST, a - pd.DateOffset(months=6))):
            for kind in ("나무", "신경망") + (("신경망(추위 · 더위)", *learn_ways.SUN_NETS, *learn_ways.WIDE_NETS, *learn_ways.AI_NETS) if name == "모두" else ()):
                jobs.append((table, kind, start, cut, a, b))
                names.append((name, kind))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(part, jobs))
        days = pd.date_range(months[0], months[-1] - pd.Timedelta(days=1))
        smart = plain.assign(**{c[3:]: table[c] for c in sun_hints.SMART})
        got_near, got_smart = (list(pool.map(sun_hints._near_part, [(t, days[i::8]) for i in range(8)])) for t in (plain, smart))
    g = {n: pd.concat([p for p, m in zip(got, names) if m == n]) for n in dict.fromkeys(names)}
    both = lambda n: (g[n, "나무"] + g[n, "신경망"]) / 2  # noqa: E731
    base = both("모두")
    day = base.index.normalize()
    real = table["수요"].reindex(base.index)

    def fixed(p, base=None):
        base = p if base is None else base  # base의 지난 오차로 p를 고친다
        missed = (real.groupby(day).sum() / base.groupby(day).sum() - 1).to_frame("하루")
        fix = pd.Series({d: learn_ways.level(missed[missed.index < d].tail(60)) for d in missed.index})
        return p * (1 + fix.reindex(day).to_numpy())
    sun, wide, ai = (sum(g["모두", k] for k in nets) / 2 for nets in (learn_ways.SUN_NETS, learn_ways.WIDE_NETS, learn_ways.AI_NETS))
    near, ai_near = (pd.concat(p).reindex(base.index) for p in (got_near, got_smart))
    return pd.DataFrame({"실제": real, learn_ways.AI_SUN: learn_ways.walk_by_hour(ai, ai_near, real), learn_ways.HOURLY: learn_ways.walk_by_hour(wide, near, real), learn_ways.ALIKE: (wide + near) / 2, learn_ways.WIDE: wide, learn_ways.WIDE_LAST: fixed(wide), learn_ways.SUN: sun, learn_ways.SUN_LAST: fixed(sun), "두 모델 평균": base, "신경망만": g["모두", "신경망"], "최근 1년 반만 배우기": both("최근"),
                         learn_ways.LAST: fixed(base), OLD: both("반년"),
                         learn_ways.NET_LAST: fixed(g["모두", "신경망"]),
                         learn_ways.NET_MIX: fixed((g["모두", "신경망"] + g["모두", "신경망(추위 · 더위)"]) / 2, g["모두", "신경망"])})


def by_luck(s: pd.DataFrame, now: str, seed: int) -> pd.DataFrame:
    """now와 진짜 차이가 없는 방법들의 한 해 점수."""
    r = np.random.default_rng(seed)
    at = (np.arange(365) + r.integers(len(s))) % len(s)
    base = s[now].to_numpy()
    out = {now: base[at]}
    for way in s.columns.drop(now):
        gap = base - s[way].to_numpy()
        out[way] = base[at] - (gap - gap.mean())[at] * np.repeat(r.choice([-1, 1], 27), 14)[:365]
    return pd.DataFrame(out, index=pd.date_range("2027-01-01", periods=365))


def fooled(job) -> bool:
    return bool(learn.replay(by_luck(*job), job[1])[1]["기록"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", type=Path, required=True, help="예측을 두고 다시 쓸 폴더")
    ap.add_argument("--luck", type=int, default=100, help="우연뿐인 해를 몇 번 지어 볼까")
    args = ap.parse_args()
    path = args.keep / "learn_check.csv"
    if not path.exists():
        args.keep.mkdir(parents=True, exist_ok=True)
        guesses().round(1).to_csv(path, index_label="시각")
    d = pd.read_csv(path, index_col="시각", parse_dates=True)
    s = d.drop(columns="실제").sub(d["실제"], axis=0).abs().groupby(d.index.normalize()).mean().dropna()
    now = "두 모델 평균"
    print(f"{len(s)}일 평균 절대 오차(MW)와 「{now}」보다 줄어든 오차의 95% 범위")
    for way in s:
        lo, hi = train.gain_range((s[now] - s[way]).to_numpy())
        print(f"  {way:<14} {s[way].mean():7,.0f}   {lo:,.0f} ~ {hi:,.0f}")
    print("\n이 방법에서 시작했다면: 그대로 둔 오차 → 스스로 고른 오차")
    for way in s:
        used, state = learn.replay(s, way)
        got = np.mean([s.at[t, u] for t, u in used.items()])
        print(f"  {way:<14} {s[way].mean():7,.0f} → {got:,.0f}   " + " · ".join(f"{r['날짜']} {r['일']} {r['으로']}" for r in state["기록"]))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        n = sum(pool.map(fooled, [(s.drop(columns=learn_ways.DEMAND_OUT, errors="ignore"), now, k) for k in range(args.luck)], chunksize=5))
    print(f"\n진짜 차이가 없을 때 한 해에 한 번이라도 방법을 바꾼 비율: {n / args.luck:.0%}({args.luck}번 가운데 {n}번)")


if __name__ == "__main__":
    main()
