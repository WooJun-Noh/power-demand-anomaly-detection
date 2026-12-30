"""「미국 금리 지금 몇 프로야?」 「한미 금리차 얼마나 나?」 「금리가 가장 높은 나라는?」에 답한다. 나라마다의 정책금리(중앙은행이 정하는 금리)뿐이다.

숫자는 facts/stats.py가 받아 낸 ask/rates.json의 「나라」에서만 가져온다(rates.py가 부른다). 한국은행이 모은 달마다의 값이라 지난달까지이고, 미국과 유로 지역은 중앙은행이 날마다 내는 값(「요즘」)으로 그 뒤를 잇는다.
미국은 0.25%p 폭의 범위로 정하고 표에는 가운데 값이 들어 있다. 뉴스에서 말하는 금리 차이에 맞춰 윗값으로 바꿔 쓴다.
"""

import re

from .births import i
from .money import _bar, _no, _table
from .town import eun

LANDS = [  # (이름, 알아듣는 말). 위에서부터 보고, 읽은 말은 지운다
    ("미국", r"미국|연준|FOMC|달러|(?<=한)미(?=\s*(?:금리|기준))|美"), ("일본", r"일본(?:\s*은행)?|BOJ|엔화?(?=\s*(?:금리|이자율|예금|대출))"), ("중국", r"중국|인민\s*은행|위안화?"), ("유로 지역", r"유로\s*(?:존|지역|화)?|유럽\s*(?:중앙\s*은행|연합)?|ECB|독일|프랑스|이탈리아|스페인|네덜란드|벨기에|오스트리아|핀란드|그리스|포르투갈|아일랜드(?<!뉴질)"),
    ("영국", r"영국|영란\s*은행"), ("캐나다", r"캐나다"), ("호주", r"호주|오스트레일리아"), ("뉴질랜드", r"뉴질랜드"), ("스위스", r"스위스"), ("스웨덴", r"스웨덴"), ("노르웨이", r"노르웨이"), ("덴마크", r"덴마크"), ("아이슬란드", r"아이슬란드"), ("인도네시아", r"인도네시아|인니"), ("인도", r"인도"),
    ("브라질", r"브라질"), ("멕시코", r"멕시코"), ("칠레", r"칠레"), ("남아프리카공화국", r"남아공|남아프리카\S*"), ("튀르키예", r"튀르키예|터키"), ("러시아", r"러시아"), ("폴란드", r"폴란드"), ("체코", r"체코"), ("헝가리", r"헝가리"), ("이스라엘", r"이스라엘"),
]
EURO = r"독일|프랑스|이탈리아|스페인|네덜란드|벨기에|오스트리아|핀란드|그리스|포르투갈"
HOME = r"한국(?!\s*은행)|우리\s*나라|국내|(?<![가-힣])한(?=미|\s*미국|일\s|중\s)|한은|한국\s*은행"
WORLD = r"세계|해외|외국|(?:다른|어느|어떤|무슨|[은른한])\s*나라|나라\s*(?:별|마다|들|중|가운데)|선진국|주요국|OECD|각국|나라(?=\s*(?:순위|어디|는|은|가|\?|$))"
GONE = r"베트남|태국|대만|필리핀|싱가포르|홍콩|말레이시아|아르헨티나|이집트|몽골|사우디\S*|우크라이나|캄보디아|파키스탄|나이지리아|베네수엘라|이란|이라크|콜롬비아|페루|북한|카자흐스탄|미얀마|네팔"
AWAY = "|".join([*(p for _, p in LANDS), WORLD, GONE])
NEXT = r"(?:다음|이번|다가오는)\s*(?:번\s*)?(?:(?:기준\s*)?금리\s*(?:결정|발표|회의)|금통위|FOMC)|(?:금리\s*(?:결정|발표|회의)|금통위|FOMC)\S*\s*언제"
NOT_YET = "금리를 다음에 언제 정하는지는 자료에 없어 지금의 금리로 답합니다. "
TIMES = r"몇\s*(?:번|차례)|횟수"
ASKS = ["미국 금리 지금 몇 퍼센트야?", "한국이랑 미국 금리 차이는?", "금리가 가장 높은 나라는?"]
ABOUT = {"중국": "중국은 은행들이 우량 고객에게 1년 빌려줄 때의 금리(LPR)를 정책금리로 봅니다. ", "유로 지역": "유로 지역은 유로를 함께 쓰는 나라들이고, 유럽중앙은행이 정하는 예금금리입니다. "}
KIND = "정책금리는 그 나라의 중앙은행이 정하는 금리로, 은행에서 빌리거나 맡길 때의 금리와는 다릅니다. "
CREDIT = "한국은행 경제통계시스템(ECOS) 주요국 중앙은행 정책금리"
BANKS = {"미국": "뉴욕 연방준비은행", "유로 지역": "유럽중앙은행"}


