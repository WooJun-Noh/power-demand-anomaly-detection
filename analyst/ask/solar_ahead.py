"""「내일 태양광 많이 나올까?」 「태양광 예측 잘 맞아?」에 답한다.

예상은 part4_forecast/solar.py가 날마다 밤 10시 뒤에 내는 ask/solar.json의 것이고, 물을 때 받는다(live.Missing). 가장 최근 밤에 만든 것에서 엿새 뒤까지 있다.
지난 발전량은 fuel.py가 답하므로, 앞날이나 예측을 묻는 말이 아니면 None을 돌려준다.
"""

import re
from datetime import timedelta

from . import hours

SHEET = "ask/solar.json"
SUN = r"태양광|태양\s*발전|햇빛\s*발전|솔라"
OTHER = r"주가|주식|종목|설치|수익|요금|보조금|패널|가격|도매|SMP|smp|수요|풍력|원전|원자력|석탄|가스|때문|영향|관계"
WILL = r"예상|예측|전망|까(?:요)?(?=$|[\s?.!])|나올|나와|될|만들\s*수|얼마나\s*(?:돼|되)|어때|어떨"
TODAY = r"예상|예측|전망|(?:나올|될|할|많을|적을|낼|만들|생산할|발전할)까|나올|될"
FAR = r"모레|글피|다음|내주|내달|내년|주말|이번\s*주|올해|앞으로|(?:사흘|나흘|닷새|엿새|이레|열흘|\d+\s*(?:일|주|달|개월|년))\s*(?:뒤|후)|[월화수목금토일]요일"
NAMED = {"내일모레": 2, "모레": 2, "글피": 3, "사흘": 3, "나흘": 4, "닷새": 5, "엿새": 6}
WEEK = "월화수목금토일"
RIGHT = r"잘\s*맞|맞[아았히혀춰췄]|정확|틀[려렸리]|빗나|오차|믿을|성적|점수"
CREDIT = "출처: 한국전력거래소(발전량), 미국 해양대기청과 유럽중기예보센터(ECMWF, CC BY 4.0, AI 날씨 모델 AIFS 포함)의 예보"
ASKS = ["내일 태양광 많이 나올까?", "이번 주 태양광 예상", "태양광 예측 잘 맞아?", "태양광 해마다 늘고 있어?"]


def _out(text, read, lines=(), charts=()):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [CREDIT], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def _how(w):
    """얼마나 맞는지 한 문장."""
    return (f"지난 {w['날 수']:.0f}일을 미리 예측한 것처럼 다시 재 보니 하루 발전량이 평균 {w['하루 빗나감']:.0f}% 빗나갔습니다. "
            f"최근 이레 평균으로 짐작하면 {w['이레 빗나감']:.0f}% 빗나갑니다.")


def _r(v):
    return round(v, -2)


def _than(d):
    """요즘 평균과 견준 말. 며칠 뒤 것은 네 주 평균과 견준다."""
    name, base = ("최근 네 주", d["네 주"]) if "네 주" in d else ("최근 이레", d["이레"])
    pct = (d["하루"] / base - 1) * 100 if base else 0
    return f"{name} 평균({_r(base):,}MWh)" + ("과 비슷합니다" if abs(pct) < 5 else f"보다 {abs(pct):.0f}% {'많습니다' if pct > 0 else '적습니다'}")


def _made(d):
    return f"- {d['만든 시각'][:16]}에 햇빛 예보 {d['예보 수']}개를 섞어 AI가 만든 예상입니다."


ONLY = "- 전력시장에 들어온 태양광만 셉니다. 집이나 공장에서 바로 쓰는 것은 들어 있지 않습니다."


PARTS = {"아침": (6, 9), "오전": (5, 12), "점심": (11, 14), "오후": (12, 20), "저녁": (18, 21), "새벽": (0, 6), "밤": (20, 24)}


