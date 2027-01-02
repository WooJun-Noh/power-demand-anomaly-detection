"""지점 97곳의 이레 뒤 ~ 두 주 뒤 하루 평균 · 최저 · 최고기온과 비 올 확률. 엿새 뒤까지는 spots_sky.py가 낸다. 매일 자정 뒤 한 번.

이렇게 먼 날은 예보를 그대로 믿으면 그맘때 평균보다도 나빠진다. 그래서 예보가 그맘때의 예보와 얼마나 다른지만 보고, 지난 날들에 그만큼 달랐을 때
지점의 기온이 실제로 얼마나 달랐는지를 배운다(능선 회귀). 멀어질수록 저절로 그맘때 값에 가까워진다.

- 미국 평균(GEFS): 전날 15시(KST)에 시작한 31개 예보의 평균. 전국 36칸의 하루 평균기온 · 일교차 · 강수
- 유럽 평균: 유럽중기예보센터의 51개 예보 평균 가운데 공개하는 것. 전날 9시에 시작한 850hPa(땅에서 1.5km쯤 위) 기온
- 유럽의 AI 날씨 모델(AIFS): 전날 9시에 시작한 것의 기온과 강수. 열흘 뒤까지만 본다(그 뒤로는 나아지지 않았다). 못 받은 날은 이것 없이 배워서 낸다
- 정답과 그맘때 값: 기상청 ASOS 시간자료(2024년부터). 그맘때 값은 사인 곡선 둘(비는 하나)로 맞춘 한 해의 모양
- 비 올 확률은 열흘 뒤까지만 낸다. 그 뒤는 그맘때 비가 오는 비율과 거의 다르지 않았다(README)

지난 지도는 far_maps.npz와 far_ai.npz(AI 모델)에, 날마다 받은 것은 data 브랜치 forecast/maps/far_<만든 날>.npz에 있다. 배울 날이 저절로 늘어난다.
forecast/far/<만든 날>.csv(고치지 않음) · forecast/far_scores.csv · ask/far.json(질문 화면이 읽음)에 남긴다.

    python part4_forecast/spots_far.py --store store [--date 2027-01-01]
    python part4_forecast/spots_far.py --store store --score               # 어제 실제 값이 들어온 뒤 채점
    python part4_forecast/spots_far.py --grab 2024-03-01 2026-12-29 --out 폴더   # 지난 예보 받기(30분쯤)
    python part4_forecast/spots_far.py --tune 폴더 --real store/history         # 지난 지도와 far_score.csv를 다시 만든다(3분쯤)
"""

import argparse
import json
import sys
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import sky_mix  # noqa: E402
import spots_map as maps  # noqa: E402

FILE, FILE_AI, SCORE = HERE / "far_maps.npz", HERE / "far_ai.npz", HERE / "far_score.csv"
WIDTH = HERE / "far_width.csv"  # 평균 · 최저 · 최고기온의 폭이 지점과 철마다 몇 배인지
INSIDE = .8  # 폭은 열에 여덟이 드는 만큼
EURO = "https://storage.googleapis.com/ecmwf-open-data/{d:%Y%m%d}/00z/ifs/0p25/enfo/{d:%Y%m%d}000000-{h}h-enfo-ep"
READ = range(7, 16)  # 예보를 시작한 날에서 며칠 뒤를 읽나. 앞뒤 이틀의 예보도 함께 배우므로 내는 날보다 넓게 읽는다
DAYS = range(8, 16)  # 만든 날로 치면 이레 뒤 ~ 두 주 뒤
RAINY = 10  # 비 확률은 만든 날에서 이만큼 뒤까지
WARM, RAIN = [maps.MEAN, "최저", "최고"], "비"
KEYS = [*WARM, RAIN]
FIELDS = {"평균": (1., 1.), "폭": (.5, .5), "강수": (.5, 1.5), "윗공기": (1.5, 1.5)}  # 기온과 비를 배울 때 저마다의 무게. 2024 · 2025년으로 골랐다
SMART = {"AI 평균": (1.5, 1.), "AI 폭": (.5, .5), "AI 강수": (.5, 1.5)}  # 지도에서 FIELDS 뒤에 붙는 칸. 못 받은 날은 비어 있다
SMART_LAST = 11  # 예보를 시작한 날에서 이만큼 뒤까지만 AI 예보를 본다(만든 날에서 열흘)
SCALE = np.array([10, 10, 100, 10])[:, None]  # 정수로 담을 때 곱하는 값
SCALE_AI = SCALE[:3]
NEAR, HOLD = 2, 1.  # 앞뒤 며칠의 예보를 함께 배우나, 계수를 누르는 세기


