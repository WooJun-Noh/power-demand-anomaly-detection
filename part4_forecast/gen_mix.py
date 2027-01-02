"""오늘과 내일(--far는 모레부터 엿새 뒤까지)의 전기를 무엇으로 만들지 시간마다 예측한다: 석탄 · 가스 · 원자력 · 신재생 · 태양광. 매일 자정 뒤 수요 예측 다음에 돌린다.

석탄과 가스를 태우는 몫이 하루 안에서도 10%포인트 넘게 달라진다. 그 몫이 가장 낮을 때를 미리 알려 주려는 것이다.
- 발전량은 다음 날 새벽에 들어오므로 자정에는 그제 것까지만 안다. 오늘은 이틀 앞, 내일은 사흘 앞의 자료로 낸다
- 날씨는 수요 예측이 받아 둔 예보(data 브랜치 forecast/gfs.csv · forecast/weather/)를 그대로 쓴다. 새로 받는 것이 없다
- 태양광은 세 예보를 섞은 햇빛(solar.py가 전날 밤에 받아 둔 것)으로 셈한 값을 힌트로 준다. 못 받은 날은 이 힌트 없이 낸다
- 나무 모델과 신경망 넷이 「최근 이레의 같은 시각 평균」에서 얼마나 달라질지를 배우고, 둘을 평균한다
- 12월 31일부터는 그 평균과, 조건이 닮은 지난 날들로 다섯 발전원의 24시간을 한꺼번에 맞히는 모델(alike.py)을 반씩 섞는다
- 원자력은 거의 일정해 마지막으로 아는 하루의 평균이 더 잘 맞는다. 그것을 쓰고, 달라진 만큼은 석탄과 가스가 메운다고 본다
- 2027년 1월 1일부터 오늘과 내일은 미리 학습된 공개 모델(pretrained.py)의 답도 섞는다: 원자력은 그 답을 쓰고, 석탄 · 가스 · 신재생은 30% 섞는다. 그 답이 없으면 섞지 않는다

data 브랜치 gen_forecast/<만든 날>.csv(고치지 않음) · scores.csv, 질문 화면이 읽는 ask/gen_mix.json에 남긴다.

    python part4_forecast/gen_mix.py --store store [--date 2026-12-30]
    python part4_forecast/gen_mix.py --store store --frame 파일     # 미리 학습된 모델에 보여 줄 표를 만든다. 위의 것보다 먼저 돌린다
    python part4_forecast/gen_mix.py --store store --far          # 모레부터 엿새 뒤까지. gen_forecast/far/ · far_scores.csv
    python part4_forecast/gen_mix.py --check-far later.csv         # 모레부터의 점수와 폭을 다시 구함, 10분쯤
    python part4_forecast/gen_mix.py --check later.csv --sun 폴더   # 폴더는 solar.py --check-far와 같다. 지난 기간의 점수와 폭을 다시 구함, 15분쯤
    python part4_forecast/gen_mix.py --tune                         # 닮은 날 모델의 무게(gen_alike.csv)를 다시 정함, 1분 안
"""

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
import alike  # noqa: E402
import live  # noqa: E402
import solar  # noqa: E402
import spots_map  # noqa: E402
import sun_hints  # noqa: E402
import train  # noqa: E402
from analyst import store as collected  # noqa: E402

KINDS = ["가스", "석탄", "원자력", "신재생", "태양광"]
REST = "그 밖"  # 수력과 유류. 작아서 최근 이레의 같은 시각 평균을 그대로 쓴다
AHEAD = (1, 2)  # 1이 오늘, 2가 내일
FAR = (3, 4, 5, 6, 7)  # 모레부터 엿새 뒤까지. 오늘과 내일을 낸 뒤 따로 낸다
FILE = Path(__file__).with_name("gen_mix.csv")
SHAPE = Path(__file__).with_name("gen_width.csv")  # 오늘과 내일의 폭이 시각 · 철 · 쉬는 날마다 몇 배인지의 계수
NEAR, SHARE = "닮은 날", .5  # alike.py의 셈으로 만든 모델과 그 몫
WAYS = ("나무", "신경망", NEAR)
WEIGHTS = Path(__file__).with_name("gen_alike.csv")
EARLY, LATE = "2024년 6월까지", "2025년까지"  # 무게를 정할 때 본 자료. 2026년부터의 예측에는 뒤의 것을 쓴다
WIND, WIND_WEIGHT = "바람 지도", 1.  # 전국 36칸의 하루 평균 바람(spots_map.py). 닮은 날 모델만 본다
GROUPS = [(WIND, f"^{WIND}"), ("요일", "^요일|쉼$"), ("때", "^[sc]$"), ("햇빛", "햇빛|일사"), ("습도", "이슬"), ("기온", "기온|난방|냉방"), ("태양광", "태양광|신재생"),
          ("원자력", "원자력"), ("합", "^합"), ("석탄과 가스", "")]
