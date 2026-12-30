"""「부산 돼지고기값 많이 올랐어?」 「서울이랑 부산 중에 어디가 물가 더 올랐어?」 「물가가 제일 많이 오른 지역은?」에 답한다. 시도마다의 물가다.

숫자는 facts/stats.py가 KOSIS 통계표에서 받아 낸 ask/prices_towns.json(품목마다 1 · 5 · 10년 전보다 몇 % 올랐는지, 전체 물가는 달마다의 지수)과 전국 값 ask/prices.json에서만 가져온다. prices.py가 부른다.
지수는 시도마다 2025년을 100으로 둔 것이라 얼마나 올랐는지만 견줄 수 있고, 어디가 더 비싼지는 알 수 없다. 구와 동의 값은 없다.
"""

import re

from .births import i, sides
from .money import _bar, _no, _table
from .town import eun

SHEET = "ask/prices_towns.json"
ASKS = ["물가가 가장 많이 오른 지역은?", "부산 외식비 올랐어?", "서울이랑 부산 물가 비교"]
WHERE = r"지역|시도|도시|(?:[은른던한]|어느|어떤|무슨|제일|가장)\s*(?:곳|데)(?=[은는이가\s?.!]|$)|어디"
ALL = r"물가|인플레이션"


def signed(x):
    return f"{x:+.1f}%" if x else "0.0%"


def change(x):
    return f"{abs(x):.1f}% {'올랐습니다' if x > 0 else '내렸습니다'}" if x else "그대로입니다"


