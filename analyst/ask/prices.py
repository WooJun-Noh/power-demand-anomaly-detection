"""「라면값 많이 올랐나?」 「작년보다 전기 요금 오른 거야?」 「요즘 제일 많이 오른 게 뭐야?」에 답한다. 품목 하나하나의 물가다(전체 물가는 figures.py, 휘발유와 경유는 oil.py).

숫자는 facts/stats.py가 KOSIS 통계표(소비자물가조사 품목별 지수)에서 받아 낸 ask/prices.json에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
지수라서 몇 원인지는 모르고 얼마나 올랐는지만 안다. 달마다의 값은 열 해치, 그보다 먼 때는 해마다의 평균으로 본다. 왜 올랐는지와 앞날은 말하지 않는다. 시도마다의 값은 prices_towns.py가 답한다.
"""

import re

from . import prices_towns
from .births import i
from .figures import REBASED
from .money import _bar, _no, _table
from .town import eun

SHEET = "ask/prices.json"
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
CREDIT = "국가데이터처 소비자물가조사 품목별 지수(KOSIS)"
ASKS = ["라면값 많이 올랐나?", "작년보다 전기 요금 오른 거야?", "요즘 제일 많이 오른 먹거리는?", "10년 전보다 외식비 얼마나 올랐어?"]

