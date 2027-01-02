"""「수원에 빈 주차장 있어?」 「도서관에 자리 있어?」 「구청 민원실 얼마나 기다려?」 「인천공항 출국장 얼마나 기다려?」 「여의도에 자전거 남아 있어?」에 답한다. 값은 now 브랜치(snapshots/spare.py)의 것이다.

값을 실시간으로 보내는 곳이 많지 않다. 물은 동네에 없으면 없다고 먼저 말하고, 가장 가까운 범위에서 값이 있는 곳을 알린다.
"""

import re
from datetime import datetime, timedelta

import holidays

from .easy import LIVE_ASKS
from .left import lead
from .live import LATER, PAST, SIDO, _ok, clock, eun, find, late, since, unread
from .money import _bar, _ga, _no, _table

PARK = r"주차(?!\s*(?:요금|비))(?:장|타워|빌딩|공간|난)?"
READ = r"도서관|열람실|독서실|자습실"
HALL = r"민원실|민원\s*창구|민원|구청|시청|군청|도청|여권"
SEAT = r"자리|좌석|빈|비[었어]\w*|남[은아았]\w*|여유\w*|붐\w*|혼잡\w*|앉\w*|꽉|만석|만차|널널\w*|한산\w*|몇\s*석|사람\s*많\w*|북적\w*|지금|현재"
WAIT = r"기다\w*|대기\w*|줄|붐\w*|혼잡\w*|한산\w*|한가\w*|사람\s*많\w*|북적\w*|밀[렸려리]\w*|오래\s*걸\w*"
NEAR = r"근처|주변|가까운|여기|우리\s*(?:동네|집)|내\s*위치"
TALK = r"지금|현재|실시간|방금|오늘|데|곳|개|자리|좌석|공영|공간|추천\w*|찾아\w*|어디\w*|동네|근처|주변|가까운|시내|지역|사람|명|수|정도|상황|현황|정보|조금|몇|할|수|이용|가능\w*|시립|구립|공공|무료|구|시|동|공부\w*|갈|가면|가도|댈|대도|세울|창구|번호|업무|시간|동안|대|면|석|층|빈|제일|가장|많\w*|적\w*"
COMPANY = r"(?:(?:우리|저희)|(?:아이|아기|애들?|딸|아들|친구|가족|남편|아내|엄마|아빠|손주|조카|동생)(?:들)?(?:이?랑|하고|와|과)?|(?:겨울|여름|봄)?방학(?:에|때)?|시험\S*|주말에?|갈|가서|갈만한|함께|같이|아무)"  # 누구와 언제 가는지. 남은 자리를 바꾸지 않는다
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


def about(n, guessed=True):
    """어림한 수. 끝자리까지 맞는 것처럼 보이지 않게 둥글린다."""
    step = 1 if n < 20 else 5 if n < 100 else 10 if n < 1000 else 100
    return f"약 {int(n / step + .5) * step:,}" if guessed and n else f"{n:,}"


def rough(guesses, now):
    """어림에 쓴 마지막 실제 값의 때. 「오전 3시 5분부터 오전 9시 45분 사이」"""
    a, b = (datetime.fromisoformat(f(g[2] for g in guesses)) for f in (min, max))
    return since(a, now) if b - a < timedelta(minutes=10) else f"{since(a, now)}부터 {'오늘 ' if a.date() < b.date() == now.date() else ''}{since(b, now)} 사이"


def how(v, d, now):
    """주차장 가운데 어림한 곳이 있으면, 몇 곳을 무엇으로 어림했고 얼마나 틀릴 수 있는지."""
    g = [r[7] for r in v if len(r) > 7]
    if not g:
        return ""
    off = f" 이렇게 어림한 값은 실제와 평균 전체 자리의 {d['어긋남(%)']}%쯤 달랐습니다."
    if len(v) == 1:
        return f" 새 값이 들어오지 않아, {since(datetime.fromisoformat(g[0][2]), now)}의 실제 값({g[0][3]:,}자리)과 지난 며칠의 같은 시각 값으로 어림했습니다.{off}"
    some = len(g) < len(v)
    return f" {f'{len(v):,}곳 가운데 {len(g):,}곳은' if some else '모두'} 새 값이 들어오지 않아, 마지막 실제 값({rough(g, now)})과 지난 며칠의 같은 시각 값으로 어림했습니다.{' 나머지는 한 시간 반 안에 받은 실제 값입니다.' if some else ''}{off}"


