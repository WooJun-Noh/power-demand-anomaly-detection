"""「새벽에 석탄발전 얼마나 돌려?」 「주말에 석탄 덜 써?」 「가스 발전은 몇 시에 제일 많아?」처럼 하루의 한때, 평일과 주말로 나누어 물은 발전원.

기간은 planner가 고른 것(말하지 않으면 최근 4주)을 그대로 쓴다. 앞날의 예상은 gen_ahead.py가, 나누지 않은 물음은 planner와 fuel.py가 답하므로 그런 질문에는 None을 돌려준다.
"""

import re

from .analyses import WD, HOUR, PART, PARTS, _slice, asked_hour, workdays
from .left import lead, power_left
from .narrator import FUEL
from .planner import RulePlanner, check

NAMES = r"발전원|발전량|원자력|원전|석탄|유연탄|국내탄|가스|LNG|수력|신재생|재생에너지|태양광"
WHAT = r"(?:무엇|뭐|뭘|무얼|어떤\s*(?:걸|것|발전))\s*(?:으로|로)"
OTHER = r"주가|주식|종목|관련주|요금|가격|도매|SMP|smp|(?:가스|석탄|기름)\s*(?:비(?!중|율)|값)|도시\s*가스|가스공사|전기\s*(?:차|세|료)|미세|설치|보일러|공사|배출권|깨끗|친환경|탄소|기온|날씨"
AHEAD = r"내일|모레|글피|다음\s*주|앞으로|예상|예측|전망|까(?:요)?(?=$|[\s?.!])"
EACH = r"시간대(?:별|마다)?|시간별|시간마다|몇\s*시(?:에|쯤|에서|가|부터)?\s*(?:(?:제일|가장)\s*)?(?:많|적|높|낮|줄|늘)|(?:제일|가장)\s*(?:많|적|높|낮)\S*\s*(?:(?:나오|만드|만들|돌리|도|쓰)는\s*)?(?:시간|때)(?!\S*\s*(?:얼마))"
LONG = r"(?:하루(?:에|에는)?\s*)?몇\s*시간(?:이나|쯤|정도|동안|씩)?"  # 「태양광 하루에 몇 시간이나 나와?」
PAST = r"[왔었았였렸돌]던|나온|만든|돌린|나왔|많았|적았|높았|낮았"
DAY = r"([월화수목금토일])요일(?:에는|에도|에|은|이|과|와|이랑|랑|하고|보다|의)?"
WEEK = r"(?:주말|평일|주중)(?:에는|에도|에|은|이|과|와|이랑|랑|하고|보다|의)?"
CREDIT = "출처: 한국전력거래소"
OWN = " 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."


def _un(w):
    return w + ("은" if (ord(w[-1]) - 0xAC00) % 28 else "는")


def _i(w):
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")


def _gwa(w):
    return w + ("과" if (ord(w[-1]) - 0xAC00) % 28 else "와")


def _slots(q):
    """질문이 말한 때들 [(이름, 시각 목록)]. 「새벽 3시」는 하나, 「낮이랑 밤」은 둘."""
    if (h := asked_hour(q)) is not None:
        return [(f"{h}시", [h])]
    if HOUR.search(q):
        return []
    names = ["낮" if m[1].endswith("낮") else m[1] + " 시간" * m[1].endswith("근") for m in PART.finditer(q)]
    return [(n, list(range(PARTS[n][0], PARTS[n][1] + 1))) for n in dict.fromkeys(names)]


def _hours(slots):
    return "".join(f" {_un(n)} {hs[0]}시부터 {hs[-1]}시까지로 봤습니다." for n, hs in slots if len(hs) > 1)


def _share(g, names):
    """(평균 출력 MW, 전체에서 차지하는 비중 %)"""
    avg = g.mean().fillna(0)
    return float(avg[names].sum()), float(avg[names].sum() / avg.sum() * 100)


def _gap(a, b):
    return f"보다 {abs(a / b - 1) * 100:.1f}% {'많고' if a > b else '적고'}" if a < 2 * b else f"의 {a / b:.1f}배이고"


