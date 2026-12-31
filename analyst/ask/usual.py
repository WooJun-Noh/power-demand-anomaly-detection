"""「오늘 평년보다 추워?」 「이번 겨울 예년보다 추워?」 「1월 서울 보통 몇 도야?」 — 그맘때 값과 견주는 답.

그맘때 값은 지난 해들의 관측에 맞춘 곡선(usual.csv, part4_forecast/usual_days.py)이다. 기상청 평년값(서른 해의 평균)이 아니므로 어느 해들의 평균인지 꼭 말한다.
지난 날은 관측으로, 오늘부터는 예상(data.sky · 먼 날은 far.py)으로 견준다.
"""

import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import far, sky, spots, words

FILE = Path(__file__).with_name("usual.csv")
KEYS = ("평균", "최저", "최고", "비", "강수")
WAVES = {"강수": 6}
USUAL = r"평년(?:값|치)?|예년|평소|이맘때|그맘때|이때쯤"
TYPICAL = r"보통|평균적|대개"
WARM = far.WARM + r"|추위\S*|더위\S*|몇\s*도"
WET = r"(?<![가-힣])비(?:가|는|도)?(?=\s|[오온올왔내많적])|강수량?|강우량?"
OTHER = r"전기|전력|수요|사용|소비|피크|부하|가격|SMP|smp|발전|태양광|바람|풍속|습도|습[하해]|체감|먼지|안개|맑|흐[린릴려림]|구름|일조|햇[빛볕]|요금|관계|영향|일교차|(?<![가-힣])눈(?=\s|이|은|도|[오온올왔])|붐비|사람|아침|새벽|오전|오후|저녁|(?<![가-힣])밤"
AHEAD = r"오늘|지금|내일|모레|글피|다음|앞으로|이번\s*주말|뒤에?(?=\s)|(?<=\d)일\s*(?:뒤|후)"
CREDIT = "출처: 기상청 종관기상관측(ASOS)"
ASKS = ["이번 달 평년보다 추워?", "다음 주 평년보다 추워?", "1월 서울 보통 몇 도야?"]


def curve(days, waves):
    w = 2 * np.pi * np.asarray(days.dayofyear) / 365.25
    return np.stack([np.ones(len(days)), *(f(k * w) for k in range(1, waves + 1) for f in (np.sin, np.cos))], axis=1)


@lru_cache(1)
def fitted():
    t = pd.read_csv(FILE)
    return t.set_index(["값", "지점"]).filter(regex=r"^c\d"), int(t["첫해"].iloc[0]), int(t["끝해"].iloc[0])


def values(key, days, stations=None):
    """날짜 × 지점의 그맘때 값."""
    w = fitted()[0].loc[key]
    w = w[w.index.isin(stations)] if stations is not None else w
    out = curve(pd.DatetimeIndex(days), WAVES.get(key, 3)) @ w.to_numpy()[:, :2 * WAVES.get(key, 3) + 1].T
    return pd.DataFrame(np.clip(out, 0, 1 if key == "비" else None) if key in ("비", "강수") else out, days, w.index)


def _span(a, b):
    """1월 1일~1월 7일. 해가 다르거나 올해가 아니면 해도."""
    say = lambda d: f"{d.year}년 {d.month}월 {d.day}일"  # noqa: E731
    return say(a) if a == b else f"{say(a)}~{say(b)}" if a.year != b.year else f"{say(a)}~{b.month}월 {b.day}일"


def _ahead(q, data, today):
    """앞날을 물었으면 (첫날, 마지막 날, 날짜 × 지점의 평균 · 최저 · 최고 표, 뺀 질문)."""
    got = sky.days(q, today) if re.search(AHEAD, q) and len(data.sky) else None
    if not got or got[1] < today:
        return None
    a, b, rest = max(got[0], today), got[1], got[2]
    near = data.sky[["최저", "최고"]].copy()
    near["평균"] = data.spots_ahead.stack().reindex(near.index) if len(data.spots_ahead) else np.nan
    near["평균"] = near["평균"].fillna(near[["최저", "최고"]].mean(axis=1))
    if b > near.index.get_level_values(0).max().date() and (d := data.live.get(far.SHEET)) and d.get("날"):
        near = far.table(d, data)
    at = near.index.get_level_values(0)
    return a, b, near[(at >= pd.Timestamp(a)) & (at <= pd.Timestamp(b))], rest