# 전국 자료와 함께 쓰는 자료(snapshots/parking_more.py). r은 parking.json의 한 줄
PARK_MORE = [("한국공항공사 전국공항 실시간 주차정보", lambda r: "공항" in r[3] and "인천" not in r[3] and "공영" not in r[3]), ("인천국제공항공사 주차 정보", lambda r: "인천국제공항" in r[3]),
             ("대구광역시 수성구 주차장 정보", lambda r: "대구광역시 수성구" in r[4]), ("여수시 공공주차장 실시간 이용현황", lambda r: " 여수시 " in r[4]), ("대전광역시 실시간 주차장 정보", lambda r: r[0][:2] == "30"),
             ("서울시 시영주차장 실시간 주차대수 정보", lambda r: r[0][:2] == "11" and "공영주차장" in r[3])]


def credit(v):
    return ", ".join([PARK_BY] + [name for name, its in PARK_MORE if any(its(r) for r in v)])


def parking(q, files, now):
    if not re.search(PARK, q) or re.search(r"집값|아파트|전세|매매|단속|위반|딱지|세대", q) or re.search(r"관광지|명소|볼\s*거리|(?:가\s*볼|갈)\s*만\s*한", q) and not re.search(r"자리|빈|비[었어]|남[았은]|지금|요금", q):
        if re.search(r"주차\s*(?:요금|비)", q):
            return _no("주차 요금 자료는 없습니다. 주차장에 지금 빈자리가 있는지는 답할 수 있습니다.")
        return None
    if re.search(r"요금|가격|비용|얼마(?!나)|무료|싼|비싼|할인", q):
        return _no("주차 요금 자료는 없습니다. 주차장에 지금 빈자리가 있는지는 답할 수 있습니다.")
    if no := ahead(q, "주차장은"):
        return no
    names = files.get("ev/places.json") if files else None
    d, t = fresh(files, "parking.json", now)
    if names and not d:  # 자료를 주는 서버가 며칠씩 느리거나 멈춘다. 「잠시 뒤에」라고 하면 헛되이 다시 묻게 한다
        return _no("주차장의 빈자리를 지금은 알 수 없습니다. 자료를 주는 한국교통안전공단의 서버에서 값이 들어오지 않고 있습니다. 다시 들어오면 바로 답할 수 있습니다.") | {"예시": ["인천공항 출국장 지금 얼마나 기다려?"] if "공항" in q else ["송도에 빈 충전기 있어?", "여의도에 자전거 남아 있어?"]}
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
        return board_all(d, t, now, lead(left))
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
    guessed, note = [len(r) > 7 for r in v], how(v, d, now)
    if not note and d.get("받은 때"):  # 다른 곳은 어림했어도 여기는 모두 실제 값이다
        each = d.get("시군구마다", {})
        t = min(datetime.fromisoformat(each.get(r[0], d["받은 때"])).replace(tzinfo=None) for r in v)
        front = late(t, now, 60)
    n, free, total = sum(r[6] > 0 for r in v), sum(r[6] for r in v), sum(r[5] for r in v)
    text, stamp = (f"{none}에는 빈자리를 실시간으로 알려 주는 주차장이 없습니다. " if none else ""), f"({clock(t, now)} 기준)"
    if len(v) == 1 and note:
        r = v[0]
        low, high = r[7][:2]
        text += f"{'가까운 ' + where + '의 ' if none else ''}「{r[3]}」에는 지금 {r[5]:,}자리 가운데 " + (f"{about(r[6])}자리가 비어 있을" if r[6] else "빈자리가 거의 없을") + f" 것으로 어림합니다({low:,}~{high:,}자리, {clock(t, now)} 기준).{note}" + (f" 주소는 {r[4]}입니다." if r[4] else "")
    elif len(v) == 1:
        r = v[0]
        text += f"{'가까운 ' + where + '의 ' if none else ''}「{r[3]}」에는 " + (f"지금 {r[5]:,}자리 가운데 {r[6]:,}자리가 비어 있습니다{stamp}." if r[6] else f"지금 빈자리가 없습니다{stamp}. 모두 {r[5]:,}자리입니다.") + (f" 주소는 {r[4]}입니다." if r[4] else "")
    elif n:
        text += f"{where}에는 지금 빈자리가 있는 주차장이 {n}곳 {'있을 것으로 어림합니다' if all(guessed) else '있습니다'}{stamp}."
        text += " " + ", ".join(f"「{r[3]}」에 {about(r[6], g)}자리" for r, g in zip(v[:3], guessed) if r[6]) + _tail(sum(r[6] > 0 for r in v[:3]))
        text += f" 값을 알려 주는 {len(v)}곳을 모두 합치면 {total:,}자리 가운데 {about(free, any(guessed))}자리가 비어 있습니다.{note}"
    else:
        text += f"{where}에서 값을 알려 주는 주차장 {len(v)}곳에는 지금 빈자리가 {'거의 없을 것으로 어림합니다' if note else '없습니다'}{stamp}.{note}"
    text += f" {NOTFREE}" + (" 가는 동안 찰 수 있습니다." if n else "")
    last = lambda g: f"어림({since(datetime.fromisoformat(g[2]), now)}에는 {g[3]:,})"  # noqa: E731
    lines = _table(["주차장", "빈자리", "전체", *(["값"] if note else []), "주소"], [(r[3], about(r[6], g), f"{r[5]:,}", *([last(r[7]) if g else "실제"] if note else []), r[4] or "-") for r, g in zip(v[:20], guessed)])
    return _ok(lead(left) + front + text, f"{where}의 주차장 빈자리", credit(v), lines, [_bar("지금 비어 있는 자리", "자리", [(r[3], r[6]) for r in v[:8]])] if n > 1 else [], LIVE_ASKS)