BIG, BIG_KINDS, BIG_HINTS = .3, ["가스", "석탄", "원자력", "신재생"], ["쉼", "요일", "기온", "햇빛 셈", "바람"]
BIG_LONG = 2048  # 미리 학습된 모델이 보는 지난 시간
CHOSEN, KEPT = ("2024-07", "2025-12"), ("2026-01", "2026-12")  # 고른 기간과 한 번만 본 기간
# 발전원을 더한 값이 합계와 어긋나는 때(README)
BROKEN = [("2025-12-19", "2025-12-31"), ("2026-11-19", "2026-11-23")]


def load_gen(root: Path | None = None) -> pd.DataFrame:
    """시간마다의 발전량(MW). root를 주면 그동안 쌓인 것을 잇는다."""
    parts = []
    for f in sorted((ROOT / "analyst" / "history").glob("gen_20??.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        parts.append(pd.DataFrame(t["칸"], dtype=float, index=pd.date_range(t["시작"], periods=len(t["칸"]["원자력"]), freq="h")))
    g = pd.concat(parts)
    if root is not None:
        new = collected.load_gen(root)
        g = pd.concat([g.dropna(how="all"), new[~new.index.isin(g.dropna(how="all").index)]]).sort_index()
    g = g.asfreq("h")
    for a, b in BROKEN:
        g[(g.index >= a) & (g.index < b)] = np.nan
    return pd.DataFrame({"가스": g["가스"], "석탄": g["유연탄"] + g["국내탄"], "원자력": g["원자력"], "신재생": g["신재생"], "태양광": g["태양광"], REST: g["수력"] + g["유류"]})


def week_back(ahead: int) -> int:
    """발전량을 아는 마지막 같은 요일이 며칠 전인가. 엿새 뒤에서 보면 지난주의 것은 아직 들어오지 않았다."""
    return 7 * -(-(ahead + 1) // 7)


def make_table(g: pd.DataFrame, own: pd.DataFrame, near: pd.DataFrame, ahead: int) -> pd.DataFrame:
    """own에 있는 날의 시각마다 한 줄. own은 그날의 예보, near는 지난날의 하루 뒤 예보."""
    last, days = ahead + 1, own.index  # 며칠 전까지의 발전량을 아는가
    ix = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in days for h in range(24)])
    day, hour = ix.normalize(), ix.hour.to_numpy()
    red = pd.to_datetime(list(holidays.KR(years=range(2022, days[-1].year + 2))))
    off = lambda d: ((d.dayofweek >= 5) | d.isin(red)).astype(int)  # noqa: E731
    w = 2 * np.pi * ix.dayofyear.to_numpy() / 365.25
    x = {"시": hour, "요일": ix.dayofweek, "쉼": off(day), "어제 쉼": off(day - pd.Timedelta(days=1)), "내일 쉼": off(day + pd.Timedelta(days=1)), "s": np.sin(w), "c": np.cos(w)}
    names = [c for c in own if c.startswith("기온_")]
    temp, n = np.repeat(own[names].to_numpy(), 24, axis=0), np.arange(len(ix))
    at = np.minimum(hour / 3, 7)
    low = np.floor(at).astype(int)
    now = temp[n, low] * (1 - at + low) + temp[n, np.minimum(low + 1, 7)] * (at - low)
    x |= {"기온": now, "평균 기온": temp.mean(axis=1), "난방": np.maximum(12 - now, 0), "냉방": np.maximum(now - 22, 0)}
    for c in own.filter(like="일사_"):
        x[c] = np.repeat(own[c].to_numpy(), 24)
    for c in ("햇빛", "이슬점"):
        x[c + " 하루"] = np.repeat(own.filter(like=c + "_").mean(axis=1, skipna=False).to_numpy(), 24)
    was = near[names].mean(axis=1)
    before = week_back(ahead)
    for name, q in (("아는 날", last), ("지난주", 7 if ahead <= 7 else before)):
        x[f"기온 차이 {name}"] = x["평균 기온"] - was.reindex(day - pd.Timedelta(days=q)).to_numpy()
    full = g.assign(합=g.sum(axis=1, min_count=6))
    daily = full.resample("D").mean()
    back = lambda c, q: full[c].reindex(ix - pd.Timedelta(days=q)).to_numpy()  # noqa: E731
    for c in [*KINDS, REST, "합"]:
        week = np.array([back(c, q) for q in range(last, last + 7)])
        known = np.isfinite(week).sum(axis=0)
        x[f"{c} 이레"] = np.where(known >= 3, np.nansum(week, axis=0) / np.maximum(known, 1), np.nan)
        if c == REST:
            continue
        x[f"{c} 아는 날"], x[f"{c} 지난주"] = back(c, last), back(c, before)
        x[f"{c} 하루"], x[f"{c} 그 전날"] = (daily[c].reindex(day - pd.Timedelta(days=q)).to_numpy() for q in (last, last + 1))
        x[f"{c} 이레 하루"] = daily[c].shift(last).rolling(7, min_periods=3).mean().reindex(day).to_numpy()
    return pd.DataFrame(x, index=ix)


def sun_guess(real: pd.Series, weather: pd.DataFrame, ahead: int, last=None) -> pd.Series:
    """시각마다 햇빛으로 셈한 태양광(MW): 최근 네 주에 햇빛 한 단위로 만든 양에 그날 햇빛을 곱한다. 예보가 없는 날은 빈 칸, 밤은 0. 햇빛은 AI 날씨 모델까지 섞은 것(solar.with_ai)을 쓴다."""
    weather = solar.with_ai(weather)
    t = solar.make_table(real, weather, last, ahead + 1)
    ix = pd.date_range(real.index[0].normalize(), t.index[-1].normalize() + pd.Timedelta(hours=23), freq="h")
    seen = ix.normalize().isin(weather.dropna(how="all").index)
    return t["비례"].where(t["해"] > 0, 0).reindex(ix).where(solar.height(ix) > 0, 0).where(seen)


def with_sun(x: pd.DataFrame, guess: pd.Series) -> pd.DataFrame:
    v = guess.reindex(x.index)
    return x.assign(**{"햇빛 셈": v, "햇빛 셈 하루": v.groupby(x.index.normalize()).transform("mean"), "햇빛 차이": v - x["태양광 이레"]})


def with_wind(x: pd.DataFrame, ahead: int, store: Path | None = None) -> pd.DataFrame:
    """예보가 시작한 날에서 ahead일 뒤의 바람 지도(미국 예보와 그 31개 평균의 가운데)를 붙인다. 하나도 없으면 그대로."""
    days = x.index.normalize().unique()
    v = spots_map.damp_of(np.full(len(days), ahead), days, store)[:, :, 3].mean(axis=1)
    if np.isnan(v).all():
        return x
    return x.join(pd.DataFrame(v, days, [f"{WIND} {i}" for i in range(v.shape[1])]).reindex(x.index.normalize()).set_axis(x.index))


def big_frame(g: pd.DataFrame, near: pd.DataFrame, weather: dict, day: pd.Timestamp, sun: pd.DataFrame, store: Path | None = None) -> pd.DataFrame:
    """미리 학습된 모델에 보여 줄 표: 시각마다 BIG_KINDS의 발전량(어제부터 내일까지는 빈 칸)과 BIG_HINTS."""
    g = g[g.index < day - pd.Timedelta(days=1)]
    start, rows = day - pd.Timedelta(hours=BIG_LONG + 48), []
    for a, own in ((1, near[(near.index >= start) & (near.index < day)]), (1, weather[1]), (2, weather[2])):
        x = make_table(g, own, near, a)
        guess = sun_guess(g["태양광"], sun, a, own.index[-1])
        wind = with_wind(x[["시"]], a, store).drop(columns="시")
        rows.append(x[["쉼", "요일", "기온"]].assign(**{"햇빛 셈": guess.reindex(x.index), "바람": wind.abs().mean(axis=1) if wind.shape[1] else np.nan}))
    t = pd.concat(rows)
    return g[BIG_KINDS].reindex(t.index).join(t)


def mix_big(p: pd.DataFrame, big: pd.DataFrame | None) -> pd.DataFrame:
    """big에 있는 시각만 섞는다."""
    if big is None:
        return p
    p, at, some = p.copy(), p.index.intersection(big.index), [k for k in BIG_KINDS if k != "원자력"]
    p.loc[at, some] = (1 - BIG) * p.loc[at, some] + BIG * big.loc[at, some].clip(lower=0)
    p.loc[at, "원자력"] = big.loc[at, "원자력"].clip(lower=0)
    return p


def by_day(x: pd.DataFrame, middle: pd.Series) -> tuple:
    """하루 한 줄의 힌트와 칸마다의 묶음. 빈 값은 middle로 채운다."""
    import re
    x = x.fillna(middle).drop(columns="시").assign(**{f"요일 {d}": (x["요일"] == d).astype(float) for d in range(7)}).drop(columns="요일")
    return alike.spread(x, lambda c: next(g for g, words in GROUPS if re.search(words, c)))


def _targets(x, miss) -> tuple:
    """하루 한 줄에 다섯 발전원의 24시간을 이은 것과, 발전원마다의 크기."""
    y = pd.DataFrame(miss, x.index, KINDS)
    days = np.stack([y[k].groupby([x.index.normalize(), x.index.hour]).first().unstack().reindex(columns=range(24)).to_numpy() for k in KINDS], axis=1)
    return days, np.nanstd(days, axis=0).mean(axis=1)


def _alike(x, miss, z) -> np.ndarray:
    """닮은 날 모델: x의 날들로 배운, z의 시각마다 최근 이레 평균에서 달라지는 양."""
    middle = x.median()
    both, groups = by_day(pd.concat([x, z]), middle)
    past, now = both.index.isin(x.index.normalize()), both.index.isin(z.index.normalize())
    y, size = _targets(x, miss)
    full = np.isfinite(y).all(axis=(1, 2))
    known = past.copy()
    known[past] = full
    y = y[full] / size[:, None]
    mean = y.mean(axis=0)
    scaled = alike._scaled(both, known)
    w = pd.read_csv(WEIGHTS, index_col="이름")[LATE if z.index[0] >= pd.Timestamp(KEPT[0]) else EARLY]
    w = pd.concat([w, pd.Series({WIND: WIND_WEIGHT})])
    got = alike.answer(scaled[known], (y - mean).reshape(len(y), -1), scaled[now], groups, w).reshape(-1, len(KINDS), 24)
    got = (got + mean) * size[:, None]
    return got[both.index[now].get_indexer(z.index.normalize()), :, z.index.hour]


def tune():
    g, near = load_gen(), load_near()
    near = near[near.index >= g.index[0].normalize()].dropna(how="all")
    x = with_sun(make_table(g, near, near, 1), sun_guess(g["태양광"], solar.load_weather(), 1))
    out = {}
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for name, end in ((EARLY, CHOSEN[0]), (LATE, KEPT[0])):
            a, b = ready(x, g, pd.Timestamp(end))
            y, size = _targets(a, b.to_numpy() - a[[f"{k} 이레" for k in KINDS]].to_numpy())
            full = np.isfinite(y).all(axis=(1, 2))
            d, groups = by_day(a, a.median())
            y = (y[full] / size[:, None])[:, [i for i, k in enumerate(KINDS) if k != "원자력"]].reshape(full.sum(), -1)  # 원자력은 이 모델의 값을 쓰지 않는다
            out[name] = alike.weigh(alike._scaled(d, full)[full], y - y.mean(axis=0), groups, pool, .1)
    out = pd.DataFrame(out)
    out.round(4).to_csv(WEIGHTS, index_label="이름", encoding="utf-8")
    print(out.round(3).to_string())


def _part(job) -> np.ndarray:
    """(모델, 배울 입력, 정답, 예측할 입력) → KINDS의 값. 최근 이레 평균에서 달라지는 몫을 배운다."""
    import warnings

    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.neural_network import MLPRegressor
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits
    kind, x, y, z = job
    base = [f"{k} 이레" for k in KINDS]
    miss, start = y.to_numpy() - x[base].to_numpy(), z[base].to_numpy()
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        if kind == NEAR:
            return start + _alike(x, miss, z)
        x, z = (t.drop(columns=t.filter(like=WIND)) for t in (x, z))
        if kind == "나무":
            return start + np.column_stack([HistGradientBoostingRegressor(max_iter=300, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=40, l2_regularization=5, max_features=.5, random_state=0).fit(x, m).predict(z) for m in miss.T])
        middle = x.median()
        wide = lambda t: t.fillna(middle).assign(**{f"h{h}": t["시"] == h for h in range(24)}, **{f"d{d}": t["요일"] == d for d in range(7)}).astype(float)  # noqa: E731
        scale = StandardScaler().fit(wide(x))
        see = lambda t: np.clip(scale.transform(wide(t)), -4, 4).astype("f4")  # noqa: E731
        sd = miss.std(axis=0)
        net = [MLPRegressor(hidden_layer_sizes=(128, 64), alpha=1, learning_rate_init=2e-3, max_iter=20, batch_size=256, random_state=r).fit(see(x), miss / sd).predict(see(z)) for r in range(4)]
        return start + np.mean(net, axis=0) * sd


def ready(x: pd.DataFrame, g: pd.DataFrame, before) -> tuple:
    """before보다 앞의 줄 가운데 배울 수 있는 것."""
    y = g[KINDS].reindex(x.index)
    ok = (x.index < before) & (x["햇빛 셈"].notna() if "햇빛 셈" in x else True) & y.notna().all(axis=1) & x[[f"{k} 이레" for k in KINDS]].notna().all(axis=1)
    return x[ok], y[ok]


def finish(tree, net, near, z: pd.DataFrame) -> pd.DataFrame:
    p = pd.DataFrame((tree + net) / 2 * (1 - SHARE) + near * SHARE, z.index, KINDS).clip(lower=0)
    steady = z["원자력 하루"].fillna(p["원자력"])
    gap, gas = steady - p["원자력"], p["가스"] / (p["가스"] + p["석탄"])
    p["가스"], p["석탄"], p["원자력"] = (p["가스"] - gap * gas).clip(lower=0), (p["석탄"] - gap * (1 - gas)).clip(lower=0), steady
    p[REST] = z[f"{REST} 이레"]
    return p


def burned(p: pd.DataFrame) -> pd.Series:
    """석탄과 가스의 비중(%). 물을 끌어 올리는 양수는 뺀 합으로 나눈다."""
    return (p["가스"] + p["석탄"]) / p[[*KINDS, REST]].sum(axis=1, min_count=6) * 100


def load_near(new: Path | None = None) -> pd.DataFrame:
    near = pd.concat([pd.read_csv(p, index_col="날짜", parse_dates=True) for p in train.history("gfs")]).asfreq("D").join(sun_hints.load())
    return near["2023":]


def predict(g: pd.DataFrame, near: pd.DataFrame, weather: dict, day: pd.Timestamp, sun: pd.DataFrame | None = None, leads=AHEAD, store: Path | None = None, big: pd.DataFrame | None = None) -> pd.DataFrame:
    """day의 자정에 본 leads의 날들. weather는 며칠 뒤마다의 예보 한 줄, sun은 섞은 햇빛 예보(solar.load_weather의 꼴)."""
    g = g[g.index < day - pd.Timedelta(days=1)]
    jobs, rows = [], []
    for a in leads:
        x, y = ready(make_table(g, near[(near.index >= g.index[0]) & (near.index < day - pd.Timedelta(days=1))].dropna(how="all"), near, a), g, day - pd.Timedelta(days=1))
        z = make_table(g, weather[a], near, a)[x.columns]
        when = day + pd.Timedelta(days=a - 1)
        if sun is not None and when in sun.index:
            guess = sun_guess(g["태양광"], sun, a, when)
            if guess.reindex(z.index).notna().all():
                z = with_sun(z, guess)
                past = with_sun(x, guess)
                x, y = past[past["햇빛 셈"].notna()], y[past["햇빛 셈"].notna()]
        if a in AHEAD:  # 모레부터는 넣어도 나아지지 않았다(README)
            z = with_wind(z, a, store)
        if f"{WIND} 0" in z:
            x = with_wind(x, 1, store)
        print(f"{a - 1}일 뒤: 햇빛 힌트 {'있음' if '햇빛 셈' in z else '없음'}, 바람 지도 {'있음' if f'{WIND} 0' in z else '없음'}")
        if z[[f"{k} 이레" for k in [*KINDS, REST]]].isna().any(axis=None) or z["기온"].isna().any():
            raise SystemExit(f"예측 못 함 — 최근 발전량이나 예보가 빠져 있음({z.index[0]:%Y-%m-%d})")
        rows.append(z)
        jobs += [(kind, x, y, z) for kind in WAYS]
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(_part, jobs))
    p = pd.concat([finish(*got[3 * i:3 * i + 3], z) for i, z in enumerate(rows)])
    p = mix_big(p, big)
    return p.assign(비중=burned(p)).round(1)


