"""하루와 한 주의 버릇을 묻는 질문: 「월요일이 일요일보다 전기 많이 써?」 「점심시간에 전기 줄어들어?」.

때를 말하지 않은 요일 둘은 지난주의 그 날짜들이 아니라 늘 그런지를 묻는 말이므로, 한 해를 모아 평균끼리 비교한다. 그런 질문이 아니면 None.
"""

import re

import pandas as pd

from .analyses import WD, by_group, workdays

POWER = r"전기|전력|수요|사용량"
PRICE = r"SMP|smp|도매\s*(?:가격|값|가)|(?:전기|전력)\s*(?:값|가격)"
ELSE = r"예측|예상|전망|내일|모레|다음|쓸까|기온|날씨|발전|원전|태양광|요금|이상한|평소|지난|저번|이번"
RED = r"공휴일|빨간\s*날|쉬는\s*날|휴일"


def rest_today(q, data, today):
    """「오늘 전기 평일보다 적게 써?」를 쉬는 날에 물었을 때. 한 주 전도 쉬는 날(크리스마스와 새해 첫날)이면 그날과 비교한 값은 답이 아니므로, 앞선 평일 닷새의 같은 시각과 비교한다."""
    if not re.search(r"오늘", q) or not re.search(POWER, q) or not re.search(r"평일|(?:쉬는|빨간)\s*날|공휴일|휴일", q) or not re.search(r"덜|적게|적어|적은|줄|많이|더\s|차이|비교|얼마나|보다", q):
        return None
    if re.search(rf"{PRICE}|제일|가장|예측|예상|내일|어제|모레|다음|지난|작년|요금|발전|원전|태양광|날씨|기온|몇\s*시|언제", q):
        return None
    from .days import name
    x = data.demand.dropna()
    day = pd.Timestamp(today)
    now = x[day:day + pd.Timedelta(hours=23)]
    if now.empty or bool(workdays(now.index[:1])[0]):
        return None
    old = x[day - pd.Timedelta(days=21):day - pd.Timedelta(hours=1)]
    old = old[workdays(old.index) & old.index.hour.isin(now.index.hour)]
    days = [g for _, g in old.groupby(old.index.normalize()) if len(g) == len(now)][-5:]
    if len(days) < 5:
        return None
    a, b = float(now.mean()), sum(float(g.mean()) for g in days) / 5
    gap = (a / b - 1) * 100
    why = f"공휴일({name(today)})" if name(today) else "주말"
    text = (f"{today:%Y-%m-%d}은 {int(now.index[-1].hour)}시까지 앞선 평일 닷새의 같은 시각" + ("과 비슷하게 전기를 썼습니다. " if abs(gap) < .5 else f"보다 전기를 평균 {abs(gap):.1f}%({abs(a - b):,.0f}MW) {'덜' if gap < 0 else '더'} 썼습니다. ")
            + f"평균은 오늘이 {a:,.0f}MW, 평일이 {b:,.0f}MW입니다. 오늘은 {why}입니다. ")
    if name(today) and (usual := red_days("공휴일 전기 평일보다 얼마나 덜 써", data, today)):
        text += "하루 전체로 보면 " + re.split(r"(?<=다\.) ", usual["답"])[0]
    chart = {"꼴": "선", "제목": "오늘과 앞선 평일 닷새의 전기 사용량", "단위": "MW", "x": [f"{h}시" for h in now.index.hour], "값": [{"이름": "오늘", "y": [round(float(v)) for v in now]}, {"이름": "평일 닷새 평균", "y": [round(sum(float(g.iloc[k]) for g in days) / 5) for k in range(len(now))]}]}
    return _out(text.strip(), f"{today:%Y-%m-%d} 전기 사용량과 앞선 평일 비교", chart, ["공휴일에 전기 얼마나 덜 써?", "오늘 전기 얼마나 쓰고 있어?"])


