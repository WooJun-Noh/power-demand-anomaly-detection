"""내일 24시간의 육지 전력도매가격(SMP, 원/kWh)을 예측하는 모델을 학습시키고 단순 기준과 견준다.

예측 시점은 전날 오전 9시다. 내일 가격은 전날에 정해져 발표되므로, 발표 뒤에 나오는 값은 쓰지 않는다.
- 가격: 전날(오늘) 24시간까지. 오늘 가격은 어제 이미 발표됐다
- 날씨: 전날 03시(KST)에 시작한 예보(fetch_gfs_morning.py)
- 수요: 이틀 전까지(아침 9시에는 어제 하루치가 있지만, 매일 모으는 자료가 늦을 수 있어 하루 더 물린다)

가격은 연료비를 따라 몇 달 사이에 크게 오르내린다. 그래서 값 자체가 아니라 「최근 비슷한 날들의 같은 시각 값」에서
얼마나 벗어나는지를 배우게 한다.

- 검증: 2024-07 ~ 2025-06. 다달이 앞선 자료로만 다시 학습시켜 설정을 고른다
- 시험: 2025-07 ~ 2026-06. 설정을 고른 뒤에 잰다

    python part4_forecast/price.py            # 검증(설정 고르기)
    python part4_forecast/price.py --test     # 고른 설정으로 시험
"""

import argparse
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

import holiday_hints
import train

START = "2022-02-01"
VALID = ("2024-07-01", "2025-07-01")
TEST = ("2025-07-01", "2026-07-01")
BASE = "기준값"
BIG = "큰 모델"  # 미리 학습된 모델의 답(pretrained.py). 힌트가 아니라 나중에 섞을 값
SIMPLE = ["어제 같은 시각", "지난주 같은 시각", "비슷한 날 1", "비슷한 날 3", BASE]  # 마지막이 앞 넷의 평균
DEMAND_HINTS = ["그제 수요", "그제 수요 - 그 일주일 전", "지난주 수요"]
WEATHER_HINTS = ["예보 기온", "예보 하루 평균 기온", "예보 일사", "예보 일사(시간대)", "기온 - 어제 예보", "일사 - 어제 예보",
                 "기온 - 최근 7일", "일사 - 최근 7일"]

FLOW_HINTS = ["어제 - 최근 7일", "그제 같은 시각", "최근 7일 흩어짐", "최근 7일 최저", "어제 한 시간 앞", "어제 한 시간 뒤"]


def load_prices() -> pd.DataFrame:
    """날짜 × 0~23시 육지 SMP. 파일의 01H는 0~1시이므로 0시 칸이 된다."""
    p = pd.concat([pd.read_csv(f, index_col="날짜", parse_dates=True) for f in train.history("smp")])
    p.columns = range(24)
    return p.asfreq("D")


def load_weather() -> pd.DataFrame:
    return pd.concat([pd.read_csv(f, index_col="날짜", parse_dates=True) for f in train.history("gfs_morning")]).asfreq("D")


def load_demand() -> pd.DataFrame:
    x = pd.concat([train.detect.to_series(train.detect.read_any(p)) for p in train.history("kpx")]).asfreq("h")
    return x.groupby([x.index.normalize(), x.index.hour]).first().unstack()


def day_type(days: pd.DatetimeIndex) -> pd.Series:
    """0 평일 · 1 토요일 · 2 일요일과 공휴일."""
    kind = holiday_hints.day_table(days)["휴일 종류"].reindex(days)
    return pd.Series(np.where((days.dayofweek == 6) | kind.between(1, 4), 2, np.where(days.dayofweek == 5, 1, 0)), index=days)


def same_type(p: pd.DataFrame, kind: pd.Series, n: int) -> pd.DataFrame:
    """날마다, 그날보다 앞선 같은 종류의 날 n개를 시각별로 평균한다."""
    out = pd.DataFrame(index=p.index, columns=p.columns, dtype=float)
    for k in (0, 1, 2):
        on = (kind == k).to_numpy()
        got = p[on].dropna().rolling(n).mean()
        # shift 대신 「그날 전날까지의 마지막 값」을 찾는다. 값이 빈 예측일도 채워진다
        out[on] = got.reindex(p.index).ffill().shift(1)[on]
    return out


