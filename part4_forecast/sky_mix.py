"""지역별 최저 · 최고기온과 비 확률, 하루 평균기온에 다른 예보 셋을 섞는다. 앞의 둘은 spots_sky.py가, 평균기온은 spots_ahead.py가 부른다.

- 유럽: 유럽중기예보센터(ECMWF)의 공개 예보. 전날 9시(KST)에 시작한 것. CC BY 4.0이라 화면에 출처를 적는다
- 미국 평균: 미국 해양대기청이 시작값을 조금씩 바꿔 낸 31개 예보의 평균(GEFS). 전날 15시(KST)에 시작한 것
- 유럽 AI: 유럽중기예보센터가 물리식 대신 지난 날씨를 배워 내는 AI 모델(AIFS)의 공개 예보. 전날 9시(KST)에 시작한 것, 여섯 시간 간격. CC BY 4.0
기온은 예보마다 지점에 맞춰 고친 뒤 평균한다. AI 예보의 몫이 반(AI), 나머지 셋(GFS로 낸 값까지)이 똑같이 나눈 반이다. 비는 네 예보의 강수를 함께 넣어 확률과 양을 다시 맞춘다.
하루 30mm가 넘는 큰비의 확률은 여기서만 낸다(「큰비」 칸).
여기서 낸 기온과 비 확률에는 예보 지도 전체로 본 값(spots_map.py)을 반 섞는다. 큰비와 비의 양은 섞지 않는다(나빠졌다).
최저 · 최고기온이 빗나갈 수 있는 폭은 그날 네 예보가 서로 갈린 만큼과 철에 따라 넓히고 좁힌다(mix_spread.csv).
앞의 둘 가운데 하나라도 못 받으면 섞지 않고 GFS로 낸 값을 그대로 쓴다. AI 예보만 못 받으면 기온은 나머지 셋을 똑같이 평균하고, 비는 AI 예보 자리에 유럽 예보를 넣는다.

    python part4_forecast/sky_mix.py --grab 2024-03-01 2026-12-20 --out 폴더            # 지난 예보 받기(모두 50분쯤)
    python part4_forecast/sky_mix.py --tune 폴더 --real store/history                   # 고칠 값과 점수를 다시 구한다.
                                                                                        # 폴더에는 spots_sky.py --grab이 받은 것도 있어야 한다
"""

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import spots_sky as sky  # noqa: E402
from spots_ahead import GRID, LATS, LONS  # noqa: E402

TEMPS, RAIN, MM, WIDTH, SCORE, SPREAD = (HERE / f"mix_{k}.csv" for k in ("temps", "rain", "mm", "width", "score", "spread"))
GEFS = "https://noaa-gefs-pds.s3.amazonaws.com/gefs.{d:%Y%m%d}/06/atmos/pgrb2ap5/geavg.t06z.pgrb2a.0p50.f{h:03d}"
EURO = "https://storage.googleapis.com/ecmwf-open-data/{d:%Y%m%d}/00z/ifs/0p25/oper/{d:%Y%m%d}000000-{h}h-oper-fc"
SMART = "https://storage.googleapis.com/ecmwf-open-data/{d:%Y%m%d}/00z/aifs-single/0p25/oper/{d:%Y%m%d}000000-{h}h-oper-fc"
SMART_OLD = ("aifs/0p25/oper", "aifs-single/0p25/experimental/oper")  # 2025년 2월까지의 자리. 처음에는 가우스 격자였고, 앞엣것은 비의 단위가 m이다
GROUPS = {"1~3": (1, 2, 3), "4~5": (4, 5), "6~7": (6, 7)}  # 며칠 뒤. 유럽 예보는 144시간 뒤부터 6시간 간격이라 엿새 뒤부터는 따로 맞춘다
KEYS = ("최저", "최고")
AMOUNT = {"적게": .2, "많게": .8}  # 비가 온 날의 양 가운데 이 자리
HEAVY, MUCH = "큰비", 30  # 하루 mm
AI = .5  # 기온에서 AI 예보의 몫
MEAN = "평균"  # 하루 평균기온. GFS도 여기서 같은 방법으로 맞춘다


# ---------- 예보 받기 ----------