# ---------- 예보 받기 ----------

def gefs(run, ahead):
    """전국 36칸의 하루 평균기온 · 일교차 · 강수. 240시간 뒤부터 예보가 여섯 시간 간격이라, 전날 21시부터 여섯 시간씩 넷으로 하루를 본다."""
    import fetch_gfs
    got = []
    for h in (12, 18, 24, 30):
        url = sky_mix.GEFS.format(d=run, h=h + 24 * (ahead - 1))
        lines = fetch_gfs.get(url + ".idx").decode().splitlines()

        def field(key):
            i = next(i for i, x in enumerate(lines) if key in x)
            return sky_mix.read(fetch_gfs.get(url, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1))[maps.CELLS]
        got.append([field(f":{k}:2 m") - 273.15 for k in ("TMP", "TMAX", "TMIN")] + [field(":APCP:")])
    return day_of(np.array(got))


def day_of(x):
    """(시각 넷, 기온 · 최고 · 최저 · 강수, 격자) → (평균 · 폭 · 강수, 격자)."""
    t = x[:, 0]
    return np.array([t.mean(axis=0), np.maximum(x[:, 1], t).max(axis=0) - np.minimum(x[:, 2], t).min(axis=0), np.log1p(x[:, 3].sum(axis=0))])


def euro_index(run):
    import fetch_gfs
    out = {}
    for h in (240, 360):
        for line in fetch_gfs.get(EURO.format(d=run, h=h) + ".index").decode().splitlines():
            m = json.loads(line)
            if (m["type"], m["param"], m.get("levelist")) == ("em", "t", "850"):
                out[int(m["step"])] = h, m["_offset"], m["_length"]
    return out


def euro(run, ahead, index):
    """850hPa 기온. 그날 9시와 21시의 평균(맨 끝 날은 9시만 있다)."""
    import fetch_gfs
    at = [index[s] for s in (24 * ahead, 24 * ahead + 12) if s in index]
    return np.mean([sky_mix.read(fetch_gfs.get(EURO.format(d=run, h=h) + ".grib2", a, a + n - 1))[maps.CELLS] for h, a, n in at], axis=0) - 273.15


def smart(run, workers=16):
    """AI 모델 → (며칠 뒤, 기온 · 일교차 · 강수, 격자 36). 시각은 gefs()와 같고, 맨 끝 날은 밤 9시 것이 없어 셋으로 본다."""
    import fetch_gfs

    def one(job):
        h, name = job
        old = tuple(sky_mix.SMART.replace("aifs-single/0p25/oper", x) for x in sky_mix.SMART_OLD) if run < pd.Timestamp("2025-03-01") else ()
        for i, url in enumerate((sky_mix.SMART, *old)):
            url = url.format(d=run, h=h)
            try:
                lines = fetch_gfs.get(url + ".index").decode().splitlines()
                break
            except urllib.error.HTTPError as e:
                if e.code != 404 or i == len(old):
                    raise
        m = next(m for m in map(json.loads, lines) if m["param"] == name and m.get("levtype") == "sfc")
        v = sky_mix.read(fetch_gfs.get(url + ".grib2", m["_offset"], m["_offset"] + m["_length"] - 1))[maps.CELLS]
        return v * 1000 if name == "tp" and "/aifs/" in url else v
    first = [12 + 24 * (a - 1) for a in READ]
    with ThreadPoolExecutor(workers) as ex:
        t = list(ex.map(one, [(h + k, "2t") for h in first for k in (0, 6, 12, 18) if h + k <= 360]))
        fell = list(ex.map(one, [(h, "tp") for h in first]))
    return days_of(np.array(t) - 273.15, np.array(fell))


