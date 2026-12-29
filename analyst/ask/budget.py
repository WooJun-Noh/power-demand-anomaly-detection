"""「부평구 예산 얼마야?」 「재정자립도가 가장 높은 시는?」처럼 시도와 시군구의 살림을 묻는 질문에 답한다.

숫자는 facts/budget.py가 지방재정365에서 받아 줄인 analyst/history/budget.json에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
모두 해가 시작되기 전에 짠 본예산(당초예산)이고, 총액은 일반회계와 특별회계를 더한 것이다. 시 · 도의 것은 시청 · 도청이 직접 쓰는 예산이라 구와 군의 것과 더하면 보조금이 두 번 셈해진다.
예산이 알맞은지, 잘 쓰는지는 말하지 않는다.
"""

import json
import re

from .data import HISTORY
from .facts import WAIT, asked, out
from .money import _bar, _ga, _no, _table
from .town import GWANGJU, eun

SHEET = "analyst/history/budget.json"
CREDIT = "지방재정365 세출예산과 재정자립도(본예산), 행정안전부"
ASKS = ["부평구 예산 얼마야?", "재정자립도가 가장 높은 시는?", "인천에서 예산이 가장 많은 구는?", "1인당 예산이 가장 많은 군은?"]

MONEY = r"예산(?![군읍])|재정\s*(?:자립|자주|규모|상태|상황|여건|력)|재정(?:이|은)\s*(?:제일\s*|가장\s*)?(?:좋|튼튼|나쁘|어려|탄탄|열악)|자립도|자주도|(?<![사공])(?:복지|교육|문화|환경|보건|교통|행정|안전)비(?=[\s는은이가를]|$)|(?:행사|축제)\S*\s*(?:비용|경비|돈|비)(?=[\s는은이가를에]|$)|(?:축제|행사)에\s*(?:쓰는|쓴|들인|드는)|(?:지자체|지방\s*자치\s*단체|지방\s*정부)\S*\s*(?:빚|부채|채무|살림)|(?:시|군|구|도|서울|인천|부산|대구|대전|광주|울산|세종|제주|경기|강원|충북|충남|전북|전남|경북|경남)(?:청)?(?:의|이|는|은|가)?\s*(?:(?:진|지고\s*있는)\s*)?(?:빚|채무|살림\s*(?:규모|살이))|(?<!가계)(?<!가구)(?:빚|채무|부채)[^?]*(?:시도|시군구|지자체|(?:많은|적은|없는|큰)\s*(?:시|군|구|도시)(?=[은는이가\s?]|$))"
NOT = (r"\d\s*(?:억|천만|백만|만)\s*(?:원)?\s*(?:의\s*|짜리\s*)?예산|예산\s*(?:은|이|을|를|으로|으론|:)?\s*(?:약|한|대략)?\s*\d[\d,.]*\s*(?:억|천|백|만)|내\s*예산|예산\s*(?:에|안에|내에)\s*(?:맞|서|살)|(?:여행|결혼|이사|신혼|창업|인테리어|촬영|제작)\S*\s*예산|집값|아파트|전세|월세|매매|주가|가구\S*\s*(?:빚|부채)|가계|개인|"
       r"(?<![가-힣])예산(?:군|읍|역|시장)?(?:은|는|에|에서|의)?\s*(?:인구|날씨|기온|비\s|눈\s|춥|추워|더워|집값|카페|병원|응급실|주유소|미세먼지|휘발유|기름|사람|살기|맛집)")
