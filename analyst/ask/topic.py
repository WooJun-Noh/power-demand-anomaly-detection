"""규칙들이 질문을 나눠 갖기 전에 먼저 보는 곳. 하는 일은 넷이다.

1. 사는 사람이나 가게를 엮어야 하는 질문(경쟁이 덜한 곳, 은퇴하고 살 곳)을 mix.py의 계산으로 보낸다.
2. 자료에 없는 말을 가까운 자료로 바꾸어 다시 묻고(신혼부부 → 30대), 바꿨다고 밝힌다.
3. 출산 · 혼인은 births.py, 대학은 college.py, 오피스텔 · 빌라 월세는 rooms.py, 기름값은 oil.py, 미세먼지 · 범죄 · 응급실 · 전기차 대수 · 환율 · 회사 주가는 facts.py, 회사의 배당과 실적은 company.py, 구와 시의 예산은 budget.py, 실업률 · 월급 · 물가 같은 나라의 통계는 figures.py가 답한다.
4. 자료가 아예 없는 것은 무엇이 없는지와, 대신 물어볼 만한 것을 말한다. 예로 든 질문은 실제로 답이 나와야 한다(tests/test_topic.py).

맞는 질문이 아니면 None을 돌려준다.
"""

import re

import pandas as pd

from . import air, births, budget, college, company, facts, figures, mix, oil, rooms, solar_ahead, sun
from .live import BUSY, CALM, CHARGE, SAY
from .live import SIDO as CODES
from .money import _no
from .town import KINDS, SHOP, ask_what, eun

ME = (r"(?:(?:저는|전)\s*)?(?:아파트|빌딩|상가|건물)?\s*관리\s*사무[소실]\S*(?:\s*(?:일|근무)하는데요?)?[,.]?\s+|"
      r"(?:저는\s*)?(?:(?:초등|중|고등|대)\s*학생\S*\s+)?(?:(?:학교|회사)\s*)?(?:과제|숙제|발표|보고서|레포트|리포트)(?:\s*(?:좀\s*)?(?:도와\S*|알려\S*)$|인데요?|하는데요?|쓰는데요?|때문에|\s*(?:하는데|쓰는데|때문에|준비\s*중인데))[,.]?(?:\s+|$)|"
      r"(?:공장|회사|가게|사무실|식당)\s*(?:을|를)?\s*(?:돌리|운영하|하)는데요?[,.]?\s+(?=[^?]*(?:SMP|도매\s*가격))|"
      r"(?:(?:저는|나는|난|전)\s*)?(?:대학생|취준생|직장인|어르신|공무원|투자자|(?:주식|투자|부동산)?\s*초보(?:자)?|신입|학생|주부|자영업자)(?:인데요?|이고|이라서?|이에요|예요|입니다|라서)[,.]?\s+|"
      r"(?:(?:저는|나는|난|전)\s*)?(?:(?:초등|중|고등|대)?\s*(?:학교)?\s*\d\s*학년|(?:초|중|고)\s*[1-6])(?:\s*학생)?(?:인데요?|이고|이라서?|이에요|예요|입니다|라서)[,.]?\s+|"
      r"^(?:우리\s*)?(?:아기|아이|애들?|아이들|강아지|가족(?:들)?|부모님|친구(?:들)?|남자\s*친구|여자\s*친구)(?:이랑|랑|하고|와|과|들이랑)(?:\s*(?:같이|함께))?\s+(?=[^?]*(?:날|날씨|비|눈|추|춥)(?=[\s?가이은는]|$|워|운|울))|"
      r"(?:너무\s*)?걱정(?:이야|이에요|입니다|돼|되는데)[,.]?\s*|궁금(?:해|한데|합니다)[,.]?\s*|(?:카페|가게|식당|미용실|장사)?\s*(?:창업|개업)?하려고\s*하는데[,.]?\s*|"
      r"[가-힣]+(?:\s+가게|를|을)?\s*(?:차리려는데|차리려고(?:\s*하는데|\s*해)?|열려는데|열려고\s*하는데)(?:요)?[,.]?\s+(?=[^?]*(?:제일|가장)[^?]*(?:많|적)[^?]*(?:동네|동|곳|구|데|어디))|"
      r"^[가-힣]+(?:\s+가게|를|을)?\s*(?:차리려는데|차리려고(?:\s*하는데|\s*해)?|열려는데|열려고\s*하는데)(?:요)?[,.]?\s+(?=[^?]*몇\s*(?:개|곳|군데))|"
      r"집에\s*(?:가는데|가려는데|갈\s*때|가는\s*길에?|갈\s*건데)(?:요)?[,.]?\s+(?=[^?]*(?:비|눈|우산|추|춥|더|덥|날씨|기온))|"
      r"(?:에|로|으로)?\s*(?:놀러|여행|출장|나들이)\s*(?:을|를)?\s*(?:가는데|갈\s*건데|갈\s*거야|왔는데|가려는데|가려고\s*(?:하는데|해))(?:요)?[,.]?\s+")
PLACE = r"지역|동네|곳|시군구|어디|(?:어느|어떤|무슨)\s*(?:구|시|군|동)|(?:[한는은른란]\s*|인\s+)[구시군동](?=[은는이가을의\s?.!]|$)|데(?=\s|[?.!]|$)"
FEWEST = r"^(?:저는\s*|제가\s*)?((?:\S+(?:에|에서)\s+)?)([가-힣]+?)(?:\s+가게|를|을)?\s*(?:차리려는데|차리려고(?:\s*하는데|\s*해)?|열려는데|열려고\s*하는데)(?:요)?[,.]?\s+(?=[^?]*(?:제일|가장)[^?]*(?:많|적)[^?]*(?:동네|동|곳|구|데|어디))"
OPEN = r"차리|차릴|차려|창업|개업|열려|열고|열까|열면|오픈|시작하"
PLAY = r"나들이|놀러|데이트|구경|바람\s*쐬|가\s*볼\s*만|갈\s*만"
NOW = r"지금|현재|실시간|방금|오늘|이따|저녁|혼잡|붐[비볐빈벼빌]"

