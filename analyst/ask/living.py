"""「송도 살기 좋아?」 「작전동은 어떤 동네야?」 「부평이랑 계양 중에 어디가 살기 나아?」에 답한다.

살기 좋은지는 사람마다 기준이 다르므로 점수를 매기지 않는다. 그 동네가 같은 시도의 평균과 무엇이 다른지를 말한다.
숫자는 새로 만들지 않고, 따로 물었을 때와 같은 자료에서 가져온다: 인구와 가게는 town.py(ask/places.json), 아파트값은 money.py(nation.json),
월세는 rooms.py(ask/rent.json), 응급실까지의 거리는 facts.py(ask/facts.json · ask/open.json). 곳을 말하지 않았으면 None을 돌려주어 topic.py의 「살기 좋은 동네」 안내가 받는다.
"""

import re

from . import around, facts, rooms
from .left import lead
from .money import _bar, _no, _table, eok, nicknamed, renamed
from .planner import NOUN, PART, VERB
from .rooms import won
from .town import ABOUT, AGES, GWANGJU, OTHER, change, eun, when
from .words import MORE

FEEL = r"좋|괜찮|어떄|어때|어떤|어떻|편[하한해]|나쁘|나빠|나을|나아|나은|낫|불편|힘들|별로|안\s*좋"
DEAR = rf"살기(?:에|에는|엔|는)?\s*(?:어디|어느\s*(?:쪽|곳))\S*\s*(?:더\s*)?(?:{FEEL})\S*|(?:(?:혼자|둘이|가족이|아이랑|아이\s*키우며)\s*)?살기(?:에|에는|가|는|도)?\s*(?:(?:정말|진짜|좀|더|많이|제일|가장)\s*)*(?:{FEEL})\S*"
KIDS = rf"(?:아이|아기|애|애들|자녀|아들|딸)(?:를|을|들)?\s*(?:키우|기르)기(?:에|에는|가|는|도)?\s*(?:(?:정말|진짜|좀|더|많이|제일|가장)\s*)*(?:{FEEL})\S*"
STAY = r"(?<!사고\s)(?<!안\s)살\s*만\s*(?:해|한가|하|한\s*(?:가|곳|동네|데))\S*"
MOVE = rf"이사\s*(?:가|오|갈|하|들어)\S*\s*(?:(?:거|것|건)\S*\s*)?(?:{FEEL})\S*"
ASK = re.compile(rf"{KIDS}|{DEAR}|{STAY}|{MOVE}")
SEEK = r"(?:좋은|괜찮은|편한|나은|만한)\s*(?:동네|곳|데|동(?!네)|구|시|지역|도시)(?!\s*(?:야|이야|인가|인지|이에요|예요|입니까|일까|맞|이니|냐|이냐|인데))"  # 「살기 좋은 동네」는 한 곳을 묻는 말이 아니라 찾아 달라는 말이다
BUY = r"아파트(?=[^?]*살\s*만)|집(?:을|이)?\s*살\s*만|주식|투자|땅|\d\s*억|\d\s*만\s*원"
FOCUS = [  # (누가 살 곳인지, 먼저 말할 것)
    (r"아이|아기|애들?|자녀|아들|딸|키우|학군|초등|유치원", ("아이와 청소년", "학원", "병원과 의원")),
    (r"혼자|자취|독신|사회\s*초년생|대학생|발령|취직|취업", ("20~30대", "편의점과 슈퍼", "음식점", "카페")),
    (r"은퇴|노후|노인|어르신|부모님|할머니|할아버지|어머니|아버지", ("60세 이상", "병원과 의원")),
]
AGE = {"아이와 청소년": AGES[:2], "20~30대": AGES[2:4], "60세 이상": AGES[6:]}
SHOPS = {"음식점": ["음식"], "카페": ["비알코올"], "편의점과 슈퍼": ["종합 소매"], "병원과 의원": ["의원", "병원"], "학원": ["일반 교육", "기타 교육"]}
PLACES = ["초등학교", "공원", "소아과"]
NEAR = 3  # km
FEW = 30  # 한 해 거래가 이보다 적은 동의 아파트값은 넣지 않는다
FILLER = (r"발령\S*|나서|이사\S*|가는데\S*|가려는데\S*|가려고\S*|가면|갈까\S*|오면|가도|하는데|고민\S*|중인데|중이\S*|생각\S*|혼자|둘이|가족\S*|아이\S*|아기\S*|애들?|자녀\S*|아들|딸|신혼\S*|부부\S*|은퇴\S*|노후\S*|부모님\S*|모시\S*|같이|함께|어르신\S*|노인\S*|"
          r"직장\S*|취업\S*|취직\S*|대학생\S*|살기\S*|살면|살고|사는\S*|살아\S*|살까\S*|어떤|어떤지|어때\S*|동네\S*|곳\S*|데|여기\S*|거기\S*|요즘|정말|진짜|혹시|한번|좀|더|중에\S*|어디\S*|어느\S*|쪽\S*|나아\S*|나은\S*|낫\S*|좋\S*|괜찮\S*|비교\S*|비해\S*|"
          r"소개\S*|정보|알려\S*|말해\S*|대해\S*|저|제가|저는|나|나는|우리|이|그|랑|이랑|하고|와|과|및|는|은|이라는|라는|근데|그런데|지방|처음|곧|내년\S*|다음|달\S*")