def _hour(s, day, name, q, front):
    """「내일 낮 12시 태양광 몇 MW야?」 「내일 오후에 얼마나 나와?」. 하루의 때를 묻지 않았으면 None."""
    d, m = s["날"][f"{day}"], re.search(hours.OCLOCK, q)
    h = hours.of_day(m) if m else None
    part = None if m else re.search(r"아침|오전|점심|오후|저녁|새벽|(?<![가-힣])밤(?=에|\s)", q)
    if h is None and not part:
        return None
    day_said = f"{name}({day.month}월 {day.day}일)"
    if part:
        a, b = PARTS[part[0]]
        v, share = sum(d["예상"][a:b]), sum(d["예상"][a:b]) / max(sum(d["예상"]), 1) * 100
        text = f"{day_said} {part[0]}({a}~{b}시) 태양광은 " + (f"{_r(v):,}MWh쯤 나올 것으로 예상합니다. 그날 하루 {_r(d['하루']):,}MWh의 {share:.0f}%입니다." if v >= 50 else "거의 나오지 않을 것으로 예상합니다.")
    else:
        v = d["예상"][h]
        text = f"{day_said} {h}시에서 {h + 1}시 사이의 태양광은 " + (f"평균 {round(v, -1):,}MW쯤으로 예상합니다." if v >= 5 else "거의 나오지 않을 것으로 예상합니다.")
        if v >= 5 and "시각 위" in d:
            text += f" 열에 아홉은 {d['시각 아래'][h]:,}~{d['시각 위'][h]:,}MW 안에 듭니다."
        text += f" 하루로는 {_r(d['하루']):,}MWh쯤입니다."
    chart = {"꼴": "막대", "제목": f"{name} 태양광 예상", "단위": "MW", "x": [f"{x}시" for x in range(5, 21)], "값": [{"이름": "예상", "y": d["예상"][5:21]}]}
    return _out(front + text, f"{day} {f'{h}시' if h is not None else part[0]} 태양광 발전량 예상", [ONLY, _made(d)], [chart])


def _day(s, day, name, front="", q=""):
    if r := _hour(s, day, name, q, front):
        return r
    d = s["날"][f"{day}"]
    top = max(range(24), key=d["예상"].__getitem__)
    text = (f"{front}{name}({day.month}월 {day.day}일) 태양광은 하루 {_r(d['하루']):,}MWh쯤 나올 것으로 예상합니다. {_than(d)}. "
            f"{top}시에서 {top + 1}시 사이에 평균 {round(d['예상'][top], -1):,}MW로 가장 많습니다. 열에 아홉은 " + (f"{_r(d['아래']):,}~{_r(d['위']):,}MWh 안에 듭니다." if d["아래"] >= 500 else f"{_r(d['위']):,}MWh를 넘지 않습니다."))
    how = f"미리 이만큼 앞서 낸 예상은 하루 발전량이 평균 {d['빗나감']:.0f}% 빗나갔습니다." if "빗나감" in d else _how(s["잰 것"])
    chart = {"꼴": "막대", "제목": f"{name} 태양광 예상", "단위": "MW", "x": [f"{h}시" for h in range(5, 21)], "값": [{"이름": "예상", "y": d["예상"][5:21]}]}
    return _out(text, f"{day} 태양광 발전량 예상", [ONLY, f"- {how}", _made(d)], [chart])