GOOD_DAY = (r"^(?!.*(?:지난|작년|재작년|어제|그제|[았었렸]))(.*?)(?:날씨(?:가|는)?\s*(?:(?:제일|가장)\s*)?(?:좋은|맑은|괜찮은)|(?:산책|나들이|소풍|등산|운동|캠핑|피크닉|야외\s*활동|빨래|세차|자전거\s*타|놀러)\S*(?:\s*(?:하기|가기|널기|타기))?\s*(?:(?:제일|가장)\s*)?(?:좋은|괜찮은))\s*날"
            r"(?:이|은|는)?")

NONE = [  # (이런 말이 있으면, 없는 것과 대신 답할 수 있는 것, 눌러 볼 질문)
    (r"(?:전기|전력)(?:를|을|가|이)?\s*(?!차|자동차|충전|요금|도매)[^?]*(?:많이|적게|덜|더)\s*(?:쓰|쓴|썼|사용)[^?]*(?:지역|도시|동네|시도|시군구)|(?:어느|어떤|무슨)\s*(?:지역|도시|동네|시도|시군구)\S*\s*(?:전기|전력)(?!\s*(?:차|자동차))[^?]*(?:쓰|쓴|썼|써|사용)", "전기 자료는 전국을 합친 값뿐이라 어느 지역이 많이 쓰는지는 알 수 없습니다. 전국에서 언제 많이 쓰는지는 답할 수 있습니다.", ["어느 달에 전기를 가장 많이 써?", "오늘 전기 얼마나 쓰고 있어?"]),
    (r"지방세|복지\s*(?:시설|수준)", "지방세를 얼마나 냈는지와 복지 시설이 몇 곳인지는 자료에 없습니다. 구와 시, 군의 예산과 재정자립도는 답할 수 있습니다.", ["부평구 복지 예산 얼마야?", "재정자립도가 가장 높은 시는?"]),
    (r"졸업\s*(?:후|생)|진학률|등록금|입결|수능\s*(?:점수|등급)|취업률|경쟁률", "등록금과 입학 점수, 진학률 자료는 없습니다. 대학마다의 취업률과 경쟁률, 신입생 충원율, 중도탈락률은 답할 수 있습니다.", ["취업률이 가장 높은 대학은?", "인하대 취업률은?"]),
    (r"(?:에서|부터)\s*\S+까지\s*(?:거리|(?:차로|버스로|기차로|지하철로|KTX로|걸어서)?\s*(?:얼마나\s*(?:걸|멀)|몇\s*(?:시간|분|km|키로|킬로)|가는\s*(?:길|법|데)))|(?:에서|부터)\s*\S+까지\s*거리", "길 찾기와 거리, 걸리는 시간은 자료에 없습니다. 가실 곳의 날씨는 답할 수 있습니다.", ["주말에 비 와?", "내일 부산 추워?"]),
    (r"(?:첫\s*눈|(?<![가-힣])눈)(?:이|은)?\s*(?:(?:올해|이번\s*겨울에?|서울에?|마지막으로)\s*)*언제\s*(?:왔|내렸|온\s*(?:거|날))|언제\s*(?:첫\s*)?눈(?:이)?\s*(?:왔|내렸)", "눈만 따로 잰 자료는 없어 눈이 언제 왔는지는 알 수 없습니다. 비와 눈을 합쳐 언제 많이 왔는지와, 엿새 뒤까지 눈이 올지는 답할 수 있습니다.", ["이번 주에 눈 와?", "주말에 비 와?"]),
    (r"코로나(?=[^?]*(?:전기|전력|수요|SMP|smp|도매))|(?:전기|전력|수요|SMP|smp|도매)[^?]*코로나", "코로나19가 처음 번진 2020년의 전기 자료는 없습니다. 사용량은 2021년부터, 도매가격은 2022년부터 있어 그 뒤로 어떻게 변했는지만 답할 수 있습니다.", ["해마다 전기 사용량 늘었어?", "2022년과 2025년 도매가격 비교"]),
    (r"^(?:(?!은퇴|노후|퇴직|신혼)[가-힣]{2,6}(?:에서|에|의)?\s+)?(?:(?:제일|가장)\s*)?(?:혼자\s*)?(?:살기|거주하기|이사\s*(?:가기|하기|갈\s*만))(?:에|가)?\s*(?:(?:제일|가장)\s*)?(?:좋은|괜찮은|편한|한)\s*(?:동네|곳|데|지역|도시|구|동)(?:은|는|이|가|를|을)?(?:\s*(?:어디\S*|추천\S*|알려\S*|좀|있\S*|[가-힣]{2,6}(?:에서|에)?))*\s*[?.!]*$",
     "살기 좋은 곳인지는 사람마다 기준이 달라 하나로 답하지 않습니다. 집값이나 월세, 병원과 학원 수, 나이대별 인구처럼 원하는 조건을 적어 주시면 맞는 동네를 찾아 드립니다.", ["인천에서 카페가 제일 많은 동은?", "젊은 사람이 가장 많은 동네는?", "부평구는 어떤 동네야?"]),
    (r"빈집|공실", "빈집 자료는 없습니다. 인구가 얼마나 줄었는지는 답할 수 있습니다.", ["인구가 가장 많이 줄어든 도시는?", "우리나라 인구 1년 사이 얼마나 줄었어?"]),
    (r"배당|\bPER\b|\bPBR\b|영업\s*이익", "어느 회사인지 상장된 이름을 그대로 적어 주세요. 최근 세 해의 배당과 매출, 영업이익, 순이익을 답할 수 있습니다.", ["삼성전자 배당 얼마야?", "한국전력 영업이익은?"]),
]

