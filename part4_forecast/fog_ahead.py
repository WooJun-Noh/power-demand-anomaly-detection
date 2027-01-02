"""지점 97곳에 안개가 낄 확률을 오늘 · 내일 · 모레. 매일 자정 뒤, 최저 · 최고기온 예상(spots_sky.py) 다음에 돌린다.

- 정답: 앞이 1km도 안 보이고 습도가 90% 이상인 시각이 하루에 한 번이라도 있었는가(기상청 ASOS 시간자료의 시정 · 습도)
- 입력: 미국 예보(GFS)의 0 · 3 · 6 · 9시 시정, 기온과 이슬점의 차이, 땅과 공기의 온도 차이, 낮은 구름, 바람, 750m 위의 기온과 습도, 공기가 섞이는 높이.
  유럽의 AI 날씨 모델(AIFS)이 말한 밤 9시 · 새벽 3시 · 아침 9시의 기온과 이슬점 · 바람 · 비(smart). 그날 낸 최저 · 최고기온과 비 확률, 지점마다 따뜻한 때와 추운 때에 안개가 끼는 잦기
- 로지스틱 회귀 하나에 꺾이는 자리와 곱을 넣은 것(BASE)에, 나무 모델(미리 배워 둔 fog_trees.npz)을 TREES만큼 섞고, 전국 예보 지도로 닮은 날을 찾은 값(spots_odds.py)을 MAPS만큼 섞는다
- AI 예보를 못 받은 날은 그것 없이 맞춘 계수(fog_fit.csv)에 예보 지도만 반 섞는다. 있으면 fog_fit_ai.csv

data 브랜치 forecast/fog/<만든 날>.csv(고치지 않음) · forecast/fog_scores.csv, 질문 화면이 읽는 ask/fog.json에 남긴다.

    python part4_forecast/fog_ahead.py --store store [--date 2026-12-31]
    python part4_forecast/fog_ahead.py --store store --score                       # 어제 실제 값이 들어온 뒤 채점
    python part4_forecast/fog_ahead.py --grab 2024-01-01 2026-12-26 --out 폴더     # 지난 예보 받기(날마다, 30분쯤)
    python part4_forecast/fog_ahead.py --tune 폴더 --temps temps.csv.gz --real store/history   # 4분쯤. 폴더에 받아 둔 AI 예보 aifs_raw.npz도 있어야 한다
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
import spots_odds  # noqa: E402
import spots_sky as sky  # noqa: E402
from clear_ahead import foggy  # noqa: E402

FIT, FIT_AI, PLACES, SCORE = HERE / "fog_fit.csv", HERE / "fog_fit_ai.csv", HERE / "fog_places.csv", HERE / "fog_score.csv"
DAYS = (1, 2, 3)  # 예보가 시작한 날에서 며칠 뒤까지. 1이 만든 날이다
HOURS = (9, 12, 15, 18)  # 그날 0 · 3 · 6 · 9시
FIELDS = (":UGRD:10 m above", ":VGRD:10 m above", ":TMP:925 mb:", ":RH:925 mb:", ":HPBL:surface:", ":VIS:surface:", ":TMP:surface:", ":TMP:2 m above", ":DPT:2 m above", ":LCDC:low cloud layer:")
BASE = ["시정", "시정평균", "둘레", "포화", "포화6", "구름", "바람", "위습도", "역전", "비", "일교차", "섞임"]
SMART = ["AI새벽포화", "AI아침포화", "AI밤포화", "AI바람", "AI식음", "AI비"]  # AI 예보에서 온 칸. 있으면 BASE처럼 꺾고 곱한다
SMART_FIELDS = ("2t", "tp", "2d", "10u", "10v")
WARM = range(3, 9)  # 3~8월과 나머지는 안개가 끼는 까닭이 달라 지점의 잦기를 따로 센다
INDEX = ["며칠 뒤", "지점", "날짜"]
KEEP = 300.0
TREE, TREES, MAPS = HERE / "fog_trees.npz", .7, .3  # 미리 배운 나무, 식과 섞을 때 나무의 몫, 그 뒤 예보 지도의 몫


# ---------- 예보 ----------

def one(run, ahead, hour):
    """(칸, 격자)"""
    import fetch_gfs
    url, out = fetch_gfs.URL.format(d=run, h=hour + 24 * (ahead - 1)), []
    lines = fetch_gfs.get(url + ".idx").decode().splitlines()
    for key in FIELDS:
        i = next(i for i, x in enumerate(lines) if key in x and " ave " not in x)
        out.append(sky_mix.read(fetch_gfs.get(url, int(lines[i].split(":")[1]), int(lines[i + 1].split(":")[1]) - 1)))
    return np.array(out, "f4")


def hints(x, days, ahead):
    """(날, 시각, 칸, 격자) → (며칠 뒤, 지점, 날짜)마다의 재료."""
    out, w = [], 2 * np.pi * days.dayofyear.to_numpy() / 365.25
    for s, c in sky_mix.rain_cells().items():
        q, g = x[:, :, :5, c[:3]].mean(3), x[:, :, 5:, c[:3]]
        far, wet, speed = np.log10(g[:, :, 0].clip(20) / 1000), (g[:, :, 2] - g[:, :, 3]).mean(2), np.hypot(q[:, :, 0], q[:, :, 1])
        t = {"시정": far.min((1, 2)), "시정평균": far.mean((1, 2)), "둘레": np.log10(x[:, :, 5][:, :, sky.around(c[0])].clip(20) / 1000).mean((1, 2)),
             "포화": wet.min(1), "포화6": wet[:, 2], "포화0": wet[:, 0], "낮포화": wet[:, 3], "땅": (g[:, :, 1] - g[:, :, 2]).mean((1, 2)), "구름": g[:, :, 4].mean((1, 2)), "구름6": g[:, 2, 4].mean(1),
             "이슬": g[:, 2, 3].mean(1) - 273, "바람": speed.mean(1), "바람6": speed[:, 2], "동서": q[:, :3, 0].mean(1), "남북": q[:, :3, 1].mean(1), "역전": q[:, 2, 2] - g[:, 2, 2].mean(1),
             "위습도": q[:, :3, 3].mean(1), "섞임": np.log(q[:, :, 4].clip(10)).min(1)}
        out.append(pd.DataFrame(t, index=pd.MultiIndex.from_product([[ahead], [s], days], names=INDEX)).assign(s=np.sin(w), c=np.cos(w), s2=np.sin(2 * w), c2=np.cos(2 * w)))
    return pd.concat(out)


def smart(run, workers=16):
    """전날 9시(KST)에 시작한 AI 예보 → (며칠 뒤, 밤 9시 · 새벽 3시 · 아침 9시, SMART_FIELDS, 격자)."""
    import fetch_gfs

    def one(h):
        url = sky_mix.SMART.format(d=run, h=h)
        line = {m["param"]: m for m in map(json.loads, fetch_gfs.get(url + ".index").decode().splitlines()) if m.get("levtype") == "sfc"}
        return np.array([sky_mix.read(fetch_gfs.get(url + ".grib2", line[k]["_offset"], line[k]["_offset"] + line[k]["_length"] - 1)) for k in SMART_FIELDS], "f4")
    with ThreadPoolExecutor(workers) as ex:
        return np.array(list(ex.map(one, [24 * (a - 1) + h for a in DAYS for h in (12, 18, 24)]))).reshape(len(DAYS), 3, len(SMART_FIELDS), -1)


def smart_hints(x, days, ahead):
    """(날, 때 셋, SMART_FIELDS, 격자) → (며칠 뒤, 지점, 날짜)마다의 SMART 칸."""
    out = []
    for s, c in sky_mix.rain_cells().items():
        g = x[..., c[:3]].mean(-1)
        wet, speed = g[:, :, 0] - g[:, :, 2], np.hypot(g[:, :, 3], g[:, :, 4])
        v = (wet[:, 1], wet[:, 2], wet[:, 0], speed[:, 1:].mean(1), g[:, 0, 0] - g[:, 1, 0], np.log1p((g[:, 2, 1] - g[:, 0, 1]).clip(0)))
        out.append(pd.DataFrame(dict(zip(SMART, v)), index=pd.MultiIndex.from_product([[ahead], [s], days], names=INDEX)))
    return pd.concat(out)


def shape(t, temps, place):
    """재료에 그날의 최저 · 최고 · 비와 지점의 잦기를 더한다."""
    q = (temps["비"] / 100).clip(.01, .99)
    return t.assign(최저=temps["최저"], 최고=temps["최고"], 비=np.log(q / (1 - q)), 일교차=temps["최고"] - temps["최저"], 곳철=np.asarray(place, float))


def bend(t, mean, wide):
    """평균 0, 폭 1로 맞춘 뒤 꺾이는 자리와 곱을 더한다."""
    z = (t - mean) / wide
    out, base = {c: z[c] for c in z}, BASE + [c for c in SMART if c in z]
    for i, a in enumerate(base):
        out |= {f"{a} 꺾{k}": (z[a] - k).clip(lower=0) for k in (-1, 0, 1)} | {f"{a}×{b}": z[a] * z[b] for b in ["곳철", "s", "c", "s2", "c2", *base[i + 1:]]}
    return pd.DataFrame(out, index=t.index)


def places(y, spot, warm):
    """지점마다 따뜻한 때와 추운 때에 안개가 끼는 잦기(로그 승산). 기록이 적은 곳은 전체 평균 쪽으로 당긴다."""
    def often(on):
        r = y[on].groupby(spot[on]).agg(["sum", "count"])
        p = (r["sum"] + 100 * y[on].mean()) / (r["count"] + 100)
        return np.log(p / (1 - p))
    return pd.DataFrame({"따뜻": often(warm), "추움": often(~warm)}).rename_axis("지점")


def place_of(index, table):
    spot, warm = index.get_level_values("지점"), np.isin(index.get_level_values("날짜").month, WARM)
    return np.where(warm, table["따뜻"].reindex(spot), table["추움"].reindex(spot))


def learn(t, y):
    """→ 계수 표. 줄은 칸, 「평균 · 폭」은 맞추기 전의 값에만 있다. 며칠 뒤마다 하나씩."""
    out = {}
    for a in DAYS:
        on = t.index.get_level_values(0) == a
        m, sd = t[on].mean(), t[on].std()
        b = bend(t[on], m, sd)
        w = sky.logistic(b.to_numpy(float), y[on].to_numpy(float), KEEP)
        out[a] = pd.DataFrame({"무게": pd.Series(w, ["더할 값", *b.columns]), "평균": m, "폭": sd}).reindex(["더할 값", *b.columns])
    return pd.concat(out, names=["며칠 뒤", "칸"])


def apply(t, fit):
    """→ 확률(%)."""
    out = []
    for a, x in t.groupby(level=0):
        f = fit.loc[a]
        b = bend(x, f["평균"].reindex(x.columns), f["폭"].reindex(x.columns))
        out.append(pd.Series(100 / (1 + np.exp(-(f.at["더할 값", "무게"] + b.to_numpy() @ f["무게"].reindex(b.columns).to_numpy()))), x.index))
    return pd.concat(out)


def learn_trees(t, y):
    from sklearn.ensemble import HistGradientBoostingClassifier
    return HistGradientBoostingClassifier(max_iter=600, learning_rate=.04, max_leaf_nodes=63, min_samples_leaf=300, l2_regularization=20, max_features=.4, early_stopping=False, random_state=0).fit(where(t), y)


def where(t):
    """나무 모델의 입력. 며칠 뒤인지와 지점에서 가장 가까운 격자의 자리를 더한다."""
    at = {s: [float(v) for v in sky.GRID[c[0]].split("/")] for s, c in sky_mix.rain_cells().items()}
    spot = t.index.get_level_values("지점")
    return t.assign(며칠=t.index.get_level_values("며칠 뒤"), 위도=spot.map(lambda s: at[s][0]), 경도=spot.map(lambda s: at[s][1])).astype("f4")


def keep_trees(model, names, path):
    """매일의 수집에는 scikit-learn이 없어, 갈림길만 배열로 남긴다."""
    trees = [p[0].nodes for p in model._predictors]
    n = np.concatenate(trees)
    np.savez_compressed(path, names=np.array(list(names), dtype=str), start=np.cumsum([0] + [len(v) for v in trees[:-1]]), base=np.ravel(model._baseline_prediction)[0], feature=np.where(n["is_leaf"], -1, n["feature_idx"]).astype("i2"),
                        cut=n["num_threshold"].astype("f4"), left=n["left"].astype("u1"), right=n["right"].astype("u1"), value=n["value"].astype("f4"))


def see_trees(t, path=TREE):
    """keep_trees()가 남긴 나무 → 확률(%)."""
    z = np.load(path)
    x, total, line = where(t)[list(z["names"])].to_numpy(), np.full(len(t), float(z["base"])), np.arange(len(t))
    feature, cut, left, right, value = (z[k] for k in ("feature", "cut", "left", "right", "value"))
    for start in z["start"]:
        at = np.full(len(t), start)
        while (go := feature[at] >= 0).any():
            k = at[go]
            at[go] = start + np.where(x[line[go], feature[k]] <= cut[k], left[k], right[k])
        total += value[at]
    return pd.Series(100 / (1 + np.exp(-total)), t.index)


# ---------- 매일 ----------

def recent(store):
    """매일 모은 시간 자료에서 요즘 며칠의 안개가 낀 시간(날짜 × 지점 이름). 시정은 2026-12-30부터 모았다."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    got = {}
    for path in sorted((Path(store) / "raw" / "kma_asos").glob("*.jsonl"))[-22:]:
        for line in path.read_text(encoding="utf-8").splitlines():
            for st in json.loads(line)["stations"]:
                got |= {(r["tm"], names.get(str(st["stnId"]))): (r["vs"], r.get("hm")) for r in st.get("items", []) if "vs" in r}
    if not got:
        return pd.DataFrame()
    t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=["vs", "hm"]).apply(pd.to_numeric, errors="coerce")
    return foggy(*(t[c].unstack().rename(index=pd.Timestamp).sort_index().asfreq("h") for c in t)).dropna(how="all")


