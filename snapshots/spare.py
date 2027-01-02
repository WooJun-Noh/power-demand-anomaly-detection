"""주차장 빈자리 · 도서관 열람실 남은 자리 · 민원실 대기 인원 · 인천공항 출국장 대기 시간 · 공영자전거 남은 대수의 지금 값을 골라 now 브랜치에 낸다. now.py가 부른다 [우준 결정 2026-12-27].

자료마다 전국이 한꺼번에 오지만, 값을 보내지 않으면서 0이나 옛 값을 채워 둔 곳이 많다. 그대로 내면 「만차」 「자리 많음」이 거짓이 된다.
- 주차장: 받은 때마다 비교해 값이 실제로 바뀌는 곳만 낸다(4,967곳 중 900곳쯤, 2026-12-27).
- 열람실: 그날 그 시각의 값이고, 쓰는 사람이 있었던 적이 이레 안에 있는 곳만 낸다.
- 민원실: 한 시간 안의 값만 낸다.
- 출국장: 닫은 곳에도 6분쯤의 값이 적혀 온다. 운영 시간을 함께 내어 답하는 쪽이 연 곳만 쓴다.
- 자전거: 값이 이레 안에 바뀐 대여소만 낸다. 0대로 멈춘 곳이 대전에만 197곳이다. 도시 하나가 통째로 멈추면 그 도시를 뺀다.
주차장과 열람실은 주는 쪽이 멈추면 usual.py가 배워 둔 평소 모양으로 어림해 낸다. 어림한 줄에는 맨 뒤에 [적게 잡으면, 많게 잡으면, 마지막 실제 값의 때, 그 값]이 붙는다 [우준 2027-01-02].
바뀌는 곳인지는 spare_memo.json.gz에 이어 적는다. 쌓아 둔 회차는 하루가 지나면 옮겨 가서, 자정 뒤에는 그것만으로 알 수 없다.
"""

import csv
import json
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from . import parking_more, usual

MOVES = 3  # 주차장 값이 이만큼은 바뀌어야 살아 있는 것으로 본다
QUIET = timedelta(hours=24)  # 이보다 오래 그대로면 멈춘 것으로 본다
USED = timedelta(days=7)
SIDO = {"서울": "11", "광주": "12", "전남": "12", "전라남": "12", "부산": "26", "대구": "27", "인천": "28", "대전": "30", "울산": "31", "세종": "36", "경기": "41", "충북": "43", "충청북": "43", "충남": "44", "충청남": "44",
        "경북": "47", "경상북": "47", "경남": "48", "경상남": "48", "제주": "50", "강원": "51", "전북": "52", "전라북": "52"}
SHORT = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종", "41": "경기", "43": "충북", "44": "충남", "46": "전남", "47": "경북", "48": "경남", "50": "제주", "51": "강원", "52": "전북"}


def tidy(text):
    return " ".join(str(text or "").replace("|", "/").split())


