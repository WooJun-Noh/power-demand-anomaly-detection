"""「오늘 전기 언제 쓰면 깨끗해?」 「내일 석탄 발전 많이 할까?」에 답한다.

예상은 part4_forecast/gen_mix.py가 날마다 자정 뒤에 내는 ask/gen_mix.json의 것이고(오늘부터 엿새 뒤까지, 그 뒤 두 주 뒤까지는 gen_far.py의 것), 물을 때 받는다(live.Missing).
지난 발전원은 fuel.py가, 태양광의 앞날은 solar_ahead.py가 답하므로 그런 질문에는 None을 돌려준다.
"""

import re
from datetime import timedelta

from . import hours, sky, words
from .easy import oclock

SHEET = "ask/gen_mix.json"
CLEAN = r"깨끗|친환경|탄소|온실|녹색|환경에|화력[^?]*(?:덜|적|낮)|(?:석탄|가스)[^?]*(?:덜|적게|적은|낮은)"
POWER = r"전기|전력|발전|에너지"
USE = r"세탁기|건조기|식기\s*세척기|에어컨|청소기|충전"
WHEN = r"언제|몇\s*시|시간|때|오늘|내일|지금"
FUEL = {"석탄": r"석탄", "가스": r"가스|LNG", "원자력": r"원전|원자력", "비중": r"화력"}
WHAT = r"(?:무엇|뭐|뭘|무얼|어떤\s*(?:걸|것|발전))\s*(?:으로|로)|발전원"
WILL = r"예상|예측|전망|까(?:요)?(?=$|[\s?.!])|될|나올"
OTHER = r"주가|주식|종목|관련주|요금|가격|도매|SMP|smp|(?:가스|석탄|기름)\s*(?:비(?!중|율)|값)|도시\s*가스|전기\s*(?:차|세|료)|공기|미세|설치|보일러|태양광|풍력|공사|배출권"
PAST = r"어제|그제|지난|작년|재작년|올해|해마다|년|이번\s*달|\d+\s*월|계절|보통|평소|요즘|최근"
FAR = r"모레|글피|다음\s*주|이번\s*주|주말(?!마다|에는\s*보통)|요일(?!별|마다|에는\s*보통)|앞으로|(?:" + "|".join(words.COUNTED) + rf"|{words.N})\s*(?:뒤|후)"
ALWAYS = r"(?:주말|요일)(?:에는|에도|에|은|이)?\s[^?]*(?:평일|주중|비[중율])\S*\s*(?:보다|대비)?\s*(?:더\s*|많이\s*)?(?:높|낮|늘|줄|올라|떨어|많|적|커|작)|(?:평일|주중)(?:보다|에\s*비해|이랑|과)"  # 「주말에 원자력 비중 높아져?」는 다가오는 주말이 아니라 늘 그런지를 묻는 말이다
CREDIT = "출처: 한국전력거래소(발전량), 미국 해양대기청의 예보"
ASKS = ["오늘 전기 언제 쓰면 깨끗해?", "내일 석탄 발전 많이 할까?", "내일 태양광 많이 나올까?"]
AWAKE = range(8, 23)  # 밤늦게가 가장 낮은 날에는 깨어 있는 시간의 답도 함께 준다


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def _at(h):
    return oclock(h % 24) if h % 24 else "자정"


def _span(h):
    return f"{_at(h)}부터 {_at(h + 3)}까지"


def _low(v, hours, pick=min):
    """평균이 가장 낮은(높은) 세 시간의 첫 시각과 그 평균."""
    s = {h: sum(v[h:h + 3]) / 3 for h in hours if h + 2 < 24}
    h = pick(s, key=s.get)
    return h, s[h]


def _wide(v, h, a):
    """「(51~59%)」. 열에 아홉이 드는 범위. 예전 파일에는 폭이 없다."""
    if "폭" not in v:
        return ""
    w = sum(v["폭"][h:h + 3]) / 3
    return f"({max(a - w, 0):.0f}~{min(a + w, 100):.0f}%)"


