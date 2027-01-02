"""「내일 아침 서울 몇 도야?」 「퇴근할 때 추워?」 「내일 몇 시에 제일 추워?」 — 하루 안의 어느 때의 기온.

값은 part4_forecast/day_temps.py가 네 예보로 낸 세 시간마다의 기온과 아침 최저(3~9시)다. 자정 뒤에 낸 forecast/sky의 칸으로 온다.
전에는 아침을 물어도 하루 최저기온으로 답했다. 낮부터 추워지는 날의 최저는 밤늦게 나오므로, 2026-12-31 서울 아침을 -7.3°C라고 했다(아침 예상은 -0.4°C).
"""

import re

import pandas as pd

from . import sky, spots, words

CLOCK, MORNING = [f"{h}시" for h in range(0, 24, 3)], "아침"
# 며칠 뒤(하루 뒤부터)마다, 지난 예보로 시험했을 때 열에 아홉이 들어온 폭(°C). part4_forecast/day_temps_score.csv의 「폭」
MISS = {MORNING: [1.9, 2.0, 2.2, 2.4, 2.6, 3.0, 3.4], "시각": [2.1, 2.3, 2.5, 2.8, 3.3, 3.7, 4.1]}
LATE = 1.5  # 하루 최저가 아침 최저보다 이만큼(°C) 넘게 낮으면 밤에 나온다고 밝힌다

GO, BACK = r"(?:출근|등교|등굣|출근길|아침\s*운동)", r"(?:퇴근|하교|하굣)"
WAY = r"(?:\s*(?:시간대?|길|할|하는|때|에))*"
PART = {"새벽": r"(?:이른\s*)?새벽", "출근": rf"(?:아침\s*)?{GO}{WAY}", "퇴근": rf"(?:저녁\s*)?{BACK}{WAY}", "아침": r"아침(?:\s*(?:시간|때))?", "오전": r"오전", "점심": r"점심(?:\s*(?:시간|때))?",
        "오후": r"오후", "저녁": r"저녁(?:\s*(?:시간|때|무렵))?", "밤": r"(?:늦은\s*|한\s*)?(?<![가-힣])밤(?:\s*늦게)?|밤사이|간밤"}
AT = {"새벽": (3, 6), "출근": (6, 9), "오전": (9, 12), "점심": (12,), "오후": (15, 18), "저녁": (18, 21), "퇴근": (18, 21)}
OCLOCK = r"(?<![가-힣\d])(?:(?P<때>새벽|아침|오전|점심|낮|오후|저녁|밤)\s*)?(?P<시>\d{1,2}|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|열한|열두)\s*시(?!간)(?:\s*(?:쯤|경|정도|무렵))?"
NUMBER = {w: i for i, w in enumerate("한 두 세 네 다섯 여섯 일곱 여덟 아홉 열 열한 열두".split(), 1)}
WHICH = r"(?:몇\s*시|언제|어느\s*(?:시간|때))\S*|(?<=[운은울한]\s)(?:시간|시각|때)\S*(?:\s*(?:언제|몇\s*시)\S*)?"
MARK = "◆"
HOW = "기온은 세 시간마다 예상하고 그 사이는 이어서 봅니다. 아침 최저기온은 3시부터 9시까지의 최저입니다."
ASKS = r"추[워운울웠]\S*|춥\S*|쌀쌀\S*|더[워운울웠]\S*|덥\S*|따뜻\S*|따듯\S*|기온\S*|온도\S*|몇\s*도\S*|영하\S*|날씨\S*|선선\S*|시원\S*"
OTHER = (r"전기|전력|수요(?!일)|가격|요금|발전|바람|체감|습[해하도]|미세|먼지|안개|비\s*(?:와|오|올|내)|눈\s*(?:와|오|올|내|쌓)|우산|별|맑|흐[려린릴]|구름|붐|사람|버스|지하철|집값|월세|전세|도서관|주차|충전"
         r"|작년|지난|어제|그제|평소|평년|최고|일교차|(?<![가-힣])낮(?=에|엔|은|\s|기)|보다|해돋이|일출")
