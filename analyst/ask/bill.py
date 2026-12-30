"""「이번 달 300kWh 썼는데 전기요금 얼마야?」 「전기요금 10만 원이면 몇 kWh 쓴 거야?」 「누진세 몇 kWh부터야?」에 답한다.

요금표는 한국전력 사이버지점의 「전기요금표(주택용전력)」(2023년 11월 9일 시행)를 그대로 옮겼다. 셈하는 차례와 끝수 처리는
한전이 함께 올린 「사용량별 요금표」(저압, 1~1,000kWh)의 모든 줄과 같은 값이 나오는지 확인했다(tests/test_home_bill.py에 몇 줄).
복지 · 대가족 할인과 TV 수신료, 아파트 공용 전기는 넣지 않는다. 가게와 공장의 요금표는 따로 있어 답하지 않는다.
"""

import math
import re
from datetime import date

from .money import _bar, _no, _table

ASKS = ["이번 달 전기 300kWh 썼는데 요금 얼마야?", "전기요금 10만 원이면 몇 kWh 쓴 거야?", "누진세 몇 kWh부터야?", "1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?"]
LOW, HIGH = "저압", "고압"
BASE = {LOW: (910, 1600, 7300), HIGH: (730, 1260, 6060)}  # 원/호
UNIT = {LOW: (120.0, 214.6, 307.3), HIGH: (105.0, 174.0, 242.3)}  # 원/kWh
SUPER = {LOW: 736.2, HIGH: 593.3}  # 7~8월과 12~2월에 1,000kWh를 넘은 몫
STEP = {False: (200, 400), True: (300, 450)}  # 7~8월(True)에는 구간이 넓다
CLIMATE, FUEL = 9, 5  # 기후환경요금 · 연료비조정요금(원/kWh)
FUEL_UNTIL = date(2027, 3, 31)  # 연료비조정요금은 석 달마다 정한다. 2027년 1분기까지 5원으로 정해져 있다(한전 2026-12-21 발표)
FUND = 27  # 전력산업기반기금, 전기요금의 1천분의 27(전기사업법 시행령 제36조, 2025년 7월부터)
CREDIT = "한국전력 전기요금표(주택용전력, 2023년 11월 9일 시행), 전기사업법 시행령 제36조"
HOUSE = "할인과 TV 수신료, 아파트의 공용 전기료는 넣지 않았습니다. "

BILL = r"전기\s*(?:요금|세|료|값|비)|전깃?세|누진(?:세|제|요금)?|요금\s*(?:폭탄|계산)"
USED = r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(?:kwh|㎾h|킬로와트(?:시)?|키로와트|킬로|키로)(?![a-z])"
NOT = r"도매|SMP|smp|예측|전망|올[랐라]|오를|오르|인상|내[렸릴려]|인하|왜|언제|역사|가장\s*비쌌|\d+\s*년\s*전|작년|물가|공장|산업용|일반용|농사|상가|가게|매장|식당|사무실|건물|빌딩|학교|교육용|전기차|충전|태양광|발전소|한전\s*(?:주가|적자|실적)"
APPLIANCE = r"에어컨|히터|난로|온풍기|전기\s*장판|드라이기|건조기|냉장고|컴퓨터|PC|선풍기|제습기|가습기|인덕션|세탁기|공기\s*청정기|TV|텔레비전|전기\s*매트|보일러|전자레인지|오븐|게임기|모니터"


def cost(kwh, summer=False, winter=False, kind=LOW):
    """한 달 청구 금액과 그 안의 몫들(원)."""
    a, c = STEP[summer]
    step = 0 if kwh <= a else 1 if kwh <= c else 2
    top = min(kwh, 1000) if summer or winter else kwh
    rate = UNIT[kind]
    use = math.floor(min(kwh, a) * rate[0] + max(0, min(kwh, c) - a) * rate[1] + max(0, top - c) * rate[2] + (kwh - top) * SUPER[kind] + 1e-6)
    extra = math.floor(kwh * CLIMATE + 1e-6) + math.floor(kwh * FUEL + 1e-6)
    whole = BASE[kind][step] + use + extra
    vat, fund = math.floor(whole / 10 + .5), whole * FUND // 10_000 * 10
    return {"청구": (whole + vat + fund) // 10 * 10, "기본": BASE[kind][step], "사용": use, "기후 · 연료": extra, "세금": vat + fund, "단계": step + 1}


def used_for(won, summer, winter, kind):
    """청구 금액이 won원을 넘지 않는 가장 많은 사용량(kWh)."""
    lo, hi = 0, 20_000
    while lo < hi:
        mid = (lo + hi + 1) // 2
        lo, hi = (mid, hi) if cost(mid, summer, winter, kind)["청구"] <= won else (lo, mid - 1)
    return lo


def out(text, read, lines=(), chart=(), asks=ASKS):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(chart), "예시": list(asks)}


