"""「도매가격 0원이었던 적 있어?」 「9만MW 넘은 적 있어?」 「태양광이 원전보다 많을 때도 있어?」에 답한다.

평균이나 최고만으로는 있었는지 없었는지 알 수 없으므로, 모아 둔 시간을 하나씩 세어 본다. 그런 질문이 아니면 None.
"""

import re
from datetime import date

import pandas as pd

from . import habit, words

EVER = r"(?:적|때|날|시간|순간)(?:이|가|은|도)?\s*(?:있|없)|넘은|넘었|넘긴|넘겼"
AHEAD = r"내일|모레|앞으로|다음|예측|예상|전망|넘을|[을를]까"
OVER, UNDER = r"넘|이상|위로|돌파|찍", r"아래|밑|이하|미만|떨어|안\s*(?:되|돼|된|됐)"
PRICE = r"SMP|smp|도매가격|(?:전기|전력)\s*(?:값|가격)"
WON = r"(\d[\d,]*(?:\.\d+)?)\s*원"
POWER = r"(\d[\d,]*(?:\.\d+)?)\s*(만\s*(?:MW|메가와트)?|MW|메가와트|GW|기가와트)"
MINUS = r"(?:마이너스|음수)\S*(?:\s*(?:된|였던|이었던|나온|간|떨어진))?\s*(?:적|때|날)"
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
        a, b = ps[0][0], max(ps[0][0], min(ps[0][1], today))
        if len(x) and a < x.index[0].date() <= b:  # 발전원은 2023년 3월부터인데 「2021년부터의 자료에서 찾았다」고 하던 것
            a = x.index[0].date()
        return x[str(a):f"{b} 23:59"], f"{a}~{b}" if a != b else f"{a}"
    return x, f"{x.index[0]:%Y-%m-%d}~{x.index[-1]:%Y-%m-%d}"


def record(q, data, today):
    """「오늘 최대수요 역대 최고보다 얼마나 낮아?」 「역대 최대랑 오늘 비교하면」. 하루의 가장 많이 쓴 때를 모아 둔 자료의 최고와 비교한다."""
    if not re.search(r"역대|사상|(?:최고|최대)\s*기록", q) or not re.search(r"수요|전기|전력|사용량|피크", q) or not re.search(r"비교|보다|차이|얼마나|대비", q) or re.search(rf"{PRICE}|발전|기온|더[웠운위]|추[웠운위]", q):
        return None
    m = re.search(r"오늘|어제|그제", q)
    x = data.demand.dropna()
    if not m or x.empty:
        return None
    day = (pd.Timestamp(today) - pd.Timedelta(days=("오늘", "어제", "그제").index(m[0]))).date()
    d = x[str(day):str(day)]
    if d.empty:
        return None
    top, at = x.idxmax(), d.idxmax()
    gap = x[top] - d[at]
    text = (f"{at:%Y-%m-%d}에 전기를 가장 많이 쓴 때는 {at.hour}시, {d[at]:,.0f}MW입니다. " + ("모아 둔 자료 가운데 가장 많습니다. " if gap <= 0 else f"역대 가장 많았던 {top.year}년 {top.month}월 {top.day}일 {top.hour}시({x[top]:,.0f}MW)보다 {gap:,.0f}MW({gap / x[top] * 100:.1f}%) 적습니다. ")
            + f"{x.index[0].year}년부터의 자료에서 찾은 기록입니다." + (f" 오늘은 {d.index[-1].hour}시까지의 값입니다." if day == today and d.index[-1].hour < 23 else ""))
    return {"됨": True, "답": text, "읽은 뜻": f"{day}의 최대와 역대 최대", "메모": [CREDIT], "줄": [], "그래프": [{"꼴": "막대", "제목": "가장 많이 쓴 한 시간", "단위": "MW", "x": ["역대 최고", m[0]], "값": [{"이름": "최대", "y": [round(float(x[top])), round(float(d[at]))]}]}], "예시": ["역대 최대수요는 언제였어?"]}


BROKE = r"(?:신기록|기록)(?:이|을|은)?\s*(?:또\s*|다시\s*|벌써\s*)?(?:깼|깨졌|깨진|갱신[했됐된한]|경신[했됐된한]|바뀌었|바꿨|넘었|넘겼)\S*"