KIN = "어느 학교가 좋은지, 버스가 자주 오는지, 조용한지는 자료에 없습니다."


def _gwa(w):
    return w + ("과" if (ord(w[-1]) - 0xAC00) % 28 else "와")


def _ga(w):
    return w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")


def _names(ws):
    """「학원, 병원과 의원, 카페」. 둘이면 「학원과 카페」. 이름 안에 이미 「과」가 있으면 쉼표로 잇는다."""
    return f"{_gwa(ws[0])} {ws[1]}" if len(ws) == 2 and not re.search("[과와] ", " ".join(ws)) else ", ".join(ws)


def spot(town, level, rows):
    """거래 자료에서 찾을 이름 (시도, 구나 시, 동). 동이 여럿으로 나뉜 「송도1~5동」은 「송도동」 하나다."""
    d = town.t.loc[sorted(rows)]
    side, gu = d["시도"].iloc[0], d["시군구"].iloc[0] or ""
    if side == "전남광주":
        side = "광주" if gu in GWANGJU else "전남"
    if level == "시도":
        return side, "", ""
    gu = gu or "세종시"
    if level == "시군구" and d["시군구"].nunique() > 1:
        return side, gu.split()[0], ""
    stems = {re.sub(r"\d[\d·]*(?=[동읍면]$)", "", n) for n in d["동"]} if level == "동" else set()
    return side, rooms.plain(gu), stems.pop() if len(stems) == 1 else ""


def price(nation, at, level):
    """84㎡ 안팎 아파트의 (매매, 전세, 시도의 매매) 중간값. 자료가 없으면 None."""
    side, gu, dong = at
    r = (nation or {}).get(side)
    if not r:
        return None
    x = r if level == "시도" else next((g for g in [*r["구"], *(r.get("시") or [])] if g["구"] == gu), None) if level == "시군구" else next((d for d in r["동"] if d["구"] == gu and d["동"] == dong), None)
    if not x or not x.get("84㎡(만원)") or x.get("거래", FEW) < FEW or (x.get("전세 84㎡(만원)") or 0) >= x["84㎡(만원)"]:  # 거래가 몇 건뿐인 동은 매매가 전세보다 싸게 나오기도 한다
        return None
    return x["84㎡(만원)"], x.get("전세 84㎡(만원)"), None if level == "시도" else r.get("84㎡(만원)")


def rent(sheet, at, level):
    """작은 오피스텔 · 빌라의 [(구 이름이나 빈 글, 월세, 보증금)]. 구가 나뉜 도시는 구마다."""
    x = ((sheet or {}).get("시도") or {}).get(at[0])
    if not x or level == "동" and not at[2]:
        return []
    gus = rooms.merged(x, at[1]) if level == "시군구" else []
    got = [(g.split()[-1], x["구"][g]) for g in gus] or [("", x["모두"] if level == "시도" else x["구"].get(at[1], {}) if level == "시군구" else x["동"].get(at[1], {}).get(at[2], {}))]
    return [(n, v["모두 작은"][1], v["모두 작은"][2]) for n, v in got if v.get("모두 작은") and v["모두 작은"][1]]


