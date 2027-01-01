"""「이번 달 300kWh 썼는데 전기요금 얼마야?」 「전기요금 10만 원이면 몇 kWh 쓴 거야?」 「누진세 몇 kWh부터야?」에 답한다.

요금표는 한국전력 사이버지점의 「전기요금표(주택용전력)」(2023년 11월 9일 시행)를 그대로 옮겼다. 셈하는 차례와 끝수 처리는
한전이 함께 올린 「사용량별 요금표」(저압, 1~1,000kWh)의 모든 줄과 같은 값이 나오는지 확인했다(tests/test_home_bill.py에 몇 줄).
복지 · 대가족 할인과 TV 수신료, 아파트 공용 전기는 넣지 않는다. 가게와 공장은 어느 시간이 비싼지만 답한다(bands).
「전기장판 하루 종일 틀면 얼마 나와?」처럼 소비전력을 모르면 흔한 값(TYPICAL)으로 셈하고, 그렇게 보았다고 먼저 밝힌다.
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

BILL = r"전기\s*(?:요금|세|료|값|비(?![교중율]))|전깃세|누진(?:세|제|요금)?|요금\s*(?:폭탄|계산)"
USED = r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(?:kwh|㎾h|킬로와트(?:시)?|키로와트|킬로|키로)(?![a-z])"
NOT = r"도매|SMP|smp|예측|전망|올[랐라]|오를|오르|인상|내[렸릴려]|인하|왜|언제|역사|가장\s*비쌌|\d+\s*년\s*전|작년|물가|공장|산업용|일반용|농사|상가|가게|매장|식당|사무실|건물|빌딩|학교|교육용|전기차|충전|태양광|발전소|한전\s*(?:주가|적자|실적)"
APPLIANCE = r"에어컨|히터|난로|온풍기|전기\s*장판|드라이기|건조기|냉장고|컴퓨터|PC|선풍기|제습기|가습기|인덕션|세탁기|공기\s*청정기|TV|텔레비전|전기\s*매트|보일러|전자레인지|오븐|게임기|모니터"


# 소비전력을 적지 않았을 때 쓰는 값: (질문의 말, 부르는 이름, W, 하루에 켜는 시간). 제품마다 달라 답에서 늘 밝힌다.
# 에어컨과 냉장고, 건조기처럼 스스로 껐다 켜거나 한 번에 쓰는 양이 다른 것은 넣지 않는다
PHONE = r"(?:휴대\s*폰|핸드\s*폰|스마트\s*폰|아이\s*폰|갤럭시|휴대\s*전화|폰)(?:을|를)?\s*충전\S*"
TYPICAL = [(r"전기\s*(?:장판|매트|요(?!금))|온열\s*매트", "전기장판", 200, 8), (r"온풍기", "온풍기", 1500, 5), (r"(?:전기\s*)?(?:히터|난로|스토브)", "전기히터", 1500, 5), (r"선풍기", "선풍기", 50, 8),
           (r"(?:헤어\s*)?드라이(?:기|어)", "드라이기", 1500, 1 / 6), (r"TV|텔레비전|티비|티브이", "TV", 150, 5), (r"컴퓨터|PC|피시", "컴퓨터", 200, 5), (r"공기\s*청정기", "공기청정기", 50, 24), (r"노트북", "노트북", 65, 5), (PHONE, "휴대폰 충전기", 20, 2)]
RUN = r"틀[면고어었]|틀어|켜[면고놓]|켜(?=\s|[?.!]|$)|켤|켠|돌리[면고]|돌려|쓰면|사용하면|써도"

# 산업용전력(을) 고압A 선택Ⅱ의 1kWh 값(2026년 4월 16일부터). part3_tool/bill.py의 표와 같아야 한다(tests/test_home_bill.py)
BANDS = {"겨울": (123.0, 164.0, 204.6), "봄·가을": (116.0, 133.4, 150.9), "여름": (116.0, 163.8, 229.0)}  # 가장 싼 시간, 중간, 가장 비싼 시간
WORK = r"공장|산업용|일반용|상가|건물|빌딩|회사|사무실|가게|매장|식당|업체|사업장|계절\s*[·,]?\s*시간대별|최대\s*부하\s*시간|경부하\s*시간"
WORK_CREDIT = "한국전력 전기요금표(산업용전력(을) 고압A 선택Ⅱ, 2026년 4월 16일 개편). 단가는 그 표를 옮긴 글에서 가져왔습니다"


SAVE = r"(?:전기\s*(?:요금|세|료)?|전깃세|누진세)(?:를|을|는|은)?\s*(?:많이\s*|좀\s*)?(?:아끼|아낄|줄이|줄일|절약|덜\s*(?:내|나오))\S*\s*(?:수\s*있는\s*)?(?:방법|법|비법|비결|팁|려면|어떻게)|(?:전기|전깃세)\S*\s*절약\s*(?:방법|법|팁|어떻게)|(?:전기|전깃세)\S*\s*(?:어떻게\s*(?:아끼|아껴|줄이|줄여)|(?:아끼|줄이|절약하)려면)"


ANYTIME = "보통의 주택용 요금제는 언제 써도 1kWh의 값이 같아, 밤이나 주말에 쓴다고 싸지지 않습니다. "
CHORE = r"세탁기|건조기|식기\s*세척기|식세기|빨래|설거지|청소기|다리미"


def when(q, today):
    """「전기세 아끼려면 몇 시에 세탁기 돌려」. 집에서 내는 요금은 시간과 상관이 없으므로 그 말부터 한다. 물은 것이 아니면 None."""
    alone = re.fullmatch(r"(?:집|가정용|주택용|우리\s*집)?\s*(?:(?:주말|밤|새벽|낮|심야|평일)(?:에|에는|엔)?\s*)?(?:(?:집|가정)\s*)?전기\s*(?:요금|세|료)(?:은|는|이|가)?\s*(?:(?:주말|밤|새벽|낮|심야|평일)(?:에|에는|엔)?\s*)?(?:(?:제일|가장|더|언제|몇\s*시(?:에|가)?|좀)\s*)*(?:싸|싼가|저렴\S*|비싸|비싼가|비싼\s*(?:시간|때)|싼\s*때)(?:요|지|니|나|나요|대)?(?:대)?(?:은|는)?(?:\s*(?:언제|몇\s*시)\S*)?\s*[?.!]*", q.strip())  # 「전기요금 언제 싸?」
    if not alone and not re.search(rf"{CHORE}|{APPLIANCE}", q, re.I) or not re.search(BILL, q) or not re.search(r"몇\s*시|언제|(?<![가-힣])밤|새벽|심야|시간|때|낮|주말|평일", q) or not re.search(r"싸|싼|비싼|저렴|아끼|아낄|절약|줄|덜|돌려|이득|나을|나아", q) or re.search(NOT.replace("|왜|언제", ""), q):
        return None
    mon, summer, winter = season(q, today)
    a, c = STEP[summer]
    text = (f"{ANYTIME}값은 시간이 아니라 한 달에 쓴 양으로 정해집니다. {mon}월에는 {a}kWh와 {c}kWh를 넘을 때 비싸집니다. "
            "한국전력과 시간대별 요금제로 따로 계약한 집이라면 고지서에서 요금제 이름을 확인해 보세요. ")
    return out(text + stale(today), "집 전기요금이 시간에 따라 다른지", table(summer, winter), [_bar(f"{mon}월 사용량마다의 전기요금(주택용 저압)", "원", ladder(summer, winter, LOW))], [ASKS[2], ASKS[0], "내일 도매가격 제일 싼 시간은?"])


def save(q, today):
    """「전기 아끼는 법 알려줘」. 요금표에서 셈할 수 있는 두 가지(누진 단계, 소비전력이 큰 제품)만 말한다."""
    mon, summer, winter = season(q, today)
    a, c = STEP[summer]
    pay = lambda k: cost(k, summer, winter)["청구"]  # noqa: E731
    over = c + 50
    less = pay(300) - pay(300 - 45)  # 1,500W를 하루 한 시간 덜 켠 한 달치
    text = (f"전기요금은 누진 단계를 넘을 때 크게 뜁니다. {mon}월에 {over}kWh를 쓰면 {pay(over):,}원이고, {c}kWh로 줄이면 {pay(c):,}원으로 {pay(over) - pay(c):,}원 덜 냅니다. "
            f"단계는 {a}kWh와 {c}kWh에서 바뀝니다. "
            f"히터나 온풍기처럼 열을 내는 제품이 전기를 많이 씁니다. 1,500W 히터를 하루 한 시간씩 덜 켜면, 한 달에 300kWh 쓰는 집에서 {less:,}원쯤 줄어듭니다. "
            f"{ANYTIME}이번 달 사용량을 적어 주시면 다음 단계까지 얼마나 남았는지 계산합니다. ")
    return out(text + "주택용 저압 요금표로 계산했습니다. " + stale(today), f"{mon}월 집 전기요금을 줄이는 법", table(summer, winter), [_bar(f"{mon}월 사용량마다의 전기요금(주택용 저압)", "원", ladder(summer, winter, LOW, over))], ASKS[:1] + ASKS[2:])


def against(q):
    """「전기장판이랑 히터 중에 뭐가 전기 더 먹어?」. 같은 시간 켰을 때 쓰는 전기. 물은 것이 아니면 None."""
    got = [t for t in TYPICAL if re.search(t[0], q, re.I)]
    if len(got) < 2 or not re.search(r"뭐가|무엇이|어느|어떤|비교|보다|중에|차이|누가", q) or not re.search(r"전기|요금|전력|싸|싼", re.sub(r"전기\s*(?:장판|매트|요(?!금)|히터|난로|스토브)", "", q)):
        return None
    got = sorted(got, key=lambda t: -t[2])
    top, end = got[0], got[-1]
    names = lambda t: f"{t[1]} {t[2]:,}W"  # noqa: E731
    text = (f"소비전력을 {', '.join(names(t) for t in got)}로 보고 답합니다. 같은 시간 켜면 {top[1]}{'이' if (ord(top[1][-1]) - 0xAC00) % 28 and '가' <= top[1][-1] <= '힣' else '가'} 전기를 {'가장' if len(got) > 2 else '더'} 많이 씁니다. "
            f"{end[1]}의 {top[2] / end[2]:.1f}배입니다. 한 시간에 " + ", ".join(f"{t[1]} {t[2] / 1000:g}kWh" for t in got) + "입니다. "
            "소비전력은 제품마다 달라, 뒷면에 적힌 값을 넣어 물어보시면 전기요금이 얼마나 늘어나는지 계산합니다. ") if top[2] > end[2] else ""
    return out(text, "제품끼리 비교한 전기 사용량", _table(["제품", "소비전력", "한 시간에 쓰는 전기"], [(t[1], f"{t[2]:,}W", f"{t[2] / 1000:g}kWh") for t in got]), [_bar("한 시간 켰을 때 쓰는 전기", "kWh", [(t[1], t[2] / 1000) for t in got])], [ASKS[3], ASKS[0]]) if text else None


OFF = r"주말|[토일]요일|휴일|쉬는\s*날|명절|연휴"


def bands(q, today):
    """「공장 전기 몇 시가 제일 비싸?」. 시간대마다 값이 다른 요금제에서 비싼 시간과 싼 시간. 물은 것이 아니면 None."""
    off = re.search(OFF, q) if re.search(r"(?<![가-힣])(?:공장|산업용|가게|매장|식당|상가)", q) else None  # 「공장 전기요금 주말에 싸?」
    if not re.search(WORK, q) or not re.search(r"전기|전력|요금|부하", q) or not (off or re.search(r"몇\s*시|언제|시간", q) or re.search(r"(?<![가-힣])(?:공장|산업용)", q) and re.search(r"(?<![가-힣])(?:밤|심야|새벽|야간|낮)", q)) or not (off or re.search(r"비싸|비싼|비쌀|싸|싼|쌀|저렴|최대\s*부하|경부하|아끼|아낄|절약", q)):
        return None
    if re.search(r"도매|SMP|smp|집|주가|월세|임대|매매|상가\s*(?:값|가격)|예측|내일|어제|작년|주유|기름|충전|누진", q):
        return None
    mon = season(q, today)[0]
    name = "겨울" if mon in (11, 12, 1, 2) else "여름" if mon in (6, 7, 8) else "봄·가을"
    low, mid, high = BANDS[name]
    hot = ("오전 9시~낮 12시와 오후 4~7시" if name == "겨울" else "오후 3~9시")
    other = "3월부터 10월까지는 오후 3~9시가 가장 비쌉니다." if name == "겨울" else "11월부터 2월까지는 오전 9시~낮 12시와 오후 4~7시가 가장 비쌉니다."
    cheap = re.search(r"싸(?!지\s*않)|싼|쌀|저렴|경부하|아끼|아낄|절약", re.sub(r"비[싸싼쌀]\S*", "", q))
    text = (f"{mon}월에는 밤 10시~아침 8시에 전기요금이 가장 쌉니다. 1kWh에 {low:.1f}원이고, 평일에 가장 비싼 {hot}에는 {high:.1f}원입니다. " if cheap else
            f"{mon}월 평일에는 {hot}에 전기요금이 가장 비쌉니다. 1kWh에 {high:.1f}원이고, 가장 싼 밤 10시~아침 8시에는 {low:.1f}원입니다. ")
    days = "토요일에는 비싼 시간에도 중간 값을 받고, 일요일과 공휴일에는 하루 내내 가장 싼 값을 받습니다. "
    if off:
        text = (f"공장의 전기요금은 일요일과 공휴일에 하루 내내 가장 싼 값(1kWh에 {low:.1f}원)입니다. 토요일에는 평일의 비싼 시간에도 중간 값({mid:.1f}원)을 받습니다. "
                f"{mon}월 평일에는 가장 비싼 {hot}가 {high:.1f}원이고, 밤 10시~아침 8시는 {low:.1f}원입니다. ")
    text += (f"나머지 시간은 {mid:.1f}원입니다. {other} {'' if off else days}"
             + ("3~5월과 9~10월의 주말과 공휴일에는 오전 11시~오후 2시에 쓴 전기를 반값으로 계산합니다. " if name == "봄·가을" else "")
             + "계약전력 300kW 이상인 공장이 쓰는 산업용(을)의 값입니다. 작은 가게와 공장이 많이 쓰는 일반용(갑)Ⅰ과 산업용(갑)Ⅰ은 시간에 따라 값이 달라지지 않습니다. "
             + "사용량 파일이 있으면 「내 전기요금 진단」 화면에서 얼마나 아낄 수 있는지 볼 수 있습니다. ")
    if re.search(r"가게|매장|식당|상가|사무실|일반용", q) and not re.search(r"공장|산업용", q):  # 가게에는 산업용 요금표부터 내밀지 않는다
        text = ("작은 가게가 많이 쓰는 일반용(갑)Ⅰ 요금제는 언제 써도 1kWh의 값이 같습니다. 시간대별 요금제를 쓰는 큰 건물이라면 시간마다 다릅니다. 비싼 시간과 싼 시간의 차이는 산업용 요금표로 보여 드립니다. "
                + text.replace("작은 가게와 공장이 많이 쓰는 일반용(갑)Ⅰ과 산업용(갑)Ⅰ은 시간에 따라 값이 달라지지 않습니다. ", ""))
    top = [9, 10, 11, 16, 17, 18] if name == "겨울" else range(15, 21)
    price = [(f"{h}시", low if h >= 22 or h < 8 else high if h in top else mid) for h in range(24)]
    rows = [(s, *(f"{v:.1f}원" for v in BANDS[s])) for s in BANDS]
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": f"{mon}월 평일의 시간대별 산업용 전기요금", "메모": [f"출처: {WORK_CREDIT}"],
            "줄": _table(["1kWh에", "밤 10시~아침 8시", "나머지 시간", "가장 비싼 시간"], rows), "그래프": [_bar(f"{mon}월 평일 시간대별 전기요금(산업용)", "원/kWh", price)], "예시": ["내일 도매가격 제일 싼 시간은?", *ASKS[:2]]}


def mill(q, today):
    """「공장 전기요금 얼마야?」 「공장 전기요금이 집보다 싸?」. 산업용(을)의 시간대별 값을 집의 누진 단계와 나란히 말한다. 물은 것이 아니면 None."""
    if not re.search(r"(?<![가-힣])(?:공장|산업용)", q) or not re.search(BILL, q) or not re.search(r"얼마|비싸|싸|싼|저렴|차이|비교|몇\s*원", q) or re.search(r"도매|SMP|smp|[랐렸]|오를|내릴|작년|지난|월세|매매|집\s*(?:값|앞)|누진세|많은|동네|주말|[토일]요일|휴일|\d", q):
        return None
    mon, summer, winter = season(q, today)
    name = "겨울" if mon in (11, 12, 1, 2) else "여름" if mon in (6, 7, 8) else "봄·가을"
    (low, mid, high), (a, c), (one, two, three) = BANDS[name], STEP[summer], UNIT[LOW]
    shop = f"{mon}월 평일에 공장이 쓰는 산업용(을)은 1kWh에 밤 10시~아침 8시 {low:.1f}원, 가장 비싼 시간 {high:.1f}원, 나머지 시간 {mid:.1f}원입니다. "
    house = f"집은 시간이 아니라 한 달 사용량으로 정해져, {a}kWh까지 {one:.1f}원, {c}kWh까지 {two:.1f}원, 그 위로는 {three:.1f}원입니다. "
    versus = re.search(r"집|가정|주택", q)
    head = f"전기를 {c}kWh 넘게 많이 쓰는 집보다는 공장이 싸고, {a}kWh 아래로 적게 쓰는 집보다는 공장이 싸지 않습니다. " if versus else ""
    text = head + shop + house + "쓴 만큼 내는 값만 비교했습니다. 공장은 계약한 전력에 따라 기본요금을 따로 내므로, 실제로 내는 돈은 공장마다 크게 다릅니다. 계약전력 300kW 이상인 공장의 요금표로 답했습니다. "
    rows = [("공장, 밤 10시~아침 8시", low), ("공장, 나머지 시간", mid), ("공장, 가장 비싼 시간", high), (f"집, {a}kWh까지", one), (f"집, {c}kWh까지", two), (f"집, {c}kWh 위", three)]
    return {"됨": True, "답": " ".join((text + stale(today)).split()), "읽은 뜻": f"{mon}월 공장과 집의 1kWh 값", "메모": [f"출처: {WORK_CREDIT}, 전기요금표(주택용전력)"],
            "줄": _table(["어디", "1kWh에"], [(k, f"{v:.1f}원") for k, v in rows]), "그래프": [_bar(f"{mon}월 전기 1kWh의 값", "원/kWh", rows)], "예시": ["공장 전기 몇 시가 제일 비싸?", ASKS[2], ASKS[0]]}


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


RISE = r"오를|오르[나는니려지겠]|올라(?:가|갈)?(?=\s*[?.!]*$|요)|올린|올릴|올려|인상|동결|내릴|내리[나는니려지겠]|내려(?:가|갈)?(?=\s*[?.!]*$|요)|바뀌|바뀔|비싸\s*(?:질|지[나는니])"
SOON = r"내년|새해|신년|앞으로|다음\s*(?:달|분기)|이제|곧|(?<!\d)([1-3])\s*월(?:부터|에|달)?(?!\s*\d)|1\s*분기|봄"


def ahead(q, today):
    """「새해에 전기요금 올라?」 「내년에 전기요금 오를까」. 이미 정해진 석 달까지만 말하고 그 뒤는 모른다고 한다. 발표를 확인한 때(FUEL_UNTIL)가 지나면 None."""
    m = re.search(SOON, q)
    year = today.year + (today.month == 12)
    if not re.search(r"전기\s*(?:요금|세|료|값)|전깃세", q) or not re.search(RISE, q) or not (m or re.search(r"(?:오를|올릴|내릴|인상\s*(?:될|할))", q)):
        return None
    if today > FUEL_UNTIL or year != FUEL_UNTIL.year or re.search(rf"[랐렸었았했됐]|작년|지난|{'올해|' if today.year < year else ''}20(?!{year})\d\d|도매|SMP|smp|산업용|공장|왜|누진|kWh|kwh|\d\s*(?:원|시간|도)|정책|주가|한전\s*주", q):
        return None
    when_ = f"{FUEL_UNTIL.year}년 1월부터 3월까지는" if today.year < FUEL_UNTIL.year else f"{FUEL_UNTIL.month}월까지는"
    text = (f"{when_} 전기요금이 그대로입니다. 한국전력은 2026년 12월 21일에 1분기 연료비조정요금을 지금과 같은 1kWh에 {FUEL}원으로 두기로 했고, 기본요금과 전력량요금, 기후환경요금도 바꾸지 않았습니다. "
            f"4월부터는 아직 정해지지 않았습니다. 연료비조정요금은 석 달마다 새로 정하고, 앞으로 오를지는 이 자료로 알 수 없습니다. 요금표가 그대로여도 많이 쓰면 누진 단계가 올라 내는 돈은 늘어납니다.")
    return {"됨": True, "답": text, "읽은 뜻": "앞으로의 전기요금", "메모": ["출처: 한국전력 2027년 1분기 연료비 조정단가 발표(2026년 12월 21일)"], "줄": [], "그래프": [], "예시": ["전기요금 작년보다 올랐어?", ASKS[0], ASKS[2]]}


HUNGRY = r"(?:전기|전력)(?:를|을|세|요금|료)?\s*(?:(?:제일|가장|젤)\s*)?(?:많이|마니)\s*(?:먹는|쓰는|드는|나오는|잡아먹는|나가는|소비하는)\s*(?:(?:집|집안)\s*)?(?:가전\S*|전자\s*제품|전기\s*제품|제품|기기|기계|물건)|(?:가전\s*(?:제품|기기)?|전자\s*제품|전기\s*제품|집안\s*기기)(?:\s*(?:중에서?|가운데|중))?[^?]*(?:전기|전력)\S*\s*(?:(?:제일|가장|젤)\s*)?많이\s*(?:먹|쓰|써|드|잡아)"


def hungry(q, today):
    """「전기 많이 먹는 가전 뭐야」. 소비전력과 켜는 시간을 이 파일이 두는 값(TYPICAL)으로 셈해 한 달치를 견준다."""
    if not re.search(HUNGRY, q) or re.search(WORK, q):
        return None
    mon, summer, winter = season(q, today)
    more = lambda k: cost(300 + k, summer, winter)["청구"] - cost(300, summer, winter)["청구"]  # noqa: E731
    rows = sorted(((name, w, h, w / 1000 * h * 30) for _, name, w, h in TYPICAL), key=lambda r: -r[3])
    long = lambda h: f"{h * 60:.0f}분" if h < 1 else f"{h:g}시간"  # noqa: E731
    first = [r for r in rows if r[3] == rows[0][3]]
    text = (f"집에서 쓰는 제품 가운데 {', '.join(r[0] for r in first)}처럼 열을 내는 것이 전기를 많이 씁니다. {first[0][1]:,}W를 하루 {long(first[0][2])}씩 켜면 한 달에 {first[0][3]:,.0f}kWh를 쓰고, 300kWh 쓰던 집의 {mon}월 요금은 {more(first[0][3]):,}원쯤 늘어납니다. "
            f"그다음은 {', '.join(f'{r[0]}({r[3]:,.0f}kWh)' for r in rows[len(first):len(first) + 3])}입니다. 흔한 소비전력과 켜는 시간을 두고 계산한 값이라 제품과 쓰는 법에 따라 다릅니다. "
            "에어컨과 냉장고, 건조기는 스스로 껐다 켜거나 한 번에 쓰는 양이 달라 넣지 않았습니다. 여름의 에어컨은 이보다 많이 쓸 수 있습니다. ")
    return out(text + stale(today), "전기를 많이 쓰는 가전", _table(["제품", "소비전력", "하루에", "한 달 전기", "늘어나는 요금"], [(n, f"{w:,}W", long(h), f"{k:,.0f}kWh", f"{more(k):,}원") for n, w, h, k in rows]),
               [_bar("한 달에 쓰는 전기", "kWh", [(r[0], round(r[3], 1)) for r in rows])], ["1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", ASKS[0], ASKS[2]])


SCARE = rf"(?:{BILL})\S*\s*(?:(?:왜|이렇게|그렇게|또|이번에|엄청|너무|얼마나|더)\s*)*(?:폭탄|많이\s*나[오올온와왔]|걱정|무서|무섭|부담|폭등)|냉난방비\s*폭탄"


def scare(q, today):
    """「1월에 전기요금 폭탄 맞을까」 「전기요금 왜 이렇게 많이 나왔어」. 얼마나 쓸지는 모르므로, 얼마를 쓰면 얼마가 나오는지와 어디서 뛰는지를 답한다."""
    if not re.search(SCARE, q) or re.search(WORK, q) or re.search(rf"{USED}|\d\s*(?:만|천)?\s*원|도매|SMP|smp|전기차|충전|올[랐라]|오를|인상|작년|지난해|{APPLIANCE}", q.lower()):
        return None
    mon, summer, winter = season(q, today)
    a, c = STEP[summer]
    pay = lambda k: cost(k, summer, winter)["청구"]  # noqa: E731
    heat = pay(300 + 225) - pay(300)  # 1,500W를 하루 다섯 시간씩 30일
    text = (f"얼마나 나올지는 한 달에 쓰는 양에 달려 있습니다. {mon}월에는 {a}kWh와 {c}kWh를 넘을 때 비싼 단계로 올라가, 300kWh를 쓰면 {pay(300):,}원, 500kWh면 {pay(500):,}원, 700kWh면 {pay(700):,}원입니다. "
            + (f"여름에는 에어컨을 오래 켜는 집이 이 단계를 넘기 쉽습니다. " if summer else f"300kWh 쓰던 집에서 1,500W 전기히터를 하루 5시간씩 켜면 {heat:,}원쯤 늘어납니다. ")
            + "계량기나 한국전력 앱에서 이번 달 사용량을 보고 적어 주시면 요금과 다음 단계까지 남은 양을 계산합니다. ")
    return out(text + "주택용 저압 요금표로 계산했습니다. " + stale(today), f"{mon}월 전기요금이 크게 뛰는 곳", table(summer, winter), [_bar(f"{mon}월 사용량마다의 전기요금(주택용 저압)", "원", ladder(summer, winter, LOW))], ASKS[:1] + ASKS[2:])


def day_off(q, today):
    """「새해 첫날 전기요금 할인돼?」 「공휴일에 전기세 싸?」."""
    if re.search(WORK, q) or not re.search(BILL, q) or not re.search(r"공휴일|휴일|명절|설날|설\s*연휴|추석|연휴|새해|신정|크리스마스|주말|일요일|토요일", q) or not re.search(r"할인|깎아|싸(?:지|게|\s*[?.!]*$|[요다])|싼|저렴|감면|면제|공짜|무료", q) or re.search(r"도매|SMP|smp|전기차|충전", q):
        return None
    summer, winter = season(q, today)[1:]
    text = f"집 전기요금은 공휴일이나 주말이라고 할인되지 않습니다. {ANYTIME}공장처럼 시간대별 요금을 내는 곳은 다릅니다. 일요일과 공휴일에는 하루 내내 가장 싼 시간의 값이 붙습니다. "
    return out(text + stale(today), "공휴일의 전기요금", table(summer, winter), (), [ASKS[0], "공장 전기요금 제일 싼 시간은?", "내일 도매가격 제일 싼 시간은?"])


PANEL = r"태양광(?:\s*(?:패널|판넬|발전기?|설비))?(?:을|를)?\s*(?:(?:\S+\s+){0,3}?)(?:설치|달[면아았까]|단\s*집|올리면|깔[면아]|놓으면)|(?:집|지붕|옥상|베란다|주택|가정)\S*\s*태양광"
SUN_HOURS = 3.5  # 하루에 제 크기만큼 내는 시간. 한국에너지공단이 가정의 발전량을 셈할 때 쓰는 값(2kW × 3.5시간 × 30일 = 210kWh)
SUN_CREDIT = "한국에너지공단 재생에너지 클라우드플랫폼의 가정용 태양광 계산 예"


def panel(q, today):
    """「태양광 설치하면 얼마나 벌어」 「집에 태양광 달면 전기세 얼마나 줄어」. 집 지붕에 단 것이 아끼는 전기요금만 답한다. 설치비와 지원금, 전기를 팔아 버는 돈은 자료에 없다."""
    if not re.search(PANEL, q) or not re.search(r"얼마|벌|이득|아끼|아껴|절약|줄|본전|수익|효과|이익|절감|싸|도움", q) or re.search(r"발전소|사업|투자|펀드|주가|주식|MW|메가|도매|SMP|smp|공장|농지|임야|땅|설치(?:비|\s*비용|량)|보조금|지원금|날씨|흐린|맑은|내일|올해|작년|전국|나라", q):
        return None
    low = q.lower()
    kw = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*(kw|킬로와트|킬로|w|와트)(?!h|시)", low)
    size = min(max(float(kw[1]) / (1 if kw[2][0] in "k킬" else 1000), .1), 10) if kw else .4 if re.search(r"베란다|미니", q) else 3
    at_home = "베란다" if re.search(r"베란다|미니", q) else "지붕"
    used = re.search(USED, re.sub(r"\d+(?:\.\d+)?\s*(?:kw|킬로와트)(?!h|시)", " ", low)) if re.search(r"kwh|㎾h|킬로와트시", low) else None
    mon, summer, winter = season(q, today)
    made = size * SUN_HOURS * 30
    at = [float(used[1].replace(",", ""))] if used else [300, 400, 500]
    pay = lambda k: cost(k, summer, winter)["청구"]  # noqa: E731
    rows = [(a, pay(a), pay(max(a - made, 0))) for a in at]
    a, before, after = rows[len(rows) // 2]
    text = (f"{at_home}에 {size:g}kW를 달면 한 달에 {made:,.0f}kWh쯤 나와, {a:,g}kWh를 쓰는 집의 {mon}월 전기요금이 {before:,}원에서 {after:,}원으로 {before - after:,}원쯤 줄어듭니다. "
            + (f"많이 쓰는 집일수록 비싼 단계의 요금부터 줄어, {at[0]}kWh를 쓰는 집은 {rows[0][1] - rows[0][2]:,}원, {at[2]}kWh를 쓰는 집은 {rows[2][1] - rows[2][2]:,}원쯤 줄어듭니다. " if len(at) > 1 else "")
            + ("" if kw else "집에 흔히 다는 3kW로 보았습니다. " if at_home == "지붕" else "베란다에 다는 작은 것이라 0.4kW로 보았습니다. ")
            + f"하루에 {SUN_HOURS}시간씩 제 크기만큼 나온다고 보고 계산한 값이라, 놓은 방향과 그늘, 철에 따라 달라집니다. 설치비와 지원금, 전기를 팔아 버는 돈은 자료에 없어 몇 년이면 본전인지는 말하지 못합니다. ")
    return out(text + stale(today), f"{size:g}kW 태양광을 달았을 때 줄어드는 전기요금", _table(["한 달 사용량", "달기 전", "단 뒤", "줄어드는 돈"], [(f"{k:,g}kWh", f"{b:,}원", f"{c:,}원", f"{b - c:,}원") for k, b, c in rows]),
               [_bar(f"{size:g}kW를 달면 한 달에 줄어드는 돈", "원", [(f"{k:,g}kWh 쓰는 집", b - c) for k, b, c in rows])] if len(rows) > 1 else [], ["내일 태양광 많이 나올까?", *ASKS[:2]]) | {"메모": [f"출처: {CREDIT}, {SUN_CREDIT}"]}


COOLER = r"(?:에어컨|에어콘|냉방기)"
COOL_W = (500, 1000, 1800)  # 켜 둔 동안의 평균 소비전력으로 두는 세 경우. 제품과 날씨에 따라 달라 하나로 말하지 않는다


def cooler(q, today):
    """「에어컨 계속 틀면 한 달에 얼마 나와」. 쓰는 전기가 제품마다 크게 달라, 평균 소비전력을 셋으로 두고 얼마씩 늘어나는지 답한다."""
    if not re.search(rf"{COOLER}[^?]*(?:{RUN}|트는)", q) or not re.search(r"얼마|요금|전기\s*(?:세|값|비)|전깃세|많이\s*나|폭탄", q) or re.search(WORK, q) or re.search(r"\d\s*(?:kw|w|와트|킬로)|몇\s*시|언제|밤|새벽|선풍기|제습기|히터|중에|보다|차이|아끼|절약|줄이|도매|SMP|작년|올랐|물가|에어(?:컨|콘)\s*(?:값|가격)", q, re.I):
        return None
    mon, summer, winter = season(q if re.search(r"\d\s*월|여름|겨울|(?:이번|지난|저번|다음)\s*달", q) else "8월", today)
    hour = re.search(r"(?<!\d)(\d+(?:\.\d+)?)\s*시간", q)
    h = float(hour[1]) if hour else 24 if re.search(r"하루\s*종일|온종일|계속|안\s*끄|안\s*꺼|켜\s*놓|풀로", q) else 8
    if not 0 < h <= 24:
        return None
    base = 300
    use = [w / 1000 * h * 30 for w in COOL_W]
    more = [cost(base + k, summer, winter)["청구"] - cost(base, summer, winter)["청구"] for k in use]
    text = (f"에어컨을 하루 {h:g}시간씩 한 달 틀면 {mon}월 전기요금이 적게는 {more[0]:,}원, 많게는 {more[2]:,}원쯤 늘어납니다. "
            + ("" if hour or h == 24 else "몇 시간 트는지 적지 않으셔서 8시간으로 보았습니다. ")
            + f"켜 둔 동안 평균 {COOL_W[0]}W를 쓰면 {more[0]:,}원, {COOL_W[1]:,}W면 {more[1]:,}원, {COOL_W[2]:,}W면 {more[2]:,}원이고, 에어컨 말고 한 달에 {base}kWh를 쓰는 집으로 계산했습니다. "
            + "제품에 적힌 소비전력은 세게 돌 때의 값이라, 방이 시원해진 뒤에는 그보다 적게 쓰는 제품이 많습니다. "
            + ("맞춘 온도에 따라 얼마나 달라지는지는 자료에 없습니다. " if re.search(r"\d\s*도", q) else "")
            + "소비전력과 시간을 적어 주시면 그 값으로 계산합니다. ")
    return out(text + "주택용 저압 요금표로 계산했습니다. " + stale(today), f"에어컨을 하루 {h:g}시간 틀 때 늘어나는 {mon}월 전기요금",
               _table(["평균 소비전력", "한 달 전기", "늘어나는 요금"], [(f"{w:,}W", f"{k:,.0f}kWh", f"{m:,}원") for w, k, m in zip(COOL_W, use, more)]),
               [_bar(f"에어컨을 하루 {h:g}시간 틀 때 늘어나는 요금", "원", [(f"평균 {w:,}W", m) for w, m in zip(COOL_W, more)])], ["1.8kW 에어컨 하루 8시간 켜면 8월 전기요금 얼마 늘어?", ASKS[0], "전기 많이 먹는 가전 뭐야?"])


EATS = r"\s*(?:은|는|이|가|도)?\s*(?:전기|전력)(?:를|을|세|요금)?\s*(?:많이|얼마나|마니)\s*(?:먹|잡아먹|쓰|써|나가|나오|나와|드나|들어|소비)[가-힣]*\s*[?.!]*"
THING = r"(?:전기\s*)?(?:밥솥|포트|주전자|그릴)|에어\s*프라이어|안마\s*의자|식기\s*세척기|정수기|비데|스타일러|의류\s*관리기|헤어\s*드라이어|전자\s*레인지"


def eats(q, today):
    """「온풍기 전기 많이 먹어?」. 흔한 소비전력을 두는 제품은 한 달 요금으로, 나머지는 소비전력을 알려 달라고 한다."""
    m = re.fullmatch(rf"\s*(?P<것>[가-힣A-Za-z\s]{{2,12}}?){EATS}", q)
    if not m or re.search(WORK, q):
        return None
    if any(re.fullmatch(t[0], m["것"].strip(), re.I) for t in TYPICAL):
        return reply(f"{m['것'].strip()} 켜면 전기요금 얼마 나와?", today)
    if re.fullmatch(COOLER, m["것"].strip()):
        return cooler("에어컨 틀면 전기요금 얼마 나와?", today)
    if not re.fullmatch(rf"(?:{THING}|{APPLIANCE})", m["것"].strip(), re.I):
        return None
    name = m["것"].strip()
    return _no(f"{name}{'이' if (ord(name[-1]) - 0xAC00) % 28 else '가'} 쓰는 전기는 제품마다 달라 자료에 없습니다. 제품 뒷면이나 설명서에 적힌 소비전력(W)과 하루에 켜는 시간을 적어 주시면 한 달 전기요금이 얼마나 늘어나는지 계산합니다.") | {"예시": [f"1200W {name} 하루 1시간 켜면 전기요금 얼마 나와?", "전기 많이 먹는 가전 뭐야?", ASKS[0]]}


FAMILY = r"(?:(?<!\d)[1-9]\s*인|혼자\s*사는|네\s*식구|세\s*식구|두\s*식구)\s*(?:가구|가족|집|식구)?"


def household(q, today):
    """「4인 가구 평균 전기요금」. 식구 수마다의 평균은 자료에 없어, 쓴 양마다의 요금으로 답한다."""
    if not re.search(rf"{FAMILY}[^?]*(?:{BILL})|(?:{BILL})[^?]*{FAMILY}", q) or re.search(WORK, q) or re.search(rf"{NOT}|{USED}|{RUN}|{APPLIANCE}|\d\s*(?:만|천)?\s*원|많이\s*나|줄이|아끼|할인|에너지\s*바우처", q, re.I):
        return None
    r = reply("전기요금 얼마야", today)
    if not r or not r["됨"]:
        return None
    front = "식구 수에 따라 평균 얼마를 내는지는 자료에 없어, 한 달에 쓴 양마다의 요금으로 답합니다. "
    return r | {"답": front + r["답"].replace("한 달에 몇 kWh를 썼는지 적어 주시면 계산합니다. ", "", 1).rstrip() + " 이번 달에 몇 kWh를 썼는지 적어 주시면 그 요금을 계산합니다."}


def reply(q, today):
    if r := panel(q, today) or cooler(q, today) or eats(q, today) or household(q, today):
        return r
    if r := ahead(q, today):
        return r
    if r := bands(q, today) or mill(q, today) or against(q) or hungry(q, today):
        return r
    if r := when(q, today) or day_off(q, today) or scare(q, today):
        return r
    if re.search(SAVE, q) and not re.search(NOT, q):
        return save(q, today)
    phone = re.search(PHONE, q)
    low = q.lower()
    used = re.search(USED, low)
    thing = next((t for t in TYPICAL if re.search(t[0], q, re.I)), None) if re.search(r"얼마|요금|전기세|전깃세|전기\s*(?:많이|값)", q) and (re.search(BILL, q) or re.search(RUN, q)) else None
    if re.search(NOT, re.sub(PHONE, " ", q)) or not (thing or re.search(BILL, q) or used and re.search(r"요금|얼마|전기", q) or re.search(r"\d\s*(?:w|와트)(?!h)", low) and re.search(r"요금|전기", q)):
        return None
    mon, summer, winter = season(q, today)
    kind = HIGH if re.search(r"고압", q) else LOW
    name = f"주택용 {kind}"
    watt = re.search(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(kw|킬로와트|w|와트)(?!h|시)", low)
    hour = re.search(r"(?:하루(?:에|종일)?\s*)?(\d+(?:\.\d+)?)\s*시간", q)
    all_day = re.search(r"하루\s*종일|24시간|계속", q)
    minute = re.search(r"(?:(\d+)\s*시간\s*)?(\d+)\s*분", q)
    assumed = ""
    if thing and not watt and not used:
        _, called, usual, long = thing
        said = all_day or hour or minute
        assumed = f"{called}의 소비전력을 {usual:,}W로{'' if said else ' 보고, 하루 ' + (f'{long * 60:.0f}분' if long < 1 else f'{long:g}시간') + ' 켠다고'} 보고 답합니다. ".replace(" 보고, 하루", ", 하루").replace("켠다고", "충전한다고" if phone else "켠다고")
    if assumed and re.search(r"(?<!전기)(?<!전기\s)보일러|도시\s*가스|가스\s*난로|난방비", q) and re.search(r"중에|둘|비교|보다|차이|뭐가|어느|어떤|아니면", q):  # 「보일러랑 온풍기 중에 뭐가 싸」
        assumed = f"가스보일러에 드는 돈은 자료에 없어 어느 쪽이 싼지는 답하지 못하고, {called}의 전기요금만 계산합니다. " + assumed
    pay = re.search(r"(?<![\d.])(\d[\d,]*(?:\.\d+)?)\s*(만\s*(?:(\d)\s*천)?|천)?\s*원", q)
    kept = re.search(r"(\d+)\s*일(?:\s*(?:동안|간|만|씩))?", q)
    if watt or assumed:
        w = float(watt[1].replace(",", "")) * (1000 if watt[2] in ("kw", "킬로와트") else 1) if watt else thing[2]
        h = 24 if all_day else int(minute[1] or 0) + int(minute[2]) / 60 if minute else float(hour[1]) if hour else thing[3] if assumed else None
        span = f"{h * 60:.0f}분" if h and h < 1 else f"{int(h)}시간 {round(h % 1 * 60)}분" if h and minute and h % 1 else f"{h:g}시간" if h else ""
        if h is None or not 0 < h <= 24 or not 1 <= w <= 20_000:
            return _no("하루에 몇 시간 켜는지 함께 적어 주시면 한 달 전기요금이 얼마나 늘어나는지 계산합니다.") | {"예시": ASKS[::-1]}
        days = min(max(int(kept[1]), 1), 31) if kept else 30
        k = w / 1000 * h * days
        # 이미 쓰던 양에 따라 다르므로 세 경우를 함께 말한다. 적어 준 사용량이 있으면 그것만
        at = [float(used[1].replace(",", ""))] if used and "w" in low[used.start():used.end()] else [150, 300, 450]
        more = [cost(a + k, summer, winter, kind)["청구"] - cost(a, summer, winter, kind)["청구"] for a in at]
        mid = more[len(more) // 2]
        text = f"{assumed}{w:,.0f}W를 하루 {span}씩 {days}일 {'충전하' if phone else '켜'}면 {k:,.{int(k < 10)}f}kWh를 쓰고, 전기요금은 {mid:,}원쯤 늘어납니다. 다른 전기를 한 달에 {at[len(at) // 2]:,g}kWh 쓰는 집에서 {mon}월에 {'충전했' if phone else '켰'}을 때의 값입니다. "
        if len(at) > 1:
            text += f"많이 쓰는 집일수록 비싼 단계의 요금이 붙어, {at[0]}kWh를 쓰는 집이면 {more[0]:,}원, {at[2]}kWh를 쓰는 집이면 {more[2]:,}원쯤입니다. "
        text += "충전이 거의 끝나면 전기를 훨씬 적게 쓰므로 실제로는 이보다 적게 나옵니다. " if phone else "표시된 소비전력을 쉬지 않고 쓴다고 보았습니다. 에어컨과 냉장고처럼 스스로 껐다 켜는 것은 이보다 적게 나옵니다. " if re.search(r"에어컨|냉장고|냉난방|제습기|장판|매트", q) else "표시된 소비전력을 쉬지 않고 쓴다고 보았습니다. "
        text += "소비전력은 제품마다 달라, 뒷면에 적힌 값을 넣어 물어보시면 그 값으로 계산합니다. " if assumed else ""
        rows = [(f"{a:,g}kWh", f"{cost(a, summer, winter, kind)['청구']:,}원", f"{cost(a + k, summer, winter, kind)['청구']:,}원", f"{m:,}원") for a, m in zip(at, more)]
        return out(text + f"{name} 요금표로 계산했습니다. " + stale(today), f"{w:,.0f}W를 하루 {span} 켤 때 늘어나는 전기요금", _table(["원래 쓰던 양", "켜기 전", "켠 뒤", "늘어난 돈"], rows))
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
    if re.search(r"계산|(?:전기\s*(?:요금|세)|전깃세)(?:은|는|이|가)?\s*(?:보통\s*|평균\s*|한\s*달에?\s*)?얼마(?:야|예요|에요|인가\S*|지|나와\S*|쯤\S*|나\s*(?:나[와올오]|내)\S*|\s*나[와올오]\S*)?\??$|(?:우리\s*집|집|가정|자취방|원룸|아파트|혼자)[^?]*(?:얼마|나와|나올|계산)", q) or re.search(APPLIANCE, q):
        if re.search(APPLIANCE, q):
            return _no("그 제품의 소비전력(W)과 하루에 켜는 시간을 적어 주시면 전기요금이 얼마나 늘어나는지 계산합니다. 소비전력은 제품 뒷면이나 설명서에 있습니다.") | {"예시": ["1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", "1.8kW 에어컨 하루 8시간 켜면 8월 전기요금 얼마 늘어?", ASKS[0]]}
        r = dict(ladder(summer, winter, kind))
        text = f"한 달에 몇 kWh를 썼는지 적어 주시면 계산합니다. {mon}월에 {name} 요금으로 200kWh를 쓰면 {r['200kWh']:,}원, 300kWh면 {r['300kWh']:,}원, 400kWh면 {r['400kWh']:,}원입니다. 사용량은 고지서나 계량기에서 볼 수 있습니다. "
        return out(text + HOUSE + stale(today), f"{mon}월 사용량마다의 주택용 전기요금", table(summer, winter), [_bar(f"{mon}월 사용량마다의 전기요금({name})", "원", ladder(summer, winter, kind))], ASKS[:3])
    return None
