"""「강원도 자연휴양림 어디 있어?」 「가평에 캠핑되는 휴양림」 「부평에서 가까운 휴양림」 「춘천숲자연휴양림 입장료 얼마야?」에 답한다.

값은 facts/visit.py가 이레에 한 번 받는 전국 표준데이터(ask/culture.json의 「휴양림」)에서만 가져온다. 방이 비었는지, 방값이 얼마인지, 언제 쉬는지는 자료에 없어 말하지 않는다.
맞는 질문이 아니면 None을 돌려준다.
"""

import re

from .facts import dongs, km as gap
from .money import _bar, _no, _table
from .visit import CULTURE, PERIOD, SPOTS, WAIT, held, inside, josa, spot

CREDIT = "전국휴양림표준데이터(지방자치단체, 산림청)"
ASKS = ["강원도 자연휴양림 어디 있어?", "가평에서 가까운 휴양림은?", "캠핑되는 자연휴양림 충남", "무료로 들어가는 휴양림 경기"]
WORD = r"(?:자연\s*)?휴양림"
CAMP = r"캠핑|야영|글램핑|카라반|텐트"
HAS = {CAMP: ("야영장이 있는", r"캠핑|야영|글램핑|카라반|데크"), r"썰매": ("썰매장이 있는", r"(?<!물)썰매"), r"물\s*놀이|수영|계곡": ("물놀이장이 있는", r"물놀이|수영"), r"트리\s*하우스": ("트리하우스가 있는", r"트리하우스"), r"숙소|숙박|자고|1박|묵을|묵고|잘\s*수|방\s*있": ("묵을 수 있는", None)}
NOT = r"집값|아파트|전세|월세|전기|날씨|기온|추[워운울]|춥|더[워운울]|덥|(?<![가-힣])[비눈]\s*[와오올]|미세|붐[비볐빈벼]|혼잡|주차|인구|예산|취업"
CHECK = "예약과 방값, 쉬는 날은 자료에 없으니 가기 전에 전화로 확인해 보세요. "


def km(v):
    return f"{v:.0f}km" if v >= 10 else f"{v:.1f}km"


def fee(r):
    return "모름" if r[3] is None else f"{r[3]:,}원" if r[3] else "무료"


def rows_(rs, far):
    return _table(["휴양림", "어디", *(["거리"] if far else []), "어른 입장료", "갖춘 것", "전화"], [(r[0], r[1], *([km(far[id(r)])] if far else []), fee(r), r[5] or "-", r[6] or "-") for r in rs[:40]])


def out(text, read, day, lines=(), charts=(), asks=ASKS):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": [f"출처: {CREDIT}", f"{day}에 받은 자료입니다."], "줄": list(lines), "그래프": list(charts), "예시": asks}


