"""「지금 부평구 미세먼지 어때?」 「내일 서울 미세먼지는?」에 답한다. 값은 now 브랜치의 air.json(snapshots/air.py)이다.

이용 조건이 변경금지라 측정소가 잰 값과 등급을 그대로 말하고, 여러 측정소의 평균을 만들지 않는다. 해마다의 기록은 facts.air가 답한다.
앞날은 공식 예보(등급, 모레까지)를 먼저 말하고, part4_forecast/dust.py가 낸 ㎍/㎥ 값(ask/dust.json, 엿새 뒤까지)을 따로 덧붙인다. 그 값은 에어코리아 자료를 쓰지 않은 것이다.
"""

import re
from datetime import datetime, timedelta

from .easy import LIVE_ASKS
from .left import lead
from .live import LANDMARK, SIDO, _ok, clock, eun, late, unread
from .money import NICK_GU, _bar, _no, _table
from .spare import FAIL, NEAR, Asked, fresh, lost_no, one_place

DUST = r"초?미세\s*먼지(?:들)?|초미세|먼지|대기\s*(?:질|오염|상태)|공기\s*(?:질|상태)?|황사|마스크|환기|창문\s*(?:을|좀)?\s*(?:열|닫)\w*"
NOW = r"지금|현재|방금|실시간|오늘|요즘\s*공기"
AHEAD = r"내일|모레|글피|(?:사흘|나흘|닷새|엿새|이레)\s*뒤|주말|이번\s*주(?!\s*말)|다음\s*주(?!\s*말)|일주일|며칠|예보|예상|앞으로|[월화수목금토일]요일"
ASK = r"어때|어떄|어떤가|어떠\w*|괜찮\w*|좋아(?!진|졌)|좋은가|좋니|나빠(?!진|졌)|나쁜가|나쁘(?:니|냐|나)|깨끗\w*|맑\w*|심해(?!진|졌|지)|심한가|심하니|써야|쓸까|해도|할까|될까|열어\w*|열까|닫아\w*|돼\w*|되나\w*|되는\w*"
PAST = r"어제|그제|그저께|지난|저번|아까|작년|올해|재작년|이번\s*(?:달|봄|여름|가을|겨울)|\d+\s*년|\d+\s*월|(?:봄|여름|가을|겨울)(?:에|철)|계절|해마다|년마다|평균|예전|옛날|늘었|줄었|늘고|줄고|심한\s*(?:달|해|날)|며칠이|몇\s*일"
WORST = r"(?:제일|가장|어디|어느|심한|나쁜|나쁨인|높은|좋은|깨끗한|맑은|낮은)"
GOOD = r"좋은|깨끗한|맑은|낮은|적은"
OURS = "ask/dust.json"
FAR = ["나흘", "닷새", "엿새", "이레"]  # 넷째 날부터의 이름
OUT = r"마스크|환기|산책|운동|나가|나갈|외출|놀러|등산|빨래|창문|달리기|러닝|뛰\w*|아이|애기|아기|(?<![가-힣])애(?:들)?(?:를|을|은|는|가|이)?(?=\s)|내보내\w*"
LATER = r"이따\w*|저녁|밤|새벽|아침|점심|오전|오후|\d{1,2}\s*시|나중\w*"
GRADES = ["좋음", "보통", "나쁨", "매우나쁨"]
SAY = {"매우나쁨": "매우 나쁨"}
CREDIT = "한국환경공단 에어코리아 실시간 측정값(확정 전 값이라 나중에 바뀔 수 있음)"
OURS_CREDIT = "미국 해양대기청의 에어로졸 · 날씨 예보와 국립환경과학원 확정 측정값(2023~2025년)으로 배운 AI"
AHEAD_CREDIT = "국립환경과학원 대기질 예보(에어코리아)"
CITY = "도시대기"
PAIR = r"(?<=[가-힣])(?:이랑|랑|하고|와|과|보다)\s+|\s*(?:,|vs|VS|·)\s*|\s+(?:아니면|또는)\s+"
SKY = r"(?<![가-힣])(?:날씨|기온|온도|비|눈)(?:는|은|가|이|도|랑|이랑|하고)?(?![가-힣])|(?<![가-힣])(?:비|눈)\s*(?:와|오|올|내[려리릴])\w*|추[워운울위]\w*|더[워운울위]\w*|춥\w*|덥\w*"
BARE = rf"(?:{DUST})\s*(?:수치|농도|상태|상황|정도|지수)?\s*(?:알려\w*|보여\w*|몇\w*|얼마\w*)?\s*(?:줘|요)?[?.!~ ]*$"  # 「부산 미세먼지」
TALK = r"지금|현재|실시간|방금|오늘|데|곳|지역|동네|시내|도시|시도|전국|우리나라|한국|어디\w*|정도|수치|농도|상황|현황|정보|예보|예상|단계|등급|수준|구|시|동|측정소|몇|비교|차이|더|덜|제일|가장|심\w*|나쁜?|나쁨\w*|보통|좋음|나빠\w*|나쁘\w*|높\w*|낮\w*|좋\w*|많\w*|적\w*|있\w*|없\w*|괜찮\w*|깨끗\w*|맑\w*|요즘|써야|쓰\w*|쓸\w*|해도|할\w*|될\w*|돼\w*|되\w*|얼마\w*|이번|다음|주|하루|앞으로|알려\w*|날|상태|바깥|밖|날씨|순위|순"


