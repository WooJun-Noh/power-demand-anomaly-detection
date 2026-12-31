"""출산율 · 출생 · 혼인 · 이혼 · 사망 · 초혼 나이 · 기대수명을 묻는 질문에 답한다.

숫자는 facts/openapi.py가 낸 ask/open.json의 「인구동향」에서만 가져온다. 해마다의 값과 달마다의 값(최근 세 해)이 있고, 지역은 시도까지다(시군구의 출생아 수와 출산율은 births_town.py).
맞는 질문이 아니면 None을 돌려준다. 왜 늘거나 줄었는지는 말하지 않는다.
앞날은 태어날 아기 수만, 열두 달까지만 답한다. 그 값은 part6_ahead/births.py가 낸 ask/births_ahead.json의 것이고, 물을 때 받는다.
"""

import re

from .money import _bar, _no, _table
from .town import eun

SHEET = "ask/open.json"
AHEAD = "ask/births_ahead.json"
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
CREDIT = "국가데이터처 인구동향조사 · 생명표(KOSIS)"
ASKS = ["출산율이 어떻게 변했어?", "출산율이 가장 높은 시도는?", "올해 혼인 건수 작년보다 늘었어?"]
PAT = (r"출산율|출생률|출생아|출생\s*(?:수|건수|신고|자)|(?:아기|아이|애|신생아)\S*\s*(?:(?:몇\s*명|얼마나|많이|제일|가장|적게|덜|더|안)\s*)*(?:태어|낳)|태어나는\s*(?:아기|아이|애|사람)|신생아|태어난\s*(?:아기|아이|사람)|저출[산생]|"
       r"혼인|(?:결혼|이혼)\S*\s*(?:작년|지난해)\s*보다|결혼\s*(?:건수|률|율|하는\s*(?:사람|부부|커플|나이)|한\s*(?:부부|커플|사람)|나이|연령|많이|몇|얼마나|늘|줄|통계)|결혼(?:이|은|을)?\s*(?:(?:제일|가장)\s*)?(?:많이|늘|줄|얼마나|몇|더|덜|다시)|이혼|초혼|사망자|사망률|사망\s*(?:수|인구|건수)|(?:몇\s*명|얼마나|많이)\s*(?:죽|사망)|기대\s*수명|평균\s*수명|자연\s*감소|인구\s*절벽")
AHEAD_SAY = r"내년|내후년|앞으로|예상|예측|전망|[오내늘줄]\S*까(?:요)?\?*$|될까|태어날|미래|20[3-9]\d|\d\s*년\s*(?:뒤|후)"
NOT = r"신혼|집값|아파트|전세|월세|전기|전력|수요|SMP|smp|주가|교통\s*사고|산업\s*재해|화재|범죄|살인|축의금|결혼식|예식|웨딩|지원금|장려금|혜택|수당|방법|절차|서류|카페|가게|병원|산부인과"
KINDS = [(r"기대\s*수명|평균\s*수명", "기대수명"), (r"초혼|결혼\S*\s*(?:하는\s*)?(?:평균\s*)?(?:나이|연령)|몇\s*살에\s*결혼", "초혼"), (r"자연\s*감소|인구\s*절벽|(?:출생|태어)[^?]*(?:사망|죽)|(?:사망|죽)[^?]*(?:출생|태어)", "자연"),
         (r"이혼", "이혼"), (r"사망|죽", "사망"), (r"혼인|결혼", "혼인"), (r"출산율|저출[산생]|출생률", "합계출산율"), (r"", "출생아")]
MANY = [(r"출산율|출생률|저출[산생]", "합계출산율"), (r"출생아|신생아|출생\s*(?:수|건수)|태어", "출생아"), (r"혼인|결혼", "혼인"), (r"이혼", "이혼"), (r"사망", "사망"), (r"기대\s*수명|평균\s*수명", "기대수명")]
UNIT = {"출생아": "명", "사망": "명", "혼인": "건", "이혼": "건", "합계출산율": "명", "기대수명": "세"}
NAME = {"출생아": "태어난 아기", "사망": "사망자", "혼인": "혼인", "이혼": "이혼", "합계출산율": "합계출산율", "기대수명": "기대수명"}
SIDES = {"서울": "서울", "부산": "부산", "대구": "대구", "인천": "인천", "광주": "광주", "대전": "대전", "울산": "울산", "세종": "세종", "경기": "경기", "강원": "강원", "충북": "충북", "충청북": "충북", "충남": "충남", "충청남": "충남",
         "전북": "전북", "전라북": "전북", "전남": "전남", "전라남": "전남", "경북": "경북", "경상북": "경북", "경남": "경남", "경상남": "경남", "제주": "제주"}
