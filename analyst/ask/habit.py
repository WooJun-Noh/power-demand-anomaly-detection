"""하루와 한 주의 버릇을 묻는 질문: 「월요일이 일요일보다 전기 많이 써?」 「점심시간에 전기 줄어들어?」.

때를 말하지 않은 요일 둘은 지난주의 그 날짜들이 아니라 늘 그런지를 묻는 말이므로, 한 해를 모아 평균끼리 비교한다. 그런 질문이 아니면 None.
"""

import re

from .analyses import WD, by_group, workdays

POWER = r"전기|전력|수요|사용량"
PRICE = r"SMP|smp|도매\s*(?:가격|값|가)|(?:전기|전력)\s*(?:값|가격)"
ELSE = r"예측|예상|전망|내일|모레|다음|쓸까|기온|날씨|발전|원전|태양광|요금|이상한|평소|지난|저번|이번"
CREDIT = "출처: 한국전력거래소"


def _year(x, q, today):
    """비교할 한 해의 값과 그 이름. 해를 말하지 않으면 자료가 300일 이상 있는 가장 최근 해. 날짜를 말했으면 None."""
    from .planner import SCAN
    said = [m[0] for m in SCAN.finditer(q)]
    if len(said) > 1 or said and not re.fullmatch(r"\d{4}년|작년|지난해|올해|금년", said[0]):
        return None, ""
    n = x.groupby(x.index.year).count()
    y = (today.year - 1 if said[0] in ("작년", "지난해") else today.year if said[0] in ("올해", "금년") else int(said[0][:4])) if said else next(iter(n[n >= 300 * 24].index[::-1]), None)
    if y not in n.index or n[y] < 60 * 24:
        return None, ""
    x = x[str(y)]
    return x, f"{x.index[0]:%Y-%m-%d}~{x.index[-1]:%Y-%m-%d}"


def _out(text, read, chart, asks):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [CREDIT], "줄": [], "그래프": [chart], "예시": asks}


def two_days(q, data, today):
    """두 요일의 하루 평균 수요(가격을 물었으면 도매가격)."""
    days = list(dict.fromkeys(re.findall(r"([월화수목금토일])요일", q)))
    if len(days) != 2 or not re.search(r"보다|비교|차이|중에?\s|어느|어디|[이하]?랑|하고|와\s|과\s", q):
        return None
    price = bool(re.search(PRICE, q))
    x, span = _year((data.smp["SMP"] if price else data.demand).dropna(), q, today)
    by = dict(by_group(x, "요일")) if x is not None else {}
    m = re.search(r"([월화수목금토일])요일\s*(?:보다|에\s*비해|대비)", q)
    base = m[1] if m else days[1]
    one = next(d for d in days if d != base)
    a, b = by.get(f"{one}요일"), by.get(f"{base}요일")
    if a is None or b is None:
        return None
    gap = (a / b - 1) * 100
    if price:
        head = f"{one}요일 도매가격(SMP)은 {base}요일보다 평균 {abs(a - b):.1f}원/kWh {'비쌉니다' if a > b else '쌉니다'}. 하루 평균은 {one}요일이 {a:.1f}원/kWh, {base}요일이 {b:.1f}원/kWh입니다."
    else:
        head = f"{one}요일에는 {base}요일보다 전기를 평균 {abs(gap):.1f}%({abs(a - b):,.0f}MW) {'더' if a > b else '덜'} 씁니다. 하루 평균은 {one}요일이 {a:,.0f}MW, {base}요일이 {b:,.0f}MW입니다."
    chart = {"꼴": "막대", "제목": f"요일별 평균 {'도매가격' if price else '수요'}", "단위": "원/kWh" if price else "MW", "x": [f"{d}요일" for d in WD if f"{d}요일" in by],
             "값": [{"이름": "평균", "y": [round(by[f"{d}요일"], 1 if price else None) for d in WD if f"{d}요일" in by]}]}
    return _out(f"{head} {span}의 자료로 계산했고, 공휴일도 들어 있습니다.", f"{one}요일과 {base}요일 비교, {span}", chart,
                ["전기 제일 많이 쓰는 요일은?", "주말에 전기 덜 써?"])