def pc(v):
    return f"{v:.2f}%"


def month(t):
    return f"{t[:4]}년 {int(t[5:7])}월"


def back(t, n):
    y, m = divmod(int(t[:4]) * 12 + int(t[5:7]) - 1 - n, 12)
    return f"{y}-{m + 1:02d}"


class Land:
    """한 나라. steps는 [[「2026-09」, 값], …]이고 바뀐 때만 있다."""

    def __init__(self, name, d):
        self.name, self.first = name, d["바뀐 때"][0][0]
        self.steps = [[t, round(v + .125, 3) if name == "미국" and round(v * 8) % 2 else v] for t, v in d["바뀐 때"]]
        self.end = f"{d['끝'][:4]}-{d['끝'][4:]}"
        self.day = ""
        now = d.get("요즘")
        if now and now["날"][:7] > self.end:
            if now["값"] != self.steps[-1][1]:
                self.steps.append([now["바뀐 날"][:7] or now["날"][:7], now["값"]])
            self.end, self.day = now["날"][:7], now["날"]
        self.now = self.steps[-1][1]

    def at(self, t):
        return next((v for a, v in reversed(self.steps) if a <= t), None)

    def said(self, v, t=""):
        """미국은 2008년 12월부터 범위로 정한다."""
        return f"{v - .25:.2f}~{pc(v)}" if self.name == "미국" and (t or self.end) >= "2008-12" else pc(v)

    def months(self):
        out, t = {}, self.first
        while t <= self.end:
            out[t.replace("-", "")], t = self.at(t), back(t, -1)
        return out


def moved(a, b):
    g = round(a - b, 2)
    return f"{abs(g):.2f}%p {'올랐습니다' if g > 0 else '내렸습니다'}" if g else ""


def out(text, read, used, lines=(), charts=(), asks=None):
    more = [BANKS[x.name] for x in used if x.day and x.name in BANKS]
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}{''.join(f', {b}' for b in more)}"], "줄": list(lines), "그래프": list(charts), "예시": list(asks or ASKS)}


def draw(title, lands):
    ss = [(x.name, x.months()) for x in lands]
    xs = sorted(set().union(*(s for _, s in ss)))
    return {"꼴": "선", "제목": title, "단위": "%", "x": [f"{t[:4]}-{t[4:]}-01" for t in xs], "값": [{"이름": n, "y": [s.get(t) for t in xs]} for n, s in ss]}


def until(lands):
    """언제까지의 값인지. 지난달까지인 나라는 그 뒤에 바뀐 것이 빠졌을 수 있다."""
    old = [x for x in lands if not x.day]
    if not old:
        return ""
    ends = {x.end for x in old}
    names = "" if len(old) == len(lands) else f"{eun(' · '.join(x.name for x in old))} "
    return f"{names}{month(max(ends))} 말까지의 값이라, 그 뒤에 바뀌었다면 아직 들어 있지 않습니다. " if len(ends) == 1 else f"나라에 따라 {month(min(ends))}이나 {month(max(ends))} 말까지의 값이라, 그 뒤에 바뀌었다면 아직 들어 있지 않습니다. "


def times(steps, y, who, what, said):
    """그해에 몇 번 올리고 내렸나. steps는 [[「2026-09」, 값], …]."""
    g = [(t, b, b - steps[k - 1][1]) for k, (t, b) in enumerate(steps) if k and t[:4] == y]
    up, down = [t for t, _, x in g if x > 0], [t for t, _, x in g if x < 0]
    if not g:
        return f"{i(who)} {y}년에는 {what}를 한 번도 바꾸지 않았습니다. "
    say = lambda ts, w: f"{len(ts)}번 {w}({', '.join(f'{int(t[5:])}월' for t in ts)})"  # noqa: E731
    first = steps[next(k for k, (t, _) in enumerate(steps) if t == g[0][0]) - 1]
    return f"{eun(who)} {y}년에 {what}를 {' '.join(filter(None, [say(up, '올리고' if down else '올렸습니다') if up else '', say(down, '내렸습니다') if down else '']))}. {said(first[1])}에서 {said(g[-1][1])}가 됐습니다. "


