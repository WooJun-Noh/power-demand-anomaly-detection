"""지난 발전원 자료를 붙이고, 「작년과 올해 원전 비중 비교」 「태양광 해마다 늘고 있어?」에 답한다.

쌓이는 자료(data.gen)에는 최근 몇 주만 있다. 그 앞은 해마다 한 파일(analyst/history/gen_<해>.json)이고 넷을 더하면 1.4MB라,
화면은 옛 기간의 발전원을 물을 때만 받는다(live.Missing). 받은 뒤에는 data.gen에 이어 붙여 다른 분석도 함께 쓴다.
"""

import json
import re
from datetime import date, timedelta

import pandas as pd

from . import words
from .analyses import _slice, pair
from .left import lead, power_left
from .live import Missing
from .narrator import FUEL
from .planner import SCAN, YEARLY, RulePlanner, _year_back, check

YEARS = range(2023, 2027)
FULL_FROM = 2024  # 2023년은 3월 28일부터라 한 해를 통째로 비교하지 못한다
NAMES = r"발전원|발전량|원자력|원전|석탄|유연탄|국내탄|가스|LNG|유류|수력|양수|신재생|재생에너지|태양광"
NOT_POWER = r"주가|주식|종목|코스피|코스닥|가스공사|아파트|집값|미세먼지"
DAYS = r"오늘|어제|그제|그저께|지금|이번\s*주|지난\s*주|금주"  # 며칠만 보는 말. 쌓인 자료로 넉넉하다
NEAR = r"오늘|어제|그제|그저께|지금|이번\s*주|지난\s*주|최근|요즘|요새"
FAR = r"작년|지난해|재작년|올해|해마다|매년|20\d\d|년|보다"
TREND = r"늘[고어었]|늘[었는]|줄[고어었]|줄[었는]|추세|추이|변화|변했|바뀌"
AGO = r"(?:작년|지난해|전년)(?:의|에)?\s*(?:같은|이맘때|보다|대비|이랑|과|와|하고|비교|에?\s*비해)"
MOST = r"(?:가장|제일|최고로|최대로?)\s*(?P<w>많|높|적|낮)\S*\s*(?:(?:나온|나왔던|만든|만들었던|발전한|발전했던|생산한|생산했던|돌린|돌렸던)\s*)?(?P<d>날|때|시간|순간|언제)"
MONTH = r"(?:가장|제일|최고로|최대로?)\s*(?P<w>많|높|적|낮)\S*\s*(?:(?:나오|나온|나왔|만드|만든|만들|생산|발전|돌리|돌린)\S*\s*)*(?:달|월|계절|철)(?![가-힣]{2})|(?:몇\s*월|(?:어느|무슨|어떤)\s*(?:달|계절|철)|언제)\S*\s*(?:(?:가장|제일)\s*)?(?P<w2>많|높|적|낮)\S*|(?:월별|달마다|매달|매월)(?![^?]*(?:비중|비율))"
CREDIT = "출처: 한국전력거래소"


def whole_month(gen):
    """쌓인 자료에 지난 4주가 거의 다(95%) 있나. 빈 날이 많으면 「요즘」도 지난 자료를 이어야 「이번 달」과 같은 값이 나온다."""
    have = gen.dropna(how="all")
    return len(have) > 0 and (have.index > have.index[-1] - pd.Timedelta(days=28)).sum() >= 28 * 24 * .95


def attach(question, data):
    """옛 기간의 발전원을 묻는 질문이면 지난 자료를 이어 붙인다. 아직 안 받았으면 live.Missing."""
    if data.gen_full or not re.search(NAMES, f"{question} {words.spell(question)}") or re.search(NOT_POWER, question):
        return
    if re.search(NEAR, question) and not re.search(FAR, question) and (re.search(DAYS, question) or whole_month(data.gen)):
        return
    from .data import HISTORY
    texts = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(HISTORY.glob("gen_20??.json"))]
    if not texts and data.live is not None:
        paths = [f"analyst/history/gen_{y}.json" for y in YEARS]
        need = [p for p in paths if p not in data.live.got]
        if need:
            raise Missing(*need)
        texts = [t for t in map(data.live.get, paths) if t]
        if len(texts) < len(paths):  # 하나라도 못 받으면 해끼리 견준 값이 틀어지므로 쌓인 자료로만 답한다
            return
    if not texts:
        return
    past = pd.concat([pd.DataFrame(t["칸"], dtype=float, index=pd.date_range(t["시작"], periods=len(t["칸"]["원자력"]), freq="h")) for t in texts])
    data.gen = pd.concat([past, data.gen[data.gen.index > past.index[-1]]])  # 겹치는 때는 잘못된 시간을 비워 둔 지난 자료만 쓴다
    data.gen_full = True


