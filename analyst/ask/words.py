"""질문의 말을 계획기가 아는 꼴로 고쳐 쓴다. 입말 · 줄임말은 표준말로, 「지난 주말」 「재작년」 「일주일」 같은 때는 날짜로.

고쳐 쓰기만 하고 분석을 고르지 않는다. 바꿀 것이 없으면 질문을 그대로 돌려준다.
"""

import re
from calendar import monthrange
from datetime import date, timedelta

import holidays
import pandas as pd

HOURS = ["한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉", "열", "열한", "열두"]
COUNTED = {"엿새": 6, "이레": 7, "여드레": 8, "아흐레": 9, "열하루": 11, "열이틀": 12, "열사흘": 13, "열나흘": 14}
WHEN_GOOD = r"(?:전기|전력)(?:는|를|은|을)?\s*언제\s*(?:쓰는\s*(?:게|것이|편이)|써야|쓰면)\s*(?:제일|가장|더)?\s*(?:이득|이익|유리|좋|싸|싼|저렴|절약|아낄|아껴)[가-힣]*"  # 요금 자료는 없어 도매가격으로 답한다
SPELL = [  # 앞의 것부터 차례로
    (r"(?<![가-힣])자정(?=에|쯤|무렵|\s|[?.!]|$)", "0시"), (r"(?<![가-힣])정오(?=에|쯤|무렵|\s|[?.!]|$)", "12시"), (r"대한\s*민국", "우리나라"), (r"(?<![가-힣])며칠(?:날|에)(?=\s|[?.!]|$)", "언제"), (r"메가\s*와트", "MW"),
    (r"점심(?!\s*때)(?:\s*시간)?", "점심때"), (r"기록(?:이|을|은)?\s*(?:언제\s*)?(?:깨|깼|갱신|경신|세웠|세운)\S*", "역대 최고 언제"),
    (r"\S+\s*말고(?=\s)", " "), (r"(?<![가-힣])젤(?=\s|[가-힣])", "제일 "), (r"얼만큼|얼마큼|얼마만큼", "얼마나"), (r"어저께", "어제"), (r"어젯\s*밤|간밤|지난밤", "어제 밤"), (r"오늘밤", "오늘 밤"), (r"(?<!출)(출근|퇴근)(?:길|\s*때|\s*무렵)", r"\1 시간"), (WHEN_GOOD, "도매가격 싼 시간은 언제"), (r"제작년", "재작년"), (r"내일\s*(?=[추더]우면)", ""), (r"(추|더)워\s*(?:지면|질\s*수록)|(추|더)위가?\s*(?:더\s*)?심(?:해지면|하면|해질\s*수록|할\s*수록)", lambda m: f"{m[1] or m[2]}운 날"), (r"(추|더)우면|(추|더)울\s*수록", lambda m: f"{m[1] or m[2]}운 날"), (r"엊그저께|엊그제|그제께", "그제"),
    (r"(?<![가-힣])낼(?=\s|은|의|도|$)", "내일"), (r"담\s*(주|달|해)", r"다음 \1"), (r"도매\s*값|전력\s*값|도매가(?!격)", "도매가격"), (r"저번\s*달", "지난달"), (r"(?<=[봄름을울])철", ""), (r"올\s*한\s*해|올해\s*한\s*해", "올해"),
    (r"사람들(?:이|은)?\s*(?=전기|전력)", ""),
    (r"(?<![가-힣])(엿새|이레|여드레|아흐레|열하루|열이틀|열사흘|열나흘)(?=\s*(?:뒤|후|동안|간|전))", lambda m: f"{COUNTED[m[1]]}일"),  # 「열이틀 뒤」를 「이틀 뒤」로 읽지 않게
    (r"(?<=[가-힣]\s)(?:세게|강하게|심하게|많이)\s*(?:분|불었던|불던)(?=\s*(?:날|때|곳|데|지역|달|시간))", "셌던"),
    (r"(?<=전기\s)(많이|적게)\s*(쓰는|쓴)\s*(?=(?:시간대?|요일|날|달|때)(?:이|가|은|는)?\s*(?:언제\S*|몇\s*시\S*|무슨\s*요일\S*|몇\s*월\S*)?\s*[?.!]*$)", r"제일 \1 \2 "),  # 「제일」을 빼고 물어도 순위를 묻는 말이다
    (r"(?<=전기\s)언제\s*(?:제일|가장)?\s*(많이|적게)\s*(?:쓰|써)[가-힣]*(?=\s*[?.!]*$)", r"제일 \1 쓰는 시간은 언제야"),
    (r"(?<=년\s)연말|(?<=년)연말|(?<=해\s)연말", "12월 말"),
    (r"(?:크리스마스|성탄절?)\s*이브", "12월 24일"), (r"(?<![가-힣])(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열|열한|열두)\s*시(?!간)", lambda m: f"{HOURS.index(m[1]) + 1}시"), (r"스엠피|에스엠피", "SMP"),
    (r"프로(?=야|예|이|나|쯤|정도|였|\s|\?|$)", "퍼센트"), (r"어디가|어느\s*쪽(?:이|은)?", "어느 게"), (r"(?<=월)\s*들어서?|(?<=올해)\s*들어서?|(?<=겨울)\s*들어서?", " "),
    (r"(?:전기|전력)\S*\s*(?:주로\s*)?(?:뭘로|뭐로|무엇으로|어떤\s*걸로)(?:\s*(?:제일|가장|주로))?(?:\s*많이)?\s*(?:만들|만드|생산)\S*", "발전원 비중"),
    (r"(?<![가-힣])발전(?=은|이|을|\s)", "발전원"), (r"(?<![가-힣])싸(?=[\s?지질져나면요]|$)", "도매가격 싼"),
    (r"(?<![\d.])(2\d)년(?!\s*(?:동안|간|치|전|뒤|후|만|째))", r"20\1년"),
    (r"(20\d\d)\s*[./]\s*(\d{1,2})\s*[./]\s*(\d{1,2})(?!\d)\.?", r"\1-\2-\3"),
    (r"(?<![\d./])(1[0-2]|[1-9])[./](3[01]|[12]\d|[1-9])(?=\s|에|의|부터|$)", r"\1월 \2일"),
]
COUNT = {"한": 1, "두": 2, "세": 3, "석": 3, "네": 4, "넉": 4, "다섯": 5, "여섯": 6, "일": 1, "이": 2, "삼": 3}
DAYS = {"하루": 1, "이틀": 2, "사흘": 3, "나흘": 4, "닷새": 5, "열흘": 10, "보름": 15, "일주일": 7, "반년": 182}
N = r"(?P<n>\d+|한|두|세|석|네|넉|다섯|여섯|일|이|삼)\s*(?P<u>일|주일|주|개월|달|년|해)|(?P<w>하루|이틀|사흘|나흘|닷새|열흘|보름|일주일|반년)"
WD = "월화수목금토일"
MOST = r"제일|가장|최고|최대|최저|최소"
HOLIDAY = {r"설날|설\s*연휴|구정|(?<![가-힣])설(?=\s|에|은|이랑|과|때|$)": "설날", r"추석|한가위": "추석", r"크리스마스|성탄절?": "기독탄신일",
           r"어린이날": "어린이날", r"광복절": "광복절", r"개천절": "개천절", r"한글날": "한글날", r"현충일": "현충일", r"삼일절|3\.1절": "삼일절",
           r"부처님\s*오신\s*날|석가탄신일": "부처님오신날", r"신정|새해\s*첫날": "신정연휴"}


def _span(a, b):
    return f"{a} ~ {b}" if a != b else f"{a}"


def _back(d, years):
    return (pd.Timestamp(d) - pd.DateOffset(years=years)).date()


def _length(m):
    """「일주일」 「3주」 「두 달」의 날수."""
    if m["w"]:
        return DAYS[m["w"]]
    n = int(m["n"]) if m["n"].isdigit() else COUNT[m["n"]]
    return n * {"일": 1, "주": 7, "주일": 7, "개월": 30, "달": 30, "년": 365, "해": 365}[m["u"]]


def holiday(name, year):
    """그해 그 공휴일. 설 · 추석은 앞뒤 하루를 더한 (시작, 끝)."""
    cal = holidays.country_holidays("KR", years=year, language="ko")
    day = next((d for d, n in sorted(cal.items()) if d.year == year and name in n
                and not re.search("대체|다음날|전날", n)), None)
    pad = timedelta(days=1 if name in ("설날", "추석") else 0)
    return (day - pad, day + pad) if day else None


def _holidays(q, today, days):
    """공휴일 이름을 날짜로. 해를 말하지 않으면 자료가 있는 가장 최근 것."""
    said = re.search(r"20\d\d(?=년)", re.sub(r"작년|지난해", f"{today.year - 1}년", q))
    alone = re.search(r"비교|대비|차이|보다|비해", q) and len(re.findall("|".join(HOLIDAY), q)) == 1 and not re.search(r"올해|금년|이번|오늘|어제|그제|최근|요즘|지난\s*주|\d+\s*월|평소", q)
    for pat, name in HOLIDAY.items():
        both = len(re.findall(pat, q)) > 1 and said and not re.search(rf"{said[0]}\s*[./-]", q)  # 「크리스마스에 … 작년 크리스마스보다」의 앞엣것은 올해다

        def put(m):
            near = {"작년": 1, "지난해": 1, "올해": 0, "금년": 0}
            years = [today.year - near[m["y"]] if m["y"] in near else int(m["y"][:4])] if m["y"] else [int(said[0])] if said and not both else range(today.year, today.year - 6, -1)
            for y in years:
                got = holiday(name, y)
                if got and (len(years) == 1 or (got[1] <= today and got[0] in days)):
                    now = m["y"] in ("작년", "지난해") and alone and holiday(name, today.year)
                    if now and now[1] <= today and now[0] in days:  # 견줄 다른 쪽을 말하지 않았으면 올해의 같은 날이다
                        return f" {_span(*now)} 비교 {_span(*got)} "
                    return f" {_span(*got)} "
            return m[0]
        q = re.sub(rf"(?:(?:지난|저번)\s*)?(?:(?P<y>20\d\d년|작년|지난해|올해|금년)에?\s*)?(?:{pat})", put, q)
    return q


