"""「내일 바람 세?」 「주말에 서울 습해?」 「내일 체감온도는?」 — 바람과 습도, 체감온도. 오늘부터 엿새 뒤까지의 예상과 지난 두 주의 실제.

값은 part4_forecast/wind_damp.py가 자정 뒤에 내고 아침에 실제 값을 더하는 ask/wind.json의 것이고, 물을 때 받는다(live.Missing).
"""

import re
from datetime import date, timedelta

from . import hours, old_air, sky, spots, wind_hours, words
from .spots import short, un

SHEET = "ask/wind.json"
ASK = {"체감": r"체감\s*(?:온도|기온)|체감(?=\s*(?:은|으로|몇|얼마|\?|$))|불쾌\s*지수", "바람": r"(?<![가-힣])(?:강|칼|찬|비)?바람|풍속|강풍|돌풍", "습도": r"습도|(?<![가-힣])(?:안\s*)?습[해하한할했]\S*|건조(?!기|대)\S*|눅눅\S*|꿉꿉\S*"}
OTHER = (r"풍력|전력|전기|발전|수요(?!일)|요금|미세|먼지|황사|공기|오존|제습|가습|세탁|집값|아파트|전세|월세|주가|주식|물가|경기\s*(?:는|가)|바람\s*(?:쐬|쐴|쐐|직|맞|피|둥)|바람(?:대로|잡|막이|개비|인형|떡)|"
         r"태풍|파도|인구|충전|붐비|한산|때문|이유|왜|관계|상관")
FAR_PAST = r"작년|지난해|재작년|지난\s*달|지난달|이번\s*달|올해|해마다|\d{4}\s*년|평년|예년|역대|보통|평소|(?:가장|제일)\s*.{0,8}달(?=\s|$|[은이?])|몇\s*월|(?:봄|여름|가을|겨울)(?=\s|에|의|$)|\d+\s*월(?!\s*\d)|바람이?\s*(?:제일|가장)\s*센\s*달"
LAST = r"그저께|그제|어제|지난\s*주말|지난\s*주|최근|요즘"
FILL = r"정도|얼마나|얼마|몇\s*(?:도|%|퍼센트|미터|m/s|m)\S*|많이|심하\S*|심할\S*|심해\S*|세\S*|센|셀\S*|셌\S*|강하\S*|강할\S*|강해\S*|약\S*|불\S*|부나\S*|부는\S*|부니\S*|부냐\S*|높\S*|낮\S*|어때\S*|어떨\S*|어떻\S*|어땠\S*|날씨|기온|온도|예보|예상|알려\S*|궁금\S*|좀|너무|엄청|꽤|혹시|밖에|하루|종일|전국\S*|우리나라\S*|지금|현재|오늘|이따\S*|될까\S*|돼\S*|일까\S*|이야|야|인가\S*|있\S*|없\S*|춥\S*|추[워운울웠]\S*|덥\S*|더[워운울웠]\S*|아침\S*|오전\S*|오후\S*|저녁\S*|밤\S*|새벽\S*|낮\S*|최저|최고|날|언제|며칠|요일|출근\S*|퇴근\S*|등교\S*|하교\S*|때|길\S*|안|더|덜|가장|제일|순위"
CREDIT = "출처: 기상청 종관기상관측(ASOS), 미국 해양대기청 예보(GFS · GEFS)와 유럽중기예보센터 예보(ECMWF, CC BY 4.0, AI 날씨 모델 AIFS 포함)를 섞고 기상청 관측에 맞춰 고친 값"
ASKS = ["내일 바람 세?", "내일 서울 습해?", "내일 체감온도는?"]
FAR = "바람과 습도, 체감온도는 2024년부터 엿새 뒤까지 답할 수 있습니다. 「작년 1월 서울 바람」이나 「내일 바람 세?」처럼 때를 넣어 물어보세요."
MAX = 7  # 한 번에 말할 곳의 수


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def strong(v):
    """기상청이 예보에서 쓰는 말. 4 · 9 · 14m/s에서 나뉜다."""
    return "약합니다" if v < 4 else "약간 강합니다" if v < 9 else "강합니다" if v < 14 else "매우 강합니다"


def damp(v):
    return "건조한 편" if v < 50 else "습한 편" if v >= 75 else "보통"


def _key(kind, q, month):
    if kind == "체감":
        return "최저 체감" if month in (10, 11, 12, 1, 2, 3, 4) else "최고 체감"
    return "최대 바람" if kind == "바람" else "최저 습도" if re.search(r"건조|최저", q) and re.search(rf"{spots.WHERE}|최저", q) else "습도"


