"""이레 뒤부터 두 주 뒤까지의 시간마다 전력수요. 엿새 뒤까지는 week_ahead.py가 낸다. 매일 자정 뒤, 먼 날의 날씨(spots_far.py) 다음에 한 번.

- 날씨: spots_far.py가 받아 둔 전국 예보 지도로, 그날 도시들의 기온(세 시간마다)과 일사가 그맘때보다 얼마나 다를지를 배워 낸다. 먼 날일수록 그맘때 값에 가까워진다
- 수요: 요일 · 휴일 · 기온 · 지난 수요가 닮은 지난 날들을 찾아 24시간을 맞힌다(alike.py의 커널 회귀). 예측하는 날의 이레 전은 아직 모르므로 아는 마지막 같은 요일(두 주 전이나 세 주 전)을 본다
- 신경망 · 나무 모델과 섞어도 보았으나 뚜렷이 낫지 않아 닮은 날 하나만 쓴다(README)

data 브랜치 forecast/week/far/<만든 날>.csv(고치지 않음) · scores.csv에 남긴다. 질문 화면은 week_top.latest(far=True)로 엿새 뒤까지의 예측에 이어 읽는다.

    python part4_forecast/week_far.py --store store [--date 2027-01-01]
    OMP_NUM_THREADS=1 python part4_forecast/week_far.py --check     # 지난 두 해로 점수를 다시 재고 week_far.csv를 쓴다(1분쯤)
"""

import argparse
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import alike  # noqa: E402
import live  # noqa: E402
import neural  # noqa: E402
import spots_far  # noqa: E402
import train  # noqa: E402
import week_ahead  # noqa: E402
import week_top  # noqa: E402
from analyst import store as collected  # noqa: E402

DAYS = spots_far.DAYS  # 예보를 시작한 날(만든 날의 전날)에서 며칠 뒤인가
STEADY = 3  # 하루 뒤를 맞힐 때보다 우연으로 볼 몫을 이만큼 크게
SUNNY = "일사_09_15"


# ---------- 그날의 도시 날씨 ----------

def weather(x, runs, near, ahead, target, known):
    """_weather()를 AI 예보가 있는 날과 없는 날에 따로 부른다."""
    return pd.concat([_weather(*some[:2], near, ahead, some[2], known) for _, *some in spots_far.parts(x, runs, ahead, target)]).sort_index()


def _weather(x, runs, near, ahead, target, known):
    """target인 시작 날들의 ahead일 뒤 도시 날씨(near와 같은 칸). near는 하루 뒤 예보, known(날짜들) → 배워도 되는 줄."""
    y, reads = near[known(near.index)].dropna(), list(spots_far.READ)
    season = np.linalg.lstsq(spots_far.curve(y.index, 2), y.to_numpy(), rcond=None)[0]
    weights = spots_far.weights_of(x)
    z, gap = [], []
    for i, a in enumerate(reads):
        if abs(a - ahead) > spots_far.NEAR:
            continue
        days = runs + pd.Timedelta(days=a)
        k, c = known(days), spots_far.curve(days, 2)
        v = x[:, i].reshape(len(runs), -1)
        odd = (v - c @ np.linalg.lstsq(c[k], v[k], rcond=None)[0]).reshape(x[:, i].shape)
        odd = (odd / odd[k].std(axis=(0, 2), keepdims=True) * weights).reshape(len(runs), -1)
        if a == ahead:
            now, day = odd[target], days[target]
        k = k & np.asarray(days.isin(y.index))
        z.append(odd[k])
        gap.append(y.reindex(days[k]).to_numpy() - spots_far.curve(days[k], 2) @ season)
    z, gap = np.vstack(z), np.vstack(gap)
    mean, sd, mid = z.mean(axis=0), z.std(axis=0).mean(), gap.mean(axis=0)
    z, now = (z - mean) / sd, (now - mean) / sd
    out = mid + now @ np.linalg.solve(z.T @ z + spots_far.HOLD * len(z) * np.eye(z.shape[1]), z.T @ (gap - mid)) + spots_far.curve(day, 2) @ season
    return pd.DataFrame(out, day, near.columns)


# ---------- 수요 ----------

