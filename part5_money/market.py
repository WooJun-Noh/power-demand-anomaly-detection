"""코스피 · 코스닥이 지금 어디쯤인지 정리하고, 사고팔기 규칙을 국내 지수로도 시험한다.

    python part5_money/market.py --out market.json

자료: 금융위원회 지수시세정보(한국거래소, 2020년부터). 영업일 하루 뒤 오후 1시 이후에 올라온다.
이용 조건이 「출처 표시 · 제3자 권리 포함」이라 날마다의 원자료는 저장소에 쌓지 않고, 실행할 때마다 받아 정리한 값만 낸다.
오를지 내릴지를 말하지 않는다. 지금 값과 지난 값만 낸다.
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.sources.base import fetch_all_pages, find_key, http_get_json, service_key  # noqa: E402

URL = "https://apis.data.go.kr/1160100/GetMarketIndexInfoService_V3/getStockMarketIndex_V3"
NAMES = ("코스피", "코스닥", "코스피 200")
SOURCE = "금융위원회 지수시세정보(한국거래소), 공공데이터포털"


def fetch(name, key, get=http_get_json):
    """날짜 → 종가."""
    pages = fetch_all_pages(URL, {"serviceKey": key, "resultType": "json", "idxNm": name, "beginBasDt": "20200101"},
                            rows=1000, get=get)
    rows = {}
    for p in pages:
        items = find_key(p, "item") or []
        for it in items if isinstance(items, list) else [items]:
            if it.get("idxNm") == name:
                rows[pd.to_datetime(it["basDt"])] = float(str(it["clpr"]).replace(",", ""))
    return pd.Series(rows, dtype=float).sort_index()


def state(s):
    last, now = s.index[-1], s.iloc[-1]

    def since(**kw):
        old = s[:last - pd.DateOffset(**kw)]
        return round(float(now / old.iloc[-1] - 1) * 100, 1) if len(old) else None
    year = s[last - pd.DateOffset(years=1):]
    prev = s[:f"{last.year - 1}"]
    return {"날": str(last.date()), "종가": round(float(now), 2), "하루(%)": round(float(now / s.iloc[-2] - 1) * 100, 2),
            "1달(%)": since(months=1), "3달(%)": since(months=3), "1년(%)": since(years=1), "3년(%)": since(years=3),
            "올해(%)": round(float(now / prev.iloc[-1] - 1) * 100, 1) if len(prev) else None,
            "1년 최고": round(float(year.max()), 2), "최고에서(%)": round(float(now / year.max() - 1) * 100, 1),
            "1년 최고 날": str(year.idxmax().date()), "1년 최저": round(float(year.min()), 2), "1년 최저 날": str(year.idxmin().date()),
            "처음": str(s.index[0].date()), "통틀어 최고": [str(s.idxmax().date()), round(float(s.max()), 2)], "통틀어 최저": [str(s.idxmin().date()), round(float(s.min()), 2)],
            "하루 흔들림(%)": round(float(s.pct_change().iloc[-60:].std()) * 100, 2),
            "달마다": {str(k): round(float(v), 2) for k, v in s.groupby(s.index.to_period("M")).last().items()},
            "날마다": {str(t.date()): round(float(v), 2) for t, v in s.iloc[-150:].items()}}  # 하루 소식(analyst/finds/news.py)이 읽는다


def weeks(s):
    """마지막 거래일이 든 주와 그 앞 주에 얼마나 움직였나. 앞 주의 마지막 종가와 견준다."""
    end = s.groupby(s.index.to_period("W-SUN")).last()
    if len(end) < 3:
        return {}
    pct = lambda n: round(float(end.iloc[n] / end.iloc[n - 1] - 1) * 100, 1)  # noqa: E731
    return {"주(%)": pct(-1), "앞 주(%)": pct(-2), "주 시작": str(end.index[-1].start_time.date())}


def moves(s):
    """하루에 가장 많이 오른 날과 내린 날. [날, 변화(%), 그날 종가]."""
    r = s.pct_change().dropna()
    one = lambda t: [str(t.date()), round(float(r[t]) * 100, 2), round(float(s[t]), 2)]  # noqa: E731
    years = {str(y): {"가장 오른 날": one(g.idxmax()), "가장 내린 날": one(g.idxmin()), "오른 날수": int((g > 0).sum()), "내린 날수": int((g < 0).sum())} for y, g in r.groupby(r.index.year)}
    return {"가장 오른 날": one(r.idxmax()), "가장 내린 날": one(r.idxmin()), "해마다": years}


def rules(s, cost=0.0025, cash=0.025):
    """미국 자료에 쓴 것과 같은 규칙을 달 끝 종가에 댄다. 배당은 이 지수에 없어 모두에게서 빠져 있다."""
    from part5_money.stock_rules import annual, run, signals
    m = s.groupby(s.index.to_period("M")).last()
    m = m[:-1] if s.index[-1].day < 25 else m  # 덜 끝난 달은 뺀다
    r = m.pct_change()
    begin = 13  # 열두 달 흐름이 처음 나오는 달 다음부터
    out = {"처음": str(m.index[begin]), "끝": str(m.index[-1])}
    for name, h in {"사서 들고 있기": pd.Series(True, m.index), **signals(m)}.items():
        # 달 끝 종가라서 다음 달부터 바로 옮길 수 있다(달 평균인 미국 자료와 다름)
        h = h.astype(float).shift(1).fillna(0) > 0
        w, n = run(r[begin:], h[begin:], [cash / 12] * len(r[begin:]), cost)
        out[name] = {"한 해(%)": round(annual(w, len(r[begin:])) * 100, 1), "옮긴 횟수": n}
    return out


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    out = {"만든 때": datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="minutes"), "출처": SOURCE, "지수": {}}
    for name in NAMES:
        s = fetch(name, key)
        if len(s) < 2:
            raise RuntimeError(f"{name}: {len(s)}줄만 옴")
        out["지수"][name] = {**state(s), **weeks(s), **moves(s), "규칙": rules(s)}
        print(name, len(s), {k: v for k, v in out["지수"][name].items() if k != "달마다"})
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