def width_hints(ix):
    """폭이 시각 · 철 · 쉬는 날마다 얼마나 다른지를 정할 재료."""
    h, w, out = 2 * np.pi * ix.hour / 24, 2 * np.pi * ix.dayofyear / 365.25, set(holidays.KR(years=range(ix[0].year, ix[-1].year + 1)))
    off = (ix.dayofweek > 4) | np.isin(ix.date, list(out))
    return np.column_stack([np.cos(h), np.sin(h), np.cos(2 * h), np.sin(2 * h), np.cos(w), np.sin(w), off]).astype(float)


def fit_width(miss):
    """오늘 예측이 시간마다 빗나간 크기 → 계수. 햇빛이 드는 낮에 넓고 밤에 좁다."""
    import sky_mix
    x = width_hints(miss.index)
    c = sky_mix.quantile(x, np.log(miss.to_numpy() + .01), .9)
    c[0] = np.log(np.quantile(miss / np.exp(x @ c[1:]), .9) / miss.quantile(.9))  # 모두에 쓰던 폭 하나의 몇 배인지로 적는다
    return pd.Series(c, pd.Index(["밑", "시1", "시2", "시3", "시4", "철1", "철2", "쉬는 날"], name="이름"), name="계수")


def widths(ix, flat):
    """시각마다의 폭(%포인트). flat은 그날의 폭 하나."""
    c = pd.read_csv(SHAPE, index_col=0)["계수"].to_numpy()
    return (flat * np.exp(c[0] + width_hints(ix) @ c[1:])).round(1)


