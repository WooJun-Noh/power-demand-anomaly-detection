"""「삼성전자 배당 얼마야?」 「한전 영업이익은?」 「배당수익률이 높은 회사는?」처럼 회사마다의 배당과 실적을 묻는 질문에 답한다.

숫자는 facts/dart.py가 금융감독원 전자공시(OPEN DART)에서 받아 낸 ask/dart.json과, 주가(dashboard/stocks.json)에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
지난 기록만 말한다. 앞으로의 배당과 실적, 어느 회사를 사면 좋은지는 말하지 않는다.
"""

import re

from .facts import BIG, NICK, STOCKS, WAIT, josa, named, out
from .money import _bar, _no, _table

SHEET = "ask/dart.json"
CREDIT = "금융감독원 전자공시시스템(DART) 사업보고서와 분기·반기보고서"
PRICED = CREDIT + ", 금융위원회 주식시세정보(한국거래소)"
ASKS = ["삼성전자 배당 얼마야?", "한국전력 영업이익은?", "배당수익률이 가장 높은 회사는?", "영업이익이 가장 많은 회사는?"]

PAY = r"배당"
WORTH = r"(?<![A-Za-z])(?:PER|PBR|per|pbr)(?![A-Za-z])|주가\s*수익\s*비율|순자산\s*비율|저평가|고평가"
OWE = r"부채\s*(?:비율|총계)?|빚|재무\s*(?:상태|구조|건전)"
EARN = r"실적|매출|영업\s*(?:이익|손실)|순이익|순손실|당기\s*순|(?<![가-힣])[적흑]자(?!동)|얼마\s*(?:를\s*)?(?:벌|남)|돈\s*(?:을\s*)?(?:얼마나?\s*|많이\s*|잘\s*|제일\s*|가장\s*)*벌"
FIRM = r"회사|기업|종목|상장사|주식|(?<![가-힣])곳"
RANK = r"가장|제일|젤|순위|상위|1위|(?:많|높|큰|적|낮|잘|좋은|늘)\S*\s*(?:주는|버는|번|내는|낸)?\s*(?:회사|기업|종목|주식|상장사|곳|데)|톱|top|TOP"
LOW = r"몇\s*(?:곳|개|군데)|적은|적게|낮은|최하위|하위|꼴찌|적자|손실|못\s*(?:번|버는)"
AHEAD = r"앞으로|내년|전망|예상|예측|될까|할까|줄까|늘까|오를까|나올까|받을\s*수|추천|사야|살까|사면\s*좋|유망"
NO_TIP = "지난 기록을 그대로 옮긴 것이고, 사거나 팔라는 뜻이 아닙니다."
METRIC = {"매출": 1, "영업이익": 2, "순이익": 3}
SPAN = {"3분기": "1~9월", "반기": "1~6월", "1분기": "1~3월"}
TOP_N = 200


def won(v):
    """억 원을 읽기 쉽게. 부호는 떼지 않는다."""
    a, sign = abs(v), "-" if v < 0 else ""
    if a >= 1e4:
        return f"{sign}{a / 1e4:,.1f}조 원"
    return f"{sign}{a:,.0f}억 원" if a >= 100 else f"{sign}{a:,.1f}억 원".replace(".0억", "억")


def per(v):
    return f"{v:,.0f}원" if v == int(v) else f"{v:,.2f}원".replace("0원", "원")


def moved(new, old):
    """「12.3% 늘었습니다」. 손실이 끼면 퍼센트로 말할 수 없다."""
    if new is None or old is None:
        return ""
    if old > 0 and new > 0:
        r = (new / old - 1) * 100
        if abs(r) < .05:
            return "거의 같습니다"
        return f"{new / old:.1f}배로 늘었습니다" if r >= 200 else f"{abs(r):.1f}% {'늘었습니다' if r > 0 else '줄었습니다'}"
    if old < 0 < new:
        return "손실에서 이익으로 돌아섰습니다"
    if new < 0 < old:
        return "이익에서 손실로 돌아섰습니다"
    if new < 0 and old < 0:
        return "손실이 줄었습니다" if new > old else "손실이 늘었습니다"
    return ""


def told(key, v):
    """(부르는 말, 값). 손실이면 영업손실이라 한다."""
    return (key.replace("이익", "손실"), won(-v)) if v < 0 and "이익" in key else (key, won(v))


