"""「지하철역 가까운 동네」 「송도에 초등학교 몇 개야?」 「공원 제일 많은 구」에 답한다. 지하철역 · 버스 정류장 · 초중고 · 공원 · 소아과 · 약국.

숫자는 facts/around.py가 낸 ask/around.json(행정동마다 한 줄)에서만 가져온다. attach가 그 값을 town.t에 칸으로 붙이므로, 조건을 묶는 match.py와 사람에 맞춰 찾는 people.py도 같은 값을 쓴다.
거리는 동에 있는 가게들의 한가운데에서 곧게 잰 것이라, 걷는 길은 이보다 길다. 어느 학교가 좋은지, 배차가 잦은지는 자료에 없어 말하지 않는다.
"""

import re

import pandas as pd

from .facts import dongs, josa
from .left import lead
from .money import HERE, _bar, _ga, _no, _table
from .town import FEW, MANY, SIDO, eun, groups, spelled, unread, when

SHEET = "ask/around.json"
RAIL, KID, GRADE = "지하철역 거리", "소아과 거리", "초등학교 거리"
THINGS = [  # (질문의 말, 부르는 이름, 세는 칸들, 거리 칸, 「가깝다」고 볼 거리(km))
    (r"(?:지하철|전철|도시\s*철도)\s*역?|역세권|(?<![가-힣])역(?=\s*(?:이|은|과|에서|까지|도|근처|가까|있|없|몇|많|\s))", "지하철역", ["지하철역"], RAIL, 1.0),
    (r"버스\s*(?:정류장|정류소|정거장)|정류장|정류소|정거장", "버스 정류장", ["버스 정류장"], None, None),
    (r"초등\s*학교|초등(?=\s*(?:가까|몇|근처))|초품아", "초등학교", ["초등학교"], GRADE, .5),
    (r"중\s*[·,]?\s*고등\s*학교|중고교", "중고등학교", ["중학교", "고등학교"], None, None), (r"중\s*학교", "중학교", ["중학교"], None, None), (r"고등\s*학교|고교", "고등학교", ["고등학교"], None, None),
    (r"(?<![가-힣])학교(?!\s*(?:급식|폭력))", "초중고", ["초등학교", "중학교", "고등학교"], None, None),
    (r"(?<![가-힣])(?:동네\s*)?공원|놀이터|녹지", "공원", ["공원"], None, None),
    (r"소아\s*(?:청소년)?\s*과", "소아과", ["소아과"], KID, 1.0), (r"약국", "약국", ["약국"], None, None)]
COLUMNS = {"역 거리": RAIL, "정류장": "버스 정류장", "초등학교": "초등학교", "초등학교 거리": GRADE, "중학교": "중학교", "고등학교": "고등학교", "공원": "공원", "소아과": "소아과", "소아과 거리": KID, "약국": "약국"}
FAR = {RAIL, KID, GRADE}
CREDIT = {"지하철역": "국가철도공단 역 위치와 국토교통부 버스정류장 위치", RAIL: "국가철도공단 역 위치와 국토교통부 버스정류장 위치", "버스 정류장": "국토교통부 전국 버스정류장 위치정보", "공원": "전국도시공원정보표준데이터",
          "소아과": "건강보험심사평가원 병의원 및 약국 현황", KID: "건강보험심사평가원 병의원 및 약국 현황", "약국": "건강보험심사평가원 병의원 및 약국 현황",
          **dict.fromkeys(("초등학교", "중학교", "고등학교", GRADE), "한국교육시설안전원 전국초중등학교위치표준데이터")}
NOTE = {"초등학교": "분교는 세지 않았습니다.", "공원": "공원은 지자체가 도시공원으로 등록한 곳입니다. 작은 어린이공원도 한 곳으로 셌고, 국립공원과 한강공원은 들어 있지 않습니다.", "소아과": "소아과는 소아청소년과 전문의가 있는 병원과 의원만 셌습니다.",
        "버스 정류장": "길 양쪽의 정류장은 두 곳으로 셌습니다.", "지하철역": "KTX만 서는 역은 들어 있지 않습니다."}
WORD = "|".join(f"(?:{t[0]})" for t in THINGS)
CLOSE = r"가까(?=[운이워])\S*|가깝\S*|근처|인근|주변|옆|걸어서|도보|역세권|초품아"
COUNT = r"몇\s*(?:개|곳|군데|정거장)?|개수|얼마나|(?:역|정류장|학교|공원|과|약국)\s*(?:의\s*)?수(?=[가는은를\s?]|$)"
HAVE = r"있(?=[어나니는지을습고])\S*|없(?=[어나니는지을습고])\S*"
WHERE = r"어디|어느|동네|곳(?!곳)|데(?=[\s?.!]|$)|지역|순위|도시|시군구|(?<=[은는한른])\s*(?:동|구|시|군)(?=[은는이가을를에의\s?.!]|$)"
NOT = (r"출근|출퇴근|통근|통학|붐[비볐빈벼]|혼잡|한산|주차|충전|따릉이|자전거|날씨|기온|미세|먼지|[비눈]\s*[와오올]|집값|전세|월세|매매|아파트|오피스텔|빌라|원룸|시세|[만억]\s*원?|요금|교통비|버스비|등록금|학생|교사|선생|취업|급식|범죄|사고|전기|전력|주가|주식|물가|카페|식당|맛집|"
       r"편의점|학원|병원(?!\s*말고)|의원|응급|인구|주민|사람|일자리|직장|젊|노인|아이|아기|부모|혼자|신혼|강아지|좋은|좋아|살기|관계|상관|지금|오늘|내일|요즘|일요일|휴일|주말|밤|새벽|문\s*(?:연|여|열|닫)|몇\s*시|막차|첫차|배차|노선|언제|예상|앞으로|늘|줄어|줄었|생기|생긴|개통|개교|폐교|"
       r"대학|놀러|데이트|산책|캠핑|축제|행사|추천|입장|이용|신설|분양|청약|출생|유치원|어린이집|도서관")
