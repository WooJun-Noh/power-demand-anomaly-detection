"""「젊은 사람이 많고 전세가 3억 아래인 동네」처럼 조건을 묶은 질문과, 「인구가 줄어든 동네는 집값도 내렸어?」처럼 둘이 함께 움직였는지 묻는 질문에 답한다.

숫자는 모두 ask/places.json(행정동마다 한 줄)에서 가져온다. 집값은 그 안의 「집값」이고, 거래를 다 받은 시도에만 있다(places/homes.py).
조건이 하나뿐이면 None을 돌려주고 town · money가 답한다. 함께 움직인 것을 원인이라고 말하지 않는다.
"""

import re

import pandas as pd

from . import around
from .left import NOT_MONEY, lead, money_left
from .money import CREDIT as MONEY_CREDIT
from .money import HERE, POWER, SMALL, TOGETHER, _bar, _ga, _no, _table, budget, eok, pct
from .rooms import CREDIT as ROOM_CREDIT
from .town import CREDIT, JOB, KINDS, NOT, SHOP, WHO, eun, unread, when

RENT = "작은 월세(만원)"
ROOM, ROOM_LEASE = "월세(만원)", "전세(만원)"  # 오피스텔 · 빌라(places/rooms.py)
KIND = r"오피스텔|빌라|다세대|연립|원룸|투룸"
ROOMS = "월세는 전용 40㎡ 이하인 오피스텔과 빌라에서 최근 1년 동안 새로 맺은 계약의 중간값입니다. 보증금이 5,000만 원 이하인 계약만 썼고, 월세가 아주 싼 공공임대로 보이는 건물과 자료에 없는 다가구주택 원룸은 빠져 있습니다."
ROOMS_LEASE = "오피스텔과 빌라 전세금은 전용 40㎡ 이하인 집에서 최근 1년 동안 새로 맺은 계약의 중간값입니다."
SALE, LEASE, M2 = "84㎡(만원)", "전세 84㎡(만원)", "㎡당(만원)"
STOCK = r"코스피|코스닥|증시|주가|주식"
PLACE = r"동네|곳|데(?![가-힣]*이터)|지역|(?:(?<=[은는한린른운싼])|(?:어느|어떤|무슨))\s*(?:동|구)(?=[은는이가을를에\s?.!]|$)|어디"
TIED = r"관계|상관|연관|관련|영향|비례|수록"

# 앞의 것부터 맞춰 본다. 말한 차례대로 「무엇」과 「어떻다」를 짝짓는다
SUBJECTS = [*((("시설", i), t[0]) for i, t in enumerate(around.THINGS)), ("없음", r"어린이집|유치원|대학교|도서관|버스|범죄"), ("아파트월세", r"아파트\s*월세"), ("방전세", rf"(?:{KIND})\s*전세\s*(?:금|값|가격|가(?![가-힣]))?"), ("월세", rf"(?:(?:{KIND})(?:이랑|랑|과|와|이나|나)?\s*)*월세|자취방?|원룸"), ("다른집", r"빌라|오피스텔|단독\s*주택|다세대"), ("전세가율", r"(?:아파트\s*)?전세가율"), ("전세", r"(?:아파트\s*)?전세\s*(?:금|값|가격|가(?![가-힣]))?|전셋값"), ("집값", r"집\s*값|아파트\s*(?:값|가격|매매가|시세)?|집(?=[이은도을]?\s*(?:싸|싼|비싸|비싼|저렴|살|사(?!람)|구[하할]))|매매\s*(?:가격|값|가(?![가-힣]))?|부동산(?!\s*중개)\s*(?:가격|값)?|땅값|시세"),
            *((("업종", i), k[0]) for i, k in enumerate(KINDS)), *((("나이", i), rf"(?:{w[0]})(?:\s*(?:인구|주민|비율|비중)(?:\s*(?:비율|비중))?)?") for i, w in enumerate(WHO)), (("나이", 1), r"젊(?=고|으면서|지만|은)\w*"), ("십대", r"(?<!\d)[1-7]0\s*(?:~\s*[1-7]0\s*)?대(?!\s*(?:의|에)?\s*(?:집|아파트))(?:\s*(?:인구|주민|사람|비율|비중)(?:\s*(?:비율|비중))?)?"),
            ("일자리", JOB), ("가게", SHOP), ("인구", r"인구(?:수)?|주민(?:\s*수)?|거주자|사람(?:\s*수)?")]
