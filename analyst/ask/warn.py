"""「지금 기상특보 있어?」 「한파주의보 내려졌어?」 「태풍 와?」 「자외선 지수 어때?」 「꽃가루 심해?」에 답한다.

값은 snapshots/alert.py가 12분쯤마다 받는 now 브랜치의 alert.json(기상청 기상특보 · 태풍 · 생활기상지수 · 꽃가루농도위험지수)에서만 가져온다. 물을 때 받는다(live.Missing).
미세먼지와 오존의 경보, 전력 수급 경보는 다른 자료라 받지 않는다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import datetime, timedelta

from . import air
from .easy import oclock
from .facts import SIDO, asked
from .money import _no, _table

SHEET, NAMES = "alert.json", "ev/places.json"
CREDIT = "기상청"
WAIT = "기상청 특보 자료를 받지 못했습니다. 급한 날씨 소식은 기상청 날씨누리(weather.go.kr)에서 확인해 보세요."
ASKS = ["지금 기상특보 있어?", "내일 비 와?", "오늘 자외선 지수 어때?"]
WARN = r"특보|(?:한파|폭염|호우|대설|강풍|건조|풍랑|황사|태풍|해일|기상)\s*(?:주의|경[보고])|주의보|(?<![가-힣])경보"
KIND = r"한파|폭염|호우|대설|강풍|건조|풍랑|황사|태풍|해일"
NOT = r"미세|초미세|먼지|오존|전력|전기|수급|예비[율력전]|기준|뜻|무슨\s*뜻|차이|몇\s*번|작년|지난해|지난|역대|통계|주가|집값|아파트"
CODE = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "29": "광주", "30": "대전", "31": "울산", "36": "세종", "41": "경기", "42": "강원", "43": "충북", "44": "충남", "45": "전북", "46": "전남", "47": "경북", "48": "경남", "50": "제주", "51": "강원", "52": "전북", "12": "전남"}
STEP = ((11, "위험"), (8, "매우 높음"), (6, "높음"), (3, "보통"), (0, "낮음"))
CARE = {"위험": "가능하면 한낮에는 밖에 나가지 않는 것이 좋습니다.", "매우 높음": "오전 10시부터 오후 3시까지는 바깥 활동을 피하고, 나갈 때는 긴소매 옷과 모자, 자외선 차단제를 쓰는 것이 좋습니다.", "높음": "한낮에는 그늘에 있고, 나갈 때는 긴소매 옷과 모자, 자외선 차단제를 쓰는 것이 좋습니다.", "보통": "햇볕이 강한 때에는 모자나 선글라스를 쓰는 정도면 됩니다.", "낮음": "햇볕 때문에 따로 준비할 것은 없는 단계입니다."}
POLLEN = ("낮음", "보통", "높음", "매우 높음")
DAYS = ("오늘", "내일", "모레", "글피")


def when(t, now):
    """「오늘 오후 4시」."""
    t = datetime.fromisoformat(t)
    d = {0: "오늘", 1: "어제", -1: "내일"}.get((now.date() - t.date()).days, f"{t.month}월 {t.day}일")
    return f"{d} {oclock(t.hour, t.minute)}"


def side(name):
    """「강원도」 「전라남도」 → 「강원」 「전남」. 바다면 빈 글."""
    return SIDO.get(name) or SIDO.get(name[:2]) or {"경상북도": "경북", "경상남도": "경남", "전라북도": "전북", "전라남도": "전남", "충청북도": "충북", "충청남도": "충남"}.get(name) or next((s for s in ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "제주", "전북") if name.startswith(s) and not name.endswith("바다")), "")


def day_said(t):
    """기상청이 적은 때 「01월 01일 새벽(00시~06시)」을 「1월 1일 새벽(0시~6시)」로."""
    return re.sub(r"(?<!\d)0(\d)(?=\s*[월일시])", r"\1", t)


def place(area):
    name, inside, cut = area
    inside = [x.replace(".", ", ") for x in inside]  # 「백령도.대청도」
    return name + (f"({', '.join(inside)}{' 제외' if cut else ''})" if inside else "")


def places(areas, most=6):
    s = [place([a[0], a[1][:4] + ([f"등 {len(a[1])}곳"] if len(a[1]) > 5 else a[1][4:]), a[2]]) for a in areas]
    return ", ".join(s[:most]).replace(", 등 ", " 등 ") + (f" 등 {len(s)}곳" if len(s) > most else "")


def at_town(x, towns):
    """특보 구역 이름 「강릉평지」가 물은 시군구에 드는지."""
    return any(x.startswith(t) or t.startswith(re.sub(r"(?:평지|산지|북부|남부|동부|서부|중부|시|군|구)$", "", x)) for t in towns)


def covers(area, sides, towns):
    """이 특보 구역이 물은 곳에 닿는지. 시군구를 물었는데 구역이 시도의 일부면 이름으로 맞춰 본다."""
    name, inside, cut = area
    if not (side(name) & sides if isinstance(side(name), set) else side(name) in sides):
        return False
    if not towns or not inside:
        return True
    return any(at_town(x, towns) for x in inside) != cut


def spots(q, data):
    """(부르는 이름, {시도}, {시군구 줄기}, 「시군구」…). 곳을 말하지 않으면 빈 것."""
    q = re.sub(r"(자외선|꽃가루|위험)\s*지수", r"\1", q)  # 「지수」를 진주시 지수면으로 읽지 않게
    got = asked(data.town, q) if data.town is not None else []
    if not got:
        return "", set(), set(), ""
    t = data.town.t
    name, level, rs = got[0]
    r = t.loc[sorted(rs)]
    towns = set() if level in ("시도", "나라") else {re.sub(r"[시군구]$", "", x.split()[0]) for x in r["시군구"].dropna() if x}
    return name, set(r["시도"]) if level != "나라" else set(), towns, level


def warnings(q, data, now, d):
    w = d.get("특보")
    if not w:
        return _no(WAIT) | {"예시": ASKS[1:]}
    kind = (re.search(KIND, q) or [""])[0]
    name, sides, towns, _ = spots(q, data)
    keep = lambda rows, n: [(r, a) for r in rows if (not kind or kind in r[0]) and (a := [x for x in r[n] if not sides or covers(x, sides, towns)])]  # noqa: E731
    on, soon = keep(w["지금"], 1), [((r[0], day_said(r[1])), a) for r, a in keep(w["예비"], 2)]
    at = f"{when(w['발표'], now)}에 나온 기상청 발표를 보면, "
    what = f"{kind} 특보" if kind else "기상특보"
    where = f"{name}에 " if name else ""
    wet = lambda areas: [x for x in areas if "바다" in x[0]]  # noqa: E731
    sea = lambda areas: len(wet(areas)) * 2 > len(areas)  # noqa: E731
    short = lambda areas: places(areas) if len(wet(areas)) < 4 else ", ".join(filter(None, [places([x for x in areas if x not in wet(areas)]), f"바다 {len(wet(areas))}곳"]))  # noqa: E731 — 긴 바다 이름은 표에만
    if on:
        if name:
            text = at + f"{where}내려져 있는 특보는 {', '.join(r[0] for r, _ in on)}입니다. " + " ".join(f"{r[0]} 구역은 {places([[x[0], sorted(x[1], key=lambda n: not at_town(n, towns)), x[2]] for x in a])}입니다." for r, a in on) + " "
        else:
            text = at + f"지금 내려져 있는 {what}는 {', '.join(r[0] for r, _ in on)}입니다. " + " ".join(f"{r[0]}는 {short(a)}에 내려져 있습니다." for r, a in sorted(on, key=lambda x: sea(x[1]))) + " "
    else:
        text = at + f"지금 {where}내려진 {what}는 없습니다. "
        if kind and not name and w["지금"]:
            text += f"다른 특보로는 {', '.join(r[0] for r in w['지금'])}가 있습니다. "
    if soon:
        first = sorted(soon, key=lambda x: sea(x[1]))[:3]  # 바다의 풍랑이 여럿이면 땅의 대설이 밀려나 빠지던 것
        text += " ".join(f"{r[1]}에는 {short(a)}에 {r[0]}가 내려질 수 있다고 미리 알렸습니다." if "예비" not in r[0] else f"{r[0]}는 {short(a)}에 {r[1]}부터 내려질 수 있다고 미리 알렸습니다." for r, a in first) + " "
        text += "미리 알린 것은 더 있고, 모두 표에 있습니다. " if len(soon) > len(first) else ""
    elif re.search(r"내일|모레|글피|앞으로|예정|예비|내려[질지]|내릴", q):
        text += f"앞으로 내리겠다고 미리 알린 {what}도 없습니다. "
    if towns and on and any(not x[1] for _, a in on for x in a):
        text += "시도 전체에 내려진 특보도 넣었습니다. "
    rows = [("지금", r[0], places(a, 30)) for r, a in on] + [(r[1], f"{r[0]}{'' if '예비' in r[0] else '(예비)'}", places(a, 30)) for r, a in soon]
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{where}{what}", "메모": [f"출처: {CREDIT} 기상특보"], "줄": _table(["때", "특보", "구역"], rows) if rows else [], "그래프": [], "예시": [a for a in ("인천에 내려진 특보 있어?", *ASKS[1:]) if a != q][:3]}


def typhoon(q, d, now):
    if "태풍" not in d:
        return _no("태풍 자료를 받지 못했습니다. 기상청 날씨누리(weather.go.kr)에서 확인해 보세요.") | {"예시": ASKS}
    rows = d["태풍"]["태풍"]
    if not rows:
        return {"됨": True, "답": "지금 기상청이 소식을 내고 있는 태풍은 없습니다. 태풍이 생기면 자리와 세기, 며칠 뒤에 어디로 갈지를 답합니다. 지나간 태풍의 기록은 없습니다.", "읽은 뜻": "지금 있는 태풍", "메모": [f"출처: {CREDIT} 태풍정보"], "줄": [], "그래프": [], "예시": ASKS}
    text, lines = "", []
    for s in rows[:3]:
        n = s["지금"]
        text += f"{when(s['발표'], now)}에 나온 발표를 보면, 제{s['번호']}호 태풍 {s['이름']}{'은' if (ord(s['이름'][-1:] or '가') - 0xAC00) % 28 else '는'} {n['곳']}에 있습니다. "
        bits = [f"중심 기압 {n['기압']:g}hPa" if n["기압"] else "", f"가장 센 바람 초속 {n['바람']:g}m" if n["바람"] else "", f"{n['방향']} 방향으로 시속 {n['속도']:g}km" if n["방향"] and n["속도"] else ""]
        text += f"{', '.join(b for b in bits if b)}입니다. " if any(bits) else ""
        if s["앞날"]:
            f = s["앞날"][-1]
            text += f"{when(f['때'], now)}에는 {f['곳']}에 있을 것으로 내다봤습니다. " if f["때"] and f["곳"] else ""
        lines += [(s["이름"], when(f["때"], now) if f["때"] else "-", f["곳"] or "-", f"{f['바람']:g}m/s" if f["바람"] else "-") for f in s["앞날"]]
    text += "우리나라에 얼마나 영향을 줄지는 바뀔 수 있으니 기상청의 새 발표를 함께 보세요."
    return {"됨": True, "답": text, "읽은 뜻": "지금 있는 태풍", "메모": [f"출처: {CREDIT} 태풍정보"], "줄": _table(["태풍", "때", "있을 곳", "바람"], lines) if lines else [], "그래프": [], "예시": ["지금 기상특보 있어?", *ASKS[1:]]}


def codes(data, sides, towns, table):
    """물은 곳의 지수. 시군구를 찾지 못하면 그 시도의 것들."""
    names = data.live.get(NAMES) or {}
    same = [c for c in table if CODE.get(c[:2]) in sides or "전남광주" in sides and c[:2] in ("12", "29", "46")]
    here = [c for c in same if c in names and re.sub(r"[시군구]$", "", names[c][0].split()[0]) in towns]
    return here or same, bool(here)


def middle(xs):
    xs = sorted(x for x in xs if x is not None)
    return xs[len(xs) // 2] if xs else None


def step(v):
    return next(w for n, w in STEP if v >= n)


def ro(n):
    """「6으로」 「7로」."""
    return f"{n}{'으로' if str(n)[-1] in '036' else '로'}"


def highest(q, now, d):
    """「내일 자외선 제일 높은 곳은?」. 첫 화면 표(board)와 같은 값이다."""
    if (2 if "모레" in q else 1 if "내일" in q else 0) != (now.hour >= 17) and re.search("내일|모레", q):
        now = datetime(now.year, now.month, now.day, 9, tzinfo=now.tzinfo) + timedelta(days=2 if "모레" in q else 1)
    b = board({SHEET: {"자외선": d["자외선"]}}, now).get("자외선")
    if not b:
        return None
    rows, day = b["시도"], datetime.fromisoformat(b["날"])
    if re.search(r"낮은|약한|적은", q):
        rows = rows[::-1]
    v, same = rows[0][1], [r[0] for r in rows if r[1] == rows[0][1]]
    date = f"{day.month}월 {day.day}일"
    text = f"{date} 자외선지수는 모든 시도에서 가장 높을 때 {ro(v)} 같습니다. 「{step(v)}」 단계입니다." if len(same) == len(rows) else f"{date} 자외선지수가 가장 {'낮은' if rows[0][1] < rows[-1][1] else '높은'} 시도는 {', '.join(same)}입니다. 가장 높을 때 {ro(v)} 「{step(v)}」 단계입니다."
    return {"됨": True, "답": text, "읽은 뜻": f"{date} 시도마다의 자외선지수", "메모": [f"출처: {CREDIT} 생활기상지수. 시도마다 시군구의 가운데 값"], "줄": _table(["시도", "자외선지수", "단계"], rows), "그래프": [], "예시": ["내일 부산 자외선 지수 어때?", *ASKS[:2]]}


def uv(q, data, now, d):
    s = d.get("자외선")
    if not s:
        return _no("자외선지수를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.") | {"예시": ASKS[:2]}
    if re.search(r"(?:제일|가장|어디)", q) and not spots(q, data)[1] and (out := highest(q, now, d)):
        return out
    name, sides, towns, _ = spots(q, data)
    front = ""
    if not sides:
        name, sides, front = "서울", {"서울"}, "지역을 말하지 않아 서울로 답합니다. "
    got, exact = codes(data, sides, towns, s["곳"])
    if not got:
        return _no(f"{name}의 자외선지수가 자료에 없습니다.") | {"예시": ASKS[:2]}
    t0 = datetime.fromisoformat(s["발표"])
    hours = [(t0 + timedelta(hours=3 * i), v) for i in range(26) if (v := middle([s["곳"][c][i] if i < len(s["곳"][c]) else None for c in got])) is not None]
    n = 2 if re.search("모레", q) else 1 if re.search("내일", q) else 0
    late = not n and now.hour >= 17
    day = now.date() + timedelta(days=n or late)
    rows = [(t, v) for t, v in hours if t.date() == day]
    if not rows:
        return _no("그날의 자외선지수는 아직 나오지 않았습니다. 모레까지 물어볼 수 있습니다.") | {"예시": ASKS}
    top = max(rows, key=lambda r: r[1])
    word = DAYS[(day - now.date()).days]
    left = "지금은 해가 져서 내일 값으로 답합니다. " if late else ""
    now_v = "" if n or late else next((f"지금은 {v}({step(v)})입니다. " for t, v in reversed(rows) if t <= now.replace(tzinfo=None)), "")
    text = f"{front}{left}{word} {name}의 자외선지수는 가장 높을 때 {ro(top[1])} 「{step(top[1])}」 단계입니다. {now_v}{CARE[step(top[1])]}" + ("" if exact or not towns else " 시군구의 값을 찾지 못해 시도의 가운데 값으로 답했습니다.")
    return {"됨": True, "답": text, "읽은 뜻": f"{word} {name}의 자외선지수", "메모": [f"출처: {CREDIT} 생활기상지수. 0~2 낮음, 3~5 보통, 6~7 높음, 8~10 매우 높음, 11부터 위험"],
            "줄": _table(["날", "가장 높을 때", "단계"], [(DAYS[k], max(x), step(max(x))) for k in range(n or late, 4) if (x := [v for t, v in hours if (t.date() - now.date()).days == k])]), "그래프": [], "예시": ["내일 부산 자외선 지수 어때?", *ASKS[:2]]}


def pollen(q, data, now, d):
    s = d.get("꽃가루")
    if not s:
        if now.month in (3, 4, 5, 6, 8, 9, 10):
            return _no("꽃가루 지수를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.") | {"예시": ASKS}
        return {"됨": True, "답": "지금은 기상청이 꽃가루 지수를 내지 않는 때입니다. 참나무와 소나무는 3월부터 6월까지, 잡초는 8월부터 10월까지 나옵니다. 그때 물어보시면 글피까지 답합니다.", "읽은 뜻": "꽃가루 지수", "메모": [f"출처: {CREDIT} 꽃가루농도위험지수"], "줄": [], "그래프": [], "예시": ["내일 인천 미세먼지 어때?", *ASKS[:2]]}
    name, sides, towns, _ = spots(q, data)
    front = ""
    if not sides:
        name, sides, front = "서울", {"서울"}, "지역을 말하지 않아 서울로 답합니다. "
    n = 2 if "모레" in q else 1 if "내일" in q else 0
    base = datetime.fromisoformat(s["발표"])
    n += (now.date() - base.date()).days
    rows = []
    for tree, table in s["종류"].items():
        got, _ = codes(data, sides, towns, table)
        v = [middle([table[c][i] for c in got]) for i in range(4)]
        if n < 4 and v[n] is not None:
            rows.append((tree, v))
    if not rows:
        return _no(f"{name}의 꽃가루 지수가 자료에 없습니다.") | {"예시": ASKS}
    rows.sort(key=lambda r: -r[1][n])
    word = DAYS[n - (now.date() - base.date()).days]
    text = f"{front}{word} {name}의 꽃가루 지수는 " + ", ".join(f"{t} 「{POLLEN[v[n]]}」" for t, v in rows) + " 단계입니다. " + ("알레르기가 있으면 창문을 닫고, 밖에 나갈 때 마스크를 쓰는 것이 좋습니다." if rows[0][1][n] >= 2 else "")
    return {"됨": True, "답": text.strip(), "읽은 뜻": f"{word} {name}의 꽃가루 지수", "메모": [f"출처: {CREDIT} 꽃가루농도위험지수"], "그래프": [], "예시": ["내일 인천 미세먼지 어때?", *ASKS[:2]],
            "줄": _table(["꽃가루", *[f"{(base + timedelta(days=i)).month}월 {(base + timedelta(days=i)).day}일" for i in range(4)]], [(t, *("-" if x is None else POLLEN[x] for x in v)) for t, v in rows])}


def reply(q, data, now):
    if data.live is None:
        return None
    if re.search(r"먼지.*(?:주의보|경보|특보)", q) and not re.search(r"기준|뜻|몇\s*번|며칠|작년|지난|역대", q):  # 경보는 받지 않는 자료라 지금 잰 값으로
        if (out := air.reply("지금 " + re.sub(r"(?:주의보|경보|특보).*", "어때?", re.sub(r"지금|현재|오늘", "", q)), data.live, now)) and out["됨"]:
            return out | {"답": "미세먼지 주의보가 내려졌는지는 자료에 없어, 지금 잰 값으로 답합니다. " + out["답"]}
    if re.search(rf"(?:{KIND}|먼지|오존)\s*(?:주의보|경보|특보).*(?:기준|뜻|차이|언제\s*내)", q):
        return _no("특보를 내리는 기준은 자료에 없습니다. 기상청 날씨누리(weather.go.kr)에서 볼 수 있습니다. 지금 어떤 특보가 내려져 있는지는 답할 수 있습니다.") | {"예시": ASKS}
    if re.search(NOT, q):
        return None
    sun = re.search(r"자외선|선크림|썬크림|햇볕\s*(?:강|세|뜨)", q)
    tree = re.search(r"꽃가루|송홧?가루|송화\s*가루", q)
    storm = re.search(r"태풍", q) and not re.search(r"태풍\s*(?:주의|경보|특보)|이름|주의보|피해|보험", q)
    if not (sun or tree or storm or re.search(WARN, q)):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT) | {"예시": ASKS[1:2]}
    return uv(q, data, now, d) if sun else pollen(q, data, now, d) if tree else typhoon(q, d, now) if storm else warnings(q, data, now, d)


def board(files, now):
    """첫 화면 「날씨/특보와 자외선」의 재료. 자외선은 시도마다 시군구의 가운데 값이고, 해가 진 뒤에는 내일 것이다."""
    d, out = files.get(SHEET) or {}, {}
    if w := d.get("특보"):
        at = w["발표"].replace("T", " ")
        out["특보"] = {"때": at, "지금": [[n, places(a, 30)] for n, a in w["지금"]], "예비": [[n, day_said(t), places(a, 30)] for n, t, a in w["예비"]], "태풍": [[s["이름"], s["지금"]["곳"]] for s in (d.get("태풍") or {}).get("태풍", [])] if "태풍" in d else None}
    if s := d.get("자외선"):
        t0, day = datetime.fromisoformat(s["발표"]), now.date() + timedelta(days=now.hour >= 17)
        hours = [i for i in range(26) if (t0 + timedelta(hours=3 * i)).date() == day]
        sides = {}
        for c, v in s["곳"].items():
            if c[:2] in CODE and (x := [v[i] for i in hours if i < len(v) and v[i] is not None]):
                sides.setdefault(CODE[c[:2]], []).append(max(x))
        if sides:
            out["자외선"] = {"때": s["발표"].replace("T", " "), "날": day.isoformat(), "시도": sorted(([k, middle(v), step(middle(v))] for k, v in sides.items()), key=lambda r: (-r[1], r[0]))}
    return out