def red_days(q, data, today):
    """「공휴일 전기 사용량 평일보다 얼마나 적어」. 평일이던 공휴일마다 앞뒤 두 주의 같은 요일과 비교한다. 철마다 쓰는 양이 달라, 한 해의 평일과 그냥 비교하면 공휴일이 많은 철로 기운다."""
    if not re.search(RED, q) or not re.search(POWER, q) or not re.search(r"평일|평소|덜|적|줄|많|더\s|차이|비교|얼마나|어때", q):
        return None
    if re.search(rf"{PRICE}|제일|가장|예측|예상|내일|모레|다음|요금|발전|원전|태양광|날씨|기온|몇\s*시|언제|며칠|토요일|일요일|주말|\d\s*(?:월|일)|추석|설날?(?![가-힣])|크리스마스|신정", q):
        return None
    from .days import CALL, calendar
    x = data.demand.dropna()
    said = re.search(r"(20\d\d)\s*년|작년|지난해|올해", q)
    if said:
        x = x[x.index.year == (int(said[1]) if said[1] else today.year - (said[0] != "올해"))]
    g = x.groupby(x.index.normalize())
    d = g.mean()[g.count() == 24]
    if d.empty:
        return None
    work, rows = workdays(d.index), []
    names = {pd.Timestamp(a): n for y in sorted(set(d.index.year)) for a, n in calendar(y)}
    for t in d.index[(d.index.dayofweek < 5) & ~work]:
        near = [t + pd.Timedelta(days=k) for k in (-14, -7, 7, 14)]
        base = [d[s] for s in near if s in d.index and work[d.index.get_loc(s)]]
        if len(base) >= 2 and t in names:
            rows.append((t, names[t], float(d[t]), sum(base) / len(base)))
    if len(rows) < 5:
        return None
    a, b = (sum(r[i] for r in rows) / len(rows) for i in (2, 3))
    gap = lambda r: (r[2] / r[3] - 1) * 100  # noqa: E731
    by = {}
    for r in rows:
        name = re.sub(r"\s*(?:다음\s*날|전날|대체\s*(?:공)?휴일|연휴)|[()]", "", r[1]).strip() or "대체공휴일"
        by.setdefault(CALL.get(name, name), []).append(gap(r))  # 대체공휴일에는 「부처님오신날」로 붙어 와서 막대가 둘로 갈렸다
    mean = sorted(((sum(v) / len(v), k, len(v)) for k, v in by.items() if len(v) >= 2 or len(rows) < 12))
    text = (f"{f'{rows[0][0].year}년 ' if said else ''}공휴일에는 같은 요일의 평일보다 전기를 평균 {abs(a / b - 1) * 100:.1f}%({abs(a - b):,.0f}MW) {'덜' if a < b else '더'} {'썼습니다' if said else '씁니다'}. 평균은 공휴일이 {a:,.0f}MW, 평일이 {b:,.0f}MW입니다. ")
    if len(mean) >= 3:
        text += f"차이가 가장 큰 공휴일은 {mean[0][1]}({mean[0][0]:+.1f}%)이고, 가장 작은 공휴일은 {mean[-1][1]}({mean[-1][0]:+.1f}%)입니다. "
    text += f"{rows[0][0]:%Y-%m-%d}~{rows[-1][0]:%Y-%m-%d}에서 토요일과 일요일이 아닌 공휴일 {len(rows)}일을 앞뒤 두 주의 같은 요일과 비교했습니다."
    chart = {"꼴": "막대", "제목": "공휴일마다 평일보다 덜 쓴 전기", "단위": "%", "x": [k for _, k, _ in mean], "값": [{"이름": "평일과의 차이", "y": [round(v, 1) for v, *_ in mean]}]}
    return _out(text, f"공휴일과 평일의 전기 사용량 비교, 공휴일 {len(rows)}일", chart, ["주말에 전기 덜 써?", "작년 추석 전기 얼마나 썼어?"])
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


