"""오피스텔과 빌라(연립 · 다세대)의 월세와 전세를 묻는 질문에 답한다.

숫자는 part5_money/small.py가 낸 ask/rent.json에서만 가져온다. 아파트는 money.py가 답한다.
맞는 질문이 아니거나 아직 받지 못한 시도면 None을 돌려주어 나머지 규칙이 답하게 한다.
다가구나 단독주택의 원룸은 자료에 없어 그렇게 밝힌다.
"""

import re

from .left import lead
from .money import DEARER, _bar, _no, _table, edge, nicknamed, renamed
from .town import eun

SHEET = "ask/rent.json"
CREDIT = "국토교통부 오피스텔 · 연립다세대 전월세 실거래가"
ASKS = ["부평구 오피스텔 월세 얼마야?", "인천에서 원룸 월세가 가장 싼 동네는?", "마포구 빌라 전세 얼마야?"]
KIND = r"오피스텔|빌라|다세대|연립|원룸|투룸|쓰리룸|자취"
GONE = r"지하철(?:역)?|전철(?:역)?|역세권|(?<![가-힣])역(?=(?:이|에서)?\s*가까)|버스|공원|주차|엘리베이터|풀옵션|옵션|신축|(?<![대가-힣])(?:초등|중|고등)?학교|어린이집|유치원|도서관|범죄|치안|안전한?|조용한?|깨끗한?|반려\s*동물|애완"  # 자료에 없는 조건. 빼고 답하면서 뺐다고 밝힌다
RANK = r"제일|가장|젤|순위|싼\s*(?:곳|동네|동|구|데|지역)|비싼\s*(?:곳|동네|동|구|데|지역)|저렴한\s*(?:곳|동네|동|구|데|지역)|어디|추천|싼데|(?:싸고|싸면서|저렴하고|저렴하면서|비싸고)(?=.*(?:동네|곳|지역|데))"
NICK = {"송도": "송도동", "청라": "청라동", "논현": "논현동", "구월": "구월동"}


def won(x):
    """만 원. 「8,500만 원」 「1억 2,000만 원」."""
    a, b = divmod(int(x), 10_000)
    return f"{a}억" + (f" {b:,}만" if b else "") + " 원" if a else f"{b:,}만 원"


def plain(gu):
    """동네 표의 「수원시 장안구」를 거래 표의 「수원 장안구」로."""
    return re.sub(r"시 (?=\S+구$)", " ", gu)


def where(q, sheet, town):
    """(시도, 구, 동). 모르는 것은 빈 글. 이름이 같은 동이 여럿이면 계약이 가장 많은 곳."""
    side = gu = ""
    big = ""
    small = True  # 동네 표에서 못 찾았거나 동으로 찾았다
    found = town.find(q)[0] if town else []
    if isinstance(found, str):
        return None
    if found and found[0][0][0] != "나라":
        cands = found[0]
        if len(cands) > 1 and all(c[0] == "시군구" for c in cands):  # 「중구」
            return None
        c = max(cands, key=lambda x: town.total(x[1], ["인구"]))
        r = town.t.loc[min(c[1])]
        side = r["시도"]
        if side == "전남광주":
            side = "광주" if (r["시군구"] or "") in ("동구", "서구", "남구", "북구", "광산구") else "전남"
        gu = plain(r["시군구"] or "") if c[0] != "시도" else ""
        if c[0] == "시군구" and (town.t.loc[list(c[1]), "시군구"].nunique() > 1 or gu not in sheet["시도"].get(side, {}).get("구", {})):  # 「수원시」. 구마다 나뉜 도시
            gu = (r["시군구"] or "").split()[0]
        small = c[0] == "동"
        big = gu
        if small:
            gu = "" if len(cands) > 1 else gu
    words = [w if w in NICK else re.sub(r"(?<=[가-힣]{2})(?:에서|에는|에|은|는|이|가|의|도|쪽|근처|주변)+$", "", w) for w in re.findall(r"[가-힣\d]+", q)]
    words = [NICK.get(w, re.sub(r"(?<=[가-힣]{2})역$", "동", w)) for w in words]
    words += [f"{w}동" for w in words if small and len(w) > 1 and w not in ("공항", "대학", "시장", "가정", "고등")]  # 「주안」 「사당」은 거래 표에 「주안동」 「사당동」으로 있다
    hits = [(sum((v.get("모두 작은") or [0, 0, 0, 0])[i] for i in (0, 3)), s, g, n) for s, x in sheet["시도"].items() if not side or s == side for g, ds in x["동"].items() if not gu or g == gu or g.startswith(gu.removesuffix("시") + " ") for n, v in ds.items() if n in words or re.sub(r"(?<=동)\d가$", "", n) in words]
    if hits:
        _, side, gu, dong = max(hits)
        return side, gu, dong
    return side, gu or big, ""  # 그 동의 거래가 없으면 구 전체로(「판교」는 성남 분당구)


