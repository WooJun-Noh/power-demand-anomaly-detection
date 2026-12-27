"""「수원에 빈 주차장 있어?」 「도서관에 자리 있어?」 「구청 민원실 얼마나 기다려?」에 답한다. 값은 now 브랜치(snapshots/spare.py)의 것이다.

값을 실시간으로 보내는 곳이 많지 않다. 물은 동네에 없으면 없다고 먼저 말하고, 가장 가까운 범위에서 값이 있는 곳을 알린다.
"""

import re
from datetime import datetime, timedelta

import holidays

from .easy import LIVE_ASKS
from .left import lead
from .live import LATER, PAST, SIDO, _ok, clock, eun, find, late, unread
from .money import _bar, _ga, _no, _table

PARK = r"주차(?!\s*(?:요금|비))(?:장|타워|빌딩|공간|난)?"
READ = r"도서관|열람실|독서실|자습실"
HALL = r"민원실|민원\s*창구|민원|구청|시청|군청|도청|여권"
SEAT = r"자리|좌석|빈|비[었어]\w*|남[은아았]\w*|여유\w*|붐\w*|혼잡\w*|앉\w*|꽉|만석|만차|널널\w*|한산\w*|몇\s*석|사람\s*많\w*|북적\w*|지금|현재"
WAIT = r"기다\w*|대기\w*|줄|붐\w*|혼잡\w*|한산\w*|한가\w*|사람\s*많\w*|북적\w*|밀[렸려리]\w*|오래\s*걸\w*"
NEAR = r"근처|주변|가까운|여기|우리\s*(?:동네|집)|내\s*위치"
TALK = r"지금|현재|실시간|방금|오늘|데|곳|개|자리|좌석|공영|공간|추천\w*|찾아\w*|어디\w*|동네|근처|주변|가까운|시내|지역|사람|명|수|정도|상황|현황|정보|조금|몇|할|수|이용|가능\w*|시립|구립|공공|무료|구|시|동|공부\w*|갈|가면|가도|댈|대도|세울|창구|번호|업무|시간|동안|대|면|석|층|빈|제일|가장|많\w*|적\w*"
PARK_BY = "한국교통안전공단 주차정보"
READ_BY = "행정안전부, 한국지역정보개발원 공공도서관 열람실 실시간 정보"
HALL_BY = "행정안전부, 한국지역정보개발원 민원실 이용 현황 실시간 정보"
FAIL = "지금 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
NOTFREE = "빈자리 수가 실제로 바뀌는 주차장만 셌습니다. 요금과 운영 시간은 자료에 없습니다."


class Asked:
    """질문이 말한 곳. 코드들(시군구 또는 시도의 앞자리), 구, 동, 남은 말."""

    def __init__(self, q, names):
        self.names = names
        self.side, at, spots, rest, self.lost = find(q, names)
        self.rest = rest
        size = {}
        for z, _, n in spots or ():
            size[z] = size.get(z, 0) + n
        big = sorted(size, key=lambda z: -size[z])
        if len(big) > 1 and size[big[0]] >= 4 * size[big[1]]:  # 「송도」는 포항보다 인천으로 본다(충전기 답과 같은 기준)
            big = big[:1]
        self.dongs = {(z, d) for z, d, _ in spots or () if z in big}
        self.at = at or sorted({(z, "") for z, _ in self.dongs})
        self.any = bool(self.side or self.at)

    def full(self, z, gu=""):
        return f"{SIDO.get(z[:2], '')} {self.names[z][0]} {gu}".strip().replace("세종 세종시", "세종시")

    def where(self):
        if self.dongs:
            z = self.at[0][0]
            return f"{self.full(z)} {', '.join(sorted(d for x, d in self.dongs if x == z))}"
        return self.full(*self.at[0]) if self.at else SIDO[self.side] if self.side else "전국"


def fresh(files, name, now):
    d = files.get(name) if files else None
    if not d:
        return None, None
    t = datetime.fromisoformat(d["때"]).replace(tzinfo=None)
    return (d, t) if now - t < timedelta(hours=3) else (None, None)


def ahead(q, what):
    if re.search(rf"{PAST}|{LATER}|이따|나중|늘었|줄었|증가", q):
        return _no(f"{what} 지금 값만 답할 수 있습니다. 지난 기록과 앞날은 답하지 않습니다.")


