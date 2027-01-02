"""「내일 김포 추워?」 「분당 비 와?」 「전주 덕진구 눈 와?」 — 기상청 지점이 없는 시와 군, 그리고 구와 동의 날씨.

하루를 통째로 재는 지점(종관기상관측)은 97곳뿐이라 시와 군 여든 곳쯤에는 없다. 가장 가까운 지점의 이름으로 바꾸어 다시 묻고, 바꿨다고 밝힌다.
ask는 질문 하나를 처음부터 끝까지 답하는 함수(web.reply)다.
"""

import re

from . import spots
from .live import BUSY, CALM
from .spots import AFTER, short
from .town import SHOP

# 지점 이름: 그 지점이 가장 가까운 시와 군. 동마다의 인구로 무게를 준 한가운데에서 지점까지의 곧은 거리로 골랐다(2026-12-29).
# 산 위나 섬에 있어 둘레와 날씨가 다른 지점(대관령 · 추풍령 · 백령도 · 흑산도 · 울릉도)은 뺐다
CLOSE = {
    "서울": "광명 구리 남양주 하남", "인천": "부천 시흥", "수원": "과천 군포 성남 안산 안양 오산 용인 의왕 화성", "파주": "고양 김포", "동두천": "양주 연천 의정부 포천", "이천": "여주", "천안": "안성 평택 아산", "춘천": "가평 화천",
    "속초": "양양", "동해": "삼척", "인제": "양구", "정선": "평창", "원주": "횡성", "충주": "괴산 음성", "제천": "단양", "금산": "영동 무주", "보은": "옥천", "청주": "증평 진천", "대전": "계룡", "세종": "공주", "부여": "논산 청양",
    "서산": "당진 태안", "군산": "서천", "홍성": "예산", "전주": "김제 완주 익산", "장수": "진안", "순창": "곡성", "남원": "구례", "광주": "나주 담양 장성 화순", "목포": "무안 신안 영암", "영광": "함평", "진주": "사천", "밀양": "창녕 청도",
    "광양": "하동", "창원": "함안", "대구": "경산", "합천": "고령", "구미": "김천 성주 칠곡", "청송": "영양", "문경": "예천", "의성": "군위",
}
NEAR = {name: at for at, names in CLOSE.items() for name in names.split()} | {"강원 고성": "속초", "경남 고성": "통영", "경기 광주": "이천"}
METRO = ("서울", "인천", "부산", "대구", "광주", "대전", "울산", "세종")  # 구와 군을 시 하나로 묶어 답하는 곳
SKY = r"(?<![가-힣])(?:비|눈)(?:가|이|는|은|도|나)?\s*(?:많이\s*|좀\s*|안\s*)?(?:와|오|올|온|왔|내|쌓|소식|예보)|우산(?!동)|추[워운울웠]|춥|더[워운울웠]|덥|따뜻|따듯|쌀쌀|기온|온도|날씨|몇\s*도(?!시)|영하|강수|(?<![가-힣])안개|(?<![가-힣])(?:장마|(?:강)?바람)|풍속|습도|(?<![가-힣])습[해하한]|건조(?!기)|체감|미끄|미끌|빙판|(?<![가-힣])(?:출근|퇴근|등교|하교)?\s*길(?:이|은|도)?\s*(?:꽁꽁\s*|다\s*|안\s*)?얼"
BUDGET = r"예산(?!군|\s*(?:(?:오늘|내일|모레|어제|주말|이번\s*주|지금)(?:에|은|도)?\s*)*(?:날씨|기온|추[워운울웠]|춥|더[워운울웠]|덥|몇\s*도|비\s|눈\s|바람))"  # 충남 예산의 날씨는 나라의 예산이 아니다
GO = r"관광지|명소|볼\s*거리|(?:가\s*볼|갈)\s*(?:만\s*한\s*)?(?:곳|데)(?![^?]*날씨\s*(?:어때|알려))"  # 갈 곳을 함께 물은 것은 trip.py가 답한다
OTHER = rf"전기|전력|수요(?!일)|SMP|smp|도매|발전|집값|아파트|빌라|오피스텔|전세|월세|매매|비싸|비싼|미세|먼지|공기|(?<!처)인구|충전|주차|도서관|응급|기름|휘발유|경유|{BUDGET}|출생|태어|장사|매출|{SHOP}|{BUSY}|{CALM}"
SIDE = r"(?:(?:경기|강원|충북|충남|전북|전남|경북|경남|충청[남북]|전라[남북]|경상[남북])(?:특별자치)?도?\s+)?"
ISLE = ("여의", "영종", "대부", "무의", "용유")  # 끝의 「도」가 조사가 아니라 이름의 한 글자인 곳
JOSA = r"(?:이야|야|인데|이에요|예요|에서는|에서|에는|에|은|는|이|가|의|도|으로|로|쪽|이랑|랑|하고|와|과)?"


