"""회사마다 한 주 · 한 달 · 석 달 뒤의 주가를 값 하나로 예측하고, 맞혔는지 채점한다.

    python -W ignore -m part6_ahead.price --stocks 폴더 --store data브랜치 --out ask/firm_price.json

네 가지를 합친다: 주가 흐름, 재무제표, 기사, 시장과 환율.
1. 시장이 어떻게 될지(시장과 환율)와 2. 그 회사가 시장보다 얼마나 나을지(주가 흐름, 재무제표, 기사)를 따로 배워 더한다.
   시장은 하루에 값이 하나뿐이라 배울 것이 적고, 회사는 2천 곳이 넘어 배울 것이 많다. 한데 섞으면 시장을 외워 버린다.
3. 예상이 지나치게 크지 않게 줄인다. 얼마나 줄일지도 지난 예상이 얼마나 맞았는지로 정한다.
무엇이 예상을 얼마나 움직였는지는 재료마다 나눠 낸다. 나눈 것을 더하면 예상이 된다.

지키는 것
- 판단하는 날 종가까지 알 수 있던 것만 쓴다. 재무제표는 공시된 다음 날부터, 기사는 장이 끝난 오후 3시 30분까지 잡힌 것만.
- 그날 상장해 있던 회사로 배운다. 나중에 없어진 회사도 들어 있다.
- 예측은 learn/회사/주가/에 남기고 고치지 않는다. 그날이 오면 실제 값으로 채점하고, 「그대로다」와 견준다.
"""

import argparse
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.sources.base import now_kst
from part5_money.charts import PARTS, part

from .firms import LONG, SIDES, Width, back, clues, load, quarters, table, wanted
from .firms import look as seen

AHEAD = (5, 21, 63)  # 거래일. 한 주, 한 달, 석 달
STEP = 5             # 배울 때 판단하는 날의 간격
CLOSE = pd.Timedelta(hours=15, minutes=30)
CHART = ["r5", "r21", "r63", "r126", "r250", "v21", "v250", "high", "low", "max21", "turn", "busy", "illiq", "size"]
BOOKS = ["ep", "opp", "bp", "sp", "opm", "roa", "lev", "g0", "g1", "dop", "dop1", "gapm", "dilu", "yearup"]
PART = .75           # 배운 것을 이만큼만 믿는다. 고르는 기간에 크게 예상할수록 더 빗나갔다
NEWS = ["n5", "n21", "fresh", "tone5", "tone21", "toneup", "fin5", "fin21", "word5", "word21"]
AROUND = ["beta", "betam", "코스닥b", "코스닥m", "달러b", "달러m", "엔b", "엔m", "금리b", "금리m", "나스닥b", "나스닥m"]  # b: 그 회사가 그것에 얼마나 따라 움직였나, m: 그것이 한 달 사이 움직인 만큼을 곱한 것
GROUPS = {"주가 흐름": CHART, "재무제표": BOOKS, "기사": NEWS, "시장과 환율": AROUND}


def outside(folder, days):
    """우리 시장과 그 밖의 날마다 등락. 그날 종가까지 알 수 있던 것만 담는다."""
    o = pd.read_parquet(Path(folder) / "outside.parquet").reindex(days, method="ffill", limit=5)
    return pd.DataFrame({"시장": np.log(o["코스피"]).diff(), "코스닥": np.log(o["코스닥"]).diff() - np.log(o["코스피"]).diff(), "달러": np.log(o["달러"]).diff(), "엔": np.log(o["엔"]).diff(), "금리": o["국고채"].diff(),
                         "나스닥": np.log(o["나스닥 100"]).diff().shift()}).fillna(0)  # 미국 장은 우리 장이 끝난 뒤에 닫으므로 하루 앞의 것


