"""하루나 한 달을 단위로 묻는 전기 질문 — 「도매가격 가장 싼 날」 「전기 가장 적게 쓴 날」 「요즘 태양광 하루에 얼마나」 「월별 발전원 비중」.

전에는 날을 물어도 가장 낮았던 한 시간으로, 하루의 양을 물어도 평균 출력(MW)으로, 달마다를 물어도 최근 4주로 답했다(2026-12-30).
전기를 가장 많이 쓴 날은 가장 많이 쓴 한 시간(최대수요)으로 고르는 것이 보통이라 planner와 habit.top_days에 그대로 둔다.
"""

import re

import pandas as pd

from . import words
from .fuel import CREDIT, _said, attach
from .fuel_hours import OWN, _un
from .planner import SCAN, RulePlanner, check

MOST = r"(?:제일|가장|젤)\s*"
DAY = rf"{MOST}(?P<w>싼|쌌던|싸던|저렴한|저렴했던|낮은|낮았던|비싼|비쌌던|높은|높았던|적게\s*(?:쓴|쓰는|썼던|사용한)|적었던|적은)\s*날(?!씨)"
NOT_DAY = r"요일|시간|몇\s*시|(?<![가-힣])때|(?:무슨|어느|어떤|몇)\s*(?:달|월)|기온|온도|날씨|비교|보다|톱|\d+\s*(?:개|곳|일\s*만)|순위|순서|예측|예상|내일|모레|다음|평일|주말|휴일|발전|원전|석탄|가스|태양광|새벽|아침|저녁|점심|(?<![가-힣])[낮밤](?=[에\s])|왜|추석|설날|연휴|크리스마스|신정"
SHARE = r"(?:월별|달마다|매달|매월|월마다|달별)(?=.*(?:비중|비율|몇\s*(?:%|퍼센트|프로)))|(?:비중|비율)\S*\s*(?:월별|달마다|매달|매월)"
AMOUNT = r"하루(?:에|에는|동안|\s*평균)?\s*(?:발전량\S*\s*)?(?:대략\s*|보통\s*|평균\s*)?(?:얼마나|얼마|몇\s*(?:MWh|메가|GWh|기가)\S*|발전량)"
SOURCES = ["원자력", "석탄", "가스", "태양광", "신재생", "수력"]


def _span(a, b):
    return f"{a}~{b}" if a != b else f"{a}"


def low_day(q, data, today):
    """하루 평균으로 가장 싼 · 비싼 날, 가장 적게 쓴 날."""
    m = re.search(DAY, q)
    price = re.search(r"SMP|smp|도매|전력\s*가격", q)
    if not m or len(re.findall(MOST, q)) > 1 or re.search(NOT_DAY, q) or not price and not re.search(r"전기|전력|수요|사용량", q) or re.search(r"요금|전기\s*(?:세|료)", q):
        return None
    low = bool(re.match(r"싼|쌌|싸|저렴|낮|적", m["w"]))
    if not price and not low or bool(price) == bool(re.match("적", m["w"])):
        return None
    plan = RulePlanner().plan(q, data, today)
    steps = check(plan, data)[0] if plan["답할_수_있음"] else []
    steps = [s for s in steps if s["종류"] in ("요약", "가격")]
    if not steps or any(s["비교_시작"] for s in steps) or plan.get("뺀_말"):
        return None
    a, b = steps[0]["시작"], steps[0]["끝"]
    x = (data.smp["SMP"] if price else data.demand).dropna()[str(a):f"{b} 23:59"]
    day = x.groupby(x.index.normalize()).agg(["mean", "count"])
    day = day[day["count"] == 24]["mean"].sort_values(ascending=low)
    if len(day) < 3:
        return None
    say = (lambda v: f"{v:,.2f}원/kWh") if price else (lambda v: f"{v:,.0f}MW")
    what = f"도매가격(SMP)이 가장 {'쌌던' if low else '비쌌던'}" if price else "전기를 가장 적게 쓴"
    text = f"{_span(a, b)}에 {what} 날은 {day.index[0]:%Y-%m-%d}({'월화수목금토일'[day.index[0].dayofweek]})입니다. 하루 평균 {say(day.iloc[0])}였습니다. 그다음은 " + ", ".join(f"{t:%Y-%m-%d}({say(v)})" for t, v in day.iloc[1:3].items()) + "입니다."
    t = x.idxmin() if low else x.idxmax()
    text += f" 한 시간으로 보면 {t:%Y-%m-%d} {t.hour}시의 {say(x[t])}가 가장 {('쌌' if low else '비쌌') if price else '적었'}습니다. 이 기간의 평균은 {say(x.mean())}입니다."
    top = day.iloc[:10]
    return {"됨": True, "답": plan.get("앞말", "") + text, "읽은 뜻": f"{what} 날, {_span(a, b)}", "메모": ["출처: 한국전력거래소"], "줄": [],
            "그래프": [{"꼴": "막대", "제목": f"{what} 날", "단위": "원/kWh" if price else "MW", "x": [f"{t:%Y-%m-%d}" for t in top.index], "값": [{"이름": "하루 평균", "y": [round(float(v), 2 if price else 0) for v in top]}]}],
            "예시": ["올해 전기 가장 적게 쓴 날은?" if price else "올해 도매가격 가장 싼 날은?", "요즘 도매가격 몇 시에 제일 싸?"]}


