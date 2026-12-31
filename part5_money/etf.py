"""국내에 상장된 ETF마다 얼마나 오르내렸는지와, 그 자료에 함께 실린 미국 지수의 값을 정리한다.

    python part5_money/etf.py --out out      # out/etf.json, out/us.json

자료: 금융위원회 증권상품시세정보(한국거래소). 영업일 하루 뒤 오후 1시 이후에 올라온다. 지수(market.py)처럼 날마다의 원자료는 쌓지 않고, 세 해 치를 받아 바뀐 폭만 낸다.

값의 변화는 둘로 낸다.
- 값: 날마다의 종가. 쪼개거나 합친 날(기준가격이 앞 종가와 크게 다른 날)은 그 비율로 이어 붙인다.
- 분배금까지: 날마다의 등락률(종가 ÷ 기준가격)을 이어 곱한다. 거래소는 분배금을 나눠 준 날(분배락) 기준가격을 그만큼 낮추므로, 받은 분배금으로 같은 ETF를 다시 산 셈이 된다.

미국 지수: ETF마다 따라가는 지수(기초지수)의 종가가 함께 온다. 어느 날의 줄에 든 값은 같은 날짜의 미국 종가다. 다만 가장 최근 줄은 미국 장이 끝나기 전에 만들어져 앞날 값이 그대로 들어 있으므로 뺀다.
한국 증시가 쉰 날의 미국 종가는 이 자료에 없다. 오를지 내릴지를 말하지 않는다.
"""

import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import fetch_all_pages, find_key, http_get_json, service_key  # noqa: E402
from part5_money.market import moves, state, weeks  # noqa: E402

URL = "https://apis.data.go.kr/1160100/GetSecuritiesProductInfoService_V3/getETFPriceInfo_V3"
SOURCE = "금융위원회 증권상품시세정보(한국거래소), 공공데이터포털"
ROWS = 5000  # 한 번에 받을 줄 수. 세 해 치가 75만 줄쯤이다
SPLIT = (.8, 1.25)  # 기준가격이 앞 종가의 이 밖이면 쪼개거나 합친 것으로 본다. 분배금은 많아야 몇 퍼센트다
AGO = {"1달": {"months": 1}, "3달": {"months": 3}, "1년": {"years": 1}, "3년": {"years": 3}}
LONG = 60  # 달마다의 값을 함께 낼 ETF 수(순자산이 큰 차례)
# 지수 → (그 지수를 그대로 따라가는 ETF의 코드, 자료에 적힌 지수 이름, 원화로 사는 ETF, 환율의 영향을 없앤 ETF)
US = {"나스닥 100": ("133690", "NASDAQ 100", "133690", "449190"), "S&P 500": ("360750", "S&P 500", "360750", "449180"),
      "다우": ("245340", "Dow Jones Industrial Average", None, None), "필라델피아 반도체": ("381180", "PHLX Semiconductor Sector Index", None, None)}


def rows(key, get=http_get_json, **ask):
    out = []
    for p in fetch_all_pages(URL, {"serviceKey": key, "resultType": "json", **ask}, rows=ROWS, get=get):
        items = find_key(p, "item") or []
        out += items if isinstance(items, list) else [items]
    return out