def sheet(p: pd.DataFrame, day: pd.Timestamp) -> dict:
    """질문 화면이 읽는 것."""
    t = pd.read_csv(FILE, index_col="며칠 뒤")
    wide = lambda d, q: widths(q.index, t["폭"][(d - day).days + 1]).tolist() if (d - day).days + 1 in AHEAD else [round(t["폭"][(d - day).days + 1], 1)] * len(q)  # noqa: E731
    return {"만든 날": f"{day:%Y-%m-%d}", "날": {f"{d:%Y-%m-%d}": {"비중": q["비중"].tolist(), "폭": wide(d, q)} | {k: (q[k] / 1000).round(1).tolist() for k in ("가스", "석탄", "원자력")} for d, q in p.groupby(p.index.normalize())},
            "빗나감": t["비중 오차"].round(1).tolist(), "지난주로 짐작": t["지난주"].round(1).tolist(), "폭": t["폭"].round(1).tolist()}


def score(folder: Path, g: pd.DataFrame, first=1) -> pd.DataFrame:
    real, rows = burned(g), []
    for f in sorted(folder.glob("20*.csv")):
        p = pd.read_csv(f, index_col="시각", parse_dates=True)["비중"]
        for i, (d, q) in enumerate(p.groupby(p.index.normalize())):
            r, last = real.reindex(q.index), real.reindex(q.index - pd.Timedelta(days=week_back(i + first))).set_axis(q.index)
            if r.isna().any() or last.isna().any():
                continue
            rows.append({"날짜": f"{d:%Y-%m-%d}", "며칠 뒤": i + first, "비중 오차": round((q - r).abs().mean(), 2), "지난주와 같다면": round((last - r).abs().mean(), 2)})
    return pd.DataFrame(rows)