def _tail(n):
    return "가 비어 있습니다." if n == 1 else "가 비어 있어 가장 여유가 있습니다."


def board_all(d, t, now, front):
    rows = d["곳"]
    v, note = by_side(rows), how(rows, d, now)
    front += late(t, now, 60)
    n, free = sum(r[6] > 0 for r in rows), sum(r[6] for r in rows)
    text = f"전국에는 지금 빈자리가 있는 주차장이 {n:,}곳 있고, 빈자리는 모두 {about(free, note)}자리입니다({clock(t, now)} 기준). 빈자리가 가장 많은 곳은 {v[0][0]}({about(v[0][1], note)}자리)이고, 그다음은 {v[1][0]}({about(v[1][1], note)}자리)입니다.{note} {NOTFREE} 시, 구, 동 이름을 넣어 물어보면 어느 주차장이 비었는지 알려 드립니다."
    return _ok(front + text, "전국의 주차장 빈자리", credit(rows), _table(["곳", "빈자리", "전체", "주차장"], [(k, about(f, note), f"{s:,}", f"{c}곳") for k, f, s, c in v]), [_bar("지금 비어 있는 자리", "자리", [(r[0], r[1]) for r in v[:8]])], LIVE_ASKS)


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
    for z, name, room, total, free, *_ in rows:
        x = out.setdefault((z, name), [z, name, 0, 0, []])
        x[2] += total
        x[3] += free
        x[4].append((room, total, free))
    return sorted(out.values(), key=lambda x: -x[3])


