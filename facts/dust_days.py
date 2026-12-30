"""날마다의 하루 평균 미세먼지를 모은다. 「지난 주말 미세먼지 어땠어?」 「이번 달 나쁨인 날 며칠이야?」의 재료(analyst/ask/dust_days.py가 읽음).

    python -m facts.dust_days --old 폴더 --now 폴더 --out 폴더

now에는 now 브랜치의 air.json(측정소 자리)과 places.json(시군구 이름)이 있다. 나머지 폴더에는 dust_days.json과 dust_days/<시도 코드>.json이 있다. 하루에 한 번, 어제까지를 받아 앞의 것에 잇는다.
- 서울: 서울 열린데이터광장 「일별 평균 대기오염도」(OA-2218, 이용허락범위 제한 없음). 구마다의 하루 평균. 2025년부터
- 시도(2025년까지): 국립환경과학원 확정자료(포털 15070898, 제한 없음)의 초미세먼지. 예측 모델이 배운 표(part4_forecast/dust_past.csv.gz)에 있는 것을 옮긴다
- 전국: 에어코리아 「대기오염통계 현황」(포털 15073855, 변경금지). 시도의 하루 평균은 한 달, 측정소의 하루 평균은 석 달 넘게 거슬러 받는다.
  이용 조건 때문에 받은 하루 평균을 고치지 않고, 측정소끼리 평균을 내지 않는다. 기계가 잘못 잰 것으로 보이는 값은 뺀다(sober). 활용신청 전이면 건너뛴다
서울과 전국은 확정 전 값이다.
"""

import argparse
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from statistics import median

import pandas as pd

from analyst.ask.air import CITY
from analyst.ask.dust_days import EDGE, grade
from analyst.ask.live import SIDO
from analyst.sources.base import now_kst
from snapshots.sources import SEOUL, NotApproved, find, get, pages, parse

SEOUL_FROM = date(2025, 1, 1)
AGAIN = 5  # 며칠 전 값까지 날마다 다시 받는다. 늦게 고쳐지는 값이 있다
BACK = 150  # 전국 측정소의 값을 처음 받을 때 거슬러 갈 날수. 설명에는 「최근 약 3~6개월」
PAST = Path(__file__).resolve().parents[1] / "part4_forecast" / "dust_past.csv.gz"
STATS = "B552584/ArpltnStatsSvc/"
SIDES = {"seoul": "서울", "busan": "부산", "daegu": "대구", "incheon": "인천", "gwangju": "광주", "daejeon": "대전", "ulsan": "울산", "gyeonggi": "경기", "gangwon": "강원", "chungbuk": "충북",
         "chungnam": "충남", "jeonbuk": "전북", "jeonnam": "전남", "gyeongbuk": "경북", "gyeongnam": "경남", "jeju": "제주", "sejong": "세종"}


def number(x):
    try:
        v = round(float(x), 1)
    except (TypeError, ValueError):
        return None
    return None if v != v or v <= 0 else int(v) if v == int(v) else v  # 재지 못한 날을 0으로 보내는 곳이 있다(2026년 12월 서울 성북구)


def steady(path, params, key, size, tries=6):
    """에어코리아 통계 서버는 한 쪽에 20초 넘게 걸리거나 답 없이 끊기는 일이 잦아 여러 번 한다."""
    for n in range(tries):
        try:
            return pages(path, params, key, size, timeout=90)
        except NotApproved:
            raise
        except Exception:  # noqa: BLE001
            if n == tries - 1:
                raise
            time.sleep(3 * (n + 1))


def lay(old, new, days):
    """{날: 값}을 days의 순서로. 새로 받은 값이 앞의 값을 덮는다."""
    return [new.get(d, old.get(d)) for d in days]


def merge(old, got, limit=None):
    """old는 {"시작", "곳": {이름: [초미세먼지들, 미세먼지들]}}, got은 {이름: {날: (초미세먼지, 미세먼지)}}. 같은 꼴로 합친다. limit는 남길 날수."""
    was = {}
    if old:
        start = date.fromisoformat(old["시작"])
        was = {k: {start + timedelta(days=i): (a or None, b or None) for i, (a, b) in enumerate(zip(*v)) if a or b} for k, v in old["곳"].items()}
    every = {d for v in (*was.values(), *got.values()) for d in v}
    if not every:
        return None
    first, last = min(every), max(every)
    if limit:
        first = max(first, last - timedelta(days=limit - 1))
    days = [first + timedelta(days=i) for i in range((last - first).days + 1)]
    out = {}
    for k in sorted({*was, *got}):
        line = lay(was.get(k, {}), {d: v for d, v in got.get(k, {}).items() if v != (None, None)}, days)
        if any(line):
            out[k] = [[v[0] if v else None for v in line], [v[1] if v else None for v in line]]
    return {"시작": f"{first}", "곳": out}


