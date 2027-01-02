"""월급에서 떼는 돈과 실수령액, 실업급여, 퇴직금을 계산한다. 자료를 받지 않고 코드에 적은 요율로 답한다.

「연봉 4천이면 한 달에 얼마 들어와?」 「세후 300 받으려면 연봉 얼마?」 「실업급여 얼마 받아?」 「월급 300으로 3년 일하면 퇴직금 얼마?」

요율과 금액은 법과 고시로 정해진다. 해가 바뀌면 YEAR와 아래의 표를 함께 고친다. 근거(2027-01-02 확인):
- 국민연금 5.0%, 기준소득월액 41만~659만 원(2027년 6월까지. 해마다 7월에 바뀐다): 국민연금법 부칙
- 건강보험 3.595%, 장기요양은 소득의 0.9994%를 회사와 반씩: 국민건강보험공단 「2027년도 보험료율 안내」
- 고용보험 1.0%: 2026-12-29 국무회의에서 의결한 시행령
- 소득세: 소득세법 시행령 별표 2 근로소득 간이세액표(2026-02-27 개정). 표의 비고에 적힌 계산법을 옮겼고, 표의 값 열두 개와 같은지 시험이 본다.
  2026-12-29에 정부가 발표한 과세표준 구간과 식대 한도 올리기는 법이 바뀐 뒤에 넣는다
- 구직급여 하루 68,480~70,568원: 고용보험법 시행령 제68조(2026-12-31 공포). 2026년까지 그만둔 사람은 66,048~68,100원
"""

import re
from datetime import date

from .heed import PLACE
from .money import _bar, _table

YEAR = 2027
PENSION, LOW, HIGH = .05, 410_000, 6_590_000
HIGH_UNTIL = date(2027, 6, 30)  # 기준소득월액의 위아래 끝은 7월에 바뀐다
HEALTH, CARE, JOB = .03595, .009994 / .0719, .01
MEAL = 200_000  # 세금을 매기지 않는 식대의 한도
CREDIT = "국세청 근로소득 간이세액표, 국민연금과 건강보험, 고용보험의 2027년 보험료율로 계산한 값"
LEAVE_CREDIT = "고용보험법 시행령의 2027년 구직급여 금액으로 계산한 값"
END_CREDIT = "근로자퇴직급여 보장법의 퇴직금 계산법으로 계산한 값"
DAY = {2026: (66_048, 68_100), 2027: (68_480, 70_568)}  # 실업급여 하루치의 아래와 위
TERM = [(1, 120, 120), (3, 150, 180), (5, 180, 210), (10, 210, 240), (99, 240, 270)]  # 고용보험에 든 햇수, 50세 미만, 50세부터와 장애인
ASKS = ["연봉 4000이면 한 달에 얼마 받아?", "세후 300 받으려면 연봉 얼마야?", "월급 평균 얼마야?", "실업급여 얼마 받아?", "올해 최저임금 얼마야?"]

ten = lambda v: int(v + 1e-6) // 10 * 10  # noqa: E731  10원 아래는 버린다


def income_tax(month, family=1):
    """세금을 매기는 월급(원)에서 다달이 떼는 소득세. 간이세액표의 한 칸은 그 칸 가운데의 월급으로 계산돼 있다."""
    top = 10_000_000
    if month > top:
        over = [(10, 14, .343), (14, 28, .3724), (28, 30, .392), (30, 45, .40), (45, 87, .42), (87, 1e6, .45)]
        return ten(income_tax(top, family) + 25_000 + sum(max(0, min(month, b * 1e6) - a * 1e6) * r for a, b, r in over))
    step = 5_000 if month < 1_500_000 else 10_000 if month < 3_000_000 else 20_000
    m = month // step * step + (step / 2 if month < top else 0)
    y = m * 12
    off = y * .7 if y <= 5e6 else 3.5e6 + (y - 5e6) * .4 if y <= 15e6 else 7.5e6 + (y - 15e6) * .15 if y <= 45e6 else 12e6 + (y - 45e6) * .05 if y <= 1e8 else 14.75e6 + (y - 1e8) * .02
    base, a, b, c = {1: (3.1e6, .04, .015, .005), 2: (3.6e6, .04, .02, .01)}.get(family, (5e6, .07, .05, .03))
    special = base + y * a - max(0, y - 30e6) * .05 if y <= 45e6 else base + y * (b if y <= 7e7 else c)
    if family >= 3:
        special += max(0, y - 4e7) * .04
    left = max(0, y - off - 1.5e6 * family - min(max(m, 290_000), 4_490_000) * .045 * 12 - special)
    tax = sum(max(0, min(left, hi) - lo) * r for lo, hi, r in ((0, 14e6, .06), (14e6, 50e6, .15), (50e6, 88e6, .24), (88e6, 150e6, .35)))
    credit = min(tax * .55 if tax <= 5e5 else 275_000 + (tax - 5e5) * .3, 660_000 if y <= 5.5e7 else 630_000 if y <= 7e7 else 500_000)
    v = ten((tax - credit) / 12)
    return v if v >= 1_000 else 0  # 1,000원이 안 되면 떼지 않는다