def load_sun(store: Path) -> pd.DataFrame:
    """solar.py가 받아 둔 하루 뒤 예보에 내일부터의 것을 잇는다. 어젯밤에 새로 받은 것일 때만."""
    near, file = solar.load_weather(store / "solar_forecast" / "weather.csv"), store / "solar_forecast" / "far_weather.csv"
    far = pd.read_csv(file, index_col="날짜", parse_dates=True) if file.exists() else near.iloc[:0]
    fresh = near.index[-1] + pd.Timedelta(days=1) in far.index
    return pd.concat([near, far[far.index > near.index[-1]].head(len(solar.FAR))] if fresh else [near]).asfreq("D")


def check_far(path):
    """석 달마다 그 앞까지로 배워 모레부터 엿새 뒤까지를 맞힌다. 지난 햇빛 예보는 나흘 · 엿새 앞 것뿐이라 햇빛 힌트 없이 잰다."""
    g, near = load_gen(), load_near()
    later = pd.read_csv(path, index_col="날짜", parse_dates=True).sort_index()["2024-07":]
    near, jobs, tags = near[near.index >= g.index[0].normalize()].dropna(how="all"), [], []
    for a in FAR:
        x, new = make_table(g, near, near, a), make_table(g, later[later["며칠 뒤"] == a], near, a)
        new = new[new[[f"{k} 이레" for k in [*KINDS, REST]]].notna().all(axis=1)]
        for q in pd.period_range(CHOSEN[0], KEPT[1], freq="Q"):
            if len(z := new[new.index.to_period("Q") == q][x.columns]):
                jobs += [(kind, *ready(x, g, q.start_time - pd.Timedelta(days=a)), z) for kind in WAYS]
                tags.append((a, z))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(_part, jobs))
    save_scores(tags, [finish(*got[3 * i:3 * i + 3], z) for i, (_, z) in enumerate(tags)], burned(g))