def broke(question, data, today):
    """「올겨울 최대전력 신기록 났어?」. 그 기간의 가장 높은 때가 그 앞의 모든 자료보다 높은지. 기간을 말하지 않았으면 None."""
    if not re.search(BROKE, question) or not re.search(r"수요|전기|전력|사용량|피크|부하", question) or re.search(rf"{PRICE}|{AHEAD}|발전|기온|더[웠운위]|추[웠운위]|언제", question):
        return None
    from .planner import SCAN
    x = data.demand.dropna()
    q = words.plain(re.sub(BROKE, " ", question), today, x, data.smp["SMP"].dropna())
    if x.empty or not SCAN.search(q):
        return None
    part, span = _span(x, q, today)
    if part is None or part.empty:
        return None
    old = x[:part.index[0] - pd.Timedelta(hours=1)]
    if len(old) < 8760:
        return None
    at, top = part.idxmax(), old.idxmax()
    new = part[at] > old[top]
    a, b = span.split("~") if "~" in span else (span, span)
    when = f"{at:%Y-%m-%d} {at.hour}시의 {part[at]:,.0f}MW"
    text = (f"네, 새 기록이 나왔습니다. {when}가 그 앞의 가장 높은 때였던 {top:%Y-%m-%d} {top.hour}시({old[top]:,.0f}MW)보다 {part[at] - old[top]:,.0f}MW 많습니다. " if new else
            f"아니요, 기록을 넘지 못했습니다. {span}에 전기를 가장 많이 쓴 때는 {when}입니다. 역대 가장 많았던 {top:%Y-%m-%d} {top.hour}시({old[top]:,.0f}MW)보다 {old[top] - part[at]:,.0f}MW({(1 - part[at] / old[top]) * 100:.1f}%) 적습니다. ")
    cold = lambda t: t.month in (12, 1, 2)  # noqa: E731
    if not new and cold(at) and not cold(top) and len(w := old[[cold(t) for t in old.index]]):  # 여름 기록과만 견주면 겨울치고 많았는지 알 수 없다
        k = w.idxmax()
        text += f"겨울끼리만 보아도 {k:%Y-%m-%d} {k.hour}시({w[k]:,.0f}MW)가 더 많았습니다. " if w[k] >= part[at] else f"다만 겨울 가운데서는 가장 많습니다. 그 앞의 겨울 최고는 {k:%Y-%m-%d} {k.hour}시의 {w[k]:,.0f}MW였습니다. "
    text += f"{x.index[0].year}년부터의 자료에서 찾은 기록입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{span}의 최대와 그 앞의 기록", "메모": [CREDIT], "줄": [],
            "그래프": [{"꼴": "막대", "제목": "가장 많이 쓴 한 시간", "단위": "MW", "x": ["그 앞의 최고", "물은 기간"], "값": [{"이름": "최대", "y": [round(float(old[top])), round(float(part[at]))]}]}], "예시": ["역대 최대수요는 언제였어?", "이번 겨울 최대수요 기록 깰까?"]}


BREAK = r"(?:깰|깨질|깨지|깨나|갱신|경신|넘을|넘나|넘어|넘길|찍을|나올|나오)\S*(?:\s*(?:수\s*있\S*|것\S*|거\S*|가능성\S*|같\S*))*"


