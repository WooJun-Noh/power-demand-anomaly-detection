"""오늘부터 엿새 뒤까지 기상청 지점 97곳의 최저 · 최고기온과 비 · 눈이 올 확률. 매일 저녁(evening.py, 늦으면 자정 뒤)에 돌려 data 브랜치 forecast/sky/<만든 날>.csv에 남긴다.

전날 15시(KST)에 시작한 미국 해양대기청 예보(GFS)에서 한국 둘레의 기온 · 최고 · 최저 · 강수만 잘라 받는다(spots_ahead.py와 같은 예보).
- 기온: 지점마다 가장 비슷하게 움직인 격자 셋의 평균에, 계절과 그날의 예보(평균 · 최저 · 최고기온, 강수)로 구한 고칠 값을 더한다(sky_temps.csv).
- 비: 지점 둘레 격자의 예보 강수로 「하루 0.1mm 이상 올」 확률을 낸다. 며칠 뒤인가와 하루의 어느 때인가마다 따로 맞춘 로지스틱 회귀다(sky_rain.csv).
- 양: 예보 강수가 그만했던 날들 가운데 실제로 비가 온 날의 양 20~80% 자리(sky_mm.csv).
2026-12-30부터는 다른 예보 둘을 더 섞는다(sky_mix.py). 못 받은 날에는 여기서 낸 값을 그대로 남긴다.
질문 화면도 latest()가 내는 값을 쓰므로 eccodes는 예보를 받을 때만 불러온다.

    python part4_forecast/spots_sky.py --store store [--date 2026-12-28]
    python part4_forecast/spots_sky.py --grab 2025 2026 --out 폴더       # 지난 예보 받기(한 해 15분쯤)
    python part4_forecast/spots_sky.py --tune 폴더 --real store/history  # 고칠 값을 다시 구하고 점수를 낸다. 실측은 asos_history.py가 받아 둔 것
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
from spots_ahead import GRID, LATS, LONS, NAMES  # noqa: E402

TEMPS, RAIN, MM, WIDTH = HERE / "sky_temps.csv", HERE / "sky_rain.csv", HERE / "sky_mm.csv", HERE / "sky_width.csv"
HOURS = list(range(9, 34, 3))  # 06 UTC에서 9시간 뒤가 다음 날 0시(KST)
ENDS = [18, 24, 30, 33]  # 최고 · 최저기온을 읽는 시각
DAYS = range(1, 8)
PARTS = ["새벽", "오전", "오후", "밤"]  # 0시부터 여섯 시간씩
COLUMNS = ["최저", "최고", "최저폭", "최고폭", "비", *PARTS, "적게", "많게"]
WET = .1  # mm
CLOCK, MORNING = [f"{h}시" for h in range(0, 24, 3)], "아침"  # 하루 안의 기온(day_temps.py). 아침은 3~9시의 최저


# ---------- 예보 받기 ----------

def cells(run, ahead, hour):
    """run일 06 UTC 예보로 본 ahead일 뒤의 [기온, 최고, 최저(°C), 그때까지 쌓인 강수(mm)]를 GRID 순서로. hour는 HOURS의 하나.
    최고 · 최저는 그 시각까지의 여섯 시간(33시는 세 시간) 것이라, 전날이 섞이는 앞쪽(9 · 12시)과 겹치는 시각은 받지 않는다."""
    import eccodes
    import fetch_gfs
    url = fetch_gfs.URL.format(d=run, h=hour + 24 * (ahead - 1))
    want = {3: ":APCP:surface:0-"} | ({0: ":TMP:2 m above ground:"} if hour < 33 else {})
    want |= {1: ":TMAX:2 m above ground:", 2: ":TMIN:2 m above ground:"} if hour in ENDS else {}
    lines = fetch_gfs.get(url + ".idx").decode().splitlines()
    out = np.full((4, len(GRID)), np.nan, "f4")
    for k, key in want.items():
        i = max(i for i, x in enumerate(lines) if key in x)
        end = int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""
        g = eccodes.codes_new_from_message(fetch_gfs.get(url, int(lines[i].split(":")[1]), end))
        try:
            v = eccodes.codes_get_values(g).reshape(361, 720)[np.ix_(((90 - LATS) * 2).astype(int), (LONS * 2).astype(int))].ravel()
        finally:
            eccodes.codes_release(g)
        out[k] = v if k == 3 else v - 273.15
    return out


def download(jobs, workers=16):
    """[(예보를 시작한 날, 며칠 뒤), …] → (일, 시각 9개, 4, 격자). 하나라도 못 받으면 멈춘다."""
    each = [(run, a, h) for run, a in jobs for h in HOURS]
    with ThreadPoolExecutor(workers) as ex:
        return np.array(list(ex.map(lambda j: cells(*j), each))).reshape(len(jobs), len(HOURS), 4, len(GRID))


def by_hour(t):
    """세 시간마다의 기온(일, 8, 격자) → 시각마다와 아침 최저."""
    return {k: t[:, i] for i, k in enumerate(CLOCK)} | {MORNING: t[:, 1:4].min(axis=1)}


def look(x):
    """download()의 결과 → 격자별 하루 평균 · 최고 · 최저기온, 시각마다의 기온(일, 격자)과 여섯 시간마다의 강수(일, 넷, 격자)."""
    t, at = x[:, :8, 0], [HOURS.index(h) for h in ENDS]
    return {"평균": t.mean(axis=1), "최고": np.maximum(t.max(axis=1), x[:, at, 1].max(axis=1)), "최저": np.minimum(t.min(axis=1), x[:, at, 2].min(axis=1)),
            "비": np.maximum(np.diff(x[:, ::2, 3], axis=1), 0), "비 세 시간": np.maximum(np.diff(x[:, :, 3], axis=1), 0)} | by_hour(t)


# ---------- 지점에 맞추기 ----------

def season(days):
    w = days.dayofyear.to_numpy() / 365.25 * 2 * np.pi
    return np.c_[np.sin(w), np.cos(w)]


def at(grid, cells_):
    return grid[:, cells_].mean(axis=1)


def temp_hints(v, key, near, days):
    """고칠 값을 구할 재료. 격자 셋의 예보 자신과 계절, 그날의 강수 · 평균 · 최저 · 최고기온."""
    s, g = season(days), at(v[key], near)
    twice = np.c_[2 * s[:, 0] * s[:, 1], s[:, 1] ** 2 - s[:, 0] ** 2]
    return np.c_[s, twice, g, g[:, None] * s, np.log1p(at(v["비"].sum(axis=1), near)), at(v["평균"], near), at(v["최저" if key == "최고" else "최고"], near)]


def around(c):
    """격자 하나와 그 둘레 여덟."""
    i, j = divmod(c, len(LONS))
    return [a * len(LONS) + b for a in range(max(0, i - 1), min(len(LATS), i + 2)) for b in range(max(0, j - 1), min(len(LONS), j + 2))]


def rain_hints(mm, near, days):
    """mm는 (일, 격자)의 예보 강수."""
    s, wide = season(days), mm[:, around(near[0])]
    a, w = np.log1p(mm[:, near] * 2).mean(axis=1), np.log1p(wide * 2)
    return np.c_[a, w.mean(axis=1), w.max(axis=1), (wide > .3).mean(axis=1), (wide > 1).mean(axis=1), a > .2, s, a[:, None] * s]


def columns(v):
    """하루와 네 때의 예보 강수."""
    return {"비": v["비"].sum(axis=1)} | {k: v["비"][:, i] for i, k in enumerate(PARTS)}


def predict(v, ahead, days, fit):
    """look()의 결과 → (날짜, 지점) × COLUMNS. ahead · days는 줄마다 며칠 뒤인지와 그날."""
    temps, rain, mm = fit
    ahead, out = np.asarray(ahead), {}
    for s in temps.index.get_level_values(1).unique():
        t = {}
        for key in ("최저", "최고"):
            r = temps.loc[(key, s)]
            near = [int(c) for c in r["격자"].split()]
            t[key] = at(v[key], near) + r["더할 값"] + temp_hints(v, key, near, days) @ r.filter(like="재료").to_numpy(float)
            t[key + "폭"] = r["폭"] * np.array([temps.attrs["배"][key][a] for a in ahead])
        near = [int(c) for c in temps.at[("비", s), "격자"].split()]
        for key, x in columns(v).items():
            w = rain.loc[[(a, key) for a in ahead]].to_numpy()
            t[key] = 100 / (1 + np.exp(-(w[:, 0] + (rain_hints(x, near, days) * w[:, 1:]).sum(axis=1))))
        amount = at(v["비"].sum(axis=1), near)
        for key in ("적게", "많게"):
            t[key] = np.empty(len(ahead))
            for a in np.unique(ahead):
                t[key][ahead == a] = np.interp(np.log1p(amount[ahead == a]), np.log1p(mm.loc[a].index), mm.loc[a, key])
        t["비"] = np.maximum(t["비"], np.max([t[k] for k in PARTS], axis=0))  # 하루 확률이 그 안의 어느 때보다 낮을 수는 없다
        t["최저"], t["최고"] = np.minimum(t["최저"], t["최고"]), np.maximum(t["최저"], t["최고"])
        out[s] = pd.DataFrame(t, index=days)
    return pd.concat(out, names=["지점", "날짜"]).swaplevel().sort_index()[COLUMNS]


def load_fit():
    t = pd.read_csv(TEMPS, index_col=["값", "지점"])
    w = pd.read_csv(WIDTH, index_col="며칠 뒤")
    t.attrs["배"] = {k: w[f"{k} 폭의 배"].to_dict() for k in ("최저", "최고")}
    return t, pd.read_csv(RAIN, index_col=["며칠 뒤", "때"]), pd.read_csv(MM, index_col=["며칠 뒤", "예보(mm)"])


def latest(root):
    """가장 최근에 받은 (날짜, 지점) × COLUMNS. 없으면 빈 표. 같은 날 낸 눈이 쌓일 확률(snow_ahead.py)이 있으면 「쌓임」 칸과, 쌓인다면 몇 cm일지의 「얕게」 「깊게」 칸으로 붙인다."""
    files = sorted((Path(root) / "forecast" / "sky").glob("20*.csv"))
    if not files:
        return pd.DataFrame()

    def read(f):
        t, snow = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]), Path(root) / "forecast" / "snow" / f.name
        return t.join(pd.read_csv(snow, index_col=["날짜", "지점"], parse_dates=["날짜"])) if snow.exists() else t
    return evening.join(files, read)


# ---------- 고칠 값 구하기 ----------

def read_real(folder):
    """asos_history.py가 받아 둔 시간 자료 → 하루의 최저 · 최고기온과 하루 · 네 때의 강수(날짜 × 지점 이름). 하루 24시간이 다 있는 날만."""
    names = pd.read_csv(NAMES, dtype=str).set_index("stnId")["stnNm"]
    t, r = (pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(folder).glob(f"asos_*_{k}.csv.gz"))]).rename(columns=names) for k in ("기온", "강수"))
    whole = t.resample("D").count() == 24
    r = r.fillna(0)
    out = {"최저": t.resample("D").min(), "최고": t.resample("D").max(), "비": r.resample("D").sum()}
    for i, k in enumerate(PARTS):
        out[k] = r[r.index.hour // 6 == i].resample("D").sum()
    return {k: x.where(whole) for k, x in out.items()}


def best(e, days):
    """달마다의 평균을 뺀 차이가 가장 작은 격자 셋."""
    e = pd.DataFrame(e).groupby(np.asarray(days.month)).transform(lambda c: c - c.mean())
    return e.abs().mean().nsmallest(3).index.tolist()


def ridge(x, y, lam):
    m, sd = x.mean(axis=0), x.std(axis=0) + 1e-9
    z = (x - m) / sd
    w = np.linalg.solve(z.T @ z + lam * np.eye(x.shape[1]), z.T @ (y - y.mean())) / sd
    return y.mean() - m @ w, w


def logistic(x, y, lam=30.0):
    m, sd = x.mean(axis=0), x.std(axis=0) + 1e-9
    z, w = np.c_[np.ones(len(x)), (x - m) / sd], np.zeros(x.shape[1] + 1)
    keep = np.r_[0, np.full(x.shape[1], lam)]
    for _ in range(15):
        p = 1 / (1 + np.exp(-z @ w))
        w -= np.linalg.solve((z * (p * (1 - p))[:, None]).T @ z + np.diag(keep + 1e-6), z.T @ (p - y) + keep * w)
    return np.r_[w[0] - (w[1:] / sd) @ m, w[1:] / sd]


STEPS = [0, .2, .5, 1, 2, 4, 7, 12, 20, 35, 60]  # 예보 강수(mm)를 나눈 자리


def fit(v, ahead, days, real, use):
    """use인 줄만으로 고칠 값을 구한다. 폭은 여기서 정하지 않는다(score가 빼 둔 해로 잰다)."""
    first, rows, near = use & (ahead == 1), {}, {}
    day = v["비"].sum(axis=1)
    wet = np.log1p(day * 2)
    for s in real["비"]:
        for key in ("최저", "최고"):
            y = real[key][s].reindex(days).to_numpy()
            ok = first & ~np.isnan(y)
            c = best(y[ok, None] - v[key][ok], days[ok])
            a, w = ridge(temp_hints(v, key, c, days)[ok], (y - at(v[key], c))[ok], 3.0)
            rows[key, s] = {"격자": " ".join(map(str, c)), "더할 값": a} | {f"재료{i}": x for i, x in enumerate(w)}
        y = real["비"][s].reindex(days).to_numpy()
        ok = first & ~np.isnan(y)
        near[s] = np.argsort(-pd.DataFrame(wet[ok]).corrwith(pd.Series(np.log1p(y[ok] * 2))).fillna(-1).to_numpy())[:3].tolist()
        rows["비", s] = {"격자": " ".join(map(str, near[s]))}
    temps = pd.DataFrame(rows).T.rename_axis(["값", "지점"])
    rain, mm = {}, {}
    for a in DAYS:
        i = np.flatnonzero(use & (ahead == a))
        for key, x in columns(v).items():
            y = np.concatenate([real[key][s].reindex(days[i]).to_numpy() for s in near])
            h = np.concatenate([rain_hints(x[i], near[s], days[i]) for s in near])
            ok = ~np.isnan(y)
            rain[a, key] = logistic(h[ok], (y[ok] >= WET).astype(float))
            if key == "비":
                got = np.concatenate([at(x[i], near[s]) for s in near])
                for lo, hi in zip(STEPS, STEPS[1:] + [np.inf]):
                    q = y[(got >= lo) & (got < hi) & (y >= WET)]
                    mm[a, lo] = np.quantile(q, [.2, .8]) if len(q) >= 30 else [np.nan] * 2
    mm = pd.DataFrame(mm, index=["적게", "많게"]).T.rename_axis(["며칠 뒤", "예보(mm)"])
    mm = mm.groupby(level=0, group_keys=False).apply(lambda t: t.ffill().cummax())
    return temps.infer_objects(), pd.DataFrame(rain).T.rename_axis(["며칠 뒤", "때"]), mm


def read_grab(folder):
    """--grab이 남긴 파일들 → (격자 값, 며칠 뒤, 날짜)."""
    x, ahead, days = [], [], []
    for f in sorted([*Path(folder).glob("near_*.npz"), *Path(folder).glob("far_*.npz")]):
        z = np.load(f)
        for i, a in enumerate(z["leads"]):
            x.append(z["x"][:, i])
            ahead += [int(a)] * len(z["runs"])
            days += [pd.Timestamp(str(d)) + pd.Timedelta(days=int(a)) for d in z["runs"]]
    return look(np.concatenate(x)), np.array(ahead), pd.DatetimeIndex(days)


def grab(years, folder):
    """해마다 하루 뒤 예보는 날마다, 이틀~이레 뒤 예보도 그해 1월 1일에 시작한 것부터 날마다(2024년은 이틀에 한 번만 받아 맞췄다)."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    for y in years:
        last = min(pd.Timestamp(f"{y}-12-31"), pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize() - pd.Timedelta(days=2))
        for name, runs, leads in (("near", pd.date_range(f"{y - 1}-12-31", last - pd.Timedelta(days=1)), [1]),
                                  ("far", pd.date_range(f"{y}-01-01", last - pd.Timedelta(days=7)), list(DAYS)[1:])):
            x = download([(d, a) for d in runs for a in leads], 40)
            np.savez_compressed(Path(folder) / f"{name}_{y}.npz", x=x.reshape(len(runs), len(leads), *x.shape[1:]), runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str), leads=leads)
            print(f"{y}년 {name}: {len(runs)}일", flush=True)


