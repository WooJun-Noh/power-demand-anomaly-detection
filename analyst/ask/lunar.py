"""「오늘 음력 며칠이야?」 「음력 3월 5일은 양력으로 언제야?」 「다음 보름 언제야?」 「이번 달 손 없는 날」에 답한다. 달력만 보고 답하고, 받는 자료가 없다.

YEARS는 korean_lunar_calendar 꾸러미(한국천문연구원의 음양력)에서 뽑은 음력 달의 길이다. 1940년부터의 1,372달 모두 첫날이 따로 계산한 삭(한국 시각)의 날짜와 같고, 2024~2035년의 설날 · 추석 · 부처님 오신 날도 공휴일 달력과 같은 것을 확인했다.
"""

import re
from datetime import date, timedelta

from . import days
from .money import _no, _table

# 음력 해, 음력 1월 1일의 양력 날짜, 윤달(없으면 0), 달마다의 길이. 「9」는 29일, 「0」은 30일이고 윤달은 그 달 바로 뒤에 온다
YEARS = {int(y): (f"{y}-{d[:2]}-{d[2:]}", int(leap), size) for y, d, leap, size in (line.split() for line in """
    1940 0208 0 009090990909, 1941 0127 6 0090090990909, 1942 0215 0 090090090990, 1943 0205 0 909090090090, 1944 0126 4 9909090900900, 1945 0213 0 990990900090
    1946 0202 0 099099090090, 1947 0122 2 0099099090900, 1948 0210 0 090909909090, 1949 0129 7 0090909909090, 1950 0217 0 090090990909, 1951 0206 0 090090909090
    1952 0127 5 9090900909090, 1953 0214 0 909900900900, 1954 0204 0 990990900900, 1955 0124 3 0990990909000, 1956 0212 0 909099090900, 1957 0131 8 0909099090900
    1958 0219 0 900909909090, 1959 0208 0 900909090909, 1960 0128 6 0909009090909, 1961 0215 0 090909009090, 1962 0205 0 909909009009, 1963 0125 4 0909909090009
    1964 0213 0 090990909000, 1965 0202 0 909099099000, 1966 0122 3 9009099099009, 1967 0209 0 009009909090, 1968 0130 7 9009090909090, 1969 0217 0 909090090909
    1970 0206 0 099009090090, 1971 0127 5 9099090900090, 1972 0215 0 909909090009, 1973 0203 0 090990990009, 1974 0123 4 0090990990090, 1975 0211 0 009099099090
    1976 0131 8 0090909090990, 1977 0218 0 090090909099, 1978 0207 0 009090090909, 1979 0128 6 0990900900909, 1980 0216 0 099090900900, 1981 0205 0 909909900900
    1982 0125 4 0909909900900, 1983 0213 0 090990990900, 1984 0202 10 0900990990900, 1985 0220 0 900909099090, 1986 0209 0 900900909099, 1987 0129 6 0900909009090
    1988 0218 0 990909009009, 1989 0206 0 099090900900, 1990 0127 5 9099099009000, 1991 0215 0 909909909000, 1992 0204 0 900990990900, 1993 0123 3 9009090990909
    1994 0210 0 000909099090, 1995 0131 8 9009009090990, 1996 0219 0 909009090090, 1997 0208 0 990909009009, 1998 0128 5 0990990090009, 1999 0216 0 099099090009
    2000 0205 0 009909909009, 2001 0124 4 0009909909090, 2002 0212 0 009090990909, 2003 0201 0 009009099090, 2004 0122 2 9090090909090, 2005 0209 0 909090090099
    2006 0129 7 0909090900900, 2007 0218 0 990990900090, 2008 0207 0 099099090090, 2009 0126 5 0099099090900, 2010 0214 0 090909909090, 2011 0203 0 090090990909
    2012 0123 3 0900090990909, 2013 0210 0 090090909090, 2014 0131 9 9090909009090, 2015 0219 0 909909000909, 2016 0208 0 090990900900, 2017 0128 5 9090990909000
    2018 0216 0 909099090900, 2019 0205 0 090909909090, 2020 0125 4 0900909909090, 2021 0212 0 900909090909, 2022 0201 0 090900909090, 2023 0122 2 9090909009090
    2024 0210 0 909909009009, 2025 0129 6 0909909090009, 2026 0217 0 090990909000, 2027 0207 0 909099099000, 2028 0127 5 9009099099009, 2029 0213 0 009009909900
    2030 0203 0 909009090909, 2031 0123 3 0909090090909, 2032 0211 0 099090090090, 2033 0131 11 9099090900090, 2034 0219 0 909909090009, 2035 0208 0 090990990090
    2036 0128 6 0090990990090, 2037 0215 0 009099099090, 2038 0204 0 009090909909, 2039 0124 5 0090090909099, 2040 0212 0 090090090909, 2041 0201 0 099090090090
    2042 0122 2 9099090900900, 2043 0210 0 909909900900, 2044 0130 7 0909909909000, 2045 0217 0 090990990900, 2046 0206 0 090099099090, 2047 0126 5 0900909099090
    2048 0214 0 900900909099, 2049 0202 0 090900900909
""".replace(",", "\n").split("\n") if line.strip())}
ASKS = ["오늘 음력 며칠이야?", "이번 달 손 없는 날 언제야?", "다음 보름 언제야?"]
MEAN = r"왜|뭐|뜻|의미|무엇|무슨\s*날|어떤\s*날"
FREE = r"손\s*(?:이\s*)?(?:없는|업는|없을)\s*날"
FULL = r"(?<![가-힣])(?:음력\s*)?(?:정월\s*)?(?:대)?보름(?:달|날)?(?![가-힣]*\s*(?:전|동안|뒤|후|치|간|만에|째|사이))"
ASKING = r"언제|며칠|몇\s*일|날짜|알려|있어|있나|남았|몇\s*월"
SOLAR = r"(?:((?:19|20)\d\d)\s*년\s*)?(1[0-2]|[1-9])\s*월\s*(3[01]|[12]\d|[1-9])\s*일"