NOT_STOCK = r"(?<![가-힣])((?:남양|전|제|광|파|여|완|충|청|경|상|영|원|양|진|나|공|성|손)주)가(?=\s)"  # 「전주가 군산보다」 「손주가」의 「주가」는 주식이 아니다


def either(q):
    """「2월에 많이 써 아니면 8월에 많이 써」 「부평 아니면 계양 어디가 싸」를 「…이랑 … 중에 어느 게」로 고쳐 쓴다."""
    q = re.sub(r"\s*[,?]?\s*(?:아니면|아님)\s+(?:안\s*\S+|\S*없\S*|\S*말까\S*|괜찮\S*)\s*[?.!]*$", "", q)  # 「우산 필요해 아니면 필요없어」
    m = re.fullmatch(r"(.*?)\s*[,?]?\s*(?:아니면|아님)\s+(.+?)\s*[?.!]*", q)
    if not m or re.search(r"아니면|아님", m[2]):
        return q
    a, b = m[1].split(), m[2].split()
    rang = lambda w: w + ("이랑" if "가" <= w[-1] <= "힣" and (ord(w[-1]) - 0xAC00) % 28 else "랑")  # noqa: E731
    bare = lambda w: re.sub(r"(?<=[가-힣]{2})(?:에|이|가|은|는)$|(?<=\d[월일시년])(?:에|이|은|는)$", "", w)  # noqa: E731
    if len(a) == 1:  # 앞에 술어가 없다
        return " ".join([rang(bare(a[0])), *b])
    if len(a) > 1 and len(b) > 1 and re.sub(r"[요아어워와]*$", "", a[-1])[:2] == re.sub(r"[요아어워와]*$", "", b[-1])[:2]:  # 두 술어가 같다
        rest = a[1:] if len(a) >= len(b) else b[1:]
        return " ".join([rang(bare(a[0])), bare(b[0]), "중에 어느 게", *rest])
    return q