LONE = r"(?:지하철|전철|버스)\s*(?:요금|비|값|안|칸|파업|시간|노선)|(?:대|유치원)\s*학교"
FILLER = re.compile(r"(?:제일|가장|많\S*|적\S*|가까\S*|가깝\S*|먼|멀\S*|근처|인근|주변|옆|걸어서|도보|있\S*|없\S*|몇|개|곳|군데|수|얼마나|총|모두|전부|다|대략|혹시|좀|까지|에서|거리|동네|데|지역|어디\S*|어느\S*|순위|도시|시군구|시|군|구|동|읍|면|도|이|가|은|는|을|를|의|에|엔|에는|야|이야|돼|되\S*|됨|알려\S*|"
                    r"찾아\S*|골라\S*|줘|주세요|요|나|우리|개수|안에|이내|로|으로|와|과|랑|이랑|하고|및|둘\S*|상위|순|순으로|비교\S*|주민|대비|비해|수에|\d+\S*|뭐\S*|무슨|이름|목록|비율|평균|전국\S*|우리나라\S*|전체|안|내|중에\S*|중)+")


def frame(town, sheet):
    """동마다 한 줄. 가게 자료의 동 이름이 인구 자료에 없으면(막 나뉜 동) 그 수는 시군구의 나뉘지 않은 몫에 넣는다."""
    at = {c: i for i, c in enumerate(sheet["칸"])}
    d = dongs(town, town.t.index, {k: [n, 0] for n, k in enumerate(sheet["곳"])})
    keys = list(sheet["곳"])
    t = pd.DataFrame([sheet["곳"][keys[int(n)]] for n in d["경도"]], index=d.index, columns=sheet["칸"]).apply(pd.to_numeric, errors="coerce")
    t = t[list(COLUMNS)].rename(columns=COLUMNS)
    rail = pd.Series(0, index=keys)
    for _, _, k in sheet["역"]:
        rail[k] += 1
    t["지하철역"] = [rail[keys[int(n)]] for n in d["경도"]]
    t = t.reindex(town.t.index)
    used, rest = {keys[int(n)] for n in d["경도"]}, {}
    for k in keys:
        if k not in used:
            rest.setdefault(tuple(k.split("|")[:2]), []).append(k)
    whole = town.t[town.t["동"] == ""]
    part = {(r["시도"], r["시군구"] or ""): i for i, r in whole.iterrows()}
    for (side, gu), ks in rest.items():
        side = SHORT.get(side, side[:2])
        i = part.get((side, "" if side == "세종" else gu))
        if i is not None:
            for c, name in COLUMNS.items():
                if name not in FAR:
                    v = [sheet["곳"][k][at[c]] for k in ks]
                    t.loc[i, name] = None if None in v else sum(v)
            t.loc[i, "지하철역"] = sum(rail[k] for k in ks)
    return t


def attach(data):
    """town.t에 칸을 붙인다. 이미 붙였으면 그대로. 자료를 못 받았으면 False."""
    town = data.town
    if town is None or data.live is None:
        return False
    sheet = data.live.get(SHEET)
    if not sheet:
        return False
    if getattr(town, "near", None) is not sheet:
        new = frame(town, sheet)
        for c in new:
            town.t[c] = new[c]
            town._cols.pop(c, None)
        town.near = sheet
    return True


def ready(town):
    return getattr(town, "near", None) is not None


def thing(word):
    """질문의 말이 가리키는 것."""
    return next((t for t in THINGS if re.fullmatch(t[0], word) or re.match(t[0], word)), None)


def plain(q):
    """「역세권이고」를 「지하철역 가까운」으로."""
    for pat, to in ((r"초역세권|역세권", "지하철역 가까운"), (r"초품아(?:인)?", "초등학교 가까운"), (r"숲세권|공세권", "공원 많은"), (r"교통(?:이|도|은)?\s*(?:편[가-힣]*|좋[가-힣]*)", "지하철역 가까운")):
        q = re.sub(rf"{pat}(?:이고|이면서|이며|이|인|에)?(?=\s|[,.?!]|$)", to, q)
    return q


def things(q):
    out = []
    for t in THINGS:
        if re.search(t[0], q):
            out.append(t)
            q = re.sub(t[0], " ", q)
    return out


def close(town, rows, col, near):
    """그 거리 안에 사는 주민의 비율(%). 동 하나하나를 통째로 안이거나 밖으로 본다."""
    d = town.t.loc[sorted(rows)]
    d = d[d[col].notna()]
    return d.loc[d[col] <= near, "인구"].sum() / d["인구"].sum() * 100 if d["인구"].sum() else None


def km(v):
    return f"{v * 1000:.0f}m".replace("0m", "10m") if v < .01 else f"{round(v * 1000, -1):.0f}m" if v < .95 else f"{v:.1f}km".replace(".0km", "km")


def rails(town, rows):
    """그 곳 안에 있는 역 [(이름, 노선들)]. 시군구가 통째로 들어 있으면 동 이름이 바뀐 곳의 역도 넣는다."""
    t = town.t.loc[sorted(rows)]
    size = town.t.groupby(["시도", "시군구"]).size()
    full = {(s, "" if s == "세종" else _bare(g)) for (s, g), n in t.groupby(["시도", "시군구"]).size().items() if n == size[s, g]}
    keys = {(r["시도"], "" if r["시도"] == "세종" else _bare(r["시군구"]), _bare(r["동"])) for _, r in t.iterrows()}
    return [(n, lines) for n, lines, k in town.near["역"] if _key(k) in keys or _key(k)[:2] in full]


SHORT = {v: k for k, v in SIDO.items()}


def _bare(s):
    return re.sub(r"[^가-힣\d]", "", s or "")


def _key(k):
    side, gu, dong = k.split("|")
    side = SHORT.get(side, side[:2])
    return side, "" if side == "세종" else _bare(gu), _bare(dong)


def names(st, many=8):
    """「부평역(1호선, 인천 1호선), 동수역(인천 1호선)」."""
    return ", ".join(f"{n}역({', '.join(lines)})" for n, lines in st[:many]) + (f" 등 {len(st)}곳" if len(st) > many else "")