HOURS = " 여는 시간은 「성남 도서관 몇 시까지 해?」처럼 물어보세요."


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
    if g := [r[5] for r in d["곳"] if len(r) > 5]:  # 열람실은 전국이 한꺼번에 끊긴 때만 어림한다
        front = f"새 값이 {since(datetime.fromisoformat(max(x[2] for x in g)), now)} 뒤로 들어오지 않아, 그 값과 지난 며칠의 같은 시각 값으로 어림해 답합니다. 실제와는 평균 전체 자리의 {d['어긋남(%)']}%쯤 다릅니다. "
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
            return _ok(lead(left) + front + night(now) + text + f" 여는 시간은 「{title} 몇 시까지 해?」라고 물어보세요.", f"{title}의 남은 자리", READ_BY, _table(["열람실", "남은 자리", "전체"], [(r[0], f"{r[2]:,}", f"{r[1]:,}") for r in rooms]),
                       [_bar("열람실마다 남은 자리", "자리", [(r[0], r[2]) for r in rooms[:8]])] if len(rooms) > 1 else [], LIVE_ASKS)
    if a.lost:
        return lost_no(a)
    left = [w for w in left if not re.fullmatch(COMPANY, w)]
    if left:
        return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 남은 자리를 실시간으로 알려 주는 도서관에 없습니다. 시나 구 이름으로 물어보면 값이 있는 곳을 알려 드립니다. 예: 「성남 도서관에 자리 있어?」")
    if not a.any:
        have = {}
        for x in v:
            have[x[0]] = have.get(x[0], 0) + 1
        top = ", ".join(a.full(z) for z in sorted(have, key=lambda z: -have[z])[:5])
        return _ok("지역 이름이 없어 전국으로 답합니다. " + front + night(now) + f"지금 자리가 가장 많이 남은 도서관은 {a.full(v[0][0])}의 「{v[0][1]}」이고, {v[0][3]:,}자리가 비어 있습니다{stamp}. 그다음은 "
                   + ", ".join(f"{a.full(x[0])} 「{x[1]}」({x[3]:,}자리)" for x in v[1:4]) + f"입니다. 남은 자리를 실시간으로 알려 주는 도서관은 전국에 {len(v)}곳이고, {top}에 많습니다. 「성남 도서관에 자리 있어?」처럼 물어보시면 그곳만 답합니다." + HOURS,
                   "전국 도서관의 남은 자리", READ_BY, _table(["도서관", "남은 자리", "전체"], [(f"{x[1]}({a.full(x[0])})", f"{x[3]:,}", f"{x[2]:,}") for x in v[:20]]), [_bar("지금 남은 자리", "자리", [(x[1], x[3]) for x in v[:8]])], LIVE_ASKS)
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


# ── 인천공항 출국장 ────────────────────────────────────────────────

ICN = r"인천\s*(?:국제\s*)?공항"
GATE = r"출국\s*(?:장|심사|수속|대기|줄)|보안\s*(?:검색|검사)(?:대|장)?"
TERM = r"제?\s*([12])\s*(?:여객\s*)?(?:터미널|청사)|(?<![A-Za-z])[Tt]\s*([12])"
GATE_BY = "인천국제공항공사 출국장 혼잡도"
GATE_END = " 인천국제공항공사가 출국장마다 알려 주는 대기 시간입니다. 체크인 줄은 자료에 없습니다."


def opened(hours, now):
    a, b = hours.split("~") if hours else ("", "")
    return bool(hours) and a <= f"{now:%H:%M}" < b


def minutes(v):
    """기다리는 시간의 폭. 60은 「60분 이상」이라는 뜻이다."""
    a, b = min(v), max(v)
    if a >= 60:
        return "60분 이상"
    return f"{a}분" if a == b else f"{a}~60분 이상" if b >= 60 else f"{a}~{b}분"


def lanes(rows, now):
    """{터미널: {연 출국장: [(줄, 분), …]}}"""
    out = {}
    for term, gate, lane, wait, hours in rows:
        if wait is not None and opened(hours, now):
            out.setdefault(term, {}).setdefault(gate, []).append((lane, wait))
    return out