DO = {"최대 바람": ("바람이", "약", "셀", "셌던"), "습도": ("습도가", "낮", "높을", "높았던"), "최저 습도": ("습도가", "낮", "높을", "높았던"), "최저 체감": ("체감온도가", "낮", "높을", "높았던"), "최고 체감": ("체감온도가", "낮", "높을", "높았던")}
UNIT = {"최대 바람": "m/s", "습도": "%", "최저 습도": "%", "최저 체감": "°C", "최고 체감": "°C"}
NAME = {"최대 바람": "가장 센 바람", "습도": "평균 습도", "최저 습도": "가장 낮은 습도", "최저 체감": "가장 낮은 체감온도", "최고 체감": "가장 높은 체감온도"}


def eun(w):
    return w + ("은" if (ord(w[-1]) - 0xAC00) % 28 else "는")


def ro(w, tail):
    """「대관령(…)으로」 「제주(…)로」. 받침은 괄호 앞의 이름을 본다."""
    return w + tail + ("로" if (ord(w[-1]) - 0xAC00) % 28 in (0, 8) else "으로")


def most(key, low, past):
    """「바람이 가장 셀」 「체감온도가 가장 낮았던」"""
    what, small, big, was = DO[key]
    return f"{what} 가장 " + ({"약": "약했던", "낮": "낮았던"}[small] if low and past else {"약": "약할", "낮": "낮을"}[small] if low else was if past else big)


def fmt(key, v):
    return f"{v:.0f}%" if UNIT[key] == "%" else f"{v:.1f}{UNIT[key]}"


def when_of(q, today, first, last):
    """(첫날, 마지막 날, 지난 일인지, 때를 뺀 질문). 자료 밖이면 None."""
    if m := re.search(LAST, q):
        back = {"어제": (1, 1), "그제": (2, 2), "그저께": (2, 2)}.get(m[0])
        if back:
            return today - timedelta(days=back[0]), today - timedelta(days=back[1]), True, q.replace(m[0], " ", 1)
        monday = today - timedelta(days=today.weekday())
        if "말" in m[0]:
            return monday - timedelta(days=2), monday - timedelta(days=1), True, q.replace(m[0], " ", 1)
        a, b = (monday - timedelta(days=7), monday - timedelta(days=1)) if "주" in m[0] else (today - timedelta(days=7), today - timedelta(days=1))
        return a, b, True, q.replace(m[0], " ", 1)
    if (m := re.search(r"(\d{1,2})월\s*(\d{1,2})일", q)) and (re.search(r"[었았였했웠]", q) or not sky.days(q, today)):
        try:
            d = date(today.year, int(m[1]), int(m[2]))
        except ValueError:
            return None
        d = d if d <= today else d.replace(year=d.year - 1)
        return d, d, True, q.replace(m[0], " ", 1)
    got = sky.days(q, today)
    return (*got[:2], False, got[2]) if got else None


def _values(d, side, key, days, at):
    """그날들의 {날: {지점: 값}}. 빈 값은 뺀다."""
    index = {x: i for i, x in enumerate(d["날" if side == "예상" else "지난 날"])}
    rows = (d.get(side) or {}).get(key) or []
    return {x: got for x in days if x in index and index[x] < len(rows) and (got := {s: rows[index[x]][i] for s, i in at.items() if rows[index[x]][i] is not None})}


def _mean(got, stations):
    v = [got[s] for s in stations if s in got]
    return sum(v) / len(v) if v else None


def _note(key, v, past):
    """값 하나에 붙일 말."""
    if key == "최대 바람":
        return f"기상청이 쓰는 말로 바람이 {strong(v)}."
    if key == "습도":
        return f"습도는 {damp(v)}입니다."
    if key == "최고 체감" and v >= 33:
        return "폭염주의보의 기준인 33°C 이상입니다." if v < 35 else "폭염경보의 기준인 35°C 이상입니다."
    return ""


