"""「올겨울 전기 최대 얼마나 될까?」 「3월에 전기 얼마나 쓸까?」 「최대전력 기록 깰까?」 — 두 주보다 먼 달과 철의 전력수요.

예상은 part4_forecast/season.py가 날마다 자정 뒤에 내는 ask/season.json의 것이고, 물을 때 받는다(live.Missing). 이번 달부터 여덟 달 뒤까지와, 그 안에 끝나는 겨울과 여름이 있다.
앞일을 묻는 말이 아니거나 아는 말만으로 된 질문이 아니면 None을 돌려준다. 지난 달은 planner가, 두 주 안의 날은 며칠예측이 답한다.
"""

import re

from . import words

SHEET = "ask/season.json"
POWER = r"(?:최대|총|전국)?\s*(?:전기|전력)\s*(?:최대\s*|피크\s*)?(?:사용량|소비량|소비|수요|사용|부하|피크)?(?:이|가|은|는|을|를|의)?|최대\s*(?:수요|부하)(?:이|가|은|는)?|수요(?:가|는|를)?"
WILL = r"(?:[쓸될찍넘깰높많적낮늘줄갈클를을울칠올]|쓰일|넘을|넘길|찍을|나올|세울|높을|많을|낮을|적을|깨질|늘어날|줄어들)\s*(?:까|지|려나|(?:것|거)\s*(?:같|으로))\S*|예상(?!했|한\s*것)\S*|예측\S*|전망\S*"
TOP = r"최대|피크|최고|기록|역대|제일|가장|젤"
RECORD = r"(?:신?기록|역대)[^?]*(?:깰|깨질|넘|갱신|경신|세울|나올)|(?:깰|깨질|넘을|갱신|경신)[^?]*기록"
NOT = r"요금|전기세|가격|도매|SMP|smp|발전|태양|원전|원자력|석탄|가스|풍력|전기차|충전|부족|예비|모자|정전|집|가정|에어컨|회사|주가|작년|지난|재작년|평년|보다|대비|비교|어제|오늘|내일|모레|글피|주말|요일|[썼었았였왔]|맞|틀[려리렸]|오차|정확|성적|\d{4}\s*년|\d\s*일|(?<![가-힣])[이다]?번?\s*주(?=[\s에]|$)"
MONTH = r"(?:내년\s*|올해\s*)?(?<!\d)(?P<n>1[0-2]|[1-9])\s*월\s*(?:달)?(?:에는|에도|에|엔|은|는|의|달)?"
SPAN = r"(?:앞으로|향후)\s*(?:의\s*)?(?P<k>\d+|[한두세석네넉]|다섯|여섯|일곱|여덟)\s*(?:달|개월)(?:\s*(?:간|동안))?"
NUMBER = {"한": 1, "두": 2, "세": 3, "석": 3, "네": 4, "넉": 4, "다섯": 5, "여섯": 6, "일곱": 7, "여덟": 8}
REST = r"[쓰쓸](?:는|\s*)|얼마(?:나|쯤|정도|로|만큼)?|어느\s*정도|얼마\S*|몇\s*(?:MW|GW|만|메가와트|기가와트)?\S*|많이|적게|[높많]은|날(?:은|이|에)?|언제\S*|며칠\S*|제일|가장|젤|최대\S*|최고\S*|피크\S*|역대|신?기록\S*|평균|하루|한\s*시간|보통|대략|혹시|우리나라|한국|전국|전체|달|값\S*|정도|치|또|더|다시|좀|올해|내년|어때\S*|어떨\S*|알려\S*|궁금\S*|일까\S*|될까\S*|까요|요|에는|에|은|는|이|가|을|를|의"
THAN = r"(?<![가-힣])(?:작년|지난해|전년)(?:\s*(?:이맘때|같은\s*(?:달|때|철)|이\s*때))?\s*(?:보다|대비|에\s*비해)(?:는|도)?"
CREDIT = "출처: 한국전력거래소(전력수요), 기상청(지난 날씨)"
ASKS = ["올겨울 전기 최대 얼마나 될까?", "다음 달 전기 얼마나 쓸까?", "올여름 최대전력 기록 깰까?"]


def _when(q, today, d):
    """(고른 기간들, 그 말을 뺀 질문). 이 모듈이 답할 기간이 아니면 None."""
    by = {p["기간"]: p for p in d["기간"]}
    months = sorted(k for k in by if re.fullmatch(r"\d{4}-\d\d", k))
    terms = [k for k in by if k not in months]
    if m := re.search(SPAN, q):
        k = NUMBER.get(m["k"]) or int(m["k"])
        return (months[:k], q.replace(m[0], " ")) if 2 <= k <= len(months) else None
    if m := re.search(r"(?:이번|올해?|오는|다가오는|내년|다음)\s*(여름|겨울)(?:철)?(?:에는|에|엔|은|는|의)?", q):
        got = [k for k in terms if k.endswith(m[1])]
        if re.match("내년", m[0]) and m[1] == "여름":
            got = [k for k in got if k.startswith(f"{today.year + 1}")]
        return (got[:1], q.replace(m[0], " ")) if got else None
    if m := re.search(r"(?:이번\s*달|이달)(?:에는|에|엔|은|는|의)?|(?:다음\s*달|내달)(?:에는|에|엔|은|는|의)?", q):
        k = months.index(f"{today:%Y-%m}") + (m[0][0] in "다내") if f"{today:%Y-%m}" in months else None
        return ([months[k]], q.replace(m[0], " ")) if k is not None and k < len(months) else None
    if m := re.search(MONTH, q):
        year = today.year + 1 if m[0].startswith("내년") else today.year if m[0].startswith("올해") else None
        got = [k for k in months if int(k[5:]) == int(m["n"]) and year in (None, int(k[:4]))]
        return (got, q.replace(m[0], " ")) if got and len(re.findall(r"\d\s*월", q)) == 1 else None
    return (terms, q) if re.search(RECORD, q) else None


