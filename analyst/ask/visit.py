"""「이번 주말 축제 어디서 해?」 「모란시장 장날 언제야?」 「부평구에 일요일에 여는 도서관 있어?」 「새해 첫날 여는 박물관」에 답한다.

값은 facts/visit.py가 이레에 한 번 받는 전국 표준데이터이고, 축제와 시장은 ask/visit.json, 도서관과 박물관은 ask/culture.json에서만 가져온다.
축제 일정과 여는 시간은 지자체가 적어 올린 것이라 늦게 고치거나 틀린 것이 있다. 답마다 가기 전에 확인하라고 적는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from calendar import monthrange
from datetime import date, timedelta

from . import days as calendar
from .doors import clock, hours, say
from .facts import SHEET as SPOTS, asked, dongs, josa as josa_, km
from .money import _bar, _ga, _no, _table
from .town import eun

SHEET, CULTURE = "ask/visit.json", "ask/culture.json"
CREDIT = {"축제": "전국문화축제표준데이터(지방자치단체, 한국관광공사)", "시장": "전국전통시장표준데이터(소상공인시장진흥공단)", "도서관": "전국도서관표준데이터(지방자치단체)", "박물관": "전국박물관미술관정보표준데이터(지방자치단체)"}
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["이번 주말 축제 어디서 해?", "모란시장 장날 언제야?", "부평구에 일요일에 여는 도서관 있어?", "서울에 월요일에 여는 박물관은?"]
W = "월화수목금토일"
FAR = 3.0  # 동을 물으면 이 거리(km) 안
SAY = r"언제\S*|어디\S*|어떤|무슨|뭐\S*|몇|알려\S*|추천\S*|찾아\S*|골라\S*|가볼\s*만\s*한|갈\s*만\s*한|볼\s*만\s*한|있\S*|없\S*|하는|하나\S*|해요?|하지|한대|해주\S*|열리\S*|열려\S*|여는|여나\S*|열어\S*|열었\S*|연|문|닫\S*|서는|서나\S*|서요?|섰\S*|시작\S*|끝나\S*|기간|일정|날짜|며칠\S*|까지|부터|곳|데|좀|혹시|지금|현재|요즘|가까운|근처|주변|인근|쪽|에서|가려\S*|가고|가는\S*|갈|가면|가도|돼\S*|되\S*|싶\S*|아이랑|애들이랑|애랑|가족\S*|같이|함께|데리고|부모님\S*|우리|나|동네|지역|제일|가장|큰|유명한|많은|전국|우리나라|국내|목록|이야|야|인가\S*|주세요|줘|요|날|때|동안|사이|쯤|정도"


def josa(name, a, b):
    """괄호로 끝나는 이름은 괄호 앞의 말로 조사를 고른다. 「오늘(12월 31일)은」."""
    bare_ = re.sub(r"\s*\([^()]*\)$", "", name) or name
    return name + josa_(bare_, a, b)[len(bare_):]


def dated(d, today, year=False):
    return f"{f'{d.year}년 ' if year or d.year != today.year else ''}{d.month}월 {d.day}일({W[d.weekday()]})"


def run(a, b, today):
    """「1월 9일(토)부터 1월 31일(일)까지」. 하루면 그날만."""
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    if a == b:
        return dated(a, today)
    return f"{dated(a, today)}부터 " + (f"{b.year}년 " if b.year != a.year else "") + f"{b.month}월 {b.day}일({W[b.weekday()]})까지"


def short(a, b):
    """표에 넣을 「1/9(토)~1/31(일)」."""
    a, b = date.fromisoformat(a), date.fromisoformat(b)
    one = lambda d: f"{d.month}/{d.day}({W[d.weekday()]})"  # noqa: E731
    return one(a) if a == b else f"{one(a)}~{one(b)}"


def upon(word):
    """「1월 9일(토)에」 「이번 주말(…)에」. 오늘과 내일에는 「에」를 붙이지 않는다."""
    return word if re.match(r"오늘|내일|모레|글피|지금|연말까지", word) else word + "에"


def left_days(d, today):
    n = (d - today).days
    return "오늘입니다. " if n == 0 else "내일입니다. " if n == 1 else f"{n}일 남았습니다. "


# ── 때 ──

SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 2)}
PERIOD = (r"(?:이번|다음|다다음|지난)?\s*주말(?:에|엔|에는)?|(?:이번|다음|지난)\s*주(?:에|엔)?|(?:이번|다음|지난|이)\s*달(?:에|엔)?|(?:내년|올해|작년|지난해|20\d\d\s*년)(?:에|엔)?|(?:1[0-2]|[1-9])\s*월(?:달)?(?:\s*\d{1,2}\s*일)?(?:에|엔)?|(?<!\d)\d{1,2}\s*일(?=에|날|\s|$)(?:에|날)?|오늘|내일|모레|글피|"
          r"(?:올|지난|이번)?\s*(?:봄|여름|가을|겨울)(?:\s*방학)?(?:에|엔|철)?|연말(?:에|엔)?|연초|새해(?:\s*첫\s*날)?|신정|크리스마스|성탄절|설날?(?:\s*연휴)?(?=에|\s|$)|추석(?:\s*연휴)?|[월화수목금토일]요일(?:에|날)?")


def period(q, today):
    """(처음, 끝, 부르는 말, 때를 말했는지)."""
    day = timedelta(days=1)
    mon = today - day * today.weekday()
    if m := re.search(r"오늘|내일|모레|글피", q):
        d = today + day * {"오늘": 0, "내일": 1, "모레": 2, "글피": 3}[m[0]]
        return d, d, f"{m[0]}({d.month}월 {d.day}일)", True
    if m := re.search(r"(다다음|다음|이번|지난)?\s*(?:주\s*)?주말", q):
        a = mon + day * (5 + 7 * {"다다음": 2, "다음": 1, "지난": -1}.get(m[1], 0))
        return a, a + day, f"{(m[1] or '이번') + ' 주말'}({short(str(a), str(a + day))})", True
    if m := re.search(r"([월화수목금토일])요일", q):
        d = today + day * ((W.index(m[1]) - today.weekday()) % 7 + (7 if re.search(r"다음\s*주", q) and W.index(m[1]) >= today.weekday() else 0))
        return d, d, dated(d, today), True
    if m := re.search(r"(다음|이번|지난)\s*주(?!\S*말)", q):
        a = mon + day * 7 * {"다음": 1, "이번": 0, "지난": -1}[m[1]]
        return a, a + day * 6, f"{m[1]} 주({short(str(a), str(a + day * 6))})", True
    if re.search(r"새해|신정|신년|1\s*월\s*1\s*일", q):
        d = date(today.year + (today > date(today.year, 1, 1)), 1, 1)
        return d, d, f"{d.month}월 {d.day}일", True
    if re.search(r"크리스마스|성탄절", q):
        d = date(today.year + (today > date(today.year, 12, 25)), 12, 25)
        return d - day, d, "크리스마스 무렵", True
    if m := re.search(r"설(?=날|\s*연휴|에|\s)|추석", q):
        name = "추석" if m[0] == "추석" else "설날"
        d = next((x for n in range(400) if calendar.name(x := today + day * n) == name), None)
        if d:
            return d - day, d + day, f"{name} 연휴", True
    y = re.search(r"(내년)|(작년|지난해)|(올해)|(20\d\d)\s*년", q)
    year = today.year + (1 if y[1] else -1 if y[2] else 0) if y and not y[4] else int(y[4]) if y else None
    if "연말" in q or "연초" in q:
        a = date(today.year, 12, 20) if "연말" in q and today.month > 1 else date(today.year + (today.month > 6), 1, 1)
        b = date(a.year, 12, 31) if a.month == 12 else date(a.year, 1, 15)
        return max(a, today), b, "연말까지" if a.month == 12 else "연초", True
    if m := re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월(?:\s*(\d{1,2})\s*일)?", q):
        mo, dd = int(m[1]), int(m[2]) if m[2] else None
        try:
            a, b = (date(year or today.year, mo, dd),) * 2 if dd else (date(year or today.year, mo, 1), date(year or today.year, mo, monthrange(year or today.year, mo)[1]))
            if year is None and b < today:
                a, b = a.replace(year=a.year + 1), b.replace(year=b.year + 1) if (mo, b.day) != (2, 29) else date(b.year + 1, 2, 28)
        except ValueError:
            return None
        return a, b, dated(a, today) if dd else f"{f'{a.year}년 ' if a.year != today.year else ''}{mo}월", True
    if m := re.search(r"(?<!\d)(\d{1,2})\s*일(?!\s*(?:동안|간|장))", q):
        for y_, mo in ((today.year, today.month), (today.year + today.month // 12, today.month % 12 + 1)):
            if int(m[1]) <= monthrange(y_, mo)[1] and int(m[1]) and (d := date(y_, mo, int(m[1]))) >= today:
                return d, d, dated(d, today), True
    if m := re.search(r"(다음|이번|이|지난)\s*달", q):
        n = {"다음": 1, "지난": -1}.get(m[1], 0) + today.month - 1
        y_, mo = today.year + n // 12, n % 12 + 1
        a, b = date(y_, mo, 1), date(y_, mo, monthrange(y_, mo)[1])
        return (max(a, today) if n + 1 == today.month else a), b, f"{m[1]} 달({mo}월)", True
    if m := re.search(r"봄|여름|가을|겨울", q):
        a_, b_ = SEASON[m[0]]
        y_ = year or today.year
        a = date(y_ - (m[0] == "겨울" and today.month <= 2 and year is None), a_, 1)
        b = date(a.year + (b_ < a_), b_, monthrange(a.year + (b_ < a_), b_)[1])
        if year is None and b < today:
            a, b = a.replace(year=a.year + 1), date(b.year + 1, b_, monthrange(b.year + 1, b_)[1])
        if re.search(r"지난\s*(?:봄|여름|가을|겨울)", q):
            a, b = a.replace(year=a.year - 1), date(b.year - 1, b_, monthrange(b.year - 1, b_)[1])
        return (max(a, today) if a <= today <= b else a), b, f"{f'{a.year}년 ' if a.year != today.year else ''}{m[0]}({a_}~{b_}월)", True
    if year:
        a, b = date(year, 1, 1), date(year, 12, 31)
        return (max(a, today) if year == today.year else a), b, f"{year}년" if year != today.year else "올해", True
    if re.search(r"지금|현재|하고\s*있", q):
        return today, today, "지금", True
    return today, today + day * 60, "지금부터 두 달 사이", False


def spot(q, data):
    """질문이 말한 곳 (부르는 이름, 갈래, 줄들). 없으면 (), 이름만으로 어디인지 모르면 None."""
    town = data.town
    got = asked(town, re.sub(PERIOD, " ", q))
    if got is None:
        return None
    return min(got, key=lambda w: len(w[2])) if got else ()


def inside(town, where):
    """그 곳 안의 시군구 이름들. 동이면 그 동이 있는 시군구."""
    t = town.t.loc[sorted(where[2])]
    return {f"{a} {b or ''}".strip() for a, b in zip(t["시도"], t["시군구"])}


def held(place, names, level):
    """축제나 시장이 적은 곳이 names 안인가. 시도까지만 적은 행사는 그 시도를 물었을 때만 넣는다."""
    if len(place.split()) == 1 and not place.startswith("세종"):
        return level == "시도" and any(n.startswith(place) for n in names)
    return any(n == place or n.startswith(place + " ") or place.startswith(n + " ") or place == "세종" == n.split()[0] for n in names)


def bare(name):
    return re.sub(r"[^가-힣A-Za-z\d]", "", re.sub(r"제?\s*\d+\s*회|20\d\d\s*년?", "", name))


def out(text, read, kind, day, lines=(), charts=(), asks=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT[kind]}", f"{day}에 받은 자료입니다."], "줄": list(lines), "그래프": list(charts), "예시": asks or ASKS}


# ── 축제 ──

FESTIVAL = r"축제|페스티벌|페스타|불꽃\s*놀이|불꽃\s*쇼|문화제(?!\s*재)|제야의?\s*종(?:\s*(?:행사|타종))?|타종식?(?:\s*행사)?|(?:해맞이|해돋이|일출|해넘이|타종|송년|신년|새해)\s*(?:행사|축제|축전|이벤트)|(?:지역|주말|연말|동네|무료|크리스마스|벚꽃|단풍|볼\s*만\s*한|열리는|하는)\s*행사"
THEME = {r"해맞이|해돋이|일출|신년|새해": ("해맞이", r"해맞이|해돋이|일출|새해|신년"), r"해넘이|일몰|송년|타종|제야": ("해넘이나 타종", r"해넘이|일몰|송년|타종|제야"), r"불꽃": ("불꽃", r"불꽃"), r"벚꽃": ("벚꽃", r"벚꽃|벚나무"),
         r"(?<![불눈벚얼])꽃": ("꽃", r"꽃(?!길만)|장미|튤립|수국|철쭉|유채|매화|국화|코스모스"), r"빛|야경|조명|트리|루미|등불": ("빛", r"빛|조명|트리|루미|유등|연등|야간"), r"눈꽃|눈\s*축제|얼음|스키|썰매": ("눈과 얼음", r"눈꽃|눈\s*축제|눈축제|얼음|빙어|산천어|송어|썰매"),
         r"음식|먹거리|맛|먹을": ("먹거리", r"음식|먹거리|맛|푸드|미식|김치|한우|대게|굴|딸기|포도|사과|고추|마늘"), r"맥주": ("맥주", r"맥주|비어"), r"커피": ("커피", r"커피"), r"와인": ("와인", r"와인"), r"단풍": ("단풍", r"단풍"), r"딸기": ("딸기", r"딸기"),
         r"음악|콘서트|공연|재즈|락\s*페|록": ("음악", r"음악|뮤직|콘서트|재즈|락|록|가요|국악"), r"영화": ("영화", r"영화"), r"물\s*놀이|바다|해변|해수욕": ("바다와 물놀이", r"바다|해변|물|워터|해수욕|서핑"), r"드론": ("드론", r"드론"), r"억새|갈대": ("억새와 갈대", r"억새|갈대"), r"인삼": ("인삼", r"인삼"), r"어린이|아이": ("어린이", r"어린이|키즈|아동|동화")}
RITE = r"(?<![가-힣])[가-힣]{2,}(?:(?<![경문숙국규통과실세언어그제숙황])제|축전)(?=\s*(?:은|는|이|가)?\s*(?:언제|기간|일정|며칠|어디서))"  # 「진해 군항제 언제」
NOT_FEST = r"집값|아파트|전세|월세|매매|주가|전기|전력|날씨|기온|비\s*[와오올]|눈\s*[와오올]|춥|추워|붐[비볐빈벼]|혼잡|한산|주차|인구|예산|교통|경제\s*효과|영향|상관|때문"
CHECK = "지자체가 적어 올린 일정이라 바뀌거나 취소될 수 있으니, 가기 전에 주최하는 곳에 확인해 보세요. "


def one_festival(rows, today, word):
    """이름으로 물은 축제 하나. rows는 같은 축제의 해마다 줄."""
    rows = sorted(rows, key=lambda r: r[1])
    r = next((x for x in rows if x[2] >= str(today)), rows[-1])
    a, b = date.fromisoformat(r[1]), date.fromisoformat(r[2])
    at = f"{r[3]}{' ' + r[4] if r[4] else ''}"
    note = f"{r[5]} 같은 것을 합니다. " if r[5] and not re.search("취소|연기|미정", r[5]) and len(r[5]) > 3 and not r[5].endswith("등") else f"{r[5].removesuffix(' 등')} 등을 합니다. " if r[5].endswith(" 등") and not re.search("취소|연기|미정", r[5]) else ""
    tel = f"문의 전화는 {r[6]}입니다. " if re.search(r"\d{3,4}-?\d{4}", r[6]) else ""
    if b < today:
        text = f"{josa(r[0], '의', '의')} 다음 일정은 아직 올라와 있지 않습니다. 지난번에는 {run(r[1], r[2], today)} {at}에서 열렸습니다. {note}해마다 여는 축제라면 비슷한 때에 열릴 수 있습니다. {tel}"
    elif a <= today:
        text = f"{josa(r[0], '은', '는')} 지금 열리고 있습니다. {run(r[1], r[2], today)} {at}에서 합니다. {note}{CHECK}{tel}"
    else:
        text = f"{josa(r[0], '은', '는')} {run(r[1], r[2], today)} {at}에서 열립니다. {left_days(a, today)}{note}{CHECK}{tel}"
    return text, r


def festival(q, data, today):
    rite = re.search(RITE, q)
    if not (rite or re.search(FESTIVAL, q)) or re.search(NOT_FEST, q) or data.town is None or data.live is None:
        return None
    sheet = data.live.get(SHEET)
    if not sheet or "축제" not in sheet:
        return _no("축제 " + WAIT) | {"예시": ASKS}
    all_, day = sheet["축제"], sheet["날"]
    when = period(q, today)
    if when is None:
        return _no("날짜를 알아듣지 못했습니다. 「1월 9일」처럼 적어 주세요.") | {"예시": ASKS}
    a, b, word, said = when
    # 이름을 말했는지
    free = re.sub(PERIOD, " ", q)
    names = [bare(x) for x in re.findall(r"[가-힣A-Za-z\d]+(?:\s*[가-힣A-Za-z\d]+)?\s*(?:축제|페스티벌|페스타|문화제|예술제|영화제|축전)", free)]
    names += [bare(x.split()[-1]) if len(x.split()) > 1 else "" for x in re.findall(r"[가-힣A-Za-z\d]+\s*[가-힣A-Za-z\d]*\s*(?:축제|페스티벌|페스타|문화제|예술제|영화제|축전)", free)]
    names += [bare(rite[0])] if rite else []
    names = [n for n in dict.fromkeys(names) if len(re.sub(r"축제|페스티벌|페스타|문화제|예술제|영화제|축전", "", n)) >= 2]
    theme = next((v for k, v in THEME.items() if re.search(k, q)), None)
    where = spot(q, data)
    single = re.search(r"언제|며칠|기간|일정|날짜|몇\s*일", q) or not re.search(r"어디|추천|뭐|무슨|어떤|있|목록|알려", q)
    for n in sorted(names, key=len, reverse=True):
        core = re.sub(r"(?:축제|페스티벌|페스타|축전)$", "", n)
        hit = [r for r in all_ if n in bare(r[0]) or len(core) > 2 and core in bare(r[0])]
        place = data.town.find(core)[0] if core else []
        if hit and not place and not (theme and re.fullmatch("|".join(THEME), core)) and not re.fullmatch(SAY, core):
            roots = {(bare(r[0]), r[3].split()[0]) for r in hit}
            if len(roots) == 1 or single and len(roots) <= 3:
                text, r = one_festival([x for x in hit if (bare(x[0]), x[3].split()[0]) == (bare(hit[-1][0]), hit[-1][3].split()[0])] if len(roots) == 1 else hit, today, word)
                return out(text, f"{r[0]} 일정", "축제", day, asks=["이번 주말 축제 어디서 해?", "1월 축제 알려줘", ASKS[1]])
            theme = theme or (core, re.escape(core))
            break
    if not re.search(FESTIVAL, q):
        return None
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    label = where[0] if where else "전국"
    call = f"{theme[0]} 축제나 행사" if theme else "축제"
    if re.search(r"많", q) and not (said and b >= today and b - a < timedelta(days=60)) and (by := re.search(r"달(?!라)|월|계절|때|(지역|도시|곳|시군구|시도|[은는]\s*(?:구|시|군)(?=[은는이\s?]|$))|어디", q)):
        last = [r for r in all_ if (not theme or re.search(theme[1], r[0])) and (not where or held(r[3], inside(data.town, where), where[1])) and str(today - timedelta(days=365)) < r[1] <= str(today)]
        if by[0] in ("달", "월", "계절", "때"):
            n = {f"{m}월": sum(int(r[1][5:7]) == m for r in last) for m in range(1, 13)}
        else:
            key = (lambda r: r[3]) if where or re.search(r"도시|시군구|구|군|[은는]\s*시", by[0]) else (lambda r: r[3].split()[0])
            n = {}
            for r in last:
                n[key(r)] = n.get(key(r), 0) + 1
        top = sorted(n.items(), key=lambda x: -x[1])
        if len(last) > 11 and len(top) > 1:
            text = f"지난 한 해 {label}에서 {_ga(call)} 가장 많이 열린 {'달' if by[0] in ('달', '월', '계절', '때') else '곳'}은 {top[0][0]}({top[0][1]}개)입니다. 그다음은 {', '.join(f'{k}({v}개)' for k, v in top[1:4])}입니다. 지자체가 올린 축제 {len(last):,}개를 시작한 날로 셌습니다. "
            return out(text, f"{label}에서 {_ga(call)} 많은 {'달' if by[0] in ('달', '월', '계절', '때') else '곳'}", "축제", day, _table(["달" if by[0] in ("달", "월", "계절", "때") else "곳", "축제"], [(k, f"{v}개") for k, v in top[:30]]), [_bar(f"지난 한 해 {label}의 {call}", "개", list(n.items()) if by[0] in ("달", "월", "계절", "때") else top[:12])])
    rest = [w for w in re.findall(r"[가-힣A-Za-z]+", data.town.find(re.sub(rf"{FESTIVAL}|{PERIOD}", " ", q))[1] if where else re.sub(rf"{FESTIVAL}|{PERIOD}", " ", q)) if not re.fullmatch(rf"(?:{SAY}|행사|축제|축전|놀이|이벤트|[은는이가을를의에도로]|에는|엔|서|{'|'.join(THEME)})+", w)]
    if rest and not theme:
        return None if len(rest) > 1 else _no(f"「{rest[0]}」에 맞는 축제를 자료에서 찾지 못했습니다. 지자체가 올리지 않은 축제일 수 있습니다.") | {"예시": ASKS}
    if theme and theme[0] in ("해맞이", "해넘이나 타종") and (not said or a == b == date(today.year + 1, 1, 1)):
        a, b = date(today.year + (today.month > 1), 1, 1) - timedelta(days=1), date(today.year + (today.month > 1), 1, 1)
        word = f"{a.month}월 {a.day}일과 {b.month}월 {b.day}일"
    wide = bool(theme) and not said and b - a > timedelta(days=50)
    if wide:  # 「딸기 축제 언제」는 두 달 안에 없어도 다음 봄의 것이나 지난봄의 것을 알려 준다
        b, word = a + timedelta(days=363), "앞으로"
    fit = [r for r in all_ if not theme or re.search(theme[1], r[0])]
    if where:
        in_ = inside(data.town, where)
        fit = [r for r in fit if held(r[3], in_, where[1])]
    if (b - a).days > 7:  # 긴 기간을 물으면 그동안 오래 열리는 것부터, 짧으면 곧 끝나는 것부터
        order = lambda r: ((date.fromisoformat(max(r[1], str(a))) - date.fromisoformat(min(r[2], str(b)))).days, r[1])  # noqa: E731
    else:
        order = lambda r: (r[2], r[1])  # noqa: E731
    now = sorted((r for r in fit if r[1] <= str(b) and r[2] >= str(a)), key=order)
    asks = [x for x in ("이번 주말 축제 어디서 해?", "1월 축제 알려줘", "산천어축제 언제야?", ASKS[1]) if x != q]
    lines = lambda rs: _table(["축제", "언제", "어디"], [(r[0], (f"{r[1][:4]}년 " if r[2] < str(today - timedelta(days=30)) else "") + short(r[1], r[2]), f"{r[3]} {r[4]}".strip()) for r in rs[:40]])  # noqa: E731
    at = "" if word in ("지금부터 두 달 사이", "앞으로") else upon(word)[len(word):]
    past = b < today
    far = not wide and b > date.fromisoformat(day) + timedelta(days=60) and not past
    text = ""
    if now:
        text = f"{word}{at} {label}에서 {'열린' if past else '열리는'} {eun(call)} {f'지금까지 {len(now)}개 올라왔습니다' if not past and (b - a).days > 100 else f'{len(now)}개입니다'}. " if len(now) > 1 else ""
        names_ = [f"{r[0]}({r[3]}, {short(r[1], r[2])})" for r in now[:4]]
        text += f"{', '.join(names_)}{' 등' if len(now) > 4 else ''}입니다. " if len(now) > 1 else f"{word}{at} {label}에서 {'열린' if past else '열리는'} {eun(call)} {names_[0]} 하나입니다. "
    elif past:
        return out(f"{word}{at} {label}에서 열린 {eun(call)} 자료에 없습니다. ", f"{word} {label}의 {call}", "축제", day, asks=asks)
    if len(now) < 3 and not past:  # 앞날의 축제는 아직 덜 올라와 있다. 지난해 그때 열린 것을 함께 보인다
        year = timedelta(days=364)
        old = sorted((r for r in fit if r[1] <= str(b - year) and r[2] >= str(a - year) and r not in now), key=lambda r: r[1])
        soon = [r for r in fit if r[1] > str(b)][:3]
        if not now:
            text += f"{word}{at} {label}에서 열린다고 올라온 {eun(call)} 아직 없습니다. "
        if old:
            text += f"{'지난 한 해 동안에는' if wide else f'{(a - year).year}년 같은 때에는'} {', '.join(f'{r[0]}({r[3]}, {short(r[1], r[2])})' for r in old[:4])}{f' 등 {len(old)}개' if len(old) > 4 else ''}가 열렸습니다. "
            now = now + old
        elif soon and not now:
            text += f"그 뒤로는 {', '.join(f'{r[0]}({r[3]}, {short(r[1], r[2])})' for r in soon)} 일정이 올라와 있습니다. "
            now = soon
    if far:
        text += "먼 날짜의 축제는 아직 올리지 않은 곳이 많습니다. "
    text += "" if past else CHECK
    charts = []
    if not where and len(now) > 12:
        n = {}
        for r in now:
            n[r[3].split()[0]] = n.get(r[3].split()[0], 0) + 1
        charts = [_bar(f"{word} 시도마다 열리는 축제", "곳", sorted(n.items(), key=lambda x: -x[1]))]
    return out(text, f"{word} {label}의 {call}", "축제", day, lines(now), charts, asks)


# ── 장날 ──

MARKET = r"장날|(?:오일|5\s*일|삼일|사일|민속)\s*장|(?<![가-힣])장(?:이|은)?\s*(?:서(?=[는나냐니요\s?]|$)|섰|열리|열려|여는|선다)|(?:전통|재래|풍물|민속)\s*시장|(?<![가-힣])[가-힣]{2,4}장(?=\s*(?:은|이)?\s*(?:(?:언제|오늘|내일|모레|주말에?|[월화수목금토일]요일에?)\s*)?(?:서(?=[는나냐니요\s?]|$)|섭|섰|열리))|[가-힣]{2,}시장(?=\s*(?:은|는|이|에|엔)?\s*(?:장날|언제|몇|며칠|서|열|쉬|안\s*쉬|문|하나|오늘|내일))"
NOT_MARKET = r"주식|증시|부동산|전력\s*시장|노동\s*시장|고용\s*시장|시장\s*(?:가격|금리|경제|규모|점유|님|선거|조사)|집값|아파트|전세|월세|카페|약국|병원|편의점|가게\s*(?:몇|수)|근처|주변|붐[비볐빈벼]|주차|날씨|김장|농산물\s*값|장마|공장|농장|매장|광장|직장|예식장|운동장|경기장|극장|식장|수영장|스키장"


def next_fair(digits, d):
    """d부터 가장 가까운 장날. 31일에도 서는지는 시장마다 달라 세지 않는다."""
    while str(d.day % 10) not in digits or d.day == 31:
        d += timedelta(days=1)
    return d


def ends(digits):
    """「27」 → 「2일과 7일」. 0은 10일이다."""
    order = sorted(digits, key=lambda c: int(c) or 10)
    return "과 ".join(f"{int(c) or 10}일" for c in order) if len(order) == 2 else ", ".join(f"{int(c) or 10}일" for c in order)


def every(digits):
    return ", ".join(str(d) for d in range(1, 31) if str(d % 10) in digits) + "일"


def market(q, data, today):
    if not re.search(MARKET, q) or re.search(NOT_MARKET, q) or data.town is None or data.live is None:
        return None
    sheet = data.live.get(SHEET)
    if not sheet or "시장" not in sheet:
        return _no("시장 " + WAIT) | {"예시": ASKS}
    all_, day = sheet["시장"], sheet["날"]
    asks = [x for x in ("오늘 장 서는 곳 경기", "모란시장 장날 언제야?", "정선 오일장 언제 서?", ASKS[0]) if x != q]
    fair = [r for r in all_ if r[3]]
    fairs = bool(re.search(r"장날|일\s*장|(?<![가-힣])장(?:이|은)?\s*(?:서|섰|열|여|선)|민속장", q))
    day_said = re.search(r"오늘|내일|모레|글피|주말|[월화수목금토일]요일|\d\s*일(?!\s*장)|지금", q)
    p = period(re.sub(r"\d\s*일\s*장", " ", q), today) if day_said else None
    a, b, word = p[:3] if p else (None, None, "")
    if word == "지금":
        word = f"오늘({a.month}월 {a.day}일)"
    # 이름
    said = [re.sub(r"(?:종합|전통|민속|오일|5일|상설)?시장$", "", w) for w in re.findall(r"[가-힣\d]{2,}시장", q) if not re.fullmatch(r"(?:전통|재래|풍물|민속|오일|5일)시장", w)]
    m = re.search(rf"(?:^|\s)([가-힣]{{2,6}}?)\s*(?:민속\s*)?(?:장날|(?:오일|5\s*일)\s*장|장\s*(?:은|이)?\s*(?:언제|서|열))", " " + re.sub(PERIOD, " ", q))
    said += [m[1]] if m and not re.fullmatch(SAY + "|전통|재래|전국|시골", m[1]) else []
    said += [m[1]] if (m := re.search(r"(?<![가-힣])([가-힣]{2,4}?)(?:시)?장(?=\s*(?:은|이)?\s*(?:(?:언제|오늘|내일|모레|주말에?|[월화수목금토일]요일에?)\s*)?(?:서|섭|섰|열리))", q)) and not re.fullmatch(r"전통|재래|오일|시골|민속", m[1]) else []
    where = spot(q, data)
    hit = []
    core = lambda s: re.sub(r"\s|\(.*?\)|종합|전통|중앙|상설|공설|민속|오일|5일|시장", "", s)  # noqa: E731
    for n in filter(None, said):
        hit = [r for r in (fair if fairs else all_) if n in re.sub(r"\s", "", r[0])] or [r for r in all_ if n in re.sub(r"\s", "", r[0])]
        if where and len({r[1] for r in hit}) > 1:
            in_ = inside(data.town, where)
            hit = [r for r in hit if held(r[1], in_, where[1])] or hit
        if hit:
            hit.sort(key=lambda r: (core(r[0]) != n, -r[4]))
            break
    call = lambda r: f"{r[1]} {r[2]}".strip()  # noqa: E731
    odd = lambda d, x: d.day == 31 and "1" in x  # noqa: E731
    if hit and len(hit) <= 6 and not (where and len(hit) == 1 and not re.search("시장", q) and not hit[0][3]):
        with_ = [r for r in hit if r[3]]
        if not with_:
            r = hit[0]
            more = f"비슷한 이름으로 {', '.join(f'{x[0]}({x[1]})' for x in hit[1:4])}도 있습니다. " if len(hit) > 1 else ""
            near = [x for x in fair if x[1] == r[1]][:3]
            text = f"{josa(r[0], '은', '는')} 장날이 따로 없이 날마다 여는 시장으로 올라 있습니다. {call(r)}에 있고 가게는 {r[4]:,}곳입니다. {more}" + (f"{r[1]}에서 오일장이 서는 곳은 {', '.join(f'{x[0]}(끝자리 {ends(x[3])})' for x in near)}입니다. " if near else "") + "쉬는 날은 가게마다 다릅니다. "
            return out(text, f"{r[0]}의 장날", "시장", day, asks=asks)
        r = with_[0]
        n = next_fair(r[3], today)
        head = ""
        if a and a == b:
            yes = str(a.day % 10) in r[3]
            head = f"{josa(word, '은', '는')} {r[0]}의 장날{'인지 확실하지 않습니다. 끝자리가 1일인 장은 31일에 서는 곳도 있고 쉬는 곳도 있습니다' if odd(a, r[3]) else '입니다' if yes else '이 아닙니다'}. "
        text = head + f"{call(r)}의 {eun(r[0])} 끝자리가 {ends(r[3])}인 날에 장이 섭니다. " + (f"다음 장날은 {dated(n, today)}입니다. " if n != today else f"오늘({n.month}월 {n.day}일)이 장날입니다. " if not head else "") + f"한 달에 {every(r[3])}입니다. "
        text += "장날이 아닌 날에도 여는 가게가 있습니다. " if r[8] else ""
        more = [x for x in with_ if x is not r]
        text += f"비슷한 이름으로 {', '.join(f'{call(x)}의 {x[0]}(끝자리 {ends(x[3])})' for x in more[:3])}도 있습니다. " if more else ""
        return out(text, f"{r[0]}의 장날", "시장", day, _table(["시장", "장날", "다음 장날", "어디"], [(x[0], ends(x[3]), dated(next_fair(x[3], today), today), call(x)) for x in with_]), asks=asks)
    if said and not where and not hit:
        if not re.search(r"[가-힣]{2,}시장|장날", q):
            return None
        return _no(f"「{josa(said[0], '」이라는', '」라는')} 시장을 자료에서 찾지 못했습니다. 자료에는 전통시장으로 올라 있는 {len(all_):,}곳만 있습니다.") | {"예시": asks}
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": asks}
    label = where[0] if where else "전국"
    in_ = inside(data.town, where) if where else None
    mine = lambda rs: [r for r in rs if in_ is None or held(r[1], in_, where[1])]  # noqa: E731
    if fairs or a:
        rows = mine(fair)
        if not rows:
            return out(f"{label}에는 오일장이 서는 시장이 자료에 없습니다. 날마다 여는 전통시장은 {len(mine(all_)):,}곳입니다. ", f"{label}의 오일장", "시장", day, asks=asks)
        if a:
            days_ = [a + timedelta(days=n) for n in range((b - a).days + 1)][:7]
            on = [(r, [d for d in days_ if str(d.day % 10) in r[3] and d.day != 31]) for r in rows]
            on = sorted(((r, ds) for r, ds in on if ds), key=lambda x: (x[1][0], -x[0][4]))
            last = [r for r in rows if any(odd(d, r[3]) for d in days_)]
            text = f"{upon(word)} {label}에서 장이 서는 곳은 {len(on)}곳입니다. {', '.join(f'{r[0]}({r[1]}' + (f', {ds[0].day}일' if len(days_) > 1 else '') + ')' for r, ds in on[:5])}{' 등' if len(on) > 5 else ''}입니다. " if on else \
                f"{upon(word)} {label}에서 장이 선다고 확실히 말할 수 있는 곳은 없습니다. " if last else f"{upon(word)} {label}에서 장이 서는 곳은 없습니다. "
            text += f"끝자리가 1일과 6일인 장은 31일에 서는 곳도 있고 쉬는 곳도 있습니다. {label}에 {len(last)}곳이 있고, {', '.join(f'{r[0]}({r[1]})' for r in sorted(last, key=lambda r: -r[4])[:3])}{' 등' if len(last) > 3 else ''}입니다. " if last else ""
            if not on:
                n = min(next_fair(r[3], b + timedelta(days=1)) for r in rows)
                then = sorted((r for r in rows if str(n.day % 10) in r[3]), key=lambda r: -r[4])
                text += f"그다음 장날은 {dated(n, today)}이고, {', '.join(r[0] for r in then[:4])}{' 등' if len(then) > 4 else ''}에 섭니다. "
                on = [(r, [n]) for r in then]
            table = _table(["시장", "장날", "어디"], [(r[0], f"{ends(r[3])}", call(r)) for r, _ in on[:40]])
            return out(text + "큰 시장부터 적었습니다. " * (len(on) > 5), f"{word} {label}에서 장이 서는 곳", "시장", day, table, asks=asks)
        rows = sorted(rows, key=lambda r: -r[4])
        text = f"{label}에서 오일장이 서는 시장은 {len(rows)}곳입니다. " if len(rows) > 1 else ""
        text += f"{', '.join(f'{r[0]}({r[1].split()[-1]}, 끝자리 {ends(r[3])})' for r in rows[:4])}{' 등' if len(rows) > 4 else ''}입니다. " if len(rows) > 1 else f"{label}에서 오일장이 서는 곳은 {rows[0][0]} 하나이고, 끝자리가 {ends(rows[0][3])}인 날에 섭니다. "
        n = min(next_fair(r[3], today) for r in rows)
        text += f"가장 가까운 장날은 {dated(n, today)}이고, {', '.join(r[0] for r in rows if next_fair(r[3], today) == n)[:60].rstrip(', ')}에 섭니다. " if where else "지역이나 날짜를 함께 물으면 그곳만 골라 답합니다. "
        return out(text, f"{label}의 오일장", "시장", day, _table(["시장", "장날", "다음 장날", "어디"], [(r[0], ends(r[3]), dated(next_fair(r[3], today), today), call(r)) for r in rows[:40]]), asks=asks)
    rows = sorted(mine(all_), key=lambda r: -r[4])
    if re.search(r"많은|많이|많아", q) and (not where or where[1] == "시도"):
        n = {}
        for r in rows:
            k = r[1] if where or re.search(r"도시|시군구|[은는]\s*(?:구|시|군)(?=[은는이\s?]|$)", q) else r[1].split()[0]
            n[k] = n.get(k, 0) + 1
        top = sorted(n.items(), key=lambda x: -x[1])
        text = f"{label}에서 전통시장이 가장 많은 곳은 {top[0][0]}({top[0][1]}곳)입니다. 그다음은 {', '.join(f'{k}({v}곳)' for k, v in top[1:4])}입니다. 전통시장으로 인정받은 곳과 등록한 곳 {len(rows):,}곳을 셌습니다. "
        return out(text, f"{label}에서 전통시장이 많은 곳", "시장", day, _table(["곳", "전통시장"], [(k, f"{v}곳") for k, v in top[:30]]), [_bar("전통시장이 많은 곳부터", "곳", top[:12])], asks)
    if not rows:
        return out(f"{label}에는 전통시장으로 올라 있는 곳이 없습니다. ", f"{label}의 전통시장", "시장", day, asks=asks)
    five = [r for r in rows if r[3]]
    text = f"{label}에는 전통시장이 {len(rows):,}곳 있습니다. 가게가 많은 곳은 {', '.join(f'{r[0]}({r[4]:,}곳)' for r in rows[:4])}{' 순' if len(rows) > 1 else ''}입니다. " + (f"이 가운데 {len(five)}곳에는 닷새마다 장이 섭니다. " if five else "")
    return out(text + "전통시장으로 인정받은 곳과 등록한 곳을 셌고, 가게 수는 지난 조사의 것입니다. ", f"{label}의 전통시장", "시장", day, _table(["시장", "가게", "장날", "주차장", "어디"], [(r[0], f"{r[4]:,}곳", ends(r[3]) if r[3] else "날마다", "있음" if r[5] else "-", call(r)) for r in rows[:40]]), asks=asks)


# ── 도서관과 박물관 ──

LIBRARY, MUSEUM = r"도서관", r"박물관|미술관"
NOT_OPEN = r"자리(?!\s*잡)|열람실|좌석|붐[비볐빈벼]|혼잡|한산|대출\s*(?:많|순위|건수)|취업|사서|아파트|집값|전세|월세|주차|대학\s*도서관|버스|지하철|날씨|기온|비\s*[와오올]|예산"
HOLY = r"공휴일|휴일"


def day_of(q, now):
    """(날이나 None, 요일 번호(7은 공휴일), 부르는 말, 시각이나 None). 날을 말하지 않았으면 오늘."""
    today = now.date()
    at = clock(q, None)
    if re.search(HOLY, q) and not re.search(r"오늘|내일", q):
        return None, 7, "공휴일", at
    p = period(q, today) if re.search(PERIOD, q) else None
    if m := re.search(r"([월화수목금토일])요일", q):
        return None, W.index(m[1]), f"{m[1]}요일", at
    if "주말" in q:
        return None, 6, "일요일", at
    if re.search(r"평일", q):
        return None, 1, "평일", at
    d = p[0] if p and p[0] == p[1] else today
    if p and p[2].endswith("연휴"):  # 「설날에 도서관 열어?」를 오늘로 읽던 것
        d = p[0] + timedelta(days=1)
    elif p and p[2].startswith("크리스마스"):
        d = p[1]
    word = "내일" if d == today + timedelta(days=1) else "오늘" if d == today else ""
    live = re.search(r"지금|현재|문\s*연|열려\s*있|열었", q) and d == today
    if live:
        at = now.hour * 100 + now.minute
    word = "지금" if live else f"{word}({d.month}월 {d.day}일 {W[d.weekday()]}요일)" if word else f"{x}({d.month}월 {d.day}일 {W[d.weekday()]}요일)" if (x := calendar.name(d)) and not x.startswith("대체") else f"{d.month}월 {d.day}일({W[d.weekday()]})"
    return d, 7 if calendar.name(d) else d.weekday(), word, at


def state(r, kind, d, no):
    """그날 여는지: (True · False · None, 여는 시간). None은 자료로 알 수 없는 것."""
    week, sat, off, shut = (r[3], r[4], r[5], r[6]) if kind == "도서관" else (r[3], r[3], r[4], r[5])
    if "X" in shut:
        return False, ""
    name = calendar.name(d) if d else ""
    if no == 7:
        if (d.month, d.day) == (1, 1) and "N" in shut if d else False:
            return False, ""
        if name in ("설날", "추석") and "M" in shut or "H" in shut or d and str(d.weekday()) in shut:
            return False, ""
    elif str(no) in shut:
        return False, ""
    span = off if no == 7 else (off or sat) if no == 6 and kind == "도서관" else sat if no == 5 else week
    if "?" in shut or not span:
        return None, span
    return True, span


def closing(r, kind):
    text = r[7] if kind == "도서관" else r[6]
    return f"쉬는 날은 「{text}」로 적혀 있습니다. " if text and not re.search("무휴", text) else "쉬는 날 없이 여는 것으로 올라 있습니다. " if text else ""


def fee(r):
    return "어른 요금은 자료에 없습니다. " if r[7] is None else f"어른 요금은 {r[7]:,}원입니다. " if r[7] else "입장료는 무료로 올라 있습니다. "


ASK_HOURS = "여는 시간은 기관이 적어 올린 것이라 실제와 다를 수 있으니, 가기 전에 전화로 확인해 보세요. "


def culture(q, data, now):
    kind = "도서관" if re.search(LIBRARY, q) else "박물관" if re.search(MUSEUM, q) else None
    if not kind or re.search(NOT_OPEN, q) or data.town is None or data.live is None:
        return None
    sheet = data.live.get(CULTURE)
    if not sheet or kind not in sheet:
        return _no(f"{kind} " + WAIT) | {"예시": ASKS}
    all_, day, noun = sheet[kind], sheet["날"], "도서관" if kind == "도서관" else "미술관" if "미술관" in q and "박물관" not in q else "박물관"
    if noun == "미술관":
        all_ = [r for r in all_ if re.search("미술|갤러리|아트", r[0])]
    asks = [x for x in (["부평구에 일요일에 여는 도서관 있어?", "연수청학도서관 몇 시까지 해?", ASKS[3]] if kind == "도서관" else ["국립중앙박물관 월요일에 해?", "서울에 월요일에 여는 박물관은?", "인천에 무료 박물관 있어?"]) if x != q]
    d, no, word, at = day_of(q, now)
    tel = lambda r: (r[9] if kind == "도서관" else r[8]) or "-"  # noqa: E731
    xy = lambda r: (r[10], r[11]) if kind == "도서관" else (r[9], r[10])  # noqa: E731
    # 이름
    flat = lambda s: re.sub(r"\s|\(.*?\)", "", s)  # noqa: E731
    said = [w for w in re.findall(rf"[가-힣A-Za-z\d]{{2,}}(?:{LIBRARY}|{MUSEUM})", q)] + [flat(w) for w in re.findall(rf"(?:국립|시립|구립)[가-힣\s]{{0,12}}?(?:{LIBRARY}|{MUSEUM})", q)]
    where = spot(re.sub(rf"\S*(?:{LIBRARY}|{MUSEUM})", lambda m: " " if m[0] in said and not data.town.find(re.sub(rf"(?:{LIBRARY}|{MUSEUM})$", "", m[0]))[0] else m[0], q), data)
    hit = []
    for n in sorted(dict.fromkeys(said), key=len, reverse=True):
        if re.fullmatch(rf"(?:공공|작은|어린이|동네|시립|구립|국립|사립|무료|근처|가까운|큰|일반)(?:{LIBRARY}|{MUSEUM})", n):
            continue
        hit = [r for r in all_ if flat(r[0]) == n] or [r for r in all_ if n in flat(r[0])] or [r for r in all_ if re.sub(rf"(?:{LIBRARY}|{MUSEUM})$", "", n) in flat(r[0]) and len(n) > 5]
        if hit and where and len(hit) > 1:
            in_ = inside(data.town, where)
            hit = [r for r in hit if held(r[1], in_, where[1])] or hit
        if hit:
            break
    name_only = [n for n in said if not data.town.find(re.sub(rf"(?:{LIBRARY}|{MUSEUM})$", "", n))[0]]
    if hit and (len({r[1] for r in hit}) == 1 and len(hit) <= 3 or len(hit) == 1):
        r = hit[0]
        ok, span = state(r, kind, d, no)
        when = "오늘" if word == "지금" else word
        head = ""
        if ok is False:
            head = f"{josa(r[0], '은', '는')} {upon(when)} 쉬는 것으로 올라 있습니다. "
            if "X" in (r[6] if kind == "도서관" else r[5]):
                head = f"{josa(r[0], '은', '는')} 휴관하고 있는 것으로 올라 있습니다. "
        elif ok:
            t0, t1 = map(int, span.split("-"))
            until = "24시간 엽니다" if hours(span) == "24시간" else f"{say(t0)}부터 {say(t1)}까지 엽니다"
            head = f"{josa(r[0], '은', '는')} {upon(when)} {until}. " + (f"지금은 {'열려 있을 시간' if t0 <= at < t1 else '닫혀 있을 시간'}입니다. " if word == "지금" else "")
        else:
            head = f"{josa(r[0], '이', '가')} {upon(when)} 여는지는 자료로 알 수 없습니다. "
        times = [("평일", r[3]), ("토요일", r[4]), ("일요일과 공휴일", r[5])] if kind == "도서관" else [("평소", r[3]), ("공휴일", r[4])]
        if kind == "박물관" and r[3] == r[4]:
            times = times[:1]
        text = head + "평소 여는 시간은 " + ", ".join(f"{k} {hours(v)}" for k, v in times if v).replace("평소 ", "", 1 if kind == "박물관" else 0) + "입니다. " if any(v for _, v in times) else head
        text += closing(r, kind) + (fee(r) if kind == "박물관" else "") + f"{r[1]}에 있고, " + (f"전화는 {tel(r)}입니다. " if tel(r) != "-" else "전화번호는 자료에 없습니다. ") + ASK_HOURS
        more = [x[0] for x in hit[1:]]
        text += f"비슷한 이름으로 {', '.join(more)}도 있습니다. " if more else ""
        return out(text, f"{r[0]}의 여는 시간", kind, day, asks=asks)
    if len(hit) > 1:
        return _no(f"이름에 「{said[0]}」이 들어가는 곳이 {len(hit)}곳입니다({', '.join(f'{r[1]} {r[0]}' for r in hit[:4])}{' 등' if len(hit) > 4 else ''}). 시나 구 이름을 함께 적어 주세요.") | {"예시": asks}
    if name_only and not hit and not re.fullmatch(rf"(?:공공|작은|어린이|동네|시립|구립|국립|사립|무료|근처|가까운|큰|일반)(?:{LIBRARY}|{MUSEUM})", name_only[0]):
        return _no(f"「{name_only[0]}」을 자료에서 찾지 못했습니다. 지자체가 올리지 않았거나 이름이 다를 수 있습니다.") | {"예시": asks}
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": asks}
    timed = bool(re.search(rf"{PERIOD}|{HOLY}|평일|지금|현재|문\s*(?:을\s*)?(?:연|여|열)|여는|열려|몇\s*시|\d\s*시|밤|늦게|야간|저녁", q))
    if not re.search(rf"어디|있|몇|많|추천|알려|목록|무료|{SAY}", re.sub(rf"{LIBRARY}|{MUSEUM}", " ", q)) and not timed and not where:
        return None
    if re.search(r"많|적은", q) and not timed and (not where or where[1] in ("시도", "나라")):  # 어디에 많은지
        n = {}
        for r in all_:
            if kind == "도서관" and r[2] == "작" and "작은" not in q:
                continue
            side = r[1].split()[0] if r[1] else ""
            if side and (not where or held(r[1], inside(data.town, where), where[1])):
                n[r[1] if where or re.search(r"구|군|도시|동네|시(?=[은는이가\s])", q) else side] = n.get(r[1] if where or re.search(r"구|군|도시|동네|시(?=[은는이가\s])", q) else side, 0) + 1
        few = "적은" in q
        top = sorted(n.items(), key=lambda x: (x[1] if few else -x[1], x[0]))
        if len(top) > 1:
            what = f"공공{noun}" if kind == "도서관" and "작은" not in q else noun
            text = f"{where[0] + '에서 ' if where else ''}{_ga(what)} 가장 {'적은' if few else '많은'} 곳은 {top[0][0]}({top[0][1]}곳)입니다. 그다음은 {', '.join(f'{k}({v}곳)' for k, v in top[1:4])}입니다. " + ("아파트나 주민센터에 있는 작은도서관은 뺐습니다. " if what.startswith("공공") else "")
            return out(text + "지자체가 올린 곳만 셌습니다. ", f"{where[0] if where else '전국'}에서 {_ga(noun)} 많은 곳", kind, day, _table(["곳", noun], [(k, f"{v}곳") for k, v in top[:30]]), [_bar(f"{noun}, {'적은' if few else '많은'} 곳부터", "곳", top[:12])], asks)
    if not where and timed and d and at is None and (no == 7 or re.search(r"새해|설|추석|크리스마스|신정", q)):  # 「새해 첫날 도서관 열어?」는 곳을 몰라도 대개 여는지 답할 수 있다
        main = [r for r in all_ if kind != "도서관" or r[2] != "작"]
        seen = [state(r, kind, d, no)[0] for r in main]
        yes, dark = sum(x is True for x in seen), sum(x is None for x in seen)
        sure = len(main) - dark
        if sure > 100:
            what = "공공도서관" if kind == "도서관" else "박물관과 미술관"
            most = f"{eun(what)} 대부분 쉽니다" if yes < .2 * sure else f"{eun(what)} 대부분 엽니다" if yes >= .8 * sure else f"문을 여는 {eun(what)} 절반{'이 안 됩니다' if yes < .5 * sure else '이 넘습니다'}"
            return out(f"{upon(word)} {most}. 여는지 알 수 있는 {sure:,}곳 가운데 {yes:,}곳이 문을 엽니다. "
                       + (f"{dark:,}곳은 자료로 알 수 없어 뺐습니다. " if dark else "") + "구나 시 이름을 넣어 물어보시면 여는 곳을 찾아 드립니다. ", f"{word} 전국의 {noun}", kind, day, asks=[f"새해 첫날 서울에 여는 {noun}" if (d.month, d.day) == (1, 1) else asks[0], *asks[:2]])
    if not where:
        return _no(f"어느 지역의 {noun}인지 알 수 없습니다. 「부평구」처럼 구나 시 이름을 넣어 물어보세요.") | {"예시": asks}
    in_, label = inside(data.town, where), where[0]
    rows, far = [r for r in all_ if held(r[1], in_, where[1])], {}
    if where[1] == "동":
        spots = data.live.get(SPOTS)
        at_ = dongs(data.town, where[2], spots["동"]["곳"]) if spots else []
        if len(at_):
            c = (float(at_["경도"].astype(float).mean()), float(at_["위도"].astype(float).mean()))
            far = {id(r): float(km(c, xy(r))) for r in all_ if xy(r)[0]}
            rows = sorted((r for r in all_ if far.get(id(r), 99) <= FAR), key=lambda r: far[id(r)])
    if kind == "도서관" and "작은" in q:
        rows = [r for r in rows if r[2] == "작"]
    if "어린이" in q and kind == "도서관":
        rows = [r for r in rows if "어린이" in r[0] or r[2] == "어"]
    free = kind == "박물관" and re.search(r"무료|공짜", q)
    if free:
        rows = [r for r in rows if r[7] == 0]
    near = f"{label} 한가운데에서 {FAR:g}km 안" if far else label
    adj = "무료로 올라 있는 " if free else ""
    if not rows:
        return out(f"{near}에는 {adj}{josa(noun, '이', '가')} 자료에 없습니다. 지자체가 올리지 않은 곳일 수 있습니다. ", f"{label}의 {noun}", kind, day, asks=asks)
    big = (lambda r: far[id(r)]) if far else (lambda r: (r[2] == "작", -r[8])) if kind == "도서관" else (lambda r: ("국공사대".find(r[2][0]), r[0]))
    dist = lambda r: [f"{far[id(r)]:.1f}km"] if far else []  # noqa: E731
    if timed:
        got = [(r, *state(r, kind, d, no)) for r in rows]
        yes = sorted((x for x in got if x[1] and (at is None or int(x[2][:4]) <= at < int(x[2][5:]))), key=lambda x: (-(at is None and bool(re.search("늦", q))) * int(x[2][5:]), big(x[0])))
        time = "" if at is None or word == "지금" else f" {say(at)}에"
        when = word if time else upon(word)
        if not yes:
            return out(f"{when}{time} {near}에서 문을 여는 것으로 올라 있는 {adj}{eun(noun)} 없습니다. {len(rows)}곳을 봤고, {'쉬는 날이거나 문을 닫은 시간입니다' if word == '지금' or time else '모두 쉬거나 여는지 알 수 없습니다'}. {ASK_HOURS}", f"{word} {label}에서 여는 {noun}", kind, day, asks=asks)
        text = f"{when}{time} {near}에서 문을 {'연' if word == '지금' else '여는'} {adj}{eun(noun)} {len(yes)}곳입니다. " + f"{', '.join(f'{r[0]}({hours(s)})' for r, _, s in yes[:4])}{' 등' if len(yes) > 4 else ''}입니다. "
        dark = sum(x[1] is None for x in got)
        text += f"{dark}곳은 여는지 자료로 알 수 없어 뺐습니다. " if dark else ""
        text += "작은도서관도 함께 셌습니다. " if kind == "도서관" and any(r[2] == "작" for r, _, _ in yes) and "작은" not in q else ""
        return out(text + ASK_HOURS, f"{word} {label}에서 여는 {noun}", kind, day, _table([noun, "여는 시간", *(["거리"] if far else []), *([] if kind == "도서관" else ["어른 요금"]), "전화"], [(r[0], hours(s), *dist(r), *([] if kind == "도서관" else ["-" if r[7] is None else f"{r[7]:,}원" if r[7] else "무료"]), tel(r)) for r, _, s in yes[:40]]), asks=asks)
    rows = sorted(rows, key=big)
    if kind == "도서관":
        main = [r for r in rows if r[2] != "작"]
        text = f"{near}에는 {noun}이 {len(rows)}곳 있습니다. " + (f"공공도서관이 {len(main)}곳, 작은도서관이 {len(rows) - len(main)}곳입니다. " if main and len(main) < len(rows) else "")
        text += (f"가장 가까운 곳은 {rows[0][0]}({far[id(rows[0])]:.1f}km)입니다. " if far else f"{'자리가 많은 곳은 ' if main and main[0][8] else ''}{', '.join(r[0] + (f'({r[8]:,}석)' if r[8] else '') for r in (main or rows)[:3])}입니다. ")
    else:
        text = f"{near}에는 {adj}{noun}이 {len(rows)}곳 있습니다. {', '.join(r[0] for r in rows[:5])}{' 등' if len(rows) > 5 else ''}입니다. " + ("무료로 적었어도 특별전은 돈을 받을 수 있습니다. " if free else "")
    head = [noun, "평일", *(["토요일"] if kind == "도서관" else []), *(["거리"] if far else []), *([] if kind == "도서관" else ["어른 요금"]), "쉬는 날"]
    return out(text + "지자체가 올린 곳만 셌습니다. " + ASK_HOURS, f"{label}의 {noun}", kind, day, _table(head, [(r[0], hours(r[3]) if r[3] else "-", *([hours(r[4]) if r[4] else "쉼"] if kind == "도서관" else []), *dist(r), *([] if kind == "도서관" else ["-" if r[7] is None else f"{r[7]:,}원" if r[7] else "무료"]), r[7 if kind == "도서관" else 6] or "-") for r in rows[:40]]), asks=asks)


def reply(q, data, now):
    if now is None:
        return None
    return market(q, data, now.date()) or festival(q, data, now.date()) or culture(q, data, now)