class Panel:
    """날 × 회사의 표들을 한 번 만들어 두고, 날마다의 힌트를 뽑는다."""

    def __init__(self, folder):
        folder = Path(folder)
        self.days, self.w, self.names = load(folder)
        self.codes = wanted(self.names)
        w = {k: v.reindex(columns=self.codes) if isinstance(v, pd.DataFrame) else v for k, v in self.w.items()}
        self.w, r = w, w["등락"]
        self.line = r.fillna(0).cumsum()
        self.price = w["종가"]
        self.market = w["장"].fillna(0)
        self.books = books(folder)
        self.news = News(folder, self.days, self.codes)
        self.words = None if self.news.none else Words(self.news, self.line, self.market)
        self.out = outside(folder, self.days).drop(columns="시장")

    def look(self, i):
        w, r = self.w, self.w["등락"].iloc[i - LONG + 1:i + 1]
        v, m, q = w["거래대금"].iloc[i - 62:i + 1], w["시가총액"].iloc[i], w["거래량"].iloc[i - 19:i + 1]
        x = pd.DataFrame(index=self.codes)
        for n in (5, 21, 63, 126):
            x[f"r{n}"] = r.iloc[-n:].sum()
        x["r250"] = r.iloc[:-21].sum()  # 마지막 한 달은 거꾸로 가는 일이 많아 따로 본다
        x["v21"], x["v250"], x["max21"] = r.iloc[-21:].std(), r.std(), r.iloc[-21:].max()
        line = r.fillna(0).cumsum()
        x["high"], x["low"] = line.iloc[-1] - line.max(), line.iloc[-1] - line.min()
        x["turn"], x["busy"] = np.log((v.iloc[-21:].mean() / m).clip(1e-7)), np.log(v.iloc[-5:].mean() / v.mean())
        x["illiq"] = np.log((r.iloc[-63:].abs() / v.where(v > 0)).mean())
        a, b = r.iloc[-126:].fillna(0), self.market.iloc[i - 125:i + 1]
        z = np.column_stack([b, self.out.iloc[i - 125:i + 1]])
        z = z - z.mean(axis=0)
        fit = np.linalg.solve(z.T @ z + np.diag(z.var(axis=0) * 20 + 1e-12), z.T @ (a - a.mean()).to_numpy())
        for n, name in enumerate(("beta", "코스닥", "달러", "엔", "금리", "나스닥")):
            x[name if n == 0 else name + "b"] = fit[n]
            x[name + "m"] = fit[n] * (self.market if n == 0 else self.out[name]).iloc[i - 20:i + 1].sum()
        x["size"] = np.log(m)
        x = x.join(worth(self.books, self.days[i], m)).join(self.news(i))
        x["word5"], x["word21"] = self.words(i) if self.words else (np.nan, np.nan)
        live = self.price.iloc[i].notna() & (self.price.iloc[i - LONG + 1:i + 1].notna().sum() >= LONG - 5) & ((q > 0).sum() >= 18)
        return x[live]

    def came(self, i, h):
        """i번째 날 종가에서 h거래일 뒤 종가까지의 로그 등락과, 그사이 시장의 등락. 사라진 회사는 마지막 값까지."""
        return self.line.iloc[i + h] - self.line.iloc[i], self.market.iloc[i + 1:i + h + 1].sum()


def books(folder):
    """회사 × 분기의 값과 힌트. seen은 그 값이 모두 공시된 날."""
    k = quarters(folder)
    x = clues(k)
    a = k["assets"].where(k["assets"] > 0)
    f = pd.DataFrame({"코드": k["code"], "seen": x["seen"], "t": k.index.get_level_values(1), "자산": a, "자본": k["equity"], "부채": k["debt"]})
    for c in ("rev", "op", "net"):
        f[c + "4"] = sum(back(k, c, n) for n in range(4))
    f["dop"], f["dop1"], f["g0"], f["g1"], f["dilu"] = k["op"] - back(k, "op", 4), back(k, "op", 1) - back(k, "op", 5), x["g0"], x["g1"], x["dilu"]
    f["gapm"] = k["op"] - back(k, "op", 3)
    f["yearup"] = f["op4"] - sum(back(k, "op", n) for n in range(4, 8))
    f = f.reset_index(drop=True).dropna(subset=["코드", "seen"]).sort_values(["코드", "seen", "t"])
    return f[f["t"] == f.groupby("코드")["t"].cummax()]  # 옛 분기를 나중에 고쳐 낸 줄은 새 분기를 가리지 않게 뺀다