def _said(question):
    return [(k, names) for k, (pat, names) in FUEL.items() if re.search(pat, question)]


def _of(g, names):
    """(평균 출력, 비중 %)"""
    avg = g.mean().fillna(0)
    return float(avg[names].sum()), float(avg[names].sum() / avg.sum() * 100)


def _change(new, old):
    """「3.2% 늘었습니다」"""
    r = (new / old - 1) * 100
    return "거의 그대로입니다" if abs(r) < .05 else f"{abs(r):.1f}% {'늘었습니다' if r > 0 else '줄었습니다'}"


def _point(new, old):
    d = round(new, 1) - round(old, 1)
    return "그대로입니다" if abs(d) < .05 else f"{abs(d):.1f}%포인트 {'높아졌습니다' if d > 0 else '낮아졌습니다'}"


def _bars(title, unit, x, values):
    return [{"꼴": "막대", "제목": title, "단위": unit, "x": x, "값": [{"이름": n, "y": y} for n, y in values]}]


def _when(a, b, year):
    """그래프에 적을 기간의 이름. 두 기간의 해가 다르면 해도 적는다."""
    def day(d, before=None):
        same = before and before.year == d.year
        return (f"{d.year}년 " if year and not same else "") + ("" if same and before.month == d.month else f"{d.month}월 ") + f"{d.day}일"
    if a.day == 1 and (b + timedelta(days=1)).day == 1:  # 달을 통째로
        y = f"{a.year}년 " if year else ""
        return y + (f"{a.month}월" if a.month == b.month else f"{a.month}~{b.month}월") if a.year == b.year else f"{a.year}년 {a.month}월~{b.year}년 {b.month}월"
    return day(a) if a == b else f"{day(a)}~{day(b, a)}"