def will_break(question, data, today):
    """「내일 최대 수요 기록 깰까?」. 앞날의 예측에서 가장 많이 쓸 때와 모아 둔 자료의 최고. 두 주보다 먼 계절은 season.py가 답한다."""
    if (not re.search(r"역대|사상|기록", question) or not re.search(BREAK, question) or not re.search(r"수요|전기|전력|사용량|피크|부하", question)
            or re.search(rf"{PRICE}|{BROKE}|발전|태양광|기온|더[웠운위울]|추[웠운위울]|겨울|여름|올해|내년|언제|이번\s*달|다음\s*달", question)):
        return None
    from . import sky
    got = sky.days(re.sub(rf"{BREAK}|기록\S*|역대|사상", " ", question), today)
    x, model = data.demand.dropna(), data.model.dropna()
    if not got or x.empty or not re.search(r"오늘|내일|모레|글피|주말|(?:이번|다음)\s*주|앞으로|뒤|요일|\d\s*일", question):
        return None
    a, b, _ = got
    week = re.search(r"이번\s*주(?!\s*말)", question)
    a = today if week else a
    parts = [data.fixed["예측"] if len(data.fixed) and data.fixed.index[-1].date() == today else model[str(today):str(today)]] if a <= today else []
    parts += [data.week["예측"].dropna()[str(a):str(b)]] if len(data.week) else []
    f = pd.concat(parts) if parts else pd.Series(dtype=float)
    if f.empty:
        return {"됨": False, "답": "그날의 전력수요 예측은 아직 없습니다. 두 주 뒤까지만 예측합니다.", "예시": ["내일 최대 수요 기록 깰까?"]}
    at = f.idxmax()
    wide = data.week["최대 폭(%)"].get(at) if len(data.week) else None
    seen = x[str(today - pd.Timedelta(days=today.weekday()) if week else today):str(today)] if a <= today else x[:0]  # 이번 주를 물으면 월요일부터의 실제 값도 본다
    real = len(seen) > 0 and seen.max() > f[at]
    if real:
        at, f, wide = seen.idxmax(), seen, None
    a = min(a, seen.index[0].date()) if real else a
    x = x[:pd.Timestamp(a) - pd.Timedelta(hours=1)]  # 물은 기간보다 앞의 기록과 견준다
    top = x.idxmax()
    lo, hi = (f[at] * (1 + s * wide / 100) for s in (-1, 1)) if wide and wide == wide else (f[at], f[at])
    name = f"{a}" if a == b else f"{a}~{b}"
    said = "넘을 것으로 예측합니다" if f[at] > x[top] else "넘을 수도 있습니다" if hi > x[top] else "넘지 않을 것으로 예측합니다"
    text = f"{name}에는 역대 최고 기록을 {'이미 넘었습니다' if real and f[at] > x[top] else said}. "
    text += f"지금까지 가장 많이 쓴 때는 {at:%Y-%m-%d} {at.hour}시의 {f[at]:,.0f}MW이고, 남은 시간에는 이보다 적을 것으로 예측합니다." if real else f"가장 많이 쓸 때는 {at:%Y-%m-%d} {at.hour}시로 약 {f[at]:,.0f}MW입니다." + (f" 대개 {lo:,.0f}MW~{hi:,.0f}MW 사이에 듭니다." if hi > lo else "")
    text += f" 역대 최고는 {top:%Y-%m-%d} {top.hour}시의 {x[top]:,.0f}MW입니다."
    cold = x[x.index.month.isin((12, 1, 2))]
    if at.month in (12, 1, 2) and top.month not in (12, 1, 2) and len(cold):
        k = cold.idxmax()
        text += f" 겨울만 보면 {k:%Y-%m-%d} {k.hour}시의 {cold[k]:,.0f}MW가 가장 많습니다."
    text += f" {x.index[0].year}년부터의 자료에서 찾은 기록입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{name}의 최대 예측과 역대 최대", "메모": [CREDIT], "줄": [],
            "그래프": [{"꼴": "막대", "제목": "가장 많이 쓰는 한 시간", "단위": "MW", "x": ["역대 최고", "물은 기간의 예측"], "값": [{"이름": "최대", "y": [round(float(x[top])), round(float(f[at]))]}]}], "예시": ["올겨울 최대 수요 기록 깰까?", "역대 최대수요는 언제였어?"]}


DAYS = r"며칠|몇\s*(?:일|번)"  # 있었는지가 아니라 몇 날이었는지를 물었다
DEGREE = r"영하\s*(?P<cold>\d+)\s*도|(?P<zero>영하)|(?P<n>\d+)\s*도"
EXTREME = r"(?:제일|가장)\s*(?P<w>더운|더울|더웠던|추운|추울|추웠던)\s*(?:날|때)(?:에는|에|엔|은|는)?"


def _day(t, x, today):
    """날짜. 지난 어느 한 해만 본 답이면 해를 되풀이하지 않는다."""
    return f"{t.month}월 {t.day}일" if x.index[0].year == x.index[-1].year != today.year else f"{t:%Y-%m-%d}"


def _spots(data, q, today):
    """질문이 말한 때의 지점 날씨. 때를 말하지 않으면 있는 해를 모두 본다."""
    from . import spots
    from .planner import SCAN, _periods
    if not data.spot_years:
        return data.spots
    first, last = date(min(data.spot_years), 1, 1), data.spots.index.get_level_values(0).max().date()
    q = words.plain(q, today, *[pd.Series(0.0, pd.date_range(first, last))] * 2)
    try:
        ps = _periods(q, today, last) if SCAN.search(q) else []
    except ValueError:
        ps = []
    return spots.during(data, min([a for a, _ in ps] or [first]), max([b for _, b in ps] or [last]))


