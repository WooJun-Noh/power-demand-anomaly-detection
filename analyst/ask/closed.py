"""「내일 은행 문 열어?」 「1월 1일에 주식시장 하나」 「설날에 마트 여나」에 답한다.

달력만 본다. 은행과 관공서, 주식시장은 쉬는 날이 정해져 있어 여는지 말하고, 마트와 식당은 가게마다 달라 그날이 공휴일인지까지만 말한다.
약국 · 병원은 doors.py가, 도서관 · 박물관은 visit.py가 여는 시간 자료로 답한다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import date, timedelta

import holidays

from . import days
from .live import eun
from .sky import ga
from .sun import when
from .words import HOLIDAY, holiday

ASKS = ["다음 공휴일 언제야?", "부평구에 1월 1일에 여는 약국 있어?", "서울에 새해 첫날 여는 박물관은?"]
OFFICE = r"은행|우체국|주민\s*센터|행정\s*복지\s*센터|동사무소|관공서|세무서|등기소|법원|구청|시청|군청|도청|보건소"
MARKET = r"주식\s*(?:시장|거래|장)?|증시|증권\s*시장|국장|한국\s*거래소|코스피|코스닥"
SHOP = r"대형\s*마트|마트|백화점|아울렛|쇼핑몰|이마트|홈플러스|롯데마트|코스트코|다이소|올리브영|스타벅스|식당|음식점|카페|커피숍|편의점|영화관|극장|헬스장|목욕탕|사우나|미용실|빵집|시장|가게|상가|놀이공원|롯데월드|에버랜드|수영장|스키장|동물원"
RIDE = r"지하철|전철|버스|기차|KTX|ktx|공항\s*철도|택배|우편물?"
OPEN = (r"문\s*(?:을\s*)?(?:열|여[는나니냐]|연(?=\s)|연대|닫|안\s*열)|(?<![가-힣])(?:여[나냐니는]|열어|열까|열려|엽니까)|영업|정상\s*(?:영업|근무|운영)|쉬[나는니어]|쉴까|쉬어|쉰대|휴무|휴업|휴장|휴일이|휴관|개장|폐장|안\s*(?:해|하나|하지)|업무\s*(?:보|봐|하)|운행|다니나|다녀|연장|막차")
END = r"(?:\s|^)(?:하나|하니|하냐|합니까|하나요|해|해요)\s*[?.!]*$"
NOT = r"영업\s*이익|순이익|지주|인구|(?:하|내|열)려(?:는데|고)|데이터|금리|이자|대출|예금|적금|얼마|많은|적은|몇\s*(?:개|곳|군데)|차리|창업|개업|폐업|집값|아파트|전세|월세|붐[비볐벼]|혼잡|한산|기다|대기|예산|근처|가까|추천|전망|오를|내릴|올라|내려|살까|팔까|사도|비교|날씨|추[워울]|춥|비\s*[와오올]|눈\s*[와오올]|전기|전력|충전|주차|약국|병원|의원|도서관|박물관|미술관|장날|오일장|5일장|장\s*서|전통|축제|경쟁|잘\s*되|매출|배당|종목|지수|몇\s*시"
TIMETABLE = r"막차|첫\s*차|배차|시간표|몇\s*시(?:까지|부터|에)|언제\s*(?:까지|부터|와|오[나니는]|올까|도착|출발|있)|몇\s*분(?:마다|\s*(?:뒤|후|남))"  # 「내일 지하철 몇 시까지 해」
OFF = {"토": "토요일", "일": "일요일"}


def day_of(q, today):
    """물은 날. 날을 말하지 않았으면 오늘, 읽지 못하는 때면 None."""
    for pat, name in HOLIDAY.items():
        if name not in ("신정연휴", "기독탄신일") and re.search(pat, q):
            for y in (today.year, today.year + 1):
                if (s := holiday(name, y)) and s[1] >= today:
                    return s[0] + (s[1] - s[0]) / 2
            return None
    if m := re.search(r"(다음\s*주\s*)?([월화수목금토일])요일", q):
        n = "월화수목금토일".index(m[2]) - today.weekday()
        return today + timedelta(days=n + 7 if m[1] else n % 7)
    d, rest = when(q, today)
    rest = re.sub(rf"{d.month}월\s*{d.day}일", " ", rest)  # 「내일 새해 첫날인데」는 같은 날을 두 번 말한 것이다
    return None if re.search(r"\d|어제|지난|작년|주말|연휴|명절|다음|이번|내년|올해|평일|공휴일|휴일(?!이)", rest.replace(d.strftime("%Y"), "")) else d


def off(d):
    """그날이 쉬는 날이면 까닭, 아니면 빈 글."""
    return days.name(d) or OFF.get("월화수목금토일"[d.weekday()], "")


def no_trade(d):
    """주식시장이 쉬는 날이면 까닭. 공휴일과 주말에, 노동절과 한 해의 마지막 날(12월 31일)에도 쉰다."""
    return off(d) or ("노동절" if (d.month, d.day) == (5, 1) else "한 해의 마지막 날" if (d.month, d.day) == (12, 31) else "")


def following(d, closed):
    return next(x for n in range(1, 20) if not closed(x := d + timedelta(days=n)))


def call(d, today):
    """「내일」 「1월 4일」. 그리고 그날의 온전한 날짜."""
    word = {0: "오늘", 1: "내일", 2: "모레"}.get((d - today).days, f"{d.month}월 {d.day}일")
    return word, days.said(d, d.year != today.year)


def state(d, today):
    """「내일은 2027년 1월 1일(금)이고, 공휴일(새해 첫날)입니다.」"""
    word, full = call(d, today)
    name = days.name(d)
    kind = f"공휴일({name})입니다" if name else "주말입니다" if off(d) else "공휴일이 아닌 평일입니다"
    return f"{eun(word)} {full}이고, {kind}. " if word in ("오늘", "내일", "모레") else f"{full}은 {kind}. "


US_DAYS = {"New Year's Day": "새해 첫날", "Martin Luther King Jr. Day": "마틴 루서 킹의 날", "Washington's Birthday": "대통령의 날", "Good Friday": "성금요일", "Memorial Day": "메모리얼 데이", "Juneteenth National Independence Day": "노예 해방 기념일",
           "Independence Day": "독립기념일", "Labor Day": "노동절", "Thanksgiving Day": "추수감사절", "Christmas Day": "크리스마스"}


def us_off(d):
    """미국 주식시장이 쉬는 날이면 까닭. 날짜는 미국 날짜이고, 한국에서는 그날 밤에 열린다."""
    name = holidays.financial_holidays("NYSE", years=d.year).get(d)
    if not name:
        return OFF.get("월화수목금토일"[d.weekday()], "")
    said = US_DAYS.get(name.replace(" (observed)", ""), "휴장일")
    return f"{said} 대신 쉬는 날" if "observed" in name else said


def us_hours(d):
    """그날의 (여는 때, 닫는 때). 3월 둘째 일요일부터 11월 첫째 일요일 전까지는 서머타임이고, 일찍 닫는 날은 세 시간 이르다."""
    nth = lambda m, n: next(x for k in range(1, 8) if (x := date(d.year, m, k)).weekday() == 6) + timedelta(days=7 * (n - 1))  # noqa: E731
    summer = nth(3, 2) <= d < nth(11, 1)
    end = (5 if summer else 6) - (3 if holidays.financial_holidays("NYSE", years=d.year, categories=("half_day",)).get(d) else 0)
    return f"밤 {10 if summer else 11}시 30분", f"이튿날 {'아침' if end > 4 else '새벽'} {end}시"


def us(q, today):
    """「미국 증시 내일 열려?」 「미국 증시 몇 시에 열려?」 「나스닥 언제 쉬어?」. etf.py가 미국 시장을 물은 것일 때만 부른다."""
    d, lists = day_of(q, today), re.search(r"휴장|쉬는\s*날|언제\s*쉬|며칠", q)
    named = re.search(rf"오늘|내일|모레|글피|요일|\d\s*일|이브|{'|'.join(HOLIDAY)}", q)
    rest = [x for n in range(400) if (x := today + timedelta(days=n)).weekday() < 5 and us_off(x)][:3]
    coming = f"앞으로 쉬는 평일은 {', '.join(f'{x.month}월 {x.day}일({days.W[x.weekday()]}, {us_off(x)})' for x in rest)}입니다. "
    note = "미국 날짜라서 한국에서는 그날 밤에 쉬는 셈입니다. "
    if d is None or d < today or lists and not named:
        text = "미국 주식시장은 주말과 미국의 공휴일에 쉽니다. " + coming + note
    elif not named and re.search(r"몇\s*시|언제|시간", q):
        (a, b), turn = us_hours(d), next(x for n in range(1, 366) if us_hours(x := d + timedelta(days=n))[0] != us_hours(d)[0])
        text = f"미국 주식시장은 한국 시간으로 {a}에 열어 {b}에 닫습니다. {turn.month}월 {turn.day}일부터는 미국의 서머타임이 {'끝나' if '10시' in a else '시작돼'} 한 시간 {'늦어' if '10시' in a else '빨라'}집니다. " + coming
    else:
        shut, (word, full) = us_off(d), call(d, today)
        if shut:
            nxt = following(d, us_off)
            near, bare = "월" not in word, full[:-3]  # 「내일」, 「2027년 1월 1일」
            why = (f"{eun(word)} {bare}, " if near else f"{bare}은 ") + shut if shut in OFF.values() else (f"{eun(word)} {full}이고, " if near else f"{full}은 ") + f"뉴욕증권거래소가 쉬는 날({shut})"
            text = f"미국 주식시장은 {word} 쉽니다. {why}입니다. 다음으로 여는 날은 {days.said(nxt, False)}이고, 한국 시간으로 {us_hours(nxt)[0]}에 엽니다. "
        else:
            a, b = us_hours(d)
            text = f"미국 주식시장은 {word} 엽니다. 한국 시간으로 {'오늘' if d == today else f'{d.month}월 {d.day}일'} {a}에 열어 {b}에 닫습니다. " + ("이날은 평소보다 세 시간 일찍 닫습니다. " if "새벽" in b else "") + coming
    return days.out(text, "미국 주식시장이 여는 때") | {"메모": ["출처: 뉴욕증권거래소 휴장일 달력(갑자기 정해지는 휴장은 없을 수 있습니다)"], "예시": ["나스닥 얼마야?", "내일 주식시장 열려?", "S&P 500 1년 수익률은?"]}


def timetable(q, today):
    """「지하철 막차 몇 시야」 「버스 언제 와」. 시간표는 자료에 없다고 말하고, 그날이 쉬는 날이면 시간표가 다를 수 있다고 알린다."""
    m = re.search(r"(?<![가-힣])(지하철|전철|(?:시내|마을|고속|시외|광역|심야)?\s*버스|기차|KTX|ktx|SRT|srt|공항\s*철도)", q)
    if not m or not re.search(TIMETABLE, q) or re.search(r"붐|혼잡|한산|사람|많|요금|얼마(?!나\s*(?:기다|걸))|정류장|역세권|가까|파업|올[랐라]|전기|전력|택배|날씨|추[워울]|춥|비\s*[와오올]|눈\s*[와오올]|미세|개통|생겨", q):
        return None
    d = day_of(q, today)
    thing = m[1].upper() if m[1].isascii() else m[1].strip()
    text = f"{thing} 시간표는 자료에 없습니다. "
    if d is not None and d >= today:
        text += (state(d, today) + "쉬는 날에는 평일과 다른 시간표로 다니는 노선이 많습니다. ") if off(d) else ""
    text += "막차와 도착 시각은 운영하는 곳의 안내나 지도 앱에서 확인해 보세요. 가까운 지하철역과 역이 많은 동네는 답할 수 있습니다."
    return {"됨": False, "답": text, "예시": ["송도에서 가까운 지하철역은?", "강남역 몇 호선이야?", ASKS[0]]}


def late(q):
    """「눈 오면 지하철 늦어?」 「지금 2호선 지연돼?」. 운행 상황은 받지 않으므로 없다고 말하고 볼 곳을 알린다. 전에는 전기 자료가 없다는 엉뚱한 까닭을 댔다."""
    m = re.search(r"(?<![가-힣])(지하철|전철|(?:시내|마을|고속|시외|광역|심야)?\s*버스|기차|KTX|ktx|SRT|srt|공항\s*철도|비행기|항공편|여객선)", q) or re.search(r"(?<!\d)([1-9])\s*호선", q)
    if not m or not re.search(r"늦[어나는게을춰]|지연|연착|결항|밀[려리릴]|막[혀히힐]|멈[춰추출]|끊[겨기길]|(?:정상|제대로)\s*(?:운행|다[니녀])|운행\s*(?:중|정보|상황|안)|안\s*다[니녀]", q) or re.search(r"몇\s*(?:개|곳|시)|언제|집값|아파트|전세|월세|동네|전기|전력|요금|많|휴일|연장|마지막", q):
        return None
    wet = re.search(r"(?<![가-힣])(비|눈)(?:이|가)?\s*(?:[와오온올]|많)", q)
    thing = f"{m[1]}호선" if m[1].isdigit() else m[1].upper() if m[1].isascii() else m[1].strip()
    return {"됨": False, "답": f"{f'{thing}가' if thing.isascii() else ga(thing)} 지금 제때 다니는지는 자료에 없습니다. 운행 상황은 운영하는 곳의 안내나 지도 앱에서 확인해 보세요. " + (f"{wet[1]}{'가' if wet[1] == '비' else '이'} 언제 얼마나 올지는 답할 수 있습니다." if wet else "가까운 지하철역과 오늘 날씨는 답할 수 있습니다."),
            "예시": [f"내일 {wet[1] if wet else '눈'} 와?", "송도에서 가까운 지하철역은?"]}


def edge(q, today):
    """「올해 첫 거래일 언제야」 「작년 마지막 거래일」. 달력으로 셈한다. 그날의 주가나 다른 것을 물었으면 None."""
    m = re.search(r"(?:주식(?:\s*시장)?|증시|국장)?\s*(첫|마지막)\s*(?:거래일|(?:주식\s*(?:시장|장)|증시|국장)(?:\s*(?:여는|열리는|열)\s*날)?|개장일)", q)
    if not m or not re.search(r"언제|며칠|무슨\s*요일|(?:거래일|개장일)(?:은|이|는)?\s*[?.!]*$", q) or re.search(r"얼마|종가|어떻게|올[랐라]|내[렸려]|떨어|추[워운울]|춥|날씨|미국|나스닥|\d\s*월|이번|지난\s*[주달]|다음\s*[주달]", q):
        return None
    y = re.search(r"(20\d\d)\s*년", q)
    first = m[1] == "첫"
    y = int(y[1]) if y else today.year - 1 if re.search(r"작년|지난해", q) else today.year + 1 if re.search(r"내년" + ("|새해|신년" if today.month > 6 else ""), q) else today.year
    d = date(y, 1, 1) if first else date(y, 12, 31)
    while no_trade(d):
        d += timedelta(days=1 if first else -1)
    tail = ("이날은 보통 한 시간 늦은 오전 10시에 시작합니다. " if first else "12월 31일에는 주식시장이 쉽니다. ") if d >= today else ""
    return days.out(f"{y}년 {m[1]} 거래일은 {days.said(d, False)}{'입니다' if d >= today else '이었습니다'}. {tail}정규 거래는 평일 오전 9시부터 오후 3시 30분까지이고, 공휴일과 주말, 5월 1일, 12월 31일에 쉽니다. ", f"{y}년 주식시장의 {m[1]} 거래일")


MART = r"(?<![가-힣])(?:대형\s*마트|마트|이마트|홈플러스|롯데마트|코스트코|트레이더스)"


def mart(q, today):
    """「마트 휴무일 언제야」 「이마트 쉬는 날」. 대형마트는 시군구마다 한 달에 이틀을 쉬는 날로 정한다. 그날이 언제인지는 자료에 없다."""
    m = re.search(MART, q)
    if not m or not re.search(r"휴무\s*일|휴업\s*일|휴일이?\s*언제|쉬는\s*날|(?:언제|며칠에?)\s*(?:쉬|휴무|휴업|문\s*(?:을\s*)?(?:안\s*열|닫))", q) or re.search(r"매출|주가|주식|알바|급여|전기", q):
        return None
    return {"됨": False, "답": f"{m[0]}{'이' if (ord(m[0][-1]) - 0xAC00) % 28 else '가'} 언제 쉬는지는 자료에 없습니다. 대형마트는 한 달에 이틀을 의무로 쉬는데, 그날은 시군구가 저마다 정합니다. 둘째와 넷째 일요일에 쉬는 곳이 많지만 평일로 옮긴 곳도 있으니, 가려는 매장에 확인해 보세요.", "예시": ASKS}


BUY = (rf"(?:(?:오늘|지금|내일|모레|글피|주말|(?:(?:이번|다음)\s*주\s*)?[{'월화수목금토일'}]요일)(?:이|은|에|에도|도)?(?:\s*(?:인데|이라도|라도))?\s*)+(?:주식|주식\s*(?:시장|거래|장)|국장|증시)(?:은|는|을|이|도)?\s*"
       r"(?:사\s*(?:져|지나|진다)|(?:살|팔|사고\s*팔|거래할)\s*수\s*(?:있|되)|(?:거래\s*)?(?:되나|되니|돼|됩니까|될까|가능)|못\s*사)\S*\s*[?.!]*")  # 「오늘 토요일인데 주식 사져?」. 무엇을 살지가 아니라 장이 열리는지를 물은 것이다


def desk(q, today):
    """「월요일에 은행 몇 시에 열어」 「주민센터 몇 시까지 해」. 창구가 보통 여닫는 시각으로 답한다. 은행은 2026년 10월의 금융 노사 합의로 2027년 4월부터 30분 늦게 연다."""
    q = re.sub(r"(?<![가-힣])(?:KB|kb|IBK|NH|SC)?\s*(?:국민|신한|하나|우리|기업|농협|제일|부산|경남|광주|전북|대구)\s*은행", "은행", q)
    m = re.search(rf"(?<![가-힣])({OFFICE})", q)
    day = r"(?:(?:오늘|지금|내일|모레|글피|평일|주말|(?:다음\s*주\s*)?[월화수목금토일]요일)(?:에|에는|은|에도)?\s*)?"
    if not m or not re.fullmatch(rf"{day}(?:\S+\s)?(?:{OFFICE})(?:은|는|이|가)?\s*(?:문\s*)?{day}(?:보통\s*)?(?:(?:몇\s*시|언제)\s*(?:에|까지|부터)?\s*(?:문\s*(?:을\s*)?)?(?:열|여[나니는]|닫|해|하[나니냐지는]|영업|끝|시작|마[감쳐])\S*|(?:영업|업무|운영|근무)\s*시간\S*(?:\s*(?:언제|몇\s*시|알려|어떻게)\S*)?)[^가-힣]*", q):
        return None
    thing, d = m[1], day_of(re.sub(r"평일(?:에|에는|은)?|주말", lambda x: "토요일" if x[0] == "주말" else "", q), today) or today
    late = thing == "은행" and d >= date(2027, 4, 1)
    opens, ends = "오전 9시 30분" if late else "오전 9시", "오후 4시" if thing == "은행" else "오후 6시"
    text = f"{'은행 창구' if thing == '은행' else thing}{'는' if thing == '은행' or (ord(thing[-1]) - 0xAC00) % 28 == 0 else '은'} 보통 평일 {opens}에 열어 {ends}에 닫습니다. "
    if thing == "은행" and not late:
        text += "2027년 4월부터는 30분 늦은 오전 9시 30분에 엽니다. "
    text += "우체국의 예금과 보험 창구는 오후 4시 30분에 닫습니다. " if thing == "우체국" else ""
    if off(d):
        text += state(d, today) + f"이날은 쉬고, 다음으로 여는 날은 {days.said(following(d, off), False)}입니다. "
    r = days.out(text + "지점마다 다를 수 있으니 가기 전에 확인해 보세요. ", f"{thing}이 여닫는 시각".replace("소이", "소가").replace("터이", "터가"))
    return r | {"메모": [*r["메모"], "은행이 30분 늦게 여는 것은 2026년 10월에 맺은 금융 노사의 단체협약을 전한 보도를 따랐습니다"]} if thing == "은행" and not late else r


def past(q, today):
    """「크리스마스 때 코스피 열렸어?」 「어제 은행 쉬었어?」. 지난 날에 열었는지를 달력으로 말한다."""
    m = re.search(rf"(?<![가-힣])(?:({MARKET})|({OFFICE}))", q)
    if not m or not re.search(r"(?:열렸|열었|쉬었|쉰\s*거|닫았|(?<![가-힣])(?:장|영업)\s*(?:이|을)?\s*(?:했|섰))\S*\s*[?.!]*$", q) or re.search(r"미국|나스닥|뉴욕|몇\s*시|며칠|언제|이유|(?<![가-힣])왜|얼마", q):
        return None
    d = None
    for pat, name in HOLIDAY.items():
        if re.search(pat, q):
            y = re.search(r"(20\d\d)\s*년", q)
            years = (int(y[1]),) if y else (today.year - 1,) if re.search("작년|지난해", q) else (today.year, today.year - 1)
            d = next((s[0] + (s[1] - s[0]) / 2 for y in years if (s := holiday(name, y)) and s[0] + (s[1] - s[0]) / 2 <= today), None)
    if not d and re.search(r"어제|그제|그저께|오늘|20\d\d년\s*\d+월\s*\d+일|(?<!\d)\d{1,2}월\s*\d{1,2}일", q):
        d, _ = when(q, today)
        if d >= today and not re.search(r"오늘|20\d\d년|올해|내년", q):  # 「12월 31일에 열렸어」는 지난 그날이다
            d = d.replace(year=d.year - 1)
    elif not d and (m2 := re.search(r"(지난\s*주\s*|지난\s*|저번\s*주\s*)([월화수목금토일])요일", q)):
        back = (today.weekday() - "월화수목금토일".index(m2[2])) % 7 or 7
        d = today - timedelta(days=back if "주" not in m2[1] else today.weekday() + 7 - "월화수목금토일".index(m2[2]))
    if not d or d >= today:
        return None
    shut, full = (no_trade if m[1] else off)(d), days.said(d)
    who = "한국 주식시장" if m[1] else m[2]
    why = f"공휴일({shut})" if days.name(d) else shut
    near = {1: "어제", 2: "그제"}.get((today - d).days)
    text = f"{eun(who)} {near or full + '에'} {'쉬었습니다' if shut else '열었습니다'}. {f'{full}은 ' if near else ''}{f'{why}이었습니다' if shut else '공휴일이 아닌 평일이었습니다'}. "
    if shut:
        text += f"그 뒤로 처음 여는 날은 {days.said(following(d, no_trade if m[1] else off))}입니다. "
    return days.out(text, f"{who}{'이' if (ord(who[-1]) - 0xAC00) % 28 else '가'} {near or full + '에'} 열었는지")


def reply(q, today):
    if r := past(q, today):
        return r
    if r := mart(q, today) or edge(q, today) or desk(q, today):
        return r
    if re.fullmatch(BUY, q):
        q = re.sub(r"(주식|국장|증시)\S*(?:\s*(?:시장|거래|장)\S*)?\s+.*", "주식시장 열려?", re.sub(r"(?:오늘|지금)(?:이|은)?\s*(?=.*요일)|주말(?:에|에도|도)?", lambda m: "토요일에 " if "주말" in m[0] else "", q))
    if r := timetable(q, today) or late(q):
        return r
    if (m := re.search(rf"(?<![가-힣])({SHOP})", q)) and re.fullmatch(rf"(?:(?:오늘|내일|모레|주말|[월화수목금토일]요일)(?:에|에는|은)?\s*)?\S*{m[1]}(?:은|는|이|가)?\s*(?:(?:오늘|내일|모레)\s*)?(?:몇\s*시(?:까지|에|부터)?|언제(?:까지|부터)?)\s*(?:해|하나|하니|하냐|하지|열|여[나니는]|문|닫|영업|시작|끝)[^?]*[?.!]*", q):
        d = day_of(q, today) or today
        return {"됨": False, "답": f"{m[1]}{'이' if (ord(m[1][-1]) - 0xAC00) % 28 else '가'} 몇 시에 열고 닫는지는 자료에 없습니다. {state(d, today) if off(d) else ''}매장마다 다르니 가기 전에 확인해 보세요. 약국과 병원, 도서관, 박물관은 그날 여는 곳과 시간을 답할 수 있습니다.", "예시": ASKS}
    if re.search(NOT, q) or not (re.search(OPEN, q) or re.search(END, q) or re.search(r"택배[^?]*(?:와|오[나니]|올까|배송)", q)):
        return None
    kind = next(((k, m[0]) for k, pat in (("일터", OFFICE), ("증시", MARKET), ("가게", SHOP), ("탈것", RIDE)) if (m := re.search(rf"(?<![가-힣])(?:{pat})", q))), None)
    if not kind:
        return None
    k, thing = kind
    if k in ("가게", "증시") and re.search(r"언제", q) and re.search(OPEN, q) and k == "가게":
        return None
    d = day_of(q, today)
    if d is None or d < today:
        return None
    word, _ = call(d, today)
    if k == "일터":
        shut = off(d)
        head = f"{eun(thing)} {word} {'쉽니다' if shut else '문을 엽니다'}. "
        text = head + state(d, today) + (f"공휴일과 주말에는 문을 닫고, 다음으로 여는 날은 {days.said(following(d, off), False)}입니다. " if shut else "여는 시간은 지점마다 다를 수 있습니다. ")
        text += "공항이나 상가 안의 지점처럼 쉬는 날에도 여는 곳이 드물게 있습니다. " if shut and thing == "은행" else ""
        return days.out(text, f"{word} {thing}이 여는지".replace("소이", "소가").replace("터이", "터가"))
    if k == "증시":
        shut = no_trade(d)
        head = f"주식시장은 {word} {'쉽니다' if shut else '엽니다'}. "
        why = state(d, today) if off(d) else f"{call(d, today)[1]}은 {shut}이라 거래가 없습니다. " if shut else state(d, today)
        nxt = following(d, no_trade)
        first = nxt.month == 1 and all(no_trade(date(nxt.year, 1, n)) for n in range(1, nxt.day))
        text = head + why + (f"다음으로 여는 날은 {days.said(nxt, False)}입니다. " + ("새해 첫 거래일이라 보통 한 시간 늦은 오전 10시에 시작합니다. " if first else "") if shut else "")
        return days.out(text + "정규 거래는 평일 오전 9시부터 오후 3시 30분까지이고, 공휴일과 주말, 5월 1일, 12월 31일에 쉽니다. ", f"{word} 주식시장이 여는지")
    if k == "가게":
        front = f"{thing}{'이' if (ord(thing[-1]) - 0xAC00) % 28 else '가'} {word} 문을 여는지는 자료에 없습니다. "
        more = "대형마트가 쉬는 날은 시군구마다 다르게 정하므로, 가려는 매장에 확인해 보세요. " if "마트" in thing or thing in ("홈플러스", "코스트코") else "가게마다 다르니 가기 전에 확인해 보세요. "
    else:
        front = f"{thing}{'이' if (ord(thing[-1]) - 0xAC00) % 28 else '가'} {word} 어떻게 다니는지는 자료에 없습니다. "
        more = "택배 회사마다 쉬는 날이 다르니 보낸 곳이나 택배 회사에 확인해 보세요. " if thing.startswith(("택배", "우편")) else "공휴일에는 평일과 다른 시간표로 다니는 노선이 많으니, 타기 전에 운영하는 곳에 확인해 보세요. " if off(d) else "연장 운행은 운영하는 곳의 안내를 확인해 보세요. "
    return {"됨": False, "답": (front + state(d, today) + more + "약국과 병원, 도서관, 박물관은 그날 여는 곳을 답할 수 있습니다.").strip(), "예시": ASKS}