def _two(question, plan, data, today):
    """두 기간의 발전원을 견준 답."""
    (steps, notes), lately = check(plan, data), ""
    if len(steps) == 1 and re.search(AGO, question) and steps[0]["시작"].year == steps[0]["끝"].year == today.year:  # 「지난달 원전 비중 작년 같은 달이랑 비교」
        steps = [*steps, steps[0] | {k: _year_back(steps[0][k]) for k in ("시작", "끝")}]
    elif len(steps) == 1 and re.search(f"{AGO}|보다|대비|비해", question) and steps[0]["시작"].year < today.year and (steps[0]["끝"] - steps[0]["시작"]).days >= 364:  # 「신재생 작년보다 늘었나요」의 이쪽은 올해다
        steps = [*steps, steps[0] | {"시작": date(today.year, 1, 1), "끝": data.gen.dropna(how="all").index[-1].date()}]
    if len(steps) != 2 or any(st["종류"] != "발전원" for st in steps):
        return None
    old, new = sorted(((st["시작"], st["끝"]) for st in steps))
    end = data.gen.dropna(how="all").index[-1].date()
    if today.month == 1 and new[0] == date(today.year, 1, 1) and old[0] == date(today.year - 1, 1, 1) and not re.search(r"\d\s*[월일]", question):  # 새해 초에는 올해가 며칠뿐이라 하루나 이틀을 비교하게 된다
        old, new = ((end - timedelta(days=27 + n), end - timedelta(days=n)) for n in (364, 0))
        lately = f" 새해가 막 시작해 최근 4주({new[0]}~{new[1]})를 한 해 전의 같은 요일들과 비교했습니다."
    g = data.gen.dropna(how="all")
    s1, s2, only = pair(g.sum(axis=1), *new, *old)
    if len(s1) < 24 or len(s2) < 24:
        a, b = new if len(s1) < 24 else old
        return {"됨": False, "답": f"{a}~{b}의 발전원 자료가 빠져 있어 두 기간을 비교하지 못합니다."}
    if "양수" in question and not _said(question):  # 물을 끌어올릴 때 쓰는 전기가 더 많아 평균이 0보다 작다. 몇 % 늘었는지로 말할 수 없다
        return None
    season = 60 < (new[0] - old[0]).days % 365.25 < 305 and (new[1] - new[0]).days < 200  # 봄과 겨울처럼 철이 다르면 늘었다 · 줄었다고 하지 않는다
    g1, g2 = g.loc[s1.index], g.loc[s2.index]
    end = g.index[-1].date()
    name = [f"{a.year}년" if (a.month, a.day) == (1, 1) and b == min(end, b.replace(month=12, day=31)) else f"{a}~{b}" if a != b else str(a) for a, b in (old, new)]
    name = ["한 해 전 같은 때", "최근 4주"] if lately else name
    called = [_when(a, b, old[0].year != new[0].year) if "-" in n else n for n, (a, b) in zip(name, (old, new))]
    said = _said(question)
    share_first = "비중" in question
    lines = []
    for k, names in said or list({k: v[1] for k, v in FUEL.items()}.items()):
        (v1, p1), (v2, p2) = _of(g1, names), _of(g2, names)
        lines.append((k, v1, p1, v2, p2))
    if not said:
        lines.sort(key=lambda r: -abs(r[2] - r[4]))
        k, v1, p1, v2, p2 = lines[0]
        text = f"{name[0]}보다 {name[1]}에 비중이 가장 크게 달라진 발전원은 {k}입니다. {p2:.1f}%에서 {p1:.1f}%로 {_point(p1, p2)}. "
        text += "그다음은 " + ", ".join(f"{k}({p2:.1f}%에서 {p1:.1f}%)" for k, _, p1, _, p2 in lines[1:3]) + "입니다."
    else:
        out = []
        for k, v1, p1, v2, p2 in lines:
            if season:
                more, high = ("많습니다" if v1 > v2 else "적습니다"), ("높습니다" if p1 > p2 else "낮습니다")
                out.append(f"{k} 발전량은 {name[0]} 평균 {v2:,.0f}MW였고, {name[1]}에는 평균 {v1:,.0f}MW로 {abs(v1 / v2 - 1) * 100 if v2 else 0:.1f}% {more}. "
                           f"전체에서 차지하는 비중은 {p2:.1f}%였고, {name[1]}에는 {p1:.1f}%로 {abs(round(p1, 1) - round(p2, 1)):.1f}%포인트 {high}.")
                continue
            share = f"{{}}{p2:.1f}%에서 {{}}{p1:.1f}%로 {_point(p1, p2)}."
            amount = f"{{}}{v2:,.0f}MW에서 {{}}{v1:,.0f}MW로 {_change(v1, v2)}." if v2 >= 1 else ""  # 양수처럼 0이거나 음수면 몇 %인지 말할 수 없다
            when, bare = (f"{name[0]} ", f"{name[1]} "), ("", "")
            if share_first or not amount:
                out.append(f"{k} 비중은 {share.format(*when)}" + (f" 평균 발전량은 {amount.format(*bare)}" if amount else ""))
            else:
                out.append(f"{k} 발전량은 {amount.format(when[0] + '평균 ', when[1])} 전체에서 차지하는 비중은 {share.format(*bare)}")
        text = " ".join(out)
    text += lately
    if only and lately and (n := re.search(r"([\d,]+시간)만$", only)):  # 기간은 바로 앞에서 말했다
        text += f" 그 가운데 두 해 모두 자료가 있는 {n[1]}만 넣었습니다."
    elif only:
        text += f" {only} 비교했습니다."
    if any(k == "태양광" for k, _ in said):
        text += " 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    show = lines if said else sorted(lines, key=lambda r: -r[2])
    return {"됨": True, "답": lead([w for w in plan.get("뺀_말", []) if w != "비교"]) + text, "읽은 뜻": f"발전원 비교, {name[1]}과 {name[0]}", "메모": [*notes, CREDIT],
            "줄": ["| 발전원 | 앞 기간 | 뒤 기간 |", "| --- | --- | --- |", *(f"| {k} | {v2:,.0f}MW({p2:.1f}%) | {v1:,.0f}MW({p1:.1f}%) |" for k, v1, p1, v2, p2 in show)],
            "그래프": _bars(f"{show[0][0]} 비중", "%", called, [(show[0][0], [round(show[0][4], 1), round(show[0][2], 1)])]) if len(show) == 1 else
            _bars("발전원별 비중", "%", [r[0] for r in show], [(called[0], [round(r[4], 1) for r in show]), (called[1], [round(r[2], 1) for r in show])]),
            "예시": ["어제 원자력 비중은?"]}