PAST = r"[썼왔았었였쌌웠]|했"


def against(q, data, today):
    """「일요일에 전기 얼마나 덜 써?」 「월요일이 평일보다 많이 써?」. 요일 하나를 평일(주말보다를 물었으면 주말)의 평균과 비교한다."""
    from .analyses import asked_hour, asked_part
    days = set(re.findall(r"([월화수목금토일])요일", q))
    m = re.search(r"(평일|주중|주말|휴일)(?:\s*평균)?(?:들)?\s*(?:보다|에\s*비해|대비|이랑|랑|과|와|하고|(?=[^?]*(?:차이|비교)))", q)
    if len(days) != 1 or asked_hour(q) is not None or re.search(r"제일|가장|최[고대저소]|몇\s*시|날씨|추[워운울]|더[워운울]", q):
        return None
    if not m and (re.search(PAST, q) or not re.search(r"덜|더\s|많이|적게|적|많|싸|싼|비싸|비싼|줄|늘", q) or re.search(r"보다|비교|차이", q)):
        return None
    d = days.pop()
    price = bool(re.search(PRICE, q))
    x, span = _year((data.smp["SMP"] if price else data.demand).dropna(), q, today)
    if x is None:
        return None
    part = asked_part(q)
    if part:
        x = x[(x.index.hour >= part[1]) & (x.index.hour <= part[2])]
    work, mine = workdays(x.index), x.index.dayofweek == WD.index(d)
    rest = bool(m and m[1] in ("주말", "휴일")) and d not in "토일"
    mine = mine if d in "토일" else mine & work  # 평일인 요일은 공휴일을 뺀다
    base = (x.index.dayofweek >= 5) if rest else work & ~mine
    if not mine.any() or not base.any():
        return None
    a, b = float(x[mine].mean()), float(x[base].mean())
    than = "주말" if rest else "평일" if d in "토일" else "다른 평일"
    when, gap = f"{d}요일" + (f" {part[0]}" if part else ""), (a / b - 1) * 100
    if price:
        head = f"{when} 도매가격(SMP)은 {than}" + ("과 거의 같습니다. " if abs(gap) < .5 else f"보다 평균 {abs(a - b):.1f}원/kWh({abs(gap):.1f}%) {'비쌉니다' if gap > 0 else '쌉니다'}. ") + f"평균은 {d}요일이 {a:.1f}원/kWh, {than}이 {b:.1f}원/kWh입니다. "
    else:
        head = f"{when}에는 " + (f"{than}과 거의 같은 양의 전기를 씁니다. " if abs(gap) < .5 else f"{than}보다 전기를 평균 {abs(gap):.1f}%({abs(a - b):,.0f}MW) {'더' if gap > 0 else '덜'} 씁니다. ") + f"평균은 {d}요일이 {a:,.0f}MW, {than}이 {b:,.0f}MW입니다. "
    text = head + (f"{part[0]}은 {part[1]}시부터 {part[2]}시까지로 봤습니다. " if part else "") + f"{span}의 자료로 계산했고, 평일에서는 공휴일을 뺐습니다."
    by = {f"{WD[k]}요일": float(v) for k, v in x.groupby(x.index.dayofweek).mean().items()}
    chart = {"꼴": "막대", "제목": f"요일별 {part[0] + ' ' if part else ''}평균 {'도매가격' if price else '수요'}", "단위": "원/kWh" if price else "MW", "x": list(by),
             "값": [{"이름": "평균", "y": [round(v, 1 if price else None) for v in by.values()]}]}
    return _out(text, f"{when}과 {than} 비교, {span}", chart, ["전기 제일 많이 쓰는 요일은?", "월요일이 일요일보다 전기 많이 써?"])


