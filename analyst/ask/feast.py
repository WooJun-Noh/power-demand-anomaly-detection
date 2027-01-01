"""「설 연휴에 추울까?」 「이번 추석에 비 올까?」 「설날 전기 얼마나 쓸까?」 「지난 연휴 추웠어?」의 명절과 연휴를 날짜로 고쳐 다시 묻는다.

두 주 안에 오는 명절은 예상으로 답한다. 더 먼 명절은 미리 내다본 값이 없으므로, 날씨는 그맘때가 보통 어떤지로, 전기는 지난 명절로 답하고 먼저 밝힌다.
오늘의 비나 지난 명절의 기온을 앞날의 답처럼 내놓지 않는 것이 이 파일의 일이다.
"""

import re
from datetime import date, timedelta

import holidays

from .words import holiday

DAYS = {  # 질문의 말 → (달력의 이름, 답에서 부르는 이름). 어버이날은 쉬는 날이 아니라 달력에 없다
    r"설날|설|구정": ("설날", "설 연휴"), r"추석|한가위": ("추석", "추석 연휴"), r"크리스마스|성탄절": ("기독탄신일", "크리스마스"), r"어린이날": ("어린이날", "어린이날"),
    r"어버이날": ("어버이날", "어버이날"), r"부처님\s*오신\s*날|석가탄신일": ("부처님오신날", "부처님 오신 날"), r"삼일절|3\.1절": ("삼일절", "삼일절"), r"현충일": ("현충일", "현충일"),
    r"광복절": ("광복절", "광복절"), r"개천절": ("개천절", "개천절"), r"한글날": ("한글날", "한글날")}
NAME = r"(?<![가-힣])(?P<앞>(?:올해|금년|내년|이번|다음|다가오는|돌아오는|오는)\s*)?(?P<이름>" + "|".join(DAYS) + r"|명절)(?:\s*(?:명절|연휴|당일|기간|때|동안|날))*(?:에는|에도|에|엔|은|는|도)?(?=\s)"
SKY = r"추[워운울]|춥|더[워운울]|덥|따뜻|따듯|포근|쌀쌀|기온|온도|날씨|몇\s*도|(?<![가-힣])(?:비|눈)(?:가|이|도)?\s*(?:많이\s*)?(?:와|오|올|내[리릴려])"
POWER = r"(?:전기|전력)(?!\s*(?:요금|세|료|값|가격|차|회사|생산))"
COMING = r"까(?:요)?\s*[?.!]*$|려나|겠[지나네죠]|예상|예측|전망|(?:것|거)\s*같"
PAST = r"[왔았었였겠했렸썼]|추웠|더웠|작년|지난|저번|재작년|20\d\d|보다|비교|언제|며칠|제일|가장|평소|평일|요금|도매|미세|공기|선물|기차|표\s|고속|막히|막힐|문\s*(?:여|열|연|닫)|여나|열어|여는"
AHEAD = 13  # 날씨와 전기를 예상해 둔 날수(far.py · analyses.coming_days)


def _front(r, front):
    return r | {"답": front + r["답"], "알림": (front + r.get("알림", "")).strip()}


def span(a, b, year=False):
    return f"{f'{a.year}년 ' if year else ''}{a.month}월 {a.day}일" + (f"부터 {b.month}월 {b.day}일까지" if a < b else "")


def on(name, year):
    """그해 그날의 (시작, 끝). 설과 추석은 앞뒤 하루를 더한다."""
    return (date(year, 5, 8),) * 2 if name == "어버이날" else holiday(name, year)


