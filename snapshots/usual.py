"""자료를 주는 쪽이 멈췄을 때 지금 값을 어림하는 데 쓸 「평소 모양」. 주차장과 도서관 열람실처럼 곳마다 전체와 남은 수가 오는 자료에 쓴다 [우준 2027-01-02].

    python -m snapshots.usual --root live      # 새 회차로 평소 모양을 배움(collect 다음, archive 앞)

곳마다 평일과 쉬는 날로 나눠 시각별 평균을 적어 두고, 어림할 때는
    평소 값(지금 시각) + (마지막 실제 값 - 그때의 평소 값) × exp(-지난 시간 / 12시간)
으로 셈한다. 끊긴 지 얼마 안 됐으면 마지막 값에, 오래됐으면 평소 값에 가까워진다.
지금 들어온 다른 곳들이 평소와 얼마나 다른지로 나머지를 고치는 길은 나아지지 않아 버렸다(snapshots/README.md의 「어림」).

어림한 값은 원자료(live/)에 쌓지 않는다. 이 파일도 실제 값으로만 배운다. 쌓는 곳은 비공개 저장소의 usual/<원천>.json.gz이다.
끊겼던 곳의 실제 값이 다시 오면 그때 냈을 어림과 비교해 「성적」에 적는다. 그래서 얼마나 맞는지를 늘 잰 값으로 말할 수 있다.
"""

import argparse
import functools
import gzip
import itertools
import json
import math
import re
import subprocess
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import store

KST = timezone(timedelta(hours=9))
FADE = 12  # 시간. 마지막 값의 힘이 이만큼 지나면 1/e로 준다. 3~48시간을 견주어 고름
KEEP = 12  # 시각마다 이 횟수쯤의 평균. 철이 바뀌면 따라간다
REAL = timedelta(minutes=90)  # 이 안에 받은 값은 어림하지 않고 그대로 쓴다
LONG = timedelta(days=3)  # 이보다 오래 끊기면 어림하지 않는다. 사흘까지만 재 봤다
AGES = [3, 6, 12, 24, 48, 72]  # 성적을 나누는 지난 시간(시간)
WIDE, FLOOR = 2, .05  # 폭. 실제 값이 열에 여덟은 들도록 고름
DAYS = 14  # 처음 만들 때 거슬러 배우는 날


