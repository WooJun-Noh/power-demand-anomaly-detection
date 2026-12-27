"""「도매가격 0원이었던 적 있어?」 「9만MW 넘은 적 있어?」 「태양광이 원전보다 많을 때도 있어?」에 답한다.

평균이나 최고만으로는 있었는지 없었는지 알 수 없으므로, 모아 둔 시간을 하나씩 세어 본다. 그런 질문이 아니면 None.
"""

import re

import pandas as pd

from . import words

EVER = r"(?:적|때|날|시간|순간)(?:이|가|은|도)?\s*(?:있|없)|넘은|넘었|넘긴|넘겼"
AHEAD = r"내일|모레|앞으로|다음|예측|예상|전망|넘을|[을를]까"
OVER, UNDER = r"넘|이상|위로|돌파|찍", r"아래|밑|이하|미만|떨어|안\s*(?:되|돼|된|됐)"
PRICE = r"SMP|smp|도매가격|(?:전기|전력)\s*(?:값|가격)"
WON = r"(\d[\d,]*(?:\.\d+)?)\s*원"
POWER = r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*(?:MW|메가와트)?|MW|메가와트|GW|기가와트)"
CREDIT = "출처: 한국전력거래소"


def _count(hit, base):
    """몇 시간이었고 언제였는지."""
    n, days = int(hit.sum()), hit[hit].index
    if n == 1:
        return f"자료가 있는 {base:,}시간 가운데 한 시간뿐입니다."
    text = f"자료가 있는 {base:,}시간 가운데 {n:,}시간입니다. 처음은 {days[0]:%Y-%m-%d %H}시, 가장 최근은 {days[-1]:%Y-%m-%d %H}시입니다."
    by = pd.Series(days.hour).value_counts().sort_index()
    return text + (f" 하루 중에는 {by.idxmax()}시에 가장 많았습니다({by.max()}번)." if n >= 10 and n < base * .3 else "")


def _years(hit):
    """해마다 몇 시간이었는지 막대그래프. 두 해가 안 되면 빈 목록."""
    by = hit.groupby(hit.index.year).sum()
    if len(by) < 2:
        return []
    return [{"꼴": "막대", "제목": "해마다 그랬던 시간", "단위": "시간", "x": [f"{y}년" for y in by.index], "값": [{"이름": "시간", "y": [int(v) for v in by]}]}]


def _span(x, q, today):
    """질문이 말한 기간의 값과 그 기간의 이름. 말하지 않았으면 자료 전체."""
    from .planner import SCAN, _periods
    if SCAN.search(q):
        ps = _periods(q, today, x.index.max().date())
        if len(ps) != 1:
            return None, ""
        a, b = ps[0]
        return x[str(a):f"{b} 23:59"], f"{a}~{b}" if a != b else f"{a}"
    return x, f"{x.index[0]:%Y-%m-%d}~{x.index[-1]:%Y-%m-%d}"


