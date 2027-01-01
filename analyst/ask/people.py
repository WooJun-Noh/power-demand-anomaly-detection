"""「인천에서 아이 키우기 좋은 동네」 「혼자 살기 좋은 동네」 「부모님 모시기 좋은 구」처럼 누가 살지를 말하고 동네를 찾아 달라는 질문에 답한다.

살기 좋은지는 사람마다 기준이 다르다. 그래서 점수를 매기지 않고, 누가 사는지에 맞춰 조건을 두세 개 고른 뒤 모두 맞는 곳을 찾고, 무엇을 골랐는지 답 맨 앞에 밝힌다.
질문에 적은 조건(「전세 3억 이하」 「병원 많은」)이 먼저이고, 고른 조건은 그 위에 더한다. 모두 맞는 곳이 없으면 고른 조건을 뒤에서부터 하나씩 빼고, 뺐다고 말한다.
숫자는 따로 물었을 때와 같은 자료에서 가져온다(ask/places.json, ask/rent.json, nation.json, 응급실은 facts.py). 한 곳이나 두 곳을 놓고 묻는 말은 living.py가 답한다.
범죄는 조건으로 쓰지 않는다. 신고된 곳이 사람이 모이는 곳에 몰려 있어 어느 동네가 위험한지는 이 자료로 알 수 없다.
"""

import re
from itertools import combinations
from types import SimpleNamespace

import pandas as pd

from . import around, facts, living, match, rooms
from .left import lead
from .match import LEASE, ROOM, SALE, Top, Want
from .mix import PEOPLE
from .money import HERE, _bar, _ga, _no, _table, eok, nicknamed, renamed
from .town import AGES, eun, when

KID = r"(?<![가-힣])(?:(?:우리|어린)\s*)?(?:아이|아기|애기|애들|애(?=\s|를|가|랑|둘|셋|하나)|자녀|아들|딸|육아|초등\s*학생|초등생|초딩|유치원생)"
TEEN = r"(?:중\s*고등|중|고등)\s*학생|중고생|사춘기|[중고]딩|학군|(?<![가-힣])[중고][1-3](?=\s|인|이)"
OLD = r"부모님|(?:시|친정|장)?\s*(?:어머니|아버지|어머님|아버님)|엄마|할머니|할아버지|어르신|노인|노부부|노부모|은퇴|노후|퇴직|정년|노년|[6-9]0\s*대(?=\s*(?:인데|이고|이라|부부|라서))"
STUDENT = r"대학생|대학원생|유학생|새내기"
ALONE = r"혼자|자취|독신|1인\s*가구|싱글|(?:사회\s*)?초년생|독립|나홀로|혼족"
NEWLY = r"신혼|젊은\s*부부|예비\s*부부|결혼(?!\s*식)"
PET = r"강아지|고양이|반려\s*(?:동물|견|묘)|댕댕이|냥이|멍멍이"
FAMILY = r"가족|식구"
AGE = lambda who, cols: Want(("몫", who), f"{who} 비율", "많음", cols=tuple(cols))  # noqa: E731
PER = lambda name, cols, note="": Want(("당", name), name, "많음", note, tuple(cols))  # noqa: E731
CLINIC, TEACH, STORE = PER("병원과 의원", ["의원", "병원"]), PER("학원", ["일반 교육", "기타 교육"]), PER("편의점과 슈퍼", ["종합 소매"], "자료에 편의점, 슈퍼, 마트가 한데 묶여 있어 따로 세지 못합니다.")
CHEAP_ROOM, CHEAP_LEASE = Want(("방", ROOM), "월세", "적음"), Want(("집", LEASE), "아파트 전세금", "적음")
ER = Want(("응급", "거리"), "응급실", "많음")
FACILITY = lambda name: next(t for t in around.THINGS if t[1] == name)  # noqa: E731
BY = lambda name: match.facility(FACILITY(name), "가까움")  # noqa: E731 — 지하철역은 1km, 초등학교는 500m, 소아과는 1km 안
PARK = PER("공원", ["공원"], around.NOTE["공원"])
WHO = {  # 누구: (질문의 말, 「…좋은지는」, 고른 조건(중요한 것부터), 조건을 못 쓸 때 대신할 것, 덧붙일 말)
    "아이": (KID, "아이 키우기 좋은지는", [AGE("10세 미만", AGES[:1]), BY("소아과"), BY("초등학교"), PARK], [CLINIC, TEACH], "어린이집은 구와 시, 군마다의 수만 있어 넣지 않았습니다. "),
    "학생": (TEEN, "중고생을 키우기 좋은지는", [AGE("10대", AGES[1:2]), TEACH], [CLINIC], ""),
    "부모님": (OLD, "어르신이 살기 좋은지는", [CLINIC, ER, AGE("60세 이상", AGES[6:])], [], "병원의 크기와 진료 과목은 구분하지 못합니다. "),
    "대학생": (STUDENT, "대학생이 살기 좋은지는", [AGE("20대", AGES[2:3]), CHEAP_ROOM, BY("지하철역")], [STORE], "학교까지 얼마나 걸리는지는 알 수 없습니다. "),
    "혼자": (ALONE, "혼자 살기 좋은지는", [AGE("20~30대", AGES[2:4]), CHEAP_ROOM, BY("지하철역")], [STORE], ""),
    "신혼": (NEWLY, "신혼부부가 살기 좋은지는", [AGE("30대", AGES[3:4]), CHEAP_LEASE, BY("지하철역")], [STORE], ""),
    "동물": (PET, "반려동물과 살기 좋은지는", [PER("동물병원", ["수의"]), PARK], [PER("반려동물 가게", ["애완동물·용품 소매"])], ""),
    "가족": (FAMILY, "가족이 살기 좋은지는", [AGE("20세 미만", AGES[:2]), BY("초등학교"), CLINIC], [TEACH], ""),
    "": (r"(?!)", "살기 좋은지는", [CLINIC, STORE, BY("지하철역")], [ER], ""),
}
BEATS = {"부모님": ("혼자", "가족"), "대학생": ("혼자", "학생"), "아이": ("가족",), "학생": ("가족", "아이"), "신혼": ("혼자", "가족")}  # 「혼자 사시는 어머니」는 어머니가 살 곳이다