def one_day(q, data, today):
    """「일요일 새벽 도매가격은 보통 얼마야?」처럼 늘 그런지를 물은 요일 하나의 평균. 날짜가 아니라 버릇을 묻는 말이 있을 때만."""
    from .analyses import asked_hour, asked_part
    days = set(re.findall(r"([월화수목금토일])요일", q))
    if len(days) != 1 or not (re.search(r"정도|보통|평균|대개|대체로|주로|평소에", q) or re.search(r"(?:얼마나?|몇)\s*(?:많이\s*)?(?:써|쓰)", q) and not re.search(PAST, q)) or asked_hour(q) is not None or re.search(r"제일|가장|최[고대저소]|몇\s*시|보다|비교", q):
        return None
    d = days.pop()
    price = bool(re.search(PRICE, q))
    x, span = _year((data.smp["SMP"] if price else data.demand).dropna(), q, today)
    if x is None:
        return None
    part = asked_part(q)
    if part:
        x = x[(x.index.hour >= part[1]) & (x.index.hour <= part[2])]
    by = {f"{WD[k]}요일": float(v) for k, v in x.groupby(x.index.dayofweek).mean().items()}  # by_group은 하루가 스무 시간 넘게 있어야 해서 한때만 남긴 자료를 버린다
    v, mean = by[f"{d}요일"], float(x.mean())
    when, thing = f"{d}요일" + (f" {part[0]}" if part else ""), "도매가격(SMP)" if price else "수요"
    gap = (v / mean - 1) * 100
    head = f"{when} 도매가격(SMP)은 평균 {v:.1f}원/kWh입니다. " if price else f"{when}에는 전기를 평균 {v:,.0f}MW 씁니다. "
    text = (head + ("모든 요일의 평균" if not part else f"모든 요일의 {part[0]} 평균") + (f"({mean:.1f}원/kWh)" if price else f"({mean:,.0f}MW)")
            + ("과 거의 같습니다. " if abs(gap) < .5 else f"보다 {abs(gap):.1f}% {'비쌉니다' if price and gap > 0 else '쌉니다' if price else '많습니다' if gap > 0 else '적습니다'}. ")
            + (f"{part[0]}은 {part[1]}시부터 {part[2]}시까지로 봤습니다. " if part else "") + f"{span}의 자료로 계산했고, 공휴일도 들어 있습니다.")
    chart = {"꼴": "막대", "제목": f"요일별 {part[0] + ' ' if part else ''}평균 {'도매가격' if price else '수요'}", "단위": "원/kWh" if price else "MW", "x": [f"{w}요일" for w in WD if f"{w}요일" in by],
             "값": [{"이름": "평균", "y": [round(by[f"{w}요일"], 1 if price else None) for w in WD if f"{w}요일" in by]}]}
    return _out(text, f"{when} 평균 {thing}, {span}", chart, ["전기 제일 많이 쓰는 요일은?", "월요일이 일요일보다 전기 많이 써?"])


def whole_day(q, data, today):
    """「우리나라는 하루에 전기 얼마나 써?」. 순간의 크기(MW)가 아니라 하루에 쓴 양(MWh)으로 답한다."""
    from .analyses import asked_hour, asked_part
    if not re.search(r"하루", q) or not re.search(r"얼마|몇|어느\s*정도|총", q) or re.search(rf"{PRICE}|제일|가장|최[고대저소]|보다|비교|차이|별|마다|요일|주말|평일|휴일|시간대|늘|줄|도매", q) or asked_hour(q) is not None or asked_part(q):
        return None
    x, span = _year(data.demand.dropna(), q, today)
    if x is None:
        return None
    d = x.groupby(x.index.normalize()).agg(["sum", "count"])
    d = d[d["count"] == 24]["sum"]
    if len(d) < 60:
        return None
    work = workdays(d.index)
    man = lambda v: f"{v / 1e4:,.0f}만 MWh"  # noqa: E731
    past = re.search(r"\d{4}년|작년|지난해", q)
    use = "썼습니다" if past else "씁니다"
    text = (f"{f'{d.index[0].year}년에 ' if past else ''}우리나라는 하루에 전기를 평균 {man(d.mean())} {use}. kWh로는 {d.mean() / 1e5:.1f}억 kWh이고, 평균 {d.mean() / 24:,.0f}MW를 24시간 내내 쓴 양입니다. "
            f"공휴일을 뺀 평일에는 하루 {man(d[work].mean())}, 주말과 공휴일에는 {man(d[~work].mean())}를 {use}. "
            f"가장 많이 쓴 날은 {d.idxmax():%Y-%m-%d}({man(d.max())}), 가장 적게 쓴 날은 {d.idxmin():%Y-%m-%d}({man(d.min())})입니다. "
            f"{span}의 시간별 수요를 하루씩 더해 계산했습니다. 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다.")
    by = d.groupby(d.index.month).mean()
    chart = {"꼴": "막대", "제목": "달마다 하루에 쓴 전기", "단위": "만 MWh", "x": [f"{m}월" for m in by.index], "값": [{"이름": "하루 평균", "y": [round(v / 1e4, 1) for v in by]}]}
    return _out(text, f"하루에 쓴 전기의 양, {span}", chart, ["오늘 전기 얼마나 쓰고 있어?", "작년에 전기 제일 많이 쓴 날은?"])