def _seen(q, data, today):
    """지난 때를 물었으면 _ahead와 같은 꼴. 때를 말하지 않았으면 None."""
    from .planner import _periods, winters
    days = data.spots.index.get_level_values(0)
    last = days.max().date()
    if re.search(r"요즘|요새|최근", q):
        a, b = last - timedelta(days=6), last
        q = re.sub(r"요즘|요새|최근", " ", q)
    else:
        first = min(data.spot_years) if data.spot_years else days.min().year
        flat = pd.Series(0., pd.date_range(f"{first}-01-01", last))
        q = words.plain(q, today, flat, flat)
        try:
            ps = winters(_periods(q, today, last), flat, today)
        except ValueError:
            return None
        if len(ps) != 1:
            return None
        a, b = ps[0]
    if a > last:
        return a, b, data.spots[:0], q
    b = min(b, last)
    t = spots.during(data, a, b)
    at = t.index.get_level_values(0)
    return a, b, t[(at >= pd.Timestamp(a)) & (at <= pd.Timestamp(b))].rename(columns={"기온": "평균"}), q


def _left(rest):
    """때 · 곳 · 날씨 말을 뺀 나머지에 모르는 말이 있나."""
    from .planner import SCAN, cannot
    bare = re.sub("|".join([USUAL, TYPICAL, WARM, WET, far.TURN, r"열흘|보름|일주일|며칠\S*|몇\s*일\S*|날(?:이|은)?(?=\s)|됐\S*|있었\S*|겨울\S*|여름\S*|봄\S*|가을\S*|올해\S*|작년\S*|지난해\S*|이번|지난|다음|올|달|주말|주|오늘|지금|어제|그제|내일|모레|글피|앞으로|뒤|후", r"언제\S*|무렵|제일|가장", r"(?:때|에는|보다|비해\S*|대비|하고|이랑|랑|비교\S*|더|덜|많이|적게|좀|평균|얼마나|거야|건가\S*|편이\S*|이야|[이가은는의도])(?=\s|[?.!]|$)", r"[왔내오온올많적]\S*", far.FILL]), " ", SCAN.sub(" ", rest))
    return bool(re.search(r"[가-힣]{2}", bare) and cannot(bare))


def reply(question, data, today):
    q = words.spell(question)
    wet, warm = re.search(WET, q), re.search(WARM, q)
    than = bool(re.search(rf"(?:{USUAL})\s*(?:때|에|의)?\s*(?:보다|에?\s*비해|대비|이랑|하고|와|과)", q))
    typical = not than and bool(re.search(USUAL, q) or re.search(TYPICAL, q) and re.search(r"몇\s*도|기온|추[워운]|더[워운]|비\S*\s*(?:보통\s*)?얼마나", q))
    if not than and re.search(r"(?:작년|지난해|재작년|년\s*전?|전)\s*(?:이맘때|그맘때|이때쯤)", q):  # 지난 어느 해의 그때를 묻는다
        return None
    if data.live is None or not (than or typical) or not (wet or warm or re.search(r"평년(?:값|치)", q)) or re.search(OTHER, q) or not len(data.spots) or not FILE.exists():
        return None
    names = spots.names(data)
    said, rest = spots.find(q, names)
    if len(said) > 1 or re.search(rf"{spots.WHERE}|어느\s*게", rest):
        return None
    name, stations = said[0] if said else ("전국", None)
    rest = re.sub(rf"(?:{USUAL})\s*(?:때|에|의)?\s*(?:보다|에?\s*비해서?|대비|이랑|하고|와|과)?", " ", rest)  # 「보다」가 남으면 작년과 견주는 말로 읽는다
    if _left(rest):
        return None
    if re.search(r"언제|며칠\s*(?:쯤|께|무렵)|제일|가장", rest):
        return peak(q, name, stations) if typical and warm else None
    key = "강수" if wet else (re.search(r"최[저고]", q) or ["평균"])[0]
    return compare(q, rest, data, today, key, name, stations) if than else plain(rest, data, today, key, name, stations)