def _side(q):
    """「강원도 고성」 「경남고성」 「경기도 광주시」를 표의 이름으로."""
    return re.sub(r"(강원|경남|경상남|경기)(?:특별자치)?도?\s*(고성|광주)(?=[시군]?(?:\s|[은는이가의에도]|[?.!,]|$))", lambda m: m[0] if (k := f"{m[1].replace('경상남', '경남')} {m[2]}") not in NEAR else k, q)


WITHIN = {long: spots.DO[to] for long, to in spots.LONG.items()} | {k: v for k, v in spots.DO.items() if k not in ("서울 근교", "수도권")}  # 「경상남도」도 「경남」과 같게
WITHIN |= {f"{k}도": WITHIN[k] for k in ("경남", "경북", "충남", "충북", "전남", "전북") if k in WITHIN} | {"제주": WITHIN["제주도"], "전남광주": f"광주 {WITHIN['전남']}", "전남광주통합특별시": f"광주 {WITHIN['전남']}", "인천": "강화 백령도", "대구": "군위", "부산": "기장"}
SKIES = r"안개|맑[아은을음네]|흐[려린릴림]|구름|일교차|해돋이|일출|일몰|해\s*(?:뜨|뜰|떠|지는|져)|별\s*보"


def drop_side(q):
    """「강원 속초 추워?」 「경기도 파주 내일 비 와?」의 도 이름을 뗀다. 그대로 두면 강원과 속초를 견주라는 말로 읽는다. 「경기랑 파주」처럼 이음말이 있거나 두 곳을 견주자고 한 말은 그대로 둔다."""
    if not re.search(rf"{SKY}|{SKIES}", q) or re.search(OTHER, q):
        return q
    for m in re.finditer(rf"(?<![가-힣])({'|'.join(sorted(WITHIN, key=len, reverse=True))})\s+([가-힣]+)", q):
        name = next((n for w in WITHIN[m[1]].split() for n in (short(w), w) if re.match(rf"{short(w)}(?:시|군)?{AFTER}", q[m.start(2):])), "")
        if name and not (re.search(r"비교|어디|어느|차이|둘\s*중", q) and not re.match(rf"{short(name)}(?:시|군)?(?:이랑|랑|하고|과|와)", m[2])):
            return drop_side(q[:m.start()] + q[m.start(2):])
    return q


def city(town, rows, have):
    """그 동네가 든 시나 군(「성남」). 광역시면 그 이름."""
    r = town.t.loc[min(rows)]
    side, gu = r["시도"], r["시군구"]
    side = side if side != "전남광주" else "광주" if gu.endswith("구") else "전남"
    own = short(gu.split()[0]) if gu else side
    if side in METRO and own not in NEAR and own not in have:
        return side
    return {"고성": f"{side} 고성", "광주": "경기 광주"}.get(own, own)


def find(q, data):
    """([(질문 속의 말, 부르는 이름, 지점, 그 자리를 비울지, 다른 도시의 지점인지)], 여러 도시에 있어 어디인지 모르는 이름). 지점이 있는 시와 군은 넣지 않는다."""
    town, have = data.town, {short(n) for n in data.spots.index.get_level_values(1).unique()}
    out, rest, lost = [], q, ""
    for m in re.finditer(rf"(?<![가-힣]){SIDE}({'|'.join(sorted(NEAR, key=len, reverse=True))})(?:시|군)?{AFTER}", q):
        out.append((m[0], m[1], NEAR[m[1]], False, True))
        rest = rest.replace(m[0], " ", 1)
    if re.search(rf"(?<![가-힣])고성군?{AFTER}", rest):
        return [], "고성"
    inside = {x[1] for x in out}
    for word in re.findall(r"[가-힣]+\d?[가-힣]*", re.sub(r"(?:우산(?!동)|장마)\S*", " ", rest)) if town is not None else []:  # 광주에 우산동, 창녕에 장마면이 있다
        name = next((word[:n] for n in range(len(word), 1, -1) if word[:n] in town.at and re.fullmatch(JOSA, word[n:])), "")
        got = town.at.get(name, [])
        if not got or short(name) in have or f"{name}도" in have and word.startswith(f"{name}도") or any(c[0] == "시도" for c in got):
            continue
        got = [c for c in got if c[0] == "시군구"] or got
        near = {city(town, c[1], have) for c in got}
        spoken = {k for k in have | set(METRO) if re.search(rf"(?<![가-힣]){k}", rest.replace(name, " ", 1))}  # 「부산진구」의 부산은 도시를 따로 말한 것이 아니다
        said = near & (inside | spoken) or spoken & set(METRO) if re.search(r"[구군동읍면]$", name) else near & (inside | spoken)  # 「인천 중구」는 이제 없는 구지만 인천으로 읽는다
        if len(near) > 1 and not said and re.search(r"[구군동읍면]$", name):  # 「중구」는 어디인지 알 수 없다
            lost = lost or name
            continue
        at = min(said) if said else city(town, max(got, key=lambda c: town.total(c[1], ["인구"]) or 0)[1], have)
        if (to := NEAR.get(at, at)) in have:
            called = f"{name}도" if name in ISLE and word.startswith(f"{name}도") else name  # 「여의도 몇 도야」를 「여의에는」이라 하던 것
            out.append((called, called, to, bool(said), to != at))  # 그 도시의 이름을 이미 말했으면 구와 동은 떼기만 한다
    return out, lost