def reply(question, data, today):
    from .narrator import FUEL
    from .planner import cannot
    q = words.spell(question)
    if not re.search(EVER, q) or re.search(AHEAD, q) or re.search(r"전기\s*(?:요금|세|료)", q):
        return None
    won, mw = re.search(WON, q), re.search(POWER, q)
    fuels = sorted((m.start(), k) for k, (pat, _) in FUEL.items() for m in [re.search(pat, q)] if m)
    under, over = re.search(UNDER, q), re.search(OVER, q)
    if won and re.search(PRICE, q):
        x, rest = data.smp["SMP"].dropna(), re.sub(rf"{WON}\S*|{PRICE}", " ", q)
    elif mw and not fuels:
        x, rest = data.demand.dropna(), re.sub(rf"{POWER}\S*", " ", q)
    elif len(fuels) == 2 and "보다" in q and not won and not mw:
        x, rest = data.gen.dropna(how="all"), q
    else:
        return None
    rest = words.plain(re.sub(rf"(?:{OVER}|{UNDER})\S*|(?:적|때|날|시간|순간)(?:이|가|은|도)?\s*(?=있|없)", " ", rest), today, x, x) if len(x) else ""
    if x.empty or cannot(rest):
        return None
    try:
        x, span = _span(x, rest, today)
    except ValueError:
        return None
    if x is None:
        return None
    if x.empty:
        return {"됨": False, "답": f"{span}에는 자료가 없어 그런 때가 있었는지 알 수 없습니다."}
    if len(fuels) == 2 and not won and not mw:
        return _more(q, x, span, fuels, FUEL)
    if won:
        n = float(won[1].replace(",", ""))
        if not under and not over and n > 0:
            return None
        hit = x > n if over and not under else x < n if under and n else x <= n
        what, unit = "도매가격(SMP)이", f"{n:,.10g}원"
        state = f"{unit}을 넘은" if over and not under else f"{unit}보다 쌌던" if under and n else f"{unit}이었던"
        far = x.max() if over and not under else x.min()
        end = f"가장 {'비쌌던' if over and not under else '쌌던'} 때는 {(x.idxmax() if over and not under else x.idxmin()):%Y-%m-%d %H}시, {far:,.2f}원/kWh입니다."
    else:
        big = 10000 if mw[2].startswith("만") else 1000 if mw[2][0] in "G기" else 1
        n = float(mw[1].replace(",", "")) * big
        if not under and not over or n < 5000:
            return None
        hit = x < n if under else x > n
        what, state = "전국 전력수요가", f"{n:,.0f}MW{'보다 적었던' if under else '를 넘은'}"
        end = f"가장 {'적게' if under else '많이'} 쓴 때는 {(x.idxmin() if under else x.idxmax()):%Y-%m-%d %H}시, {(x.min() if under else x.max()):,.0f}MW입니다."
    if not hit.any():
        text = f"{span}에 {what} {state} 적은 없습니다. {end} 자료가 있는 {len(x):,}시간을 모두 살펴봤습니다."
    else:
        text = f"{what} {state} 적이 있습니다. {span}에 {_count(hit, len(x))}" + ("" if n == 0 and hit.sum() > 1 else f" {end}")
    return {"됨": True, "답": text, "읽은 뜻": f"{what[:-1]} {state} 때 찾기, {span}", "메모": [CREDIT], "줄": [], "그래프": _years(hit) if hit.any() else [],
            "예시": ["내일 도매가격 예측은?" if won else "작년에 전기 제일 많이 쓴 날은?"]}


def _more(q, g, span, fuels, FUEL):
    """앞에 말한 발전원이 뒤엣것보다 많았던 시간. 「원전보다 태양광이 많을 때」는 「보다」가 붙은 쪽이 견주는 쪽이다."""
    names = [k for _, k in fuels]
    base = next((k for k in names if re.search(rf"(?:{FUEL[k][0]})\s*(?:발전원|발전|에너지)?\s*보다", q)), names[1])
    one = next(k for k in names if k != base)
    a, b = (g[[c for c in FUEL[k][1] if c in g]].sum(axis=1, min_count=1) for k in (one, base))
    both = a.notna() & b.notna()
    a, b = a[both], b[both]
    if a.empty:
        return {"됨": False, "답": f"{span}에는 두 발전원의 자료가 함께 있는 시간이 없습니다."}
    less = bool(re.search(r"적[은을었게]|덜", re.sub(r"적(?:이|도|은)?\s*(?:있|없)", " ", q)))
    ga = lambda n: n + ("이" if (ord(n[-1]) - 0xAC00) % 28 else "가")  # noqa: E731
    word, hit = ("적었던", a < b) if less else ("많았던", a > b)
    near = (a - b).idxmin() if less else (a - b).idxmax()
    here = f"그때 {ga(one)} {a[near]:,.0f}MW, {ga(base)} {b[near]:,.0f}MW였습니다."
    if hit.any():
        text = f"{ga(one)} {base}보다 {word} 때가 있습니다. {span}에 {_count(hit, len(a))} 차이가 가장 컸던 때는 {near:%Y-%m-%d %H}시입니다. {here}"
    else:
        text = f"{span}에 {ga(one)} {base}보다 {word} 때는 없었습니다. 가장 가까웠던 때는 {near:%Y-%m-%d %H}시입니다. {here} 자료가 있는 {len(a):,}시간을 모두 살펴봤습니다."
    if (g.index[-1] - g.index[0]).days < 300:
        text += " 다른 계절의 발전원 자료는 아직 없습니다."
    if "태양광" in (one, base):
        text += " 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{ga(one)} {base}보다 {word} 때 찾기, {span}", "메모": [CREDIT], "줄": [], "그래프": [], "예시": ["어제 원자력 비중은?"]}
