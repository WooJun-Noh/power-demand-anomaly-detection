"""묻는 말에 딸려 온 말을 떼고 다시 묻는다: 「할머니인데 내일 추워?」의 「할머니인데」, 「속초 해변 추울까?」의 「해변」.

ask는 질문 하나를 처음부터 끝까지 답하는 함수(web.reply)다.
"""

import re

import pandas as pd

from . import hours, spots
from .left import lead
from .nearby import drop_side, reply as nearby
from .planner import PART
from .sun import AT
from .topic import mountain
from .words import holiday

SEA = r"(?<=밤)바다|바닷가|바다(?:가|는|에|에서)?(?=\s|[?.!]|$)|(?:해변|해수욕장)(?:은|는|이|가|에|에서)?"
SKY = r"추[워운울]|춥|더[워운울]|덥|따뜻|따듯|기온|온도|날씨|몇\s*도|(?<![가-힣])(?:비|눈)\s*(?:와|오|올|내)"


def seaside(q, ask):
    """「속초 해변 내일 추울까?」. 바닷가에서 잰 값은 없으므로 그 지역의 값으로 답하고 밝힌다."""
    if not re.search(SEA, q) or not re.search(SKY, q):
        return None
    r = ask(" ".join(re.sub(rf"(?:(?:봄|여름|가을|겨울)\s*)?(?:{SEA})", " ", q).split()))
    front = "바닷가만 따로 본 날씨는 없어 그 지역의 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


WEAR = (r"(?:무슨\s*옷|어떤\s*옷|옷|뭐|뭘|무엇을?|어떻게|패딩|롱패딩|코트|외투|겉옷|목도리|장갑|내복|반팔|긴팔)(?:차림|을|를|은|이)?(?:\s*(?:뭐|뭘|어떻게|얼마나|두껍게|따뜻하게|든든히|좀))*\s*(?:껴입|입|챙기|챙겨|걸치|걸쳐|필요|껴|끼|낄|두르|둘러|매야|매고)\S*"
        r"(?:\s*(?:돼|되|될|할|하|해|좋|가|나가)\S*)*(?:\s*(?:정도|만큼)(?:로|야|인가|일까)?)?")


def clothes(q, today, ask):
    """「내일 뭐 입지?」 「내일 패딩 입어야 돼?」. 옷은 정해 주지 않고, 고르는 데 쓸 예상 기온으로 답한다."""
    if not re.search(WEAR, q) or re.search(r"가게|매장|전기|수요(?!일)", q):
        return None
    rest = " ".join(re.sub(WEAR, " ", q.rstrip("?!. ")).split())
    rest = rest if re.search(SKY, rest) else f"{rest} {'더워' if 5 <= today.month <= 9 else '추워'}"
    r = ask((rest if re.search(WHEN + r"|\d\s*일", rest) else f"오늘 {rest}") + "?")
    front = "무엇을 입을지 고르실 수 있게 예상 기온으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


ASIDE = re.compile(r"^(?P<말>[^?!.,]{1,24}?(?:인데|는데|은데|던데|건데|이라서?|라서|니까|끝나고|마치고))(?:요)?[,.]?\s+(?P<뒤>\S.*)$")  # 묻기 전에 하는 제 사정. 「할머니인데 …」
WHO = (r"해돋이|일출|해맞이|보러|할머니|할아버지|할머님|할아버님|할미|할멈|할매|할배|할망|물어보|여쭤보|여쭈|묻|사장님|팀장님?|소장님|과장님|반장님|하래|하라|시켜|시키|관리하|피크|어머니|아버지|엄마|아빠|어머님|아버님|부모님|시부모님|장모님|장인|손주|손자|손녀|아들|딸|아이|애기|애들?|아기|조카|동생|언니|오빠|누나|형|남편|아내|와이프|가족|여자|남자|친구|"
       r"시골|퇴직|은퇴|내려|귀농|귀촌|이사|발령|났|전학|입학|"
       r"군대|신병|훈련병|신혼\s*부부|노부부|부부|둘|셋|하나|키우|수험생|군인|회사원|학부모|임산부|임신부|선생님|교사|간호사|의사|농부|어부|농사|짓|배달|배송|택배|운동|조깅|러닝|달리기|출근|퇴근|등교|하교|장사|운전|기사|사장|직원|알바|학생|초등학생|중학생|고등학생|대학생|외국인|"
       r"가게|매장|매일|날마다|늘|항상|혼자|밖|바깥|야외|오토바이|자전거|청년|취준생|취업\\s*준비생|자취생|자취|신혼|은퇴|간|전기|전력|시설|설비|공장|건물|빌딩|안전|에너지|관리|담당|관리자|담당자|관리원|관리인|기술자|일|일하|근무|사람|살|사시|사|계시|있|가|오|오시|가시|놀러|보러|끝나고|마치고|교대|야간|주간|캠핑|낚시|등산|골프|스키|산책|나들이|소풍|가야|가려|갈|해돋이|일출|여행|출장|공부|시험|준비|자격증|기능사|기사|생신|생일|환갑|칠순|결혼식|면접|장례식|돌잔치|병문안|콘서트|공연|우리|저희|저|제|나|내|저는|나는|모시고|데리고|함께|같이|치러|하러|타러|만나러|친정|시댁|처가|고향")


ASKED = r"많|적|줄|늘|동네|인구|같은|비싸|싸|싼|높|낮|오르|오른|올랐|내리|내린|내렸|미국|일본|중국|유럽|해외|외국(?!인)"  # 이런 말이 든 것은 제 사정이 아니라 물음의 한쪽이다(「사람 많이 사는데 병원 적은 동네」)


WHEN = r"새해(?:\s*첫\s*날)?|신정|오늘|내일|모레|글피|크리스마스|(?:이번|다음)\s*주(?:\s*말)?|주말|(?:다음\s*주\s*)?[월화수목금토일]요일|\d{1,2}월\s*\d{1,2}일"


SHIFT = r"(?<!\d)\d{1,2}\s*시(?:\s*(?:\d{1,2}분|반))?(?:에|쯤|쯤에|까지|부터)?(?=\s*(?:출근|퇴근|일어나|기상|등교|하교|교대|근무|나가|나와|출발|도착))"  # 「아침 7시에 퇴근인데」


TIME = r"새벽|아침|저녁|밤|오전|오후"


def alone(q, data, ask):
    """묻기 전에 한 제 사정을 떼고 다시 묻는다. 그 안의 지역 이름은 남기고(「부산 사는데 내일 비 와?」), 사람과 하는 일 말고 다른 것이 있었으면 뺐다고 밝힌다. 안 되면 None."""
    m = ASIDE.match(q)
    if not m or re.search(rf"\d|{ASKED}", re.sub(rf"\d{{1,2}}월\s*\d{{1,2}}일|오늘|{SHIFT}", "", m["말"])) or data.town is None:
        return None
    when = re.search(rf"(?:{WHEN})(?:에)?(?:\s*(?:새벽|아침|저녁|밤)(?:에|까지)?(?=\s))?", m["말"]) if not re.search(WHEN, m["뒤"]) else None  # 「새해 첫날 강릉 가는데 추울까」의 새해 첫날은 남긴다
    words_ = (m["말"].replace(when[0], " ") if when else m["말"]).split()
    at = [next((w[:n] for n in range(len(w), 1, -1) if w[:n] in data.town.at and re.fullmatch(r"(?:에서|에|의|은|는|이|가|인데|으로|로)?", w[n:])), "") for w in words_]
    near = [a for a in at if a]
    rest = m["뒤"]
    if time := re.search(rf"(?<![가-힣])(?:{TIME})(?=에|까지|부터|\s)", m["말"].replace(when[0], " ") if when else m["말"]):  # 「새벽에 배달하는데 내일 추워?」는 내일 새벽을 물은 것이다
        rest = rest if re.search(TIME, rest) or not re.search(SKY, rest) else f"오늘 {time[0]}에 {rest}" if not re.search(WHEN, rest) else re.sub(rf"(?:{WHEN})(?:에)?(?=\s)", lambda w: f"{w[0].removesuffix('에')} {time[0]}에", rest, count=1)
    said = rf"{TIME}|\d{{1,2}}시" if re.search(TIME, rest) else r"(?!)"  # 옮겨 넣은 때는 뺐다고 하지 않는다
    other = [w for w, a in zip(words_, at) if not a and not re.fullmatch(rf"(?:{WHO}|{said}|{PART}|인데|는데|은데|던데|이라서?|라서|니까|하|시)+", w)]
    r = ask(" ".join([*([when[0]] if when else []), *(a for a in near if a not in rest), rest]))
    if not r["됨"]:
        return r if not other and re.search(r"이름을 넣어 물어보|함께 적어 주", r["답"]) else None  # 지역만 더 적으면 되는 질문이다
    front = lead([" ".join(w for w, a in zip(words_, at) if not a)]) if other else ""
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if front else r


