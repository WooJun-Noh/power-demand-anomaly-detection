"""「다음 달 추울까?」 「2월 서울 평균기온 예상」 「올여름 더울까?」 — 두 주보다 먼 달의 날씨.

이렇게 먼 날씨는 맞히지 못한다. 미국의 35일 뒤까지 예보와 지난달의 기온을 배워 봐도 그맘때 평균보다 나아지지 않았다(part4_forecast/README.md).
그래서 지난 열 해의 같은 달이 어땠는지를 해마다의 폭과 함께 말하고, 예상이 아니라고 밝힌다. 값은 months.csv(part4_forecast/usual_days.py가 새해에 다시 만든다).
"""

import re
from datetime import date
from functools import lru_cache
from pathlib import Path

import pandas as pd

from . import spots

FILE = Path(__file__).with_name("months.csv")
KEYS = ("평균", "강수")
SEASONS = {"봄": (3, 4, 5), "여름": (6, 7, 8), "가을": (9, 10, 11)}
WILL = r"예상|전망|예측|예보|(?:[가-힣]*(?:울|할|올|릴|될|떨|질|많을|적을|좋을))\s*(?:까|지|려나|것\s*같|거\s*같)[가-힣]*"
WARM = r"날씨|기온|온도|몇\s*도|추[워운울위]\S*|춥\S*|더[워운울위]\S*|덥\S*|따뜻\S*|포근\S*|쌀쌀\S*|선선\S*"
WET = r"(?<![가-힣])비(?:가|는|도)?(?=\s|[오온올왔내많적])|강수량?|강우량?|장마\S*"
SNOW = r"(?<![가-힣])눈(?:이|은|도)?(?=\s|[오온올왔내많적])|적설량?|폭설|대설"
OTHER = r"전기|전력|수요|사용|피크|부하|가격|SMP|smp|발전|태양광|바람|풍속|습[도하해]|체감|먼지|오존|안개|맑|흐[린릴려림]|일조|요금|일교차|보다|평년|예년|보통|이맘때|언제|며칠|\d\s*일|작년|지난|재작년|전년|관계|난방|보일러|집|아파트|주가|환율|금리|물가|여행|축제|옷|입|가장|제일|젤|어디|곳|아침|새벽|저녁|(?<![가-힣])밤|최저|최고|주말|첫|처음|중순|초(?=\s|에)|말(?=\s|에)"
FILL = r"평균|많이|적게|얼마나|어떨\S*|어때\S*|어떻\S*|어떤\S*|알려\S*|말해\S*|좀|줘|요|또|엄청|혹시|오려나|오나\S*|[오올와내]\S*|될\S*|것|거|같\S*|정도|우리나라|전국|비교적|더|덜|하루|의|은|는|이|가|에|에는|에서"
CREDIT = "출처: 기상청 종관기상관측(ASOS)"


@lru_cache(1)
def table():
    t = pd.read_csv(FILE).set_index(["값", "지점", "달"])
    return t.set_axis([int(c) for c in t], axis=1)