VERY = r"(?:(?:정말|진짜|좀|더|가장|제일|젤|많이|딱|그나마)\s*)*"
LIVE = r"(?:살|키우|기르|양육하|육아하|모시|자취하|지내|거주하|정착하|독립하|생활하|보내|이사\s*(?:가|하)|신혼\s*생활\s*하)기(?:에|에는|엔|가|는|도)?\s*"
GOOD = r"(?:좋|괜찮|편[한하할]|나은|나을|적당|알맞|적합|무난|쉬운|최고|만한)[가-힣]*"
FIT = re.compile(rf"{LIVE}{VERY}{GOOD}|(?<![가-힣])(?:같이\s*|함께\s*)?(?:살|이사\s*(?:갈|할)|자취할|정착할|거주할|독립할|모실|키울)\s*(?:만한|좋은|(?=곳|데|동네|지역))|(?:육아\S*|학군(?:이|도|은)?)\s*{VERY}{GOOD}")
SPOT = r"동네|곳|데(?![가-힣]*이터)|지역|도시|어디|어느|시군구|추천|(?<=[은는한른린싼운을])\s*(?:동|구|시|군)(?=[은는이가을를에\s?.!]|$)"
SEEK = r"추천|찾아|찾는|골라|알려|어디|구하|좋은\s*(?:동네|곳|데|지역|도시)"
ONE = r"(?:좋|괜찮|편|나)[은한]\s*(?:동네|곳|데|동|구|시|지역|도시)\s*(?:야|이야|인가|인지|이에요|예요|입니까|일까|맞|이니|냐|이냐|인데|였)"  # 「송도는 살기 좋은 동네야?」
CITY = r"도시|시군구|(?:어느|무슨|어떤|[은는한른린싼운을])\s*(?:구|시|군)(?=[은는이가을를에의\s?.!]|$)|구별"
NOT = (r"날씨|기온|추[워운울웠]|춥|더[워운울웠]|덥|우산(?!동)|(?<![가-힣])[비눈]\s*[와오올]|전기|전력|수요|SMP|smp|발전|주가|주식|코스피|코스닥|환율|투자|여행|놀러|나들이|데이트|맛집|관광|산책|캠핑|차리|창업|개업|장사|충전|주차|기름값|주유소|예산|지원금|수당|"
       r"붐[비볐빈벼]|혼잡|물가|월급|최저임금|취업률|얼마나|몇\s*(?:명|곳|개|군데)|나라(?!에서)|아이폰|아이파크")
FILLER = re.compile(rf"(?:{living.FILLER}|키우\S*|기르\S*|모시\S*|모실\S*|지내\S*|거주\S*|정착\S*|독립\S*|자취\S*|이사\S*|구하\S*|구해\S*|찾\S*|추천\S*|골라\S*|순위|조건|만한|편한|적당\S*|어울리\S*|맞는|맞춰|방|집|가까\S*|근처|주변|시|구|군|동|지역\S*|도시\S*|시군구\S*|둘\S*|셋\S*|하나\S*|있는데|있어서|전국\S*|"
                    r"가능한\S*|비교적|주세요|줘|할만|갈만한|갈만|살만한|보내\S*|낳\S*|제가|나이|생활\S*|사시\S*|사실|계실|되는데|됐는데|예정\S*|준비\S*|앞두고|앞둔|울|저희|남자|여자|여성|남성|사람\S*|너무|많이|제일|가장|젤|안전망|앞으로|괜찮\S*|뭐가|무슨|이런|저런|그런|볼|수|있을까\S*|할|걸|것|건|거|싶\S*|하려\S*|해야\S*|돼\S*|\d+살\S*|\d+명\S*)+")