def score(v, ahead, days, real):
    """한 해씩 빼고 구한 값으로 그해를 맞혀 본다 → (며칠 뒤, 날짜, 지점)마다의 예상과 실제."""
    out = []
    for y in sorted(set(days.year)):
        test = np.asarray(days.year == y)
        got = fit(v, ahead, days, real, ~test)
        got[0]["폭"], got[0].attrs["배"] = 1.0, {k: dict.fromkeys(DAYS, 1.0) for k in ("최저", "최고")}
        for a in DAYS:
            i = test & (ahead == a)
            p = predict({k: x[i] for k, x in v.items()}, ahead[i], days[i], got)
            for k, t in real.items():
                p[f"실제 {k}"] = t.stack().rename_axis(["날짜", "지점"]).reindex(p.index)
            out.append(pd.concat({a: p}, names=["며칠 뒤"]))
    return pd.concat(out)


def table(d):
    """며칠 뒤마다의 점수."""
    rows = {}
    for a, t in d.groupby(level=0):
        r = rows[a] = {}
        for k in ("최저", "최고"):
            e = (t[k] - t[f"실제 {k}"]).abs().dropna()
            r |= {f"{k} 평균 차이": e.mean(), f"{k} 폭": e.quantile(.9)}
        t = t.dropna(subset=["실제 비"])
        y, p = t["실제 비"] >= WET, t["비"] / 100
        r |= {"비 온 비율": y.mean(), "맞힌 비율": ((p >= .5) == y).mean(), "온다 했을 때 온 비율": y[p >= .5].mean(), "안 온다 했을 때 안 온 비율": 1 - y[p < .5].mean(),
              "확률 점수": ((p - y) ** 2).mean(), "늘 같은 확률을 말할 때의 점수": y.mean() * (1 - y.mean()), "수": len(t)}
    out = pd.DataFrame(rows).T.rename_axis("며칠 뒤")
    for k in ("최저", "최고"):
        out[f"{k} 폭의 배"] = (out[f"{k} 폭"] / out.at[1, f"{k} 폭"]).cummax()
    return out