WHOLE = r"(?:우리\s*나라|대한민국|국가|정부|중앙\s*정부|나라|국방|전국|부처|교육부|국토부|보건복지부|복지부|환경부|산업부|기후부)\S*\s*(?:\S+\s*)?(?:예산|빚|부채|채무|재정)"
FIELD = [  # (질문의 말, 분야, 부르는 이름, 덧붙일 말)
    (r"복지|노인|보육|기초\s*연금", "사회복지", "사회복지", "기초연금, 보육료, 생계급여처럼 법으로 정해져 나라와 시·도가 함께 대는 돈이 대부분이라, 구나 시가 마음대로 늘리고 줄인 것은 아닙니다."),
    (r"교육|학교", "교육", "교육", "학교를 운영하는 돈은 시·도 교육청이 따로 쓰고, 여기에는 들어 있지 않습니다."),
    (r"문화|관광|체육|도서관|예술", "문화및관광", "문화와 관광", "체육 시설과 도서관도 들어 있습니다."), (r"환경|쓰레기|청소|상하수도|상수도|하수도", "환경", "환경", "쓰레기 처리와 상하수도가 들어 있습니다."),
    (r"보건|방역|건강", "보건", "보건", ""), (r"농업|농림|농사|농촌|어업|수산|축산|농민", "농림해양수산", "농림과 해양수산", ""), (r"산업|중소\s*기업|기업|에너지|소상공인|상권", "산업·중소기업및에너지", "산업과 중소기업, 에너지", ""),
    (r"교통|도로|버스|지하철|주차", "교통및물류", "교통과 물류", ""), (r"지역\s*개발|도시\s*개발|재개발|국토|개발", "국토및지역개발", "국토와 지역개발", ""), (r"안전|소방|재난", "공공질서및안전", "안전", ""),
    (r"행정|의회", "일반공공행정", "일반행정", ""), (r"과학", "과학기술", "과학기술", ""), (r"예비비", "예비비", "예비비", ""), (r"인건비|공무원\s*(?:월급|급여)", "기타", "직원 인건비와 사무실 운영비", ""),
]
PLAIN = {f: n for _, f, n, _ in FIELD}
FESTA = r"축제|행사"
DEBT = r"빚|채무|부채"
OWN = r"자립|재정(?:이|은)\s*(?:제일\s*|가장\s*)?(?:좋|튼튼|나쁘|어려|탄탄|열악)|재정\s*(?:상태|상황|여건|력)"
FREE = r"자주도|재정\s*자주"
HEAD = r"(?:1|한)\s*(?:인|사람|명)\s*(?:당|에|앞|마다|에게)|일인당|주민\s*(?:수|한|1|당)|인구\s*(?:당|에\s*비해|대비)"
RANK = r"가장|제일|젤|순위|상위|하위|1위|꼴찌|(?:많|높|적|낮|좋|나쁜|튼튼)\S*\s*(?:구|시|군|도시|곳|데|지역|동네|시도|시군구|지자체)(?=[은는이가을의\s?.!]|$)|없는\s*(?:구|시|군|곳|데|도시|지자체|시도|시군구)"
LOW = r"없는|적은|적게|낮은|꼴찌|하위|최하위|최저|나쁜|나쁘|어려운|열악|작은|줄어든|줄은|준\s"
GROW = r"늘어난|늘은|는\s*(?:구|시|군|곳)|늘린|증가|불어난|줄어든|줄은|줄인|감소|깎"
SPLIT = {"제물포구": ["인천 중구", "인천 동구"], "영종구": ["인천 중구"], "서해구": ["인천 서구"], "검단구": ["인천 서구"]}
SPLIT_SAY = "인천의 중구와 동구, 서구는 2026년 7월에 제물포구, 영종구, 서해구, 검단구로 바뀌었습니다. 2026년 본예산은 그 전에 짠 것이라 옛 구의 값으로 답합니다. "
OLD = re.compile(r"인천\S*\s*(중구|동구|서구)")
CITY = {"경기": "경기도", "강원": "강원도", **{k: k for k in ("충북", "충남", "전북", "전남", "경북", "경남")}, "제주": "제주도"}
KIND = {"구": "구", "시": "시", "군": "군", "시도": "시도"}


def load():
    """저장소가 옆에 있으면(미리 셈할 때와 시험할 때) 그 파일을 바로 읽는다. 화면에는 없어 물을 때 받는다."""
    path = HISTORY / "budget.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def show(k):
    return k if " " in k else CITY.get(k, k + "시")


def won(v):
    """백만 원을 읽기 쉽게."""
    n = round(v / 100)  # 억 원
    if n >= 10000:
        return f"{n // 10000}조" + (f" {n % 10000:,}억" if n % 10000 else "") + " 원"
    return f"{n:,}억 원" if n >= 100 else f"{v / 100:.1f}억 원".replace(".0억", "억") if v >= 100 else f"{v:,.0f}백만 원" if v else "0원"


def head(v):
    """천 원을 「254만 7천 원」으로."""
    man, rest = divmod(round(v), 10)
    return f"{man:,}만" + (f" {rest}천" if rest else "") + " 원"


def kind(k):
    return "시도" if " " not in k else k[-1]


