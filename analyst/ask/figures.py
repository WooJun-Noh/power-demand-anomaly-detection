"""실업률 · 월급 · 물가 · 혼자 사는 집 · 미분양 · 사교육비 · 용도별 전기처럼 나라 전체를 보여 주는 공식 통계를 묻는 질문에 답한다.

숫자는 facts/figures.py가 KOSIS 지표에서 받아 낸 ask/figures.json에서만 가져온다. 맞는 질문이 아니면 None을 돌려준다.
지역은 시도까지이고, 앞날과 까닭은 말하지 않는다. 새 지표는 facts/figures.py의 WANT에 한 줄, 여기 TOPICS와 ABOUT에 한 줄을 더하면 답이 나온다.
"""

import re

from .births import LOW, TOP, WHERE, i, sides
from .money import _bar, _no, _table
from .town import eun

SHEET = "ask/figures.json"
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
CREDIT = "KOSIS 국가통계포털 지표 · "
ASKS = ["요즘 실업률 얼마야?", "물가 작년보다 얼마나 올랐어?", "월급 평균 얼마야?", "1인 가구가 가장 많은 시도는?"]

YOUNG = r"청년|젊은|20대|청춘|취준생\S*\s*실업"
TOPICS = [  # (알아듣는 말, 지표). 위에서부터 먼저 맞는 것
    (rf"(?:{YOUNG})\S*\s*(?:층\s*)?실업|실업\S*\s*(?:{YOUNG})", "청년 실업률"), (rf"(?:{YOUNG})\S*\s*(?:층\s*)?(?:고용률|고용율)", "청년 고용률"), (r"(?:노인|어르신|고령자?|60(?:세|대)\s*(?:이상)?)\S*\s*(?:고용률|고용율)", "노인 고용률"),
    (r"실업자|백수(?=[\s가는은이도]|$)|일자리\s*(?:가\s*)?없는\s*사람|일자리\s*못\s*구한\s*사람", "실업자"), (r"실업[률율]|실업(?=\s|$|[이은는도]\s)", "실업률"), (r"고용[률율]", "고용률"), (r"자영업자?", "자영업자"), (r"취업자", "취업자"),
    (r"비정규직", "비정규직 월급"), (r"정규직", "정규직 월급"), (r"(?<!최저\s)(?<!최저)(?:월급|임금|급여|봉급|연봉)", "월급"),
    (r"(?:장바구니|생활|체감|밥상)\s*물가", "생활물가"), (r"물가|인플레이션", "소비자물가"),
    (r"생활비|(?:가구|가계|한\s*집|집집마다|가족)\S*\s*(?:한\s*달\S*\s*|월\s*|월평균\s*|평균\s*)*(?:소비|지출|쓰는\s*돈)|소비\s*지출", "가구 소비"),
    (r"(?:가구|가계|한\s*집|집집마다|가정)\S*\s*(?:한\s*달\S*\s*|월\s*|월평균\s*|평균\s*)*(?:소득|수입|버는\s*돈|벌이)|평균\s*소득|소득\s*(?:평균|수준)|소득(?=\s*(?:얼마|늘|줄|올))", "가구 소득"),
    (r"가계\s*(?:대출|빚|부채)|(?:나라|우리나라)\S*\s*(?:사람들?|국민)\S*\s*(?:빚|대출)", "가계대출"), (r"(?:가구|한\s*집|집집마다|가정|평균)\S*\s*(?:평균\s*)?(?:빚|부채)|빚\s*평균|빚\s*(?:있는|진|이\s*있는)\s*(?:집|가구|가정)|(?:집|가정)마다\s*빚", "가구 빚"), (r"(?:가구|한\s*집|가정|평균|순)\s*(?:평균\s*)?(?:자산|재산)|(?:자산|재산)\s*평균", "가구 자산"),
    (r"지역\s*내?\s*총생산|GRDP|1인당\s*(?:GDP|총생산|국내\s*총생산)|(?:잘|못)\s*사는\s*(?:시도|도시|지역|동네|곳|데)|부자\s*(?:도시|동네|지역|시도)", "1인당 지역내총생산"), (r"성장률|GDP|경제\s*성장", "경제성장률"), (r"소비자?\s*심리|체감\s*경기", "소비자심리지수"),
    (r"무역\s*(?:수지|흑자|적자)|수출", "수출"), (r"수입액|수입(?=\s*(?:얼마나?\s*(?:해|하)|규모|금액))", "수입"),
    (r"(?:1인|일인|나\s*홀로|한\s*명)\s*(?:가구|세대)|혼자\s*(?:서\s*)?사는(?:\s*(?:사람|집|가구|인구|비율|이들|세대|노인))?|독신\s*(?:가구|비율|자)", "1인가구 비율"),
    (r"미분양", "미분양"), (r"주택\s*보급률|집이\s*(?:모자라|부족|남아)", "주택보급률"), (r"주거\s*면적|1인당\s*(?:주거|집\s*넓이|집\s*크기)|한\s*사람\S*\s*집\s*(?:넓이|크기)", "1인당 주거면적"),
    (r"(?:초등학생|초등|초딩)\S*\s*(?:사교육|학원비|과외)", "초등학생 사교육비"), (r"중학생\S*\s*(?:사교육|학원비|과외)", "중학생 사교육비"), (r"(?:고등학생|고딩|고3)\S*\s*(?:사교육|학원비|과외)", "고등학생 사교육비"), (r"사교육\S*\s*(?:받는|참여|하는\s*(?:애|아이|학생))|학원\s*(?:다니는|안\s*다니는)\s*(?:애|아이|학생)", "사교육 참여율"), (r"사교육|학원비|과외비", "사교육비"),
    *((rf"{w}\s*(?:이|은|는|들이|들은)?\s*(?:(?:우리나라에|전국에|지금|모두|다|총)\s*)*(?:수(?=[\s가는은이도]|$)|몇\s*명|얼마나\s*(?:돼|되|있|줄|늘)|(?:점점\s*|많이\s*|계속\s*)*(?:줄|늘))", k) for w, k in (("유치원생", "유치원생"), ("초등학생", "초등학생"), ("중학생", "중학생"), ("고등학생", "고등학생"))),
    (r"초등학교\s*(?:가|는)?\s*(?:(?:우리나라에|전국에|모두|총)\s*)*(?:수(?=[\s가는은이도]|$)|몇|줄|늘|(?:가장|제일)\s*(?:많|적))", "초등학교"),
    (r"남자\S*\s*(?:흡연|담배)|(?:흡연|담배)[^?]*남자", "남자 흡연율"), (r"여자\S*\s*(?:흡연|담배)|(?:흡연|담배)[^?]*여자", "여자 흡연율"), (r"흡연[율률자]|담배\s*(?:를\s*)?(?:피|피우|끊)\S*", "흡연율"), (r"음주[율률]|술\s*(?:을\s*)?(?:마시|먹)는\s*(?:사람|비율)", "음주율"),
    (r"비만", "비만율"), (r"고혈압", "고혈압"), (r"당뇨", "당뇨병"), (r"암\s*(?:환자|발생|진단|걸리는|걸린)", "암 환자"),
    (r"교통\s*사고\S*\s*(?:사망|죽|숨)|교통\s*사고로", "교통사고 사망자"), (r"교통\s*사고", "교통사고"),
    (r"외국인(?=\s*(?:은|이|도|들이|들은)?\s*(?:(?:주민|인구|수|몇|얼마나|많이|많은|제일|가장|사는|살|비율|비중|늘|줄|거주)))", "외국인"), (r"(?:기초|생계)\S*\s*수급|수급자", "기초생활수급자"), (r"(?:자동차|승용차|자가용)\s*(?:가|는|은)?\s*(?:(?:등록|우리나라에|전국에|모두|총)\s*)*(?:등록|대수|몇\s*대|수(?=[\s가는은이도]|$)|늘|줄)", "자동차"),
    (r"쌀\s*(?:을\s*|은\s*)?(?:소비|(?:얼마나|많이|덜|안|적게)\s*(?:먹|소비))|밥\s*(?:을\s*)?(?:얼마나|덜|안|적게)\s*먹", "쌀 소비량"),
    (r"(?:1인당|한\s*(?:사람|명)\S*)\s*(?:(?:1년|한\s*해|일년)\S*\s*)?(?:전기|전력)", "1인당 전력소비"),
    (r"(?:산업용|공업용)\s*(?:전기|전력)|(?:공장|산업)(?:에서|들이|이|은)\s*(?:쓰는\s*)?(?:전기|전력)", "산업용 전력"), (r"(?:주택용|가정용)\s*(?:전기|전력)|(?:가정|집)(?:에서|들이)\s*(?:쓰는\s*)?(?:전기|전력)", "주택용 전력"), (r"(?:상업용|일반용)\s*(?:전기|전력)|가게(?:에서|들이)\s*(?:쓰는\s*)?(?:전기|전력)", "상업용 전력"),
    (r"농사용\s*(?:전기|전력)|농사(?:에|짓는\s*데)\s*(?:쓰는\s*)?(?:전기|전력)", "농사용 전력"), (r"교육용\s*(?:전기|전력)|학교(?:에서|들이)\s*(?:쓰는\s*)?(?:전기|전력)", "교육용 전력"), (r"심야\s*(?:전기|전력)", "심야 전력"), (r"가로등\s*(?:전기|전력)|가로등(?:에|이)\s*쓰는\s*전[기력]", "가로등 전력"),
    (r"(?:용도|쓰임새|쓰는\s*곳)\s*(?:별|마다)\S*\s*(?:전기|전력)|(?:전기|전력)\S*\s*(?:용도|쓰임새)|(?:전기|전력)\S*\s*(?:(?:제일|가장|많이)\s*)*(?:어디에|어디서|누가)\s*(?:(?:제일|가장|많이)\s*)*(?:써|쓰)|누가\s*(?:전기|전력)|전력\s*판매량", "전력판매"),
]
# 지표: (갈래, 부르는 말, 높고 낮은 값이면 True, 많고 적은 수이면 False, 덧붙일 말)
WORK, HOME, PEOPLE, SAFE, POWER = "일과 물가", "집", "사람", "건강과 안전", "전기"
NOISY = "시도의 값은 물어본 집이 적어 달마다 들쭉날쭉합니다."
ABOUT = {
    "실업률": (WORK, "실업률", True, "실업률은 일하고 있거나 일자리를 찾는 사람 가운데 일자리가 없는 사람의 비율입니다. 찾는 것을 그만둔 사람은 들어가지 않습니다."),
    "청년 실업률": (WORK, "청년(15~29세) 실업률", True, "일하고 있거나 일자리를 찾는 청년 가운데 일자리가 없는 사람의 비율입니다. 시험을 준비하거나 쉬는 사람은 들어가지 않습니다."),
    "고용률": (WORK, "고용률", True, "고용률은 15세가 넘은 사람 가운데 일하는 사람의 비율입니다."), "청년 고용률": (WORK, "청년(15~29세) 고용률", True, "학생도 모두 넣은 청년 가운데 일하는 사람의 비율입니다."), "노인 고용률": (WORK, "60세 이상 고용률", True, ""),
    "취업자": (WORK, "취업자", False, ""), "실업자": (WORK, "실업자", False, "일자리를 찾고 있지만 없는 사람만 셉니다. 찾는 것을 그만둔 사람은 들어가지 않습니다."), "자영업자": (WORK, "자영업자", False, ""),
    "월급": (WORK, "월급 평균", True, "회사에 다니는 사람의 평균입니다. 많이 받는 사람이 평균을 끌어올리므로, 한가운데 있는 사람의 월급은 이보다 적은 것이 보통입니다."),
    "정규직 월급": (WORK, "정규직 월급 평균", True, "정규직과 비정규직은 하는 일과 일하는 시간이 달라, 이 차이가 모두 대우의 차이는 아닙니다."), "비정규직 월급": (WORK, "비정규직 월급 평균", True, "비정규직에는 짧은 시간만 일하는 사람도 들어 있어, 정규직과의 차이가 모두 대우의 차이는 아닙니다."),
    "소비자물가": (WORK, "소비자물가", True, ""), "생활물가": (WORK, "생활물가", True, "생활물가는 자주 사는 것들만 모은 물가입니다."),
    "가구 소득": (WORK, "한 가구의 한 달 소득", True, "혼자 사는 집까지 모두 넣은 평균입니다."), "가구 소비": (WORK, "한 가구가 한 달에 쓰는 돈", True, "혼자 사는 집까지 모두 넣은 평균이고, 세금과 이자, 보험료는 들어가지 않습니다."),
    "가구 자산": (WORK, "한 가구의 자산", True, "집과 땅, 예금을 모두 더한 값의 평균입니다. 많이 가진 집이 평균을 끌어올립니다."), "가구 빚": (WORK, "한 가구의 빚", True, "돌려줘야 할 전세금과 보증금도 들어 있고, 빚이 없는 집까지 넣은 평균입니다."), "가계대출": (WORK, "은행과 저축은행 등의 가계대출", False, "보험사와 카드사의 대출은 들어 있지 않습니다."),
    "1인당 지역내총생산": (WORK, "1인당 지역내총생산", True, "그 지역에서 한 해 동안 만들어 낸 것을 사는 사람 수로 나눈 값입니다. 큰 공장이 있는 곳이 높게 나오고, 주민이 버는 돈과는 다릅니다."), "경제성장률": (WORK, "경제성장률", True, "물가가 오른 만큼을 뺀 성장률입니다."),
    "소비자심리지수": (WORK, "소비자심리지수", True, "100보다 높으면 살림살이와 경기를 평소보다 좋게 보는 사람이 많다는 뜻입니다."), "수출": (WORK, "수출", False, ""), "수입": (WORK, "수입", False, ""),
    "1인가구 비율": (PEOPLE, "혼자 사는 집의 비율", True, ""), "1인가구": (PEOPLE, "혼자 사는 집", False, ""), "외국인": (PEOPLE, "우리나라에 사는 외국인", False, ""), "기초생활수급자": (PEOPLE, "기초생활수급자", False, ""),
    "유치원생": (PEOPLE, "유치원생", False, "어린이집에 다니는 아이는 들어 있지 않습니다."), "초등학생": (PEOPLE, "초등학생", False, ""), "중학생": (PEOPLE, "중학생", False, ""), "고등학생": (PEOPLE, "고등학생", False, ""), "초등학교": (PEOPLE, "초등학교", False, ""),
    "미분양": (HOME, "미분양 주택", False, "지었거나 짓고 있는데 아직 팔리지 않은 집입니다."), "주택보급률": (HOME, "주택보급률", True, "집의 수를 가구 수로 나눈 값입니다. 100%를 넘어도 한 집이 여러 채를 가질 수 있어, 모두가 제집에 산다는 뜻은 아닙니다."), "1인당 주거면적": (HOME, "한 사람이 사는 집의 넓이", True, ""),
    "사교육비": (WORK, "학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "초등학생 사교육비": (WORK, "초등학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "중학생 사교육비": (WORK, "중학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."),
    "고등학생 사교육비": (WORK, "고등학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "사교육 참여율": (WORK, "사교육을 받는 학생의 비율", True, ""),
    "흡연율": (SAFE, "흡연율", True, "19세가 넘은 어른 가운데 지금 담배를 피우는 사람의 비율입니다."), "남자 흡연율": (SAFE, "남자 흡연율", True, "19세가 넘은 어른만 셌습니다."), "여자 흡연율": (SAFE, "여자 흡연율", True, "19세가 넘은 어른만 셌습니다."), "음주율": (SAFE, "한 달에 한 번 이상 술을 마시는 사람의 비율", True, ""),
    "비만율": (SAFE, "비만인 사람의 비율", True, "19세가 넘은 어른만 셌습니다."), "고혈압": (SAFE, "고혈압이 있는 사람의 비율", True, "30세가 넘은 사람만 셌습니다."), "당뇨병": (SAFE, "당뇨병이 있는 사람의 비율", True, "30세가 넘은 사람만 셌습니다."), "암 환자": (SAFE, "새로 암 진단을 받은 사람", False, "국가암등록통계의 값입니다. 앞서 진단받고 치료하고 있는 사람은 들어 있지 않습니다."),
    "교통사고 사망자": (SAFE, "교통사고 사망자", False, ""), "교통사고": (SAFE, "교통사고", False, "경찰에 신고된 사고만 셌습니다."),
    "자동차": (WORK, "등록된 자동차", False, ""), "쌀 소비량": (WORK, "한 사람이 한 해에 먹는 쌀", False, "집에서 먹는 쌀이고, 떡이나 술을 만드는 데 쓴 쌀은 들어 있지 않습니다."),
    "1인당 전력소비": (POWER, "한 사람이 한 해에 쓰는 전기", False, "공장과 가게가 쓴 것까지 모두 더해 사람 수로 나눈 값이라, 집에서 쓰는 전기보다 훨씬 많습니다."), "전력판매": (POWER, "팔린 전기", False, ""),
    **{f"{k} 전력": (POWER, f"{k} 전기", False, "") for k in ("산업용", "주택용", "상업용", "교육용", "농사용", "심야", "가로등")},
}
FAMILY = [("월급", {"정규직": "정규직 월급", "비정규직": "비정규직 월급"}), ("사교육비", {"초등학생": "초등학생 사교육비", "중학생": "중학생 사교육비", "고등학생": "고등학생 사교육비"}), ("흡연율", {"남자": "남자 흡연율", "여자": "여자 흡연율"}),
          ("실업률", {"청년(15~29세)": "청년 실업률"}), ("고용률", {"청년(15~29세)": "청년 고용률", "60세 이상": "노인 고용률"}), ("전력판매", {k: f"{k} 전력" for k in ("산업용", "상업용", "주택용", "농사용", "교육용", "심야", "가로등")})]
SUM, END = ("수출", "수입"), ("미분양", "가계대출")  # 한 해를 물으면 달마다의 값을 더하는 것, 그해 마지막 값을 쓰는 것. 나머지는 평균
PRICE = ("소비자물가", "생활물가")
STOCK = ("가구 소득", "가구 소비", "가구 자산", "가구 빚", "사교육비", "초등학생 사교육비", "중학생 사교육비", "고등학생 사교육비", "1인당 지역내총생산")  # 오르내린다고 하지 않고 늘고 준다고 하는 것
REBASED = "물가지수는 2026년 12월에 2025년을 기준으로 다시 계산되어, 그 전 뉴스에 나온 상승률과 0.1%p쯤 다를 수 있습니다."
OTHER = (r"집값|아파트|전세(?!금)|월세|매매|오피스텔|빌라|코스피|코스닥|주가|주식|주주|배당|날씨|기온|추[워운울]|더[워운울]|요금|도매|SMP|smp|발전소|원전|환율|기름|휘발유|경유|축제|병원|카페|가게\s*(?:수|몇)|음주\s*운전|대학|전기차|수소차|범죄|살인|"
         r"(?<!\d\s)비트코인|금값|코인|세계|미국|일본|중국|OECD|유럽|북한|해외|수능|투자|매수|매도|로또|보험료|지원금|장려금|혜택|신청|방법|조건|받을\s*수|계산|세금|퇴직금|추천|인구|20대|30대|출산|출생|혼인|지금\s*(?:붐|사람)")
FIRMS = r"삼성|하이닉스|SK|현대|LG|네이버|카카오|공무원|의사|간호사|교사|경찰|소방|군인|변호사|개발자|대기업|중소기업|공기업|신입|초봉|직업|직종|업종|나이|연령|[2-6]0대|회사(?:마다|별)|한전|공단"


def when(t, kind):
    return f"{t[:4]}년" + (f" {int(t[4:])}{'분기' if kind == '분기' else '월'}" if len(t) > 4 else "")


def say(key, v, unit):
    """읽기 쉬운 크기로. 만원은 천 원까지, 큰 수는 만 단위까지."""
    if unit == "만원":
        n = round(v) if v >= 1000 or "가구" in key else round(v, 1)
        eok, man, rest = int(n // 10000), int(n % 10000), round((n - int(n)) * 10)
        return " ".join(x for x in (f"{eok}억" if eok else "", f"{man:,}만" if man else "", f"{rest},000" if rest else "") if x) + ("" if rest else " ") + "원"
    if unit == "억원":
        return f"{v / 1e4:,.1f}조 원"
    if unit == "억달러":
        return f"{v:,.0f}억 달러"
    if unit in ("%", "㎡", "kg", "지수"):
        return f"{v:.1f}{'' if unit == '지수' else unit}"
    if 1e5 <= v < 1e6 and v % 1000 == 0 and unit == "명":
        return f"{int(v // 10000)}만" + (f" {int(v % 10000):,}" if v % 10000 else " ") + unit
    if v >= 1e6 and unit != "GWh":
        return f"{v / 1e4:,.0f}만 {unit}"
    return f"{v:,.0f}{unit}"


def ro(w):
    """「로」 「으로」. 단위까지 붙은 값 뒤에."""
    c = ord(w[-1]) - 0xAC00
    return w + ("으로" if 0 <= c < 11172 and c % 28 not in (0, 8) else "로")


def move(key, a, b, unit, high):
    """b에서 a로."""
    up, word = a > b, ("올랐습니다", "내렸습니다") if high and unit != "㎡" and key not in STOCK else ("늘었습니다", "줄었습니다")
    if unit == "%":
        gap = f"{abs(round(a, 1) - round(b, 1)):.1f}"
        return "" if gap == "0.0" else f"{gap}%p {word[0] if up else word[1]}"
    if unit == "지수" and key not in PRICE:
        gap = f"{abs(round(a, 1) - round(b, 1)):.1f}"
        return "" if gap == "0.0" else f"{gap} {word[0] if up else word[1]}"
    pct = f"{abs(a / b - 1) * 100:.1f}"
    return "" if pct == "0.0" else f"{pct}% {word[0] if up else word[1]}"


def back(t, n):
    return f"{int(t[:4]) - n}{t[4:]}"


def same_month(s):
    """월급은 2017년까지 봄과 여름에 두 번 조사했다. 해마다의 간격이 같도록 마지막 조사와 같은 달만 남긴다."""
    return {t: v for t, v in s.items() if t[4:] == max(s)[4:]}


def in_year(key, s, y):
    """그해의 값과, 어떻게 낸 값인지. 달이 다 차지 않은 해는 None."""
    got = [s[t] for t in sorted(s) if t[:4] == y]
    if not got:
        return None, ""
    if len(got) == 1:
        return got[0], ""
    full = 4 if max(int(t[4:]) for t in s if len(t) > 4) <= 4 else 12
    if len(got) < full:
        return None, ""
    if key in SUM:
        return sum(got), ""
    if key in END:
        return got[-1], "그해 마지막 달의 값입니다. "
    return sum(got) / len(got), "달마다의 값을 평균한 것입니다. " if full == 12 else "네 분기의 값을 평균한 것입니다. "


def chart(title, unit, series):
    xs = sorted(set().union(*(s for _, s in series)))
    x = [f"{t}-01-01" if len(t) == 4 else f"{t[:4]}-{int(t[4:]) * 3 - 2 if unit == '분기' else int(t[4:]):02d}-01" for t in xs]
    return x, xs


def draw(title, d, series):
    """series: [(이름, {때: 값})]. d는 단위와 때를 읽을 지표."""
    unit = d["단위"]
    x, xs = chart(title, d["때"], series)
    return {"꼴": "선", "제목": title, "단위": {"만원": "만 원", "억원": "조 원", "억달러": "억 달러", "지수": ""}.get(unit, unit), "x": x,
            "값": [{"이름": n, "y": [None if s.get(t) is None else round(s[t] / 1e4, 1) if unit == "억원" else s[t] for t in xs]} for n, s in series]}


def out(key, text, read, lines=(), charts=(), asks=None):
    kin = [k for g, k in (("일과 물가", ASKS), ("집", ["미분양이 가장 많은 시도는?", "서울 주택보급률은?"]), ("사람", ["1인 가구가 가장 많은 시도는?", "외국인이 가장 많은 시도는?"]),
                          ("건강과 안전", ["흡연율 얼마야?", "교통사고 사망자가 줄었어?"]), ("전기", ["전기를 어디에 가장 많이 써?", "한 사람이 1년에 전기 얼마나 써?"])) if g == ABOUT[key][0]][0]
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}{ABOUT[key][0]}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or kin)}