NUM = r"(?:이|가|은|는|을|를)?\s*"
SIDE = r"(?:\s*(?:보다|을|를|도|이|가|으로|로)?\s*(?P<{0}>이상|넘\w*|초과|위|높|많|비싸|비싼|이하|아래|밑|미만|안\s*(?:쪽|되|돼|넘)|까지|안(?![가-힣])|못\s*미치|싸|싼|낮|적))?"
MONEY = r"\d+(?:\.\d+)?\s*억(?:\s*\d\s*천|\s*\d{3,4}(?:\s*만)?)?\s*(?:대)?(?:\s*원)?(?:\s*(?:대\s*)?(?:초반|중반|후반))?"
PREDS = [("돈사이", rf"(?P<a1>{MONEY})\s*(?:에서|부터|~|-)\s*(?P<a2>{MONEY})(?:\s*(?:사이|까지))?"), ("돈", rf"(?P<b1>{MONEY}){SIDE.format('b2')}"), ("몫", rf"(?P<c1>\d+(?:\.\d+)?)\s*(?:%|퍼센트|프로){SIDE.format('c2')}"),
         ("천만", rf"(?<=전세 )(?:(?P<f1>\d)\s*천\s*만?|(?P<f3>\d,?\d{{3}})\s*만)(?:\s*원)?{SIDE.format('f2')}"),
         ("월", rf"(?:(?P<e1>\d{{2,3}})\s*만(?:\s*원(?P<e4>\s*대(?![가-힣]*[학구전]))?|(?!\s*(?:명|곳|개|군데)))|(?<=월세 )(?P<e3>\d{{2,3}})(?=\s*(?:이하|아래|밑|미만|까지|안|이상|넘))){SIDE.format('e2')}"),
         ("수", rf"(?P<d1>\d[\d,]*)(?:\s*(?P<d3>만|천)\s*(?:명|곳|개|군데)?|\s*(?:명|곳|개(?!월)|군데)){SIDE.format('d2')}"),
         ("거리", r"(?P<g1>\d+(?:\.\d+)?)\s*(?P<g2>km|킬로(?:미터)?|m|미터)\s*(?:이내|안(?:쪽)?|이하|까지|내)?"), ("가까움", r"가까(?=[운이워])\w*|가깝\w*|근처|인근|주변|걸어서|도보(?:로)?|있(?=[는고으])\w*"), ("멂", r"먼(?=\s|$)|멀(?=[고리어])\w*"),
         ("덜내림", r"(?:안|별로)\s*(?:내린|내려|내렸|떨어|빠진|줄)\w*|(?:내리|떨어지|빠지|줄지|줄어들지|줄)지?\s*(?:않|안)\w*|버틴|버텼"),
         ("덜오름", r"적게\s*(?:오른|늘어난)|(?:안|덜|별로\s*안?)\s*(?:오른|올랐|오르|올라|늘)\w*|(?:오르|늘)지\s*(?:않|안)\w*"),
         ("적음", r"(?:안|덜)\s*(?:많|비싸|비싼|높)\w*|(?:많|비싸|높)지\s*(?:않|안)\w*|적(?=[은어고을게다지으])\w*|부족\w*|모자[라란]\w*|드문|드물\w*|낮\w*|없(?=[는고어다])\w*|(?<!비)(?:싼|싸|쌌|쌀)\w*|저렴\w*|작은|작고"),
         ("많음", r"많(?!이\s*(?:오[른르]|올|내[린렸려]|떨|늘|줄|빠|뛴|뛰|상승|하락|감소|증가))\w*|높\w*|넘치\w*|비싸\w*|비싼\w*|비쌌\w*|몰려\w*|몰린|모여\w*|활발\w*|큰(?=\s)|크고"),
         ("오름", r"늘(?=[었어고은])\w*|늘면|느는|증가\w*|불어\w*|오르\w*|오른\w*|올랐\w*|올라\w*|상승\w*|뛴|뛰\w*"),
         ("내림", r"줄(?=[었어고은])\w*|줄면|주는(?=\s*(?:동네|곳))|감소\w*|빠진\w*|빠졌\w*|떠난\w*|내린\w*|내렸\w*|내려\w*|내리\w*|떨어\w*|하락\w*")]
FLAT = [(f"s{i}", name, pat) for i, (name, pat) in enumerate(SUBJECTS)] + [(f"p{i}", kind, pat) for i, (kind, pat) in enumerate(PREDS)]
SCAN = re.compile("|".join(f"(?P<{tag}>{pat})" for tag, _, pat in FLAT if tag[0] == "p") + "|" + "|".join(f"(?P<{tag}>{pat})" for tag, _, pat in FLAT if tag[0] == "s"))
NAME = {tag: name for tag, name, _ in FLAT}
LOWER = r"이하|아래|밑|미만|안|까지|못|싸|싼|낮|적"


class Top(str):
    """「제일 싼」의 「적음」. 기준으로 가르지 않고 그 값으로 줄을 세운다."""


class Want:
    """조건 하나: 어느 값(key)이 어때야 하나(want). want는 「많음」 「적음」 「오름」 「내림」이나 (아래, 위)."""

    def __init__(self, key, name, want, note="", cols=()):
        self.key, self.name, self.want, self.note, self.cols = key, name, want, note, cols

    @property
    def home(self):
        return self.key[0] == "집"

    @property
    def paid(self):
        """집값이나 월세처럼 돈으로 말하는 값."""
        return self.key[0] in ("집", "방")

    @property
    def change(self):
        return self.key[1] in ("1년(%)", "전세 1년(%)", "늘어남")

    @property
    def ratio(self):
        return self.key[0] == "몫"


def scan(q):
    """질문을 앞에서부터 읽어 [(무엇, 어떻다, 끝난 자리)]. 짝이 없는 「무엇」은 어떻다가 None."""
    out, wait, loose = [], [], None
    for m in SCAN.finditer(q):
        tag = m.lastgroup if m.lastgroup and m.lastgroup[0] in "sp" else next(t for t, _, _ in FLAT if m.groupdict().get(t))
        name = NAME[tag]
        if tag[0] == "s":
            if loose:  # 「3억 이하 전세」 「싼 전세」
                if name in ("전세", "집값", "전세가율", "월세", "아파트월세", "방전세", "다른집") or loose[0] in ("많음", "적음"):
                    out.append((name, m[0], *loose[:1], m.end(), loose[1]))
                    loose = None
                    continue
                loose = None
            if re.match(r"젊|늙", m[0]) and not re.search(r"사람|층|이$", m[0]):  # 「젊은 동네」는 그 말에 많다는 뜻이 들어 있다
                out.append((name, m[0], "많음", m.end(), m.end()))
            else:
                wait.append((name, m[0], m.end()))
            continue
        if name in ("거리", "가까움", "멂"):  # 역과 학교처럼 자리가 있는 것에만 붙는 말이다
            pred = near(name, m)
            out += [(w[0], w[1], pred, m.end(), m.end()) for w in wait if w[0][0] == "시설"]
            wait = [w for w in wait if w[0][0] != "시설"]
            continue
        pred = value(name, m)
        if pred[0] == "월" and not any(w[0] in ("월세", "아파트월세") for w in wait) and "원" not in m[0] and not re.match(r"\s*월세", q[m.end():]):  # 「인구 30만 이상」
            pred = ("수", *(None if x is None else Over(x * 10000.0) if isinstance(x, Over) else x * 10000.0 for x in pred[1:]))
        if isinstance(pred, str) and re.search(r"(?:제일|가장)\s*(?:많이\s*)?$", q[:m.start()]):
            pred = Top(pred)
        if name in ("돈", "돈사이") and wait and not any(w[0] in ("전세", "집값", "방전세") for w in wait):
            loose = (pred, m.end())
            continue
        if wait:
            fit = [w for w in wait if fits(w[0], pred)]
            out += [(w[0], w[1], pred, m.end(), m.end()) for w in fit]
            wait = [w for w in wait if w not in fit and w[0] in ("전세", "집값")]
        elif isinstance(pred, tuple) or re.match(r"싸|싼|저렴|비싼|비싸", m[0]):
            loose = (pred, m.end())
    if loose and not any(o[0] in ("전세", "집값") for o in out) and (isinstance(loose[0], tuple) and loose[0][0] == "돈" or loose[0] in ("많음", "적음")):  # 「젊은 사람 많고 5억 이하인 곳」 「젊고 싼 동네」
        name = wait[0][0] if wait and wait[0][0] in ("전세", "집값") else "집값"
        out.append((name, "", loose[0], loose[1], loose[1]))
        wait = []
    return sorted(out, key=lambda o: o[3]), wait