WHERE = r"시도|지역|도시|어디|곳|동네|시군구|(?<=[는은한])\s+데(?=[는가\s?.!]|$)|(?<=[는은한])데(?=[?.!]|$)"
TOP = r"제일|가장|젤|순위|1위|상위|하위|최고|최저|꼴찌|꼴등"
LOW = r"낮|적|꼴찌|꼴등|최저|하위|(?:안|덜)\s*(?:낳|태어|결혼|이혼)"
TFR = "합계출산율은 여자 한 명이 평생 낳을 것으로 예상되는 아기 수입니다. "


def show(kind, v):
    return f"{v:.2f}명" if kind == "합계출산율" else f"{v:.1f}세" if kind in ("기대수명", "초혼") else f"{v:,.0f}{UNIT[kind]}"


def i(w):
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")


def sides(q, town):
    """(질문이 말한 시도들, 시군구를 말해서 시도로 넓혔으면 그 이름)."""
    rest = re.sub(r"경기\S*\s*광주", "경기", q)
    got = [SIDES[m] for m in re.findall(rf"(?<![가-힣])({'|'.join(sorted(SIDES, key=len, reverse=True))})(?:도|시|특별시|광역시|특별자치시|특별자치도)?(?=$|[\s,·?은는이가의에랑와과하보도])", rest)]
    if got:
        small = re.search(r"\s([가-힣]{1,4}[구군])(?=$|[\s?은는이가의에])", rest) if len(set(got)) == 1 else None
        return list(dict.fromkeys(got)), small[1] if small and small[1] not in ("시군구", "자치구", "가구", "인구") else ""
    found = town.find(q)[0] if town else []
    if isinstance(found, str) or not found or found[0][0][0] == "나라":
        return [], ""
    c = max(found[0], key=lambda x: town.total(x[1], ["인구"]))
    side = town.t.loc[min(c[1]), "시도"]
    if side == "전남광주":
        side = "전남" if not town.t.loc[min(c[1]), "시군구"] in ("동구", "서구", "남구", "북구", "광산구") else "광주"
    return [side], town.label(*c)


def move(a, b, word=("늘었습니다", "줄었습니다")):
    """b에서 a로 얼마나 바뀌었는지."""
    pct = (a / b - 1) * 100
    return f"{abs(pct):.1f}% {word[0] if pct > 0 else word[1]}" if round(abs(pct), 1) else "거의 같습니다"


def line(title, kind, series):
    xs = sorted(set().union(*(s for _, s in series)))
    return {"꼴": "선", "제목": title, "단위": UNIT.get(kind, "세"), "x": [f"{x}-01-01" if len(x) == 4 else f"{x[:4]}-{x[4:]}-01" for x in xs], "값": [{"이름": n, "y": [s.get(x) for x in xs]} for n, s in series]}


def out(text, read, lines=(), charts=(), asks=ASKS):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks)}


def month(m):
    return f"{m[:4]}년 {int(m[4:])}월"


def this_year(d, kind, side, said, front):
    """올해 들어 지금까지(마지막 달까지)를 지난해 같은 달까지와 비교."""
    s = d["달"][kind][side]
    last = max(s)
    y, n = last[:4], int(last[4:])
    now, was = [s.get(f"{t}{m:02d}") for m in range(1, n + 1) for t in (y,)], [s.get(f"{int(y) - 1}{m:02d}") for m in range(1, n + 1)]
    if None in now or None in was:
        return _no(WAIT)
    a, b, one, old = sum(now), sum(was), s[last], s[f"{int(y) - 1}{last[4:]}"]
    where = "" if side == "전국" else f"{side}의 "
    what = NAME[kind]
    text = (f"{y}년 {where}{eun(what)} 1월부터 {n}월까지 {show(kind, a)}입니다. {int(y) - 1}년 같은 때({show(kind, b)})보다 {move(a, b)}. " if a != b else f"{y}년 {where}{eun(what)} 1월부터 {n}월까지 {show(kind, a)}로 {int(y) - 1}년 같은 때와 같습니다. ").replace("보다 거의 같습니다", "와 거의 같습니다")
    text += f"{n}월만 보면 {show(kind, one)}이고, {int(y) - 1}년 {n}월은 {show(kind, old)}입니다. {y}년 값은 잠정치라 뒤에 조금 바뀔 수 있습니다. "
    if kind == "합계출산율":
        text += said
    xs = sorted(s)
    return out(front + text, f"{y}년 {where}{what}, 한 해 전과 비교", _table(["달", what], [(month(m), show(kind, s[m])) for m in reversed(xs)]), [line(f"{where}달마다 {what}", kind, [(what, s)])])


