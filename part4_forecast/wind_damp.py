"""지점 97곳의 바람 · 습도 · 체감온도를 오늘부터 엿새 뒤까지. 매일 자정 뒤, 최저 · 최고기온 예상(spots_sky.py) 다음에 돌린다.

- 입력: 미국 해양대기청의 GFS와 31개 예보 평균(GEFS)의 땅 위 바람 · 습도. 전날 15시(KST)에 시작한 것. 그리고 그날 낸 최저 · 최고기온과 비 확률
- 2027-01-03부터 유럽 기상센터의 AI 날씨 모델(AIFS)의 바람 · 습도도 본다. 못 받은 날은 그것 없이 배운 계수(wind_fit.csv)로 낸다
- 지점마다, 며칠 뒤인지의 묶음마다 일차식 하나로 실제 관측에 맞춘다. 나무 모델과 신경망도 재 보았고 더 낫지 않았다(README)
- 바람은 매시 정각에 잰 10분 평균이다. 순간풍속(돌풍)이 아니다
- 체감온도는 기상청 식으로 시간마다 셈한 것이다. 10~4월은 바람으로 셈한 하루 최저, 5~9월은 습도로 셈한 하루 최고

data 브랜치 forecast/wind/<만든 날>.csv(고치지 않음) · forecast/wind_scores.csv, 질문 화면이 읽는 ask/wind.json(예상과 지난 두 주의 실제)에 남긴다.

    python part4_forecast/wind_damp.py --store store [--date 2026-12-30]
    python part4_forecast/wind_damp.py --store store --score                       # 어제 실제 값이 들어온 뒤 채점
    python part4_forecast/wind_damp.py --grab 2024-01-01 2026-12-20 --out 폴더     # 지난 예보 받기(사흘에 하루씩, 12분쯤)
    python part4_forecast/wind_damp.py --tune 폴더 --real store/history            # 고칠 값과 점수를 다시 구한다(2분쯤)
                                                                                   # 폴더에는 sky_mix.tune()이 돌려주는 표도 temps.csv.gz로, 받아 둔 AI 예보가 aifs_raw.npz로 있어야 한다
"""

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import evening  # noqa: E402
import sky_mix  # noqa: E402
import spots_sky as sky  # noqa: E402
from spots_ahead import GRID  # noqa: E402

FIT, FIT_AI, SCORE = HERE / "wind_fit.csv", HERE / "wind_fit_ai.csv", HERE / "wind_score.csv"
SMART = "AI"
WIDTH, SPREAD = HERE / "wind_width.csv", HERE / "wind_spread.csv"  # 지점마다의 폭과 평소 값, 그날의 폭을 정하는 계수(며칠 뒤마다)
FIELDS = (":UGRD:10 m above", ":VGRD:10 m above", ":RH:2 m above")  # 「above」까지 맞춰야 한다. 「10 m」만 보면 하늘 높은 곳의 10mb를 집는다
HOURS = range(9, 31, 3)  # 그날 0시부터 세 시간마다
WIND, DAMP, DRY, COLD, HOT = KEYS = ["최대 바람", "습도", "최저 습도", "최저 체감", "최고 체감"]
WINTER, SUMMER = (10, 11, 12, 1, 2, 3, 4), (5, 6, 7, 8, 9)
SEEN = 14  # 화면에 함께 보내는 지난 날 수
INDEX = ["날짜", "지점"]
FITTED = [WIND, DAMP, DRY]  # 폭을 지점과 그날에 맞추는 것. 체감온도는 나아지지 않아 며칠 뒤인지로만 정한다


def month_ok(key, days):
    return np.isin(days.month, WINTER if key == COLD else SUMMER if key == HOT else range(1, 13))


# ---------- 체감온도(기상청 식) ----------

