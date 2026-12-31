"""한국은행 경제통계(ECOS)와 KOSIS 통계표에서 금리, 품목마다의 물가, 시군구마다의 출생아 수와 생활 지표(어린이집 · 의사 · 자동차 · 빈집 등)를 받아 작은 표 다섯으로 낸다. 앞날 예측이 배우는 긴 값(long.json, facts/long.py)도 여기서 받는다. .github/workflows/stats.yml이 부른다.

    python -m facts.stats --old old --out out      폴더 둘. rates.json · prices.json · prices_towns.json · births_town.json · town_stats.json · long.json

열쇠는 ECOS_KEY와 KOSIS_KEY. 하나가 없거나 못 받으면 그 표만 지난번 것을 그대로 둔다.
KOSIS 지표 서비스(facts/figures.py)와는 다른 곳이고 열쇠도 따로다. 품목과 시군구는 그쪽에 없다.
물가와 출생은 새 달이나 새 해가 올라왔을 때만 다시 받는다(큰 표라 한 번에 십여 초씩 걸린다).
이용 조건: 둘 다 출처를 밝히면 자유롭게 쓸 수 있고 상업적 이용도 된다(KOSIS 공유서비스 약관 7 · 8조, 한국은행 저작권 정책, 2026-12-30 확인).
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from analyst.sources.base import now_kst
from facts import long
from part5_money.realty_fetch import scrub

ECOS = "https://ecos.bok.or.kr/api/StatisticSearch"
KOSIS = "https://kosis.kr/openapi/Param/statisticsParameterData.do"


def fetch(url, tries=4, wait=25):
    """두 서버 모두 가끔 연결이 되지 않는다. 짧게 기다리고 다시 한다."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=wait) as r:
                return json.loads(r.read().decode("utf-8"))
        except (OSError, ValueError):
            if n == tries - 1:
                raise
            time.sleep(2 * n + 1)


# ── 금리(한국은행) ──

LOAN, SAVE = "121Y006", "121Y002"  # 은행
RATES = {  # 이름: (통계표, 항목). 모두 그달에 새로 빌려주거나 받은 것의 평균(신규취급액 기준)
    "대출": (LOAN, "BECBLA01"), "가계대출": (LOAN, "BECBLA03"), "주택담보대출": (LOAN, "BECBLA0302"), "고정형 주택담보대출": (LOAN, "BECBLA030201"), "변동형 주택담보대출": (LOAN, "BECBLA030202"),
    "전세자금대출": (LOAN, "BECBLA03041"), "신용대출": (LOAN, "BECBLA03051"), "보증대출": (LOAN, "BECBLA0304"), "집단대출": (LOAN, "BECBLA03052"), "예적금담보대출": (LOAN, "BECBLA0303"), "소액대출": (LOAN, "BECBLA0301"),
    "기업대출": (LOAN, "BECBLA02"), "대기업대출": (LOAN, "BECBLA0201"), "중소기업대출": (LOAN, "BECBLA0202"),
    "예금": (SAVE, "BEABAA2"), "정기예금": (SAVE, "BEABAA2118"), "적금": (SAVE, "BEABAA212"),
}
LOAN2, SAVE2, POLICY = "121Y007", "121Y004", "902Y006"  # 은행이 아닌 곳의 대출과 예금, 나라마다의 정책금리
OTHERS = {  # 은행이 아닌 곳. 대출은 그달에 새로 빌려준 것, 예금은 1년짜리의 평균. 상호금융은 농협 · 수협 같은 조합
    "저축은행 정기예금": (SAVE2, "BEBBBE01"), "저축은행 가계대출": (LOAN2, "BEDBMC04"), "저축은행 주택담보대출": (LOAN2, "BEDBMC41"), "저축은행 신용대출": (LOAN2, "BEDBMC44"),
    "새마을금고 정기예탁금": (SAVE2, "BEBBA000"), "새마을금고 대출": (LOAN2, "BEDBMH00"), "신협 정기예탁금": (SAVE2, "BEBBBG01"), "신협 대출": (LOAN2, "BEDBME01"),
    "상호금융 정기예탁금": (SAVE2, "BEBBBI01"), "상호금융 가계대출": (LOAN2, "BEDBMG20"),
}
NATIONS = {"KR": "한국", "US": "미국", "JP": "일본", "CN": "중국", "XM": "유로 지역", "GB": "영국", "CA": "캐나다", "AU": "호주", "NZ": "뉴질랜드", "CH": "스위스", "SE": "스웨덴", "NO": "노르웨이", "DK": "덴마크", "IS": "아이슬란드", "IN": "인도", "ID": "인도네시아",
           "BR": "브라질", "MX": "멕시코", "CL": "칠레", "ZA": "남아프리카공화국", "TR": "튀르키예", "RU": "러시아", "PL": "폴란드", "CZ": "체코", "HU": "헝가리", "IL": "이스라엘"}
