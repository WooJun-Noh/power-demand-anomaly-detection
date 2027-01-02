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
ASKS = ["요즘 실업률 얼마야?", "물가 작년보다 얼마나 올랐어?", "월급 평균 얼마야?", "내년 최저임금 얼마야?"]

DO = r"(?:(?:우리나라에|전국에|지금|모두|다|총|우리나라|전국)\s*)*"
TEEN = r"청소년|중고생|중고등학생|학생|10대"
MORE = [  # 12/30에 더한 것. 아래 TOPICS보다 먼저 본다(「실업급여」가 급여로, 「비정규직 비율」이 월급으로 읽히지 않게)
    (r"전세가율", "전세가율"), (r"(?:주택|집|아파트|빌라)\S*\s*(?:얼마나\s*|많이\s*)?착공|착공\s*(?:실적|물량|건수|수|한|이|은)|(?:아파트|주택|집)\S*\s*(?:새로|많이|얼마나|요즘)\s*(?:많이\s*)?(?:짓|지어|지은|지었)|새로\s*(?:짓는|지은|지어지는)\s*(?:아파트|주택|집)|새\s*(?:아파트|집)\S*\s*(?:(?:얼마나|많이|요즘)\s*)*(?:짓|지어|지었)|(?:주택|아파트|집)\s*공급", "주택 착공"), (r"땅값|지가\s*(?:변동|상승)|토지\s*(?:값|가격)|땅\s*(?:가격|시세)", "땅값"),
    (r"맞벌이", "맞벌이 비율"), (r"독거\s*(?:노인|어르신)|혼자\s*(?:서\s*)?(?:사는|사시는)\s*(?:노인|어르신|할머니|할아버지)|(?:노인|어르신)\S*\s*혼자\s*(?:서\s*)?(?:사는|사시는)|(?:할머니|할아버지)\S*\s*혼자\s*(?:서\s*)?(?:사는|사시는)", "독거노인 비율"), (r"65\s*세\s*(?:이상|넘)|고령화|초고령|고령\s*(?:인구|사회)", "고령인구 비율"),
    (r"(?:우리나라|전국|국민|한국|사람들?)\S*\s*(?:의\s*)?평균\s*(?:나이|연령)|^\s*평균\s*(?:나이|연령)", "평균 나이"), (r"인구\s*밀도", "인구밀도"), (r"다문화", "다문화 가구"),
    (r"(?:4|네)\s*(?:인|명|식구)\S*\s*(?:가구|가족|식구|집)?\S*\s*[^?]*(?:생활비|지출|소비|쓰는\s*돈|한\s*달에\s*얼마)", "4인가구 소비"), (r"(?:혼자\s*(?:서\s*)?(?:사는|살면|살\s*때|사는데)|자취(?:하면|생|하는)?|(?:1|일)인\s*가구)[^?]*(?:생활비|지출|소비|쓰는\s*돈|돈\s*(?:이\s*)?얼마|한\s*달에\s*얼마)|(?:생활비|지출)[^?]*(?:혼자\s*살|자취|(?:1|일)인\s*가구)", "1인가구 소비"),
    (r"(?:농가|농민|농부|농사\s*(?:짓는|지으면)(?:\s*(?:집|사람))?)\S*\s*(?:(?:평균|1년에?|한\s*해에?|일년에?)\s*)*(?:소득|수입|벌이|버는|얼마\s*(?:나\s*)?(?:벌|버)|돈)", "농가 소득"), (r"국민\s*(?:총\s*)?소득|\bGNI\b|1인당\s*소득", "1인당 국민소득"),
    (r"(?:온라인|인터넷|모바일)\s*(?:쇼핑|구매|장보기)|인터넷(?:으로|에서)\s*(?:물건|장|쇼핑)", "온라인쇼핑"), (r"비정규직\S*\s*(?:(?:얼마나|왜\s*이렇게|많이)\s*)*(?:비율|비중|몇\s*(?:퍼|%|프로)|돼|되|많|늘|줄)", "비정규직 비율"),
    (r"(?:근로|노동|근무|일하는)\s*시간|몇\s*시간\s*(?:이나\s*|씩\s*)?(?:일해|일하|일을|근무)", "근로시간"), (r"실업\s*급여|구직\s*급여", "실업급여"), (r"산재(?=[\s로가는은이도]|$)|산업\s*재해|중대\s*재해|일하다가?\s*(?:죽|숨|사망)", "산업재해 사망자"),
    (r"(?:화재|불)(?:로|가|이)?(?:\s*나서)?\s*(?:사망|죽|숨)", "화재 사망자"), (r"(?<![가-힣])화재|(?<![가-힣])불(?:이|은)?\s*(?:(?:제일|가장|많이|자주|얼마나|몇\s*번)\s*)*(?:나는|난|났|나(?=[\s?]|$))", "화재"),
    (r"(?:규모\s*3|큰|센|강한)\S*\s*(?:이상\S*\s*)?지진", "규모 3 이상 지진"), (r"지진", "지진"), (r"스트레스", "스트레스"), (r"걷기\s*(?:실천|운동)|(?:매일|자주|많이)?\s*(?:걷는|걸어\s*다니는)\s*(?:사람|비율)", "걷기 실천율"), (rf"(?:{TEEN})\S*\s*(?:흡연|담배)|(?:흡연|담배)[^?]*(?:{TEEN})", "청소년 흡연율"),
    *((rf"(?<![가-힣]){w}(?:이|가|은|는|들이|들은|들)?\s*{DO}(?:수(?=[\s가는은이도]|$)|몇\s*명|얼마나|많|적|부족|모자|늘|줄|(?:제일|가장)\s*(?:많|적|부족|모자))", w) for w in ("의사", "간호사")),
    (r"독서|책\s*(?:을\s*)?(?:읽는|보는)\s*사람|책\s*(?:을\s*|은\s*)?(?:(?:1년에|한\s*해에|일년에|보통|평균)\s*)*(?:몇\s*권|얼마나|많이|안|잘\s*안|덜)\s*(?:읽|봐|보)", "독서량"), (rf"(?:{TEEN}|애들?|아이들?)\S*\s*(?:스마트폰|휴대폰|핸드폰)\s*(?:중독|과의존)|(?:스마트폰|휴대폰|핸드폰)\s*(?:중독|과의존)[^?]*(?:{TEEN}|애들?|아이들?)", "청소년 스마트폰 과의존"), (r"(?:스마트폰|휴대폰|핸드폰)\s*(?:중독|과의존)", "스마트폰 과의존"),
    (r"특허", "특허"), (r"(?:국가\s*채무|국가\s*부채|나라\s*빚|나라\s*부채)\S*\s*(?:비율|비중)|GDP\s*대비\s*(?:국가|나라|채무|빚|부채)", "나라 빚 비율"), (r"국가\s*(?:채무|부채|빚)|나라(?:가|에서)?\s*(?:진|지고\s*있는)?\s*(?:빚|부채|채무)(?![^?]*(?:집|가구|가정|사람|국민))|정부\s*(?:빚|부채|채무)", "나라 빚"), (r"온실\s*가스|탄소\s*배출|이산화\s*탄소|\bCO2\b", "온실가스"),
]
OWN = {"전세가율": r"전세가율|아파트|집값|매매|대비", "주택 착공": r"아파트|주택|빌라|집", "고령인구 비율": r"인구", "독거노인 비율": r"인구", "인구밀도": r"인구", "평균 나이": r"나이|연령", "의사": r"의사", "간호사": r"간호사", "청소년 흡연율": r"10대", "스마트폰 과의존": r"중독"}  # 이 지표를 부르는 말이라 OTHER에 걸리지 않게 할 것
APART = {  # 이런 말이 함께 있으면 이 지표를 물은 것이 아니다
    "전세가율": r"뭐|뜻|의미|무슨\s*말|계산|동네|사기|위험|안전|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군|곳|데)|구별|동별", "주택 착공": r"짓고\s*싶|지으려|지을까|비용", "땅값": r"(?:어느|무슨|어떤|[은는한른던싼])\s*(?:구|동|군|곳|데)|동네|싸|비싼", "맞벌이 비율": r"맞벌이\s*(?:부부)?\s*(?:인데|라서|이라|라|이고)|동네|추천", "인구밀도": r"(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군|곳|데)|동네|시군구",
    "고령인구 비율": r"시군구|시도|동네|지역|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군|시|곳|데|도시)", "1인가구 소비": r"월세|전기", "근로시간": r"최저|주휴|수당", "화재": r"보험|산불|화재\s*(?:신고|경보)|집에", "화재 사망자": r"산불|보험", "지진": r"지금|방금|대피|일어날", "스트레스": r"스트레스\s*(?:풀|해소)|DSR", "온실가스": r"언제|시간|시에|내일|오늘", "실업급여": r"얼마\s*(?:나\s*)?(?:받|나와|줘)|최대|기간", "의사": r"되려|연봉|월급|병원", "간호사": r"되려|연봉|월급|병원", "독서량": r"도서관", "특허": r"내려면|등록하려|(?:은|는|한|른)\s*나라|회사|기업", "1인당 국민소득": r"세계|순위",
}
YOUNG = r"청년|젊은|20대|청춘|취준생\S*\s*실업"
TOPICS = [  # (알아듣는 말, 지표). 위에서부터 먼저 맞는 것
    *MORE,
    (rf"(?:{YOUNG})\S*\s*(?:층\s*)?실업|실업\S*\s*(?:{YOUNG})", "청년 실업률"), (rf"(?:{YOUNG})\S*\s*(?:층\s*)?(?:고용률|고용율)", "청년 고용률"), (r"(?:노인|어르신|고령\s*(?:자|층|인구)|60(?:세|대)\s*(?:이상)?)\S*\s*(?:고용률|고용율)", "노인 고용률"),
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
    (r"(?<![가-힣])(?:(?:전체|초\s*[·,]?\s*중\s*[·,]?\s*고(?:등)?)\s*)?학생\s*(?:들)?(?:이|은|는|도)?\s*(?:(?:우리나라에|전국에|지금|모두|다|총)\s*)*(?:수(?=[\s가는은이도]|$)|몇\s*명|얼마나\s*(?:돼|되|있|줄|늘)|(?:점점\s*|많이\s*|계속\s*)*(?:줄|늘))", "학생"),
    *((rf"{w}\s*(?:교사|교원|선생님?)(?:들)?\s*(?:이|은|는|가|의)?\s*(?:(?:우리나라에|전국에|모두|총)\s*)*(?:수(?=[\s가는은이도]|$)|몇|얼마나|줄|늘|부족|모자|많|적)", f"{k} 교사") for w, k in ((r"(?:초등\s*학교|초등)", "초등학교"), (r"중학교", "중학교"), (r"(?:고등\s*학교|고교)", "고등학교"))),
    *((rf"{w}\s*(?:가|는|이|은)?\s*(?:(?:우리나라에|전국에|모두|총)\s*)*(?:수(?=[\s가는은이도]|$)|몇|줄|늘|(?:가장|제일)\s*(?:많|적))", k) for w, k in ((r"초등학교", "초등학교"), (r"유치원", "유치원"), (r"중학교", "중학교"), (r"(?:고등\s*학교|고교)", "고등학교"))),
    (r"남자\S*\s*(?:흡연|담배)|(?:흡연|담배)[^?]*남자", "남자 흡연율"), (r"여자\S*\s*(?:흡연|담배)|(?:흡연|담배)[^?]*여자", "여자 흡연율"), (r"흡연[율률자]|담배\s*(?:를\s*)?(?:피|피우|끊)\S*", "흡연율"), (r"음주[율률]|술\s*(?:을\s*)?(?:마시|먹)는\s*(?:사람|비율)", "음주율"),
    (r"비만", "비만율"), (r"고혈압", "고혈압"), (r"당뇨", "당뇨병"), (r"암\s*(?:환자|발생|진단|걸리는|걸린)", "암 환자"),
    (r"교통\s*사고\S*\s*(?:사망|죽|숨)|교통\s*사고로", "교통사고 사망자"), (r"교통\s*사고", "교통사고"),
    (r"외국인(?=\s*(?:은|이|도|들이|들은)?\s*(?:(?:주민|인구|수|몇|얼마나|많이|많은|제일|가장|사는|살|비율|비중|늘|줄|거주)))", "외국인"), (r"(?:기초|생계)\S*\s*수급|수급자", "기초생활수급자"), (r"(?<![가-힣])차(?:는|가)?\s*(?:(?:총|모두|다)\s*)?몇\s*대(?!\S*\s*(?:까지|주차|세[우울워]|댈|대[나는요]))|(?:자동차|승용차|자가용)\s*(?:가|는|은)?\s*(?:(?:등록|우리나라에|전국에|모두|총)\s*)*(?:등록|대수|몇\s*대|수(?=[\s가는은이도]|$)|늘|줄)", "자동차"),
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
    "1인가구 비율": (PEOPLE, "혼자 사는 집의 비율", True, ""), "1인가구": (PEOPLE, "혼자 사는 집", False, ""), "외국인": (PEOPLE, "우리나라에 사는 외국인", False, "석 달 넘게 머무는 사람을 셌고, 동포로 따로 신고한 사람도 들어 있습니다."), "기초생활수급자": (PEOPLE, "기초생활수급자", False, ""),
    "유치원생": (PEOPLE, "유치원생", False, "어린이집에 다니는 아이는 들어 있지 않습니다."), "초등학생": (PEOPLE, "초등학생", False, ""), "중학생": (PEOPLE, "중학생", False, ""), "고등학생": (PEOPLE, "고등학생", False, ""), "학생": (PEOPLE, "초중고 학생", False, "초등학교, 중학교, 고등학교 학생을 더한 수이고, 대학생은 들어 있지 않습니다."), "초등학교": (PEOPLE, "초등학교", False, ""),
    "유치원": (PEOPLE, "유치원", False, "어린이집은 들어 있지 않습니다."), "중학교": (PEOPLE, "중학교", False, ""), "고등학교": (PEOPLE, "고등학교", False, ""),
    **{f"{w} 교사": (PEOPLE, f"{w} 교사", False, "") for w in ("초등학교", "중학교", "고등학교")},
    "미분양": (HOME, "미분양 주택", False, "지었거나 짓고 있는데 아직 팔리지 않은 집입니다."), "주택보급률": (HOME, "주택보급률", True, "집의 수를 가구 수로 나눈 값입니다. 100%를 넘어도 한 집이 여러 채를 가질 수 있어, 모두가 제집에 산다는 뜻은 아닙니다."), "1인당 주거면적": (HOME, "한 사람이 사는 집의 넓이", True, ""),
    "사교육비": (WORK, "학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "초등학생 사교육비": (WORK, "초등학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "중학생 사교육비": (WORK, "중학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."),
    "고등학생 사교육비": (WORK, "고등학생 한 명의 한 달 사교육비", True, "사교육을 받지 않는 학생까지 넣은 평균입니다."), "사교육 참여율": (WORK, "사교육을 받는 학생의 비율", True, ""),
    "흡연율": (SAFE, "흡연율", True, "19세가 넘은 어른 가운데 지금 담배를 피우는 사람의 비율입니다."), "남자 흡연율": (SAFE, "남자 흡연율", True, "19세가 넘은 어른만 셌습니다."), "여자 흡연율": (SAFE, "여자 흡연율", True, "19세가 넘은 어른만 셌습니다."), "음주율": (SAFE, "한 달에 한 번 이상 술을 마시는 사람의 비율", True, ""),
    "비만율": (SAFE, "비만인 사람의 비율", True, "19세가 넘은 어른만 셌습니다."), "고혈압": (SAFE, "고혈압이 있는 사람의 비율", True, "30세가 넘은 사람만 셌습니다."), "당뇨병": (SAFE, "당뇨병이 있는 사람의 비율", True, "30세가 넘은 사람만 셌습니다."), "암 환자": (SAFE, "새로 암 진단을 받은 사람", False, "국가암등록통계의 값입니다. 앞서 진단받고 치료하고 있는 사람은 들어 있지 않습니다."),
    "교통사고 사망자": (SAFE, "교통사고 사망자", False, ""), "교통사고": (SAFE, "교통사고", False, "경찰에 신고된 사고만 셌습니다."),
    "자동차": (WORK, "등록된 자동차", False, ""), "쌀 소비량": (WORK, "한 사람이 한 해에 먹는 쌀", False, "집에서 먹는 쌀이고, 떡이나 술을 만드는 데 쓴 쌀은 들어 있지 않습니다."),
    "1인당 전력소비": (POWER, "한 사람이 한 해에 쓰는 전기", False, "공장과 가게가 쓴 것까지 모두 더해 사람 수로 나눈 값이라, 집에서 쓰는 전기보다 훨씬 많습니다."), "전력판매": (POWER, "팔린 전기", False, ""),
    "전세가율": (HOME, "아파트 전세가율", True, "아파트 전세금이 매매가의 몇 퍼센트인지를 나타냅니다. 한국부동산원이 고른 집들로 낸 값이라, 실거래로 계산한 구와 동의 전세가율과는 조금 다를 수 있습니다."),
    "주택 착공": (HOME, "새로 짓기 시작한 집", False, "아파트와 빌라, 단독주택을 모두 넣은 수입니다. 짓기 시작한 집은 보통 두세 해 뒤에 들어가 살 수 있습니다."),
    "땅값": (HOME, "땅값", True, "전국의 땅을 모두 합친 평균이라, 물어보신 땅의 값과는 다를 수 있습니다. 땅값이 한 평에 얼마인지는 자료에 없습니다."),
    "맞벌이 비율": (PEOPLE, "맞벌이 부부의 비율", True, "배우자가 있는 가구 가운데 부부가 모두 일하는 가구의 비율입니다. 일을 그만둔 노부부도 들어 있어 젊은 부부만 보면 이보다 높습니다."),
    "독거노인 비율": (PEOPLE, "65세 이상이 혼자 사는 집의 비율", True, "모든 집을 100으로 두었을 때의 비율이고, 노인 가운데 몇 퍼센트가 혼자 사는지가 아닙니다."),
    "고령인구 비율": (PEOPLE, "65세 이상 인구의 비율", True, "국가데이터처가 계산한 장래인구추계의 값입니다. 이 비율이 20%를 넘으면 초고령사회라고 부릅니다."), "평균 나이": (PEOPLE, "우리나라 사람의 평균 나이", True, "국가데이터처가 계산한 장래인구추계의 값입니다."),
    "인구밀도": (PEOPLE, "1㎢에 사는 사람", False, ""), "다문화 가구": (PEOPLE, "다문화 가구", False, "외국에서 온 사람이나 귀화한 사람이 가족 가운데 있는 집입니다."),
    "1인가구 소비": (WORK, "혼자 사는 집이 한 달에 쓰는 돈", True, "세금과 이자, 보험료는 들어가지 않습니다. 나이가 많은 1인 가구까지 모두 넣은 평균입니다."), "4인가구 소비": (WORK, "네 식구가 사는 집이 한 달에 쓰는 돈", True, "세금과 이자, 보험료는 들어가지 않습니다."),
    "농가 소득": (WORK, "농가 한 집의 한 해 소득", True, "농사로 번 돈뿐 아니라 다른 일로 번 돈과 연금, 지원금을 모두 더한 평균입니다."), "1인당 국민소득": (WORK, "1인당 국민총소득", True, "나라가 한 해 동안 번 것을 모두 더해 사람 수로 나눈 값입니다. 회사와 정부가 번 것도 들어 있어, 한 사람이 실제로 받는 돈보다 많습니다."),
    "온라인쇼핑": (WORK, "온라인으로 물건을 산 돈", False, "음식 배달과 여행, 교통 예약도 들어 있습니다."), "비정규직 비율": (WORK, "비정규직의 비율", True, "회사에 다니는 사람 가운데 기간이 정해져 있거나, 짧은 시간만 일하거나, 파견과 용역으로 일하는 사람의 비율입니다."),
    "근로시간": (WORK, "한 사람이 한 달에 일하는 시간", False, "짧은 시간만 일하는 사람까지 모두 넣은 평균입니다. 해마다 6월에 조사하므로, 그달에 쉬는 날이 많으면 짧게 나옵니다."), "실업급여": (WORK, "실업급여(구직급여)를 받는 사람", False, "그달에 구직급여를 받은 사람의 수입니다."), "산업재해 사망자": (SAFE, "산업재해 사망자", False, "사고로 숨진 사람과 일 때문에 병을 얻어 숨진 사람을 더한 수입니다."),
    "화재": (SAFE, "화재", False, ""), "화재 사망자": (SAFE, "화재 사망자", False, ""), "지진": (SAFE, "지진", False, "규모 2.0이 넘는 지진만 셌고, 대부분은 사람이 느끼지 못합니다. 북한과 바다에서 난 것도 들어 있습니다."), "규모 3 이상 지진": (SAFE, "규모 3이 넘는 지진", False, "북한과 바다에서 난 것도 들어 있습니다."),
    "스트레스": (SAFE, "스트레스를 많이 느끼는 사람의 비율", True, "평소에 스트레스를 「많이」 또는 「대단히 많이」 느낀다고 답한 어른의 비율입니다."), "걷기 실천율": (SAFE, "자주 걷는 사람의 비율", True, "한 번에 10분 넘게, 하루에 30분 넘게, 일주일에 닷새 넘게 걷는 어른의 비율입니다."), "청소년 흡연율": (SAFE, "청소년 흡연율", True, "중학생과 고등학생 가운데 최근 한 달 사이에 하루라도 담배를 피운 학생의 비율입니다."),
    "의사": (SAFE, "병원에서 일하는 의사", False, "치과의사와 한의사는 들어 있지 않습니다."), "간호사": (SAFE, "병원에서 일하는 간호사", False, "면허가 있어도 병원에서 일하지 않는 사람은 들어 있지 않습니다."),
    "독서량": (PEOPLE, "한 사람이 한 해에 읽는 책", False, "13세가 넘은 사람에게 물은 값이고, 한 권도 읽지 않은 사람까지 넣은 평균입니다. 두 해에 한 번 조사합니다."), "스마트폰 과의존": (SAFE, "스마트폰에 지나치게 기대는 사람의 비율", True, "스스로 조절하지 못해 생활에 문제가 생길 위험이 있는 사람을 설문으로 가려낸 값입니다."), "청소년 스마트폰 과의존": (SAFE, "스마트폰에 지나치게 기대는 청소년의 비율", True, "10~19세에서 스스로 조절하지 못해 생활에 문제가 생길 위험이 있는 사람을 설문으로 가려낸 값입니다."),
    "특허": (WORK, "특허 출원", False, "특허를 내 달라고 신청한 수이고, 그 가운데 일부만 특허로 등록됩니다."), "나라 빚": (WORK, "나라 빚", False, "중앙정부와 지방정부가 갚아야 할 돈(국가채무)입니다. 공기업의 빚과 앞으로 줄 연금은 들어 있지 않습니다."), "나라 빚 비율": (WORK, "GDP와 비교한 나라 빚", True, "나라 빚(국가채무)이 한 해 국내총생산의 몇 퍼센트인지를 나타냅니다."),
    "온실가스": (POWER, "우리나라가 내보낸 온실가스", False, "이산화탄소로 바꾸어 더한 양이고, 숲이 빨아들인 양은 빼지 않았습니다."),
    **{f"{k} 전력": (POWER, f"{k} 전기", False, "") for k in ("산업용", "주택용", "상업용", "교육용", "농사용", "심야", "가로등")},
}
FAMILY = [("월급", {"정규직": "정규직 월급", "비정규직": "비정규직 월급"}), ("사교육비", {"초등학생": "초등학생 사교육비", "중학생": "중학생 사교육비", "고등학생": "고등학생 사교육비"}), ("흡연율", {"남자": "남자 흡연율", "여자": "여자 흡연율"}),
          ("실업률", {"청년(15~29세)": "청년 실업률"}), ("고용률", {"청년(15~29세)": "청년 고용률", "60세 이상": "노인 고용률"}), ("스마트폰 과의존", {"청소년(10~19세)": "청소년 스마트폰 과의존"}), ("지진", {"규모 3 이상": "규모 3 이상 지진"}), ("전력판매", {k: f"{k} 전력" for k in ("산업용", "상업용", "주택용", "농사용", "교육용", "심야", "가로등")})]
SUM, END = ("수출", "수입", "주택 착공", "온라인쇼핑"), ("미분양", "가계대출", "땅값")  # 한 해를 물으면 달마다의 값을 더하는 것, 그해 마지막 값을 쓰는 것. 나머지는 평균
PRICE = ("소비자물가", "생활물가", "땅값")
STOCK = ("가구 소득", "가구 소비", "가구 자산", "가구 빚", "사교육비", "초등학생 사교육비", "중학생 사교육비", "고등학생 사교육비", "1인당 지역내총생산", "1인가구 소비", "4인가구 소비", "농가 소득", "1인당 국민소득")  # 오르내린다고 하지 않고 늘고 준다고 하는 것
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
    if unit == "조원":
        return f"{v:,.1f}조 원"
    if unit == "백만톤":
        n = round(v * 100)
        return " ".join(x for x in (f"{n // 10000}억" if n >= 10000 else "", f"{n % 10000:,}만" if n % 10000 else "") if x) + " 톤"
    if unit in ("세", "시간", "권"):
        return f"{v:.1f}{unit}"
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
    if unit in ("세", "시간", "권"):
        gap = f"{abs(round(a, 1) - round(b, 1)):.1f}"
        return "" if gap == "0.0" else f"{gap}{unit} {word[0] if up else word[1]}"
    if unit == "지수" and key not in PRICE:
        gap = f"{abs(round(a, 1) - round(b, 1)):.1f}"
        return "" if gap == "0.0" else f"{gap} {word[0] if up else word[1]}"
    pct = f"{abs(a / b - 1) * 100:.1f}"
    return "" if pct == "0.0" else f"{pct}% {word[0] if up else word[1]}"


TURN = r"(?:제일|가장|최대로?)\s*(?:많이|크게|가파르게|빨리)?\s*(?:(?P<위>오른|올랐던|늘어?난|늘었던|높아진|뛴)|내린|내렸던|떨어진|떨어졌던|준|줄어든|줄었던|낮아진)\s*(?:해|때|년도|시기)(?=[는은가이\s?.!]|$)"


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
    return {"꼴": "선", "제목": title, "단위": {"만원": "만 원", "억원": "조 원", "억달러": "억 달러", "조원": "조 원", "백만톤": "백만 톤", "지수": ""}.get(unit, unit), "x": x,
            "값": [{"이름": n, "y": [None if s.get(t) is None else round(s[t] / 1e4, 1) if unit == "억원" else s[t] for t in xs]} for n, s in series]}


def out(key, text, read, lines=(), charts=(), asks=None):
    kin = [k for g, k in (("일과 물가", ASKS), ("집", ["미분양이 가장 많은 시도는?", "땅값 많이 올랐어?"]), ("사람", ["1인 가구가 가장 많은 시도는?", "맞벌이 부부 얼마나 돼?"]),
                          ("건강과 안전", ["교통사고 사망자가 줄었어?", "화재가 가장 많은 시도는?"]), ("전기", ["전기를 어디에 가장 많이 써?", "한 사람이 1년에 전기 얼마나 써?"])) if g == ABOUT[key][0]][0]
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}{ABOUT[key][0]}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or kin)}