def season(q, today):
    """(달, 여름인지, 겨울인지). 달을 말하지 않았으면 이번 달."""
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    mon = int(m[1]) if m else 8 if re.search(r"여름|한여름", q) else 1 if re.search(r"겨울", q) else (today.month - 2) % 12 + 1 if re.search(r"지난\s*달|저번\s*달", q) else today.month % 12 + 1 if re.search(r"다음\s*달", q) else today.month
    return mon, mon in (7, 8), mon in (12, 1, 2)


def tiers(kind, summer):
    a, c = STEP[summer]
    return [(f"{a}kWh까지", f"{BASE[kind][0]:,}원", f"{UNIT[kind][0]}원"), (f"{a + 1}~{c}kWh", f"{BASE[kind][1]:,}원", f"{UNIT[kind][1]}원"), (f"{c}kWh 넘게", f"{BASE[kind][2]:,}원", f"{UNIT[kind][2]}원")]


def ladder(summer, winter, kind, *mine):
    ks = sorted({100, 200, 300, 400, 500, 600, 800, *mine})
    return [(f"{k:,g}kWh", cost(k, summer, winter, kind)["청구"]) for k in ks]


def table(summer, winter, *mine):
    ks = sorted({100, 200, 300, 400, 500, 600, 800, *mine})
    return _table(["한 달 사용량", "주택용 저압", "주택용 고압"], [(f"{k:,g}kWh", *(f"{cost(k, summer, winter, w)['청구']:,}원" for w in (LOW, HIGH))) for k in ks])


def stale(today):
    return "연료비조정요금은 석 달마다 바뀔 수 있는데, 2027년 1분기 값으로 계산했습니다. " if today > FUEL_UNTIL else ""