def two_parts(q, data, today):
    """「아침이 저녁보다 전기 많이 써?」 「밤이 낮보다 도매가격 싸?」. 때를 말하지 않은 하루의 두 때를 한 해의 평균으로 비교한다. 둘 다 말한 것만 받는다."""
    from .analyses import HOUR, PART, PARTS
    if not re.search(r"보다|비교|차이|중에?\s|어느|어디|비슷|같[아은]", q) or HOUR.search(q) or re.search(r"제일|가장|최[고대저소]|요일|주말|평일|휴일|몇\s*시|여름|겨울|봄|가을|\d월", q):
        return None
    found = list(dict.fromkeys(m[1][-1] if m[1].endswith("낮") else m[1] + " 시간" * m[1].endswith("근") for m in PART.finditer(q)))
    if len(found) != 2:
        return None
    price = bool(re.search(PRICE, q))
    x, span = _year((data.smp["SMP"] if price else data.demand).dropna(), q, today)
    if x is None:
        return None
    m = re.search(rf"({'|'.join(k.split()[0] for k in PARTS)})(?:\s*(?:시간|때|길))?\s*(?:보다|에\s*비해|대비)", q)
    base = next((n for n in found if m and n.split()[0] == m[1]), found[1])
    one = next(n for n in found if n != base)
    # 밤은 새벽까지 이어지는 한밤이 아니라 20~23시다. 「밤이 낮보다」는 밤새를 뜻하는 일이 많아 새벽까지 넣는다
    hours = {n: [*range(PARTS[n][0], PARTS[n][1] + 1)] + ([*range(6)] if n == "밤" and "새벽" not in found and "저녁" not in found else []) for n in found}
    mean = lambda n: float(x[x.index.hour.isin(hours[n])].mean())  # noqa: E731
    a, b, by = mean(one), mean(base), x.groupby(x.index.hour).mean()
    gap, w = (a / b - 1) * 100, lambda n: n + ("과" if (ord(n[-1]) - 0xAC00) % 28 else "와")
    eun = lambda n: n + ("은" if (ord(n[-1]) - 0xAC00) % 28 else "는")  # noqa: E731
    i = lambda n: n + ("이" if (ord(n[-1]) - 0xAC00) % 28 else "가")  # noqa: E731
    if abs(gap) < .5:
        head = f"{w(one)} {base}의 {'도매가격(SMP)은' if price else '전기 사용량은'} 거의 같습니다. "
    elif price:
        head = f"{one}의 도매가격(SMP)은 {base}보다 평균 {abs(a - b):.1f}원/kWh({abs(gap):.1f}%) {'비쌉니다' if gap > 0 else '쌉니다'}. "
    else:
        head = f"{one}에는 {base}보다 전기를 평균 {abs(gap):.1f}%({abs(a - b):,.0f}MW) {'더' if gap > 0 else '덜'} 씁니다. "
    say = (lambda v: f"{v:.1f}원/kWh") if price else (lambda v: f"{v:,.0f}MW")
    low, high = by.idxmin(), by.idxmax()
    text = (f"{head}평균은 {i(one)} {say(a)}, {i(base)} {say(b)}입니다. 하루 가운데 가장 {'비싼' if price else '많이 쓰는'} 때는 {high}시({say(by[high])}), 가장 {'싼' if price else '적게 쓰는'} 때는 {low}시({say(by[low])})입니다. "
            + ", ".join(f"{eun(n)} {hours[n][0]}시부터 {'다음 날 ' if n == '밤' and len(hours[n]) > 4 else ''}{hours[n][-1]}시까지" for n in (one, base)) + f"로 봤고, {span}의 자료로 계산했습니다."
            + (" 전기를 사고파는 도매가격이라, 집이나 가게에서 내는 전기요금과는 다릅니다." if price else ""))
    chart = {"꼴": "선", "제목": f"시간대별 평균 {'도매가격' if price else '수요'}", "단위": "원/kWh" if price else "MW", "x": [f"{h}시" for h in by.index], "값": [{"이름": "평균", "y": [round(float(v), 1 if price else None) for v in by]}]}
    return _out(text, f"{w(one)} {base} 비교, {span}", chart, ["새벽에 전기 도매가격 더 싸?", "점심시간에 전기 줄어들어?"] if price else ["점심시간에 전기 줄어들어?", "밤이 낮보다 도매가격 싸?"])


