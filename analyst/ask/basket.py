"""「배추 얼마야?」 「달걀값 올랐어?」 「요즘 싼 과일 뭐야?」 「장바구니 물가 어때?」에 실제 가격(원)으로 답한다.

값은 facts/daily.py가 날마다 받는 ask/basket.json(농산물과 생선은 한국농수산식품유통공사, 고기와 달걀과 우유는 축산물품질평가원의 전국 소매가격)에서만 가져온다. 물을 때 받는다(live.Missing).
지금과 하루, 한 주, 한 달, 한 해 전만 있다. 그보다 먼 때와 한 해의 순위는 물가지수(prices.py)가 답한다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .gold import against, md
from .live import eun
from .money import NOT_AHEAD, _bar, _no, _table

SHEET = "ask/basket.json"
CREDIT = {"농": "한국농수산식품유통공사 농수축산물 소매가격", "축": "축산물품질평가원 축산물 소비자가격"}
WAIT = "가격 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["달걀 한 판 얼마야?", "요즘 싼 과일 뭐야?", "삼겹살 가격 올랐어?", "장바구니 물가 어때?"]
SIDES = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
MORE = r"\s*(?:값|가격|시세|얼마|한\s|두\s|\d|요즘|지금|오늘|많이|왜|너무|제일|가장|중에?|둘\s*중|비[싸쌌싼]|싸|싼|쌌|올[랐라]|오르|내[렸려]|떨어|(?:[은는이가도]|랑|이랑|하고|[와과])(?=[\s?.!]|$)|[?]|$)|\s+(?=\S)"
ITEMS = [  # (질문의 말, 어느 자료, 품목, 품종이나 부위, 부르는 이름). 앞의 것을 먼저 본다
    (r"달걀|계란", "축", "계란", "", "달걀"), (r"닭(?:고기)?|생닭", "축", "닭", "", "닭고기"), (r"우유", "축", "우유", "", "우유"),
    (r"(?:미국산|호주산|수입)\s*(?:소고기|쇠고기|갈비살?)", "축", "수입 소고기", "", "수입 소고기"), (r"(?:수입|냉동)\s*(?:산\s*)?(?:돼지고기|삼겹살)", "축", "수입 돼지고기", "", "수입 삼겹살"),
    (r"삼겹살", "축", "돼지", "삼겹살", "삼겹살"), (r"목살|목심", "축", "돼지", "목심", "돼지 목살"), (r"(?:돼지\s*)?앞다리\s*살?", "축", "돼지", "앞다리", "돼지 앞다리"), (r"돼지\s*갈비", "축", "돼지", "갈비", "돼지갈비"), (r"돼지\s*고기", "축", "돼지", "", "돼지고기"),
    (r"(?:한우\s*)?등심", "축", "소", "등심", "한우 등심"), (r"(?:한우\s*)?안심", "축", "소", "안심", "한우 안심"), (r"(?:한우\s*)?양지", "축", "소", "양지", "한우 양지"), (r"(?:한우\s*)?설도", "축", "소", "설도", "한우 설도"), (r"(?:한우|소)\s*갈비", "축", "소", "갈비", "한우 갈비"), (r"한우|소고기|쇠고기", "축", "소", "", "한우"),
    (r"알\s*배기\s*배추|알배추", "농", "알배기배추", "", "알배기배추"), (r"얼갈이\s*(?:배추)?", "농", "얼갈이배추", "", "얼갈이배추"), (r"양배추", "농", "양배추", "", "양배추"), (r"배추", "농", "배추", "", "배추"),
    (r"대파", "농", "파", "대파", "대파"), (r"쪽파", "농", "파", "쪽파", "쪽파"), (r"양파", "농", "양파", "", "양파"), (r"파(?=\s*(?:값|가격|얼마|한\s*단))", "농", "파", "대파", "대파"), (r"(?:깐\s*)?마늘", "농", "깐마늘(국산)", "", "깐마늘"), (r"생강", "농", "생강", "", "생강"),
    (r"무(?=\s*(?:값|가격|얼마|한\s*개))", "농", "무", "", "무"), (r"열무", "농", "열무", "", "열무"), (r"당근", "농", "당근", "", "당근"), (r"감자", "농", "감자", "", "감자"), (r"고구마", "농", "고구마", "", "고구마"),
    (r"상추", "농", "상추", "", "상추"), (r"깻잎", "농", "깻잎", "", "깻잎"), (r"시금치", "농", "시금치", "", "시금치"), (r"부추", "농", "부추", "", "부추"), (r"미나리", "농", "미나리", "", "미나리"), (r"브로콜리", "농", "브로콜리", "", "브로콜리"), (r"가지(?=\s*(?:값|가격|얼마))", "농", "가지", "", "가지"),
    (r"오이", "농", "오이", "다다기", "오이"), (r"애호박|호박", "농", "호박", "애호박", "애호박"), (r"청양\s*고추", "농", "풋고추", "청양", "청양고추"), (r"꽈리\s*고추", "농", "풋고추", "꽈리", "꽈리고추"), (r"풋고추|고추", "농", "풋고추", "풋고추", "풋고추"), (r"고춧\s*가루", "농", "고춧가루", "국산", "국산 고춧가루"), (r"건고추|마른\s*고추", "농", "건고추", "", "건고추"), (r"파프리카", "농", "파프리카", "", "파프리카"), (r"피망", "농", "피망", "", "피망"),
    (r"새송이\s*(?:버섯)?", "농", "새송이버섯", "", "새송이버섯"), (r"팽이\s*(?:버섯)?", "농", "팽이버섯", "", "팽이버섯"), (r"느타리\s*(?:버섯)?|버섯", "농", "느타리버섯", "^느타리", "느타리버섯"),
    (r"방울\s*토마토", "농", "방울토마토", "", "방울토마토"), (r"토마토", "농", "토마토", "", "토마토"), (r"사과(?!\s*(?:해|하|문|드))", "농", "사과", "후지", "사과"), (r"배(?=\s*(?:값|가격|얼마|한\s*개|중에?|둘\s*중))", "농", "배", "신고", "배"), (r"귤|감귤", "농", "감귤", "", "감귤"), (r"한라봉", "농", "만감", "한라봉", "한라봉"), (r"천혜향", "농", "만감", "천혜향", "천혜향"), (r"단감", "농", "단감", "", "단감"),
    (r"딸기", "농", "딸기", "", "딸기"), (r"샤인\s*머스[캣켓]|포도", "농", "포도", "샤인|캠벨|거봉", "포도"), (r"수박", "농", "수박", "", "수박"), (r"참외", "농", "참외", "", "참외"), (r"복숭아", "농", "복숭아", "", "복숭아"), (r"멜론", "농", "멜론", "", "멜론"), (r"바나나", "농", "바나나", "", "바나나"), (r"오렌지", "농", "오렌지", "", "오렌지"), (r"키위|참다래", "농", "참다래", "", "키위"), (r"망고", "농", "망고", "", "망고"), (r"레몬", "농", "레몬", "", "레몬"), (r"파인애플", "농", "파인애플", "", "파인애플"), (r"블루베리", "농", "블루베리", "", "블루베리"), (r"체리", "농", "체리", "", "체리"), (r"아보카도", "농", "아보카도", "", "아보카도"),
    (r"고등어", "농", "고등어", "국산", "고등어"), (r"갈치", "농", "갈치", "냉장", "갈치"), (r"오징어", "농", "물오징어", "냉장", "오징어"), (r"명태|동태", "농", "명태", "", "명태"), (r"삼치", "농", "삼치", "", "삼치"), (r"멸치", "농", "마른멸치", "", "마른멸치"), (r"조기|굴비", "농", "조기", "", "조기"), (r"꽁치", "농", "꽁치", "", "꽁치"), (r"전복", "농", "전복", "", "전복"), (r"새우", "농", "새우", "", "새우"), (r"굴(?=\s*(?:값|가격|얼마))", "농", "굴", "", "굴"),
    (r"찹쌀", "농", "찹쌀", "", "찹쌀"), (r"현미", "농", "현미", "", "현미"), (r"쌀", "농", "쌀", "20kg", "쌀"), (r"참깨", "농", "참깨", "국산", "국산 참깨"), (r"땅콩", "농", "땅콩", "", "땅콩"), (r"콩(?=\s*(?:값|가격|얼마))", "농", "콩", "", "흰콩"), (r"팥", "농", "팥", "", "팥"),
]
FIND = [(re.compile(rf"(?<![가-힣])(?:국산\s*|국내산\s*)?(?:{p})(?={MORE})"), *x) for p, *x in ITEMS]
CUE = r"값|가격|시세|얼마(?!나)|얼마나\s*(?:해|하|비[싸쌌]|올|내|떨)|몇\s*원|비싸|비싼|비쌌|(?<![가-힣])(?:싸|싼|쌌)|올[랐라]|오르|오른|내[렸려린]|떨어|(?:값|가격)\s*추이"
LONG = r"(?:[2-9]|\d\d+|이|삼|오|십)\s*년\s*(?:전|동안|새|간|치)|(?<!\d)(?:19|20)\d\d(?!\d)|재작년|(?<!\d)(?:1[0-2]|[1-9])\s*월|역대|추이|그동안|물가\s*(?:지수|상승)|언제"
NOT = r"창업|차리|가게|장사|맛집|식당|\S집(?=[은는이가\s]|$)|주가|주식|수출|수입액|생산|소비량|도매|경매|1\s*인분|외식|메뉴|칼로리|영양|키우|재배|농사|요금|전세|월세|아파트|부동산|최저\s*임금|월급"
KINDS = {"과일": r"^(?:감귤|단감|딸기|레몬|만감|망고|멜론|바나나|배|사과|블루베리|수박|아보카도|파인애플|포도|참외|참다래|복숭아|자두|체리|오렌지|방울토마토|토마토|매실|유자|살구|무화과|감)$",
         "생선": r"^(?:갈치|고등어|물오징어|명태|삼치|마른멸치|조기|꽁치|전복|새우|굴|마른김|마른미역|마른다시마|바지락|홍합|가리비|건다시마|굵은소금|북어|마른오징어|꽃게|수입조기|전어|멸치액젓|새우젓|천일염)$",
         "곡식": r"^(?:쌀|찹쌀|콩|팥|녹두|보리쌀|현미|혼식곡|참깨|들깨|땅콩|메밀|기장|귀리)$"}
WIDE = r"과일|채소|야채|생선|수산물|해산물|식재료|먹거리|식료품|고기|농산물|장\s*보기|장\s*볼"
BAG = [("쌀", "20kg"), ("계란", ""), ("우유", ""), ("돼지", "삼겹살"), ("닭", ""), ("배추", ""), ("파", "대파"), ("양파", ""), ("감자", ""), ("사과", "후지"), ("고등어", "국산")]
NAME = {("돼지", "삼겹살"): "삼겹살", ("파", "대파"): "대파", ("계란", ""): "달걀", ("닭", ""): "닭고기"}
ONE = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "열": 10, "반": .5}


def rows(d):
    """두 자료를 같은 꼴로. 시도마다의 값은 축산물에만 있다."""
    out = [dict(zip(("품목", "품종", "등급", "단위", "날", "지금", "하루", "주", "달", "해"), r), 곳="농", 시도=[]) for r in d.get("농산물", [])]
    for r in d.get("축산물", []):
        unit = "30개" if r[0] == "계란" else "1kg" if r[3] == "Kg" else r[3]
        out.append(dict(zip(("품목", "품종", "등급", "단위", "날", "지금", "주", "달", "해"), (*r[:3], unit, *r[4:9])), 하루=None, 곳="축", 시도=r[11]))
    return out


def pick(all_, item, kind=""):
    """그 품목의 줄들. 최근에 조사하고 빈칸이 적은 것부터."""
    got = [r for r in all_ if r["품목"] == item]
    got = [r for r in got if re.search(kind, r["품종"])] or got if kind else got
    main = {"소": "등심", "돼지": "삼겹살"}.get(item) if not kind else None  # 부위를 말하지 않으면 가장 많이 찾는 부위부터
    return sorted(got, key=lambda r: (r["품종"] == main, r["날"], sum(r[k] is not None for k in ("주", "달", "해")), r["등급"] in ("1등급",), r["등급"] == "상품"), reverse=True)


def then(got, k):
    """그 기간 앞의 값이 있는 첫 줄. 배추처럼 철마다 품종이 바뀌는 것은 값이 있는 품종끼리 비교한다."""
    return next((r for r in got if r[k]), None)


def size(unit):
    m = re.match(r"(\d+(?:\.\d+)?)\s*(kg|g|개|마리|포기|손|L|ml)$", unit)
    return (float(m[1]), m[2]) if m else (1, unit)


def unit_of(u):
    n, w = size(u)
    word = {1: "한", 2: "두", 3: "세"}.get(n)
    return f"{word} {w}" if word and w in ("개", "마리", "포기", "손") else "한 판(30개)" if u == "30개" else u


def asked_amount(q, r):
    """「사과 한 개」 「삼겹살 한 근」처럼 양을 말하면 그 양의 값. 조사한 단위와 같거나 바꿀 수 없으면 None."""
    n, w = size(r["단위"])
    m = re.search(r"(?<![가-힣])(한|두|세|네|다섯|열|반|\d+(?:\.\d+)?)\s*(개|알|마리|포기|근|판|kg|킬로|g|그램|리터|L)(?![가-힣]*\s*월)", q)
    if not m:
        return None
    k, u = ONE.get(m[1]) or float(m[1]), {"알": "개", "킬로": "kg", "그램": "g", "리터": "L"}.get(m[2], m[2])
    if u == "근":
        if r["곳"] != "축":
            return None
        k, u = k * 600, "g"
    if u == "판":
        k, u = k * 30, "개"
    if {u, w} == {"g", "kg"}:
        k, u = (k / 1000, "kg") if u == "g" else (k * 1000, "g")
    if u != w or k == n:
        return None
    return f"{m[1]} {m[2]}".replace("한 근", "한 근(600g)") if m[1] in ONE else f"{m[1]}{m[2]}", r["지금"] / n * k


def call(r):
    """괄호에 넣을 품종과 등급."""
    kind = r["품종"] if r["품목"] not in ("계란", "우유", "닭") and r["품종"] != r["품목"] else ""
    if r["품목"] in ("배추", "무") and re.fullmatch(r"봄|여름|가을|겨울|월동|고랭지", kind):
        kind += r["품목"] if r["품목"] == "배추" else "무"
    grade = "" if r["등급"] in ("구분없음", "일반란", "상품", "") else {"大": "큰 것", "中": "중간 것", "小": "작은 것"}.get(r["등급"], r["등급"])
    return ", ".join(x for x in (kind, grade) if x)


def changes(got):
    """「일주일 전보다 1.2% 내렸고, 한 달 전보다 …」."""
    parts = []
    for k, w in (("주", "일주일"), ("달", "한 달"), ("해", "1년")):
        if r := then(got, k):
            other = f"({call(r)})" if r is not got[0] and call(r) != call(got[0]) else ""
            parts.append(against(f"{w} 전{other}", r["지금"], r[k]))
    return "고, ".join(parts) + "습니다. " if parts else ""


def one(q, d, all_, got, name, front, today, data):
    r = got[0]
    kind = call(r)
    if name not in ("한우", "돼지고기", "수입 소고기"):
        kind = re.sub(r"^(?:등심|안심|양지|설도|갈비|삼겹살|목심|앞다리|대파|쪽파|샤인머스켓|한라봉|천혜향)(?:,\s*)?", "", kind) if name != "포도" else kind
    kind = ", ".join(x for x in kind.split(", ") if x not in name and x != r["단위"] and x != unit_of(r["단위"]))
    side = None
    if data.town is not None and (where := side_of(q, data.town)):
        side = next((s for s in where if s in SIDES), None)
        if side and r["시도"] and r["시도"][SIDES.index(side)]:
            v = r["시도"][SIDES.index(side)]
            gap = v - r["지금"]
            front += f"{side}에서는 {name} {unit_of(r['단위'])}에 평균 {v:,}원입니다. 전국 평균보다 {abs(gap):,}원 {'비쌉니다' if gap > 0 else '쌉니다'}. " if gap else f"{side}에서는 {name} {unit_of(r['단위'])}에 평균 {v:,}원으로, 전국 평균과 같습니다. "
        elif side:
            front += f"{name}의 지역마다의 값은 없어 전국 평균으로 답합니다. "
    if (box := re.search(r"(?<![가-힣])(?:한|두|세|\d+)\s*(박스|상자|봉지|망|통|단)(?![가-힣])", q)) and box[1] not in r["단위"]:
        front += f"{box[1]}마다의 값은 자료에 없어 {unit_of(r['단위'])} 값으로 답합니다. "
    text = f"{eun(name)} {md(r['날'], today)} 전국 소매점 평균으로 {unit_of(r['단위'])}에 {r['지금']:,}원입니다{f'({kind})' if kind else ''}. "
    if x := asked_amount(q, r):
        text += f"{x[0]}으로 치면 {x[1]:,.0f}원쯤입니다. ".replace("개으로", "개로").replace("리으로", "리로").replace("포기으로", "포기로")
    elif size(r["단위"])[1] == "개" and size(r["단위"])[0] >= 3:
        text += f"한 개에 {r['지금'] / size(r['단위'])[0]:,.0f}원꼴입니다. "
    elif r["곳"] == "축" and r["단위"] == "100g":
        text += f"한 근(600g)이면 {r['지금'] * 6:,}원입니다. "
    text += changes(got)
    where = r["시도"] and re.search(r"어디|어느|지역|시도|도시|싼\s*(?:곳|데)|비싼\s*(?:곳|데)", q)
    lines = _table(["품종과 등급", "단위", "지금", "한 달 전", "1년 전"], [(" ".join(dict.fromkeys(x for x in (g["품종"], "" if g["등급"] == "구분없음" else g["등급"]) if x)), g["단위"], *(f"{g[k]:,}원" if g[k] else "-" for k in ("지금", "달", "해"))) for g in got[:12]])
    charts = []
    if where:
        s = sorted((v, k) for k, v in zip(SIDES, r["시도"]) if v)
        text = f"{name} 값이 가장 싼 시도는 {s[0][1]}({unit_of(r['단위'])}에 {s[0][0]:,}원), 가장 비싼 시도는 {s[-1][1]}({s[-1][0]:,}원)입니다. " + text
        lines, charts = _table(["시도", unit_of(r["단위"])], [(k, f"{v:,}원") for v, k in s]), [_bar(f"시도마다의 {name} 값({unit_of(r['단위'])})", "원", [(k, v) for v, k in s])]
    else:
        y = then(got, "해")
        g = y if y and y["달"] else r
        bars = [(w, g[k]) for k, w in (("해", "1년 전"), ("달", "한 달 전"), ("주", "일주일 전"), ("지금", "지금")) if g[k]]
        if len(bars) > 2:
            charts = [_bar(f"{name} 값({unit_of(g['단위'])}{f', {call(g)}' if g is not r and call(g) else ''})", "원", bars)]
    if re.search(r"왜|이유|원인", q):
        text += "왜 그런지는 이 자료로 알 수 없습니다. "
    return {"됨": True, "답": (front + text + "시장과 마트에서 파는 값의 평균이라 가게마다 다릅니다.").strip(), "읽은 뜻": f"{name}의 지금 가격", "메모": [f"출처: {CREDIT[r['곳']]}"], "줄": lines, "그래프": charts,
            "예시": [a for a in ASKS if name[:2] not in a][:3]}


def side_of(q, town):
    from .facts import asked
    got = asked(town, re.sub(r"사과|상추|감자|당근|양파|오이|가지|우유|배추", " ", q)) or []
    return [town.t.loc[min(w[2]), "시도"] for w in got if w[1] != "나라"]


def bag(d):
    """[(이름, 단위, 지금, 1년 전)]. 1년 전 값이 있는 품종으로. 첫 화면 카드도 쓴다."""
    all_, out = rows(d), []
    for item, kind in BAG:
        if r := then(pick(all_, item, kind), "해"):
            out.append((NAME.get((item, kind), item), unit_of(r["단위"]), r["지금"], r["해"], r["날"], r["달"]))
    return out


def basket(d, today):
    got = bag(d)
    if len(got) < 6:
        return _no(WAIT)
    now, old = sum(r[2] for r in got), sum(r[3] for r in got)
    up, down = ([(r[0], (r[2] / r[3] - 1) * 100) for r in sorted(got, key=lambda r: -s * r[2] / r[3])[:3]] for s in (1, -1))
    say = lambda x: ", ".join(f"{k}({abs(v):.1f}%)" for k, v in x)  # noqa: E731
    up, down = [x for x in up if x[1] >= .1], [x for x in down if x[1] <= -.1]
    text = (f"자주 사는 먹거리 {len(got)}가지를 하나씩 사면 {now:,}원입니다. {against(f'1년 전({old:,}원)', now, old)}습니다. " + (f"많이 오른 것은 {say(up)}입니다. " if up else "") + (f"많이 내린 것은 {say(down)}입니다. " if down else "")
            + f"무엇을 넣을지는 직접 골랐습니다. {', '.join(f'{n} {u}' for n, u, *_ in got)}입니다. {md(got[0][4], today)} 전국 소매점 평균 가격입니다. ")
    return {"됨": True, "답": text.strip(), "읽은 뜻": "장바구니 물가", "메모": [f"출처: {CREDIT['농']}, {CREDIT['축']}"], "줄": _table(["먹거리", "단위", "지금", "1년 전"], [(n, u, f"{a:,}원", f"{b:,}원") for n, u, a, b, *_ in got]),
            "그래프": [_bar("1년 전보다 얼마나 올랐나", "%", [(n, round((a / b - 1) * 100, 1)) for n, _, a, b, *_ in sorted(got, key=lambda r: -r[2] / r[3])])], "예시": [ASKS[0], ASKS[1], "요즘 제일 많이 오른 먹거리는?"]}


def ranked(d, kind, k):
    """품목마다 하나씩 [(k(「주」 · 「달」 · 「해」) 전보다 바뀐 비율(%), 이름, 줄)]을 많이 내린 것부터. kind는 「과일」 「채소」 「생선」 「고기」이고, 빈 글이면 곡식을 뺀 모두. 첫 화면 카드도 쓴다."""
    all_, best = rows(d), {}
    first = {item: x for _, _, item, x, _ in ITEMS if x and item not in ("돼지", "소", "풋고추", "파", "만감")}  # 품종이 여럿이면 물었을 때 답하는 것으로
    for r in all_:
        if (x := first.get(r["품목"])) and r is not pick(all_, r["품목"], x)[0]:
            continue
        c = "고기" if r["곳"] == "축" else next((n for n, p in KINDS.items() if re.search(p, r["품목"])), "채소")
        if kind and c != kind or not kind and c == "곡식" or not r[k]:
            continue
        name = r["품목"] if c != "고기" else {"계란": "달걀", "우유": "우유", "닭": "닭고기"}.get(r["품목"]) or f"{'한우' if r['품목'] == '소' else r['품목']} {re.sub(r'[(].*', '', r['품종'])}"
        name = {"파": r["품종"], "만감": r["품종"], "물오징어": "오징어", "깐마늘(국산)": "깐마늘", "풋고추": r["품종"].split("(")[0]}.get(r["품목"], name)
        if name not in best or r["날"] > best[name]["날"]:
            best[name] = r
    return sorted((((r["지금"] / r[k] - 1) * 100, n, r) for n, r in best.items()), key=lambda x: x[:2])


def group(q, d, today):
    """「요즘 싼 과일」 「이번 달에 많이 오른 채소」. 품목마다 하나씩 뽑아 앞 값과 비교한다."""
    w = re.search(WIDE, q)[0]
    kind = "과일" if w == "과일" else "채소" if w in ("채소", "야채") else "생선" if w in ("생선", "수산물", "해산물") else "고기" if w == "고기" else ""
    k, word = ("주", "일주일") if re.search(r"일주일|한\s*주|(?:이번|지난)\s*주", q) else ("달", "한 달") if re.search(r"한\s*달|(?:이번|지난)\s*달", q) else ("해", "1년")
    s = ranked(d, kind, k)
    if len(s) < 3:
        return None
    dear = re.search(r"비[싸싼쌌]|오른|올[랐라]|뛴", q) and not re.search(r"(?<!비)(?<!비 )싼|내[린렸]|떨어", q)
    s = s[::-1] if dear else s
    top = [x for x in s if (x[0] > .05 if dear else x[0] < -.05)][:5]
    what = w if kind else "먹거리"
    if not top:
        return {"됨": True, "답": f"{word} 전보다 {'오른' if dear else '내린'} {what}{'가' if (ord(what[-1]) - 0xAC00) % 28 == 0 else '이'} 없습니다.", "읽은 뜻": f"{what} 가격", "메모": [f"출처: {CREDIT['농']}"], "줄": [], "그래프": [], "예시": ASKS}
    show = lambda x: f"{x[1]}({unit_of(x[2]['단위'])}에 {x[2]['지금']:,}원, {abs(x[0]):.0f}% {'오름' if dear else '내림'})"  # noqa: E731
    text = f"{word} 전보다 값이 가장 많이 {'오른' if dear else '내린'} {eun(what)} {show(top[0])}입니다. " + (f"그다음은 {', '.join(show(x) for x in top[1:4])}입니다. " if len(top) > 1 else "")
    text += f"{what} {len(s)}가지를 {word} 전 같은 품종의 값과 비교했습니다. {md(max(r['날'] for _, _, r in s), today)} 전국 소매점 평균 가격입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{word} 전보다 {'비싸진' if dear else '싸진'} {what}", "메모": [f"출처: {', '.join(dict.fromkeys(CREDIT[r['곳']] for _, _, r in s))}"],
            "줄": _table(["먹거리", "단위", "지금", f"{word} 전", "바뀜"], [(n, r["단위"], f"{r['지금']:,}원", f"{r[k]:,}원", f"{g:+.1f}%") for g, n, r in s[:30]]), "그래프": [_bar(f"{word} 전보다 바뀐 비율", "%", [(n, round(g, 1)) for g, n, _ in top])], "예시": [f"{top[0][1]} 얼마야?", *ASKS[:2]]}


PLAIN = re.compile(rf"(?:국산\s*|국내산\s*|한우\s*)?(?:{'|'.join(p for p, *_ in ITEMS)})\s*(?P<양>(?:한|두|세|네|다섯|열|반|\d+(?:\.\d+)?)\s*(?:개|알|마리|포기|근|판|kg|키로(?:그램)?|킬로(?:그램)?|g|그램|리터|L|단|박스|상자|봉지|망|통|손))\s*[?.!]*")


def priced(q):
    """「계란 30개」 「배추 한 포기」처럼 품목과 양만 적은 것은 값을 물은 것이다."""
    q = " ".join(q.split())
    return f"{q.rstrip('?!. ')} 얼마" if PLAIN.fullmatch(q) else q


def reply(q, data, today):
    q = re.sub(r"(?<=\d)\s*(?:키로|킬로)(?:그램)?(?![가-힣])", "kg", priced(q))
    if data.live is None or re.search(NOT, q) or re.search(r"(?:제일|가장)\s*(?:쌌|비쌌)[^?]*(?:달(?!라)|때)|언제[^?]*(?:제일|가장)\s*(?:쌌|비쌌)", q):  # 지난 때를 고르는 것은 prices.py가 달마다의 지수로 답한다
        return None
    wide = re.search(r"장바구니", q) and not re.search(LONG, q)
    near = re.search(r"일주일|한\s*주|(?:이번|지난)\s*[주달]|한\s*달", q)
    some = not wide and re.search(WIDE, q) and re.search(r"(?<![가-힣])(?:싼|싸진|저렴한|내린|떨어진)|비싼|비싸진|오른|(?:값|가격)\s*(?:어때|어떻)|뭐가\s*(?:싸|비싸)", q) and not re.search(LONG, q) and (near or not re.search(r"제일|가장|젤|순위|많이|상위", q) or re.search(r"(?<![가-힣])(?:싼|저렴한)|비싼", q))
    hits = []
    if not wide and not some:
        if not re.search(CUE, q) or re.search(LONG, q):
            return None
        rest = q
        for pat, src, item, kind, name in FIND:
            if m := pat.search(rest):
                hits.append((m.start(), src, item, kind, name))
                rest = rest[:m.start()] + " " * (m.end() - m.start()) + rest[m.end():]
        if not hits:
            return None
    d = data.live.get(SHEET)
    if not d:
        return None if hits else _no(WAIT)
    if wide:
        return basket(d, today)
    if some:
        return group(q, d, today)
    all_ = rows(d)
    got = [(name, g) for _, _, item, kind, name in sorted(hits) if (g := pick(all_, item, kind))]
    if not got:  # 철이 지나 조사하지 않는 것은 물가지수로 넘긴다
        return None
    front = NOT_AHEAD if re.search(r"내일|모레|다음\s*(?:주|달|해)|내년|앞으로|전망|예상|예측|오를까|내릴까|떨어질까", q) else ""
    if len(got) == 1:
        return one(q, d, all_, got[0][1], got[0][0], front, today, data)
    got = got[:6]
    text = " ".join(f"{eun(n)} {unit_of(g[0]['단위'])}에 {g[0]['지금']:,}원" + (f"으로, {against('1년 전', y['지금'], y['해'])}습니다." if (y := then(g, "해")) else "입니다.") for n, g in got)
    up = sorted(((y["지금"] / y["해"] - 1) * 100, n) for n, g in got if (y := then(g, "해")))
    if len(up) == len(got) and re.search(r"(?:뭐|어느\s*(?:게|것|쪽)|무엇|어떤\s*게)\S*\s*(?:더|많이|제일|가장)", q) and re.search(r"올[랐라]|오른|내[렸려린]|떨어|비싸[졌진]|싸[졌진]", q) and abs(up[-1][0] - up[0][0]) >= .1:  # 「사과랑 배 중에 뭐가 더 올랐어」
        fell = bool(re.search(r"내[렸려린]|떨어|(?<!비)싸[졌진]", q))
        (v, n), ga = up[0] if fell else up[-1], lambda w: f"{w}{'이' if (ord(w[-1]) - 0xAC00) % 28 else '가'}"  # noqa: E731
        front += (f"1년 사이 {ga(n)} 더 많이 {'내렸' if fell else '올랐'}습니다. " if (v < 0) == fell else f"1년 사이 {'둘 다' if len(got) == 2 else '모두'} {'올랐' if fell else '내렸'}고, {ga(n)} 덜 {'올랐' if fell else '내렸'}습니다. ")
    return {"됨": True, "답": f"{front}{text} {md(got[0][1][0]['날'], today)} 전국 소매점 평균 가격입니다.", "읽은 뜻": f"{', '.join(n for n, _ in got)}의 지금 가격", "메모": [f"출처: {', '.join(dict.fromkeys(CREDIT[g[0]['곳']] for _, g in got))}"],
            "줄": _table(["먹거리", "단위", "지금", "한 달 전", "1년 전"], [(n, g[0]["단위"], *(f"{r[k]:,}원" if (r := then(g, k)) else "-" for k in ("지금", "달", "해"))) for n, g in got]), "그래프": [], "예시": ASKS[:3]}