def score(store, real):
    rows = []
    for f in sorted((Path(store) / "forecast" / "fog").glob("20*.csv")):
        p, made = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            if d in real.index:
                y = real.loc[d].reindex(t.index.get_level_values(1)).to_numpy()
                ok = ~np.isnan(y)
                if ok.sum() > 50:
                    y, v, u = y[ok] > 0, t["안개"].to_numpy()[ok], t["보통"].to_numpy()[ok]
                    rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "지점 수": int(ok.sum()), "낀 곳": int(y.sum()), "말한 확률의 합": round(v.sum() / 100, 1), "20% 넘게 말한 곳": int((v >= 20).sum()), "그 가운데 낀 곳": int(y[v >= 20].sum()),
                                 "확률 점수": round(((v / 100 - y) ** 2).mean(), 4), "보통 때로 말했다면": round(((u / 100 - y) ** 2).mean(), 4)})
    return pd.DataFrame(rows)


def predict(x, temps, first, ai=None):
    """x는 (며칠 뒤, 시각, 칸, 격자), temps는 spots_sky.py가 그날 낸 (날짜, 지점) 표. ai는 smart()가 준 것이고 없어도 된다."""
    t = pd.concat([hints(x[[i]], pd.DatetimeIndex([first + pd.Timedelta(days=a)]), a) for i, a in enumerate(DAYS)])
    if ai is not None:
        t = t.join(pd.concat([smart_hints(ai[[i]], pd.DatetimeIndex([first + pd.Timedelta(days=a)]), a) for i, a in enumerate(DAYS)]))
    at = pd.MultiIndex.from_arrays([t.index.get_level_values(2), t.index.get_level_values(1)], names=["날짜", "지점"])
    often = pd.read_csv(PLACES, index_col="지점")
    t = shape(t, temps[["최저", "최고", "비"]].reindex(at).set_axis(t.index), place_of(t.index, often))
    p = apply(t, pd.read_csv(FIT if ai is None else FIT_AI, index_col=["며칠 뒤", "칸"]))
    if ai is not None:
        p = p * (1 - TREES) + see_trees(t) * TREES
    usual = [often.at[s, f"{d.month}월"] for d, s in at]
    return pd.DataFrame({"안개": p.to_numpy().round(1), "보통": usual}, index=at).sort_index().dropna()


