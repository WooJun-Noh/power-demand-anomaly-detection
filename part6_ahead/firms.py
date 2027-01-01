"""회사마다 앞으로 한 달 동안 주가가 움직일 폭과, 다음 분기 영업이익이 한 해 전보다 늘 확률을 예측한다. 오를지 내릴지는 예측하지 않는다(시험에서 지난 평균 확률보다 낫지 않았다. README.md).

    python -W ignore -m part6_ahead.firms --stocks 폴더 --store data브랜치 --out ask/firm_ahead.json

자료는 비공개 저장소의 stocks 브랜치(stocks_raw.py)다. 날마다의 주가는 내보내지 않고 예측만 낸다.

지키는 것
- 판단하는 날까지 알 수 있던 것만 쓴다. 주가는 그날 종가까지, 재무제표는 공시된 다음 날부터.
- 그날 종가로는 살 수 없으므로 정답은 그다음 거래일의 종가부터 잰다.
- 그날 상장해 있던 회사로 배운다. 나중에 없어진 회사도 들어 있다.
- 예측은 learn/회사/에 남기고 고치지 않는다. 한 달이 지나면 실제 값으로 채점한다.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from analyst.sources.base import now_kst

AHEAD, STEP = 21, 21         # 거래일. 앞으로 한 달, 배울 때 판단하는 날의 간격
LONG = 250                   # 이만큼은 상장해 있어야 예측한다
WAYS = ["v5", "v10", "v21", "v63", "v250", "pk5", "pk21", "pk63", "ew", "m5", "m21", "m63"]
FEW = ["v5", "v21", "v63"]   # 지난 한 주 · 한 달 · 석 달만 보는 방법과 반씩 섞는다. 하나씩 쓸 때보다 낫다
RULE = "v63"                 # 견줄 간단한 규칙: 지난 석 달만큼 움직인다
SIDES = (.1, .9)             # 열에 여덟이 들 범위
GBM = dict(n_estimators=250, learning_rate=.03, num_leaves=31, min_child_samples=200, subsample=.7, subsample_freq=1, colsample_bytree=.5, reg_lambda=5, verbose=-1, n_jobs=-1, seed=1)


# ── 주가 ──────────────────────────────────────────────

def load(folder):
    """→ 거래일 목록과 날 × 회사의 표들. 등락은 거래소가 준 대비로 셈해 액면분할과 권리락에 흔들리지 않는다. 배당은 넣지 않는다."""
    p = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob("price_*.parquet"))])
    p = p[p["시장"] < 2].drop_duplicates(["날", "코드"], keep="last")
    p = p.sort_values(["코드", "날"])
    was = p.groupby("코드")[["종가", "주식수", "거래량"]].shift()
    base = p["종가"] - p["대비"]
    again = (was["거래량"] == 0) & (was["주식수"] == p["주식수"]) & (base / was["종가"]).between(.4, 2.5)
    base = base.where(~again, was["종가"])  # 거래가 멈췄다 다시 열린 날의 기준가격은 그날 아침에 새로 정한 값이라 앞의 종가와 견준다. 차이가 아주 크면 주식을 합치거나 쪼갠 것이라 기준가격을 그대로 쓴다
    r = np.log((p["종가"] / base).where(base > 0))
    p = p.assign(등락=r.where(r < 1.4))  # 하루에 가장 많이 오를 수 있는 것은 상장 첫날의 네 배. 그보다 크면 자료가 틀린 것
    days = pd.DatetimeIndex(sorted(p["날"].unique()))
    w = {c: p.pivot(index="날", columns="코드", values=c).reindex(days) for c in ("종가", "등락", "고가", "저가", "거래량", "거래대금", "시가총액")}
    last = p.sort_values("날").groupby("코드").last()
    m = w["시가총액"].shift()
    w["장"] = (np.expm1(w["등락"]) * m).sum(axis=1).div(m.where(w["등락"].notna()).sum(axis=1)).pipe(np.log1p)
    ok = (w["저가"] > 0) & (w["거래량"] > 0)
    w["폭"] = np.log(w["고가"] / w["저가"].where(ok)) ** 2 / (4 * np.log(2))
    return days, w, last[["이름", "시장"]]


def wanted(names):
    """보통주만. 우선주(코드 끝이 0이 아님)와 스팩, 리츠는 움직이는 까닭이 달라 뺀다."""
    return names.index[names.index.str.endswith("0") & ~names["이름"].str.contains("스팩|리츠")]


def look(w, i, codes):
    """i번째 날 종가까지로 만든 힌트."""
    r, c, v, m = (w[k].iloc[i - LONG + 1:i + 1] for k in ("등락", "종가", "거래대금", "시가총액"))
    x = pd.DataFrame(index=c.columns)
    for n in (5, 10, 21, 63, 250):
        x[f"v{n}"] = r.iloc[-n:].std()
    for n in (5, 21, 63):
        x[f"pk{n}"] = np.sqrt(w["폭"].iloc[i - n + 1:i + 1].mean())
        x[f"m{n}"] = w["장"].iloc[i - n + 1:i + 1].std()
    x["ew"] = np.sqrt((r.iloc[-126:] ** 2).ewm(alpha=.06).mean().iloc[-1])
    for n in (5, 21, 63, 250):
        x[f"r{n}"] = r.iloc[-n:].sum()
    line = r.fillna(0).cumsum()
    x["high"], x["low"] = line.iloc[-1] - line.max(), line.iloc[-1] - line.min()
    x["max21"], x["min21"], x["max63"] = r.iloc[-21:].max(), r.iloc[-21:].min(), r.iloc[-63:].abs().max()
    x["size"], x["turn"] = np.log(m.iloc[-1]), np.log((v.iloc[-21:].mean() / m.iloc[-1]).clip(1e-7))
    x["busy"] = np.log(v.iloc[-5:].mean() / v.iloc[-63:].mean())
    x["mr21"], x["mr250"] = w["장"].iloc[i - 20:i + 1].sum(), w["장"].iloc[i - LONG + 1:i + 1].sum()
    live = c.iloc[-1].notna() & (c.notna().sum() >= LONG - 5) & ((w["거래량"].iloc[i - 19:i + 1] > 0).sum() >= 18)
    return x[live & x.index.isin(codes)]


def came(w, i):
    """i번째 날에 판단했다면 그 뒤에 온 것: 한 달 사이의 등락과 하루 흔들림."""
    f = w["등락"].iloc[i + 2:i + 2 + AHEAD]
    return pd.DataFrame({"y": f.sum(min_count=1), "s": f.std().where(f.notna().sum() >= .6 * AHEAD)})


def table(w, codes, last):
    """last번째 날에 판단하는 데 쓸 수 있는 지난 표본들. 정답이 그날까지 다 나온 것만."""
    at = range(last - 1 - AHEAD, LONG - 1, -STEP)
    return pd.concat([look(w, i, codes).join(came(w, i)).assign(i=i) for i in at]).dropna(subset=["y", "s"])


def logs(x):
    return np.log(x[WAYS].clip(lower=.002)).fillna(np.log(.03))


class Width:
    """앞으로 한 달의 하루 흔들림을 배우고, 그것으로 한 달 뒤 값의 범위를 낸다."""

    def __init__(self, t):
        import lightgbm as lgb
        y, a = np.log(t["s"].clip(lower=.002)), logs(t)
        self.few = Ridge(1).fit(a[FEW], y)
        self.line = Ridge(1).fit(a, y)
        rest = self.columns(t)
        self.tree = lgb.LGBMRegressor(**GBM).fit(rest, y - self.line.predict(a))
        self.shift = (y - np.log(t[RULE].clip(lower=.002))).mean()
        self.sides = [(t["y"] / np.exp((self.line.predict(a) + self.few.predict(a[FEW])) / 2)).quantile(q) for q in SIDES]
        self.plain = [(t["y"] / t[RULE].clip(lower=.002)).quantile(q) for q in SIDES]

    @staticmethod
    def columns(x):
        return pd.concat([logs(x), x[["r5", "r21", "r63", "r250", "high", "low", "max21", "min21", "max63", "size", "turn", "busy", "mr21", "mr250"]]], axis=1)

    def __call__(self, x):
        a = logs(x)
        s = np.exp((self.line.predict(a) + self.tree.predict(self.columns(x)) + self.few.predict(a[FEW])) / 2)
        v = x[RULE].clip(lower=.002)
        return pd.DataFrame({"s": s, "아래": s * self.sides[0], "위": s * self.sides[1], "규칙": v * np.exp(self.shift), "규칙아래": v * self.plain[0], "규칙위": v * self.plain[1]}, index=x.index)


# ── 실적 ──────────────────────────────────────────────

NAMES = {"매출액": "rev", "수익(매출액)": "rev", "영업수익": "rev", "매출": "rev", "영업이익": "op", "영업이익(손실)": "op", "당기순이익": "net", "당기순이익(손실)": "net", "자산총계": "assets", "부채총계": "debt", "자본총계": "equity"}
SEE = {1: "05-20", 2: "08-20", 3: "11-20", 4: "04-05"}  # 그 분기의 보고서가 거의 다 나온 날. 이날 다음 분기를 예측한다
EARN = ["d0", "d1", "d2", "d3", "ago", "ago2", "now", "now1", "now2", "over", "gap", "gap1", "g0", "g1", "g2", "g3", "lev", "opm", "size", "dilu", "all", "allg", "quarter"]
TREE = dict(n_estimators=300, learning_rate=.03, num_leaves=15, min_child_samples=100, subsample=.7, subsample_freq=1, colsample_bytree=.5, reg_lambda=5, verbose=-1, n_jobs=-1, seed=1)


def quarters(folder):
    """회사 × 분기의 한 분기 값. t는 해 × 4 + 분기 - 1. 연결 재무제표가 있으면 그것만 쓴다. filed는 그 값이 공시된 날(고쳐 냈으면 고친 날)."""
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob("accounts_*.parquet"))])
    d = d[d["currency"].fillna("KRW").eq("KRW")]
    d = d.assign(k=d["account_nm"].str.replace(" ", "").map(NAMES), filed=pd.to_datetime(d["rcept_no"].str[:8]), t=d["bsns_year"].astype(int) * 4 + d["분기"] - 1).dropna(subset=["k"])
    key = ["corp_code", "t"]
    both = d.groupby(key)["fs_div"].transform(lambda s: (s == "CFS").any())
    d = d[(d["fs_div"] == "CFS") | ~both].drop_duplicates([*key, "k"])
    flow = d["k"].isin(["rev", "op", "net"])
    d["v"] = np.where(flow & d["분기"].isin([2, 3]), d["thstrm_add_amount"], d["thstrm_amount"])  # 손익은 그해 첫날부터의 누적
    k = d.pivot(index=key, columns="k", values="v").join(d.groupby(key).agg(filed=("filed", "max"), code=("stock_code", "first"), 분기=("분기", "first")))
    for c in ("rev", "op", "net"):
        k[c] = np.where(k["분기"] == 1, k[c], k[c] - back(k, c, 1))
    return k


def back(k, c, n):
    """n분기 앞의 값."""
    at = pd.MultiIndex.from_arrays([k.index.get_level_values(0), k.index.get_level_values(1) - n])
    return k[c].reindex(at).to_numpy()


def growth(a, b):
    return np.log(np.where(a > 0, a, np.nan) / np.where(b > 0, b, np.nan)).clip(-2, 2)


def clues(k):
    """분기 t의 보고서까지 본 사람이 t+1의 영업이익이 한 해 전보다 느는지(up) 맞힐 때 쓸 힌트."""
    a, x = k["assets"].where(k["assets"] > 0), pd.DataFrame(index=k.index)
    for n in range(4):
        x[f"d{n}"], x[f"g{n}"] = (back(k, "op", n) - back(k, "op", n + 4)) / a, growth(back(k, "rev", n), back(k, "rev", n + 4))
    x["ago"], x["ago2"], x["now"], x["now1"], x["now2"] = back(k, "op", 3) / a, back(k, "op", 7) / a, k["op"] / a, back(k, "op", 1) / a, back(k, "op", 2) / a
    year, sold = sum(back(k, "op", n) for n in range(4)), sum(back(k, "rev", n) for n in range(4))
    x["over"] = x["ago"] - year / 4 / a
    x["gap"], x["gap1"] = x["now"] - x["ago"], x["now1"] - x["ago"]  # 지난 분기만큼 벌면 한 해 전보다 얼마나 느는가. 하나만 쓴다면 이것이 가장 세다
    x["lev"], x["opm"] = (k["debt"] / k["equity"].where(k["equity"] > 0)).clip(0, 20), (year / pd.Series(sold, k.index).where(sold > 0)).clip(-3, 1)
    x["size"], x["dilu"] = np.log(a), growth(k["equity"].to_numpy(), back(k, "equity", 4))
    t = k.index.get_level_values(1)
    x["all"], x["allg"] = x["d0"].gt(0).where(x["d0"].notna()).astype(float).groupby(t).transform("mean"), x["g0"].groupby(t).transform("median")
    x["quarter"] = (t + 1) % 4 + 1
    nxt, ago = back(k, "op", -1), back(k, "op", 3)
    x["up"] = np.where(np.isnan(nxt.astype(float)) | np.isnan(ago.astype(float)), np.nan, nxt > ago)
    seen = pd.concat([pd.Series(back(k, "filed", n), k.index) for n in range(8)], axis=1).max(axis=1)  # 힌트에 든 값이 모두 공시된 날
    x["day"] = pd.to_datetime([f"{v // 4 + (v % 4 == 3)}-{SEE[v % 4 + 1]}" for v in t])
    x["seen"], x["known"], x["code"] = seen, seen < x["day"], k["code"]
    return x


class Profit:
    """다음 분기 영업이익이 한 해 전 같은 분기보다 늘 확률. 견줄 규칙은 「지난 분기만큼 번다」이고, 한 줄은 그 차이의 크기까지 본 로지스틱이다."""

    def __init__(self, x, t):
        import lightgbm as lgb
        from sklearn.linear_model import LogisticRegression
        old = x[(x.index.get_level_values(1) < t) & x["up"].notna() & x["d0"].notna() & x["known"]]
        self.tree = lgb.LGBMClassifier(**TREE).fit(old[EARN], old["up"])
        self.line = LogisticRegression().fit(self.squash(old), old["up"])
        self.same = old["up"].groupby(old["gap"] > 0).mean()

    @staticmethod
    def squash(x):
        g = x["gap"].fillna(0)
        return pd.DataFrame({"gap": np.sign(g) * np.log1p(g.abs() * 100), "+": (g > 0).astype(float), "all": x["all"]})

    def __call__(self, x):
        return pd.DataFrame({"p": self.tree.predict_proba(x[EARN])[:, 1], "한 줄": self.line.predict_proba(self.squash(x))[:, 1], "규칙": (x["gap"] > 0).map(self.same)}, index=x.index)


# ── 남기고 채점하기 ──────────────────────────────────

KEEP = 5  # 거래일. 이만큼 지날 때마다 하나씩 남겨 채점한다. 날마다 남기면 거의 같은 예측이 되풀이된다


def pinball(y, q, a):
    return np.maximum(a * (y - q), (a - 1) * (y - q))


def score_width(w, days, store):
    """한 달이 지난 예측을 실제 값과 견준다."""
    rows = []
    for f in sorted((store / "폭").glob("*.csv")):
        i = days.get_indexer([pd.Timestamp(f.stem)])[0]
        if i < 0 or i + 2 + AHEAD > len(days):
            continue
        d = pd.read_csv(f, dtype={"코드": str}).set_index("코드").join(came(w, i), how="inner").dropna(subset=["y", "s"])
        lose = lambda a, b: float(np.mean([pinball(d["y"], d[a], SIDES[0]).mean(), pinball(d["y"], d[b], SIDES[1]).mean()]))  # noqa: B023, E731
        rows.append({"날": f.stem, "회사": len(d), "안": round(float(d["y"].between(d["아래"], d["위"]).mean()), 4), "오차": round(lose("아래", "위") * 100, 4), "규칙": round(lose("규칙아래", "규칙위") * 100, 4)})
    return rows


def score_profit(x, store):
    rows = []
    for f in sorted((store / "실적").glob("*.csv")):
        year, q = map(int, f.stem.split("-"))
        t = year * 4 + q - 2  # 예측한 분기의 앞 분기가 힌트의 자리다
        d = pd.read_csv(f, dtype={"corp_code": str}).set_index("corp_code")
        if t not in x.index.get_level_values(1):
            continue
        d = d.join(x.xs(t, level=1)["up"], how="inner").dropna(subset=["up"])
        if len(d) < .7 * len(pd.read_csv(f)):  # 보고서가 거의 다 나온 뒤에 채점한다
            continue
        rows.append({"분기": f.stem, "회사": len(d), **{b: round(float(((d[a] > .5) == (d["up"] > 0)).mean()), 4) for a, b in (("p", "맞힘"), ("규칙", "규칙"))}, "브라이어": round(float(((d["p"] - d["up"]) ** 2).mean()), 4)})
    return rows


def next_profit(e, codes, names, keep):
    """→ ([해, 분기], {코드: 늘 확률}, 채점). 분기마다 한 번만 예측하고 고치지 않는다."""
    ready = e[e["day"] <= pd.Timestamp(now_kst().date())]
    t = int(ready.index.get_level_values(1).max())
    year, q = (t + 1) // 4, (t + 1) % 4 + 1
    f = keep / f"실적/{year}-{q}.csv"
    if not f.exists():
        now = ready.xs(t, level=1, drop_level=False)
        now = now[now["d0"].notna() & now["ago"].notna() & now["code"].isin(codes)]
        r = Profit(e, t)(now).droplevel(1).assign(코드=now["code"].to_numpy())
        r.assign(이름=r["코드"].map(names)).round(4).to_csv(f, index_label="corp_code")
    return [year, q], pd.read_csv(f, dtype={"코드": str}).set_index("코드")["p"].to_dict(), score_profit(e, keep)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--stocks", type=Path, required=True)
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    keep = a.store / "learn/회사"
    for k in ("폭", "실적"):
        (keep / k).mkdir(parents=True, exist_ok=True)
    days, w, names = load(a.stocks)
    codes, i = wanted(names), len(days) - 1
    x = look(w, i, codes)
    wide = Width(table(w, codes, i))(x)
    wide.insert(0, "이름", names["이름"])
    old = sorted((keep / "폭").glob("*.csv"))
    if not old or i - days.searchsorted(pd.Timestamp(old[-1].stem)) >= KEEP:
        wide.round(5).to_csv(keep / f"폭/{days[i]:%Y-%m-%d}.csv", index_label="코드")

    score, quarter, earn = {"폭": score_width(w, days, keep), "실적": []}, None, {}
    if list(a.stocks.glob("accounts_*.parquet")):
        quarter, earn, score["실적"] = next_profit(clues(quarters(a.stocks)), x.index, names["이름"], keep)
    (keep / "점수.json").write_text(json.dumps(score, ensure_ascii=False, indent=1), encoding="utf-8")
    pct = lambda v: round(float(np.expm1(v)) * 100, 1)  # noqa: E731
    out = {"만든 때": f"{now_kst():%Y-%m-%d %H:%M}", "날": f"{days[i]:%Y-%m-%d}", "분기": quarter, "점수": {k: v[-12:] for k, v in score.items()},
           "회사": {n: [pct(lo), pct(hi), round(float(earn[c]) * 100) if c in earn else None] for c, n, lo, hi in zip(wide.index, wide["이름"], wide["아래"], wide["위"])}}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print("회사", len(wide), "· 실적", len(earn), "· 채점", {k: len(v) for k, v in score.items()})


if __name__ == "__main__":
    main()
