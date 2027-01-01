"""「나스닥 얼마야?」 「S&P 500 1년 수익률」 「KODEX 200 3년 수익률」 「순자산이 큰 ETF」에 답한다.

숫자는 part5_money/etf.py가 낸 dashboard/us.json(미국 지수 넷)과 dashboard/etf.json(국내에 상장된 ETF 모두)에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
무엇을 살지, 앞으로 오를지는 말하지 않는다. 줄을 세울 때는 무엇으로 세웠는지와 무엇을 뺐는지를 함께 말한다.
"""

import re
from datetime import date

from .closed import us as us_open
from .facts import STOCKS, named, won_big
from .money import (AHEAD, BIG, DOWN, FELL, HIGH, LOW, NOT_AHEAD, UP, _bar, _line, _no, _table, asked_span, back_then, big_move, crossed, from_month, last_year, moved, no_deal, peak, runs, since, together, week)

ETFS, US = "dashboard/etf.json", "dashboard/us.json"
WAIT = "ETF와 미국 지수의 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["나스닥 1년 동안 얼마나 올랐어?", "KODEX 200 1년 수익률은?", "순자산이 가장 큰 ETF는?", "반도체 ETF 뭐 있어?", "코스피랑 나스닥 중에 뭐가 더 올랐어?"]
TIP = "앞으로 오를지는 이 자료로 알 수 없습니다."
FUND = r"(?i:ETF)s?|이티에프|상장\s*지수\s*펀드"

# ── 미국 지수 ──

INDEX = {"나스닥 100": r"나스[닥탁](?:\s*(?:100|백))?(?:\s*(?:종합)?\s*지수)?|(?i:NASDAQ)(?:\s*100)?", "S&P 500": r"(?i:S\s*&\s*P|(?<![A-Z])SP(?=\s*500)|(?<![A-Z])SNP(?![A-Z]))(?:\s*500)?(?:\s*지수)?|에스\s*(?:앤|엔|&)\s*피(?:\s*(?:500|오백))?(?:\s*지수)?",
         "다우": r"(?<![가-힣])다우(?!기술|데이|닝|키움)(?:\s*존스)?(?:\s*(?:산업\s*)?(?:평균\s*)?지수)?", "필라델피아 반도체": r"필라델피아(?:\s*반도체)?(?:\s*지수)?|(?<![가-힣])필반(?![가-힣])|(?<![A-Z])SOX(?![A-Z])|미국\s*반도체\s*지수"}
WALL = r"미국\s*(?:증시|주식\s*시장|주가\s*지수|주가|주식|지수|장)|미\s*증시|뉴욕\s*(?:증시|주식)|(?<![가-힣])미장(?![가-힣])|월가|나스닥\s*시장"
KOREA = {"코스피 200": r"코스피\s*200(?!\d)", "코스피": r"코스피(?!\s*200(?!\d))|국내\s*(?:증시|주식)|(?:한국|우리\s*나라)\s*(?:증시|주식)|국장(?![가-힣])", "코스닥": r"코스닥"}
FIRMS = r"애플|테슬라|엔비디아|마이크로소프트|구글|알파벳|아마존|메타(?!버스)|넷플릭스|AMD|인텔|팔란티어|TSMC|브로드컴|코카콜라|스타벅스|디즈니|나이키|버크셔|일라이\s*릴리|마이크론|오라클|퀄컴|아이온큐|월마트|코스트코|쿠팡"
SHARE = r"주가|주식|시가\s*총액|시총|수익률|상장|종가"
ABROAD = {"QQQ": "나스닥100", "TQQQ": "나스닥100레버리지", "QLD": "나스닥100레버리지", "SPY": "S&P500", "VOO": "S&P500", "IVV": "S&P500", "SPLG": "S&P500", "SCHD": "배당다우존스", "SOXX": "필라델피아반도체", "SOXL": "필라델피아반도체레버리지", "DIA": "다우존스30"}
OTHERS = {"니케이": ("일본의 니케이 지수", "니케이"), "닛케이": ("일본의 니케이 지수", "니케이"), "항셍": ("홍콩의 항셍 지수", "항셍"), "상해|상하이\\s*(?:종합|지수|증시)|(?i:CSI)\\s*300": ("중국의 주가지수", "CSI300"), "니프티|인도\\s*(?:증시|주식)": ("인도의 주가지수", "인도니프티"),
          "유로\\s*스[탁톡]스|유럽\\s*(?:증시|주식)": ("유럽의 주가지수", "유로"), "일본\\s*(?:증시|주식|주가)": ("일본의 주가지수", "일본"), "중국\\s*(?:증시|주식|주가)": ("중국의 주가지수", "차이나"), "베트남\\s*(?:증시|주식)": ("베트남의 주가지수", "베트남")}

SPANS = [("하루", 4, "하루(%)", r"오늘|어제|어젯\s*밤|간밤|밤사이|하루"), ("한 달", 6, "1달(%)", r"한\s*달|(?<!\d)1\s*(?:달|개월)|이번\s*달|이\s*달"), ("석 달", 7, "3달(%)", r"석\s*달|세\s*달|삼\s*개월|(?<!\d)3\s*(?:달|개월)|분기"),
         ("올해 들어", 8, "올해(%)", r"올해|금년|연초|올\s*한\s*해|연간"), ("1년 사이", 9, "1년(%)", r"(?<!\d)1\s*년|일\s*년|한\s*해|작년|지난해|전년"), ("3년 사이", 10, "3년(%)", r"(?<!\d)3\s*년|삼\s*년")]
WHEN = {"하루": "하루 사이", "한 달": "한 달 사이", "석 달": "석 달 사이"}
KEYS = {n: k for _, n, k, _ in SPANS} | {5: "주(%)"}


def md(d, today=None):
    d = date.fromisoformat(d)
    return f"{'' if today is None or d.year == today.year else f'{d.year}년 '}{d.month}월 {d.day}일"


def signed(v):
    return "-" if v is None else f"{v:+.1f}%"


def asked(q):
    """질문이 말한 기간. (「1년 사이」, etf.json의 칸 번호, us.json의 칸 이름)이나 None."""
    for w, n, k, pat in SPANS:
        if re.search(pat, q):
            return WHEN.get(w, w), n, k
    return None


def out(text, read, lines, charts, credit, asks=None):
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": lines, "그래프": charts, "예시": asks or ASKS[:3]}


def ahead(q):
    """앞일을 물었나. 「이번 주 어땠어?」는 지난 일이고, 「사면 얼마야」는 값을 물은 것이다."""
    return bool(re.search(AHEAD, re.sub(r"이번\s*주(?=.*[았었랐렸땠])|(?:사면|사려면|살려면)(?=\s*(?:얼마|몇))", " ", q)))


def tail(name):
    """이름의 끝소리. 받침이 없으면 「」, ㄹ이면 「ㄹ」, 그 밖의 받침이면 「ㅇ」. 끝의 괄호는 빼고, 숫자와 영어는 읽는 소리로 가른다(「500은」 「225는」)."""
    c = re.sub(r"\([^)]*\)|[^0-9A-Za-z가-힣]", "", name)[-1:]
    n = (ord(c) - 0xAC00) % 28 if "가" <= c <= "힣" else 8 if c and c in "178LR" else 1 if c and c in "036MN" else 0
    return "" if not n else "ㄹ" if n == 8 else "ㅇ"


def eun(name, a="은", b="는"):
    return name + (a if tail(name) else b)