# (알아듣는 말, 자료의 품목들, 부르는 이름). 위에서부터 보고, 읽은 말은 지운다. 품목 이름 그대로인 것은 아래 plain이 알아듣는다
ALIAS = [
    (r"공공\s*요금", ["전기료", "도시가스", "상수도료", "시내버스료", "도시철도료"], ""),
    (r"김장\s*(?:비용?|값|재료|물가|가격)", ["배추", "무", "고춧가루", "마늘", "파"], ""), (r"생필품|생활\s*용품", ["화장지", "세탁세제", "부엌용세제", "치약", "비누"], ""),
    (r"교통비|교통\s*요금|대중\s*교통\S*", ["시내버스료", "도시철도료", "택시료"], ""),
    (r"전기차\s*충전\s*(?:요금|비용|비|료|값|가격)", ["전기차충전료"], "전기차 충전 요금"), (r"전기\s*(?:요금|료|세|값|비(?![교중율]))", ["전기료"], "전기 요금"),
    (r"(?<!돈)(?:도시\s*)?가스\s*(?:요금|비|료|세|값)", ["도시가스"], "도시가스 요금"), (r"난방비|난방\s*요금", ["도시가스", "지역난방비", "등유"], ""), (r"(?:수도\s*(?:요금|세|료|비)|상수도\S*|물값)", ["상수도료"], "수도 요금"), (r"관리비", ["공동주택관리비"], "아파트 관리비"),
    (r"시외\s*버스|고속\s*버스", ["시외버스료"], "시외버스 요금"), (r"(?:시내\s*|마을\s*)?버스\s*(?:비|요금|값|료)", ["시내버스료"], "시내버스 요금"), (r"(?:지하철|전철|도시\s*철도)\s*(?:비|요금|값|료)?", ["도시철도료"], "지하철 요금"), (r"(?<!평)택시\s*(?:비|요금|값|료)?", ["택시료"], "택시 요금"), (r"(?:(?<!전)기차|열차|KTX|ktx)\s*(?:표\s*)?(?:비|요금|값|료|삯)?", ["열차료"], "기차 요금"),
    (r"국제선\S*(?:\s*항공\S*)?(?:\s*(?:비행기\S*|요금|값))?", ["국제항공료"], ""), (r"국내선\S*(?:\s*항공\S*)?(?:\s*(?:비행기\S*|요금|값))?", ["국내항공료"], ""),
    (r"(?:비행기|항공)\s*(?:표\s*)?(?:값|요금|료|비|권)(?:\s*(?:값|가격))?", ["국제항공료", "국내항공료"], ""), (r"통신비|통신\s*요금|(?:휴대\s*폰|핸드폰|휴대\s*전화|폰)\s*(?:요금|비)", ["휴대전화료"], "휴대전화 요금"), (r"인터넷\s*(?:요금|비)", ["인터넷이용료"], "인터넷 요금"), (r"(?:휴대\s*폰|핸드폰|스마트폰|휴대\s*전화)\s*(?:기기\s*)?", ["휴대전화기"], "휴대전화 기기값"),
    (r"사립\s*대\S*(?:\s*등록금)?", ["사립대학교납입금"], ""), (r"국(?:공)?립\s*대\S*(?:\s*등록금)?", ["국공립대학교납입금"], ""), (r"전문대\S*(?:\s*등록금)?", ["전문대학납입금"], "전문대 등록금"), (r"대학원\S*(?:\s*등록금)?", ["사립대학원납입금", "국공립대학원납입금"], ""),
    (r"(?:대학\s*)?등록금|학비", ["사립대학교납입금", "국공립대학교납입금"], ""), (r"병원비|진료비", ["외래진료비", "입원진료비"], ""), (r"치과\s*(?:비|값|진료비)?", ["치과진료비"], "치과 진료비"),
    (r"(?:자동차|차)\s*보험료?", ["자동차보험료"], "자동차 보험료"), (r"(?:실손|실비)\s*보험료?|보험료", ["보험서비스료"], "보험료"),
    (r"배달비|배달\s*(?:요금|료)|택배비|택배\s*(?:요금|료)", ["배송및배달이용료"], "배달과 택배 요금"), (r"이사\s*(?:비용|비)", ["이삿짐운송료"], "이사 비용"), (r"주차\s*(?:비|요금|료)", ["주차료"], "주차 요금"), (r"세차\s*(?:비|요금|료)?", ["세차료"], "세차 요금"), (r"(?:자동차|차)\s*(?:수리비|정비\s*(?:비|요금))", ["자동차수리비"], "자동차 수리비"), (r"톨비|통행료|하이패스", ["도로통행료"], "도로 통행료"), (r"대리\s*(?:비|운전\S*|요금)", ["대리운전이용료"], "대리운전 요금"),
    (r"(?:영화|극장)\s*(?:표|관람료|티켓|비)?\s*(?:값|가격)?", ["영화관람료"], "영화 관람료"), (r"(?:OTT|ott|넷플릭스|유튜브\s*프리미엄|스트리밍)\S*(?:\s*(?:구독료|요금|비))?", ["스트리밍서비스이용료"], "스트리밍 이용료"), (r"구독료", ["스트리밍서비스이용료", "소프트웨어구독료", "온라인쇼핑구독료"], ""),
    (r"헬스장?\s*(?:비|요금|값|가격)?|피티\s*(?:비|값)", ["헬스클럽이용료"], "헬스장 이용료"), (r"골프장?\s*(?:비|요금|값|가격)?", ["골프장이용료"], "골프장 이용료"), (r"노래방\s*(?:비|요금|값)?", ["노래방이용료"], "노래방 이용료"), (r"(?:PC|피씨|피시)\s*방\s*(?:비|요금|값)?", ["PC방이용료"], "PC방 이용료"), (r"호텔\s*(?:비|요금|값|숙박\S*)?|숙박비", ["호텔숙박료"], "호텔 숙박료"), (r"모텔\s*(?:비|요금|값)?", ["모텔숙박료"], "모텔 숙박료"),
    (r"목욕\s*(?:비|값|탕\S*)|사우나\s*(?:비|값|요금)?", ["목욕료"], "목욕 요금"), (r"미용실\s*(?:비|비용|요금|값|가격)?|미용비|파마\s*(?:비|값)?|머리\s*(?:하는|자르는)\s*(?:값|비용|가격)|커트\s*(?:비|값)?|이발\s*(?:비|값)?", ["미용료"], "미용실 요금"), (r"세탁\s*(?:비|소)\s*(?:값|요금)?", ["세탁료"], "세탁 요금"), (r"산후\s*조리원\s*(?:비|비용|값|요금)?", ["산후조리원이용료"], "산후조리원 이용료"), (r"장례\s*(?:비|비용)", ["장례비"], "장례 비용"), (r"간병비", ["간병서비스료"], "간병비"),
    (r"부동산\s*(?:중개\s*)?(?:수수료|복비)|복비|중개\s*수수료", ["부동산중개수수료"], "부동산 중개수수료"), (r"쓰레기\s*봉투\S*|종량제\s*봉투\S*", ["쓰레기봉투료"], "쓰레기봉투값"),
    (r"떡국\S*(?:\s*재료\S*)?(?:\s*(?:값|가격))?", ["떡", "국산쇠고기", "달걀"], ""), (r"짜장면?|자장면", ["자장면"], "짜장면값"), (r"계란|달걀", ["달걀"], "달걀값"), (r"수입\s*(?:소고기|쇠고기)", ["수입쇠고기"], "수입 소고기값"), (r"한우|소고기|쇠고기", ["국산쇠고기"], "국산 소고기값"), (r"수입\s*돼지고기", ["수입돼지고기"], "수입 돼지고기값"), (r"삼겹살", ["국산돼지고기", "삼겹살(외식)"], ""), (r"돼지\s*고기|한돈", ["국산돼지고기"], "국산 돼지고기값"), (r"(?:생)?닭(?:고기)?(?=\s*(?:값|가격)|\s|[은이도]\s)", ["닭고기"], "닭고기값"), (r"돼지\s*갈비", ["돼지갈비(외식)"], "식당 돼지갈비값"),
    (r"커피(?=[^?]*(?:원두|믹스|봉지))|원두|커피\s*믹스|믹스\s*커피", ["커피"], "커피 원두와 믹스값"), (r"(?:카페\s*)?(?:커피|아메리카노|라떼|라테)", ["커피(외식)"], "카페 커피값"), (r"(?:식당|술집)\s*소주", ["소주(외식)"], "식당 소주값"), (r"(?:식당|술집|생)\s*맥주", ["맥주(외식)"], "식당 맥주값"), (r"술값|술\s*가격", ["소주", "맥주", "소주(외식)", "맥주(외식)"], ""),
    (r"(?:생선\s*)?(?<![가-힣])회(?=\s*(?:값|가격)|\s*한\s*접시)", ["생선회(외식)"], "생선회값"), (r"초밥|스시", ["생선초밥"], "초밥값"), (r"돈까스|돈카츠|돈가스", ["돈가스"], "돈가스값"), (r"파스타(?!\s*면)|스파게티", ["스파게티"], "파스타값"), (r"백반|찌개", ["찌개백반"], "찌개백반값"), (r"구내\s*식당\S*|학식", ["구내식당식사비"], "구내식당 밥값"), (r"편의점\s*도시락|도시락", ["편의점도시락"], "편의점 도시락값"), (r"떡볶이|떡뽁이|떡볶기", ["떡볶이"], "떡볶이값"),
    (r"외식비|외식\s*(?:물가|가격|값|메뉴)|밥값|밥\s*사\s*먹\S*|점심\s*(?:값|비용?|가격)|점심값|식당\s*(?:밥값|음식값|가격|물가)|음식\s*값|음식값|배달\s*음식(?:값|\s*가격)?|외식(?=[^가-힣]|[은이가도을])", ["외식"], "외식비"),
    (r"과일", ["(농산물)과실"], "과일값"), (r"채소|야채", ["(농산물)채소"], "채소값"), (r"(?<![가-힣])고깃?(?:값|\s*(?:값|가격))|축산물|정육", ["축산물"], "고기값"), (r"생선|수산물|해산물", ["수산물"], "수산물값"), (r"곡물|잡곡", ["(농산물)곡물"], "곡물값"), (r"농산물|농축수산물|농수산물|신선\s*식품", ["농축수산물"], "농축수산물값"), (r"가공\s*식품|인스턴트", ["가공식품"], "가공식품값"), (r"과자", ["스낵과자", "비스킷"], ""), (r"(?:반찬|김치)\s*(?:값|가격)", ["김치", "밑반찬"], ""), (r"소주", ["소주"], "소주값"),
    (r"옷\s*(?:값|가격)|의류|(?<![가-힣])옷(?=[은이도\s])", ["섬유제품"], "옷값"), (r"(?<![가-힣])약\s*(?:값|가격)|의약품", ["의약품"], "약값"), (r"화장품", ["화장품"], "화장품값"), (r"책\s*(?:값|가격)|도서\s*(?:값|가격)|책값", ["서적"], "책값"), (r"신문\s*(?:값|구독료)", ["신문및정기간행물"], "신문값"), (r"기저귀", ["종이기저귀"], "기저귀값"), (r"분유", ["분유"], "분유값"), (r"휴지|화장지", ["화장지"], "화장지값"), (r"세제", ["세탁세제"], "세탁세제값"), (r"담배|담뱃?값", ["담배"], "담뱃값"),
    (r"수입\s*차", ["수입승용차"], "수입차값"), (r"전기\s*차\s*(?=값|가격)|전기차값", ["전기승용차"], "전기차값"), (r"(?:자동차|승용차|새\s*차|신차|(?<![가-힣])차)\s*(?:값|가격)", ["중형승용차", "소형승용차", "RV승용차"], ""), (r"가전(?:\s*제품)?|전자\s*제품", ["냉장고", "세탁기", "에어컨", "TV", "컴퓨터", "휴대전화기"], ""), (r"노트북|컴퓨터|피시|(?<![가-힣])PC(?!\s*방)", ["컴퓨터"], "컴퓨터값"), (r"티브이|텔레비전|(?<![A-Za-z])TV", ["TV"], "TV값"), (r"LPG|엘피지", ["자동차용LPG"], "자동차용 LPG값"),
    (r"햄(?=\s*(?:값|가격|이|은))|스팸|베이컨", ["햄및베이컨"], "햄과 베이컨값"), (r"참치\s*캔|참치캔|통조림", ["수산물통조림"], "생선 통조림값"), (r"요구르트|요거트", ["발효유"], "요구르트값"), (r"음료수?|콜라|사이다", ["탄산음료"], "탄산음료값"), (r"귤(?!현)|감귤", ["귤"], "귤값"), (r"멸치", ["마른멸치"], "마른멸치값"), (r"영유아\s*학원|유아\s*학원", ["영유아강습료"], "영유아 강습료"), (r"애완\S*|반려\s*동물|강아지\s*사료|사료", ["반려동물용품"], "반려동물 용품값"),
]
GROUP = {"총지수": "전체 물가", "농축수산물": "농축수산물", "공업제품": "공업제품", "공공서비스": "공공서비스 요금", "개인서비스": "개인서비스 요금", "내구재": "내구재", "석유류": "석유류"}
BARE = r"(?:사립대학교|국공립대학교)납입금"
NICE = {"외식": "외식비", "휴대전화료": "휴대전화 요금", "전기료": "전기 요금", "도시가스": "도시가스 요금", "상수도료": "수도 요금", "시내버스료": "시내버스 요금", "도시철도료": "지하철 요금", "택시료": "택시 요금", "사립대학교납입금": "사립대 등록금", "국공립대학교납입금": "국공립대 등록금", "커피": "커피 원두와 믹스값", "커피(외식)": "카페 커피값", "스트리밍서비스이용료": "스트리밍 이용료", "소프트웨어구독료": "소프트웨어 구독료", "온라인쇼핑구독료": "온라인쇼핑 구독료", "국산쇠고기": "국산 소고기값", "수입쇠고기": "수입 소고기값", "국산돼지고기": "국산 돼지고기값",
        "국제항공료": "국제선 항공료", "국내항공료": "국내선 항공료", "외래진료비": "외래 진료비", "입원진료비": "입원 진료비", "배송및배달이용료": "배달과 택배 요금", "햄및베이컨": "햄과 베이컨값", "신문및정기간행물": "신문과 잡지값", "자장면": "짜장면값", "휴대전화기": "휴대전화 기기값", "사립대학원납입금": "사립 대학원 등록금", "국공립대학원납입금": "국공립 대학원 등록금"}
