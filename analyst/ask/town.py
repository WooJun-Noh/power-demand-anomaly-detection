"""「송도에 사람 얼마나 살아?」 「카페 제일 많은 동네는?」처럼 동네의 인구 · 가게 · 일자리를 묻는 질문에 답한다.

숫자는 places/open.py가 낸 ask/places.json(행정동마다 한 줄)에서만 가져온다. 맞는 질문이 아니면 None을 돌려준다.
가게가 늘고 준 것, 문을 열고 닫은 것은 답하지 않는다. 목록을 다시 정리하며 들고 나는 가게가 섞여 있어 이 자료로는 알 수 없다.
"""

import re

import numpy as np
import pandas as pd

from .easy import TOWN_ASKS
from .left import THEN, lead
from .money import _bar, _ga, _no, _table
from .planner import NOUN, PART, VERB
from .words import MORE, MOST

CREDIT = {"인구": "행정안전부 주민등록 인구", "가게": "소상공인시장진흥공단 상가(상권)정보", "일자리": "국민연금공단 가입 사업장 내역"}
AGES = ["10세미만", "10대", "20대", "30대", "40대", "50대", "60대", "70대", "80세이상"]
BIG = {"음식": "음식점과 카페", "소매": "소매점", "수리·개인": "미용실, 세탁소, 수리점", "교육": "학원", "과학·기술": "전문 사무소", "시설관리·임대": "시설 관리와 대여",
       "예술·스포츠": "여가와 운동 시설", "부동산": "부동산 중개소", "숙박": "숙박 시설", "보건의료": "병원과 의원"}
KINDS = [  # (질문의 말, 부르는 이름, 자료의 업종, 덧붙일 말)
    (r"카페|커피\s*숍|커피\s*전문점|커피집|커피|찻집", "카페", ["비알코올"], "카페에는 커피뿐 아니라 차나 음료를 주로 파는 가게도 들어 있습니다."),
    (r"횟집|고깃집|고기집|삼겹살집?|갈비집|닭갈비집?|국밥집|족발집|보쌈집|칼국수집|냉면집|국숫집|국수집|해장국집|곱창집|감자탕집|순댓국집|순대국집", "한식집", ["한식"], "자료에 고깃집, 국밥집, 국숫집 같은 한식집이 한데 묶여 있어 따로 세지 못합니다."),
    (r"한식\w*|백반집", "한식집", ["한식"], ""), (r"중국집|중식\w*|중국\s*음식점", "중식집", ["중식"], ""), (r"일식\w*|초밥집", "일식집", ["일식"], ""),
    (r"양식집|양식당|레스토랑|파스타집", "양식집", ["서양식"], ""), (r"베트남\s*음식점|쌀국수집|태국\s*음식점", "동남아 음식점", ["동남아시아"], ""),
    (r"치킨집?|피자집?|빵집|베이커리|분식집?|떡볶이집?|떡볶이\s*가게|만두집|도넛\s*가게|샌드위치\s*가게|핫도그\s*가게|김밥집|햄버거\s*가게|햄버거집|패스트푸드\w*|떡집|아이스크림\s*가게", "간이 음식점", ["기타 간이"], "자료에 빵집, 치킨집, 피자집, 분식집 등이 한데 묶여 있어 따로 세지 못합니다."),
    (r"술집|주점|호프집?|포차|이자카야", "술집", ["주점"], ""),
    (r"편의점|슈퍼마켓|슈퍼|마트", "편의점과 슈퍼", ["종합 소매"], "자료에 편의점, 슈퍼, 마트가 한데 묶여 있어 따로 세지 못합니다."),
    (r"정육점|반찬\s*가게|과일\s*가게|채소\s*가게", "식료품 가게", ["식료품 소매"], "자료에 식료품 가게가 한데 묶여 있어 따로 세지 못합니다."),
    (r"옷\s*가게|옷집|신발\s*가게", "옷과 신발 가게", ["섬유·의복·신발 소매"], ""),
    (r"약국|화장품\s*가게", "약국과 화장품 가게", ["의약·화장품 소매"], "자료에 약국과 화장품 가게가 한데 묶여 있어 따로 세지 못합니다."),
    (r"꽃집|꽃\s*가게", "꽃집", ["식물 소매"], ""), (r"안경점|안경집", "안경점", ["안경·정밀기기 소매"], "카메라 같은 정밀기기를 파는 가게도 들어 있습니다."),
    (r"펫\s*샵|펫숍|애견\w*|반려동물\s*(?:가게|용품점)", "반려동물 가게", ["애완동물·용품 소매"], ""), (r"주유소", "주유소와 연료 가게", ["연료 소매"], "충전소와 가스 판매점도 들어 있습니다."),
    (r"철물점", "철물점과 건설자재 가게", ["철물·건설자재 소매"], ""), (r"동물\s*병원", "동물병원", ["수의"], ""),
    (r"치과|한의원|내과|소아과|정형외과|피부과|안과|이비인후과|산부인과|성형외과", "병원과 의원", ["의원", "병원"], "자료에 진료 과목이 나뉘어 있지 않아 병원과 의원을 모두 셌습니다."),
    (r"병원|의원", "병원과 의원", ["의원", "병원"], ""), (r"미용실|미장원|헤어\s*샵|네일\s*샵|이발소", "미용실", ["이용·미용"], "이발소와 피부 관리실, 네일숍도 들어 있습니다."),
    (r"세탁소|빨래방", "세탁소", ["세탁"], ""), (r"목욕탕|사우나|찜질방|마사지\w*", "목욕탕과 마사지숍", ["욕탕·신체관리"], ""),
    (r"카센터|정비소|세차장", "자동차 정비소와 세차장", ["자동차 수리·세차"], ""), (r"학원|교습소", "학원", ["일반 교육", "기타 교육"], ""),
    (r"헬스장|체육관|당구장|볼링장|수영장|골프\s*연습장|스크린\s*골프\w*", "운동 시설", ["스포츠 서비스"], "자료에 헬스장, 당구장, 골프 연습장 등이 한데 묶여 있어 따로 세지 못합니다."),
    (r"피시방|PC\s*방|노래방|오락실", "PC방과 노래방", ["유원지·오락"], "자료에 PC방, 노래방, 오락실 등이 한데 묶여 있어 따로 세지 못합니다."),
    (r"모텔|호텔|여관|펜션|숙박\s*(?:업소|시설)|숙소", "숙박 시설", ["숙박"], ""), (r"부동산\s*중개\w*|중개업소|중개소|공인중개사\w*|복덕방|부동산(?=\s*(?:이|은)?\s*(?:몇|많))", "부동산 중개소", ["부동산"], ""),
    (r"음식점|식당|맛집|밥집", "음식점", ["음식"], "카페와 술집도 들어 있습니다."), (r"소매점", "소매점", ["소매"], ""),
]
POP = r"사람(?:이|은|도|들이|들은)?\s*(?:(?:많이|계속|점점|자꾸|더|좀)\s*)*(?:늘(?=[어었고])|줄(?=[어었고])|빠지|빠져|빠졌|떠나|떠났)|인구|인구수|주민|거주자|(?:몇\s*명|사람)\S*\s*(?:이나|정도|쯤)?\s*(?:[가-힣]*\s*){0,3}(?:살|거주|있|많|적|돼|되)|(?:살|거주)\S*\s*(?:사람|주민)|(?:주민|사람|인원)\s*수|많이\s*(?:사는|살아)|적게\s*(?:사는|살아)"
WHO = [(r"늙은|노인|어르신|고령(?!군)\w*|노년\w*|할머니|할아버지|6[05]\s*[세살대]\s*이상", "60세 이상", AGES[6:]), (r"청년\w*|젊은\s*(?:사람|층|이)\w*|젊은이|젊은(?=\s*(?:동네|곳|도시|구|시|동|지역|군|데|시군구|시도))|(?<![가-힣])젊(?:어|나|냐|니|지|습)\S*(?=\s*[?.!]*$)", "20~30대", AGES[2:4]), (r"(?<![가-힣])늙었\S*", "60세 이상", AGES[6:]),
       (r"청소년|(?<!대)(?:(?:초등|중|고등|중\s*고등)\s*)?학생|중고생|초딩|중딩|고딩", "10대", AGES[1:2]), (r"대학생|대딩", "20대", AGES[2:3]), (r"어린이|아이들?|아기|애들|유아|영유아|10\s*[세살]\s*미만", "10세 미만", AGES[:1]), (r"중장년\w*|중년\w*", "40~50대", AGES[4:6])]