def ro(name):
    return name + ("으로" if tail(name) == "ㅇ" else "로")


def fix(r, name, d, today):
    """코스피 · 코스닥에 맞춰 쓴 money.py의 문장을 이 지수에 맞춘다. 조사와 날짜 적는 법, 출처, 자료가 늦는 까닭이 다르다."""
    if isinstance(r, dict):
        return r | {"답": fix(r["답"], name, d, today), "읽은 뜻": fix(r["읽은 뜻"], name, d, today), "메모": [f"출처: {d['출처']}"], "예시": ASKS[:1] + ASKS[4:]}
    r = re.sub(r"코스피가", f"{name}가", r)  # peak와 big_move는 두 지수의 이름만 안다
    for a, b in (("은", "는"), ("이", "가"), ("을", "를")):
        r = re.sub(rf"{re.escape(name)}(?:{a}|{b})(?=\s)", lambda _: eun(name, a, b), r)  # noqa: B023
    r = re.sub(r"20\d\d-\d\d-\d\d", lambda m: md(m[0], today), r)
    return re.sub(r"\s*자료는 영업일 기준으로 하루 늦게 들어옵니다\.", "", r)


LATE = "미국 날짜로 적었고, 한국에는 하루나 이틀 늦게 들어옵니다."
NARROW = "나스닥에 오른 모든 회사를 담은 종합지수는 자료에 없어, 큰 회사 100곳으로 만든 나스닥 100으로 답합니다. "


def rate(name, x):
    """환율까지 넣으면. 원화로 산 ETF와 환율의 영향을 없앤 ETF의 1년을 나란히 말한다."""
    e = x.get("ETF")
    if not e:
        return ""
    (a, va), (b, vb) = e["원화"], e["환헤지"]
    return f"이 값에는 환율이 들어 있지 않습니다. 같은 지수를 따라가는 국내 ETF로 보면, 환율이 함께 들어간 {eun(a)} 1년 사이 {signed(va)}, 환율의 영향을 없앤 {eun(b)} {signed(vb)}입니다. "


MEAN = {"나스닥 100": "나스닥은 애플, 마이크로소프트, 엔비디아처럼 기술 회사가 많이 상장된 미국의 주식시장입니다. 나스닥 100은 그 가운데 금융회사를 뺀 큰 회사 100곳의 주가를 묶은 지수입니다. ", "S&P 500": "S&P 500은 미국의 큰 회사 500곳의 주가를 묶은 지수입니다. 회사가 클수록 많이 반영되고, 미국 증시 전체의 흐름을 볼 때 가장 많이 씁니다. ",
        "다우": "다우는 미국을 대표하는 회사 30곳의 주가를 묶은 지수입니다. 회사의 크기가 아니라 한 주의 값이 비쌀수록 많이 반영됩니다. ", "필라델피아 반도체": "필라델피아 반도체는 미국에 상장된 큰 반도체 회사 30곳의 주가를 묶은 지수입니다. "}


def index_table(us):
    return _table(["지수", "종가", "1달", "3달", "올해", "1년", "3년"], [(k, f"{x['종가']:,.2f}", *(signed(x[c]) for c in ("1달(%)", "3달(%)", "올해(%)", "1년(%)", "3년(%)"))) for k, x in us["지수"].items()])


def index(q, names, us, today):
    """미국 지수 하나."""
    name = names[0]
    x, at = us["지수"][name], md(us["지수"][name]["날"], today)
    bare = re.sub(INDEX[name], " ", q)  # 이름에 든 숫자(100 · 500)를 값이나 기간으로 읽지 않게
    front = NOT_AHEAD if ahead(bare) else ""
    front += NARROW if name == "나스닥 100" and not re.search(r"100|백", q) else ""
    if re.search(r"지금|현재|실시간|장중|선물|프리\s*(?:장|마켓)|몇\s*시", q):
        front += "거래되는 동안의 값은 없어 가장 최근 종가로 답합니다. "
    chart = [_line(f"{name} 달 끝 값", "", {name: x["달마다"]})]
    more = f"{at} 종가는 {x['종가']:,.2f}입니다. "
    if re.search(r"^[^?]{0,6}(?:뭐야|뭐예요|뭐에요|뭐지|무엇|무슨\s*뜻|뭔가요|뭔데|뜻)", bare.strip()):
        return out(f"{MEAN[name]}{more}1년 사이에는 {moved(x['1년(%)'])}. {LATE}", f"{name}의 뜻", index_table(us), chart, us["출처"], ASKS[:1] + ASKS[4:] + ASKS[1:2])
    if re.search(r"오늘|어제|어젯\s*밤|간밤|밤사이", bare) and (today - date.fromisoformat(x["날"])).days > 1:
        front += "그날의 값은 아직 들어오지 않아 가장 최근 종가로 답합니다. "
    if a := crossed(name, x, bare) or back_then(name, x, bare, today):
        return fix(a, name, us, today) | {"답": front + fix(a["답"], name, us, today)}
    if re.search(r"언제|날|며칠|때|적|최고|최저|고점|저점|바닥|꼭대기|천장", bare) and re.search(f"{HIGH}|{LOW}", bare):
        a = peak(name, x, not re.search(HIGH, bare), today.year if re.search(r"올해|금년", bare) else None)
        return fix(a, name, us, today) | {"답": front + fix(a["답"], name, us, today) + " 미국 날짜입니다."}
    if re.search(r"언제|날|며칠|때|달|역대", bare) and re.search(BIG, bare) and "가장 오른 날" in x:
        a = big_move(name, x, bool(re.search(FELL, bare)))
        return fix(a, name, us, today) | {"답": front + fix(a["답"], name, us, today)}
    said, (key, words) = asked(bare), asked_span(bare, x)
    if dated := from_month(name, x, bare, today):
        text = fix(dated, name, us, today) + " "
    elif re.search(r"(?:이번|지난|저번|금)\s*주(?!\s*식)|일주일|한\s*주", bare) and x.get("주 시작"):
        text = fix(week(name, x, bare, today), name, us, today) + " "
    elif words and not key and (long := since(name, x, words)):
        text = fix(long, name, us, today) + " "
    elif said and said[2] != "하루(%)" and x.get(said[2]) is not None:
        text = f"{eun(name)} {said[0]} {moved(x[said[2]])}. {more}" + ", ".join(f"{w} 전보다는 {signed(x[k])}" for w, k in (("한 달", "1달(%)"), ("1년", "1년(%)")) if k != said[2]) + "입니다. "
    elif key and not said and x.get(key) is not None:  # 5년 · 10년
        text = f"{eun(name)} {key[:-3]} 사이 {moved(x[key])}. {more}{runs(x, skip=(key[:-3],))}" + ("2020년 7월까지의 값은 달마다의 평균입니다. " if key == "10년(%)" and x.get("옛 값은 평균") else "")
    else:
        text = f"{name}의 {at} 종가는 {x['종가']:,.2f}이고, 하루 전보다 {moved(x['하루(%)'])}. {runs(x)}지난 1년 최고({x['1년 최고']:,.2f})보다는 {abs(x['최고에서(%)']):.1f}% 낮습니다. "
        text = text.replace("보다는 0.0% 낮습니다", "가 이 값입니다")
    return out(front + text + rate(name, x) + LATE, f"{name} 흐름", index_table(us), chart, us["출처"], ASKS[:1] + ASKS[4:] + ASKS[1:2])


