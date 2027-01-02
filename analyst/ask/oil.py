"""「부평구에서 제일 싼 주유소」 「휘발유 요즘 얼마야」 「기름값 지난달보다 내렸어?」에 답한다.

값은 oil/build.py가 하루 한 번 받는 한국석유공사 오피넷의 것(ask/oil.json)이고, 물을 때 받는다(live.Missing).
싼 주유소는 시군구마다 휘발유 스무 곳, 시도마다 경유 스무 곳까지 있다. 지난 값은 전국 평균만 있다. 맞는 질문이 아니면 None을 돌려준다.
"""

import calendar
import re
from datetime import date, timedelta

from .facts import asked
from .money import _bar, _ga, _no, _table
from .town import eun

SHEET = "ask/oil.json"
CREDIT = "한국석유공사 오피넷"
WAIT = "기름값 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
KINDS = ["휘발유", "경유", "등유", "LPG", "고급휘발유"]
SAID = [("고급휘발유", r"고급\s*(?:휘발유|유)|고급유"), ("경유", r"(?<![가-힣])경유(?!지)|디젤"), ("등유", r"등유"), ("LPG", r"(?i:lpg)|엘피지|부탄"), ("휘발유", r"휘발유|가솔린")]
OIL = r"휘발유|(?<![가-힣])기름\s*(?:을\s*)?(?:가득|만땅|풀로)|가솔린|디젤(?!\s*(?:차|엔진))|(?<![가-힣])기름\s*(?:을\s*)?\d+\s*만\s*원|(?<![가-힣])경유(?!지)|기름\s*값|기름\s*(?:가격|시세|얼마)|주유비|유류비|(?:등유|(?i:lpg)|엘피지)\s*(?:값|가격|얼마|시세|요즘|제일|가장|싼|비싼)|(?<![가-힣])기름\s*(?:(?:제일|가장|좀|어디(?:가|서|에서)?|어느\s*(?:동네|지역|구|시)(?:가|에서)?)\s*)*(?:싼|싸|비싼|비싸|넣)"
CHEAP_SHOP = r"(?:싼|저렴한|비싼|싸게\s*파는)\s*(?:데|곳|집)?\s*주유소|주유소\S*\s*(?:[가-힣]+\s+)?(?:(?:제일|가장|어디가|어디|중에|중에서|요즘)\s*)*(?:싼|싸|저렴|비싼|비싸|가격|얼마)|주유소\s*(?:추천|어디)|주유소[^?]*(?:싼|싸|저렴|비싸)"
OTHER = r"전기|전력|수요|SMP|smp|도매|집값|아파트|코스피|주가|관계|상관|인구|날씨|기온|환율|몇\s*(?:곳|개)|많은|발전|연비|유류세|세금"
STOP = r"주유소|주유|어디\S*\s*(?:서|에서)?\s*(?:넣|채우)"
LOW = r"(?<!비)[싸쌌싼]|저렴|낮|최저"
HIGH = r"비[싸쌌싼]|높|최고"
TOP = r"제일|가장|젤|순위|최고|최저|어디|어느"
ASKS = ["부평구에서 제일 싼 주유소는?", "휘발유 요즘 얼마야?", "기름값 지난달보다 내렸어?"]


def _out(text, read, lines=(), charts=(), asks=ASKS):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def won(v):
    return f"{v:,.0f}원"


def md(text):
    d = date.fromisoformat(text)
    return f"{d.month}월 {d.day}일"


def gap(v, more="비쌉니다", less="쌉니다"):
    return f"{abs(v):,.0f}원 {more if v > 0 else less}" if abs(v) >= .5 else None


def keys(town, rows):
    """동네 표의 줄들이 든 시군구의 오피넷 이름. 「경기 수원시」처럼 구가 있는 시는 시까지, 세종은 「세종 세종시」."""
    t = town.t.loc[sorted(rows)]
    return sorted({f"{s} {(g.split() or ['세종시'])[0]}" for s, g in zip(t["시도"], t["시군구"])})


def average(s, town, p, i):
    """한 곳의 (평균값, 어떻게 낸 값인지). 광주처럼 오피넷이 따로 내지 않는 곳은 구 평균의 평균이다."""
    name, level, rows = p
    day, side = list(s["시도"].items())[-1] if s.get("시도") else ("", {})
    if level == "나라":
        return round(list(s["나라"].values())[-1][i] or 0) or None, ""
    if level == "시도" and name in side and rows == frozenset(town.t.index[town.t["시도"] == name]):
        return round(side[name][i] or 0) or None, ""
    ks = keys(town, rows)
    v = [s["시군구"][k]["값"][i] for k in ks if k in s["시군구"] and s["시군구"][k]["값"][i]]
    return (round(sum(v) / len(v)), f"{name} 값은 시군구 {len(v)}곳 평균값을 다시 평균한 것입니다. " if len(v) > 1 else "") if v else (None, "")