def worth(f, day, m):
    """그날까지 공시된 가장 새 분기로 본 회사의 값어치와 벌이. 아홉 달 넘게 새 보고서가 없으면 비운다."""
    d = f[(f["seen"] < day) & (f["seen"] > day - pd.Timedelta(days=270))].groupby("코드").last().reindex(m.index)
    x = pd.DataFrame({"ep": d["net4"] / m, "opp": d["op4"] / m, "bp": d["자본"] / m, "sp": d["rev4"] / m}, index=m.index)
    x["opm"], x["roa"] = (d["op4"] / d["rev4"].where(d["rev4"] > 0)).clip(-3, 1), d["op4"] / d["자산"]
    x["lev"] = (d["부채"] / d["자본"].where(d["자본"] > 0)).clip(0, 20)
    x["g0"], x["g1"], x["dilu"] = d["g0"], d["g1"], d["dilu"]
    for a, b in (("dop", "dop"), ("dop1", "dop1"), ("gapm", "gapm"), ("yearup", "yearup")):
        x[a] = d[b] / m
    return x


class News:
    """회사마다 기사가 얼마나, 어떤 말투로 나왔는지. 말투는 같은 때의 모든 한국어 기사와 견준 값이다."""
    CALM = 3  # 기사가 이만큼은 있어야 그 회사의 말투를 절반 믿는다

    def __init__(self, folder, days, codes):
        self.codes, got, whole = codes, [], []
        years = sorted(int(f.stem[-4:]) for f in folder.glob("price_*.parquet"))
        for f in sorted(folder.glob("news_*.parquet")):
            d = pd.read_parquet(f)
            who = pd.read_parquet(folder / f"price_{min(max(int(f.stem[5:9]), years[0]), years[-1])}.parquet", columns=["날", "코드", "이름"]).drop_duplicates(["이름", "코드"]).drop_duplicates("이름").set_index("이름")["코드"]
            got.append(d.assign(코드=d["회사"].map(who)))
            whole.append(pd.read_parquet(folder / f.name.replace("news", "all")))
        self.none = not got
        if self.none:
            return
        d = pd.concat(got)
        d = d[d["코드"].isin(codes)].sort_values("때").drop_duplicates(["제목", "코드"]).reset_index(drop=True)
        d["자리"] = (days + CLOSE).searchsorted(pd.to_datetime(d["때"]))
        self.rows = d = d[d["자리"] < len(days)]
        a = pd.concat(whole).drop_duplicates("날").set_index("날")
        a.index = pd.to_datetime(a.index)
        usual = a[["말투"]].assign(재무=a["좋음"] - a["나쁨"]).rolling(21, min_periods=5).mean().reindex(pd.to_datetime(d["때"].str[:10]))
        d["말"], d["재"] = d["말투"].to_numpy() - usual["말투"].to_numpy(), (d["좋음"] - d["나쁨"]).to_numpy() - usual["재무"].to_numpy()
        flat = lambda v: d.assign(v=v).pivot_table(index="자리", columns="코드", values="v", aggfunc="sum").reindex(index=range(len(days)), columns=codes).fillna(0).cumsum()  # noqa: E731
        self.n, self.tone, self.fin = flat(1.), flat(d["말"].fillna(0)), flat(d["재"].fillna(0))
        self.first = int(d["자리"].min())

    def __call__(self, i):
        x = pd.DataFrame(index=self.codes, columns=[c for c in NEWS if not c.startswith("word")], dtype=float)
        if self.none or i - 21 < self.first:
            return x
        on = lambda s, n: s.iloc[i] - s.iloc[max(i - n, 0)]  # noqa: E731
        n5, n21, n63 = (on(self.n, n) for n in (5, 21, 63))
        x["n5"], x["n21"] = np.log1p(n5), np.log1p(n21)
        x["fresh"] = np.log((n5 + 1) / (n63 * 5 / min(63, i - self.first) + 1))
        x["tone5"], x["tone21"] = on(self.tone, 5) / (n5 + self.CALM), on(self.tone, 21) / (n21 + self.CALM)
        x["toneup"] = x["tone5"] - on(self.tone, 63) / (n63 + self.CALM)
        x["fin5"], x["fin21"] = on(self.fin, 5) / (n5 + self.CALM), on(self.fin, 21) / (n21 + self.CALM)
        return x