class Firms:
    def __init__(self, d, stocks):
        self.d, self.at, self.price = d, d["회사"], stocks["종목"]
        self.day = f"{stocks['날'][:4]}년 {int(stocks['날'][5:7])}월 {int(stocks['날'][8:])}일"

    def base(self, name):
        """우선주는 본래 회사의 줄을 쓴다. (회사, 우선주인가)."""
        if name in self.at:
            return name, False
        n = re.sub(r"\d?우[A-C]?$", "", name)
        return (n, True) if n != name and n in self.at else (None, False)

    def pay(self, name):
        """[해, 결산월, 주당 셋, 총액 셋, 성향]. 우선주면 우선주의 주당."""
        n, pref = self.base(name)
        p = n and self.at[n][1]
        if not p or pref and not p[5]:
            return None
        return [p[0], p[1], p[5] if pref else p[2], p[3], p[4]]

    def rate(self, name):
        """배당을 지금 주가로 나눈 값(%). 그사이 주식 수가 크게 바뀌었으면(액면분할 등) None. 한 해 사이 조금 바뀐 회사는 배당 총액으로 셈한 주식 수가 지금과 비슷할 때만 쓴다."""
        p, x = self.pay(name), self.price.get(name)
        if not p or not p[2][0] or not x:
            return None
        same = x[5] is not None or p[3][0] and .75 < p[3][0] / p[2][0] / (self.cap(name) / x[1]) < 1.25
        return p[2][0] / x[1] * 100 if same else None

    def cap(self, name):
        """보통주와 우선주를 더한 시가총액(억 원)."""
        return sum(v[2] for k, v in self.price.items() if k == name or k.startswith(name) and re.fullmatch(r"\d?우[A-C]?", k[len(name):]))


def year_of(q, today, last):
    m = re.search(r"(?<!\d)(20\d\d)\s*년?", q)
    if m:
        return int(m[1])
    if re.search(r"재작년", q):
        return today.year - 2
    if re.search(r"(?:작년|지난해)(?!\s*(?:보다|대비|에\s*비|이랑|과|와))", q):
        return today.year - 1
    return None


# ── 배당 ──

def pay_one(q, f, name, today, front):
    p, x = f.pay(name), f.price.get(name)
    if p is None:
        return _no(f"{name}의 배당은 사업보고서에서 찾지 못했습니다. 펀드처럼 사업보고서를 내지 않는 종목이거나 최근에 상장한 회사일 수 있습니다.") | {"예시": ASKS[:3]}
    y, end, v, whole, ratio = p
    want = year_of(q, today, y)
    i = y - want if want is not None else 0
    if i not in (0, 1, 2):
        front += f"{want}년의 배당은 " + ("아직 나오지 않아" if i < 0 else "자료에 없어") + f" {y}년 것으로 답합니다. "
        i = 0
    now, at = v[i], y - i
    if now is None:
        return _no(f"{name}의 {at}년 배당은 자료에 없습니다.") | {"예시": ASKS[:3]}
    m = re.search(r"(?<![\d,.])(\d[\d,]*)\s*(만|천|백)?\s*주(?=[\s를만면가의당씩?]|$|\s*(?:갖|가지|있|사))", q)
    text = f"{josa(name, '은', '는')} {at}년에 배당을 하지 않았습니다. " if not now else f"{josa(name, '은', '는')} {at}년 몫으로 한 주에 {per(now)}을 배당했습니다. "
    if m and now and (n := int(m[1].replace(",", "")) * {"만": 10_000, "천": 1000, "백": 100}.get(m[2], 1)):
        text = f"{name} {n:,}주를 갖고 있었다면 {at}년 몫으로 {n * now:,.0f}원을 받았습니다. 한 주에 {per(now)}이고, 여기서 세금 15.4%를 떼면 {n * now * .846:,.0f}원입니다. "
    r = f.rate(name) if i == 0 else None
    if r is not None and x:
        text += f"{f.day} 종가({x[1]:,}원)로 나눈 배당수익률은 {r:.1f}%입니다. "
    elif i == 0 and now and x:
        text += "그사이 주식 수가 크게 바뀌어, 지금 주가로 나눈 비율은 계산하지 않았습니다. "
    if i < 2 and (old := v[i + 1]) is not None:
        if old and now:
            per_, all_ = now / old, whole[i] / whole[i + 1] if whole[i] and whole[i + 1] else None
            text += f"{at - 1}년({per(old)})보다 {moved(now, old)}. ".replace("보다 거의 같습니다", "과 거의 같습니다")
            if all_ and not .8 < per_ / all_ < 1.25:
                text += f"그사이 주식 수가 달라져 한 주의 배당만으로는 비교하기 어렵습니다. 회사가 나눠 준 돈은 모두 {won(whole[i + 1])}에서 {won(whole[i])}으로 바뀌었습니다. "
        elif now or old:
            text += f"{at - 1}년에는 " + (f"한 주에 {per(old)}을 배당했습니다. " if old else "배당하지 않았습니다. ")
    if now and i == 0 and ratio is not None and 0 < ratio < 1000:
        text += f"그해 순이익의 {ratio:.1f}%를 나눠 준 것입니다. "
    if end != 12:
        text += f"{end}월에 한 해를 마치는 회사라, {at}년은 보고서에 적힌 사업연도입니다. "
    if re.search(r"언제|배당일|배당락|기준일|지급일", q):
        front += "배당을 언제 주는지, 언제까지 갖고 있어야 하는지는 자료에 없습니다. 얼마였는지만 답합니다. "
    if re.search(AHEAD, q):
        front += "앞으로의 배당은 알 수 없어 지난 기록으로만 답합니다. "
    rows = [(f"{y - k}년", per(v[k]) if v[k] else "없음" if v[k] is not None else "-", won(whole[k]) if whole[k] else "-") for k in range(3)]
    bar = [(f"{y - k}년", v[k]) for k in (2, 1, 0) if v[k] is not None]
    return out(front + text + ("분기마다 나눠 준 것까지 모두 더한 값이고, 세금을 떼기 전입니다. 앞으로도 그만큼 준다는 뜻은 아닙니다." if now else ""), f"{name} 배당", PRICED, _table(["해", "한 주에", "모두"], rows),
               [_bar(f"{name} 한 주의 배당", "원", bar)] if len(bar) > 1 and any(b[1] for b in bar) else [], [f"{name} 영업이익은?", *[a for a in ASKS if not a.startswith(name)][:2]])