def near(name, m):
    """「500m 안」은 ("거리", km), 나머지는 낱말 그대로."""
    return ("거리", float(m["g1"]) / (1 if m["g2"][0] in "k킬" else 1000)) if name == "거리" else name


def fits(name, pred):
    """「사람」에 「3억 이하」를 붙이지 않는다."""
    kind = pred[0] if isinstance(pred, tuple) else pred
    if kind == "월":
        return name in ("월세", "아파트월세")
    if kind == "돈":
        return name in ("전세", "집값", "방전세", "다른집")
    if kind == "수":
        return name not in ("전세", "집값", "전세가율", "월세", "아파트월세", "방전세", "다른집")
    return True


PART_OF = {"초반": (0, 3999), "중반": (4000, 6999), "후반": (7000, 9999)}  # 「2억 중반」은 2억 4천에서 6,999만 원까지로 읽는다


class Over(float):
    """「5억 넘는」의 5억. 딱 그 값은 넣지 않는다."""


def value(name, m):
    got = span_of(name, m)
    side = next((v for k, v in m.groupdict().items() if k in ("b2", "c2", "d2", "e2", "f2") and v), "")
    return (got[0], Over(got[1]), None) if isinstance(got, tuple) and got[1] is not None and got[2] is None and re.match(r"넘|초과", side) else got


def span_of(name, m):
    g = m.groupdict()
    if name == "돈" and (part := next((v for k, v in PART_OF.items() if k in g["b1"]), None)):
        base = budget(g["b1"])
        base = (base[0] or base[1]) // 10000 * 10000
        return "돈", base + part[0], base + part[1]
    if name == "돈사이":
        lo, hi = budget(g["a1"]), budget(g["a2"])
        return "돈", lo[0] or lo[1], hi[1]
    if name == "돈":
        lo, hi = budget(g["b1"])
        up = g["b2"] and not re.match(LOWER, g["b2"])
        return ("돈", lo or hi, None) if up else ("돈", lo or None if not g["b2"] else None, hi)
    if name == "천만":  # 「빌라 전세 6천만 원 이하」
        up, n = g["f2"] and not re.match(LOWER, g["f2"]), int(g["f1"] or 0) * 1000 or int(g["f3"].replace(",", ""))
        return ("돈", n, None) if up else ("돈", None, n)
    if name == "월":
        up, n = g["e2"] and not re.match(LOWER, g["e2"]), int(g["e1"] or g["e3"])
        if g["e4"]:  # 「30만 원대」
            return "월", n, n + 9 if n < 100 or n % 100 else n + 99
        return ("월", n, None) if up else ("월", None, n)
    if name in ("몫", "수"):
        a, side = ("c1", g["c2"]) if name == "몫" else ("d1", g["d2"])
        n = float(g[a].replace(",", "")) * ({"만": 10000, "천": 1000}.get(g["d3"], 1) if name == "수" else 1)
        return (name, None, n) if side and re.match(LOWER, side) else (name, n, None)
    return name


def meaning(name, word, pred):
    """(무엇, 어떻다)를 Want로. 자료에 없는 짝이면 까닭(글)."""
    grew = pred in ("오름", "내림", "덜오름", "덜내림")
    if name[0] == "시설":
        return facility(around.THINGS[name[1]], pred)
    share = isinstance(pred, tuple) and pred[0] == "몫"
    if name in ("월세", "아파트월세", "방전세"):
        if grew or share:
            return f"{'전세가' if name == '방전세' else '월세가'} 올랐는지 내렸는지는 아직 계산해 두지 않았습니다."
        return Want(("방", ROOM), "월세", pred) if name == "월세" else Want(("방", ROOM_LEASE), "오피스텔과 빌라 전세금", pred) if name == "방전세" else Want(("집", RENT), "작은 아파트 월세", pred)
    if name == "다른집":
        return "오피스텔과 빌라는 월세와 전세만 있고, 사고파는 값은 없습니다."
    if name in ("전세", "집값"):
        lease = name == "전세"
        if grew or share:
            return "집값이 몇 퍼센트 올랐는지로는 아직 동네를 고르지 못합니다." if share else Want(("집", "전세 1년(%)" if lease else "1년(%)"), "전세" if lease else "아파트값", pred)
        return Want(("집", LEASE if lease else SALE), "전세금" if lease else "아파트값", pred)
    if name == "전세가율":
        return "전세가율이 얼마나 바뀌었는지는 계산해 두지 않았습니다." if grew else Want(("집", "전세가율(%)"), "전세가율", pred)
    if name == "인구":
        if share:
            return "인구가 몇 퍼센트 늘었는지로는 아직 동네를 고르지 못합니다."
        return Want(("인구", "늘어남"), "인구", pred) if grew else Want(("수", "인구"), "인구", pred, cols=("인구",))
    if name == "일자리":
        return "일자리가 늘었는지 줄었는지는 이 자료로 알 수 없습니다." if grew else Want(("수", "일자리"), "일하는 사람", pred, cols=("일자리",))
    if name == "가게" or isinstance(name, tuple) and name[0] == "업종":
        kind = ("", "가게", ["가게"], "") if name == "가게" else KINDS[name[1]]
        return "가게가 늘었는지 줄었는지는 이 자료로 알 수 없습니다." if grew else Want(("수", kind[1]), kind[1], pred, kind[3], tuple(kind[2]))
    if name == "십대":
        n = [f"{x}0대" for x in "1234567" if re.match(x, word) or f"~{x}" in word.replace(" ", "")]
        who, cols = "~".join(x[:-1] for x in n) + "대", tuple(f"{x}0대" for x in range(int(n[0][0]), int(n[-1][0]) + 1))
    else:
        who, cols = WHO[name[1]][1], tuple(WHO[name[1]][2])
    if grew:
        return "나이별로 늘었는지 줄었는지는 아직 계산해 두지 않았습니다."
    if isinstance(pred, tuple) and pred[0] == "수":
        return Want(("수", who), f"{who} 인구", pred, cols=cols)
    return Want(("몫", who), f"{who} 비율", pred, cols=cols)