LACK = r"안전한?|치안|조용한?|교통(?:이|도)?\s*(?:편\S*|좋\S*)?|학군|범죄|깨끗한?|(?:공기|미세\s*먼지)\S*\s*(?:좋|맑|깨끗|적)\S*|직주\s*근접"  # 물었지만 자료에 없는 조건
COUNT = {1: "이 조건에", 2: "두 조건에 모두", 3: "세 조건에 모두", 4: "네 조건에 모두", 5: "다섯 조건에 모두"}
FEW = 11  # 이보다 적은 동네끼리는 중간값이 뜻이 없다
CALM = {"아이", "학생", "부모님", "동물", "가족", ""}  # 사는 사람보다 일하는 사람이 많은 동네를 빼고 찾을 사람들. 종로나 명동은 주민이 적어 병원과 가게가 유난히 많게 나온다
CITY_PEOPLE = 50_000  # 전국의 시군구를 비교할 때는 이보다 적게 사는 곳을 뺀다(mix.retire와 같은 기준)


MANY = r"(?!\S{0,2}\s*(?:비율\S?\s*)?(?:많|적|높|낮))"  # 「노인 많은 동네」의 노인은 살 사람이 아니라 조건이다
PERSON = re.compile(rf"(?:{'|'.join(f'(?:{v[0]})' for v in WHO.values())}){MANY}")


def who(q):
    """질문이 말한 사람들. 「혼자 사시는 어머니」처럼 겹치면 하나로."""
    got = [k for k, v in WHO.items() if k and re.search(rf"(?:{v[0]}){MANY}", q)]
    lose = {x for k in got for x in BEATS.get(k, ())}
    return [k for k in got if k not in lose]


class Units:
    """비교할 곳들. 동이면 하나가 한 줄이고, 시군구면 그 안의 동을 묶은 것이다."""

    def __init__(self, town, rows, gu, data, floor, calm=False, last=""):
        t = town.t.loc[sorted(rows)]
        self.town, self.data, self.gu = town, data, gu
        self.sets = {k: frozenset(g.index) for k, g in t.groupby(["시도", "시군구"])} if gu else {i: frozenset([i]) for i in t.index[t["동"] != ""]}
        if last:  # 「살기 좋은 군」
            self.sets = {k: v for k, v in self.sets.items() if k[1].endswith(last)}
        self.all = len(self.sets)
        people = {k: town.total(v, ["인구"]) for k, v in self.sets.items()}
        self.sets = {k: v for k, v in self.sets.items() if (people[k] or 0) >= max(floor, 1)}
        self.small, self.floor = self.all - len(self.sets), floor
        if calm:
            self.sets = {k: v for k, v in self.sets.items() if not (town.total(v, ["일자리"]) or 0) > people[k]}
        self.busy = self.all - self.small - len(self.sets)
        self.people = pd.Series([people[k] for k in self.sets], dtype=float)
        self.rows, self.far, self.wide = frozenset(t.index), None, None
        wide = t["시도"].nunique() > 1
        self.name = {k: (f"{k[0]} {k[1]}" if wide else k[1]).strip() or k[0] for k in self.sets} if gu else dict(zip(self.sets, map(match.namer(town.t, t.index), self.sets)))
        self.kind = "동네" if not gu else last if last else "구" if all(k[1].endswith("구") for k in self.sets) else "구와 군" if all(k[1][-1:] in ("구", "군") for k in self.sets) else "시군구"

    def _sums(self, cols):
        return pd.Series([self.town.total(v, list(cols)) for v in self.sets.values()], dtype=float)

    def value(self, w):
        """조건 하나의 값(곳마다). 자료를 통째로 못 받았으면 None."""
        kind, col = w.key
        if kind in ("몫", "당", "수"):
            v = self._sums(w.cols)
            return v if kind == "수" else v / self.people * (100 if kind == "몫" else 1000)
        if kind == "응급":
            return self.near()
        if kind == "곁" and self.gu:
            return pd.Series([around.close(self.town, v, col, reach(w)) for v in self.sets.values()], dtype=float)
        if not self.gu:
            if kind == "집" and self.town.homes is None or kind == "방" and self.town.rooms is None:
                return None
            return match.series(self.town, w).reindex(list(self.sets)).astype(float).reset_index(drop=True)
        if kind == "인구":
            was = [self.town.grew(v) for v in self.sets.values()]
            return pd.Series([None if n is None else n / (p - n) * 100 for n, p in zip(was, self.people)], dtype=float)
        at = [living.spot(self.town, "시군구", v) for v in self.sets.values()]
        if kind == "방":
            sheet = self.data.live.get(rooms.SHEET) if self.data.live else None
            n = {ROOM: 1, match.ROOM_LEASE: 4}[col]
            return pd.Series([((((sheet or {}).get("시도") or {}).get(a[0]) or {"구": {}})["구"].get(a[1], {}).get("모두 작은") or [None] * 5)[n] or None for a in at], dtype=float) if sheet else None
        nation = (self.data.money or {}).get("nation") or {}
        return pd.Series([next((g.get(col) for g in (nation.get(a[0]) or {"구": []})["구"] if g["구"] == a[1]), None) for a in at], dtype=float) if nation else None

    def near(self):
        """동이면 가장 가까운 응급실까지의 거리(km), 시군구면 응급실에서 가까이 사는 주민의 비율(%)."""
        live = self.data.live
        d = living.hospital(self.town, self.rows, live.get(facts.SHEET), live.get(facts.OPEN)) if live else None
        if d is None:
            return None
        self.far = d.loc[d["거리"] <= living.NEAR, "인구"].sum() / d["인구"].sum() * 100
        if not self.gu:
            return d["거리"].astype(float).reindex(list(self.sets)).reset_index(drop=True)
        share = lambda x: x.loc[x["거리"] <= living.NEAR, "인구"].sum() / x["인구"].sum() * 100 if len(x) else None  # noqa: E731
        return pd.Series([share(d[d.index.isin(v)]) for v in self.sets.values()], dtype=float)

    def line(self, w, v):
        """「많다」 「싸다」를 가르는 값: 비율은 지역 전체, 나머지는 곳들의 중간값."""
        if self.wide:
            return self.wide[0].line(w, self.wide[0].value(w))
        if w.key[0] == "몫":
            return self.town.total(self.rows, list(w.cols)) / self.town.total(self.rows, ["인구"]) * 100
        if w.key[0] == "곁":
            return around.close(self.town, self.rows, w.key[1], reach(w))
        return self.far if w.key[0] == "응급" else v.median()


