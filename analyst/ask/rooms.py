"""오피스텔과 빌라(연립 · 다세대)의 월세와 전세를 묻는 질문에 답한다.

숫자는 part5_money/small.py가 낸 ask/rent.json에서만 가져온다. 아파트는 money.py가 답한다.
맞는 질문이 아니거나 아직 받지 못한 시도면 None을 돌려주어 나머지 규칙이 답하게 한다.
다가구나 단독주택의 원룸은 자료에 없어 그렇게 밝힌다.
"""

import re

from .money import _bar, _no, _table, nicknamed
from .town import eun

SHEET = "ask/rent.json"
CREDIT = "국토교통부 오피스텔 · 연립다세대 전월세 실거래가"
ASKS = ["부평구 오피스텔 월세 얼마야?", "인천에서 원룸 월세가 가장 싼 동네는?", "마포구 빌라 전세 얼마야?"]
KIND = r"오피스텔|빌라|다세대|연립|원룸|투룸|쓰리룸|자취"
RANK = r"제일|가장|젤|순위|싼\s*(?:곳|동네|동|구|데|지역)|비싼\s*(?:곳|동네|동|구|데|지역)|저렴한\s*(?:곳|동네|동|구|데|지역)|어디|추천|싼데"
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
        if c[0] == "동":
            gu = "" if len(cands) > 1 else gu
    words = [w if w in NICK else re.sub(r"(?<=[가-힣]{2})(?:에서|에는|에|은|는|이|가|의|도|쪽|근처|주변)+$", "", w) for w in re.findall(r"[가-힣\d]+", q)]
    words = [NICK.get(w, re.sub(r"(?<=[가-힣]{2})역$", "동", w)) for w in words]
    hits = [(sum((v.get("모두 작은") or [0, 0, 0, 0])[i] for i in (0, 3)), s, g, n) for s, x in sheet["시도"].items() if not side or s == side for g, ds in x["동"].items() if not gu or g == gu or g.startswith(gu.removesuffix("시") + " ") for n, v in ds.items() if n in words]
    if hits:
        _, side, gu, dong = max(hits)
        return side, gu, dong
    return side, gu, ""


def merged(x, gu):
    """「수원시」처럼 구가 여럿인 도시의 구들."""
    return [g for g in x["구"] if g.startswith(gu.removesuffix("시") + " ")] if gu and gu not in x["구"] else []


def tell(kind, s, lease):
    """한 종류의 한 문장 조각. 값이 없으면 빈 글."""
    if lease:
        return f"{kind} 전세 보증금은 {won(s[4])}" if s[4] else ""
    return f"{kind} 월세는 {s[1]:,}만 원(보증금 {won(s[2])})" if s[1] else ""