def facility(t, pred):
    """역이나 학교의 조건. 거리가 있는 것은 그 안에 있는지로, 없는 것은 수가 많은지로 가른다."""
    _, name, cols, far, reach = t
    if pred in ("오름", "내림", "덜오름", "덜내림"):
        return f"{around._ga(name)} 늘었는지 줄었는지는 자료에 없습니다."
    if isinstance(pred, tuple) and pred[0] == "수":
        return Want(("수", name), name, pred, around.NOTE.get(name, ""), tuple(cols))
    if far and (pred in ("가까움", "멂") or isinstance(pred, tuple) or name == "지하철역"):
        away = pred in ("멂", "적음")
        limit = pred[1] if isinstance(pred, tuple) and pred[0] == "거리" else reach
        return Want(("곁", far), name, ("거리", limit, None) if away else ("거리", None, limit), "", (far,))
    return Want(("수", name), name, Top(pred) if isinstance(pred, Top) else "적음" if pred in ("적음", "멂") else "많음", around.NOTE.get(name, ""), tuple(cols))


def series(town, w):
    """동마다의 값. 자료가 없는 동은 빈 값."""
    t = town.t
    if w.home:
        return town.homes[w.key[1]].reindex(t.index)
    if w.paid:
        return town.rooms[w.key[1]].reindex(t.index)
    if w.key[1] == "늘어남":
        return ((t["인구"] / t["앞인구"].where(t["앞인구"] >= 1000) - 1) * 100).where(t["견줌"])
    v = t[list(w.cols)].sum(axis=1, min_count=len(w.cols))
    return v / t["인구"].where(t["인구"] > 0) * 100 if w.ratio else v


def show(w, v):
    if v is None or pd.isna(v):
        return "자료 없음"
    if w.key[0] == "곁":
        return around.km(v)
    if w.key[1] in (SALE, LEASE, ROOM_LEASE):
        return eok(v)
    if w.key[1] in (RENT, ROOM):
        return f"{v:,.0f}만 원"
    if w.change:
        return pct(round(v, 1) + 0.0)
    if w.key[1] == "전세가율(%)":
        return f"{v:.0f}%"
    return f"{v:.1f}%" if w.ratio else f"{v:,.0f}{'명' if w.cols[0] in ('인구', '일자리') or w.cols[0][0].isdigit() else '곳'}"


def cut(town, w, v, scope, where):
    """(맞는 동인지, 조건을 풀어 쓴 말, 가른 값). 「많다」의 기준은 지역 전체의 비율이나 중간값이다."""
    if w.key[0] == "곁":
        lo, hi = w.want[1:]
        return (v > lo, f"{_ga(w.name)} {around.km(lo)} 안에 없는") if hi is None else (v <= hi, f"{_ga(w.name)} {around.km(hi)} 안에 있는")
    if isinstance(w.want, tuple):
        lo, hi = w.want[1:]
        ok = ((v > lo if isinstance(lo, Over) else v >= lo) if lo is not None else True) & (v <= hi if hi is not None else True) & v.notna()
        edge = lambda x: show(w, x).replace(".0%", "%")  # noqa: E731
        return ok, f"{_ga(w.name)} " + (f"{edge(lo)}에서 {edge(hi)} 사이인" if lo is not None and hi is not None else f"{edge(lo)}{('를' if w.ratio or '%' in edge(lo) else '을') + ' 넘는' if isinstance(lo, Over) else ' 이상인'}" if lo is not None else f"{edge(hi)} 이하인")
    if w.change:
        rise, fall = ("늘어난", "줄어든") if w.key[1] == "늘어남" else ("오른", "내린")
        return {"오름": (v > 0, f"{_ga(w.name)} {rise}"), "많음": (v > 0, f"{_ga(w.name)} {rise}"), "내림": (v < 0, f"{_ga(w.name)} {fall}"), "적음": (v < 0, f"{_ga(w.name)} {fall}"),
                "덜내림": (v >= 0, f"{_ga(w.name)} {'줄' if rise[0] == '늘' else '내리'}지 않은"), "덜오름": (v <= 0, f"{_ga(w.name)} {'늘' if rise[0] == '늘' else '오르'}지 않은")}[w.want]
    many = w.want == "많음"
    t = town.t.loc[scope]
    line = t[list(w.cols)].sum().sum() / t["인구"].sum() * 100 if w.ratio else v[scope].median()
    word = ("높은" if many else "낮은") if w.ratio or w.key[1] == "전세가율(%)" else ("비싼" if many else "싼") if w.paid else ("많은" if many else "적은")
    return (v > line if many else v < line), f"{_ga(w.name)} {where} {'전체' if w.ratio else '중간값'}({show(w, line)})보다 {word}"


