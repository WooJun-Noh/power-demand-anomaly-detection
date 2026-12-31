"""찾은 것을 문장으로 쓴다. 제목 하나만 읽어도 뜻이 통해야 한다(알림에는 제목만 간다). 까닭은 모르므로 적지 않는다."""

import re

import pandas as pd

ENGLISH = {"V": 0, "C": 0, "T": 0, "D": 0, "L": 1, "M": 1, "N": 1, "R": 1}  # TV가, PC가
CLOSED = {"0": 1, "1": 1, "3": 1, "6": 1, "7": 1, "8": 1}


def closed(word):
    """받침으로 끝나는지."""
    c = word.rstrip(")」 ")[-1]
    return (ord(c) - 0xAC00) % 28 > 0 if "가" <= c <= "힣" else bool(ENGLISH.get(c.upper(), CLOSED.get(c, 0)))


def josa(word, pair):
    """josa("쌀값", "이가") → 「쌀값이」."""
    return word + pair[0 if closed(word) else 1]


def num(v, d=1):
    s = f"{v:,.{d}f}"
    return s[1:] if s.startswith("-") and not any(c in "123456789" for c in s) else s


def when(t, today=None):
    """「2026년 11월」 「2026년 12월 30일」. today가 있으면 올해의 날은 해를 뺀다."""
    if isinstance(t, pd.Period):
        return f"{t.year}년 {t.month}월"
    return ("" if today and t.year == today.year else f"{t.year}년 ") + f"{t.month}월 {t.day}일"


def years(line, f):
    """제목에 넣을 「7년 2개월 만에」. 기록이 있는 동안 처음이면 「2019년 이후」."""
    x = line.x
    if f.first:
        return f"{x.index[0].year}년 이후"
    m = f.back if line.freq == "M" else round((x.index[f.at] - x.index[f.then]).days / 30.44)
    y, m = divmod(m, 12)
    return (f"{y}년 " if y else "") + (f"{m}개월 " if m else "") + "만에"


def since(line, f, so, most, today):
    """「이만큼 오른 것은 2021년 8월(23.1%) 이후 처음입니다.」 so는 「오른」, most는 「가장 많이 오른 것입니다」."""
    x = line.x
    if f.first:
        return f"{x.index[0].year}년 {x.index[0].month}월부터의 기록에서 {most}."
    was = num(abs(x.iloc[f.then]) if line.kind in MOVES else x.iloc[f.then], line.digits)
    if (x.iloc[f.then] < x.iloc[f.at]) == f.up:  # 그때 값이 지금보다 덜했지만 차이가 작아 같은 것으로 본 때다
        return f"{when(x.index[f.then], today)}({was}{line.unit}) 뒤로 이만큼 {so} 적이 없습니다."
    return f"이만큼 {so} 것은 {when(x.index[f.then], today)}({was}{line.unit}) 이후 처음입니다."


MOVES = ("변화", "석 달 변화", "석 달 새", "차이", "하루 새", "이레")
PRICE = re.compile(r"(?:값|[료비세]|요금|비용|등록금|물가|코스피|코스닥|나스닥 100|S&P 500|다우|필라델피아 반도체)$")
SAY = {  # 끝맺는 말 → (「올랐습니다」, 「오른」, 폭의 이름)
    "오르": ("올랐습니다", "오른", "오름폭"), "내리": ("내렸습니다", "내린", "내림폭"), "늘": ("늘었습니다", "늘어난", "늘어난 폭"), "줄": ("줄었습니다", "줄어든", "줄어든 폭"),
    "높아지": ("높아졌습니다", "높아진", "높아진 폭"), "낮아지": ("낮아졌습니다", "낮아진", "낮아진 폭"), "떨어지": ("떨어졌습니다", "떨어진", "떨어진 폭")}