def per(town, rows, cols):
    n, p = town.total(rows, cols), town.total(rows, ["인구"])
    return n / p * 10_000 if n is not None and p else None


MISS = {"공원": "공원 목록이 표준데이터에 거의 올라와 있지 않아", "버스 정류장": "버스 정류장이 전국 자료에 거의 올라와 있지 않아"}


def one(town, level, rows, items, q):
    """한 곳의 답."""
    where = town.label(level, rows)
    text, table, src = "", [], []
    side = town.t.loc[sorted(rows), "시도"].iloc[0]
    wide = next((c[1] for c in town.at.get(side, []) if c[0] == "시도"), None) if level not in ("시도", "나라") and side != "세종" else None
    base = (side, wide) if wide else ("전국", frozenset(town.t.index)) if level != "나라" else None
    d = town.t.loc[sorted(rows)]
    d = d[d["동"] != ""]
    for n, (_, name, cols, far, near) in enumerate(items):
        head = f"{where}에는 " if n == 0 else ""
        src += [CREDIT[c] for c in cols]
        if name == "지하철역":
            st = rails(town, rows)
            v, before = d[RAIL].dropna(), text
            if st:
                text += f"{head}지하철역이 {len(st)}곳 있습니다" + (f": {names(st)}. " if len(st) <= 40 else ". ")
            else:
                text += f"{head}지하철역이 없습니다. "
            if level == "동" and len(v):
                i = v.idxmin()
                near_st = town.near["역"][nearest_no(town, i)]
                text += (f"동네 한가운데에서 가장 가까운 역은 {near_st[0]}역({', '.join(near_st[1])})이고, 곧은 거리로 {km(v.min())}" + (f"에서 {km(v.max())}" if v.max() - v.min() > .15 else "") + " 떨어져 있습니다. ") if v.min() < 30 else "30km 안에 지하철역이 없습니다. "
                if re.search(r"가까|가깝", q) and v.min() < 30 and not before and st:
                    a, b = text.split("동네 한가운데에서", 1)
                    text = f"{where}의 동네 한가운데에서{b}" + a.replace(head, "이 안에는 ")
            elif len(v) and st:
                text += f"주민의 {close(town, rows, RAIL, near):.0f}%가 역에서 1km 안에 있는 동네에 삽니다. "
            table.append(("지하철역", f"{len(st)}곳", ""))
            continue
        total = town.total(rows, cols)
        if total is None or name in MISS and pd.isna(d[cols[0]]).mean() > .5:
            text += f"{head}{MISS.get(name, name + ' 자료가 없어')} {'' if head else where + '에 '}몇 곳인지 답하지 못합니다. "
            continue
        mine, them = per(town, rows, cols), per(town, base[1], cols) if base else None
        if not total:
            text += f"{head}{_ga(name if name != '초중고' else '초등학교와 중학교, 고등학교')} 없습니다. "
        parts = f"({', '.join(f'{c} {town.total(rows, [c]):,.0f}곳' for c in cols)})" if len(cols) > 1 else ""
        text += "" if not total else f"{head}{_ga(name if name != '초중고' else '초등학교와 중학교, 고등학교가 모두')[: None if name != '초중고' else -1]} {total:,.0f}곳{parts} 있습니다. "
        if base and total:
            r = mine / them if them else 1
            text += f"주민 1만 명에 {mine:.1f}곳꼴로, {base[0] if base[0] == "전국" else base[0] + " 전체"}({them:.1f}곳)" + (f"{'과' if base[0] == '전국' else '와'} 비슷합니다. " if abs(r - 1) < .1 else f"보다 {'많' if r > 1 else '적'}습니다. ")
        elif base:
            text += f"{base[0]} 전체로는 주민 1만 명에 {them:.1f}곳꼴입니다. "
        if far and level == "동" and len(v := d[far].dropna()):
            text += f"동네 한가운데에서 가장 가까운 {eun(name)} 곧은 거리로 {km(v.min())} 떨어져 있습니다. " if len(v) == 1 or v.max() - v.min() < .15 else f"동마다 한가운데에서 가장 가까운 {name}까지는 곧은 거리로 {km(v.min())}에서 {km(v.max())}입니다. "
        table.append((name, f"{total:,.0f}곳", f"{mine:.1f}곳" if mine is not None else ""))
    text += " ".join(NOTE[t[0]] for t in table if t[0] in NOTE)
    lines = _table(["시설", where.split()[-1], "주민 1만 명당"], table) if len(table) > 1 else []
    if len(items) == 1 and items[0][1] == "지하철역" and len(st := rails(town, rows)) > 8:
        lines = _table(["역", "노선"], [(f"{n}역", ", ".join(x)) for n, x in st[:60]])
    charts = []
    if level in ("시군구", "시도") and len(items) == 1 and items[0][1] != "지하철역":
        groups = units(town, rows, level == "시도")
        v = sorted(((k.split()[-1], town.total(r, items[0][2])) for k, r in groups.items()), key=lambda x: -(x[1] or 0))
        charts = [_bar(f"{where} {items[0][1]}, 많은 {'시군구' if level == '시도' else '동'}부터", "곳", [(k, x) for k, x in v[:12] if x is not None])]
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{where}의 {', '.join(i[1] for i in items)}", "메모": memo(town, src), "줄": lines, "그래프": charts}


def nearest_no(town, i):
    """그 동에서 가장 가까운 역의 번호."""
    if getattr(town, "_rail", None) is None or town._rail[0] is not town.near:
        keys = {_key(k): v[0] for k, v in town.near["곳"].items()}
        town._rail = town.near, keys
    r = town.t.loc[i]
    return town._rail[1][(r["시도"], "" if r["시도"] == "세종" else _bare(r["시군구"]), _bare(r["동"]))]


