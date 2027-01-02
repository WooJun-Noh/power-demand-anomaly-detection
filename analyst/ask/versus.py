"""「이번 주말 전기 지난 주말보다 많이 써?」 「주말에 부산 작년보다 추워?」 — 앞날의 예측과 지난날의 실제 값을 비교한다.

한쪽은 아직 오지 않은 날(우리 모델의 예측), 다른 쪽은 지난날(잰 값)이다. 요일을 맞춰 같은 날수끼리만 비교한다.
전에는 예측만 말하고 「비교해 드리지는 못합니다」라고 했다(2026-12-30). 두 쪽 다 지난날이면 planner · talk가 답하므로 None.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import spots
from .analyses import workdays

THAN = r"\s*(?:에|때|의)?\s*(?:보다|대비|에?\s*비해서?|(?:이랑|랑|하고|과|와)?\s*(?:비교|차이)\S*|(?:이랑|랑|하고|과|와))"
OLD = rf"(?P<b>(?:지난|저번)\s*주말|(?:지난|저번)\s*주|이번\s*주(?!\s*말)|금주|작년(?:\s*(?:이맘때|같은\s*(?:때|날|주말)|오늘|주말))?|지난해|어제|오늘){THAN}"
NEW = r"(?P<a>(?:이번|오는|돌아오는)\s*주말|다음\s*주말|(?<![가-힣])(?<!지난 )(?<!저번 )주말|다음\s*주(?!\s*(?:말|[월화수목금토일]요일))|이번\s*주(?!\s*(?:말|[월화수목금토일]요일))|금주|내일|모레|글피|새해\s*(?:첫\s*날)?|신정)(?:에는|에|은|는|엔|의|이)?"
PAST = r"[썼왔았었였겼쳤렸웠했]"
ELSE = r"가격|SMP|smp|도매|요금|발전|원전|석탄|가스|태양광|미세|집값|주가|비중|오차|평소|평년|피크|최대|언제|몇\s*시|제일|가장|아침|저녁|새벽|(?<![가-힣])[낮밤](?=[에은\s])|출근|퇴근|\d"


def _spans(q, today):
    """(앞날의 날들, 같은 순서로 맞춘 지난 날들, 앞날의 이름, 지난날의 이름). 그런 질문이 아니면 None."""
    old = re.search(OLD, q)
    if not old:
        return None
    new = re.search(NEW, q[:old.start()] + " " * (old.end() - old.start()) + q[old.end():])
    if not new:
        return None
    a, b = (re.sub(r"\s+", "", x) for x in (new["a"], old["b"]))
    monday = today - timedelta(days=today.weekday())
    if a in ("이번주", "금주") and b in ("이번주", "금주"):
        return None
    if a.endswith("주말"):
        first = monday + timedelta(days=5 + 7 * a.startswith("다음"))
        days, name = [d for d in (first, first + timedelta(days=1)) if d >= today], "다음 주말" if a.startswith("다음") else "이번 주말"
    elif a == "다음주":
        days, name = [monday + timedelta(days=7 + n) for n in range(7)], "다음 주"
    elif a in ("이번주", "금주"):
        days, name = [monday + timedelta(days=n) for n in range(7)], "이번 주"
    elif a in ("내일", "모레", "글피"):
        days, name = [today + timedelta(days=1 + ["내일", "모레", "글피"].index(a))], a
    else:
        days, name = [date(today.year + 1, 1, 1)], "새해 첫날"
        if (days[0] - today).days > 6:
            return None
    if b in ("지난주말", "저번주말"):
        if len(days) == 1 and not a.endswith("주말"):
            return None
        shift = 7 * ((days[0] - monday).days // 7 + 1)
        then, was = [d - timedelta(days=shift) for d in days], "지난 주말"
    elif b in ("지난주", "저번주"):
        shift = 7 * ((days[0] - monday).days // 7 + 1)
        then, was = [d - timedelta(days=shift) for d in days], "지난주" if len(days) > 2 else "지난주 같은 요일"
    elif b in ("이번주", "금주"):
        if days[0] < monday + timedelta(days=7):
            return None
        then, was = [d - timedelta(days=7) for d in days], "이번 주"
    elif b in ("어제", "오늘"):
        if len(days) > 1:
            return None
        then, was = [today - timedelta(days=b == "어제")], b
    else:
        same = name == "새해 첫날"
        then = [d.replace(year=d.year - 1) if same else d - timedelta(days=364) for d in days]
        was = "1년 전 새해 첫날" if same else "1년 전 같은 주말" if a.endswith("주말") else "1년 전 같은 때"
    return days, then, name, was


def _name(days, other=()):
    """「1월 2~3일」. 두 기간의 해가 다르면 해도 적는다(새해 무렵에는 어느 해의 1월인지 헷갈린다). 하루면 날짜 그대로 두어 web.human이 「내일」로 바꾸게 한다."""
    a, b = days[0], days[-1]
    many = len({d.year for d in [*days, *other]}) > 1
    if a == b and not many:
        return f"{a}"
    text = f"{f'{a.year}년 ' if many else ''}{a.month}월 {a.day}일"
    return text if a == b else f"{text[:-1]}~{b.day}일" if (a.year, a.month) == (b.year, b.month) else f"{text}~{f'{b.year}년 ' if b.year != a.year else ''}{b.month}월 {b.day}일"


def _wa(word):
    return word + ("과" if (ord(word[-1]) - 0xAC00) % 28 else "와")


def _topic(word):
    return word + ("은" if (ord(word[-1]) - 0xAC00) % 28 else "는")


def _hours(data, today):
    """잰 수요에 예측을 이은 시각별 값과, 예측인 날마다의 시험 오차(%)."""
    real = data.demand.dropna()
    ahead = [data.fixed["예측"]] if len(data.fixed) else []
    ahead += [data.model[data.model.index >= pd.Timestamp(today)]] if len(data.model) else []
    ahead += [data.week["예측"]] if len(data.week) else []
    x = real
    for s in ahead:  # 앞의 것이 먼저다: 잰 값, 오늘 고친 예측, 자정 예측, 며칠 예측
        x = pd.concat([x, s[~s.index.isin(x.index)].dropna()])
    miss = data.week["오차율(%)"].groupby(data.week.index.normalize()).first() if len(data.week) else pd.Series(dtype=float)
    return x.sort_index(), real, miss


def power(q, data, today):
    if not re.search(r"전기|전력|수요(?!일)|사용량", q) or re.search(ELSE, q) or re.search(PAST, q) or not len(data.week):
        return None
    got = _spans(q, today)
    if not got or got[2] == "이번 주":  # 이번 주와 지난주는 지금까지의 실제 값끼리 비교한다(words._than_before)
        return None
    days, then, name, was = got
    x, real, miss = _hours(data, today)
    count = x.groupby(x.index.normalize()).count()
    full = lambda d: count.get(pd.Timestamp(d), 0) == 24  # noqa: E731
    both = [(d, o) for d, o in zip(days, then) if full(d) and full(o)]
    if not both:
        end = data.week.index[-1].date()
        return {"됨": False, "답": f"전력수요 예측은 {end}까지 나와 있어 {_topic(name)} 아직 비교하지 못합니다." if days[0] > end else f"{_name(then)}의 전력수요 자료가 빠져 있어 비교하지 못합니다.", "예시": ["내일 전기 얼마나 쓸까?"]}
    new, old = [d for d, _ in both], [o for _, o in both]
    pick = lambda ds: x[x.index.normalize().isin(pd.to_datetime(ds))]  # noqa: E731
    s1, s2 = pick(new), pick(old)
    a, b = float(s1.mean()), float(s2.mean())
    gap, err = (a / b - 1) * 100, float(miss.reindex(pd.to_datetime(new)).mean())
    r = lambda v: f"{round(v / 100) * 100:,.0f}MW"  # noqa: E731
    was_real = old[-1] < today
    if abs(gap) < .5:
        head = f"{name}에는 {_wa(was)} 비슷하게 전기를 쓸 것으로 예측합니다."
    else:
        head = f"{name}에는 {was}보다 전기를 평균 {abs(gap):.1f}% {'더' if gap > 0 else '덜'} 쓸 것으로 예측합니다."
    text = f"{head} 평균은 {_name(new, old)} 예측이 약 {r(a)}, {_name(old, new)} {'실제가 ' + f'{b:,.0f}MW' if was_real else '예측이 약 ' + r(b)}입니다."
    top, high = s1.idxmax(), s2.idxmax()
    text += f" 가장 많이 쓸 때는 {f'{top.month}월 {top.day}일 ' if len(new) > 1 else ''}{top.hour}시로 약 {r(s1.max())}이고, {was}에는 {f'{high.month}월 {high.day}일 ' if len(old) > 1 else ''}{high.hour}시에 {f'{s2.max():,.0f}MW가 가장 많았습니다' if was_real else f'약 {r(s2.max())}로 예상합니다'}."
    if .5 <= abs(gap) < err:
        text += f" 이 예측은 지난 자료로 시험했을 때 시간마다 평균 {err:.1f}% 빗나갔습니다. 차이가 그보다 작아 순서는 바뀔 수 있습니다."
    else:
        text += f" 이 예측은 지난 자료로 시험했을 때 시간마다 평균 {err:.1f}% 빗나갔습니다."
    if len(both) < len(days):
        text += f" 예측이 {new[-1].month}월 {new[-1].day}일까지만 나와 있어 {len(both)}일만, 같은 요일끼리 비교했습니다."
    on, off = (int(workdays(pd.to_datetime(ds)).sum()) for ds in (new, old))
    if on != off:
        rest = "평일과 쉬는 날을 비교한 것이라" if len(both) == 1 else f"쉬는 날이 {len(both) - on}일과 {len(both) - off}일로 달라"
        text += f" {rest} 그 차이가 함께 들어 있습니다. 쉬는 날에는 평일보다 전기를 적게 씁니다."
    line = lambda s: [round(float(v)) for v in s.groupby(s.index.hour).mean()]  # noqa: E731
    chart = {"꼴": "선", "제목": "하루 시간대별 평균 수요", "단위": "MW", "x": [f"{h}시" for h in range(24)],
             "값": [{"이름": f"{name} 예측", "점선": True, "y": line(s1)}, {"이름": was, "y": line(s2)}]}
    return {"됨": True, "답": text, "읽은 뜻": f"예측 {_name(new)}, {'실제' if was_real else '예측'} {_name(old)}", "메모": ["출처: 직접 만든 모델, 한국전력거래소"], "줄": [], "그래프": [chart],
            "예시": ["내일 전기 얼마나 쓸까?", "지난 주말 전기 얼마나 썼어?"]}


def _one_day(q, today):
    """「작년 12월 31일보다 오늘 더 추워?」 「오늘 작년보다 추워?」. (_spans와 같은 꼴, 두 때를 뺀 말). 아니면 None. 내일부터는 talk.outlook이 한 해 전 값까지 말한다."""
    m = re.search(r"(?:(?P<해>20\d\d)\s*년|작년|지난해)(?:\s*(?:의\s*)?(?:(?P<월>1[0-2]|[1-9])\s*월\s*(?P<일>[12]\d|3[01]|[1-9])\s*일|오늘|이날|같은\s*(?:날|때)|이맘때))?(?:이랑|랑|하고|과|와|보다|에?\s*비해서?|대비|은|는|이)?", q)
    if not m or m["해"] and not m["월"]:
        return None
    rest = f"{q[:m.start()]} {q[m.end():]}"
    now = re.search(rf"오늘(?:이랑|랑|하고|과|와|보다|은|는|이|의)?|(?<!\d){today.month}월\s*{today.day}일(?:에|은|이|이랑|보다)?", rest)
    if not now or not re.search(r"보다|비해|대비|이랑|랑|하고|과(?=\s)|와(?=\s)|비교", q):
        return None
    try:
        old = date(int(m["해"] or today.year - 1), int(m["월"] or today.month), int(m["일"] or today.day))
    except ValueError:
        return None
    if old >= today:
        return None
    rest = re.sub(r"(?:둘\s*)?중에?(?:서)?(?=\s)|어디(?:가|서)?|어느\s*(?:날|쪽|때|게|해)(?:이|가)?|언제(?:가)?|뭐가", " ", f"{rest[:now.start()]} {rest[now.end():]}")
    was = f"작년 {old.month}월 {old.day}일" if old.year == today.year - 1 else f"{old.year}년 {old.month}월 {old.day}일"
    return ([today], [old], "오늘", was), " ".join(rest.split())


def _than_day(q, today):
    """「크리스마스보다 새해가 더 추워?」 「12월 25일보다 내일 추워?」. 두 달 안의 지난 하루와 오늘부터 이레 안의 하루. (_one_day와 같은 꼴). 전에는 앞말을 버리고 내일만 답했다."""
    day = r"(?:(?P<{0}절>크리스마스|성탄절)|(?<!\d)(?P<{0}월>1[0-2]|[1-9])\s*월\s*(?P<{0}일>[12]\d|3[01]|[1-9])\s*일)"
    old = re.search(day.format("a") + r"(?:\s*(?:날|때))?\s*(?:보다|에?\s*비해서?|대비)", q)
    if not old or re.search(r"작년|지난해|재작년|20\d\d", q):
        return None
    rest = f"{q[:old.start()]} {q[old.end():]}"
    new = re.search(rf"(?:(?P<말>오늘|내일|모레)|(?P<새>새해(?:\s*첫\s*날)?|신정)|{day.format('b')})(?:에는|에|은|는|이|가)?(?=\s|$)", rest)
    if not new or new["b절"]:
        return None
    mon, d = (12, 25) if old["a절"] else (int(old["a월"]), int(old["a일"]))
    n = {"오늘": 0, "내일": 1, "모레": 2}.get(new["말"])
    near = next((x for i in range(8) if ((x := today + timedelta(days=i)).month, x.day) == ((1, 1) if new["새"] else (int(new["b월"] or 0), int(new["b일"] or 0)))), None) if n is None else today + timedelta(days=n)
    then = next((x for i in range(1, 62) if ((x := today - timedelta(days=i)).month, x.day) == (mon, d)), None)
    if near is None or then is None:
        return None
    return ([near], [then], new["말"] or ("새해 첫날" if new["새"] else f"{near.month}월 {near.day}일"), "크리스마스" if old["a절"] else f"{mon}월 {d}일"), " ".join(f"{rest[:new.start()]} {rest[new.end():]}".split())


FEEL = r"추[워운울]|춥|더[워운울]|덥|따뜻|따듯|쌀쌀|기온|온도|날씨"


def weather(q, data, today):
    """며칠의 예상 기온과 지난날의 기온. 하루짜리(「내일 오늘보다 추워?」)는 talk.outlook이 견줄 날의 값까지 말하므로 지난주와 비교할 때만 맡는다."""
    one = _one_day(q, today) or _than_day(q, today)
    whole, q = q, one[1] if one else q
    if not re.search(FEEL, q) or re.search(ELSE + r"|전기|전력|수요(?!일)|일교차|바람|습도|눈|(?<![가-힣])비(?!교|해)|옷", q) or re.search(PAST, q) or not len(data.outlook):
        return None
    got = one[0] if one else _spans(q, today)
    if not got:
        return None
    days, then, name, was = got
    if one:
        pass
    elif len(days) == 1 and was in ("어제", "오늘", "1년 전 같은 때") or name == "새해 첫날" or name == "다음 주" and was == "이번 주":
        return None
    said, rest = spots.find(q, spots.names(data))
    if len(said) > 1 or re.search(spots.WHERE, rest):
        return None
    words_ = re.sub(rf"{OLD}|{NEW}|(?:{FEEL})\S*|많이|더|덜|좀|훨씬|얼마나|또|우리나라|전국|\S*(?:해줘|알려줘|어때|비교\S*)", " ", rest)
    if re.search(r"[가-힣]{2,}", words_):
        return None
    old = spots.during(data, min(then), max(then)) if said else None
    if said:
        at = said[0][1]
        real = lambda t: t[t.index.isin(at, level=1)]["기온"].groupby(level=0).mean().dropna()  # noqa: E731
        near, past, ahead = real(data.spots), real(old), data.spots_ahead[at].mean(axis=1)
        place = spots.label(*said[0])
    else:
        near = past = data.weather["기온"].dropna()
        ahead, place = data.outlook["기온"], "전국"
    past = pd.concat([past, near[~near.index.isin(past.index)]])
    ahead = ahead[(ahead.index >= pd.Timestamp(today)) & ~ahead.index.isin(near.index)]
    line = pd.concat([near, ahead])
    both = [(d, o) for d, o in zip(days, then) if pd.Timestamp(d) in line.index and pd.Timestamp(o) in past.index]
    if not both and days[0] > ahead.index[-1].date():
        return {"됨": False, "답": f"기온 예상은 {ahead.index[-1].date()}까지 나와 있어 {_topic(name)} 아직 비교하지 못합니다.", "예시": ["이번 주말 지난 주말보다 추워?"]}
    if not both or both[-1][0] < today:
        return None
    new, old_ = [d for d, _ in both], [o for _, o in both]
    x, y = line[pd.to_datetime(new)], past[pd.to_datetime(old_)]
    gap = round(float(x.mean()), 1) - round(float(y.mean()), 1)
    hot = bool(re.search(r"더[워운울]|덥", q))
    word = ("따뜻할" if not hot else "더울") if gap > 0 else "추울" if not hot else "선선할"
    head = f"{_topic(name)}{f' {said[0][0]}이' if said and (ord(said[0][0][-1]) - 0xAC00) % 28 else f' {said[0][0]}가' if said else ''} "
    head += f"{_wa(was)} 기온이 비슷할 것으로 예상합니다." if abs(gap) < .5 else f"{was}보다 {'평균 ' if len(both) > 1 else ''}{abs(gap):.1f}°C {word} 것으로 예상합니다."
    text = f"{head} {place} 평균기온은 {_name(new, old_)} {x.mean():.1f}°C쯤, {_name(old_, new)} {y.mean():.1f}°C입니다."
    if new[0] < today:
        text += f" 이번 주는 {max(d for d in new if d < today)}까지의 잰 값에 그 뒤의 예상을 이었습니다."
    if len(new) == 2:
        text += " 날마다 보면 " + ", ".join(f"{d.month}월 {d.day}일 {v:.1f}°C" for d, v in zip(new, x)) + "로 예상합니다."
    if len(both) < len(days):
        text += f" 값이 있는 {len(both)}일만 같은 요일끼리 비교했습니다."
    text += " 먼 날일수록 잘 맞지 않습니다." if len(new) > 1 else ""
    chart = {"꼴": "선", "제목": f"{place} 하루 평균기온", "단위": "°C", "x": [f"{'월화수목금토일'[d.weekday()]}요일" for d in new],
             "값": [{"이름": name, "점선": True, "y": [round(float(v), 1) for v in x]}, {"이름": was, "y": [round(float(v), 1) for v in y]}]}
    return {"됨": True, "답": text, "읽은 뜻": f"기온 예상 {_name(new)}, 실제 {_name(old_)}", "메모": ["출처: 유럽중기예보센터 예보(ECMWF, CC BY 4.0, AI 날씨 모델 AIFS 포함)와 미국 해양대기청 예보(GFS · GEFS)를 섞고 기상청 관측에 맞춰 고친 값, 기상청 종관기상관측(ASOS)"],
            "줄": [], "그래프": [chart] if len(new) > 2 else [], "예시": ["이번 주말 추워?", "지난 주말 작년보다 추웠어?"]}


def reply(question, data, today):
    q = " ".join(question.split())
    return power(q, data, today) or weather(q, data, today)