def _out(text, read, charts=(), memo=()):
    first, last = fitted()[1:]
    how = f"그맘때 값은 {first}~{last}년의 관측에 매끈한 곡선을 맞춘 것입니다. 기상청 평년값(서른 해의 평균)이 아니라서 조금 다를 수 있습니다."
    text = re.sub(r"-(0\.0)(?=°C)", r"\1", text)
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [CREDIT, how, *memo], "줄": [], "그래프": list(charts), "예시": ASKS}


def _years():
    first, last = fitted()[1:]
    return f"{first}~{last}년 같은 때의 평균"


def compare(q, rest, data, today, key, name, stations):
    """그때의 값과 그맘때 값."""
    if key == "강수" and re.search(rf"{AHEAD}", rest) and not re.search(r"왔", rest):
        return {"됨": False, "답": "앞으로 올 비의 양은 평년과 견주지 못합니다. 지난 때는 견줄 수 있습니다. 예: 「이번 달 비 평년보다 많이 왔어?」"}
    past = re.search(r"[왔았었렸웠였했]", rest) and not re.search(r"오늘|내일|모레|다음", rest)
    got = None if past or key == "강수" else _ahead(rest, data, today)
    got = got or _seen(rest, data, today) or re.search(r"며칠", rest) and _seen("이번 달 " + rest, data, today) or (_ahead("오늘 " + rest, data, today) if key != "강수" and len(data.sky) else None)
    if not got:
        return None
    a, b, t, _ = got
    ahead = b >= today
    if t.empty:
        return {"됨": False, "답": f"그때의 날씨 자료가 없습니다. 지난 날씨는 {min(data.spot_years) if data.spot_years else data.spots.index.get_level_values(0).min().year}년부터, 앞날은 두 주 뒤까지 있습니다."}
    v = t[key].unstack()
    v = v[[c for c in v if (stations is None or c in stations)]]
    same = values(key, v.index, v.columns)
    v = v.reindex(columns=same.columns)
    if v.empty or not v.notna().any(axis=None):
        return None
    same = same.where(v.notna())
    a, b = v.index[0].date(), v.index[-1].date()
    when, one = _span(a, b), len(v) == 1
    if key == "강수":
        if len(v) < 7:
            return {"됨": False, "답": "비는 며칠만으로는 평년과 견주기 어렵습니다. 한 주가 넘는 기간으로 물어봐 주세요. 예: 「이번 달 비 평년보다 많이 왔어?」"}
        real, base = (float(x.sum(min_count=1).mean()) for x in (v, same))
        gap = (real / base - 1) * 100
        word = "비슷합니다" if abs(gap) < 10 else f"{abs(gap):.0f}% {'많습니다' if gap > 0 else '적습니다'}" if gap < 100 else f"많습니다. {real / base:.1f}배입니다"
        text = f"{when} {name}에 내린 비와 눈은 {real:,.0f}mm로, 그맘때({base:,.0f}mm){'와' if abs(gap) < 10 else '보다'} {word}. 그맘때 값은 {_years()}입니다. 비는 해마다 크게 달라 이 평균도 넉넉히 보아야 합니다."
        return _out(text, f"{when} 비의 양과 그맘때")
    real, base = float(v.mean(axis=1).mean()), float(same.mean(axis=1).mean())
    gap = round(real, 1) - round(base, 1)
    what = f"{key}기온" if one else f"하루 {key}기온의 평균" if key != "평균" else "평균기온"
    end = "로 예상합니다" if ahead else "였습니다"
    word = "비슷한" if abs(gap) < .5 else f"{abs(gap):.1f}°C {'높은' if gap > 0 else '낮은'}"
    text = f"{when} {name} {what}은 {real:.1f}°C{end}. 그맘때({base:.1f}°C){'와' if abs(gap) < .5 else '보다'} {word} 값입니다. 그맘때 값은 {_years()}입니다."
    charts = []
    if not one:
        day = (v - same).mean(axis=1)
        if len(day) <= 100:
            n = int((day <= -.5).sum()), int((day >= .5).sum())
            text += f" {len(day)}일 가운데 그맘때보다 추운 날은 {n[0]}일, 따뜻한 날은 {n[1]}일{'로 봅니다' if ahead else '이었습니다'}."
            line = lambda k, x, **more: {"이름": k, "y": [round(float(z), 1) for z in x.mean(axis=1)]} | more  # noqa: E731
            charts = [{"꼴": "선", "제목": f"{name} {key}기온과 그맘때", "단위": "°C", "x": [f"{x:%m-%d}" for x in v.index], "값": [line("예상" if ahead else "실제", v), line("그맘때", same, 점선=True)]}] if len(day) > 2 else []
    if ahead and (b - today).days > 6:
        text += " 먼 날일수록 많이 바뀔 수 있습니다."
    return _out(text, f"{when} {key}기온과 그맘때", charts)


