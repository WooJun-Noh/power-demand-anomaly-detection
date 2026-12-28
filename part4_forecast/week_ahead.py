"""6단계: 내일부터 엿새 뒤까지 날마다의 수요를 예측한다. 매일 자정 뒤에 live.py 다음으로 돌린다.

오늘을 뺀 날은 전날 수요를 아직 모른다. 그래서 「며칠 뒤인가」마다 모델을 따로 학습시키고, 「어제」 힌트 자리에는
그때 알고 있는 마지막 날의 값을 넣는다. 자정에 오늘 치를 내는 것이 「하루 뒤」이므로 내일은 이틀 뒤, 엿새 뒤는 이레 뒤다.

날씨는 전날 15시에 시작한 예보를 이레 뒤까지 읽는다. 학습에는 하루 뒤 예보(analyst/history/gfs_20??.csv)를 쓴다.
며칠 뒤 예보로 학습시키면 빗나간 예보를 보고 배우게 되어 검증에서 오히려 나빴다(이레 뒤 3.54% 대 3.25%).

끝으로 요즘 빗나간 만큼을 고친다. 신경망이 하루 뒤를 예측해 빗나간 몫(learn/수요/)의 최근 평균을 절반만 더하거나 뺀다.
--check는 이 고치기 전의 점수를 낸다.

data 브랜치 forecast/week/ 에 남긴다.
- <만든 날>.csv: 내일부터 엿새의 시간별 예측. 한 번 만들면 고치지 않는다
- ../weather/<만든 날>.csv: 그때 본 내일부터 엿새의 날씨 예보(fetch_gfs의 칸). 기온 예상(outlook.py)이 읽는다
- scores.csv: 하루가 다 지난 예측의 채점

    python part4_forecast/week_ahead.py --store store [--date 2026-12-26]
    python part4_forecast/week_ahead.py --check later.csv    # 검증 · 시험 점수와 폭을 다시 구함, 약 7분
"""

import argparse
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import holiday_hints  # noqa: E402
import learn_ways  # noqa: E402
import live  # noqa: E402
import neural  # noqa: E402
import train  # noqa: E402
import week_top  # noqa: E402
from analyst import store as collected  # noqa: E402

DAYS = range(2, 8)


def make_table(x: pd.Series, own: pd.DataFrame, near: pd.DataFrame, ahead: int) -> pd.DataFrame:
    """ahead일 뒤를 예측하는 표. own은 예측할 날의 예보(ahead일 뒤 예보), near는 지난날의 하루 뒤 예보."""
    t = train.make_table(x, None, own, drop=False)
    day = t.index.normalize()
    on = lambda daily: daily.reindex(day).to_numpy()  # noqa: E731
    mean, temp, temp_near = x.resample("D").mean(), own.filter(like="기온_").mean(axis=1), near.filter(like="기온_").mean(axis=1)
    # 「어제」 자리에는 아는 마지막 날을 넣는다. 지난주 같은 요일은 이레 뒤를 예측할 때도 이미 안다
    t["어제 같은 시각"] = x.shift(24 * ahead)
    t["어제 공휴일"] = t["공휴일"].shift(24 * ahead)
    t["어제 평균"] = on(mean.shift(ahead))
    t["어제 평균 - 그 일주일 전"] = on(mean.shift(ahead) - mean.shift(ahead + 7))
    t["어제 예보 기온"] = on(temp_near.shift(ahead))
    t["예보 기온 - 지난주 예보"] = on(temp - temp_near.shift(7))
    t["예보 일사 - 지난주 예보"] = on(own["일사_09_15"] - near["일사_09_15"].shift(7))
    t["연중 며칠째"] = t.index.dayofyear
    return holiday_hints.add(t, x, ahead)


def fit_predict(job) -> pd.Series:
    with threadpool_limits(1):  # 여러 날을 나란히 학습시키므로 하나는 한 갈래만 쓴다
        return neural.both(*job)


def predict(x: pd.Series, gfs: pd.DataFrame, weather: dict, day: pd.Timestamp, more: float = 0.0) -> pd.DataFrame:
    """day의 자정에 본 다음 날부터 엿새의 예측. weather는 fetch_gfs.later()의 결과, more는 요즘 빗나간 비율(learn_ways.level)."""
    x = live.fill_gaps(x[:day - pd.Timedelta(hours=1)].asfreq("h"))
    jobs = []
    for a in DAYS:
        target = day + pd.Timedelta(days=a - 1)
        longer = x.reindex(pd.date_range(x.index[0], target + pd.Timedelta(hours=23), freq="h"))
        own = pd.concat([gfs[:day], pd.DataFrame(weather[a], index=[target])]).asfreq("D")
        table = make_table(longer, own, gfs.reindex(own.index), a)
        rows = table[target:]
        missing = [c for c in rows.columns if c != "수요" and rows[c].isna().any()]
        if missing:
            raise SystemExit(f"{target:%Y-%m-%d} 예측 못 함 — 빈 힌트: {', '.join(missing)}")
        jobs.append((table[:day - pd.Timedelta(hours=1)].dropna(), rows))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        out = pd.concat(pool.map(fit_predict, jobs))
    return pd.DataFrame({"모델": (out * (1 + more)).round(0).astype(int)})


