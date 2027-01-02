"""내일 하루 스물네 시간의 태양광 발전량(전력시장에 들어온 것, MW)을 예측해 남기고 지난 예측을 채점한다.

전날 밤에 이미 나와 있는 예보 셋의 햇빛을 전국 108곳(위도 · 경도 0.5도 간격)에서 받아 섞는다.
- 미국 GFS와 미국 GEFS(31개 예보의 평균): 전날 15시(KST)에 시작한 것
- 유럽 ECMWF(중기예보센터): 전날 9시(KST)에 시작한 것(2024-03부터 있다. CC BY 4.0이라 화면에 출처를 적는다)
- 유럽중기예보센터의 AI 날씨 모델(AIFS): 전날 9시(KST)에 시작한 것(2025-03부터 있다). 여섯 시간의 합뿐이라 그 안의 모양은 위의 셋을 따른다. 몫은 반(2027-01-03 예측부터)
어느 곳의 햇빛이 발전량과 함께 움직이는지로 태양광이 많은 곳을 자료에서 찾고(FIT), 나무 모델과 신경망이 햇빛을 발전량으로 바꾸는 법을 배운다.
그 둘의 평균에, 조건이 닮은 지난 날들로 하루를 한꺼번에 맞히는 모델(alike.py의 셈)을 반 섞는다(2027-01-01 예측부터).
설비가 해마다 늘므로 발전량은 최근 60일에 많이 나온 날의 크기로 나눠서 배운다. 실제 발전량은 그제까지만 쓴다.

    python part4_forecast/solar.py --store store [--date 2026-12-30]        # --date는 예측할 날(기본: 내일)
    python part4_forecast/solar.py --tune 폴더                              # 받아 둔 지난 예보로 FIT · WEATHER를 다시 만든다
    python part4_forecast/solar.py --tune-alike                             # 닮은 날 모델의 무게(solar_alike.csv)를 다시 정한다(1분 안)
    python part4_forecast/solar.py --check                                  # 지난날로 다시 잰다(1분)
    python part4_forecast/solar.py --check-far 폴더                         # 모레부터 엿새 뒤까지를 다시 잰다(1분, 받아 둔 며칠 뒤 예보로)

data 브랜치의 solar_forecast/ 에 <날짜>.csv(한 번 만들면 고치지 않는다) · far/<내일 날짜>.csv(모레부터 엿새 뒤까지) · weather.csv(그동안 받은 예보) · scores.csv, ask/solar.json(질문 화면이 읽는 것)을 남긴다.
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
FAR_WIDTH, BAND, HOURS = HERE / "solar_far.csv", HERE / "solar_band.csv", HERE / "solar_hours.csv"
FAR = range(2, 7)  # 예보가 시작한 날에서 며칠 뒤까지 더 내다보나. 1이 내일이다
LATS, LONS = np.arange(33, 38.6, .5), np.arange(126, 130.1, .5)
CELLS = [(a, o) for a in LATS for o in LONS]
PARTS = [(i, j) for i in range(3) for j in range(2)]  # 남 · 가운데 · 북 × 서 · 동
SUNS = ["많은 곳", *(f"곳{i}{j}" for i, j in PARTS), "도시"]  # 도시는 GFS만 본 12개 도시 평균
SLOTS = (3, 6, 9, 12, 15, 18)  # 세 시간 묶음이 시작하는 시각
DEWS = [f"이슬점_{h:02d}" for h in range(0, 24, 3)]
COLUMNS = [f"{n}_{h:02d}" for n in SUNS for h in SLOTS] + DEWS + ["기온", "예보 수"]
SMART = [f"AI {c}" for c in COLUMNS[:len(SLOTS) * (len(SUNS) - 1)]]  # AI 예보까지 섞은 햇빛. 태양광과 발전원 예측이 쓰고, 수요 예측에서는 이것을 보는 방법(learn_ways.AI_SUN)과 앞의 세 예보만 보는 방법이 겨룬다
AI = .5  # AI 예보의 몫
SCALE = 500  # 햇빛(W/m²)을 1 안팎으로
LATEST = 2  # 예측할 날의 이틀 전까지의 발전량을 쓴다(전날 밤에 만들므로)
WAYS = ["모델", "나무", "신경망", "햇빛 비례", "최근 이레 평균"]
BASE = WAYS[3]
ALIKE, SHARE = HERE / "solar_alike.csv", .5  # 닮은 날 모델의 무게와 몫
EARLY, LATE = "2024년 6월까지", "2025년 6월까지"  # 무게를 정할 때 본 자료. 2025-07부터의 예측에는 뒤의 것을 쓴다
UP = range(5, 20)  # 닮은 날 모델이 한꺼번에 내는 시각
GROUPS = [("비례", "비례"), ("도시", "^도시"), ("지역", "^곳"), ("많은 곳", "^많은"), ("습도", "이슬"), ("기온", "기온"), ("때", "^해$|^[sc]$"), ("지난", "")]
INSIDE = .9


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


def american(url, more=0):
    """미국 예보의 세 시간 평균 햇빛(6, 곳). 예보는 여섯 시간마다 새로 평균을 내므로 앞 세 시간 몫을 뺀다."""
    import fetch_gfs

    def field(h):
        u = url.format(h=h + more)
        lines = fetch_gfs.get(u + ".idx").decode().splitlines()
        i = next(i for i, x in enumerate(lines) if ":DSWRF:surface:" in x)
        return cells(fetch_gfs.get(u, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1 if i + 1 < len(lines) else ""))
    with ThreadPoolExecutor(6) as ex:
        return split(np.array(list(ex.map(field, (15, 18, 21, 24, 27, 30)))))


def split(f):
    return np.stack([f[..., 0, :], 2 * f[..., 1, :] - f[..., 0, :], f[..., 2, :], 2 * f[..., 3, :] - f[..., 2, :],
                     f[..., 4, :], 2 * f[..., 5, :] - f[..., 4, :]], -2).clip(0)


def piled(url):
    """유럽중기예보센터의 파일 하나에서 시작부터 쌓인 햇빛."""
    import fetch_gfs
    m = next(m for m in map(json.loads, fetch_gfs.get(url + ".index").decode().splitlines()) if m["param"] == "ssrd")
    return cells(fetch_gfs.get(url + ".grib2", m["_offset"], m["_offset"] + m["_length"] - 1))


def european(url, more=0):
    """유럽 예보는 시작부터 쌓인 양(J/m²)이라 세 시간마다의 차이를 평균으로 바꾼다. 3~6시는 0으로 둔다."""
    def field(h):
        if h > 144 and h % 6:  # 144시간 뒤부터는 여섯 시간 간격이라 그 사이는 앞뒤의 가운데로 둔다
            return (field(h - 3) + field(h + 3)) / 2
        return piled(url.format(h=h))
    with ThreadPoolExecutor(6) as ex:
        return climb(np.array(list(ex.map(field, [h + more for h in (21, 24, 27, 30, 33, 36)]))))


def climb(f):
    return np.concatenate([0 * f[..., :1, :], np.diff(f, axis=-2) / 10800], -2).clip(0)


def smart(run, more=0):
    """AI 예보의 여섯 시간(3 · 9 · 15시부터) 평균 햇빛(3, 곳)."""
    import sky_mix
    url = sky_mix.SMART.replace("{h}", "{{h}}").format(d=run)
    with ThreadPoolExecutor(4) as ex:
        return calm(np.array(list(ex.map(lambda h: piled(url.format(h=h + more)), (18, 24, 30, 36)))))


def calm(f):
    return (np.diff(f, axis=-2) / 21600).clip(0)


def lean(mean, ai, times):
    """세 예보의 평균(…, 6, 곳)에 AI 예보(…, 3, 곳)를 섞는다. AI 예보가 빈 날은 그대로 둔다."""
    six = (mean[..., ::2, :] + mean[..., 1::2, :]) / 2
    rate = (ai * np.asarray(times)[:, None] / np.maximum(six, 1)).clip(0, 3)  # 세 예보의 몇 배로 보나
    return mean * (1 + AI * (np.repeat(np.where(np.isnan(rate), 1, rate), 2, axis=-2) - 1))


def load_fit():
    """(곳마다의 무게, 유럽 햇빛에 곱할 값 여섯, AI 예보의 햇빛에 곱할 값 셋)"""
    t = pd.read_csv(FIT)
    return tuple(t[c].dropna().to_numpy() for c in ("무게", "유럽 배율", "AI 배율"))


def narrow(gfs, others, fit, ai=None):
    """예보들(…, 6, 곳)을 섞어 SUNS × SLOTS로 줄인다. 없는 예보는 빼고 평균한다."""
    import warnings
    weight = fit[0]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        mean = np.nanmean([gfs, *others], axis=0)
    if ai is not None:
        mean = lean(mean, ai, fit[2])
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
    out = {"날짜": f"{day:%Y-%m-%d}"} | dict(zip(COLUMNS, [*narrow(gfs, others, fit).ravel().round(3), *np.round(rest, 2), 1 + len(others)]))
    try:
        return out | dict(zip(SMART, narrow(gfs, others, fit, smart(run)).ravel().round(3)))
    except bad as e:
        print(f"{day:%Y-%m-%d} AI 예보 없이 만듦: {e!r}", file=sys.stderr)
        return out | dict.fromkeys(SMART, np.nan)


def far_sun(run, a, fit):
    """run에 시작한 세 예보로 본 a일 뒤의 햇빛(SUNS × SLOTS)."""
    return narrow(*three(run, a, fit), fit)


def three(run, a, fit):
    """run에 시작한 세 예보의 a일 뒤: (GFS, [미국 평균, 유럽])."""
    import fetch_gfs
    import sky_mix
    more = 24 * (a - 1)
    return (american(fetch_gfs.URL.replace("{h:03d}", "{{h:03d}}").format(d=run), more),
            [american(sky_mix.GEFS.replace("{h:03d}", "{{h:03d}}").format(d=run), more),
             european(sky_mix.EURO.replace("{h}", "{{h}}").format(d=run), more) * fit[1][:, None]])


def far_days(run) -> pd.DataFrame:
    """run에 시작한 예보로 본 FAR일 뒤들과 그 하루 뒤(며칠 뒤 수요가 이레 뒤까지 쓴다). load_weather()와 같은 칸이고, 하나라도 못 받으면 빈 표. AI 예보만 못 받은 날은 그 칸만 빈다."""
    import eccodes

    import fetch_gfs
    import sun_hints
    fit, rows, days = load_fit(), {}, range(FAR[0], FAR[-1] + 2)
    try:
        dew, temp = sun_hints.later(run, days), fetch_gfs.later(run, days)
        for a in days:
            got = three(run, a, fit)
            try:
                ai = narrow(*got, fit, smart(run, 24 * (a - 1))).ravel()[:len(SMART)]
            except (OSError, StopIteration, ValueError, eccodes.CodesInternalError) as e:
                print(f"{a}일 뒤 AI 예보 없이 만듦: {e!r}", file=sys.stderr)
                ai = [np.nan] * len(SMART)
            rows[run + pd.Timedelta(days=a)] = [*narrow(*got, fit).ravel(), *(dew[a][c] for c in DEWS), np.mean([v for k, v in temp[a].items() if k.startswith("기온")]), 3, *ai]
    except (OSError, StopIteration, IndexError, ValueError, KeyError, TypeError, eccodes.CodesInternalError) as e:
        print(f"며칠 뒤 예보를 못 받음: {e!r}", file=sys.stderr)
        return pd.DataFrame(columns=COLUMNS + SMART)
    return pd.DataFrame.from_dict(rows, orient="index", columns=COLUMNS + SMART)


def load_weather(new: Path | None = None) -> pd.DataFrame:
    files = [WEATHER] + ([new] if new is not None and Path(new).exists() else [])
    t = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in files]).reindex(columns=COLUMNS + SMART)
    return t.groupby(level=0).last().asfreq("D")  # 겹치는 날은 뒤의 것. AI 예보의 칸이 없던 때의 줄은 그 칸만 앞의 것을 쓴다


def with_ai(weather):
    """햇빛 칸을 AI 예보까지 섞은 것으로 바꾼 표. 그것이 없는 날은 세 예보로 낸 것 그대로다."""
    t = weather[COLUMNS].copy()
    base = COLUMNS[:len(SMART)]
    t[base] = weather[SMART].set_axis(base, axis=1).fillna(t[base])
    return t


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


def make_table(real: pd.Series, weather: pd.DataFrame, last=None, latest=LATEST) -> pd.DataFrame:
    """시각마다의 힌트와 정답. 해가 뜨는 시각만. last를 주면 그날까지 줄을 만든다. 발전량은 latest일 전까지만 쓴다."""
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
    big = y.groupby(day).max().rolling(60, min_periods=30).quantile(.9).shift(latest)
    t["크기"] = big.reindex(day).to_numpy()
    month = range(latest, latest + 28)
    t["그제"], t["이레"], t["네 주"] = y.shift(24 * latest), lagged(y, range(latest, latest + 7)), lagged(y, month)
    for name, c in (("비례", "많은 곳"), ("도시 비례", "도시")):  # 최근 네 주에 햇빛 한 단위로 만든 양을 그날 햇빛에 곱한다
        usual = lagged(t[c], month, y)
        t[name] = np.where(usual > .01, t["네 주"] * t[c] / usual.clip(lower=.01), t["네 주"])
    return t[(t["해"] > 0) | (y > 20)]


LEFT = ["그제", "이레", "네 주", "비례", "도시 비례"]


def inputs(t):
    x = t.drop(columns=["정답", "크기", *LEFT])
    return x.join(t[LEFT].div(t["크기"], axis=0))


def day_rows(x: pd.DataFrame) -> tuple:
    """inputs()의 시각마다의 줄 → 하루 한 줄(6~17시의 두 시간 평균)과 칸마다의 묶음."""
    import re
    day, hour, parts, groups = x.index.normalize(), x.index.hour, [], []
    name = lambda c: next(g for g, words in GROUPS if re.search(words, c))  # noqa: E731
    for c in x.columns.drop("시각"):
        w = x[c].groupby([day, hour]).first().unstack().reindex(columns=range(6, 18))
        w = w.fillna(0).mask(w.isna().all(axis=1))
        if (w.std(axis=1).fillna(0) < 1e-9).mean() > .99:
            w = w[[8]].set_axis([c], axis=1)
        else:
            w = pd.DataFrame(w.to_numpy().reshape(len(w), 6, 2).mean(axis=2), w.index, [f"{c}_{h}" for h in range(6, 18, 2)])
        w = w.loc[:, w.nunique() > 1]
        parts.append(w)
        groups += [name(c)] * w.shape[1]
    out = pd.concat(parts, axis=1)
    turn = 2 * np.pi * out.index.dayofyear.to_numpy() / 365.25
    return out.assign(s=np.sin(turn), c=np.cos(turn)), np.array([*groups, "때", "때"])


def day_targets(y: pd.Series) -> tuple:
    """크기로 나눈 발전량 → (하루 한 줄로 맞춘 답, 평균, 크기). 한 시각이라도 빈 날은 버린다."""
    y = y.groupby([y.index.normalize(), y.index.hour]).first().unstack().reindex(columns=UP).fillna(0)
    return (y - y.mean()) / y.std().mean(), y.mean().to_numpy(), y.std().mean()


def alike_days(old: pd.DataFrame, new: pd.DataFrame) -> np.ndarray:
    """닮은 날 모델: old의 날들로 배워 new의 시각마다 낸 발전량(크기로 나눈 것). 힌트가 빈 날은 빈 값."""
    import alike
    x, groups = day_rows(inputs(pd.concat([old, new])))
    full, known, now = x.notna().all(axis=1), x.index.isin(old.index.normalize()), x.index.isin(new.index.normalize())
    y, middle, size = day_targets(old["정답"] / old["크기"])
    known, now = full & known & ~now, full & now
    out = pd.DataFrame(np.nan, new.index.normalize().unique(), UP)
    if now.any():
        z = alike._scaled(x, known)
        w = pd.read_csv(ALIKE, index_col="이름")[LATE if new.index[0] >= pd.Timestamp("2025-07-01") else EARLY]
        out.loc[x.index[now]] = alike.answer(z[known], y.loc[x.index[known]].to_numpy(), z[now], groups, w) * size + middle
    return out.reindex(columns=range(24)).to_numpy()[out.index.get_indexer(new.index.normalize()), new.index.hour]


def tune_alike() -> None:
    import alike
    t, out = make_table(load_real(), load_weather()), {}
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for name, end in ((EARLY, "2024-07-01"), (LATE, "2025-07-01")):
            old = whole_days(t[t.index < end])
            x, groups = day_rows(inputs(old))
            full = x.notna().all(axis=1)
            out[name] = alike.weigh(alike._scaled(x, full)[full], day_targets(old["정답"] / old["크기"])[0][full].to_numpy(), groups, pool, .1)
    pd.DataFrame(out).round(4).to_csv(ALIKE, index_label="이름", encoding="utf-8")


def whole_days(t: pd.DataFrame) -> pd.DataFrame:
    """발전량이나 크기가 빈 시각이 하나도 없는 날만."""
    return t[t[["정답", "크기"]].notna().all(axis=1).groupby(t.index.normalize()).transform("all")]


def predict(t: pd.DataFrame, first, end=None) -> pd.DataFrame:
    """first 앞 자료로만 배워 first부터 end 앞까지(기본 하루) 예측한다. 열: WAYS · 닮은 날 · 네 주."""
    import warnings

    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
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
    with threadpool_limits(1, "blas"):  # 행렬이 작아 여러 갈래로 나누면 오히려 느리다
        net = np.mean([MLPRegressor(hidden_layer_sizes=(64, 32), alpha=.1, batch_size=256, max_iter=30, n_iter_no_change=40, random_state=s).fit(a, y.astype("float32")).predict(b)
                       for s in range(3)], axis=0)
    size = new["크기"]
    out = pd.DataFrame({"나무": np.maximum(tree, 0) * size, "신경망": np.maximum(net, 0) * size, BASE: new["비례"], "최근 이레 평균": new["이레"]}, index=new.index)
    with threadpool_limits(1, "blas"):
        out["닮은 날"] = np.maximum(alike_days(whole_days(t[t.index < first]), new), 0) * size
    both = (out["나무"] + out["신경망"]) / 2
    out["모델"] = (SHARE * out["닮은 날"] + (1 - SHARE) * both).fillna(both)
    return out[[*WAYS, "닮은 날"]].join(new["네 주"])


def totals(guess, real):
    """날마다의 하루 발전량: 예상 · 네 주 평균 · 실제. 빈 시각이 있는 날은 뺀다."""
    r, day = real.reindex(guess.index), guess.index.normalize()
    t = pd.DataFrame({"예상": guess["모델"], "네 주": guess["네 주"], "실제": r}).groupby(day).sum()
    return t[r.notna().groupby(day).all()]


def learn_band(t, parts=5):
    """맑을 것으로 본 날과 흐릴 것으로 본 날은 빗나가는 크기가 다르다. 예상이 네 주 평균의 몇 배인지로 다섯 묶음을 나누고,
    묶음마다 열에 아홉이 드는 폭을 네 주 평균에 견준 비율로 구한다."""
    x, off = t["예상"] / t["네 주"], (t["실제"] - t["예상"]) / t["네 주"]
    part = pd.qcut(x, parts, labels=False)
    return pd.DataFrame({"몇 배": x.groupby(part).median(), "아래": off.groupby(part).quantile(.05), "위": off.groupby(part).quantile(.95)})


def outside(t, band):
    """하루마다 폭의 몇 배나 빗나갔나. 1 안이면 범위 안이다."""
    x, off = t["예상"] / t["네 주"], (t["실제"] - t["예상"]) / t["네 주"]
    return pd.Series(np.where(off < 0, off / np.interp(x, band["몇 배"], band["아래"]), off / np.interp(x, band["몇 배"], band["위"])), t.index)


def limits(total, usual, band, times=1.0):
    """하루 예상의 (아래, 위)"""
    x = total / usual if usual else 1
    return max(0, round(total + usual * times * np.interp(x, band["몇 배"], band["아래"]))), round(total + usual * times * np.interp(x, band["몇 배"], band["위"]))


ZONES = [(0, 8, "이른 아침"), (8, 11, "오전"), (11, 15, "한낮"), (15, 17, "오후"), (17, 24, "저녁")]
LEAST = 50  # 최근 네 주에 이 시각의 평균이 이보다 적으면(MW) 이것에 견준다


def hour_hints(g):
    """시각마다의 폭을 정하는 것: 하루의 때, 예상이 네 주 평균의 몇 배인지, 네 모델의 답이 서로 얼마나 다른지."""
    unit, h = g["네 주"].clip(lower=LEAST), g.index.hour
    x, gap = (g["모델"] / unit).clip(0, 2), lambda a, b: (g[a] - g[b]).abs() / unit  # noqa: E731
    return pd.DataFrame({**{name: ((h >= a) & (h < b)).astype(float) for a, b, name in ZONES}, "몇 배": x, "몇 배 제곱": x ** 2,
                         "나무와 닮은 날": gap("나무", "닮은 날").fillna(0), "나무와 신경망": gap("나무", "신경망"), "모델과 비례": gap("모델", BASE)}, g.index)


def learn_hours(g, real):
    """→ 힌트마다의 몫. 빗나간 크기를 네 주 평균에 견준 것의 5% · 95% 자리를 일차식으로 맞힌다."""
    import sky_mix
    g = g[(g["네 주"] > LEAST) & real.reindex(g.index).notna()]
    x, off = hour_hints(g), (real.reindex(g.index) - g["모델"]) / g["네 주"]
    return pd.DataFrame({name: sky_mix.quantile(x.to_numpy(), off.to_numpy(), q) for name, q in (("아래", .05), ("위", .95))}, ["밑", *x.columns]).rename_axis("무엇")


def hour_limits(g, w):
    """시각마다의 아래와 위(MW). 해가 없는 시각은 0."""
    x, unit = hour_hints(g).assign(밑=1.)[w.index], g["네 주"].clip(lower=LEAST)
    out = pd.DataFrame({k: g["모델"] + x @ w[k] * unit for k in ("아래", "위")})
    return pd.DataFrame({"아래": out["아래"].clip(lower=0).clip(upper=g["모델"]), "위": np.maximum(out["위"], g["모델"])}).where(g["모델"] > 0, 0)


def by_day(guess, real):
    """날마다의 (평균 절대 오차 표, 하루 발전량이 빗나간 비율 %)"""
    g, r = guess[real.reindex(guess.index).notna()], real.reindex(guess.index).dropna()
    day = g.index.normalize()
    return g.sub(r, axis=0).abs().groupby(day).sum() / 24, (g.groupby(day).sum().div(r.groupby(day).sum(), axis=0) - 1) * 100


def predict_far(real, near, far, day, ahead):
    """near(하루 뒤 예보)로 배워 far(며칠 뒤 예보)의 day를 예측한다. 발전량은 만드는 날의 전날까지만 쓴다. 열: 모델 · 네 주."""
    seen = real[real.index < day - pd.Timedelta(days=ahead)]
    mixed = near[near.index < day - pd.Timedelta(days=ahead - 1)]
    mixed = pd.concat([mixed, far.loc[[day]]]).asfreq("D")
    t = make_table(seen, mixed, day, ahead + LATEST - 1)
    return predict(t, day)[["모델", "네 주"]]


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


def far_score(out: Path, real: pd.Series) -> pd.DataFrame:
    """며칠 뒤 예상의 채점: 하루 발전량이 빗나간 비율(%)."""
    rows = []
    for p in sorted((out / "far").glob("20*.csv")):
        g = pd.read_csv(p, index_col="시각", parse_dates=True)
        for a, d in g.groupby("며칠 뒤"):
            r = real.reindex(d.index)
            r = r.where(r.notna() | (d["모델"] <= 0), 0)
            if r.notna().all() and r.sum() > 0:
                rows.append({"만든 날": p.stem, "며칠 뒤": a, "날짜": f"{d.index[0]:%Y-%m-%d}", "실제": round(r.sum()), "예측": round(d["모델"].sum()),
                             "모델": round((d["모델"].sum() / r.sum() - 1) * 100, 1), "네 주": round((d["네 주"].sum() / r.sum() - 1) * 100, 1)})
    return pd.DataFrame(rows)


def sheet(out: Path, real: pd.Series, scores: pd.DataFrame) -> dict:
    """질문 화면이 읽는 것. 최근 여덟 날의 예측과 채점."""
    width = pd.read_csv(WIDTH, index_col="무엇")["값"]
    band, hours, days = pd.read_csv(BAND), pd.read_csv(HOURS, index_col="무엇"), {}
    for p in sorted(out.glob("20*.csv"))[-8:]:
        g = pd.read_csv(p, index_col="시각", parse_dates=True)
        total = g["모델"].sum()
        low, high = limits(total, g["네 주"].sum(), band)
        days[p.stem] = {"예상": [round(v) for v in g["모델"]], "하루": round(total), "아래": low, "위": high,
                        "이레": round(g["최근 이레 평균"].sum()), "예보 수": int(g["예보 수"].iloc[0]), "만든 시각": g["만든 시각"].iloc[0]}
        if {"닮은 날", "네 주"} <= set(g):  # 2027-01-01 것부터 있는 칸
            each = hour_limits(g, hours).round(-1).astype(int)
            days[p.stem] |= {"시각 아래": each["아래"].tolist(), "시각 위": each["위"].tolist()}
    files = sorted((out / "far").glob("20*.csv"))
    if files and files[-1].stem == max(days, default=""):  # 가장 최근 내일 예상과 함께 만든 것만
        far = pd.read_csv(FAR_WIDTH, index_col="며칠 뒤")
        for a, g in pd.read_csv(files[-1], index_col="시각", parse_dates=True).groupby("며칠 뒤"):
            total, w = g["모델"].sum(), far.loc[a]
            low, high = limits(total, g["네 주"].sum(), band, w["폭의 배"])
            days[f"{g.index[0]:%Y-%m-%d}"] = {"예상": [round(v) for v in g["모델"]], "하루": round(total), "아래": low, "위": high,
                                              "네 주": round(g["네 주"].sum()), "며칠 뒤": int(a), "빗나감": float(w["빗나감"]), "예보 수": 3, "만든 시각": g["만든 시각"].iloc[0]}
    done = scores.tail(60)
    return {"날": days, "잰 것": {k: float(v) for k, v in width.items()}, "실제 끝": f"{real.last_valid_index():%Y-%m-%d}",
            "채점": {"날 수": len(done), **({w: round(float(done[w].mean())) for w in ("모델", BASE, "최근 이레 평균")} if len(done) else {})}}


def run(store: Path, day: pd.Timestamp, now, only_score=False) -> None:
    out = store / "solar_forecast"
    out.mkdir(exist_ok=True)
    path, live, real = out / f"{day:%Y-%m-%d}.csv", out / "weather.csv", load_real(store)
    if not path.exists() and not only_score:
        weather = load_weather(live)
        if day > weather.index[-1]:
            import fetch_gfs
            fetch_gfs.main(max(weather.index[-1] + pd.Timedelta(days=1), day - pd.Timedelta(days=30)), day, live, one_day, COLUMNS + SMART)
            weather = load_weather(live)
        if day in weather.index and weather.loc[day, "예보 수"] < 3 and now < day:  # 아직 전날 밤이면 늦게 나오는 예보를 다음 회차에 다시 받는다
            print(f"{day:%Y-%m-%d} 예보가 아직 {int(weather.loc[day, '예보 수'])}개뿐이라 다음 회차에 함")
            pd.read_csv(live, index_col="날짜").drop(index=f"{day:%Y-%m-%d}", errors="ignore").to_csv(live)
            return
        guess = predict(make_table(real[real.index < day - pd.Timedelta(days=LATEST - 1)], with_ai(weather), day), day)
        if guess.empty:
            print(f"{day:%Y-%m-%d} 예측 못 함: 예보나 최근 발전량이 아직 없음")
        else:
            whole(guess).assign(**{"예보 수": int(weather.loc[day, "예보 수"]), "만든 시각": f"{now:%Y-%m-%d %H:%M}"}).to_csv(path, encoding="utf-8-sig")
            print(f"예측함: {path.name} · 하루 {guess['모델'].sum():,.0f}MWh · 예보 {int(weather.loc[day, '예보 수'])}개 · AI 예보 {'있음' if weather.loc[day, SMART].notna().all() else '없음'}")
            later = far_days(day - pd.Timedelta(days=1))
            if len(later):
                later.to_csv(out / "far_weather.csv", index_label="날짜")  # 자정 뒤 수요와 발전원 예측이 내일부터의 햇빛으로 쓴다
                near, sun = with_ai(load_weather(live)), with_ai(later)
                parts = [whole(predict_far(real, near, sun, d, a)).assign(**{"며칠 뒤": a}) for a, d in zip(FAR, later.index)]
                (out / "far").mkdir(exist_ok=True)
                pd.concat(parts).assign(**{"만든 시각": f"{now:%Y-%m-%d %H:%M}"}).to_csv(out / "far" / path.name, index_label="시각", encoding="utf-8-sig")
    s, far = score(out, real), far_score(out, real)
    for name, t in (("scores.csv", s), ("far_scores.csv", far)):
        if len(t):
            t.to_csv(out / name, index=False, encoding="utf-8-sig")
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "solar.json").write_text(json.dumps(sheet(out, real, s), ensure_ascii=False), encoding="utf-8")


# ---------- 다시 구하기 ----------

def raw(folder: Path, name):
    parts = [np.load(p) for p in sorted(folder.glob(f"{name}_20*.npz"))]
    x = np.concatenate([p["x"] for p in parts])
    return pd.DatetimeIndex(np.concatenate([p["days"] for p in parts])), x.reshape(len(x), 6, -1).astype(float)


def raw_ai(folder: Path, days, ahead=1):
    """받아 둔 AI 예보(ai_all.npz, 시작하고 18 ~ 180시간 뒤까지 여섯 시간마다 쌓인 햇빛) → (날, 3, 곳). 없는 날은 빈 값."""
    z = np.load(folder / "ai_all.npz")
    at, i = pd.DatetimeIndex(z["runs"]).get_indexer(days - pd.Timedelta(days=ahead)), 4 * (ahead - 1)
    return np.where((at >= 0)[:, None, None], calm(z["x"][:, i:i + 4].astype(float))[np.maximum(at, 0)], np.nan)


def tune(folder: Path, until="2025-07-01") -> None:
    """받아 둔 지난 예보(sun = GFS, ge = GEFS, ec = ECMWF의 원래 값, ai_all = AI 예보)로 FIT과 WEATHER를 만든다. until 뒤의 발전량은 쓰지 않는다."""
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
    ai = raw_ai(folder, days)
    known = ~np.isnan(ai).any((1, 2))
    early = known & (days < until)
    times = ((mean[:, ::2] + mean[:, 1::2]) / 2)[early].mean((0, 2)) / ai[early].mean((0, 2))
    real = load_real()
    index, up = real.index, height(real.index)
    big = real.groupby(index.normalize()).max().rolling(60, min_periods=30).quantile(.9).shift(LATEST).reindex(index.normalize()).to_numpy()
    row, slot = days.get_indexer(index.normalize()), index.hour.to_numpy() // 3 - 1
    shape = np.minimum(up / np.maximum(pd.Series(up).groupby(np.arange(len(up)) // 3).transform("mean").to_numpy(), .02), 3)
    use = (index < until) & real.notna().to_numpy() & ~np.isnan(big) & (up > .05) & (row >= 0) & (slot >= 0) & (slot < 6)
    x = mean[row[use], slot[use]] * shape[use, None] / SCALE
    keep = np.eye(x.shape[1]) * .3 * np.sqrt(use.sum() * .02)  # 비슷하게 움직이는 곳끼리 무게가 한쪽으로 쏠리지 않게 누른다
    weight = nnls(np.vstack([x, keep]), np.r_[(real.to_numpy() / big)[use], np.zeros(x.shape[1])])[0] / SCALE
    pd.DataFrame({"위도": [a for a, _ in CELLS], "경도": [o for _, o in CELLS], "무게": weight.round(8), "유럽 배율": pd.Series(ratio.round(4)).reindex(range(len(CELLS))), "AI 배율": pd.Series(times.round(4)).reindex(range(len(CELLS)))}).to_csv(FIT, index=False)
    sun = narrow(gfs, others, load_fit()).reshape(len(days), -1).round(3)
    temp = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).filter(like="기온_").mean(axis=1)
    t = pd.DataFrame(sun, days.rename("날짜"), COLUMNS[:48]).join(sun_hints.load()[DEWS]).assign(기온=temp.round(2), **{"예보 수": 2 + have})
    both = narrow(gfs, others, load_fit(), ai).reshape(len(days), -1)[:, :len(SMART)].round(3)
    t.join(pd.DataFrame(np.where(known[:, None], both, np.nan), t.index, SMART)).dropna(subset=COLUMNS).to_csv(WEATHER)


def _job(job):
    import sklearn.ensemble  # noqa: F401  먼저 불러 두어야 아래에서 갈래 수를 줄일 수 있다
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return predict(*job)


def check() -> None:
    """두 달마다 그 앞 자료로만 다시 배워 잰다. 범위(WIDTH)는 고르는 기간으로 정하고 뒤 기간에서 맞는지 본다."""
    real = load_real()
    table = make_table(real, with_ai(load_weather()))
    edges = pd.date_range("2024-07-01", "2027-01-01", freq="2MS")
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        guess = pd.concat(ex.map(_job, [(table, a, b) for a, b in zip(edges, edges[1:])]))
    band = None
    for name, a, b in (("고르는 기간", "2024-07-01", "2025-06-30"), ("확인 기간", "2025-07-01", "2026-12-31")):
        g = guess[a:b]
        miss, share = by_day(g, real)
        t = totals(g, real)
        if band is None:
            band = learn_band(t)
        got = outside(t, band) <= 1
        x = pd.cut(t["예상"] / t["네 주"], [0, .4, .7, 1, 1.3, 9])
        inside = got.mean() * 100
        print(f"\n{name} {len(miss)}일 · 실제 평균 {real.reindex(g.index).dropna().sum() / 24 / len(miss):,.0f}MW")
        print(miss.mean().round(1).to_string(), "\n하루 발전량이 빗나간 비율(%)", share.abs().mean().round(1).to_dict(), f"· 범위 안 {inside:.1f}%, 흐린 날부터 {(got.groupby(x, observed=False).mean() * 100).round().tolist()}")
    for name, learn, a, b in (("고르는 기간", guess["2025-07-01":], "2024-07-01", "2025-06-30"), ("확인 기간", guess[:"2025-06-30"], "2025-07-01", "2026-12-31")):
        g = guess[a:b][lambda v: (v["네 주"] > LEAST) & real.reindex(v.index).notna()]
        r, each = real.reindex(g.index), hour_limits(g, learn_hours(learn, real))
        loss = each["위"] - each["아래"] + 20 * ((each["아래"] - r).clip(lower=0) + (r - each["위"]).clip(lower=0))
        print(f"시각마다의 범위, 다른 기간으로 배워 {name}에: 점수 {loss.mean():.0f}, 든 비율 {r.between(each['아래'], each['위']).mean():.1%}")
    late = guess["2025-07-01":]  # 매일 쓸 범위는 AI 예보까지 본 기간으로만 정한다. 그 앞을 넣으면 지금보다 넓다
    learn_hours(late, real).round(4).to_csv(HOURS)
    learn_band(totals(late, real)).round(4).to_csv(BAND, index=False)
    d = (miss[BASE] - miss["모델"]).to_numpy()
    import train
    print(f"{BASE}보다 줄어든 오차 {d.mean():.0f}MW, 95% 범위", [round(float(v)) for v in train.gain_range(d)])
    wide = {"날 수": len(miss), "오차": round(miss["모델"].mean()), "비례 오차": round(miss[BASE].mean()), "이레 오차": round(miss["최근 이레 평균"].mean()),
             "하루 빗나감": round(share["모델"].abs().mean(), 1), "이레 빗나감": round(share["최근 이레 평균"].abs().mean(), 1)}
    pd.Series(wide, name="값").rename_axis("무엇").round(4).to_csv(WIDTH)


def past_far(folder: Path, ahead: int) -> tuple:
    """사흘에 하루씩 받아 둔 ahead일 뒤 예보를 하루 뒤 예보의 그날 자리에 넣은 표와 그 날들. 습도와 기온은 하루 뒤 예보 그대로다."""
    near, fit = load_weather(), load_fit()
    got = {k: np.load(folder / f"far{k}_{ahead}.npz") for k in ("sun", "ge", "ec")}
    days = pd.DatetimeIndex(got["sun"]["days"])
    x = {k: v["x"].reshape(len(days), 6, -1).astype(float) for k, v in got.items()}
    for i in range(1, 5):
        x["ec"][:, i] = np.where(np.isnan(x["ec"][:, i]), (x["ec"][:, i - 1] + x["ec"][:, i + 1]) / 2, x["ec"][:, i])
    far = near.reindex(near.index.union(days)).copy()
    far.loc[days, COLUMNS[:48]] = narrow(split(x["sun"]), [split(x["ge"]), climb(x["ec"]) * fit[1][:, None]], fit).reshape(len(days), -1)
    far.loc[days, SMART] = narrow(split(x["sun"]), [split(x["ge"]), climb(x["ec"]) * fit[1][:, None]], fit, raw_ai(folder, days, ahead)).reshape(len(days), -1)[:, :len(SMART)]
    far.loc[days[np.isnan(raw_ai(folder, days, ahead)).any(axis=(1, 2))], SMART] = np.nan
    return far, days


def _far_job(job):
    """사흘에 하루씩 받아 둔 ahead일 뒤 예보로 first부터 end 앞까지를 예측한다."""
    import sklearn.ensemble  # noqa: F401
    from threadpoolctl import threadpool_limits
    folder, ahead, first, end = job
    with threadpool_limits(1):
        real, near, (far, days) = load_real(), load_weather(), past_far(folder, ahead)
        learn, ask = (make_table(real, w, None, ahead + LATEST - 1) for w in map(with_ai, (near, far)))
        ask = ask[(ask.index >= first) & (ask.index < end) & ask.index.normalize().isin(days)]
        return predict(pd.concat([learn[learn.index < first], ask]), first, end)[["모델", BASE, "네 주"]].assign(**{"며칠 뒤": ahead})


def check_far(folder: Path) -> None:
    """이틀 · 나흘 · 엿새 뒤를 잰다. 습도와 기온은 하루 뒤 예보로 대신한다(실제보다 1~3% 좋게 나옴)."""
    real, edges = load_real(), pd.date_range("2024-07-01", "2027-01-01", freq="3MS")
    with ProcessPoolExecutor(os.cpu_count()) as ex:
        guess = pd.concat(ex.map(_far_job, [(folder, n, a, b) for n in (2, 4, 6) for a, b in zip(edges, edges[1:])]))
    band, rows = pd.read_csv(BAND), {}
    for ahead, g in guess.groupby("며칠 뒤"):
        miss, share = by_day(g.drop(columns="며칠 뒤"), real)
        first, off = miss.index < "2025-07-01", outside(totals(g, real), band)
        early = off.index < "2025-07-01"
        inside = (off[~early] <= off[early].quantile(INSIDE)).mean() * 100
        late = share[~first].abs()  # 매일 쓸 범위와 답에 적을 수는 AI 예보까지 본 기간의 것으로
        rows[ahead] = {"폭의 배": off[~early].quantile(INSIDE), "빗나감": late["모델"].mean(), "네 주 빗나감": late["네 주"].mean(), "날 수": len(late)}
        print(f"{ahead}일 뒤 {len(miss)}일(MW) 앞 · 뒤 기간", miss[first].mean().round().to_dict(), miss[~first].mean().round().to_dict(), f"앞 기간의 폭에 뒤 기간이 든 비율 {inside:.0f}%")
    pd.DataFrame(rows).T.reindex(FAR).interpolate().round(3).to_csv(FAR_WIDTH, index_label="며칠 뒤")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 내일, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점만")
    ap.add_argument("--tune", type=Path)
    ap.add_argument("--tune-alike", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--check-far", type=Path)
    a = ap.parse_args()
    if a.tune:
        tune(a.tune)
    if a.tune_alike:
        tune_alike()
    if a.check:
        check()
    if a.check_far:
        check_far(a.check_far)
    if a.store:
        now = pd.Timestamp.now("Asia/Seoul").tz_localize(None)
        run(a.store, pd.Timestamp(a.date) if a.date else now.normalize() + pd.Timedelta(days=1), now, a.score)


if __name__ == "__main__":
    main()