def shops(s, town, p, kind):
    """그곳의 싼 주유소 [값, 상호, 주소, 동, 시군구, 받은 날]. 경유는 시도에서 싼 스무 곳 안에서만 고른다."""
    name, level, rows = p
    ks = keys(town, rows) if level != "나라" else list(s["휘발유"])
    out = []
    if kind == "휘발유":
        for k in ks:
            if got := s["휘발유"].get(k):
                out += [[*x, k, got["날"]] for x in got["곳"]]
    else:
        for side, got in s["경유"].items():
            out += [[*x[:4], f"{side} {x[4]}", got["날"]] for x in got["곳"] if f"{side} {x[4]}" in ks]
    return sorted(out, key=lambda x: (x[0], x[1]))


HIGHWAY = re.compile(r"\((?!주\)|유\)|합\))[가-힣]+\)\s*주유소|방향\)|방향$|만남의광장")


def on_highway(name, address):
    """고속도로를 달리는 사람만 들를 수 있는 주유소인지. 주소에 안 적힌 곳도 있어, 「이천(하남)주유소」처럼 가는 쪽을 적은 이름으로도 가린다. 서울 원지동의 만남의광장은 경부고속도로 부산 쪽 휴게소인데 주소에는 시내 길 이름만 있다."""
    return "고속도로" in (address or "") or bool(HIGHWAY.search(name))


def cheapest(q, s, town, p, kind):
    name, level, rows = p
    front = ""
    got = shops(s, town, p, kind)
    i = KINDS.index(kind)
    if level == "동":
        gu = keys(town, rows)[0]
        stems = {re.sub(r"제?\d[\d·]*(?:가)?동$|[동읍면]$", "", n) for n in town.t.loc[sorted(rows), "동"]}
        near = [x for x in got if any(x[3].startswith(w) for w in stems)]
        if near:
            got = near
            front = f"{gu}에서 {kind} 값이 싼 스무 곳 가운데 {name.split()[-1]}에 있는 주유소로 답합니다. "
        else:
            front = f"{name.split()[-1]}에는 {gu}에서 {kind} 값이 싼 스무 곳에 드는 주유소가 없어 {gu} 전체로 답합니다. "
        name = name if near else gu
        p = (gu, "시군구", rows)
    if not got and kind == "경유":  # 시도의 싼 스무 곳에 들지 못한 시군구
        sides = {k.split()[0] for k in keys(town, rows)}
        mean, _ = average(s, town, p, i)
        wide = sorted(([*x[:4], f"{d} {x[4]}", s["경유"][d]["날"]] for d in sides if d in s["경유"] for x in s["경유"][d]["곳"]), key=lambda x: (x[0], x[1]))
        if not wide:
            return _no(WAIT)
        front = f"경유는 시도마다 싼 스무 곳만 받는데 {name}에는 거기 드는 주유소가 없어{f'(평균 {won(mean)})' if mean else ''} {'·'.join(sorted(sides))} 전체로 답합니다. "
        got, name, p = wide, "·".join(sorted(sides)), ("·".join(sorted(sides)), "시도", frozenset(town.t.index[town.t["시도"].isin(sides)]))
    if not got:
        return _no(f"{name}의 싼 주유소는 아직 받지 못했습니다. 하루에 받을 수 있는 양이 정해져 있어 다음 날 오전에 받습니다.") | {"예시": ASKS}
    road = [x for x in got if on_highway(x[1], x[2])]
    skip = ""
    if road and len(road) < len(got) and "고속도로" not in q:  # 그 길을 달리지 않으면 갈 수 없는 곳을 첫째로 권하지 않는다
        got = [x for x in got if x not in road]
        if road[0][0] <= got[0][0]:
            skip = f"고속도로에서만 들어갈 수 있는 주유소는 빼고 답했습니다. 그 가운데 가장 싼 곳은 {road[0][1]}({won(road[0][0])})입니다. "
    elif road and "고속도로" not in q:
        skip = "다만 고속도로를 달리는 쪽에서만 들어갈 수 있는 주유소입니다. "
    best = [x for x in got if x[0] == got[0][0]]
    mean, _ = average(s, town, p, i)
    many = len({x[4] for x in got}) > 1
    area = lambda x: x[4] if len({y[4].split()[0] for y in got}) > 1 else x[4].split(" ", 1)[1]  # noqa: E731
    where = lambda x: f"{area(x)}의 {x[1]}" if many else x[1]  # noqa: E731
    first = where(best[0]) if len(best) == 1 else f"{', '.join(where(x) for x in best[:2])}{f' 등 {len(best)}곳' if len(best) > 2 else ' 두 곳'}"
    text = f"{front}{name}에서 {_ga(kind)} 가장 싼 주유소는 {first}입니다. 1리터에 {won(best[0][0])}"
    base = "전국" if p[1] == "나라" else p[0]
    text += f"으로 {base} 평균({won(mean)})보다 {won(mean - best[0][0])} 쌉니다. " if mean and mean - best[0][0] >= .5 else "입니다. "
    lack = [k for k in (keys(town, rows) if p[1] != "나라" else s["시군구"]) if k not in s["휘발유"]] if kind == "휘발유" else []
    text += f"{', '.join(lack) if len(lack) < 3 else f'시군구 {len(lack)}곳'}의 주유소는 아직 받지 못해 빠져 있습니다. " if lack else ""
    text += skip + f"{md(min(x[5] for x in got[:10]))}에 받은 값이라, 가시기 전에 오피넷에서 지금 가격을 확인해 보세요."
    lines = _table(["주유소", kind, "주소"], [(x[1], won(x[0]), f"{area(x)} {x[2]}" if many else x[2]) for x in got[:10]])
    return _out(text, f"{name}에서 {kind} 값이 싼 주유소", lines, asks=[f"{p[0]} 기름값 평균은?" if p[1] != "나라" else ASKS[1], ASKS[2]])