def score(folder: Path, actual: pd.Series) -> pd.DataFrame:
    """24시간이 다 찬 날마다, 며칠 전에 낸 예측이 얼마나 빗나갔나."""
    rows = []
    for path in sorted(folder.glob("20*.csv")):
        week = week_top.load(path)
        for d, top in week_top.top_days(week).iterrows():
            guess = week.loc[f"{d:%Y-%m-%d}", "예측"]
            real = actual.reindex(guess.index)
            if real.isna().any():
                continue
            rows.append({"날짜": f"{d:%Y-%m-%d}", "만든 날": path.stem, "오차율(%)": round(((guess - real).abs() / real).mean() * 100, 2),
                         "최대 오차율(%)": round(abs(top["최대"] / real.max() - 1) * 100, 2), "최대가 범위 안": int(top["아래"] <= real.max() <= top["위"])})
    return pd.DataFrame(rows)


def check(path) -> None:
    """지난 며칠 뒤 예보(날짜 · 며칠 뒤 · fetch_gfs의 칸)로 검증 · 시험 점수를 내고 폭을 week_top.FILE에 쓴다."""
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    near = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D")
    later = pd.read_csv(path, index_col="날짜", parse_dates=True)
    edges, jobs, ahead = [pd.Timestamp(e) for e in neural.EDGES], [], []
    for a in DAYS:
        known = make_table(x, near, near, a).dropna()
        new = make_table(x, later[later["며칠 뒤"] == a].drop(columns="며칠 뒤").asfreq("D"), near, a).dropna()
        for start, end in zip(edges, edges[1:]):
            jobs.append((known[(known.index >= "2022-01-01") & (known.index < start)], new[(new.index >= start) & (new.index < end)]))
            ahead.append(a)
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        d = pd.concat([pd.DataFrame({"며칠 뒤": a, "예측": p, "실제": j[1]["수요"], "지난주": j[1]["지난주 같은 시각"]})
                       for a, p, j in zip(ahead, pool.map(fit_predict, jobs), jobs)])
    for c in ("예측", "지난주"):
        d[f"{c} 오차율(%)"] = (d[c] - d["실제"]).abs() / d["실제"] * 100
    top = d.groupby(["며칠 뒤", d.index.normalize().rename("날짜")])[["예측", "실제"]].max()
    top["최대 폭(%)"] = (top["실제"] / top["예측"] - 1).abs() * 100
    rate = d[["며칠 뒤", "예측 오차율(%)", "지난주 오차율(%)"]]
    test = top.index.get_level_values("날짜") >= edges[-2]
    width = top[~test].groupby("며칠 뒤")["최대 폭(%)"].quantile(0.9)
    valid = rate[rate.index < edges[-2]].groupby("며칠 뒤").mean()
    print("검증: 2024-01 ~ 2025-10\n" + valid.round(2).to_string())
    print("\n시험: 2025-11 ~ 12\n" + rate[rate.index >= edges[-2]].groupby("며칠 뒤").mean().round(2).to_string())
    inside = top["최대 폭(%)"] <= width.reindex(top.index.get_level_values("며칠 뒤")).to_numpy()
    print(f"\n시험에서 그날 최대가 범위에 든 비율 {inside[test].mean():.1%}")
    pd.DataFrame({"오차율(%)": valid["예측 오차율(%)"], "최대 폭(%)": width}).round(2).to_csv(week_top.FILE, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--check", help="지난 며칠 뒤 예보를 모은 CSV로 점수를 다시 잰다")
    args = ap.parse_args()
    if args.check:
        return check(args.check)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    folder = args.store / "forecast" / "week"
    folder.mkdir(parents=True, exist_ok=True)
    recent = collected.load_demand(args.store)
    path, seen = folder / f"{day:%Y-%m-%d}.csv", args.store / "forecast" / "weather" / f"{day:%Y-%m-%d}.csv"
    if not path.exists() or not seen.exists():
        import fetch_gfs  # 예보를 받을 때만 eccodes가 필요하다
        weather = fetch_gfs.later(day - pd.Timedelta(days=1), DAYS)
        seen.parent.mkdir(exist_ok=True)
        pd.DataFrame(weather.values(), index=[day + pd.Timedelta(days=a - 1) for a in weather]).to_csv(seen, index_label="날짜", encoding="utf-8")
    if not path.exists():
        x, gfs = live.known(recent, args.store / "forecast" / "gfs.csv")
        more = learn_ways.level(learn_ways.demand_errors(args.store / "learn" / "수요", day, x)[learn_ways.NET_LAST])
        predict(x, gfs, weather, day, more).to_csv(path, index_label="시각", encoding="utf-8-sig")
        print(f"예측함: {path.name} · 요즘 빗나간 만큼 {more:+.2%}")
    s = score(folder, recent)
    if len(s):
        s.to_csv(folder / "scores.csv", index=False, encoding="utf-8-sig")
    print(s.tail(12).to_string(index=False) if len(s) else "채점할 날이 아직 없음")


if __name__ == "__main__":
    main()
