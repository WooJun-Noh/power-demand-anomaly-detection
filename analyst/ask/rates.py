"""「대출 금리 요즘 몇 퍼센트야?」 「기준금리 언제 올랐어?」 「3억 빌리면 한 달 이자 얼마야?」에 답한다.

숫자는 facts/stats.py가 한국은행 경제통계(ECOS)에서 받아 낸 ask/rates.json에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
대출과 예금의 금리는 그달에 은행이 새로 빌려주거나 받은 것의 평균이다. 저축은행 · 새마을금고 · 신협 · 상호금융의 것도 있다. 은행마다의 금리는 없고, 앞날과 까닭은 말하지 않는다. 다른 나라의 금리는 policy.py가 답한다.
"""

import re

from . import policy
from .births import i
from .money import _no, _table
from .town import eun

SHEET = "ask/rates.json"
WAIT = "자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
CREDIT = "한국은행 경제통계시스템(ECOS) 금리"
ASKS = ["대출 금리 요즘 몇 퍼센트야?", "기준금리 얼마야?", "예금 금리 올랐어?", "3억 빌리면 한 달 이자 얼마야?"]

PAT = (r"(?<!물)금리|이자율|코픽스|COFIX|cofix|주담대|전세\s*(?:자금\s*)?대출(?![^?]*(?:조건|한도|자격|방법|신청|가능|서류))|"
       r"(?:대출|예금|적금|예적금|통장|빌리\S*|빌린\S*|빌려\S*)[^?]*이자|이자[^?]*(?:대출|예금|적금|예적금|빌리|빌린|빌려)|(?:원리금|이자)[^?]*(?:한\s*달|매달|월)|(?:국고채|국채|회사채)|원리금|카드\s*론|(?:저축\s*은행|새마을\s*금고|신협|상호\s*금융|2\s*금융\S*|은행)[^?]*(?<![가-힣])이자(?!카)")
NOT = r"월세|전환율|도매|SMP|smp|수수료|배당|보험료|금리\s*인하\s*요구|신용\s*(?:점수|등급)|DSR|LTV|한도|자격|서류|조건|신청|가능할까|추천"
OTHERS = [  # (은행이 아닌 곳, 알아듣는 말)
    ("저축은행", r"(?:상호\s*)?저축\s*은행"), ("새마을금고", r"새마을\s*(?:금고)?"), ("신협", r"신협|신용\s*협동\s*조합"), ("상호금융", r"상호\s*금융|(?:단위|지역|동네)\s*(?:농협|수협)|(?:농협|수협)\s*조합|수협(?!\s*은행)"),
]
SECOND = r"(?:제\s*)?(?:2|이)\s*금융(?:권)?"
OURS = r"(?:시중|일반|보통|(?:제\s*)?1\s*금융\S*|그냥)\s*은행|(?:제\s*)?1\s*금융(?:권)?|(?<![가-힣])은행(?=[이은는과와하랑보에\s]|$)"  # 저축은행을 말한 질문에서 은행과 비교하는 말
PEER = {"저축은행 정기예금": "정기예금", "새마을금고 정기예탁금": "정기예금", "신협 정기예탁금": "정기예금", "상호금융 정기예탁금": "정기예금", "저축은행 가계대출": "가계대출", "저축은행 주택담보대출": "주택담보대출", "저축은행 신용대출": "신용대출", "신협 대출": "대출", "새마을금고 대출": "대출", "상호금융 가계대출": "가계대출"}
KINDS = [  # (알아듣는 말, 금리들). 위에서부터. 한 질문에서 여럿이 나오면 견준다
    (r"코픽스|COFIX|cofix", "변동형 주택담보대출"), (r"기준\s*금리|한은\s*금리|한국\s*은행\S*\s*금리|금통위|금융통화위원회", "기준금리"),
    (r"고정(?:형|\s*금리|금리)?", "고정형 주택담보대출"), (r"변동(?:형|\s*금리|금리)?", "변동형 주택담보대출"),
    (r"주담대|주택\s*담보|아파트\s*담보|집\s*담보|담보\s*대출|(?:집|아파트|주택)(?:을|를)?\s*(?:살\s*때\s*|사는\s*|사려\S*\s*|구입\s*)?대출", "주택담보대출"), (r"전세\s*(?:자금\s*)?(?:대출|금리|이자)|버팀목", "전세자금대출"),
    (r"신용\s*(?:대출|금리)|마이너스\s*통장|마통", "신용대출"), (r"중소\s*기업", "중소기업대출"), (r"대기업", "대기업대출"), (r"기업\s*(?:대출|금리)", "기업대출"),
    (r"(?<!예)적금", "적금"), (r"예금|예적금|저축|은행에\s*(?:돈|넣|맡)", "정기예금"),
    (r"국고채\s*10\s*년|국채\s*10\s*년|10\s*년\s*(?:물|짜리)?\s*(?:국고채|국채)", "국고채 10년"), (r"국고채|국채|채권", "국고채 3년"), (r"\bCD\b|양도성", "CD 91일"), (r"회사채", "회사채"),
]
NAME = {"대출": "은행 대출 금리", "가계대출": "은행 가계대출 금리", "주택담보대출": "은행 주택담보대출 금리", "고정형 주택담보대출": "고정형 주택담보대출 금리", "변동형 주택담보대출": "변동형 주택담보대출 금리", "전세자금대출": "은행 전세자금대출 금리",
        "신용대출": "은행 신용대출 금리", "기업대출": "은행 기업대출 금리", "대기업대출": "은행 대기업대출 금리", "중소기업대출": "은행 중소기업대출 금리", "정기예금": "은행 정기예금(1년) 금리", "적금": "은행 정기적금 금리",
        "국고채 3년": "국고채 3년 금리", "국고채 10년": "국고채 10년 금리", "CD 91일": "CD(91일) 금리", "회사채": "회사채(3년, AA-) 금리", "기준금리": "한국은행 기준금리"}
