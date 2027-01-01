"""「삼성전자 앞으로 얼마 될까?」 「현대차 다음 분기 실적 좋아질까?」에 예측으로 답한다.

값은 part6_ahead/price.py가 낸 ask/firm_price.json(한 주 · 한 달 · 석 달 뒤의 주가, 무엇이 얼마나 움직였는지, 맞힌 기록)과 part6_ahead/firms.py가 낸 ask/firm_ahead.json(움직일 폭, 다음 분기 영업이익이 늘 가능성)이고, 물을 때 받는다(live.Missing).
예상은 값 하나로 말하되 예상치일 뿐이라고 밝히고, 지난 예상이 얼마나 맞았는지를 함께 보인다. 「그대로다」보다 못 맞혔으면 그렇게 적는다.
회사를 순위로 세우거나 권하지 않는다.
"""

import re

from . import firm_news
from .facts import BIG, STOCK, josa, out
from .money import _bar

SHEET = "ask/firm_ahead.json"
PRICE = "ask/firm_price.json"
WHY = {"주가 흐름": "그동안의 주가 흐름", "재무제표": "재무제표", "기사": "최근 기사", "시장과 환율": "시장, 환율, 금리", "평소": "비슷한 크기 회사의 평소"}
SOON = r"오를까|내릴까|떨어질까|오르(?:려나|나요?|겠)|내리(?:려나|겠)|전망|예측|예상|앞으로|(?:다음|담)\s*(?:주|달|분기)|내일|내년|(?:한|두|세|석|\d+)\s*(?:주|달|개월)\s*(?:뒤|후)|목표\s*(?:주?가|가격)|좋아질까|나빠질까|늘까|줄까|될까|어떻게\s*될|어떨까|(?:얼마나|많이)\s*(?:움직|흔들)|변동성|위험"
EARN = r"실적|영업\s*이익|이익|매출|적자|흑자|벌까"
BUY = r"사도|살까|사야|팔까|팔아야"
FAR = r"내년|올해|장기|(?:\d+|두|세|몇|반)\s*년|(?:[4-9]|\d\d)\s*(?:달|개월)|다음\s*분기"
CALM = r"안정적|안정성|안전(?:한|해|할)|덜\s*(?:위험|흔들|출렁|움직)|(?:더|많이|제일)\s*(?:위험|흔들|출렁|움직)|변동(?:성|폭)?(?:이|가|은)?\s*(?:더\s*)?(?:크|큰|커|작|적|심)"  # 두 회사를 견줄 때만
PAST = r"요금|전기|작년|지난|예상\s*보다|(?:실적|이익|매출)\s*예상치|컨센서스|배당"
MONTHS = {1: "1~3월", 2: "4~6월", 3: "7~9월", 4: "10~12월"}
ELSE = r"집|아파트|전세|월세|부동산|날씨|기온|비\s|눈\s|미세|바람|환율|금리|금값|기름|휘발유|물가|인구|날짜"  # 끝까지 답이 없어도 회사 이름은 아닌 물음
CREDIT = "직접 만든 모델, 금융위원회 주식시세정보"
ASKS = ["삼성전자 앞으로 어떨까?", "현대차 다음 분기 실적 좋아질까?", "SK하이닉스 얼마나 움직일까?"]


def chance(p):
    """확률을 말로. 반반에 가까우면 어느 쪽이라고 하지 않는다."""
    return f"늘 가능성을 {p}%로 봅니다" if p >= 55 else f"줄 가능성을 {100 - p}%로 봅니다" if p <= 45 else f"늘지 줄지 반반({p}%)으로 봅니다"


def width(v):
    return f"{abs(v[0]):.0f}% 내린 값과 {v[1]:.0f}% 오른 값 사이"


def of(name, s):
    return s["회사"].get(name) or s["회사"].get(re.sub(r"\d?우[A-C]?$", "", name)) if not re.search(r"\d?우[A-C]?$", name) or name in s["회사"] else None


def profit(s):
    y, q = s["분기"]
    return f"{y}년 {MONTHS[q]}"


def dated(t):
    return f"{int(t[5:7])}월 {int(t[8:])}일"


