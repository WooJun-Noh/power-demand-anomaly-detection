"""독감(인플루엔자)이 얼마나 도는지를 질병관리청 감염병포털의 주마다의 통계에서 받아 작은 파일(ask/flu.json)로 낸다. .github/workflows/flu.yml이 부른다.

    python -m facts.flu --old old --out out

의사환자 분율: 동네 의원에 온 환자 1,000명 가운데 독감이 의심되는 사람(38도가 넘는 열에 기침이나 목 아픔)의 수. 일요일부터 토요일까지를 한 주로 세고, 목요일에 지난주 값이 나온다.
입원: 병원급 표본감시 기관에 그 바이러스로 입원한 사람의 수(독감, 코로나19, 감기를 일으키는 바이러스 일곱).
시도마다의 값도 있지만, 포털이 「지역 간 비교 목적이 아닌」 자료라고 적어 두어 전국만 받는다.
열쇠는 들지 않는다. GitHub 기계 가운데 일부는 포털에 닿지 않아, 닿는지부터 보고 안 닿으면 다음 기계에서 다시 한다.
이용 조건: 감염병포털의 공공누리 표시에 따라 출처를 밝히고 쓴다(2027-01-02 확인).
"""

import argparse
import http.cookiejar
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from analyst.sources.base import now_kst

HOST = "https://dportal.kdca.go.kr"
FIRST = 2014  # 표가 시작하는 절기
AGES = {"0세", "1-6세", "7-12세", "13-18세", "19-49세", "50-64세", "65세 이상"}
SICK = {"인플루엔자 바이러스": "독감", "코로나19 바이러스": "코로나19", "호흡기세포융합바이러스": "RSV", "마이코플라즈마균": "마이코플라즈마"}  # 표의 이름: 파일의 이름
COLD = {"아데노바이러스", "사람 보카바이러스", "파라인플루엔자바이러스", "호흡기세포융합바이러스", "리노바이러스", "사람 메타뉴모바이러스", "사람 코로나바이러스"}  # 감기를 일으키는 바이러스. 질병관리청이 「바이러스」로 묶은 일곱이고, 더해서 「감기」로 둔다
BACK = 2  # 입원한 사람은 이만큼의 해 전 1월부터


def opener():
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    o.addheaders = [("User-Agent", "Mozilla/5.0"), ("Referer", f"{HOST}/pot/is/st/influ.do"), ("X-Requested-With", "XMLHttpRequest")]
    return o


def enter(o, tries=4):
    """통계 화면을 한 번 열어 쿠키를 받는다. 포털이 대답 없이 연결을 끊는 일이 잦아 잠깐 쉬었다 다시 연다."""
    for n in range(tries):
        try:
            with o.open(f"{HOST}/pot/is/st/influ.do", timeout=20) as r:
                return r.read()
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(4 * n + 4)


def ask(o, kind, tries=3, **q):
    """통계표 하나. {"headerList": [...], "data": [...]}."""
    for n in range(tries):
        try:
            with o.open(f"{HOST}/pot/is/st/{kind}ListAjax.do", urllib.parse.urlencode({"icdNm": kind} | q).encode(), timeout=40) as r:
                return json.loads(r.read().decode("utf-8"))["value"]
        except (OSError, ValueError, KeyError):
            if n == tries - 1:
                raise
            time.sleep(3 * n + 2)


def sunday(year, week):
    """그 해 n번째 주가 시작하는 일요일. 질병관리청은 1월 1일이 든 주를 첫 주로 센다(2026년 49주 = 11월 29일~12월 5일)."""
    d = date(year, 1, 1)
    return d - timedelta(days=(d.weekday() + 1) % 7) + timedelta(weeks=week - 1)


def num(s):
    """「41.2」 → 41.2. 빈칸과 「집계 중」은 None."""
    s = str(s).strip().replace(",", "")
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else None


def season(head, row, year):
    """절기 한 줄을 {일요일: 값}으로. head의 GR2는 앞 해의 36~53주와, 53을 더한 뒤 해의 1~35주."""
    vals, out = str(row["VALUE"]).split("`"), {}
    for h, v in zip(head, vals, strict=False):
        g, v = int(h["GR2"]), num(v)
        if v is not None:
            out[sunday(year + (g > 53), g - 53 * (g > 53)).isoformat()] = v
    return out