def merged(x, gu):
    """「수원시」처럼 구가 여럿인 도시의 구들."""
    return [g for g in x["구"] if g.startswith(gu.removesuffix("시") + " ")] if gu and gu not in x["구"] else []


def tell(kind, s, lease):
    """한 종류의 한 문장 조각. 값이 없으면 빈 글."""
    if lease:
        return f"{kind} 전세 보증금은 {won(s[4])}" if s[4] else ""
    return f"{kind} 월세는 {s[1]:,}만 원(보증금 {won(s[2])})" if s[1] else ""


PAIR = r"(?<=[가-힣])(?:이랑|랑|하고|와|과|보다)\s+|\s*(?:,|vs|VS|·)\s*|\s+(?:아니면|또는)\s+"


def several(q, sheet, town, nation):
    """「부평이랑 주안」처럼 나란히 말한 곳들 [(시도, 구, 동)]과 덧붙일 말. 뒤에 말한 곳은 앞의 시도에서 먼저 찾는다."""
    out, note = [], ""
    for part in re.split(PAIR, q):
        if not part.strip():
            continue
        part, nick = nicknamed(part, nation)
        at = where(part, sheet, town)
        if out and (at is None or at[0] != out[0][0] and not re.search("|".join(sheet["시도"]), part)):
            near = where(f"{out[0][0]} {part}", sheet, town)
            at = near if near and (near[1] or near[2]) else at
        if at and at[0] in sheet["시도"] and at not in out:
            out.append(at)
            note += nick
    return out, note


def value(sheet, at, key):
    """한 곳의 값 묶음."""
    x, (_, gu, dong) = sheet["시도"][at[0]], at
    return (x["동"].get(gu, {}).get(dong, {}) if dong else x["구"].get(gu, {}) if gu else x["모두"]).get(key)


