"""답에 넣지 못한 말을 찾는다. 질문의 한쪽만 답하면서 나머지를 말없이 빼면, 물은 것에 다 답한 것처럼 읽힌다.

집값 · 주식 질문은 아는 말만 적어 두고 그 밖의 말을 모두 찾아낸다(money_left). 새 낱말을 미리 적어 두지 않아도 걸린다.
전력 질문은 모르는 말을 planner.cannot()이 이미 거르므로, 아는 말인데 고른 분석이 쓰지 않은 것을 찾는다(power_left).
"""

import re

from .planner import GEN, NOUN, PART, PRICE, VERB
from .words import MORE

# 전력 질문에서는 아는 말이거나 조사로도 읽히지만(가게 = 가 + 게), 집값 · 주식 답에는 없는 것
NOT_MONEY = (r"(?<!처)인구|가게|상가|상권|나이|가구|일자리|날씨|기온|온도|더위|추위|더[운우웠]\w*|추[운우웠]\w*|덥\w*|춥\w*|일조\w*|햇빛|햇볕|평일|주말|이상한\s*시간|월세|거래량|거래\s*(?:수|건수)|"
             r"요일별|[월화수목금토일]요일(?:마다)?|시간대\w*|에너지")
MONEY = (r"집값|집|주택|아파트|부동산|매매가|매매|전세가율|전세가|전세금|전세값|전셋값|전세|실거래가|실거래|시세|시가|거래|단지|동네|동별|구별|지역별|지역|지방|시도|"
         r"코스피\s*200|코스피|코스닥|증시|주가지수|주가|주식|지수|종가|종합|투자|재테크|수익률|수익|규칙|단타|타이밍|돈|이득|손해|유리|불리|"
         r"(?:사|살|샀|산|팔|팔았|팔면|벌|벌었|들고|보유|추천|구할|구하|활발|회복|반등|폭락|폭등|급등|급락|상승|하락|올라|올랐|오른|오르|내려|내렸|내린|떨어|움직|나아|나았|낫|마감|마쳤|뛴|뛰|이어|이어지|볼|봤|될|돼|싶|함|어디|누가|나을|좋|나쁘|나빠)\w*|"
         r"프로|퍼|가능\w*|필요\w*|있어야|드나|들어|억|천만|천|만한|짜리|이하|예산|저렴\w*|바닥|고점|저점|꼭대기|정점|찍\w*|반토막|천장|구|동|군|시|읍|면|곳|편|쪽|뒤|후|내|우리|나|제|저|걸|건|게|데|수|년|달|개월|주|대체로|완전|진짜|정말|요|거야|거예요|으면|면")
STOCK_TALK = r"최고치\w*|최저치\w*|빠[졌지진]\w*|시기|때|움직임|보였\w*|어땠\w*|앞으로"  # 주가지수 답에서 이어 주는 말
STOCK = r"코스피|코스닥|증시|주가지수|주가|주식"
THEN = r"(?:20|19)\d\d\s*년(?:\s*\d{1,2}\s*월)?|재작년|작년(?!\s*(?:보다|대비|에\s*비|이랑|하고|과))|지난해|지난달|저번\s*달|\d{1,2}\s*월(?:달)?|\d+\s*년\s*전(?!\s*(?:보다|대비|에\s*비|이랑|하고|과))|어제|그제|지난\s*주"


def josa(word):
    """받침이 있으면 「은」, 없으면 「는」."""
    code = ord(word[-1]) - 0xAC00
    return "은" if word[-1].isdigit() or 0 <= code < 11172 and code % 28 else "는"  # 숫자로 끝나는 것은 날짜(「…31일」로 읽힘)


def lead(left, after="나머지만 답합니다."):
    """빼고 답한 것을 답 맨 앞에서 밝히는 문장. 뺀 것이 없으면 빈 문자열."""
    if not left:
        return ""
    left = left[:4]
    return ", ".join(f"「{w}」" for w in left) + f"{josa(left[-1])} 답에 넣지 못했습니다. " + (after + " " if after else "")


def _stem(word):
    """끝의 조사를 뗀 낱말. 한 글자만 남으면 그대로 둔다."""
    if re.search(r"[지물유단양증원고호]가$|코로나$|앞으로$", word):  # 공시지가 · 물가 · 유가의 「가」는 조사가 아니다
        return word
    return re.sub(rf"(?<=..)(?:{PART})+$", "", word) or word


def _pull(pattern, text, out):
    """text에서 pattern에 맞는 말을 out에 옮기고 뺀 글."""
    out += [" ".join(m[0].split()) for m in re.finditer(pattern, text)]
    return re.sub(pattern, " ", text)