def shares(q, data, today):
    """달마다의 발전원 비중. 해를 말하지 않으면 최근 열두 달."""
    from .ever import _span as said_span
    said = _said(q)
    if not re.search(SHARE, q) or not (said or re.search(r"발전|전원", q)) or re.search(r"보다|비교|집값|인구|거래", q) or len(said) > 3:
        return None
    attach(q, data)
    g, read = data.gen.dropna(how="all"), words.plain(q, today, data.demand.dropna(), data.smp["SMP"].dropna())
    if SCAN.search(read):
        g, _ = said_span(g, read, today)
        if g is None or g.empty:
            return None
    n = g.groupby(g.index.to_period("M")).size()
    keep = [p for p in n.index if n[p] >= .6 * p.days_in_month * 24]
    keep = keep if SCAN.search(read) else [p for p in keep if p < pd.Period(today, "M")][-12:]
    if len(keep) < 2:
        return None
    from .narrator import FUEL
    show = said or [(k, FUEL[k][1]) for k in SOURCES if k in FUEL]
    avg = g.groupby(g.index.to_period("M")).mean().fillna(0).loc[keep]
    share = pd.DataFrame({k: avg[names].sum(axis=1) / avg.sum(axis=1) * 100 for k, names in show})
    many = len({p.year for p in keep}) > 1
    say = lambda p, full=True: f"{p.year}년 {p.month}월" if full else f"{p.month}월"  # noqa: E731
    span = f"{say(keep[0])}~{say(keep[-1], many)}"
    out = []
    if said:
        for k, _ in show:
            v = share[k]
            out.append(f"{span}에 {k} 비중이 가장 높았던 달은 {say(v.idxmax(), many)}({v.max():.1f}%), 가장 낮았던 달은 {say(v.idxmin(), many)}({v.min():.1f}%)입니다." + (" 달마다 보면 " + ", ".join(f"{say(p, many and (i == 0 or p.month == 1))} {x:.1f}%" for i, (p, x) in enumerate(v.items())) + "입니다." if len(show) == 1 else ""))
    else:
        first = share.idxmax(axis=1)
        tops = list(dict.fromkeys(first))
        out.append(f"{span}에 달마다 비중이 가장 컸던 발전원은 " + (f"모두 {tops[0]}입니다." if len(tops) == 1 else ", ".join(f"{k}({', '.join(f'{p.month}월' for p in first.index[first == k])})" for k in tops) + "입니다."))
        out.append("달마다의 비중은 " + ", ".join(f"{k} {share[k].min():.1f}~{share[k].max():.1f}%" for k in share) + " 사이였습니다.")
    text = " ".join(out)
    part = [p for p in keep if n[p] < .9 * p.days_in_month * 24]
    text += f" {', '.join(say(p, many) for p in part)}은 자료가 있는 시간으로만 계산했습니다." if part else ""
    if "신재생" in share:
        text += " 이 자료의 신재생에는 태양광이 들어 있지 않습니다."
    if any(k == "태양광" for k, _ in show):
        text += OWN
    return {"됨": True, "답": text, "읽은 뜻": f"달마다 {', '.join(share) if said else '발전원'} 비중, {span}", "메모": [CREDIT],
            "줄": ["| 달 | " + " | ".join(share) + " |", "| --- |" + " --- |" * len(share.columns), *(f"| {say(p)} | " + " | ".join(f"{x:.1f}%" for x in r) + " |" for p, r in zip(keep, share.values))],
            "그래프": [{"꼴": "선", "제목": "달마다 발전량에서 차지하는 비중", "단위": "%", "x": [f"{p.year}-{p.month:02d}" for p in keep], "값": [{"이름": k, "y": [round(float(x), 1) for x in share[k]]} for k in share]}],
            "예시": ["작년과 올해 원전 비중 비교", "어제 원자력 비중은?"]}