def pay_many(q, f, names, front):
    got = [(n, f.pay(n), f.rate(n)) for n in names]
    lost = [n for n, p, _ in got if p is None]
    got = [g for g in got if g[1]]
    if not got:
        return _no(f"{', '.join(names)}의 배당은 자료에서 찾지 못했습니다.") | {"예시": ASKS[:3]}
    v = sorted((g for g in got if g[2] is not None), key=lambda g: -g[2])
    zero = [g[0] for g in got if not g[1][2][0]]
    text = (f"배당수익률은 {josa(v[0][0], '이', '가')} {'더' if len(v) == 2 else '가장'} 높습니다. " if len(v) > 1 else "") + "".join(f"{josa(n, '은', '는')} {p[0]}년 몫으로 한 주에 {per(p[2][0])}을 배당했고, 지금 주가로 나누면 {r:.1f}%입니다. " for n, p, r in v)
    text += "".join(f"{josa(n, '은', '는')} 한 주에 {per(p[2][0])}을 배당했습니다. " for n, p, r in got if r is None and p[2][0]) + (f"{josa(', '.join(zero), '은', '는')} 배당하지 않았습니다. " if zero else "") + (f"{josa(', '.join(lost), '은', '는')} 자료에 없습니다. " if lost else "")
    text += "한 주의 값이 회사마다 달라, 한 주에 얼마를 주는지보다 주가에 견준 비율로 비교하는 것이 맞습니다. " + NO_TIP
    return out(front + text, f"{', '.join(names)}의 배당 비교", PRICED, _table(["회사", "한 주에", "배당수익률", "한 해 전"], [(n, per(p[2][0]) if p[2][0] else "없음", f"{r:.1f}%" if r is not None else "-", per(p[2][1]) if p[2][1] else "없음") for n, p, r in got]),
               [_bar("배당수익률", "%", [(n, round(r, 1)) for n, _, r in v])] if len(v) > 1 else [], ASKS[2:])


BANKS = ["KB금융", "신한지주", "하나금융지주", "우리금융지주", "기업은행", "카카오뱅크", "케이뱅크", "BNK금융지주", "iM금융지주", "JB금융지주", "제주은행"]
BANK = r"은행\s*(?:주(?!식?회)|주식|회사|종목|중|가운데|들)|(?:금융|은행)\s*지주|은행(?=\s*배당)"


