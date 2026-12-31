"""주식 · ETF · 지수마다 하루, 한 달, 석 달, 한 해, 다섯 해, 열 해 사이에 얼마나 오르내렸는지와 그 사이의 흐름을 낸다.

    python part5_money/charts.py --store 폴더 --out out/chart        # 폴더의 묶음에 새 날을 더하고 out/chart/*.json을 만든다

폴더(비공개 저장소 business-data의 charts 브랜치)
- stock.parquet, etf.parquet: 날마다의 종가 · 대비(회사는 주식 수도). 2020년부터. 새 날만 더 받는다. etf.parquet이 없으면 2020년부터 모두 받는다.
- stock.parquet이 없으면 같은 저장소 stocks 브랜치의 price_연도.parquet(part6_ahead/stocks_raw.py)을 --from으로 준다.

자료
- 회사 · ETF · 코스피 200 · 미국 지수: 금융위원회(한국거래소), 공공데이터포털. 2020년 1월 2일부터. 그 앞은 공개된 것이 없다.
- 코스피와 코스닥의 2019년까지: 한국은행 경제통계시스템(ECOS). 코스피는 1995년, 코스닥은 2003년부터 날마다.
- S&P 500의 2019년까지: Robert Shiller의 달 평균(stock_rules.py와 같은 것).

주식을 쪼개거나 합치거나 새로 찍으면(액면분할 · 병합 · 증자) 하루 사이에 값의 뜻이 바뀐다. 거래소는 그날의 기준가격(종가 − 대비)을 그만큼 고쳐 두므로,
기준가격이 앞 종가와 다르면 그 비율을 앞의 모든 값에 곱해 이어 붙인다(adjusted). 현금 배당은 기준가격에 들어 있지 않아 이 값에도 없다.
오를지 내릴지를 말하지 않는다.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import http_get_json, service_key  # noqa: E402
from part5_money import etf, market, stocks  # noqa: E402

SPANS = {"1개월": {"months": 1}, "3개월": {"months": 3}, "1년": {"years": 1}, "5년": {"years": 5}, "10년": {"years": 10}}
FIRST = "20200101"
PARTS = 64  # 회사와 ETF를 나눠 담을 파일의 수. 코드의 글자 값을 더해 나눈 나머지(site/trend.js의 part와 같다)
TOP = 10
ECOS = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/20000/802Y001/D/19900101/20191231/{item}"
LONG = {"코스피": "0001000", "코스닥": "0089000"}


def adjusted(d):
    """한 종목의 날마다(날이 차례로 놓인 종가 · 대비) → 쪼개거나 새로 찍은 것을 이어 붙인 값. 마지막 날은 그날 종가다."""
    base = d["종가"] - d["대비"]
    step = (base / d["종가"].shift()).where(base > 0).fillna(1.0)
    return d["종가"] * step[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)


def near(v):
    """값을 적는 자리. 쪼갠 뒤의 옛 값은 원 아래까지 나오므로 작은 값만 소수로 둔다."""
    return None if pd.isna(v) else round(float(v)) if abs(v) >= 1000 else round(float(v), 2)


def axis(days):
    """그래프의 가로 자리 셋: 석 달은 날마다, 한 해는 주의 마지막 거래일, 그 앞은 달의 마지막 거래일. 앞의 둘은 비교하는 날부터 시작한다."""
    last, s = days[-1], days.to_series()
    at = lambda k: days[days <= last - pd.DateOffset(**SPANS[k])]  # noqa: E731
    begin = lambda k: at(k)[-1] if len(at(k)) else days[0]  # noqa: E731
    week = s[s >= begin("1년")].groupby(s[s >= begin("1년")].dt.to_period("W-SUN")).last()
    return {"날": days[days >= begin("3개월")], "주": pd.DatetimeIndex(sorted({begin("1년"), *week})), "달": pd.DatetimeIndex(s.groupby(s.dt.to_period("M")).last())}


def named(ax):
    return {"날": [str(t.date()) for t in ax["날"]], "주": [str(t.date()) for t in ax["주"]], "달": [str(t.date())[:7] for t in ax["달"]]}


def spans(s, days):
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
        out[k] = [round((now / old - 1) * 100, 1), near(now - old), near(part[hi]), str(hi.date()), near(part[lo]), str(lo.date())]
    return out


def flow(s, days, ax):
    """한 종목의 흐름 하나. s: 이어 붙인 날마다의 값, days: 모든 거래일."""
    at = s.reindex(days).ffill(limit=10)  # 며칠 거래가 멈춘 것은 앞 값으로 잇는다
    a, b = at.iloc[-1], at.iloc[-2]
    return {"값": near(a), "하루": [near(a - b), round(float(a / b - 1) * 100, 2)] if b == b else None, "첫": str(s.index[0].date()), "기간": spans(s, days),
            **{k: trim([near(v) for v in at.reindex(ax[k])]) for k in ("날", "주", "달")}}


def trim(v):
    """앞의 빈 값은 떼어 낸다. 화면은 끝을 맞춰 읽는다."""
    k = next((i for i, x in enumerate(v) if x is not None), len(v))
    return v[k:]


def alone(s, more=None):
    """지수 하나. 자료마다 거래일이 달라 가로 자리를 따로 둔다. more: 앞에 이어 붙일 옛 값(날마다 또는 달마다)."""
    whole = s if more is None else pd.concat([more[more.index < s.index[0]], s])
    days = whole.index
    return {"날짜": str(days[-1].date()), "축": named(ax := axis(days)), **flow(whole, days, ax)}


def old_index(name, key, get=http_get_json):
    """코스피 · 코스닥의 2019년까지(한국은행)."""
    from facts.stats import fetch
    r = fetch(ECOS.format(key=key, item=LONG[name]))["StatisticSearch"]["row"]
    return pd.Series({pd.Timestamp(x["TIME"]): float(x["DATA_VALUE"]) for x in r}, dtype=float).sort_index()


def indexes(key, get=http_get_json):
    out = {}
    for name in market.NAMES:
        more = None
        if name in LONG and os.environ.get("ECOS_KEY"):
            try:
                more = old_index(name, os.environ["ECOS_KEY"].strip())
            except Exception as e:  # noqa: BLE001  주소에 열쇠가 들어 있으므로 오류의 글은 찍지 않는다
                print(name, "2019년까지의 값을 못 받음:", type(e).__name__, file=sys.stderr)
        out[name] = alone(market.fetch(name, key, get), more)
    for name, (code, said, *_) in etf.US.items():
        more = None
        if name == "S&P 500":
            try:
                from part5_money.stock_rules import load
                more = load()["주가"][:"2019-12"]
                more = more[more.index >= "1990"]
                more.index = more.index + pd.offsets.MonthEnd(0)
            except Exception as e:  # noqa: BLE001
                print(name, "2019년까지의 값을 못 받음:", type(e).__name__, file=sys.stderr)
        out[name] = alone(etf.index(etf.rows(key, get, srtnCd=code, beginBasDt=FIRST), said), more)
    return out


def part(code):
    return sum(map(ord, code)) % PARTS


def many(d):
    """모든 종목 → (가로 자리, {코드: 흐름}). 마지막 날에 없는 것(없어진 회사)은 뺀다."""
    days = pd.DatetimeIndex(sorted(d["날"].unique()))
    ax, last = axis(days), days[-1]
    live = set(d.loc[d["날"] == last, "코드"])
    out = {}
    for code, g in d[d["코드"].isin(live)].groupby("코드", sort=False):
        out[code] = {"이름": g["이름"].iloc[-1], **flow(adjusted(g.set_index("날")), days, ax)}
    return ax, out


def merge(old, new):
    d = pd.concat([old, new]) if old is not None else new
    return d.drop_duplicates(["날", "코드"], keep="last").sort_values(["코드", "날"], ignore_index=True)


def since(old):
    return pd.Timestamp(FIRST) if old is None else old["날"].max() - pd.Timedelta(days=7)  # 며칠은 다시 받아, 고쳐진 값이 있으면 바꾼다


def new_stocks(key, begin, get=http_get_json):
    r = pd.DataFrame(stocks.rows(key, get, beginBasDt=f"{begin:%Y%m%d}"))
    num = lambda c: pd.to_numeric(r[c], errors="coerce")  # noqa: E731
    return pd.DataFrame({"날": pd.to_datetime(r["basDt"]), "코드": r["srtnCd"], "이름": r["itmsNm"].str.strip(), "종가": num("clpr"), "대비": num("vs"), "주식수": num("lstgStCnt")})


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--from", dest="raw", type=Path, help="stock.parquet이 없을 때 읽을 price_연도.parquet의 폴더")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--no-fetch", action="store_true", help="새로 받지 않고 있는 묶음으로만 만든다(시험)")
    a = p.parse_args(argv)
    key = None if a.no_fetch else service_key()
    if key is None and not a.no_fetch:
        print("건너뜀 — 인증키 없음")
        return 0
    read = lambda f: pd.read_parquet(f) if f.exists() else None  # noqa: E731
    s, e = read(a.store / "stock.parquet"), read(a.store / "etf.parquet")
    if s is None and a.raw:
        s = pd.concat([pd.read_parquet(f, columns=["날", "코드", "이름", "종가", "대비", "주식수"]) for f in sorted(a.raw.glob("price_*.parquet"))])
    if s is None:
        raise SystemExit("stock.parquet이 없음. --from으로 처음 묶음을 줄 것")
    if key:
        s = merge(s, new_stocks(key, since(s)))
        e = merge(e, etf.history(key, since=since(e))[["날", "코드", "이름", "종가", "대비", "순자산"]])
        a.store.mkdir(parents=True, exist_ok=True)
        s.to_parquet(a.store / "stock.parquet", compression="zstd", index=False)
        e.to_parquet(a.store / "etf.parquet", compression="zstd", index=False)
    a.out.mkdir(parents=True, exist_ok=True)
    made = {"만든 때": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes")}
    save = lambda name, v: (a.out / f"{name}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # noqa: E731
    first, names = made | ({"지수": indexes(key)} if key else {}), {}
    for kind, d, size in (("회사", s, "주식수"), ("ETF", e, "순자산")):
        if d is None:
            continue
        ax, got = many(d)
        now = d[d["날"] == d["날"].max()]
        big = (now["종가"] * now["주식수"] if kind == "회사" else now["순자산"]).set_axis(now["코드"]).sort_values(ascending=False)
        order = [c for c in big.index if c in got]
        if len(order) < (2000 if kind == "회사" else 800):
            raise RuntimeError(f"{kind}가 덜 옴: {len(order)}")
        head = {"날짜": str(d["날"].max().date()), "축": named(ax)}
        top = [c for c in order if kind == "회사" or not etf_twice(got[c]["이름"])][:TOP]
        first[kind] = head | {"종목": {c: got[c] for c in top}}
        names[kind] = [[got[c]["이름"], c] for c in order]
        for i in range(PARTS):
            save(f"{'s' if kind == '회사' else 'e'}{i}", head | {"종목": {c: got[c] for c in order if part(c) == i}})
        print(kind, head["날짜"], len(order), "개", len(d), "줄")
    save("first", first)
    save("names", names)
    return 0


def etf_twice(name):
    import re
    from analyst.ask.etf import TWICE
    return re.search(TWICE, name)


if __name__ == "__main__":
    sys.exit(main())
