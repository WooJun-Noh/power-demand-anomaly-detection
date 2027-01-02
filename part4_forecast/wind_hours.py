"""하루 안의 바람 · 습도 · 체감온도: 세 시간마다(0시, 3시 … 21시), 지점 97곳, 엿새 뒤까지. 「내일 저녁 바람 세?」 「내일 아침 체감온도」의 답.

- 값은 그 시각과 앞뒤 한 시간씩, 세 시간의 평균이다(매시 10분 평균 바람과 습도). 하루에서 가장 센 바람은 wind_damp.py가 따로 낸다
- 두 가지로 맞혀 반씩 섞는다. 지점마다 가까운 격자의 같은 시각과 앞뒤 시각 예보를 일차식으로 고친 것, 전국의 예보 지도가 닮은 지난 날들로 맞힌 것(spots_map.py 「바람시각」)
- 폭은 지점과 시각마다의 폭에, 철 · 평소보다 센지 · 두 답이 갈린 정도를 더해 그날마다 정한다
- 체감온도는 day_temps.py의 같은 시각 기온과 위의 바람(10~4월)이나 습도(5~9월)로 기상청 식에 따라 셈한다

따로 돌리지 않고 wind_damp.py가 부른다. data 브랜치 forecast/wind/hours/<만든 날>.csv(고치지 않음) · forecast/wind_hour_scores.csv, 화면이 읽는 ask/wind_hours.json에 남긴다.

    python part4_forecast/wind_hours.py --tune wind_all.npz --ai aifs_raw.npz --store store    # 고칠 값과 점수를 다시 구한다(2분쯤). 앞의 것은 wind_damp.py --grab으로 받은 지난 예보
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import evening  # noqa: E402
import sky_mix  # noqa: E402
import spots_map  # noqa: E402
import spots_sky as sky  # noqa: E402
import wind_damp  # noqa: E402

FIT, SCORE = HERE / "wind_hours.npz", HERE / "wind_hours_score.csv"
AT = range(0, 24, 3)
KINDS = ("바람", "습도")
FEEL = "체감"
SPOTS = spots_map.SPOTS
GROUP = {a: i for i, members in enumerate(sky_mix.GROUPS.values()) for a in members}
GAP = {"바람": .1, "습도": 1.}  # 두 답의 차이에 더하는 값. 똑같을 때 로그가 끝없이 작아지지 않게 한다


# ---------- 맞히기 ----------

def hints(x, runs, a):
    """wind_damp.download()의 결과와 며칠 뒤 → (시작한 날, 시각, 지점, 힌트)."""
    out = []
    near = np.array(list(sky_mix.rain_cells().values()))
    before, after = (lambda v: np.concatenate([v[:, :1], v[:, :-1]], axis=1)), (lambda v: np.concatenate([v[:, 1:], v[:, -1:]], axis=1))
    whole = lambda v: np.broadcast_to(v.mean(axis=1, keepdims=True), v.shape)  # noqa: E731
    for v in (x[k][:, a - 1] for k in ("미국", "평균", wind_damp.SMART) if k in x):
        speed, damp, east, north = (g[:, :, near].mean(axis=3) for g in (np.hypot(v[:, :, 0], v[:, :, 1]), v[:, :, 2], v[:, :, 0], v[:, :, 1]))
        for g in (speed, damp):
            out += [g, before(g), after(g), whole(g)]
        out += [east, north]
    season = sky.season(runs + pd.Timedelta(days=a))
    return np.stack([*out, *(np.broadcast_to(s[:, None, None], out[0].shape) for s in season.T)], axis=-1).astype(float)


def level(kind, p):
    return np.log(np.maximum(p, .3)) if kind == "바람" else p / 10


def width_hints(kind, p, usual, gap, days):
    w = 2 * np.pi * np.asarray(days.dayofyear) / 365.25
    more = level(kind, p) - usual
    return np.stack([*(np.broadcast_to(f(w)[:, None, None], p.shape) for f in (np.cos, np.sin)), more, more ** 2, np.log(gap + GAP[kind])], axis=-1)


def mix(line, maps):
    """반씩 섞는다. 지도로 본 값이 없으면 일차식의 값."""
    return np.where(np.isnan(maps), line, (1 - spots_map.SHARE) * line + spots_map.SHARE * maps), np.where(np.isnan(maps), 0, np.abs(line - maps))


def predict(x, run, maps):
    """run에 시작한 예보 → (날짜, 지점) × 「바람 0시」 「바람 0시 폭」 …. maps는 spots_map.forecast()의 결과이거나 None."""
    z, out = np.load(FIT), {}
    fit = z["고침 AI" if wind_damp.SMART in x else "고침"]  # AI 예보를 못 받은 날은 그것 없이 배운 것
    for a in sky.DAYS:
        h, day = hints(x, pd.DatetimeIndex([run]), a), run + pd.Timedelta(days=a)
        for k, kind in enumerate(KINDS):
            w = fit[k, GROUP[a]]
            line = w[..., 0] + (h * w[None, :, :, 1:]).sum(axis=-1)
            names = [f"{kind} {t}시" for t in AT]
            other = np.full(line.shape, np.nan) if maps is None else maps.loc[day].reindex(SPOTS)[names].to_numpy(float).T[None]
            p, gap = mix(line, other)
            s = z["그날"][k, a - 1]
            wide = z["폭"][k] * np.exp(s[0] + width_hints(kind, p, z["평소"][k], gap, pd.DatetimeIndex([day])) @ s[1:])
            p = np.clip(p, *((.1, None) if kind == "바람" else (5, 100)))
            for i, name in enumerate(names):
                for s, v, e in zip(SPOTS, p[0, i], wide[0, i]):
                    out.setdefault((day, s), {}).update({name: v, f"{name} 폭": e})
    return pd.DataFrame(out).T.rename_axis(["날짜", "지점"])


def feels(temp, p, month):
    """그 시각의 기온과 바람이나 습도 → 체감온도. 기온의 차례대로."""
    return wind_damp.chill(temp, p["바람"]) if month in wind_damp.WINTER else wind_damp.muggy(temp, p["습도"])


def sheet(p, temps, day):
    """화면이 읽는 것. temps는 그날의 forecast/sky/ 표(기온의 칸이 없는 날도 있다)."""
    days = p.index.get_level_values(0).unique()
    grid = lambda t, digits: [[None if pd.isna(v) else round(float(v), digits) if digits else round(float(v)) for v in t.loc[d].reindex(SPOTS)] for d in days]  # noqa: E731
    turn = lambda f: [list(v) for v in zip(*(f(t) for t in AT))]  # noqa: E731  시각 × 날 → 날 × 시각
    out = {"만든 날": f"{day:%Y-%m-%d}", "지점": SPOTS, "날": [f"{d:%Y-%m-%d}" for d in days], "시각": list(AT)}
    for kind, digits in zip(KINDS, (1, 0)):
        out[kind] = turn(lambda t: grid(p[f"{kind} {t}시"], digits))  # noqa: B023
        out[f"{kind} 폭"] = turn(lambda t: grid(p[f"{kind} {t}시 폭"], digits))  # noqa: B023
    if {f"{t}시" for t in AT} <= set(temps.columns):
        temps = temps.reindex(p.index)
        month = p.index.get_level_values(0).month
        cold = np.isin(month, wind_damp.WINTER)
        out[FEEL] = turn(lambda t: grid(feels(temps[f"{t}시"], {"바람": p[f"바람 {t}시"]}, 1).where(cold, feels(temps[f"{t}시"], {"습도": p[f"습도 {t}시"]}, 7)), 1))
    s = pd.read_csv(SCORE, index_col=["값", "며칠 뒤"])
    return out | {"빗나감": {k: s.loc[k, "평균 차이"].round(1).tolist() for k in (*KINDS, "추위", "더위")}}


# ---------- 매일 ----------

def path_of(store, day):
    return Path(store) / "forecast" / "wind" / "hours" / f"{day:%Y-%m-%d}.csv"


def run(store, day, x):
    """wind_damp.run()이 받은 예보 x로 낸다. 지도(spots_map.keep · keep_damp)는 이미 남아 있어야 한다."""
    path = path_of(store, day)
    try:
        maps = spots_map.forecast(store, day, ["바람시각"])
    except (OSError, ValueError, KeyError) as e:
        maps = print(f"예보 지도로 보지 못함: {e!r}")
    p = predict(x, day - pd.Timedelta(days=1), maps)
    path.parent.mkdir(parents=True, exist_ok=True)
    p.round(1).to_csv(path, encoding="utf-8")
    publish(store)
    print(f"시간대마다의 바람과 습도: {path.name} · {len(p)}줄 · {'지도 있음' if maps is not None else '지도 없음'}")


def publish(store):
    """화면이 읽는 ask/wind_hours.json을 가장 새 예상으로 다시 적는다. 저녁에 낸 것이면 오늘 치를 앞에 잇는다."""
    store, at = Path(store), ["날짜", "지점"]
    files = sorted(path_of(store, pd.Timestamp("2000-01-01")).parent.glob("20*.csv"))
    if not files:
        return
    p, temps = (evening.join(files, lambda f, k=k: pd.read_csv(store / "forecast" / k / f.name, index_col=at, parse_dates=["날짜"])) for k in ("wind/hours", "sky"))
    (store / "ask").mkdir(exist_ok=True)
    (store / "ask" / "wind_hours.json").write_text(json.dumps(sheet(p, temps, p.index[0][0]), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def score(store):
    """지난 예상을 실제와 견준다. 며칠 뒤 · 값마다 하루 한 줄. 만든 날 전날의 같은 시각과 같다고 했을 때를 나란히 적는다."""
    old_path, rows = Path(store) / "forecast" / "wind_hour_scores.csv", []
    files = sorted(path_of(store, pd.Timestamp("2000-01-01")).parent.glob("20*.csv"))[-9:]
    if not files:
        return
    real = spots_map.real(store)
    for f in files:
        p, made = pd.read_csv(f, index_col=["날짜", "지점"], parse_dates=["날짜"]), pd.Timestamp(f.stem)
        for d, t in p.groupby(level=0):
            for kind in KINDS:
                names = [f"{kind} {h}시" for h in AT]
                if d not in real[names[0]].index:
                    continue
                y, before = (np.stack([real[n].reindex([at]).to_numpy(float)[0] for n in names]) for at in (d, made - pd.Timedelta(days=1)))
                g, e = (t.droplevel(0).reindex(SPOTS)[[n + end for n in names]].to_numpy(float).T for end in ("", " 폭"))
                ok = ~np.isnan(y) & ~np.isnan(g)
                if ok.sum() > 400:
                    rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": (d - made).days, "값": kind, "평균 차이": np.abs(g - y)[ok].mean().round(2), "범위 안": (np.abs(g - y) <= e)[ok].mean().round(3), "전날 그대로라면": np.nanmean(np.abs(before - y)).round(2), "수": int(ok.sum())})
    if rows:
        s = pd.DataFrame(rows)
        if old_path.exists():
            s = pd.concat([pd.read_csv(old_path), s]).drop_duplicates(["날짜", "며칠 뒤", "값"], keep="last")
        s.sort_values(["날짜", "며칠 뒤", "값"]).to_csv(old_path, index=False, encoding="utf-8")


# ---------- 다시 구하기 ----------

def learn(h, y, years, out=None):
    """out인 해를 빼고 구한 일차식 → (값, 묶음, 시각, 지점, 1 + 힌트)."""
    w = np.zeros((len(KINDS), len(sky_mix.GROUPS), len(AT), len(SPOTS), 1 + h[1].shape[-1]))
    for g, members in enumerate(sky_mix.GROUPS.values()):
        use = sorted({max(members[0] - 1, 1), *members})
        x, keep = np.concatenate([h[a] for a in use]), np.concatenate([years[a] for a in use]) != out
        for k, kind in enumerate(KINDS):
            v = np.concatenate([y[kind][a] for a in use])
            for i in range(len(AT)):
                for s in range(len(SPOTS)):
                    ok = keep & ~np.isnan(v[:, i, s])
                    w[k, g, i, s, 0], w[k, g, i, s, 1:] = sky.ridge(x[ok, i, s], v[ok, i, s], 30.0)
    return w


def learn_width(kind, p, gap, e, days, years, out=None):
    """→ (평소, 지점과 시각의 폭, 며칠 뒤마다의 계수). p · gap · e · days · years는 며칠 뒤마다."""
    keep = {a: (years[a] != out)[:, None, None] & ~np.isnan(e[a]) for a in p}
    usual, base = np.nanmean(np.where(keep[1], level(kind, p[1]), np.nan), axis=0), np.nanquantile(np.where(keep[1], e[1], np.nan), .9, axis=0)
    w = []
    for a in p:
        i = np.flatnonzero(keep[a].ravel())
        i = i[::max(1, len(i) // 20000)]
        w.append(sky_mix.quantile(width_hints(kind, p[a], usual, gap[a], days[a]).reshape(-1, 5)[i], np.log(e[a] / base + 1e-3).ravel()[i], .9))
    return usual, base, np.array(w)


def tune(file, ai, store):
    z = np.load(file)
    x, runs = {"미국": z["gfs"], "평균": z["gefs"]}, pd.DatetimeIndex(z["runs"])
    plain = runs, {a: hints(x, runs, a) for a in sky.DAYS}
    r = np.load(ai)
    runs = runs.intersection(pd.DatetimeIndex(r["runs"]))
    i, j = plain[0].get_indexer(runs), pd.DatetimeIndex(r["runs"]).get_indexer(runs)
    x = {k: v[i] for k, v in x.items()} | {wind_damp.SMART: wind_damp.three_hours(*(r["x"][j][:, :, c] for c in (0, 2, 3, 4)))}
    days = {a: runs + pd.Timedelta(days=a) for a in sky.DAYS}
    years, h = {a: np.asarray(d.year) for a, d in days.items()}, {a: hints(x, runs, a) for a in sky.DAYS}
    real = spots_map.real(store)
    seen = lambda name, d: np.stack([real[f"{name}{t}시"].reindex(d)[SPOTS].to_numpy(float) for t in AT], axis=1)  # noqa: E731
    y = {k: {a: seen(f"{k} ", d) for a, d in days.items()} for k in KINDS}
    maps = spots_map.past(store, ["바람시각", "기온"])
    of = lambda name, a: np.stack([maps[f"{name}{t}시"].loc[a].reindex(days[a])[SPOTS].to_numpy(float) for t in AT], axis=1)  # noqa: E731
    line = {k: {a: np.full(y[k][a].shape, np.nan) for a in days} for k in KINDS}
    for year in sorted(set(years[1])):
        w = learn(h, y, years, year)
        for a in days:
            on = years[a] == year
            for k, kind in enumerate(KINDS):
                line[kind][a][on] = w[k, GROUP[a], ..., 0] + (h[a][on] * w[k, GROUP[a]][None, ..., 1:]).sum(axis=-1)
    guess, widths, rows = {}, [], {}
    for kind in KINDS:
        got = {a: mix(line[kind][a], of(f"{kind} ", a)) for a in days}
        p, gap = ({a: v[i] for a, v in got.items()} for i in range(2))
        e = {a: np.abs(p[a] - y[kind][a]) for a in days}
        guess[kind] = p
        for year in sorted(set(years[1])):
            usual, base, w = learn_width(kind, p, gap, e, days, years, year)
            for a in (1, 4, 7):
                on = (years[a] == year)[:, None, None] & ~np.isnan(e[a])
                new, one = base * np.exp(w[a - 1, 0] + width_hints(kind, p[a], usual, gap[a], days[a]) @ w[a - 1, 1:]), np.nanquantile(e[a][years[a] != year], .9)
                points = [(2 * v + 20 * np.maximum(e[a] - v, 0))[on].mean() for v in (np.full(new.shape, one), new)]
                print(f"{kind} {year}년 {a}일 뒤: 폭의 점수 {points[0]:.2f} → {points[1]:.2f}, 든 비율 {(e[a] <= new)[on].mean():.1%}")
        widths.append(learn_width(kind, p, gap, e, days, years))
        for a in days:
            rows[kind, a] = score_row(e[a], usual_of(y[kind][a], days[a]) - y[kind][a])
    for name, kind, months, how in (("추위", "바람", wind_damp.WINTER, wind_damp.chill), ("더위", "습도", wind_damp.SUMMER, wind_damp.muggy)):
        flat = lambda t, v: how(pd.Series(t.ravel()), pd.Series(v.ravel())).to_numpy().reshape(t.shape)  # noqa: E731, B023
        for a in days:
            on = np.isin(days[a].month, months)
            r = flat(seen("세 시간 ", days[a]), y[kind][a])
            rows[name, a] = score_row(np.abs(flat(of("", a), guess[kind][a]) - r)[on], (usual_of(r, days[a]) - r)[on])
    s = pd.DataFrame(rows).T.rename_axis(["값", "며칠 뒤"]).round(3)
    print(s.to_string())
    s.to_csv(SCORE, encoding="utf-8")
    usual, base, w = (np.array(v) for v in zip(*widths))
    fit = learn(h, y, years)
    runs, h = plain
    y, years = {k: {a: seen(f"{k} ", runs + pd.Timedelta(days=a)) for a in sky.DAYS} for k in KINDS}, {a: np.asarray((runs + pd.Timedelta(days=a)).year) for a in sky.DAYS}
    np.savez_compressed(FIT, **{"고침 AI": fit.astype("f4"), "고침": learn(h, y, years).astype("f4"), "평소": usual.astype("f4"), "폭": base.astype("f4"), "그날": w.astype("f4")})


def usual_of(y, days):
    """그해를 뺀 다른 해들의 그달 그 시각 평균."""
    out = np.full(y.shape, np.nan)
    for m in range(1, 13):
        for year in set(days.year):
            on = days.month == m
            out[on & (days.year == year)] = np.nanmean(y[on & (days.year != year)], axis=0)
    return out


def score_row(e, other):
    return {"평균 차이": np.nanmean(e), "폭": np.nanquantile(e, .9), "그달 그 시각 평균이라면": np.nanmean(np.abs(other)), "수": int((~np.isnan(e)).sum())}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tune", required=True, help="wind_damp.py --grab으로 받은 지난 예보 파일")
    ap.add_argument("--ai", required=True, help="받아 둔 AI 예보(aifs_raw.npz)")
    ap.add_argument("--store", required=True, help="data 브랜치를 연 폴더")
    args = ap.parse_args()
    tune(args.tune, args.ai, args.store)
