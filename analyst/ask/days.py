"""「설날 언제야?」 「추석까지 며칠 남았어?」 「다음 공휴일 언제야?」 「내년 공휴일 알려줘」 「오늘 무슨 요일이야?」에 답한다. 달력만 보고 답하고, 받는 자료가 없다.

날과 전기 · 날씨를 함께 물은 것은 넘긴다(통째로 맞는 말만 받는다). 공휴일은 holidays 꾸러미의 한국 달력이고, 대체공휴일이 들어 있다. 갑자기 정해지는 임시공휴일은 없을 수 있다.
"""

import re
from datetime import date, timedelta

import holidays

from .money import _table
from .words import HOLIDAY, holiday, near_break

ASKS = ["설날 언제야?", "다음 공휴일 언제야?", "내년 공휴일 알려줘"]
YEAR = r"(?:(?P<해>올해|금년|이번|내년|다음\s*해|내후년|작년|지난해|20\d\d\s*년)(?:\s*(?:의|에|에는))?\s*)?(?:(?P<달>(?:다음|이번|이)\s*달|(?:1[0-2]|[1-9])\s*월)\s*(?:에\s*)?)?(?:다음\s*|돌아오는\s*|다가오는\s*)?"
NAMES = HOLIDAY | {r"제헌절": "제헌절", r"노동절|근로자의\s*날": "노동절"}
NAME = "|".join(f"(?:{p})" for p in NAMES)
TAIL = r"\s*(?:당일|날|연휴)?\s*(?:은|는|이|가|까지)?\s*"
END = r"(?:\s*(?:이었\S*|였\S*|이야|야|인가|인가요|이지|지|죠|이죠|이에요|예요|인지|입니까|이냐|냐|이니|니|더라|이더라|알려\S*|좀|궁금\S*|요|있\S*|남\S*|쉬\S*|놀\S*|돼|되\S*))*\s*[?.!~]*"
WHEN = r"(?:언제(?:부터)?(?:\s*(?:언제까지|까지))?(?:(?:이?야|이?고|이?에요|예요|인지|인가요?|이며|죠)?\s*[?,]?\s*(?:며칠|몇\s*일|얼마나)\s*(?:이나|간|동안)?\s*(?=쉬|놀))?|몇\s*월\s*며칠|며칠(?:날|이나|부터(?:\s*며칠까지)?)?|몇\s*일|무슨\s*요일|얼마나|날짜|쉬는\s*날|(?:대체\s*)?(?:공휴일|휴일)|빨간\s*날|쉬)"
ONE = re.compile(rf"{YEAR}(?P<이름>{NAME}){TAIL}(?P<말>{WHEN}){END}")
NEXT = re.compile(rf"(?:다음|다가오는|돌아오는|가장\s*가까운|제일\s*가까운)\s*(?:공휴일|빨간\s*날|쉬는\s*날|휴일|연휴)\s*(?:은|는|이|가|까지)?\s*{WHEN}?{END}")
LIST = re.compile(rf"{YEAR}(?:공휴일|빨간\s*날|쉬는\s*날|휴일|연휴)\s*(?:은|는|이|가|을)?\s*(?:언제|며칠(?:이나)?|몇\s*일|몇\s*번|목록|날짜|얼마나|총\s*며칠|알려\S*|뭐\S*){END}")
TODAY = re.compile(rf"(?P<날>오늘|내일|모레|어제|그제|그저께|글피)\s*(?:은|는|이|가)?\s*(?:며칠|몇\s*일|몇\s*월\s*며칠|무슨\s*요일|날짜|공휴일|쉬는\s*날|빨간\s*날){END}")
DATE = re.compile(rf"(?:(?P<해>20\d\d)년\s*)?(?P<달>\d{{1,2}})월\s*(?P<일>\d{{1,2}})일\s*(?:은|는|이|가|에|도)?\s*(?:무슨\s*요일|공휴일|쉬는\s*날|빨간\s*날|쉬[나는니어]\S*){END}")
SPARE = re.compile(rf"{YEAR}(?:에\s*)?대체\s*(?:공휴일|휴일)\s*(?:은|는|이|가|을)?\s*(?:언제|며칠(?:이나)?|몇\s*(?:일|번|개)|목록|날짜|알려\S*|있\S*|뭐\S*)?{END}")  # 「올해 대체공휴일 며칠」
DAY_ONLY = re.compile(rf"(?!.*(?:작년|지난|전기|날씨|[비눈]\s*[와오]|주가|환율))[^?\d]*(?<![월\d])(?<!월 )(?<!\d)(?P<일>\d{{1,2}})일(?:은|이|에|날)?\s*(?:인데|이라서?)?\s*[,.]?\s*(?:(?:그날|이날)(?:은|이)?\s*)?(?:무슨\s*요일|(?P<요>[월화수목금토일])요일|(?P<쉼>공휴일|쉬는\s*날|빨간\s*날|평일|주말)){END}")  # 「카드값 나가는 날이 15일인데 그날 토요일이야?」
LONG = re.compile(rf"{YEAR}(?:에\s*)?(?:(?:제일|가장|젤)\s*)?(?:긴\s*(?:연휴|휴일)|(?:황금|징검다리)\s*연휴|연휴\s*(?:가|는|이|중에|중)?\s*(?:(?:제일|가장|젤)\s*)?(?:긴|길)\S*)\s*(?:거|건|것|게|때|날)?\s*(?:은|는|이|가)?\s*(?:언제|며칠|뭐|있|알려|몇)?\S*{END}")
THIS = re.compile(rf"(?:이번|새해|신정|다가오는|다음)\s*연휴\s*(?:은|는|이|가)?\s*(?:{WHEN}|언제\s*(?:까지|끝\S*|시작\S*)|며칠(?:까지|간|동안)?){END}")
FIRST_WORK = re.compile(rf"(?:새해|내년|신년|올해)?\s*첫\s*(?:출근|평일|근무)(?:하는)?\s*(?:날|일)?\s*(?:은|는|이)?\s*(?:{WHEN}){END}")
LEAVE = re.compile(rf"(?=.*(?:언제|며칠|추천|길게|오래|길어|좋|날))(?!.*(?:수당|남은|몇\s*개|발생|규정|병가))(?!.*(?:날씨|비\s|눈\s|추[워운울웠]|더[워운울웠]|축제|전기|(?:여름|겨울|봄|가을)\s*휴가)){YEAR}(?:에\s*)?.*(?<![가-힣])(?:연차|월차|휴가)(?:는|를|을)?(?=\s|[하이]|$).*(?:길게|오래|이어|붙여|붙이|쓰면|써야|쓸까|쓰는|내면|낼까|좋|추천).*[?.!]*")
W = "월화수목금토일"
COUNT = {3: "사흘을", 4: "나흘을", 5: "닷새를", 6: "엿새를", 7: "이레를"}
CALL = {"설날": "설날", "추석": "추석", "기독탄신일": "크리스마스", "부처님오신날": "부처님 오신 날", "신정연휴": "새해 첫날"}