def one(q, x, home, year, n, front, today):
    k = f"{x.name}의 정책금리"
    v, last = x.now, x.steps[-1]
    rows = [(month(t), x.said(b, t), f"{b - x.steps[m - 1][1]:+.2f}%p" if m else "-") for m, (t, b) in enumerate(x.steps)][::-1]
    lines, chart = _table(["바뀐 달", x.name, "바뀐 폭"], rows[:30]), [draw(f"{x.name}과 한국의 정책금리(달의 마지막 날)" if (ord(x.name[-1]) - 0xAC00) % 28 else f"{x.name}와 한국의 정책금리(달의 마지막 날)", [x, home])]
    done = lambda t: out(front + t + ABOUT.get(x.name, "") + until([x]) + ("" if re.search(r"정책|기준", front) else KIND), k, [x], lines, chart, [f"한국이랑 {x.name if x.name != '유로 지역' else '유럽'} 금리 차이는?", *[a for a in ASKS if x.name not in a]])  # noqa: E731
    if re.search(TIMES, q) and (not n or year):
        return done(times(x.steps, str(year or today.year), x.name, "정책금리", x.said))
    now = f"{month(x.end)}{'' if x.day else ' 말'} {eun(k)} {x.said(v)}"
    if year or n:
        t = f"{year}-12" if year else back(x.end, 12 * n)
        t = min(t, x.end)
        old = x.at(t)
        if old is None or t < x.first:
            return _no(f"{eun(k)} {month(x.first)}부터 답할 수 있습니다.") | {"예시": ASKS}
        text = f"{month(t)} 말 {eun(k)} {x.said(old, t)}였습니다. " if t < x.end else f"{now}입니다. "
        if year and (inside := [(a, b) for a, b in x.steps[1:] if a[:4] == str(year)]):
            text += f"그해에는 {len(inside)}번 바뀌어 {x.said(x.at(f'{year - 1}-12') or inside[0][1], f'{year - 1}-12')}에서 {x.said(inside[-1][1], inside[-1][0])}로 {'올랐' if inside[-1][1] > (x.at(f'{year - 1}-12') or 0) else '내렸'}습니다. " if x.at(f"{year - 1}-12") not in (None, inside[-1][1]) else ""
        elif year:
            text += "그해에는 바뀌지 않았습니다. "
        text += (f"지금은 {x.said(v)}로, 그때보다 {moved(v, old)}. " if moved(v, old) else f"지금도 {x.said(v)}입니다. ") if t < x.end else ""
        return done(text)
    gap = round(v - home.at(min(x.end, home.end)), 2)
    beside = f"한국({pc(v - gap)})보다 {abs(gap):.2f}%p {'높' if gap > 0 else '낮'}습니다. " if gap else "한국과 같습니다. "
    if len(x.steps) > 1:
        was = x.steps[-2][1]
        up = last[1] > was
        turn = f"{month(last[0])}에 {x.said(was, x.steps[-2][0])}에서 {abs(last[1] - was):.2f}%p {'올랐' if up else '내렸'}습니다. "
    else:
        up, turn = True, ""
    if re.search(r"언제|마지막", q) and re.search(r"올[랐렸린라]|오르|오른|인상|내[렸리린려]|인하|바뀌|바꿨|변경", q) and not re.search(r"가장|제일|최고|최저|역대", q):
        want = 1 if re.search(r"올[랐렸린라]|오르|오른|인상", q) else -1 if re.search(r"내[렸리린려]|인하", q) else 0
        for m in range(len(x.steps) - 1, 0, -1):
            g = x.steps[m][1] - x.steps[m - 1][1]
            if not want or g * want > 0:
                return done(f"{i(x.name)} 정책금리를 마지막으로 {'올린' if g > 0 else '내린'} 때는 {month(x.steps[m][0])}입니다. {x.said(x.steps[m - 1][1], x.steps[m - 1][0])}에서 {x.said(x.steps[m][1], x.steps[m][0])}로 {'올렸' if g > 0 else '내렸'}습니다. " + (f"지금은 {x.said(v)}입니다. " if m < len(x.steps) - 1 else ""))
    s = x.months()
    hi, lo = max(s, key=s.get), min(s, key=s.get)
    when = lambda t: f"{month(f'{t[:4]}-{t[4:]}')}({x.said(s[t], f'{t[:4]}-{t[4:]}')})"  # noqa: E731
    if re.search(r"가장|제일|최고|최저|역대", q) and not re.search(r"나라", q):
        t = lo if re.search(r"낮|최저|적", q) else hi
        return done(f"{i(k)} 가장 {'낮' if t == lo else '높'}았던 때는 {when(t)}입니다. {month(x.first)}부터의 자료에서 찾았습니다. 지금은 {x.said(v)}입니다. ")
    old = x.at(back(x.end, 12))
    text = f"{now}입니다. {turn}"
    text += (f"1년 전({x.said(old, back(x.end, 12))})보다는 {moved(v, old)}. " if moved(v, old) else "1년 전과는 같은 수준입니다. ") if old is not None and old != x.steps[-2 if len(x.steps) > 1 else -1][1] else ""
    return done(text + beside + f"{x.first[:4]}년부터 보면 가장 높았던 때는 {when(hi)}, 가장 낮았던 때는 {when(lo)}입니다. ")