def typo(q):
    """받침 ㅆ을 ㅅ으로 적은 것(썻어 · 올랏어 · 추웟나)과 「됬」을 바로잡는다. 「못」 「옷」 「햇빛」은 건드리지 않는다. 「전기자동차」는 「전기차」로 읽는다."""
    q = re.sub(r"(?<![가-힣])(비|눈|한파)(?:이|가)?\s*(많이\s*)?(?:온대|온다며|온다던데|온다지|온다면서|온다고\s*하던데|온다고\s*했는데)(?:요)?(?=\s*[?.!]*$)", lambda m: "많이 추워?" if m[1] == "한파" else f"{m[1]} {m[2] or ''}와?", q)
    q = re.sub(r"(?<![가-힣])한파(?:가|는)?\s*(?:와|오나|올까|오니|올\s*(?:것|거)\s*같|닥치|있어|있을까|있나|또\s*와)\S*(?=\s*[?.!]*$)", "많이 추워?", q)
    if re.search(r"추[워운울]|춥|더[워운울]|덥|날씨|기온|몇\s*도|바람|우산(?!동)|(?<![가-힣])[비눈]\s*(?:와|오|올)", q):
        q = re.sub(r"(?:(?:우리|저희)\s*(?:집\s*)?)?(?:강아지|댕댕이|멍멍이)(?:랑|를|이랑|하고)?\s*(?:데리고\s*)?산책(?:은|을|하는데|시키는데|시켜야\s*하는데|가는데|나가는데|갈\s*건데)?(?:요)?[,.]?\s+(?!.*(?:하기\s*좋은|좋은\s*날))", "", q)
        q = re.sub(r"(?<=[가-힣]\s)(?:서핑|바다\s*낚시|낚시|골프|라운딩|스키|보드|드라이브)(?:하러|하는데|가는데|치러|타러)?(?:\s*가는데)?(?:요)?[,.]?\s+(?=(?:오늘|내일|모레|글피|주말|이번|다음|날씨))", "", q)
        q = re.sub(r"언제(?:가|쯤)?\s*(?:제일\s*|가장\s*)?덜\s*(?:추워|춥|추울)\S*", "몇 시에 제일 따뜻해", q) if re.search(r"오늘|내일|모레", q) else q
    q = re.sub(r"((?:새해|신년|내년)\s*첫)\s*해(?=(?:는|가)?\s+[^?]*(?:뜨|떠|뜰|돋))", r"\1날 해", q)  # 「새해 첫해 몇 시에 떠」
    q = re.sub(r"(?<![가-힣])낼(?=\s+(?!수|돈|거|것|건|게|세금|때|만한)\S)", "내일", q)
    q = re.sub(r"((?<![가-힣])전기(?:를|을)?\s*(?:한\s*달(?:에)?\s*)?)(?!(?:19|20)\d\d(?!\d))(\d{2,4})(?=(?:\s*정도|\s*쯤)?\s*(?:쓰면|썼|쓰는|쓴|사용)[^?]*(?:얼마|요금|전기세))", r"\1\2kWh", q)  # 「한 달 전기 200 쓰면 요금 얼마」
    q = re.sub(r"(?<=[가는은인던])디(?=[\s,])", "데", q)  # 「대전 가는디 추운가」
    q = re.sub(r"(?:첫\s*)?(월급|연봉)(?:을|를|이)?\s*(?:받았는데|받는데|나왔는데|받았어요|받았습니다)(?:요)?[,.]?\s+(?=\d)", r"\1 ", q)  # 「첫 월급 받았는데 230이면 적은 편인가」
    q = re.sub(rf"({GEN})(?:이?랑|하고|과|와)\s*({GEN})\s*(?:중에?\s*)?(?:누가|어디가|어느\s*(?:게|쪽이?))\s*(?:전기(?:를)?\s*)?(?:더\s*)?(많이|적게)\s*(?:만들|만드|생산|발전|나와|나오)\S*(?=\s*[?.!]*$)", lambda m: f"{m[1]}이랑 {m[2]} 중에 뭐가 더 {'많아' if m[3] == '많이' else '적어'}", q)
    q = re.sub(r"(?:전력|전기)\s*수급(?:이|은|는|상황은|\s*상황)?\s*(?:괜찮|안정|문제|위험|불안|어때|어떤|여유|걱정)\S*(?:\s*(?:없|있)\S*)?(?=\s*[?.!]*$)", "전기 부족해", q)
    q = re.sub(r"((?:초\s*)?미세\s*먼지|공기)(?:가|는)?\s*(?:없는|안\s*심한|덜\s*심한|덜한|깨끗한|맑은|안\s*나쁜)\s*(?=(?:도시|시도|곳|지역|데|동네)(?=[은는이가\s?.!]|$))", "미세먼지 적은 ", q)
    q = re.sub(r"^\S{2,8}\s*(?:을|를)?\s*차리려(?:는데|고\s*하는데)(?:요)?[,.]?\s+(?=[^?]*(?:학생|애들|아이들?|노인|어르신|젊은\s*사람|\d0대)(?:이|가|들이|은)?\s*(?:많|몇|얼마나))", "", q)  # 「학원 차리려는데 동탄에 학생 많아?」는 학원 수를 묻지 않았다
    q = re.sub(r"몇이(?:었|였)(?:지|죠|어|나|냐|니|더라)\S*", "얼마였지", q)  # 「작년 여름 전기 최고 몇이었지」
    q = re.sub(r"(여름|[678]월)(?:에|철)?\s*(?:폭염|무더위|불볕더위)\s*(?:때|에)?(?:에)?\s*(?=(?:전기|전력)[^?]*(?:최고|최대|피크))", r"\1 ", q)  # 가장 더운 날이 아니라 가장 많이 쓴 때를 물었다
    q = re.sub(r"((?:새벽|아침|낮|저녁|밤|오전|오후)\s*\S{1,3}\s*시)(?:에|쯤|쯤에)?\s+(?:[가-힣]+\s+)?(?:싣고|타고|들고|메고|몰고|배달|운전|배송|장사|운동|산책)\s*(?:하러\s*)?\S*(?:는데|건데)(?:요)?[,.]?\s+(?=[^?]*(?:추[워운울]|춥|얼|기온|몇\s*도|미끄|(?<![가-힣])[비눈]\s*[와오올]))", r"\1 ", q)  # 「새벽 5시에 배추 싣고 나가는데 길 얼까」
    q = re.sub(r"(경기|강원|충북|충남|전북|전남|경북|경남|충청[남북]|전라[남북]|경상[남북])도?\s*(?:에서|에선|에서는|안에서|내에서)?\s*(제일|가장|젤)\s*(추운|추웠던|더운|더웠던|따뜻한|따뜻했던|시원한)\s*(?:시군|시|군)(?=[은는이가\s?.!]|$)", r"\1도에서 \2 \3 곳", q)
    q = re.sub(r"^([가-힣]{2,4}?)(?:은|는|이|가)?\s*(여름|겨울)(?:에|엔|에는|이|은)?\s*(?:(?:진짜|정말|역시|원래)\s*)*(제일|가장|젤)\s*(더워|더운가|덥|추워|추운가|춥)\S*\s*[?.!]*$", r"\1 \2에 제일 \4", q)
    q = re.sub(rf"^((?:\S+에서\s+)?)([가-힣]{{2,6}}?)(?:을|를)?\s*(?:(?:하나|한\s*곳)\s*)?(?:내려는데|내려고\s*하는데|낼\s*건데|낼까\s*하는데|차릴\s*건데|차리려는데|차리려고\s*하는데|열\s*건데|열려는데|하려는데)(?:요)?[,.]?\s+((?:\S+(?:에서|에)\s+)?)[^?]*(?:덜|안)\s*(?:몰려|몰린|겹치|겹쳐|많|빽빽|치열)[^?]*\??$", r"\1\3\2 경쟁이 덜한 동네", q)  # 「편의점 하나 내려는데 어디가 덜 몰려 있어」
    q = re.sub(r"(?<![가-힣])해\s*뜨기\s*전(?:에는|에|엔)?(?=\s|[?.!]|$)", "새벽에", q)
    q = re.sub(r"(?<![가-힣])(?:(?:밤낮|낮밤)(?:의)?|(?:낮이?랑|낮과|낮하고)\s*밤(?:의)?|(?:밤이?랑|밤과|밤하고)\s*낮(?:의)?)\s*(?:기온|온도)\s*(?:차이|차)", "일교차", q)
    q = re.sub(r"(원전|원자력|석탄|가스|LNG)(?:은|는|이|가)?\s*(?:밤|낮)에도\s*(?:(?:낮|밤)(?:이랑|처럼|과|하고)?\s*)?(?:똑\s*같이|같이|계속|그대로|쉬지\s*않고)\s*(?:돌\S*|나\S*|만들\S*|가동\S*)", r"\1 낮이랑 밤 비교", q)
    q = re.sub(r"(?<![가-힣])(?:밤낮|낮밤)(?:으로|의)?(?=\s*(?:비교|차이|중에?|가운데|어느|언제|다[르른]|발전|비중))", "낮이랑 밤", q)
    q = re.sub(r"(?<=\s)(어[떰떄떠])(?:요)?(?=\s*[?.!]*$)", "어때", q)
    if "태양광" in q and re.search(r"오늘", q) and re.search(r"(?:나와|나오|나올|돼|될)\S*\s*[?.!]*$", q) and not re.search(r"지금|현재|까지|비중|예상|예측|어제|내일|왜|원전|석탄|가스|보다", q):
        q = q.rstrip("?!. ") + " 예상"  # 하루가 아직 끝나지 않았으므로 하루치 예상으로 답한다
    q = re.sub(r"([가-힣]+(?:집|방|점|실|원|국|페|당))\s*(?:을|를)?\s*(?:하기|차리기|열기|내기|창업하기|장사하기)(?:에|에는)?\s*(?:(?:제일|가장)\s*)?(?:좋은|괜찮은|나은)\s*(?=(?:동네|곳|데|지역))", r"\1 경쟁이 덜한 ", q)
    q = re.sub(r"(\d\s*(?:억|천|만|도|원|명|%)\S{0,3}?)\s*밑으로(?=[\s?.!]|$)", r"\1 아래로", q)
    q = re.sub(r"^(?:우리|저희)\s*동네(?:인|는|가)?\s+(?!\S*(?:인구|친구|가구))(?=(?:[가-힣]{2,4}\s+)?[가-힣]+[구시동군읍면](?:에서|에|은|는|의)?\s)", "", q)  # 「우리 동네 부산 연제구 아파트 얼마야」의 「동네」는 어느 동네인지를 묻는 말이 아니다
    q = re.sub(r"고령화(?:가|는|율이|율)?\s*(?:(?:제일|가장|많이|젤)\s*)*(?:심한|심각한|높은|진행된|(?:진행|많이)\s*된)\s*(?=(?:시군구|시도|도시|동네|지역|곳|데|[구시군동])(?:[은는이가\s?.!]|$))", "60세 이상 비율이 가장 높은 ", q)
    q = re.sub(r"고령화(?:가|는|율이|율)?\s*(?:제일|가장)\s*(?:심|높)\S*(?=\s*[?.!]*$)", "60세 이상 비율이 가장 높은 곳", q)
    if re.search(r"인구|사람|주민|명", q):  # 「만 명도 안 되는 군」. 「몇만 명」은 그대로 둔다
        q = re.sub(r"(?<![\d가-힣.,])(?<!\d )(?<!몇 )(백만|십만|만|천)\s*명", lambda m: {"백만": "100만", "십만": "10만", "만": "1만", "천": "1000"}[m[1]] + " 명", q)
        many = {"천만": "1000만", "오백만": "500만", "삼백만": "300만", "이백만": "200만", "백만": "100만", "오십만": "50만", "삼십만": "30만", "이십만": "20만", "십만": "10만", "오만": "5만", "삼만": "3만"}
        q = re.sub(rf"(?<![\d가-힣.,])(?<!\d )(?<!몇 )({'|'.join(many)})(?=\s*(?:명\s*)?(?:이|도|을|를|은|보다)?\s*(?:도\s*)?(?:안\s*[되돼]|넘|이하|이상|아래|미만|못\s*[되돼미]|적|많))", lambda m: many[m[1]], q)  # 「인구 십만 안 되는 시」
    q = re.sub(r"(?<![가-힣])(밤|새벽|낮|아침|저녁)(?:에|에는)?\s*(?:전기|전력)(?:를|을)?\s*(?:많이\s*|덜\s*|적게\s*)?(?:쓰는|쓸|사용하는)\s*(?:게|것이|편이|거)\s*(?:더\s*)?(?:이득|이익|유리|싸|싼|저렴|좋)[가-힣]*(?=\s*[?.!]*$)", r"\1에 도매가격 더 싸", q)
    q = re.sub(r"(?:나들이|놀러|소풍|캠핑|여행|산책)\s*(?:가기|하기)?(?:에)?\s*(?:좋은|괜찮은)\s*(?:데|곳)\s*(?=날씨)", "", q)
    q = re.sub(r"얼마씩\s*(?=하|해)", "얼마 ", q)
    q = re.sub(r"(전기|전력)(?:를|을)?\s*(?:쓰는|사용하는)\s*(?:양|량)(?:은|이)?\s*(?:얼마나|얼마|어느\s*정도)\S*(?:\s*(?:돼|되|될|나와|나오|많)\S*)?(?=\s*[?.!]*$)", r"\1 얼마나 써", q)  # 「새벽 3시에 전기 쓰는 양 얼마나 돼」
    q = re.sub(r"신기록(?:이|을|은)?\s*(?:났|나왔|나온|세웠|세운|썼|찍었|달성했)[가-힣]*", "기록 깼어", q)
    q = re.sub(rf"^({GEN})(?:은|는|이|가)?\s*(여름|겨울)(?:철)?(?:에는|에|엔|이면|되면|이\s*되면)?\s*(?:(?:얼마나|많이|더|확)\s*)*(?:줄|늘|떨어지|떨어져|적게\s*나|많이\s*나)\S*(?=\s*[?.!]*$)", lambda m: f"{m[1]} {m[2]}이랑 {'겨울' if m[2] == '여름' else '여름'} 비교", q)  # 다른 철과 견주어야 줄었는지 알 수 있다
    q = re.sub(r"응급실(?:이|은)?\s*있는\s*(?=(?:구|시|군|시군구)(?=[은는이가\s?.!]|$))", "응급실 많은 ", q)
    q = re.sub(r"^([가-힣]{2,6}(?:에서?|에)?)\s*(?:(?:살면|살아도|가면|이사\s*가면)\s*)?(?:큰\s*|종합\s*)?병원(?:이|은|까지)?\s*(?:많이\s*)?(?:멀|먼가|가까)\S*\s*[?.!]*$", r"\1 응급실 먼 동네", q)
    q = re.sub(r"(?<![가-힣])(?:서울|부산|대구|인천|광주|대전|울산|세종|경기도?)\s*말고\s+(?=(?:서울|부산|대구|인천|광주|대전|울산|세종|경기)(?:도|시)?(?:에서|에|의)?\s)", "", q)  # 「서울 말고 경기도에서」는 경기만 묻는 말이다
    q = re.sub(r"([월화수목금토일])욜(?=[에은날\s?.!]|$)", r"\1요일", q).replace("날시", "날씨").replace("요일날 ", "요일 ")
    q = re.sub(r"^(.*?)(?<=\s)(\S+\s*적)(?:이|은)?\s*((?:올해|작년|지난해|재작년|이번\s*달|지난\s*달|최근|요즘)(?:에|에도)?)\s*(?=있|없)", r"\3 \1\2 ", q)  # 「0원 된 적 올해 있어?」
    if re.search(r"춥|추[워운울]|덥|더[워운울]|비\s|우산(?!동)|눈\s|날씨|기온|영[하상]|몇\s*도", q):
        q = re.sub(r"(?:(?<=\s)아침\s*(?:에\s*)?)?(출근|퇴근|등교|하교|등원|하원)\s*(?:할|하는)\s*(?:때|시간)(?:에는|에|엔)?", lambda m: "아침에" if m[1] in ("출근", "등교", "등원") else "저녁에" if m[1] == "퇴근" else "오후에", q)
        if re.search(r"추워|추울|춥|더워|더울|덥", q) and not re.search(r"추웠|더웠|어제|그제|지난|작년|저번", q):
            q = re.sub(r"(?<![가-힣])퇴근\s*(?:길|시간)(?:에는|에|엔|은)?(?=\s)", "저녁에", q)  # 「오늘 퇴근길 추워요?」
            q = re.sub(r"^(?=(?:아침|저녁)에\s+(?:[가-힣]{2,5}\s+)?(?:많이\s*)?(?:추|춥|더|덥))", "오늘 ", q)  # 날을 말하지 않은 「퇴근할 때 추워?」는 어제가 아니라 오늘이다
            q = re.sub(r"(?<![가-힣])새해(?:에는|에|엔)(?=\s)", "새해 첫날", q)
    if re.search(r"전기|전력|수요|도매", q):
        q = re.sub(r"(출근|퇴근)\s*(?:할|하는)\s*(?:때|시간)", r"\1 시간", q)
    q = re.sub(r"^((?:원\s*달러\s*)?(?:달러|엔화?|유로|위안화?|환율)(?:\s*환율)?)(?:은|는|이|가)?\s*((?:\d+\s*(?:년|달|개월)\s*전|작년|지난해|지난달|지난주))(?:이?랑|하고|과|와)?\s*비교\S*(?:\s*(?:해\s*줘|하면|해줘))?\s*[?.!]*$", r"\1 \2보다 올랐어?", q)
    q = re.sub(r"((?:빨래|세탁|세차|산책|등산|나들이|소풍|캠핑|운동)(?:은|는|를|을)?)\s*(?:언제|무슨\s*요일(?:에|이)?|며칠(?:에|이)?)\s*(?:하면|하는\s*(?:게|것이|편이)|가면|가는\s*(?:게|것이|편이)|널면|해야|가야|할까|갈까|하지|가지)\S*(?:\s*(?:(?:제일|가장)\s*)?(?:좋|괜찮|나을|나아|낫|돼|될까|되)\S*)?(?=\s*[?.!]*$)",
               lambda m: re.sub(r"[은는를을]$", "", m[1]) + "하기 좋은 날", q)  # 「이번 주에 빨래 언제 하면 좋아」
    q = re.sub(r"(?<![가-힣])(비|눈)(?:이|가)?\s*(?:많이\s*)?(?:온|내린)다(?:는데|던데|고\s*하는데|고\s*하던데)(?:요)?[,.]?\s*(?:진짜|정말|맞|사실)\S*", r"\1 와?", q)  # 「내일 눈 온다는데 진짜야?」
    q = re.sub(r"(\d+|한|두)\s*년\s*반(?=\s|$|[?.!]|동안|사이|전)", r"\1년 6개월", q)
    if re.search(r"전기|전력|원전|원자력|발전|석탄|가스|태양광", q):
        q = re.sub(r"몇\s*(?:기가\s*와트|메가\s*와트|기가|메가|GW|MW|gw|mw)(?!h)(?:나|쯤|정도)?(?:\s*(?:나|쯤)(?=\s))?", "얼마나", q)
    if re.search(r"전기|전력", q) and re.search(r"쓸(?:까|지|\s*(?:것|거|예정))|쓰려나", q) and re.search(r"(?<!\d)\d{1,2}\s*시", q) and not re.search(r"오늘|내일|모레|글피|요일|주말|이번|다음|새해|신정|연휴|\d\s*(?:일|월)|보통|평소|언제|몇\s*시", q):
        q = "오늘 " + q  # 「밤 9시에 전기 얼마나 쓸까」는 지난 네 주의 평균이 아니라 다가오는 그 시각이다
    q = re.sub(r"(제일|가장)\s*큰\s*도시", r"인구 \1 많은 도시", q)
    q = re.sub(r"(인구(?:가|는)?)\s*(?:몇\s*명|얼마)(?:이고|이며|인데|인지|이랑|하고)[,.]?\s+(?=(?:작년|지난해|\d+\s*년\s*전|예전|전)\S*)", r"\1 ", q)  # 「인구 몇 명이고 작년보다 줄었어?」. 변화를 답할 때 지금 수도 함께 말한다
    q = re.sub(r"(?<![가-힣\d])월세\s*(\d{2,3})(?:\s*만)?(?=\s*(?:으?로|에|짜리|정도|이하|까지|안))(?!\s*\d)", r"월세 \1만원", q)
    q = re.sub(r"(월세\s*\d{2,3}만원\s*(?:으?로|에|이하로?|정도로?|까지)?\s*)(?:살\s*만한|지낼\s*만한|구할\s*만한|들어갈\s*만한)\s*(?:데|곳|동네)", r"\1살 수 있는 동네", q)
    q = re.sub(r"(?<!\d)([1-9]\d)\s*평(?:대|형|짜리)?(?:을|를|은|는)?\s*(?:사려면|살려면|사는\s*데|살라면)\s*(?:돈\s*)?(?:얼마(?:나|쯤|정도)?|몇\s*억)\S*(?:\s*(?:있어야|필요|들|드|모아야|하|돼|되|해)\S*)*(?=\s*[?.!]*$)", r"\1평 아파트 얼마야", q)  # 「24평 사려면 얼마 있어야 돼」
    q = re.sub(r"공기(?:가|는)?\s*(?:요새|요즘|오늘|지금)?\s*왜\s*(?:이래|이러|이렇|저래|그래|나빠|나쁘|안\s*좋|탁|뿌옇|더러)\S*", "공기 어때", q)  # 까닭은 모르지만 얼마나 나쁜지는 답할 수 있다
    if re.search(r"추[워운웠울]|춥|더[워운웠울]|덥|따뜻|기온", q) and not re.search(r"전기|전력|수요", q):
        q = re.sub(r"(작년|지난해)\s*(?:이맘때|이때쯤?|요맘때)\s*(?=보다|대비|에\s*비|이랑|하고|과|와)", r"\1", q)  # 「작년 이맘때보다 추워?」를 한 해 전체의 평년 비교로 읽던 것
    q = re.sub(r"^(?:새벽|아침|낮|오후|저녁|밤)?\s*\d{1,2}\s*시(?:에|가|쯤|쯤에)?\s*(?:전기|전력)(?:를|을)?\s*(?:제일|가장)\s*(적게|많이|덜)\s*(?:쓰|사용하)\S*(?:\s*(?:시간|거|게|때)\S*)?\s*(?:맞|아니|아냐|이지|인가)?\S*\s*[?.!]*$", lambda m: f"전기 하루 중 몇 시에 제일 {'많이' if m[1] == '많이' else '적게'} 써?", q)
    q = re.sub(r"일하는\s*사람(?:들)?(?:이|은)?\s*((?:제일|가장)\s*)?(많은|적은)\s*(?=(?:구|시|군|시도|도시|시군구)(?:[은는이가\s?.!]|$))", r"직장인 \1\2 ", q)
    q = re.sub(r"(?<![가-힣])(?:강아지|고양이|반려\s*(?:동물|견|묘)|애견|동물)\s*병원", "동물병원", q)
    q = re.sub(r"(\d\s*(?:년|달|개월|주|일)\s*전)엔(?=\s|[?.!]|$)", r"\1에는", q)
    q = re.sub(r"((?:제일|가장|젤)\s[^?]*날)(?:이|은)?\s*며칠(?:이야|야|이지|이었어|이었지|인가|인가요|이에요|예요|이죠|이냐)?(?:요)?(?=\s*[?.!]*$)", r"\1 언제야", q)
    q = re.sub(r"(?<=[가-힣](?:집|방|실|원|점|국|페|당|게)\s)하려(?:는데|고\s*하는데|고\s*해|고)(?:요)?(?=[,.]?\s)", "차리려는데", q)
    q = re.sub(r"애기(?=[들가는은도를\s]|$)", "아기", q)
    q = re.sub(r"^((?:지금|오늘)\s*)?공항(?:에|은|이)?\s*(?=(?:(?:지금|오늘|요즘)\s*)?(?:줄|사람|대기|붐비|붐벼|혼잡|얼마나\s*기다))", r"\1인천공항 출국장 ", q)  # 줄의 길이를 아는 공항은 인천뿐이다
    q = re.sub(r"(?<![가-힣])(?:눈비|비눈)(?=[가는은나\s])", "비", q)
    if re.search(r"전기|전력|수요|피크", q):
        q = re.sub(r"(?:얼마|몇\s*MW)까지\s*(?:갔|올라갔|올랐|찍었|나왔|치솟았)\S*", "얼마였어", q)
    q = re.sub(r"(?<![가-힣])(미국|일본|중국|유럽|영국)\s*(?:돈|화폐)(?=[은는이가\s?]|$)", lambda m: {"미국": "달러", "일본": "엔화", "중국": "위안화", "유럽": "유로", "영국": "파운드"}[m[1]], q)
    q = re.sub(r"^\S+(?:\s\S+)?\s*때문에\s*(?:그러는데|그런데|묻는데|물어보는데|궁금한데|알아보는데|필요한데|보는데)(?:요)?[,.]?\s+", "", q)  # 「연말정산 때문에 그러는데 평균 소득 얼마야」
    q = re.sub(r"(?<![가-힣])(?:우리|저희)\s*집(?:이|은)?\s+(?=[가-힣]{2,}인데)", "", q)
    q = re.sub(r"(?<=\s)(?:더\s*)?(?:적게|덜|조금)\s*(?=왔|내렸|온\s*거)", "많이 ", q) if re.search(r"(?<![가-힣])(?:비|눈)[^?]*보다|보다[^?]*(?<![가-힣])(?:비|눈)", q) else q  # 어느 쪽이 많은지는 답이 말한다
    q = re.sub(r"(?:밤|새벽)?(?:에|에는)?\s*몇\s*도(?:까지|로)?\s*(?:내려|떨어)(?![졌갔])\S*", " 최저기온은?", q)
    q = re.sub(r"(?:낮)?(?:에|에는)?\s*몇\s*도(?:까지|로)?\s*(?:올라)\S*", " 최고기온은?", q)
    q = re.sub(r"공기(?:가|는)?\s*(요새|요즘)(?=\s)", r"요즘 공기", re.sub(r"(공기(?:가|는)?\s*(?:요새|요즘)?\s*)안\s*좋(?:아|은가|나|니|지)\S*", r"\1나빠", q))
    q = re.sub(r"[가-힣]+(?:\s*가게)?(?:를|을)?\s*(?:차리면|열면|하면)\s+(?=(?:어디|어느)\S*\s*사람\S*\s*많)", "", q)
    q = re.sub(r"나이(?:가)?\s*(?:더\s*)?어린\s*(?:데|곳|쪽|동네)(?:은|는|가|이)?(?:\s*어디\S*)?(?=\s*[?.!]*$)", "어디가 더 젊어", q)
    q = re.sub(r"(?<![가-힣])(?:인구|사람|주민)(?:이|가|들이|은|는)?\s*((?:(?:제일|가장|젤|많이|빨리|빠르게|자꾸|계속|확)\s*)*)(주는|느는|빠지는|빠져나가는|불어나는)\s*(?=(?:데|곳|동네|지역|도시|시도|시군구|[시군구동])(?:[은는이가\s?.!]|$))", lambda m: f"인구 {m[1]}{'늘어난' if m[2][0] in '느불' else '줄어든'} ", q)  # 「인구 제일 빨리 주는 데가 어디야」
    q = either(q)
    q = re.sub(r"(?<=[가-힣]\s)할\s*(?:건데|거임|거야|거예요|예정인데|생각인데)(?:요)?(?=[,.]?\s)", "차리려는데", q) if re.search(r"(?:집|가게|카페|식당|미용실|편의점|학원)\s+할\s*[건거예생]", q) else q
    q = re.sub(r"차릴\s*(?:건데|거임|거야|거예요|예정인데|생각인데)(?:요)?(?=[,.]?\s)", "차리려는데", q)
    q = re.sub(r"어디임(?=\s*[?.!]*$)", "어디야", re.sub(r"(?<=[운은싼은는])\s*데가(?=\s+어디)", " 곳이", q))
    q = re.sub(r"(?<![가-힣])맥주\s*(?:가게|집)", "술집", re.sub(NOT_STOCK, r"\1는", q))
    q = re.sub(r"(?<![가-힣])(이번|지난|저번|다음)주가(?=\s)", r"\1 주는", q)
    q = re.sub(r"(?<![가-힣])젤(?:\s+|(?=많|만[은이]|비싼|싼|높|낮|추|더|큰|작|잘|적|좋))", "제일 ", q)
    q = re.sub(r"(?<=(?:제일|가장)\s)\s*만(?=[은이]\s)", "많", q)  # 「카페 젤 만은 구」
    fixed = str.maketrans("썻왓랏럿렷웟됏엇앗졋쳣햇갓낫겟잇", "썼왔랐렀렸웠됐었았졌쳤했갔났겠있")
    return re.sub(r"(?<=[가-힣])[왓랏럿렷웟됏엇앗졋쳣햇갓낫겟](?=[어나니지던을는다습])|(?<![가-힣])[썻왓햇갓잇](?=[어나니지던을는다습])|(?<=[가-힣])썻", lambda m: m[0].translate(fixed), re.sub(r"전기\s*자동차", "전기차", re.sub(r"(?<!신)재생\s*에너지", "신재생", q.replace("됬", "됐"))))