def spots(town, q):
    """질문이 말한 곳들의 이름표. (목록, 앞에 밝힐 말). 이름이 여럿이라 모르면 None."""
    q = re.sub(r"(?<![가-힣])예산(?![군읍])|(?<=[가-힣])예산(?![군읍가-힣])", " ", q)  # 충남 예산군과 헷갈리지 않게
    if m := OLD.search(q):
        rest = [k for k in (spots(town, OLD.sub(" ", q)) or ([], ""))[0]]
        return [f"인천 {m[1]}", *rest], SPLIT_SAY
    got = asked(town, q)
    if got is None:
        return None
    names, front = [], ""
    for label, level, rows in got:
        t = town.t.loc[sorted(rows)]
        side, gu = t["시도"].iloc[0], t["시군구"].iloc[0]
        if level == "시도":
            if t["시도"].nunique() > 1:
                names += list(t["시도"].replace("전남광주", "전남").unique())
            else:
                names += ["광주", "전남"] if label == "전남광주" else [label if label in ("광주", "전남") else side]
            continue
        if side == "세종":
            names.append("세종")
            continue
        if side == "제주" and gu:
            names.append("제주")
            front = "제주시와 서귀포시는 예산을 따로 짜지 않고 제주도의 예산에 들어 있어, 제주도의 값으로 답합니다. "
            continue
        if side == "인천" and gu in SPLIT:
            names += SPLIT[gu]
            front = SPLIT_SAY
        else:
            names.append(f"{('광주' if gu in GWANGJU else '전남') if side == '전남광주' else side} {gu.split()[0]}")
        if level == "동":
            front = f"예산은 구와 시, 군까지만 있어 {names[-1]}의 값으로 답합니다. " + front
        elif " " in gu and len(t["시군구"].unique()) == 1:
            front = f"예산은 시 전체의 것만 있어 {names[-1]}의 값으로 답합니다. " + front
    return list(dict.fromkeys(names)), front


def which_year(q, d, today):
    """(해의 자리, 앞에 밝힐 말)."""
    last = d["해"][-1]
    m = re.search(r"(20\d\d)\s*년?", q)
    y = int(m[1]) if m else today.year + (1 if "내년" in q else -2 if "재작년" in q else -1 if re.search(r"작년|지난해", q) and not re.search(r"(?:작년|지난해)\s*(?:보다|대비|에\s*비|이랑|과|와)", q) else 0)
    if y > last:
        return len(d["해"]) - 1, f"{y}년 예산은 아직 자료에 없어 {last}년 것으로 답합니다. " if m or "내년" in q or today.year > last else ""
    if y < d["해"][0]:
        return 0, f"자료가 {d['해'][0]}년부터 있어 {d['해'][0]}년 것으로 답합니다. "
    return d["해"].index(y), ""


class Sheet:
    def __init__(self, d):
        self.d, self.at, self.years = d, d["곳"], d["해"]

    def total(self, k, n=-1):
        return self.at[k][0][n]

    def part(self, k, field, y):
        v = self.at[k][4].get(str(y))
        return None if v is None else v[self.d["칸"].index(field)]

    def value(self, what, k, n):
        """(줄 세울 값, 글로 쓴 값). 그해 것이 없으면 None."""
        x, y = self.at[k], self.years[n]
        last = n in (-1, len(self.years) - 1)
        if what == "총":
            return x[0][n], won(x[0][n])
        if what == "자립":
            return x[1][n], f"{x[1][n]:.1f}%"
        if what == "축제":
            return x[3][n], won(x[3][n])
        if what == "늘":
            r = (x[0][n] / x[0][n - 1] - 1) * 100
            return r, f"{r:+.1f}%"
        if what == "길게":
            r = (x[0][n] / x[0][0] - 1) * 100
            return r, f"{r:+.0f}%"
        if what in ("자주", "인당", "빚", "빚몫"):
            i = {"빚몫": 5, "빚": 6, "자주": 7, "인당": 8}[what]
            return (x[i], {"빚몫": f"{x[5]:.1f}%", "빚": won(x[6]), "자주": f"{x[7]:.1f}%", "인당": head(x[8])}[what]) if last else None
        v, share = self.part(k, what.removesuffix("몫"), y), what.endswith("몫")  # 분야
        return None if v is None else (v / x[0][n] * 100, f"{v / x[0][n] * 100:.1f}%") if share else (v, won(v))


NAME = {"총": "예산", "자립": "재정자립도", "축제": "행사와 축제에 쓰는 돈", "늘": "한 해 사이 늘어난 비율", "길게": "", "자주": "재정자주도", "인당": "주민 한 사람에게 돌아가는 예산", "빚": "빚", "빚몫": "예산에 견준 빚"}
SELF = "재정자립도는 스스로 거두는 돈(지방세와 세외수입)이 일반회계 예산에서 차지하는 비율이고, 나머지는 나라와 시·도가 보태 줍니다."
FIRST = "해가 시작되기 전에 짠 것이라 추가경정예산으로 늘어난 돈은 들어 있지 않습니다."


def name_of(what):
    return NAME[what] if what in NAME else (f"예산에서 {PLAIN[what[:-1]]}의 비중" if what.endswith("몫") else f"{PLAIN[what]} 예산")