def one_place(a, zones):
    """이름이 같은 곳이 여럿이면 값이 있는 곳으로 좁힌다. 그래도 여럿이면 되묻는 답."""
    if len({z for z, _ in a.at}) > 1:
        have = [x for x in a.at if x[0] in zones]
        if len({z for z, _ in have}) != 1:
            many = sorted(a.full(*x) for x in have or a.at)
            return _no(f"이름이 같은 곳이 여럿입니다({', '.join(many[:5])}{' 등' if len(many) > 5 else ''}). 시나 도 이름을 함께 적어 주세요.")
        a.at = have
        a.dongs = {x for x in a.dongs if x[0] == have[0][0]}


def named(words, rows, text):
    """남은 말이 이름에 들어 있는 줄만. 쓴 말도 함께 돌려준다."""
    hit = []
    for w in words:
        k = re.sub(rf"(?:{PARK}|도서관|열람실)+$", "", w)
        got = [r for r in rows if len(k) > 1 and k in text(r).replace(" ", "")]
        if got:
            rows, hit = got, hit + [w]
    return (rows, hit) if hit else ([], [])


def lost_no(a):
    if a.lost:
        return _no(f"{SIDO[a.side] + '에서 ' if a.side else ''}「{a.lost}」{eun(a.lost)[len(a.lost):]} 찾지 못했습니다. 시, 구, 동 이름을 다시 확인해 주세요.")


def parking(q, files, now):
    if not re.search(PARK, q) or re.search(r"집값|아파트|전세|매매|단속|위반|딱지|세대", q):
        if re.search(r"주차\s*(?:요금|비)", q):
            return _no("주차 요금 자료는 없습니다. 주차장에 지금 빈자리가 있는지는 답할 수 있습니다.")
        return None
    if re.search(r"요금|가격|비용|얼마(?!나)|무료|싼|비싼|할인", q):
        return _no("주차 요금 자료는 없습니다. 주차장에 지금 빈자리가 있는지는 답할 수 있습니다.")
    if no := ahead(q, "주차장은"):
        return no
    names = files.get("ev/places.json") if files else None
    d, t = fresh(files, "parking.json", now)
    if not d or not names:
        return _no(FAIL)
    rows = d["곳"]
    q2 = re.sub(r"인천\s*(?:국제\s*)?공항", "인천국제공항", re.sub(r"김포\s*공항", "김포국제공항", re.sub(r"(제주|김해|청주|대구)\s*공항", r"\1국제공항", q)))
    q2 = re.sub(r"제?\s*([12])\s*(?:여객\s*)?터미널", r" T\1 ", q2)
    a = Asked(re.sub(PARK, " 주차장 ", q2), names)
    left = unread(a.rest, rf"{PARK}|{SEAT}|{TALK}|차")
    if no := one_place(a, {r[0] for r in rows}):
        return no
    inside = lambda r: (not a.side or r[0][:2] == a.side) and (not a.at or any(r[0] == z and (not g or r[1] == g) for z, g in a.at))  # noqa: E731
    v = [r for r in rows if inside(r)]
    pick, hit = named(left, v, lambda r: r[3] + r[4])
    left = [w for w in left if w not in hit]
    front, none = late(t, now, 60), ""
    where = a.where()
    if hit:
        v, where = pick, (f"{where} 「{', '.join(hit)}」" if a.any else f"「{', '.join(hit)}」")
    elif not a.any:
        if no := lost_no(a):
            return no
        if re.search(NEAR, q) and not left:
            return _no("어느 동네인지 알 수 없습니다. 휴대폰의 위치는 쓰지 않으니 동네 이름을 넣어 물어보세요. 예: 「수원에 빈 주차장 있어?」")
        if left:
            return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 찾지 못했습니다. 시, 구, 동이나 주차장 이름으로 물어보세요. 예: 「수원에 빈 주차장 있어?」")
        return board_all(rows, names, t, now, front)
    elif a.lost:
        return lost_no(a)
    elif a.dongs:
        here = [r for r in v if (r[0], r[2]) in a.dongs]
        if here:
            v = here
        else:
            none, where = where, a.full(*a.at[0])
    if not v:
        side = [r for r in rows if r[0][:2] == (a.at[0][0][:2] if a.at else a.side)]
        text = f"{none or where}에는 빈자리를 실시간으로 알려 주는 주차장이 없습니다."
        if side and a.at:
            count = {}
            for r in side:
                count[r[0]] = count.get(r[0], 0) + 1
            top = sorted(count, key=lambda z: -count[z])[:3]
            text += f" {SIDO[a.at[0][0][:2]]}에서는 {', '.join(names[z][0] for z in top)}에 있는 주차장을 알려 드릴 수 있습니다."
        return _no(text)
    v = sorted(v, key=lambda r: -r[6])
    n, free, total = sum(r[6] > 0 for r in v), sum(r[6] for r in v), sum(r[5] for r in v)
    text, stamp = (f"{none}에는 빈자리를 실시간으로 알려 주는 주차장이 없습니다. " if none else ""), f"({clock(t, now)} 기준)"
    if len(v) == 1:
        r = v[0]
        text += f"{'가까운 ' + where + '의 ' if none else ''}「{r[3]}」에는 " + (f"지금 {r[5]:,}자리 가운데 {r[6]:,}자리가 비어 있습니다{stamp}." if r[6] else f"지금 빈자리가 없습니다{stamp}. 모두 {r[5]:,}자리입니다.") + (f" 주소는 {r[4]}입니다." if r[4] else "")
    elif n:
        text += f"{where}에는 지금 빈자리가 있는 주차장이 {n}곳 있습니다{stamp}."
        text += " " + ", ".join(f"「{r[3]}」에 {r[6]:,}자리" for r in v[:3] if r[6]) + _tail(sum(r[6] > 0 for r in v[:3]))
        text += f" 값을 알려 주는 {len(v)}곳을 모두 합치면 {total:,}자리 가운데 {free:,}자리가 비어 있습니다."
    else:
        text += f"{where}에서 값을 알려 주는 주차장 {len(v)}곳에는 지금 빈자리가 없습니다{stamp}."
    text += f" {NOTFREE}" + (" 가는 동안 찰 수 있습니다." if n else "")
    lines = _table(["주차장", "빈자리", "전체", "주소"], [(r[3], f"{r[6]:,}", f"{r[5]:,}", r[4] or "-") for r in v[:20]])
    return _ok(lead(left) + front + text, f"{where}의 주차장 빈자리", PARK_BY, lines, [_bar("지금 비어 있는 자리", "자리", [(r[3], r[6]) for r in v[:8]])] if n > 1 else [], LIVE_ASKS)