def year_close(q, today):
    """「연말에 전기 얼마나 썼어」. 크리스마스부터 한 해의 마지막 날까지로 본다. 1월에 말하는 연말은 지난 연말이다."""
    if not re.search(r"(?<![가-힣])연말", q) or not (re.search(r"전기(?!\s*(?:요금|세|료|차))|전력|수요|도매|SMP", q) or re.search(rf"{FORESEEN}|추웠|더웠|왔", q) and re.search(r"지난\s*연말|[웠왔]", q)) or re.search(r"정산|쓸까|예측|예상|20\d\d|작년|지난해|보다", q):
        return q
    y = today.year - (today.month < 7 or bool(re.search(r"지난\s*연말", q)))
    a, b = date(y, 12, 25), min(date(y, 12, 31), today)
    return re.sub(r"(?<![가-힣])(?:지난\s*)?연말(?:에는|에|엔|은|의)?", _span(a, b) + " ", q) if a <= b else q


def new_day(q, today):
    """「새해 첫 출근날 추워?」 「새해 첫 월요일」을 날짜로. 두면 「새해」만 읽고 쉬는 날인 1월 1일로 답한다. 1월 1일 당일에 말한 「새해 첫날」은 오늘이다."""
    from .closed import off
    if (today.month == 12 or today.month == 1 and today.day < 15) and not re.search(r"언제|며칠", q):
        first = date(today.year + (today.month == 12), 1, 1)

        def turn(m):
            days = (first + timedelta(days=n) for n in range(14))
            d = next(d for d in days if (WD[d.weekday()] == m["요일"] if m["요일"] else d.weekday() < 5 and not off(d)))
            return f"{f'{d.year}년 ' if d < today else ''}{d.month}월 {d.day}일 "
        q = re.sub(rf"(?:새해|신년|내년|올해)\s*(?:들어\s*)?첫\s*(?:(?:출근|근무|일)\s*(?:하는\s*)?(?:날|일)|출근(?!\s*길)|평일|(?P<요일>[{WD}])요일)(?:에는|에|은|는)?", turn, q)
        if today == first and re.search(rf"{FORESEEN}|추웠|더웠|전기|도매", q):
            q = re.sub(r"(?<!년 )(?<!년)(?:새해\s*첫\s*날|(?<![가-힣])신정|(?<!\d)1월\s*1일)(?!\s*(?:부터|~|이|과|와|하고|보다|해|인))(?:에는|에|은|는)?", "오늘", q)
    return q