def _memo(d, i):
    return [CREDIT, f"{d['만든 날']} 자정이 지나 AI가 만든 예상입니다. {'2026년으로' if i == 0 else '2024~2026년으로'} 시험하면 {'이만큼 앞의 날은 ' if i > 1 else ''} 석탄과 가스의 비중이 평균 {d['빗나감'][i]}%포인트 빗나갔고, {'지난주' if i < 6 else '두세 주 전 같은 요일'}{'와' if i < 6 else '과'} 같다고 짐작하면 {d['지난주로 짐작'][i]}%포인트 빗나갑니다.",
            "비중은 전력시장에 들어온 발전량을 더한 것에서 석탄과 가스가 차지하는 몫입니다. 유류는 아주 적어 넣지 않았습니다.",
            "한 집이 전기 쓰는 시간을 옮겼을 때 석탄과 가스가 얼마나 줄어드는지는 이 자료로 알 수 없습니다."]


def _clean(d, i, v, name, front, start=0):
    """start는 오늘 남은 첫 시각. 이미 지난 때를 권하지 않는다."""
    low, a = _low(v["비중"], range(start, 24))
    high, b = _low(v["비중"], range(start, 24), max)
    text = f"{front}{name}{" 남은 시간에" if start else ""} 석탄과 가스를 가장 덜 태우고 전기를 만들 때는 {_span(low)}로 예상합니다. 이때 석탄과 가스의 비중은 {a:.0f}%{_wide(v, low, a)}이고, 가장 높을 {_span(high)}는 {b:.0f}%{_wide(v, high, b)}입니다."
    if not (low >= AWAKE[0] and low + 2 <= AWAKE[-1]) and max(start, AWAKE[0]) + 2 <= AWAKE[-1]:
        h, c = _low(v["비중"], range(max(start, AWAKE[0]), AWAKE[-1] - 1))
        text += f" 낮과 저녁 가운데서는 {_span(h)}가 {c:.0f}%로 가장 낮습니다."
    if b - a < 2 * d["빗나감"][i]:
        text += " 다만 차이가 작아 순서는 바뀔 수 있습니다."
    return text


def _hour(v, name, what, front, h):
    """「내일 오전 10시 석탄 발전량」의 그 시각 값. 원자력은 하루가 거의 일정해 하루의 답을 그대로 쓴다."""
    if what == "비중":
        x, w = v["비중"][h], v["폭"][h] if "폭" in v else None
        return f"{front}{name} {_at(h)}쯤에는 전기의 {x:.0f}%쯤을 석탄과 가스로 만들 것으로 예상합니다." + (f" 열에 아홉은 {max(x - w, 0):.0f}~{min(x + w, 100):.0f}% 안에 듭니다." if w is not None else "") + f" 하루로는 {sum(v['비중']) / 24:.0f}%쯤입니다."
    x = v[what][h]
    share = x / ((v["가스"][h] + v["석탄"][h]) / v["비중"][h] * 100) * 100
    return f"{front}{name} {_at(h)}쯤의 {what} 발전은 {round(x * 1000, -2):,.0f}MW쯤, 그때 만드는 전기의 {share:.0f}%쯤으로 예상합니다. 하루 평균은 {round(sum(v[what]) / 24 * 1000, -2):,.0f}MW쯤입니다."


def _fuel(d, i, v, name, what, front):
    if what == "비중":
        x = sum(v["비중"]) / 24
        return f"{front}{name} 전기의 {x:.0f}%쯤을 석탄과 가스로 만들 것으로 예상합니다. 가장 낮을 때는 {min(v['비중']):.0f}%, 가장 높을 때는 {max(v['비중']):.0f}%입니다."
    x = v[what]
    share = sum(x) / sum((g + c) / s * 100 for g, c, s in zip(v["가스"], v["석탄"], v["비중"])) * 100
    top = max(range(24), key=x.__getitem__)
    text = f"{front}{name} {what} 발전은 평균 {round(sum(x) / 24 * 1000, -2):,.0f}MW, 전체의 {share:.0f}%쯤으로 예상합니다."
    if what == "원자력":
        return text + " 원자력은 하루 내내 거의 일정하게 돌립니다. 마지막으로 확인된 하루의 값을 그대로 쓴 것이라, 새로 멈추거나 켜는 발전소는 반영되지 않습니다."
    return text + f" {_at(top)}쯤 {x[top] * 1000:,.0f}MW로 가장 많고, {_at(min(range(24), key=x.__getitem__))}쯤 {min(x) * 1000:,.0f}MW로 가장 적습니다."