def memo(town, src, more=()):
    m = town.near["달"]
    return ["출처: " + ", ".join(dict.fromkeys(src)), f"정류장은 {when(m['정류장'])}, 학교는 {when(m['학교'])}, 공원은 {when(m['공원'])}, 소아과와 약국은 {when(m['병원'])} 자료입니다.",
            "시설이 어느 동에 있는지는 가장 가까운 가게의 행정동으로 정해, 경계에 있는 곳은 옆 동으로 셌을 수 있습니다(주소와 맞춰 보니 학교 96%, 공원 91%가 같았습니다).",
            "거리는 동에 있는 가게들의 한가운데에서 지도 위로 곧게 쟀습니다. 걷는 길은 이보다 깁니다.", *more]


def units(town, rows, gu):
    """줄 세울 곳들 {이름: 줄들}."""
    t = town.t.loc[sorted(rows)]
    wide = t["시도"].nunique() > 1
    if gu:
        return {(f"{s} {g}" if wide else g).strip() or s: frozenset(x.index) for (s, g), x in t.groupby(["시도", "시군구"])}
    t = t[(t["동"] != "") & ~t["동"].str.endswith("출장소")]
    many = t["시군구"].nunique() > 1
    return {" ".join(x for x in (r["시도"] if wide else "", r["시군구"] if many else "", r["동"]) if x): frozenset([i]) for i, r in t.iterrows()}


SMALL, SMALL_GU = 5000, 50_000  # 주민이 이보다 적은 곳은 줄 세울 때 뺀다


def rank(town, level, rows, item, q, front):
    """줄 세우기. 거리를 물으면 가까운 것부터, 수를 물으면 많은 것부터."""
    _, name, cols, far, near = item
    where = town.label(level, rows) if level != "나라" else "전국"
    gu = level in ("나라", "시도") and bool(re.search(r"도시|시군구|구별|(?:어느|무슨|어떤|[은는한른])\s*(?:구|시|군)(?=[은는이가을를에의\s?.!]|$)", q))
    few = bool(re.search(rf"{FEW}|없는", q)) and not re.search(r"많", q)
    dist = far and not re.search(r"많|적은|적어|적게|없는|수(?=[가\s])", q)
    away = dist and bool(re.search(r"먼|멀", q))
    all_ = units(town, rows, gu)
    kind = re.search(r"(도시)|(?:어느|무슨|어떤|[은는한른])\s*(시|구|군)(?=[은는이가을를에의\s?.!]|$)", q) if gu else None
    if kind and (kind[1] or kind[2] == "시"):  # 「경기도에서 학교 많은 시」. 수원이나 용인은 구를 합친 도시로 센다
        cities = {k: v for k, (_, v) in groups(town, rows, "도시").items()}
        all_ = cities if len(cities) > 1 else all_
    elif kind and len(named := {k: v for k, v in all_.items() if k.endswith(kind[2])}) > 2:
        all_ = named
    least = SMALL_GU if gu else SMALL
    people = {k: town.total(r, ["인구"]) or 0 for k, r in all_.items()}
    kept = {k: r for k, r in all_.items() if people[k] >= least}
    if len(kept) < 3:
        kept, least = all_, 0
    if len(kept) < 2:
        return None
    unit = ("시군구" if not kind else "시" if kind[1] or kind[2] == "시" else kind[2]) if gu else "동"
    if dist and gu:
        v = {k: close(town, r, far, near) for k, r in kept.items()}
        say, head, size = (lambda x: f"{x:.0f}%"), f"{name} {km(near)} 안에 사는 주민", "%"  # noqa: E731
    elif dist:
        v = {k: town.t.at[min(r), far] for k, r in kept.items()}
        say, head, size = km, f"{name}까지", "km"
    else:
        v = {k: town.total(r, cols) for k, r in kept.items()}
        say, head, size = (lambda x: f"{x:,.0f}곳"), name, "곳"  # noqa: E731
    v = {k: x for k, x in v.items() if x is not None and pd.notna(x)}
    if len(v) < 2:
        return _no(f"{where}의 {name} 자료가 없어 순위를 매기지 못합니다.")
    up = dist and not gu and not away or not dist and few or dist and gu and away
    order = sorted(v, key=lambda k: (v[k] if up else -v[k], -people[k]))
    text = front
    if dist and not gu:
        inside = [k for k in v if v[k] <= near]
        if not away:
            text += f"{where}의 동 {len(v):,}곳 가운데 {len(inside):,}곳이 {name}에서 {km(near)} 안에 있습니다. " if inside else f"{where}에는 {name}에서 {km(near)} 안에 있는 동이 없습니다. "
        text += ("" if text != front else f"{where}에서 ") + f"동네 한가운데에서 {name}까지 가장 {'먼' if away else '가까운'} 곳은 " + ", ".join(f"{k}({station(town, kept[k]) if name == '지하철역' else ''}{say(v[k])})" for k in order[:5]) + " 순입니다. "
    elif dist:
        text += f"{where}에서 {name} {km(near)} 안에 있는 동네에 사는 주민의 비율이 가장 {'낮은' if away else '높은'} 곳은 " + ", ".join(f"{k}({say(v[k])})" for k in order[:5]) + " 순입니다. "
    else:
        tie = [k for k in order if v[k] == v[order[0]]]
        none = "없는" in q and v[order[0]] > 0
        text += f"{where}에는 {_ga(name)} 한 곳도 없는 {_ga(unit)} 없습니다. " if none else ""
        if none:
            text += f"가장 적은 곳은 {', '.join(f'{k}({say(v[k])})' for k in order[:3])} 순입니다. "
        elif few and v[order[0]] == 0 and len(tie) <= 5:
            text += f"{where}에서 {_ga(name)} 한 곳도 없는 {eun(unit)} {', '.join(tie)}입니다. "
        elif few and len(tie) > 5:
            text += f"{where}에서 {_ga(name)} {'한 곳도 없는' if v[order[0]] == 0 else say(v[order[0]]) + '뿐인'} {eun(unit)} {len(tie)}곳입니다. 주민이 많은 순으로 {', '.join(tie[:5])}입니다. "
        else:
            text += f"{where}에서 {_ga(name)} 가장 {'적은' if few else '많은'} 곳은 {order[0]}({say(v[order[0]])})입니다. 그다음은 {', '.join(f'{k}({say(v[k])})' for k in order[1:4])}입니다. "
        rate = {k: x / people[k] * 10_000 for k, x in v.items() if people[k]}
        best = sorted(rate, key=lambda k: rate[k] if few else -rate[k])
        if best[0] != order[0] and not (few and rate[best[0]] == 0) and not none:
            text += f"주민 수에 비해서는 {_ga(best[0])} 가장 {'적습니다' if few else '많습니다'}(주민 1만 명에 {rate[best[0]]:.1f}곳). "
    gone = len(kept) - len(v)
    text += (f"주민이 {least:,}명보다 적은 곳은 빼고 비교했습니다. " if least and len(kept) < len(all_) else "") + (f"자료가 없는 {unit} {gone:,}곳도 뺐습니다. " if gone else "")
    text += NOTE.get(name, "")
    text = text.replace("초중고", "학교(초등학교와 중학교, 고등학교)", 1) if re.search(r"(?<![가-힣])학교", q) else text
    lines = _table([unit, head] + (["가장 가까운 역"] if dist and not gu and name == "지하철역" else []), [(k, say(v[k]), *([station(town, kept[k], False)] if dist and not gu and name == "지하철역" else [])) for k in order[:30]])
    chart = _bar(f"{where} {head}, {'먼' if away else '가까운' if dist and not gu else '적은' if few else '많은'} 곳부터", size, [(k.split()[-1], round(float(v[k]), 2 if size == "km" else None)) for k in order[:12]])
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{where}에서 {_ga(name)} {('먼' if away else '가까운') if dist else '적은' if few else '많은'} {unit}", "메모": memo(town, [CREDIT[far] if dist else CREDIT[cols[0]]]), "줄": lines, "그래프": [chart]}


