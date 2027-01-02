"""「지난 주말 미세먼지 어땠어?」 「이번 달 미세먼지 나쁨인 날 며칠이야?」 「올해 서울에서 미세먼지가 가장 심했던 날은?」 — 지나간 날의 하루 평균.

값은 facts/dust_days.py가 날마다 어제 것까지 잇는 ask/dust_days.json(시도와 서울의 구)과 ask/dust_days/<시도 코드>.json(측정소)이다. 물을 때 받는다(live.Missing).
지금과 앞날은 air.py가, 2025년까지의 해와 달은 facts.air가 답한다.
에어코리아의 하루 평균은 변경금지라 그대로 말하고, 측정소끼리나 날끼리 평균을 내지 않는다. 며칠이 「나쁨」이었는지는 센다. 서울 구들의 평균은 제한이 없는 서울시 자료로 낸다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import air, words
from .left import lead
from .live import SIDO, _ok, eun, unread
from .money import _bar, _no, _table
from .spare import Asked, lost_no, one_place

SHEET, PLACES = "ask/dust_days.json", "ev/places.json"
WORD = r"초?미세\s*먼지|초미세|먼지|대기\s*(?:질|오염)|황사"
AIRY = r"공기\s*질|공기[가는도]?\s*(?:질\S*\s*)?(?:(?:제일|가장|많이|더|좀|왜|진짜|정말)\s*)*(?:어땠|나빴|나쁨|나빠졌|좋았|좋아졌|탁했|심했|깨끗했|맑았)|(?:제일|가장)\s*공기"
AHEAD = r"내일|모레|글피|다음\s*(?:주|달|해)|앞으로|예보|예상|예측|내년|(?:할|쁠|될|질|을|올)까|지금|현재|실시간|방금|이따|마스크|평소|보통은|매년|해마다|몇\s*시"
DID = r"[았었였했졌빴땠렸왔]|나쁨(?:인|이던|이었던)?\s*(?:날|일)|심한\s*(?:날|일)|나쁜\s*(?:날|일)|(?:좋음|좋은|깨끗한|맑은)(?:인)?\s*(?:날|일)|며칠|몇\s*(?:일|번)|줄어|늘어"
BEST, WORST = r"좋[은았]|깨끗|맑[은았]|낮[은았]|적[은었]|덜", r"심[한했하]|나[쁜빴쁨]|높[은았]|많[은았이]"
WHEN = r"(?:제일|가장|젤|최고|최악)[^?]*(?:날|언제|때|며칠)|언제[^?]*(?:제일|가장|심|나[쁜빴]|좋|깨끗)|(?:최고|최악)(?:의)?\s*(?:날|미세)"
WHERE = r"(?:제일|가장|젤)[^?]*(?:곳|데|지역|동네|도시|시도|(?<![가-힣])[구시군](?=[은는이가\s?]|$)|(?<=[던한은쁜])\s*[구시군](?=[은는이가\s?]|$)|어디)|어디\S*\s*(?:제일|가장|젤)|어느\s*(?:구|시도|도시|지역|동네|곳)|(?:구|시도|지역)(?:별|마다)"
GRADES, KINDS = air.GRADES, ("초미세먼지", "미세먼지")
EDGE = ((15, 35, 75), (30, 80, 150))
SEOUL = "서울특별시 일별 평균 대기오염도(서울 열린데이터광장, 확정 전 값)"
NATION = "한국환경공단 에어코리아 대기오염통계(확정 전 값이라 나중에 바뀔 수 있음)"
SETTLED = "국립환경과학원 대기오염도 확정자료(공공데이터포털)"
ASKS = ["지난 주말 미세먼지 어땠어?", "이번 달 미세먼지 나쁨인 날 며칠이야?", "올해 서울에서 미세먼지가 가장 심했던 날은?", "어제 부평구 미세먼지 어땠어?"]
RULE = "하루 평균을 반올림한 값이 초미세먼지는 36㎍/㎥, 미세먼지는 81㎍/㎥부터 「나쁨」입니다."
KNOWN = (rf"{air.TALK}|{air.ASK}|{air.WORST}|{WORD}|공기|지난|저번|어제|그제|그저께|최근|요새|요즘|올해|작년|지난해|이번|주말|동안|사이|들어|때|철|연휴|농도|평균|하루|마지막|최고|최악|며칠|비교\w*|대비|보다|언제\w*|이틀|사흘|일주일|보름|"
         r"\w*(?:았|었|였|했|졌|빴|땠|렸|왔)\w*|나쁨\w*|심한|좋음\w*|매우|아주|많이|얼마나|진짜|정말|왜|혹시|정도|기록|날짜|날|일|번|월|년|주|달|봄|여름|가을|겨울|줄\w*|늘\w*|중에?서?|가운데|어느|무슨|보니|던데|거\w*|것\w*")


def grade(v, i):
    return None if v is None else sum(round(v) > e for e in EDGE[i])


class Line:
    """한 곳의 날마다의 값. at은 {이름: {날: ((초미세먼지, 등급), (미세먼지, 등급))}}. 이름은 시도나 구면 하나, 측정소를 볼 때는 여럿이다. 값 없이 등급만 있는 날이 있다."""

    def __init__(self, name, at, credit, note="", half=()):
        self.name, self.at, self.credit, self.note, self.half = name, at, credit, note, set(half)

    def days(self, a, b):
        return sorted({d for v in self.at.values() for d in v if a <= d <= b})

    def cell(self, d, i):
        """그날의 [(이름, 값, 등급)]."""
        return [(k, *v[d][i]) for k, v in self.at.items() if d in v and v[d][i][1] is not None]

    def count(self, a, b, i, low, high=3):
        """{이름: 등급이 low~high인 날들}"""
        return {k: [d for d in sorted(v) if a <= d <= b and v[d][i][1] is not None and low <= v[d][i][1] <= high] for k, v in self.at.items()}

    def has(self, i, a, b):
        return any(v[d][i][1] is not None for v in self.at.values() for d in v if a <= d <= b)

    def sure(self, a, b):
        """그 사이의 날마다 하루 평균의 숫자가 있는가. 등급만 아는 날이 끼면 가장 심했던 날을 하나로 고를 수 없다."""
        return not any(a <= d <= b for d in self.half)

    def cut(self, a, b):
        """그 사이의 값이 하나도 없는 측정소를 뺀 것."""
        return Line(self.name, {k: w for k, v in self.at.items() if (w := {d: x for d, x in v.items() if a <= d <= b})}, self.credit, self.note, self.half)


def spread(block, both=True):
    """{"시작", "곳": {이름: [[초미세먼지], [미세먼지]]}} → Line의 at."""
    start = date.fromisoformat(block["시작"])
    out = {}
    for k, v in block["곳"].items():
        p, q = v if both else (v, [None] * len(v))
        out[k] = {start + timedelta(days=n): ((x, grade(x, 0)), (y, grade(y, 1))) for n, (x, y) in enumerate(zip(p, q)) if x is not None or y is not None}
    return out


def seoul(d):
    """서울 전체는 구들의 평균."""
    if "서울" not in d:
        return {}
    b = d["서울"]
    mean = lambda i: pd.DataFrame({k: v[i] for k, v in b["곳"].items()}, dtype=float).pipe(lambda t: t.mean(axis=1).where(t.count(axis=1) >= 15)).round(1)  # noqa: E731
    v = [[None if pd.isna(x) else float(x) for x in mean(i)] for i in (0, 1)]
    return spread({"시작": b["시작"], "곳": {"서울": v}})["서울"]


def side_line(d, name):
    """시도 하나. 서울은 구의 평균, 나머지는 에어코리아의 하루 평균. 그것이 없는 날은 측정소의 절반이 넘게 든 등급. 2025년까지는 확정된 초미세먼지."""
    half = []
    if name == "서울":
        v, credit = seoul(d), SEOUL
    else:
        v, credit = spread({"시작": d["전국"]["시작"], "곳": {name: d["전국"]["곳"][name]}})[name] if name in d.get("전국", {}).get("곳", {}) else {}, NATION
        c = d.get("세기") or {"곳": {}}
        if name in c["곳"]:
            start = date.fromisoformat(c["시작"])
            for n, day in enumerate(zip(*c["곳"][name])):
                if (t := start + timedelta(days=n)) not in v and any(map(sum, day)):
                    half.append(t)
                    v[t] = tuple((None, middle(x)) for x in day)
    old = spread({"시작": d["확정"]["시작"], "곳": {name: d["확정"]["곳"][name]}}, False)[name] if name in d.get("확정", {}).get("곳", {}) else {}
    return Line(name, {name: old | v}, credit, "", half)


def middle(n):
    """등급마다의 측정소 수 → 절반이 넘는 측정소가 그 등급이거나 더 나쁜 것 가운데 가장 나쁜 등급."""
    total = sum(n)
    return max((g for g in range(4) if sum(n[g:]) * 2 > total), default=None) if total else None


def day_(t, today, near=True):
    word = {1: "어제", 2: "그제"}.get((today - t).days) if near else None
    plain = f"{f'{t.year}년 ' if t.year != today.year else ''}{t.month}월 {t.day}일"
    return f"{word}({plain})" if word else plain


def span(a, b, today):
    if a == b:
        return day_(a, today)
    y = f"{a.year}년 " if a.year != today.year or b.year != a.year else ""
    if a.day == 1 and (b + timedelta(days=1)).day == 1 and a.year == b.year:
        return (y or f"{a.year}년 ").strip() if (a.month, b.month) == (1, 12) else f"{y}{a.month}월" if a.month == b.month else f"{y}{a.month}~{b.month}월"
    if a.year != b.year:
        return f"{y}{a.month}월 {a.day}일~{b.year}년 {b.month}월 {b.day}일"
    return f"{y}{a.month}월 {a.day}~{b.day}일" if a.month == b.month else f"{y}{a.month}월 {a.day}일~{b.month}월 {b.day}일"


def gwa(w):
    """「11월과」 「29일과」 「어제(12월 29일)와」. 받침은 괄호 앞을 본다."""
    code = ord(re.sub(r"\(.*?\)$", "", w)[-1]) - 0xAC00
    return w + ("과" if 0 <= code < 11172 and code % 28 else "와")


def show(cells):
    """[(이름, 값, 등급)] → 「보통」(18~21㎍/㎥)."""
    gs, vs = sorted({g for *_, g in cells}), [round(v) for _, v, _ in cells if v is not None]
    g = "~".join(f"「{air.said(GRADES[x])}」" for x in ([gs[0], gs[-1]] if len(gs) > 1 else gs))
    return g + (f"({min(vs)}㎍/㎥)" if vs and min(vs) == max(vs) else f"({min(vs)}~{max(vs)}㎍/㎥)" if vs else "")


def dates(v, today):
    """날들을 「12월 3일, 4일, 11일」로."""
    out, last = [], None
    for d in v:
        out.append(f"{d.day}일" if last == (d.year, d.month) else day_(d, today, False))
        last = (d.year, d.month)
    return ", ".join(out)


def peak(line, a, b, i, low=False):
    """(날, 이름, 값, 등급). 값이 있는 날이 먼저고, 없으면 등급으로."""
    v = [(g, x if x is not None else -1, d, k) for d in line.days(a, b) for k, x, g in line.cell(d, i)]
    if not v:
        return None
    g, x, d, k = (min if low else max)(v, key=lambda r: (r[0], r[1]))
    return d, k, None if x < 0 else x, g


def wanted(q):
    """세어 달라는 등급 (아래, 위, 부르는 말)."""
    if re.search(r"매우\s*나쁨", q):
        return 3, 3, "매우 나쁨"
    if re.search(r"좋음|(?:좋은|좋았던|깨끗한|깨끗했던|맑은)\s*(?:날|일)", q) and not re.search(r"제일|가장", q):
        return 0, 0, "좋음"
    if re.search(r"보통(?:인|이었던)?\s*날", q):
        return 1, 1, "보통"
    return 2, 3, "나쁨"


def many(line, a, b, i, want):
    """「나쁨」인 날이 며칠인지. 측정소가 여럿이면 측정소마다."""
    n = {k: len(v) for k, v in line.count(a, b, i, *want[:2]).items()}
    if len(n) == 1:
        return f"{next(iter(n.values()))}일"
    if len(set(n.values())) == 1:
        return f"측정소 {len(n)}곳 모두 {next(iter(n.values()))}일"
    if len(n) <= 3:
        return ", ".join(f"{k} 측정소 {x}일" for k, x in n.items())
    return f"측정소마다 달라 {min(n.values())}~{max(n.values())}일"


def one_day(line, d, today):
    have = [(KINDS[i], show(c)) for i, c in enumerate(line.cell(d, i) for i in (0, 1)) if c]
    say = []
    for k, x in have:
        g, _, v = x.partition("(")
        say.append((k, g, v.rstrip(")")))
    if len(say) == 2 and say[0][1] == say[1][1] and "~" not in say[0][1]:
        body = f"초미세먼지와 미세먼지가 모두 {say[0][1]}이었습니다." + (f" 하루 평균은 초미세먼지 {say[0][2]}, 미세먼지 {say[1][2]}입니다." if say[0][2] and say[1][2] else "")
    else:
        body = "하루 평균 " + ", ".join(f"{k}가 {f'{v}로 ' if v else ''}{g}" for k, g, v in say) + "이었습니다."
    return f"{day_(d, today)} {eun(line.name)} {body}"


def few_days(line, a, b, today, i=0):
    """이레까지. 날마다 하나씩."""
    v = line.days(a, b)
    bad = sorted({d for x in line.count(a, b, i, 2).values() for d in x})
    head = f"{span(a, b, today)} {line.name}에서 초미세먼지가 " + (f"「나쁨」인 날은 {dates(bad, today)}입니다." if bad else "「나쁨」인 날은 없었습니다.")
    each = ", ".join(f"{dates([d], today) if n == 0 or d.day == 1 else f'{d.day}일'} {show(c)}" for n, d in enumerate(v) if (c := line.cell(d, i)))
    worse = sorted({d for x in line.count(a, b, 1, 2).values() for d in x})
    tail = "" if not line.has(1, a, b) else f" 알갱이가 더 큰 미세먼지는 {dates(worse, today)}에 「나쁨」이었습니다." if worse else " 알갱이가 더 큰 미세먼지도 「나쁨」인 날이 없었습니다." if not bad else " 알갱이가 더 큰 미세먼지는 「나쁨」인 날이 없었습니다."
    return f"{head} 하루 평균은 {each}입니다.{tail}"


def long(line, a, b, today, want, first="count"):
    """여드레부터. 며칠이 나빴는지와 가장 심했던 날."""
    when, name = span(a, b, today), line.name
    got = line.count(a, b, 0, *want[:2])
    n = many(line, a, b, 0, want)
    days = sorted({d for v in got.values() for d in v})
    text = f"{when} {name}에서 초미세먼지가 「{want[2]}」인 날은 " + ("없었습니다." if not days else (f"{n}({dates(days, today)})" if len(got) == 1 and 1 < len(days) <= 7 and (want[0] or (b - a).days < 14) else f"{dates(days, today)} 하루" if len(got) == len(days) == 1 else n) + "입니다.")
    if line.has(1, a, b):
        ten = line.count(a, b, 1, *want[:2])
        text += " 알갱이가 더 큰 미세먼지" + (f"가 「{want[2]}」인 날은 {many(line, a, b, 1, want)}{f'({dates(big, today)})' if len(ten) == 1 and 1 < len(big := sorted({d for v in ten.values() for d in v})) <= 7 and (b - a).days < 14 else ''}입니다." if any(ten.values()) else "도 없었습니다." if not days else f"는 「{want[2]}」인 날이 없었습니다.")
    if want[0] < 2 and first == "count":
        return text
    low = first == "best"
    top = peak(line, a, b, 0, low)
    best = f"초미세먼지가 가장 {'낮았던' if low else '심했던'} 날은 {day_(top[0], today, False)}이고, " + (f"{f'{top[1]} 측정소의 ' if len(line.at) > 1 else ''}하루 평균이 {round(top[2])}㎍/㎥(「{air.said(GRADES[top[3]])}」)였습니다." if top[2] is not None else f"「{air.said(GRADES[top[3]])}」이었습니다.")
    if not line.sure(a, b) and len(same := [d for d in line.days(a, b) if any(g == top[3] for *_, g in line.cell(d, 0))]) > 1:
        best = f"초미세먼지의 등급이 가장 {'좋았던' if low else '나빴던'} 날은 「{air.said(GRADES[top[3]])}」으로, {f'{dates(same, today)}입니다' if len(same) <= 7 else f'{len(same)}일 있었습니다'}."
    if first in ("best", "worst"):
        return f"{when} {name}에서 {best} {text.replace(f'{when} {name}에서 ', '', 1)}"
    return f"{text} {best}"


def per_day(line, a, b, today):
    v = [d for d in line.days(a, b)]
    cell = lambda d, i: show(c).replace("「", "").replace("」", "") if (c := line.cell(d, i)) else "-"  # noqa: E731
    lines = _table(["날", "초미세먼지", "미세먼지"], [(f"{d.month}/{d.day}" if len(v) < 60 else f"{d}", cell(d, 0), cell(d, 1)) for d in v[-62:]])
    nums = [(f"{d:%Y-%m-%d}", max(x)) for d in v if (x := [c[1] for c in line.cell(d, 0) if c[1] is not None])]
    chart = [_bar(f"{line.name} 하루 평균 초미세먼지" + ("(가장 높은 측정소)" if len(line.at) > 1 else ""), "㎍/㎥", [(f"{int(k[5:7])}/{int(k[8:])}", round(x)) for k, x in nums])] if 1 < len(nums) <= 31 else \
        [{"꼴": "선", "제목": f"{line.name} 하루 평균 초미세먼지", "단위": "㎍/㎥", "x": [k for k, _ in nums], "값": [{"이름": "실제", "y": [round(x) for _, x in nums]}]}] if len(nums) > 31 else []
    return lines, chart


def finish(text, title, lines, a, b, credit, sheet=(), charts=()):
    charts = [c for c in charts if any(y for v in c["값"] for y in v["y"])]  # 「나쁨」인 날이 하나도 없으면 0만 늘어선 그림이 된다
    r = _ok(" ".join(text.split()), title, credit, list(sheet), list(charts), ASKS)
    if a <= date(2025, 12, 31) and credit != SETTLED:
        r["메모"].append(f"2025년까지의 값은 {SETTLED}입니다." if credit != SEOUL or a < date(2025, 1, 1) else "2025년 값도 같은 자료에서 가져왔습니다.")
    r["메모"].append(RULE)
    if any(a <= d <= b for x in lines for d in x.half):
        r["메모"].append("에어코리아가 시도의 하루 평균을 최근 한 달 것만 주어, 그 앞의 날은 측정소의 절반이 넘게 든 등급으로 셌습니다.")
    if any(len(x.at) > 1 for x in lines):
        r["메모"].append("측정소마다 잰 하루 평균이고, 측정소끼리 평균은 내지 않았습니다.")
    return r


# ── 여러 곳 ──────────────────────────────────────────────────────

def rank(rows, a, b, today, where, q, what="곳"):
    """어디가 가장 심했나. rows는 [Line]."""
    good, when = bool(re.search(BEST, q)) and not re.search(WORST, q), span(a, b, today)
    short = (b - a).days < 7
    out = []
    for x in rows:
        top = peak(x, a, b, 0)
        if top:
            out.append((x, max(map(len, x.count(a, b, 0, 2).values())), top, sum(c[1] or 0 for d in x.days(a, b) for c in x.cell(d, 0)[:1])))
    if len(out) < 2:
        return None
    if good and not short or not all(x.sure(a, b) for x in rows):  # 등급만 아는 날이 있으면 날수로만 비교한다
        days = lambda x, g: max(map(len, x.count(a, b, 0, g, 3 if g == 2 else g).values()))  # noqa: E731
        n = {r[0].name: (r[1], days(r[0], 1), days(r[0], 0)) for r in out}
        i = 2 if good else 0 if max(v[0] for v in n.values()) else 1
        order = sorted(n, key=lambda k: (n[k][2], -n[k][0]) if good else n[k][:2], reverse=True)
        word = ("나쁨", "보통", "좋음")[i]
        text = (f"{when} {where}에서 " + ("초미세먼지가 「나쁨」인 날은 하루도 없었습니다. " if i == 1 else "초미세먼지가 ") + f"「{word}」인 날이 가장 많았던 {eun(what)} {order[0]}({n[order[0]][i]}일)입니다. "
                f"그다음은 {', '.join(f'{k}({n[k][i]}일)' for k in order[1:4])}입니다. {len(n)}곳을 비교했습니다." + (" 「나쁨」인 날수가 같으면 「보통」인 날이 많은 순서입니다." if i == 0 and n[order[0]][0] == n[order[1]][0] else ""))
        return text, _table([what, "나쁨", "보통", "좋음"], [(k, *(f"{x}일" for x in n[k])) for k in order[:30]]), [_bar(f"{where} 초미세먼지 「{word}」인 날", "일", [(k, n[k][i]) for k in order[:10]])]
    key = lambda r: (r[2][3], r[2][2] or 0) if short else (r[1], r[2][3], r[2][2] or 0)  # noqa: E731
    out.sort(key=key, reverse=not good)
    val = lambda r: f"{f'{round(r[2][2])}㎍/㎥, ' if r[2][2] is not None else ''}「{air.said(GRADES[r[2][3]])}」" + (f", {r[2][0].day}일" if a != b else "")  # noqa: E731
    if short:
        text = (f"{when} {where}에서 하루 평균 초미세먼지가 가장 {'낮았던' if good else '높았던'} {eun(what)} {out[0][0].name}({val(out[0])})입니다. "
                f"그다음은 {', '.join(f'{r[0].name}({val(r)})' for r in out[1:4])}입니다. {len(out)}곳을 비교했습니다.")
        if a != b:
            text += " 날마다의 값 가운데 가장 높은 것으로 비교했습니다."
    else:
        text = (f"{when} {where}에서 초미세먼지가 「나쁨」인 날이 가장 많았던 {eun(what)} {out[0][0].name}({out[0][1]}일)입니다. "
                f"그다음은 {', '.join(f'{r[0].name}({r[1]}일)' for r in out[1:4])}입니다. {len(out)}곳을 비교했습니다.")
        if len({r[1] for r in out[:2]}) == 1:
            text += " 날수가 같으면 가장 심했던 날의 값으로 순서를 정했습니다."
    sheet = _table([what, "나쁨", "가장 심했던 날", "그날"], [(r[0].name, f"{r[1]}일", f"{r[2][0].month}/{r[2][0].day}", (f"{round(r[2][2])} " if r[2][2] is not None else "") + f"({air.said(GRADES[r[2][3]])})") for r in out[:30]])
    chart = _bar(f"{where} 초미세먼지", "㎍/㎥", [(r[0].name, round(r[2][2])) for r in out[:10]]) if short and all(r[2][2] is not None for r in out[:10]) else _bar(f"{where} 초미세먼지 「나쁨」인 날", "일", [(r[0].name, r[1]) for r in out[:10]])
    return text, sheet, [chart]


def nation(d, q, a, b, today, want):
    """곳을 말하지 않았을 때. 시도 17곳을 함께 본다."""
    rows = [side_line(d, k) for k in sorted({*d.get("전국", {}).get("곳", {}), *d.get("확정", {}).get("곳", {})})]
    rows = [x for x in rows if len(x.days(a, b)) >= .8 * ((b - a).days + 1)]
    if len(rows) < 10:
        return None
    when, credit = span(a, b, today), SETTLED if b <= date(2025, 12, 31) else NATION + ", " + SEOUL
    if re.search(WHEN, q) and a != b and not re.search(WHERE, q):
        by = {x: [(r.name, *c[1:]) for r in rows for c in r.cell(x, 0)] for x in sorted({t for r in rows for t in r.days(a, b)})}
        low = bool(re.search(BEST, q)) and not re.search(WORST, q)
        score = {t: (sum(g > 1 for *_, g in v), sum(g > 0 for *_, g in v), max((x or 0) for _, x, _ in v)) for t, v in by.items()}
        t = (min if low else max)(score, key=score.get)
        v = sorted(by[t], key=lambda r: (-r[2], -(r[1] or 0)))
        bad = [k for k, _, g in v if g > 1]
        text = f"{when} 전국에서 초미세먼지가 가장 {'낮았던' if low else '심했던'} 날은 {day_(t, today, False)}입니다. "
        text += (f"시도 {len(v)}곳 가운데 {len(bad)}곳이 「나쁨」 이상이었습니다({', '.join(bad[:8])}{' 등' if len(bad) > 8 else ''})." if bad else f"「나쁨」인 시도는 없었고, 「좋음」이 {sum(g == 0 for *_, g in v)}곳이었습니다.")
        if v[0][1] is not None and not low:
            text += f" 가장 높았던 곳은 {v[0][0]}({round(v[0][1])}㎍/㎥)입니다."
        text += " 동네나 시도 이름을 넣으면 그곳의 날을 찾아 드립니다."
        return finish(text, f"전국에서 초미세먼지가 가장 {'낮았던' if low else '심했던'} 날", rows, a, b, credit, _table(["곳", "초미세먼지"], [(k, show([(k, x, g)]).replace("「", "").replace("」", "")) for k, x, g in v]))
    if (got := rank(rows, a, b, today, "전국", q, "시도")) and re.search(WHERE, q):
        return finish(got[0], f"{when} 시도마다의 초미세먼지", rows, a, b, credit, *got[1:])
    n = {r.name: sum(map(len, r.count(a, b, 0, *want[:2]).values())) for r in rows}
    order = sorted(n, key=lambda k: -n[k])
    if a == b:
        cells = {r.name: r.cell(a, 0)[0] for r in rows if r.cell(a, 0)}
        by = {g: [k for k, c in cells.items() if c[2] == g] for g in range(4)}
        worst = max(cells.values(), key=lambda c: (c[2], c[1] or 0))
        bad = by[3] + by[2]
        text = f"{day_(a, today)} 전국에서 하루 평균 초미세먼지가 「나쁨」 이상인 시도는 " + (f"{len(bad)}곳({', '.join(bad)})이었습니다. " if bad else "없었습니다. ")
        text += (f"{len(cells)}곳 모두 「좋음」이었습니다. " if len(by[0]) == len(cells) else f"「보통」이 {len(by[1])}곳, 「좋음」이 {len(by[0])}곳입니다. ") + (f"가장 높았던 곳은 {worst[0]}({round(worst[1])}㎍/㎥)입니다." if worst[1] is not None else "")
        sheet = _table(["곳", "초미세먼지", "미세먼지"], [(k, *(show(x).replace("「", "").replace("」", "") if (x := next(r for r in rows if r.name == k).cell(a, i)) else "-" for i in (0, 1))) for k in sorted(cells, key=lambda k: (-cells[k][2], -(cells[k][1] or 0)))])
        return finish(text + " 동네는 「어제 부평구 미세먼지 어땠어?」처럼 이름을 넣어 물어보세요.", f"{when} 전국의 미세먼지", rows, a, b, credit, sheet, [])
    none = [k for k in order if not n[k]]
    if most := n[order[0]]:
        tops = [k for k in order if n[k] == most]
        next_ = [k for k in order[len(tops):len(tops) + 3] if n[k]]
        text = f"{when}에 초미세먼지가 「{want[2]}」인 날이 가장 많았던 시도는 {f'{most}일씩인 ' if len(tops) > 1 else ''}{', '.join(tops)}{'' if len(tops) > 1 else f'({most}일)'}입니다. " + (f"그다음은 {', '.join(f'{k}({n[k]}일)' for k in next_)}입니다. " if next_ and len(tops) < 4 else "")
        text += f"하루도 없었던 시도는 {len(none)}곳({', '.join(none[:6])}{' 등' if len(none) > 6 else ''})입니다. " if none else f"가장 적은 곳은 {order[-1]}({n[order[-1]]}일)입니다. "
    else:
        text = f"{when}에 초미세먼지가 「{want[2]}」인 날은 시도 {len(rows)}곳 어디에도 없었습니다. "
    if got and want[0] > 1 and all(x.sure(a, b) for x in rows):
        tops = sorted(((x, p) for x in rows if (p := peak(x, a, b, 0))), key=lambda r: (r[1][3], r[1][2] or 0))[-1]
        if tops[1][2] is not None:
            text += f"하루 평균이 가장 높았던 것은 {day_(tops[1][0], today, False)}의 {tops[0].name}({round(tops[1][2])}㎍/㎥)입니다. "
    text += "동네 이름을 넣어 물어보시면 그곳의 날마다 값을 알려 드립니다."
    sheet = got[1] if got and want[0] > 1 else _table(["시도", want[2]], [(k, f"{n[k]}일") for k in order])
    return finish(text, f"{when} 시도마다 초미세먼지 「{want[2]}」인 날", rows, a, b, credit, sheet, [_bar(f"{when} 초미세먼지 「{want[2]}」인 날", "일", [(k, n[k]) for k in order[:12]])])


# ── 묻는 곳 ──────────────────────────────────────────────────────

def pick(a, d, files, names, q, ps):
    """질문이 말한 곳의 Line. 못 찾으면 까닭이 든 답."""
    a.city = air.merged(a, q, names)
    if a.city:
        return side_line(d, a.city)
    zone = {r for r in names if not a.side or r[:2] == a.side}
    if no := one_place(a, zone) or lost_no(a):
        return no
    if not a.at:
        return side_line(d, SIDO[a.side])
    z = a.at[0][0]
    if z[:2] == "36":
        return side_line(d, "세종")
    side = SIDO[z[:2]] if z[:2] != "12" else "광주" if names[z][0].endswith("구") else "전남"
    if z[:2] == "11":
        gu = names[z][0]
        if gu not in d.get("서울", {}).get("곳", {}):
            return side_line(d, "서울")
        note = f"{a.where()}의 값은 따로 없어 {gu} 전체로 답합니다. " if a.dongs else ""
        if ps[0][0] < date.fromisoformat(d["서울"]["시작"]):
            x = side_line(d, "서울")
            x.note = f"{d['서울']['시작'][:4]}년 앞의 날마다 값은 구로 나뉘어 있지 않아 서울 전체로 답합니다. "
            return x
        return Line(gu, {gu: spread({"시작": d["서울"]["시작"], "곳": {gu: d["서울"]["곳"][gu]}})[gu]}, SEOUL, note)
    f = files.get(f"ask/dust_days/{z[:2]}.json")
    if not f or ps[0][1] < date.fromisoformat(f["시작"]):  # 측정소의 값이 닿지 않는 때
        x = side_line(d, side)
        x.note = f"그때의 날마다 값은 시도까지만 나뉘어 있어 {side} 전체로 답합니다. "
        return x
    rows = [[*v[:3], k, v[3]] for k, v in f["자리"].items() if k in f["곳"]]
    v, where, note = air.area(a, rows, "측정소가")
    if not v:
        return side_line(d, side)
    if where in SIDO.values():  # 그 시군구에 측정소가 하나도 없다
        x = side_line(d, side)
        x.note = f"{a.where()}에는 측정소가 없어 {side} 전체로 답합니다. "
        return x
    keep = {r[3] for r in v}
    return Line(where, spread({"시작": f["시작"], "곳": {k: f["곳"][k] for k in f["곳"] if k in keep}}), NATION, note)


def back(d):
    """한 해 앞의 같은 날."""
    return d.replace(year=d.year - 1, day=28 if (d.month, d.day) == (2, 29) else d.day)


def periods(q, today, last):
    """질문이 말한 때들과, 때를 짐작했을 때 앞에 붙일 말."""
    from .old_air import both_years
    from .planner import _periods
    s = re.sub(rf"{WORD}|공기", " ", words.spell(q))
    if "주말" in s and not re.search(r"(?:지난|저번|지지난|이번)\s*주말|\d", s):
        s = s.replace("주말", "지난 주말")
    if today.weekday() < 5:
        s = re.sub(r"이번\s*주말", "지난 주말", s)
    hours = pd.Series(0.0, index=pd.date_range("2023-01-01", last))
    bare = words.plain("날씨 " + s, today, hours, hours)
    ps = both_years(bare, _periods(bare, today, last), today, last)
    if len(ps) == 1 and ps[0][0].year == today.year and re.search(r"(?:작년|지난해)\S*\s*(?:이맘때\S*|같은\s*\S+|\d+월\S*|(?:봄|여름|가을|겨울)\S*)?\s*(?:보다|비교|대비|비하|비해)?", s) and re.search(r"보다|비교|대비|비하|비해|이랑|하고|[과와]\s", s):  # 「올겨울 작년보다 심해?」
        ps = [ps[0], tuple(back(d) for d in ps[0])]
    if len(ps) == 2 and (new := max(ps))[1] > last and min(ps)[0] == back(new[0]):  # 아직 안 끝난 때는 한 해 앞의 것도 같은 날까지만 본다
        ps = [(new[0], last), (back(new[0]), back(last))]
    if not ps and re.search(r"최근|요즘|요새|근래|며칠\s*전", q):
        return [(last - timedelta(days=13), last)], "최근 두 주를 봤습니다. "
    return ps, ""


def about(q):
    return (re.search(WORD, q) or re.search(AIRY, q)) and not re.search(r"집값|아파트|전세|매매|주식|관련주|공기\s*(?:업|청정|압|총)|먼지\s*(?:털|청소)|전기(?!차)|전력|수요(?!일)|도매|SMP", q)


def reply(q, data, now):
    """지나간 날의 미세먼지. 다른 곳이 답할 질문이면 None."""
    q = " ".join(q.split())
    if data.live is None or not about(q) or re.search(AHEAD, re.sub(r"보통(?:인|이었던)\s*날", "", q)):
        return None
    today = now.date()
    end = re.search(r"마지막으로|(?:가장|제일)\s*최근|언제\s*(?:까지|마지막)", q)
    try:
        ps, front = periods(q, today, today - timedelta(days=1))
    except ValueError:
        return None
    if not ps and not end:
        return None
    past = re.search(DID, q)
    if not past and not re.search(r"년|지난|저번", q) and re.search(r"내일|모레|글피|[흘새] 뒤", air.dated(q, today)):  # 12월 30일에 물은 「1월 2일 미세먼지」는 지난 1월이 아니라 사흘 뒤다
        return None
    if ps and not end:
        if all(b < date(2026, 1, 1) and a.day == 1 and (b + timedelta(days=1)).day == 1 for a, b in ps):  # 확정된 해와 달은 facts.air가 달마다 정리한 표로 답한다
            return None
        if any(a == b == today for a, b in ps) and len(ps) == 1:
            return None
        if not past and not re.search(r"어제|그제|그저께|지난|저번|최근|올해|올\s*(?:봄|여름|가을|겨울)|이번\s*(?:달|봄|여름|가을|겨울|주\s*[월화수목금토일]요일)|\d+\s*일|째\s*주", q):  # 「3월 미세먼지」 「봄에 미세먼지 심해?」는 해마다의 버릇을 묻는 말이다
            return None
        if re.search(r"이번\s*주(?!\s*말)", q) and not past and "보다" not in q and not (len(ps) == 1 and ps[0][1] < today and re.search(r"[월화수목금토일]요일", q)):  # 「이번 주 미세먼지 어때?」는 예보
            return None
    d, names = data.live.get(SHEET), data.live.get(PLACES) or {}  # 미리 셈할 때(ready.py)는 시군구 이름이 없어 전국과 시도만 답한다
    if not d:
        return _no("날마다의 미세먼지 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    q = re.sub(r"황사", "미세먼지", q) if (yellow := "황사" in q) else q
    clean = re.sub(rf"(?<![가-힣])(?:애|아이|아기|강아지|가족)\S*\s+(?:데리|함께|같이)\S*|(?:나갔|나갔다|놀러|다녀|놀았|뛰었|걸었)\S*|크리스마스\s*(?:이브)?|성탄절?|올(?=\s*(?:봄|여름|가을|겨울))|(?:첫|둘|셋|넷)째\s*주|\d+\s*(?:주|일|달|개월)\s*(?:동안|간|사이|내내)|(?<=\s)(?:동안|내내)(?=\s)|설날|추석|연휴|(?:지지난|지난|저번|이번)?\s*주말|(?:이번|지지난|지난|저번)\s*[주달]|(?:작|재작)년|올해|지난해|\d+\s*[년월일]|[월화수목금토일]요일|{WORD}|공기\S*", " ", q)
    parts = [x for p in re.split(air.PAIR, clean) if (x := Asked(p, names)).any]
    one = Asked(re.sub(air.PAIR, " ", clean) if len(parts) < 2 else clean, names)
    if len(parts) < 2 and one.lost:
        return lost_no(one)
    left = unread(one.rest, KNOWN)
    if left and not names:
        return _no("동네 이름의 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    if left and not one.any and re.search(r"(?:[구시군동읍면리도섬역]|마을|동네|우리|근처|여기)$", left[0]):
        return _no(f"「{left[0]}」{eun(left[0])[len(left[0]):]} 찾지 못했습니다. 시, 구, 동 이름으로 물어보세요. 예: 「{ASKS[3]}」") | {"예시": ASKS}
    if rain := [w for w in left if w in ("비", "눈", "바람")]:  # 「어제 비 와서 미세먼지 줄었어?」
        left = [w for w in left if w not in rain and not re.match(r"[와오온왔내불]", w)]
        front = f"{rain[0]}{'가' if rain[0] == '비' else '이'} 얼마나 줄였는지는 따로 가려내지 못해 미세먼지 값만 답합니다. " + front
    front = lead(left) + ("황사인지는 자료에 없어 미세먼지로 답합니다. " if yellow else "") + front
    want = wanted(q)
    if end:
        return latest(d, one, data.live, names, q, today, front, want)
    with_today = [p for p in ps if p[0] == p[1] == today]
    ps = [p for p in ps if p not in with_today]
    if with_today:
        return beside_today(d, one, data, names, q, now, ps, front)
    lines = []
    for x in parts if len(parts) > 1 else [one] if one.any else []:
        got = pick(x, d, data.live, names, x.said if hasattr(x, "said") else q, ps)
        if isinstance(got, dict):
            return got
        lines.append(got)
    last = max(max(x.days(date(2023, 1, 1), today), default=date(2023, 1, 1)) for x in lines or [side_line(d, "서울")])
    begun = [p for p in ps if p[0] <= last]
    if not begun and air.dated(q, today) != q:  # 「1월 5일 미세먼지」처럼 날짜로 말한 앞날은 air가 예보와 예측으로 답한다
        return None
    if len(begun) < len(ps):
        return _no(f"그날의 하루 평균은 아직 나오지 않았습니다. {day_(last, today)}까지 있습니다. 지금 값은 「지금 미세먼지 어때?」로 물어보세요.") | {"예시": ASKS}
    ps = [(a, min(b, last)) for a, b in ps]
    if len(ps) == 2:
        return versus(d, lines, ps, today, front, q, len(parts) > 1)
    a, b = ps[0]
    if not lines:
        r = nation(d, q, a, b, today, want)
        if r is None:
            x = side_line(d, "서울")
            if len(x.days(a, b)) < .8 * ((b - a).days + 1):
                return missing(x, today)
            lines, front = [x], front + "전국을 함께 볼 값이 그때는 모자라 서울로 답합니다. "
        else:
            return r | {"답": front + r["답"]}
    short = [x for x in lines if not x.days(a, b)]
    if short:
        return missing(short[0], today)
    if len(lines) > 1:
        return places(lines, a, b, today, front)
    line = lines[0]
    front += line.note
    start = line.days(a, b)[0]
    if (start - a).days > 3:
        front += f"{line.name}의 날마다 값은 {day_(start, today, False)}부터 있어 그날부터 봅니다. "
        a = start
    line = line.cut(a, b)
    if re.search(WHERE, q) and (one.side or one.city) and not one.at:
        rows, what = inside(line, d, data.live, one, a, b)
        if rows and (got := rank(rows, a, b, today, line.name, q, what)):
            return finish(front + got[0], f"{span(a, b, today)} {line.name}의 초미세먼지", rows, a, b, line.credit, *got[1:])
    n = (b - a).days + 1
    when = re.search(WHEN, q)
    how = "count" if not when else "best" if re.search(BEST, q) and not re.search(WORST, q) else "worst"
    text = one_day(line, a, today) if n == 1 else few_days(line, a, b, today) if n < 8 and not when and want[2] == "나쁨" else long(line, a, b, today, want, how)
    if n == 1 and line.name == "서울" and (rows := inside(line, d, data.live, one, a, b)[0]):
        v = sorted((x.cell(a, 0)[0][1], x.name) for x in rows if x.cell(a, 0) and x.cell(a, 0)[0][1] is not None)
        text += f" 구로 보면 초미세먼지는 {v[-1][1]}({round(v[-1][0])}㎍/㎥)가 가장 높고 {v[0][1]}({round(v[0][0])}㎍/㎥)가 가장 낮았습니다." if v else ""
    return finish(front + text, f"{span(a, b, today)} {line.name}의 미세먼지", [line], a, b, line.credit if b >= date(2026, 1, 1) or line.credit == SEOUL and a >= date(2025, 1, 1) else SETTLED, *per_day(line, a, b, today))


def inside(line, d, files, one, a, b):
    """시도 안의 구(서울)나 측정소들. ([Line], 부르는 말)."""
    if line.name == "서울":
        return [Line(k, {k: v}, SEOUL) for k, v in spread(d["서울"]).items() if any(a <= t <= b for t in v)] if d.get("서울") and a >= date.fromisoformat(d["서울"]["시작"]) else [], "구"
    f = files.get(f"ask/dust_days/{one.side}.json") if one.side else None
    if not f or b < date.fromisoformat(f["시작"]):
        return [], ""
    call = lambda k: f"{files.get(PLACES)[f['자리'][k][0]][0]} {k}" if f["자리"][k][0] in files.get(PLACES) else k  # noqa: E731
    return [Line(call(k), {k: v}, NATION) for k, v in spread(f).items() if k in f["자리"] and f["자리"][k][3] == air.CITY and any(a <= t <= b for t in v)], "측정소"


def missing(x, today):
    v = x.days(date(2026, 1, 1), today)
    old = x.days(date(2023, 1, 1), date(2025, 12, 31))
    text = f"그때 {x.name}의 날마다 값은 없습니다. " + (f"올해 것은 {day_(v[0], today, False)}부터 있습니다." if v else "") + (f" {old[0].year}~{old[-1].year}년 것도 답할 수 있습니다." if old else "") + (" 서울은 2025년부터 하루도 빠짐없이 있습니다." if x.name != "서울" else "")
    return _no(text) | {"예시": ASKS}


def places(lines, a, b, today, front):
    """「지난 주말 서울이랑 부산 어디가 더 심했어?」"""
    front += "".join(dict.fromkeys(x.note for x in lines))
    v = [(max(map(len, x.count(a, b, 0, 2).values())), *(peak(x, a, b, 0) or (a, "", None, 0)), x) for x in lines]
    key = lambda r: (r[0], r[4], r[3] or 0)  # noqa: E731
    v.sort(key=key, reverse=True)
    top, two = v[0], v[1]
    same = top[0] == two[0] and top[4] == two[4] and abs((top[3] or 0) - (two[3] or 0)) < 3
    ga = "이" if (ord(top[5].name[-1]) - 0xAC00) % 28 else "가"
    text = f"{span(a, b, today)}에는 " + ("초미세먼지가 서로 비슷했습니다. " if same else f"{top[5].name}{ga} {'더' if len(v) == 2 else '가장'} 심했습니다. ")
    say = lambda r: f"{eun(r[5].name)} " + (f"하루 평균 초미세먼지가 {show(r[5].cell(a, 0))}" if a == b else f"초미세먼지가 「나쁨」인 날이 {many(r[5], a, b, 0, (2, 3))}, " + (f"가장 심했던 날({r[1].month}월 {r[1].day}일)이" if r[5].sure(a, b) else "가장 나빴던 등급이") + f" {show([(r[2], r[3], r[4])]) if r[5].sure(a, b) else f'「{air.said(GRADES[r[4]])}」'}")  # noqa: E731
    text += "이고, ".join(say(r) for r in v) + "입니다."
    sheet = _table(["곳", "나쁨", "가장 심했던 날", "초미세먼지"], [(r[5].name, many(r[5], a, b, 0, (2, 3)), f"{r[1].month}/{r[1].day}", show([(r[2], r[3], r[4])]).replace("「", "").replace("」", "")) for r in v])
    return finish(front + text, f"{span(a, b, today)} 초미세먼지 비교", lines, a, b, ", ".join(dict.fromkeys(x.credit for x in lines)), sheet)


def versus(d, lines, ps, today, front, q, two_places):
    """「이번 달이 지난달보다 심해?」. 두 때를 며칠이 나빴는지로 비교한다."""
    if two_places:
        return _no("두 곳의 두 때를 한꺼번에 비교하지는 못합니다. 한 곳씩 물어보시면 답할 수 있습니다.") | {"예시": ASKS}
    rows = lines or [side_line(d, k) for k in d["확정"]["곳"]]
    full = lambda x, p: len(x.days(*p)) >= .9 * ((p[1] - p[0]).days + 1)  # noqa: E731
    ps, short = sorted(ps), None
    if len(lines) == 1 and [(p[0].month, p[0].day) for p in ps] == [(1, 1)] * 2 and not full(lines[0], ps[1]) and (have := lines[0].days(*ps[1])):  # 「작년보다 올해 부산은?」. 서울 밖의 올해 값은 9월부터 있다
        short = have[0]
        ps = [(short.replace(year=p[0].year), p[1]) for p in ps]
    rows = [x for x in rows if all(full(x, p) for p in ps)]
    if not rows and not lines or len(rows) < 10 and not lines:
        x = side_line(d, "서울")
        if not all(full(x, p) for p in ps):
            return None
        rows, front = [x], front + "전국을 함께 비교할 값이 모자라 서울로 답합니다. "
    if not rows:
        return None if any(b - a > timedelta(days=200) for a, b in ps) else missing(lines[0], today)
    if short:
        front += f"{rows[0].name}의 올해 값은 {short.month}월 {short.day}일부터 있습니다. "
    name, one = rows[0].name if len(rows) == 1 else "전국", len(rows) == 1
    front += rows[0].note if one else ""
    n = [sum(max(map(len, x.count(*p, 0, 2).values())) for x in rows) for p in ps]
    say = [span(*p, today) for p in ps]
    if ps[1][0].year == today.year and ps[0][0] == ps[1][0].replace(year=ps[0][0].year) and (ps[1][1] - ps[1][0]).days > 60 and (ps[0][1].month, ps[0][1].day) == (ps[1][1].month, ps[1][1].day):
        say = ["작년" if ps[0][0].year == today.year - 1 else f"{ps[0][0].year}년", "올해"]
        front += f"두 해 모두 {f'{short.month}월 {short.day}일부터 ' if short else ''}{ps[1][1].month}월 {ps[1][1].day}일까지의 값{'으로 비교합니다' if short else '입니다'}. "
    size = [(p[1] - p[0]).days + 1 for p in ps]
    if size == [1, 1]:
        if not one:
            bad = [f"{s} {len([x for x in rows if x.count(*p, 0, 2)[x.name]])}곳" for s, p in zip(say, ps)]
            high = [max((x.cell(p[0], 0)[0] for x in rows), key=lambda c: (c[2], c[1] or 0)) for p in ps]
            text = f"초미세먼지가 「나쁨」인 시도는 {', '.join(bad)}입니다. 가장 높았던 곳은 " + ", ".join(f"{s} {c[0]}({round(c[1])}㎍/㎥)" for s, c in zip(say, high) if c[1] is not None) + "입니다."
            return finish(front + text, "두 날의 초미세먼지", rows, ps[0][0], ps[1][1], NATION)
        c = [rows[0].cell(p[0], 0) for p in ps]
        top = [max((x[1] if x[1] is not None else x[2] * 30) for x in v) for v in c]
        gap = top[1] - top[0]
        text = f"{eun(name)} {say[1]} 초미세먼지가 " + (f"{gwa(say[0])} 비슷했습니다. " if abs(gap) < 3 else f"{say[0]}보다 {'높았습니다' if gap > 0 else '낮았습니다'}. ") + ", ".join(f"{s} {show(v)}" for s, v in zip(say, c)) + "입니다."
        return finish(front + text, "두 날의 초미세먼지", rows, ps[0][0], ps[1][1], rows[0].credit)
    unit = "일" if one else "일(시도마다의 날수를 모두 더한 것)"
    rate = [x / s / len(rows) for x, s in zip(n, size)]
    even = abs(rate[0] - rate[1]) < (.05 if one else .015)  # 한 달이면 하루 차이. 하루가 더 나빴다고 「더 심했다」고 하지 않는다
    text = f"{name}에서는 {say[1]}에 초미세먼지가 " + (f"「나쁨」인 날이 {gwa(say[0])} {'같습니다' if n[0] == n[1] else '비슷합니다'}. " if even else f"{say[0]}보다 {'더 심했습니다' if rate[1] > rate[0] else '덜 심했습니다'}. ")
    text += f"「나쁨」인 날이 {say[0]}에는 {size[0]}일 가운데 {n[0]}{unit}, {say[1]}에는 {size[1]}일 가운데 {n[1]}일입니다." if one else f"시도 {len(rows)}곳의 「나쁨」인 날을 모두 더하면 {say[0]}에는 {n[0]}일, {say[1]}에는 {n[1]}일입니다."
    if one and rows[0].credit == SEOUL and ps[0][0] >= date(2025, 1, 1):
        m = [sum(v) / len(v) for p in ps if (v := [c[1] for t in rows[0].days(*p) for c in rows[0].cell(t, 0)])]
        text += f" 하루 값을 평균하면 {say[0]} {m[0]:.1f}㎍/㎥, {say[1]} {m[1]:.1f}㎍/㎥입니다."
    elif one and all(rows[0].sure(*p) for p in ps):
        tops = [peak(rows[0], *p, 0) for p in ps]
        text += " 가장 심했던 날은 " + ", ".join(f"{s + ' ' if s[-1] in '년해' else ''}{t[0].month}월 {t[0].day}일 {show([t[1:]])}" for s, t in zip(say, tops)) + "입니다."
    if size[0] != size[1] and abs(size[0] - size[1]) > 3:
        text += " 두 때의 날수가 달라 비율로 비교했습니다."
    return finish(front + text, f"{gwa(say[0])} {say[1]}의 초미세먼지", rows, ps[0][0], ps[1][1], rows[0].credit if one else NATION, _table(["때", "본 날", "나쁨"], [(s, f"{z}일", f"{x}일") for s, z, x in zip(say, size, n)]), [_bar(f"{name} 초미세먼지 「나쁨」인 날", "일", list(zip(say, n)))])


def latest(d, one, files, names, q, today, front, want):
    """「마지막으로 미세먼지 나빴던 날은?」"""
    low = want[0] if want[2] != "나쁨" or not re.search(BEST, q) else 0
    lo, hi = (low, want[1]) if want[2] != "나쁨" or low else (0, 0)
    since = date(2023, 1, 1)
    if one.any:
        x = pick(one, d, files, names, q, [(today - timedelta(days=1), today - timedelta(days=1))])
        if isinstance(x, dict):
            return x
        rows = [x]
    else:
        rows = [side_line(d, k) for k in d["확정"]["곳"]]
    got = sorted({(t, k if one.any and len(x.at) > 1 else x.name) for x in rows for k, v in x.count(since, today, 0, lo, hi).items() for t in v})
    where = rows[0].name if one.any else "전국"
    word = f"「{GRADES[lo]}」"
    front += rows[0].note if one.any else ""
    first = min(t for x in rows for t in x.days(since, today))
    if not got:
        return finish(f"{front}{day_(first, today, False)}부터 어제까지 {where}에서 하루 평균 초미세먼지가 {word}인 날은 없었습니다.", "마지막 날", rows, first, today, rows[0].credit)
    t = got[-1][0]
    who = [k for x, k in got if x == t]
    text = f"{where}에서 하루 평균 초미세먼지가 마지막으로 {word}이었던 날은 {day_(t, today)}입니다. "
    if one.any:
        text += f"그날 값은 {show(rows[0].cell(t, 0))}입니다." if len(rows[0].at) == 1 else f"그날 {word}이었던 측정소는 {', '.join(who[:5])}입니다."
    else:
        text += f"그날 {word} 이상이었던 시도는 {len(who)}곳({', '.join(who[:6])}{' 등' if len(who) > 6 else ''})입니다."
    gap = (today - t).days
    return finish(front + text + (f" {gap}일 전입니다." if gap > 2 else ""), f"{where}에서 마지막으로 {word}이었던 날", rows, t, today, rows[0].credit if one.any else NATION)


def beside_today(d, one, data, names, q, now, ps, front):
    """「어제보다 오늘 미세먼지 심해?」. 오늘 하루 평균은 아직 없어, 어제 값과 오늘의 예보를 나란히 말한다."""
    today = now.date()
    where = one.where() if one.any else ""
    r = air.reply(f"오늘 {where} 미세먼지 어때", data.live, now)
    t = ps[0][1] if ps else today - timedelta(days=1)
    if one.any:
        x = pick(one, d, data.live, names, q, [(t, t)])
        if isinstance(x, dict):
            return x
        if not x.days(t, t):
            return missing(x, today)
        text, credit = x.note + one_day(x, t, today), x.credit
    else:
        x = nation(d, "", t, t, today, (2, 3, "나쁨"))
        if x is None:
            return _no("그날의 하루 평균은 아직 나오지 않았습니다. 지금 값은 「지금 미세먼지 어때?」로 물어보세요.") | {"예시": ASKS}
        text, credit, x = x["답"].split(" 동네는 ")[0], NATION, side_line(d, "서울")
    was, now_ = re.search(r"초미세먼지(?:가|는)?\s*(\d+)㎍", text), re.search(r"초미세먼지(?:가|는)?\s*(\d+)㎍", r["답"]) if r and r["됨"] else None
    if one.any and was and now_:
        a, b = int(was[1]), int(now_[1])
        front += f"지금 {where}의 초미세먼지는 {b}㎍/㎥로 {day_(t, today)} 하루 평균({a}㎍/㎥){'과 같습니다' if a == b else '보다 낮습니다' if b < a else '보다 높습니다'}. "
    out = finish(f"{front}오늘은 하루가 끝나지 않아 지금 값과 예보로 답합니다. {text} " + (r["답"] if r and r["됨"] else "오늘 값은 받지 못했습니다."), "어제와 오늘의 미세먼지", [x], t, t, credit)
    out["메모"] += (r or {}).get("메모", [])
    return out


# ── 전기와 엮기 ────────────────────────────────────────────────

POWER_ASKS = ["올해 서울에서 미세먼지가 가장 심했던 날은?", "추운 날 전기를 더 써?", "지난 주말 미세먼지 어땠어?"]


def power(q, data):
    """「미세먼지 심한 날 전기 더 써?」. 미세먼지가 심한 날은 대개 겨울과 봄의 포근한 날이라, 그냥 비교하면 날씨의 차이가 섞인다. 기온이 비슷한 평일끼리 비교한다."""
    if data.live is None or not re.search(r"미세\s*먼지|초미세|먼지|공기\S*\s*(?:나쁜|안\s*좋은|탁한)", q) or not re.search(r"전기(?!\s*차)|전력|수요", q) or not re.search(r"날|때|면|수록|관계|상관|영향", q) or re.search(r"석탄|발전|원전|가격|도매|요금|내일|오늘|어제|(?:지난|저번|이번)\s*[주달]", q):
        return None
    d = data.live.get(SHEET)
    if not d or not len(data.demand):
        return _no("날마다의 미세먼지 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    import holidays
    t = pd.DataFrame(d["확정"]["곳"], pd.date_range(d["확정"]["시작"], periods=len(next(iter(d["확정"]["곳"].values())))), dtype=float)
    g = data.demand.groupby(data.demand.index.normalize()).agg(["mean", "count"])
    j = pd.concat([g[g["count"] == 24]["mean"].rename("수요"), (t.round() > EDGE[0][1]).sum(axis=1).rename("나쁨"), data.weather["기온"]], axis=1, join="inner").dropna()
    off = pd.to_datetime(list(holidays.country_holidays("KR", years=sorted(set(j.index.year)))))
    j = j[(j.index.weekday < 5) & ~j.index.isin(off)]
    dirty, clean, pairs = j[j["나쁨"] >= 6], j[j["나쁨"] == 0], []
    for day, r in dirty.iterrows():
        like = clean[(abs((clean.index - day).days) <= 30) & (abs(clean["기온"] - r["기온"]) <= 2) & ((clean.index.weekday == 0) == (day.weekday() == 0))]
        if len(like) >= 3:
            pairs.append((r["수요"] / like["수요"].mean() - 1) * 100)
    if len(pairs) < 10:
        return _no("미세먼지가 심했던 평일이 너무 적어 전기 사용량과 비교하지 못합니다.") | {"예시": POWER_ASKS}
    p = pd.Series(pairs)
    gap, wide = p.mean(), 2 * p.std() / len(p) ** .5
    how = lambda x: f"{abs(x):.1f}% {'더' if x > 0 else '덜'} 썼"  # noqa: E731
    text = (f"미세먼지가 심한 날이라고 전기를 {'더' if gap > 0 else '덜'} 쓴다고 하기는 어렵습니다. " if abs(gap) < wide else f"미세먼지가 심한 날에는 전기를 조금 {'더' if gap > 0 else '덜'} 썼습니다. ")
    text += (f"시도 여섯 곳 이상에서 초미세먼지가 「나쁨」이던 평일을 「나쁨」인 곳이 없고 기온이 비슷한 앞뒤 한 달의 평일과 비교하면, 전기를 평균 {how(gap)}습니다. "
             + (f"비교한 날이 {len(p)}일뿐이라 우연히 생길 수 있는 차이입니다. " if abs(gap) < wide else f"비교한 날은 {len(p)}일입니다. ")
             + "초미세먼지는 난방을 하는 철에 자주 심해져서, 기온을 맞추지 않으면 날씨의 차이가 섞입니다.")
    r = _ok(text, "미세먼지가 심한 날의 전기 사용량", f"{SETTLED}, 한국전력거래소 전력수요", (), [], POWER_ASKS)
    r["메모"].append(f"{j.index[0]:%Y-%m-%d}~{j.index[-1]:%Y-%m-%d}의 평일(공휴일 제외)로 계산했습니다. 함께 움직였는지를 본 것이고, 미세먼지 때문이라는 뜻은 아닙니다.")
    return r


def rain(q, data):
    """「비 오면 미세먼지 줄어?」 「비 온 다음날 공기 깨끗해?」. 지점 절반이 넘게 비나 눈이 온 날과 거의 오지 않은 날의 초미세먼지를 비교한다."""
    if data.live is None or not (re.search(WORD, q) or re.search(r"공기", q)) or not re.search(r"(?<![가-힣])(?:비|눈)(?:가|이)?\s*(?:오[면는고]|온|왔|내리[면는고]|내린|올\s*때)", q) or re.search(r"내일|모레|오늘|지금|어제|이번|지난|올해|작년|전기(?!차)|전력|발전|\d\s*[월일]", q) or not re.search(r"줄|깨끗|좋|낮|적|사라|없어|씻|어때|어떻|영향|관계|상관|나[빠쁘]|심", q):
        return None
    d = data.live.get(SHEET)
    if not d or not {"비온곳", "곳"} <= set(data.weather):
        return _no("날마다의 미세먼지 값을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    t = pd.DataFrame(d["확정"]["곳"], pd.date_range(d["확정"]["시작"], periods=len(next(iter(d["확정"]["곳"].values())))), dtype=float).mean(axis=1)
    wide = (data.weather["비온곳"] / data.weather["곳"]).reindex(t.index)
    t, wide = t[wide.notna()], wide[wide.notna()]
    wet, dry = wide >= .5, wide < .1
    after, before = (dry & (wet.shift(n, fill_value=False)) & (pd.Series(t.index, t.index).diff(n).abs().dt.days == 1) for n in (1, -1))
    if min(wet.sum(), dry.sum(), after.sum(), before.sum()) < 20:
        return _no("비가 온 날의 미세먼지를 비교할 만큼 자료가 모이지 않았습니다.") | {"예시": POWER_ASKS}
    v = {k: t[x].mean() for k, x in (("비가 온 날", wet), ("비가 오지 않은 날", dry), ("비 오기 전날", before), ("비 온 다음 날", after))}
    fell, kept = (v["비가 온 날"] / v["비가 오지 않은 날"] - 1) * 100, (v["비 온 다음 날"] / v["비 오기 전날"] - 1) * 100
    how = lambda x: f"{abs(x):.0f}% {'적었습' if x < 0 else '많았습'}니다"  # noqa: E731
    text = (f"비가 온 날은 오지 않은 날보다 초미세먼지가 {how(fell)}. 비가 온 날은 평균 {v['비가 온 날']:.1f}㎍/㎥, 오지 않은 날은 {v['비가 오지 않은 날']:.1f}㎍/㎥입니다. "
            f"비가 그친 다음 날도 비 오기 전날보다 {how(kept)}({v['비 오기 전날']:.1f}㎍/㎥에서 {v['비 온 다음 날']:.1f}㎍/㎥). "
            "비는 먼지를 씻어 내리지만, 비가 올 때는 바람도 함께 부는 날이 많아 모두 비 때문이라고 할 수는 없습니다.")
    r = _ok(text, "비가 온 날과 다음 날의 초미세먼지", f"{SETTLED}, 기상청 지점 날씨", _table(["언제", "초미세먼지", "날 수"], [(k, f"{v[k]:.1f}㎍/㎥", f"{int(x.sum())}일") for k, x in (("비가 온 날", wet), ("비가 오지 않은 날", dry), ("비 오기 전날", before), ("비 온 다음 날", after))]), [], POWER_ASKS)
    r["메모"].append(f"{t.index[0]:%Y-%m-%d}~{t.index[-1]:%Y-%m-%d}의 시도 17곳 평균입니다. 전국 지점의 절반이 넘게 비나 눈이 온 날을 「비가 온 날」, 열에 하나도 안 온 날을 「오지 않은 날」로 셌습니다.")
    return r