def reply(q, data):
    camp = not re.search(WORD, q) and re.search(r"(?:캠핑|야영|글램핑)\s*(?:장|할\s*(?:만\s*한\s*)?(?:곳|데)|하기\s*좋은)", q)
    if not (re.search(WORD, q) or camp) or re.search(NOT, q) or data.town is None or data.live is None:
        return None
    if camp and not re.search(r"어디|있|추천|많|알려|몇|가까|좋|할\s*만|곳|데", q):
        return None
    sheet = data.live.get(CULTURE)
    if not sheet or not sheet.get("휴양림"):
        return _no("휴양림 " + WAIT) | {"예시": ASKS}
    all_, day = sheet["휴양림"], sheet["날"]
    asks = [x for x in ASKS if x != q][:3]
    front = "캠핑장만 따로 모은 자료는 없어 야영장이 있는 자연휴양림으로 답합니다. " if camp else "예약은 대부분 숲나들e(foresttrip.go.kr)에서 받습니다. " if re.search(r"예약|예매", q) else ""
    # 이름으로 물은 한 곳
    said = [re.sub(r"\s", "", w) for w in re.findall(r"([가-힣]{2,}?)\s*(?:자연\s*)?휴양림", q)]
    core = lambda r: re.sub(r"\s|자연휴양림|휴양림", "", r[0])  # noqa: E731
    where = spot(re.sub(WORD, " ", q), data)
    hit = [r for r in all_ if core(r) in said and len(core(r)) > 1]
    if len(hit) > 1 and where:
        hit = [r for r in hit if held(r[1], inside(data.town, where), where[1])] or hit
    if hit and not (where and re.search(r"어디|가까|추천|많", q) and not re.search(rf"{re.escape(said[-1])}\s*{WORD}(?:은|는|이|가)?\s*어디", q)):
        r = hit[0]
        text = f"{josa(r[0], '은', '는')} {r[1]}에 있습니다. " + ("어른 입장료는 자료로 알 수 없습니다. " if r[3] is None else f"어른 입장료는 {r[3]:,}원입니다. " if r[3] else "입장료는 무료로 올라 있습니다. ")
        text += "묵을 수 있는 곳입니다. " if r[4] else "묵을 수는 없는 곳으로 올라 있습니다. "
        text += f"갖춘 것은 {r[5].removesuffix(' 등')}입니다. " if r[5] else ""
        text += (f"전화는 {r[6]}입니다. " if r[6] else "") + (f"같은 이름이 {', '.join(x[1] for x in hit[1:])}에도 있습니다. " if len(hit) > 1 else "")
        return out(text + CHECK, r[0], day, rows_(hit, {}), asks=asks)
    if where is None:
        return _no("같은 이름의 구가 여러 도시에 있습니다. 도시 이름을 함께 적어 주세요.") | {"예시": asks}
    rows, adj = list(all_), []
    for pat, (name, has) in HAS.items():
        if re.search(pat, q):
            rows = [r for r in rows if (re.search(has, r[5]) if has else r[4])]
            adj.append(name)
    if re.search(r"무료|공짜|입장료\s*(?:없|안)", q):
        rows, adj = [r for r in rows if r[3] == 0], [*adj, "입장료가 무료인"]
    noun = " ".join([*adj, "자연휴양림"])
    label = where[0] if where else "전국"
    if not where and re.search(r"많", q) or not where and len(rows) > 12:
        n = {}
        for r in rows:
            n[r[1].split()[0]] = n.get(r[1].split()[0], 0) + 1
        top = sorted(n.items(), key=lambda x: (-x[1], x[0]))
        text = f"{front}전국에 {josa(noun, '이', '가')} {len(rows)}곳 있습니다. 가장 많은 곳은 {top[0][0]}({top[0][1]}곳)이고, 그다음은 {', '.join(f'{k}({v}곳)' for k, v in top[1:4])}입니다. 시나 군 이름을 넣어 물어보시면 가까운 곳부터 알려 드립니다. "
        return out(text, f"전국의 {noun}", day, rows_(sorted(rows, key=lambda r: r[1]), {}), [_bar(f"시도마다 {noun}", "곳", top)], asks)
    if not rows:
        return out(f"{front}{josa(noun, '은', '는')} 자료에 없습니다. ", noun, day, asks=asks)
    far, mine = {}, rows
    if where:
        in_ = inside(data.town, where)
        mine = [r for r in rows if held(r[1], in_, where[1])]
        spots = data.live.get(SPOTS)
        at = dongs(data.town, where[2], spots["동"]["곳"]) if spots and (where[1] != "시도" or not mine) else []
        if len(at):
            c = (float(at["경도"].astype(float).median()), float(at["위도"].astype(float).median()))
            far = {id(r): float(gap(c, (r[7], r[8]))) for r in rows if r[7]}
    if far:  # 시와 군, 동은 그 안에 없는 일이 많아 가까운 곳부터 말한다. 시도는 하나도 없을 때만
        at_ = lambda r: "" if r in mine else f"{r[1]}, "  # noqa: E731
        near = sorted((r for r in rows if id(r) in far), key=lambda r: far[id(r)])[:10]
        text = f"{front}{label} 안에는 {josa(noun, '이', '가')} {f'{len(mine)}곳 있습니다' if mine else '없습니다'}. {label.split(' ', 1)[-1]} 한가운데에서 가장 가까운 곳은 {near[0][0]}({at_(near[0])}{km(far[id(near[0])])})입니다. "
        text += f"그다음은 {', '.join(f'{r[0]}({at_(r)}{km(far[id(r)])})' for r in near[1:4])}입니다. " if len(near) > 1 else ""
        return out(text + "거리는 지도 위에서 곧게 잰 것이라 찻길은 더 깁니다. " + CHECK, f"{label}에서 가까운 {noun}", day, rows_(near, far), asks=asks)
    if not mine:
        return out(f"{front}{label}에는 {josa(noun, '이', '가')} 없습니다. ", f"{label}의 {noun}", day, asks=asks)
    free = sum(r[3] == 0 for r in mine)
    camps = sum(bool(re.search(HAS[CAMP][1], r[5])) for r in mine)
    text = f"{front}{label}에는 {josa(noun, '이', '가')} {len(mine)}곳 있습니다. {', '.join(f'{r[0]}({r[1].split()[-1]})' for r in mine[:5])}{' 등' if len(mine) > 5 else ''}입니다. "
    text += " ".join(x for x in (f"입장료가 무료인 곳은 {free}곳입니다." if free and "무료" not in noun else "", f"야영장이 있는 곳은 {camps}곳입니다." if camps and "야영장" not in noun else "") if x) + " "
    return out(text + CHECK, f"{label}의 {noun}", day, rows_(mine, {}), asks=asks)