def was(w):
    """「…였습니다」 「…이었습니다」. 값 뒤에."""
    c = ord(w[-1]) - 0xAC00
    return w + ("이었습니다" if (0 <= c < 11172 and c % 28) or w[-1] in "013678" else "였습니다")


def gap(d, key, q, front):
    """「정규직이랑 비정규직 월급 차이」처럼 딸린 지표 둘을 나란히 물었을 때."""
    base, kids = next(((b, k) for b, k in FAMILY[:3] if key == b or key in k.values()), (None, {}))
    said = [n for n in kids if re.search(rf"(?<!비){n[:2]}" if n == "정규직" else n[:-1] if n.endswith("자") and len(n) == 2 else n, q) and kids[n] in d]
    if len(said) < 2 and not (said and re.search(r"차이|비교|격차", q)) and not (kids and key == base and re.search(r"차이|비교|격차", q) and not re.search(r"\d\s*년|[십오]\s*년\s*전|작년|지난해|재작년|올해", q)):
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


def so_far(key, s, y):
    """달이나 분기가 다 차지 않은 지난해. (값, 한 해 앞 같은 때의 값, 「1월부터 11월까지」). 마지막 값을 쓰는 지표와 반도 차지 않은 해는 None."""
    have = [t[4:] for t in sorted(s) if t[:4] == y and len(t) > 4 and back(t, 1) in s]
    full = 4 if max(int(t[4:]) for t in s if len(t) > 4) <= 4 else 12
    if key in END or len(have) * 2 < full or [int(k) for k in have] != list(range(1, len(have) + 1)):
        return None
    new, old = (sum(s[k + m] for m in have) / (1 if key in SUM else len(have)) for k in (y, back(y, 1)))
    word = "분기" if full == 4 else "월"
    return new, old, f"1{word}부터 {len(have)}{word}까지"