def note(what, y, where=()):
    """값의 뜻을 밝히는 말."""
    out_ = {"자립": SELF + (" 2014년에 바뀐 계산법으로 낸 값이라, 옛 방식을 쓴 뉴스의 값보다 낮습니다."), "자주": "재정자주도는 어디에 쓸지 스스로 정할 수 있는 돈이 일반회계 예산에서 차지하는 비율입니다.", "인당": "일반회계 예산을 주민 수로 나눈 값입니다." + ("" if where and all(k[-1] != "군" for k in where) else " 사람이 적은 군은 도로나 행정처럼 꼭 드는 돈을 적은 사람이 나누므로 크게 나옵니다."),
            "빚": "2025년 결산의 빚입니다. 지방공기업의 빚은 들어 있지 않습니다.", "빚몫": "2025년 결산의 빚을 예산으로 나눈 값입니다. 지방공기업의 빚은 들어 있지 않습니다.", "축제": "행사와 축제를 여는 데 바로 드는 돈만 셌고, 본예산에 잡힌 것입니다."}.get(what, "일반회계와 특별회계를 더한 본예산입니다. " + FIRST)
    if what.removesuffix("몫") in PLAIN:
        out_ = " ".join(x for x in (next(n for _, f, _, n in FIELD if f == what.removesuffix("몫")), "본예산이라 추가경정예산으로 늘어난 돈은 들어 있지 않습니다.") if x)
    if any(" " not in k for k in where) and what not in ("자립", "자주", "빚", "빚몫"):
        out_ += " 시·도의 값은 시청과 도청이 직접 쓰는 예산이고, 구와 시, 군의 예산은 따로입니다."
    return out_


def subject(q):
    """무엇을 묻나."""
    if re.search(FREE, q):
        return "자주"
    if re.search(OWN, q):
        return "자립"
    if re.search(DEBT, q):
        return "빚몫" if re.search(r"비율|대비|견|비해|비중", q) else "빚"
    if re.search(FESTA, q):
        return "축제"
    share = bool(re.search(r"비중|비율|몇\s*(?:%|퍼센트|프로)|차지", q))
    for pat, f, _, _ in FIELD:
        if re.search(pat, q):
            return f + ("몫" if share else "")
    return "인당" if re.search(HEAD, q) else "총"


