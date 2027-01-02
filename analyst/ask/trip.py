"""「강릉 가볼 만한 곳」 「여수 관광지 추천해줘」 「전주 여행 가면 어디 가?」 「동해에 해수욕장 어디 있어?」 「오동도 어디 있어?」에 답한다.

값은 facts/visit.py가 이레에 한 번 받는 전국 표준데이터(ask/culture.json의 「관광지」 「박물관」 「휴양림」, ask/visit.json의 「축제」)에서만 가져온다.
관광지는 지자체가 적어 올린 것이라 고르지 않다(곡성군은 쉰 곳이 넘고 전주시는 하나도 없다). 그래서 어느 도시에 관광지가 많은지는 말하지 않고, 없는 곳은 박물관과 가까운 관광지로 답한다.
인기와 평판은 자료에 없어 순위를 매기지 않는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import timedelta

from .facts import dongs, km as gap
from .money import _bar, _no, _table
from .visit import CULTURE, PERIOD, SAY, SHEET, SPOTS, WAIT, held, inside, josa, short, spot
from .woods import km

CREDIT = "전국관광지정보표준데이터, 전국박물관미술관정보표준데이터, 전국문화축제표준데이터(지방자치단체)"
ASKS = ["강릉 가볼 만한 곳 알려줘", "여수 관광지 추천해줘", "부산 해수욕장 어디 있어?", "이번 주말 축제 어디서 해?"]
PLACE = r"(?:곳|데|장소|지역)"
GO = (rf"관광\s*(?:지|명소|단지)(?!\s*(?:수입|개발))|(?<![가-힣])명소|여행지|볼\s*거리|즐길\s*거리|놀\s*거리|구경\s*거리|핫\s*플(?:레이스)?|(?:가\s*[볼보]|갈|놀러\s*갈|구경할|들를|볼|놀)\s*(?:만\s*한|만\s*하|\s*)\s*{PLACE}|(?:가\s*볼|갈)\s*만\s*한\s*데|"
      rf"(?:여행|놀러|관광|나들이|구경|데이트)(?:을|를|하러|하기|지로|코스)?\s*(?:[가-힣]*\s+){{0,2}}?(?:어디|{PLACE})|어디\s*(?:로\s*)?(?:(?:놀러|여행|구경|나들이)\S*\s*)(?:가|갈)|(?:여행|나들이|데이트|관광)\s*(?:코스|추천)")
KIND = {r"해수욕장|해변": ("해수욕장", r"(?:해수욕장|해변)(?!로)"), r"바닷가|바다": ("바닷가에 있는 곳", r"해수욕장|해변|해안(?!군)|해양공원|포구$|백사장"), r"(?<![가-힣])(?:절|사찰|템플)(?=\s|이|은|에|$)": ("절", r"사찰|조계종|천태종|태고종|(?<![가-힣])[가-힣]{2}사$"), r"온천(?!\s*(?:동|\d))": ("온천", r"온천"), r"케이블카|곤돌라": ("케이블카", r"케이블카|곤돌라"),
        r"폭포": ("폭포", r"폭포"), r"계곡": ("계곡", r"계곡"), r"전망대": ("전망대", r"전망대|타워"), r"출렁\s*다리|구름\s*다리": ("출렁다리나 구름다리", r"출렁\s*다리|구름\s*다리"), r"동굴": ("동굴", r"동굴"), r"수목원|식물원": ("수목원이나 식물원", r"수목원|식물원"), r"레일\s*바이크": ("레일바이크", r"레일\s*바이크|철로자전거")}
NOT = (r"이사|창업|장사|학원|집값|아파트|전세|월세|매매|분양|청약|원룸|빌라|부동산|땅값|전기|전력|발전|날씨만|미세|붐[비볐빈벼빌]|혼잡|한산|주차\s*(?:장|자리)?\s*(?:자리|빈|남)|빈\s*자리|인구|예산|취업|일자리|카페|식당|맛집|병원|약국|편의점|도서관|박물관|미술관|휴양림|캠핑|야영|축제|페스티벌|행사|장날|시장|해돋이|해맞이|일출|일몰|해넘이|"
       r"관광객|몇\s*명|비용|경비|숙소|호텔|펜션|항공|비행기|환율|해외|일본|중국|미국|유럽|동남아|괌|베트남|태국|주가|주식|살기|사람\s*많|비싼|싼\s|얼마|수온|파도|물때")
SKYWARD = r"날씨|기온|몇\s*도|추[워운울]|춥|더[워운울]|덥|따뜻|(?<![가-힣])[비눈](?:가|이|도)?\s*[와오올]|우산|바람|맑"
WHO = r"부모님|어르신|할머니|할아버지|아이|애들?|아기|애기|가족|연인|커플|여자\s*친구|남자\s*친구|여친|남친|친구|혼자|강아지|반려견|외국인"
CHECK = "여는 날과 요금은 자료에 없으니 가기 전에 확인해 보세요. "
WIDE = r"근교|가까운|멀지|않은|보러|산책로?|경치|풍경|예쁜|이쁜|멋진|좋은|괜찮은|유명한|대표|필수|꼭|하루|당일|당일치기|1박|2박|3박|\d+일|코스|계획|드라이브|바람|쐬\S*|모시\S*|모시고|데려\S*|사진|찍\S*|겨울|여름|실내|실외|시내|안에|안|들|랑|이랑|하고|부부|신혼|명소|관광|여행|나들이|데이트|놀러|구경|여행지|놀|볼|만|한|게|거|것|정보|소개|위주|중|중에|가\S*|갈\S*|붙어|닿아|접해|만한\S*|만하\S*|한데|둘러\S*|들르\S*|들를|다녀\S*|오\S*|와|왔\S*|처음|혹은|그리고|이랑|및|좋\S*|괜찮\S*|주말|연휴|휴가|방학|새해|신년|친구\S*|연인\S*|커플\S*|할머니\S*|할아버지\S*|어르신\S*|가족\S*|혼자\S*|애들\S*|아기\S*|애기\S*|강아지\S*|외국인\S*|여자|남자|여친\S*|남친\S*|반려견\S*|보통|다들|사람들\S*|궁금\S*|있을까\S*|없을까\S*|서|엔|에|은|는|이|가|을|를|의|도|로|으로|에서|에는|요|좀|날씨\S*|랑"
FINE = r"해수욕장|케이블카|타워|폭포|공원|정원|전망대|수목원|궁|읍성|산성|호수|동굴|마을|스카이|레일|온천|오동도|성곽|관광지|관광단지"


NAMED = {"온천", "동굴", "폭포", "계곡"}  # 소개에 나오는 말은 둘레의 다른 곳일 때가 많아 이름만 보는 갈래
INLAND = r"산관광지$|다리$|케이블카$|포대지?$|폭포$|사$|섬$|공원$"  # 소개에 해수욕장이 나와도 해수욕장이 아닌 곳. 「만리포관광지」는 해수욕장이다
ALIAS = {r"(?:남산|서울|[엔N]\s*서울)\s*타워|남산\s*서울\s*타워": "남산N서울타워"}


# 바다에 닿은 시군구. 화면 지도(site/map.json)의 경계 바깥이 물인 곳을 셈해 북쪽 경계를 빼고 적었다. 관광지 자료에 바닷가가 없다고 바다가 없는 곳은 아니다(화성 · 포항)
SEA = {f"{a} {b.replace('_', ' ')}" for a, all_ in {
    "부산": "중구 서구 동구 영도구 남구 해운대구 사하구 강서구 수영구 기장군", "인천": "제물포구 영종구 연수구 남동구 서해구 강화군 옹진군", "울산": "남구 동구 북구 울주군",
    "경기": "평택시 시흥시 김포시 안산시_단원구 화성시_만세구", "강원": "강릉시 동해시 속초시 삼척시 고성군 양양군", "충남": "보령시 아산시 서산시 당진시 서천군 홍성군 태안군", "전북": "군산시 김제시 고창군 부안군",
    "전남광주": "목포시 여수시 순천시 광양시 고흥군 보성군 장흥군 강진군 해남군 영암군 무안군 함평군 영광군 완도군 진도군 신안군", "경북": "포항시_남구 포항시_북구 경주시 영덕군 울진군 울릉군",
    "경남": "창원시_성산구 창원시_마산합포구 창원시_마산회원구 창원시_진해구 통영시 사천시 거제시 고성군 남해군 하동군", "제주": "제주시 서귀포시"}.items() for b in all_.split()}
UNSURE = {"경기 파주시", "경기 안산시 상록구", "경기 화성시 효행구", "인천 검단구", "인천 미추홀구", "울산 중구", "경남 창원시 의창구"}  # 강어귀나 막은 호수에 닿아 갈리는 곳은 말하지 않는다


def by_sea(names):
    """그 곳이 바다에 닿아 있나. 갈리는 곳뿐이면 None."""
    return True if names & SEA else None if names & UNSURE or not names else False


COASTS = {"동해안": ("강원", "경북", "울산"), "서해안": ("인천", "경기", "충남", "전북"), "남해안": ("경남", "부산", "전남")}
BEACH = r"(?:[동서남]해안(?:\s*가)?|바닷가|해안가|해변가?|바다)(?:\s*(?:근처|근방|옆|앞|가까운|가까이|가깝고|보이는|보이고|있는|낀|끼고|쪽|마을|에|의|랑|와|도|가|를|로)){0,3}"



def shores(q):
    """「바닷가 도시 어디 있어」 「강원도에서 바다 있는 곳」. 바다에 닿은 시군구의 이름을 든다."""
    from .money import SIDO
    m = re.search(rf"{BEACH}\s*(?:도시|지역|시군구|시·군·구|지방)(?:이|는|은|가)?\s*(?:어디\S*|뭐\S*|몇\s*(?:곳|개)\S*|알려\S*|목록|전부|다)?\s*(?:있\S*|야|줘)?\s*[?.!]*$", q)
    if not m:
        return None
    said = ["전남광주" if k in ("광주", "전남") else k for k, p in SIDO.items() if re.search(p, q[:m.start()])]
    if q[:m.start()].strip() and not (said and re.fullmatch(r"\S+\s*", q[:m.start()])) and not re.fullmatch(r"(?:우리\s*나라|전국)\S*\s*", q[:m.start()]):
        return None  # 「인구 많은 바닷가 도시」
    of = {}
    for name in sorted(SEA):
        side, _, gu = name.partition(" ")
        of.setdefault(side, []).append(gu)
    if said and said[0] not in of:
        return _no(f"{said[0]}에는 바다에 닿은 시·군·구가 없습니다.")
    show = {k: of[k] for k in said} if said else dict(sorted(of.items(), key=lambda x: -len(x[1])))
    n = sum(map(len, show.values()))
    text = (f"{said[0]}에서 바다에 닿은 시·군·구는 {n}곳입니다. {', '.join(show[said[0]])}입니다. " if said else f"바다에 닿은 시·군·구는 전국에 {n}곳입니다. " + ", ".join(f"{k} {len(v)}곳" for k, v in show.items()) + "입니다. 이름은 표에 있습니다. ")
    return {"됨": True, "답": text + "지도의 경계가 바다에 닿아 있는지로 셌고, 강어귀나 막은 호수에만 닿아 갈리는 곳은 뺐습니다.", "읽은 뜻": "바다에 닿은 시·군·구", "메모": ["출처: 통계청 통계지리정보서비스의 시군구 경계로 계산한 값"],
            "줄": _table(["시도", "바다에 닿은 시·군·구"], [(k, ", ".join(v)) for k, v in show.items()]), "그래프": [], "예시": ["바닷가 집값 싼 도시 어디야?", "부산 해수욕장 어디 있어?", "강릉 가볼 만한 곳 알려줘"]}


def homes(q, nation):
    """「바닷가 집값 싼 도시」 「바다 보이는 아파트 얼마야 부산」. 바다에 닿은 시군구만 골라 아파트값으로 줄 세운다. 바다와의 거리나 전망은 자료에 없다."""
    from .money import DEAL, SIDO, WIDE, eok, rank, sidos_in, so_far
    if not nation or not re.search(BEACH, q) or not re.search(r"집|아파트|전세|매매", q) or re.search(r"날씨|기온|바람|추[워운울]|월세|원룸|펜션|숙소|맛집|카페|축제|펜션|횟집|거래|청약|분양|대출|빌라|오피스텔|사람|인구|때문|이유|까닭|(?<![가-힣])왜|송도|\d\s*(?:억|천|만)", q):
        return None
    bare = re.sub(BEACH, " ", q)
    said = sidos_in(q)
    coast = next((k for k in COASTS if k in q), None) if not said else None
    said = said or [k for k in COASTS.get(coast, ()) if k in nation]
    have = [nation[k] for k in (said or SIDO) if k in nation]
    full = {re.sub(r"시(?= )", "", k): k for k in SEA}  # 집값 표의 「포항 남구」와 바다 표의 「포항시 남구」
    rows = [g | {"구": g["구"] if len(said) == 1 else f"{x['지역']} {g['구']}", "크기": 84} for x in have for g in x["구"] if re.sub(r"시(?= )", "", f"{'전남광주' if x['지역'] in ('광주', '전남') else x['지역']} {g['구']}") in full and g.get(DEAL)]
    here = {g["구"].split()[-1] for x in nation.values() for g in x["구"]} | {g["구"].split()[0] for x in nation.values() for g in x["구"] if " " in g["구"]}
    if len(rows) < 2 or any(re.search(rf"(?<![가-힣]){n if len(n) < 3 else n[:-1]}(?![가-힣]*도시)", bare) for n in here if n not in ("중구", "남구", "북구", "동구", "서구")):
        return None  # 「속초 바닷가 아파트 얼마」는 한 곳의 값을 물은 말이다
    where = (f"{coast}({'·'.join(said)})" if coast else "·".join(said) if said else "전국") + "의 바다에 닿은 시·군·구"
    ask = bare if re.search(r"싼|싸|저렴|낮은|비싼|비싸|높은|오른|올랐|내린|내렸|떨어", bare) else bare + " 싼"
    a = rank({"지역": where, "구": [dict.fromkeys(("3달(%)", "1년(%)", "3년(%)", "5년(%)", "10년(%)", "전세 1년(%)", "㎡당(만원)", "전세가율(%)")) | {"1년 거래": 0} | g for g in rows]}, ask, rows, where, "구")
    if not a["됨"]:
        return None
    gone = [k for k in SIDO if k not in nation] if not said else []
    text = a["답"].replace(f"{where}에서 ", f"{where} {len(rows)}곳 가운데 ", 1)
    text = re.sub(r"(가장 \S+(?: \S+)?) (?:구는|시·군·구는)", r"\1 곳은", text)
    if "얼마" in q:
        mid = sorted(g[DEAL] for g in rows)[len(rows) // 2]
        text = f"{where} {len(rows)}곳에서 84㎡ 안팎 아파트값은 {eok(min(g[DEAL] for g in rows))}에서 {eok(max(g[DEAL] for g in rows))}까지이고, 한가운데는 {eok(mid)}입니다. " + text.replace(f"{where} {len(rows)}곳 가운데 84㎡ 안팎 아파트의 중간값이 ", "", 1)
    front = so_far([x["지역"] for x in have], gone) if gone and len(have) > WIDE else ""
    return a | {"답": front + text + (" 최근 1년 동안 팔린 값의 중간값입니다." if "중간값이" in a["답"] else "") + " 집에서 바다까지의 거리와 바다가 보이는지는 자료에 없어, 그 시·군·구가 바다에 닿아 있는지로만 골랐습니다."}


def core(name):
    """「임진각관광지」 → 「임진각」, 「춘천호반(하중도)」 → 「춘천호반하중도」."""
    return re.sub(r"[^가-힣A-Za-z\d]", "", re.sub(r"(?:국민)?(?:관광지|관광단지|관광특구)$", "", name))


def out(text, read, day, lines=(), charts=(), asks=ASKS):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}", f"{day}에 받은 자료입니다."], "줄": list(lines), "그래프": list(charts), "예시": asks}


def one(q, rows, data, day):
    """이름으로 물은 한 곳. 「오동도 어디 있어?」 「향일암은 어떤 곳이야?」. 이름 말고 모르는 말이 있으면 답하지 않는다."""
    if not re.search(r"어디|어떤|뭐|무슨|소개|전화|연락처|위치|주소|알려", q):
        return None
    for pat, to in ALIAS.items():
        q = re.sub(pat, to, q)
    said = re.sub(r"[^가-힣A-Za-z\d]", "", q)
    hit = [r for r in rows if len(core(r[0])) > 2 and core(r[0]) in said]
    if not hit:
        return None
    name = max((core(r[0]) for r in hit), key=len)
    hit = [r for r in hit if core(r[0]) == name]
    rest = re.sub(r"\s*".join(map(re.escape, name)), " ", q)
    if name in data.town.at or re.search(r"[가-힣A-Za-z]", re.sub(rf"(?<![가-힣])(?:{SAY}|{WIDE}|어떤|관광지|관광단지|전화\S*|번호\S*|연락처\S*|위치\S*|주소\S*|소개\S*|뭐\s*하는|야|이야|인가\S*)+(?![가-힣])", " ", data.town.find(rest)[1])):
        return None
    where = spot(rest, data)
    if where and len(hit) > 1:
        hit = [r for r in hit if held(r[1], inside(data.town, where), where[1])] or hit
    r = hit[0]
    text = f"{josa(r[0], '은', '는')} {r[1]}에 있습니다. " + (f"{r[1].split()[-1]}{'가' if r[1][-1] in '시구' else '이'} 올린 소개는 「{r[3].rstrip('.')}」입니다. " if r[3] else "") + (f"전화는 {r[4]}입니다. " if r[4] else "")
    if len(hit) > 1:
        text += f"같은 이름이 {', '.join(x[1] for x in hit[1:3])}에도 있습니다. "
    return out(text + CHECK, r[0], day, asks=[f"{r[1].split()[1] if ' ' in r[1] else r[1]} 가볼 만한 곳", *ASKS[:2]])


ONLY = r"(?:[가-힣]{2,8}\s+){0,2}[가-힣A-Za-z\d&]{2,}(?:\s[가-힣]{2,})?(?:은|는|이|가)?\s*(?:어디\s*(?:에\s*)?(?:있\S*|야|예요|에요|인가\S*|쯤\S*)|(?:어떤|뭐\s*하는|무슨)\s*(?:곳|데)\S*|(?:전화\s*(?:번호)?|연락처|위치|주소)(?:\s*(?:좀|알려\S*|뭐\S*|몇\s*번\S*))*)\s*[?.!]*"


def named(q, data, today):
    """관광지라는 말 없이 이름만 물은 것. 자료가 크므로 「…은 어디 있어?」 꼴이고 다른 규칙이 답하지 않은 질문에서만 받는다."""
    if not re.fullmatch(ONLY, q.strip()) or re.search(NOT, q) or re.search(r"제일|가장|가까|회사|주유소|충전|지하철|전철|버스|정류장|공원\s*어디|학교|동네|날씨|역\s*(?:은|이)?\s*어디", q) or data.town is None or data.live is None:
        return None
    sheet = data.live.get(CULTURE)
    return one(q, sheet["관광지"], data, sheet["날"]) if sheet and sheet.get("관광지") else None


def turns(rows):
    """시군구를 돌아가며 한 곳씩. 많이 올린 군이 앞자리를 다 차지하지 않게 한다."""
    by = {}
    for r in rows:
        by.setdefault(r[1], []).append(r)
    groups = sorted(by.values(), key=lambda g: (-min(len(g), 5), g[0][1]))
    return [g[n] for n in range(max(map(len, groups), default=0)) for g in groups if n < len(g)]


def reply(q, data, today):
    kind = next(((name, has, pat) for pat, (name, has) in KIND.items() if re.search(pat, q)), None)
    if re.search(NOT, q) or data.town is None or data.live is None:
        return None
    if re.search(SKYWARD, q) and re.search(r"날씨(?:가|는)?\s*(?:좋|괜찮|맑)|좋은\s*날(?!씨)|(?:놀러|여행|나들이)\S*\s*(?:가기\s*)?좋은\s*날씨|(?:가도|나가도)\s*(?:돼|될|괜찮)", q):  # 날씨를 묻는 말
        return None
    go = re.search(GO, q) or kind and re.search(r"어디|추천|알려|있어|있나|있을까|몇\s*(?:곳|군데|개)|가까운|유명한|갈\s*만|보러|좋[은아]" + rf"|(?:{kind[2]})\s*[?.!]*$", q) and not re.search(SKYWARD, q)
    if not go:
        return None
    sheet = data.live.get(CULTURE)
    if not sheet or not sheet.get("관광지"):
        return _no("관광지 " + WAIT) | {"예시": ASKS[3:]}
    all_, day = sheet["관광지"], sheet["날"]
    if got := one(q, all_, data, day):
        return got
    if re.search(r"많", q) and not kind and not re.search(r"볼\s*거리|즐길\s*거리|놀\s*거리", q) and not spot(q, data):
        return _no("관광지가 어디에 많은지는 비교하지 못합니다. 지자체마다 올린 방식이 달라, 작은 곳까지 다 올린 군도 있고 하나도 올리지 않은 시도 있습니다. 지역 이름을 적어 주시면 그곳의 관광지를 알려 드립니다. ") | {"예시": ASKS}
    place = re.sub(kind[2], " ", q) if kind else q
    where = spot(place, data)
    if where is None:
        return _no("같은 이름의 구나 군이 여러 곳에 있습니다. 도시나 도 이름을 함께 적어 주세요.") | {"예시": ASKS}
    noun = kind[0] if kind else "관광지"
    by_name = lambda r: bool(kind and re.search(kind[1], r[0]))  # noqa: E731
    told = lambda r: kind[0] not in NAMED and re.search(kind[1], r[3]) and not (kind[0] in ("해수욕장", "바닷가에 있는 곳") and re.search(INLAND if kind[0] == "해수욕장" else "산관광지$", r[0]))  # noqa: E731
    rows = [r for r in all_ if not kind or by_name(r) or told(r)]
    left = re.sub(rf"{GO}|{PERIOD}|{SKYWARD}\S*|{WHO}" + (f"|{kind[2]}" if kind else ""), " ", data.town.find(re.sub(PERIOD, " ", place))[1] if where else q)
    odd = [w for w in re.findall(r"[가-힣A-Za-z]{2,}", left) if not re.fullmatch(rf"(?:{SAY}|{WIDE})+", w) and not (where and "구·" in where[0] and re.match(r"인천|[중동서]구", w))]  # 나뉜 구(인천 서구)는 옛 이름이 남는다
    if len(odd) > 2 or odd and not where:  # 「파리 가볼 만한 곳」처럼 모르는 곳을 물은 것
        return None
    front = f"「{', '.join(odd)}」{'은' if (ord(odd[-1][-1]) - 0xAC00) % 28 else '는'} 답에 넣지 못했습니다. " if odd else ""
    who = re.search(WHO, q)
    if not where:
        n = {}
        for r in rows:
            n[r[1].split()[0]] = n.get(r[1].split()[0], 0) + 1
        if kind and rows:
            some = turns(sorted(rows, key=lambda r: not by_name(r)))
            text = f"{front}지자체가 올린 전국의 관광지 가운데 {josa(noun, '은', '는')} {len(rows)}곳입니다. {', '.join(f'{r[0]}({r[1]})' for r in some[:5])}{' 등' if len(rows) > 5 else ''}입니다. 도시 이름을 넣어 물어보시면 그곳의 것을 알려 드립니다. "
            return out(text + "빠진 곳이 있을 수 있습니다. ", f"전국의 {noun}", day, sheet_(some), [_bar(f"시도마다 올린 {noun}", "곳", sorted(n.items(), key=lambda x: -x[1]))] if len(n) > 2 else [])
        fair = weekend(data, today, None)
        text = "어느 지역으로 가시는지 함께 적어 주세요. 「강릉 가볼 만한 곳」처럼 물어보시면 그곳의 관광지와 박물관, 축제를 알려 드립니다. " + (f"이번 주말에는 {', '.join(f'{r[0]}({r[3]})' for r in fair[:3])}{' 같은' if len(fair) > 1 else ''} 축제가 열립니다. " if fair else "")
        return _no(text) | {"예시": ASKS}
    label, in_ = where[0], inside(data.town, where)
    near = label.split(" ", 1)[-1]
    mine = sorted((r for r in rows if held(r[1], in_, where[1])), key=lambda r: (not by_name(r), not re.search(FINE, r[0]), not r[3]))
    mine = turns(mine) if len({r[1] for r in mine}) > 1 else mine
    spots = data.live.get(SPOTS)
    at = dongs(data.town, where[2], spots["동"]["곳"]) if spots and where[1] != "시도" else []
    far = {}
    if len(at):
        c = (float(at["경도"].astype(float).median()), float(at["위도"].astype(float).median()))
        far = {id(r): float(gap(c, (r[5], r[6]))) for r in rows if r[5]}
    small = where[1] == "동"
    if small:  # 동을 물으면 그 구 전체가 아니라 가까운 곳부터
        mine = sorted((r for r in rows if far.get(id(r), 99) <= 5), key=lambda r: far[id(r)])
    if (re.search(r"근교|멀지\s*않은", q) or not kind and re.search(r"(?:에서|랑)\s*(?:제일\s*|가장\s*)?가까운", q)) and not small:  # 「서울 근교」는 그 안이 아니라 둘레를 물은 것
        at = at if len(at) else dongs(data.town, where[2], spots["동"]["곳"]) if spots else []
        if len(at):
            c = (float(at["경도"].astype(float).median()), float(at["위도"].astype(float).median()))
            ring = sorted(((d, r) for r in rows if r[5] and not held(r[1], in_, where[1]) and (d := float(gap(c, (r[5], r[6])))) <= 80), key=lambda x: x[0])[:12]
            if not ring:
                return out(f"{front}{near}에서 80km 안에는 지자체가 올린 {josa(noun, '이', '가')} 없습니다. ", f"{label}에서 가까운 {noun}", day, asks=ASKS[:3])
            text = f"{front}{label} 밖에서 가까운 {josa(noun, '은', '는')} {', '.join(f'{r[0]}({r[1]}, {km(d)})' for d, r in ring[:5])}입니다. "
            return out(text + f"거리는 {near} 한가운데에서 곧게 잰 것이라 찻길은 더 깁니다. 지자체가 관광지로 올린 곳만 셌습니다. " + CHECK, f"{label}에서 가까운 {noun}", day, sheet_([r for _, r in ring]), asks=ASKS[:3])
    names = {core(r[0]) for r in mine}
    halls = [] if kind else [r for r in sheet.get("박물관", []) if core(r[0]) not in names and (gap(c, (r[9], r[10])) <= 5 if small and len(at) and r[9] else not small and held(r[1], in_, where[1]))]
    halls.sort(key=lambda r: ({"국립": 0, "공립": 1, "사립": 2}.get(r[2], 3), r[0]))
    woods = [] if kind or small else [r for r in sheet.get("휴양림", []) if core(r[0]) not in names and held(r[1], in_, where[1])]
    fair = [] if kind else weekend(data, today, in_, where[1], 30)
    where_, in__ = (f"{near}에서 5km 안",) * 2 if small else (label, f"{label}에서")
    listed = lambda rs, n: f"{', '.join(r[0] for r in rs[:n])}{' 등' if len(rs) > n else ''}"  # noqa: E731
    text = front
    if mine:
        text += f"{in__}{'에' if small else ''} 지자체가 관광지로 올린 곳{f' 가운데 {josa(noun, "은", "는")}' if kind else '은'} {listed(mine, 4 if len(mine) < 5 else 3)}{f' {len(mine)}곳' if len(mine) > 1 else ' 하나'}입니다. "
    elif halls:
        text += (f"{where_}에는 박물관과 미술관이 {len(halls)}곳 있습니다. {listed(halls, 4)}입니다. " if len(halls) > 1 else f"{where_}에서 가 볼 곳으로 자료에 있는 것은 {halls[0][0]} 하나입니다. ") + f"지자체가 관광지로 올린 곳은 자료에 없습니다. "
    else:
        text += f"{in__}{'에' if small else ''} 지자체가 관광지로 올린 곳{f' 가운데 {josa(noun, "은", "는")}' if kind else '은'} 자료에 없습니다. "
    if kind and not mine:
        text += "지자체가 올리지 않은 곳은 빠져 있습니다. "
    if mine and halls:
        text += f"박물관과 미술관은 {listed(halls, 3)}{f' {len(halls)}곳' if len(halls) > 1 else ' 하나'}입니다. "
    text += f"자연휴양림으로는 {listed(woods, 2)}{'이' if len(woods) > 2 or (ord(woods[min(len(woods), 2) - 1][0][-1]) - 0xAC00) % 28 else '가'} 있습니다. " if woods else ""
    text += f"앞으로 한 달 안에 볼 수 있는 축제는 {', '.join(f'{r[0]}({short(r[1], r[2])})' for r in fair[:2])}{' 등' if len(fair) > 2 else ''}입니다. " if fair else ""
    sea = by_sea(in_) if kind and kind[0] == "바닷가에 있는 곳" and not small else None
    spot_ = re.search(r"어디|추천|알려|(?<![가-힣])(?:곳|데)(?![가-힣])", q)
    if sea is not None and (not mine or not spot_):  # 「화성에 바다 있어?」는 관광지가 아니라 바다가 있는지를 물은 것
        yes = "" if spot_ else "네, " if sea else "아니요, "
        head = f"{yes}{josa(label if re.fullmatch('[가-힣·]+구', near) else near, '은', '는')} 바다에 닿아 있{'습니다' if sea else '지 않습니다'}. "
        text = front + head + (text[len(front):] if mine else "다만 지자체가 관광지로 올린 바닷가는 자료에 없어 어디로 가면 좋은지는 알려 드리지 못합니다. " if sea else "")
    round_ = sorted((r for r in rows if id(r) in far and r not in mine and far[id(r)] <= 60), key=lambda r: far[id(r)])[:4] if len(mine) < 3 and far else []
    text += f"{near}에서 가까운 {josa(noun if kind else '다른 관광지' if mine else '관광지', '은', '는')} {', '.join(f'{r[0]}({r[1]}, {km(far[id(r)])})' for r in round_[:3])}입니다. " if round_ else ""
    text += (f"{who[0]}와 가기 좋은지는 자료에 없습니다. " if who[0][-1] in "이애기구" else f"{who[0]}과 가기 좋은지는 자료에 없습니다. " if who[0] not in ("혼자",) else "") if who else ""
    if len(mine) > 1:
        text += f"{'올리지 않은 곳은 빠져 있고, 적은' if kind else '인기나 평판은 자료에 없어 적은'} 차례는 추천 순위가 아닙니다. "
    lines = sheet_([*mine[:25], *round_], halls[:10], woods[:5])
    asks = [f"{near} {'이번 주말' if not re.search(r'내일|오늘', q) else re.search(r'내일|오늘', q)[0]} 날씨", *(x for x in ASKS if near not in x)][:3]
    return out(text + (CHECK if mine or halls or round_ or sea is None else ""), f"{label}의 {noun}", day, lines, asks=asks)


def sheet_(sights, halls=(), woods=()):
    """표. 박물관은 어른 요금을, 휴양림은 갖춘 것을 소개 자리에 적는다."""
    safe = lambda s: s.replace("|", ",") or "-"  # noqa: E731
    fee = lambda r: "" if r[7] is None else f", 어른 {r[7]:,}원" if r[7] else ", 무료"  # noqa: E731
    rows = [*((safe(r[0]), r[1], safe(r[3])) for r in sights[:40]), *((safe(r[0]), r[1], f"{r[2]} 박물관{fee(r)}" if "미술관" not in r[0] else f"{r[2]} 미술관{fee(r)}") for r in halls), *((safe(r[0]), r[1], safe(r[5])) for r in woods)]
    return _table(["이름", "어디", "어떤 곳"], rows) if len({r[1] for r in rows}) > 1 else _table(["이름", "어떤 곳"], [(r[0], r[2]) for r in rows])


def weekend(data, today, in_, level="시도", days=None):
    """이번 주말이나 앞으로 days일 안에 열리는 축제."""
    sheet = data.live.get(SHEET)
    if not sheet or "축제" not in sheet:
        return []
    a = today if days else today + timedelta(days=max(5 - today.weekday(), 0))
    b = today + timedelta(days=days or 6 - today.weekday())
    return sorted((r for r in sheet["축제"] if r[1] <= str(b) and r[2] >= str(a) and (in_ is None or held(r[3], in_, level))), key=lambda r: (r[2], r[1]))