def _week(d, days, key, front):
    """여러 날 가운데 석탄과 가스를 가장 덜 태우는 날, 또는 그 발전원이 가장 많을 날."""
    at = sorted(d["날"])
    mean = {x: sum(d["날"][x][key]) / 24 for x in days}
    low, high = min(mean, key=mean.get), max(mean, key=mean.get)
    when = f"{days[0]}~{days[-1]}"
    if key == "비중":
        h, a = _low(d["날"][low]["비중"], range(AWAKE[0], AWAKE[-1] - 1))
        text = f"{front}{when} 가운데 석탄과 가스를 가장 덜 태우고 전기를 만들 날은 {low}로 예상합니다. 하루 평균 비중은 {mean[low]:.0f}%입니다. 비중이 가장 높을 날은 {high}({mean[high]:.0f}%)입니다. {low}의 낮과 저녁 가운데서는 {_span(h)}가 {a:.0f}%로 가장 낮습니다."
        if mean[high] - mean[low] < d["빗나감"][at.index(high)]:
            text += " 다만 날끼리의 차이가 작아 순서는 바뀔 수 있습니다."
    elif key == "원자력":
        text = f"{front}{when}의 원자력 발전은 하루 평균 {round(mean[low] * 1000, -2):,.0f}MW쯤으로 예상합니다. 마지막으로 확인된 하루의 값을 그대로 쓴 것이라, 새로 멈추거나 켜는 발전소는 반영되지 않습니다."
    else:
        text = f"{front}{when} 가운데 {key} 발전이 가장 많을 날은 {high}(하루 평균 {round(mean[high] * 1000, -2):,.0f}MW), 가장 적을 날은 {low}({round(mean[low] * 1000, -2):,.0f}MW)로 예상합니다."
        text += " 날끼리의 차이는 거의 없습니다." if mean[high] < 1.03 * mean[low] else ""
    text += " 먼 날일수록 잘 맞지 않습니다." if len(days) > 3 else ""
    title, unit = ("석탄과 가스의 비중 예상", "%") if key == "비중" else (f"{key} 발전 예상", "MW")
    chart = {"꼴": "막대", "제목": f"날마다의 {title}(하루 평균)", "단위": unit, "x": [x[5:] for x in days], "값": [{"이름": "예상", "y": [round(v, 1) if key == "비중" else round(v * 1000) for v in mean.values()]}]}
    return {"됨": True, "답": text, "읽은 뜻": f"{when} {title}", "메모": _memo(d, at.index(days[-1])), "줄": [], "그래프": [chart], "예시": ASKS}


