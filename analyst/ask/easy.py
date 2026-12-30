"""답을 처음 보는 사람이 읽기 쉽게 나눈다: 알림(못 넣은 말) → 한줄(결론) → 본문 → 풀이(낯선 말) → 출처 → 이어서 물을 것.

문장을 새로 쓰지 않는다. 답의 첫 문장이 결론이 되도록 narrator · money가 쓰고, 여기서는 자르기만 한다.
"""

import re

SENTENCE = re.compile(r"(?:(?<=[다요]\.)|(?<=\)\.))\s+")  # 「가장 쌉니다(98.26원/kWh).」처럼 괄호로 끝나는 문장도 자른다
NOTICE = re.compile(r"답에 넣지 못했습니다\.$|^앞으로 오를지|답합니다\.$")  # left.lead · money.NOT_AHEAD · money.HERE_NOTE의 문장


def oclock(h, m=0):
    """「오전 7시 5분」 「낮 12시 30분」 「0시 21분」. 자정을 「오전 12시」라고 하면 낮으로도 읽힌다. index.html과 site/view.js의 clock도 같다."""
    return f"{'' if h == 0 else '오전 ' if h < 12 else '낮 ' if h == 12 else '오후 '}{h % 12 or h}시" + (f" {m}분" if m else "")


WORDS = [  # (답에 이 말이 있으면, 이렇게 푼다)
    (r"\dMW", "MW는 한순간에 전기를 얼마나 쓰고 있는지 나타내는 단위입니다. 1MW는 1,000W 전열기 1,000대를 한꺼번에 켠 것과 같습니다."),
    (r"SMP", "도매가격(SMP)은 발전소가 전기를 팔 때 받는 값입니다. 집에서 내는 전기요금과는 다릅니다."),
    (r"원/kWh", "1kWh는 1,000W 전열기를 한 시간 켜 두면 쓰는 전기의 양입니다."),
    (r"상관계수", "상관계수는 두 값이 얼마나 함께 움직이는지 보여 줍니다. 1이나 -1에 가까울수록 관계가 뚜렷하고, 0에 가까우면 거의 없습니다."),
    (r"최대 z", "z는 평소 오르내리던 폭의 몇 배만큼 벗어났는지를 나타냅니다."),
]
SOURCE = {"가격": "한국전력거래소", "가격예측": "직접 만든 모델, 한국전력거래소", "예측": "직접 만든 모델, 한국전력거래소",
          "며칠예측": "직접 만든 모델", "날씨관계": "한국전력거래소, 기상청", "이상": "한국전력거래소, 기상청"}
POWER_ASKS = ["오늘 전기 얼마나 쓰고 있어?", "내일 전기 얼마나 쓸까?", "내일 도매가격 예측은?"]
HOME_ASKS = ["인천 집값 요즘 어때?", "집을 샀으면 전세보다 나았어?"]
PLACE_ASKS = ["어제 서울 날씨 어땠어?", "어제 제일 추운 곳은 어디야?", "이번 달 부산 비 왔어?"]
TOWN_ASKS = ["송도에 사람 얼마나 살아?", "인천에서 카페가 제일 많은 동은?", "강남구에 일하는 사람이 몇 명이야?"]
STOCK_ASKS = ["코스피 요즘 어때?", "코스닥 요즘 어때?"]
LIVE_ASKS = ["지금 홍대 붐벼?", "지금 서울에서 제일 붐비는 곳은?", "송도에 빈 충전기 있어?", "지금 미세먼지 어때?", "수원에 빈 주차장 있어?", "인천공항 출국장 지금 얼마나 기다려?", "여의도에 자전거 남아 있어?", "성남 도서관에 자리 있어?", "인천공항 주차장 자리 있어?", "강남역은 언제 한산해?", "내일 서울 미세먼지 어때?", "한강공원 중에 한산한 곳은?", "지금 기상특보 있어?", "오늘 자외선 지수 어때?"]

