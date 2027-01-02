"""지점마다 눈이 1cm 넘게 새로 쌓일 확률을 오늘부터 엿새 뒤까지. 11월부터 3월까지, 매일 자정 뒤 최저 · 최고기온 예상(spots_sky.py) 다음에 돌린다.

- 입력: 유럽 예보 · 미국 31개 예보 평균(GEFS) · 미국 예보(GFS)의 강수와 기온, 그날 낸 최저 · 최고기온과 비 확률, 지점마다 눈이 쌓이는 잦기
- 정답: 그날 적설의 최댓값에서 전날 마지막 적설을 뺀 것이 1cm 이상인가(기상청 ASOS 시간자료)
- 로지스틱 회귀 하나를 모든 지점이 함께 쓴다(며칠 뒤인지에 따라 계수 세 벌). 여기에 전국 예보 지도로 닮은 날을 찾은 값(spots_odds.py)을 반 섞는다. 나무 모델과 신경망도 재 보았고 더 낫지 않았다(README)
- 쌓인다면 몇 cm일지는 눈이 쌓인 날만 모아 깊이의 로그를 능형 회귀로 배워, 열에 여섯이 들 범위(「얕게」 「깊게」)로 낸다
- 5cm 넘게 쌓일 확률도 재 보았으나 2026년에 실제보다 높게 말해 쓰지 않는다

data 브랜치 forecast/snow/<만든 날>.csv(고치지 않음) · forecast/snow_scores.csv에 남긴다. 화면은 spots_sky.latest()가 「쌓임」 칸으로 붙인 것을 읽는다.

    python part4_forecast/snow_ahead.py --store store [--date 2026-12-30]
    python part4_forecast/snow_ahead.py --store store --score          # 어제 실제 값이 들어온 뒤 채점
    python part4_forecast/snow_ahead.py --tune 폴더 --temps temps.csv.gz --real store/history
                                                                      # 폴더는 sky_mix.py --tune, temps는 wind_damp.py --tune과 같은 것. 15초쯤
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import sky_mix  # noqa: E402
import spots_odds  # noqa: E402
import spots_sky as sky  # noqa: E402

FIT, DEPTH, PLACES, SCORE = (HERE / f"snow_{k}.csv" for k in ("fit", "depth", "places", "score"))
OTHERS = ("유럽", "미국 평균")  # GFS와 함께 볼 예보. AI 예보(AIFS)의 강수와 기온을 더하면 낫지 않았다(README). 그날 낸 최저 · 최고기온과 비 확률에는 들어 있다
SEASON = (11, 12, 1, 2, 3)
DEEP = 1.0  # cm
INDEX = ["며칠 뒤", "지점", "날짜"]
KEEP = 333.0  # 계수를 누르는 세기
FIRM = 1000.0  # 깊이의 계수를 누르는 세기. 2024 · 2025년으로 골랐다
ENDS = {"얕게": .2, "깊게": .8}  # 쌓인 날의 깊이 가운데 이 자리


def cold(x):
    """기온이 0°C에서 멀어질수록 1(추움)이나 0(따뜻함)에 가까운 값."""
    return 1 / (1 + np.exp(np.clip(x, -30, 30)))


def one_source(rain, mean, low, before, after):
    """예보 하나. rain은 여섯 시간마다의 강수 넷, before는 전날 밤의 강수, after는 다음 날 최저기온(없으면 그날 평균)."""
    return {"찬양": np.log1p(2 * sum(rain)) * cold(mean - .5), "밤": np.log1p(2 * rain[0] + 2 * before), "저녁양": np.log1p(2 * rain[3]) * cold(after - .5)}


def hints(parts, temps, place):
    """parts는 예보마다 one_source()의 결과(같은 순서의 줄), temps는 최저 · 최고 · 비, place는 지점의 눈 잦기(로그)."""
    x, night = pd.DataFrame(index=temps.index), cold(temps["최저"])
    for n, p in parts.items():
        x[f"{n} 찬양"], x[f"{n} 저녁양"] = np.asarray(p["찬양"]), np.asarray(p["저녁양"])
    wet = x[[f"{n} 찬양" for n in parts]]
    q = (temps["비"] / 100).clip(.005, .995)
    days = temps.index.get_level_values("날짜")
    w = 2 * np.pi * days.dayofyear.to_numpy() / 365.25
    middle = (temps["최저"] + temps["최고"]) / 2
    x["찬평균"], x["찬최소"], x["찬제곱"] = wet.mean(axis=1), wet.min(axis=1), wet.mean(axis=1) ** 2
    x["평균밤"] = np.mean([np.asarray(p["밤"]) for p in parts.values()], axis=0) * night
    x["곳"], x["곳찬"] = place, place * x["찬평균"]
    x["최저"], x["최고"], x["가운데"] = temps["최저"], temps["최고"], middle
    x["비로짓"], x["찬비로짓"] = np.log(q / (1 - q)), q * cold(middle / 1.2)
    return x.assign(s=np.sin(w), c=np.cos(w))


def usual(y, places):
    """지점마다 눈이 쌓이는 날의 잦기를 로그로. 기록이 적은 곳은 전체 평균 쪽으로 당긴다."""
    r = y.groupby(places).agg(["sum", "count"])
    return np.log((r["sum"] + 60 * y.mean()) / (r["count"] + 60))


def apply(x, fit):
    """→ 확률(%)."""
    w = fit.reindex(x.index.get_level_values("며칠 뒤").map(sky_mix.group_of))
    z = w["더할 값"].to_numpy() + (x.to_numpy() * w[x.columns].to_numpy()).sum(axis=1)
    return pd.Series(100 / (1 + np.exp(-z)), x.index)


def usual_depth(y, places, days):
    """지점마다 쌓인 날 깊이의 로그 평균. 며칠 앞선 예보마다 되풀이되는 날은 한 번만 세고, 기록이 적은 곳은 전체 평균 쪽으로 당긴다."""
    t = pd.DataFrame({"y": np.log(y.to_numpy()), "곳": places, "날": days}).drop_duplicates(["곳", "날"])
    r = t.groupby("곳")["y"].agg(["sum", "count"])
    return (r["sum"] + 8 * t["y"].mean()) / (r["count"] + 8), t["y"].mean()


def learn_depth(x, y):
    """눈이 쌓인 줄만 받아 묶음마다 깊이(로그)의 계수 한 줄. 얕게 · 깊게는 빗나간 만큼의 자리다."""
    ahead, rows = x.index.get_level_values("며칠 뒤"), {}
    for name, members in sky_mix.GROUPS.items():
        i = ahead.isin(members)
        v, t = x[i].to_numpy(float), np.log(y[i].to_numpy(float))
        mid, size = v.mean(axis=0), v.std(axis=0) + 1e-9
        z = (v - mid) / size
        w = np.linalg.solve(z.T @ z + FIRM * np.eye(z.shape[1]), z.T @ (t - t.mean())) / size
        add = t.mean() - mid @ w
        rows[name] = [add, *w, *np.quantile(t - add - v @ w, list(ENDS.values()))]
    return pd.DataFrame(rows, index=["더할 값", *x.columns, *ENDS]).T.rename_axis("묶음")


def thick(x, fit):
    """→ 쌓인다면 몇 cm일지의 얕은 쪽과 깊은 쪽."""
    w = fit.reindex(x.index.get_level_values("며칠 뒤").map(sky_mix.group_of))
    z = w["더할 값"].to_numpy() + (x.to_numpy() * w[x.columns].to_numpy()).sum(axis=1)
    return pd.DataFrame({k: np.exp(np.clip(z + w[k].to_numpy(), np.log(DEEP), np.log(60))) for k in ENDS}, x.index)


def learn(x, y):
    """며칠 뒤인지의 묶음마다 계수 한 줄."""
    ahead, rows = x.index.get_level_values("며칠 뒤"), {}
    for name, members in sky_mix.GROUPS.items():
        i = ahead.isin(members)
        rows[name] = sky.logistic(x[i].to_numpy(float), y[i].to_numpy(float), KEEP)
    return pd.DataFrame(rows, index=["더할 값", *x.columns]).T.rename_axis("묶음")


# ---------- 매일 ----------

def live_parts(views):
    """하루 ~ 이레 뒤 순서의 예보들 → 지점 × 며칠 뒤의 one_source()."""
    out = {}
    for n, v in views.items():
        got = []
        for near in sky_mix.rain_cells().values():
            rain, mean, low = [sky.at(v["비"][:, i], near) for i in range(4)], sky.at(v["평균"], near), sky.at(v["최저"], near)
            got.append(one_source(rain, mean, low, np.r_[0, rain[3][:-1]], np.r_[low[1:], mean[-1]]))
        out[n] = {k: np.concatenate([g[k] for g in got]) for k in got[0]}
    return out


def predict(views, temps, days):
    """temps는 spots_sky.py가 낸 (날짜, 지점) 표."""
    on = pd.MultiIndex.from_tuples([(a, s, d) for s in sky_mix.rain_cells() for a, d in zip(sky.DAYS, days)], names=INDEX)
    t = temps[["최저", "최고", "비"]].reindex(pd.MultiIndex.from_arrays([on.get_level_values(2), on.get_level_values(1)])).set_axis(on)
    place = pd.read_csv(PLACES, index_col="지점").reindex(on.get_level_values(1))
    x = hints(live_parts(views), t, place["잦기"].to_numpy())
    p, cm = apply(x, pd.read_csv(FIT, index_col="묶음")), thick(x.assign(깊곳=place["깊이"].to_numpy()), pd.read_csv(DEPTH, index_col="묶음"))
    p = np.minimum(p, t["비"]).where(on.get_level_values(2).month.isin(SEASON)).dropna()  # 비나 눈이 올 확률보다 높을 수는 없다
    return p.rename("쌓임").to_frame().join(cm).droplevel(0).swaplevel().sort_index().rename_axis(["날짜", "지점"])


def with_maps(p, store, day):
    """예보 지도 전체로 본 값(spots_odds.py)을 반 섞는다."""
    try:
        depth, temp, rain = spots_odds.hourly(store, {"dsnw": "적설", "ta": "기온", "rn": "강수"}, day)
        got = spots_odds.forecast(spots_odds.snow_maps(store, day, SEASON), piled(depth, temp, rain), day, sky.DAYS, spots_odds.SNOW)
        print("눈: 예보 지도에서 닮은 날도 찾아 섞음" if got is not None else "눈: 오늘의 예보 지도가 없음")
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        got = print(f"예보 지도로 보지 못함: {e!r}")
    return p.assign(쌓임=spots_odds.blend(p["쌓임"], got))


def piled(depth, temp, rain):
    """→ 날짜 × 지점, DEEP 넘게 새로 쌓였으면 1. 적설을 재지 않는 지점은 뺀다."""
    use = depth.columns[depth.notna().any()]
    new = new_snow(depth[use], temp[use], rain[use])
    return (new >= DEEP).astype(float).where(new.notna())


def new_snow(depth, temp, rain):
    """시간마다의 적설(cm) · 기온 · 강수 → 날마다 새로 쌓인 깊이.

    자동 관측이라 눈이 올 수 없는 날에도 값이 튄다(2026-11-05 성산 2.9cm, 그날 최저 14.8°C). 그래서 최저기온이 3°C를 넘거나 전날부터 비나 눈이 전혀 없던 날은 0으로 본다."""
    seen = temp.notna()
    before, after = depth.ffill(limit=72), depth.bfill(limit=72)  # 깊이 쌓여 있다가 값이 비고 다시 나타나면 그사이에도 쌓여 있던 것이다
    depth = depth.fillna(np.minimum(before, after).where((before >= 5) & (after >= 5)))
    s, fell = depth.fillna(0).where(seen), rain.reindex_like(temp).fillna(0).resample("D").sum()
    new = (s.resample("D").max() - s.resample("D").last().shift(1).fillna(0)).clip(lower=0)
    return new.where((temp.resample("D").min() <= 3) & (fell + fell.shift(1).fillna(0) > 0), 0).where(seen.resample("D").sum() >= 20)


def score(store):
    """어제까지의 예상을 실제와 견준다. 며칠 뒤마다 하루 한 줄."""
    names, rows, got = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"], [], {}
    for path in sorted((store / "raw" / "kma_asos").glob("*.jsonl"))[-10:]:
        for line in path.read_text(encoding="utf-8").splitlines():
            for st in json.loads(line)["stations"]:
                got |= {(r["tm"], names.get(str(st["stnId"]))): (r["ta"], r.get("dsnw"), r.get("rn")) for r in st.get("items", [])}
    if not got:
        return pd.DataFrame()
    t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=["ta", "dsnw", "rn"]).apply(pd.to_numeric, errors="coerce")
    ta, depth, rain = (t[c].unstack().rename(index=pd.Timestamp).sort_index().asfreq("h") for c in t)
    real = new_snow(depth, ta, rain)
    often = np.exp(pd.read_csv(PLACES, index_col="지점")["잦기"])  # 지점마다 눈이 쌓이는 날의 비율. 예보 없이 이것만 말했을 때와 나란히 적는다
    for f in sorted((store / "forecast" / "snow").glob("20*.csv")):
        p, made = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            q = t["쌓임"]
            if d in real.index[1:]:
                r = real.loc[d].reindex(q.index.get_level_values(1)).to_numpy()
                ok = ~np.isnan(r)
                if ok.sum() > 50:
                    y, v = r[ok] >= DEEP, q.to_numpy()[ok]
                    rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "지점 수": int(ok.sum()), "쌓인 곳": int(y.sum()), "말한 확률의 합": round(v.sum() / 100, 1), "절반 넘게 말한 곳": int((v >= 50).sum()), "그 가운데 쌓인 곳": int(y[v >= 50].sum()), "확률 점수": round(((v / 100 - y) ** 2).mean(), 4),
                                 **({"깊이가 말한 사이에 든 곳": int(((r[ok] >= t["얕게"].to_numpy()[ok]) & (r[ok] <= t["깊게"].to_numpy()[ok]))[y].sum())} if "깊게" in t else {}),
                                 "보통 때로 말했다면": round(((often.reindex(q.index.get_level_values(1)).fillna(often.mean()).to_numpy()[ok] - y) ** 2).mean(), 4)})
    return pd.DataFrame(rows)


def run(store, day, only_score=False):
    folder = store / "forecast" / "snow"
    path = folder / f"{day:%Y-%m-%d}.csv"
    if not path.exists() and not only_score:
        first = day - pd.Timedelta(days=1)
        days = pd.DatetimeIndex([first + pd.Timedelta(days=a) for a in sky.DAYS])
        if not days.month.isin(SEASON).any():
            return print("눈이 쌓이는 철이 아님")
        temps = pd.read_csv(store / "forecast" / "sky" / path.name, index_col=["날짜", "지점"], parse_dates=["날짜"])
        views = {**sky_mix.download(first, OTHERS), sky_mix.PLAIN: sky.look(sky.download([(first, a) for a in sky.DAYS]))}
        p = with_maps(predict(views, temps, days), store, day).round({"쌓임": 0} | dict.fromkeys(ENDS, 1))
        folder.mkdir(parents=True, exist_ok=True)
        p.astype({"쌓임": int}).to_csv(path, encoding="utf-8")
        print(f"눈이 쌓일 확률: {path.name} · {len(p)}줄")
    if folder.exists() and len(s := score(store)):
        old = store / "forecast" / "snow_scores.csv"
        s = pd.concat([pd.read_csv(old), s]).drop_duplicates(["날짜", "며칠 뒤"], keep="last") if old.exists() else s
        s.sort_values(["날짜", "며칠 뒤"]).to_csv(old, index=False, encoding="utf-8")


# ---------- 다시 구하기 ----------

def past(folder, temps, real):
    """받아 둔 지난 예보들 → (며칠 뒤, 지점, 날짜)마다의 입력 재료 · 기온 · 새로 쌓인 깊이."""
    cells, parts = sky_mix.rain_cells(), {}
    for n in (*OTHERS, sky_mix.PLAIN):
        v, a, d = sky.read_grab(folder) if n == sky_mix.PLAIN else sky_mix.read_grab(folder, n)
        winter = d.month.isin(SEASON) | (d + pd.Timedelta(days=1)).month.isin(SEASON) | (d - pd.Timedelta(days=1)).month.isin(SEASON)
        started = pd.MultiIndex.from_arrays([a[winter], d[winter] - pd.to_timedelta(a[winter], "D")])  # 며칠 뒤 · 예보를 시작한 날
        wide = lambda x: pd.DataFrame(np.column_stack([sky.at(x[winter], c) for c in cells.values()]), started, list(cells)).pipe(lambda t: t[~t.index.duplicated()])  # noqa: B023, E731
        rain, mean, low = [wide(v["비"][:, i]) for i in range(4)], wide(v["평균"]), wide(v["최저"])
        near = lambda t, k: t.reindex(pd.MultiIndex.from_arrays([mean.index.get_level_values(0) + k, mean.index.get_level_values(1)])).set_axis(mean.index)  # noqa: B023, E731
        got = one_source(rain, mean, low, near(rain[3], -1).fillna(0), near(low, 1).fillna(mean))
        day = pd.MultiIndex.from_arrays([mean.index.get_level_values(0), mean.index.get_level_values(1) + pd.to_timedelta(mean.index.get_level_values(0), "D")])
        parts[n] = {k: t.set_axis(day).stack() for k, t in got.items()}
    all_ = pd.DataFrame({(n, k): s for n, p in parts.items() for k, s in p.items()})
    all_.index.names = ["며칠 뒤", "날짜", "지점"]
    t = temps.join(all_.reorder_levels(INDEX).set_axis([f"{n}|{k}" for n, k in all_], axis=1), how="inner")
    t["깊이"] = real.stack().reindex(pd.MultiIndex.from_arrays([t.index.get_level_values("날짜"), t.index.get_level_values("지점")])).to_numpy()
    return t[t.index.get_level_values("날짜").month.isin(SEASON)].dropna()


def tune(folder, temps, real_folder):
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    depth, ta, rain = (pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted(Path(real_folder).glob(f"asos_*_{k}.csv.gz"))]).rename(columns=names) for k in ("적설", "기온", "강수"))
    use = depth.columns[depth.notna().any()]  # 적설을 재지 않는 지점은 뺀다
    t = past(folder, pd.read_csv(temps, parse_dates=["날짜"]).set_index(INDEX), new_snow(depth[use], ta[use], rain[use]))
    parts = {n: {k: t[f"{n}|{k}"] for k in ("찬양", "밤", "저녁양")} for n in (*OTHERS, sky_mix.PLAIN)}
    place, year, y = t.index.get_level_values("지점"), t.index.get_level_values("날짜").year, (t["깊이"] >= DEEP).astype(float)
    p, cm, fell = [], [], (y == 1).to_numpy()

    def deep_hints(x, on):  # on은 배우는 줄
        mean, all_ = usual_depth(t["깊이"][on & fell], place[on & fell], t.index.get_level_values("날짜")[on & fell])
        return x.assign(깊곳=mean.reindex(x.index.get_level_values("지점")).fillna(all_).to_numpy()), mean, all_
    for out in sorted(set(year)):  # 한 해씩 빼고 배워 그해를 맞힌다
        on = year != out
        x = hints(parts, t, usual(y[on], place[on]).reindex(place).to_numpy())
        p.append(np.minimum(apply(x[~on], learn(x[on], y[on])), t["비"][~on]))
        x = deep_hints(x, on)[0]
        cm.append(thick(x[~on], learn_depth(x[on & fell], t["깊이"][on & fell])))
    more = spots_odds.past(spots_odds.snow_maps(months=SEASON), piled(depth, ta, rain), spots_odds.SNOW)
    p = spots_odds.blend(pd.concat(p).reindex(t.index), more) / 100
    ahead, middle = t.index.get_level_values(0), (t["최저"] + t["최고"]) / 2
    plain = (t["비"] >= 50) & (middle < 0)
    rate = y.groupby(ahead).mean()
    s = pd.DataFrame({"쌓인 비율": rate, "점수": 1 - ((p - y) ** 2).groupby(ahead).mean() / (rate * (1 - rate)), "미리 말함": (p[y == 1] >= .5).groupby(level=0).mean(), "말했을 때 쌓임": y[p >= .5].groupby(level=0).mean(),
                      "단순 규칙: 미리 말함": plain[y == 1].groupby(level=0).mean(), "단순 규칙: 말했을 때 쌓임": y[plain].groupby(level=0).mean(), "수": y.groupby(ahead).size()})
    cm = pd.concat(cm).reindex(t.index)[fell]
    for name, hit in (("깊이가 말한 사이", t["깊이"][fell].between(cm["얕게"], cm["깊게"])), ("더 깊음", t["깊이"][fell] > cm["깊게"])):
        s[f"50% 넘게 말하고 쌓인 날: {name}"] = hit[p[fell] >= .5].groupby(level=0).mean()
    print(s.round(3).to_string())
    print(pd.DataFrame({"말한 확률": p, "실제": y, "수": 1}).groupby([ahead > 3, pd.cut(p, [-1, .05, .1, .2, .3, .4, .5, .6, .7, 1])], observed=True).agg({"말한 확률": "mean", "실제": "mean", "수": "sum"}).round(2).to_string())
    s.round(3).to_csv(SCORE, encoding="utf-8")
    often = usual(y, place)
    x = hints(parts, t, often.reindex(place).to_numpy())
    learn(x, y).round(5).to_csv(FIT, encoding="utf-8")
    x, mean, all_ = deep_hints(x, np.ones(len(x), bool))
    learn_depth(x[fell], t["깊이"][fell]).round(5).to_csv(DEPTH, encoding="utf-8")
    pd.DataFrame({"잦기": often, "깊이": mean.reindex(often.index).fillna(all_)}).rename_axis("지점").round(4).to_csv(PLACES, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예상을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--score", action="store_true", help="새로 만들지 않고 채점만")
    ap.add_argument("--tune", help="지난 예보를 받아 둔 폴더")
    ap.add_argument("--temps", help="지난날의 최저 · 최고 · 비 확률(그해를 빼고 낸 것)")
    ap.add_argument("--real", help="asos_history.py가 받아 둔 폴더")
    args = ap.parse_args()
    if args.tune:
        return tune(args.tune, args.temps, args.real)
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    run(args.store, day, args.score)


if __name__ == "__main__":
    main()