def _mw(v):
    return f"{round(v, -2):,.0f}"


def _name(k, today):
    if "년 겨울" in k or "년 여름" in k:
        return "이번 겨울" if "겨울" in k and today.month in (12, 1, 2) else "올여름" if k == f"{today.year}년 여름" else k
    y, m = int(k[:4]), int(k[5:])
    return f"{'' if y == today.year else f'{y}년 '}{m}월"


def _period(d, k):
    return {p["값"]: p for p in d["기간"] if p["기간"] == k}


def _top(p):
    return f"{_mw(p['예측'])}MW쯤일 것으로 예상합니다. 열에 여덟은 {_mw(p['아래'])}~{_mw(p['위'])}MW 사이에 듭니다."


def _than(p, name, asked=False):
    """지난해의 같은 달과 견준 말. 물었는데 견줄 값이 없으면 없다고 밝힌다."""
    if not p.get("지난해"):
        return f" 지난해 {name}은 빠진 날이 많아 견주지 못합니다." if asked else ""
    gap = (p["예측"] / p["지난해"] - 1) * 100
    return f" 지난해 {name}({_mw(p['지난해'])}MW)" + ("과 비슷합니다." if abs(gap) < 1 else f"보다 {abs(gap):.0f}% {'많습니다' if gap > 0 else '적습니다'}.")


def _chance(d, p):
    day, top = d["역대"]
    y, m, dd = map(int, day.split("-"))
    c = p["역대 최고를 넘을 확률(%)"]
    return f"{d['첫해']}년부터의 최고인 {top:,}MW({y}년 {m}월 {dd}일)를 넘을 확률은 " + ("1%가 안 됩니다." if c < 1 else f"{c:.0f}%로 봅니다.")


def _which(p):
    """철 가운데 어느 달에 가장 많이 쓸지."""
    got = sorted(((int(c), int(m)) for m, c in (x.split(":") for x in (p.get("가장 높을 달(%)") or "").split())), reverse=True)
    return f" 가장 많이 쓰는 때가 {got[0][1]}월에 나올 확률이 {got[0][0]}%, {got[1][1]}월에 나올 확률이 {got[1][0]}%입니다." if len(got) > 1 else ""