def _against(s, q, data, today):
    """「오늘 태양광 어제보다 많이 나올까」 「내일 태양광 오늘보다 적을까」. 하루치를 나란히 견준다. 어제 것은 실제 값이고, 아직 안 들어왔으면 들어온 마지막 날과 견준다."""
    ahead = re.search(r"내일(?!\s*모레)", q) and re.search(r"오늘", q)
    if re.search(r"모레|글피|그제|시간|\d\s*시|몇\s*시|아침|오전|오후", q) or not (ahead or re.search(r"오늘", q) and re.search(r"어제", q)):
        return None
    day = today + timedelta(days=1) if ahead else today
    have, name = s["날"], "내일" if ahead else "오늘"
    if f"{day}" not in have:
        return None
    new, front = have[f"{day}"]["하루"], ""
    if ahead:
        if f"{today}" not in have:
            return None
        old, base, was = have[f"{today}"]["하루"], "오늘", f"오늘 예상은 {_r(have[f'{today}']['하루']):,}MWh입니다"
    else:
        gen = data.gen["태양광"].dropna() if "태양광" in getattr(data.gen, "columns", ()) else ()
        last = gen.index[-1].date() if len(gen) else None
        if last is None or last >= today or (today - last).days > 4:
            return None
        old, late = float(gen[gen.index.normalize() == gen.index[-1].normalize()].mean()) * 24, (today - last).days > 1
        base = f"{last.month}월 {last.day}일" if late else "어제"
        front = f"어제 발전량은 아직 들어오지 않아 {base}과 비교했습니다. " if late else ""
        was = f"{base}{"" if base == "어제" else "에는"} {_r(old):,.0f}MWh가 나왔습니다"
    pct = (new / old - 1) * 100 if old else 0
    how = "비슷하게" if abs(pct) < 5 else "많이" if pct > 0 else "적게"
    near = f"{base}{'과' if (ord(base[-1]) - 0xAC00) % 28 else '와'}" if how == "비슷하게" else f"{base}보다"
    r = _day(s, day, name)
    times = f"{base}의 {new / old:.1f}배" if old and new > old * 2 else f"{abs(pct):.0f}% {'많습니다' if pct > 0 else '적습니다'}"
    text = f"{name} 태양광은 {near} {how} 나올 것으로 예상합니다. {name} 예상은 하루 {_r(new):,}MWh쯤이고, {was}. " + ("" if how == "비슷하게" else f"{name}이 {times}{'입니다' if '배' in times else ''}. ") + front
    return r | {"답": text + r["답"][r["답"].index("최근"):], "읽은 뜻": f"{name}과 {base}의 태양광 발전량"}


def _days(s, days, front=""):
    """여러 날을 나란히."""
    got = {d: s["날"][f"{d}"] for d in days}
    label = lambda d: f"{d.month}월 {d.day}일({WEEK[d.weekday()]})"  # noqa: E731
    most, least = (f(got, key=lambda d: got[d]["하루"]) for f in (max, min))
    text = (f"{front}{label(days[0])}부터 {label(days[-1])}까지 태양광은 {label(most)}에 하루 {_r(got[most]['하루']):,}MWh쯤으로 가장 많고, "
            f"{label(least)}에 {_r(got[least]['하루']):,}MWh쯤으로 가장 적을 것으로 예상합니다. 뒤로 갈수록 더 빗나갑니다.")
    lines = ["| 날 | 하루 예상(MWh) | 열에 아홉이 드는 범위 |", "| --- | --- | --- |"] + [f"| {label(d)} | {_r(v['하루']):,} | {_r(v['아래']):,}~{_r(v['위']):,} |" for d, v in got.items()]
    chart = {"꼴": "막대", "제목": "하루 태양광 예상", "단위": "MWh", "x": [f"{d.month}/{d.day}" for d in got], "값": [{"이름": "예상", "y": [_r(v["하루"]) for v in got.values()]}]}
    return _out(text, f"{days[0]}~{days[-1]} 태양광 발전량 예상", [*lines, "", ONLY, _made(got[days[-1]])], [chart])