def was(w):
    """「…였습니다」 「…이었습니다」. 값 뒤에."""
    c = ord(w[-1]) - 0xAC00
    return w + ("이었습니다" if (0 <= c < 11172 and c % 28) or w[-1] in "013678" else "였습니다")


def gap(d, key, q, front):
    """「정규직이랑 비정규직 월급 차이」처럼 딸린 지표 둘을 나란히 물었을 때."""
    base, kids = next(((b, k) for b, k in FAMILY[:3] if key == b or key in k.values()), (None, {}))
    said = [n for n in kids if re.search(rf"(?<!비){n[:2]}" if n == "정규직" else n[:-1] if n.endswith("자") and len(n) == 2 else n, q) and kids[n] in d]
    if len(said) < 2 and not (said and re.search(r"차이|비교|격차", q)) and not (kids and key == base and re.search(r"차이|비교|격차", q)):
        return None
    said = said if len(said) > 1 else [n for n in kids if kids[n] in d]
    if len(said) < 2:
        return None
    unit, kind, t = d[base]["단위"], d[base]["때"], max(d[base]["전국"])
    v = sorted(((n, d[kids[n]]["전국"][t]) for n in said), key=lambda r: -r[1])
    diff = f"{v[0][1] - v[-1][1]:.1f}%p" if unit == "%" else say(key, v[0][1] - v[-1][1], unit)
    name = ABOUT[base][1]
    text = f"{when(t, kind)} {eun(name)} {i(v[0][0])} {v[-1][0]}보다 {diff} {'높' if unit == '%' else '많'}습니다. {', '.join(f'{n} {say(key, x, unit)}' for n, x in v)}입니다. "
    p = back(t, 10)
    if all(p in d[kids[n]]["전국"] for n in said):
        a, b = d[kids[v[0][0]]]["전국"][p], d[kids[v[-1][0]]]["전국"][p]
        text += f"10년 전({when(p, kind)})의 차이는 {f'{a - b:.1f}%p' if unit == '%' else say(key, a - b, unit)}".rstrip() + "였습니다. ".replace("였", "이었" if unit != "%" else "였")
    note = ABOUT["비정규직 월급"][3] if base == "월급" else ABOUT[base][3]
    lines = _table(["때", *said], [(when(k, kind), *(say(key, d[kids[n]]["전국"][k], unit) if k in d[kids[n]]["전국"] else "-" for n in said)) for k in sorted(d[base]["전국"], reverse=True)])
    return out(key, front + text + note, f"{name}, {'과 '.join(said) if len(said) == 2 else ', '.join(said)} 비교".replace("자과", "자와"), lines, [draw(name, d[base], [(n, d[kids[n]]["전국"]) for n in said])])