def _yearly(question, data):
    """발전원 하나나 둘의 해마다 값. 한 해의 90% 넘게 자료가 있는 해만 견준다."""
    g = data.gen.dropna(how="all")
    n = g.index.year.value_counts()
    years = sorted(y for y in n.index if n[y] >= .9 * 8760)
    said = _said(question) or ([(k, FUEL[k][1]) for k in ("원자력", "석탄", "가스")] if re.search("발전원|비중", question) else [])
    if len(years) < 2 or not said:
        return None
    out, bars, rows = [], [], []
    for k, names in said[:3]:
        v = {y: _of(g[g.index.year == y], names) for y in years}
        a, b = years[0], years[-1]
        out.append(f"{k} 발전량은 {a}년 평균 {v[a][0]:,.0f}MW에서 {b}년 {v[b][0]:,.0f}MW로 {_change(v[b][0], v[a][0])}. "
                   f"전체에서 차지하는 비중은 {v[a][1]:.1f}%에서 {v[b][1]:.1f}%로 {_point(v[b][1], v[a][1])}.")
        bars.append((k, [round(v[y][0]) for y in years]))
        rows += [f"| {k} | {y}년 | {v[y][0]:,.0f}MW | {v[y][1]:.1f}% |" for y in years]
    last = g.index[-1]
    text = " ".join(out) + (f" {last.year}년은 {last.month}월 {last.day}일까지입니다." if (last.month, last.day) != (12, 31) else "")
    if any(k == "태양광" for k, _ in said):
        text += " 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    return {"됨": True, "답": lead(power_left(question, ["발전원"])) + text, "읽은 뜻": f"발전원의 해마다 평균, {years[0]}~{years[-1]}년", "메모": [CREDIT],
            "줄": ["| 발전원 | 해 | 평균 | 비중 |", "| --- | --- | --- | --- |", *rows],
            "그래프": _bars("해마다 평균 발전량", "MW", [f"{y}년" for y in years], bars), "예시": ["작년과 올해 원전 비중 비교"]}


def _most(question, data, today, m):
    """발전원 하나가 가장 많았던(적었던) 날이나 시각."""
    from .ever import _span
    said = _said(question)
    if len(said) != 1:
        return None
    g, span = _span(data.gen.dropna(how="all"), words.plain(question, today, data.demand.dropna(), data.smp["SMP"].dropna()), today)  # 「재작년」을 해로 고쳐 읽는다
    if g is None or g.empty:
        return None
    (k, names), day = said[0], m["d"] == "날"
    s, unit = g[names].sum(axis=1), lambda v: f"{v:,.0f}MW"
    part = bool(re.search(r"비중|비율|몫|퍼센트|프로|%", question))  # 「제일 많을 때 몇 프로까지 올라갔어」
    if part:
        s, unit = (s / g.sum(axis=1) * 100).dropna(), lambda v: f"{v:.1f}%"
    if day:
        n = s.groupby(s.index.normalize()).agg(["mean", "count"])
        s = n["mean"][n["count"] == 24]
    if s.empty:
        return None
    t = s.idxmax() if m["w"] in "많높" else s.idxmin()
    word = ("높았던" if part else "많았던") if m["w"] in "많높" else "낮았던" if part else "적었던"
    what = "비중" if part else "발전량"
    text = f"{k} {what}이 가장 {word} {'날은' if day else '때는'} {t:%Y-%m-%d}{'' if day else f' {t.hour}시'}, {'하루 평균 ' if day else ''}{unit(s[t])}입니다. {span}의 자료에서 찾았습니다."
    if k == "태양광":
        text += " 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{k} {what}이 가장 {word} {m['d']}, {span}", "메모": [CREDIT], "줄": [], "그래프": [], "예시": [f"{k} 해마다 비교"]}