def _within(k, one, day, name, mean="평균 "):
    """한 발전원의 한때를 하루 전체와 비교한 문장. 물은 때의 값을 먼저 말한다."""
    (v, p), (w, r) = one, day
    if v < 1:
        return f"{name}에는 {_i(k)} 나오지 않습니다. 하루 전체로는 평균 {w:,.0f}MW가 나오고, 전체 발전량의 {r:.1f}%입니다."
    d = round(p, 1) - round(r, 1)
    amount = "발전량은 거의 같고" if abs(v / w - 1) < .01 else f"발전량은 하루 평균{_gap(v, w)}"
    share = "비중은 같습니다" if abs(d) < .05 else f"비중은 {abs(d):.1f}%포인트 {'높습니다' if d > 0 else '낮습니다'}"
    return f"{name}에 {_un(k)} {mean}{v:,.0f}MW로 전체 발전량의 {p:.1f}%입니다. 하루를 통틀어 본 값({w:,.0f}MW, {r:.1f}%)과 비교하면 {amount}, {share}."


def _against(k, one, two, name, other):
    """한 발전원을 두 때로 비교한 문장. one · two는 (출력, 비중)."""
    (v, p), (w, r) = one, two
    if v < 1 or w < 1:
        none, some, amount, share = (name, other, w, r) if v < w else (other, name, v, p)
        return f"{none}에는 {_i(k)} 나오지 않습니다. {some}에는 평균 {amount:,.0f}MW가 나오고, 전체의 {share:.1f}%입니다."
    near, d = abs(v / w - 1) < .01, round(p, 1) - round(r, 1)
    share = "비중은 같습니다" if abs(d) < .05 else f"비중은 {abs(d):.1f}%포인트 {'높습니다' if d > 0 else '낮습니다'}"
    head = f"{k} 발전량은 {name}에도 {_gwa(other)} 거의 같고, {share}." if near else f"{k} 발전량은 {_i(name)} {other}{_gap(v, w)}, {share}."
    return f"{head} {_un(name)} 평균 {v:,.0f}MW로 전체의 {p:.1f}%, {_un(other)} {w:,.0f}MW로 {r:.1f}%입니다."


PICK = r"중에|중에서|둘\s*중|뭐가|뭐\s*가|무엇이|어느\s*(?:게|것|쪽)|어떤\s*게|(?:원자력|원전|석탄|가스|LNG|태양광|수력)\s*보다"


def _pick(g, said, name):
    """「밤에 석탄이랑 가스 중에 뭐가 더 많아」. 어느 쪽이 많은지부터."""
    (a, (v, p)), (b, (w, r)) = sorted(((k, _share(g, ns)) for k, ns in said), key=lambda x: -x[1][0])
    if w < 1:
        return f"{name}에는 {_i(b)} 나오지 않아 {_i(a)} 더 많습니다. {_un(a)} 평균 {v:,.0f}MW로 전체 발전량의 {p:.1f}%입니다."
    head = f"{name}에는 {_i(a)} {b}보다 많습니다" if v / w >= 1.01 else f"{name}에는 {_gwa(a)} {_i(b)} 거의 같습니다"
    return f"{head}. {_un(a)} 평균 {v:,.0f}MW로 전체 발전량의 {p:.1f}%, {_un(b)} {w:,.0f}MW로 {r:.1f}%입니다."


def _pie(g, name):
    """무엇으로 만들었는지. 많은 것 셋과 태양광."""
    v = {k: _share(g, names) for k, (_, names) in FUEL.items()}
    top = sorted(v, key=lambda k: -v[k][0])
    text = f"{name}에 전기를 가장 많이 만든 것은 {top[0]}으로, 전체의 {v[top[0]][1]:.1f}%입니다. 그다음은 {', '.join(f'{k}({v[k][1]:.1f}%)' for k in top[1:3])}입니다."
    text = text.replace(f"{top[0]}으로", f"{top[0]}{'으로' if (ord(top[0][-1]) - 0xAC00) % 28 else '로'}")
    return text + (f" 태양광은 {v['태양광'][1]:.1f}%입니다." if "태양광" not in top[:3] and v["태양광"][0] >= 1 else "")


def _best(k, by, few):
    """몇 시에 가장 많은지. by는 시각마다의 평균 출력."""
    zero = [h for h in by.index if by[h] < 1]
    if k == "태양광" and few:
        return f"태양광은 해가 없는 {len(zero)}시간 동안 나오지 않습니다. 가장 많이 나오는 때는 {by.idxmax()}시(평균 {by.max():,.0f}MW)입니다."
    if by.max() / max(by.min(), 1) < 1.02:
        return f"{_un(k)} 하루 내내 거의 일정하게 나옵니다. 가장 많은 {by.idxmax()}시가 평균 {by.max():,.0f}MW, 가장 적은 {by.idxmin()}시가 {by.min():,.0f}MW입니다."
    hi, lo = (by.idxmin(), by.idxmax()) if few else (by.idxmax(), by.idxmin())
    text = f"{_un(k)} {hi}시에 평균 {by[hi]:,.0f}MW로 가장 {'적게' if few else '많이'} 나옵니다."
    return text + (" 해가 없는 밤에는 나오지 않습니다." if k == "태양광" else f" 가장 {'많은' if few else '적은'} 때는 {lo}시({by[lo]:,.0f}MW)입니다.")