def rank(q, s, what, where, n, front):
    low = bool(re.search(LOW, q))
    y = s.years[n]
    if what in ("총",) and re.search(GROW, q):
        what = "길게" if re.search(r"\d+\s*년\s*(?:사이|동안|간)|그동안|10년|오래|해마다|꾸준", q) else "늘"
    if what not in ("총", "자립", "축제", "늘", "길게") and s.value(what, "서울", n) is None:
        n, y = len(s.years) - 1, s.years[-1]
        front += f"이 값은 {y}년 것만 있습니다. " if what in ("자주", "인당") else ""
    side = [k for k in where if " " not in k]
    m = re.search(r"(시군구|시도|광역|자치구|구|군|시|도)(?=[은는이가을의\s?.!]|$)(?!\s*(?:예산|재정))", re.sub(r"도시", "시", re.sub("|".join(map(re.escape, [*side, "우리나라"])) + r"(?:시|도)?(?=[에\s의])|자립도|자주도|제일도", " ", q)))
    want = m[1] if m else ""
    if side:  # 「인천에서」. 군이 섞인 곳도 함께 본다
        pool = [k for k in s.at if any(k.startswith(x + " ") for x in side)]
        only = [k for k in pool if want in ("군", "시") and kind(k) == want]
        pool, word = only or pool, f"{'와 '.join(side)}에서 "
        group = "구와 군" if {kind(k) for k in pool} == {"구", "군"} else "시와 군" if {kind(k) for k in pool} == {"시", "군"} else kind(pool[0]) if pool else ""
        if not pool:
            return _no(f"{show(side[0])}에는 구나 군이 따로 없습니다. {show(side[0])}의 예산은 답할 수 있습니다.") | {"예시": [f"{show(side[0])} 예산 얼마야?"]}
    else:
        k_ = {"시도": "시도", "광역": "시도", "도": "시도", "구": "구", "자치구": "구", "군": "군", "시": "시"}.get(want)
        pool, word = [k for k in s.at if (kind(k) == k_ if k_ else " " in k)], ""
        group = {"구": "구", "군": "군", "시": "시", "시도": "시·도"}.get(k_, "시·군·구")
    v = sorted(((k, *s.value(what, k, n)) for k in pool), key=lambda r: r[1], reverse=not low)
    if what in ("늘", "길게") and low and v[0][1] >= 0:
        low = True
    top, label = v[0], name_of(what)
    near = (lambda k: k.split()[-1]) if side else show
    span = f"{s.years[0]}년보다 " if what == "길게" else f"{y - 1}년보다 " if what == "늘" else ""
    if what in ("늘", "길게"):
        text = f"{word}{y}년 예산이 {span}가장 많이 {'줄어든' if low and top[1] < 0 else '적게 늘어난' if low else '늘어난'} {group}{'은' if group.endswith('군') and '와' in group or group == '군' else '는'} {near(top[0])}입니다({top[2]}). ".replace("가장 많이 적게", "가장 적게")
    else:
        high = what in ("자립", "자주", "빚몫") or what.endswith("몫")
        day = "2025년 결산으로 " if what in ("빚", "빚몫") else f"{y}년 "
        text = f"{word}{day}{_ga(label)} 가장 {('낮은' if low else '높은') if high else ('적은' if low else '많은')} {group}{'은' if group == '군' or group.endswith('군') and group != '시·군·구' else '는'} {near(top[0])}입니다({top[2]}). "
        if what in ("빚", "빚몫") and low and top[1] == 0:
            free = [r[0] for r in v if r[1] == 0]
            text = f"{word}2025년 결산으로 빚이 하나도 없는 {group}가 {len(free)}곳입니다. ".replace("군가", "군이")
    if not text.endswith("곳입니다. "):
        text += f"그다음은 {', '.join(f'{near(k)}({w})' for k, _, w in v[1:4])}입니다. " if len(v) > 1 else ""
    text += f"{group} {len(v)}곳을 비교했습니다. " + (f"가장 {'높은' if low else '낮은'} 곳은 {near(v[-1][0])}({v[-1][2]})입니다. " if what in ("자립", "자주") else "")
    unit = "%" if what in ("자립", "자주", "빚몫", "늘", "길게") or what.endswith("몫") else "만 원" if what == "인당" else "억 원"
    size = {"만 원": lambda x: round(x / 10, 1), "억 원": lambda x: round(x / 100, 1 if x < 1e4 else None)}.get(unit, lambda x: round(x, 1))
    title = (label or f"{y}년까지 늘어난 비율").strip()
    more = [] if what == "총" else [("예산", lambda k: won(s.total(k, n)))]
    lines = _table(["곳", {"늘": "늘어난 비율", "길게": "늘어난 비율", "인당": "한 사람에", "축제": "행사·축제"}.get(what, title.replace("예산에서 ", "")), *(h for h, _ in more)], [(show(k), w, *(f(k) for _, f in more)) for k, _, w in v[:30]])
    old = " " + SPLIT_SAY if any(k in ("인천 중구", "인천 동구", "인천 서구") for k, *_ in v[:4]) else ""
    return out(front + text + note(what if what not in ("늘", "길게") else "총", y, [k for k, *_ in v[:1]]) + old, f"{word}{y}년 {title} 순위".strip(), CREDIT, lines, [_bar(title, unit, [(show(k).split()[-1] if side or len({x[0].split()[-1] for x in v[:10]}) == len(v[:10]) else show(k), size(x)) for k, x, _ in v[:10]])], [a for a in ASKS if a.split()[0] not in q][:3])


def level(s, what, k, n):
    """같은 갈래(구 · 시 · 군)에서 어디쯤인지 한 문장."""
    pool = [x for x in s.at if kind(x) == kind(k)]
    v = sorted((s.value(what, x, n)[0] for x in pool), reverse=True)
    me, avg = s.value(what, k, n)[0], sum(v) / len(v)
    word = {"시도": "시·도"}.get(kind(k), kind(k))
    say = f"{avg:.1f}%" if what in ("자립", "자주", "빚몫") or what.endswith("몫") else head(avg) if what == "인당" else won(avg)
    more = "높고" if what in ("자립", "자주") or what.endswith("몫") else "많고"
    if me < avg:
        more = {"높고": "낮고", "많고": "적고"}[more]
    nth, word_ = v.index(me) + 1, "높" if more in ("높고", "낮고") else "많"
    return f"전국의 {word} {len(v)}곳 평균({say})보다 {more}, " + (f"{len(v)}곳 가운데 가장 {word_}습니다. " if nth == 1 else f"{word_}은 순서로 {nth}번째입니다. ")


def spend(s, k, y):
    return sorted(((f, v) for f, v in zip(s.d["칸"], s.at[k][4][str(y)]) if v), key=lambda r: -r[1])


def year_line(title, unit, s, names, get):
    if unit == "억 원" and max(get(k, i) for k in names for i in range(len(s.years))) >= 1e4:
        unit, small = "조 원", get
        get = lambda k, i: round(small(k, i) / 1e4, 2)  # noqa: E731
    return {"꼴": "선", "제목": title, "단위": unit, "x": [f"{y}-01-01" for y in s.years], "값": [{"이름": show(k), "y": [get(k, i) for i in range(len(s.years))]} for k in names]}