def _memo(d, key, i, past, said=False):
    how = {"최대 바람": "바람은 매시 정각에 잰 10분 평균 가운데 가장 센 것입니다. 순간적으로는 이보다 훨씬 세게 불 수 있습니다. 강풍 특보는 순간풍속도 함께 보므로 기상청 발표를 확인하세요.",
           "습도": "습도는 하루 스물네 시간의 평균입니다. 보통 새벽에 높고 낮에 낮습니다. 50% 아래를 건조한 편, 75% 이상을 습한 편이라고 불렀습니다(이 프로그램이 정한 선).",
           "최저 습도": "하루 가운데 습도가 가장 낮은 때의 값입니다. 건조 특보는 며칠의 습도를 함께 보는 실효습도로 정하므로 이 값과 다릅니다.",
           "최저 체감": "체감온도는 기온과 바람으로 기상청 식에 따라 셈했습니다. 10월부터 4월까지는 하루 가운데 가장 낮은 때의 값입니다.",
           "최고 체감": "체감온도는 기온과 습도로 기상청 식에 따라 셈했습니다. 5월부터 9월까지는 하루 가운데 가장 높은 때의 값입니다."}[key]
    unit = "%포인트" if UNIT[key] == "%" else UNIT[key]
    miss = "" if past else f"{d['만든 날']}부터의 예상이고, 날마다 밤 9시쯤 새로 만듭니다. 2024년부터 2026년까지로 시험하면 {'이렇게 먼 날은' if i > 3 else '이만큼 앞의 날은'} 평균 {d['빗나감'][key][i]}{unit} 빗나갔" + ("습니다." if said else f"고, 열에 아홉은 {d['폭'][key][i]}{unit} 안에 들었습니다.")
    return [x for x in ("출처: 기상청 종관기상관측(ASOS)" if past else CREDIT, how, miss) if x]


