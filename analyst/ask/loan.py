"""「5억 집 사면 한 달에 얼마 갚아?」 「3억 30년 갚으면?」 「월 150만 원씩 갚으면 얼마까지 빌려?」에 답한다.

금리는 rates.py와 같은 ask/rates.json(한국은행이 낸 은행 평균)이고, 동네를 말하면 그곳 84㎡ 안팎 아파트의 중간값(nation.json)을 집값으로 쓴다.
말하지 않은 것은 정해 둔 값으로 계산하고 무엇으로 두었는지 답에 밝힌다: 빌리는 돈은 집값의 절반, 기간은 30년, 갚는 법은 원리금균등.
얼마까지 빌려주는지(LTV · DSR 한도)는 지역과 소득, 그때의 규제에 달려 있어 말하지 않는다. 사라고도 말라고도 하지 않는다.
「이자」만 묻는 말은 rates.pay가 받는다.
"""

import re

from . import living, rates
from .money import _bar, _no, _table, renamed
from .rates import SHEET, WAIT, month, pc, won

ASKS = ["5억 집 사면 한 달에 얼마 갚아?", "3억 빌리면 30년 동안 한 달에 얼마 갚아?", "월 150만 원씩 갚으면 얼마까지 빌려?", "송도 아파트 사면 한 달에 얼마 갚아?"]
HOME = r"집(?!계|중|단)|아파트|주택|빌라|오피스텔"
PAYS = r"갚|상환|원리금|원금\s*균등|만기\s*일시|(?:한\s*달|매달|매월|다달이|월)[^?]*(?:얼마|몇|내|나가|부담)|(?:이자|대출)[^?]*얼마"
TERMS = r"|(?:금리|이자율|이율)\S{0,2}\s*(?:연\s*)?\d+(?:\.\d+)?\s*(?:%|퍼|프로)"  # 「대출 2억 금리 4.5%」. 얼마를 갚는지 묻는 말이 없어도 금리를 말했으면 계산한다
BUY = r"(?<![가-힣])(?:사(?:면|려|고|는데|기|서|게|도)|살(?=\s|까|려)|샀|구입|매수|매입|장만|마련)|짜리"
LEND = r"대출|빌리|빌려|빌린|빌릴|주담대|융자"
NOT = r"도서관|책|한도|자격|서류|조건|신청|금리\s*(?:얼마|몇|올|내|어때)|월세|세금|취득세|수익|투자|갈아타|중도\s*상환|수수료|학자금|자동차|(?<![가-힣])차(?:를|\s*살|값)"
SHARE = .4  # 연봉에서 대출을 갚는 데 쓰는 몫으로 둔 값
MONEY = re.compile(r"(?<![\d.])(?:(\d+(?:\.\d+)?)\s*억(?:\s*(\d[\d,]*)(?![\d,.])(?!\s*(?:년|개월|달|%|프로|퍼))\s*(천|백)?\s*만?)?|(\d[\d,]*)\s*(천만|백만|천|만)(?!\s*(?:명|곳|대|건)))\s*원?")
NOTE = "금리가 끝까지 그대로일 때의 계산이고, 실제 금리는 은행과 신용, 담보에 따라 다릅니다. "
LIMIT = "실제로 빌릴 수 있는 돈은 지역과 소득에 따라 한도가 따로 있으니 은행에서 확인해 보세요. "


def each_month(v, r, n):
    """원리금균등: 다달이 갚는 돈. v원을 연 r%로 n달."""
    x = r / 1200
    return v * x / (1 - (1 + x) ** -n) if x else v / n


def can_borrow(m, r, n):
    """다달이 m원을 갚을 때 빌릴 수 있는 돈."""
    x = r / 1200
    return m * (1 - (1 + x) ** -n) / x if x else m * n


def value(m):
    if m[1]:
        return float(m[1]) * 1e8 + (int(m[2].replace(",", "")) * {"천": 1e7, "백": 1e6}.get(m[3], 1e4) if m[2] else 0)
    return int(m[4].replace(",", "")) * {"천만": 1e7, "백만": 1e6, "천": 1e7, "만": 1e4}[m[5]]