def days_of(t, fell):
    """여섯 시간마다의 기온(끝의 하나가 없음)과 하루마다 쌓인 비 → (며칠 뒤, 세 칸, 격자). 맨 끝 날의 비는 앞날 것을 쓴다(비는 그렇게 먼 날까지 내지 않는다)."""
    t = [t[i:i + 4] for i in range(0, len(t), 4)]
    rain = np.maximum(np.diff(fell, axis=0), 0)
    return np.stack([[v.mean(axis=0) for v in t], [v.max(axis=0) - v.min(axis=0) for v in t], np.log1p(np.vstack([rain, rain[-1:]]))], axis=1)


def try_smart(run):
    """못 받았으면 None."""
    try:
        return smart(run)
    except Exception as e:  # 파일이 반만 올라온 날의 eccodes 오류까지
        print(f"먼 날의 AI 예보를 받지 못함: {run:%Y-%m-%d} {e!r}")


def download(runs, workers=16):
    """→ (시작한 날, 며칠 뒤, 네 칸, 격자 36). 하나라도 못 받으면 멈춘다."""
    with ThreadPoolExecutor(workers) as ex:
        index = list(ex.map(euro_index, runs))
        a = [ex.submit(gefs, r, d) for r in runs for d in READ]
        b = [ex.submit(euro, r, d, i) for r, i in zip(runs, index) for d in READ]
        x = np.array([np.vstack([p.result(), q.result()[None]]) for p, q in zip(a, b)])
    return x.reshape(len(runs), len(READ), len(FIELDS), -1)


# ---------- 배우고 맞히기 ----------

def curve(days, waves):
    w = 2 * np.pi * np.asarray(days.dayofyear) / 365.25
    return np.stack([np.ones(len(days)), *(f(k * w) for k in range(1, waves + 1) for f in (np.sin, np.cos))], axis=1)


def usual(actual, key, use, days):
    """그맘때 값. use는 actual의 줄 가운데 배워도 되는 것."""
    y, waves = actual[key][use].dropna(how="all"), 1 if key == RAIN else 2
    v = y.to_numpy(float)
    return curve(days, waves) @ np.linalg.lstsq(curve(y.index, waves), np.where(np.isnan(v), np.nanmean(v, axis=0), v), rcond=None)[0]


def parts(x, runs, ahead, target):
    """AI 예보가 있는 날과 없는 날을 나눈다 → (target 가운데 자리, 지도, 시작한 날, target). 있는 날은 AI 예보가 있는 날들로만, 없는 날은 나머지 칸으로 모든 날에서 배운다."""
    plain, near = len(FIELDS), [i for i, a in enumerate(READ) if abs(a - ahead) <= NEAR]
    has = ~np.isnan(x[:, near, plain:]).any(axis=(1, 2, 3)) if x.shape[2] > plain and ahead <= SMART_LAST else np.zeros(len(x), bool)
    if (target & has).any():
        yield has[target], x[has], runs[has], target[has]
    if (target & ~has).any():
        yield ~has[target], x[:, :, :plain], runs, target & ~has


def weights_of(x, rain=False):
    """칸마다의 무게(열 하나)."""
    return np.array([w[rain] for w in [*FIELDS.values(), *SMART.values()][:x.shape[2]]])[:, None]


def guess(x, runs, actual, ahead, target, known, use):
    """_guess()를 AI 예보가 있는 날과 없는 날에 따로 부른다."""
    out = {}
    for at, *some in parts(x, runs, ahead, target):
        for k, v in _guess(*some[:2], actual, ahead, some[2], known, use).items():
            for whole, part in zip(out.setdefault(k, tuple(np.empty((target.sum(), len(maps.SPOTS))) for _ in range(2))), v):
                whole[at] = part
    return out


