"""세 시간마다 비나 눈이 올 확률: 0~3시, 3~6시 … 21~24시, 지점 97곳, 엿새 뒤까지. 「내일 몇 시에 비 와?」 「언제 그쳐?」의 답.

- 두 가지로 맞혀 반씩 섞는다. 지점 둘레 격자의 예보 강수(미국 예보는 그 세 시간과 앞뒤, 유럽 예보와 미국 평균은 그 여섯 시간과 앞뒤)로 낸 로지스틱 회귀와, 전국의 예보 지도에서 닮은 날 찾기(spots_map.py 「비시각」)
- 관측의 「1시」 강수는 0시부터 1시까지 내린 것이다. 그래서 0~3시는 1 · 2 · 3시의 값을 더한다
- 하루 확률(비 칸)보다 높게 말하지 않는다

따로 돌리지 않고 spots_sky.py가 불러 forecast/sky/<만든 날>.csv에 「비 0시」 … 「비 21시」 칸(%)으로 붙인다. 세 예보 가운데 하나라도 못 받은 날에는 칸이 없다.

    python part4_forecast/rain_hours.py --tune 폴더 --store store  # 고칠 값과 점수를 다시 구한다(5분쯤). 폴더는 sky_mix.py --tune과 같은 것
"""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import sky_mix  # noqa: E402
import spots_sky as sky  # noqa: E402

FIT, SCORE = HERE / "rain_hours.csv", HERE / "rain_hours_score.csv"
AT = range(8)
KEYS = [f"비 {3 * h}시" for h in AT]


def hints(first, more, near, days, h):
    """h번째 세 시간의 재료. first는 GFS 값, more는 sky_mix.download()의 결과."""
    more = sky_mix.filled(more)
    part, threes = h // 2, first["비 세 시간"]
    out = [sky.rain_hints(v["비"][:, part], near, days) for v in (*more.values(), first)]
    out += [sky.rain_hints(threes[:, i], near, days)[:, :6] for i in (h, h - 1, h + 1) if i in AT]
    out += [np.log1p(2 * v["비"][:, i][:, near]).mean(axis=1)[:, None] for v in more.values() for i in (part - 1, part + 1) if i in range(4)]
    return np.concatenate(out, axis=1).astype(float)


def chance(w, x):
    return 100 / (1 + np.exp(-(w[..., 0] + (x * w[..., 1:]).sum(axis=-1))))


def add(t, first, more, days):
    """하루 ~ 이레 뒤의 표 t에 KEYS 칸을 붙인다."""
    fit = pd.read_csv(FIT, index_col=["며칠 뒤", "칸"])
    cells, out = sky_mix.rain_cells(), {}
    for h, key in enumerate(KEYS):
        w = fit.loc[[(a, key) for a in sky.DAYS]].to_numpy()
        out[key] = pd.DataFrame({s: (lambda x: chance(w[:, :1 + x.shape[1]], x))(hints(first, more, near, days, h)) for s, near in cells.items()}, index=days).stack()
    return t.join(pd.DataFrame(out).rename_axis(["날짜", "지점"]))


def tidy(t):
    """하루 확률보다 높지 않게."""
    return t.assign(**t[KEYS].clip(0, t["비"], axis=0)) if KEYS[0] in t else t


# ---------- 다시 구하기 ----------

def fit_one(job):
    """→ (며칠 뒤, 칸, 한 해씩 빼고 맞혀 본 확률, 모두로 구한 계수)."""
    a, key, x, y, year = job
    seen, p = ~np.isnan(y), np.full(len(y), np.nan)
    for out in sorted(set(year)):
        p[year == out] = chance(sky.logistic(x[seen & (year != out)], y[seen & (year != out)]), x[year == out])
    return a, key, p, sky.logistic(x[seen], y[seen])


