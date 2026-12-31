"""상장회사마다 주가가 얼마나 오르내렸는지 정리한다.

    python part5_money/stocks.py --out stocks.json

자료: 금융위원회 주식시세정보(한국거래소). 영업일 하루 뒤 오후 1시 이후에 올라온다. 지수(market.py)와 같은 까닭으로 날마다의 원자료는
쌓지 않고, 지금 값과 바뀐 폭만 낸다. 배당은 들어 있지 않다.
주식을 쪼개거나 합치거나 많이 새로 찍으면 값의 뜻이 바뀐다. 수정주가가 없으므로 그런 종목은 바뀐 폭을 비운다.
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import fetch_all_pages, find_key, http_get_json, service_key  # noqa: E402

URL = "https://apis.data.go.kr/1160100/GetStockSecuritiesInfoService_V3/getStockPriceInfo_V3"
SOURCE = "금융위원회 주식시세정보(한국거래소), 공공데이터포털"
AGO = {"1달": {"months": 1}, "3달": {"months": 3}, "1년": {"years": 1}, "3년": {"years": 3}}
POWER = ("한국전력", "지역난방공사")  # 전력수요와 나란히 볼 회사. 발전 공기업 여섯 곳은 상장하지 않았고 모두 한국전력의 자회사다
SAME = (.95, 1.05)  # 주식 수가 이 안에서만 바뀌었을 때 값을 비교한다


def rows(key, get, **ask):
    out = []
    for p in fetch_all_pages(URL, {"serviceKey": key, "resultType": "json", **ask}, rows=1000, get=get):
        items = find_key(p, "item") or []
        out += items if isinstance(items, list) else [items]
    return out


def one(name, key, get=http_get_json, since="20200101"):
    """한 종목의 날마다 (종가, 주식 수)."""
    r = [x for x in rows(key, get, itmsNm=name, beginBasDt=since) if x["itmsNm"] == name]
    return pd.DataFrame({"값": [float(x["clpr"]) for x in r], "수": [float(x["lstgStCnt"]) for x in r]}, index=pd.to_datetime([x["basDt"] for x in r])).sort_index()


def day(when, key, get=http_get_json):
    """그날 거래된 모든 종목. 종목 코드 → 줄."""
    return {x["srtnCd"]: x for x in rows(key, get, basDt=f"{when:%Y%m%d}")}


def change(now, old):
    """바뀐 폭(%). 그때 없던 종목이거나 주식 수가 크게 바뀌었으면 None."""
    if not old or not float(old["clpr"]) or not SAME[0] <= float(now["lstgStCnt"]) / float(old["lstgStCnt"]) <= SAME[1]:
        return None
    return round((float(now["clpr"]) / float(old["clpr"]) - 1) * 100, 1)


TOP = 200  # 1년의 최고 · 최저를 낼 회사 수(시가총액이 큰 순서). 회사마다 요청을 한 번 더 쓴다


def year_range(d):
    """한 해의 날마다 값 → [최고 종가, 그날, 최저 종가, 그날]. 그사이 주식 수가 크게 바뀌었으면 None."""
    if len(d) < 200 or not ((d["수"] / d["수"].iloc[-1]).between(*SAME)).all():
        return None
    hi, lo = d["값"].idxmax(), d["값"].idxmin()
    return [int(d["값"][hi]), str(hi.date()), int(d["값"][lo]), str(lo.date())]


def week_ends(days):
    """(지난주의 마지막 거래일, 그 앞 주의 마지막 거래일). 마지막 거래일이 든 주를 이번 주로 본다."""
    monday = days[-1] - pd.Timedelta(days=days[-1].weekday())
    return days[days < monday][-1], days[days < monday - pd.Timedelta(days=7)][-1]


def weekly(now, one_, two):
    """종목마다 [이번 주 변화, 지난주 변화](%)."""
    return {x["itmsNm"]: [change(x, one_.get(c)), change(one_[c], two.get(c)) if c in one_ else None] for c, x in now.items()}


def monthly(d):
    """달마다 바뀐 폭(%). 주식 수가 크게 바뀐 달과 덜 끝난 마지막 달은 뺀다."""
    m = d.groupby(d.index.to_period("M")).last()
    m = m[:-1] if d.index[-1].day < 25 else m
    r = (m["값"].pct_change() * 100).where((m["수"] / m["수"].shift()).between(*SAME)).dropna()
    return {str(k): round(float(v), 2) for k, v in r.items()}


def build(key, get=http_get_json):
    days = one("삼성전자", key, get).index
    last = days[-1]
    at = {k: days[days <= last - pd.DateOffset(**ago)][-1] for k, ago in AGO.items()}
    now, old = day(last, key, get), {k: day(t, key, get) for k, t in at.items()}
    if len(now) < 2000 or any(len(v) < 1500 for v in old.values()):
        raise RuntimeError(f"종목이 덜 옴: {len(now)}, {[len(v) for v in old.values()]}")
    # 이름: [시장, 종가, 시가총액(억 원), 1달, 3달, 1년, 3년]
    out = {x["itmsNm"]: [x["mrktCtg"], int(x["clpr"]), round(float(x["mrktTotAmt"]) / 1e8)] + [change(x, old[k].get(c)) for k in AGO]
           for c, x in sorted(now.items(), key=lambda v: -float(v[1]["mrktTotAmt"]))}
    (a, b), more = week_ends(days), {}
    try:  # 덤으로 내는 값이라, 못 받아도 나머지는 낸다
        more["주"] = {"시작": str((last - pd.Timedelta(days=last.weekday())).date()), "지난주 끝": str(a.date()), "그 앞 주 끝": str(b.date()), "변화": weekly(now, day(a, key, get), day(b, key, get))}
        prev = day(days[-2], key, get)
        more["하루"] = {"앞 거래일": str(days[-2].date()), "변화": {x["itmsNm"]: r for c, x in now.items() if (r := change(x, prev.get(c))) is not None}}
        since = last - pd.DateOffset(years=1)
        more["1년"] = {n: r for n in list(out)[:TOP] if (r := year_range(one(n, key, get, f"{since:%Y%m%d}")))}
    except Exception as e:  # noqa: BLE001
        print(f"한 주 변화나 1년 최고를 다 내지 못함: {type(e).__name__} {str(e)[:100]}", file=sys.stderr)
    return {**more, "날": str(last.date()), "비교한 날": {k: str(t.date()) for k, t in at.items()}, "출처": SOURCE, "종목": out,
            "발전": {n: monthly(one(n, key, get)) for n in POWER}}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    out = {"만든 때": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes")} | build(key)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(out["날"], out["비교한 날"], len(out["종목"]), {k: len(v) for k, v in out["발전"].items()}, "1년", len(out.get("1년", {})), "주", len(out.get("주", {}).get("변화", {})), list(out["종목"].items())[:3], a.out.stat().st_size)
    return 0


if __name__ == "__main__":
    sys.exit(main())