def degrees(q, data, today):
    """「서울 영하 10도 밑으로 떨어진 적 있어?」. 곳을 말하면 그곳의 하루 최저(최고)기온, 아니면 전국의 하루 평균기온으로 센다."""
    from . import spots
    from .planner import cannot
    m = re.search(DEGREE, q)
    if not m or re.search(r"전기|전력|수요|발전", q):
        return None
    n = -float(m["cold"]) if m["cold"] else 0.0 if m["zero"] else float(m["n"])
    over = re.search(OVER, q) and not (m["cold"] or m["zero"])
    if not over and not (m["cold"] or m["zero"] or re.search(UNDER, q)):
        return None
    names = list(data.spots.index.get_level_values(1).unique()) if len(data.spots) else []
    said, rest = spots.find(q, names) if names else ([], q)
    if said:
        col = "최고" if over else "최저"
        t = _spots(data, re.sub(DEGREE, " ", rest), today)
        x = t[t.index.isin(said[0][1], level=1)][col].groupby(level=0).agg("max" if over else "min").dropna()
        what = f"{said[0][0]} {col}기온이"
    else:  # 「30도 넘는 날」은 한낮을, 「영하 10도」는 새벽을 말한다. 최고 · 최저가 없는 옛 자료에서만 하루 평균으로 센다
        x, col = data.weather["기온"].dropna(), "최고" if over else "최저"
        both = data.weather[col].dropna() if col in data.weather else x[:0]
        x, what = (both, f"전국 평균 {col}기온이") if len(both) and len(both) >= .9 * len(x) else (x, "전국의 하루 평균기온이")
    rest = re.sub(rf"{DEGREE}|날씨|기온|온도|며칠\S*|몇\s*[일번]\S*", " ", rest)
    rest = re.sub(rf"(?:{OVER}|{UNDER}|내려)\S*|(?:적|때|날)(?:이|가|은|도)?\s*(?=있|없)|(?<!\S)(?:로|으로|가|이|까지)(?=\s)", " ", rest)
    rest = words.plain(rest, today, x, x) if len(x) and len(said) < 2 else "?"
    if x.empty or len(said) > 1 or cannot(rest):
        return None
    try:
        x, span = _span(x, rest, today)
    except ValueError:
        return None
    if x is None:
        return None
    if x.empty:
        return {"됨": False, "답": f"{span}에는 날씨 자료가 없어 그런 날이 있었는지 알 수 없습니다."}
    hit = x[x > n] if over else x[x < n]
    far = x.idxmax() if over else x.idxmin()
    state = f"{n:.0f}°C를 넘은" if over else "영하로 내려간" if n == 0 else f"{n:.0f}°C보다 낮았던"
    end = f"가장 {'높았던' if over else '낮았던'} 날은 {_day(far, x, today)}({x[far]:.1f}°C)입니다."
    if hit.empty:
        text = f"{span}에 {what} {state} 날은 없습니다. {end} 자료가 있는 {len(x)}일을 살펴봤습니다."
    else:
        front = f"{span}에 {what} {state} 날은 {len(hit)}일입니다. 자료가 있는 {len(x)}일을 살펴봤습니다. " if re.search(DAYS, q) else f"{what} {state} 날이 있습니다. {span}에 자료가 있는 {len(x)}일 가운데 {len(hit)}일입니다. "
        text = front + end + (f" 가장 최근은 {hit.index[-1]:%Y-%m-%d}입니다." if hit.index[-1] != far else "")
    if "평균 최" in what:
        text += f" 전국 기상청 지점의 값을 평균한 것이라 지역마다 다릅니다. 「{'작년에 서울 30도 넘은 날 며칠이야?' if over else '올해 서울 영하로 떨어진 날 며칠이야?'}」처럼 지역을 넣어 물어보세요."
    elif not said:
        text += f" {'한낮' if over else '새벽'}이나 한 지역의 기온은 이보다 더 {'높았을' if over else '낮았을'} 수 있습니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{what[:-1]} {state} 날 찾기, {span}", "메모": ["출처: 기상청 종관기상관측(ASOS)"], "줄": [], "그래프": [],
            "예시": ["어제 날씨 어땠어?", "작년에 제일 추웠던 날은?"]}


SOON = r"오늘|내일|모레|글피|이번\s*주|금주|주말|다음\s*주|앞으로|며칠\s*안|[월화수목금토일]요일"
GONE = r"[었았렸졌했왔갔]|내려간|떨어진|넘은|(?<![가-힣])적(?=\s|이|은|도)|어제|그제|지난|작년|올해"
SITE = r"(?:곳|데|지역|도시|지방|동네|시군)(?=[은는이가도의\s?.!]|$)|어디"