def reach(w):
    """「1km 안」의 1."""
    return w.want[1] if w.want[2] is None else w.want[2]


def show(w, v, gu=False):
    if v is None or pd.isna(v):
        return "자료 없음"
    if w.key[0] == "응급":
        return f"{v:.0f}%" if gu else f"{max(v, .1):.1f}km"
    if w.key[0] == "곁" and gu:
        return f"{v:.0f}%"
    return (f"{v:.2f}곳" if 0 < v < (1 if w.cols[0] in around.CREDIT else .1) else f"{v:.1f}곳") if w.key[0] == "당" else match.show(w, v)


def called(w, gu):
    """값 앞에 붙이는 이름. 「10세 미만 15.0%」."""
    return f"응급실 {living.NEAR}km 안에 사는 주민" if w.key[0] == "응급" and gu else f"{w.name} {around.km(reach(w))} 안에 사는 주민" if w.key[0] == "곁" and gu else w.name.removesuffix(" 비율") if w.key[0] == "몫" else w.name


def phrase(w, gu, seen=()):
    """조건을 풀어 쓴 말. 「10세 미만 비율이 높은」. 앞에서 이미 「주민 수에 비해」라고 했으면(seen) 되풀이하지 않는다."""
    if w.key[0] == "곁" and gu:
        return f"{w.name} {around.km(reach(w))} 안에 사는 주민이 {'많은' if w.want[1] is None else '적은'}"
    if isinstance(w.want, tuple) or w.change:
        return match.cut(None, w, pd.Series([0.0]), None, "")[1]
    many = w.want == "많음"
    if w.key[0] == "응급":
        return f"응급실 {living.NEAR}km 안에 사는 주민이 많은" if gu else f"응급실이 {living.NEAR}km 안에 있는"
    word = ("높은", "낮은") if w.key[0] == "몫" or w.key[1] == "전세가율(%)" else ("비싼", "싼") if w.paid else ("많은", "적은")
    return ("주민 수에 비해 " if w.key[0] == "당" and "당" not in seen else "") + f"{_ga(w.name)} {word[not many]}"


def both(wants, gu):
    kinds = [w.key[0] for w in wants]
    return match.both([phrase(w, gu, kinds[:i]) for i, w in enumerate(wants)])


def passes(u, w, v):
    if w.key[0] == "곁" and u.gu:
        return v >= u.line(w, v) if w.want[1] is None else v < u.line(w, v)
    if isinstance(w.want, tuple) or w.change:
        return match.cut(u.town, w, v, None, "")[0]
    if w.key[0] == "응급" and not u.gu:
        return v <= living.NEAR
    line = u.line(w, v)
    # 응급실 곁의 도시는 모두 100%라 「평균보다 많은」 곳이 없을 수 있어 같은 것도 넣는다
    return v >= line if w.key[0] == "응급" else v > line if w.want == "많음" else v < line if not w.paid else v <= line


def asked_for(said, ready=True):
    """질문에 적힌 조건들 (조건들, 자료에 없어 못 쓴 말, 못 쓰는 까닭)."""
    got, alone = match.scan(around.plain(said))
    out = lambda x: x[0] == "없음" or x[0][0] == "시설" and not ready  # noqa: E731
    gone = [x[1] for x in (*got, *alone) if out(x)]
    alone = [x for x in alone if not out(x)]
    got = [x for x in got if not out(x)] + [(x[0], x[1], "많음") for x in alone if isinstance(x[0], tuple) and x[0][0] == "업종"]  # 「병원 가까운」
    got += [(x[0], x[1], "가까움") for x in alone if x[0][0] == "시설"]  # 「지하철역 있는」은 앞에서 읽었고, 「지하철역이랑 공원」만 남는다
    wants, why = {}, []
    for name, word, pred, *_ in got:
        w = match.meaning(name, word, pred)
        if isinstance(w, str):
            why.append(w)
            continue
        if w.key[0] == "수" and isinstance(name, tuple) and isinstance(pred, str):  # 큰 동일수록 가게가 많으므로 주민 수로 나눈다
            w = Want(("당", w.key[1]), w.name, pred, w.note, w.cols)
        if w.key[0] == "집" and w.key[1] in (LEASE, SALE):
            w.name = "아파트 전세금" if w.key[1] == LEASE else "아파트값"
        if w.key not in wants or isinstance(w.want, tuple):
            wants[w.key] = w
    return list(wants.values()), gone, list(dict.fromkeys(why))