CHANGE = r"올[랐라르]|오르|오른|올릴|인상|내[렸려린리]|인하|떨어|싸졌|싸진|비싸|비싼|비쌌|뛰었|뛴|변했|변한|변화|바뀌|추이|추세|상승|하락|부담|그대로|저렴|(?:작년|지난해|전년|전)\s*(?:보다|대비|이랑|하고)|\d+\s*년\s*전|비교"
PRICE = r"값|가격|요금|물가|비용|(?<=[가-힣])[비료](?=[가는은도를이\s?.!]|$)|얼마"
NOT = (r"(?:지하철|전철)\s*역|역세권|도매|SMP|smp|주가|주식|배당|매출|영업\s*이익|창업|차리|차려|개업|폐업|가게|경쟁|몇\s*(?:곳|개|명|대|군데|집)|(?:음식점|식당|카페|치킨집|미용실|병원|약국|학원|헬스장|편의점|노래방|호텔)\S*\s*(?:제일\s*|가장\s*)?(?:많|적|몇)|수출|수입액|생산량|소비량|칼로리|맛집|추천|레시피|"
       r"누진|절약|아끼|아낄|줄이는|계산|kWh|kwh|킬로와트|에어컨\s*(?:틀|켜|몇|하루|전기)|태양광|시간대|몇\s*시|월급|연봉|최저\s*임금|시급|집값|아파트\s*(?:값|가격|시세|매매)|전세|월세|땅값|(?<!소)금값|(?<![가-힣])금\s*(?:값|시세)|은값|비트코인|코인|환율|휘발유|경유|기름\s*값|기름값|유가|주유소|지원금|보조금|바우처|감면|할인")
ONE = {"무", "파", "배", "밤", "감", "게", "굴", "김", "떡", "차", "죽", "껌", "꿀", "컵", "솥", "쌀", "콩", "빵", "귤", "잼", "약주", "조기", "가지", "의자", "모자", "식기", "바다", "양주", "생강", "호박", "안경", "조개", "전구", "우산", "가방", "지갑", "비누", "전세", "월세", "집세", "소금", "공업제품", "스프", "파이", "카레", "식초"}  # 다른 낱말에 묻히기 쉬워 바로 뒤에 「값」 「가격」이 와야 품목으로 본다
SKIP = {"전세", "월세", "집세", "휘발유", "경유", "총지수", "공업제품", "공공서비스", "개인서비스", "외식제외개인서비스", "기타 공업제품", "(농산물)기타농산물", "내구재", "석유류", "전기 · 수도 · 가스"}
SETS = [  # (순위를 물을 때 말한 범위, 분류번호의 앞자리들, 부르는 이름)
    (r"과일", ("A03",), "과일"), (r"채소|야채", ("A02",), "채소"), (r"고기|축산", ("A05",), "축산물"), (r"수산물|생선|해산물", ("A06",), "수산물"), (r"외식|식당|메뉴|사\s*먹", ("F01",), "외식 메뉴"), (r"가공\s*식품|과자|간식", ("B01",), "가공식품"),
    (r"농산물|농축", ("A",), "농축수산물"), (r"먹거리|먹을|음식|식품|식료품|장바구니|반찬|마트|장\s*(?:보|볼)|식재료", ("A", "B01"), "먹거리"), (r"옷|의류", ("B03",), "옷과 침구"), (r"약", ("B06",), "의약품"), (r"공공\s*(?:요금|서비스)", ("C", "E"), "공공요금과 공공서비스"), (r"가전|전자\s*제품", ("B02E03", "B02H"), "가전과 전자제품"),
    (r"서비스|요금", ("C", "E", "F02"), "요금과 서비스"), (r"생필품|생활\s*용품", ("B09E", "B09F", "B09L"), "생활용품"), (r"", ("A", "B", "C", "E", "F"), "")]
