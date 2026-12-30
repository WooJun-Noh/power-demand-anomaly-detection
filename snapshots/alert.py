"""지금 내려진 기상특보, 태풍, 자외선지수, 꽃가루 위험지수를 now 브랜치의 alert.json에 낸다. now.py가 부른다 [우준이 활용신청, 2026-12-30].

기상청이 낸 말과 숫자를 그대로 낸다. 특보는 실행마다, 태풍은 한 시간에 한 번, 자외선은 세 시간마다(발표가 세 시간마다), 꽃가루는 철에만 하루 두 번 받는다.
태풍과 꽃가루는 만든 때(2026-12-30)가 철이 아니라 문서의 칸 이름만 보고 짰다. 첫 태풍과 3월에 값이 맞게 나오는지 볼 것.

{"특보": {"발표", "받은 때", "지금": [[특보 이름, [[시도나 바다, [안의 곳], 뺀 곳인지]]]], "예비": [[예비특보 이름, 때, [[…]]]]}, "태풍": {"받은 때", "태풍": [{이름, 번호, 발표, 분석, 앞날}]},
 "자외선": {"발표", "받은 때", "곳": {시군구 코드: [세 시간마다의 지수 26개]}}, "꽃가루": {"발표", "받은 때", "종류": {참나무: {시군구 코드: [오늘, 내일, 모레, 글피]}}}}
"""

import re
from datetime import datetime, timedelta

from .sources import NotApproved, pages

FILE = "alert.json"
KEEP = {"특보": timedelta(hours=3), "태풍": timedelta(hours=9), "자외선": timedelta(hours=12), "꽃가루": timedelta(hours=30)}  # 새로 못 받으면 앞의 값을 이만큼만 둔다
WARN, STORM, SUN, POLLEN = "1360000/WthrWrnInfoService/", "1360000/TyphoonInfoService/", "1360000/LivingWthrIdxServiceV5/", "1360000/HealthWthrIdxServiceV3/"
TREES = {"참나무": ("getOakPollenRiskIdxV3", range(3, 7)), "소나무": ("getPinePollenRiskIdxV3", range(3, 7)), "잡초": ("getWeedsPollenRiskndxV3", range(8, 11))}


def split(text):
    """괄호 밖의 쉼표로 나눈다. 「강원도(동해평지, 속초평지), 경상북도(울진평지)」."""
    out, deep, at = [], 0, 0
    for n, c in enumerate(text):
        deep += (c == "(") - (c == ")")
        if c == "," and deep == 0:
            out.append(text[at:n])
            at = n + 1
    return [x.strip() for x in [*out, text[at:]] if x.strip()]


def areas(text):
    """[[시도나 바다, [안의 곳], 뺀 곳인지], …]. 괄호가 없으면 그곳 전체. 「대구광역시(군위 제외)」처럼 뺀 곳을 적은 것은 셋째가 True."""
    out = []
    for x in split(re.sub(r"\s+", " ", text)):
        m = re.fullmatch(r"([^()]+?)\s*\((.*)\)", x)
        if not m:
            out.append([x, [], False])
            continue
        inside = m[2].strip()
        cut = bool(re.search(r"제외\s*$", inside))
        out.append([m[1], split(re.sub(r"(?:을|를)?\s*제외\s*$", "", inside)), cut])
    return out


def warnings(row):
    """특보 현황 한 줄을 {"발표", "지금", "예비"}로."""
    now, soon, name = [], [], ""
    for line in str(row.get("t6") or "").splitlines():
        if m := re.match(r"\s*o\s*([^:：]+?)\s*[:：]\s*(.+)", line):
            now.append([m[1], areas(m[2])])
    for line in str(row.get("t7") or "").splitlines():
        if m := re.match(r"\s*\(\d+\)\s*(.+?)\s*$", line):
            name = m[1]
        elif name and (m := re.match(r"\s*o\s*(.+?)\s*[:：]\s*(?!\d)(.+)", line)):
            soon.append([name, m[1], areas(m[2])])
    t = str(row.get("tmFc") or "")
    if not re.fullmatch(r"\d{12}", t) or not now and not re.search(r"없음", str(row.get("t6"))):
        raise ValueError("특보 현황의 모양이 다름")
    return {"발표": f"{t[:4]}-{t[4:6]}-{t[6:8]}T{t[8:10]}:{t[10:]}", "지금": now, "예비": soon}