def wall(q, us, today):
    """「미국 증시 어때?」. 지수 넷을 함께."""
    said = asked(q) or ("1년 사이", 9, "1년(%)")
    word, key = ("한 달 사이", "1달(%)") if not asked(q) else (said[0], said[2])
    v = sorted(((k, x[key]) for k, x in us["지수"].items() if x.get(key) is not None), key=lambda r: -r[1])
    front = NOT_AHEAD if ahead(q) else ""
    day = md(us["날"], today)
    text = f"미국의 주가지수는 {word} " + ", ".join(f"{k} {signed(p)}" for k, p in v) + f"입니다. {day} 종가까지 넣은 값입니다. "
    if key != "1년(%)":
        text += "1년 사이로 보면 " + ", ".join(f"{k} {signed(x['1년(%)'])}" for k, x in us["지수"].items()) + "입니다. "
    text += "환율은 넣지 않은 값입니다. " + LATE
    return out(front + text, f"미국 주가지수의 {word} 변화", index_table(us), [_bar(f"{word} 변화", "%", v)], us["출처"], ASKS[:1] + ASKS[4:])


# ── 국내에 상장된 ETF ──

BRAND = {"코덱스": "KODEX", "타이거": "TIGER", "킨덱스": "ACE", "KINDEX": "ACE", "케이비스타": "RISE", "KBSTAR": "RISE", "코세프": "KIWOOM", "KOSEF": "KIWOOM", "히어로즈": "KIWOOM", "아리랑": "PLUS", "ARIRANG": "PLUS", "타임폴리오": "TIME", "TIMEFOLIO": "TIME",
         "라이즈": "RISE", "에이스": "ACE", "쏠": "SOL", "하나로": "HANARO", "플러스": "PLUS", "키움": "KIWOOM", "원큐": "1Q", "마이티": "마이티", "코액트": "KoAct"}
SURE = r"코덱스|타이거(?!\s*(?:우즈|맘|새우))|킨덱스|케이비스타|코세프|(?i:KODEX|TIGER|KBSTAR|KINDEX|KOSEF|HANARO|ARIRANG|TIMEFOLIO)"  # 이 말만으로 ETF를 묻는 것이 분명한 이름
ADDED = r"(?:(?:레버리지|인버스)(?:\s*(?:이?랑|하고|와|과|및|나|,)?\s*(?:레버리지|인버스))?)\s*(?:ETF|이티에프|상품)?\s*(?:도|은|는|를|을)?\s*(?:다\s*)?(?:포함\S*|넣\S+|까지(?:\s*(?:다\s*)?(?:포함|넣|합)\S*)?|합쳐\S*|합해\S*|빼\S*|제외\S*|말고)"
TWICE = r"레버리지|인버스|2\s*[xX배]|곱\s*버스|선물\s*인버스"
THEME = {"금": r"금현물|골드|금선물|금액티브|KRX금", "은": r"은선물|실버", "채권": r"채권|국채|국고채|회사채|크레딧|종합채|통안|본드|전단채", "국채": r"국채|국고채", "배당": r"배당|고배당", "반도체": r"반도체|SOX", "파킹형": r"CD금리|KOFR|머니마켓|단기채|SOFR",
         "파킹": r"CD금리|KOFR|머니마켓|단기채|SOFR", "이차전지": r"2차전지|이차전지|배터리", "2차전지": r"2차전지|이차전지|배터리", "배터리": r"2차전지|이차전지|배터리", "원자력": r"원자력|원전|SMR", "원전": r"원자력|원전|SMR", "부동산": r"리츠|부동산", "중국": r"중국|차이나|CSI|항셍|과창판", "방산": r"방산|우주항공|K방산",
         "인공지능": r"AI|인공지능", "바이오": r"바이오|헬스케어|제약", "자동차": r"자동차|모빌리티|전기차|자율주행", "은행": r"은행", "조선": r"조선(?!미)", "곱버스": r"인버스2X", "나스닥": r"^(?!.*필라델피아).*나스닥", "S&P500": r"S&P500(?!.*(?:섹터|배당|헬스|에너지|금융|산업|필수))", "S&P": r"S&P500", "다우": r"다우존스|다우데일리"}
DROP = (r"ETFs?|이티에프|상장지수펀드|상품|종류|목록|국내|한국|우리나라|상장된?|상장|수익률?|수익|분배금?|얼마나?|얼마\S*|가격|시세|값|주가|종가|현재가|주식|지금|현재|요즘|요새|최근|오늘|어제|하루|이번|지난|저번|작년|올해|금년|연초|지난해|재작년|동안|사이|"
        r"\d+(?:년|달|개월|주|일)(?:동안|간|전|사이)?\S*|한|두|석|세|달|년|해|주|전|간|들어|대비|보다|비해|비교\S*|차이\S*|제일|가장|젤|많이|많은|크게|큰|커|커요|크지|크냐|크나요|작은|높은|낮은|좋은|나쁜|잘|오[르른]\S*|올랐\S*|올라\S*|내[리린]\S*|내렸\S*|떨어\S*|뛴|뛰었\S*|하락\S*|상승\S*|순위|상위|하위|top\d*|TOP\d*|\d+개|\d+등|"
        r"뭐\S*|무엇\S*|뭔\S*|무슨|어느|어떤|어디\S*|언제\S*|어때\S*|어땠\S*|어떻게|몇|있\S*|없\S*|주는\S*|주나\S*|준|줬\S*|주는데|나눠|알려\S*|보여\S*|찾아\S*|추천\S*|해\S*|줘\S*|주세요|좀|중에?\S*|가운데|더|덜|둘|것\S*|거\S*|게|건|수|요|야|은|는|이|가|을|를|의|에|도|만|로|으로|랑|이랑|과|와|하고|그리고|및|vs|VS|"
        r"순자산\S*|규모\S*|크기|덩치|시총|시가총액|거래\S*|거래량|활발\S*|인기\S*|유명\S*|살\S*|사\S*|팔\S*|투자\S*|괜찮\S*|전망\S*|샀\S*|벌\S*|넣\S*|관련|테마|쪽|담은|담긴|들어간|들어있는|따라가는|추종\S*|지수|펀드|최고\S*|최저\S*|고점|저점|통틀어|역대|나[오와왔]\S*|되\S*|돼\S*|됐\S*|나|내|왜|배당|돈|부자|되려면|하려면|포함\S*|까지|정도|그냥|혹시|궁금\S*|대한|제외\S*|빼고|말고|기준\S*|순(?:서|으로|대로)?\S*|정렬\S*|정리\S*|줄\s*세\S*")
PART = r"(?:이랑|랑|하고|과|와|은|는|이|가|을|를|의|에|도|만|로|으로|보다|이야|야|요|중에?|에서)"
FROM_BIG = 1000  # 오르내린 순서로 줄 세울 때 순자산이 이만큼(억 원)은 되는 것만


def norm(s):
    return re.sub(r"[^0-9A-Z가-힣]", "", s.upper())


def branded(q):
    """브랜드를 지금 이름으로 바꾼다. 한글로 적은 것과, 회사가 이름을 바꾸기 전의 것."""
    for a, b in BRAND.items():
        q = re.sub(rf"(?i)(?<![가-힣A-Z]){a}(?=[\s\dA-Z가-힣]|$)", b, q)
    q = re.sub(INDEX["S&P 500"].replace(r"(?:\s*지수)?", ""), " S&P500 ", q)
    q = re.sub(r"(?i)NASDAQ", "나스닥", q)
    return re.sub(r"곱\s*버스", "인버스2X", q)