HEATING = r"(?:도시\s*)?(?:가스|난방|보일러)\s*(?:비|요금|값)(?:가|는|은|도|이|를|을)?"


def heating(q, ask):
    """「가스비 많이 나오겠네 이번 주 계속 추워?」. 난방비 자료는 없으므로 추위만 답하고 밝힌다."""
    if not re.search(HEATING, q) or re.search(r"전기|전력|수요(?!일)|발전", q):
        return None
    rest = " ".join(re.sub(rf"{HEATING}(?:\s*(?:또|많이|더|얼마나|엄청|덜|적게|좀))*(?:\s*(?:나[오올왔]|걱정|들|올[라랐]|무섭|아끼|줄)\S*)?(?:\s*(?:것|거|수)\s*\S+)?", " ", q).split())
    rest = m[1] if (m := re.match(rf"[^?]*?{HEATING}[^?]*?(?:인데|는데|은데|니까|라서)(?:요)?[,.]?\s+(\S.*)$", q)) and re.search(SKY, m[1]) else rest  # 「난방비 때문에 걱정인데 다음 주 더 추워지나」
    if re.search(SKY, rest) and (r := ask(rest))["됨"]:
        front = "가스비나 난방비가 얼마나 나올지는 자료에 없어 날씨로만 답합니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}
    return {"됨": False, "답": "가스비나 난방비가 얼마나 나올지는 자료에 없습니다. 가스 요금이 얼마나 올랐는지와 앞으로 얼마나 추울지는 답할 수 있습니다.", "예시": ["가스비 작년보다 올랐어?", "이번 주 추워?", "이번 겨울 작년보다 추워?"]}


FREEZE = r"(?:(?:수도|수돗물|수도관|수도\s*계량기|계량기|배관|보일러|물|길|도로|강|호수)(?:이|가|은|는|도)?\s*)?(?:꽁꽁\s*)?(?:얼(?:까|겠|어|지|려|음|\s*(?:것|거|수|정도|만큼))|동파|서리)\S*(?:\s*(?:내[리릴려린]|생[기길]|맺|끼|앉|될|되|돼|걱정|위험|조심|붙|있|없|같)\S*|\s*(?:정도|만큼)(?:로|야|까지)?(?:\s*(?:추|춥)\S*)?)*"


def freeze(q, ask):
    """「이번 주에 서리 내릴까」 「내일 수도 얼까」. 서리나 동파를 알리는 자료는 없으므로 최저기온 예상으로 답하고 밝힌다."""
    if not re.search(FREEZE, q) or re.search(r"냉동|얼음\s*(?:값|가게|공장)|전기|전력|수요(?!일)|집값|어제|그제|지난|저번|작년", q):
        return None
    rest = " ".join(re.sub(FREEZE, " ", q.rstrip("?!. ")).split())
    when = "" if re.search(WHEN + r"|이번|다음|\d\s*일", rest) else "이번 주"
    r = ask(" ".join(f"{when} {rest} 최저기온은?".split()))
    front = "서리나 동파를 알리는 예보는 자료에 없어 최저기온으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


HABIT = r"(?:더운|추운|따뜻한|따듯한|시원한|(?:비|눈)(?:가|이)?\s*(?:많이\s*)?(?:제일|가장)?\s*(?:많이\s*)?오는)\s*(?:곳|도시|지역|지방|데|동네|고장)"


def usually(q, today, ask):
    """「우리나라에서 제일 더운 도시 어디야」. 때를 말하지 않고 늘 그런 곳을 물으면 한겨울 하루가 아니라 지난 한 해로 답한다."""
    if not re.search(HABIT, q) or not re.search(r"제일|가장|젤|많이\s*오는", q) or not re.search(r"우리\s*나라|한국|대한민국|전국|도시|지방|지역", q):
        return None
    if re.search(rf"{WHEN}|지금|현재|요즘|요새|어제|그제|지난|저번|이번|올해|작년|재작년|최근|\d|봄|여름|가을|겨울|밤|새벽|아침|낮|저녁|집값|전세|월세|인구|가게|전기", q):
        return None
    wet = re.search(r"(비|눈)(?:가|이)?\s*(?:(?:제일|가장|많이)\s*)*오는", q)
    r = ask(f"작년에 {wet[1]} 가장 많이 온 곳은 어디야?" if wet else f"작년에 {q}")
    if wet and not r["됨"]:  # 쌓인 눈은 지난해 자료가 없다. 오늘 눈이 올지로 답하지 않고 그렇다고 말한다
        return r
    front = f"때를 말하지 않아 {today.year - 1}년 한 해로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def snowy(q, ask):
    """「울릉도 겨울에 눈 많이 와?」. 늘 그런지를 물은 것이므로 오늘 눈이 올지가 아니라 지난겨울로 답한다."""
    m = re.search(r"(?<![가-힣])겨울(?:철)?(?:에는|에|엔|이면)?(?=\s.*(?:눈|비)(?:이|가|도|은|는)?\s*(?:많이|자주|얼마나|잘)\s*(?:오|와|내|온))", q)
    if not m or re.search(rf"{WHEN}|지금|현재|요즘|어제|지난|저번|이번|올해|작년|재작년|올\s*겨울|\d|어디|곳|전기", q):
        return None
    r = ask(f"{q[:m.start()]}지난겨울에{q[m.end():]}")
    front = "늘 그런지는 자료에 없어 지난겨울이 어땠는지로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


TODAY = (r"(?:(?:[가-힣]+(?:은|는|에|도)?\s+){0,3}(?:(?:날씨|기온|온도)(?:가|는|이|은)?\s*)?(?:(?:많이|좀|엄청|얼마나|아직|또)\s*)*"
         r"(?:추워|추운가|춥나|춥니|춥습니까|더워|더운가|덥나|덥니|따뜻해|따듯해|따뜻한가|쌀쌀해|몇\s*도(?:야|예요|에요|인가|지|임|니)?)(?:요)?|(?:[가-힣]+(?:은|는|에|의)?\s+){0,2}날씨(?:는|가)?(?:\s*(?:어때|어떤가|좋아|알려\s*줘|어떠니|어떰))?(?:요)?)\s*[?.!]*")


_CITY = rf"((?:{'|'.join(sorted(AT, key=len, reverse=True))})시?)"
_FEEL = r"(추워|추운가|춥나|춥니|더워|더운가|덥나|덥니|따뜻해|따듯해)(?:요)?\s*[?.!]*"
TWO = (rf"(?:오늘(?:은)?\s+)?{_CITY}(?:이|가|은|는)?\s+{_CITY}보다\s*(?:(?:더|많이|훨씬|좀)\s*)*{_FEEL}|"  # 「대구가 부산보다 추워?」 「대구랑 부산 중에 어디가 더 추워」
       rf"(?:오늘(?:은)?\s+)?{_CITY}(?:이랑|랑|하고|과|와)\s*{_CITY}\s*(?:중에?서?\s*)?(?:어디|어느\s*(?:쪽|곳))(?:이|가)?\s*(?:(?:더|많이)\s*)*{_FEEL}")


APART = (rf"(?:오늘(?:은)?\s+)?{_CITY}(?:이|가|은|는)?\s+{_CITY}보다\s*(?:몇\s*도(?:나|쯤|정도)?|얼마나)\s*(?:(?:더|많이)\s*)*(추[워운울]|춥|더[워운울]|덥|따뜻|따듯|낮|높)\S*(?:\s*\S{{1,3}})?\s*[?.!]*|"  # 「서울이 부산보다 몇 도 추워?」
         rf"(?:오늘(?:은)?\s+)?{_CITY}(?:이랑|랑|하고|과|와)\s*{_CITY}\s*(?:의\s*)?(?:기온|온도|날씨)?\s*(?:차이|차)(?:가|는)?\s*(?:몇\s*도|얼마)?\S*(?:\s*(?:나|돼|되|있)\S*)?\s*[?.!]*")


ANY = r"(?:오늘(?:은)?\s+)?([가-힣]{2,5}?)(?:이|가|은|는)\s+([가-힣]{2,5}?)보다\s*(?:몇\s*도(?:나|쯤|정도)?|얼마나)\s*(?:(?:더|많이)\s*)*(추[워운울]|춥|더[워운울]|덥|따뜻|따듯)\S*\s*[?.!]*"  # 대관령처럼 AT에 없는 지점