def coming(question, data, today):
    """「이번 주에 영하 10도 이하로 내려가는 날 있어?」 「내일 영하 10도 아래인 곳 어디야」. 앞날의 최저(최고)기온 예상을 지점마다 세어 본다. 엿새 뒤까지만 있다."""
    from . import sky, spots
    m = re.search(DEGREE, question)
    if not m or not re.search(SOON, question) or re.search(GONE, question) or re.search(r"전기|전력|수요|발전|체감|물\s*온도|수온", question) or not len(data.sky):
        return None
    where = re.search(SITE, question)
    n = -float(m["cold"]) if m["cold"] else 0.0 if m["zero"] else float(m["n"])
    below = bool(m["cold"] or m["zero"])
    if m["zero"] and not where or not below and not re.search(rf"{OVER}|{UNDER}", question):
        return None
    low = below or not re.search(OVER, question)
    rest = re.sub(rf"{DEGREE}|{SITE}", " ", question)
    said, _ = spots.find(rest, list(data.sky.index.get_level_values(1).unique()))
    got = sky.days(re.sub(rf"(?:{OVER}|{UNDER}|내려)\S*", " ", rest), today)
    if not got or len(said) > 1:
        return None
    t, col, name = data.sky, "최저" if low else "최고", said[0][0] if said else ""
    at = t.index.get_level_values(0)
    last = min(pd.Timestamp(got[1]), at.max())
    x = t.loc[(at >= pd.Timestamp(got[0])) & (at <= last), col].dropna()
    if said:
        x = x[x.index.isin(said[0][1], level=1)]
    if x.empty:
        return {"됨": False, "답": f"그때의 기온 예상은 아직 없습니다. 지금은 {at.max():%Y-%m-%d}까지 있습니다."}
    call = lambda d: f"{d.month}월 {d.day}일"  # noqa: E731
    dates = x.index.get_level_values(0).unique()
    when = call(dates[0]) + (f"부터 {call(dates[-1])}까지" if len(dates) > 1 else "")
    line = f"{'영하 ' if n < 0 else ''}{abs(n):.0f}도"
    state = "영하로" if low and n == 0 else f"{line} {'아래로' if low else '위로'}"
    go, no = ("내려갈", "내려가지") if low else ("오를", "오르지")
    hit = x[x <= n] if low and n else x[x < n] if low else x[x >= n]
    best = x.groupby(level=1).min().sort_values() if low else x.groupby(level=1).max().sort_values(ascending=False)
    day_of = lambda k: (x.xs(k, level=1).idxmin() if low else x.xs(k, level=1).idxmax())  # noqa: E731
    say = lambda k: f"{k}({'' if len(dates) == 1 else call(day_of(k)) + ' '}{best[k]:.1f}°C)"  # noqa: E731
    end = "" if pd.Timestamp(got[1]) <= last else f" {call(last)} 뒤는 아직 예상이 없습니다."
    if len(best) == 1:
        k = best.index[0]
        name = name or k
        days_ = sorted(hit.index.get_level_values(0))
        text = (f"{spots.un(name)} {when} {'하루 ' if len(dates) == 1 else ''}{col}기온이 {state} {go} 날이 {len(days_)}일 있을 것으로 예상합니다. {', '.join(f'{call(d)}({x[(d, k)]:.1f}°C)' for d in days_)}입니다." if days_ and len(dates) > 1 else
                f"{spots.un(name)} {when} {col}기온이 {state} {go} 것으로 예상합니다. {best[k]:.1f}°C쯤입니다." if days_ else
                f"{spots.un(name)} {when} {col}기온이 {state} {no} 않을 것으로 예상합니다. 가장 {'낮을' if low else '높을'} 때가 {'' if len(dates) == 1 else call(day_of(k)) + ', '}{best[k]:.1f}°C쯤입니다.")
        lines = []
    else:
        names, area = [k for k in best.index if k in set(hit.index.get_level_values(1))], f"{name}의 " if name else "전국 "
        by = hit.groupby(level=0).size()
        text = (f"{when} {col}기온이 {state} {go} 것으로 보이는 곳은 {area}기상청 지점 {len(best)}곳 가운데 {len(names)}곳입니다. "
                + (f"{', '.join(map(say, names))}입니다. " if len(names) <= 5 else f"가장 {'낮은' if low else '높은'} 곳부터 {', '.join(map(say, names[:5]))} 순입니다. ")
                + (f"날마다 보면 {call(by.idxmax())}에 {by.max()}곳으로 가장 많습니다. " if len(by) > 1 and by.max() > by.min() else f"모두 {call(by.index[0])}입니다. " if len(by) == 1 and len(dates) > 1 and len(names) > 1 else "") if names else
                f"{when} {col}기온이 {state} {go} 것으로 보이는 곳은 {area}기상청 지점 {len(best)}곳 가운데 한 곳도 없습니다. 가장 {'낮을' if low else '높을'} 곳은 {say(best.index[0])}입니다. ")
        if not name and "서울" in best:
            text += f"서울은 {best['서울']:.1f}°C쯤입니다. "
        from .money import _table
        lines = _table(["지점", f"가장 {'낮은 최저' if low else '높은 최고'}기온", "그날"], [(k, f"{best[k]:.1f}°C", call(day_of(k))) for k in (names or list(best.index))[:30]])
    return {"됨": True, "답": text.strip() + end + (" 먼 날일수록 잘 맞지 않습니다." if len(dates) > 2 else ""), "읽은 뜻": f"{when} {col}기온이 {state} {go} 곳 찾기", "메모": [sky.CREDIT], "줄": lines, "그래프": [],
            "예시": ["이번 주 제일 추운 날은?", "내일 제일 추운 곳은 어디야?"]}


WAVE = {"폭염": ("최고", 33, "낮 기온이 33°C 이상 오른"), "열대야": ("최저", 25, "하루 최저기온이 25°C 이상이었던")}