def one_month(d, kind, side, ym, front):
    s = d["달"][kind][side]
    where, what = "" if side == "전국" else f"{side}의 ", NAME[kind]
    if ym not in s:
        return _no(f"달마다의 {what} 수는 {month(min(s))}부터 {month(max(s))}까지 있습니다.") | {"예시": [f"{month(max(s))} {'출생아 수' if kind == '출생아' else what + ' 건수' if kind in ('혼인', '이혼') else '사망자 수'}", *ASKS[:1]]}
    was = s.get(f"{int(ym[:4]) - 1}{ym[4:]}")
    text = f"{month(ym)} {where}{eun(what)} {show(kind, s[ym])}입니다. " + (f"한 해 앞 같은 달({show(kind, was)})보다 {move(s[ym], was)}. ".replace("보다 거의 같습니다", "과 거의 같습니다") if was else "")
    return out(front + text + (f"{ym[:4]}년 값은 잠정치입니다. " if ym[:4] == max(s)[:4] else ""), f"{month(ym)} {where}{what}", _table(["달", what], [(month(m), show(kind, s[m])) for m in sorted(s, reverse=True)[:24]]), [line(f"{where}달마다 {what}", kind, [(what, s)])])


def per_head(rows, kind, low, town):
    """사람이 많이 사는 곳일수록 많은 수이므로, 지금 사는 사람 1,000명에 몇인지로도 줄 세운다."""
    n = {k: town.total(town.at[k][0][1], ["인구"]) for k, _ in rows if town and town.at.get(k)}
    if len(n) < len(rows):
        return "사람이 많이 사는 곳일수록 많게 나오는 수이고, 인구에 비해 많은지는 이 순서로 알 수 없습니다. "
    v = sorted(((k, x / n[k] * 1000) for k, x in rows), key=lambda r: r[1], reverse=not low)
    say = lambda x: f"{x:.1f}{UNIT[kind]}"  # noqa: E731
    return f"사람이 많이 사는 곳일수록 많게 나오는 수라서, 지금 사는 사람 1,000명에 몇 {UNIT[kind]}인지로 보면 {i(v[0][0])} {say(v[0][1])}으로 가장 {'적고' if low else '많고'}, 그다음은 {', '.join(f'{k}({say(x)})' for k, x in v[1:4])}입니다. "


def ranking(d, kind, q, year, town=None):
    if kind in d["해"] and len(d["해"][kind]) > 10:
        at, y = {k: v for k, v in d["해"][kind].items() if k != "전국"}, year or max(d["해"][kind]["전국"])
        v = {k: s[y] for k, s in at.items() if y in s}
    elif kind in d["달"] and not year:  # 이혼 · 사망의 시도 값은 달마다만 있다
        s = d["달"][kind]
        last = sorted(s["전국"])[-12:]
        v, y = {k: sum(x[m] for m in last) for k, x in s.items() if k != "전국" and all(m in x for m in last)}, f"{month(last[0])}~{month(last[-1])}"
    else:
        return _no(f"시도마다의 {eun(NAME.get(kind, kind))} 자료에 없어 전국 값만 답할 수 있습니다." if kind == "기대수명" else "그해의 시도별 값은 없습니다.") | {"예시": ASKS}
    if len(v) < 10:
        return _no("그해의 시도별 값은 없습니다.") | {"예시": ASKS}
    low = bool(re.search(LOW, q))
    rows = sorted(v.items(), key=lambda r: r[1], reverse=not low)
    what, when = NAME[kind], f"{y}년" if len(y) == 4 else y
    text = (f"{when}에 {i(what)} 가장 {('낮은' if low else '높은') if kind == '합계출산율' else ('적은' if low else '많은')} 시도는 {rows[0][0]}({show(kind, rows[0][1])})입니다. 그다음은 {', '.join(f'{k}({show(kind, x)})' for k, x in rows[1:4])}이고, 가장 {('높은' if low else '낮은') if kind == '합계출산율' else ('많은' if low else '적은')} 곳은 {rows[-1][0]}({show(kind, rows[-1][1])})입니다. ")
    text += f"전국은 {show(kind, d['해'][kind]['전국'][y])}입니다. {TFR}" if kind == "합계출산율" else per_head(rows, kind, low, town)
    if re.search(r"시군구|동네|(?:어느|무슨|어떤|[은는한른던난])\s*(?:구|동|군)(?=[은는이가에의\s?.!]|$)", q):
        text = "시와 군, 구까지 나눈 값은 없어 시도로 답합니다. " + text
    return out(text, f"{when} 시도별 {what}", _table(["시도", what], [(k, show(kind, x)) for k, x in rows]), [_bar(f"{when} 시도별 {what}", UNIT[kind], [(k, x) for k, x in rows])], ["출산율이 어떻게 변했어?", "인천 출산율은?"])