# (이런 말을, 이렇게 바꾸어 묻고, 이렇게 밝힌다). 밝히는 말은 「…답합니다.」로 끝나야 화면이 알림으로 가른다(easy.NOTICE)
SWAP = [
    (r"풍력(?=[^?]*(?:합치|합쳐|합하|더하|합계|비중|발전|얼마|많|적|늘|줄|비교|보다|몇))", "신재생", "풍력만 따로 나온 자료는 없어, 풍력이 들어 있는 「신재생」으로 답합니다. "),
    (r"(?:오늘\s*)?(?:장사|매출|손님)\S*\s*(?:안\s*|잘\s*)?(?:될까|되려나|될지|되겠지|없을까|있을까|많을까|적을까|올까)(?:요)?[,?]?\s*(?=[^?]*(?:(?<![가-힣])(?:비|눈)\s*(?:와|오|올|내)|추[워운울]|춥|더[워운울]|덥|날씨|기온))", "", "장사가 어떨지는 이 자료로 알 수 없어 날씨로만 답합니다. "),
    (GOOD_DAY, r"\1 비 안 오는 날", "날씨가 좋은지는 비나 눈이 올 확률이 낮은지로 답합니다. "),
    (r"(?:오늘\s*)?(?:지금|현재)\s*(?:밖에?\s*)?(?=[^?]*(?:몇\s*도|기온|온도|추[워운울]|춥|더[워운울]|덥|날씨|(?<![가-힣])(?:비|눈)\s*(?:와|오|내)))|^밖에?\s*(?=[^?]*(?:몇\s*도|추[워운울]|춥|더[워운울]|덥))", "오늘 ", "지금 이 시각의 날씨는 자료에 없어 오늘 하루의 예상으로 답합니다. "),
    (r"평균\s*(?:나이|연령)(?:이|가|은|는)?\s*(?:가장|제일)?\s*(?:많은|높은)", "60세 이상 비율이 가장 높은", "평균 나이는 자료에 없어 60세 이상이 얼마나 되는지로 답합니다. "),
    (r"평균\s*(?:나이|연령)(?:이|가|은|는)?\s*(?:가장|제일)?\s*(?:적은|낮은|젊은|어린)", "20~30대 비율이 가장 높은", "평균 나이는 자료에 없어 20~30대가 얼마나 되는지로 답합니다. "),
    (r"(?<=[랑하고와과,])\s*(\S+)\s+(?:주민\s*)?평균\s*(?:나이|연령)\S*(?:\s*(?:비교\S*|차이\S*|어디가\s*\S+(?:\s*\S+)?))?", r" \1 어디가 더 젊어", ""),
    (r"평균\s*(?:나이|연령)\S*(?:\s*(?:몇\s*[살세]\S*|얼마\S*|어떻게\s*\S+))?", "인구 몇 명이야?", "평균 나이는 자료에 없어 나이대별 인구로 답합니다. "),
    (r"(?:전세(?:금|가|값)?\s*(?:랑|이랑|하고|와|과)\s*(?:매매(?:가|값)?|집값)|(?:매매(?:가|값)?|집값)\s*(?:랑|이랑|하고|와|과)\s*전세(?:금|가|값)?)\s*(?:의\s*)?(?:가격\s*)?(?:차이|차|갭)(?:가|이)?\s*(?:(?:가장|제일)\s*)?(?:안\s*나는|적은|작은)|갭이?\s*(?:(?:가장|제일)\s*)?(?:적은|작은)", "전세가율이 가장 높은", "차이가 몇 원인지가 아니라, 전세금이 집값의 몇 퍼센트인지(전세가율)로 답합니다. "),
    (r"(?:전세(?:금|가|값)?\s*(?:랑|이랑|하고|와|과)\s*(?:매매(?:가|값)?|집값)|(?:매매(?:가|값)?|집값)\s*(?:랑|이랑|하고|와|과)\s*전세(?:금|가|값)?)\s*(?:의\s*)?(?:가격\s*)?(?:차이|차|갭)(?:가|이)?\s*(?:(?:가장|제일)\s*)?(?:많이\s*나는|큰)|갭이?\s*(?:(?:가장|제일)\s*)?큰", "전세가율이 가장 낮은", "차이가 몇 원인지가 아니라, 전세금이 집값의 몇 퍼센트인지(전세가율)로 답합니다. "),
    (r"신혼\s*부부\S*(?:\s*(?:들이|가|이))?\s*(?:살기|살|지내기)\s*(?:좋은|괜찮은|적당한)|신혼\s*부부\S*\s*(?:많은|많이\s*사는)|신혼\s*(?:집|부부)\S*", "30대가 많은", "신혼부부가 얼마나 사는지는 자료에 없어 30대 비율로 답합니다. "),
    (r"(?:우리\s*)?(?:아이|애기|애들?|아기|자녀)(?:를|을)?\s*(?:키우|기르|양육하)기(?:에|가)?\s*(?:(?:제일|가장)\s*)?(?:좋은|괜찮은|편한|적당한)", "10세 미만 비율이 가장 높은", "아이를 키우기 좋은지는 자료로 잴 수 없어, 10세 미만이 많이 사는 곳으로 답합니다. "),
    (r"(?:어린이집|유치원)(?:이|은|가|도)?(?=\s*(?:제일\s*|가장\s*)?(?:많|몇|적|있))", "어린이가", "어린이집과 유치원이 몇 곳인지는 자료에 없어 10세 미만 인구로 답합니다. "),
    (r"초등\s*학생\S*|초등생\S*", "10세 미만", "초등학생만 따로 센 자료는 없어 10세 미만 인구로 답합니다. "),
    (r"몇\s*시\S*\s*(?:(?:제일|가장)\s*)?(?:추[워운울웠]|춥)\S*", "최저기온은?", "몇 시에 가장 추운지는 시간별 값이 없어 최저기온으로 답합니다. "),
    (r"몇\s*시\S*\s*(?:(?:제일|가장)\s*)?(?:더[워운울웠]|덥)\S*", "최고기온은?", "몇 시에 가장 더운지는 시간별 값이 없어 최고기온으로 답합니다. "),
    (r"(?<=내일)\s*아침(?:에는|에|은|이)?\s*(?=[^?]*(?:추[워운울]|춥|기온|온도|몇\s*도|쌀쌀))(?:([가-힣\s]*?)(?:기온|온도)?(?:은|이|는)?\s*(?:많이|얼마나|제일|더)?\s*(?:추[워운울]|춥|몇\s*도|기온|온도|쌀쌀)\S*)(?:\s*(?:몇\s*도|얼마|어때|어떻)\S*)?", r" \1 최저기온은?", "아침 기온은 하루 최저기온으로 답합니다. "),
    (r"(?<=내일|모레)\s*(?P<앞>[가-힣]{2,4}\s+)?새벽(?:에는|에|은|이)?\s*(?=[^?]*(?:추[워운울]|춥|기온|온도|몇\s*도|쌀쌀|영하))(?P<곳>(?:[가-힣]{2,4}(?:은|는|에|에서|도)?\s+)?)\S*(?:추[워운울]|춥|몇\s*도|기온|온도|쌀쌀|영하)[^?]*", r" \g<앞> \g<곳> 최저기온은", "새벽 기온은 하루 최저기온으로 답합니다. "),
    (r"(?<=내일|모레)\s*(?P<앞>[가-힣]{2,4}\s+)?(?:한|대)?낮(?:에는|에|엔|은|이)?\s*(?=[^?]*(?:추[워운울]|춥|기온|온도|몇\s*도|더[워운울]|덥|따뜻|따듯))(?P<곳>(?:[가-힣]{2,4}(?:은|는|에|에서|도)?\s+)?)\S*(?:추[워운울]|춥|몇\s*도|기온|온도|더[워운울]|덥|따뜻|따듯)[^?]*", r" \g<앞> \g<곳> 최고기온은", "낮 기온은 하루 최고기온으로 답합니다. "),
    (r"오늘\s*(?:새벽|아침)(?:에는|에|은|이)?\s*(?=[^?]*(?:추[워운울웠]|춥|기온|온도|몇\s*도|쌀쌀))(?:([가-힣\s]*?)(?:기온|온도)?(?:은|이|는)?\s*(?:많이|얼마나|제일|더)?\s*(?:추[워운울웠]|춥|몇\s*도|기온|온도|쌀쌀)\S*)(?:\s*(?:몇\s*도|얼마|어때|어떻|떨어|내려)\S*)?", r"오늘 \1 최저기온은?", "오늘 잰 기온은 내일 들어와, 하루 최저기온 예상으로 답합니다. "),
    (r"(?:폭염|무더위)\s*(?:일\s*)?(?:때|에|날)(?:에는|에|는)?\s*(?=(?:전기|전력)[^?]*얼마)", "제일 더운 날 ", "가장 더웠던 날로 답합니다. "),
    (r"한파\s*(?:때|에|날)(?:에는|에|는)?\s*(?=(?:전기|전력)[^?]*얼마)", "제일 추운 날 ", "가장 추웠던 날로 답합니다. "),
    (r"김장철\S*", "11월에", "김장철을 11월로 보고 답합니다. "),
    (r"(?:[가-힣]+\s+가는데\s*)?(?:길(?:이|은|도)?\s*(?:안\s*)?(?:미끄\S*|얼었\S*|얼까\S*|얼어\S*|빙판\S*)|(?:밖에?\s*)?(?:나가도|나가면|걸어도)\s*(?:안\s*)?미끄\S*|빙판\s*길?\S*(?:\s*(?:조심|위험|있|생[기길겼])\S*(?:\s*(?:돼|해|할|되)\S*)?)?)", "비 와?", "길이 얼었는지는 자료가 없어 비나 눈이 올지로 답합니다. "),
    (r"(?:에어컨|냉방)\S*(?:\s*(?:때문에|틀어서|켜서|쓰느라))?\s*(?:전기|전력)\S*\s*(?:제일|가장)?\s*많이\s*(?:쓰는|쓴|쓰던)\s*(?:날|때)\S*(?:\s*언제\S*)?", "여름에 전기 제일 많이 쓴 날은 언제야?", "냉방에 쓴 전기만 따로 잰 자료는 없어 여름에 전기를 가장 많이 쓴 날로 답합니다. "),
    (r"유동\s*인구|생활\s*인구", "인구", "지나다니는 사람 수는 자료에 없어 그곳에 사는 사람 수로 답합니다. "),
    (r"(?:이|가)?\s*(?:더\s*)?(?:많이\s*)?(?:유입|전입)\S*\s*(?=곳|데|동네|지역|구|편|쪽)|(?:이|가)?\s*(?:더\s*)?(?:많이\s*)?(?:유입|전입)(?:되|하|돼|됐|이)\S*", "가 더 많은 ", "사람이 얼마나 들어오고 나갔는지는 자료에 없어 지금 사는 사람 수로 답합니다. "),
    (r"(?:어제|그제|그저께|지난\s*주|아까)\s*(?:보다|랑|이랑|하고|와|에\s*비해)\s*(?:오늘|지금)?", "지금 ", "지난 때의 값은 남겨 두지 않아 지금 얼마나 붐비는지만 답합니다. "),
    (r"평소\s*(?:보다|랑|이랑|하고|와|에\s*비해)\s*(?:오늘|지금)?", "지금 ", "서울시가 평소와 비교해 매긴 단계로 답합니다. "),
]