def with_maps(p, store, day, x, share=MAPS):
    """예보 지도 전체로 본 값(spots_odds.py)을 share만큼 섞는다."""
    try:
        spots_odds.keep_fog(store, day, x)
        real = foggy(*spots_odds.hourly(store, {"vs": "시정", "hm": "습도"}, day)).gt(0).astype(float).where(lambda t: t.notna())
        got = spots_odds.forecast(spots_odds.fog_maps(store, day), real, day, DAYS)
        print("안개: 예보 지도에서 닮은 날도 찾아 섞음")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        got = print(f"예보 지도로 보지 못함: {e!r}")
    return p.assign(안개=spots_odds.blend(p["안개"], got, share).round(1))


def sheet(p, day, real):
    """질문 화면이 읽는 것."""
    days, spots = p.index.get_level_values(0).unique(), list(p.index.get_level_values(1).unique())
    table = lambda v, d: [[None if pd.isna(x) else round(float(x)) for x in r] for r in v.reindex(d).to_numpy()]  # noqa: E731
    past = [d for d in real.index[-14:] if d < day]
    return {"만든 날": f"{day:%Y-%m-%d}", "지점": spots, "날": [f"{d:%Y-%m-%d}" for d in days], "예상": {"안개": table(p["안개"].unstack()[spots], days), "보통": table(p["보통"].unstack()[spots], days)},
            "지난 날": [f"{d:%Y-%m-%d}" for d in past], "실제": {"안개": table(real.reindex(columns=spots), past)} if past else {}}