def keep(new: pd.DataFrame):
    """다시 잰 날들의 점수만 바꿔 FILE에 쓴다."""
    old = pd.read_csv(FILE, index_col="며칠 뒤")
    pd.concat([old[~old.index.isin(new.index)], new]).sort_index().rename_axis("며칠 뒤").to_csv(FILE, encoding="utf-8")


def save_scores(tags, answers, real):
    """tags의 (며칠 뒤, 힌트)마다 낸 answers를 실제와 견줘 찍고 FILE에 쓴다."""
    out = []
    for (a, z), p in zip(tags, answers):
        week = real.reindex(z.index - pd.Timedelta(days=week_back(a))).set_axis(z.index)
        out.append(pd.DataFrame({"며칠 뒤": a, "예측": burned(p), "실제": real.reindex(z.index), "지난주": week}))
    d = pd.concat(out).dropna()
    miss = d[["예측", "지난주"]].sub(d["실제"], axis=0).abs()
    by = miss.groupby([d["며칠 뒤"], np.where(d.index < KEPT[0], "고른 기간", "2026년")]).mean()
    day = d.groupby(["며칠 뒤", d.index.normalize()])[["예측", "지난주", "실제"]].mean()
    print(by.round(2).to_string(), day[["예측", "지난주"]].sub(day["실제"], axis=0).abs().groupby(level=0).mean().round(2).rename(columns=lambda c: f"하루 평균: {c}").to_string(), sep="\n")
    m = miss.groupby(d["며칠 뒤"]).mean()
    far = pd.DataFrame({"비중 오차": m["예측"], "지난주": m["지난주"], "폭": miss["예측"].groupby(d["며칠 뒤"]).quantile(.9)}).round(2)
    keep(far)