def shop(q):
    """질문이 말한 업종. ask_what의 「가게」 한 줄. 「가게」 「상권」처럼 업종을 말하지 않은 것은 빼고, 없으면 None."""
    return next((w for w in ask_what(q) if w[0] == "가게" and w[1] != "가게"), None)


def area(town, q):
    """질문이 말한 한 곳 (갈래, 줄들). 「부평역」은 부평동으로 본다. 없으면 전국, 두 곳이 넘으면 None. 뒤의 것은 바꿔 읽었다고 밝히는 말."""
    tell = ""
    m = re.search(r"(?<![가-힣])([가-힣]{2,4})역(?=\s|$|[에은이가의을,?])", q)
    if m and any(c[0] == "동" for c in town.at.get(m[1] + "동", [])):
        q, tell = q.replace(m[0], m[1] + "동", 1), f"{m[1]}역 둘레를 따로 잘라 낸 자료는 없어 {m[1]}동 전체로 답합니다. "
    got = town.find(q)[0]
    if isinstance(got, str) or len(got) > 1:
        return None, ""
    if not got:
        return ("나라", frozenset(town.t.index)), ""
    return max(got[0], key=lambda c: town.total(c[1], ["인구"])), tell


def none(q):
    for pat, say, asks in NONE:
        if re.search(pat, q):
            return _no(say) | {"예시": asks}
    return None


