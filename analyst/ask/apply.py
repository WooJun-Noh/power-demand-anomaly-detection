"""「인천 청약 일정」 「이번 주 청약 뭐 있어?」 「무순위 청약 있어?」 「힐스테이트 ○○ 언제 접수해?」에 답한다.

값은 facts/daily.py가 날마다 받는 ask/apply.json(한국부동산원 청약홈의 모집공고)에서만 가져온다. 물을 때 받는다(live.Missing). 접수가 끝나지 않은 것과 발표를 기다리는 것만 들어 있다.
넣을 만한 곳을 골라 주지 않고, 자격과 경쟁률은 자료에 없다. 맞는 질문이 아니면 None을 돌려준다.
"""

import re
from datetime import date, timedelta

from .facts import asked, keys
from .money import _no, _table

SHEET = "ask/apply.json"
CREDIT = "한국부동산원 청약홈 분양정보"
WAIT = "청약 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["인천 청약 일정 알려줘", "이번 주 청약 뭐 있어?", "무순위 청약 있어?"]
ASK = r"청약|무순위|줍줍|임의\s*공급|(?<!미)(?<!미\s)분양\s*(?:일정|하는|예정|공고|정보|소식|중인|받|언제|어디|뭐)|(?<!미)분양\s*(?:[은이]\s*)?(?:있|하[나는])|모집\s*공고"
NOT = r"미분양|분양권|강아지|고양이|상가\s*분양|행복\s*주택|국민\s*임대|공모주|유상\s*증자|매매가|시세|추이|몇\s*년|작년|지난해|역대"
LACK = [(r"신혼\s*희망\s*타운|신혼\s*부부\s*특별|생애\s*최초|특별\s*공급|특공", "신혼희망타운이나 특별공급만 따로 고른 자료는 없어 모든 청약으로 답합니다. "), (r"경쟁률|몇\s*대\s*1|당첨\s*(?:확률|가능|될|되)|커트\s*라인|당첨\s*가점", "청약 경쟁률과 당첨 가점은 자료에 없습니다. "), (r"가점|자격|조건|순위\s*(?:되|조건)|할\s*수\s*있(?:어|나|는지)|통장|예치금|무주택|세대주|재당첨", "청약 자격과 가점은 사람마다 달라 답하지 않습니다. 청약홈의 모집공고에서 확인해 보세요. "), (r"추천|좋은|괜찮|넣을\s*만|해야\s*(?:할까|하나|돼)|로또", "어디에 넣을지는 골라 드리지 않습니다. 일정만 답합니다. ")]
KIND = {"아파트": "아파트", "남은 집": "무순위(남은 집)", "임의공급": "임의공급", "오피스텔 등": "오피스텔 · 도시형", "민간임대": "민간임대"}
FLAT = re.compile(r"\s+")


def day(d, today):
    d = date.fromisoformat(d)
    return f"{'' if abs((d - today).days) < 200 else f'{d.year}년 '}{d.month}월 {d.day}일"


def span(a, b, today):
    if a == b:
        return day(a, today)
    return f"{day(a, today)}~{day(b, today).split('월 ')[1] if a[:7] == b[:7] else day(b, today)}"


def price(v):
    """만 원을 「5억 4,300만 원」으로."""
    return " ".join(x for x in (f"{v // 10000}억" if v >= 10000 else "", f"{v % 10000:,}만" if v % 10000 else "") if x) + " 원"


def main_type(h):
    """84㎡에 가장 가까운 형."""
    t = [x for x in h["형"] if x[1] and x[3]]
    return min(t, key=lambda x: (abs(x[1] - 84.9), x[3])) if t else None


def wide(t):
    """「84㎡」. 형 이름이 면적이면 그대로 부른다(84.98을 85로 부르지 않게)."""
    m = re.match(r"0*(\d{2,3})", t[0])
    return f"{m[1] if m and abs(int(m[1]) - t[1]) <= 1.1 else f'{t[1]:g}'}㎡"


def spot(h):
    """주소에 적힌 시도와 구, 시."""
    part = h["주소"].split()
    return f"{h['시도']} {part[1]}" if len(part) > 1 and h["시도"] != "세종" else h["시도"]