class Words:
    """제목에 어떤 말이 든 기사 뒤에 그 회사가 시장보다 나았는지 배워, 새 기사의 제목에 점수를 매긴다. 사람이 좋은 말과 나쁜 말을 고르지 않는다."""
    EVERY, FIRST, LEAST, SIZE = 60, 120, 2000, 2 ** 18  # 거래일. 이만큼마다 다시 배운다 · 첫 번째는 이만큼 모인 뒤 · 배울 기사 수 · 말을 담을 칸 수

    def __init__(self, news, line, market, h=21):
        """line: 날 × 회사의 이어 붙인 로그 등락. 점수는 늘 그 기사보다 앞의 기사로만 배운 것이다."""
        from sklearn.feature_extraction.text import HashingVectorizer
        from sklearn.linear_model import Ridge
        d = news.rows
        rel = line.sub(market.cumsum(), axis=0)
        y = (rel.shift(-h) - rel).pipe(lambda v: v.sub(v.median(axis=1), axis=0)) / (line.diff().rolling(250, min_periods=60).std().clip(.005, .1) * h ** .5)
        col = {c: n for n, c in enumerate(rel.columns)}
        at, who = d["자리"].to_numpy(), d["코드"].map(col).to_numpy()
        z = np.clip(y.to_numpy()[at, who], -3, 3)
        text = [re.sub(r"\d+", "0", t.replace(n, " ")) for t, n in zip(d["제목"], d["회사"])]
        X = HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=self.SIZE, binary=True).transform(text)
        score = np.full(len(d), np.nan)
        for cut in range(int(at.min()) + self.FIRST, len(line), self.EVERY):
            old = (at + h < cut) & np.isfinite(z)
            new = (at >= cut) & (at < cut + self.EVERY)
            if old.sum() < self.LEAST or not new.any():
                continue
            self.model = Ridge(30, solver="lsqr", max_iter=60).fit(X[old], z[old])
            score[new] = self.model.predict(X[new])
        self.score = pd.Series(score, d.index)
        m = pd.DataFrame({"자리": at, "코드": d["코드"].to_numpy(), "v": score}).dropna()
        flat = lambda f: m.pivot_table(index="자리", columns="코드", values="v", aggfunc=f).reindex(index=range(len(line)), columns=line.columns).fillna(0).cumsum()  # noqa: E731
        self.sum, self.n = flat("sum"), flat("count")
        self.first = int(m["자리"].min()) if len(m) else len(line)

    def __call__(self, i):
        """지난 한 주와 한 달의 점수 평균. 기사가 적으면 0에 가깝게 줄인다."""
        if i - 21 < self.first:
            return np.nan, np.nan
        on = lambda n: (self.sum.iloc[i] - self.sum.iloc[i - n]) / (self.n.iloc[i] - self.n.iloc[i - n] + News.CALM)  # noqa: E731
        return on(5), on(21)


# ── 배우고 예측하기 ──────────────────────────────────

TREE = dict(objective="regression_l1", n_estimators=300, learning_rate=.05, num_leaves=15, min_child_samples=500, subsample=.5, subsample_freq=1, colsample_bytree=.4, reg_lambda=50, verbose=-1, n_jobs=-1, seed=1)
USED = [c for g in GROUPS.values() for c in g]


NONE = {c: -.5 if c in ("n5", "n21") else 0. for c in NEWS}  # 기사가 없는 회사의 자리


def rank(x):
    """그날 회사들 사이의 자리(-0.5~0.5). 해마다 시장이 달라도 같은 자로 잰다.

    기사가 없어 0인 회사가 절반을 넘으므로, 기사의 힌트는 0이 아닌 회사끼리만 줄을 세우고 0은 늘 같은 자리에 둔다. 함께 줄을 세우면 0의 자리가 그날 기사가 난 회사 수에 따라 달라져, 회사가 아니라 날짜를 외우게 된다."""
    few = x[list(NONE)]
    return (x[USED].assign(**few.where(few != 0)).rank(pct=True) - .5).fillna(NONE).astype("float32")


def steady(x, h):
    """그 회사가 h거래일 동안 보통 움직이는 크기. 정답을 이것으로 나눠, 많이 흔들리는 회사가 배움을 끌고 가지 않게 한다."""
    return x["v250"].clip(.005, .1) * h ** .5