def back(today, q, last):
    """질문이 말한 지난 때 [(부르는 말, 그때의 날들)]. 지난달은 한 달 평균, 한 달 전은 그날."""
    def month(y, m):
        n = calendar.monthrange(y, m)[1]
        return [str(date(y, m, d)) for d in range(1, n + 1) if date(y, m, d) <= today]

    def before(n):  # n달 전 같은 날
        k = last.year * 12 + last.month - 1 - n
        return date(k // 12, k % 12 + 1, min(last.day, calendar.monthrange(k // 12, k % 12 + 1)[1]))
    one = lambda d: [str(d)]  # noqa: E731
    if m := re.search(r"(?:(20\d\d)\s*년|(작년|지난해)|(재작년)|(올해))\s*(\d{1,2})\s*월", q):
        y = int(m[1]) if m[1] else today.year - (1 if m[2] else 2 if m[3] else 0)
        return (f"{y}년 {int(m[5])}월", month(y, int(m[5]))) if 1 <= int(m[5]) <= 12 else None
    if m := re.search(r"(?<!\d)(\d{1,2})\s*월(?!\s*\d)", q):
        n = int(m[1])
        y = today.year - (n > today.month)
        return (f"{y}년 {n}월", month(y, n)) if 1 <= n <= 12 else None
    if m := re.search(r"(\d+|한|두|세|석|네|넉|여섯)\s*(?:달|개월)\s*(?:전|동안|새|사이|간(?=\s))", q):
        n = {"한": 1, "두": 2, "세": 3, "석": 3, "네": 4, "넉": 4, "여섯": 6}.get(m[1]) or int(m[1])
        return "한 달 전" if n == 1 else f"{n}달 전", one(before(n))
    if m := re.search(r"(\d+|한|일|두|이)\s*(?:주일?|주)\s*(?:전|동안|새|사이|간(?=\s))", q):
        n = {"한": 1, "일": 1, "두": 2, "이": 2}.get(m[1]) or int(m[1])
        return "한 주 전" if n == 1 else f"{n}주 전", one(last - timedelta(days=7 * n))
    if re.search(r"어제", q):
        return "어제", one(today - timedelta(days=1))
    if re.search(r"지난\s*주|저번\s*주", q):
        start = today - timedelta(days=today.weekday() + 7)
        return "지난주", [str(start + timedelta(days=i)) for i in range(7)]
    if re.search(r"지난\s*달|저번\s*달|전달", q):
        end = today.replace(day=1) - timedelta(days=1)
        return "지난달", month(end.year, end.month)
    if m := re.search(r"(\d+|일|한)\s*(?:년|해)\s*전", q):
        n = {"일": 1, "한": 1}.get(m[1]) or int(m[1])
        return "1년 전" if n == 1 else f"{n}년 전", one(before(12 * n))
    if re.search(r"(?:작년|지난해)\s*(?:이맘때|이때|오늘|보다|에\s*비해|(?:이랑|랑|하고|과|와)\s)", q):  # 한 해 평균이 아니라 꼭 한 해 전과 비교한다
        return "1년 전", one(before(12))
    if re.search(r"올해", q) and re.search(r"올랐|내렸|변|올라|내려|떨어|싸졌", q):
        return "올해 초", [str(date(today.year, 1, d)) for d in range(1, 8)]
    if m := re.search(r"(20\d\d)\s*년?(?:도)?|(재작년)|(작년|지난해)", q):
        y = int(m[1]) if m[1] else today.year - (2 if m[2] else 1)
        return f"{y}년", [str(date(y, 1, 1) + timedelta(days=i)) for i in range(366) if (date(y, 1, 1) + timedelta(days=i)).year == y]
    return None


def mean(s, days, i, need=.8):
    """그날들의 전국 평균. 받아 둔 날이 모자라면 None."""
    v = [s["나라"][d][i] for d in days if d in s["나라"] and s["나라"][d][i]]
    return round(sum(v) / len(v)) if v and len(v) >= len(days) * need else None


def line(s, kinds, since=""):
    days = [d for d in s["나라"] if d >= since]
    days = days[::max(1, len(days) // 180)]  # 여러 해면 점을 솎는다
    return {"꼴": "선", "제목": "전국 주유소 평균값", "단위": "원", "x": days, "값": [{"이름": k, "y": [s["나라"][d][KINDS.index(k)] for d in days]} for k in kinds]}


def solid(s):
    """끊긴 데 없이 이어진 가장 최근 기간의 첫날."""
    days = sorted(s["나라"], reverse=True)
    at = days[0]
    for a, b in zip(days, days[1:]):
        if (date.fromisoformat(a) - date.fromisoformat(b)).days > 2:
            break
        at = b
    return at


def then(q, s, kinds, when, where, today):
    """지난 때와 지금을 비교한다. 지난 값은 전국 평균만 있다."""
    label, days = when
    last = list(s["나라"])[-1]
    front = f"{where}의 지난 값은 없어 전국 평균으로 답합니다. " if where else ""
    rows, say = [], []
    short = label.endswith("월") and days and len(days) < 28 or label == f"{today.year}년"
    for k in kinds:
        i = KINDS.index(k)
        old, now = mean(s, days, i), round(s["나라"][last][i])
        if old is None:
            first = solid(s)
            return _no(f"{label}의 기름값은 아직 자료에 없습니다. 끊기지 않고 이어진 값은 {first[:4]}년 {md(first)}부터 있습니다. 지난 값은 날마다 조금씩 거슬러 채우고 있습니다.") | {"예시": ASKS}
        rows.append((k, won(old), won(now), f"{now - old:+,.0f}원"))
        say.append((k, old, now))
    span = len(days) > 1
    k, old, now = say[0]
    if span and re.search(r"얼마|어땠|평균", q) and not re.search(r"보다|비교|내렸|올랐|내려|올라|싸졌|비싸졌|변", q):
        text = f"{label}에 {eun(k)} 전국 평균 1리터에 {won(old)}이었습니다. " + (f"{eun(say[1][0])} {won(say[1][1])}이었습니다. " if len(say) > 1 else "") + f"지금({md(last)})은 {' · '.join(f'{x[0]} {won(x[2])}' for x in say)}입니다."
    else:
        move = lambda a, b: "거의 그대로입니다" if abs(b - a) < 1 else f"{abs(b - a):,.0f}원 {'올랐습니다' if b > a else '내렸습니다'}"  # noqa: E731
        text = f"{eun(k)} {label}{' 평균' if span else ''}보다 1리터에 {move(old, now)}. {won(old)}에서 {won(now)}이 됐습니다. "
        if won(old) == won(now):  # 「1,794원에서 1,794원이 됐습니다」라고 하던 것
            text = f"{eun(k)} {label}{' 평균' if span else ''}과 거의 같습니다. 1리터에 {won(now)}입니다. ".replace("어제과", "어제와").replace("그제과", "그제와").replace("주과", "주와").replace("해과", "해와")
        if len(say) > 1:
            k2, a, b = say[1]
            text += f"{eun(k2)} {won(a)}에서 {won(b)}으로 {move(a, b)}. "
        text += f"전국 주유소 평균이고 {md(last)} 값까지 봤습니다."
    if short:
        text += f" {label} 값은 {md(max(d for d in days if d in s['나라']))}까지만 들어 있습니다."
    start = max(min(days), solid(s))
    return _out(front + text, f"{label}과 지금의 기름값" if span else f"{label}과 비교한 기름값", _table(["기름", label, "지금", "차이"], rows), [line(s, kinds, start)])


def full_day(x):
    return f"{x[:4]}년 {md(x)}"


def peak(q, s, kind, today):
    """「기름값 제일 비쌌던 때」. 이어서 받아 둔 기간 안에서만 고른다."""
    i, first, front = KINDS.index(kind), solid(s), ""
    v = {d: x[i] for d, x in s["나라"].items() if d >= first and x[i]}
    if m := re.search(r"올해|(20\d\d)\s*년|(작년|지난해)", q):
        y = str(m[1] or today.year - bool(m[2]))
        front = f"{y}년 {md(first)} 앞의 값은 아직 다 받지 못해 그 뒤의 값으로 답합니다. " if first > f"{y}-01-07" and y == first[:4] and int(y) >= today.year - 1 else ""
        if first > f"{y}-01-07" and not front or y > str(today.year):
            return _no(f"{y}년의 기름값은 아직 다 받지 못했습니다. 지금은 {first[:4]}년 {md(first)}부터 있습니다.") | {"예시": ASKS}
        v = {d: x for d, x in v.items() if d.startswith(y)}
        if not v:
            return _no(f"{y}년의 기름값은 아직 나오지 않았습니다. 지금은 {full_day(max(s['나라']))}까지 있습니다.") | {"예시": ASKS}
    low = bool(re.search(LOW, q))
    d = (min if low else max)(v, key=v.get)
    e = (max if low else min)(v, key=v.get)
    full = full_day
    text = (f"{_ga(kind)} 가장 {'쌌던' if low else '비쌌던'} 날은 {full(d)}입니다. 전국 평균이 1리터에 {won(v[d])}이었습니다. 가장 {'비쌌던' if low else '쌌던'} 날은 {full(e)}({won(v[e])})입니다. "
            f"{full(min(v))}부터 {full(max(v))}까지의 값에서 골랐습니다." + ("" if first <= "2021-01-07" or front else " 그 앞의 값은 날마다 조금씩 채우고 있습니다."))
    text = front + text
    if d == min(v) and not re.search(r"-01-0[1-7]$", d):  # 자료의 첫날이 가장 비쌌다면 그 앞이 더 비쌌을 수 있다
        text += f" {md(d)}이 그 첫날이라, 앞서 더 {'쌌던' if low else '비쌌던'} 날이 있었을 수 있습니다."
    return _out(text, f"{_ga(kind)} 가장 {'쌌던' if low else '비쌌던'} 날", [], [line(s, [kind], min(v))])


def passed(q, s, kind, m):
    """「휘발유 1900원 넘은 적 있어?」. 이어서 받아 둔 기간 안에서만 본다."""
    i, first = KINDS.index(kind), solid(s)
    v = {d: x[i] for d, x in s["나라"].items() if d >= first and x[i]}
    n, low = int(m[1].replace(",", "")), bool(re.search(r"아래|밑|이하|깨|떨어|안", m[2]))
    hit = [d for d, x in v.items() if (x < n if low else x > n)]
    full = lambda x: f"{x[:4]}년 {md(x)}"  # noqa: E731
    top = (min if low else max)(v, key=v.get)
    word = "아래로 내려간" if low else "넘은"
    text = (f"전국 평균으로 보면 {kind} 값이 {won(n)}{'' if low else '을'} {word} 날은 {f'{len(hit)}일 있습니다. 마지막은 {full(hit[-1])}입니다' if hit else '없습니다'}. 가장 {'낮' if low else '높'}았던 날은 {full(top)}({won(v[top])})입니다. "
            f"{full(min(v))}부터 {full(max(v))}까지의 값에서 찾았습니다.")
    return _out(text, f"{kind} 값이 {won(n)} {word} 날", [], [line(s, [kind], min(v))])


def crossed(q, s):
    """「경유가 휘발유보다 비싼 적 있어?」. 이어서 받아 둔 기간의 전국 평균에서 찾는다."""
    first = solid(s)
    v = {d: x[1] - x[0] for d, x in s["나라"].items() if d >= first and x[0] and x[1]}
    full = lambda x: f"{x[:4]}년 {md(x)}"  # noqa: E731
    hit, near = [d for d, x in v.items() if x > 0], max(v, key=v.get)
    text = (f"전국 평균으로 보면 경유가 휘발유보다 비싼 날은 {f'{len(hit)}일 있습니다. 마지막은 {full(hit[-1])}입니다' if hit else '없었습니다'}. {full(min(v))}부터 {full(max(v))}까지의 값에서 찾았고, 그 앞의 값은 날마다 조금씩 채우고 있습니다. "
            + (f"차이가 가장 컸던 날은 {full(near)}로, 경유가 {won(v[near])} 비쌌습니다." if hit else f"두 값이 가장 가까웠던 날은 {full(near)}로, 경유가 {won(-v[near])} 쌌습니다."))
    return _out(text, "경유가 휘발유보다 비쌌던 날", [], [line(s, ["휘발유", "경유"], min(v))])


def beyond(q, r, v, name, kind, m):
    """「휘발유 1600원 넘어?」. 지금 평균값이 그 값을 넘는지를 먼저 말한다."""
    n, low = int(m[1].replace(",", "")), bool(re.search(r"아래|밑|이하|깨|떨어|안", m[2]))
    word = "과 같습니다" if v == n else "을 넘습니다" if v > n else "보다 쌉니다" if low else "을 넘지 않습니다"
    return r | {"답": f"{name} 주유소의 {kind} 평균은 1리터에 {won(v)}으로 {won(n)}{word}. " + re.sub(r"^[^.]*입니다\. ", "", r["답"]), "읽은 뜻": f"{name}의 {kind} 값과 {won(n)}"}


def ranked(q, s, town, p, kind, unit):
    """기름값이 싸거나 비싼 시도, 시군구."""
    i, low = KINDS.index(kind), not re.search(HIGH, q)
    if unit == "시도":
        rows = [(k, v[i]) for k, v in list(s["시도"].values())[-1].items() if v[i]]
    else:
        ks = keys(town, p[2]) if p else list(s["시군구"])
        rows = [(k.split(" ", 1)[1] if p and p[1] == "시도" else k, s["시군구"][k]["값"][i]) for k in ks if k in s["시군구"] and s["시군구"][k]["값"][i]]
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: r[1], reverse=not low)
    where = f"{p[0]}에서 " if p else ""
    far = rows[-1]
    text = (f"{where}{kind} 평균값이 가장 {'싼' if low else '비싼'} {'시도' if unit == '시도' else '곳'}은 {rows[0][0]}입니다. 1리터에 {won(rows[0][1])}이고, "
            f"그다음은 {', '.join(f'{k}({won(v)})' for k, v in rows[1:4])}입니다. 가장 {'비싼' if low else '싼'} 곳은 {far[0]}({won(far[1])})입니다. "
            f"{'시도' if unit == '시도' else '시군구'} {len(rows)}곳의 주유소 평균값을 비교했습니다({md(list(s['시도'])[-1])}).").replace("시도은", "시도는")
    best = rows[0][0] if not p else f"{p[0]} {rows[0][0]}"
    return _out(text, f"{where}{_ga(kind)} {'싼' if low else '비싼'} 곳", _table(["지역", kind], [(k, won(v)) for k, v in rows[:20]]), [_bar(f"{kind} 평균값", "원", [(k, round(v)) for k, v in rows[:12]])], [f"{best}에서 제일 싼 주유소는?", ASKS[2]])


def now_price(q, s, town, places, kinds, today):
    said = [k for k in kinds if any(k == n and re.search(pat, q) for n, pat in SAID)] if len(kinds) > 1 else []
    last = list(s["나라"])[-1]
    week = str(date.fromisoformat(last) - timedelta(days=7))
    if len(places) > 1:
        i = KINDS.index(kinds[0])
        got = [(p[0], *average(s, town, p, i)) for p in places]
        if any(v is None for _, v, _ in got):
            return _no(WAIT)
        rows = sorted(got, key=lambda g: g[1])
        diff = rows[-1][1] - rows[0][1]
        text = (f"{eun(rows[0][0])} {rows[-1][0]}보다 {kinds[0]} 값이 1리터에 {won(diff)} 쌉니다. " if diff >= .5 else f"{kinds[0]} 값이 거의 같습니다. ") + ", ".join(f"{n} {won(v)}" for n, v, _ in rows) + f"입니다. {''.join(x[2] for x in rows)}주유소 평균값이고 {md(last)}에 받았습니다."
        table = _table(["지역", *KINDS[:2]], [(p[0], *(won(average(s, town, p, j)[0] or 0) for j in (0, 1))) for p in places])
        return _out(text, f"{'과 '.join([places[0][0]])} 등의 기름값 비교", table, [_bar(f"{kinds[0]} 평균값", "원", [(n, round(v)) for n, v, _ in rows])], [f"{rows[0][0]}에서 제일 싼 주유소는?", ASKS[2]])
    p = places[0] if places else ("전국", "나라", frozenset())
    front = ""
    if p[1] == "동":
        gu = keys(town, p[2])[0]
        front, p = f"평균값은 시군구까지만 있어 {gu} 전체로 답합니다. ", (gu, "시군구", p[2])
    got = [(k, *average(s, town, p, KINDS.index(k))) for k in kinds]
    have = [g for g in got if g[1]]
    if not have:
        return _no(f"{p[0]}의 {kinds[0]} 평균값은 자료에 없습니다.") | {"예시": ASKS}
    nation = [v and round(v) for v in s["나라"][last]]
    text = f"{front}{p[0] if p[1] != '나라' else '전국'} 주유소의 {eun(have[0][0])} 평균 1리터에 {won(have[0][1])}{f', {eun(have[1][0])} {won(have[1][1])}' if len(have) > 1 else ''}입니다. " + have[0][2]
    if len(said) > 1:  # 「경유가 휘발유보다 비싸?」
        a, b = have[0], have[1]
        text = f"{front}{eun(a[0])} {b[0]}보다 1리터에 {gap(a[1] - b[1]) or '비슷합니다. 차이가 1원이 안 됩'}. ".replace("안 됩.", "안 됩니다.") + text[len(front):]
    i = KINDS.index(have[0][0])
    if p[1] != "나라":
        far = gap(have[0][1] - nation[i])
        text += f"{eun(have[0][0])} 전국 평균({won(nation[i])}){f'보다 {far}' if far else '과 같습니다'}. "
    elif week in s["나라"]:
        d = nation[i] - round(s["나라"][week][i])
        text += f"{eun(have[0][0])} 한 주 전보다 {abs(d):,}원 {'올랐습니다' if d > 0 else '내렸습니다'}. " if d else f"{eun(have[0][0])} 한 주 전과 거의 같습니다. "
    text += f"{md(last)}에 받은 값입니다."
    table = _table(["기름", p[0]] + (["전국"] if p[1] != "나라" else []), [(k, won(v)) + ((won(nation[KINDS.index(k)]),) if p[1] != "나라" else ()) for k, v in ((k, average(s, town, p, j)[0]) for j, k in enumerate(KINDS)) if v])
    charts = [line(s, kinds, max(solid(s), str(today - timedelta(days=60))))] if p[1] == "나라" else []
    return _out(text, f"{p[0]}의 기름값", table, charts, [f"{p[0]}에서 제일 싼 주유소는?" if p[1] != "나라" else ASKS[0], ASKS[2]])


def match(q):
    return bool(re.search(OIL, q) or re.search(CHEAP_SHOP, q)) and not re.search(OTHER, q)


def reply(q, data, today):
    if data.live is None or data.town is None or not match(q):
        return None
    s = data.live.get(SHEET)
    if not s or not s.get("나라"):
        return _no(WAIT)
    town = data.town
    places = asked(town, q)
    if places is None:
        return _no("같은 이름의 지역이 여러 도시에 있습니다. 「인천 부평구」처럼 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    where = {k: m.start() for k, pat in SAID if (m := re.search(pat, re.sub(r"고급\s*휘발유", "고급유", q)))}
    said = sorted(where, key=where.get)
    kinds = said or KINDS[:2]
    shop = bool(re.search(STOP, q))
    if re.search(r"내일|모레|앞으로|다음\s*(?:주|달)|내년|전망|예측|(?:오를|내릴|떨어질|비싸질|싸질)까|언제\s*(?:내리|내려|떨어|오르)", q):
        r = now_price(q, s, town, [], kinds, today)
        return _no(f"기름값이 앞으로 오를지 내릴지는 이 자료로 알 수 없습니다. {r['답']}") | {k: r[k] for k in ("줄", "그래프", "예시")}
    if {"휘발유", "경유"} <= set(said) and re.search(r"적(?:이|은)?\s*(?:있|없)|언제|역전", q) and re.search(rf"{HIGH}|{LOW}|비싸|싸|역전", q):
        return crossed(q, s)
    m = re.search(r"(\d[\d,]{2,})\s*원?(?:대|선)?(?:을|를|까지|보다|위로|에|으로)?\s*(넘|돌파|찍|이상|위|아래|밑|이하|깨|떨어)", q)
    if m and re.search(r"적|언제|때|날|있", q):
        return passed(q, s, kinds[0], m)
    if m and len(places) < 2 and not shop and not back(today, q.replace(m[0], " "), date.fromisoformat(list(s["나라"])[-1])):
        p = places[0] if places and places[0][1] != "동" else ("전국", "나라", frozenset())
        r, (v, _) = now_price(q, s, town, places[:1], kinds[:1], today), average(s, town, p, KINDS.index(kinds[0]))
        if r["됨"] and v and not (places and places[0][1] == "동"):
            return beyond(q, r, round(v), p[0], kinds[0], m)
    if (m := re.search(r"(\d+)\s*만\s*원", q)) and re.search(r"몇|얼마", q):
        p = places[0] if places and places[0][1] != "동" else ("전국", "나라", frozenset())
        v = [(k, average(s, town, p, KINDS.index(k))[0]) for k in kinds]
        if all(x for _, x in v):
            return _out(f"{int(m[1])}만 원이면 {', '.join(f'{k} 약 {int(m[1]) * 10000 / x:.1f}리터' for k, x in v)}를 넣을 수 있습니다. {p[0]} 평균값({', '.join(f'{k} {won(x)}' for k, x in v)})으로 계산했습니다. {md(list(s['나라'])[-1])}에 받은 값입니다.", f"{m[1]}만 원으로 넣을 수 있는 기름")
    if (tank := re.search(r"(?<![\d.])(\d{1,3})\s*(?:리터|(?i:l)(?![A-Za-z]))|가득|만땅|풀로\s*(?:넣|채)", q)) and not re.search(r"언제|올랐|내렸|싼|제일|가장", q) and tank[1] not in ("0", "1"):
        p = places[0] if places and places[0][1] != "동" else ("전국", "나라", frozenset())
        size = int(tank[1]) if tank[1] else 35 if re.search(r"경차|모닝|레이|스파크|캐스퍼", q) else 50
        v = [(k, average(s, town, p, KINDS.index(k))[0]) for k in kinds]
        if all(x for _, x in v):
            guess = "" if tank[1] else f"연료통의 크기는 차마다 달라 {'경차는 ' if size == 35 else ''}{size}리터로 두고 계산했습니다. 「휘발유 40리터 얼마야?」처럼 물으시면 그만큼으로 계산합니다. "
            return _out(f"{size}리터를 넣으면 {', '.join(f'{eun(k)} 약 {won(round(x * size, -2))}' for k, x in v)}입니다. {guess}{p[0]} 평균값(1리터에 {', '.join(f'{k} {won(x)}' for k, x in v)})으로 계산했습니다. {md(list(s['나라'])[-1])}에 받은 값입니다.", f"기름 {size}리터의 값")
    when = back(today, q, date.fromisoformat(list(s["나라"])[-1]))
    mine = re.search(r"(?:우리|내|이)\s*(?:동네|지역|집)|근처|가까운|주변", q) and not places
    unit = "" if mine else "시도" if re.search(r"시도|(?:어느|무슨|어떤)\s*(?:시도|도)(?=[\s가이은는?]|$)", q) else "시군구" if re.search(r"지역|동네|시군구|도시|(?:어느|무슨|어떤|[싼])\s*[구시군](?=[\s가이은는?]|$)|구별", q) else ""
    if re.search(r"언제|때|날|적|(?:[싸싼쌌]|비싼|던)\s*달(?![러력])", q) and re.search(TOP + r"|제일", q) and re.search(f"{LOW}|{HIGH}", q) and not shop:
        return peak(q, s, kinds[0], today)
    if when and not (shop and re.search(LOW, q)):
        return then(q, s, kinds, when, places[0][0] if places and places[0][1] != "나라" else "", today)
    if re.search(HIGH, q) and shop and not unit and len(places) < 2:
        r = now_price(q, s, town, places, kinds, today)
        return _no(f"비싼 주유소는 자료에 없고, 싼 주유소와 평균값만 있습니다. {r['답']}") | {k: r[k] for k in ("줄", "그래프", "예시") if k in r}
    if unit and re.search(f"{LOW}|{HIGH}", q) and not (places and places[0][1] in ("시군구", "동")) and not (shop and re.search(r"주유소\s*(?:어디|있|는|가|\?|$)", q) and re.search(r"싼|저렴한", q) and places):
        if r := ranked(q, s, town, places[0] if places and places[0][1] == "시도" else None, kinds[0], unit):
            return r
    if len(places) > 1 and not (shop and re.search(TOP, q) and not re.search(r"중에|보다|비교|더", q)):
        return now_price(q, s, town, places, kinds, today)
    if (shop or mine or re.search(r"(?:싼|저렴한|싸게|싸)\s*(?:데|곳|집|파는|넣)|어디", q)) and not re.search(r"평균", q):
        kind = kinds[0]
        if kind not in ("휘발유", "경유"):
            r = now_price(q, s, town, places, [kind], today)
            return r | {"답": f"주유소마다의 {kind} 값은 없어 평균값으로 답합니다. {r['답']}"} if r["됨"] else r
        if not places:
            if re.search(r"전국|우리나라", q):
                return cheapest(q, s, town, ("전국", "나라", frozenset(town.t.index)), kind)
            r = now_price(q, s, town, [], kinds, today)
            if not mine and not re.search(rf"{TOP}|{LOW}|어디|어느|가까|근처|주변|추천|싸|저렴", q):  # 「오늘 주유소 기름값」은 주유소를 찾는 말이 아니라 값을 물은 것이다
                return r | {"답": f"{r['답']} 지역을 함께 적으시면 그곳에서 가장 싼 주유소를 찾아 드립니다."}
            return _no(f"어느 지역인지 적어 주시면 그곳에서 가장 싼 주유소를 찾아 드립니다. 「부평구에서 제일 싼 주유소」처럼 물어봐 주세요. {r['답']}") | {"예시": ASKS}
        return cheapest(q, s, town, places[0], kind)
    r = now_price(q, s, town, places, kinds, today)
    if r["됨"] and re.search(r"(?<![가-힣])왜|(?<![가-힣])이유|원인|때문", q):  # 「두바이유」의 이유가 아니다
        return r | {"됨": False, "답": f"기름값이 왜 움직였는지는 이 자료로 알 수 없습니다. {r['답']}"}
    return r