def tune(folder, real_folder):
    v, ahead, days = read_grab(folder)
    real = read_real(real_folder)
    d = score(v, ahead, days, real)
    out = table(d)
    out.round(3).astype({"수": int}).to_csv(WIDTH, encoding="utf-8")
    temps, rain, mm = fit(v, ahead, days, real, np.ones(len(days), bool))
    near = d.loc[1]
    for k in ("최저", "최고"):
        e = (near[k] - near[f"실제 {k}"]).abs().groupby(level="지점").quantile(.9)
        temps.loc[k, "폭"] = e.reindex(temps.loc[k].index).to_numpy()
    temps.round(4).to_csv(TEMPS, encoding="utf-8")
    rain.round(4).to_csv(RAIN, encoding="utf-8")
    mm.round(1).to_csv(MM, encoding="utf-8")
    print(out.round(3).T.to_string())
    y, p = d["실제 비"] >= WET, d["비"]
    ok = d["실제 비"].notna()
    print("\n확률을 이렇게 말했을 때 실제로 온 비율")
    print(y[ok].groupby([(p[ok] // 10 * 10).astype(int).rename("말한 확률(%)"), d[ok].index.get_level_values(0)]).mean().unstack().round(2).to_string())
    return d


def with_maps(t, store, day, first, more):
    """기온과 비 확률에 예보 지도 전체로 본 값(spots_map.py)을 반 섞는다. 배울 자료가 없으면 그대로 둔다."""
    import sky_mix
    import spots_map
    try:
        spots_map.keep(store, day, first, more)
        t = sky_mix.tidy(spots_map.blend(t, spots_map.forecast(store, day, ["기온", "비", "비시각"])))
    except (OSError, ValueError, KeyError) as e:
        print(f"예보 지도로 보지 못함: {e!r}")
        return t
    hours = [*CLOCK, MORNING]
    print("예보 지도에서 닮은 날도 찾아 섞음")
    return t.assign(**t[hours].clip(t["최저"], t["최고"], axis=0))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--grab", nargs="+", type=int, help="지난 예보를 받을 해")
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--tune", help="--grab으로 받은 폴더. 고칠 값과 점수를 다시 구한다")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.grab:
        return grab(args.grab, args.out)
    if args.tune:
        tune(args.tune, args.real)
        return
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    path = args.store / "forecast" / "sky" / f"{day:%Y-%m-%d}.csv"
    old = pd.read_csv(path, index_col=["날짜", "지점"], parse_dates=["날짜"]) if path.exists() else None
    if old is not None and MORNING in old:
        return print(f"이미 있음: {path.name}")
    run = day - pd.Timedelta(days=1)
    first, days = look(download([(run, a) for a in DAYS])), pd.DatetimeIndex([run + pd.Timedelta(days=a) for a in DAYS])
    t = predict(first, list(DAYS), days, load_fit())
    try:  # 다른 예보들을 섞는다. 못 받은 날은 이 예보만으로 낸 값을 쓴다
        import sky_mix
        import day_temps
        import rain_hours
        more = sky_mix.download(run)
        t = day_temps.add(sky_mix.mix(t, first, more, days, sky_mix.load_fit()), first, more, days)
        print("섞은 다른 예보: " + " · ".join(more))
        t = rain_hours.tidy(with_maps(rain_hours.add(t, first, more, days), args.store, day, first, more))
    except (OSError, StopIteration, KeyError) as e:
        print(f"다른 예보를 섞지 못함: {e!r}")
    if old is not None:  # 앞서 낸 값은 고치지 않고, 하루 안의 기온이 빠졌던 날이면 그 칸만 더한다
        if MORNING not in t:
            return print(f"이미 있음(하루 안의 기온은 아직 없음): {path.name}")
        t = old.join(t[[*CLOCK, MORNING]].clip(old["최저"], old["최고"], axis=0))
    path.parent.mkdir(parents=True, exist_ok=True)
    t.round({k: 0 if k in ("비", "큰비", *PARTS) or k.startswith("비 ") else 1 for k in t}).to_csv(path, encoding="utf-8")
    print(f"비와 최저 · 최고기온 예상: {path.name}")


if __name__ == "__main__":
    main()
