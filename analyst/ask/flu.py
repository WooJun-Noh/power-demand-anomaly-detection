"""「독감 요즘 유행이야?」 「아이들 독감 얼마나 걸려?」 「감기 환자 늘었어?」 「코로나 다시 유행해?」에 답한다.

숫자는 facts/flu.py가 질병관리청 감염병포털에서 받아 낸 ask/flu.json에서만 가져온다. 물을 때 받는다(live.Missing). 한 주가 지나고 목요일에 그 주의 값이 나온다.
독감은 동네 의원에 온 환자 1,000명 가운데 독감이 의심되는 사람의 수(2014년 가을부터)이고, 감기와 코로나19, RSV, 마이코플라즈마는 병원에 입원한 사람의 수뿐이다.
걸렸는지, 병원에 가야 하는지, 앞으로 늘지는 말하지 않는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import date, timedelta

from .births import WAIT
from .facts import asked
from .money import _bar, _no, _table

SHEET = "ask/flu.json"
CREDIT = "질병관리청 감염병포털 표본감시 통계"
ASKS = ["독감 요즘 유행이야?", "독감은 몇 살이 가장 많이 걸려?", "요즘 감기 환자 늘었어?"]
CUT = {2026: 12.9}  # 그해 가을에 시작하는 절기의 유행기준. 질병관리청이 가을마다 새로 정한다(2026-09-11 보도자료)
WARNED = {2026: "2026년 9월 11일"}  # 유행주의보를 낸 날
FLU = r"독감|인플루엔자|(?<![가-힣])플루(?![가-힣])"
OTHERS = {"코로나19": r"코로나(?:\s*19|바이러스)?(?!\s*(?:전|이전|때|이후|시절|시기|사태|팬데믹|뒤|직전|직후))", "RSV": r"(?i:RSV)|호흡기\s*세포\s*융합", "마이코플라즈마": r"마이코\s*플라[즈스]마", "감기": r"감기|고뿔|호흡기\s*(?:질환|감염|바이러스|환자)"}
SPREAD = r"유행|돌[아고]|도[는나냐]|많|늘|줄|심[해하한했]|환자|확진|걸[려리린렸]|입원|얼마나|몇\s*명|요즘|요새|지금|최근|이번\s*(?:주|달|겨울)|어때|현황|퍼[지져졌]|끝|언제|작년|지난|올[겨해]|정점|독하|조심|괜찮"
NOT = r"약국|타미플루|수액|약\s*(?:값|이름|먹)|증상|차이|치료|검사|키트|며칠\s*(?:쉬|격리|동안\s*아)|격리|학교\s*안|보험|진단서|나을|낫는|주가|관련주|매출|집값|전세|월세|수요|전기|병원(?:은|이)?\s*(?:어디|추천|지금)|소아과|이비인후과|내과|문\s*(?:연|여는|열)|(?:코로나|독감)\s*(?:전|이전|때)보다"
KIDS = ((r"초등", "7-12세"), (r"중\s*(?:학생|고등)|고등|고딩|중딩|청소년|수험생", "13-18세"), (r"유치원|어린이집|유아|아기|영유아|갓난|신생아|돌쟁이", "1-6세"), (r"아이|애들?(?![가-힣])|어린이|우리\s*(?:애|딸|아들)|소아", "7-12세"),
        (r"노인|어르신|할머니|할아버지|부모님|고령|65세", "65세 이상"), (r"직장인|청년|20대|30대|40대|젊은", "19-49세"), (r"50대|60대|중년|중장년", "50-64세"))
NOTE = "동네 의원 가운데 정해 둔 곳이 알린 수라, 모든 환자를 센 것은 아닙니다. "
BEDS = "정해 둔 병원에 입원한 사람만 센 수라, 집에서 앓은 사람은 들어 있지 않습니다. "
DOCTOR = "열이 나거나 숨이 차면 병원에 가시고, 궁금한 것은 질병관리청 1339에 물어보세요. "


def span(d, year=False):
    """그 주(일요일부터 토요일)를 「12월 20~26일」로."""
    a = date.fromisoformat(d)
    b = a + timedelta(days=6)
    end = f"{b.day}일" if a.month == b.month else f"{f'{b.year}년 ' if year and a.year != b.year else ''}{b.month}월 {b.day}일"
    return f"{f'{a.year}년 ' if year else ''}{a.month}월 {a.day}{'~' if a.month == b.month else '일~'}{end}"


def autumn(d):
    """그 주가 든 절기가 시작한 해. 절기는 36주(9월 초)에 시작한다."""
    a = date.fromisoformat(d)
    first = date(a.year, 1, 1)
    first -= timedelta(days=(first.weekday() + 1) % 7)
    return a.year if a >= first + timedelta(weeks=35) else a.year - 1


def winter(y):
    return f"{y}년 가을부터 {y + 1}년 여름까지"


def back(s, d, weeks=52):
    """그만큼 앞선 주의 값. 없으면 None."""
    return s.get((date.fromisoformat(d) - timedelta(weeks=weeks)).isoformat())


def against(a, b, unit="명"):
    """「한 해 전(39.1명)보다 5.4% 많습니다」의 뒤쪽. a가 지금, b가 그때."""
    far = (a / b - 1) * 100
    show = f"{b:,}{unit}"
    if abs(far) < 2:
        return f"({show})과 거의 같습니다"
    return f"({show})의 {a / b:.1f}배입니다" if far >= 100 else f"({show})보다 {abs(far):.0f}% {'많' if far > 0 else '적'}습니다"


def out(text, read, lines=(), charts=()):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def curve(title, unit, s, n=104):
    days = list(s)[-n:]
    return {"꼴": "선", "제목": title, "단위": unit, "x": days, "값": [{"이름": title, "y": [s[t] for t in days]}]}


def level(v, cut):
    """유행기준과 견준 말."""
    return "크게 유행하고 있습니다" if v >= cut * 3 else "유행하고 있습니다" if v >= cut else "아직 유행이라고 할 만큼은 아닙니다"


def early(d):
    """「12월 초」."""
    a = date.fromisoformat(d) + timedelta(days=3)  # 그 주의 한가운데
    return f"{a.month}월 {'초' if a.day <= 10 else '중순' if a.day <= 20 else '말'}"


def now_(d, front, year=False, worry=""):
    """지금 얼마나 도는지. year면 한 해 전과 견준 말부터."""
    s, t = d["주"], list(d["주"])[-1]
    v, y, cut = s[t], autumn(t), CUT.get(autumn(t))
    mine = {k: x for k, x in s.items() if autumn(k) == y}
    top = max(mine, key=mine.get)
    less = f"{early(top)}보다 줄었{'지만 아직' if cut and v >= cut else '고'} " if v < mine[top] * .85 else ""
    text = f"독감은 {less}{level(v, cut)}. " if cut else ""
    text += f"{span(t)}에 동네 의원을 찾은 환자 1,000명 가운데 {v:g}명은 독감이 의심됐습니다. "
    text += f"이번 겨울의 유행기준({cut}명)의 {v / cut:.1f}배입니다. " if cut and v >= cut else f"유행기준은 {cut}명입니다. " if cut else ""
    week = back(s, t, 1)
    text += f"한 주 전{against(v, week)}. " if week else ""
    if top != t:
        text += f"이번 겨울에 가장 많았던 주는 {span(top)}({mine[top]:g}명)입니다. "
    elif len(mine) > 3:
        text += "이번 겨울 들어 가장 많습니다. "
    text += f"한 해 전 같은 때{against(v, b)}. " if (b := back(s, t)) else ""
    ages = [(k, x[t]) for k, x in d["나이"].items() if t in x]
    if ages:
        hi, lo = max(ages, key=lambda r: r[1]), min(ages, key=lambda r: r[1])
        text += f"나이로는 {hi[0].replace('-', '~')}({hi[1]:g}명)에서 가장 많고 {lo[0].replace('-', '~')}({lo[1]:g}명)에서 가장 적습니다. "
    text += f"질병관리청은 {WARNED[y]}에 유행주의보를 냈습니다. " if y in WARNED else ""
    rows = [(span(k, True), f"{s[k]:g}명") for k in list(s)[-20:][::-1]]
    if year and b:
        text = f"지금 독감은 한 해 전 같은 때{against(v, b)}. " + text.replace(f"한 해 전 같은 때{against(v, b)}. ", "")
    return out(front + text + NOTE + worry, f"독감이 의심되는 환자, {span(t, True)}", _table(["주", "1,000명 가운데"], rows), [curve("독감이 의심되는 환자, 외래 환자 1,000명에", "명", s)])


def by_age(d, age, front, worry=""):
    t = list(d["주"])[-1]
    rows = [(k.replace("-", "~"), x[t]) for k, x in d["나이"].items() if t in x]
    if not rows:
        return None
    best = max(rows, key=lambda r: r[1])
    rest = sorted((r for r in rows if r != best), key=lambda r: -r[1])
    if age:
        x, k = d["나이"][age], age.replace("-", "~")
        text = f"{span(t)}에 동네 의원을 찾은 {k} 환자 1,000명 가운데 {x[t]:g}명은 독감이 의심됐습니다. 모든 나이를 합치면 {d['주'][t]:g}명입니다. "
        text += f"한 주 전{against(x[t], w)}. " if (w := back(x, t, 1)) else ""
        text += f"한 해 전 같은 때{against(x[t], b)}. " if (b := back(x, t)) else ""
        text += "나이로 나누면 가장 많습니다. " if best[0] == k else f"나이로 나누면 {best[0]}({best[1]:g}명)가 가장 많습니다. "
    else:
        text = f"독감이 의심되는 환자는 {best[0]}에서 가장 많습니다. {span(t)}에 동네 의원을 찾은 {best[0]} 환자 1,000명 가운데 {best[1]:g}명이었습니다. 그다음은 {', '.join(f'{k}({v:g}명)' for k, v in rest[:3])}이고, 가장 적은 나이는 {rest[-1][0]}({rest[-1][1]:g}명)입니다. "
    return out(front + text + NOTE + worry, f"나이마다의 독감, {span(t, True)}", _table(["나이", "1,000명 가운데"], [(k, f"{v:g}명") for k, v in rows]), [_bar("독감이 의심되는 환자, 외래 환자 1,000명에", "명", rows)])


def history(d):
    """절기마다 {해: (가장 많았던 주, 값, 10명 아래로 내려가 여름까지 다시 오르지 않은 첫 주)}. 코로나19로 독감이 거의 없던 두 절기는 가장 많은 때가 뜻이 없어 뺀다."""
    got, last = {}, autumn(list(d["주"])[-1])
    for y in range(autumn(next(iter(d["주"]))), last):
        s = {k: v for k, v in d["주"].items() if autumn(k) == y}
        top = max(s, key=s.get)
        if s[top] < 10:
            continue
        end = max(k for k in s if s[k] >= 10)  # 겨울에 한 번 줄었다가 봄에 다시 도는 해가 많다
        low = next((k for k in s if k > end), None)
        got[y] = (top, s[top], low)
    return got


def ending(d, front):
    """「독감 언제 끝나?」. 앞날은 말하지 않고 지난 겨울들이 어땠는지로 답한다."""
    past = [low for *_, low in history(d).values()]
    lows = sorted((low for low in past if low and int(low[5:7]) < 7), key=lambda x: x[5:])
    s, t = d["주"], list(d["주"])[-1]
    text = f"언제 끝날지는 예상하지 않아 지난 겨울들로 답합니다. 독감은 지난 겨울 {len(past)}번 가운데 {len(lows)}번은 {early(lows[0])}에서 {early(lows[-1])} 사이에 잦아들었고, {len(past) - len(lows)}번은 여름까지 이어졌습니다. "
    late = sum(low[5:] >= "04-20" for low in lows)
    text += f"4월 말이나 그 뒤에야 잦아든 것이 {late}번입니다. " if late > 1 else ""
    text += "의원을 찾은 환자 1,000명 가운데 독감이 의심되는 사람이 10명 아래로 내려가 여름까지 다시 오르지 않은 때로 셌습니다. 겨울에 한 번 줄었다가 봄에 다시 도는 해가 많습니다. 코로나19로 독감이 거의 없던 두 겨울은 뺐습니다. "
    text += f"지금은 {s[t]:g}명입니다({span(t)}). "
    return out(front + text, "지난 겨울마다 독감이 잦아든 때", _table(["겨울", "가장 많았던 주", "1,000명 가운데", "잦아든 때"], [(f"{y}~{y + 1}년", span(a), f"{v:g}명", f"{date.fromisoformat(low).month}월 {date.fromisoformat(low).day}일쯤" if low else "여름까지 이어짐") for y, (a, v, low) in reversed(history(d).items())]), [curve("독감이 의심되는 환자, 외래 환자 1,000명에", "명", s)])


def worst(d, front, y=None):
    """가장 심했던 때. y가 있으면 그해 가을에 시작한 겨울만."""
    s = d["주"]
    some = {k: v for k, v in s.items() if y is None or autumn(k) == y}
    if not some:
        first = autumn(next(iter(s)))
        return _no(f"독감 자료는 {first}년 가을부터 있습니다.") | {"예시": ASKS}
    top = max(some, key=some.get)
    all_ = sorted((v for _, v, _ in history(d).values()), reverse=True)
    where = f"{y}년에서 {y + 1}년으로 넘어가는 겨울에 " if y is not None else f"{next(iter(s))[:4]}년 가을부터 "
    text = f"{where}독감이 가장 심했던 주는 {span(top, True)}입니다. 그 주에 동네 의원을 찾은 환자 1,000명 가운데 {some[top]:g}명은 독감이 의심됐습니다. "
    t = list(s)[-1]
    if y is not None and some[top] in all_:
        n = all_.index(some[top]) + 1
        text += f"가장 심했던 주끼리 비교하면 {next(iter(s))[:4]}년부터의 겨울 {len(all_)}번 가운데 {'가장' if n == 1 else f'{n}번째로'} 심했습니다(코로나19로 독감이 거의 없던 두 겨울은 뺐습니다). "
    text += f"지금은 {s[t]:g}명입니다({span(t)}). " if top != t else ""
    rows = [(f"{k}~{k + 1}년", span(a), f"{v:g}명") for k, (a, v, _) in reversed(history(d).items())]
    return out(front + text + NOTE, f"{where}독감이 가장 심했던 때", _table(["겨울", "가장 많았던 주", "1,000명 가운데"], rows), [curve("독감이 의심되는 환자, 외래 환자 1,000명에", "명", some, 700)])


def beds(d, kind, front, worry=""):
    s = d["입원"][kind]
    t = list(s)[-1]
    v = s[t]
    name = {"RSV": "RSV(호흡기세포융합바이러스)"}.get(kind, kind) + ("으로" if kind == "독감" else "로")
    week, month = back(s, t, 1), back(s, t, 4)
    text = f"{name} 입원한 사람은 한 달 전{'보다 늘었' if v > month * 1.15 else '보다 줄었' if v < month * .85 else '과 비슷'}{'습' if abs(v / month - 1) > .15 else '합'}니다. " if month else ""
    text += f"{span(t)}에 {v:,}명이 입원했습니다. "
    text += f"한 달 전{against(v, month)}. " if month else ""
    text += f"한 주 전{against(v, week)}. " if week and abs(v / week - 1) >= .1 else ""
    text += f"한 해 전 같은 때{against(v, b)}. " if (b := back(s, t)) else ""
    text += "RSV와 리노바이러스 등 일곱 가지를 더한 수입니다. " if kind == "감기" else ""
    w = list(d["주"])[-1]
    text += f"독감은 그보다 {'널리' if CUT.get(autumn(w)) and d['주'][w] >= CUT[autumn(w)] else '덜'} 돌아, 의원을 찾은 환자 1,000명 가운데 {d['주'][w]:g}명은 독감이 의심됩니다. " if kind == "감기" else ""
    rows = [(k, x[t]) for k, x in d["입원"].items() if t in x]
    return out(front + text + BEDS + worry, f"{name} 입원한 사람, {span(t, True)}", _table(["까닭", "입원한 사람"], [(k, f"{x:,}명") for k, x in sorted(rows, key=lambda r: -r[1])]), [curve(f"{name} 입원한 사람", "명", s)])


def reply(q, data, today):
    if data.live is None or re.search(NOT, q):
        return None
    flu = bool(re.search(FLU, q))
    kind = None if flu else next((k for k, p in OTHERS.items() if re.search(p, q)), None)
    if not flu and not kind:
        return None
    shot = re.search(r"예방\s*접종|백신|주사|접종", q)
    if not re.search(SPREAD, q) and not shot and len(re.sub(rf"{FLU}|[은는이가도?.!\s]", "", q)) > 2:
        return None
    if kind and re.search(r"미국|일본|중국|세계|해외", q) or re.search(r"(?:미국|일본|중국|해외)\s*\S*(?:독감|인플)", q):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    front = ""
    if shot:
        front = "예방접종을 맞아야 하는지는 이 자료로 알 수 없어 얼마나 유행하는지로 답합니다. "
    elif data.town is not None and (got := asked(data.town, re.sub(rf"{FLU}|코로나|감기", " ", q))) and any(g[1] != "나라" for g in got):
        front = f"{got[0][0]}만의 값은 지역을 비교하라고 낸 것이 아니어서 쓰지 않고 전국으로 답합니다. "
    worry = DOCTOR if re.search(r"괜찮|보내도|가야|조심|위험|열\s*(?:이\s*)?나|아파|아픈|걸렸", q) else ""
    if kind or re.search(r"입원", q) and not re.search(r"20\d\d|언제|역대", q):
        return beds(d, kind or "독감", front, worry)
    last = autumn(list(d["주"])[-1])
    if re.search(r"언제(?:쯤|까지)?\s*(?:쯤\s*)?(?:끝|잠잠|가라앉|수그러|줄|사라|지나)|끝나|끝날|언제까지", q):
        return ending(d, front)
    m = re.search(r"(20[12]\d)\s*년", q)
    y = int(m[1]) if m else None
    if re.search(r"역대|(?:(?:제일|가장|젤|최고로)\s*(?:많|심|유행|독)\S*\s*(?:해|때|적|날|달|주|언제)|언제(?:가)?\s*(?:제일|가장|젤))|정점|몇\s*월", q) or y:
        return worst(d, front, y if y and y <= last else last if re.search(r"이번|올\s*겨울|올해", q) else last - 1 if re.search(r"작년|지난해|지난\s*겨울", q) else None)
    if re.search(r"(?:작년|지난)\s*겨울|작년|지난해", q) and not re.search(r"보다|비해|대비|비교", q):
        return worst(d, front, last - 1)
    age = next((a for p, a in KIDS if re.search(p, q)), None)
    if age or re.search(r"몇\s*살|나이|연령|누가|세대|어른", q):
        return by_age(d, age, front, worry) or now_(d, front, worry=worry)
    return now_(d, front, bool(re.search(r"(?:작년|지난해|(?:일|한|1)\s*년\s*전|지난\s*겨울)[^?]*(?:보다|비해|대비|비교)", q)), worry)


def card(d):
    """첫 화면 「동네/병원과 안전」의 카드 둘. 값은 질문의 답과 같은 표에서 온다."""
    s, t = d["주"], list(d["주"])[-1]
    cut, mine = CUT.get(autumn(t)), {k: x for k, x in s.items() if autumn(k) == autumn(t)}
    top = max(mine, key=mine.get)
    bed = lambda x: [list(x.values())[-1], back(x, list(x)[-1], 4), back(x, list(x)[-1])]  # noqa: E731
    return {"때": span(t), "값": s[t], "결론": level(s[t], cut) if cut else "", "기준": cut, "주 전": back(s, t, 1), "해 전": back(s, t), "많은 주": [span(top), mine[top]] if top != t else None,
            "나이": [[k.replace("-", "~"), x[t], back(x, t)] for k, x in d["나이"].items() if t in x], "입원 때": span(list(d["입원"]["독감"])[-1]), "입원": [[k, *bed(x)] for k, x in d["입원"].items()]}


def lines(d):
    """첫 화면의 그래프. 지난 절기와 이번 절기를 같은 주끼리 겹친다."""
    s, y = d["주"], autumn(list(d["주"])[-1])
    at = {k: [v for w, v in s.items() if autumn(w) == k] for k in (y - 1, y)}
    days = [w for w in s if autumn(w) == y - 1]
    label = lambda w: (lambda x: f"{x.month}월 {x.day}일")(date.fromisoformat(w) + timedelta(weeks=52))  # noqa: E731
    return {"주": [label(w) for w in days], "이름": [f"{k}~{k + 1}년" for k in at], "값": [(v + [None] * len(days))[:len(days)] for v in at.values()]}