LIVES = r"(?:사는|거주하는)\s*(?:사람|주민|인구|국민|비율|비중)|주민|인구\s*(?:비율|비중)"
SHARE = r"비율|비중|퍼센트|프로(?=[?.!\s]|$|나|야)|%|몇\s*명"


def share(town, spots, item, front):
    """「서울에서 역세권에 사는 사람 몇 퍼센트?」. 가까이 사는 주민의 비율을 말하고, 전국이나 시도와 견준다."""
    _, name, _, far, near = item
    whole = town.t.index
    every = {k: v for k, x in town.t.groupby("시도") if (v := close(town, x.index, far, near)) is not None}
    all_ = close(town, whole, far, near)
    rows = [(town.label(*s), close(town, s[1], far, near), s) for s in spots]
    if all_ is None or any(v is None for _, v, _ in rows):
        return _no(f"말씀하신 곳의 {name} 거리 자료가 없어 답하지 못합니다.")
    order = sorted(every, key=lambda k: -every[k])
    say = lambda v: f"{v:.1f}%"  # noqa: E731
    head, none = f"{name}에서 {km(near)} 안에 있는 동네에 사는 주민은 ", [k for k in order if every[k] == 0]
    if not rows:
        text = f"{head}전국의 {say(all_)}입니다. 시도 가운데 가장 높은 곳은 {', '.join(f'{k}({say(every[k])})' for k in order[:3])} 순입니다. " + (f"{', '.join(none)}에는 그런 동네가 없습니다. " if none else f"가장 낮은 곳은 {order[-1]}({say(every[order[-1]])})입니다. ")
    else:
        text = (head + ", ".join(f"{k}의 {say(v)}" for k, v, _ in rows) + "입니다. " if any(v for _, v, _ in rows) else f"{', '.join(k for k, *_ in rows)}에는 {name}에서 {km(near)} 안에 있는 동네가 없습니다. ") + f"전국은 {say(all_)}입니다. "
        if len(rows) == 1 and rows[0][2][0] == "시도" and (here := next((k for k in every if every[k] == rows[0][1]), None)):
            at = order.index(here)
            text += "" if here in none else f"시도 {len(order)}곳 가운데 {f'{at + 1}번째로' if at else '가장'} 높습니다. "
    text += f"동네 한가운데에서 {name}까지 곧게 잰 거리로, 동 하나를 통째로 안이나 밖으로 셌습니다. {NOTE.get(name, '')}".strip()
    return {"됨": True, "답": front + text, "읽은 뜻": f"{', '.join(k for k, *_ in rows) or '전국'}에서 {name} {km(near)} 안에 사는 주민의 비율", "메모": memo(town, [CREDIT[far]]),
            "줄": _table(["곳", f"{name} {km(near)} 안에 사는 주민"], [*((k, say(v)) for k, v, _ in rows), ("전국", say(all_)), *((k, say(every[k])) for k in order)]),
            "그래프": [_bar(f"{name} {km(near)} 안에 사는 주민의 비율", "%", [(k, round(every[k], 1)) for k in order])], "예시": ["인천에서 지하철역 가까운 동네는?", "역세권에 사는 사람 비율은?"]}


def mixed(question, data):
    """「전세 3억 이하이고 지하철역 가까운 동네」. 조건을 묶는 답(match.py)이 월세나 집값만 보는 답보다 먼저 받게 한다."""
    if data.town is None or not re.search(WORD, plain(question)) or not attach(data):
        return None
    from . import match  # match.py가 이 파일의 표를 쓴다
    r = match.reply(question, data.town)
    return r if r and r["됨"] else None


def station(town, rows, tail=True):
    return town.near["역"][nearest_no(town, min(rows))][0] + ("역 " if tail else "역")


