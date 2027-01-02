"""「새해에 해 몇 시에 떠?」 「내일 부산 일몰은?」 「해가 제일 짧은 날은?」 — 해가 뜨고 지는 시각.

받아 오는 자료 없이 날짜와 위도 · 경도로 계산한다(미국 해양대기청이 공개한 태양 위치 식). 한국천문연구원처럼 해의 윗부분이
수평선에 닿는 때를 뜨고 지는 때로 본다. 땅의 높이는 넣지 않으므로 산에 가린 곳은 더 늦게 뜨고 일찍 진다.
"""

import re
from datetime import date, timedelta
from math import acos, asin, cos, degrees, pi, radians, sin, tan

from . import words
from .easy import oclock

CREDIT = "출처: 날짜와 위도, 경도로 계산한 값(미국 해양대기청 태양 위치 식)"
AT = {  # 곳 → (위도, 경도). 시와 군은 시청 둘레, 나머지는 해돋이를 보러 가는 자리
    "서울": (37.57, 126.98), "인천": (37.46, 126.71), "수원": (37.26, 127.03), "대전": (36.35, 127.38), "세종": (36.48, 127.29), "청주": (36.64, 127.49), "천안": (36.82, 127.11),
    "춘천": (37.88, 127.73), "원주": (37.34, 127.92), "강릉": (37.75, 128.88), "속초": (38.21, 128.59), "동해": (37.52, 129.11), "삼척": (37.45, 129.17), "태백": (37.16, 128.99),
    "대구": (35.87, 128.60), "포항": (36.02, 129.34), "경주": (35.86, 129.22), "안동": (36.57, 128.73), "울진": (36.99, 129.40), "영덕": (36.42, 129.37), "구미": (36.12, 128.34),
    "부산": (35.18, 129.08), "울산": (35.54, 129.31), "창원": (35.23, 128.68), "통영": (34.85, 128.43), "거제": (34.88, 128.62), "진주": (35.18, 128.11),
    "광주": (35.16, 126.85), "전주": (35.82, 127.15), "군산": (35.97, 126.74), "목포": (34.81, 126.39), "여수": (34.76, 127.66), "순천": (34.95, 127.49), "완도": (34.31, 126.76), "해남": (34.57, 126.60),
    "서산": (36.78, 126.45), "보령": (36.33, 126.61), "당진": (36.89, 126.65), "태안": (36.75, 126.30), "제주": (33.50, 126.53), "서귀포": (33.25, 126.56), "울릉도": (37.48, 130.90), "독도": (37.24, 131.87),
    "정동진": (37.69, 129.03), "간절곶": (35.36, 129.36), "호미곶": (36.08, 129.57), "해운대": (35.16, 129.16), "광안리": (35.15, 129.12), "성산일출봉": (33.46, 126.94), "향일암": (34.59, 127.80), "왜목마을": (37.05, 126.53), "정서진": (37.56, 126.60), "땅끝마을": (34.30, 126.52),
}
ALSO = {"제주도": "제주", "울릉": "울릉도", "성산": "성산일출봉", "왜목": "왜목마을", "땅끝": "땅끝마을", "남산": "서울"}
NEAR = {"경기": "수원", "강원": "춘천", "충북": "청주", "충남": "천안", "전북": "전주", "전남": "순천", "전남광주": "광주", "경북": "안동", "경남": "창원", "제주": "제주"}  # 표에 없는 시와 군은 그 도의 가운데쯤 되는 도시로 답한다
COAST = {"양양": "속초"}  # 도의 가운데 도시보다 가까운 곳
CITIES = ["서울", "인천", "대전", "대구", "광주", "울산", "부산", "제주"]
RISE = r"일출|해\s*돋이|해\s*뜨|해\s*뜰|해뜬"
SET = r"일몰|해\s*넘이|해\s*지는|해\s*질|노을|석양"
SUN = r"(?<![가-힣])해(?:가|는|도)?\s*(?:(?:몇\s*시|언제|제일|가장|빨리|일찍|늦게|먼저|오늘|내일|보통|어디|어느\s*게)\S*\s*)*"
UP, DOWN = rf"{RISE}|{SUN}(?:뜨|떠|뜬|뜰|떴|돋)\S*", rf"{SET}|{SUN}(?:지(?=[는나니면고요지]|\s|[?.!]|$)|져|질|졌|넘어가)\S*|(?:몇\s*시|언제)\S*\s*(?:어두워|깜깜해|캄캄해)\S*"
LENGTH = r"(?:낮|밤|(?<![가-힣])해)(?:이|가|의|는)?\s*(?:길이\S*|(?:(?:제일|가장)\s*)?(?:긴|짧은|길|짧)\S*)|낮\s*시간\S*"
SOLSTICE = r"동짓날|동지(?!들)|하짓날|하지(?=[는가에]?\s|$)"
CLOUD = r"(?:구름|흐[리린릴려]|흐림|맑)\S*(?:\s*(?:많|끼|껴|낄|있|없|않)\S*)*"
OTHER = r"전기|전력|수요|SMP|smp|가격|도매|태양광|발전|집값|아파트|기온|날씨|추[워운울웠]|더[워운울웠]|일조"