BE = {"높": ("높습니다", "높았습니다", "높은"), "낮": ("낮습니다", "낮았습니다", "낮은"), "비싸": ("비쌉니다", "비쌌습니다", "비싼"), "싸": ("쌉니다", "쌌습니다", "싼"), "많": ("많습니다", "많았습니다", "많은"), "적": ("적습니다", "적었습니다", "적은")}


def moved(line, v):
    up, down = ("높아지", "낮아지") if line.kind == "차이" else ("오르", "떨어지") if line.kind == "하루 새" else ("오르", "내리") if PRICE.search(line.name) else ("늘", "줄")
    return SAY[up if v > 0 else down]


def state(line, up):
    n = line.name
    a, b = ("비싸", "싸") if n.endswith(("값", "가격")) else ("많", "적") if n.endswith(("사용량", "주택", "강수량")) else ("높", "낮")
    return BE[a if up else b]


def write(line, f, today):
    """(제목, 근거)."""
    v, t, n, d = float(line.x.iloc[f.at]), line.x.index[f.at], line.name, line.digits
    at, ago, size = when(t, today), years(line, f), num(abs(v), d) + line.unit
    if line.kind in MOVES:
        did, so, width = moved(line, v)
        big = (v > 0) == f.up
        if line.kind == "이레":
            did, so = ("많았습니다", "많은") if v > 0 else ("적었습니다", "적은")
            body = f"{when(t - pd.Timedelta(days=6), today)}부터 {when(t, today)}까지를 한 해 전 같은 요일끼리 비교했습니다."
            if big:
                return f"지난 이레 동안 쓴 전기가 한 해 전보다 {size} {did}", f"{body} {since(line, f, so, f'가장 크게 {so} 것입니다', today)}"
            return f"지난 이레 동안 쓴 전기가 한 해 전과 비교해 {ago} 가장 {'적' if v > 0 else '많'}이 {'늘' if v > 0 else '줄'}었습니다", f"{body} {size} {did}."
        far = {"변화": "한 해 사이", "석 달 변화": "지난해 같은 때보다", "석 달 새": "석 달 사이", "차이": "한 해 전보다", "하루 새": "하루 사이"}[line.kind]
        title = f"{josa(n, '이가')} {far} {size} {did}" if big else f"{n} {josa(width, '이가')} {ago} 가장 작습니다"
        tail = since(line, f, so if big else f"적게 {so}", f"가장 {'많이' if big else '적게'} {so} 것입니다", today)
        if line.kind == "차이":
            now, old = float(line.raw[t]), float(line.raw[t - 12])
            return title, f"{at} {josa(n, '은는')} {num(now)}%, 한 해 전에는 {num(old)}%였습니다. {tail}"
        if line.kind == "하루 새":
            now = float(line.raw[t])
            return title, f"{at}의 하루 평균기온은 {num(now)}°C, 전날은 {num(now - v)}°C였습니다. {tail}"
        span = f"{(t - 2).year}년 {(t - 2).month}월부터 {t.month}월까지" if line.kind == "석 달 변화" else f"{at}"
        small = "" if big else f" {size} {so} 것입니다."
        body = {"변화": f"{span} 값을 한 해 전과 비교했습니다.", "석 달 변화": f"{span} 석 달을 더해 한 해 전과 비교했습니다.", "석 달 새": f"{span} 마지막 날의 지수를 석 달 전과 비교했습니다."}[line.kind]
        if "수" in line.more:
            body = f"{span}까지 석 달과 한 해 전 석 달에 모두 계약된 같은 집 {int(line.more['수'].iloc[f.at]):,}곳을 비교했습니다."
        return title, f"{body}{small} {tail}"
    now, was, so = state(line, f.up)
    value = num(v, d) + ("" if line.unit in ("%", "원", "°C", "µg/m³", "", "mm", "호") else " ") + line.unit
    tail = since(line, f, so, f"가장 {so} 값입니다", today)
    if line.kind in ("값", "요즘"):
        if line.key.startswith("환율|"):
            return f"{josa(n, '이가')} {ago} 가장 {now}", f"{at} 마지막 날 {line.more['앞']}에 {josa(value, '이가')} 되었습니다. {tail}"
        return f"{josa(n, '이가')} {ago} 가장 {now}", f"{at} {josa(line.what if line.kind == '요즘' else n, '은는')} {value}입니다. {tail}"
    if line.key.startswith("전기|최"):  # 하루 가운데 가장 많이(적게) 쓴 때
        most = "많이" if line.key.endswith("최대") else "적게"
        same = (most == "많이") == f.up
        title = f"{at} 전기 사용량이 {ago} 가장 {was}" if same else f"{at} 하루 중 가장 {most} 쓴 때의 전기 사용량이 {ago} 가장 {was}"
        return title, f"하루 가운데 전기를 가장 {most} 쓴 한 시간에 {value}를 썼습니다. {tail}"
    return f"{at} {josa(n, '이가')} {ago} 가장 {was}", f"{josa(line.what, '은는')} {value}입니다. {tail}"