CITY = r"서울|수도권|부산|대구|인천|광주|대전"
LINE = rf"(?:(?P<시>{CITY})\s*(?:지하철\s*|도시\s*철도\s*)?)?(?P<번>\d{{1,2}})\s*호선|(?P<이름>GTX|지티엑스|신분당|수인\s*분당|분당|경의\s*중앙|경춘|공항\s*철도|서해|경강|신림|우이\s*신설|김포\s*(?:골드\s*라인|경전철|도시\s*철도)|골드\s*라인|의정부\s*경전철|용인\s*경전철|에버라인|부산\s*김해\s*경전철|김해\s*경전철|동해|대경)\s*-?\s*(?:[aA](?![a-zA-Z]))?\s*(?:노선|라인|선)?"
NAMED = {"지티엑스": "GTX-A", "GTX": "GTX-A", "신분당": "신분당선", "수인분당": "수인분당선", "분당": "수인분당선", "경의중앙": "경의중앙선", "경춘": "경춘선", "공항철도": "공항철도", "서해": "서해선", "경강": "경강선", "신림": "신림선", "우이신설": "우이신설선", "골드라인": "김포골드라인",
         "김포경전철": "김포골드라인", "김포도시철도": "김포골드라인", "김포골드라인": "김포골드라인", "의정부경전철": "의정부경전철", "용인경전철": "용인경전철", "에버라인": "용인경전철", "부산김해경전철": "부산김해경전철", "김해경전철": "부산김해경전철", "동해": "동해선", "대경": "대경선"}
NOT_LINE = r"집값|아파트|전세|월세|매매|시세|오피스텔|빌라|원룸|[만억]\s*원?|요금|붐[비볐빈벼]|혼잡|막차|첫차|배차|몇\s*시|언제|파업|지연|사람|승객|개통|연장|환승|몇\s*분|걸려|가는\s*(?:법|길)|날씨|카페|식당|맛집|가게|학교|병원|약국|초등|공원|버스|좋은|살기"


def line(q, data):
    """「서울 2호선 역 몇 개야」 「일산 GTX역 가까운 동네」 「킨텍스역 몇 호선이야」. 노선 하나의 역과, 역 하나의 노선. 물은 것이 아니면 None."""
    town = data.town
    if town is None or data.live is None or re.search(NOT_LINE, q):
        return None
    where = lambda k: re.sub(r"\s+", " ", re.sub(r"^\S+?(?=\|)", lambda m: SHORT.get(m[0], m[0][:2]), k).replace("|", " ")).strip()  # noqa: E731
    asks = ["서울 9호선 역 어디 있어?", "강남역 몇 호선이야?", "인천에서 지하철역 가까운 동네는?"]
    memo_ = ["출처: 국가철도공단 역 위치와 국토교통부 버스정류장 위치", "환승역은 노선마다 한 곳으로 셌습니다. 역이 있는 동은 가장 가까운 가게의 행정동이라, 경계에 있으면 옆 동일 수 있습니다."]
    if m := re.fullmatch(r"(?:(?P<곳>[가-힣]{2,4})\s+)?(?P<역>[가-힣\d.·]+?)역(?:은|는|이|에는|에)?\s*(?:지하철\s*)?(?:몇\s*호선|무슨\s*(?:호?선|노선)|어떤\s*(?:호?선|노선)|노선)\S*(?:\s*(?:있|지나|다니|서)\S*)?\s*[?.!]*", q.strip()):
        if not attach(data):
            return None
        hit = [(n, ls, k) for n, ls, k in town.near["역"] if n == m["역"] or n == m["역"] + "역"]
        if not hit:
            return None
        n, ls, k = hit[0]
        text = " ".join(f"{a}역에는 {josa(', '.join(b), '이', '가')} 지나갑니다. {where(c)}에 있습니다." for a, b, c in hit)
        return {"됨": True, "답": text, "읽은 뜻": f"{n}역의 노선", "메모": memo_[:1], "줄": [], "그래프": [], "예시": asks}
    m = re.search(LINE, q)
    if not m or not re.search(r"역|정거장|동네|지나|호선|노선|GTX|지티엑스", q) or not re.search(rf"{COUNT}|{HAVE}|{WHERE}|{CLOSE}|역\s*(?:목록|이름|들|전부|알려|뭐)|지나", q):
        return None
    if m["이름"] == "분당" and not re.search(r"분당\s*선", m[0]) or m["이름"] in ("서해", "신림", "경춘", "동해", "대경", "경강") and "선" not in m[0]:
        return None
    if not attach(data):
        return None
    has = {x for _, ls, _ in town.near["역"] for x in ls}
    if m["번"]:
        city = "" if m["시"] in (None, "서울", "수도권") else m["시"]
        name = f"{city} {m['번']}호선".strip()
        rest = q[:m.start()] + (" 서울 " if m["시"] == "서울" else " ") + q[m.end():]
        if name not in has and not city:
            name = next((f"{c} {m['번']}호선" for c in ("부산", "대구", "인천", "광주", "대전") if f"{c} {m['번']}호선" in has and c in rest), name)
    else:
        name, rest = NAMED[re.sub(r"\s", "", m["이름"])], q[:m.start()] + " " + q[m.end():]
    if name not in has:
        return _no(f"{name}은 역 자료에 없습니다. 자료에 있는 노선은 {', '.join(sorted(has))}입니다.") | {"예시": asks}
    places, rest = town.find(re.sub(rf"{WORD}|(?<![가-힣])역(?=\s|[?.!은는이가]|$)|호선|노선|근처|주변", " ", rest))
    if isinstance(places, str) or [w for w in unread(rest) if not FILLER.fullmatch(w) and not re.fullmatch(r"(?:역\S*|지나\S*|다니\S*|어디어디\S*|들|알려\S*|서는|사는데|살|사는|이사\S*|가려\S*|집)", w)]:
        return None
    rows = frozenset().union(*(max(c, key=lambda x: town.total(x[1], ["인구"]) or 0)[1] for c in places)) if places else None
    whole = [(n, ls, k) for n, ls, k in town.near["역"] if name in ls]
    inside = {n for n, ls in rails(town, rows)} if rows else None
    got = [x for x in whole if inside is None or x[0] in inside]
    label = ", ".join(town.label(*max(c, key=lambda x: town.total(x[1], ["인구"]) or 0)) for c in places) if places else ""
    call = "GTX-A 노선" if name == "GTX-A" else name
    if not got:
        near = {}
        for n, _, k in whole:
            near.setdefault(" ".join(where(k).split()[:2]), []).append(n)
        return {"됨": True, "답": f"{label}에는 {call}의 역이 없습니다. {eun(call)} {', '.join(near)}에 역이 {len(whole)}곳 있습니다.", "읽은 뜻": f"{label}의 {call} 역", "메모": memo_, "줄": [], "그래프": [], "예시": asks}
    by = {}
    for n, _, k in got:
        by.setdefault(" ".join(where(k).split()[:2 if not rows or len(got) > 8 else 3]), []).append(f"{n}역" if not n.endswith("역") else n)
    text = f"{label + '에는 ' if label else ''}{_ga(call + '의 역')} {len(got)}곳 있습니다. " if label else f"{eun(call)} 역이 모두 {len(got)}곳입니다. "
    if len(got) <= 12:
        text += ", ".join(f"{n}역({where(k)})" for n, _, k in got) + "입니다. "
    else:
        top = sorted(by.items(), key=lambda x: -len(x[1]))
        text += f"역이 가장 많은 곳은 {', '.join(f'{k}({len(v)}곳)' for k, v in top[:4])}입니다. "
    text += "GTX의 다른 노선은 역 자료에 없습니다. " if name == "GTX-A" else ""
    if m["번"] and not m["시"] and not places and (also := [c for c in ("부산", "대구", "인천", "광주", "대전") if f"{c} {m['번']}호선" in has]):
        text += f"수도권의 {name}으로 답했습니다. {', '.join(also)}에도 {m['번']}호선이 있어, 도시 이름을 함께 적으면 그곳으로 답합니다. "
    text += "역까지 얼마나 가까운지는 노선마다 따로 재지 않아, 역이 있는 곳을 적었습니다. " if re.search(rf"{CLOSE}", q) else ""
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{label} {call} 역".strip(), "메모": memo_, "줄": _table(["역", "있는 곳", "지나는 노선"], [(f"{n}역", where(k), ", ".join(ls)) for n, ls, k in got]), "그래프": [], "예시": asks}


