"""날마다 바뀌는 살림 자료 셋을 data 브랜치에 낸다: 장바구니 가격(ask/basket.json), 금값(ask/gold.json), 청약 일정(ask/apply.json). .github/workflows/daily.yml이 부른다.

    python -m facts.daily --old old --out new

한국농수산식품유통공사(농산물과 생선의 소매가격), 축산물품질평가원(고기와 달걀의 소비자가격), 금융위원회(한국거래소 금시장), 한국부동산원 청약홈의 자료이고, 모두 우준이 활용신청했다(2026-12-30).
하나를 못 받으면 지난번 것을 그대로 두고 나머지를 이어서 한다.
"""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from analyst.ask.facts import place
from analyst.sources.base import now_kst, service_key
from part5_money.realty_fetch import http_get, parse, scrub

FRESH = 12  # 이 날수 안에 조사한 것만 지금 가격으로 낸다. 철이 지난 품목은 몇 달 전 값이 그대로 온다
KEPT = 400  # 날마다의 값을 쌓아 둘 날수


def whole(v):
    v = re.sub(r"[,\s]", "", str(v if v is not None else ""))
    return round(float(v)) if re.fullmatch(r"\d+(\.\d+)?", v) and float(v) > 0 else None


def iso(t):
    t = re.sub(r"\D", "", str(t or ""))
    return f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) >= 8 else ""


# ── 농산물과 생선(한국농수산식품유통공사) ──

BASKET = "https://apis.data.go.kr/B552845/recent/price"


def greens(key, today, get=http_get):
    """[[품목, 품종, 등급, 단위, 조사한 날, 지금, 하루 전, 한 주 전, 한 달 전, 한 해 전]]. 소매가격만."""
    d = json.loads(get(BASKET, {"serviceKey": key, "pageNo": 1, "numOfRows": 1000, "returnType": "json"}))["response"]
    items, total = d["body"]["items"]["item"], int(d["body"]["totalCount"])
    if len(items) < total:
        raise ValueError(f"{total}줄 중 {len(items)}줄만 옴")
    out = []
    for i in items:
        day, now = iso(i["exmn_ymd"]), whole(i["exmn_dd_prc"])
        if i["se_nm"] == "소매" and now and day >= (today - timedelta(days=FRESH)).isoformat():
            size = i["unit_sz"].strip()
            out.append([i["item_nm"].strip(), i["vrty_nm"].strip(), i["grd_nm"].strip(), size + i["unit"].strip(), day, now, *(whole(i[f"{k}_bfr_prc"]) for k in ("dd1", "ww1", "mm1", "yy1"))])
    if len(out) < 40:
        raise ValueError(f"소매가격이 {len(out)}줄뿐")
    return sorted(out)


# ── 고기와 달걀(축산물품질평가원) ──

MEAT = "http://data.ekape.or.kr/openapi-data/service/user/grade/consumerPriceDaily"
CUTS = [("4301", ("21", "22", "36", "40", "50")), ("4304", ("25", "27", "28", "68")), ("4401", ("31", "37")), ("4402", ("27",)), ("9901", ("",)), ("9903", ("",)), ("9908", ("01",))]
SIDES = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]


def cut(key, kind, item, day, get=http_get):
    """그날 한 품목의 {(축종, 품목, 등급): [단위, 평균, 최소, 최대, [시도 열일곱]]}. 조사가 없는 날은 빈 사전."""
    ask = {"serviceKey": key, "standYmd": f"{day:%Y%m%d}", "judgeKind": kind} | ({"itemCd": item} if item else {})
    out = {}
    for i in parse(get(MEAT, ask))[0]:
        if iso(i.get("standYmd")) == day.isoformat() and (v := whole(i.get("ntslPrc"))):  # 「평년」 줄은 뺀다
            out[i.get("judgeKindNm", "").strip(), i.get("itemNm", "").strip(), i.get("grdNm", "").strip()] = [re.sub(r"^원\s*/\s*", "", i.get("unit", "").strip()), v, whole(i.get("minPrc")), whole(i.get("maxPrc")), [whole(i.get(f"regionPrc{n}")) for n in range(1, 18)]]
    return out


def meats(key, today, get=http_get):
    """[[축종, 품목, 등급, 단위, 조사한 날, 지금, 한 주 전, 한 달 전, 한 해 전, 최소, 최대, [시도 열일곱]]]."""
    def near(kind, item, day, tries):
        for n in range(tries):
            if got := cut(key, kind, item, day - timedelta(days=n), get):
                return day - timedelta(days=n), got
        return None, {}

    def one(x):
        day, now = near(*x, today, FRESH)
        if not now:
            return []
        back = [near(*x, day - timedelta(days=n), 5)[1] for n in (7, 30, 365)]
        return [[*k, v[0], day.isoformat(), v[1], *(b[k][1] if k in b else None for b in back), *v[2:]] for k, v in now.items()]
    with ThreadPoolExecutor(4) as ex:
        out = [r for rows in ex.map(one, [(k, i) for k, items in CUTS for i in items]) for r in rows]
    if len(out) < 8:
        raise ValueError(f"고기와 달걀이 {len(out)}줄뿐")
    if not any("계란" in r[0] or "란" in r[2] for r in out):
        print("::warning::달걀 가격이 오지 않음")
    return sorted(out)