def new_week(q, today):
    """「새해 첫 주에 추워진대?」를 날짜로. 두면 「새해」만 읽고 하루로 답한다."""
    y = today.year + (today.month == 12)
    a, b = max(date(y, 1, 1), today), min(date(y, 1, 7), today + timedelta(days=6))  # 예상은 엿새 뒤까지 있다
    if a > b or re.search(r"[왔였했었았겼렸웠]|작년", q):
        return q
    return re.sub(r"(?:(?:새해|내년|신년|올해)\s*첫\s*|(?<!\d)1월\s*첫\s*(?:째\s*)?)주(?!\s*(?:말|식))(?:에는|에|은|는)?", f"1월 {a.day}일부터 1월 {b.day}일까지 " if a < b else f"1월 {a.day}일 ", q)


FORESEEN = r"추[워운울]|춥|더[워운울]|덥|따뜻|기온|날씨|몇\s*도|(?<![가-힣])(?:비|눈)\s*(?:와|오|올|내)|바람"  # 앞날을 며칠씩 답할 수 있는 말(미세먼지는 글피까지뿐이라 뺐다)


def near_break(today):
    """주말과 공휴일이 사흘 넘게 이어지는 가장 가까운 때의 (첫날, 마지막 날). 오늘이 그 안이면 그때. 아홉 주 안에 없으면 None."""
    red = {d for y in (today.year, today.year + 1) for d in holidays.country_holidays("KR", years=y)}
    off = lambda d: d in red or d.weekday() > 4  # noqa: E731
    a = today
    while off(a - timedelta(days=1)) and off(a):
        a -= timedelta(days=1)
    while a < today + timedelta(days=63):
        b = a
        while off(b):
            b += timedelta(days=1)
        if (b - a).days > 2:
            return a, b - timedelta(days=1)
        a = b + timedelta(days=1)
    return None


def this_break(q, today):
    """「이번 연휴 평창 추워?」를 날짜로. 주말과 공휴일이 사흘 넘게 이어지는 가장 가까운 때이고, 엿새 안에 시작할 때만 읽는다. 두면 지난 날씨로 답한다."""
    if re.search(FORESEEN, q) and not re.search(r"혼잡|한산|붐|추천|장소|어디", q):  # 「내일 등산 갈건데 추워?」 「스키장 갈건데 평창 추워?」의 가는 일은 물음이 아니다
        q = re.sub(r"(?<![가-힣])(?:(?:등산|산행|캠핑|나들이|소풍|낚시|(?<=\s)여행)(?:을|를|하러)?\s*|(?<=스키장\s)|(?<=스키장에\s))갈\s*건데(?:요)?[,.]?\s+(?=\S)", "", q)
    m = re.search(r"(?<![가-힣])(?:이번\s*|다가오는\s*|새해\s*|신정\s*)?연휴(?:\s*(?:때|동안|기간|내내))?(?:에는|에|엔|은|는)?(?=\s)", q)
    if not m or not re.search(FORESEEN + r"|미세\s*먼지", q) or re.search(r"설|추석|명절|작년|지난|저번|[왔였했었았겼렸웠]|전기|전력|크리스마스", q):
        return q
    if not (near := near_break(today)):
        return q
    a, b = max(near[0], today), near[1]
    if (a - today).days > 6:
        return q
    if re.search(r"미세\s*먼지", q):  # 미세먼지의 앞날은 글피까지뿐이라 첫날로 묻는다
        return q.replace(m[0], ("오늘", "내일", "모레", "글피")[(a - today).days], 1) if (a - today).days < 4 else q
    b = min(b, today + timedelta(days=6))
    if x := re.match(r"\s*[^?!.,]{1,20}?(?:건데|는데|은데|인데)(?:요)?[,.]?\s+(?=\S)", q[m.end():]):  # 「이번 연휴에 스키장 갈건데 평창 추워?」의 날짜는 물음 쪽에 붙인다
        q = q[:m.start()] + q[m.end():m.end() + x.end()].lstrip() + m[0] + " " + q[m.end() + x.end():]
    return q.replace(m[0], f"{a.month}월 {a.day}일부터 {b.month}월 {b.day}일까지" if a < b else f"{a.month}월 {a.day}일", 1)


def year_round(q):
    """「일년 중에 전기 제일 많이 쓴 날」은 자료 전체가 아니라 가장 최근 한 해다. 두면 2024년의 하루로 답한다."""
    if re.search(r"작년|지난해|재작년|올해|금년|20\d\d|역대|지금까지", q):
        return q
    return re.sub(r"(?<![\d가-힣])(?:1|일|한)\s*(?:년|해)\s*(?:중|가운데)(?:에서|에|의)?(?=\s)", "최근 1년 동안", q)