def months():
    """[(음력 해, 달, 윤달인가, 첫날, 길이)]."""
    out = []
    for y, (first, leap, size) in YEARS.items():
        d, names = date.fromisoformat(first), [m for n in range(1, 13) for m in ([(n, False), (n, True)] if n == leap else [(n, False)])]
        for (n, extra), c in zip(names, size):
            out.append((y, n, extra, d, 29 if c == "9" else 30))
            d += timedelta(days=out[-1][4])
    return out


MONTHS = months()
LAST = MONTHS[-1][3] + timedelta(days=MONTHS[-1][4] - 1)


def lunar(d):
    """양력 날짜의 음력 (해, 달, 일, 윤달인가). 표 밖이면 None."""
    return next(((y, m, (d - a).days + 1, extra) for y, m, extra, a, n in MONTHS if a <= d < a + timedelta(days=n)), None)


def solar(y, m, n, extra=False):
    """음력 날짜의 양력. 그런 날이 없으면 None."""
    return next((a + timedelta(days=n - 1) for yy, mm, e, a, size in MONTHS if (yy, mm, e) == (y, m, extra) and n <= size), None)


def say(d, year=False):
    return f"{f'{d.year}년 ' if year else ''}{d.month}월 {d.day}일({days.W[d.weekday()]})"


def told(x, year=False):
    return f"음력 {f'{x[0]}년 ' if year else ''}{'윤' if x[3] else ''}{x[1]}월 {x[2]}일"


def left(d, today):
    n = (d - today).days
    return "오늘입니다. " if not n else f"{n:,}일 남았습니다. " if n > 0 else f"{-n:,}일 지났습니다. "


