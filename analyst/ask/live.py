"""「지금 홍대 붐벼?」 「송도 빈 충전기 있어?」처럼 지금을 묻는 질문에 답한다. 값은 now 브랜치(snapshots/now.py)의 것이다.
주차장 · 도서관 · 민원실 · 출국장 · 자전거는 spare.py가, 미세먼지는 air.py가 답한다.

파일이 크고 자주 바뀌어 물을 때 받는다. 아직 안 받은 파일이 필요하면 Missing을 내고, 부른 쪽이 받아 넣은 뒤 다시 묻는다.
휴대폰의 위치는 쓰지 않는다. 그래서 「근처」만으로는 답하지 않고 동네 이름을 부탁한다.
"""

import json
import re
from datetime import datetime, timedelta

from .easy import LIVE_ASKS, next_asks, oclock
from .left import lead
from .money import _bar, _ga, _no, _table
from .planner import NOUN, PART, VERB
from .town import OLD_GU, WORDS as COMMON
from .words import MORE

BASE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/now/"


class Missing(Exception):
    """받아 와야 하는 파일. 첫 인자가 BASE 아래의 경로이고, 함께 받을 것이 더 있으면 뒤에 잇는다."""


class Files:
    """받아 둔 파일. 못 받은 것은 None으로 넣는다."""

    def __init__(self):
        self.got = {}

    def put(self, path, text):
        try:
            self.got[path] = json.loads(text) if text else None
        except ValueError:
            self.got[path] = None

    def get(self, path):
        if path not in self.got:
            raise Missing(path)
        return self.got[path]

    def want(self, paths):
        """해마다 나뉜 파일처럼 여럿을 쓸 때 먼저 불러, 아직 없는 것을 한꺼번에 받게 한다. 하나씩 받으면 해가 쌓일수록 화면이 받는 횟수의 끝(site/worker.js)에 걸린다."""
        if miss := [p for p in paths if p not in self.got]:
            raise Missing(*miss)

    def renew(self):
        """질문이 새로 오면 충전소 목록(판이 바뀌면 경로도 바뀐다)과 지난 해의 지역 날씨만 남기고 다시 받는다."""
        self.got = {k: v for k, v in self.got.items() if k.startswith(("ev/list/", "ask/", "dashboard/", "analyst/")) and v is not None}


def clock(t, now=None):
    """오후 3시 25분. now를 주면 다른 날일 때 어제 · 내일을 붙인다."""
    day = {-1: "어제 ", 1: "내일 "}.get((t.date() - now.date()).days, "") if now else ""
    return day + oclock(t.hour, t.minute)


def eun(w):
    code = ord(re.sub(r"\(.*?\)$", "", w)[-1]) - 0xAC00  # 「홍대입구역(2호선)은」
    return w + ("은" if 0 <= code < 11172 and code % 28 else "는")