def versus(lands, front, year):
    t = min(x.end for x in lands)
    if year:
        t = min(t, f"{year}-12")
    got = sorted(((x, x.at(t)) for x in lands if x.at(t) is not None), key=lambda r: -r[1])
    if len(got) < 2:
        return None
    (a, va), (b, vb) = got[0], got[-1]
    gap = round(va - vb, 2)
    text = f"{month(t)} {'' if a.day and b.day else '말 '}기준으로 {a.name}의 정책금리가 {b.name}보다 {gap:.2f}%p 높습니다. " if gap else f"{month(t)} 기준으로 두 곳의 정책금리가 같습니다. "
    text += f"{', '.join(f'{eun(x.name)} {x.said(v, t)}' for x, v in got)}입니다. "
    if len(got) == 2 and gap:
        fresh = [x for x in (a, b) if x.end > t and x.now != x.at(t)]  # 한쪽만 이번 달 값이 있고 그사이 바뀌었다
        for x in fresh:
            other = b if x is a else a
            g = round(x.now - other.now, 2)
            text += f"그 뒤 {month(x.steps[-1][0])}에 {i(x.name)} {x.said(x.now)}로 {'올려' if x.now > x.at(t) else '내려'}, {other.name}의 금리가 그대로라면 차이는 {abs(g):.2f}%p입니다. "
        xs = sorted(set(a.months()) & set(b.months()))
        xs = [f"{m[:4]}-{m[4:]}" for m in xs if f"{m[:4]}-{m[4:]}" <= t]
        diff = {m: round(a.at(m) - b.at(m), 2) for m in xs}
        since = t
        while (p := back(since, 1)) in diff and diff[p] > 0:
            since = p
        top = max(diff, key=diff.get)
        text += f"{month(since)}부터 줄곧 {a.name} 쪽이 높습니다. " if since != xs[0] else f"{month(since)}부터의 자료에서는 늘 {a.name} 쪽이 높았습니다. "
        text += f"차이가 가장 컸던 때는 {month(top)}({diff[top]:.2f}%p)입니다. " if diff[top] != gap else "지금이 자료에서 차이가 가장 큰 때입니다. " if not year else ""
    if any(x.name == "미국" for x in lands):
        text += "미국은 0.25%p 폭의 범위로 정해, 차이는 그 윗값으로 계산했습니다. "
    text += "".join(ABOUT.get(x.name, "") for x in lands)
    near = [back(t, n) for n in range(36)]
    return out(front + text + until(lands), f"{', '.join(x.name for x in lands)}의 정책금리 비교", lands, _table(["달", *(x.name for x in lands)], [(month(m), *("-" if x.at(m) is None else x.said(x.at(m), m) for x in lands)) for m in near]), [draw("정책금리 비교(달의 마지막 날)", lands)])