def one(q, s, what, k, n, front):
    y, name, last = s.years[n], show(k), len(s.years) - 1
    trend = bool(re.search(r"늘|줄|추이|추세|변화|변했|올랐|내렸|해마다|매년|흐름|증가|감소", q))
    asks = [f"{name.split()[-1] if name.split()[-1] not in ('중구', '동구', '서구', '남구', '북구', '강서구', '고성군') else name} {w}" for w in ("재정자립도는?", "복지 예산 얼마야?", "예산 얼마야?")]
    if what == "총":
        t = s.at[k][0]
        text = f"{name}의 {y}년 예산은 {won(t[n])}입니다. "
        if n:
            r = (t[n] / t[n - 1] - 1) * 100
            text += f"{y - 1}년({won(t[n - 1])})보다 {abs(r):.1f}% {'늘었고' if r > 0 else '줄었고'}, " if abs(r) >= .05 else f"{y - 1}년과 거의 같고, "
            text += f"{s.years[0]}년({won(t[0])})의 {t[n] / t[0]:.1f}배입니다. " if n > 1 else f"자료가 있는 첫 해는 {s.years[0]}년입니다. "
            if trend:
                down = [str(s.years[i]) for i in range(1, len(t)) if t[i] < t[i - 1]]
                text += f"줄어든 해는 {', '.join(down)}년뿐입니다. " if 0 < len(down) <= 3 else f"{s.years[0]}년부터 한 해도 줄지 않았습니다. " if not down else ""
        lines, charts = _table(["해", "예산", "한 해 전보다"], [(f"{a}년", won(t[i]), f"{(t[i] / t[i - 1] - 1) * 100:+.1f}%" if i else "-") for i, a in reversed(list(enumerate(s.years)))]), [year_line(f"{name} 예산", "억 원", s, [k], lambda k, i: round(s.at[k][0][i] / 100))]
        if str(y) in s.at[k][4]:
            p = [(f, v) for f, v in spend(s, k, y) if f != "기타"]
            text += f"가장 많이 쓰는 곳은 {PLAIN[p[0][0]]}({won(p[0][1])}, {p[0][1] / t[n] * 100:.1f}%)이고, 그다음은 {PLAIN[p[1][0]]}({p[1][1] / t[n] * 100:.1f}%)입니다. "
            all_ = spend(s, k, y)
            lines += [""] + _table(["쓰는 곳", "예산", "비중"], [(PLAIN[f], won(v), f"{v / t[n] * 100:.1f}%") for f, v in all_])
            charts.append(_bar(f"{name} {y}년 예산을 쓰는 곳", "억 원", [({"기타": "인건비·운영비", "산업·중소기업및에너지": "산업", "농림해양수산": "농림·수산", "국토및지역개발": "지역개발"}.get(f, PLAIN[f].split("과 ")[0].split("와 ")[0]), round(v / 100)) for f, v in all_[:8]]))
        if n == last:
            text += f"주민 한 사람에 {head(s.at[k][8])}꼴입니다(특별회계는 빼고). "
        return out(front + text + note("총", y, [k]), f"{name} {y}년 예산", CREDIT, lines, charts, asks[:2] + [ASKS[2]])
    if what in ("자립", "축제"):
        v = s.at[k][1 if what == "자립" else 3]
        text = f"{name}의 {y}년 {_un(name_of(what))} {s.value(what, k, n)[1]}입니다. " + level(s, what, k, n)
        if n and what == "자립":
            d = round(v[n] - v[0], 1)
            text += f"{s.years[0]}년({v[0]:.1f}%)보다 {abs(d):.1f}%p {'올랐습니다' if d > 0 else '내렸습니다'}. " if d else f"{s.years[0]}년과 같습니다. "
        elif n:
            text += f"{y - 1}년({won(v[n - 1])})보다 {'늘었습니다' if v[n] > v[n - 1] else '줄었습니다' if v[n] < v[n - 1] else '늘거나 줄지 않았습니다'}. " + (f"예산의 {v[n] / s.at[k][0][n] * 100:.2f}%입니다. " if v[n] else "")
        if what == "자립" and n == last:
            text += f"쓸 곳을 스스로 정할 수 있는 돈까지 더한 재정자주도는 {s.at[k][7]:.1f}%입니다. "
        lines = _table(["해", NAME[what] if what == "자립" else "행사·축제"], [(f"{a}년", s.value(what, k, i)[1]) for i, a in reversed(list(enumerate(s.years)))])
        return out(front + text + note(what, y, [k]), f"{name} {y}년 {NAME[what]}", CREDIT, lines, [year_line(f"{name} {NAME[what]}", "%" if what == "자립" else "억 원", s, [k], lambda k, i: v[i] if what == "자립" else round(v[i] / 100, 1))], [asks[2], asks[1], ASKS[1]])
    if s.value(what, k, n) is None:
        years = "2021년과 2025년, 2026년" if what.removesuffix("몫") in PLAIN else f"{s.years[-1]}년"
        front += f"이 값은 {years} 것만 있어 {s.years[-1]}년 것으로 답합니다. "
        n, y = last, s.years[-1]
    if what in ("빚", "빚몫"):
        rate, owe = s.at[k][5], s.at[k][6]
        text = f"{name}의 빚은 2025년 결산으로 {won(owe)}이고, 예산의 {rate:.1f}%입니다. " + level(s, "빚몫", k, last) if owe else f"{name}{'은' if name[-1] == '군' else '는'} 2025년 결산으로 빚이 없습니다. "
        return out(front + text + note("빚", y, []), f"{name}의 빚", CREDIT, [], [], [asks[2], asks[0], "빚이 가장 많은 시도는?"])
    if what in ("자주", "인당"):
        text = f"{name}의 {y}년 {_un(name_of(what))} {s.value(what, k, n)[1]}입니다. " + level(s, what, k, n)
        return out(front + text + note(what, y, [k]), f"{name} {name_of(what)}", CREDIT, [], [], [asks[2], asks[0], ASKS[3]])
    field = what.removesuffix("몫")
    v, t = s.part(k, field, y), s.at[k][0][n]
    label = PLAIN[field]
    text = f"{name}의 {y}년 {label} 예산은 {won(v)}으로, 전체 예산({won(t)})의 {v / t * 100:.1f}%입니다. " if v else f"{name}의 {y}년 예산에는 {label}에 쓰는 돈이 따로 잡혀 있지 않습니다. "
    had = [a for a in (2025, 2021) if a < y]
    gone = [(a, b, (v / b - 1) * 100) for a in had if (b := s.part(k, field, a)) and v]
    for i, (a, b, r) in enumerate(gone):
        joined = i + 1 < len(gone) and (gone[i + 1][2] > 0) == (r > 0)
        text += f"{a}년({won(b)})보다 {abs(r):.1f}%" + (", " if joined else f" {'늘었습니다' if r > 0 else '줄었습니다'}. ")
    text += level(s, field + "몫", k, n).replace("전국의", "예산에서 차지하는 비중은 전국의", 1) if v else ""
    all_ = spend(s, k, y)
    fair = "이 돈이 알맞은지는 자료로 판단할 수 없고, 다른 곳과 비교만 할 수 있습니다. " if re.search(r"적절|적당|충분|부족|알맞|괜찮", q) else ""
    return out(front + text + fair + note(field, y, []), f"{name} {y}년 {label} 예산", CREDIT, _table(["쓰는 곳", f"{y}년", "비중", "2021년"], [(PLAIN[f], won(x), f"{x / t * 100:.1f}%", won(s.part(k, f, 2021))) for f, x in all_]),
               [_bar(f"{name} {label} 예산", "억 원", [(f"{a}년", round(s.part(k, field, a) / 100)) for a in (2021, 2025, 2026)])], [asks[2], asks[0], f"{'복지' if field == '사회복지' else label.split('와 ')[0].split('과 ')[0]} 예산이 가장 많은 구는?"])