def roles(q):
    """질문에 적힌 돈이 집값인지, 빌리는 돈인지, 가진 돈인지."""
    got = {}
    house = bool(re.search(HOME, q)) and bool(re.search(BUY, q))
    for m in MONEY.finditer(q):
        before, after = q[:m.start()], q[m.end():]
        if re.search(r"(?:월급|연봉|소득|연소득)\S*\s*$|(?:(?<![가-힣])월|한\s*달에?|매달|매월|다달이)\s*$", before) or re.match(r"\s*씩", after):
            continue
        lent = re.match(rf"\s*(?:을|를|만|정도|쯤|은)?\s*(?:{LEND}|받)", after) or re.search(rf"(?:{LEND})(?:을|를|은|금|금은|로)?\s*$", before)
        mine = re.match(r"\s*(?:은|이|을|를|정도|쯤)?\s*(?:있|모았|모은|모아|들고|가지고|내고|현금|내\s*돈)", after) or re.search(r"(?:내\s*돈|현금|모은\s*돈|자기\s*자본|종잣돈|자본금|가진\s*돈)\S*\s*$", before)
        got.setdefault("빌림" if lent else "내돈" if mine else "집값" if house or re.match(r"\s*짜리", after) else "빌림", value(m))
    return got


def income(q):
    """(한 달에 갚을 수 있는 돈, 무엇으로 그렇게 두었는지). 연봉이나 다달이 갚을 돈이 적혀 있지 않으면 None."""
    size = lambda n, u: float(n.replace(",", "")) * {"억": 1e8, "천": 1e7, "천만": 1e7, "백": 1e6, "백만": 1e6}.get(u or "", 1e4)  # noqa: E731
    m = re.search(r"(?:연봉|연\s*소득|월급|월\s*소득|소득|세전)\S*\s*(\d[\d,]*(?:\.\d+)?)\s*(억|천만|백만|천|백|만)?", q)
    if m:
        v, year = size(m[1], m[2]), not re.search(r"월급|월\s*소득", q)
        return (v / 12 if year else v) * SHARE, f"{'연봉' if year else '월급'} {won(v)}의 {SHARE:.0%}" if 1e6 <= v <= 1e10 else None
    m = re.search(r"(?:(?<![가-힣\d])월|한\s*달에?|매달|매월|다달이)\s*(\d[\d,]*)\s*(백만|백|만)?", q)
    return (size(m[1], m[2]), "") if m and re.search(r"얼마(?:까지|나)?\s*(?:를|을)?\s*(?:대출|빌|짜리)|얼마까지|빌릴\s*수|대출\s*(?:얼마|가능|받을)", q) and 1e5 <= size(m[1], m[2]) <= 1e9 else None


def place(q, data):
    """질문이 말한 곳의 (이름, 84㎡ 안팎 아파트의 중간값(원)). 곳을 말하지 않았으면 None, 값을 모르면 (이름, None)."""
    town, nation = data.town, (data.money or {}).get("nation") or {}
    if town is None:
        return None
    said, _ = renamed(re.sub(rf"{MONEY.pattern}|{HOME}", " ", q), nation)
    for ask in (said, living.nicknamed(said, nation)[0]):
        places, _ = town.find(ask)
        if places and not isinstance(places, str):
            c, _ = living.choose(town, places[0])
            if c is None:
                return None
            home = living.price(nation, living.spot(town, *c), c[0])
            return town.label(*c), home and home[0] * 1e4
    return None


def rate(q, d, k="주택담보대출"):
    """(금리, 어떤 금리인지)."""
    m = re.search(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로|퍼(?=\s|$))", q)
    if m and 0 < float(m[1]) <= 30:
        return float(m[1]), f"연 {m[1]}%"
    s = d["달"][k]
    t = max(s)
    return s[t], f"{month(t)} {rates.NAME[k]} 평균({pc(s[t])})"


def by(name):
    """「연 3.5%로」 「…평균(4.96%)으로」."""
    return name + ("로" if name.endswith("%") else "으로")


def years(q):
    m = re.search(r"(?<![\d.])([1-4]?\d|50)\s*년(?!\s*(?:전|월|에|도(?![가-힣])))", q)
    return min(max(int(m[1]), 1), 50) if m else 30