def check(path, folder) -> pd.DataFrame:
    """달마다 그 앞까지로 배워 그달을 맞힌다. 내일은 지난 이틀 뒤 예보(path)가 있는 날만."""
    g, near = load_gen(), load_near()
    later = pd.read_csv(path, index_col="날짜", parse_dates=True).query("`며칠 뒤` == 2").sort_index()
    near = near[near.index >= g.index[0].normalize()].dropna(how="all")
    jobs, tags = [], []
    far, days = solar.past_far(Path(folder), 2)
    for a in AHEAD:
        x = with_sun(make_table(g, near, near, a), sun_guess(g["태양광"], solar.load_weather(), a))
        new = x if a == 1 else with_sun(make_table(g, later[(later.index >= "2024-07") & later.index.isin(days)], near, a), sun_guess(g["태양광"], far, a))[x.columns]
        new = with_wind(new[new["햇빛 셈"].notna()], a)
        x = with_wind(x, 1)
        for name, (first, end) in (("고른 기간", CHOSEN), ("2026년", KEPT)):
            for m in pd.period_range(first, end, freq="M"):
                z = new[(new.index.to_period("M") == m)]
                z = z[z[[f"{k} 이레" for k in [*KINDS, REST]]].notna().all(axis=1)]
                if len(z):
                    jobs += [(kind, *ready(x, g, m.start_time - pd.Timedelta(days=1)), z) for kind in WAYS]
                    tags.append((name, a, z))
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(_part, jobs))
    out = []
    for i, (name, a, z) in enumerate(tags):
        p, real = finish(*got[3 * i:3 * i + 3], z), g.reindex(z.index)
        week = burned(g).reindex(z.index - pd.Timedelta(days=7)).set_axis(z.index)
        out.append(pd.DataFrame({"기간": name, "며칠 뒤": a, "예측": burned(p), "실제": burned(real), "지난주": week, "이레 평균": burned(z[[f"{k} 이레" for k in [*KINDS, REST]]].set_axis([*KINDS, REST], axis=1))} | {k: (p[k] - real[k]).abs() for k in KINDS}))
    return report(pd.concat(out).dropna().rename_axis("때").reset_index())


def report(d: pd.DataFrame) -> pd.DataFrame:
    """점수를 찍고, 매일 쓸 폭을 FILE에 쓴다."""
    miss = d[["예측", "지난주", "이레 평균"]].sub(d["실제"], axis=0).abs()
    print(miss.join(d[["기간", "며칠 뒤", *KINDS]]).groupby(["기간", "며칠 뒤"]).mean().round(2).join(d.groupby(["기간", "며칠 뒤"]).size().rename("시간 수") / 24).to_string())
    old = miss["예측"][d["기간"] == "고른 기간"].groupby(d["며칠 뒤"]).quantile(.9)
    test = d["기간"] == "2026년"
    print("고른 기간으로 정한 폭", old.round(2).to_dict(), "2026년에 든 비율", (miss["예측"] <= d["며칠 뒤"].map(old))[test].groupby(d["며칠 뒤"]).mean().round(3).to_dict())
    # 가장 낮을 때라고 고른 세 시간이 실제로는 그날 가장 낮은 세 시간보다 얼마나 높았나
    for (name, a), q in d.groupby(["기간", "며칠 뒤"]):
        lose = {k: [] for k in ("예측", "지난주", "이레 평균")}
        for _, t in q.groupby(q["때"].dt.normalize()):
            if len(t) == 24:
                t3 = t[["예측", "지난주", "이레 평균", "실제"]].rolling(3).mean().iloc[2:]
                for k in lose:
                    lose[k].append(t3["실제"][t3[k].idxmin()] - t3["실제"].min())
        print(name, a, "고른 세 시간의 손해(%p)", {k: round(float(np.mean(v)), 2) for k, v in lose.items()})
    few = d["며칠 뒤"] == 2  # 내일의 햇빛 예보는 사흘에 하루씩만 받아 두어 2026년이 스무 날도 안 된다. 두 기간을 함께 쓴다
    m = miss[test | few].groupby(d["며칠 뒤"]).mean()
    new = pd.DataFrame({"비중 오차": m["예측"], "지난주": m["지난주"], "폭": miss["예측"].groupby(d["며칠 뒤"]).quantile(.9)}).round(2)
    keep(new)
    today = d["며칠 뒤"] == 1
    fit_width(miss["예측"][today].set_axis(pd.DatetimeIndex(d["때"][today]))).round(4).to_csv(SHAPE, encoding="utf-8")
    return d