def last_of(old):
    return date.fromisoformat(old["시작"]) + timedelta(days=len(next(iter(old["곳"].values()))[0]) - 1) if old else None


def seoul(key, old, today, fetch=get):
    """구마다의 하루 평균. 하루에 한 번 부른다. 못 받은 날은 다음 실행이 다시 받는다."""
    had = last_of(old)
    first = min(had - timedelta(days=AGAIN), today - timedelta(days=AGAIN)) if had else SEOUL_FROM
    days = [first + timedelta(days=i) for i in range((today - first).days)]
    if old:  # 앞에서 빠뜨린 날
        start, lines = date.fromisoformat(old["시작"]), [v[0] for v in old["곳"].values()]
        days = [start + timedelta(days=i) for i in range((first - start).days) if all(x[i] is None for x in lines)][-60:] + days

    def one(d):
        try:
            rows = find(parse(fetch(f"{SEOUL}/{key}/json/DailyAverageAirQuality/1/100/{d:%Y%m%d}/")), "row") or []
        except Exception:  # noqa: BLE001 — 까닭에 주소(인증키)가 섞일 수 있어 적지 않는다
            return d, None
        v = {r["MSRSTN_NM"]: (number(r.get("FPM")), number(r.get("PM"))) for r in rows if str(r.get("MSRSTN_NM")).endswith("구") and str(r.get("MSRMT_DT")) == f"{d:%Y%m%d}"}
        return d, v if len(v) >= 20 else None
    got, lost = {}, []
    with ThreadPoolExecutor(4) as pool:
        for d, v in pool.map(one, days):
            if not v:
                lost.append(d)
            for k, x in (v or {}).items():
                got.setdefault(k, {})[d] = x
    if lost:
        print(f"::warning::서울 하루 평균을 받지 못한 날 {len(lost)}일: {', '.join(map(str, lost[:5]))}")
    return sober(merge(old, got))


def sober(b):
    """기계가 잘못 잰 것으로 보이는 값을 뺀다. 확정 전 값에는 985나 6,001㎍/㎥ 같은 값이 섞여 온다. 2026년 4월 22일 금천구는 4,561㎍/㎥로 와서 서울 평균을 열 배로 올렸다.
    그날 같은 시도의 중간값에서 아주 먼 값(세 배에 더해 초미세먼지 50, 미세먼지 100이 넘음)과, 미세먼지에 들어 있는 초미세먼지가 미세먼지보다 훨씬 많은 값(1.3배에 더해 5가 넘음)이 그렇다."""
    lines = list(b["곳"].values()) if b else []
    for i, far in enumerate((50, 100)):
        for n in range(len(lines[0][i]) if lines else 0):
            v = [x[i][n] for x in lines if x[i][n] is not None]
            for x in lines if v else []:
                if x[i][n] is not None and x[i][n] > 3 * median(v) + far:
                    x[i][n] = None
    for fine, coarse in lines:
        for n, (p, q) in enumerate(zip(fine, coarse)):
            if p is not None and q is not None and p > 1.3 * q + 5:
                fine[n] = None
    return b


def settled():
    """시도마다 하루 평균 초미세먼지(확정). 2023~2025년."""
    d = pd.read_csv(PAST, usecols=["곳", "며칠 뒤", "날짜", "실제"], parse_dates=["날짜"]).dropna()
    t = d.drop_duplicates(["곳", "날짜"]).pivot(index="날짜", columns="곳", values="실제")
    t = t.reindex(pd.date_range(t.index[0], t.index[-1])).round(1)
    return {"시작": f"{t.index[0]:%Y-%m-%d}", "곳": {k: [number(x) for x in t[k]] for k in t}}


def sides(key, old, fetch=steady):
    """시도의 하루 평균(에어코리아가 낸 것). 한 번에 한 달 치가 온다."""
    got = {}
    for i, item in enumerate(("PM25", "PM10")):
        for r in fetch(STATS + "getCtprvnMesureLIst", {"returnType": "json", "itemCode": item, "dataGubun": "DAILY", "searchCondition": "MONTH"}, key, 100):
            d = date.fromisoformat(str(r["dataTime"])[:10])
            for k, name in SIDES.items():
                v = got.setdefault(name, {}).setdefault(d, [None, None])
                v[i] = number(r.get(k))
    return merge(old, {k: {d: tuple(x) for d, x in v.items()} for k, v in got.items()})


def stations(key, had, today, fetch=steady):
    """{측정소: {날: (초미세먼지, 미세먼지)}}. had는 받아 둔 마지막 날. 이틀씩 나누어 넷이 함께 받는다."""
    first = min(had, today) - timedelta(days=AGAIN) if had else today - timedelta(days=BACK)
    spans = [(first + timedelta(days=i), min(first + timedelta(days=i + 1), today - timedelta(days=1))) for i in range(0, (today - first).days, 2)]

    def one(span):
        return fetch(STATS + "getMsrstnAcctoRDyrg", {"returnType": "json", "inqBginDt": f"{span[0]:%Y%m%d}", "inqEndDt": f"{span[1]:%Y%m%d}"}, key, 1000)
    got = {}
    with ThreadPoolExecutor(4) as pool:
        for rows in pool.map(one, spans):
            for r in rows:
                v = number(r.get("pm25Value")), number(r.get("pm10Value"))
                if v != (None, None):
                    got.setdefault(r["msrstnName"], {})[date.fromisoformat(str(r["msurDt"])[:10])] = v
    return got