def tell(h, today):
    t = main_type(h)
    text = f"{h['이름']}{'은' if (ord(h['이름'][-1]) - 0xAC00) % 28 and '가' <= h['이름'][-1] <= '힣' else '는' if '가' <= h['이름'][-1] <= '힣' else '은(는)'} {h['주소'].split(' 일원')[0]}에 있고, {KIND.get(h['갈래'], h['갈래'])} {h['집']:,}채를 모집합니다. "
    text += ", ".join(f"{n} {span(a, b, today)}" for n, a, b in h["차례"]) + "에 접수합니다. " if h["차례"] else f"{span(*h['접수'], today)}에 접수합니다. "
    if h.get("발표"):
        text += f"당첨자는 {day(h['발표'], today)}에 발표합니다. "
    if t:
        text += (f"전용 {wide(t)}의 {'보증금' if h['임대'] else '분양가'}는 가장 비싼 층이 {price(t[3])}입니다. " if not h["임대"] else "")
    if h.get("입주") and not h["임대"]:
        text += f"입주는 {h['입주'][:4]}년 {int(h['입주'][5:7])}월 예정입니다. "
    return text


def window(q, today):
    """(시작, 끝, 부르는 말). 말하지 않으면 오늘부터."""
    week = today - timedelta(days=today.weekday())
    if "다음" in q and re.search(r"다음\s*주", q):
        return week + timedelta(days=7), week + timedelta(days=13), "다음 주에"
    if re.search(r"이번\s*주", q):
        return today, week + timedelta(days=6), "이번 주에"
    if m := re.search(r"오늘|내일|모레", q):
        d = today + timedelta(days={"오늘": 0, "내일": 1, "모레": 2}[m[0]])
        return d, d, f"{m[0]}({d.month}월 {d.day}일)"
    m = re.search(r"(?<!\d)(1[0-2]|[1-9])\s*월", q)
    if m or re.search(r"(?:이번|다음)\s*달", q):
        k = int(m[1]) if m else today.month % 12 + 1 if re.search(r"다음\s*달", q) else today.month
        y = today.year + (k < today.month)
        end = date(y + (k == 12), k % 12 + 1, 1) - timedelta(days=1)
        return max(today, date(y, k, 1)), end, f"{k}월에"
    return today, None, ""


def named(q, homes):
    """질문이 이름을 말한 공고."""
    flat = FLAT.sub("", q)
    best = []
    for h in homes:
        name = FLAT.sub("", re.sub(r"\(.*?\)", "", h["이름"]))
        words = [w for w in re.sub(r"\(.*?\)", "", h["이름"]).split() if len(w) >= 3]
        if name in flat or len(words) > 1 and all(w in flat for w in words[:2]) or any(len(w) >= 5 and w in flat for w in words):
            best.append(h)
    return best