def read(message):
    """GRIB 조각 하나 → GRID 순서의 값. 0.25°와 0.5° 격자를 모두 읽는다."""
    import eccodes
    g = eccodes.codes_new_from_message(message)
    try:
        if eccodes.codes_get(g, "gridType") != "regular_ll":  # 2025년 2월까지의 AI 예보
            at, share = _near(tuple(eccodes.codes_get_array(g, k).tobytes() for k in ("latitudes", "longitudes")))
            return (eccodes.codes_get_values(g)[at] * share).sum(axis=1)
        get = lambda k: eccodes.codes_get(g, k)  # noqa: E731
        top, left, step = get("latitudeOfFirstGridPointInDegrees"), get("longitudeOfFirstGridPointInDegrees"), get("iDirectionIncrementInDegrees")
        v = eccodes.codes_get_values(g).reshape(get("Nj"), get("Ni"))
    finally:
        eccodes.codes_release(g)
    return v[np.ix_(np.round((top - LATS) / step).astype(int), np.round((LONS - left) % 360 / step).astype(int))].ravel()


@lru_cache(2)
def _near(at):
    """고르지 않은 격자에서 GRID마다 가장 가까운 네 점과 그 몫(가까울수록 크다)."""
    lat, lon = (np.frombuffer(x) for x in at)
    want = np.array([[float(x) for x in p.split("/")] for p in GRID])
    at, far = [], []
    for a, b in want:  # 한 점씩 봐야 메모리를 적게 쓴다
        d = np.hypot(lat - a, (lon - b) * np.cos(np.radians(a)))
        i = np.argpartition(d, 4)[:4]
        at.append(i)
        far.append(d[i])
    at, share = np.array(at), 1 / (np.array(far) + .01) ** 2
    return at, share / share.sum(axis=1, keepdims=True)


def gefs(run, ahead):
    """(14, 격자): 0시부터 세 시간마다의 기온 여덟, 최고, 최저, 여섯 시간마다의 강수 넷."""
    import fetch_gfs
    t, ends, fell = {}, {"TMAX": [], "TMIN": []}, {}
    for h in sky.HOURS:
        url = GEFS.format(d=run, h=h + 24 * (ahead - 1))
        lines = fetch_gfs.get(url + ".idx").decode().splitlines()

        def field(key):
            i = next(i for i, x in enumerate(lines) if key in x)
            return read(fetch_gfs.get(url, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1))
        t[h], fell[h] = field(":TMP:2 m") - 273.15, field(":APCP:")
        if h in sky.ENDS:
            for k in ends:
                ends[k].append(field(f":{k}:2 m") - 273.15)
    t = [t[h] for h in sky.HOURS[:8]]
    # 강수는 6의 배수 시각에는 지난 여섯 시간, 그 사이 시각에는 지난 세 시간의 양이다
    three = {h: fell[h] - (fell[h - 3] if h % 6 == 0 else 0) for h in sky.HOURS[1:]}
    return np.array([*t, np.max(t + ends["TMAX"], axis=0), np.min(t + ends["TMIN"], axis=0),
                     *(np.maximum(three[h - 3] + three[h], 0) for h in sky.HOURS[2::2])], "f4")


def euro(run, ahead):
    """gefs()와 같은 모양. 최고 · 최저는 세 시간마다의 기온에서 고른다."""
    import fetch_gfs
    hours = [h + 24 * (ahead - 1) for h in range(15, 40, 3)]
    there = lambda h: h <= 144 or h % 6 == 0  # noqa: E731
    got = {}
    for h in sorted({x for h in hours for x in ([h] if there(h) else [h - 3, h + 3])}):
        url = EURO.format(d=run, h=h)
        for line in fetch_gfs.get(url + ".index").decode().splitlines():
            m = json.loads(line)
            if m["param"] in ("2t", "tp"):
                got[h, m["param"]] = read(fetch_gfs.get(url + ".grib2", m["_offset"], m["_offset"] + m["_length"] - 1))
    at = lambda h, k: got[h, k] if there(h) else (got[h - 3, k] + got[h + 3, k]) / 2  # noqa: E731
    t = [at(h, "2t") - 273.15 for h in hours[:8]]
    fell = [at(h, "tp") * 1000 for h in hours[::2]]
    return np.array([*t, np.max(t, axis=0), np.min(t, axis=0), *(np.maximum(b - a, 0) for a, b in zip(fell, fell[1:]))], "f4")