def exact(q, d):
    """질문이 말한 ETF의 이름들과, 그 이름을 뺀 나머지. 긴 이름부터 맞춘다."""
    all_, got = d["종목"], []
    for code in re.findall(r"(?<![0-9A-Za-z])(\d{4}[0-9A-Z]\d)(?![0-9A-Za-z])", q):
        if name := next((k for k, v in all_.items() if v[0] == code), None):
            got.append((q.index(code), name))
            q = q.replace(code, " " * len(code))
    known = {norm(k): k for k in all_} | {norm(k): v for k, v in d["옛 이름"].items() if v in all_ and norm(k) not in {norm(n) for n in all_}}
    for text in (q, branded(q)):
        if got and text is not q:
            break
        where = [i for i, c in enumerate(text) if norm(c)]  # 붙여 쓴 글자가 원래 글의 어디였는지
        flat, left = norm(text), text
        for k in sorted((k for k in known if len(k) > 4 and k in flat), key=len, reverse=True):
            while (i := flat.find(k)) >= 0:
                a, b = where[i], where[i + len(k) - 1] + 1
                if k[-1].isdigit() and re.match(r"\d", text[b:]):  # 「KODEX 200」이 「KODEX 2000」에 맞지 않게
                    break
                if re.search(r"레버리지|인버스|2X", norm(text[b:b + 8])) and not re.search(r"레버리지|인버스", k) and not re.match(r"\s*(?:이랑|랑|과|와|하고|,|vs)", text[b:]):
                    break  # 「KODEX 반도체 레버리지」를 「KODEX 반도체」로 읽지 않는다
                got.append((a, known[k]))
                flat = flat[:i] + "\0" * len(k) + flat[i + len(k):]
                left = left[:a] + " " * (b - a) + left[b:]
        if got:
            q = left
    return list(dict.fromkeys(n for _, n in sorted(got))), q


def words(q):
    """질문에서 ETF의 이름이나 주제일 만한 낱말들."""
    found = []
    for w in re.findall(r"[0-9A-Za-z가-힣&+]+", re.sub(r"(20\d\d)\s*년|\d+\s*(?:년|달|개월|주|일)(?![가-힣]*전지)|반\s*년", " ", q)):
        w = re.sub(rf"(?i)(?<=.)ETF.*$", "", w)
        if re.fullmatch(f"(?i:{DROP})", w):
            continue
        s = re.sub(rf"(?<=..){PART}$", "", w)
        if s and not re.fullmatch(f"(?i:{DROP})", s):
            found.append(s)
    return found


def pattern(w):
    return THEME.get(w) or THEME.get(w.upper()) or re.escape(norm(w)) if w not in ("S&P500", "S&P") else r"S&?P500(?!.*(?:섹터|배당|헬스|에너지|금융|산업|필수))"


def alike(ws, d, brand=None):
    """낱말이 이름(이나 지수 이름)에 모두 든 ETF. 순자산이 큰 차례."""
    pats = [pattern(w) for w in ws]
    hit = lambda text: all(re.search(p, text) for p in pats)  # noqa: E731
    pool = [(k, v) for k, v in d["종목"].items() if not brand or norm(k).startswith(norm(brand))]
    same = [k for k, v in pool if v[13] and norm(v[13]) == norm("".join(ws)) and not re.search(r"레버리지|인버스", k)]
    if same:  # 「코스피 200 ETF」는 이름이 아니라 따라가는 지수를 말한 것이다
        return same
    clean = lambda k: re.sub(r"[^0-9A-Z가-힣&]", "", k.upper())  # noqa: E731
    got = [k for k, _ in pool if hit(clean(k))] or [k for k, v in pool if hit(clean(v[13] or ""))]
    if not any(re.search(TWICE, w) for w in ws):
        got = [k for k in got if not re.search(r"레버리지|인버스", k)] or got
    return got


def share(v):
    """지난 1년의 분배금으로 늘어난 몫(%)."""
    return None if v[9] is None or v[11] is None else round(((1 + v[11] / 100) / (1 + v[9] / 100) - 1) * 100, 1)


def gave(v):
    """「한 주에 약 415원(12번)」."""
    return f"한 주에 약 {v[16]:,}원({v[17]}번)" if v[17] else "없음"


def size(v):
    """억 원 → 「21.5조 원」."""
    return "자료 없음" if v is None else f"{v / 1e4:,.1f}조 원" if v >= 1e4 else f"{v:,}억 원"


def risky(name):
    if "단일종목" in name:
        return f"한 회사의 주가가 하루에 움직인 만큼을 두 배로 {'거꾸로 ' if '인버스' in name else ''}따라가는 상품입니다. 하루마다 다시 맞추므로, 오래 들고 있으면 그 회사의 주가와 크게 달라질 수 있습니다. "
    if re.search(r"인버스", name):
        n = "두 배로 " if "2X" in name.upper() else ""
        return f"인버스 상품이라 지수가 하루에 움직인 만큼을 {n}거꾸로 따라갑니다. 하루마다 다시 맞추므로, 오래 들고 있으면 지수가 내린 만큼 벌지 못할 수 있습니다. "
    if re.search(r"레버리지", name):
        return "레버리지 상품이라 지수가 하루에 움직인 만큼의 두 배를 따라갑니다. 하루마다 다시 맞추므로, 오래 들고 있으면 지수가 오른 만큼의 두 배가 되지 않습니다. "
    return ""


def etf_table(names, d, more=None):
    """more: 표에 없는 기간의 (칸 이름, 이름 → 값)."""
    return _table(["ETF", "종가", *([more[0]] if more else []), "하루", "1달", "올해", "1년", "3년", "순자산"], [(k, f"{v[1]:,}원", *([signed(more[1](k))] if more else []), signed(v[4]), signed(v[6]), signed(v[8]), signed(v[9]), signed(v[10]), size(v[2])) for k in names for v in (d["종목"][k],)])


def like_index(name, d):
    """달마다의 값이 있는 ETF를 money.py의 지수 꼴로."""
    if name not in d["흐름"]:
        return None
    v = d["종목"][name]
    s = {m: x for m, x in zip(d["달"], d["흐름"][name]) if x is not None}
    top = v[14][0] if v[14] else max(s.values())
    return {"날": d["날"], "종가": v[1], "달마다": s, "1년(%)": v[9], "1년 최고": top, "최고에서(%)": round((v[1] / top - 1) * 100, 1)}


def payout(name, v):
    """지난 1년의 분배금 한 문장."""
    if not v[17]:
        return f"{eun(name)} 지난 1년 사이 분배금을 나눠 준 적이 없습니다. "
    return f"{eun(name)} 지난 1년 동안 분배금을 {v[17]}번, {'모두 합쳐 ' if v[17] > 1 else ''}한 주에 약 {v[16]:,}원 나눠 줬습니다. 분배금이 빠진 날 값이 얼마나 낮게 시작했는지로 계산한 것이라 실제와 몇 원씩 다를 수 있습니다. "