def parts(d, key, t=None):
    """딸린 지표들을 한 문장으로. 「정규직은 405만 2,000원, 비정규직은 211만 2,000원입니다.」"""
    base, kids = next(((b, k) for b, k in FAMILY if key == b or key in k.values()), (None, {}))
    got = {n: k for n, k in kids.items() if k in d and k != key}
    if not got:
        return ""
    last = t or max(d[key]["전국"])
    said = [f"{eun(n) if not n.endswith(')') else n + '은'} {say(k, d[k]['전국'][last], d[k]['단위'])}" for n, k in got.items() if last in d[k]["전국"]]
    return f"{', '.join(said)}입니다. " if said else ""


def uses(d, key, year, front):
    """전기를 어디에 쓰는지. 비중으로 줄 세운다."""
    kids = {n: k for n, k in FAMILY[-1][1].items() if k in d}
    y = year if year and year in d["전력판매"]["전국"] else max(d["전력판매"]["전국"])
    whole = d["전력판매"]["전국"][y]
    v = sorted(((n, d[k]["전국"][y]) for n, k in kids.items() if y in d[k]["전국"]), key=lambda r: -r[1])
    share = lambda x: f"{x / whole * 100:.1f}%"  # noqa: E731
    name = key.split()[0]
    if key != "전력판매":
        s, mine = d[key]["전국"], dict(v)[name]
        rank = [n for n, _ in v].index(name)
        text = f"{y}년에 쓴 {name} 전기는 {mine:,.0f}GWh로 전체의 {share(mine)}입니다. "
        if (p := back(y, 1)) in s:
            m = move(key, mine, s[p], "GWh", False)
            text += f"{p}년보다 {m}. " if m else f"{p}년과 거의 같습니다. "
        if (p := back(y, 10)) in s:
            text += f"10년 전({p}년)보다는 {move(key, mine, s[p], 'GWh', False) or '거의 그대로입니다'}. "
        text += f"가장 많이 쓴 것은 {v[0][0]}({share(v[0][1])})입니다. " if rank else f"그다음은 {', '.join(f'{n}({share(x)})' for n, x in v[1:3])}입니다. "
        line = draw(f"해마다 쓴 {name} 전기", d[key], [(name, s)])
    else:
        text = f"{y}년에 전기를 가장 많이 쓴 곳은 {v[0][0]}으로 전체의 {share(v[0][1])}입니다. 그다음은 {', '.join(f'{n}({share(x)})' for n, x in v[1:4])}입니다. "
        text += f"공장이 산업용, 가게와 사무실이 상업용(일반용), 집이 주택용입니다. 한 해 동안 팔린 전기는 모두 {whole / 1000:,.0f}TWh입니다. "
        line = draw("해마다 쓴 전기", d["전력판매"], [(n, d[kids[n]]["전국"]) for n, _ in v[:3]])
    text += "한국전력이 판 전기만 셌고, 공장이 스스로 만들어 쓴 전기는 들어 있지 않습니다. "
    return out(key, front + text, f"{y}년 용도별로 팔린 전기", _table(["쓰는 곳", "전기", "비중"], [(n, f"{x:,.0f}GWh", share(x)) for n, x in v]), [_bar(f"{y}년 용도별로 팔린 전기", "GWh", v), line])