def smart(run, ahead):
    """gefs()와 같은 모양. 여섯 시간마다의 값 사이는 곧게 잇는다."""
    import urllib.error
    import fetch_gfs
    first, got = 12 + 24 * (ahead - 1), {}
    for h in range(first, first + 31, 6):
        for url in (SMART, *(SMART.replace("aifs-single/0p25/oper", x) for x in SMART_OLD)):
            try:
                url, lines = url.format(d=run, h=h), fetch_gfs.get(url.format(d=run, h=h) + ".index").decode().splitlines()
                break
            except urllib.error.HTTPError as e:
                if e.code != 404 or run >= pd.Timestamp("2025-03-01"):
                    raise
        else:
            raise OSError(f"AI 예보가 없음: {run:%Y-%m-%d}")
        for m in map(json.loads, lines):
            if m["param"] in ("2t", "tp") and m.get("levtype") == "sfc":
                v = read(fetch_gfs.get(url + ".grib2", m["_offset"], m["_offset"] + m["_length"] - 1))
                got[h, m["param"]] = v * 1000 if m["param"] == "tp" and "/aifs/" in url else v
    return shape(np.array([got[h, "2t"] for h in range(first, first + 31, 6)]) - 273.15, np.array([got[h, "tp"] for h in range(first, first + 31, 6)]))