STOP = r"(?<![가-힣])(?P<역>[가-힣\d]{1,8}?)역(?:\s*(?:근처|주변|인근|부근|앞|쪽|둘레))?(?:에서|에는|에|의|은|는)?(?=\s)"


def stop(name, q, data):
    """그 이름의 역이 있는 동의 줄. 여러 도시에 있으면 되묻는 답(dict), 없으면 None. 역 자료를 먼저 붙여 두어야 한다(attach)."""
    hit = [(n, k) for n, _, k in data.town.near["역"] if n in (name, name + "역")]
    where = lambda k: re.sub(r"^\S+?(?=\|)", lambda x: SHORT.get(x[0], x[0][:2]), k).replace("|", " ")  # noqa: E731
    at = sorted({where(k) for _, k in hit})
    at = [a for a in at if a.split()[0] in q] or at
    if len(at) > 1:
        return _no(f"{name}역은 {', '.join(at)}에 있습니다. 도시 이름을 함께 적어 주세요.")
    if not at:
        return None
    key = _key(next(k for _, k in hit if where(k) == at[0]))
    return frozenset(i for i, r in data.town.t.iterrows() if r["동"] and (r["시도"], "" if r["시도"] == "세종" else _bare(r["시군구"]), _bare(r["동"])) == key) or None


def by_station(q, data):
    """「강남역 버스 정류장 몇 개야」 「부평역 근처 초등학교」를 그 역이 있는 동으로 바꾸어 답한다. 역 이름이 없거나 물은 것이 없으면 None."""
    m = re.search(STOP, q)
    if not m or data.town is None or data.live is None or not things(q[:m.start()] + " " + q[m.end():]) or not attach(data):
        return None
    rest = data.town.find(re.sub(WORD, " ", f"{q[:m.start()]} {q[m.end():]}"))[1]
    if re.search(NOT, rest) or [w for w in unread(rest) if not FILLER.fullmatch(w)]:
        return None
    rows = stop(m["역"], q, data)
    if not rows or isinstance(rows, dict):
        return rows
    r, at = one(data.town, "동", rows, things(q[:m.start()] + " " + q[m.end():]), q), data.town.label("동", rows)
    front = f"{m['역']}역이 있는 {at.split()[-1]}으로 답합니다. "
    return r | {"답": front + r["답"], "예시": ["인천에서 지하철역 가까운 동네는?", "강남역 몇 호선이야?", "부평구에 소아과 몇 곳 있어?"]}


EXACT = re.compile(r"(?:에|에는|의|은|는)?\s*(?:약국|소아\s*(?:청소년)?\s*과|초등학교|중학교|고등학교|공원|(?:버스\s*)?정류장)(?:이|가|은|는)?\s*(?:(?:지금|총|모두|전부)\s*)*(?:몇\s*(?:개|곳|군데)\S*|얼마나?\S*|있\S*|되\S*|\s)+[?.!]*")


def exact(question, data):
    """「금사면 약국 몇 개야」 「계곡면 초등학교 몇 개야」. 동 이름을 다 적고 몇 곳인지만 물었으면 먼저 답한다. 이름의 글자를 금값(금 사면)이나 계곡으로 읽던 것."""
    left = spelled(question, data.town)
    r = reply(question, data) if left is not None and EXACT.fullmatch(left) else None
    return r if r and r["됨"] else None