def tally(files, names):
    """시도마다 날마다 등급별 측정소 수 {"시작", "곳": {시도: [[[좋음, 보통, 나쁨, 매우나쁨], …](초미세먼지), […](미세먼지)]}}. 에어코리아가 시도의 하루 평균을 한 달 치만 주어, 그 앞은 이것으로 답한다."""
    start = min(date.fromisoformat(f["시작"]) for f in files.values())
    size = max((last_of(f) - start).days + 1 for f in files.values())
    out = {}
    for c, f in files.items():
        shift = (date.fromisoformat(f["시작"]) - start).days
        for k, v in f["곳"].items():
            zone, *_, kind = f["자리"].get(k, ("", "", "", ""))
            side = SIDO.get(c) if c != "12" else "광주" if names.get(zone, [""])[0].endswith("구") else "전남"
            if kind != CITY or not side:
                continue
            t = out.setdefault(side, [[[0] * 4 for _ in range(size)] for _ in EDGE])
            for i, line in enumerate(v):
                for n, x in enumerate(line):
                    if x is not None and shift + n < size:
                        t[i][shift + n][grade(x, i)] += 1
    return {"시작": f"{start}", "곳": dict(sorted(out.items()))}


def nation(key, old, folder, out, where, names, today, fetch=steady):
    """(시도의 하루 평균, 시도마다 등급별 측정소 수)를 돌려주고, 측정소의 값은 시도마다 한 파일로 쓴다. where는 now 브랜치 air.json의 「곳」, names는 ev/places.json."""
    table = sides(key, old.get("전국"), fetch)
    codes = {r[0][:2] for r in where}
    was = {c: json.loads(p.read_text(encoding="utf-8")) for c in codes if (p := folder / "dust_days" / f"{c}.json").exists()}
    got = stations(key, min((last_of(v) for v in was.values()), default=None) if len(was) == len(codes) else None, today, fetch)
    files = {}
    for c in sorted(codes):
        mine = {r[3]: r[:3] + [r[4]] for r in where if r[0][:2] == c}
        x = sober(merge(was.get(c), {k: v for k, v in got.items() if k in mine}, 730))
        if x:
            files[c] = x | {"자리": {k: v for k, v in {**was.get(c, {}).get("자리", {}), **mine}.items() if k in x["곳"]}}
            put(out / "dust_days" / f"{c}.json", files[c])
    print(f"측정소 {len(got)}곳 · 시도 {len(table['곳']) if table else 0}곳")
    return table, tally(files, names)


def put(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--old", type=Path, required=True)
    p.add_argument("--now", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    f = a.old / "dust_days.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    today, failed = now_kst().date(), 0
    out = {**old, "확정": settled()}
    if key := os.environ.get("SEOUL_KEY", "").strip():
        out["서울"] = seoul(key, old.get("서울"), today) or old.get("서울")
    if (key := os.environ.get("DATA_GO_KR_KEY", "").strip()) and a.now and (a.now / "air.json").exists() and (a.now / "places.json").exists():
        try:
            out["전국"], out["세기"] = nation(key, old, a.old, a.out, json.loads((a.now / "air.json").read_text(encoding="utf-8"))["곳"], json.loads((a.now / "places.json").read_text(encoding="utf-8")), today)
        except NotApproved:
            print("::notice::전국의 하루 평균은 활용신청 전(포털 15073855)")
        except Exception as err:  # noqa: BLE001 — 전국을 못 받아도 서울은 낸다. 까닭에 주소(인증키)가 섞이지 않게 이름만 적는다
            failed = 1
            print(f"::warning::전국의 하루 평균을 받지 못함: {type(err).__name__}" + (f" {err}"[:120] if isinstance(err, RuntimeError) else ""))  # RuntimeError의 글은 sources가 주소 없이 적은 것이다
    out = {k: v for k, v in out.items() if v}
    ends = {k: last_of(out[k]) for k in ("서울", "전국") if k in out}
    if all(d >= today - timedelta(days=1) for d in ends.values()) and ends and not failed:
        out["본 날"] = f"{today}"  # 어제 것까지 다 들어온 날에만 적는다. 없으면 다음 차례가 다시 받는다
    put(a.out / "dust_days.json", out)
    print({k: str(v) for k, v in ends.items()}, f"{(a.out / 'dust_days.json').stat().st_size / 1024:.0f}KB")
    return failed


if __name__ == "__main__":
    sys.exit(main())