def shape(t, fell):
    """밤 9시부터 여섯 시간마다 여섯 번의 기온과 쌓인 비 → (14, 격자)."""
    at = lambda v, h: v[(h - 12) // 6] * (1 - (h - 12) % 6 / 6) + v[min((h - 12) // 6 + 1, 5)] * ((h - 12) % 6 / 6)  # noqa: E731
    t, fell = [at(t, h) for h in range(15, 37, 3)], [at(fell, h) for h in range(15, 40, 6)]
    return np.array([*t, np.max(t, axis=0), np.min(t, axis=0), *(np.maximum(b - a, 0) for a, b in zip(fell, fell[1:]))], "f4")


SOURCES = {"유럽": euro, "미국 평균": gefs, "유럽 AI": smart}
SAVED = {"유럽": "ec", "미국 평균": "ge", "유럽 AI": "ai"}  # 받아 둔 지난 예보의 파일 이름
PLAIN = "미국"  # GFS


def look(x):
    """(일, 14, 격자) → spots_sky.look()과 같은 이름의 값."""
    return {"평균": x[:, :8].mean(axis=1), "최고": x[:, 8], "최저": x[:, 9], "비": x[:, 10:]} | sky.by_hour(x[:, :8])


def download(run, names=None):
    """run일에 시작한 다른 예보들(기본은 셋 모두)의 하루 ~ 이레 뒤. 못 받으면 멈추되, AI 예보만 못 받은 날은 그것 없이 돌려준다."""
    with ThreadPoolExecutor(14) as ex:
        got, out = {k: [ex.submit(f, run, a) for a in sky.DAYS] for k, f in SOURCES.items() if k in (names or SOURCES)}, {}
        for k, v in got.items():
            try:
                out[k] = look(np.array([g.result() for g in v]))
            except Exception as e:  # 파일이 반만 올라온 날의 eccodes 오류까지
                if k != "유럽 AI":
                    raise
                print(f"AI 예보를 받지 못함: {e!r}")
    return out


def filled(more):
    """AI 예보를 못 받은 날 그 자리에 유럽 예보를 넣은 것. 비의 식은 네 예보가 다 있어야 셈할 수 있다."""
    return {k: more.get(k, more["유럽"]) for k in SOURCES}


def together(each):
    """{예보: 지점에 맞춰 고친 기온} → 섞은 값. AI 예보가 없으면 똑같이 평균한다."""
    rest = [v for k, v in each.items() if k != "유럽 AI"]
    if len(rest) == len(each):
        return sum(rest) / len(rest)
    return AI * each["유럽 AI"] + (1 - AI) * sum(rest) / len(rest)


# ---------- 섞기 ----------

def load_fit():
    width = pd.read_csv(WIDTH, index_col="지점")
    width.attrs["배"] = pd.read_csv(SCORE, index_col="며칠 뒤")[[f"{k} 폭의 배" for k in KEYS]].set_axis(KEYS, axis=1)
    width.attrs["갈림"] = pd.read_csv(SPREAD, index_col=["값", "며칠 뒤"])
    return pd.read_csv(TEMPS, index_col=["예보", "값", "며칠 뒤", "지점"]).sort_index(), pd.read_csv(RAIN, index_col=["며칠 뒤", "때"]), pd.read_csv(MM, index_col=["며칠 뒤", "값"]), width


def rain_cells():
    """비를 볼 격자. GFS로 고른 자리를 모든 예보에 함께 쓴다."""
    c = pd.read_csv(sky.TEMPS, index_col=["값", "지점"])["격자"].loc["비"]
    return {s: [int(x) for x in v.split()] for s, v in c.items()}


def one_temp(v, key, days, r):
    near = [int(c) for c in r["격자"].split()]
    return sky.at(v[key], near) + r["더할 값"] + sky.temp_hints(v, key, near, days) @ r.filter(like="재료").to_numpy(float)


def group_of(ahead):
    return next(g for g, members in GROUPS.items() if ahead in members)


def one_source(name, v, key, s, days, temps):
    """예보 하나로 본 지점 하나의 하루 ~ 이레 뒤."""
    return np.array([one_temp({k: x[[i]] for k, x in v.items()}, key, days[[i]], temps.loc[(name, key, group_of(a), s)])[0] for i, a in enumerate(sky.DAYS)])


def mean_temp(first, more, days, temps):
    """네 예보로 낸 하루 평균기온(날짜 × 지점). first는 GFS 값, more는 download()의 결과."""
    views = {PLAIN: first, **more}
    return pd.DataFrame({s: together({n: one_source(n, v, MEAN, s, days, temps) for n, v in views.items()}) for s in rain_cells()}, index=days)


def rain_hints(views, key, near, days):
    return np.concatenate([sky.rain_hints(sky.columns(v)[key], near, days) for v in views], axis=1)


def amount_hints(views, near, days):
    """양을 낼 재료. 예보마다 하루 강수의 격자 셋 평균, 둘레 아홉의 평균과 최대, 그리고 계절."""
    out = []
    for v in views:
        day = v["비"].sum(axis=1)
        wide = day[:, sky.around(near[0])]
        out += [sky.at(day, near), wide.mean(axis=1), wide.max(axis=1)]
    return np.c_[np.log1p(2 * np.array(out).T), sky.season(days)]


def spread_hints(gap, days):
    """그날의 폭을 정할 재료: 상수, 예보가 갈린 정도(표준편차, °C)의 로그, 철."""
    turn = 2 * np.pi * np.asarray(days.dayofyear) / 365.25
    return np.c_[np.ones(len(days)), np.log(np.clip(gap, 0, 4) + .2), np.cos(turn), np.sin(turn)]


def mix(plain, first, more, days, fit):
    """plain: spots_sky.predict()가 GFS로 낸 (날짜, 지점) 표, first: 그때 쓴 GFS 값, more: download()의 결과. 모두 하루 ~ 이레 뒤 순서."""
    temps, rain, mm, width = fit
    out = plain.copy()
    views = [*filled(more).values(), first]
    for s, near in rain_cells().items():
        on = pd.MultiIndex.from_product([days, [s]])
        for key in KEYS:
            each = {PLAIN: plain.loc[on, key].to_numpy()} | {n: one_source(n, v, key, s, days, temps) for n, v in more.items()}
            out.loc[on, key] = together(each)
            times = np.exp((spread_hints(np.std([*each.values()], axis=0, ddof=1), days) * width.attrs["갈림"].loc[key].reindex(sky.DAYS).to_numpy()).sum(axis=1))
            out.loc[on, key + "폭"] = width.at[s, key] * width.attrs["배"][key].reindex(sky.DAYS).to_numpy() * times
        for key in ("비", *sky.PARTS):
            w = rain.loc[[(a, key) for a in sky.DAYS]].to_numpy()
            out.loc[on, key] = 100 / (1 + np.exp(-(w[:, 0] + (rain_hints(views, key, near, days) * w[:, 1:]).sum(axis=1))))
        h = amount_hints(views, near, days)
        for key in (*AMOUNT, HEAVY):
            w = mm.loc[[(a, key) for a in sky.DAYS]].to_numpy()
            out.loc[on, key] = amount_of(key, w[:, 0] + (h * w[:, 1:]).sum(axis=1))
    return tidy(out)


def amount_of(key, z):
    """식의 값 → 큰비는 확률(%), 나머지는 양(mm)."""
    return 100 / (1 + np.exp(-z)) if key == HEAVY else np.maximum(np.expm1(z), sky.WET)


def tidy(t):
    """하루 확률은 그 안의 어느 때보다 낮지 않게, 최저는 최고보다, 적은 양은 많은 양보다 높지 않게."""
    if HEAVY in t:
        less, more = t[[*AMOUNT]].min(axis=1), t[[*AMOUNT]].max(axis=1)
        t = t.assign(적게=less, 많게=more, **{HEAVY: t[[HEAVY, "비"]].min(axis=1)})
    t["비"] = t[["비", *sky.PARTS]].max(axis=1)
    low, high = t[["최저", "최고"]].min(axis=1), t[["최저", "최고"]].max(axis=1)
    return t.assign(최저=low, 최고=high)


# ---------- 고칠 값 구하기 ----------

def grab(first, last, step, folder):
    Path(folder).mkdir(parents=True, exist_ok=True)
    runs = pd.date_range(first, last, freq=f"{step}D")
    for name, f in SOURCES.items():
        with ThreadPoolExecutor(40) as ex:
            x = np.array(list(ex.map(lambda j: f(*j), [(d, a) for d in runs for a in sky.DAYS])))
        np.savez_compressed(Path(folder) / f"{SAVED[name]}_{first}_{step}.npz", x=x.reshape(len(runs), len(sky.DAYS), 14, len(GRID)), runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))
        print(f"{name}: {len(runs)}일", flush=True)