def said(g):
    return SAY.get(g, g)


def asks(q):
    """지금이나 앞날의 미세먼지를 묻는가. 「부평구 미세먼지 어때?」처럼 때가 없으면 약하게(자료가 없을 때 지난 기록으로 넘긴다)."""
    if not re.search(DUST, q) or re.search(r"공기\s*(?:업|청정|압|총)|먼지\s*(?:털|청소)|집값|아파트|전세|매매|주식|관련주", q) or re.search(r"공기", q) and not re.search(r"미세|먼지|대기|황사|마스크|환기", q) and not re.search(rf"공기\s*(?:질|상태|가|는|도)?\s*(?:지금|요즘|요새|오늘|내일|얼마나|많이|좀)?\s*(?:{ASK}|좋|나쁘|나쁜|탁|제일|가장|심)", q):
        return ""
    if re.search(r"환기|창문", q) and not re.search(r"미세|먼지|공기|대기|황사", q) and re.search(r"춥|추[워운울]|비\s*[오와올]|시끄|바람|벌레|모기|청소|닦|교체|수리|가게", q):
        return ""
    if re.search(r"마스크|환기", q) and not re.search(r"미세|먼지|공기|대기|황사", q) and not re.search(rf"{NOW}|내일|모레|환기[^?]*(?:돼|될까|되나|할까|괜찮)", q):
        return ""
    if re.search(PAST, q):
        return ""
    if re.search(rf"{NOW}|{AHEAD}|{LATER}", q):
        return "때"
    return "어때" if re.search(rf"{ASK}|{BARE}", q) and not re.search(rf"{WORST}|보다|{PAIR}", q) else ""