def namer(t, scope):
    """동을 부르는 법. 이미 말한 시도나 시군구는 되풀이하지 않는다."""
    cols = [c for c in ("시도", "시군구") if t.loc[scope, c].nunique() > 1] + ["동"]
    return lambda i: " ".join(t.at[i, c] for c in cols if t.at[i, c])


def cell(w, v):
    """표의 한 칸. 휴대폰에서 잘리지 않게 「원」을 뺀다."""
    return show(w, v).removesuffix(" 원")


def find(town, wants, rows, where, front):
    """조건에 모두 맞는 동."""
    t = town.t
    scope = t.index[t.index.isin(rows) & (t["동"] != "")]
    vals = {w.key: series(town, w) for w in wants}
    cuts = [cut(town, w, vals[w.key], scope, where) for w in wants]
    have = pd.concat([v.reindex(scope).notna() for v in vals.values()], axis=1).all(axis=1)
    top = next((w for w in wants if isinstance(w.want, Top)), None)
    if top and len(wants) > 1:
        cuts = [c for w, c in zip(wants, cuts) if w is not top]
    ok = pd.concat([c[0].reindex(scope) for c in cuts], axis=1).all(axis=1) & have
    say = [c[1] for c in cuts]
    name = namer(t, scope)
    text = f"{where}에서 {both(say)} 동은 "
    n = int(ok.sum())
    if have.sum() < 3 and not n:
        return _no(front + f"{where}에는 이 값을 모두 아는 동이 {int(have.sum())}곳뿐이라 골라 드리지 못합니다. 더 넓은 지역으로 물어보세요.")
    if not n:
        each = ", ".join(f"{s} 동은 {int((c[0].reindex(scope) & have).sum())}곳" for s, c in zip(say, cuts))
        return out(town, front + text + f"없습니다. 값을 모두 아는 {int(have.sum()):,}곳을 따로 보면 {each}입니다. 조건을 조금 풀어서 다시 물어보세요.", f"{where}에서 {both(say)} 동", [], [], wants)
    # 잘 맞는 것부터: 정도를 말한 조건마다 순위를 매겨 평균한다. 금액 조건뿐이면 비싼 것부터
    soft = [top] if top else [w for w in wants if not isinstance(w.want, tuple)] or [w for w in wants if w.key[0] != "곁"][:1] or wants[:1]
    best = words(soft[0])[soft[0].key[0] == "곁"] if isinstance(soft[0].want, tuple) else "잘 맞는"
    first = "가장 잘 맞는 곳" if best == "잘 맞는" else f"{_ga(soft[0].name)} {best} 곳"
    score = sum(vals[w.key].reindex(scope)[ok].rank(ascending=w.want in ("적음", "내림", "덜오름") or w.key[0] == "곁") for w in soft)
    order = list(score.sort_values(kind="stable").index)
    item = lambda i: f"{name(i)}({', '.join(f'{w.name} {show(w, vals[w.key][i])}' for w in wants)})"  # noqa: E731
    text += f"{int(have.sum()):,}곳 가운데 {n:,}곳입니다. "
    if top and n > 1:
        text += f"그 가운데 {_ga(top.name)} 가장 {ends(top)} 곳은 {item(order[0])}입니다. 그다음은 {', '.join(item(i) for i in order[1:3])}입니다. "
    else:
        text += f"{item(order[0])}입니다. " if n == 1 else (first + "부터 " if n > 3 else "") + ", ".join(item(i) for i in order[:3]) + (" 순입니다. " if n > 3 else "입니다. ")
    lost = len(scope) - int(have.sum())
    if lost:
        why = "계약이 적거나 최근에 나뉘어" if any(w.key[0] == "방" for w in wants) else "거래가 적거나 최근에 나뉘어" if any(w.home for w in wants) else "최근에 나뉘어"
        text += f"{why} 값을 알 수 없는 {lost:,}개 동은 뺐습니다. "
    text += notes(town, wants)
    rows_ = [(name(i), *(cell(w, vals[w.key][i]) for w in wants)) for i in order[:30]]
    lines = _table(["동", *(w.name for w in wants)], rows_) + ([f"- 맞는 동 {n}곳 가운데 앞의 30곳입니다."] if n > 30 else [])
    if n > 30:
        lines.insert(-1, "")
    w = soft[0]
    unit = unit_of(w)
    chart = _bar(f"{title_of(w)}, {f'가장 {ends(top)}' if top else best} 동부터", unit, [(t.at[i, "동"], round(float(vals[w.key][i]), 2 if unit == "km" else 1 if unit == "%" else None)) for i in order[:12]])
    return out(town, front + text, f"{where}에서 {both(say)} 동", lines, [chart], wants)


def ends(w):
    """「제일」을 붙여 부르는 말. 「가장 많이 오른」."""
    side = words(w)[w.want in ("적음", "내림", "덜오름")]
    return f"많이 {side}" if w.change else side


def both(say):
    """「A가 많은」 「B가 싼」 → 「A가 많고 B가 싼」."""
    tie = [("넘는", "넘고"), ("인", "이고"), ("많은", "많고"), ("적은", "적고"), ("높은", "높고"), ("낮은", "낮고"), ("비싼", "비싸고"), ("싼", "싸고"), ("오른", "올랐고"), ("내린", "내렸고"), ("늘어난", "늘었고"), ("줄어든", "줄었고"), ("않은", "않았고"), ("있는", "있고")]
    return " ".join([next(s[:-len(a)] + b for a, b in tie if s.endswith(a)) + "," * (len(say) > 2) for s in say[:-1]] + say[-1:])