def read_grab(folder, name):
    """→ (격자 값, 며칠 뒤, 날짜). 빈 날은 뺀다."""
    x, ahead, days = [], [], []
    for f in sorted(Path(folder).glob(f"{SAVED[name]}_*.npz")):
        z = np.load(f)
        x.append(z["x"].reshape(-1, 14, len(GRID)))
        ahead += list(sky.DAYS) * len(z["runs"])
        days += [pd.Timestamp(str(d)) + pd.Timedelta(days=a) for d in z["runs"] for a in sky.DAYS]
    x, ahead, days = np.concatenate(x), np.array(ahead), pd.DatetimeIndex(days)
    ok = ~np.isnan(x).any(axis=(1, 2))
    return look(x[ok]), ahead[ok], days[ok]


def fit_temp(job):
    """지점 하나 · 값 하나. → (한 해씩 빼고 맞혀 본 값, 모두로 구한 고칠 값)."""
    name, key, s, v, ahead, days, y = job
    seen, guess, rows = ~np.isnan(y), [], {}
    for year in [*sorted(set(days.year)), None]:
        use = seen & (days.year != year) if year else seen
        near = sky.best(y[use & (ahead <= 2), None] - v[key][use & (ahead <= 2)], days[use & (ahead <= 2)])
        h, g = sky.temp_hints(v, key, near, days), sky.at(v[key], near)
        for group, members in GROUPS.items():
            # 하루 앞의 예보도 함께 배워 자료를 늘린다. 엿새 뒤부터는 간격이 달라 유럽 예보는 그 묶음만 쓴다
            wide = members if members[0] in (1, 6) else (members[0] - 1, *members)
            on = use & np.isin(ahead, wide)
            a, w = sky.ridge(h[on], (y - g)[on], 10.0)
            if year:
                t = (days.year == year) & np.isin(ahead, members)
                guess.append(pd.Series(a + g[t] + h[t] @ w, pd.MultiIndex.from_arrays([ahead[t], days[t]])))
            else:
                rows[name, key, group, s] = {"격자": " ".join(map(str, near)), "더할 값": a} | {f"재료{i}": x for i, x in enumerate(w)}
    return name, key, s, pd.concat(guess), rows


def fit_rain(job):
    """며칠 뒤 하나 · 때 하나. → (한 해씩 빼고 맞혀 본 확률, 모두로 구한 계수)."""
    a, key, x, y, year = job
    seen, p = ~np.isnan(y), np.full(len(y), np.nan)
    for out in sorted(set(year)):
        w = sky.logistic(x[seen & (year != out)], (y[seen & (year != out)] >= sky.WET).astype(float))
        p[year == out] = 100 / (1 + np.exp(-(w[0] + x[year == out] @ w[1:])))
    return a, key, p, sky.logistic(x[seen], (y[seen] >= sky.WET).astype(float))