BILL = r"(?:전기|가스|난방|수도)\s*(?:요금|료|세|값|비(?![교중율]))|관리비|주차|등록금"  # 저마다 내는 돈이 다르거나 곳마다 달라, 올랐는지를 물었을 때만 답한다
FOOD = next(p for _, p, w in SETS if w == "먹거리")
RANK = r"(?:뭐|무엇|뭔|무슨|어떤|어느|품목|물건|제품|상품|메뉴|순위|순서|것|게|거|먹거리|과일|채소|야채|음식|식료품|서비스|요금|생필품)"


def pct(v):
    return f"{abs(v):.1f}%"


def sign(x):
    return f"{x:+.1f}%" if x else "0.0%"


def moved(a, b, tail="올랐습니다", down="내렸습니다"):
    """b에서 a로."""
    g = round((a / b - 1) * 100, 1)
    return f"{pct(g)} {tail if g > 0 else down}" if g else ""


def month(t):
    return f"{t[:4]}년 {int(t[4:])}월"


def back(t, n):
    y, m = divmod(int(t[:4]) * 12 + int(t[4:]) - 1 - n, 12)
    return f"{y}{m + 1:02d}"


def nice(k, called=""):
    """「라면」을 「라면값」으로, 「주차료」는 그대로."""
    if called:
        return called
    if k in NICE or k in GROUP:
        return NICE.get(k) or GROUP[k]
    base = re.sub(r"^\(농산물\)", "", k)
    if base.endswith("(외식)"):
        return f"식당 {base[:-4]}값"
    return base if re.search(r"(?:료|비|납입금)$", base) and base not in ("화장지", "자동차용품") else base + "값"


class Sheet:
    def __init__(self, d):
        self.at, self.months, self.years = d["값"], d["달"], d["해"]

    def m(self, k):
        return {t: v for t, v in zip(self.months, self.at[k][1]) if v is not None}

    def y(self, k):
        return {t: v for t, v in zip(self.years, self.at[k][2]) if v is not None}


def named(q, at):
    """질문이 말한 품목들 [(품목, 부르는 이름)]."""
    rest, got = q, []
    for pat, ks, called in ALIAS:
        if m := re.search(pat, rest):
            got += [(m.start(), n, k, called) for n, k in enumerate(ks) if k in at]
            rest = re.sub(pat, lambda x: "※" * len(x[0]), rest)
    names = {k: re.sub(r"^\(농산물\)|\(외식\)$", "", k) for k in at if k not in SKIP and len(at[k][0]) > 3}
    for k in sorted(names, key=lambda k: (-len(names[k]), k.endswith(")"))):
        w = re.escape(names[k])
        w = re.sub(r"(?:이용료|관람료|수리비|료)$", lambda x: rf"\s*(?:{x[0]}|요금|비용|비|값)", w) if len(names[k]) > 3 else w
        end = r"(?=\s*(?:값|가격))" if names[k] in ONE or len(names[k]) == 1 else r"(?=\s|$|[은는이가도을를과와랑이하의,?.!·]|값|가격|물가|요금|비용|비[가는\s?])"
        if m := re.search(rf"(?<![가-힣]){w}{end}", rest):
            got.append((m.start(), 0, k, ""))
            rest = rest[:m.start()] + "※" * len(m[0]) + rest[m.end():]
    return list({k: (k, called) for _, _, k, called in sorted(got)}.values())