def borrow(q, v, r, name, y, front):
    """빌리는 돈을 알 때. 갚는 법 셋을 나란히."""
    n = y * 12
    same, first = each_month(v, r, n), v / n + v * r / 1200
    only, step = v * r / 1200, v / n * r / 1200
    total = (same * n - v, only * (n + 1) / 2, only * n)
    if re.search(r"원금\s*균등", q):
        text = f"{won(v)}을 {y}년 동안 원금균등으로 갚으면 첫 달에 {won(first)}쯤이고, 다달이 {won(step) if step >= 1000 else f'{step:,.0f}원'}쯤씩 줄어 마지막 달에는 {won(v / n + step)}쯤입니다. {y}년 동안 내는 이자는 모두 {won(total[1])}쯤으로, 다달이 같은 돈을 갚을 때(원리금균등)보다 {won(total[0] - total[1])}쯤 적습니다. "
    elif re.search(r"만기\s*일시|이자만", q):
        text = f"{won(v)}을 빌려 이자만 내면 한 달에 {won(only)}쯤이고, {y}년 뒤에 원금 {won(v)}을 한꺼번에 갚아야 합니다. {y}년 동안 내는 이자는 모두 {won(total[2])}쯤입니다. "
    else:
        text = f"{won(v)}을 빌려 {y}년 동안 갚으면 한 달에 {won(same)}쯤입니다. 원금과 이자를 합쳐 다달이 같은 돈을 갚을 때(원리금균등)이고, {y}년 동안 내는 이자는 모두 {won(total[0])}쯤입니다. 이자만 내면 한 달에 {won(only)}쯤입니다. "
    text += f"금리는 {by(name)} 계산했습니다. " + ("" if re.search(r"\d\s*년", q) else f"기간을 말씀하지 않아 {y}년으로 두었습니다. ") + f"금리가 1%p 오르면 다달이 같은 돈을 갚을 때 {won(each_month(v, r + 1, n) - same)}쯤 더 냅니다. "
    rows = [("다달이 같은 돈(원리금균등)", won(same), won(same), won(total[0])), ("원금을 똑같이 나눠(원금균등)", won(first), won(v / n + step), won(total[1])), ("이자만 내다 끝에 원금", won(only), f"{won(v)}과 이자", won(total[2]))]
    span = [k for k in (10, 15, 20, 30, 40) if k != y] + [y]
    chart = _bar(f"{won(v)}을 갚는 기간마다 한 달에 갚는 돈(원리금균등)", "만 원", [(f"{k}년", round(each_month(v, r, k * 12) / 1e4)) for k in sorted(span)])
    return rates.out(front + text + NOTE, f"{won(v)}을 {y}년 동안 갚을 때 한 달에 내는 돈", _table(["갚는 법", "첫 달", "마지막 달", "이자 모두"], rows), [chart], [a for a in ASKS if a != q][:3]) | {"만약에": _screen(2 * v, v, r, y)}


def _screen(home, v, r, y):
    """「만약에」 화면을 이 조건으로 여는 글(whatif.link와 같은 꼴). 금리를 1%p 올린 것을 옆에 둔다."""
    return f"지금.값={home / 1e4:.10g}&지금.빌림={v / 1e4:.10g}&지금.금리={r:g}&지금.기간={y}&만약에.금리={r + 1:.10g}"


def buy(q, home, spot, had, r, name, y, front):
    """집을 살 때."""
    n = y * 12
    v = had.get("빌림") or (home - had["내돈"] if "내돈" in had else home / 2)
    if v <= 0:
        return _no(f"가진 돈 {won(had['내돈'])}이 집값 {won(home)}보다 많아 빌리지 않아도 됩니다.") | {"예시": ASKS}
    if v > home:
        return _no(f"빌리는 돈 {won(v)}이 집값 {won(home)}보다 많습니다. 금액을 다시 적어 주세요.") | {"예시": ASKS}
    same = each_month(v, r, n)
    how = f"{'나머지 ' if '내돈' in had else '' if '빌림' in had else '절반인 '}{won(v)}"
    house = f"{spot}의 84㎡ 안팎 아파트({won(home)})를" if spot else f"{won(home)}짜리 집을"
    text = f"{house} 사면서 {how}을 빌리면 한 달에 {won(same)}쯤 갚습니다. {by(name)} {y}년 동안 원금과 이자를 합쳐 다달이 같은 돈을 갚을 때(원리금균등)이고, 그동안 내는 이자는 모두 {won(same * n - v)}쯤입니다. "
    if not {"빌림", "내돈"} & set(had):
        text += "얼마를 빌리실지 말씀하지 않아 집값의 절반으로 두었습니다. " + ", ".join(f"{k}0%({won(home * k / 10)})를 빌리면 {won(each_month(home * k / 10, r, n))}" for k in (3, 7)) + "쯤입니다. "
    text += "" if re.search(r"\d\s*년", q) else f"기간은 {y}년으로 두었습니다. "
    text += "집값은 최근 1년 동안 팔린 값의 중간값입니다. " if spot else ""
    text += f"금리가 1%p 오르면 한 달에 {won(each_month(v, r + 1, n) - same)}쯤 더 냅니다. " + NOTE + LIMIT + "취득세와 중개 보수는 넣지 않았고, 사라는 권유가 아닙니다. "
    rows = [(f"{k}0%", won(home * k / 10), won(home * (10 - k) / 10), won(each_month(home * k / 10, r, n))) for k in range(2, 9)]
    chart = _bar(f"집값에서 빌리는 몫마다 한 달에 갚는 돈({y}년)", "만 원", [(f"{k}0%", round(each_month(home * k / 10, r, n) / 1e4)) for k in range(2, 9)])
    out = rates.out(front + text, f"{spot or won(home)} 집을 살 때 한 달에 갚는 돈", _table(["빌리는 몫", "빌리는 돈", "내 돈", "한 달에"], rows), [chart], [a for a in ASKS if a != q][:3])
    return out | {"메모": [f"출처: {rates.CREDIT}" + (", 국토교통부 실거래가" if spot else "")], "만약에": _screen(home, v, r, y)}


