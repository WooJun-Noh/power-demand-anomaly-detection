"""분석으로 가기 전에 답할 것: 인사와 쓰는 법, 낱말 뜻, 지난 날씨. 아니면 None을 돌려준다."""

import re

from . import words
from .easy import HOME_ASKS, POWER_ASKS, STOCK_ASKS

HELLO = r"(?:안녕\S*|하이|헬로우?|hi|hello|반가\S*|도움말|사용법|help|처음\s*(?:왔|이)\S*|테스트|뭐\s*하는\s*(?:곳|데|사이트|거)\S*)"
CAN = r"(?:여기|여긴|여기서|여기선|너|넌|너는|이거|이건)?\s*(?:뭐|뭘|무엇을?|무슨|어떤|어떻게)\s*(?:(?:것|거|걸|질문)을?\s*)?(?:물어|물을|질문|할\s*수|답할|해\s*줄|알려\s*줄|써|쓰는)[^전]*"
TERMS = [  # (낱말, 뜻, 이어서 물을 것)
    (r"SMP|도매\s*가격|계통\s*한계\s*가격", "도매가격(SMP)은 발전소가 전기를 팔 때 받는 값입니다. 시간마다 달라지고, 집에서 내는 전기요금과는 다릅니다. 여기서는 제주를 뺀 육지 값을 씁니다.",
     ["내일 도매가격 예측은?", "작년과 올해 1월 도매가격 비교"]),
    (r"MW|메가\s*와트", "MW(메가와트)는 전기를 한순간에 얼마나 세게 쓰는지 나타내는 단위입니다. 1MW는 1,000W 전열기 1,000대를 한꺼번에 켠 세기입니다.", POWER_ASKS[:2]),
    (r"k[Ww]h|킬로와트시", "kWh(킬로와트시)는 전기를 쓴 양입니다. 1,000W 전열기를 한 시간 켜면 1kWh입니다. 전기요금 고지서의 사용량이 이 단위입니다.", ["내일 도매가격 예측은?"]),
    (r"전력\s*수요|수요", "전력수요는 그 시각에 전국에서 쓰고 있는 전기의 크기입니다. 여기서는 한국전력거래소가 내는 5분 값을 한 시간씩 평균해 씁니다.", POWER_ASKS[:2]),
    (r"발전원", "발전원은 전기를 만드는 방법입니다. 여기서는 원자력, 유연탄, 국내탄, 가스, 유류, 수력, 양수, 신재생, 태양광 아홉 가지로 나눕니다.", ["어제 원자력 비중은?"]),
    (r"전세가율", "전세가율은 전세금이 집값의 몇 퍼센트인지입니다. 전세가율이 70%면 1억 원짜리 집의 전세금이 7,000만 원이라는 뜻입니다.", HOME_ASKS),
    (r"코스피\s*200", "코스피 200은 유가증권시장의 대표 종목 200개로 만든 주가지수입니다.", STOCK_ASKS),
    (r"코스피", "코스피는 유가증권시장에 오른 회사들의 주가를 하나로 묶어 나타낸 지수입니다.", STOCK_ASKS),
    (r"코스닥", "코스닥은 코스닥시장에 오른 회사들의 주가를 하나로 묶어 나타낸 지수입니다.", STOCK_ASKS),
]
MEAN = r"\s*(?:이라는\s*게|라는\s*게|이란|란|이|가|은|는|의)?\s*(?:뭐|뭔|무슨\s*(?:뜻|말)|무엇|뜻|의미)(?!\s*때문)[가-힣\s]*[?.!~]*"
WEATHER = r"날씨|기온|온도|추[워운웠울]|춥|더[워운웠울]|덥|일조|햇[빛볕]"
OTHER = r"전기|전력|수요|사용|소비|쓰|쓴|썼|써|쓸|피크|부하|관계|상관|영향|가격|SMP|smp|발전|예측|태양광|비교|보다|평소"
AHEAD = r"내일|낼|모레|글피|다음|이번\s*주말|앞으로|예보|[추더]울까|올까|(?:추워|더워)질"
NO_FORECAST = "날씨 예보는 모으지 않습니다. 지나간 날의 평균기온과 햇빛이 난 시간만 있습니다."


