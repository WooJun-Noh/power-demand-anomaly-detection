"""주가와 집값에 영향을 줄 수 있는 세상의 흐름 목록. 기사를 나누고, 수치를 잇고, 회사마다 무엇에 영향받는지를 적을 때 모두 이 표를 쓴다.

흐름마다 [갈래, 「강해진다」의 뜻, 누가 영향받나, 바로 재는 수치, 우리말 기사를 고르는 말, 영어 기사를 고르는 말].
- 회사 이름은 넣지 않는다. 이름이 안 나오는 기사를 잡으려는 것이다. 다만 그 회사가 곧 흐름인 것(엔비디아, 오픈AI, 연준)은 넣는다.
- 고르는 말은 후보를 넓게 잡는 데만 쓴다. 정말 그 흐름의 기사인지와 강해지는지 약해지는지는 flows_read.py가 나눈다.
- 차례를 바꾸지 않는다. 쌓아 둔 자료가 이름으로 잇는다. 새 흐름은 끝에 더한다.
HOME에 든 것은 집값에도 쓴다.
"""

import re

F = {
    # 반도체와 AI
    "메모리 값": ("반도체 · AI", "D램 · 낸드 · HBM의 값과 수요가 오름", "메모리 회사와 그 장비 · 소재 · 부품 회사", "반도체 수출액, D램 수출물가", r"메모리|D램|디램|낸드|HBM|DDR\d|eSSD|SSD 가격|반도체 (?:가격|업황|수요|수출|호황|불황|겨울|슈퍼사이클|재고|감산)|슈퍼사이클", r"memory (?:chip|price|maker|market|shortage|demand)\w*|\bhbm\b|\bd-?ram\b|\bnand\b"),
    "AI · 데이터센터 투자": ("반도체 · AI", "큰 회사들이 AI와 데이터센터에 돈을 더 씀", "반도체, 전력기기, 냉각, 통신장비, 건설", "미국 반도체 지수", r"데이터센터|데이터 센터|AI ?(?:투자|인프라|서버|거품|버블|수요|팩토리|열풍)|하이퍼스케일|빅테크.*(?:투자|설비|지출)|설비투자|캐팩스|CAPEX|스타게이트|오픈AI|챗GPT|생성형 AI|앤트로픽|딥시크", r"data cent(?:er|re)|hyperscaler|capex|\bai (?:spending|boom|bubble|infrastructure|investment|demand|chip|server)|openai|anthropic|deepseek|stargate"),
    "엔비디아와 AI 칩": ("반도체 · AI", "AI 칩의 판매와 실적이 좋아짐", "HBM, 기판, 검사 장비 회사", "미국 반도체 지수", r"엔비디아|젠슨 ?황|\bGPU\b|\bTPU\b|\bNPU\b|브로드컴|\bAMD\b|AI ?(?:반도체|칩|가속기)", r"nvidia|jensen huang|broadcom|\bamd\b|\bgpus?\b|ai chips?|ai accelerators?"),
    "파운드리 경쟁": ("반도체 · AI", "국내 파운드리의 수주와 수율이 좋아짐", "위탁 생산, 설계, 후공정 회사", "기사", r"파운드리|TSMC|위탁생산|\d나노|수율|인텔.*(?:공정|반도체)|팹리스|라피더스", r"\bfoundry\b|tsmc|contract chipmak|2[- ]?nm|3[- ]?nm|rapidus"),
    "반도체 공장 짓기": ("반도체 · AI", "반도체 공장과 장비에 쓰는 돈이 늘어남", "장비 · 소재 · 클린룸 · 건설 회사", "기사", r"반도체.*(?:공장|증설|착공|클러스터|장비|소부장|보조금|투자)|\bASML\b|\bEUV\b|칩스법|팹 (?:건설|투자|증설)", r"chip (?:plant|factory|equipment|subsid)|chips act|asml|\beuv\b|wafer fab|semiconductor (?:plant|factory|equipment|subsid)"),
    "반도체 수출 통제": ("반도체 · AI", "수출을 막는 규제가 세짐", "중국에 공장이나 손님이 있는 반도체 회사", "기사", r"수출 ?(?:통제|규제|제한|금지)|대중 ?(?:반도체|제재|규제)|반도체.*(?:규제|제재|관세|품목관세)|화웨이|SMIC|CXMT|YMTC|검증된 최종사용자|\bVEU\b", r"export (?:control|curb|ban|restriction)|chip (?:ban|curb|tariff)|huawei|\bsmic\b|\bcxmt\b|entity list"),
    "스마트폰과 PC 판매": ("반도체 · AI", "스마트폰과 PC가 더 팔림", "부품, 카메라, 기판, 디스플레이 회사", "기사", r"스마트폰.*(?:출하|판매|시장|점유율|수요)|아이폰|갤럭시 ?(?:S|Z|폴드|플립)|폴더블|PC ?(?:출하|시장|수요)|애플.*(?:신제품|판매|공급망|출시)", r"smartphone (?:shipment|sale|market|demand)s?|iphone|foldable|pc (?:shipment|sale|market)s?"),
    "디스플레이": ("반도체 · AI", "패널 값과 OLED 수요가 오름", "패널, 소재, 장비 회사", "기사", r"OLED|올레드|LCD|디스플레이|패널 (?:가격|값)|마이크로 ?LED|BOE", r"\boled\b|\blcd\b|display panel|microled|\bboe\b"),
    "로봇과 자동화": ("반도체 · AI", "로봇에 돈과 주문이 몰림", "로봇, 감속기, 센서, 자동차 회사", "기사", r"로봇|휴머노이드|피지컬 ?AI|스마트 ?팩토리|스마트공장|자동화 설비|협동로봇", r"humanoid|robotics?|\brobots?\b|physical ai|factory automation"),
    "자율주행": ("반도체 · AI", "자율주행이 앞당겨짐", "차 부품, 센서, 지도, 소프트웨어 회사", "기사", r"자율주행|로보택시|라이다|\bFSD\b|커넥티드카|\bSDV\b|웨이모", r"self-driving|autonomous (?:vehicle|driving|car)s?|robotaxi|lidar|waymo"),
    "통신망 투자": ("반도체 · AI", "통신망에 돈을 더 씀", "통신장비, 광통신, 통신사", "기사", r"5G|6G|통신장비|광통신|주파수 (?:경매|할당)|기지국|통신망 투자|단말기 유통|단통법|통신비", r"\b5g\b|\b6g\b|telecom equipment|spectrum auction|optical network"),
    "소프트웨어와 클라우드": ("반도체 · AI", "기업과 정부가 소프트웨어에 돈을 더 씀", "소프트웨어, 클라우드, 시스템 통합 회사", "기사", r"클라우드|\bSaaS\b|소프트웨어 (?:시장|산업|수요|투자)|디지털 ?(?:전환|정부|교과서)|소버린 ?AI|AI ?(?:에이전트|기본법|국가대표|모델)|공공 SW", r"cloud (?:computing|spending|revenue)|\bsaas\b|software (?:stocks?|spending)|sovereign ai|ai agents?"),
    "해킹과 보안": ("반도체 · AI", "큰 해킹이나 정보 유출이 일어남", "보안 회사(좋음), 통신 · 유통 · 금융(나쁨)", "기사", r"해킹|정보 ?유출|랜섬웨어|사이버 ?(?:공격|보안|위협)|보안 ?사고|디도스|유심", r"cyber ?(?:attack|security)|ransomware|data breach|\bhack(?:ed|ers?|ing)?\b"),
    "양자와 우주": ("반도체 · AI", "양자컴퓨터와 우주 개발에 돈이 몰림", "양자, 위성, 발사체 회사", "기사", r"양자 ?(?:컴퓨|기술|암호|내성|산업)|누리호|발사체|위성|우주 ?(?:항공|산업|청|탐사|발사)|스페이스X|스타링크|저궤도", r"quantum (?:comput|tech|stock)\w*|satellites?|spacex|starlink|rocket launch|artemis"),
    # 에너지와 원자재
    "국제 유가": ("에너지 · 원자재", "기름값이 오름", "정유(좋음), 항공 · 화학 · 해운(나쁨)", "브렌트유 값", r"국제 ?유가|유가 (?:상승|하락|급등|급락|폭등|폭락)|원유|산유국|OPEC|오펙|브렌트|\bWTI\b|셰일|감산 합의|정제마진|배럴", r"\bopec\b|oil prices?|crude|brent|\bwti\b|barrels?|refining margin|shale oil"),
    "가스와 LNG": ("에너지 · 원자재", "가스값이 오름", "가스 공급, LNG 기자재, 발전 회사", "천연가스 값", r"천연가스|LNG|가스 ?(?:가격|요금|대란|수급)|도시가스|알래스카 (?:가스|LNG)|가스관|노르트스트림", r"natural gas|\blng\b|gas prices?|nord stream|henry hub"),
    "전기요금과 전력 정책": ("에너지 · 원자재", "전기요금이 오름", "전력 공기업(좋음), 전기를 많이 쓰는 회사(나쁨)", "전력 도매가격", r"전기 ?요금|전기료|연료비 ?조정|전력 ?(?:도매|시장|기본계획|수급|거래소)|\bSMP\b|한전.*(?:적자|부채|요금)|산업용 전기", r"electricity (?:price|tariff|bill|rate)s?|power prices?"),
    "전력망과 변압기": ("에너지 · 원자재", "전력기기와 전선의 주문이 늘어남", "변압기, 전선, 차단기, ESS 회사", "구리값, 기사", r"변압기|전력망|송전|전선|초고압|전력 ?(?:기기|인프라|설비|케이블)|해저 ?케이블|배전|HVDC|\bESS\b|에너지저장|슈퍼사이클.*전력|전력난|전력 수요", r"transformers? (?:shortage|demand|order)|power grid|transmission line|grid (?:upgrade|investment)|power demand|energy storage|subsea cable|blackout"),
    "원자력": ("에너지 · 원자재", "원전을 더 짓기로 함", "원전 기자재, 설계, 시공, 정비 회사", "기사", r"원전|원자력|\bSMR\b|소형모듈|체코.*(?:원전|수주)|웨스팅하우스|신한울|탈원전|우라늄|핵연료", r"nuclear (?:power|plant|energy|reactor)s?|\bsmrs?\b|small modular reactor|westinghouse|uranium"),
    "태양광과 풍력": ("에너지 · 원자재", "재생에너지 보급과 지원이 늘어남", "태양광, 풍력, 개발 회사", "기사", r"태양광|풍력|재생 ?에너지|신재생|폴리실리콘|해상풍력|RE100|\bREC\b|영농형|햇빛연금", r"solar (?:panel|power|industry|stock|tariff|farm|energy)s?|wind (?:farm|power|turbine)s?|offshore wind|renewable|polysilicon"),
    "수소": ("에너지 · 원자재", "수소 사업과 지원이 늘어남", "연료전지, 수소차, 충전소 회사", "기사", r"수소 ?(?:경제|차|전지|충전|생산|발전|산업|법|버스|트럭|환원|에너지|도시)|연료전지|그린수소|청정수소|암모니아 (?:발전|혼소)", r"hydrogen|fuel cells?"),
    "탄소와 환경 규제": ("에너지 · 원자재", "환경 규제가 세짐", "철강 · 시멘트 · 화학(나쁨), 폐기물 · 측정(좋음)", "기사", r"탄소 ?(?:배출|중립|국경|세|포집)|배출권|\bCBAM\b|온실가스|\bESG\b|플라스틱 규제|일회용품|폐기물|재활용|폐배터리|매립|미세플라스틱|녹색분류", r"carbon (?:price|tax|market|border|capture)|\bcbam\b|emissions? trading|plastic ban|waste management|recycling"),
    "구리와 비철금속": ("에너지 · 원자재", "구리 · 아연 · 알루미늄 값이 오름", "전선, 비철 제련, 동박 회사", "구리 선물 ETF", r"구리 ?(?:가격|값)|동값|비철|아연|알루미늄|전기동|주석 가격|런던금속거래소|\bLME\b", r"\bcopper\b|\bzinc\b|aluminii?um|base metals?|\blme\b"),
    "철강 값과 수요": ("에너지 · 원자재", "철강 값이 오르고 수요가 늘어남", "철강, 강관 회사(좋음), 조선 · 건설(나쁨)", "철강 수출액", r"철강|열연|후판|철근|철광석|강관|조강|중국산 (?:철|후판|저가)|고로|전기로|반덤핑", r"\bsteel\b|iron ore|anti-dumping"),
    "석유화학 업황": ("에너지 · 원자재", "화학 제품의 벌이가 좋아짐", "석유화학, 타이어, 섬유 회사", "석유화학 수출액", r"석유화학|석화|에틸렌|나프타|\bNCC\b|스프레드|합성고무|프로필렌|스판덱스|PVC|ABS 수지", r"petrochemical|ethylene|naphtha|plastics? (?:demand|glut)"),
    "희토류와 핵심 광물": ("에너지 · 원자재", "광물을 구하기 어려워지거나 값이 오름", "자석, 배터리, 방산, 광산 지분 회사", "기사", r"희토류|핵심 ?광물|텅스텐|갈륨|게르마늄|흑연|안티모니|망간|몰리브덴|자원 ?(?:무기화|개발|안보)|영구자석", r"rare earths?|critical minerals?|tungsten|gallium|germanium|graphite|antimony"),
    "금과 은": ("에너지 · 원자재", "금값과 은값이 오름", "귀금속, 제련, 전당 · 거래 회사", "금값", r"금값|금 ?시세|은값|은 ?시세|골드바|금 ?가격|안전자산|국제 금|금 현물", r"gold (?:price|hit|record|rall|fall|rise)s?|silver price|bullion|safe[- ]haven"),
    "곡물과 식품 원료": ("에너지 · 원자재", "밀 · 콩 · 설탕 · 커피 값이 오름", "사료(좋음), 제분 · 제과 · 식품(나쁨)", "곡물 ETF", r"곡물|밀 ?(?:가격|값)|밀가루|옥수수|대두|콩 ?(?:가격|값)|설탕|원당|코코아|커피 원두|원두 ?(?:가격|값)|팜유|사료|비료|애그플레이션|식량", r"\bwheat\b|\bcorn prices?|soybeans?|grain|\bsugar\b|\bcocoa\b|coffee prices?|palm oil|fertili[sz]er|food prices?"),
    # 배터리와 차
    "전기차 수요": ("배터리 · 차", "전기차가 더 팔리고 지원이 늘어남", "배터리, 양극재, 부품, 충전기 회사", "기사", r"전기차|캐즘|배터리 ?(?:수요|시장|공장|합작|점유율|업황)|2차 ?전지|이차 ?전지|양극재|음극재|분리막|전해액|\bIRA\b|인플레이션 감축법|테슬라|충전 ?(?:인프라|사업자)", r"electric (?:vehicle|car)s?|\bevs?\b|tesla|ev (?:sales|battery|tax credit)|\bbyd\b|\bcatl\b|cathode|inflation reduction act"),
    "리튬과 니켈 값": ("배터리 · 차", "배터리 광물 값이 오름", "양극재, 배터리, 광물 지분 회사", "기사", r"리튬|니켈|코발트|탄산리튬|염호|전구체", r"\blithium\b|\bnickel\b|\bcobalt\b"),
    "배터리 안전과 새 기술": ("배터리 · 차", "불이 나거나 새 배터리가 가까워짐", "배터리 소재, 소화, 검사 회사", "기사", r"배터리 ?(?:화재|안전|교체|실명제)|전기차 ?(?:화재|포비아)|전고체|\bLFP\b|4680|나트륨 ?(?:이온|배터리)|열폭주", r"battery fire|solid-state batter|\blfp\b|sodium-ion"),
    "자동차 판매": ("배터리 · 차", "자동차가 더 팔림", "완성차, 부품, 타이어, 강판 회사", "자동차 수출액", r"자동차 ?(?:판매|수출|시장|생산|업계|산업|부품)|신차|완성차|하이브리드차?|중고차|개별소비세|개소세|美 ?판매|미국 판매", r"auto(?:mobile)? sales|car sales|automakers?|hybrid (?:car|vehicle)s?|auto parts"),
    # 배와 하늘과 길
    "배 주문": ("운송 · 조선", "배 주문과 배값이 오름", "조선, 선박 엔진, 기자재, 피팅 회사", "선박 수출액", r"선박 ?(?:수주|발주|교체|엔진)|조선 ?(?:업|소|3사|빅3|업황|호황|해양)|신조선가|LNG선|LNG운반선|컨테이너선|슈퍼사이클.*조선|마스가|MASGA|미 해군.*(?:MRO|함정)|\bMRO\b|해양플랜트|FLNG", r"shipbuild\w*|shipyards?|new ?build(?:ing)? (?:price|order)s?|navy ship|lng carriers?"),
    "해운 운임": ("운송 · 조선", "배로 나르는 값이 오름", "해운(좋음), 수출 · 타이어 · 가전(나쁨)", "기사", r"해상 ?운임|해운|운임 ?(?:지수|급등|상승|하락)|\bSCFI\b|\bBDI\b|컨테이너 (?:운임|대란)|벌크선|물류 ?대란|홍해|수에즈|파나마 운하|후티", r"freight rates?|shipping (?:rate|cost|line|industry|stock)s?|container (?:rate|ship)s?|baltic dry|red sea|suez|panama canal|houthi"),
    "여행과 항공": ("운송 · 조선", "여행객이 늘어남", "항공, 여행, 호텔, 카지노, 면세 회사", "출입국 기사", r"여행 ?(?:수요|객|업계|사)|항공 ?(?:권|사|업계|수요|여객|화물|운임)|해외여행|국제선|유류할증료|관광 ?(?:객|산업)|입국자|출국자|무비자|호텔 ?(?:업계|객실)|카지노", r"airlines?|air (?:travel|fare|cargo)s?|tourism|tourist arrivals|visa-free|jet fuel|casino"),
    "공급망과 물류": ("운송 · 조선", "물건과 부품을 구하기 어려워짐", "물류(좋음), 수입 부품을 쓰는 회사(나쁨)", "기사", r"공급망|물류 ?(?:차질|센터|파업)|화물연대|요소수|부품 ?(?:부족|대란|수급)|항만 ?(?:파업|적체)|택배|철도 ?파업|수급 ?(?:난|불안|차질)", r"supply chains?|port strike|parts shortage|chip shortage|logistics"),
    # 안보와 나라 사이
    "전쟁과 무기 수출": ("안보 · 무역", "무기 주문과 국방비가 늘어남", "방위산업, 탄약, 항공, 부품 회사", "기사", r"방산|방위산업|무기 ?(?:수출|체계|지원)|국방비|국방예산|K9|K2 ?전차|천궁|자주포|미사일|전투기|KF-?21|나토|재무장|폴란드.*(?:수출|계약)|탄약|드론|전쟁|휴전|종전", r"defen[cs]e (?:spending|budget|contract|stock|industr)\w*|arms (?:deal|sale|export)s?|howitzer|fighter jets?|air defen[cs]e|\bnato\b|rearm|missiles?|ceasefire|\bdrones?\b"),
    "우크라이나 재건": ("안보 · 무역", "전쟁이 끝나고 다시 지을 일이 늘어남", "건설기계, 건자재, 철도 회사", "기사", r"우크라|러우|러시아.*(?:종전|휴전|협상|제재)|재건 ?(?:사업|주|협력)", r"ukraine (?:reconstruction|rebuild|peace|ceasefire)|russia.*(?:ceasefire|peace|sanction)"),
    "중동 정세": ("안보 · 무역", "중동의 긴장이 커짐", "정유 · 방산(좋음), 항공 · 건설(나쁨)", "브렌트유 값", r"중동|이스라엘|이란|하마스|헤즈볼라|가자|호르무즈|사우디|네옴|UAE|카타르", r"middle east|israel|\biran\b|hamas|hezbollah|hormuz|saudi|\bgaza\b"),
    "남북 관계": ("안보 · 무역", "북한과의 긴장이 커짐", "방산(긴장), 대북 사업 · 철도(화해)", "기사", r"북한|김정은|대북|남북|개성공단|금강산|북미 ?(?:회담|정상)|오물풍선|비핵화|DMZ|접경", r"north korea|kim jong[- ]un|pyongyang"),
    "미국 관세와 무역 협상": ("안보 · 무역", "관세가 오르거나 늘어남", "자동차, 철강, 가전, 부품 등 수출 회사", "기사", r"관세|무역 ?(?:협상|전쟁|합의|장벽|법)|통상 ?(?:협상|압박|교섭|본부)|보호무역|대미 ?(?:투자|수출|협상)|상호관세|무역확장법|슈퍼 ?301|한미 ?FTA|\bUSMCA\b", r"tariffs?|trade (?:war|deal|talks?|deficit|barrier)|section (?:232|301)|protectionis|import dut"),
    "미국과 중국의 다툼": ("안보 · 무역", "두 나라의 다툼이 커짐", "중국에 팔거나 중국과 겨루는 회사", "기사", r"미중|美中|미·중|대만 ?(?:해협|침공|문제|유사)|탈중국|디커플링|틱톡|시진핑.*트럼프|트럼프.*시진핑|생물보안법|바이오보안법|경제안보", r"(?:us|u\.s\.)[- ]china|china.{0,20}(?:tension|retaliat|decoupl|ban)|taiwan strait|biosecure"),
    # 돈과 경기
    "미국 금리": ("돈 · 경기", "미국이 금리를 올리거나 높게 둠", "성장주 · 바이오 · 건설(나쁨), 은행 · 보험(좋음)", "미국 국채 ETF", r"연준|\bFOMC\b|\bFed\b|파월|미국 ?(?:금리|기준금리|국채)|美 ?(?:금리|국채|기준금리)|빅컷|긴축|점도표|잭슨홀|테이퍼링|매파|비둘기파|양적", r"federal reserve|\bfed\b|\bfomc\b|powell|rate (?:cut|hike)s?|treasury yields?|jackson hole|taper|quantitative"),
    "한국 금리": ("돈 · 경기", "우리 금리가 오름", "은행 · 보험(좋음), 건설 · 리츠 · 증권(나쁨)", "국고채 금리, 기준금리", r"기준금리|금통위|금융통화위|한은.*금리|한국은행.*금리|국고채|시장 ?금리|대출 ?금리|예금 ?금리|주담대 ?금리|코픽스|금리 ?(?:인하|인상|동결|상승|하락)|회사채 금리", r"bank of korea|korea.{0,15}(?:rate (?:cut|hike)|interest rate)"),
    "환율": ("돈 · 경기", "달러가 비싸짐(원화 값이 떨어짐)", "수출(좋음), 항공 · 음식료 · 원료 수입(나쁨)", "원 · 달러 환율", r"환율|원[·/]달러|원화 ?(?:가치|약세|강세)|강달러|달러 ?(?:강세|약세|인덱스)|외환 ?(?:당국|보유|시장)|통화스와프", r"dollar (?:index|strength|rise|fall|rall|slip)\w*|\bwon\b.{0,20}(?:dollar|currency|weak)|currency intervention"),
    "엔화와 일본 금리": ("돈 · 경기", "엔화가 비싸짐", "일본과 겨루는 자동차 · 기계, 여행", "엔 환율", r"엔저|엔화|엔 ?캐리|엔고|일본은행|\bBOJ\b|일본 ?금리|슈퍼 ?엔저", r"bank of japan|\bboj\b|\byen\b|carry trade"),
    "물가": ("돈 · 경기", "물가가 오름", "식품 · 유통, 금리에 민감한 회사", "소비자물가", r"물가|인플레이션|소비자물가|생산자물가|\bCPI\b|\bPPI\b|\bPCE\b|스태그플레이션|디플레이션|가격 ?(?:인상|인하)|밥상", r"inflation|\bcpi\b|\bppi\b|\bpce\b|stagflation|deflation|consumer prices"),
    "경기와 성장": ("돈 · 경기", "경기가 좋아짐", "거의 모든 회사. 특히 기계 · 철강 · 화학", "경제심리지수", r"경기 ?(?:침체|회복|둔화|부양|전망|지표|부진|지수)|성장률|\bGDP\b|\bKDI\b|\bPMI\b|산업생산|수출 ?(?:증가|감소|호조|부진|역대|최대|실적)|무역수지|경상수지|R의 공포|체감경기", r"recession|\bgdp\b|economic (?:growth|slowdown|outlook)|\bpmi\b|soft landing|industrial output|retail sales"),
    "중국 경기와 부양책": ("돈 · 경기", "중국 경기가 살아남", "화학, 철강, 화장품, 기계, 면세 회사", "중국 주가 ETF", r"중국 ?(?:경기|경제|부양|성장|부동산|증시|내수|소비|수출)|中 ?(?:경기|경제|부양|부동산|내수|소비)|헝다|비구이위안|이구환신|양회|인민은행|상하이 ?봉쇄|제로 ?코로나|리오프닝", r"china(?:'s)? (?:economy|stimulus|growth|property|exports?|consumption|gdp|factory)|evergrande|country garden|pboc|zero[- ]covid"),
    "일자리와 임금": ("돈 · 경기", "임금이 오르고 사람 구하기가 어려워짐", "편의점 · 외식(나쁨), 자동화 · 인력 회사(좋음)", "고용 통계", r"최저 ?임금|고용 ?(?:지표|동향|시장|보고서|쇼크|률)|실업|취업자|일자리|비농업|임금 ?(?:인상|협상|피크|체불)|주 ?(?:4일|52시간|4\.5일)|정년 ?연장|구조조정|희망퇴직|감원|통상임금", r"payrolls?|jobless claims?|unemployment|layoffs?|minimum wage|labor market|wage growth"),
    "파업과 노동법": ("돈 · 경기", "파업이 늘고 노동 규제가 세짐", "공장을 돌리는 큰 회사, 건설", "기사", r"파업|노란봉투법|노조법|임단협|민주노총|중대재해|산업재해|산재|안전보건|원청|하청 노조|쟁의", r"\bstrikes?\b.{0,25}(?:union|worker|korea|port|auto)|union (?:strike|vote)|walkout|\buaw\b"),
    "은행과 빚의 위험": ("돈 · 경기", "돈줄이 막히고 연체가 늘어남", "은행, 저축은행, 증권, 캐피탈, 건설 회사", "회사채와 국고채 금리 차이", r"연체율?|부실 ?(?:채권|대출|기업)?|뱅크런|신용 ?(?:경색|위기|등급|융자)|유동성 ?(?:위기|공급|지원)|레고랜드|자영업자 ?(?:대출|빚)|파산|법정관리|회생|워크아웃|디폴트|채무 ?조정|배드뱅크|실리콘밸리은행|크레디트스위스|가계부채", r"bank(?:ing)? (?:crisis|collapse|failure|run)s?|credit (?:crunch|suisse|rating|risk)|\bdefaults?\b|bankruptc|silicon valley bank|debt ceiling|private credit"),
    "부동산 PF와 건설 위기": ("돈 · 경기", "건설사와 PF의 부실이 커짐", "건설, 시멘트, 신탁, 증권, 저축은행", "기사", r"\bPF\b|프로젝트 ?파이낸싱|건설사 ?(?:부도|위기|폐업|회생|유동성)|태영건설|책임준공|부동산 ?신탁|건설 ?(?:경기|업계|수주|투자)|공사비|미수금|브릿지론", r"project financ|construction (?:slump|firm|crisis)|commercial real estate"),
    "증시로 드는 돈": ("돈 · 경기", "주식을 사려는 돈이 늘어남", "증권, 거의 모든 회사", "코스피, 거래대금", r"외국인.*(?:매수|매도|순매)|기관.*(?:매수|매도)|개미|서학개미|동학개미|예탁금|빚투|신용 ?잔고|공매도|코스피 ?\d|코스피.*(?:급등|급락|사상|최고|붕괴|돌파|마감)|사이드카|서킷브레이커|뉴욕 ?증시|나스닥|MSCI|선진국 ?지수|반대매매|반도체주|기술주|성장주|특징주", r"wall street|stock market|stocks (?:rall|fall|slid|tumbl|surg|plung|rise|drop|sink|jump)\w*|nasdaq|s&p 500|kospi|short[- ]selling|selloff|sell-off"),
    "주주 환원과 지배구조 정책": ("돈 · 경기", "주주에게 더 돌려주게 하는 정책이 나옴", "지주, 은행, 보험, 자사주가 많은 회사", "기사", r"밸류업|상법 ?개정|자사주 ?(?:소각|의무)|주주 ?환원|배당 ?(?:소득|분리과세|확대|정책)|지배구조|집중투표|이사 ?충실|행동주의|코리아 ?디스카운트|저PBR|물적분할|중복 ?상장|스튜어드십|국민연금.*(?:주식|의결|지분|국내)", r"korea discount|value[- ]up|shareholder (?:return|activis)\w*|activist investor|commercial act"),
    "투자 세금과 연금": ("돈 · 경기", "투자에 매기는 세금이 무거워짐", "증권, 모든 상장사", "기사", r"금투세|금융투자소득세|거래세|대주주 ?(?:양도|기준)|상속세|증여세|법인세|횡재세|교육세|\bISA\b|퇴직연금|세제 ?개편|세법 ?개정|국민성장펀드", r"capital gains tax|corporate tax|windfall tax|inheritance tax"),
    "공모주와 벤처 투자": ("돈 · 경기", "새로 상장하고 투자받는 회사가 늘어남", "벤처캐피탈, 증권, 모회사", "기사", r"\bIPO\b|공모주|공모가|수요예측|상장 ?(?:예비심사|추진|철회|대박)|따상|벤처 ?(?:투자|캐피탈|펀드)|유니콘|모태펀드|기술특례", r"\bipos?\b|venture capital|unicorn|going public"),
    "가상자산": ("돈 · 경기", "코인 값과 거래가 늘어남", "거래소 지분, 결제, 블록체인 회사", "비트코인 값", r"비트코인|이더리움|가상 ?(?:자산|화폐)|암호 ?화폐|코인|스테이블코인|블록체인|토큰 ?증권|\bSTO\b|업비트|빗썸|\bNFT\b|디지털자산|\bCBDC\b", r"bitcoin|crypto\w*|stablecoin|ethereum|blockchain|\bnfts?\b"),
    # 먹고 쓰고 보는 것
    "소비와 유통": ("소비 · 문화", "사람들이 돈을 더 씀", "백화점, 마트, 의류, 가구, 결제 회사", "소비심리지수", r"소비 ?(?:심리|쿠폰|위축|회복|침체|진작|지출)|내수|백화점|대형마트|편의점|재난지원금|민생 ?(?:회복|지원금)|지역화폐|명품|소매 ?판매|의무휴업|유통 ?(?:업계|가|법)|홈쇼핑|외식", r"consumer (?:spending|confidence|sentiment)|retail(?:er)? sales|black friday|luxury (?:demand|goods|sales)"),
    "온라인 쇼핑 경쟁": ("소비 · 문화", "온라인 쇼핑과 배달의 경쟁이 세짐", "전자상거래, 물류, 결제, 포장 회사", "기사", r"쿠팡|이커머스|e커머스|알리 ?익스프레스|알리·?테무|테무|새벽배송|로켓배송|배달 ?(?:앱|의민족|플랫폼|료)|직구|네이버 ?쇼핑|티메프|티몬|위메프|큐텐|오픈마켓|라이브커머스", r"coupang|e-commerce|\btemu\b|aliexpress|\bshein\b|food delivery"),
    "중국인 관광과 한한령": ("소비 · 문화", "중국 손님이 돌아오고 문이 열림", "면세, 카지노, 화장품, 엔터, 호텔 회사", "기사", r"유커|중국인 ?(?:관광|단체|무비자|관광객)|한한령|한류 ?제한|면세점?|따이공|중국 ?(?:단체관광|무비자)|사드", r"chinese tourists?|duty[- ]free|hallyu ban"),
    "화장품 수출": ("소비 · 문화", "한국 화장품이 더 팔림", "화장품, 주문 제조, 용기, 유통 회사", "화장품 수출액", r"화장품|K-?뷰티|뷰티 ?(?:기업|브랜드|업계|시장|디바이스)|올리브영|선크림|쿠션 파운데이션|아마존.*(?:뷰티|화장품)|ODM", r"k-beauty|korean (?:beauty|cosmetic|skincare)|cosmetics"),
    "K팝과 드라마": ("소비 · 문화", "한국 노래와 드라마가 더 팔림", "기획사, 제작사, 플랫폼, 굿즈 회사", "기사", r"K-?팝|케이팝|BTS|방탄소년단|블랙핑크|아이돌|음반|월드투어|콘서트|넷플릭스|오징어 ?게임|드라마|웹툰|\bOTT\b|한류|K-?콘텐츠|케데헌|케이팝 데몬|빌보드|영화관|관객", r"k-pop|\bbts\b|blackpink|k-drama|squid game|netflix|webtoon|box office|demon hunters"),
    "게임 규제와 새 게임": ("소비 · 문화", "새 게임이 잘되고 규제가 풀림", "게임 회사", "기사", r"게임 ?(?:업계|사|시장|규제|산업|질병)|판호|확률형|신작 ?게임|게임스컴|지스타|e스포츠|콘솔 ?게임|모바일 ?게임|\bMMORPG\b", r"video ?games?|gaming (?:license|stock|industry|regulation)|game approval|gamescom"),
    "한국 음식 수출": ("소비 · 문화", "라면 · 김 · 과자가 밖에서 더 팔림", "라면, 김, 음료, 제과 회사", "농식품 수출액", r"K-?푸드|라면|불닭|김 ?(?:수출|가격|값)|농식품 ?수출|냉동 ?김밥|소주 ?수출|K-?치킨|만두.*(?:미국|수출)|음식료", r"korean (?:food|ramen|noodle|snack|seaweed)s?|k-food|buldak|instant noodles?"),
    "교육 정책": ("소비 · 문화", "사교육과 교육 사업에 쓰는 돈이 늘어남", "학원, 교재, 교육 소프트웨어 회사", "기사", r"사교육|의대 ?(?:증원|정원|열풍)|수능|대입|학령 ?인구|교육 ?(?:개혁|정책|과정)|AI ?교과서|디지털교과서|에듀테크|학원가?|늘봄|유보통합|킬러 ?문항", r"private tutoring|korea.{0,20}(?:education|medical school)"),
    "출산과 육아 정책": ("소비 · 문화", "아이 낳는 사람이 늘고 지원이 커짐", "분유, 유아복, 육아용품, 교육 회사", "출생아 수", r"저출생|저출산|출산율|합계출산율|출생아|육아 ?(?:휴직|지원)|아동수당|부모급여|난임|다자녀|인구 ?(?:위기|절벽|감소|전략)|혼인 ?(?:건수|증가)", r"birth ?rate|fertility rate"),
    "고령화와 돌봄": ("소비 · 문화", "노인을 위한 시장이 커짐", "요양, 의료기기, 임플란트, 상조, 보험", "65세 이상 인구", r"고령화|초고령|노인 ?(?:인구|일자리|돌봄|빈곤)|실버 ?(?:산업|타운|경제)|요양|치매|간병|기초연금|시니어|웰다잉|상조|임플란트", r"ag(?:e)?ing population|dementia|elderly care|alzheimer"),
    "반려동물": ("소비 · 문화", "반려동물에 쓰는 돈이 늘어남", "사료, 동물약, 용품 회사", "기사", r"반려 ?(?:동물|견|묘|인)|펫 ?(?:푸드|보험|산업|시장)|동물 ?(?:병원|의약품)|개 ?식용", r"pet (?:food|care|industry|insurance)"),
    "더위와 추위": ("소비 · 문화", "날씨가 평년보다 덥거나 추움", "냉난방, 빙과 · 음료, 의류, 전력 회사", "기온", r"폭염|무더위|열대야|한파|강추위|역대급 ?(?:더위|추위)|이상 ?기후|엘니뇨|라니냐|온난화|냉방|난방비|에어컨", r"heat ?waves?|el ni[nñ]o|la ni[nñ]a|cold snap|record heat|polar vortex"),
    "재난과 재해": ("소비 · 문화", "지진 · 태풍 · 산불 · 홍수가 남", "복구 · 건자재 · 소방(좋음), 보험 · 농업(나쁨)", "기사", r"태풍|집중호우|폭우|홍수|산불|지진|가뭄|싱크홀|장마|수해|산사태|폭설|특별재난", r"typhoon|hurricane|earthquake|wildfire|flood(?:s|ing)?|drought"),
    "미세먼지와 공기": ("소비 · 문화", "공기가 나빠짐", "마스크, 공기청정기, 필터 회사", "초미세먼지", r"미세먼지|황사|대기질|공기청정|대기오염|비상저감", r"air (?:pollution|quality)|yellow dust"),
    "가축병과 밥상": ("소비 · 문화", "가축병이 돌거나 채소 · 고기 값이 오름", "방역, 사료, 닭고기 · 수산 회사", "먹거리 물가", r"조류 ?(?:인플루엔자|독감)|구제역|돼지열병|\bASF\b|럼피스킨|살처분|(?:달걀|계란|배추|사과|쌀|돼지고기|한우|닭고기|채소|과일|수산물) ?(?:값|가격)|오염수", r"bird flu|avian (?:flu|influenza)|swine fever|foot-and-mouth|egg prices?|fukushima water"),
    # 몸과 약
    "전염병": ("바이오 · 의료", "전염병이 퍼짐", "진단, 백신, 마스크(좋음), 여행 · 극장(나쁨)", "기사", r"코로나|확진자?|변이|백신|팬데믹|거리 ?두기|엠폭스|원숭이두창|독감|인플루엔자|마이코플라스마|폐렴|백일해|방역|진단키트|메르스|호흡기 ?(?:감염|바이러스)", r"covid|coronavirus|pandemic|variant|vaccines?|mpox|monkeypox|influenza|outbreak"),
    "신약 허가와 기술 수출": ("바이오 · 의료", "새 약이 승인되고 기술이 팔림", "바이오, 제약 회사", "기사", r"임상 ?(?:\d상|시험|결과|성공|실패)|\bFDA\b|품목 ?허가|신약|기술 ?(?:수출|이전)|항암|\bADC\b|\bCAR-?T\b|유전자 ?(?:치료|편집)|알츠하이머|JP모건 ?헬스케어|미국임상종양|\bASCO\b|\bAACR\b", r"\bfda\b|clinical trial|drug approval|phase (?:3|iii|2|ii)\b|biotech|oncology|gene therapy|licensing deal"),
    "비만약": ("바이오 · 의료", "비만약 시장이 커짐", "비만약 개발, 위탁 생산, 펜 주사 회사", "기사", r"비만 ?(?:약|치료제|주사|신약)|위고비|삭센다|마운자로|젭바운드|오젬픽|\bGLP-?1\b|노보 ?노디스크|일라이 ?릴리", r"wegovy|ozempic|mounjaro|zepbound|glp-1|obesity drug|weight[- ]loss drug|novo nordisk|eli lilly"),
    "바이오시밀러와 위탁 생산": ("바이오 · 의료", "복제약과 위탁 생산의 일감이 늘어남", "위탁 생산, 바이오시밀러 회사", "의약품 수출액", r"바이오 ?시밀러|\bCDMO\b|\bCMO\b|위탁 ?(?:생산|개발)|약가 ?(?:인하|정책|협상)|제네릭|복제약|의약품 ?(?:관세|수출)", r"biosimilar|\bcdmo\b|contract manufactur\w* .{0,15}drug|drug (?:price|tariff)s?|generic drugs?"),
    "의료 정책과 병원": ("바이오 · 의료", "의료비와 병원 이용이 늘어남", "병원 정보, 의료기기, 보험 회사", "기사", r"의대 ?증원|전공의|의료 ?(?:대란|파업|개혁|공백|계)|의사 ?(?:파업|협회|집단)|비대면 ?진료|원격 ?(?:의료|진료)|건강보험|건보|실손 ?보험|급여 ?(?:적용|화)|간호법|의정 ?갈등", r"doctors?' strike|telemedicine|health insurance|korea.{0,15}doctors"),
    "미용 의료": ("바이오 · 의료", "피부 · 보톡스 · 필러 시술이 늘어남", "미용 의료기기, 보톡스, 필러 회사", "기사", r"보톡스|보툴리눔|필러|미용 ?(?:의료|기기)|피부 ?(?:미용|과|의료)|리프팅|스킨부스터|성형 ?(?:외과|관광)|의료 ?관광", r"botox|botulinum|dermal filler|aesthetic (?:device|medicine)|medical tourism"),
    "AI 의료": ("바이오 · 의료", "AI로 진단하고 약을 찾는 일이 늘어남", "의료 AI, 디지털 치료 회사", "기사", r"의료 ?AI|AI ?(?:의료|진단|신약|헬스)|디지털 ?(?:치료|헬스)|혁신의료기술|웨어러블|헬스케어", r"medical ai|ai (?:diagnos|drug discovery|health)\w*|digital (?:health|therapeutic)s?|wearables?"),
    # 나라 살림과 정치
    "선거와 정국": ("정책 · 정치", "정치가 흔들림(선거, 탄핵, 계엄)", "정치인과 엮인 회사, 환율과 지수를 거쳐 모두", "기사", r"대선|총선|지방선거|보궐선거|탄핵|계엄|대통령 ?(?:선거|탄핵|취임|파면)|정권 ?교체|여론조사|지지율|미국 ?대선|중간선거|테마주", r"impeach|martial law|(?:presidential|midterm) election|trump (?:win|elect|inaugurat)\w*|south korea.{0,20}(?:president|election)"),
    "나라 예산과 지원": ("정책 · 정치", "나라가 쓰는 돈이 늘어남", "건설, 연구개발, 중소기업, 지역 회사", "기사", r"예산(?:안|심사)?|추경|국가채무|재정 ?(?:지출|적자|확대|건전)|\bR&D\b|연구개발비|국책 ?사업|\bSOC\b|예비타당성|예타|균형발전|행정수도|공공기관 ?이전|신공항|특구|메가시티", r"korea.{0,20}(?:budget|stimulus|fiscal)|infrastructure (?:bill|spending)|government shutdown"),
    "큰 회사 규제": ("정책 · 정치", "정부가 회사를 더 조임", "플랫폼, 통신, 은행, 식품 등 걸린 업종", "기사", r"공정위|과징금|플랫폼 ?(?:법|규제)|온플법|독과점|반독점|담합|갑질|금감원|금융위|규제 ?(?:완화|강화|샌드박스|개혁)|국정감사|국감|개인정보보호위|일감 ?몰아주기|대기업집단", r"antitrust|monopoly|regulators?|fined? .{0,20}(?:million|billion)|digital markets act"),
    "자원 개발과 큰 사업": ("정책 · 정치", "유전 · 광산 · 대형 사업이 나옴", "강관, 시추, 엔지니어링 회사", "기사", r"대왕고래|영일만|유전|가스전|동해 ?(?:심해|가스)|시추|해외 ?(?:건설|수주|플랜트)|네옴시티|신도시 ?수출|광구", r"oil ?field|gas ?field|drilling|megaproject|neom"),
    # 집
    "대출 규제": ("집", "집 살 돈을 빌리기 어려워짐", "집값, 은행, 건설", "규제가 바뀐 날의 표", r"대출 ?(?:규제|한도|총량|제한|조이기|금지|중단|문턱|절벽)|\bLTV\b|\bDSR\b|\bDTI\b|주담대|주택담보대출|가계 ?대출|6억 ?(?:한도|제한)|15억 ?(?:초과|대출)|스트레스 ?(?:금리|DSR)|디딤돌|보금자리|버팀목|신생아 ?(?:특례|대출)|생애 ?최초|집단대출|중도금 ?대출", r"korea.{0,25}(?:mortgage|household (?:debt|loan))"),
    "규제 지역과 거래 허가": ("집", "사고파는 것을 막는 곳이 늘어남", "집값, 건설", "지정 · 해제한 날의 표", r"규제 ?지역|조정 ?대상 ?지역|투기 ?(?:과열|지역|세력)|토지 ?거래 ?허가|토허(?:제|구역)|전매 ?제한|실거주 ?의무|갭 ?투자|자금조달계획|부동산 ?(?:대책|규제|정책|감독)", r"korea.{0,25}(?:real estate|property|housing) (?:measure|curb|rule|polic)\w*"),
    "부동산 세금": ("집", "집에 매기는 세금이 무거워짐", "집값, 건설", "세율이 바뀐 날의 표", r"종부세|종합부동산세|양도세|양도소득세|취득세|보유세|재산세|공시 ?(?:가격|지가)|다주택자|1주택|장기보유|중과|재건축 ?초과이익|재초환", r"korea.{0,25}property tax"),
    "집 공급 대책": ("집", "집을 더 짓겠다는 계획이 나옴", "집값(내림), 건설 · 시멘트 · 가구(좋음)", "착공 · 인허가 · 준공 수", r"주택 ?공급|공급 ?(?:대책|부족|절벽|확대|계획)|신도시|공공 ?(?:주택|분양|임대|재개발)|인허가|착공|준공|입주 ?(?:물량|예정|대란)|사전청약|그린벨트|개발제한구역|택지|\bLH\b", r"housing (?:supply|starts|permits)|new homes?"),
    "재건축과 재개발": ("집", "헌 아파트를 새로 짓기 쉬워짐", "집값, 건설, 가구, 승강기", "기사", r"재건축|재개발|정비 ?(?:사업|구역)|안전진단|리모델링|용적률|선도지구|1기 ?신도시|노후 ?(?:계획도시|아파트)|신속통합기획|신통기획|모아타운|가로주택|분담금", r"korea.{0,20}redevelop"),
    "분양과 청약": ("집", "새 아파트 값이 오르고 사람이 몰림", "집값, 건설, 시행 회사", "청약 경쟁률, 분양가", r"분양가?|청약|완판|미계약|무순위|줍줍|분양권|평당 ?\d|3\.3㎡|고분양가|분양가 ?상한제|로또 ?(?:청약|분양)|견본주택|모델하우스", r"korea.{0,20}(?:apartment|presale|subscription)"),
    "미분양": ("집", "안 팔린 집이 쌓임", "지방 집값, 건설, 신탁", "시군구 미분양 수", r"미분양|악성 ?미분양|준공 ?후 ?미분양|할인 ?분양|지방 ?(?:부동산|아파트|집값|주택)|\bCR ?리츠\b", r"unsold homes?"),
    "전세와 월세": ("집", "전셋값과 월세가 오름", "집값, 보증 회사", "전세 · 월세 실거래", r"전세|전셋값|월세|임대차 ?(?:3법|2법|법|시장)|전월세|역전세|깡통|전세사기|보증금|임대료|계약갱신|빌라왕|\bHUG\b", r"jeonse|rent (?:price|hike|increase)s?"),
    "집을 사려는 마음": ("집", "집값이 오를 것이라 보는 사람이 늘어남", "집값, 가구, 인테리어, 중개", "주택가격전망", r"집값|아파트 ?(?:값|가격|매매|거래)|매매 ?(?:심리|수급|가격)|매수 ?(?:심리|세)|신고가|부동산 ?(?:시장|경기|거래|심리)|영끌|패닉 ?바잉|거래 ?(?:절벽|량 ?급감)|똘똘한 ?한 ?채|강남 ?(?:3구|아파트)|마용성|상승 ?거래|하락 ?거래|갈아타기", r"(?:seoul|korea).{0,20}(?:home|house|apartment|housing) prices?"),
    "새 길과 철도": ("집", "지하철과 도로가 새로 생김", "그 동네 집값, 건설, 철도", "개통일의 표", r"\bGTX\b|광역급행|지하철 ?\d?호?선? ?(?:연장|개통|신설)|신안산선|위례신사선|신분당선|트램|철도 ?(?:지하화|건설|망)|역세권|개통|고속도로|경전철|서부선|KTX", r"korea.{0,20}(?:subway|railway|high-speed)"),
    "회사와 학교가 옮겨 옴": ("집", "그 동네에 일자리와 학교가 생김", "그 동네 집값", "시군구 일자리 수", r"반도체 ?클러스터|산업단지|산단|국가산단|본사 ?이전|기업 ?유치|투자 ?유치|테크노밸리|혁신도시|기업도시|학군|국제학교|이전 ?(?:확정|공공기관)|용인.*(?:반도체|국가산단)|첨단산업", r"korea.{0,20}(?:chip cluster|industrial complex)"),
    "인구와 이사": ("집", "사는 사람과 가구가 늘어남", "그 동네 집값, 가구, 이사", "전입 · 전출, 세대 수", r"인구 ?(?:이동|유입|유출|소멸|감소|증가)|지방 ?소멸|순유입|순유출|전입|1인 ?가구|가구 ?수|수도권 ?(?:집중|쏠림|과밀)|청년 ?(?:유출|이탈|인구)|탈서울|귀농|외국인 ?(?:인구|근로자|노동자|주민)", r"korea.{0,20}population"),
    "외국인과 법인의 집 사기": ("집", "외국인 · 법인 · 부자가 집을 더 삼", "비싼 동네 집값", "외국인 매수 통계", r"외국인 ?(?:부동산|주택|아파트|토지|집)|중국인.*(?:부동산|아파트|집|토지)|법인 ?(?:매수|투기|아파트)|초고가|한남더힐|나인원|현금 ?부자|증여 ?(?:급증|거래)|자산가|고가 ?주택", r"foreign(?:er)? (?:home ?buyer|property)s?"),
    "상가 · 오피스텔 · 땅": ("집", "집 아닌 부동산에 돈이 몰림", "리츠, 신탁, 시행, 그 동네 집값", "오피스텔 · 상가 거래", r"오피스텔|상가|공실|생활형?숙박|생숙|지식산업센터|꼬마빌딩|오피스 ?(?:시장|빌딩|공실)|리츠|토지 ?(?:거래량|보상|가격)|경매|낙찰가율|빌라|도시형 ?생활주택|물류센터 ?(?:투자|공급)", r"office (?:vacanc|market|building)\w*|\breits?\b"),
    "시중에 풀린 돈": ("집", "통화량이 늘어 자산에 돈이 몰림", "집값, 주가", "통화량(M2)", r"통화량|\bM2\b|시중 ?(?:자금|유동성)|부동 ?자금|유동성 ?(?:장세|파티|잔치)|머니무브|예적금|현금 ?살포|자산 ?(?:격차|양극화|거품)", r"money supply|liquidity|asset bubble"),
}

HOME = [k for k, v in F.items() if v[0] == "집"] + ["한국 금리", "미국 금리", "부동산 PF와 건설 위기", "경기와 성장", "물가", "일자리와 임금", "은행과 빚의 위험", "증시로 드는 돈", "투자 세금과 연금", "출산과 육아 정책", "교육 정책", "고령화와 돌봄", "선거와 정국", "나라 예산과 지원", "환율", "메모리 값"]
NAMES = list(F)
KO = {k: re.compile(v[4], re.I) for k, v in F.items()}
EN = {k: re.compile(v[5], re.I) for k, v in F.items()}


def near(title, lang="ko"):
    """제목에 걸리는 흐름의 후보들. 넓게 잡으므로 아닌 것도 든다."""
    return [k for k, r in (KO if lang == "ko" else EN).items() if r.search(title)]


if __name__ == "__main__":
    import collections
    print(len(F), "가지", dict(collections.Counter(v[0] for v in F.values())), "집값에도", len(HOME))
