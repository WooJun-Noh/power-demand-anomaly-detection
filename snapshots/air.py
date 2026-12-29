"""전국 대기질 측정소의 지금 미세먼지와 오늘 · 내일 예보를 now 브랜치의 air.json에 낸다. now.py가 부른다 [우준 결정 2026-12-29].

이용 조건이 공공누리 제3유형(출처표시, 변경금지)이라 측정소가 잰 값과 등급을 그대로 낸다. 여러 측정소의 평균을 새로 만들지 않는다.
측정소 값은 실행마다(하루 120번쯤), 예보는 한 시간에 한 번, 측정소 주소는 이레에 한 번 받는다. 한도는 서비스마다 하루 500번이다(2026-12-29).
"""

import re
from datetime import datetime, timedelta
from statistics import mode

from .sources import NotApproved, pages

API = "B552584/ArpltnInforInqireSvc/"
STATIONS = "B552584/MsrstnInfoInqireSvc/getMsrstnList"
FILE, MEMO = "air.json", "air_memo.json"
KEEP = timedelta(hours=3)  # 새로 받지 못하면 앞의 값을 이만큼만 둔다
GRADE = {"1": "좋음", "2": "보통", "3": "나쁨", "4": "매우나쁨"}


def number(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def when(text):
    """「2026-12-29 24:00」은 다음 날 0시다."""
    try:
        day, clock = str(text).split()
        h, m = map(int, clock.split(":"))
        return datetime.strptime(day, "%Y-%m-%d") + timedelta(hours=h, minutes=m)
    except ValueError:
        return None


def places(rows, names, region, dong):
    """측정소 주소 → {이름: [시군구 코드, 구, 동]}."""
    out = {}
    for r in rows:
        at = region(r.get("addr"), names)
        if at:
            out[r["stationName"]] = [at[0], at[1], dong(r)]
    return out


def stations(rows, where, now):
    """[[시군구 코드, 구, 동, 측정소, 갈래, 초미세먼지, 등급, 미세먼지, 등급, 잰 때], …]. 등급은 응답의 한 시간 등급 그대로. 점검이나 통신 장애로 값이 없는 것은 null."""
    out, now = [], now.replace(tzinfo=None)
    for r in rows:
        at, t = where.get(r.get("stationName")), when(r.get("dataTime"))
        if not at or not t or not timedelta(hours=-1) < now - t < KEEP:
            continue
        pair = []
        for k in ("pm25", "pm10"):
            v, g = number(r.get(f"{k}Value")), GRADE.get(str(r.get(f"{k}Grade1h")))
            pair += [v, g] if v is not None and g and not r.get(f"{k}Flag") else [None, None]
        if any(pair):
            out.append([*at, r["stationName"], r.get("mangName") or "", *pair, f"{t:%Y-%m-%dT%H:%M}"])
    return sorted(out, key=lambda r: (r[0], r[3]))


def forecast(rows, today):
    """{날: {"발표": "2026-12-29 05시 발표", "초미세먼지": {권역: 등급}, "미세먼지": {…}, "까닭": 글}}. 날마다 가장 늦게 나온 예보만."""
    out = {}
    for r in sorted(rows, key=lambda r: str(r.get("dataTime"))):  # 뒤에 나온 것이 덮는다
        day, kind = r.get("informData"), {"PM25": "초미세먼지", "PM10": "미세먼지"}.get(r.get("informCode"))
        grade = dict(re.findall(r"([가-힣]+)\s*:\s*(좋음|보통|나쁨|매우\s*나쁨)", str(r.get("informGrade"))))
        if not kind or not grade or not day or day < f"{today:%Y-%m-%d}":
            continue
        d = out.setdefault(day, {})
        d[kind], d["발표"] = {k: v.replace(" ", "") for k, v in grade.items()}, r["dataTime"]
        if kind == "초미세먼지" or "까닭" not in d:
            d["까닭"] = re.sub(r"^\s*○\s*", "", r.get("informCause") or "").strip()
    return dict(sorted(out.items()))


def build(out, key, now, names, load, write, region, dong, get=pages):
    """air.json과 air_memo.json(측정소 자리와 마지막으로 받은 때)을 고친다. 낸 측정소 수와 예보의 날 수를 돌려준다. 활용신청 전이면 아무것도 내지 않는다."""
    memo, old = load(out / MEMO) or {}, load(out / FILE) or {}
    since = lambda k: now - datetime.fromisoformat(memo[k]) if memo.get(k) else timedelta(days=99)  # noqa: E731
    told = []

    def take(what, path, params, size):
        if not key:
            return []
        try:
            return get(path, {"returnType": "json", **params}, key, size, timeout=20)
        except NotApproved:
            told.append(f"{what} 활용신청 전")
        except Exception as err:  # noqa: BLE001 — 하나를 못 받아도 나머지는 낸다. 까닭에 주소(인증키)가 섞이지 않게 이름만 적는다
            told.append(f"{what} {type(err).__name__}")
        return []

    if names and since("측정소") > timedelta(days=7) and (at := places(take("측정소 주소", STATIONS, {}, 1000), names, region, dong)):
        memo |= {"측정소": now.isoformat(timespec="seconds"), "곳": at}
    v = stations(take("측정소 값", API + "getCtprvnRltmMesureDnsty", {"sidoName": "전국", "ver": "1.3"}, 1000), memo.get("곳") or {}, now)
    if len(v) < .5 * len(old.get("곳") or []):  # 반 넘게 빠져서 온 회차는 앞의 값보다 못하다
        v = []
    ahead = {d: x for d, x in (old.get("예보") or {}).items() if d >= f"{now:%Y-%m-%d}"}
    if since("예보") > timedelta(minutes=55):
        # 그날 첫 예보는 새벽 5시에 나온다. 어제 것도 받아 두어야 자정 뒤에 비지 않는다
        got = [r for d in (now - timedelta(days=1), now) for r in take("예보", API + "getMinuDustFrcstDspth", {"searchDate": f"{d:%Y-%m-%d}"}, 100)]
        if new := forecast(got, now):
            ahead |= {d: x for d, x in new.items() if d not in ahead or x["발표"] >= ahead[d]["발표"]}
            if not any(t.startswith("예보") for t in told):  # 하루치를 못 받았으면 다음 실행에서 다시 받는다
                memo["예보"] = now.isoformat(timespec="seconds")
    if memo:
        write(out / MEMO, memo)
    if told:
        print("::warning::대기질: " + ", ".join(dict.fromkeys(told)))
    stay = [r for r in old.get("곳") or [] if now.replace(tzinfo=None) - datetime.fromisoformat(r[9]) < KEEP]
    v = v or stay
    if v:
        write(out / FILE, {"때": mode(r[9] for r in v) + "+09:00", "곳": v, "예보": ahead})
    else:
        (out / FILE).unlink(missing_ok=True)
    return len(v), len(ahead)