MARKET = {"국고채 3년": "010200000", "국고채 10년": "010210000", "CD 91일": "010502000", "회사채": "010300000"}
DAYS = 400  # 날마다의 시장 금리는 이만큼만 남기고, 그 앞은 달의 마지막 값


def ecos(key, table, cycle, first, last, item, get=fetch):
    """{때: 값}. 자료가 없으면 빈 사전."""
    out, start = {}, 1
    while True:
        d = get(f"{ECOS}/{key}/json/kr/{start}/{start + 9999}/{table}/{cycle}/{first}/{last}/{item}")
        if "StatisticSearch" not in d:
            code = d.get("RESULT", {}).get("CODE", "")
            if code == "INFO-200":  # 해당하는 자료가 없음
                return out
            raise ValueError(f"{table} {item}: {d.get('RESULT')}")
        rows = d["StatisticSearch"]["row"]
        out |= {r["TIME"]: float(r["DATA_VALUE"]) for r in rows if r["DATA_VALUE"] not in (None, "", "-")}
        start += len(rows)
        if not rows or start > d["StatisticSearch"]["list_total_count"]:
            return out


def changes(s):
    """날마다(또는 달마다)의 값에서 바뀐 때만 [[때, 값], …]."""
    out = []
    for t in sorted(s):
        if not out or out[-1][1] != s[t]:
            out.append(["-".join(x for x in (t[:4], t[4:6], t[6:]) if x), s[t]])
    return out


FED = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/60.json"
ECB = "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.KR.DFR.LEV?lastNObservations=90&format=jsondata"


def lately(get=fetch):
    """한국은행의 표는 지난달까지라, 미국과 유로 지역은 중앙은행이 날마다 내는 값으로 그 뒤를 잇는다. {나라: {"날": 본 날, "값": 값, "바뀐 날": 그 값이 된 날(보이지 않으면 "")}}. 못 받으면 뺀다."""
    out = {}
    try:  # 연준은 0.25%p 폭의 범위로 정한다. 윗값
        out["미국"] = {r["effectiveDate"]: float(r["targetRateTo"]) for r in get(FED)["refRates"] if r.get("targetRateTo") is not None}
    except (OSError, ValueError, KeyError, TypeError) as e:
        print("미국의 요즘 금리를 못 받음", type(e).__name__, flush=True)
    try:
        d = get(ECB)
        days = [x["id"] for x in d["structure"]["dimensions"]["observation"][0]["values"]]
        s = next(iter(d["dataSets"][0]["series"].values()))["observations"]
        out["유로 지역"] = {days[int(n)]: float(v[0]) for n, v in s.items()}
    except (OSError, ValueError, KeyError, TypeError, IndexError, StopIteration) as e:
        print("유로 지역의 요즘 금리를 못 받음", type(e).__name__, flush=True)
    done = {}
    for k, s in out.items():
        if s and 0 <= s[max(s)] < 20:
            c = changes({t.replace("-", ""): v for t, v in s.items()})
            done[k] = {"날": max(s), "값": c[-1][1], "바뀐 날": c[-1][0] if len(c) > 1 else ""}
    return done