def run(store, day, only_score=False):
    folder = store / "forecast" / "fog"
    path = folder / f"{day:%Y-%m-%d}.csv"
    if not path.exists() and not only_score:
        first = day - pd.Timedelta(days=1)
        temps = pd.read_csv(store / "forecast" / "sky" / path.name, index_col=["날짜", "지점"], parse_dates=["날짜"])
        with ThreadPoolExecutor(12) as ex:
            x = np.array(list(ex.map(lambda j: one(first, *j), [(a, h) for a in DAYS for h in HOURS]))).reshape(len(DAYS), len(HOURS), len(FIELDS), -1)
        try:
            ai = smart(first)
        except (OSError, RuntimeError, KeyError, ValueError) as e:
            ai = print(f"AI 예보 없이 만듦: {e!r}", file=sys.stderr)
        p = with_maps(predict(x, temps, first, ai), store, day, x, spots_odds.SHARE if ai is None else MAPS)
        folder.mkdir(parents=True, exist_ok=True)
        p.to_csv(path, encoding="utf-8")
        print(f"안개가 낄 확률: {path.name} · {len(p)}줄 · 20% 넘는 곳 {(p['안개'] >= 20).groupby(level=0).sum().tolist()} · AI 예보 {'없음' if ai is None else '있음'}")
    files = sorted(folder.glob("20*.csv")) if folder.exists() else []
    if not files:
        return
    real = recent(store)
    if len(s := score(store, real)):
        old = store / "forecast" / "fog_scores.csv"
        s = pd.concat([pd.read_csv(old), s]).drop_duplicates(["날짜", "며칠 뒤"], keep="last") if old.exists() else s
        s.sort_values(["날짜", "며칠 뒤"]).to_csv(old, index=False, encoding="utf-8")
    p = evening.join(files, lambda f: pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]))
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "fog.json").write_text(json.dumps(sheet(p, p.index[0][0], real), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


# ---------- 다시 구하기 ----------

def tune(folder, temps, real_folder):
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    seen, damp = (pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(real_folder).glob(f"asos_*_{k}.csv.gz"))]).rename(columns=names) for k in ("시정", "습도"))
    real = foggy(seen, damp.reindex_like(seen))
    t, r = [], np.load(Path(folder) / "aifs_raw.npz")  # 2024-03부터 날마다(마흔 날은 없음)
    for a in DAYS:
        z = np.load(Path(folder) / f"lead_{a}.npz")
        ai = smart_hints(r["x"][:, 4 * (a - 1):4 * (a - 1) + 3], pd.DatetimeIndex(r["runs"]) + pd.Timedelta(days=a), a)
        t.append(hints(z["x"], pd.DatetimeIndex(z["runs"]) + pd.Timedelta(days=a), a).join(ai))
    t = pd.concat(t).join(pd.read_csv(temps, parse_dates=["날짜"]).set_index(INDEX)[["최저", "최고", "비"]].add_prefix("_"), how="inner")
    t["y"] = real.stack().reindex(pd.MultiIndex.from_arrays([t.index.get_level_values(2), t.index.get_level_values(1)])).to_numpy()
    t = t[t.drop(columns=SMART).notna().all(axis=1)]
    y, given = (t.pop("y") > 0).astype(float), t[["_최저", "_최고", "_비"]].rename(columns=lambda c: c[1:])
    t = t.drop(columns=["_최저", "_최고", "_비"])
    ahead, spot, days = (t.index.get_level_values(i) for i in range(3))
    warm, once, p, usual, seen = np.isin(days.month, WARM), ahead == 1, [], [], t[SMART].notna().all(axis=1).to_numpy()
    def month(on):
        r = y[on & once].groupby([spot[on & once], days.month[on & once]]).agg(["sum", "count"])
        base = y[on & once].groupby(spot[on & once]).mean().reindex(r.index.get_level_values(0)).to_numpy()
        return (r["sum"] + 20 * base) / (r["count"] + 20)
    for out in sorted(set(days.year)):  # 한 해씩 빼고 배워 그해를 맞힌다
        on = days.year != out
        x = shape(t, given, place_of(t.index, places(y[on & once], spot[on & once], warm[on & once])))
        q = apply(x[~on & seen], learn(x[on & seen], y[on & seen]))
        p.append(q * (1 - TREES) + TREES * 100 * learn_trees(x[on & seen], y[on & seen]).predict_proba(where(x[~on & seen]))[:, 1])
        if (~on & ~seen).any():
            p.append(apply(x[~on & ~seen].drop(columns=SMART), learn(x[on].drop(columns=SMART), y[on])))
        usual.append(pd.Series(month(on).reindex(pd.MultiIndex.from_arrays([spot[~on], days.month[~on]])).to_numpy(), t.index[~on]))
    more = spots_odds.past(spots_odds.fog_maps(), real.gt(0).astype(float).where(real.notna()))
    p, usual, rows = np.where(seen, *(spots_odds.blend(pd.concat(p).reindex(t.index), more, v) for v in (MAPS, spots_odds.SHARE))) / 100, pd.concat(usual).reindex(t.index), {}
    for when, keep in (("모두", days.year > 0), *((str(z), days.year == z) for z in sorted(set(days.year)))):
        for a in DAYS:
            i = keep & (ahead == a)
            v, q, b = y[i], p[i], y[i].mean()
            rows[when, a] = {"낀 비율": b, "점수": 1 - ((q - v) ** 2).mean() / (b * (1 - b)), "보통 때로 말한 점수": 1 - ((usual[i] - v) ** 2).mean() / (b * (1 - b))} | {k: z for h in (20, 40) for k, z in ((f"{h}% 넘게 말한 곳", (q >= h / 100).mean()), (f"{h}% 맞음", v[q >= h / 100].mean()), (f"{h}% 잡음", (q[v > 0] >= h / 100).mean()))} | {"수": i.sum()}
    s = pd.DataFrame(rows).T.rename_axis(["해", "며칠 뒤"])
    print(s.round(3).to_string())
    print(pd.DataFrame({"말한 확률": p, "실제": y, "수": 1}).groupby([ahead, pd.cut(p, [0, .05, .1, .2, .3, .4, .5, 1])], observed=True).agg({"말한 확률": "mean", "실제": "mean", "수": "sum"}).round(2).to_string())
    s.loc["모두"].round(3).to_csv(SCORE, encoding="utf-8")
    often = places(y[once], spot[once], warm[once])
    m = month(days.year > 0).unstack()
    m = m.T.fillna(m.mean(axis=1)).T.mul(100).round(1).add_suffix("월")
    often.round(4).join(m).to_csv(PLACES, encoding="utf-8")
    x = shape(t, given, place_of(t.index, often))
    for path, fit in ((FIT, learn(x.drop(columns=SMART), y)), (FIT_AI, learn(x[seen], y[seen]))):
        fit.map(lambda v: float(f"{v:.5g}")).to_csv(path, encoding="utf-8")
    trees = learn_trees(x[seen], y[seen])
    keep_trees(trees, where(x[:1]).columns, TREE)
    off = np.abs(see_trees(x[seen][::50]) - 100 * trees.predict_proba(where(x[seen][::50]))[:, 1])
    print(f"나무 {TREE.stat().st_size / 1e6:.1f}MB, 남긴 것과 배운 것의 차이 평균 {off.mean():.4f}%p, 최대 {off.max():.2f}%p")


