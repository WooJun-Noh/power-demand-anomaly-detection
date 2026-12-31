"""「해마다 평균기온」 「여름이 점점 더워져?」 「서울 연도별 강수량」 — 해를 나란히 놓은 날씨.

전국은 97개 지점의 평균(data.weather), 곳을 말하면 그 지점의 하루 값(spots.during)으로 센다. 하루라도 많이 빠진 해는 넣지 않는다(FULL).
가장 덥거나 추웠던 날, 눈 · 바람 · 습도는 talk.py · old_air.py가 답한다. 전에는 해마다를 물어도 어제나 오늘의 날씨로 답했다(2026-12-30).
"""

import re
from calendar import monthrange
from datetime import date, timedelta

from . import spots
from .planner import YEARLY
from .words import MOST

FULL = .95  # 이만큼의 날이 있어야 그 해로 친다. 두 달이 빠진 해의 평균은 그 해의 기온이 아니다
EACH = rf"{YEARLY}|매\s*해(?![가-힣])|년도\s*별|점점|갈수록|(?:최근|지난|요\s*)?\s*(?:몇|\d+|[두세네])\s*(?:년|해)\s*(?:간|동안|치|사이)|추이|추세"
WARM = r"기온|온도|더[워운웠울]\S*|덥\S*|추[워운웠울]\S*|춥\S*|따뜻\S*|따듯\S*|날씨|온난화\S*"
WET = r"강수\S*|강우\S*|(?<![가-힣])비(?:가|는|도)?\s*(?:(?:많이|얼마나|자주|더|며칠(?:이나)?)\s*)*(?:오|온|왔|올|와|내[리린렸]|양)\S*"
COUNT = {2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열"}
SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 2)}
SMALL = (r"평균|하루|전국|우리나라|한국|연간|한\s*해|일\s*년|변화\S*|변[했하]\S*|어때\S*|어떻게\S*|어떤지|얼마\S*|알려\S*|보여\S*|비교\S*|궁금\S*|정말|진짜|날(?:수|씨)?\S*|일수|며칠\S*|양\S*"
         r"|있[어나는]\S*|되[고나]\S*|[돼됐]\S*|지고|지나|지는\S*|높아\S*|올라\S*|오르\S*|늘[어었고]\S*|줄[어었고]\S*|많[아이]\S*|적[어었]\S*|더|좀|요즘|정도|계절|때|철|월|별|의|은|는|이|가|을|를|에|도|로|랑|과|와|중")


def span(y, first, last):
    """그 해의 첫 달부터 끝 달까지. 겨울은 이듬해 2월까지다."""
    end = y + (last < first)
    return date(y, first, 1), date(end, last, monthrange(end, last)[1])