def single(q, name, d, today, front=""):
    v, at = d["종목"][name], md(d["날"], today)
    x = like_index(name, d)
    q_ = re.sub(r"(?<!\d)\d+\s*배", " ", q)
    said, words_ = asked(q_), asked_span(q_, {KEYS[n]: 0 for n in KEYS})
    front = no_deal(q, today) + front + (NOT_AHEAD if ahead(q_) else "")
    is_ = eun(name)
    price = f"{at} 종가는 {v[1]:,}원입니다. "
    won = lambda s: re.sub(r"(\d)\.00(?=\D)", r"\1원", s).replace("원로", "원으로").replace("원이고", "원이고")  # noqa: E731
    text, whole = "", ""
    if m := re.search(r"(?<![\d.,])(\d[\d,]*)\s*(만)?\s*주(?=\s|[?.!]|$|면|를|이면|있|사)(?!\s*(?:전|후|뒤|동안|사이|째|간))", q_):
        many = int(m[1].replace(",", "")) * (10_000 if m[2] else 1)
        if 0 < many <= 10**8:
            text = f"{name} {many:,}주는 {won_big(many * v[1])}입니다. 세금과 수수료는 넣지 않았습니다. {price}"
    if not text and re.search(rf"{HIGH}|{LOW}|최고가|최저가|신고가|신저가", q_) and v[14]:
        low = not re.search(rf"{HIGH}|최고가|신고가", q_)
        (a, on), (b, off) = (v[15], v[14]) if low else (v[14], v[15])
        text = f"{name}의 지난 1년 {'최저가' if low else '최고가'}는 {a:,}원({md(on, today)})입니다. " + ("지금이 그 값입니다. " if a == v[1] else f"지금은 그보다 {abs(v[1] / a - 1) * 100:.1f}% {'높' if v[1] > a else '낮'}습니다. ") + f"{'최고가' if low else '최저가'}는 {b:,}원({md(off, today)})이었습니다. 날마다의 종가로 찾았습니다. {price}"
    if not text and re.search(r"순자산|규모|크기|덩치|시가\s*총액|시총", q_):
        n = list(d["종목"]).index(name) + 1
        text = f"{name}의 순자산은 {size(v[2])}이고, 국내 ETF {len(d['종목']):,}개 가운데 {n:,}번째로 큽니다. {price}"
    if not text and x and (dated := from_month(name, x, q_, today) if not (said and said[1] == 9 and not re.search(r"월|부터", q_)) else ""):
        text = won(fix(dated, name, d, today)) + " "
    far = (d.get("길게") or {}).get(name) or [None, None, ""]  # [5년 사이의 변화, 2020년부터(그 뒤 상장했으면 그날부터)의 변화, 첫날]
    if not text and far[2] and re.search(r"(?<!\d)(?:[5-9]|1\d|20)\s*년(?!\s*[채만])|(?:오|십|다섯|열)\s*(?:년|해)|상장\S*\s*(?:때|후|뒤|이후|부터)|(?:전체|모든)\s*기간|역대|지금까지", q_):
        five = far[0] is not None and re.search(r"(?<!\d)5\s*년|오\s*년|다섯\s*해", q_)
        text = (f"{is_} 5년 사이 {moved(far[0])}. " if five else ("" if far[2] > "2020-01-10" else "ETF의 값은 2020년부터만 있어 그때부터의 변화로 답합니다. ") + f"{is_} {'자료가 처음 있는 ' if far[2] > '2020-01-10' else ''}{md(far[2], today)}부터 {at}까지 {moved(far[1])}. ")
        text += price + together([(a, p) for a, p in (("한 달", v[6]), ("1년", v[9]), ("3년", v[10]), *(() if five else (("5년", far[0]),))) if p is not None])
    if not text and x and words_[1] and not words_[0] and (long := since(name, x, words_[1])):
        text = won(fix(long, name, d, today)) + " "
    if not text and words_[1] and not words_[0] and not re.search(r"어제|오늘", q_):  # 어제와 오늘은 아래에서 하루의 변화로 답한다
        front += "정해진 기간의 변화만 있어 1년 사이로 답합니다. "
    if not text and re.search(r"(?:이번|지난|저번|금)\s*주(?!\s*식)|일주일|한\s*주", q_):
        text = f"{is_} {md(d['비교한 날']['주'], today)}보다 {moved(v[5])}. {price}" if v[5] is not None else ""
    if not text:
        w, n, _ = said or ("하루 사이", 4, "")
        if not said:  # 기간을 말하지 않았으면 하루의 변화를 먼저, 그다음 짧은 기간부터
            text = f"{name}의 {at} 종가는 {v[1]:,}원이고, 하루 전보다 {moved(v[4])}. " if v[4] is not None else f"{name}의 {price}"
        elif v[n] is None:
            text = f"{name}의 {price}{w}의 변화는 그때 상장하지 않아 비교하지 못합니다. "
        elif n == 4:
            text = f"자료에 있는 마지막 거래일인 {at}에 {is_} {moved(v[4])}. 종가는 {v[1]:,}원입니다. "
        else:
            text = f"{is_} {w} {moved(v[n])}. {price}"
        if n in (9, 10):
            gain = v[11 if n == 9 else 12]
            whole = f"나눠 준 분배금으로 같은 ETF를 다시 샀다고 치면 {w} {signed(gain)}입니다. " if gain is not None and abs(gain - v[n]) >= .1 else ""
        rest = [(a, p) for a, i, p in (("한 달", 6, v[6]), ("1년", 9, v[9]), ("3년", 10, v[10]), ("5년", 0, far[0])) if i != n and p is not None]
        text += whole + together(rest)
    if re.search(r"분배금|배당", q_) and "분배금" not in text and v[11] is not None and v[9] is not None:
        text = payout(name, v) + text
    elif re.search(r"분배금|배당", q_) and v[17] is not None:
        text = payout(name, v) + text
    if "순자산은" not in text:
        text += f"순자산은 {size(v[2])}입니다. "
    if v[13] and norm(v[13]) not in norm(name):
        text += f"따라가는 지수는 「{v[13]}」입니다. "
    chart = [_line(f"{name} 달 끝 값", "원", {name: x["달마다"]})] if x else [_bar("변화", "%", [(a, v[i]) for a, i in (("1달", 6), ("3달", 7), ("올해", 8), ("1년", 9), ("3년", 10)) if v[i] is not None])]
    return out(front + text + risky(name) + TIP, f"{name}의 변화", etf_table([name], d), chart, d["출처"], ASKS[1:4])


def versus(q, sides, credit, rows, front=""):
    """여럿을 같은 기간의 변화로 비교한다. sides: [(이름, {칸: 값}, 날)]."""
    w, _, key = asked(q) or ("1년 사이", 9, "1년(%)")
    if (m := re.search(r"(?<!\d)(5|10)\s*년", q)) and all(s[1].get(f"{m[1]}년(%)") is not None for s in sides):
        w, key = f"{m[1]}년 사이", f"{m[1]}년(%)"
    front += NOT_AHEAD if ahead(q) else ""
    fell = bool(re.search(DOWN, q)) and not re.search(r"오른|올랐|올라", q)
    if any(s[1].get(key) is None for s in sides) and key == "3년(%)" and all(s[1].get("1년(%)") is not None for s in sides):
        front, w, key = front + "3년 전에는 상장하지 않은 것이 있어 1년 사이로 비교합니다. ", "1년 사이", "1년(%)"
    v = sorted(((k, x[key]) for k, x, _ in sides if x.get(key) is not None), key=lambda r: r[1] if fell else -r[1])
    if len(v) < 2:
        return _no(f"{', '.join(k for k, *_ in sides)}의 {w} 변화는 자료가 모자라 비교하지 못합니다.") | {"예시": ASKS}
    best, p = v[0]
    most = "더" if len(v) == 2 else "가장"
    how = (f"{most} 많이 내렸습니다" if p < 0 else f"{most} 적게 올랐습니다") if fell else f"{most} 많이 올랐습니다" if p > 0 else f"{most} 적게 내렸습니다"
    text = (f"{w} {'두 쪽이 똑같이 움직였습니다' if v[0][1] == v[1][1] and len(v) == 2 else f'{eun(best, "이", "가")} {how}'}. " + ", ".join(f"{eun(k)} {signed(r)}" for k, r in v) + "입니다. ")
    days = {}
    for k, _, at in sides:
        days.setdefault(at, []).append(k)
    text += "".join(f"{', '.join(ks)}: {at} 종가. " for at, ks in days.items()) if len(days) > 1 else f"{next(iter(days))} 종가까지 넣은 값입니다. "
    return out(front + text + ("미국 지수에는 환율이 들어 있지 않습니다. " if any(k in INDEX for k, *_ in sides) else "") + TIP, f"{', '.join(k for k, *_ in sides)}의 {w} 변화", rows, [_bar(f"{w} 변화", "%", v)], credit, ASKS[:3])