def yearly(s, y):
    """그해 열두 달의 평균이 앞 해보다 몇 % 올랐는지. 두 해가 다 차지 않았으면 None."""
    a, b = ([v for t, v in s.items() if t[:4] == k] for k in (y, str(int(y) - 1)))
    return (sum(a) / sum(b) - 1) * 100 if len(a) == len(b) == 12 else None


def prices(d, key, year, n, q, front, month=None):
    """물가는 지수의 크기가 아니라 얼마나 올랐는지로 말한다."""
    s = d[key]["전국"]
    name, note = ABOUT[key][1], ABOUT[key][3]
    rise = {t: round((v / s[back(t, 1)] - 1) * 100, 1) for t, v in s.items() if back(t, 1) in s}
    at = max((t for t in s if int(t[4:]) == month and (not year or t[:4] == year)), default=None) if month else max(s)
    if at not in rise:
        return _no(f"그달의 {eun(name)} 자료에 없습니다. {when(min(rise), '월')}부터 {when(max(s), '월')}까지 답할 수 있습니다.") | {"예시": ["물가 작년보다 얼마나 올랐어?"]}
    if month:
        year = None
    if year:
        a, b = in_year(key, s, year)[0], in_year(key, s, back(year, 1))[0]
        if a is None and year == max(s)[:4]:
            year = None
        elif a is None or b is None:
            return _no(f"{eun(name)} {int(min(s)[:4]) + 1}년부터 답할 수 있습니다.") | {"예시": ["물가 작년보다 얼마나 올랐어?"]}
        else:
            text = f"{year}년 {eun(name)} 한 해 전보다 {move(key, a, b, '지수', True) or '거의 오르지 않았습니다'}. "
            last = max(s)
            if last[:4] != year:
                text += f"그 뒤로 {when(last, '월')}까지는 {move(key, s[last], a, '지수', True) or '거의 그대로입니다'}. "
    if not year:
        t = at
        text = f"{when(t, '월')} {eun(name)} 1년 전보다 {move(key, s[t], s[back(t, 1)], '지수', True) or '거의 오르지 않았습니다'}. "
        far = [k for k in dict.fromkeys([n] if n else [5, 10]) if k != 1 and back(t, k) in s]
        text += "".join(f"{k}년 전보다는 {move(key, s[t], s[back(t, k)], '지수', True)}. " for k in far)
        if n and not far and n != 1:
            text += f"{int(min(s)[:4]) + 1}년보다 앞은 비교하지 못합니다. "
        if key == "소비자물가" and "생활물가" in d and t in d["생활물가"]["전국"]:
            x = d["생활물가"]["전국"]
            text += f"자주 사는 것만 모은 생활물가는 1년 전보다 {move('생활물가', x[t], x[back(t, 1)], '지수', True) or '거의 그대로입니다'}. "
        top = max(rise, key=rise.get)
        whole = {y: v for y in sorted({t[:4] for t in s}) if y != min(s)[:4] and (v := yearly(s, y)) is not None}
        peak = f"{min(rise)[:4]}년부터 보면 가장 가파르게 오른 때는 {when(top, '월')}로, 한 해 사이 {rise[top]:.1f}% 올랐습니다. "
        if whole and re.search(r"(?:어느|무슨|[은른던])\s*해(?=[가는은\s?.!]|$)|몇\s*년도?에?", q) and re.search(r"가장|제일|역대", q):
            low = bool(re.search(r"(?:적게|덜|안|조금)\s*(?:오|올)|낮", q))
            rank = sorted(whole, key=whole.get, reverse=not low)
            text = (f"한 해 전체로 {name}가 가장 {'적게' if low else '많이'} 오른 해는 {rank[0]}년({whole[rank[0]]:+.1f}%)입니다. 그다음은 {', '.join(f'{y}년({whole[y]:+.1f}%)' for y in rank[1:3])}입니다. "
                    f"{min(whole)}년부터 {max(whole)}년까지 열두 달의 평균끼리 비교했습니다. ") + peak + text
        else:
            text = peak + text if re.search(r"언제|(?:어느|무슨)\s*해|역대", q) else text + peak
    g = draw(f"{name}, 한 해 전보다 오른 만큼", d[key] | {"단위": "%"}, [(name, rise)])
    r = out(key, front + text + note + " 물가는 살림에 많이 쓰는 물건과 서비스의 값을 모아 평균한 것입니다. ", f"{name}가 얼마나 올랐는지", _table(["달", "한 해 전보다"], [(when(t, "월"), f"{rise[t]:+.1f}%") for t in sorted(rise, reverse=True)[:36]]), [g])
    return r | {"메모": [REBASED, *r["메모"]]}