def hospital(town, rows, sheet, opened):
    """동마다 가장 가까운 응급실까지의 거리표. 자료가 없으면 None."""
    e, c = (opened or {}).get("응급실"), (sheet or {}).get("동")
    if not e or not c:
        return None
    d = facts.nearest(town, rows, c["곳"], [h for h in e["곳"] if h[1] != facts.SMALL])
    return None if d.empty else d


def ratio(a, b):
    """평균의 몇 배인가. 평균이 0이면 견줄 것이 없으므로 1."""
    return a / b if b else 1


class Place:
    """한 곳의 값과, 견줄 넓은 곳(그 시도. 시도를 물었으면 전국)의 값."""

    def __init__(self, town, level, rows, data):
        self.town, self.level, self.rows = town, level, rows
        self.name, self.at = town.label(level, rows), spot(town, level, rows)
        wide = town.at.get(self.at[0]) if level != "시도" and self.at[0] != "세종" else None
        self.base, wide = (self.at[0], next(c[1] for c in wide if c[0] == "시도")) if wide else ("전국", frozenset(town.t.index))
        self.people = town.total(rows, ["인구"])
        self.age = {k: self._share(rows, v) for k, v in AGE.items()}
        self.age_base = {k: self._share(wide, v) for k, v in AGE.items()}
        self.shop = {k: self._per(rows, v) for k, v in SHOPS.items()}
        self.shop_base = {k: self._per(wide, v) for k, v in SHOPS.items()}
        live = data.live
        nation = (data.money or {}).get("nation")
        self.home, self.stand_in, self.known = price(nation, self.at, level), "", self.at[0] in (nation or {})
        if not self.home and level == "동" and self.at[2] and nation:  # 「광교동」은 거래 자료에 「이의동」으로 있다
            stem = self.at[2][:-1]
            to = nicknamed(stem, nation)[0]
            if to != stem and (home := price(nation, (self.at[0], self.at[1], to.split()[-1]), level)):
                self.home, self.at, self.stand_in = home, (self.at[0], self.at[1], to.split()[-1]), to.split()[-1]
        self.month = rent(live.get(rooms.SHEET) if live else None, self.at, level)
        self.er = hospital(town, rows, live.get(facts.SHEET), live.get(facts.OPEN)) if live else None

        self.near = around.attach(data)
        self.count = {k: around.per(town, rows, [k]) for k in PLACES} if self.near else {}
        self.count_base = {k: around.per(town, wide, [k]) for k in PLACES} if self.near else {}

    def rail(self):
        """지하철역까지의 거리(동이면 km, 넓은 곳이면 역에서 1km 안에 사는 주민의 %). 표에 쓴다."""
        if not self.near:
            return None
        if self.level != "동":
            return f"{around.close(self.town, self.rows, around.RAIL, 1):.0f}%"
        v = self.town.t.loc[sorted(self.rows), around.RAIL].dropna()
        return around.km(v.min()) if len(v) else None

    def around(self):
        """역과 학교, 공원이 어떤지 한두 문장."""
        if not self.near:
            return ""
        n = {k: self.town.total(self.rows, [k]) for k in PLACES}
        have = [f"{k} {v:,.0f}곳" for k, v in n.items() if v]
        if self.level != "동":
            share = around.close(self.town, self.rows, around.RAIL, 1)
            first = f"주민의 {share:.0f}%가 지하철역에서 1km 안에 있는 동네에 살고, " if share >= 1 else "지하철역이 가까운 동네는 거의 없고, "
        else:
            v = self.town.t.loc[sorted(self.rows), around.RAIL].dropna()
            st = around.station(self.town, [v.idxmin()], False) if len(v) else ""
            inside = around.rails(self.town, self.rows)
            first = f"지하철역이 {len(inside)}곳({', '.join(x + '역' for x, _ in inside[:3])}{' 등' if len(inside) > 3 else ''}) 있고, " if inside else f"가장 가까운 지하철역은 {st}({around.km(v.min())})이고, " if len(v) and v.min() < 10 else "10km 안에 지하철역이 없고, " if len(v) else ""
        return first + (f"{', '.join(have)}이 있습니다. " if have else "초등학교와 공원, 소아과는 없습니다. ")

    def _share(self, rows, cols):
        return self.town.total(rows, cols) / self.town.total(rows, ["인구"]) * 100

    def _per(self, rows, cols):
        n = self.town.total(rows, cols)
        return None if n is None else n / self.town.total(rows, ["인구"]) * 1000

    def stands(self, first=()):
        """평균과 뚜렷하게 다른 것. (많이 사는 나이, 많은 가게, 적은 가게). 물은 사람에게 중요한 것부터."""
        order = lambda ks: sorted(ks, key=lambda k: (k not in first, ks.index(k)))  # noqa: E731
        ages = [k for k in AGE if ratio(self.age[k], self.age_base[k]) >= 1.12]
        many = [k for k, v in self.shop.items() if v is not None and ratio(v, self.shop_base[k]) >= 1.2]
        few = [k for k, v in self.shop.items() if v is not None and ratio(v, self.shop_base[k]) <= .8]
        return order(ages), order(many), order(few)

    def where(self):
        """응급실까지 얼마나 먼지 한 문장."""
        if self.er is None:
            return ""
        d = self.er
        if self.level == "동":
            low, high = d["거리"].min(), d["거리"].max()
            r = d.sort_values("거리").iloc[0]
            return f"가장 가까운 응급실은 {_name(r['병원'])}, 곧은 거리로 {low:.1f}km" + (f"에서 {high:.1f}km 떨어져 있습니다. " if high - low > .3 else " 떨어져 있습니다. ")
        near = d.loc[d["거리"] <= NEAR, "인구"].sum() / d["인구"].sum() * 100
        return f"주민의 {near:.0f}%가 응급실에서 {NEAR}km 안에 삽니다(곧은 거리). " if near >= 1 else f"응급실에서 {NEAR}km 안에 있는 동네는 {'거의 ' if near else ''}없습니다(곧은 거리). "

    def rented(self):
        if not self.month:
            return ""
        if len(self.month) > 1:
            v = sorted(self.month, key=lambda x: x[1])
            return f"작은 오피스텔과 빌라의 월세는 {v[0][0]} {won(v[0][1])}에서 {v[-1][0]} {won(v[-1][1])}까지 구마다 다릅니다. " if v[0][1] != v[-1][1] else f"작은 오피스텔과 빌라의 월세는 {won(v[0][1])}쯤입니다. "
        return f"작은 오피스텔과 빌라의 월세는 {won(self.month[0][1])}(보증금 {won(self.month[0][2])})쯤입니다. "

    def priced(self):
        if not self.home:
            return ""
        buy, lease, wide = self.home
        text = f"84㎡ 안팎 아파트는 매매 {eok(buy)}" + (f", 전세 {eok(lease)}" if lease else "") + "이 중간값입니다. "
        if wide:
            r = (buy / wide - 1) * 100
            text += f"매매가는 {self.base} 전체({eok(wide)})와 비슷합니다. " if abs(r) < 5 else f"매매가는 {self.base} 전체({eok(wide)})의 {buy / wide:.1f}배입니다. " if r >= 95 else f"매매가는 {self.base} 전체({eok(wide)})보다 {abs(r):.0f}% {'비쌉니다' if r > 0 else '쌉니다'}. "
        return text + (f"아파트값과 월세는 이 동네에서 거래가 가장 많은 {self.stand_in}의 값입니다. " if self.stand_in else "")