def _un(w):
    return eun(w)


def versus(q, s, what, names, n, front):
    y, last = s.years[n], len(s.years) - 1
    if s.value(what, names[0], n) is None:
        n, y = last, s.years[-1]
        front += f"{y}년 것으로 답합니다. "
    names = names[:5]
    v = sorted(((k, *s.value(what, k, n)) for k in names), key=lambda r: -r[1])
    high = what in ("자립", "자주", "빚몫") or what.endswith("몫")
    label = name_of(what)
    if v[0][2] == v[1][2]:
        text = f"{y}년 {_un(label)} {show(v[0][0])}과 {show(v[1][0])}이 {v[0][2]}로 같습니다. "
    else:
        text = f"{'2025년 결산으로' if what in ('빚', '빚몫') else f'{y}년'} {_un(label)} {_ga(show(v[0][0]))} {'더' if len(v) == 2 else '가장'} {'높습니다' if high else '많습니다'}. " + ", ".join(f"{_un(show(k))} {w}" for k, _, w in v) + "입니다. "
    if what == "총":
        a = sorted(names, key=lambda k: -s.at[k][8])
        text += f"주민 한 사람으로 나누면 {', '.join(f'{_un(show(k))} {head(s.at[k][8])}' for k in a)}입니다(일반회계만). " if n == last else ""
        text += f"재정자립도는 {', '.join(f'{_ga(show(k))} {s.at[k][1][n]:.1f}%' for k in names)}입니다. "
    if len({kind(k) for k in names}) > 1:
        text += "하는 일이 서로 다른 시와 군, 구를 비교한 것이라 많고 적음만으로 살림이 넉넉한지는 알 수 없습니다. "
    row = lambda k: (show(k), won(s.at[k][0][n]), f"{s.at[k][1][n]:.1f}%", *((head(s.at[k][8]), won(s.at[k][6])) if n == last else ()))  # noqa: E731
    lines = _table(["곳", "예산", "재정자립도", *(("한 사람에", "빚") if n == last else ())], [row(k) for k, *_ in v])
    line = {"총": ("예산", "억 원", lambda k, i: round(s.at[k][0][i] / 100)), "자립": ("재정자립도", "%", lambda k, i: s.at[k][1][i]), "축제": ("행사·축제 예산", "억 원", lambda k, i: round(s.at[k][3][i] / 100, 1))}.get(what)
    if line:
        chart = year_line(*line[:2], s, [k for k, *_ in v], line[2])
    else:
        unit = "%" if high else "만 원" if what == "인당" else "억 원"
        chart = _bar(label, unit, [(show(k), round(x, 1) if high else round(x / (10 if what == "인당" else 100), 1)) for k, x, _ in v])
    return out(front + text + note(what, y, names), f"{', '.join(show(k) for k in names)}의 {y}년 {label} 비교", CREDIT, lines, [chart], ASKS[1:3])


