"""「빈집 많은 곳 어디야」 「부평구 어린이집 몇 개야」 「안산 외국인 몇 명」에 구와 시, 군의 값으로 답한다. 어린이집 · 의사 · 병상 · 자동차 · 외국인 · 빈집 · 오래된 집 · 한 반 학생 수 · 혼자 사는 집 · 65세 이상 · 문화시설 · 경로당 · 혼인 · 이혼 · 사망 · 교통사고 · 음주운전 사고 · 화재 · 사업체 · 유치원 · 생활쓰레기.

숫자는 facts/stats.py가 KOSIS의 「e-지방지표」 시군구 표에서 받아 낸 ask/town_stats.json에서만 가져온다. 물을 때 받는다(live.Missing). 한 해에 한 번 새 값이 나온다.
인천의 중구와 동구, 서구는 2026년 7월에 나뉘었지만 그 전의 값은 옛 구의 것이다(births_town.spots). 학원은 상가 자료로 동까지 답하므로(town.py) 여기 두지 않는다.
시도와 전국의 의사 · 외국인 · 1인 가구 · 고령인구, 전국의 자동차와 교통사고, 화재는 figures.py가 답한다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from . import around
from .births import AHEAD_SAY, SIDES, TOP, WAIT, i, move
from .births_town import OLD, UNIT, WHO, spots
from .facts import asked
from .money import _bar, _ga, _no, _table
from .town import eun

SHEET = "ask/town_stats.json"
CREDIT = "국가데이터처 e-지방지표의 시군구 통계(KOSIS)"
VITAL = "국가데이터처 인구동향조사(KOSIS)"  # 혼인 · 이혼 · 사망
ASKS = ["빈집이 가장 많은 시군구는?", "부평구 어린이집 몇 개야?", "외국인이 가장 많이 사는 구는?"]
CAR = r"(?:값|가격|세(?:금|$|\s)|보험|사고|수출|판매|수리|정비|회사|주식|주가|공장|산업|부품|극장|검사|할부|대출|번호|소음|매연|요금|전용|도로|몰|타고|막히)"
KINDS = [  # (이름, 질문의 말, 부르는 말, 단위, 비율의 앞뒤, 덧붙일 말)
    ("어린이집", r"어린이집|보육\s*시설", "어린이집", "곳", ("5세까지의 어린이 1천 명에 ", "곳꼴"), "유치원은 들어 있지 않습니다."),
    ("병상", r"병상(?!련)|병원\s*(?:침대|침상)", "병원 병상", "개", ("주민 1천 명에 ", "개꼴"), ""),
    ("의사", r"(?<![가-힣])의사(?!\s*(?:결정|소통|표현|표시|당|록|봉))", "병원에서 일하는 의사", "명", ("주민 1천 명에 ", "명꼴"), "치과의사와 한의사도 함께 센 수입니다."),
    ("자동차", rf"(?<!전기)(?<!전기\s)(?<!수소)자동차(?!\s*{CAR})|자가용|차량\s*등록|등록\s*차량|(?<![가-힣])차(?:는|가|를)?\s*(?:(?:총|모두|다|전부)\s*)?몇\s*대(?!\S*\s*(?:까지|주차|세[우울워]|댈|대[나는요]))", "등록된 자동차", "대", ("주민 한 사람에 ", "대꼴"), "회사나 렌터카 회사의 차도 등록한 곳의 것으로 셉니다."),
    ("외국인", r"외국인(?!\s*(?:투자|매수|매도|지분|순매|보유|선수|관광|등록증|이\s*(?:산|판|사들|팔)))|이주민", "등록을 마친 외국인", "명", ("주민 1천 명에 ", "명꼴"), "잠깐 머무는 사람과 동포로 따로 신고한 사람은 들어 있지 않습니다."),
    ("빈집", r"빈\s*집|미거주\s*주택|비어\s*있는\s*집", "빈집", "채", ("전체 집의 ", "%"), "11월 1일에 사람이 살지 않던 집이라, 이사하느라 비었거나 새로 지어 아직 들어오지 않은 집도 들어 있습니다."),
    ("오래된 집", r"노후\s*(?:된\s*)?(?:주택|아파트|건물|주거)|(?:오래된|낡은|오래\s*된|(?:지은\s*지\s*)?30년\s*(?:이상|넘은|넘는|된)(?:\s*된)?)\s*(?:집|주택|아파트|건물)", "지은 지 30년이 넘은 집", "채", ("전체 집의 ", "%"), "아파트와 단독주택, 빌라를 모두 센 것입니다."),
    ("학급", r"한\s*반(?:에|의|당)?\s*(?:학생|인원|몇|평균|애|아이|정원)|(?:학교|초등\S*|중학\S*|학생)\s*한\s*반|(?:학급|반)\s*당\s*(?:학생|인원|몇)|과밀\s*학(?:급|교)|콩나물\s*(?:교실|시루\s*(?:교실|학교))|학급\s*(?:인원|학생)", "초등학교 한 반의 학생", "명", ("", ""), ""),
    ("혼자 사는 집", r"(?:1인|일인|나\s*홀로)\s*(?:가구|세대)|혼자\s*(?:서\s*)?사는\s*(?:사람|집|가구|인구|세대|비율)(?:들)?|독신\s*가구", "혼자 사는 집", "가구", ("전체 집의 ", "%"), "주민등록이 아니라 실제로 사는 곳으로 셌고, 기숙사와 요양원에 사는 사람은 들어 있지 않습니다."),
    ("고령인구", r"65\s*세\s*(?:이상|넘)\S*(?:\s*(?:인구|주민|사람|노인|어르신))?|고령\s*(?:인구|화|자)(?:\s*(?:비율|비중|율|률))?|(?:노인|어르신)\s*(?:인구)?\s*(?:비율|비중)|초고령\s*(?:사회)?", "65세 이상 주민", "명", ("전체 주민의 ", "%"), ""),
    ("문화시설", r"문화\s*(?:기반\s*)?시설|문화\s*공간", "문화시설", "곳", ("주민 10만 명에 ", "곳꼴"), "공공도서관과 박물관, 미술관, 문예회관, 문화원처럼 나라가 해마다 세는 시설입니다. 영화관은 들어 있지 않습니다."),
    ("경로당", r"경로당|노인정|(?:노인|어르신)\s*(?:종합\s*)?복지관|노인\s*회관|노인\s*여가\s*(?:복지\s*)?시설", "경로당과 노인복지관", "곳", ("60세가 넘은 주민 1천 명에 ", "곳꼴"), "노인교실도 함께 센 수이고, 대부분이 경로당입니다."),
    ("혼인", r"(?:조\s*)?혼인(?:[율률]|\s*(?:건수|신고))?|결혼(?:[율률]|\s*(?:건수|비율))?(?!\s*(?:식|정보|비용|준비|자금|예정|앞두|선물|기념|나이|연령|적령|이민|하려|했는|해서|하고|하면|할))(?:하는\s*(?:사람|부부|커플)|한\s*(?:사람|부부|커플))?", "혼인", "건", ("주민 1천 명에 ", "건꼴"), "그해에 혼인신고를 한 것을 셌습니다."),
    ("이혼", r"(?:조\s*)?이혼(?:[율률]|\s*(?:건수|신고|비율))?(?!\s*(?:소송|전문|변호|하려|해서|하고|하면|할|위자|서류|절차))(?:하는\s*(?:사람|부부)|한\s*(?:사람|부부))?", "이혼", "건", ("주민 1천 명에 ", "건꼴"), "그해에 이혼신고를 한 것을 셌습니다."),
    ("사망", r"(?:조\s*)?사망(?:[율률]|자(?:\s*수)?|\s*(?:인구|건수))", "세상을 떠난 사람", "명", ("주민 1천 명에 ", "명꼴"), "어르신이 많은 곳일수록 많이 나옵니다."),
    ("음주운전 사고", r"음주\s*(?:운전)?\s*(?:교통\s*)?사고|음주\s*운전(?!\s*(?:단속|벌금|처벌|기준|면허|신고|수치|처분|초범))", "음주운전 교통사고", "건", ("전체 교통사고의 ", "%"), "경찰에 신고된 사고만 셌습니다."),
    ("교통사고", r"(?<!음주운전 )(?<!음주 )(?<!음주운전)교통\s*사고(?!\S*\s*(?:사망|죽|숨|합의|보험|처리|났을|나면|신고|당하))", "교통사고", "건", ("주민 1천 명에 ", "건꼴"), "경찰에 신고된 사고만 셌고, 그곳에 살지 않는 사람이 낸 사고도 들어 있습니다."),
    ("화재", r"(?<![가-힣])화재(?!\S*\s*(?:보험|해상|사망|주가|주식|경보|감지|신고|대피|나면|났을))|(?<![가-힣])불(?:이|은)?\s*(?:(?:제일|가장|많이|자주|잘|덜|안)\s*)*(?:나는|난|났)(?![가-힣]*\s*(?:때|면))", "화재", "건", ("주민 1만 명에 ", "건꼴"), "건물뿐 아니라 산과 차에 난 불도 들어 있습니다."),
    ("사업체", r"사업체|사업장|(?<![가-힣])회사(?:가|들이)?\s*(?:(?:제일|가장)\s*)?(?:많은|적은)\s*(?:동네|도시|지역|곳|[구군시데])(?=[은는이가에의\s?.!]|$)", "사업체", "곳", ("주민 1천 명에 ", "곳꼴"), "가게와 사무실, 공장을 모두 센 것이고, 인터넷 장사처럼 따로 자리가 없는 사업자도 들어 있습니다."),
    ("유치원", r"유치원", "유치원", "곳", ("주민 1만 명에 ", "곳꼴"), "국공립과 사립을 모두 셌고, 어린이집은 들어 있지 않습니다."),
    ("쓰레기", r"쓰레기(?!\s*(?:봉투|통|버리는\s*(?:날|법|요일|시간)|분리|수거|소각|매립|처리|배출\s*(?:요일|시간|방법)))|생활\s*폐기물", "하루에 나오는 생활쓰레기", "톤", ("주민 한 사람에 ", "kg꼴"), "집과 가게, 사무실에서 나온 것이고, 재활용품과 음식물도 들어 있습니다. 관광객과 직장이 많은 곳은 주민 수에 비해 많게 나옵니다."),
]

LIVES = {"혼인": "혼인율", "이혼": "이혼율", "사망": "사망률"}  # 시도와 전국의 수는 births.py가 답하고, 여기서는 비율만 답한다
NOT = r"집값|아파트값|시세|매매|전세|월세|분양|청약|전기(?!\s*자동차)|전력|주가|연봉|월급|파업|시간|몇\s*시|언제\s*(?:열|닫|문)|여는|지금|평점|추천|신청|정책|지원|방법|되려면|되는\s*법|살기|키우기|좋은|사려|사기|살\s*수|재건축|리모델링"
RATE = r"비율|비중|률(?![가-힣])|대비|당(?=\s|$)|(?:천|만|한)\s*(?:명|사람)\s*(?:당|에)|인구에\s*비"
LOW = r"적은|적어|적게|적나|부족|낮|꼴찌|꼴등|최저|하위|덜|모자라|드문|없는"
SHOPS = r"카페|편의점|식당|치킨|학원|미용실|인구|일자리|노인|젊은|아파트값"  # 다른 조건을 함께 말한 것(「의사 많고 카페 많은 동네」)은 match.py가 답한다
KNOWN = (r"(?:우리\s*나라|대한민국|전국|한국|전체)(?:에는|에서|에|의|은|는)?|병원|명\S*|(?<![가-힣])(?:총|다|요즘|지금|현재|작년|지난해|재작년|올해|최근|예전|그럼|진짜|혹시)|몇\s*(?:개|곳|채|명|대|군데|퍼센트|프로)?\S*|얼마\S*|[가-힣]*\s*수(?=[가는를은도\s?.!]|$)\S*|비율\S*|비중\S*|평균\S*|"
         r"초등\S*|중학\S*|학교\S*|학생\S*|아이\S*|정도\S*|있\S*|되\S*|돼\S*|알려\S*|궁금\S*|늘\S*|줄\S*|많\S*|적\S*|보다|비해|\d+\s*년\s*(?:전|사이|동안|새)?\S*|년\S*|사는|살\S*|(?<![가-힣])(?:은|는|이|가|을|를|에|의|에는|들|도)(?![가-힣])|통계|추이|변화\S*|어때\S*|어떻게|왜|얼마나")
OWN = ("의사", "외국인", "혼자 사는 집", "고령인구", "교통사고", "화재", *LIVES)  # 시도와 전국은 figures.py의 값이 있고 세는 법이 다르다


def show(v, unit):
    return "-" if v is None else f"{v:,.0f}{unit}"


def per(kind, v, words):
    return "-" if v is None else f"{words[0]}{f'{v:.2f}' if kind in ('자동차', '쓰레기') else f'{v:,.1f}'}{words[1]}"


def out(text, read, note, lines=(), charts=()):
    if "생활쓰레기" in text:  # 몇 톤인지는 「수」가 아니다
        text = text.replace("수로는", "모두 합치면").replace("많게 나오는 수입니다", "많이 나옵니다")
    vital = note in [r[5] for r in KINDS if r[0] in LIVES]
    return {"됨": True, "답": " ".join(f"{text} {note}".split()), "읽은 뜻": read, "메모": [f"출처: {VITAL if vital else CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": ASKS}


def jumped(kind, v, n):
    """생활쓰레기가 한 해 사이 크게 튀었는지. 2024년 고양시(1,138톤 → 2,616톤)처럼 지자체가 잘못 적어 냈을 수 있다."""
    return kind == "쓰레기" and bool(n and v[n] and v[n - 1]) and not .6 < v[n] / v[n - 1] < 1.5


def ranking(q, x, n, y, side, unit, front):
    kind, name, one, words, note, at, single = x
    towns = {k: v for k, v in at.items() if k.count(" ") == 1 and v[0][n] is not None and v[1][n] is not None and (not side or k.startswith(side + " "))}
    odd = [k for k, v in towns.items() if jumped(kind, v[0], n)] if unit != "시도" else []
    towns = {k: v for k, v in towns.items() if k not in odd}
    if unit in ("동", "동네"):
        front += "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. "
    what = unit if unit in ("구", "군", "시") else "곳"
    pick = {k: v for k, v in towns.items() if k[-1] == what} if what != "곳" else {k: v for k, v in towns.items() if k[-1] in "구시"} if unit == "도시" else towns
    if len(pick) < 2:
        pick, what = towns, "곳"
    if unit == "시도":
        pick, what = {k: v for k, v in at.items() if " " not in k and k != "전국" and v[0][n] is not None and v[1][n] is not None}, "시도"
    if len(pick) < 2:
        return None
    low, rate, share = bool(re.search(LOW, q)), bool(re.search(RATE, re.sub("경로당|분당", " ", q))) or kind in LIVES and bool(re.search(r"[인혼망][율률]", q)), words[1] == "%"
    whole = words[0].split()[1].removesuffix("의") if share else ""  # 집 · 주민
    j = 1 if rate and not single else 0
    cut = lambda k: k.split(" ", 1)[1] if side else k  # noqa: E731
    fit = lambda m, v: f"{v:.1f}{one}" if single else per(kind, v, ("", words[1])) if m else show(v, one)  # noqa: E731
    order = [sorted(((cut(k), v[m][n]) for k, v in pick.items()), key=lambda r: r[1], reverse=not low) for m in (0, 1)]
    top = lambda m: f"{order[m][0][0]}({fit(m, order[m][0][1])})"  # noqa: E731
    rest = lambda m, k: ", ".join(f"{a}({fit(m, v)})" for a, v in order[m][1:k])  # noqa: E731
    much, high = ("적", "낮") if low else ("많", "높")
    base = at[side or "전국"][j][n]
    where, josa = f"{y}년에 {f'{side}에서 ' if side else ''}", "은" if what in "곳군" else "는"
    against = "어린이 수에 비해 " if kind == "어린이집" else "60세가 넘은 주민 수에 비해 " if kind == "경로당" else "주민 수에 비해 "
    if single:
        text = f"{where}{i(name)} 가장 {much}은 {what}{josa} {top(0)}입니다. 그다음은 {rest(0, 5)}입니다. {side or '전국'} 평균은 {fit(0, base)}입니다. "
    elif j:
        text = (f"{where}{f'{i(LIVES[kind])} 가장 {high}' if kind in LIVES else f'{name}의 비율이 가장 {high}' if share else f'{against}{i(name)} 가장 {much}'}은 {what}{josa} {top(1)}입니다. 그다음은 {rest(1, 5)}입니다. "
                f"{side + ' 전체는' if side else '전국은'} {per(kind, base, words)}입니다. 수로는 {top(0)}{i(one)[-1]} 가장 {much}습니다. ")
    else:
        text = f"{where}{i(name)} 가장 {much}은 {what}{josa} {top(0)}입니다. 그다음은 {rest(0, 5)}입니다. {i(whole) if share else '어린이가' if kind == '어린이집' else '어르신이' if kind == '경로당' else '사람이'} 많은 곳일수록 많게 나오는 수입니다. "
        text += f"전체 {whole} 가운데의 비율은 {top(1)}{_ga(order[1][0][0])[-1]} 가장 {high}고, 그다음은 {rest(1, 3)}입니다. " if share else f"{against}{'많은' if not low else '적은'} 곳은 {top(1)}이고, 그다음은 {rest(1, 3)}입니다. {words[0]}몇 {words[1].removesuffix('꼴')}인지로 비교했습니다. "
    if any(k.endswith(("인천 서구", "인천 중구", "인천 동구")) or side == "인천" for k, _ in order[j][:5]):
        text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. "
    if odd:
        names = sorted(odd, key=lambda k: -at[k][0][n])
        text += f"{', '.join(cut(k) for k in names[:2])}{f' 등 {len(names)}곳은' if len(names) > 2 else eun(cut(names[:2][-1]))[-1]} 한 해 사이 크게 바뀌어, 잘못 센 값일 수 있어 뺐습니다. "
    names = [k for k, _ in order[j]]
    full = {cut(k): v for k, v in pick.items()}
    rows = [(k, *(fit(m, full[k][m][n]) for m in ((0,) if single else (0, 1)))) for k in names[:60]]
    chart = _bar(f"{y}년 {name}{f' ({words[0].strip()})' if j else ''}", words[1].removesuffix("꼴") if j else one, order[j][:12])
    return out(front + text, f"{y}년 {f'{side} ' if side else ''}시군구별 {name}", note, _table(["곳", name] if single else ["곳", name, words[0].strip()], rows), [chart])


def one_place(x, k, n, ys, far, front, rate=False):
    kind, name, one, words, note, at, single = x
    v, r, y = *at[k], ys[n]
    fit = lambda a: f"{a:.1f}{one}" if single else show(a, one)  # noqa: E731
    if v[n] is None:
        return _no(f"{k}의 {y}년 값은 자료에 없습니다.") | {"예시": ASKS}
    base = at["전국"][1][n]
    rate = rate and not single and r[n] is not None
    text = f"{y}년 {k}의 {eun(LIVES.get(kind, name))} {per(kind, r[n], words)}입니다. " if rate else f"{y}년 {k}의 {eun(name)} {'평균 ' if single else ''}{fit(v[n])}입니다. "
    if k == "전국" or r[n] is None or base is None:
        text += f"수로는 {fit(v[n])}입니다. " if rate else "" if single or r[n] is None else f"{per(kind, r[n], words)}입니다. "
    else:
        up, down = ("높", "낮") if words[1] == "%" or rate and kind in LIVES else ("많", "적")
        same = round(r[n], 2) == round(base, 2)
        than = "과 같" if same else f"보다 {up if r[n] > base else down}"
        lead = f"전국 평균({fit(base)})" if single else f"전국({per(kind, base, ('', words[1]))})" if rate else f"{per(kind, r[n], words)}로, 전국({per(kind, base, ('', words[1]))})"
        side = k.split(" ")[0]
        peers = sorted((s[1][n] for t, s in at.items() if t.count(" ") == 1 and t.startswith(side + " ") and s[1][n] is not None), reverse=True)
        if k.count(" ") == 1 and len(peers) > 2:
            p, m = peers.index(r[n]) + 1, len(peers)
            top = p <= (m + 1) / 2
            p = p if top else m + 1 - p
            text += f"{lead}{than}고, {side} 안의 {m}곳 가운데 {'가장' if p == 1 else f'{p}번째로'} {up if top else down}습니다. "
        else:
            text += f"{lead}{than}습니다. "
        text += f"수로는 {fit(v[n])}입니다. " if rate else ""
    if n and v[n - 1]:
        gap = v[n] - v[n - 1]
        text += f"{ys[n - 1]}년({fit(v[n - 1])})" + ((f"보다 {abs(gap):.1f}명 {'늘' if gap > 0 else '줄'}었습니다. " if abs(gap) >= .05 else "과 비슷합니다. ") if single else f"보다 {move(v[n], v[n - 1])}. ".replace("보다 거의 같습니다", "과 같습니다" if v[n] == v[n - 1] else "과 거의 같습니다"))
        text += "한 해 사이 크게 바뀌어, 잘못 센 값일 수 있습니다. " if jumped(kind, v, n) else ""
    b = max(n - far, 0)
    if b < n - 1 and v[b]:
        text += f"{n - b}년 전({ys[b]}년)에는 {fit(v[b])}{f', {per(kind, r[b], words)}' if not single and r[b] is not None else ''}{'였' if words[1] == '%' else '이었'}습니다. "
    xs = [m for m, a in enumerate(v) if a is not None]
    chart = {"꼴": "선", "제목": f"{k} {name}", "단위": one, "x": [f"{ys[m]}-01-01" for m in xs], "값": [{"이름": k, "y": [v[m] for m in xs]}]}
    rows = [(f"{ys[m]}년", fit(v[m])) if single else (f"{ys[m]}년", fit(v[m]), per(kind, r[m], ("", words[1]))) for m in reversed(xs)]
    return out(front + text, f"{k} {name}", note, _table(["해", name] if single else ["해", name, words[0].strip()], rows), [chart])


def versus(x, ks, n, ys, front):
    kind, name, one, words, note, at, single = x
    rows = sorted(((k, at[k][0][n], at[k][1][n]) for k in ks if at[k][0][n] is not None), key=lambda r: -r[1])
    if len(rows) < 2:
        return None
    fit = (lambda a: f"{a:.1f}{one}") if single else (lambda a: show(a, one))
    text = f"{ys[n]}년 {eun(name)} {i(rows[0][0])} {'가장' if len(rows) > 2 else '더'} 많습니다. {', '.join(f'{k} {fit(v)}' for k, v, _ in rows)}입니다. "
    if not single:
        by = sorted((r for r in rows if r[2] is not None), key=lambda r: -r[2])
        text += f"{f'전체 {words[0].split()[1][:-1]} 가운데의 비율은 ' if words[1] == '%' else words[0]}{', '.join(f'{k} {per(kind, r, ('', words[1]))}' for k, _, r in by)}입니다. "
    if "나뉘" not in front and "바뀌" not in front and any(k in ("인천 서구", "인천 중구", "인천 동구") for k in ks):
        text += "인천은 2026년 7월에 구가 나뉘기 전의 이름입니다. "
    return out(front + text, f"{', '.join(k for k, *_ in rows)} {name} 비교", note, _table(["곳", name] if single else ["곳", name, words[0].strip()], [(k, fit(v)) if single else (k, fit(v), per(kind, r, ("", words[1]))) for k, v, r in rows]), [_bar(f"{ys[n]}년 {name}", one, [(k, v) for k, v, _ in rows])])


def reply(q, data, today):
    if data.live is None or data.town is None or re.search(NOT, q) or re.search(AHEAD_SAY + rf"|{today.year + 1}|미국|일본|중국|세계|OECD|외국(?!인)|해외|북한|유럽", q):
        return None
    if "어린이집" in q:  # 「유치원 보내야 되는데 어린이집 많은 구」
        q = re.sub(r"유치원\s*(?:에|을|를)?\s*(?:보내|다니|가)\S*(?:\s*(?:하|되)는데)?", " ", q)
    row = next((r for r in KINDS if re.search(r[1], q)), None)
    if not row or sum(bool(re.search(r[1], q)) for r in KINDS) > 1:
        return None
    kind, pat, name, one, words, note = row
    single = kind == "학급"
    if single and re.search(r"고등|유치원|어린이집|대학", q):
        return None
    if kind == "고령인구" and (re.search(r"(?<![가-힣])(?:동네|동)(?![가-힣])|동네", q) or re.search(r"의료|병원|복지|일자리|고용|취업|연금", q)):  # 동까지는 town.py가 60세 이상으로 답한다
        return None
    key = ("중등 학급" if re.search(r"중학|중등", q) else "초등 학급") if single else kind
    name = "중학교 한 반의 학생" if key == "중등 학급" else name
    ask, who = re.search(UNIT, q), re.search(WHO, q)
    rate = bool(re.search(RATE, re.sub("경로당|분당", " ", q))) or kind in LIVES and bool(re.search(r"[인혼망][율률]", q))
    sido = bool(re.search(r"시도(?=[는은가이에의별\s?.!]|$)", q)) and not ask
    if sido and not (kind in LIVES and rate) or kind in LIVES and re.search(r"교통|사고|산재|산업\s*재해|자살|화재|(?<![가-힣])암(?![가-힣])|음주|영아|외국인|다문화|(?<!\d)\d{1,2}\s*월|이번\s*달|지난\s*달|상반기|분기|올해", q):
        return None
    rank = bool(re.search(rf"{TOP}|많|적|높|낮|덜|부족|모자라|과밀|콩나물", q) and re.search(rf"{UNIT}|{WHO}|어디|곳|지역|(?<=\s)데(?=[는가\s?.!]|$)|순위|과밀|콩나물", q) and not re.search(r"언제|(?:어느|무슨|[은던한])\s*해(?=[는가\s?]|$)|년도|연도", q))
    rest = re.sub(pat, " ", q) if kind != "의사" else re.sub(r"의사", " ", q)
    got = asked(data.town, rest)
    if not single and re.search(rf"{around.WORD}|{SHOPS}", rest):
        return None
    twin = re.search(r"(?<![가-힣])([가-힣]{1,3}[구군])", rest) if got is None and not OLD.search(q) else None
    if got is None and not twin and not OLD.search(q):
        return None
    alone = kind in LIVES and rate  # 시도와 전국의 이혼율도 여기서 답한다
    small = bool(got) and any(level not in ("시도", "나라") for _, level, _ in got) or bool(OLD.search(q))
    inside = bool(got) and len(got) == 1 and got[0][1] == "시도"
    rank = rank or sido
    merged = inside and kind in ("화재", "사망", "이혼") and re.search(r"광주|전남|전라남", rest) and not re.search(r"작년|지난해|보다", q)  # 달마다의 표에는 광주와 전남이 한데 묶여 있어 births.py와 figures.py가 나눠 답하지 못한다
    if kind in OWN and not alone and not small and not twin and not merged and not (kind == "고령인구" and inside) and not (kind == "의사" and inside and not rank and (rate or re.search(r"부족|모자라|충분|비해|대비", q))) and not (rank and (ask or who and (who[1] != "도시" or kind in ("교통사고", "화재", "외국인", "혼자 사는 집", "의사")) or inside)):
        return None
    if kind == "자동차" and not small and not twin and not rank and not inside:
        return None
    if not small and not rank and not inside and not twin and re.sub(rf"{KNOWN}|[^가-힣]", "", rest):  # 모르는 말이 남으면(「판교역 어린이집」) 전국의 값으로 답하지 않는다
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    if key not in d["값"]:
        return None
    ys, at = d["값"][key]["해"], d["값"][key]["값"]
    m = re.search(r"((?:19|20)\d\d)\s*년?", q)
    y = m[1] if m else str(today.year - 1) if re.search(r"작년|지난해", q) and not re.search(r"보다|비해|대비|이후", q) else str(today.year - 2) if "재작년" in q else ys[-1]
    front = ""
    if y not in ys:
        if int(y) < int(ys[0]):
            return _no(f"구와 시, 군의 값은 {ys[0]}년부터 {ys[-1]}년까지 있습니다.") | {"예시": ASKS}
        y = ys[-1]
        front = f"구와 시, 군의 값은 {y}년까지 나와 그해 것으로 답합니다. "
    n = ys.index(y)
    names, tell, sides_ = [], "", []
    if not twin and (small or inside or got):
        found = spots(data.town, rest, at, y)
        if found is None:
            return None
        names, tell, sides_ = found
    front += tell
    if kind == "오래된 집" and "아파트" in q:
        front += "아파트만 따로 센 값은 없어 모든 집으로 답합니다. "
        note = ""
        if re.search(r"동네|단지|(?:어느|무슨|어떤|오래된|낡은)\s*(?:동|곳|데|아파트)(?![가-힣]*구)", q) and small and "마다 나눈 값" not in front:
            front += "동네나 단지마다 나눈 값은 없어 시군구의 값으로 답합니다. "
    x = (kind, name, one, words, note, at, single)
    if twin:  # 「서구」. 이름이 같은 구를 나란히 보인다
        same = [k for k in at if k.endswith(" " + twin[1])]
        return versus(x, same, n, ys, f"{front}이름이 같은 곳이 {len(same)}곳 있어 나란히 답합니다. ") if len(same) > 1 else None
    sides_ = [SIDES.get(s, s) for s in sides_]
    if len(names) > 1 or names and sides_ and names[0].split()[0] != sides_[0]:
        return versus(x, [*names, *(s for s in sides_ if s in at)], n, ys, front)
    far = re.search(r"(?<!\d)(\d{1,2})\s*년\s*(?:간|동안|사이|새|전|치)", q)
    far = max(int(far[1]), 1) if far and kind != "오래된 집" else 10
    if names:
        return one_place(x, names[0], n, ys, far, front, rate)
    if len(sides_) > 1:
        return versus(x, [s for s in sides_ if s in at], n, ys, front)
    if rank:
        return ranking(q, x, n, y, sides_[0] if sides_ else "", "시도" if sido else "" if ask else who[1] if who else "", front)
    k = sides_[0] if sides_ else "전국"
    return one_place(x, k, n, ys, far, front, rate) if k in at else None