def whole_year(q, data, today):
    """「작년 우리나라 전기 총 사용량」. 한 해 동안 쓴 양을 모두 더해 kWh로 답하고, 앞 해와도 비교한다."""
    if not re.search(r"총\s*(?:전기|전력)?\s*(?:사용|소비|수요)|(?:사용|소비|수요)량?\s*(?:의\s*)?(?:총|전체|합계|총합)|(?:다|모두|전부)\s*(?:합치|더하|합쳐|합하)|한\s*해(?:\s*(?:동안|에))?[^?]*얼마나|(?:일|1)\s*년\s*(?:동안|에|간)[^?]*(?:얼마|몇)", q):
        return None
    if re.search(rf"{PRICE}|하루|제일|가장|최[고대저소]|마다|별|요일|주말|평일|\d+\s*월|\d+\s*일|달|주(?![가-힣])|어제|오늘|여름|겨울|봄(?![가-힣])|가을|시간|보다|차이|비교|늘|줄|일인당|1인당|\d명", q):
        return None
    years = [int(y) for y in re.findall(r"(20\d\d)\s*년?", q)]
    x = data.demand.dropna()
    n = x.groupby(x.index.year).count()
    full = lambda y: y in n.index and n[y] >= (366 if y % 4 == 0 else 365) * 24 * .98  # noqa: E731
    y = years[0] if len(years) == 1 else today.year - 2 if "재작년" in q else today.year - 1
    if len(years) > 1 or re.search(r"올해|금년", q) or not full(y):
        return None
    add = lambda y: float(x[str(y)].mean()) * (366 if y % 4 == 0 else 365) * 24 / 1e5  # 억 kWh. 몇 시간 빠진 것은 그해 평균으로 채운 셈이다  # noqa: E731
    t, old = add(y), add(y - 1) if full(y - 1) else None
    x1 = x[str(y)]
    by = x1.groupby(x1.index.month).agg(["mean"])["mean"]
    text = f"{y}년 한 해 동안 우리나라가 쓴 전기는 모두 {t:,.0f}억 kWh쯤입니다. "
    if old:
        text += f"{y - 1}년({old:,.0f}억 kWh)" + ("과 거의 같습니다. " if abs(t / old - 1) < .0005 else f"보다 {abs(t / old - 1) * 100:.1f}% {'많습니다' if t > old else '적습니다'}. ")
    text += (f"순간의 크기로는 평균 {x1.mean():,.0f}MW이고, 평균으로 가장 많이 쓴 달은 {by.idxmax()}월, 가장 적게 쓴 달은 {by.idxmin()}월입니다. "
             "전력거래소의 시간별 수요를 한 해 동안 더한 값입니다. 집이나 공장에서 바로 쓰는 태양광은 들어 있지 않고, 한전이 판 전기의 양과도 조금 다릅니다.")
    ys = [k for k in n.index if full(k)]
    chart = {"꼴": "막대", "제목": "한 해 동안 쓴 전기", "단위": "억 kWh", "x": [f"{k}년" for k in ys], "값": [{"이름": "합계", "y": [round(add(k)) for k in ys]}]}
    return _out(text, f"{y}년에 쓴 전기의 합계", chart, ["우리나라는 하루에 전기 얼마나 써?", "작년에 전기 제일 많이 쓴 날은?"])