def _when(q, today):
    """질문이 말한 날들. 여러 날이면 목록, 하루면 (날, 부르는 말), 엿새보다 멀면 None."""
    if m := re.search(r"내일\s*모레|모레|글피|(?:사흘|나흘|닷새|엿새)(?=\s*(?:뒤|후))", q):
        name = m[0].replace(" ", "")
        return today + timedelta(days=NAMED[name]), "모레" if NAMED[name] == 2 else name if name == "글피" else f"{name} 뒤"
    if m := re.search(r"(\d+)\s*일\s*(?:뒤|후)", q):
        return (today + timedelta(days=int(m[1])), f"{m[1]}일 뒤") if 0 < int(m[1]) <= 6 else None
    if re.search(r"다음|내주|내달|내년|올해|달|개월|년|열흘|이레", q):
        return None
    if m := re.search(r"([월화수목금토일])요일", q):
        return today + timedelta(days=(WEEK.index(m[1]) - today.weekday()) % 7), f"{m[0]}"
    if "주말" in q:
        first = today + timedelta(days=(5 - today.weekday()) % 7 if today.weekday() < 6 else 0)
        return [first, first + timedelta(days=1)] if first.weekday() == 5 else [first]
    return [today + timedelta(days=k) for k in range(0 if "오늘" in q else 1, 7)]


def _right(s):
    w, n = s["잰 것"], s["채점"]
    text = _how(w) + f" 하루 스물네 시간을 평균하면 시간마다 {w['오차']:.0f}MW 빗나갔고, 최근 네 주의 발전량을 햇빛 예보만큼 늘리고 줄인 셈({w['비례 오차']:.0f}MW)보다 나았습니다."
    if n["날 수"]:
        text += f" 실제로 전날 밤에 내놓은 예상은 {n['날 수']}일을 채점했고 평균 {n['모델']}MW 빗나갔습니다."
        if n["날 수"] < 14:
            text += " 아직 며칠뿐이라 잘 맞는지 판단하기는 이릅니다."
    else:
        text += " 전날 밤에 내놓은 예상의 채점은 이제 쌓이기 시작했습니다."
    return _out(text, "태양광 발전량 예측이 맞은 정도")


def reply(question, data, today):
    q = question
    if not re.search(SUN, q) or re.search(OTHER, q) or data.live is None:
        return None
    right = re.search(RIGHT, q) and re.search(r"예측|예상|전망|AI|모델", q)
    far, tomorrow = re.search(r"모레|글피", q) or re.search(FAR, q) and re.search(WILL, q), re.search(r"내일", q)
    now = re.search(r"오늘", q) and re.search(TODAY, q)
    if not (right or far or tomorrow or now or re.search(r"예측|예상|전망", q)) or re.search(r"어제|그제|지난|작년", re.sub(r"어제(?=\S*보다)", "", q) if now else q):
        return None
    s = data.live.get(SHEET)
    if not s or not s.get("날"):
        return _no("태양광 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    if right:
        return _right(s)
    if r := _against(s, q, data, today):
        return r
    if re.search(r"어제", q):
        return None
    next_day, have = today + timedelta(days=1), s["날"]
    if now and not tomorrow and not far:
        return _day(s, today, "오늘", q=q) if f"{today}" in have else _no("오늘 태양광 예상은 만들어지지 않았습니다. 예상은 날마다 밤 10시가 지나면 다음 날 것부터 나옵니다.")
    front = ""
    if far and not re.search(r"내일(?!\s*모레)", q):
        when = _when(q, today)
        if when is None:
            front, when = "태양광은 엿새 뒤까지만 예상합니다. ", [today + timedelta(days=k) for k in range(1, 7)]
        if isinstance(when, tuple) and f"{when[0]}" in have:
            return _day(s, *when, q=q)
        days = [d for d in when if f"{d}" in have] if isinstance(when, list) else []
        if len(days) > 1:
            return _days(s, days, front)
        front = front or "말씀하신 날의 태양광 예상은 아직 없습니다. "
    if f"{next_day}" in have:
        return _day(s, next_day, "내일", front, q)
    wait = front + "내일 태양광 예상은 오늘 밤 10시가 지나면 나옵니다. "
    return _day(s, today, "오늘", wait + "먼저 오늘 것을 알려 드립니다. ", q) if f"{today}" in have else _no(wait.strip())
