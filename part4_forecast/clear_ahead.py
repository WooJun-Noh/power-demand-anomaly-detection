"""지점 97곳이 맑을지 흐릴지를 오늘부터 엿새 뒤까지. 매일 자정 뒤, 최저 · 최고기온 예상(spots_sky.py) 다음에 돌린다.

- 정답: 해가 떠 있는 동안 실제로 볕이 난 시간의 비율(기상청 ASOS 일조). SUNNY 이상이면 맑음, DARK보다 적으면 흐림
- 입력: 유럽 예보 · 미국 31개 예보 평균(GEFS) · 미국 예보(GFS)의 햇빛을 대기 밖 햇빛으로 나눈 것(하루 · 오전 · 오후 · 둘레), 그날 낸 비 확률과 최저 · 최고기온
- 로지스틱 회귀 셋(볕이 난 비율, 맑을 확률, 흐릴 확률)을 모든 지점이 함께 쓴다. 며칠 뒤인지에 따라 계수가 다르다. 재 보고 쓰지 않은 것은 README
- 2027-01-03부터 유럽의 AI 날씨 모델(AIFS)의 햇빛을 보고 답을 한 번 더 고친다(again). 지난 자료가 2025-03부터뿐이라 계수를 따로 둔다. 못 받은 날은 고치지 않는다

data 브랜치 forecast/clear/<만든 날>.csv(고치지 않음) · forecast/clear_scores.csv, 질문 화면이 읽는 ask/clear.json(예상과 지난 두 주의 실제)에 남긴다.

    python part4_forecast/clear_ahead.py --store store [--date 2026-12-31]
    python part4_forecast/clear_ahead.py --store store --score                       # 어제 실제 값이 들어온 뒤 채점
    python part4_forecast/clear_ahead.py --grab 2024-03-10 2026-12-26 --out 폴더     # 지난 예보 받기(사흘에 하루씩, 20분쯤)
    python part4_forecast/clear_ahead.py --tune 폴더 --temps temps.csv.gz --real store/history   # 폴더에는 solar.py가 쓰는 하루 뒤 예보도 있어야 한다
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
import solar  # noqa: E402
import spots_sky as sky  # noqa: E402
from analyst.ask.clear import DARK, SUNNY, light  # noqa: E402

FIT, PLACES, SCORE = HERE / "clear_fit.csv", HERE / "clear_places.csv", HERE / "clear_score.csv"
AGAIN, SMART = HERE / "clear_again.csv", "AI"
INDEX = ["며칠 뒤", "지점", "날짜"]
KEYS = ("해", "맑음", "흐림")
NAMES = {"sun": "미국", "ge": "평균", "ec": "유럽"}
SEEN = 14  # 화면에 함께 보내는 지난 날 수
KEEP = 100.0  # 계수를 누르는 세기
LAT, LON = (np.array(v) for v in zip(*solar.CELLS))


# ---------- 예보 ----------

def one(name, run, ahead):
    """run일에 시작한 예보로 본 ahead일 뒤의 햇빛(세 시간 묶음 여섯, 격자)."""
    import fetch_gfs
    if name == SMART:
        return spread(solar.smart(run, 24 * (ahead - 1)))
    url = {"sun": fetch_gfs.URL, "ge": sky_mix.GEFS}.get(name)
    if url is None:
        return solar.european(sky_mix.EURO.replace("{h}", "{{h}}").format(d=run), 24 * (ahead - 1))
    return solar.american(url.replace("{h:03d}", "{{h:03d}}").format(d=run), 24 * (ahead - 1))


def spread(six):
    """AI 예보의 여섯 시간 평균 셋(…, 3, 격자) → 세 시간 묶음 여섯. 그 안의 모양은 모르므로 같은 값을 둘씩 둔다."""
    return np.repeat(six * solar.load_fit()[2][:, None], 2, axis=-2)


def top(days):
    """대기 밖 햇빛의 세 시간 평균(날, 여섯, 격자)."""
    doy, h = days.dayofyear.to_numpy()[:, None, None], np.arange(3, 21, .25) + .125
    b = 2 * np.pi * (doy - 81) / 365
    tilt, late = np.radians(23.44) * np.sin(b), 9.87 * np.sin(2 * b) - 7.53 * np.cos(b) - 1.5 * np.sin(b)
    turn = np.radians(15 * (h[None, :, None] + (4 * (LON - 135) + late) / 60 - 12))
    up = np.sin(np.radians(LAT)) * np.sin(tilt) + np.cos(np.radians(LAT)) * np.cos(tilt) * np.cos(turn)
    return (1361 * (1 + .033 * np.cos(2 * np.pi * doy / 365)) * up.clip(0)).reshape(len(days), 6, 12, -1).mean(2)


def near():
    """지점 → 가까운 격자(solar.CELLS의 차례). 비를 볼 때 고른 자리를 쓴다."""
    def cell(i):
        a, o = map(float, sky.GRID[i].split("/"))
        return int(np.abs(solar.LATS - a).argmin() * 9 + np.abs(solar.LONS - o).argmin())
    return {s: sorted({cell(i) for i in c[:3]}) for s, c in sky_mix.rain_cells().items()}


def bright(x, days, ahead):
    """예보마다의 햇빛 {이름: (날, 6, 격자)} → (며칠 뒤, 지점, 날짜)마다 대기 밖 햇빛에 견준 비율."""
    full, out = top(days), []
    for s, c in near().items():
        t, u = {}, full[:, :, c].mean(2)
        wide = np.flatnonzero((np.abs(LAT - LAT[c[0]]) <= 1) & (np.abs(LON - LON[c[0]]) <= 1))
        for k, name in NAMES.items():
            v = x[k][:, :, c].mean(2)
            t |= {name: v[:, 1:].sum(1) / u[:, 1:].sum(1), f"{name} 오전": v[:, 1:3].sum(1) / u[:, 1:3].sum(1), f"{name} 오후": v[:, 3:].sum(1) / u[:, 3:].sum(1),
                  f"{name} 둘레": x[k][:, 1:][:, :, wide].sum((1, 2)) / full[:, 1:][:, :, wide].sum((1, 2))}
        out.append(pd.DataFrame(t, index=pd.MultiIndex.from_product([[ahead], [s], days], names=INDEX)))
    return pd.concat(out)


def hints(b, temps, place):
    """bright()의 표와 최저 · 최고 · 비(같은 차례), 지점의 보통 때 볕 비율 → 입력."""
    x, q = b.copy(), (temps["비"] / 100).clip(.005, .995)
    m, w = b[list(NAMES.values())], 2 * np.pi * b.index.get_level_values("날짜").dayofyear.to_numpy() / 365.25
    x["비"], x["최저"], x["최고"] = np.log(q / (1 - q)), temps["최저"], temps["최고"]
    x["가운데"], x["차이"], x["최소"] = m.mean(axis=1), m.max(axis=1) - m.min(axis=1), m.min(axis=1)
    x["제곱"], x["세제곱"] = (x["가운데"] - .5) ** 2, (x["가운데"] - .5) ** 3
    x["s"], x["c"], x["s2"], x["c2"] = np.sin(w), np.cos(w), np.sin(2 * w), np.cos(2 * w)
    x["철"], x["철2"] = x["가운데"] * x["c"], x["가운데"] * x["s"]
    x["곳"] = np.asarray(place, float)
    return x.assign(곳가=x["곳"] * x["가운데"])


def apply(x, fit, keys=KEYS):
    """→ (며칠 뒤, 지점, 날짜) × keys(%)."""
    ahead, out = x.index.get_level_values("며칠 뒤"), {}
    for k in keys:
        w = fit.loc[k].reindex(ahead)
        out[k] = 100 / (1 + np.exp(-(w["더할 값"].to_numpy() + (x.to_numpy() * w[x.columns].to_numpy()).sum(axis=1))))
    return pd.DataFrame(out, index=x.index)


def bright_ai(x, days, ahead):
    """AI 예보의 햇빛(날, 6, 격자) → (며칠 뒤, 지점, 날짜)마다 대기 밖 햇빛에 견준 하루의 비율."""
    full = top(days)
    return pd.concat([pd.Series(x[:, :, c].sum((1, 2)) / full[:, :, c].sum((1, 2)), pd.MultiIndex.from_product([[ahead], [s], days], names=INDEX), name=SMART) for s, c in near().items()])


def second(p, b, ai):
    """첫 답(%)과 AI 예보 → 다시 고칠 때의 입력. 값마다 한 표."""
    q = (p / 100).clip(.002, .998)
    return {k: pd.DataFrame({"첫 답": np.log(q[k] / (1 - q[k])), SMART: ai, "차이": ai - b[list(NAMES.values())].mean(axis=1)}) for k in KEYS}


def again(p, b, ai, fit):
    """AI 예보까지 보고 고친 답(%). AI 예보가 없는 줄은 그대로 둔다."""
    out = p.copy()
    for k, x in second(p, b, ai).items():
        out[k] = apply(x, fit, [k])[k].fillna(p[k])
    return out


def answers(y):
    """볕이 난 비율(0~1) → KEYS마다의 정답."""
    return {"해": y, "맑음": (y >= SUNNY / 100).astype(float), "흐림": (y < DARK / 100).astype(float)}


def learn(x, y, keys=KEYS):
    """며칠 뒤마다 계수 한 줄씩. 앞뒤 하루의 예보도 함께 배워 자료를 늘린다."""
    ahead, rows = x.index.get_level_values("며칠 뒤").to_numpy(), {}
    for k in keys:
        v = answers(y)[k]
        for a in sky.DAYS:
            i = np.abs(ahead - a) <= (a > 1) if a > 2 else ahead == a
            rows[k, a] = sky.logistic(x[i].to_numpy(float), v[i].to_numpy(float), KEEP)
    return pd.DataFrame(rows, index=["더할 값", *x.columns]).T.rename_axis(["값", "며칠 뒤"])


def learn_again(p, b, ai, y):
    return pd.concat([learn(x, y, [k]) for k, x in second(p, b, ai).items()])


# ---------- 실제 값 ----------

def lat_of():
    return {s: float(LAT[c[0]]) for s, c in near().items()}


def hours(sunny, seen):
    """시간마다의 일조(시각 × 지점)와 그 시각에 관측이 있었는지 → 하루에 볕이 난 시간. 해가 뜨기 전과 진 뒤에는 값이 비어 온다."""
    if not len(sunny):
        return pd.DataFrame(index=seen.resample("D").size().index, columns=seen.columns, dtype=float)
    return sunny.fillna(0).where(seen).resample("D").sum(min_count=20).where(sunny.resample("D").count() >= 8)


def foggy(seen, damp):
    """시정(10m)과 습도(%) → 하루에 안개가 낀 시간. 앞이 1km도 안 보이고 습도가 90% 이상인 시각을 센다(눈보라나 먼지를 뺀다)."""
    if not len(seen):
        return pd.DataFrame(index=damp.resample("D").size().index, columns=damp.columns, dtype=float)
    return ((seen < 100) & (damp.reindex_like(seen) >= 90)).where(seen.notna()).astype(float).resample("D").sum(min_count=20)


def share(h):
    """하루에 볕이 난 시간 → 해가 떠 있는 동안의 비율(0~1)."""
    lat = lat_of()
    long = {a: [light(d, a) for d in h.index] for a in {lat[s] for s in h if s in lat}}
    return (h / pd.DataFrame({s: long[lat[s]] for s in h if s in lat}, index=h.index)).clip(0, 1)


def recent(store):
    """매일 모은 시간 자료에서 요즘 며칠의 볕이 난 비율(날짜 × 지점 이름)."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    got = {}
    for path in sorted((Path(store) / "raw" / "kma_asos").glob("*.jsonl"))[-SEEN - 8:]:
        for line in path.read_text(encoding="utf-8").splitlines():
            for st in json.loads(line)["stations"]:
                got |= {(r["tm"], names.get(str(st["stnId"]))): (r.get("ta"), r.get("ss")) for r in st.get("items", [])}
    if not got:
        return pd.DataFrame()
    t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=["ta", "ss"]).apply(pd.to_numeric, errors="coerce")
    ta, ss = (t[c].unstack().rename(index=pd.Timestamp).sort_index().asfreq("h") for c in t)
    return share(hours(ss, ta.notna())).dropna(how="all")


