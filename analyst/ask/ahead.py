"""「내일」 「모레」 「다음 주 화요일」 「앞으로 사흘」처럼 아직 오지 않은 날의 수요를 묻는 말을 날짜로 바꾼다.

어디까지 예측해 두었는지는 보지 않는다. 자료 밖의 날은 planner.check()가 줄이거나 뺀다.
"""

import re
from datetime import timedelta

from .words import WD, N, _length

NEXT = r"다음\s*주"
SOON = r"예측|전망|예상|쓸(?!모)|될|남은"  # 앞일을 묻는 말. 「이번 주」나 날짜만으로는 지난 날인지 앞날인지 알 수 없다


def find(q, today):
    """(첫날, 마지막 날, 그 말을 뺀 질문). 앞날을 묻지 않으면 None."""
    q = re.sub(r"(?<!\d)(\d{1,2})월\s*(\d{1,2})일\s*(부터|에서|~)\s*(?=(\d{1,2})일)", lambda m: f"{m[1]}월 {m[2]}일{m[3]} {m[1]}월 " if int(m[4]) > int(m[2]) else m[0], q)  # 「1월 1일부터 6일까지」의 6일도 1월이다
    monday, days, soon = today - timedelta(days=today.weekday()), [], re.search(SOON, q)

    def put(pattern, to, use=True):
        nonlocal q
        if not use:
            return

        def one(m):
            got = to(m)
            if not got or got[1] <= today:
                return m[0]
            days.extend(got)
            return " "
        q = re.sub(pattern, one, q)

    plus = lambda a, b=None: (today + timedelta(days=a), today + timedelta(days=a if b is None else b))  # noqa: E731
    week = lambda n, a, b: (monday + timedelta(days=7 * n + a), monday + timedelta(days=7 * n + b))  # noqa: E731
    put(rf"(?:앞으로|향후)\s*(?:{N})\s*(?:간|동안)?", lambda m: plus(1, _length(m)))
    put(rf"(?:{N})\s*(?:뒤|후)(?:에|의|는)?", lambda m: plus(_length(m)) if m["u"] not in ("년", "해", "달", "개월") else None)
    put(rf"{NEXT}\s*(?:의\s*)?([{WD}])요일", lambda m: week(1, WD.index(m[1]), WD.index(m[1])))
    put(rf"{NEXT}\s*말", lambda m: week(1, 5, 6))
    put(NEXT, lambda m: week(1, 0, 6))
    put(rf"(?:이번\s*주|오는)\s*([{WD}])요일", lambda m: week(0, WD.index(m[1]), WD.index(m[1])))
    put(r"(?:이번|오는)\s*주말", lambda m: week(0, 5, 6), today.weekday() < 5 or soon)
    put(r"이번\s*주", lambda m: week(0, 0, 6), soon)
    first = days[0] if days else today  # 「다음 주 월요일이랑 화요일」의 화요일은 그 월요일 뒤다
    put(rf"([{WD}])요일", lambda m: (first + timedelta(days=(WD.index(m[1]) - first.weekday() - 1) % 7 + 1),) * 2, soon or days)
    put(r"연말(?:연시)?(?:에는|에|까지|은|는)?", lambda m: plus(1, (today.replace(month=12, day=31) - today).days), today.month == 12 and not re.search(r"작년|지난|재작년|\d년|[썼왔았었였]", q))
    new = today.replace(year=today.year + 1, month=1, day=1)  # 12월에 말하는 새해 첫날은 지난 1월 1일이 아니다
    put(r"새해\s*전\s*날(?:에는|에|은|는)?", lambda m: (new - timedelta(days=1),) * 2, today.month == 12 and not re.search(r"작년|지난|\d년|[썼왔았었였]", q))
    put(r"(?:(?:내년|다가오는|오는)\s*)?(?:신정|새해\s*첫\s*날|(?<![가-힣])새해(?!\s*전))(?:에는|에|은|는)?|내년\s*첫\s*날(?:에는|에|은|는)?", lambda m: (new, new),
        today.month == 12 and (soon or (new - today).days <= 6) and not re.search(r"작년|지난|재작년|올해|금년|\d년|[썼왔았었였]|부터|까지", q))
    put(r"내일\s*모레|모레", lambda m: plus(2))
    put(r"글피", lambda m: plus(3))
    put(r"내일", lambda m: plus(1))
    put(r"앞으로(?:의)?(?:\s*며칠)?|향후|며칠\s*(?:동안|간)", lambda m: plus(1, 6), soon and not days)

    def day(m):
        for year in (today.year + 1,) if m[1] else (today.year, today.year + 1):
            try:
                d = today.replace(year=year, month=int(m[2]), day=int(m[3]))
            except ValueError:
                return None
            if today < d <= today + timedelta(days=30):
                return d, d
        return None
    put(r"(?:(내년)\s*|(?<!년)(?<!년 )(?<!\d))(\d{1,2})월\s*(\d{1,2})일", day, soon or "내년" in q)
    if not days:
        return None
    return max(min(days), today + timedelta(days=1)), max(days), q
