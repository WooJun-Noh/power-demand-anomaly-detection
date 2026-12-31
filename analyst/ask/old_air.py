"""「작년에 바람이 가장 셌던 날은?」 「2025년 7월 서울 습도는?」 「작년 대관령에 눈 얼마나 쌓였어?」 「첫눈 언제 왔어?」 — 지난 해들의 바람 · 습도 · 체감온도 · 쌓인 눈.

값은 past.write_air()가 해마다 한 파일(ask/air_<해>.json)로 줄인 것이고, 물을 때 받는다(live.Missing). 지난 두 주와 앞날은 wind.py가, 쌓일 확률은 sky.py가 답한다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import ahead, live, spots, words
from .spots import once, short

SNOW = r"(?<![가-힣])(?:첫\s*)?(?:함박)?눈(?:이|은|도)?(?=\s|$|[?.!])|눈\s*(?=쌓)|쌓\S*|적설\S*|첫눈\S*|폭설\S*|대설\S*"
CAME = r"[왔온]\S*|내[렸린리]\S*|많[았이은]\S*|며칠\S*|몇\s*(?:번|일|cm|센티\S*)\S*|\d*\s*(?:cm|센티\S*|센치\S*)|깊\S*|양(?=\s|$|[은이?])"
EVER = r"역대|지금까지|여태\S*|그동안|통틀어|전체\s*기간"
FIRST = 2024
MONTH = r"(?:몇\s*월|(?:어느|무슨|어떤)\s*달|(?<=[가-힣])(?<!지난)(?<!저번)(?<!이번)(?<!다음)\s*달(?=[은이?]|\s*(?:언제|$)))\S*"
CREDIT = "출처: 기상청 종관기상관측(ASOS)"
ASKS = ["작년에 바람이 가장 셌던 날은?", "2025년 7월 서울 습도는?", "작년에 눈이 가장 많이 쌓인 곳은?"]
HOW = {"바람": "바람은 매시 정각에 잰 10분 평균 가운데 그날 가장 센 것입니다. 순간적으로는 이보다 훨씬 세게 불었을 수 있습니다.",
       "습도": "습도는 하루 스물네 시간의 평균입니다.", "건조": "하루 가운데 습도가 가장 낮은 때의 값입니다.",
       "추위": "체감온도는 기온과 바람으로 기상청 식에 따라 셈한, 하루 가운데 가장 낮은 값입니다(10월부터 4월까지).",
       "더위": "체감온도는 기온과 습도로 기상청 식에 따라 셈한, 하루 가운데 가장 높은 값입니다(5월부터 9월까지).",
       "눈": "눈은 땅에 쌓인 깊이로 잽니다. 「새로 쌓인 눈」은 그날 가장 깊었을 때에서 전날 마지막 깊이를 뺀 값입니다. 날리기만 하고 쌓이지 않은 눈은 들어 있지 않습니다."}
#          말할 이름, 무엇이, 가장 큰 날, 가장 작은 날, 단위, 여러 날을 하나로 줄이는 법
SAY = {"바람": ("하루 가장 센 바람", "바람이", "셌던", "약했던", "m/s", "max"), "습도": ("습도", "습도가", "높았던", "낮았던", "%", "mean"), "건조": ("하루 가장 낮은 습도", "습도가", "높았던", "낮았던", "%", "min"),
       "추위": ("하루 최저 체감온도", "체감온도가", "높았던", "낮았던", "°C", "min"), "더위": ("하루 최고 체감온도", "체감온도가", "높았던", "낮았던", "°C", "max"), "눈": ("쌓인 눈", "눈이", "깊이 쌓인", "얕게 쌓인", "cm", "max")}


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def since(data):
    """바람 · 습도 · 눈 · 볕 · 안개가 있는 해들. 기온과 비는 그보다 앞의 해(2019년부터)도 있다."""
    return [y for y in data.spot_years if y >= FIRST]


def table(data, col, a, b):
    """a~b의 (날짜 × 지점). 아직 안 받은 해가 있으면 모두 한꺼번에 받게 한다."""
    paths = [f"ask/air_{y}.json" for y in range(a.year, b.year + 1) if y in since(data)]
    if need := [p for p in paths if p not in data.live.got]:
        raise live.Missing(*need)
    out = [pd.DataFrame(d["칸"][col], pd.date_range(d["시작"], periods=len(d["칸"][col])), d["지점"], dtype=float) for p in paths if (d := data.live.get(p))]
    if not out:
        return pd.DataFrame()
    t = pd.concat(out)
    return t[(t.index >= pd.Timestamp(a)) & (t.index <= pd.Timestamp(b))].dropna(how="all").dropna(how="all", axis=1)


def fmt(col, v):
    return f"{v:.0f}%" if col in ("습도", "건조") else f"{v:.1f}{SAY[col][4]}"


def day_(t):
    return f"{t.year}년 {t.month}월 {t.day}일"


def span(a, b):
    """「2025년」 「2025년 7월」 「2025년 7월 3일」 「2025년 12월~2026년 2월」"""
    end = (b + timedelta(days=1)).day == 1
    if a == b:
        return day_(a)
    if a.day == 1 and end and a.year == b.year:
        return f"{a.year}년" if (a.month, b.month) == (1, 12) else f"{a.year}년 {a.month}월" + (f"~{b.month}월" if a.month != b.month else "")
    if a.day == 1 and end:
        return f"{a.year}년 {a.month}월~{b.year}년 {b.month}월"
    if a.day == 1 and (a.month == 1 or (a.year, a.month) == (b.year, b.month)):  # 아직 안 끝난 달이나 해
        return f"{a.year}년 {a.month}월({b.day}일까지)" if (a.year, a.month) == (b.year, b.month) else f"{f'{a.year}년~' if a.year != b.year else ''}{b.year}년({b.month}월 {b.day}일까지)"
    return f"{day_(a)}~{day_(b)}"


def _ok(text, title, col, today, chart=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": title, "메모": [CREDIT, HOW[col]], "줄": [], "그래프": [chart] if chart else [], "예시": ASKS}


def _bars(title, col, pairs, unit=None):
    return {"꼴": "막대", "제목": title, "단위": unit or SAY[col][4], "x": [k for k, _ in pairs], "값": [{"이름": "실제", "y": [round(float(v), 0 if col in ("습도", "건조") else 1) for _, v in pairs]}]}


def both_years(q, ps, today, last):
    """「작년이랑 재작년」처럼 해 둘만 말하면 기간도 둘이다(planner._periods는 앞의 것 하나만 준다)."""
    ys = list(dict.fromkeys(int(y) if y else today.year - (w != "올해") for y, w in re.findall(r"(20\d\d)년|(작년|지난해|올해)", q)))
    whole = len(ps) == 1 and (ps[0][0].month, ps[0][0].day, ps[0][1].month, ps[0][1].day) == (1, 1, 12, 31)
    if not whole or len(ys) != 2:
        return ps
    end = (last.month, min(last.day, 28) if last.month == 2 else last.day) if today.year in ys else (12, 31)  # 아직 안 끝난 올해가 있으면 두 해 모두 같은 날까지만 본다
    return [(date(y, 1, 1), date(y, *end)) for y in ys]


def column(kind, q, a, b):
    if kind != "체감":
        return "건조" if kind == "습도" and re.search(r"건조|최저", q) and re.search(rf"{spots.WHERE}|최저", q) else kind
    winter = lambda m: m >= 10 or m <= 4  # noqa: E731
    if (b - a).days < 150 or winter(a.month) == winter(b.month) and (b - a).days < 200:
        return "추위" if winter(a.month) else "더위"
    return "더위" if re.search(r"높|덥|더[워운웠울]|여름", q) else "추위"


def first_snow(q, data, today, said):
    """「첫눈 언제 왔어?」. 겨울은 시작한 해로 부른다. 「작년 첫눈」은 작년 가을부터의 겨울."""
    m = re.search(r"(20\d\d)\s*년", q)
    y = int(m[1]) if m else today.year - 1 if re.search(r"작년|지난해|지난\s*겨울", q) else today.year - 2 if "재작년" in q else today.year - (today.month < 10)
    y = today.year - 2 if "재작년" in q else y
    if y not in since(data):
        return _no(f"쌓인 눈 자료는 {min(since(data))}년부터 있습니다.")
    t = table(data, "새눈", date(y, 10, 1), min(date(y + 1, 4, 30), today))
    if t.empty:
        return _no(f"{y}년 가을부터의 눈 자료가 아직 없습니다.")
    names, when = [(k, s) for k, v in said if (s := [x for x in v if x in t])], f"{y}년 가을부터의 겨울"
    if said and not names:
        return _no(f"{said[0][0]}에는 쌓인 눈을 재는 곳이 없습니다.")
    seen = {k: (d := t.index[(t[s] > 0).any(axis=1)]) is not None and len(d) and d[0] for k, s in (names or [(c, [c]) for c in spots.CITIES if c in t])}
    if said:
        text = " ".join(f"{when}에 {k}에 눈이 처음 쌓인 날은 {day_(d)}입니다({t.loc[d, dict(names)[k]].max():.1f}cm)." if d else f"{when}에 {k}에는 아직 눈이 쌓이지 않았습니다." if y == today.year - (today.month < 5) else f"{when}에 {k}에는 눈이 쌓이지 않았습니다." for k, d in seen.items())
    else:
        d = t.index[(t > 0).any(axis=1)]
        if not len(d):
            return _ok(f"{when}에는 아직 눈이 쌓인 곳이 없습니다.", "첫눈", "눈", today)
        at = t.loc[d[0]]
        text = f"{when}에 전국에서 눈이 처음 쌓인 날은 {day_(d[0])}이고, 쌓인 곳은 {' · '.join(short(x) for x in at[at > 0].sort_values(ascending=False).index[:4])}입니다. 도시마다는 "
        text += ", ".join(f"{k} {v.month}월 {v.day}일" for k, v in sorted(((k, v) for k, v in seen.items() if v), key=lambda p: p[1])) + "입니다." if any(seen.values()) else "아직 쌓인 곳이 없습니다."
        if none := [k for k, v in seen.items() if not v]:
            text += f" {', '.join(none)}에는 쌓인 적이 없습니다." if any(seen.values()) else ""
    return _ok(text + " 눈이 날리기만 하고 쌓이지 않은 날은 알 수 없어, 기상청이 발표하는 첫눈보다 늦을 수 있습니다.", f"처음 쌓인 눈 {when}", "눈", today)


def last_snow(data, today, last, said):
    """「마지막으로 눈 온 게 언제야?」"""
    t = table(data, "새눈", date(max(min(since(data)), last.year - 1), 1, 1), last)
    names = [(k, s) for k, v in said if (s := [x for x in v if x in t])]
    if t.empty or said and not names:
        return _no(f"{said[0][0]}에는 쌓인 눈을 재는 곳이 없습니다." if said else "눈 자료를 받지 못했습니다.")
    got = {k: d[-1] for k, s in (names or [(c, [c]) for c in spots.CITIES if c in t]) if len(d := t.index[(t[s] > 0).any(axis=1)])}
    if not got:
        return _ok(f"{t.index[0].year}년부터 {names[0][0]}에는 눈이 쌓인 적이 없습니다.", "마지막으로 쌓인 눈", "눈", today)
    if said:
        text = " ".join(f"{k}에 눈이 마지막으로 새로 쌓인 날은 {day_(d)}입니다({t.loc[d, dict(names)[k]].max():.1f}cm)." for k, d in got.items())
    else:
        text = "눈이 마지막으로 새로 쌓인 날은 " + ", ".join(f"{k} {f'{d.year}년 ' if d.year != last.year else ''}{d.month}월 {d.day}일" for k, d in got.items()) + "입니다."
    return _ok(f"{text} {day_(last)}까지의 자료로 찾았습니다. 날리기만 한 눈은 알 수 없습니다.", "마지막으로 쌓인 눈", "눈", today)


def snow(q, data, today):
    """지난 해들의 눈. 매일 모으기 시작한 뒤의 하루(「어제 눈 쌓였어?」)와 앞날은 None을 돌려 다른 곳에 맡긴다."""
    from .talk import OTHER, snow_only
    s = words.spell(q)
    if data.live is None or not data.spot_years or not snow_only(re.sub(r"첫\s*눈", "눈", s)) or not re.search(SNOW, s) or re.search(OTHER.replace("|쓰|쓴|썼|써|쓸", ""), s) or re.search(r"사고|지하철|버스|인구|매물|안과|시력", s):
        return None
    if re.search(r"내일|모레|글피|주말|다음|앞으로|오늘|지금|올까|올지|쌓일|예보|확률|\S보다", s) and not re.search(r"첫\s*눈\S*\s*(?:이\s*)?언제\s*(?:왔|내렸|쌓였)", s):
        return None
    if not re.search(r"[왔렸였했었]|온(?=\s|$)|쌓인|까지\s*눈\s*온", s) and ahead.find(s + " 예상", today):  # 「1월 1일부터 6일까지 눈 와?」도 앞날이다
        return None
    if re.search(r"(?:이번|금)\s*주", s) and not re.search(r"[왔렸였했었]|온(?=\s|$)|쌓인|첫\s*눈|까지", s):  # 「이번 주에 눈 와?」는 지나간 월요일이 아니라 앞으로 올지를 묻는 말이다(sky.py)
        return None
    return reply(s, "눈", data, today)


def reply(q, kind, data, today):
    from .planner import _periods, cannot
    from .wind import ASK, FILL
    if data.live is None or not data.spot_years or not len(data.spots):
        return None
    if re.search(r"평년|예년|평소|보통", q):
        return _no(f"평년값(지난 서른 해의 평균)은 자료에 없습니다. {min(since(data))}년부터의 값은 답할 수 있습니다.")
    if re.search(r"(?:작년|지난해)\s*(?:보다|대비|에\s*비)", q) and not re.search(r"올해|금년|지난\s*[달주]|이번|올\s*[여겨가봄]|\d", q):  # 「습도 작년보다 높아?」의 이쪽은 올해다. 두면 작년 하나만 답한다
        q = "올해 " + q
    first, last = date(min(since(data)), 1, 1), data.spots.index.get_level_values(0).max().date()
    names = spots.names(data)
    said, rest = spots.find(q, names)
    if kind == "눈" and re.search(r"첫\s*눈|눈\S*\s*처음|처음\S*\s*눈", q):
        return first_snow(q, data, today, said)
    if kind == "눈" and ("마지막" in q or re.search(r"눈\S*\s*언제\s*(?:왔|내렸)", q) and not re.search(r"\d|작년|지난|올해", q)):
        return last_snow(data, today, last, said)
    if re.search(r"(?:어느|무슨|몇\s*년|어떤)\s*해|(?<![가-힣])해(?=[는가]\s)", rest):
        return None
    where, month, most = bool(re.search(spots.WHERE, rest)), re.search(MONTH, rest), re.search(words.MOST, rest)
    bare = re.sub(rf"{SNOW}|{CAME}" if kind == "눈" else "|".join(ASK.values()), " ", rest)
    hours = pd.Series(0.0, index=pd.date_range(first, last))
    bare = words.plain("날씨 " + re.sub(rf"{MONTH}|{EVER}", " ", bare), today, hours, hours)
    try:
        ps = both_years(bare, _periods(bare, today, last), today, last)
    except ValueError:
        return None
    words_ = re.sub("|".join([spots.WHERE, words.MOST, FILL, r"셌\S*|셀\S*|잔잔\S*|중에?서?|사이|이랑|비교|차이|나요|났"]), " ", bare)
    if small := spots.too_small(words_):
        return _no(spots.no_small(small, ASKS[1]))
    if why := cannot("날씨 " + words_):
        return _no(why)
    if not ps and not (month or re.search(EVER, q)):
        return None
    if kind == "눈" and ps and all(a >= spots.SNOW_FROM and a == b for a, b in ps):
        return None
    ps = [(max(a, first), min(b, last)) for a, b in ps] or [(first, last)]
    if any(a > b for a, b in ps):
        return _no(f"그때의 값은 자료에 없습니다. {first}부터 {last}까지 있습니다.")
    col = column(kind, q, *ps[0])
    if col in ("추위", "더위") and any(column(kind, "", *p) != col for p in ps[1:]):
        return _no("추운 때와 더운 때의 체감온도는 셈하는 식이 달라 서로 견주지 않습니다. 기온으로 물어보세요. 예: 「1월과 7월 기온 비교」")
    ts = [table(data, "체감" if col in ("추위", "더위") else col, *p) for p in ps]
    if col in ("추위", "더위"):
        ts = [t[t.index.month.isin((10, 11, 12, 1, 2, 3, 4)) == (col == "추위")] if len(t) else t for t in ts]
    here = [(k, s) for k, v in said if (s := [x for x in v if len(ts[0]) and x in ts[0]])]
    if any(t.empty for t in ts):
        return _no(f"그때의 값은 자료에 없습니다. {first}부터 {last}까지 있습니다.")
    if said and len(here) < len(said):
        return _no(f"{' · '.join(k for k, _ in said if k not in dict(here))}에는 {'쌓인 눈을' if kind == '눈' else '그 값을'} 재는 곳이 없습니다.")
    new = [table(data, "새눈", *p) for p in ps] if kind == "눈" else None
    name, what, big, small_, unit, how = SAY[col]
    low = how == "min" or bool(re.search(r"건조|낮[은았]|약[한했]|적[은게]|덜", rest))
    word = small_ if low else big
    when, t = span(*ps[0]), ts[0]
    n = len(t)
    title = f"{name} {when}"
    few = "" if n >= (ps[0][1] - ps[0][0]).days + 1 or col in ("추위", "더위") else f" 자료가 있는 {n}일로 계산했습니다."
    if month:
        d = (new[0] if new else t)[here[0][1] if here else slice(None)].mean(axis=1)
        by = d.resample("MS").sum() if new else d
        by = by.groupby(by.index.month).mean().sort_values(ascending=low)
        place, u = here[0][0] if here else "전국", "cm" if new else unit
        say = lambda v: f"{v:.1f}cm" if new else fmt(col, v)  # noqa: E731
        text = f"{when} {place}에서 {'눈이 가장 많이 새로 쌓인' if new else f'{what} 가장 {word}'} 달은 {by.index[0]}월({say(by.iloc[0])})입니다. 그다음은 " + ", ".join(f"{m}월({say(v)})" for m, v in by.iloc[1:4].items()) + " 순입니다. "
        return _ok(text + ("한 달 동안 새로 쌓인 깊이를 더해 해마다의 값을 평균했습니다." if new else f"{name}을 달마다 평균했습니다.".replace("습도을", "습도를").replace("온도을", "온도를")), title, col, today, _bars(f"{place} 달마다", col, [(f"{m}월", v) for m, v in by.sort_index().items()], u))
    if len(ps) == 2:
        s = here[0][1] if here else list(t.columns.intersection(ts[1].columns))
        full = lambda x: float(x[s].mean(axis=1).sum()) if new else float(x[s].mean(axis=1).mean())  # noqa: E731
        v = [full(x) for x in (new or ts)]
        place, k = here[0][0] if here else "전국", 0 if v[0] >= v[1] else 1
        say = lambda x: f"{x:.1f}cm" if new else fmt(col, x)  # noqa: E731
        same = abs(v[0] - v[1]) < (1 if unit == "%" else .1)
        head = "두 때가 거의 같습니다." if same else f"{span(*ps[k])}에 {'눈이 더 많이 새로 쌓였습니다' if new else what + ' 더 ' + ('셌습니다' if col == '바람' else '높았습니다')}."
        text = f"{place}에서는 {head} {'새로 쌓인 눈을 모두 더하면' if new else '하루 값을 평균하면'} {span(*ps[0])} {say(v[0])}, {span(*ps[1])} {say(v[1])}입니다."
        short_ = [span(*p) for p, x in zip(ps, ts) if len(x) < (p[1] - p[0]).days + 1]
        return _ok(text, f"{name} 비교", col, today, _bars(f"{place} {name}", col, [(span(*p), x) for p, x in zip(ps, v)])) if not short_ else _ok(text + " 자료가 빠진 날이 조금 있습니다.", f"{name} 비교", col, today)
    whole = getattr(t, how)().dropna()
    on = (t.idxmin() if how == "min" else t.idxmax()) if how != "mean" else None
    at = lambda s: f"({fmt(col, whole[s])}{f', {on[s].year}년 ' if on is not None and n > 1 and ps[0][0].year != ps[0][1].year else ', ' if on is not None and n > 1 else ''}{f'{on[s].month}월 {on[s].day}일' if on is not None and n > 1 else ''})"  # noqa: E731
    if len(here) > 1:
        v = sorted(((k, float((new[0] if new else t)[s].mean(axis=1).agg("sum" if new else "mean"))) for k, s in here), key=lambda p: p[1], reverse=not low)
        say = lambda x: f"{x:.1f}cm" if new else fmt(col, x)  # noqa: E731
        text = f"{when}에 {'새로 쌓인 눈을 모두 더하면' if new else '하루 값을 평균하면'} " + ", ".join(f"{k} {say(x)}" for k, x in v) + "입니다. "
        text += "거의 같습니다." if abs(v[0][1] - v[-1][1]) < (1 if unit == "%" else .1) else f"{v[0][0]}{'이' if (ord(v[0][0][-1]) - 0xAC00) % 28 else '가'} {'가장' if len(v) > 2 else '더'} " + ("많이 쌓였습니다." if new else {"셌던": "셌습니다.", "약했던": "약했습니다.", "높았던": "높았습니다.", "낮았던": "낮았습니다."}[word])
        return _ok(text + few, title, col, today, _bars(title, col, v))
    if where:
        v = whole[here[0][1]] if here else whole
        v = v.sort_values(ascending=low)
        if kind == "눈" and v.iloc[0] <= 0:
            return _ok(f"{when}에{f' {here[0][0]}에서' if here else ''} 눈이 쌓인 곳은 없습니다.", title, col, today)
        v, many = once(v[v > 0] if kind == "눈" else v), len(v)
        text = f"{when}{f' {here[0][0]}에서' if here else '에'} {what} 가장 {word} 곳은 {short(v.index[0])}{at(v.index[0])}입니다."
        text += " 그다음은 " + ", ".join(short(k) + at(k) for k in v.index[1:4]) + " 순입니다." if len(v) > 3 else ""
        text += f" 눈이 쌓인 적이 있는 곳은 모두 {len(v)}곳입니다." if kind == "눈" else f" 관측 지점 {many}곳을 비교했습니다."
        return _ok(text + few, title, col, today, _bars(title, col, [(short(k), x) for k, x in v.iloc[:10].items()]))
    s = here[0][1] if here else list(t.columns)
    place = here[0][0] if here else "전국"
    line = t[s].mean(axis=1)
    if kind == "눈":
        return _snow_place(when, place, t[s], new[0][[x for x in s if x in new[0]]], few, title, today, bool(here), bool(re.search(r"며칠|몇\s*(?:번|일)", rest)))
    if n == 1:
        v = float(line.iloc[0])
        text = f"{when} {place}의 {name}{'은' if (ord(name[-1]) - 0xAC00) % 28 else '는'} {fmt(col, v)}였습니다" + (f"(관측 지점 {len(s)}곳 평균)" if len(s) > 1 else "") + "."
        return _ok(text + (f" 가장 {'낮은' if low else '센' if col == '바람' else '높은'} 곳은 {short((whole[s].idxmin() if low else whole[s].idxmax()))}{at(whole[s].idxmin() if low else whole[s].idxmax())}입니다." if len(s) > 1 else ""), title, col, today)
    top, end = (line.idxmin(), line.idxmax()) if low else (line.idxmax(), line.idxmin())
    best = f"{what} 가장 {word} 날은 {day_(top)}({fmt(col, line[top])})입니다."
    mean = f"{name}{'은' if (ord(name[-1]) - 0xAC00) % 28 else '는'} 평균 {fmt(col, line.mean())}였습니다."
    text = f"{when} {place}에서 {best} 이 기간의 {mean}" if most else f"{when} {place}의 {mean} {best}"
    if col == "바람" and here:
        text += f" 강한 바람(9m/s 이상)이 분 날은 {f'{k}일입니다' if (k := int((line >= 9).sum())) else '없습니다'}."
    if col == "더위" and here:
        text += f" 33°C를 넘은 날은 {f'{k}일입니다' if (k := int((line >= 33).sum())) else '없습니다'}."
    if not here:
        k = whole.idxmin() if low else whole.idxmax()
        dated = at(k) if on is None or on[k].year == today.year else at(k).replace(f", {on[k].month}월", f", {on[k].year}년 {on[k].month}월")
        text += " 전국은 관측 지점들의 평균입니다." + (f" 지점 하나로는 {short(k)}{dated}의 값이 가장 {'낮았' if low else '셌' if col == '바람' else '높았'}습니다." if how != "mean" else "")
    m = line.resample("MS").mean().dropna()
    chart = _bars(f"{place} {name}(달마다 평균)", col, [(f"{x:%Y-%m}", v) for x, v in m.items()]) if len(m) > 2 else {"꼴": "선", "제목": f"{place} {name}", "단위": unit, "x": [f"{x:%Y-%m-%d}" for x in line.index], "값": [{"이름": "실제", "y": [round(float(v), 1) for v in line]}]} if n > 2 else None
    return _ok(text + few, title, col, today, chart)


def _snow_place(when, place, deep, new, few, title, today, one, count=False):
    """한 곳(또는 전국)에 쌓인 눈."""
    top = deep.max(axis=1)
    if not top.max() > 0:
        return _ok(f"{when} {place}에는 눈이 쌓인 적이 없습니다. 날리기만 한 눈은 알 수 없습니다." + few, title, "눈", today)
    if len(deep) == 1:
        k, x = deep.iloc[0].idxmax(), new.iloc[0].max() if len(new) else 0
        many = int((deep.iloc[0] > 0).sum())
        head = f"{when} {place}에는 눈이 {top.iloc[0]:.1f}cm까지 쌓여 있었습니다." if one and deep.shape[1] == 1 else f"{when} {place}에서 눈이 쌓여 있던 곳은 {many}곳이고, 가장 깊었던 {short(k)}에는 {top.iloc[0]:.1f}cm까지 쌓였습니다." if many > 1 else f"{when} {place}에서 눈이 쌓여 있던 곳은 {short(k)}뿐이고, {top.iloc[0]:.1f}cm까지 쌓였습니다."
        return _ok(head + (f" 그날 새로 쌓인 눈은 {x:.1f}cm입니다." if x > 0 else " 그날 새로 쌓인 눈은 없습니다."), title, "눈", today)
    d, m = top.idxmax(), new.mean(axis=1)
    on = f"{day_(d)}({top.max():.1f}cm{'' if deep.shape[1] == 1 else ', ' + short(deep.loc[d].idxmax())})"
    if not one:
        wide = (new > 0).sum(axis=1)
        text = f"{when} 전국에서 눈이 가장 널리 새로 쌓인 날은 {day_(wide.idxmax())}(관측 지점 {new.shape[1]}곳 가운데 {wide.max()}곳)입니다. 가장 깊이 쌓였던 때는 {on}입니다."
        if count:
            text = f"{when}에 눈이 새로 쌓인 날은 " + ", ".join(f"{c} {int((new[c] > 0).sum())}일" for c in spots.CITIES if c in new) + "입니다. " + text
    else:
        text = f"{when} {place}에 눈이 새로 쌓인 날은 {int((m > 0).sum())}일이고, 새로 쌓인 깊이를 모두 더하면 {m.sum():.1f}cm{'(지점 평균)' if deep.shape[1] > 1 else ''}입니다. 가장 깊이 쌓여 있던 날은 {on}입니다."
    by = m.resample("MS").sum()
    return _ok(text + few, title, "눈", today, _bars(f"{place} 달마다 새로 쌓인 눈", "눈", [(f"{x:%Y-%m}", v) for x, v in by.items()]) if len(by) > 2 else None)