def most(q, got, had, r, name, y, front):
    """다달이 갚을 돈이나 연봉으로 거꾸로."""
    m, why = got
    v = can_borrow(m, r, y * 12)
    text = f"한 달에 {won(m)}씩 {y}년 동안 갚으면 {won(v)}쯤을 빌리는 셈입니다. " if not why else f"{why}인 한 달 {won(m)}씩 {y}년 동안 갚는다면 {won(v)}쯤을 빌리는 셈입니다. "
    if "내돈" in had:
        text += f"가진 돈 {won(had['내돈'])}을 더하면 {won(v + had['내돈'])}쯤 하는 집입니다. "
    text += f"금리는 {name}, 갚는 법은 다달이 같은 돈(원리금균등)으로 계산했습니다. " + ("소득에서 얼마를 갚는 데 쓸지는 말씀하지 않아 40%로 두었고, 다른 빚은 없는 것으로 봤습니다. " if why else "") + ("" if re.search(r"\d\s*년", q) else f"기간은 {y}년으로 두었습니다. ")
    text += f"금리가 1%p 높으면 {won(can_borrow(m, r + 1, y * 12))}쯤으로 줄어듭니다. " + LIMIT + "빌리라는 권유가 아닙니다. "
    rows = [(f"{k}년", won(can_borrow(m, r, k * 12)), won(m * k * 12 - can_borrow(m, r, k * 12))) for k in sorted({10, 15, 20, 30, 40, y})]
    chart = _bar(f"한 달에 {won(m)}씩 갚을 때 빌리는 돈", "만 원", [(a, round(can_borrow(m, r, int(a[:-1]) * 12) / 1e4)) for a, *_ in rows])
    return rates.out(front + text, f"한 달에 {won(m)}씩 갚을 때 빌리는 돈", _table(["기간", "빌리는 돈", "이자 모두"], rows), [chart], [a for a in ASKS if a != q][:3])


CHANGE = r"금리\S*\s*(?:\S+\s*){0,3}?(?:(?P<내림>내려|내리|내릴|떨어|낮아)|오르|올라|올리|높아)\S*"


