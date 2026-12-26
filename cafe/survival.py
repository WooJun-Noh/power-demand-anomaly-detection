"""가게가 문을 닫는 속도에서 「연 뒤 N년까지 남는 비율」을 낸다.

세는 법: 최근 몇 해(창) 동안 영업한 가게를 나이(연 뒤 지난 달 수)마다 모아, 그 나이에 닫은 수 ÷ 그 나이로 버틴 달 수를 구하고 이어 곱한다.
- 아직 영업 중인 가게도 오늘까지 버틴 만큼 셈에 든다. 닫은 가게만 보면 실제보다 짧게 나온다.
- 창보다 먼저 연 가게는 창이 시작된 때의 나이부터 센다. 그래서 여러 해 전이 아니라 요즘의 닫는 속도가 나온다.
- 연 지 한 달을 넘긴 가게만 센다. 축제 · 백화점 행사로 며칠만 받는 인허가가 섞여 있어서다. 2015년 뒤 인천 세 구에서 연 카페
  2,185곳 중 129곳이 한 달 안에 닫았고, 그 대부분이 전시장 · 백화점 · 경기장 번지에 몰려 있었다(2026-12-26).
작은 동네: 가게가 적으면 비율이 우연에 흔들린다. 그 동네가 도시 전체와 같은 속도였다면 닫았을 수(기대)와 실제 닫은 수를 견주고,
기대가 작을수록 도시 전체 쪽으로 당긴다(감마-포아송). 얼마나 당길지는 동네들이 실제로 서로 얼마나 다른지를 보고 정한다.
"""

import numpy as np
import pandas as pd

MONTH = 365.25 / 12
FIRST, LAST = 1, 60  # 달. 한 달을 넘긴 가게를 다섯 해까지만 본다


def spans(d, start, end):
    """가게마다 창 안에서 지켜본 나이 구간(달)과 그 끝에 닫았는지. d는 opened · closed(영업 중이면 비어 있음)."""
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    stop = d["closed"].fillna(end).clip(upper=end)
    out = pd.DataFrame({"enter": (start - d["opened"]).dt.days / MONTH, "leave": (stop - d["opened"]).dt.days / MONTH,
                        "shut": d["closed"].notna() & (d["closed"] <= end)}, index=d.index)
    out["enter"] = out["enter"].clip(lower=FIRST)
    over = out["leave"] > LAST
    out.loc[over, ["leave", "shut"]] = [LAST, False]
    return out[(d["opened"] <= end) & (stop >= start) & (out["leave"] > out["enter"])]


def exposure(s):
    """나이(달)마다 (버틴 달 수의 합, 닫은 수)."""
    lived, shut = np.zeros(LAST), np.zeros(LAST)
    enter, leave = s["enter"].to_numpy(float), s["leave"].to_numpy(float)
    for m in range(LAST):
        lived[m] = np.clip(np.minimum(leave, m + 1) - np.maximum(enter, m), 0, None).sum()
    at = np.minimum(np.ceil(leave).astype(int) - 1, LAST - 1)
    np.add.at(shut, at[s["shut"].to_numpy(bool)], 1)
    return lived, shut


def hazard(s):
    """나이마다 한 달에 닫는 속도. 지켜본 가게가 없는 나이는 비운다."""
    lived, shut = exposure(s)
    with np.errstate(invalid="ignore", divide="ignore"):
        rate = np.where(lived > 0, shut / lived, np.nan)
    rate[:FIRST] = 0
    return rate


def left(rate, years):
    """닫는 속도로 years년 뒤 남는 비율. 그 사이 비어 있는 나이가 있으면 None."""
    h = rate[:years * 12]
    return None if np.isnan(h).any() else float(np.exp(-h.sum()))


def expected(s, rate):
    """가게마다, 도시 전체의 속도였다면 닫았을 수."""
    total = np.concatenate([[0], np.nancumsum(rate)])
    at = lambda x: np.interp(x, np.arange(LAST + 1), total)
    return pd.Series(at(s["leave"].to_numpy(float)) - at(s["enter"].to_numpy(float)), index=s.index)


def spread(shut, want):
    """동네들의 참 속도가 서로 다른 정도(분산). 우연히 달라 보이는 몫을 뺀다. 0이면 다르다는 증거가 없다."""
    shut, want = np.asarray(shut, float), np.asarray(want, float)
    mean = shut.sum() / want.sum()
    top = ((shut - mean * want) ** 2 - shut).sum()
    return max(top / (want ** 2).sum(), 0.0) / mean ** 2


def by_place(s, place, rate):
    """동네마다 닫은 수 · 기대 · 도시 전체보다 몇 배 빨리 닫는가(당기기 전 raw, 당긴 뒤 ratio, 80% 범위 low~high)."""
    t = pd.DataFrame({"place": place, "shut": s["shut"].astype(int), "want": expected(s, rate)}).groupby("place").agg(
        shops=("shut", "size"), shut=("shut", "sum"), want=("want", "sum"))
    var = spread(t["shut"], t["want"])
    t["raw"] = t["shut"] / t["want"].where(t["want"] > 0)
    if var <= 0:
        t["ratio"] = t["low"] = t["high"] = 1.0
        return t, var
    a = 1 / var
    t["ratio"] = (a + t["shut"]) / (a + t["want"])
    draw = np.random.default_rng(0).standard_gamma((a + t["shut"]).to_numpy()[:, None], (len(t), 4000)) / (a + t["want"]).to_numpy()[:, None]
    t["low"], t["high"] = np.quantile(draw, [0.1, 0.9], axis=1)
    return t, var


def check(d, place, cut, end, back=5):
    """옛 자료로 낸 동네 차이가 그 뒤에도 맞는가. cut까지로 셈하고, cut 뒤에 실제로 닫은 것과 견준다.

    동네마다 cut 뒤 닫은 수의 포아송 이탈도(작을수록 잘 맞음) — 모두 같다고 볼 때 · 날것 그대로 · 당긴 것.
    """
    cut, end = pd.Timestamp(cut), pd.Timestamp(end)
    old = d.assign(closed=d["closed"].where(d["closed"] <= cut))
    a = spans(old, cut - pd.DateOffset(years=back), cut)
    rate = np.nan_to_num(hazard(a))
    t, var = by_place(a, place.reindex(a.index), rate)
    b = spans(d, cut + pd.Timedelta(days=1), end)
    n = pd.DataFrame({"place": place.reindex(b.index), "shut": b["shut"].astype(int), "want": expected(b, rate)}).groupby("place").sum()
    n = n[n["want"] > 0].join(t[["raw", "ratio"]])
    level = n["shut"].sum() / n["want"].sum()  # 도시 전체가 함께 빨라지거나 느려진 몫은 뺀다. 동네 차이만 본다
    out = {"동네": len(n), "닫은 수": int(n["shut"].sum()), "전체가 달라진 배수": round(level, 3), "동네 차이(분산)": round(var, 4)}
    for name, r in (("모두 같음", 1.0), ("날것", n["raw"].fillna(1)), ("당김", n["ratio"].fillna(1))):
        mu = n["want"] * r
        mu = np.maximum(mu * n["shut"].sum() / mu.sum(), 1e-9)
        dev = 2 * (np.where(n["shut"] > 0, n["shut"] * np.log(np.maximum(n["shut"], 1) / mu), 0) - (n["shut"] - mu))
        out[name] = round(float(dev.sum()), 1)
    return out
