"""활용신청을 받아 여는 API에서 작은 표를 낸다: 출생 · 혼인 · 이혼 · 사망, 전국 응급의료기관, 환율, 대학마다의 취업률 등. .github/workflows/openapi.yml이 부른다.

    python -m facts.openapi --old old.json --out open.json

인증키(DATA_GO_KR_KEY, 환율은 EXIM_KEY)가 있어야 한다. 한 자료를 못 받으면 지난번 것을 그대로 두고 나머지를 이어서 한다.
대학 자료는 학교마다 한 번씩 불러야 하는데 하루 한도(1,000번)가 있어 며칠에 나눠 받는다. 다 받기 전에는 지난해 것으로 답한다.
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
from datetime import timedelta
from pathlib import Path

import pandas as pd

from analyst.ask.facts import place
from analyst.sources.base import now_kst, service_key
from part5_money.realty_fetch import Refused, http_get, parse, scrub

BASE = "https://apis.data.go.kr/"
KOSIS = BASE + "1240000/IndicatorService/IndIdDetailSearchRequest"
ER = BASE + "B552657/ErmctInfoInqireService/getEgytListInfoInqire"
SCHOOLS = BASE + "B340014/BasicInformationService_2/getUniversityCode"
STUDENT = BASE + "B340014/StudentService/"

# ── 출생 · 혼인 · 이혼 · 사망(국가데이터처, KOSIS 지표) ──

YEARLY = {"합계출산율": 13, "출생아": 161, "혼인": 135, "이혼": 152, "사망": 165, "초혼 남": 138, "초혼 여": 140, "기대수명": 6}
YEARLY_SIDE = {"합계출산율": 160, "출생아": 162, "혼인": 2311, "초혼 남": 139, "초혼 여": 141}
MONTHLY = {"출생아": (1364, 1366), "혼인": (1374, 1376), "이혼": (1378, 1380), "사망": (1368, 1372)}  # 전국, 시도
MONTHS = 36
LONG = ("출생아", "혼인")  # 예측이 배우는 데 쓰려고 처음 값부터 모두 받는 것(part6_ahead). 화면에는 최근 MONTHS달만 낸다
# 「전년동월대비 증감률」 지표(1375 등)는 건수와 똑같은 값이 와서 쓰지 않는다. 늘고 준 것은 건수로 계산한다


def kosis(key, number, many, get=http_get):
    """{곳: {때: 값}}. 최근 many개의 때까지."""
    out, page, seen = {}, 1, 0
    while True:
        d = json.loads(get(KOSIS, {"serviceKey": key, "format": "json", "STAT_JIPYO_ID": number, "RN": 0, "SRV_RN": many, "pageNo": page, "numOfRows": 1000}))["response"]
        if d["header"]["resultCode"] != "00":
            raise Refused(f"지표 {number}: {d['header']}")
        items = d["body"]["items"]["item"]
        for i in items:
            if (v := i["val"].replace(",", "").strip()) and re.fullmatch(r"-?\d+(\.\d+)?", v):
                out.setdefault(i["itmNm"].strip(), {})[i["prdDe"]] = float(v) if "." in v else int(v)
        seen, page = seen + len(items), page + 1
        if seen >= int(d["body"]["totalCount"]) or not items:
            return out


def people(key, get=http_get, long=None):
    """long에 dict를 주면 LONG의 달마다 값을 처음부터 모두 거기에 담는다."""
    one = lambda n, many: kosis(key, n, many, get)  # noqa: E731
    out = {"해": {k: {"전국": one(n, 100)["전국"]} for k, n in YEARLY.items()}, "달": {}}
    for k, n in YEARLY_SIDE.items():
        out["해"][k] |= {s: v for s, v in one(n, 100).items() if s != "전국"}
    for k, (whole, side) in MONTHLY.items():
        many = 1000 if long is not None and k in LONG else MONTHS
        got = {"전국": one(whole, many)["전국"]} | {s: v for s, v in one(side, many).items() if s != "전국"}
        last = max(got["전국"])
        if many > MONTHS:
            long[k] = got
            got = {s: dict(sorted(v.items())[-MONTHS:]) for s, v in got.items()}
        out["달"][k] = {s: v for s, v in got.items() if last in v}  # 합쳐져 없어진 시도는 뺀다
    if not 0.4 < list(out["해"]["합계출산율"]["전국"].values())[-1] < 2 or len(out["달"]["출생아"]) < 16:
        raise ValueError("출산율이나 시도 수가 이상함")
    return out


# ── 전국 응급의료기관(국립중앙의료원) ──

def short(name):
    """앞에 붙은 법인 이름을 뗀 병원 이름. 「(의료법인 한성의료재단)동의병원」은 동의병원이다."""
    return re.sub(r"\s+", " ", re.sub(r"^\(.*\)\s*(?=\S)|^(?:의료법인|재단법인|학교법인|사회복지법인)\s*|\S*의료재단\)?\s*", "", name)).strip().lstrip(") ") or name


def hospitals(key, get=http_get):
    """[이름, 등급, 곳, 구나 시의 이름, 경도, 위도]"""
    items, total = parse(get(ER, {"serviceKey": key, "pageNo": 1, "numOfRows": 2000}))
    out, lost = [], []
    for i in items:
        w, name = i.get("dutyAddr", "").split(), short(i["dutyName"])
        try:
            x, y = float(i["wgs84Lon"]), float(i["wgs84Lat"])
        except (KeyError, ValueError):
            x = y = 0
        if not (124 < x < 132 and 33 < y < 39) or len(w) < 2:
            lost.append(i["dutyName"])
            continue
        at = place(" ".join(w[:2]))
        out.append([name, i["dutyEmclsName"], at, "세종시" if at.startswith("세종") else w[1], round(x, 4), round(y, 4)])
    if len(items) < total or len(out) < 400 or len(lost) > 5:
        raise ValueError(f"{total}곳 중 {len(out)}곳만 읽음, 자리를 모르는 곳 {lost[:5]}")
    if lost:
        print("::warning::자리를 몰라 뺀 응급실", lost)
    return {"날": now_kst().date().isoformat(), "곳": sorted(out)}


# ── 대학 ──

RATES = {"취업률": "getNoticeGraduateEmploymentRate", "충원율": "getNoticeFreshmanDrafteesRate", "경쟁률": "getComparisonInsideFixedNumberFreshmanCompetitionRate", "중도탈락률": "getNoticeStudentsWastageRate"}


def rate(key, kind, year, school, get=http_get):
    """취업률 · 충원율 · 중도탈락률은 [비율, 분모, 분자], 경쟁률은 [비율]. 자료가 없는 학교는 빈 목록."""
    items, _ = parse(get(STUDENT + RATES[kind], {"serviceKey": key, "svyYr": year, "schlId": school, "pageNo": 1, "numOfRows": 10}))
    if not items:
        return []
    num = lambda k: float(v) if re.fullmatch(r"-?\d+(\.\d+)?", v := items[0].get(k, "").replace(",", "")) else None  # noqa: E731
    if kind == "경쟁률":
        return [num("indctVal1")] if num("indctVal1") is not None else []
    # 취업률: 졸업자 · 취업자 · 취업 대상자 · 비율
    v = [num("indctVal4"), num("indctVal3" if kind == "취업률" else "indctVal1"), num("indctVal2")]
    if None in v or not v[1]:
        return []
    if abs(v[2] / v[1] * 100 - v[0]) > 1:
        raise ValueError(f"{kind} {school}: 비율 {v[0]}이 {v[2]}/{v[1]}와 다름")
    return [v[0], int(v[1]), int(v[2])]


def colleges(key, old, get=http_get, workers=6, until=None):
    """받다 만 해가 있으면 이어서 받는다. (표, 못 받은 까닭). 표는 {"해", "학교": {번호: [이름, 전문대/대학, 지역, 국립/사립, 본교 따위]}, "값": {취업률: {번호: …}}, "덜": True}"""
    this = now_kst().year
    now = old.get("해") if old.get("덜") else None
    if now is None:
        for year in range(this, this - 3, -1):
            items, _ = parse(get(SCHOOLS, {"serviceKey": key, "svyYr": year, "pageNo": 1, "numOfRows": 1000}))
            seen = [i for i in items if i["schlDivCd"] in ("01", "02") and i["clgcpDivNm"] == "본교" and i["schlKndNm"] == "대학교"][:5]
            if seen and any(rate(key, "취업률", year, i["schlId"], get) for i in seen):  # 학교 목록만 먼저 열리는 해가 있다
                break
        else:
            raise ValueError("대학 목록이 없음")
        if old.get("해") == year:
            return old, ""
        rows = {i["schlId"]: [i["schlKrnNm"], i["schlDivNm"], i["znNm"], i["estbDivNm"], i["clgcpDivNm"], i["schlKndNm"]] for i in items if i["schlDivCd"] in ("01", "02")}
        old = {"해": year, "학교": rows, "값": {}, "덜": True}
    out, why, bad = old, "", []
    for kind in RATES:
        have = out["값"].setdefault(kind, {})
        want = [s for s in out["학교"] if s not in have]

        def one(s):
            nonlocal why
            if why or (until and time.monotonic() > until):
                return
            try:
                have[s] = rate(key, kind, out["해"], s, get)
            except Refused as e:  # 하루 한도. 다음 실행이 이어서 받는다
                why = str(e)
            except Exception as e:  # noqa: BLE001
                bad.append(f"{kind} {s}: {e}")

        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(one, want))
        print(f"{kind}: {len(have)}/{len(out['학교'])}곳, 값이 있는 곳 {sum(map(bool, have.values()))}", flush=True)
        if why:
            break
    if all(len(out["값"].get(k, {})) == len(out["학교"]) for k in RATES):
        out.pop("덜", None)
    return out, why or "; ".join(bad[:3])


# ── 환율(한국수출입은행) ──

EXIM = "https://oapi.koreaexim.go.kr/site/program/financial/exchangeJSON"
COINS = {"USD": "달러", "JPY(100)": "엔", "EUR": "유로", "CNH": "위안"}
SINCE, RECENT = "2019-01", 31


def coin_get(key, day, tries=7):
    """수출입은행 서버는 셋에 하나꼴로 연결이 되지 않는다. 되는 것은 1초 안팎이라 짧게 기다리고 여러 번 한다."""
    url = EXIM + "?" + urllib.parse.urlencode({"authkey": key, "searchdate": day.replace("-", ""), "data": "AP01"})
    for n in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=7) as r:
                return r.read().decode("utf-8")
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(1)


def won_day(key, day, get=coin_get):
    """그날의 매매기준율 {달러: 값, …}. 쉬는 날은 빈 사전."""
    got = json.loads(get(key, day))
    if any(i.get("result") != 1 for i in got):
        raise Refused(f"환율 결과 코드 {[i.get('result') for i in got][:1]}")
    return {COINS[i["cur_unit"]]: float(i["deal_bas_r"].replace(",", "")) for i in got if i["cur_unit"] in COINS}


def won(key, got, today, get=coin_get, rest=.3):
    """달마다 마지막 날의 값과 최근 며칠의 값을 got에 채운다. 급한 것(최근 열흘, 가까운 달)부터 받는다.

    끊기면 거기까지 받고, 다음 실행이 이어서 받는다. 받은 날은 다시 받지 않는다.
    """
    days, months = got.setdefault("날", {}), got.setdefault("달", {})

    def ask(d):
        time.sleep(rest)
        return won_day(key, d.isoformat(), get) if d.weekday() < 5 else {}

    def recent(first, last):
        for n in range(first, last):
            d = today - timedelta(days=n)
            if (d.isoformat() not in days or n == 0) and d.weekday() < 5 and (v := ask(d)):
                days[d.isoformat()] = v

    def month(m):
        for n in range(12):  # 설 연휴처럼 길게 쉬어도 그달 안에서 찾는다
            if v := ask(m.end_time.date() - timedelta(days=n)):
                months[str(m)] = v
                return
        raise ValueError(f"{m} 환율이 없음")

    why = ""
    try:
        recent(0, 11)
        want = [m for m in reversed(pd.period_range(SINCE, pd.Period(today, "M") - 1, freq="M")) if str(m) not in months]
        for m in want[:12]:
            month(m)
        recent(11, RECENT)
        for m in want[12:]:
            month(m)
    except OSError as e:
        why = type(e).__name__
    for k in [k for k in days if k < (today - timedelta(days=RECENT)).isoformat()]:
        del days[k]
    if not days or not 700 < days[max(days)]["달러"] < 2500 or max(days) < (today - timedelta(days=7)).isoformat():
        raise ValueError(f"최근 환율이 없거나 이상함 {why}")
    return why


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--long", type=Path, help="출생과 혼인의 처음부터의 달마다 값을 낼 파일")
    p.add_argument("--minutes", type=float, default=40, help="대학 자료를 받는 데 쓸 시간")
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    out, failed = json.loads(a.old.read_text(encoding="utf-8")) if a.old and a.old.exists() else {}, 0

    def step(name, make):
        nonlocal failed
        try:
            out[name] = make()
            print(name, "받음", flush=True)
        except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
            failed = 1
            print(scrub(f"::warning::{name}: {type(e).__name__} {e}"[:400], key), flush=True)

    long = {}
    step("인구동향", lambda: people(key, long=long if a.long else None))
    if set(LONG) <= set(long):
        a.long.write_text(json.dumps(long, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print({k: (min(v["전국"]), max(v["전국"]), len(v)) for k, v in long.items()})
    step("응급실", lambda: hospitals(key))

    def school():
        until = time.monotonic() + a.minutes * 60
        got, why = colleges(key, json.loads(json.dumps(out.get("대학 받는 중") or out.get("대학") or {})), until=until)
        if why:
            print(scrub(f"대학은 다음 실행이 이어서 받음: {why}"[:300], key))
        if got.get("덜") and out.get("대학"):  # 새해 것을 받는 동안에는 지난해 것으로 답한다
            out["대학 받는 중"] = got
            return out["대학"]
        out.pop("대학 받는 중", None)
        return got

    step("대학", school)
    if coin := os.environ.get("EXIM_KEY", "").strip():
        got = json.loads(json.dumps(out.get("환율") or {}))
        try:
            why = won(coin, got, now_kst().date())
            out["환율"] = got
            print(f"환율 받음: {max(got['날'])}까지, 달 {len(got['달'])}개", f"(다음에 이어서: {why})" if why else "", flush=True)
        except Exception as e:  # noqa: BLE001
            failed = 1
            print(f"::warning::환율: {type(e).__name__} {e}".replace(coin, "***")[:400], flush=True)
    if not failed:  # 워크플로의 다음 차례가 이것을 보고 건너뛴다
        out["본 날"] = now_kst().date().isoformat()
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print({k: len(json.dumps(v, ensure_ascii=False)) for k, v in out.items()})
    return failed


if __name__ == "__main__":
    sys.exit(main())