def marry_age(d, side, year, front):
    m, w = (d["해"][k].get(side) for k in ("초혼 남", "초혼 여"))
    if not m or not w:
        return _no("그곳의 초혼 나이는 자료에 없습니다.") | {"예시": ASKS}
    y = year or max(m)
    if y not in m or y not in w:
        return _no(f"처음 결혼하는 나이는 {min(m)}년부터 {max(m)}년까지 있습니다.") | {"예시": ["평균 결혼 나이는?"]}
    where, old = "" if side == "전국" else f"{side}에서 ", str(int(y) - 10)
    text = f"{y}년에 {where}처음 결혼한 나이는 평균 남자 {m[y]:.1f}세, 여자 {w[y]:.1f}세입니다. "
    if old in m:
        text += f"10년 앞({old}년)에는 남자 {m[old]:.1f}세, 여자 {w[old]:.1f}세였습니다. "
    return out(front + text, f"{y}년 {where}평균 초혼 나이", _table(["해", "남자", "여자"], [(f"{t}년", f"{m[t]:.1f}세", f"{w[t]:.1f}세") for t in sorted(m, reverse=True) if t in w]), [line(f"{where}처음 결혼한 나이", "초혼", [("남자", m), ("여자", w)])], ["올해 혼인 건수 작년보다 늘었어?"])


def natural(d):
    """태어난 아기와 사망자를 비교."""
    b, x = d["해"]["출생아"]["전국"], d["해"]["사망"]["전국"]
    ys = [y for y in sorted(b) if y in x]
    y, first = ys[-1], next((t for t in ys if b[t] < x[t]), None)
    gap = x[y] - b[y]
    text = f"{y}년에 태어난 아기는 {b[y]:,}명, 사망자는 {x[y]:,}명으로 {'사망자가' if gap > 0 else '태어난 아기가'} {abs(gap):,}명 더 많습니다. "
    if first and all(b[t] < x[t] for t in ys if t >= first):
        text += f"{first}년부터 해마다 사망자가 더 많았습니다. "
    return out(text + "외국에서 들어오거나 나간 사람은 넣지 않은 값입니다. ", "태어난 아기와 사망자 비교", _table(["해", "태어난 아기", "사망자"], [(f"{t}년", f"{b[t]:,}명", f"{x[t]:,}명") for t in reversed(ys)]), [line("태어난 아기와 사망자", "출생아", [("태어난 아기", {t: b[t] for t in ys}), ("사망자", {t: x[t] for t in ys})])])