def percent(a, b):
    """a에서 b까지 몇 퍼센트인지를 말로."""
    v = (b / a - 1) * 100
    return "지금과 거의 같은 값" if abs(v) < .05 else f"지금 {a:,}원보다 {abs(v):.1f}% {'높은' if v > 0 else '낮은'} 값"


def record(v, s):
    """지난 예상이 얼마나 맞았는지. 실제로 낸 것이 있으면 그것을 먼저, 없으면 지난 때로 되짚은 시험을 말한다."""
    text = ""
    for k in ("석 달", "한 달", "한 주"):
        if k in v.get("결과", {}):
            made, end, guess, real = v["결과"][k]
            n, hit, *_ = v["맞힘"][k]
            off = (max(guess, real) / min(guess, real) - 1) * 100
            text = f"{dated(made)}에 낸 {k} 뒤 예상은 {guess:,}원이었고, {dated(end)} 실제 값은 {real:,}원이라 {off:.1f}% 빗나갔습니다. {k} 뒤 예상은 지금까지 {n}번 가운데 오르내림을 {hit}번 맞혔습니다. "
            break
    if "되짚음" in v:
        n, hit, miss, rule = v["되짚음"]
        than = "그대로일 것이라고만 했을 때보다 덜 빗나갔습니다" if miss < rule - .05 else "그대로일 것이라고만 했을 때보다 더 빗나갔습니다" if miss > rule + .05 else "그대로일 것이라고만 했을 때와 같습니다"
        text += f"지난 때로 되짚어 본 시험에서는 한 달 뒤 오르내림을 {n}번 가운데 {hit}번 맞혔고, 값은 평균 {miss:.1f}% 빗나가 {than}({rule:.1f}%). "
    return text


def within(s, n, lo, hi):
    """범위의 문장. 열에 여덟이 들도록 잡았지만 지난 시험에서 그만큼 들지 않았으면 실제로 든 비율을 적는다."""
    won = (s.get("안") or [1, 1, 1])[n]
    return f"{lo:,}원과 {hi:,}원 사이로 범위를 잡았지만, 지난 시험에서 실제 값이 이런 범위에 든 것은 {won:.0%}였습니다. " if won < .7 else f"열에 여덟쯤 {lo:,}원과 {hi:,}원 사이에 듭니다. "


def price(name, v, s):
    """→ (예상 주가의 문장, 표, 그래프)."""
    now, (week, month, quarter), (a, b, c) = v["지금"], v["앞"], s["끝"]
    text = f"{name}의 주가를 한 달 뒤({dated(b)}) {month[0]:,}원쯤으로 예상합니다. {percent(now, month[0])}입니다. 한 주 뒤({dated(a)})는 {week[0]:,}원, 석 달 뒤({dated(c)})는 {quarter[0]:,}원쯤으로 봅니다. 예상치일 뿐이라 틀릴 수 있습니다. 한 달 뒤 값은 {within(s, 1, *month[1:])}"
    rows = [f"| {k}({dated(t)}) | {m:,}원 | {lo:,}~{hi:,}원 |" for k, t, (m, lo, hi) in zip(("한 주 뒤", "한 달 뒤", "석 달 뒤"), s["끝"], v["앞"])]
    why = [(WHY[k], x) for k, x in zip(s["재료"], v["까닭"])]
    return text, ["| 때 | 예상 주가 | 범위 |", "| --- | --- | --- |", *rows], [_bar("한 달 뒤 예상을 움직인 것", "%", why)]


