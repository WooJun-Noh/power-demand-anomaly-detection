"""「해마다 평균기온」 「여름이 점점 더워져?」 「서울 연도별 강수량」 — 해를 나란히 놓은 날씨.

전국은 97개 지점의 평균(data.weather), 곳을 말하면 그 지점의 하루 값(spots.during)으로 센다. 하루라도 많이 빠진 해는 넣지 않는다(FULL).
가장 덥거나 추웠던 날, 눈 · 바람 · 습도는 talk.py · old_air.py가 답한다. 전에는 해마다를 물어도 어제나 오늘의 날씨로 답했다(2026-12-30).
"""

import re
from calendar import monthrange
from datetime import date

from . import spots
from .planner import YEARLY
from .words import MOST

FULL = .95  # 이만큼의 날이 있어야 그 해로 친다. 두 달이 빠진 해의 평균은 그 해의 기온이 아니다
EACH = rf"{YEARLY}|매\s*해(?![가-힣])|년도\s*별|점점|갈수록|(?:최근|지난|요\s*)?\s*(?:몇|\d+|[두세네])\s*(?:년|해)\s*(?:간|동안|치|사이)|추이|추세"
WARM = r"기온|온도|더[워운웠울]\S*|덥\S*|추[워운웠울]\S*|춥\S*|따뜻\S*|따듯\S*|날씨|온난화\S*"
WET = r"강수\S*|강우\S*|(?<![가-힣])비(?:가|는|도)?\s*(?:(?:많이|얼마나|자주|더|며칠(?:이나)?)\s*)*(?:오|온|왔|올|와|내[리린렸]|양)\S*"
SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11), "겨울": (12, 2)}
SMALL = (r"평균|하루|전국|우리나라|한국|연간|한\s*해|일\s*년|변화\S*|변[했하]\S*|어때\S*|어떻게\S*|어떤지|얼마\S*|알려\S*|보여\S*|비교\S*|궁금\S*|정말|진짜|날(?:수|씨)?\S*|일수|며칠\S*|양\S*"
         r"|있[어나는]\S*|되[고나]\S*|[돼됐]\S*|지고|지나|지는\S*|높아\S*|올라\S*|오르\S*|늘[어었고]\S*|줄[어었고]\S*|많[아이]\S*|적[어었]\S*|더|좀|요즘|정도|계절|때|철|월|별|의|은|는|이|가|을|를|에|도|로|랑|과|와|중")


def span(y, first, last):
    """그 해의 첫 달부터 끝 달까지. 겨울은 이듬해 2월까지다."""
    end = y + (last < first)
    return date(y, first, 1), date(end, last, monthrange(end, last)[1])


def reply(question, data, today):
    """해를 나란히 놓은 기온이나 비. 그런 질문이 아니거나 견줄 해가 둘이 안 되면 None."""
    if not re.search(EACH, question) or re.search(MOST, question) or not len(data.weather):
        return None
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
    few = {2: "두", 3: "세", 4: "네"}.get(len(rows), str(len(rows)))
    if len(rows) < 10:
        text += f" {few} 해의 기록뿐이라, 해가 갈수록 {'비가 늘거나 주는지는' if wet else '더워지거나 추워지는지는'} 이것만으로 알 수 없습니다."
    return {"됨": True, "답": text, "읽은 뜻": f"해마다 {name} {when}{'비와 눈' if wet else '평균기온'}", "메모": ["출처: 기상청 종관기상관측(ASOS)" + ("" if said else ", 전국 97개 지점 평균") + (". 눈은 녹인 물의 양으로 재어 함께 더합니다" if wet else "")],
            "줄": [], "그래프": [{"꼴": "막대", "제목": f"해마다 {when}{'비와 눈의 양' if wet else '평균기온'}", "단위": "mm" if wet else "°C", "x": [r[0] for r in rows], "값": [{"이름": name, "y": [round(float(r[1]), 1) for r in rows]}]}],
            "예시": ["올해 비 가장 많이 온 날은?" if wet else "올해 가장 더웠던 날은?", f"{'서울 ' if not said else ''}해마다 {'평균기온' if wet else '강수량'}"]}
