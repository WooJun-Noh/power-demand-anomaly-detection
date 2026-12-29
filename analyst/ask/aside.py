"""묻는 말에 딸려 온 말을 떼고 다시 묻는다: 「할머니인데 내일 추워?」의 「할머니인데」, 「속초 해변 추울까?」의 「해변」.

ask는 질문 하나를 처음부터 끝까지 답하는 함수(web.reply)다.
"""

import re

from .left import lead
from .planner import PART

SEA = r"(?<=밤)바다|바닷가|바다(?:가|는|에|에서)?(?=\s|[?.!]|$)|(?:해변|해수욕장)(?:은|는|이|가|에|에서)?"
SKY = r"추[워운울]|춥|더[워운울]|덥|따뜻|따듯|기온|온도|날씨|몇\s*도|(?<![가-힣])(?:비|눈)\s*(?:와|오|올|내)"


def seaside(q, ask):
    """「속초 해변 내일 추울까?」. 바닷가에서 잰 값은 없으므로 그 지역의 값으로 답하고 밝힌다."""
    if not re.search(SEA, q) or not re.search(SKY, q):
        return None
    r = ask(" ".join(re.sub(rf"(?:(?:봄|여름|가을|겨울)\s*)?(?:{SEA})", " ", q).split()))
    front = "바닷가만 따로 본 날씨는 없어 그 지역의 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


WEAR = (r"(?:무슨\s*옷|어떤\s*옷|옷|뭐|뭘|무엇을?|어떻게|패딩|롱패딩|코트|외투|겉옷|목도리|장갑|내복|반팔|긴팔)(?:차림|을|를|은|이)?(?:\s*(?:뭐|뭘|어떻게|얼마나|두껍게|따뜻하게|든든히|좀))*\s*(?:껴입|입|챙기|챙겨|걸치|걸쳐|필요)\S*"
        r"(?:\s*(?:돼|되|될|할|하|해|좋|가|나가)\S*)*")


def clothes(q, today, ask):
    """「내일 뭐 입지?」 「내일 패딩 입어야 돼?」. 옷은 정해 주지 않고, 고르는 데 쓸 예상 기온으로 답한다."""
    if not re.search(WEAR, q) or re.search(r"가게|매장|전기|수요(?!일)", q):
        return None
    rest = " ".join(re.sub(WEAR, " ", q.rstrip("?!. ")).split())
    rest = rest if re.search(SKY, rest) else f"{rest} {'더워' if 5 <= today.month <= 9 else '추워'}"
    r = ask((rest if re.search(WHEN + r"|\d\s*일", rest) else f"오늘 {rest}") + "?")
    front = "무엇을 입을지 고르실 수 있게 예상 기온으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


ASIDE = re.compile(r"^(?P<말>[^?!.,]{1,24}?(?:인데|는데|은데|던데|이라서?|라서|니까))(?:요)?[,.]?\s+(?P<뒤>\S.*)$")  # 묻기 전에 하는 제 사정. 「할머니인데 …」
WHO = (r"할머니|할아버지|어머니|아버지|엄마|아빠|어머님|아버님|부모님|시부모님|장모님|장인|손주|손자|손녀|아들|딸|아이|애기|애들?|아기|조카|동생|언니|오빠|누나|형|남편|아내|와이프|가족|여자|남자|친구|"
       r"군대|신병|훈련병|신혼\s*부부|노부부|부부|둘|셋|하나|키우|수험생|군인|회사원|학부모|임산부|임신부|선생님|교사|간호사|의사|농부|어부|농사|짓|배달|택배|운전|기사|사장|직원|알바|학생|초등학생|중학생|고등학생|대학생|외국인|"
       r"간|전기|전력|시설|설비|공장|건물|빌딩|안전|에너지|관리|담당|관리자|담당자|관리원|관리인|기술자|일|일하|근무|사람|살|사시|사|계시|있|가|오|오시|가시|놀러|보러|해돋이|일출|여행|출장|생신|생일|환갑|칠순|결혼식|우리|저희|저|제|나|내|저는|나는")


ASKED = r"많|적|줄|늘|동네|인구|같은|비싸|싸|싼|높|낮|오르|오른|올랐|내리|내린|내렸|미국|일본|중국|유럽|해외|외국(?!인)"  # 이런 말이 든 것은 제 사정이 아니라 물음의 한쪽이다(「사람 많이 사는데 병원 적은 동네」)


WHEN = r"새해\s*첫\s*날|신정|오늘|내일|모레|글피|크리스마스|(?:이번|다음)\s*주(?:\s*말)?|주말|(?:다음\s*주\s*)?[월화수목금토일]요일|\d{1,2}월\s*\d{1,2}일"