def run_far(store: Path, day: pd.Timestamp):
    """모레부터 엿새 뒤까지. 오늘과 내일의 것(main)이 있어야 하고, 화면이 읽는 파일에 잇는다."""
    folder = store / "gen_forecast" / "far"
    folder.mkdir(parents=True, exist_ok=True)
    g, path, first = load_gen(store), folder / f"{day:%Y-%m-%d}.csv", store / "gen_forecast" / f"{day:%Y-%m-%d}.csv"
    if not path.exists() and first.exists():
        _, gfs = live.known(collected.load_demand(store), store / "forecast" / "gfs.csv")
        later = pd.read_csv(store / "forecast" / "weather" / f"{day:%Y-%m-%d}.csv", index_col="날짜", parse_dates=True)
        ahead = {a: later[later.index == day + pd.Timedelta(days=a - 1)] for a in FAR}
        p = predict(g, gfs["2023":], ahead, day, load_sun(store), [a for a in FAR if len(ahead[a])], store)
        p.to_csv(path, index_label="시각", encoding="utf-8")
        both = pd.concat([pd.read_csv(first, index_col="시각", parse_dates=True), p])
        (store / "ask" / "gen_mix.json").write_text(json.dumps(sheet(both, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"며칠 뒤 발전원 예측: {path.name}")
    s = score(folder, g, FAR[0])
    if len(s):
        s.to_csv(store / "gen_forecast" / "far_scores.csv", index=False, encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측을 만드는 날(기본: 오늘, KST)")
    ap.add_argument("--check", help="지난 며칠 뒤 예보를 모은 CSV로 점수를 다시 잰다")
    ap.add_argument("--sun", help="--check가 볼 지난 이틀 뒤 햇빛 예보의 폴더")
    ap.add_argument("--frame", type=Path, help="미리 학습된 모델에 보여 줄 표를 이 파일에 쓴다")
    ap.add_argument("--far", action="store_true", help="모레부터 엿새 뒤까지를 낸다")
    ap.add_argument("--check-far", help="지난 며칠 뒤 예보를 모은 CSV로 모레부터의 점수를 다시 잰다")
    ap.add_argument("--tune", action="store_true", help="닮은 날 모델의 무게를 다시 정한다")
    args = ap.parse_args()
    if args.tune:
        return tune()
    if args.check_far:
        return check_far(args.check_far)
    if args.check:
        check(args.check, args.sun)
        return
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize()
    if args.far:
        return run_far(args.store, day)
    folder = args.store / "gen_forecast"
    folder.mkdir(exist_ok=True)
    g, path = load_gen(args.store), folder / f"{day:%Y-%m-%d}.csv"
    if not path.exists():
        _, gfs = live.known(collected.load_demand(args.store), args.store / "forecast" / "gfs.csv")
        near = gfs["2023":]
        tomorrow = pd.read_csv(args.store / "forecast" / "weather" / f"{day:%Y-%m-%d}.csv", index_col="날짜", parse_dates=True)
        if day not in near.index:
            raise SystemExit("오늘 예보가 아직 없음")
        weather = {1: near.loc[[day]], 2: tomorrow.iloc[:1]}
        if args.frame:
            return big_frame(g, near, weather, day, load_sun(args.store), args.store).to_csv(args.frame, index_label="시각", encoding="utf-8")
        big = folder / "big" / path.name
        big = pd.read_csv(big, index_col="시각", parse_dates=True) if big.exists() else None
        p = predict(g, near, weather, day, load_sun(args.store), store=args.store, big=big)
        p.to_csv(path, index_label="시각", encoding="utf-8")
        (args.store / "ask").mkdir(exist_ok=True)
        (args.store / "ask" / "gen_mix.json").write_text(json.dumps(sheet(p, day), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"발전원 예측: {path.name} · 큰 모델 {'없음' if big is None else '있음'}")
    s = score(folder, g)
    if len(s):
        s.to_csv(folder / "scores.csv", index=False, encoding="utf-8")


if __name__ == "__main__":
    main()