def chill(t, v):
    """추운 때. 기온 10°C 이하이고 바람이 1.3m/s 이상일 때만 다르다."""
    k = (v * 3.6).clip(lower=0) ** .16
    return (13.12 + .6215 * t - 11.37 * k + .3965 * k * t).where((t <= 10) & (v >= 1.3), t)


def muggy(t, h):
    """더운 때. 습구온도(Stull)를 거쳐 셈한다."""
    h = h.clip(5, 100)
    w = t * np.arctan(.151977 * (h + 8.313659) ** .5) + np.arctan(t + h) - np.arctan(h - 1.67633) + .00391838 * h ** 1.5 * np.arctan(.023101 * h) - 4.686035
    return -.2442 + .55399 * w + .45535 * t - .0022 * w ** 2 + .00278 * w * t + 3.0


def daily(t, w, h):
    """시간마다의 기온 · 바람 · 습도(시각 × 지점) → KEYS마다의 (날짜 × 지점). 22시간이 안 되는 날은 빈 칸."""
    def day(x, how):
        r = x.resample("D")
        return getattr(r, how)().where(r.count() >= 22)
    out = {WIND: day(w, "max"), DAMP: day(h, "mean"), DRY: day(h, "min"), COLD: day(chill(t, w), "min"), HOT: day(muggy(t, h), "max")}
    return {k: v[month_ok(k, v.index)].reindex(v.index) for k, v in out.items()}


# ---------- 예보 ----------

def download(runs, workers=16):
    """→ {예보: (시작한 날, 며칠 뒤, 시각, 칸, 격자)}. 하나라도 못 받으면 멈춘다."""
    import fetch_gfs
    urls = {"미국": fetch_gfs.URL, "평균": sky_mix.GEFS}

    def one(job):
        name, run, a, h = job
        url = urls[name].format(d=run, h=h + 24 * (a - 1))
        lines, out = fetch_gfs.get(url + ".idx").decode().splitlines(), []
        for key in FIELDS:
            i = next(i for i, x in enumerate(lines) if key in x)
            out.append(sky_mix.read(fetch_gfs.get(url, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1)))
        return np.array(out, "f4")
    with ThreadPoolExecutor(workers) as ex:
        return {n: np.array(list(ex.map(one, [(n, d, a, h) for d in runs for a in sky.DAYS for h in HOURS]))).reshape(len(runs), len(sky.DAYS), len(HOURS), len(FIELDS), len(GRID)) for n in urls}


def smart(runs, workers=16):
    """→ 유럽의 AI 예보로 만든 download()와 같은 모양(시작한 날, 며칠 뒤, 시각, 칸, 격자). 전날 9시(KST)에 시작한 것."""
    import fetch_gfs
    fields = ("2t", "2d", "10u", "10v")

    def one(job):
        url = sky_mix.SMART.format(d=job[0], h=job[1])
        line = {m["param"]: m for m in map(json.loads, fetch_gfs.get(url + ".index").decode().splitlines()) if m.get("levtype") == "sfc"}
        return np.array([sky_mix.read(fetch_gfs.get(url + ".grib2", line[k]["_offset"], line[k]["_offset"] + line[k]["_length"] - 1)) for k in fields], "f4")
    steps = range(12, 24 * len(sky.DAYS) + 19, 6)
    with ThreadPoolExecutor(workers) as ex:
        x = np.array(list(ex.map(one, [(d, h) for d in runs for h in steps]))).reshape(len(runs), len(steps), len(fields), len(GRID))
    return three_hours(*np.moveaxis(x, 2, 0))


def try_smart(run):
    """{SMART: AI 예보}. 못 받았으면 빈 것."""
    try:
        return {SMART: smart([run])}
    except (OSError, RuntimeError, KeyError, ValueError) as e:
        print(f"AI 예보 없이 만듦: {e!r}", file=sys.stderr)
        return {}