def _name(w):
    return w + ("이고" if (ord(w[-1]) - 0xAC00) % 28 else "고")


def portrait(p, first, judge):
    """한 곳의 답 글."""
    ages, many, few = p.stands(first)
    says = [f"{_ga(_names(ages))} 많이 살고" if ages else "", f"주민 수에 비해 {_ga(_names(many[:3]))} 많은" if many else ""]
    if many:
        head = " ".join(x for x in says if x) + " 곳입니다."
    elif ages:
        head = f"{_ga(_names(ages))} 많이 사는 곳입니다."
    elif few:
        head = f"주민 수에 비해 {_ga(_names(few[:3]))} 적은 곳입니다."
    else:
        head = ""
    text = f"{eun(p.name)} {p.base} 평균보다 {head} " if head else f"{eun(p.name)} 사는 사람의 나이와 가게 수가 {p.base} 평균과 비슷한 곳입니다. "
    if head and few and (many or ages):
        text += f"{eun(_names(few[:3]))} {p.base} 평균보다 적습니다. "
    for k in first:
        if k in AGE and k not in ages:
            near = abs(ratio(p.age[k], p.age_base[k]) - 1) < .05
            text += f"{eun(k)} 전체의 {p.age[k]:.1f}%로, {p.base} 평균({p.age_base[k]:.1f}%)" + ("과 비슷합니다. " if near else f"보다 {'높' if p.age[k] > p.age_base[k] else '낮'}습니다. ")
    text += p.priced() + p.rented()
    shops, moved = p.town.total(p.rows, ["가게"]), change(p.town, p.rows, p.name)
    text += f"{p.people:,.0f}명이 살고, " + (f"가게가 {shops:,.0f}곳 있습니다. " + ("인구는 " if moved.startswith("1년") else "") if shops is not None else "") + moved + " " + p.around() + p.where()
    if not p.home:
        text += "84㎡ 안팎 아파트는 거래가 적어 값을 넣지 않았습니다. " if p.known else f"{p.at[0]}의 아파트값은 아직 다 모으지 못해 넣지 못했습니다. "
    if any(v is None for v in p.shop.values()):
        text += "그사이 동이 나뉘어 가게 수는 아직 나오지 않습니다. "
    elif many:
        text += "가게 수는 주민 수로 나눈 값이라, 직장이나 관광지가 몰린 곳은 많게 나옵니다. "
    return text + (KIN + " " if judge else "")