def peak(question, data, today):
    """「해마다 가장 더웠던 날」. 해마다 하루씩 고른다. 전에는 해마다라는 말을 놓치고 어제 날씨로 답했다."""
    said, rest = spots.find(question, spots.names(data))
    rest = re.sub(MOST, " ", rest)
    wet, cold = re.search(WET, rest), re.search(r"추[워운웠울]|춥|낮", rest)
    if len(said) > 1 or not (wet or re.search(WARM, rest)) or not re.search(r"날|언제|며칠|기온|온도", rest) or re.search(r"곳|지역|도시|어디|눈|달(?![가-힣])", rest):
        return None
    left = re.sub(rf"{EACH}|{WET}|{WARM}|{MOST}|많이|높\S*|낮\S*|언제\S*", " ", rest)
    if re.sub(rf"(?<![가-힣])(?:{SMALL}|최고|최저|이었\S*|였\S*|인지)(?![가-힣])|[\s?.!,~]", "", left):
        return None
    if said:
        begin = min(data.spot_years or [data.spots.index.get_level_values(0).min().year]) if len(data.spots) else today.year
        d = spots.during(data, date(begin, 1, 1), today)
        d = d[d.index.get_level_values(1).isin(said[0][1])]
        day = d[[c for c in ("기온", "최저", "최고", "강수") if c in d]].groupby(level=0).mean()
    else:
        day = data.weather
    col = "강수" if wet else "최고" if re.search("최고", rest) else "최저" if re.search("최저", rest) else "기온"
    if col not in day or not day[col].notna().any():
        return None
    v, rows = day[col].dropna(), []
    for y in range(v.index.min().year, today.year + 1):
        got = v[v.index.year == y]  # 1월 1일 새벽에는 올해 값이 아직 없다
        if len(got) >= FULL * ((min(today, date(y, 12, 31)) - date(y, 1, 1)).days + 1):
            t = got.idxmin() if cold and not wet else got.idxmax()
            rows.append((y, t, float(got[t])))
    if len(rows) < 2:
        return None
    unit, name = "mm" if wet else "°C", said[0][0] if said else "전국"
    what = "비나 눈이 가장 많이 온 날" if wet else "가장 추웠던 날" if cold else "가장 더웠던 날"
    kind = "비와 눈의 양" if wet else "평균기온" if col == "기온" else col + "기온"
    text = f"해마다 {name}에서 {what}은 " + ", ".join(f"{y}년 {t.month}월 {t.day}일({x:.1f}{unit})" for y, t, x in rows) + "입니다."
    text += f" 하루 {kind}으로 골랐습니다." + ("" if said else " 전국 97개 지점의 평균입니다.")
    if not re.search(rf"{YEARLY}|매\s*해(?![가-힣])|년도\s*별", question):  # 「최근 3년 동안 가장 더웠던 날」은 하루를 물은 것
        m = re.search(r"(\d+|몇|[두세네])\s*(?:년|해)", question)
        n = {"두": 2, "세": 3, "네": 4, "몇": len(rows)}.get(m[1]) or int(m[1]) if m else len(rows)
        if n < 2:
            return None
        rows = rows[-n:]
        y, t, x = (min if cold and not wet else max)(rows, key=lambda r: r[2])
        few = f"{rows[0][0]}년부터 {rows[-1][0]}년까지 "
        text = f"{few}{name}에서 {what}은 {y}년 {t.month}월 {t.day}일({x:.1f}{unit})입니다. " + "해마다 보면 " + ", ".join(f"{y}년 {t.month}월 {t.day}일({x:.1f}{unit})" for y, t, x in rows) + "입니다. " + text.split("입니다. ", 1)[1]
        if n > len(rows):
            text += f" 날씨 자료는 {rows[0][0]}년부터 있습니다."
    if rows[-1][0] == today.year and today < date(today.year, 12, 31):
        text += f" {today.year}년은 {v.index.max().month}월 {v.index.max().day}일까지입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"해마다 {name} {what}", "메모": ["출처: 기상청 종관기상관측(ASOS)"], "줄": [],
            "그래프": [{"꼴": "막대", "제목": f"해마다 {what}의 {kind}", "단위": unit, "x": [f"{y}년" for y, *_ in rows], "값": [{"이름": name, "y": [round(x, 1) for *_, x in rows]}]}],
            "예시": ["해마다 평균기온", f"올해 {'가장 추웠던' if not cold else '가장 더웠던'} 날은?"]}