def basic(d, key, side, year, month, n, q, front):
    x, (_, name, high, note) = d[key], ABOUT[key]
    unit, kind = x["단위"], x["때"]
    s = x["전국"] if side == "전국" else x["시도"][side]
    where = "" if side == "전국" else f"{side}의 "
    if side != "전국" and key == "외국인":
        name, where = "사는 외국인", f"{side}에 "
    full, last = f"{where}{name}", max(s)
    v_ = lambda v: say(key, v, unit)  # noqa: E731
    than = lambda w: f"{w}보다"  # noqa: E731
    how, t = "", last
    if month:
        have = [k for k in s if len(k) == 6 and int(k[4:]) == month and (not year or k[:4] == year)]
        if kind == "월" and have:
            t = max(have)
            year = None
        elif kind == "월":
            return _no(f"{full}의 그달 값은 자료에 없습니다. 가장 최근 값은 {when(last, kind)}입니다.") | {"예시": ASKS}
        else:
            front += f"달마다의 값은 없어 {'분기' if kind == '분기' else '한 해'}의 값으로 답합니다. "
    if year:
        v, how = in_year(key, s, year)
        if v is None and year == last[:4]:
            year = None
        elif v is None:
            return _no(f"{eun(full)} {min(s)[:4]}년부터 {last[:4]}년까지 있습니다.") | {"예시": ASKS}
    if year:
        old = in_year(key, s, back(year, 1))[0]
        text = f"{year}년 {eun(full)} {v_(v)}입니다. {how}"
        p, before = back(year, 1), old
    else:
        v, p = s[t], back(t, 1)
        text, before = f"{when(t, kind)} {eun(full)} {v_(v)}입니다. ", s.get(p)
    if before:
        m = move(key, v, before, unit, high)
        head = f"{p[:4]}년" if year or kind == "년" else "1년 전"
        if m and not how and "수지" not in q and re.search(r"(?:줄|늘|올[랐라]|오르|내[렸려]|떨어[졌지]|높아|낮아|변했|나아|나빠|좋아)\S*\s*(?:거|것|편)?\S*[?\s]*$", q):  # 늘고 줄었는지를 물었으면 그것부터 말한다
            text = f"{when(t, kind) if not year else year + '년'} {eun(full)} {ro(v_(v))}, {head}({v_(before)})보다 {m}. "
        else:
            text += f"{head}({v_(before)})보다 {m}. " if m else f"{head}({v_(before)})과 거의 같습니다. "
    if key in ("수출", "수입") and not year:
        a, b = d["수출"]["전국"].get(t), d["수입"]["전국"].get(t)
        if a and b and re.search(r"수지|흑자|적자", q):
            text = f"{when(t, kind)} 무역수지는 {abs(round(a) - round(b)):,}억 달러 {'흑자' if a > b else '적자'}입니다. 수출은 {a:,.0f}억 달러, 수입은 {b:,.0f}억 달러입니다. " + text.split("입니다. ", 1)[1].replace("1년 전", "수출은 1년 전", 1)
        elif a and b:
            text += f"같은 달 수입은 {b:,.0f}억 달러로, 수출이 {round(a) - round(b):,}억 달러 더 많았습니다. " if key == "수출" and a > b else f"같은 달 수출은 {a:,.0f}억 달러, 수입은 {b:,.0f}억 달러였습니다. "
    if side != "전국":
        now = x["전국"].get(t) if not year else in_year(key, x["전국"], year)[0]
        if high and now is not None:
            peers = sorted((r[t] for r in x["시도"].values() if t in r), reverse=True) if not year else []
            text += f"전국({v_(now)})" + (f"보다 {'높' if v > now else '낮'}" if round(v, 1) != round(now, 1) else "과 같") + ("고" if peers else "습니다. ")
            if peers:
                r = peers.index(v) + 1
                text += f", 시도 {len(peers)}곳 가운데 {'가장' if r == 1 else f'{r}번째로'} 높습니다. " if r < len(peers) else f", 시도 {len(peers)}곳 가운데 가장 낮습니다. "
        elif now and unit in ("명", "호", "가구", "건", "곳", "억원"):
            text += f"전국({v_(now)})의 {v / now * 100:.1f}%입니다. "
    if key == "1인가구 비율" and "1인가구" in d:
        c = d["1인가구"]["전국"] if side == "전국" else d["1인가구"]["시도"].get(side, {})
        if (y := year or t) in c:
            text += f"{say('1인가구', c[y], '가구')}가 혼자 살고, 이는 열 집에 {v / 10:.1f}집꼴입니다. ".replace(".0집", "집")
    if side == "전국" and not year:
        if month:
            t = max(k for k in s if len(k) == 6 and int(k[4:]) == month)
        text += parts(d, key, t)
        for k in ([n] if n and n > 1 else [] if n or back(t, 10) == min(s) else [10]):
            old = back(t, k)
            if old not in s and n:
                text += f"{k}년 전의 값은 없습니다. 자료는 {when(min(s), kind)}부터 있습니다. "
            elif old in s:
                m = move(key, v, s[old], unit, high)
                text += f"{k}년 전({when(old, kind)})에는 {was(v_(s[old]))}. " + (f"그사이 {m}. " if n and m else "")
        if len(s) >= 8:
            lo, hi = min(s, key=s.get), max(s, key=s.get)
            words = ("낮", "높") if high and unit not in ("만원", "㎡") else ("적", "많") if unit != "㎡" else ("좁", "넓")
            tail = {"낮": "낮았던", "높": "높았던", "적": "적었던", "많": "많았던", "좁": "좁았던", "넓": "넓었던"}
            ends = f"{min(s)[:4]}년부터 보면 가장 {tail[words[1]]} 때는 {when(hi, kind)}({v_(s[hi])}), 가장 {tail[words[0]]} 때는 {when(lo, kind)}({v_(s[lo])})입니다. "
            if re.search(r"언제|(?:어느|무슨|[한은던])\s*해(?=[는가\s?]|$)|역대|최고|최저", q):
                w, at = (words[0], lo) if re.search(LOW + "|적었|낮았", q) else (words[1], hi)
                text = f"{i(full)} 가장 {tail[w]} 때는 {when(at, kind)}로 {was(v_(s[at]))}. ".replace("년로", "년으로") + f"{min(s)[:4]}년부터의 자료에서 찾았습니다. " + text
            elif t in (hi, lo):
                text += f"{min(s)[:4]}년부터의 자료에서 {'이때' if month else '지금'}가 가장 {words[1] if t == hi else words[0]}습니다. ".replace("지금가", "지금이")
            else:
                text += ends
    series = [(name if side == "전국" else side, s)]
    if side != "전국" and high:
        series.append(("전국", {k: w for k, w in x["전국"].items() if k >= min(s)}))
    rows = [(when(k, kind), v_(s[k])) for k in sorted(s, reverse=True)[:40]]
    noisy = NOISY if side != "전국" and key in ("실업률", "실업자", "고용률") else ""
    return out(key, front + text + f" {note} {noisy}", f"{when(t, kind) if not year else year + '년'} {full}", _table(["때", name], rows), [draw(full, x, series)])