def out(text, read, lines=(), charts=(), asks=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [REBASED, f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def draw(title, series, yearly=False):
    xs = sorted(set().union(*(s for _, s in series)))
    return {"꼴": "선", "제목": title, "단위": "", "x": [f"{t}-01-01" if yearly else f"{t[:4]}-{t[4:]}-01" for t in xs], "값": [{"이름": n, "y": [s.get(t) for t in xs]} for n, s in series]}


def span(s, k, n):
    """n년 사이의 변화 (지금 값, 그때 값, 지금을 부르는 말, 해마다의 평균인지). 없으면 None. 열 해가 넘으면 해마다의 평균끼리."""
    m = s.m(k)
    last = max(m)
    if (t := back(last, 12 * n)) in m:
        return m[last], m[t], month(last), False
    y = s.y(k)
    end = max(y) if y else ""
    return (y[end], y[str(int(end) - n)], f"{end}년", True) if y and str(int(end) - n) in y else None


def ranking(q, s, n, front, side="", towns=None):
    """품목을 줄 세운다. side는 시도(towns는 그 표)."""
    low = bool(re.search(r"내[렸려린리]|떨어|싸[졌진]|하락", q)) and not re.search(r"비싸[졌진]", q)
    prefix, label = next((p, w) for pat, p, w in SETS if re.search(pat, q))
    v, last, near = [], max(s.months), f"{side}에서 " if side else ""
    for k, (code, *_) in s.at.items():
        if len(code) > 3 and k not in SKIP - {"휘발유", "경유"} and code.startswith(prefix):
            a = s.m(k)
            if side:
                x = towns["값"].get(k, [[None] * 17] * 3)[(1, 5, 10).index(n)][towns["시도"].index(side)]
                v += [(k, x)] if x is not None else []
            elif last in a and (t := back(last, 12 * n)) in a:
                v.append((k, round((a[last] / a[t] - 1) * 100, 1)))
    if len(v) < 3:
        return _no(f"품목마다의 값은 {month(min(s.months))}부터 있어 그만큼 먼 때와는 비교하지 못합니다.") | {"예시": ASKS}
    v.sort(key=lambda r: r[1], reverse=not low)
    if low and v[0][1] >= 0:
        return out(front + f"{month(last)}에 {near}{n}년 전보다 내린 {label or '품목'}은 없습니다. 가장 적게 오른 것은 {nice(v[0][0])}({v[0][1]:+.1f}%)입니다. ", f"{label or '품목'} 물가 순위")
    word = "내린" if low else "오른"
    text = f"{month(last)} {near or '물가에서 '}{n}년 전보다 가장 많이 {word} {label or '품목'}{eun('목' if not label else label)[-1]} {nice(v[0][0])}으로, {pct(v[0][1])} {'내렸' if low else '올랐'}습니다. ".replace("요금으로", "요금으로").replace("비으로", "비로").replace("료으로", "료로")
    text += f"그다음은 {', '.join(f'{nice(k)}({x:+.1f}%)' for k, x in v[1:5])}입니다. "
    up, down = sum(x > 0 for _, x in v), sum(x < 0 for _, x in v)
    text += f"{'모두 ' if not label else ''}{len(v)}개 품목 가운데 {up}개가 올랐고, {down}개가 내렸습니다. " if up and down else f"{len(v)}개 품목이 모두 {'올랐' if up == len(v) else '오르지 않았'}습니다. " if up in (0, len(v)) else f"{len(v)}개 품목 가운데 {up}개가 올랐습니다. "
    a = s.m("총지수")
    text += f"같은 기간 {side}의 전체 물가는 {prices_towns.change(towns['값']['총지수'][(1, 5, 10).index(n)][towns['시도'].index(side)])}. " if side else f"같은 기간 전체 물가는 {moved(a[last], a[back(last, 12 * n)]) or '거의 그대로입니다'}. "
    if prefix[0].startswith("A") or not label:
        text += "과일과 채소는 그해 농사에 따라 크게 오르내립니다. "
    return out(front + text, f"{near}{n}년 사이 가장 많이 {word} {label or '품목'}", _table(["품목", f"{n}년 전보다"], [(nice(k), f"{x:+.1f}%") for k, x in v[:30]]), [_bar(f"{n}년 사이 가장 많이 {word} {label or '품목'}", "%", [(nice(k), x) for k, x in v[:10]])],
               ["라면값 많이 올랐나?", "요즘 제일 많이 오른 외식 메뉴는?", "제일 많이 내린 과일은?"])


def versus(s, ks, n, front):
    got = [(k, nice(k, c), span(s, k, n)) for k, c in ks]
    got = [(k, w, g) for k, w, g in got if g]
    if len(got) < 2:
        return None
    rows = sorted(((w, round((g[0] / g[1] - 1) * 100, 1)) for _, w, g in got), key=lambda r: -r[1])
    when = got[0][2][2]
    a = span(s, "총지수", n)
    if len(rows) == 2 and rows[0][1] != rows[1][1]:
        (a1, x1), (a2, x2) = rows
        text = f"{when} 물가에서 {n}년 전보다 {i(a1)} {'더 많이 올랐' if x1 > 0 and x2 > 0 else '더 적게 내렸' if x1 < 0 else '올랐' if x1 > 0 else '그대로였'}습니다. {eun(a1)} {sign(x1)}, {eun(a2)} {sign(x2)}입니다. "
    else:
        up, same, down = ([r for r in rows if f(r[1])] for f in (lambda x: x > 0, lambda x: x == 0, lambda x: x < 0))
        said = lambda r: ", ".join(f"{eun(w)} {pct(x)}" for w, x in r)  # noqa: E731
        text = f"{when} 물가에서 {n}년 전보다 " + " ".join(x for x in (f"{said(up)} 올랐습니다." if up else "", f"{eun(', '.join(w for w, _ in same))} 그대로입니다." if same else "", f"{said(down)} 내렸습니다." if down else "") if x) + " "
    text += f"같은 기간 전체 물가는 {moved(a[0], a[1]) or '거의 그대로입니다'}. "
    far = [(w, span(s, k, 10)) for k, w, _ in got]
    if n != 10 and all(g for _, g in far):
        text += f"10년 전보다는 {', '.join(f'{w} {(g[0] / g[1] - 1) * 100:+.1f}%' for w, g in far)}입니다. "
    yearly = got[0][2][3]
    get = s.y if yearly else s.m
    return out(front + text, f"{', '.join(w for _, w, _ in got)} 비교", _table(["품목", "1년 전보다", "5년 전보다", "10년 전보다"], [(w, *(f"{(g[0] / g[1] - 1) * 100:+.1f}%" if (g := span(s, k, y)) else "-" for y in (1, 5, 10))) for k, w, _ in got]), [draw("물가지수(2025년 평균=100)", [(w, get(k)) for k, w, _ in got], yearly)])


def one(q, s, k, called, n, year, mon, front, inside=None):
    m, y, w = s.m(k), s.y(k), nice(k, called)
    last, all_ = max(m), s.m("총지수")
    fresh = s.at[k][0].startswith("A")
    rise = {t: round((v / m[back(t, 12)] - 1) * 100, 1) for t, v in m.items() if back(t, 12) in m}
    since = year and not mon and re.search(rf"{year}\s*년?\s*(?:도\s*)?(?:보다|대비|이후|부터|에\s*비해|이랑|하고|와)", q)
    if since and str(year) in y:
        a = s.y("총지수")
        text = f"{month(last)} {eun(w)} {year}년 평균보다 {moved(m[last], y[str(year)]) or '거의 그대로입니다'}. 같은 기간 전체 물가는 {moved(all_[last], a[str(year)])}. "
        text += f"1년 전보다는 {moved(m[last], m[back(last, 12)]) or '거의 그대로입니다'}. " if back(last, 12) in m else ""
    elif year and mon:
        t = f"{year}{mon:02d}"
        if t not in rise:
            return _no(f"달마다의 {eun(w)} {month(min(rise)) if rise else month(min(m))}부터 {month(last)}까지 답할 수 있습니다.") | {"예시": ASKS}
        text = f"{month(t)} {eun(w)} 1년 전보다 {moved(m[t], m[back(t, 12)]) or '거의 그대로였습니다'}. "
        text += f"그 뒤로 {month(last)}까지는 {moved(m[last], m[t]) or '거의 그대로입니다'}. " if t != last and not fresh else ""
    elif year:
        t = str(year)
        if t not in y:
            return _no(f"{eun(w)} {min(y or m)[:4]}년부터 {max(y or m)[:4]}년까지 해마다의 값이 있습니다.") | {"예시": ASKS}
        p = str(year - 1)
        text = f"{t}년 {eun(w)} 한 해 평균으로 {p}년보다 {moved(y[t], y[p]) or '거의 그대로였습니다'}. " if p in y else ""
        text += f"{month(last)} 값은 {t}년 평균보다 {pct((m[last] / y[t] - 1) * 100)} {'높' if m[last] > y[t] else '낮'}습니다. " if s.at[k][0][:3] not in ("A02", "A03") else ""
        a = s.y("총지수")
        text += f"{t}년 전체 물가는 {moved(a[t], a[p])}. " if p in y and p in a and moved(a[t], a[p]) else ""
    else:
        g = span(s, k, n)
        if not g and n > 1 and span(s, k, 1):
            front, n = front + f"{eun(w)} {min(m)[:4]}년부터 조사한 품목이라 1년 전과 비교해 답합니다. " if min(y or m)[:4] > str(int(last[:4]) - n) else front + f"{n}년 전 값은 없어 1년 전과 비교해 답합니다. ", 1
            g = span(s, k, 1)
        if not g and n == 1:
            return out(front + f"{eun(w)} 새로 조사하기 시작한 품목이라 1년 전과 비교할 값이 없습니다. ", w) if m else None
        if not g:
            return _no(f"{eun(w)} {min(y or m)[:4]}년부터 값이 있어 {n}년 전과는 비교하지 못합니다.") | {"예시": ASKS}
        a = span(s, "총지수", n)
        how = moved(g[0], g[1])
        text = f"{g[2]} {eun(w)} {n}년 전보다 {how}. " if how else f"{g[2]} {eun(w)} {n}년 전과 같습니다. "
        big, whole = round((g[0] / g[1] - 1) * 100, 1), round((a[0] / a[1] - 1) * 100, 1)
        text += f"같은 기간 전체 물가는 {pct(whole)} {'올라' if whole > 0 else '내려'}, {i(w)} {'더 많이 오른' if big > whole else '덜 오른' if big > 0 else '전체와 달리 내린' if big < 0 else '덜 오른'} 편입니다. " if big and abs(big - whole) >= .3 else f"같은 기간 전체 물가는 {pct(whole)} {'올랐' if whole > 0 else '내렸'}습니다. " if not big and whole else f"같은 기간 전체 물가도 비슷하게 {pct(whole)} 올랐습니다. " if whole > 0 else ""
        text += "열 해가 넘는 때는 한 해 평균끼리 비교했습니다. " if g[3] else ""
        others = [(x, span(s, k, x)) for x in ((1, 5, 10) if n not in (1, 5, 10) else (5, 10) if n == 1 else (1, 10) if n == 5 else (1, 5))]
        others = [(x, o) for x, o in others if o and not o[3]]
        text += " ".join(f"{x}년 전보다는 {moved(o[0], o[1]) or '거의 그대로입니다'}." for x, o in others) + " "
        if re.search(r"지난\s*달|저번\s*달|한\s*달|전월|요즘|최근|요새", q) and (b := m.get(back(last, 1))) and n == 1:
            text += f"한 달 전보다는 {moved(m[last], b) or '그대로입니다'}. "
    if re.search(r"언제|역대|최고|최저|(?:제일|가장)\s*(?:비싸|비싼|비쌌|쌌|싼|많이)", q) or (fresh and not year):
        if inside and str(inside) == str(int(last[:4]) + 1):  # 1월에 물은 올해. 값은 다음 달에 나온다
            inside -= 1
            front += f"올해 값은 아직 나오지 않아 {inside}년으로 답합니다. "
        within = {t: v for t, v in m.items() if t[:4] == str(inside)} if inside and re.search(r"(?:제일|가장|최고|최저)[^?]*(?:때|달(?!라)|언제)|언제[^?]*(?:제일|가장)", q) else {}
        hi, lo = max(m, key=m.get), min(m, key=m.get)
        peak = f"{month(min(m))}부터 보면 가장 비쌌던 때는 {month(hi)}, 가장 쌌던 때는 {month(lo)}입니다. " if hi != last else f"{month(min(m))}부터 보면 {month(last)}이 가장 비쌉니다. "
        if re.search(r"언제|역대", q) and re.search(r"많이|크게", q) and rise:
            t = max(rise, key=rise.get)
            peak = f"{i(w)} 가장 가파르게 오른 때는 {month(t)}로, 한 해 사이 {rise[t]:.1f}% 올랐습니다. "
        elif re.search(r"언제", q) and not fresh and not re.search(r"제일|가장|역대", q):  # 「버스비 언제 올랐어?」
            down = bool(re.search(r"내[렸려린리]|떨어|인하", q))
            c = {t: v for t, v in m.items() if k != "전기료" or t[4:] not in ("07", "08")}  # 전기 요금은 7월과 8월에만 내려갔다가 돌아온다
            jumps = [(t, x) for t in sorted(m) if (p := next((x for x in (back(t, 1), back(t, 3)) if x in c), None)) and t in c and abs(x := round((m[t] / m[p] - 1) * 100, 1)) >= 1 and (x < 0) == down]
            peak = (f"{i(w)} 한 달 사이 1% 넘게 {'내린' if down else '오른'} 가장 최근 때는 {month(jumps[-1][0])}로, {pct(jumps[-1][1])} {'내렸' if down else '올랐'}습니다. " + (f"그 전에는 {', '.join(f'{month(t)}({x:+.1f}%)' for t, x in jumps[:-1][-3:][::-1])}입니다. " if jumps[1:] else "")
                    if jumps else f"{month(min(m))}부터 보면 {i(w)} 한 달 사이 1% 넘게 {'내린' if down else '오른'} 때는 없습니다. ")
            peak += "여름에만 싸지는 7월과 8월은 빼고 봤습니다. " if k == "전기료" else ""
        if len(within) > 2:  # 「올해 배추값 언제 제일 비쌌어」에 2016년부터의 최고로 답하던 것
            hi, lo = max(within, key=within.get), min(within, key=within.get)
            first, second = ("쌌던", "비쌌던") if re.search(r"(?<!비)(?:싼|쌌|싸)|최저", q) else ("비쌌던", "쌌던")
            peak = f"{inside}년에 {i(w)} 가장 {first} 달은 {month(hi if first == '비쌌던' else lo)}, 가장 {second} 달은 {month(lo if first == '비쌌던' else hi)}입니다. 달마다 조사한 물가지수로 비교했고, {month(max(within))}까지의 값입니다. "
        text = peak + text if re.search(r"언제|역대", q) or len(within) > 2 else text + peak
    if fresh:
        text += "그해 농사와 철에 따라 크게 오르내리는 품목입니다. " if s.at[k][0][:3] in ("A02", "A03") else ""
    if k == "전기료":
        text += "집마다 내는 돈은 쓴 양에 따라 다릅니다. "
    far = not year and n > 10 or (year and str(year) < min(m)[:4])
    ser = (s.y(k), s.y("총지수")) if far else (m, all_)
    lines = _table(["해", "한 해 전보다"], [(f"{t}년", f"{(y[t] / y[p] - 1) * 100:+.1f}%") for t in sorted(y, reverse=True) if (p := str(int(t) - 1)) in y]) if far else _table(["달", "1년 전보다"], [(month(t), f"{rise[t]:+.1f}%") for t in sorted(rise, reverse=True)[:36]])
    return out(front + text, f"{i(w)} 얼마나 올랐는지", lines, [draw(f"{w}과 전체 물가(2025년 평균=100)".replace("료과", "료와").replace("비과", "비와"), [(w, ser[0]), ("전체 물가", ser[1])], far)])


def overall(q, data, today):
    """「부산 물가 올랐어?」 「물가 제일 많이 오른 지역」. 지역을 말하지 않았으면 None(전국은 figures.py가 답한다)."""
    names, small, top = prices_towns.place(q, data)
    if not (names or top) or re.search(r"생활\s*물가|장바구니|체감|밥상|(?<!\d)(?:19|20)\d\d(?!\d)|언제|주가|환율|금리|나라|세계", q) or re.search(NOT, re.sub(r"전세\S*", "", q)):
        return None
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    d, whole = data.live.get(prices_towns.SHEET), data.live.get(SHEET)
    n = span_of(q)
    if not d or not whole or m and int(m[1]) != int(d["달"][-1][4:]) or n not in (1, 5, 10):
        return None
    return prices_towns.reply(q, d, Sheet(whole), [], n, names, small, top, ahead(q))


def span_of(q):
    n = re.search(r"(?<!\d)(\d{1,2}|십|오|이십|삼십)\s*년\s*(?:간|동안|사이|새|전|치|만에)", q)
    return {"십": 10, "오": 5, "이십": 20, "삼십": 30}.get(n[1]) or max(int(n[1]), 1) if n else 1


def ahead(q):
    front = ""
    if re.search(r"내년|앞으로|예상|예측|전망|(?:오를|내릴|떨어질|비싸질|싸질|인상될|인상할|오르|내리)\S*까|(?:오르|내리)려나", q):
        front += "앞날의 물가는 예상하지 않아 지금까지의 값으로 답합니다. "
    if re.search(r"왜|이유|원인|까닭|때문", q):
        front += "왜 그런지는 이 자료로 알 수 없어 얼마나 변했는지로 답합니다. "
    return front


def reply(q, data, today):
    if data.live is not None and re.search(prices_towns.ALL, q) and not re.search(rf"외식|식품|{WORDS}|요금|농산|축산|수산|과일|채소|공공|서비스|품목|먹거리|제품|물건", q) and (r := overall(q, data, today)):
        return r
    if data.live is None or re.search(NOT, q) or not re.search(rf"{CHANGE}|{PRICE}", q):
        return None
    if re.search(r"(?<![가-힣])등유|(?i:lpg)|엘피지", q) and not re.search(CHANGE, q):  # 지금 몇 원인지는 주유소 값이 안다(oil.py). 「몇 원인지는 자료에 없어」라고 하던 것
        return None
    top = re.search(r"제일|가장|젤|순위|1위|상위|많이", q) and re.search(r"올[랐라]|오르|오른|내[렸려린리]|떨어|비싸[졌진]|싸[졌진]|상승|하락|뛴", q)
    top = top or re.search(r"(?:뭐가|뭐뭐|무엇이|어떤\s*(?:게|것|품목|물건))\s*(?:많이\s*)?(?:올[랐라]|오른|내[렸린]|비싸졌|싸졌)", q)
    group = re.search(r"물가|값|가격|품목|물건|먹거리|식료품|식품|과일|채소|야채|외식|메뉴|생필품|공공\s*요금|장바구니|음식|가전|생활\s*용품", q)
    which = re.search(rf"(?:오른|내린|떨어진|비싸진|싸진|뛴|상승한|하락한)\s*(?:(?!해|때|날|달|곳|동네|지역|이유|회사|종목)[가-힣]*\s*)?(?:{RANK}|$|[?])|(?:뭐|무엇|뭔|무슨|어떤|어느)\S*(?:\s*(?:물건|품목|제품|음식|먹거리|과일|채소|야채|메뉴|식품|요금|게|것|거)\S*)?\s*(?:(?:요즘|올해|최근|값\S*|가격\S*)\s*)*(?:제일|가장|젤|많이|더)|(?:뭐가|뭐뭐|무엇이)\s*(?:많이\s*)?(?:올[랐라]|내[렸린]|비싸졌|싸졌)|품목|순위", q)
    dear = re.search(r"(?:제일|가장|젤)\s*(?:비싼|싼|저렴한)", q) and re.search(r"메뉴|음식|과일|채소|야채|식품|품목|물건", q)
    lead = bool(((top and which) or dear) and group and not re.search(r"(?:어느|무슨|[은른던])\s*(?:해|때|달)(?=[는가은\s?.!]|$)|언제|나라|도시|시도|지역|동네|회사|종목|주식", q))
    if not lead and not re.search(r"[가-힣A-Za-z]", re.sub(rf"{CHANGE}|{PRICE}|물가|소비자", "", q)):
        return None
    d = None
    if not lead:  # 품목을 말했는지는 이름표만으로 먼저 본다. 아니면 큰 파일을 받지 않는다
        if not any(re.search(pat, q) for pat, _, _ in ALIAS) and not re.search(WORDS, q):
            return None
    if re.search(BILL, q) and not lead and (not re.search(CHANGE.replace("|비교", ""), q) and not re.search(r"언제", q) or re.search(r"내일|모레|글피|오늘|지금|시간|밤|새벽|저녁|낮|주말|언제\s*(?:싸|써|쓰)|나[오와왔올온]", re.sub(r"(?:내일|지금|오늘)(?=[^?]*(?:오를|올랐|인상))", "", q))):  # 얼마가 나올지나 어디가 싼지, 도매가격을 물은 것이다
        return None
    if re.search(r"[가-힣]{2,}대(?:학교)?\s*등록금", q) and not re.search(r"(?:사립|국립|공립|전문|의)\s*대(?:학교)?\s*등록금", q):  # 「인하대 등록금」. 대학마다의 값은 없다
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT) | {"예시": ASKS}
    s = Sheet(d)
    n, front = span_of(q), ahead(q)
    names, small, where = prices_towns.place(q, data)
    towns = None
    if names or where:
        towns = data.live.get(prices_towns.SHEET)
        if not towns or n not in (1, 5, 10) or re.search(r"(?<!\d)(?:19|20)\d\d(?!\d)|언제|역대|재작년|(?<!\d)(?:1[0-2]|[1-9])\s*월|지난\s*달|한\s*달", q) or re.search(r"작년|지난해", q) and not re.search(r"(?:작년|지난해)\s*(?:보다|대비|이랑|하고|에\s*비해|과|와)", q):
            front += "시도마다의 값은 1년, 5년, 10년 전과 비교한 것만 있어 전국 값으로 답합니다. " if names else ""
            towns = None
    ks = named(q, d["값"])
    if dear:
        front += "몇 원인지는 자료에 없어 얼마나 올랐는지로 답합니다. "
    if lead and len(ks) < 2 and not (ks and ks[0][0] not in ("외식", "(농산물)과실", "(농산물)채소", "축산물", "수산물", "가공식품", "농축수산물", "섬유제품", "의약품", "컴퓨터")):
        if towns and names and small and small != names[0]:
            front += f"구와 시, 군마다의 물가는 없어 {names[0]} 전체로 답합니다. "
        return ranking(q, s, n, front, names[0] if towns and names else "", towns)
    if not ks:
        return None
    if re.search(r"얼마(?!나)|몇\s*원|(?:값|가격|요금)(?:은|이|는)?\s*[?]*$", q) and not re.search(CHANGE, q):
        front += "몇 원인지는 자료에 없어 얼마나 올랐는지로 답합니다. "
    if towns and (r := prices_towns.reply(q, towns, s, ks[:6], n, names, small, where, front)):
        return r
    if len(ks) > 1:
        return versus(s, ks[:6], n, front)
    yr = re.search(r"(?<!\d)((?:19|20)\d\d)(?!\d)", q)
    year = int(yr[1]) if yr else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) and not re.search(r"(?:작년|지난해)\s*(?:보다|대비|이랑|하고|에\s*비해|과|와)|올해|요즘|지금", q) else None
    inside = year or (today.year if re.search(r"올해|금년", q) else None)
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    mon = int(m[1]) if m else None
    last = max(s.months)
    if mon and not year:
        year = int(last[:4]) - (mon > int(last[4:]))
        if mon == today.month and year < today.year:
            front += f"{mon}월 값은 아직 나오지 않아 가장 최근인 {month(last)} 값으로 답합니다. "
            year = mon = None
    if year and year >= int(last[:4]) and not mon:  # 올해는 아직 한 해 평균이 없다
        year = None
    return one(q, s, *ks[0], n, year, mon, front, inside)