def versus(sheet, places, kinds, one, size, what, pay, n, note, dear):
    """여러 곳을 나란히. 값이 없는 곳은 그렇다고 말한다."""
    split = [p for p in places if merged(sheet["시도"][p[0]], p[1])]
    places = [q for p in places for q in ([(p[0], g, "") for g in merged(sheet["시도"][p[0]], p[1])] if p in split else [p])]
    same = len({p[0] for p in places}) == 1 and all(p[1] for p in places)  # 같은 시도 안이면 시도는 적지 않는다
    names = {p: " ".join(w for w in (p[1:] if same else p) if w) for p in places}
    rows = lambda key: sorted(((p, s) for p in places if (s := value(sheet, p, key)) and s[n]), key=lambda x: x[1][n], reverse=dear)  # noqa: E731
    v = rows(f"{one} {size}")
    lost = [names[p] for p in places if p not in dict(v)]
    text = f"{', '.join(p[1] for p in split)}는 구마다의 값으로 비교했습니다. " if split else ""
    text += f"{', '.join(lost)}에는 최근 1년 동안 새로 맺은 {what} 계약이 모자라 값을 내지 못합니다. " if lost else ""
    if len(v) < 2:
        return _no(text) | {"예시": ASKS}
    low = [names[p] for p, s in v if s[n] == v[0][1][n]]
    rest = [f"{names[p]}({won(s[n])})" for p, s in v[len(low):]]
    who = f"{', '.join(low)}{'이' if (ord(low[-1][-1]) - 0xAC00) % 28 else '가'}"
    word = "비쌉니다" if dear else "쌉니다"
    if not rest:
        head = f"{', '.join(low)}의 {what} {eun(pay)} {won(v[0][1][n])}으로 같습니다. "
    elif len(v) == 2:
        head = f"{what} {eun(pay)} {who} 더 {word}. {low[0]} {won(v[0][1][n])}, {names[v[1][0]]} {won(v[1][1][n])}으로 {won(abs(v[1][1][n] - v[0][1][n]))} 차이입니다. "
    else:
        head = f"{what} {eun(pay)} {who} {won(v[0][1][n])}으로 가장 {word}. 그다음은 {', '.join(rest)}입니다. "
    if len(kinds) > 1:  # 둘을 합친 값은 어느 쪽이 많은 동네인지에 따라 달라지므로 따로도 적는다
        each = [f"{k}만 보면 {', '.join(f'{names[p]} {won(s[n])}' for p, s in r)}" for k in kinds if len(r := rows(f"{k} {size}")) > 1]
        head += f"{'이고, '.join(each)}입니다. " if len(each) == len(kinds) else ""
    if n == 1 and len({s[2] for _, s in v}) > 1:
        low, high = min(s[2] for _, s in v), max(s[2] for _, s in v)
        head += f"보증금은 {', '.join(f'{names[p]} {won(s[2])}' for p, s in v) + '으로 서로' if len(v) < 4 else f'{won(low)}에서 {won(high)}까지 곳마다'} 달라, 월세와 함께 보셔야 합니다. "
    lines = _table(["곳", "종류", "월세", "보증금", "월세 계약", "전세 보증금", "전세 계약"], [(names[p], k, won(s[1]) if s[1] else "-", won(s[2]) if s[2] else "-", f"{s[0]:,}건", won(s[4]) if s[4] else "-", f"{s[3]:,}건") for p in places for k in kinds if (s := value(sheet, p, f"{k} {size}"))])
    return {"됨": True, "답": (head + text + note).strip(), "읽은 뜻": f"{', '.join(names.values())} {what} {pay} 비교", "메모": [f"출처: {CREDIT}"], "줄": lines, "그래프": [_bar(f"{what} {pay} 중간값", "만 원", [(names[p].split()[-1], s[n]) for p, s in v])], "예시": ASKS[1:2]}


def by_side(side, whole, n, got, pay):
    """「비싼 편이야?」의 첫 문장. 그 시도 전체의 중간값과 견준다. 견줄 값이 없으면 빈 글."""
    got = [(g.split()[-1] if len(got) > 1 else g, s[n]) for g, s in got if s and s[n]]
    if not whole or not whole[n] or not got:
        return ""
    base = f"{side} 전체({won(whole[n])})"
    if len(got) == 1:
        gap = got[0][1] - whole[n]
        return f"{got[0][0]}의 {eun(pay)} {base}{'와 같습니다' if not gap else f'보다 {won(abs(gap))} ' + ('비쌉니다' if gap > 0 else '쌉니다')}. "
    up, down, same = ([g for g, v in got if f(v)] for f in (lambda v: v > whole[n], lambda v: v < whole[n], lambda v: v == whole[n]))
    say = [f"{', '.join(ks)}{'은' if (ord(ks[-1][-1]) - 0xAC00) % 28 else '는'} {w}" for ks, w in ((up, "비싸고"), (same, "같고"), (down, "싸고")) if ks]
    end = {"비싸고": "비쌉니다", "같고": "같습니다", "싸고": "쌉니다"}
    last = say[-1].rsplit(" ", 1)
    return f"{pay}를 {base}와 비교하면 ".replace("보증금를", "보증금을") + ", ".join([*say[:-1], f"{last[0]} {end[last[1]]}"]) + ". "


