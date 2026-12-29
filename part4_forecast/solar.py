"""내일 하루 스물네 시간의 태양광 발전량(전력시장에 들어온 것, MW)을 예측해 남기고 지난 예측을 채점한다.

전날 밤에 이미 나와 있는 예보 셋의 햇빛을 전국 108곳(위도 · 경도 0.5도 간격)에서 받아 섞는다.
- 미국 GFS와 미국 GEFS(31개 예보의 평균): 전날 15시(KST)에 시작한 것
- 유럽 ECMWF(중기예보센터): 전날 9시(KST)에 시작한 것(2024-03부터 있다. CC BY 4.0이라 화면에 출처를 적는다)
어느 곳의 햇빛이 발전량과 함께 움직이는지로 태양광이 많은 곳을 자료에서 찾고(FIT), 나무 모델과 신경망이 햇빛을 발전량으로 바꾸는 법을 배운다.
설비가 해마다 늘므로 발전량은 최근 60일에 많이 나온 날의 크기로 나눠서 배운다. 실제 발전량은 그제까지만 쓴다.

    python part4_forecast/solar.py --store store [--date 2026-12-30]        # --date는 예측할 날(기본: 내일)
    python part4_forecast/solar.py --tune 폴더                              # 받아 둔 지난 예보로 FIT · WEATHER를 다시 만든다
    python part4_forecast/solar.py --check                                  # 지난날로 다시 잰다(1분)

data 브랜치의 solar_forecast/ 에 <날짜>.csv(한 번 만들면 고치지 않는다) · weather.csv(그동안 받은 예보) · scores.csv, ask/solar.json(질문 화면이 읽는 것)을 남긴다.
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT), str(HERE)]

WEATHER, FIT, WIDTH = ROOT / "analyst" / "history" / "solar_weather.csv", HERE / "solar_fit.csv", HERE / "solar_width.csv"
LATS, LONS = np.arange(33, 38.6, .5), np.arange(126, 130.1, .5)
CELLS = [(a, o) for a in LATS for o in LONS]
PARTS = [(i, j) for i in range(3) for j in range(2)]  # 남 · 가운데 · 북 × 서 · 동
SUNS = ["많은 곳", *(f"곳{i}{j}" for i, j in PARTS), "도시"]  # 도시는 GFS만 본 12개 도시 평균
SLOTS = (3, 6, 9, 12, 15, 18)  # 세 시간 묶음이 시작하는 시각
DEWS = [f"이슬점_{h:02d}" for h in range(0, 24, 3)]
COLUMNS = [f"{n}_{h:02d}" for n in SUNS for h in SLOTS] + DEWS + ["기온", "예보 수"]
SCALE = 500  # 햇빛(W/m²)을 1 안팎으로
LATEST = 2  # 예측할 날의 이틀 전까지의 발전량을 쓴다(전날 밤에 만들므로)
WAYS = ["모델", "나무", "신경망", "햇빛 비례", "최근 이레 평균"]
BASE = WAYS[3]


# ---------- 예보 ----------

def cells(message):
    """GRIB 조각 하나에서 CELLS의 값."""
    import eccodes
    g = eccodes.codes_new_from_message(message)
    try:
        get = lambda k: eccodes.codes_get(g, k)  # noqa: E731
        top, left, step = get("latitudeOfFirstGridPointInDegrees"), get("longitudeOfFirstGridPointInDegrees"), get("iDirectionIncrementInDegrees")
        v = eccodes.codes_get_values(g).reshape(get("Nj"), get("Ni"))
    finally:
        eccodes.codes_release(g)
    return v[np.ix_(np.round((top - LATS) / step).astype(int), np.round((LONS - left) % 360 / step).astype(int))].ravel()


def american(url):
    """미국 예보의 세 시간 평균 햇빛(6, 곳). 예보는 여섯 시간마다 새로 평균을 내므로 앞 세 시간 몫을 뺀다."""
    import fetch_gfs

    def field(h):
        u = url.format(h=h)
        lines = fetch_gfs.get(u + ".idx").decode().splitlines()
        i = next(i for i, x in enumerate(lines) if ":DSWRF:surface:" in x)
        return cells(fetch_gfs.get(u, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""))
    with ThreadPoolExecutor(6) as ex:
        return split(np.array(list(ex.map(field, (15, 18, 21, 24, 27, 30)))))


def split(f):
    return np.stack([f[..., 0, :], 2 * f[..., 1, :] - f[..., 0, :], f[..., 2, :], 2 * f[..., 3, :] - f[..., 2, :],
                     f[..., 4, :], 2 * f[..., 5, :] - f[..., 4, :]], -2).clip(0)


def european(url):
    """유럽 예보는 시작부터 쌓인 양(J/m²)이라 세 시간마다의 차이를 평균으로 바꾼다. 3~6시는 0으로 둔다."""
    import fetch_gfs

    def field(h):
        u = url.format(h=h)
        m = next(m for m in map(json.loads, fetch_gfs.get(u + ".index").decode().splitlines()) if m["param"] == "ssrd")
        return cells(fetch_gfs.get(u + ".grib2", m["_offset"], m["_offset"] + m["_length"] - 1))
    with ThreadPoolExecutor(6) as ex:
        return climb(np.array(list(ex.map(field, (21, 24, 27, 30, 33, 36)))))


def climb(f):
    return np.concatenate([0 * f[..., :1, :], np.diff(f, axis=-2) / 10800], -2).clip(0)


def load_fit():
    """(곳마다의 무게, 유럽 햇빛에 곱할 값 여섯)"""
    t = pd.read_csv(FIT)
    return t["무게"].to_numpy(), t["유럽 배율"].dropna().to_numpy()


def narrow(gfs, others, fit):
    """예보들(…, 6, 곳)을 섞어 SUNS × SLOTS로 줄인다. 없는 예보는 빼고 평균한다."""
    import warnings
    weight, _ = fit
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean([gfs, *others], axis=0)
    lat, lon = np.repeat(np.arange(12) // 4, 9), np.tile(np.arange(9) // 5, 12)
    return np.stack([mean @ weight, *(mean[..., (lat == i) & (lon == j)].mean(-1) / SCALE for i, j in PARTS), gfs[..., city_cells()].mean(-1) / SCALE], -2)


def city_cells():
    import fetch_gfs
    return [int(np.abs(LATS - a).argmin() * 9 + np.abs(LONS - o).argmin()) for a, o in fetch_gfs.CITIES.values()]


def one_day(day) -> dict:
    """day를 하루 앞서 본 예보 한 줄. GFS가 없으면 빈 것."""
    import eccodes

    import fetch_gfs
    import sky_mix
    import sun_hints
    run, bad = day - pd.Timedelta(days=1), (OSError, StopIteration, IndexError, ValueError, eccodes.CodesInternalError)
    fit = load_fit()
    try:
        gfs = american(fetch_gfs.URL.replace("{h:03d}", "{{h:03d}}").format(d=run))
        dew, temp = sun_hints.one_day(day), fetch_gfs.one_day(day)
        rest = [dew[c] for c in DEWS] + [np.mean([v for k, v in temp.items() if k.startswith("기온")])]
    except (*bad, KeyError) as e:
        print(f"{day:%Y-%m-%d} 예보 없음: {e!r}", file=sys.stderr)
        return {}
    others = []
    for name, get in (("미국 평균", lambda: american(sky_mix.GEFS.replace("{h:03d}", "{{h:03d}}").format(d=run))),
                      ("유럽", lambda: european(sky_mix.EURO.replace("{h}", "{{h}}").format(d=run)) * fit[1][:, None])):
        try:
            others.append(get())
        except bad as e:
            print(f"{day:%Y-%m-%d} {name} 예보 없이 만듦: {e!r}", file=sys.stderr)
    return {"날짜": f"{day:%Y-%m-%d}"} | dict(zip(COLUMNS, [*narrow(gfs, others, fit).ravel().round(3), *np.round(rest, 2), 1 + len(others)]))


def load_weather(new: Path | None = None) -> pd.DataFrame:
    files = [WEATHER] + ([new] if new is not None and Path(new).exists() else [])
    t = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in files])
    return t[~t.index.duplicated(keep="last")].sort_index().asfreq("D")


# ---------- 실제 발전량 ----------

def load_real(store: Path | None = None) -> pd.Series:
    """시각마다의 태양광(MW). 해마다의 파일 뒤에 매일 모은 것을 잇는다. 발전원의 합이 합계와 1% 넘게 다른 시간은 뺀다."""
    parts = []
    for p in sorted((ROOT / "analyst" / "history").glob("gen_20??.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        parts.append(pd.Series(d["칸"]["태양광"], pd.date_range(d["시작"], periods=len(d["칸"]["태양광"]), freq="h"), dtype=float))
    old = pd.concat(parts)
    if store is not None:
        from analyst import store as collected
        g, total = collected.load_gen(store), collected.load_gen_total(store)
        if len(g):
            g = g[g.index > old.index[-1]]
            total = total.reindex(g.index)
            old = pd.concat([old, g["태양광"].where((g.sum(axis=1) / total - 1).abs() < .01)])
    return old[~old.index.duplicated()].asfreq("h")


# ---------- 배우기 ----------

def height(index) -> np.ndarray:
    """해의 높이(사인). 전국 가운데쯤(북위 36도, 동경 127.5도)의 그 시간 가운데."""
    tilt = np.radians(23.44) * np.sin(2 * np.pi * (index.dayofyear.to_numpy() - 81) / 365.25)
    turn, lat = np.radians(15 * (index.hour.to_numpy() - 12)), np.radians(36)
    return np.clip(np.sin(lat) * np.sin(tilt) + np.cos(lat) * np.cos(tilt) * np.cos(turn), 0, None)


def lagged(s, days, where=None):
    """days일 전들의 같은 시각을 평균한다."""
    return pd.concat([s.shift(24 * d) if where is None else s.shift(24 * d).where(where.shift(24 * d).notna()) for d in days], axis=1).mean(axis=1)


def make_table(real: pd.Series, weather: pd.DataFrame, last=None) -> pd.DataFrame:
    """시각마다의 힌트와 정답. 해가 뜨는 시각만. last를 주면 그날까지 줄을 만든다."""
    index = pd.date_range(real.index[0].normalize(), (pd.Timestamp(last) if last is not None else real.index[-1].normalize()) + pd.Timedelta(hours=23), freq="h")
    y, day = real.reindex(index), index.normalize()
    row, hour = weather.index.get_indexer(day), index.hour.to_numpy()
    w, up = weather.to_numpy(float), height(index)
    mean_up = pd.Series(up).groupby(np.arange(len(index)) // 3).transform("mean").to_numpy()
    shape = np.minimum(up / np.maximum(mean_up, .02), 3)
    at = lambda c: np.where(row >= 0, w[np.maximum(row, 0), weather.columns.get_loc(c)], np.nan)  # noqa: E731
    out = {"정답": y, "시각": hour, "해": up}
    slot = np.clip(hour // 3 - 1, 0, 5)
    for n in SUNS:
        v = np.where(row >= 0, w[np.maximum(row, 0), weather.columns.get_loc(f"{n}_03") + slot], np.nan)
        out[n] = np.where((hour < 3) | (hour >= 21), 0 * v, v) * shape
    out["도시 묶음"] = np.where(shape > 0, out["도시"] / np.maximum(shape, 1e-9), 0)
    for h in (9, 12, 18):
        out[f"도시 {h}시"] = at(f"도시_{h:02d}")
    dew = weather[DEWS].set_axis(range(0, 24, 3), axis=1).reindex(columns=range(24)).interpolate(axis=1).to_numpy()
    out["이슬점"] = np.where(row >= 0, dew[np.maximum(row, 0), hour], np.nan)
    out["이슬점 하루"], out["기온"] = np.mean([at(c) for c in DEWS], axis=0), at("기온")
    t = pd.DataFrame(out, index=index)
    t["많은 곳 하루"] = t["많은 곳"].groupby(day).transform("sum")
    big = y.groupby(day).max().rolling(60, min_periods=30).quantile(.9).shift(LATEST)
    t["크기"] = big.reindex(day).to_numpy()
    month = range(LATEST, LATEST + 28)
    t["그제"], t["이레"], t["네 주"] = y.shift(24 * LATEST), lagged(y, range(LATEST, LATEST + 7)), lagged(y, month)
    for name, c in (("비례", "많은 곳"), ("도시 비례", "도시")):  # 최근 네 주에 햇빛 한 단위로 만든 양을 그날 햇빛에 곱한다
        usual = lagged(t[c], month, y)
        t[name] = np.where(usual > .01, t["네 주"] * t[c] / usual.clip(lower=.01), t["네 주"])
    return t[(t["해"] > 0) | (y > 20)]


LEFT = ["그제", "이레", "네 주", "비례", "도시 비례"]


def inputs(t):
    x = t.drop(columns=["정답", "크기", *LEFT])
    return x.join(t[LEFT].div(t["크기"], axis=0))


def predict(t: pd.DataFrame, first, end=None) -> pd.DataFrame:
    """first 앞 자료로만 배워 first부터 end 앞까지(기본 하루) 예측한다. 열: WAYS."""
    import warnings

    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    warnings.simplefilter("ignore", ConvergenceWarning)  # 정한 만큼만 배우고 멈춘다
    first = pd.Timestamp(first)
    end = pd.Timestamp(end) if end is not None else first + pd.Timedelta(days=1)
    old, new = t[t.index < first].dropna(), t[(t.index >= first) & (t.index < end)]
    new = new[new.drop(columns=["정답", "그제"]).notna().all(axis=1)]
    new = new.assign(그제=new["그제"].fillna(new["이레"]))
    if new.empty:
        return pd.DataFrame(columns=WAYS, dtype=float)
    x, xn, y = inputs(old), inputs(new), old["정답"] / old["크기"]
    tree = np.mean([HistGradientBoostingRegressor(loss="absolute_error", max_iter=250, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=40,
                                                  max_features=.5, random_state=s).fit(x, y).predict(xn) for s in range(2)], axis=0)
    sc = StandardScaler().fit(x)
    a, b = sc.transform(x).astype("float32"), np.clip(sc.transform(xn), -6, 6).astype("float32")
    net = np.mean([MLPRegressor(hidden_layer_sizes=(64, 32), alpha=.1, batch_size=256, max_iter=30, n_iter_no_change=40, random_state=s).fit(a, y.astype("float32")).predict(b)
                   for s in range(3)], axis=0)
    size = new["크기"]
    out = pd.DataFrame({"나무": np.maximum(tree, 0) * size, "신경망": np.maximum(net, 0) * size, BASE: new["비례"], "최근 이레 평균": new["이레"]}, index=new.index)
    out["모델"] = (out["나무"] + out["신경망"]) / 2
    return out[WAYS]


def by_day(guess, real):
    """날마다의 (평균 절대 오차 표, 하루 발전량이 빗나간 비율 %)"""
    g, r = guess[real.reindex(guess.index).notna()], real.reindex(guess.index).dropna()
    day = g.index.normalize()
    return g.sub(r, axis=0).abs().groupby(day).sum() / 24, (g.groupby(day).sum().div(r.groupby(day).sum(), axis=0) - 1) * 100


# ---------- 매일 ----------

def whole(guess):
    """해가 없는 시각을 0으로 채운 24시간."""
    d = guess.index[0].normalize()
    return guess.reindex(pd.date_range(d, periods=24, freq="h", name="시각")).fillna(0).round(1)


def score(out: Path, real: pd.Series) -> pd.DataFrame:
    rows = []
    for p in sorted(out.glob("20*.csv")):
        g = pd.read_csv(p, index_col="시각", parse_dates=True)
        r = real.reindex(g.index)
        r = r.where(r.notna() | (g[WAYS] > 0).any(axis=1), 0)  # 해가 없는 시각은 자료가 비어도 0이다
        if r.isna().any():
            continue
        rows.append({"날짜": p.stem, "실제": round(r.sum()), "예측": round(g["모델"].sum()), **{w: round(g[w].sub(r).abs().mean(), 1) for w in WAYS}, "만든 시각": g["만든 시각"].iloc[0]})
    return pd.DataFrame(rows)


def sheet(out: Path, real: pd.Series, scores: pd.DataFrame) -> dict:
    """질문 화면이 읽는 것. 최근 여덟 날의 예측과 채점."""
    width = pd.read_csv(WIDTH, index_col="무엇")["값"]
    days = {}
    for p in sorted(out.glob("20*.csv"))[-8:]:
        g = pd.read_csv(p, index_col="시각", parse_dates=True)
        total = g["모델"].sum()
        days[p.stem] = {"예상": [round(v) for v in g["모델"]], "하루": round(total), "아래": round(total * width["하루 아래"]), "위": round(total * width["하루 위"]),
                        "이레": round(g["최근 이레 평균"].sum()), "예보 수": int(g["예보 수"].iloc[0]), "만든 시각": g["만든 시각"].iloc[0]}
    done = scores.tail(60)
    return {"날": days, "잰 것": {k: float(width[k]) for k in width.index}, "실제 끝": f"{real.last_valid_index():%Y-%m-%d}",
            "채점": {"날 수": len(done), **({w: round(float(done[w].mean())) for w in ("모델", BASE, "최근 이레 평균")} if len(done) else {})}}


def run(store: Path, day: pd.Timestamp, now, only_score=False) -> None:
    out = store / "solar_forecast"
    out.mkdir(exist_ok=True)
    path, live, real = out / f"{day:%Y-%m-%d}.csv", out / "weather.csv", load_real(store)
    if not path.exists() and not only_score:
        weather = load_weather(live)
        if day > weather.index[-1]:
            import fetch_gfs
            fetch_gfs.main(max(weather.index[-1] + pd.Timedelta(days=1), day - pd.Timedelta(days=30)), day, live, one_day, COLUMNS)
            weather = load_weather(live)
        if day in weather.index and weather.loc[day, "예보 수"] < 3 and now < day:  # 아직 전날 밤이면 늦게 나오는 예보를 다음 회차에 다시 받는다
            print(f"{day:%Y-%m-%d} 예보가 아직 {int(weather.loc[day, '예보 수'])}개뿐이라 다음 회차에 함")
            pd.read_csv(live, index_col="날짜").drop(index=f"{day:%Y-%m-%d}", errors="ignore").to_csv(live)
            return
        guess = predict(make_table(real[real.index < day - pd.Timedelta(days=LATEST - 1)], weather, day), day)
        if guess.empty:
            print(f"{day:%Y-%m-%d} 예측 못 함: 예보나 최근 발전량이 아직 없음")
        else:
            whole(guess).assign(**{"예보 수": int(weather.loc[day, "예보 수"]), "만든 시각": f"{now:%Y-%m-%d %H:%M}"}).to_csv(path, encoding="utf-8-sig")
            print(f"예측함: {path.name} · 하루 {guess['모델'].sum():,.0f}MWh · 예보 {int(weather.loc[day, '예보 수'])}개")
    s = score(out, real)
    if len(s):
        s.to_csv(out / "scores.csv", index=False, encoding="utf-8-sig")
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "solar.json").write_text(json.dumps(sheet(out, real, s), ensure_ascii=False), encoding="utf-8")


# ---------- 다시 구하기 ----------

def raw(folder: Path, name):
    parts = [np.load(p) for p in sorted(folder.glob(f"{name}_20*.npz"))]
    x = np.concatenate([p["x"] for p in parts])
    return pd.DatetimeIndex(np.concatenate([p["days"] for p in parts])), x.reshape(len(x), 6, -1).astype(float)


def tune(folder: Path, until="2025-07-01") -> None:
    """받아 둔 지난 예보(sun = GFS, ge = GEFS, ec = ECMWF의 원래 값)로 FIT과 WEATHER를 만든다. until 뒤의 발전량은 쓰지 않는다."""
    from scipy.optimize import nnls

    import sun_hints
    import train
    days, gfs = raw(folder, "sun")
    gfs, others = split(gfs), []
    for name, turn in (("ge", split), ("ec", climb)):
        d, x = raw(folder, name)
        at = d.get_indexer(days)
        others.append(np.where((at >= 0)[:, None, None], turn(x)[np.maximum(at, 0)], np.nan))
    have = ~np.isnan(others[1]).any((1, 2))
    ratio = gfs[have][:200].mean((0, 2)) / np.maximum(others[1][have][:200].mean((0, 2)), .1)
    ratio[0] = 1
    others[1] = others[1] * ratio[None, :, None]
    mean = np.nanmean([gfs, *others], axis=0)
    real = load_real()
    index, up = real.index, height(real.index)
    big = real.groupby(index.normalize()).max().rolling(60, min_periods=30).quantile(.9).shift(LATEST).reindex(index.normalize()).to_numpy()
    row, slot = days.get_indexer(index.normalize()), index.hour.to_numpy() // 3 - 1
    shape = np.minimum(up / np.maximum(pd.Series(up).groupby(np.arange(len(up)) // 3).transform("mean").to_numpy(), .02), 3)
    use = (index < until) & real.notna().to_numpy() & ~np.isnan(big) & (up > .05) & (row >= 0) & (slot >= 0) & (slot < 6)
    x = mean[row[use], slot[use]] * shape[use, None] / SCALE
    keep = np.eye(x.shape[1]) * .3 * np.sqrt(use.sum() * .02)  # 비슷하게 움직이는 곳끼리 무게가 한쪽으로 쏠리지 않게 누른다
    weight = nnls(np.vstack([x, keep]), np.r_[(real.to_numpy() / big)[use], np.zeros(x.shape[1])])[0] / SCALE
    pd.DataFrame({"위도": [a for a, _ in CELLS], "경도": [o for _, o in CELLS], "무게": weight.round(8), "유럽 배율": pd.Series(ratio.round(4)).reindex(range(len(CELLS)))}).to_csv(FIT, index=False)
    sun = narrow(gfs, others, load_fit()).reshape(len(days), -1).round(3)
    temp = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).filter(like="기온_").mean(axis=1)
    t = pd.DataFrame(sun, days.rename("날짜"), COLUMNS[:48]).join(sun_hints.load()[DEWS]).assign(기온=temp.round(2), **{"예보 수": 2 + have})
    t.dropna().to_csv(WEATHER)


def _job(job):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return predict(*job)


def check() -> None:
    """두 달마다 그 앞 자료로만 다시 배워 잰다. 범위(WIDTH)는 고르는 기간으로 정하고 뒤 기간에서 맞는지 본다."""
    real = load_real()
    t = make_table(real, load_weather())
    edges = pd.date_range("2024-07-01", "2027-01-01", freq="2MS")
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        guess = pd.concat(ex.map(_job, [(t, a, b) for a, b in zip(edges, edges[1:])]))
    wide = {}
    for name, a, b in (("고르는 기간", "2024-07-01", "2025-06-30"), ("확인 기간", "2025-07-01", "2026-12-31")):
        g = guess[a:b]
        miss, share = by_day(g, real)
        ratio = 1 / (1 + share["모델"] / 100)
        if not wide:
            wide = {"하루 아래": ratio.quantile(.05), "하루 위": ratio.quantile(.95)}
        inside = ratio.between(wide["하루 아래"], wide["하루 위"]).mean() * 100
        print(f"\n{name} {len(miss)}일 · 실제 평균 {real.reindex(g.index).dropna().sum() / 24 / len(miss):,.0f}MW")
        print(miss.mean().round(1).to_string(), "\n하루 발전량이 빗나간 비율(%)", share.abs().mean().round(1).to_dict(), f"· 범위 안 {inside:.1f}%")
    d = (miss[BASE] - miss["모델"]).to_numpy()
    import train
    print(f"{BASE}보다 줄어든 오차 {d.mean():.0f}MW, 95% 범위", [round(float(v)) for v in train.gain_range(d)])
    wide |= {"날 수": len(miss), "오차": round(miss["모델"].mean()), "비례 오차": round(miss[BASE].mean()), "이레 오차": round(miss["최근 이레 평균"].mean()),
             "하루 빗나감": round(share["모델"].abs().mean(), 1), "이레 빗나감": round(share["최근 이레 평균"].abs().mean(), 1)}
    pd.Series(wide, name="값").rename_axis("무엇").round(4).to_csv(WIDTH)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 내일, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점만")
    ap.add_argument("--tune", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.tune:
        tune(a.tune)
    if a.check:
        check()
    if a.store:
        now = pd.Timestamp.now("Asia/Seoul").tz_localize(None)
        run(a.store, pd.Timestamp(a.date) if a.date else now.normalize() + pd.Timedelta(days=1), now, a.score)


if __name__ == "__main__":
    main()