def this_new_year(q):
    """「금요일이 새해인데 전기 덜 써?」의 요일과 새해를 「새해 첫날」 하나로. 두면 한 해의 금요일 평균이나 이번 주의 지난 며칠로 답한다."""
    return re.sub(rf"(?:(?:이번|다음)\s*주\s*)?[{WD}]요일(?:이|은|에)?\s*(?:새해(?:\s*첫\s*날)?|신정)\s*(?:인데|이라서?|라서|니까|이니까|이야|이고|이지)?(?:요)?[,.]?(?=\s|$)", "새해 첫날", q)


GEN = r"(?:원전|원자력|석탄|가스|LNG|lng|태양광|풍력|수력|신재생)(?:\s*(?:발전소?|발전량))?"
THEN = r"작년|지난해|재작년|올해|지난\s*달|이번\s*달|20\d\d년(?:\s*\d{1,2}월)?"


def which_fuel(q):
    """「작년에 가스가 석탄보다 많았어?」의 「보다」는 발전원끼리 견준 것이다. 두면 작년과 올해를 견준다. 「몇 배」는 그대로 둔다."""
    m = re.fullmatch(rf"\s*(?:(?P<앞때>{THEN})(?:에는|에|엔)?\s+)?(?P<가>{GEN})(?:이|가|은|는)?\s*(?P<나>{GEN})보다\s*(?P<배>몇\s*배(?:나|쯤)?\s*)?(?:더\s*)?(?:많|적)\S*(?:\s+(?P<뒤때>{THEN})(?:에는|에|엔)?)?\s*[?.!]*", q)
    if not m or not (when := m["앞때"] or m["뒤때"]):
        return q
    return f"{when} {m['가']}{'이랑' if (ord(m['가'][-1]) - 0xAC00) % 28 else '랑'} {m['나']} {'몇 배 ' if m['배'] else ''}뭐가 더 많아?" if m["가"][-1] >= "가" else f"{when} {m['나']}{'이랑' if (ord(m['나'][-1]) - 0xAC00) % 28 else '랑'} {m['가']} {'몇 배 ' if m['배'] else ''}뭐가 더 많아?"


def spell(q):
    """입말 · 줄임말만 표준말로."""
    for pat, to in SPELL:
        q = re.sub(pat, to, q)
    return q


LONG = r"동안|연속|이내|넘|이상|이하|정도|평균|내내|(?:간|전|뒤|후|치|만|째)(?=에|부터|보다|까지|과|의|은|이|\s|[?.!]|$)"


def twice_ago(q, today):
    """「지지난주」 「저저번 달」 「그그저께」를 날짜로. 두면 「지난주」만 읽고 「지」가 남아 막힌다."""
    ago = r"(?<![가-힣])(?:지지난|저저번|지난\s*지난|저번\s*저번)\s*"
    monday, first = today - timedelta(days=today.weekday() + 14), (pd.Timestamp(today).replace(day=1) - pd.DateOffset(months=2)).date()
    say = lambda d: f"{f'{d.year}년 ' if d.year != today.year else ''}{d.month}월 {d.day}일"  # noqa: E731
    def years_ago(m):  # 「5년 전 오늘」 「2020년 이맘때」. 두면 「오늘」만 읽는다. 작년 · 재작년은 plain()이 읽는다
        n = int(m[1]) if m[1] else today.year - int(m[2])
        if not 0 < n < 60:
            return m[0]
        if m[3] in ("오늘", "이날", "어제"):
            return say(_back(today - timedelta(days=m[3] == "어제"), n))
        return _span(_back(today - timedelta(days=6), n), _back(today, n)) + " "
    q = re.sub(r"(?<!\d)(?:(\d{1,2})\s*년\s*전\s*(?:의\s*)?|(20\d\d)\s*년\s*)(오늘|이날|어제|이맘때|이맘쯤|이때쯤)(?!\s*(?:보다|대비|에?\s*비해|이?랑|하고|과|와))", years_ago, q)
    q = re.sub(rf"{ago}주말|(?<![가-힣])전전주\s*주말", f"{say(monday + timedelta(days=5))}~{say(monday + timedelta(days=6))}", q)
    q = re.sub(rf"(?:{ago}주|(?<![가-힣])전전주)(?!\s*[{WD}]요일)", f"{say(monday)}~{say(monday + timedelta(days=6))}", q)
    q = re.sub(rf"{ago}(?:주\s*)?([{WD}])요일", lambda m: say(monday + timedelta(days=WD.index(m[1]))), q)
    q = re.sub(rf"{ago}달|(?<![가-힣])전전달", f"{f'{first.year}년 ' if first.year != today.year else ''}{first.month}월", q)
    return re.sub(r"(?<![가-힣])그그(?:저께|제)|(?<![가-힣])그끄(?:저께|제)|(?<![가-힣])엊그저께", say(today - timedelta(days=3)), q) if "엊그" not in q else q


def last_day(q):
    """「12월 마지막 날」 「올해 마지막 날」을 날짜로."""
    q = re.sub(r"(?<!\d)(1[0-2]|[1-9])월\s*(?:의\s*)?(?:마지막\s*날|말일)", lambda m: f"{m[1]}월 {monthrange(2027, int(m[1]))[1]}일", q)
    return re.sub(r"(?<=[년해])(?:의)?\s*마지막\s*날", " 12월 31일", q)


def today_said(q, today):
    """오늘을 날짜로 물은 「12월 31일에 대전 눈 와?」를 「오늘」로. 두면 지난 날로 읽어 그저께 날씨로 답한다."""
    if not re.search(SKY, q) or re.search(r"[썼왔았었였겼쳤렸웠했]|전기(?!차)|전력|보다|비교|작년|지난|20\d\d|평년|평소", q) or len(re.findall(r"\d\s*일", q)) > 1:
        return q
    return re.sub(rf"(?:올해\s*)?(?<!\d){today.month}\s*월\s*{today.day}\s*일(?:에|날)?(?=은|\s|[?.!]|$)", "오늘", q)


def bare_day(q, today):
    """달을 말하지 않은 「31일에 눈 와?」 「25일 전기 얼마나 썼어」. 지난 일은 가장 최근의 그 날, 앞일은 엿새 안의 그 날로 읽는다."""
    m = re.search(rf"(?<![\d월년])(?<!월 )([12]\d|3[01]|[1-9])일(?=에|은|날|\s|[?.!]|$)(?!\s*(?:{LONG}))", q)
    if not m or len(re.findall(r"\d\s*일", q)) > 1 or re.search(r"\d\s*월|이번\s*달|지난\s*달|매[달월]|최근|지난|앞으로", q):
        return q
    old = re.search(r"[썼왔았었였겼쳤렸]", q)
    near = [today + timedelta(days=n) for n in (range(0, -31, -1) if old else range(0, 7))]
    day = next((d for d in near if d.day == int(m[1])), None)
    if day is None or not old and day.day < 7 and re.search(r"예측|예보|전망", q):  # 「3일 예측」은 사흘 치일 수 있다
        return q
    return f"{q[:m.start()]}{day.month}월 {day.day}일{q[m.end():]}"


SKY = r"날씨|기온|온도|추[워운울]|춥|더[워운울]|덥|따뜻|따듯|몇\s*도|우산(?!동)|(?<![가-힣])(?:비|눈)(?=\s|[가는]?\s*(?:와|오|올|내))"


def this_year(q, today):
    """「2026년 코스피」의 2026년이 올해면 「올해」로. 주식 답은 지난 해의 이름만 알아들어 1년 변화로 답했다."""
    if not re.search(r"코스피|코스닥|나스닥|주가|주식|증시|종목", q) or len(re.findall(r"20\d\d", q)) != 1 or re.search(r"작년|지난해|올해|부터|까지|이후|\d\s*월", q):
        return q
    return re.sub(rf"(?<!\d){today.year}\s*년(?:도)?(?=에|\s|[?.!]|$)", "올해", q)


PASSED = ((r"새벽(?!\s*배송)", 6), (r"아침(?!고요)|(?<!출)출근|등[교굣]", 10), (r"오전", 12), (r"점심", 14), (r"오후|(?<![가-힣])낮에", 18), (r"퇴근(?!\s*(?:인데|이라|했|하는데|하고|중))|하[교굣]", 21), (r"저녁", 22))  # 하루의 때와, 그때가 다 지난 시각


def coming_hour(q, now):
    """밤에 물은 「새벽 3시 서울 몇 도야」 「아침에 추워?」는 이미 지난 오늘이 아니라 내일이다. 날을 말했거나 지난 일을 물었으면 그대로 둔다."""
    from .hours import OCLOCK, clock
    if not re.search(rf"{SKY}|바람|안개|미세\s*먼지|공기|체감|습도", q) or re.search(r"오늘|금일|어제|그제|내일|모레|글피|요일|주말|평일|이번|다음|지난|저번|최근|작년|올해|내년|새해|신정|첫|설(?:날|\s)|추석|크리스마스|성탄|연휴|명절|\d\s*[일월년]|봄|여름|가을|겨울|요즘|요새|평소|평년|보통|대개|원래|항상|매일|마다|아까|방금|지금|현재|보다|비교|전기|전력|도매|SMP|[썼왔았었였겼쳤렸웠했]", q):
        return q
    at = re.search(OCLOCK, q)
    if at:
        h = clock(at)
        return f"{q[:at.start()]}내일 {q[at.start():]}" if at["때"] != "밤" and h is not None and h < now.hour else q
    said = [(m.start(), end) for part, end in PASSED if (m := re.search(part, q))]
    if not said or re.search(r"(?<![가-힣])밤", q) or any(end > now.hour for _, end in said):
        return q
    i = min(said)[0]
    return f"{q[:i]}내일 {q[i:]}"