def _long(by):
    """태양광이 하루에 몇 시간 나오는지. 새벽과 저녁의 어스름에 조금 나오는 것은 넣지 않는다."""
    on, half = [h for h in by.index if by[h] >= by.max() * .01], [h for h in by.index if by[h] >= by.max() / 2]
    return (f"태양광은 하루에 {len(on)}시간쯤, {on[0]}시부터 {on[-1]}시까지 나옵니다. 가장 많은 {by.idxmax()}시(평균 {by.max():,.0f}MW)의 절반이 넘게 나오는 것은 {half[0]}시부터 {half[-1]}시까지 {len(half)}시간입니다.")


def reply(question, data, today):
    """한때나 평일 · 주말로 나누어 물은 발전원이면 답 dict, 아니면 None."""
    if not re.search(rf"{NAMES}|{WHAT}", question) or re.search(rf"{OTHER}|{AHEAD}", question):
        return None
    bare = re.sub(r"(?:이번|지난|저번)\s*주말", " ", question)  # 며칠을 가리키는 주말은 planner가 날짜로 읽는다
    said = [(k, names) for k, (pat, names) in FUEL.items() if re.search(pat, question)]
    slots, week, day = _slots(question), re.search(WEEK, bare), None
    if len(d := {m[1] for m in re.finditer(DAY, question)}) == 1 and not re.search(rf"{PAST}|이번|지난|저번|[썼했]|\d\s*일", question):  # 「토요일에 가스 발전 줄어?」는 지난 토요일이 아니라 늘 그런지를 묻는 말이다
        day = d.pop()
    long = [k for k, _ in said] == ["태양광"] and re.search(LONG, question)
    each = long or re.search(EACH, question) and not re.search(PAST, question) and not slots
    if not (slots or week or day or each) or len(slots) > 2 or (week or day) and (len(slots) > 1 or each) or each and len(said) > 1 or len(said) > 3:
        return None
    rest = re.sub(rf"{WEEK}|{DAY}" if day else WEEK, " ", question) if week or day else question
    rest = re.sub(HOUR if asked_hour(question) is not None else PART, " ", rest)
    rest = re.sub(rf"{LONG}\S*|{EACH}\S*", " ", rest) if each else rest
    rest = re.sub(r"(?<!\S)(?:에는|에도|에|엔|은|이|과|와|이랑|랑|하고|보다|의|때|시간|길|까지)(?=\s)|비교\S*|차이\S*", " ", rest)
    name = said[0][0] if said else "발전원"
    plan = RulePlanner().plan(" ".join(rest.split()) if said else f"{' '.join(re.sub(rf'{WHAT}.*|전기|전력', ' ', rest).split())} 발전원별 비중", data, today)
    steps = check(plan, data)[0] if plan["답할_수_있음"] else []
    if len(steps) != 1 or steps[0]["종류"] != "발전원":
        return None
    a, b = steps[0]["시작"], steps[0]["끝"]
    g = _slice(data.gen, a, b).dropna(how="all")
    if g.empty or (week or day) and (b - a).days < 6:
        return None
    a, b = g.index[0].date(), g.index[-1].date()
    span = f"{a}~{b}" if a != b else str(a)
    front = lead([w for w in power_left(" ".join(rest.split()), ["발전원"]) if w not in ("비교", "차이")]) + plan.get("앞말", "")
    by = g.groupby(g.index.hour)
    note = ""
    if each:
        if not said:
            top = {h: max(FUEL, key=lambda k: _share(x, FUEL[k][1])[0]) for h, x in by}
            low = by.apply(lambda x: _share(x, ["유연탄", "국내탄", "가스"])[1])
            text = f"석탄과 가스의 비중은 {low.idxmin()}시에 {low.min():.1f}%로 가장 낮고, {low.idxmax()}시에 {low.max():.1f}%로 가장 높습니다. "
            text += f"{'어느 시각에나' if len(set(top.values())) == 1 else '대개'} 가장 많이 만드는 것은 {max(set(top.values()), key=list(top.values()).count)}입니다. 태양광은 {by['태양광'].mean().idxmax()}시에 가장 많이 나옵니다."
        else:
            text = _long(by[said[0][1]].mean().sum(axis=1)) if long else _best(name, by[said[0][1]].mean().sum(axis=1), re.search(r"적|낮|줄", re.search(EACH, question)[0]))
    elif week or day:
        if slots:  # 「토요일 낮에」. 그때만 남기고 비교한다
            g = g[g.index.hour.isin(slots[0][1])]
        work, off = workdays(g.index), g.index.dayofweek >= 5
        when = f" {slots[0][0]}" if slots else ""
        if day:
            mine = g.index.dayofweek == WD.index(day)
            if day not in "토일":  # 평일인 요일은 공휴일을 빼고, 나머지 평일과 비교한다
                mine = mine & work
            one, two = (f"{day}요일{when}", mine), (f"{'평일' if day in '토일' else '다른 평일'}{when}", work & ~mine)
        else:
            one, two = (f"주말{when}", off), (f"평일{when}", work)
            if "주말" not in question or re.search(r"주말\S*\s*보다", question):
                one, two = two, one
        if not one[1].any() or not two[1].any():
            return None
        other_side = not (len(said) == 2 and re.search(PICK, question))  # 둘 중 무엇이 많은지는 그때만 보고 답한다
        text = _pick(g[one[1]], said, one[0]) if not other_side else " ".join(_against(k, _share(g[one[1]], n), _share(g[two[1]], n), one[0], two[0]) for k, n in said) if said else f"{_pie(g[one[1]], one[0])} {_pie(g[two[1]], two[0])}"
        note = _hours(slots) + (" 평일에서는 공휴일을 뺐습니다." if other_side else "")
    else:
        at = [(n, g[g.index.hour.isin(hs)]) for n, hs in slots]
        if any(x.empty for _, x in at):
            return None
        if len(at) == 2 and re.search(rf"{at[0][0].split()[0]}\S*\s*보다", question):  # 「낮보다 밤에 더」의 앞세울 쪽은 밤이다
            at = at[::-1]
        if not said:
            text = " ".join(_pie(x, n) for n, x in at)
        elif len(at) == 1 and len(said) == 2 and re.search(PICK, question):
            text = _pick(at[0][1], said, at[0][0])
        elif len(at) == 2:
            text = " ".join(_against(k, _share(at[0][1], ns), _share(at[1][1], ns), at[0][0], at[1][0]) for k, ns in said)
        else:
            text = " ".join(_within(k, _share(at[0][1], ns), _share(g, ns), at[0][0], "평균 " if len(at[0][1]) > 1 else "") for k, ns in said)
        note = _hours(slots)
    text += f" {span}의 발전량으로 계산했습니다.{note}"
    if re.search(r"신재생|재생에너지", question):
        text += " 이 자료의 신재생에는 태양광이 들어 있지 않습니다."
    if any(k == "태양광" for k, _ in said):
        text += OWN
    # 그림은 시각마다(평일 · 주말을 물었으면 둘을 나란히)
    show = said or [(k, FUEL[k][1]) for k in ("석탄", "원자력", "가스", "태양광")]
    x = [f"{h}시" for h in range(24)]
    hourly = lambda d, ns: [round(float(v)) for v in d[ns].groupby(d.index.hour).mean().sum(axis=1).reindex(range(24)).fillna(0)]  # noqa: E731
    lines = [{"이름": f"{k} {n}", "y": hourly(g[m], ns)} for k, ns in show[:1] for n, m in (one, two)] if (week or day) and said else [{"이름": k, "y": hourly(g, ns)} for k, ns in show]
    x, lines = (x, lines) if not (slots and (week or day)) else ([f"{h}시" for h in slots[0][1]], [v | {"y": [v["y"][h] for h in slots[0][1]]} for v in lines])  # 그때만 남겼으면 나머지 시각은 0이 아니라 없는 값이다
    chart = {"꼴": "선", "제목": f"시각마다 평균 {show[0][0] if len(said) == 1 else '발전원별'} 발전량", "단위": "MW", "x": x, "값": lines}
    return {"됨": True, "답": front + text, "읽은 뜻": f"{', '.join(k for k, _ in said) or '발전원'}, {f'{one[0]}과 {two[0]}' if week or day else '시각마다' if each else ' · '.join(n for n, _ in slots)}, {span}", "메모": [CREDIT], "줄": [],
            "그래프": [chart], "예시": ["전기 언제 쓰면 깨끗해?", "주말에 석탄 덜 써?", "태양광은 몇 시에 제일 많이 나와?"]}