def lunch(q, data, today):
    """평일 12시를 앞뒤 시간과 비교한다."""
    if not re.search(r"점심", q) or re.search(rf"{PRICE}|아침|저녁|새벽|밤|주말|[토일]요일|\d\s*시", q) or not re.search(r"줄|떨어|덜|적|늘|많|더|올라|차이", q):
        return None
    x, span = _year(data.demand.dropna(), q, today)
    if x is None:
        return None
    x = x[workdays(x.index)]
    x = x[x.groupby(x.index.normalize()).transform("count") == 24]
    if x.empty:
        return None
    by = x.groupby(x.index.hour).mean()
    near = (by[11] + by[13]) / 2
    gap, day = (by[12] / near - 1) * 100, (by[12] / by.mean() - 1) * 100
    text = (f"평일 점심시간인 12시에는 앞뒤 시간보다 전기를 평균 {abs(gap):.1f}% {'덜' if gap < 0 else '더'} 씁니다. "
            f"11시에 {by[11]:,.0f}MW, 12시에 {by[12]:,.0f}MW, 13시에 {by[13]:,.0f}MW입니다. "
            f"하루 전체 평균({by.mean():,.0f}MW)과 비교하면 12시가 {abs(day):.1f}% {'많' if day > 0 else '적'}습니다. "
            f"{span}에서 공휴일을 뺀 평일 {len(x) // 24}일의 평균입니다.")
    chart = {"꼴": "선", "제목": "평일 시간대별 평균 수요", "단위": "MW", "x": [f"{h}시" for h in range(24)], "값": [{"이름": "평균", "y": [round(v) for v in by]}]}
    return _out(text, f"평일 12시와 앞뒤 시간 비교, {span}", chart, ["퇴근 시간에 전기 많이 써?", "전기 제일 많이 쓰는 요일은?"])


def cheaper(q, data, today):
    """「새벽에 전기 도매가격 더 싸?」. 때를 말하지 않은 하루의 한때를, 한 해의 나머지 시간과 비교한다. 가장 싼 때를 물은 것은 다른 규칙이 답한다."""
    from .analyses import asked_hour, asked_part
    part = asked_part(q)
    if not part or not re.search(PRICE, q) or not re.search(r"싸|싼|비싸|비싼|저렴|높|낮", q) or re.search(rf"제일|가장|최[고대저소]|몇\s*시|얼마|요일|주말|평일|휴일|{PAST}", q) or asked_hour(q) is not None:
        return None
    x, span = _year(data.smp["SMP"].dropna(), q, today)
    if x is None:
        return None
    name, lo, hi = part
    mine = (x.index.hour >= lo) & (x.index.hour <= hi)
    if not mine.any() or mine.all():
        return None
    a, b, by = float(x[mine].mean()), float(x[~mine].mean()), x.groupby(x.index.hour).mean()
    gap = (a / b - 1) * 100
    head = f"{name}의 도매가격(SMP)은 " + ("나머지 시간과 거의 같습니다. " if abs(gap) < 1 else f"나머지 시간보다 평균 {abs(a - b):.1f}원/kWh({abs(gap):.1f}%) {'비쌉니다' if gap > 0 else '쌉니다'}. ")
    text = (f"{head}평균은 {name}이 {a:.1f}원/kWh, 나머지 시간이 {b:.1f}원/kWh입니다. 하루 가운데 가장 싼 때는 평균 {by.min():.1f}원/kWh인 {by.idxmin()}시이고, 가장 비싼 때는 {by.max():.1f}원/kWh인 {by.idxmax()}시입니다. "
            f"{name}은 {lo}시부터 {hi}시까지로 봤고, {span}의 자료로 계산했습니다. 전기를 사고파는 도매가격이라, 집이나 가게에서 내는 전기요금과는 다릅니다.")
    chart = {"꼴": "선", "제목": "시간대별 평균 도매가격", "단위": "원/kWh", "x": [f"{h}시" for h in by.index], "값": [{"이름": "평균", "y": [round(float(v), 1) for v in by]}]}
    return _out(text, f"{name}과 나머지 시간의 평균 도매가격, {span}", chart, ["내일 도매가격 예측은?", "전기 가격 제일 싼 시간"])


