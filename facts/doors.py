"""전국 약국과, 밤이나 일요일 · 공휴일에도 진료하는 병원의 여는 시간을 시군구마다 한 파일(ask/doors/인천 부평구.json)로 낸다. .github/workflows/doors.yml이 부른다.

    python -m facts.doors --out doors

국립중앙의료원의 약국 · 병의원 정보(이용허락범위 제한 없음)다. 시간은 기관이 적어 낸 것이라 실제와 다를 수 있다.
평일 낮과 토요일 오전에만 여는 병원은 넣지 않는다(그때는 대부분 열려 있고, 다 넣으면 파일이 세 배가 된다). 요양병원과 보건소도 뺀다.
한 파일: {"날", "시간": [[월, 화, …, 일, 공휴일], …], "약국": [[이름, 전화, 주소, 경도, 위도, 시간 번호]], "병원": [[…, 갈래, 과목들, 달빛 시간 번호나 null]]}. 시간은 「0900-1800」, 안 열거나 모르면 빈 글.
"""

import argparse
import json
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from analyst.ask.facts import place
from analyst.sources.base import now_kst, service_key
from part5_money.realty_fetch import http_get, parse, scrub

BASE = "https://apis.data.go.kr/B552657/"
PHARMACY, HOSPITAL = BASE + "ErmctInsttInfoInqireService/getParmacyFullDown", BASE + "HsptlAsembySearchService/getHsptlMdcncFullDown"
LIST, BABY = BASE + "HsptlAsembySearchService/getHsptlMdcncListInfoInqire", BASE + "HsptlAsembySearchService/getBabyListInfoInqire"
KINDS = {"D002": "소아청소년과", "D001": "내과", "D013": "이비인후과", "D008": "정형외과", "D005": "피부과", "D011": "산부인과", "D012": "안과", "D022": "가정의학과"}
SKIP = {"요양병원", "보건소", "기타(구급차)", "기타"}
LATE, SATURDAY = 1930, 1700  # 이 시각까지 하면 밤이나 토요일 오후에도 하는 곳으로 본다
SIZE = 1000