def period(q, names, d):
    """줄 세울 기간과 그 값을 읽는 법. 말하지 않았으면 화면의 순위처럼 하루."""
    all_, far = d["종목"], d.get("길게") or {}
    if re.search(r"(?<!\d)5\s*년|오\s*년|다섯\s*해", q) and any((far.get(k) or [None])[0] is not None for k in names):
        return "5년 사이", lambda k: (far.get(k) or [None])[0]
    if re.search(r"이번\s*주|일주일|(?<!\d)1\s*주일?(?![가-힣])|한\s*주(?![가-힣])", q) and any(all_[k][5] is not None for k in names):
        return "이번 주 들어", lambda k: all_[k][5]
    w, n, _ = asked(q) or (("한 달 사이", 6, "") if re.search(r"요즘|요새|최근", q) else ("1년 사이", 9, "") if re.search(r"수익률", q) or all(all_[k][4] is None for k in names) else ("하루 사이", 4, ""))
    return w, lambda k: all_[k][n]


def ranked(q, names, d, today, what, front=""):
    """ETF를 줄 세운다. 말하지 않으면 순자산이 큰 차례."""
    all_, at = d["종목"], md(d["날"], today)
    front += "무엇을 살지는 답하지 않습니다. " if re.search(rf"{AHEAD}|괜찮|좋[은아]", re.sub(r"이번\s*주(?=.*(?:오른|내린|떨어진|거래된))", " ", q)) else ""
    fell = bool(re.search(DOWN, q)) and not re.search(r"오른|올랐|올라", q)
    if re.search(r"거래(?:량|대금|가)|활발|많이\s*(?:사고\s*파|거래)", q):
        v = sorted(names, key=lambda k: -(all_[k][3] or 0))
        text = f"{at}에 가장 많이 거래된 {eun(what)} {v[0]}({size(all_[v[0]][3])})입니다. 그다음은 " + ", ".join(f"{k}({size(all_[k][3])})" for k in v[1:5]) + "입니다. 거래된 금액의 순서입니다. "
        return out(front + text + TIP, f"{what}의 거래대금 순위", etf_table(v[:20], d), [_bar("거래대금", "억 원", [(k, all_[k][3]) for k in v[:10]])], d["출처"], ASKS[1:4])
    if re.search(r"(?:분배금?|배당)\s*(?:률|율|금|수익률)?\S*\s*(?:\S+\s+)?(?:많|높|순위|큰|제일|가장)|(?:많|높|제일|가장)\S*\s*(?:\S+\s+)?(?:분배|배당)|분배율|배당률|배당\s*수익률", q):
        big = [k for k in names if (all_[k][2] or 0) >= FROM_BIG and all_[k][17]]
        v = sorted(big or [k for k in names if all_[k][17]], key=lambda k: -share(all_[k]))
        if v:
            say = lambda k: f"{k}({share(all_[k]):.1f}%, {all_[k][17]}번)"  # noqa: E731
            text = f"{what} 가운데 지난 1년 동안 분배금을 가장 많이 나눠 준 것은 {say(v[0])}입니다. " + (f"그다음은 {', '.join(map(say, v[1:5]))}입니다. " if len(v) > 1 else "") + "괄호는 분배금이 값의 몇 퍼센트였는지와 나눠 준 횟수입니다. "
            text += (f"순자산이 {FROM_BIG:,}억 원 이상인 {len(big):,}개를 비교했습니다. " if big else "") + f"분배금이 많아도 값이 내리면 손해를 볼 수 있습니다. 1년 사이 값의 변화는 {', '.join(f'{k} {signed(all_[k][9])}' for k in v[:3])}입니다. "
            return out(front + text + TIP, f"{what}의 분배금 순위", _table(["ETF", "분배금", "횟수", "1년(값만)", "1년(분배금까지)", "순자산"], [(k, f"{share(all_[k]):.1f}%", all_[k][17], signed(all_[k][9]), signed(all_[k][11]), size(all_[k][2])) for k in v[:20]]),
                       [_bar("지난 1년의 분배금", "%", [(k, share(all_[k])) for k in v[:10]])], d["출처"], ASKS[1:4])
    if fell or re.search(rf"{UP}|수익률?|(?<!분)배당률|벌", q):
        from .facts import held
        q, swapped = held(q, d["날"])
        w, get = period(q, names, d)
        front += swapped
        big = [k for k in names if (all_[k][2] or 0) >= FROM_BIG and all_[k][3] and get(k) is not None]
        few = len(big) < 3
        v = sorted((k for k in names if get(k) is not None) if few else big, key=lambda k: get(k) if fell else -get(k))
        if not v:
            return _no(f"{what} 가운데 {w}의 변화를 비교할 수 있는 것이 없습니다.") | {"예시": ASKS}
        if fell and get(v[0]) >= 0:
            head = f"{what} 가운데 {w} 내린 것은 없습니다. 가장 적게 오른 것은 {v[0]}({signed(get(v[0]))})입니다. "
        else:
            head = f"{what} 가운데 {w} 가장 많이 {'내린' if fell else '오른' if get(v[0]) > 0 else '덜 내린'} 것은 {v[0]}({signed(get(v[0]))})입니다. ".replace("많이 덜", "덜")
        text = head + (f"그다음은 {', '.join(f'{k}({signed(get(k))})' for k in v[1:5])}입니다. " if len(v) > 1 else "")
        text += ("" if few else f"순자산이 {FROM_BIG:,}억 원 이상이고 그날 거래된 {len(big):,}개를 비교했습니다. ") + ("분배금을 나눠 준 날은 그만큼을 뺀 값과 비교했습니다. " if w == "하루 사이" else "") + f"{at} 종가 기준입니다. 지난 기록의 순서이고, 사라는 뜻이 아닙니다. "
        return out(front + text, f"{what}의 {w} 변화 순위", etf_table(v[:20], d, None if w in ("하루 사이", "한 달 사이", "올해 들어", "1년 사이", "3년 사이") else (w.replace(" 사이", ""), get)), [_bar(f"{w} 변화", "%", [(k, get(k)) for k in v[:10]])], d["출처"], ASKS[1:4])
    v = names
    text = f"{what} 가운데 순자산이 가장 큰 것은 {v[0]}({size(all_[v[0]][2])})입니다. " + (f"그다음은 {', '.join(f'{k}({size(all_[k][2])})' for k in v[1:5])}입니다. " if len(v) > 1 else "")
    text += f"모두 {len(v):,}개이고, {at} 기준입니다. " if len(v) > 1 else f"{at} 기준입니다. "
    y = [(k, all_[k][9]) for k in v[:5] if all_[k][9] is not None]
    if re.search(r"분배금|배당금", q) and all_[v[0]][17] is not None:
        text += "지난 1년 동안 나눠 준 분배금은 " + ", ".join(f"{k} {gave(all_[k])}" for k in v[:3] if all_[k][17] is not None) + "입니다. "
    text += "1년 사이의 변화는 " + ", ".join(f"{k} {signed(p)}" for k, p in y) + "입니다. " if y else ""
    return out(front + text + TIP, f"순자산이 큰 {what}", etf_table(v[:20], d), [_bar("순자산", "조 원", [(k, round((all_[k][2] or 0) / 1e4, 2)) for k in v[:10]])], d["출처"], ASKS[1:4])