def yearly(s, y, key=""):
    """그해 열두 달의 평균이 앞 해보다 몇 % 올랐는지. 두 해가 다 차지 않았으면 None. 땅값은 12월끼리 비교한다(정부가 한 해 상승률을 내는 방법)."""
    if key in END:
        a, b = s.get(y + "12"), s.get(f"{int(y) - 1}12")
        return (a / b - 1) * 100 if a and b else None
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
        if far == [n]:  # 「물가 5년 전보다」는 다섯 해의 변화부터
            text = f"{when(t, '월')} {eun(name)} {n}년 전보다 {move(key, s[t], s[back(t, n)], '지수', True) or '거의 오르지 않았습니다'}. 1년 전보다는 {move(key, s[t], s[back(t, 1)], '지수', True) or '거의 오르지 않았습니다'}. "
        if n and not far and n != 1:
            text += f"{int(min(s)[:4]) + 1}년보다 앞은 비교하지 못합니다. "
        if key == "소비자물가" and "생활물가" in d and t in d["생활물가"]["전국"]:
            x = d["생활물가"]["전국"]
            text += f"자주 사는 것만 모은 생활물가는 1년 전보다 {move('생활물가', x[t], x[back(t, 1)], '지수', True) or '거의 그대로입니다'}. "
        top = max(rise, key=rise.get)
        whole = {y: v for y in sorted({t[:4] for t in s}) if y != min(s)[:4] and (v := yearly(s, y, key)) is not None}
        peak = f"{min(rise)[:4]}년부터 보면 가장 가파르게 오른 때는 {when(top, '월')}로, 한 해 사이 {rise[top]:.1f}% 올랐습니다. "
        if whole and re.search(r"(?:어느|무슨|[은른던])\s*해(?=[가는은\s?.!]|$)|몇\s*년도?에?", q) and re.search(r"가장|제일|역대", q):
            low = bool(re.search(r"(?:적게|덜|안|조금)\s*(?:오|올)|낮", q))
            rank = sorted(whole, key=whole.get, reverse=not low)
            text = (f"한 해 전체로 {i(name)} 가장 {'적게' if low else '많이'} 오른 해는 {rank[0]}년({whole[rank[0]]:+.1f}%)입니다. 그다음은 {', '.join(f'{y}년({whole[y]:+.1f}%)' for y in rank[1:3])}입니다. "
                    f"{min(whole)}년부터 {max(whole)}년까지 {'12월의 값' if key in END else '열두 달의 평균'}끼리 비교했습니다. ") + peak + text
        else:
            text = peak + text if re.search(r"언제|(?:어느|무슨)\s*해|역대", q) else text + peak
    g = draw(f"{name}, 한 해 전보다 오른 만큼", d[key] | {"단위": "%"}, [(name, rise)])
    r = out(key, front + text + note + ("" if key == "땅값" else " 물가는 살림에 많이 쓰는 물건과 서비스의 값을 모아 평균한 것입니다. "), f"{i(name)} 얼마나 올랐는지", _table(["달", "한 해 전보다"], [(when(t, "월"), f"{rise[t]:+.1f}%") for t in sorted(rise, reverse=True)[:36]]), [g])
    return r if key == "땅값" else r | {"메모": [REBASED, *r["메모"]]}