def yearly(d, kind, side, year, q, front):
    at = d["해"][kind].get(side)
    what, where = NAME[kind], "" if side == "전국" else f"{side}의 "
    if not at:  # 이혼 · 사망의 시도 값은 달마다만 있다
        return this_year(d, kind, side, "", front + f"시도마다의 {eun(what)} 최근 세 해의 달마다 값만 있습니다. ") if kind in d["달"] and side in d["달"][kind] and not year else _no(f"{where}{eun(what)} 자료에 없습니다. 전국 값은 답할 수 있습니다.") | {"예시": ASKS}
    ys, last = sorted(at), max(at)
    if year and year not in at:
        return _no(f"{where}{eun(what)} {ys[0]}년부터 {last}년까지 있습니다.") | {"예시": [f"{last}년 출산율은?", *ASKS[1:]]}
    y = year or last
    down, up = ("낮", "높") if kind in ("합계출산율", "기대수명") else ("적", "많")
    verb = ("올랐습니다", "내렸습니다") if kind in ("합계출산율", "기대수명") else ("늘었습니다", "줄었습니다")
    text = f"{y}년 {where}{eun(what)} {show(kind, at[y])}입니다. "
    prev = str(int(y) - 1)
    if prev in at:
        gap = round(at[y], 2) - round(at[prev], 2) if kind == "합계출산율" else at[y] - at[prev]
        text += f"{prev}년({show(kind, at[prev])})보다 " + (f"{show(kind, abs(gap))} " if kind == "기대수명" else f"{abs(gap):.2f}명 " if kind == "합계출산율" else "") + (f"{verb[0] if gap > 0 else verb[1]}. " if kind in ("합계출산율", "기대수명") else f"{move(at[y], at[prev], verb)}. ") if abs(gap) >= .005 else f"{prev}년과 거의 같습니다. "
    if side != "전국" and y in d["해"][kind]["전국"] and kind == "합계출산율":
        peers = sorted((s[y] for k, s in d["해"][kind].items() if k != "전국" and y in s), reverse=True)
        text += f"전국({show(kind, d['해'][kind]['전국'][y])})보다 {'높' if at[y] > d['해'][kind]['전국'][y] else '낮'}고, 시도 {len(peers)}곳 가운데 {'가장 낮' if at[y] == peers[-1] else (str(n) + '번째로' if (n := peers.index(at[y]) + 1) > 1 else '가장') + ' 높'}습니다. "
    if not year:
        lo, hi = min(ys, key=at.get), max(ys, key=at.get)
        far = str(int(last) - 10)
        if far in at:
            text += f"10년 앞({far}년)에는 {show(kind, at[far])}이었습니다. ".replace("세이었", "세였")
        text += f"{ys[0]}년부터 보면 가장 {down}았던 해는 {lo}년({show(kind, at[lo])}), 가장 {up}았던 해는 {hi}년({show(kind, at[hi])})입니다. ".replace("적았", "적었")
        if re.search(TOP, q) and re.search(r"(?:[한은던]|어느|무슨)\s*해(?=[는가\s?]|$)|언제|년도|연도", q):  # 언제였는지를 물었다
            t = lo if re.search(LOW, q) else hi
            text = f"{where}{i(what)} 가장 {down if t == lo else up}았던 해는 {t}년({show(kind, at[t])})입니다. ".replace("적았", "적었") + text.replace(f"가장 {down if t == lo else up}았던 해는 {t}년({show(kind, at[t])}), ", "").replace(f", 가장 {up}았던 해는 {t}년({show(kind, at[t])})", "")
    if re.search(r"왜|이유|원인|까닭|때문", q):
        text = "왜 그런지는 이 자료로 알 수 없고, 어떻게 변했는지로 답합니다. " + text
    if kind == "합계출산율":
        text += TFR
    if not year and kind in d["달"]:
        s = d["달"][kind]["전국" if side == "전국" else side] if side in d["달"][kind] or side == "전국" else None
        if s and max(s)[:4] > last:
            text += f"{max(s)[:4]}년은 {int(max(s)[4:])}월까지 {show(kind, sum(v for m, v in s.items() if m[:4] == max(s)[:4]))}입니다. "
    series = [(what if side == "전국" else side, at)] + ([("전국", {t: v for t, v in d["해"][kind]["전국"].items() if t >= ys[0]})] if side != "전국" and kind == "합계출산율" else [])
    return out(front + text, f"{where}해마다 {what}", _table(["해", what], [(f"{t}년", show(kind, at[t])) for t in reversed(ys)]), [line(f"{where}해마다 {what}", kind, series)], ["출산율이 가장 높은 시도는?", "올해 혼인 건수 작년보다 늘었어?"])