NEXT = [  # 지금 값을 답한 뒤 권할 것. (출처, 질문들). 미세먼지를 물은 사람에게 붐비는 곳이나 충전기를 권하지 않는다
    (r"에어코리아|대기질|해양대기청", ["지금 미세먼지 어때?", "내일 서울 미세먼지 어때?", "미세먼지가 가장 심한 지역은?", "부평구 공기 좋아졌어?"]),
    (r"기상특보|태풍정보|생활기상지수|꽃가루", ["지금 기상특보 있어?", "오늘 자외선 지수 어때?", "내일 비 와?"]),
    (r"출국장|공항", ["인천공항 출국장 지금 얼마나 기다려?", "인천공항 주차장 자리 있어?"]),
    (r"충전소|주차정보|공영자전거", ["송도에 빈 충전기 있어?", "수원에 빈 주차장 있어?", "여의도에 자전거 남아 있어?"]),
    (r"열람실|민원실", ["성남 도서관에 자리 있어?", "민원실 어디가 제일 붐벼?"]),
    (r"도시데이터", ["지금 서울에서 제일 붐비는 곳은?", "지금 홍대 붐벼?", "강남역은 언제 한산해?", "한강공원 중에 한산한 곳은?"])]


def next_asks(r):
    """지금 값의 답에 이어서 물을 것. 그 답과 같은 분야의 것만."""
    say = " ".join(m for m in r["메모"] if m.startswith("출처: ")) + (" 공항" if "공항" in r["읽은 뜻"] else "")
    return next((asks for pat, asks in sorted(NEXT, key=lambda x: "공항" not in x[0]) if re.search(pat, say)), LIVE_ASKS)


def record(demand):
    """모아 둔 자료에서 가장 많이 쓴 때. MW가 큰지 작은지 가늠하게 한다."""
    s = demand.dropna()
    return f" 지금까지 모은 자료에서 전국이 전기를 가장 많이 쓴 때는 {s.idxmax():%Y-%m-%d %H}시, {s.max():,.0f}MW입니다." if len(s) else ""


def glossary(text, demand=None):
    out = [say for pat, say in WORDS if re.search(pat, text)]
    if out and demand is not None and re.search(WORDS[0][0], text):
        top = record(demand)
        out[0] += top if top.split(", ")[-1].split("입니다")[0] not in text else ""
    return out


def split(text):
    """(알림, 한줄, 본문의 문장들)."""
    parts = SENTENCE.split(text.strip())
    n = 0
    while n < len(parts) - 1 and NOTICE.search(parts[n]):
        n += 1
    return " ".join(parts[:n]), parts[n], parts[n + 1:]


def suggest(question):
    """답하지 못했을 때 눌러 볼 질문."""
    if re.search(r"붐[비벼볐빌빕빈빔]|혼잡|한산|북적|인파|충전", question):
        return LIVE_ASKS[:3]
    if re.search(r"인구|주민|가게|상가|상권|일자리|직장|카페|식당|음식점|사는\s*사람|찾지 못", question):
        return TOWN_ASKS
    if re.search(r"집|아파트|부동산|전세|월세|땅|동네", question):
        return HOME_ASKS
    if re.search(r"주식|주가|종목|증시|코인|투자", question):
        return STOCK_ASKS
    if re.search(r"날씨|기온|추[워운웠울]|더[워운웠울]|비가|눈이", question):
        return ["어제 날씨 어땠어?", "추운 날 전기를 더 써?"]
    return [POWER_ASKS[0], HOME_ASKS[0], TOWN_ASKS[0]]


def finish(r, question, kinds=(), demand=None):
    """답(dict)에 읽기 쉽게 나눈 칸을 더한다. 원래 칸은 그대로 둔다."""
    if not r["됨"]:
        return r | {"예시": [q for q in r.get("예시") or suggest(question) if q != question]}
    notice, head, body = split(r["답"])
    source = ", ".join(dict.fromkeys(x for k in kinds for x in SOURCE.get(k, "한국전력거래소").split(", ")))
    same = lambda q: re.sub(r"[\s?.!,]", "", q)  # noqa: E731
    r = r | {"예시": [q for q in r["예시"] if same(q) != same(question)]} if r.get("예시") else r  # 방금 물은 것을 다시 권하지 않는다
    source = source or next((m[4:] for m in r["메모"] if m.startswith("출처: ")), "")
    return {"풀이": glossary(r["답"], demand)} | r | {"알림": notice, "한줄": head, "본문": body, "출처": source,
                                                "메모": [m for m in r["메모"] if not m.startswith("출처: ")]}
