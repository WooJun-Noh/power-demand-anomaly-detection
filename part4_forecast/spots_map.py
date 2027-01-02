"""지점 97곳의 기온 · 체감온도 · 비 확률 · 바람 · 습도를, 전국의 예보 지도를 통째로 보고 맞힌다(커널 회귀).

sky_mix.py와 day_temps.py는 지점마다 가장 비슷한 격자 셋의 예보만 보고 일차식으로 고친다. 이 모델은 네 예보(미국 · 유럽 · 미국 평균 · 유럽 AI)를
전국 36칸의 지도로 보고, 오늘의 지도와 닮은 지난 날들에 그 지점이 실제로 어땠는지를 닮은 만큼 무게를 두고 평균한다. 찬 공기가 어느 쪽에서
오는지, 비가 어디에 걸쳐 있는지처럼 격자 셋으로는 안 보이는 것을 본다. 배우는 방식이 달라 다르게 틀리므로 앞의 값과 반씩 섞는다(README).

바람과 습도에는 바람 · 습도의 지도(미국 · 미국 평균)도 함께 본다. 기온과 비에는 넣어도 거의 나아지지 않아 넣지 않는다.

지난 지도는 spots_map.npz와 spots_damp.npz에 있고, 날마다 받은 지도는 data 브랜치 forecast/maps/(<날짜>.npz, damp_<날짜>.npz)에 더해진다. 답(실제 관측)은 history/와 raw/에서 읽는다.
그래서 날이 갈수록 배울 날이 저절로 늘어난다.

    python part4_forecast/spots_map.py --build 폴더                       # 지난 지도 묶음 둘을 다시 만든다. 폴더는 sky_mix.py --tune과 같은 것에 wind.npz(wind_damp.py --grab)를 더한 것
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import sky_mix  # noqa: E402
import spots_sky as sky  # noqa: E402
from spots_ahead import LONS  # noqa: E402

FILE, DAMP = HERE / "spots_map.npz", HERE / "spots_damp.npz"
SHARE = .5  # 이 모델의 몫. 나머지는 앞의 값
ORDER = (sky_mix.PLAIN, *sky_mix.SOURCES)
FIELDS = ["평균", "폭", "움직임", "비0", "비1", "비2", "비3"]
SCALE = np.array([10, 10, 10, 100, 100, 100, 100])[:, None]  # 정수로 담을 때 곱하는 값
EMPTY = -32768  # AI 예보가 없는 날의 그 자리
CELLS = sorted({c for v in sky_mix.rain_cells().values() for c in v})[::2]
DAMP_FIELDS = ["습도", "습도", "바람", "바람", "방향", "방향"]  # 하루 평균 · 최저 습도, 가장 센 · 평균 바람, 동서 · 남북
SPOTS = list(sky_mix.rain_cells())
MEAN, COLD, HOT = "평균", "최저 체감", "최고 체감"
TEMPS = [MEAN, "최저", "최고", *sky.CLOCK, sky.MORNING]
RAIN = ["비", *sky.PARTS]
WINDS = ["최대 바람", "습도", "최저 습도"]
HOURLY = [f"{k} {h}시" for k in ("바람", "습도") for h in range(0, 24, 3)]  # wind_hours.py가 쓰는 것
WINTER, SUMMER = (10, 11, 12, 1, 2, 3, 4), (5, 6, 7, 8, 9)
# 묶음마다: 지도에서 무엇이 닮아야 하는지의 무게, 곧게 늘고 주는 관계의 몫, 우연으로 볼 몫. 2024 · 2025년으로 골랐다
WARM = {"평균": 3., "폭": 1., "움직임": .4, "비": .6, "때": 0., "계절": .2}
SETS = {"기온": (TEMPS, WARM, 1., 3.), "비": (RAIN, {"평균": 1., "폭": 1., "움직임": .5, "비": 2., "때": 2., "계절": .3}, .1, 3.),
        COLD: ([COLD], WARM | {"때": .6}, 1., 3.), HOT: ([HOT], WARM | {"때": .6}, 1., 3.),
        "바람": (WINDS, {"평균": .6, "폭": .6, "움직임": 0., "비": .6, "때": 0., "계절": .3, "습도": 1., "바람": 1., "방향": 1.}, .1, 2.)}
SETS["비시각"] = ([f"비 {h}시" for h in range(0, 24, 3)], *SETS["비"][1:])  # rain_hours.py가 쓰는 것
SETS["바람시각"] = (HOURLY, *SETS["바람"][1:])
SEASON = {COLD: WINTER, HOT: SUMMER}
WIDE = .1  # 얼마나 닮아야 닮은 것으로 치나


# ---------- 지도 ----------

def pack(first, more):
    """spots_sky.look() 모양의 네 예보 → (줄, 예보 넷, 칸 일곱, 격자 36). 정수. AI 예보를 못 받은 날은 셋이다."""
    out, have = [], {sky_mix.PLAIN: first, **more}
    for v in (have[n] for n in ORDER if n in have):
        out.append(np.stack([v["평균"], v["최고"] - v["최저"], v[sky.CLOCK[-1]] - v[sky.CLOCK[0]], *(np.log1p(v["비"][:, i]) for i in range(4))], axis=1)[:, :, CELLS])
    return np.round(np.stack(out, axis=1) * SCALE).astype("i2")


def keep(store, day, first, more):
    """오늘 만든 지도(하루 ~ 이레 뒤)를 남긴다."""
    path = Path(store) / "forecast" / "maps" / f"{day:%Y-%m-%d}.npz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, x=pack(first, more))
    return path


def pack_damp(x):
    """wind_damp.download()의 결과 → (시작한 날, 며칠 뒤, 예보 둘, 칸 여섯, 격자 36). 정수."""
    out = []
    for v in (x["미국"], x["평균"]):
        v = v[..., CELLS]
        wind, damp = np.hypot(v[:, :, :, 0], v[:, :, :, 1]), v[:, :, :, 2]
        out.append(np.stack([damp.mean(axis=2), damp.min(axis=2), wind.max(axis=2) * 10, wind.mean(axis=2) * 10, v[:, :, :, 0].mean(axis=2) * 10, v[:, :, :, 1].mean(axis=2) * 10], axis=2))
    return np.round(np.stack(out, axis=2)).astype("i2")


def keep_damp(store, day, x):
    path = Path(store) / "forecast" / "maps" / f"damp_{day:%Y-%m-%d}.npz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, x=pack_damp(x)[0])
    return path


def damp_of(ahead, days, store=None):
    """load()의 줄마다의 바람 · 습도 지도(줄, 예보 둘, 칸 여섯, 격자). 없는 날은 빈 값."""
    z = np.load(DAMP)
    made = dict(zip(z["runs"], z["x"]))
    for f in sorted((Path(store) / "forecast" / "maps").glob("damp_20*.npz")) if store else []:
        run = pd.Timestamp(f.stem[5:]) - pd.Timedelta(days=1)
        made.setdefault(f"{run:%Y-%m-%d}", np.load(f)["x"])
    none = np.full(z["x"].shape[1:], np.nan)
    runs = (days - pd.to_timedelta(ahead, unit="D")).strftime("%Y-%m-%d")
    return np.stack([made.get(r, none)[a - 1] for r, a in zip(runs, ahead)]).astype(float)


def load(store=None, day=None, smart=True):
    """→ (지도, 며칠 뒤, 날짜). 묶음에 든 것과 day까지 날마다 더해진 것. AI 예보가 없는 날은 뺀다. day에 그것을 못 받았거나 smart가 거짓이면 모든 날을 나머지 셋만으로 본다."""
    z = np.load(FILE)
    x, runs = [z["x"]], [pd.DatetimeIndex(z["runs"])]
    today = Path(store) / "forecast" / "maps" / f"{day:%Y-%m-%d}.npz" if store else None
    n = len(ORDER) - 1 if not smart else np.load(today)["x"].shape[1] if today and today.exists() else len(ORDER)
    have = (x[0][:, :, :n] != EMPTY).all(axis=(1, 2, 3, 4))
    x[0], known, runs[0] = x[0][have][:, :, :n], set(runs[0]), runs[0][have]
    for f in sorted((Path(store) / "forecast" / "maps").glob("20*.npz")) if store else []:
        run = pd.Timestamp(f.stem) - pd.Timedelta(days=1)
        if run not in known and pd.Timestamp(f.stem) <= day:
            new = np.load(f)["x"][:, :n]
            if new.shape[1] < n:  # AI 예보가 없는 날. 2027-01-02까지의 것은 묶음에 이미 들어 있다
                continue
            x.append(new[None])
            runs.append(pd.DatetimeIndex([run]))
    x, runs = np.concatenate(x), runs[0].append(runs[1:])
    ahead = np.tile(list(sky.DAYS), len(runs))
    return x.reshape(-1, *x.shape[2:]) / SCALE, ahead, runs.repeat(len(sky.DAYS)) + pd.to_timedelta(ahead, unit="D")


def base_of(x):
    """지점마다 가장 가까운 격자의 하루 평균기온(네 예보의 평균). 여기서 얼마나 다른지를 배운다."""
    at = lambda c: np.array(divmod(c, len(LONS)))  # noqa: E731
    near = [int(np.argmin([((at(c) - at(near[0])) ** 2).sum() for c in CELLS])) for near in sky_mix.rain_cells().values()]
    return x[:, :, 0][:, :, near].mean(axis=1)


# ---------- 실제 값 ----------

def real(store, end=None):
    """{칸: 날짜 × 지점}. 24시간이 다 있는 날만. 비는 0.1mm 넘게 왔으면 1. history/에 없는 날은 매일 모은 raw/로 채운다."""
    import day_temps
    import wind_damp
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"].to_dict()
    kinds = {"ta": "기온", "ws": "바람", "hm": "습도", "rn": "강수"}
    old = {k: pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted((Path(store) / "history").glob(f"asos_*_{v}.csv.gz"))]).rename(columns=names) for k, v in kinds.items()}
    last, got = old["ta"].index[-1], {}
    for path in sorted((Path(store) / "raw" / "kma_asos").glob("*.jsonl")):
        if pd.Timestamp(path.stem) < last.normalize() or end is not None and pd.Timestamp(path.stem) > end:
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            for st in json.loads(line)["stations"]:
                for r in st.get("items", []):
                    if "ta" in r:
                        got[r["tm"], names.get(str(st["stnId"]))] = [r.get(k) for k in kinds]
    if got:
        t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=list(kinds)).apply(pd.to_numeric, errors="coerce")
        for k in kinds:
            new = t[k].unstack().rename(index=pd.Timestamp).sort_index()
            old[k] = pd.concat([old[k], new[new.index > last]])
    past = old["rn"].reindex(columns=SPOTS).asfreq("h")
    t, wind, damp, wet = ((v[v.index < end] if end is not None else v).reindex(columns=SPOTS).asfreq("h") for v in old.values())
    days = t.resample("D")
    whole = days.count() == 24
    out = {MEAN: days.mean(), "최저": days.min(), "최고": days.max(), sky.MORNING: t[t.index.hour.isin(range(3, 10))].resample("D").min(), "비": wet.fillna(0).resample("D").sum() >= sky.WET}
    out |= {k: t[t.index.hour == int(k[:-1])].pipe(lambda v: v.set_axis(v.index.normalize())) for k in sky.CLOCK}
    out |= {k: wet.fillna(0)[wet.index.hour // 6 == i].resample("D").sum() >= sky.WET for i, k in enumerate(sky.PARTS)}
    fell = past.shift(-1).reindex(wet.index).fillna(0)  # 「1시」의 강수는 0시부터 1시까지 내린 것이라, 세 시간 칸은 한 시간 당겨 센다
    out |= {f"비 {3 * i}시": fell[fell.index.hour // 3 == i].resample("D").sum() >= sky.WET for i in range(8)}
    for name, v in (("바람", wind), ("습도", damp), ("세 시간", t)):  # 그 시각과 앞뒤 한 시간씩의 평균
        v = v.rolling(3, center=True, min_periods=2).mean()
        out |= {f"{name} {h}시": v[v.index.hour == h].pipe(lambda g: g.set_axis(g.index.normalize())) for h in range(0, 24, 3)}
    feel = wind_damp.daily(t, wind, damp)
    return {k: v.astype(float).where(whole) for k, v in out.items()} | {k: feel[k] for k in (COLD, HOT, *WINDS)}


# ---------- 배우고 맞히기 ----------

def _view(x, days, known, weights, damp=None):
    """지도를 배울 날들의 흔들림으로 맞추고 묶음마다의 무게를 곱해 한 줄로 편다."""
    parts = [] if damp is None else [(k, damp[:, i, j]) for i in range(2) for j, k in enumerate(DAMP_FIELDS)]
    for i in range(x.shape[1]):
        wet = x[:, i, 3:]
        maps = {"평균": x[:, i, 0], "폭": x[:, i, 1], "움직임": x[:, i, 2], "비": np.log1p(np.expm1(wet).sum(axis=1)), "때": wet.reshape(len(x), -1)}
        parts += [(k, v) for k, v in maps.items() if weights[k]]
    parts.append(("계절", sky.season(days)))
    return np.hstack([(v - v[known].mean(axis=0)) / (v[known].std(axis=0).mean() + 1e-9) * weights[k] / np.sqrt(v.shape[1]) for k, v in parts])


def solve(z, y, now, straight, noise):
    def close(a, b):
        flat = a @ b.T
        return np.exp(-WIDE * np.maximum((a ** 2).sum(axis=1)[:, None] + (b ** 2).sum(axis=1) - 2 * flat, 0)) + straight * flat
    middle = np.nanmean(y, axis=0)
    return middle + close(now, z) @ np.linalg.solve(close(z, z) + noise * np.eye(len(z)), np.where(np.isnan(y), middle, y) - middle)


def guess(maps, actual, sets, target, use, damp=None):
    """target(며칠 뒤인지 하나의 줄들)을 use인 줄로 배워 맞힌다. 며칠 뒤가 하루 다른 예보도 함께 배운다. → {칸: (줄, 지점)}"""
    x, ahead, days = maps
    a = ahead[target][0]
    near = use & (abs(ahead - a) <= 1)
    out = {}
    for name in sets:
        keys, weights, straight, noise = SETS[name]
        season = np.isin(days.month, SEASON[name]) if name in SEASON else np.ones(len(days), bool)
        now, known = target & season, near & season & days.isin(actual[keys[0]].dropna(how="all").index)
        windy = name.startswith("바람")
        if windy:
            have = ~np.isnan(damp).any(axis=(1, 2, 3))
            season, now, known = have, target & have, known & have
        got = np.full((target.sum(), len(keys), len(SPOTS)), np.nan)
        if now.any():
            on = now | known
            k = known[on]
            z = _view(x[on], days[on], k, weights, damp[on] if windy else None)
            base = base_of(x[on])[:, None] if name == "기온" else np.zeros((on.sum(), 1, 1))
            y = np.stack([actual[c].reindex(days[on])[SPOTS].to_numpy(float) for c in keys], axis=1) - base
            p = solve(z[k], y[k].reshape(k.sum(), -1), z[now[on]], straight, noise).reshape(-1, len(keys), len(SPOTS)) + base[now[on]]
            got[season[target]] = np.clip(p, 0, 1) * 100 if name.startswith("비") else p
        out |= {c: got[:, i] for i, c in enumerate(keys)}
    return out


def forecast(store, day, sets):
    """day에 만든 지도(keep()이 남긴 것)로 본 하루 ~ 이레 뒤 → (날짜, 지점) × 칸. day보다 앞선 관측만 쓴다."""
    if not (Path(store) / "forecast" / "maps" / f"{day:%Y-%m-%d}.npz").exists():
        return None
    maps, actual = load(store, day), real(store, day)
    x, ahead, days = maps
    made = days - pd.to_timedelta(ahead - 1, unit="D")
    damp = damp_of(ahead, days, store) if any(s.startswith("바람") for s in sets) else None
    out = []
    for a in sky.DAYS:
        target = np.asarray((made == day) & (ahead == a))
        got = guess(maps, actual, sets, target, np.asarray(days < day), damp)
        out.append(pd.DataFrame({k: v[0] for k, v in got.items()}, index=pd.MultiIndex.from_product([days[target], SPOTS], names=["날짜", "지점"])))
    return pd.concat(out)


def blend(t, got):
    """앞의 값 t와 같은 이름의 칸을 반씩 섞는다. 이 모델의 값이 없는 자리는 앞의 값을 둔다."""
    t = t.copy()
    for k in t.columns.intersection(got.columns):
        t[k] = (SHARE * got[k].reindex(t.index) + (1 - SHARE) * t[k]).fillna(t[k])
    return t


def past(store, sets):
    """한 해씩 빼고 배워 그해를 맞힌 값 → {칸: (며칠 뒤, 날짜) × 지점}. 지난 점수를 다시 잴 때만 쓴다."""
    maps, actual = load(), real(store)
    _, ahead, days = maps
    damp, out = damp_of(ahead, days) if any(s.startswith("바람") for s in sets) else None, {}
    for a in sky.DAYS:
        for year in sorted(set(days.year)):
            target = np.asarray((ahead == a) & (days.year == year))
            if not target.any():
                continue
            for k, v in guess(maps, actual, sets, target, np.asarray(days.year != year), damp).items():
                out.setdefault(k, []).append(pd.DataFrame(v, pd.MultiIndex.from_arrays([ahead[target], days[target]], names=["며칠 뒤", "날짜"]), SPOTS))
    return {k: pd.concat(v).sort_index() for k, v in out.items()}


def build(folder):
    """받아 둔 지난 예보들 → spots_map.npz. 이레가 모두 있는 날만. AI 예보만 없는 날은 그 자리를 EMPTY로 둔다."""
    views = {n: sky.read_grab(folder) if n == sky_mix.PLAIN else sky_mix.read_grab(folder, n) for n in ORDER}
    place = {n: {(a, d - pd.Timedelta(days=int(a))): i for i, (a, d) in enumerate(zip(aa, dd))} for n, (_, aa, dd) in views.items()}
    whole = lambda r, names: all((a, r) in place[n] for n in names for a in sky.DAYS)  # noqa: E731
    runs = sorted({r for _, r in place[ORDER[1]] if whole(r, ORDER[:-1])})
    lack = np.repeat([not whole(r, ORDER[-1:]) for r in runs], len(sky.DAYS))
    pick = {n: {k: v[[place[n].get((a, r), 0) for r in runs for a in sky.DAYS]] for k, v in views[n][0].items()} for n in ORDER}
    x = pack(pick[ORDER[0]], {n: pick[n] for n in ORDER[1:]})
    x[lack, -1] = EMPTY
    np.savez_compressed(FILE, x=x.reshape(len(runs), len(sky.DAYS), *x.shape[1:]), runs=np.array([f"{r:%Y-%m-%d}" for r in runs]))
    print(f"지도 {len(runs)}일, {FILE.stat().st_size / 1e6:.1f}MB")
    z = np.load(Path(folder) / "wind.npz")
    np.savez_compressed(DAMP, x=pack_damp({"미국": z["gfs"], "평균": z["gefs"]}), runs=z["runs"])
    print(f"바람 · 습도 지도 {len(z['runs'])}일, {DAMP.stat().st_size / 1e6:.1f}MB")


if __name__ == "__main__" and "--build" in sys.argv:
    build(sys.argv[sys.argv.index("--build") + 1])
