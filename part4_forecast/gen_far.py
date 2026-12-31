"""이레 뒤부터 두 주 뒤까지의 전기를 무엇으로 만들지 시간마다 예측한다. 엿새 뒤까지는 gen_mix.py가 낸다. 매일 자정 뒤, 먼 날의 날씨(spots_far.py) 다음에 한 번.

- 날씨: 두 주 뒤까지의 수요(week_far.py)와 똑같이, 전국 예보 지도로 그날 도시들의 기온과 햇빛이 그맘때보다 얼마나 다를지를 배워 낸다
- 발전원: 조건이 닮은 지난 날들로 다섯 발전원의 24시간을 한꺼번에 맞히는 모델 하나. 나무와 신경망을 섞어도 거의 같아 넣지 않았다(README)

data 브랜치 gen_forecast/later/<만든 날>.csv(고치지 않음) · later_scores.csv에 남기고, 질문 화면이 읽는 ask/gen_mix.json에 잇는다.

    python part4_forecast/gen_far.py --store store [--date 2027-01-01]
    OMP_NUM_THREADS=1 python part4_forecast/gen_far.py --check     # 지난 기간의 점수와 폭을 다시 구함, 1분 안
"""

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

import gen_mix
import live
import spots_far
import week_far
from analyst import store as collected

DAYS = spots_far.DAYS


def usable(z):
    return z[z[[f"{k} 이레" for k in [*gen_mix.KINDS, gen_mix.REST]]].notna().all(axis=1)]


def _one(job):
    """닮은 날 모델만으로 낸 한 묶음의 답."""
    x, y, z = job
    v = gen_mix._part((gen_mix.NEAR, x, y, z))
    return gen_mix.finish(v, v, v, z)


def predict(g, near, maps, runs, day):
    """day의 자정에 본 이레 뒤 ~ 두 주 뒤의 시간마다 발전원. 발전량은 그제 것까지만 안다."""
    before = day - pd.Timedelta(days=1)
    g, past = g[g.index < before], near[(near.index >= g.index[0].normalize()) & (near.index <= day)].dropna(how="all")
    jobs, target = [], np.asarray(runs == before)
    for a in DAYS:
        own = week_far.weather(maps, runs, past.asfreq("D"), a, target, lambda d: np.asarray(d <= day))
        x, y = gen_mix.ready(gen_mix.make_table(g, past[past.index < before], past, a), g, before)
        z = usable(gen_mix.make_table(g, own, past, a)[x.columns])
        if len(z) < 24 or z["기온"].isna().any():
            raise SystemExit(f"예측 못 함 — 최근 발전량이나 예보가 빠져 있음({day + pd.Timedelta(days=a - 1):%Y-%m-%d})")
        jobs.append((x, y, z))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        p = pd.concat(pool.map(_one, jobs))
    return p.assign(비중=gen_mix.burned(p)).round(1)


def run(store: Path, day: pd.Timestamp):
    root = store / "gen_forecast"
    path, first = root / "later" / f"{day:%Y-%m-%d}.csv", [root / f"{day:%Y-%m-%d}.csv", root / "far" / f"{day:%Y-%m-%d}.csv"]
    g = gen_mix.load_gen(store)
    if not path.exists() and all(p.exists() for p in first):
        maps, runs = spots_far.load(store, day)
        if not (runs == day - pd.Timedelta(days=1)).any():
            return print("그날의 먼 날씨 지도가 아직 없음")
        _, gfs = live.known(collected.load_demand(store), store / "forecast" / "gfs.csv")
        p = predict(g, gfs["2023":], maps, runs, day)
        path.parent.mkdir(exist_ok=True)
        p.to_csv(path, index_label="시각", encoding="utf-8")
        both = pd.concat([*(pd.read_csv(f, index_col="시각", parse_dates=True) for f in first), p])
        (store / "ask" / "gen_mix.json").write_text(json.dumps(gen_mix.sheet(both, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"두 주 뒤까지의 발전원 예측: {path.name}, 날마다의 비중 {p['비중'].groupby(p.index.normalize()).mean().round(1).tolist()}")
    s = gen_mix.score(root / "later", g, DAYS[0])
    if len(s):
        s.to_csv(root / "later_scores.csv", index=False, encoding="utf-8")


def check():
    """날씨는 한 해씩 빼고, 발전원은 석 달씩 앞선 자료로만 배워 잰다."""
    g, near = gen_mix.load_gen(), gen_mix.load_near()
    near = near[near.index >= g.index[0].normalize()].dropna(how="all").asfreq("D")
    maps, runs = spots_far.load()
    jobs, tags = [], []
    for a in DAYS:
        years = (runs + pd.Timedelta(days=a)).year
        own = pd.concat([week_far.weather(maps, runs, near, a, np.asarray(years == y), lambda d, y=y: np.asarray(d.year != y)) for y in sorted(set(years))]).sort_index()
        x = gen_mix.make_table(g, near.dropna(how="all"), near, a)
        new = usable(gen_mix.make_table(g, own, near, a)[x.columns])
        for q in pd.period_range(gen_mix.CHOSEN[0], gen_mix.KEPT[1], freq="Q"):
            if len(z := new[new.index.to_period("Q") == q]):
                jobs.append((*gen_mix.ready(x, g, q.start_time - pd.Timedelta(days=a)), z))
                tags.append((a, z))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(_one, jobs))
    gen_mix.save_scores(tags, got, gen_mix.burned(g))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--check", action="store_true", help="지난 기간으로 점수를 다시 잰다")
    args = ap.parse_args()
    if args.check:
        return check()
    run(args.store, pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize())


if __name__ == "__main__":
    main()
