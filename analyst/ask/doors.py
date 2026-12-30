"""「지금 문 연 약국」 「일요일에 하는 소아과」 「1월 1일에 여는 병원」 「달빛어린이병원 어디 있어?」에 답한다.

값은 facts/doors.py가 이레에 한 번 받는 국립중앙의료원의 여는 시간(ask/doors/시군구.json)이고, 물은 곳의 것만 받는다(live.Missing).
병원은 밤이나 토요일 오후, 일요일, 공휴일에도 하는 곳만 들어 있다. 시간은 기관이 적어 낸 것이라, 답마다 전화번호를 함께 내고 확인을 부탁한다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import date, timedelta

from . import days as calendar
from .facts import SHEET as SPOTS, SIDO, asked, dongs, keys, km, place as label
from .live import Missing, eun
from .money import _no, _table

CREDIT = "국립중앙의료원 전국 약국 · 병의원 찾기 서비스"
WAIT = "여는 시간 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["부평구에 지금 문 연 약국 있어?", "송도에 일요일에 하는 소아과 있어?", "인천에 달빛어린이병원 어디 있어?"]
KINDS = [  # (질문의 말, 부르는 이름, 고르는 법: 갈래나 과목)
    (r"달빛\s*(?:어린이)?\s*병원|달빛\s*어린이", "달빛어린이병원", "달빛"), (r"약국", "약국", "약국"), (r"소아\s*(?:청소년)?\s*(?:과|병원|의원)|어린이\s*병원|아기\s*병원", "소아과", "소아청소년과"),
    (r"이비인후과", "이비인후과", "이비인후과"), (r"정형\s*외과", "정형외과", "정형외과"), (r"피부과", "피부과", "피부과"), (r"산부인과", "산부인과", "산부인과"), (r"(?<![가-힣])안과", "안과", "안과"), (r"가정\s*의학과", "가정의학과", "가정의학과"), (r"내과", "내과", "내과"),
    (r"치과", "치과", "치과"), (r"한의원|한방", "한의원", "한"), (r"병원|의원|진료소", "병원", "")]
OPEN = r"문\s*(?:을\s*)?(?:연|여[는나니]|열|안\s*닫)|여는|열려|열었|열린|열어|영업|운영|진료\s*(?:하|중|시간|봐|보|되|돼|가능)|하는(?=\s*(?:약국|병원|의원|\S+과|한의원|곳|데))|(?<=[에도])\s*(?:하[나냐니는]|해\s*?[?요]?$)|몇\s*시\S*\s*(?:까지|부터|에)|당번|휴일\s*지킴이"
WHEN = r"지금|현재|오늘|내일|모레|야간|심야|새벽|밤|저녁|늦게|24\s*시|이십사\s*시|일요일|토요일|주말|공휴일|휴일|명절|설날|추석|크리스마스|성탄절|신정|새해|\d+\s*월\s*\d+\s*일|[월화수목금]요일|평일|\d+\s*시"
NOT = r"창업|개업|차리|폐업|많은|적은|몇\s*(?:곳|개|군데)(?!\s*(?:문|열))|제일\s*많|가장\s*많|수(?=[가는]\s)|응급실|먼|거리|집값|붐[비벼빈]|혼잡|대기|취업|월급|주가"
DAYS = ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일", "공휴일"]
FAR = 3.0  # 동을 물으면 이 거리(km) 안을 먼저 본다


def say(hm):
    """2130 → 「오후 9시 30분」, 2500 → 「새벽 1시」."""
    h, m = divmod(hm, 100)
    if (h, m) == (24, 0):
        return "자정"
    h %= 24
    part = "새벽" if h < 6 else "오전" if h < 12 else "낮" if h == 12 else "오후"
    return f"{part} {h if h <= 12 else h - 12}시" + (f" {m}분" if m else "")


def hours(span):
    if not span:
        return "쉼"
    a, b = map(int, span.split("-"))
    return "24시간" if b - a >= 2359 else f"{a // 100}:{a % 100:02d}~{b // 100 if b <= 2400 else f'다음 날 {b // 100 - 24}'}:{b % 100:02d}"


def day_no(d):
    """0(월요일)부터 6(일요일), 공휴일이면 7."""
    return 7 if calendar.name(d) else d.weekday()


def moment(q, now):
    """(요일 번호, 시각이나 None, 부르는 말, 바로 앞날의 요일 번호). 시각이 None이면 그날 여는지만 본다."""
    d, word = now.date(), ""
    if m := re.search(r"(?:(\d{1,2})\s*월\s*(\d{1,2})\s*일)|(크리스마스|성탄절)|(신정|새해\s*(?:첫\s*날|연휴)?)", q):
        mo, dd = (int(m[1]), int(m[2])) if m[1] else (12, 25) if m[3] else (1, 1)
        try:
            d = date(d.year, mo, dd)
        except ValueError:
            return None
        d = d if d >= now.date() else date(d.year + 1, mo, dd)
        word = f"{mo}월 {dd}일"
    elif m := re.search(r"설날|설\s*연휴|추석|명절", q):
        k = "추석" if "추석" in m[0] else "설날" if "설" in m[0] else ""
        d = next((x for n in range(400) if (h := calendar.name(x := d + timedelta(days=n))) in ((k,) if k else ("설날", "추석"))), d)
        word = f"{calendar.name(d)}({d.month}월 {d.day}일)"
    elif m := re.search(r"모레|내일", q):
        d += timedelta(days={"내일": 1, "모레": 2}[m[0]])
        word = m[0]
    elif m := re.search(r"([월화수목금토일])요일", q):
        d += timedelta(days=("월화수목금토일".index(m[1]) - d.weekday()) % 7)
        no = "월화수목금토일".index(m[1])
        return no, clock(q, None), DAYS[no], (no - 1) % 7
    elif re.search(r"공휴일|휴일", q):
        return 7, clock(q, None), "공휴일", 6
    elif "주말" in q:
        return 6, clock(q, None), "일요일", 5
    elif "평일" in q:
        return 0, clock(q, 2100 if re.search("밤|야간|늦", q) else None), "월요일", 6
    no, live = day_no(d), not word and re.search(r"지금|현재|문\s*(?:을\s*)?연|열린|열려|열었|영업\s*중|진료\s*중", q)
    at = clock(q, now.hour * 100 + now.minute if live and not re.search(r"밤|야간|심야|새벽|저녁", q) else None)
    if not word:
        word = "지금" if live and at == now.hour * 100 + now.minute else "오늘"
    if at is not None and at < 600 and word == "오늘" and re.search("새벽", q):  # 오늘 저녁에 묻는 「새벽」은 다가오는 새벽이다
        d, word = (d + timedelta(days=1), "내일") if now.hour >= 6 else (d, "오늘")
        no = day_no(d)
    return no, at, word + ("" if word == "지금" or "(" in word else f"({DAYS[no] if no < 7 else calendar.name(d)})"), day_no(d - timedelta(days=1))


def clock(q, default):
    """질문이 말한 시각. 「밤」은 9시, 「심야」는 11시, 「새벽」은 2시로 본다."""
    if m := re.search(r"(새벽|아침|오전|낮|오후|저녁|밤)?\s*(\d{1,2})\s*시(?!간)\s*(반)?", q):
        h = int(m[2])
        if h == 24 or re.search(r"24\s*시(?:\s*간)?\s*(?:약국|병원|영업|하는|여는|문)", q):
            return 300
        h += 12 if (m[1] in ("오후", "저녁", "밤") or not m[1] and h < 8) and h < 12 else 0
        return h * 100 + (30 if m[3] else 0)
    return next((t for w, t in (("24시간", 300), ("이십사", 300), ("심야", 2300), ("새벽", 200), ("야간", 2100), ("밤", 2100), ("늦게", 2100), ("저녁", 1900), ("아침", 800)) if w in q), default)


def is_open(week, no, at, before):
    """그때 열려 있으면 그 시간(「0900-1800」), 아니면 빈 글."""
    if at is None:
        return week[no]
    for span, t in ((week[no], at), (week[before], at + 2400)):
        if span and int(span[:4]) <= t < int(span.split("-")[1]):
            return span
    return ""


def pick(rows, how):
    """갈래에 맞는 병원만."""
    if how == "달빛":
        return [r for r in rows if r[8] is not None]
    if how == "치과":
        return [r for r in rows if r[6].startswith("치과")]
    if how == "한":
        return [r for r in rows if r[6].startswith("한")]
    rows = [r for r in rows if not r[6].startswith(("치과", "한"))]
    return [r for r in rows if how in r[7].split("·")] if how else rows


def around(center, spots, far=FAR + 1):
    """이 자리에서 far km 안에 동네가 있는 시군구 이름들. 구 경계에 가까우면 옆 구가 더 가까울 수 있다."""
    near = {k for k, v in spots.items() if km(center, v) <= far}
    parts = {tuple(k.split("|")[:2]) for k in near}
    return {n for side, gu in parts if (n := label(f"{SIDO.get(side) or SIDO.get(side[:2], side[:2])} {gu or '세종시'}"))}


def station(q, data):
    """「강남역 근처」의 역 (부르는 이름, 그 역이 있는 동의 자리). 역 이름이 없으면 None."""
    names = re.findall(r"(?<![가-힣])([가-힣A-Za-z\d.·]{1,14}?)역(?=\s|에서|에|근처|앞|주변|인근|[?.!]|$)", q)
    if not names:
        return None
    sheet, spots = data.live.get("ask/around.json"), data.live.get(SPOTS)
    if not sheet or not spots:
        return None
    hit = [r for n in names for r in sheet["역"] if r[0] == n or r[0].split("(")[0] == n]
    hit = [r for r in hit if r[2] in spots["동"]["곳"]]
    return (f"{names[0]}역", spots["동"]["곳"][max(hit, key=lambda r: len(r[1]))[2]]) if hit else None


def reply(q, data, now):
    kind = next((k for k in KINDS if re.search(k[0], q)), None)
    moon = kind and kind[2] == "달빛"
    if not kind or data.town is None or data.live is None or re.search(NOT, q) or not moon and not (re.search(OPEN, q) or re.search(WHEN, q)):
        return None
    _, name, how = kind
    town, where = data.town, asked(data.town, re.sub(r"달빛\S*|\d+\s*월\s*\d+\s*일|[월화수목금토일]요일|공휴일|휴일|새벽|심야", " ", q))
    rail = None if where else station(q, data)
    if where is None and not rail:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    if not where and not rail:
        return _no(f"어느 동네의 {name}인지 알 수 없습니다. 휴대폰의 위치는 쓰지 않으니 구나 동, 역 이름을 넣어 물어보세요.") | {"예시": ASKS}
    if rail:
        place, level, rows, names = rail[0], "동", [], []
    else:
        place, level, rows = min(where, key=lambda w: len(w[2]))
        names = sorted(set(keys(town).loc[sorted(rows)]))
    if level in ("시도", "나라") and not moon and len(names) > 11:
        first = "해운대구" if "부산" in place else names[0]
        return _no(f"{place} 전체는 너무 넓어 고르지 못합니다. 구나 시, 동 이름을 넣어 물어보세요.") | {"예시": [f"{first}에 지금 문 연 약국 있어?", *ASKS[1:]]}
    if level == "나라":
        return _no("어느 도시의 달빛어린이병원인지 적어 주세요.") | {"예시": ASKS[2:]}
    when = moment(q, now)
    if when is None:
        return _no("날짜를 알아듣지 못했습니다. 「1월 1일」처럼 적어 주세요.") | {"예시": ASKS}
    no, at, word, before = when
    center = None
    if level == "동" and not moon and (spots := data.live.get(SPOTS)):
        d = dongs(town, rows, spots["동"]["곳"]) if rows else []
        center = tuple(rail[1]) if rail else (float(d["경도"].astype(float).mean()), float(d["위도"].astype(float).mean())) if len(d) else None
        if center:
            names = sorted(set(names) | around(center, spots["동"]["곳"]))
    need = [p for p in (f"ask/doors/{k}.json" for k in names) if p not in data.live.got]
    if need:
        raise Missing(*need)
    got = [(k, data.live.get(f"ask/doors/{k}.json")) for k in names]
    if not any(d for _, d in got):
        return _no(WAIT)
    side = "약국" if how == "약국" else "병원"
    all_ = [(r, d["시간"][r[5]], d["시간"][r[8]] if side == "병원" and r[8] is not None else None, k) for k, d in got if d for r in (d[side] if side == "약국" else pick(d[side], how))]
    gu = town.t.loc[sorted(rows), "시군구"].iloc[0] or "" if rows else ""
    if level == "시군구" and len(gu.split()) > 1 and town.t.loc[sorted(rows), "시군구"].nunique() == 1:  # 「수원시 팔달구」. 파일은 시까지만 나뉘어 있다
        all_ = [x for x in all_ if x[0][2].startswith(gu.split()[1])]
    if moon and not (re.search(OPEN, q) or re.search(WHEN, q)):
        return moons(place, all_, no)
    hits = []
    for r, week, extra, k in all_:
        span = is_open(week, no, at, before) or (extra and is_open(extra, no, at, before)) or ""
        if span:
            hits.append((r, span, float(km(center, (r[3], r[4]))) if center and r[3] else None, k))
    time = "" if at is None or word == "지금" else f" {say(at)}에"
    head = f"{word}{'' if word == '지금' else ' ' if time else '에'}{time.strip()} ".replace("에에", "에")
    if center:
        hits = sorted((h for h in hits if h[2] is not None), key=lambda h: h[2])
        close = [h for h in hits if h[2] <= FAR]
        near, hits = len(close), close or [h for h in hits if h[2] <= 30][:5]  # 백령도에서 영흥도의 약국을 가깝다고 하지 않는다
    else:
        fit = lambda h: how == "소아청소년과" and not re.search("소아|아이|어린이|아동", h[0][0])  # noqa: E731
        hits.sort(key=lambda h: (fit(h), -int(h[1].split("-")[1]), h[0][0]))
    call = "여는 시간은 " + ("약국" if side == "약국" else "병원") + "이 적어 낸 것이라 실제와 다를 수 있으니, 가시기 전에 전화로 확인해 보세요. "
    help_ = "" if side == "약국" else "급할 때는 119에 전화하시면 갈 수 있는 응급실을 알려 줍니다."
    day = no < 5 and (at is None or 900 <= at < 1730) and side == "병원"
    if not hits:
        more = "편의점에서도 해열제와 소화제 같은 안전상비약을 살 수 있습니다. " if side == "약국" else ""
        return {"됨": True, "답": f"{head}{place}에 문을 여는 것으로 올라 있는 {eun(name)} 없습니다. {more}{help_ or call}".strip(), "읽은 뜻": f"{place}에서 {head.strip()} 여는 {name}", "메모": [f"출처: {CREDIT}"], "줄": [], "그래프": [], "예시": ASKS}
    first = hits[0][0]
    until = lambda s: "24시간" if hours(s) == "24시간" else f"{say(int(s.split('-')[1]))}까지"  # noqa: E731
    verb = "문을 연" if word == "지금" else "문을 여는"
    far = lambda k: "100m도 안 되게" if k < .1 else f"{k:.1f}km"  # noqa: E731
    if center:
        text = f"{head}{place}{'이 있는 동네' if rail else ''} 한가운데에서 {FAR:g}km 안에 {verb} {eun(name)} {near}곳입니다. 가장 가까운 곳은 {first[0]}({first[1]})이고, 곧은 거리로 {far(hits[0][2])} 떨어져 있습니다. {until(hits[0][1])} 합니다. " if near else \
            f"{head}{place}{'이 있는 동네' if rail else ''} 한가운데에서 {FAR:g}km 안에는 {verb} {name}이 없습니다. 가장 가까운 곳은 {first[0]}({first[1]})이고, 곧은 거리로 {far(hits[0][2])} 떨어져 있습니다. ".replace("과이 ", "과가 ")
    else:
        text = f"{head}{place}에서 {verb} {eun(name)} {len(hits)}곳입니다. "
        last = [h for h in hits if h[1].split("-")[1] == hits[0][1].split("-")[1] and not (how == "소아청소년과" and not re.search("소아|아이|어린이|아동", h[0][0]))][:3] or hits[:1]
        kids = how == "소아청소년과" and re.search("소아|아이|어린이|아동", first[0]) and len(hits) > len([h for h in hits if re.search("소아|아이|어린이|아동", h[0][0])])
        text += f"{'소아과로 이름을 건 곳 가운데 ' if kids else ''}가장 늦게까지 하는 곳은 {', '.join(f'{h[0][0]}({h[0][1]})' for h in last)}{'이고' if len(last) == 1 else ' 등이고'}, {until(hits[0][1])} 합니다. ".replace("24시간 합니다", "24시간 엽니다")
    if day:
        text = "평일 낮에는 대부분의 병원이 문을 엽니다. 여기에는 밤이나 휴일에도 하는 곳만 들어 있어 그 가운데에서 답합니다. " + text
    if how == "소아청소년과":
        text += "소아과 진료를 함께 보는 내과나 병원도 들어 있습니다. "
    text += call + help_
    lines = _table([name, "여는 시간", "전화", *(["거리"] if center else []), "주소"], [(h[0][0], hours(h[1]), h[0][1] or "-", *([far(h[2]).replace("도 안 되게", " 안")] if center else []), (f"{h[3].split()[-1]} " if len(names) > 1 else "") + re.sub(r"\s*\(.*", "", h[0][2])) for h in hits[:30]])
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{place}에서 {head.strip()} 여는 {name}", "메모": [f"출처: {CREDIT}", f"{next(d['날'] for _, d in got if d)}에 받은 여는 시간입니다."], "줄": lines, "그래프": [],
            "예시": [f"{place.split()[-1]}에 공휴일에 여는 약국 있어?" if side == "병원" else f"{place.split()[-1]}에 밤에 하는 소아과 있어?", *ASKS[1:]]}


def moons(place, all_, no):
    """달빛어린이병원이 어디에 있는지. 시간은 오늘 것."""
    if not all_:
        return {"됨": True, "답": f"{place}에는 달빛어린이병원으로 올라 있는 곳이 없습니다. 밤이나 휴일에도 하는 소아과는 답할 수 있습니다.", "읽은 뜻": f"{place}의 달빛어린이병원", "메모": [f"출처: {CREDIT}"], "줄": [], "그래프": [], "예시": [f"{place}에 밤에 하는 소아과 있어?", *ASKS[:2]]}
    rows = [(r[0], hours(extra[no] or week[no]), hours(extra[7] or week[7]), r[1] or "-", f"{k.split()[-1]} {re.sub(r'\s*\(.*', '', r[2])}") for r, week, extra, k in sorted(all_, key=lambda x: (x[3], x[0][0]))]
    text = f"{place}에 달빛어린이병원이나 소아 전문 센터로 올라 있는 곳은 {len(rows)}곳입니다. {', '.join(r[0] for r in rows[:4])}{' 등' if len(rows) > 4 else ''}입니다. 밤과 휴일에도 아이를 진료하는 병원입니다. 표의 시간은 달빛어린이병원으로 진료하는 때라, 낮에는 따로 열 수 있습니다. 여는 시간은 병원이 적어 낸 것이라, 가시기 전에 전화로 확인해 보세요. 급할 때는 119에 전화하시면 갈 수 있는 응급실을 알려 줍니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{place}의 달빛어린이병원", "메모": [f"출처: {CREDIT}"], "줄": _table(["병원", f"오늘({DAYS[no]})", "공휴일", "전화", "주소"], rows), "그래프": [], "예시": [f"{place}에 일요일에 하는 소아과 있어?", *ASKS[:2]]}