FILL = (r"많이|얼마나|제일|가장|더|좀|혹시|진짜|정말|최저|까지|떨어\S*|내려\S*|올라\S*|되\S*|될\S*|돼\S*|어때\S*|어떨\S*|어떻\S*|알려\S*|줘|궁금\S*|예상\S*|예보|있\S*|인가\S*|일까\S*|이야|야|나가\S*|나갈\S*|할\s*때|때|쯤|정도|밖에?|길|하루|중에|가운데|서|에는|에서|에|은|는|이|가|의|도|엔|요|으로|로|시간")


def ready(data):
    return MORNING in getattr(data.sky, "columns", ())


def late(r):
    """하루 최저가 아침이 아니라 하루의 끝이나 처음에 나올 날이면 그때를 부르는 말. r은 하루의 줄(평균한 것)."""
    if MORNING not in r or pd.isna(r[MORNING]) or r[MORNING] - r["최저"] < LATE:
        return ""
    night = r["21시"] - max(r["18시"] - r["21시"], 0)  # 21시 뒤로도 저녁만큼 떨어진다고 보고 자정 바로 앞을 어림한다
    return "자정이 막 지났을 때" if r["0시"] < night else "밤늦게"


def note(r):
    """하루 최저기온을 말한 뒤에 붙이는 한 문장. 아침에 나올 날이면 빈 말."""
    when = late(r)
    return f" 이 최저기온은 아침이 아니라 {when} 나올 것으로 봅니다. 아침에는 {r[MORNING]:.1f}°C쯤입니다." if when else ""


def width(by, cells, ahead):
    """열에 아홉이 드는 폭(°C). cells는 답에 나온 (날, 칸)들이고 가장 넓은 것을 말한다. 2027-01-01까지의 예보에는 폭이 없어 전국의 폭(MISS)을 쓴다."""
    got = [by.at[d, f"{k}폭"] if f"{k}폭" in by else float("nan") for d, k in cells]
    return max(got) if not pd.isna(got).any() else MISS[MORNING if {k for _, k in cells} == {MORNING} else "시각"][min(ahead, 6)]


def at(by, day, h):
    """그날 h시의 기온. 세 시간마다의 값 사이는 곧은 선으로 잇는다. 21시 뒤는 이튿날 0시로 잇고, 없으면 21시 값."""
    a, day = h // 3 * 3, pd.Timestamp(day)
    v = by.at[day, f"{a}시"]
    if h == a:
        return float(v)
    after = day + pd.Timedelta(days=1)
    w = by.at[day, f"{a + 3}시"] if a < 21 else by.at[after, "0시"] if after in by.index else v
    return float(v + (w - v) * (h - a) / 3)


def clock(m):
    """「저녁 7시」 → 19. 때를 말하지 않은 1~6시는 오후로 본다."""
    h, part = NUMBER.get(m["시"]) or int(m["시"]), m["때"]
    if h > 24:
        return None
    if part in ("점심", "낮", "오후", "저녁") and h < 12 or part == "밤" and 6 <= h < 12 or not part and 0 < h < 7:
        h += 12
    return 0 if h == 24 or part in ("밤", "새벽") and h == 12 else h


def of_day(m):
    """하루의 표에서 볼 줄. 「밤 12시」는 그날이 끝나는 마지막 한 시간(23시)으로 본다."""
    h = clock(m)
    return 23 if h == 0 and m["때"] == "밤" else h