def reply(question, data, today):
    q = re.sub(r"바람\s*(?:때문에|탓에)", "바람", words.spell(question))
    kind = next((k for k, pat in ASK.items() if re.search(pat, q)), None)
    if not kind or data.live is None or re.search(OTHER, q):
        return None
    windy = kind == "바람" and re.search(r"추[워운울웠]|춥|덥|더[워운울웠]", q)
    kind = "체감" if windy else kind  # 「내일 바람 불고 추워?」는 둘을 합친 체감온도로 답하고 바람도 말한다
    if kind != "체감" and re.search(r"(?<![가-힣])(?:비|눈)(?:가|이|는|랑|나)?\s*(?:와|오|올|온|왔)|우산|빨래", q):  # 비를 함께 물으면 비부터 답한다
        return None
    if re.search(FAR_PAST, q):
        return old_air.reply(q, kind, data, today) or _no(FAR)
    d = data.live.get(SHEET)
    if not d or not d.get("날"):
        return _no("바람과 습도 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    window = sky._window(q)
    clock = window[2] if window else re.search(hours.OCLOCK, q)
    got = when_of(f"{q[:clock.start()]} {q[clock.end():]}" if clock else q, today, d["날"][0], d["날"][-1])  # 시각의 숫자를 날짜로 읽지 않게 뺀다
    if not got:
        return old_air.reply(q, kind, data, today) or _no(FAR)
    a, b, past, rest = got
    if not past and a == today + timedelta(days=1) and re.search(r"(?:이번\s*주|금주)(?!\s*말|\s*[월화수목금토일]요일)", q):
        a = today  # 이번 주에는 오늘도 든다
    at = {s: i for i, s in enumerate(d["지점"])}
    said, rest = spots.find(rest, list(at))
    where = bool(re.search(spots.WHERE, rest))
    from .planner import cannot
    bare = re.sub("|".join([*ASK.values(), spots.WHERE, words.MOST, FILL]), " ", rest)
    if re.search(r"[가-힣]{2}", bare) and (small := spots.too_small(bare)):
        return _no(spots.no_small(small, "내일 서울 바람 세?"))
    if re.search(r"[가-힣]{2}", bare) and (why := cannot(bare)):
        return _no(why)
    key = _key(kind, q, a.month)
    days = [f"{a + timedelta(days=i)}" for i in range((b - a).days + 1)]
    v = _values(d, "실제" if past else "예상", key, days, at)
    if not v:
        if past:
            if a < today - timedelta(days=2) and (old := old_air.reply(q, kind, data, today)):
                return old
            seen = sorted(_values(d, "실제", key, d.get("지난 날") or [], at))  # 값이 다 빈 날은 아직 없는 날이다
            return _no(f"그날의 바람과 습도는 자료에 없습니다. 지금은 {seen[0]}부터 {seen[-1]}까지 있습니다. 어제 값은 오전 10시쯤 들어옵니다." if seen else "지난 바람과 습도를 아직 받지 못했습니다.")
        return _no(f"그날의 예상은 아직 없습니다. 지금은 {d['날'][-1]}까지 있습니다. 엿새 뒤까지만 답할 수 있습니다.")
    have = sorted(v)
    when = have[0] if len(have) == 1 else f"{have[0]}~{have[-1]}"
    i = 0 if past else d["날"].index(have[0])
    end = "였습니다" if past else "로 예상합니다"
    low = key in ("최저 체감", "최저 습도") or key == "습도" and re.search(r"건조|낮", q)  # 낮은 곳부터 말할 것
    if key != "최고 체감" and re.search(r"약[한할해]|잔잔|덜|안\s*(?:부|불)", q) and kind == "바람":
        low = True
    top = {s: [x[s] for x in v.values() if s in x] for s in at}
    whole = {s: (min(x) if key in ("최저 체감", "최저 습도") else sum(x) / len(x) if key == "습도" else max(x)) for s, x in top.items() if x}
    title = f"{NAME[key]} {'실제' if past else '예상'}"
    if not past and len(have) == 1 and (asked := wind_hours.between(*window[:2]) if window else wind_hours.when(q, clock, re.search(words.MOST, q))):
        small = re.search(r"추|춥|낮[은을아]", q) if kind == "체감" else low
        if r := wind_hours.reply(data, kind, have[0], said, where, asked, small, CREDIT):
            return r | {"답": ("불쾌지수 대신 체감온도로 답합니다. " if "불쾌" in q else "") + r["답"], "예시": [x for x in ASKS if x != question]}
    out = lambda text, chart: {"됨": True, "답": text, "읽은 뜻": f"{when} {title}", "메모": _memo(d, key, i, past, "열에 아홉 번꼴" in text), "줄": [], "그래프": [chart] if chart else [], "예시": [x for x in ASKS if x != question]}  # noqa: E731
    bar = lambda pairs: {"꼴": "막대", "제목": f"{when} {title}", "단위": UNIT[key], "x": [k for k, _ in pairs], "값": [{"이름": "실제" if past else "예상", "y": [round(x, 0 if UNIT[key] == "%" else 1) for _, x in pairs]}]}  # noqa: E731
    front = f"{eun(NAME[key].split()[-1])} {'지난 날에는 시각마다의 값이 없어' if past else '하루씩 물을 때만 시각을 나누어 답할 수 있어' if len(have) > 1 else '시각마다의 예상이 아직 없어'} 하루 전체로 답합니다. " if re.search(r"아침|오전|오후|저녁|(?<![가-힣])밤|새벽|출근|퇴근|등교|하교|(?<![가-힣])(?:한|대)?낮(?=에|\s|\?|$)", q) else ""
    front += "불쾌지수 대신 체감온도로 답합니다. " if "불쾌" in q else ""
    if len(said) > 1:
        pairs = sorted(((k, x) for k, s in said if (x := _mean(whole, s)) is not None), key=lambda p: p[1], reverse=not low)
        text = f"{when} {eun(NAME[key])} " + ", ".join(f"{k} {fmt(key, x)}" for k, x in pairs) + ("였습니다." if past else "로 예상합니다.")
        gap = abs(pairs[0][1] - pairs[-1][1])
        text += " 거의 같습니다." if gap < {"%": 3}.get(UNIT[key], .5) else f" {pairs[0][0]}{'이' if (ord(pairs[0][0][-1]) - 0xAC00) % 28 else '가'} {'가장' if len(pairs) > 2 else '더'} {'약' if low and kind == '바람' else '낮' if low else '셉니다' if kind == '바람' else '높'}{'합니다' if low and kind == '바람' else '' if kind == '바람' else '습니다'}."
        return out(front + text, bar(pairs))
    which = len(have) > 1 and not where and re.search(r"언제|며칠|무슨\s*요일|(?:어느|무슨|[은는한른던센할])\s*날", q)  # 어디가 아니라 어느 날인지를 물었다
    if not which and (where or not said or len(said[0][1]) > 1):
        pool = said[0][1] if said else list(whole)
        order = sorted(((short(s), whole[s]) for s in pool if s in whole), key=lambda p: p[1], reverse=not low)
        first = order[0]
        if where or key == "최대 바람" and not said:
            many = sum(x >= 9 for _, x in order)
            text = f"{when} 강한 바람(9m/s 이상)이 {'분' if past else '불 것으로 예상하는'} 곳은 관측 지점 {len(order)}곳 가운데 {many}곳입니다. " if not where else ""
            text += f"{'' if text else f'{when}{f" {said[0][0]}에서" if said else "에"} '}{most(key, low, past)} 곳은 " + (f"{first[0]}({fmt(key, first[1])})입니다." if past else f"{ro(first[0], f'({fmt(key, first[1])})')} 예상합니다.")
            text += " 그다음은 " + ", ".join(f"{k}({fmt(key, x)})" for k, x in order[1:4]) + " 순입니다." if len(order) > 3 else ""
        else:
            m = sum(x for _, x in order) / len(order)
            text = f"{when} {said[0][0] if said else '전국'}의 {eun(NAME[key])} {fmt(key, m)}{end}(관측 지점 {len(order)}곳 평균). {_note(key, m, past)}"
            text += f" 가장 {'낮은' if low else '센' if kind == '바람' else '높은'} 곳은 {first[0]}({fmt(key, first[1])})입니다."
        if not said:
            big = [(c, whole[c]) for c in spots.CITIES if c in whole]
            text += " 큰 도시는 " + ", ".join(f"{c} {fmt(key, x)}" for c, x in big[:MAX]) + ("였습니다." if past else "쯤입니다.")
        return out(front + " ".join(text.split()), bar(order[:10]))
    name, stations = said[0] if said else ("전국", list(at))
    line = [(x, m) for x in have if (m := _mean(v[x], stations)) is not None]
    if len(line) == 1:
        x, m = line[0]
        text = f"{x} {name}의 {eun(NAME[key])} {fmt(key, m)}{end}. {_note(key, m, past)}"
        if not past and len(stations) == 1 and (wide := _mean(_values({**d, "예상": d.get("그날 폭")}, "예상", key, [x], at).get(x, {}), stations)):
            text += f" 실제 값은 열에 아홉 번꼴로 {fmt(key, max(m - wide, 0))}에서 {fmt(key, min(m + wide, 100))} 사이에 듭니다."
        if key == "습도" and (dry := _mean(_values(d, "실제" if past else "예상", "최저 습도", [x], at).get(x, {}), stations)) is not None:
            text += f" 하루 가운데 가장 낮을 때는 {dry:.0f}%{'였습니다' if past else '쯤입니다'}."
        if key == "최저 체감" and not past and len(data.sky) and (day := _temp(data, x, stations)) is not None:
            text += f" 최저기온은 {day:.1f}°C쯤인데 바람 때문에 {day - m:.1f}°C 더 춥게 느껴집니다." if day - m >= 1 else f" 최저기온 {day:.1f}°C와 비슷합니다."
        if kind == "체감" and (gust := _mean(_values(d, "실제" if past else "예상", "최대 바람", [x], at).get(x, {}), stations)) is not None and (windy or key == "최저 체감"):
            text += f" 가장 센 바람은 {gust:.1f}m/s{'였습니다' if past else '쯤입니다'}."
        return out(front + " ".join(text.split()), None)
    pick = (min if low else max)(line, key=lambda p: p[1])
    text = f"{when} {name}에서 {most(key, low, past)} 날은 {pick[0]}({fmt(key, pick[1])}){'입니다' if past else '로 예상합니다'}."
    rest_ = sorted(m for x, m in line if x != pick[0])
    text += f" 나머지 {'날은' if len(rest_) > 1 else '하루는'} {fmt(key, rest_[0])}" + (f"에서 {fmt(key, rest_[-1])} 사이입니다." if len(rest_) > 1 else "입니다.")
    if len(stations) > 1 and (spot := sorted((v[pick[0]][s], short(s)) for s in stations if s in v[pick[0]])):
        far = spot[0 if low else -1]
        text += f" 관측 지점 {len(spot)}곳의 평균이고, 그날 {most(key, low, past)} 곳은 {far[1]}({fmt(key, far[0])})입니다."
    text += " 먼 날일수록 잘 맞지 않습니다." if not past and len(line) > 3 else ""
    return out(front + text, {"꼴": "막대", "제목": f"{name} {title}", "단위": UNIT[key], "x": [x[5:] for x, _ in line], "값": [{"이름": "실제" if past else "예상", "y": [round(m, 1) for _, m in line]}]})


def _temp(data, day, stations):
    t = data.sky
    t = t[(t.index.get_level_values(0).strftime("%Y-%m-%d") == day) & t.index.isin(stations, level=1)]
    return t["최저"].mean() if len(t) else None