def over(d, kinds, side, n, front):
    """「최근 10년」처럼 햇수를 말했거나 둘 넘게 물었을 때, 저마다 n년 앞과 비교한다."""
    got = [(k, d["해"][k][side]) for k in kinds if side in d["해"].get(k, {})]
    if not got:
        return None
    where, text, lines = "" if side == "전국" else f"{side}의 ", "", []
    for k, at in got:
        y = max(at)
        old = max(str(int(y) - n), min(at))
        a, b = at[y], at[old]
        gap, up = f"{abs(round(a, 2) - round(b, 2)):.2f}명" if k == "합계출산율" else f"{abs(a - b):.1f}세" if k == "기대수명" else f"{abs(a / b - 1) * 100:.1f}%", a > b
        word = ("올랐습니다" if up else "내렸습니다") if k in ("합계출산율", "기대수명") else "늘었습니다" if up else "줄었습니다"
        text += f"{where}{eun(NAME[k])} {old}년 {show(k, b)}에서 {y}년 {show(k, a)}{'으' if show(k, a)[-1] == '명' or show(k, a)[-1] == '건' else ''}로 {gap} {word}. "
        part = {t: v for t, v in at.items() if t >= old}
        turn = (min if k != "기대수명" else max)(part, key=part.get)
        if turn not in (old, y):
            text += f"그사이 가장 {'낮' if k == '합계출산율' else '적'}았던 해는 {turn}년({show(k, part[turn])})이고, 그 뒤로는 {'올랐' if k == '합계출산율' else '늘었'}습니다. ".replace("적았", "적었") if k != "기대수명" else ""
        lines.append(line(f"{where}해마다 {NAME[k]}", k, [(NAME[k], part)]))
    ys = sorted(set().union(*({t for t in at if int(t) >= int(max(at)) - n} for _, at in got)), reverse=True)
    text += TFR if any(k == "합계출산율" for k, _ in got) else ""
    return out(front + text, f"{where}{', '.join(NAME[k] for k, _ in got)}, 최근 {n}년", _table(["해", *(NAME[k] for k, _ in got)], [(f"{t}년", *(show(k, at[t]) if t in at else "-" for k, at in got)) for t in ys]), lines, ["출산율이 가장 높은 시도는?", "올해 혼인 건수 작년보다 늘었어?"])


def versus(d, kind, names, year):
    v = d["해"].get(kind, {})
    y = year or max(v.get("전국", {"0": 0}))
    if not year and sum(n in v for n in names) < 2 and kind in d["달"]:  # 이혼 · 사망의 시도 값은 달마다만 있어 마지막 열두 달을 더한다
        s = {n: d["달"][kind][n] for n in names if n in d["달"][kind]}
        last = sorted(set.intersection(*(set(x) for x in s.values())))[-12:] if len(s) > 1 else []
        if len(last) == 12:
            v = {n: x | {"": sum(x[m] for m in last)} for n, x in s.items()}
            y = ""
    rows = sorted(((n, v[n][y]) for n in names if y in v.get(n, {})), key=lambda r: -r[1])
    if len(rows) < 2:
        return _no("두 곳을 비교할 값이 없습니다.") | {"예시": ASKS}
    what = NAME[kind]
    when = f"{y}년" if y else f"{month(last[0])}~{month(last[-1])}"
    text = f"{when} {eun(what)} {i(rows[0][0])} 더 {'높' if kind == '합계출산율' else '많'}습니다. {', '.join(f'{n} {show(kind, x)}' for n, x in rows)}입니다. " + (TFR if kind == "합계출산율" else "사람이 많이 사는 곳일수록 많게 나오는 수입니다. ")
    return out(text, f"{', '.join(n for n, _ in rows)}의 {what} 비교", _table(["시도", what], [(n, show(kind, x)) for n, x in rows]), [line(f"{'해' if y else '달'}마다 {what}", kind, [(n, {t: x for t, x in v[n].items() if t}) for n, _ in rows])])


