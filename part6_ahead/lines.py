"""여러 지표의 앞날을 다달이 낸다. 금리, 물가, 고용, 기름값, 수출입, 인구, 학생 수, 환율, 주가지수, 금.

    python part6_ahead/lines.py --store store        # store는 data 브랜치를 받아 둔 곳

지표마다 방법이 다르다. 간단한 규칙(지난달과 같다, 지난 한 해만큼 또, 해마다 이맘때만큼)보다 덜 빗나간 것만 모델을 쓴다.
- 모델: 배운 값과 간단한 규칙을 섞는다
- 흐름: 모델이 규칙을 이기지 못해 규칙을 그대로 쓴다(철마다의 움직임, 지난 한 해의 빠르기)
- 겨룸: 주가지수, 환율, 금, 시장 금리처럼 「지금 값 그대로」를 좀처럼 이기지 못하는 것. 그래도 모델이 본 값을 그대로 내고, 그대로라고 본 것보다 나은지 못한지를 함께 적는다
  (우준 1/1 「분석을 잘해서 예상을 하되, 예상치일 뿐이라고 적으면 되는거 아니야? … 너가 맞히냐 못 맞히냐도 되게 중요해」). 화면과 파일에는 「모델」로 적힌다
- 범위: 모델이 아직 배울 만큼 자료가 없는 것. 지난 움직임으로 본 폭만 낸다
- 가능성: 기준금리가 석 달 안에 오르거나 내릴 가능성
- 셈: 이미 태어난 아기 수로 센 앞날의 학생 수
방법은 2022년까지의 자료로 골랐고 2023년부터의 자료로 한 번 확인했다(README.md). 돌 때마다 저절로 바꾸지 않는다.

저마다 「되짚음」을 함께 낸다: 지난 달마다, 석 달(인구는 한 해) 앞서 그때까지의 자료만으로 냈을 예상이다. 그래프에서 실제 값과 겹쳐 그려 얼마나 맞는지 눈으로 보게 한다.

data 브랜치에 내는 것
- learn/앞날/made.csv: 낸 예측. 한 번 적은 줄은 고치지 않는다
- ask/lines_ahead.json: 첫 화면과 질문 화면이 읽는 것. 저마다 앞날의 값과 열에 여덟이 든 범위, 되짚어 잰 빗나감
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

KEEP = 120   # 폭과 빗나감을 재는 최근 달 수
LEAST = 48   # 배우려면 있어야 하는 달 수
SHOW = 48    # 그림에 실을 지난 달 수
SAME, YEAR, SEASON = "그대로", "지난 한 해만큼 또", "해마다 이맘때만큼"
RULES = (SAME, YEAR, SEASON)
POOL = {  # 겨룸의 무리마다 [제 값이 움직인 달, 시장의 힌트, 이맘때, 당기는 세기, 몫]. 서로 닮은 것끼리 묶어 함께 배운다
    "환율": [(1, 3, 12), True, False, 5., 1.], "주가": [(1,), True, False, .1, .75], "금": [(1, 3, 12), True, False, 5., 1.], "시장 금리": [(1,), True, False, 5., 1.], "대출 금리": [(1, 3, 12), True, False, 5., 1.],
    "미분양": [(1,), True, False, .1, .75], "전세가율": [(1, 3, 12), False, True, 5., .75], "먹거리": [(1, 3, 12), False, True, .1, .5]}


def months(d):
    """{「202611」이나 「2026-11」: 값} → 달마다의 줄. 빠진 달은 빈칸."""
    s = pd.Series({pd.Period(k if "-" in k else f"{k[:4]}-{k[4:6]}", "M"): v for k, v in d.items() if v is not None}, dtype=float).sort_index()
    return s.asfreq("M") if len(s) else s


def packed(v):
    """facts/long.py의 [첫 달, [값…]]."""
    first = pd.Period(f"{v[0][:4]}-{v[0][4:]}", "M")
    return pd.Series(v[1], index=pd.period_range(first, periods=len(v[1]), freq="M"), dtype=float)


def rule(x, h):
    """h달 뒤까지의 변화를 어림하는 간단한 규칙들. 그 달까지의 값만 쓴다."""
    past = pd.concat([(x - x.shift(h)).shift(12 * j - h) for j in range(1, 11)], axis=1)  # 지난 열 해, 같은 달에서 h달 동안의 변화
    return pd.DataFrame({SAME: 0 * x, YEAR: (x - x.shift(12)) * h / 12, SEASON: past.mean(axis=1).where(past.notna().sum(axis=1) >= 3)})


def ridge(X, y, x1, a=.1):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z, ym = (X - mu) / sd, y.mean()
    return ym + ((x1 - mu) / sd) @ np.linalg.solve(Z.T @ Z + np.eye(Z.shape[1]) * a * len(Z), Z.T @ (y - ym))


def hints(x, h, names, more):
    """이름으로 고른 힌트의 표. more는 다른 지표에서 온 것."""
    past = lambda j: (x - x.shift(h)).shift(12 * j - h)  # noqa: E731
    own = {"한 달": lambda: x - x.shift(1), "석 달": lambda: x - x.shift(3), "한 해": lambda: x - x.shift(12), "이맘때": lambda: rule(x, h)[SEASON], "작년 이맘때": lambda: past(1)}
    return pd.DataFrame({n: more[n].reindex(x.index) if n in more else own[n]() for n in names})


def walk(s, it, more=None, since=None):
    """달마다 그때까지의 자료로만 낸 예측 [t, h, 답(없으면 빈칸), 낸 값, 규칙마다의 값]. 마지막 달의 것이 앞날의 예측이다."""
    x, rows = np.log(s) if it["꼴"] == "비" else s, []
    ends = x.dropna().index
    start = max(since, ends[0]) if since is not None else ends[max(0, len(ends) - KEEP - it["달"])]
    for h in range(1, it["달"] + 1):
        y, r = x.shift(-h) - x, rule(x, h)
        F = hints(x, h, it["힌트"], more or {}) if it.get("힌트") else None
        ok = F.notna().all(axis=1) if F is not None else None
        for t in ends[ends >= start]:
            base = r.at[t, it["규칙"]] if it["규칙"] else 0.
            if F is not None:
                old = F.index[ok & (F.index <= t - h) & y.notna()]
                if not ok[t] or len(old) < LEAST or pd.isna(base):
                    continue
                m = ridge(F.loc[old].to_numpy(), y[old].to_numpy(), F.loc[t].to_numpy())
                base = it["몫"] * m + (1 - it["몫"]) * base
            if pd.notna(base):
                rows.append([t, h, y[t], base, *r.loc[t]])
    return pd.DataFrame(rows, columns=["t", "h", "답", "낸 값", *RULES])


def drivers(sp, won, oil, b3, out):
    """모든 무리가 함께 보는 시장의 힌트: 미국 주가, 환율, 국제 유가, 국고채 금리의 움직임과 한 해 전보다 는 수출. 달이 끝나기 전에 나오지 않는 수출은 한 달 늦춘다."""
    d = {f"{n} {j}": x - x.shift(j) for n, x in (("미국 주가", np.log(sp)), ("환율", np.log(won)), ("유가", np.log(oil))) for j in (1, 3)}
    d |= {f"국고채 {j}": b3 - b3.shift(j) for j in (1, 3, 12)}
    x = np.log(out)
    return pd.DataFrame(d | {"수출": (x - x.shift(12)).shift(1)}).sort_index().ffill(limit=2)


def together(items, kind, market):
    """한 무리의 지표를 묶어 배운다. {이름: walk와 같은 표}. 지표마다 흔들리는 크기가 달라 한 달 흔들림으로 나눠 맞춘다. 앞에서 t까지의 것만 쓴다."""
    own, outside, season, a, part = POOL[kind]
    H, got = max(it["달"] for it, _ in items), {it["이름"]: [] for it, _ in items}
    for h in range(1, H + 1):
        tables = []
        for it, s in items:
            x = np.log(s) if it["꼴"] == "비" else s
            sd = (x - x.shift(1)).expanding(24).std()
            F = pd.DataFrame({f"제 값 {j}": (x - x.shift(j)) / sd for j in own} | ({"이맘때": rule(x, h)[SEASON] / sd} if season else {}))
            if outside:
                F = F.join(market.reindex(x.index))
            tables.append(F.assign(답=x.shift(-h) - x, sd=sd, 이름=it["이름"], t=x.index, **{k: rule(x, h)[k] for k in RULES}))
        D = pd.concat(tables, ignore_index=True)
        cols = list(F.columns)
        D = D[D[cols].notna().all(axis=1) & (D["sd"] > 0)]
        for t, now in D.groupby("t"):
            old = D[(D["t"] <= t - h) & D["답"].notna()]
            if len(old) < max(LEAST, 60):
                continue
            m = ridge(old[cols].to_numpy(float), (old["답"] / old["sd"]).to_numpy(), now[cols].to_numpy(float), a) * now["sd"].to_numpy() * part
            for (_, q), v in zip(now.iterrows(), m):
                got[q["이름"]].append([t, h, q["답"], v, *(q[k] for k in RULES)])
    return {n: pd.DataFrame(r, columns=["t", "h", "답", "낸 값", *RULES]) for n, r in got.items()}


def heard(d, view, part=.5):
    """지금 방법의 예상 d(walk의 표)에, 사람들이 내다보는 금리(소비자동향조사)로 배운 것을 더한다. 지난 예상이 빗나간 만큼을 배우며, t까지의 것만 쓴다. 은행 금리는 한 달 늦게 나와 다음 달의 조사를 이미 안다."""
    v = view.shift(-1)
    F = pd.DataFrame({"수준": v, **{f"{j}달": v - v.shift(j) for j in (1, 3, 12)}}).dropna()
    out = []
    for _, q in d.groupby("h"):
        q = q.set_index("t", drop=False)
        h, e, X = int(q["h"].iloc[0]), q["답"] - q["낸 값"], F.reindex(q.index)
        ok, more = X.notna().all(axis=1), pd.Series(0., q.index)
        for t in q.index[ok]:
            old = q.index[ok & e.notna() & (q.index <= t - h)]
            if len(old) >= LEAST:
                more[t] = part * ridge(X.loc[old].to_numpy(), e[old].to_numpy(), X.loc[t].to_numpy())
        out.append(q.assign(**{"낸 값": q["낸 값"] + more}).reset_index(drop=True))
    return pd.concat(out, ignore_index=True)


def flash(s, part):
    """수출과 수입의 다음 달. 관세청이 20일까지의 값을 낸 뒤면 그것으로 어림한다. 두세 달 뒤는 이것으로 나아지지 않아 그대로 둔다. 아직 안 나왔으면 None."""
    from part6_ahead import customs
    x = np.log(s.dropna())
    t, got = x.index[-1], customs.whole(x, np.log(part))
    e = (x - got).dropna()
    w, v = width(e), got.get(t + 1, np.nan)
    if w is None or np.isnan(v):
        return None
    same = (x - x.shift(1)).reindex(e.index)
    return {"달": str(t + 1), "앞": [float(np.exp(v + k)) for k in (0, -w, w)], "빗나감": round(100 * float(e.abs().mean()), 3), "그대로": round(100 * float(same.abs().mean()), 3), "번": len(e), "20일": float(part[t + 1])}


def width(e):
    """열에 여덟이 든 폭. 위아래를 같게 둔다. 오를 때가 많았던 것이 앞날의 방향으로 읽히지 않게 하려는 것이다."""
    return float(np.quantile(np.abs(e), .8)) if len(e) >= 24 else None


def inside(d, h):
    """그때까지의 빗나감으로 잡은 폭에 실제 값이 든 몫. 앞을 보지 않고 잰다."""
    q = d[(d.h == h) & d["답"].notna()].sort_values("t")
    e, got = (q["답"] - q["낸 값"]).to_numpy(), []
    for i in range(36 + h, len(e)):
        got.append(abs(e[i]) <= np.quantile(np.abs(e[:i - h + 1]), .8))
    return round(100 * float(np.mean(got))) if len(got) >= 12 else None


def ahead(s, it, more=None, d=None):
    """앞날의 값과 범위, 되짚어 잰 빗나감. 낼 수 없으면 None. d는 묶어 배운 것의 표(together)다."""
    d = walk(s, it, more) if d is None else d[d.h <= it["달"]]
    if d.empty:
        return None
    t, real, out, err = s.dropna().index[-1], s.dropna().iloc[-1], [], {}
    unit = 100 if it["꼴"] == "비" else 1
    for h in range(1, it["달"] + 1):
        q = d[(d.h == h) & d["답"].notna()].tail(KEEP)
        now = d[(d.h == h) & (d.t == t)]
        w = width(q["답"] - q["낸 값"])
        if now.empty or w is None:
            return None
        m = float(now["낸 값"].iloc[0])
        to = (lambda v: real * np.exp(v)) if it["꼴"] == "비" else (lambda v: real + v)
        out.append([str(t + h), to(m), to(m - w), to(m + w)])
        err[h] = [float((q["답"] - q["낸 값"]).abs().mean()) * unit, float((q["답"] - q[SAME]).abs().mean()) * unit, len(q)]
    k = it["달"] if it["달"] > 6 else min(3, it["달"])
    q = d[(d.h == k) & d["답"].notna()].tail(KEEP)
    way = lambda v: np.sign(v.round(6))  # noqa: E731
    was = d[d.h == k].set_index("t")["낸 값"]
    was.index = was.index + k
    return {"되짚음": was.map(np.exp) * s.reindex(was.index - k).to_numpy() if it["꼴"] == "비" else was + s.reindex(was.index - k).to_numpy(),
            "방향": [round(100 * float((way(q["낸 값"]) == way(q["답"])).mean())), round(100 * float((q["답"] > 0).mean()))],
            "때": str(t), "값": float(real), "앞": out, "잰": {"달": k, "빗나감": err[k][0], "그대로": err[k][1], "번": err[k][2], "첫": str(q.t.min()), "든 비율": inside(d, k)}}


def yearly(s, a):
    """물가지수처럼 수준이 아니라 한 해 전보다 몇 % 올랐는지로 보일 것을 바꾼다. 한 해 전 값은 이미 알고 있다."""
    if a is None:
        return None
    was = lambda t: s[pd.Period(t, "M") - 12]  # noqa: E731
    pct = lambda v, t: (v / was(t) - 1) * 100  # noqa: E731
    return a | {"되짚음": (a["되짚음"] / s.shift(12).reindex(a["되짚음"].index.union(s.index)).reindex(a["되짚음"].index) - 1) * 100, "값": pct(a["값"], a["때"]), "앞": [[t, *(pct(v, t) for v in r)] for t, *r in a["앞"]]}


def soft(X, y, x1, l=1.):
    """내림 · 그대로 · 오름의 확률."""
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z, z1 = np.c_[np.ones(len(X)), (X - mu) / sd], np.r_[1, (x1 - mu) / sd]
    Y, W = np.stack([y == c for c in (-1, 0, 1)], 1).astype(float), np.zeros((Z.shape[1], 3))
    for _ in range(400):
        P = np.exp(Z @ W)
        P /= P.sum(1, keepdims=True)
        W -= Z.T @ (P - Y) / len(Z) + l / len(Z) * np.r_[np.zeros((1, 3)), W[1:]]
    p = np.exp(z1 @ W)
    return p / p.sum()


def turn(base, b3, since=None):
    """기준금리가 석 달 안에 내릴, 그대로일, 오를 가능성. 되짚어 낸 줄은 [t, 셋의 확률, 답]."""
    F = pd.DataFrame({"석 달": base - base.shift(3), "국고채": b3 - base}).dropna()
    y, rows = np.sign((base.shift(-3) - base).round(4)), []
    for t in F.index[F.index >= (since or F.index[-1] - KEEP)]:
        old = F.index[F.index <= t - 3]
        if len(old) >= LEAST:
            rows.append([t, *soft(F.loc[old].to_numpy(), y[old].to_numpy(), F.loc[t].to_numpy()), y[t], *[(y[old] == c).mean() for c in (-1, 0, 1)]])
    return pd.DataFrame(rows, columns=["t", "내림", "그대로", "오름", "답", "평내", "평그", "평오"])


def pupils(count, born, lo, hi, H=5):
    """해마다의 학생 수. 그 나이가 될 아이들이 태어난 해의 출생아를 더해 지금과의 비율로 옮긴다. 배우는 값이 없다."""
    s = pd.Series({int(k): v for k, v in count.items()}, dtype=float).sort_index()
    m = months(born)
    b = m.groupby(m.index.year).agg(["sum", "count"])
    b = b["sum"][b["count"] == 12]
    pool = lambda y: sum(b.get(y - a, np.nan) for a in range(lo, hi + 1))  # noqa: E731
    guess = lambda y, h: s[y] * pool(y + h) / pool(y)  # noqa: E731
    err = {h: [(guess(y, h) / s[y + h] - 1, s[y] / s[y + h] - 1) for y in s.index if y + h in s.index and not np.isnan(guess(y, h))] for h in range(1, H + 1)}
    last, out = int(s.index[-1]), []
    for h in range(1, H + 1):
        v = guess(last, h)
        if np.isnan(v) or len(err[h]) < 5:
            break
        w = max(abs(e[0]) for e in err[h])  # 열몇 해뿐이라 가장 크게 빗나간 만큼을 폭으로 쓴다
        out.append([str(last + h), v, v * (1 - w), v * (1 + w)])
    k = len(out)
    return k and {"때": str(last), "값": float(s.iloc[-1]), "앞": out, "잰": {"달": k, "빗나감": 100 * np.mean([abs(e[0]) for e in err[k]]), "그대로": 100 * np.mean([abs(e[1]) for e in err[k]]), "번": len(err[k]), "첫": str(int(s.index[0]))}, "지난": [str(int(s.index[0])), [float(v) for v in s]]}


RATE = {"갈래": "모델", "꼴": "차", "달": 6, "힌트": ["국고채 다음 달", "국고채와의 틈"], "규칙": YEAR, "몫": .5, "단위": "%"}
VIEWED = ("은행 대출 금리", "주택담보대출 금리", "신용대출 금리", "은행 정기예금 금리")  # 사람들이 내다보는 금리를 더해 배우는 것. 저축은행은 나아지지 않아 뺐다
WORK = {"갈래": "모델", "꼴": "차", "달": 6, "힌트": ["이맘때", "작년 이맘때", "한 해"], "규칙": SEASON, "몫": .5, "단위": "%"}
WIDE = {"갈래": "범위", "꼴": "비", "달": 3, "규칙": SAME}
FLOW = {"갈래": "흐름", "꼴": "비", "달": 3, "규칙": SEASON}
FUEL = {"갈래": "모델", "꼴": "비", "달": 3, "힌트": ["국제 유가 한 달", "국제 유가 달 끝"], "규칙": SAME, "몫": 1., "단위": "%"}
GOODS = {  # 화면에 있는 품목. 이름: [물가 자료의 이름, 고르는 기간에 덜 빗나간 규칙]
    k: [k, r] for r, names in {
        SEASON: "배추 파 감자 사과 오이 호박 시금치 상추 무 토마토 딸기 귤 배 포도 고구마 국산돼지고기 바나나 양파".split(),
        SAME: "쌀 우유 달걀 고등어 갈치 닭고기 마늘 라면 두부 빵 국산쇠고기".split()}.items() for k in names}
BASKET = {"쌀": "쌀", "달걀": "달걀", "우유": "우유", "삼겹살": "국산돼지고기", "닭고기": "닭고기", "배추": "배추", "대파": "파", "양파": "양파", "감자": "감자", "사과": "사과", "고등어": "고등어"}
SCHOOL = (("초등학생", 7, 12), ("중학생", 13, 15), ("고등학생", 16, 18))


def oil_hints(oil, fx):
    """국제 유가(브렌트)를 원으로 바꾼 것의 달 평균과 달 끝. 국내 기름값은 몇 주 늦게 따라온다."""
    m = oil.index.to_period("M")
    mean, end = oil.groupby(m).mean(), oil.groupby(m).last()
    won = lambda v, r: np.log((v * r).dropna()).asfreq("M")  # noqa: E731
    a, b = won(mean, (fx + fx.shift(1)) / 2), won(end, fx)
    return {"국제 유가 한 달": a - a.shift(1), "국제 유가 달 끝": b - a}


def load(store, brent=None):
    """[지표의 뜻, 달마다의 값, 다른 지표에서 온 힌트]. 파일이 없는 것은 뺀다."""
    def read(name):
        p = Path(store) / name
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    rates, figs, long, market, us, gold, wed = read("ask/rates.json"), read("ask/figures.json").get("지표", {}), read("ask/long.json"), read("dashboard/market.json"), read("dashboard/us.json"), read("ask/gold.json"), read("facts/births_long.json")
    out, more = [], {}

    def add(name, path, s, base, **kw):
        if s is not None and len(s.dropna()) > 60:
            out.append(({"이름": name, "길": path} | base | kw, s, more))
    fx = {k: packed(v) for k, v in long.get("환율", {}).items()}
    price = {k: packed(v) for k, v in long.get("물가", {}).items()}
    if brent and Path(brent).exists() and "달러" in fx:
        o = pd.read_csv(brent, index_col=0, parse_dates=True).iloc[:, 0].dropna()
        more |= oil_hints(o, fx["달러"])
    if rates:
        bond = {k: months(v["달"]) for k, v in rates["시장"].items()}
        b3 = bond["국고채 3년"]
        for k, name in (("가계대출", "은행 대출 금리"), ("주택담보대출", "주택담보대출 금리")):  # 배운 모델은 2023년부터의 확인에서 간단한 규칙보다 더 빗나가 쓰지 않는다
            add(name, "경제/금리", months(rates["달"][k]), WIDE, 꼴="차", 달=6, 단위="%", 무리="대출 금리")
        for k, name in (("신용대출", "신용대출 금리"), ("정기예금", "은행 정기예금 금리"), ("저축은행 정기예금", "저축은행 정기예금 금리")):
            s = months(rates["달"][k])
            # 은행 금리는 한 달 늦게 나온다. 그래서 다음 달의 국고채 금리는 이미 안다
            out.append(({"이름": name, "길": "경제/금리"} | RATE, s, {"국고채 다음 달": b3.shift(-1) - b3, "국고채와의 틈": b3.shift(-1) - s}))
        add("국고채 3년 금리", "경제/금리", b3, WIDE, 꼴="차", 단위="%", 날마다=True, 무리="시장 금리")
    for k, u, d in (("실업률", "%", "차"), ("청년 실업률", "%", "차"), ("고용률", "%", "차"), ("취업자", "명", "비")):
        if k in figs:
            add(k, "경제/일과 물가" if "실업" in k else "동네/가게와 일자리", months(figs[k]["전국"]), WORK, 꼴=d, 단위=u)
    add("소비자물가", "경제/일과 물가", price.get("총지수"), FLOW, 단위="%", **{"한 해": True})
    if more:
        add("휘발유값", "경제/기름값", price.get("휘발유"), FUEL)
        add("경유값", "경제/기름값", price.get("경유"), FUEL)
    if figs:
        add("전국 땅값", "집값/매매", months(figs["땅값"]["전국"]), FLOW, 규칙=YEAR, 달=6, 단위="%", **{"한 해": True})
        add("전국 미분양 주택", "집값/매매", months(figs["미분양"]["전국"]), WIDE, 단위="호", 무리="미분양")
        add("아파트 전세가율", "집값/전월세", months(figs["전세가율"]["전국"]), WIDE, 꼴="차", 단위="%", 무리="전세가율")
    for k, name in (("달러", "1달러"), ("엔", "100엔"), ("유로", "1유로"), ("위안", "1위안")):
        if k in fx:
            add(name, "경제/환율", fx[k], WIDE, 단위="원", 날마다=True, 무리="환율")
    if gold:
        add("금 한 돈", "경제/금", months(gold["달"]) * 3.75, WIDE, 단위="원", 날마다=True, 무리="금")
    for k, v in market.get("지수", {}).items():
        if k in ("코스피", "코스닥"):
            add(k, "경제/주가지수", months(v.get("옛 달마다", {}) | v["달마다"]), WIDE, 단위="", 날마다=True, 무리="주가")
    for k, v in us.get("지수", {}).items():
        add(k, "경제/미국 증시", months(v.get("옛 달마다", {}) | v["달마다"]), WIDE, 단위="", 날마다=True, 무리="주가")
    for k in ("수출", "수입"):
        if k in long.get("무역", {}):
            add(k, "경제/일과 물가", announced(store, k, packed(long["무역"][k])), FLOW, 단위="억 달러")
    for k, v in long.get("인구", {}).items():
        s = packed(v)
        add("전국 주민등록 인구" if k == "전국" else k, "동네/인구", s, FLOW, 규칙=YEAR, 달=12, 단위="명", **({} if k == "전국" else {"숨김": True}))
    if wed:
        add("혼인", "동네/출생", months(wed["혼인"]["전국"]), WORK, 꼴="비", 단위="건", 몫=1., 힌트=["이맘때", "한 해", "한 달", "작년 이맘때", "석 달"])
    for k, (src, r) in GOODS.items():
        if src in price:
            add(k, "경제/장바구니", price[src], FLOW if r != SAME else WIDE, 규칙=r, 단위="%", 품목=True, **({"무리": "먹거리"} if r == SAME else {}))
    if all(price.get(v) is not None for v in BASKET.values()) and (now := read("ask/basket.json")):
        won = {n: v for n, v in basket(now).items() if n in BASKET}
        t = min(price[v].dropna().index[-1] for v in BASKET.values())
        if len(won) == len(BASKET):  # 오늘 사는 값의 크기로 품목마다의 물가를 더한다
            add("장바구니", "경제/장바구니", sum(won[n] * price[v] / price[v][t] for n, v in BASKET.items()).loc[:t], FLOW, 단위="원")
    return out, rates, figs, wed, read


def basket(sheet):
    """장바구니 품목마다의 오늘 값(원)."""
    from analyst import cards
    return {r[0]: r[2] for r in cards.groceries(sheet)["값"]}


def base_rate(rates, end):
    """달마다 마지막 날의 기준금리."""
    s = pd.Series({pd.Timestamp(a): v for a, v in rates["기준금리"]}).sort_index()
    s = s.reindex(pd.date_range(s.index[0], end)).ffill()
    s = s.groupby(s.index.to_period("M")).last()
    return s[s.index >= "2000-01"]


def nearest(s, now):
    """날마다 나오는 값은 이번 달이 끝나기 전에도 있다. 보름까지는 지금 값을 지난달 끝의 값으로 보아, 이번 달 끝을 한 달 뒤로 센다."""
    s, t = s.dropna(), pd.Period(now.date(), "M")
    if s.index[-1] == t and now.day <= 15:
        s = s.copy()
        s[t - 1] = s[t]
        s = s.drop(t).sort_index()
    return s.asfreq("M")


def fold(v, unit):
    """화면에 쓸 만큼만 남긴다."""
    return round(float(v), 2 if unit == "%" else 1) if unit == "%" or abs(v) < 1000 and unit not in ("명", "건", "호") else round(float(v))


def month_end(path):
    """날마다의 csv → 달마다 마지막 값. 파일이 없으면 None."""
    if not path or not Path(path).exists():
        return None
    o = pd.read_csv(path, index_col=0, parse_dates=True).iloc[:, 0].dropna()
    return o.groupby(o.index.to_period("M")).last().asfreq("M").ffill(limit=1)


def rivals(got, brent, gold):
    """무리마다 묶어 배운 것 {이름: walk와 같은 표}. 시장의 힌트가 모자라면 그 무리는 빠진다. 금은 국내 값이 2020년부터뿐이라, 국제 금값을 원으로 바꾼 것을 함께 배운다."""
    have, oil, world = {it["이름"]: s for it, s, _ in got}, month_end(brent), month_end(gold)
    need, out = [have.get(k) for k in ("S&P 500", "1달러", "국고채 3년 금리", "수출")], {}
    market = drivers(need[0], need[1], oil, need[2], need[3]) if oil is not None and all(v is not None for v in need) else None
    for kind in POOL:
        items = [(it, s) for it, s, _ in got if it.get("무리") == kind]
        if kind == "금" and items and world is not None and need[1] is not None:
            items.append((items[0][0] | {"이름": "국제 금값"}, (world * need[1]).dropna().asfreq("M")))
        if items and (market is not None or not POOL[kind][1]):
            out |= together(items, kind, market)
    return out


def announced(store, name, s):
    """수출과 수입의 마지막 달을 산업통상부가 발표한 값으로 잇는다. 읽지 못하면 그대로 둔다."""
    try:
        from part6_ahead import customs
        return customs.announced(store, name, s)
    except (ImportError, OSError, ValueError, KeyError) as e:
        print(f"::warning::수출입 발표를 읽지 못함: {type(e).__name__}")
        return s


def customs_(store):
    """달마다 20일까지의 수출과 수입. 읽지 못하면 없이 한다."""
    try:
        from part6_ahead import customs
        return customs.load(store)
    except (ImportError, OSError, ValueError, KeyError) as e:
        print(f"::warning::수출입 속보를 읽지 못함: {type(e).__name__}")
        return None


def sheet(store, brent, now, gold=None):
    """ask/lines_ahead.json의 내용."""
    got, rates, figs, wed, read = load(store, brent)
    got = [(it, nearest(s, now) if it.get("날마다") else s, more) for it, s, more in got]
    pool = rivals(got, brent, gold)
    out, people = [], {}
    oil = read("ask/oil.json").get("나라", {})
    view = months(rates.get("전망", {})) if rates else []
    early = customs_(store)
    for it, s, more in got:
        d = pool.get(it["이름"])
        if it["이름"] in VIEWED and len(view):
            d = heard(d if d is not None and len(d) else walk(s, it, more, since=view.index[0]), view)
        a = ahead(s, it, more, d) if d is not None and len(d) else None
        if a:
            it["갈래"] = "모델"
        else:
            a = ahead(s, it, more)
        if a is None:
            print(f"::warning::앞날을 내지 못함: {it['이름']}")
            continue
        if it.get("숨김"):
            people[it["이름"]] = [round(a["값"]), round(a["앞"][-1][1])]
            continue
        k = 1.
        if it["이름"] in ("휘발유값", "경유값"):  # 물가지수로 배우고, 그 달의 전국 평균값에 맞춰 원으로 옮긴다
            days = [v[it["이름"] == "경유값"] for d, v in oil.items() if d[:7] == a["때"]] or [list(oil.values())[-1][it["이름"] == "경유값"]] if oil else []
            if not days:
                continue
            k, it["단위"] = float(np.mean(days)) / a["값"], "원"
        if it.get("품목"):
            k = 100 / a["값"]
        if it.get("한 해"):
            a, line = yearly(s, a), ((s / s.shift(12) - 1) * 100).dropna()
        else:
            line = s.dropna() * k
            a |= {"값": a["값"] * k, "앞": [[t, *(v * k for v in r)] for t, *r in a["앞"]], "되짚음": a["되짚음"] * k}
        f = lambda v: fold(v, it["단위"])  # noqa: B023, E731
        quick = flash(s, early[it["이름"]]) if early is not None and it["이름"] in early else None
        if quick:
            a["앞"][0] = [quick["달"], *quick.pop("앞")]
        line = line.asfreq("M").iloc[-SHOW:]
        was = a["되짚음"].reindex(line.index)
        flat = it["갈래"] == "범위"
        out.append({k_: it[k_] for k_ in ("이름", "길", "갈래", "단위")} | {k_: True for k_ in ("품목", "날마다") if it.get(k_)} | ({"규칙": it["규칙"]} if it["갈래"] == "흐름" else {}) | {
            "때": a["때"], "값": f(a["값"]), "앞": [[t, None if flat else f(m), f(lo), f(hi)] for t, m, lo, hi in a["앞"]],
            **({"지난": [str(line.index[0]), [None if pd.isna(v) else f(v) for v in line]]} | ({} if flat or was.isna().all() else {"되짚음": [None if pd.isna(v) else f(v) for v in was]})),
            "잰": a["잰"] | {"빗나감": round(float(a["잰"]["빗나감"]), 3), "그대로": round(float(a["잰"]["그대로"]), 3), "단위": "%p" if it["꼴"] == "차" or it.get("한 해") else "%"} | ({"방향": a["방향"]} if it.get("무리") and not flat else {}), **({"속보": quick} if quick else {})})
    for x in out:
        if x["이름"] == "전국 주민등록 인구" and people:
            x["곳"] = people
    if rates:
        base = base_rate(rates, pd.Timestamp(now.date()))
        d = turn(base, months(rates["시장"]["국고채 3년"]["달"]))
        p, old = d.iloc[-1], d[d["답"].notna()]
        best = old[["내림", "그대로", "오름"]].to_numpy().argmax(1) - 1
        most, now_ = max(("내림", "그대로", "오름"), key=lambda k: p[k]), float(base.iloc[-1])
        step = {"내림": -.25, "그대로": 0., "오름": .25}  # 한 번에 0.25%p씩 바꾼 때가 대부분이다
        out.append({"앞": [[str(p.t + 3), now_ + step[most], round(now_ - .25 * int(p["내림"] >= .1), 2), round(now_ + .25 * int(p["오름"] >= .1), 2)]], "이름": "한국은행 기준금리", "길": "경제/금리", "갈래": "가능성", "단위": "%", "때": str(p.t), "값": float(base.iloc[-1]), "가능성": {k: round(100 * float(p[k])) for k in ("내림", "그대로", "오름")}, "끝": str(p.t + 3),
                    "지난": [str(base[:p.t].index[-SHOW:][0]), [float(v) for v in base[:p.t].iloc[-SHOW:]]], "잰": {"번": len(old), "첫": str(old.t.min()), "맞힘": round(100 * float((best == old["답"]).mean())), "늘 그대로": round(100 * float((old["답"] == 0).mean()))}})
    if figs and wed:
        for k, lo, hi in SCHOOL:
            a = pupils(figs[k]["전국"], wed["출생아"]["전국"], lo, hi)
            if a:
                out.append({"이름": f"{k} 수", "길": "동네/역과 학교", "갈래": "셈", "단위": "명", "때": a["때"], "값": round(a["값"]), "앞": [[t, *(round(float(v), -2) for v in r)] for t, *r in a["앞"]], "지난": a["지난"], "잰": a["잰"] | {"빗나감": round(float(a["잰"]["빗나감"]), 2), "그대로": round(float(a["잰"]["그대로"]), 2), "단위": "%"}})
    return {"만든 때": now.isoformat(timespec="minutes"), "지표": out}


COLS = ["만든 날", "이름", "때", "달", "가운데", "아래", "위"]


def note(folder, s):
    """낸 예측을 남긴다. 같은 지표의 같은 때에 낸 것이 이미 있으면 그대로 둔다."""
    path = folder / "made.csv"
    old = pd.read_csv(path, dtype={"때": str, "달": str}) if path.exists() else pd.DataFrame(columns=COLS)
    seen = {(n, t, bool(m)) for n, t, m in zip(old["이름"], old["때"], old["가운데"].notna())}  # 범위만 냈던 때에 값을 새로 내면 그것도 남긴다
    new = [[s["만든 때"][:10], x["이름"], x["때"], *r] for x in s["지표"] if "앞" in x and not x.get("품목") and not {(x["이름"], x["때"], True), (x["이름"], x["때"], x["앞"][0][1] is not None)} & seen for r in x["앞"]]
    new += [[s["만든 때"][:10], f"{x['이름']} 속보", x["때"], *x["앞"][0]] for x in s["지표"] if x.get("속보") and (f"{x['이름']} 속보", x["때"], True) not in seen]  # 20일이 지나 첫 달을 다시 어림한 것은 따로 남긴다
    if new:
        folder.mkdir(parents=True, exist_ok=True)
        old = pd.concat([old, pd.DataFrame(new, columns=COLS)], ignore_index=True) if len(old) else pd.DataFrame(new, columns=COLS)
        old.to_csv(path, index=False, encoding="utf-8")
    return old


def score(made, s):
    """미리 낸 예측 가운데 실제 값이 나온 것: 이름마다 [번, 범위에 든 번, 평균 빗나감]. 아직 끝나지 않은 이번 달은 세지 않는다."""
    now = s["만든 때"][:7]
    for x in s["지표"]:
        if "앞" not in x or x.get("품목"):
            continue
        first, v = x["지난"]
        t = [str(int(first) + i) for i in range(len(v))] if len(first) == 4 else [str(pd.Period(first, "M") + i) for i in range(len(v))]
        real = {a: b for a, b in zip(t, v) if b is not None and a != now}
        m = made[(made["이름"] == x["이름"]) & made["달"].isin(real)]
        m = m.sort_values("가운데", na_position="first").drop_duplicates(["때", "달"], keep="last")  # 같은 때의 범위만 낸 줄과 값을 낸 줄은 값 쪽을 센다
        if len(m):
            y = m["달"].map(real)
            x["채점"] = {"번": len(m), "든": int(((m["아래"] <= y) & (y <= m["위"])).sum())} | ({} if m["가운데"].isna().any() else {"빗나감": round(float((m["가운데"] - y).abs().mean()), 3)})


def main(argv=None):
    p = argparse.ArgumentParser(description="여러 지표의 앞날")
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--brent", type=Path, help="국제 유가(브렌트)의 날마다의 값. 없으면 기름값의 앞날을 내지 않는다")
    p.add_argument("--gold", type=Path, help="국제 금값(달러)의 달마다의 값. 없으면 금은 범위만 낸다")
    a = p.parse_args(argv)
    s = sheet(a.store, a.brent, datetime.now(timezone(timedelta(hours=9))), a.gold)
    score(note(a.store / "learn" / "앞날", s), s)
    (a.store / "ask" / "lines_ahead.json").write_text(json.dumps(s, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    for x in s["지표"]:
        print(x["이름"], x["갈래"], x["때"], x["값"], x.get("앞", [x.get("가능성")])[-1], {k: v for k, v in x["잰"].items() if k != "첫"})


if __name__ == "__main__":
    main()