def ranking(q, lands, front):
    low = bool(re.search(r"낮|적|최저|싼|싸", q))
    t = max(x.end for x in lands if not x.day)
    got = sorted(((x, x.at(t)) for x in lands), key=lambda r: r[1], reverse=not low)
    side = "낮" if low else "높"
    (a, v), rest = got[0], got[1:5]
    at = next(n for n, (x, _) in enumerate(got, 1) if x.name == "한국")
    home = next(v for x, v in got if x.name == "한국")
    text = f"{len(got)}곳 가운데 정책금리가 가장 {side}은 곳은 {a.name}({a.said(v)})입니다. "
    text += f"그다음은 {', '.join(f'{x.name}({x.said(w, t)})' for x, w in rest)}입니다. 한국은 {pc(home)}로 {side}은 쪽에서 {at}번째이고, 미국은 {next(x.said(w, t) for x, w in got if x.name == '미국')}입니다. "
    text += f"{month(t)} 말의 값끼리 비교했습니다. "
    if any(x.end < t for x in lands):
        text += f"{eun(', '.join(x.name for x in lands if x.end < t))} 그보다 앞의 값입니다. "
    text += "모든 나라가 아니라 한국은행이 모아 내는 곳만 있습니다. "
    return out(front + text + KIND, f"정책금리가 가장 {side}은 나라", lands, _table(["나라", "정책금리", "1년 전"], [(x.name, x.said(w, t), x.said(o, back(t, 12)) if (o := x.at(back(t, 12))) is not None else "-") for x, w in got]), [_bar(f"정책금리가 {side}은 나라", "%", [(x.name, w) for x, w in got[:12]])])


def lands(d):
    """{나라: Land}. 한국은 날마다의 기준금리로 잇는다."""
    ours, seen = d["기준금리"][-1], d["기준금리 본 날"]
    fresh = {"한국": {"요즘": {"날": f"{seen[:4]}-{seen[4:6]}-{seen[6:]}", "값": ours[1], "바뀐 날": ours[0]}}}
    return {k: Land(k, x | fresh.get(k, {})) for k, x in d["나라"].items()}


def reply(q, d, today):
    """다른 나라를 말한 금리 질문. rates.py가 금리 질문인 것을 이미 확인했다."""
    if not d.get("나라"):
        return _no("다른 나라의 금리는 자료에 없습니다. 우리나라 기준금리와 은행 금리는 답할 수 있습니다.")
    at = lands(d)
    rest, names = q, []
    for k, pat in LANDS:
        if re.search(pat, rest) and k in at:
            names.append((re.search(pat, rest).start(), k))
            rest = re.sub(pat, lambda m: "※" * len(m[0]), rest)
    names = [k for _, k in sorted(names)]
    if not names and (m := re.search(GONE, q)) or "한국" not in at:
        return _no(f"{m[0] if m else '그 나라'}의 금리는 자료에 없습니다. 미국, 일본, 중국, 유로 지역, 영국 등 {len(at) - 1}곳의 정책금리는 답할 수 있습니다.") | {"예시": ASKS}
    front = ""
    if m := re.search(EURO, q):
        front += f"{eun(m[0])} 유로를 함께 쓰는 나라라 유로 지역의 금리로 답합니다. "
    if re.search(r"대출|예금|적금|국채|국고채|모기지|주담대|주택\s*담보|이자(?!율)|채권|카드", q):
        front += "다른 나라의 대출이나 예금, 국채 금리는 자료에 없어 중앙은행이 정하는 정책금리로 답합니다. "
    if re.search(r"내년|앞으로|예상|예측|전망|(?:오를|내릴|떨어질|올릴|낮아질|높아질|인상할|인하할|오르|내리)\S*까|(?:오르|내리)려나", q):
        front += "앞날의 금리는 예상하지 않아 지금까지의 값으로 답합니다. "
    if re.search(r"왜|이유|원인|까닭|때문", q):
        front += "왜 그런지는 이 자료로 알 수 없어 어떻게 변했는지로 답합니다. "
    if re.search(NEXT, q):
        front += NOT_YET
    yr = re.search(r"(?<!\d)(20\d\d)(?!\d)", q)
    year = int(yr[1]) if yr else today.year - 2 if "재작년" in q else today.year - 1 if re.search(r"작년|지난해", q) and not re.search(r"(?:작년|지난해)\s*(?:보다|대비|이랑|하고|에\s*비해)|올해|요즘|지금", q) else None
    n = re.search(r"(?<!\d)(\d{1,2}|십|오)\s*년\s*(?:간|동안|사이|새|전|치|만에)", q)
    n = {"십": 10, "오": 5}.get(n[1]) or max(int(n[1]), 1) if n else None
    if re.search(HOME, q) or len(names) == 1 and re.search(r"(?:금리|이자율)\s*(?:차이?|격차|역전)", q):
        names = list(dict.fromkeys(["한국", *names]))
    if len(names) > 1 and names != ["한국"] and (r := versus([at[k] for k in names[:5]], front, year)):
        return r
    if names and names != ["한국"]:
        return one(q, at[names[0]], at["한국"], year, n, front, today)
    return ranking(q, list(at.values()), front)