def reply(q, today):
    low = q.lower()
    used = re.search(USED, low)
    if re.search(NOT, q) or not (re.search(BILL, q) or used and re.search(r"요금|얼마|전기", q) or re.search(r"\d\s*(?:w|와트)(?!h)", low) and re.search(r"요금|전기", q)):
        return None
    mon, summer, winter = season(q, today)
    kind = HIGH if re.search(r"고압", q) else LOW
    name = f"주택용 {kind}"
    watt = re.search(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(kw|킬로와트|w|와트)(?!h|시)", low)
    hour = re.search(r"(?:하루(?:에|종일)?\s*)?(\d+(?:\.\d+)?)\s*시간", q)
    all_day = re.search(r"하루\s*종일|24시간|계속", q)
    pay = re.search(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(만\s*(?:(\d)\s*천)?|천)?\s*원", q)
    kept = re.search(r"(\d+)\s*일(?:\s*(?:동안|간|만|씩))?", q)
    if watt:
        w = float(watt[1].replace(",", "")) * (1000 if watt[2] in ("kw", "킬로와트") else 1)
        h = 24 if all_day else float(hour[1]) if hour else None
        if h is None or not 0 < h <= 24 or not 1 <= w <= 20_000:
            return _no("하루에 몇 시간 켜는지 함께 적어 주시면 한 달 전기요금이 얼마나 늘어나는지 계산합니다.") | {"예시": ASKS[::-1]}
        days = min(max(int(kept[1]), 1), 31) if kept else 30
        k = w / 1000 * h * days
        # 이미 쓰던 양에 따라 다르므로 세 경우를 함께 말한다. 적어 준 사용량이 있으면 그것만
        at = [float(used[1].replace(",", ""))] if used and "w" in low[used.start():used.end()] else [150, 300, 450]
        more = [cost(a + k, summer, winter, kind)["청구"] - cost(a, summer, winter, kind)["청구"] for a in at]
        mid = more[len(more) // 2]
        text = f"{w:,.0f}W를 하루 {h:g}시간씩 {days}일 켜면 {k:,.0f}kWh를 쓰고, 전기요금은 {mid:,}원쯤 늘어납니다. 다른 전기를 한 달에 {at[len(at) // 2]:,g}kWh 쓰는 집에서 {mon}월에 켰을 때의 값입니다. "
        if len(at) > 1:
            text += f"많이 쓰는 집일수록 비싼 단계의 요금이 붙어, {at[0]}kWh를 쓰는 집이면 {more[0]:,}원, {at[2]}kWh를 쓰는 집이면 {more[2]:,}원쯤입니다. "
        text += "표시된 소비전력을 쉬지 않고 쓴다고 보았습니다. 에어컨과 냉장고처럼 스스로 껐다 켜는 것은 이보다 적게 나옵니다. " if re.search(r"에어컨|냉장고|냉난방|제습기|장판|매트", q) else "표시된 소비전력을 쉬지 않고 쓴다고 보았습니다. "
        rows = [(f"{a:,g}kWh", f"{cost(a, summer, winter, kind)['청구']:,}원", f"{cost(a + k, summer, winter, kind)['청구']:,}원", f"{m:,}원") for a, m in zip(at, more)]
        return out(text + f"{name} 요금표로 계산했습니다. " + stale(today), f"{w:,.0f}W를 하루 {h:g}시간 켤 때 늘어나는 전기요금", _table(["원래 쓰던 양", "켜기 전", "켠 뒤", "늘어난 돈"], rows))
    if used:
        k = float(used[1].replace(",", ""))
        if not 0 < k <= 10_000:
            return _no("한 달 사용량을 1kWh에서 10,000kWh 사이로 적어 주세요.") | {"예시": ASKS}
        c = cost(k, summer, winter, kind)
        text = f"{mon}월에 {k:,g}kWh를 쓰면 전기요금은 {c['청구']:,}원입니다. "
        text += f"기본요금 {c['기본']:,}원, 쓴 만큼 내는 전력량요금 {c['사용']:,}원, 기후환경요금과 연료비조정요금 {c['기후 · 연료']:,}원, 부가가치세와 전력산업기반기금 {c['세금']:,}원을 더한 값입니다. "
        a, b = STEP[summer]
        text += f"누진 {c['단계']}단계이고, " + (f"{(a if c['단계'] == 1 else b) - k:,g}kWh를 더 쓰면 다음 단계로 넘어갑니다. " if c["단계"] < 3 and (a, b)[c["단계"] - 1] > k else "1kWh라도 더 쓰면 다음 단계로 넘어갑니다. " if c["단계"] < 3 else f"{b}kWh를 넘은 몫에는 1kWh에 {UNIT[kind][2]}원이 붙습니다. ")
        if kind == LOW:
            text += f"아파트처럼 단지가 고압으로 받는 곳은 {cost(k, summer, winter, HIGH)['청구']:,}원쯤으로 더 쌉니다. "
        if not re.search(r"\d\s*월|여름|겨울", q):
            o = cost(k, True)["청구"]
            text += f"같은 양을 7~8월에 쓰면 {o:,}원입니다. " if o != c["청구"] and not summer else ""
        bar = _bar(f"{mon}월 사용량마다의 전기요금({name})", "원", ladder(summer, winter, kind, k))
        return out(text + HOUSE + stale(today), f"{mon}월에 {k:,g}kWh를 썼을 때의 전기요금", table(summer, winter, k), [bar], [a for a in ASKS if a != q][:3])
    if pay and pay[2]:
        v = float(pay[1].replace(",", "")) * (1e4 if "만" in pay[2] else 1e3) + (int(pay[3]) * 1000 if pay[3] else 0)
    else:
        v = float(pay[1].replace(",", "")) if pay else 0
    if v and re.search(r"나오|나왔|나온|냈|낸|내면|내려면|이면|쓴|썼|몇|얼마", q):
        if not 2000 <= v <= 5e6:
            return _no("한 달 전기요금을 2천 원에서 500만 원 사이로 적어 주세요.") | {"예시": ASKS}
        k, h = used_for(v, summer, winter, LOW), used_for(v, summer, winter, HIGH)
        step = cost(k, summer, winter)["단계"]
        text = f"{mon}월 전기요금이 {v:,.0f}원이면 {k:,}kWh쯤 쓴 것입니다. 주택용 저압 요금표로 거꾸로 계산했고, 누진 {step}단계입니다. 아파트처럼 단지가 고압으로 받는 곳이면 {h:,}kWh쯤입니다. "
        text += "고지서의 금액에 TV 수신료나 공용 전기료가 들어 있으면 실제로는 이보다 적게 쓴 것입니다. "
        return out(text + stale(today), f"{mon}월 전기요금 {v:,.0f}원으로 쓸 수 있는 전기", table(summer, winter, k), [_bar(f"{mon}월 사용량마다의 전기요금(주택용 저압)", "원", ladder(summer, winter, LOW, k))], [a for a in ASKS if a != q][:3])
    if re.search(r"누진", q):
        a, c = STEP[summer]
        text = f"{mon}월에는 {a}kWh를 넘을 때와 {c}kWh를 넘을 때 요금이 비싸집니다. {name}은 {a}kWh까지 1kWh에 {UNIT[kind][0]}원, {c}kWh까지 {UNIT[kind][1]}원, 그 위로는 {UNIT[kind][2]}원이고, 기본요금도 {BASE[kind][0]:,}원, {BASE[kind][1]:,}원, {BASE[kind][2]:,}원으로 올라갑니다. 비싼 값은 그 단계를 넘은 몫에만 붙습니다. "
        o = STEP[not summer]
        text += f"{'9월부터 이듬해 6월까지' if summer else '7월과 8월에'}는 {o[0]}kWh와 {o[1]}kWh로 구간이 {'좁아' if summer else '넓어'}집니다. " + (f"{'7~8월과 12~2월'}에 1,000kWh를 넘게 쓰면 넘은 몫은 1kWh에 {SUPER[kind]}원입니다. ")
        return out(text + f"여기에 1kWh마다 기후환경요금 {CLIMATE}원과 연료비조정요금 {FUEL}원, 세금이 더 붙습니다. " + stale(today), f"{mon}월 주택용 전기요금의 누진 단계", _table(["한 달 사용량", "기본요금", "1kWh에"], tiers(kind, summer)), [_bar(f"{mon}월 사용량마다의 전기요금({name})", "원", ladder(summer, winter, kind))], [ASKS[0], ASKS[1], ASKS[3]])
    if re.search(r"계산|전기\s*(?:요금|세)(?:은|는|이|가)?\s*(?:보통\s*|평균\s*|한\s*달에?\s*)?얼마(?:야|예요|에요|인가\S*|지|나와\S*|쯤\S*|나\s*나와\S*|\s*나[와오]\S*)?\??$|(?:우리\s*집|집|가정|자취방|원룸|아파트|혼자)[^?]*(?:얼마|나와|나올|계산)", q) or re.search(APPLIANCE, q):
        if re.search(APPLIANCE, q):
            return _no("그 제품의 소비전력(W)과 하루에 켜는 시간을 적어 주시면 전기요금이 얼마나 늘어나는지 계산합니다. 소비전력은 제품 뒷면이나 설명서에 있습니다.") | {"예시": ["1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", "1.8kW 에어컨 하루 8시간 켜면 8월 전기요금 얼마 늘어?", ASKS[0]]}
        r = dict(ladder(summer, winter, kind))
        text = f"한 달에 몇 kWh를 썼는지 적어 주시면 계산합니다. {mon}월에 {name} 요금으로 200kWh를 쓰면 {r['200kWh']:,}원, 300kWh면 {r['300kWh']:,}원, 400kWh면 {r['400kWh']:,}원입니다. 사용량은 고지서나 계량기에서 볼 수 있습니다. "
        return out(text + HOUSE + stale(today), f"{mon}월 사용량마다의 주택용 전기요금", table(summer, winter), [_bar(f"{mon}월 사용량마다의 전기요금({name})", "원", ladder(summer, winter, kind))], ASKS[:3])
    return None