def ranking(d, key, q, year, town, front):
    x, (_, name, high, note) = d[key], ABOUT[key]
    unit, kind, low = x["단위"], x["때"], bool(re.search(LOW + r"|못\s*사는|모자", q))
    t = max(max(s) for s in x["시도"].values())
    got = {k: s[t] for k, s in x["시도"].items() if t in s}
    if year and year != t[:4]:
        got = {k: v for k, s in x["시도"].items() if (v := in_year(key, s, year)[0]) is not None}
        t = year
        if len(got) < 10:
            return _no(f"{year}년의 시도별 값은 없습니다. 가장 최근 값은 답할 수 있습니다.") | {"예시": ASKS}
    rows = sorted(got.items(), key=lambda r: r[1], reverse=not low)
    v_ = lambda v: say(key, v, unit)  # noqa: E731
    a, b = ("낮은", "높은") if high else ("적은", "많은")
    if unit == "㎡":
        a, b = "좁은", "넓은"
    label = "외국인" if key == "외국인" else name
    n = max(1, min(3, sum(v_(v) == v_(rows[0][1]) for _, v in rows)))  # 1위가 여럿이면 함께 말한다
    ends = [k for k, v in rows if v_(v) == v_(rows[-1][1])][-3:]
    first = f"{', '.join(k for k, _ in rows[:n])}{f' {n}곳' if n > 1 else ''}({v_(rows[0][1])})"
    text = f"{when(t, kind)} {i(label)} 가장 {a if low else b} 시도는 {first}입니다. 그다음은 {', '.join(f'{k}({v_(v)})' for k, v in rows[n:n + 3])}이고, 가장 {b if low else a} 곳은 {', '.join(ends)}({v_(rows[-1][1])})입니다. "
    whole = x["전국"].get(t) if t in x["전국"] else in_year(key, x["전국"], t[:4])[0]
    if whole:
        text += f"전국은 {v_(whole)}입니다. "
    if key == "1인가구 비율" and "1인가구" in d:
        c = sorted(((k, s[t]) for k, s in d["1인가구"]["시도"].items() if t in s), key=lambda r: r[1], reverse=not low)
        text += f"집의 수로는 {c[0][0]}({say('1인가구', c[0][1], '가구')}), {c[1][0]}({say('1인가구', c[1][1], '가구')}) 순입니다. " if c else ""
    elif not high and unit in ("명", "건") and town and key != "취업자":
        n = {k: town.total(town.at[k][0][1], ["인구"]) for k, _ in rows if town.at.get(k)}
        if len(n) == len(rows):
            per = 100_000 if key.startswith("교통사고 사망") else 1000
            r = sorted(((k, v / n[k] * per) for k, v in rows), key=lambda r: r[1], reverse=not low)
            text += f"사람이 많이 사는 곳일수록 많게 나오는 수라서, 주민 {'10만' if per > 1000 else '1,000'}명에 몇 {'건' if unit == '건' else '명'}인지로 보면 {i(r[0][0])} {r[0][1]:.1f}{unit}{'으로' if unit in '명건' else '로'} 가장 {'적고' if low else '많고'}, 그다음은 {', '.join(f'{k}({v:.1f}{unit})' for k, v in r[1:3])}입니다. "
    if re.search(r"시군구|동네|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군)(?=[은는이가에의\s?.!]|$)", q):
        front += "시와 군, 구까지 나눈 값은 없어 시도로 답합니다. "
    noisy = NOISY if key in ("실업률", "실업자", "고용률") else ""
    return out(key, front + text + f" {note} {noisy}", f"{when(t, kind)} 시도별 {name}", _table(["시도", name], [(k, v_(v)) for k, v in rows]), [_bar(f"{when(t, kind)} 시도별 {name}", {"만원": "만 원", "억원": "억 원"}.get(unit, unit), rows)])