def coming_day(q, today):
    """「수요일에 대구 추워?」의 요일을 날짜로. 지난 일이라고 하지 않았으면 오늘부터 가장 가까운 그 요일이다. 두면 「수요」가 전기로 읽히거나 지난주 날씨로 답한다."""
    if re.search(r"전기|전력|도매|SMP", q) and not re.search(r"요금|전기차|보다|비교|[이하]?랑\s", q):  # 「내년 1월에 전기 얼마나 쓸까」. 앞날은 예측하지 않으므로 web.coming_month가 가장 최근의 그 달로 답하고 밝힌다
        q = re.sub(r"내년\s*(?=(?:1[0-2]|[1-9])\s*월(?!\s*\d+\s*일)[^?]*(?:까|(?:것|거)\s*같\S*)(?:요)?\s*\??$)", "", q)
    if re.search(SKY, q) and re.search(r"(?<![가-힣])주말", q) and not re.search(r"[썼왔았었였겼쳤렸웠했]|전기|전력|수요|사용|가격|발전|지난|지지난|저번|이번|오는|다음|작년|올해|매주|마다|평일|평균|보통|별로|보다|비교|\d|주말\s*(?:전|마다|동안\s*평균)", q):
        q = re.sub(r"(?<![가-힣])주말", "이번 주말", q, count=1)  # 「주말 날씨」는 다가오는 주말이다
    m = re.search(rf"(?:(다음)\s*주\s*|(이번\s*주|오는)\s*)?(?<![가-힣])([{WD}])요일(?=에|은|날|\s|[?.!]|$)", q)
    if not m or not re.search(SKY, q) or len(re.findall(rf"[{WD}]요일", q)) > 1 or re.search(r"[썼왔았었였겼쳤렸웠했]|전기|전력|수요(?!일)|사용|가격|발전|지난|저번|매주|마다|평일|주말|보다|비교|\d\s*일", q):
        return q
    at = today - timedelta(days=today.weekday()) + timedelta(days=WD.index(m[3]) + (7 if m[1] else 0))
    if at < today:
        if m[2] and m[2] != "오는":  # 이번 주의 지나간 요일
            return q
        at += timedelta(days=7)
    return f"{q[:m.start()]}{at.month}월 {at.day}일{q[m.end():]}"


def year_ago(d):
    """한 해 전의 같은 요일(364일 전). 한쪽만 쉬는 날이면 한 해 전의 그 날짜나 앞뒤 주에서 쉬는 날까지 맞는 날. 2026년 12월 31일을 364일 전인 1월 1일과 견주어 20% 더 쓴다고 하던 것."""
    from .analyses import workdays
    works = lambda x: bool(workdays(pd.DatetimeIndex([x]))[0])  # noqa: E731
    near = [d - timedelta(days=364), _back(d, 1), *(d - timedelta(days=n) for n in (371, 357))]
    return next((x for x in near if works(x) == works(d) and x.year < d.year), near[1])


def _than_last_year(q, last, today):
    """「작년보다 많이 써?」처럼 언제를 견줄지 말하지 않았으면 최근 4주와 요일을 맞춘 한 해 전(364일)으로."""
    from .planner import GEN, SCAN, YEARLY, _periods
    month = re.search(r"(?:작년|지난해)\s*(1[0-2]|[1-9])월\s*(?:보다|대비|에?\s*비해서?|(?:과|와|이랑|랑|하고)\s*비교(?:해서|하면|해)?)", q)
    if month and int(month[1]) <= last.month and not SCAN.search(q.replace(month[0], " ")) and not re.search(rf"{GEN}|{YEARLY}|올해|금년|이번", q):  # 「작년 11월이랑 비교하면」의 이쪽은 올해 11월이다
        a = date(last.year, int(month[1]), 1)
        b = min((pd.Timestamp(a) + pd.offsets.MonthEnd(0)).date(), last)
        return f"{_span(a, b)} 비교 {_span(_back(a, 1), _back(b, 1))} {q.replace(month[0], ' ')}"
    priced = re.search(r"SMP|smp|가격|단가|비싸|비싼|비쌌|싼|쌌|싸", q)
    rest = re.sub(r"(?:작년|지난해)\s*(?:보다|대비|에?\s*비해서?|(?:과|와|이랑|랑|하고)?\s*비교(?:해서|하면|해)?)", " ", q)
    if rest == q or re.search(rf"{GEN}|{YEARLY}|날씨|기온|온도|[추더][위워운웠울]|춥|덥", q) or priced and re.search(r"올해|금년", q):
        return q
    if m := re.search(rf"(?<![\d가-힣])(?:(?:최근|지난|요즘)\s*)?(?:{N})(?:\s*(?:동안|간|사이))?(?:에는|에|은|는)?(?=\s)(?!\s*(?:전(?!기|력)|뒤|후|만에))", rest):  # 「최근 일주일 전기 작년보다 많이 썼어?」를 네 주로 답하던 것
        n = _length(m)
        if n <= 100 and not SCAN.search(rest.replace(m[0], " ")) and not re.search(r"올해|금년|예측|예상", rest):
            a = last - timedelta(days=n - 1)
            return f"{_span(a, last)} 비교 {_span(a - timedelta(days=364), last - timedelta(days=364))} {rest.replace(m[0], ' ')}"
    if len(SCAN.findall(rest)) == 1 and not re.search(r"올해|금년|20\d\d|봄|여름|가을|겨울|분기|반기|내일|추위|더위", rest):  # 「어제 작년보다」 「11월 도매가격 작년보다」
        try:
            (a, b), = _periods(rest, today, last)
        except ValueError:
            return q
        b = min(b, last)
        if a > b:
            return q
        near = re.search(r"어제|오늘|그제|그저께|주", SCAN.search(rest)[0])  # 며칠은 요일을 맞추고(364일), 날짜나 달은 한 해 전의 그 날짜
        then = (year_ago(a),) * 2 if near and a == b else (a - timedelta(days=364), b - timedelta(days=364)) if near else (_back(a, 1), _back(b, 1))
        return f"{_span(a, b)} 비교 {_span(*then)} {SCAN.sub(' ', rest)}"
    whole = re.search(r"올해|금년", rest)
    rest = re.sub(r"(?:올해|금년|요즘|요새|최근|지금)(?:에는|에|은|는|이|가)?", " ", rest)
    if SCAN.search(rest):
        return q
    if whole and last.year == today.year and last.timetuple().tm_yday > 28 and not re.search("|".join(HOLIDAY), rest):  # 「올해 작년보다」는 올해 1월 1일부터 지금까지를 지난해의 같은 날까지와 견준다
        first = date(today.year, 1, 1)
        return f"{_span(first, last)} 비교 {_span(_back(first, 1), _back(last, 1))} {rest}"
    if re.search("|".join(HOLIDAY), rest):  # 「크리스마스에 작년보다」 → 「작년 크리스마스보다」. _holidays가 올해와 견준다
        return re.sub(rf"({'|'.join(HOLIDAY)})(?:에는|에|은|는)?", lambda m: f"작년 {m[1]}보다 ", rest, count=1)
    a = last - timedelta(days=27)
    return f"{_span(a, last)} 비교 {_span(a - timedelta(days=364), last - timedelta(days=364))} {rest}"


def _than_before(q, today):
    """「지난주보다 내렸어?」처럼 견줄 때만 말했으면 이쪽은 오늘 · 이번 주 · 이번 달이다. 이번 주는 지난주의 같은 요일들과 견준다."""
    from .planner import GEN, SCAN, YEARLY
    q = re.sub(r"((?:이번|요번)\s*주|금주)(?:랑|이랑|와|하고)?\s*(지난|저번)\s*주(?=\S*\s[^?]*(?:비교|차이|중에))(?:랑|이랑|와|하고)?", r"\1 \2 주보다", q)  # 「이번 주랑 지난주 전기 비교」
    than = r"(어제|그제|그저께|(?:지난|저번)\s*주|지난달|전\s*달)\s*(?:보다|대비|에?\s*비해서?|(?:과|와|이랑|랑|하고)?\s*비교(?:해서|하면|해)?)"
    m = re.search(than, q)
    if not m or re.search(rf"{GEN}|{YEARLY}|예측|전망|예상|평소", q):
        return q
    rest = re.sub(r"(?:요즘|요새|최근|지금)(?:에는|에|은|는|이|가)?", " ", re.sub(than, " ", q))
    if "주" in m[1]:  # 이번 주는 아직 안 끝났으므로 지난주 전체가 아니라 같은 요일까지와 견준다
        rest = re.sub(r"(?:(?:이번|요번)\s*주|금주)(?!\s*(?:말|[월화수목금토일]요일))(?:에는|에|은|는|의|이|가)?", " ", rest)
    if SCAN.search(rest) or re.search("|".join(HOLIDAY), rest):
        return q
    if "주" in m[1]:
        a, b = today - timedelta(days=today.weekday()), today
        then = _span(a - timedelta(days=7), b - timedelta(days=7))
    elif "달" in m[1]:
        a, b = today.replace(day=1), today
        end = a - timedelta(days=1)
        then = _span(end.replace(day=1), end)
    else:
        a = b = today
        then = str(today - timedelta(days=1 if m[1] == "어제" else 2))
    return f"{_span(a, b)} 비교 {then} {rest}"


def _groups(q, x):
    """「무슨 요일」 「월별」처럼 갈래를 묻는데 때를 말하지 않았으면, 자료가 온전한(300일 이상) 가장 최근 해로."""
    from .analyses import asked_group
    from .planner import GEN, SCAN
    if not asked_group(q) or SCAN.search(q) or re.search(GEN, q) or not len(x):
        return q
    n = x.groupby(x.index.year).count()
    n = n[n >= 300 * 24]
    return f"{n.index[-1]}년 {q}" if len(n) else q