def on_days(q, today):
    """「올해 금요일이나 월요일에 쉬는 공휴일 언제야」. 그 요일에 드는 공휴일만 고른다."""
    want = sorted({W.index(x) for x in re.findall(r"([월화수목금토일])요일", q)})
    if not want or not re.search(r"공휴일|빨간\s*날|쉬는\s*날|휴일", q) or not re.search(r"올해|금년|내년|작년|지난해|20\d\d\s*년|언제|며칠|몇\s*번|있|알려|목록|인\s*날", q):
        return None
    rest = re.sub(r"(?:20\d\d\s*년|올해|금년|내년|작년|지난해|[월화수목금토일]요일|공휴일|빨간\s*날|쉬는(?:\s*날)?|휴일|겹치는|걸리는|걸린|끼는|낀|붙은|언제|며칠|몇\s*(?:번|일|개)|알려|목록|있|이나|또는|이랑|하고|날)(?:에는|에|인|이|은|는|을|의|과|와|이?야|이?지|어|나|니|줘|요|이나|이에요|예요)*", " ", q)
    if re.sub(r"[\s?.!,~]", "", rest):
        return None
    year = year_of(next(iter(re.findall(r"올해|금년|내년|작년|지난해|20\d\d\s*년", q)), None), today) or today.year
    rows = [r for r in calendar(year) if r[0].weekday() in want]
    name = "이나 ".join(f"{W[i]}요일" for i in want)
    if not rows:
        return out(f"{year}년에는 {name}인 공휴일이 없습니다. ", f"{year}년 {name} 공휴일")
    days = sorted({r[0] for r in rows})
    near = [r for r in rows if r[0] >= today]
    told = lambda rs: ", ".join(f"{said(a, False)} {b}" for a, b in rs)  # noqa: E731
    text = f"{year}년에 {name}인 공휴일은 {'하루뿐' if len(days) == 1 else f'모두 {len(days)}일'}입니다. "
    text += f"{'앞으로 남은 것은 ' if len(near) < len(rows) else ''}{told(near)}입니다. " if near else f"{told(rows)}이고, {'이미' if len(days) == 1 else '모두'} 지났습니다. "
    if near and set(want) <= {0, 4}:
        text += "주말과 이어서 쉴 수 있습니다. "
    return out(text, f"{year}년 {name} 공휴일", _table(["날", "공휴일"], [(said(a, False), b) for a, b in rows]))