def make_table(p: pd.DataFrame, gfs: pd.DataFrame, demand: pd.DataFrame | None) -> pd.DataFrame:
    """날짜 · 시각마다 한 줄: 정답(가격)과 전날 오전 9시에 아는 힌트."""
    days = p.index
    kind = day_type(days)
    info = holiday_hints.day_table(days).reindex(days)
    wide = {"가격": p, "어제 같은 시각": p.shift(1), "지난주 같은 시각": p.shift(7),
            "비슷한 날 1": same_type(p, kind, 1), "비슷한 날 3": same_type(p, kind, 3),
            "최근 7일 같은 시각": p.shift(1).rolling(7, min_periods=5).mean(),
            "최근 28일 같은 시각": p.shift(1).rolling(28, min_periods=20).mean()}
    level = p.mean(axis=1)
    daily = {"요일": pd.Series(days.dayofweek, days), "날 종류": kind, "휴일 종류": info["휴일 종류"],
             "이어 쉰 날수": info["이어 쉰 날수"], "이어 쉴 날수": info["이어 쉴 날수"], "명절까지 날수": info["명절까지 날수"],
             "어제 날 종류": kind.shift(1), "연중 며칠째": pd.Series(days.dayofyear, days),
             "며칟날": pd.Series(days.day, days),  # 연료비가 달마다 바뀌어 1일 무렵에 가격이 뛴다
             "어제 평균": level.shift(1), "최근 7일 평균": level.shift(1).rolling(7, min_periods=5).mean(),
             "어제 최고": p.max(axis=1).shift(1), "어제 최저": p.min(axis=1).shift(1)}
    temp = gfs.filter(like="기온_").reindex(days)
    hourly = temp.set_axis([int(c[-2:]) for c in temp.columns], axis=1).reindex(columns=range(24)).interpolate(axis=1)
    sun = gfs.filter(like="일사_").reindex(days)
    part = pd.DataFrame({h: sun["일사_03_09"] if 3 <= h < 9 else sun["일사_09_15"] if 9 <= h < 15
                         else sun["일사_15_21"] if 15 <= h < 21 else 0.0 for h in range(24)})
    wide["예보 기온"], wide["예보 일사(시간대)"] = hourly, part
    for name, v in (("기온", temp.mean(axis=1)), ("일사", sun["일사_09_15"])):
        daily[{"기온": "예보 하루 평균 기온", "일사": "예보 일사"}[name]] = v
        daily[f"{name} - 어제 예보"] = v - v.shift(1)
        daily[f"{name} - 최근 7일"] = v - v.shift(1).rolling(7).mean()
    if demand is not None:
        q = demand.reindex(days)
        wide["그제 수요"], wide["지난주 수요"] = q.shift(2), q.shift(7)
        wide["그제 수요 - 그 일주일 전"] = q.shift(2) - q.shift(9)
    t = pd.DataFrame({k: v.to_numpy(dtype=float).ravel() for k, v in wide.items()},
                     index=pd.MultiIndex.from_product([days, range(24)], names=["날짜", "시각"]))
    for k, v in daily.items():
        t[k] = np.repeat(v.to_numpy(dtype=float), 24)
    t["시각"] = t.index.get_level_values("시각").to_numpy()
    parts = t[SIMPLE[:4]]  # 매일 모은 가격은 빠진 날이 있을 수 있어, 셋만 있어도 평균을 낸다
    t[BASE] = parts.mean(axis=1).where(parts.notna().sum(axis=1) >= 3)
    # 가격 힌트는 기준값과의 차이로 준다 — 연료비가 오르내려 처음 보는 가격대가 와도 배운 것이 통하게
    for c in list(wide)[1:7] + ["어제 평균", "최근 7일 평균", "어제 최고", "어제 최저"]:
        t[f"{c} (차이)"] = t[c] - t[BASE]
    # 요즘 가격의 흐름. 그제 · 최저 · 앞뒤 시각은 위와 같은 까닭으로 기준값과의 차이로 준다
    before = p.shift(1)
    week = before.rolling(7, min_periods=5)
    flow = [p.shift(2), week.std(), week.min(), before.shift(1, axis=1), before.shift(-1, axis=1)]
    t[FLOW_HINTS[0]] = t["어제 같은 시각"] - t["최근 7일 같은 시각"]
    for name, v in zip(FLOW_HINTS[1:], flow):
        t[name] = v.to_numpy(dtype=float).ravel() - (0 if name == "최근 7일 흩어짐" else t[BASE])
    return t


def hints_of(t, weather=True, demand=False, level=False, flow=False):
    """모델에 줄 힌트 이름. level이면 기준값과의 차이뿐 아니라 가격 자체도, flow면 요즘 가격의 흐름도 준다."""
    drop = {"가격", BIG} | (set() if flow else set(FLOW_HINTS)) | (set() if weather else set(WEATHER_HINTS)) | (set() if demand else set(DEMAND_HINTS))
    raw = {c[:-5] for c in t.columns if c.endswith(" (차이)")}
    return [c for c in t.columns if c not in drop and (level or c not in raw)]