def _all(town):
    """「부산 중구」처럼 시도와 시군구를 함께 적은 이름들."""
    return set(town.t["시도"] + " " + town.t["시군구"]) if town is not None else set()


def tail(w, yes, no):
    return yes if (ord(w[-1]) - 0xAC00) % 28 else no


SIGHT = r"(?:[가-힣]*(?:마을|공원|호수|저수지|계곡|휴양림|수목원|식물원|동물원|캠핑장|야영장|펜션|스키장|리조트|골프장|랜드|월드|유원지|관광지|산성|폭포|온천|출렁다리|축제|시장|타워|터미널))"


def sight(q, data, ask):
    """「전주 한옥마을 토요일 날씨」. 명소의 날씨는 따로 없으므로 그 도시의 값으로 답하고 밝힌다."""
    m = re.search(rf"(?<![가-힣])({SIGHT}){JOSA}(?=\s|$|[?.!,])", q)
    have = {short(n) for n in data.spots.index.get_level_values(1).unique()} | set(NEAR)
    if not m or not re.search(rf"(?<![가-힣])(?:{'|'.join(sorted(have, key=len, reverse=True))})(?:시|군|도)?{AFTER}", rest := " ".join((q[:m.start()] + " " + q[m.end():]).split())):
        return None
    r = ask(rest)
    front = f"{m[1]}만 따로 잰 날씨는 없어 그 도시의 값으로 답합니다. "
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()} if r["됨"] else None


def reply(q, data, ask):
    if not len(getattr(data, "spots", ())) or not re.search(SKY, q) or re.search(OTHER, q) or re.search(GO, q):
        return None
    asked, q = q, re.sub(r"(?<![가-힣])(울릉|백령|흑산)(?!도)[군읍면]?", r"\1도", _side(q))
    got, lost = find(q, data)
    if lost == "고성":
        return {"됨": False, "답": "고성은 강원과 경남에 있어 어느 곳인지 알 수 없습니다. 도 이름을 함께 적어 주세요.", "예시": ["내일 강원 고성 추워?", "내일 경남 고성 추워?"]}
    if not got and not lost:
        return sight(q, data, ask) or (ask(q) if q != asked else None)
    if not got:
        return {"됨": False, "답": f"{lost}{tail(lost, '은', '는')} 여러 도시에 있어 어느 곳인지 알 수 없습니다. 시나 도 이름을 함께 적어 주세요.", "예시": [f"내일 {x} {lost} 추워?" for x in ("부산", "인천") if f"{x} {lost}" in _all(data.town)] or ["내일 서울 추워?"]}
    new, by = q, {}
    for word, name, to, drop, far in got:
        new = re.sub(rf"\s*{word}{JOSA}(?=\s|$|[?.!,])", " ", new, count=1) if drop else new.replace(word, to, 1)
        names, _ = by.setdefault(to, ([], far))
        if drop and names:  # 「화성 동탄」
            names[-1] += f" {name}"
        else:
            names.append(name)
    whole = [n for to, (names, _) in by.items() for n in names]
    same = next((to for to in by if len(re.findall(rf"(?<![가-힣]){to}(?!역|동)", new)) > 1), "")
    if same:  # 「김포랑 파주 어디가 추워」는 같은 지점을 보게 된다
        a, b = (by[same][0] + [same])[:2]
        return {"됨": False, "답": f"{a}{tail(a, '과', '와')} {b}{tail(b, '은', '는')} 가장 가까운 기상청 관측 지점이 {same} 한 곳으로 같아서 서로 비교하지 못합니다.", "예시": [f"내일 {whole[0]} 추워?"]}
    r = ask(" ".join(new.split()))
    if not r["됨"]:
        return None
    front = "".join(f"{', '.join(names)}에는 기상청 관측 지점이 없어 {'가장 가까운 ' if far else ''}{to} 값으로 답합니다. " for to, (names, far) in by.items())
    return r | {"답": front + r["답"], "알림": (front + r["알림"]).strip()}