def pay_rank(q, f, front):
    bank = re.search(BANK, q)
    top = [n for n in list(f.price) if n in f.at and (not bank or n in BANKS)][:TOP_N]
    among = f"은행과 은행을 거느린 금융지주 {len(top)}곳 가운데" if bank else f"시가총액 {TOP_N}위 안에서"
    whole = bool(re.search(r"총액|금액|돈|모두|규모|조\s*원", q)) and not re.search(r"수익률|비율", q)
    grew = bool(re.search(r"늘린|늘어난|늘은|올린|증가|키운", q))
    rows = [(n, f.pay(n), f.rate(n)) for n in top]
    if re.search(r"꾸준|계속|매년|해마다|(?:3|삼|세)\s*(?:년|해)\s*(?:연속|내내|동안|간)", q):
        rows = [g for g in rows if g[1] and all(g[1][2])]
        front += f"{f.d['해'] - 2}년부터 세 해 내내 배당한 회사만 골랐습니다. "
    if grew:
        v = [(n, p, r, (p[2][0] / p[2][1] - 1) * 100) for n, p, r in rows if p and p[2][0] and p[2][1] and p[3][0] and p[3][1] and .8 < p[2][0] / p[2][1] / (p[3][0] / p[3][1]) < 1.25]
        v.sort(key=lambda g: -g[3])
        text = f"{among} 한 주의 배당을 한 해 사이 가장 많이 늘린 회사는 {v[0][0]}입니다({per(v[0][1][2][1])}에서 {per(v[0][1][2][0])}). 그다음은 {', '.join(f'{n}({x:+.0f}%)' for n, _, _, x in v[1:4])}입니다. 두 해 모두 배당한 회사만 비교했고, 그사이 주식 수가 크게 바뀐 회사는 뺐습니다. "
        chart, last, cell = _bar("한 해 사이 늘어난 비율", "%", [(n, round(x)) for n, _, _, x in v[:10]]), "늘어난 비율", lambda g: f"{g[3]:+.0f}%"
    elif whole:
        v = sorted((g for g in rows if g[1] and g[1][3][0]), key=lambda g: -g[1][3][0])
        text = f"{v[0][1][0]}년 몫으로 배당에 가장 많은 돈을 쓴 회사는 {v[0][0]}입니다({won(v[0][1][3][0])}). 그다음은 {', '.join(f'{n}({won(p[3][0])})' for n, p, _ in v[1:4])}입니다. "
        chart, last, cell = _bar("나눠 준 돈", "억 원", [(n, round(p[3][0])) for n, p, _ in v[:10]]), "모두", lambda g: won(g[1][3][0])
    else:
        v = sorted((g for g in rows if g[2]), key=lambda g: -g[2])
        text = f"{among} {f.d['해']}년 배당을 지금 주가로 나눈 값(배당수익률)이 가장 높은 회사는 {v[0][0]}입니다({v[0][2]:.1f}%). 그다음은 {', '.join(f'{n}({r:.1f}%)' for n, _, r in v[1:5])}입니다. "
        once = [n for n, p, _ in v[:5] if p[2][1] is not None and p[2][0] > 2 * p[2][1]]
        text += (f"{josa(', '.join(once), '은', '는')} {f.d['해']}년에 한 해 전의 두 배 넘게 준 것이라, 늘 그만큼 준다고 볼 수 없습니다. " if once else "") + "주가가 떨어져서 비율이 높아진 회사도 있습니다. "
        chart, last, cell = _bar("배당수익률", "%", [(n, round(r, 1)) for n, _, r in v[:10]]), "배당수익률", lambda g: f"{g[2]:.1f}%"
    return out(front + text + NO_TIP, "배당 순위", PRICED, _table(["회사", last, "한 주에", "한 해 전"], [(g[0], cell(g), per(g[1][2][0]), per(g[1][2][1]) if g[1][2][1] else "없음") for g in v[:20]]), [chart], ASKS[:2])


# ── 실적 ──

def keys_of(q):
    got = [k for k, pat in (("매출", r"매출"), ("영업이익", r"영업\s*(?:이익|손실)"), ("순이익", r"순이익|순손실|당기\s*순")) if re.search(pat, q)]
    return got or ["영업이익"]


def span(name, end):
    return SPAN[name] if end == 12 else f"{name}까지"