def stamp(t):
    t = re.sub(r"\D", "", str(t or ""))
    return f"{t[:4]}-{t[4:6]}-{t[6:8]}T{t[8:10]}:{t[10:12] or '00'}" if len(t) >= 10 else ""


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def storms(rows, ahead):
    """태풍마다 가장 늦게 나온 통보문 하나. ahead(발표, 번호)는 그 통보문의 앞날 줄들을 돌려준다."""
    last = {}
    for r in sorted(rows, key=lambda r: (str(r.get("tmFc")), number(r.get("tmSeq")) or 0)):
        last[str(r.get("typSeq"))] = r
    out = []
    for no, r in last.items():
        out.append({"번호": no, "이름": r.get("typName") or "", "발표": stamp(r.get("tmFc")), "참고": re.sub(r"\s+", " ", str(r.get("rem") or r.get("other") or "")).strip()[:600],
                    "지금": {"때": stamp(r.get("typTm")), "곳": r.get("typLoc") or "", "방향": r.get("typDir") or "", "속도": number(r.get("typSp")), "기압": number(r.get("typPs")), "바람": number(r.get("typWs")), "위도": number(r.get("typLat")), "경도": number(r.get("typLon"))},
                    "앞날": [{"때": stamp(f.get("tm")), "곳": f.get("fcLocKo") or "", "바람": number(f.get("ws")), "기압": number(f.get("ps")), "위도": number(f.get("lat")), "경도": number(f.get("lon"))} for f in ahead(str(r.get("tmFc")), no)]})
    return out


def whole(v):
    n = number(v)
    return int(n) if n is not None else None


def by_town(rows, cols):
    """시군구(뒤 다섯 자리가 0)만. {코드 다섯 자리: [값들]}."""
    got = {str(r["areaNo"])[:5]: [whole(r.get(c)) for c in cols] for r in rows if str(r.get("areaNo", "")).endswith("00000")}
    return {k: v for k, v in got.items() if any(x is not None for x in v)}


def build(out, key, now, load, write, get=pages):
    """alert.json을 고친다. 받은 것들의 이름을 돌려준다."""
    old = load(out / FILE) or {}
    age = lambda k: now - datetime.fromisoformat(old[k]["받은 때"]) if old.get(k) else timedelta(days=99)  # noqa: E731
    new, told = {k: v for k, v in old.items() if k in KEEP and age(k) < KEEP[k]}, []
    kma = lambda path, size=1000, **p: get(path, {"dataType": "JSON", **p}, key, size, timeout=20)  # noqa: E731

    def step(name, every, make):
        if not key or age(name) < every:
            return
        try:
            if (v := make()) is not None:
                new[name] = v | {"받은 때": now.isoformat(timespec="seconds")}
        except NotApproved:
            told.append(f"{name} 활용신청 전")
        except Exception as err:  # noqa: BLE001 — 하나를 못 받아도 나머지는 낸다. 까닭에 주소(인증키)가 섞이지 않게 이름만 적는다
            told.append(f"{name} {type(err).__name__}")

    step("특보", timedelta(0), lambda: warnings(kma(WARN + "getPwnStatus", 10)[0]))
    step("태풍", timedelta(minutes=55), lambda: {"태풍": storms(kma(STORM + "getTyphoonInfo", 100, fromTmFc=f"{now - timedelta(days=1):%Y%m%d}", toTmFc=f"{now:%Y%m%d}"),
                                                          lambda at, no: kma(STORM + "getTyphoonFcst", 100, tmFc=at, typSeq=no))})

    def sun():
        for back in (0, 3, 6):  # 막 발표할 때는 아직 없다
            t = now - timedelta(hours=now.hour % 3 + back)
            if stamp(old.get("자외선", {}).get("발표")) == f"{t:%Y-%m-%dT%H}:00":
                return None
            try:
                got = by_town(kma(SUN + "getUVIdxV5", areaNo="", time=f"{t:%Y%m%d%H}"), [f"h{n}" for n in range(0, 76, 3)])
            except RuntimeError:
                continue
            if len(got) > 200:
                return {"발표": f"{t:%Y-%m-%dT%H}:00", "곳": got}
        raise ValueError("자외선지수가 없음")
    step("자외선", timedelta(minutes=30), sun)

    def pollen():
        t = now if now.hour >= 7 else now - timedelta(days=1)
        t = t.replace(hour=18 if t.hour >= 19 or now.hour < 7 else 6)
        kinds = {}
        for tree, (op, months) in TREES.items():
            if t.month in months and (got := by_town(kma(POLLEN + op, areaNo="", time=f"{t:%Y%m%d%H}"), ["today", "tomorrow", "dayaftertomorrow", "todaysaftertomorrow"])):
                kinds[tree] = got
        return {"발표": f"{t:%Y-%m-%dT%H}:00", "종류": kinds} if kinds else None
    if any(now.month in m for _, m in TREES.values()):
        step("꽃가루", timedelta(hours=5), pollen)
    if told:
        print("::warning::특보와 지수: " + ", ".join(told))
    if new:
        write(out / FILE, new)
    else:
        (out / FILE).unlink(missing_ok=True)
    return sorted(new)
