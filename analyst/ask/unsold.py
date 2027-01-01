"""「미분양 많은 동네 어디야」 「평택 미분양 얼마나 돼?」 「인천에서 미분양 늘어난 구는?」에 구와 시, 군의 값으로 답한다(시도와 전국만 물은 것은 figures.py).

숫자는 facts/stats.py가 KOSIS의 국토교통부 「시·군·구별 미분양현황」에서 받아 낸 ask/unsold.json에서만 가져온다. 물을 때 받는다(live.Missing). 달마다 끝에 지난달 값이 나온다.
인천은 2026년 7월에 나뉜 새 구로 나오고, 그 전의 값은 그 구에 없다. 집값이 오를지 내릴지는 말하지 않는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, TOP, WAIT, i, move
from .births_town import UNIT, WHO
from .facts import asked
from .money import _bar, _no, _table
from .town import GWANGJU, eun

SHEET = "ask/unsold.json"
CREDIT = "국토교통부 시·군·구별 미분양현황(KOSIS)"
ASKS = ["미분양이 가장 많은 시군구는?", "평택 미분양 얼마나 돼?", "미분양이 가장 많은 시도는?"]
NOTE = "지었거나 짓고 있는데 아직 팔리지 않은 집이고, 사업자가 신고한 대로 셉니다."
DONE = "다 짓고도 팔리지 않은 집이고, 「준공 후 미분양」이나 「악성 미분양」이라고도 부릅니다."
BUILT = r"악성(?:인)?|(?:준공|완공)\s*(?:후|된|하고도?)|다\s*(?:짓고도?|지은|지었\S*)"
NOT = r"집값|매매|전세|월세|시세|주가|코스피|청약|사도|살까|사면|혜택|세금|양도세|취득세|할인|분양가|영향|관계|상관|원인|이유"


def when(t):
    return f"{t[:4]}년 {int(t[4:])}월"


def out(text, read, lines=(), charts=()):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def places(town, got, at):
    """질문이 말한 곳을 (표의 이름들, 함께 말한 시도, 앞에 밝힐 말)로. 표에 없는 곳이면 None."""
    names, sides, front = [], [], ""
    for label, level, rows in got:
        if level == "나라":
            continue
        t = town.t.loc[sorted(rows)]
        side, gu = t["시도"].iloc[0], t["시군구"].iloc[0]
        if level == "시도" or side == "세종":
            sides.append(label if label in at else side)
            continue
        side = ("광주" if gu in GWANGJU else "전남") if side == "전남광주" else side
        k = f"{side} {gu.split()[0]}"  # 시에 딸린 구는 시 전체로만 나온다
        if k not in at:
            return None
        names.append(k)
        if level == "동":
            front = f"동마다 나눈 값은 없어 {k} 전체로 답합니다. "
        elif " " in gu and len(t["시군구"].unique()) == 1:
            front = f"{eun(gu.split()[-1])} 따로 나눈 값이 없어 {k} 전체로 답합니다. "
    return list(dict.fromkeys(names)), list(dict.fromkeys(sides)), front


def one(at, ms, k, n, ago, front, home, note, done):
    v, t = at[k], ms[n]
    if v[n] is None:
        return _no(f"{k}의 {when(t)} 값은 자료에 없습니다. {when(next(m for m, x in zip(ms, v, strict=True) if x is not None))}부터 있습니다.") | {"예시": ASKS}
    text = f"{when(t)} {k}에는 {i(home)} {v[n]:,}호 있습니다. " if v[n] else f"{when(t)} {k}에는 {i(home)} 없습니다. "
    text += "모두 다 짓고도 팔리지 않은 집입니다. " if v[n] and done and done[n] == v[n] else f"이 가운데 {done[n]:,}호는 다 짓고도 팔리지 않은 집입니다. " if v[n] and done and done[n] else "다 짓고도 팔리지 않은 집은 없습니다. " if v[n] and done and done[n] == 0 else ""
    b = n - ago
    if b >= 0 and v[b] is not None:
        then = f"{ago // 12}년 전" if ago % 12 == 0 else f"{ago}개월 전"
        text += f"{then}{f'({v[b]:,}호)' if v[b] else ''}" + (f"보다 {move(v[n], v[b])}. ".replace("보다 거의 같습니다", "와 거의 같습니다" if v[n] != v[b] else "와 같습니다") if v[b] and v[n] else "에도 없었습니다. " if not v[b] and not v[n] else "에는 없었습니다. " if not v[b] else "에는 있었지만 모두 팔렸습니다. ")
    elif (first := next(m for m, x in enumerate(v) if x is not None)) < n:  # 2026년 7월에 나뉜 구
        text += f"지금의 구로 나뉜 {when(ms[first])}에는 {v[first]:,}호였습니다. "
    side = k.split()[0]
    kin = sorted((s[n] for t_, s in at.items() if t_.startswith(side + " ") and s[n] is not None), reverse=True)
    if v[n] and " " in k and len(kin) > 2:
        p = kin.index(v[n]) + 1
        text += f"{side} 안의 {len(kin)}곳 가운데 {'가장' if p == 1 else f'{p}번째로'} 많습니다. "
    top = max((x for x in v if x is not None))
    if v[n] and top > v[n] and n == len(ms) - 1:
        text += f"최근 5년 가운데 가장 많았던 때는 {when(ms[v.index(top)])}({top:,}호)입니다. "
    elif v[n] and top == v[n] and sum(x is not None for x in v) > 24 and n == len(ms) - 1:
        text += "최근 5년 가운데 가장 많습니다. "
    xs = [m for m, x in enumerate(v) if x is not None]
    chart = {"꼴": "선", "제목": f"{k} {home}", "단위": "호", "x": [f"{ms[m][:4]}-{ms[m][4:]}-01" for m in xs], "값": [{"이름": k, "y": [v[m] for m in xs]}]}
    return out(front + text + note, f"{when(t)} {k} {home}", _table(["달", "미분양"], [(when(ms[m]), f"{v[m]:,}호") for m in reversed(xs[-24:])]), [chart])


def reply(q, data, today):
    if data.live is None or data.town is None or "미분양" not in q or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}", q):
        return None
    rest = q.replace("미분양", " ")
    got = asked(data.town, rest)
    if got is None:
        return None
    built = bool(re.search(BUILT, q))
    small = any(level not in ("시도", "나라") for _, level, _ in got)
    area = [g for g in got if g[1] == "시도"]
    ask, who = re.search(UNIT, q), re.search(WHO, q)
    sido = bool(re.search(r"시도(?=[는은가이에의별\s?.!]|$)|광역", q)) and not ask
    if sido and not built:
        return None
    grew = re.search(r"(?P<위>늘어?난|늘었|늘고|증가)|(?:줄어?든|줄었|줄고|감소|팔린)", q)
    none = re.search(r"없는|제로|0\s*호", q)
    rank = bool((re.search(rf"{TOP}|많|적|심[한하]|위험|쌓", q) or grew or none) and (ask or who or re.search(r"어디|곳|지역|데(?=[는가\s?.!]|$)|순위|동네", q)))
    rank = rank or sido
    if not small and not rank and not built:
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    at, ms = d["다 지은 것" if built else "값"], d["달"]
    home, note, done = ("다 짓고도 팔리지 않은 집", DONE, None) if built else ("미분양 주택", NOTE, d["다 지은 것"])
    found = places(data.town, got, at)
    if found is None:
        return None
    names, sides, front = found
    n = len(ms) - 1
    m = re.search(r"((?:19|20)\d\d)\s*년", q)
    y = m[1] if m else str(today.year - 1) if re.search(r"작년|지난해", q) and not re.search(r"보다|비해|대비", q) else str(today.year - 2) if "재작년" in q else ""
    mon = re.search(r"(?<!\d)(\d{1,2})\s*월", q)
    if y or mon:
        have = [k for k, t in enumerate(ms) if (not y or t[:4] == y) and (not mon or int(t[4:]) == int(mon[1]))]
        if not have:
            return _no(f"시군구의 미분양은 {when(ms[0])}부터 {when(ms[-1])}까지 있습니다.") | {"예시": ASKS}
        n = have[-1]
    far = re.search(r"(?<!\d)(\d)\s*년\s*(?:간|동안|사이|새|전)", q)
    ago = int(far[1]) * 12 if far else 12
    if ago > SPAN:
        front += "시군구의 값은 5년 전까지 있어 5년 전과 비교합니다. "
        ago = SPAN
    if len(names) + len(sides) > 1 and names:
        rows = sorted(((k, at[k][n]) for k in [*names, *sides] if at.get(k) and at[k][n] is not None), key=lambda r: -r[1])
        if len(rows) < 2:
            return None
        text = f"{when(ms[n])} {eun(home)} {i(rows[0][0])} {'가장' if len(rows) > 2 else '더'} 많습니다. " if rows[0][1] != rows[1][1] else f"{when(ms[n])} {home}의 수가 같습니다. "
        text += f"{', '.join(f'{k} {v:,}호' for k, v in rows)}입니다. "
        return out(front + text + note, f"{', '.join(k for k, _ in rows)} {home} 비교", _table(["곳", "미분양"], [(k, f"{v:,}호") for k, v in rows]), [_bar(f"{when(ms[n])} {home}", "호", rows)])
    if names:
        return one(at, ms, names[0], n, ago, front, home, note, done and done.get(names[0]))
    if not rank and built:
        return one(at, ms, sides[0] if sides else "전국", n, ago, front, home, note, None) if len(sides) < 2 else None
    if not rank or len(area) > 1:
        return None
    side = sides[0] if sides else ""
    if side == "세종":
        return None
    unit = "" if ask else who[1] if who else "동네" if "동네" in q else ""
    if unit in ("동", "동네"):
        front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
    full = {k: v for k, v in at.items() if (k != "전국" and " " not in k if sido else " " in k) and v[n] is not None and (not side or k.startswith(side + " "))}
    some = {k: v for k, v in full.items() if k[-1] == unit} if unit in ("구", "군", "시") and not sido else {k: v for k, v in full.items() if k[-1] in "구시"} if unit == "도시" and not sido else full
    some = some if len(some) > 1 else full
    what = unit if unit in ("구", "군", "시", "도시") and len(some) < len(full) else "곳"
    josa, where = "은" if what in ("곳", "군") else "는", f"{side}에서 " if side else ""
    cut = lambda k: k.split(" ", 1)[1] if side else k  # noqa: E731
    whole = at[side or "전국"][n]
    if grew:
        up, b = bool(grew["위"]), n - ago
        rows = sorted(((cut(k), v[n] - v[b], v[b], v[n]) for k, v in some.items() if b >= 0 and v[b] is not None), key=lambda r: r[1], reverse=up)
        rows = [r for r in rows if (r[1] > 0 if up else r[1] < 0)]
        if not rows:
            return out(f"{front}{when(ms[b])}보다 {where}{i(home)} {'늘어난' if up else '줄어든'} 곳은 없습니다. {note}", f"{i(home)} {'늘어난' if up else '줄어든'} 곳")
        word = "늘어난" if up else "줄어든"
        text = f"{ago // 12}년 사이 {where}{i(home)} 가장 많이 {word} {what}{josa} {rows[0][0]}({abs(rows[0][1]):,}호)입니다. " + (f"{rows[0][2]:,}호에서 {rows[0][3]:,}호가 되었습니다. " if rows[0][3] else f"{rows[0][2]:,}호가 있었는데 지금은 하나도 없습니다. ")
        text += f"그다음은 {', '.join(f'{k}({abs(x):,}호)' for k, x, *_ in rows[1:5])}입니다. " if rows[1:] else ""
        text += f"{when(ms[b])}과 {when(ms[n])}을 비교했습니다. " + ("2026년 7월에 나뉜 인천의 구는 비교할 값이 없어 뺐습니다. " if side in ("", "인천") and b < n - 1 and any(v[b] is None for v in some.values()) else "")
        return out(front + text + note, f"{i(home)} {word} 곳, {when(ms[b])}~{when(ms[n])}", _table(["곳", word, "전", "지금"], [(k, f"{abs(x):,}호", f"{a:,}호", f"{c:,}호") for k, x, a, c in rows[:60]]), [_bar(f"{ago // 12}년 사이 {word} {home}", "호", [(k, abs(x)) for k, x, *_ in rows[:12]])])
    zero = sorted(cut(k) for k, v in some.items() if v[n] == 0)
    if none or re.search(r"적은|적게|덜|최저|하위|꼴찌|꼴등", q):
        rows = sorted(((cut(k), v[n]) for k, v in some.items()), key=lambda r: r[1])
        if zero:
            shown = zero if len(zero) <= 12 else [cut(k) for k in sorted((k for k in some if some[k][n] == 0), key=lambda k: -max(x or 0 for x in some[k]))][:8]
            text = f"{when(ms[n])}에 {where}{i(home)} 하나도 없는 {what}{'은' if what in ('곳', '군') else '는'} {len(some)}곳 가운데 {len(zero)}곳입니다. " + (f"{', '.join(shown)}입니다. " if len(zero) <= 12 else f"{', '.join(shown)} 등입니다. ")
            if left := [r for r in rows if r[1]]:
                text += f"있는 곳 가운데는 {left[0][0]}({left[0][1]:,}호)에 가장 적습니다. "
        else:
            text = f"{when(ms[n])}에 {where}{i(home)} 가장 적은 {what}{josa} {rows[0][0]}({rows[0][1]:,}호)입니다. 그다음은 {', '.join(f'{k}({v:,}호)' for k, v in rows[1:4])}입니다. "
        text += "새로 지은 집이 적어서 없는 곳도 있으니, 잘 팔린다는 뜻만은 아닙니다. "
        return out(front + text + note, f"{when(ms[n])} {i(home)} 적은 곳", _table(["곳", "미분양"], [(k, f"{v:,}호") for k, v in rows[:60]]))
    rows = sorted(((cut(k), v[n]) for k, v in some.items()), key=lambda r: -r[1])
    if not rows[0][1]:
        return out(f"{front}{when(ms[n])}에 {where}{eun(home)} 없습니다. {note}", f"{when(ms[n])} {home}")
    text = f"{when(ms[n])}에 {where}{i(home)} 가장 많은 {what}{josa} {rows[0][0]}({rows[0][1]:,}호)입니다. "
    text += f"그다음은 {', '.join(f'{k}({v:,}호)' for k, v in rows[1:5] if v)}입니다. " if rows[1][1] else ""
    text += f"{side or '전국'}의 {whole:,}호 가운데 {rows[0][1] / whole * 100:.1f}%가 {rows[0][0]}에 있습니다. " if what == "곳" and whole else ""
    text += f"하나도 없는 곳은 {len(zero)}곳입니다. " if zero and what == "곳" else ""
    return out(front + text + note, f"{when(ms[n])} {f'{side} ' if side else ''}시군구별 {home}", _table(["곳", "미분양"], [(k, f"{v:,}호") for k, v in rows[:60]]), [_bar(f"{when(ms[n])} {home}", "호", rows[:12])])


SPAN = 60  # 되짚을 수 있는 달 수(facts/stats.py가 61달을 남긴다)