def choose(people, mine):
    """고른 조건들과, 대신할 것들. 두 사람을 말했으면 앞의 사람에게서 둘, 뒤의 사람에게서 하나."""
    sets = [WHO[k] for k in people[:2]] or [WHO[""]]
    picks = sets[0][2] if len(sets) == 1 else sets[0][2][:2] + sets[1][2][:2]
    spare = [w for s in sets for w in s[3]]
    said, money = {w.key for w in mine} | {w.key[1] for w in mine}, any(w.paid for w in mine)
    ok = lambda w: w.key not in said and w.key[1] not in said and not (w.paid and money)  # noqa: E731 — 「전세 3억 이하」라고 했으면 싼 월세를 더하지 않는다
    out = list({w.key: w for w in picks if ok(w)}.values())
    return out[:3 if len(sets) > 1 else None], [w for w in spare if ok(w)]


def spoken(q, c, town):
    """그 곳을 질문에서 부른 이름. 「송도1~5동」이라고 쓰면 다시 찾지 못한다."""
    words = re.findall(r"[가-힣\d·]+", q)
    return next((w[:n] for w in words for n in range(len(w), 1, -1) if c in town.at.get(w[:n], [])), town.label(*c))


def one_place(q, places, data, town):
    """「청라랑 송도 중에 아이 키우기 좋은 곳」이나, 동이 몇 곳뿐인 동네. 나란히 놓고 보는 living.py에 넘긴다."""
    names = [spoken(q, c, town) for c in places]
    side = town.t.at[min(places[0][1]), "시도"]
    names = [n if not re.search(rf"(?<![가-힣]){side}", q) or n.startswith(side) else f"{side} {n}" for n in names]
    person = next((m[0] for k in who(q) if (m := re.search(WHO[k][0], q))), "")
    ask = f"{' '.join(n + ('이랑' if (ord(n[-1]) - 0xAC00) % 28 else '랑') for n in names[:-1])} {names[-1]} {'중에 어디가 ' if len(names) > 1 else ''}살기 좋아? {person}"
    return living.reply(" ".join(ask.split()), data)


def wanted(q):
    """동네를 찾아 달라는 말인가. 누가 살지만 말하고 「추천해 줘」라고 해도 된다."""
    if re.search(NOT, q) or re.search(ONE, q):
        return False
    if FIT.search(q):
        return bool(re.search(SPOT, q)) and not (not who(q) and re.search(living.BUY, q) and not re.search(LIVE, q))  # 「5억이면 살 만한 아파트」는 사는(buy) 말이다
    if who(q) and re.search(r"전세|월세|매매|집값|[만억]\s*(?:원)?\s*(?:으로|이하|대|이면|있)", q) and re.search(r"(?<!놀러\s)(?<![가-힣])(?:들어)?갈\s*만한\s*(?:데|곳|동네|지역)", q):
        return True  # 「신혼인데 인천에서 전세 2억으로 갈만한 데」
    return bool(who(q) and re.search(SEEK, q) and re.search(rf"{SPOT}", q) and not re.search(r"(?<!이사\s)(?<!이사)가기|가\s*볼|놀", q) and re.search(r"동네|지역|도시|이사|(?:집|방)(?:을|를)?\s*(?:구|얻|찾|알아)|신혼\s*집|자취\s*방|살아야|살면|살까", q))