def pages(url, key, get, **more):
    """모든 쪽의 줄. 한 쪽이라도 못 받으면 예외다."""
    items, total = parse(get(url, {"serviceKey": key, "pageNo": 1, "numOfRows": SIZE, **more}))
    with ThreadPoolExecutor(4) as ex:
        for got, _ in ex.map(lambda n: parse(get(url, {"serviceKey": key, "pageNo": n, "numOfRows": SIZE, **more})), range(2, -(-total // SIZE) + 1)):
            items += got
    if len(items) < total * .99:
        raise ValueError(f"{total}줄 중 {len(items)}줄만 옴")
    return items


def clock(text):
    """「0900」 → 900. 자정을 넘긴 「2500」도 그대로 둔다. 읽을 수 없으면 None."""
    m = re.fullmatch(r"(\d{1,2}):?(\d\d)", (text or "").strip())
    return int(m[1]) * 100 + int(m[2]) if m and int(m[1]) <= 30 and int(m[2]) < 60 else None


def week(r):
    """월요일부터 일요일, 공휴일까지 여덟 칸의 「0900-1800」. 여는 때와 닫는 때가 같으면(0000-0000) 온종일이 아니라 모르는 것으로 본다."""
    out = []
    for n in range(1, 9):
        a, b = clock(r.get(f"dutyTime{n}s")), clock(r.get(f"dutyTime{n}c"))
        b = b + 2400 if a is not None and b is not None and b < a else b
        out.append(f"{a:04d}-{b:04d}" if a is not None and b is not None and a != b else "")
    return out


def close(span):
    return int(span.split("-")[1]) if span else 0


def late(w):
    """밤이나 토요일 오후, 일요일, 공휴일에도 하는지."""
    return bool(w[6] or w[7]) or any(close(x) >= LATE for x in w[:5]) or close(w[5]) >= SATURDAY


def spot(r):
    """(시군구 이름, 시군구 뒤의 주소, 경도, 위도). 어느 시군구인지 모르면 None."""
    addr = re.sub(r"\s+", " ", r.get("dutyAddr", "")).strip()
    w = addr.split()
    at = place(" ".join(w[:2])) if len(w) > 1 else ""
    if not at:
        return None
    try:
        x, y = round(float(r["wgs84Lon"]), 4), round(float(r["wgs84Lat"]), 4)
    except (KeyError, ValueError):
        x = y = None
    if x is None or not (124 < x < 132 and 33 < y < 39):
        x = y = None
    return at, " ".join(w[1:] if at.startswith("세종") else w[2:]), x, y


def name(text):
    return re.sub(r"\s+", " ", re.sub(r"^\((?:사|의|재|유|주|학|복)\)\s*", "", text)).strip() or text


def build(key, get=http_get):
    """{시군구 이름: 파일 내용}."""
    drugs, clinics, baby = pages(PHARMACY, key, get), pages(HOSPITAL, key, get), {r["hpid"]: week(r) for r in pages(BABY, key, get)}
    in_kind = {}
    for code, k in KINDS.items():
        ids = {r["hpid"] for r in pages(LIST, key, get, QD=code)}
        named = [r["hpid"] for r in clinics if k.replace("소아청소년과", "소아") in r["dutyName"]]
        if len(named) > 20 and sum(i in ids for i in named) < .7 * len(named):  # 번호의 뜻이 바뀌었으면 틀린 과목을 붙이지 않는다
            print(f"::warning::{k}({code}): 이름에 그 과목이 든 {len(named)}곳 가운데 {sum(i in ids for i in named)}곳만 목록에 있어 쓰지 않음")
            continue
        for i in ids:
            in_kind.setdefault(i, []).append(k)
    out, lost, day = {}, Counter(), now_kst().date().isoformat()

    def add(kind, r, w, *more):
        if not (at := spot(r)):
            lost[kind] += 1
            return
        d = out.setdefault(at[0], {"날": day, "시간": [], "약국": [], "병원": []})
        no = lambda x: d["시간"].index(x) if x in d["시간"] else (d["시간"].append(x), len(d["시간"]) - 1)[1]  # noqa: E731
        d[kind].append([name(r["dutyName"]), r.get("dutyTel1", ""), *at[1:], no(w), *(no(m) if isinstance(m, list) and m and len(m) == 8 else m for m in more)])

    for r in drugs:
        w = week(r)
        if any(w):
            add("약국", r, w)
        else:
            lost["시간을 적지 않은 약국"] += 1
    for r in clinics:
        w, moon = week(r), baby.get(r["hpid"])
        if r.get("dutyDivNam") not in SKIP and (late(w) or moon):
            add("병원", r, w, r.get("dutyDivNam", ""), "·".join(in_kind.get(r["hpid"], [])), moon)
    print("뺀 것", dict(lost), "과목", {k: sum(k in v for v in in_kind.values()) for k in KINDS.values()})
    n = [sum(len(d[k]) for d in out.values()) for k in ("약국", "병원")]
    print(f"시군구 {len(out)}곳, 약국 {n[0]:,}곳, 밤과 휴일에도 하는 병원 {n[1]:,}곳")
    if len(out) < 220 or n[0] < 18_000 or n[1] < 5_000 or lost["약국"] > .02 * len(drugs):
        raise ValueError("낸 곳이 너무 적음")
    return {k: d | {t: sorted(d[t]) for t in ("약국", "병원")} for k, d in out.items()}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    key = service_key()
    if key is None:
        print("건너뜀 — 인증키 없음")
        return 0
    try:
        got = build(key)
    except Exception as e:  # noqa: BLE001
        print(scrub(f"::warning::{type(e).__name__} {e}"[:400], key))
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    for k, d in got.items():
        (a.out / f"{k}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{sum(f.stat().st_size for f in a.out.iterdir()):,}바이트")
    return 0


if __name__ == "__main__":
    sys.exit(main())
