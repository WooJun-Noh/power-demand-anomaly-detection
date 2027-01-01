"""「땅값 제일 많이 오른 시군구 어디야?」 「평택 땅값 올랐어?」 「10년 사이 땅값 많이 오른 구」에 시도와 구, 시, 군의 값으로 답한다(전국만 물은 것은 figures.py).

숫자는 facts/stats.py가 KOSIS의 한국부동산원 「지가변동률」에서 받아 낸 ask/land.json에서만 가져온다. 물을 때 받는다(live.Missing). 달마다 하순에 지난달 값이 나온다.
얼마나 올랐는지만 있고 한 평에 얼마인지는 없다. 앞날을 물었거나 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, TOP, WAIT
from .births_town import UNIT, WHO
from .facts import asked
from .money import _bar, _no, _table
from .town import GWANGJU, eun

SHEET = "ask/land.json"
CREDIT = "한국부동산원 전국지가변동률조사(KOSIS)"
ASKS = ["땅값이 가장 많이 오른 시군구는?", "평택 땅값 올랐어?", "10년 사이 땅값이 가장 많이 오른 구는?"]
LAND = r"(?<![가-힣])땅\s*(?:값|가격|시세)|(?<![가-힣])(?<!공시\s)지가\s*(?:변동|상승|가|는|도|많|제일|가장|얼마|올|내)|토지\s*(?:값|가격|시세)|(?<![가-힣])땅(?:이|은|도)?\s*(?:(?:제일|가장|많이|얼마나)\s*)*(?:비싼|비싸|싼|싸|오른|올랐|내린|내렸)"
NOT = r"집값|아파트|주택|빌라|매매|세금|양도|상속|증여|경매|살까|사도|사야|팔까|팔아야|투자|대출|관계|상관|영향|물가|주가|코스피|전세|월세|농지|임야|공시|미국|일본|중국|북한|세계"
FALL = r"내린|내렸|내려간|내려갔|떨어|하락"
LOW = r"덜\s*(?:오|올)|적게|조금|안\s*오|못\s*오|꼴찌|꼴등|하위|최저"
PRICE = r"비싼|비싸|싼(?![가-힣])|싸(?![가-힣])|얼마(?!나)|평당|한\s*평|제곱|몇\s*원"
NONE = "땅값이 한 평에 얼마인지는 자료에 없어 얼마나 올랐는지로 답합니다. "
NOTE = "그 지역의 땅을 모두 합친 평균이라, 땅마다의 값과는 다를 수 있습니다."


def when(t):
    return f"{t[:4]}년 {int(t[4:])}월"


def moved(v, end="습니다"):
    """3.4 → 「3.4% 올랐습니다」."""
    return f"거의 그대로{'였' if end == '습니다' else '이'}{end}" if abs(v) < .05 else f"{abs(v):.1f}% {'올랐' if v > 0 else '내렸'}{end}"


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
            sides += [label] if label in at else ["광주", "전남"] if side == "전남광주" else [side]
            continue
        side = ("광주" if gu in GWANGJU else "전남") if side == "전남광주" else side
        one = len(t["시군구"].unique()) == 1
        k = f"{side} {gu}" if one and f"{side} {gu}" in at else f"{side} {gu.split()[0]}"
        if k not in at:
            return None
        parts = sorted(t["시군구"].unique())
        if not one and level != "동" and len(parts) < town.t.loc[town.t["시군구"].fillna("").str.startswith(gu.split()[0] + " "), "시군구"].nunique() and all(f"{side} {p}" in at for p in parts):  # 「일산」 「마산」은 구 둘로 답한다
            names += [f"{side} {p}" for p in parts]
            continue
        names.append(k)
        if level == "동":
            front = f"동마다 나눈 값은 없어 {k} 전체로 답합니다. "
    return list(dict.fromkeys(names)), list(dict.fromkeys(sides)), front


def span(q, ts, today):
    """(견줄 앞의 때, 뒤의 때, 부르는 말, 앞에 밝힐 말). 그때의 값이 없으면 None."""
    last = ts[-1]
    year = re.search(r"((?:19|20)\d\d)\s*년?", q)
    than = re.search(r"보다|비해|대비|이후|부터", q)
    y = int(year[1]) if year else today.year if re.search(r"올해|금년|연초", q) else today.year - 1 if re.search(r"작년|지난해", q) and not than else today.year - 2 if "재작년" in q and not than else 0
    if y and not (year and than):
        if y == today.year and f"{y}01" > last:  # 1월과 2월에는 올해 값이 아직 없다
            a = f"{y - 2}12"
            return (a, last, f"{y - 1}년 들어 {int(last[4:])}월까지", f"{y}년 값은 아직 나오지 않아 {y - 1}년 것으로 답합니다. ") if a in ts else None
        a, b = f"{y - 1}12", min(f"{y}12", last)
        return (a, b, f"{y}년 한 해 동안" if b[4:] == "12" else f"{y}년 들어 {int(b[4:])}월까지", "") if a in ts and b in ts else None
    if year:
        a = f"{year[1]}12"
        return (a, last, f"{year[1]}년 말부터 {when(last)}까지", "") if a in ts and a < last else None
    if re.search(r"(?:지난|이번|최근\s*한)\s*달|한\s*달", q):
        return ts[-2], last, f"{when(last)} 한 달 동안", ""
    far = re.search(r"(?<!\d)(\d{1,2})\s*년\s*(?:간|동안|사이|새|전|만에|치)", q)
    n = int(far[1]) if far else 1
    a, more = f"{int(last[:4]) - n}{last[4:]}", ""
    if a < ts[0]:
        n, a, more = int(last[:4]) - int(ts[0][:4]), ts[0], f"지역마다의 땅값은 {when(ts[0])}부터 있어 그때와 비교합니다. "
    return (a, last, f"{when(last)}까지 {f'{n}년' if n > 1 else '한 해'} 동안", more) if a in ts and n else None


def rise(v, a, b):
    return None if v[a] is None or v[b] is None else round((v[b] / v[a] - 1) * 100, 3)


def one(at, ts, k, a, b, said, front):
    v = at[k]
    x = rise(v, a, b)
    if x is None:
        first = next(t for t, z in zip(ts, v, strict=True) if z is not None)
        up = k.split()[0]
        if b != len(ts) - 1 or ts.index(first) == b or up == k or (whole := rise(at[up], a, b)) is None:
            return _no(f"{eun(k)} {when(first)}부터의 땅값만 있어 그 앞과 비교하지 못합니다.") | {"예시": ASKS}
        return out(f"{front}{k} 땅값은 {when(first)}부터 {when(ts[-1]).removeprefix(f'{first[:4]}년 ')}까지 {moved(rise(v, ts.index(first), -1))}. {when(first)} 앞의 값은 없습니다. {up} 전체는 {said} {moved(whole)}. {NOTE}", f"{k} 땅값이 얼마나 올랐는지")
    base = rise(at["전국"], a, b)
    text = f"{k} 땅값은 {said} {moved(x)}. "
    if abs(x - base) < .05:
        text += f"전국({moved(base, '습니다').split(' ')[0]})과 비슷합니다. "
    else:
        text += f"전국은 {moved(base)}. "
    side = k.split()[0]
    kin = sorted((r for t, s in at.items() if t.count(" ") == 1 and t.startswith(side + " ") and (r := rise(s, a, b)) is not None), reverse=True)
    if k.count(" ") == 1 and len(kin) > 2:
        p, m = kin.index(x) + 1, len(kin)
        up = p <= (m + 1) / 2
        p = p if up else m + 1 - p
        rank = "가장" if p == 1 else f"{p}번째로"
        text += f"{side} 안의 {m}곳 가운데 {rank} {'많이 올랐' if up and x > 0 else '적게 올랐' if x > 0 else '적게 내렸' if up else '많이 내렸'}습니다. "
    longer = [(n, r) for n in (1, 5, 10) if (t := f"{int(ts[-1][:4]) - n}{ts[-1][4:]}") in ts and ts.index(t) != a and (r := rise(v, ts.index(t), -1)) is not None]
    if longer:
        same = all(r >= .05 for _, r in longer) or all(r <= -.05 for _, r in longer)
        text += f"{when(ts[-1])}까지 " + ", ".join(f"{n}년 동안은 " + (f"{abs(r):.1f}%" if same and m < len(longer) - 1 else moved(r, "고" if m < len(longer) - 1 else "습니다")) for m, (n, r) in enumerate(longer)) + ". "
    dec = [n for n, t in enumerate(ts) if t[4:] == "12" and v[n] is not None]
    rows = [(f"{ts[n]}"[:4] + "년", f"{rise(v, m, n):+.1f}%") for m, n in zip(dec, dec[1:], strict=False)][::-1]
    xs = sorted({*dec, *(n for n, t in enumerate(ts) if t[4:] == ts[-1][4:] and v[n] is not None)})
    chart = {"꼴": "선", "제목": f"{k} 땅값({when(ts[xs[0]])}을 100으로)", "단위": "", "x": [f"{ts[n][:4]}-{ts[n][4:]}-01" for n in xs], "값": [{"이름": k, "y": [round(v[n] / v[xs[0]] * 100, 1) for n in xs]}]}
    return out(front + text + NOTE, f"{k} 땅값이 {said} 얼마나 올랐는지", _table(["해", "한 해 동안"], rows) if rows else [], [chart] if len(xs) > 2 else [])


def reply(q, data, today):
    if data.live is None or data.town is None or not re.search(LAND, q) or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}|오를|내릴", q):
        return None
    rest = re.sub(LAND, " ", q)
    got = asked(data.town, rest)
    if got is None:
        return None
    here = [g for g in got if g[1] != "나라"]
    ask, who = re.search(UNIT, q), re.search(WHO, q)
    sido = bool(re.search(r"시도(?=[는은가이에의별\s?.!]|$)|광역", q)) and not ask
    where = bool(ask or who or sido or re.search(r"어디|곳|지역|(?<=\s)데(?=[는가\s?.!]|$)|순위|동네|도시|(?<=[은는한른던난든싼]\s)[구군시](?=[은는이가\s?.!]|$)", q))
    rank = where and bool(re.search(rf"{TOP}|많이|적게|덜|안\s*오|{FALL}|오른|올랐|비싼|비싸|싼|어디|순위", q)) and all(g[1] == "시도" for g in here)
    if not here and not rank:
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    at, ts = d["값"], d["때"]
    found = places(data.town, got, at)
    if found is None:
        return None
    names, sides, front = found
    front = ("왜 그런지는 이 자료로 알 수 없어 어떻게 변했는지로 답합니다. " if re.search(r"(?<![가-힣])왜|이유|원인", q) else NONE if re.search(PRICE, q) else "") + front
    got = span(q, ts, today)
    if got is None:
        return _no(f"지역마다의 땅값은 {when(ts[0])}부터 {when(ts[-1])}까지 해마다 비교할 수 있습니다.") | {"예시": ASKS}
    a, b, said, more = got
    a, b, front = ts.index(a), ts.index(b), front + more
    if not rank:
        both = [*names, *(s for s in sides if not any(k.startswith(s + " ") for k in names))]
        if len(both) == 1:
            return one(at, ts, both[0], a, b, said, front)
        rows = sorted(((k, x) for k in both if (x := rise(at[k], a, b)) is not None), key=lambda r: -r[1])
        if len(rows) < 2:
            return None
        head = f"{said} 땅값은 {rows[0][0]}에서 {'가장' if len(rows) > 2 else '더'} 많이 올랐습니다. " if rows[0][1] > 0 and rows[0][1] - rows[1][1] >= .05 else f"{said} 땅값이 바뀐 정도는 비슷합니다. " if rows[0][1] - rows[-1][1] < .05 else f"{said} 땅값은 {rows[-1][0]}에서 {'가장' if len(rows) > 2 else '더'} 많이 내렸습니다. " if rows[0][1] <= -.05 else f"{said} 땅값이 가장 많이 오른 곳은 {rows[0][0]}입니다. " if rows[0][1] >= .05 else ""
        return out(front + head + f"{', '.join(f'{k} {x:+.1f}%' for k, x in rows)}입니다. " + NOTE, f"{', '.join(k for k, _ in rows)} 땅값 비교", _table(["곳", "땅값"], [(k, f"{x:+.1f}%") for k, x in rows]), [_bar(f"땅값, {said}", "%", [(k, round(x, 1)) for k, x in rows])])
    side = sides[0] if sides else ""
    if side == "세종" or len(sides) > 1:
        return None
    last = re.search(r"싼\s([구군시])(?=[은는이가\s?.!]|$)", q)
    unit = "" if ask else who[1] if who else last[1] if last else "동네" if "동네" in q else "도시" if "도시" in q else ""
    if unit in ("동", "동네"):
        front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
    full = {k: rise(v, a, b) for k, v in at.items() if (k != "전국" and " " not in k if sido else k.count(" ") == 1) and (not side or k.startswith(side + " "))}
    gone = [k for k, x in full.items() if x is None]
    full = {k: x for k, x in full.items() if x is not None}
    some = {k: x for k, x in full.items() if k[-1] == unit} if unit in ("구", "군", "시") and not sido else {k: x for k, x in full.items() if k[-1] in "구시"} if unit == "도시" and not sido else full
    some = some if len(some) > 1 else full
    if len(some) < 2:
        return None
    what = unit if unit in ("구", "군", "시", "도시") and len(some) < len(full) else "곳"
    josa, cut = "은" if what in ("곳", "군") else "는", (lambda k: k.split(" ", 1)[1]) if side else (lambda k: k)
    fall, low = bool(re.search(FALL, q)), bool(re.search(LOW, q))
    rows = sorted(((cut(k), x) for k, x in some.items()), key=lambda r: r[1], reverse=not (fall or low))
    where = f"{side}에서 " if side else ""
    down = sum(x <= -.05 for x in some.values())
    if fall and not down:
        text = f"{said} {where}땅값이 내린 {what}{josa} 없습니다. 가장 적게 오른 {what}{josa} {rows[0][0]}({rows[0][1]:+.1f}%)입니다. "
    else:
        word = "많이 내린" if fall or low and rows[0][1] <= -.05 else "적게 오른" if low else "많이 오른" if rows[0][1] >= .05 else "적게 내린"
        text = f"{said} {where}땅값이 가장 {word} {what}{josa} {rows[0][0]}({rows[0][1]:+.1f}%)입니다. "
    text += f"그다음은 {', '.join(f'{k}({x:+.1f}%)' for k, x in rows[1:5])}입니다. "
    last = rows[-1]
    if not fall and not low:
        text += f"{'가장 많이 내린' if last[1] <= -.05 else '가장 적게 오른'} {what}{josa} {last[0]}({last[1]:+.1f}%)입니다. " if len(rows) > 5 else ""
        text += f"{len(some)}곳 가운데 {down}곳은 내렸습니다. " if down and len(rows) > 5 else ""
    elif fall and down:
        text += f"{len(some)}곳 가운데 {down}곳이 내렸습니다. "
    text += f"{f'{side} 전체는' if side else '전국은'} {moved(rise(at[side or '전국'], a, b))}. "
    text += f"{', '.join(cut(k) for k in gone) if len(gone) < 5 else f'새로 나뉜 구 {len(gone)}곳'}은 그 앞의 값이 없어 뺐습니다. ".replace("구은", "구는") if gone else ""
    return out(front + text + NOTE, f"땅값이 {said} {'내린' if fall else '오른'} 곳", _table(["곳", "땅값"], [(k, f"{x:+.1f}%") for k, x in rows[:60]]), [_bar(f"땅값, {said}", "%", [(k, round(x, 1)) for k, x in rows[:12]])])