def today_sky(q):
    """「서울 추워?」 「부산 날씨」. 때를 말하지 않고 지금 일로 물으면 어제 잰 값이 아니라 오늘의 예상으로 답한다."""
    if m := re.fullmatch(TWO, q):
        return f"오늘 {m[1] or m[4]}{'이랑' if (ord((m[1] or m[4])[-1]) - 0xAC00) % 28 else '랑'} {m[2] or m[5]} 중에 어디가 더 {m[3] or m[6]}"
    if (m := re.fullmatch(ANY, q)) and not re.search(r"요즘|요새|올해|작년|지난|어제|그제|오늘|내일|모레|평소|평년|예년|이번|다음|겨울|여름|아침|저녁|예상", m[1] + m[2]):
        return f"오늘 {m[1]}{'이랑' if (ord(m[1][-1]) - 0xAC00) % 28 else '랑'} {m[2]} 중에 어디가 더 {'추워' if re.match('추|춥', m[3]) else '더워' if re.match('더|덥', m[3]) else '따뜻해'}"
    if (m := re.fullmatch(APART, q)) and re.search(r"도|기온|온도|날씨|[추더]|춥|덥|따", q[len(m[1] or m[4]):]):
        a, b = m[1] or m[4], m[2] or m[5]
        return f"오늘 {a}{'이랑' if (ord(a[-1]) - 0xAC00) % 28 else '랑'} {b} 중에 어디가 더 {'추워' if not m[3] or re.match(r'추|춥|낮', m[3]) else '더워' if re.match(r'더|덥', m[3]) else '따뜻해'}"
    if not re.fullmatch(TODAY, q) or re.search(rf"{WHEN}|{ASKED}|어제|그제|지난|저번|이번|다음|올해|올\s*겨울|올\s*여름|작년|최근|요즘|요새|지금|현재|평소|평년|보다|중에|이랑|하고|앞으로|뒤|후|연말|연시|연휴|명절|설날|추석|내년|모든|겨울|여름|봄|가을|날(?!씨)|(?<!어)때|제일|가장|어디|어느|언제|왜|지역|전기|밤|새벽|아침|낮|저녁|오전|오후", re.sub(r"많이\s*(?=추|춥|더|덥)", "", q)):  # 「대전 많이 추워?」의 「많이」는 어디가 많은지를 묻는 말이 아니다
        return q
    return "오늘 " + re.sub(r"(날씨(?:가|는)?)\s*좋아", r"\1 어때", q)


TONIGHT = r"(오늘|내일)\s*밤(?:에는|에|엔|은|의)?\s*(?=.*(?:최저|영하|몇\s*도\S*\s*(?:떨어|내려|야|까지)|추[워운울]|춥))"


def tonight(q, data, today, ask):
    """「오늘 밤에 부산 몇 도까지 떨어져」. 시각마다의 예상이 있으면 hours.py가 답하고, 여기는 그것을 못 만든 날의 답이다. 하루의 최저는 대개 새벽에 나오므로 그날의 값만 말하면 지나간 새벽을 답하게 된다. 그날과 이튿날의 최저를 함께 말한다."""
    m = re.search(TONIGHT, q)
    if not m or not len(data.sky) or hours.ready(data) or re.search(r"전기|전력|수요(?!일)|보다|비교|눈|(?<![가-힣])비|바람", q):
        return None
    said, rest = spots.find(re.sub(TONIGHT, " ", q), spots.names(data))
    if len(said) > 1 or re.search(spots.WHERE, rest):
        return None
    d = data.sky[data.sky.index.isin(said[0][1], level=1)] if said else data.sky
    low = d["최저"].groupby(level=0).mean()
    a = pd.Timestamp(today) + pd.Timedelta(days=int(m[1] == "내일"))
    b = a + pd.Timedelta(days=1)
    if a not in low.index or b not in low.index:
        return None
    place = spots.label(*said[0]) if said else "전국"
    r = ask(f"{'내일' if m[1] == '오늘' else '모레'} {said[0][0] if said else ''} 최저기온은?")
    if not r["됨"]:
        return None
    front = "밤만 따로 낸 최저기온은 없어 앞뒤 이틀의 최저기온으로 답합니다. "
    text = f"{place} 최저기온은 {a:%Y-%m-%d} {low[a]:.1f}°C, {b:%Y-%m-%d} {low[b]:.1f}°C쯤으로 예상합니다."
    text = re.sub(r"\d{4}-\d\d-\d\d", lambda x: {0: "오늘", 1: "내일", 2: "모레"}[(pd.Timestamp(x[0]) - pd.Timestamp(today)).days], text)
    more = "하루 가운데 가장 추운 때는 대개 해 뜰 무렵이라, 밤사이 최저기온은 이튿날 값에 가깝다고 보시면 됩니다. 다만 낮부터 추워지는 날에는 이튿날 최저가 그날 늦은 밤에 나올 수 있습니다."
    return r | {"답": front + text + " " + more, "알림": front.strip(), "한줄": text, "본문": re.split(r"(?<=다\.) ", more)}


CHEAP = r"(?:(?:내일|오늘|요즘|주말에?)\s*)?(?:(?:전기\s*(?:세|요금|료)|전기)\S*\s*(?:아끼|절약|줄이|덜\s*내|적게\s*내)\S*[^?]*(?:몇\s*시|언제|시간)\S*[^?]*|(?:전기\s*(?:세|요금|료))\S*\s*(?:제일\s*|가장\s*)?(?:싼|저렴한|싸|저렴)\S*\s*(?:시간대?|때)\S*(?:\s*(?:언제|몇\s*시)\S*)?\s*[?.!]*)"


def cheap(q, ask):
    """「내일 전기세 아끼려면 언제 써야 해」. 집에서 내는 요금은 시간과 상관이 없다고 말하고 도매가격이 싼 때를 답한다."""
    if not re.fullmatch(CHEAP, q) or re.search(r"누진|한전|고지서|방법|심야\s*전기|전기\s*차|충전|세탁기|건조기|식기\s*세척기|식세기|빨래|설거지|청소기|다리미", q):  # 집안일을 언제 할지는 요금표로 답한다(bill.when)
        return None
    day = "내일 " if "내일" in q else ""
    r = ask(f"{day}도매가격 싼 시간은 언제")
    front = "보통의 주택용 요금제는 하루 어느 시간에 써도 값이 같아, 시간마다 달라지는 도매가격(발전소가 전기를 파는 값)으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def days_with(q, data, today, ask):
    """자료가 아직 없는 날을 가장 가까운 날로 바꿔 묻는다: 오늘의 발전원(이튿날 아침에 들어온다)과 새해 첫날의 도매가격(예측은 내일까지)."""
    if re.search(r"어제", q) and re.search(r"오늘", q) and re.search(r"발전|원전|원자력|석탄|가스|LNG|태양광|신재생|수력", q) and not re.search(r"내일|시간|몇\s*시|언제|가격|요금|주가|SMP|smp", q) and len(data.gen):
        last = data.gen.dropna(how="all").index[-1].date()
        a = last - pd.Timedelta(days=1)
        if last >= today:
            return None
        rest = " ".join(re.sub(r"(?:어제|오늘)(?:이랑|랑|하고|과|와|보다|의|은|는|이)?|비교\S*|차이\S*|더|많\S*|적\S*|늘\S*|줄\S*", " ", q).split())
        r = ask(f"{a.year}년 {a.month}월 {a.day}일이랑 {last.year}년 {last.month}월 {last.day}일 {rest.rstrip('?.! ')} 비교")
        front = "오늘 발전량은 내일 아침에 들어와, 자료가 있는 마지막 이틀을 비교해 답합니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None
    m = re.search(r"(?:내년\s*)?(?:신정|새해(?:\s*첫\s*날)?)(?:에는|에|은|의)?", q)
    if m and re.search(r"도매|SMP|smp|전력\s*가격", q) and not re.search(r"작년|올해|지난|20\d\d|[썼쌌었였]|보다|비교", q) and today.month == 12:
        first = pd.Timestamp(today.year + 1, 1, 1)
        if len(data.price_model) and first in data.price_model.dropna().index and (first - pd.Timestamp(today)).days == 1:
            return ask(" ".join(q.replace(m[0], "내일", 1).split()))
        r = ask(" ".join(q.replace(m[0], f"{today.year}년 1월 1일", 1).split()))
        front = f"{'새해 첫날의 도매가격 예측은 오늘 오전에 나옵니다. 그때까지는' if (first - pd.Timestamp(today)).days == 1 else '도매가격은 내일까지만 예측해,'} 지난 새해 첫날로 답합니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None
    return None