SHORT = {"가계대출": "가계대출", "주택담보대출": "주택담보대출", "고정형 주택담보대출": "고정형", "변동형 주택담보대출": "변동형", "정기예금": "정기예금(1년)", "적금": "정기적금"}
BESIDE = {"가계대출": ["주택담보대출", "전세자금대출", "신용대출"], "주택담보대출": ["고정형 주택담보대출", "변동형 주택담보대출"], "고정형 주택담보대출": ["변동형 주택담보대출"], "변동형 주택담보대출": ["고정형 주택담보대출"], "기업대출": ["대기업대출", "중소기업대출"], "정기예금": ["적금"], "적금": ["정기예금"]}
MINE = "은행이 그달에 새로 빌려준 돈의 평균이라, 실제로 받는 금리는 은행과 신용, 담보에 따라 다릅니다. "
SAVED = "은행이 그달에 새로 받은 돈의 평균이라, 상품마다의 금리와는 다릅니다. 이자에서 떼는 세금은 빼지 않았습니다. "
ELSE_LOAN = "그달에 새로 빌려준 돈의 평균이라, 실제로 받는 금리는 곳마다, 신용과 담보에 따라 다릅니다. "
ELSE_SAVE = "그달에 새로 받은 1년짜리의 평균이라, 곳마다의 금리와는 다릅니다. 이자에서 떼는 세금은 빼지 않았습니다. "
UNION = "상호금융은 농협과 수협, 산림조합 같은 곳의 지역 조합입니다. "
BASE = "기준금리는 한국은행이 정하는 금리로, 은행의 예금과 대출 금리가 이것을 따라 움직입니다. "


def pc(v):
    return f"{v:.2f}%"


def month(t):
    return f"{t[:4]}년 {int(t[4:])}월"


def back(t, n):
    """n달 전."""
    y, m = divmod(int(t[:4]) * 12 + int(t[4:]) - 1 - n, 12)
    return f"{y}{m + 1:02d}"


def moved(a, b):
    """b에서 a로."""
    gap = round(a - b, 2)
    return f"{abs(gap):.2f}%p {'올랐습니다' if gap > 0 else '내렸습니다'}" if gap else ""


def monthly(d, k):
    """{달: 값}. 기준금리는 그달 마지막 날의 값, 시장 금리는 그달 마지막으로 나온 값."""
    if k in d["달"]:
        return d["달"][k]
    if k in d["시장"]:
        return d["시장"][k]["달"]
    out, steps, now = {}, d["기준금리"], d["기준금리 본 날"][:6]
    t, n = steps[0][0][:4] + steps[0][0][5:7], 0
    while t <= now:
        while n + 1 < len(steps) and steps[n + 1][0][:7].replace("-", "") <= t:
            n += 1
        out[t], t = steps[n][1], back(t, -1)
    return out


