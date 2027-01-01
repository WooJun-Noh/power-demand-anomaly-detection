"""한국은행 경제통계(ECOS)와 KOSIS 통계표에서 금리, 품목마다의 물가, 시군구마다의 출생아 수와 생활 지표(어린이집 · 의사 · 자동차 · 빈집 · 1인 가구 등), 이사한 사람 수와 고용률, 미분양, 땅값을 받아 작은 표 아홉으로 낸다. 앞날 예측이 배우는 긴 값(long.json, facts/long.py)도 여기서 받는다. .github/workflows/stats.yml이 부른다.

    python -m facts.stats --old old --out out      폴더 둘. rates.json · prices.json · prices_towns.json · births_town.json · town_stats.json · moves.json · jobs_town.json · unsold.json · land.json · long.json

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
        view = ecos(key, "511Y002", "M", "200807", month, "FMBG/99988", get)  # 소비자동향조사의 금리수준전망. 여섯 달 뒤 금리가 오른다고 보는 집이 많으면 100보다 크다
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
    return {"달": {k: dict(sorted(s.items())) for k, s in (loans | others).items()}, "나라": {k: {"끝": max(s), "바뀐 때": changes(s)} | ({"요즘": now[k]} if k in now else {}) for k, s in nations.items()}, "기준금리": changes(base), "기준금리 본 날": max(base), "시장": market} | ({"전망": dict(sorted(view.items()))} if view else {})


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
    "혼자 사는 집": ("DT_1YL21161", "T001", "T10"), "고령인구": ("DT_1YL20631", "T001", "T10"), "문화시설": ("DT_1YL20931", "T001", "T10"),
    "인구": ("DT_1YL20631", "T002", "T002"),  # 해마다 12월 말의 주민등록 인구. 여러 해 전의 인구는 여기에만 있다(analyst/ask/long_ago.py)
    "경로당": ("DT_1YL20961", "T001", "T10"), "혼인": ("DT_1B8000I", "T40", "T41"), "이혼": ("DT_1B8000I", "T50", "T51"), "사망": ("DT_1B8000I", "T20", "T22"),  # 뒤의 셋은 인구동향조사라 시에 딸린 구도 있다
    "교통사고": ("DT_1YL14001", "T002", ("인구", 1000)), "음주운전 사고": ("DT_1YL14001", "T001", "T10"), "화재": ("DT_1YL21081", "T001", "T10"),  # 자동차 대수로 나눈 표(DT_1YL21051)의 교통사고는 전국이 168,270건으로 경찰청이 내는 수(193,889건)보다 적어 쓰지 않는다
    "사업체": ("DT_1YL20842", "T001", "T10"), "유치원": ("DT_1YL21201", "T10", ("인구", 10000)), "쓰레기": ("DT_1YL21321", "T001", ("T002", 1000)),  # 비율이 (항목, 곱할 수)면 표의 반올림한 값 대신 수를 그 항목으로 나눈다. 「인구」는 위의 표에서 같은 해(없으면 바로 앞 해) 12월 말의 것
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
        at, rows = {}, table(key, tbl, get, objL1="ALL", itmId="ALL", prdSe="Y", newEstPrdCnt=KEEP)
        rate, times = rate if isinstance(rate, tuple) else (rate, 0)
        label = {r["C1"]: r["C1_NM"].strip() for r in rows}
        for r in rows:
            c, n = r["C1"], r["C1_NM"].strip()
            c = c[2:] if c[:2] == "12" and len(c) > 2 else c
            side = SIDES.get(c[:2])
            k = "전국" if c == "00" else side if len(c) == 2 or side == "세종" else f"{side} {n}" if side else None
            if k and tbl == "DT_1B8000I" and len(c) == 5 and c[2] in "01" and c[4] != "0":  # 수원시 장안구처럼 시에 딸린 구
                k = f"{side} {label.get(c[:4] + '0', '')} {n}"
            if k and r["ITM_ID"] in (count, rate):
                at.setdefault(k, {})[r["ITM_ID"], r["PRD_DE"]] = num(r["DT"])
        years = sorted({y for s in at.values() for _, y in s})
        share = lambda s, y: s.get((rate, y)) if name != "자동차" else round(s[count, y] / s[rate, y], 3) if s.get((count, y)) and s.get((rate, y)) else None  # noqa: E731, B023
        if rate == "인구":
            who = out["인구"]
            for k, s in at.items():
                near = dict(zip(who["해"], who["값"].get(k, [[]])[0], strict=False))
                s |= {(rate, y): near.get(y) or near.get(str(int(y) - 1)) for y in years}
        if times:
            share = lambda s, y: round(s[count, y] / s[rate, y] * times, 3) if s.get((count, y)) is not None and s.get((rate, y)) else None  # noqa: E731, B023
        full = {k: [[s.get((count, y)) for y in years], [share(s, y) for y in years]] for k, s in at.items() if s.get((count, years[-1])) is not None}
        parts = [k for k in full if k.count(" ") == 1]
        whole, added = full["전국"][0][-1], sum(full[k][0][-1] for k in parts) + full.get("세종", [[0]])[0][-1]
        if not 220 < len(parts) < 235 or "학급" not in name and abs(added - whole) > whole * .03:  # 혼인과 이혼은 사는 곳이 나라 밖인 것이 1.7%쯤
            raise ValueError(f"{name}: 시군구가 {len(parts)}곳, 더한 값 {added:,} · 전국 {whole:,}")
        out[name] = {"판": seen[tbl], "해": years, "값": full}
    return {"판": sorted({v["판"][0] for v in out.values()}), "값": out}


MOVES, FLOWS, SHOWN = "DT_1B26001_A01", "DT_1B26003_A02", 6  # 시군구별 이동자수(달마다 하순에 지난달 것), 나간 곳과 들어간 곳을 짝지은 표(한 해에 한 번, 1월), 짝지은 곳 가운데 남길 수
AREAS = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종", "41": "경기", "42": "강원", "51": "강원", "43": "충북", "44": "충남", "45": "전북", "52": "전북", "46": "전남", "47": "경북", "48": "경남", "50": "제주"}  # 주민등록의 지역 번호. KOSIS의 다른 표(SIDES)와 다르다


def moves(key, old, get=fetch):
    """{"달": "202611", "해": [2015, …], "값": {곳: {"해": [[들어온 사람], [나간 사람]], "열두 달": [들어온, 나간], "그 앞": [들어온, 나간], "인구": 명, "어디로": [[곳, 명], …], "어디서": …}}}.

    시군구는 그 안에서 옮긴 사람을 빼고, 시도는 시도 안에서 옮긴 사람을 뺀다. 「전국」은 옮긴 사람 모두다. 「어디로」의 시도 이름은 시도끼리 옮긴 수로, 시도마다 열여섯 곳이 다 있다.
    """
    items = "T10+T31+T32+T40+T50"
    newest = table(key, MOVES, get, objL1="00", itmId="T10", prdSe="M", newEstPrdCnt=1)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", ""), "이동 2"]
    if old.get("판") == seen and old.get("값"):
        return old
    last = newest["PRD_DE"]
    spans = [("M", shift(last, -11), last), ("M", shift(last, -23), shift(last, -12)), ("Y", str(int(last[:4]) - KEEP), last[:4])]
    with ThreadPoolExecutor(3) as ex:
        parts = list(ex.map(lambda s: table(key, MOVES, get, objL1="ALL", itmId=items, prdSe=s[0], startPrdDe=s[1], endPrdDe=s[2]), spans))
    name = {}

    def label(c, n):
        side = AREAS.get(c[:2]) or (("광주" if c[2] in "23" else "전남") if c[:2] == "12" and len(c) == 5 else None)  # 전남광주통합특별시(2026년 7월)의 구와 시, 군은 옛 시도 이름으로 잇는다
        return "전국" if c == "00" else side if len(c) == 2 or side == "세종" else f"{side} {n.replace(' ', '')}" if side else None

    def flow(k, s, t):
        """그때 (들어온 사람, 나간 사람). 그때 없던 곳은 표에 0으로 온다."""
        a, b = (("T10",), ("T10",)) if k == "전국" else (("T31", "T40"), ("T32", "T50")) if " " in k else (("T40",), ("T50",))
        a, b = (sum(s.get((i, t)) or 0 for i in x) for x in (a, b))
        return (a, b) if a and b else (None, None)

    sums = []
    for rows in (parts[0] + parts[1], parts[2]):
        at = {}
        for r in rows:
            if (k := label(r["C1"], r["C1_NM"])) and (len(r["C1"]) == 2 or k != "세종"):
                s, i = at.setdefault(k, {}), (r["ITM_ID"], r["PRD_DE"])
                s[i] = s.get(i, 0) + (num(r["DT"]) or 0)  # 번호가 바뀐 곳은 두 줄로 온다
                name[r["C1"]] = k
        sums.append(at)
    monthly, yearly = sums
    years, months = sorted({r["PRD_DE"] for r in parts[2]}), [shift(last, n) for n in range(-23, 1)]
    whole = lambda k, y: any(f"{y}{m:02d}" not in months for m in range(1, 13)) or all(flow(k, monthly.get(k, {}), f"{y}{m:02d}")[0] for m in range(1, 13))  # noqa: E731
    out = {}
    for k, s in yearly.items():
        v = [flow(k, s, y) if whole(k, y) else (None, None) for y in years]  # 그해 가운데 나뉘거나 합쳐진 곳은 몇 달 치뿐이라 뺀다
        if any(a for a, _ in v[-2:]):
            out[k] = {"해": [[a for a, _ in v], [b for _, b in v]]}
    for word, part in (("열두 달", months[12:]), ("그 앞", months[:12])):
        for k, s in monthly.items():
            v = [flow(k, s, t) for t in part]
            if all(x[0] for x in v):
                out.setdefault(k, {})[word] = [sum(x[0] for x in v), sum(x[1] for x in v)]
    for r in table(key, "DT_1YL20631", get, objL1="ALL", itmId="T002", prdSe="Y", newEstPrdCnt=1):
        c, n = r["C1"], r["C1_NM"].strip()
        c = c[2:] if c[:2] == "12" and len(c) > 2 else c
        side = SIDES.get(c[:2])
        k = "전국" if c == "00" else side if len(c) == 2 or side == "세종" else f"{side} {n}"
        if k in out:
            out[k]["인구"] = num(r["DT"])
    live = {r["C1"] for r in parts[2] if r["PRD_DE"] == years[-1] and num(r["DT"])}
    codes = [c for c in sorted(live) if c != "00" and name.get(c) in out]
    chunks = [codes[n:n + 60] for n in range(0, len(codes), 60)]
    with ThreadPoolExecutor(3) as ex:
        pairs = [r for part in ex.map(lambda c: table(key, FLOWS, get, objL1="+".join(c), objL2="ALL", objL3="0", itmId="T70", prdSe="Y", startPrdDe=years[-1], endPrdDe=years[-1]), chunks) for r in part]
    to, come = {}, {}
    for r in pairs:
        a, b, v = name.get(r["C1"]), name.get(r["C2"]), num(r["DT"])
        if not v or not a or not b or a == b or "전국" in (a, b) or (" " in a) != (" " in b) and (" " in b and b.startswith(a + " ") or " " in a and a.startswith(b + " ")):
            continue
        to.setdefault(a, {}).setdefault(" " in b, {})[b] = v
        come.setdefault(b, {}).setdefault(" " in a, {})[a] = v
    best = lambda d, m=SHOWN: [[k, v] for k, v in sorted(d.items(), key=lambda x: -x[1])[:m]]  # noqa: E731
    for k, v in out.items():
        for word, d in (("어디로", to), ("어디서", come)):
            if k in d:
                v[word] = best(d[k].get(True, {})) + (best(d[k].get(False, {}), 16) if " " not in k else [])
    sides, towns_ = [k for k in out if k in AREAS.values() and out[k]["해"][0][-1]], [k for k in out if " " in k and out[k].get("해")]
    a, b = sum(out[k]["해"][0][-1] for k in sides), sum(out[k]["해"][1][-1] for k in sides)
    if len(sides) < 15 or len(sides) == 17 and a != b or not 220 < len(towns_) < 235 or not 5e5 < a < 5e6 or sum("열두 달" in v for v in out.values()) < 230:
        raise ValueError(f"이동: 시도 {len(sides)}곳, 시군구 {len(towns_)}곳, 들어온 사람 {a:,} · 나간 사람 {b:,}")
    each = {r["PRD_DE"]: num(r["DT"]) for r in table(key, MOVES, get, objL1="00", itmId="T10", prdSe="M", startPrdDe=f"{int(years[-1]) - 4}01", endPrdDe=f"{years[-1]}12")}
    full = {y: v for y in sorted({t[:4] for t in each}) if all(v := [each.get(f"{y}{m:02d}") for m in range(1, 13)])}  # 이사가 많은 달은 열두 달이 다 찬 다섯 해로 잰다
    return {"판": seen, "달": last, "해": years, "값": out, "달마다": full}


JOBS_TOWN = "DT_1ES3A03_A01S"  # 시군구/연령별 취업자 및 고용률. 한 해에 두 번(4월과 10월에 물은 것이 8월과 2월에 나온다)


def jobs_town(key, old, get=fetch):
    """{"반": "상반기", "해": […], "값": {"인천 부평구": [[고용률], [취업자, 천 명]]}}. 철에 따라 달라 해마다 같은 반기끼리만 담는다. 인천은 옛 구."""
    newest = table(key, JOBS_TOWN, get, objL1="1101", objL2="000", itmId="T12", prdSe="S", newEstPrdCnt=1)[0]
    seen = [newest["PRD_DE"], newest.get("LST_CHN_DE", ""), "일자리 1"]
    if old.get("판") == seen and old.get("값"):
        return old
    half, at = newest["PRD_DE"][4:], {}
    for r in table(key, JOBS_TOWN, get, objL1="ALL", objL2="000", itmId="T00+T12", prdSe="S", newEstPrdCnt=22):
        side = SIDES.get(r["C1"][:2])
        if side and side != "세종" and r["PRD_DE"][4:] == half:
            at.setdefault(f"{'대구' if '군위' in r['C1_NM'] else side} {r['C1_NM'].split()[-1]}", {})[r["ITM_ID"], r["PRD_DE"][:4]] = num(r["DT"])
    years = sorted({y for s in at.values() for _, y in s})
    out = {k: [[s.get((i, y)) for y in years] for i in ("T12", "T00")] for k, s in at.items() if s.get(("T12", years[-1])) is not None}
    if not 215 < len(out) < 235 or not all(30 < v[0][-1] < 95 for v in out.values()):
        raise ValueError(f"고용률이 있는 시군구가 {len(out)}곳이거나 값이 이상함")
    return {"판": seen, "반": {"01": "상반기", "02": "하반기"}[half], "해": years, "값": out}


SPAN, BUILT = 61, ("동구", "서구", "남구", "북구", "광산구")  # 남길 달 수, 전남광주 가운데 광주의 구
UNSOLD = {  # 국토교통부의 미분양 표 둘(달마다 끝에 지난달 것이 나온다)
    "값": ("DT_MLTM_2082", {"objL1": "ALL", "objL2": "ALL"}),
    "다 지은 것": ("DT_MLTM_5328", {"objL1": "ALL", "objL2": "ALL", "objL3": "13102871088C.0001", "objL4": "13102871088D.0001"}),  # 공공과 민간, 크기를 모두 더한 것
}


def unsold(key, old, get=fetch):
    """{"달": […], "값": {"전국": [달마다 몇 호], "인천": […], "인천 연수구": […]}, "다 지은 것": {…}}. 그때 없던 구는 None. 2026년 7월에 합쳐진 전남광주는 옛 이름(광주 · 전남)으로 나눈다."""
    ask = lambda name, **q: table(key, UNSOLD[name][0], get, org="116", itmId="ALL", prdSe="M", **UNSOLD[name][1], **q)  # noqa: E731
    newest = [ask(k, newEstPrdCnt=1)[0] for k in UNSOLD]
    seen = [newest[0]["PRD_DE"], *(x.get("LST_CHN_DE", "") for x in newest), "미분양 1"]
    if old.get("판") == seen and old.get("값"):
        return old
    last = min(x["PRD_DE"] for x in newest)
    months, done = [shift(last, n) for n in range(1 - SPAN, 1)], {}
    for name in UNSOLD:
        at = {}
        for r in (x for n in range(0, SPAN, 6) for x in ask(name, startPrdDe=months[n], endPrdDe=months[min(n + 5, SPAN - 1)])):  # 한 번에 4만 칸까지만 준다
            side, n, t, v = r["C1_NM"].strip(), r["C2_NM"].strip(), r["PRD_DE"], num(r["DT"])
            whole = n in ("계", "합계")
            if v is None or side == "전국" or side == "세종" and not whole:
                continue
            if whole:
                at.setdefault("전국", {})[t] = at.get("전국", {}).get(t, 0) + v
            if side == "전남광주":
                side = "광주" if n in BUILT else "전남"
                at.setdefault(side, {})[t] = at.get(side, {}).get(t, 0) + (0 if whole else v)
            if not (whole and r["C1_NM"].strip() == "전남광주"):
                at.setdefault(side if whole else f"{side} {n}", {})[t] = v
        out = {k: [s.get(t) for t in months] for k, s in at.items() if s.get(last) is not None}
        small = [k for k in out if " " in k]
        added = sum(out[k][-1] for k in small) + out["세종"][-1]
        if not 220 < len(small) < 240 or len(out) - len(small) != 18 or added != out["전국"][-1]:
            raise ValueError(f"미분양({name}): 시군구 {len(small)}곳, 더한 값 {added:,} · 전국 {out['전국'][-1]:,}")
        done[name] = out
    return {"판": seen, "달": months} | done


LAND = "DT_1YL20881E"  # 지가변동률(한국부동산원). 달마다 하순에 지난달 것이 나온다. 앞 달보다 몇 % 올랐는지라, 이어 곱해 얼마나 올랐는지를 낸다
YEARS_BACK = 10


def land(key, old, get=fetch):
    """{"때": ["201611", …], "값": {"전국": [100, …], "인천": […], "경기 평택시": […], "경기 고양시 덕양구": […]}}. 맨 앞 달을 100으로 둔 땅값. 해마다 12월, 마지막 달과 같은 달, 마지막 열세 달만 담고, 그때 없던 곳은 None."""
    newest = table(key, LAND, get, objL1="10", itmId="ALL", prdSe="M", newEstPrdCnt=1)[0]
    last = newest["PRD_DE"]
    seen = [last, newest.get("LST_CHN_DE", ""), "땅값 1"]
    if old.get("판") == seen and old.get("값"):
        return old
    months = [shift(last, n) for n in range(-12 * YEARS_BACK, 1)]
    spans = [(months[n], months[min(n + 29, len(months) - 1)]) for n in range(0, len(months), 30)]  # 한 번에 4만 칸까지만 준다
    with ThreadPoolExecutor(2) as ex:
        rows = [r for part in ex.map(lambda s: table(key, LAND, get, objL1="ALL", itmId="ALL", prdSe="M", startPrdDe=s[0], endPrdDe=s[1]), spans) for r in part]
    label, at = {r["C1"]: r["C1_NM"].strip() for r in rows}, {}
    for r in rows:
        c, n = r["C1"], r["C1_NM"].strip()
        c = c[2:] if c[:2] == "12" and len(c) > 5 else c
        side, up = AREAS.get(c[:2]), label.get(r["C1"][:-1] + "0", "")
        if c[:2] == "12" and len(c) == 5:  # 전남광주통합특별시(2026년 7월)의 구와 시, 군은 옛 시도 이름으로 잇는다
            side = "광주" if n in BUILT else "전남"
        if c == "10":
            k = "전국"
        elif not side or n.startswith("(구)"):
            continue
        elif len(c) == 2 or side == "세종":
            k = side
        elif up != n and up.endswith("시") and r["C1"][-1] != "0":  # 고양시 덕양구처럼 시에 딸린 구. 부천은 「부천원미구」로 온다
            k = f"{side} {up} {n.removeprefix(up[:-1]) if len(n) > len(up) else n}"
        else:
            k = f"{side} {n}"
        if (v := num(r["DT"])) is not None:
            at.setdefault(k, {})[r["PRD_DE"]] = v
    keep = [n for n, t in enumerate(months) if t[4:] == "12" or t[4:] == last[4:] or n > len(months) - 14]
    out = {}
    for k, s in at.items():
        if s.get(last) is None:
            continue
        level, v = None, []
        for t, nxt in zip(months, [*months[1:], None], strict=True):  # 어느 달의 땅값은 그다음 달의 오름을 알 때부터 적을 수 있다
            if level is not None:
                level = level * (1 + s[t] / 100) if s.get(t) is not None else None
            if level is None and (nxt is None or s.get(nxt) is not None):
                level = 100.0
            v.append(level)
        out[k] = [None if v[n] is None else round(v[n], 3) for n in keep]
    small, side = [k for k in out if k.count(" ") == 1], [k for k in out if " " not in k]
    year = [v[-1] / v[-13] - 1 for v in out.values() if v[-13]]
    if not 220 < len(small) < 240 or len(side) < 17 or "전국" not in out or len(year) < 250 or not all(-.3 < x < .6 for x in year):
        raise ValueError(f"땅값: 시군구 {len(small)}곳, 시도 {len(side)}곳, 한 해 전이 있는 곳 {len(year)}곳")
    return {"판": seen, "때": [months[n] for n in keep], "값": out}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    bank, kosis = (os.environ.get(k, "").strip() for k in ("ECOS_KEY", "KOSIS_KEY"))
    a.out.mkdir(parents=True, exist_ok=True)
    today, bad = now_kst().date(), []
    load = lambda n: json.loads(f.read_text(encoding="utf-8")) if (f := a.old / f"{n}.json").exists() else {}  # noqa: E731
    jobs = {"rates": (bank, lambda old: rates(bank, today)), "prices": (kosis, lambda old: prices(kosis, old)), "prices_towns": (kosis, lambda old: price_towns(kosis, old)), "births_town": (kosis, lambda old: births(kosis, old)), "town_stats": (kosis, lambda old: towns(kosis, old)), "moves": (kosis, lambda old: moves(kosis, old)), "jobs_town": (kosis, lambda old: jobs_town(kosis, old)), "unsold": (kosis, lambda old: unsold(kosis, old)), "land": (kosis, lambda old: land(kosis, old)),
            "long": (bank and kosis, lambda old: long.make(bank, kosis, old, today, ecos, table, num, fetch, PRICES))}
    away = False  # KOSIS에 닿지 않는 기계(표마다 끝까지 기다리면 제한 시간을 넘긴다)
    for name, (key, make) in jobs.items():
        old = load(name)
        if not key or old.get("본 날") == today.isoformat():
            print(name, "건너뜀", "(열쇠 없음)" if not key else "(오늘 이미 봄)", flush=True)
            continue
        if away and name != "rates":
            bad.append(name)
            print(f"::warning::{name}: 앞의 표가 끊겨 건너뜀", flush=True)
            continue
        try:
            new = make(old) | {"본 날": today.isoformat()}
        except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
            bad.append(name)
            away = away or name != "rates" and isinstance(e, OSError)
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