def times(day, lat, lon):
    """그날 해가 뜨는 때와 지는 때(한국 시각, 자정부터 몇 분)."""
    mid = 720 - 4 * lon + 540  # 균시차를 빼기 전의 한낮
    out = []
    for side in (-1, 1):
        t = mid + side * 360
        for _ in range(3):  # 그 시각의 태양 위치로 다시 맞춘다
            c = (day.toordinal() - 730120 + (t - 540) / 1440 - .5) / 36525  # 2000년 1월 1일 정오부터 백 년 단위
            mean, anom, ecc = radians((280.46646 + c * 36000.76983) % 360), radians(357.52911 + c * 35999.05029), .016708634 - c * .000042037
            center = (1.914602 - .004817 * c) * sin(anom) + .019993 * sin(2 * anom) + .000289 * sin(3 * anom)
            node = radians(125.04 - 1934.136 * c)
            long = radians(degrees(mean) + center - .00569 - .00478 * sin(node))
            tilt = radians(23.439291 - .0130042 * c + .00256 * cos(node))
            decl, y = asin(sin(tilt) * sin(long)), tan(tilt / 2) ** 2
            shift = 4 * degrees(y * sin(2 * mean) - 2 * ecc * sin(anom) + 4 * ecc * y * sin(anom) * cos(2 * mean) - y * y / 2 * sin(4 * mean) - 1.25 * ecc ** 2 * sin(2 * anom))
            half = degrees(acos(cos(radians(90.833)) / (cos(radians(lat)) * cos(decl)) - tan(radians(lat)) * tan(decl)))
            t = mid - shift + side * 4 * half
        out.append(t)
    return tuple(out)


def clock(t):
    return oclock(*divmod(round(t), 60))


def span(minutes):
    h, m = divmod(round(minutes), 60)
    return f"{h}시간" + (f" {m}분" if m else "")