def earn_one(q, f, name, today, front):
    n, _ = f.base(name)
    a, p, end = (f.at[n][2], f.at[n][3], (f.at[n][1] or [0, 12])[1]) if n else (None, None, 12)
    if not a and not p:
        return _no(f"{name}의 실적은 자료에서 찾지 못했습니다.") | {"예시": ASKS[:3]}
    key = keys_of(q)[0]
    k, y = METRIC[key], year_of(q, today, 0)
    this = f.d["올해"]
    text = ""
    if y is not None and a and a[0] - y in (0, 1, 2):
        i = a[0] - y
        v = a[k][i]
        if v is not None:
            word, say = told(key, v)
            text = f"{n}의 {y}년 {word}은 {say}입니다. ".replace("매출은", "매출은")
            if i < 2 and (c := moved(v, a[k][i + 1])):
                text += f"{y - 1}년({won(a[k][i + 1])})보다 {c}. ".replace("보다 손실에서", "의 손실에서").replace("보다 거의 같습니다", "과 거의 같습니다") if a[k][i + 1] > 0 and v > 0 else f"{y - 1}년에는 {' '.join(told(key, a[k][i + 1]))}이었습니다. "
    else:
        if y is not None:
            front += f"{y}년의 실적은 {'아직 다 나오지 않아 지금까지 나온 것' if y >= this else '자료에 없어 가장 가까운 해의 것'}으로 답합니다. "
        if p and p[k][0] is not None:
            v, old = p[k]
            word, say = told(key, v)
            if re.search(r"적자|손실", q) and v > 0 or re.search(r"흑자", q) and v < 0:
                front += f"{this}년에는 {'적자' if v > 0 else '흑자'}가 아닙니다. "
            text = f"{n}의 {this}년 {span(p[0], end)} {word}은 {say}입니다. "
            if old is not None:
                c = moved(v, old)
                text += f"한 해 전 같은 때({won(old)})보다 {c}. ".replace("보다 거의 같습니다", "와 거의 같습니다") if v > 0 and old > 0 else f"한 해 전 같은 때에는 {' '.join(told(key, old))}이었습니다. "
        if a and a[k][0] is not None:
            word, say = told(key, a[k][0])
            text += f"{a[0]}년 한 해로는 {f'{word} {say}' if word != key or p[k][0] < 0 else say}입니다. " if text else f"{n}의 {a[0]}년 {word}은 {say}입니다. " + (f"{a[0] - 1}년에는 {won(a[k][1])}이었습니다. " if a[k][1] is not None else "")
    if not text:
        return _no(f"{n}의 {key}은 보고서에 따로 적혀 있지 않습니다." + (" 은행과 보험, 증권 회사는 매출액을 적지 않습니다. 영업이익과 순이익은 답할 수 있습니다." if key == "매출" else " 달러처럼 원이 아닌 돈으로 적는 회사일 수 있습니다.")) | {"예시": [f"{n} 영업이익은?", *ASKS[:2]]}
    if a and key == "영업이익" and a[1][0] and a[2][0] and y is None:
        text += f"100원어치를 팔아 {a[2][0] / a[1][0] * 100:.1f}원을 남긴 셈입니다({a[0]}년). " if a[2][0] > 0 else ""
    if re.search(AHEAD, q):
        front += "앞으로의 실적은 알 수 없어 지난 기록으로만 답합니다. "
    if end != 12:
        text += f"{end}월에 한 해를 마치는 회사라 다른 회사와 기간이 다릅니다. "
    cell = lambda v: "-" if v is None else won(v)  # noqa: E731
    rows = ([(f"{this}년 {span(p[0], end)}", *(cell(p[c][0]) for c in (1, 2, 3))), (f"{this - 1}년 {span(p[0], end)}", *(cell(p[c][1]) for c in (1, 2, 3)))] if p else []) + ([(f"{a[0] - i}년", *(cell(a[c][i]) for c in (1, 2, 3))) for i in range(3)] if a else [])
    bar = [(f"{a[0] - i}년", a[k][i]) for i in (2, 1, 0) if a[k][i] is not None] if a else []
    big = max((abs(b[1]) for b in bar), default=0) >= 1e4
    return out(front + text + "자회사까지 더한 연결 재무제표의 값이고, 자회사가 없으면 그 회사만의 값입니다.", f"{n} {key}", CREDIT, _table(["기간", "매출", "영업이익", "순이익"], rows),
               [_bar(f"{n} {key}", "조 원" if big else "억 원", [(x, round(v / 1e4, 1) if big else round(v)) for x, v in bar])] if len(bar) > 1 else [], [f"{n} 배당 얼마야?", f"{n} 주가 어때?", ASKS[3]])


def earn_many(q, f, names, today, front):
    key = keys_of(q)[0]
    k, y = METRIC[key], year_of(q, today, 0)
    got = [(n, *f.at[n][1:]) for n in dict.fromkeys(f.base(x)[0] for x in names) if n]
    part = y is None and all(g[3] and g[3][k][0] is not None for g in got) and len({g[3][0] for g in got}) == 1 and len({(g[1] or [0, 12])[1] for g in got}) == 1
    if part:
        when, v = f"{f.d['올해']}년 {span(got[0][3][0], (got[0][1] or [0, 12])[1])}", [(n, p[k][0], p[k][1]) for n, _, _, p in got]
    else:
        y = y if y is not None and all(g[2] and g[2][0] - y in (0, 1) for g in got) else None
        when = f"{y}년" if y else f"{f.d['해']}년"
        v = [(n, a[k][a[0] - y if y else 0], a[k][(a[0] - y if y else 0) + 1]) for n, _, a, _ in got if a and a[k][0] is not None]
    if len(v) < 2:
        return _no("두 회사의 실적을 나란히 놓을 자료가 모자랍니다." + (" 은행과 보험, 증권 회사는 매출액을 적지 않습니다." if key == "매출" else "")) | {"예시": ASKS[:3]}
    v.sort(key=lambda r: -r[1])
    top = "더" if len(v) == 2 else "가장"
    text = f"{when}에는 모두 {'영업' if key == '영업이익' else '순'}손실을 냈고, {v[0][0]}의 손실이 {top} 작습니다. " if v[0][1] < 0 else f"{when} {key}은 {josa(v[0][0], '이', '가')} {top} 많습니다. "
    text += ", ".join(f"{josa(n, '은', '는')} {won(a) if a >= 0 else won(-a) + ' 손실'}" for n, a, _ in v) + "입니다. "
    text += ("한 해 전 같은 때보다 " if part else "한 해 전보다 ") + ", ".join(f"{josa(n, '은', '는')} {moved(a, b).removesuffix('습니다').replace('늘었', '늘었고').replace('줄었', '줄었고').replace('돌아섰', '돌아섰고')}" for n, a, b in v if moved(a, b)).rstrip("고") + "습니다. " if all(moved(a, b) and "같" not in moved(a, b) for _, a, b in v) else ""
    big = max(abs(r[1]) for r in v) >= 1e4
    return out(front + text + "자회사까지 더한 연결 재무제표의 값입니다.", f"{', '.join(r[0] for r in v)}의 {when} {key}", CREDIT, _table(["회사", when, "한 해 전"], [(n, won(a), won(b) if b is not None else "-") for n, a, b in v]),
               [_bar(f"{when} {key}", "조 원" if big else "억 원", [(n, round(a / 1e4, 1) if big else round(a)) for n, a, _ in v])], [f"{v[0][0]} 배당 얼마야?", ASKS[3]])