def departure(q, files, now):
    icn, gate = re.search(ICN, q), re.search(GATE, q)
    ask = re.search(rf"{WAIT}|얼마나|몇\s*분|걸[려리릴]\w*|빨리|빠른|많[아은이]\w*|적은|시간", q)
    if not (gate and (icn or ask) or icn and re.search(WAIT, q)) or re.search(r"집값|아파트|인구|주차|버스|택시|리무진|철도|가는\s*(?:길|데|법)|면세점|날씨", q):
        return None
    if re.search(r"(?:김포|김해|제주|청주|대구|광주|여수|울산|무안|양양)\s*(?:국제\s*)?공항", q):
        return _no("출국장 대기 시간은 인천공항만 답할 수 있습니다. 예: 「인천공항 출국장 지금 얼마나 기다려?」")
    if re.search(r"입국|도착|수하물|짐\s*찾|체크인|탑승\s*수속", q) and not gate:
        return _no("입국장과 체크인 줄의 대기 시간은 자료에 없습니다. 인천공항 출국장에서 얼마나 기다리는지는 답할 수 있습니다.")
    if no := ahead(re.sub(r"몇\s*시|언제|새벽|이른", "이따", q), "인천공항 출국장은"):
        return no
    d, t = fresh(files, "airport.json", now)
    if not d:
        return _no(FAIL)
    m = re.search(TERM, q)
    term = int(m[1] or m[2]) if m else None
    rest = re.sub(TERM, " ", q)
    m = re.search(r"([1-9])\s*번?\s*출국장|출국장\s*([1-9])\s*번", rest)
    want = int(m[1] or m[2]) if m else None
    left = unread(re.sub(rf"{ICN}|{GATE}", " ", rest), rf"{WAIT}|{SEAT}|{TALK}|공항|인천|국제선|번|얼마\w*|걸\w*|분|심사|통과\w*|들어\w*|가는데|빨\w*|빠른|짧\w*|길\w*|긴")
    later = "이따가 얼마나 기다릴지는 자료에 없어 지금 값으로 답합니다. " if re.search(r"이따|저녁|밤|오후|\d{1,2}\s*시(?!간)", q) and re.search(r"까|려나|겠", q) and not re.search("지금|현재", q) else ""
    front, stamp = lead(left) + later + ("" if icn else "공항 이름이 없어 인천공항으로 답합니다. ") + late(t, now, 45), f"({clock(t, now)} 기준)"
    rows = [r for r in d["곳"] if (not term or r[0] == term) and (not want or r[1] == want)]
    if not rows:
        have = sorted({(r[0], r[1]) for r in d["곳"]})
        if term and any(x[0] == term for x in have) or want and not term and have:
            return _no(f"인천공항 {f'{term}터미널' if term else ''}에는 {want}번 출국장이 없습니다. 1터미널은 1번부터 6번까지, 2터미널은 1번과 2번이 있습니다.".replace("  ", " ").replace("공항 에", "공항에"))
        return _no(f"인천공항 {f'{term}터미널 ' if term else ''}출국장의 지금 값이 들어오지 않고 있습니다. 잠시 뒤에 다시 물어봐 주세요.")
    v = lanes(rows, now)
    mute = sorted({(r[0], r[1]) for r in rows if r[3] is None and opened(r[4], now)} - {(a, g) for a in v for g in v[a]})
    if not v and mute:
        return _no(f"인천공항 {mute[0][0]}터미널 {mute[0][1]}번 출국장은 열려 있지만 지금 값이 들어오지 않고 있습니다. 잠시 뒤에 다시 물어봐 주세요.")
    if not v:
        hours = sorted({r[4] for r in rows if r[4]})
        name = f"인천공항 {f'{rows[0][0]}터미널 ' if len({r[0] for r in rows}) == 1 else ''}{f'{want}번 ' if want else ''}출국장"
        return _no(f"{name}은 지금 열려 있지 않습니다." + (f" 운영 시간은 {hours[0].replace('~', '부터 ')}까지입니다." if hours else " 자료에 오늘 운영 시간이 적혀 있지 않습니다."))
    table = _table(["출국장", "줄", "기다리는 시간"], [(f"{a}터미널 {g}번", ("동편(스마트패스)" if (a, g, k) == (1, 2, "동편") else k), minutes([w])) for a in sorted(v) for g in sorted(v[a]) for k, w in v[a][g]])
    every = [(a, g, [w for _, w in v[a][g]]) for a in sorted(v) for g in sorted(v[a])]
    chart = [_bar("출국장마다 가장 긴 줄에서 기다리는 시간", "분", [(f"{a}터미널 {g}번", max(w)) for a, g, w in every])] if len(every) > 1 else []
    title = "인천공항 " + (f"{term}터미널 " if term else "") + (f"{want}번 " if want else "") + "출국장에서 기다리는 시간"
    if len(every) == 1:
        a, g, w = every[0]
        text = f"인천공항 {a}터미널 {g}번 출국장은 지금 {minutes(w)}을 기다립니다{stamp}.".replace("이상을", "이상")
        each = [f"{k + '은' if k in ('동편', '서편') else k + ' 줄은'} {minutes([x])}" for k, x in v[a][g]]
        text += (f" {', '.join(each)}입니다." if min(w) != max(w) else "")
        return _ok(front + text + GATE_END, title, GATE_BY, table, chart, LIVE_ASKS)
    parts = []
    for a in sorted(v):
        shut = lambda g: next((r[4][6:] for r in rows if r[:2] == [a, g] and r[4] and "00:00" < r[4][6:] <= f"{now + timedelta(hours=1):%H:%M}"), None)  # noqa: E731
        gs = sorted(v[a].items(), key=lambda x: (max(w for _, w in x[1]), sum(w for _, w in x[1]) / len(x[1])))  # 그림과 같게 가장 긴 줄로
        f = lambda g: minutes([w for _, w in g[1]])  # noqa: E731
        if len(gs) == 1:
            parts.append(f"{a}터미널은 {gs[0][0]}번 출국장만 열려 있고 {f(gs[0])}입니다.")
        else:
            parts.append(f"{a}터미널은 {gs[0][0]}번 출국장이 {f(gs[0])}으로 가장 짧고, {gs[-1][0]}번 출국장이 {f(gs[-1])}으로 가장 깁니다.")
            if end := shut(gs[0][0]):
                parts.append(f"{a}터미널 {gs[0][0]}번 출국장은 {clock(datetime.strptime(end, '%H:%M'))}에 닫습니다.")
    if len(v) == 1:
        a = next(iter(v))
        text = f"인천공항 {a}터미널 출국장은 지금 {minutes([w for x, _, ws in every if x == a for w in ws])}을 기다립니다{stamp}.".replace("이상을", "이상")
    else:
        text = f"인천공항 출국장은 지금 1터미널에서 {minutes([w for x, _, ws in every if x == 1 for w in ws])}, 2터미널에서 {minutes([w for x, _, ws in every if x == 2 for w in ws])}을 기다립니다{stamp}.".replace("이상을", "이상")
    text += " " + " ".join(parts)
    mute = [x for x in mute if x[0] in v]
    if mute:
        text += f" {', '.join(f'{a}터미널 {g}번' for a, g in mute)} 출국장은 열려 있지만 지금 값이 들어오지 않아 뺐습니다."
    gone = {1, 2} - set(v) if not term else set()
    if gone and not want:
        text += f" {gone.pop()}터미널 값은 지금 들어오지 않고 있습니다."
    return _ok(front + text + GATE_END, title, GATE_BY, table, chart, LIVE_ASKS)