def lessons(p, last):
    """last번째 날에 쓸 수 있는 지난 표본들. z5 · z21 · z63은 시장과 견준 등락을 그 회사의 보통 크기로 나눈 것이고, 그날까지 다 나오지 않은 것은 비운다."""
    got = []
    for i in range(last - min(AHEAD), LONG - 1, -STEP):
        x = p.look(i)
        t = rank(x).assign(i=i)
        for h in AHEAD:
            if i + h <= last:
                y, m = p.came(i, h)
                t[f"z{h}"] = ((y.reindex(x.index) - m) / steady(x, h)).clip(-4, 4)
        got.append(t)
    return pd.concat(got)


class Price:
    """h거래일 뒤 주가가 시장보다 얼마나 더 오르내릴지. 시장 전체는 지금과 같다고 둔다(한국 지수 서른 해로 시험했을 때 어떤 힌트로도 「그대로」보다 덜 빗나가지 않았다).

    주가 흐름 · 재무제표 · 시장을 먼저 나무로 배우고, 그것으로 설명하고 남은 것을 기사로 배워 더한다. 한꺼번에 배우면 기사의 잡음이 나머지까지 흐려 더 빗나갔다."""
    REST, CALM = [c for c in USED if c not in NEWS], .2 / 12  # 기사의 무게를 줄이는 몫

    def __init__(self, t, h):
        import lightgbm as lgb
        t = t[t[f"z{h}"].notna()]
        self.h, self.tree = h, lgb.LGBMRegressor(**TREE).fit(t[self.REST], t[f"z{h}"])
        t = t[t["n21"] > NONE["n21"]]  # 한 달 사이 기사가 있던 회사
        self.mean, self.w = np.zeros(len(NEWS)), np.zeros(len(NEWS))
        if len(t) > 100:
            left = (t[f"z{h}"] - self.tree.predict(t[self.REST])).clip(-2, 2)
            left -= left.groupby(t["i"]).transform("median")
            X = t[NEWS].to_numpy("f8")
            self.mean = X.mean(axis=0)
            X = X - self.mean
            self.w = np.linalg.solve(X.T @ X + self.CALM * len(X) * np.eye(len(NEWS)), X.T @ left.to_numpy())

    def __call__(self, x):
        """→ 재료마다 올리고 내린 만큼(로그 등락). 가로로 더하면 예상이다."""
        r, big = rank(x), steady(x, self.h).to_numpy() * PART
        c = self.tree.predict(r[self.REST], pred_contrib=True) * big[:, None]
        c[:, -1] += c[:, self.REST.index("size")]  # 크기는 좋고 나쁨이 아니라 「비슷한 크기의 회사가 보통 어땠나」라서 평소에 넣는다
        part = {k: c[:, [self.REST.index(n) for n in v if n != "size"]].sum(axis=1) for k, v in GROUPS.items() if v is not NEWS}
        part["기사"] = np.where(r["n21"] > NONE["n21"], (r[NEWS].to_numpy("f8") - self.mean) @ self.w, 0) * big
        return pd.DataFrame({**{k: part[k] for k in GROUPS}, "평소": c[:, -1]}, index=x.index)


class Span:
    """예상 둘레의 범위. 하루 흔들림은 firms.Width가 본 것을 쓰고, 지난 때에 열에 여덟이 들었던 만큼 벌린다."""

    def __init__(self, p, w, last):
        t = table(w, p.codes, last)
        self.width, self.sides = Width(t), {}
        s = self.width(t.drop(columns="i"))["s"].to_numpy()
        for h in AHEAD:
            y = np.full(len(t), np.nan)
            for i, at in t.reset_index(drop=True).groupby("i").groups.items():
                if i + h <= last:
                    y[at] = p.came(i, h)[0].reindex(t.index[at])
            q = pd.Series(y / s).quantile([SIDES[0], .5, SIDES[1]]).to_numpy()
            self.sides[h] = q - q[1]

    def __call__(self, x):
        s = self.width(x)["s"]
        return {h: (q[0] * s, q[2] * s) for h, q in self.sides.items()}


def tick(v):
    """호가 단위로 맞춘 값(원)."""
    step = next(s for top, s in ((2e3, 1), (5e3, 5), (2e4, 10), (5e4, 50), (2e5, 100), (5e5, 500), (np.inf, 1000)) if v < top)
    return max(int(round(v / step) * step), step)