def earn_rank(q, f, today, front):
    key, y = keys_of(q)[0], year_of(q, today, 0)
    k, low = METRIC[key], bool(re.search(LOW, q))
    a_ = [(n, *f.at[n][2:]) for n in f.at]
    names = {}
    for x in SPAN:
        c = sum(bool(p and p[0] == x) for _, _, p in a_)
        names[x] = c
    main = max(names, key=names.get)
    if y is None and names[main] > .5 * len(a_):
        when = f"{f.d['올해']}년 {SPAN[main]}"
        v = [(n, p[k][0], p[k][1]) for n, _, p in a_ if p and p[0] == main and p[k][0] is not None]
    else:
        y = y if y is not None and 0 <= f.d["해"] - y <= 1 else f.d["해"]
        when, i = f"{y}년", f.d["해"] - y
        v = [(n, a[k][i], a[k][i + 1]) for n, a, _ in a_ if a and a[0] == f.d["해"] and a[k][i] is not None]
    if m := re.search(r"늘어난|늘은|늘린|증가|성장|좋아진|커진|(줄어든|줄은|감소|나빠진)", q):
        top = set(list(f.price)[:TOP_N])
        v = sorted(((n, a, b) for n, a, b in v if b is not None and n in top), key=lambda r: r[1] - r[2], reverse=not m[1])
        word = "줄어든" if m[1] else "늘어난"
        text = f"시가총액 {TOP_N}위 안에서 {when} {key}이 한 해 전보다 가장 많이 {word} 회사는 {v[0][0]}입니다({won(v[0][2])}에서 {won(v[0][1])}). 그다음은 {', '.join(f'{n}({won(b)}에서 {won(a)})' for n, a, b in v[1:4])}입니다. 몇 배가 됐는지가 아니라 {word} 금액으로 줄 세웠습니다. 작은 이익이 조금만 커져도 몇십 배가 되기 때문입니다. "
        big = max(abs(a - b) for _, a, b in v[:10]) >= 1e4
        return out(front + text + NO_TIP, f"{when} {key}이 많이 {word} 회사", CREDIT, _table(["회사", when, "한 해 전"], [(n, won(a), won(b)) for n, a, b in v[:20]]), [_bar("한 해 전과의 차이", "조 원" if big else "억 원", [(n, round((a - b) / (1e4 if big else 1), 1 if big else None)) for n, a, b in v[:10]])], ASKS[:3])
    v.sort(key=lambda r: r[1], reverse=not low)
    big = max(abs(r[1]) for r in v[:10]) >= 1e4
    if low:
        loss = sum(r[1] < 0 for r in v)
        word = "손실이 가장 큰" if v[0][1] < 0 else f"{key}이 가장 적은"
        text = f"{when} {word} 회사는 {v[0][0]}입니다({won(v[0][1])}). 그다음은 {', '.join(f'{n}({won(a)})' for n, a, _ in v[1:4])}입니다. 실적을 낸 {len(v):,}곳 가운데 {loss:,}곳({loss / len(v) * 100:.0f}%)이 {'영업' if key == '영업이익' else ''}손실을 냈습니다. "
    else:
        text = f"{when} {key}이 가장 많은 회사는 {v[0][0]}입니다({won(v[0][1])}). 그다음은 {', '.join(f'{n}({won(a)})' for n, a, _ in v[1:5])}입니다. 상장회사 {len(v):,}곳을 비교했습니다. "
        if key == "매출":
            text += "은행과 보험, 증권 회사는 매출액을 적지 않아 빠져 있습니다. "
    return out(front + text + "지주회사는 자회사의 것까지 더해져 있습니다. " + NO_TIP, f"{when} {key} 순위", CREDIT, _table(["회사", when, "한 해 전"], [(n, won(a), won(b) if b is not None else "-") for n, a, b in v[:20]]), [_bar(f"{when} {key}", "조 원" if big else "억 원", [(n, round(a / 1e4, 1) if big else round(a)) for n, a, _ in v[:10]])], ASKS[:3])


# ── 주가와 견준 값, 빚 ──