def period(q, today):
    """(부르는 말, 달들, 첫해, 뺀 질문). 두 주보다 먼 달이나 철을 묻지 않았으면 None. 「2월」처럼 달만 말했으면 앞날을 묻는 말이 있어야 한다."""
    nth = lambda n: ((today.month - 1 + n) % 12 + 1, today.year + (today.month - 1 + n) // 12)  # noqa: E731
    for pat, n in ((r"다다음\s*달|두\s*달\s*(?:뒤|후)|2\s*(?:개월|달)\s*(?:뒤|후)", 2), (r"다음\s*달|내달|담\s*달|한\s*달\s*(?:뒤|후)|1\s*개월\s*(?:뒤|후)", 1)):
        if m := re.search(pat, q):
            month, year = nth(n)
            return f"{month}월", (month,), year, q[:m.start()] + " " + q[m.end():]
    will = re.search(WILL, q)
    if m := re.search(r"(?:(내년|올해|올|이번|다음|다가오는)\s*)(봄|여름|가을)", q):
        months, year = SEASONS[m[2]], today.year + (m[1] == "내년")
        if (year, months[0]) > (today.year, today.month) and (will or re.search(r"날씨|어때|어떨", q)):
            return f"{year}년 {m[2]}" if m[1] == "내년" else f"올해 {m[2]}", months, year, q[:m.start()] + " " + q[m.end():]
    if (m := re.search(r"(?<!\d)(?:(내년|올해|20\d\d년)\s*)?(1[0-2]|[1-9])\s*월(?:달)?(?!\s*\d)", q)) and (will or m[1] == "내년"):
        month = int(m[2])
        year = {"내년": today.year + 1, "올해": today.year, None: today.year + (month < today.month)}.get(m[1]) or int(m[1][:4])
        if 0 < (year - today.year) * 12 + month - today.month <= 24:
            return f"{year}년 {month}월" if year > today.year else f"{month}월", (month,), year, q[:m.start()] + " " + q[m.end():]
    return None


def reply(question, data, today):
    q = question.strip()
    wet, snow = re.search(WET, q), re.search(SNOW, q)
    if not (wet or snow or re.search(WARM, q)) or re.search(OTHER, q) or not (got := period(q, today)) or not FILE.exists():
        return None
    when, months, year, rest = got
    t = table()
    said, rest = spots.find(rest, sorted(set(t.index.get_level_values("지점"))))
    bare = re.sub("|".join([WILL, WARM, WET, SNOW]), " ", rest)
    if len(said) > 1 or re.search(r"[가-힣A-Za-z\d]", re.sub(rf"(?<![가-힣])(?:{FILL})(?![가-힣])|[?.!,~]", " ", bare)):
        return None
    name, stations = said[0] if said else ("전국", None)
    if snow and not wet:
        return {"됨": False, "답": f"{when}에 눈이 얼마나 올지는 알 수 없습니다. 눈이 쌓일 확률은 엿새 뒤까지만 예상합니다. {when}의 기온은 지난 해들이 어땠는지로 답할 수 있습니다.", "예시": ["이번 주에 눈 와?", f"{when} 추울까?"]}
    key = KEYS[1] if wet else KEYS[0]
    v = t.loc[key]
    v = v[v.index.get_level_values("달").isin(months) & (v.index.get_level_values("지점").isin(stations) if stations else True)]
    if v.empty:
        return None
    by = v.groupby(level="달").mean()
    by = (by.sum(min_count=len(months)) if wet else by.mean()).dropna()
    mean, low, high, n = by.mean(), by.idxmin(), by.idxmax(), len(by)
    say = (lambda x: f"{x:,.0f}mm") if wet else (lambda x: f"{x + 0:.1f}°C")
    what = ("비와 눈의 양" if {11, 12, 1, 2, 3} & set(months) else "비의 양") if wet else "평균기온"
    last = by.index[-1]
    text = (f"{when} 전체의 날씨는 아직 예상하지 못합니다. 예상은 두 주 뒤까지입니다. 대신 지난 {n}년 동안 그맘때가 어땠는지로 답합니다. {name}의 {re.sub(r'^.*년 |^올해 ', '', when)} {what}은 평균 {say(mean)}였습니다. "
            f"가장 {'적었던' if wet else '추웠던'} 해는 {low}년({say(by[low])}), 가장 {'많았던' if wet else '따뜻했던' if set(months) & {10, 11, 12, 1, 2, 3, 4} else '더웠던'} 해는 {high}년({say(by[high])})입니다." + ("" if last in (low, high) else f" 지난번인 {last}년은 {say(by[last])}였습니다."))
    if not wet and {6, 7, 8} & set(months):
        text = text.replace("가장 추웠던", "가장 선선했던")
    label = re.sub(r"^.*년 |^올해 ", "", when)
    chart = {"꼴": "막대", "제목": f"{name} 해마다의 {label} {what}", "단위": "mm" if wet else "°C", "x": [str(y) for y in by.index], "값": [{"이름": what, "y": [round(float(x), 0 if wet else 1) for x in by]}]}
    memo = [CREDIT, "한 달 앞의 날씨는 그맘때의 평균보다 더 잘 맞힐 방법을 찾지 못했습니다. 미국의 35일 뒤까지 예보로도 시험했습니다.", *([] if wet else ["전국의 한 달 평균기온은 지난 열 해의 평균과 보통 1°C쯤 다릅니다(2019~2026년)."])]
    return {"됨": True, "답": text, "읽은 뜻": f"{name}의 지난 해들 {label} {'비' if wet else '기온'}", "메모": memo, "줄": [], "그래프": [chart], "예시": ["앞으로 2주 날씨 어때?", "이번 달 평년보다 추워?"]}