def reply(question, data):
    town, q = data.town, question.strip()
    if town is None or not wanted(q) or re.search(rf"보증금\s*{rooms.BOND}", q):  # 「보증금 1000에 월세 55 어디 살까」는 rooms.py가 답한다
        return None
    around.attach(data)
    people = who(q)
    nation = (data.money or {}).get("nation") or {}
    said, moved = renamed(PERSON.sub(" ", FIT.sub(" ", q)), nation)  # 「고양이」를 고양시로 읽지 않게 먼저 뗀다
    places, rest = town.find(said)
    if not places:
        new, nick = nicknamed(said, nation)
        if nick:
            (places, rest), moved = town.find(new), moved + nick
    if isinstance(places, str):
        return _no(f"{eun(rest)} 2026년 7월에 {places}로 바뀌었습니다. 새 이름으로 물어보세요.")
    spots = []
    for cands in places:
        c, note = living.choose(town, cands)
        if c is None:
            return _no(f"이름이 같은 곳이 여럿입니다({note}). 시나 도 이름을 함께 적어 주세요.") | {"예시": ["인천에서 아이 키우기 좋은 동네는?"]}
        if c not in spots:
            spots.append(c)
            moved += note
    lost = re.search(r"(?<![가-힣])([가-힣]{2,6})에서(?=\s)", rest)
    if not spots and lost and not FILLER.fullmatch(lost[1]) and not re.search(r"집|곳|나라|전국|동네", lost[1]):
        return _no(f"「{lost[1]}」{'이' if (ord(lost[1][-1]) - 0xAC00) % 28 else '가'} 어디인지 찾지 못했습니다. 시나 구 이름으로 물어보세요.") | {"예시": ["인천에서 아이 키우기 좋은 동네는?", "서울에서 혼자 살기 좋은 동네는?"]}
    if len(spots) > 1 and (re.search(r"중에|중(?=\s)|가운데|아니면|비교", q) or all(c[0] == "동" for c in spots)):
        return one_place(q, spots, data, town)
    cities = {s for c in spots for s in town.t.loc[sorted(c[1]), "시군구"]}
    whole = not spots and bool(re.search(r"전국|우리\s*나라|대한민국", q))
    gu = bool(re.search(CITY, q)) and (not spots or len(cities) > 2)
    where, rows, front = "전국", frozenset(town.t.index), ""
    if spots:
        where, rows = match.wa([town.label(*c) if c[0] != "나라" else "전국" for c in spots]), frozenset().union(*(c[1] for c in spots))
    elif not gu and not whole:  # 도시마다 값의 높이가 달라 섞지 않는다. 지역을 말하지 않으면 다른 답과 같이 인천으로
        where, rows, front = HERE, town.at[HERE][0][1], f"지역 이름이 없어 {match.ro(HERE)} 답합니다. 다른 시도는 이름을 넣어 물어보시면 답합니다. "
    last = "군" if gu and re.search(r"(?:어느|무슨|어떤|[은는한른린싼운을])\s*군(?=[은는이가을를에의\s?.!]|$)", q) else ""
    floor = 0 if gu and spots else CITY_PEOPLE // 2 if last else CITY_PEOPLE if gu else PEOPLE
    calm = not gu and {*(people or [""])} <= CALM
    u = Units(town, rows, gu, data, floor, calm, last)
    if len(u.sets) < 5 and floor and spots:  # 면마다 몇천 명이 사는 군
        u = Units(town, rows, gu, data, 0)
    if len(u.sets) < 2:
        return one_place(q, spots[:1], data, town)
    side = set(town.t.loc[sorted(rows), "시도"])
    if len(u.sets) < FEW and not gu and len(side) == 1:  # 몇 곳뿐인 청라나 동탄은 저희끼리가 아니라 그 시도와 비교해 많고 적음을 가른다
        u.wide = Units(town, town.at[(side := side.pop())][0][1], gu, data, floor, calm), side
    return found(q, people, where, u, front + moved, rest)