CSAT = {2024: (11, 14), 2025: (11, 13), 2026: (11, 19), 2027: (11, 18)}  # 수능을 본 날. 한국교육과정평가원 시행 계획(2028학년도 수능까지 발표됨)


def exam(q, today):
    """「작년 수능 날 추웠어?」의 수능을 날짜로. 해를 말하지 않으면 가장 최근의 수능."""
    m = re.search(r"(?:(20\d\d)년\s*|(작년|지난해|올해|금년|재작년|지난)\s*)?(?:대학\s*)?(?:수능(?:\s*시험)?|수학\s*능력\s*시험)\s*(?:보는\s*날|보던\s*날|당일|날|때|한파)?(?=에|은|는|이|도|\s|$|[?.!])", q)
    if not m or re.search(r"수능\S*\s*(?:끝|본|보고|준비|공부|치)|점수|등급|성적|학원|최저\s*등급|며칠\s*(?:남|이야)|언제", q):
        return q
    past = [y for y, (mo, d) in CSAT.items() if today.replace(year=y, month=mo, day=1).replace(day=d) <= today]
    year = int(m[1]) if m[1] else today.year - {"작년": 1, "지난해": 1, "재작년": 2, "올해": 0, "금년": 0}[m[2]] if m[2] and m[2] != "지난" else max(past)
    if year not in CSAT:
        return q
    tail = "추웠어?" if "한파" in m[0] else ""
    rest = f"{q[:m.start()]}{year}년 {CSAT[year][0]}월 {CSAT[year][1]}일{q[m.end():]}"
    return re.sub(r"\s*(?:있었|왔었|왔)\S*\s*[?.!]*$", f"에 {tail}", rest) if tail else rest


HOMEWORK = (r"(?<![가-힣])(?:(?:학교|회사|방학)\s*)?(?:숙제|과제|발표|리포트|레포트|보고서|수행\s*평가|논문|조별\s*과제)(?:\s*자료)?\s*(?:로|용으로|용|때문에|를|을|에)?"
            r"(?:\s*(?:준비|제출|작성|쓰|써|쓸|하|해야|내야|넣)\S*)*(?:\s*(?:되는데|하는데|되서|돼서|해서|하는|거라|건데))?(?:요)?[,.]?\s+(?=\S)")


def homework(q):
    """「발표 준비하는데 작년 총 사용량 알려줘」의 앞말. 무엇에 쓰려는지는 답을 바꾸지 않으므로 떼고 읽는다. 바로 뒤가 물음의 전부일 때만."""
    m = re.search(HOMEWORK, q)
    if not m:
        return q
    front = q[:m.start()].strip()
    if front and not re.fullmatch(r"\S*(?:인데|는데|은데)(?:요)?[,.]?|(?:제가|내가|저|나|학생)", front):
        return q
    rest = q[m.end():].strip()
    return rest if len(rest) >= 4 else q


COAST = {"정동진": "강릉", "경포대": "강릉", "경포해변": "강릉", "낙산사": "속초", "간절곶": "울산", "호미곶": "포항", "광안리": "부산", "성산일출봉": "성산", "향일암": "여수", "왜목마을": "서산", "땅끝마을": "해남", "을왕리": "인천", "정서진": "인천", "대천해수욕장": "보령", "보신각": "서울", "광화문": "서울", "청계천": "서울"}  # 이름난 바닷가와 가까운 기상청 지점


def coast(q, ask):
    """「신정에 정동진 추울까?」 「경포대 내일 비 와?」. 그곳에서 잰 값은 없으므로 가까운 지점의 값으로 답하고 밝힌다. 해가 뜨는 때는 sun.py가 그 자리로 답한다."""
    m = re.search("|".join(COAST), q)
    if not m or not re.search(rf"{SKY}|바람|습[해하도]", q) or re.search(r"해돋이|일출|일몰|해맞이|해\s*(?:뜨|뜰|떠|지는|지나|져)|붐|한산|집값|아파트|월세|전세", q) or not (r := ask(re.sub(rf"(?:{COAST[m[0]]}\s+)?(?:종로\s+)?{m[0]}", COAST[m[0]], q, count=1)))["됨"]:
        return None
    front = f"{m[0]}에서 잰 값은 없어 가까운 {COAST[m[0]]}의 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}


