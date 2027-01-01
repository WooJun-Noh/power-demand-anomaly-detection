"""아파트 실거래로 집값 흐름을 읽고, 「샀으면 벌었나」를 과거 거래로 셈한다.

    python part5_money/realty.py --store realty --region 인천 --out realty.json

집값 지수: 그냥 평균을 내면 비싼 새 아파트가 많이 팔린 달에 집값이 오른 것처럼 보인다.
그래서 같은 단지 · 같은 면적끼리만 견준다(단지 · 면적마다의 값과 달마다의 값을 함께 맞추는 회귀).
가족끼리 싸게 넘기는 일이 섞이는 직거래와 해제된 거래는 뺀다(직거래 표시는 2021년 말부터 있다).

샀을 때와 전세로 살았을 때: 같은 단지 · 같은 면적에서 산 값, 전세금, 몇 년 뒤 판 값을 실제 거래에서 가져온다.
대출 없이 전액 자기 돈으로 견준다. 전세 쪽은 남는 돈을 굴린다. 비용 가정은 아래 상수에 있다.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from part5_money.realty_fetch import read  # noqa: E402
from part5_money.regions import REGIONS  # noqa: E402

FEE_SALE = 0.004   # 매매 중개보수(2억~9억 상한요율)
FEE_RENT = 0.003   # 전세 중개보수(1억~6억 상한요율)
HOLD_TAX = 0.0015  # 한 해 재산세 등(집값 대비, 어림)
FIX = 0.003        # 한 해 고치는 데 드는 돈(집값 대비, 어림)
MIN_DEALS = 10     # 한 달 거래가 이보다 적으면 지수를 비운다


def buy_tax(price):
    """1주택 취득세 + 지방교육세(전용 85㎡ 이하). price는 만 원."""
    eok = np.asarray(price, float) / 10000
    rate = np.where(eok <= 6, 1.0, np.where(eok <= 9, eok * 2 / 3 - 3, 3.0))
    return rate * 1.1 / 100


def load(store, codes):
    """(매매, 전세) 표. 단지는 동 · 지번 · 이름, 면적은 ㎡로 반올림해 묶는다."""
    out = []
    for kind in ("sale", "rent"):
        parts = [read(store, kind, c).assign(code=c) for c in codes]
        d = pd.concat(parts, ignore_index=True)
        if kind == "sale":
            d = d[(d["cancel"].str.strip() == "") & (d["how"] != "직거래")]
            d = d.rename(columns={"price": "won"})
        else:
            d = d[d["monthly"].replace("", "0").astype(float) == 0].rename(columns={"deposit": "won"})
        d = d.assign(won=pd.to_numeric(d["won"], errors="coerce"), m2=pd.to_numeric(d["area"], errors="coerce"),
                     day=pd.to_datetime(d["ymd"], format="%Y%m%d", errors="coerce"))
        d = d[(d["won"] > 0) & (d["m2"] > 0) & d["day"].notna()]
        d["month"] = d["day"].dt.to_period("M")
        d["unit"] = (d["code"] + "|" + d["dong"] + "|" + d["jibun"] + "|" + d["apt"] + "|"
                     + d["m2"].round().astype(int).astype(str))
        keep = ["code", "dong", "apt", "m2", "built", "floor", "won", "day", "month", "unit"]
        out.append(d[keep + (["contract"] if kind == "rent" else [])])
    return out


def small_rent(store, codes):
    """혼자 살 만한 작은 아파트(전용 40㎡ 이하)의 새 월세 계약. won은 한 달에 내는 돈(만 원).

    보증금이 크면 월세가 싸 보이므로 보증금 5,000만 원 이하만 본다. 월세의 가운데값이 25만 원이 안 되는 단지는 행복주택 같은 공공임대로 보여 뺀다.
    넣어 두면 2026년 인천에서 월세가 가장 싼 동이 월 5만 원으로 나온다. 원룸 · 오피스텔 · 빌라는 이 자료에 없다.
    """
    d = pd.concat([read(store, "rent", c).assign(code=c) for c in codes], ignore_index=True)
    d = d.assign(won=pd.to_numeric(d["monthly"], errors="coerce"), deposit=pd.to_numeric(d["deposit"], errors="coerce"), m2=pd.to_numeric(d["area"], errors="coerce"),
                 day=pd.to_datetime(d["ymd"], format="%Y%m%d", errors="coerce"))
    d = d[(d["won"] > 0) & (d["deposit"] <= 5000) & (d["m2"] <= 40) & (d["contract"] != "갱신") & d["day"].notna()]
    d = d[d.groupby(["code", "dong", "jibun", "apt"])["won"].transform("median") >= 25]
    return d.assign(month=d["day"].dt.to_period("M"), unit=d["code"] + "|" + d["dong"] + "|" + d["jibun"] + "|" + d["apt"] + "|" + d["m2"].round().astype(int).astype(str))[["code", "dong", "unit", "won", "deposit", "day", "month"]]


def rent_moves(store, codes, last):
    """아파트의 월세가 한 해 사이 오르내린 폭. {"모두": {"모두": [변화(%), 짝, 흔들림], "작은": …}, 시군구 코드: …}. 셈은 오피스텔 · 빌라와 같다(small.pairs · shift).

    같은 단지 · 같은 크기의 새 계약끼리 견주고, 보증금은 월세로 바꿔 더한다. 보증금이 2억 원을 넘으면 전세에 가까워 뺀다.
    2026년 서울로 재니 2억 원까지는 7.7%(바꾸는 비율을 4.5%로 하면 8.0%)였다(2027-01-02).
    """
    from part5_money.small import SIZES, pairs, shift
    d = pd.concat([read(store, "rent", c).assign(code=c) for c in codes], ignore_index=True)
    d = d.assign(ym=d["ymd"].str[:6], unit=d["jibun"] + "|" + d["apt"], won=pd.to_numeric(d["monthly"], errors="coerce").fillna(0), deposit=pd.to_numeric(d["deposit"], errors="coerce"), m2=pd.to_numeric(d["area"], errors="coerce"))
    d = d[(d["won"] > 0) & (d["deposit"] <= 20000) & (d["m2"] > 0) & (d["contract"] != "갱신") & (d["ym"] >= (last - 23).strftime("%Y%m"))]
    d = d[d.groupby(["code", "dong", "unit"])["won"].transform("median") >= 25]
    p = pairs(d, last, cap=20000)["월세"]
    size, out = p.index.get_level_values("size"), {}
    for name, one in (("모두", p), ("작은", p[size <= SIZES["작은"][1]])):
        out.setdefault("모두", {})[name] = shift(one)
        for code, g in one.groupby("code"):
            out.setdefault(code, {})[name] = shift(g)
    return {k: {n: x for n, x in v.items() if x[0] is not None} for k, v in out.items()}


def rent_middle(d, since, need=10):
    """작은 아파트 월세의 가운데값(만 원). need건이 안 되면 None."""
    won = d.loc[d["month"] >= since, "won"]
    return int(round(won.median())) if len(won) >= need else None


def settled(last):
    """거래가 다 신고된 마지막 달. 계약하고 30일 안에 신고하므로, 끝난 지 30일이 안 된 달은 덜 찼다."""
    m = last.to_period("M") - 1
    return m if (last - m.end_time.normalize()).days >= 30 else m - 1


def deals(d, m):
    """m까지 석 달 동안과 그 한 해 앞 같은 석 달의 거래 수."""
    n = lambda end: int(d["month"].between(end - 2, end).sum())  # noqa: E731
    return {"석 달 거래": n(m), "앞해 석 달 거래": n(m - 12)}


def index(d, rounds=300, tol=1e-7):
    """같은 단지 · 면적끼리 견준 달마다의 지수(마지막 = 100). 거래가 MIN_DEALS보다 적은 달은 비운다. 흐름을 그리는 데만 쓴다."""
    if d.empty:
        return pd.Series(dtype=float)
    # 한 번만 거래된 단지 · 면적은 견줄 상대가 없다
    d = d[d.groupby("unit")["month"].transform("nunique") > 1]
    if d.empty:
        return pd.Series(dtype=float)
    y = np.log(d["won"].to_numpy(float))
    u, _ = pd.factorize(d["unit"])
    first = d["month"].min().ordinal
    t = d["month"].map(lambda p: p.ordinal).to_numpy() - first
    nu, nt = np.bincount(u), np.bincount(t)
    b = np.zeros(len(nt))
    for _ in range(rounds):
        a = np.bincount(u, y - b[t]) / nu
        r = np.bincount(t, y - a[u]) / np.maximum(nt, 1)
        r -= r[nt > 0].mean()
        step = np.abs(r - b).max()
        b = r
        if step < tol:
            break
    s = pd.Series(np.exp(b), index=pd.period_range(d["month"].min(), periods=len(nt), freq="M"))
    s[nt < MIN_DEALS] = np.nan
    s = s.dropna()
    return s / s.iloc[-1] * 100 if len(s) else s


def change(d, months, end, window=3, need=20):
    """최근 window달과 그 months달 앞 window달에 모두 팔린 같은 단지 · 면적만 골라 견준 변화(%, 기하평균). need곳이 안 되면 None.

    지수로 내지 않는 까닭: 지수에는 그사이 새로 지은 집의 값 변화도 섞인다. 인천의 2021년 말~2026년 말은 지수로 -17%,
    두 때에 모두 팔린 집만 보면 -23%였다(2026-12-26). 「그때 산 집이 지금 얼마」에 가까운 것은 뒤쪽이다.
    """
    now = d[d["month"] > end - window].groupby("unit")["won"].median()
    then = d[(d["month"] > end - window - months) & (d["month"] <= end - months)].groupby("unit")["won"].median()
    x = np.log(now / then).dropna()
    return round(float(np.exp(x.mean()) - 1) * 100, 1) if len(x) >= need else None


def peak(d, end, need=20, back=60):
    """집값이 가장 비쌌던 석 달. {"때": [첫 달, 끝 달], "그때보다(%)": 지금까지의 변화}. 지금부터 석 달씩 거슬러 끊어 지금(최근 석 달)에도 팔린 같은 단지 · 면적끼리 견준다(change와 같은 셈).

    지금이 가장 비싸면 "그때보다(%)"가 0이다. 짝이 need곳이 안 되는 석 달은 빼고, 남은 석 달이 back개월 치(20개)보다 적으면 None.
    고른 석 달의 표준오차가 3%p를 넘어도 None이다(거래가 적은 곳에서 우연히 높게 나온 때일 수 있다).
    """
    won = d.assign(ago=(end.ordinal - d["month"].dt.year * 12 - d["month"].dt.month + 1 + 1970 * 12) // 3).groupby(["unit", "ago"])["won"].median().unstack()
    if 0 not in won:
        return None
    gap = np.log(won[0]).to_numpy()[:, None] - np.log(won)
    many = gap.notna().sum()
    v = gap.mean()[many >= need].drop(0, errors="ignore")
    if len(v) < back // 3:
        return None
    n = int(v.idxmin()) if v.min() < 0 else 0
    if n and gap[n].std() / np.sqrt(many[n]) > .03:
        return None
    return {"때": [str(end - 3 * n - 2), str(end - 3 * n)], "그때보다(%)": round(float(np.exp(v.min()) - 1) * 100, 1) if n else 0.0}


def jeonse_ratio(sale, rent, months=6):
    """최근 months달 같은 단지 · 면적의 전세 가운데값 ÷ 매매 가운데값(%)의 가운데값."""
    if sale.empty or rent.empty:
        return None, 0
    since = max(sale["month"].max(), rent["month"].max()) - (months - 1)
    j = pd.concat([sale[sale["month"] >= since].groupby("unit")["won"].median().rename("s"),
                   rent[rent["month"] >= since].groupby("unit")["won"].median().rename("r")], axis=1, join="inner")
    return (round(float((j["r"] / j["s"]).median()) * 100, 1), len(j)) if len(j) >= 10 else (None, len(j))


def quarter_medians(d):
    return d.assign(q=d["day"].dt.to_period("Q")).groupby(["unit", "q"])["won"].median()


def buy_or_rent(sale, rent, years, rate):
    """산 분기마다, years년(짝수) 뒤 산 쪽 재산 − 전세 쪽 재산을 처음 집값으로 나눈 값(%)."""
    s, r = quarter_medians(sale), quarter_medians(rent)
    base = pd.concat([s.rename("p0"), r.rename("j0")], axis=1, join="inner").reset_index()

    def later(series, n, name):
        x = series.rename(name).reset_index()
        x["q"] = x["q"] - 4 * n
        return x

    base = base.merge(later(s, years, "p1"), on=["unit", "q"])
    terms = list(range(2, years, 2))  # 전세는 두 해마다 다시 맺는다
    for n in terms:
        base = base.merge(later(r, n, f"j{n}"), on=["unit", "q"])
    if base.empty:
        return base
    p0, g = base["p0"], (1 + rate)
    start = p0 * (1 + buy_tax(p0) + FEE_SALE)                    # 산 쪽이 처음에 쓰는 돈 = 양쪽의 밑천
    # 해마다 드는 보유세 · 수리비는 산 쪽만 낸다. 전세 쪽은 그 돈도 굴린다고 본다
    yearly = p0 * (HOLD_TAX + FIX)
    owner = base["p1"] * (1 - FEE_SALE)
    pot, dep = start - base["j0"] * (1 + FEE_RENT), base["j0"]   # 전세 쪽이 굴리는 돈, 맡긴 전세금
    for y in range(1, years + 1):
        pot = pot * g + yearly
        if y in terms:
            pot, dep = pot - (base[f"j{y}"] - dep), base[f"j{y}"]
    base["차이"] = (owner - (pot + dep)) / p0 * 100
    base["집값"] = ((base["p1"] / p0) ** (1 / years) - 1) * 100
    return base


def persistence(sale, back=8, ahead=8, min_deals=5):
    """지난 back분기에 많이 오른 동이 다음 ahead분기에도 많이 오르나 — 분기마다 순위 상관을 낸다.

    동 값은 두 분기 모두 거래된 단지 · 면적의 오름폭 가운데값이다. 끝과 시작이 같은 값을 나눠 쓰면
    우연히 비싸게 팔린 분기가 「올랐다가 내렸다」로 보이므로, 뒤 구간은 한 분기 띄우고 시작한다.
    """
    q = np.log(quarter_medians(sale)).unstack("q")
    if q.empty:
        return pd.DataFrame()
    q = q.reindex(columns=pd.period_range(q.columns.min(), q.columns.max(), freq="Q"))
    dong = pd.Series(["|".join(u.split("|")[:2]) for u in q.index], index=q.index)

    def moved(a, b):
        d = (q[b] - q[a]).dropna()
        g = d.groupby(dong[d.index])
        return g.median()[g.size() >= min_deals]

    out = []
    cols = list(q.columns)
    for i in range(back, len(cols) - ahead - 1):
        x = pd.concat([moved(cols[i - back], cols[i]).rename("앞"),
                       moved(cols[i + 1], cols[i + 1 + ahead]).rename("뒤")], axis=1, join="inner")
        if len(x) < 15:
            continue
        top = x["앞"] >= x["앞"].quantile(0.8)
        out.append({"분기": str(cols[i]), "동": len(x), "상관": x["앞"].rank().corr(x["뒤"].rank()),
                    "많이 오른 동(%)": (np.exp(x.loc[top, "뒤"].mean()) - 1) * 100,
                    "모든 동(%)": (np.exp(x["뒤"].mean()) - 1) * 100})
    return pd.DataFrame(out)


FLAT = {84: (80, 86), 59: (56, 61)}  # 국민주택 규모 둘의 전용면적(㎡). 분양 면적으로는 34평 · 25평 안팎


def middle(d, since, need=5, size=84):
    """since 달부터 84㎡ 안팎(size=59면 59㎡ 안팎)의 가운데값(만 원). need건이 안 되면 None."""
    won = d[(d["month"] >= since) & d["m2"].between(*FLAT[size])]["won"]
    return int(won.median()) if len(won) >= need else None


def small_flat(s, r, since):
    """59㎡ 안팎의 매매와 전세."""
    return {"59㎡(만원)": middle(s, since, size=59), "전세 59㎡(만원)": middle(r, since, size=59)}


BEFORE_COVID = pd.Period("2019-12", "M")


def older(d, end):
    """2년 · 1년 6개월 전, 코로나19가 번지기 전(2019년 10~12월)과 견준 변화(%)."""
    return {"1년 6개월(%)": change(d, 18, end), "2년(%)": change(d, 24, end), "코로나 전(%)": change(d, (end - BEFORE_COVID).n, end)}


DONG_FROM = 2016


def by_year(d, last, need=8):
    """동의 해마다 84㎡ 안팎 가운데값(만 원). 동이 천 곳이 넘어, 해 이름 없이 DONG_FROM부터 차례로 늘어놓는다. 거래가 모자란 해는 None."""
    got = yearly(d, need)
    v = [got.get(str(y)) for y in range(DONG_FROM, last + 1)]
    return v if any(v) else None


def yearly(sale, need=20):
    """해마다 팔린 84㎡ 안팎의 가운데값(만 원). 「5년 전에는 얼마였어?」에 답하는 데 쓴다. need건이 안 되는 해는 뺀다."""
    d = sale[sale["m2"].between(80, 86)]
    g = d.groupby(d["month"].dt.year)["won"].agg(["median", "size"])
    return {str(y): int(v) for y, v in g[g["size"] >= need]["median"].items()}


def dongs(sale, rent, names, months=12, min_deals=20, small=None):
    """동마다 최근 한 해 거래 수 · ㎡당 값 · 84㎡ 안팎 매매와 전세의 가운데값 · 한 해 변화 · 전세가율."""
    end = sale["month"].max()
    since = end - (months - 1)
    out = []
    for (code, dong), d in sale.groupby(["code", "dong"]):
        n = d[d["month"] >= since]
        if len(n) < min_deals:
            continue
        r = rent[(rent["code"] == code) & (rent["dong"] == dong)]
        more = {} if small is None else {"작은 월세(만원)": rent_middle(small[(small["code"] == code) & (small["dong"] == dong)], since)}
        out.append({"구": names[code], "동": dong, "거래": len(n),
                    "㎡당(만원)": round(float((n["won"] / n["m2"]).median())),
                    "84㎡(만원)": middle(d, since), "전세 84㎡(만원)": middle(r, since), **small_flat(d, r, since), "해마다": by_year(d, end.year),
                    "1년(%)": change(d, 12, end, 6, 8), "3년(%)": change(d, 36, end, 6, 8), "5년(%)": change(d, 60, end, 6, 8), "전세가율(%)": jeonse_ratio(d, r, 12)[0],
                    **deals(d, settled(sale["day"].max())), **more})
    return sorted(out, key=lambda x: -x["거래"])


def summary(store, region):
    names = REGIONS[region]
    sale, rent = load(store, names)
    whole, end = index(sale), sale["month"].max()
    # 갱신 계약은 올림폭이 5%로 묶여 시세보다 싸다. 시세를 보는 전세 지수와 전세가율에서는 뺀다
    fresh = rent[rent["contract"] != "갱신"]
    small, full = small_rent(store, names), settled(sale["day"].max())
    went = rent_moves(store, names, full)

    def row(name, codes):
        s, r = sale[sale["code"].isin(codes)], fresh[fresh["code"].isin(codes)]
        i = index(s)
        since = sale["month"].max() - 11
        n = s[s["month"] >= since]
        return {"구": name, "1년 거래": len(n), "㎡당(만원)": round(float((n["won"] / n["m2"]).median())) if len(n) else None,
                "84㎡(만원)": middle(s, since), "전세 84㎡(만원)": middle(r, since), **small_flat(s, r, since), "해마다 84㎡(만원)": yearly(s), **older(s, end),
                "3달(%)": change(s, 3, end), "1년(%)": change(s, 12, end), "3년(%)": change(s, 36, end), "5년(%)": change(s, 60, end),
                "10년(%)": change(s, 120, end), "최고": peak(s, end), "전세 1년(%)": change(r, 12, end), "전세가율(%)": jeonse_ratio(s, r)[0],
                **deals(s, full), "작은 월세(만원)": rent_middle(small[small["code"].isin(codes)], since), **({"월세 변화": went[codes[0]]} if len(codes) == 1 and went.get(codes[0]) else {}),
                "지수": {str(k): round(float(v), 1) for k, v in i.items()}}

    gu = [row(name, [code]) for code, name in names.items()]
    towns = {}  # 「수원 장안구」처럼 구가 여럿인 도시는 도시 전체도 낸다
    for code, name in names.items():
        if " " in name:
            towns.setdefault(name.split()[0] + "시", []).append(code)
    tests = []
    for years in (2, 4, 6, 10):
        for rate in (0.03, 0.05):
            b = buy_or_rent(sale, rent, years, rate)
            if b.empty:
                continue
            per = b.groupby("q")["차이"].median()
            tests.append({"해": years, "굴린 이자": rate, "견준 수": len(b), "산 분기 수": len(per),
                          "처음": str(per.index.min()), "끝": str(per.index.max()),
                          "산 쪽이 나은 비율(%)": round(float((b["차이"] > 0).mean()) * 100, 1),
                          "산 쪽이 나은 분기(%)": round(float((per > 0).mean()) * 100, 1),
                          "차이 가운데(%)": round(float(b["차이"].median()), 1),
                          "나쁜 10%": round(float(b["차이"].quantile(0.1)), 1),
                          "좋은 10%": round(float(b["차이"].quantile(0.9)), 1),
                          "분기별": {str(k): round(float(v), 1) for k, v in per.items()}})
    p = persistence(sale)
    return {"지역": region, "84㎡(만원)": middle(sale, end - 11), "전세 84㎡(만원)": middle(fresh, end - 11), **small_flat(sale, fresh, end - 11), **older(sale, end), "해마다 84㎡(만원)": yearly(sale), "3달(%)": change(sale, 3, end), "1년(%)": change(sale, 12, end), "3년(%)": change(sale, 36, end), "5년(%)": change(sale, 60, end),
            "10년(%)": change(sale, 120, end), "최고": peak(sale, end), "전세 1년(%)": change(fresh, 12, end), "마지막 거래": str(sale["day"].max().date()), "매매": len(sale), "전세": len(rent),
            "처음": str(sale["month"].min()), "거래 비교": [str(full - 2), str(full)], **deals(sale, full), "작은 월세(만원)": rent_middle(small, end - 11), "월세 변화": went["모두"] | {"까지": full.strftime("%Y%m")}, "지수": {str(k): round(float(v), 1) for k, v in whole.items()},
            "구": gu, "시": [row(name, codes) for name, codes in towns.items() if len(codes) > 1], "동": dongs(sale, fresh, names, small=small), "샀으면": tests,
            "이어짐": None if p.empty else {"분기 수": len(p), "상관 평균": round(float(p["상관"].mean()), 2),
                                         "상관이 양인 분기(%)": round(float((p["상관"] > 0).mean()) * 100),
                                         "많이 오른 동의 다음 2년(%)": round(float(p["많이 오른 동(%)"].mean()), 1),
                                         "모든 동의 다음 2년(%)": round(float(p["모든 동(%)"].mean()), 1),
                                         "분기별": p.round(2).to_dict("records")}}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--store", required=True)
    p.add_argument("--region", default="인천", choices=list(REGIONS))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    s = summary(a.store, a.region)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    print(f"{a.region}: 매매 {s['매매']:,} · 전세 {s['전세']:,} · {s['마지막 거래']}까지 → {a.out}")


if __name__ == "__main__":
    main()