def waves(q, data, today):
    """「작년에 폭염 며칠이었어?」 「열대야 며칠 있었어?」. 지점마다 5~10월의 날수를 세어 평균한다. 해를 말하지 않으면 여름이 지난 가장 최근 해다."""
    from . import spots
    m = re.search(r"폭염|열대야", q)
    order = m and re.search(r"제일|가장|많은|많았|심한|심했", q) and re.search(r"도시|지역|어디|곳|(?<=[은던한])\s*데", q)
    if not m or not order and not re.search(rf"{DAYS}|일수|얼마|많[았아]|있었|적\s*있|날수|(?:작년|지난해|재작년)\s*보다|늘[었어]|줄[었어]|어땠|알려", q) or re.search(rf"{AHEAD}|전기|전력|수요|가격|발전|동네|내년|내후년|[일을]까" + ("" if order else r"|제일|가장|지역|어디"), q.replace("얼마나", "")) or not len(data.spots):
        return None
    said, _ = spots.find(q, list(data.spots.index.get_level_values(1).unique()))
    if len(said) > 1 or re.search(r"\d\s*월", q):
        return None
    last = today.year if today.month > 8 else today.year - 1
    y = re.search(r"(20\d\d)\s*년|(재작년)|(작년|지난해)|(올해|금년|올\s*여름)", re.sub(r"(?:작년|지난해)\s*(?:보다|대비|에\s*비)", " ", q))  # 「작년보다 늘었어?」의 이쪽은 올해다
    year = last if not y else int(y[1]) if y[1] else today.year - (2 if y[2] else 1 if y[3] else 0)
    col, n, state = WAVE[m[0]]

    def count(year):
        t = spots.during(data, date(year, 5, 1), date(year, 10, 31))
        t = t[(t.index.get_level_values(0) >= f"{year}-05-01") & (t.index.get_level_values(0) <= f"{year}-10-31")]
        t = t[t.index.isin(said[0][1], level=1)] if said else t
        t = t[col].dropna()
        return (t >= n).groupby(level=1).sum() if t.index.get_level_values(0).nunique() >= 170 else None
    now = count(year)
    if now is None:
        return {"됨": False, "답": f"{year}년 여름의 기온 자료가 모자라 {m[0]}가 며칠이었는지 세지 못합니다.".replace("폭염가", "폭염이")}
    before = count(year - 1) if year - 1 in data.spot_years else None
    where = said[0][0] if said else "전국"
    show = lambda v: f"{v:.0f}일" if len(now) == 1 else f"평균 {v:.1f}일"  # noqa: E731
    text = f"{year}년 {where}에서 {state} 날은 {show(now.mean())}입니다. "
    text += f"{year - 1}년에는 {show(before.mean())}이었습니다. " if before is not None else ""
    top = now.sort_values(ascending=False)
    if len(now) > 1:
        text += f"기상청 지점 {len(now)}곳마다 세어 평균한 값이고, 가장 많았던 곳은 {spots.short(top.index[0])}({top.iloc[0]}일)입니다. "
    if order and not said:
        few = bool(re.search(r"적|덜", q))
        rows = now.sort_values(ascending=few).head(12)
        text = (f"{year}년 {'열대야가' if m[0] == '열대야' else '폭염이'} 가장 {'적었던' if few else '많았던'} 곳은 {spots.short(rows.index[0])}({rows.iloc[0]}일)입니다. 그다음은 {', '.join(f'{spots.short(k)}({v}일)' for k, v in rows.iloc[1:4].items())}입니다. "
                f"기상청 지점 {len(now)}곳에서 {state} 날을 세었고, 평균은 {now.mean():.1f}일입니다. ") if not few or (now > 0).all() else (
            f"{year}년에 {'열대야가' if m[0] == '열대야' else '폭염이'} 하루도 없었던 곳은 기상청 지점 {len(now)}곳 가운데 {int((now == 0).sum())}곳입니다. {', '.join(spots.short(k) for k in now[now == 0].index[:6])} 같은 곳입니다. ")
    text += f"{m[0]}의 기준에 맞춰 5월부터 10월까지 셌습니다. 매시 정각의 기온으로 세어 기상청이 발표하는 날수와는 조금 다를 수 있습니다."
    bars = [(f"{y_}년", round(float(v.mean()), 1)) for y_, v in ((year - 1, before), (year, now)) if v is not None]
    return {"됨": True, "답": text, "읽은 뜻": f"{year}년 {where} {m[0]} 날수", "메모": ["출처: 기상청 종관기상관측(ASOS)"], "줄": [],
            "그래프": [{"꼴": "막대", "제목": f"{year}년 {m[0]} 날수", "단위": "일", "x": [spots.short(k) for k in rows.index], "값": [{"이름": "날수", "y": [int(v) for v in rows]}]} if order and not said else {"꼴": "막대", "제목": f"{where} {m[0]} 날수", "단위": "일", "x": [b[0] for b in bars], "값": [{"이름": "날수", "y": [b[1] for b in bars]}]}],
            "예시": ["작년에 서울 30도 넘은 날 며칠이야?", "작년에 제일 더웠던 날은?"]}