def each(t, said, part, a, b, data=None):
    """이틀에서 이레까지 날마다의 그때 기온."""
    from .talk import _ok
    key, name = (MORNING, "아침 최저기온") if part in ("아침", "출근", "새벽") else (f"{AT[part][0]}시", f"{AT[part][0]}시 기온")
    here = t[t.index.isin(said[0][1], level=1)] if said else t
    v = here[key].groupby(level=0).mean()[str(a):str(b)]
    if len(v) < 2:
        return None
    place, last, more = spots.label(*said[0]) if said else "전국", v.index[-1].date(), ""
    if key == MORNING and last < b and data is not None and data.live is not None:  # 이레 뒤부터는 아침만 따로 낸 값이 없어 하루의 최저로 잇는다
        from . import far
        d = data.live.get(far.SHEET)
        if d and d.get("날"):
            low = far.table(d, data)["최저"]
            low = (low[low.index.isin(said[0][1], level=1)] if said else low).groupby(level=0).mean()[str(last + pd.Timedelta(days=1)):str(b)]
            if len(low):
                v, more = pd.concat([v, low]), f" {low.index[0]:%Y-%m-%d}부터는 아침만 따로 예상하지 않아 하루 최저기온을 적었습니다."
    text = f"{place} {name}은 " + ", ".join(f"{d:%Y-%m-%d} {x:.1f}°C" for d, x in v.items()) + "쯤으로 예상합니다. 먼 날일수록 잘 맞지 않습니다." + more
    text += f" {b:%Y-%m-%d} 값은 아직 없습니다." if v.index[-1].date() < b and (b - v.index[-1].date()).days == 1 else " 그 뒤는 아직 예상이 없습니다." if v.index[-1].date() < b else ""
    text += "" if said else " 전국 지점 97곳을 평균한 값이라, 지역을 함께 적으면 그곳의 기온으로 답합니다."
    chart = {"꼴": "선", "제목": f"{place} {name} 예상", "단위": "°C", "x": [f"{d:%Y-%m-%d}" for d in v.index], "값": [{"이름": "예상", "점선": True, "y": [round(float(x), 1) for x in v]}]}
    return _ok(text, f"{name} 예상 {a}~{b}", ["내일 아침 몇 도야?", "내일 비 와?"], 그래프=[chart] if len(v) > 2 else [], 메모=[sky.CREDIT, HOW])


NEXT = r"(?<=부터|에서)\s*(?:내일|이튿날|다음\s*날)\s*"


def between(q, data, today):
    """「내일 3시부터 6시까지 몇 도야?」 「오늘 밤 10시부터 내일 아침 6시까지」. 그사이의 기온을 처음 · 끝과 가장 낮고 높을 때로 말한다. 답할 수 없으면 None."""
    from .talk import _ok
    over = re.search(r"오늘", q) and re.search(NEXT, q)
    asked = re.sub(NEXT, " ", q) if over else q
    got = sky._window(asked, over=bool(over))
    if not got:
        return None
    a, b, m = got
    got = sky.days(f"{asked[:m.start()]}{asked[m.end():]}", today)
    if not got or got[0] != got[1]:
        return None
    day, _, rest = got
    said, rest = spots.find(rest, spots.names(data))
    left = re.sub("|".join([ASKS, words.MOST]), " ", rest)
    if len(said) > 1 or re.sub(rf"(?<![가-힣])(?:{FILL}|밤|동안|사이)(?![가-힣])|[\s?.!,~]", "", left):
        return None
    t = data.sky[data.sky[MORNING].notna()]
    t = t[t.index.isin(said[0][1], level=1)] if said else t
    by = t.groupby(level=0).mean(numeric_only=True)
    now, after = pd.Timestamp(day), pd.Timestamp(day) + pd.Timedelta(days=1)
    if now not in by.index or b > 24 and after not in by.index:
        return None
    keep = lambda d, v: min(max(v, by.at[d, "최저"]), by.at[d, "최고"])  # noqa: E731
    temp = {h: keep(now, at(by, now, h)) if h < 24 else keep(after, at(by, after, h - 24)) if after in by.index else keep(now, at(by, now, 23)) for h in range(a, b + 1)}
    name = lambda h: f"{h}시" if h < 24 else "자정" if h == 24 else f"이튿날 {h - 24}시"  # noqa: E731
    place, low, high = spots.label(*said[0]) if said else "전국", min(temp, key=temp.get), max(temp, key=temp.get)
    gap = temp[b] - temp[a]
    text = f"{day:%Y-%m-%d} {name(a)}부터 {name(b)}까지 {place} 기온은 "
    if temp[high] - temp[low] < 1:
        text += f"{sum(temp.values()) / len(temp):.1f}°C 안팎으로 거의 그대로일 것으로 예상합니다."
    else:
        text += f"{temp[a]:.1f}°C에서 {temp[b]:.1f}°C로 " + ("내려갈 것으로 예상합니다." if gap <= -.5 else "올라갈 것으로 예상합니다." if gap >= .5 else "바뀔 것으로 예상합니다.")
        text += "".join(f" 그사이 가장 {w} 때는 {name(h)} 무렵({temp[h]:.1f}°C)입니다." for w, h in (("따뜻할" if temp[high] < 20 else "더울", high), ("추울" if temp[low] < 15 else "선선할", low)) if min(abs(temp[h] - temp[x]) for x in (a, b)) >= .3)
    if "영하" in q:
        text += " 영하로 내려갈 것으로 봅니다." if temp[low] <= -.5 else " 영하로 내려가지는 않을 것으로 봅니다." if temp[low] >= .5 else " 0°C 안팎이라 영하일 수도 있습니다."
    cells = [(now, f"{h // 3 * 3}시") if h < 24 else (after, f"{(h - 24) // 3 * 3}시") for h in temp if h < 24 or after in by.index]
    if said:
        text += f" 지난 예보로 시험했을 때 열에 아홉은 {width(by, cells, (day - t.index.get_level_values(0).min().date()).days):.1f}°C 넘게 빗나가지 않았습니다."
    else:
        text += " 전국 지점 97곳을 평균한 값이라, 지역을 함께 적으면 그곳의 기온으로 답합니다."
    if "날씨" in q and b <= 24 and sky._fine(t.loc[[now]]):
        text += f" 비나 눈이 올 확률은 {'' if said else '전국 평균 '}{sky.odds(t.loc[[now]][sky.THREE[a // 3:(b - 1) // 3 + 1]].mean().max())}입니다."
    chart = {"꼴": "선", "제목": f"{place} {day.month}월 {day.day}일 기온 예상", "단위": "°C", "x": [name(h) for h in temp], "값": [{"이름": "예상", "점선": True, "y": [round(v, 1) for v in temp.values()]}]}
    return _ok(text, f"{name(a)}~{name(b)} 기온 예상 {day:%Y-%m-%d}", ["내일 비 와?", "내일 저녁 부산 몇 도야?"], 그래프=[chart], 메모=[sky.CREDIT, HOW])