def reply(question, data, today, now=None):
    q = question
    if data.live is None or re.search(OTHER, q) or re.search(PAST, q):
        return None
    clean = re.search(CLEAN, q) and re.search(rf"{POWER}|화력|석탄|탄소|{USE}", q) and re.search(WHEN, q)
    what = next((k for k, pat in FUEL.items() if re.search(pat, q)), None)
    ahead = re.search(r"내일", q) or re.search(r"오늘", q) and (re.search(WILL, q) or what == "비중") or re.search(FAR, q)
    mix = re.search(WHAT, q) and re.search(rf"{POWER}", q)
    if clean and what and re.search(r"발전\S*\s*(?:제일|가장)\s*\S+\s*(?:시간|때)", q) and not re.search(rf"오늘|내일|{FAR}|{WILL}|깨끗|친환경|탄소|{USE}|쓰", q):  # 「가스 발전 제일 적은 시간」은 늘 그런 때를 묻는 말이다. fuel_hours.py가 최근 4주로 답한다
        return None
    if re.search(ALWAYS, q) and not re.search(rf"{WILL}|이번|다음|내일|모레|글피|돌아오는|다가오는", q):  # fuel_hours.py가 최근 4주로 답한다
        return None
    if not (clean or ahead and (what and re.search(rf"{POWER}|비중|비율|{WILL}|돌[리려]", q) or mix)):
        return None
    d = data.live.get(SHEET)
    if not d or not d.get("날"):
        return _no("전기를 무엇으로 만들지의 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    front, at = "", re.search(hours.OCLOCK, q)
    hour = hours.of_day(at) if at and not clean else None
    q = f"{q[:at.start()]} {q[at.end():]}" if hour is not None else q  # 시각의 숫자를 날짜로 읽지 않게 뺀다
    if re.search(FAR, q) and (got := sky.days(re.sub(r"(?:이번|다음)\s*주(?!\s*[월화수목금토일]|말)(?=\s)", lambda m: m[0] + "에", q), today)):
        a, b = got[:2]
        days = [x for x in sorted(d["날"]) if f"{a}" <= x <= f"{b}"]
        if not days:
            return _no(f"그날의 예상은 아직 없습니다. 지금은 {max(d['날'])}까지 있습니다. 두 주 뒤까지만 답할 수 있습니다.")
        if len(days) > 1:
            return _week(d, days, what if what and not clean else "비중", front)
        if days[0] not in (f"{today}", f"{today + timedelta(days=1)}"):
            return _say(d, days[0], days[0], what, clean, mix, front, 0, hour)
        q = "내일" if days[0] > f"{today}" else "오늘"
    name, day = ("내일", today + timedelta(days=1)) if "내일" in q else ("오늘", today)
    start = now.hour if now is not None and clean and name == "오늘" else 0
    if start > 18:  # 오늘은 고를 시간이 거의 남지 않았다
        front, name, day, start = front + "오늘은 거의 지나서 내일로 답합니다. ", "내일", today + timedelta(days=1), 0
    if not d["날"].get(f"{day}"):
        return _no(f"{front}{name}의 예상이 아직 나오지 않았습니다. 예상은 날마다 자정이 지나면 나옵니다.")
    return _say(d, f"{day}", name, what, clean, mix, front, start, hour)


def _say(d, day, name, what, clean, mix, front, start, hour=None):
    """하루의 답. name은 「오늘」 「내일」이나 날짜."""
    v, i = d["날"][day], sorted(d["날"]).index(day)
    if clean or not what:
        text = _clean(d, i, v, name, front, start)
        if mix:
            avg = {k: round(sum(v[k]) / 24 * 1000, -2) for k in ("원자력", "석탄", "가스")}
            text = f"{front}{name} 전기는 " + ", ".join(f"{k} {avg[k]:,.0f}MW" for k in sorted(avg, key=avg.get, reverse=True)) + "쯤으로 만들 것으로 예상합니다(하루 평균). 석탄과 가스의 비중은 " + f"{sum(v['비중']) / 24:.0f}%입니다."
    else:
        text = _hour(v, name, what, front, hour) if hour is not None and what != "원자력" else _fuel(d, i, v, name, what, front)
    key = what if what and not clean else "비중"
    y = v[key] if key == "비중" else [round(k * 1000) for k in v[key]]
    title, unit = ("석탄과 가스의 비중 예상", "%") if key == "비중" else (f"{key} 발전 예상", "MW")
    chart = {"꼴": "선", "제목": f"{name} {title}", "단위": unit, "x": [f"{h}시" for h in range(24)], "값": [{"이름": "예상", "y": y}]}
    return {"됨": True, "답": text, "읽은 뜻": f"{day} {title}", "메모": _memo(d, i) + ["괄호는 열에 아홉이 드는 범위입니다."] * ("~" in text), "줄": [], "그래프": [chart], "예시": ASKS}