def month(question, data, today):
    """「올해 가장 더웠던 달은?」 「서울에서 몇 월에 제일 추웠어」. 달마다의 평균기온을 견준다. 전에는 가장 더웠던 하루나 어제 날씨로 답했다."""
    said, rest = spots.find(question, spots.names(data))
    asked = r"(?:몇|무슨|어느)\s*[월달]\S*|(?<![가-힣])달(?:은|이|에|을)?(?=\s|[?.!]|$)"
    if len(said) > 1 or not re.search(asked, rest) or not re.search(MOST, rest) or not re.search(r"더[워운웠울]|덥|추[워운웠울]|춥|따뜻|따듯|기온", rest) or re.search(rf"{EACH}|{WET}|이번\s*달|지난\s*달|보통|평균적|원래|\d\s*[월일]", rest):
        return None
    years = re.findall(r"(20\d\d)\s*년|(올해|금년)|(작년|지난해)", rest)
    left = re.sub(rf"20\d\d\s*년(?:에|도)?|(?:올해|금년|작년|지난해)(?:에|는)?|{asked}|{WARM}|{MOST}|높\S*|낮\S*|언제\S*|에서", " ", rest)
    if len(years) > 1 or re.sub(rf"(?<![가-힣])(?:{SMALL})(?![가-힣])|[\s?.!,~]", "", left):
        return None
    y = (int(years[0][0]) if years[0][0] else today.year - bool(years[0][2])) if years else today.year if today.month == 12 else None
    a, b = (date(y, 1, 1), min(date(y, 12, 31), today)) if y else (date(today.year - 1, today.month, 1), date(today.year, today.month, 1) - timedelta(days=1))
    if said:
        d = spots.during(data, a, b)
        v = d[d.index.get_level_values(1).isin(said[0][1])]["기온"].groupby(level=0).mean() if len(d) else data.weather["기온"][:0]
    else:
        v = data.weather["기온"]
    v = v[str(a):str(b)].dropna()
    by = v.groupby(v.index.to_period("M")).agg(["mean", "count"])
    by = by[by["count"] >= .8 * by.index.days_in_month]["mean"]
    if len(by) < 2:
        return None
    cold = bool(re.search(r"추[워운웠울]|춥|낮", rest))
    order = by.sort_values(ascending=cold)
    say = lambda m: f"{m.month}월" if y else f"{m.year}년 {m.month}월"  # noqa: E731
    span_ = f"{y}년에" if y else f"최근 1년({a.year}년 {a.month}월부터 {b.year}년 {b.month}월까지)에"
    name = said[0][0] if said else "전국"
    text = f"{span_} {name}에서 가장 {'추웠던' if cold else '더웠던'} 달은 {say(order.index[0])}입니다. 평균기온이 {order.iloc[0]:.1f}°C였습니다. 그다음은 {', '.join(f'{say(m)}({x:.1f}°C)' for m, x in order.iloc[1:3].items())}입니다."
    text += "" if len(by) == 12 else f" 자료가 찬 {len(by)}달만 비교했습니다."
    text += "" if said else " 전국 97개 지점의 평균입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{span_[:-1]} {name} 달마다 평균기온", "메모": ["출처: 기상청 종관기상관측(ASOS)"], "줄": [],
            "그래프": [{"꼴": "막대", "제목": f"{name} 달마다 평균기온", "단위": "°C", "x": [say(m) for m in by.index], "값": [{"이름": name, "y": [round(float(x), 1) for x in by]}]}],
            "예시": ["해마다 평균기온", "올해 비가 가장 많이 온 달은?"]}