def on_extreme(q, data, today):
    """「작년에 제일 더울 때 전기 얼마나 썼어?」. 기온과 수요가 다 있는 날 가운데 가장 덥거나 추웠던 날의 수요."""
    from .planner import SCAN, cannot
    m = re.search(EXTREME, q)
    if not m or not re.search(r"전기|전력|수요", q) or not re.search(r"얼마|몇", q):
        return None
    day = data.demand.dropna().groupby(lambda t: t.normalize()).agg(["mean", "max", "idxmax", "count"])
    day = day[day["count"] == 24].join(data.weather["기온"].dropna(), how="inner")
    rest = re.sub(EXTREME, " ", q)
    if day.empty or cannot(words.plain(rest, today, day["mean"], day["mean"])):
        return None
    rest = words.plain(rest, today, day["mean"], day["mean"])
    if not SCAN.search(rest):  # 때를 말하지 않으면 기온이 한 해 내내 있는 가장 최근 해로
        n = day.groupby(day.index.year)["기온"].count()
        n = n[n >= 300]
        rest = f"{n.index[-1]}년 {rest}" if len(n) else rest
    try:
        d, span = _span(day, rest, today)
    except ValueError:
        return None
    if d is None:
        return None
    if d.empty:
        return {"됨": False, "답": f"{span}에는 기온과 전기 사용량이 함께 있는 날이 없습니다."}
    hot = m["w"].startswith("더")
    at = d["기온"].idxmax() if hot else d["기온"].idxmin()
    r = d.loc[at]
    from .analyses import workdays
    from .spots import warm
    gap = (r["mean"] / d["mean"].mean() - 1) * 100
    text = (f"{span}에 가장 {warm(r['기온']) if hot else '추웠던'} 날은 {_day(at, d, today)}({'월화수목금토일'[at.dayofweek]}), 전국 평균기온 {r['기온']:.1f}°C입니다. "
            f"이날 전기를 평균 {r['mean']:,.0f}MW 썼습니다. {r['idxmax'].hour}시에 {r['max']:,.0f}MW로 가장 많았습니다."
            + (f" 이 기간의 하루 평균({d['mean'].mean():,.0f}MW)보다 {abs(gap):.1f}% {'많' if gap > 0 else '적'}습니다." if len(d) > 1 else ""))
    text += "" if workdays(d.index[[d.index.get_loc(at)]])[0] else " 주말이나 공휴일은 공장과 사무실이 쉬어 평일보다 전기를 적게 씁니다."
    whole = (d.index[-1] - d.index[0]).days + 1
    text += f" 기온과 전기 자료가 함께 있는 {len(d)}일만 봤습니다." if len(d) < whole else ""
    return {"됨": True, "답": text, "읽은 뜻": f"가장 {'더웠던' if hot else '추웠던'} 날의 수요, {span}", "메모": [CREDIT + ", 기상청"], "줄": [], "그래프": [],
            "예시": ["추운 날 전기를 더 써?", "작년에 전기 제일 많이 쓴 날은?"]}


BUSIEST = r"(?:전기|전력)(?:를|을|가|이)?\s*(?:(?:제일|가장)\s*(많이|적게|덜)|(?:최대|최고)로?\s*(?:많이\s*)?)\s*(?:쓴|썼던|사용한|사용했던)\s*날(?=[^?]*(?:기온|온도|날씨|몇\s*도|추웠|추운|더웠|더운))"


def on_busiest(q, data, today):
    """「전기 제일 많이 쓴 날 온도는 몇 도였어?」. 하루 평균 수요가 가장 많거나 적은 날의 전국 평균기온."""
    from .planner import SCAN
    m = re.search(BUSIEST, q)
    if not m:
        return None
    day = data.demand.dropna().groupby(lambda t: t.normalize()).agg(["mean", "count"])
    day = day[day["count"] == 24].join(data.weather["기온"].dropna(), how="inner")
    rest = words.plain(re.sub(BUSIEST, " ", q), today, day["mean"], day["mean"])
    if day.empty:
        return None
    if not SCAN.search(rest):  # 때를 말하지 않으면 기온이 한 해 내내 있는 가장 최근 해로
        n = day.groupby(day.index.year)["기온"].count()
        n = n[n >= 300]
        rest = f"{n.index[-1]}년" if len(n) else rest
    try:
        d, span = _span(day, rest, today)
    except ValueError:
        return None
    if d is None:
        return None
    if d.empty:
        return {"됨": False, "답": f"{span}에는 기온과 전기 사용량이 함께 있는 날이 없습니다."}
    few = m[1] in ("적게", "덜")
    at = d["mean"].idxmin() if few else d["mean"].idxmax()
    r, whole = d.loc[at], (d.index[-1] - d.index[0]).days + 1
    text = (f"{span}에 전기를 가장 {'적게' if few else '많이'} 쓴 날은 {_day(at, d, today)}({'월화수목금토일'[at.dayofweek]})이고, 이날 전국 평균기온은 {r['기온']:.1f}°C였습니다. "
            f"하루 평균 {r['mean']:,.0f}MW를 썼습니다. 이 기간의 평균기온은 {d['기온'].mean():.1f}°C입니다.")
    text += f" 기온과 전기 자료가 함께 있는 {len(d)}일만 봤습니다." if len(d) < whole else ""
    return {"됨": True, "답": text, "읽은 뜻": f"전기를 가장 {'적게' if few else '많이'} 쓴 날의 기온, {span}", "메모": [CREDIT + ", 기상청"], "줄": [], "그래프": [],
            "예시": ["작년에 제일 더울 때 전기 얼마나 썼어?", "추운 날 전기를 더 써?"]}