def basic(d, key, side, year, month, n, q, front, today):
    x, (_, name, high, note) = d[key], ABOUT[key]
    unit, kind = x["단위"], x["때"]
    s = x["전국"] if side == "전국" else x["시도"][side]
    where = "" if side == "전국" else f"{side}의 "
    if side != "전국" and key == "외국인":
        name, where = "사는 외국인", f"{side}에 "
    full, last = f"{where}{name}", max(s)
    v_ = lambda v: say(key, v, unit)  # noqa: E731
    than = lambda w: f"{w}보다"  # noqa: E731
    how, t, part, span = "", last, None, ""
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
        if v is None and year == last[:4] and int(year) < today.year and (got := so_far(key, s, year)):  # 1월에 물은 「작년 실업률」은 마지막 한 달이 아니라 그해를 물은 것이다
            v, part, span = got
        elif v is None and year == last[:4]:
            year = None
        elif v is None and kind == "년" and int(year) == today.year - 1 and last < year:
            front += f"{year}년 값은 아직 나오지 않아 가장 최근인 {last}년 값으로 답합니다. "
            year = None
        elif v is None:
            return _no(f"{eun(full)} {min(s)[:4]}년부터 {last[:4]}년까지 있습니다.") | {"예시": ASKS}
    if year:
        old = part if span else in_year(key, s, back(year, 1))[0]
        text = f"{year}년 {eun(full)} {span}{' 모두' if key in SUM else ' 평균'} {v_(v)}입니다. " if span else f"{year}년 {eun(full)} {v_(v)}입니다. {how}"
        p, before = back(year, 1), old
    else:
        v, p = s[t], back(t, 1)
        text, before = f"{when(t, kind)} {eun(full)} {v_(v)}입니다. ", s.get(p)
    if before:
        m = move(key, v, before, unit, high)
        head = f"{p[:4]}년 같은 때" if span else f"{p[:4]}년" if year or kind == "년" else "1년 전"
        if m and not how and not span and "수지" not in q and re.search(r"(?:줄|늘|올[랐라]|오르|내[렸려]|떨어[졌지]|높아|낮아|변했|나아|나빠|좋아)\S*\s*(?:거|것|편)?\S*[?\s]*$", q):  # 늘고 줄었는지를 물었으면 그것부터 말한다
            text = f"{when(t, kind) if not year else year + '년'} {eun(full)} {ro(v_(v))}, {head}({v_(before)})보다 {m}. "
        else:
            text += f"{head}({v_(before)})보다 {m}. " if m else f"{head}({v_(before)}){'와' if span else '과'} {'' if v == before else '거의 '}같습니다. "
    if key in ("수출", "수입") and year and re.search(r"수지|흑자|적자", q):
        pair = [(so_far(k, d[k]["전국"], year) or (None,))[0] if span else in_year(k, d[k]["전국"], year)[0] for k in ("수출", "수입")]
        if all(pair):
            a, b = pair
            text = f"{year}년 무역수지는 {span + ' ' if span else ''}{abs(round(a) - round(b)):,}억 달러 {'흑자' if a > b else '적자'}입니다. 수출은 {a:,.0f}억 달러, 수입은 {b:,.0f}억 달러입니다. " + (text.split("입니다. ", 1)[1].replace(head, f"{'수출' if key == '수출' else '수입'}은 {head}", 1) if before and m else "")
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
    if key == "나라 빚" and (g := d.get("나라 빚 비율", {}).get("전국", {}).get(year or t)):
        text += f"한 해 국내총생산(GDP)의 {g:.1f}%에 해당합니다. "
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
        yearly_ = same_month(s)  # 달마다 있는 값은 어느 달과 비교할지 정해지지 않아 넣지 않는다
        steps = {k: (s[k] - s[b]) if unit in ("%", "세", "시간", "권", "지수") else (s[k] / s[b] - 1) for k in yearly_ if s.get(b := back(k, 1))} if len(s) < 2 * len(yearly_) else {}
        if (turn := re.search(TURN, q)) and len(steps) > 2 and (pick := (max if turn["위"] else min)(steps, key=steps.get)) and (steps[pick] > 0) == bool(turn["위"]) and (m := move(key, s[pick], s[back(pick, 1)], unit, high)):  # 「월급 제일 많이 오른 해」에 지금 값만 말하던 것
            word = "오른" if m.endswith("올랐습니다") else "내린" if m.endswith("내렸습니다") else "늘어난" if turn["위"] else "줄어든"
            text = f"{i(full)} 가장 많이 {word} 해는 {pick[:4]}년입니다. {when(back(pick, 1), kind)}({v_(s[back(pick, 1)])})보다 {m}({v_(s[pick])}). {min(s)[:4]}년부터의 자료에서 찾았습니다. " + text
        if len(s) >= 8:
            lo, hi = min(s, key=s.get), max(s, key=s.get)
            words = ("낮", "높") if high and unit not in ("만원", "㎡") else ("적", "많") if unit != "㎡" else ("좁", "넓")
            tail = {"낮": "낮았던", "높": "높았던", "적": "적었던", "많": "많았던", "좁": "좁았던", "넓": "넓었던"}
            ends = f"{min(s)[:4]}년부터 보면 가장 {tail[words[1]]} 때는 {when(hi, kind)}({v_(s[hi])}), 가장 {tail[words[0]]} 때는 {when(lo, kind)}({v_(s[lo])})입니다. "
            if re.search(r"언제|(?:어느|무슨|[한은던])\s*해(?=[는가\s?]|$)|(?:높|낮|많|적|넓|좁)[았었]던\s*(?:때|시기|달)|역대|최고|최저", q):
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
    noisy = NOISY if side != "전국" and key in ("실업률", "실업자", "고용률") else f"이 자료에는 {last}년 값까지만 올라와 있습니다. " if kind == "년" and not year and int(last) < today.year - 2 else ""
    return out(key, front + text + f" {note} {noisy}", f"{when(t, kind) if not year else year + '년'} {full}", _table(["때", name], rows), [draw(full, x, series)])