def table(ps):
    """항목마다 한 줄. 한 곳이면 평균과, 여러 곳이면 곳끼리."""
    one = ps[0] if len(ps) == 1 else None
    short = lambda v: f"{v / 10_000:.1f}억 원"  # noqa: E731 — 좁은 화면에서도 평균 칸까지 보이게. 정확한 값은 글에 있다
    pick = lambda f, g: [f(p) for p in ps] + ([g(one)] if one else [])  # noqa: E731
    row = lambda name, vals: [(name, *("-" if v is None else v for v in vals))] if any(v is not None for v in vals) else []  # noqa: E731
    rows = row("인구", pick(lambda p: f"{p.people:,.0f}명", lambda p: None))
    for k in AGE:
        rows += row(k, pick(lambda p: f"{p.age[k]:.1f}%", lambda p: f"{p.age_base[k]:.1f}%"))  # noqa: B023
    for k in SHOPS:
        rows += row(k, pick(lambda p: None if p.shop[k] is None else f"{p.shop[k]:.1f}곳", lambda p: f"{p.shop_base[k]:.1f}곳"))  # noqa: B023
    rows += row("지하철역" if all(p.level == "동" for p in ps) else "지하철역 1km 안", pick(lambda p: p.rail() if p.level == ps[0].level else None, lambda p: None))
    for k in PLACES:
        rows += row(f"{k}(1만 명당)", pick(lambda p: None if p.count.get(k) is None else f"{p.count[k]:.1f}곳", lambda p: None if p.count_base.get(k) is None else f"{p.count_base[k]:.1f}곳"))  # noqa: B023
    rows += row("아파트 매매", pick(lambda p: short(p.home[0]) if p.home else None, lambda p: short(p.home[2]) if p.home and p.home[2] else None))
    rows += row("아파트 전세", pick(lambda p: short(p.home[1]) if p.home and p.home[1] else None, lambda p: None))
    rows += row("월세", pick(lambda p: ", ".join(f"{n} {won(m)}".strip() for n, m, _ in p.month) or None, lambda p: None))
    return _table(["항목", *(p.name.split()[-1] for p in ps), *([f"{one.base} 평균"] if one else [])], rows)


