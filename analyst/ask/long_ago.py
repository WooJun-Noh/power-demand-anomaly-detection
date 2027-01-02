"""「강원도 인구 10년 동안 얼마나 줄었어」 「2015년 서울 인구」 「10년 사이 인구가 가장 많이 준 도시는?」 「서울 인구 천만 언제 깨졌어」에 답한다.

여러 해 전의 인구는 facts/stats.py가 KOSIS의 시군구 표에서 받아 낸 ask/town_stats.json의 「인구」에서만 가져온다. 해마다 12월 말의 주민등록 인구이고, 시군구까지만 있다. 지금 인구는 동네 자료(town.py)의 것이다.
동의 지난 인구와 한 해 사이의 변화는 town.py가 답한다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, SIDES, TOP
from .births_town import OLD, UNIT, WHO, spots
from .facts import asked
from .money import _bar, _no, _table
from .town import SIDO, eun, when
from .town_stats import SHEET

CREDIT = "행정안전부 주민등록 인구(KOSIS)"
ASKS = ["강원도 인구 10년 동안 얼마나 줄었어?", "10년 사이 인구가 가장 많이 늘어난 시는?", "서울 인구 추이"]
POP = r"인구(?:\s*수)?|주민\s*수|사람(?=\S*\s*(?:(?:많이|계속|점점|자꾸|더|제일|가장|얼마나)\s*)*(?:늘|줄|빠[져졌지]|떠[나났]|살았))|몇\s*명\S*\s*살았"
NOT = (r"노인|고령|어르신|청년|젊|아이|어린이|외국인|1인|혼자|가구|세대|출[생산]|태어|아기|사망|혼인|결혼|이혼|유동|생활\s*인구|농[가촌]|취업|고용|일자리|일하|남자|여자|남녀|\d+\s*[대세살](?![가-힣])|나이|밀도|빽빽|비율|비중|이사|전[입출]|카페|병원|의사|학교|학생|가게|식당|편의점|"
       r"집값|아파트|전세|월세|땅값|범죄|교통|사고|전기|전력|차량|자동차|충전|주가|날씨|기온|예산|빈집|미국|일본|중국|북한|세계|인도|외국|도시화|\d\s*월|지금\s*(?:붐|많)|붐비|축제|관광|동네|(?<![가-힣])동(?=[은는이가을를에\s?.!]|$)|읍|면(?=[은는이\s?.!]|$)|왜|이유|까닭|원인")
FAR = r"(?<!\d)(\d{1,2})\s*년\s*(?:전|동안|사이|간(?![가-힣])|새(?![가-힣])|만에|정도|치|비교|[?.!]|$)"
TREND = r"추이|추세|해마다|매년|매해|연도별|년도별|계속|꾸준히|언제부터|역대|변천|흐름|그래프"
WHEN = r"언제|몇\s*년|(?:어느|무슨|[은던한])\s*해(?=[는가에\s?.!]|$)"
GREW, SHRANK = r"늘|는(?=\s*(?:도시|곳|데|지역|시|군|구)(?![가-힣]))|증가|불어|많아[졌지진]", r"줄|(?<![가-힣])준(?=\s)|감소|빠[졌져진지]|떠[나났난]|적어[졌지진]|소멸"
FAST = r"빨리|빠르게|빠른|가파르|감소율|증가율|비해|퍼센트|%"
KNOWN = (rf"{POP}|{FAR}|{TREND}|{WHEN}|{UNIT}|{TOP}|{FAST}|(?:19|20)\d\d\s*년(?:도)?|재작년|우리\s*나라|대한민국|한국|전국|시도|광역시|도시|지역|곳|데|(?<![가-힣])[시군구](?:[은는이가]|에서|에서는)?(?![가-힣])|"
         r"천만|백만|\d[\d,]*\s*만|늘\S*|줄\S*|준|는|증가\S*|감소\S*|빠[졌져진지]\S*|떠[나났난]\S*|불어\S*|변[화했]\S*|달라[졌지]\S*|비교\S*|차이\S*|보다|대비|비해|얼마\S*|몇\s*명\S*|몇|명\S*|많\S*|적\S*|어디\S*|어느|무슨|살았\S*|살던|사는|살\S*|이었\S*|였\S*|있\S*|알려\S*|보여\S*|말해\S*|궁금\S*|"
         r"깨[졌지진]\S*|깬|무너\S*|넘\S*|돌파\S*|아래\S*|밑\S*|떨어\S*|내려\S*|올라\S*|때|지금\S*|현재\S*|요즘|그때\S*|당시\S*|정도|진짜|정말|혹시|좀|더|많이|제일|가장|얼마나|이후\S*|부터|까지|지난|최근|동안|사이|새|간|만에|말|기준|이랑|랑|하고|그리고")
REST = r"(?<![가-힣])(?:은|는|이|가|을|를|에|의|에는|에서|에서는|들|도|과|와|로|야|요|해|줘|년|수|것|거|게|건|나|니|지)(?![가-힣])"  # 아는 말을 떼고 남은 토씨
KIND = r"(?:준|(?:줄|늘|많|적|빠|떠)\S*[은는난던진]|어느|무슨|어떤)\s*(구|군|시|도시)(?=[은는이가에의\s?.!]|$)"


def people(n):
    return f"{n:,.0f}명"


def moved(a, b):
    """a에서 b로. 「44,399명(2.9%) 줄었」."""
    d = b - a
    return f"{people(abs(d))}({abs(d) / a * 100:.1f}%) {'늘었' if d > 0 else '줄었'}" if d else "그대로였"


def redrawn(ks, y):
    """경계가 바뀐 곳이면 밝히는 말."""
    return "군위군이 2023년 7월에 경북에서 대구로 옮겨, 대구와 경북의 변화에는 군위군 주민 2만 3,000명쯤이 오간 것이 섞여 있습니다. " if {"대구", "경북"} & set(ks) and y < 2023 else ""


def run(ys, v):
    """마지막 해까지 같은 쪽으로 이어진 햇수와 그 첫해. (늘었으면 1 줄었으면 -1, 햇수, 처음 바뀐 해)."""
    sign = lambda a, b: (b > a) - (b < a)  # noqa: E731
    s = sign(v[-2], v[-1])
    j = len(v) - 1
    while j > 0 and v[j - 1] is not None and sign(v[j - 1], v[j]) == s:
        j -= 1
    return s, len(v) - 1 - j, ys[j + 1] if j + 1 < len(ys) else ys[-1]


def out(text, read, lines, charts):
    return {"됨": True, "답": " ".join(f"{text} 해마다의 값은 12월 말의 것이고, 주민등록을 한 사람만 셌습니다.".split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def now_of(town, k, got):
    """지금 인구와 그 달. 옛 구처럼 지금 자료에 같은 곳이 없으면 None."""
    for label, level, rows in got:
        if level == "나라" and k == "전국" or level == "시도" and SIDES.get(label, label) == k or level == "시군구" and k.count(" ") == 1 and label.split()[-1] == k.split()[-1]:
            return town.total(rows, ["인구"]), when(town.month["인구"])
    return None


def one(k, ys, v, now, q, base, year, front):
    """한 곳의 지난 인구."""
    have = [(y, a) for y, a in zip(ys, v) if a]
    if len(have) < 3:
        return _no(f"{eun(k)} 그전의 인구가 자료에 없어 여러 해를 비교하지 못합니다.") | {"예시": ASKS}
    ys, v = [y for y, _ in have], [a for _, a in have]
    if now and abs(now[0] / v[-1] - 1) > .2:  # 그사이 경계가 바뀐 곳
        now = None
    end, at = now or (v[-1], f"{ys[-1]}년 12월")
    if base < ys[0]:
        front += f"인구는 {ys[0]}년 것부터 있어 그해와 비교합니다. "
        base = ys[0]
    was = v[ys.index(base)]
    s, n, first = run(ys, v)
    top, low = max(range(len(v)), key=v.__getitem__), min(range(len(v)), key=v.__getitem__)
    word = "늘" if s > 0 else "줄"
    flow = f"{first}년부터 {n}년 내리 {word}었습니다. " if s and n >= 2 and first > ys[0] + 1 else f"{ys[0]}년 뒤로 해마다 {word}었습니다. " if s and n >= 2 else ""
    wall = re.search(r"(천만|백만|(\d[\d,]*)\s*만)(?:\s*명)?", q) if re.search(WHEN, q) else None
    tail = f"{base}년 말 {people(was)}에서 {at} 말 {people(end)}이 됐습니다. "
    if wall:
        bar = {"천만": 1000, "백만": 100}.get(wall[1]) or int(wall[2].replace(",", ""))
        line = [*zip(ys, v), *([(int(at[:4]), end)] if now and int(at[:4]) > ys[-1] else [])]
        hit = [(a, b) for a, b in zip(line, line[1:]) if (a[1] >= bar * 1e4) != (b[1] >= bar * 1e4)]
        if not hit:
            text = f"{k} 인구는 {ys[0]}년부터 {line[-1][0]}년까지 한 번도 {bar:,}만 명을 {'넘지 않았' if v[-1] < bar * 1e4 else '밑돌지 않았'}습니다. 가장 많았던 해는 {ys[top]}년({people(v[top])})입니다. "
        else:
            (y0, a), (y1, b) = hit[-1]
            text = f"{k} 인구는 {y1}년에 {bar:,}만 명{'을 넘었' if b > a else ' 아래로 내려갔'}습니다. {y0}년 말에는 {people(a)}, " + (f"{at} 말에는 {people(b)}이었습니다. " if y1 > ys[-1] else f"{y1}년 말에는 {people(b)}이었습니다. 지금은 {people(end)}입니다({at} 말 기준). ")
    elif re.search(WHEN, q) and re.search(rf"{TOP}|많았|적었", q):
        pick, much = (low, "적었") if re.search(r"적", q) else (top, "많았")
        text = f"{ys[0]}년부터 {ys[-1]}년 사이에 {k} 인구가 가장 {much}던 해는 {ys[pick]}년으로, {people(v[pick])}이었습니다. " + f"지금은 {people(end)}입니다({at} 말 기준). "
    elif re.search(r"언제부터|계속|꾸준히", q) and s:
        text = (f"{k} 인구는 {first}년부터 {n}년 내리 {word}었습니다. " if first > ys[0] + 1 and n >= 2 else f"{k} 인구는 자료가 있는 {ys[0]}년 뒤로 해마다 {word}었습니다. " if n >= 2 else f"{k} 인구는 {ys[-2]}년까지 {'줄' if s > 0 else '늘'}다가 {ys[-1]}년에 {word}었습니다. ") + tail
    elif year or re.search(FAR, q) and re.search(r"년\s*전", q) and not front and not re.search(rf"{GREW}|{SHRANK}|보다|비교|대비|변|달라|차이|얼마나", q):
        text = f"{base}년 말 {k} 인구는 {people(was)}이었습니다. " + (f"지금은 {people(end)}이고({at} 말 기준), 그사이 {moved(was, end)}습니다. " if end != was else "") + flow
    else:
        gap = re.search(FAR, q)
        text = f"{k} 인구는 {f'{gap[1]}년 사이' if gap and not front else f'{base}년 말보다'} {moved(was, end)}습니다. {tail}{flow}"
        if top not in (0, len(v) - 1) and ys[top] > base:
            text += f"그사이 가장 많았던 해는 {ys[top]}년({people(v[top])})입니다. "
    text += redrawn([k], base)
    days, vals = [f"{y}-12-01" for y in ys], [*v]
    if now:
        m = re.match(r"(\d+)년 (\d+)월", at)
        days, vals = [*days, f"{m[1]}-{int(m[2]):02d}-01"], [*vals, end]
    rows = [*([(f"{at}", people(end))] if now else []), *((f"{y}년 말", people(a)) for y, a in reversed(have))]
    return out(front + text, f"{k}의 여러 해 인구", _table(["때", "인구"], rows), [{"꼴": "선", "제목": f"{k} 인구", "단위": "명", "x": days, "값": [{"이름": k, "y": vals}]}])


def both(ks, ys, at, base, front):
    """여러 곳의 변화를 나란히."""
    j = ys.index(base)
    rows = [(k, at[k][j], at[k][-1]) for k in ks if k in at and at[k][j] and at[k][-1]]
    if len(rows) < 2:
        return None
    text = f"{base}년 말부터 {ys[-1]}년 말까지 " + ", ".join(f"{k} 인구는 {moved(a, b)}{'습니다' if n == len(rows) - 1 else '고'}" for n, (k, a, b) in enumerate(rows)) + ". "
    text += f"{ys[-1]}년 말에는 {', '.join(f'{k} {people(b)}' for k, _, b in rows)}입니다. " + redrawn(ks, base)
    chart = {"꼴": "선", "제목": "인구", "단위": "명", "x": [f"{y}-12-01" for y in ys], "값": [{"이름": k, "y": at[k]} for k, *_ in rows]}
    return out(front + text, f"{', '.join(k for k, *_ in rows)}의 여러 해 인구", _table(["곳", f"{base}년 말", f"{ys[-1]}년 말", "변화"], [(k, people(a), people(b), f"{(b / a - 1) * 100:+.1f}%".replace("-", "−")) for k, a, b in rows]), [chart])


def changes(at, ys, base, unit, side=""):
    """비교할 곳마다의 [이름, 처음, 끝]. 그사이 생긴 곳은 뺀다. 도시는 특별시와 광역시, 시이다."""
    j, big = ys.index(base), ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종")
    fit = {"시도": lambda k: " " not in k, "도시": lambda k: k in big or k.endswith("시") and " " in k, "광역시": lambda k: k in big[1:7]}.get(unit, lambda k: k.count(" ") == 1 and (unit not in ("시", "군", "구") or k.endswith(unit)))
    return [(k, v[j], v[-1]) for k, v in at.items() if k != "전국" and fit(k) and (not side or k.startswith(side + " ")) and v[j] and v[-1]]


def rank(q, at, ys, base, unit, side, front):
    rows = changes(at, ys, base, unit, side)
    if len(rows) < 2:
        return None
    down = bool(re.search(SHRANK, q))
    rate = bool(re.search(FAST, q))
    size = lambda r: (r[2] - r[1]) / (r[1] if rate else 1)  # noqa: E731
    name = lambda k: k.split(" ", 1)[1] if side else k  # noqa: E731
    order = [r for r in sorted(rows, key=size, reverse=not down) if (r[2] < r[1]) == down]
    way, what = ("줄", "줄어든") if down else ("늘", "늘어난"), {"": "시군구"}.get(unit, unit)
    where, span = f"{side}에서는 " if side else "", f"{base}년 말부터 {ys[-1]}년 말까지"
    if not order:
        return out(f"{front}{where}{span} 인구가 {way[1]} {eun(what)} 없습니다.", f"{base}년부터 인구가 {way[1]} 곳", [], [])
    show = lambda r: f"{people(abs(r[2] - r[1]))}, {abs(r[2] / r[1] - 1) * 100:.1f}%"  # noqa: E731
    text = f"{where}{span} 인구가 가장 {'빨리' if rate else '많이'} {way[1]} {eun(what)} {name(order[0][0])}({show(order[0])})입니다. "
    if len(order) > 1:
        text += f"그다음은 {', '.join(f'{name(r[0])}({show(r)})' for r in order[1:4])}입니다. "
    if not rate and len(order) > 5 and (fast := max(order, key=lambda r: abs(r[2] / r[1] - 1))) is not order[0]:
        text += f"처음 인구에 비해 가장 많이 {way[1]} 곳은 {name(fast[0])}({abs(fast[2] / fast[1] - 1) * 100:.1f}%)입니다. "
    text += f"{len(rows)}곳을 비교했습니다. " + redrawn([r[0] for r in order[:4]], base)
    if any(r[0] in ("인천 서구", "인천 중구", "인천 동구") for r in order[:4]):
        text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. "
    bar = _bar(f"{span} {way[1]} 사람", "%" if rate else "명", [(name(r[0]), round(abs(size(r)) * 100, 1) if rate else abs(r[2] - r[1])) for r in order[:12]])
    return out(front + text, f"{base}년부터 {ys[-1]}년까지 인구가 많이 {way[1]} {what}", _table(["곳", f"{base}년 말", f"{ys[-1]}년 말", "변화"], [(name(r[0]), people(r[1]), people(r[2]), f"{(r[2] / r[1] - 1) * 100:+.1f}%".replace("-", "−")) for r in order[:40]]), [bar])


LONG = "ask/long.json"


def older(data, k, ys, v):
    """시도와 전국은 2015년 앞의 12월 인구(2011년부터)도 있다. 앞에 이어 붙인 (해, 값). 없으면 그대로."""
    got = (((data.live.get(LONG) or {}).get("인구")) or {}).get(SIDO.get(k, k)) if " " not in k else None
    if not got:
        return ys, v
    start, line = got
    first = int(start[:4]) + (start[4:] == "12")
    more = [(y, line[i]) for y in range(first, ys[0]) if 0 <= (i := (y - int(start[:4])) * 12 + 12 - int(start[4:])) < len(line) and line[i]]
    return [*(y for y, _ in more), *ys], [*(x for _, x in more), *v]


def reply(q, data, today):
    if data.live is None or data.town is None or not re.search(POP, q) or re.search(rf"{NOT}|{AHEAD_SAY}|{today.year}\s*년|{today.year + 1}", q):
        return None
    far, year, trend = re.search(FAR, q), re.search(r"(?<!\d)((?:19|20)\d\d)\s*년?", q), re.search(TREND, q)
    wall = re.search(r"(?:천만|백만|\d\s*만)", q) and re.search(WHEN, q) and re.search(r"깨|깬|무너|넘|돌파|아래|밑|떨어|내려", q)
    top = re.search(WHEN, q) and re.search(rf"{TOP}|많았|적었", q)
    ago = re.search(r"재작년", q)
    if not (far and int(far[1]) > 1 or year or trend or wall or top or ago) or year and int(year[1]) >= today.year:
        return None
    bare = re.sub(REST, " ", re.sub(KNOWN, " ", OLD.sub(" ", data.town.find(OLD.sub(" ", q))[1])))
    if re.sub(r"[^가-힣]", "", bare):  # 모르는 말이 남으면 답하지 않는다
        return None
    got = asked(data.town, q)
    if got is None and not OLD.search(q) or got and any(level == "동" for _, level, _ in got):
        return None
    sheet = data.live.get(SHEET)
    d = ((sheet or {}).get("값") or {}).get("인구")
    if not d:
        return None
    ys, at = [int(y) for y in d["해"]], {k: v[0] for k, v in d["값"].items()}
    found = spots(data.town, q, at, ys[-1])
    if found is None:
        return None
    ks, front, sides = found
    ks = [*ks, *(s for s in (SIDES.get(s, s) for s in sides) if s in at)]
    ask, who = re.search(UNIT, q), re.search(KIND, q) or re.search(WHO, q)
    unit = "시도" if re.search(r"시도(?=[는은가이에의별\s?.!]|$)", q) else "광역시" if re.search(r"광역시(?=[는은가이에\s?.!]|$)", q) and not ks else "" if ask else who[1] if who else "도시" if re.search(r"도시", q) else ""
    line = bool(re.search(rf"{UNIT}|{WHO}|{KIND}|어디|곳|지역|데(?=[는가\s?.!]|$)|순위|도시|시도", q)) and bool(re.search(rf"{GREW}|{SHRANK}", q)) and not re.search(WHEN, q) and (not ks or len(ks) == 1 and " " not in ks[0])
    n = int(far[1]) if far else 0
    if line:
        base = int(year[1]) if year else ys[-1] - (n or 10)
        if base >= ys[-1]:
            return None
        if base < ys[0]:
            front += f"인구는 {ys[0]}년 것부터 있어 그해와 비교합니다. "
            base = ys[0]
        return rank(q, at, ys, base, unit, ks[0] if ks else "", front)
    if len(ks) > 1:
        return both(ks, ys, at, min(max(int(year[1]) if year else ys[-1] - (n or 10), ys[0]), ys[-2]), front)
    k = ks[0] if ks else "전국"
    if k not in at or year and int(year[1]) > ys[-1]:
        return None
    now = now_of(data.town, k, got or [("전국", "나라", frozenset(data.town.t.index))]) if "전체로 답합니다" not in front and "옛 구" not in front else None
    last = today.year if now and when(data.town.month["인구"]).startswith(str(today.year)) else int(when(data.town.month["인구"])[:4]) if now else ys[-1]
    want, v = int(year[1]) if year else last - n if n else ys[0], at[k]
    if want < ys[0]:
        ys, v = older(data, k, ys, v)
    if year and want < ys[0]:
        return _no(f"여러 해 전의 {k} 인구는 {ys[0]}년부터 {ys[-1]}년까지 있습니다.") | {"예시": ASKS}
    return one(k, ys, v, now, q, int(year[1]) if year else today.year - 2 if ago else last - n if n else ys[0], year or ago, front)
