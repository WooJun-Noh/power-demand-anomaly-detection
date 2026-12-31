"""주식 · ETF · 지수마다 하루, 한 달, 석 달, 한 해, 다섯 해, 열 해 사이에 얼마나 오르내렸는지와 그 사이의 흐름을 낸다.

    python part5_money/charts.py --store 폴더 --out out/chart        # 폴더의 묶음에 새 날을 더하고 out/chart/*.json을 만든다

폴더(비공개 저장소 business-data의 charts 브랜치)
- stock.parquet, etf.parquet: 날마다의 종가 · 대비(회사는 주식 수도). 2020년부터. 거래대금과 시장은 2026년 12월에 넣어 그 앞의 날에는 비어 있다. 새 날만 더 받는다. etf.parquet이 없으면 2020년부터 모두 받는다.
- stock.parquet이 없으면 같은 저장소 stocks 브랜치의 price_연도.parquet(part6_ahead/stocks_raw.py)을 --from으로 준다.

자료
- 회사 · ETF · 코스피 200 · 미국 지수: 금융위원회(한국거래소), 공공데이터포털. 2020년 1월 2일부터. 그 앞은 공개된 것이 없다.
- 코스피와 코스닥의 2019년까지: 한국은행 경제통계시스템(ECOS). 코스피는 1995년, 코스닥은 2003년부터 날마다.
- S&P 500의 2020년 7월까지(그 뒤는 위의 자료): Robert Shiller의 달 평균(stock_rules.py와 같은 것).

주식을 쪼개거나 합치거나 새로 찍으면(액면분할 · 병합 · 증자) 하루 사이에 값의 뜻이 바뀐다. 거래소는 그날의 기준가격(종가 − 대비)을 그만큼 고쳐 두므로,
기준가격이 앞 종가와 다르면 그 비율을 앞의 모든 값에 곱해 이어 붙인다(adjusted). 오래 멈췄다 다시 열린 날은 주식 수를 함께 본다. 현금 배당은 기준가격에 들어 있지 않아 이 값에도 없다.
ETF는 분배금만큼도 기준가격이 낮아지므로 크게 다른 날(쪼갠 날)만 이어 붙인다(funded).
오를지 내릴지를 말하지 않는다.
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import http_get_json, service_key  # noqa: E402
from part5_money import etf, market, stocks  # noqa: E402

SPANS = {"1개월": {"months": 1}, "3개월": {"months": 3}, "1년": {"years": 1}, "5년": {"years": 5}, "10년": {"years": 10}}
FIRST = "20200101"
PARTS = 64  # 회사와 ETF를 나눠 담을 파일의 수. 코드로 고르게 나눈다(part, site/trend.js의 part와 같다)
TOP = 10
ENDS = 1000  # 가장 높고 낮았던 날까지 적을 회사의 수(시가총액이 큰 순서). 답할 때 받는 파일이라 모두 적으면 무겁다
ECOS = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/20000/802Y001/D/19900101/20191231/{item}"
LONG = {"코스피": "0001000", "코스닥": "0089000"}


def adjusted(d):
    """한 종목의 날마다(날이 차례로 놓인 종가 · 대비 · 주식수 · 거래량) → 쪼개거나 새로 찍은 것을 이어 붙인 값. 마지막 날은 그날 종가다.

    오래 멈췄다 다시 열리는 날의 기준가격은 그날 아침의 경매로 정해져, 회사가 주식을 바꾼 것과 상관없이 앞 종가와 다르다(2020~2026년에 325번).
    그때는 주식 수를 함께 본다. 주식 수가 그대로면 값이 정말 그만큼 움직인 것이고, 줄어든 비율이 딱 떨어지면(감자 · 병합) 그 비율로 잇는다.
    둘이 크게 어긋나면 앞의 값과 견줄 수 없으므로 비운다.
    """
    base = d["종가"] - d["대비"]
    step = (base / d["종가"].shift()).where(base > 0).fillna(1.0)
    if "거래량" in d:
        n, idle = (d["주식수"].shift() / d["주식수"]).fillna(1.0), d["거래량"].shift().eq(0) & d["거래량"].shift(2).eq(0)
        whole = (n / n.round() - 1).abs() < .005
        step = step.mask(idle & (n - 1).abs().lt(.1), 1.0).mask(idle & step.gt(1.1) & n.gt(1.1) & whole, n)
        step = step.mask(idle & step.gt(1.1) & (step / n - 1).abs().gt(.25), float("nan"))
        k = step.isna().to_numpy().nonzero()[0]
        if len(k):  # 견줄 수 없는 날의 앞은 버린다
            d, step = d.iloc[k[-1]:], step.iloc[k[-1]:].fillna(1.0)
    return d["종가"] * step[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)


def funded(d):
    """ETF는 분배금을 나눠 준 날에도 기준가격이 낮아지므로, 쪼갠 것만 이어 붙인다. 나눠 준 분배금은 이 값에 없다."""
    return etf.joined(d)[0]


def near(v, full=False):
    """값을 적는 자리. 쪼갠 뒤의 옛 값은 원 아래까지 나오므로 작은 값만 소수로 둔다. 지수(full)는 늘 소수 둘째 자리까지."""
    return None if pd.isna(v) else round(float(v)) if abs(v) >= 1000 and not full else round(float(v), 2)


def axis(days):
    """그래프의 가로 자리 셋: 석 달은 날마다, 한 해는 주의 마지막 거래일, 그 앞은 달의 마지막 거래일. 앞의 둘은 비교하는 날부터 시작한다."""
    last, s = days[-1], days.to_series()
    at = lambda k: days[days <= last - pd.DateOffset(**SPANS[k])]  # noqa: E731
    begin = lambda k: at(k)[-1] if len(at(k)) else days[0]  # noqa: E731
    week = s[s >= begin("1년")].groupby(s[s >= begin("1년")].dt.to_period("W-SUN")).last()
    return {"날": days[days >= begin("3개월")], "주": pd.DatetimeIndex(sorted({begin("1년"), *week})), "달": pd.DatetimeIndex(s.groupby(s.dt.to_period("M")).last())}


def named(ax):
    return {"날": [str(t.date()) for t in ax["날"]], "주": [str(t.date()) for t in ax["주"]], "달": [str(t.date())[:7] for t in ax["달"]]}


def spans(s, days, full=False):
    """기간마다 [바뀐 폭(%), 바뀐 값, 가장 높았던 값, 그날, 가장 낮았던 값, 그날]. 그때 없던 것은 뺀다. 「전체」는 자료가 처음 있는 날부터."""
    last, now, out = days[-1], float(s.iloc[-1]), {}
    for k, ago in (SPANS | {"전체": None}).items():
        t = days[0] if ago is None else (e[-1] if len(e := days[days <= last - pd.DateOffset(**ago)]) else None)
        part = s[s.index >= t] if t is not None else s[:0]
        if ago is None:
            part = s
        elif t is None or not len(part) or s.index[0] > t:
            continue
        old = etf.back(s, t) if ago else float(s.iloc[0])
        if not old:
            continue
        hi, lo = part.idxmax(), part.idxmin()
        out[k] = [round((now / old - 1) * 100, 1), near(now - old, full), near(part[hi], full), str(hi.date()), near(part[lo], full), str(lo.date())]
    return out


def official(x):
    """ETF의 하루 변화 (바뀐 값, %). x: 마지막 날의 줄. 분배금을 나눠 준 날은 그만큼 낮춘 기준가격과 비교한다. 거래소와 증권 앱이 보이는 값과 같다."""
    base = x["종가"] - x["대비"]
    return None if not base > 0 else (near(x["대비"]), round(float(x["종가"] / base - 1) * 100, 2))


def flow(s, days, ax, full=False):
    """한 종목의 흐름 하나. s: 이어 붙인 날마다의 값, days: 모든 거래일."""
    at = s.reindex(days).ffill(limit=10)  # 며칠 거래가 멈춘 것은 앞 값으로 잇는다
    a, b = at.iloc[-1], at.iloc[-2]
    return {"값": near(a, full), "하루": [near(a - b, full), round(float(a / b - 1) * 100, 2)] if b == b else None, "첫": str(s.index[0].date()), "기간": spans(s, days, full),
            **{k: trim([near(v, full) for v in at.reindex(ax[k])]) for k in ("날", "주", "달")}}


def trim(v):
    """앞의 빈 값은 떼어 낸다. 화면은 끝을 맞춰 읽는다."""
    k = next((i for i, x in enumerate(v) if x is not None), len(v))
    return v[k:]


def alone(s, more=None):
    """지수 하나. 자료마다 거래일이 달라 가로 자리를 따로 둔다. more: 앞에 이어 붙일 옛 값(날마다 또는 달마다)."""
    whole = s if more is None else pd.concat([more[more.index < s.index[0]], s])
    days = whole.index
    return {"날짜": str(days[-1].date()), "축": named(ax := axis(days)), **flow(whole, days, ax, full=True)}


def old_index(name, key, get=http_get_json):
    """코스피 · 코스닥의 2019년까지(한국은행)."""
    from facts.stats import fetch
    r = fetch(ECOS.format(key=key, item=LONG[name]))["StatisticSearch"]["row"]
    return pd.Series({pd.Timestamp(x["TIME"]): float(x["DATA_VALUE"]) for x in r}, dtype=float).sort_index()


def indexes(key, get=http_get_json, kept=None):
    """지수마다의 흐름. kept를 주면 2019년까지의 값을 거기에 담아 둔다."""
    out = {}
    for name in market.NAMES:
        more = None
        if name in LONG and os.environ.get("ECOS_KEY"):
            try:
                more = old_index(name, os.environ["ECOS_KEY"].strip())
            except Exception as e:  # noqa: BLE001  주소에 열쇠가 들어 있으므로 오류의 글은 찍지 않는다
                print(name, "2019년까지의 값을 못 받음:", type(e).__name__, file=sys.stderr)
        if kept is not None and more is not None:
            kept[name] = more
        out[name] = alone(market.fetch(name, key, get), more)
    for name, (code, said, *_) in etf.US.items():
        more = None
        if name == "S&P 500":
            try:
                from part5_money.stock_rules import load
                more = load()["주가"]["1990":"2020-12"]
                more.index = more.index.to_period("M").to_timestamp() + pd.Timedelta(days=14)  # 달 평균이라 달의 가운데에 둔다
            except Exception as e:  # noqa: BLE001
                print(name, "2019년까지의 값을 못 받음:", type(e).__name__, file=sys.stderr)
        if kept is not None and more is not None:
            kept[name] = more
        out[name] = alone(etf.index(etf.rows(key, get, srtnCd=code, beginBasDt=FIRST), said), more)
    return out


def part(code):
    n = 0
    for c in code:
        n = (n * 7 + ord(c)) % PARTS
    return n


def many(d, price=adjusted):
    """모든 종목 → (가로 자리, {코드: 흐름}). 마지막 날에 없는 것(없어진 회사)은 뺀다."""
    days = pd.DatetimeIndex(sorted(d["날"].unique()))
    ax, last = axis(days), days[-1]
    live = set(d.loc[d["날"] == last, "코드"])
    out = {}
    for code, g in d[d["코드"].isin(live)].groupby("코드", sort=False):
        out[code] = {"이름": g["이름"].iloc[-1], **flow(price(g.set_index("날")), days, ax)}
        if price is funded and (r := official(g.iloc[-1])):
            plain, out[code]["하루"] = out[code]["하루"], list(r)
            if plain and plain[1] < r[1] - .05:
                out[code]["분배락"] = 1
    return ax, out


def amount(won):
    """원 → 억 원. 조금이라도 거래됐으면 0이 되지 않게 한다. 0은 그날 거래가 없었다는 뜻으로 읽는다."""
    v = float(won or 0) / 1e8 if won == won else 0
    return round(v) if v >= 100 else max(round(v, 2), .01) if v > 0 else 0


def board(kind, now, order, got):
    """순위 화면이 줄 세울 표와 하루 사이에 오르내린 수. now: 마지막 날의 줄, order: 시가총액(순자산)이 큰 차례.

    줄은 [코드, 이름, 갈래, 종가, 시가총액이나 순자산(억 원), 거래대금(억 원), 하루, 1개월, 3개월, 1년, 5년]. 갈래는 회사면 0 코스피 1 코스닥, ETF면 레버리지와 인버스가 1.
    코넥스는 하루에 몇 주만 거래되는 회사가 많아 뺀다. 거래대금과 시장이 없는 옛 묶음이면 None.
    """
    if "거래대금" not in now or now["거래대금"].isna().all():
        return None
    now, rows = now.set_index("코드"), []
    for c in order:
        x, g = now.loc[c], got[c]
        if kind == "회사" and x["시장"] not in ("KOSPI", "KOSDAQ"):
            continue
        cap = x["종가"] * x["주식수"] if kind == "회사" else x["순자산"]
        rows.append([c, g["이름"], int(x["시장"] == "KOSDAQ" if kind == "회사" else bool(etf_twice(g["이름"]))), g["값"], round(float(cap) / 1e8) if cap == cap else 0, amount(x["거래대금"]),
                     g["하루"][1] if g["하루"] else None, *(g["기간"][k][0] if k in g["기간"] else None for k in ("1개월", "3개월", "1년", "5년"))])
    day = [r[6] for r in rows if r[5] and r[6] is not None and not (kind == "ETF" and r[2])]
    return rows, [sum(v > 0 for v in day), sum(v < 0 for v in day), sum(v == 0 for v in day)]


def moves(d, day, price=adjusted):
    """그날까지의 자료로 회사마다 {이름: (이어 붙인 날마다의 값, 거래일)}. 답이 읽는 표를 고칠 때 쓴다."""
    d = d[d["날"] <= day]
    days = pd.DatetimeIndex(sorted(d["날"].unique()))
    live = set(d.loc[d["날"] == days[-1], "코드"])
    return days, {g["이름"].iloc[-1]: price(g.set_index("날")) for _, g in d[d["코드"].isin(live)].groupby("코드", sort=False)}


def change(s, days, at, digits=1):
    """at 뒤로 바뀐 폭(%). 그때 없던 종목이면 None. 며칠 거래가 멈췄으면 그 앞의 값과 비교한다."""
    old = etf.back(s, at) if at is not None and s.index[0] <= at else None
    return round((float(s.iloc[-1]) / old - 1) * 100, digits) if old else None


def before(days, **ago):
    e = days[days <= days[-1] - pd.DateOffset(**ago)]
    return e[-1] if len(e) else None


def far(s):
    """[자료의 첫날 뒤로 바뀐 폭(%), 그 첫날, 가장 높았던 값, 그날, 가장 낮았던 값, 그날]."""
    hi, lo = s.idxmax(), s.idxmin()
    return [round((float(s.iloc[-1]) / float(s.iloc[0]) - 1) * 100, 1), str(s.index[0].date()), near(s[hi]), str(hi.date()), near(s[lo]), str(lo.date())]


def mend_stocks(out, d):
    """dashboard/stocks.json의 변화를 이어 붙인 값으로 고쳐 쓰고, 5년과 2020년부터의 변화, 그날의 거래대금(억 원)을 더한다. 지금까지는 주식을 쪼갠 회사의 변화를 비워 두었다."""
    days, by = moves(d, out["날"])
    if str(days[-1].date()) != out["날"]:
        raise RuntimeError(f"묶음의 마지막 날이 다름: {days[-1].date()} / {out['날']}")
    at = [before(days, **v) for v in (*stocks.AGO.values(), {"years": 5})]
    year = at[2]
    day, long, ends, new = {}, {}, {}, {}
    now = d[d["날"] == days[-1]]
    paid = {} if "거래대금" not in d or now["거래대금"].isna().all() else dict(zip(now["이름"], now["거래대금"]))
    eve = days[days < pd.Timestamp(days[-1].year, 1, 1)]  # 지난해의 마지막 거래일
    for i, (name, x) in enumerate(out["종목"].items()):
        s = by.get(name)
        if s is None:
            continue
        x[3:] = [change(s, days, t) for t in at] + ([amount(paid[name])] if name in paid else [])
        if len(s) > 1 and s.index[-2] == days[-2]:
            day[name] = change(s, days, days[-2])
        if len(eve) and (r := change(s, days, eve[-1])) is not None:
            new[name] = r
        long[name] = far(s) if i < ENDS else far(s)[:2]
        if i < ENDS and s.index[0] <= year:
            _, _, hi, on, lo, off = far(s[s.index >= year])
            ends[name] = [hi, on, lo, off]
    out["올해"] = new
    out["하루"], out["길게"], out["1년"] = {"앞 거래일": str(days[-2].date()), "변화": day}, long, ends
    out["비교한 날"]["5년"] = str(at[-1].date())
    return out


def mend_funds(out, d):
    """dashboard/etf.json에 {이름: [5년 사이의 변화, 2020년부터의 변화, 첫날]}을 더하고, 하루의 변화를 거래소의 것으로 바꾼다."""
    days, by = moves(d, out["날"], funded)
    at = before(days, years=5)
    out["길게"] = {k: [change(by[k], days, at), *far(by[k])[:2]] for k in out["종목"] if k in by}
    now = d[d["날"] == days[-1]].set_index("코드")
    for v in out["종목"].values():
        if v[0] in now.index and (r := official(now.loc[v[0]])):
            v[4] = r[1]
            if "거래대금" in now and now.loc[v[0], "거래대금"] == now.loc[v[0], "거래대금"]:
                v[3] = amount(now.loc[v[0], "거래대금"])  # 5천만 원이 안 되게 거래된 날이 0으로 줄면 거래가 없던 것으로 읽힌다
    return out


def mend_index(x, more=None, mean=False, spans=None):
    """지수 하나에 5년과 10년 사이의 변화, 자료가 없던 옛날의 달마다의 값을 더한다. mean: 그 값이 달의 마지막 종가가 아니라 평균이다."""
    for k in ("5년", "10년"):
        if k in (spans or {}):
            x[f"{k}(%)"] = spans[k][0]
    if more is None:
        return x
    m = more.groupby(more.index.to_period("M")).last()
    x["옛 달마다"] = {str(k): round(float(v), 2) for k, v in m.items() if str(k) < min(x["달마다"])}
    if mean:
        x["옛 값은 평균"] = True
    return x


def merge(old, new):
    d = pd.concat([old, new]) if old is not None else new
    return d.drop_duplicates(["날", "코드"], keep="last").sort_values(["코드", "날"], ignore_index=True)


def since(old):
    return pd.Timestamp(FIRST) if old is None else old["날"].max() - pd.Timedelta(days=7)  # 며칠은 다시 받아, 고쳐진 값이 있으면 바꾼다


def new_stocks(key, begin, get=http_get_json):
    r = pd.DataFrame(stocks.rows(key, get, beginBasDt=f"{begin:%Y%m%d}"))
    num = lambda c: pd.to_numeric(r[c], errors="coerce")  # noqa: E731
    return pd.DataFrame({"날": pd.to_datetime(r["basDt"]), "코드": r["srtnCd"], "이름": r["itmsNm"].str.strip(), "종가": num("clpr"), "대비": num("vs"), "주식수": num("lstgStCnt"), "거래량": num("trqu"), "거래대금": num("trPrc"), "시장": r["mrktCtg"]})


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--from", dest="raw", type=Path, help="stock.parquet이 없을 때 읽을 price_연도.parquet의 폴더")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--mend", type=Path, help="stocks.json · etf.json · market.json · us.json이 있는 폴더. 답이 읽는 변화를 이어 붙인 값으로 고치고 긴 기간을 더한다")
    p.add_argument("--no-fetch", action="store_true", help="새로 받지 않고 있는 묶음으로만 만든다(시험)")
    a = p.parse_args(argv)
    key = None if a.no_fetch else service_key()
    if key is None and not a.no_fetch:
        print("건너뜀 — 인증키 없음")
        return 0
    read = lambda f: pd.read_parquet(f) if f.exists() else None  # noqa: E731
    s, e = read(a.store / "stock.parquet"), read(a.store / "etf.parquet")
    if s is None and a.raw:
        s = pd.concat([pd.read_parquet(f, columns=["날", "코드", "이름", "종가", "대비", "주식수", "거래량"]) for f in sorted(a.raw.glob("price_*.parquet"))])
    if s is None:
        raise SystemExit("stock.parquet이 없음. --from으로 처음 묶음을 줄 것")
    if key:
        s = merge(s, new_stocks(key, since(s)))
        e = merge(e, etf.history(key, since=since(e)).rename(columns={"거래": "거래대금"})[["날", "코드", "이름", "종가", "대비", "순자산", "거래대금"]])
        a.store.mkdir(parents=True, exist_ok=True)
        s.to_parquet(a.store / "stock.parquet", compression="zstd", index=False)
        e.to_parquet(a.store / "etf.parquet", compression="zstd", index=False)
    a.out.mkdir(parents=True, exist_ok=True)
    made = {"만든 때": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes")}
    save = lambda name, v: (a.out / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # noqa: E731
    kept = {}
    first, names = made | ({"지수": indexes(key, kept=kept)} if key else {}), {}
    for kind, d, size in (("회사", s, "주식수"), ("ETF", e, "순자산")):
        if d is None:
            continue
        ax, got = many(d, adjusted if kind == "회사" else funded)
        now = d[d["날"] == d["날"].max()]
        big = (now["종가"] * now["주식수"] if kind == "회사" else now["순자산"]).set_axis(now["코드"]).sort_values(ascending=False)
        order = [c for c in big.index if c in got]
        if len(order) < (2000 if kind == "회사" else 800):
            raise RuntimeError(f"{kind}가 덜 옴: {len(order)}")
        head = {"날짜": str(d["날"].max().date()), "축": named(ax)}
        top = [c for c in order if kind == "회사" or not etf_twice(got[c]["이름"])][:TOP]
        first[kind] = head | {"차례": top, "종목": {c: got[c] for c in top}}  # 「102110」 같은 이름은 자바스크립트가 숫자로 보고 앞으로 옮기므로 차례를 따로 적는다
        names[kind] = [[got[c]["이름"], c] for c in order]
        if made_board := board(kind, now, order, got):
            rows, first[kind]["하루 수"] = made_board
            save(f"rank_{'s' if kind == '회사' else 'e'}", {"날짜": head["날짜"], "줄": rows})
        for i in range(PARTS):
            save(f"{'s' if kind == '회사' else 'e'}{i}", head | {"종목": {c: got[c] for c in order if part(c) == i}})
        print(kind, head["날짜"], len(order), "개", len(d), "줄")
    save("first", first)
    save("names", names)
    if a.mend:
        mend(a.mend, s, e, kept, first.get("지수", {}))
    return 0


def mend(folder, s, e, kept, got):
    """한 파일을 못 고쳐도 나머지는 고친다. 고치지 못한 파일은 예전 그대로 쓰인다."""
    def index(names):
        return lambda x: [mend_index(x["지수"][n], kept.get(n), n == "S&P 500", got[n]["기간"] if got[n]["날짜"] == x["지수"][n]["날"] else None) for n in names if n in got and n in x["지수"]] and x
    for f, fix in (("stocks", lambda x: mend_stocks(x, s)), ("etf", lambda x: mend_funds(x, e)), ("market", index(market.NAMES)), ("us", index(etf.US))):
        at = folder / f"{f}.json"
        if not at.exists():
            continue
        try:
            new = fix(json.loads(at.read_text(encoding="utf-8")))
            if new:
                at.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
                print("고침", f, at.stat().st_size)
        except Exception as x:  # noqa: BLE001
            print(f"{f}.json을 고치지 못함: {type(x).__name__} {str(x)[:100]}", file=sys.stderr)


def etf_twice(name):
    """레버리지와 인버스. 큰 것을 고를 때 뺀다."""
    return re.search(r"레버리지|인버스|2X|곱버스", name)


if __name__ == "__main__":
    sys.exit(main())