def _tail(n):
    return "가 비어 있습니다." if n == 1 else "가 비어 있어 가장 여유가 있습니다."


def board_all(rows, names, t, now, front):
    v = by_side(rows)
    n, free = sum(r[6] > 0 for r in rows), sum(r[6] for r in rows)
    text = f"전국에는 지금 빈자리가 있는 주차장이 {n:,}곳 있고, 빈자리는 모두 {free:,}자리입니다({clock(t, now)} 기준). 빈자리가 가장 많은 곳은 {v[0][0]}({v[0][1]:,}자리)이고, 그다음은 {v[1][0]}({v[1][1]:,}자리)입니다. {NOTFREE} 시, 구, 동 이름을 넣어 물어보면 어느 주차장이 비었는지 알려 드립니다."
    return _ok(front + text, "전국의 주차장 빈자리", PARK_BY, _table(["곳", "빈자리", "전체", "주차장"], [(k, f"{f:,}", f"{s:,}", f"{c}곳") for k, f, s, c in v]), [_bar("지금 비어 있는 자리", "자리", [(r[0], r[1]) for r in v[:8]])], LIVE_ASKS)


def by_side(rows):
    out = {}
    for r in rows:
        x = out.setdefault(SIDO.get(r[0][:2], "그 밖"), [0, 0, 0])
        x[0] += r[6]
        x[1] += r[5]
        x[2] += 1
    return sorted(([k, *x] for k, x in out.items()), key=lambda r: -r[1])


# ── 도서관 열람실 ─────────────────────────────────────────────────

def groups(rows):
    """도서관마다 열람실을 더한다. [[시군구 코드, 이름, 전체, 남은 자리, 열람실들], …] 남은 자리가 많은 것부터."""
    out = {}
    for z, name, room, total, free in rows:
        x = out.setdefault((z, name), [z, name, 0, 0, []])
        x[2] += total
        x[3] += free
        x[4].append((room, total, free))
    return sorted(out.values(), key=lambda x: -x[3])


HOURS = " 문 여는 시간은 자료에 없습니다."