def amount(q, data, today):
    """「요즘 태양광 하루에 얼마나」. 하루에 만드는 양은 MW가 아니라 MWh다."""
    said = _said(q)
    if len(said) != 1 or not re.search(AMOUNT, q) or re.search(r"보다|비교|내일|모레|예측|예상|까(?:요)?\s*[?.!]*$|비중|시간|가격|요금|집|아파트|설치|패널|주가|kW(?!h)|시\s*(?:에|쯤)|낮|밤|새벽", q):
        return None
    attach(q, data)
    plan = RulePlanner().plan(re.sub(AMOUNT, " 발전량 ", q), data, today)
    steps = check(plan, data)[0] if plan["답할_수_있음"] else []
    if len(steps) != 1 or steps[0]["종류"] != "발전원" or steps[0]["비교_시작"] or steps[0]["시작"] == steps[0]["끝"]:
        return None
    (k, names), a, b = said[0], steps[0]["시작"], steps[0]["끝"]
    g = data.gen.dropna(how="all")[str(a):f"{b} 23:59"]
    n = g.groupby(g.index.normalize()).size()
    day = g[names].sum(axis=1).groupby(g.index.normalize()).sum()[n[n == 24].index]
    if len(day) < 5:
        return None
    say = lambda v: f"{v:,.0f}MWh"  # noqa: E731
    p = g[names].mean().fillna(0).sum() / g.mean().fillna(0).sum() * 100
    text = (f"{_un(k)} {_span(day.index[0].date(), day.index[-1].date())}에 하루 평균 {say(day.mean())}를 만들었습니다. 전체 발전량의 {p:.1f}%입니다. "
            f"가장 많이 만든 날은 {day.idxmax():%Y-%m-%d}({say(day.max())}), 가장 적게 만든 날은 {day.idxmin():%Y-%m-%d}({say(day.min())})입니다.")
    text += OWN if k == "태양광" else " 이 자료의 신재생에는 태양광이 들어 있지 않습니다." if k == "신재생" else ""
    return {"됨": True, "답": plan.get("앞말", "") + text, "읽은 뜻": f"하루에 만든 {k} 전기의 양", "메모": [CREDIT], "줄": [],
            "그래프": [{"꼴": "선", "제목": f"날마다 만든 {k} 전기", "단위": "MWh", "x": [f"{t:%Y-%m-%d}" for t in day.index], "값": [{"이름": k, "y": [round(float(v)) for v in day]}]}] if len(day) <= 62 else [],
            "예시": ["내일 태양광 많이 나올까?", "태양광은 몇 시에 제일 많이 나와?"]}


def price_today(q, data, today):
    """「도매가격 어제랑 오늘 비교」인데 오늘 값이 아직 없는 새벽. 오늘의 예측과 비교한다."""
    if not re.search(r"SMP|smp|도매|전력\s*가격", q) or not ("어제" in q and "오늘" in q) or re.search(r"시간|몇\s*시|언제|발전|기온|날씨", q):
        return None
    day = lambda s, d: s.dropna()[str(d):str(d)] if len(s) else s  # noqa: E731
    yesterday = (pd.Timestamp(today) - pd.Timedelta(days=1)).date()
    old, new = day(data.smp["SMP"], yesterday), day(data.price_model, today)
    if len(day(data.smp["SMP"], today)) or len(old) < 20 or len(new) < 20:
        return None
    a, b = float(new.mean()), float(old.mean())
    gap = a - b
    head = "오늘 도매가격(SMP)은 어제와 비슷할 것으로 예측합니다." if abs(gap) < 1 else f"오늘 도매가격(SMP)은 어제보다 평균 {abs(gap):.1f}원/kWh {'비쌀' if gap > 0 else '쌀'} 것으로 예측합니다."
    front = "오늘 가격은 아직 나오지 않아 우리 모델의 예측으로 답합니다. "
    return {"됨": True, "답": f"{front}{head} 평균은 오늘 예측이 {a:.1f}원/kWh, 어제 실제가 {b:.1f}원/kWh입니다.", "읽은 뜻": "오늘 도매가격 예측, 어제 실제", "메모": ["출처: 직접 만든 모델, 한국전력거래소"], "줄": [],
            "그래프": [{"꼴": "선", "제목": "시각마다 도매가격", "단위": "원/kWh", "x": [f"{h}시" for h in range(24)],
                      "값": [{"이름": n, "점선": n == "오늘 예측", "y": [None if pd.isna(v) else round(float(v), 1) for v in s.groupby(s.index.hour).mean().reindex(range(24))]} for n, s in (("오늘 예측", new), ("어제", old))]}],
            "예시": ["내일 도매가격 얼마야?"]}


def reply(question, data, today):
    q = " ".join(question.split())
    return low_day(q, data, today) or shares(q, data, today) or amount(q, data, today) or price_today(q, data, today)