CUT = {"오르": "상승", "내리": "하락", "늘": "증가", "줄": "감소", "높아지": "상승", "낮아지": "하락", "떨어지": "하락"}
BRIEF = {"하루 중 전기를 가장 많이 쓴 때의 사용량": "하루 최대 전기 사용량", "하루 중 전기를 가장 적게 쓴 때의 사용량": "하루 최소 전기 사용량", "온라인쇼핑으로 산 돈": "온라인쇼핑", "실업급여를 받은 사람": "실업급여 받은 사람"}


def brief(line, f):
    """휴대폰의 한 줄에 들어갈 짧은 제목. 「월세 한 해 새 1.9% 상승」 「달러 환율 2년 만에 최고」."""
    n, v = BRIEF.get(line.name, line.name).replace("에서 팔린 아파트", " 아파트 거래"), float(line.x.iloc[f.at])
    if line.kind in MOVES and (v > 0) == f.up:
        if line.kind == "이레":
            return f"지난 이레 전기 사용 {num(abs(v), line.digits)}% {'증가' if v > 0 else '감소'}"
        did = next(k for k, x in SAY.items() if x == moved(line, v))
        return f"{n} {'하루 새' if line.kind == '하루 새' else '석 달 새' if line.kind == '석 달 새' else '한 해 새'} {num(abs(v), line.digits)}{line.unit} {CUT[did]}"
    if line.kind in MOVES:
        return f"{n} {moved(line, v)[2]} {years(line, f)} 최소"
    return f"{n} {years(line, f)} {'최고' if f.up else '최저'}"


def chart(line, f, most=110):
    """근거 그래프. 마지막으로 이만했던 때보다 조금 앞부터 지금까지. 길면 칸마다 가장 튀는 값을 남겨, 줄여도 「이후 가장」이 그림에서 맞게 한다."""
    x = line.x
    a = 0 if f.first else max(0, f.then - max(3, f.back // 12))
    a = min(a, max(0, f.at - 23))
    keep = list(range(a, f.at + 1))
    if len(keep) > most:
        size = len(keep) / most
        cut = [keep[int(k * size):int((k + 1) * size)] for k in range(most)]
        pick = max if f.up else min
        got = {pick(c, key=lambda i: x.iloc[i]) for c in cut if c} | {a, f.at} | ({f.then} if f.then is not None else set())
        keep = sorted(got)
    return {"단위": line.unit, "자리": line.digits, "이름": {"변화": "한 해 전보다", "석 달 변화": "석 달을 더해 한 해 전과 비교", "석 달 새": "석 달 전보다", "차이": "한 해 전보다", "하루 새": "하루 전보다", "이레": "한 해 전 같은 이레보다"}.get(line.kind, line.name),
            "때": [str(t) if isinstance(t, pd.Period) else f"{t:%Y-%m-%d}" for t in x.index[keep]], "값": [round(float(v), 2) for v in x.iloc[keep]],
            "짚은": len(keep) - 1, "그때": keep.index(f.then) if f.then is not None else None}