def rates(key, today, get=fetch):
    now, month = today.strftime("%Y%m%d"), today.strftime("%Y%m")
    with ThreadPoolExecutor(3) as ex:
        loans = ex.map(lambda k: (k, ecos(key, RATES[k][0], "M", "199601", month, RATES[k][1], get)), RATES)
        daily = ex.map(lambda k: (k, ecos(key, "817Y002", "D", "19950101", now, MARKET[k], get)), MARKET)
        others = ex.map(lambda k: (k, ecos(key, OTHERS[k][0], "M", "199601", month, OTHERS[k][1], get)), OTHERS)
        nations = ex.map(lambda k: (NATIONS[k], ecos(key, POLICY, "M", "200001", month, k, get)), NATIONS)
        base = ecos(key, "722Y001", "D", "19990501", now, "0101000", get)
        loans, daily = dict(loans), dict(daily)
        others, nations = ({k: s for k, s in x if s} for x in (others, nations))  # 없어진 것이 있어도 나머지는 낸다
    if missing := [k for k, s in (loans | daily).items() if not s]:
        raise ValueError(f"값이 없는 금리 {missing}")
    market = {}
    for k, s in daily.items():
        ts = sorted(s)
        market[k] = {"날": {f"{t[:4]}-{t[4:6]}-{t[6:]}": s[t] for t in ts[-DAYS:]}, "달": {t[:6]: s[t] for t in ts}}
    last = max(loans["주택담보대출"])
    if not 0 < base[max(base)] < 10 or not 1 < loans["주택담보대출"][last] < 15 or last != max(loans["정기예금"]):
        raise ValueError("금리가 이상함")
    now = lately(get)
    return {"달": {k: dict(sorted(s.items())) for k, s in (loans | others).items()}, "나라": {k: {"끝": max(s), "바뀐 때": changes(s)} | ({"요즘": now[k]} if k in now else {}) for k, s in nations.items()}, "기준금리": changes(base), "기준금리 본 날": max(base), "시장": market}


# ── KOSIS 통계표 ──

def table(key, tbl, get=fetch, org="101", **q):
    d = get(KOSIS + "?" + urllib.parse.urlencode({"method": "getList", "apiKey": key, "orgId": org, "tblId": tbl, "format": "json", "jsonVD": "Y"} | q))
    if not isinstance(d, list):
        raise ValueError(f"{tbl}: {str(d)[:200]}")
    return d


def num(v):
    return (int(x) if (x := float(v)) == int(x) else x) if re.fullmatch(r"-?\d+(\.\d+)?", v := str(v).replace(",", "").strip()) else None


PRICES = "DT_1M25112"  # 품목별 소비자물가지수(2025=100). 기준 해가 바뀌면 표 번호도 바뀐다(다음은 2030년 기준, 2031년 12월쯤)
MONTHS, FIRST_YEAR = 121, 1985


def shift(ym, n):
    y, m = divmod(int(ym[:4]) * 12 + int(ym[4:]) - 1 + n, 12)
    return f"{y}{m + 1:02d}"