def money_left(q, names, stock=False, trade=False):
    """집값(stock이면 주가지수) 답이 쓰지 못한 말. names는 답할 수 있는 지역 이름. trade는 「샀으면」 셈이라 산 뒤의 햇수를 쓴다."""
    out = []
    text = _pull(NOT_MONEY + ("" if stock else "|" + STOCK), q, out)
    text = re.sub(rf"(?<![가-힣])(?:{'|'.join(sorted(map(re.escape, names), key=len, reverse=True)) or '(?!)'})", " 집 ", text)  # 「얼마정도」의 「마정」은 지역이 아니다
    if trade:
        text = re.sub(r"\d+\s*년\s*(?:뒤|후|동안|간|전세|보유|살)\w*", " ", text)
    text = _pull(THEN, text, out)
    text = re.sub(r"(?:\d+\s*(?:년|달|개월)|(?<![가-힣])일\s*년)\s*(?:동안|사이|간|새|전|전에|전보다|만에)?", " ", text)
    text = re.sub(r"(?<![가-힣])(?:한|두|석|세|넉|네|반)\s*(?:달|해)\s*(?:동안|사이|간|새|전|만에)?", " ", text)
    text = _pull(r"\d+\s*평\w*|\d+\s*(?:㎡|제곱미터)\w*", text, out)
    known = re.compile(f"(?:{MONEY}|{NOUN}|{VERB}|{PART}|{MORE}{'|' + STOCK_TALK if stock else ''}|\\d+)+")
    out += [_stem(w) for w in re.findall(r"\w+", text) if not known.fullmatch(w)]
    return list(dict.fromkeys(out))


# 분석마다 답에 들어가는 갈래
SUBJECT = {"가격": rf"{PRICE}", "발전원": GEN, "날씨": r"날씨|기온|온도|일조\w*|햇빛|햇볕|더위|추위|더[운웠워]\w*|추[운웠워]\w*|덥\w*|춥\w*|폭염|한파",
           "수요": r"수요|사용량|소비량|피크|(?:많이|적게|덜|더)\s*(?:쓴|썼|쓰|써|쓸)\w*", "이상": r"평소\w*|특이\w*"}
USES = {"요약": {"수요"}, "비교": {"수요"}, "연도별": {"수요"}, "예측": {"수요"}, "며칠예측": {"수요"}, "이상": {"이상", "수요"}, "날씨관계": {"날씨", "수요"},
        "가격": {"가격"}, "가격예측": {"가격"}, "발전원": {"발전원"}}
GROUPED = r"(?:월|요일|계절)별|달마다|매달|요일마다"  # 요약 · 가격은 이 갈래로 나누어 답한다
BY = r"(?:주|분기)별|주마다"
ONE_DAY = r"[월화수목금토일]요일|공휴일|휴일|연휴"
CLOCK = r"출근(?:길|\s*시간)?|퇴근(?:길|\s*시간)?|새벽|아침|오전|점심때|점심|한낮|대낮|오후|저녁|(?<![가-힣])밤|(?<!\d)\d{1,2}\s*시(?!간)"


def power_left(q, kinds):
    """전력 답이 쓰지 못한 말. q는 날짜를 숫자로 고쳐 쓴 질문, kinds는 고른 분석들."""
    used = set().union(*(USES.get(k, set()) for k in kinds))
    out = []
    for name, pattern in SUBJECT.items():
        if name not in used:
            _pull(pattern, q, out)
    if "발전원" in used and "수요" not in used:  # 「석탄 아직도 많이 써?」의 「많이 써」는 전력수요가 아니라 그 발전원을 말한다
        out = [w for w in out if not re.fullmatch(r"(?:많이|적게|덜|더)\s*(?:쓴|썼|쓰|써|쓸)\w*", w)]
    if "가격" not in used and any(re.fullmatch(PRICE, w) for w in out):  # 「싸져」 하나가 「도매가격」과 「싼」으로 갈라져 있다
        out = ["도매가격"] + [w for w in out if not re.fullmatch(PRICE, w)]
    # 「추석 연휴」처럼 날짜로 고쳐 쓴 휴일은 이미 그 기간으로 답한다
    _pull(BY + ("" if set(kinds) <= {"요약", "가격"} else "|" + GROUPED) + r"|(?<!\d )(?<!\d)(?:" + ONE_DAY + ")", q, out)
    if not set(kinds) & {"요약", "가격", "비교", "날씨관계"}:
        _pull(r"평일|주말", q, out)
    if set(kinds) & {"발전원", "이상", "날씨관계", "연도별"}:
        _pull(CLOCK, q, out)
    _pull(r"\d+\s*(?:개|위|가지|곳)(?![가-힣])", q, out)
    return list(dict.fromkeys(w for w in out if w))