def when(q, today, gone=0):
    """(날, 때를 뺀 질문). gone은 해를 말하지 않은 날짜가 며칠 전까지면 지난 그날로 볼지. 때를 말하지 않았으면 오늘. 읽지 못하는 때(3월, 지난주)는 말로 남아 뒤에서 걸린다."""
    q = re.sub(r"(?:크리스마스|성탄절?)\s*이브", "12월 24일", q)
    q = re.sub(r"(?:올해|새해)(?:의|에)?\s*(?:맨\s*)?첫\s*(?=일출|해돋이|해(?:가|는)?\s*(?:\S+\s+){0,3}(?:뜨|뜬|뜰|떠|떴))", "1월 1일 ", q)
    q = re.sub(r"크리스마스|성탄절", "12월 25일", re.sub(r"(?:(?:내년|신년|새해)\s*)?(?:새해|신정|신년)(?:\s*첫\s*(?:날|해(?!\s*(?:돋|가|(?:\S+\s+){0,3}(?:뜨|뜰|떠|떴|뜬))))?)?|내년\s*첫\s*날|(?<!\d)1월\s*첫\s*날|첫\s*해(?=\s|$)", "1월 1일", q))
    for pat, n in ((r"그저께|그제", -2), (r"어제", -1), (r"글피", 3), (r"내일\s*모레|모레", 2), (r"내일", 1), (r"오늘|지금|요즘|현재", 0)):
        if re.search(pat, q):
            return today + timedelta(days=n), re.sub(rf"(?:{pat})(?:은|는|의|에)?", " ", q)
    if m := re.search(r"이번\s*주말|주말|토요일|일요일", q):
        sunday = "일요일" in m[0] or today.weekday() == 6 and "토요일" not in m[0]
        return today + timedelta(days=((6 if sunday else 5) - today.weekday()) % 7), q.replace(m[0], " ")
    m = re.search(r"(?:(20\d\d)년\s*|(작년|지난해|올해|내년)\s*)?(\d{1,2})월\s*(\d{1,2})일(?:은|는|의|에)?", q)
    if m:
        year = int(m[1]) if m[1] else today.year + {"작년": -1, "지난해": -1, "내년": 1}.get(m[2], 0)
        try:
            d = date(year, int(m[3]), int(m[4]))
            if not (m[1] or m[2]) and (today - d).days > gone and not re.search(r"[떴졌었았]", q):  # 해를 말하지 않으면 다가오는 날이다
                d = d.replace(year=year + 1)
        except ValueError:
            return today, q
        return d, q.replace(m[0], " ")
    return today, q


def _out(text, read, asks, table=(), chart=()):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [CREDIT], "줄": list(table), "그래프": list(chart), "예시": asks,
            "풀이": ["해의 윗부분이 수평선에 닿는 때입니다. 산이나 건물에 가린 곳에서는 더 늦게 뜨고 더 일찍 집니다. 해가 뜨기 30분쯤 전부터, 진 뒤 30분쯤까지는 바깥이 어느 정도 밝습니다."]}


def extreme(q, today, name):
    """낮이 가장 긴 날과 짧은 날."""
    year = today.year + (-1 if re.search(r"작년|지난해", q) else 1 if "내년" in q else 0)
    m = re.search(r"(20\d\d)년", q)
    year = int(m[1]) if m else year
    days = [date(year, 1, 1) + timedelta(days=n) for n in range(365)]
    long = lambda d: (lambda x: x[1] - x[0])(times(d, *AT[name]))  # noqa: E731
    top, low = max(days, key=long), min(days, key=long)
    short = bool(re.search(r"동지|동짓", q) or re.search(r"짧", q) and "밤" not in q or re.search(r"밤\S*\s*(?:(?:제일|가장)\s*)?(?:긴|길)", q))
    one, two = (low, top) if short else (top, low)
    a, b = times(one, *AT[name])
    text = (f"{year}년에 낮이 가장 {'짧은' if short else '긴'} 날은 {one.month}월 {one.day}일입니다. {name}에서는 {clock(a)}에 해가 떠서 {clock(b)}에 지고, 낮이 {span(b - a)}입니다. "
            f"낮이 가장 {'긴' if short else '짧은'} 날은 {two.month}월 {two.day}일({span(long(two))})입니다. 앞뒤 하루이틀은 낮의 길이가 1분도 다르지 않습니다.")
    months = [date(year, m, 21) for m in range(1, 13)]
    return _out(text, f"{year}년 {name}의 낮 길이", ["내일 해 몇 시에 떠?", "새해 첫날 해돋이 시각"], chart=[
        {"꼴": "막대", "제목": f"{name}의 낮 길이(달마다 21일)", "단위": "시간", "x": [f"{d.month}월" for d in months], "값": [{"이름": "낮", "y": [round(long(d) / 60, 1) for d in months]}]}])