def compare(ps, first):
    """여러 곳을 나란히. 무엇이 어디에 더 많고 싼지 묶어서 말한다."""
    two, names = len(ps) == 2, {id(p): p.name for p in ps}
    if len({p.at[0] for p in ps}) == 1:
        names = {id(p): p.name.split(" ", 1)[-1] for p in ps}
    out, win = [], {}
    home = sorted((p for p in ps if p.home), key=lambda p: p.home[0])
    if len(home) > 1:
        low = home[0]
        near = home[1].home[0] / low.home[0] < 1.03
        out.append((f"아파트값은 {_gwa(names[id(low)])} {_ga(names[id(home[1])])} 비슷합니다" if near else f"아파트값은 {_ga(names[id(low)])} {'더' if two else '가장'} 쌉니다")
                   + "(84㎡ 안팎 중간값 " + ", ".join(f"{names[id(p)]} {eok(p.home[0])}" for p in home) + ").")
    single = [p for p in ps if len(p.month) == 1]
    if len(single) == len(ps):
        v = sorted(ps, key=lambda p: p.month[0][1])
        same = v[0].month[0][1] == v[1].month[0][1]
        out.append(("작은 오피스텔과 빌라의 월세는 같습니다" if same and two else f"작은 오피스텔과 빌라의 월세는 {_ga(names[id(v[0])])} {'더' if two else '가장'} 쌉니다" if not same else "작은 오피스텔과 빌라의 월세는 이렇습니다")
                   + "(" + ", ".join(f"{names[id(p)]} {won(p.month[0][1])}" for p in v) + ").")
    for kind, keys, value in (("가게", SHOPS, lambda p, k: p.shop[k]), ("나이", AGE, lambda p, k: p.age[k])):
        for k in keys:
            v = sorted(((value(p, k), n, p) for n, p in enumerate(ps) if value(p, k) is not None), key=lambda x: -x[0])
            if len(v) == len(ps) and v[1][0] and v[0][0] / v[1][0] >= (1.1 if kind == "가게" else 1.08):
                win.setdefault((kind, id(v[0][2])), []).append(k)
    for kind, before, after in (("가게", "주민 수에 비해 ", "많고"), ("나이", "사는 사람 가운데 ", "많고")):
        got = [(names[id(p)], sorted(win[kind, id(p)], key=lambda k: k not in first)) for p in ps if (kind, id(p)) in win]
        if got:
            out.append(before + ", ".join(f"{_ga(_names(ks))} {'더 ' if two else '가장 '}많은 곳은 {n}" for n, ks in got) + "입니다.")
    if not out:
        out = [f"{', '.join(names.values())}는 자료로 본 값이 서로 비슷합니다."]
    return " ".join(out) + " "


def bars(p):
    """평균을 100으로 놓은 값."""
    v = [(k, ratio(p.age[k], p.age_base[k])) for k in AGE] + [(k, ratio(p.shop[k], p.shop_base[k])) for k in SHOPS if p.shop[k] is not None]
    if p.home and p.home[2]:
        v.append(("아파트값", p.home[0] / p.home[2]))
    short = {"병원과 의원": "병·의원", "편의점과 슈퍼": "편의점·슈퍼", "아이와 청소년": "20세 미만"}
    return [_bar(f"{p.name.split()[-1]}, {p.base} 평균을 100으로 놓은 값", "", [(short.get(k, k), round(x * 100)) for k, x in v])]


def choose(town, cands):
    """이름이 같은 곳이 여럿일 때 고른 것과, 그렇게 골랐다는 말. 고를 수 없으면 (None, 곳 이름들)."""
    c = sorted(cands, key=lambda x: -town.total(x[1], ["인구"]))
    if len(c) > 1 and town.total(c[0][1], ["인구"]) < 5 * town.total(c[1][1], ["인구"]):
        return None, ", ".join(town.label(*x) for x in c[:4])
    return c[0], f"같은 이름이 {town.label(*c[1])}{' 등' if len(c) > 2 else ''}에도 있지만, 사람이 가장 많은 {_ro(town.label(*c[0]))} 답합니다. " if len(c) > 1 else ""


def _ro(w):
    n = (ord(w[-1]) - 0xAC00) % 28
    return w + ("로" if n in (0, 8) else "으로")