def reply(question, data):
    q = question.strip()
    if r := line(q, data) or by_station(q, data):
        return r
    town = data.town
    if town is None or data.live is None or not re.search(WORD, q) or re.search(LONE, q):
        return None
    if not attach(data):  # 여기서 자료를 청해 두면 조건을 묶는 답(match.py)도 쓴다
        return None
    named = re.fullmatch(rf"[가-힣\d]+(?:\s+[가-힣\d]+)?\s+(?:{WORD})\s*[?.!]*", q)  # 「강남구 초등학교」처럼 곳과 시설의 이름만 적은 것
    live = re.search(LIVES, q) and (re.search(SHARE, q) or re.search(r"사는\s*(?:사람|주민|인구)(?:은|는|수)?\s*[?.!]*$", q)) and not re.search(r"청년|노인|어르신|아이|어린이|청소년|여자|남자|여성|남성|외국인|1인|혼자|\d\s*[세대]", q)
    if not live and not re.search(rf"{COUNT}|{HAVE}|{WHERE}|{CLOSE}|{MANY}|{FEW}|멀|먼|없|알려|어때|목록|뭐|무슨|이름", q) and not named:
        return None
    items = things(q)
    said = re.sub(rf"{LIVES}|{SHARE}|{CLOSE}|사[는람]", " ", re.sub(WORD, " ", q)) if live else re.sub(WORD, " ", q)
    places, rest = town.find(said)
    if re.search(NOT, q if isinstance(places, str) else rest):  # 곳 이름을 뺀 나머지에서 본다. 「노인동」의 노인은 사람이 아니다
        return None
    if isinstance(places, str):
        return _no(f"{eun(rest)} 2026년 7월에 {places}로 바뀌었습니다. 새 이름으로 물어보세요.")
    nation = re.search(r"전국|우리\s*나라", q)
    if nation and not any(c[0] != "나라" for cs in places for c in cs) and all(i[1] in ("초등학교", "중학교", "고등학교") for i in items) and not re.search(WHERE, q):
        return None  # 전국의 학교 수와 그 흐름은 나라 통계(figures.py)가 답한다
    spots = []
    for cands in places:
        c = sorted(cands, key=lambda x: -(town.total(x[1], ["인구"]) or 0))
        if len(c) > 1 and town.total(c[0][1], ["인구"]) < 5 * town.total(c[1][1], ["인구"]):
            return _no(f"이름이 같은 곳이 여럿입니다({', '.join(town.label(*x) for x in c[:4])}). 시나 구 이름을 함께 적어 주세요.")
        spots.append(c[0])
    left = [w for w in unread(rest) if not FILLER.fullmatch(w)]
    if any(re.search(r"[가-힣]역$|대$", w) for w in left) or len(left) > 1:
        return None
    if not live and not spots and not nation and re.search(COUNT, q) and not re.search(WHERE, q):  # 「초등학교 몇 개야」는 나라 통계(figures.py)가 답한다
        return None
    asks = ["인천에서 지하철역 가까운 동네는?", "송도에 초등학교 몇 개 있어?", "공원 많은 동네는?", "부평구에 소아과 몇 곳 있어?"]
    front = lead(left)
    if live and len(items) == 1 and items[0][3] and not re.search(WHERE, q):
        return share(town, spots, items[0], front)
    ranks = re.search(rf"{MANY}|{FEW}|가까|가깝|먼|멀|없는|역세권|초품아", q) and re.search(WHERE, q) and not re.search(r"(?:제일|가장)\s*가까운\s*(?:지하철|전철|역|초등|소아|약국|공원|버스|정류장)", q)
    if len(spots) > 1:
        rows = [(town.label(*s), s) for s in spots[:5]]
        parts = [(name, [(k, len(rails(town, s[1])) if name == "지하철역" else town.total(s[1], cols)) for k, s in rows]) for _, name, cols, _, _ in items]
        if any(v is None for _, vs in parts for _, v in vs):
            return _no("말씀하신 곳 가운데 자료가 없는 곳이 있어 비교하지 못합니다.")
        text = " ".join(f"{eun(name)} " + ", ".join(f"{k} {v:,.0f}곳" for k, v in vs) + "입니다." + (f" {_ga(max(vs, key=lambda x: x[1])[0])} {'더' if len(vs) == 2 else '가장'} 많습니다." if len({v for _, v in vs}) > 1 else "") for name, vs in parts)
        rate = [(name, [(k, per(town, s[1], cols)) for k, s in rows]) for _, name, cols, _, _ in items]
        text += " 주민 1만 명당으로는 " + ", ".join(f"{name if len(rate) > 1 else ''} {', '.join(f'{k} {v:.1f}곳' for k, v in vs)}".strip() for name, vs in rate) + "입니다. " + " ".join(NOTE[i[1]] for i in items if i[1] in NOTE)
        return {"됨": True, "답": (front + text).strip(), "읽은 뜻": f"{', '.join(k for k, _ in rows)}의 {', '.join(i[1] for i in items)}", "메모": memo(town, [CREDIT[c] for i in items for c in i[2]]),
                "줄": _table(["시설", *(k.split()[-1] for k, _ in rows)], [(name, *(f"{v:,.0f}곳" for _, v in vs)) for name, vs in parts]), "그래프": [], "예시": asks}
    if ranks and len(items) == 1:
        level, rows = spots[0] if spots else ("나라", frozenset(town.t.index))
        if level == "나라" and not nation and not re.search(r"도시|시군구|시도|(?:어느|무슨|어떤|[은는한른])\s*(?:구|시|군)(?=[은는이가을를에의\s?.!]|$)", q):
            (level, rows), front = town.at[HERE][0], front + f"지역 이름이 없어 {HERE}으로 답합니다. 다른 시도는 이름을 넣어 물어보시면 답합니다. "
        if level != "동" and (r := rank(town, level, rows, items[0], q, front)):
            return {"예시": [x for x in asks if x != q]} | r
    if ranks and len(items) > 1:
        return None  # 조건을 묶은 질문은 match.py가 답한다
    if not spots:
        if not nation:
            if re.search(r"알려|목록|이름", q) and not left:
                name = items[0][1]
                return _no(f"어느 동네를 물으셨는지 알 수 없습니다. 「부평구 {name} 알려줘」처럼 구나 동네의 이름을 함께 적어 주세요.") | {"예시": asks}
            return None
        spots = [("나라", frozenset(town.t.index))]
    r = one(town, *spots[0], items, q)
    return r | {"답": (front + r["답"]).strip(), "예시": [x for x in asks if x != q]}