AGO = r"(?:(\d+)\s*(일|주일?|달|개월)|(일주일|이\s*주일?|한\s*달|두\s*달|석\s*달|세\s*달|보름|열흘))\s*(?:전|사이|동안|만에|새)\S*"
SHIFTED = r"(?:빨라|늦어|길어|짧아|앞당겨|바뀌|달라)[졌지]\S*|(?:빨라|늦어)진\S*"


def shifted(q, today):
    """「일주일 동안 해 뜨는 시간 얼마나 빨라졌어」 「한 달 전보다 해 얼마나 길어졌어」. 그때와 오늘의 시각을 비교한다. 아니면 None."""
    if not re.search(SHIFTED, q) or not re.search(rf"{UP}|{DOWN}|{LENGTH}|(?<![가-힣])해(?:가|는)?\s*(?:(?:얼마나|많이|좀)\s*)*(?:길어|짧아)|(?<![가-힣])낮(?:이|은)?\s*(?:(?:얼마나|많이|좀)\s*)*(?:길어|짧아)", q) or re.search(OTHER, q):
        return None
    m, word = re.search(AGO, q), ""
    if m:
        n = int(m[1]) * {"일": 1, "주": 7, "주일": 7, "달": 30, "개월": 30}[m[2]] if m[1] else {"일주일": 7, "이주": 14, "이주일": 14, "한달": 30, "두달": 61, "석달": 91, "세달": 91, "보름": 15, "열흘": 10}[m[3].replace(" ", "")]
        word = f"{m[1]}{m[2]}" if m[1] else m[3]
    elif re.search(r"지난\s*달|저번\s*달", q):
        n, word = 30, "한 달"
    elif re.search(r"지난\s*주|저번\s*주", q) or not re.search(r"동지|하지|작년|지난|어제|올해|\d", q):
        n, word = 7, "일주일"
    else:
        return None
    if not 0 < n <= 200:
        return None
    known = AT | {k: AT[v] for k, v in ALSO.items()}
    name = next((k for k in sorted(known, key=len, reverse=True) if k in q), "")
    front, name = ("" if name else "지역 이름이 없어 서울 시각으로 답합니다. "), name or "서울"
    old = today - timedelta(days=n)
    (a, b), (c, d) = times(old, *known[name]), times(today, *known[name])
    min_ = lambda v: "거의 그대로입니다" if abs(v) < .5 else f"{abs(round(v))}분 {'늦어졌습니다' if v > 0 else '빨라졌습니다'}"  # noqa: E731
    long = round(d - c) - round(b - a)  # 적는 시각과 길이가 분 단위라 차이도 그 값으로 낸다(「44분에서 47분으로 2분」이라 하던 것)
    to = lambda t: clock(t) + ("으로" if clock(t).endswith("분") else "로")  # noqa: E731
    rise, down = f"해 뜨는 때는 {clock(a)}에서 {to(c)} {min_(round(c) - round(a))}. ", f"해 지는 때는 {clock(b)}에서 {to(d)} {min_(round(d) - round(b))}. "
    size = f"낮의 길이는 {span(b - a)}에서 {span(d - c)}으로 " + ("거의 그대로입니다. " if abs(long) < .5 else f"{abs(round(long))}분 {'길어졌습니다' if long > 0 else '짧아졌습니다'}. ")
    parts = [size, rise, down] if re.search(LENGTH + r"|길어|짧아", q) and not re.search(rf"{UP}|{DOWN}", q) else [down, rise, size] if re.search(DOWN, q) and not re.search(UP, q) else [rise, down, size]
    text = f"{front}{word} 사이에 {name}에서 " + parts[0] + "".join(parts[1:])
    text += "낮은 12월 하순부터 6월 하순까지 길어지고, 그 뒤로 다시 짧아집니다. 해가 가장 늦게 뜨는 때는 1월 초라, 낮이 길어지기 시작해도 해 뜨는 때는 며칠 더 늦어집니다." if today.month in (12, 1) else "낮은 12월 하순부터 6월 하순까지 길어지고, 그 뒤로 다시 짧아집니다."
    table = ["| 날 | 해 뜨는 때 | 해 지는 때 | 낮의 길이 |", "| --- | --- | --- | --- |", f"| {old.month}월 {old.day}일 | {clock(a)} | {clock(b)} | {span(b - a)} |", f"| {today.month}월 {today.day}일 | {clock(c)} | {clock(d)} | {span(d - c)} |"]
    return _out(text, f"{name}의 해 뜨고 지는 때, {word} 전과 오늘", ["내일 해 몇 시에 떠?", "올해 낮이 제일 긴 날은?"], table)