def country(sheet, kinds, one, size, what, pay, n, note):
    """「원룸 월세 얼마야?」 「원룸 월세 평균」. 동네를 말하지 않았으면 가장 싼 곳이 아니라 시도마다의 중간값부터 말한다."""
    v = sorted(((s, x["모두"][f"{one} {size}"]) for s, x in sheet["시도"].items() if (x["모두"].get(f"{one} {size}") or [None] * 5)[n]), key=lambda r: -r[1][n])
    gus = sorted(x[f"{one} {size}"][n] for s in sheet["시도"].values() for x in s["구"].values() if (x.get(f"{one} {size}") or [None] * 5)[n])
    if len(v) < 2 or not gus:
        return None
    show = lambda r: f"{r[0]} {won(r[1][n])}"  # noqa: E731
    big = [r for k in ("서울", "인천", "부산") for r in v if r[0] == k and r not in (v[0], v[-1])]
    ga = lambda w: w + ("이" if (ord(w[-1]) - 0xAC00) % 28 else "가")  # noqa: E731
    text = (f"시군구 {len(gus)}곳을 {what} {pay}의 중간값으로 줄 세우면 한가운데가 {won(gus[len(gus) // 2])}입니다. 시도로 보면 {ga(v[0][0])} {won(v[0][1][n])}으로 가장 비싸고, {ga(v[-1][0])} {won(v[-1][1][n])}으로 가장 쌉니다. "
            + (f"{', '.join(map(show, big))}입니다. " if big else "") + "동네나 구의 이름을 넣어 물어보시면 그곳의 값을 답합니다. ")
    lines = _table(["시도", pay, "계약"], [(s, won(x[n]), f"{x[3 if n == 4 else 0]:,}건") for s, x in v])
    return {"됨": True, "답": (text + note).strip(), "읽은 뜻": f"시도마다의 {what} {pay}", "메모": [f"출처: {CREDIT}"], "줄": lines, "그래프": [_bar(f"{what} {pay} 중간값", "만 원", [(s, x[n]) for s, x in v])], "예시": ASKS}