def peak(q, name, stations):
    """한 해 가운데 보통 가장 추운 · 더운 때."""
    if re.search(r"풀[리려]|시작|끝", q):
        return None
    hot = bool(re.search(r"더[워운울]|더위|따뜻|최고", q))
    v = values("평균", pd.date_range("2025-01-01", periods=365), stations).mean(axis=1)
    day = v.idxmax() if hot else v.idxmin()
    k = "최고" if hot else "최저"
    x = float(values(k, [day], stations).mean(axis=1).iloc[0])
    return _out(f"{name}에서 한 해 가운데 가장 {'더운' if hot else '추운'} 때는 보통 {day.month}월 {day.day}일 무렵입니다. 그맘때 하루 평균기온은 {v[day]:.1f}°C, {k}기온은 {x:.1f}°C쯤입니다. {_years()}이라 해마다 며칠에서 몇 주까지 다를 수 있습니다.", f"{name}의 보통 가장 {'더운' if hot else '추운'} 때")


SEASONS = {"봄": (5, True), "여름": (20, True), "가을": (20, False), "겨울": (5, False)}
SEASON = r"(?:(?P<해>올해|이번|올|내년|보통|평년|원래)\s*)?(?P<철>봄|여름|가을|겨울)(?:이|은|는|철|날씨)?\s*(?:보통\s*)?"
COMES = r"언제\s*(?:쯤|부터|면|나)?(?:\s*(?:이야|야|와|오|올|시작|되|돼|될)\S*)*|(?:오|되|시작하)려면\s*(?:아직\s*)?(?:멀었\S*|(?:며칠|얼마나?|몇\s*[일달]\S*)(?:\s*(?:더|남|기다|있|걸)\S*)*)|(?:시작|오는)\S*\s*언제\S*"
ENDS = r"언제\s*(?:쯤|까지|면)?\s*(?:끝\S*|가(?:요|나|니|려나)?|지나\S*|야|이야|예요)?(?:\s*(?:거|것)\S*)?|끝나는\s*(?:때|날|게|건)\S*\s*언제\S*"


def begins(name, stations=None, year=2025):
    """그 철이 시작하는 날(month, day). 9일 이동평균한 하루 평균기온이 5°C · 20°C를 넘거나 내려가는 첫날이라는 기상청의 정의를 그맘때 곡선에 댄다. 그런 날이 없으면 None(제주의 겨울)."""
    line, up = SEASONS[name]
    v = values("평균", pd.date_range(f"{year}-01-01", periods=365), stations).mean(axis=1)
    on = (v >= line) if up else (v < line)
    hits = v.index[on & ~on.shift(1, fill_value=bool(on.iloc[-1]))]
    return (hits[0].month, hits[0].day) if len(hits) else None