def idea(q, money):
    """뜻이나 생각을 묻는 질문. 일반적인 설명이라고 밝히고, 자료가 보여 주는 데까지만 말한다."""
    talk = "일반적인 설명이고, 이곳의 자료로 확인한 것은 아닙니다."
    if re.search(r"유동\s*인구", q) and re.search(r"무조건|항상|꼭|반드시|좋은\s*(?:거|건|것)|좋을까|중요", q) and not re.search(PLACE.replace("|곳", ""), q):
        return mix.out(f"무조건 좋지는 않습니다. 지나다니는 사람이 많아도 가게에 들르지 않으면 매출로 이어지지 않고, 그런 자리는 임대료가 비싸고 경쟁하는 가게도 많은 편입니다. 파는 것과 맞는 사람이 지나가는지, 그 시간에 문을 여는지, 임대료를 내고도 남는지를 함께 봐야 합니다. {talk} "
                       "이곳에는 유동인구와 임대료 자료가 없고, 동네마다 가게 한 곳에 주민이 몇 명인지는 답할 수 있습니다.", "유동인구가 많은 곳이 좋은지", "일반적인 설명", asks=["인천에서 카페 경쟁이 덜한 동네는?", "부평역 근처에 카페 차리면 괜찮을까?"])
    if re.search(r"(?:주거|거주|상주)\s*인구", q) and re.search(r"(?:직장|근무)\s*인구|직장인", q) and re.search(r"중요|먼저|우선|어떤\s*(?:데이터|자료|것|걸)|뭘|무엇", q):
        return mix.out(f"배달 음식점이라면 주거인구를 먼저 보고, 점심 장사를 크게 할 생각이면 직장인구도 함께 보는 편이 맞습니다. 저녁과 주말에는 집에서 시키는 주문이 많고, 평일 점심에는 일터에서 시키는 주문이 생기기 때문입니다. 배달이 닿는 거리 안의 인구를 봐야 하고, 같은 음식을 파는 가게가 몇 곳인지도 중요합니다. {talk} "
                       "동네마다 사는 사람과 일하는 사람, 음식점이 얼마나 되는지는 답할 수 있습니다. 배달 주문 자료는 없습니다." if "배달" in q else
                       f"저녁과 주말 손님이 많은 가게는 주거인구를, 평일 점심 손님이 많은 가게는 직장인구를 먼저 보는 편이 맞습니다. {talk} 동네마다 사는 사람과 일하는 사람이 얼마나 되는지는 답할 수 있습니다.",
                       "주거인구와 직장인구 가운데 볼 것", "일반적인 설명", asks=["부평구는 어떤 동네야?", "인천에서 음식점 경쟁이 덜한 동네는?", "강남구에 일하는 사람이 몇 명이야?"])
    if "코스피" in q and "코스닥" in q and re.search(r"차이|다른|달라|구분", q) and not re.search(r"\d|수익|올랐|오른|얼마|수치|등락", q) and money.get("market"):
        return mix.two_markets(money["market"])
    return None


WET = r"(?<![가-힣])(비|눈)(?:가|이)?\s*(?:많이\s*)?(?:오는|온|올|오면|왔을|내리는|내린|내리면)|장마(?:철|\s*때)?"


DEGREE = r"(?<![\d.])(\d|10|한|일)\s*도(?:씩|만|가|정도|쯤)?\s*(?:더\s*)?(?:(떨어|내려|내리|낮아|추워|하락)|(?:오르|올라|높아|더워|상승|변하|변할|바뀌|바뀔))"  # 「기온이 1도 내려가면」

HARDER = r"(?P<n>(?!))?(?:(?P<c>추[워우위][^?]*면|기온[^?]*(?:떨어|내려|낮아)\S*면)|더[워우위][^?]*면|기온[^?]*(?:오르|올라|높아)\S*면)[^?]*얼마나\s*(?:더|많이|늘|올라)"  # 「추위가 심해지면 전력수요 얼마나 늘어?」


def power(q, data, today):
    one = re.search(DEGREE, q) or re.search(HARDER, q)
    if one and re.search(r"전기|전력|수요", q) and not re.search(r"SMP|smp|가격|요금|발전|내일|모레|어제|오늘|지난|작년|20\d\d", q):
        return mix.per_degree(data, bool(one[2]) or bool(re.search(r"추[워위운]|겨울", q)), int(one[1]) if (one[1] or "").isdigit() else 1)
    wet = re.search(WET, q)
    if wet and re.search(r"전기|전력|수요", q) and re.search(r"더|덜|많|적|늘|줄|영향|관계|상관|차이", q) and not re.search(r"SMP|smp|가격|요금|발전|태양광|내일|모레|어제|오늘|지난|작년|올해|\d", q):
        a = mix.wet_power(data, wet[1] == "눈")
        return a | {"답": "장마철만 따로 보지 않고, 비가 온 평일을 모두 봐서 답합니다. " + a["답"]} if a and not wet[1] else a
    if not re.search(r"전력|전기|수요|SMP|smp|도매\s*가격|발전", q):
        return None
    if re.search(r"(?:맑은|화창한|흐린|쨍쨍한|해\s*(?:난|나는|뜬))\s*날", q) and re.search(r"더|덜|많|적|영향|관계|차이", q) and not re.search(r"SMP|smp|가격|요금|발전|태양광|내일|모레|어제|오늘|지난|작년|올해|\d", q):
        return mix.clear_power(data, bool(re.search(r"흐린", q)))
    price = r"SMP|smp|도매\s*가격|전력\s*(?:시장\s*)?가격|전기\s*(?:도매)?\s*가격|시장\s*가격"
    if re.search(r"태양광|햇빛|햇볕|일조|쨍쨍|화창|맑은\s*날|해가?\s*(?:많이|잘|오래)\s*(?:나|뜨|비)", q) and re.search(price, q) and re.search(r"낮아|낮은|싸|내려|떨어|경향|관계|영향|상관", q):
        return mix.solar_price(data)
    if re.search(r"수요|사용량", q) and re.search(price, q) and re.search(r"무조건|항상|꼭|올라|오르|오를|관계|상관|영향|비례|따라|(?:많은|높은|늘어난)\s*날|(?:많으|높으|늘)면", q) and not re.search(r"내일|예측|어제|지난|작년|\d", q):
        return mix.demand_price(data)
    if re.search(price, q) and re.search(r"(?:제일|가장|크게)[^?]*(?:오른|올랐|상승|뛴|내린|내렸|하락|떨어)", q) and re.search(r"시기|언제|때|달", q) and not re.search(r"시간대|몇\s*시|20\d\d", q):
        return mix.price_jump(data, bool(re.search(r"내린|내렸|하락|떨어", q)))
    season = re.search(r"(?:이번|올|올해)\s*(겨울|여름)", q)
    if season and re.search(r"수요|사용|전기|전력", q) and re.search(r"언제|시기|때", q) and re.search(r"높|많|최대|피크|최고", q) and re.search(r"예상|예측|전망|[을일]까|높을|많을|될|쓸|언제쯤", q):
        return mix.peak_season(data, today, season[1] == "여름")
    if re.search(r"최대|최고|피크|역대", q) and re.search(r"수요|사용량|전기|전력|부하", q) and not re.search(price, q) and re.search(
            r"기록\S*\s*(?:또\s*|다시\s*)?(?:깰|깨질|깨지|넘을|넘길|갱신[할될하되]|경신[할될하되]|세울|나올)|(?:몇|얼마)\S*\s*(?:MW|메가\S*|만)?\s*(?:까지|정도)?\s*(?:갈까|오를까|올라갈까)", q) and not re.search(r"오늘|내일|모레|이번\s*주|다음\s*주|주말|\d", q):
        return mix.peak_season(data, today, "여름" in q or not season and "겨울" not in q and 4 <= today.month <= 9, True)
    return None


