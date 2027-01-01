"""「요즘 태어난 아기 많은 구는?」 「부평구 출산율은?」에 답한다. 구와 시, 군마다의 출생아 수와 합계출산율이다(시도와 전국, 달마다의 값은 births.py).

숫자는 facts/stats.py가 KOSIS 통계표에서 받아 낸 ask/births_town.json에서만 가져온다. 물을 때 받는다(live.Missing). 한 해에 한 번, 8월에 지난해 값이 나온다.
인천의 중구와 동구, 서구는 2026년 7월에 나뉘었지만 2025년 값까지는 옛 구의 것이다. 앞날을 물었거나 구와 시, 군을 물은 것이 아니면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, KINDS, LOW, NOT, PAT, SIDES, TFR, TOP, WAIT, i, move, show
from .budget import OLD, SPLIT
from .facts import asked
from .money import _bar, _no, _table
from .town import GWANGJU, eun

SHEET = "ask/births_town.json"
CREDIT = "국가데이터처 인구동향조사 시군구별 출생(KOSIS)"
ASKS = ["요즘 태어난 아기 많은 구는?", "부평구 출산율은?", "출산율이 가장 높은 시군구는?"]
UNIT = r"시군구|자치구|기초\s*(?:자치\s*)?단체|시\s*[·,]?\s*군\s*[·,]?\s*구"
WHO = r"(?:어느|무슨|어떤|[은는한른던난든]|제일|가장)\s*(구|군|시|동|동네|도시)(?=[은는이가에의\s?.!]|$)"
OLD_SAY = "인천의 중구와 동구, 서구는 2026년 7월에 제물포구, 영종구, 서해구, 검단구로 바뀌었습니다. {y}년 값은 그 전의 것이라 옛 구의 값으로 답합니다. "


def spots(town, q, at, y):
    """질문이 말한 구와 시, 군 (목록, 앞에 밝힐 말, 함께 말한 시도). 이름만으로 어디인지 모르면 None."""
    if m := OLD.search(q):
        rest = spots(town, OLD.sub(" ", q), at, y) or ([], "", [])
        return [f"인천 {m[1]}", *(k for k in rest[0])], OLD_SAY.format(y=y), []
    got = asked(town, q)
    if got is None:
        return None
    names, front, sides = [], "", []
    for label, level, rows in got:
        t = town.t.loc[sorted(rows)]
        side, gu = t["시도"].iloc[0], t["시군구"].iloc[0]
        if level == "나라":
            continue
        if level == "시도" or side == "세종":
            sides.append(SIDES.get(label, side))
            continue
        if side == "인천" and gu in SPLIT:
            names += SPLIT[gu]
            front = OLD_SAY.format(y=y)
            continue
        side = ("광주" if gu in GWANGJU else "전남") if side == "전남광주" else side
        one = len(t["시군구"].unique()) == 1
        k = f"{side} {gu}" if one and f"{side} {gu}" in at else f"{side} {gu.split()[0]}"
        if k not in at:
            return None
        names.append(k)
        if level == "동":
            front = f"동마다 나눈 값은 없어 {k} 전체로 답합니다. "
        elif one and " " in gu and k.count(" ") == 1:
            front = f"{eun(gu.split()[-1])} 따로 나눈 값이 없어 {k} 전체로 답합니다. "
        elif not one and level != "동" and k.count(" ") == 1 and len(parts := sorted(t["시군구"].unique())) < town.t.loc[town.t["시군구"].fillna("").str.startswith(gu.split()[0] + " "), "시군구"].nunique():  # 「마산」 「일산」
            front = f"{eun('와 '.join(p.split()[-1] for p in parts))} 따로 나눈 값이 없어 {k} 전체로 답합니다. "
    return list(dict.fromkeys(names)), front, list(dict.fromkeys(sides))


def ga(k):
    """괄호 뒤에 붙는 조사. 「화성시(8,012명)가」."""
    return i(k)[-1]


def out(text, read, lines=(), charts=(), asks=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def line(title, kind, series, years):
    return {"꼴": "선", "제목": title, "단위": "명", "x": [f"{t}-01-01" for t in years], "값": [{"이름": n, "y": v} for n, v in series]}


def ranking(q, d, kind, n, y, side, unit, front):
    at, j = d["값"], 1 if kind == "합계출산율" else 0
    towns = {k: v for k, v in at.items() if k.count(" ") == 1 and v[j][n] is not None and (not side or k.startswith(side + " "))}
    if unit == "동" or unit == "동네":
        front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
    pick = {k: v for k, v in towns.items() if k.endswith(unit)} if unit in ("구", "군", "시") else {k: v for k, v in towns.items() if k[-1] in "구시"} if unit == "도시" else towns
    if len(pick) < 2:
        pick = towns
    what_of = {"구": "구", "군": "군", "시": "시"}.get(unit, "곳") if pick is not towns else "곳"
    if len(pick) < 2:
        return None
    low = bool(re.search(LOW, q))
    rows = sorted(((k, v[j][n]) for k, v in pick.items()), key=lambda r: r[1], reverse=not low)
    short = lambda k: k.split(" ", 1)[1] if side else k  # noqa: E731
    name = "합계출산율" if j else "태어난 아기"
    word = ("낮은" if low else "높은") if j else ("적은" if low else "많은")
    text = f"{y}년에 {f'{side}에서 ' if side else ''}{i(name)} 가장 {word} {what_of}{'은' if what_of in '곳군' else '는'} {short(rows[0][0])}({show(kind, rows[0][1])})입니다. 그다음은 {', '.join(f'{short(k)}({show(kind, v)})' for k, v in rows[1:5])}입니다. "
    if pick is not towns:
        k, v = (min if low else max)(((k, v[j][n]) for k, v in towns.items()), key=lambda r: r[1])
        if k != rows[0][0]:
            text += f"구와 시, 군을 모두 보면 {short(k)}({show(kind, v)}){ga(k)} 가장 {word[0]}습니다. "
    if j:
        base = at[side or "전국"][1][n]
        text += f"{f'{side} 전체는' if side else '전국은'} {show(kind, base)}입니다. {TFR}태어난 아기가 적은 곳은 해마다 크게 오르내립니다. "
    else:
        r = sorted(((k, v[1][n]) for k, v in pick.items() if v[1][n] is not None), key=lambda r: r[1], reverse=not low)
        text += f"사람이 많이 사는 곳일수록 많게 나오는 수입니다. 여자 한 명이 평생 낳을 것으로 예상되는 아기 수(합계출산율)로 보면 {short(r[0][0])}({show('합계출산율', r[0][1])}){ga(r[0][0])} 가장 {'낮' if low else '높'}고, 그다음은 {', '.join(f'{short(k)}({show('합계출산율', v)})' for k, v in r[1:3])}입니다. "
    text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. " if any(k in ("인천 서구", "인천 중구", "인천 동구") for k, _ in rows[:5]) else ""
    text += "구와 시, 군의 값은 한 해에 한 번 나옵니다. " if n == len(d["해"]) - 1 else ""
    return out(front + text, f"{y}년 {f'{side} ' if side else ''}시군구별 {name}", _table(["곳", "태어난 아기", "합계출산율"], [(short(k), show("출생아", at[k][0][n]), show("합계출산율", at[k][1][n]) if at[k][1][n] is not None else "-") for k, _ in rows[:60]]), [_bar(f"{y}년 {name}", "명", [(short(k), v) for k, v in rows[:12]])],
               ["부평구 출산율은?", "출산율이 가장 높은 시군구는?" if not j else "태어난 아기가 가장 많은 시군구는?", "출산율이 어떻게 변했어?"])


def one(d, kind, k, n, far, front):
    v, r = d["값"][k]
    ys, y = d["해"], d["해"][n]
    where = k
    if v[n] is None:
        first = next(t for t, x in zip(ys, v) if x is not None)
        return _no(f"{where}의 값은 {first}년부터 있습니다.") | {"예시": ASKS}
    lead = f"{y}년 {where}에서 태어난 아기는 {show('출생아', v[n])}입니다. "
    if n and v[n - 1]:
        lead += f"{ys[n - 1]}년({show('출생아', v[n - 1])})보다 {move(v[n], v[n - 1])}. ".replace("보다 거의 같습니다", "과 거의 같습니다")
    rate = ""
    if r[n] is not None:
        base = d["값"]["전국"][1][n]
        than = (("과 같고", "과 같습니다") if round(r[n], 2) == round(base, 2) else ("보다 높고", "보다 높습니다") if r[n] > base else ("보다 낮고", "보다 낮습니다"))
        rate = f"합계출산율은 {show('합계출산율', r[n])}으로 전국({show('합계출산율', base)})"
        side = k.split(" ")[0]
        peers = sorted((x[1][n] for q, x in d["값"].items() if q.count(" ") == 1 and q.startswith(side + " ") and x[1][n] is not None), reverse=True)
        if k.count(" ") == 1 and len(peers) > 2:
            p, m = peers.index(r[n]) + 1, len(peers)
            up = p <= (m + 1) / 2
            p = p if up else m + 1 - p
            rate += f"{than[0]}, {side} 안의 {m}곳 가운데 {'가장' if p == 1 else f'{p}번째로'} {'높' if up else '낮'}습니다. "
        else:
            rate += f"{than[1]}. "
    text = f"{y}년 {where}의 {rate}{TFR}{lead.split(' ', 1)[1].replace(f'{where}에서 ', '그해 ')}" if kind == "합계출산율" and rate else lead + rate
    b = n - far
    if b >= 0 and v[b]:
        text += f"{far}년 전({ys[b]}년)에는 {show('출생아', v[b])}{f', 합계출산율 {show("합계출산율", r[b])}' if r[b] is not None else ''}이었습니다. "
    xs = [m for m, x in enumerate(v) if x is not None]
    text += "구와 시, 군의 값은 한 해에 한 번 나옵니다. " if n == len(ys) - 1 else ""
    j = 1 if kind == "합계출산율" else 0
    chart = line(f"{where} 해마다 {'합계출산율' if j else '태어난 아기'}", kind, [(where, [(r if j else v)[m] for m in xs])] + ([("전국", [d["값"]["전국"][1][m] for m in xs])] if j else []), [ys[m] for m in xs])
    return out(front + text, f"{where} 태어난 아기와 합계출산율", _table(["해", "태어난 아기", "합계출산율"], [(f"{ys[m]}년", show("출생아", v[m]), show("합계출산율", r[m]) if r[m] is not None else "-") for m in reversed(xs)]), [chart], ["요즘 태어난 아기 많은 구는?", "출산율이 어떻게 변했어?", "내년에 아기가 더 많이 태어날까?"])


def versus(d, kind, ks, n, front):
    j, y = 1 if kind == "합계출산율" else 0, d["해"][n]
    rows = sorted(((k, d["값"][k][j][n], d["값"][k][1 - j][n]) for k in ks if d["값"][k][j][n] is not None), key=lambda r: -r[1])
    if len(rows) < 2:
        return None
    name, other = ("합계출산율", "출생아") if j else ("태어난 아기", "합계출산율")
    text = f"{y}년 {eun(name)} {i(rows[0][0])} 더 {'높' if j else '많'}습니다. ".replace("더", "가장" if len(rows) > 2 else "더") + f"{', '.join(f'{k} {show(kind, v)}' for k, v, _ in rows)}입니다. "
    text += f"{'태어난 아기는' if j else '합계출산율은'} {', '.join(f'{k} {show(other, w)}' for k, _, w in rows if w is not None)}입니다. {TFR}"
    return out(front + text, f"{', '.join(k for k, *_ in rows)} 비교", _table(["곳", "태어난 아기", "합계출산율"], [(k, show("출생아", d["값"][k][0][n]), show("합계출산율", d["값"][k][1][n]) if d["값"][k][1][n] is not None else "-") for k, *_ in rows]), [line(f"해마다 {name}", kind, [(k, d["값"][k][j]) for k, *_ in rows], d["해"])])


def reply(q, data, today):
    if data.live is None or data.town is None or not re.search(PAT, q) or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}|미국|일본|중국|세계|OECD|외국|해외|북한|유럽|시도(?![가-힣])", q):
        return None
    kind = next(k for pat, k in KINDS if re.search(pat, q))
    if kind not in ("출생아", "합계출산율") or re.search(r"혼인|결혼|이혼|사망", q):
        return None
    ask = re.search(UNIT, q)
    who = re.search(WHO, q)
    rank = bool(re.search(rf"{TOP}|많|적|높|낮|덜", q) and not re.search(r"언제|(?:어느|무슨|[은던한])\s*해(?=[는가\s?]|$)|년도|연도", q))
    got = asked(data.town, q)
    inside = got and len(got) == 1 and got[0][1] == "시도" and re.search(r"지역|어디|곳|데(?=[는가\s?.!]|$)", q)
    if not (rank and (ask or who or inside)) and not OLD.search(q) and not (got and any(level not in ("시도", "나라") for _, level, _ in got)):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    ys = d["해"]
    m = re.search(r"((?:19|20)\d\d)\s*년?", q)
    y = m[1] if m else str(today.year - 2) if "재작년" in q else ys[-1]
    front = ""
    if y not in ys:
        if int(y) < int(ys[0]):
            return _no(f"구와 시, 군의 값은 {ys[0]}년부터 {ys[-1]}년까지 있습니다.") | {"예시": ASKS}
        y = ys[-1]
        front = f"구와 시, 군의 값은 {y}년까지 나와 그해 것으로 답합니다. "
    elif re.search(r"올해|금년|이번\s*달|지난\s*달|\d\s*월", q):
        front = f"구와 시, 군의 값은 한 해에 한 번 나와, 가장 최근인 {y}년 것으로 답합니다. "
    n = ys.index(y)
    found = spots(data.town, q, d["값"], y)
    if found is None:
        return None
    names, tell, sides = found
    front += tell
    if len(names) > 1:
        return versus(d, kind, [*names, *(s for s in sides if s in d["값"])], n, front)
    if names and sides and re.search(r"비교|차이|보다|이랑|랑|하고|[와과]\s", q) and sides[0] != names[0].split()[0]:
        return versus(d, kind, [names[0], sides[0]], n, front)
    if names:
        far = re.search(r"(?<!\d)(\d{1,2})\s*년\s*(?:간|동안|사이|새|전|치)", q)
        return one(d, kind, names[0], n, max(int(far[1]), 1) if far else 10, front)
    if not rank or len(sides) > 1:
        return None
    return ranking(q, d, kind, n, y, sides[0] if sides else "", "" if ask else who[1] if who else "", front)