def score(store, real):
    """지난 예상을 실제와 견준다. 며칠 뒤마다 하루 한 줄. 그 지점의 보통 볕과 만든 날의 전날 볕으로만 말했을 때를 나란히 적는다."""
    rows, often = [], pd.read_csv(PLACES, index_col="지점")["볕"]
    for f in sorted((Path(store) / "forecast" / "clear").glob("20*.csv")):
        p, made = pd.read_csv(f, index_col=INDEX[:0:-1], parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            if d not in real.index:
                continue
            y = real.loc[d].reindex(t.index.get_level_values(1)).to_numpy()
            ok = ~np.isnan(y)
            if ok.sum() > 50:
                t, a = t[ok], answers(y[ok])
                row = {"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "지점 수": int(ok.sum()), "볕 차이(%p)": round(np.abs(t["해"].to_numpy() - 100 * y[ok]).mean(), 1)}
                at, before = t.index.get_level_values(1), real[real.index < made].tail(1)
                row["보통 볕이라면"] = round(np.nanmean(np.abs(often.reindex(at).to_numpy() - y[ok])) * 100, 1)
                row["전날 그대로라면"] = round(np.nanmean(np.abs(before.iloc[0].reindex(at).to_numpy() - y[ok])) * 100, 1) if len(before) else None
                for k in KEYS[1:]:
                    said = t[k].to_numpy() >= 50
                    row |= {f"{k} 곳": int(a[k].sum()), f"{k} 말한 곳": int(said.sum()), f"{k} 맞은 곳": int(a[k][said].sum()), f"{k} 확률 점수": round(((t[k].to_numpy() / 100 - a[k]) ** 2).mean(), 4)}
                rows.append(row)
    return pd.DataFrame(rows)


# ---------- 매일 ----------

def predict(x, temps, first):
    """x는 {이름: (며칠 뒤, 6, 격자)}(SMART는 없어도 된다), temps는 spots_sky.py가 그날 낸 (날짜, 지점) 표."""
    day = {a: pd.DatetimeIndex([first + pd.Timedelta(days=a)]) for a in sky.DAYS}
    b = pd.concat([bright({k: x[k][[i]] for k in NAMES}, day[a], a) for i, a in enumerate(sky.DAYS)])
    t = temps[["최저", "최고", "비"]].reindex(pd.MultiIndex.from_arrays([b.index.get_level_values(2), b.index.get_level_values(1)])).set_axis(b.index)
    place = pd.read_csv(PLACES, index_col="지점")["볕"].reindex(b.index.get_level_values(1))
    p = apply(hints(b, t, place), pd.read_csv(FIT, index_col=["값", "며칠 뒤"]))
    if SMART in x:
        ai = pd.concat([bright_ai(x[SMART][[i]], day[a], a) for i, a in enumerate(sky.DAYS)])
        p = again(p, b, ai.reindex(p.index), pd.read_csv(AGAIN, index_col=["값", "며칠 뒤"]))
    return p.droplevel(0).swaplevel().sort_index().rename_axis(["날짜", "지점"]).dropna().round(1)


def table(v, days):
    return [[None if pd.isna(x) else round(float(x)) for x in row] for row in v.reindex(days).to_numpy()]


def sheet(p, day, real):
    """질문 화면이 읽는 것."""
    days, places, s, lat = p.index.get_level_values(0).unique(), list(p.index.get_level_values(1).unique()), pd.read_csv(SCORE, index_col="며칠 뒤"), lat_of()
    past = [d for d in real.index[-SEEN:] if d < day]
    said = [f"지난 예보로 시험하면 {'이만큼 먼 날에' if a > 3 else '이만큼 앞의 날에'} 맑다고 말한 곳의 {r['맑음 맞음']:.0%}가 맑았고, 흐리다고 말한 곳의 {r['흐림 맞음']:.0%}가 흐렸습니다." for a, r in s.iterrows()]
    return {"만든 날": f"{day:%Y-%m-%d}", "지점": places, "위도": [lat[k] for k in places], "날": [f"{d:%Y-%m-%d}" for d in days], "예상": {k: table(p[k].unstack()[places], days) for k in KEYS},
            "지난 날": [f"{d:%Y-%m-%d}" for d in past], "실제": {"해": table(real.reindex(columns=places) * 100, past)} if past else {}, "성적": said}


def run(store, day, only_score=False):
    folder = store / "forecast" / "clear"
    path = folder / f"{day:%Y-%m-%d}.csv"
    if not path.exists() and not only_score:
        first = day - pd.Timedelta(days=1)
        temps = pd.read_csv(store / "forecast" / "sky" / path.name, index_col=["날짜", "지점"], parse_dates=["날짜"])
        with ThreadPoolExecutor(4) as ex:
            x = {k: np.array(list(ex.map(lambda a, k=k: one(k, first, a), sky.DAYS))) for k in NAMES}
            try:
                x[SMART] = np.array(list(ex.map(lambda a: one(SMART, first, a), sky.DAYS)))
            except (OSError, RuntimeError, StopIteration, IndexError, ValueError) as e:
                print(f"AI 예보 없이 만듦: {e!r}", file=sys.stderr)
        p = predict(x, temps, first)
        folder.mkdir(parents=True, exist_ok=True)
        p.to_csv(path, encoding="utf-8")
        print(f"맑고 흐림 예상: {path.name} · {len(p)}줄 · 내일 평균 맑을 확률 {p.loc[day + pd.Timedelta(days=1), '맑음'].mean():.0f}% · AI 예보 {'있음' if SMART in x else '없음'}")
    files = sorted(folder.glob("20*.csv")) if folder.exists() else []
    if not files:
        return
    real = recent(store)
    if len(s := score(store, real)):
        old = store / "forecast" / "clear_scores.csv"
        s = pd.concat([pd.read_csv(old), s]).drop_duplicates(["날짜", "며칠 뒤"], keep="last") if old.exists() else s
        s.sort_values(["날짜", "며칠 뒤"]).to_csv(old, index=False, encoding="utf-8")
    p = evening.join(files, lambda f: pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]))
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "clear.json").write_text(json.dumps(sheet(p, p.index[0][0], real), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------- 다시 구하기 ----------

def past(folder, solar_folder, temps, y):
    """받아 둔 지난 예보들 → (bright() · 최저 · 최고 · 비, 정답). 하루 뒤는 날마다, 그 뒤는 사흘에 하루씩."""
    out = []
    for a in sky.DAYS:
        if a == 1:  # 태양광 예측(solar.py)이 받아 둔 것
            days, first = solar.raw(solar_folder, "sun")
            x = {"sun": solar.split(first)}
            for k, turn in (("ge", solar.split), ("ec", solar.climb)):
                d, v = solar.raw(solar_folder, k)
                at = d.get_indexer(days)
                x[k] = np.where((at >= 0)[:, None, None], turn(v)[np.maximum(at, 0)], np.nan)
        else:
            z = {k: np.load(Path(folder) / f"lead{k}_{a}.npz") for k in NAMES}
            days, x = pd.DatetimeIndex(z["sun"]["days"]), {k: v["x"].astype(float) for k, v in z.items()}
        out.append(bright(x, days, a))
    t = pd.concat(out).join(temps, how="inner")
    t["y"] = y.stack().reindex(pd.MultiIndex.from_arrays([t.index.get_level_values(2), t.index.get_level_values(1)])).to_numpy()
    return t.dropna()


def tune(folder, solar_folder, temps, real_folder):
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    ss, ta = (pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(real_folder).glob(f"asos_*_{k}.csv.gz"))]).rename(columns=names) for k in ("일조", "기온"))
    y = share(hours(ss, ta.reindex_like(ss).notna()))
    t = past(folder, Path(solar_folder), pd.read_csv(temps, parse_dates=["날짜"]).set_index(INDEX), y)
    ahead, place, days = (t.index.get_level_values(i) for i in range(3))
    b, year, p, usual = t.drop(columns=["y", "최저", "최고", "비"]), days.year, [], []
    for out in sorted(set(year)):  # 한 해씩 빼고 배워 그해를 맞힌다
        on = year != out
        often = y[y.index.year != out].mean()
        x = hints(b, t, often.reindex(place))
        p.append(apply(x[~on], learn(x[on], t["y"][on])))
        month = y[y.index.year != out].stack().groupby([lambda i: i[1], lambda i: i[0].month]).mean()
        usual.append(pd.Series(month.reindex(pd.MultiIndex.from_arrays([place[~on], days.month[~on]])).to_numpy(), t.index[~on]))
    p, usual = pd.concat(p).reindex(t.index), pd.concat(usual).reindex(t.index)
    # AI 예보를 보고 고치기: AI 예보가 있는 해끼리 한 해씩 빼고 배운다
    ai = []
    for a in sky.DAYS:
        d = days[ahead == a].unique().sort_values()
        ai.append(bright_ai(spread(solar.raw_ai(Path(solar_folder), d, a)), d, a))
    ai = pd.concat(ai).reindex(t.index)
    seen, plain = ai.notna().to_numpy(), p.copy()
    for out in sorted(set(year[seen])):
        on, off = seen & (year != out), seen & (year == out)
        p[off] = again(plain[off], b[off], ai[off], learn_again(plain[on], b[on], ai[on], t["y"][on]))
    want, rows = answers(t["y"]), {}
    for when, keep, p in (("모두", seen, p), ("AI 없이", seen, plain), *((str(z), year == z, p) for z in sorted(set(year)))):  # 답에 적을 점수는 AI 예보가 있는 날들로 잰다
        for a in sky.DAYS:
            i = keep & (ahead == a)
            r = {"볕 차이": (p["해"][i] / 100 - t["y"][i]).abs().mean(), "그달 평균과 같다면": (usual[i] - t["y"][i]).abs().mean()}
            for k in KEYS[1:]:
                v, q = want[k][i], p[k][i] / 100
                r |= {f"{k} 비율": v.mean(), f"{k} 점수": 1 - ((q - v) ** 2).mean() / (v.mean() * (1 - v.mean())), f"{k} 맞음": v[q >= .5].mean(), f"{k} 미리 말함": (q[v == 1] >= .5).mean()}
            rows[when, a] = r | {"수": i.sum()}
    s = pd.DataFrame(rows).T.rename_axis(["해", "며칠 뒤"])
    print(s.round(3).to_string())
    i = ahead.isin([1, 2, 3])
    for k in KEYS[1:]:
        print(pd.DataFrame({"말한 확률": p[k], "실제": want[k] * 100}).groupby([~i, pd.cut(p[k], range(0, 101, 10))], observed=True).mean().round().unstack(0).to_string())
    s.loc["모두"].round(3).to_csv(SCORE, encoding="utf-8")
    often = y.mean()
    often.rename("볕").rename_axis("지점").round(4).to_csv(PLACES, encoding="utf-8")
    learn(hints(b, t, often.reindex(place)), t["y"]).map(lambda v: float(f"{v:.5g}")).to_csv(FIT, encoding="utf-8")
    learn_again(plain[seen], b[seen], ai[seen], t["y"][seen]).map(lambda v: float(f"{v:.5g}")).to_csv(AGAIN, encoding="utf-8")