def coming(q, today, ask):
    """앞으로 올 설과 추석. 물은 것이 아니면 None."""
    m = re.search(NAME, q)
    if not m or re.search(PAST, q.replace(m[0], " ")):
        return None
    sky, power = re.search(SKY, q), re.search(POWER, q)
    if bool(sky) == bool(power) or power and not (m["앞"] or re.search(COMING, q)):  # 「추석에 전기 얼마나 써?」는 지난 추석을 물은 것으로 둔다
        return None
    first = today.year + bool(m["앞"] and "내년" in m["앞"])
    named = [v for k, v in DAYS.items() if re.fullmatch(k, m["이름"])] or [DAYS[r"설날|설|구정"], DAYS[r"추석|한가위"]]  # 「명절」은 먼저 오는 쪽
    near, name, word = min(((s, n, w) for n, w in named for y in (first, first + 1) if (s := on(n, y)) and s[1] >= today), default=(None, "", ""))
    if not near or m["앞"] and re.search("올해|금년", m["앞"]) and near[0].year != today.year:  # 올해 것은 이미 지났다
        return None
    a, b = near
    if not m["앞"] and not re.search(COMING, q) and (s := on(name, a.year - 1)) and (today - s[1]).days <= 14:  # 막 지난 「크리스마스 날씨」는 지난 것을 물은 말이다
        return None
    rest = " ".join(f"{q[:m.start()]} {q[m.end():]}".split())
    if (b - today).days <= AHEAD:
        r = ask(f"{span(max(a, today), b)} {rest}")
        return r if r["됨"] else None
    when = f"{f'{a.year}년 ' if a.year != today.year else ''}{word}({a.month}월 {a.day}일{f'~{b.month}월 {b.day}일' if a < b else ''})"
    mid = a + (b - a) // 2
    if sky:
        place = " ".join(re.sub(rf"(?:{SKY}).*$", "", rest).split())
        place = re.sub(r"(?:에|에는|은|는|이|가|에서)$", "", place) if len(place) > 2 else place
        place = re.sub(r"(?:^|\s)(?:많이|얼마나|또|엄청|좀|올해도|전국)(?=\s|$)", " ", f" {place}").strip()
        r = ask(f"{mid.month}월 {mid.day}일쯤 {place} 보통 몇 도야?".replace("  ", " "))
        if r["됨"] and re.search(r"(?<![가-힣])[비눈](?:가|이|도)?\s", rest) and (wet := next((s for s in r["본문"] if s.startswith("비나 눈은")), "")):  # 비를 물었으면 비부터
            head = re.sub(r"의 하루 평균기온은.*", "에는 비나 눈이 ", r["한줄"]) + wet.removeprefix("비나 눈은 ")
            body = [r["한줄"], *(s for s in r["본문"] if s != wet)]
            r = r | {"답": " ".join((head, *body)), "한줄": head, "본문": body}
        return _front(r, f"{when}의 날씨는 아직 알 수 없습니다. 날씨는 두 주 뒤까지만 예상하므로, 그맘때가 보통 어떤지로 답합니다. ") if r["됨"] else None
    old = next((s for y in range(a.year - 1, a.year - 4, -1) if (s := on(name, y)) and s[1] < today), None)
    r = ask(f"{span(*old, True)} 전기 얼마나 썼어?") if old else {"됨": False}
    return _front(r, f"{when}에 전기를 얼마나 쓸지는 아직 예측하지 않습니다. 예측은 두 주 뒤까지입니다. 지난 {word}로 답합니다. ") if r["됨"] else None


def last_break(today):
    """다 지난 연휴 가운데 가장 최근 것의 (첫날, 마지막 날). 주말과 공휴일이 사흘 넘게 이어진 때다. 넉 달 안에 없으면 None."""
    red = {d for y in (today.year - 1, today.year) for d in holidays.country_holidays("KR", years=y)}
    off = lambda d: d in red or d.weekday() > 4  # noqa: E731
    b = today
    while off(b):  # 지금 쉬고 있는 연휴는 지난 것이 아니다
        b -= timedelta(days=1)
    while b > today - timedelta(days=120):
        while not off(b):
            b -= timedelta(days=1)
        a = b
        while off(a - timedelta(days=1)):
            a -= timedelta(days=1)
        if (b - a).days > 1 and any(a + timedelta(days=n) in red for n in range((b - a).days + 1)):
            return a, b
        b = a - timedelta(days=1)
    return None


def gone(q, today, ask):
    """「지난 연휴 추웠어?」 「저번 연휴에 전기 얼마나 썼어?」."""
    m = re.search(r"(?<![가-힣])(?:지난|저번|지난번)\s*(?:황금\s*)?연휴(?:\s*(?:때|동안|기간|내내))?(?:에는|에|엔|은|는)?(?=\s)", q)
    if not m or not re.search(rf"{SKY}|추웠|더웠|[왔렸]|{POWER}|미세\s*먼지|공기", q) or re.search(r"설|추석|명절|크리스마스|보다|비교|요금", q) or not (got := last_break(today)):
        return None
    a, b = got
    when = f"{a} ~ {b}" if re.search(r"(?<![가-힣])(?:비|눈)(?:이|가|은|는|도)?\s", q) else span(a, b, True)  # 눈의 답은 해를 두 번 적은 기간을 읽지 못한다
    r = ask(f"{q[:m.start()]}{when} {q[m.end():].strip()}")
    return _front(r, f"지난 연휴는 {a.month}월 {a.day}일~{b.month}월 {b.day}일로 보았습니다. ") if r["됨"] else None


def fewer(q, today, ask):
    """「연휴에 전기 덜 써?」 「명절에 전기 줄어?」. 어느 연휴인지 말하지 않았으면 가장 최근의 설이나 추석으로 답한다. 두면 최근 네 주로 답한다."""
    if not re.fullmatch(rf"(?:명절|연휴)(?:\s*(?:연휴|때|기간|동안))*(?:에는|에|엔)?\s*(?:사람들이?\s*)?{POWER}(?:를|는|은)?\s*(?:(?:많이|얼마나|좀)\s*)*(?:덜|적게|줄)\S*(?:\s*(?:써|쓰|들|드)\S*)?\s*[?.!]*", q):
        return None
    got = max((s, w) for n, w in (DAYS[r"설날|설|구정"], DAYS[r"추석|한가위"]) for y in (today.year - 1, today.year) if (s := on(n, y)) and s[1] < today)
    r = ask(f"{got[1]}에 전기 덜 써?")
    return _front(r, f"가장 최근의 명절인 {got[1]}로 답합니다. ") if r["됨"] else None


def reply(q, today, ask):
    return coming(q, today, ask) or gone(q, today, ask) or fewer(q, today, ask)