def _guess(x, runs, actual, ahead, target, known, use):
    """target인 시작 날들의 ahead일 뒤 → {칸: (그맘때와 다른 만큼, 그맘때 값)}. known(날짜들) → 배워도 되는 줄, use는 actual에서 배워도 되는 줄."""
    out, near = {}, [i for i, a in enumerate(READ) if abs(a - ahead) <= NEAR]
    here = list(READ).index(ahead)
    odd = {}
    for i in near:
        days = runs + pd.Timedelta(days=READ[i])
        c, k = curve(days, 2), known(days)
        r = x[:, i] - np.tensordot(c, np.linalg.lstsq(c[k], x[k, i].reshape(k.sum(), -1), rcond=None)[0].reshape(c.shape[1], *x.shape[2:]), 1)
        odd[i] = days, k, r / r[k].std(axis=(0, 2), keepdims=True)
    for key in KEYS:
        weights = weights_of(x, key == RAIN)

        def view(i):
            v = (odd[i][2] * weights).reshape(len(runs), -1)
            return np.hstack([v, 3 * curve(odd[i][0], 1)[:, 1:]]) if key == RAIN else v
        z, y = [], []
        for i in near:
            days, k, _ = odd[i]
            k = k & np.asarray(days.isin(actual[key].dropna(how="all").index))
            gap = actual[key].reindex(days[k])[maps.SPOTS].to_numpy(float) - usual(actual, key, use, days[k])
            z.append(view(i)[k])
            y.append(np.where(np.isnan(gap), 0, gap))
        z, y, q = np.vstack(z), np.vstack(y), view(here)[target]
        mean, sd, mid = z.mean(axis=0), z.std(axis=0).mean(), y.mean(axis=0)
        z, q = (z - mean) / sd, (q - mean) / sd
        gap = mid + q @ np.linalg.solve(z.T @ z + HOLD * len(z) * np.eye(z.shape[1]), z.T @ (y - mid))
        out[key] = gap, usual(actual, key, use, (runs + pd.Timedelta(days=ahead))[target])
    return out


def load(store=None, day=None):
    """→ (시작한 날, 며칠 뒤, FIELDS와 SMART, 격자 36), 시작한 날들. AI 예보가 없는 날의 SMART 칸은 비어 있다."""
    z, s = np.load(FILE), np.load(FILE_AI)
    x, runs = [z["x"]], list(z["runs"])
    ai = dict(zip(s["runs"], s["x"]))
    for f in sorted((Path(store) / "forecast" / "maps").glob("far_20*.npz")) if store else []:
        made = pd.Timestamp(f.stem[4:])
        if made <= day and (r := f"{made - pd.Timedelta(days=1):%Y-%m-%d}") not in runs:
            z = np.load(f)
            x.append(z["x"][None])
            runs.append(r)
            if "ai" in z:
                ai[r] = z["ai"]
    none = np.full((len(READ), len(SMART), len(maps.CELLS)), np.nan)
    return np.concatenate([np.concatenate(x) / SCALE, np.stack([ai[r] / SCALE_AI if r in ai else none for r in runs])], axis=2), pd.DatetimeIndex([str(r) for r in runs])


def pack(x, scale=SCALE):
    return np.round(x * scale).astype("i2")


def forecast(store, day, x, actual, ai=None):
    """x는 download([day - 1일])[0], ai는 try_smart(day - 1일) → (날짜, 지점) × 평균 · 최저 · 최고 · 비 · 그맘때 · 그맘때 비."""
    path = Path(store) / "forecast" / "maps" / f"far_{day:%Y-%m-%d}.npz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, x=pack(x), **({} if ai is None else {"ai": pack(ai, SCALE_AI)}))
    past, runs = load(store, day)
    out = []
    for a in DAYS:
        got = guess(past, runs, actual, a, np.asarray(runs == day - pd.Timedelta(days=1)), lambda d: np.asarray(d < day), np.asarray(actual[maps.MEAN].index < day))
        t = {k: np.sum(v, axis=0)[0] for k, v in got.items()} | {"그맘때": got[maps.MEAN][1][0], "그맘때 비": got[RAIN][1][0]}
        out.append(pd.DataFrame(t, index=pd.MultiIndex.from_product([[day + pd.Timedelta(days=a - 1)], maps.SPOTS], names=["날짜", "지점"])))
    return tidy(pd.concat(out), day)


def tidy(t, day):
    ends = t[WARM]
    late = np.asarray(t.index.get_level_values(0) > day + pd.Timedelta(days=RAINY))
    rain = {k: (t[k].clip(0.01, .99) * 100) for k in (RAIN, "그맘때 비")}
    return t.assign(최저=ends.min(axis=1), 최고=ends.max(axis=1), **{RAIN: rain[RAIN].mask(late), "그맘때 비": rain["그맘때 비"]})


# ---------- 빗나갈 폭 ----------

