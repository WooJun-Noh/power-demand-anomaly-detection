"""「모레 도매가격 얼마야?」 「다음 주 전력가격 오를까?」 「이번 주말 도매가격 쌀까?」 — 모레부터 엿새 뒤까지의 도매가격(SMP).

예상은 part4_forecast/price_week.py가 날마다 오전 9시 뒤에 내는 ask/price_week.json의 것이고, 물을 때 받는다(live.Missing).
내일만 묻거나 지난 값을 묻는 말이면 None을 돌려준다(analyses.price_forecast · price가 답한다). 아는 말만으로 된 질문에만 나선다.
"""

import re
from datetime import date, timedelta

from . import hours, words

SHEET = "ask/price_week.json"
PRICE = r"(?:전력|전기)?\s*도매\s*(?:가격|요금|값|시세|전기\s*값)|전력\s*(?:시장\s*)?가격|SMP|smp|계통\s*한계\s*가격"
NOT = r"어제|그제|지난|작년|재작년|[했었았였왔]|주가|주식|제주|발전|태양|원전|석탄|가스|수요|사용량|맞[아았히혀췄]|틀[려리렸]|오차|정확|관계|영향|왜|까닭|이유|올해|내년|\d{4}\s*년|(?:다음|이번|이)\s*달|내달|개월"
DAY = r"내일\s*모레|모레|글피|(?:사흘|나흘|닷새|엿새|\d+\s*일)\s*(?:뒤|후)"
SPAN = r"다음\s*주\s*주\s*말|다음\s*주\s*말|다음\s*주(?:말)?|내주|이번\s*주\s*말|주말|이번\s*주|일주일(?:\s*(?:동안|간|치))?|앞으로|며칠(?:\s*(?:동안|간|뒤))?|향후|당분간|한\s*주"
NAMED = {"내일모레": 2, "모레": 2, "글피": 3, "사흘": 3, "나흘": 4, "닷새": 5, "엿새": 6}
WEEK = "월화수목금토일"
WEEKDAY = rf"([{WEEK}])요일"
DATE = r"(?<!\d)(1[0-2]|[1-9])\s*월\s*(\d{1,2})\s*일"
REST = (r"육지|평균|하루|얼마\S*|몇\s*(?:원|시)\S*|언제\S*|제일|가장|젤|예상\S*|예측\S*|전망\S*|오[를르]\S*|내[릴리려]\S*|떨어[질지]\S*|[싸쌀싼비]\S*|높\S*|낮\S*|어때\S*|어떨\S*|어떻게\S*|될\S*|돼\S*|되\S*|알려\S*|궁금\S*"
        r"|보다|시간\S*|시각\S*|때\S*|날\S*|까지|부터|쯤|정도|대략|혹시|더|좀|은|는|이|가|을|를|의|에|에는|엔|도|요|야|일까\S*|변화|흐름|추이|시세|가격|값")
CREDIT = "출처: 한국전력거래소(도매가격)"
ASKS = ["모레 도매가격 얼마야?", "이번 주말 도매가격 쌀까?", "내일 도매가격 예측은?"]