PLACE = r"(?!(?:작년|재작년|올해|지난해|전국|평균|전세|매매|월세|예전|옛날|어제|지금|요즘|그때|당시|처음|코로나|이전|최고|최저|고점|저점|아파트|빌라|주택|신축|구축|금리|물가|월급|소득|생각|다른|여기|거기|우리|서민|내년|지난|이번|저번)(?![가-힣]*[시구군동]\s))[가-힣]{2,6}"
TURN = [
    (rf"^(?P<ㄱ>{PLACE})(?:은|는|의)?\s+(?P<값>집값|아파트\s*(?:값|가격|매매가)|전세(?:금|값|가)?|월세)(?:이|가|은|는)?\s*(?P<ㄴ>{PLACE})\s*보다(?:는)?\s*(?:더\s*)?(?P<말>비싸|비싼|높|싸|싼|낮|저렴)[가-힣]*\s*[?.!]*$", lambda m: f"{m['ㄱ']}이랑 {m['ㄴ']} {m['값']} 어디가 더 {'비싸' if m['말'][0] in '비높' else '싸'}?", ""),  # 「창원 집값 부산보다 싸?」는 두 곳을 견주는 질문
    (r"(?:20(?:2[7-9]|[3-9]\d)\s*년|앞으로|미래|\d+\s*년\s*(?:뒤|후))(?:에는|에|의)?\s*(?=(?:[가-힣]+\s*)?(?:인구|사람\s*수)(?![가-힣]*\s*예산))", "", "앞으로의 인구를 내다본 자료는 없어 지금 인구로 답합니다. "),
    (r"(?:집\s*앞에?\s*|근처에?\s*)?(?<![가-힣])버스(?:가|는|이)?\s*(?:몇\s*대(?:나)?|얼마나|많이|자주)\s*(?:다니|다녀|와|오[나는니]|지나)(?!\S*\s*(?:동네|곳|데(?![가-힣])|지역|도시|구|동)(?![가-힣]*역))\S*", "버스 정류장 몇 개야", "버스가 몇 대 다니는지는 자료에 없어 정류장 수로 답합니다. "),  # (이런 말을, 이렇게 바꾸어 처음부터 다시 묻고, 이렇게 밝힌다). 밝히는 말은 「…답합니다.」로 끝난다. 바꾼 말이 다시 걸리면 안 된다
    (r"((?:설|추석)(?:날)?(?:\s*연휴)?|명절(?:\s*연휴)?)(?:에는|에|엔|이면|때는?|동안)?\s*(전기|전력)(?!\s*차)\S*\s*(?:(?:사용량|수요|소비|쓰는\s*(?:양|게))\S*\s*)?(?:(?:얼마나|많이|좀|더|몇\s*(?:퍼센트|%|프로))\S*\s*)*(?:줄|감소)\S*(?=\s*[?.!]*$)", r"\1에 \2 덜 써?", ""),  # 「설 연휴에 전기 얼마나 줄어」는 일주일 전과 견주어야 답이 된다
    (r"(?:고시원|고시텔|[쉐셰]어\s*하우스)(?!\s*(?:말고|빼고|아니))", "원룸", "고시원이나 셰어하우스의 월세는 자료에 없어 오피스텔과 빌라의 값으로 답합니다. "),
    (r"(?:(?:제일|가장)\s*)?(?:돈(?:이|도)?|부자(?:가|들이|들)?|재산(?:이|도)?)\s*(?:(?:제일|가장)\s*)?많(?:은|이\s*사는)\s*(?=(?:구|시|군)(?:[은는이가\s?.!]|$))|(?:(?:제일|가장)\s*)?잘\s*사는\s*(?=(?:구|군)(?:[은는이가\s?.!]|$))", "재정자립도가 가장 높은 ", "주민이 얼마나 버는지는 구와 시까지 나눈 자료가 없어, 구청과 시청이 스스로 거두는 돈의 비율(재정자립도)로 답합니다. "),
    (r"(?:(?:제일|가장)\s*)?취업(?:이|도)?\s*(?:(?:제일|가장)\s*)?(?:잘\s*)?안\s*되는\s*(?:곳|지역|데|도시|시도)(?:은|는|이|가)?(?:\s*어디\S*)?|(?:(?:제일|가장)\s*)?취업(?:이|도|하기)?\s*(?:(?:제일|가장)\s*)?(?:힘든|어려운)\s*(?:곳|지역|데|도시|시도)(?:은|는|이|가)?(?:\s*어디\S*)?", "실업률이 가장 높은 시도는?", "취업이 얼마나 어려운지는 실업률로 답합니다. "),
    (r"(?:(?:제일|가장)\s*)?취업(?:이|도|하기)?\s*(?:(?:제일|가장)\s*)?(?:잘\s*되는|쉬운|좋은)\s*(?:곳|지역|데|도시|시도)(?:은|는|이|가)?(?:\s*어디\S*)?", "고용률이 가장 높은 시도는?", "취업이 얼마나 잘되는지는 고용률로 답합니다. "),
    (r"(?:이번\s*겨울|올\s*겨울|올해\s*겨울)(?:은|에|의)?\s*(?:추위(?:가|는)?\s*(?:얼마나\s*)?(?:심\S*|어때\S*|강\S*|세\S*)|(?:많이|얼마나)\s*(?:춥|추[워운울])\S*)", "올겨울 작년 겨울보다 추워?", "얼마나 추운지는 작년 겨울의 같은 때와 비교해 답합니다. "),
    (r"병원(?:이|은|까지)?\s*(?:(?:제일|가장)\s*)?(?:멀리\s*있는|먼)\s*(?=동네|곳|데|지역|마을)", "응급실이 제일 먼 ", "병원까지의 거리는 응급실이 있는 병원만 재어 두어 응급실로 답합니다. "),
    (r"((?:석탄|가스|LNG|원자력|태양광)\s*)발전소(?:는|를|가|도|들)?\s*(?:(?:요즘|요새|최근(?:에)?|계속|점점|많이)\s*)*(줄|늘)(?:이|리|어들|어나|고)\S*(?:\s*(?:있|거|게|건|추세|맞|중)\S*)*(?=\s*[?.!]*$)", r"\1발전 \2고 있어?", "발전소가 몇 곳인지는 자료에 없어 발전량으로 답합니다. "),
    (r"(?:바람\S*(?:\s*(?:세|불|많이|강)\S*)*[?,.]?\s*)?(?:비행기|항공편|여객선|(?<![가-힣])배)(?:는|가|이|도)?\s*(?:잘\s*|못\s*)?(?:뜰|뜨|결항|지연|취소)\S*(?:\s*(?:수\s*있\S*|있\S*|되\S*|될\S*|돼\S*))?(?:\s*바람\S*)?", "바람 세?", "비행기나 배가 뜰지는 자료에 없어 바람이 얼마나 불지로 답합니다. "),
    (r"강남\s*(?:3|삼|세)\s*구(?:의|는|은)?\s*(집값|아파트\s*(?:값|가격|시세|매매가)?|전세(?:금|값|가)?|매매가?)[^?]*", r"강남구랑 서초구랑 송파구 \1 비교", ""),  # 강남구 하나로 답하던 것
    (r"([가-힣]+구)[\s,]+([가-힣]+구)[\s,]+([가-힣]+구)\s+(?=(?:집값|아파트|전세|매매|인구|월세))", r"\1랑 \2랑 \3 ", ""),  # 「강남구 서초구 송파구 집값 비교」에서 하나를 빼고 답하던 것
    (r"(?:에어컨|냉방|냉방기|선풍기)(?:이랑|랑|이나|하고|과|와|보다|이|가)?\s*(?:난방|난방기|히터|전기\s*장판|온풍기)[^?]*(?:(?:더|많이|덜)[^?]*(?:먹|써|쓰|들|나)\S*|(?:더|많)[^?]*(?:뭐|어느|게)\S*)\s*(?=[?.!]*$)|(?:난방|난방기|히터|전기\s*장판|온풍기)(?:이랑|랑|이나|하고|과|와|보다|이|가)?\s*(?:에어컨|냉방|냉방기|선풍기)[^?]*(?:더|많이|덜)[^?]*(?:먹|써|쓰|들|나)\S*\s*(?=[?.!]*$)", "여름이랑 겨울 중에 언제 전기 더 써", "냉방과 난방에 쓴 전기만 따로 잰 자료는 없어 여름과 겨울의 전체 사용량으로 답합니다. "),
    (r"내년\s*여름(?:에는|에|엔|은|이)?\s*(?:(?:많이|얼마나|또|더|엄청)\s*)*(?:더울|덥|더워|더운|폭염|무더)\S*(?:\s*(?:것|거)\S*)?", "올해 여름 평균기온은", "내년 여름의 날씨는 예상하지 않아, 올해 여름이 어땠는지로 답합니다. "),
    (r"(?:(?:오늘|내일|모레)\s*)?(?:올해\s*)?(?:마지막\s*)?(?:해\s*넘이|일몰|석양|노을)(?:을|를|은|는)?\s*(?:(?:보기\s*)?(?:좋은\s*)?(?:어디\S*|명소\S*|곳\S*|데(?![가-힣])))(?:\s*(?:서|에서))?(?:\s*(?:봐|보|볼|좋|가|갈|알려|추천|있)\S*)*", "해넘이 행사 어디서 해", "어디가 보기 좋은지는 자료에 없어, 연말연시에 열리는 해넘이 행사로 답합니다. "),
    (r"제야의?\s*종(?:을|를)?\s*(?:(?:칠|치는|울릴|울리는)\s*때|보러\s*\S*|타종\s*(?:때|행사)?)?(?:에|는)?\s*(?:보신각(?:은|는|에)?\s*)?(?=[^?]*(?:붐|혼잡|한산|사람\s*많))", "보신각 ", ""),
    (r"(?![^?]*(?:빨|먼저|일찍|몇\s*시|붐))(?:해\s*돋이|일출)(?:을|를|은|는)?\s*(?:어디\S*(?:\s*(?:서|에서))?\s*(?:봐|보|볼|좋|가|갈)|명소)\S*(?:\s*(?:좋|돼|될|까|추천|알려)\S*)*", "해돋이 보기 좋은 곳", ""),
    (r"(?P<때>새벽|아침|오전|낮|오후|저녁|밤)\s*\d{1,2}\s*시(?:에|쯤|쯤에|부터|까지)?\s*(?=(?:[가-힣]{2,5}\s*(?:에|에는|은|는)?\s+)?(?:비|눈)(?:가|이)?\s*(?:와|오|올|내))", r"\g<때>에 ", "비나 눈은 시각마다 예상하지 않아 그 무렵으로 답합니다. "),
    (r"(?:올해|금년)(?:에|에는|들어|\s*들어)?\s*(?=(?:[가-힣]+\s+){0,2}인구(?:가|는)?\s*(?:(?:얼마나|많이|몇\s*명)\s*)*(?:줄|늘)(?!어들\s*(?:까|전망)))", "", "올해 들어서의 변화는 따로 계산해 두지 않아 1년 전과 비교해 답합니다. "),
    (r"시도\s*별\s*전기차\S*(?:\s*(?:대수|등록)\S*)*", "전기차 제일 많은 시도는?", ""),
    (r"(?<=내일|모레)\s*(?:(?:제일|가장)\s*)(?:추울|더울)\s*때(?=\s*(?:전기|전력))", "", "전기를 언제 많이 쓸지는 시각마다 예측해 둔 값으로 답합니다. "),
    (r"(?<![가-힣])(?:낮|해)(?:이|가|는|은)?\s*(?:언제(?:부터|쯤|쯤부터)?|몇\s*월부터)\s*(?:다시\s*|점점\s*)?길어\S*", "낮이 가장 짧은 날은 언제야?", "낮은 가장 짧은 날이 지나면 길어집니다. "),
    (r"(?<![가-힣])(?:낮|해)(?:이|가|는|은)?\s*(?:언제(?:부터|쯤|쯤부터)?|몇\s*월부터)\s*(?:다시\s*|점점\s*)?짧아\S*", "낮이 가장 긴 날은 언제야?", "낮은 가장 긴 날이 지나면 짧아집니다. "),
    (r"(?<![가-힣])(?:낮|해)(?:이|가|는|은)?\s*(?:점점|요즘|이제)\s*(길어|짧아)(?:지|져|진)\S*(?:\s*(?:있|거|중)\S*)?", r"일주일 전보다 낮 \1졌어", ""),
    (r"(?<![가-힣])누가\s*(?=(?:더|많이|제일)[^?]*(?:만들|만드|발전|생산))", "뭐가 ", ""),  # 「원자력이랑 태양광 누가 더 만들어」
    (r"(?:전세|월세|매매)(?:가|금|값)?\s*(?:말고|빼고)\s+(?=(?:전세|월세|매매)(?:가|금|값)?(?:은|는|이)?\s*(?:시세\s*)?(?:얼마|몇|시세|어때|알려))", "", ""),
    (r"아파트\s*(?:말고|아니고|빼고)\s+(?=(?:\S+\s+){0,2}(?:오피스텔|빌라|원룸|투룸|다세대|연립)[^?]*(?:월세|전세))", "", ""),
    (r"(?:오늘\s*(?:밤\s*)?|12월\s*31일\s*(?:밤\s*)?|(?:새해|신년|연말)\s*)?(?:제야의?\s*종|보신각\s*종|타종식?|카운트\s*다운)(?:을|를|이)?\s*(?:(?:치|칠|울리|울릴|하|할|볼|보러\s*(?:가|갈)?)(?:는데|는|러)?\s*(?:때|시간|시각)?(?:에|엔|는)?)?(?=.*(?:몇\s*도|추[워운울]|춥|기온|영하|쌀쌀))",
     lambda m: "12월 31일 밤 12시에 " + ("" if re.search(r"부산|대구|인천|광주|대전|울산|서울|보신각\s*(?!종)", m.string) else "서울 "), ""),
    (r"(?:해\s*돋이|일출|해)(?:를|을|가)?\s*(?:볼|보는|뜨는|뜰|보러\s*(?:가|갈)?)(?:는데|\s*(?:때|시간|시각))(?:에|엔|는|은|쯤)*(?=.*(?:몇\s*도|추[워운울]|춥|기온|영하|쌀쌀))", "아침", "해 뜰 때만 따로 본 기온은 없어 아침 기온으로 답합니다. "),
]