def reply(question, data, today):
    q = words.spell(question)
    q, than = re.subn(THAN, " ", q)  # 「작년보다 늘까?」는 답에 늘 함께 적는 견줌이다
    if data.live is None or not re.search(r"전기|전력|수요|부하", q) or re.search(NOT, q) or not re.search(WILL, q) and not re.search(r"다음\s*달|내달|기록[^?]*(?:까|려나)|(?:최대|얼마|언제)\S*\s*일까|쓸\s*(?:날|때)(?:은|이|는|가)?\s*언제", q):
        return None
    if not re.search(rf"{SPAN}|{MONTH}|여름|겨울|이번\s*달|이달|다음\s*달|내달|{RECORD}", q):
        return None
    if re.search(r"봄|가을|올해|내년(?!\s*여름|\s*\d)|온도|기온|날씨|덥|더[울워]|춥|추[울워]", q) and not re.search(r"올해\s*(?:여름|겨울|\d)", q):
        return None
    d = data.live.get(SHEET)
    got = d and d.get("기간") and _when(q, today, d)
    if not got or not got[0]:
        return None
    keys, rest = got
    for pattern in (WILL, POWER, REST):
        rest = re.sub(rf"(?<![가-힣])(?:{pattern})(?=[\s?.!]|$)", " ", rest)
    if re.search(r"[가-힣A-Za-z]{2}|\d", rest):
        return None
    top, when = bool(re.search(TOP, q)) and not re.search(r"평균", q), bool(re.search(r"언제|며칠", q))
    w, lines = d["잰 것"], []
    term = all("년" in k for k in keys)
    if term:
        parts = []
        for k in keys[:1] if not re.search(RECORD, q) or re.search("여름|겨울", q) else keys:
            p, name = _period(d, k)["최대"], _name(k, today)
            say = f"{name}에 전기를 가장 많이 쓰는 한 시간은 {_top(p)}"
            seen = data.demand.dropna()
            seen = seen[(seen.index >= p["첫날"]) & (seen.index < f"{today}")]
            if len(seen):
                at = seen.idxmax()
                say += f" 지금까지는 {at.month}월 {at.day}일 {at.hour}시의 {seen.max():,.0f}MW가 가장 많습니다."
            if not top and not re.search(RECORD, q):  # 얼마나 쓸지만 물었으면 평균을 먼저 말한다
                mean = _period(d, k)["평균"]
                say = f"{name}에는 전기를 시간마다 평균 {_mw(mean['예측'])}MW쯤 쓸 것으로 예상합니다.{_than(mean, '같은 철', than)} " + say.replace(f"{name}에 전기를 ", "", 1)
            parts.append(f"{_chance(d, p)} {say}" if re.search(RECORD, q) else f"{name}에 전기를{_which(p).replace(' 전기를', '')} 어느 날일지는 두 주보다 앞서 알 수 없습니다. {say.replace(f'{name}에 전기를 ', '', 1)}" if when and _which(p) else f"{say}{_which(p)} {_chance(d, p)}")
        text = " ".join(parts)
        months = [f"{k}" for k in (x["기간"] for x in d["기간"] if x["값"] == "최대") if re.fullmatch(r"\d{4}-\d\d", k) and _period(d, keys[0])["최대"]["첫날"][:7] <= k <= _period(d, keys[0])["최대"]["끝날"][:7]]
    elif len(keys) == 1:
        p, name = _period(d, keys[0]), _name(keys[0], today)
        month = f"{int(keys[0][5:])}월"
        mean = f"시간마다 평균 {_top(p['평균'])}"
        text = (f"{name}에 전기를 가장 많이 쓰는 한 시간은 {_top(p['최대'])}{_than(p['최대'], month, than)} 한 달 평균은 {_mw(p['평균']['예측'])}MW쯤입니다." if top or when else
                f"{name}에는 전기를 {mean.replace('쯤일 것으로', '쯤 쓸 것으로')}{_than(p['평균'], month, than)} 가장 많이 쓰는 한 시간은 {_mw(p['최대']['예측'])}MW쯤입니다.")
        text += " 어느 날일지는 두 주보다 앞서 알 수 없습니다. 겨울에는 추운 평일 아침, 여름에는 더운 평일 저녁 무렵에 가장 많이 씁니다." if when else ""
        text += f" {_chance(d, p['최대'])}" if re.search(RECORD, q) else ""
        months = [x["기간"] for x in d["기간"] if x["값"] == "최대" and re.fullmatch(r"\d{4}-\d\d", x["기간"])][:6]
    else:
        kind = "최대" if top else "평균"
        most, least = (f(keys, key=lambda k: _period(d, k)[kind]["예측"]) for f in (max, min))
        text = (f"{_name(keys[0], today)}부터 {_name(keys[-1], today)}까지는 {_name(most, today)}에 전기를 가장 많이 쓸 것으로 예상합니다. {'가장 많이 쓰는 한 시간이' if top else '시간마다 평균'} {_mw(_period(d, most)[kind]['예측'])}MW쯤입니다. "
                f"가장 적은 달은 {_name(least, today)}로 {_mw(_period(d, least)[kind]['예측'])}MW쯤입니다.")
        months = keys
    if len(months) > 1:
        lines = ["| 달 | 평균(MW) | 가장 많이 쓰는 한 시간(MW) |", "| --- | --- | --- |"] + [f"| {_name(k, today)} | {_mw(_period(d, k)['평균']['예측'])} | {_mw(_period(d, k)['최대']['예측'])} ({_mw(_period(d, k)['최대']['아래'])}~{_mw(_period(d, k)['최대']['위'])}) |" for k in months] + [""]
    lines += ["- 두 주보다 먼 날의 날씨는 알 수 없습니다. 지난 해들의 날씨가 다시 온다고 치고 여러 번 셈한 것과 지난 해의 값을 섞은 예상입니다.",
              f"- 2023년부터 달마다 시험했을 때 한 달의 최대는 평균 {w['최대']['오차율(%) 달']:.1f}%, 한 달 평균은 {w['평균']['오차율(%) 달']:.1f}% 빗나갔습니다. 지난 해 값으로 짐작하면 {w['최대']['지난 해라면(%) 달']:.1f}%와 {w['평균']['지난 해라면(%) 달']:.1f}%라, 크게 낫지는 않습니다."]
    x = [k for k in months] or keys
    chart = {"꼴": "막대", "제목": "달마다 가장 많이 쓰는 한 시간(예상)" if top or term or when else "달마다 평균 전력수요(예상)", "단위": "MW", "x": [f"{int(k[5:])}월" for k in x],
             "값": [{"이름": "예상", "y": [round(_period(d, k)["최대" if top or term or when else "평균"]["예측"], -2) for k in x]}]}
    return {"됨": True, "답": text, "읽은 뜻": f"{' · '.join(_name(k, today) for k in keys)} 전력수요 예상", "메모": [CREDIT], "줄": lines, "그래프": [chart] if len(x) > 1 else [], "예시": [a for a in ASKS if a != question]}