def reply(q, data, today, wide=False):
    if data.live is None or not re.search(rf"{KIND}|월세", q) or not re.search(r"월세|전세|자취|원룸|투룸|얼마|시세|가격|값|비싸|싸|싼", q):
        return None
    if re.search(r"아파트|매매|사려|살까|샀|투자|수익률|가게|상가|카페|편의점|병원|음식점|식당|인구|젊은|청년|노인|\d0대|일자리|직장|미세|전기|수요|사기|대출|이자|지원|계약서|복비|중개|많고|적고|좋고|매출|임대료|권리금", q):
        return None
    if not re.search(KIND, q) and re.search(r"\d+\s*평|집값|전세", q):
        return None
    sheet = data.live.get(SHEET)
    if not sheet or not sheet.get("시도"):
        return None
    q, moved = renamed(q, (data.money or {}).get("nation") or {})  # 「인천 서구 원룸」
    said = q
    q, nick = nicknamed(q, (data.money or {}).get("nation") or {})  # 「신촌 원룸」
    nick = moved + nick
    at = where(q, sheet, data.town)
    if at is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    side, gu, dong = at
    if not side and re.search(r"(?<![가-힣])(?!최대|세대|군대|시대|침대)[가-힣]{2,}대(?:학교)?(?=\s|$|[?.!,])|대(?:학교?)?\s*(?:근처|주변|앞|부근|쪽)|회사|(?:우리|내|제|저희)\s*(?:동네|집)|여기|이\s*(?:동네|근처)|근처|주변", q):
        return _no("그 자리가 어느 동네인지는 알 수 없습니다. 동네나 구의 이름을 넣어 물어보세요.") | {"예시": ASKS}
    if side and side not in sheet["시도"]:
        return None
    lease = bool(re.search(r"전세", q)) and not re.search(r"월세", q)
    big = bool(re.search(r"투룸|쓰리룸|방\s*[2-4]\s*개|방\s*[두세]\s*개|가족|넓은|큰\s*(?:집|평)", q))
    size = "큰" if big else "작은"
    kinds = ["오피스텔"] if "오피스텔" in q and not re.search(r"빌라|다세대|연립", q) else ["빌라"] if re.search(r"빌라|다세대|연립", q) and "오피스텔" not in q else ["오피스텔", "빌라"]
    one = kinds[0] if len(kinds) == 1 else "모두"
    what = "오피스텔과 빌라" if one == "모두" else one
    pay = "전세 보증금" if lease else "월세"
    area = "전용 40㎡가 넘고 85㎡ 이하인" if big else "전용 40㎡ 이하인"
    note = (f"{area} {what}의 최근 1년 계약을 모아 가운데 있는 값(중간값)을 냈습니다. " + ("" if lease else "보증금이 5,000만 원 이하인 계약만 썼습니다. ") + "계약을 갱신한 것과, 월세가 아주 싼 공공임대로 보이는 건물은 뺐습니다. "
            + ("다가구주택이나 단독주택의 원룸은 자료에 없습니다. " if re.search(r"원룸|자취|투룸", q) or not re.search(KIND, q) else ""))
    if not side and re.search(PAIR, said) and not re.search(RANK.replace("|어디", ""), said):
        return _no("어느 동네를 비교할지 알아듣지 못했습니다. 동네나 구의 이름을 넣어 물어보세요.") | {"예시": ASKS}
    front = f"{pay.split()[0]}가 올랐는지 내렸는지는 계산해 두지 않아 지금 값으로 답합니다. " if re.search(r"올랐|오른|올라|내렸|내린|떨어|비싸졌|싸졌|변화|추이", q) else ""
    gone = [" ".join(m[0].split()) for m in re.finditer(GONE, said)]
    gone += [m[1] for m in re.finditer(r"([가-힣]{2,}?)(?:이|가|도)?\s*(?:많|적)(?:고|은|으면서|으며)", said) if not re.search(rf"{GONE}|월세|전세|보증금|계약", m[1])]  # 「치킨집 많은」
    front = lead(gone) + front
    plain_front, front = front, nick + front
    if side and gu and not dong and not re.search(RANK, q) and (w := re.search(r"(?<![가-힣])([가-힣]{2,}\d*동)(?=(?:에서|에|은|는|의|쪽)?(?:\s|[?.!]|$))", q)) and w[1] in (data.town.at if data.town else ()):  # 「율암동 월세」에 말없이 구의 값을 내던 것
        front += f"{w[1]}은 새 계약이 모자라 따로 값을 내지 못해, {gu} 전체로 답합니다. "
    n = 4 if lease else 1
    if re.search(PAIR, said):
        many, nicks = several(said, sheet, data.town, (data.money or {}).get("nation") or {})
        if len(many) > 1:
            a = versus(sheet, many[:5], kinds, one, size, what, pay, n, note, bool(re.search(r"비싼|비싸|높", q)))
            return a | {"답": moved + nicks + plain_front + a["답"]}
        if many:  # 「판교랑 분당」은 둘 다 분당구다
            side, gu, dong = many[0]
    metro = [k for k in ("서울", "인천", "경기") if k in sheet["시도"]] if "수도권" in said and not gu and not dong else []  # 동네 표는 「수도권」을 서울로 읽는다
    side = "" if metro else side
    if len(metro) > 1 and not re.search(RANK, q) and not re.search(r"\d\s*만", q):
        a = versus(sheet, [(k, "", "") for k in metro], kinds, one, size, what, pay, n, note, bool(re.search(r"비싼|비싸|높", q)))
        return a | {"답": plain_front + a["답"]}
    top = re.search(r"(\d{2,3})\s*만|월세\s*(\d{2,3})(?=\s*(?:이하|아래|미만|밑|까지|안|이상|넘|초과))", q) if not lease else None
    side_ = edge(q[top.end():]) if top else "이하"
    band = bool(top and re.match(r"\s*원?\s*대(?=[\s인이의는은에로]|$)", q[top.end():]))  # 「40만 원대」
    top = int(top[1] or top[2]) if top else None
    if lease and (m := re.search(r"(?:(\d+)\s*억)?\s*(?:(\d)\s*천\s*만?|(\d{3,4})\s*만)?(?:\s*원)?\s*(?:이하|아래|미만|안쪽|밑|까지|으로|짜리|정도|대(?=\s)|안\s*넘)", q)) and any(m.groups()):  # 「빌라 전세 1억 이하 동네」
        top = int(m[1] or 0) * 10_000 + int(m[2] or 0) * 1000 + int(m[3] or 0)
    which = "오피스텔" in q and re.search(r"빌라|다세대|연립", q) and side and not re.search(r"동네|곳|지역|데|제일|가장|젤", q)  # 「오피스텔이랑 빌라 어디가 싸」는 곳이 아니라 종류를 고르는 말이다
    if not side and not top and not re.search(RANK, q) and (a := country(sheet, kinds, one, size, what, pay, n, note)):
        return a | {"답": front + a["답"]}
    if (re.search(RANK, q) or top or not side) and not which:
        dear = bool(re.search(r"비싼|비싸|높", q))
        by_gu = not gu and re.search(r"(?:어느|어떤|무슨|[싼쌀한는인])\s*(구|시|군)(?=[은는이가\s?]|$)|시군구|구별", q) or not side and not metro
        if by_gu:
            rows = [(f"{s} {g}" if not side else g, v[f"{one} {size}"]) for s, x in sheet["시도"].items() if (s in metro if metro else not side or s == side) for g, v in x["구"].items() if f"{one} {size}" in v]
        elif metro:
            rows = [(f"{s} {g} {d}", v[f"{one} {size}"]) for s in metro for g, ds in sheet["시도"][s]["동"].items() for d, v in ds.items() if f"{one} {size}" in v]
        else:
            x = sheet["시도"][side]
            inside = merged(x, gu) or [gu]
            rows = [(f"{g} {d}" if len(inside) > 1 or not gu else d, v[f"{one} {size}"]) for g, ds in x["동"].items() if not gu or g in inside for d, v in ds.items() if f"{one} {size}" in v]
        rows = sorted(((k, s) for k, s in rows if s[n]), key=lambda r: r[1][n], reverse=dear)
        only = by_gu is not True and by_gu and by_gu[1]  # 「가장 싼 시」에 군을, 「가장 싼 군」에 시를 말하지 않는다. 구가 있는 시는 구마다의 값이라 함께 둔다
        fit = [r for r in rows if (r[0][-1] == only if only != "시" else r[0][-1] != "군")] if only else []
        rows = fit if len(fit) > 1 else rows
        name = ("수도권" if metro else f"{side} {gu}".strip()) or f"전국 시도 {len(sheet['시도'])}곳"
        if len(rows) < 2:
            return _no(f"{name}에는 {what}의 새 계약이 모자라 비교하지 못합니다.") | {"예시": ASKS}
        show = lambda r: f"{r[0]}({won(r[1][n])})"  # noqa: E731
        unit = ("시나 구" if any(r[0][-1] == "구" for r in rows) else "시") if rows is fit and only == "시" else only if rows is fit else "시군구" if by_gu else "동"
        if top:
            hit = [r for r in rows if (r[1][n] <= top if side_ == "이하" else r[1][n] < top if side_ == "미만" else r[1][n] > top if side_ == "초과" else r[1][n] >= top)] if not band else [r for r in rows if top <= r[1][n] <= top + (99 if top % 100 == 0 else 9)]
            text = f"{name}에서 {what} {pay}의 중간값이 {won(top)}{'대인' if band else '을 넘는' if side_ == '초과' else f' {side_}인'} {eun(unit)} {len(rows)}곳 가운데 {len(hit)}곳입니다. " + (f"{('비싼' if dear else '싼') + ' 곳부터 ' if len(hit) > 1 else ''}{', '.join(map(show, hit[:5]))}입니다. " if hit else f"가장 {'비싼' if side_ in ('이상', '초과') else '싼'} 곳은 {show((max if side_ in ('이상', '초과') else min)(rows, key=lambda r: r[1][n]))}입니다. ")
            rows = hit or rows
        else:
            text = f"{name}에서 {what} {eun(pay)[:-1]}{'이' if eun(pay)[-1] == '은' else '가'} 가장 {'비싼' if dear else '싼'} {eun(unit)} {show(rows[0])}입니다. 그다음은 {', '.join(map(show, rows[1:4]))}입니다. 계약이 10건 이상인 {len(rows)}곳을 비교했습니다. "
        lines = _table([unit, pay, "계약"] if lease else [unit, "월세", "보증금", "계약"], [(k, won(s[4]), f"{s[3]:,}건") if lease else (k, won(s[1]), won(s[2]), f"{s[0]:,}건") for k, s in rows[:40]])
        return {"됨": True, "답": (front + text + note).strip(), "읽은 뜻": f"{name} {what} {pay} 순위", "메모": [f"출처: {CREDIT}"], "줄": lines, "그래프": [_bar(f"{what} {pay} 중간값", "만 원", [(k.split()[-1], s[n]) for k, s in rows[:12]])], "예시": ASKS[:1]}
    x = sheet["시도"][side]
    town = merged(x, gu)
    if town:  # 구마다 나뉜 도시는 구마다의 값으로
        got = [(g, x["구"][g].get(f"{one} {size}")) for g in town]
        got = [(g, s) for g, s in got if s and s[n]]
        if not got:
            return _no(f"{gu}에는 {what}의 새 계약이 모자라 중간값을 내지 못합니다.") | {"예시": ASKS}
        got.sort(key=lambda r: r[1][n])
        text = by_side(side, x["모두"].get(f"{one} {size}"), n, got, pay) if re.search(DEARER, q) else ""
        text += f"{side} {gu}의 {what} {pay} 중간값은 {', '.join(f'{g.split()[-1]} {won(s[n])}' for g, s in got)}입니다. "
        return {"됨": True, "답": (front + text + note).strip(), "읽은 뜻": f"{gu} {what} {pay}", "메모": [f"출처: {CREDIT}"], "줄": _table(["구", pay, "계약"], [(g, won(s[n]), f"{s[3 if lease else 0]:,}건") for g, s in got]), "그래프": [], "예시": ASKS[1:]}
    v = x["동"].get(gu, {}).get(dong, {}) if dong else x["구"].get(gu, {}) if gu else x["모두"]
    name = " ".join(w for w in (side, gu, dong) if w)
    if not v and gu:
        return None
    parts = [t for k in kinds if (t := tell(k, v.get(f"{k} {size}") or [0, None, None, 0, None], lease))]
    if not parts and dong and not wide:  # 「운정 빌라」처럼 동에 계약이 모자라면 구나 시로 답한다
        r = reply(f"{side} {gu} {' '.join(kinds)} {pay.split()[0]}" + (" 투룸" if big else ""), data, today, True)
        if r and r["됨"]:
            return r | {"답": f"{dong}에는 최근 1년 동안 새로 맺은 {what} {'전세' if lease else '월세'} 계약이 모자라 {gu} 전체로 답합니다. {r['답']}"}
    if not parts:
        return _no(f"{name}에는 최근 1년 동안 새로 맺은 {what} {'전세' if lease else '월세'} 계약이 모자라 중간값을 내지 못합니다. 구나 시로 물어보세요.") | {"예시": ASKS}
    text = by_side(side, x["모두"].get(f"{one} {size}"), n, [(name, v.get(f"{one} {size}"))], pay) if gu and re.search(DEARER, q) else ""
    text += f"{name}에서 {', '.join(parts)}입니다. "
    if re.search(r"월세", q) and re.search(r"전세", q) and (both := [t for k in kinds if (t := tell(k, v.get(f"{k} {size}") or [0, None, None, 0, None], True))]):
        text += f"{', '.join(both)}입니다. "
    other = "작은" if big else "큰"
    more = [t for k in kinds if (t := tell(k, v.get(f"{k} {other}") or [0, None, None, 0, None], lease))]
    if more:
        text += f"{'전용 40㎡ 이하로 작은' if big else '전용 40㎡가 넘는 더 큰'} 집을 보면 {', '.join(more)}입니다. "
    lines = _table(["종류", "크기", "월세", "보증금", "월세 계약", "전세 보증금", "전세 계약"], [(k, "40㎡ 이하" if z == "작은" else "40~85㎡", won(s[1]) if s[1] else "-", won(s[2]) if s[2] else "-", f"{s[0]:,}건", won(s[4]) if s[4] else "-", f"{s[3]:,}건") for k in kinds for z in ("작은", "큰") if (s := v.get(f"{k} {z}"))])
    return {"됨": True, "답": (front + text + note).strip(), "읽은 뜻": f"{name} {what} {pay}", "메모": [f"출처: {CREDIT}"], "줄": lines, "그래프": [], "예시": ASKS[1:2] + ([f"{name} 아파트 월세 얼마야?"] if not dong else [])}