def versus(d, key, names, front):
    x, (_, name, high, note) = d[key], ABOUT[key]
    t = max(max(s) for s in x["시도"].values())
    rows = sorted(((n, x["시도"][n][t]) for n in names if t in x["시도"].get(n, {})), key=lambda r: -r[1])
    if len(rows) < 2:
        return None
    v_ = lambda v: say(key, v, x["단위"])  # noqa: E731
    more = "넓" if x["단위"] == "㎡" else "높" if high else "많"
    first = f"{i(rows[0][0])} {'더' if len(rows) == 2 else '가장'} {more}습니다. " if round(rows[0][1], 1) != round(rows[1][1], 1) else f"{rows[0][0]}{'과' if (ord(rows[0][0][-1]) - 0xAC00) % 28 else '와'} {i(rows[1][0])} 같습니다. "
    text = f"{when(t, x['때'])} {eun('외국인 수' if key == '외국인' else name)} {first}{', '.join(f'{n} {v_(v)}' for n, v in rows)}입니다. "
    if t in x["전국"] and high:
        text += f"전국은 {v_(x['전국'][t])}입니다. "
    noisy = NOISY if key in ("실업률", "실업자", "고용률") else "" if high else "사람이 많이 사는 곳일수록 많게 나오는 수입니다."
    return out(key, front + text + f" {note} {noisy}", f"{', '.join(n for n, _ in rows)}의 {name} 비교", _table(["시도", name], [(n, v_(v)) for n, v in rows]), [draw(name, x, [(n, x["시도"][n]) for n, _ in rows])])