def opens(day, ns):
    """day에서 n번째 뒤 거래일의 날짜들. 갑자기 정해지는 휴장은 모른다."""
    import holidays
    from datetime import timedelta
    off = holidays.country_holidays("KR", years=[day.year, day.year + 1])
    d, out, n = day.date(), [], 0
    while len(out) < len(ns):
        d += timedelta(days=1)
        if d.weekday() < 5 and d not in off and (d.month, d.day) not in ((5, 1), (12, 31)):
            n += 1
            if n in ns:
                out.append(d.isoformat())
    return out


# ── 남기고 채점하기 ──────────────────────────────────

NAMED = dict(zip(AHEAD, ("한 주", "한 달", "석 달")))
COLUMNS = [f"{k}{h}" for h in AHEAD for k in ("", "아래", "위")]


def miss(guess, y):
    """예상한 값과 실제 값이 몇 퍼센트 달랐나. 작은 쪽에 견준 큰 쪽이라, 높게 틀리든 낮게 틀리든 같은 자로 잰다."""
    return np.expm1((guess - y).abs()) * 100


def score(p, folder):
    """→ (기간마다 · 날마다의 성적, 회사마다의 성적과 가장 새 결과). 값은 만분율로 남겨 둔 로그 등락이다."""
    rows, firm, new = [], {h: [] for h in AHEAD}, {}
    for f in sorted(folder.glob("????-??-??.csv")):
        i = p.days.get_indexer([pd.Timestamp(f.stem)])[0]
        if i < 0 or i + AHEAD[0] >= len(p.days):
            continue
        d = pd.read_csv(f, dtype={"코드": str}).set_index("코드") / 1e4
        for h in AHEAD:
            if i + h >= len(p.days):
                continue
            g = pd.DataFrame({"p": d[str(h)], "lo": d[f"아래{h}"], "hi": d[f"위{h}"], "y": p.came(i, h)[0].reindex(d.index), "n": p.price.iloc[i + h].reindex(d.index)}).dropna()
            g = g.assign(miss=miss(g["p"], g["y"]), rule=miss(0 * g["y"], g["y"]), hit=(g["p"] > 0) == (g["y"] > 0), **{"in": g["y"].between(g["lo"], g["hi"])})
            rows.append({"기간": NAMED[h], "날": f.stem, "끝": f"{p.days[i + h]:%Y-%m-%d}", "회사": len(g), "빗나감": round(g["miss"].mean(), 3), "그대로": round(g["rule"].mean(), 3), "방향": round(g["hit"].mean(), 4), "안": round(g["in"].mean(), 4), "내림": round((g["y"] <= 0).mean(), 4)})
            firm[h].append(g[["miss", "rule", "hit"]])
            for c, q, y, n in zip(g.index, g["p"], g["y"], g["n"]):
                new.setdefault(c, {})[NAMED[h]] = [f.stem, rows[-1]["끝"], tick(n * np.exp(q - y)), int(n)]
    return rows, {NAMED[h]: tally(pd.concat(v)) for h, v in firm.items() if v}, new


def tally(g):
    """회사마다 [예상한 횟수, 방향을 맞힌 횟수, 평균 빗나감(%), 그대로라고 했을 때의 빗나감(%)]."""
    t = g.groupby(level=0).agg(n=("miss", "size"), hit=("hit", "sum"), miss=("miss", "mean"), rule=("rule", "mean"))
    return {c: [int(r.n), int(r.hit), round(r.miss, 1), round(r.rule, 1)] for c, r in t.iterrows()}