def found(q, people, where, u, front, bare):
    bare = around.plain(bare)
    mine, gone, why = asked_for(bare, around.ready(u.town))
    lack = [m[0].strip() for m in re.finditer(LACK, bare)]
    left = list(dict.fromkeys(gone + lack + [w for w in match.unused(re.sub(LACK, " ", bare)) if not FILLER.fullmatch(w)]))
    picks, spare = choose(people, mine)
    values, no, bare_rail = {}, [], False
    ready = around.ready(u.town)
    if not ready:  # 역과 학교의 자료를 못 받았으면 병원과 학원 같은 다른 조건으로 채운다
        picks = [w for w in picks if not (w.cols and w.cols[0] in around.CREDIT)]
        picks, spare = picks + spare[:max(3 - len(picks), 0)], []

    def usable(ws, enough=.3):
        """값을 아는 곳이 셋에 하나가 안 되는 조건은 쓰지 않는다. 강원처럼 집값을 아직 다 모으지 못한 곳이 있다."""
        out = []
        nonlocal bare_rail
        for w in ws:
            v = u.value(w)
            if w.key == ("곁", around.RAIL) and ws is not mine and (v.max() < 50 if u.gu else (v <= 1).mean() < .1):  # 제주나 강릉에서는 역을 따지지 않는다
                bare_rail = True
                continue
            if v is None or v.notna().sum() < 3 or v.notna().mean() < enough or w.key[0] == "응급" and u.far is None:
                no.append(w)
            else:
                values[w.key] = v
                out.append(w)
        return out

    mine, picks = usable(mine, 0), usable(picks)
    if no and spare and len(picks) < 2:
        picks += usable(spare[:1])
    if not mine and not picks:
        return None
    unit, wants = u.kind, mine + picks
    total = pd.concat([values[w.key].notna() for w in wants], axis=1).all(axis=1)
    test = {w.key: passes(u, w, values[w.key]) for w in wants}
    fits = lambda ws: pd.concat([test[w.key] for w in ws], axis=1).all(axis=1) & total  # noqa: E731
    dropped = []
    for n in range(1, len(picks) + 1) if not fits(mine + picks).any() else ():  # 뒤의 것(덜 중요한 것)부터, 되도록 적게 뺀다
        way = next((c for c in combinations(range(len(picks)), len(picks) - n) if (c or mine) and fits(mine + [picks[i] for i in c]).any()), None)
        if way is not None:
            picks, dropped = [picks[i] for i in way], [w for i, w in enumerate(picks) if i not in way]
            break
    wants = mine + picks
    front += "".join(f"{w} " for w in why)
    if no:
        side = set(u.town.t.loc[sorted(u.rows), "시도"])
        few = [w for w in no if w.paid and side & set((u.town.home_at if w.home else u.town.room_at) or {})]
        for ws, say in ((few, "{0}{1} 거래가 적어 값을 아는 {2}가 몇 곳뿐이라 그 조건을 빼고 답합니다. "), ([w for w in no if w not in few], "{3}의 {0} 자료는 아직 다 모으지 못해 그 조건을 빼고 답합니다. ")):
            front += say.format(", ".join(w.name for w in ws), eun(ws[-1].name)[-1], "동네" if not u.gu else "시군구", where) if ws else ""
    if bare_rail:
        front += "지하철역이 거의 없는 곳이라 역까지의 거리는 넣지 않고 답합니다. "
    if dropped:
        names = [w.name for w in dropped]
        front += f"{', '.join(names)}까지 넣으면 모두 맞는 {_ga(unit)} 없어 그 조건은 빼고 답합니다. "
    base = u.wide[1] if u.wide else where
    tell = f"{WHO[people[0]][1] if people else '살기 좋은지는'} 사람마다 기준이 달라, "
    front = lead(left) + front + (tell + ("말씀하신 조건에 더해 " if mine else "") + f"{both(picks, u.gu)} {_ul(unit)} 골라 답합니다. " if picks else "")
    ok = fits(wants)
    n, seen = int(ok.sum()), int(total.sum())
    name = [u.name[k] for k in u.sets]
    if not n:
        each = ", ".join(f"{phrase(w, u.gu)} {eun(unit)} {int((test[w.key] & total).sum())}곳" for w in mine)
        return _no(f"{where}에서 비교한 {seen:,}곳 가운데 {both(mine, u.gu)} {_ga(unit)} 없습니다. " + (f"조건마다 따로 보면 {each}입니다. " if len(mine) > 1 else "") + "조건을 조금 풀어서 다시 물어보세요.") | {"예시": asks(q, people, where, u, "")[2:]}
    top = next((w for w in wants if isinstance(w.want, Top)), None)
    low = lambda w: w.want in ("적음", "내림", "덜오름") or w.key[0] == "응급" and not u.gu  # noqa: E731
    soft = [top] if top else [w for w in wants if not isinstance(w.want, tuple) and not (w.key[0] == "응급" and not u.gu)] or wants[:1]  # 응급실은 가까우면 됐고, 더 가깝다고 앞세우지 않는다
    order = list(sum(values[w.key][ok].rank(ascending=low(w)) for w in soft).sort_values(kind="stable").index)
    say = lambda i: f"{name[i]}({', '.join(f'{called(w, u.gu)} {show(w, values[w.key][i], u.gu)}' for w in wants)})"  # noqa: E731
    best = "가장 잘 맞는 곳은" if not top else f"그 가운데 {_ga(top.name)} 가장 {match.ends(top)} 곳은"
    text = f"{where}에서 {COUNT.get(len(wants), '조건에 모두')} 맞는 {eun(unit)} {seen:,}곳 가운데 " + (f"{n:,}곳이고, {best} {name[order[0]]}입니다. " if n > 1 else f"{name[order[0]]} 한 곳입니다. ")
    text += f"{', '.join(say(i) for i in order[:3])}{' 순입니다' if n > 3 else '입니다'}. " if n > 1 else f"이곳은 {', '.join(f'{called(w, u.gu)} {show(w, values[w.key][order[0]], u.gu)}' for w in wants)}입니다. "
    per = [w.name for w in wants if w.key[0] == "당"]
    text += f"{eun(', '.join(per))} 주민 1,000명당 수입니다. " if per else ""
    lines = [f"{called(w, u.gu)} {show(w, u.line(w, values[w.key]), u.gu)}" for w in wants if not isinstance(w.want, tuple) and not w.change and not (w.key[0] == "응급" and not u.gu)]
    text += f"비교한 기준은 {base}의 {', '.join(lines)}입니다. " if lines else ""
    text += prices(u, order[:3], name, wants)
    out = [f"{say} {k:,}곳" for k, say in ((u.small, f"주민이 {u.floor:,}명보다 적은"), (u.busy, "사는 사람보다 일하는 사람이 많은"), (len(u.sets) - seen, "거래나 가게 자료가 모자라 값을 모르는")) if k]
    text += f"{', '.join(out)}은 빼고 비교했습니다. " if out else ""
    text += "큰 도시의 중심가는 다른 동네 사람도 찾아와 가게와 병원이 많게 나옵니다. " if per and u.gu else ""
    text += "".join(WHO[k][4] for k in (people[:2] or [""])) + living.KIN
    month = u.town.month
    paid = {w.key[0] for w in wants if w.paid} | ({"집"} if "안팎 아파트" in text else set())
    src = ["행정안전부 주민등록 인구"] + (["소상공인시장진흥공단 상가(상권)정보"] if any(w.key[0] in ("당", "수") and w.cols[0] not in around.CREDIT and w.key[1] != "인구" for w in wants) else []) + [around.CREDIT[w.cols[0]] for w in wants if w.cols and w.cols[0] in around.CREDIT] + (["국토교통부 실거래가"] if paid else []) + (["국립중앙의료원 전국 응급의료기관 정보"] if any(w.key[0] == "응급" for w in wants) else [])
    memo = [f"출처: {', '.join(dict.fromkeys(src))}", f"인구는 {when(month['인구'])} 말, 가게는 {when(month['가게'])} 말 자료이고, 집값과 월세는 최근 1년 계약의 중간값입니다.",
            f"나이의 비율은 {base} 전체와, 나머지는 {unit}들의 중간값과 비교했습니다. 순서는 조건마다 매긴 순위를 평균한 것입니다." + (" 표의 가게 수도 주민 1,000명당 수입니다." if per else "")]
    memo += [f"응급실까지의 거리는 {'가게들이 모인 한가운데에서 ' if not u.gu else ''}지도 위로 곧게 쟀습니다."] if any(w.key[0] == "응급" for w in wants) else []
    memo += ["지하철역과 초등학교, 소아과까지의 거리는 동에 있는 가게들의 한가운데에서 지도 위로 곧게 쟀습니다. 걷는 길은 이보다 깁니다."] if any(w.key[0] == "곁" for w in wants) else []
    memo += ["월세는 전용 40㎡ 이하인 오피스텔과 빌라에 보증금 5,000만 원 이하로 새로 맺은 계약만 셌습니다. 다가구주택 원룸은 자료에 없습니다."] if "방" in paid else []
    memo += list(dict.fromkeys(w.note for w in wants if w.note))
    head = [f"응급실 {living.NEAR}km 안" if w.key[0] == "응급" and u.gu else f"{w.name} {around.km(reach(w))} 안" if w.key[0] == "곁" and u.gu else w.name for w in wants]
    table = _table([unit, *head], [(name[i], *(show(w, values[w.key][i], u.gu).removesuffix(" 원") for w in wants)) for i in order[:30]]) + (["", f"- 맞는 {unit} {n}곳 가운데 앞의 30곳입니다."] if n > 30 else [])
    w = soft[0]
    size = "km" if w.key[0] == "곁" and not u.gu else "%" if w.key[0] == "곁" else "곳" if w.key[0] == "당" else "km" if w.key[0] == "응급" and not u.gu else "%" if w.key[0] == "응급" else match.unit_of(w)
    chart = _bar(f"{'주민 1,000명당 ' if w.key[0] == '당' else ''}{head[wants.index(w)]}, 잘 맞는 {unit}부터", size, [(name[i].split()[-1], round(float(values[w.key][i]), 2 if size == "km" or w.cols and w.cols[0] in around.CREDIT else 1 if size in ("%", "곳") else None)) for i in order[:12]])
    return {"됨": True, "답": (front + text).strip(), "읽은 뜻": f"{where}에서 {both(wants, u.gu)} {unit}", "메모": memo, "줄": table, "그래프": [chart], "예시": asks(q, people, where, u, name[order[0]])}