def reply(question, data):
    town = data.town
    m = ASK.search(question)
    about = not m and re.search(ABOUT, question)
    if town is None or not (m or about) or re.search(SEEK, question) or re.search(BUY, question) or re.search(OTHER, question):
        return None
    nation, whole = (data.money or {}).get("nation") or {}, question
    question = re.sub(r"^[^?!.,]{0,14}(?:살\s*)?(?:집|방|동네)(?:을|를)?\s*(?:찾는데|찾고\s*있는데|구하는데|알아보는데|보는데)(?:요)?[,.]?\s+", "", question)  # 「할머니랑 살 집 찾는데」. 누가 살지는 위에서 이미 읽었다
    q = re.sub(r"(?<=[동구시군읍면])(?:이야|야|인데|이에요|예요|입니다)(?=\s|[?.!,]|$)", " ", ASK.sub(" ", question))
    q, moved = renamed(q, nation)
    got, rest = town.find(re.sub(rf"(?<![가-힣])(?:이사|가는데|하기|나서)(?=\s|$)|{ABOUT}", " ", q))
    if not got or isinstance(got, str):
        q, nick = nicknamed(q, nation)
        got, rest = town.find(q) if nick else ([], q)
        moved += nick
    if isinstance(got, str) or not got:
        if about:
            return None
        if re.search(r"우리|여기|이\s*동네|저희|이곳", question) or not re.search(r"[가-힣]{2,}", re.sub(rf"(?<![가-힣])(?:{FILLER})(?![가-힣])", " ", q)):
            return _no("어느 동네인지 알 수 없습니다. 동네나 구의 이름을 넣어 물어보세요.") | {"예시": ["송도 살기 좋아?", "부평이랑 계양 중에 어디가 살기 나아?"]}
        return None
    said, notes = [], moved
    for cands in got:
        c, note = choose(town, cands)
        if c is None:
            return _no(f"이름이 같은 곳이 여럿입니다({note}). 시나 구 이름을 함께 적어 주세요.") | {"예시": ["송도 살기 좋아?", "수원 영통구 살기 좋아?"]}
        if c not in said:
            said.append(c)
            notes += note
    if any(c[0] == "나라" for c in said):
        return None
    first = next((ks for pat, ks in FOCUS if re.search(pat, whole)), ())
    skip = re.compile(rf"(?:{FILLER}|{NOUN}|{VERB}|{PART}|{MORE})+")
    left = [w for w in re.findall(r"[가-힣A-Za-z\d]+", rest) if not skip.fullmatch(w)]
    ps = [Place(town, *c, data) for c in said[:4]]
    base = f"{ps[0].base} 평균과 무엇이 다른지로" if len(ps) == 1 else "무엇이 다른지로"
    front = lead(left) + notes + ("" if about else f"살기 좋은지는 사람마다 기준이 달라, {base} 답합니다. ")
    text = portrait(ps[0], first, not about) if len(ps) == 1 else compare(ps, first) + KIN + " "
    month = town.month
    src = ["행정안전부 주민등록 인구", "소상공인시장진흥공단 상가(상권)정보"] + (["국토교통부 실거래가"] if any(p.home or p.month for p in ps) else []) + (["국립중앙의료원 전국 응급의료기관 정보"] if len(ps) == 1 and ps[0].er is not None else []) + (list(dict.fromkeys(around.CREDIT[k] for k in (around.RAIL, *PLACES))) if ps[0].near else [])
    memo = [f"출처: {', '.join(src)}", f"인구는 {when(month['인구'])} 말, 가게는 {when(month['가게'])} 말 자료이고, 집값과 월세는 최근 1년 계약의 중간값입니다.",
            "나이는 전체 주민 가운데 차지하는 비율, 가게는 주민 1,000명당 수, 아파트는 84㎡ 안팎의 값입니다.", "월세는 전용 40㎡ 이하인 오피스텔과 빌라에 보증금 5,000만 원 이하로 새로 맺은 계약만 셌습니다.", "응급실까지의 거리는 가게들이 모인 한가운데에서 지도 위로 곧게 쟀습니다."]
    p = ps[0]
    asks = [f"{p.name} 월세 얼마야?", f"{p.name} 아파트 얼마야?" if p.home else f"{p.name} 카페 몇 곳 있어?", "부평이랑 계양 중에 어디가 살기 나아?"] if len(ps) == 1 else [f"{ps[0].name} 살기 좋아?", f"{ps[1].name} 살기 좋아?"]
    return {"됨": True, "답": (front + text).strip(), "읽은 뜻": f"{', '.join(x.name for x in ps)}의 인구, 가게, 집값", "메모": memo, "줄": table(ps), "그래프": bars(p) if len(ps) == 1 else [], "예시": asks}