def grab(first, last, out):
    days = pd.date_range(first, last, freq="3D")
    for a in list(sky.DAYS)[1:]:
        for k in NAMES:
            def get(d, k=k, a=a):
                try:
                    return one(k, d - pd.Timedelta(days=a), a)
                except (OSError, RuntimeError, StopIteration, ValueError) as e:
                    print(f"못 받음: {k} {d:%Y-%m-%d} {a}일 뒤 {e!r}", file=sys.stderr)
                    return np.full((6, len(solar.CELLS)), np.nan)
            with ThreadPoolExecutor(8) as ex:
                np.savez_compressed(Path(out) / f"lead{k}_{a}.npz", x=np.array(list(ex.map(get, days))).astype("f4"), days=days.strftime("%Y-%m-%d").to_numpy().astype(str))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점과 화면용 파일만")
    ap.add_argument("--grab", nargs=2, metavar=("첫날", "마지막_날"))
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--tune", help="--grab으로 받은 폴더. solar.py가 받은 것(sun_ · ge_ · ec_)도 함께 둔다")
    ap.add_argument("--temps", help="지난날의 최저 · 최고 · 비 확률(그해를 빼고 낸 것)")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.grab:
        return grab(*args.grab, args.out)
    if args.tune:
        return tune(args.tune, args.tune, args.temps, args.real)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    run(args.store, day, args.score)


if __name__ == "__main__":
    main()