def reply(q, data, today):
    if data.live is None or not re.search(rf"{KIND}|월세", q) or not re.search(r"월세|전세|자취|원룸|투룸|얼마|시세|가격|값|비싸|싸|싼", q):
        return None
    if re.search(r"아파트|매매|사려|살까|샀|투자|수익률|가게|상가|카페|편의점|병원|음식점|식당|인구|젊은|청년|노인|\d0대|일자리|직장|학교|범죄|안전|미세|전기|수요|사기|대출|이자|지원|계약서|복비|중개|많고|적고|좋고|매출|임대료|권리금", q):
        return None
    if not re.search(KIND, q) and re.search(r"\d+\s*평|집값|전세", q):
        return None
    sheet = data.live.get(SHEET)
    if not sheet or not sheet.get("시도"):
        return None
    q, nick = nicknamed(q, (data.money or {}).get("nation") or {})  # 「신촌 원룸」
    at = where(q, sheet, data.town)
    if at is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    side, gu, dong = at
    if not side and re.search(r"대(?:학교?)?\s*(?:근처|주변|앞|부근|쪽)|회사|(?:우리|내|제|저희)\s*(?:동네|집)|여기|이\s*(?:동네|근처)|근처|주변", q):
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
    front = f"{pay.split()[0]}가 올랐는지 내렸는지는 계산해 두지 않아 지금 값으로 답합니다. " if re.search(r"올랐|오른|올라|내렸|내린|떨어|비싸졌|싸졌|변화|추이", q) else ""
    front = nick + front
    n = 4 if lease else 1
    top = re.search(r"(\d{2,3})\s*만", q) if not lease else None
    if re.search(RANK, q) or top or not side:
        dear = bool(re.search(r"비싼|비싸|높", q))
        by_gu = not side or not gu and re.search(r"(?:어느|어떤|무슨|[싼쌀한])\s*(?:구|시|군)(?=[은는이가\s?]|$)|시군구|구별", q)
        if by_gu:
            rows = [(f"{s} {g}" if not side else g, v[f"{one} {size}"]) for s, x in sheet["시도"].items() if not side or s == side for g, v in x["구"].items() if f"{one} {size}" in v]
        else:
            x = sheet["시도"][side]
            inside = merged(x, gu) or [gu]
            rows = [(f"{g} {d}" if len(inside) > 1 or not gu else d, v[f"{one} {size}"]) for g, ds in x["동"].items() if not gu or g in inside for d, v in ds.items() if f"{one} {size}" in v]
        rows = sorted(((k, s) for k, s in rows if s[n]), key=lambda r: r[1][n], reverse=dear)
        name = f"{side} {gu}".strip() or f"전국 시도 {len(sheet['시도'])}곳"
        if len(rows) < 2:
            return _no(f"{name}에는 {what}의 새 계약이 모자라 비교하지 못합니다.") | {"예시": ASKS}
        show = lambda r: f"{r[0]}({won(r[1][n])})"  # noqa: E731
        unit = "시군구" if by_gu else "동"
        if top:
            hit = [r for r in rows if r[1][1] <= int(top[1])]
            text = f"{name}에서 {what} 월세의 중간값이 {int(top[1])}만 원 이하인 {eun(unit)} {len(rows)}곳 가운데 {len(hit)}곳입니다. " + (f"{'비싼' if dear else '싼'} 곳부터 {', '.join(map(show, hit[:5]))}입니다. " if hit else f"가장 싼 곳은 {show(min(rows, key=lambda r: r[1][1]))}입니다. ")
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
        text = f"{side} {gu}의 {what} {pay} 중간값은 {', '.join(f'{g.split()[-1]} {won(s[n])}' for g, s in got)}입니다. "
        return {"됨": True, "답": (front + text + note).strip(), "읽은 뜻": f"{gu} {what} {pay}", "메모": [f"출처: {CREDIT}"], "줄": _table(["구", pay, "계약"], [(g, won(s[n]), f"{s[3 if lease else 0]:,}건") for g, s in got]), "그래프": [], "예시": ASKS[1:]}
    v = x["동"].get(gu, {}).get(dong, {}) if dong else x["구"].get(gu, {}) if gu else x["모두"]
    name = " ".join(w for w in (side, gu, dong) if w)
    if not v and gu:
        return None
    parts = [t for k in kinds if (t := tell(k, v.get(f"{k} {size}") or [0, None, None, 0, None], lease))]
    if not parts:
        return _no(f"{name}에는 최근 1년 동안 새로 맺은 {what} {'전세' if lease else '월세'} 계약이 모자라 중간값을 내지 못합니다. 구나 시로 물어보세요.") | {"예시": ASKS}
    text = f"{name}에서 {', '.join(parts)}입니다. "
    other = "작은" if big else "큰"
    more = [t for k in kinds if (t := tell(k, v.get(f"{k} {other}") or [0, None, None, 0, None], lease))]
    if more:
        text += f"{'전용 40㎡ 이하로 작은' if big else '전용 40㎡가 넘는 더 큰'} 집을 보면 {', '.join(more)}입니다. "
    lines = _table(["종류", "크기", "월세", "보증금", "월세 계약", "전세 보증금", "전세 계약"], [(k, "40㎡ 이하" if z == "작은" else "40~85㎡", won(s[1]) if s[1] else "-", won(s[2]) if s[2] else "-", f"{s[0]:,}건", won(s[4]) if s[4] else "-", f"{s[3]:,}건") for k in kinds for z in ("작은", "큰") if (s := v.get(f"{k} {z}"))])
    return {"됨": True, "답": (front + text + note).strip(), "읽은 뜻": f"{name} {what} {pay}", "메모": [f"출처: {CREDIT}"], "줄": lines, "그래프": [], "예시": ASKS[1:2] + ([f"{name} 아파트 월세 얼마야?"] if not dong else [])}