def _when(q, today):
    """질문이 말한 날들. 앞날이 아니거나 내일뿐이면 None."""
    after = lambda n: today + timedelta(days=n)  # noqa: E731
    monday, next_week = after(-today.weekday()), bool(re.search(r"다음\s*주|내주", q))
    if found := re.findall(DATE, q):
        out = []
        for m, d in found:
            try:
                got = date(today.year, int(m), int(d))
                out.append(got if got >= today - timedelta(days=180) else got.replace(year=today.year + 1))
            except ValueError:
                return None
        return sorted(out)
    if found := re.findall(WEEKDAY, q):
        if re.search(r"요일(?:이|에|은|에는)?\s*(?:원래|항상|늘|보통|대체로|제일|가장|더|좀\s*더)\s*(?:더\s*)?(?:도매\s*가격\s*)?[비싸싼쌀]\S*", q) and not next_week and not re.search(r"까(?=$|[\s?.!요])|예상|예측|전망|이번\s*주|오는", q):  # 「월요일이 더 비싸?」는 늘 그런지를 물은 것
            return None
        if len(found) > 1 and not next_week and not re.search(r"까(?=$|[\s?.!요])|예상|예측|전망|이번\s*주", q):  # 「금요일이 토요일보다 비싸?」는 지난 값으로 견준다
            return None
        return sorted(monday + timedelta(days=WEEK.index(w) + 7) if next_week else after((WEEK.index(w) - today.weekday()) % 7) for w in found)
    if m := re.search(DAY, q):
        if re.match(r"\s*까지", q[m.end():]):  # 「엿새 뒤까지」
            return [after(n) for n in range(1, 7)]
        name = re.sub(r"\s*(?:뒤|후)$|\s", "", m[0])
        return [after(NAMED[name] if name in NAMED else int(re.match(r"\d+", name)[0]))]
    if "말" in (m[0] if (m := re.search(SPAN, q)) else ""):
        return [d for n in (5, 6) if (d := monday + timedelta(days=n + 7 * next_week)) >= today]
    if not m or re.search(r"이번\s*주", m[0]) and not re.search(r"까(?=$|[\s?.!요])|예상|예측|전망|앞으로", q):  # 「이번 주 언제 제일 싸?」는 지난 날의 실제 값으로 답한다
        return None
    return [monday + timedelta(days=n + 7) for n in range(7)] if next_week else [after(n) for n in range(1, 7 if not re.search(r"이번\s*주", m[0]) else 7 - today.weekday())]


def _name(d):
    return f"{d.month}월 {d.day}일({WEEK[d.weekday()]})"


def _wide(v):
    return f" 열에 여덟은 {v['아래']:.0f}~{v['위']:.0f}원 사이에 듭니다." if "아래" in v else ""


def _than(v, other, name):
    gap = round(v) - round(other)
    return f"{name}({other:.0f}원)" + ("과 비슷합니다." if abs(gap) < max(3, other * .03) else f"보다 {abs(gap):.0f}원 {'비쌉니다' if gap > 0 else '쌉니다'}.")


def _hours(v):
    """가장 비싼 때와 싼 때."""
    top, low = (f(range(24), key=v["시각"].__getitem__) for f in (max, min))
    return f"{top}시에 {v['시각'][top]:.0f}원쯤으로 가장 비싸고, {low}시에 {v['시각'][low]:.0f}원쯤으로 가장 쌀 것으로 예상합니다."


def _today(data, today):
    """오늘 스물네 시간의 실제 값이 다 들어왔으면 그 평균."""
    s = data.smp["SMP"].dropna() if "SMP" in getattr(data, "smp", ()) else []
    s = s[s.index.date == today] if len(s) else s
    return float(s.mean()) if len(s) == 24 else None