def late(t, now, unit=45):
    """값이 늦었을 때 맨 앞에 붙이는 말."""
    m = int((now - t).total_seconds() // 60)
    return f"새 값이 늦게 들어오고 있어 {m}분 전 값으로 답합니다. " if m > unit else ""


def since(t, now):
    """마지막으로 받은 때. 이틀 넘게 지났으면 날짜로."""
    return clock(t, now) if (now.date() - t.date()).days < 2 else f"{t.month}월 {t.day}일 {clock(t)}"


def _ok(text, read, credit, lines=(), charts=(), asks=()):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def unread(q, known):
    """질문에서 알아듣지 못한 말."""
    pat = re.compile(rf"(?:{known}|{NOUN}|{VERB}|{PART}|{MORE}|\d+)+")
    return list(dict.fromkeys(w for w in re.findall(r"\w+", q) if not pat.fullmatch(w)))


# ── 서울 주요 장소 ────────────────────────────────────────────────

SEOUL = "서울특별시 실시간 도시데이터(SKT, KT 통신 자료로 추정)"
LEVEL = ["여유", "보통", "약간 붐빔", "붐빔"]
IS = {"여유": "한산합니다", "보통": "크게 붐비지 않습니다", "약간 붐빔": "조금 붐빕니다", "붐빔": "많이 붐빕니다"}
WILL = {"여유": "한산할", "보통": "크게 붐비지 않을", "약간 붐빔": "조금 붐빌", "붐빔": "많이 붐빌"}
BUSY = r"붐[비벼볐빌빕빈빔]\w*|혼잡\w*|북적\w*|북새통|미어터\w*|인파|사람\S*\s*(?:얼마나|제일|가장|너무|엄청|더)?\s*(?:많|몰[려리린]|몰렸|적|없|있|바글)\w*|몇\s*명\S*\s*(?:있|모)\w*|바글\w*|핫한|핫해"
CALM = r"(?<![북남])한산(?![면도성대]|동(?![네안]))\w*|한적\w*|여유\w*|조용\w*|널널\w*|덜\s*붐\w*|안\s*붐\w*|사람\S*\s*(?:제일|가장|별로)?\s*(?:적|없)\w*"
NICK = {"홍대입구": "홍대입구역(2호선)", "코엑스": "강남 MICE 관광특구", "고터": "고속터미널역", "고속터미널": "고속터미널역", "이수역": "총신대입구(이수)역", "총신대": "총신대입구(이수)역", "총신대입구역": "총신대입구(이수)역",
        "광장시장": "광장(전통)시장", "성수": "성수카페거리", "성수역": "성수카페거리", "압구정": "압구정로데오거리", "서울역": "서울역", "남산": "남산공원", "남산타워": "남산공원", "서울숲": "서울숲공원", "롯데타워": "잠실롯데타워·석촌호수",
        "롯데월드타워": "잠실롯데타워·석촌호수", "롯데월드": "잠실 관광특구", "가로수길": "가로수길", "타임스퀘어": "영등포 타임스퀘어", "건대": "건대입구역", "마곡": "서울식물원·마곡나루역", "청량리": "청량리 제기동 일대 전통시장",
        "청담동": "청담동 명품거리", "북촌": "북촌한옥마을", "청계천": "종로·청계 관광특구", "종로": "종로·청계 관광특구", "광화문": "광화문광장", "경동시장": "청량리 제기동 일대 전통시장", "가산": "가산디지털단지역", "가디": "가산디지털단지역",
        "구디": "구로디지털단지역", "국립중앙박물관": "국립중앙박물관·용산가족공원", "상암": "DMC(디지털미디어시티)", "잠실야구장": "잠실종합운동장", "강남": "강남역", "샤로수길": "서울대입구역", "망리단길": "망원한강공원"}
SORT = [(r"한강\s*공원|한강", "한강공원", "한강공원"), (r"공원", "공원", "공원"), (r"시장", "시장", "시장"), (r"역(?=[은는이가 ]|\s|$)|지하철역|역세권", "역", "역"), (r"관광지|관광특구", "관광특구", "관광특구")]
FIT = r"(?:에서는|에서|에는|에|은|는|이|가|도|쪽|근처|주변|앞|거리|동|지금|이랑|랑|하고|과|와|보다|의|까지|으로|로|요|[,·/])*$"
PAST = r"어제|그제|지난|작년|아까|했었|붐볐|많았|있었|이었|였"
LATER = r"평소|보통|주말|요일|내일|모레|다음\s*주|크리스마스|연말|새해|설날|추석"


def mid(p):
    """「9만 6,000~9만 8,000명」처럼 범위로 오는 사람 수의 가운데. 그래프와 첫 화면 표가 같은 수를 쓰게 여기서만 정한다."""
    return (p[2] + p[3]) // 2


def aliases(names):
    """부르는 이름 → 장소 이름들. 「홍대」는 홍대 관광특구와 홍대입구역 둘 다."""
    out = {}
    add = lambda k, v: len(k) > 1 and v not in out.setdefault(k, []) and out[k].append(v)  # noqa: E731
    for n in names:
        add(n, n)
        add(n.replace(" ", ""), n)
        for part in re.split(r"[·()]", n):
            part = part.strip()
            for k in {part, part.replace(" ", ""), re.sub(r"\s*관광특구$|(?<=..)역$", "", part)} - {"서울", "역", "전통", "2호선", "이수", "시장", "디지털미디어시티)"}:
                add(k, n)
    if "홍대" in out and "홍대입구역(2호선)" in names:
        add("홍대", "홍대입구역(2호선)")
    for k, v in NICK.items():
        if v in names:
            out[k] = [v] + [x for x in out.get(k, []) if x != v]
    return out


def places(q, names):
    """질문이 말한 장소들. [[맨 앞이 답할 곳, 이름이 비슷한 다른 곳…], …]와 그 말을 뺀 질문."""
    by, found = aliases(names), []
    for k in sorted(by, key=len, reverse=True):
        m = re.search(rf"(?<![가-힣A-Za-z]){re.escape(k)}(?=(\S*))", q, re.I)
        if m and re.fullmatch(FIT, re.sub(rf"(?:{BUSY}|{CALM})\S*$|[?.!]+$", "", m[1])):
            found.append((m.start(), by[k]))
            q = q[:m.start()] + " " * len(k) + q[m.end():]
    return [v for _, v in sorted(found)], q


def crowd_head(p, now):
    t = datetime.strptime(p[4], "%Y-%m-%d %H:%M")
    return f"{eun(p[0])} 지금 {IS[p[1]]}({clock(t, now)} 기준)."


def men(a, b):
    """사람 수. 서울시가 범위로 준다."""
    f = lambda v: f"{v // 10000}만" + (f" {v % 10000:,}" if v % 10000 else "") if v >= 10000 else f"{v:,}"  # noqa: E731
    return (f"{f(a)}~{f(b)}" if a != b else f(b)) + (" 명" if f(b)[-1] == "만" else "명")


NOTE = "단계는 그곳의 평소 사람 수와 비교한 것이라, 사람이 많아도 「여유」일 수 있습니다."


def today(data, now):
    """서울 장소들의 지금 값. {이름: 줄}. 두 시간 넘게 새 값이 없는 곳은 서울시가 그때 함께 낸 예상에서 지금 시각의 것을 쓰고, 줄 끝에 마지막 값의 때를 붙인다.
    일곱 날의 값으로 재니(2026-12-26~2027-01-01) 열두 시간 뒤까지 사람 수는 9% 안팎 어긋났고 단계는 68%가 맞았다. 마지막 값을 그대로 쓰면 여섯 시간 뒤에 40%가 어긋난다."""
    out = {}
    for p in (data or {}).get("곳", []):
        t = datetime.strptime(p[4], "%Y-%m-%d %H:%M")
        if now - t <= timedelta(hours=2):
            out[p[0]] = p
        elif near := [x for x in hours(p) if abs(x[0] - now) <= timedelta(minutes=40)]:
            at, level, a, b = min(near, key=lambda x: abs(x[0] - now))
            out[p[0]] = [p[0], level, a, b, f"{at:%Y-%m-%d %H:%M}", [x for x in p[5] if datetime.strptime(x[0], "%Y-%m-%d %H:%M") > at], p[4]]
    return out


def foretold(rows, now):
    """예상으로 답할 때 맨 앞에 붙이는 말."""
    old = min((p[6] for p in rows if len(p) > 6), default=None)
    return f"새 값이 {since(datetime.strptime(old, '%Y-%m-%d %H:%M'), now)} 뒤로 들어오지 않아, 서울시가 그때 낸 예상으로 답합니다. 사람 수는 실제와 보통 10% 안팎으로 다릅니다. " if old else ""


def hours(p):
    return [(datetime.strptime(t, "%Y-%m-%d %H:%M"), lv, a, b) for t, lv, a, b in p[5]]


def said_hour(q, now):
    """질문이 말한 앞으로의 시각. 없으면 None."""
    m = re.search(r"(오전|오후|아침|저녁|밤|새벽)?\s*(\d{1,2})\s*시(?!간)", q)
    if m and int(m[2]) < 25:
        h = int(m[2]) % 24
        if h < 12 and (m[1] in ("오후", "저녁", "밤") or not m[1] and h <= now.hour):
            h += 12
        t = now.replace(hour=h, minute=0, second=0, microsecond=0)
    elif m := re.search(r"(\d{1,2}|한|두|세|네)\s*시간\s*(?:뒤|후|있다)", q):
        n = {"한": 1, "두": 2, "세": 3, "네": 4}.get(m[1]) or int(m[1])
        return (now + timedelta(hours=n, minutes=30)).replace(minute=0, second=0, microsecond=0)
    else:
        h = next((h for w, h in ((r"새벽", 2), (r"점심", 12), (r"저녁", 19), (r"밤", 22), (r"퇴근", 18), (r"오후", 15), (r"이따|있다가|나중", (now.hour + 2) % 24)) if re.search(w, q)), None)
        if h is None:
            return None
        t = now.replace(hour=h, minute=0, second=0, microsecond=0)
        if t.hour == now.hour:
            return None
    return t if t > now else t + timedelta(days=1)


def crowd(q, files, now):
    """서울 주요 장소가 지금 붐비는지. 그런 질문이 아니면 None."""
    if not re.search(rf"{BUSY}|{CALM}", q) or re.search(r"살아|사는|살고|거주|주민|인구|일하|직장|집값|전세|매매|아파트|가게|카페가|전기|전력|수요|코스피|코스닥|주식|날씨|충전", q):
        return None
    only = not re.search(r"붐|혼잡|북적|한산|한적|인파|바글|미어터|핫", q)  # 「사람 많아?」만으로는 사는 사람을 묻는 것일 수 있다
    asked = re.search(r"지금|현재|방금|실시간|요즘\s*핫|오늘", q)
    if not asked and re.search(r"(?:한산|한적|조용)한\s*(?:구|군|시|시군구|동네|동)(?=[은는이가\s?.!]|$)", q):
        return None  # 「서울에서 한적한 구」는 명소가 지금 붐비는지가 아니라 사는 사람이 적은 곳을 묻는다. town.py가 답한다
    data = files.get("seoul.json") if files else None
    now = now.replace(tzinfo=None)
    rows = today(data, now)
    said, rest = places(q, list(rows))
    if now.weekday() > 4:  # 주말에 「주말인데 안 붐비는 데」를 물으면 오늘이다
        rest = re.sub(r"(?<!다음 )(?<!다음)(?<!다다음 주 )(?:이번\s*)?(?:(?:새해\s*)?첫\s*)?주말(?:인데|이라|에는|에|엔)?(?!\s*(?:마다|보통|평소))", " ", rest)
    if only and not said and not (asked and re.search(r"어디|곳|데|서울", q)):
        return None
    if re.search(r"도로|차가?\s*막|교통|버스|지하철\s*(?:안|칸)|출국장|비행기", q):
        return _no("길이 막히는지, 지하철이나 버스 안이 붐비는지는 답하지 못합니다. 서울 주요 장소에 사람이 얼마나 있는지는 답할 수 있습니다.")
    if not rows:
        return _no("지금 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    if re.search(PAST, q):
        return _no("지난 때에 얼마나 붐볐는지는 답하지 않습니다. 지금과 앞으로 몇 시간만 답할 수 있습니다.")
    some = next(iter(rows.values()))
    end = max(t for p in rows.values() for t, *_ in hours(p)) if some[5] else now
    want = said_hour(rest, now)
    if (re.search(LATER, rest) and not (want and want <= end)) or want and want > end:
        return _no(f"서울시가 몇 시간 뒤까지만 예상해서, {clock(end, now)}까지만 답할 수 있습니다.")
    left = unread(re.sub(rf"{BUSY}|{CALM}", " ", rest), r"서울|시내|근처|주변|인근|부근|관광특구|관광지|공원|한강|역|시장|곳|데|장소|동네|지역|사람|명|놀러|가기|갈|가도|갈까|가면|나들이|데이트|조금|이따가?|있다가|나중에?|방금|실시간|뒤|후|오늘|동|어디\w*|누가|둘|상태|상황|정도|순|top|TOP|추천\w*|많이|괜찮\w*|몰[려리린렸]\w*|택시\w*|기사\w*|손님\w*|배달\w*|대리(?:운전)?\w*|장사\w*|버스킹\w*|푸드\s*트럭\w*")
    if not said:
        if left and not re.search(r"서울", q):
            return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 서울시가 사람 수를 재는 곳이 아니거나, 알아듣지 못했습니다. 서울의 역, 시장, 공원, 관광지 {len(rows)}곳만 답할 수 있습니다. 예: 「{LIVE_ASKS[0]}」")
        return crowd_rank(q, rows, now, want, lead(left))
    if len(said) > 1:
        two = sorted((rows[s[0]] for s in said), key=lambda p: (-LEVEL.index(p[1]), -p[3]))
        a, b = two[0], two[1]
        text = (f"지금은 {_ga(a[0])} 더 붐빕니다." if a[1] != b[1] else f"지금은 둘 다 {IS[a[1]]}." if len(two) == 2 else f"지금은 {_ga(a[0])} 가장 붐비는 편입니다.") + " "
        text += " ".join(f"{eun(p[0])} 「{p[1]}」 단계이고, {men(p[2], p[3])}쯤 있습니다." for p in two) + f" {clock(datetime.strptime(a[4], '%Y-%m-%d %H:%M'), now)} 기준입니다. {NOTE}"
        return _ok(lead(left) + foretold(two, now) + text, "지금 붐비는 정도 비교", SEOUL, _table(["장소", "단계", "사람"], [(p[0], p[1], men(p[2], p[3])) for p in two]), [_bar("지금 있는 사람 어림", "명", [(p[0], mid(p)) for p in two])], LIVE_ASKS)
    p, others = rows[said[0][0]], [rows[n] for n in said[0][1:3]]
    t, ahead = datetime.strptime(p[4], "%Y-%m-%d %H:%M"), hours(p)
    front = lead(left) + (foretold([p], now) or late(t, now, 60))
    top, low = (max(ahead, key=lambda x: x[3]), min(ahead, key=lambda x: x[3])) if ahead else (None, None)
    here = f"사람은 {men(p[2], p[3])}쯤 있고, 단계는 「{p[1]}」입니다."
    if want and ahead:
        w = min(ahead, key=lambda x: abs(x[0] - want))
        text = f"{eun(p[0])} {clock(w[0], now)}에 {WILL[w[1]]} 것으로 봅니다. 그때 사람은 {men(w[2], w[3])}쯤일 것으로 서울시가 예상합니다. 지금({clock(t, now)})은 {men(p[2], p[3])}쯤 있고, 단계는 「{p[1]}」입니다."
    elif ahead and re.search(r"언제|몇\s*시", rest):
        calm = re.search(CALM, q)
        w = low if calm else top
        text = f"{eun(p[0])} {clock(w[0], now)}쯤 가장 {'한산할' if calm else '붐빌'} 것으로 봅니다({clock(end, now)}까지의 예상). 그때 사람은 {men(w[2], w[3])}쯤일 것으로 서울시가 예상합니다. 지금({clock(t, now)})은 {men(p[2], p[3])}쯤 있습니다."
    else:
        text = f"{crowd_head(p, now)} {here}"
        if ahead:
            text += (f" 앞으로는 {clock(top[0], now)}에 {men(top[2], top[3])}으로 가장 많을 것으로 서울시가 예상합니다." if top[3] > p[3] else
                     f" 앞으로는 점점 줄어 {clock(low[0], now)}에는 {men(low[2], low[3])}쯤일 것으로 서울시가 예상합니다." if low[3] < p[2] else "")
    text += "".join(f" 가까운 {eun(o[0])} 「{o[1]}」 단계입니다." for o in others) + f" {NOTE}"
    chart = [{"꼴": "선", "제목": f"{p[0]}에 있는 사람 어림, 점선은 예상", "단위": "명", "x": ["지금"] + [f"{x[0].hour}시" for x in ahead], "값": [{"이름": "사람", "y": [mid(p)] + [mid(x) for x in ahead], "점선": True}]}] if len(ahead) > 2 else []
    lines = _table(["때", "단계", "사람"], [("지금", p[1], men(p[2], p[3]))] + [(clock(x[0], now), x[1], men(x[2], x[3])) for x in ahead])
    return _ok(front + text, f"{p[0]}의 지금", SEOUL, lines, chart, [a for a in LIVE_ASKS if p[0] not in a])


def crowd_rank(q, rows, now, want, front):
    """「지금 제일 붐비는 곳은?」"""
    kind = next(((name, key) for pat, name, key in SORT if re.search(pat, re.sub(rf"{BUSY}", " ", q))), None)
    v = [p[:6] for p in rows.values() if not kind or (p[0].split("(")[0].endswith("역") if kind[1] == "역" else kind[1] in p[0])]
    if want:  # 말한 시각의 예상으로 바꿔 줄 세운다
        v = [[p[0], *min(hours(p), key=lambda x: abs(x[0] - want))[1:], p[4]] for p in v if p[5]]
    calm = bool(re.search(CALM, q))
    if not v:
        return _no("그런 곳은 서울시가 사람 수를 재는 곳에 없습니다.")
    v.sort(key=lambda p: (LEVEL.index(p[1]), p[3]) if calm else (-LEVEL.index(p[1]), -p[3]))
    if calm:  # 원래 사람이 적은 산이나 유적보다, 갈 만한 곳이 많다는 것을 수로 알린다
        n = sum(p[1] == "여유" for p in v)
    else:
        n = sum(p[1] == "붐빔" for p in v)
    t = datetime.strptime(max(p[4] for p in v), "%Y-%m-%d %H:%M")
    where = f"서울 {kind[0] if kind else '주요 장소'} {len(v)}곳"
    when = f"{clock(want, now)}에" if want else "지금"
    head = f"{when} {where} 가운데 {'가장 한산한' if calm else '가장 붐비는'} 곳은 {v[0][0]}" + ("일 것으로 봅니다" if want else "입니다") + f"({clock(t, now)} {'예상' if want else '기준'})."
    if not calm and not want and v[0][1] not in ("붐빔", "약간 붐빔"):  # 이른 아침에 「보통」인 공원을 가장 붐빈다고 하지 않는다
        most = max(v, key=lambda p: p[3])
        head = f"지금 {where} 가운데 평소보다 붐비는 곳은 없습니다({clock(t, now)} 기준). " + (f"사람은 {most[0]}에 가장 많습니다({men(most[2], most[3])}쯤). " if most is not v[0] else "") + f"평소와 비교한 단계로는 {v[0][0]}이 가장 높습니다.".replace(f"{v[0][0]}이", _ga(v[0][0]))
    text = f"{head} 사람은 {men(v[0][2], v[0][3])}쯤이고, 단계는 「{v[0][1]}」입니다."
    if len(v) > 3:
        text += " 그다음은 " + ", ".join(p[0] for p in v[1:4]) + "입니다."
    text += f" 「{'여유' if calm else '붐빔'}」 단계인 곳은 모두 {n}곳입니다." if n else " 「붐빔」 단계인 곳은 없습니다." if not calm else ""
    text += f" 같은 단계에서는 사람이 {'적은' if calm else '많은'} 곳을 앞에 뒀습니다. {NOTE}"
    lines = _table(["장소", "단계", "사람"], [(p[0], p[1], men(p[2], p[3])) for p in v[:20]])
    return _ok(front + (foretold(rows.values(), now) or late(t, now, 60)) + text, f"{where} 줄 세우기", SEOUL, lines, [_bar("있는 사람 어림", "명", [(p[0].split("(")[0], mid(p)) for p in v[:8]]) | {"말": [p[1] for p in v[:8]]}], LIVE_ASKS)


# ── 전기차 충전기 ─────────────────────────────────────────────────

CHARGE = r"충전기|충전\s*(?:요금|비용|가격)|충전소|충전할|충전\s*(?:자리|되는|가능|하는\s*곳)|(?:전기차|급속|완속|초급속)\s*충전"
SIDO = {"11": "서울", "12": "전남광주", "26": "부산", "27": "대구", "28": "인천", "30": "대전", "31": "울산", "36": "세종", "41": "경기", "43": "충북", "44": "충남", "47": "경북", "48": "경남", "50": "제주", "51": "강원", "52": "전북"}
SAY = {"서울특별시": "11", "서울시": "11", "부산시": "26", "대구시": "27", "인천시": "28", "대전시": "30", "울산시": "31", "세종시": "36", "경기도": "41", "충청북도": "43", "충청남도": "44", "경상북도": "47", "경상남도": "48", "제주도": "50", "강원도": "51",
       "전라북도": "52", "전라남도": "12", "전남": "12"} | {v: k for k, v in SIDO.items()}
LANDMARK = {"홍대입구역": ("11440", "서교동"), "홍대입구": ("11440", "서교동"), "홍대": ("11440", "서교동"), "강남역": ("11680", "역삼동"), "건대입구역": ("11215", "화양동"), "건대": ("11215", "화양동"), "신촌": ("11410", "창천동"),
            "코엑스": ("11680", "삼성동"), "잠실역": ("11710", "잠실동"), "성수역": ("11200", "성수동2가"), "서울역": ("11170", "동자동"), "판교": ("41130", "판교동"), "가로수길": ("11680", "신사동")}
CENTER = "한국환경공단 전기자동차 충전소 정보"
KEPT = "아파트 안과 주민, 직원 전용은 뺐습니다."
GO = "가는 동안 다른 차가 먼저 쓸 수 있습니다."


KEEP = timedelta(hours=12)  # 새 상태가 안 와도 이만큼은 마지막 상태로 대략 답한다


def still(t, now):
    """새 상태가 세 시간 넘게 안 왔을 때 맨 앞에 붙이는 말. 엿새의 기록으로 재니(2026-12-26~31) 빈 충전기가 있던 충전소의 95%(세 시간 뒤), 91%(열두 시간 뒤)에 여전히 있었다."""
    if now - t <= timedelta(hours=3):
        return late(t, now)
    return f"충전기의 새 상태가 {since(t, now)} 뒤로 들어오지 않아, 그때의 상태로 대략 답합니다. 지난 기록으로 보면 이만큼 지나도 빈 충전기가 있던 충전소 열 곳 가운데 아홉 곳에는 여전히 빈 것이 있었습니다. "


def open_now(text, now):
    """이용 시간 글로 본, 지금 열려 있나. 알 수 없으면 None."""
    if re.search(r"24\s*시간|상시", text):
        return True
    if now.weekday() > 4 and "평일" in text and not re.search(r"주말|토|휴일", text):
        return False
    spans = re.findall(r"(\d{1,2})\s*(?::|시)\s*(\d\d)?\s*[~\-]\s*(\d{1,2})\s*(?::|시)\s*(\d\d)?", text)
    if len(spans) != 1:
        return None
    a, b, c, d = (int(x or 0) for x in spans[0])
    at, start, end = now.hour * 60 + now.minute, a * 60 + b, c * 60 + d
    return start <= at < end if start < end else at >= start or at < end


KNOWN = re.compile(rf"(?:{NOUN}|{VERB}|{PART}|{MORE}|대|개|곳|빈|비[었어]\w*)+")


def find(q, names):
    """질문이 말한 곳: 시도 코드, [(시군구 코드, 구 이름 또는 "")], [(시군구 코드, 동, 충전소 수)], 나머지 말, 그 시도에 없는 이름.

    이름은 낱말의 앞에서부터 가장 길게 맞춘다. 시군구 코드는 시까지만 있어 「수원시 영통구」의 구는 이름으로 함께 돌려준다."""
    gu, dong = {}, {}
    short = lambda n: {n, n[:-1] if len(n) > 2 else n}  # noqa: E731
    for zs, (name, dongs, inner) in names.items():
        for n in short(name):
            gu.setdefault(n, []).append((zs, ""))
        for g in inner:
            for n in short(g):
                gu.setdefault(n, []).append((zs, g))
        for d, n in dongs.items():
            stem = re.sub(r"\d*(?:동\d*가?|[읍면]|\d가)$", "", d)
            for k in {d, *({stem} if len(stem) > 1 and stem not in COMMON and not KNOWN.fullmatch(stem) else ()), *({stem + "동"} if stem and "동" in d else ())}:
                dong.setdefault(k, []).append((zs, d, n))
    # 옛 광주광역시는 2026년 7월부터 「전남광주」의 다섯 구라, 「광주」만으로는 경기 광주시와 가릴 수 없다. 「광주 북구」는 북구로 좁혀진다
    old = [(z, "") for z in names if z[:2] == "12" and names[z][0].endswith("구")]
    for n in ("광주", "광주광역시"):
        gu[n] = (gu.get(n, []) if n == "광주" else []) + old
    side, at, spots, rest, lost = None, None, None, [], ""
    for word in re.findall(r"[^\s,·/?!.]+", q):
        mark = next((k for k in LANDMARK if word.startswith(k) and re.fullmatch(FIT, word[len(k):])), None)
        if mark and LANDMARK[mark][0] in names:
            zs, d = LANDMARK[mark]
            spots = [(zs, d, names[zs][1].get(d, 0))]
            continue
        for n in range(len(word), 1, -1):
            k, tail = word[:n], word[n:]
            k = re.sub(r"제?\d+동$", "동", k)
            if not re.fullmatch(rf"(?:{PART}|역|쪽|근처|주변|지역|안|내|시내|빈|{CHARGE})*", tail):
                continue
            if k in SAY and (k not in gu or not side):
                side = SAY[k]
            elif k in gu and not (at and k in dong and not k.endswith(("구", "군", "시"))):
                zone = {z for z, _ in at} if at else None
                hit = [x for x in gu[k] if (not side or x[0][:2] == side) and (not zone or x[0] in zone)]
                lost = lost if hit else k
                at = hit or at
            elif k in dong:
                zone = {z for z, _ in at} if at else None
                hit = [x for x in dong[k] if (not side or x[0][:2] == side) and (not zone or x[0] in zone)]
                lost = lost if hit else k
                spots = hit or spots
            else:
                continue
            if re.search(CHARGE, tail):
                rest.append("충전기")
            break
        else:
            rest.append(word)
    return side, at, spots, " ".join(rest), lost


MANY = 45  # 한 번에 받을 충전소 목록의 수. 시도 가운데 경기가 가장 많다


def lists(files, st, zss):
    """시군구들의 목록을 한꺼번에 받게 한다."""
    need = [p for zs in zss if (p := f"ev/list/{st['판']}/{zs}.json") not in files.got]
    if need:
        raise Missing(*need)


def fast_wide(files, st, names, side, fast, t, now):
    """시도에서 급속(완속)만 센 것과, 빈 것이 많은 충전소. 목록을 못 받았으면 None."""
    zss = [z for z in st["상태"] if z in names and z[:2] == side]
    if len(zss) > MANY:
        return None
    lists(files, st, zss)
    v = load_spots(files, st, zss)
    if v is None:
        return None
    want = lambda kw: kw >= 100 if fast == 100 else kw > 0 if fast == 1 else kw < 0  # noqa: E731
    free, count, best = {}, {"2": 0, "3": 0, "0": 0}, []
    for zs, name, addr, _, _, hour, kws, _, on in v:
        if open_now(hour, now) is False:
            continue
        pick = [c for kw, c in zip(kws, on) if want(kw)]
        for c in pick:
            count[c if c in count else "0"] += 1
        n = pick.count("2")
        free[names[zs][0]] = free.get(names[zs][0], 0) + n
        if n:
            best.append((n, len(pick), name, addr))
    kind = {1: "급속 충전기", -1: "완속 충전기", 100: "초급속(100kW 이상) 충전기"}[fast]
    rows, best = sorted(free.items(), key=lambda x: -x[1]), sorted(best, reverse=True)
    text = f"{SIDO[side]}에는 지금 비어 있는 {_ga(kind)} {count['2']:,}대 있습니다({clock(t, now)} 기준). 지금 문을 연 곳의 {sum(count.values()):,}대 가운데 {count['3']:,}대는 충전 중이고, {count['0']:,}대는 고장이거나 상태를 알 수 없습니다."
    if len(rows) > 2:
        text += f" 가장 많은 곳은 {rows[0][0]}({rows[0][1]:,}대)이고, 그다음은 {rows[1][0]}({rows[1][1]:,}대)입니다."
    for n, total, name, addr in best[:3]:
        text += f" 「{name}」({addr})에는 {total}대 가운데 {n}대가 비어 있습니다."
    text += f" {KEPT} {GO} 구나 동 이름을 넣어 물어보면 가까운 충전소를 더 알려 드립니다."
    return _ok(text, f"{SIDO[side]}의 빈 {kind}", CENTER, _table(["곳", f"빈 {kind}"], [(k, f"{x:,}대") for k, x in rows]), [_bar(f"지금 비어 있는 {kind}", "대", rows[:10])] if len(rows) > 2 else [], LIVE_ASKS)


def load_spots(files, st, zss):
    """시군구들의 충전소 [시군구 코드, 이름, 주소, 동, 운영, 이용 시간, 출력들, 구, 상태 글자들]. 목록과 상태의 수가 어긋나면 None."""
    out = []
    for zs in zss:
        got = files.get(f"ev/list/{st['판']}/{zs}.json")
        if got is None or sum(len(s[5]) for s in got) != len(st["상태"][zs]):
            return None
        i = 0
        for s in got:
            out.append([zs, s[0].lstrip("_ "), *s[1:], st["상태"][zs][i:i + len(s[5])]])  # 「_형지글로벌…」처럼 밑줄이 붙어 오는 이름이 있다
            i += len(s[5])
    return out


WIDE = {"위례": ("송파구 장지동", "성남 수정구 창곡동", "하남시 학암동")}  # 여러 시군구에 걸친 신도시. 충전소의 주소는 법정동으로 적혀 있다


def across(q, files, now):
    """「위례에 빈 충전기 있어?」. 걸쳐 있는 동마다 물어 첫 문장들을 이어 답한다. 그런 이름이 없으면 None."""
    name = next((n for n in WIDE if re.search(rf"(?<![가-힣]){n}(?!동)", q)), None)
    if not name:
        return None
    got = [charge(re.sub(rf"{name}(?:신도시)?", d, q, count=1), files, now) for d in WIDE[name]]
    good = [r for r in got if r and r["됨"]]
    if not good:
        return got[0]
    head = [re.split(r"(?<=[다요]\.) ", r["답"][r["답"].index(next(s for s in re.split(r"(?<=[다요]\.) ", r["답"]) if "기준)" in s)):])[0] for r in good]
    old = re.match(r"새 값이 늦게[^.]*\. |충전기의 새 상태가[^.]*\. [^.]*\. ", good[0]["답"])
    return good[0] | {"답": (old[0] if old else "") + f"{eun(name)} {', '.join(WIDE[name])}에 걸쳐 있어 나누어 답합니다. {' '.join(head)} {KEPT} {GO}", "읽은 뜻": f"{name}의 빈 충전기", "줄": [x for r in good for x in [*r["줄"], ""]][:-1], "그래프": []}


def charge(q, files, now):
    """빈 충전기. 그런 질문이 아니면 None."""
    if not re.search(CHARGE, q) or re.search(r"휴대폰|핸드폰|보조\s*배터리|폰\s*충전", q):
        return None
    if a := across(q, files, now):
        return a
    if re.search(r"수소", q):
        return _no("수소충전소 자료는 없습니다. 전기차 충전기가 지금 비어 있는지는 답할 수 있습니다.")
    if re.search(r"요금|가격|비용|얼마(?!나)|싼|비싼|할인", q):
        return _no("충전 요금 자료는 없습니다. 충전기가 지금 비어 있는지는 답할 수 있습니다.")
    if re.search(rf"{PAST}|{LATER}|늘었|늘어|증가", q):
        return _no("충전기는 지금 상태만 답할 수 있습니다. 지난 기록과 앞날은 답하지 않습니다.")
    st, names = (files.get("ev/state.json"), files.get("ev/places.json")) if files else (None, None)
    now = now.replace(tzinfo=None)
    t = datetime.fromisoformat(st["때"]).replace(tzinfo=None) if st else None
    if not st or not names or now - t > KEEP:
        return _no("지금 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    side, at, spots, rest, lost = find(q, names)
    fast = 1 if re.search(r"(?<!초)급속|고속\s*충전|빨리|빠른", q) else 100 if "초급속" in q else -1 if "완속" in q else 0
    known = rf"{CHARGE}|전기차|전기|자동차|차|충전|초?급속|완속|고속|빨리|빠른|자리|남은|남아|비[었어은]\w*|빈|주차장?|대|개|곳|데|사용|이용|가능\w*|할|동네|근처|주변|가까운|여기|내|우리|나|제|집|위치|시내|군데\w*|몇|어디|추천\w*|찾아\w*|실시간|구|시|동|지역|구별|시별"
    left = [w for w in unread(rest, known)]
    if side == "36" and not at and not spots:
        at, side = [(z, "") for z in names if z[:2] == "36"], None
    if lost and side:
        new = OLD_GU.get((SIDO[side], lost if lost.endswith("구") else lost + "구"))
        return _no(f"{SIDO[side]} {eun(lost)} 2026년 7월에 {new}로 바뀌었습니다. 새 이름으로 물어보세요." if new else f"{SIDO[side]}에서 「{lost}」{eun(lost)[len(lost):]} 찾지 못했습니다. 시, 구, 동 이름을 다시 확인해 주세요.")
    if not (side or at or spots):
        if re.search(r"근처|주변|가까운|여기|우리\s*(?:동네|집)|내\s*위치", q) and not left:
            return _no(f"어느 동네인지 알 수 없습니다. 휴대폰의 위치는 쓰지 않으니 동네 이름을 넣어 물어보세요. 예: 「{LIVE_ASKS[2]}」")
        if left:
            return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 찾지 못했습니다. 시, 구, 동 이름으로 물어보세요. 예: 「{LIVE_ASKS[2]}」")
    full = lambda zs, g="": f"{SIDO.get(zs[:2], '')} {names[zs][0]} {g}".strip().replace("세종 세종시", "세종시")  # noqa: E731
    front, tell = still(t, now), ""
    if spots:
        by = {}
        for zs, d, n in spots:
            by.setdefault(zs, [0, set()])
            by[zs][0] += n
            by[zs][1].add(d)
        rank = sorted(by, key=lambda z: -by[z][0])
        if len(rank) > 1 and by[rank[0]][0] < 4 * by[rank[1]][0]:
            return _no(f"이름이 같은 곳이 여럿입니다({', '.join(full(z) for z in rank[:4])}{' 등' if len(rank) > 4 else ''}). 시나 구 이름을 함께 적어 주세요. 예: 「{full(rank[0])} {sorted(by[rank[0]][1])[0]} 빈 충전기 있어?」")
        if len(rank) > 1:
            tell = f"같은 이름이 {full(rank[1])}{' 등' if len(rank) > 2 else ''}에도 있지만, 충전소가 가장 많은 곳으로 답합니다. "
        zss, dongs = rank[:1], by[rank[0]][1]
        where = f"{full(rank[0])} {', '.join(sorted(dongs))}"
    elif at:
        if len(at) > 1:
            cities = sorted(full(*x) for x in at)
            return _no(f"이름이 같은 곳이 여럿입니다({', '.join(cities[:5])}{' 등' if len(cities) > 5 else ''}). 시나 도 이름을 함께 적어 주세요. 예: 「{cities[0]} 빈 충전기 있어?」")
        zss, dongs, where = [at[0][0]], None, full(*at[0])
    elif side and fast and (r := fast_wide(files, st, names, side, fast, t, now)):
        return r | {"답": front + lead(left) + r["답"]}
    else:
        return wide(q, st, names, side, t, now, front + lead(left + (["급속" if fast > 0 else "완속"] if fast else [])))
    v = load_spots(files, st, zss)
    if v is None:
        return _no("충전소 목록을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    v = [s for s in v if not dongs or s[3] in dongs]
    if at and at[0][1] and not dongs:
        v = [s for s in v if s[7] == at[0][1]]
    named = [w for w in left if any(w in s[1] or w in s[4] for s in v)]  # 「부평 이마트 충전기」
    for w in named:
        v = [s for s in v if w in s[1] or w in s[4]] or v
    left = [w for w in left if w not in named]
    want = lambda kw: kw >= 100 if fast == 100 else kw > 0 if fast == 1 else kw < 0 if fast else True  # noqa: E731
    rows = []
    for zs, name, addr, _, _, hour, kws, _, on in v:
        pick = [(kw, c) for kw, c in zip(kws, on) if want(kw)]
        if pick:
            rows.append({"이름": name, "주소": addr, "시간": hour, "열림": open_now(hour, now), "급속": [c for kw, c in pick if kw > 0], "완속": [c for kw, c in pick if kw < 0], "최고": max(abs(kw) for kw, _ in pick)})
    kind = {0: "충전기", 1: "급속 충전기", -1: "완속 충전기", 100: "초급속(100kW 이상) 충전기"}[fast]
    place = where + (f"의 {', '.join(named)}" if named else "")
    if not rows:
        return _no(f"{place}에는 누구나 쓸 수 있는 {_ga(kind)} 자료에 없습니다. {KEPT}")
    live = [r for r in rows if r["열림"] is not False]
    n = lambda c, k=("급속", "완속"), rs=live: sum(r[x].count(c) for r in rs for x in k)  # noqa: E731
    total, free = sum(len(r["급속"]) + len(r["완속"]) for r in live), n("2")
    stamp = f"({clock(t, now)} 기준)"
    if re.search(r"몇\s*(?:개|대|곳|군데)|개수|대수", q) and not re.search(r"비[었어은]|(?<![가-힣])빈|지금|남[은아]|자리", q):  # 「충전소 몇 개야」는 지금 빈 것이 아니라 모두 몇 곳인지를 물은 것이다
        front += f"{place}에서 누구나 쓸 수 있는 충전소는 {len(rows):,}곳이고, {eun(kind)} 모두 {sum(len(r['급속']) + len(r['완속']) for r in rows):,}대입니다. "
    if free:
        text = f"{place}에는 지금 비어 있는 {_ga(kind)} {free:,}대 있습니다{stamp}."
        text += f" 급속이 {n('2', ('급속',)):,}대, 완속이 {n('2', ('완속',)):,}대입니다." if not fast else ""
    else:
        text = f"{place}에는 지금 비어 있는 {_ga(kind)} 없습니다{stamp}." if total else f"{place}의 {eun(kind)} 지금 문을 연 곳이 없습니다{stamp}."
    top = sorted((r for r in live if "2" in r["급속"] + r["완속"]), key=lambda r: (-min(r["급속"].count("2"), 4), -r["급속"].count("2"), -r["최고"], -r["완속"].count("2")))
    for r in top[:3]:
        k = "급속" if "2" in r["급속"] else "완속"
        text += f" 「{r['이름']}」({r['주소']})에는 {k} {len(r[k])}대 가운데 {r[k].count('2')}대가 비어 있습니다."
    text += f" {place} 전체로는 {total:,}대 가운데 {n('3'):,}대는 충전 중이고, {n('0'):,}대는 고장이거나 상태를 알 수 없습니다." if total else ""
    shut = len(rows) - len(live)
    text += f" {KEPT}" + (f" 지금 문을 닫은 {shut}곳도 뺐습니다." if shut else "") + (f" {GO}" if free else "")
    cell = lambda r, k: f"{r[k].count('2')}/{len(r[k])}" if r[k] else "-"  # noqa: E731
    lines = _table(["충전소", "빈 급속", "빈 완속", "이용 시간", "주소"], [tuple(str(x).replace("|", "/") for x in (r["이름"], cell(r, "급속"), cell(r, "완속"), r["시간"] or "-", r["주소"])) for r in top[:20]]) if top else []
    return _ok(lead(left) + front + tell + text, f"{place}의 빈 {kind}", CENTER, lines, [], LIVE_ASKS)


def most(st, names, zss, side, where, kind, front):
    """충전기가 많은 구 · 시 · 군이나 시도. 고장이거나 쓰는 중인 것도 센다."""
    n = {}
    for z in zss:
        k = SIDO.get(z[:2], "") if kind == "시도" or kind in ("곳", "데", "지역") and not side else names[z][0] if side else f"{SIDO.get(z[:2], '')} {names[z][0]}"
        if kind in ("구", "시", "군") and not k.endswith(kind) or kind == "도시" and k.endswith("군"):
            continue
        n[k] = n.get(k, 0) + sum(st["상태"][z].count(x) for x in "230")
    v = sorted(((k, x) for k, x in n.items() if x), key=lambda r: -r[1])
    if len(v) < 2:
        return _no(f"{where}에서 비교할 곳을 찾지 못했습니다. 예: 「서울에서 충전기 제일 많은 구」")
    word = {"곳": "시도" if not side else "곳", "데": "시도" if not side else "곳", "지역": "시도" if not side else "곳", "동네": "시군구"}.get(kind, kind)
    text = f"{where}에서 전기차 충전기가 가장 많은 {eun(word)} {v[0][0]}({v[0][1]:,}대)입니다. 그다음은 " + ", ".join(f"{k}({x:,}대)" for k, x in v[1:4]) + f"입니다. {len(v)}곳을 비교했습니다. 쓰는 중이거나 고장 난 것도 셌습니다. {KEPT}"
    return _ok(front + text, f"{where}에서 충전기가 많은 {word}", CENTER, _table(["곳", "충전기"], [(k, f"{x:,}대") for k, x in v[:30]]), [_bar("누구나 쓸 수 있는 충전기", "대", v[:10])], LIVE_ASKS)


def wide(q, st, names, side, t, now, front):
    """시도나 전국. 충전소 목록을 받지 않고 상태만 센다."""
    zss = [z for z in st["상태"] if z in names and (not side or z[:2] == side)]
    where = SIDO[side] if side else "전국"
    if (m := re.search(r"(?:많은|많이\s*있는)\s*(시군구|시도|도시|동네|구|시|군|곳|데|지역)(?=[은는이가\s?.!]|$)", q)) and not re.search(r"비[었어은]|(?<![가-힣])빈|지금|남[은아]|자리", q):  # 「충전소 많은 구 어디」는 지금 빈 것이 아니라 얼마나 깔려 있는지를 물었다
        return most(st, names, zss, side, where, m[1], front)
    free = {}
    for z in zss:
        k = names[z][0] if side else SIDO.get(z[:2], "")
        free[k] = free.get(k, 0) + st["상태"][z].count("2")
    c = {x: sum(st["상태"][z].count(x) for z in zss) for x in "230"}
    v = sorted(free.items(), key=lambda x: -x[1])
    total = sum(c.values())
    text = f"{where}에는 지금 비어 있는 충전기가 {c['2']:,}대 있습니다({clock(t, now)} 기준). 누구나 쓸 수 있는 {total:,}대 가운데 {c['3']:,}대는 충전 중이고, {c['0']:,}대는 고장이거나 상태를 알 수 없습니다."
    if len(v) > 2:
        text += f" 빈 충전기가 가장 많은 곳은 {v[0][0]}({v[0][1]:,}대)이고, 그다음은 {v[1][0]}({v[1][1]:,}대)입니다."
    text += f" {KEPT} 구나 동 이름을 넣어 물어보면 어느 충전소가 비었는지 알려 드립니다."
    return _ok(front + text, f"{where}의 빈 충전기", CENTER, _table(["곳", "빈 충전기"], [(k, f"{x:,}대") for k, x in v]), [_bar("지금 비어 있는 충전기", "대", v[:10])] if len(v) > 2 else [], LIVE_ASKS)


def _later(p, now):
    """가장 붐비는 곳의 앞날. 서울시가 함께 주는 열두 시간의 예상 가운데 사람이 가장 많을 때(더 늘지 않으면 가장 적을 때)를 말한다. 없으면 빈 문자열."""
    rest = [x for x in hours(p) if x[0] > now]
    if not rest:
        return ""
    top, low = max(rest, key=lambda x: x[3]), min(rest, key=lambda x: x[3])
    if top[3] > p[3]:
        return f"{eun(p[0])} {clock(top[0], now)}에 {men(top[2], top[3])}으로 가장 많을 것으로 봅니다."
    return f"{eun(p[0])} 사람이 줄어 {clock(low[0], now)}에는 {men(low[2], low[3])}쯤일 것으로 봅니다." if low[3] < p[2] else ""


def _flow(flow, now):
    """붐비는 곳의 수가 앞으로 어떻게 될지. 없으면 빈 문자열."""
    rest = [(datetime.strptime(t, "%Y-%m-%d %H:%M"), n) for t, n in flow[1:]]
    rest = [r for r in rest if r[0] > now]
    if not rest:
        return ""
    (up, most), (down, least), have = max(rest, key=lambda r: r[1]), min(rest, key=lambda r: r[1]), flow[0][1]
    if most > have:
        return f"{clock(up, now)}에는 붐비는 곳이 {most}곳으로 늘 것으로 봅니다."
    return f"{clock(down, now)}에는 붐비는 곳이 {f'{least}곳으로 줄' if least else '없을'} 것으로 봅니다." if least < have else "앞으로 몇 시간 동안은 붐비는 곳이 늘지 않을 것으로 봅니다."


def board(files, now):
    """첫 화면 「지금」 탭의 재료. 받지 못한 것은 뺀다."""
    out, now = {}, now.replace(tzinfo=None)
    rows = list(today(files.get("seoul.json"), now).values())
    if rows:
        ahead = {}
        for p in rows:
            for t, level, *_ in p[5]:
                ahead.setdefault(t, []).append(level)
        busy = lambda levels: sum(x in LEVEL[2:] for x in levels)  # noqa: E731
        top = sorted(rows, key=lambda p: (-LEVEL.index(p[1]), -p[3]))[:8]
        out["서울"] = {"때": max(p[4] for p in rows), "곳": len(rows), "단계": [[x, sum(p[1] == x for p in rows)] for x in reversed(LEVEL)],
                     "붐비는 곳": [[p[0], p[1], mid(p)] for p in top],
                     "사람 많은 곳": [[p[0], p[1], mid(p)] for p in sorted(rows, key=mid, reverse=True)[:8]],  # 단계는 평소와 견준 것이라 붐비는 곳과 다르다
                     "흐름": [["", busy(p[1] for p in rows)]] + [[t, busy(v)] for t, v in sorted(ahead.items()) if len(v) > .9 * len(rows)]}
        if old := min((p[6] for p in rows if len(p) > 6), default=None):
            out["서울"]["마지막 값"] = old
        out["서울"]["앞날"] = [_later(top[0] if top[0][1] in LEVEL[2:] else max(rows, key=mid), now), _flow(out["서울"]["흐름"], now)]
    st, names = files.get("ev/state.json"), files.get("ev/places.json")
    if st and names and now - datetime.fromisoformat(st["때"]).replace(tzinfo=None) < KEEP:
        by = {}
        for z, s in st["상태"].items():
            v = by.setdefault(SIDO.get(z[:2], "그 밖"), [0, 0, 0])
            for i, x in enumerate("230"):
                v[i] += s.count(x)
        out["충전기"] = {"때": st["때"][:16].replace("T", " "), "합": [sum(v[i] for v in by.values()) for i in range(3)], "시도": sorted(([k, v[0], sum(v)] for k, v in by.items()), key=lambda r: -r[1])}
    from . import air, spare, warn  # 서로 부르는 사이라 여기서 부른다
    return out | air.board(files, now) | spare.board(files, now) | warn.board(files, now)


def reply(question, files, now):
    """files가 None이면 이 자료를 아예 쓸 수 없는 곳(수집 실행 등)이다."""
    q = question.strip()
    from . import air, spare
    r = charge(q, files, now) or air.reply(q, files, now) or spare.reply(q, files, now) or crowd(q, files, now)
    if r is None:
        return None
    if not r["됨"]:
        return r
    asks = [a for a in r.get("예시") or [] if a not in LIVE_ASKS]  # 그 답에만 붙인 것이 있으면 먼저
    return r | {"예시": [a for a in dict.fromkeys([*asks, *next_asks(r)]) if a != question][:4]}