def usual(y, month, year):
    """다른 해들의 그달 그 시각에 비가 오던 비율(%)."""
    g = pd.DataFrame({"y": y, "m": month, "r": year}).groupby(["m", "r"])["y"].agg(["sum", "count"])
    left = g.groupby("m").transform("sum") - g
    return 100 * (left["sum"] / left["count"]).reindex(pd.MultiIndex.from_arrays([month, year])).to_numpy()


def tune(folder, store):
    import spots_map
    real, maps = spots_map.real(store), spots_map.past(store, ["비시각"])
    views = {sky_mix.PLAIN: sky.read_grab(folder), **{k: sky_mix.read_grab(folder, k) for k in sky_mix.SOURCES}}
    place = {n: {(a, d): i for i, (a, d) in enumerate(zip(aa, dd))} for n, (_, aa, dd) in views.items()}
    cells, rows, scores = sky_mix.rain_cells(), {}, {}
    with ProcessPoolExecutor() as pool:
        for a in sky.DAYS:
            days = pd.DatetimeIndex(sorted(d for x, d in place[sky_mix.PLAIN] if x == a and d in real[KEYS[0]].index and all((a, d) in p for p in place.values())))
            got = {n: {k: v[k][[place[n][a, d] for d in days]] for k in ("비", "비 세 시간") if k in v} for n, (v, *_) in views.items()}
            first, flat = got.pop(sky_mix.PLAIN), lambda t: np.concatenate([t[s].reindex(days).to_numpy(float) for s in cells])  # noqa: B023
            year, month, out = np.tile(days.year, len(cells)), np.tile(days.month, len(cells)), []
            jobs = ((a, key, np.concatenate([hints(first, got, near, days, h) for near in cells.values()]), flat(real[key]), year) for h, key in enumerate(KEYS))
            for _, key, p, w in pool.map(fit_one, jobs):
                rows[a, key], m, y = w, flat(maps[key].loc[a]), flat(real[key])
                out.append(pd.DataFrame({"칸": key, "곳과 날": np.arange(len(y)), "해": year, "실제": y, "확률": np.where(np.isnan(m), p, (p + m) / 2), "그맘때": usual(y, month, year)}))
            d = pd.concat(out).dropna()
            miss = lambda k: ((d[k] / 100 - d["실제"]) ** 2)  # noqa: E731, B023
            wide = {k: d.pivot(index="곳과 날", columns="칸", values=k)[KEYS].dropna() for k in ("실제", "확률")}
            y, p = (wide[k].loc[wide["실제"].index.intersection(wide["확률"].index)].to_numpy() for k in ("실제", "확률"))
            on = (p.max(axis=1) >= 50) & (y.sum(axis=1) > 0)
            sure = d["확률"] >= 50
            scores[a] = {"확률 점수": miss("확률").mean(), "그맘때라면": miss("그맘때").mean(), **{f"{r}년": v for r, v in miss("확률").groupby(d["해"]).mean().items()},
                         "절반 넘게 말한 칸에 온 비율": d.loc[sure, "실제"].mean(), "온 칸을 절반 넘게 말한 비율": (sure & (d["실제"] > 0)).sum() / d["실제"].sum(),
                         "가장 높다고 한 칸에 온 비율": y[on, p[on].argmax(axis=1)].mean(), "그런 날 아무 칸이나": y[on].mean(), "수": len(d)}
            print(a, {k: round(float(v), 4) for k, v in scores[a].items()}, flush=True)
            print(d.groupby(pd.cut(d["확률"], range(0, 101, 10)), observed=True)["실제"].mean().round(2).tolist())
    pd.DataFrame.from_dict(rows, orient="index").set_index(pd.MultiIndex.from_tuples(rows, names=["며칠 뒤", "칸"])).round(4).to_csv(FIT, encoding="utf-8")
    pd.DataFrame(scores).T.rename_axis("며칠 뒤").round(4).astype({"수": int}).to_csv(SCORE, encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tune", required=True, help="받아 둔 지난 예보 폴더")
    ap.add_argument("--store", required=True, help="data 브랜치를 연 폴더")
    args = ap.parse_args()
    tune(args.tune, args.store)
