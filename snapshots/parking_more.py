"""전국 주차장 자료(교통안전공단)와 같은 것을 재는 다른 자료들. 지자체와 공항이 따로 주는 값을 교통안전공단 자료의 꼴로 바꿔 함께 쓴다 [우준이 활용신청, 2027-01-02].

전국 자료에 있는 주차장은 그 번호로 이어서 한 곳이 두 번 나오지 않게 하고, 없는 주차장은 「원천/번호」를 번호로 삼아 더한다.
이름과 자리는 parking_places.csv(인천공항 · 대구 수성구 · 강릉, 서울은 전국 번호와 자리만, 2027-01-02에 만듦)나 회차의 값에서 읽는다. CSV에 없는 새 번호는 넘어간다.
강릉(gangneung_parking)은 쌓기만 한다. availLots의 이름은 빈자리인데 설명은 「주차대수」라, 낮과 밤의 값을 보고 어느 쪽인지 정한 뒤 MORE에 넣을 것.
"""

import csv
import functools
import re
from datetime import timedelta
from pathlib import Path

PLACES = Path(__file__).parent / "parking_places.csv"
ID, NAME, ADDR, LAT, LON, TOTAL, FREE = "prk_center_id", "prk_plce_nm", "prk_plce_adres", "prk_plce_entrc_la", "prk_plce_entrc_lo", "pkfc_ParkingLots_total", "pkfc_Available_ParkingLots_total"
RAW = "넘친 차까지 센 빈자리"  # 전체보다 많이 댄 곳은 0 아래다. 내내 만차여도 이 수는 바뀌므로, 값이 살아 있는 곳인지를 이것으로 가린다(spare.watch)


def number(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def flat(text):
    return re.sub(r"\s", "", str(text or ""))


@functools.cache
def places(source):
    with open(PLACES, encoding="utf-8") as f:
        return {r["번호"]: {ID: r["전국 번호"] or f"{source}/{r['번호']}", NAME: r["이름"], ADDR: r["주소"], LAT: r["위도"], LON: r["경도"]} for r in csv.DictReader(f) if r["원천"] == source}


def airports(rows, spots):
    """한국공항공사의 공항 주차장. 이름이 같은 21곳의 값이 전체 자리의 0.3%까지 같았다(3,021번 비교, 2026-12-26~30).
    이름을 모르는 곳은 넘어간다. 무안과 양양은 값이 멈춰 있는데, 교통안전공단 자료에 없어 저절로 빠진다."""
    by = {flat(e["줄"].get(NAME)): e["줄"] for e in spots.values() if "줄" in e and "공항" in e["줄"].get(NAME, "")}
    for r in rows:
        row, full, stay = by.get(flat(r.get("aprKor")) + flat(r.get("parkingAirportCodeName"))), number(r.get("parkingFullSpace")), number(r.get("parkingIstay"))
        if row and stay is not None and number(row.get(TOTAL)) == full:
            yield row, full, full - stay


def incheon(rows, spots):
    """통로에 댄 차까지 세어 전체보다 많을 때가 있다. 그때는 만차다."""
    for r in rows:
        row, full, busy = places("incheon_parking").get(r.get("floor")), number(r.get("parkingarea")), number(r.get("parking"))
        if row and busy is not None:
            yield row, full, (full or 0) - busy


def suseong(rows, spots):
    for r in rows:
        if row := places("suseong_parking").get(r.get("prkPlceId")):
            yield row, number(r.get("parkngCo")), number(r.get("mrgnParkngCo"))


def yeosu(rows, spots):
    for r in rows:
        if r.get("availabilityReceived") is True:
            name = re.sub(r"\((?:\D+)\)", "", str(r.get("placeName"))).strip()
            addr = re.sub(r"\((\S+?)\)\s*(?=\1)", "", str(r.get("address")))
            yield ({ID: f"yeosu_parking/{r.get('id')}", NAME: name if "주차" in name else f"{name} 공영주차장", ADDR: addr, LAT: r.get("latitude"), LON: r.get("longitude")},
                   number(r.get("ecnt")), number(r.get("acnt")))


def daejeon(rows, spots):
    """주소를 사람이 적어 「대전서구대덕대로216」 「신탄진동 140-25」처럼 온다. 구가 없으면 sources.daejeon이 적어 둔 「구」를 쓴다."""
    for r in rows:
        rest = re.sub(r"^대전(?:광역)?시?\s*", "", str(r.get("address") or "").strip())
        m = re.match(r"(동구|중구|서구|유성구|대덕구)\s*(.*)", rest)
        gu, rest = m.groups() if m else (r.get("구"), rest)
        if gu:
            yield ({ID: f"daejeon_parking/{r.get('name')}", NAME: r.get("name"), ADDR: f"대전광역시 {gu} {rest}", LAT: r.get("lat"), LON: r.get("lon")},
                   number(r.get("totalQty")), number(r.get("resQty")))


def seoul(rows, spots):
    """PRK_STTS_YN이 1이면 20분 안의 값이다. 전국 자료에 이름과 전체 자리 수가 똑같이 있는 103곳은 CSV의 번호로 잇는다(안 이으면 같은 곳을 두 번 센다). 이름은 전국 자료의 「세종로」보다 여기의 「세종로 공영주차장」이 또렷해 이것을 쓴다."""
    for r in rows:
        if str(r.get("PRK_STTS_YN")) == "1":
            name = re.sub(r"\((?:시|구)\)$", "", str(r.get("PKLT_NM")).strip()).replace("주차장 공영주차장", " 공영주차장")
            full, busy = number(r.get("TPKCT")), number(r.get("NOW_PRK_VHCL_CNT"))
            base = places("seoul_parking").get(str(r.get("PKLT_CD"))) or {ID: f"seoul_parking/{r.get('PKLT_CD')}"}
            if busy is not None:
                yield base | {NAME: name, ADDR: "서울특별시 " + re.sub(r"-0$", "", str(r.get("ADDR")).strip())}, full, (full or 0) - busy


MORE = {"airport_parking": airports, "incheon_parking": incheon, "suseong_parking": suseong, "yeosu_parking": yeosu, "daejeon_parking": daejeon, "seoul_parking": seoul}


def turned(source, rounds, spots):
    """한 원천의 회차들을 교통안전공단 자료의 꼴로. spots는 usual.py가 배워 둔 곳들."""
    out = []
    for at, rows in rounds:
        got = [row | {TOTAL: full, FREE: max(free, 0), RAW: free} for row, full, free in MORE[source](rows, spots) if full and free is not None and free <= full]
        if got:
            out.append((at, got))
    return out


def merged(rounds, rounds_of, spots):
    """전국 회차에 다른 원천의 회차를 섞어 시각 순서로. rounds_of는 원천 이름을 주면 회차들을 주는 함수.
    두 자료가 같은 곳을 앞뒤 두 시간 안에 함께 주면 가까이서 재는 쪽(다른 원천)만 쓴다. 전체 자리 수가 조금씩 달라 번갈아 쓰면 값이 출렁인다."""
    more, seen = [], {}
    for source in MORE:
        for at, rows in turned(source, rounds_of(source), spots):
            more.append((at, rows))
            for r in rows:
                seen.setdefault(r[ID], []).append(at)
    twice = lambda r, at: any(abs(at - t) <= timedelta(hours=2) for t in seen.get(str(r.get(ID)), ()))  # noqa: E731
    return sorted([(at, [r for r in rows if not twice(r, at)]) for at, rows in rounds] + more, key=lambda x: x[0])