def worth(q, f, names, front):
    rows, said = [], []
    book = bool(re.search(r"PBR|pbr|순자산", q))
    for name in names[:5]:
        n, _ = f.base(name)
        a = n and f.at[n][2]
        cap = f.cap(n) if n else 0
        if not a or not cap:
            continue
        p = f.at[n][3]
        own = (p[4] if p and p[4] else a[4])
        net = a[3][0]
        year = None  # 가장 최근 네 분기의 순이익
        if net is not None and p and None not in p[3] and a[0] == f.d["올해"] - 1:
            year = net - p[3][1] + p[3][0]
        profit = year if year is not None else net
        e, b = cap / profit if profit and profit > 0 else None, cap / own if own and own > 0 else None
        rows.append((n, won(cap), f"{e:.1f}배" if e else "손실", f"{b:.2f}배" if b else "-"))
        said.append((n, e, b, profit, own, year is not None))
    if not rows:
        return _no("그 회사의 이익과 자본을 자료에서 찾지 못했습니다.") | {"예시": ASKS[:3]}
    n, e, b, profit, own, recent = said[0]
    if len(said) > 1:
        i = 2 if book else 1
        text = f"{'PBR' if book else 'PER'}은 " + ", ".join(f"{josa(s[0], '이', '가')} {f'{s[i]:.2f}배' if book and s[i] else f'{s[i]:.1f}배' if s[i] else '손실을 내 계산할 수 없음'}" for s in said) + "입니다. "
    elif book:
        text = f"{n}의 PBR은 {b:.2f}배입니다. 시가총액 {won(f.cap(n))}을 회사의 순자산(자본총계) {won(own)}으로 나눈 값입니다. " if b else f"{josa(n, '은', '는')} 자본이 모두 깎여 PBR을 계산할 수 없습니다. "
    else:
        text = f"{n}의 PER은 {e:.1f}배입니다. 시가총액 {won(f.cap(n))}을 {'최근 네 분기' if recent else '지난 한 해'}의 순이익 {won(profit)}으로 나눈 값입니다. " if e else f"{josa(n, '은', '는')} {'최근 네 분기' if recent else '지난 한 해'}에 순손실({won(-profit)})을 내 PER을 계산할 수 없습니다. " if profit is not None else f"{n}의 순이익은 자료에 없습니다. "
        text += f"PBR은 {b:.2f}배입니다. " if b else ""
    if re.search(r"저평가|고평가|싸|비싸", q):
        front += "주가가 싼지 비싼지는 업종과 앞으로의 이익에 달려 있어 말할 수 없고, 계산한 값만 답합니다. "
    return out(front + text + f"{f.day} 종가로 계산했습니다. 자회사의 다른 주주 몫을 나누지 않아, 증권사가 낸 값과 조금 다를 수 있습니다. " + NO_TIP, f"{', '.join(s[0] for s in said)}의 PER과 PBR", PRICED, _table(["회사", "시가총액", "PER", "PBR"], rows), [], [f"{n} 배당 얼마야?", f"{n} 영업이익은?"])


def owes(q, f, names, front):
    v = []
    for name in names[:5]:
        n, _ = f.base(name)
        a, p = (f.at[n][2], f.at[n][3]) if n else (None, None)
        s = (f"{f.d['올해']}년 {p[0]} 말", p[4], p[5]) if p and p[4] is not None and p[5] is not None else (f"{a[0]}년 말", a[4], a[5]) if a and a[4] is not None and a[5] is not None else None
        if s:
            v.append((n, *s))
    if not v:
        return _no("그 회사의 부채를 자료에서 찾지 못했습니다.") | {"예시": ASKS[:3]}
    say = lambda n, t, own, owe: f"{n}의 부채는 {t} {won(owe)}이고, " + (f"자기 돈(자본 {won(own)})에 견준 부채비율은 {owe / own * 100:,.0f}%입니다. " if own > 0 else "자본이 모두 깎인 상태입니다. ")  # noqa: E731
    return out(front + "".join(say(*x) for x in v) + "부채에는 빌린 돈뿐 아니라 아직 치르지 않은 물건값과 미리 받은 돈도 들어 있습니다. 은행과 보험 회사는 예금과 보험금이 부채로 잡혀 늘 높습니다.", f"{', '.join(x[0] for x in v)}의 부채", CREDIT,
               _table(["회사", "때", "부채", "자본", "부채비율"], [(n, t, won(b), won(a), f"{b / a * 100:,.0f}%" if a > 0 else "-") for n, t, a, b in v]), [_bar("부채비율", "%", [(n, round(b / a * 100)) for n, _, a, b in v if a > 0])] if len(v) > 1 else [], [f"{v[0][0]} 영업이익은?", f"{v[0][0]} 배당 얼마야?"])


EXACT = r"\s*(?P<회사>\S{2,}(?:\s(?!20\d\d|작년|지난해|재작년|올해|최근|당기|영업|순이익|매출|배당|실적)\S+)?)\s+(?:(?:20\d\d\s*년|작년|지난해|재작년|올해|최근)(?:에|의)?\s*)?(?:배당(?:금|수익률)?|매출(?:액)?|영업\s*이익|(?:당기\s*)?순이익|실적)(?:은|는|이|가)?(?:\s*(?:얼마|알려|어때|어땠)\S*)?\s*[?.!]*"