def years_apart(d, key, side, a, b, front):
    x, (_, name, high, note) = d[key], ABOUT[key]
    s = x["전국"] if side == "전국" else x["시도"][side]
    (u, how), (v, _) = in_year(key, s, a), in_year(key, s, b)
    if u is None or v is None:
        return _no(f"{eun(name)} {min(s)[:4]}년부터 {max(s)[:4]}년까지 있습니다." + (" 올해는 아직 다 지나지 않아 한 해끼리 비교하지 못합니다." if b == max(s)[:4] and len(max(s)) > 4 else "")) | {"예시": ASKS}
    where = "" if side == "전국" else f"{side}의 "
    m = move(key, v, u, x["단위"], high)
    said = f"{b}년까지 {move(key, v, u, '지수', True) or '거의 그대로였습니다'}" if key in PRICE else f"{ro(say(key, v, x['단위']))} {m or '거의 같습니다'}"
    text = f"{where}{eun(name)} {a}년부터 {said}. " if key in PRICE else f"{where}{eun(name)} {a}년 {say(key, u, x['단위'])}에서 {b}년 {said}. "
    return out(key, front + text + how + note, f"{where}{name}, {a}년과 {b}년 비교", _table(["해", name], [(f"{y}년", say(key, w, x["단위"])) for y in range(int(b), int(a) - 1, -1) if (w := in_year(key, s, str(y))[0]) is not None]), [draw(f"{where}{name}", x, [(name, s)])])


def reply(q, data, today):
    if data.live is None:
        return None
    key = next((k for pat, k in TOPICS if re.search(pat, q)), None)
    if not key or re.search(OTHER, re.sub(r"(?:인구|20대|30대)(?=\s*(?:비율|비중|중에))|20대(?=\s*(?:실업|고용))|외국인\s*인구|(?<=[가-힣])\s*(?:사는\s*)?인구(?=[\s?]|$)" if key in ("외국인", "1인가구 비율", "청년 실업률", "청년 고용률") else r"$^", "", q)):
        return None
    if key.startswith(("농사", "가로등", "교육용", "상업용", "주택용", "산업용", "전력", "1인당 전력")) and re.search(r"내일|오늘|어제|이번|지난|값|가격|싸|비싸|시간|예측", q):
        return None  # 날마다의 용도별 자료는 없다
    d = (data.live.get(SHEET) or {}).get("지표")
    if not d or key not in d:
        return _no(WAIT)
    front = ""
    if key.endswith("월급"):
        if re.search(FIRMS, q):
            front = "회사나 직업, 나이마다의 월급은 자료에 없어 회사에 다니는 모든 사람의 평균으로 답합니다. "
        elif "연봉" in q:
            front = "한 해에 받는 돈은 자료에 없어 한 달 월급으로 답합니다. "
    if re.search(r"내년|내후년|앞으로|예상|예측|전망|(?:오를|오르려|내릴|떨어질|늘|줄|좋아질|나빠질|높아질|낮아질)\S*까|미래", q):
        front += "앞날은 예상하지 않아 지금까지의 값으로 답합니다. "
    if re.search(r"왜|이유|원인|까닭|때문", q):
        front += "왜 그런지는 이 자료로 알 수 없어 어떻게 변했는지로 답합니다. "
    x = d[key]
    names, small = sides(q, data.town)
    years = list(dict.fromkeys(re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)\s*년?", q)))
    year = years[0] if years else str(today.year - 2) if "재작년" in q else str(today.year - 1) if re.search(r"작년|지난해", q) and not re.search(r"올해|(?:작년|지난해)\s*(?:\S*\s*)?(?:보다|대비|이랑|하고|비교|에\s*비해)|요즘|요새|지금", q) else None
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월(?!\s*급)", q)
    n = re.search(r"(?<!\d)(\d{1,2}|십|오)\s*년\s*(?:간|동안|사이|새|전|치|만에)", q)
    n = {"십": 10, "오": 5}.get(n[1]) or max(int(n[1]), 1) if n else None
    month = int(m[1]) if m else today.month if re.search(r"(?<![가-힣])(?:이번\s*달|이달)", q) else None
    last = max(x["전국"])
    if month and not year and x["때"] == "월" and len(last) == 6 and last < f"{today.year}{month:02d}" and month in (today.month, (today.month - 2) % 12 + 1):
        if month <= today.month:  # 「12월 물가」를 12월에 물으면 한 해 전의 12월이 아니라 요즘 값을 물은 것이다
            front += f"{month}월 값은 아직 나오지 않아 가장 최근인 {when(last, '월')} 값으로 답합니다. "
            month = None
    if ABOUT[key][0] == POWER and key != "1인당 전력소비":
        return uses(d, key, year, front + ("용도별 전기는 지역마다 나눈 값이 없어 전국으로 답합니다. " if names else ""))
    if names and "시도" not in x:
        front += f"{eun(ABOUT[key][1])} 시도로 나눈 값이 없어 전국으로 답합니다. "
        names, small = [], ""
    names = list(dict.fromkeys(k if k in x.get("시도", {}) else "전남광주" if k in ("광주", "전남") else k for k in names))
    if "전남광주" in names and "전남광주" in x.get("시도", {}):
        front += "광주와 전남은 한데 묶인 값만 있어 함께 답합니다. "
    elif names and small and small != names[0]:
        front += f"{eun(small)} 따로 나눈 값이 없어 {names[0]} 전체로 답합니다. "
    names = [k for k in names if k in x.get("시도", {})]
    side = names[0] if names else "전국"
    if not names and len(years) < 2 and (r := gap(d, key, q, front)):
        return r
    if key in PRICE and len(years) < 2:
        return prices(d, key, year, n, q, front, month)
    place = re.search(WHERE + r"|[시도군구](?=[은는이가\s?]|$)|(?<=[은한른]\s)동(?=[은는이가\s?]|$)", q)
    if place and not names and re.search(TOP + r"|(?:많|높|적|낮|넓|좁|잘|못)\S*\s*(?:사는\s*)?(?:시도|도시|지역|곳|동네|데)|시도\s*별|지역\s*별|어디", q) and not re.search(r"언제|(?:어느|무슨)\s*해", q):
        if "시도" in x:
            return ranking(d, key, q, year, data.town, front)
        front += f"{eun(ABOUT[key][1])} 시도로 나눈 값이 없어 전국으로 답합니다. "
    if len(years) > 1:
        return years_apart(d, key, side, min(years), max(years), front)
    if len(names) > 1 and (r := versus(d, key, names, front)):
        return r
    if names and re.search(r"동네|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군)(?=[은는이가에의\s?.!]|$)", q) and "따로" not in front:
        front += f"시와 군, 구까지 나눈 값은 없어 {side} 전체로 답합니다. "
    return basic(d, key, side, year, month, n, q, front)