SCHOOL = ("초등학생", "중학생", "고등학생")


def together(xs):
    """지표 여럿을 더한 것. 모두 값이 있는 때만."""
    add = lambda ss: {t: sum(s[t] for s in ss) for t in ss[0] if all(t in s for s in ss)}  # noqa: E731
    return xs[0] | {"전국": add([x["전국"] for x in xs]), "시도": {k: add([x["시도"][k] for x in xs]) for k in xs[0].get("시도", {}) if all(k in x["시도"] for x in xs)}}


def whole_mean(x, key, side, year, q, today):
    """「올해 실업률 평균」의 첫 문장. 그해에 나온 달들을 평균 낸다. 해를 말하지 않았거나 값이 없으면 빈 글."""
    s = x["전국"] if side == "전국" else x["시도"][side]
    y = year or (str(today.year) if re.search(r"올해|금년", q) else "")
    tell = ""
    if y == str(today.year) and not any(t[:4] == y for t in s):
        y, tell = str(today.year - 1), f"{y}년 값은 아직 나오지 않아 {today.year - 1}년으로 답합니다. "
    got = {int(t[4:]): v for t, v in s.items() if t[:4] == y and len(t) == 6}
    if not y or len(got) < 2:
        return ""
    a, b = min(got), max(got)
    return f"{tell}{y}년{'' if len(got) == 12 else f' {a}~{b}월'} {'' if side == '전국' else side + '의 '}{eun(ABOUT[key][1])} 평균 {sum(got.values()) / len(got):.1f}%입니다. 달마다의 값을 평균 낸 것입니다. "


