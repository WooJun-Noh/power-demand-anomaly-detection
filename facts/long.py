"""앞날 예측(part6_ahead/lines.py)이 배우는 긴 달마다의 값: 품목 물가(1985년부터), 환율(1994년부터), 수출과 수입(2000년부터), 주민등록 인구(2011년부터). facts/stats.py가 부른다.

화면과 답은 읽지 않는다. {"판": [물가의 마지막 달, 바뀐 날], "물가": {품목: [첫 달, [값, …]]}, "환율": …, "무역": …, "인구": …}. 빈 달은 None.
"""

from concurrent.futures import ThreadPoolExecutor

from analyst.finds.lines import GOODS

COINS = {"달러": "0000001", "엔": "0000002", "유로": "0000003", "위안": "0000053"}  # 731Y001 매매기준율. 위안은 직거래가 생긴 2016년부터
TRADE = {"수출": "T002", "수입": "T004"}  # 901Y118, 천 달러
PEOPLE = "DT_1B040A3"  # 행정구역별 주민등록 인구(달마다)
WHOLE = ("총지수", "농축수산물")


def row(s):
    """{「202611」: 값} → [첫 달, 빈 달은 None으로 채운 값들]."""
    months = sorted(s)
    n = lambda t: int(t[:4]) * 12 + int(t[4:6]) - 1  # noqa: E731
    out = [None] * (n(months[-1]) - n(months[0]) + 1)
    for t in months:
        out[n(t) - n(months[0])] = s[t]
    return [months[0], out]


def month_ends(s):
    """날마다의 값 → 달마다의 마지막 값."""
    return {t[:6]: s[t] for t in sorted(s)}


def goods(table, key, get, tbl, last, num):
    spans = [(y, min(y + 4, int(last[:4]))) for y in range(1985, int(last[:4]) + 1, 5)]  # 한 번에 4만 칸까지만 준다
    ask = lambda s: table(key, tbl, get, objL1="T10", itmId="T", objL2="ALL", prdSe="M", startPrdDe=f"{s[0]}01", endPrdDe=f"{s[1]}12")  # noqa: E731
    at = {}
    with ThreadPoolExecutor(2) as ex:
        for part in ex.map(ask, spans):
            for r in part:
                k = r["C2_NM"].strip()
                if (k in GOODS or k in WHOLE) and (v := num(r["DT"])) is not None:
                    at.setdefault(k, {})[r["PRD_DE"]] = v
    if len(at) < len(GOODS) * .8 or "총지수" not in at or max(at["총지수"]) != last:
        raise ValueError(f"긴 물가의 품목이 {len(at)}개뿐이거나 새 달이 없음")
    return {k: row(s) for k, s in at.items()}


def people(table, key, get, num):
    """전국과 시도의 주민등록 인구. 이름은 표에 적힌 것 그대로다."""
    codes = {r["C1"]: r["C1_NM"].strip() for r in table(key, PEOPLE, get, objL1="ALL", itmId="T20", prdSe="M", newEstPrdCnt=1) if len(r["C1"]) == 2}
    if not 15 <= len(codes) <= 20:
        raise ValueError(f"인구의 시도가 {len(codes)}곳")
    out = {}
    for c, name in codes.items():
        s = {r["PRD_DE"]: v for r in table(key, PEOPLE, get, objL1=c, itmId="T20", prdSe="M", startPrdDe="201101", endPrdDe="209912") if (v := num(r["DT"])) is not None}
        if s:
            out[name] = row(s)
    return out


def make(bank, kosis, old, today, ecos, table, num, get, tbl):
    newest = table(kosis, tbl, get, objL1="T10", objL2="0", itmId="T", prdSe="M", newEstPrdCnt=1)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", "")]
    prices = old["물가"] if old.get("판") == seen and old.get("물가") else goods(table, kosis, get, tbl, newest["PRD_DE"], num)
    now = today.strftime("%Y%m%d")
    coins = {k: row(month_ends(ecos(bank, "731Y001", "D", "19940401", now, c, get))) for k, c in COINS.items()}
    trade = {k: row({t: round(v / 1e5, 1) for t, v in ecos(bank, "901Y118", "M", "200001", now[:6], c, get).items()}) for k, c in TRADE.items()}  # 억 달러
    return {"판": seen, "물가": prices, "환율": coins, "무역": trade, "인구": people(table, kosis, get, num)}