def coming(q, data, kind):
    """앞으로 열두 달 동안 태어날 아기 수. 다른 것의 앞날을 물었거나 자료가 없으면 None."""
    if kind not in ("출생아", "합계출산율", "자연") or re.search(r"사망|죽", q):
        return None
    s = data.live.get(AHEAD)
    if not s:
        return None
    names, small = sides(q, data.town)
    near = lambda n: n if n in s["곳"] else "전국"  # noqa: E731
    front = "출산율은 따로 예상하지 않아 태어날 아기 수로 답합니다. " if kind == "합계출산율" else ""
    if re.search(r"내후년|20[3-9]\d|(?:[2-9]|\d\d)\s*년\s*(?:뒤|후|안|동안)|미래|절벽", q):
        front = front.replace("답합니다. ", "답하고, ") + "한 해보다 먼 앞날은 예상하지 않아 앞으로 열두 달로 답합니다. "
    lost = [n for n in names if n not in s["곳"]]
    if len(names) > 1 and lost and len(lost) < len(names):
        front += f"{eun('·'.join(lost))} 이어진 자료가 짧아 예상하지 못해 빼고 답합니다. "
        names, small = [n for n in names if n not in lost], None
    if len(names) == 1 and near(names[0]) != names[0]:
        front += f"{eun(names[0])} 이어진 자료가 짧아 따로 예상하지 못해 전국으로 답합니다. "
    elif len(names) == 1 and small and small != names[0]:
        front += f"{eun(small)} 따로 나눈 값이 없어 {names[0]} 전체로 답합니다. "
    if len(names) == 1 and near(names[0]) == names[0]:
        side = names[0]
    else:
        side = "전국"
    v, wide = s["곳"][side], s["폭"]["전국" if side == "전국" else "시도"]
    a, b = (month(m.replace("-", "")) for m in (s["기준"], s["끝"]))
    y, n = map(int, s["기준"].split("-"))
    first = f"{y + n // 12}년 {n % 12 + 1}월"
    g = v["예상(%)"]
    how = lambda g: "지난 열두 달과 거의 같을" if abs(g) < .5 else f"지난 열두 달보다 {abs(g):.1f}% {'많을' if g > 0 else '적을'}"  # noqa: E731
    where = "" if side == "전국" else f"{side}에서 "
    text = f"{first}부터 {b}까지 열두 달 동안 {where}태어날 아기는 {round(v['앞으로 열두 달'], -2):,}명쯤으로, {how(g)} 것으로 예상합니다. "
    many = [n for n in names if n in s["곳"]] if len(names) > 1 else []
    if len(many) > 1:
        text = f"{first}부터 {b}까지 열두 달 동안 태어날 아기는 " + ", ".join(f"{n} {round(s['곳'][n]['앞으로 열두 달'], -2):,}명쯤" for n in many) + "으로 예상합니다. " + " ".join(f"{eun(n)} {how(s['곳'][n]['예상(%)'])} 것으로 봅니다." for n in many) + " "
        wide = s["폭"]["시도"]
        g = min((s["곳"][n]["예상(%)"] for n in many), key=abs)
    else:
        text += f"{a}까지 열두 달 동안에는 {v['지난 열두 달']:,}명이 태어났고, 그 전 열두 달보다 {move(100 + v['지난 변화(%)'], 100)}. ".replace("보다 거의 같습니다", "과 거의 같습니다")
    text += "혼인이 늘거나 준 뒤에 태어나는 아기도 따라 변하는 것을 배워 낸 예상입니다. "
    text += f"지난 {round(s['잰 달'] / 12)}년에 같은 방법을 써 보니, 열에 아홉은 실제와의 차이가 {wide}%p 안이었습니다. " + ("그래서 늘지 줄지도 틀릴 수 있습니다. " if abs(g) < wide else "")
    last = s["지난 예측"][-1]
    if side == "전국" and not many and abs(last[1] - last[2]) > wide:
        text += f"한 해 전에 이 방법을 썼다면 {month(s['기준'].replace('-', ''))}까지의 열두 달은 {abs(last[1]):.1f}% {'늘어날' if last[1] > 0 else '줄어들'} 것으로 예상했겠지만 실제로는 {abs(last[2]):.1f}% {'늘었' if last[2] > 0 else '줄었'}습니다. "
    rows = [[k, f"{round(x['앞으로 열두 달'], -2):,}명", f"{x['예상(%)']:+.1f}%", f"{x['지난 변화(%)']:+.1f}%"] for k, x in s["곳"].items()]
    lines = _table(["곳", "앞으로 열두 달(예상)", "변화 예상", "지난 열두 달의 변화"], rows)
    if side == "전국":
        lines += ["", "같은 방법으로 지난 때를 예상했다면", *_table(["열두 달의 끝", "예상", "실제"], [[month(f"{int(m[:4]) + 1}{m[5:]}"), f"{p:+.1f}%", f"{r:+.1f}%"] for m, p, r in s["지난 예측"][::-1]])]
    bars = [_bar("앞으로 열두 달 동안 태어날 아기(예상)", "명", [(n, round(s["곳"][n]["앞으로 열두 달"], -2)) for n in many])] if many else [_bar(f"{where}태어난 아기와 태어날 아기", "명", [("지난 열두 달", v["지난 열두 달"]), ("앞으로 열두 달(예상)", round(v["앞으로 열두 달"], -2))])]
    return out(front + text, f"{where}앞으로 열두 달 동안 태어날 아기 수", lines, bars) | {"메모": [f"출처: 직접 만든 모델, {s['출처']}"]}