def season(question, data, today):
    """「봄 언제 와?」 「겨울 언제 끝나?」. 전기 사용량으로 답하던 것."""
    names = spots.names(data)
    said, rest = spots.find(question, names)
    q = " ".join(rest.split())
    m = re.fullmatch(rf"(?:도대체\s*|대체\s*)?{SEASON}(?:(?P<끝>{ENDS})|(?P<와>{COMES}))\s*[?.!~]*", q)
    if not m or len(said) > 1 or not len(data.spots) or not FILE.exists():
        return None
    name, stations = said[0] if said else ("전국", None)
    over = bool(m["끝"]) and bool(re.search(r"끝|까지|지나|언제\s*가", q))
    order = list(SEASONS)
    which = order[(order.index(m["철"]) + over) % 4]
    line, up = SEASONS[which]
    day = begins(which, stations)
    if day is None:
        return _out(f"{name}에서는 하루 평균기온이 5°C 아래로 내려가 머무는 때가 보통은 없습니다. 그래서 계절을 기온으로 나누면 겨울과 봄이 시작하는 날을 정할 수 없습니다.", f"{name}의 계절") | {"예시": ["여름 언제 와?", "1월 제주 보통 몇 도야?"]}
    when = date(today.year, *day)
    text = f"{'' if stations is None else name + '의 '}{m['철']}은 보통 {day[0]}월 {day[1]}일 무렵에 {f'끝나고 {which}이 시작됩니다' if over else '시작됩니다'}. "
    after = begins(order[(order.index(which) + 1) % 4], stations)
    now = (today.month, today.day)
    on = bool(after) and (day <= now < after if day < after else now >= day or now < after)
    if on:
        text += f"보통의 날짜로 보면 지금은 이미 {which}입니다. "
    elif 0 < (when - today).days <= 180:
        text += f"오늘부터 {(when - today).days}일쯤 남았습니다. "
    text += f"하루 평균기온이 {line}°C{' 이상으로 올라가 다시 내려가지' if up else ' 아래로 내려가 다시 올라가지'} 않는 첫날을 {which}의 시작으로 봅니다. "
    if stations is None:
        some = sorted((d, n) for n in ("부산", "서울", "대관령") for got in spots.find(n, names)[0][:1] if (d := begins(which, got[1])))
        text += f"곳마다 달라 {', '.join(f'{n} {a}월 {b}일' for (a, b), n in some)} 무렵입니다. " if some else ""
    if not on and not 0 < (when - today).days <= 14:
        text += "이번에 이보다 빠를지 늦을지는 두 주보다 먼 날씨라 예상하지 않습니다."
    return _out(text, f"{name}의 보통 {which} 시작", memo=["계절을 나누는 기준은 기상청의 것입니다. 하루 평균기온은 앞뒤 아흐레를 평균해 봅니다."]) | {"예시": [f"서울 {which} 언제 와?", *ASKS[:2]]}


def plain(rest, data, today, key, name, stations):
    """견주지 않고 그맘때 값만 물었을 때."""
    from .planner import _periods
    flat = pd.Series(0., pd.date_range(f"{today.year - 2}-01-01", today))
    try:
        ps = _periods(words.plain(rest, today, flat, flat), today, today)
    except ValueError:
        ps = []
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월(?!\s*\d)", rest)
    if m and not re.search(r"\d{4}|작년|지난", rest):
        first = pd.Timestamp(today.year, int(m[1]), 1)
        days, when = pd.date_range(first, first + pd.offsets.MonthEnd(0)), f"{m[1]}월"
    elif len(ps) == 1 and ps[0][0] != ps[0][1]:
        days, when = pd.date_range(*ps[0]), _span(*ps[0])
    else:
        day = ps[0][0] if len(ps) == 1 else today + timedelta(days=1 if "내일" in rest else 0)
        days, when = pd.DatetimeIndex([day]), f"{day.month}월 {day.day}일 무렵"
    v = {k: float(values(k, days, stations).mean(axis=1).mean()) for k in KEYS}
    if key == "강수" and len(days) > 1:
        return _out(f"{when} {name}에는 비나 눈이 보통 {len(days)}일 가운데 {v['비'] * len(days):.0f}일쯤 오고, 모두 {v['강수'] * len(days):,.0f}mm쯤 내립니다. {_years()}입니다. 비는 해마다 크게 다릅니다.", f"{when} {name}의 그맘때 비")
    text = f"{when} {name}의 하루 평균기온은 보통 {v['평균']:.1f}°C입니다. 최저 {v['최저']:.1f}°C, 최고 {v['최고']:.1f}°C쯤입니다."
    if len(days) > 1:
        text += f" 비나 눈은 {len(days)}일 가운데 {v['비'] * len(days):.0f}일쯤 오고, 모두 {v['강수'] * len(days):,.0f}mm쯤 내립니다."
    else:
        text += f" 비나 눈은 열흘 가운데 {max(v['비'] * 10, 1):.0f}일꼴로 옵니다."
    return _out(f"{text} {_years()}입니다.", f"{when} {name}의 그맘때 값")