def records(p, folder, old):
    """회사마다의 한 달 뒤 예상과 실제 [[낸 날, 끝, 예상, 실제, 오르내림을 맞혔으면 1, 되짚은 것이면 1]]. 지난 때로 되짚은 것(price_check.py) 뒤에, 실제로 낸 것을 한 달에 하나씩 잇는다. 값은 지금 주식 수에 맞춘 원."""
    made = [(t, [v[n] for v in old["예상"].values()], list(old["예상"]), 1) for n, t in enumerate(old.get("낸 날", []))]
    last = p.days.get_indexer([pd.Timestamp(old["낸 날"][-1])])[0] if made else 0
    for f in sorted(folder.glob("????-??-??.csv")):
        i = p.days.get_indexer([pd.Timestamp(f.stem)])[0]
        if i > last and (i - last) % 21 == 0:
            d = pd.read_csv(f, dtype={"코드": str})
            made.append((f.stem, d["21"].tolist(), d["코드"].tolist(), 0))
    out, now = {}, p.price.iloc[-1] / np.exp(p.line.iloc[-1])
    for day, guess, codes, again in made:
        i = p.days.get_indexer([pd.Timestamp(day)])[0]
        if i < 0 or i + 21 >= len(p.days):
            continue
        base = now.reindex(codes).to_numpy()
        was, real = base * np.exp(p.line.iloc[i].reindex(codes).to_numpy()), base * np.exp(p.line.iloc[i + 21].reindex(codes).to_numpy())
        for c, g, a, b in zip(codes, guess, was, real):
            if g is not None and a == a:
                out.setdefault(c, []).append([day, f"{p.days[i + 21]:%Y-%m-%d}", tick(a * np.exp(g / 1e4)), tick(b), int((g > 0) == (b > a)), again])
    return out


def predict(p, w, i):
    """i번째 날까지 본 사람의 예상 → {기간: 재료마다의 표}, {기간: (아래, 위)}."""
    t, x = lessons(p, i), p.look(i)
    parts = {h: Price(t, h)(x) for h in AHEAD}
    return parts, Span(p, w, i)(seen(w, i, p.codes).reindex(x.index))


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("--stocks", type=Path, required=True)
    a.add_argument("--store", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a = a.parse_args(argv)
    keep = a.store / "learn/회사/주가"
    keep.mkdir(parents=True, exist_ok=True)
    p = Panel(a.stocks)
    i = len(p.days) - 1
    day, f = p.days[i], keep / f"{p.days[i]:%Y-%m-%d}.csv"
    parts, span = predict(p, p.w, i)
    made = pd.DataFrame({k: v for h in AHEAD for g in [parts[h].sum(axis=1)] for k, v in ((f"{h}", g), (f"아래{h}", g + span[h][0]), (f"위{h}", g + span[h][1]))}).dropna()
    if f.exists():  # 낸 예상은 고치지 않는다. 그날 처음 낸 것을 그대로 보인다
        made = pd.read_csv(f, dtype={"코드": str}).set_index("코드") / 1e4
    else:
        (made * 1e4).round().astype(int).to_csv(f, index_label="코드")
    rows, firm, new = score(p, keep)
    (keep / "점수.json").write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")
    old = json.loads((keep / "되짚음.json").read_text(encoding="utf-8")) if (keep / "되짚음.json").exists() else {}
    now, why = p.price.iloc[i], parts[21]
    out = {"만든 때": f"{now_kst():%Y-%m-%d %H:%M}", "날": f"{day:%Y-%m-%d}", "끝": opens(day, AHEAD), "재료": list(why.columns), "점수": rows[-60:], "되짚음": old.get("모두"), "안": old.get("안"), "회사": {}}
    for c in made.index.intersection(why.index):
        v = made.loc[c]
        one = {"지금": int(now[c]), "앞": [[tick(now[c] * np.exp(v[k])) for k in (f"{h}", f"아래{h}", f"위{h}")] for h in AHEAD], "까닭": [round(float(np.expm1(g)) * 100, 1) for g in why.loc[c]]}
        if c in old.get("회사", {}):
            one["되짚음"] = old["회사"][c]
        if c in new:
            one["결과"] = new[c]
            one["맞힘"] = {k: t[c] for k, t in firm.items() if c in t}
        out["회사"][p.names["이름"][c]] = one
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    shelf = {}
    for c, r in records(p, keep, old).items():
        if c in made.index:
            shelf.setdefault(part(c), {})[c] = r
    (a.out.parent / "price").mkdir(exist_ok=True)
    for n in range(PARTS):
        (a.out.parent / f"price/s{n}.json").write_text(json.dumps(shelf.get(n, {}), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("회사", len(out["회사"]), "· 기사", 0 if p.news.none else len(p.news.rows), "· 채점", len(rows))


if __name__ == "__main__":
    main()