def out(text, read, lines=(), charts=(), asks=None):
    from .prices import CREDIT, REBASED
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [REBASED, f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def place(q, data):
    """(질문이 말한 시도들, 시도로 넓혔으면 그 이름, 어느 지역인지를 물었나)."""
    names, small = sides(q, data.town)
    top = bool(re.search(WHERE, q) and re.search(r"제일|가장|젤|순위|많이|적게|덜|어디", q)) and not re.search(r"언제|(?:어느|무슨)\s*(?:해|달)", q)
    return names, small, top


def draw(d, names, whole):
    months = d["달"]
    ss = [(w, d["총지수"][w]) for w in names] + [("전국", [whole.get(t) for t in months])]
    rise = lambda s: [round((b / a - 1) * 100, 1) if a and b else None for a, b in zip(s, s[12:])]  # noqa: E731
    return {"꼴": "선", "제목": "소비자물가, 한 해 전보다 오른 만큼", "단위": "%", "x": [f"{t[:4]}-{t[4:]}-01" for t in months[12:]], "값": [{"이름": n, "y": rise(s)} for n, s in ss]}


def reply(q, d, s, ks, n, names, small, top, front):
    """ks는 [(품목, 부르는 이름)]. 비었으면 전체 물가. s는 prices.Sheet. n은 1 · 5 · 10 가운데 하나."""
    from .prices import month, nice, span
    ks = [(k, c) for k, c in ks if k in d["값"]] or [("총지수", "소비자물가")]
    k, called = ks[0]
    w, at, col = called or nice(k), d["시도"], (1, 5, 10).index(n)
    row, when = d["값"][k][col], month(d["달"][-1])
    g = span(s, k, n)
    whole = round((g[0] / g[1] - 1) * 100, 1) if g else None
    got = sorted(((x, v) for x, v in zip(at, row) if v is not None), key=lambda r: -r[1])
    if small and names and small != names[0]:
        front += f"구와 시, 군마다의 물가는 없어 {names[0]} 전체로 답합니다. "
    if re.search(r"비싸|비싼|싸\b|싼\s|싸[?]|저렴|높[아은]", q) and not re.search(r"올[랐라르]|오르|오른|비싸졌|상승", q):
        front += "어느 곳의 물가가 더 비싼지는 자료로 알 수 없어 얼마나 올랐는지로 답합니다. "
    table = lambda rows: _table(["시도", "1년 전보다", "5년 전보다", "10년 전보다"], [(x, *(signed(v) if (v := d["값"][k][c][at.index(x)]) is not None else "-" for c in range(3))) for x in rows])  # noqa: E731
    if len(ks) > 1 and names:
        x = names[0]
        rows = [(c or nice(a), d["값"][a][col][at.index(x)]) for a, c in ks]
        rows = sorted([r for r in rows if r[1] is not None], key=lambda r: -r[1])
        if not rows:
            return None
        up, same, down = ([r for r in rows if f(r[1])] for f in (lambda v: v > 0, lambda v: v == 0, lambda v: v < 0))
        said = lambda r: ", ".join(f"{eun(a)} {abs(v):.1f}%" for a, v in r)  # noqa: E731
        text = f"{when} {x}에서 {n}년 전보다 " + " ".join(t for t in (f"{said(up)} 올랐습니다." if up else "", f"{eun(', '.join(a for a, _ in same))} 그대로입니다." if same else "", f"{said(down)} 내렸습니다." if down else "") if t)
        return out(f"{front}{text} 같은 기간 {x}의 전체 물가는 {change(d['값']['총지수'][col][at.index(x)])}. ", f"{x}의 {', '.join(a for a, _ in rows)}", _table(["품목", f"{n}년 전보다"], [(a, signed(v)) for a, v in rows]), [_bar(f"{x}에서 {n}년 전보다 오른 만큼", "%", rows)])
    if not names:
        low = bool(re.search(r"적게|덜|조금|안\s*오|내[렸린려]|낮", q))
        r = got[::-1] if low else got
        if len(r) < 5:
            return None
        verb = "적게" if low else "많이"
        lead = f"{n}년 사이 {i(w)} 가장 {verb} 오른 시도는 {r[0][0]}입니다. {when}에 {n}년 전보다 {change(r[0][1])}. " if r[0][1] > 0 or not low else f"{n}년 사이 {i(w)} 가장 많이 내린 시도는 {r[0][0]}입니다. {when}에 {n}년 전보다 {change(r[0][1])}. "
        next_ = [a for a in r[1:4] if a[1]]
        if (still := sum(not v for _, v in r)) > 3 and r[0][1]:  # 택시 요금처럼 몇 곳만 오른 것
            text = lead + (f"그다음은 {', '.join(f'{x}({signed(v)})' for x, v in next_)}입니다. " if next_ else "") + f"{still}곳은 그대로입니다. " + (f"전국 평균은 {signed(whole)}입니다. " if whole is not None else "")
        elif still > 3:
            text = f"{when} {eun(w)} {n}년 전과 그대로인 시도가 {still}곳입니다. "
        else:
            text = lead + f"그다음은 {', '.join(f'{x}({signed(v)})' for x, v in r[1:4])}입니다. {'가장 많이 오른' if low else '가장 적게 오른'} 곳은 {r[-1][0]}({signed(r[-1][1])})입니다. " + (f"전국 평균은 {signed(whole)}입니다. " if whole is not None else "")
        return out(front + text, f"{i(w)} 가장 {verb} 오른 시도", table([x for x, _ in r]), [_bar(f"{n}년 전보다 {i(w)} 오른 만큼", "%", r)])
    have = [x for x in names if x in at and row[at.index(x)] is not None]
    if not have:
        return None
    v = {x: row[at.index(x)] for x in have}
    if len(have) > 1:
        r = sorted(v.items(), key=lambda a: -a[1])
        (a, va), (b, vb) = r[0], r[-1]
        if va == vb:
            text = f"{when} {eun(w)} {'두 곳' if len(r) == 2 else '모두'} 똑같이 {n}년 전보다 {change(va)}. " if va else f"{when} {eun(w)} {'두 곳' if len(r) == 2 else '모두'} {n}년 전과 같습니다. "
        elif len(r) == 2:
            text = f"{when} {eun(w)} {n}년 전보다 {i(a)} {'조금 ' if va - vb < .3 else ''}{'더 많이 올랐' if vb > 0 else '올랐' if va > 0 else '덜 내렸'}습니다. "
        else:
            text = f"{when} {eun(w)} {n}년 전보다 {i(a)} 가장 {'많이 올랐' if va > 0 else '적게 내렸'}습니다. "
        text += f"{', '.join(f'{x} {signed(y)}' for x, y in r)}이고, 전국은 {signed(whole)}입니다. "
        other = [c for c in (1, 5, 10) if c != n and all(d["값"][k][(1, 5, 10).index(c)][at.index(x)] is not None for x in have)]
        text += " ".join(f"{c}년 전보다는 {', '.join(f'{x} ' + signed(d['값'][k][(1, 5, 10).index(c)][at.index(x)]) for x in have)}입니다." for c in other) + " "
        text += "지역마다 2025년을 100으로 둔 지수라, 어느 곳이 더 비싼지는 알 수 없습니다. " if "비싼지는" not in front else ""
        return out(front + text, f"{', '.join(have)}의 {w} 비교", table(have), [draw(d, have, s.m("총지수")) if k == "총지수" else _bar(f"{n}년 전보다 {i(w)} 오른 만큼", "%", [*r, ("전국", whole)])])
    x = have[0]
    text = f"{when} {x}의 {eun(w)} {n}년 전보다 {change(v[x])}. " if v[x] else f"{when} {x}의 {eun(w)} {n}년 전과 같습니다. "
    if whole is not None:
        gap = v[x] - whole
        text += f"전국({signed(whole)})과 비슷합니다. " if abs(gap) < .2 else f"전국({signed(whole)})보다 {'많이 올랐습니다' if gap > 0 and v[x] > 0 else '덜 올랐습니다' if v[x] > 0 else '덜 내렸습니다' if gap > 0 else '더 내렸습니다' if whole < 0 else '낮은 편입니다'}. "
    up, down, same = (sum(f(y) for _, y in got) for f in (lambda y: y > v[x], lambda y: y < v[x], lambda y: y == v[x]))
    if len(got) > 10 and same < 4 and v[x] > 0:
        text += f"시도 {len(got)}곳 가운데 {'가장' if not min(up, down) else f'{min(up, down) + 1}번째로'} {'많이' if up <= down else '적게'} 올랐습니다. "
    if k != "총지수":
        a = d["값"]["총지수"][col][at.index(x)]
        text += f"같은 기간 {x}의 전체 물가는 {change(a)}. "
    other = [(c, d["값"][k][(1, 5, 10).index(c)][at.index(x)]) for c in (1, 5, 10) if c != n]
    text += " ".join(f"{c}년 전보다는 {change(y)}." for c, y in other if y is not None) + " "
    chart = draw(d, [x], s.m("총지수")) if k == "총지수" else _bar(f"{n}년 전보다 {i(w)} 오른 만큼", "%", [(a, b) for a, b in got])
    return out(front + text, f"{x}의 {i(w)} 얼마나 올랐는지", table([x, *[a for a, _ in got if a != x]]), [chart])