def _month(question, data, today, m):
    """발전원 하나가 가장 많은(적은) 달. 해를 말하지 않으면 최근 열두 달에서 찾는다."""
    from .ever import _span
    said = _said(question)
    if len(said) != 1:
        return None
    g = data.gen.dropna(how="all")
    q = words.plain(question, today, data.demand.dropna(), data.smp["SMP"].dropna())
    if SCAN.search(q):
        g, _ = _span(g, q, today)
        if g is None or g.empty:
            return None
    (k, names), few = said[0], bool(m["w"] or m["w2"]) and (m["w"] or m["w2"]) in "적낮"
    s = g[names].sum(axis=1)
    by = s.groupby(s.index.to_period("M")).agg(["mean", "count"])
    by = by[(by["count"] >= .6 * by.index.days_in_month * 24) & (by.index < pd.Period(today, "M"))]  # 아직 안 끝난 달은 뺀다
    by = by if SCAN.search(q) else by.tail(12)
    part = [(p, int(n)) for p, n in by["count"].items() if n < .9 * p.days_in_month * 24]
    by = by["mean"]
    if len(by) < 3:
        return None
    v = by.sort_values(ascending=few)
    say = lambda p: f"{p.year}년 {p.month}월"  # noqa: E731
    more, less = ("적었던", "많았던") if few else ("많았던", "적었던")
    text = (f"{say(by.index[0])}~{say(by.index[-1])} 가운데 {k} 발전량이 가장 {more} 달은 {say(v.index[0])}입니다. 평균 {v.iloc[0]:,.0f}MW가 나왔습니다. "
            f"그다음은 {', '.join(f'{say(p)}({x:,.0f}MW)' for p, x in v.iloc[1:3].items())}입니다. 가장 {less} 달은 {say(v.index[-1])}({v.iloc[-1]:,.0f}MW)입니다.")
    text += "".join(f" {say(p)}은 {p.days_in_month * 24}시간 가운데 자료가 있는 {n}시간으로 계산했습니다." for p, n in part)
    if k == "태양광":
        hour = s[s.index.to_period("M").isin(by.index)]
        hour = hour.groupby(hour.index.hour).mean()
        text += f" 하루 가운데서는 {hour.idxmax()}시에 가장 많이 나옵니다. 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다."
    return {"됨": True, "답": text, "읽은 뜻": f"달마다 {k} 발전량", "메모": [CREDIT], "줄": ["| 달 | 평균 |", "| --- | --- |", *(f"| {say(p)} | {x:,.0f}MW |" for p, x in by.items())],
            "그래프": _bars(f"달마다 평균 {k} 발전량", "MW", [f"{p.year}-{p.month:02d}" for p in by.index], [(k, [round(x) for x in by])]), "예시": [f"{k} 해마다 비교"]}


def reply(question, data, today):
    """두 기간의 발전원을 견주거나 해마다의 발전원을 묻는 질문이면 답 dict, 아니면 None(발전원 하나의 기간 하나는 planner가 답한다)."""
    attach(question, data)
    if not re.search(NAMES, question) or re.search(NOT_POWER, question):
        return None
    if not data.gen_full:  # 「이번 주랑 지난주 비교」는 쌓인 자료로 넉넉하다. 지난 자료를 앞서 받았는지에 따라 답이 달라지지 않게 똑같이 비교한다
        plan = RulePlanner().plan(question, data, today)
        r = _two(question, plan, data, today) if plan["답할_수_있음"] else None
        return r if r and r["됨"] else None
    if m := re.search(MOST, question):
        return _most(question, data, today, m)
    if (m := re.search(MONTH, question)) and not re.search(r"시간|몇\s*시|보다|비교|요일|며칠", question):
        return _month(question, data, today, m)
    if re.search(YEARLY, words.plain(question, today, data.demand.dropna(), data.smp["SMP"].dropna())) or re.search(TREND, question) and not SCAN.search(words.spell(question)):
        return _yearly(question, data)
    plan = RulePlanner().plan(question, data, today)
    return _two(question, plan, data, today) if plan["답할_수_있음"] else None