def library(q, files, now):
    if not re.search(READ, q) or not re.search(rf"{SEAT}|있어|있나|공부", q) or re.search(r"집|아파트|많은\s*(?:동네|곳|구|시|동)|몇\s*(?:곳|개)|(?<!\d)책|대출", q):
        return None
    if no := ahead(q, "도서관 자리는"):
        return no
    names = files.get("ev/places.json") if files else None
    d, t = fresh(files, "library.json", now)
    if not d or not names:
        return _no(FAIL)
    v, flat = groups(d["곳"]), q.replace(" ", "")
    stem = lambda n: re.sub(r"\s|도서관$|^\S{2}시립|^\S{2}구립", "", n)  # noqa: E731
    said = [x for x in v if len(stem(x[1])) > 1 and re.search(rf"(?<!국립)(?<!국회){re.escape(stem(x[1]))}(?:시립|구립)?(?:도서관|열람실)", flat)]
    said = [x for x in said if len(stem(x[1])) == max(len(stem(y[1])) for y in said)]
    q2 = re.sub("|".join([re.escape(stem(x[1])) + r"\s*(?=도서관|열람실)" for x in said] or ["(?!)"]), " ", q)
    a = Asked(re.sub(rf"({READ})", r" \1 ", q2), names)
    left = unread(a.rest, rf"{READ}|{SEAT}|{TALK}|공부")
    if no := one_place(a, {x[0] for x in (said or v)}):
        return no
    inside = lambda x: (not a.side or x[0][:2] == a.side) and (not a.at or x[0] in {z for z, _ in a.at})  # noqa: E731
    front, stamp = late(t, now, 60), f"({clock(t, now)} 기준)"
    if said:
        hit = [x for x in said if inside(x)]
        if len({x[0] for x in hit}) > 1:
            return _no(f"이름이 같은 도서관이 여럿입니다({', '.join(a.full(x[0]) for x in hit[:5])}). 시나 구 이름을 함께 적어 주세요.")
        if hit:
            z, name, total, free, rooms = hit[0]
            title = name if name.endswith("관") or not re.search(r"도서관", q) else f"{name}도서관"
            text = f"{title}({a.full(z)}) 열람실에는 " + (f"지금 {free:,}자리가 남아 있습니다{stamp}. 전체는 {total:,}자리입니다." if free else f"지금 남은 자리가 없습니다{stamp}. 전체는 {total:,}자리입니다.")
            if len(rooms) > 1:
                text += " " + ", ".join(f"{r[0]}에 {r[2]:,}자리" for r in sorted(rooms, key=lambda r: -r[2])[:3]) + "가 남았습니다."
            return _ok(lead(left) + front + night(now) + text + HOURS, f"{title}의 남은 자리", READ_BY, _table(["열람실", "남은 자리", "전체"], [(r[0], f"{r[2]:,}", f"{r[1]:,}") for r in rooms]),
                       [_bar("열람실마다 남은 자리", "자리", [(r[0], r[2]) for r in rooms[:8]])] if len(rooms) > 1 else [], LIVE_ASKS)
    if a.lost:
        return lost_no(a)
    if left:
        return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 남은 자리를 실시간으로 알려 주는 도서관에 없습니다. 시나 구 이름으로 물어보면 값이 있는 곳을 알려 드립니다. 예: 「성남 도서관에 자리 있어?」")
    if not a.any:
        have = {}
        for x in v:
            have[x[0]] = have.get(x[0], 0) + 1
        top = ", ".join(a.full(z) for z in sorted(have, key=lambda z: -have[z])[:5])
        return _no(f"어느 동네 도서관인지 알 수 없습니다. 시나 구, 도서관 이름을 넣어 물어보세요. 남은 자리를 알려 주는 도서관은 {len(v)}곳이고, {top}에 많습니다. 예: 「성남 도서관에 자리 있어?」")
    here = [x for x in v if inside(x)]
    where = a.full(a.at[0][0]) if a.at else SIDO[a.side]
    if not here:
        side = [x for x in v if x[0][:2] == (a.at[0][0][:2] if a.at else a.side)]
        text = f"{where}에는 남은 자리를 실시간으로 알려 주는 도서관이 없습니다."
        if side:
            text += f" {SIDO[side[0][0][:2]]}에서는 " + ", ".join(f"「{x[1]}」({names[x[0]][0]})에 {x[3]:,}자리" for x in side[:3]) + f"가 남아 있습니다{stamp}."
        return _no(text)
    n = sum(x[3] > 0 for x in here)
    note = f"{a.where()}만 따로 나눈 자료가 없어 {where} 전체로 답합니다. " if a.dongs or a.at and a.at[0][1] else ""
    free, total = sum(x[3] for x in here), sum(x[2] for x in here)
    text = f"{where} 도서관 {len(here)}곳의 열람실에는 " + (f"지금 {free:,}자리가 남아 있습니다{stamp}. " if free else f"지금 남은 자리가 없습니다{stamp}. ") + f"전체는 {total:,}자리입니다."
    if n:
        text += " " + ", ".join(f"「{x[1]}」에 {x[3]:,}자리" for x in here[:3] if x[3]) + ("가 남아 가장 여유가 있습니다." if len(here) > 1 else "가 남아 있습니다.")
    return _ok(note + front + night(now) + text + " 남은 자리를 실시간으로 알려 주는 도서관만 셌습니다." + HOURS, f"{where} 도서관의 남은 자리", READ_BY,
               _table(["도서관", "남은 자리", "전체"], [(x[1], f"{x[3]:,}", f"{x[2]:,}") for x in here[:20]]), [_bar("지금 남은 자리", "자리", [(x[1], x[3]) for x in here[:8]])] if n > 1 else [], LIVE_ASKS)