def basket(key, old, today, get=http_get):
    """두 곳의 가격과, 날마다 쌓은 값. 한쪽을 못 받으면 그쪽은 지난번 것을 둔다."""
    out, why = {"쌓은 값": old.get("쌓은 값", {})}, []
    for name, make in (("농산물", greens), ("축산물", meats)):
        try:
            out[name] = make(key, today, get)
        except Exception as e:  # noqa: BLE001
            why.append(f"{name} {type(e).__name__} {e}")
            if name in old:
                out[name] = old[name]
    if len(out) == 1:
        raise ValueError("; ".join(why))
    since = (today - timedelta(days=KEPT)).isoformat()
    for name in ("농산물", "축산물"):
        for r in out.get(name, []):
            days = out["쌓은 값"].setdefault("|".join(r[:3]), {})
            days[r[4]] = r[5]
            for d in [d for d in days if d < since]:
                del days[d]
    return out, why


# ── 금 ──

GOLD = "https://apis.data.go.kr/1160100/GetGeneralProductInfoService_V3/getGoldPriceInfo_V3"


def gold(key, today, get=http_get):
    """한국거래소 금시장의 1kg 금 1그램 값(원). {"날": {최근 400일}, "달": {달마다 마지막 날}, "하루": {고가, 저가, 어제보다}}"""
    rows, page = [], 1
    while True:
        b = json.loads(get(GOLD, {"serviceKey": key, "pageNo": page, "numOfRows": 1000, "resultType": "json"}))["response"]["body"]
        rows += b["items"]["item"]
        if len(rows) >= int(b["totalCount"]) or not b["items"]["item"]:
            break
        page += 1
    big = {iso(r["basDt"]): r for r in rows if r["srtnCd"] == "04020000"}  # 1kg짜리. 거래가 가장 많다
    days = {d: whole(r["clpr"]) for d, r in sorted(big.items()) if whole(r["clpr"])}
    last = max(days)
    if len(days) < 1000 or not 30_000 < days[last] < 1_000_000 or last < (today - timedelta(days=12)).isoformat():
        raise ValueError(f"금값이 이상함: {len(days)}일, 마지막 {last}")
    return {"날": {d: v for d, v in days.items() if d >= (today - timedelta(days=KEPT)).isoformat()}, "달": {d[:7]: v for d, v in days.items()}, "하루": {"가장 높게": whole(big[last]["hipr"]), "가장 낮게": whole(big[last]["lopr"])},
            "최고": [max(days, key=days.get), max(days.values())]}


# ── 청약(한국부동산원 청약홈) ──

HOME = "https://api.odcloud.kr/api/ApplyhomeInfoDetailSvc/v1/"
KINDS = {"아파트": "APTLttot", "남은 집": "RemndrLttot", "임의공급": "OPTLttot", "오피스텔 등": "UrbtyOfctlLttot", "민간임대": "PblPvtRentLttot"}
PAST, NOTICE = 21, 150  # 발표가 난 지 이만큼 지난 것은 뺀다. 공고가 난 지 이만큼 안의 것만 본다


def odcloud(key, path, get, **cond):
    out, page = [], 1
    while True:
        d = json.loads(get(HOME + path, {"serviceKey": key, "page": page, "perPage": 500} | cond))
        out += d["data"]
        if len(out) >= d["matchCount"] or not d["data"]:
            return out
        page += 1


def sizes(rows):
    """주택형마다 [이름, 전용면적, 집 수, 가장 비싼 값(만원, 임대는 보증금)]."""
    out = []
    for r in rows:
        kind = str(r.get("HOUSE_TY") or r.get("TP") or "").strip()
        area = re.match(r"0*(\d+(?:\.\d+)?)", str(r.get("EXCLUSE_AR") or kind))
        n = (whole(r.get("SUPLY_HSHLDCO")) or 0) + (whole(r.get("SPSPLY_HSHLDCO")) or 0 if r.get("HOUSE_TY") else 0)
        out.append([re.sub(r"^0+|(?<=\d)\.\d+", "", kind), round(float(area[1]), 1) if area else None, n, whole(r.get("LTTOT_TOP_AMOUNT") or r.get("SUPLY_AMOUNT"))])
    return out