def rates(o, today):
    """{"주": {일요일: 분율}, "나이": {나이: {일요일: 분율}}}. 이번 절기와 지난 절기만 나이로 나눈다."""
    last = today.year if today >= sunday(today.year, 36) else today.year - 1  # 지금 절기가 시작한 해
    d = ask(o, "influ", startYear=FIRST, endYear=last + 1, yearGap=last + 1 - FIRST, age="", ageText="")
    weeks = {}
    for r in d["data"]:
        if m := re.search(r"(\d{4})-\d{4}절기", r["TITLE"]):
            weeks |= season(d["headerList"], r, int(m[1]))
    ages = {}
    for y in (last - 1, last):
        d = ask(o, "influ", startYear=y, endYear=y + 1, yearGap=1, age="", ageText="", intoDivi=1)
        for r in d["data"]:
            if r["TITLE"] in AGES:
                ages.setdefault(r["TITLE"], {}).update(season(d["headerList"], r, y))
    return {"주": dict(sorted(weeks.items())), "나이": ages}


def beds(o, today):
    """병원급 표본감시 기관에 입원한 사람의 수. {이름: {일요일: 수}}."""
    d = ask(o, "ari", startYear=today.year - BACK, startWeek="01", endYear=today.year, endWeek="53", yearGap=BACK, dayCheck=1, infectiousGubun="", subInfectious="", age="", disNameArr="")
    head = [h["SUBTITLE"] for h in d["headerList"]]
    if missing := (set(SICK) | COLD) - set(head):
        raise ValueError(f"입원 표에 없는 칸 {sorted(missing)}")
    out = {k: {} for k in [*SICK.values(), "감기"]}
    for r in d["data"]:
        if not (re.fullmatch(r"\d{4}", str(r["TITLE"])) and re.fullmatch(r"\d{1,2}", str(r["SUBTITLE"]))):
            continue  # 합계 줄
        day, v = sunday(int(r["TITLE"]), int(r["SUBTITLE"])), {h: num(r.get(f"COLUMN{n + 1}")) for n, h in enumerate(head)}
        if day + timedelta(days=6) >= today or not v["계"] or None in v.values():  # 아직 모으는 주
            continue
        for k, name in SICK.items():
            out[name][day.isoformat()] = int(v[k])
        out["감기"][day.isoformat()] = int(sum(v[k] for k in COLD))
    return {k: dict(sorted(x.items())) for k, x in out.items()}


def check(d, old):
    """말이 안 되면 멈춘다. 지난번 것보다 줄었거나 이어지지 않으면 화면에 틀린 값이 나간다."""
    w = list(d["주"])
    gaps = [b for a, b in zip(w, w[1:], strict=False) if date.fromisoformat(b) - date.fromisoformat(a) != timedelta(days=7)]
    if len(w) < 600 or len(gaps) > 3 or not all(0 <= v < 400 for v in d["주"].values()) or set(d["나이"]) != AGES:
        raise ValueError(f"독감 표가 이상함: {len(w)}주, 이어지지 않는 곳 {gaps[:5]}, 나이 {sorted(d['나이'])}")
    if old and w[-1] < list(old["주"])[-1]:
        raise ValueError("독감의 마지막 주가 지난번보다 앞섬")
    if any(len(x) < 50 for x in d["입원"].values()):
        raise ValueError(f"입원 표가 짧음: {[(k, len(x)) for k, x in d['입원'].items()]}")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, default=Path("old"))
    p.add_argument("--out", type=Path, default=Path("out"))
    a = p.parse_args(argv)
    now, o = now_kst(), opener()
    enter(o)
    path = a.old / "flu.json"
    old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    d = rates(o, now.date()) | {"입원": beds(o, now.date())}
    check(d, old)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "flu.json").write_text(json.dumps({"본 날": now.date().isoformat()} | d, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    w = list(d["주"])
    print(f"독감 {len(w)}주, {w[0]}~{w[-1]}, 마지막 {d['주'][w[-1]]}")


if __name__ == "__main__":
    sys.exit(main())