def night(now):
    return "" if 8 <= now.hour < 22 else "도서관이 문을 닫았을 수 있는 시간입니다. "


# ── 민원실 ──────────────────────────────────────────────────────

def working(now):
    """민원실이 여는 때인가. 야간 · 주말 운영은 곳마다 달라 평일 9시~18시로만 본다."""
    return now.weekday() < 5 and 9 <= now.hour < 18 and now.date() not in holidays.country_holidays("KR", years=now.year)


def totals(desks):
    out = {}
    for name, task, wait in desks:
        out.setdefault(name, []).append((task, wait))
    return sorted(((n, sum(w for _, w in t), sorted(t, key=lambda x: -x[1])) for n, t in out.items()), key=lambda x: -x[1])


def office(q, files, now):
    if re.search(r"(?:주민|행정\s*복지|행복\s*복지)\s*센터|동사무소|보건소|세무서|법원|우체국|은행|병원", q) and re.search(WAIT, q):
        return _no("주민센터, 은행, 병원의 대기 인원은 자료에 없습니다. 시청과 구청 민원실에 지금 몇 명이 기다리는지는 답할 수 있습니다.")
    if not re.search(HALL, q) or not re.search(WAIT, q) or re.search(r"청역|집값|아파트|인구|민원\s*(?:건수|통계)", q):
        return None
    if not re.search(r"민원|여권|기다|대기|줄|밀[렸려리]", q) and re.search(r"서울\s*시청|[구시군도]청\s*(?:앞|근처|주변|광장)", q):  # 건물 둘레의 거리를 묻는 말
        return None
    if no := ahead(q, "민원실 대기 인원은"):
        return no
    names = files.get("ev/places.json") if files else None
    d, t = fresh(files, "office.json", now)
    if not d or not names:
        return _no(FAIL)
    q2 = re.sub(r"(?<![가-힣])[시구군도]청", " 민원실 ", q)
    a = Asked(re.sub(r"(?<=[가-힣])([시구군도])청", r"\1 민원실 ", q2), names)
    left = unread(a.rest, rf"{HALL}|{WAIT}|{SEAT}|{TALK}|신청|발급|접수|수령|교부|찾\w*|걸\w*|얼마\w*")
    if a.lost:
        return lost_no(a)
    halls = d["곳"]
    if no := one_place(a, {z for z, _ in halls}):
        return no
    codes = {z for z, _ in a.at}
    # 「제주도청」은 시도, 「제주시」는 시군구 것이다. 시도만 말했으면 그 안의 모든 곳
    here = [n for z, n in halls if (z in codes if a.at else z[:2] == a.side if a.side else True)]
    if a.any and not here:
        side = [n for z, n in halls if z[:2] == (a.at[0][0][:2] if a.at else a.side)]
        return _no(f"{a.where()} 민원실의 대기 인원은 자료에 없습니다." + (f" {SIDO[(a.at[0][0] if a.at else a.side)[:2]]}에서는 {', '.join(side[:5])}의 값이 있습니다." if side else f" 값을 알려 주는 곳은 전국 {len(halls)}곳입니다."))
    if not a.any and left:
        return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 찾지 못했습니다. 시나 구 이름으로 물어보세요. 예: 「성남시청에 지금 몇 명 기다려?」")
    if not working(now):
        return _no(f"지금은 {here[0] + ' ' if len(here) == 1 else ''}민원실이 문을 닫은 시간입니다. 보통 평일 오전 9시부터 오후 6시까지 열고, 그때 물어보면 몇 명이 기다리는지 답할 수 있습니다. 밤이나 주말에도 여는 곳이 있으니 전화로 확인해 보세요.")
    desks = [x for x in d["창구"] if x[0] in here]
    passport = "여권" in q
    if passport:
        desks = [x for x in desks if "여권" in x[1]]
    v, front, stamp = totals(desks), lead(left) + late(t, now, 45), f"({clock(t, now)} 기준)"
    what = "여권 창구" if passport else "민원실"
    if not v:
        return _no(f"{', '.join(here[:3]) if a.any else ''} {what}의 지금 값이 들어오지 않고 있습니다. 잠시 뒤에 다시 물어봐 주세요.".strip())
    end = " 번호표를 뽑고 기다리는 사람 수이고, 몇 분을 기다려야 하는지는 자료에 없습니다."
    if len(v) == 1:
        name, total, tasks = v[0]
        text = f"{name} {what}에는 지금 {total}명이 기다리고 있습니다{stamp}." if total else f"{name} {what}에는 지금 기다리는 사람이 없습니다{stamp}."
        if total and len(tasks) > 1:
            text += " " + ", ".join(f"{k}에 {w}명" for k, w in tasks[:3] if w) + "입니다."
        return _ok(front + text + end, f"{name} {what} 대기 인원", HALL_BY, _table(["업무", "기다리는 사람"], [(k, f"{w}명") for k, w in tasks]), [_bar("업무마다 기다리는 사람", "명", [(k, w) for k, w in tasks[:8] if w])] if sum(w > 0 for _, w in tasks) > 1 else [], LIVE_ASKS)
    calm = re.search(r"한산|한가|안\s*붐|덜\s*붐|적은|빨리", q)
    v = v[::-1] if calm else v
    where = f"{a.where()}에서 " if a.any else ""
    if not any(w for _, w, _ in v):
        return _ok(front + f"{where}대기 인원을 알려 주는 {what} {len(v)}곳에는 지금 기다리는 사람이 없습니다{stamp}." + end, f"{what} 대기 인원 비교", HALL_BY, _table(["곳", "기다리는 사람"], [(n, "0명") for n, _, _ in v]), [], LIVE_ASKS)
    text = f"{where}대기 인원을 알려 주는 {what} {len(v)}곳 가운데 지금 기다리는 사람이 가장 {'적은' if calm else '많은'} 곳은 {v[0][0]}({v[0][1]}명)입니다{stamp}. 그다음은 {', '.join(f'{n}({w}명)' for n, w, _ in v[1:3])}입니다."
    return _ok(front + text + end, f"{what} 대기 인원 비교", HALL_BY, _table(["곳", "기다리는 사람"], [(n, f"{w}명") for n, w, _ in v]), [_bar("지금 기다리는 사람", "명", [(n, w) for n, w, _ in v[:8]])], LIVE_ASKS)