def out(text, read, lines=(), charts=(), asks=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def draw(title, series):
    xs = sorted(set().union(*(s for _, s in series)))
    return {"꼴": "선", "제목": title, "단위": "%", "x": [f"{t[:4]}-{t[4:]}-01" for t in xs], "값": [{"이름": n, "y": [s.get(t) for t in xs]} for n, s in series]}


def won(v):
    """원을 「124만 원」으로. 백만 원이 안 되면 천 원까지."""
    man, rest = divmod(round(v / 1e4) * 10 if v >= 1e6 else round(v / 1000), 10)
    eok, man = divmod(man, 10000)
    return " ".join(x for x in (f"{eok}억" if eok else "", f"{man:,}만" if man else "", f"{rest},000" if rest and v < 1e6 else "") if x) + ("원" if rest and v < 1e6 else " 원")


def amount(q):
    """「3억」 「2억 5천」 「5000만원」을 원으로. 없으면 None."""
    m = re.search(r"(?<![\d.])(\d+(?:\.\d+)?)\s*억(?:\s*(\d[\d,]*)(?![\d,.])(?!\s*(?:년|개월|달|%|프로|퍼))\s*(천|백)?\s*(?:만)?)?", q)
    if m:
        return float(m[1]) * 1e8 + (int(m[2].replace(",", "")) * {"천": 1e7, "백": 1e6}.get(m[3], 1e4) if m[2] else 0)
    m = re.search(r"(?<![\d.])(\d[\d,]*)\s*(천만|백만|천|만)\s*원?", q)
    return int(m[1].replace(",", "")) * {"천만": 1e7, "백만": 1e6, "천": 1e7, "만": 1e4}[m[2]] if m else None


def pay(q, d, ks, front):
    """빌리거나 맡긴 돈의 이자. 돈이 적혀 있지 않으면 None."""
    v = amount(q)
    if not v or re.search(r"연봉|월급|소득|월\s*\d", q) or not 1e5 <= v <= 1e11 or not re.search(r"이자|원리금|갚|상환", q):
        return None
    k = next((x for x in ks if x in d["달"]), "주택담보대출" if v >= 1e8 else "가계대출")
    s = d["달"][k]
    t = max(s)
    m = re.search(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*(?:%|퍼센트|프로|퍼)", q)
    r = float(m[1]) if m else s[t]
    if not 0 < r <= 30:
        return None
    from_ = f"연 {m[1]}%로" if m else f"{month(t)} {NAME.get(k) or f'{k} 금리'} 평균({pc(r)})으로"
    if k in ("정기예금", "적금") or k.endswith(("정기예금", "정기예탁금")) or re.search(r"예금|맡기|넣어\s*두|넣으면", q):
        if k == "적금" or "적금" in q:
            return None
        gain = v * r / 100
        return out(f"{front}{won(v)}을 {from_} 1년 맡기면 이자는 {won(gain)}쯤입니다. 이자의 15.4%를 세금으로 떼면 {won(gain * .846)}쯤을 받습니다. " + ("" if m else note([k]).split(" 이자에서")[0] + " ") + ("새마을금고와 신협, 상호금융은 조합원이면 세금을 덜 뗄 수 있습니다. " if k in PEER and "저축은행" not in k else ""), f"{won(v)}을 1년 맡겼을 때의 이자", asks=["예금 금리 올랐어?", *ASKS[:2]])
    only = v * r / 1200
    y = re.search(r"(?<!\d)([1-4]?\d)\s*년(?!\s*(?:전|월|에|도))", q)
    y = min(max(int(y[1]), 1), 50) if y else 30 if "주택담보" in k else 0
    n, x = y * 12, r / 1200
    same = v * x / (1 - (1 + x) ** -n) if n else 0
    text = f"{front}{won(v)}을 {from_} 빌리면 이자는 한 달에 {won(only)}쯤입니다. "
    if y and "전세" not in k:
        text += f"{y}년 동안 원금까지 다달이 같은 돈으로 갚으면(원리금균등) 한 달에 {won(same)}쯤이고, {y}년 동안 내는 이자는 모두 {won(same * n - v)}쯤입니다. "
    text += f"금리가 1%p 오르면 이자는 한 달에 {won(v / 1200)}쯤 늘어납니다. " + ("금리가 끝까지 그대로일 때의 계산입니다. " if y and "전세" not in k else "") + ("" if m else note([k]))
    rows = [(pc(z), won(v * z / 1200), *([won(v * z / 1200 / (1 - (1 + z / 1200) ** -n))] if n else [])) for z in (r - 1, r - .5, r, r + .5, r + 1) if z > 0]
    return out(text, f"{won(v)}을 빌렸을 때의 이자", _table(["금리", "이자만", *([f"{y}년 원리금균등"] if n else [])], rows), asks=["주담대 금리 올랐어?", "대출 금리 언제 가장 높았어?", "기준금리 얼마야?"])


def base(q, d, year, mon, n, front):
    """기준금리. 달마다가 아니라 바뀐 날로 말한다."""
    steps, day = d["기준금리"], d["기준금리 본 날"]
    s = monthly(d, "기준금리")
    now, v = steps[-1]
    rows = [(a, pc(b), f"{b - steps[k - 1][1]:+.2f}%p" if k else "-") for k, (a, b) in enumerate(steps)]
    lines = _table(["바뀐 날", "기준금리", "바뀐 폭"], rows[::-1][:30])
    chart = [draw("한국은행 기준금리(달의 마지막 날)", [("기준금리", s)])]
    done = lambda t: out(front + t + BASE, "한국은행 기준금리", lines, chart, ["대출 금리 요즘 몇 퍼센트야?", "기준금리 언제 가장 높았어?", "예금 금리 올랐어?"])  # noqa: E731
    if re.search(policy.TIMES, q) and not mon and (not n or year):
        y = str(year or day[:4])
        text = policy.times([[a[:7], b] for a, b in steps], y, "한국은행", "기준금리", pc)
        return done(text + (f"지금은 {pc(v)}입니다. " if y != day[:4] else ""))
    if year or n:
        t = f"{year or int(day[:4]) - n}{mon or (12 if year else int(day[4:6])):02d}"
        t = min(t, max(s))
        if t not in s:
            return _no(f"기준금리는 {month(min(s))}부터 답할 수 있습니다.") | {"예시": ASKS}
        text = f"{month(t)} 말 기준금리는 {pc(s[t])}였습니다. " if t < max(s) else f"기준금리는 {pc(v)}입니다. "
        if t < max(s):
            text += f"지금은 {pc(v)}로, 그때보다 {moved(v, s[t])}. " if moved(v, s[t]) else f"지금도 {pc(v)}입니다. "
        inside = [r for r in rows if r[0][:4] == t[:4]]
        text += f"그해에는 {', '.join(f'{int(a[5:7])}월 {int(a[8:])}일에 {b}' for a, b, _ in inside)}로 바뀌었습니다. " if inside and year else "그해에는 한 번도 바뀌지 않았습니다. " if year and not mon else ""
        return done(text)
    if re.search(r"언제|마지막", q) and re.search(r"올|오르|인상|내[렸리린]|인하|바뀌|바꿨|변경|변했", q) and not re.search(r"가장|제일|최고|최저|역대", q):
        want = 1 if re.search(r"올|오르|인상", q) else -1 if re.search(r"내[렸리린]|인하", q) else 0
        for k in range(len(steps) - 1, 0, -1):
            gap = steps[k][1] - steps[k - 1][1]
            if not want or gap * want > 0:
                text = f"기준금리를 마지막으로 {'올린' if gap > 0 else '내린'} 날은 {steps[k][0]}입니다. {pc(steps[k - 1][1])}에서 {pc(steps[k][1])}로 {abs(gap):.2f}%p {'올렸' if gap > 0 else '내렸'}습니다. "
                return done(text + (f"지금은 {pc(v)}입니다. " if k < len(steps) - 1 else ""))
    k = len(steps) - 1
    up = steps[k][1] > steps[k - 1][1]
    while k > 1 and (steps[k - 1][1] > steps[k - 2][1]) == up:
        k -= 1
    run = len(steps) - k
    text = f"한국은행 기준금리는 {pc(v)}입니다. {now}에 {pc(steps[-2][1])}에서 {abs(v - steps[-2][1]):.2f}%p {'올랐' if up else '내렸'}습니다. "
    if run > 1:
        text += f"{steps[k][0]}부터 {run}번 잇달아 {'올라' if up else '내려'}, 그 전({pc(steps[k - 1][1])})보다 {abs(v - steps[k - 1][1]):.2f}%p {'높' if up else '낮'}습니다. "
    hi, lo = max(s, key=s.get), min(s, key=s.get)
    peak = f"{min(s)[:4]}년부터 보면 가장 높았던 때는 {month(hi)}({pc(s[hi])}), 가장 낮았던 때는 {month(lo)}({pc(s[lo])})입니다. "
    if re.search(r"가장|제일|최고|최저|역대", q):
        t = lo if re.search(r"낮|최저|적", q) else hi
        return done(f"기준금리가 가장 {'낮' if t == lo else '높'}았던 때는 {month(t)}로 {pc(s[t])}였습니다. {min(s)[:4]}년부터의 자료에서 찾았습니다. 지금은 {pc(v)}입니다. ")
    return done(text + peak)


def note(ks):
    if any(k in PEER for k in ks):
        return (ELSE_SAVE if all(k.endswith(("예금", "예탁금", "적금")) for k in ks) else ELSE_LOAN) + (UNION if any("상호금융" in k for k in ks) else "")
    return SAVED if all(k in ("정기예금", "적금") for k in ks) else MINE if any(k in NAME and "대출" in k for k in ks) else ""


def versus(d, ks, front, want=""):
    """둘 넘게 물었을 때. 같은 달의 값끼리. want는 「높」이나 「낮」이고, 어디가 가장 높은지(낮은지)를 먼저 말한다."""
    ss = {k: monthly(d, k) for k in ks}
    t = min(max(s) for s in ss.values())
    v = sorted(((k, s[t]) for k, s in ss.items()), key=lambda r: -r[1])
    far = any(k in PEER for k in ks)
    label = lambda k: k if k in PEER else f"은행 {SHORT.get(k, k)}" if far and k in d["달"] else SHORT.get(k, k)  # noqa: E731
    a, b = v[0], v[-1]
    gap = round(a[1] - b[1], 2)
    text = f"{month(t)} {'주택담보대출은 ' if {k for k in ks} == {'고정형 주택담보대출', '변동형 주택담보대출'} else ''}{i(label(a[0]))} {label(b[0])}보다 {gap:.2f}%p 높습니다. " if gap else f"{month(t)}에는 금리가 같습니다. "
    text += f"{', '.join(f'{label(k)} {pc(x)}' for k, x in v)}입니다. "
    if want and gap:
        w = v if want == "높" else v[::-1]
        kind = "대출" if "대출" in ks[0] else "예금"
        text = f"{month(t)} {kind} 금리가 가장 {want}은 곳은 {label(w[0][0]).split()[0]}({pc(w[0][1])})입니다. 그다음은 {', '.join(f'{label(k).split()[0]}({pc(x)})' for k, x in w[1:])}입니다. "
    p = back(t, 12)
    if all(p in s for s in ss.values()) and gap:
        old = round(ss[a[0]][p] - ss[b[0]][p], 2)
        text += f"1년 전에는 {f'{i(label(a[0] if old > 0 else b[0]))} {abs(old):.2f}%p 높았습니다' if old else '두 금리가 같았습니다'}. "
    first = max(min(s) for s in ss.values())
    xs = sorted(set.intersection(*(set(s) for s in ss.values())), reverse=True)
    return out(front + text + note(ks), f"{', '.join(label(k) for k in ks)} 금리 비교", _table(["달", *map(label, ks)], [(month(x), *(pc(ss[k][x]) for k in ks)) for x in xs[:36]]), [draw("금리 비교", [(label(k), {x: y for x, y in ss[k].items() if x >= first}) for k in ks])])


def one(q, d, k, year, mon, n, front):
    s = monthly(d, k)
    name, last = NAME.get(k) or f"{k} 금리", max(s)
    if year:
        got = {t: v for t, v in s.items() if t[:4] == str(year)}
        if mon:
            got = {t: v for t, v in got.items() if int(t[4:]) == mon}
        if not got:
            return _no(f"{eun(name)} {month(min(s))}부터 {month(last)}까지 답할 수 있습니다.") | {"예시": ASKS}
        v = sum(got.values()) / len(got)
        when = month(min(got)) if mon else f"{year}년"
        text = f"{when} {eun(name)} 평균 {pc(v)}였습니다. "
        text += "" if mon else f"{month(min(got))} {pc(got[min(got)])}에서 {month(max(got))} {pc(got[max(got)])}로 {moved(got[max(got)], got[min(got)]) or '거의 그대로였습니다'}. " if len(got) > 1 else ""
        text += f"가장 최근인 {month(last)}에는 {pc(s[last])}입니다. " if last not in got else ""
    else:
        v, m1, y1 = s[last], s.get(back(last, 1)), s.get(back(last, 12))
        day = d["시장"][k]["날"] if k in d["시장"] else None
        head = f"{max(day)} {name}는" if day else f"{month(last)} {eun(name)}{'' if k in d['시장'] else ' 평균'}"
        months = bool(re.search(r"지난\s*달|저번\s*달|한\s*달|전월|요즘|최근|요새", q))
        a, b = ((m1, "한 달 전"), (y1, "1년 전")) if months else ((y1, "1년 전"), (m1, "한 달 전"))
        if n and (old := s.get(back(last, 12 * n))):
            text = f"{head} {pc(v)}로, {n}년 전({pc(old)})보다 {moved(v, old)}. " if moved(v, old) else f"{head} {pc(v)}로 {n}년 전과 같습니다. "
            text += f"1년 전({pc(y1)})보다는 {moved(v, y1) or '거의 그대로입니다'}. " if y1 and n != 1 else ""
        elif n:
            return _no(f"{eun(name)} {month(min(s))}부터 {month(last)}까지 답할 수 있습니다.") | {"예시": ASKS}
        elif re.search(r"올[랐라]|오르|오른|내[렸려린]|떨어|변했|높아|낮아|줄었|늘었", q) and a[0]:
            m = moved(v, a[0])
            text = f"{head} {pc(v)}로, {a[1]}({pc(a[0])})보다 {m}. " if m else f"{head} {pc(v)}로 {a[1]}과 같습니다. "
            text += f"{b[1]}({pc(b[0])})보다는 {moved(v, b[0]) or '그대로입니다'}. " if b[0] else ""
        else:
            text = f"{head} {pc(v)}입니다. "
            text += "".join(f"{w}({pc(x)})보다{'는' if n_ else ''} {moved(v, x) or '거의 그대로입니다'}. " for n_, (x, w) in enumerate(((m1, "한 달 전"), (y1, "1년 전"))) if x)
        kin = [(x, d["달"][x].get(last)) for x in BESIDE.get(k, []) if x in d["달"]]
        if kin and all(x[1] for x in kin):
            said = [f"{eun(re.sub(r'[(].*', '', SHORT.get(x, x)))} {pc(w)}" for x, w in kin]
            text += f"{', '.join(said)}입니다. "
        if k in PEER and (w := d["달"][PEER[k]].get(last)) and w != v:
            text += f"{NAME.get(PEER[k]) if PEER[k] != '대출' else '은행 전체 대출 금리'}({pc(w)})보다 {abs(v - w):.2f}%p {'높' if v > w else '낮'}습니다. "
        hi, lo = max(s, key=s.get), min(s, key=s.get)
        ends = f"{min(s)[:4]}년부터 보면 가장 높았던 때는 {month(hi)}({pc(s[hi])}), 가장 낮았던 때는 {month(lo)}({pc(s[lo])})입니다. "
        if re.search(r"언제|역대|최고|최저|가장|제일", q) and not n:
            t = lo if re.search(r"낮|최저|적|싸", q) else hi
            text = f"{i(name)} 가장 {'낮' if t == lo else '높'}았던 때는 {month(t)}로 {pc(s[t])}였습니다. {min(s)[:4]}년부터의 자료에서 찾았습니다. " + text
        else:
            text += ends
    label = SHORT.get(k, k)
    return out(front + text + note([k]), f"{name}{f', {year}년' if year else ''}", _table(["달", label], [(month(t), pc(s[t])) for t in sorted(s, reverse=True)[:36]]), [draw(f"달마다 {name}", [(label, s)])],
               ["예금 금리 올랐어?", "고정금리랑 변동금리 뭐가 더 낮아?", "기준금리 얼마야?"] if "대출" in k else ["대출 금리 요즘 몇 퍼센트야?", "기준금리 얼마야?"])


def reply(q, data, today):
    if data.live is None or not re.search(PAT, q) or re.search(NOT, q):
        return None
    if re.search(r"집값|아파트\s*값|매매가|주가|코스피|환율|물가", q) and not re.search(r"금리(?:가|는|이|도)?\s*(?:얼마|몇|올랐|내렸|어때)|이자", q):
        return _no("금리와 다른 값이 어떻게 엮이는지는 계산해 두지 않았습니다. 금리와 집값, 주가지수는 하나씩 물으시면 답할 수 있습니다.") | {"예시": ["주담대 금리 올랐어?", "인천 집값 요즘 어때?", "코스피 요즘 어때?"]} if "금리" in q else None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT) | {"예시": ASKS}
    if re.search(policy.AWAY, q):
        return policy.reply(q, d, today)
    spots = [k for k, pat in OTHERS if re.search(pat, q)] or ([k for k, _ in OTHERS] if re.search(SECOND, q) else [])
    spots = [k for k in spots if any(x.startswith(k) for x in d["달"])]
    gives = bool(re.search(r"예금|적금|예적금|맡기|통장|이자\S*[^?]*(?:주나|줘|주는|준다|주니|줄까|받)", q)) and not re.search(r"대출|빌리|빌린|빌려|갚|내야", q)
    kinds = not spots and re.search(r"어디\S*|어느\s*(?:곳|데|쪽|게)|무슨\s*은행|어느\s*은행|(?<=\s)(?:제일|가장)\s*(?:높은|많이\s*주는|좋은|싼|낮은)\s*(?:곳|데|은행)", q) and re.search(r"높|낮|많이|더|싸|싼|좋|나[아은]|유리", q) and (gives or re.search(r"대출", q)) and not re.search(rf"{policy.AWAY}|언제|주택담보|주담대|전세|고정|변동|신용\s*대출|차이", q)
    if kinds:  # 「은행 이자 어디가 제일 많이 줘」. 은행마다의 금리는 없으므로 은행과 다른 곳을 견준다
        spots = [k for k, _ in OTHERS if any(x.startswith(k) for x in d["달"])]
    ks, rest = [], re.sub("|".join(p for _, p in OTHERS), " ", q) if spots else q
    for pat, k in KINDS:
        if re.search(pat, rest) and k not in ks:
            ks.append(k)
            rest = re.sub(pat, " ", rest)
    if {"고정형 주택담보대출", "변동형 주택담보대출"} & set(ks) and "주택담보대출" in ks:
        ks.remove("주택담보대출")
    loan = not gives and bool(re.search(r"대출|빌리|빌린|빌려|이자", rest))
    if "정기예금" in ks and loan and re.search(r"대출", rest) and re.search(r"차이|비교|보다|이랑|하고|랑|와|과", q):
        ks.append("가계대출")
    if re.search(r"예대\s*(?:금리|마진)", q):
        ks = ["정기예금", "가계대출"]
    front = ""
    if spots:
        lend = "대출" in rest or bool(re.search(r"빌리|빌린|빌려|이자(?:를|만)?\s*(?:얼마나?\s*)?(?:내[야는고]|갚)", q)) or any("대출" in k for k in ks)
        want = next((x for x in ("주택담보대출", "신용대출") if any(x in k for k in ks)), "") if spots == ["저축은행"] else ""
        if re.search(r"적금", q) and not lend:
            front = "은행이 아닌 곳의 적금 금리는 자료에 없어 1년짜리 예금으로 답합니다. "
        elif lend and spots != ["저축은행"] and re.search(r"주담대|담보|신용\s*대출|전세", q):
            front = "대출의 종류를 나눈 금리는 자료에 없어 대출 전체의 평균으로 답합니다. "
        mine = [next((k for k in (f"{w} {want}", f"{w} 가계대출", f"{w} 대출") if want and k in d["달"] or k in d["달"]), None) if lend else next((k for k in (f"{w} 정기예금", f"{w} 정기예탁금") if k in d["달"]), None) for w in spots]
        ks = [k for k in mine if k]
        front = "은행 이름마다의 금리는 자료에 없어, 은행과 저축은행처럼 종류끼리 비교합니다. " + front if kinds else front
        if kinds and ks or re.search(OURS, re.sub("|".join(p for _, p in OTHERS), " ", q)) and ks:
            ks.append(PEER[ks[0]])
    elif re.search(r"코픽스|COFIX|cofix", q):
        front = "코픽스는 자료에 없어 변동형 주택담보대출 금리로 답합니다. "
    elif re.search(r"버팀목|디딤돌|신생아\s*특례|보금자리|정책\s*(?:대출|자금)|청년\s*(?:전용|전세|도약)", q):
        front = "나라가 정해 두는 정책 상품의 금리는 자료에 없어 은행 평균으로 답합니다. "
        ks = ks or ["주택담보대출"]
    elif re.search(r"저축\s*은행|카드\s*론|현금\s*서비스|캐피탈|보험사|새마을|신협|농협\s*조합|사채|대부|햇살론", q):
        front = "그곳의 금리는 자료에 없어 은행 평균으로 답합니다. "
        ks = [k for k in ks if k != "정기예금" or re.search(r"예금|적금", q)] or ["신용대출"]
    elif re.search(r"국민\s*은행|신한|하나\s*은행|우리\s*은행|농협|기업\s*은행|카카오\s*뱅크|카뱅|토스|케이\s*뱅크|케뱅|은행\s*(?:별|마다)|(?:어느|어떤|무슨|[은는한]\s*)\s*은행|은행\s*(?:중|어디)|어디\s*은행", q):
        front = "은행마다의 금리는 자료에 없어 모든 은행의 평균으로 답합니다. "
        ks = ks or ([] if loan else ["정기예금"])
    if re.search(r"내년|앞으로|예상|예측|전망|미래|(?:오를|내릴|떨어질|올릴|낮아질|높아질|인상할|인하할|오르|내리)\S*까|(?:오르|내리)려나", q):
        front += "앞날의 금리는 예상하지 않아 지금까지의 값으로 답합니다. "
    if re.search(r"왜|이유|원인|까닭|때문", q):
        front += "왜 그런지는 이 자료로 알 수 없어 어떻게 변했는지로 답합니다. "
    if re.search(policy.NEXT, q):
        front += policy.NOT_YET
    if r := pay(q, d, ks, front):
        return r
    if not ks:
        ks = ["가계대출"] if loan else ["기준금리"]
    m, y = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q), re.search(r"(?<!\d)((?:19|20)\d\d)(?!\d)", q)
    n = re.search(r"(?<!\d)(\d{1,2}|십|오)\s*년\s*(?:간|동안|사이|새|전|치|만에)", re.sub(r"(?:국고채|국채)\s*\d+\s*년|\d+\s*년\s*(?:물|짜리)", "", q))
    n = {"십": 10, "오": 5}.get(n[1]) or max(int(n[1]), 1) if n else None
    year = int(y[1]) if y else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) and not re.search(r"(?:작년|지난해)\s*(?:보다|대비|이랑|하고|에\s*비해)|올해|요즘|지금", q) else None
    mon = int(m[1]) if m else None
    if mon and not year:
        last = max(monthly(d, ks[0]))
        year = int(last[:4]) - (mon > int(last[4:]))
        if mon == today.month and year < today.year:  # 「12월 대출 금리」를 12월에 물으면 요즘 값을 물은 것이다
            front += f"{mon}월 값은 아직 나오지 않아 가장 최근인 {month(last)} 값으로 답합니다. "
            year = mon = None
    if len(ks) > 1 and not year and not n:
        return versus(d, ks[:5], front, ("낮" if re.search(r"대출", q) and re.search(r"싸|싼|낮|적|좋|나[아은]|유리", q) else "높") if kinds else "")
    return base(q, d, year, mon, n, front) if ks[0] == "기준금리" else one(q, d, ks[0], year, mon, n, front)