def near(word, town):
    """표에 없는 곳을 대신할 도시. 어디인지 모르면 빈 글자."""
    if re.sub(r"[시군]$", "", word) in COAST:
        return COAST[re.sub(r"[시군]$", "", word)]
    got = town.find(word)[0] if town is not None else []
    if isinstance(got, str) or len(got) != 1:
        return ""
    sidos = {town.t.loc[min(c[1]), "시도"] for c in got[0]}
    side = next(iter(sidos)) if len(sidos) == 1 else ""
    return side if side in AT else NEAR.get(side, "")


BY = r"(?:(?P<반나절>새벽|아침|오전|오후|저녁)\s*)?(?P<시>\d{1,2})\s*시\s*(?:(?P<분>\d{1,2})\s*분|(?P<반>반))?\s*(?:보다\s*)?(?P<쪽>이전|전|이후|후|지나서?|넘어서?|빨리|일찍|먼저|늦게)(?:에는|에|엔|이?야|인가\S*)?(?=[\s?.!]|$)"


def before(q, today, town, now):
    """「양양 일출 7시 전에 떠?」. 말한 시각과 견준 말을 첫 문장으로. 그런 말이 아니면 None."""
    m = re.search(BY, q)
    if not m or not re.search(rf"{UP}|{DOWN}|{SUN}|일출|일몰", q) or re.search(OTHER + r"|몇\s*시", q):
        return None
    rest = " ".join(f"{q[:m.start()]} {q[m.end():]}".split())
    down = bool(re.search(DOWN, rest)) and not re.search(UP, rest)
    r = reply(rest, today, town, now)
    got = r and r["됨"] and re.fullmatch(r"(\d{4})-(\d\d)-(\d\d) (.+)의 해 뜨고 지는 때", r["읽은 뜻"])
    if not got or got[4] not in AT:
        return None
    real = round(times(date(*map(int, got.groups()[:3])), *AT[got[4]])[down])
    hour = int(m["시"])
    hour += 12 if hour < 12 and (m["반나절"] in ("오후", "저녁") or down) else 0
    gap = real - hour * 60 - (30 if m["반"] else int(m["분"] or 0))
    did = next(w for w in ("떴습니다", "뜹니다", "졌습니다", "집니다") if w in r["답"])
    big, small = divmod(abs(gap), 60)
    far = " ".join([*([f"{big}시간"] if big else []), *([f"{small}분"] if small else [])])
    head = f"{clock(real - gap)}에 맞춰 {did}. " if not gap else f"{clock(real - gap)}보다 {far} {'늦게' if gap > 0 else '먼저'} {did}. "
    return r | {"답": head + r["답"]}