def three_hours(t, dew, east, north):
    """12시간 뒤부터 여섯 시간마다의 기온 · 이슬점(K) · 바람(시작한 날, 때, 격자) → (시작한 날, 며칠 뒤, 그날 0시부터 세 시간마다, FIELDS, 격자). 사이는 곧게 잇는다."""
    wet = lambda c: np.exp(17.625 * c / (243.04 + c))  # noqa: E731
    x, out = np.stack([east, north, (100 * wet(dew - 273.15) / wet(t - 273.15)).clip(0, 100)], 2), []
    for a in range(len(sky.DAYS)):
        v = x[:, 4 * a:4 * a + 6]
        out.append(np.stack([v[:, i // 2] if i % 2 == 0 else (v[:, i // 2] + v[:, i // 2 + 1]) / 2 for i in range(1, 9)], 1))  # 15시간 뒤가 그날 0시
    return np.stack(out, 1)


def hints(x, runs, temps):
    """download()의 결과와 (며칠 뒤, 지점, 날짜)마다의 최저 · 최고 · 비 → 같은 차례의 입력 표."""
    out = []
    speed = {n: np.hypot(v[:, :, :, 0], v[:, :, :, 1]) for n, v in x.items()}
    for s, near in sky_mix.rain_cells().items():
        for i, a in enumerate(sky.DAYS):
            t = {}
            for n, v in x.items():
                w, h = speed[n][:, i][:, :, near].mean(axis=2), v[:, i, :, 2][:, :, near].mean(axis=2)
                t |= {f"{n} 바람": w.mean(axis=1), f"{n} 최대": w.max(axis=1), f"{n} 둘레": speed[n][:, i][:, :, sky.around(near[0])].max(axis=(1, 2)), f"{n} 새벽": w[:, :3].mean(axis=1), f"{n} 낮": w[:, 3:6].mean(axis=1),
                      f"{n} 동서": v[:, i, :, 0][:, :, near].mean(axis=(1, 2)), f"{n} 남북": v[:, i, :, 1][:, :, near].mean(axis=(1, 2)), f"{n} 습도": h.mean(axis=1), f"{n} 습도 최저": h.min(axis=1), f"{n} 습도 최고": h.max(axis=1)}
            out.append(pd.DataFrame(t, index=pd.MultiIndex.from_product([[a], [s], runs + pd.Timedelta(days=a)], names=["며칠 뒤", "지점", "날짜"])))
    t = pd.concat(out).join(temps[["최저", "최고", "비"]], how="inner")
    w = 2 * np.pi * t.index.get_level_values("날짜").dayofyear.to_numpy() / 365.25
    return t.assign(s=np.sin(w), c=np.cos(w), s2=np.sin(2 * w), c2=np.cos(2 * w)).dropna()


def add_own(t, key):
    """체감온도에는 예보만으로 셈한 체감온도를 힌트로 더한다. 그 밖에는 0."""
    if key == COLD:
        return t.assign(셈=chill(t["최저"], (t["미국 새벽"] + t["평균 새벽"]) / 2))
    return t.assign(셈=muggy(t["최고"], (t["미국 습도 최저"] + t["평균 습도 최저"]) / 2) if key == HOT else 0.0)


def apply(t, fit):
    """입력 표 → (며칠 뒤, 지점, 날짜) × KEYS. 그 철이 아닌 체감온도는 빈 칸."""
    group = t.index.get_level_values("며칠 뒤").map(sky_mix.group_of)
    place, days = t.index.get_level_values("지점"), t.index.get_level_values("날짜")
    out = {}
    for key in KEYS:
        w = fit.loc[key].reindex(pd.MultiIndex.from_arrays([group, place]))
        x = add_own(t, key)
        out[key] = np.where(month_ok(key, days), w["더할 값"].to_numpy() + (x.to_numpy() * w[x.columns].to_numpy()).sum(axis=1), np.nan)
    p = pd.DataFrame(out, index=t.index)
    p = tidy(p)
    p[COLD] = p[COLD].where(p[COLD] < t["최저"], t["최저"].where(p[COLD].notna()))  # 추운 때의 체감온도는 기온보다 높지 않다
    return p


def tidy(p):
    """나올 수 없는 값을 막는다. 최저 습도는 평균보다 높지 않다."""
    p = p.assign(**{WIND: p[WIND].clip(lower=.3), DAMP: p[DAMP].clip(5, 100), DRY: p[DRY].clip(3, 100)})
    return p.assign(**{DRY: p[[DRY, DAMP]].min(axis=1)})


# ---------- 빗나갈 폭 ----------

def level(key, p):
    return np.log(p) if key == WIND else p / 10


def width_hints(key, p, usual, t):
    """그날의 폭을 정할 재료: 철, 그 지점의 평소보다 센지(습한지), 두 예보가 갈린 정도, 비 확률. p와 t는 같은 차례."""
    w = 2 * np.pi * t.index.get_level_values("날짜").dayofyear.to_numpy() / 365.25
    more = level(key, p[key].to_numpy()) - t.index.get_level_values("지점").map(usual).to_numpy(float)
    gap = (t["미국 최대"] - t["평균 최대"]) if key == WIND else (t["미국 습도"] - t["평균 습도"])
    return np.column_stack([np.cos(w), np.sin(w), more, more ** 2, np.log(gap.abs() + .3), t["비"] / 100])


def widths(p, t):
    """예상 p와 입력 표 t(같은 차례) → FITTED마다의 폭. 실제 값은 열에 아홉 번꼴로 예상에서 이만큼 안에 든다."""
    base, spread = pd.read_csv(WIDTH, index_col="지점"), pd.read_csv(SPREAD, index_col=["값", "며칠 뒤"])
    ahead, place, out = t.index.get_level_values("며칠 뒤"), t.index.get_level_values("지점"), {}
    for key in FITTED:
        w = spread.loc[key].reindex(ahead).to_numpy()
        out[f"{key} 폭"] = place.map(base[key]).to_numpy(float) * np.exp(w[:, 0] + (width_hints(key, p, base[f"{key} 평소"], t) * w[:, 1:]).sum(axis=1))
    return pd.DataFrame(out, index=p.index)


def fit_width(p, y, t, use):
    """use인 줄로 WIDTH와 SPREAD의 내용을 구한다."""
    base, spread = {}, {}
    ahead, place = t.index.get_level_values("며칠 뒤").to_numpy(), t.index.get_level_values("지점")
    for key in FITTED:
        on = use & (p[key].notna() & y[key].notna()).to_numpy()
        e = (p[key] - y[key]).abs()
        base[key] = e[on & (ahead == 1)].groupby(level="지점").quantile(.9)
        base[f"{key} 평소"] = level(key, p[key][on]).groupby(level="지점").mean()
        x, r = width_hints(key, p, base[f"{key} 평소"], t), np.log(e.to_numpy() / place.map(base[key]).to_numpy(float) + 1e-3)
        for a in sky.DAYS:
            i = np.flatnonzero(on & (ahead == a))
            i = i[::max(1, len(i) // 15000)]
            spread[key, a] = sky_mix.quantile(x[i], r[i], .9)
    return pd.DataFrame(base).rename_axis("지점"), pd.DataFrame(spread, index=["밑", "철1", "철2", "평소보다", "평소보다 제곱", "갈림", "비"]).T.rename_axis(["값", "며칠 뒤"])


def keep_width(p, y, t):
    """한 해씩 빼고 구한 폭으로 그해를 재서 찍고, 모두로 구한 것을 두 파일에 쓴다."""
    year, ahead = t.index.get_level_values("날짜").year, t.index.get_level_values("며칠 뒤")
    for out in [*sorted(set(year)), None]:
        for part, path in zip(fit_width(p, y, t, np.asarray(year != out)), (WIDTH, SPREAD)):
            part.round(4).to_csv(path, encoding="utf-8")
        if out is None:
            return
        test, w = np.asarray(year == out), widths(p, t)
        for key in FITTED:
            e = (p[key] - y[key]).abs()
            one = pd.Series(ahead.map(e[~test].groupby(ahead[~test]).quantile(.9)), e.index)
            ok = test & e.notna().to_numpy()
            print(f"{key} {out}년: 폭의 점수 " + " → ".join(f"{(2 * v[ok] + 20 * (e[ok] - v[ok]).clip(lower=0)).mean():.2f}(든 비율 {(e[ok] <= v[ok]).mean():.1%})" for v in (one, w[f'{key} 폭'])))


# ---------- 실제 값 ----------

def raw_days(store):
    """매일 모은 시간 자료(raw/kma_asos)에서 KEYS마다의 (날짜 × 지점 이름)."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"].to_dict()
    got = {}
    for path in sorted((Path(store) / "raw" / "kma_asos").glob("*.jsonl"))[-SEEN - 8:]:  # 하루 한 파일
        for line in path.read_text(encoding="utf-8").splitlines():
            for st in json.loads(line)["stations"]:
                for r in st.get("items", []):
                    if "hm" in r:
                        got[r["tm"], names.get(str(st["stnId"]))] = (r["ta"], r["ws"], r["hm"])
    if not got:
        return {}
    t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=["ta", "ws", "hm"]).apply(pd.to_numeric, errors="coerce")
    wide = [t[c].unstack().rename(index=pd.Timestamp).sort_index().asfreq("h") for c in t]
    return daily(*wide)


def score(store, real):
    """지난 예상을 실제와 견준다. 며칠 뒤 · 값마다 하루 한 줄(지점들의 평균 차이). 만든 날의 전날 값이 그대로일 것이라고만 했을 때의 차이를 나란히 적는다."""
    rows = []
    for f in sorted((Path(store) / "forecast" / "wind").glob("20*.csv")):
        p, made = pd.read_csv(f, index_col=INDEX, parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            for k in KEYS:
                if k in real and d in real[k].index:
                    e = (t[k].droplevel(0) - real[k].loc[d]).abs().dropna()
                    before = real[k][real[k].index < made].tail(1).squeeze(axis=0) if (real[k].index < made).any() else None
                    if len(e) > 50:
                        rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": k, "평균 차이": round(e.mean(), 2), "지점 수": len(e), "전날 그대로라면": None if before is None else round((before - real[k].loc[d]).abs().reindex(e.index).mean(), 2)})
    return pd.DataFrame(rows)


# ---------- 매일 ----------

def table(v, days, digits):
    return [[None if pd.isna(x) else round(float(x), digits) if digits else round(float(x)) for x in row] for row in v.reindex(days).to_numpy()]


def sheet(p, day, real):
    """질문 화면이 읽는 것. p는 (날짜, 지점) × KEYS."""
    days = p.index.get_level_values(0).unique()
    places = list(p.index.get_level_values(1).unique())
    digits = {k: 0 if k in (DAMP, DRY) else 1 for k in KEYS}
    past = [d for d in (real[WIND].index[-SEEN:] if real else []) if d < day]
    s = pd.read_csv(SCORE, index_col=["값", "며칠 뒤"])
    return {"만든 날": f"{day:%Y-%m-%d}", "지점": places, "날": [f"{d:%Y-%m-%d}" for d in days], "예상": {k: table(p[k].unstack()[places], days, digits[k]) for k in KEYS},
            "지난 날": [f"{d:%Y-%m-%d}" for d in past], "실제": {k: table(real[k].reindex(columns=places), past, digits[k]) for k in KEYS} if past else {},
            "그날 폭": {k: table(p[f"{k} 폭"].unstack()[places], days, digits[k]) for k in FITTED if f"{k} 폭" in p},
            "빗나감": {k: s.loc[k, "평균 차이"].round(1).tolist() for k in KEYS}, "폭": {k: s.loc[k, "폭"].round(1).tolist() for k in KEYS}}


def run(store, day, only_score=False):
    folder = store / "forecast" / "wind"
    path = folder / f"{day:%Y-%m-%d}.csv"
    if not path.exists() and not only_score:
        temps = pd.read_csv(store / "forecast" / "sky" / path.name, parse_dates=["날짜"])
        first = day - pd.Timedelta(days=1)
        temps = temps.assign(**{"며칠 뒤": (temps["날짜"] - first).dt.days}).set_index(["며칠 뒤", "지점", "날짜"])
        x = download([first])
        ai = x | try_smart(first)
        t = hints(ai, pd.DatetimeIndex([first]), temps)
        p = with_maps(apply(t, load_fit(FIT_AI if SMART in ai else FIT)).droplevel(0).swaplevel().sort_index().rename_axis(INDEX), store, day, x)
        t = t.droplevel(0).swaplevel().reindex(p.index).assign(**{"며칠 뒤": (p.index.get_level_values("날짜") - first).days}).set_index("며칠 뒤", append=True)
        p = p.join(widths(p, t))
        folder.mkdir(parents=True, exist_ok=True)
        p.round(1).to_csv(path, encoding="utf-8")
        hours(store, day, ai)
        print(f"바람 · 습도 · 체감온도 예상: {path.name} · {len(p)}줄 · AI 예보 {'있음' if SMART in ai else '없음'}")
    files = sorted(folder.glob("20*.csv")) if folder.exists() else []
    if not files:
        return
    if only_score:
        import wind_hours
        if files[-1].stem == f"{day:%Y-%m-%d}":
            hours(store, day)  # 밤에 못 냈으면 아침에 낸다
        wind_hours.publish(store)
        wind_hours.score(store)
    real = raw_days(store)
    s = score(store, real)
    if len(s):
        old = store / "forecast" / "wind_scores.csv"
        if old.exists():  # 실제 값은 최근 세 주만 읽으므로 앞서 매긴 점수는 남긴다
            s = pd.concat([pd.read_csv(old), s]).drop_duplicates(["날짜", "며칠 뒤", "값"], keep="last")
        s.sort_values(["날짜", "며칠 뒤", "값"]).to_csv(old, index=False, encoding="utf-8")
    p = evening.join(files, lambda f: pd.read_csv(f, index_col=INDEX, parse_dates=["날짜"]))
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "wind.json").write_text(json.dumps(sheet(p, p.index[0][0], real), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def hours(store, day, x=None):
    """하루 안의 세 시간마다(wind_hours.py). 이것이 없어도 하루의 값은 그대로 쓴다."""
    import wind_hours
    if not wind_hours.path_of(store, day).exists():
        first = day - pd.Timedelta(days=1)
        wind_hours.run(store, day, download([first]) | try_smart(first) if x is None else x)


def with_maps(p, store, day, x):
    """예보 지도 전체로 본 값(spots_map.py)을 반 섞는다."""
    import spots_map
    try:
        spots_map.keep_damp(store, day, x)
        got = spots_map.forecast(store, day, [COLD, HOT, "바람"])
    except (OSError, ValueError, KeyError) as e:
        got = print(f"예보 지도로 보지 못함: {e!r}")
    return p if got is None else tidy(spots_map.blend(p, got))


def load_fit(path=FIT):
    return pd.read_csv(path, index_col=["값", "묶음", "지점"]).sort_index()


# ---------- 다시 구하기 ----------

def learn(t, y, use):
    """use인 줄로 지점마다의 일차식을 구한다. 하루 앞의 예보도 함께 배워 자료를 늘린다."""
    ahead, place, rows = t.index.get_level_values(0).to_numpy(), t.index.get_level_values(1).to_numpy(), {}
    for key in KEYS:
        x = add_own(t, key)
        ok = use & y[key].notna().to_numpy()
        for name, members in sky_mix.GROUPS.items():
            on = ok & np.isin(ahead, (max(members[0] - 1, 1), *members))
            for s in np.unique(place):
                i = on & (place == s)
                a, w = sky.ridge(x.to_numpy(float)[i], y[key].to_numpy()[i], 30.0)
                rows[key, name, s] = {"더할 값": a} | dict(zip(x.columns, w))
    return pd.DataFrame(rows).T.rename_axis(["값", "묶음", "지점"]).sort_index()


def answers(real, t):
    """t와 같은 차례의 실제 값."""
    at = pd.MultiIndex.from_arrays([t.index.get_level_values("날짜"), t.index.get_level_values("지점")])
    return pd.DataFrame({k: v.stack().reindex(at).to_numpy() for k, v in real.items()}, index=t.index)


def tune(folder, real_folder):
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    hourly = [pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(real_folder).glob(f"asos_*_{k}.csv.gz"))]).rename(columns=names) for k in ("기온", "바람", "습도")]
    real = daily(*hourly)
    z = np.load(Path(folder) / "wind.npz")
    temps = pd.read_csv(Path(folder) / "temps.csv.gz", parse_dates=["날짜"]).set_index(["며칠 뒤", "지점", "날짜"])
    base = hints({"미국": z["gfs"], "평균": z["gefs"]}, pd.DatetimeIndex(z["runs"]), temps)
    r = np.load(Path(folder) / "aifs_raw.npz")  # 2024-03부터 날마다(마흔 날은 없음). 칸은 기온 · 비 · 이슬점 · 바람 둘
    ai = hints({SMART: three_hours(*(r["x"][:, :, i] for i in (0, 2, 3, 4)))}, pd.DatetimeIndex(r["runs"]), temps)
    t = base.join(ai[[c for c in ai if c not in base]], how="inner")
    ahead, place, days = (t.index.get_level_values(i) for i in range(3))
    y = answers(real, t)
    p, usual = [], []
    for year in sorted(set(days.year)):  # 한 해씩 빼고 배워 그해를 맞힌다
        out = days.year == year
        p.append(apply(t[out], learn(t, y, ~out)))
        mean = y[~out].groupby([place[~out], days.month[~out]]).mean()
        usual.append(mean.reindex(pd.MultiIndex.from_arrays([place[out], days.month[out]])).set_axis(t.index[out]))
    import spots_map
    maps = pd.DataFrame({k: v.stack() for k, v in spots_map.past(Path(real_folder).parent, [COLD, HOT, "바람"]).items()}).reorder_levels([0, 2, 1])
    p = [tidy(spots_map.blend(q, maps)) for q in p]
    miss, same = ((pd.concat(q).reindex(t.index) - y).abs() for q in (p, usual))
    s = pd.concat({k: pd.DataFrame({"평균 차이": miss[k].groupby(ahead).mean(), "폭": miss[k].groupby(ahead).quantile(.9), "그달 평균과 같다면": same[k].groupby(ahead).mean(), "수": miss[k].groupby(ahead).count()}) for k in KEYS}, names=["값", "며칠 뒤"])
    print(s.round(2).to_string())
    keep_width(pd.concat(p).reindex(t.index), y, t)
    s.round(3).to_csv(SCORE, encoding="utf-8")
    learn(t, y, np.ones(len(t), bool)).map(lambda v: float(f"{v:.4g}")).to_csv(FIT_AI, encoding="utf-8")
    y = answers(real, base)
    learn(base, y, np.ones(len(base), bool)).map(lambda v: float(f"{v:.4g}")).to_csv(FIT, encoding="utf-8")


def grab(first, last, out):
    runs = pd.date_range(first, last, freq="3D")
    x = download(runs, 40)
    Path(out).mkdir(parents=True, exist_ok=True)
    np.savez_compressed(Path(out) / "wind.npz", gfs=x["미국"], gefs=x["평균"], runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점과 화면용 파일만")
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