def reply(q, data, today):
    """하루 안의 때를 말한 앞날(오늘부터)의 기온. 그런 질문이 아니거나 시각마다의 값이 없으면 None."""
    from .talk import _ok
    if not ready(data) or not re.search(ASKS, q) or re.search(OTHER, re.sub(OCLOCK, " ", q)):  # 「낮 2시」의 낮은 시각이다
        return None
    q = re.sub(r"(?:오늘\s*밤\s*|밤\s*)?(?<![가-힣])자정(?!\S*\s*(?:부터|까지|뒤|넘))", "밤 12시", q)
    if r := between(q, data, today):
        return r
    said_at = re.search(OCLOCK, q)
    got = sky.days(f"{q[:said_at.start()]}{MARK}{q[said_at.end():]}" if said_at else q, today)  # 시각의 숫자를 날짜로 읽지 않게 가려 둔다
    if not got:
        return None
    day, end, rest = got
    rest = rest.replace(MARK, f" {said_at[0]} ") if said_at else rest
    said, rest = spots.find(rest, spots.names(data))
    hour = re.search(OCLOCK, rest)
    which = not hour and re.search(WHICH, rest) and re.search(rf"{words.MOST}|최저", rest) and re.search(r"추|춥|쌀쌀|최저|더[워운울]|덥|따뜻|따듯", rest)
    part = None if hour or which else next((k for k in ("출근", "퇴근", "새벽", "아침", "오전", "점심", "오후", "저녁", "밤") if re.search(PART[k], rest)), None)
    if not (hour or which or part):
        return None
    where = re.search(spots.WHERE, rest) and re.search(rf"{words.MOST}|{spots.HOT}|{spots.COLD}", rest) or len(said) > 1
    left = re.sub("|".join([OCLOCK if hour else WHICH if which else PART[part], ASKS, *([spots.WHERE, r"어느\s*게"] if where else []), words.MOST]), " ", rest)
    if re.sub(rf"(?<![가-힣])(?:{FILL})(?![가-힣])|[\s?.!,~]", "", left):
        return None
    if hour and hour["때"] == "밤" and (clock(hour) or 0) < 6 and end == day:  # 「오늘 밤 12시」 「오늘 밤 1시」는 이튿날의 0시와 1시다
        day = end = day + pd.Timedelta(days=1)
    t = data.sky[data.sky[MORNING].notna()]
    days = t.index.get_level_values(0)
    if pd.Timestamp(day) not in days:
        from . import far
        return far.reply(q, data, today) if pd.Timestamp(day) > days.max() else None
    if end != day:  # 「이번 주말 아침 추워?」는 날마다의 값을 늘어놓는다
        return each(t, said, part, day, end, data) if part and part != "밤" and not where else None
    now, ahead = pd.Timestamp(day), (day - days.min().date()).days
    h = clock(hour) if hour else None
    if hour and h is None:
        return None
    more = {"메모": [sky.CREDIT, HOW]}
    if where:
        if which or part == "밤":
            return None
        col, name = (MORNING, "아침 최저") if part in ("아침", "출근") else (f"{AT[part][0]}시",) * 2 if part else (f"{h}시",) * 2
        wide = t[col].unstack() if col in t else pd.DataFrame({s: at(x.droplevel(1), day, h) for s, x in t.groupby(level=1)}, index=[now])
        r = spots.compare_ahead(q, wide.loc[[now]], said, today, name)
        return r | {"답": r["답"].replace("시기온", "시 기온").replace("곳의 하루 아침", "곳의 아침")} | ({"그래프": [g | {"제목": g["제목"].replace("시기온", "시 기온")} for g in r["그래프"]]} if r.get("그래프") else {})
    here = t[t.index.isin(said[0][1], level=1)] if said else t
    if here.empty:
        return None
    by, place, when = here.groupby(level=0).mean(numeric_only=True), spots.label(*said[0]) if said else "전국", f"{day:%Y-%m-%d}"
    r, past = by.loc[now], now - pd.Timedelta(days=1)
    sure = lambda *cells: f" 지난 예보로 시험했을 때 열에 아홉은 {width(by, cells, ahead):.1f}°C 넘게 빗나가지 않았습니다." if said else ""  # noqa: E731
    than = lambda key, name: "" if past not in by.index else (lambda gap: f" {past:%Y-%m-%d} {name}({by.at[past, key]:.1f}°C)" + ("과 비슷합니다." if abs(gap) < .5 else f"보다 {abs(gap):.1f}°C {'높습니다' if gap > 0 else '낮습니다'}."))(r[key] - by.at[past, key])  # noqa: E731
    if which:
        hot = re.search(r"더[워운울]|덥|따뜻|따듯", rest)
        k = r[CLOCK].astype(float).idxmax() if hot else MORNING if not late(r) else ""
        if hot:
            text = f"{when} {place}에서 가장 {'더울' if r['최고'] >= 20 else '따뜻할'} 때는 {k} 무렵입니다. 최고기온은 {r['최고']:.1f}°C쯤으로 예상합니다."
        elif k:
            k = r[["3시", "6시", "9시"]].astype(float).idxmin()
            text = f"{when} {place}에서 가장 {'추울' if r['최저'] < 15 else '선선할'} 때는 아침 {k} 무렵입니다. 최저기온은 {r['최저']:.1f}°C쯤으로 예상합니다."
        else:
            text = f"{when} {place}에서 가장 추울 때는 아침이 아니라 {late(r).replace('밤늦게', '밤늦은 때')}입니다. 최저기온은 {r['최저']:.1f}°C쯤으로 예상합니다. 아침에는 {r[MORNING]:.1f}°C쯤입니다."
        text += sure((now, k if hot else MORNING))
    elif part == "아침":
        text = f"{when} {place} 아침 최저기온은 {r[MORNING]:.1f}°C쯤으로 예상합니다. 9시에는 {r['9시']:.1f}°C쯤입니다." + than(MORNING, "아침")
        text += f" 하루 가운데 가장 추울 때는 {late(r).replace('밤늦게', '밤늦은 때')}이고, 그때는 {r['최저']:.1f}°C까지 내려갈 것으로 봅니다." if late(r) else ""
        text += sure((now, MORNING))
    elif part == "밤":
        after = now + pd.Timedelta(days=1)
        if after not in by.index:
            return None
        n = by.loc[after]
        low = min(float(r["21시"]), float(n["0시"]), float(n[MORNING]))
        text = f"{when} 밤 {place} 기온은 21시 {r['21시']:.1f}°C, 자정 {n['0시']:.1f}°C쯤으로 예상합니다."
        text += f" 이튿날 아침까지 가장 낮게는 {low:.1f}°C까지 내려갈 것으로 봅니다." if low < min(r["21시"], n["0시"]) - .2 else " 이튿날 아침까지 이보다 더 내려가지는 않을 것으로 봅니다."
        text += sure((now, "21시"), (after, "0시"), (after, MORNING))
    else:
        hs = AT[part] if part else (h,)
        name = {"출근": "등교 시간 " if re.search("등[교굣]", q) else "출근 시간 ", "퇴근": "하교 시간 " if re.search("하[교굣]", q) else "퇴근 시간 ", "점심": "점심시간 "}.get(part, f"{part} " if part else "")
        if part:
            text = f"{when} {place} {name}기온은 " + ", ".join(f"{x}시 {at(by, now, x):.1f}°C" for x in hs) + "쯤으로 예상합니다." + than(f"{hs[0]}시", f"{hs[0]}시")
        else:
            text = f"{when} {h}시 {place} 기온은 {min(max(at(by, now, h), r['최저']), r['최고']):.1f}°C쯤으로 예상합니다. 이날 최저기온은 {r['최저']:.1f}°C, 최고기온은 {r['최고']:.1f}°C쯤입니다."
        text += sure(*((now, f"{x // 3 * 3}시") for x in hs))
    if "영하" in q and not which:
        low = min(r[MORNING], r["9시"]) if part == "아침" else min(float(r["21시"]), float(n["0시"]), float(n[MORNING])) if part == "밤" else min(at(by, now, x) for x in hs)
        then = {"출근": "등교 시간" if re.search("등[교굣]", q) else "출근 시간", "퇴근": "하교 시간" if re.search("하[교굣]", q) else "퇴근 시간", "점심": "점심시간"}.get(part, part or f"{h}시")
        who = place if said else "전국 평균"
        text = f"{when} {then}에 {who}{'은' if (ord(who[-1]) - 0xAC00) % 28 else '는'} " + ("영하일 것으로 예상합니다. " if low <= -.5 else "영하로 내려가지 않을 것으로 예상합니다. " if low >= .5 else "0°C 안팎이라 영하일 수도 있습니다. ") + text.removeprefix(f"{when} ")
    if "날씨" in q and part != "밤" and not which:
        slot = {"새벽": "새벽", "출근": "오전", "아침": "오전", "오전": "오전", "점심": "오후", "오후": "오후", "저녁": "밤", "퇴근": "밤"}[part] if part else sky.PARTS[h // 6]
        text += f" 비나 눈이 올 확률은 {sky.odds(r[slot])}입니다." if said else f" 비나 눈이 올 확률은 전국 평균 {sky.odds(r[slot])}입니다."
    text += "" if said else " 전국 지점 97곳을 평균한 값이라, 지역을 함께 적으면 그곳의 기온으로 답합니다."
    after = now + pd.Timedelta(days=1)
    ys = [float(r[k]) for k in CLOCK] + ([float(by.at[after, "0시"])] if after in by.index else [])
    chart = {"꼴": "선", "제목": f"{place} {day.month}월 {day.day}일 기온 예상", "단위": "°C", "x": [f"{3 * i}시" for i in range(len(ys))], "값": [{"이름": "예상", "점선": True, "y": [round(v, 1) for v in ys]}]}
    front = "오늘 잰 기온은 내일 들어와 예상한 값으로 답합니다. " if day == today and (part in ("새벽", "출근", "아침", "오전") or re.search(r"[웠었였했졌왔갔됐]", q)) else ""
    return _ok(front + text, f"{part or (f'{h}시' if hour else '가장 추운 때')} 기온 예상 {when}", ["내일 비 와?", "내일 저녁 부산 몇 도야?"], 그래프=[chart], **more)