def number(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def table(raw):
    """받은 줄 → 날과 코드로 찾는 표."""
    d = pd.DataFrame([{"날": x["basDt"], "코드": x["srtnCd"], "이름": x["itmsNm"].strip(), "종가": number(x["clpr"]), "대비": number(x["vs"]), "순자산": number(x.get("nPptTotAmt")),
                       "거래": number(x.get("trPrc")), "지수": (x.get("bssIdxIdxNm") or "").strip()} for x in raw])
    d["날"] = pd.to_datetime(d["날"])
    return d.dropna(subset=["종가", "대비"]).drop_duplicates(["날", "코드"]).sort_values(["코드", "날"])


def history(key, get=http_get_json, since=None, workers=5, wait=20):
    """since부터 오늘까지 모든 ETF의 날마다. 두 달씩 나눠 다섯 갈래로 받는다(열 갈래로 받으면 포털이 끊는다). endBasDt의 날은 들지 않는다."""
    now = pd.Timestamp.now(tz="Asia/Seoul").tz_localize(None).normalize() + pd.Timedelta(days=1)
    cut = [*pd.date_range(since, now, freq="60D"), now]

    def part(ab, tries=4):
        for n in range(tries):
            try:
                return rows(key, get, beginBasDt=f"{ab[0]:%Y%m%d}", endBasDt=f"{ab[1]:%Y%m%d}")
            except RuntimeError as err:
                if n == tries - 1:
                    raise
                print(f"다시 받음 {ab[0]:%Y-%m-%d}: {err}", flush=True)
                time.sleep(wait * (n + 1))

    with ThreadPoolExecutor(workers) as ex:
        got = list(ex.map(part, [(a, b) for a, b in zip(cut, cut[1:]) if a < b]))
    return table([x for part in got for x in part])


def joined(d):
    """한 ETF의 날마다 → (쪼갠 것을 이어 붙인 값, 분배금까지 넣은 값). 마지막 날은 둘 다 그날 종가다."""
    base = d["종가"] - d["대비"]
    step = base / d["종가"].shift()
    split = step.where(~step.between(*SPLIT), 1).fillna(1)
    after = lambda s: s[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)  # 그날 뒤에 일어난 일만 곱한다  # noqa: E731
    return d["종가"] * after(split), d["종가"].iloc[-1] * (1 / after(d["종가"] / base.where(base > 0, d["종가"])))


def paid(d, since):
    """since 뒤에 나눠 준 분배금(한 주에 몇 원)과 횟수. 분배락 날 기준가격이 낮아진 만큼이라, 호가 단위(많아야 5원)만큼 실제와 다를 수 있다."""
    old = d["종가"].shift()
    cut = (old - (d["종가"] - d["대비"]))[(d.index > since)]
    cut = cut[(cut > 0) & (cut / old < 1 - SPLIT[0])]
    return [round(float(cut.sum())), len(cut)]


def back(s, day):
    """day의 값. 그날 거래가 없었으면 앞 열흘 안의 마지막 값, 그것도 없으면 None."""
    s = s[(s.index <= day) & (s.index > day - pd.Timedelta(days=10))]
    return float(s.iloc[-1]) if len(s) else None


def change(s, day, digits=1):
    old = back(s, day)
    return round((float(s.iloc[-1]) / old - 1) * 100, digits) if old else None


COLUMNS = ["코드", "종가", "순자산", "거래", "하루", "주", "1달", "3달", "올해", "1년", "3년", "분배 1년", "분배 3년", "지수", "1년 최고", "1년 최저", "분배금", "분배 횟수"]


def one(d, days, at):
    """한 ETF의 값들(COLUMNS의 차례)."""
    d, last = d.set_index("날"), days[-1]
    if d.index[-1] != last:
        return None  # 없어진 ETF
    price, whole = joined(d)
    x = d.iloc[-1]
    year = price[price.index > at["1년"]]
    ends = [[round(float(year[t])), str(t.date())] for t in (year.idxmax(), year.idxmin())] if price.index[0] <= at["1년"] else [None, None]
    amount = lambda v: None if v is None or pd.isna(v) else round(v / 1e8)  # noqa: E731
    return [x["코드"], round(x["종가"]), amount(x["순자산"]), amount(x["거래"]), change(price, days[-2], 2), change(price, at["주"]), *(change(price, at[k]) for k in ("1달", "3달", "올해", "1년", "3년")),
            *(change(whole, at[k]) for k in ("1년", "3년")), x["지수"], *ends, *(paid(d, at["1년"]) if ends[0] else [None, None])]


def build(d):
    days = pd.DatetimeIndex(sorted(d["날"].unique()))
    last = days[-1]
    if (d["날"] == last).sum() < 800:
        raise RuntimeError(f"ETF가 덜 옴: {last.date()}에 {(d['날'] == last).sum()}개")
    before = lambda t: days[days <= t][-1]  # noqa: E731
    at = {k: before(last - pd.DateOffset(**v)) for k, v in AGO.items()} | {"주": days[days < last - pd.Timedelta(days=last.weekday())][-1], "올해": before(pd.Timestamp(last.year - 1, 12, 31))}
    out, old, whole = {}, {}, {}
    for _, g in d.groupby("코드", sort=False):
        if v := one(g, days, at):
            name = g["이름"].iloc[-1]
            out[name], whole[name] = v, g
            old |= {n: name for n in g["이름"].unique() if n != name}
    out = dict(sorted(out.items(), key=lambda r: -(r[1][2] or 0)))
    months = [str(m) for m in pd.period_range(at["3년"], last, freq="M")]
    line = {}
    for name in list(out)[:LONG]:
        s = joined(whole[name].set_index("날"))[0]
        m = s.groupby(s.index.to_period("M")).last()
        line[name] = [None if pd.isna(v) else round(float(v)) for v in m.reindex(pd.PeriodIndex(months, freq="M"))]
    return {"날": str(last.date()), "비교한 날": {k: str(t.date()) for k, t in at.items()}, "출처": SOURCE, "칸": COLUMNS, "종목": out,
            "옛 이름": {k: v for k, v in old.items() if k not in out}, "달": months, "흐름": line}


def index(raw, name):
    """한 ETF의 줄들 → 그 지수의 날마다 종가. 미국이 쉰 날과 아직 끝나지 않은 날은 앞 값이 그대로 들어 있어 뺀다."""
    s = pd.Series({pd.Timestamp(x["basDt"]): number(x["bssIdxClpr"]) for x in raw if (x.get("bssIdxIdxNm") or "").strip() == name}, dtype=float).sort_index()
    s = s[s > 0].dropna()
    return s[s != s.shift()]


def america(key, get=http_get_json):
    out = {}
    for name, (code, said, *_) in US.items():
        s = index(rows(key, get, srtnCd=code, beginBasDt="20200101"), said)
        if len(s) < 250:
            raise RuntimeError(f"{name}: 지수가 {len(s)}줄뿐")
        out[name] = {**state(s), **weeks(s), **moves(s), "앞날": str(s.index[-2].date())}
    return {"날": max(x["날"] for x in out.values()), "출처": SOURCE, "지수": out}


def with_won(us, etf):
    """같은 지수를 환율까지 넣어 따라가는 ETF와, 환율의 영향을 없앤 ETF의 한 해를 지수 옆에 붙인다. 둘 다 있을 때만."""
    n, by_code = COLUMNS.index("1년"), {v[0]: k for k, v in etf["종목"].items()}
    for name, (_, _, *two) in US.items():
        side = {k: [by_code[c], etf["종목"][by_code[c]][n]] for k, c in zip(("원화", "환헤지"), two) if c in by_code}
        if len(side) == 2 and all(v[1] is not None for v in side.values()):
            us["지수"][name]["ETF"] = side
    return us | {"ETF 날": etf["날"]}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    made = {"만든 때": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes")}
    a.out.mkdir(parents=True, exist_ok=True)
    save = lambda name, v: (a.out / name).write_text(json.dumps(made | v, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")  # noqa: E731
    us = america(key)
    save("us.json", us)  # ETF를 다 받지 못해도 지수는 남는다
    d = history(key, since=pd.Timestamp.now().normalize() - pd.DateOffset(years=3, days=20))
    etf = build(d)
    save("etf.json", etf)
    print(etf["날"], etf["비교한 날"], len(d), "줄", len(etf["종목"]), "개", list(etf["종목"].items())[:3])
    us = with_won(us, etf)
    save("us.json", us)
    print({k: {n: v[n] for n in ("날", "종가", "하루(%)", "1년(%)", "처음")} | {"ETF": v.get("ETF")} for k, v in us["지수"].items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