COOLING = r"(?:에어컨|냉방|선풍기|난방|히터|전기\s*장판|온풍기)(?:기)?(?:을|를|이|가)?\s*(?:(?:많이|계속|다들|펑펑)\s*)*(?:때문에|탓에|덕분에|(?:틀어|켜|써|돌려|돌리|트느라|켜느라|쓰느라)\S*)\s+(?=[^?]*(?:전기|전력|수요))"


def cooling(q, ask):
    """「올여름에 에어컨 때문에 전기 최대 찍은 날」의 까닭. 냉난방에 쓴 전기만 따로 잰 자료는 없어, 떼고 물어 전체 사용량으로 답한다."""
    if not re.search(COOLING, q) or not (r := ask(" ".join(re.sub(COOLING, "", q, count=1).split())))["됨"]:
        return None
    front = "냉난방에 쓴 전기만 따로 잰 자료는 없어 전체 사용량으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}


VILLA = r"(?:아파트\s*(?:말고|아니고|빼고)\s*)?(?:빌라|연립(?:\s*주택)?|다세대(?:\s*주택)?|단독\s*주택|다가구(?:\s*주택)?)(?:은|는|이|가|도)?"


def villa(q, ask):
    """「인천 빌라 매매 얼마야」 「부평구 단독주택 얼마야」. 팔린 값은 아파트 것만 있어 아파트로 답하고 밝힌다. 빌라의 월세와 전세는 rooms.py가 답한다."""
    m = re.search(VILLA, q)
    if not m or not re.search(r"매매|실거래|팔|사려|살\s*때|사는\s*데" + ("|얼마|값|가격|시세" if re.search("단독|다가구", m[0]) else ""), q) or re.search(r"월세|전세|보증금|자취|원룸|오피스텔|착공|청약|대출|갚|동네|세금|땅|전기|비율|몇\s*(?:채|곳|명)", q):
        return None
    r = ask(" ".join(f"{q[:m.start()]}아파트 {q[m.end():]}".split()))
    front = "빌라나 단독주택이 팔린 값은 자료에 없어 아파트 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def turned(q, ask):
    if r := villa(q, ask):
        return r
    for pat, to, front in TURN:
        if re.search(pat, q) and ((r := ask(" ".join(re.sub(pat, to, q, count=1).split())))["됨"] or "모으지 못해" in r["답"]):  # 한쪽 값이 없는 비교는 없다고 말한다
            return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if front else r
    return None


OUT = r"(?:(?:강아지|댕댕이|아기|아이|애들?|가족)(?:랑|이랑|하고|들이랑)?\s*)?(?:산책|자전거|라이딩|따릉이|등산|캠핑|나들이|소풍|피크닉|조깅|러닝|달리기|골프|낚시|드라이브|오토바이|바이크|스쿠터|킥보드|배달|야외\s*(?:활동|운동|행사)|바깥\s*(?:놀이|활동)|놀이터|놀이공원|바람\s*쐬러|외출|서핑|세일링)(?:을|를|은|는|이|가|에|하러|타러|치러)?"
FIT = r"(?:(?:타|하|가|나가|치|놀|다녀와|가기|하기|타기|치기|나가기)(?:러)?(?:아|어|도|여)?도?(?:에)?\s*)?(?:(?:바람|날씨|기온)(?:은|이|는|가)?\s*)?(?:해도|타도|가도|나가도|쳐도|다녀와도)?\s*(?:될까|돼|되나|되겠|될\s*(?:것|거)|괜찮|좋[아을은나니지겠]|좋$|가능|할\s*만|갈\s*만|탈\s*만|무리|추[워운울]|더[워운울]|춥|덥|(?<=바람\s)[세쎄센셀]|(?<=바람)\s*(?:많|강)|미끄)\S*(?:\s*(?:같|날씨|날)\S*)?"


def outing(q, ask):
    """「내일 한강 자전거 타도 될까」 「내일 산책하기 좋아?」. 해도 되는지는 정해 주지 않고, 정하는 데 쓸 날씨 예상으로 답한다."""
    m = re.fullmatch(rf"(?P<앞>.*?)\s*(?P<일>{OUT})\s*(?P<말>{FIT})\s*(?P<뒤>(?:(?:오늘|내일|모레|이번\s*주말|주말)(?:에)?)?)\s*[?.!]*", q)
    if not m or re.search(r"좋은\s*(?:날|동네|곳|데|시간)|대여|남아|전기|도매|집|인구|가게|미세|공기|비용|얼마", q) or m["앞"].strip() and not re.fullmatch(rf"(?:(?:{WHEN}|{TIME}|\S{{2,6}})(?:에서|에|은|는)?\s*){{0,4}}", m["앞"].strip() + " "):
        return None
    rest = " ".join(re.sub(r"한강(?:\s*(?:공원|변))?(?:에서|에)?", "서울", f"{m['뒤']} {m['앞']}").split())
    rest = rest if re.search(WHEN, rest) else f"오늘 {rest}".strip()
    r = ask(f"{rest} 바람 세?" if "바람" in m["말"] else f"{rest} 추워?" if re.search(r"추|춥", m["말"]) else f"{rest} 날씨 어때?")
    front = "" if re.search(r"바람|추|춥|더[워운울]|덥", m["말"]) else "나가도 될지 고르실 수 있게 날씨 예상으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


NTH = {"두": 2, "세": 3, "네": 4, "2": 2, "3": 3, "4": 4}
RANKED = re.compile(r"가장 [^.]*?(?:은|는) (?P<a>[^.]*?\([^()]*\))[^.]*?입니다\. 그다음은 (?P<b>[^.]*(?:\.\d[^.]*)*?)입니다")


def nth(q, ask):
    """「서울에서 두 번째로 비싼 구」 「서울에서 강남 다음으로 비싼 구」. 순위를 물어 그 자리의 것을 먼저 말한다. 순위로 답한 글이 아니면 None."""
    m = re.search(r"(?<![가-힣\d])(?P<n>두|세|네|[2-4])\s*(?:번\s*째|등|위)(?:로|으로)?\s+|(?:(?:제일|가장)\s*)?(?P<x>[가-힣]{2,6}?)(?:구|시|동)?\s*다음(?:으로|에)?\s*(?:(?:제일|가장)\s*)?(?=(?:비싼|싼|많은|높은|큰|추운|더운|인구|잘\s))", q)
    if not m or re.search(r"다음\s*(?:주|달|해|날)", q) or m["x"] in ("그", "바로"):
        return None
    r = ask(" ".join(f"{q[:m.start()]} 제일 {q[m.end():]}".split()))
    got = RANKED.search(r["답"]) if r["됨"] else None
    if not got:
        return None
    rows = [got["a"].strip(), *re.split(r"(?<=\)),\s*", got["b"].strip())]
    if m["n"]:
        at = NTH[m["n"]] - 1
    else:
        at = next((i for i, w in enumerate(rows) if m["x"] in w.split("(")[0]), -2) + 1
    if not 0 < at < len(rows):
        return None
    order = {1: "두", 2: "세", 3: "네"}.get(at, "")
    if not order:
        return None
    name, value = re.fullmatch(r"(.*?)\(([^()]*)\)", rows[at]).groups()
    head = f"{order} 번째는 {name}({value})입니다. "
    old = r.get("알림", "")
    return r | {"답": (old + " " if old else "") + head + r["답"].removeprefix(old).strip(), "한줄": head.strip(), "본문": [r["한줄"], *r["본문"]]}