def places(q, data):
    """동네 자료를 엮는 질문."""
    town = data.town
    if town is None or re.search(r"폐업|망[한했하해]|문\s*닫|집값|전세|아파트|(?:개업|창업)\S*\s*(?:많|수|건수)|늘었|늘어|줄었|줄어|[줄늘]지|안\s*[줄늘]|충전|SMP|전력|코스피|코스닥", q):
        return None
    if re.search(r"은퇴|노후|퇴직|부모님|정년", q) and re.search(rf"{PLACE}|살기|이사|추천", q):
        at, tell = area(town, q)
        return mix.retire(town, *at, q) if at and at[0] != "동" else None
    kind = shop(q)
    if kind is None:
        if re.search(r"경쟁\s*(?:업체|가게|점포|업소)|비슷한\s*가게", q):
            at, _ = area(town, q)
            return _no("어느 동네의 어떤 가게인지 알려 주시면 그곳에 같은 업종이 몇 곳인지 답합니다.") | {"예시": ["부평역 근처에 카페 차리면 괜찮을까?", "송도에 미용실 몇 곳 있어?", "인천에서 카페 경쟁이 덜한 동네는?"]}
        return None
    who = next((w for w in ask_what(q) if w[0] == "인구" and w[1] not in ("인구", "남자", "여자")), None)
    at, tell = area(town, q)
    if at is None:
        return None
    level, rows = at
    q = re.sub(r"^\S+(?:\s+가게)?\s*(?:차리|열)(?:려는데|려고\s*하는데)(?:요)?[,.]?\s+(?=[^?]*몇\s*(?:개|곳|군데))", "", q)  # 「…차리려는데 인천에 치킨집 몇 개나 있어」의 「데」는 어디를 묻는 말이 아니다
    lack = "".join(f"{w} 자료는 없습니다. " for w in [" · ".join(x for x, pat in (("임대료", r"임대료|월세|권리금"), ("유동인구", r"유동\s*인구"), ("매출", r"매출")) if re.search(pat, q))] if w).replace(" · ", "와 ")
    lack = lack.replace("자료는 없습니다. ", "자료는 없어 주민 수와 가게 수로 답합니다. ")
    if who and re.search(r"유리|나을까|좋을까|될까|맞을까|잘\s*될", q) and level in ("나라", "시도"):
        return mix.suits(town, level, rows, kind, who)
    if re.search(rf"{OPEN}|장사|괜찮|경쟁|분석", q) and level in ("동", "시군구") and not re.search(r"덜|어느\s*동|어디", q):
        a = mix.spot(town, level, rows, kind, tell)
        return a | {"답": lack + a["답"]} if a["됨"] and lack else a
    if re.search(r"주변|근처|우리\s*동네", q) and level == "나라":
        return _no("어느 동네인지 알 수 없습니다. 동네 이름을 넣어 물어보세요.") | {"예시": [f"부평역 근처에 {kind[1]} 차리면 괜찮을까?".replace("과 ", " "), "인천에서 카페 경쟁이 덜한 동네는?"]}
    if not who and (re.search(r"경쟁|포화|레드\s*오션|블루\s*오션|틈새|(?:인구|주민|사람)\S*\s*(?:수\s*)?(?:대비|에\s*비해|비해)|한\s*곳당", q) or re.search(OPEN, q) and re.search(PLACE, q) and not re.search(r"인구\S*\s*많|사람\S*\s*많", re.sub(r"유동\s*인구", "", q))) and level != "동":
        a = mix.rivals(town, level, rows, kind, q)
        return a | {"답": lack + a["답"]} if a["됨"] and lack else a
    return None