def notes(town, wants):
    """값의 뜻을 한두 문장으로."""
    text = ""
    if any(w.key[1] in (SALE, LEASE) for w in wants):
        text += "집값은 최근 1년 동안 거래된 84㎡ 안팎 아파트의 중간값이라, 같은 동에도 더 비싼 집과 더 싼 집이 있습니다. "
    if any(w.key[1] == RENT for w in wants):
        text += SMALL + " "
    for key, say in ((ROOM, ROOMS), (ROOM_LEASE, ROOMS_LEASE)):
        text += say + " " if any(w.key == ("방", key) for w in wants) else ""
    if any(w.home and w.change for w in wants):
        text += "집값 변화는 1년 전과 지금 모두 거래된 같은 단지, 같은 면적끼리만 비교한 값입니다. "
    if any(w.key[1] == "늘어남" for w in wants):
        text += f"인구 변화는 {when(town.month['앞인구'])}과 {when(town.month['인구'])}을 비교했습니다. "
    text += " ".join(dict.fromkeys(w.note for w in wants if w.note))
    return text.strip()


def out(town, text, read, lines, charts, wants):
    src = []
    for w in wants:
        src.append(around.CREDIT[w.cols[0]] if w.cols and w.cols[0] in around.CREDIT else MONEY_CREDIT["집"] if w.home else ROOM_CREDIT if w.paid else CREDIT["인구" if w.ratio or w.key[1] == "늘어남" or w.cols[0] == "인구" or w.cols[0][0].isdigit() else "일자리" if w.cols[0] == "일자리" else "가게"])
    return {"됨": True, "답": text.strip(), "읽은 뜻": read, "메모": ["출처: " + ", ".join(dict.fromkeys(src))], "줄": lines, "그래프": charts}


def level(w):
    """둘을 견줄 때는 값을 1㎡로 본다. 84㎡가 없는 동도 들어가고, 넓이가 섞여도 덜 흔들린다. 역까지의 거리는 가까운 쪽과 먼 쪽으로 가른다."""
    if w.key[0] == "곁":
        return Want(w.key, w.name, "많음" if w.want[2] is None else "적음", w.note, w.cols)
    return Want(("집", M2), "아파트 1㎡ 값", w.want) if w.key == ("집", SALE) else w


ENOUGH = 20  # 이보다 적은 동으로는 함께 움직였는지 말하지 않는다


def words(w):
    """그 값이 (큰, 작은) 동을 부르는 말."""
    if w.key[1] == "늘어남":
        return "늘어난", "줄어든"
    if w.key[0] == "곁":
        return "먼", "가까운"
    if w.change:
        return "오른", "내린"
    return ("높은", "낮은") if w.ratio or w.key[1] == "전세가율(%)" else ("비싼", "싼") if w.paid else ("많은", "적은")


NOT_MORE = {"먼": "더 멀지는", "가까운": "더 가깝지는", "늘어난": "더 늘지는", "줄어든": "더 줄지는", "오른": "더 오르지는", "내린": "더 내리지는", "높은": "더 높지는", "낮은": "더 낮지는", "비싼": "더 비싸지는", "싼": "더 싸지는",
            "많은": "더 많지는", "적은": "더 적지는"}


def say_value(w, v):
    return f"{v:,.0f}만 원" if w.key[1] == M2 else show(w, v)


def unit_of(w):
    return "km" if w.key[0] == "곁" else "만 원" if w.key[1] in (M2, SALE, LEASE, RENT, ROOM, ROOM_LEASE) else "%" if w.change or w.ratio or w.key[1] == "전세가율(%)" else show(w, 1)[-1]


def title_of(w):
    return w.name + (" 1년 변화" if w.change else "까지의 거리" if w.key[0] == "곁" else "")