def _ul(w):
    return w + ("을" if (ord(w[-1]) - 0xAC00) % 28 else "를")


def prices(u, top, name, wants):
    """집값을 조건으로 넣지 않았으면 앞의 세 곳이 얼마인지 한 문장으로."""
    if any(w.paid for w in wants):
        return ""
    v = u.value(CHEAP_LEASE)
    got = [f"{name[i]} {eok(v[i])}" for i in top if v is not None and pd.notna(v[i])]
    return f"84㎡ 안팎 아파트의 전세금은 {', '.join(got)}쯤입니다. " if got else ""


def asks(q, people, where, u, best):
    """이어서 물을 것: 값을 넣어 좁히기, 맨 앞의 동네, 다른 사람."""
    side = where if where in u.town.at and u.town.at[where][0][0] == "시도" else HERE
    kin = people[0] if people else ""
    more = [f"{side}에서 {x} 좋은 동네는?" for k, x in (("아이", "아이 키우기"), ("부모님", "부모님 모시기"), ("혼자", "혼자 살기"), ("신혼", "신혼부부 살기")) if k != kin]
    narrow = {"혼자": f"{side}에서 월세 50만 원 이하이고 혼자 살기 좋은 동네는?", "대학생": f"{side}에서 월세 50만 원 이하이고 혼자 살기 좋은 동네는?"}.get(kin, f"{side}에서 전세 3억 이하이고 {'부모님 모시기' if kin == '부모님' else '신혼부부 살기' if kin == '신혼' else '아이 키우기'} 좋은 동네는?")
    return [narrow, f"{side} {best} 살기 좋아?", more[0]] if where == side and u.name and best else [narrow, *more[:2]]


CARD = [("아이 키우기", "아이 키우기"), ("혼자 살기", "혼자 살기"), ("부모님 모시기", "부모님 모시기"), ("신혼부부", "신혼부부 살기")]


def card(town, live, nation):
    """첫 화면의 카드: 인천에서 누가 사느냐에 따라 맨 먼저 나오는 동네. 물었을 때의 답과 같은 계산이다. [누가, 물을 말, 동네, 고른 조건들]."""
    data = SimpleNamespace(town=town, live=live, money={"nation": nation})
    out = []
    for name, ask in CARD:
        r = reply(q := f"{HERE}에서 {ask} 좋은 동네는?", data)
        if r and r["됨"]:
            head, _, row = ([c.strip() for c in line.strip("|").split("|")] for line in r["줄"][:3])
            out.append([name, q, row[0], [[k, f"{v} 원" if v[-1] in "만억" else v] for k, v in zip(head[1:], row[1:])]])
    return {"곳": HERE, "사람": out} if out else None