def quantile(x, y, q, lam=1e-3):
    """y의 q 자리를 x로 맞히는 일차식. 어긋난 쪽마다 무게를 달리해 최소제곱을 되풀이한다."""
    m, sd = x.mean(axis=0), x.std(axis=0) + 1e-9
    z, w = np.c_[np.ones(len(x)), (x - m) / sd], np.ones(len(y))
    keep = np.diag(np.r_[0, np.full(x.shape[1], lam * len(y))])
    for _ in range(60):
        b = np.linalg.solve(z.T @ (z * w[:, None]) + keep, z.T @ (w * y))
        e = y - z @ b
        w = np.where(e > 0, q, 1 - q) / np.maximum(np.abs(e), 1e-3)
    return np.r_[b[0] - (b[1:] / sd) @ m, b[1:] / sd]


def fit_amount(job):
    """며칠 뒤 하나 · 값 하나. → (한 해씩 빼고 맞혀 본 값, 모두로 구한 계수). 양은 비가 온 날만 보고, 큰비는 모든 날을 본다."""
    a, key, x, y, year = job
    use = ~np.isnan(y) if key == HEAVY else y >= sky.WET
    learn = lambda on: sky.logistic(x[on], (y[on] >= MUCH).astype(float)) if key == HEAVY else quantile(x[on], np.log1p(y[on]), AMOUNT[key])  # noqa: E731
    p = np.full(len(y), np.nan)
    for out in sorted(set(year)):
        w = learn(use & (year != out))
        p[year == out] = amount_of(key, w[0] + x[year == out] @ w[1:])
    return a, key, p, learn(use)