WORDS = (r"쌀|현미|찹쌀|배추|상추|시금치|양배추|미나리|깻잎|부추|무\s*(?:값|가격)|열무|당근|감자|고구마|콩나물|버섯|오이|고추|호박|토마토|파\s*(?:값|가격)|양파|마늘|브로콜리|파프리카|생강|사과|배\s*(?:값|가격)|복숭아|포도|밤\s*(?:값|가격)|감\s*(?:값|가격)|오렌지|참외|수박|딸기|바나나|키위|블루베리|망고|체리|아보카도|파인애플|"
         r"참깨|인삼|꿀|갈치|명태|조기|고등어|오징어|게\s*(?:값|가격)|굴\s*(?:값|가격)|조개|전복|새우|낙지|김\s*(?:값|가격)|미역|밀가루|국수|라면|당면|두부|시리얼|케이크|빵|떡|소시지|어묵|맛살|젓갈|우유|두유|치즈|식용유|초콜릿|사탕|껌|아이스크림|비스킷|설탕|잼|소금|간장|된장|고추장|식초|김치|냉동\s*식품|즉석\s*식품|삼각\s*김밥|홍삼|건강\s*기능|유산균|주스|생수|맥주|막걸리|양주|"
         r"침대|소파|책상|의자|식탁|밥솥|레인지|냉장고|식기\s*세척기|세탁기|건조기|에어컨|선풍기|공기\s*청정기|청소기|보일러|승용차|자전거|태블릿|악기|면도기|시계|원피스|점퍼|티셔츠|스웨터|청바지|운동복|등산복|양말|모자|침구|커튼|학습서|교재|등유|비타민|감기약|진통제|소화제|구두|운동화|프라이팬|냄비|건전지|생리대|마스크|안경|렌즈|타이어|장난감|칫솔|치약|비누|가방|우산|유모차|선글라스|지갑|"
         r"하수도|우편|수신료|비빔밥|설렁탕|갈비탕|삼계탕|해장국|불고기|냉면|칼국수|짬뽕|탕수육|볶음밥|스테이크|김밥|치킨|햄버거|피자|쌀국수|마라탕|샐러드|렌탈|건강\s*검진|수영장|볼링장|당구장|놀이\s*공원|독서실|학습지|콘도|밀키트|스마트\s*워치|게임")