def out(text, read, lines=(), asks=None):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": ["출처: 한국천문연구원의 음양력에 맞춘 달력 계산"], "줄": list(lines), "그래프": [], "예시": list(asks or ASKS)}


def day(q, today):
    """질문이 말한 양력 하루. 없으면 None."""
    for word, n in (("그저께", -2), ("그제", -2), ("어제", -1), ("오늘", 0), ("내일", 1), ("글피", 3), ("모레", 2)):
        if word in q:
            return today + timedelta(days=n)
    if m := re.search(SOLAR, q):
        y = int(m[1]) if m[1] else today.year + (1 if re.search(r"내년", q) else -1 if re.search(r"작년|지난해", q) else 0)
        try:
            return date(y, int(m[2]), int(m[3]))
        except ValueError:
            return None
    return None


def free(q, today):
    """「이번 달 손 없는 날」. 음력 날짜가 9나 0으로 끝나는 날."""
    a, b, word = today, today + timedelta(days=30), "앞으로 한 달"
    month = re.search(r"(?:(20\d\d)\s*년\s*)?(?<!\d)(1[0-2]|[1-9])\s*월", q)
    one = day(q, today)
    if one:
        x = lunar(one)
        if not x:
            return None
        after = next(d for d in (one + timedelta(days=n) for n in range(1, 31)) if (y := lunar(d)) and y[2] % 10 in (9, 0))
        yes = x[2] % 10 in (9, 0)
        return out(f"{say(one)}은 손 없는 날{'입니다' if yes else '이 아닙니다'}. {told(x)}이고, 손 없는 날은 음력 날짜가 9나 0으로 끝나는 날입니다. 그 뒤로 가장 가까운 손 없는 날은 {say(after)}입니다.", f"{say(one)}이 손 없는 날인지")
    if month or re.search(r"(?:이번|다음|이|담)\s*달", q):
        y, m = (int(month[1]) if month[1] else today.year + (1 if "내년" in q or int(month[2]) < today.month else 0), int(month[2])) if month else divmod(today.year * 12 + today.month - 1 + bool(re.search(r"다음|담", q)), 12)
        m += not month
        a, b = date(y, m, 1), date(y + m // 12, m % 12 + 1, 1) - timedelta(days=1)
        word = f"{y}년 {m}월"
    elif re.search(r"(?:이번|다음)\s*주(?!\s*말)", q):
        a = today - timedelta(days=today.weekday()) + timedelta(days=7 * ("다음" in q))
        b, word = a + timedelta(days=6), "다음 주" if "다음" in q else "이번 주"
    elif re.search(r"(?:이번|다음|담|금)\s*주\s*말|^\s*주말에?\s", q) and not month:
        a = today + timedelta(days=5 - today.weekday() + 7 * bool(re.search(r"다음|담", q)))
        b, word = a + timedelta(days=1), "다음 주말" if re.search(r"다음|담", q) else "이번 주말"
    if b > LAST or a < MONTHS[0][3]:
        return _no(f"음력 달력은 {MONTHS[0][3].year}년부터 {LAST.year}년까지 담아 두었습니다.") | {"예시": ASKS}
    at = [d for d in (a + timedelta(days=n) for n in range((b - a).days + 1)) if lunar(d)[2] % 10 in (9, 0)]
    if re.search(r"주말|토요일|일요일", q) and not word.endswith("주말"):
        at, word = [d for d in at if d.weekday() > 4], word + "의 주말"
    if not at or at[-1] < today and not month:
        nxt = next(d for d in (b + timedelta(days=n) for n in range(1, 120)) if lunar(d)[2] % 10 in (9, 0) and (d.weekday() > 4 or "주말" not in word))
        return out(f"{word}에는 {'남은 ' if at else ''}손 없는 날이 없습니다. 그 뒤로 가장 가까운 날은 {say(nxt)}입니다. 손 없는 날은 음력 날짜가 9나 0으로 끝나는 날입니다.", f"{word} 손 없는 날")
    if word == "앞으로 한 달":  # 첫 문장이 큰 글씨라 날짜를 모두 늘어놓지 않는다
        text = f"가장 가까운 손 없는 날은 {say(at[0])}입니다. 그 뒤로 한 달 안에는 {', '.join(say(d) for d in at[1:])}입니다. "
    elif len(at) > 3:
        off = [d for d in at if d.weekday() > 4]
        text = f"{word} 손 없는 날은 {', '.join(f'{d.day}일' for d in at)}입니다. " + (f"이 가운데 주말은 {', '.join(f'{d.day}일({days.W[d.weekday()]})' for d in off)}입니다. " if off else "모두 평일입니다. ")
    else:
        text = f"{word} 손 없는 날은 {', '.join(say(d) for d in at)}입니다. "
    if a < today and (rest := [d for d in at if d >= today]) and len(rest) < len(at):
        text += f"오늘부터 남은 날은 {len(rest)}일입니다. "
    tell = "손 없는 날은 음력 날짜가 9나 0으로 끝나는 날이고, 예부터 이사나 큰일을 하기에 좋다고 여겨 온 풍속입니다. "
    return out(tell + text if re.search(MEAN, q) else text + tell, f"{word} 손 없는 날", _table(["양력", "음력"], [(say(d), told(lunar(d))) for d in at]))


def full(q, today):
    """「다음 보름 언제야」. 음력 15일. 「정월 대보름」은 음력 1월 15일."""
    first = bool(re.search(r"정월|대보름", q))
    at = [a + timedelta(days=14) for _, m, e, a, _ in MONTHS if not first or m == 1 and not e]
    if first and (y := re.search(r"(20\d\d)\s*년", q)) or "내년" in q:
        y = int(y[1]) if first and y else today.year + 1
        at = [d for d in at if d.year == y]
    else:
        at = [d for d in at if d >= today]
    if not at:
        return _no(f"음력 달력은 {MONTHS[0][3].year}년부터 {LAST.year}년까지 담아 두었습니다.") | {"예시": ASKS}
    d, name = at[0], "정월 대보름" if first else "다음 보름"
    more = "" if first else f"그다음 보름은 {say(at[1], at[1].year != d.year)}입니다. "
    return out(f"{name}은 {say(d, True)}입니다. {told(lunar(d))}이고, {left(d, today)}{more}달이 가장 둥근 때는 보름날보다 하루이틀 늦기도 합니다.", name)


def reply(q, today):
    q = q.strip()
    if re.search(FREE, q):
        return None if re.search(r"날씨|비\s|눈\s|춥|추[워울]|비용|싸|비싸", q) else free(q, today)
    if re.search(FULL, q) and re.search(ASKING, q) and not re.search(r"날씨|비\s|흐[리림]|맑|보[이일]|보여|볼\s*수|몇\s*시|전기|집값|축제|행사", q):
        return full(q, today)
    if re.search(r"(?<![가-힣])윤달", q) and re.search(ASKING, q) and not re.search(r"왜|뜻|뭐", q):
        y, m, _, a, n = next(x for x in MONTHS if x[2] and x[3] + timedelta(days=x[4] - 1) >= today)
        return out(f"다음 윤달은 {y}년 윤{m}월입니다. 양력으로 {say(a, True)}부터 {say(a + timedelta(days=n - 1))}까지입니다. {left(a, today) if a > today else ''}", "다음 윤달")
    if re.search(r"음력\s*(?:설|추석)", q):
        return days.reply(re.sub(r"음력\s*(설|추석)날?", lambda m: {"설": "설날"}.get(m[1], m[1]), q), today)
    if not re.search(r"음력|양력", q) or re.search(r"날씨|기온|전기|집값|주가|뜻|차이|왜|뭐야", q):
        return None
    m = re.search(rf"음력\s*(?:으로\s*)?(?:(?:생일|생신|제사|기일)\S*\s*)?(?:((?:19|20)\d\d)\s*년\s*)?(윤\s*)?(정월|동짓달|섣달|1[0-2]\s*월|[1-9]\s*월)\s*(초하루|그믐|보름|초?\s*(?:30|[12]\d|[1-9])\s*일)|(?:((?:19|20)\d\d)\s*년\s*)음력\s*(?:(?:생일|생신)\S*\s*)?(윤\s*)?(1[0-2]\s*월|[1-9]\s*월)\s*((?:30|[12]\d|[1-9])\s*일)", q)
    if m:
        year, extra, month, n = (m[k] or m[k + 4] for k in range(1, 5))
        mo = {"정월": 1, "동짓달": 11, "섣달": 12}.get(month) or int(re.sub(r"\D", "", month))
        size = lambda y: next((s for yy, mm, e, _, s in MONTHS if (yy, mm, e) == (y, mo, bool(extra))), 0)  # noqa: E731
        at = lambda y: solar(y, mo, {"초하루": 1, "보름": 15, "그믐": size(y)}.get(n) or int(re.sub(r"\D", "", n)), bool(extra))  # noqa: E731
        ys = [int(year)] if year else [today.year + (1 if "내년" in q else -1 if re.search(r"작년|지난해", q) else 0)] if re.search(r"올해|내년|작년|지난해", q) else [y for y in YEARS if (d := at(y)) and d >= today][:1]
        d = at(ys[0]) if ys else None
        if ys and ys[0] not in YEARS:
            return _no(f"음력 달력은 {min(YEARS)}년부터 {max(YEARS)}년까지 담아 두었습니다.") | {"예시": ASKS}
        what = f"음력 {'윤' if extra else ''}{mo}월 {n.replace(' ', '') if n[0].isdigit() else n}"
        if d is None:
            return _no(f"{f'{ys[0]}년 ' if ys else ''}{what}은 달력에 없습니다. 음력 달은 29일이나 30일이고, 윤달은 드물게 듭니다.") | {"예시": ASKS}
        also = solar(ys[0], mo, lunar(d)[2], True) if not extra else None
        text = f"{f'{ys[0]}년 ' if year or len(set([ys[0], today.year])) > 1 or d.year != ys[0] else ''}{what}은 양력으로 {say(d, True)}입니다. {left(d, today) if (today - d).days < 400 else ''}"
        if also:
            text += f"이해에는 윤{mo}월도 있어, 음력 윤{mo}월 {lunar(d)[2]}일은 {say(also)}입니다. "
        nxt = at(ys[0] + 1) if d >= today else next((x for y in YEARS if y >= today.year - 1 and (x := at(y)) and x >= today), None)
        return out(text + (f"{'이듬해에는' if d >= today else '다음에 돌아오는 날은'} {say(nxt, True)}입니다." if nxt else ""), f"{what}의 양력 날짜", asks=["오늘 음력 며칠이야?", "다음 보름 언제야?", "설날 언제야?"])
    if not re.search(ASKING + r"|음력\S*\s*[?]?$|바꾸|변환", q):
        return None
    d = day(q, today) or (today if re.search(r"지금|음력\s*(?:날짜|며칠|몇)", q) and not re.search(r"\d\s*월|생일|제사", q) else None)
    x = lunar(d) if d else None
    if not x:
        return _no("음력이나 양력 날짜를 함께 적어 주세요. 예: 「음력 3월 5일은 양력으로 언제야?」") | {"예시": ASKS} if not d else _no(f"음력 달력은 {MONTHS[0][3].year}년부터 {LAST.year}년까지 담아 두었습니다.") | {"예시": ASKS}
    return out(f"{say(d, d.year != today.year)}은 {told(x, True)}입니다. " + ("보름날입니다. " if x[2] == 15 else "") + ("손 없는 날(음력 날짜가 9나 0으로 끝나는 날)이기도 합니다. " if x[2] % 10 in (9, 0) else ""), f"{say(d)}의 음력 날짜")