def so_far(q, data, today):
    """「올해 전기 총 얼마나 썼어」 「11월 전기 총 사용량」. 한 해가 다 안 찼거나 한 달을 물었을 때의 합계. 빠진 시간은 그 기간의 평균으로 채우고, 많이 비었으면 답하지 않는다."""
    if not re.search(r"전기|전력|수요", q) or not re.search(r"총\s*(?:전기|전력)?\s*(?:사용|소비|수요|얼마|몇)|(?:사용|소비|수요)량?\s*(?:의\s*)?(?:총|전체|합계|총합)|(?:다|모두|전부)\s*(?:합치|더하|합쳐|합하|합해)", q):
        return None
    m = re.search(r"(?:(20\d\d)\s*년|(올해|금년)|(작년|지난해))?\s*(?:(?<!\d)(1[0-2]|[1-9])\s*월)?", next((x[0] for x in re.finditer(r"(?:(?:20\d\d\s*년|올해|금년|작년|지난해)\s*)?(?<!\d)(?:1[0-2]|[1-9])\s*월|올해|금년", q)), ""))
    if not m or not m[0] or re.search(rf"{PRICE}|하루|제일|가장|최[고대저소]|마다|별|요일|주말|평일|\d+\s*일|어제|오늘|여름|겨울|시간|보다|차이|비교|늘|줄|부터|까지|\d명|1인", q):
        return None
    x = data.demand.dropna()
    mon = int(m[4]) if m[4] else 0
    year = int(m[1]) if m[1] else today.year - 1 if m[3] else today.year - (mon > today.month)
    if mon and m[2] and mon > today.month:
        return None

    def add(y):
        a = pd.Timestamp(y, mon or 1, 1)
        b = min(a + pd.offsets.MonthEnd(0) if mon else pd.Timestamp(y, 12, 31), pd.Timestamp(y, end.month, end.day) if part else pd.Timestamp(y, 12, 31))
        s, n = x[str(a.date()):str(b.date())], ((b - a).days + 1) * 24
        return (float(s.mean()) * n / 1e5, a, b, s) if len(s) >= .95 * n else None

    end = x.index[-1].normalize() if x.index[-1].hour == 23 else x.index[-1].normalize() - pd.Timedelta(days=1)
    part = year == end.year and (not mon or mon == end.month)
    now, old = add(year), add(year - 1)
    if not now:
        return None
    t, a, b, s = now
    whole = mon and b == a + pd.offsets.MonthEnd(0) or not mon and b.month == 12 and b.day == 31
    when = f"올해 1월 1일부터 {b.month}월 {b.day}일까지" if year == today.year and not mon and not whole else f"{year}년" + (f" {mon}월" if mon else "") + ("" if whole else f" {b.day}일까지" if mon else f" 1월 1일부터 {b.month}월 {b.day}일까지")
    text = f"{when} 우리나라가 쓴 전기는 모두 {t:,.0f}억 kWh쯤입니다. "
    if old:
        text += f"지난해 같은 때({old[0]:,.0f}억 kWh)" + ("와 거의 같습니다. " if abs(t / old[0] - 1) < .0005 else f"보다 {abs(t / old[0] - 1) * 100:.1f}% {'많습니다' if t > old[0] else '적습니다'}. ") if year == today.year else f"{year - 1}년 같은 때({old[0]:,.0f}억 kWh)" + ("와 거의 같습니다. " if abs(t / old[0] - 1) < .0005 else f"보다 {abs(t / old[0] - 1) * 100:.1f}% {'많습니다' if t > old[0] else '적습니다'}. ")
    text += (f"순간의 크기로는 평균 {s.mean():,.0f}MW이고, 가장 많이 쓴 때는 {s.idxmax():%Y-%m-%d %H}시의 {s.max():,.0f}MW입니다. "
             "전력거래소의 시간별 수요를 더한 값입니다. 집이나 공장에서 바로 쓰는 태양광은 들어 있지 않고, 한전이 판 전기의 양과도 조금 다릅니다.")
    by = s.groupby(s.index.month if not mon else s.index.day).sum() / 1e5
    chart = {"꼴": "막대", "제목": f"{'달' if not mon else '날'}마다 쓴 전기", "단위": "억 kWh", "x": [f"{k}{'월' if not mon else '일'}" for k in by.index], "값": [{"이름": "합계", "y": [round(float(v), 1) for v in by]}]}
    return _out(text, f"{when} 쓴 전기의 합계", chart, ["우리나라는 하루에 전기 얼마나 써?", "작년 전기 총 사용량"])