def fit_width(e):
    """e(날짜 · 며칠 뒤 · 지점 · 차이) → 지점마다 밑 · 철1 · 철2. 폭은 며칠 뒤마다의 한 폭 × exp(밑 + 철1·cos + 철2·sin)."""
    each = e["차이"] / e["며칠 뒤"].map(e.groupby("며칠 뒤")["차이"].quantile(INSIDE))
    place = each.groupby(e["지점"]).quantile(INSIDE)
    some = slice(None, None, max(1, len(e) // 60000))
    a, *w = sky_mix.quantile(curve(pd.DatetimeIndex(e["날짜"]), 1)[some, 1:], np.log(each / e["지점"].map(place) + 1e-3).to_numpy()[some], INSIDE)
    return pd.DataFrame({"밑": np.log(place) + a, "철1": w[0], "철2": w[1]}).rename_axis("지점")


def widths(days, one, fit):
    """날마다의 한 폭(one) → 날짜 × 지점."""
    return pd.DataFrame(np.asarray(one, float)[:, None] * np.exp(fit["밑"].to_numpy() + curve(days, 1)[:, 1:] @ fit[["철1", "철2"]].to_numpy().T), days, fit.index)


def keep_width(e):
    """한 해씩 빼고 구한 폭으로 그해를 재서 찍고, 모두로 구한 것을 돌려준다."""
    for year in sorted(set(e["해"])):
        on = e["해"] == year
        t, one = e[on], e[~on].groupby("며칠 뒤")["차이"].quantile(INSIDE)
        flat, fit = t["며칠 뒤"].map(one).to_numpy(), fit_width(e[~on]).reindex(t["지점"])
        new = flat * np.exp(fit["밑"].to_numpy() + (curve(pd.DatetimeIndex(t["날짜"]), 1)[:, 1:] * fit[["철1", "철2"]].to_numpy()).sum(axis=1))
        v = t["차이"].to_numpy()
        print(f"{e['값'].iloc[0]}기온 {year}년: 폭의 점수 " + " → ".join(f"{(w + 5 * np.maximum(v - w, 0)).mean():.2f}(든 비율 {(v <= w).mean():.1%})" for w in (flat, new)))
    return fit_width(e).round(4)


# ---------- 채점 ----------

def score(store, actual):
    """지난 예상을 실제와 견준다. 며칠 뒤 · 값마다 하루 한 줄. 비는 확률의 빗나간 정도(브라이어 점수)."""
    rows = []
    for f in sorted((Path(store) / "forecast" / "far").glob("20*.csv")):
        p, made = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            t = t.droplevel(0)
            for k in KEYS:
                real = actual[k].loc[d] if d in actual[k].index else pd.Series(dtype=float)
                pair = (t[k] - real, t["그맘때"] - real) if k == maps.MEAN else ((t[k] / 100 - real) ** 2, (t["그맘때 비"] / 100 - real) ** 2) if k == RAIN else (t[k] - real, None)
                e = pair[0].abs().dropna()
                if len(e) > 50:
                    rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": k, "평균 차이": round(e.mean(), 3), "그맘때 값이라면": None if pair[1] is None else round(pair[1].abs().mean(), 3), "지점 수": len(e)})
    return pd.DataFrame(rows)


# ---------- 매일 ----------

def sheet(t, day):
    """질문 화면이 읽는 것."""
    days, s = t.index.get_level_values(0).unique(), pd.read_csv(SCORE, index_col=["값", "며칠 뒤"])
    fit = pd.read_csv(WIDTH, index_col=["값", "지점"])
    table = lambda k, n: [[None if pd.isna(v) else round(float(v), n) if n else round(float(v)) for v in row] for row in t[k].unstack()[maps.SPOTS].to_numpy()]  # noqa: E731
    wide = lambda k: widths(days, s.loc[k, "폭"].reindex((days - day).days), fit.loc[k].reindex(maps.SPOTS)).round(1).to_numpy().tolist()  # noqa: E731
    return {"만든 날": f"{day:%Y-%m-%d}", "지점": maps.SPOTS, "날": [f"{d:%Y-%m-%d}" for d in days],
            "값": {k: table(k, 0 if "비" in k else 1) for k in t}, "폭": {k: s.loc[k, "폭"].round(1).tolist() for k in WARM},
            "그날 폭": wide(maps.MEAN), "끝의 폭": {k: wide(k) for k in ("최저", "최고")},  # 둘로 나눈 것은 예전 화면도 읽게 하려는 것이다
            "준 만큼": {k: s.loc[k, "준 만큼"].tolist() for k in KEYS}}


def run(store, day, only_score=False):
    store = Path(store)
    path = store / "forecast" / "far" / f"{day:%Y-%m-%d}.csv"
    actual = maps.real(store, day)
    if only_score or path.exists():
        s = score(store, actual)
        if len(s):
            s.to_csv(store / "forecast" / "far_scores.csv", index=False, encoding="utf-8")
        return print(f"먼 날씨 채점 {len(s)}줄")
    first = day - pd.Timedelta(days=1)
    ai = try_smart(first)
    t = forecast(store, day, download([first])[0], actual, ai)
    path.parent.mkdir(parents=True, exist_ok=True)
    t = t.round({k: 0 if "비" in k else 1 for k in t})
    t.to_csv(path, encoding="utf-8")
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "far.json").write_text(json.dumps(sheet(t, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"먼 날씨 예상: {path.name}, AI 예보 {'없음' if ai is None else '있음'}, 전국 평균 {t[maps.MEAN].groupby(level=0).mean().round(1).tolist()}, 그맘때 {t['그맘때'].groupby(level=0).mean().round(1).tolist()}")


# ---------- 다시 구하기 ----------

def grab(first, last, out):
    runs = pd.date_range(first, last)
    Path(out).mkdir(parents=True, exist_ok=True)
    np.savez_compressed(Path(out) / "far.npz", x=pack(download(runs, 60)), runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))
    got = {f"{r:%Y-%m-%d}": v for r in runs if (v := try_smart(r)) is not None}
    np.savez_compressed(Path(out) / "far_ai.npz", x=pack(np.array([*got.values()]), SCALE_AI), runs=np.array([*got]))


def tune(folder, real_folder):
    z = np.load(Path(folder) / "far.npz")
    np.savez_compressed(FILE, x=z["x"], runs=z["runs"])
    z = np.load(Path(folder) / "far_ai.npz")
    np.savez_compressed(FILE_AI, x=z["x"], runs=z["runs"])
    x, runs = load()
    actual, rows = maps.real(Path(real_folder).parent), []
    for a in DAYS:
        days = runs + pd.Timedelta(days=a)
        for year in sorted(set(days.year)):  # 한 해씩 빼고 배워 그해를 맞힌다
            target = np.asarray((days.year == year) & (days <= actual[maps.MEAN].index[-1]))
            if not target.any():
                continue
            for k, (gap, same) in guess(x, runs, actual, a, target, lambda d: np.asarray(d.year != year), np.asarray(actual[maps.MEAN].index.year != year)).items():
                real = actual[k].reindex(days[target])[maps.SPOTS].to_numpy(float) - same
                rows.append(pd.DataFrame({"값": k, "며칠 뒤": a - 1, "해": year, "날짜": np.repeat(days[target], len(maps.SPOTS)), "지점": np.tile(maps.SPOTS, target.sum()), "차이": abs(np.clip(gap + same, .01, .99) - same - real).ravel() if k == RAIN else abs(gap - real).ravel(), "같다면": abs(real).ravel()}))
    e = pd.concat(rows).dropna()
    rain = e["값"] == RAIN
    e.loc[rain, ["차이", "같다면"]] **= 2
    by = lambda keys: e.groupby(keys, sort=False).agg(**{"평균 차이": ("차이", "mean"), "그맘때 값이라면": ("같다면", "mean"), "폭": ("차이", lambda v: v.quantile(INSIDE)), "수": ("차이", "size")}).assign(**{"준 만큼": lambda t: 1 - t["평균 차이"] / t["그맘때 값이라면"]})  # noqa: E731
    print(by(["값", "해", "며칠 뒤"])["준 만큼"].unstack().round(3).to_string())
    pd.concat({k: keep_width(e[e["값"] == k]) for k in WARM}, names=["값"]).to_csv(WIDTH, encoding="utf-8")
    s = by(["값", "며칠 뒤"])
    print(s.round(3).to_string())
    s.round(3).to_csv(SCORE, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점만")
    ap.add_argument("--grab", nargs=2, metavar=("첫날", "마지막_날"))
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--tune", help="--grab으로 받은 폴더")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.grab:
        return grab(*args.grab, args.out)
    if args.tune:
        return tune(args.tune, args.real)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    run(args.store, day, args.score)


if __name__ == "__main__":
    main()