def said(d, year=True):
    return f"{f'{d.year}년 ' if year else ''}{d.month}월 {d.day}일({W[d.weekday()]})"


def left(d, today):
    n = (d - today).days
    return "오늘입니다. " if not n else f"오늘부터 {n:,}일 남았습니다. " if n > 0 else f"{-n:,}일 지났습니다. "


def calendar(year):
    """그해의 공휴일 [(날, 이름)]. 토 · 일요일과 겹친 것도 넣는다."""
    cal = holidays.country_holidays("KR", years=year, language="ko")
    out = []
    for d, n in sorted(cal.items()):
        n = re.split(r"[;,]", n)[0].strip()
        n = {"신정연휴": "새해 첫날", "기독탄신일": "크리스마스", "부처님오신날": "부처님 오신 날"}.get(n, n)
        out.append((d, n))
    return out


def name(d):
    """그날이 공휴일이면 그 이름, 아니면 빈 글."""
    return next((n for x, n in calendar(d.year) if x == d), "")


def out(text, read, lines=()):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": ["출처: 한국 공휴일 달력(대체공휴일 포함). 새로 정해지는 임시공휴일은 없을 수 있습니다"], "줄": list(lines), "그래프": [], "예시": ASKS}


def year_of(w, today):
    if not w:
        return None
    if m := re.match(r"20\d\d", w):
        return int(m[0])
    return today.year + {"올해": 0, "금년": 0, "이번": 0, "내년": 1, "내후년": 2, "작년": -1, "지난해": -1}.get(w, 1)


LEFT = r"\s*(?:이제\s*)?(?:며칠|몇\s*일|얼마나|얼마)(?:이나)?\s*"
YEAR_END = re.compile(rf"(?:(?:올해|올\s*한\s*해|금년)(?:가|는|이|도|\s*들어)?{LEFT}(?:남|지났|지난|됐|흘렀)|(?:내년|새해)까지{LEFT}(?:남|걸리)?)\S*(?:\s*(?:있|거)\S*)?\s*[?.!~]*")


def leave(year, today, month=None):
    """「연차 언제 쓰면 길게 쉬어?」. 주말과 공휴일 사이의 평일에 하루나 이틀을 쓸 때, 이어서 쉬는 날이 가장 긴 때를 찾는다."""
    red = dict(r for y in (year - 1, year, year + 1) for r in calendar(y))
    free = lambda d, used: d in red or d.weekday() > 4 or d in used  # noqa: E731
    def run(used):
        a = b = used[0]
        while free(a - timedelta(days=1), used):
            a -= timedelta(days=1)
        while free(b + timedelta(days=1), used):
            b += timedelta(days=1)
        return a, b, (b - a).days + 1
    days = [d for n in range(366) if (d := date(year, 1, 1) + timedelta(days=n)).year == year and d > today and not free(d, ()) and month in (None, d.month)]
    best = {}
    for k in (1, 2):
        for i in range(len(days) - k + 1):
            used = days[i:i + k]
            a, b, n = run(used)
            names = [x for d, x in sorted(red.items()) if a <= d <= b and not re.search("대체|전날|다음날", x)]
            if names and b >= used[-1] and n > best.get((k, names[0]), (0,))[0]:  # 주말에만 붙인 사흘은 어느 주에나 되므로 공휴일이 든 때만 본다
                best[k, names[0]] = (n, used, a, b, names[0])
    one, two = (sorted((r for (n, _), r in best.items() if n == k), key=lambda r: (-r[0], r[1])) for k in (1, 2))
    when = f"{year}년{f' {month}월' if month else ''}"
    if not one:
        return out(f"{when}에는 연차를 붙여 길게 쉴 공휴일이 {'더 ' if (year, month or today.month) == (today.year, today.month) else ''}없습니다. 금요일이나 월요일에 쓰면 주말까지 사흘을 이어서 쉽니다. ", f"{when}에 연차를 쓰면 길게 쉬는 때") if days else None
    say = lambda r: "과 ".join(said(d, False) for d in r[1])  # noqa: E731
    long = lambda r: f"{said(r[2], False)}부터 {said(r[3], False)}까지 {COUNT.get(r[0], f'{r[0]}일을')} 이어서 쉽니다"  # noqa: E731
    text = f"{when}에 연차를 하루만 쓴다면 {one[0][4]}에 붙여 {say(one[0])}에 쓸 때 가장 길게 쉽니다. {long(one[0])}. "
    if len(one) > 1:
        text += f"그다음은 {', '.join(f'{r[1][0].month}월 {r[1][0].day}일({r[4]}, {r[0]}일)' for r in one[1:4])}입니다. "
    if two and two[0][0] > one[0][0] + 1:
        text += f"이틀을 쓴다면 {say(two[0])}에 쓸 때 {long(two[0])}. "
    text += "토요일과 일요일, 공휴일에 쉬는 직장을 기준으로 했고, 이미 지난 날은 뺐습니다. "
    rows = [r for r in one if r[0] > 3] + [r for r in two if r[0] > 5]
    return out(text, f"{when}에 연차를 쓰면 길게 쉬는 때", _table(["연차", "쉬는 때", "며칠"], [(say(r), f"{said(r[2], False)}~{said(r[3], False)}", f"{r[0]}일") for r in rows]))