def reply(question, data, today):
    q = words.spell(question)
    if data.live is None or not re.search(PRICE, q) or re.search(NOT, q):
        return None
    at = re.search(hours.OCLOCK, q)
    hour = hours.of_day(at) if at else None
    q = f"{q[:at.start()]} {q[at.end():]}" if hour is not None else q
    days, early = _when(q, today), ""
    if not days and re.search(r"내일(?!\s*모레)", q) and len(model := getattr(data, "price_model", ())) and model.index.max().date() <= today:  # 시각마다의 내일 예측은 오늘 오전에 나온다
        days, early = [today + timedelta(days=1)], "내일만 따로 낸 자세한 예측은 오늘 오전에 나와, 그때까지는 엿새 앞까지 본 예측으로 답합니다. "
    elif not days or max(days) <= today + timedelta(days=1) and len(days) < 2 or min(days) <= today and len(days) == 1:
        return None
    rest = q
    for p in (PRICE, DATE, WEEKDAY, DAY, SPAN, r"내일|오늘", REST):
        rest = re.sub(rf"(?<![가-힣]){p}" if p in (DAY, SPAN) else rf"(?<![가-힣])(?:{p})(?=[\s?.!]|$)" if p == REST else p, " ", rest)
    rest = re.sub(rf"(?<![가-힣])(?:{REST})(?=[\s?.!]|$)", " ", rest)
    if re.search(r"[가-힣A-Za-z]{2}|\d", rest):
        return None
    s = data.live.get(SHEET)
    have = {date.fromisoformat(k): v for k, v in (s or {}).get("날", {}).items() if k > f"{today}"}
    if not have:
        return None
    got, front = [d for d in days if d in have], early
    if early and not got:
        return None
    if not got:
        front, got = f"도매가격은 엿새 뒤까지만 예측합니다. {_name(max(have))}까지의 예측으로 답합니다. ", sorted(have)
    elif len(got) < len([d for d in days if d > today]):
        front = f"도매가격은 {_name(max(have))}까지만 예측해 그때까지로 답합니다. "
    lines, week = [], s["이레"]
    if len(got) == 1:
        d, v = got[0], have[got[0]]
        next_day = have.get(today + timedelta(days=1))
        than = _than(v["평균"], next_day["평균"], "내일의 예측") if next_day and d != today + timedelta(days=1) and re.search(r"내일(?!\s*모레)", q) else _than(v["평균"], now_, "오늘의 실제 값") if re.search(r"오늘", q) and (now_ := _today(data, today)) else _than(v["평균"], week, "최근 이레의 평균")
        front += f"{_name(d)} {hour}시에서 {hour + 1}시 사이의 도매가격(SMP)은 {v['시각'][hour]:.0f}원/kWh쯤일 것으로 예상합니다. " if hour is not None else ""
        text = f"{front}{'하루로는' if hour is not None else f'{_name(d)}의 도매가격(SMP)은'} 평균 {v['평균']:.0f}원/kWh쯤일 것으로 예상합니다. {than}{_wide(v)} {_hours(v)}"
        if hour is None and re.search(r"몇\s*시|언제|시간", q):  # 「내일 도매가격 몇 시에 제일 싸?」
            text = f"{front}{_name(d)}의 도매가격(SMP)은 {_hours(v)} 평균은 {v['평균']:.0f}원/kWh쯤입니다. {than}{_wide(v)}"
        chart = {"꼴": "선", "제목": f"{_name(d)} 시각마다 도매가격(예상)", "단위": "원/kWh", "x": [f"{h}시" for h in range(24)], "값": [{"이름": "예상", "y": v["시각"]}]}
    else:
        top, low = (f(got, key=lambda d: have[d]["평균"]) for f in (max, min))
        mean = sum(have[d]["평균"] for d in got) / len(got)
        text = (f"{front}{_name(got[0])}부터 {_name(got[-1])}까지 도매가격(SMP)은 평균 {mean:.0f}원/kWh쯤일 것으로 예상합니다. {_than(mean, week, '최근 이레의 평균')} "
                f"가장 싼 날은 {_name(low)}로 {have[low]['평균']:.0f}원쯤, 가장 비싼 날은 {_name(top)}로 {have[top]['평균']:.0f}원쯤입니다.")
        lines = ["| 날 | 하루 평균(원/kWh) | 열에 여덟이 드는 범위 | 가장 싼 때 |", "| --- | --- | --- | --- |"]
        for d in got:
            v = have[d]
            low_at = min(range(24), key=v["시각"].__getitem__)
            lines.append(f"| {_name(d)} | {v['평균']:.0f} | " + (f"{v['아래']:.0f}~{v['위']:.0f}" if "아래" in v else "") + f" | {low_at}시 |")
        lines.append("")
        chart = {"꼴": "막대", "제목": "하루 평균 도매가격(예상)", "단위": "원/kWh", "x": [f"{d.month}/{d.day}" for d in got], "값": [{"이름": "예상", "y": [have[d]["평균"] for d in got]}]}
    w = s["잰 것"]
    mean_of = lambda c: sum(v[c] for v in w.values()) / len(w)  # noqa: E731
    lines += [f"- 지난 두 해로 시험했을 때 시각마다 평균 {mean_of('오차'):.0f}원 빗나갔습니다. 지난주 값으로 짐작하면 {mean_of('지난주라면'):.0f}원, 최근 비슷한 날로 짐작하면 {mean_of('비슷한 날이라면'):.0f}원입니다.",
              "- 2026년 가을에는 더 크게 빗나가 단순한 짐작보다 낫지 않았습니다. 0원 가까이 갑자기 떨어지는 시간은 잘 못 맞힙니다.",
              f"- {s['만든 시각']}에 AI가 만든 예상입니다."]
    return {"됨": True, "답": text, "읽은 뜻": f"{got[0]}~{got[-1]} 도매가격 예상" if len(got) > 1 else f"{got[0]} 도매가격 예상", "메모": [CREDIT], "줄": lines, "그래프": [chart], "예시": [a for a in ASKS if a != question]}