def exact(q, data, today):
    """「영원무역 매출 얼마야?」 「경보제약 영업이익」처럼 상장된 이름을 그대로 적고 실적이나 배당만 물은 것. 이름 속의 무역 · 수출 · 경보 · 파마를 다른 질문으로 읽기 전에 답한다."""
    if data.live is None or not (m := re.fullmatch(EXACT, q)) or re.search(r"(?<!\S)(?:제일|가장)(?!\S)", m["회사"]) or data.town and m["회사"].split()[0] in data.town.at:
        return None
    stocks = data.live.get(STOCKS)
    if not stocks or not next((k for k in stocks["종목"] if k.replace(" ", "").upper() == m["회사"].replace(" ", "").upper()), None):
        return None
    r = reply(q, data, today, True)
    return r if r and r["됨"] else None


def reply(q, data, today, sure=False):
    """sure면 회사 이름인 것을 이미 확인했다."""
    if data.live is None:
        return None
    q = re.sub(r"(?<=[가-힣A-Za-z])(?=(?:배당|매출|영업\s*이익|순이익|실적|부채))", " ", q)
    q = re.sub(r"(?<=당기)\s+(?=순이익)|(?<=무)\s+(?=배당)", "", q)
    said = [k for k, pat in (("배당", PAY), ("값", WORTH), ("실적", EARN), ("빚", OWE)) if re.search(pat, q)]
    if not said or not sure and re.search(r"가게|카페|식당|편의점|매장|무역|수출|재정|국채|가계|가구|전력\s*수요|전기\s*사용|집값|아파트|전세|월세|건강\s*보험|샀으면|샀다면|투자했|(?:주식|주가)\S*\s.*벌|국민\s*연금|나라|정부", q):
        return None
    kind = said[0]
    if kind == "배당" and re.search(r"배당(?:금|수익률|성향)?(?:이|은|란|이란)?\s*(?:뭐|무엇|무슨\s*뜻|뜻)", q):
        return out("배당은 회사가 번 돈의 일부를 주주에게 나눠 주는 것입니다. 한 주에 얼마를 주는지로 말하고, 그것을 주가로 나눈 비율이 배당수익률입니다. 회사 이름을 붙여 물으시면 최근 세 해의 배당을 답합니다.", "배당의 뜻", CREDIT, [], [], ASKS[:3])
    stocks = data.live.get(STOCKS)
    names = named(q, stocks["종목"]) if stocks else []
    ranked = kind == "배당" and re.search(rf"{FIRM}|{BANK}", q) and re.search(r"높|많|큰|꾸준|계속|매년|해마다", q) or re.search(RANK + r"|(?<![가-힣])[적흑]자|손실|늘어난|줄어든|늘린|올린|증가|감소", q) and (kind == "배당" or re.search(FIRM, q))
    if not names and not ranked:
        if kind == "배당" and re.search(r"코스피|코스닥", q):
            return _no("코스피나 코스닥 전체의 배당수익률은 자료에 없습니다. 회사마다의 배당은 답할 수 있습니다.") | {"예시": ASKS[:3]}
        if re.search(r"추천|유망|사야|살까|사면", q):
            return _no("어느 회사를 사면 좋을지는 말하지 않습니다. 지난 기록에서 배당수익률이 높은 회사나, 회사마다의 배당과 실적은 답할 수 있습니다.") | {"예시": [ASKS[2], *ASKS[:2]]}
        if re.search(BIG, q) or kind == "배당" or re.search(r"회사|기업|종목|상장사", q):
            return _no(WAIT) if not stocks else _no("어느 회사인지 상장된 이름을 그대로 적어 주세요. 최근 세 해의 배당과 매출, 영업이익, 순이익을 답할 수 있습니다.") | {"예시": ASKS[:3]}
        return None
    if re.search(r"코스피|코스닥", q) and not names:
        q = re.sub(r"코스피|코스닥", " ", q)
    d = data.live.get(SHEET)
    if not d or not stocks:
        return _no(WAIT)
    f, front = Firms(d, stocks), ""
    if not names:
        if kind in ("값", "빚"):
            return _no("PER과 PBR, 부채비율로 회사를 줄 세우지는 않습니다. 업종마다 보통인 값이 크게 달라 순위로 보면 잘못 읽기 쉽습니다. 회사 이름을 적으시면 그 회사의 값을 답합니다.") | {"예시": ["삼성전자 PER은?", "한국전력 부채비율은?", ASKS[2]]}
        if re.search(AHEAD, q):
            front = "어느 회사가 좋을지는 말하지 않고, 지난 기록으로만 답합니다. "
        return pay_rank(q, f, front) if kind == "배당" else earn_rank(q, f, today, front)
    if kind == "값":
        return worth(q, f, names, front)
    if kind == "빚":
        return owes(q, f, names, front)
    if kind == "배당":
        return pay_one(q, f, names[0], today, front) if len(names) == 1 else pay_many(q, f, names[:5], front)
    return earn_one(q, f, names[0], today, front) if len(names) == 1 else earn_many(q, f, names[:5], today, front)