def meaning(q, d):
    """「ETF가 뭐야?」 「레버리지 ETF 위험해?」."""
    what = r"(?:이|가|은|는|란|이란|이라는\s*게)?\s*(?:도대체\s*)?(?:뭐(?!가|\s*있|\s*사)|무엇|무슨\s*뜻|뜻)"
    n = len(d["종목"])
    if re.search(rf"(?:{TWICE})(?:\s*(?:{FUND}))?{what}|(?:{TWICE})[^?]*(?:위험|오래|장기|괜찮|차이|왜)", q):
        text = ("레버리지 ETF는 지수가 하루에 움직인 만큼의 두 배를, 인버스 ETF는 그 반대를 따라가도록 만든 상품입니다. 하루마다 다시 맞추므로 오래 들고 있으면 처음과 끝만 비교한 지수의 두 배나 반대가 되지 않습니다. "
                "예를 들어 지수가 하루 10% 내렸다가 이튿날 11.1% 올라 제자리로 돌아와도, 두 배로 움직인 레버리지는 20% 내렸다가 22.2% 올라 처음보다 2.2% 낮아집니다. ")
        return out(text, "레버리지와 인버스 ETF의 뜻", [], [], d["출처"], ["레버리지 ETF 뭐 있어?", *ASKS[1:3]])
    if re.search(rf"커버드\s*콜{what}", q):
        return out("커버드콜 ETF는 주식을 들고 있으면서, 앞으로 오를 몫의 일부를 미리 팔아(콜옵션) 받은 돈을 분배금으로 나눠 주는 상품입니다. 분배금이 많은 대신, 주가가 크게 오를 때는 덜 오르고 내릴 때는 함께 내립니다. ", "커버드콜 ETF의 뜻", [], [], d["출처"], ["커버드콜 ETF 뭐 있어?", *ASKS[1:3]])
    if re.search(rf"(?:{FUND}){what}|(?:{FUND})\s*(?:이랑|랑|하고|과|와)\s*(?:일반\s*|개별\s*)?(?:주식|펀드)[^?]*(?:차이|달라|다른|다르)|(?:주식|펀드)\s*(?:이랑|랑|하고|과|와)\s*(?:{FUND})[^?]*(?:차이|달라|다른|다르)", q):
        big = list(d["종목"])[:2]
        text = (f"ETF는 여러 주식이나 채권을 한데 담아 주식처럼 사고파는 펀드입니다. 코스피 200 같은 지수를 그대로 따라가는 것이 많고, 산 사람은 담긴 회사들이 나눠 준 돈을 분배금으로 받습니다. "
                f"국내에 상장된 것은 {n:,}개이고, 순자산이 가장 큰 것은 {big[0]}({size(d['종목'][big[0]][2])}), 그다음은 {big[1]}({size(d['종목'][big[1]][2])})입니다. ")
        return out(text, "ETF의 뜻", etf_table(list(d["종목"])[:10], d), [], d["출처"], ASKS[1:4])
    return None


def index_side(name, us, market, today):
    if name in us["지수"]:
        x = us["지수"][name]
        return name, x, md(x["날"], today) + "(미국 날짜)"
    x = ((market or {}).get("지수") or {}).get(name)
    return (name, x, md(x["날"], today)) if x else None


def rows_of(sides):
    return _table(["이름", "1달", "3달", "올해", "1년", "3년"], [(k, *(signed(x.get(c)) for c in ("1달(%)", "3달(%)", "올해(%)", "1년(%)", "3년(%)"))) for k, x, _ in sides])


def reply(q, data, today):
    if data.live is None:
        return None
    if re.search(rf"(?:{FIRMS}|{SURE}|니케이|에이스)[가-힣]|[가-힣](?:{FIRMS}|니케이)", q) and not re.search(FUND, q) and (d := data.live.get(STOCKS)):  # 메타랩스, 타이거일렉, 하나마이크론, 컴퍼니케이는 상장된 회사의 이름이다
        q = " ".join(w for w in q.split() if not named(w, d["종목"]))
    fund, sure, wall_ = re.search(FUND, q), re.search(SURE, q), re.search(WALL, q)
    ours = [k for k, pat in INDEX.items() if re.search(pat, q)]
    away = next((k for k in ABROAD if re.search(rf"(?i)(?<![A-Z]){k}(?![A-Z])", q)), None)
    other = next((v for k, v in OTHERS.items() if re.search(k, q)), None)
    firm = re.search(FIRMS, q) if re.search(SHARE, q) else re.search(r"테슬라|엔비디아|팔란티어|마이크로소프트|알파벳|넷플릭스|TSMC|브로드컴|버크셔|아이온큐|마이크론|쿠팡", q) if re.search(rf"얼마|어때|{UP}|{DOWN}", q) and not re.search(r"충전|요금|구독|배터리|차\b|모델", q) else None
    what = re.search(rf"(?:{TWICE}|커버드\s*콜)(?:\s*상품)?(?:이|가|은|는|란|이란)?\s*(?:뭐|무엇|무슨\s*뜻|뜻)", q)
    maybe = re.search(r"(?<![가-힣A-Za-z])(?i:RISE|ACE|SOL|PLUS|KIWOOM|TIME|1Q|KoAct|마이티|라이즈|에이스|쏠|플러스|키움|하나로|아리랑|히어로즈)\s*[0-9A-Za-z가-힣&]", q) and re.search(rf"{SHARE}|얼마|{UP}|{DOWN}|분배금|배당|가격|순자산|어때", q) or re.search(r"(?<![\dA-Za-z])\d{4}[0-9A-Z]\d(?![\dA-Za-z])", q)
    if not (what or fund or sure or wall_ or ours or away or other or firm or maybe) or re.search(r"금리|환율|(?<!원)전력|SMP|채용|취업|본사|여행|항공|유학|이민|축제|맛집|날씨", re.sub(r"CD\s*금리|금리\s*(?=(?i:ETF)|액티브)|전력\s*(?:기기|인프라|설비|핵심|망|(?=(?i:ETF)))", "", q)):
        return None
    if (wall_ or ours) and not (fund or sure) and re.search(r"문\s*(?:을\s*)?(?:여[나니는]|열)|(?:여[나니]|열어|열려|열리나|쉬[나니어는]|개장|쉴까)(?:요)?\s*[?.!]*$|휴장|쉬는\s*날|개장\s*시[간각]|(?:몇\s*시|언제)\S*\s*(?:여[나니는]|열|시작|개장|끝나|닫|마감)|(?:오늘|내일|모레|요일|\d\s*일)(?:에|은|도|에도|에는)?\s*(?:하나|하니|하냐|해|합니까)(?:요)?\s*[?.!]*$", q):
        return us_open(q, today)
    if what or fund or sure or maybe or away or other:
        d = data.live.get(ETFS)
        if not d:
            return _no(WAIT) if what or fund or sure or away or other else None
        if r := funds(q, d, data, today, fund, sure, away, other):
            return last_year(r, d["날"], today)
        if fund or sure or away:
            return _no("그 ETF를 찾지 못했습니다. 상장된 이름이나 여섯 자리 코드를 적어 주세요. 국내에 상장된 ETF만 자료에 있습니다.") | {"예시": ASKS[1:4]}
    if not (ours or wall_ or firm):
        return None
    us = data.live.get(US)
    if not us:
        return _no(WAIT)
    if firm:
        return _no(f"{eun(firm[0])} 미국 회사라 주가가 자료에 없습니다. 미국 주가지수인 나스닥 100, S&P 500, 다우, 필라델피아 반도체와 국내에 상장된 ETF는 답할 수 있습니다.") | {"예시": ASKS}
    both = [k for k, pat in KOREA.items() if re.search(pat, q)]
    if wall_ and not ours and both:
        ours = ["S&P 500", "나스닥 100"]
    if both or len(ours) > 1:
        sides = [s for k in (*both, *ours) if (s := index_side(k, us, (data.money or {}).get("market"), today))]
        return last_year(versus(q, sides, us["출처"] + (", 금융위원회 지수시세정보" if both else ""), rows_of(sides)), us["날"], today)
    return last_year(index(q, ours, us, today) if ours else wall(q, us, today), us["날"], today)