def fit_predict(past, rows, hints, leaves=63, rounds=300, seeds=3, rate=0.05):
    """기준값에서 벗어나는 폭을 배워 rows의 가격을 낸다. 가끔 튀는 가격에 끌려가지 않게 절대 오차를 줄인다."""
    past = past.dropna(subset=["가격", BASE])
    out = []
    for seed in range(seeds):
        m = HistGradientBoostingRegressor(loss="absolute_error", max_iter=rounds, learning_rate=rate, max_leaf_nodes=leaves,
                                          max_features=0.4, min_samples_leaf=40, early_stopping=False, random_state=seed,
                                          categorical_features=[c for c in ("요일", "휴일 종류") if c in hints])
        m.fit(past[hints], past["가격"] - past[BASE])
        out.append(m.predict(rows[hints]))
    return pd.Series(np.maximum(np.mean(out, axis=0) + rows[BASE], 0), index=rows.index)  # 가격은 0원 아래로 안 내려간다


# 검증으로 고를 후보. 첫째가 고른 설정이다
CANDIDATES = {"예보 · 잎 63": ({}, 63), "예보 · 잎 31": ({}, 31), "예보 없음": ({"weather": False}, 63),
              "예보 · 수요": ({"demand": True}, 63), "예보 · 가격 자체": ({"level": True}, 63)}


def walk(t, first, end, hints, leaves=63):
    """first ~ end 직전을 다달이, 그달 앞의 자료로만 학습해 예측한다."""
    day = t.index.get_level_values("날짜")
    out = []
    for a in pd.date_range(first, end, freq="MS", inclusive="left"):
        b = a + pd.offsets.MonthBegin(1)
        out.append(fit_predict(t[(day >= START) & (day < a)], t[(day >= a) & (day < b)], hints, leaves))
    return pd.concat(out)


def _candidate(name):
    t = make_table(load_prices(), load_weather(), load_demand())
    opts, leaves = CANDIDATES[name]
    guess = walk(t, *VALID, hints_of(t, **opts), leaves)
    return (guess - t["가격"].reindex(guess.index)).abs().mean()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--test", action="store_true", help="고른 설정으로 시험 기간을 잰다")
    args = ap.parse_args()
    t = make_table(load_prices(), load_weather(), None)
    first, end = TEST if args.test else VALID
    day = t.index.get_level_values("날짜")
    rows = t[(day >= first) & (day < end)]
    real = rows["가격"]
    if not args.test:
        print("검증 2024-07 ~ 2025-06 (평균 절대 오차 원/kWh)")
        for c in SIMPLE:
            print(f"  {c:<12} {(rows[c] - real).abs().mean():.2f}")
        with ProcessPoolExecutor(os.cpu_count()) as pool:
            for name, e in zip(CANDIDATES, pool.map(_candidate, CANDIDATES)):
                print(f"  모델: {name:<12} {e:.2f}")
        return
    guess = rows[SIMPLE].assign(모델=walk(t, *TEST, hints_of(t)))
    e = guess.sub(real, axis=0).abs()
    print(f"시험 2025-07 ~ 2026-06 {len(rows) // 24}일, 평균 가격 {real.mean():.1f}원/kWh")
    print(pd.DataFrame({"평균 절대 오차": e.mean(), "평균 가격 대비 %": e.mean() / real.mean() * 100}).round(2).to_string())
    d = e.groupby(level="날짜").mean()
    for c in SIMPLE:
        gain = (d[c] - d["모델"]).to_numpy()
        lo, hi = train.gain_range(gain)
        print(f"「{c}」보다 줄어든 오차 {gain.mean():.2f}원 (95% {lo:.2f} ~ {hi:.2f}) · 나은 날 {(gain > 0).mean() * 100:.0f}%")
    m = d.index
    kind = day_type(m)
    print("\n날 종류별", d.groupby(kind.map({0: "평일", 1: "토요일", 2: "일요일 · 공휴일"}))[[BASE, "모델"]].mean().round(2).to_string())
    print("\n달마다", d.groupby(m.to_period("M"))[["지난주 같은 시각", BASE, "모델"]].mean().round(2).to_string())
    hour = e.groupby(level="시각")[[BASE, "모델"]].mean().round(1)
    print("\n시각마다", hour.T.to_string())
    low = real < 50
    print(f"\n50원 아래로 떨어진 {low.sum()}시간: 모델이 50원 아래로 낸 시간 {(guess['모델'][low] < 50).sum()} · 그 시간 평균 오차 {e['모델'][low].mean():.1f}원")
    # 하루 가운데 가장 비싼 · 싼 네 시간을 얼마나 맞히나
    for title, big in (("가장 비싼", True), ("가장 싼", False)):
        pick = lambda v: v.groupby(level="날짜").rank(ascending=not big, method="first") <= 4  # noqa: E731
        print(f"하루 가운데 {title} 네 시간을 맞힌 비율: "
              + " · ".join(f"{c} {(pick(guess[c]) & pick(real)).sum() / pick(real).sum() * 100:.0f}%" for c in ("지난주 같은 시각", BASE, "모델")))


if __name__ == "__main__":
    main()