DAYS = {r"추석|한가위": "추석", r"설날|설|구정": "설날", r"크리스마스|성탄절": "기독탄신일", r"신정|새해\s*첫\s*날|1월\s*1일": "신정연휴", r"어린이날": "어린이날", r"광복절": "광복절", r"석가탄신일|부처님\s*오신\s*날": "부처님오신날", r"개천절": "개천절", r"한글날": "한글날", r"현충일": "현충일", r"삼일절|3\.1절": "삼일절"}
THAT_DAY = rf"(.*(?:제일|가장)\s*\S+\s*\S*\s*(?:날|때))(?:이|은|가|는)?\s*({'|'.join(DAYS)})(?:\s*(?:날|연휴|당일))?(?:이야|야|이지|지|인가|인가요|이었어|였어|이에요|예요|이죠|죠|이었나|였나|\s*맞[아지나죠]\S*)?(?:요)?\s*[?.!]*"


def that_day(q, today, ask):
    """「올해 전기 제일 적게 쓴 날이 추석이야?」. 그날을 찾아 답하고, 물은 휴일이 맞는지부터 말한다."""
    m = re.fullmatch(THAT_DAY, q)
    if not m or not (r := ask(f"{m[1]}은?"))["됨"]:
        return None
    day = re.search(r"(?:(20\d\d)년\s*)?(\d{1,2})월\s*(\d{1,2})일(?!~)", re.split(r"(?:때|날)[는은]", r["한줄"], maxsplit=1)[-1])
    if not day:
        return None
    year = int(day[1]) if day[1] else int(y[0]) if (y := re.search(r"20\d\d(?=년)", f"{q} {r['한줄']}")) else today.year - bool(re.search(r"작년|지난해", q))
    at = today.replace(year=year, month=int(day[2]), day=int(day[3]))
    names = {name: re.split(r"\|", pat)[0].replace("\\s*", " ") for pat, name in DAYS.items()}
    hit = next((n for n in names if (s := holiday(n, year)) and s[0] <= at <= s[1]), "")
    asked = next(name for pat, name in DAYS.items() if re.fullmatch(pat, m[2]))
    been = lambda w: f"{w} 연휴였습니다" if w in ("추석", "설날") else f"{w}{'이었습니다' if (ord(w[-1]) - 0xAC00) % 28 else '였습니다'}"  # noqa: E731
    front = f"맞습니다. {been(names[asked])}. " if hit == asked else f"아닙니다. {been(names[hit]) if hit else '다른 날이었습니다'}. "
    hour = re.search(r"한 시간으로 보면 (?:(20\d\d)년 )?(\d+)월 (\d+)일", r["답"])
    if hit != asked and hour and (s := holiday(asked, y := int(hour[1] or year))) and s[0] <= today.replace(year=y, month=int(hour[2]), day=int(hour[3])) <= s[1]:  # 하루로는 아니어도 가장 적게 쓴 한 시간은 그 휴일에 있다
        front = f"하루 평균으로 보면 아닙니다. 가장 적게 쓴 한 시간은 {names[asked]} 연휴에 있었습니다. "
    return r | {"답": front + r["답"], "한줄": front + r["한줄"]}


FAR = r"(?:(?:내년|올해|다가오는|돌아오는)\s*)?(?<!\d)(1[0-2]|[1-9])월(?:에는|에|은|달)?\s*(?:(?:많이|얼마나|또|엄청|제일)\s*)*(?:추울|더울|추우려|더우려|추워\s*질|더워\s*질|따뜻할)\S*(?:\s*(?:것|거)\S*)?"


def far_month(q, today, ask):
    """「내년 1월에 많이 추울까」. 엿새보다 먼 날씨는 예상하지 않으므로 가장 최근의 그 달이 어땠는지로 답한다."""
    m = re.search(FAR, q)
    if not m or int(m[1]) == today.month or re.search(r"\d\s*일|전기|전력|가격|발전", q):
        return None
    year = today.year - (int(m[1]) > today.month)
    r = ask(" ".join(f"{q[:m.start()]} {year}년 {m[1]}월 평균기온은?".split()))
    front = f"엿새보다 먼 날씨는 예상하지 않아, 가장 최근의 {m[1]}월이 어땠는지로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def both_ends(q, ask):
    """「올해 가장 더웠던 날이랑 가장 추웠던 날」. 하나만 답하던 것을 두 번 물어 나란히 답한다."""
    m = re.fullmatch(r"(?P<앞>.*?)(?:제일|가장|젤)\s*(?P<a>더웠던|더운|추웠던|추운)\s*날(?:이랑|하고|과|,)?\s*(?:(?:제일|가장|젤)\s*)?(?P<b>더웠던|더운|추웠던|추운)\s*날(?P<뒤>[^?]*)[?.!]*", q)
    if not m or m["a"][0] == m["b"][0] or re.search(r"전기|전력|수요|도매|가격|발전|차이", q):
        return None
    a, b = (ask(f"{m['앞']}가장 {m[k]} 날은?") for k in "ab")
    if not a["됨"] or not b["됨"]:
        return None
    old = a.get("알림", "")
    head = f"{a['한줄']} {b['한줄']}"
    return a | {"답": " ".join(x for x in (old, head, *a["본문"]) if x), "한줄": head, "본문": a["본문"], "줄": a["줄"]}


def record_day(q, ask):
    """「오늘이 올해 제일 추운 날이야?」. 올해 가장 추웠던(더웠던) 날을 찾아 그날의 예상과 비교한다."""
    m = re.fullmatch(r"(오늘|내일)(?:이|은|는)?\s*(올해|올\s*겨울|올\s*여름|이번\s*겨울)?(?:에|에서|들어)?\s*(?:제일|가장|젤)\s*(추운|더운|추울|더울)\s*날\S*(?:\s*(?:맞|되|될|돼)\S*)?\s*[?.!]*", q)
    if not m:
        return None
    cold, span = m[3][0] == "추", " ".join((m[2] or "올해").split())
    a, b = ask(f"{span} 가장 {'추웠던' if cold else '더웠던'} 날은?"), ask(f"{m[1]} 전국 {'추워' if cold else '더워'}?")
    at = lambda r: float(x[1]) if r["됨"] and (x := re.search(r"(-?\d+(?:\.\d+)?)°C", r["한줄"])) else None  # noqa: E731
    x, y = at(a), at(b)
    if x is None or y is None:
        return None
    hit = y < x if cold else y > x
    head = f"{m[1]}이 {span} 가장 {'추운' if cold else '더운'} 날{'이 될 수 있습니다' if hit else '은 아닐 것으로 봅니다'}. ".replace("날이 될", "날이 될")
    front = a.get("알림", "")
    text = f"{a['한줄']} {b['한줄']} 모두 전국 평균기온입니다. 지역마다는 다를 수 있습니다."
    return b | {"답": (front + " " if front else "") + head + text, "알림": front, "한줄": head.strip(), "본문": [a["한줄"], b["한줄"], "모두 전국 평균기온입니다. 지역마다는 다를 수 있습니다."]}


def commute(q, ask):
    """「출퇴근 시간에 전기 얼마나 써」. 두 때를 따로 물어 나란히 답한다."""
    if not re.search(r"출\s*[·,]?\s*퇴근", q) or not re.search(r"전기|전력|수요|도매|SMP|smp", q):
        return None
    a, b = (ask(re.sub(r"출\s*[·,]?\s*퇴근(?:\s*(?:시간대?|길|때))?", f"{w} 시간", q)) for w in ("출근", "퇴근"))
    if not a["됨"] or not b["됨"]:
        return None
    text = lambda r: " ".join([r["한줄"], *r["본문"]])  # noqa: E731
    return a | {"답": f"출근 시간과 퇴근 시간을 나누어 답합니다. {text(a)} {text(b)}", "알림": "출근 시간과 퇴근 시간을 나누어 답합니다.", "본문": [*a["본문"], b["한줄"], *b["본문"]], "줄": [*a["줄"], *b["줄"]], "그래프": [*a["그래프"], *b["그래프"]]}