def year_mean(x, t):
    """시도와 전국의 최근 열두 달 평균. 열두 달이 다 없는 곳은 뺀다."""
    months = sorted({k for s in x["시도"].values() for k in s if k <= t})[-12:]
    mean = lambda s: round(sum(s[m] for m in months) / 12, 2) if all(m in s for m in months) and len(months) == 12 else None  # noqa: E731
    return months, {k: v for k, s in x["시도"].items() if (v := mean(s)) is not None}, mean(x["전국"])


def ranking(d, key, q, year, town, front):
    x, (_, name, high, note) = d[key], ABOUT[key]
    unit, kind, low = x["단위"], x["때"], bool(re.search(LOW + r"|못\s*사는|모자|부족", q))
    t = max(max(s) for s in x["시도"].values())
    got = {k: s[t] for k, s in x["시도"].items() if t in s}
    if year and year != t[:4]:
        got = {k: v for k, s in x["시도"].items() if (v := in_year(key, s, year)[0]) is not None}
        t = year
        if len(got) < 10:
            return _no(f"{year}년의 시도별 값은 없습니다. 가장 최근 값은 답할 수 있습니다.") | {"예시": ASKS}
    months = []
    if key in ("실업률", "고용률") and kind == "월" and len(t) == 6:  # 한 달 값은 물어본 집이 적어 순서가 달마다 바뀐다
        months, mean, nation = year_mean(x, t)
        now, got = got, mean if len(mean) >= 10 else got
        months = months if got is mean else []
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
    if months:
        top = sorted(now.items(), key=lambda r: r[1], reverse=not low)
        tied = [k for k, v in top if v_(v) == v_(top[0][1])][:3]
        text = (text.replace(f"{when(t, kind)} ", f"최근 1년({when(months[0], '월')}~{when(t, '월')}) 평균 ", 1) + (f"전국은 {v_(nation)}입니다. " if nation else "")
                + f"{when(t, kind)} 한 달만 보면 {', '.join(tied)}({v_(top[0][1])})이 가장 {'낮' if low else '높'}습니다. 시도의 한 달 값은 물어본 집이 적어 들쭉날쭉하므로 1년 평균으로 줄을 세웠습니다. ".replace(")이 가장", ")의 값이 가장"))
    whole = None if months else x["전국"].get(t) if t in x["전국"] else in_year(key, x["전국"], t[:4])[0]
    if whole:
        text += f"전국은 {v_(whole)}입니다. "
    if key == "1인가구 비율" and "1인가구" in d:
        c = sorted(((k, s[t]) for k, s in d["1인가구"]["시도"].items() if t in s), key=lambda r: r[1], reverse=not low)
        text += f"집의 수로는 {c[0][0]}({say('1인가구', c[0][1], '가구')}), {c[1][0]}({say('1인가구', c[1][1], '가구')}) 순입니다. " if c else ""
    elif not high and unit in ("명", "건") and town and key not in ("취업자", "인구밀도"):
        n = {k: town.total(town.at[k][0][1], ["인구"]) for k, _ in rows if town.at.get(k)}
        if len(n) == len(rows):
            per = 100_000 if key.endswith("사망자") else 1000
            r = sorted(((k, v / n[k] * per) for k, v in rows), key=lambda r: r[1], reverse=not low)
            text += f"사람이 많이 사는 곳일수록 많게 나오는 수라서, 주민 {'10만' if per > 1000 else '1,000'}명에 몇 {'건' if unit == '건' else '명'}인지로 보면 {i(r[0][0])} {r[0][1]:.1f}{unit}{'으로' if unit in '명건' else '로'} 가장 {'적고' if low else '많고'}, 그다음은 {', '.join(f'{k}({v:.1f}{unit})' for k, v in r[1:3])}입니다. "
    if len(rows) < 16:
        text += f"{', '.join(k for k in ('서울', '부산', '대구', '인천', '광주', '대전', '울산', '세종', '경기', '강원', '충북', '충남', '전북', '전남', '경북', '경남', '제주') if k not in got)}의 값은 이 자료에 없어 넣지 못했습니다. "
    if re.search(r"시군구|동네|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군)(?=[은는이가에의\s?.!]|$)", q):
        front += "시와 군, 구까지 나눈 값은 없어 시도로 답합니다. "
    noisy = NOISY if key in ("실업률", "실업자", "고용률") and not months else ""
    return out(key, front + text + f" {note} {noisy}", f"{'최근 1년 평균' if months else when(t, kind)} 시도별 {name}", _table(["시도", name], [(k, v_(v)) for k, v in rows]), [_bar(f"{'최근 1년 평균' if months else when(t, kind)} 시도별 {name}", {"만원": "만 원", "억원": "억 원"}.get(unit, unit), rows)])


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


WEEKLY = r"(?<![가-힣])(?:(?:일\s*)?주일에|한\s*주에|주에?|매주)\s*(\d{1,2})\s*시간"  # 「주 20시간」
WAGE = r"\d\s*시간\S*\s*(?:알바|아르바이트)(?=[^?]*(?:얼마|월급|한\s*달))|(?:알바|아르바이트)(?=[^?]*\d\s*시간[^?]*(?:얼마|월급|한\s*달))|최저\s*(?:임금|시급)|최저\s*(?:월급|연봉)|(?:알바|아르바이트)\S*\s*시급|법정\s*시급|(?<![가-힣])시급(?![한하히])|주휴\s*수당"
WAGES = {2010: 4110, 2011: 4320, 2012: 4580, 2013: 4860, 2014: 5210, 2015: 5580, 2016: 6030, 2017: 6470, 2018: 7530, 2019: 8350, 2020: 8590, 2021: 8720, 2022: 9160, 2023: 9620, 2024: 9860, 2025: 10030, 2026: 10320, 2027: 10700}
# 최저임금위원회 「연도별 최저임금 결정현황」(2026-12-30 확인). 해마다 8월 5일까지 다음 해 것이 정해지면 한 칸을 더한다


def paid(q):
    """「시급 만 오천원」 「시급 12,000원」 「최저임금 9천원」에 적은 돈(원). 적지 않았으면 None."""
    at = re.search(r"(?:시급|최저\s*임금|한\s*시간에)(?:이|은|을|도)?\s*", q)
    rest = re.sub(r"[일이삼사오육칠팔구](?=\s*[만천백])", lambda c: str("일이삼사오육칠팔구".index(c[0]) + 1), q[at.end():]) if at else ""
    m = re.match(r"(?:(\d?)\s*(만)\s*)?(?:(\d?)\s*(천)\s*)?(?:(\d?)\s*(백)\s*)?(\d[\d,]*)?", rest)
    v = sum(int(m[k] or 1) * n for k, n in ((1, 10000), (3, 1000), (5, 100)) if m[k + 1]) + int((m[7] or "0").replace(",", ""))
    return v if v >= 1000 else None