def grab(first, last, out):
    runs = pd.date_range(first, last)
    for a in DAYS:
        def get(j, a=a):
            try:
                return one(j[0], a, j[1])
            except (OSError, StopIteration) as e:
                print(f"못 받음: {j[0]:%Y-%m-%d} {a}일 뒤 {j[1]}시간 {e!r}", file=sys.stderr)
                return np.full((len(FIELDS), len(sky.GRID)), np.nan, "f4")
        with ThreadPoolExecutor(24) as ex:
            x = np.array(list(ex.map(get, [(d, h) for d in runs for h in HOURS]))).reshape(len(runs), len(HOURS), len(FIELDS), -1)
        np.savez_compressed(Path(out) / f"lead_{a}.npz", x=x, runs=runs.strftime("%Y-%m-%d").to_numpy().astype(str))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점과 화면용 파일만")
    ap.add_argument("--grab", nargs=2, metavar=("첫날", "마지막_날"))
    ap.add_argument("--out", help="--grab이 쓸 폴더")
    ap.add_argument("--tune", help="--grab으로 받은 폴더")
    ap.add_argument("--temps", help="지난날의 최저 · 최고 · 비 확률(그해를 빼고 낸 것)")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.grab:
        return grab(*args.grab, args.out)
    if args.tune:
        return tune(args.tune, args.temps, args.real)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    run(args.store, day, args.score)


if __name__ == "__main__":
    main()