def tied(town, a, b, rows, where, front):
    """a로 동을 둘로 갈라 b를 비교한다. 순위 상관이 우연으로 보기 어려울 때만 함께 움직였다고 말한다."""
    a, b = level(a), level(b)
    t = town.t
    scope = t.index[t.index.isin(rows) & (t["동"] != "")]
    d = pd.concat([series(town, a).rename("a"), series(town, b).rename("b")], axis=1).loc[scope].dropna().astype(float)
    if len(d) < ENOUGH:
        return _no(front + f"{where}에서 두 값을 모두 아는 동이 {len(d)}곳뿐이라, 함께 움직였는지 말하기 어렵습니다.")
    low, down = (w.want in ("적음", "내림", "덜오름") for w in (a, b))
    edge = 0 if a.change else d["a"].median()
    big, small = d[d["a"] > edge], d[d["a"] < edge]
    mine, other = (small, big) if low else (big, small)
    hers, his = (f"{_ga(a.name)} {x} 동" for x in (words(a)[::-1] if low else words(a)))
    if min(len(mine), len(other)) < 5:
        return _no(front + f"{where}에서 {hers}은 {len(mine)}곳, {his}은 {len(other)}곳이라 비교하기 어렵습니다.")
    r = d["a"].rank().corr(d["b"].rank())
    real = pd.notna(r) and abs(r) * (len(d) - 1) ** .5 > 2
    more = (r < 0) == low  # hers에서 b가 더 큰가
    side = words(b)[down]
    n, m = (int(((x["b"] < 0) if down else (x["b"] > 0)).sum()) for x in (mine, other)) if b.change else (0, 0)
    if b.change and min(n / len(mine), m / len(other)) > .6:  # 어느 쪽이든 대부분 올랐으면 그것부터 말한다
        did = {"늘어난": "늘었", "줄어든": "줄었", "오른": "올랐", "내린": "내렸"}[side]
        head = f"{b.name}{'은' if (ord(b.name[-1]) - 0xAC00) % 28 else '는'} {hers}과 {his} 모두 대부분 {did}습니다. " + (f"다만 변화율은 {hers} 쪽이 더 {'높은' if more else '낮은'} 편입니다. " if real else "")
    elif real:
        head = f"{hers}은 {_ga(b.name + ' 1년 변화율') if b.change else _ga(b.name)} 더 {('높은', '낮은')[not more] if b.change else words(b)[not more]} 편입니다. "
    else:
        head = f"{hers}이라고 {_ga(b.name)} {NOT_MORE[side]} 않았습니다. "
    if b.change:
        fact = (f"최근 1년 사이 {_ga(b.name)} {side} 곳은 {hers} {len(mine):,}곳 가운데 {n}곳({n / len(mine) * 100:.0f}%), {his} {len(other):,}곳 가운데 {m}곳({m / len(other) * 100:.0f}%)입니다. "
                f"{b.name} 변화의 중간값은 각각 {say_value(b, mine['b'].median())}, {say_value(b, other['b'].median())}입니다. ")
    else:
        fact = ("" if a.change else f"{where}의 동을 {_ga(a.name)} {words(a)[0]} 순으로 세워 반으로 나눴습니다. ") + f"{b.name}의 중간값은 {hers} {len(mine):,}곳에서 {say_value(b, mine['b'].median())}, {his} {len(other):,}곳에서 {say_value(b, other['b'].median())}입니다. "
    text = f"{where}에서 {head}{fact}"
    text += "함께 나타났다는 뜻일 뿐, 하나가 다른 하나의 원인이라는 뜻은 아닙니다. " if real else f"{len(d):,}개 동을 한꺼번에 놓고 봐도 두 값이 함께 움직이는 모습은 뚜렷하지 않았습니다. "
    if real and any(w.key[0] == "수" for w in (a, b)):
        text += "사람이 많이 사는 동은 가게와 일자리도 많기 마련이라, 동의 크기가 달라서 이렇게 나왔을 수도 있습니다. "
    text += "최근 1년만 본 결과입니다. " if a.change or b.change else ""
    lost = len(scope) - len(d)
    text += f"값을 알 수 없는 {lost:,}개 동은 뺐습니다. " if lost else ""
    text += notes(town, [a, b])
    d = d.sort_values("a", ascending=low)
    name = namer(t, scope)
    nd = lambda w: 2 if unit_of(w) == "km" else 1 if unit_of(w) == "%" else None  # noqa: E731
    far = pd.concat([d[c] > d[c].quantile(.97) for c, w in (("a", a), ("b", b)) if w.key[0] == "수"] or [d["a"] != d["a"]], axis=1).any(axis=1)  # 여의도 같은 몇 곳 때문에 나머지가 한 점으로 몰린다
    dots = d[~far]
    dots = dots if len(dots) <= 400 else dots.iloc[::len(dots) // 400 + 1]  # 전국은 3,500곳이 넘어 고르게 추려 그린다
    chart = {"꼴": "점", "제목": f"동마다 {title_of(a)}(가로)와 {title_of(b)}(세로)", "단위": unit_of(b), "x단위": unit_of(a), "x": [round(x, nd(a)) for x in dots["a"]],
             "값": [{"이름": "동", "y": [round(x, nd(b)) for x in dots["b"]]}], "이름표": [name(i) for i in dots.index]}
    lines = _table(["동", title_of(a), title_of(b)], [(name(i), say_value(a, x), say_value(b, y)) for i, x, y in d.head(30).itertuples()])
    lines += ["", f"- 표는 {_ga(a.name)} {words(a)[low]} 쪽부터 {min(len(d), 30)}곳입니다. 두 순위가 얼마나 함께 움직였는지 나타내는 수는 {r:.2f}입니다. 1이나 -1에 가까울수록 뚜렷하고, 0이면 관계가 없습니다."]
    if len(dots) < len(d):
        lines.append("- 그래프에는 점이 겹치지 않게 일부 동만 그렸고, 수가 유난히 많은 동은 뺐습니다. 계산에는 모두 넣었습니다.")
    return out(town, front + text, f"{where} 동마다 {title_of(a)}, {title_of(b)}", lines, [chart], [a, b])


def ro(name):
    """「인천으로」 「서울로」 「경기로」."""
    return name + ("로" if (ord(name[-1]) - 0xAC00) % 28 in (0, 8) else "으로")


def wa(names):
    """「부평구와 강화군」, 「강화군과 부평구」."""
    return "".join(n + ("과 " if (ord(n[-1]) - 0xAC00) % 28 else "와 ") for n in names[:-1]) + names[-1]


def reply(question, town):
    q = question.strip()
    if town is None or re.search(rf"{POWER}|{STOCK}", q):
        return None
    places, rest = town.find(q)
    said = around.plain(q if isinstance(places, str) else rest) if around.ready(town) else q if isinstance(places, str) else rest
    got, alone = scan(said)
    out_ = lambda x: x[0] == "없음" or x[0][0] == "시설" and not around.ready(town)  # noqa: E731
    gone = [x[1] for x in (*got, *alone) if out_(x)]  # 자료에 없는 것은 빼고 답하면서 뺐다고 밝힌다
    got, alone = ([x for x in xs if not out_(x)] for xs in (got, alone))
    asks = {(o[0], isinstance(o[2], str) and o[2] in ("오름", "내림", "덜오름", "덜내림")) for o in got}
    link = bool(re.search(TIED, said)) and len({*asks, *((w[0], False) for w in alone)}) > 1
    if link:  # 「인구랑 집값 관계 있어?」 — 어떻다를 말하지 않았으면 인구와 집값은 변화로 본다
        grew = any(x[1] for x in asks) or {w[0] for w in alone} >= {"인구", "집값"} or {w[0] for w in alone} >= {"인구", "전세"}
        got += [(w[0], w[1], "오름" if grew and w[0] in ("인구", "집값", "전세") else "많음", w[2], w[2]) for w in alone]
        alone = []
    if len(got) < 2 or not (link or re.search(rf"{PLACE}|면\s", said) or any(isinstance(o[2], tuple) for o in got)):
        return None
    wants = [meaning(o[0], o[1], o[2]) for o in got]
    if len({w if isinstance(w, str) else w.key for w in wants}) < 2:
        return None
    if isinstance(places, str):
        return _no(f"{eun(rest)} 2026년 7월에 {places}로 바뀌었습니다. 새 이름으로 물어보세요.")
    size = lambda c: town.total(c[1], ["인구"])  # noqa: E731
    places = [sorted(c, key=size, reverse=True) for c in places]  # 이름이 같은 곳이 여럿이면 하나가 훨씬 클 때만 그곳으로
    if any(len(c) > 1 and size(c[0]) < 5 * size(c[1]) or c[0][0] == "동" and len(c[0][1]) < 3 for c in places):  # 한 동네를 묻거나 두 곳을 견주는 질문은 여기 것이 아니다
        return None
    why = next((say for pat, say in NOT if re.search(pat, said)), None) or next((w for w in wants if isinstance(w, str)), None)
    if why:
        return _no(why + f" 예: 「{ASKS[0]}」")
    seen = {}
    for w in wants:
        seen[w.key] = w if w.key not in seen or isinstance(w.want, tuple) else seen[w.key]
    wants = list(seen.values())
    left = gone + unused(said)
    front = lead(left) + (TOGETHER if any(w.key[1] == RENT for w in wants) else "")
    where, rows = ("전국", frozenset(town.t.index)) if not places else (wa([town.label(*c[0]) for c in places]), frozenset().union(*(c[0][1] for c in places)))
    if any(w.paid for w in wants):
        if any(w.home for w in wants) and town.homes is None:
            return _no("동네마다의 집값을 아직 받지 못했습니다. 집값과 인구를 하나씩 물어보시면 답할 수 있습니다.")
        if any(w.key[1] == RENT for w in wants) and RENT not in town.homes:
            return _no(f"월세가 얼마인지는 아직 계산해 두지 않았습니다. 예: 「{ASKS[0]}」")
        if any(w.key[0] == "방" for w in wants) and town.rooms is None:
            return _no(f"동네마다의 월세를 아직 받지 못했습니다. 예: 「{ASKS[0]}」")
        sidos = [x for x in (town.home_at if any(w.home for w in wants) else town.room_at) if all(x in at for at, k in ((town.home_at, "집"), (town.room_at, "방")) if any(w.key[0] == k for w in wants))]
        inside = rows & frozenset().union(*(town.at[x][0][1] for x in sidos))
        if not inside:
            return _no(f"{'집값을' if any(w.home for w in wants) else '월세를'} 인구나 가게와 함께 볼 수 있는 곳은 아직 {', '.join(sidos)}뿐입니다. 거래 자료를 다 모으는 대로 다른 지역도 더합니다. 예: 「{ASKS[0]}」")
        if inside != rows or len(sidos) > 1 and not places:
            # 시도마다 집값의 높이와 흐름이 달라, 섞어 놓으면 시도의 차이가 동네의 차이로 보인다. 한 곳으로 답하고 다른 곳은 알려 준다
            here = next((x for x in (HERE, *sidos) if inside & town.at[x][0][1]), sidos[0])
            where, rows = here, inside & town.at[here][0][1]
            more = [x for x in sidos if x != here]
            front += (f"지역 이름이 없어 {ro(here)} 답합니다. " if not places else f"말씀하신 곳 가운데 {ro(here)} 답합니다. ") if more else f"집값을 함께 볼 수 있는 곳이 아직 {here}뿐이라 {ro(here)} 답합니다. "
            if more:
                front += "다른 시도는 이름을 넣어 물어보시면 답합니다. " if len(more) > 4 else f"{', '.join(more)}{'은' if (ord(more[-1][-1]) - 0xAC00) % 28 else '는'} 이름을 넣어 물어보시면 답합니다. "
    if re.search(r"도시|(?:어느|무슨|어떤|[은는한른린싼운])\s*구(?=[는가의\s?]|$)|구별", said):
        front += "시나 구가 아니라 동을 골라 답합니다. "
    spots = [m.start() for m in re.finditer(PLACE, said)]
    first, last = got[0][3], got[-1][4]
    asked = not re.search(r"중에|중에서|가운데|추천|찾아|알려|골라", said) and (
        any(first <= p <= got[-1][3] and re.match(rf"(?:{PLACE})(?:들)?(?:은|는|이|가|일수록|이면|면|에서|에|도)?(?:\s|$)", said[p:]) for p in spots) and not any(p >= last - 1 for p in spots) or bool(re.search(r"(?:줄|늘|많|적|비싸|싸|오르|내리|높|낮)\w*면\s", said)))
    if len(wants) == 2 and (link or asked):
        a = tied(town, *wants, rows, where, front)
    else:
        a = find(town, wants, rows, where, front)
    return {"예시": [x for x in ASKS if x != q]} | a if a["됨"] else a


def unused(q):
    """조건으로도, 이어 주는 말로도 읽지 못한 낱말."""
    rest = re.sub(rf"{PLACE}|{TIED}", " ", SCAN.sub(" ", q))
    skip = r"(?:주변|지역|이고|이면서|면서|인데|지만|고|인|이|가|도|는|은|데|된|한|좋|살|기|사이|최근|요즘|1년|추천|찾아\w*|골라\w*|중|들|집|명|서로|같이|함께|비교적|조금|꽤|아주|매우|편)+"
    return [w for w in money_left(rest, []) if (unread(w) or re.search(NOT_MONEY, w)) and not re.fullmatch(skip, w)]


ASKS = ["젊은 사람이 많고 전세가 3억 아래인 동네는?", "인구가 줄어든 동네는 집값도 내렸어?", "월세 싸고 20대 많은 동네는?"]