def wage(q, today):
    """최저임금. 이미 정해진 다음 해 것까지 안다."""
    asks = ["내년 최저임금 얼마야?" if today.year + 1 in WAGES else "올해 최저임금 얼마야?", *ASKS[1:3]]
    now, said = today.year if today.year in WAGES else max(WAGES), [int(y) for y in re.findall(r"(?<!\d)((?:19|20)\d\d)(?!\d)", q)]
    n = re.search(r"(?<!\d)(\d{1,2}|십|오)\s*년\s*(?:간|동안|사이|새|전|만에)", q)
    n = {"십": 10, "오": 5}.get(n[1]) or max(int(n[1]), 1) if n else None
    y = said[-1] if said else today.year + 1 if re.search(r"내년|다음\s*해" + (r"|새해|신년" if today.month > 6 else ""), q) else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"(?:작년|지난해)(?!\s*(?:보다|대비|이랑|하고|에\s*비해))", q) and "올해" not in q else now
    if y not in WAGES:
        return _no(f"{y}년 최저임금은 아직 정해지지 않았습니다. 다음 해 것은 해마다 8월 초까지 정해집니다. {max(WAGES)}년은 한 시간에 {WAGES[max(WAGES)]:,}원이고, 일주일에 40시간 일하는 사람의 한 달 월급으로는 {WAGES[max(WAGES)] * 209:,}원입니다." if y > max(WAGES) else f"최저임금은 {min(WAGES)}년부터 답할 수 있습니다.") | {"예시": asks}
    v, before = WAGES[y], min(said) if len(said) > 1 else y - n if n else y - 1
    did = "오릅니다" if y > today.year else "올랐습니다"
    text = f"{y}년 최저임금은 한 시간에 {v:,}원입니다. "
    if before in WAGES and before != y:
        text += f"{before}년({WAGES[before]:,}원)보다 {(v / WAGES[before] - 1) * 100:.1f}% {did}. "
    elif n:
        text += f"{before}년 것은 자료에 없습니다. "
    text += f"일주일에 40시간 일하는 사람의 한 달 월급으로는 {v * 209:,}원입니다(주마다 받는 유급 휴일을 넣은 209시간, 세금을 떼기 전). "
    mine = None if said else paid(q)
    if mine and re.search(r"넘[었은는겼어나]|돌파", q):  # 「시급 만원 넘었지?」
        over = next((k for k, w in WAGES.items() if w > mine), None)
        text = (f"최저임금은 {over}년({WAGES[over]:,}원)부터 {mine:,}원을 {'넘습니다' if over > today.year else '넘었습니다'}. " if over else f"최저임금은 {max(WAGES)}년({WAGES[max(WAGES)]:,}원)까지도 {mine:,}원을 넘지 않습니다. ") + text
    elif mine:  # 「시급 12000원이면」
        text = f"시급 {mine:,}원은 {y}년 최저임금" + (f"보다 {abs(mine - v):,}원 {'많습니다' if mine > v else '적습니다'}. " if mine != v else "과 같습니다. ") + text
        if re.search(r"월급|한\s*달|주휴", q) and not re.search(WEEKLY, q):
            text = f"시급 {mine:,}원으로 일주일에 40시간 일하면 한 달 월급은 {mine * 209:,}원입니다. " + text
    if re.search(r"주휴", q):
        w = mine or v
        text = (f"주휴수당은 일주일에 15시간 이상 일하기로 하고 그 주에 빠지지 않은 사람이 하루치를 더 받는 돈입니다. 일주일에 40시간 일하면 여덟 시간 치인 {w * 8:,}원이고, 20시간이면 네 시간 치인 {w * 4:,}원입니다. " if not re.search(r"월급|한\s*달|시급", q) else
                f"주휴수당까지 넣은 시급은 {w * 1.2:,.0f}원입니다. 일주일에 15시간 이상 일하기로 하고 그 주에 빠지지 않았을 때의 값입니다. " if not re.search(r"월급|한\s*달", q) else "" if mine else f"최저임금으로 일주일에 40시간 일하면 주휴수당을 넣은 월급은 {v * 209:,}원입니다. ") + text
    if (h := re.search(WEEKLY, q)) and 0 < int(h[1]) < 40:  # 한 주에 15시간부터는 쉬는 하루치를 더 받는다
        w, n_, more = mine or v, int(h[1]), int(h[1]) / 5 if int(h[1]) >= 15 else 0
        month = round(w * (n_ + more) * 365 / 7 / 12, -3)
        text = (f"{f'시급 {mine:,}원' if mine else f'{y}년 최저임금({v:,}원)'}으로 일주일에 {n_}시간 일하면 {'주휴수당까지 넣어 ' if more else ''}한 주에 {w * (n_ + more):,.0f}원, 한 달에 {int(month // 10000)}만 {int(month % 10000):,}원쯤 받습니다(세금과 보험료를 떼기 전). "
                + ("" if more else "일주일에 15시간이 안 되면 주휴수당은 없습니다. ") + text)
    elif (h := re.search(r"(?<!\d)(\d{1,3})\s*시간", q)) and h[1] not in ("40", "209", "1"):
        text += f"{h[1]}시간을 일하면 {(mine or v) * int(h[1]):,}원이고, 주휴수당과 밤에 일할 때 더 받는 돈은 넣지 않았습니다. "
    if y == today.year and y + 1 in WAGES and not n and len(said) < 2:
        text += f"{y + 1}년 1월 1일부터는 {ro(f'{WAGES[y + 1]:,}원')} {(WAGES[y + 1] / v - 1) * 100:.1f}% 오릅니다. "
    rows = [(f"{k}년", f"{w:,}원", f"{(w / WAGES[k - 1] - 1) * 100:+.1f}%" if k - 1 in WAGES else "-") for k, w in sorted(WAGES.items(), reverse=True)]
    line = {"꼴": "선", "제목": "한 시간 최저임금", "단위": "원", "x": [f"{k}-01-01" for k in WAGES], "값": [{"이름": "최저임금", "y": list(WAGES.values())}]}
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{y}년 최저임금", "메모": ["출처: 최저임금위원회 연도별 최저임금 결정현황 · 일과 물가"], "줄": _table(["해", "한 시간", "앞 해보다"], rows), "그래프": [line], "예시": asks}


MY_PAY = re.compile(r"(?P<말>월급|임금|급여|봉급|연봉)(?:이|은|을|으로|로)?\s*(?:세전|세후)?\s*(?P<수>\d[\d,]*)\s*(?P<자리>억|천만|천|백만|백|만)?\s*(?:만\s*)?원?\s*(?=이|인|을|으로|받|정도|쯤|벌|면|\s|\?|$)")


def my_pay(q):
    """「월급 300이면」 「연봉 4천인데」에 적은 돈을 한 달에 받는 만 원으로. 적지 않았거나 월급으로 보기 어려운 수면 None."""
    m = MY_PAY.search(q)
    if not m:
        return None
    v = int(m["수"].replace(",", "")) * {"억": 10000, "천만": 1000, "천": 1000, "백만": 100, "백": 100}.get(m["자리"], 1)
    v = v / 10000 if not m["자리"] and v >= 100000 else v  # 「월급 3000000원」
    v = v / 12 if m["말"] == "연봉" else v
    return v if 50 <= v <= 5000 and not re.match(r"\s*(?:년|월|일|대|명|위|%|프로|퍼)", q[m.end():]) else None


def against(mine, d, key, year_pay):
    """적은 월급이 평균보다 많은지."""
    s = d[key]["전국"]
    last = max(s)
    gap, name = round(mine - s[last], 1), key
    say_ = lambda v: say(key, round(v, 1), d[key]["단위"])  # noqa: E731
    head = f"{'한 달에 ' if year_pay else '월급 '}{say_(mine)}{'쯤' if year_pay else ''}이면 {'비정규직 ' if '비정규직' in name else '정규직 ' if '정규직' in name else ''}평균"
    return head + ("과 거의 같습니다. " if abs(gap) < 5 else f"보다 {say_(abs(gap))} {'많습니다' if gap > 0 else '적습니다'}. ")