def alone(q, data, ask):
    """묻기 전에 한 제 사정을 떼고 다시 묻는다. 그 안의 지역 이름은 남기고(「부산 사는데 내일 비 와?」), 사람과 하는 일 말고 다른 것이 있었으면 뺐다고 밝힌다. 안 되면 None."""
    m = ASIDE.match(q)
    if not m or re.search(rf"\d|{ASKED}", re.sub(r"\d{1,2}월\s*\d{1,2}일|오늘", "", m["말"])) or data.town is None:
        return None
    when = re.search(rf"(?:{WHEN})(?:에)?(?:\s*(?:새벽|아침|저녁|밤)(?:에|까지)?(?=\s))?", m["말"]) if not re.search(WHEN, m["뒤"]) else None  # 「새해 첫날 강릉 가는데 추울까」의 새해 첫날은 남긴다
    words_ = (m["말"].replace(when[0], " ") if when else m["말"]).split()
    at = [next((w[:n] for n in range(len(w), 1, -1) if w[:n] in data.town.at and re.fullmatch(r"(?:에서|에|의|은|는|이|가|인데|으로|로)?", w[n:])), "") for w in words_]
    near = [a for a in at if a]
    other = [w for w, a in zip(words_, at) if not a and not re.fullmatch(rf"(?:{WHO}|{PART}|인데|는데|은데|던데|이라서?|라서|니까|하|시)+", w)]
    r = ask(" ".join([*([when[0]] if when else []), *(a for a in near if a not in m["뒤"]), m["뒤"]]))
    if not r["됨"]:
        return None
    front = lead([" ".join(w for w, a in zip(words_, at) if not a)]) if other else ""
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if front else r


HEATING = r"(?:도시\s*)?(?:가스|난방|보일러)\s*(?:비|요금|값)(?:가|는|은|도|이|를|을)?"


def heating(q, ask):
    """「가스비 많이 나오겠네 이번 주 계속 추워?」. 난방비 자료는 없으므로 추위만 답하고 밝힌다."""
    if not re.search(HEATING, q) or re.search(r"전기|전력|수요(?!일)|발전", q):
        return None
    rest = " ".join(re.sub(rf"{HEATING}(?:\s*(?:또|많이|더|얼마나|엄청|덜|적게|좀))*(?:\s*(?:나[오올왔]|걱정|들|올[라랐]|무섭|아끼|줄)\S*)?(?:\s*(?:것|거|수)\s*\S+)?", " ", q).split())
    if re.search(SKY, rest) and (r := ask(rest))["됨"]:
        front = "가스비나 난방비는 자료에 없어 날씨로만 답합니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}
    return {"됨": False, "답": "가스비나 난방비는 자료에 없습니다. 앞으로 얼마나 추울지는 답할 수 있습니다.", "예시": ["이번 주 추워?", "이번 겨울 작년보다 추워?"]}


FREEZE = r"(?:(?:수도|수돗물|수도관|수도\s*계량기|계량기|배관|보일러|물|길|도로|강|호수)(?:이|가|은|는|도)?\s*)?(?:꽁꽁\s*)?(?:얼(?:까|겠|어|지|려|음|\s*(?:것|거|수))|동파|서리)\S*(?:\s*(?:내[리릴려린]|생[기길]|맺|끼|앉|될|되|돼|걱정|위험|조심|붙|있|없|같)\S*)*"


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


KIN = r"할머니|할아버지|어머니|아버지|엄마|아빠|어머님|아버님|(?:시|친정\s*)?부모님|장모님|장인|손주|손자|손녀|아들|딸|조카|동생|언니|오빠|누나|형|남편|아내|와이프|친구|남자\s*친구|여자\s*친구"


def kin(q, data):
    """「우리 손자 사는 원주 내일 춥나」의 앞말. 누가 사는 곳인지는 답을 바꾸지 않는다. 바로 뒤에 아는 지역 이름이 올 때만 뗀다."""
    m = re.match(rf"(?:(?:우리|저희|제|내)\s*)?(?:{KIN})(?:이|가|네|들|들이)?\s*(?:집\s*)?(?:(?:살고\s*)?(?:사는|있는|계신|계시는|다니는|근무하는|일하는))\s+(?=(\S+))", q)
    if not m or data.town is None:
        return q
    near = any(m[1][:n] in data.town.at for n in range(len(m[1]), 1, -1))
    return q[m.end():] if near else q


def answer(q, data, ask, plain, today):
    """homework로 떼어 낸 뒤 다시 묻고, 아니면 그대로. plain은 아무것도 떼지 않고 답하는 함수. 그대로 물어 답이 되면 그 답을 쓰고, 안 되거나 제 사정을 못 넣었다고 하면 떼고 다시 묻는다."""
    if (bare := homework(q)) != q or (bare := kin(q, data)) != q:
        return ask(bare)
    if r := seaside(q, ask) or clothes(q, today, ask) or freeze(q, ask) or usually(q, today, ask):
        return r
    if "시골" in q and (r := ask(re.sub(r"시골\s*(?:동네|마을)?", "동네", q)))["됨"]:
        front = "시골인지를 가른 자료는 없어 모든 읍, 면, 동에서 찾았습니다. "
        return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}
    r, m = plain(q), ASIDE.match(q)
    lost = re.findall(r"「([^」]+)」", next((s for s in re.findall(r"[^.]+\.", r.get("알림", "")) if "넣지 못했습니다" in s), ""))
    if not m or r["됨"] and not any(w in m["말"] for w in lost):
        return r if r["됨"] else heating(q, ask) or r
    return alone(q, data, ask) or (None if r["됨"] else heating(q, ask)) or r