def reply(q, data, today):
    if data.town is None or not re.search(MONEY, q) or re.search(NOT, q):
        return None
    if re.search(r"교육청", q):
        return _no("교육청의 예산은 자료에 없습니다. 시청과 도청, 구청과 군청의 예산은 답할 수 있습니다.") | {"예시": ASKS[:3]}
    if re.search(r"내\s*세금|지방세\s*(?:얼마|내)|(?:재산|자동차|주민)세", q):
        return None
    if re.search(WHOLE, q) and not re.search(rf"지자체|지방|{RANK}|{OWN}", q):
        return _no("나라 전체(중앙정부)의 예산은 자료에 없습니다. 시·도와 시군구의 예산은 답할 수 있습니다.") | {"예시": ASKS[:3]}
    if re.search(r"합계|합치면|다\s*더하|모두\s*더하|총합|합산", q):
        return _no("지자체의 예산을 모두 더한 값은 답하지 않습니다. 시·도가 구와 시, 군에 보태 주는 돈이 양쪽 예산에 다 잡혀 있어, 더하면 두 번 셈해집니다. 한 곳의 예산이나 순위는 답할 수 있습니다.") | {"예시": ASKS[:3]}
    got = spots(data.town, re.sub(r"(우리)\s*(구|시|군|동네|지역)의?(?=[\s은는이가도]|$)", r"\1", q))  # 「우리 구의」를 구의동으로 읽지 않게
    if got is None:
        return _no("같은 이름의 구나 군이 여러 곳에 있습니다. 시도 이름을 함께 적어 주세요.") | {"예시": ["대구 중구 예산 얼마야?", "서울 강서구 예산 얼마야?"]}
    names, front = got
    ranked = re.search(RANK, q) and not (re.search(r"(?:어디에|어디다|무엇에|뭐에|어느\s*분야)", q) and not re.search(r"[구시군](?:은|는|이|가)?(?=\s|$)", q))
    if not names and not ranked:
        if re.search(r"우리\s*(?:구|시|군|동네|지역)|얼마|몇|어때|어떻|적절|써|쓰|어디|늘|줄|재정|비중", q) or re.fullmatch(rf"(?:{MONEY}|\s|[?.!은는이가도])+", q):
            return _no("어느 곳의 예산인지 구나 시, 군 이름을 함께 적어 주세요.") | {"예시": ASKS[:3]}
        return None
    d = load() or (data.live.get(SHEET) if data.live else None)
    if not d:
        return _no(WAIT)
    s = Sheet(d)
    names = [k for k in names if k in s.at]
    n, said = which_year(q, d, today)
    front, what = said + front, subject(q)
    if re.search(r"(?<![가-힣])(?:왜|이유|까닭)", q):
        front += "왜 그런지는 이 자료로 알 수 없어 값만 답합니다. "
    if ranked and (not names or all(" " not in k for k in names) and re.search(r"에서|중에?\s|중\s|안에|내에|[구군]", re.sub("|".join(names) + r"(?:시|도)?", "", q))):
        return rank(q, s, what, names, n, front)
    if not names:
        return _no("그 이름의 구나 시, 군을 예산 자료에서 찾지 못했습니다.") | {"예시": ASKS[:3]}
    return versus(q, s, what, names, n, front) if len(names) > 1 else one(q, s, what, names[0], n, front)