def dated(q, today):
    """「12월 30일」 「31일」 「새해 첫날」이 앞날이면 오늘 · 내일 · 모레 · 글피 · 나흘 뒤 · 닷새 뒤 · 엿새 뒤 · 이레 뒤(그 뒤 모두)로 바꾼다. 지난 날이면 그대로 둔다."""
    def turn(m):
        month, day = (1, 1) if not m[2] else (int(m[1] or today.month), int(m[2]))
        for y, mon in ((today.year, month), (today.year + 1, month)) if m[1] or not m[2] else ((today.year, month), (today.year + month // 12, month % 12 + 1)):
            try:
                gap = (datetime(y, mon, day).date() - today).days
            except ValueError:
                continue
            if 0 <= gap < 60:
                return ["오늘", "내일", "모레", "글피", *(f"{w} 뒤" for w in FAR)][min(gap, 7)]
        return m[0]
    return re.sub(r"(?<!\d)(?<!년 )(?:(\d{1,2})월\s*)?(\d{1,2})일(?!\s*(?:간|동안|평균|치|마다|주))|새해\s*(?:첫\s*날)?|신정", turn, q)


def main_kind(rows):
    """사람이 사는 곳을 대표하는 도시대기 측정소만. 그 동네에 없으면 있는 것 모두."""
    return [r for r in rows if r[4] == CITY] or rows


def tally(rows, i):
    """[(등급, 측정소 수)], 나쁜 것부터. i는 등급 칸(6 초미세먼지, 8 미세먼지)."""
    return [(g, n) for g in reversed(GRADES) if (n := sum(r[i] == g for r in rows))]


def mostly(rows, i):
    """「보통」입니다 / 대부분 「보통」입니다 / 「보통」인 곳이 12곳, 「좋음」인 곳이 8곳입니다."""
    t = tally(rows, i)
    total = sum(n for _, n in t)
    if not total:
        return ""
    top = max(t, key=lambda x: x[1])
    if len(t) == 1:
        return f"「{said(top[0])}」입니다"
    if top[1] >= .7 * total:
        return f"대부분 「{said(top[0])}」입니다"
    return ", ".join(f"「{said(g)}」인 곳이 {n}곳" for g, n in t) + "입니다"


def nun(w):
    return eun(w)[len(w):]


def one(r):
    """한 측정소가 잰 값."""
    v = [f"{k} {r[i]}㎍/㎥(「{said(r[i + 1])}」)" for k, i in (("초미세먼지", 5), ("미세먼지", 7)) if r[i] is not None]
    return ", ".join(v)


def called_at(r, names, side):
    """「경남 양산시 물금읍」. 측정소 이름이 구 이름과 같으면(서울 은평구) 한 번만 적는다. side가 거짓이면 시도를 뺀다."""
    city = names[r[0]][0]
    return " ".join(dict.fromkeys(([SIDO.get(r[0][:2], "")] if side and city != "세종시" else []) + [city, r[3]]))


def table(rows, names, wide):
    cell = lambda r, i: f"{r[i]} ({said(r[i + 1])})" if r[i] is not None else "-"  # noqa: E731
    place = lambda r: called_at(r, names, True) if wide else r[3] + ("" if r[4] == CITY else f"({r[4]})")  # noqa: E731
    return _table(["측정소", "초미세먼지", "미세먼지"], [(place(r), cell(r, 5), cell(r, 7)) for r in rows[:30]])


def worst(rows):
    return sorted(rows, key=lambda r: (-(r[5] if r[5] is not None else -1), -(r[7] if r[7] is not None else -1), r[3]))


def advice(q, rows):
    if not re.search(OUT, q):
        return ""
    bad = any(r[i] in GRADES[2:] for r in rows for i in (6, 8))
    return (" 에어코리아는 「나쁨」부터 오래 하거나 무리한 바깥 활동을 줄이라고 권합니다." if bad else " 에어코리아가 바깥 활동을 줄이라고 권하는 「나쁨」 단계인 측정소는 없습니다.")


# ── 예보 ────────────────────────────────────────────────────────

def zones(z, side, have, names):
    """시군구 코드나 시도가 드는 예보 권역들. 경기는 남부와 북부, 강원은 영서와 영동으로 나뉘어 나온다."""
    s = z[:2] if z else side
    if s == "12":
        return ["광주", "전남"] if not z else ["광주"] if names[z][0].endswith("구") else ["전남"]  # 옛 광주광역시는 구, 옛 전라남도는 시와 군뿐이다
    return {"41": ["경기남부", "경기북부"], "51": ["영서", "영동"]}.get(s) or [k for k in have if k == SIDO.get(s)]


def days(q, today):
    """질문이 말한 날들과, 예보가 닿지 않을 수 있는 말인지."""
    out, far = [], False
    if re.search(r"오늘", q) or re.search(LATER, q) and not re.search(r"내일|모레|글피|[흘새레]\s*뒤|요일|주말|다음\s*주", q):
        out.append(today)
    if "내일" in q:
        out.append(today + timedelta(days=1))
    if "모레" in q:
        out.append(today + timedelta(days=2))
    if m := re.search(r"([월화수목금토일])요일", q):
        n = "월화수목금토일".index(m[1]) - today.weekday()
        out.append(today + timedelta(days=n + 7 if re.search(r"다음\s*주", q) else n % 7))
    elif "글피" in q:
        out.append(today + timedelta(days=3))
    elif m := re.search(r"(사흘|나흘|닷새|엿새|이레)\s*뒤", q):
        out.append(today + timedelta(days=["사흘", *FAR].index(m[1]) + 3))
    elif re.search(r"다음\s*주|일주일", q):
        far = True
        if m := re.search(r"다음\s*주(말)?", q):
            monday = today + timedelta(days=7 - today.weekday())
            out = [monday + timedelta(days=n) for n in (range(5, 7) if m[1] else range(7))]
    elif "주말" in q:
        out += [today + timedelta(days=n - today.weekday()) for n in (5, 6) if n >= today.weekday()]
    elif not out:  # 「미세먼지 예보」 「앞으로」 「이번 주」
        out = [today + timedelta(days=n) for n in range(3)]
        far = bool(re.search(r"이번\s*주|며칠", q))
    return out, far


def called(d, today):
    return {0: "오늘", 1: "내일", 2: "모레", 3: "글피"}.get((d - today).days) or f"{d.month}월 {d.day}일"


def ours(files, days, places, today):
    """우리 모델의 하루 평균 초미세먼지. (문장, 표의 줄, 메모). places가 비면 전국에서 가장 높을 곳."""
    d = (files.get(OURS) if files else None) or {}
    made, last = d.get("만든 날") or "", max(days, default=today)
    days = [x for x in days if f"{x:%Y-%m-%d}" in (d.get("날") or {})] if made >= f"{today - timedelta(days=1):%Y-%m-%d}" else []
    if not days:
        return [], "", [], []
    parts, rows, solo = [], [], places[0] if len(places) == 1 and len(days) > 3 else ""
    name = lambda x: called(x, today) + (f"({'월화수목금토일'[x.weekday()]})" if (x - today).days > 3 else "")  # noqa: E731
    for x in days:
        v = d["날"][f"{x:%Y-%m-%d}"]
        top = max(v, key=lambda k: v[k][0])
        for k in places or [top]:
            m, low, high, bad = v[k]
            risk = f", 「나쁨」일 가능성 {bad}%" if bad >= 10 else ""
            parts.append(f"{name(x)}{'' if solo else ' ' + k} {m:.0f}㎍/㎥" + (f"({low}~{high}{risk})" if len(days) < 4 else f"({risk[2:]})" if risk else ""))
        rows += [(name(x), k, f"{v[k][0]:.0f}", f"{v[k][1]}~{v[k][2]}", f"{v[k][3]}%") for k in places or sorted(v, key=lambda k: -v[k][0])]
    text = (f"이 프로그램의 AI가 예측한 {solo and solo + '의 '}하루 평균 초미세먼지는 " if places else "이 프로그램의 AI 예측으로 초미세먼지가 전국에서 가장 높을 곳은 ") + ", ".join(parts) + "입니다." + (f" 예측은 {called(days[-1], today)}까지만 있습니다." if days[-1] < last else "")
    start = datetime.strptime(made, "%Y-%m-%d").date()
    miss, late = [v for n, v in enumerate(d["빗나감"]) if start + timedelta(days=n) in days], (days[-1] - start).days > 3
    off = f"{min(miss)}~{max(miss)}" if min(miss) < max(miss) else f"{miss[0]}"
    memo = f"숫자는 이 프로그램의 AI가 미국 해양대기청의 먼지와 날씨 예보로 {made}에 예측한 것입니다. 실제 값은 열에 아홉 번꼴로 범위 안에 듭니다. 2025년으로 재 보니 하루 평균이 {off}㎍/㎥ 빗나갔습니다. 「나쁨」인 날은 {"글피까지는 셋에 하나쯤, 그 뒤로는 열에 한두 번" if late else "셋에 하나쯤"}만 미리 맞혔으므로 공식 예보를 먼저 보세요. 가능성이 30%를 넘으면 조심할 날로 보시면 됩니다. 2025년에 그런 날의 절반쯤이 실제로 「나쁨」이었습니다."
    return days, text, ["", "AI가 예측한 하루 평균 초미세먼지(㎍/㎥)"] + _table(["날", "곳", "예측", "범위", "「나쁨」일 가능성"], rows), [memo]


def without(q, files, names, today, lost="지금 값"):
    """에어코리아의 값을 받지 못했을 때. 「오늘 마스크 써야 돼?」를 우리 모델이 예측한 하루 평균으로 답한다."""
    if re.search(r"지금|현재|실시간|방금", q) and lost != "예보":
        return None
    want = days(q, today)[0] if re.search(AHEAD, q) else [today]
    clean = re.sub(rf"{DUST}|{AHEAD}|{OUT}|{LATER}|{SKY}", " ", q)
    if names:
        a = Asked(re.sub(PAIR, " ", clean), names)
        if a.lost or not a.any and (re.search(NEAR, q) or unread(a.rest, rf"{TALK}|{ASK}|{NOW}|{WORST}")):
            return None
        places = zones(a.at[0][0] if a.at else "", a.side, SIDO.values(), names) if a.any else []
        places = list(dict.fromkeys({"경기남부": "경기", "경기북부": "경기", "영서": "강원", "영동": "강원"}.get(k, k) for k in places))
        small = bool(a.at)
    else:
        places, small = [k for k in dict.fromkeys(SIDO.values()) if re.search(rf"(?<![가-힣]){k}", clean)], False
        if not places and re.search(r"[가-힣]+(?:구|시|군|동|읍|면)(?![가-힣])", clean):
            return None
    told, number, sheet, memo = ours(files, want, places, today)
    if not told:
        return None
    v = [files.get(OURS)["날"][f"{x:%Y-%m-%d}"][k][0] for x in told for k in (places or files.get(OURS)["날"][f"{x:%Y-%m-%d}"])]
    level = "「나쁨」" if max(v) >= 35.5 else "「좋음」" if max(v) < 15.5 else "「보통」"
    if re.search(OUT, q):
        level = f"{level}에 드는 값이라, " + ("에어코리아가 오래 하거나 무리한 바깥 활동을 줄이라고 권하는 단계입니다." if max(v) >= 35.5 else "에어코리아가 바깥 활동을 줄이라고 권하는 「나쁨」 단계까지는 가지 않을 것으로 봅니다.")
    else:
        level += "에 드는 값입니다."
    front = f"미세먼지 {lost}{'을' if lost == '지금 값' else '를'} 받지 못해 AI의 예측으로 답합니다. " + (f"예측은 구나 시마다 하지 않아 {' · '.join(places)} 전체의 값입니다. " if small and places else "")
    r = _ok(f"{front}{number} {level}", f"{' · '.join(places) or '전국'}의 초미세먼지 예측", OURS_CREDIT, sheet[2:], [], LIVE_ASKS)
    r["메모"] += memo
    return r


def ahead(q, a, d, names, now, front, files=None):
    """날마다의 예보."""
    have = d.get("예보") or {}
    if not have:
        return without(q, files, names, now.date(), "예보") or _no("미세먼지 예보를 받지 못했습니다. 지금 값은 「지금 인천 미세먼지 어때?」처럼 물어보시면 답할 수 있습니다.")
    today = now.date()
    want, far = days(q, today)
    got = [x for x in want if f"{x:%Y-%m-%d}" in have]
    end = datetime.strptime(max(have), "%Y-%m-%d").date()
    limit = f"미세먼지 예보는 {called(end, today)}까지만 나와 있습니다." + (" 모레 예보는 오후 5시쯤 나옵니다." if (end - today).days == 1 else "")
    mine = {"경기남부": "경기", "경기북부": "경기", "영서": "강원", "영동": "강원"}
    here = list(dict.fromkeys(mine.get(k, k) for k in zones(a.at[0][0] if a.at else "", a.side, SIDO.values(), names))) if a.any else []
    week = re.search(r"이번\s*주", q)
    wide = want if re.search(r"다음\s*주", q) else sorted({*want, *(today + timedelta(days=n) for n in range(7 - today.weekday() if week else 7) if far)})
    told, number, sheet, memo = ours(files, wide, here, today)
    if want and not got:
        if not told:
            last = max((files.get(OURS) or {}).get("날") or [""]) if files else ""
            return _no(limit + (f" AI의 예측도 {called(datetime.strptime(last, '%Y-%m-%d').date(), today)}까지만 있습니다." if last > max(have) else ""))
        r = _ok(f"{front}{number} 15까지가 「좋음」, 35까지가 「보통」입니다. 정부의 {limit}", f"{' · '.join(here) or '전국'}의 초미세먼지 예측", OURS_CREDIT, sheet[2:], [], LIVE_ASKS)
        r["메모"] += memo
        return r
    if far or len(got) < len(want):
        front += limit + " "
        got = got or [datetime.strptime(k, "%Y-%m-%d").date() for k in sorted(have) if k >= f"{today:%Y-%m-%d}"]
    if re.search(LATER, q):
        front += "예보는 하루에 하나씩 나와 시간마다 나누어 답하지 못합니다. "
    pick = {x: have[f"{x:%Y-%m-%d}"] for x in got}
    first = pick[got[0]]
    every = list(first.get("초미세먼지") or first.get("미세먼지"))
    z = a.at[0][0] if a.at else ""
    mine = zones(z, a.side, every, names) if a.any else []
    grade = lambda x, k, n: said(pick[x].get(k, {}).get(n, "-"))  # noqa: E731
    if mine:
        where = SIDO[(z or a.side)[:2]]
        if (z or a.side)[:2] == "12":
            where = " · ".join(mine)
        if z and not a.city:
            front += f"예보는 구나 시마다 나오지 않아 {where} 전체로 답합니다. "
        parts = []
        for x in got:
            each = {n: (grade(x, "초미세먼지", n), grade(x, "미세먼지", n)) for n in mine}
            two = lambda g: f"초미세먼지와 미세먼지 모두 「{g[0]}」" if g[0] == g[1] else f"초미세먼지 「{g[0]}」, 미세먼지 「{g[1]}」"  # noqa: E731
            if len(set(each.values())) == 1:
                parts.append(f"{called(x, today)} {eun(where)} {two(each[mine[0]])}")
            else:
                parts.append(f"{called(x, today)} " + ", ".join(f"{eun(n)} {two(g)}" for n, g in each.items()))
        text = "이고, ".join(parts) + "으로 예보됐습니다."
        rows = [(called(x, today) if len(mine) == 1 else f"{called(x, today)} {n}", grade(x, "초미세먼지", n), grade(x, "미세먼지", n)) for x in got for n in mine]
        title, lines = f"{where}의 미세먼지 예보", _table(["날", "초미세먼지", "미세먼지"], rows)
    else:
        parts = []
        for x in got:
            bad = [n for n in every if {grade(x, "초미세먼지", n), grade(x, "미세먼지", n)} & {"나쁨", "매우 나쁨"}]
            fine = [n for n in every if grade(x, "초미세먼지", n) == "좋음"]
            if bad:
                parts.append(f"{called(x, today)} 미세먼지나 초미세먼지가 「나쁨」 이상일 것으로 예보된 곳은 {', '.join(bad)}입니다.")
            elif len(fine) == len(every):
                parts.append(f"{eun(called(x, today))} 전국의 초미세먼지가 「좋음」으로 예보됐습니다.")
            else:
                parts.append(f"{eun(called(x, today))} 「나쁨」으로 예보된 곳이 없습니다. 초미세먼지가 " + (f"「보통」인 곳은 {', '.join(n for n in every if n not in fine)}이고, 나머지는 「좋음」입니다." if fine else "모두 「보통」입니다."))
        text = " ".join(parts)
        x = got[0]
        title, lines = "전국의 미세먼지 예보", _table(["곳", *(f"{called(x, today)} {k}" for x in got[:1] for k in ("초미세먼지", "미세먼지"))], [(n, grade(x, "초미세먼지", n), grade(x, "미세먼지", n)) for n in every])
    if told:
        text += " " + number
        lines = lines + sheet
    r = _ok(front + text, title, AHEAD_CREDIT, lines, [], LIVE_ASKS)
    r["메모"].append(f"{first['발표'].replace(' 발표', '')}에 나온 예보입니다. 하루 평균의 등급입니다.")
    if first.get("까닭"):
        r["메모"].append(f"{called(got[0], today)} 예보의 까닭(원문): {first['까닭']}")
    r["메모"] += memo
    return r


# ── 지금 ────────────────────────────────────────────────────────

def merged(a, q, names):
    """「광주」와 「전남」. 2026년 7월에 합쳐져 시도 코드가 같으므로 옛 광역시의 구와 옛 도의 시군으로 나눈다."""
    codes = {z for z, _ in a.at or ()}
    if "광주" in q and len(codes) > 1 and not a.dongs and all(z[:2] == "12" or names[z][0] == "광주시" for z in codes):
        a.at = [(z, "") for z in names if z[:2] == "12" and names[z][0].endswith("구")]
        return "광주"
    if a.side == "12" and not codes and not a.dongs and "광주" not in q:
        a.at = [(z, "") for z in names if z[:2] == "12" and not names[z][0].endswith("구")]
        return "전남"
    return ""


def area(a, rows, what="지금 값을 보내는 측정소가"):
    """질문이 말한 곳의 측정소. (줄, 부를 이름, 앞에 붙일 말). 없으면 줄이 비어 있다."""
    if not a.any:
        return main_kind(rows), "전국", ""
    v = [r for r in rows if (not a.side or r[0][:2] == a.side) and (not a.at or any(r[0] == z and (not g or r[1] == g) for z, g in a.at))]
    where = getattr(a, "city", "") or a.where()
    if a.dongs:
        near = a.full(*a.at[0])
        here = [r for r in v if (r[0], r[2]) in a.dongs or any(r[3] == d for _, d in a.dongs)]
        if here:
            return main_kind(here), where, ""
        if v:
            return main_kind(v), near, f"{where}에는 측정소가 없어 {near} 값으로 답합니다. "
    if a.at and a.at[0][1] and not v:  # 「수원시 영통구」의 구에 없으면 수원시로
        city = [r for r in rows if r[0] == a.at[0][0]]
        if city:
            near = a.full(a.at[0][0])
            return main_kind(city), near, f"{where}에는 {what} 없어 {near} 값으로 답합니다. "
    if not v and a.at:
        z = a.at[0][0][:2]
        side = [r for r in rows if r[0][:2] == z]
        return main_kind(side), SIDO[z], f"{where}에는 {what} 없어 {SIDO[z]} 전체로 답합니다. "
    return main_kind(v), where, ""


def compare(q, parts, rows, names, t, now):
    """「지금 서울이랑 부산 어디가 더 심해?」"""
    got = []
    for a in parts:
        a.city = merged(a, a.said, names)
        if no := not a.city and one_place(a, {r[0] for r in rows}) or lost_no(a):
            return no
        v, where, note = area(a, rows)
        if v:
            got.append((where, v, note))
    if len(got) < 2 or len({w for w, *_ in got}) < 2:
        return None
    stamp = f"({clock(t, now)} 기준)"
    say = [f"{eun(w)} 초미세먼지가 {mostly(v, 6)}. 측정소 {len(v)}곳 가운데 가장 높은 곳은 {worst(v)[0][3]}({worst(v)[0][5]}㎍/㎥)입니다." if len(v) > 1 else f"{eun(w)} {one(v[0])}입니다." for w, v, _ in got]
    few = lambda v, g: f"{sum(r[6] == g for r in v)}곳"  # noqa: E731
    return _ok("".join(n for *_, n in got) + f"지금{stamp} " + " ".join(say) + " 측정소마다 잰 값이고, 평균은 내지 않았습니다.", "지금 미세먼지 비교", CREDIT,
               _table(["곳", "좋음", "보통", "나쁨 이상"], [(w, few(v, "좋음"), few(v, "보통"), f"{sum(r[6] in GRADES[2:] for r in v)}곳") for w, v, _ in got]), [], LIVE_ASKS)


def by_side(rows):
    """[[시도, 좋음, 보통, 나쁨, 매우나쁨, 가장 높은 값], …] 초미세먼지. 나쁜 측정소가 많은 비율부터."""
    out = {}
    for r in rows:
        if r[5] is not None:
            x = out.setdefault(SIDO.get(r[0][:2], "그 밖"), [0, 0, 0, 0, 0])
            x[GRADES.index(r[6])] += 1
            x[4] = max(x[4], r[5])
    share = lambda x: [-sum(x[i:4]) / sum(x[:4]) for i in (3, 2, 1)]  # noqa: E731
    return sorted(([k, *x] for k, x in out.items()), key=lambda r: (*share(r[1:]), -r[5]))


def current(q, a, d, names, t, now, front):
    rows, stamp = d["곳"], f"({clock(t, now)} 기준)"
    v, where, note = area(a, rows)
    if not v:
        return _no(FAIL)
    front += note + late(t, now, 100)
    if len(v) == 1:
        r = v[0]
        kind = "" if r[4] == CITY else f" {r[4]}"
        g = r[6], r[8]
        head = (f"초미세먼지와 미세먼지 모두 「{said(g[0])}」입니다" if g[0] == g[1] else f"초미세먼지는 「{said(g[0])}」, 미세먼지는 「{said(g[1])}」입니다" if all(g) else f"{'초미세먼지' if g[0] else '미세먼지'}는 「{said(g[0] or g[1])}」입니다")
        text = f"{where}의 {'공기는 지금 ' + head if g[0] == g[1] else '지금 ' + head}{stamp}. {r[3]}{kind} 측정소가 잰 값은 {one(r)}입니다."
        return _ok(front + text + advice(q, v), f"{where}의 지금 미세먼지", CREDIT, table(v, names, False), [], LIVE_ASKS)
    order = worst(v)
    good = re.search(GOOD, q) and not re.search(r"심한|나쁜|높은", q)
    if re.search(WORST + r"[^?]*(?:곳|데|지역|동네|도시|구|시|시도|디)", q):
        order = [r for r in order if r[5] is not None]
        order = order[::-1] if good else order
        call = lambda r: called_at(r, names, not a.any) if not a.at or a.city else r[3]  # noqa: E731
        top, bad = order[0], sum(r[6] in GRADES[2:] for r in v)
        if re.search(r"나쁜|나쁨|심한", q):
            front += f"지금 초미세먼지가 「나쁨」 이상인 측정소는 {f'{bad}곳입니다' if bad else '없습니다'}. "
        text = f"지금 {where}에서 초미세먼지가 가장 {'낮은' if good else '높은'} 측정소는 {call(top)}이고, {top[5]}㎍/㎥(「{said(top[6])}」)입니다{stamp}. 그다음은 " + ", ".join(f"{call(r)}({r[5]}㎍/㎥)" for r in order[1:4]) + f"입니다. 측정소 {len(order)}곳을 비교했습니다. 한 시간 값이라 다음 시간에는 순서가 바뀔 수 있습니다."
        return _ok(front + text, f"{where}에서 초미세먼지가 {'낮은' if good else '높은'} 측정소", CREDIT, table(order, names, not a.any), [_bar("지금 초미세먼지", "㎍/㎥", [(r[3], r[5]) for r in order[:8]])], LIVE_ASKS)
    fine, dust, top = mostly(v, 6), mostly(v, 8), order[0]
    if fine and fine == dust:
        text = f"{where}의 공기는 지금 초미세먼지와 미세먼지 모두 {fine}{stamp}."
    else:
        text = " ".join(f"{k} {x}{stamp if i == 0 else ''}." for i, (k, x) in enumerate((k, x) for k, x in ((f"지금 {where}의 초미세먼지는", fine), ("미세먼지는", dust)) if x))
    if top[5] is not None:
        name = called_at(top, names, not a.any) if not a.at or a.city else top[3]
        n = sum(r[5] is not None for r in v)
        text += f" 초미세먼지를 잰 측정소{f' {n}곳 가운데 가장 높은 곳은' if n > 1 else '는'} {name}({top[5]}㎍/㎥, 「{said(top[6])}」)입니다."
    text += advice(q, v)
    if a.any:
        lines = table(order, names, False)
        chart = [_bar("측정소마다 잰 초미세먼지", "㎍/㎥", [(r[3], r[5]) for r in order[:8] if r[5] is not None])]
    else:
        side = by_side(v)
        lines = _table(["곳", "좋음", "보통", "나쁨 이상", "가장 높은 값"], [(k, f"{x}곳", f"{y}곳", f"{m + n}곳", f"{h}㎍/㎥") for k, x, y, m, n, h in side])
        chart = []
        text += " 동네는 「지금 부평구 미세먼지 어때?」처럼 이름을 넣어 물어보세요."
    return _ok(front + text, f"{where}의 지금 미세먼지", CREDIT, lines, chart, LIVE_ASKS)


def reply(q, files, now):
    if not files or not now:
        return None
    now = now.replace(tzinfo=None)
    q = re.sub(r"내일\s*모레", "모레", dated(q, now.date()))
    q = re.sub(r"(?<=[가-힣])\s*동안(?:에는|에|은)?(?=\s)", "", q) if not re.search(r"안양|경기", q) else q  # 「일주일 동안 부산 미세먼지」를 안양 동안구로 읽던 것
    for k, gus in NICK_GU.items():  # 「광교」 「마곡나루」
        if len(gus) == 1 and k not in LANDMARK:
            q = re.sub(rf"(?<![가-힣]){k}(?:역)?", gus[0], q)
    how = asks(q)
    if not how:
        return None
    names = files.get("ev/places.json")
    d, t = fresh(files, "air.json", now)
    if not d or not names:
        return without(q, files, names, now.date()) or _no(FAIL) if how == "때" else None
    clean = re.sub(rf"{DUST}|{AHEAD}|{OUT}|{LATER}|{SKY}", " ", q)
    parts = []
    for p in re.split(PAIR, clean):
        x = Asked(p, names)
        x.said, x.city = p, ""
        parts += [x] if x.any else []
    a = Asked(re.sub(PAIR, " ", clean) if len(parts) < 2 else clean, names)
    soon = re.search(AHEAD, q)
    if len(parts) > 1 and not soon and (r := compare(q, parts, d["곳"], names, t, now)):
        return r
    if len(parts) > 1:
        a = parts[0]
    if a.lost:
        return lost_no(a)
    a.city = merged(a, q, names)
    if no := not a.city and one_place(a, {r[0] for r in d["곳"]}):
        return no
    if wards := [(z, g) for z, x in a.dongs for g in names[z][2] if g[:-1] == x[:-1] and not any(r[0] == z and x in r[2:4] for r in d["곳"])]:  # 「분당」은 분당동보다 분당구
        a.at, a.dongs = wards[:1], set()
    left = unread(a.rest, rf"{TALK}|{ASK}|{NOW}|{WORST}")
    if not a.any and re.search(NEAR, q):
        return _no("어느 동네인지 알 수 없습니다. 휴대폰의 위치는 쓰지 않으니 동네 이름을 넣어 물어보세요. 예: 「지금 부평구 미세먼지 어때?」")
    if left and not a.any:
        return _no(f"「{left[0]}」{nun(left[0])} 찾지 못했습니다. 시, 구, 동 이름으로 물어보세요. 예: 「지금 부평구 미세먼지 어때?」")
    front = lead(left) + ("날씨는 「내일 비 와?」처럼 따로 물어보시면 답할 수 있습니다. " if re.search(SKY, q) else "") + ("황사인지는 자료에 없어 미세먼지로 답합니다. " if "황사" in q else "")
    if len(parts) > 1 and soon:
        for x in parts:
            x.city = merged(x, x.said, names)
        got = [ahead(q, x, d, names, now, "", files) for x in parts if x.city or not one_place(x, {r[0] for r in d["곳"]})]
        if len(got) > 1 and all(r["됨"] for r in got):
            return got[0] | {"답": front + " ".join(dict.fromkeys(r["답"] for r in got)), "읽은 뜻": "미세먼지 예보 비교", "줄": []}
    if soon or re.search(LATER, q) and not re.search(r"지금|현재", q):
        return ahead(q, a, d, names, now, front, files)
    r = current(q, a, d, names, t, now, front)
    today = (d.get("예보") or {}).get(f"{now:%Y-%m-%d}")
    if r["됨"] and today and "오늘" in q and not re.search(WORST, q):  # 「오늘」은 지금 값과 하루 예보를 함께
        more = ahead("오늘", a, d, names, now, "")
        r["답"] += " " + re.sub(r"오늘(은)?", lambda m: "오늘 하루" + ("는" if m[1] else ""), re.sub(r"^예보는 .*?답합니다\. ", "", more["답"]), count=1)
        r["메모"] += more["메모"]
    if r["됨"] and how == "어때" and a.any:  # 평소에 심한 곳인지를 물은 것일 수 있다
        r["예시"] = [f"{a.city or a.where()} 미세먼지 심한 편이야?", *LIVE_ASKS]
    return r


def board(files, now):
    """첫 화면 「지금」 탭의 재료."""
    d, t = fresh(files, "air.json", now)
    if not d or not d["곳"]:
        return {}
    v = main_kind(d["곳"])
    names = files.get("ev/places.json") or {}
    top = [r for r in worst(v) if r[5] is not None and r[0] in names][:1]
    out = {"때": f"{t:%Y-%m-%d %H:%M}", "곳": sum(r[5] is not None for r in v), "단계": [[said(g), sum(r[6] == g for r in v)] for g in reversed(GRADES)], "시도": by_side(v),
           "높은 곳": [[called_at(r, names, True), r[5], said(r[6])] for r in top]}
    day = f"{now + timedelta(days=1):%Y-%m-%d}"
    if x := (d.get("예보") or {}).get(day):
        out["내일"] = {"날": day, "발표": x["발표"], "곳": [[k, said(g), said(x.get("미세먼지", {}).get(k, "-"))] for k, g in x.get("초미세먼지", {}).items()]}
    return {"미세먼지": out}
