"""회사 이름이 나오지 않는 흐름의 기사와 수치가 주가 모델이 못 맞힌 나머지를 설명하는지 잰다. 고르는 기간만 쓰고, 시험 기간은 --end를 넘겨야만 본다.

    python -W ignore -m part6_ahead.flows_check left --stocks 폴더 --out left.parquet                     # 지금 모델이 미리 냈을 예상(몇 분 걸린다)
    python -W ignore -m part6_ahead.flows_check firms --stocks 폴더 --flows 폴더 --left left.parquet

회사 c의 신호는 「c가 흐름 k에 얼마나 달렸나 × k가 요즘 평소보다 얼마나 세졌나」를 모든 흐름에 걸쳐 더한 것이다.
- 달린 정도: 사업보고서를 읽어 매긴 것(links), 그 회사의 지난 기사에 그 흐름이 함께 나온 몫(said)
- 세진 정도: 그 흐름의 기사가 「강해진다」고 전하는 쪽으로 기운 정도(tone), 모든 기사 가운데 그런 기사의 몫(push). 평소(250일)와 견줘 그 흐름이 보통 흔들리는 크기로 나눈다
부호와 크기를 정해 두고 더한 것과, 지난 자료로 흐름마다의 무게를 배워 더한 것(learned)을 따로 본다.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from . import price as P
from .flows import NAMES

BEGIN, END, SPLIT = "2021-07-01", "2024-12-31", "2023-07-01"  # 고르는 기간. SPLIT 앞뒤에서 같은 쪽이어야 믿는다
WINDOWS, PARTS = (5, 21), ("사실", "드문", "일")


def left(stocks, end=END):
    """날 × 회사마다 지금 모델이 미리 냈을 예상(p)과 실제(z). 석 달마다 그때까지의 것으로 다시 배운다."""
    p = P.Panel(stocks)
    last = min(p.days.searchsorted(pd.Timestamp(end), "right") - 1, len(p.days) - 1)
    t, out = P.lessons(p, last), []
    at = sorted(i for i in t["i"].unique() if p.days[i] >= pd.Timestamp(BEGIN))
    for h in P.AHEAD:
        for n in range(0, len(at), 13):
            m, x = P.Price(t[t["i"] + h <= at[n]], h), t[t["i"].isin(at[n:n + 13])]
            guess = m.tree.predict(x[m.REST]) + np.where(x["n21"] > P.NONE["n21"], (x[P.NEWS].to_numpy("f8") - m.mean) @ m.w, 0)
            out.append(pd.DataFrame({"날": p.days[x["i"]], "코드": x.index, "h": h, "z": x[f"z{h}"].to_numpy(), "p": guess * P.PART, "크기": x["size"].to_numpy()}))
    return pd.concat(out, ignore_index=True)


def strength(folder, lang, days, part=""):
    """{이름: 날 × 흐름}. 주말의 기사는 다음 거래일의 것으로 센다. part는 어떤 기사만 세나: 사실(일어난 일을 전하는 것), 드문(혼자 다뤄진 것), 일(여럿이 다룬 일을 한 번으로 센 것), 빈칸이면 모든 기사."""
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob(f"days_{lang}_*.parquet"))], ignore_index=True)
    d["자리"] = days.searchsorted(pd.to_datetime(d["날"]))
    d = d[d["자리"] < len(days)]
    flat = lambda c: d.pivot_table(index="자리", columns="흐름", values=c, aggfunc="sum").reindex(index=range(len(days)), columns=[*NAMES, "전체"]).fillna(0)
    whole, n, s, out = flat("수")["전체"], flat(f"{part}수")[NAMES], (flat(f"{part}강") - flat(f"{part}약"))[NAMES], {}
    first = int(d["자리"].min())
    for w in WINDOWS:
        on = lambda v, k: v.rolling(k, min_periods=min(k, 60)).sum()
        tone = on(s, w) / (on(n, w) + 5)
        push = on(s, w).div(on(whole, w) + 1, axis=0)
        for name, v, usual in (("tone", tone, on(s, 250) / (on(n, 250) + 5)), ("push", push, on(s, 250).div(on(whole, 250) + 1, axis=0))):
            gap = v - usual
            z = gap / gap.rolling(500, min_periods=120).std()
            z.iloc[:first + 120] = np.nan
            out[f"{name}{w}"] = z.clip(-4, 4).fillna(0).astype("float32")
    return out


def reported(folder, codes):
    """{해: 회사 × 흐름}. 그해 보고서를 낸 이듬해 4월부터 쓴다. 더 앞의 것은 가장 이른 보고서로 대신한다."""
    d = pd.read_parquet(Path(folder) / "ties.parquet")
    return {y: unit(g.pivot_table(index="코드", columns="흐름", values="세기").reindex(index=codes, columns=NAMES).fillna(0)) for y, g in d.groupby("해")}


def unit(w):
    return w.div(np.sqrt((w ** 2).sum(axis=1)).replace(0, np.nan), axis=0).fillna(0)


def said(rows, days, codes, at):
    """그 회사의 지난 기사에 흐름마다 함께 나온 몫에서 모든 회사의 몫을 뺀 것. rows는 (날, 코드, 흐름 번호)."""
    d = rows[(rows["날"] < days[at]) & (rows["날"] > days[at] - pd.Timedelta(days=730))]
    n = d.groupby(["코드", "흐름"]).size().unstack(fill_value=0).reindex(index=codes, columns=range(len(NAMES)), fill_value=0)
    share = (n + 0.) .div(n.sum(axis=1) + 10, axis=0)
    share.columns = NAMES
    return unit((share - share[n.sum(axis=1) > 20].mean()).clip(lower=0))


def rank_ic(s, y, day):
    """날마다의 차례 상관. 신호가 없는 회사는 빼고 잰다."""
    d = pd.DataFrame({"s": s, "y": y, "d": day})
    d = d[(d["s"] != 0) & d["y"].notna()]
    d[["s", "y"]] = d.groupby("d")[["s", "y"]].rank()
    return d.groupby("d")[["s", "y"]].apply(lambda g: g["s"].corr(g["y"]) if len(g) > 100 else np.nan).dropna()


def sure(ic, lag):
    """평균과, 기간이 겹치는 것을 감안한 t값."""
    v = ic.to_numpy() - ic.mean()
    n = len(v)
    if n < 20:
        return ic.mean(), 0.
    var = (v @ v + 2 * sum((1 - k / (lag + 1)) * (v[k:] @ v[:-k]) for k in range(1, lag + 1))) / n
    return ic.mean(), ic.mean() / np.sqrt(max(var, 1e-12) / n)


def moves(folder, days):
    """흐름을 재는 지수가 보통 흔들리는 크기에 견줘 얼마나 움직였나. ETF의 값(etf.parquet)을 두지 않았으면 재지 않는다."""
    if not (folder / "etf.parquet").exists():
        return {}
    from .flows_nums import gauges
    g, out = gauges(folder / "index_days.parquet", folder / "etf.parquet", days).reindex(columns=NAMES), {}
    for w in WINDOWS:
        v = g - g.shift(w)
        out[f"move{w}"] = (v / v.rolling(500, min_periods=120).std()).clip(-4, 4).fillna(0).astype("float32")
    return out


def blocks(stocks, flows, rest):
    """신호를 만드는 재료. rest의 줄마다 {달린 정도 이름: 줄 × 흐름}과 {세진 정도 이름: 줄 × 흐름}."""
    days = pd.DatetimeIndex(sorted({d for f in sorted(Path(stocks).glob("price_*.parquet")) for d in pd.read_parquet(f, columns=["날"])["날"].unique()}))
    langs = [q for q in ("ko", "en", "pr", "cb") if list(Path(flows).glob(f"days_{q}_*.parquet"))]
    push = {f"{lang} {part}{k}": v for lang in langs for part in ("", *PARTS) for k, v in strength(flows, lang, days, part).items()} | moves(Path(flows), days)
    codes = sorted(rest["코드"].unique())
    at, who = days.get_indexer(rest["날"]), pd.Index(codes).get_indexer(rest["코드"])
    books, rows = reported(flows, codes), pd.concat([pd.read_parquet(f) for f in sorted(Path(flows).glob("firm_*.parquet"))], ignore_index=True)
    have = {"links": np.zeros((len(rest), len(NAMES)), "f4"), "said": np.zeros((len(rest), len(NAMES)), "f4")}
    for i in np.unique(at):
        q = at == i
        year = days[i].year - (1 if days[i].month >= 4 else 2)
        have["links"][q] = books[max([y for y in books if y <= year] or [min(books)])].to_numpy("f4")[who[q]]
        have["said"][q] = said(rows, days, codes, i).to_numpy("f4")[who[q]]
    return have, {k: v.to_numpy()[at] for k, v in push.items()}


def learned(X, y, day, h, every=12, calm=.3):
    """흐름마다의 무게를 지난 자료로만 배워 더한 신호. every번의 날마다 다시 배운다."""
    days, out = np.unique(day), np.zeros(len(y))
    for n in range(24, len(days), every):
        old = (day <= days[n - 1 - (h - 1) // P.STEP - 1]) & np.isfinite(y)
        A, b = X[old], np.clip(y[old], -2, 2)
        w = np.linalg.solve(A.T @ A + calm * len(A) * np.eye(X.shape[1]) * (A ** 2).mean() * 10, A.T @ b)
        new = (day >= days[n]) & (day <= days[min(n + every, len(days)) - 1])
        out[new] = X[new] @ w
    return out


def firms(stocks, flows, rest, end=END):
    d = pd.read_parquet(rest)
    d = d[(d["날"] >= BEGIN) & (d["날"] <= end)]
    one = d[d["h"] == P.AHEAD[0]].reset_index(drop=True)
    have, push = blocks(stocks, flows, one)
    sums = {f"{a} × {b}": (have[a] * push[b]).sum(axis=1) for a in have for b in push}
    for a in have if {"ko push21", "en push21"} <= set(push) else ():
        for k in [f"{part}{v}{w}" for part in ("", *PARTS) for v in ("tone", "push") for w in WINDOWS]:
            sums[f"{a} × 두 말 {k}"] = sums[f"{a} × ko {k}"] + sums[f"{a} × en {k}"]
    out = []
    for h in P.AHEAD:
        g = one[["날", "코드"]].merge(d[d["h"] == h], on=["날", "코드"], how="left")
        y = g["z"] - g["p"]
        y -= y.groupby(g["날"]).transform("median")
        more = {f"배운 {a} × {b}": learned(have[a] * push[b], y.to_numpy(), one["날"].to_numpy(), h) for a in have for b in ("ko push21", "ko 사실push21", "ko 드문push21", "ko tone21", "en push21", "move21", "move5") if b in push}
        for name, s in {**sums, **more}.items():
            ic = rank_ic(s, y.to_numpy(), one["날"].to_numpy())
            lag = h // P.STEP
            (m, t), (_, t1), (_, t2) = sure(ic, lag), sure(ic[ic.index < SPLIT], lag), sure(ic[ic.index >= SPLIT], lag)
            out.append({"신호": name, "h": h, "상관": m, "t": t, "앞 t": t1, "뒤 t": t2, "번": len(ic)})
    return pd.DataFrame(out)


# ── 집값 ──────────────────────────────────

HOMES_END = "2024-02"  # 집값의 고르는 기간 끝(homes.py)


def town_signals(flows, index, part=""):
    """(달, 시군구) × 신호. part가 사실이면 일어난 일을 전하는 기사만, 일이면 여럿이 다룬 일을 한 번으로 센다. 그 동네가 나온 기사의 수가 평소보다 늘었나(more)와 좋은 쪽으로 기울었나(tone), 이사와 미분양의 변화."""
    from .flows import HOME
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(flows).glob("towns_ko_*.parquet"))], ignore_index=True)
    d["달"], d["구"] = pd.PeriodIndex(d["날"], freq="M"), d["시군구"].astype(int)
    months, towns = index.get_level_values("달").unique(), index.get_level_values("구").unique()
    if part == "사실":
        d = d[d["사실"]]
    d["셈"] = 1 / (1 + d["겹침"]) if part == "일" else 1.
    d["기운"] = d["부호"] * d["셈"]
    flat = lambda q, c, f: q.pivot_table(index="달", columns="구", values=c, aggfunc=f).reindex(index=months, columns=towns).fillna(0)
    out = {}
    for k in ["모두", *HOME]:
        q = d if k == "모두" else d[d["흐름"] == k]
        if len(q) < 1000:
            continue
        n, s = flat(q, "셈", "sum"), flat(q, "기운", "sum")
        for w in (3, 12):
            on = lambda v, w=w: v.rolling(w).sum()
            out[f"{part}{k} tone{w}"] = on(s) / (on(n) + 3)
            out[f"{part}{k} more{w}"] = np.log1p(on(n)) - np.log1p(n.rolling(24, min_periods=12).sum() * w / 24)
    return pd.DataFrame({k: v.stack() for k, v in out.items()}).reindex(index)


def town_numbers(folder, index):
    """(달, 시군구) × 신호. 이사, 미분양, 집을 산 사람이 어디 살고 몇 살인지(flows_nums.py의 home). 발표가 한 달쯤 늦어 한 달 늦춘다."""
    from .flows_place import codes
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob("home_*.parquet"))], ignore_index=True)
    months, towns = index.get_level_values("달").unique(), sorted(index.get_level_values("구").unique())
    d = d[(d["항목"] != "면적") & d["표"].isin(["이동", "미분양", "준공 뒤 미분양", "매입자 거주지", "매입자 나이"])]
    at = d[["표", "번호", "지역"]].drop_duplicates()
    top = {(r.표, r.번호.split(".")[-1]): r.지역 for r in at.itertuples() if len(r.번호.split(".")[-1]) in (2, 4)}
    two = d["표"].isin(["미분양", "준공 뒤 미분양"])
    place = pd.Series([(a, b) if t else (top.get((k, c.split(".")[-1][:4 if "." in c else 2]), ""), a) for k, c, a, b, t in zip(d["표"], d["번호"], d["지역"], d["둘째"], two, strict=True)], index=d.index)
    known = {p: [int(c) for c in codes(*p)] for p in place.unique()}
    d = d.assign(구=place.map(known), 달=pd.PeriodIndex(d["달"], freq="M"), 무엇=np.where(two, d["표"], d["항목"] + "|" + d["둘째"]))
    d = d[d["구"].str.len() > 0].explode("구")
    flat = {(k, w): g.pivot_table(index="달", columns="구", values="값", aggfunc="sum").reindex(columns=towns) for (k, w), g in d.groupby(["표", "무엇"])}
    sums = lambda v, n: v.reindex(pd.period_range("2013-01", months.max(), freq="M")).rolling(n, min_periods=max(n - 1, 1)).sum()
    out, go = {}, {w.split("|")[0]: v for (k, w), v in flat.items() if k == "이동"}
    for n in (3, 12):
        come = sums(go["시도내이동-시군구간 전입"] + go["시도간전입"], n)
        away = sums(go["시도내이동-시군구간 전출"] + go["시도간전출"], n)
        out[f"순이동{n}"] = (come - away) / (come + away)
        out[f"다른 시도에서{n}"] = sums(go["시도간전입"], n) / come
        out[f"전입 늘기{n}"] = np.log(come / come.shift(12))
        who = {w.split("|")[1]: sums(v, n) for (k, w), v in flat.items() if k == "매입자 거주지"}
        whole = sum(who[k] for k in ("관할 시군구내", "관할 시도내", "관할 시도외 서울", "관할 시도외 기타"))
        far = (who["관할 시도외 서울"] + who["관할 시도외 기타"]) / whole
        out[f"먼 곳 사람이 삼{n}"], out[f"먼 곳 사람 늘기{n}"] = far, far - far.shift(12)
        old = {w.split("|")[1]: sums(v, n) for (k, w), v in flat.items() if k == "매입자 나이"}
        young = (old["20대이하"] + old["30대"]) / sum(old[k] for k in ("20대이하", "30대", "40대", "50대", "60대", "70대이상"))
        out[f"젊은 사람이 삼{n}"], out[f"젊은 사람 늘기{n}"] = young, young - young.shift(12)
    for k in ("미분양", "준공 뒤 미분양"):
        v = np.log1p(flat[k, k].reindex(pd.period_range("2013-01", months.max(), freq="M")).ffill(limit=2).fillna(0))
        out[k], out[f"{k} 늘기3"], out[f"{k} 늘기12"] = v, v - v.shift(3), v - v.shift(12)
    return pd.DataFrame({k: v.shift(1).reindex(months).stack(future_stack=True) for k, v in out.items()}).rename_axis(["달", "구"]).reindex(index)


def homes(panel, past, flows, end=HOMES_END):
    """집값 모델이 못 맞힌 나머지를 동네 기사가 설명하는가. 달마다 시군구끼리의 차례로 잰다."""
    from .homes import MIX, answers, percent
    p = pd.read_pickle(panel)
    y = percent(answers(p)[0]).swaplevel().sort_index()
    got = pd.concat({pd.Period(f.stem[:7], "M"): pd.read_csv(f, index_col="구")[MIX] for f in sorted(Path(past).glob("????-??-01.csv")) if f.stem[:7] <= end}, names=["달", "구"])
    left = (y.reindex(got.index) - got).dropna()
    left = left[left.index.get_level_values("달") >= pd.Period("2020-12", "M")]
    every = pd.MultiIndex.from_product([pd.period_range("2020-01", end, freq="M"), sorted(p.index.get_level_values("구").unique())], names=["달", "구"])
    x = pd.concat([make(flows, every) for make, name in ((town_signals, "towns_ko_*"), (lambda *a: town_signals(*a, "사실"), "towns_ko_*"), (lambda *a: town_signals(*a, "일"), "towns_ko_*"), (town_numbers, "home_*")) if any(Path(flows).glob(name + ".parquet"))], axis=1).reindex(left.index)
    month, rows = left.index.get_level_values("달"), []
    flat = left - left.groupby(month).transform("median")
    for c in x:
        v = x[c].to_numpy()
        ic = pd.DataFrame({"s": v, "y": flat.to_numpy(), "d": month.astype(str)}).groupby("d")[["s", "y"]].apply(lambda g: g["s"].corr(g["y"], method="spearman") if (g["s"] != 0).sum() > 12 else np.nan).dropna()
        m, t = sure(ic, 3)
        rows.append({"신호": c, "상관": m, "t": t, "달": len(ic)})
    return pd.DataFrame(rows), x, left


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["left", "firms", "homes"])
    a.add_argument("--stocks", type=Path)
    a.add_argument("--panel", type=Path, help="homes.py --keep로 둔 표")
    a.add_argument("--past", type=Path, help="data 브랜치의 learn/집값")
    a.add_argument("--flows", type=Path)
    a.add_argument("--left", type=Path)
    a.add_argument("--out", type=Path)
    a.add_argument("--end", default=END)
    a = a.parse_args(argv)
    if a.what == "left":
        left(a.stocks, a.end).to_parquet(a.out, index=False)
    elif a.what == "homes":
        t = homes(a.panel, a.past, a.flows)[0].dropna()
        print(f"신호 {len(t)}가지. 아무 힘이 없어도 |t|가 2를 넘는 것이 {len(t) * .046:.0f}개쯤 나온다. 넘은 것 {(t['t'].abs() > 2).sum()}개")
        print(t.reindex(t["t"].abs().sort_values(ascending=False).index).head(20).round(3).to_string(index=False))
    else:
        t = firms(a.stocks, a.flows, a.left, a.end)
        t = t.reindex(t["t"].abs().sort_values(ascending=False).index)
        print(f"신호와 기간 {len(t)}가지. 아무 힘이 없어도 |t|가 2를 넘는 것이 {len(t) * .046:.0f}개쯤 나온다. 넘은 것 {(t['t'].abs() > 2).sum()}개, 3을 넘은 것 {(t['t'].abs() > 3).sum()}개")
        print(t.head(25).round(3).to_string(index=False))


if __name__ == "__main__":
    main()