def number(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def region(text, names):
    """「경기도 수원시 팔달구 …」 → (시군구 코드, 구, 나머지 낱말). 시도가 빠졌으면 이름이 하나뿐일 때만 정한다. 모르면 None."""
    w = tidy(text).split()
    side = next((SIDO[k] for k in sorted(SIDO, key=len, reverse=True) if w and re.fullmatch(rf"{k}(?:특별자치도|특별자치시|광주통합특별시|통합특별시|특별시|광역시|도|시)?", w[0])), None)
    w = w[1:] if side else w
    if side == "36":
        return next((z for z in names if z[:2] == "36"), None), "", w
    hit = [z for z, v in names.items() if w and v[0] == w[0] and (not side or z[:2] == side)]
    if len(hit) == 1:
        gu = w[1] if len(w) > 1 and w[1] in names[hit[0]][2] else ""
        return hit[0], gu, w[1 + bool(gu):]
    hit = [z for z, v in names.items() if w and w[0] in v[2] and (not side or z[:2] == side)]  # 「동탄구 석우동」
    return (hit[0], w[0], w[1:]) if len(hit) == 1 else None


# ── 주차장 ──────────────────────────────────────────────────────

def watch(memo, rounds):
    """회차마다 값이 바뀌었는지 이어 적는다. memo: {번호: [지난 값, 바뀐 때, 바뀐 횟수, 크게 튄 횟수, 마지막으로 받은 때]}. 하루 넘게 그대로면 처음부터 다시 센다.
    값이 안 온 동안은 그대로인지 알 수 없으므로 세지 않는다. 두 시간 넘게 안 왔으면 그만큼 바뀐 때를 미룬다."""
    for at, rows in rounds:
        for r in rows:
            k, free, total = str(r.get("prk_center_id")), number(r.get(parking_more.RAW, r.get("pkfc_Available_ParkingLots_total"))), number(r.get("pkfc_ParkingLots_total"))
            if free is None or not total:
                continue
            old, when = memo.get(k), at.isoformat(timespec="minutes")
            moved = old and datetime.fromisoformat(old[1])
            if old and (gone := at - datetime.fromisoformat(old[4])) > timedelta(hours=2):
                moved += gone
            if not old or old[2] and at - moved > QUIET:
                memo[k] = [free, when, 0, 0, when]
            elif old[0] != free:
                memo[k] = [free, when, old[2] + 1, old[3] + (abs(free - old[0]) > max(.4 * total, 10)), when]
            else:
                memo[k] = [free, moved.isoformat(timespec="minutes"), old[2], old[3], when]
    return memo


def alive(m):
    """값이 살아 있나. 두 값 사이를 오가기만 하는 곳(센서가 끊겼다 붙었다 하는 곳)은 뺀다. 값이 안 온 동안은 마지막으로 받은 때로 본다."""
    return bool(m) and m[2] >= MOVES and m[3] * 5 < m[2] and still(m) <= QUIET


def still(m):
    """받은 값으로 보아 얼마나 그대로였나."""
    return datetime.fromisoformat(m[4]) - datetime.fromisoformat(m[1])


def joined(rounds, memo, now):
    """새 회차부터 거슬러 올라가며 주차장마다 가장 새 값. 서버가 느린 날은 한 회차에 일부만 온다(sources.parking).
    아는 주차장이 거의 다 모여야 낸다. 모자란 채로 내면 못 받은 동네에 「주차장이 없습니다」라고 답하게 된다. 때는 쓴 회차 가운데 가장 오래된 것."""
    got = {}
    for at, rows in reversed(rounds):
        if now - at > timedelta(hours=2):
            break
        for r in rows:
            got.setdefault(str(r.get("prk_center_id")), []).append((at, r))
        if len(got) >= .95 * len(memo):
            return at, [r for v in got.values() for t, r in v if t == v[0][0]]
    return None, []


def filled(book, now, free):
    """(값의 때들, 행들). 곳마다 한 시간 반 안에 받은 값은 그대로 두고, 더 오래된 곳은 지금 값을 어림한다. free는 남은 수를 적는 칸의 이름.
    「때」는 어림이 섞였으면 지금이고 아니면 가장 오래된 값의 때, 「받은 때」는 그대로 쓴 값 가운데 가장 오래된 것이다."""
    rows, when = [], []
    for e in book["곳"].values():
        gone = now - datetime.fromisoformat(e["때"])
        if "줄" not in e or gone > usual.LONG:
            continue
        if gone <= usual.REAL:
            when.append(datetime.fromisoformat(e["때"]))
            rows.append(e["줄"] | {free: e["값"], "받음": e["때"]})
        elif g := usual.guess(e, now):
            rows.append(e["줄"] | {free: g[0], "어림": [g[1], g[2], e["때"][:16], e["값"]]})
    say = lambda t: t.isoformat(timespec="seconds")  # noqa: E731
    old = {"받은 때": say(min(when))} if when else {}
    return {"때": say(now) if any("어림" in r for r in rows) or not when else old["받은 때"]} | old, rows


def parking(rows, memo, names, dong, near, spot, when=None):
    """[[시군구 코드, 구, 동, 이름, 주소, 전체, 빈자리], …]. 어림한 곳은 뒤에 「어림」이 붙는다.
    when을 주면 시군구마다 실제 값 가운데 가장 오래된 것의 때를 적어 준다. 원천마다 받는 때가 달라 전국에서 가장 오래된 때를 말하면 새 값도 옛것이 된다."""
    as_ev = lambda r: {"addr": r.get("prk_plce_adres"), "lat": r.get("prk_plce_entrc_la"), "lng": r.get("prk_plce_entrc_lo")}  # noqa: E731
    known, out, blank = [], [], []
    for r in rows:
        e = as_ev(r)
        if spot(e) and dong(e):
            known.append((*spot(e), dong(e)))
    for r in rows:
        free, total = number(r.get("pkfc_Available_ParkingLots_total")), number(r.get("pkfc_ParkingLots_total"))
        if free is None or not total or free > total or "관광버스전용" in str(r.get("prk_plce_nm")) or not alive(memo.get(str(r.get("prk_center_id")))):
            continue
        addr = tidy(r.get("prk_plce_adres"))
        at = region(addr, names) or region(f"{r.get('prk_plce_adres_sido') or ''} {r.get('prk_plce_adres_sigungu') or ''}", names)
        if not at:
            continue
        if when is not None and r.get("받음"):
            when[at[0]] = min(when.get(at[0], r["받음"]), r["받음"], key=datetime.fromisoformat)
        e = as_ev(r)
        out.append([at[0], at[1], dong(e), tidy(r.get("prk_plce_nm")), addr, total, max(free, 0), *([r["어림"]] if r.get("어림") else [])])
        if not out[-1][2] and spot(e):
            blank.append((out[-1], spot(e)))
    for (row, _), d in zip(blank, near([p for _, p in blank], known)):
        row[2] = d
    return sorted({json.dumps(r, ensure_ascii=False): r for r in out}.values(), key=lambda r: (r[0], r[3]))


# ── 도서관 열람실 ─────────────────────────────────────────────────

def told(r):
    try:
        return datetime.strptime(str(r.get("totDt")), "%Y%m%d%H%M%S")
    except ValueError:
        return None


def room(r):
    return f"{r.get('stdgCd')}/{r.get('pblibId')}/{r.get('rdrmId')}"


def used(memo, rounds):
    """쓰는 사람이 있었던 마지막 때. 하루 내내 0명인 곳은 값을 보내지 않는 곳일 수 있다."""
    for at, rows in rounds:
        for r in rows:
            if number(r.get("useSeatCnt")) and told(r) and abs(at.replace(tzinfo=None) - told(r)) < timedelta(hours=1):
                memo[room(r)] = at.isoformat(timespec="minutes")
    return memo


def library(rows, memo, names, now):
    """[[시군구 코드, 도서관, 열람실, 전체, 남은 자리], …]. 어림한 곳은 뒤에 「어림」이 붙는다."""
    out, seen, bare = [], set(), now.replace(tzinfo=None)
    for r in rows:
        total, busy, free, t = number(r.get("tseatCnt")), number(r.get("useSeatCnt")), number(r.get("rmndSeatCnt")), told(r)
        if r.get("어림"):
            busy, t = (total or 0) - (free or 0), bare
        at = region(r.get("lclgvNm"), names)
        last = memo.get(room(r))
        if not total or busy is None or free is None or not 0 <= free <= total or not at or not t or bare - t > timedelta(minutes=90) or not last or now - datetime.fromisoformat(last) > USED:
            continue
        name = tidy(r.get("pblibNm"))
        same = (r.get("stdgCd"), r.get("pblibId"), total, busy, free)
        if busy and same in seen:  # 한 방의 값을 「일반석」 「장애인석」에 똑같이 적어 보내는 곳이 있다. 더하면 두 번 센다
            continue
        seen.add(same)
        out.append([at[0], name, tidy(r.get("rdrmNm")) or "열람실", total, free, *([r["어림"]] if r.get("어림") else [])])
    return sorted(out)


# ── 민원실 ──────────────────────────────────────────────────────

def hall(r):
    """부르는 이름. 「남구청」은 여러 곳이라 시도를 붙이고, 「경기도 안양시」는 「경기 안양시청」으로 고친다."""
    name, side = tidy(r.get("csoNm")), SHORT.get(str(r.get("stdgCd"))[:2], "")
    if re.search(r"(?:특별자치도|특별시|광역시)청$", name):
        return name
    name = re.sub(r"^\S+(?:특별시|광역시|도) ", "", name)
    name = re.sub(r"특례시청$", "시청", name)
    return f"{side} {name}" + ("청" if re.fullmatch(r"\S+[시군구]", name) else "")


def office(rows, names, now):
    """{곳: [[시군구나 시도 코드, 이름], …], 창구: [[이름, 업무, 기다리는 사람], …]}. 곳은 이레 안에 값을 보낸 민원실, 창구는 한 시간 안의 값."""
    halls, desks, bare = {}, defaultdict(int), now.replace(tzinfo=None)
    for r in rows:
        t, wait, name = told(r), number(r.get("wtngCnt")), hall(r)
        if not t or bare - t > timedelta(days=7):
            continue
        code, bits = str(r.get("stdgCd")), name.split()
        side = "12" if code[:2] in ("29", "46") else code[:2]
        at = region(f"{bits[0]} {re.sub('청$', '', bits[1])}", names) if len(bits) > 1 else None
        halls[name] = at[0] if at else side
        if bare - t <= timedelta(hours=1) and wait is not None and 0 <= wait < 300:
            task = re.sub(r"\s*\(\d[^)]*창구\)|^\d+\.\s*", "", tidy(r.get("taskNm"))).replace("가압관계", "가족관계").replace("•", ", ") or "그 밖의 업무"
            key = (name, task)  # 같은 업무를 보는 창구 여럿이 한 줄에서 기다리면 같은 수가 되풀이된다
            desks[key] = max(desks[key], wait)
    return {"곳": sorted([z, n] for n, z in halls.items()), "창구": [[n, t, w] for (n, t), w in desks.items()]}


# ── 인천공항 출국장 ────────────────────────────────────────────────

LANE = {"E": "동편", "W": "서편"}


def gates(rounds, now):
    """[[터미널, 출국장, 줄, 기다리는 분, 운영 시간], …]. 출국장 몇 곳이 한두 회차씩 빠져서 온다. 앞 회차에 있던 곳이 빠졌으면 기다리는 분을 비워 두어, 없는 곳처럼 보이지 않게 한다. 「60+」는 60으로 적는다. 사람 수는 2터미널이 줄마다 같은 수를 보내 뜻이 분명하지 않아 내지 않는다."""
    out, bare = {}, now.replace(tzinfo=None)
    for i, r in ((i, r) for i, (_, rows) in enumerate(reversed(rounds)) for r in rows):
        at, wait = re.fullmatch(r"DG(\d)_([A-Z])", str(r.get("gateId"))), number(str(r.get("waitTime")).rstrip("+"))
        try:
            t = datetime.strptime(str(r.get("occurtime")), "%Y%m%d%H%M%S")
        except ValueError:
            continue
        if at and wait is not None and 0 <= wait <= 600 and bare - t <= timedelta(hours=1 + i):  # 앞 회차는 두 시간 안의 것만 온다
            hours = tidy(r.get("operatingTime"))
            key = (int(r["terminal"][1]), int(at[1]), LANE.get(at[2], at[2]))
            out.setdefault(key, [*key, None if i else wait, hours if re.fullmatch(r"\d\d:\d\d~\d\d:\d\d", hours) else ""])
    return [out[k] for k in sorted(out)]


# ── 공영자전거 ───────────────────────────────────────────────────

TOWNS = Path(__file__).parent / "bike_towns.csv"
DEPOT = re.compile(r"운영\s*센터|누비자중앙센터|^도담동_어울링센터$|펌웨어")  # 빌릴 수 없는 자전거를 모아 둔 곳
STILL = {True: timedelta(hours=3), False: timedelta(hours=24)}  # 큰 도시(300곳 이상)는 밤에도 반 시간마다 어딘가 바뀐다


def stop(r):
    return f"{r.get('lcgvmnInstCd')}/{r.get('rntstnId')}"


def ridden(memo, rounds):
    """대여소마다 [지난 값, 바뀐 때]. 한 번도 안 바뀌었으면 바뀐 때는 빈 글자."""
    for at, rows in rounds:
        for r in rows:
            k, n = stop(r), number(r.get("bcyclTpkctNocs"))
            if n is not None and (k not in memo or memo[k][0] != n):
                memo[k] = [n, at.isoformat(timespec="minutes") if k in memo else ""]
    return memo


def bikes(rows, memo, names, at, near, spot):
    """[[시군구 코드, 구, 동, 대여소, 남은 자전거], …]"""
    with open(TOWNS, encoding="utf-8") as f:
        towns = {r["대여소"]: (r["시군구"], r["구"], r["동"]) for r in csv.DictReader(f)}
    where = lambda r: spot({"lat": r.get("lat"), "lng": r.get("lot")})  # noqa: E731
    size, last = defaultdict(int), defaultdict(str)
    for r in rows:
        city = r.get("lcgvmnInstCd")
        size[city] += 1
        last[city] = max(last[city], memo.get(stop(r), [0, ""])[1])
    out, blank = [], []
    for r in rows:
        city, n, moved, name = r.get("lcgvmnInstCd"), number(r.get("bcyclTpkctNocs")), memo.get(stop(r), [0, ""])[1], tidy(r.get("rntstnNm"))
        if n is None or n < 0 or not moved or at - datetime.fromisoformat(moved) > USED or at - datetime.fromisoformat(last[city]) > STILL[size[city] >= 300] or DEPOT.search(name):
            continue
        name = re.sub(r"^\d+\s*\.\s*", "", re.sub(r"^\S+[동읍면원]_", "", name)).replace("_", " ")
        out.append([*towns.get(stop(r), ("", "", "")), name, n])
        if not out[-1][0] and where(r):
            blank.append((out[-1], where(r)))
    known = [(*where(r), towns[stop(r)]) for r in rows if stop(r) in towns and where(r)] if blank else []
    for (row, _), t in zip(blank, near([p for _, p in blank], known)):
        row[:3] = t or row[:3]
    return sorted(r for r in out if r[0] in names)


# ── 내기 ────────────────────────────────────────────────────────

FILES = {"parking": "parking.json", "library_seat": "library.json", "office_queue": "office.json", "departure_queue": "airport.json", "bike": "bike.json"}
MEMO = "spare_memo.json.gz"
FREE = {"parking": "pkfc_Available_ParkingLots_total", "library_seat": "rmndSeatCnt"}


def build(root, out, now, names, recent, write, load, dong, near, spot):
    """파일들을 새로 쓴다. 두 시간 안에 받은 것이 없으면 파일을 지워 지난 값을 남기지 않는다. 낸 줄 수를 돌려준다.
    주차장과 열람실은 끊겨도 사흘까지는 어림한 값을 낸다. 배워 둔 모양(usual/)이 없으면 예전처럼 온전한 회차만 쓴다."""
    memo, done = load(out / MEMO) or {}, {}
    for name, file in FILES.items():
        m = memo.setdefault(name, {"때": "", "값": {}})
        since = datetime.fromisoformat(m["때"]) if m["때"] else now - timedelta(days=2)
        rounds = recent(root, name, min(since, now - timedelta(hours=2)))
        fresh = [x for x in rounds if x[0] > since]
        book = usual.load(root, name) if name in usual.READ else None
        if name == "parking":
            if m["때"]:  # 마지막으로 받은 때를 적지 않던 기록(2027-01-02 앞)
                m["값"] = {k: v if len(v) > 4 else [*v, m["때"][:16] + m["때"][19:]] for k, v in m["값"].items()}
            if book:
                fresh = [x for x in parking_more.merged(rounds, lambda k: recent(root, k, min(since, now - timedelta(hours=2))), book["곳"]) if x[0] > since]
            watch(m["값"], fresh)
            m["값"] = {k: v for k, v in m["값"].items() if v[2] == 0 or still(v) <= QUIET * 2}
        elif name == "library_seat":
            used(m["값"], fresh)
            m["값"] = {k: t for k, t in m["값"].items() if now - datetime.fromisoformat(t) <= USED}
        elif name == "bike":
            ridden(m["값"], fresh)
        if fresh:
            m["때"] = max(x[0] for x in fresh).isoformat(timespec="seconds")
        stopped = not rounds or now - rounds[-1][0] > timedelta(hours=2)
        if names and book and (name == "parking" or stopped):
            (times, rows), when = filled(book, now, FREE[name]), {}
            got = parking(rows, m["값"], names, dong, near, spot, when) if name == "parking" else library(rows, m["값"], names, now)
            if got:
                write(out / file, {**times, **({"시군구마다": when} if when else {}), "곳": got, "어긋남(%)": usual.missed(book, name)})
                done[name] = len(got)
                continue
        if not names or stopped:
            (out / file).unlink(missing_ok=True)
            done[name] = 0
            continue
        at, rows = joined(rounds, m["값"], now) if name == "parking" else rounds[-1]
        if not at:
            (out / file).unlink(missing_ok=True)
            done[name] = 0
            continue
        got = {"parking": lambda: parking(rows, m["값"], names, dong, near, spot), "library_seat": lambda: library(rows, m["값"], names, now), "office_queue": lambda: office(rows, names, now),
               "departure_queue": lambda: gates(rounds, now), "bike": lambda: bikes(rows, m["값"], names, at, near, spot)}[name]()
        write(out / file, {"때": at.isoformat(timespec="seconds"), **(got if isinstance(got, dict) else {"곳": got})})
        done[name] = len(got["창구"] if isinstance(got, dict) else got)
    write(out / MEMO, memo)
    return done