def fit_spread(d, key, use):
    """use인 줄로 지점마다 · 며칠 뒤마다의 폭과, 그것을 그날 몇 배로 할지의 계수(열에 아홉이 드는 자리를 맞히는 일차식)를 구한다."""
    t = d[use]
    e, a = (t[key] - t[f"실제 {key}"]).abs(), t.index.get_level_values("며칠 뒤")
    base, times = e[a == 1].groupby(level="지점").quantile(.9), e.groupby(level="며칠 뒤").quantile(.9)
    times = (times / times[1]).cummax()
    x, y, w = spread_hints(t[f"{key} 갈림"], t.index.get_level_values("날짜")), np.log(e.to_numpy() / plain_width(t, base, times) + 1e-3), {}
    for i in sky.DAYS:
        on = np.flatnonzero(a == i)
        on = on[::max(1, len(on) // 30000)]
        w[i] = quantile(x[on, 1:], y[on], .9)
    return base, times, pd.DataFrame(w, index=["밑", "갈림", "철1", "철2"]).T


def plain_width(t, base, times):
    return t.index.get_level_values("지점").map(base).to_numpy(float) * t.index.get_level_values("며칠 뒤").map(times).to_numpy(float)


def tune_spread(d, keys=KEYS):
    """d: (며칠 뒤, 지점, 날짜)마다의 예상 · 실제 · 갈림. 한 해씩 빼고 구한 폭으로 그해를 재서 찍고, 모두로 구한 (지점의 폭, 며칠 뒤마다의 배, 계수)를 돌려준다."""
    out = {}
    for key in keys:
        t = d[[key, f"실제 {key}", f"{key} 갈림"]].dropna()
        day = t.index.get_level_values("날짜")
        for year in sorted(set(day.year)):
            base, times, w = fit_spread(t, key, day.year != year)
            test = t[(day.year == year) & t.index.get_level_values("지점").isin(base.index)]
            e, days, plain = (test[key] - test[f"실제 {key}"]).abs().to_numpy(), test.index.get_level_values("날짜"), plain_width(test, base, times)
            new = plain * np.exp((spread_hints(test[f"{key} 갈림"], days) * w.loc[test.index.get_level_values("며칠 뒤")].to_numpy()).sum(axis=1))
            points = lambda x: (2 * x + 20 * np.maximum(e - x, 0)).mean()  # noqa: E731, B023
            print(f"{key} {year}년: 폭의 점수(°C, 작을수록 좋음) {points(plain):.2f} → {points(new):.2f}, 든 비율 {(e <= plain).mean():.1%} → {(e <= new).mean():.1%}, 폭의 가운데 80% ±{np.quantile(new, .1):.1f} ~ {np.quantile(new, .9):.1f}")
        out[key] = fit_spread(t, key, np.ones(len(t), bool))
    return out


def amount_score(d):
    """비가 온 날의 양과 큰비 확률의 점수를 찍는다."""
    wet, day = d[d["실제 비"] >= sky.WET], d.dropna(subset=["실제 비"])
    miss = lambda t, k, q: np.maximum(q * (t["실제 비"] - t[k]), (q - 1) * (t["실제 비"] - t[k]))  # noqa: E731
    out = {}
    for name in ("GFS ", ""):
        out[f"{name}양 점수"] = sum(miss(wet, name + k, q) for k, q in AMOUNT.items()).groupby(level=0).mean()
        out[f"{name}범위 안"] = wet["실제 비"].between(wet[name + "적게"].round(1), wet[name + "많게"].round(1)).groupby(level=0).mean()
    hit, p = (day["실제 비"] >= MUCH).astype(float), day[HEAVY] / 100
    rate = hit.groupby(level=0).mean()
    out["큰비 비율"], out["큰비 점수(늘 같은 확률보다 나은 몫)"] = rate, 1 - ((p - hit) ** 2).groupby(level=0).mean() / (rate * (1 - rate))
    print("\n비가 온 날의 양과 큰비\n" + pd.DataFrame(out).round(3).T.to_string())
    print(pd.DataFrame({"말한 확률": p, "실제": hit, "수": 1}).groupby([(day.index.get_level_values(0) > 3), pd.cut(p, [-1, .1, .2, .3, .4, .5, .6, .7, .8, 1])], observed=True).agg({"말한 확률": "mean", "실제": "mean", "수": "sum"}).round(2).to_string())


def real_mean(folder):
    """시간 자료가 다 있는 날의 하루 평균기온(날짜 × 지점 이름)."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    t = pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(folder).glob("asos_*_기온.csv.gz"))]).rename(columns=names)
    return t.resample("D").mean().where(t.resample("D").count() == 24)


def past_mean(folder, real, pool, names=tuple(SOURCES)):
    """지난 예보로 낸 하루 평균기온. 맞히는 해는 빼고 배운다 → ((며칠 뒤, 날짜) × 지점, 모두로 구한 고칠 값)."""
    each, rows = {}, {}
    for name in (PLAIN, *names):
        v, a, d = sky.read_grab(folder) if name == PLAIN else read_grab(folder, name)
        got = {}
        for *_, s, g, r in pool.map(fit_temp, [(name, MEAN, s, v, a, d, real[s].reindex(d).to_numpy()) for s in real], chunksize=4):
            got[s] = g
            rows |= r
        each[name] = pd.DataFrame(got)
    on = common(each.values())
    return together({k: e.loc[on] for k, e in each.items()}), rows


def common(tables):
    """모든 표에 있는 줄."""
    first, *rest = tables
    for t in rest:
        first = first.loc[first.index.intersection(t.index)]
    return first.index


def tune(folder, real_folder):
    real = sky.read_real(real_folder)
    first, ahead1, days1 = sky.read_grab(folder)
    plain = sky.score(first, ahead1, days1, real)  # GFS만으로 한 해씩 빼고 맞혀 본 값
    more = {k: read_grab(folder, k) for k in SOURCES}
    guess, rows = {}, {}
    with ProcessPoolExecutor() as pool:
        jobs = ((name, key, s, v, a, d, real[key][s].reindex(d).to_numpy()) for name, (v, a, d) in more.items() for key in KEYS for s in real["비"])
        for name, key, s, g, r in pool.map(fit_temp, jobs):
            guess.setdefault(key, {})[name, s] = g
            rows |= r
        out = []
        cells, rain, mm = rain_cells(), {}, {}
        place = [{(a, d): i for i, (a, d) in enumerate(zip(aa, dd))} for _, aa, dd in [*more.values(), (first, ahead1, days1)]]
        for a in sky.DAYS:
            days = pd.DatetimeIndex(sorted({d for x, d in place[0] if x == a and all((a, d) in p for p in place)}))
            days = days[days.isin(real["비"].index)]
            views = [{k: x[[p[a, d] for d in days]] for k, x in v.items()} for (v, *_), p in zip([*more.values(), (first,)], place)]
            on = pd.MultiIndex.from_product([list(cells), days], names=["지점", "날짜"])
            t = plain.loc[a].swaplevel().reindex(on).copy()
            for key in (*KEYS, "비", *AMOUNT):
                t[f"GFS {key}"] = t[key]
            for key in KEYS:
                g = pd.DataFrame(guess[key]).loc[a].reindex(days)
                each = {PLAIN: t[key].to_numpy()} | {name: g[name][list(cells)].to_numpy().T.ravel() for name in SOURCES}
                t[key], t[f"{key} 갈림"] = together(each), np.std([*each.values()], axis=0, ddof=1)
            jobs = [(a, key, np.concatenate([rain_hints(views, key, near, days) for near in cells.values()]), t[f"실제 {key}"].to_numpy(), np.tile(days.year, len(cells))) for key in ("비", *sky.PARTS)]
            for _, key, p, w in pool.map(fit_rain, jobs):
                t[key], rain[a, key] = p, w
            h = np.concatenate([amount_hints(views, near, days) for near in cells.values()])
            for _, key, p, w in pool.map(fit_amount, [(a, key, h, t["실제 비"].to_numpy(), np.tile(days.year, len(cells))) for key in (*AMOUNT, HEAVY)]):
                t[key], mm[a, key] = p, w
            out.append(pd.concat({a: t}, names=["며칠 뒤"]))
        real_day = real_mean(real_folder)
        got, more_rows = past_mean(folder, real_day, pool)
        rows |= more_rows
    import spots_map  # 예보 지도 전체로 본 값도 반 섞는다
    maps = spots_map.past(Path(real_folder).parent, ["기온", "비"])
    d = spots_map.blend(pd.concat(out), pd.DataFrame({k: maps[k].stack() for k in ("최저", "최고", *spots_map.RAIN)}).reorder_levels([0, 2, 1]))
    d = pd.concat([tidy(t) for _, t in d.groupby(level=0)])
    got = (got + maps[MEAN].reindex(got.index)[got.columns].fillna(got)) / 2
    score = sky.table(d)
    before = sky.table(d.assign(최저=d["GFS 최저"], 최고=d["GFS 최고"], 비=d["GFS 비"]))
    for k in ("최저 평균 차이", "최고 평균 차이", "맞힌 비율", "확률 점수"):
        score[f"GFS만 {k}"] = before[k]
    miss = got - real_day.reindex(got.index.get_level_values(1)).set_axis(got.index)
    wide = {a: e.abs().stack().quantile(.9) for a, e in miss.groupby(level=0)}
    whole = miss.mean(axis=1).abs().groupby(level=0)
    score["평균 평균 차이"] = miss.abs().stack().groupby(level=0).mean()
    score["평균 폭"], score["평균 폭의 배"] = wide, {a: w / wide[1] for a, w in wide.items()}
    score["전국 평균 차이"], score["전국 폭"] = whole.mean(), whole.quantile(.9)
    score.round(3).astype({"수": int}).to_csv(SCORE, encoding="utf-8")
    pd.DataFrame(rows).T.rename_axis(["예보", "값", "며칠 뒤", "지점"]).infer_objects().round(4).to_csv(TEMPS, encoding="utf-8")
    pd.DataFrame(rain).T.rename_axis(["며칠 뒤", "때"]).round(4).to_csv(RAIN, encoding="utf-8")
    pd.DataFrame(mm).T.rename_axis(["며칠 뒤", "값"]).round(4).to_csv(MM, encoding="utf-8")
    near = d.loc[1]
    pd.DataFrame({k: (near[k] - near[f"실제 {k}"]).abs().groupby(level="지점").quantile(.9) for k in KEYS} | {MEAN: miss.loc[1].abs().quantile(.9)}).rename_axis("지점").round(2).to_csv(WIDTH, encoding="utf-8")
    print(score.round(3).T.to_string())
    pd.concat({k: w for k, (*_, w) in tune_spread(d).items()}, names=["값", "며칠 뒤"]).round(4).to_csv(SPREAD, encoding="utf-8")
    amount_score(d)
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grab", nargs=2, metavar=("첫날", "마지막_날"), help="지난 예보를 받을 기간(예보를 시작한 날)")
    ap.add_argument("--step", type=int, default=1, help="며칠에 한 번 받을지")
    ap.add_argument("--out", help="--grab이 쓸 폴더, 또는 --tune이 지난날마다의 값을 남길 temps.csv.gz")
    ap.add_argument("--tune", help="--grab으로 받은 폴더")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.grab:
        grab(*args.grab, args.step, args.out)
    elif args.tune:
        d = tune(args.tune, args.real)
        if args.out:  # 지난날마다의 값(그해를 빼고 낸 것). 눈 · 바람 · 안개를 다시 맞출 때 --temps로 쓴다
            d[["최저", "최고", "비"]].round(2).to_csv(args.out, encoding="utf-8")


if __name__ == "__main__":
    main()