def calm(names, s, q):
    """「삼성전자랑 하이닉스 중 뭐가 더 안정적이야?」. 한 달 사이 움직일 폭이 좁은 쪽을 말한다. 사라는 뜻이 아니라고 밝힌다."""
    rows = [(n, v) for n in names if s and (v := of(n, s))]
    if len(rows) < 2:
        return None
    rows.sort(key=lambda r: r[1][1] - r[1][0])
    (a, x), (b, y) = rows
    near = (y[1] - y[0]) - (x[1] - x[0]) < 1
    wild = bool(re.search(r"위험|변동|출렁|흔들|많이\s*움직", q)) and not re.search(r"덜|적", q)
    text = f"{josa(a, '과', '와')} {b}의 주가가 한 달 사이 움직일 폭은 거의 같을 것으로 봅니다. " if near else f"주가가 더 {'크게' if wild else '적게'} 움직일 것으로 보는 회사는 {b if wild else a}입니다. "
    text += f"앞으로 한 달 사이 {a}는 {width(x)}, {b}는 {width(y)}에서 움직일 것으로 봅니다. ".replace(f"{a}는", josa(a, "은", "는")).replace(f"{b}는", josa(b, "은", "는"))
    text += f"열에 여덟쯤은 이 안에 듭니다. 주가의 흔들림만 본 것이고, 어느 쪽이 오를지나 회사가 튼튼한지는 말해 주지 않습니다. {s['날'][5:7].lstrip('0')}월 {s['날'][8:].lstrip('0')}일 종가까지 보고 낸 예상입니다. "
    return out(text, f"{a}, {b}의 한 달 앞 움직일 폭", CREDIT.split(",")[0] + ", 금융위원회 주식시세정보", [], [_bar("한 달 사이 움직일 폭(열에 여덟)", "%p", [(n, round(v[1] - v[0], 1)) for n, v in rows])], [f"{a} 앞으로 어떨까?", f"{b} 앞으로 어떨까?", f"{a}{'이랑' if (ord(a[-1]) - 0xAC00) % 28 and '가' <= a[-1] <= '힣' else '랑'} {b} 비교"])


def reply(question, data, last=False):
    """한 회사의 앞날을 물었으면 답, 아니면 None. 「내일」 「앞으로」는 날씨나 집값에도 쓰는 말이라, 큰 회사 이름이나 주가 · 실적이라는 말이 있을 때만 회사 목록을 받아 본다. last: 다른 갈래가 모두 답하지 못한 물음."""
    if data.live is None or not re.search(rf"{SOON}|{CALM}", question) or re.search(PAST, question) or not (last and not re.search(ELSE, question) or re.search(rf"{BIG}|{STOCK}|실적|영업\s*이익", question)) or re.search(r"코스피|코스닥|증시|주가\s*지수", question):
        return None
    names = firm_news.firms(question, data)
    if len(names) == 2 and re.search(CALM, question):
        return calm(names, data.live.get(SHEET), question)
    if len(names) != 1:
        return None
    if not re.search(SOON, question):
        return None
    s = data.live.get(SHEET)
    v = of(names[0], s) if s else None
    if not v:
        return None
    name, about = names[0], josa(names[0], "이", "가")
    band = f"앞으로 한 달 사이 {width(v)}에서 움직일 것으로 봅니다"
    sale = f"{profit(s)} 영업이익은 한 해 전보다 {chance(v[2])}. " if v[2] is not None else ""
    p = data.live.get(PRICE)
    one = of(name, p) if p else None
    text, table, chart = price(name, one, p) if one else (f"{name} 주가는 {band}. 열에 여덟쯤은 이 안에 듭니다. ", [], [_bar("한 달 사이 움직일 폭(열에 여덟)", "%", [("아래", v[0]), ("위", v[1])])])
    if re.search(EARN, question):
        if not sale:
            return None
        text = f"{name}의 {sale}지금까지 공시된 실적의 흐름으로 낸 예상이고, 지난 11개 분기로 시험했을 때 열에 일곱쯤 맞았습니다. {text}"
    else:
        if re.search(BUY, question):
            text = "사거나 팔지는 말씀드리지 않고, 예상만 보여 드립니다. " + text
        text += (record(one, p) if one else "") + sale
    if re.search(FAR, question) and not re.search(EARN, question):
        text = f"주가는 {'석 달' if one else '한 달'} 앞까지만 예상합니다. " + text
    text += f"{dated((p if one else s)['날'])} 종가까지 보고 낸 예상입니다. "
    return out(text, f"{name}의 앞날 예상", CREDIT + (", 금융감독원 전자공시(DART)" if one or sale else "") + (", GDELT Project, 한국은행" if one else ""), table, chart, [a for a in (f"{name} 주가 어때?", f"{name} 뉴스 알려줘", f"{name} 영업이익은?")])