def reply(question, today, town=None, now=None):
    """해가 뜨고 지는 시각이나 낮의 길이를 묻지 않았으면 None. now(지금 시각)를 주면 오늘 이미 뜨거나 진 해를 지난 일로 말한다."""
    q = words.spell(question)
    if r := shifted(q, today):
        return r
    if r := before(q, today, town, now):
        return r
    up, down, length, solstice = (re.search(p, q) for p in (UP, DOWN, LENGTH, SOLSTICE))
    if not (up or down or length or solstice) or re.search(OTHER, q):
        return None
    known = AT | {k: AT[v] for k, v in ALSO.items()}
    pat = rf"(?<![가-힣])({'|'.join(sorted(known, key=len, reverse=True))})(?:특별자치시|특별시|광역시|시|군)?(?=\s|$|[?.!,]|에서|에|은|는|이랑|랑|하고|과|와|이|가|의|도|보다|중|일출|일몰|해)"
    said = list(dict.fromkeys(ALSO.get(m, m) for m in re.findall(pat, q)))
    rest = re.sub(pat + r"(?:에서는|에서|에는|에|은|는|이랑|랑|하고|과|와|이|가|의|도|보다)?", " ", q)
    most = re.search(r"(?:제일|가장)\s*(?:긴|짧|길)|(?:긴|짧은)\s*날", q)
    where = re.search(r"어디\S*|어느\s*(?:게|곳|지역)\S*|(?:곳|지역|(?<!가는)데)(?=\s|[은는이가]|$)|지역별\S*", rest)
    if solstice and not (up or down) or length and most:
        rest = re.sub(rf"{SOLSTICE}|{LENGTH}|올해|작년|지난해|내년|20\d\d년", " ", rest)
        day = None
    else:
        if solstice:  # 「동지에 해 몇 시에 져?」
            rest = re.sub(SOLSTICE + r"|날", lambda m: ("12월 22일 " if "동" in m[0] else "6월 21일 ") if m[0] != "날" else " ", rest)
        half = re.sub(r"(\d{1,2}월)(?!\s*\d)(?:에는|에|은|의)?", r"\1 15일 ", rest)
        whole, rest = half != rest, half
        day, rest = when(rest, today, gone=30)  # 이틀 전의 1월 1일을 한 해 뒤로 보내지 않는다
    rest = re.sub(f"{UP}|{DOWN}|{LENGTH}", " ", rest)
    cloud = re.search(CLOUD, rest) and (up or down)
    rest = re.sub(CLOUD, " ", rest) if cloud else rest
    known = re.compile(r"(?:(?:새벽|아침|저녁|오전|오후)(?:에|엔|에는)?|시[간각]\w*|몇|언제\w*|제일|가장|빨리\w*|일찍\w*|늦게|늦은|먼저|빠\w*|빨라\w*|늦\w*|거|것|걸|날\w*|뜨\w*|떠\w*|뜰\w*|뜬\w*|져\w*|질\w*|지나요|지는|지나\w*|첫|볼|수|있\w*|볼까\w*|보려\w*|보러\w*|보기\w*|좋은|알려\w*|얼마\w*|뭐\w*|야|이야|예요|이에요|인가요?|우리|나라|한국|전국\w*|"
                       r"였\w*|이었\w*|곳\w*|데|어디\w*|어느|게|지역\w*|되\w*|돼\w*|보통|정도|쯤\w*|좀|줘|중에?서?|해|시|에|은|는|이|가|의|을|를)+")
    left = [w for w in re.findall(r"\w+", rest) if not known.fullmatch(w)]
    if left:
        if not re.search(rf"{RISE}|일몰|몇\s*시|시각|시간|언제", q):
            return None  # 「해가 지나면」처럼 다른 뜻의 「해」일 수 있다
        place = re.sub(r"(?<=..)(?:에서|에|은|는|의)$", "", left[0])
        if len(left) == 1 and not said and (city := near(place, town)):
            r = reply(question.replace(left[0], f" {city} ", 1), today, now=now)
            return r and (r | {"답": f"{place}의 시각은 따로 계산해 두지 않아 가까운 {city} 시각으로 답합니다. " + r["답"] + " 몇 분 다를 수 있습니다."} if r["됨"] else r)
        return {"됨": False, "답": f"「{left[0]}」 때문에 답하지 못했습니다. 해가 뜨고 지는 시각은 날짜와 시, 군 이름으로 물어보세요. 예: 「내일 부산 일출 시각」", "예시": ["새해 첫날 해돋이 시각", "내일 부산 일출 시각"]}
    front = "한 달 사이에도 조금씩 달라져 가운데인 15일로 답합니다. " if day and whole else ""
    front += "" if said or where else "지역 이름이 없어 서울 시각으로 답합니다. "
    front += "구름이 낄지는 자료에 없어 해가 뜨고 지는 시각만 답합니다. " if cloud else ""
    if day is None:
        return extreme(q, today, said[0] if said else "서울")
    at = f"{day:%Y-%m-%d}"
    names = said or CITIES
    got = {k: times(day, *AT[k]) for k in names}
    word = "뜨" if up or not down else "지"
    i = 0 if word == "뜨" else 1
    table = ["| 곳 | 해 뜨는 때 | 해 지는 때 |", "| --- | --- | --- |"] + [f"| {k} | {clock(a)} | {clock(b)} |" for k, (a, b) in got.items()]
    asks = [x for x in ("새해 첫날 해돋이 시각", f"내일 {names[0]} 일몰 시각", "올해 낮이 제일 긴 날은?") if x != question][:2]
    if len(said) > 1 or where:
        late = re.search(r"늦", q)
        pool = got if len(said) > 1 else {k: times(day, *v) for k, v in AT.items()}
        v = sorted(pool.items(), key=lambda kv: -kv[1][i] if late else kv[1][i])
        gone = day < today or day == today and re.search(r"[떴졌]", q)
        text = f"{at} 해가 가장 {'늦게' if late else '먼저'} {('뜬' if i == 0 else '진') if gone else word + '는'} 곳은 {v[0][0]}입니다({clock(v[0][1][i])}). " if len(v) > 2 else f"{at} 해는 {v[0][0]}에서 {'더 늦게' if late else '먼저'} {'뜹' if i == 0 else '집'}니다({clock(v[0][1][i])}). "
        text += "그다음은 " + ", ".join(f"{k}({clock(t[i])})" for k, t in v[1:5]) + "입니다."
        text += "" if len(said) > 1 else f" 이름난 해돋이 자리와 주요 도시 {len(pool)}곳을 비교했습니다."
        return _out(front + text, f"{at} 해 {word}는 때 비교", asks, table if len(said) > 1 else [])
    name = said[0] if said else "서울"
    a, b = times(day, *AT[name])
    past = [day < today or day == today and now is not None and now.hour * 60 + now.minute >= t for t in (a, b)]  # 떴는지, 졌는지
    if length and not (up or down):
        text = f"{at} {name}의 낮은 {span(b - a)}입니다. {clock(a)}에 해가 떠서 {clock(b)}에 집니다."
    elif up and down or not i:
        text = f"{at} {name}에서는 {clock(a)}에 해가 {'떴습니다' if past[0] else '뜹니다'}. 지는 때는 {clock(b)}입니다. 낮의 길이는 {span(b - a)}입니다."
    else:
        text = f"{at} {name}에서는 {clock(b)}에 해가 {'졌습니다' if past[1] else '집니다'}. 뜨는 때는 {clock(a)}입니다. 낮의 길이는 {span(b - a)}입니다."
    if not said:
        text += " 다른 곳은 " + ", ".join(f"{k} {clock(got[k][i])}" for k in ("강릉", "부산", "제주") if k in got or got.setdefault(k, times(day, *AT[k]))) + "입니다."
    return _out(front + text, f"{at} {name}의 해 뜨고 지는 때", asks, table if not said else [])
