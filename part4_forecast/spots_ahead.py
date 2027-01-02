"""오늘부터 엿새 뒤까지 기상청 지점 97곳의 하루 평균기온 예상. 매일 저녁(evening.py, 늦으면 자정 뒤)에 돌려 data 브랜치 forecast/spots/<만든 날>.csv에 남긴다.

전날 15시(KST)에 시작한 미국 해양대기청 예보(GFS)에서 한국 둘레의 기온만 잘라 받는다. 격자가 0.5도(약 50km)라 산이나 바닷가의 지점과는
늘 얼마씩 어긋난다. 그래서 지점마다 2025년에 가장 비슷하게 움직인 격자 셋을 골라 평균하고, 달마다 어긋난 만큼을 더해 고친다(spots_fix.csv).
첫 화면과 질문 기능도 latest()를 쓰므로 학습 도구와 eccodes는 필요할 때만 불러온다.

    python part4_forecast/spots_ahead.py --store store [--date 2026-12-27]
    python part4_forecast/spots_ahead.py --tune ASOS_2025_일자료.csv    # 고칠 값과 폭을 다시 구함. 예보 약 2GB를 받는다
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import evening  # noqa: E402

FIX, WIDTH = HERE / "spots_fix.csv", HERE / "spots_width.csv"
NAMES = HERE.parent / "analyst" / "sources" / "asos_stations.csv"
LATS, LONS = np.arange(38.5, 32.9, -.5), np.arange(124.5, 131.1, .5)
GRID = [f"{a:.1f}/{o:.1f}" for a in LATS for o in LONS]
MONTHS = [f"{m}월" for m in range(1, 13)]
DAYS = range(1, 8)
PICK = 3  # 다섯 묶음으로 나눠 잰 평균 차이가 격자 하나 0.85°C, 셋 0.81°C


def box(run, hour):
    """run일 06 UTC 예보의 hour시간 뒤 기온(°C)을 GRID 순서로."""
    import eccodes
    import fetch_gfs
    url = fetch_gfs.URL.format(d=run, h=hour)
    lines = fetch_gfs.get(url + ".idx").decode().splitlines()
    i = next(i for i, x in enumerate(lines) if ":TMP:2 m above ground:" in x)
    end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""
    g = eccodes.codes_new_from_message(fetch_gfs.get(url, int(lines[i].split(":")[1]), end))
    try:
        v = eccodes.codes_get_values(g).reshape(361, 720)  # 북위 90도에서 남쪽으로, 경도 0도에서 동쪽으로
    finally:
        eccodes.codes_release(g)
    return v[np.ix_(((90 - LATS) * 2).astype(int), (LONS * 2).astype(int))].ravel() - 273.15


def forecast(jobs, workers=16):
    """[(예보를 시작한 날, 며칠 뒤), …] → (며칠 뒤, 날짜)마다 격자별 하루 평균기온(3시간마다의 값 여덟 개). 하나라도 못 받으면 멈춘다."""
    each = [(run, a, h) for run, a in jobs for h in range(0, 24, 3)]
    with ThreadPoolExecutor(workers) as ex:
        got = np.array(list(ex.map(lambda j: box(j[0], 9 + 24 * (j[1] - 1) + j[2]), each)))
    at = pd.MultiIndex.from_tuples([(a, run + pd.Timedelta(days=a)) for run, a in jobs], names=["며칠 뒤", "날짜"])
    return pd.DataFrame(got.reshape(len(jobs), 8, -1).mean(axis=1), index=at, columns=GRID)


def fixed(grid, fix):
    """격자별 기온(날짜 색인) → 지점별 기온."""
    return pd.DataFrame({s: grid[r["격자"].split()].mean(axis=1) + r[MONTHS].astype(float).to_numpy()[grid.index.month - 1] for s, r in fix.iterrows()}, index=grid.index)


def is_mixed(root, day):
    """day에 낸 예상이 다른 예보를 섞은 것인가. main()이 ways.csv에 남긴 방법으로 안다."""
    path = Path(root) / "forecast" / "spots" / "ways.csv"
    return path.exists() and pd.read_csv(path, index_col="날짜")["방법"].get(day, "").startswith(("세 예보", "예보 지도", "AI 예보"))


def latest(root):
    """(날짜 × 지점의 기온, 같은 모양의 폭). 폭은 2025년에 열에 아홉이 들어온 차이. 받아 둔 예보가 없으면 빈 표 둘."""
    files = sorted((Path(root) / "forecast" / "spots").glob("20*.csv"))
    if not files:
        return pd.DataFrame(), pd.DataFrame()
    both = evening.join(files, lambda f: pd.concat(_read(root, f), axis=1, keys=("기온", "폭")))
    return both["기온"], both["폭"]


def _read(root, file):
    t = pd.read_csv(file, index_col="날짜", parse_dates=True)
    ahead = (t.index - pd.Timestamp(file.stem)).days + 1
    times = pd.read_csv(WIDTH, index_col="며칠 뒤")["하루 뒤의 몇 배"].reindex(ahead).to_numpy()
    base = pd.read_csv(FIX, index_col="지점")["폭"].reindex(t.columns).to_numpy()
    if is_mixed(root, file.stem):
        times = pd.read_csv(HERE / "mix_score.csv", index_col="며칠 뒤")["평균 폭의 배"].reindex(ahead).to_numpy()
        base = pd.read_csv(HERE / "mix_width.csv", index_col="지점")["평균"].reindex(t.columns).to_numpy()
    return t, pd.DataFrame(np.outer(times, base).round(1), index=t.index, columns=t.columns)


def fit(grid, real):
    """지점마다 격자 셋과 달마다 더할 값."""
    rows, month = {}, lambda e: e.groupby(e.index.month)
    for s in real:
        e = (-grid).add(real[s], axis=0)
        near = (e - month(e).transform("mean")).abs().mean().nsmallest(PICK).index
        rows[s] = {"격자": " ".join(near)} | dict(zip(MONTHS, month(e[near].mean(axis=1)).mean().round(2)))
    return pd.DataFrame(rows).T.rename_axis("지점")


def tune(path):
    """2025년 하루 뒤 예보와 실측으로 고칠 값을 구한다. 폭은 다섯에 하나씩 뺀 주로 잰다(뺀 주의 값은 고를 때 보지 않는다)."""
    t = pd.read_csv(path, encoding="cp949")
    names = pd.read_csv(NAMES).set_index("stnId")["stnNm"]
    real = t.assign(날짜=pd.to_datetime(t["일시"])).pivot(index="날짜", columns="지점", values="평균기온(°C)").rename(columns=names)
    day = pd.Timedelta(days=1)
    jobs = [(d - day, 1) for d in real.index] + [(d, a) for d in pd.date_range("2025-01-03", "2025-12-24", freq="7D") for a in DAYS if a > 1]
    grid = forecast(jobs, 40)
    near, group = grid.loc[1], lambda days: np.asarray((days - real.index[0]).days // 7 % 5)
    gaps = {a: [] for a in DAYS}
    for k in range(5):
        fix = fit(near[group(near.index) != k], real[group(real.index) != k])
        for a in DAYS:
            g = grid.loc[a]
            g = g[(group(g.index) == k) & g.index.isin(real.index)]
            gaps[a].append((fixed(g, fix) - real.reindex(g.index)).abs())
    gaps = {a: pd.concat(v) for a, v in gaps.items()}
    fit(near, real).assign(폭=gaps[1].quantile(.9).round(2)).to_csv(FIX, encoding="utf-8")
    out = pd.DataFrame({a: {"평균 차이": v.stack().mean(), "폭": v.stack().quantile(.9), "날 수": len(v)} for a, v in gaps.items()}).T
    out["하루 뒤의 몇 배"] = (out["폭"] / out.at[1, "폭"]).cummax()
    out.rename_axis("며칠 뒤").round(2).astype({"날 수": int}).to_csv(WIDTH, encoding="utf-8")
    print(out.round(2))


def actual(store):
    """(날짜, 지점 이름) → 하루 평균기온. 매일 모은 값이 먼저고, 없는 날은 뒤늦게 받아 둔 시간 자료(history/)의 최근 두 해로 채운다."""
    sys.path.insert(0, str(HERE.parent))
    from analyst import store as collected
    t = collected.load_spots(store)["기온"].dropna()
    names = pd.read_csv(NAMES, dtype=str).set_index("stnId")["stnNm"]
    t = t.set_axis(pd.MultiIndex.from_arrays([t.index.get_level_values(0), t.index.get_level_values(1).map(names)]))
    files = sorted((Path(store) / "history").glob("asos_*_기온.csv.gz"))[-2:]
    if not files:
        return t
    hours = pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in files]).rename(columns=names)
    old = hours.resample("D").mean().where(hours.resample("D").count() == 24).stack()
    return pd.concat([t, old[~old.index.isin(t.index)]]).sort_index()


def with_maps(t, store, day, first, more):
    """예보 지도 전체로 본 하루 평균기온(spots_map.py)을 반 섞은 것(날짜 × 지점)."""
    import spots_map
    spots_map.keep(store, day, first, more)
    got = spots_map.forecast(store, day, ["기온"])[spots_map.MEAN].unstack()[list(t)]
    return (t + got.reindex(t.index).fillna(t)) / 2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--tune", help="2025년 지점별 일자료 CSV로 고칠 값을 다시 구한다")
    args = ap.parse_args()
    if args.tune:
        return tune(args.tune)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    path = args.store / "forecast" / "spots" / f"{day:%Y-%m-%d}.csv"
    if path.exists():
        return print(f"이미 있음: {path.name}")
    grid = forecast([(day - pd.Timedelta(days=1), a) for a in DAYS]).droplevel(0)
    import learn
    import learn_ways
    ways, real = args.store / "learn" / "기온", actual(args.store)
    learn_ways.begin_temp(ways)
    way = learn.turn(ways, real, 50, day, learn_ways.TEMP_FIRST)
    made = {"그대로": fixed(grid, pd.read_csv(FIX, index_col="지점"))}
    try:  # 다른 예보들을 섞은 것. 못 받은 날은 섞지 않은 방법들만 남긴다
        import sky_mix
        import spots_sky
        run = day - pd.Timedelta(days=1)
        first = spots_sky.look(spots_sky.download([(run, a) for a in DAYS]))
        more = sky_mix.download(run)
        mean = lambda views: sky_mix.mean_temp(first, views, grid.index, fit)[list(made["그대로"])]  # noqa: E731
        fit = sky_mix.load_fit()[0]
        made[learn_ways.MIXED] = mean({k: v for k, v in more.items() if k != "유럽 AI"})
        made[learn_ways.SMART] = with_maps(mean(more), args.store, day, first, more)
    except (OSError, StopIteration, KeyError, ValueError) as e:
        print(f"다른 예보를 섞지 못함: {e!r}")
    if learn_ways.TEMP_BASE.get(way, way) not in made:  # 못 만든 방법 대신 한 단계 앞의 것
        for new, old in ((learn_ways.SMART, learn_ways.MIXED), (learn_ways.MIXED, "그대로")):
            if learn_ways.TEMP_BASE.get(way, way) == new and new not in made:
                way = old if way == new else next(w for w, b in learn_ways.TEMP_BASE.items() if b == old)
    for w, base in learn_ways.TEMP_BASE.items():
        if base in made:
            made[w] = learn_ways.temp(made[base], w, learn_ways.temp_shift(ways, day, real, base))
    pd.DataFrame({w: made[w].iloc[0] for w in learn_ways.TEMP if w in made}).round(2).to_csv(ways / path.name, index_label="지점", encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    made[way].round(1).to_csv(path, index_label="날짜", encoding="utf-8")
    log = path.with_name("ways.csv")
    old = pd.read_csv(log, index_col="날짜")["방법"].to_dict() if log.exists() else {}
    pd.Series(old | {path.stem: way}, name="방법").to_csv(log, index_label="날짜", encoding="utf-8")
    print(f"지점별 기온 예상: {path.name} · {way}")


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    main()
