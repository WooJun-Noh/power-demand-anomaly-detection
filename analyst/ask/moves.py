"""「사람들이 제일 많이 이사 온 도시는?」 「서울 떠나는 사람 어디로 가?」 「노원구 사람 많이 빠져나가?」에 답한다. 시도와 시군구 사이를 옮겨 간 사람 수다.

숫자는 facts/stats.py가 KOSIS 국내인구이동통계에서 받아 낸 ask/moves.json에서만 가져온다. 물을 때 받는다(live.Missing). 달마다 하순에 지난달 것이 나와 「최근 1년」은 그달까지의 열두 달이고, 어디로 갔는지는 한 해에 한 번(1월) 나온다.
시군구는 그 안에서 옮긴 사람을, 시도는 시도 안에서 옮긴 사람을 뺐다. 태어나고 세상을 떠난 수는 들어 있지 않아 인구가 늘고 준 것(town.py)과 다르다. 왜 옮겼는지는 말하지 않는다.
집을 구하는 말(「이사 가기 좋은 동네」 「이사 가는데 부천 전세」)이나 앞날을 물은 것이면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, SIDES, TOP, WAIT, i
from .births_town import OLD, UNIT, spots
from .facts import asked, josa
from .money import _bar, _no, _table

SHEET = "ask/moves.json"
CREDIT = "국가데이터처 국내인구이동통계(KOSIS)"
ASKS = ["사람들이 제일 많이 이사 온 도시는?", "서울 떠나는 사람 어디로 가?", "부평구 사람 많이 빠져나가?"]
MORE = r"(?:(?:제일|가장|젤|많이|주로|계속|요즘|점점|더|자꾸|좀|얼마나|새로|다들|막|엄청)\s*)*"
IN = rf"이사\s*(?:를|을)?\s*{MORE}(?:오(?!른|를|는데\s+[가-힣]{{2}})|온|올|와|왔|들어)|전입|유입|(?:사람|인구|주민|다들)\S*\s*{MORE}(?:몰리|몰려|몰린|모여\s*들|들어오|들어온|들어와|옮겨\s*[오온와])"
OUT = rf"전출|유출|(?:떠나|떠나서|떠나면)\s(?=.*어디로)|(?:사람|인구|주민|다들|청년|젊은)\S*\s*{MORE}(?:빠져\s*나|떠나|떠난|떠났|나가|나간|나갔)|(?:떠나는|떠난|빠져\s*나가는|빠져\s*나간)\s*(?:도시|동네|곳|지역|데(?=[는가\s?.!]|$)|시군구|[구군시](?=[는은이가\s?.!]|$))|(?:떠나|떠난|떠나는|빠져\s*나가는|빠져\s*나간|이사\s*나간|이사\s*나가는)\s*(?:사람|인구|주민)|이사\s*{MORE}(?:나가|나간|나갔|떠나|떠난)"
GO = rf"이사\s*(?:를|을)?\s*{MORE}(?:가|간|갔|갈|하|한|했|다니)|순\s*이동|인구\s*이동|이사\s*(?:인구|건수|통계|많|사람)"
SAY = r"사람|떠나는|청년|인구|주민|다들|이사\s*(?:인구|건수|통계|(?:많|제일|가장|얼마나))|많이|제일|가장|몇\s*명|얼마나|전입|전출|유입|유출|순\s*이동"
NOT = (r"(?:지금|현재|방금|이\s*시간)(?!.*(?:이사|전입|전출))|집값|아파트|전세|월세|매매|시세|원룸|빌라|방\s*(?:을|를)?\s*구|비용|이사\s*비|업체|이삿짐|손\s*없는|좋은|좋을|추천|살기|만한|할까|갈까|가도|가면|오면|하면|가려|가야|하려|이사\s*(?:가|오|하)는데\s+(?!어디|어느|몇|순위)[가-힣]|이사회|이사장|이사님|대표\s*이사|사외|날씨|비\s*[오와]|눈\s*[오와]|추[워운울]|더[워운울]|미세|"
       r"내일|모레|주말|오늘|청약|대출|전기|전력|공장|본사|기업|회사|공공\s*기관|돈|자금|자본|외국인|투자|관광|손님|나라|이민|해외|바다|축제|휴가|여행|놀러|붐|혼잡|지하철|공항|출근|퇴근|고속도로|학생|전학|개인\s*정보|정보\s*유출|기름|가스|방사|물")
FLOW_TO, FLOW_FROM = r"어디(?:로|에|론)|어느\s*(?:곳|동네|도시|지역|구|시)(?:으?로|에)|어딜|어디\s*(?:가|갔|많)", r"어디(?:에서|서)|어느\s*(?:곳|동네|도시|지역|구|시)에서"
PLACE = r"곳|데(?=[는가\s?.!]|$)|지역|도시|동네|시군구|시도|어디|순위"


def ro(w):
    """「서울로」 「부산으로」."""
    end = (ord(w[-1]) - 0xAC00) % 28
    return w + ("로" if end in (0, 8) else "으로")


def when(ym, back=0):
    y, m = divmod(int(ym[:4]) * 12 + int(ym[4:]) - 1 - back, 12)
    return f"{y}년 {m + 1}월"


def out(text, read, lines=(), charts=(), asks=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def rate(v, net):
    n = v.get("인구")
    return None if not n else net / n * 1000


def many(v):
    return f"{v:,.0f}명"


def span(d, today, q):
    """물은 때 (자료의 열쇠, 글, 밝힐 말). 열쇠는 「열두 달」이거나 해. 없는 해면 None."""
    ys, last = d["해"], d["달"]
    year = ("열두 달", "최근 1년", f"{when(last, 11)}부터 {when(last)}까지 ", "")
    m = re.search(r"((?:19|20)\d\d)\s*년?", q)
    y = m[1] if m else str(today.year - 2) if "재작년" in q else str(today.year - 1) if re.search(r"작년|지난\s*해|전년", q) and not re.search(r"(?:작년|지난\s*해)\s*(?:보다|에\s*비해|대비)", q) else str(today.year) if re.search(r"올해|금년", q) else ""
    if not y:
        return year
    if y in ys:
        return y, f"{y}년", "", ""
    if int(y) > int(ys[-1]) and int(y) <= today.year:
        done = f"{y}년은 {int(last[4:])}월까지 나와, " if last[:4] == y else f"{y}년 값은 아직 나오지 않아, "
        return *year[:3], f"{done}{when(last, 11)}부터 {when(last)}까지의 열두 달로 답합니다. "
    return None


def pick(v, t, years):
    """그때 (들어온 사람, 나간 사람). 없으면 None."""
    if t == "열두 달":
        return v.get("열두 달")
    n = years.index(t)
    a, b = (s[n] for s in v["해"]) if v.get("해") else (None, None)
    return None if a is None or b is None else (a, b)


def nation(d, t, head, exact, front, q):
    at, ys = d["값"]["전국"], d["해"]
    v = pick(at, t, ys)[0]
    was = at.get("그 앞", [None])[0] if t == "열두 달" else pick(at, ys[ys.index(t) - 1], ys)[0] if ys.index(t) else None
    text = f"{head} 동안 사는 곳을 옮긴 사람은 {many(v)}입니다. ".replace("년 동안 사는", "년에 사는") if t != "열두 달" else f"{head} 동안 사는 곳을 옮긴 사람은 {many(v)}입니다{'' if front else f'({exact.strip()})'}. "
    if was:
        gap = (v / was - 1) * 100
        text += f"그 앞 해({many(was)}){'보다 ' + f'{abs(gap):.1f}% ' + ('늘' if gap > 0 else '줄') + '었습니다' if abs(gap) >= .1 else '와 거의 같습니다'}. "
    if at.get("인구"):
        text += f"주민의 {100 * v / at['인구']:.0f}%쯤에 해당하는 수입니다. "
    text += "같은 동네 안에서 옮긴 것까지 세고, 한 사람이 두 번 옮기면 두 번 셉니다. "
    sides = sorted(((k, pick(x, t, ys)) for k, x in d["값"].items() if k in SIDES.values() and pick(x, t, ys)), key=lambda r: r[1][1] - r[1][0])
    if len(sides) == 17:
        text += f"이사로 사람이 가장 많이 늘어난 시도는 {sides[0][0]}({many(sides[0][1][0] - sides[0][1][1])})이고, 가장 많이 줄어든 시도는 {sides[-1][0]}({many(sides[-1][1][1] - sides[-1][1][0])})입니다. "
    xs = [(y, a) for y, a in zip(ys, at["해"][0]) if a]
    chart = {"꼴": "선", "제목": "해마다 사는 곳을 옮긴 사람", "단위": "명", "x": [f"{y}-01-01" for y, _ in xs], "값": [{"이름": "전국", "y": [a for _, a in xs]}]}
    return out(front + text, "전국에서 이사한 사람", _table(["해", "옮긴 사람"], [(f"{y}년", many(a)) for y, a in reversed(xs)]), [chart])


def ranking(q, d, t, head, exact, front, side, unit, leave):
    """이사로 사람이 가장 많이 늘거나 준 곳. 뺀 수로 줄 세우고, 주민 수에 견준 것과 들어온(나간) 수로 센 것도 함께 말한다."""
    at, ys = d["값"], d["해"]
    if side == "인천" and t == "열두 달":  # 7월에 나뉜 구는 열두 달 값이 없어 가장 많이 늘어난 곳이 빠진다
        t, head, exact = ys[-1], f"{ys[-1]}년", ""
    if unit == "시도":
        full = {k: v for k, v in at.items() if k in SIDES.values()}
    else:
        full = {k: v for k, v in at.items() if " " in k and (not side or k.startswith(side + " "))}
        if unit in ("동", "동네"):
            front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
        some = {k: v for k, v in full.items() if (k[-1] == unit if unit in ("구", "군", "시") else k[-1] in "구시")} if unit in ("구", "군", "시", "도시") else full
        if unit == "도시" and not side:
            some |= {k: v for k, v in at.items() if k in ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종")}
            some = {k: v for k, v in some.items() if k[-1] != "구"}
        full = some if len(some) > 1 else full
    rows = [(k, *p, p[0] - p[1], rate(v, p[0] - p[1])) for k, v in full.items() if (p := pick(v, t, ys))]
    if len(rows) < 2:
        return None
    sign = -1 if leave else 1
    rows.sort(key=lambda r: -sign * r[3])
    cut = lambda k: k.split(" ", 1)[1] if side else k  # noqa: E731
    what = unit if unit in ("구", "군", "시", "도시", "시도") else "곳"
    josa_ = "은" if what in ("곳", "군") else "는"
    word = "줄어든" if leave else "늘어난"
    good = [r for r in rows if sign * r[3] > 0]
    if not good:
        text = f"{head}{'에' if head[-1] == '년' and t != '열두 달' else ' 동안'} {f'{side}에서 ' if side else ''}이사로 사람이 {word} {what}{josa_} 없습니다. 가장 {'많이 늘어난' if leave else '적게 줄어든'} {what}{josa_} {cut(rows[0][0])}입니다. "
    else:
        text = f"{head}{'에' if t != '열두 달' else ' 동안'} {f'{side}에서 ' if side else ''}이사로 사람이 가장 많이 {word} {what}{josa_} {cut(good[0][0])}({many(abs(good[0][3]))})입니다. "
        if len(good) > 1:
            text += f"그다음은 {', '.join(f'{cut(k)}({many(abs(n))})' for k, _, _, n, _ in good[1:5])}입니다. "
    text += f"{exact}{'나간 사람에서 들어온' if leave else '들어온 사람에서 나간'} 사람을 뺀 수입니다. "
    by = sorted((r for r in rows if r[4] is not None and sign * r[4] > 0), key=lambda r: -sign * r[4])
    if by and unit != "시도":
        text += f"주민 수에 비해 가장 많이 {word} 곳은 {cut(by[0][0])}(1천 명에 {abs(by[0][4]):.0f}명꼴)입니다. "
    j = 2 if leave else 1
    g = sorted(rows, key=lambda r: -r[j])[:2]
    text += f"빼지 않고 {'나간' if leave else '들어온'} 사람만 세면 {cut(g[0][0])}({many(g[0][j])}), {cut(g[1][0])}({many(g[1][j])}) 순으로 많습니다. "
    if side == "인천" or t != "열두 달" and any(k in ("인천 서구", "인천 중구", "인천 동구") for k, *_ in rows[:5]):
        text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. "
    elif t == "열두 달" and not side and what in ("곳", "구") and (gone := at.get("인천 서구", {})) and "열두 달" not in gone and gone.get("해"):
        g = gone["해"][0][-1] - gone["해"][1][-1]
        text += f"인천의 중구와 동구, 서구는 2026년 7월에 나뉘어 열두 달 값이 없어 뺐습니다({ys[-1]}년에 서구는 {many(abs(g))} {'늘' if g > 0 else '줄'}었습니다). "
    table = _table(["곳", "들어온 사람", "나간 사람", "차이"], [(cut(k), many(a), many(b), f"{n:+,.0f}명") for k, a, b, n, _ in rows[:60]])
    return out(front + text, f"{head} {f'{side} ' if side else ''}이사로 사람이 {word} 곳", table, [_bar(f"이사로 {word} 사람", "명", [(cut(k), abs(n)) for k, _, _, n, _ in (good or rows)[:12]])], ASKS[1:] + ["지난해 이사한 사람 몇 명이야?"])


def flow(d, k, to, front):
    """떠난 사람이 간 곳, 들어온 사람이 살던 곳. 가장 최근 한 해의 것."""
    v, y = d["값"][k], d["해"][-1]
    rows = v.get("어디로" if to else "어디서") or []
    if not rows or not v.get("해"):
        return _no(f"{k}에서 어디로 옮겼는지는 자료에 없습니다.") | {"예시": ASKS}
    towns, sides = [r for r in rows if " " in r[0]], [r for r in rows if " " not in r[0] and r[0] != "세종" or r[0] == "세종" and " " not in k]
    lead = sides if " " not in k else towns
    a, b = (s[-1] for s in v["해"])
    name = f"{y}년에 {josa(k, '을', '를')} 떠난 사람이 가장 많이 간 곳은" if to else f"{y}년에 {ro(k)} 이사 온 사람이 가장 많이 살던 곳은"
    text = f"{name} {lead[0][0]}({many(lead[0][1])})입니다. 그다음은 {', '.join(f'{n}({many(c)})' for n, c in lead[1:4])}입니다. "
    if " " not in k and towns:
        text += f"구와 시, 군으로 나눠 보면 {', '.join(f'{n}({many(c)})' for n, c in towns[:4])} 순입니다. "
    text += f"떠난 사람은 모두 {many(b)}이고, 거꾸로 들어온 사람은 {many(a)}입니다. " if to else f"들어온 사람은 모두 {many(a)}이고, 거꾸로 떠난 사람은 {many(b)}입니다. "
    text += f"{'구' if k[-1] == '구' else '군' if k[-1] == '군' else '시' if ' ' in k else k} 안에서 옮긴 사람은 뺐습니다. " if " " in k else f"{k} 안에서 옮긴 사람은 뺐습니다. "
    text += "어디로 옮겼는지는 한 해에 한 번, 1월에 나옵니다. "
    show = (lead if " " in k else lead[:16])
    title = f"{josa(k, '을', '를')} 떠나 간 곳" if to else f"{ro(k)} 이사 오기 전에 살던 곳"
    return out(front + text, f"{y}년 {title}", _table(["곳", "사람 수"], [(n, many(c)) for n, c in (*show, *(towns if " " not in k else ()))]), [_bar(title, "명", [(n, c) for n, c in show[:12]])], [f"{k} 떠나는 사람 많아?" if to else f"{k}에서 어디로 많이 이사 가?", ASKS[0]])


def inside(d, a, b, front):
    """「서울 떠나서 경기도 어디로 가장 많이 가?」. 많이 간 여섯 곳 가운데 그 시도에 든 곳만 안다."""
    rows = [r for r in d["값"][a].get("어디로") or [] if r[0].startswith(b + " ")]
    if not rows:
        return None
    n, whole = [r for r in rows if r[1]], dict(map(tuple, d["값"][a]["어디로"])).get(b)
    text = f"{d['해'][-1]}년에 {josa(a, '을', '를')} 떠나 {ro(b)} 간 사람이 가장 많이 간 곳은 {n[0][0]}({many(n[0][1])})입니다. " + (f"그다음은 {', '.join(f'{k}({many(c)})' for k, c in n[1:])}입니다. " if n[1:] else "")
    text += (f"{ro(b)} 간 사람은 모두 {many(whole)}입니다. " if whole else "") + "어디로 옮겼는지는 한 해에 한 번, 1월에 나옵니다. "
    return out(front + text, f"{d['해'][-1]}년 {a}에서 {ro(b)} 이사 간 곳", _table(["곳", "사람 수"], [(k, many(c)) for k, c in n]), [_bar(f"{a}에서 {ro(b)} 간 사람", "명", [tuple(r) for r in n])], [f"{a}에서 {ro(b)} 이사 간 사람 몇 명이야?", ASKS[0]])


def pair(d, a, b, front):
    """「서울에서 경기로 이사 간 사람」. 시도끼리는 다 있고, 시군구가 끼면 많이 간 여섯 곳 안에 있을 때만."""
    y = d["해"][-1]
    n = dict(map(tuple, d["값"][a].get("어디로") or [])).get(b) or dict(map(tuple, d["값"][b].get("어디서") or [])).get(a)
    back = dict(map(tuple, d["값"][b].get("어디로") or [])).get(a) or dict(map(tuple, d["값"][a].get("어디서") or [])).get(b)
    if not n:
        return None
    text = f"{y}년에 {a}에서 {ro(b)} 이사 간 사람은 {many(n)}입니다. "
    if back:
        text += f"거꾸로 {b}에서 {ro(a)} 간 사람은 {many(back)}이라, {i(b if n > back else a)} {many(abs(n - back))} 더 얻었습니다. "
    return out(front + text + "어디로 옮겼는지는 한 해에 한 번, 1월에 나옵니다. ", f"{y}년 {a}에서 {ro(b)} 이사 간 사람", [], [_bar("이사 간 사람", "명", [(f"{a} → {b}", n), *([(f"{b} → {a}", back)] if back else [])])], [f"{a}에서 어디로 많이 이사 가?", ASKS[0]])


def one(d, k, t, head, exact, front, far):
    v, ys = d["값"][k], d["해"]
    p = pick(v, t, ys)
    if not p and t == "열두 달":
        t, head, exact = ys[-1], f"{ys[-1]}년", ""
        p = pick(v, t, ys)
    if not p:
        return _no(f"{k}의 값은 자료에 없습니다.") | {"예시": ASKS}
    a, b = p
    net, y12 = a - b, t == "열두 달"
    more = "떠난 사람" if net < 0 else "이사 온 사람"
    less = "이사 온 사람" if net < 0 else "떠난 사람"
    text = f"{head}{' 동안' if y12 else '에'} {k}에서는 {i(more)} {less}보다 {many(abs(net))} 더 많았습니다. " if net else f"{head}{' 동안' if y12 else '에'} {k}에서는 이사 온 사람과 떠난 사람의 수가 같았습니다. "
    text += f"{exact}{i(many(a))} 들어오고 {i(many(b))} 나갔습니다. "
    now = t in ("열두 달", ys[-1])  # 주민 수와 간 곳은 가장 최근 것뿐이라 옛 해에는 붙이지 않는다
    r = rate(v, net) if now else None
    side = k.split()[0]
    kin = [(n, pick(x, t, ys), x) for n, x in d["값"].items() if (n in SIDES.values() if " " not in k else n.startswith(side + " "))]
    kin = sorted(((n, rate(x, q[0] - q[1])) for n, q, x in kin if q and x.get("인구")), key=lambda x: x[1], reverse=net > 0)
    if r is not None and net and len(kin) > 2:
        m = [n for n, _ in kin].index(k) + 1
        same = sum((x > 0) == (net > 0) for _, x in kin)
        place = f"{side} 안의 {len(kin)}곳" if " " in k else f"시도 {len(kin)}곳" if len(kin) == 17 else f"{'광주와 전남' if not {'광주', '전남'} & {n for n, _ in kin} else '값이 없는 곳'}을 뺀 시도 {len(kin)}곳"
        text += f"주민 1천 명에 {abs(r):.0f}명꼴로 {'늘' if net > 0 else '줄'}어든 셈".replace("늘어든", "늘어난") + (f"이고, {place} 가운데 {'가장' if m == 1 else f'{m}번째로'} 많이 {'늘었' if net > 0 else '줄었'}습니다. " if m <= max(same, 1) and m <= 5 else "입니다. ") if abs(r) >= .5 else "주민 수에 비하면 거의 그대로입니다. "
    was = v.get("그 앞") if y12 else pick(v, ys[ys.index(t) - 1], ys) if ys.index(t) else None
    if was:
        w = was[0] - was[1]
        text += f"그 앞 해에는 {i('떠난 사람' if w < 0 else '이사 온 사람')} {many(abs(w))} 더 많았습니다. "
    s = [x - z for x, z in zip(*v["해"]) if x is not None and z is not None] if v.get("해") else []
    n = min(far or 10, len(s))
    if n > 2 and now:  # 값이 있는 해는 끝에서부터 이어져 있다
        whole = sum(s[-n:])
        years = f"{ys[-n]}년부터 {ys[-1]}년까지 {n}년"
        if far:
            text = f"{years} 동안 {k}에서는 {i('떠난 사람' if whole < 0 else '이사 온 사람')} {'이사 온 사람' if whole < 0 else '떠난 사람'}보다 {many(abs(whole))} 더 많았습니다. " + text
        else:
            text += f"{years}을 모두 더하면 {many(abs(whole))}이 {'빠져나갔' if whole < 0 else '늘었'}습니다. "
    where = (v.get("어디로" if net < 0 else "어디서") or [])
    where = [x for x in where if now and (" " in x[0]) == (" " in k)][:3]
    if where:
        text += f"{ys[-1]}년에 {'떠난' if net < 0 else '들어온'} 사람은 {', '.join(f'{n}({many(c)})' for n, c in where)} 순으로 많이 {'갔' if net < 0 else '왔'}습니다. ".replace(" 순으로 많이 왔", "에서 많이 왔")
    text += "태어나거나 세상을 떠난 사람은 들어 있지 않습니다. "
    xs = [(y, x, z) for y, x, z in zip(ys, *v["해"]) if x is not None and z is not None] if v.get("해") else []
    chart = {"꼴": "선", "제목": f"{k}에 들어온 사람과 나간 사람", "단위": "명", "x": [f"{y}-01-01" for y, *_ in xs], "값": [{"이름": "들어온 사람", "y": [x for _, x, _ in xs]}, {"이름": "나간 사람", "y": [z for *_, z in xs]}]}
    return out(front + text, f"{k}에 이사 온 사람과 떠난 사람", _table(["해", "들어온 사람", "나간 사람", "차이"], [(f"{y}년", many(x), many(z), f"{x - z:+,.0f}명") for y, x, z in reversed(xs)]), [chart] if len(xs) > 1 else [], [f"{k}에서 어디로 많이 이사 가?", f"{ro(k)} 이사 온 사람 어디서 왔어?", ASKS[0]])


def both(d, two, t, head, exact, front, leave):
    """「부평구랑 남동구 중에 어디로 더 많이 이사 와?」. 이사로 는 수(주민 수에 견준 것도)로 견준다."""
    at, ys = d["값"], d["해"]
    if not all(pick(at[k], t, ys) for k in two):
        t, head, exact = ys[-1], f"{ys[-1]}년", ""
    got = [(k, *p, p[0] - p[1], rate(at[k], p[0] - p[1])) for k in two if (p := pick(at[k], t, ys))]
    if len(got) < 2 or got[0][3] == got[1][3]:
        return None
    a, b = sorted(got, key=lambda r: r[3] if leave else -r[3])
    word = ("많이 줄어든" if a[3] < 0 else "적게 늘어난") if leave else "많이 늘어난" if a[3] > 0 else "적게 줄어든"
    say = lambda r: f"{many(abs(r[3]))} {'늘었' if r[3] > 0 else '줄었' if r[3] < 0 else '바뀌었'}"  # noqa: E731
    text = f"{head}{' 동안' if t == '열두 달' else '에'} 이사로 사람이 더 {word} 곳은 {a[0]}입니다. {a[0]}에서는 {say(a)}고, {b[0]}에서는 {say(b)}습니다. {exact}들어온 사람에서 나간 사람을 뺀 수입니다. "
    text += f"빼지 않고 세면 {', '.join(f'{k}에는 {many(x)}이 들어오고 {many(y)}이 나갔' if n else f'{k}에는 {many(x)}이 들어오고 {many(y)}이 나갔고' for n, (k, x, y, *_) in enumerate((a, b)))}습니다. "
    if a[4] is not None and b[4] is not None:
        text += f"주민 1천 명으로 보면 {a[0]} {a[4]:+.0f}명, {b[0]} {b[4]:+.0f}명꼴입니다. "
    return out(front + text, f"{head} {a[0]}, {b[0]}의 이사로 늘고 준 사람", _table(["곳", "들어온 사람", "나간 사람", "차이"], [(k, many(x), many(y), f"{n:+,.0f}명") for k, x, y, n, _ in (a, b)]), [_bar("이사로 늘고 준 사람", "명", [(k, n) for k, _, _, n, _ in (a, b)])], [f"{a[0]}에서 어디로 많이 이사 가?", ASKS[0]])


SEASON = (r"이사\s*(?:비수기|성수기|비성수기|극성수기)|(?:비수기|성수기)[^?]*이사|이사\s*철|(?:몇\s*월|언제|(?:무슨|어느|어떤)\s*[달월]|(?:어느|무슨|어떤)\s*(?:계절|철))[^?]*이사[^?]*(?:많|적|몰리|몰려|붐비|한가|덜|싸|저렴|비싸|비싼|좋)"
          r"|이사[^?]*(?:많|적|몰리|몰려|붐비|한가|덜|싸|저렴|비싸|비싼|좋)[^?]*(?:몇\s*월|언제|[달월](?![가-힣])|달[은이가](?![가-힣])|계절|철(?![가-힣]))|이사[^?]*(?:몇\s*월|언제|무슨\s*달|어느\s*달)[^?]*(?:많|적|몰|붐비|한가|덜|싸|저렴|비싸|비싼|좋)|(?<!\d)(?:1[0-2]|[1-9])\s*월[^?]*이사[^?]*(?:많|적|몰|붐비|한가)")
NO_SEASON = r"집값|전세|월세|매매|시세|청약|대출|날씨|비\s|눈\s|춥|추[워울]|더[워울]|기온|동네|도시|어디|시군구|시도|떠나|나가|빠져|들어온|이사\s*온|손\s*없는|내일|모레|주말|오늘|이번|다음|지난|작년|올해|20\d\d|전기|대표|이사회"


def season(q, data):
    """「이사 비수기가 언제야」 「이사 제일 많이 하는 달」 「2월에 이사 많이 해?」. 다섯 해의 달마다 이사한 사람을 평균해 줄을 세운다."""
    if data.live is None or not re.search(SEASON, q) or re.search(NO_SEASON, q):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    each = d.get("달마다")
    if not each:
        return None
    ys = sorted(each)
    v = {m + 1: sum(each[y][m] for y in ys) / len(ys) for m in range(12)}
    order, mean = sorted(v, key=v.get, reverse=True), sum(v.values()) / 12
    top, low, say = order[0], order[-1], lambda m: f"{m}월({v[m] / 1e4:.1f}만 명)"
    one = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    few = re.search(r"비수기|비성수기|적|한가|덜|싸|저렴|좋", q)
    most, least = f"이사하는 사람이 가장 많은 달은 {say(top)}입니다. 그다음은 {', '.join(map(say, order[1:3]))}입니다. ", f"이사하는 사람이 가장 적은 달은 {say(low)}입니다. 그다음은 {', '.join(map(say, order[:-1][::-1][:2]))}입니다. "
    if one:
        m = int(one[1])
        gap, n = (v[m] / mean - 1) * 100, order.index(m) + 1
        text = f"{m}월에 이사하는 사람은 한 달 평균{'과 비슷합니다' if abs(gap) < 2 else f'보다 {abs(gap):.0f}% {'많' if gap > 0 else '적'}습니다'}. {v[m] / 1e4:.1f}만 명으로 열두 달 가운데 {'가장 많습니다' if n == 1 else '가장 적습니다' if n == 12 else f'{n}번째로 많습니다'}. " + (f"그다음은 {', '.join(map(say, order[1:3]))}이고, 가장 적은 달은 {say(low)}입니다. " if n == 1 else most)
    else:
        text = least + most if few else most + least
    text += f"{ys[0]}년부터 {ys[-1]}년까지 {len(ys)}년을 평균한 수입니다. " + ("이사 비용이 달마다 얼마나 다른지는 자료가 없어, 값이 싼 달이 아니라 사람이 덜 몰리는 달입니다. " if re.search(r"싸|저렴|비싸|비싼", q) else "")
    text = ("달마다의 수는 전국만 담아 두어 전국으로 답합니다. " if data.town is not None and asked(data.town, q) != [] else "") + text
    text += "주소를 옮겼다고 신고한 달로 센 수라 실제로 짐을 옮긴 날과는 며칠 다를 수 있습니다."
    lines = _table(["달", "이사한 사람", "한 달 평균과 비교"], [(f"{m}월", f"{v[m]:,.0f}명", f"{(v[m] / mean - 1) * 100:+.0f}%") for m in range(1, 13)])
    return out(text, f"달마다 이사한 사람, {ys[0]}~{ys[-1]}년 평균", lines, [_bar("달마다 이사한 사람", "만 명", [(f"{m}월", round(v[m] / 1e4, 1)) for m in range(1, 13)])],
               ["이사 제일 많이 하는 달은?", "사람들이 제일 많이 이사 온 도시는?", "서울 떠나는 사람 어디로 가?"])


def reply(q, data, today):
    if r := season(q, data):
        return r
    if data.live is None or data.town is None or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}", q):
        return None
    come, leave, go = (bool(re.search(p, q)) for p in (IN, OUT, GO))
    if not (come or leave or go) or not re.search(SAY, q):
        return None
    got = asked(data.town, q)
    if got is None and not OLD.search(q):
        m = re.search(r"(?<![가-힣])([가-힣]{1,2}[구군])(?![가-힣])", q)
        return _no(f"이름이 같은 곳이 여럿입니다. 시나 도 이름을 함께 적어 주세요. 예: 「부산 {m[1]} 떠나는 사람 많아?」") if m else None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    at, ys = d["값"], d["해"]
    names, tell, sides = spots(data.town, q, {k: v for k, v in at.items() if v.get("해")}, ys[-1]) or (None, "", [])
    if names is None:
        return None
    sides = [SIDES.get(s, s) for s in sides]
    where = [*names, *sides]
    time = span(d, today, q)
    if time is None:
        return _no(f"이사한 사람 수는 {ys[0]}년부터 있습니다.") | {"예시": ASKS}
    t, head, exact, late = time
    if re.search(r"청년|젊은|\d0대|노인|어르신|아이|학생|신혼", q):
        late = "나이대마다 나눈 값은 없어 모든 나이로 답합니다. " + late
    m = re.search(r"(?:어느|무슨|어떤|[은는한른던난간온된]|제일|가장|많은|심한)\s*(시도|구|군|시|동네|동|도시)(?=[은는이가에의\s?.!]|$)", q)
    unit = "시도" if re.search(r"시도(?![가-힣])", q) and not re.search(UNIT, q) else m[1] if m else ""
    if len(sides) == 2 and not names and re.search(FLOW_TO, q):
        return inside(d, *sorted(sides, key=q.find), tell)
    if len(where) == 2 and re.search(r"에서", q) and re.search(r"으?로(?=\s|$)", q):
        order = sorted(where, key=lambda k: q.find(k.split()[-1].rstrip("구시군도") if len(k.split()[-1]) > 2 else k.split()[-1]))
        a = re.search(r"([가-힣]+?)\s*에서", q)
        if a and a[1].rstrip("도시구군") and not order[0].split()[-1].startswith(a[1][:2]):
            order.reverse()
        return pair(d, *order, tell)
    if len(where) > 1:
        return both(d, where, t, head, exact, tell + late, leave) if len(where) == 2 else None
    rank = bool(re.search(rf"{TOP}|많|심|순위|몰리|몰려|(?<![가-힣])더\s|(?:떠나|나가|오|들어오|유입되|유출되)는\s*(?:{PLACE}|[구군시](?![가-힣]))", q) and (re.search(PLACE, q) or unit))
    if where:
        k = where[0]
        if re.search(FLOW_FROM, q) and (come or go or re.search(r"왔|온\s", q)):
            return flow(d, k, False, tell)
        if re.search(FLOW_TO, q) or rank and unit not in ("구", "군") and re.search(rf"{re.escape(k.split()[-1][:2])}\S*\s*(?:에서|사람|을|를)", q) and (go or leave) and not re.search(r"떠나는\s*사람|나가는\s*사람|나간\s*사람|떠난\s*사람|빠져", q):
            return flow(d, k, True, tell)
        if rank and not names:
            return ranking(q, d, t, head, exact, tell + late, k, unit, leave) if k != "세종" else one(d, k, t, head, exact, tell + late, 0)
        far = re.search(r"(?<!\d)(\d{1,2})\s*년\s*(?:간|동안|사이|새)", q)
        return one(d, k, t, head, exact, tell + late, max(int(far[1]), 3) if far else 0)
    if re.search(r"[가-힣]{2,}(?:에서|로)\s", re.sub(r"어디\S*|사람\S*|지역\S*|전국\S*|우리\s*나라\S*|새로|주로|실제로|최근\S*", "", q)):  # 모르는 곳
        return None
    if rank:
        return ranking(q, d, t, head, exact, late, "", unit, leave)
    return nation(d, t, head, exact, late, q) if go or re.search(r"몇|얼마", q) else None