THEN_WARM = r"(?:이랑|랑|하고|과|와|이고|,)?\s*(?:언제\S*\s*)?그\s*(?:때|날|시간|시각)(?:에는|에|의|엔|은|는)?\s*(?:전국\s*)?(?:평균\s*)?(?:기온|온도|날씨|몇\s*도|추웠|더웠)\S*(?:\s*(?:몇\s*도|얼마|어땠|어때)\S*)?\s*[?.!]*$"


def peak_and_warm(q, data, today):
    """「어제 전기 제일 많이 쓴 시간이랑 그때 몇 도였어?」. 앞의 답은 그대로 하고 그날의 전국 평균기온을 잇는다. 시각마다의 기온은 화면이 받는 자료에 없다."""
    from .analyses import run
    from .planner import RulePlanner, check
    m = re.search(THEN_WARM, q)
    if not m or not re.search(rf"{words.MOST}", q[:m.start()]) or not re.search(r"전기|전력|수요", q[:m.start()]):
        return None
    head = q[:m.start()].strip() + "은?"
    plan = RulePlanner().plan(head, data, today)
    steps = check(plan, data)[0] if plan["답할_수_있음"] else []
    if len(steps) != 1 or steps[0]["종류"] != "요약" or steps[0]["비교_시작"]:
        return None
    from .narrator import template
    sections = run(head, steps, data)
    f = sections[0][1]
    if not f:
        return None
    few = re.search(r"적게|덜|최저|최소", q[:m.start()])
    day = pd.Timestamp(f["최소 시각" if few else "최대 시각"][:10])
    warm = data.weather["기온"].dropna()
    text = template(head, sections) + (f" 그날 전국 평균기온은 {warm[day]:.1f}°C였습니다. 시각마다의 기온은 자료에 없습니다." if day in warm.index else " 그날의 기온은 아직 들어오지 않았습니다. 하루치 기온은 이튿날 아침에 들어옵니다." if len(warm) and day > warm.index[-1] else " 그날의 기온은 자료에 없습니다.")
    return {"됨": True, "답": text, "읽은 뜻": f"전기를 가장 {'적게' if few else '많이'} 쓴 때와 그날의 기온", "메모": [CREDIT + ", 기상청"], "줄": sections[0][2], "그래프": [],
            "예시": ["작년에 제일 더울 때 전기 얼마나 썼어?", "추운 날 전기를 더 써?"]}


def reply(question, data, today):
    from .narrator import FUEL
    from .planner import cannot
    q = words.spell(question)
    if got := broke(question, data, today) or coming(q, data, today):
        return got
    if got := peak_and_warm(q, data, today) or on_busiest(q, data, today) or habit.reply(q, data, today):
        return got
    if got := waves(q, data, today) or record(q, data, today):
        return got
    if not re.search(AHEAD, re.sub(r"더울|추울", "", q)) and (got := on_extreme(q, data, today)):
        return got
    days = re.search(DEGREE, q) and re.search(DAYS, q)
    if not (re.search(EVER, q) or days) or re.search(AHEAD, q) or re.search(r"전기\s*(?:요금|세|료)", q):
        return None
    if re.search(DEGREE, q):
        return degrees(q, data, today)
    if re.search(PRICE, q):  # 「마이너스 된 적 있어?」
        q = re.sub(MINUS, "0원이었던 적", q)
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
    if re.search(MINUS, question):
        text = (f"도매가격(SMP)이 0원 아래로 내려간 적은 {'있습니다' if x.min() < 0 else '없습니다'}. " + end + " " if x.min() < 0 or not hit.any() else "도매가격(SMP)이 0원 아래로 내려간 적은 없고, 0원까지는 내려갔습니다. ") + (text.replace("도매가격(SMP)이 0원이었던 적이 있습니다. ", "0원이었던 때는 ") if hit.any() else "")
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{what[:-1]} {state} 때 찾기, {span}", "메모": [CREDIT], "줄": [], "그래프": _years(hit) if hit.any() else [],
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