def reply(q, data, today):
    if data.live is None or not re.search(PAT, q) or re.search(NOT, q):
        return None
    d = (data.live.get(SHEET) or {}).get("인구동향")
    if not d:
        return _no(WAIT)
    kind = next(k for pat, k in KINDS if re.search(pat, q))
    if re.search(AHEAD_SAY + rf"|{today.year + 1}", q):
        return coming(q, data, kind) or _no("앞으로의 값은 태어날 아기 수만 한 해 앞까지 예상합니다. 지금까지 어떻게 변했는지는 답할 수 있습니다.") | {"예시": ["내년에 아기가 더 많이 태어날까?", *ASKS[:2]]}
    if re.search(r"미국|일본|중국|세계|OECD|외국|해외|북한|유럽", q):
        return _no("우리나라 자료만 있습니다.") | {"예시": ASKS}
    names, small = sides(q, data.town)
    front = f"{eun(small)} 따로 나눈 값이 없어 {names[0]} 전체로 답합니다. " if small and names and small != names[0] else ""
    if not front and len(names) == 1 and re.search(TOP, q) and re.search(r"시군구|동네|(?:[은는한른던난]|높|낮|적|많|어느|무슨|어떤)\S*\s*(?:구|군|시|동|도시|지역|곳)(?=[은는이가\s?]|$)", q) and not re.search(r"언제|(?:어느|무슨|[은던])\s*해", q):
        front = f"시와 군, 구까지 나눈 값은 없어 {names[0]} 전체로 답합니다. "
    years = re.findall(r"((?:19|20)\d\d)\s*년?", q)
    year = years[0] if years else str(today.year - 2) if "재작년" in q else str(today.year - 1) if re.search(r"작년|지난해", q) and not re.search(r"올해|(?:작년|지난해)\s*(?:보다|대비|이랑|하고|에\s*비해)", q) else None
    side = names[0] if names else "전국"
    if kind == "초혼":
        return marry_age(d, side, year, front)
    if kind == "자연":
        return natural(d)
    n = re.search(r"(?<!\d)(\d{1,2}|십|오)\s*년\s*(?:간|동안|사이|새|전|치)", q)
    kinds = [k for pat, k in MANY if re.search(pat, q)]
    if (n or len(kinds) > 1) and not year and len(names) < 2 and not re.search(TOP, q):
        n = {"십": 10, "오": 5}.get(n[1]) or max(int(n[1]), 1) if n else 10
        a = over(d, kinds or [kind], side, n, front)
        if a:
            return a
    if kind in d["달"]:
        near = "전남광주" if side in ("광주", "전남") else side
        tell = front + (f"달마다의 값은 {side}만 나눈 것이 없어 전남광주 전체로 답합니다. " if near != side else "")
        newest = max(d["달"][kind]["전국"])
        m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월(?!\s*(?:부터|까지|~|-))", q)
        if m and near in d["달"][kind]:
            ym = f"{year or (newest[:4] if int(m[1]) <= int(newest[4:]) else int(newest[:4]) - 1)}{int(m[1]):02d}"
            return one_month(d, kind, near, ym, tell)
        if (re.search(r"올해|최근|요즘|이번\s*달|지난\s*달|금년|다시|(?:작년|지난해)\s*보다", q) or year == newest[:4]) and near in d["달"][kind]:
            return this_year(d, kind, near, "", tell)
    elif re.search(r"올해|금년", q) or year == str(today.year):  # 출산율은 한 해가 끝나야 나온다
        a = this_year(d, "출생아", "전남광주" if side in ("광주", "전남") else side, "", front + "올해 출산율은 아직 나오지 않아 태어난 아기 수로 답합니다. ") if kind == "합계출산율" else None
        return a or _no(f"{eun(NAME[kind])} {max(d['해'][kind]['전국'])}년까지 있습니다.") | {"예시": ASKS}
    if len(names) > 1:
        return versus(d, kind, names, year)
    if re.search(TOP + r"|(?:많이|적게|덜)\s*(?:하는|낳는|태어나는|죽는)\s*(?:시도|도시|지역|곳|동네|데)|(?:많은|적은|높은|낮은)\s*(?:시도|도시|지역|곳|동네|데)|(?:많이|적게|덜)\s*(?:해|하는|낳는|낳아)\S*\s*(?:시도\s*)?(?:어디|어느)|어디서?\s*(?:제일\s*|가장\s*)?(?:많이|적게)", q) and re.search(WHERE + r"|[시도군구](?=[은는이가\s?]|$)", q) and not names and not re.search(r"(?:[한은던]|어느|무슨)\s*해(?=[는가\s?]|$)|언제|년도|연도", q):
        return ranking(d, kind, q, year, data.town)
    return yearly(d, kind, side, year, q, front)