def reply(q, files, now):
    now = now.replace(tzinfo=None)
    return parking(q, files, now) or library(q, files, now) or office(q, files, now)


def board(files, now):
    """첫 화면 「지금」 탭의 재료."""
    out = {}
    d, t = fresh(files, "parking.json", now)
    if d and d["곳"]:
        out["주차장"] = {"때": f"{t:%Y-%m-%d %H:%M}", "곳": len(d["곳"]), "빈": sum(r[6] for r in d["곳"]), "시도": by_side(d["곳"])}
    names = files.get("ev/places.json")
    d, t = fresh(files, "library.json", now)
    if d and d["곳"] and names and 8 <= now.hour < 22:
        v = groups(d["곳"])
        out["도서관"] = {"때": f"{t:%Y-%m-%d %H:%M}", "곳": len(v), "빈": sum(x[3] for x in v), "전체": sum(x[2] for x in v), "많은 곳": [[x[1], f"{SIDO[x[0][:2]]} {names[x[0]][0]}", x[3], x[2]] for x in v[:8]]}
    d, t = fresh(files, "office.json", now)
    if d and d["창구"] and working(now):
        v = totals(d["창구"])
        out["민원실"] = {"때": f"{t:%Y-%m-%d %H:%M}", "곳": [[n, w] for n, w, _ in v]}
    return out