# ── 공영자전거 ───────────────────────────────────────────────────

SERVICE = {"따릉이": "11", "타슈": "30", "어울링": "36", "누비자": "창원시", "타실라": "경주시", "여수랑": "여수시", "백제씽씽": "공주시"}
RIDE = r"(?:공영|공공|공유)?\s*(?:자전거|" + "|".join(SERVICE) + r")\s*(?:대여소|정류소|정류장)?"
RIDE_BY = "행정안전부, 한국지역정보개발원 전국 공영자전거 실시간 정보"
RIDE_AT = "서울, 대전, 세종과 창원, 경주, 순천, 여수, 공주, 거창, 부산 기장군"
LANDMARKS = r"(?<![가-힣])([가-힣A-Za-z\d]{1,12}(?:역|공원|대학교|대입구|대|시장|병원|학교|도서관|터미널|호수|광장|사거리|시청|구청|미술관|박물관|해수욕장))(?=에서|에는|에|은|는|이|가|앞|근처|주변|쪽|도|의|\s|$|[?.,!])"


def bike(q, files, now):
    if not re.search(RIDE, q) or re.search(r"자전거\s*(?:도로|길|사고|가게|매장|코스|주차)|집값|아파트|인구", q):
        return None
    if re.search(r"요금|가격|비용|얼마(?!나)|무료|이용권|정기권|할인|환승", q):
        return _no("공영자전거 요금 자료는 없습니다. 대여소에 지금 자전거가 몇 대 남았는지는 답할 수 있습니다.")
    if re.search(r"반납|거치대|세울", q):
        return _no("반납할 자리가 얼마나 비었는지는 자료에 없습니다. 대여소에 지금 자전거가 몇 대 남았는지는 답할 수 있습니다.")
    if not re.search(rf"{SEAT}|있[어나니을]\w*|대수|많\w*|대여|빌[리릴려]\w*|탈|없\w*|어디|상황|현황|대여소", q):
        return None
    if no := ahead(q, "공영자전거는"):
        return no
    names = files.get("ev/places.json") if files else None
    d, t = fresh(files, "bike.json", now)
    if not d or not names:
        return _no(FAIL)
    rows = d["곳"]
    said = next((k for k in SERVICE if k in q.replace(" ", "")), None)
    q2 = re.sub(RIDE, " ", q)
    marks = [m[1] for m in re.finditer(LANDMARKS, q2)]
    spot = next((k for k in marks if any(re.search(rf"(?<![가-힣]){re.escape(k)}", r[3]) for r in rows)), None)
    a = Asked(q2.replace(spot, " ") if spot else q2, names)
    left = unread(a.rest, rf"{SEAT}|{TALK}|대수|대여\w*|빌\w*|탈|타\w*|없\w*|공영|전거")
    if said and not a.any:
        code = SERVICE[said]
        if code.isdigit() and code != "36":
            a.side = code
        else:
            a.at = [(z, "") for z in names if (z[:2] == "36" if code == "36" else names[z][0] == code)]
        a.any = True
    if a.side == "36" and not a.at:
        a.at, a.side = [(z, "") for z in names if z[:2] == "36"], None
    if no := one_place(a, {r[0] for r in rows}):
        return no
    inside = lambda r: (not a.side or r[0][:2] == a.side) and (not a.at or any(r[0] == z and (not g or r[1] == g) for z, g in a.at))  # noqa: E731
    v, none, front, stamp = [r for r in rows if inside(r)], "", late(t, now, 60), f"({clock(t, now)} 기준)"
    where = a.where()
    if a.any and not v:
        return _no(f"{where}에는 남은 자전거 수를 실시간으로 알려 주는 공영자전거가 없습니다. 답할 수 있는 곳은 {RIDE_AT}입니다.")
    pick, hit = ([r for r in v if re.search(rf"(?<![가-힣]){re.escape(spot)}", r[3])], [spot]) if spot else named(left, v, lambda r: r[3])
    if pick:
        v, left = pick, [w for w in left if w not in hit]
        where = (f"{where}에서 " if a.any else "") + f"이름에 「{', '.join(hit)}」{_ga(hit[-1])[len(hit[-1]):]} 들어간"
    elif a.lost:
        return lost_no(a)
    elif not a.any:
        if left and not re.search(NEAR, q):
            return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 찾지 못했습니다. 구, 동, 역이나 대여소 이름으로 물어보세요. 예: 「여의도에 자전거 남아 있어?」")
        return _no(f"어느 동네인지 알 수 없습니다. 휴대폰의 위치는 쓰지 않으니 구, 동이나 역 이름을 넣어 물어보세요. 예: 「여의도에 자전거 남아 있어?」 답할 수 있는 곳은 {RIDE_AT}입니다.")
    elif a.dongs:
        here = [r for r in v if (r[0], r[2]) in a.dongs]
        if here:
            v = here
        else:
            none, where = where, a.full(*a.at[0])
    if a.dongs and marks and not pick:
        front += f"이름에 「{marks[0]}」{_ga(marks[0])[len(marks[0]):]} 들어간 대여소가 없어 그 동네로 답합니다. "
    v = sorted(v, key=lambda r: -r[4])
    n, bikes, many = sum(r[4] > 0 for r in v), sum(r[4] for r in v), len({r[0][:2] for r in v}) > 1
    name = lambda r: f"{SIDO[r[0][:2]]} {r[3]}" if many else r[3]  # noqa: E731
    text = f"{none}에서는 값을 알려 주는 대여소를 찾지 못해 {where} 전체로 답합니다. " if none else ""
    if len(v) == 1:
        r = v[0]
        text += f"{a.full(r[0], r[1])} {r[2]}의 「{r[3]}」 대여소에는 " + (f"지금 자전거가 {r[4]:,}대 남아 있습니다{stamp}." if r[4] else f"지금 남은 자전거가 없습니다{stamp}.")
    elif n:
        text += (f"{where} 대여소 가운데 지금 자전거가 남은 곳은 {n:,}곳이고" if pick else f"{where}에는 지금 자전거가 남은 대여소가 {n:,}곳 있고") + f", 남은 자전거는 모두 {bikes:,}대입니다{stamp}."
        text += " " + ", ".join(f"「{name(r)}」에 {r[4]:,}대" for r in v[:3] if r[4]) + ("가 있습니다." if n <= 3 else "가 있어 가장 많습니다.")
        if len(v) > n:
            text += f" {len(v) - n:,}곳에는 남은 자전거가 없습니다."
    else:
        text += f"{where}{'' if pick else '의'} 대여소 {len(v)}곳에는 지금 남은 자전거가 없습니다{stamp}."
    text += " 남은 수가 요즘 실제로 바뀐 대여소만 셌고, 가는 동안 달라질 수 있습니다."
    r = _ok(lead(left) + front + text, f"{where} 대여소에 남은 자전거" if pick else f"{where}에 남은 공영자전거", RIDE_BY, _table(["대여소", "남은 자전거", "동"], [(name(r), f"{r[4]:,}대", r[2] or "-") for r in v[:20]]),
            [_bar("지금 남은 자전거", "대", [(name(r), r[4]) for r in v[:8]])] if n > 1 else [], LIVE_ASKS)
    r["메모"].append("대여소의 동은 좌표로 어림한 것이라 옆 동일 수 있습니다.")
    return r