def reply(q, today):
    q = " ".join(q.split())
    if YEAR_END.fullmatch(q):
        end = date(today.year, 12, 31)
        n = (end - today).days
        text = f"오늘이 {today.year}년의 마지막 날입니다. " if not n else f"{today.year}년은 오늘을 빼고 {n}일 남았습니다. 새해 첫날은 {said(end + timedelta(days=1))}입니다. "
        return out(text + f"오늘까지 {today.year}년의 {(today - date(today.year, 1, 1)).days + 1}일째이고, 한 해의 {((today - date(today.year, 1, 1)).days + 1) / ((end - date(today.year, 1, 1)).days + 1) * 100:.1f}%가 지났습니다. ", f"{today.year}년에 남은 날")
    if FIRST_WORK.fullmatch(q):
        first = date(today.year + (today.month == 12), 1, 1)
        rest = {d for d, _ in calendar(first.year)}
        d = next(x for n in range(14) if (x := first + timedelta(days=n)) not in rest and x.weekday() < 5)
        return out(f"{first.year}년의 첫 평일은 {said(d, False)}{'이었습니다. ' if d < today else '입니다. '}{left(d, today)}토요일과 일요일, 공휴일을 뺀 첫날이고, 회사마다 다를 수 있습니다. ", "새해 첫 출근")
    if m := TODAY.fullmatch(q):
        d = today + timedelta(days={"오늘": 0, "내일": 1, "모레": 2, "글피": 3, "어제": -1}.get(m["날"], -2))
        name = next((n for a, n in calendar(d.year) if a == d), "")
        past = d < today
        text = f"{m['날']}{'은' if (ord(m['날'][-1]) - 0xAC00) % 28 else '는'} {said(d)}{'이었습니다' if past else '입니다'}. "
        return out(text + (f"공휴일({name})입니다. " if name else "공휴일이 아닙니다. " if re.search(r"공휴일|쉬는|빨간", q) else ""), "날짜")
    if m := DATE.fullmatch(q):
        try:
            d = date(int(m["해"] or today.year), int(m["달"]), int(m["일"]))
            d = d if m["해"] or d >= today else d.replace(year=d.year + 1)
        except ValueError:
            return None
        name = next((n for a, n in calendar(d.year) if a == d), "")
        end = f"공휴일({name})입니다. " if name else f"공휴일이 아닌 {W[d.weekday()]}요일입니다. " if d.weekday() > 4 else "" if re.search(r"무슨", q) else "공휴일이 아닌 평일입니다. "
        return out(f"{said(d)}{'은 ' + end if end else '입니다. '}", "날짜")
    if (m := SPARE.fullmatch(q)) and not m["달"]:
        year = year_of(m["해"], today) or today.year
        rows = [(d, re.sub(r"\s*대체\s*(?:공휴일|휴일)|[()]", "", n).strip()) for d, n in calendar(year) if "대체" in n]
        rows = [(d, CALL.get(n, n)) for d, n in rows]
        text = f"{year}년의 대체공휴일은 " + (f"{len(rows)}일입니다. {', '.join(f'{said(d, False)}' + (f' {n}' if n else '') for d, n in rows)}입니다. " if rows else "없습니다. ")
        near = next((d for d, _ in rows if d > today), None)
        return out(text + (f"가장 가까운 것은 {said(near, False)}이고, {left(near, today)}" if near else ""), f"{year}년 대체공휴일")
    if m := DAY_ONLY.fullmatch(q):  # 달을 말하지 않았으면 오늘부터 처음 오는 그날
        d = next((x for n in range(62) if (x := today + timedelta(days=n)).day == int(m["일"])), None)
        if d is None:
            return None
        red = next((n for a, n in calendar(d.year) if a == d), "")
        rest = red or d.weekday() > 4
        text = f"{said(d)}{'입니다. ' if not m['쉼'] and not m['요'] else ''}"
        if m["요"]:
            text = f"{d.month}월 {d.day}일은 {W[d.weekday()]}요일{'입니다' if m['요'] == W[d.weekday()] else f'이고, {m[chr(50836)]}요일이 아닙니다'}. "
        elif m["쉼"]:
            text += f"은 {f'공휴일({red})' if red else '공휴일이 아닌 ' + W[d.weekday()] + '요일' if rest else '공휴일이 아닌 평일'}입니다. "
        return out(text + (f"공휴일({red})입니다. " if red and not m["쉼"] else ""), "날짜")
    if THIS.fullmatch(q) and (near := near_break(today)):  # 「이번 연휴 며칠이야」에 한 해 공휴일 수로 답하던 것
        a, b = near
        why = next((n for x, n in calendar(a.year) + calendar(b.year) if a <= x <= b and not re.search(r"대체|전날|다음날", n)), "공휴일")
        n = (b - a).days + 1
        text = f"{'이번' if (a - today).days < 7 else '가장 가까운'} 연휴는 {said(a)}부터 {said(b, a.year != b.year)}까지이고, {COUNT.get(n, f'{n}일을')} 이어서 쉽니다. 주말과 공휴일({why})을 이어 센 날수입니다. "
        return out(text + (f"시작까지 {(a - today).days}일 남았습니다. " if a > today else f"오늘을 넣어 {(b - today).days + 1}일 남았습니다. "), "가까운 연휴")
    if m := LONG.fullmatch(q):
        year = year_of(m["해"], today) or today.year + (today.month == 12)
        off = {d for y in (year - 1, year, year + 1) for d, _ in calendar(y)}
        rows, d = [], date(year, 1, 1)
        while d.year == year:
            a = d
            while d in off or d.weekday() > 4:
                d += timedelta(days=1)
            if (d - a).days > 2 and (why := [n for x, n in calendar(year) if a <= x < d and "대체" not in n and "전날" not in n and "다음날" not in n]):
                rows.append((a, d - timedelta(days=1), (d - a).days, why[0]))
            d += timedelta(days=1)
        if not rows:
            return None
        top = max(r[2] for r in rows)
        long = [r for r in rows if r[2] == top]
        show = lambda r: f"{r[3]}{' 연휴' if r[3] in ('설날', '추석') else ''}({said(r[0], False)}부터 {said(r[1], False)}까지)"  # noqa: E731
        text = f"{year}년에 가장 긴 연휴는 {', '.join(show(r) for r in long[:3])}{f' 등 {len(long)}번' if len(long) > 3 else ''}이고, {COUNT.get(top, f'{top}일을')} 이어서 쉽니다. 주말까지 이어 사흘 이상 쉬는 때는 모두 {len(rows)}번입니다. "
        return out(text, f"{year}년의 긴 연휴", _table(["언제", "며칠", "휴일"], [(f"{said(a, False)}~{said(b, False)}", f"{n}일", w) for a, b, n, w in rows]))
    if m := LEAVE.fullmatch(q):
        year, w = year_of(m["해"], today), re.search(r"(이번|이|다음)\s*달|(?<!\d)(1[0-2]|[1-9])\s*월", q)
        month = None if not w else int(w[2]) if w[2] else (today.month - 1 + (w[1] == "다음")) % 12 + 1
        return leave(year or today.year + (month < today.month if month else today.month == 12), today, month)
    if m := re.fullmatch(rf"(?P<주>이번|다음)\s*주\s*(?P<요>[월화수목금토일])요일(?:은|는|이|에|도)?\s*(?:공휴일|쉬는\s*날|빨간\s*날|쉬[나는니어]\S*){END}", q.strip()):
        d = today + timedelta(days=W.index(m["요"]) - today.weekday() + 7 * (m["주"] == "다음"))
        return reply(f"{d.year}년 {d.month}월 {d.day}일 쉬는 날이야?", today)
    if r := on_days(q, today):
        return r
    if NEXT.fullmatch(q):
        rows = [(d, n) for y in (today.year, today.year + 1) for d, n in calendar(y) if d > today]
        week = [r for r in rows if r[0].weekday() < 5]
        d, n = rows[0]
        text = f"다음 공휴일은 {said(d)} {n}입니다. {left(d, today)}"
        text += f"평일에 쉬는 다음 공휴일은 {said(week[0][0])} {week[0][1]}입니다. " if week[0] != rows[0] else f"그다음은 {said(rows[1][0])} {rows[1][1]}입니다. "
        return out(text, "다음 공휴일", _table(["날", "공휴일"], [(said(a), b) for a, b in rows[:12]]))
    if m := ONE.fullmatch(q):
        name = next(v for p, v in NAMES.items() if re.fullmatch(p, m["이름"].strip()) or re.search(p, m["이름"] + " "))
        year = year_of(m["해"], today)
        s = holiday(name, year or today.year)
        if not year and s and s[1] < today:
            s = holiday(name, today.year + 1)
        if not s:
            return None
        a, b = s
        d = a + (b - a) / 2
        call = CALL.get(name, name)
        text = f"{d.year}년 {call}{'은' if (ord(call[-1]) - 0xAC00) % 28 else '는'} {said(d, False)}{'이었습니다. ' if d < today else f'입니다. {left(d, today)}'}"
        if a != b:
            spare = [x for x, n in calendar(d.year) if "대체" in n and a <= x <= b + timedelta(days=3)]
            was = "이었습니다. " if b < today else "입니다. "
            text += f"연휴는 {said(a, False)}부터 {said(b, False)}까지" + (f"이고, {', '.join(said(x, False) for x in spare)}은 대체공휴일{was}" if spare else was.replace("이었", "였"))
        elif spare := [x for x, n in calendar(d.year) if "대체" in n and d < x <= d + timedelta(days=4)]:
            text += f"주말과 겹쳐 {said(spare[0], False)}에 대신 {'쉬었습니다' if d < today else '쉽니다'}. "
        return out(text, f"{d.year}년 {call}")
    if m := LIST.fullmatch(q):
        year = year_of(m["해"], today) or today.year + (today.month == 12)
        if m["달"]:
            mon = int(n[0]) if (n := re.match(r"\d+", m["달"])) else today.month if not m["달"].startswith("다음") else today.month % 12 + 1
            year = year_of(m["해"], today) or today.year + (mon < today.month)
            rows = [r for r in calendar(year) if r[0].month == mon]
            on = [r for r in rows if r[0].weekday() < 5]
            if not rows:
                return out(f"{year}년 {mon}월에는 공휴일이 없습니다. ", f"{year}년 {mon}월 공휴일")
            return out(f"{year}년 {mon}월에 토요일과 일요일이 아닌 공휴일은 {f'{len(on)}일입니다' if on else '없습니다'}. {', '.join(f'{said(a, False)} {b}' for a, b in rows)}이 있습니다. ", f"{year}년 {mon}월 공휴일", _table(["날", "공휴일"], [(said(a, False), b) for a, b in rows]))
        rows = calendar(year)
        if not rows:
            return None
        on = [r for r in rows if r[0].weekday() < 5]
        text = f"{year}년에 토요일과 일요일이 아닌 공휴일은 {len(on)}일입니다. "
        near = [r for r in on if r[0] > today]
        text += f"가장 가까운 것은 {said(near[0][0], False)} {near[0][1]}입니다. " if near else ""
        big = [(n, holiday(n, year)) for n in ("설날", "추석")]
        for n, s in big:
            if s:
                spare = [said(x, False) for x, w in rows if "대체" in w and s[0] <= x <= s[1] + timedelta(days=3)]
                text += f"{n} 연휴는 {said(s[0], False)}부터 {said(s[1], False)}까지" + (f"이고, {', '.join(spare)}은 대체공휴일입니다. " if spare else "입니다. ")
        return out(text, f"{year}년 공휴일", _table(["날", "공휴일"], [(said(a, False), b) for a, b in rows]))
    return None