MANY = dict(enumerate("영 한 두 세 네 다섯 여섯 일곱 여덟 아홉".split()))


def year_end(q, data, today):
    """「연말에 전기 왜 적게 써?」. 해마다 12월 29~31일의 평일을 그해 12월 1~24일의 평일과 비교한다."""
    if not re.search(r"연말", q) or not re.search(rf"{POWER}", q) or not re.search(r"왜|적게|덜|줄|더\s|많이|늘", q) or re.search(rf"{PRICE}|예측|예상|내일|모레|요금|\d", q):
        return None
    x = data.demand.dropna()
    d = x.groupby(x.index.normalize()).agg(["mean", "count"])
    d = d[(d["count"] == 24) & workdays(d.index) & (d.index.month == 12)]["mean"]
    rows = []
    for y, s in d.groupby(d.index.year):
        a, b = s[s.index.day <= 24], s[s.index.day >= 29]
        if len(a) >= 10 and len(b) and s.index[-1].date() < today and (y < today.year or today.day == 31):
            rows.append((y, float(a.mean()), float(b.mean()), (b.mean() / a.mean() - 1) * 100))
    if len(rows) < 3:
        return None
    rows, less = rows[-9:], [r for r in rows[-9:] if r[3] < 0]
    if not less:
        return None
    y, a, b, gap = rows[-1]
    text = (f"크리스마스가 지난 연말 평일에는 12월의 다른 평일보다 전기를 덜 쓴 해가 {MANY[len(rows)]} 해 가운데 {MANY[len(less)]} 해였습니다. "
            f"{y}년에는 12월 29~31일의 평일에 평균 {b:,.0f}MW를 써서 1~24일의 평일({a:,.0f}MW)보다 {abs(gap):.1f}% {'적었' if gap < 0 else '많았'}습니다. "
            f"해마다의 차이는 {', '.join(f'{r[0]}년 {r[3]:+.1f}%' for r in rows)}입니다. "
            + ("연말에 쉬거나 문을 닫는 공장과 사무실이 많아서일 수 있지만, 이 자료로 까닭을 확인할 수는 없습니다. " if len(less) * 2 > len(rows) else "까닭은 이 자료로 알 수 없습니다. ")
            + "추운 해에는 난방 때문에 오히려 늘기도 합니다. 연말 평일은 한 해에 며칠뿐이라 그해 추위에 따라 값이 크게 달라집니다.")
    chart = {"꼴": "막대", "제목": "연말 평일과 12월 1~24일 평일의 차이", "단위": "%", "x": [f"{r[0]}년" for r in rows], "값": [{"이름": "차이", "y": [round(r[3], 1) for r in rows]}]}
    return _out(text, f"연말 평일과 12월의 다른 평일 비교, {rows[0][0]}~{y}년", chart, ["내일 전기 얼마나 쓸까?", "주말에 전기 덜 써?"])


def reply(q, data, today):
    if a := year_end(q, data, today):
        return a
    if not re.search(rf"{POWER}|{PRICE}", q) or re.search(ELSE, q):
        return None
    return two_days(q, data, today) or against(q, data, today) or one_day(q, data, today) or cheaper(q, data, today) or lunch(q, data, today) or whole_day(q, data, today)