def cut(month, family=1, meal=MEAL):
    """세전 월급(원)에서 떼는 돈과 손에 쥐는 돈."""
    paid = max(0, month - meal)
    health = ten(paid * HEALTH)
    tax = income_tax(int(paid), family)
    out = {"국민연금": ten(min(max(paid // 1000 * 1000, LOW), HIGH) * PENSION), "건강보험": health, "장기요양보험": ten(health * CARE), "고용보험": ten(paid * JOB), "소득세": tax, "지방소득세": ten(tax * .1)}
    return out | {"뗀 돈": sum(out.values()), "실수령": round(month - sum(out.values()))}


def gross(net, family=1):
    """손에 쥐는 돈이 net(원)이 되는 세전 월급."""
    lo, hi = net, net * 2.5
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cut(mid, family)["실수령"] < net else (lo, mid)
    return hi


def man(v, near=1_000):
    """3,012,340원을 「301만 2,000원」으로."""
    v = int(round(v / near) * near)
    big, mid, low = v // 10 ** 8, v % 10 ** 8 // 10000, v % 10000
    return " ".join(p for p in (f"{big:,}억" if big else "", f"{mid:,}만" if mid else "", f"{low:,}" if low or not v else "") if p) + ("원" if low or not v else " 원")


UNIT = {"억": 1e8, "천만": 1e7, "천": 1e7, "백만": 1e6, "백": 1e6, "만": 1e4}
MONEY = re.compile(r"(?<![\d.,])(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|천|백|만)?\s*(?:(\d[\d,]*)\s*(천만|백만|천|백|만)?)?\s*(?:만\s*)?(?:원)?")
NOT_MONEY = re.compile(r"\s*(?:년|개월|달|월(?!\s*급)|일|명|인(?!데|가요|지)|살|세(?![전후금])|개|시간|시|%|프로|퍼|대|평|층|번|주|호봉|급(?!여)|배)")


def digits(q):
    """「연봉 삼천만원」 「월급 이백오십」의 한글 수를 아라비아 숫자(원)로 바꾼다."""
    def read(word):
        total = part = one = 0
        for c in word:
            if c in "일이삼사오육칠팔구":
                one = "일이삼사오육칠팔구".index(c) + 1
            elif c in "십백천":
                part, one = part + (one or 1) * {"십": 10, "백": 100, "천": 1000}[c], 0
            else:
                total, part, one = total + (part + one or 1) * {"만": 10 ** 4, "억": 10 ** 8}[c], 0, 0
        return f"{total + (part + one) * 10 ** 4}원 "  # 「이백오십」 「삼천오백」처럼 만을 빼고 말한 것
    return re.sub(r"(?<![가-힣\d])(?=[일이삼사오육칠팔구십백천만억]{2})[일이삼사오육칠팔구십백]*[십백천억만][일이삼사오육칠팔구십백천만억]*(?:\s*원)?(?=\s|[이인은을으정받]|$)", lambda m: read(re.match(r"[^\s원]+", m[0])[0]), q)


def amounts(q):
    """질문에 적은 돈(원)을 적은 순서로. 「4천2백」 「4200」 「3,600만원」 「2500000원」. 단위가 없으면 만 원으로 읽는다."""
    out, at, q = [], 0, digits(q)
    while m := MONEY.search(q, at):
        at = max(m.end(), at + 1)
        if NOT_MONEY.match(q, m.end()) and not m[2]:
            continue
        a = float(m[1].replace(",", ""))
        v = a * UNIT[m[2]] if m[2] else a if a >= 100_000 else a * 1e4
        if m[3] and m[2]:
            if NOT_MONEY.match(q, m.end()) and not m[4]:  # 「연봉 5천 3년차」
                at = m.start(3)
            else:
                v += float(m[3].replace(",", "")) * UNIT[m[4] or "만"]
        elif m[3]:
            at = m.start(3)
        if 1e5 <= v <= 2e9:
            out.append(v)
    return out


NET = r"실\s*수령|세후|세금\s*(?:을|은|이|과|하고|이랑)?\s*(?:\S+\s*)?(?:떼|뗀|뗄|빼|뺀|뺄|제하|제외|내고|나가|얼마|빠지)|(?<![가-힣])(?:떼|뗄)(?=고|면|나|는|가|어|요|까|[\s?]|$)|손에\s*(?:쥐|들어)|통장에\s*(?:찍|들어|꽂)|(?:4|사)\s*대\s*보험"
GETS = r"한\s*달에?\s*(?:\S+\s*)?(?:얼마|몇)|월\s*(?:에\s*)?얼마|월급(?:은|으로|이|으로는)?\s*얼마|들어와|들어오|얼마\s*(?:받|벌|나와|들어|찍|남)|매달\s*얼마|다달이\s*얼마"
PAY = r"월급|연봉|급여|봉급|임금|세전|세후|실\s*수령|시급|벌"
NOT = (r"대출|이자|빌리|빌려|DSR|집값|아파트|전세|월세|집\s*(?:을|사|살)|매매|전기\s*(?:요금|세)|청약|육아|출산|주가|주식|배당|종부세|재산세|양도|취득세|상속|증여|자동차세|부가세|적금|예금|저축|공무원|호봉|장려금|기초\s*연금|연말\s*정산|"
       r"생활비|몇\s*명|많은\s*(?:동네|곳|도시)|미국|일본|환율|달러|퍼센트\s*나가|몇\s*(?:%|프로|퍼센트)|모으|모아|국민\s*연금\s*(?:얼마|언제|받)")
FAMILY = [(r"(?<!\d)(\d)\s*인\s*(?:가[족구]|식구)", 0), (r"(?:가족|식구|부양\s*가족)\S*\s*(\d)\s*(?:명|인|식구)?", 0), (r"(?<!\d)(\d)\s*(?:명\s*)?(?:식구|가족)", 0)]
FEW = {"하나": 1, "한": 1, "둘": 2, "두": 2, "셋": 3, "세": 3, "넷": 4, "네": 4}


def family(q):
    """본인까지 넣은 부양가족 수."""
    for pat, _ in FAMILY:
        if m := re.search(pat, q):
            return min(max(int(m[1]), 1), 11)
    if m := re.search(r"(세|네)\s*식구", q):
        return FEW[m[1]]
    mate = 1 if re.search(r"외벌이|아내가?\s*(?:집|전업|일\s*안)|남편이?\s*(?:집|전업|일\s*안)|배우자\s*(?:있|공제|부양)|전업\s*주부", q) else 0
    k = re.search(r"(?:아이|애|자녀|애기|아기|자식|아들|딸)\S{0,2}\s*(하나|둘|셋|넷|\d)|(한|두|세|네|\d)\s*(?:아이|자녀|명\s*키)", q)
    kids = FEW.get(k[1] or k[2]) or int(k[1] or k[2]) if k else 0
    return min(1 + mate + kids, 11)


def _out(text, read, credit, table, graph, asks):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [f"출처: {credit}"], "줄": table, "그래프": graph, "예시": asks[:3]}


def _front(today):
    return "" if today.year == YEAR else f"{YEAR}년의 보험료율과 세금표로 계산했습니다. 그 뒤에 바뀌었을 수 있습니다. "


def ladder(fam=1):
    """연봉마다의 실수령액(만 원). 그래프와 첫 화면의 카드가 함께 쓴다."""
    return [(y, round(cut(y * 1e4 / 12, fam)["실수령"] / 1e4, 1)) for y in (3000, 4000, 5000, 6000, 7000, 8000, 10000)]


def _graph(fam):
    return [_bar("연봉마다 한 달에 받는 돈", "만 원", [(f"{y:,}만 원" if y < 10000 else "1억 원", v) for y, v in ladder(fam)])]


def _how(month, fam):
    """무엇으로 계산했는지."""
    who = "부양가족이 없는 사람" if fam == 1 else f"본인까지 부양가족이 {fam}명인 사람"
    less = cut(month, fam)["실수령"] - cut(month, fam, 0)["실수령"]
    text = f"{who}이고, 월급 가운데 20만 원은 세금을 매기지 않는 식대라고 보았습니다. "
    if less >= 1000:
        text += f"식대가 따로 없으면 한 달에 {man(less)}쯤 덜 받습니다. "
    return text


KID = "8~20세 자녀가 있으면 세금을 한 명은 2만 830원, 두 명은 4만 5,830원까지 더 줄여 줍니다. "
SOON = "다달이 떼는 세금은 어림한 것이라, 다음 해 연말정산에서 돌려받거나 더 냅니다. 정부가 2026년 12월 29일에 소득세 구간과 식대 한도를 올리겠다고 했는데, 아직 넣지 않았습니다."


def _name(v, year):
    return f"연봉 {man(v, 10_000)}" if year else f"월급 {man(v)}"


def net(q, today, asked=None):
    """세전 월급이나 연봉에서 손에 쥐는 돈. asked는 질문 밖에서 정한 월급(원)과 그 이름."""
    fam = family(q)
    want = re.search(r"(?:세후|실\s*수령\S*|손에|통장에)\s*(?:월급?\s*|으로\s*|한\s*달에?\s*)?\d[^?]*(?:받으려면|받으려|받고\s*싶|되려면|되나|이면|려면|연봉|세전)|\d\S*\s*(?:을|를|씩)?\s*(?:세후|실\s*수령)\S*\s*(?:받으려|되려|려면)|(?:세후|실\s*수령)\S*\s*\d\S*\s*(?:\S+\s*)?(?:받으려|되려|려면)", q)
    nums = [(asked[0], False)] if asked else []
    if not nums:
        found = amounts(q)
        yearly = re.search(r"연봉|연\s*소득|일\s*년에|1\s*년에|한\s*해에", q)
        monthly = re.search(r"월급|월\s*소득|한\s*달에?\s*\d|월\s*\d|봉급|급여", q)
        nums = [(v, v >= 1.5e7 if yearly and monthly or not (yearly or monthly) else bool(yearly)) for v in found]
        nums = [(v, y) for v, y in nums if (1e7 if y and not want else 3e5) <= v <= (1.5e9 if y else 1.2e8)][:3]
    front = _front(today)
    if today > HIGH_UNTIL and today.year == YEAR and any((v / 12 if y else v) > HIGH for v, y in nums):
        front += "국민연금을 매기는 월급의 한도는 7월에 바뀌었는데, 6월까지의 한도(659만 원)로 계산했습니다. "
    asks = [a for a in ASKS if re.sub(r"\D", "", a) != re.sub(r"\D", "", q) or not re.search(r"\d", a)]
    if not nums:
        rows = [(f"{y:,}만 원" if y < 10000 else "1억 원", man(y * 1e4 / 12), man(cut(y * 1e4 / 12, fam)["실수령"])) for y in range(3000, 10001, 1000)]
        a, b = cut(4e7 / 12, fam), cut(3e6, fam)
        text = (f"월급이 300만 원이면 보험료와 세금으로 {man(b['뗀 돈'])}쯤 떼고 {man(b['실수령'])}쯤 받습니다. 연봉 4,000만 원이면 한 달에 {man(a['실수령'])}쯤입니다. "
                "국민연금 5%, 건강보험 3.595%, 장기요양보험 0.5%, 고용보험 1%를 떼고, 소득세는 월급과 부양가족 수에 따라 달라집니다. " + _how(3e6, fam) + "「연봉 5천이면 실수령 얼마야?」처럼 물어보시면 그 금액으로 계산합니다. " + SOON)
        return _out(front + text, "월급에서 떼는 돈", CREDIT, _table(["연봉", "세전 월급", "실수령"], rows), _graph(fam), asks)
    if want and not asked:
        v = nums[0][0]
        v = v / 12 if v >= 1.5e7 else v  # 「세후 300 받으려면 연봉 얼마」의 300은 한 달에 받을 돈이다
        g = gross(v, fam)
        c = cut(g, fam)
        text = (f"한 달에 {man(v)}을 손에 쥐려면 연봉이 {man(g * 12, 100_000)}쯤 되어야 합니다. 세전 월급으로는 {man(g, 10_000)}이고, 보험료로 {man(c['뗀 돈'] - c['소득세'] - c['지방소득세'])}, 세금으로 {man(c['소득세'] + c['지방소득세'])}쯤 뗍니다. " + _how(g, fam) + (KID if fam > 1 else "") + SOON)
        return _out(front + text, f"실수령 {man(v)}이 되는 연봉", CREDIT, _rows([(f"연봉 {man(g * 12, 100_000)}", g)], fam), _graph(fam), asks)
    got = [(_name(v, y) if not asked else asked[1], v / 12 if y else v) for v, y in nums]
    if re.search(r"퇴직금\s*(?:을|이)?\s*포함", q):
        got = [(k + "(퇴직금 포함)", m * 12 / 13) for k, m in got]
    cs = [cut(m, fam) for _, m in got]
    (k, m), c = got[0], cs[0]
    if len(got) > 1:
        text = "한 달에 받는 돈은 " + ", ".join(f"{k}이면 {man(c['실수령'])}" for (k, _), c in zip(got, cs)) + "쯤입니다. "
        if len(got) == 2:
            d = abs(cs[0]["실수령"] - cs[1]["실수령"])
            text += f"한 달에 {man(d)}, 한 해에 {man(d * 12, 10_000)}쯤 차이 납니다. "
    else:
        text = (f"{k}이면 한 달에 {man(c['실수령'])}쯤 받습니다. " + (f"세전 월급 {man(m)}에서 " if nums[0][1] else "") + f"보험료로 {man(c['뗀 돈'] - c['소득세'] - c['지방소득세'])}, 세금으로 {man(c['소득세'] + c['지방소득세'])}을 떼고 남는 돈입니다. ")
    text += _how(m, fam) + (KID if fam > 1 else "") + SOON
    return _out(front + text, f"{k}의 실수령액", CREDIT, _rows(got, fam), _graph(fam), asks)


def _rows(got, fam):
    cs = [cut(m, fam) for _, m in got]
    w = lambda v: f"{round(v):,}원"  # noqa: E731
    return _table(["", *(k for k, _ in got)], [("세전 월급", *(w(m) for _, m in got)), *((n, *(w(c[n]) for c in cs)) for n in ("국민연금", "건강보험", "장기요양보험", "고용보험", "소득세", "지방소득세")), ("실수령", *(w(c["실수령"]) for c in cs))])


RATES = {"국민연금": (r"국민\s*연금|(?<![가-힣])연금(?:보험료)?", 4.75, 5.0), "건강보험": (r"건강\s*보험|건보료?|의료\s*보험", 3.595, 3.595), "장기요양보험": (r"장기\s*요양", .4724, .4997), "고용보험": (r"고용\s*보험", .9, 1.0)}  # 2026년과 2027년에 월급에서 떼는 비율(%)


def rate(q, today):
    """「국민연금 얼마 내?」 「건강보험료율 몇 프로야?」. 월급에서 떼는 몫과, 적었으면 그 월급에서 떼는 돈."""
    name = next((k for k, (pat, *_) in RATES.items() if re.search(pat, q)), None)
    if not name or not re.search(r"(?<![가-힣])(?:내|낼|냄|떼|뗄|뗌|빠져|빠지|나가)(?:고|나|는|니|요|야|지|면|까|려|어|\s|\?|$)|보험료율?|요율|몇\s*(?:%|프로|퍼센트)|인상|올랐|올라|오르", q) or re.search(r"언제|몇\s*(?:살|세)|받[을는아나]|수령|고갈|개혁|연금\s*(?:공단|저축|보험\s*상품)|기초|퇴직|주택|개인|공무원|기금|수익|주식|투자|지역\s*가입|자영업|프리랜서|가입자|몇\s*명|병원비|실비|검진|혜택", q):
        return None
    _, was, now = RATES[name]
    pay = next((v / 12 if "연봉" in q or v >= 1.5e7 else v for v in amounts(q) if v >= 3e5), None)
    m = pay or 3e6
    c = cut(m)
    p = lambda v: f"{v:.3f}".rstrip("0").rstrip(".")  # noqa: E731
    rose = ("" if not re.search(r"올랐|올라|인상|오르", q) else "아니요, 2027년에는 오르지 않았습니다. " if was == now else f"네, 2027년에 월급의 {p(was)}%에서 {p(now)}%로 올랐습니다. ")
    change = "" if rose else "2026년과 같습니다. " if was == now else f"2026년에는 {p(was)}%였습니다. "
    each = f"월급이 {man(m)}이면 {name}으로 한 달에 {c[name]:,}원을 냅니다"
    text = (f"{each}. 월급의 {p(now)}%이고, 회사가 같은 만큼 더 냅니다. " if pay else f"{YEAR}년에 {name}은 월급의 {p(now)}%를 냅니다. 회사가 같은 만큼 더 냅니다. {each}. ") + change
    text += "월급 가운데 20만 원은 보험료를 매기지 않는 식대라고 보았습니다. " + ("월급이 659만 원을 넘으면 그 위로는 더 내지 않고, 이 한도는 해마다 7월에 바뀝니다. " if name == "국민연금" else "") + ("회사는 고용안정과 직업훈련에 쓰는 몫을 따로 더 냅니다. " if name == "고용보험" else "") + "회사에 다니는 사람의 비율이고, 자영업자나 지역가입자는 다르게 냅니다."
    w = lambda v: f"{v:,}원"  # noqa: E731
    return _out(_front(today) + rose + text, f"{name}에 내는 돈", CREDIT, _table(["", "월급에서", f"월급 {man(m)}"], [(k, f"{p(b)}%", w(c[k])) for k, (_, _, b) in RATES.items()]), [], ["연봉 4000이면 실수령 얼마야?", "세후 300 받으려면 연봉 얼마야?", "월급 평균 얼마야?"])


OUT = r"(?:실업|구직)\s*(?:급여|수당)|실업금"


def worked(q):
    """일한 햇수. 「3년 일하고」 「2년 6개월」 「8개월」. 없으면 None."""
    m = re.search(r"(?<!\d)(\d{1,2})\s*년(?:\s*(반)|\s*(\d{1,2})\s*(?:개월|달))?(?!\s*(?:에|도|생|전))", q)
    if m:
        return int(m[1]) + (.5 if m[2] else int(m[3] or 0) / 12)
    m = re.search(r"(?<!\d)(\d{1,2})\s*(?:개월|달)", q)
    return int(m[1]) / 12 if m else {"일": 1, "삼": 3, "오": 5, "십": 10}[m[1]] if (m := re.search(r"(?<![가-힣])(일|삼|오|십)\s*년(?=\s*(?:일|다니|근무|차))", q)) else None


def jobless(q, today):
    """실업급여(구직급여)."""
    old = re.search(r"2026\s*년|작년|지난해|(?:지난|저번)\s*달", q) and today.year == YEAR and not (re.search(r"(?:지난|저번)\s*달", q) and today.month > 1)
    lo, hi = DAY[2026 if old else 2027]
    front = "" if today.year == YEAR else f"{YEAR}년에 정해진 금액입니다. 그 뒤에 바뀌었을 수 있습니다. "
    pay = next(iter(amounts(q)), None)
    pay = pay / 12 if pay and ("연봉" in q or pay >= 1.5e7) else pay
    a = re.search(r"(?<!\d)([1-6]\d)\s*(?:살|세)", q) or re.search(r"(?<!\d)([1-6]0)\s*대", q)
    age, n = int(a[1]) if a else None, worked(q)
    day = min(max(pay * 3 / (365 / 4) * .6, lo), hi) if pay else None
    when = "2026년에" if old else f"{YEAR}년에"
    days = next((y if age and age < 50 or not age else o) for top, y, o in TERM if n < top) if n is not None else None
    older = next(o for top, y, o in TERM if n < top) if n is not None else None
    base = f"하루에 {lo:,}원에서 {hi:,}원 사이입니다"
    terms = "받는 날수는 고용보험에 든 기간과 나이에 따라 120일에서 270일까지입니다. "
    if re.search(r"조건|자격|자발적|자진|내\s*발로|스스로|제\s*발로", q) or re.search(r"받을\s*수\s*있|되나|나오나|주나|나와", q) and not re.search(r"얼마|몇|며칠|언제까지|기간", q) and not days and not pay:
        text = "실업급여는 그만두기 전 18개월 동안 고용보험에 든 날이 180일 이상이고, 회사 사정이나 계약 만료처럼 내 뜻이 아닌 까닭으로 그만두었을 때 받습니다. 스스로 그만두면 받지 못하는 것이 원칙이지만, 임금을 못 받았거나 괴롭힘을 당한 것처럼 인정되는 까닭이 있습니다. " + f"받는 돈은 {base}({when} 그만둔 사람, 하루 8시간). " + terms
    elif days:
        span = f"{days}일" + (f"(50세부터는 {older}일)" if older != days and not age else "")
        v = day or lo
        text = f"고용보험에 {_years(n)} 들었으면 실업급여를 {span} 동안 받습니다. " + (f"하루에 {int(v):,}원씩 모두 {man(int(v) * days, 10_000)}쯤입니다. " if day else f"하루에 {lo:,}~{hi:,}원이라, 모두 {man(lo * days, 10_000)}에서 {man(hi * days, 10_000)}쯤입니다. ") + f"{when} 그만둔 사람, 하루 8시간 일한 사람의 금액입니다. "
        if n * 365 < 210:
            text = "그만두기 전 18개월 동안 고용보험에 든 날이 180일 이상이어야 실업급여를 받습니다. 쉬는 토요일은 빼고 세므로 일곱 달 넘게 일해야 하는 것이 보통입니다. " + text.replace("들었으면", "들었고 이 조건을 채웠으면", 1)
    elif re.search(r"언제까지|며칠|몇\s*(?:달|개월|일)|얼마\s*동안|기간|얼마나\s*(?:오래|길게)", q):
        text = "실업급여는 고용보험에 든 기간과 나이에 따라 120일에서 270일까지 받습니다. " + f"금액은 {base}({when} 그만둔 사람, 하루 8시간). 그만둔 다음 날부터 1년이 지나면 남은 날이 있어도 받지 못합니다. "
    else:
        text = (f"월급이 {man(pay)}이었으면 실업급여는 하루에 {int(day):,}원, 30일이면 {man(int(day) * 30)}쯤입니다. " if pay else f"실업급여는 {base}. 30일이면 {man(lo * 30)}에서 {man(hi * 30)}쯤입니다. ") + f"{when} 그만둔 사람, 하루 8시간 일한 사람의 금액입니다. " + terms
    text += "그만두기 전 석 달 평균 임금의 60%를 주는데, 위와 아래의 끝이 가까워 월급이 달라도 받는 돈은 거의 같습니다. 일한 시간이 하루 8시간보다 짧으면 아래의 끝도 그만큼 낮아집니다. 받을 수 있는지와 신청하는 법은 고용24나 고용센터(국번 없이 1350)에서 확인하세요."
    names = ["1년이 안 됨", "1년부터 3년 전", "3년부터 5년 전", "5년부터 10년 전", "10년부터"]
    return _out(front + text, "실업급여", LEAVE_CREDIT, _table(["고용보험에 든 기간", "50세 전", "50세부터, 장애인"], [(k, f"{y}일", f"{o}일") for k, (_, y, o) in zip(names, TERM)]), [], ["퇴직금 월급 300에 3년이면 얼마야?", "요즘 실업률 얼마야?", "올해 최저임금 얼마야?"])


def _years(n):
    y, m = int(n + 1e-9), round((n - int(n + 1e-9)) * 12)
    return " ".join(p for p in (f"{y}년" if y else "", f"{m}개월" if m else "") if p)


def leaving(q, today):
    """퇴직금. 하루 평균 임금 × 30일 × 일한 날 ÷ 365."""
    n, pay = worked(q), next(iter(amounts(q)), None)
    pay = pay / 12 if pay and ("연봉" in q or pay >= 1.5e7) else pay
    lump = lambda p, k: p * 12 / 365 * 30 * k  # noqa: E731
    asks = ["실업급여 얼마 받아?", "연봉 4000이면 한 달에 얼마 받아?", "월급 평균 얼마야?"]
    rule = "퇴직금은 한 주에 15시간 이상, 1년 이상 일한 사람이 받습니다. "
    if n is not None and n < 1:
        text = f"{_years(n)} 일했으면 퇴직금이 없습니다. " + rule
    elif n and pay:
        text = f"월급 {man(pay)}으로 {_years(n)} 일하면 퇴직금은 {man(lump(pay, n), 10_000)}쯤입니다. " + rule
    elif pay:
        text = f"월급이 {man(pay)}이면 퇴직금은 일한 1년마다 {man(lump(pay, 1), 10_000)}쯤 쌓입니다. " + rule
    elif n:
        text = f"{_years(n)} 일하면 퇴직금은 한 달 월급의 {lump(1, n):.1f}배쯤입니다. 월급이 300만 원이면 {man(lump(3e6, n), 10_000)}입니다. " + rule
    else:
        text = f"퇴직금은 1년 일할 때마다 한 달 월급만큼 쌓입니다. 월급이 300만 원이면 3년에 {man(lump(3e6, 3), 10_000)}쯤입니다. " + rule.replace("퇴직금은", "")
    text += "그만두기 전 석 달의 하루 평균 임금에 30일을 곱하고, 일한 날을 365로 나눈 만큼 곱한 값입니다. 상여금과 연차수당이 있으면 더 많고, 퇴직소득세를 떼기 전의 금액입니다. 퇴직연금 가운데 확정기여형(DC)은 해마다 쌓인 돈을 굴린 만큼 받아 이 계산과 다릅니다."
    p = pay or 3e6
    return _out(text.replace("  ", " "), "퇴직금", END_CREDIT, _table(["일한 기간", f"월급 {man(p)}"], [(f"{y}년", man(lump(p, y), 10_000)) for y in (1, 2, 3, 5, 10, 20)]), [], asks)


def reply(q, today, whole=""):
    """whole은 「55살인데」 같은 내 이야기를 지우기 전의 질문."""
    age = re.search(r"(?<!\d)[1-6]\d\s*(?:살|세|대)(?![가-힣]*\s*(?:이상|부터))", whole)
    r = _reply(q if not age or "실업급여" not in q or age[0] in q else f"{age[0]} {q}", today)
    if r and re.search(PLACE, q):
        r = r | {"답": r["답"] + " 사는 곳과 상관없이 같은 기준입니다."}
    return r


def _reply(q, today):
    if re.search(OUT, q):
        return None if re.search(r"몇\s*명|수급자|받는\s*사람|많은|늘었|줄었|신청자|(?:작년|지난해)보다|통계|지역|동네|시군구|보험료", q) else jobless(q, today)
    if re.search(r"퇴직금", q) and not re.search(r"포함|별도|대출|굴리|투자|주식|집|아파트|어디|가게|창업|차리", q):
        return leaving(q, today)
    if not re.search(NET, q) and (r := rate(q, today)):
        return r
    if re.search(NOT, q):
        return None
    clear = re.search(NET, q)
    if re.search(r"최저\s*(?:임금|시급|월급)|시급", q):
        from .figures import WAGES, WEEKLY, paid
        if not clear or re.search(WEEKLY + r"|\d\s*시간", q):
            return None
        w = paid(q) or WAGES.get(today.year)
        return net(re.sub(r"\d", "", q), today, (w * 209, f"{'시급' if paid(q) else '최저임금인 시급'} {w:,}원으로 일주일에 40시간 일한 월급 {man(w * 209)}")) if w else None
    if not re.search(PAY, q) and not (clear and re.search(r"(?:4|사)\s*대\s*보험", q)):
        return None
    if re.search(r"평균|중위|보통\s*사람|남들|작년|지난해|재작년|올랐|늘었|직업|업종|대기업|중소기업", q):
        return None  # 통계의 월급은 figures.py
    has = [v for v in amounts(q) if v >= 3e5]
    if clear or has and re.search(GETS, q):
        return net(q, today)
    return None