def change(q, data):
    """「금리 내려가면 한 달에 얼마 덜 내?」. 빌린 돈을 말하지 않았으면 1억 원으로 두고, 금리가 바뀔 때 다달이 갚는 돈의 차이를 말한다. 물은 것이 아니면 None."""
    m = re.search(CHANGE, q)
    if not m or not re.search(r"면|때|마다", m[0]) or not re.search(r"얼마|몇|덜|더|줄|늘", q[m.end():]) or not re.search(r"이자|부담|(?<![가-힣])월\s|한\s*달|매달|다달이|덜\s*내|더\s*내|갚", q[m.end():]) or re.search(r"예금|적금|저축|집값|주가|코스피|환율|월세|물가", q):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT) | {"예시": ASKS}
    p = re.search(r"(?<![\d.])(\d(?:\.\d+)?)\s*(?:%\s*p?|퍼센트|프로|퍼(?=\s|$))", m[0])
    p = float(p[1]) if p and 0 < float(p[1]) <= 3 else 1.0
    k = "신용대출" if re.search(r"신용|마통|마이너스", q) else "전세자금대출" if "전세" in q else "변동형 주택담보대출" if "변동" in q else "주택담보대출"
    s = d["달"][k]
    r, v, y, down = s[max(s)], roles(q).get("빌림"), years(q), bool(m["내림"])
    to, n = r - p if down else r + p, y * 12
    if to <= 0:
        return None
    each = (lambda x, z: x * z / 1200) if k in ("전세자금대출", "신용대출") else (lambda x, z: each_month(x, z, n))
    w = v or 1e8
    a, b = each(w, r), each(w, to)
    pay_ = "이자는" if k in ("전세자금대출", "신용대출") else "갚는 돈은"
    text = (f"{won(w)}을 빌렸다면 금리가 {p:g}%p {'내릴' if down else '오를'} 때 한 달에 {won(abs(a - b))}쯤 {'덜' if down else '더'} 냅니다. 한 달에 {pay_} {won(a)}에서 {won(b)}으로 {'줄어듭니다' if down else '늘어납니다'}. "
            + f"지금 금리는 {month(max(s))} {rates.NAME[k]} 평균({pc(r)})으로 두었고, " + (f"{y}년 동안 원금과 이자를 합쳐 다달이 같은 돈을 갚는 것으로 계산했습니다. " if "갚" in pay_ else "이자만 내는 것으로 계산했습니다. ")
            + ("" if v else "빌린 돈이 2억 원이면 두 배, 3억 원이면 세 배입니다. ") + "고정금리로 빌렸으면 시장 금리가 바뀌어도 내는 돈은 그대로입니다. ")
    rows = [(pc(z), won(each(w, z)), "지금" if z == r else ("-" if z < r else "+") + won(abs(each(w, z) - each(w, r)))) for z in (r - 2, r - 1, r - .5, r, r + .5, r + 1, r + 2) if z > 0]
    return rates.out(text, f"금리가 바뀔 때 {won(w)}을 갚는 돈", _table(["금리", "한 달에", "지금보다"], rows), [], [a for a in ASKS if a != q][:3])


def reply(q, data, today):
    if data.live is not None and (r := change(q, data)):
        return r
    if data.live is None or re.search(NOT, q) or not re.search(rf"{HOME}|{LEND}|전세|\d\s*억|원금\s*균등|원리금", q):
        return None
    got, had = income(q), roles(q)
    goal = got and got[1] is not None and re.search(rf"{LEND}|{HOME}|{PAYS}", q) and "집값" not in had and "빌림" not in had and re.search(r"얼마|몇|가능|살\s*수|빌릴\s*수", q)
    buying = not goal and re.search(HOME, q) and re.search(BUY, q) and re.search(PAYS, q) and not re.search(r"전세", q)
    plain = not goal and not buying and "빌림" in had and re.search(rf"{LEND}|갚|상환|원리금|원금\s*균등", q) and re.search(PAYS + TERMS, q)
    if not (goal or buying or plain):
        return None
    at = place(q, data) if buying and "집값" not in had else None
    if buying and not at and "집값" not in had:
        if "빌림" not in had:
            return _no("집값이나 동네를 함께 적어 주시면 한 달에 얼마를 갚는지 계산합니다.") | {"예시": ASKS}
        buying, plain = False, True
    if at and not at[1]:
        return _no(f"{at[0]}의 84㎡ 안팎 아파트는 거래가 적거나 아직 다 모으지 못해 값을 모릅니다. 집값을 적어 주시면 계산합니다.") | {"예시": ASKS}
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT) | {"예시": ASKS}
    if plain and (re.search(r"전세", q) or "이자" in q and not re.search(r"원금\s*균등|만기\s*일시|이자만", q)):
        return rates.pay(q + " 이자", d, ["전세자금대출"] if "전세" in q else ["신용대출"] if re.search(r"신용|마통|마이너스", q) else ["주택담보대출"], "")
    k = "신용대출" if re.search(r"신용|마통|마이너스", q) else "고정형 주택담보대출" if "고정" in q else "변동형 주택담보대출" if "변동" in q else "주택담보대출"
    (r, name), y = rate(q, d, k), years(q)
    front = "앞날의 집값과 금리는 예상하지 않고 지금 값으로 계산합니다. " if re.search(r"내년|앞으로|나중", q) else ""
    if goal:
        return most(q, got, had, r, name, y, front)
    if buying:
        return buy(q, had.get("집값") or at[1], at and at[0], had, r, name, y, front)
    return borrow(q, had["빌림"], r, name, y, front)