def prices(key, old, get=fetch):
    """{"달": […], "해": […], "값": {품목: [묶음, 달마다, 해마다]}}. 새로 올라온 것이 없으면 old를 그대로 돌려준다."""
    same = {"objL1": "T10", "itmId": "T"}
    newest = table(key, PRICES, get, objL2="0", prdSe="M", newEstPrdCnt=1, **same)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", "")]
    if old.get("판") == seen and old.get("값"):
        return old
    last = newest["PRD_DE"]
    months = [shift(last, n) for n in range(1 - MONTHS, 1)]
    spans = [(months[i], months[min(i + 60, MONTHS) - 1]) for i in range(0, MONTHS, 60)]  # 한 번에 4만 칸까지만 준다
    with ThreadPoolExecutor(2) as ex:
        got = list(ex.map(lambda s: table(key, PRICES, get, objL2="ALL", prdSe="M", startPrdDe=s[0], endPrdDe=s[1], **same), spans))
        whole = table(key, PRICES, get, objL2="ALL", prdSe="Y", startPrdDe=FIRST_YEAR, endPrdDe=last[:4], **same)
    at, name = {}, {}
    for r in [r for part in got for r in part] + whole:
        name[r["C2"]] = r["C2_NM"].strip()
        at.setdefault(r["C2"], {})[r["PRD_DE"]] = num(r["DT"])
    years = [str(y) for y in range(FIRST_YEAR, int(last[:4]) + 1) if str(y) in at["0"]]
    out = {}
    for c, s in at.items():
        n = name[c]
        if n in out:  # 「전기·수도·가스」 「집세」는 큰 묶음과 작은 묶음의 이름과 값이 같다
            continue
        out[n] = [c, [s.get(t) for t in months], [s.get(y) for y in years]]
    if len(out) < 400 or any(k not in out for k in ("총지수", "라면", "쌀", "전기료")) or out["총지수"][1].count(None):
        raise ValueError(f"물가 품목이 {len(out)}개뿐이거나 빠진 달이 있음")
    return {"판": seen, "달": months, "해": years, "값": out}


TOWNS = {"T11": "서울", "T12": "부산", "T13": "대구", "T14": "인천", "T15": "광주", "T16": "대전", "T17": "울산", "T18": "세종", "T21": "경기", "T31": "강원", "T41": "충북", "T51": "충남", "T61": "전북", "T71": "전남", "T81": "경북", "T90": "경남", "T96": "제주"}
AGO = (12, 60, 120)


def price_towns(key, old, get=fetch):
    """시도마다 {"달": […], "총지수": {시도: [달마다]}, "값": {품목: [[시도마다 1년 전보다 %], [5년], [10년]]}}. 순서는 「시도」와 같다."""
    newest = table(key, PRICES, get, objL1="T11", objL2="0", itmId="T", prdSe="M", newEstPrdCnt=1)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", "")]
    if old.get("판") == seen and old.get("값"):
        return old
    last = newest["PRD_DE"]
    ask = lambda item, a, b: table(key, PRICES, get, objL1="ALL", objL2=item, itmId="T", prdSe="M", startPrdDe=a, endPrdDe=b)  # noqa: E731
    with ThreadPoolExecutor(2) as ex:
        parts = list(ex.map(lambda n: ask("ALL", shift(last, -n), shift(last, -n)), (0, *AGO)))
        whole = ask("0", shift(last, 1 - MONTHS), last)
    at = [{(r["C2_NM"].strip(), TOWNS[r["C1"]]): num(r["DT"]) for r in p if r["C1"] in TOWNS} for p in parts]
    names, sides = list(dict.fromkeys(k for k, _ in at[0])), list(TOWNS.values())
    rise = lambda k, w, n: round((a / b - 1) * 100, 1) if (a := at[0].get((k, w))) and (b := at[n].get((k, w))) else None  # noqa: E731
    total = {TOWNS[c]: {} for c in TOWNS}
    for r in whole:
        if r["C1"] in TOWNS:
            total[TOWNS[r["C1"]]][r["PRD_DE"]] = num(r["DT"])
    months = [shift(last, n) for n in range(1 - MONTHS, 1)]
    out = {k: [[rise(k, w, n) for w in sides] for n in (1, 2, 3)] for k in names}
    out = {k: v for k, v in out.items() if any(x is not None for y in v for x in y)}
    if len(out) < 400 or any(k not in out for k in ("총지수", "라면", "쌀")) or any(t not in s for s in total.values() for t in months):
        raise ValueError(f"시도 물가 품목이 {len(out)}개뿐이거나 빠진 달이 있음")
    return {"판": seen, "시도": sides, "달": months, "총지수": {w: [s[t] for t in months] for w, s in total.items()}, "값": out}