def reply(q, data, today):
    if data.live is None or not re.search(ASK, q) or re.search(NOT, q):
        return None
    d = data.live.get(SHEET)
    if not d:
        return _no(WAIT)
    front = next((say for pat, say in LACK if re.search(pat, q)), "")
    memo = [f"출처: {CREDIT}"]
    end = "자격과 자세한 조건은 청약홈(applyhome.co.kr)의 모집공고에서 확인해 보세요."
    all_ = sorted(d["공고"], key=lambda h: (h["접수"][0], h["접수"][1], -h["집"]))
    if hit := named(q, all_):
        h = hit[-1]
        return {"됨": True, "답": front + tell(h, today) + end, "읽은 뜻": f"{h['이름']} 청약", "메모": [*memo, h["주소창"]], "그래프": [], "예시": ASKS,
                "줄": _table(["형", "전용면적", "집 수", "분양가(최고)"], [(n, f"{m:g}㎡", f"{c:,}채", price(p) if p else "-") for n, m, c, p in h["형"]])}
    where = asked(data.town, re.sub(r"청약|분양", " ", q)) if data.town is not None else []
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": ASKS}
    place, homes = "전국", all_
    if where:
        place = ", ".join(w[0] for w in where[:3])
        spots = {k for w in where for k in set(keys(data.town).loc[sorted(w[2])])}
        sides = {data.town.t.loc[min(w[2]), "시도"] for w in where if w[1] == "시도"}
        homes = [h for h in all_ if h["시도"] in sides or h["곳"] in spots]
        if any(w[1] == "동" for w in where):
            front += "동마다 나눈 자료가 아니라 구나 시 전체로 답합니다. "
    what = "청약"
    if re.search(r"무순위|줍줍|임의\s*공급|잔여", q):
        homes, what = [h for h in homes if h["갈래"] in ("남은 집", "임의공급")], "무순위 청약"
    elif "오피스텔" in q:
        homes, what = [h for h in homes if h["갈래"] == "오피스텔 등"], "오피스텔 청약"
    elif re.search(r"아파트", q):
        homes = [h for h in homes if h["갈래"] in ("아파트", "남은 집", "임의공급")]
    a, b, word = window(q, today)
    won = re.search(r"발표", q)
    if won:
        got = sorted((h for h in homes if h.get("발표") and h["발표"] >= a.isoformat() and (not b or h["발표"] <= b.isoformat())), key=lambda h: h["발표"])
    else:
        got = [h for h in homes if h["접수"][1] >= a.isoformat() and (not b or h["접수"][0] <= b.isoformat())]
    act = "당첨자를 발표하는" if won else "접수하는"
    at = "" if place == "전국" else f"{place}에서 "
    if not got:
        rest = [h for h in homes if h["접수"][0] > today.isoformat()] if b else []
        text = f"{at}{word + ' ' if word else '지금 접수하고 있거나 접수일이 정해져 '}{act if word else '올라와 있는'} {what}{'이' if what[-1] in '약' else ''} 없습니다. "
        text += f"그 뒤로 가장 빠른 것은 {rest[0]['이름']}({spot(rest[0])})이고, {span(*rest[0]['접수'], today)}에 접수합니다. " if rest else ""
        return {"됨": True, "답": (front + text).strip(), "읽은 뜻": f"{place} {what} 일정", "메모": memo, "줄": [], "그래프": [], "예시": ["전국 청약 일정 알려줘", *ASKS[1:]]}
    if not won:
        got = sorted(got, key=lambda x: (max(x["접수"][0], today.isoformat()), x["접수"][1]))
    h, t = got[0], main_type(got[0])
    now = [x for x in got if x["접수"][0] <= today.isoformat() <= x["접수"][1]]
    text = f"{at}{word + ' ' if word else ''}{act if word or won else '접수하고 있거나 곧 접수할'} {what}{'은' if what[-1] in '약' else ''} {len(got)}건입니다. "
    if not word and not won and now:
        text += f"{'' if len(got) == 1 else '모두 ' if len(now) == len(got) else f'이 가운데 {len(now)}건은 '}오늘도 접수합니다. "
    text += f"{'' if len(got) == 1 else '가장 먼저인 것은 ' if won else '가장 먼저 마감하는 것은 ' if h in now else '가장 먼저 접수하는 것은 '}{h['이름']}({spot(h)}, {KIND.get(h['갈래'], h['갈래'])} {h['집']:,}채)이고, " + (f"{day(h['발표'], today)}에 발표합니다. " if won else f"{span(*h['접수'], today)}에 접수합니다. ")
    if t and not h["임대"] and not won:
        text += f"전용 {wide(t)} 분양가는 가장 비싼 층이 {price(t[3])}입니다. "
    if len(got) > 1:
        text += f"그다음은 {', '.join(x['이름'] + '(' + (day(x['발표'], today) if won else span(*x['접수'], today)) + ')' for x in got[1:3])}입니다. "
    lines = _table(["이름", "곳", "갈래", "접수", "발표", "집 수", "분양가(전용면적)"], [(x["이름"], spot(x), KIND.get(x["갈래"], x["갈래"]), span(*x["접수"], today), day(x["발표"], today) if x.get("발표") else "-", f"{x['집']:,}채", f"{price(m[3])}({wide(m)})" if (m := main_type(x)) and not x["임대"] else "-") for x in got[:30]])
    return {"됨": True, "답": front + text + end, "읽은 뜻": f"{place} {what} 일정", "메모": [*memo, "분양가는 그 면적에서 가장 비싼 층의 값입니다."], "줄": lines, "그래프": [], "예시": [f"{h['이름']} 청약 언제야?", *ASKS[1:]]}