def table(x, own, near, ahead):
    """week_ahead.make_table()에서 「지난주」 자리를 아는 마지막 같은 요일로 바꾼 표."""
    back = 7 * -(-ahead // 7)
    t = week_ahead.make_table(x, own, near, ahead)
    day = t.index.normalize()
    mean, before = own.filter(like="기온_").mean(axis=1), near.filter(like="기온_").mean(axis=1)
    return t.assign(**{"지난주 같은 시각": x.shift(24 * back), "지난주 공휴일": t["공휴일"].shift(24 * back),
                       "예보 기온 - 지난주 예보": (mean - before.shift(back)).reindex(day).to_numpy(),
                       "예보 일사 - 지난주 예보": (own[SUNNY] - near[SUNNY].shift(back)).reindex(day).to_numpy()})


def fit_predict(job):
    from threadpoolctl import threadpool_limits
    past, rows = job
    with threadpool_limits(1):
        return alike.fit_predict(past, rows, STEADY)


def predict(x, near, maps, runs, day):
    """day의 자정에 본 이레 뒤 ~ 두 주 뒤의 시간마다 수요."""
    near = near[[c for c in near if re.match(r"기온_|일사_", c)]]
    x = live.fill_gaps(x[:day - pd.Timedelta(hours=1)].asfreq("h"))
    past = near[:day]  # 오늘의 하루 뒤 예보까지는 이미 손에 있다
    target, jobs = np.asarray(runs == day - pd.Timedelta(days=1)), []
    for a in DAYS:
        goal = day + pd.Timedelta(days=a - 1)
        own = pd.concat([past, weather(maps, runs, past, a, target, lambda d: np.asarray(d <= day))]).asfreq("D")
        t = table(x.reindex(pd.date_range(x.index[0], goal + pd.Timedelta(hours=23), freq="h")), own, past.reindex(own.index), a)
        rows = t[goal:]
        if empty := [c for c in t if c != "수요" and rows[c].isna().any()]:
            raise SystemExit(f"{goal:%Y-%m-%d} 예측 못 함 — 빈 힌트: {', '.join(empty)}")
        jobs.append((t[:day - pd.Timedelta(hours=1)].dropna(), rows))
    return pd.concat([fit_predict(j) for j in jobs]).round(0).astype(int).to_frame("모델")


def run(store, day):
    store = Path(store)
    folder = store / "forecast" / "week" / "far"
    path, recent = folder / f"{day:%Y-%m-%d}.csv", collected.load_demand(store)
    if not path.exists():
        maps, runs = spots_far.load(store, day)
        if not (runs == day - pd.Timedelta(days=1)).any():
            return print("그날의 먼 날씨 지도가 아직 없음")
        x, gfs = live.known(recent, store / "forecast" / "gfs.csv")
        far = predict(x, gfs, maps, runs, day)
        folder.mkdir(parents=True, exist_ok=True)
        far.to_csv(path, index_label="시각", encoding="utf-8-sig")
        print(f"예측함: {path.name}, 날마다의 최대 {far['모델'].groupby(far.index.normalize()).max().tolist()}")
    s = week_ahead.score(folder, recent)
    if len(s):
        s.to_csv(folder / "scores.csv", index=False, encoding="utf-8-sig")


# ---------- 다시 재기 ----------

def check():
    """날씨는 한 해씩 빼고, 수요는 석 달씩 앞선 자료로만 배워 잰다."""
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    near = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D")
    maps, runs = spots_far.load()
    spans = {"검증 2024-01 ~ 2025-10": neural.EDGES[:-1], "2026-01-01 ~ 08-28": ["2026-01-01", "2026-04-01", "2026-07-01", "2026-08-29"]}
    jobs, tags = [], []
    for a in DAYS:
        years = (runs + pd.Timedelta(days=a)).year
        own = pd.concat([weather(maps, runs, near, a, np.asarray(years == y), lambda d, y=y: np.asarray(d.year != y)) for y in sorted(set(years))]).sort_index().asfreq("D")
        known, new = table(x, near, near, a).dropna(), table(x, own, near, a).dropna()
        for span, edges in spans.items():
            for start, end in zip(edges, edges[1:]):
                jobs.append((known[(known.index >= "2022-01-01") & (known.index < start)], new[(new.index >= start) & (new.index < end)]))
                tags.append((span, a - 1))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(fit_predict, jobs))
    d = pd.concat([pd.DataFrame({"기간": s, "며칠 뒤": a, "예측": g, "실제": n["수요"], "같은 요일": n["지난주 같은 시각"]}) for (s, a), g, (_, n) in zip(tags, got, jobs)])
    d["오차율(%)"], d["오차(MW)"], d["지난 같은 요일이라면(MW)"] = (d["예측"] / d["실제"] - 1).abs() * 100, (d["예측"] - d["실제"]).abs(), (d["같은 요일"] - d["실제"]).abs()
    print(d.groupby(["기간", "며칠 뒤"])[["오차율(%)", "오차(MW)", "지난 같은 요일이라면(MW)"]].mean().round(2).to_string())
    top = d.groupby(["기간", "며칠 뒤", d.index.normalize().rename("날짜")])[["예측", "실제"]].max()
    miss = (top["실제"] / top["예측"] - 1).abs() * 100
    first, other = (miss.loc[s] for s in spans)
    width = first.groupby("며칠 뒤").quantile(.9)
    print(f"확인 기간에 그날 최대가 범위에 든 비율 {(other <= width.reindex(other.index.get_level_values('며칠 뒤')).to_numpy()).mean():.1%}")
    score = d[d["기간"] == list(spans)[0]].groupby("며칠 뒤")["오차율(%)"].mean()
    pd.DataFrame({"오차율(%)": score, "최대 폭(%)": width}).round(2).to_csv(week_top.FAR, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--check", action="store_true", help="지난 두 해로 점수를 다시 잰다")
    args = ap.parse_args()
    if args.check:
        return check()
    run(args.store, pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize())


if __name__ == "__main__":
    main()