def home(kind, r):
    g = lambda *ks: next((iso(r[k]) for k in ks if r.get(k)), "")  # noqa: E731
    addr = re.sub(r"\s+", " ", r.get("HSSPLY_ADRES") or "").strip()
    steps = [["특별공급", g("SPSPLY_RCEPT_BGNDE"), g("SPSPLY_RCEPT_ENDDE")], ["1순위", g("GNRL_RNK1_CRSPAREA_RCPTDE"), g("GNRL_RNK1_ETC_AREA_ENDDE", "GNRL_RNK1_ETC_GG_ENDDE", "GNRL_RNK1_CRSPAREA_ENDDE")],
             ["2순위", g("GNRL_RNK2_CRSPAREA_RCPTDE"), g("GNRL_RNK2_ETC_AREA_ENDDE", "GNRL_RNK2_ETC_GG_ENDDE", "GNRL_RNK2_CRSPAREA_ENDDE")]]
    ym = re.sub(r"\D", "", str(r.get("MVN_PREARNGE_YM") or ""))
    start, end = g("RCEPT_BGNDE", "SUBSCRPT_RCEPT_BGNDE", "GNRL_RCEPT_BGNDE", "SPSPLY_RCEPT_BGNDE"), g("RCEPT_ENDDE", "SUBSCRPT_RCEPT_ENDDE", "GNRL_RCEPT_ENDDE", "SPSPLY_RCEPT_ENDDE")
    return {"번호": r["HOUSE_MANAGE_NO"], "갈래": kind, "이름": re.sub(r"\s+", " ", r.get("HOUSE_NM") or "").strip(), "곳": place(" ".join(addr.split()[:2])), "시도": r.get("SUBSCRPT_AREA_CODE_NM") or "", "주소": addr, "집": whole(r.get("TOT_SUPLY_HSHLDCO")),
            "공고": g("RCRIT_PBLANC_DE"), "접수": [start, end or start], "차례": [s for s in steps if s[1]], "발표": g("PRZWNER_PRESNATN_DE"), "계약": [g("CNTRCT_CNCLS_BGNDE"), g("CNTRCT_CNCLS_ENDDE")], "입주": f"{ym[:4]}-{ym[4:6]}" if len(ym) >= 6 else "",
            "임대": (r.get("RENT_SECD_NM") or "").startswith("분양전환") or kind == "민간임대", "꼴": r.get("HOUSE_DTL_SECD_NM") or r.get("HOUSE_DETAIL_SECD_NM") or r.get("HOUSE_SECD_NM") or "", "상한제": r.get("PARCPRC_ULS_AT") == "Y", "주소창": r.get("PBLANC_URL") or ""}


def applies(key, old, today, get=http_get):
    """받는 중이거나 곧 받을 것, 발표가 얼마 지나지 않은 것."""
    known, out = {(h["갈래"], h["번호"]): h.get("형") for h in old.get("공고", [])}, []
    for kind, op in KINDS.items():
        rows = odcloud(key, f"get{op}PblancDetail", get, **{"cond[RCRIT_PBLANC_DE::GTE]": (today - timedelta(days=NOTICE)).isoformat()})
        if not rows and kind in ("남은 집", "임의공급", "오피스텔 등", "민간임대"):  # 어떤 갈래는 날짜를 붙여 써서(20261221) 비교가 어긋난다
            rows = odcloud(key, f"get{op}PblancDetail", get, **{"cond[RCRIT_PBLANC_DE::GTE]": f"{today - timedelta(days=NOTICE):%Y%m%d}"})
        got = [home(kind, r) for r in rows]
        out += [h for h in got if h["접수"][0] and max(h["접수"][1], h["발표"]) >= (today - timedelta(days=PAST)).isoformat() and h["공고"] >= (today - timedelta(days=NOTICE)).isoformat()]

    def size(h):
        h["형"] = known.get((h["갈래"], h["번호"])) or sizes(odcloud(key, f"get{KINDS[h['갈래']]}PblancMdl", get, **{"cond[HOUSE_MANAGE_NO::EQ]": h["번호"]}))
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(size, out))
    if not any(h["갈래"] == "아파트" for h in out):
        raise ValueError("아파트 공고가 하나도 없음")
    print("청약", {k: sum(h["갈래"] == k for h in out) for k in KINDS}, "곳을 모르는 것", [h["주소"] for h in out if not h["곳"]][:5])
    return {"공고": sorted(out, key=lambda h: (h["접수"][0], h["이름"]))}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    a.out.mkdir(parents=True, exist_ok=True)
    today, failed = now_kst().date(), 0

    def read(name):
        f = a.old / name if a.old else None
        return json.loads(f.read_text(encoding="utf-8")) if f and f.exists() and f.stat().st_size else {}

    def step(name, make):
        nonlocal failed
        try:
            got, why = make(read(name))
            (a.out / name).write_text(json.dumps(got, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            print(name, "받음", (a.out / name).stat().st_size)
        except Exception as e:  # noqa: BLE001 — 하나가 실패해도 나머지는 낸다
            why = [f"{type(e).__name__} {e}"]
        if why:
            failed = 1
            print(scrub(f"::warning::{name}: {'; '.join(why)}"[:500], key), flush=True)
    step("basket.json", lambda old: basket(key, old, today))
    step("gold.json", lambda old: (gold(key, today), []))
    step("apply.json", lambda old: (applies(key, old, today), []))
    return failed


if __name__ == "__main__":
    sys.exit(main())