def number(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


def parking(r, at):
    return str(r.get("prk_center_id")), number(r.get("pkfc_Available_ParkingLots_total")), number(r.get("pkfc_ParkingLots_total"))


def library(r, at):
    """받은 때와 한 시간 반 넘게 어긋난 값은 그날의 값이 아니라 배우지 않는다."""
    try:
        new = abs(at.replace(tzinfo=None) - datetime.strptime(str(r.get("totDt")), "%Y%m%d%H%M%S")) <= timedelta(minutes=90)
    except ValueError:
        new = False
    return f"{r.get('stdgCd')}/{r.get('pblibId')}/{r.get('rdrmId')}", number(r.get("rmndSeatCnt")) if new else None, number(r.get("tseatCnt"))


# 원천마다 (곳의 번호, 남은 수, 전체)를 읽는 법과, 값이 안 올 때도 이름과 자리를 알 수 있게 함께 적어 두는 칸.
# 공영자전거는 어림이 마지막 값보다 나을 것이 없어 넣지 않는다(평균 9대에서 3대쯤 어긋남)
READ = {"parking": parking, "library_seat": library}
ROW = {"parking": ("prk_center_id", "prk_plce_nm", "prk_plce_adres", "prk_plce_adres_sido", "prk_plce_adres_sigungu", "prk_plce_entrc_la", "prk_plce_entrc_lo", "pkfc_ParkingLots_total"),
       "library_seat": ("stdgCd", "lclgvNm", "pblibId", "pblibNm", "rdrmId", "rdrmNm", "tseatCnt")}


@functools.cache
def rest(day):
    """쉬는 날이면 1. 공휴일 꾸러미가 없으면 주말만 본다."""
    if day.weekday() >= 5:
        return 1
    try:
        import holidays
    except ImportError:
        return 0
    return int(day in holidays.country_holidays("KR", years=day.year))


def usual(e, at):
    """그 시각의 평소 값과 평소 벗어나는 폭. 같은 갈래의 날이 적으면 다른 갈래를 섞는다. 배운 것이 없으면 None."""
    k = rest(at.date())
    x = at.hour + at.minute / 60 - .5
    lo, w = math.floor(x), x - math.floor(x)
    out = []
    for h, share in ((lo % 24, 1 - w), ((lo + 1) % 24, w)):
        (m, d, n), (m2, d2, n2) = (e["꼴"][k * 24 + h], e["꼴"][(1 - k) * 24 + h])
        n2 = min(n2, 1)
        if n + n2:
            out.append((share, (m * n + m2 * n2) / (n + n2), (d * n + d2 * n2) / (n + n2)))
    total = sum(s for s, _, _ in out)
    return (sum(s * m for s, m, _ in out) / total, sum(s * d for s, _, d in out) / total) if total > 0 else None


def guess(e, at):
    """(어림한 수, 적게 잡으면, 많게 잡으면). 어림할 수 없으면 None. e는 한 곳의 기록."""
    if "꼴" not in e:
        return None
    now, then = usual(e, at), usual(e, datetime.fromisoformat(e["때"]))
    if not now or not then:
        return None
    left = math.exp(-(at - datetime.fromisoformat(e["때"])).total_seconds() / 3600 / FADE)
    v = min(max(now[0] + (e["값"] - then[0]) * left, 0), e["전체"])
    wide = WIDE * max(now[1], then[1]) * (1 - left / 2) + FLOOR * e["전체"] + .5
    return round(v), max(math.floor(v - wide), 0), min(math.ceil(v + wide), e["전체"])


def file(root, name):
    return Path(root) / "usual" / f"{name}.json.gz"


def load(root, name):
    path = file(root, name)
    return json.loads(gzip.decompress(path.read_bytes())) if path.exists() else None


def learn(book, name, rounds):
    """회차들을 오래된 것부터 배운다. book: {"때", "곳": {번호: {"값", "전체", "때", "꼴", "줄"}}, "성적": {시간: [수, 어긋난 비율의 합, 폭 안에 든 수]}}"""
    spots, marks = book.setdefault("곳", {}), book.setdefault("성적", {})
    for at, rows in rounds:
        k, when = rest(at.date()) * 24 + at.hour, at.isoformat(timespec="minutes")
        for r in rows:
            key, free, total = READ[name](r, at)
            if free is None or not total or not 0 <= free <= total:
                continue
            e = spots.get(key)
            if e is None:
                spots[key] = {"값": free, "전체": total, "때": when}
                continue
            if "꼴" not in e:
                if e["값"] == free:  # 한 번도 안 바뀐 곳은 값을 보내지 않는 곳일 수 있어 배우지 않는다
                    e["때"] = when
                    continue
                e["꼴"] = [[0, 0, 0] for _ in range(48)]
            gone = at - datetime.fromisoformat(e["때"])
            if REAL < gone <= LONG and (g := guess(e, at)):
                age = str(next(a for a in AGES if gone <= timedelta(hours=a)))
                m = marks.setdefault(age, [0, 0, 0])
                m[0], m[1], m[2] = m[0] + 1, round(m[1] + abs(g[0] - free) / total, 4), m[2] + (g[1] <= free <= g[2])
            b = e["꼴"][k]
            n = min(b[2] + 1, KEEP)
            b[1] = round(b[1] + (abs(free - b[0]) - b[1]) / max(n - 1, 1), 2) if b[2] else 0
            b[0], b[2] = round(b[0] + (free - b[0]) / n, 2), n
            e.update(값=free, 전체=total, 때=when, 줄={k: r[k] for k in ROW[name] if r.get(k) is not None})
        book["때"] = at.isoformat(timespec="seconds")
    return book


TRIED = {"parking": 10, "library_seat": 7}  # 2026-12-28~2027-01-02의 값을 1.5~72시간 가려 두고 어림해 본 평균(%). 시험은 snapshots/README.md의 「어림」


def missed(book, name):
    """어림이 실제와 얼마나 달랐나. 전체 자리에 대한 비율(%)의 평균. 세 시간 넘게 끊겼다가 이어진 값이 1,000번 넘게 쌓이면 그것으로, 아니면 미리 재 둔 값으로."""
    v = [m for a, m in book.get("성적", {}).items() if int(a) > 3]
    n = sum(m[0] for m in v)
    return round(sum(m[1] for m in v) / n * 100) if n >= 1000 else TRIED[name]


def told(path):
    """한 파일의 회차들. [(받은 때, 행들)]"""
    return [(datetime.fromisoformat(t), [r for _, r in v]) for t, v in itertools.groupby(store.read(path), key=lambda x: x[0])]


# ── 같은 주차장을 재는 다른 자료 ─────────────────────────────────────

def flat(text):
    return re.sub(r"\s", "", str(text or ""))


def airports(rounds, spots):
    """한국공항공사의 공항 주차장 회차를 교통안전공단 자료의 꼴로 바꾼다. 이름이 같은 21곳의 값이 전체 자리의 0.3%까지 같았다(3,021번 비교, 2026-12-26~30).
    이름을 모르는 곳은 넘어간다. 무안과 양양은 값이 멈춰 있는데, 교통안전공단 자료에 없어 저절로 빠진다."""
    by = {flat(e["줄"].get("prk_plce_nm")): e["줄"] for e in spots.values() if "줄" in e and "공항" in e["줄"].get("prk_plce_nm", "")}
    out = []
    for at, rows in rounds:
        got = []
        for r in rows:
            row, full, stay = by.get(flat(r.get("aprKor")) + flat(r.get("parkingAirportCodeName"))), number(r.get("parkingFullSpace")), number(r.get("parkingIstay"))
            if row and full and stay is not None and number(row.get("pkfc_ParkingLots_total")) == full:
                got.append(row | {"pkfc_Available_ParkingLots_total": max(full - stay, 0)})
        if got:
            out.append((at, got))
    return out


def rounds_of(name, files, book):
    """원천의 회차 파일들을 시각 순서로. 주차장은 공항공사 회차를 섞는다. files는 원천 이름을 주면 파일 경로들을 주는 함수."""
    out = [x for f in files(name) for x in told(f)]
    if name == "parking":
        out += airports([x for f in files("airport_parking") for x in told(f)], book.get("곳", {}))
    return sorted(out, key=lambda x: x[0])


def update(root, past=lambda name, day: [], now=None):
    """새 회차만 배운다. 처음이면 지난 날들(past가 주는 하루 파일)부터 배운다. 배운 회차의 수를 돌려준다."""
    done, now = {}, now or datetime.now(KST)
    for name in READ:
        book = load(root, name)
        todo = []
        if not book:
            book = {}
            for n in range(DAYS, 0, -1):
                todo.append(functools.partial(past, day=f"{now - timedelta(days=n):%Y-%m-%d}"))
        todo.append(lambda source: sorted((Path(root) / "live" / source).glob("*/*.jsonl.gz")))
        count = 0
        for files in todo:
            since = datetime.fromisoformat(book["때"]) if book.get("때") else None
            new = [x for x in rounds_of(name, files, book) if not since or x[0] > since]
            learn(book, name, new)
            count += len(new)
        path = file(root, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(book, ensure_ascii=False, separators=(",", ":")).encode(), 9, mtime=0))
        done[name] = count
    return done


def fetch(folder):
    """지난 하루 파일을 릴리스에서 받는 함수. 없는 날은 빈 목록."""
    def past(name, day):
        file = Path(folder) / f"{name}_{day}.jsonl.gz"
        got = file.exists() or subprocess.run(["gh", "release", "download", f"snapshots-{day[:7]}", "--pattern", file.name, "--dir", str(folder)], capture_output=True).returncode == 0
        return [file] if got else []
    return past


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--root", default="live")
    a = p.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        done = update(a.root, fetch(tmp))
    for name, n in done.items():
        book = load(a.root, name)
        said = " · ".join(f"{h}시간까지 {m[1] / m[0]:.0%} 어긋남(폭 안 {m[2] / m[0]:.0%}, {m[0]:,}번)" for h, m in sorted(book["성적"].items(), key=lambda x: int(x[0])))
        print(f"{name}: 새 회차 {n} · 모양을 아는 곳 {sum('꼴' in e for e in book['곳'].values()):,}" + (f" · 끊겼다 이어진 값과 비교: {said}" if said else ""))


if __name__ == "__main__":
    main()