def reply(q, data, today):
    if re.search(WAGE, q) and not re.search(r"미국|일본|독일|외국|나라별|OECD|신고", q) and ("위반" not in q or re.search(r"시급\s*\d", q)):
        return wage(q, today)  # 파일을 받지 않아도 답할 수 있다
    if data.live is None:
        return None
    key = next((k for pat, k in TOPICS if re.search(pat, q)), None)
    if key and key.startswith("화재") and re.search(r"어떡|어떻게\s*해|도와|신고", q):
        return _no("불이 났으면 밖으로 먼저 나가신 뒤 바로 119에 신고해 주세요. 이 화면으로는 신고할 수 없습니다.") | {"예시": ["교통사고 사망자가 줄었어?"]}
    if key in APART and re.search(APART[key], q):
        return None
    if not key or re.search(OTHER, re.sub(OWN[key] if key in OWN else r"(?:인구|20대|30대)(?=\s*(?:비율|비중|중에))|20대(?=\s*(?:실업|고용))|외국인\s*인구|(?<=[가-힣])\s*(?:사는\s*)?인구(?=[\s?]|$)" if key in ("외국인", "1인가구 비율", "청년 실업률", "청년 고용률") else r"$^", "", q)):
        return None
    if key.startswith(("농사", "가로등", "교육용", "상업용", "주택용", "산업용", "전력", "1인당 전력")) and re.search(r"내일|오늘|어제|이번|지난|값|가격|싸|비싸|시간|예측", q):
        return None  # 날마다의 용도별 자료는 없다
    if key in ("고령인구 비율", "인구밀도", "전세가율") and (sides(q, data.town)[1] or key != "전세가율" and sides(q, data.town)[0]):
        return None  # 구와 동까지 나눈 답이 따로 있다(town.py · facts.py · money.py)
    if key == "학생" and sides(q, data.town)[1]:
        return None  # 구와 동은 사는 10대로 답한다(town.py)
    d = (data.live.get(SHEET) or {}).get("지표")
    if key == "학생" and d and all(k in d for k in SCHOOL):
        d = d | {"학생": together([d[k] for k in SCHOOL])}
    if not d or key not in d:
        return _no(WAIT)
    if key == "주택보급률":  # 조사하지 않은 해가 0으로 들어 있는 자료가 있다. 그대로 쓰면 「가장 낮았던 때는 2005년(0.0%)」이 된다
        some = lambda s: {t: v for t, v in s.items() if v}  # noqa: E731
        d = d | {key: d[key] | {"전국": some(d[key]["전국"])} | ({"시도": {k: some(s) for k, s in d[key]["시도"].items()}} if "시도" in d[key] else {})}
    front = ""
    if "지진" in key and re.search(r"났어|났나|났지|났는데|방금|지금|오늘|어제|흔들", q) and not re.search(r"몇|얼마|많이|자주|올해|작년|20\d\d", q):
        front = "방금 난 지진은 이 자료로 알 수 없으니 기상청 날씨누리에서 확인해 주세요. 한 해 동안의 횟수로 답합니다. "
    if key.endswith("월급"):
        if re.search(FIRMS, q):
            front = "회사나 직업, 나이마다의 월급은 자료에 없어 회사에 다니는 모든 사람의 평균으로 답합니다. "
        elif "연봉" in q:
            front = "한 해에 받는 돈은 자료에 없어 한 달 월급으로 답합니다. "
        if mine := my_pay(q):
            front = (front.replace("한 해에 받는 돈은 자료에 없어 한 달 월급으로 답합니다", "연봉은 자료에 없어 열두 달로 나눈 월급으로 답합니다")) + against(mine, d, key, "연봉" in q)
        if re.search(r"실\s*수령|세후|세금\s*(?:떼|뗀|빼|뺀|제하|제외)|떼고|손에\s*쥐", q):
            from .pay import cut, man  # 통계의 월급을 물은 말이다. 제 월급을 적어 물은 것은 pay.py가 먼저 답한다
            whole = d[key]["전국"]
            has = mine or whole[max(whole)]
            front = f"{'월급' if mine else '평균 월급인'} {man(has * 1e4)}을 받으면 세금과 보험료를 떼고 {man(cut(has * 1e4)['실수령'])}쯤 손에 쥡니다(부양가족이 없을 때). " + front.replace("한 해에 받는 돈은 자료에 없어 한 달 월급으로 답합니다. ", "")
    if re.search(r"내년|내후년|앞으로|예상|예측|전망|(?:오를|오르려|내릴|떨어질|늘|줄|좋아질|나빠질|높아질|낮아질)\S*까|미래", q):
        front += "앞날은 예상하지 않아 지금까지의 값으로 답합니다. "
    if re.search(r"왜|이유|원인|까닭|때문", q):
        front += "왜 그런지는 이 자료로 알 수 없어 어떻게 변했는지로 답합니다. "
    x = d[key]
    names, small = sides(re.sub(r"토지(?=\s*(?:가격|값|시세))", "땅", q), data.town)  # 구례군 토지면이 아니다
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
    if x["때"] == "년" and not year and len(years) < 2 and re.search(r"올해|금년|이번\s*해", q) and int(last) < today.year:
        front += f"올해 값은 아직 나오지 않아 가장 최근인 {last}년 값으로 답합니다. "
    if ABOUT[key][0] == POWER and key not in ("1인당 전력소비", "온실가스"):
        return uses(d, key, year, front + ("용도별 전기는 지역마다 나눈 값이 없어 전국으로 답합니다. " if names else ""))
    nowhere = bool(names) and "시도" not in x  # 「울산이랑 서울 월급 차이」에 정규직과 비정규직의 차이를 답하던 것
    if nowhere:
        front += f"{eun(ABOUT[key][1])} 시도로 나눈 값이 없어 전국으로 답합니다. "
        names, small = [], ""
    names = list(dict.fromkeys(k if k in x.get("시도", {}) else "전남광주" if k in ("광주", "전남") and "전남광주" in x.get("시도", {}) else k for k in names))
    if "전남광주" in names and "전남광주" in x.get("시도", {}):
        front += "광주와 전남은 한데 묶인 값만 있어 함께 답합니다. "
    elif names and small and small != names[0]:
        front += f"{eun(small)} 따로 나눈 값이 없어 {names[0]} 전체로 답합니다. "
    if gone := [k for k in names if k not in x.get("시도", {})]:
        front += f"{eun(', '.join(gone))} 이 자료에 없어 {'나머지로' if len(gone) < len(names) else '전국으로'} 답합니다. "
    names = [k for k in names if k in x.get("시도", {})]
    side = names[0] if names else "전국"
    if not names and len(years) < 2 and not (nowhere and not re.search(r"정규직", q)) and (r := gap(d, key, q, front)):
        return r
    if key in PRICE and len(years) < 2:
        return prices(d, key, year, n, q, front, month)
    place = re.search(WHERE + r"|[시도군구](?=[은는이가\s?]|$)|(?<=[은한른]\s)동(?=[은는이가\s?]|$)", q)
    if place and not names and re.search(TOP + r"|(?:많|높|적|낮|넓|좁|잘|못)\S*\s*(?:사는\s*)?(?:시도|도시|지역|곳|동네|데)|시도\s*별|지역\s*별|어디", q) and not re.search(rf"언제|(?:어느|무슨)\s*해|{TURN}", q):
        if "시도" in x:
            return ranking(d, key, q, year, data.town, front)
        front += f"{eun(ABOUT[key][1])} 시도로 나눈 값이 없어 전국으로 답합니다. "
    if len(years) > 1:
        return years_apart(d, key, side, min(years), max(years), front)
    if len(names) > 1 and (r := versus(d, key, names, front)):
        return r
    if names and re.search(r"동네|(?:어느|무슨|어떤|[은는한른던])\s*(?:구|동|군)(?=[은는이가에의\s?.!]|$)", q) and "따로" not in front:
        front += f"시와 군, 구까지 나눈 값은 없어 {side} 전체로 답합니다. "
    if key in ("실업률", "고용률", "청년 실업률", "청년 고용률") and x["때"] == "월" and not month and not n and "평균" in q and (r := whole_mean(x, key, side, year, q, today)):
        a = basic(d, key, side, None, None, None, q, "", today)
        return a | {"답": front + r + a["답"]} if a["됨"] else a
    return basic(d, key, side, year, month, n, q, front, today)