def place_last(q, data):
    """「일하는 사람 많은 구 어디야 서울」 「공기 안 좋아? 인천」. 뒤에 붙인 지역 이름을 앞으로 옮긴다."""
    m = re.fullmatch(r"(.+(?:[?,]|야|요|어|아|지|나|니|까|가|때|봐|줘|해|워|와|은|는))\s+([가-힣]{2,5}?)(?:이야|야|인데|이에요|예요|입니다|요)?\s*[?.!]*", q)
    if not m or data.town is None or not any(c[0] in ("시도", "시군구") for c in data.town.at.get(m[2], [])) or re.search(r"(?:에서|보다|이나|이랑|랑|하고|와|과|아니면|및)$", m[1]):
        return q
    rest = m[1].rstrip("?, ")
    return f"{m[2]} {rest}" if not data.town.find(re.sub(r"우산(?!동)|장마", "비", rest))[0] else q


KIN = r"할머니|할아버지|어머니|아버지|엄마|아빠|어머님|아버님|(?:시|친정\s*)?부모님|장모님|장인|손주|손자|손녀|아들|딸|조카|동생|언니|오빠|누나|형|남편|아내|와이프|친구|남자\s*친구|여자\s*친구"


def kin(q, data):
    """「우리 손자 사는 원주 내일 춥나」의 앞말. 누가 사는 곳인지는 답을 바꾸지 않는다. 바로 뒤에 아는 지역 이름이 올 때만 뗀다."""
    q = re.sub(rf"^(?:군대|군|유학|타지|객지)\s*(?:간|가\s*있는|나간)\s*(?=(?:우리\s*)?(?:{KIN}))", "", q)
    if (m := re.match(rf"(?:(?:우리|저희|제|내)\s*)?(?:{KIN})(?:이|가|들이|께서)?\s*(?:지금\s*)?([가-힣]{{2,5}}?)(?:에서|에)?\s*(?:사시는데|사는데|계시는데|계신데|있는데|살고\s*(?:계신데|있는데))(?:요)?[,.]?\s+(?:(?:거기|그쪽|그\s*동네)(?:는|에|은)?\s*)?", q)) and data.town is not None and m[1] in data.town.at:
        return f"{m[1]} {q[m.end():]}"
    if (m := re.match(r"(?:\S+\s+){0,3}?([가-힣]{2,5}?)(?:으로|로|에|에서)?\s*(?:(?:이사|이직|발령|출장|유학|시집|장가|전학|입대|취직)\S*?\s*)?(?:가는데|가게\s*됐는데|가야\s*하는데|갈\s*건데|사는데|났는데|다니는데|왔는데)(?:요)?[,.]?\s+(?:거기|그쪽|그\s*동네)(?:는|에|에서|은|서)?\s+", q)) and data.town is not None and m[1] in data.town.at:  # 「이직해서 창원으로 가는데 거기 집값 부산보다 싸?」
        return f"{m[1]} {q[m.end():]}"
    m = re.match(rf"(?:(?:우리|저희|제|내)\s*)?(?:{KIN})(?:이|가|네|들|들이)?\s*(?:집\s*)?(?:(?:살고\s*)?(?:사는|있는|계신|계시는|다니는|근무하는|일하는))\s+(?=(\S+))", q)
    if not m or data.town is None:
        return q
    near = any(m[1][:n] in data.town.at for n in range(len(m[1]), 1, -1))
    return q[m.end():] if near else q


TIMES = r"(?:의\s*)?(?:몇\s*배|배수)(?:나|정도|쯤|가량)?(?:\s*(?:더|차이\S*|되나\S*|돼\S*|될까\S*|인가\S*|이야|야|예요|이에요|입니까|나\s*돼\S*))*"
_MANY = r"(?P<{0}>[가-힣A-Za-z]+?(?: [가-힣]+?[시군구동])?)(?:은|는|이|가|에는|에)? (?:평균 )?(?:[\d.]+%\()?(?P<{0}값>(?:\d+억(?: [\d,]+만)?|[\d,.]+만|[\d,.]+) ?(?P<{0}단위>MW|명|원|대|개|곳|건))"


def _amount(text):
    """「10억 9,000만 원」 「20,283MW」를 수로."""
    m = re.match(r"(?:(\d+)억 ?)?(?:([\d,.]+)만)?([\d,.]+)?", text)
    num = lambda s: float(s.replace(",", "").rstrip(".") or 0) if s else 0  # noqa: E731
    return num(m[1]) * 10 ** 8 + num(m[2]) * 10 ** 4 + num(m[3])


def times(q, ask):
    """「원전이 태양광보다 몇 배 많아?」. 「몇 배」를 떼고 물어, 나란히 답한 두 값으로 몇 배인지 센다. 두 값이 나란히 나오지 않으면 None."""
    if not re.search(r"몇\s*배", q) or re.search(r"전세", q):  # 매매와 전세의 차이는 money.between이 답한다
        return None
    rest = re.sub(TIMES, " ", q.rstrip("?!. "))
    rest = " ".join((rest if re.search(r"보다|비교|많|적|비싸|높|크|커|넓", rest) else re.sub(r"(?<=[가-힣])(?:의)?\s*$", "", rest) + " 비교").split())
    r = ask(rest + "?")
    if not r["됨"]:
        return None
    for s in re.split(r"(?<=다\.) ", r["답"]):
        m = re.search(_MANY.format("a") + r"\)?,? (?:그리고 )?" + _MANY.format("b"), s)
        if not m or m["a단위"] != m["b단위"] or m["a"] == m["b"]:
            continue
        (big, x), (small, y) = sorted(((m["a"], _amount(m["a값"])), (m["b"], _amount(m["b값"]))), key=lambda p: -p[1])
        if y <= 0:
            return r
        n = x / y
        ga = "이" if (ord(big[-1]) - 0xAC00) % 28 else "가"
        head = f"{big}{ga} {small}의 {f'{n:,.0f}' if n >= 10 else f'{n:.1f}'}배쯤입니다. " if n >= 1.05 else f"{big}{ga} {small}의 {n:.2f}배로 거의 같습니다. "
        old = r.get("알림", "")
        return r | {"답": (old + " " if old else "") + head + r["답"].removeprefix(old).strip(), "한줄": head.strip(), "본문": [r["한줄"], *r["본문"]]}
    return r


def answer(q, data, ask, plain, today):
    """homework로 떼어 낸 뒤 다시 묻고, 아니면 그대로. plain은 아무것도 떼지 않고 답하는 함수. 그대로 물어 답이 되면 그 답을 쓰고, 안 되거나 제 사정을 못 넣었다고 하면 떼고 다시 묻는다."""
    if (bare := homework(q)) != q or (bare := kin(q, data)) != q or (bare := place_last(q, data)) != q or (bare := today_sky(q)) != q or (bare := exam(q, today)) != q or (bare := drop_side(q)) != q:
        return ask(bare)
    if r := times(q, ask) or nth(q, ask) or outing(q, ask) or mountain(q, ask) or coast(q, ask) or nearby(q, data, ask) or seaside(q, ask) or clothes(q, today, ask) or freeze(q, ask) or usually(q, today, ask) or snowy(q, ask) or turned(q, ask) or far_month(q, today, ask) or tonight(q, data, today, ask) or cheap(q, ask) or days_with(q, data, today, ask) or commute(q, ask) or both_ends(q, ask) or record_day(q, ask) or that_day(q, today, ask):
        return r
    if (m := ASIDE.match(q)) and "시골" in m["말"] and re.search(r"[구시군동](?:은|는|이|가)?\s|동네|지역|곳|데", m["뒤"]) and (r := alone(q, data, ask)):  # 「퇴직하고 시골 내려가려는데 노인 많은 군 어디야」
        return r
    if "시골" in q and (r := ask(re.sub(r"시골\s*(?:동네|마을)?", "동네", q)))["됨"]:
        front = "시골인지를 가른 자료는 없어 모든 읍, 면, 동에서 찾았습니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}
    r, m = plain(q), ASIDE.match(q)
    if m and r["됨"] and re.search(SKY, m["뒤"]) and not re.search(SKY, m["말"]) and not re.search(r"기상청|예보", r.get("출처", "")) and (sky := alone(q, data, ask)):  # 「할머니 혼자 사시는데 제천 많이 춥나요」는 혼자 사는 집의 통계를 물은 것이 아니다
        return sky
    lost = re.findall(r"「([^」]+)」", next((s for s in re.findall(r"[^.]+\.", r.get("알림", "")) if "넣지 못했습니다" in s), ""))
    if not m or r["됨"] and not any(w in m["말"] for w in lost):
        return r if r["됨"] else heating(q, ask) or cooling(q, ask) or r
    return alone(q, data, ask) or (None if r["됨"] else heating(q, ask) or cooling(q, ask)) or r