def cars(q, data):
    """충전기가 모자란 곳."""
    if not re.search(CHARGE, q) or not re.search(r"부족|모자[라란]|적은|드문|대비|인구", q) or not re.search(PLACE, q) or re.search(r"빈|비어|비었|남은|요금", q) or data.live is None or data.town is None:
        return None
    st, names = data.live.get("ev/state.json"), data.live.get("ev/places.json")
    if not st or not names:
        return _no("충전기 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    side = next((z for k, z in sorted(SAY.items(), key=lambda x: -len(x[0])) if re.search(rf"(?<![가-힣]){k}", q)), None)
    a = mix.chargers(data.town, st, names, side)
    return a


def charger_town(q, data, again):
    """「광교에 빈 충전기 있어?」. 충전기 주소에는 행정동 이름이 없으므로, 못 찾으면 그 동네가 있는 도시 이름을 붙여 다시 찾는다."""
    if not re.search(CHARGE, q) or data.town is None or data.live is None:
        return None
    if "찾지 못했습니다" not in (r := again(q))["답"] or r["됨"]:
        return None
    got = data.town.find(q)[0]
    if isinstance(got, str) or len(got) != 1 or len(got[0]) != 1 or got[0][0][0] != "동":
        return None
    name = max((k for k in data.town.at if k in q), key=len)
    r = again(f"{data.town.t.loc[min(got[0][0][1]), '시군구'].split()[0]} {re.sub(rf'{name}[가-힣]*', name, q)}")
    return r if r["됨"] else None


def crowded(q, data):
    """서울 밖이 지금 붐비는지. 실시간 인구는 서울에만 있다."""
    if not re.search(rf"{BUSY}|{CALM}", q) or not re.search(NOW, q) or re.search(rf"살아|사는|살고|거주|주민|인구|집값|전세|아파트|{CHARGE}|주차|출국|공항|도서관|열람실|자전거|따릉이|민원|주민\s*센터|전기|전력|도로|교통|버스|비행기|{SHOP}", q):
        return None
    if data.town is None or "서울" in q:
        return None
    q = re.sub(r"(?<![가-힣])([가-힣]{2,4})역(?=\s|$|[에은이가의을,?])", lambda m: m[1] if any(c[0] == "동" for c in data.town.at.get(m[1] + "동", [])) else m[0], q)
    got = data.town.find(q)[0]
    if isinstance(got, str) or not got:
        return None
    t = data.town.t
    if any("서울" in set(t.loc[sorted(c[1]), "시도"]) for c in got[0]):
        return None
    name = max((k for k in data.town.at if k in q), key=len, default="") or data.town.label(*got[0][0], short=True)  # 「송도」를 「송도1~5동」이라 하지 않는다
    return _no(f"{eun(name)} 지금 사람이 얼마나 모여 있는지 알 수 없습니다. 실시간 인구는 서울시가 재는 역과 시장, 공원, 관광지에만 있습니다. {name}의 빈 충전기와 주차장 빈자리, 사는 사람 수는 답할 수 있습니다.") | {"예시": [f"{name}에 빈 충전기 있어?", f"{name}에 사람 얼마나 살아?", "지금 서울에서 제일 한산한 곳은?"]}


def outing(q, data, again):
    """주말 서울 나들이: 날씨와 지금 한산한 곳을 한 번에."""
    if not re.search(PLAY, q) or "서울" not in q or not re.search(rf"혼잡|한산|{BUSY}|{CALM}", q) or data.live is None:
        return None
    day = next((m[0] for m in [re.search(r"이번\s*주말|다음\s*주말|주말|내일|모레|오늘|[월화수목금토일]요일", q)] if m), "오늘")
    sky, now = again(f"{day} 서울 비 와?"), again("지금 서울에서 제일 한산한 공원은?")
    if not now["됨"]:
        return now
    front = "혼잡도 예상은 몇 시간 뒤까지만 있어, 한산한 곳은 지금 값으로 답합니다. " if day != "오늘" else ""
    text = now["한줄"] + " " + " ".join(now["본문"]) + (f" 날씨는 이렇습니다. {sky['한줄']} {' '.join(sky['본문'])}" if sky["됨"] else "")
    return mix.out(front + text + " 가기 전에 한 번 더 물어보시면 그때 값으로 답합니다.", f"서울 나들이, {day} 날씨와 한산한 공원", ", ".join(x["출처"] for x in (now, sky) if x["됨"]), now["줄"], now["그래프"] + (sky["그래프"] if sky["됨"] else []), ["지금 홍대 붐벼?", "한강공원 중에 한산한 곳은?"])


def hot(q, data, today):
    if not re.search(r"폭염|무더위|더위|열사병|온열", q) or not re.search(PLACE, q) or not re.search(r"취약|위험|심한|심했|조심|많[은이았]", q) or re.search(r"전력|전기|수요", q) or not len(data.spots):
        return None
    return mix.heat(data, data.town, today)


BIG_CITY = ("서울", "인천", "부산", "대구", "광주", "대전", "울산")  # 관측 지점이 시내에 있는 큰 도시


def weather(q, data, again):
    """「내일 부평 비 와?」. 구나 동에는 관측 지점이 없으므로 그 도시의 값으로 답하고 밝힌다."""
    if data.town is None or not re.search(r"비\s*(?:와|오|올|내|많|소식)|우산|눈\s*(?:와|오|올|내)|추[워운울]|춥|더[워운울]|덥|기온|날씨|몇\s*도", q) or re.search(rf"전기|전력|수요|SMP|집값|아파트|전세|비싸|{SHOP}|{BUSY}|{CALM}", q) or re.search(PLACE, q):
        return None
    if any(c in q for c in BIG_CITY):
        return None
    bare = re.sub(r"우산\S*", " ", q)  # 광주에 우산동이 있다
    got = data.town.find(bare)[0]
    if isinstance(got, str) or len(got) != 1:
        return None
    level, rows = max(got[0], key=lambda c: data.town.total(c[1], ["인구"]))
    cities = {data.town.t.loc[min(c[1]), "시도"] for c in got[0]}
    name = max((k for k in data.town.at if k in bare), key=len, default="")
    if level not in ("시군구", "동") or len(cities) > 1 and re.search(r"[구군동읍면]$", name):  # 「중구」는 어디인지 알 수 없다
        return None
    city = data.town.t.loc[min(rows), "시도"]
    if city not in BIG_CITY or not name or len(data.spots) and any(name.startswith(k[:2]) for k in data.spots.index.get_level_values(1).unique()):
        return None
    r = again(q.replace(name, city, 1))
    front = f"{name}에는 기상청 관측 지점이 없어 {city} 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


PEAKS = {"한라산": "제주", "설악산": "속초", "지리산": "산청", "오대산": "대관령", "태백산": "태백", "치악산": "원주", "북한산": "서울", "관악산": "서울", "도봉산": "서울", "소백산": "영주", "속리산": "보은", "계룡산": "대전", "덕유산": "장수",
         "내장산": "정읍", "가야산": "합천", "팔공산": "대구", "무등산": "광주", "월악산": "충주", "주왕산": "청송", "토함산": "경주", "마니산": "강화"}  # 산과 가까운 기상청 지점


def mountain(q, again):
    """「한라산 눈 왔어?」. 산 위에서 잰 값은 없으므로 가까운 지점의 값으로 답하고 밝힌다."""
    m = re.search("|".join(PEAKS), q)
    if not m or not re.search(r"비|눈|우산|추[워운울웠]|춥|더[워운울웠]|덥|기온|날씨|몇\s*도|옷", q) or re.search(r"집값|아파트|전세|월세|인구", q):
        return None
    r = again(re.sub(r"(?:에|으로|로)?\s*(?:(?:등산|산행|놀러|여행|캠핑)\s*(?:을|를)?\s*)?(?:가는데|가려는데|갈\s*건데|갈\s*거야|가려고\s*(?:하는데|해))(?:요)?[,.]?(?=\s)", " ", q.replace(m[0], PEAKS[m[0]], 1)))
    if not r["됨"]:
        return None
    front = f"{m[0]} 위에서 잰 값은 없어 가까운 {PEAKS[m[0]]}의 값으로 답합니다. "
    tail = f"산은 높이 오를수록 이보다 춥고, {PEAKS[m[0]]}에 비가 와도 산 위에는 눈이 올 수 있습니다."
    return r | {"답": f"{front}{r['답']} {tail}", "알림": (front + r["알림"]).strip(), "본문": [*r["본문"], tail]}


def bigger(q, data, again):
    """「광주가 대전보다 커?」. 무엇이 큰지 말하지 않은 두 곳은 인구로 비교한다."""
    m = re.fullmatch(r"([가-힣]{2,8}?)(?:이|가|은|는)\s+([가-힣]{2,8}?)\s*보다\s*(?:더\s*)?(?:커|큰가|큰\s*(?:도시|동네|곳)|크)[가-힣]*[?.!]*", q)
    m = m or re.fullmatch(r"([가-힣]{2,8}?)(?:이랑|랑|하고|와|과)\s+([가-힣]{2,8}?)(?:이랑|랑|하고)?\s*(?:중에서?|중|가운데)?\s*(?:어디가|어느\s*(?:쪽|곳|도시|동네)[이가]|뭐가|누가)?\s*(?:더\s*)(?:커|큰가|큰\s*(?:도시|동네|곳|데)|크)[가-힣]*[?.!]*", q)
    if not m or data.town is None or not all(w in data.town.at for w in m.groups()):
        return None
    r = again(f"{m[1]}이랑 {m[2]} 인구 비교")
    front = "어느 쪽이 큰지는 사는 사람 수로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def rainy_season(q, today, again):
    """「작년 장마 때 비 얼마나 왔어?」. 장마가 언제 시작하고 끝났는지는 자료에 없어, 기상청 평년값(1991~2020년)의 가장 이른 시작(제주 6월 19일)부터 가장 늦은 끝(중부 7월 26일)까지로 읽는다."""
    if "장마" not in q or not re.search(r"비|강수|강우|왔|내렸|기온|더웠|날씨", q) or re.search(r"내년|올까|예상|예측|전망|전기|전력|수요|가격|시작|끝|언제부터|언제까지", q):
        return None
    year = "" if re.search(r"20\d\d|작년|지난해|재작년|올해|금년", q) else f"{today.year - (today < today.replace(month=7, day=26))}년 "
    new = re.sub(r"(?:(?:지난|이번|올)\s*)?장마(?:\s*(?:철|기간|때))*(?:에는|에|엔|는|은|동안)?", f"{year}6월 19일~7월 26일에 ", q)
    r = again(" ".join(new.split()))
    front = "장마가 시작하고 끝난 날의 기록은 없어, 보통 장마가 드는 6월 19일~7월 26일로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def swap(q, again):
    """가까운 자료로 바꾸어 다시 묻는다. 바꿔도 답이 안 나오면 None."""
    new, front = q, ""
    for pat, to, say in SWAP:
        if to == "지금 " and (not re.search(rf"{BUSY}|{CALM}", re.sub(pat, " ", new)) or re.search(r"인구|살|전기|전력|수요|거래|충전|기온|날씨", q)):
            continue
        if to == "오늘 " and re.search(rf"전기|전력|수요|SMP|도매|{BUSY}|{CALM}", q):
            continue
        if to == "인구" and not re.search(PLACE, q):  # 「송도 유동인구」에 사는 사람 수를 내밀지 않는다. 어디가 많은지를 물을 때만 바꾼다
            continue
        if "들어오고" in say and re.search(rf"{SHOP}|투자|자금", q):
            continue
        out = re.sub(pat, to, new)
        if out != new:
            new, front = out, front + say
    if new == q:
        return None
    new = re.sub(r"(?<=[가-힣\d])\s+가 더 많은", "가 더 많은", " ".join(new.split()))
    r = again(new)
    if not r["됨"]:
        return None
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}