def plain(q, today, demand, smp):
    """q를 고쳐 쓴 것. demand · smp는 빈 값을 뺀 시간별 자료(언제 것이 있는지만 봄)."""
    q = spell(q)
    q = re.sub(r"재작년|그러께", f"{today.year - 2}년", q)
    x = smp if re.search(r"SMP|smp|가격|단가|비쌌|비싼|쌌|싼", q) else demand
    days = set(x.index.date) if len(x) else set()
    last = min(max(days, default=today), today)

    # 해를 붙여 말한 날: 「작년 오늘」, 「작년 이맘때」
    def last_year(m):
        n = 1 if m[1] != f"{today.year - 2}년" else 2
        if m[2] in ("오늘", "어제"):
            return str(_back(today - timedelta(days=m[2] == "어제"), n))
        if m[2].endswith("달"):  # 「지난달 도매가격이 작년 같은 달보다 비싸?」
            return m[1] if re.match(r"\s*(?:보다|대비|에?\s*비해|(?:과|와|이?랑|하고)?\s*비교)", q[m.end():]) else f"{today.year - n}년 {today.month}월"
        said = re.search(r"올해|금년|최근|요즘|요새|(?:지난|이번)\s*(?:주|달)|(?<!\d)\d+\s*월|올\s*(?:봄|여름|가을|겨울)", q)
        if n == 1 and said and re.match(r"\s*(?:에|의)?\s*(?:보다|대비|에?\s*비해|(?:과|와|이?랑|하고)?\s*비교)", q[m.end():]):  # 「이번 달 작년 이맘때보다」는 「이번 달 작년보다」와 같은 말이다. 아래의 _than_last_year가 같은 날수끼리 비교한다
            return m[1]
        a, b = last - timedelta(days=6), last
        then = _span(_back(a, n), _back(b, n))
        return f"{_span(a, b)} 비교 {then} " if re.search(r"보다|비교|대비|비해|차이", q) and not re.search(r"올해|최근|지난\s*주|이번", q) else then + " "
    q = re.sub(rf"(작년|지난해|{today.year - 2}년)\s*(?:의\s*)?(오늘|어제|이맘때|이맘쯤|이때쯤|(?:같은|이)\s*(?:때|시기|기간)|같은\s*달)", last_year, q)

    q = re.sub(r"(?<![\d가-힣])(?:1|일|한)\s*(?:년|해)\s*전\s*(?=(?:보다|대비|에?\s*비해))", "작년", q)  # 「1년 전보다 비싸?」
    q = _than_last_year(q, last, today)
    q = _than_before(q, today)
    q = _groups(q, x)

    # 지난여름 · 지난겨울: 다 지난 가장 최근의 그 철. 그때 자료가 없으면 한 해 앞
    def past(m):
        ends = {"봄": 6, "여름": 9, "가을": 12, "겨울": 3}
        y = today.year - (today.month < ends[m[1]])
        if m[1] == "겨울":  # 겨울은 시작한 해로 부른다
            return f"{y - 1}년 겨울"
        a, b = date(y, ends[m[1]] - 3, 1), date(y, ends[m[1]], 1)
        return f"{y - (not any(a <= d < b for d in days))}년 {m[1]}"
    q = re.sub(r"(?:지난|저번)\s*(봄|여름|가을|겨울)", past, q)

    # 올여름 · 올겨울. 1~2월에 말하는 올겨울은 지난 12월부터다
    if today.month <= 2:
        q = re.sub(r"(?:올|이번)\s*겨울", _span(date(today.year - 1, 12, 1), today), q)
    q = re.sub(r"(?:올|이번)\s*(?=봄|여름|가을|겨울)", "올해 ", q)

    # 해를 말하지 않은 「겨울에 전기 얼마나 써」. 아직 며칠 안 지난 올겨울이 아니라 다 지난 겨울로 본다
    if today.month in (12, 1, 2) and not re.search(r"올해|금년|작년|지난|저번|이번|요즘|요새|최근|현재|지금|20\d\d|해마다|매년|\d\s*월|오늘|어제|내일", q):
        q = re.sub(r"(?<![가-힣])겨울", f"{today.year - 1 - (today.month <= 2)}년 겨울", q)

    # 요일과 주말
    monday = today - timedelta(days=today.weekday())
    sat = monday - timedelta(days=2)
    q = re.sub(r"(?:지난|저번)\s*주말", _span(sat, sat + timedelta(days=1)), q)
    if today.weekday() >= 5:
        q = re.sub(r"이번\s*주말", _span(monday + timedelta(days=5), today), q)

    def weekday(m):
        d = monday - timedelta(days=7 if m[1] else 0) + timedelta(days=WD.index(m[3]))
        if m[2] and d > today:
            return "다음 주"  # 아직 오지 않은 날
        if not (m[1] or m[2]) and d >= today:
            d -= timedelta(days=7)
        return str(d)
    q = re.sub(rf"(?:((?:지난|저번)\s*주)|(이번\s*주)|지난|저번)\s*([{WD}])요일", weekday, q)

    # 「사흘 전」, 「최근 일주일」, 「지난 한 달」, 「5년 동안」
    def ago(m):
        n = _length(m)
        if m["u"] in ("년", "해"):
            return f"{today.year - n // 365}년"
        if m["u"] in ("개월", "달"):
            t = pd.Timestamp(today) - pd.DateOffset(months=n // 30)
            return f"{t.year}년 {t.month}월"
        d = today - timedelta(days=n)
        return _span(d - timedelta(days=d.weekday()), d - timedelta(days=d.weekday() - 6)) if m["u"] == "주" else str(d)
    q = re.sub(rf"(?:{N})\s*전(?=\s|에|의|은|이|과|하|보|$)", ago, q)

    def recent(m):
        n = _length(m)
        if m["u"] in ("년", "해") and n > 365:
            return f"{today.year - n // 365}년부터 {today.year}년까지 해마다 "
        return f"최근 {n}일 "
    q = re.sub(rf"(?:최근|지난|(?<![가-힣])요)\s*(?:{N})\s*(?:간|동안|치)?", recent, q)
    q = re.sub(rf"(?<![\d가-힣])(?:{N})\s*(?:간|동안|치)(?=\s|의|에|$)", recent, q)

    # 7월 초 · 중순 · 말
    def tenth(m):
        y = int(m[1]) if m[1] else (today.year - 1 if m[2] in ("작년", "지난해") else today.year)
        if not (m[1] or m[2]) and not any(date(y, int(m[3]), d) in days for d in (1, 15, 28)):
            y -= 1
        end = (pd.Timestamp(y, int(m[3]), 1) + pd.offsets.MonthEnd(0)).day
        a, b = {"초": (1, 10), "중": (11, 20), "말": (21, end)}[m[4][0]]
        return _span(date(y, int(m[3]), a), date(y, int(m[3]), b))
    q = re.sub(r"(?:(20\d\d)년\s*|(작년|지난해|올해|금년)\s*)?(?<!\d)(1[0-2]|[1-9])월\s*(초|중순|말)(?=\s|에|의|쯤|께|$)", tenth, q)

    q = _holidays(q, today, days)

    # 때를 말하지 않은 「역대 최고」, 「제일 비쌌던 날」은 자료 전체에서, 「화요일」은 가장 최근 화요일에서 찾는다
    from .planner import SCAN  # planner가 이 파일을 쓰므로 여기서 부른다
    if days and not SCAN.search(q):
        whole = _span(min(days), last)
        if re.search(r"역대|사상|통틀어|(?:지금|여태|이제)\s*까지|여태|(?:최고|최대|최저|최소)\s*기록", q) or (
                re.search(MOST, q) and re.search(r"(?:[썼쌌었았였]던|[가-힣]*쓴|높은|낮은)\s*(?:날|때|적)|[썼쌌었았였](?:어|나|지|을까|니)", q)
                and not re.search(r"예측|최근|요즘|요새", q)):
            q = f"{whole} " + re.sub(r"역대|사상|통틀어|(?:지금|여태|이제)\s*까지|여태", " ", q)
        elif not re.search(r"마다|평균|보통|별로|주말|평일", q):
            q = re.sub(rf"(?<![가-힣])([{WD}])요일", lambda m: str(monday + timedelta(days=WD.index(m[1]) - (7 if WD.index(m[1]) >= today.weekday() else 0))), q)
    if not SCAN.search(q) and re.search(r"점점|추세|갈수록|늘고|줄고|늘어나|줄어드|줄어들", q) and not re.search(r"최근|요즘|요새|예측|발전|원전|원자력|석탄|가스|수력|태양광|신재생", q):
        q = "해마다 " + q
    if not SCAN.search(q) and re.search(r"지금|현재", q) and "까지" not in q:
        q = "오늘 " + q
    if re.search(r"예측", q) and re.search(r"실제", q):
        q += " 오차"
    return " ".join(q.split())


# 계획기의 NOUN · VERB에 더해 알아듣는 말
MORE = (r"퍼센트|계절별|계절|비해서|비해|월별|이렇게|그렇게|이만큼|그만큼|편(?:이|인)?|갈수록|실제|흐름|역대|기록|폭염|한파|무더위|한여름|한겨울|점점|계속|아직|벌써|거의|혹시|대략|대충|잘|좀|딱|"
        r"(?:같아|같은|같|뭐로|뭘로|뭔|돌렸|돌리|돌려|돌아|떨어지|떨어진|떨어졌|커|작아|싸지|싸졌|비싸지|비싸졌|오를|내릴|줄어|늘어|추워|더워|추워지|더워지|괜찮|이랬|그랬|찍|넘|걸리|걸려|걸렸|걸릴|합치|합쳐|합하|더하면|들었|드는|들어)\w*")


def not_ours(q):
    """시각 · 날짜 · 요일 자체를 묻는 말(「지금 몇 시야?」)이면 True."""
    return bool(re.fullmatch(r"(?:오늘|지금|내일|어제|이번\s*달|은|이|는|\s)*(?:무슨\s*요일|며칠|몇\s*(?:시|월|년|일)|[월화수목금토일]요일(?:이|은)?\s*언제)\s*(?:이야|야|예요|이에요|인가요|이지|지|입니까)?\s*[?.!]*\s*", q))