def _ok(text, read, asks=(), **more):
    return {"됨": True, "답": text, "읽은 뜻": read, "메모": [], "줄": [], "그래프": [], "예시": list(asks)} | more


def weather(question, data, today):
    """지난 날씨. 전기와 엮은 질문이면 None."""
    from .planner import _periods, cannot
    if not re.search(WEATHER, question) or re.search(OTHER, question):
        return None
    if re.search(AHEAD, question):
        return {"됨": False, "답": NO_FORECAST}
    w = data.weather.dropna(subset=["기온"])
    if w.empty:
        return None
    hours = w["기온"].copy()
    q = words.plain(question, today, hours, hours)
    if cannot(q):
        return None
    last = w.index.max().date()
    try:
        ps = _periods(q, today, last)
    except ValueError:
        return None
    if len(ps) > 1:
        return None
    a, b = ps[0] if ps else (last, last)
    d = w[str(a):str(b)]
    if d.empty:
        return {"됨": False, "답": f"그날의 날씨는 아직 없습니다. 가장 최근은 {last.month}월 {last.day}일입니다."}
    read = f"날씨 {a}" + (f"~{b}" if a != b else "")
    credit = {"메모": ["출처: 기상청 종관기상관측(ASOS), 전국 97개 지점 평균"]}
    if len(d) == 1:
        r = d.iloc[0]
        sun = "" if r["일조"] != r["일조"] else f" 햇빛이 난 시간은 {r['일조']:.1f}시간입니다."
        return _ok(f"{d.index[0]:%Y-%m-%d} 전국 평균기온은 {r['기온']:.1f}°C였습니다.{sun}", read, ["추운 날 전기를 더 써?"], **credit)
    cold, hot = d["기온"].idxmin(), d["기온"].idxmax()
    few = f" 이 기간 {(b - a).days + 1}일 가운데 자료가 있는 {len(d)}일만 본 값입니다." if len(d) < (b - a).days + 1 else ""
    ends = [f"가장 추웠던 날은 {cold:%Y-%m-%d}({d['기온'].min():.1f}°C)입니다.", f"가장 더웠던 날은 {hot:%Y-%m-%d}({d['기온'].max():.1f}°C)입니다."]
    mean = f"{a}~{b} 전국 평균기온은 {d['기온'].mean():.1f}°C였습니다."
    if re.search(words.MOST, question):
        if re.search(r"더[워운웠울]|덥|높|최고", question):
            ends.reverse()
        text = f"{ends[0]} {mean}"
    else:
        text = f"{mean} {ends[0]} {ends[1]}"
    chart = {"꼴": "선", "제목": "하루 평균기온", "단위": "°C", "x": [f"{t:%Y-%m-%d}" for t in d.index], "값": [{"이름": "기온", "y": [round(float(v), 1) for v in d["기온"]]}]}
    return _ok(text + few, read, ["추운 날 전기를 더 써?"], 그래프=[chart], **credit)


def reply(question, data, today):
    q = question.strip()
    if re.fullmatch(rf"(?:{HELLO}|{CAN})[\s?.!~]*", q, re.I):
        return _ok("전기, 집값, 주가를 물어보실 수 있습니다. 모아 둔 공공데이터로 계산해 답하고, 자료에 없는 것은 없다고 말합니다. 아래 질문을 눌러 보십시오.",
                   "쓰는 법", [POWER_ASKS[0], HOME_ASKS[0], STOCK_ASKS[0]])
    for name, text, asks in TERMS:
        if re.fullmatch(rf"(?:{name}){MEAN}", q):
            return _ok(text, "낱말 뜻", asks, 풀이=[])
    return weather(q, data, today)
