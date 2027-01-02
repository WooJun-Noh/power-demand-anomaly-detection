"""안개가 낄 확률과 눈이 쌓일 확률을, 가까운 격자 몇 개가 아니라 전국 예보 지도를 통째로 보고 맞힌다. fog_ahead.py와 snow_ahead.py가 부른다.

- 오늘의 지도와 닮은 지난 날들을 찾아, 그날 지점마다 안개가 끼었는지(눈이 쌓였는지)를 닮은 만큼 무게를 두고 셈한다(커널 회귀, spots_map.py와 같은 셈)
- 안개는 미국 예보의 새벽 0 · 3 · 6 · 9시 지도(시정, 기온과 이슬점의 차이, 바람, 낮은 구름 …), 눈은 세 예보의 비와 기온 지도에 바람 · 습도 지도를 더한 것
- 배우는 방식이 달라 다르게 틀리므로 앞의 값과 반씩 섞는다. 수치는 README의 「안개와 눈도 예보 지도로」

지난 안개 지도는 fog_maps.npz, 눈은 spots_map.npz와 spots_damp.npz에 있다. 날마다 받은 안개 지도는 data 브랜치 forecast/maps/fog_<날짜>.npz에 더해진다.

    python part4_forecast/spots_odds.py --build 폴더      # fog_maps.npz를 다시 만든다. 폴더는 fog_ahead.py --grab이 쓴 것
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import spots_map  # noqa: E402
import spots_sky as sky  # noqa: E402

FILE = HERE / "fog_maps.npz"
SHARE, STRAIGHT, NOISE = .5, .1, 1.  # 섞는 몫 · 곧게 늘고 주는 관계의 몫 · 우연으로 볼 몫. 2024 · 2025년으로 골랐다
FOG_DAYS = (1, 2, 3)
# 안개 지도의 칸마다 담을 범위. 254칸으로 나눠 한 바이트에 담는다
FOG = {"시정": (1.3, 4.6), "포화": (-1, 30), "동서": (-25, 25), "남북": (-25, 25), "구름": (0, 100), "위습도": (0, 100), "역전": (-25, 20), "땅": (-25, 30), "섞임": (2, 9), "이슬": (238, 304)}
SNOW = {"찬비": 1., "찬때": 1., "추위": .5, "평균": .3, "계절": .3, "방향": 1., "습도": .5, "바람": .5}
EMPTY = 255


# ---------- 안개 지도 ----------

def pack_fog(x):
    """fog_ahead.one()을 쌓은 (…, 시각 넷, 칸 열, 격자) → (…, 시각 넷, FOG, 격자 36). 한 바이트 정수, 빈 값은 255."""
    u, v, up, damp, mix, see, skin, air, dew, cloud = np.moveaxis(np.asarray(x, float)[..., spots_map.CELLS], -2, 0)
    t = np.stack([np.log10(np.clip(see, 20, None)), air - dew, u, v, cloud, damp, up - air, skin - air, np.log(np.clip(mix, 10, None)), dew], axis=-2)
    lo, hi = (np.array(q, float)[:, None] for q in zip(*FOG.values()))
    out = np.round((np.clip(t, lo, hi) - lo) / (hi - lo) * 254)
    return np.where(np.isnan(out), EMPTY, out).astype("u1")


def keep_fog(store, day, x):
    path = Path(store) / "forecast" / "maps" / f"fog_{day:%Y-%m-%d}.npz"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(path, x=pack_fog(x))
    return path


def fog_maps(store=None, day=None):
    """→ ({이름: (줄, 칸)}, 며칠 뒤, 날짜). 빈 값이 있는 줄은 뺀다."""
    z = np.load(FILE)
    made = {pd.Timestamp(str(r)): v for r, v in zip(z["runs"], z["x"])}
    for f in sorted((Path(store) / "forecast" / "maps").glob("fog_20*.npz")) if store else []:
        if (d := pd.Timestamp(f.stem[4:])) <= day:
            made.setdefault(d - pd.Timedelta(days=1), np.load(f)["x"])
    x, ahead = np.concatenate(list(made.values())), np.tile(FOG_DAYS, len(made))
    days = pd.DatetimeIndex(list(made)).repeat(len(FOG_DAYS)) + pd.to_timedelta(ahead, unit="D")
    ok = (x != EMPTY).all(axis=(1, 2, 3))
    x, ahead, days = x[ok], ahead[ok], days[ok]
    v = {k: x[:, :, i].reshape(len(x), -1) / 254 * (hi - lo) + lo for i, (k, (lo, hi)) in enumerate(FOG.items())}
    east, north = v.pop("동서"), v.pop("남북")
    return v | {"바람": np.hypot(east, north), "방향": np.hstack([east, north]), "계절": sky.season(days)}, ahead, days


# ---------- 눈 지도 ----------

def snow_maps(store=None, day=None, months=range(1, 13)):
    """눈이 쌓이는 철의 줄만. 비는 추운 곳에 내리는 만큼만 센다. 바람 · 습도 지도가 없는 날은 그 칸을 평균으로 둔다."""
    x, ahead, days = spots_map.load(store, day, smart=False)  # AI 예보를 더하면 그것이 없는 2025년 1 · 2월을 못 배워 나빠졌다
    on = days.month.isin(months)
    x, ahead, days = x[on], ahead[on], days[on]
    flat = lambda t: t.reshape(len(x), -1)  # noqa: E731
    damp = spots_map.damp_of(ahead, days, store)
    damp = np.where(np.isnan(damp), np.nanmean(damp, axis=0), damp)
    rain, mean = np.expm1(x[:, :, 3:]), x[:, :, 0]
    cold = 1 / (1 + np.exp(np.clip(mean - .5, -30, 30)))
    return {"찬비": flat(np.log1p(2 * rain.sum(axis=2)) * cold), "찬때": flat(np.log1p(2 * rain) * cold[:, :, None]), "추위": flat(cold), "평균": flat(mean), "계절": sky.season(days),
            "방향": flat(damp[:, :, 4:6]), "습도": flat(damp[:, :, 0]), "바람": flat(damp[:, :, 3])}, ahead, days


# ---------- 배우고 맞히기 ----------

def guess(maps, real, target, use, weights=None):
    """real은 날짜 × 지점의 0 · 1(모르면 빈 값). target(며칠 뒤인지 하나의 줄들)을 use인 줄로 배워 맞힌다. 며칠 뒤가 하루 다른 예보도 함께 배운다. → (줄, 지점) 확률(%)"""
    v, ahead, days = maps
    y = real.reindex(days).to_numpy(float)
    k = use & (abs(ahead - ahead[target][0]) <= 1) & ~np.isnan(y).all(axis=1)
    z = np.hstack([(t - t[k].mean(axis=0)) / (t[k].std(axis=0).mean() + 1e-9) * (weights or {}).get(name, 1.) / np.sqrt(t.shape[1]) for name, t in v.items()])
    return np.clip(spots_map.solve(z[k], y[k], z[target], STRAIGHT, NOISE), 0, 1) * 100


def forecast(maps, real, day, leads, weights=None):
    """day에 만든 지도로 본 것 → (날짜, 지점) 확률(%). day보다 앞선 관측만 쓴다. 오늘의 지도가 없으면 None."""
    _, ahead, days = maps
    made, out = days - pd.to_timedelta(ahead - 1, unit="D"), []
    for a in leads:
        target = np.asarray((made == day) & (ahead == a))
        if target.any():
            out.append(pd.Series(guess(maps, real, target, np.asarray(days < day), weights)[0], pd.MultiIndex.from_product([days[target], real.columns], names=["날짜", "지점"])))
    return pd.concat(out) if out else None


def past(maps, real, weights=None):
    """한 해씩 빼고 배워 그해를 맞힌 값 → (며칠 뒤, 지점, 날짜). 지난 점수를 다시 잴 때만 쓴다."""
    _, ahead, days = maps
    out = []
    for a in sorted(set(ahead)):
        for year in sorted(set(days.year)):
            target = np.asarray((ahead == a) & (days.year == year))
            if target.any():
                p = pd.DataFrame(guess(maps, real, target, np.asarray(days.year != year), weights), days[target], real.columns).stack()
                out.append(pd.Series(p.to_numpy(), pd.MultiIndex.from_arrays([np.full(len(p), a), p.index.get_level_values(1), p.index.get_level_values(0)], names=["며칠 뒤", "지점", "날짜"])))
    return pd.concat(out)


def blend(p, got, share=SHARE):
    """이 모델의 값이 없는 자리는 앞의 값을 둔다."""
    return p if got is None else (share * got.reindex(p.index) + (1 - share) * p).fillna(p)


# ---------- 실제 값 ----------

def hourly(store, kinds, end=None):
    """kinds({raw의 이름: history의 이름})마다 시각 × 지점. history/에 없는 때는 매일 모은 raw/로 채운다. end보다 앞의 것만."""
    names = pd.read_csv(sky.NAMES, dtype=str).set_index("stnId")["stnNm"].to_dict()
    old = {k: pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True) for f in sorted((Path(store) / "history").glob(f"asos_*_{v}.csv.gz"))]).rename(columns=names) for k, v in kinds.items()}
    last, got = max(v.index[-1] for v in old.values()), {}
    for path in sorted((Path(store) / "raw" / "kma_asos").glob("*.jsonl")):
        if pd.Timestamp(path.stem) >= last.normalize() and (end is None or pd.Timestamp(path.stem) <= end):
            for line in path.read_text(encoding="utf-8").splitlines():
                for st in json.loads(line)["stations"]:
                    got |= {(r["tm"], names.get(str(st["stnId"]))): [r.get(k) for k in kinds] for r in st.get("items", [])}
    if got:
        t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=list(kinds)).apply(pd.to_numeric, errors="coerce")
        for k in kinds:
            new = t[k].unstack().rename(index=pd.Timestamp).sort_index()
            old[k] = pd.concat([old[k], new[new.index > last]])
    return [(v[v.index < end] if end is not None else v).asfreq("h") for v in old.values()]


def build(folder):
    """받아 둔 안개 예보 → fog_maps.npz."""
    z = [np.load(Path(folder) / f"lead_{a}.npz") for a in FOG_DAYS]
    runs = np.unique(np.concatenate([t["runs"] for t in z]))
    x = np.full((len(runs), len(FOG_DAYS), 4, len(FOG), len(spots_map.CELLS)), EMPTY, "u1")
    for i, t in enumerate(z):
        x[np.searchsorted(runs, t["runs"]), i] = pack_fog(t["x"])
    np.savez_compressed(FILE, x=x, runs=runs)
    print(f"안개 지도 {len(runs)}일, {FILE.stat().st_size / 1e6:.1f}MB")


if __name__ == "__main__" and "--build" in sys.argv:
    build(sys.argv[sys.argv.index("--build") + 1])