SHAPE = "딸린 구까지"  # 담는 모양을 바꾸면 이 말도 바꿀 것. 새 값이 없어도 다시 받는다
BIRTHS = "DT_1B81A23"  # 시군구/출생아수, 합계출산율(해마다 8월에 지난해 확정 값이 나온다)
SIDES = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전", "26": "울산", "29": "세종", "31": "경기", "32": "강원", "33": "충북", "34": "충남", "35": "전북", "36": "전남", "37": "경북", "38": "경남", "39": "제주"}


def births(key, old, get=fetch):
    """{"해": […], "값": {"인천 연수구": [[출생아 수], [합계출산율]], "서울": …, "전국": …}}. 시에 딸린 구는 「경기 수원시 장안구」."""
    newest = table(key, BIRTHS, get, objL1="00", itmId="T1", prdSe="Y", newEstPrdCnt=1)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", ""), SHAPE]
    if old.get("판") == seen and old.get("값"):
        return old
    last = int(newest["PRD_DE"])
    with ThreadPoolExecutor(2) as ex:
        rows = [r for part in ex.map(lambda s: table(key, BIRTHS, get, objL1="ALL", itmId="ALL", prdSe="Y", startPrdDe=s[0], endPrdDe=s[1]), ((2000, 2012), (2013, last))) for r in part]
    years, at = [str(y) for y in range(2000, last + 1)], {}
    name = {r["C1"]: r["C1_NM"].strip() for r in rows}
    for r in rows:
        c, n = r["C1"], r["C1_NM"].strip()
        side = SIDES.get(c[:2])
        if c == "00":
            k = "전국"
        elif len(c) == 2 and side:
            k = side
        elif not side or side == "세종" or "변동전" in n:
            continue
        elif c[2] in "01" and c[4] != "0":  # 수원시 장안구처럼 시에 딸린 구(끝자리가 0이 아니다)
            k = f"{side} {name.get(c[:4] + '0', '')} {n}"
        else:
            k = f"{side} {n}"
        at.setdefault(k, {})[r["ITM_ID"], r["PRD_DE"]] = num(r["DT"])
    out = {k: [[s.get((i, y)) for y in years] for i in ("T1", "T2")] for k, s in at.items() if s.get(("T1", years[-1])) is not None}
    towns = [k for k in out if k.count(" ") == 1]
    whole = out["전국"][0][-1]
    parts = sum(out[k][0][-1] for k in towns) + out["세종"][0][-1]
    if not 220 < len(towns) < 235 or sum(" " not in k for k in out) != 18 or abs(parts - whole) > whole * .002:
        raise ValueError(f"시군구가 {len(towns)}곳, 더한 값 {parts:,} · 전국 {whole:,}")
    return {"판": seen, "해": years, "값": out}


LIFE = {  # 이름: (표, 센 것, 비율). 「e-지방지표」의 시군구 표들. 앞의 것은 수, 뒤의 것은 사람이나 집에 견준 값
    "어린이집": ("DT_1YL20951", "T001", "T10"), "의사": ("DT_1YL20981", "T001", "T10"), "병상": ("DT_1YL20971", "T001", "T10"),
    "자동차": ("DT_1YL20731", "T001", "T002"), "외국인": ("DT_1YL21271", "T001", "T10"), "빈집": ("DT_1YL202005", "T20", "T10"), "오래된 집": ("DT_1YL202004", "T20", "T10"),
    "초등 학급": ("DT_1YL15001", "T003", "T003"), "중등 학급": ("DT_1YL15001", "T004", "T004"),
}
KEEP, WAY = 11, "시군구 지표 1"  # 남길 햇수, 담는 모양의 이름(바꾸면 다시 받는다)


