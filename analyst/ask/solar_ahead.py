"""「내일 태양광 많이 나올까?」 「태양광 예측 잘 맞아?」에 답한다.

예상은 part4_forecast/solar.py가 날마다 밤 10시 뒤에 내는 ask/solar.json의 것이고, 물을 때 받는다(live.Missing). 내일까지만 있다.
지난 발전량은 fuel.py가 답하므로, 앞날이나 예측을 묻는 말이 아니면 None을 돌려준다.
"""

import re
from datetime import timedelta

SHEET = "ask/solar.json"
SUN = r"태양광|태양\s*발전|햇빛\s*발전|솔라"
OTHER = r"주가|주식|종목|설치|수익|요금|보조금|패널|가격|도매|SMP|smp|수요|풍력|원전|원자력|석탄|가스|때문|영향|관계"
WILL = r"예상|예측|전망|까(?:요)?(?=$|[\s?.!])|나올|나와|될|만들\s*수|얼마나\s*(?:돼|되)|어때|어떨"
TODAY = r"예상|예측|전망|(?:나올|될|할|많을|적을|낼|만들|생산할|발전할)까|나올|될"
FAR = r"모레|글피|다음|내주|내달|내년|주말|이번\s*주|올해|앞으로|(?:사흘|나흘|닷새|엿새|이레|열흘|\d+\s*(?:일|주|달|개월|년))\s*(?:뒤|후)|[월화수목금토일]요일"
RIGHT = r"잘\s*맞|맞[아았히혀춰췄]|정확|틀[려렸리]|빗나|오차|믿을|성적|점수"
CREDIT = "출처: 한국전력거래소(발전량), 미국 해양대기청과 유럽중기예보센터(ECMWF, CC BY 4.0)의 예보"
ASKS = ["내일 태양광 많이 나올까?", "태양광 예측 잘 맞아?", "태양광 해마다 늘고 있어?"]


def _out(text, read, lines=(), charts=()):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [CREDIT], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def _how(w):
    """얼마나 맞는지 한 문장."""
    return (f"지난 {w['날 수']:.0f}일을 미리 예측한 것처럼 다시 재 보니 하루 발전량이 평균 {w['하루 빗나감']:.0f}% 빗나갔습니다. "
            f"최근 이레 평균으로 짐작하면 {w['이레 빗나감']:.0f}% 빗나갑니다.")


def _day(s, day, name, front=""):
    d = s["날"][f"{day}"]
    top = max(range(24), key=d["예상"].__getitem__)
    r = lambda v: round(v, -2)  # noqa: E731
    pct = (d["하루"] / d["이레"] - 1) * 100 if d["이레"] else 0
    than = f"최근 이레 평균({r(d['이레']):,}MWh)" + ("과 비슷합니다" if abs(pct) < 5 else f"보다 {abs(pct):.0f}% {'많습니다' if pct > 0 else '적습니다'}")
    text = (f"{front}{name}({day.month}월 {day.day}일) 태양광은 하루 {r(d['하루']):,}MWh쯤 나올 것으로 예상합니다. {than}. "
            f"{top}시에서 {top + 1}시 사이에 평균 {round(d['예상'][top], -1):,}MW로 가장 많습니다. 열에 아홉은 {r(d['아래']):,}~{r(d['위']):,}MWh 안에 듭니다.")
    lines = ["- 전력시장에 들어온 태양광만 셉니다. 집이나 공장에서 바로 쓰는 것은 들어 있지 않습니다.", f"- {_how(s['잰 것'])}",
             f"- {d['만든 시각'][:16]}에 햇빛 예보 {d['예보 수']}개를 섞어 AI가 만든 예상입니다."]
    chart = {"꼴": "막대", "제목": f"{name} 태양광 예상", "단위": "MW", "x": [f"{h}시" for h in range(5, 21)], "값": [{"이름": "예상", "y": d["예상"][5:21]}]}
    return _out(text, f"{day} 태양광 발전량 예상", lines, [chart])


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
    if not (right or far or tomorrow or now or re.search(r"예측|예상|전망", q)) or re.search(r"어제|그제|지난|작년", q):
        return None
    s = data.live.get(SHEET)
    if not s or not s.get("날"):
        return _no("태양광 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    if right:
        return _right(s)
    next_day, have = today + timedelta(days=1), s["날"]
    if now and not tomorrow:
        return _day(s, today, "오늘") if f"{today}" in have else _no("오늘 태양광 예상은 만들어지지 않았습니다. 예상은 날마다 밤 10시가 지나면 다음 날 것이 나옵니다.")
    front = "태양광은 내일까지만 예상합니다. " if far and not tomorrow else ""
    if f"{next_day}" in have:
        return _day(s, next_day, "내일", front)
    wait = front + "내일 태양광 예상은 오늘 밤 10시가 지나면 나옵니다. "
    return _day(s, today, "오늘", wait + "먼저 오늘 것을 알려 드립니다. ") if f"{today}" in have else _no(wait.strip())