JOB = r"일자리|일하(?:는|고)|직장인|직장(?!\s*(?:까지|근처))|근로자|노동자|회사원|취업자|일하는\s*(?:사람|곳)|고용"
SHOP = r"가게|상점|점포|매장|상가|업소|상권"
ABOUT = r"어떤\s*(?:동네|곳|데|지역|도시)|동네\s*(?:정보|소개)|어떤지|(?:에\s*대해|소개)\S*\s*(?:알려|말해|해)"
OTHER = r"전기|전력|수요|사용량|발전|SMP|smp|집값|땅값|전세|월세|매매|아파트|시세|실거래|코스피|코스닥|주가|주식|증시|날씨|기온|일조|추[워운웠울]|더[워운웠울]|(?:비|눈)[가이는은]?\s*[오왔온올]"
NOT = [  # 물었지만 자료에 없거나 답하지 않는 것
    (r"(?<!용)유동\s*인구|생활\s*인구|지나다니|다니는\s*사람|붐비|혼잡", "지나다니는 사람 수는 없습니다. 주민등록을 한 사람 수로만 답할 수 있습니다. 서울의 역과 관광지가 지금 붐비는지는 「지금 홍대 붐벼?」처럼 물어보세요."),
    (r"폐업|개업|창업|망한|망하|망해|망했|망할|문\s*(?:을\s*)?(?:닫|연|열)|새로\s*(?:생긴|연)|생존|버티|버틸|차리|차릴|장사", "가게가 새로 열거나 닫은 기록과 장사가 잘되는지는 답하지 않습니다. 지금 가게가 몇 곳인지는 답할 수 있습니다."),
    (r"배달(?=[^?]*(?:시키|시켜|주문|많|적))", "동네마다 배달을 얼마나 시키는지는 자료가 없습니다. 음식점과 치킨집이 몇 곳인지, 20~30대가 얼마나 사는지는 답할 수 있습니다."),
    (r"출생|출산|사망|태어|전입|전출|이사|외국인|혼인|이혼|결혼|미혼", "동네마다는 주민등록 인구의 수와 나이, 성별만 있습니다. 이사한 사람은 「서울 떠나는 사람 어디로 가?」처럼, 태어난 아기와 결혼은 「부평구 출산율은?」처럼 시와 군, 구로 물어보세요."),
    (r"혼자\s*사는|독거|자취(?:생|하는\s*사람)", "혼자 사는 사람이 몇 명인지는 동네까지 나눈 자료가 없습니다. 구마다의 1인 가구는 「관악구 1인 가구 비율은?」처럼 물으시면 답할 수 있습니다."),
    (r"가구|세대\s*수|세대수|몇\s*세대|1인\s*가구", "사람 수만 있고 가구 수는 없습니다."),
    (r"월급|연봉|소득|임금|급여|매출|임대료|권리금|실업|채용|구인", "일하는 사람 수만 있고 벌이나 매출, 채용 자료는 없습니다."),
    (r"스타벅스|투썸|이디야|메가\s*커피|컴포즈|빽다방|맥도날드|버거킹|롯데리아|다이소|올리브영|GS\s*25|CU|세븐일레븐|이마트|홈플러스|코스트코", "가게를 업종으로만 세어 상호나 브랜드별 수는 없습니다."),
    (r"회사\s*(?:가|는)?\s*몇|기업\s*(?:이|은)?\s*몇|회사\s*수|사업장\s*수|업종별\s*일자리|무슨\s*일", "일하는 사람 수만 있고 회사 수나 하는 일은 없습니다."),
    (r"면적|밀도|넓이|제곱", "가게나 일자리가 넓이에 비해 얼마나 몰려 있는지는 답하지 못합니다. 인구밀도는 시와 군, 구까지 답할 수 있습니다."),
    (r"미국|일본(?!\s*음식)|중국(?!집|\s*음식)|북한|유럽|세계|해외|외국", "우리나라 자료만 있습니다."),
]
SIDO = {"서울": "서울특별시", "부산": "부산광역시", "대구": "대구광역시", "인천": "인천광역시", "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도",
        "강원": "강원특별자치도", "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "경북": "경상북도", "경남": "경상남도", "제주": "제주특별자치도", "전남광주": "전남광주통합특별시"}
LONG = {"충청북도": "충북", "충청남도": "충남", "전라북도": "전북", "경상북도": "경북", "경상남도": "경남", "전라남도": "전남", "강원도": "강원", "제주도": "제주", "경기도": "경기",
        "광주광역시": "광주", "세종시": "세종", "서울시": "서울", "부산시": "부산", "대구시": "대구", "인천시": "인천", "대전시": "대전", "울산시": "울산", "전남광주통합특별시": "전남광주"}
JOINED = {"수도권": ["서울", "경기", "인천"], "충청도": ["대전", "세종", "충북", "충남"], "경상도": ["부산", "대구", "울산", "경북", "경남"], "전라도": ["전남광주", "전북"]}
GWANGJU = ["동구", "서구", "남구", "북구", "광산구"]  # 2026년 7월에 광주와 전남이 합쳐졌다
OLD_GU = {("인천", "서구"): "서해구와 검단구", ("인천", "중구"): "제물포구와 영종구", ("인천", "동구"): "제물포구"}
ALIAS = {"여의도": ("서울", "여의동")}
# 동 이름에서 「동」을 떼면 흔한 말이 되는 것. 「은행 몇 개」를 은행동으로 읽지 않는다. 「은행동」이라고 다 적으면 알아듣는다
WORDS = set("가능 가정 가창 감전 강하 개운 개정 고등 고수 공단 공항 광복 광장 광의 기계 기린 내가 내일 내면 노동 노안 다시 다정 단계 단장 대강 대사 대신 대지 대학 대화 도사 도화 동구 동남 동부 동의 "
            "문화 물금 미성 미로 보람 보안 북부 사당 사직 삼가 상대 상하 서부 소수 소리 소양 시기 시초 식사 신선 신용 신장 안내 안심 안정 약사 약수 여주 여천 연기 영화 원당 은하 은행 이동 일신 일직 자산 장기 장사 전기 전동 "
            "전하 정자 제기 조리 조성 중앙 중학 지도 지사 지원 지정 진보 진정 진해 첨단 청소 초대 초동 초산 평화 학교 학동 합성 해제 행운 혁신 황금 효자 구정 동안".split())
MOVES = {"이동", "변동", "노동", "외동"}  # 두 글자가 온전한 동 이름이기도 하다. 앞에 시나 구를 적었을 때만 동으로 읽는다
TAIL = re.compile(rf"(?:{PART}|쪽|지역|근처|주변|주민|사람|전체|중에서?|안|내|이랑|{SHOP}|인구수?|일자리)*")
AND = re.compile(r"(?:이랑|랑|하고|와|과|이나|보다|,|·|vs|VS)$")
MANY = r"많|최대|최고|높|1위|일등|큰"
FEW = r"적은|적어|적을|적게|최소|최저|낮|작은"
GREW = r"늘었|늘고|늘어|늘은|(?<![가-힣])는(?=\s*(?:도시|곳|데|동네|지역|시|군|구|동|읍|면)(?![가-힣]))|증가|불어"
FAST = r"빨리|빠르게|빠른|가파르|비율|감소율|증가율|비해"
SHRANK = r"줄었|줄고|줄어|줄은|(?<![가-힣])준(?=\s*(?:도시|곳|데|동네|지역|시|군|구|동|읍|면))|감소|빠졌|빠진|떠난"
KEPT = r"(?<![가-힣])안\s*(줄|늘)(?:어든|어난|은|었\S*|어들\S*|어나\S*|고)?|(줄|늘)(?:어들|어나)?지\s*(?:는|도)?\s*(?:않|안)\S*"  # 「인구 줄지 않은 군」
CHANGE = rf"{GREW}|{SHRANK}|변화|변했|변동|추이|추세|달라졌"
AHEAD = r"앞으로|내년|미래|전망|예측|예상|[을를]까\?*$|늘어날|줄어들까|다음\s*(?:달|해)"


class Town:
    """동마다 한 줄인 표와, 이름으로 곳을 찾는 색인."""

    def __init__(self, raw):
        self.month, self.columns = raw["달"], raw["칸"]
        t = pd.DataFrame(raw["동"], columns=["곳", "동", *raw["칸"]])
        t["시도"] = [next(k for k, v in SIDO.items() if v == raw["시군구"][i][0]) for i in t["곳"]]
        t["시군구"] = [raw["시군구"][i][1] for i in t["곳"]]
        t["견줌"] = ~t.index.isin(raw["못견줌"])
        self.t = t
        self._cols = {}
        self.homes = self.home_at = None  # 동마다의 아파트값(색인은 t의 줄 번호)과, 그것이 있는 시도
        if h := raw.get("집값"):
            self.home_at = h["시도"]
            self.homes = pd.DataFrame([r[1:] for r in h["동"]], columns=h["칸"], index=[r[0] for r in h["동"]], dtype=float)
        self.rooms = self.room_at = None  # 동마다의 오피스텔 · 빌라 월세와 전세
        if h := raw.get("방"):
            self.room_at = h["시도"]
            self.rooms = pd.DataFrame([r[1:] for r in h["동"]], columns=h["칸"], index=[r[0] for r in h["동"]], dtype=float)
        self.at = {}  # 부르는 이름 → [(갈래, 줄 번호들)]. 갈래가 넓은 것부터
        add = lambda name, level, rows: self.at.setdefault(name, []).append((level, frozenset(rows)))  # noqa: E731
        side = {k: set(g.index) for k, g in t.groupby("시도")}
        gwangju = set(t.index[(t["시도"] == "전남광주") & t["시군구"].isin(GWANGJU)])
        side |= {"광주": gwangju, "전남": side.get("전남광주", set()) - gwangju}
        side |= {k: set().union(*(side.get(x, set()) for x in v)) for k, v in JOINED.items()}
        for k, rows in side.items():
            if rows:
                for n in (k, *(a for a, b in LONG.items() if b == k), *([SIDO[k]] if k in SIDO else [])):
                    if (n, "시도") not in [(n, x[0]) for x in self.at.get(n, [])]:
                        add(n, "시도", rows)
        for (_, gu), g in t[t["시군구"] != ""].groupby(["시도", "시군구"]):
            for n in {gu, gu.split()[-1]} | ({gu.split()[-1][:-1]} if len(gu.split()[-1]) > 2 else set()):
                add(n, "시군구", g.index)
        city = t[t["시군구"].str.contains(" ")]
        for (_, c), g in city.groupby(["시도", city["시군구"].str.split().str[0]]):
            for n in {c, c[:-1]}:
                add(n, "시군구", g.index)
            for name in ("일산", "마산"):  # 구 둘을 묶어 부르는 이름. 안 두면 「마산」을 김포의 마산동으로 읽는다
                half = g[g["시군구"].str.contains(name)]
                if len(half):
                    add(name, "시군구", half.index)
        self.dotted = sorted({n for n in t["동"] if "·" in n}, key=len, reverse=True)  # 「화수1·화평동」. 가운뎃점에서 둘로 나뉘지 않게 find가 먼저 붙인다
        self.at.pop("동안", None)  # 안양시 동안구. 「1년 동안」과 헷갈린다
        named = t[t["동"] != ""]
        known = re.compile(rf"(?:{NOUN}|{VERB}|{PART}|{MORE})+")
        names = set(named["동"])
        for _, g in named.groupby("곳"):
            keys = {}
            for i, name in g["동"].items():
                stem = re.sub(r"(?:\d[\d·]*가?)*(?:\d[\d·]*)?[동읍면]$", "", name)
                for n in {name, name.replace("·", ""), stem + name[-1]} | ({stem} if len(stem) > 1 and stem not in WORDS and (stem in ("주안", "만수", "작전") or not known.fullmatch(stem)) else set()):
                    keys.setdefault(n, []).append(i)
            if "오포1동" in keys:  # 경기 광주시 오포읍은 2022년 9월에 네 동이 됐다. 지금도 이 이름으로 부른다
                keys["오포읍"] = [i for n in ("오포1동", "오포2동", "신현동", "능평동") for i in keys.get(n, [])]
            for n in [n for n in keys if n.endswith("읍") and f"{n[:-1]}면" not in names]:  # 「구지면」은 읍이 됐지만 아직 면이라 부른다
                keys[f"{n[:-1]}면"] = keys[n]
            for n, rows in keys.items():
                add(n, "동", rows)

    def label(self, level, rows, short=False):
        d = self.t.loc[sorted(rows)]
        if level == "나라":
            return "전국"
        if level == "시도":
            return next((k for k, v in self.at.items() if len(k) < 5 and any(x == ("시도", rows) for x in v)), d["시도"].iloc[0])
        sido, gu = d["시도"].iloc[0], d["시군구"].iloc[0]
        if level == "시군구":
            if d["시군구"].nunique() > 1:
                gu = "고양시 일산동구와 일산서구" if d["시군구"].str.contains("일산").all() else "창원시 마산합포구와 마산회원구" if d["시군구"].str.contains("마산").all() else gu.split()[0]
            return gu if short else f"{sido} {gu}".strip()
        names = list(d["동"])
        if len(names) == 1:
            dong = names[0]
        else:
            cut = [re.fullmatch(r"(\D+?)(\d[\d·]*)([동읍면])", n) for n in names]
            ns = sorted(int(x) for m in cut for x in m[2].split("·")) if all(cut) and len({m[1] for m in cut}) == 1 else []
            dong = f"{cut[0][1]}{ns[0]}~{ns[-1]}{cut[0][3]}" if len(ns) > 2 and ns == list(range(ns[0], ns[-1] + 1)) else f"{cut[0][1]}{'·'.join(map(str, ns))}{cut[0][3]}" if ns else ", ".join(names) if len(names) < 5 else f"{names[0]} 등 {len(names)}개 동"
        return dong if short else " ".join(x for x in (sido, gu, dong) if x)

    def find(self, q):
        """질문이 말한 곳들 [(갈래, 줄들) 또는 비슷한 이름이 여럿이면 [(갈래, 줄들), …]]와, 그 말을 뺀 질문."""
        out, rest, scope, joined = [], [], None, True
        for n in self.dotted if "·" in q else ():
            q = q.replace(n, n.replace("·", ""))
        q = re.sub(r"[가-힣]+(?:·[가-힣]+)+동", lambda m: n if (n := m[0].replace("·", "")) in self.at else m[0], q)  # 「성화·개신·죽림동」. 자료에는 점 없이 적혀 있다
        q = re.sub(r"(?<![가-힣])([가-힣]+)제1동", lambda m: m[0] if f"{m[1]}제1동" in self.at else f"{m[1]}1동", q)  # 「봉천제1동」. 홍제1동과 거제1동은 본디 이름이다
        for word in re.findall(r"[^\s,·/?!]+[,·/]?", re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", q).replace("·", ".")):
            word = word.replace(".", "·") if re.search(r"\d\.\d", word) else word.strip(".")
            hit = None
            for n in range(len(word), 1, -1):
                side, name = ALIAS.get(word[:n], ("", word[:n]))
                if name in self.at and TAIL.fullmatch(re.sub(r"[,·/]$", "", word[n:])) and (name not in MOVES or scope and any(c[1] < scope[1] for c in self.at[name])):
                    hit = name, word[n:], side
                    break
            if not hit:
                rest.append(word)
                joined = joined or bool(re.fullmatch(r"이랑|랑|하고|와|과|및|vs|VS", word))
                continue
            name, tail, side = hit
            rest.append(re.sub(rf"^(?:{PART})+", "", tail) if re.search(rf"{SHOP}|인구|일자리|주민|사람", tail) else "")
            cands = [c for c in self.at[name] if not side or self.t.at[min(c[1]), "시도"] == side]
            inside = [c for c in cands if scope and c[1] < scope[1]]
            if not inside and not joined and scope and scope[2] in ("전남", "전라남도") and out and out[-1] == [scope[:2]]:  # 「전남 북구」. 광주와 전남이 합쳐져 광주의 구도 전남이라 적을 수 있다
                gwangju = next(c[1] for c in self.at["광주"] if c[0] == "시도")
                if inside := [c for c in cands if c[0] == "시군구" and c[1] < gwangju]:
                    scope = None
            many = out[-1] if out and not joined and len(out[-1]) > 1 and all(c[0] == "시군구" for c in out[-1]) else []
            if not inside and many and (near := [c for c in cands if c[0] == "동" and any(c[1] < g[1] for g in many)]):  # 「남구 용호동」. 남구는 다섯 곳이지만 그 동이 있는 곳은 하나다
                out.pop()
                cands = near
            if inside:
                if out and not joined and (scope is None or out[-1] == [scope[:2]]):
                    out.pop()
                cands = inside
            elif scope and not joined and (scope[2], name) in OLD_GU:
                return OLD_GU[scope[2], name], f"{scope[2]} {name}"
            wide = [c for c in cands if c[0] == "시도"] if not name.endswith("시") or name in LONG else [c for c in cands if c[0] == "시군구"]
            wide = wide or [c for c in cands if c[0] == "시군구"] or cands
            out.append(wide)
            if len(wide) == 1 and wide[0][0] != "동":
                keep = scope and wide[0][1] < scope[1] and AND.search(tail)  # 「인천에서 부평구랑 남동구」
                scope = scope if keep else (*wide[0], name)
                joined = False
            joined = bool(AND.search(tail))
        return out, " ".join(x for x in rest if x)

    def _of(self, rows, col):
        """그 줄들의 한 칸. 줄 세울 때 동 3,500곳을 하나씩 꺼내므로, 표에서 바로 고르지 않고 칸마다 한 번만 뽑아 둔다."""
        if not self._cols:
            self._cols["자리"] = {k: i for i, k in enumerate(self.t.index)}
        if col not in self._cols:
            self._cols[col] = self.t["동"].eq("").to_numpy() if col == "합계" else self.t[col].to_numpy()
        return self._cols[col][[self._cols["자리"][i] for i in sorted(rows)]]

    def total(self, rows, cols):
        """여러 동을 더한 값. 동 하나라도 자료가 없으면 None(시군구 합계에는 나뉘지 않은 몫이 따로 들어 있다)."""
        v = np.array([self._of(rows, c) for c in cols], float)
        return None if np.isnan(v).all() or np.isnan(v).any() and not self._of(rows, "합계").any() else float(np.nansum(v))

    def grew(self, rows):
        """1년 전보다 몇 명 늘었나. 그사이 동이 나뉘거나 합쳐졌으면 None. 나뉜 동이 모두 들어 있으면 견줄 수 있다."""
        if self.month["앞인구"] and self._of(rows, "견줌").all():
            return int(np.nansum(self._of(rows, "인구").astype(float)) - np.nansum(self._of(rows, "앞인구").astype(float)))
        d = self.t.loc[sorted(rows)]
        if not self.month["앞인구"] or not self._all_split(d):
            return None
        return int(d["인구"].sum() - d["앞인구"].sum())

    def _all_split(self, d):
        bad = d[~d["견줌"]]
        return all(set(self.t.index[(self.t["곳"] == g) & ~self.t["견줌"]]) <= set(bad.index) for g in bad["곳"].unique())


def when(ym):
    return f"{ym[:4]}년 {int(ym[5:])}월"


def eun(w):
    return w + ("은" if 0xAC00 <= ord(w[-1]) < 0xD7A4 and (ord(w[-1]) - 0xAC00) % 28 else "는")


def ask_what(q):
    """무엇을 묻나. (갈래 「인구」·「가게」·「일자리」, 부르는 이름, 자료의 칸들, 덧붙일 말) 목록."""
    out = []
    for pat, name, cols, note in KINDS:
        if re.search(pat, q) and not any(set(cols) <= set(x[2]) for x in out):
            out.append(("가게", name, cols, note))
            q = re.sub(pat, " ", q)
    if not out and re.search(SHOP, q):
        out.append(("가게", "가게", ["가게"], ""))
    job = re.search(JOB, q)
    if job:
        out.append(("일자리", "직장인", ["일자리"], ""))
        q = re.sub(JOB, " ", q)
    who = next(((name, cols, m[0]) for pat, name, cols in WHO if (m := re.search(pat, q))), None)
    ten = re.search(r"(?<!\d)([1-7])0\s*대?\s*(?:[~\-·,]|에서|부터)\s*([1-7])0\s*대|(?<!\d)([1-7])0\s*대", q)
    edge = re.search(r"(?<!\d)([1-8])0\s*[세살대]\s*(이상|미만|넘)", q)
    if edge and not who:
        n = int(edge[1])
        who = f"{n}0세 {'미만' if edge[2] == '미만' else '이상'}", AGES[:n] if edge[2] == "미만" else AGES[n:], edge[0]
    elif ten and not edge:
        a, b = sorted(int(x) for x in ((ten[1], ten[2]) if ten[1] else (ten[3], ten[3])))
        who = f"{a}0대" if a == b else f"{a}0~{b}0대", [f"{x}0대" for x in range(a, b + 1)], ten[0]
    sex = re.search(r"여자|여성|남자|남성", q)
    if who:
        out.append(("인구", who[0], who[1], "나이를 열 살 단위로 나눈 자료라 65세 이상은 따로 세지 못합니다. 시도와 구, 시, 군은 「부평구 65세 이상 비율은?」처럼 물으면 답할 수 있습니다." if who[0] == "60세 이상" else ""))
    elif sex and (re.search(POP, q) or re.search(r"몇\s*명|많|비율|얼마|수", q)):
        out.append(("인구", "남자" if sex[0][0] == "남" else "여자", ["남자"], ""))
    elif re.search(POP if not job else r"인구|주민", q) or not out and re.search(r"몇\s*명", q):
        out.append(("인구", "인구", ["인구"], ""))
    return out


def unread(q):
    """질문에서 쓰지 못한 말."""
    for pat in (*(k[0] for k in KINDS), *(w[0] for w in WHO), JOB, SHOP, ABOUT):
        q = re.sub(pat, " ", q)
    out = [" ".join(m[0].split()) for m in re.finditer(THEN, q)]
    q = re.sub(THEN, " ", q)
    q = re.sub(r"\d+\s*(?:년|달|개월)\s*(?:동안|사이|간|새|전|전에|전보다|만에)?", " ", q)
    known = re.compile(rf"(?:{NOUN}|{VERB}|{PART}|{MORE}|인구수?|주민|거주\w*|살\w*|사는|사나|사람\w*|명|동네|동|구|군|시|도|읍|면|도시|지역|시군구|시도|곳|데|군데|개수|개|어디\w*|여자|여성|남자|남성|인원|나라|전국|\w*[년달]|"
                       r"대략|대충|진짜|정말|혹시|내|나|우리|제|및|vs|VS|변동\w*|밀집\w*|몰려\w*|몰린|모여\w*|활발\w*|젊\w*|늙\w*|나이|연령\w*|성별|\d+대?|이상인?|이하인?|미만인?|초과\w*|광역시|세|불어\w*|빠\w+|준|떠난|빨리|빠르게|가파\w*|비율\w*|감소율\w*|증가율\w*)+")
    return list(dict.fromkeys(out + [w for w in re.findall(r"\w+", q) if not known.fullmatch(w)]))


def change(town, rows, name):
    """1년 사이 늘고 준 것 한 문장."""
    n = town.grew(rows)
    if n is None:
        return "그사이 동이 나뉘거나 합쳐져 1년 전과는 비교하지 못합니다."
    old = town.t.loc[sorted(rows), "앞인구"].sum()
    if old and abs(n) / old < .0005:
        return "1년 전과 거의 같습니다."
    return f"1년 전보다 {abs(n):,}명({abs(n) / old * 100:.1f}%) {'늘었' if n > 0 else '줄었'}습니다."


def people(town, level, rows, name, cols, q):
    """한 곳의 인구 (답, 자세히, 그래프)."""
    where, all_ = town.label(level, rows), town.total(rows, ["인구"])
    ages = [int(town.total(rows, [a])) for a in AGES]
    if name in ("남자", "여자"):
        man = town.total(rows, ["남자"])
        n = man if name == "남자" else all_ - man
        text = f"{where}에 사는 {eun(name)} {n:,.0f}명으로, 전체 {all_:,.0f}명의 {n / all_ * 100:.1f}%입니다({when(town.month['인구'])} 말 기준). {'여자' if name == '남자' else '남자'}는 {all_ - n:,.0f}명입니다."
    elif name != "인구":
        n = town.total(rows, cols)
        text = f"{where}에 사는 {eun(name)} {n:,.0f}명으로, 전체 {all_:,.0f}명의 {n / all_ * 100:.1f}%입니다({when(town.month['인구'])} 말 기준)."
        if level != "나라":
            text += f" 전국에서는 이 비율이 {town.t[cols].sum().sum() / town.t['인구'].sum() * 100:.1f}%입니다."
    else:
        top = max(range(len(AGES)), key=ages.__getitem__)
        first = f"{where}에는 {all_:,.0f}명이 삽니다({when(town.month['인구'])} 말 기준)."
        more = change(town, rows, where)
        if re.search(r"(?:작년|지난해)(?!\s*(?:보다|대비|에\s*비))", q) and more.startswith("1년"):
            first = f"{when(town.month['앞인구'])} 말 {where}에는 {town.t.loc[sorted(rows), '앞인구'].sum():,.0f}명이 살았습니다. {when(town.month['인구'])} 말에는 {all_:,.0f}명이 삽니다."
        text = f"{where} 인구는 " + more + " " + first.replace(f"{where}에는 ", "지금은 ") if re.search(CHANGE, q) and more.startswith("1년") and "살았습니다" not in first else first + " " + more
        man = town.total(rows, ["남자"])
        text += f" 나이로는 {AGES[top].replace('세', '세 ')}가 {ages[top]:,}명으로 가장 많습니다. 남자는 {man:,.0f}명, 여자는 {all_ - man:,.0f}명입니다.".replace("미만가", "미만이").replace("이상가", "이상이")
    if name == "인구" and (m := re.search(r"(?<!\d)(\d+)\s*년\s*(?:전|사이|동안|새)", q)) and int(m[1]) > 1:  # 묻는 기간과 답한 기간이 다르면 먼저 밝힌다
        text = f"{m[1]}년 전 인구는 자료에 없어 1년 전과 비교합니다. " + text
    text += " 주민등록을 한 사람만 세므로, 주소를 옮기지 않고 사는 사람과 외국인은 빠져 있습니다."
    lines = _table(["나이", "사람 수", "비율"], [(a.replace("세", "세 "), f"{v:,}", f"{v / all_ * 100:.1f}%") for a, v in zip(AGES, ages)])
    return text, lines, [_bar(f"{where} 나이별 인구", "명", [(a.replace("세", "세 "), v) for a, v in zip(AGES, ages)])]


NO_SHOP = "그사이 동이 나뉘어, 가게와 일자리 자료에는 아직 새 동이 따로 나오지 않습니다."


def shops(town, level, rows, name, cols):
    where, n = town.label(level, rows), town.total(rows, cols)
    if n is None:
        return None
    ym, people_ = when(town.month["가게"]), town.total(rows, ["인구"])
    text = f"{where}에는 {_ga(name)} {f'{n:,.0f}곳 있' if n else '없'}습니다({ym} 말 기준)."
    if name == "가게":
        by = sorted(((BIG[b], town.total(rows, [b])) for b in BIG), key=lambda x: -x[1])
        text += f" {_ga(by[0][0])} {by[0][1]:,.0f}곳으로 가장 많고, 그다음은 {by[1][0]}({by[1][1]:,.0f}곳)입니다. 학원과 병원, 사무소도 가게로 셌습니다." if n else ""
        return text, _table(["업종", "가게 수", "비율"], [(k, f"{v:,.0f}", f"{v / n * 100:.1f}%") for k, v in by if n]), [_bar(f"{where} 업종별 가게 수", "곳", [(k.split(",")[0].replace("미용실", "미용·수리").replace("음식점과 카페", "음식·카페").replace("여가와 운동 시설", "여가·운동").replace("시설 관리와 대여", "관리·대여").replace("부동산 중개소", "중개소").replace("병원과 의원", "병·의원"), int(v)) for k, v in by])] if n else []
    if n:
        text += f" 주민 {people_ / n:,.0f}명에 한 곳꼴입니다."
        if level != "나라":
            text += f" 전국 평균은 {town.t['인구'].sum() / town.t[cols].sum().sum():,.0f}명에 한 곳입니다."
    return text, [], []


def jobs(town, level, rows):
    where, n = town.label(level, rows), town.total(rows, ["일자리"])
    if n is None:
        return None
    text = (f"{where}에 있는 직장에서 일하는 사람은 국민연금 가입자로 세어 {n:,.0f}명입니다({when(town.month['일자리'])} 기준). "
            + ("" if level == "나라" else f"전국 {town.t['일자리'].sum():,.0f}명의 {n / town.t['일자리'].sum() * 100:.1f}%입니다. " if n / town.t["일자리"].sum() > .001 else "") + JOB_NOTE)
    return text, [], []


JOB_NOTE = ("실제 일자리는 이보다 많습니다. 직원이 3명이 안 되는 법인과 10명이 안 되는 개인 사업장, 공무원과 교사는 빠져 있습니다. 본사 주소로 신고한 직장은 본사가 있는 동네로 잡힙니다.")
COUNTED = {"인구": "명", "가게": "곳", "일자리": "명"}


def groups(town, rows, unit):
    """줄 세울 곳들 {이름: (갈래, 줄들)}."""
    t = town.t.loc[sorted(rows)]
    if unit == "시도":
        return {k: ("시도", frozenset(g.index)) for k, g in t.groupby("시도")}
    if unit == "도시":  # 특별시 · 광역시는 통째로, 나머지는 구를 합친 시. 군은 뺀다
        big = {k: town.at[k][0] for k in ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종") if town.at.get(k)}
        out = {k: c for k, c in big.items() if c[1] <= rows}
        rest = t[~t.index.isin(set().union(*(c[1] for c in big.values()))) & t["시군구"].str.split().str[0].str.endswith("시")]
        several_ = rest["시도"].nunique() > 1 or bool(out)
        return out | {(f"{s} {c}" if several_ else c): ("시군구", frozenset(g.index)) for (s, c), g in rest.groupby(["시도", rest["시군구"].str.split().str[0]])}
    if unit == "시군구":
        keys = t["시군구"].where(t["시군구"] != "", "세종시")
        return {(k if t["시도"].nunique() == 1 else f"{s} {k}".replace("세종 세종시", "세종시")): ("시군구", frozenset(g.index)) for (s, k), g in t.groupby(["시도", keys])}
    one, solo = t[(t["동"] != "") & ~t["동"].str.endswith("출장소")], t["곳"].nunique() == 1
    wide = t["시도"].nunique() > 1
    return {(c if solo else " ".join(x for x in (a if wide else "", b, c) if x)): ("동", frozenset([i])) for i, a, b, c in zip(one.index, one["시도"], one["시군구"], one["동"])}


EXCEPT = re.compile(r"^(.*?)(?:을|를|은|는)?\s*(?:말고|빼고|빼면|제외하고|제외하면|제외한|제외|뺀)(?:는|도)?(?=\s|,)")


def _and(names):
    """「서울과 부산」."""
    return " ".join([n + ("과" if (ord(n[-1]) - 0xAC00) % 28 else "와") for n in names[:-1]] + names[-1:])


def without(town, q):
    """「서울이랑 부산 말고」로 뺀 곳들의 줄, 그 이름, 그 말을 지운 질문. 그런 말이 없으면 (빈 집합, "", q)."""
    m = EXCEPT.match(q)
    if not m:
        return frozenset(), "", q
    said = m[1].split()
    n = len(said)
    while n and not isinstance(got := town.find(" ".join(said[n - 1:]))[0], str) and len(got) == len(said) - n + 1:  # 「말고」 바로 앞에 나란히 있는 곳 이름만
        n -= 1
    got = town.find(" ".join(said[n:]))[0] if n < len(said) else []
    if not got:
        return frozenset(), "", q
    out = [max(c, key=lambda x: town.total(x[1], ["인구"])) for c in got]
    return frozenset().union(*(c[1] for c in out)), _and([town.label(*c) for c in out]), " ".join(said[:n] + [q[m.end():].strip(" ,")])


def rank(town, level, rows, q, what, cut=frozenset(), gone="", kept=""):
    """줄 세우기. cut은 뺄 줄들, gone은 그 이름. kept는 「줄지 않은」의 「줄」이나 「늘지 않은」의 「늘」."""
    kind, name, cols, note = what
    where = town.label(level, rows)
    if cut & rows:
        rows, where = rows - cut, f"{gone.replace(where + ' ', '')}{'을' if (ord(gone[-1]) - 0xAC00) % 28 else '를'} 뺀 {where}"
    said = re.search(r"시도|(?:어느|무슨|어떤)\s*도(?=[가는이\s?]|$)", q) and "시도" or re.search(r"시군구|도시|(?:어느|무슨|어떤|[은는한난든준])\s*(?:구|시|군)(?=[가는은이의를에\s?.!]|$)|구별|시별", q) and "시군구"
    if said == "시군구" and re.search(r"도시|(?:어느|무슨|어떤|[은는한난든준])\s*시(?=[가는은이의를\s?.!]|$)|시별", q) and len(groups(town, rows, "도시")) > 1:
        said = "도시"
    unit = said if said and not (said == "시도" and level != "나라") and level in ("나라", "시도") else "동"
    if re.search(r"지역", q) and level == "나라":
        unit = "시군구"
    elif unit == "동" and level in ("나라", "시도") and re.search(BARRED.replace("(시도|[구군시])", "시"), q):  # 「인구 5만 명 이하인 시」에 군을 답하지 않는다
        unit = "도시"
    metro = level == "나라" and re.search(METRO, q)  # 「인구가 가장 적은 광역시」
    if metro:
        unit = "도시"
    elif unit == "동" and level in ("나라", "시도") and (m := re.search(BARRED, q)):  # 「인구 50만 이하 구 서울」 「인구 100만 넘는 시도」
        unit = m[1] if m[1] == "시도" and level == "나라" else "시군구" if m[1] in ("구", "군", "시") else unit
    # 「군」이나 「구」만 물었으면 시는 빼고 줄 세운다. 「인구가 가장 많은 군」에 남양주시를 답하면 틀린 답이다
    only = unit == "시군구" and (m := re.search(r"(?:어느|무슨|어떤|[은는난든준])\s*([구군])(?=[가는은이의를에\s?.!]|$)", q)) and not re.search(r"시군구|구나\s*군|군이나\s*구", q) and m[1]
    grew = kind == "인구" and name == "인구" and re.search(rf"{GREW}|{SHRANK}", q)
    pace = grew and re.search(FAST, q)  # 빨리 주는 곳은 줄어든 사람 수가 아니라 인구에 비해 줄어든 비율로
    ratio = kind == "인구" and name != "인구" and re.search(r"비율|비중|젊은\s*(?:동네|곳|도시|구|시|동|지역|군|데|시군구|시도)|(?<![가-힣])젊[어나냐니지습]|늙", q)
    share = part_bar(q) if kind == "인구" and name != "인구" else None  # 「20대 비율 20% 넘는 동네」
    ratio = ratio or bool(share)
    vals = {}
    all_ = groups(town, rows, unit)
    for k, (lv, rs) in all_.items():
        if grew:
            n, old = town.grew(rs), np.nansum(town._of(rs, "앞인구").astype(float))
            if n is not None and old >= (1000 if unit == "동" else 1):
                vals[k] = n / old * 100 if pace else n
        else:
            v = town.total(rs, cols)
            if v is not None and name == "여자":
                v = town.total(rs, ["인구"]) - v
            if v is not None and ratio:
                v = v / town.total(rs, ["인구"]) * 100
            if v is not None:
                vals[k] = v
    if metro:
        only, vals = "광역시", {k: x for k, x in vals.items() if k in METROS}
    picked = {k: x for k, x in vals.items() if only and not metro and k.endswith(only)}
    only = only if len(picked) > 1 or metro else ""
    vals = picked or vals
    if len(vals) < 2:
        return _no(f"{where}에서는 비교할 곳이 모자랍니다.")
    if not (grew or ratio) and (cut := bar(q)):
        return above(vals, cut, kind, name, where, unit, only, level, town, f"{METRO_NOTE} {note}".strip() if metro else note)
    if share and not grew:
        return above(vals, share, kind, name, where, unit, only, level, town, note, share=True)
    down = bool(re.search(SHRANK, q)) if grew else bool(re.search(FEW, q)) and not re.search(r"많", q)
    v = sorted(vals.items(), key=lambda x: (x[1] if down else -x[1]))
    u = "%" if ratio or pace else COUNTED[kind]
    show = (lambda x: f"{abs(x):.1f}% {'늘어남' if x > 0 else '줄어듦'}") if pace else (lambda x: f"{abs(x):,.0f}명 {'늘어남' if x > 0 else '줄어듦'}") if grew else (lambda x: f"{x:.1f}%") if ratio else (lambda x: f"{x:,.0f}{u}")
    dongs = all(re.search(r"동$", k) for k in vals)
    thing = only or {"동": "동" if dongs else "동네", "시군구": "구" if level == "시도" and all(k.endswith(("구", "군")) for k in vals) else "시군구", "시도": "시도", "도시": "도시"}[unit]
    subject = (f"1년 사이 인구가 가장 {'빨리' if pace else '많이'} " + ("준" if down else "늘어난") if grew else
               f"{name} 비율이 가장 {'낮은' if down else '높은'}" if ratio else
               f"{'사람이' if name == '인구' else '일하는 사람이' if kind == '일자리' else _ga(name)} 가장 {'적은' if down else '많은'}" if kind != "인구" or name != "인구" else
               f"사람이 가장 {'적게' if down else '많이'} 사는")
    text = f"{where}에서 {subject} {eun(thing)} {v[0][0]}({show(v[0][1])})입니다."
    if grew and kept:
        many = sum((x >= 0) if kept == "줄" else (x <= 0) for x in vals.values())
        text = f"{where}에서 1년 사이 인구가 {'줄' if kept == '줄' else '늘'}지 않은 {eun(thing)} {len(vals):,}곳 가운데 {many:,}곳입니다. " + (f"가장 많이 {'늘어난' if kept == '줄' else '준'} 곳은 {v[0][0]}({show(v[0][1])})입니다." if many else "모두 " + ("줄었습니다." if kept == "줄" else "늘었습니다."))
    if len(v) > 2 and not (kept and not many):
        text += " 그다음은 " + ", ".join(f"{k}({show(x)})" for k, x in v[1:4]) + "입니다."
    text += f" {thing.replace('시군구', '시와 군, 구').replace('동네', '읍, 면, 동')} {len(v):,}곳을 비교했습니다({when(town.month[kind])} {'기준' if kind == '일자리' else '말 기준'})."
    if len(all_) > len(v) and not only:
        text += " 1년 사이 나뉘거나 합쳐진 동과 1,000명이 안 되던 동은 뺐습니다." if grew else " 최근에 나뉘어 아직 따로 집계되지 않은 동은 뺐습니다."
    if kind == "인구" and name == "인구" and unit == "동" and not (grew or down):
        text += " 동마다 넓이가 달라, 사람이 많다고 꼭 붐비는 동네는 아닙니다."
    text += f" {METRO_NOTE}" if metro else ""
    text += f" {JOB_NOTE}" if kind == "일자리" else f" {note}" if note else ""
    label = f"1년 사이 인구가 {'준' if down else '늘어난'} 비율" if pace else "1년 사이 늘어난 사람" if grew and not down else "1년 사이 줄어든 사람" if grew else f"{name} 비율" if ratio else {"인구": "인구", "가게": f"{name} 수" if name == "가게" else name, "일자리": "일하는 사람"}[kind] if name in ("인구", "가게", "직장인") or kind == "가게" else name
    lines = _table([thing if thing != "시군구" else "시 · 군 · 구", label], [(k, show(x)) for k, x in v[:20]])
    n = lambda x: round(abs(x), 1) if pace else round(x, 1) if ratio else int(abs(x) if grew else x)  # noqa: E731
    return _out(text, f"{where}의 {thing}마다 {label}", lines, [_bar(f"{label}, {('낮은' if down else '높은') if ratio else '적은' if down and not grew else '많은'} 곳부터", u, [(k.split()[-1], n(x)) for k, x in v[:10] if not grew or (x < 0) == down])], [kind])


METROS = ("부산", "대구", "인천", "광주", "대전", "울산")
METRO_NOTE = "광주는 2026년 7월에 전남과 합쳐졌지만, 여기서는 예전 광역시 땅만 따로 셌습니다."
METRO = r"광역시(?!\s*(?:의\s*)?(?:자치)?구(?![가-힣]))"
BARRED = r"(?:넘는|넘은|이상인?|이하인?|미만인?|되는|많은|적은|안\s*[되돼]\S*)\s*(시도|[구군시])(?=[가는은이의를에\s?.!]|$)"

YOUNG = r"(?<![가-힣])젊[어나냐니지습은]|(?<![가-힣])늙[었은]|나이\S*\s*(?:더\s*)?(?:많|적|어[리려린])"


def younger(town, vals, old):
    """「구로구랑 금천구 어디가 더 젊어?」. 20~30대 비율과 60세 이상 비율이 같은 쪽을 가리킬 때만 어느 쪽인지 말한다."""
    share = lambda rs, cols: town.total(rs, cols) / town.total(rs, ["인구"]) * 100  # noqa: E731
    v = sorted(((k, share(rs, AGES[2:4]), share(rs, AGES[6:])) for k, _, rs in vals), key=lambda x: x[2] if not old else -x[2])
    near = len(v) == 2 and max(abs(v[0][1] - v[1][1]), abs(v[0][2] - v[1][2])) < 1
    top, pick = v[0], (max if not old else min)(v, key=lambda x: x[1])
    lead_ = f"{top[0]}의 나이가 {'가장' if len(v) > 2 else '더'} {'많은' if old else '적은'} 편입니다. " if top is pick else "어느 쪽이 더 젊다고 잘라 말하기 어렵습니다. " if len(v) == 2 else ""
    if top is pick and not old:
        lead_ = f"{_ga(top[0])} {'가장' if len(v) > 2 else '더'} 젊습니다. "
    lead_ = "두 곳의 나이대가 거의 같습니다. " if near else lead_
    text = (lead_ + "60세 이상의 비율은 " + ", ".join(f"{k} {b:.1f}%" for k, _, b in v) + "이고, 20~30대의 비율은 " + ", ".join(f"{k} {a:.1f}%" for k, a, _ in v)
            + f"입니다({when(town.month['인구'])} 말 기준). 평균 나이는 자료에 없어 나이대별 비율로 비교했습니다.")
    return _out(text, " · ".join(x[0] for x in v) + "의 나이 비교", _table(["곳", "20~30대", "60세 이상"], [(k, f"{a:.1f}%", f"{b:.1f}%") for k, a, b in v]),
                [_bar("60세 이상 비율", "%", [(k.split()[-1], round(b, 1)) for k, _, b in v])], ["인구"])


def versus(town, places, whats, q=""):
    """두 곳 넘게 나란히."""
    kind, name, cols, note = whats[0]
    val = lambda rs: None if (x := town.total(rs, cols)) is None else town.total(rs, ["인구"]) - x if name == "여자" else x  # noqa: E731
    vals = [(town.label(lv, rs), val(rs), rs) for lv, rs in places]
    if any(x[1] is None for x in vals):
        return _no(NO_SHOP)
    if kind == "인구" and re.search(YOUNG, q):
        return younger(town, vals, bool(re.search(r"늙|나이\S*\s*(?:더\s*)?많", q)))
    v = sorted(vals, key=lambda x: -x[1])
    u, verb = COUNTED[kind], "사람이 {} 많이 삽니다" if name == "인구" else "일하는 사람이 {} 많습니다" if kind == "일자리" else (_ga(name) if kind == "가게" else f"{name} 인구가" if name not in ("남자", "여자") else f"{name}가") + " {} 많습니다"
    text = (f"{v[0][0]}에 {verb.format('가장' if len(v) > 2 else '더')}. " if v[0][1] > v[-1][1] else "수가 같습니다. ") + ", ".join(f"{eun(k)} {x:,.0f}{u}" for k, x, _ in v) + f"입니다({when(town.month[kind])} {'기준' if kind == '일자리' else '말 기준'})."
    if kind == "가게":
        text += " 주민 수로 나누면 " + ", ".join(f"{eun(k)} {town.total(rs, ['인구']) / x:,.0f}명" for k, x, rs in v if x) + "에 한 곳꼴입니다."
    if kind == "인구" and name not in ("인구", "남자", "여자"):
        text += " 전체 인구 가운데 차지하는 비율은 " + ", ".join(f"{k} {x / town.total(rs, ['인구']) * 100:.1f}%" for k, x, rs in v) + "입니다."
    if kind == "인구" and name == "인구":
        text += " " + " ".join(f"{eun(k)} {change(town, rs, k)}" for k, _, rs in v if town.grew(rs) is not None)
    text += f" {JOB_NOTE}" if kind == "일자리" else f" {note}" if note else ""
    rows = [(k, *("-" if (x := town.total(rs, [c])) is None else f"{x:,.0f}" for c in ("인구", "가게", "일자리"))) for k, _, rs in v]
    return _out(text, " · ".join(k for k, *_ in v) + " 비교", _table(["곳", "인구", "가게", "일하는 사람"], rows), [_bar(name if name != "직장인" else "일하는 사람", u, [(k.split()[-1], int(x)) for k, x, _ in v])], [kind])


def summary(town, level, rows):
    """「송도는 어떤 동네야?」 — 셋을 한 번에."""
    where = town.label(level, rows)
    p, s, j = (town.total(rows, [c]) for c in ("인구", "가게", "일자리"))
    ages = {a: town.total(rows, [a]) for a in AGES}
    top = max(ages, key=ages.get)
    text = f"{where}에는 {p:,.0f}명이 살고, " + (f"가게가 {s:,.0f}곳 있습니다. " if s is not None else "가게 수는 아직 나오지 않습니다. ") + change(town, rows, where)
    text += f" 나이로는 {top}가 {ages[top] / p * 100:.0f}%로 가장 많습니다.".replace("10세미만가", "10세 미만이").replace("80세이상가", "80세 이상이")
    if s:
        big = max(BIG, key=lambda b: town.total(rows, [b]))
        text += f" 가게 가운데는 {_ga(BIG[big])} {town.total(rows, [big]):,.0f}곳으로 가장 많고, 카페는 {town.total(rows, ['비알코올']):,.0f}곳입니다."
    if j is not None:
        text += f" 이곳 직장에서 일하는 국민연금 가입자는 {j:,.0f}명입니다. 작은 사업장과 공무원은 빠진 수입니다."
    text += f" 인구와 일자리는 {when(town.month['인구'])}, 가게는 {when(town.month['가게'])} 자료입니다." if town.month["인구"] == town.month["일자리"] else f" 인구는 {when(town.month['인구'])}, 일자리는 {when(town.month['일자리'])}, 가게는 {when(town.month['가게'])} 자료입니다."
    return _out(text, f"{where}의 인구, 가게, 일자리", [], [_bar(f"{where} 나이별 인구", "명", [(a.replace("세", "세 "), int(v)) for a, v in ages.items()])], ["인구", "가게", "일자리"])


def _out(text, read, lines, charts, kinds):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": ["출처: " + ", ".join(CREDIT[k] for k in kinds)], "줄": lines, "그래프": charts}


def coverage(town):
    m = town.month
    text = f"- 동네마다 인구 · 가게 · 일자리: 인구 {when(m['인구'])}, 가게 {when(m['가게'])}, 일자리 {when(m['일자리'])} 자료"
    if town.home_at:
        text += f"\n- 같은 동끼리 엮은 아파트값({' · '.join(town.home_at)}): {max(x['마지막 거래'] for x in town.home_at.values())}까지"
    return text


def bar(q):
    """「인구 50만 넘는 도시」의 (숫자, 말한 그대로, 넘는 쪽인가). 숫자와 견주지 않았으면 None."""
    m = re.search(r"(\d[\d,.]*)\s*(만|천)?\s*(?:명|곳|개)?(?:이|을|은|도|보다)?\s*(넘|이상|많|안\s*(?:되|돼|넘)|못\s*(?:되|넘)|이하|미만|적)", q)
    if not m:
        return None
    n = float(m[1].replace(",", "")) * {"만": 10000, "천": 1000}.get(m[2], 1)
    return (n, m[1] + (m[2] or ""), bool(re.match(r"넘|이상|많", m[3]))) if n >= 100 else None  # 「60 이상」은 나이다


def part_bar(q):
    """「노인 비율 30% 넘는 동네」의 (숫자, 말한 그대로, 넘는 쪽인가)."""
    m = re.search(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로)\s*(?:이|을|를|은|도|보다)?\s*(넘|이상|초과|많|높|안\s*(?:되|돼|넘)|못\s*(?:되|넘)|이하|미만|적|낮)", q)
    return (float(m[1]), m[1], bool(re.match(r"넘|이상|초과|많|높", m[2]))) if m else None


def above(vals, cut, kind, name, where, unit, only, level, town, note, share=False):
    """숫자를 넘는(안 되는) 곳을 모두 센다."""
    n, said, more = cut
    u, thing = "%" if share else COUNTED[kind], only or {"동": "동네", "시군구": "시군구"}.get(unit, unit)
    v_ = (lambda v: f"{v:.1f}%") if share else (lambda v: f"{v:,.0f}{u}")  # noqa: E731
    big, small = ("높은", "낮은") if share else ("많은", "적은")
    hit = sorted(((k, v) for k, v in vals.items() if (v >= n if more else v < n)), key=lambda x: -x[1] if more else x[1])
    what = (f"{name} 비율이" if share else "인구가" if name == "인구" else "일하는 사람이" if kind == "일자리" else _ga(f"{name} 인구" if kind == "인구" else name)) + f" {said}{' ' if u == '명' else ''}{u}"
    what = f"{what}{('를' if share else '을') if more else '가' if share else _ga(u)[-1]} {'넘는' if more else '안 되는'} {thing}"
    if not hit:
        far = (max if more else min)(vals.items(), key=lambda x: x[1])
        text = f"{where}에 {_ga(what)[:-1]}{'은' if (ord(what[-1]) - 0xAC00) % 28 else '는'} 없습니다. 가장 {big if more else small} 곳은 {far[0]}({v_(far[1])})입니다."
    else:
        show = len(hit) if len(hit) <= 12 else 8
        text = f"{where}에 {eun(what)} {hit[0][0]}({v_(hit[0][1])}) 한 곳뿐입니다." if len(hit) == 1 else f"{where}에 {eun(what)} 모두 {len(hit)}곳입니다. {big if more else small} 곳부터 " + ", ".join(f"{k}({v_(v)})" for k, v in hit[:show]) + ("입니다." if len(hit) <= show else " 순이고, 나머지는 아래 표에 있습니다.")
    text += f" {len(vals):,}곳을 살펴봤습니다({when(town.month[kind])} {'기준' if kind == '일자리' else '말 기준'})." + (f" {JOB_NOTE}" if kind == "일자리" else f" {note}" if note else "")
    return _out(text, f"{where}에서 {what}", _table([thing, f"{name} 비율" if share else name], [(k, v_(v)) for k, v in hit[:100]]) if hit else [], [_bar(what, u, [(k.split()[-1], round(v, 1) if share else int(v)) for k, v in hit[:10]])] if len(hit) > 1 else [], [kind])


def named(r, q):
    """「빵집 많은 동네」의 답이 빵집만 센 것으로 읽히지 않게, 처음 나오는 이름 옆에서 밝힌다."""
    for pat, name, _, note in KINDS if r and r["됨"] else ():
        if "한데 묶여" in note and (m := re.search(pat, q)) and m[0] not in name and name in r["답"] and f"{name}({m[0]}" not in r["답"]:
            return r | {"답": r["답"].replace(name, f"{name}({m[0]} 포함)", 1)}
    return r


EXACT = re.compile(rf"(?:에|에는|의|은|는)?\s*(?:(?:인구|주민|사람)(?:\s*수)?(?:가|는|은|이)?|(?:{'|'.join(k[0] for k in KINDS)}|{SHOP})(?:이|가|은|는)?)\s*(?:(?:지금|총|모두|전부|사는)\s*)*(?:몇\s*(?:명|개|곳|군데)\S*|얼마나?\S*|알려\S*|있\S*|되\S*|살\S*|\s)*[?.!]*")


def spelled(question, town):
    """동 이름을 다 적은 질문이면 이름 뒤에 남은 말. 그런 동이 없거나, 앞말이 지역이 아니거나, 그 동이 거기 없으면 None."""
    if town is None or not (m := re.match(r"\s*((?:[가-힣]+\s+){0,3})([가-힣\d·]+[동읍면])(?=\s|에|의|은|는)", question)):
        return None
    name = m[2].replace("·", "")
    if not any(c[0] == "동" and name in {d.replace("·", "") for d in town.t.loc[sorted(c[1]), "동"]} for c in town.at.get(name, [])):
        return None
    got, rest = town.find(m[0])
    return None if isinstance(got, str) or len(got) != 1 or got[0][0][0] != "동" or rest.strip() else question[m.end():]


def exact(question, town):
    """「삼성1동 인구」 「한산면 카페 몇 개야」 「금사면 인구」. 동 이름을 다 적고 사람이나 가게의 수만 물었으면 다른 규칙보다 먼저 답한다. 이름의 글자를 회사(삼성), 붐비는 정도(한산), 금값(금 사면)으로 읽던 것."""
    left = spelled(question, town)
    if left is None or re.match(r"\s*서면\s", question) or re.search(r"약국|소아과", left) or not EXACT.fullmatch(left):  # 약국과 소아과는 따로 센 자료가 있다(around.exact)
        return None
    r = reply(question, town)
    return r if r and r["됨"] else None


def reply(question, town):
    r = named(_reply(question, town), question)
    return r if r is None else {"예시": [q for q in TOWN_ASKS if q != question]} | r if r["됨"] else r


CROWD = r"너무\s*(?:많|적)\S*(?:\s*(?:거|것)\S*)?(?:\s*(?:아냐|아니야|아닌가|아니에요|아닌지)\S*)?|(?:많|적)은\s*(?:편|거\s*(?:아냐|아니야|맞))\S*(?:\s*(?:아냐|아니야|아닌가)\S*)?"  # 「카페 너무 많은 거 아냐?」


def _reply(question, town):
    r = _plain(re.sub(CROWD, "많아", question), town) if re.search(CROWD, question) and not re.search(rf"{MOST}|동네|어디|곳", question) else None
    if not r or not r["됨"]:
        return _plain(question, town)
    m = re.search(r"주민 ([\d,]+)명에 한 곳꼴입니다\. 전국 평균은 ([\d,]+)명", r["답"])
    if not m:
        return _plain(question, town)
    a, b = (int(x.replace(",", "")) for x in m.groups())
    front = f"주민 수에 비하면 전국 평균{'과 비슷합니다' if abs(a / b - 1) < .05 else '보다 많은 편입니다' if a < b else '보다 적은 편입니다'}. "
    n = r["답"].index(next(s for s in re.split(r"(?<=\.) ", r["답"]) if "곳 있습니다" in s))
    return r | {"답": r["답"][:n] + front + r["답"][n:] + " 다른 동네에서 오는 손님까지 생각하면 많은지 적은지는 이 숫자만으로 알 수 없습니다."}


def _plain(question, town):
    q = re.sub(r"고령\s*(?:인구|층|자|화)", "노인 인구", question.strip())  # 「고령인구」를 경북 고령군으로 읽지 않게
    if re.search(OTHER, q):
        return None
    q = re.sub(r"(?:나이|연령)(?:이|가|는)?\s*((?:제일|가장)\s*)?(?:많은|높은)\s*(?=(?:동네|곳|도시|구|시|군|동|지역|데|시군구|시도)(?=[은는이가의\s?.!]|$))", r"\1늙은 ", q)
    q = re.sub(r"(?<=\s)(?:나이|연령)(?:이|가|는)?\s*((?:제일|가장|더)\s*)?(많|적|어[리려린])\S*\s*[?.!]*$", lambda m: (m[1] or "") + ("늙었어" if m[2] == "많" else "젊어"), q) if re.search(r"어디|어느|중에?", q) else q
    q = re.sub(r"^\s*어디가\s+(?=(?:제일|가장)\s*(?:늙은|젊은)\s*(?:동네|곳|도시|구|시|군|동|지역|데))", "", q)
    quiet = re.search(r"(?:한산|한적|조용)한(?=\s*(?:구|군|시|시군구|동네|동)(?=[은는이가의\s?.!]|$))", q)
    if quiet:  # 얼마나 한적한지를 잰 자료는 없다
        a = _plain(re.sub(r"인구(?:수)?(?:로|를|만)?\s*(?:보면|따지면|봤을\s*때)?", " ", q.replace(quiet[0], "사람이 제일 적게 사는")), town)
        return a and (a | {"답": "얼마나 한적한지를 잰 자료는 없어, 사는 사람이 적은 곳으로 답합니다. " + a["답"]} if a["됨"] else a)
    kept = m[1] or m[2] if (m := re.search(KEPT, q)) else ""
    q = re.sub(KEPT, "늘어난" if kept == "줄" else "줄어든", q)
    whats = ask_what(q)
    why = next(((m[0], say) for pat, say in NOT if (m := re.search(pat, q))), None)
    about = re.search(ABOUT, q)
    if not whats and not about and not (why and re.search(rf"{POP}|{SHOP}|{JOB}|동네|동에", q)):
        return None
    if town is None:
        return _no("동네 자료를 아직 받지 못했습니다.") if whats else None
    if why:
        return _no(f"「{' '.join(why[0].split())}」 때문에 이 질문에는 답하지 못합니다. {why[1]}")
    none = bool(whats and whats[0][0] == "가게" and re.search(NONE, q))
    q = re.sub(NONE, " 제일 적은 ", q) if none else q
    cut, gone, q = without(town, q)
    places, rest = town.find(q)
    if isinstance(places, str):
        return _no(f"{eun(rest)} 2026년 7월에 {places}로 바뀌었습니다. 새 이름으로 물어보세요.")
    if not whats and not places:
        return None
    before = whats and whats[0][1] == "인구" and town.month["앞인구"] and re.search(r"(?:작년|지난해)(?!\s*(?:보다|대비|에\s*비))", rest)
    left = [w for w in unread(rest) if not (before and w in ("작년", "지난해"))]
    lost = [w for w in left if re.fullmatch(r"[가-힣]{1,6}\d*(?:동|구|군|읍|면|리)(?:에서?|에는|은|는|이|가)?", w)]
    if re.search(r"(?<![가-힣])(?:우리|저희|내가|제가|이|울)\s*(?:사는\s*)?(?:동네|동|곳)", q) and not places:
        return _no(f"어느 동네인지 알 수 없습니다. 동네 이름을 넣어 물어보세요. 예: 「{TOWN_ASKS[0]}」")
    if left and not lost and not places:
        return _no(f"「{left[0]}」{'은' if (ord(left[0][-1]) - 0xAC00) % 28 else '는'} 알아듣지 못했습니다. 동네마다 사람, 가게, 일하는 사람이 얼마나 되는지는 답할 수 있습니다. 예: 「{TOWN_ASKS[1]}」")
    if lost:
        w = re.sub(rf"(?<=[동구군읍면리])(?:{PART})+$", "", (lost or left)[0])
        return _no(f"「{w}」{'은' if (ord(w[-1]) - 0xAC00) % 28 else '는'} 찾지 못했습니다. 동네는 주민센터가 맡는 행정동 이름으로만 답할 수 있습니다. 예: 「{TOWN_ASKS[0]}」")
    # 이름이 같은 곳이 여럿이면 하나가 훨씬 클 때만 그곳으로 답하고, 아니면 모두 보인다
    said, tell = [], ""
    for c in places:
        c = sorted(c, key=lambda x: -town.total(x[1], ["인구"]))
        if len(c) > 1 and town.total(c[0][1], ["인구"]) < 5 * town.total(c[1][1], ["인구"]):
            if whats and len(places) == 1 and all(x[0] == "시군구" for x in c) and re.search(rf"(?:{MOST})[^?]*(?:{MANY}|{FEW}|사는)[^?]*(?:동네|동|곳|데)(?=[은는이가의\s?.!]|$)", q):
                return tops(town, c, whats[0], q)
            return several(town, c, whats[0] if whats else ("인구", "인구", ["인구"], ""))
        if len(c) > 1:
            tell = f"같은 이름이 {town.label(*c[1])}{' 등' if len(c) > 2 else ''}에도 있지만, 사람이 가장 많은 곳으로 답합니다. "
        if c[0] not in said:
            said.append(c[0])
    ahead = re.search(AHEAD, q) and not re.search(r"많|적", q)
    front = lead([w for w in left if not (ahead and re.search(AHEAD, w))])
    if ahead:
        front += "앞으로 어떻게 바뀔지는 이 자료로 알 수 없어 지금 수로 답합니다. "
    if whats and re.search(r"(?<![가-힣])왜|이유|원인|까닭", q):
        front += "왜 그런지는 이 자료로 알 수 없어 지금 수와 1년 사이의 변화로 답합니다. "
    if whats and whats[0][0] != "인구" and re.search(CHANGE, q):
        front += f"{_ga('가게' if whats[0][0] == '가게' else '일자리')} 늘었는지 줄었는지는 이 자료로 알 수 없어 지금 수만 답합니다. "
    elif whats and whats[0][0] == "인구" and whats[0][1] != "인구" and re.search(rf"{GREW}|{SHRANK}", q):
        front += "나이나 성별로 늘었는지 줄었는지는 아직 계산해 두지 않아 지금 수만 답합니다. "
    if whats and whats[0][0] == "인구" and whats[0][1] not in ("인구", "남자", "여자") and re.search(r"여자|여성|남자|남성", q):
        front += "나이와 성별을 함께 나누어 세어 두지는 않아 남자와 여자를 합친 수로 답합니다. "
    if whats and whats[0][1] in ("10대", "20대") and "학생" in q:
        front += f"학교에 다니는 학생을 센 자료는 동네마다 없어 그곳에 사는 {whats[0][1]}로 답합니다. "
    whole = ("나라", frozenset(town.t.index))
    where = said[0] if said else whole
    ranked = re.search(rf"(?:{MOST})[^?]*(?:{MANY}|{FEW}|{GREW}|{SHRANK}|사는|몰려|몰린|젊|늙)|(?:{MANY}|{FEW}|{GREW}|{SHRANK}|젊은|몰린)\S*\s*(?:있는\s*|사는\s*)?(?:동네|곳|동|구|시|군|도시|지역|시군구|시도)(?=[은는이가의\s?.!]|$)|(?:어느|어떤|무슨)\s*(?:동네|곳|동|구|시|군|도|도시|지역)|어디(?:가|에|야|지|인|예|일)?|순위|순서|(?:동|구|시도|지역|시군구|동네)\s*별", q) or (bar(q) or part_bar(q)) and re.search(r"(?:넘|이상|이하|미만|되|돼|많|적|높|낮)\S*\s*(?:도시|시군구|동네|지역|곳|데|[시군구동](?![가-힣])|시도|광역시)", q) or not said and whats and re.search(METRO, q)
    if len(said) > 1:
        a = versus(town, said, whats or [("인구", "인구", ["인구"], "")], q)
        extra = whats[1:]
    elif about and said and (not whats or whats[0][1] == "가게" and "상권" in q):
        a, extra = summary(town, *where), []
    elif ranked and whats and (where[0] != "동" or len(where[1]) > 1 and re.search(rf"(?:{MOST})|많은|적은", q)):  # 「송도에서 학원 제일 많은 동네」는 송도1~5동끼리 비교한다
        a, extra = rank(town, *where, q, whats[0], cut, gone, kept), whats[1:]
    else:
        if whats and whats[0][1] == "인구" and (over := passed(town, *where, q)):
            front += over
        parts = [one(town, *where, w, q) for w in whats[:3]]
        if parts[0] is None:
            return _no(NO_SHOP + " 구나 시 이름으로 물어보면 답할 수 있습니다.")
        parts = [(p, w) for p, w in zip(parts, whats) if p]
        a = _out(" ".join(p[0] for p, _ in parts), f"{town.label(*where)}의 {', '.join(w[1] for _, w in parts)}", [x for p, _ in parts for x in [*p[1], ""]][:-1] if parts[0][0][1] else [],
                 [c for p, _ in parts for c in p[2]], list(dict.fromkeys(w[0] for _, w in parts)))
        extra = whats[3:]
    if none and a["됨"] and ranked and where[0] != "동" and len(said) < 2:
        a = empty(town, *where, whats[0], a)
    if extra:
        front = lead([w[1] for w in extra]) + front
    if a["됨"]:
        a["답"] = front + tell + a["답"]
    return a


NONE = r"\s*(?:(?:하나|한\s*(?:곳|개))도\s*)?없는\s*(?=(?:동네|동|곳|데|지역|시군구|[구군시])(?=[은는이가의\s?.!]|$))"


def empty(town, level, rows, what, a):
    """「약국 없는 동네」: 한 곳도 없는 동이 있으면 그 이름들로 답하고, 없으면 그렇다고 말한 뒤 가장 적은 곳(a)을 잇는다."""
    unit = "시군구" if "동마다" not in a["읽은 뜻"] and "동네마다" not in a["읽은 뜻"] else "동"
    v = {k: town.total(rs, what[2]) for k, (_, rs) in groups(town, rows, unit).items()}
    thing = re.search(r"의 (\S+?)마다", a["읽은 뜻"])[1] if unit == "시군구" else "동네"
    v = {k: x for k, x in v.items() if thing not in ("구", "군") or k.endswith(thing)} if level == "나라" else v
    zero, name, where = [k for k, x in v.items() if x == 0], what[1], town.label(level, rows)
    if not zero:
        return a | {"답": f"{where}에 {_ga(name)} 한 곳도 없는 {eun(thing)} 없습니다. " + a["답"]}
    text = (f"{where}에서 {_ga(name)} 한 곳도 없는 {eun(thing)} {'읍, 면, 동 ' if thing == '동네' else ''}{sum(x is not None for x in v.values()):,}곳 가운데 {len(zero):,}곳입니다. {', '.join(zero[:5])}{' 등입니다' if len(zero) > 5 else '입니다'}. "
            f"{when(town.month['가게'])} 말 상가 자료로 셌고, 자료에 아직 오르지 않은 가게가 있을 수 있습니다." + (f" {what[3]}" if what[3] else ""))
    return _out(text, f"{where}에서 {_ga(name)} 없는 {thing}", _table([thing], [(k,) for k in zero[:100]]), [], ["가게"])


def passed(town, level, rows, q):
    """「수원 인구 100만 넘어?」의 첫 문장. 사람 수를 숫자와 견주지 않았으면 빈 문자열."""
    cut = bar(q)
    if not cut:
        return ""
    more = town.total(rows, ["인구"]) > cut[0]
    return f"{town.label(level, rows)} 인구는 {cut[1]} 명{'이 넘습니다' if more else '을 넘지 않습니다'}. "


def one(town, level, rows, what, q):
    kind, name, cols, note = what
    r = people(town, level, rows, name, cols, q) if kind == "인구" else shops(town, level, rows, name, cols) if kind == "가게" else jobs(town, level, rows)
    return r and (r[0] + (f" {note}" if note else ""), *r[1:])


def tops(town, cands, what, q):
    """「중구에서 카페 제일 많은 동」. 이름이 같은 구가 여러 도시에 있으면 도시마다의 1위를 나란히 말한다."""
    kind, name, cols, note = what
    few, out = bool(re.search(FEW, q)) and not re.search(r"많", q), []
    for level, rows in cands:
        vals = {k: x for k, (_, rs) in groups(town, rows, "동").items() if (x := town.total(rs, cols)) is not None}
        if vals:
            k = (min if few else max)(vals, key=vals.get)
            out.append((town.label(level, rows), k.split()[-1], vals[k]))
    out.sort(key=lambda x: -x[2])
    gu = cands[0] and town.label(*cands[0]).split()[-1]
    who = "사는 사람이" if name == "인구" else "일하는 사람이" if kind == "일자리" else _ga(name)
    text = (f"{eun(gu)} {len(out)}개 도시에 있어 도시마다 {who} 가장 {'적은' if few else '많은'} 동을 답합니다. " + ", ".join(f"{a} {b}({x:,.0f}{COUNTED[kind]})" for a, b, x in out)
            + f"입니다. {when(town.month[kind])} {'기준' if kind == '일자리' else '말 기준'}입니다." + (f" {note}" if note else ""))
    return _out(text, f"여러 도시의 {gu}에서 {who} 가장 {'적은' if few else '많은'} 동", _table(["구", "동", name], [(a, b, f"{x:,.0f}{COUNTED[kind]}") for a, b, x in out]), [], [kind])


def several(town, cands, what):
    """「중앙동 인구」처럼 같은 이름이 여러 곳일 때."""
    kind, name, cols, note = what
    v = [(town.label(*c), town.total(c[1], cols), c[1]) for c in cands]
    late = [k for k, x, _ in v if x is None]
    v = [(k, town.total(rs, ["인구"]) - x if name == "여자" else x) for k, x, rs in v if x is not None]
    if not v:
        return _no("이름이 같은 곳이 여럿입니다. 시나 구 이름을 함께 적어 주세요.")
    v.sort(key=lambda x: -x[1])
    u = COUNTED[kind]
    text = (f"이름이 같은 곳이 {len(cands)}곳 있습니다. {name if name != '직장인' else '일하는 사람'}{'은' if kind == '일자리' or (ord(name[-1]) - 0xAC00) % 28 else '는'} " + ", ".join(f"{k} {x:,.0f}{u}" for k, x in v[:5])
            + (" 순입니다. " if len(v) > 5 else "입니다. ") + f"시나 구 이름을 함께 적으면 더 자세히 답합니다. {when(town.month[kind])} {'기준' if kind == '일자리' else '말 기준'}입니다.")
    text += f" {note}" if note else ""  # 치킨집만 센 것이 아니라 간이 음식점을 모두 센 것이면 여기서도 밝힌다
    if late:
        text += f" {late[0]}은 최근에 나뉘어 이 자료에 아직 따로 나오지 않습니다."
    return _out(text, "이름이 같은 곳", _table(["곳", name], [(k, f"{x:,.0f}{u}") for k, x in v]), [], [kind])