def reply(question, data, today):
    """해를 나란히 놓은 기온이나 비. 그런 질문이 아니거나 견줄 해가 둘이 안 되면 None."""
    if not len(data.weather):
        return None
    if r := month(question, data, today):
        return r
    if not re.search(EACH, question):
        return None
    if re.search(MOST, question):
        return peak(question, data, today) if not re.search(r"점점|갈수록|추이|추세", question) else None
    said, rest = spots.find(question, spots.names(data))
    wet = re.search(WET, rest)
    if not (wet or re.search(WARM, rest)) or len(said) > 1:
        return None
    left = re.sub(rf"{EACH}|{WET}|{WARM}", " ", rest)
    season = re.search(r"(봄|여름|가을|겨울)(?:철|에|이|은|엔|의)?(?=\s|$|[?.!])|(?<!\d)(1[0-2]|[1-9])\s*월(?:달)?\S*", left)
    if season:
        left = left.replace(season[0], " ", 1)
    if re.sub(rf"(?<![가-힣])(?:{SMALL})(?![가-힣])|[\s?.!,~]", "", left):  # 전기나 습도처럼 다른 것을 함께 물었다
        return None
    first, last = (1, 12) if not season else SEASON[season[1]] if season[1] else (int(season[2]),) * 2
    if said:
        name, at = said[0]
        begin = min(data.spot_years or [data.spots.index.get_level_values(0).min().year]) if len(data.spots) else today.year
        d = spots.during(data, date(begin, 1, 1), today)
        d = d[d.index.get_level_values(1).isin(at)]
        if d.empty:
            return None
        day = d[["기온", "강수"]].groupby(level=0).mean()
        rainy = d["강수"].groupby(level=0).max() > 0
    else:
        name, day = "전국", data.weather
        if "강수" not in day:
            day = day.assign(강수=float("nan"), 비온곳=float("nan"), 곳=float("nan"))
        rainy = day["비온곳"] >= day["곳"] / 2
    col = "강수" if wet else "기온"
    day = day[day[col].notna()]
    rows = []
    for y in range(day.index.min().year - 1, today.year + 1) if len(day) else []:
        a, b = span(y, first, last)
        got = day[str(a):str(b)]
        if len(got) >= FULL * ((b - a).days + 1):
            rows.append((f"{y}년" if a.year == b.year else f"{y}~{b.year}년", got[col].sum() if wet else got[col].mean(), int(rainy.reindex(got.index).sum()), got.index[-1].date(), b))
    lack = ""
    if m := re.search(r"(?:최근|지난|요)\s*(\d+|[두세네])\s*(?:년|해)", question):  # 「최근 3년간 기온」
        n = {"두": 2, "세": 3, "네": 4}.get(m[1]) or int(m[1])
        lack = f" 날씨 자료는 {rows[0][0]}부터 있습니다." if n > len(rows) > 0 else ""
        rows = rows[-n:]
    if len(rows) < 2:
        return None
    say = lambda v: f"{v:,.0f}mm" if wet else f"{v:.1f}°C"  # noqa: E731
    when = f"{season[1]}({'12~2' if first > last else f'{first}~{last}'}월) " if season and season[1] else f"{first}월 " if season else ""
    text = f"{when}{name}{'에 온 비와 눈은' if wet else ' 평균기온은'} " + ", ".join(f"{r[0]} {say(r[1])}" for r in rows) + "입니다."
    if wet:
        text += f" {'비나 눈이 온 날' if said else '지점의 절반이 넘는 곳에 비나 눈이 온 날'}은 " + ", ".join(f"{r[0]} {r[2]}일" for r in rows) + "입니다."
    _, v, _, end, full = rows[-1]
    if end < full:
        text += f" {rows[-1][0]}은 {end.month}월 {end.day}일까지의 값입니다."
    elif any(span(y, first, last)[0] <= today <= span(y, first, last)[1] for y in (today.year - 1, today.year)):
        text += f" 아직 끝나지 않은 {'올겨울은' if first > last else '올해는'} 넣지 않았습니다."
    few = COUNT.get(len(rows), f"{len(rows)}")
    done = rows[:-1] if end < full else rows  # 덜 지난 해는 앞뒤를 견줄 때 뺀다
    if len(done) >= 6:
        half = len(done) // 2
        old, new = (round(sum(r[1] for r in x) / half, 0 if wet else 1) for x in (done[:half], done[-half:]))
        gap = new - old
        much = abs(gap) >= (.05 * old if wet else .3)
        text += (f" 앞의 {COUNT[half]} 해({done[0][0]}부터 {done[half - 1][0]}까지)는 평균 {say(old)}, 최근 {COUNT[half]} 해({done[-half][0]}부터 {done[-1][0]}까지)는 {say(new)}로 "
                 + (f"{say(abs(gap))} {('많아' if wet else '높아') if gap > 0 else ('적어' if wet else '낮아')}졌습니다." if much else "거의 같습니다."))
        text += f" 다만 {few} 해는 짧아, {'비가 늘거나 주는 흐름인지는' if wet else '이대로 계속 더워지거나 추워질지는'} 알 수 없습니다." if len(rows) < 20 else ""
    elif len(rows) < 10:
        text += f" {few} 해의 기록뿐이라, 해가 갈수록 {'비가 늘거나 주는지는' if wet else '더워지거나 추워지는지는'} 이것만으로 알 수 없습니다."
    text += lack
    return {"됨": True, "답": text, "읽은 뜻": f"해마다 {name} {when}{'비와 눈' if wet else '평균기온'}", "메모": ["출처: 기상청 종관기상관측(ASOS)" + ("" if said else ", 전국 97개 지점 평균") + (". 눈은 녹인 물의 양으로 재어 함께 더합니다" if wet else "")],
            "줄": [], "그래프": [{"꼴": "막대", "제목": f"해마다 {when}{'비와 눈의 양' if wet else '평균기온'}", "단위": "mm" if wet else "°C", "x": [r[0] for r in rows], "값": [{"이름": name, "y": [round(float(r[1]), 1) for r in rows]}]}],
            "예시": ["올해 비 가장 많이 온 날은?" if wet else "올해 가장 더웠던 날은?", f"{'서울 ' if not said else ''}해마다 {'평균기온' if wet else '강수량'}"]}