def towns(key, old, get=fetch):
    """{"값": {"빈집": {"판": […], "해": […], "값": {"인천 연수구": [[수], [비율]], "서울": …, "전국": …}}}}. 새 해가 올라온 표만 다시 받는다.

    광주와 전남은 표에서 「12」(전남광주) 아래에 옛 번호를 붙여 적는다. 옛 이름(광주 · 전남)으로 담는다. 자동차의 비율은 표의 소수 한 자리로는 거칠어 대수와 인구로 셈한다.
    """
    out, seen = {}, {}
    for name, (tbl, count, rate) in LIFE.items():
        if tbl not in seen:
            new = table(key, tbl, get, objL1="00", itmId="ALL", prdSe="Y", newEstPrdCnt=1)[0]
            seen[tbl] = [new["PRD_DE"], new.get("LST_CHN_DE", ""), WAY]
        was = old.get("값", {}).get(name, {})
        if was.get("판") == seen[tbl]:
            out[name] = was
            continue
        at = {}
        for r in table(key, tbl, get, objL1="ALL", itmId="ALL", prdSe="Y", newEstPrdCnt=KEEP):
            c, n = r["C1"], r["C1_NM"].strip()
            c = c[2:] if c[:2] == "12" and len(c) > 2 else c
            side = SIDES.get(c[:2])
            k = "전국" if c == "00" else side if len(c) == 2 or side == "세종" else f"{side} {n}" if side else None
            if k and r["ITM_ID"] in (count, rate):
                at.setdefault(k, {})[r["ITM_ID"], r["PRD_DE"]] = num(r["DT"])
        years = sorted({y for s in at.values() for _, y in s})
        share = lambda s, y: s.get((rate, y)) if name != "자동차" else round(s[count, y] / s[rate, y], 3) if s.get((count, y)) and s.get((rate, y)) else None  # noqa: E731, B023
        full = {k: [[s.get((count, y)) for y in years], [share(s, y) for y in years]] for k, s in at.items() if s.get((count, years[-1])) is not None}
        parts = [k for k in full if k.count(" ") == 1]
        whole, added = full["전국"][0][-1], sum(full[k][0][-1] for k in parts) + full.get("세종", [[0]])[0][-1]
        if not 220 < len(parts) < 235 or "학급" not in name and abs(added - whole) > whole * .02:
            raise ValueError(f"{name}: 시군구가 {len(parts)}곳, 더한 값 {added:,} · 전국 {whole:,}")
        out[name] = {"판": seen[tbl], "해": years, "값": full}
    return {"판": sorted({v["판"][0] for v in out.values()}), "값": out}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    bank, kosis = (os.environ.get(k, "").strip() for k in ("ECOS_KEY", "KOSIS_KEY"))
    a.out.mkdir(parents=True, exist_ok=True)
    today, bad = now_kst().date(), []
    load = lambda n: json.loads(f.read_text(encoding="utf-8")) if (f := a.old / f"{n}.json").exists() else {}  # noqa: E731
    jobs = {"rates": (bank, lambda old: rates(bank, today)), "prices": (kosis, lambda old: prices(kosis, old)), "prices_towns": (kosis, lambda old: price_towns(kosis, old)), "births_town": (kosis, lambda old: births(kosis, old)), "town_stats": (kosis, lambda old: towns(kosis, old)),
            "long": (bank and kosis, lambda old: long.make(bank, kosis, old, today, ecos, table, num, fetch, PRICES))}
    for name, (key, make) in jobs.items():
        old = load(name)
        if not key or old.get("본 날") == today.isoformat():
            print(name, "건너뜀", "(열쇠 없음)" if not key else "(오늘 이미 봄)", flush=True)
            continue
        try:
            new = make(old) | {"본 날": today.isoformat()}
        except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
            bad.append(name)
            text = f"::warning::{name}: {type(e).__name__} {e}"[:400]
            for k in filter(None, (bank, kosis)):
                text = scrub(text, k)
            print(text, flush=True)
            continue
        f = a.out / f"{name}.json"
        f.write_text(json.dumps(new, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(name, f"{f.stat().st_size:,}바이트", new.get("판", ""), flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
