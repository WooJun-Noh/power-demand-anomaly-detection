"""「고용률 높은 시군구는?」 「일자리 구하기 쉬운 시 어디야?」 「부평구 고용률 얼마야?」에 답한다. 시와 군, 구마다의 고용률과 취업자 수다(시도와 전국은 figures.py).

숫자는 facts/stats.py가 KOSIS 지역별고용조사에서 받아 낸 ask/jobs_town.json에서만 가져온다. 물을 때 받는다(live.Missing). 한 해에 두 번 나오고, 철에 따라 달라 가장 최근 것과 같은 반기끼리만 견준다. 세종은 표에 없다.
일터가 아니라 사는 곳으로 센 값이다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .births import AHEAD_SAY, TOP, WAIT, i
from .births_town import OLD, UNIT, WHO, spots
from .facts import asked
from .money import _bar, _no, _table

SHEET = "ask/jobs_town.json"
CREDIT = "국가데이터처 지역별고용조사(KOSIS)"
ASKS = ["고용률이 가장 높은 시군구는?", "부평구 고용률 얼마야?", "고용률이 가장 높은 시도는?"]
RATE = r"고용[률율]|취업자"
EASY = r"(?:일자리|직장|취업|취직)(?:을|를|이|도|가)?\s*(?:(?:제일|가장|잘)\s*)*(?:구하기|찾기|얻기|하기)?(?:에|가)?\s*(?:(?:제일|가장|잘)\s*)*(?:쉬운|좋은|잘\s*되는|되는|수월한|힘든|어려운|안\s*되는)"
NOT = r"청년|20대|30대|60대|노인|어르신|고령\s*(?:자|층|인구|화)|여성|여자|남자|남성|대학|졸업|학과|시도(?![가-힣])|공무원|외국|살기|집값|전세|월세|아파트"


def out(text, read, lines=(), charts=()):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def workers(v):
    return "-" if v is None else f"{v * 1000:,.0f}명"


def reply(q, data, today):
    if data.live is None or data.town is None or not re.search(rf"{RATE}|{EASY}", q) or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}", q):
        return None
    got = asked(data.town, q)
    if got is None and not OLD.search(q):
        return None
    small = bool(got) and any(level not in ("시도", "나라") for _, level, _ in got) or bool(OLD.search(q))
    side = bool(got) and len(got) == 1 and got[0][1] == "시도"
    ask, who = re.search(UNIT, q), re.search(WHO, q)
    who = who or re.search(r"(?:쉬운|좋은|되는|높은|낮은|힘든|어려운)\s*(구|군|시|동|동네|도시)(?=[은는이가에의\s?.!]|$)", q)
    rank = bool(re.search(rf"{TOP}|높|낮|{EASY}|많|적", q) and (ask or who or side and re.search(r"곳|어디|지역|데(?=[는가\s?.!]|$)", q)))
    if not small and not rank:
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    at, ys = d["값"], d["해"]
    names, front, sides = spots(data.town, q, at, ys[-1]) or (None, "", [])
    if names is None:
        return None
    m = re.search(r"((?:19|20)\d\d)\s*년?", q)
    y = m[1] if m else ys[-1]
    if y not in ys:
        if int(y) < int(ys[0]):
            return _no(f"구와 시, 군의 고용률은 {ys[0]}년부터 있습니다.") | {"예시": ASKS}
        y = ys[-1]
    n, half = ys.index(y), f"{y}년 {d['반']}"
    if m and m[1] != y or re.search(r"작년|지난해|올해", q) and str(today.year) != y:
        front += f"가장 최근에 나온 {half} 값으로 답합니다. "
    note = "15세가 넘은 주민 가운데 일하는 사람의 비율이고, 일터가 아니라 사는 곳으로 셌습니다. 한 해에 두 번 조사합니다."
    if re.search(EASY, q) and not re.search(RATE, q):
        front += "일자리를 구하기 쉬운지는 고용률로 답합니다. "
    if len(names) > 1:
        rows = sorted(((k, at[k][0][n], at[k][1][n]) for k in names), key=lambda r: -r[1])
        text = f"{half} 고용률은 {i(rows[0][0])} {'가장' if len(rows) > 2 else '더'} 높습니다. {', '.join(f'{k} {v:.1f}%' for k, v, _ in rows)}입니다. "
        return out(front + text + note, f"{', '.join(names)} 고용률 비교", _table(["곳", "고용률", "취업자"], [(k, f"{v:.1f}%", workers(w)) for k, v, w in rows]), [_bar(f"{half} 고용률", "%", [(k, v) for k, v, _ in rows])])
    if names:
        k = names[0]
        r, w = at[k]
        if r[n] is None:
            return _no(f"{k}의 {half} 고용률은 자료에 없습니다.") | {"예시": ASKS}
        text = f"{half} {k}의 고용률은 {r[n]:.1f}%입니다. "
        area = k.split()[0]
        kin = sorted((v[0][n] for t, v in at.items() if t.startswith(area + " ") and v[0][n] is not None), reverse=True)
        if len(kin) > 2:
            p = kin.index(r[n]) + 1
            top = p <= (len(kin) + 1) / 2
            p = p if top else kin[::-1].index(r[n]) + 1
            text += f"{area} 안의 {len(kin)}곳 가운데 {'가장' if p == 1 else f'{p}번째로'} {'높' if top else '낮'}습니다. "
        if n and r[n - 1] is not None:
            gap = r[n] - r[n - 1]
            text += f"한 해 전({r[n - 1]:.1f}%)" + (f"보다 {abs(gap):.1f}%p {'올랐' if gap > 0 else '내렸'}습니다. " if abs(gap) >= .05 else "과 같습니다. ")
        text += f"일하는 주민은 {workers(w[n])}쯤입니다. " if w[n] else ""
        xs = [m for m, a in enumerate(r) if a is not None]
        return out(front + text + note, f"{k} 고용률", _table(["해", f"고용률({d['반']})", "취업자"], [(f"{ys[m]}년", f"{r[m]:.1f}%", workers(w[m])) for m in reversed(xs)]), [{"꼴": "선", "제목": f"{k} 고용률({d['반']})", "단위": "%", "x": [f"{ys[m]}-01-01" for m in xs], "값": [{"이름": k, "y": [r[m] for m in xs]}]}])
    if not rank or len(sides) > 1:
        return None
    unit, area = ("" if ask else who[1] if who else ""), sides[0] if sides else ""
    if unit in ("동", "동네"):
        front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
    full = {k: v for k, v in at.items() if v[0][n] is not None and (not area or k.startswith(area + " "))}
    some = {k: v for k, v in full.items() if k[-1] == unit} if unit in ("구", "군", "시") else {k: v for k, v in full.items() if k[-1] in "구시"} if unit == "도시" else full
    some = some if len(some) > 1 else full
    if len(some) < 2:
        return None
    low = bool(re.search(r"낮|적|힘든|어려운|안\s*되는|꼴찌|꼴등|최저|하위", q))
    cut = lambda k: k.split(" ", 1)[1] if area else k  # noqa: E731
    rows = sorted(((cut(k), v[0][n], v[1][n]) for k, v in some.items()), key=lambda r: r[1], reverse=not low)
    what = unit if unit in ("구", "군", "시", "도시") and len(some) < len(full) else "곳"
    text = f"{half}에 {f'{area}에서 ' if area else ''}고용률이 가장 {'낮' if low else '높'}은 {what}{'은' if what in ('곳', '군') else '는'} {rows[0][0]}({rows[0][1]:.1f}%)입니다. 그다음은 {', '.join(f'{k}({v:.1f}%)' for k, v, _ in rows[1:5])}입니다. "
    if what in ("곳", "군", "시") and not low:
        text += "농사를 짓는 사람이 많은 곳은 나이가 들어서도 일하는 사람이 많아 높게 나옵니다. "
    text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. " if area == "인천" else ""
    return out(front + text + note, f"{half} {f'{area} ' if area else ''}시군구별 고용률", _table(["곳", "고용률", "취업자"], [(k, f"{v:.1f}%", workers(w)) for k, v, w in rows[:60]]), [_bar(f"{half} 고용률", "%", [(k, v) for k, v, _ in rows[:12]])])