def by_city(rows, names):
    out = {}
    for z, _, _, _, n in rows:
        x = out.setdefault({"11": "서울", "30": "대전", "36": "세종"}.get(z[:2]) or names[z][0], [0, 0])
        x[0] += n
        x[1] += 1
    return sorted(([k, *x] for k, x in out.items()), key=lambda r: -r[1])


def reply(q, files, now):
    now = now.replace(tzinfo=None)
    return parking(q, files, now) or departure(q, files, now) or bike(q, files, now) or library(q, files, now) or office(q, files, now)


def guesses(d, k):
    g = [r[k] for r in d["곳"] if len(r) > k]
    return {"어림": len(g), "마지막 값": max(x[2] for x in g).replace("T", " "), "어긋남(%)": d["어긋남(%)"]} if g else {}


def board(files, now):
    """첫 화면 「지금」 탭의 재료."""
    out = {}
    d, t = fresh(files, "parking.json", now)
    if d and d["곳"]:
        out["주차장"] = guesses(d, 7) | {"때": f"{t:%Y-%m-%d %H:%M}", "곳": len(d["곳"]), "빈": sum(r[6] for r in d["곳"]), "시도": by_side(d["곳"])}
    names = files.get("ev/places.json")
    d, t = fresh(files, "library.json", now)
    if d and d["곳"] and names and 8 <= now.hour < 22:
        v = groups(d["곳"])
        out["도서관"] = guesses(d, 5) | {"때": f"{t:%Y-%m-%d %H:%M}", "곳": len(v), "빈": sum(x[3] for x in v), "전체": sum(x[2] for x in v), "많은 곳": [[x[1], f"{SIDO[x[0][:2]]} {names[x[0]][0]}", x[3], x[2]] for x in v[:8]]}
    d, t = fresh(files, "office.json", now)
    if d and d["창구"] and working(now):
        v = totals(d["창구"])
        out["민원실"] = {"때": f"{t:%Y-%m-%d %H:%M}", "곳": [[n, w] for n, w, _ in v]}
    d, t = fresh(files, "airport.json", now)
    if d and (v := lanes(d["곳"], now)):
        wait = lambda gs: [w for g in gs for _, w in g]  # noqa: E731
        out["출국장"] = {"때": f"{t:%Y-%m-%d %H:%M}", "터미널": [[a, minutes(wait(v[a].values()))] for a in sorted(v)], "곳": [[f"{a}터미널 {g}번", minutes(wait([v[a][g]]))] for a in sorted(v) for g in sorted(v[a])]}
    d, t = fresh(files, "bike.json", now)
    if d and d["곳"] and names:
        v = by_city(d["곳"], names)
        out["자전거"] = {"때": f"{t:%Y-%m-%d %H:%M}", "합": sum(r[1] for r in v), "대여소": len(d["곳"]), "도시": v}
    return out