def funds(q, d, data, today, fund, sure, away, other):
    """ETF를 물은 것의 답. 알아듣지 못하면 None."""
    if r := meaning(q, d):
        return r
    names, left = exact(q, d)
    if re.search(r"수수료|보수|세금|과세|양도세|배당세", q):
        return _no("ETF의 보수(수수료)와 세금은 자료에 없습니다. 값과 순자산, 기간마다의 변화, 지난 1년의 분배금은 답할 수 있습니다.") | {"예시": ASKS[1:4]}
    all_ = d["종목"]
    if names:
        beside = [k for k, pat in {**KOREA, **INDEX}.items() if re.search(pat, left)] if re.search(r"보다|비교|중에?\s|어느|뭐가|차이|[이하]?랑\s|하고\s|[와과]\s|vs", q) else []
        if len(names) > 1 or beside:
            sides = [(k, {KEYS[n]: all_[k][n] for n in KEYS} | {"5년(%)": ((d.get("길게") or {}).get(k) or [None])[0]}, md(d["날"], today)) for k in names]
            us = data.live.get(US) if any(k in INDEX for k in beside) else {"지수": {}}
            sides += [s for k in beside if (s := index_side(k, us or {"지수": {}}, (data.money or {}).get("market"), today))]
            if len(sides) > 1:
                return versus(left, sides, d["출처"], etf_table(names, d) if not beside else rows_of(sides))
        return single(left, names[0], d, today)
    if away:
        near = alike([ABROAD[away].replace("레버리지", ""), *(["레버리지"] if "레버리지" in ABROAD[away] else [])], d)
        front = f"{eun(away)} 미국에 상장된 ETF라 자료에 없습니다. "
        return single(q, near[0], d, today, front + "비슷한 지수를 따라가는 국내 ETF 가운데 가장 큰 것으로 답합니다. ") if near else _no(front + "국내에 상장된 ETF와 미국 주가지수는 답할 수 있습니다.") | {"예시": ASKS}
    if other and not fund and not sure:
        near = alike([other[1]], d)
        return single(re.sub("|".join(OTHERS), " ", q), near[0], d, today, f"{eun(other[0])} 자료에 없습니다. 그 나라의 지수를 따라가는 국내 ETF 가운데 가장 큰 것으로 답합니다. ") if near else None
    said = branded(q)
    both = re.search(ADDED, said)  # 「레버리지까지 넣어서」 「인버스 빼고」. 이름에 그 말이 든 ETF를 찾으라는 뜻이 아니다
    said = re.sub(ADDED, " ", said)
    brand = next((b for b in dict.fromkeys(("KODEX", "TIGER", *BRAND.values())) if re.search(rf"(?i)(?<![가-힣A-Z]){b}(?![A-Z])", said)), None)
    rest = words(re.sub(rf"(?i)(?<![가-힣A-Z]){brand}(?![A-Z])", " ", said) if brand else said)
    if brand and rest:
        near = alike(rest, d, brand)
        if not near:
            return _no(f"이름에 「{' '.join(rest)}」{'이' if tail(rest[-1]) else '가'} 든 {brand} ETF를 찾지 못했습니다. 상장된 이름을 그대로 적어 주세요.") | {"예시": ASKS[1:4]} if fund or sure else None
        plain = re.sub("|".join(map(re.escape, rest)), " ", said)
        if len(near) > 1 and re.search(r"뭐\s*(?:가\s*)?있|종류|목록|어떤\s*(?:게|것)|가장|제일|순위", q):
            return ranked(plain, near, d, today, f"이름에 「{' '.join(rest)}」{'이' if tail(rest[-1]) else '가'} 든 {brand} ETF")
        more = f"이름이 비슷한 것이 {len(near)}개 있어, 그중 순자산이 가장 큰 {ro(near[0])} 답합니다. " if len(near) > 1 else ""
        return single(plain, near[0], d, today, more)
    if not fund and not sure:
        return None
    if not rest and re.search(r"배당(?!\s*(?:금|률|율|수익률))", said) and not brand and not re.search(r"배당\S*\s*(?:많|높|제일|가장|순위)|(?:많|높|제일|가장)\S*\s*배당", said):
        rest = ["배당"]
    if rest and re.fullmatch(r"월\s*(?:배당|분배)\S*", rest[0]):  # 지난 1년에 열 번 넘게 나눠 준 것
        near = [k for k, v in all_.items() if (v[17] or 0) >= 10]
        return ranked(re.sub(r"월\s*(?:배당|분배)", " ", said), near, d, today, "달마다 분배금을 나눠 준 ETF") if near else None
    if rest:
        near = alike(rest, d)
        if not near:
            return _no(f"이름이나 따라가는 지수에 「{' '.join(rest)}」{'이' if tail(rest[-1]) else '가'} 든 ETF를 찾지 못했습니다. 반도체, 배당, 미국, 채권처럼 짧은 낱말로 물어봐 주세요.") | {"예시": ASKS[1:4]}
        return ranked(re.sub("|".join(map(re.escape, rest)), " ", said), near, d, today, f"「{' '.join(rest)}」 ETF")
    pool = [k for k in all_ if (not brand or norm(k).startswith(norm(brand)))]
    if both and re.search(r"포함|넣|까지|합쳐|합해", both[0]):
        return ranked(said, pool, d, today, f"레버리지와 인버스를 넣은 {brand or '국내에 상장된'} ETF")
    plain = [k for k in pool if not re.search(r"레버리지|인버스", k)]
    r = ranked(said, plain, d, today, f"{brand} ETF" if brand else "국내에 상장된 ETF")
    return r | {"답": r["답"] + " 하루 변화의 몇 배나 반대로 움직이는 레버리지와 인버스는 뺐습니다."}