COUNT = {"두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8, "아홉": 9, "열": 10}
TOP_DAYS = r"(?:톱|탑|top|TOP|상위)\s*(?P<a>\d{1,2})(?:\s*(?:일|개))?|(?P<b>\d{1,2})\s*(?:개|일|곳|번|위까지)|(?P<c>두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:개|번|날)|(?P<d>순위|순서대로|순으로|랭킹)"


def top_days(q, data, today):
    """「전기 제일 많이 쓴 날 톱5」. 하루 가운데 가장 많이 쓴 한 시간의 값으로 날을 줄 세운다."""
    m = re.search(TOP_DAYS, q)
    if not m or not re.search(r"(?:많이|적게|덜)\s*(?:쓴|썼던|쓰는)\s*날", q) or re.search(rf"{PRICE}|요일|주말|평일|휴일|기온|더[운웠]|추[운웠]|\d\s*월\s*\d+\s*일", q):
        return None
    n = int(m["a"] or m["b"] or COUNT.get(m["c"], 5))
    rest = re.sub(r"최근\s*(?:(?:일|1)\s*년|열두\s*달|12\s*개월)(?:\s*(?:동안|간|사이))?|(?:일|1)\s*년\s*(?:동안|간|중에?|사이)(?:에)?", " ", q[:m.start()] + " " + q[m.end():])
    x = data.demand.dropna()
    said = re.search(r"(20\d\d)\s*년|재작년|작년|지난해|올해|금년|역대|사상", rest)
    if month := re.search(r"(지난|저번|이번)\s*달|(?:(20\d\d)년\s*|(작년|지난해|올해)\s*)?(?<!\d)(1[0-2]|[1-9])월(?:에|의|달)?", rest):  # 「지난달 전기 많이 쓴 날 톱3」
        p = pd.Period(today, "M") - int(month[1] != "이번") if month[1] else None
        if not p:
            p = pd.Period(year=int(month[2]) if month[2] else today.year - (month[3] in ("작년", "지난해")), month=int(month[4]), freq="M")
            p = p - 12 if not (month[2] or month[3]) and p > pd.Period(today, "M") else p
        rest, x, said = rest.replace(month[0], " "), x[x.index.to_period("M") == p], None
    if not 1 < n <= 20 or re.search(r"\d", rest.replace(said[0], " ") if said else rest) or re.search(r"어제|지난\s*[주달]|이번|겨울|여름|봄(?![가-힣])|가을", rest):
        return None
    y = None if not said or said[0] in ("역대", "사상") else int(said[1]) if said[1] else today.year - {"재작년": 2, "작년": 1, "지난해": 1}.get(said[0], 0)
    x = x[x.index.year == y] if y else x if said else x if month or x.empty else x[x.index >= x.index[-1].normalize() - pd.Timedelta(days=364)]
    if x.empty:
        return None
    low = bool(re.search(r"적게|덜", q))
    day = x.groupby(x.index.normalize())
    top = (day.min() if low else day.max())[day.count() == 24]
    if len(top) < n:
        return None
    top = top.sort_values(ascending=low).head(n)
    at = day.idxmin() if low else day.idxmax()
    word = "적게" if low else "많이"
    show = lambda t: ("" if month else f"{t.year}년 ") + f"{t.month}월 {t.day}일" + f"({WD[t.dayofweek]})"  # noqa: E731
    text = (f"{x.index[0]:%Y-%m-%d}~{x.index[-1]:%Y-%m-%d}에 전기를 가장 {word} 쓴 날은 {show(top.index[0])}입니다. {at[top.index[0]].hour}시에 {top.iloc[0]:,.0f}MW였습니다. "
            f"그다음은 {', '.join(f'{show(t)} {v:,.0f}MW' for t, v in top.iloc[1:].items())}입니다. "
            f"하루 가운데 가장 {word} 쓴 한 시간의 값으로 비교했습니다.")
    chart = {"꼴": "막대", "제목": f"전기를 가장 {word} 쓴 날", "단위": "MW", "x": [f"{t.month}월 {t.day}일" if x.index[0].year == x.index[-1].year else f"{t:%y.%m.%d}" for t in top.index], "값": [{"이름": "최소" if low else "최대", "y": [round(float(v)) for v in top]}]}
    return _out(text, f"전기를 가장 {word} 쓴 날 {n}개", chart, ["역대 최대수요는 언제였어?", "오늘 전기 얼마나 쓰고 있어?"])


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
    if re.search(r"왜|이유|까닭", q) and abs(gap) >= 1:
        use = data.demand.dropna().reindex(x.index).dropna()
        on = (use.index.hour >= lo) & (use.index.hour <= hi)
        if on.any() and (~on).any() and ((less := float(use[on].mean() / use[~on].mean() - 1) * 100) > 0) == (gap > 0) and abs(less) >= 1:  # 쓰는 양과 값이 같은 쪽일 때만
            head += f"이때 쓰는 전기도 나머지 시간보다 평균 {abs(less):.1f}% {'많습니다' if less > 0 else '적습니다'}. 도매가격은 그 시간에 돌린 발전기 가운데 가장 비싼 것에 맞춰 정해져, {'많이 쓸수록 비싼 발전기까지 돌리게' if less > 0 else '적게 쓰면 비싼 발전기를 덜 돌리게'} 됩니다. "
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


SEASON = {"봄": (3, 4, 5), "여름": (6, 7, 8), "가을": (9, 10, 11), "겨울": (12, 1, 2)}


def last_season(data, name):
    """자료가 거의 다 있는 가장 최근의 그 철의 시각별 수요와 그 이름. 없으면 (None, "")."""
    x = data.demand.dropna()
    x = x[x.index.month.isin(SEASON[name])]
    year = x.index.year + (x.index.month == 12)
    for y in sorted(set(year), reverse=True):
        s = x[year == y]
        if len(s) >= 24 * 80 and s.groupby(s.index.month).size().min() >= 24 * 20 and s.index[-1].month == SEASON[name][-1]:
            return s, f"{y - 1}년 12월~{y}년 2월" if name == "겨울" else f"{y}년 {SEASON[name][0]}~{SEASON[name][-1]}월"
    return None, ""


def season_hours(q, data, today):
    """「전기 제일 많이 쓰는 시간이 겨울이랑 여름이랑 달라?」. 두 철의 하루를 시각마다 평균 내어 나란히 놓는다."""
    said = list(dict.fromkeys(re.findall(r"(?<![가-힣])(봄|여름|가을|겨울)", q)))
    if len(said) != 2 or not re.search(r"시간대?(?!\s*동안)|몇\s*시|때(?![가-힣])|피크", q) or not re.search(r"제일|가장|최대|최고|피크|시간대|몇\s*시", q) or re.search(rf"{PRICE}|예측|예상|요금|기온|발전|태양광|원전|20\d\d|재작년", q):
        return None
    got = [(n, *last_season(data, n)) for n in said]
    if any(s is None for _, s, _ in got):
        return None
    by = [(n, span, s.groupby(s.index.hour).mean()) for n, s, span in got]
    few = bool(re.search(r"적게|덜|최저|조금", q))
    at = [(b.idxmin() if few else b.idxmax()) for _, _, b in by]
    word = "적게" if few else "많이"
    nun = lambda n: n + "에는"  # noqa: E731
    head = f"{by[0][0]}과 {by[1][0]} 모두 {at[0]}시에 전기를 가장 {word} 씁니다. " if at[0] == at[1] else f"전기를 가장 {word} 쓰는 시각은 {by[0][0]} {at[0]}시, {by[1][0]} {at[1]}시로 서로 다릅니다. "
    text = (head + f"그 시각의 평균은 {by[0][0]} {by[0][2][at[0]]:,.0f}MW, {by[1][0]} {by[1][2][at[1]]:,.0f}MW입니다. "
            + " ".join(f"{nun(n)} {b.idxmin() if not few else b.idxmax()}시에 가장 {'적게' if not few else '많이'} 씁니다({b.min() if not few else b.max():,.0f}MW)." for n, _, b in by)
            + f" {by[0][1]}과 {by[1][1]}의 날마다를 시각별로 평균 낸 값이라, 하루하루는 다를 수 있습니다.")
    chart = {"꼴": "선", "제목": f"{by[0][0]}과 {by[1][0]}의 시간대별 평균 수요", "단위": "MW", "x": [f"{h}시" for h in range(24)], "값": [{"이름": n, "y": [round(float(v)) for v in b]} for n, _, b in by]}
    return _out(text, f"{by[0][0]}과 {by[1][0]}의 시간대별 수요 비교", chart, ["여름이랑 겨울 전기 비교", "점심시간에 전기 줄어들어?"])


def why_season(q, data, today):
    """「여름에 전기 왜 많이 써」. 까닭을 단정하지 않고, 기온이 1°C 달라질 때 수요가 얼마나 움직였는지와 봄(가을)보다 얼마나 많았는지를 말한다."""
    m = re.search(r"(?<![가-힣])(?:올\s*|지난\s*|작년\s*)?(여름|겨울)(?:철)?(?:에는|에|엔|이면|은|는)?\s", q)
    if not m or not re.search(r"왜|이유|까닭", q) or not re.search(r"(?:전기|전력)(?!\s*(?:요금|세|료|값|가격|차))|수요", q) or not re.search(r"많이|늘|더\s|높", q) or re.search(rf"{PRICE}|발전|20\d\d|보다|비교|예측|[봄]\s|가을|역대|최고|최대", q):
        return None
    (s, span), (o, was) = last_season(data, m[1]), last_season(data, "봄" if m[1] == "여름" else "가을")
    if s is None or o is None or not len(data.weather):
        return None
    d = s.groupby(s.index.normalize()).agg(["mean", "count"])
    d = d[(d["count"] == 24) & workdays(d.index)]["mean"]
    j = pd.concat([d.rename("수요"), data.weather["기온"]], axis=1, join="inner").dropna()
    if len(j) < 30:
        return None
    r, slope = float(j["수요"].corr(j["기온"])), float(j["기온"].cov(j["수요"]) / j["기온"].var())
    hot = m[1] == "여름"
    if (slope > 0) != hot or abs(r) < .5:
        return None
    what = ("더울수록", "냉방", "높을") if hot else ("추울수록", "난방", "낮을")
    text = (f"{what[0]} 전기를 많이 쓰기 때문으로 보입니다. {span}의 평일에는 하루 평균기온이 1°C {what[2]} 때마다 평균 {abs(slope):,.0f}MW를 더 썼습니다(상관계수 {r:.2f}). "
            f"그 {m[1]} 전체로는 평균 {s.mean():,.0f}MW로, {was}({o.mean():,.0f}MW)보다 {(s.mean() / o.mean() - 1) * 100:.1f}% 많았습니다. "
            f"{what[1]}에 쓴 전기만 따로 잰 자료는 없어 {what[1]} 때문이라고 확인한 것은 아니지만, 기온과 사용량은 이렇게 함께 움직였습니다.")
    low = (j["기온"] // 2 * 2).astype(int)
    by = j["수요"].groupby(low).agg(["mean", "count"])
    by = by[by["count"] >= 3]
    chart = {"꼴": "막대", "제목": f"{span} 평일, 하루 평균기온마다의 평균 수요", "단위": "MW", "x": [f"{t}~{t + 2}°C" for t in by.index], "값": [{"이름": "평균", "y": [round(float(v)) for v in by["mean"]]}]}
    return _out(text, f"{m[1]}에 전기를 많이 쓰는 까닭, {span}", chart, ["역대 가장 많이 쓴 날은?", f"{'추우면' if hot else '더우면'} 전기 더 써?"])


def reply(q, data, today):
    if a := season_hours(q, data, today) or why_season(q, data, today):
        return a
    if a := year_end(q, data, today) or rest_today(q, data, today) or red_days(q, data, today) or (top_days(q, data, today) if re.search(r"지난\s*달|저번\s*달|이번\s*달|\d\s*월", q) and re.search(POWER, q) else None):
        return a
    if not re.search(rf"{POWER}|{PRICE}", q) or re.search(ELSE, q):
        return None
    return so_far(q, data, today) or top_days(q, data, today) or two_days(q, data, today) or against(q, data, today) or one_day(q, data, today) or two_parts(q, data, today) or cheaper(q, data, today) or lunch(q, data, today) or whole_day(q, data, today) or whole_year(q, data, today)