def reply(question, data, today, now, again):
    """again은 바꾼 질문을 나머지 규칙에 다시 묻는 함수. 그 답은 이미 나눠져(easy.finish) 있다."""
    q = question.strip()
    if (m := re.search(FEWEST, q)) and shop(m[2]):  # 「카페 차리려는데 부평에서 카페 제일 적은 동네」는 가게 수로 줄 세우는 질문이다
        rest = m[1] + q[m.end():]
        q = rest if shop(rest) else re.sub(r"(?=제일|가장)", f"{m[2]} ", rest, count=1)
    bare = re.sub(r"라고\s*(?:볼|할)\s*수\s*있을까(?:요)?", "야", re.sub(ME, " ", q))
    bare = re.sub(r"^(.+[?.!])\s*(?:여기(?:는)?\s*)?([가-힣]{2,6}?)(?:이야|야|인데|이에요|예요|입니다)[.!]?$", r"\2 \1", bare.strip())  # 「내일 우산 필요해? 부평이야」
    bare = re.sub(r"(\d\s*(?:억|천만|백만|만)\S{0,2}?)\s*(?:의\s*|짜리\s*)?예산(?=으로|이면|에)|(?<![가-힣])예산\s*(?:은|이|을)?\s*(?=(?:약\s*|한\s*)?\d[\d,.]*\s*(?:억|천만|만))", r"\1", bare)  # 「3억 예산으로 살 수 있는 동네」. 충남 예산군으로 읽지 않는다
    bare = " ".join(bare.split()) or q
    r = (sun.reply(bare, today, data.town) or solar_ahead.reply(bare, data, today) or idea(q, data.money or {}) or births.reply(bare, data, today) or college.reply(bare, data, today) or budget.reply(bare, data, today) or company.reply(bare, data, today) or figures.reply(bare, data, today) or rooms.reply(bare, data, today) or air.reply(bare, data.live, now) or facts.reply(bare, data, today) or oil.reply(bare, data, today) or power(q, data, today) or none(q) or cars(q, data) or charger_town(bare, data, again) or crowded(q, data) or outing(q, data, again) or hot(q, data, today) or places(q, data) or rainy_season(bare, today, again) or mountain(bare, again) or bigger(bare, data, again) or weather(bare, data, again) or swap(bare, again))
    if r:
        return r
    return again(bare) if bare != question.strip() else None
