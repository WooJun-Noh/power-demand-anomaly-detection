"""「금값 얼마야?」 「금 한 돈 얼마야?」 「금값 작년보다 올랐어?」에 답한다.

값은 facts/daily.py가 받은 ask/gold.json(한국거래소 금시장의 1kg 금, 하루가 끝난 뒤의 1그램 값)에서만 가져온다. 물을 때 받는다(live.Missing). 맞는 질문이 아니면 None을 돌려준다.
금은방에서 사는 값은 부가세와 세공비가 붙어 이보다 비싸다. 앞으로 오를지는 말하지 않는다.
"""

import re
from datetime import date, timedelta

from .live import eun
from .money import NOT_AHEAD, _no, _table

SHEET = "ask/gold.json"
CREDIT = "금융위원회 일반상품시세정보(한국거래소 금시장)"
DON = 3.75  # 한 돈의 그램 수
WAIT = "금값 자료를 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요."
ASKS = ["금 한 돈 얼마야?", "금값 작년보다 올랐어?", "달러 환율 얼마야?"]
GOLD = r"(?<![가-힣])(?:순금|골드바?|금)\s*(?:값|시세|가격|(?:한|두|세|네|석|넉|다섯|열|반|\d+)\s*(?:돈|그램|g|냥|킬로|kg)|\d+(?:\.\d+)?\s*(?:돈|그램|g|냥|kg)|\d*\s*(?:요즘|지금|오늘)?\s*얼마)|(?<![가-힣])금(?:은|이)?\s*(?:요즘\s*|많이\s*|지금\s*)*(?:올랐|내렸|올라|내려|비싸|싸|(?:비싼|비쌀|싼|쌀|저렴한)\s*(?:편|때))|돌\s*반지|(?<![가-힣])금(?:을|은)?\s*(?:(?:지금|요즘|요새|이제|슬슬|더|좀)\s*)*(?:살까|팔까|[살팔]\s*때|사도|팔아도|사야|팔아야|사는\s*게|파는\s*게|사면|팔면|사려|팔려)"
NOT = r"금리|금융|예금|적금|세금|현금|금요일|금지|전세금|보증금|금액|은\s*값|은값|금천|금정|금산|금호|금촌|코인|채굴|금니"
AMOUNT = {"반": .5, "한": 1, "두": 2, "세": 3, "석": 3, "네": 4, "넉": 4, "다섯": 5, "열": 10}
UNIT = {"돈": DON, "그램": 1, "g": 1, "냥": 37.5, "킬로": 1000, "kg": 1000}


def won(v):
    """1억이 넘으면 만 원까지만."""
    return f"{v:,.0f}원" if v < 1e8 else f"{int(v // 1e8)}억 {round(v % 1e8 / 1e4):,}만 원"


def md(d, today):
    d = date.fromisoformat(d)
    return f"{'' if d.year == today.year else f'{d.year}년 '}{d.month}월 {d.day}일"


def at(days, day):
    """그날이나, 쉬는 날이면 바로 앞 거래일의 값. 열흘 안에 없으면 None."""
    for n in range(10):
        if (k := (day - timedelta(days=n)).isoformat()) in days:
            return k, days[k]
    return None


def moved(now, then):
    """「3.2% 올랐」. 뒤에 「고」나 「습니다」를 붙인다."""
    g = round((now / then - 1) * 100, 1)
    return f"{abs(g):.1f}% {'올랐' if g > 0 else '내렸'}" if g else "거의 같"


def against(word, now, then):
    """「한 달 전보다 3.2% 올랐」, 「한 달 전과 거의 같」."""
    m = moved(now, then)
    return f"{word}과 거의 같" if m.startswith("거의") else f"{word}보다 {m}"


def weight(q):
    """(그램 수, 「한 돈(3.75g)」). 말하지 않으면 한 돈."""
    m = re.search(r"(반|한|두|세|네|석|넉|다섯|열|\d+(?:\.\d+)?)\s*(돈|그램|g|냥|킬로|kg)", q)
    if not m:
        return DON, f"한 돈({DON}g)"
    n, unit = AMOUNT.get(m[1]) or float(m[1]), m[2]
    if unit in ("그램", "g", "킬로", "kg"):
        return n * UNIT[unit], f"{n:g}{'그램' if UNIT[unit] == 1 else 'kg'}"
    head = m[1] if m[1] in AMOUNT else {1: "한", 2: "두", 3: "세", 4: "네", 5: "다섯", 10: "열"}.get(n, f"{n:g}")
    return n * UNIT[unit], f"{head} {unit}({n * UNIT[unit]:g}g)"


SILVER = r"(?<![가-힣])은(?:\s*(?:값|시세|가격)|\s*한\s*돈|\s+(?:지금|요즘)?\s*(?:팔까|살까|사도|팔아도|팔면|사면))"


def reply(q, data, today):
    if re.search(SILVER, q):
        return _no("은값은 자료에 없습니다. 금값은 날마다의 값으로 답할 수 있습니다.") | {"예시": ASKS}
    if not re.search(GOLD, q) or re.search(NOT, q) or data.live is None:
        return None
    s = data.live.get(SHEET)
    if not s:
        return _no(WAIT)
    days, months, front = s["날"], s["달"], ""
    last = max(days)
    v, base = days[last], date.fromisoformat(last)
    if re.search(r"내일|모레|다음\s*(?:주|달|해)|내년|앞으로|전망|예상|예측|오를까|내릴까|오르려나|떨어질까|살까|팔까|사야|팔아야|사도|팔아도|[살팔]\s*때|(?:사는|파는)\s*게|(?:사|팔)면\s*(?:좋|돼|될|안)|기다릴까|투자", q):
        front = NOT_AHEAD
    if re.search(r"부가세|세공비|수수료", q):
        front = "금은방에서 금을 살 때는 금값에 부가세 10%와 세공비가 붙습니다. "
    if other := re.search(r"코스피|코스닥|비트코인|환율|달러|집값|아파트|주식|주가", q):
        front += f"금값만 답합니다. {eun(other[0])} 따로 물어보세요. "
    grams, amount = weight(q)
    year = re.search(r"(20\d\d)\s*년(?:\s*(\d{1,2})\s*월)?|(재작년)|(\d+)\s*년\s*전", q)
    text = f"{md(last, today)} 금값은 {amount}에 {won(v * grams)}입니다. " + (f"1그램으로는 {v:,}원입니다. " if grams != 1 else f"한 돈({DON}g)으로는 {won(v * DON)}입니다. ")
    if year:
        y = int(year[1]) if year[1] else today.year - 2 if year[3] else base.year - int(year[4])  # 1월 초에는 마지막 값이 아직 지난해 것이다
        k = f"{y}-{int(year[2]):02d}" if year[2] else f"{y}-12" if year[1] else f"{y}-{base.month:02d}"
        if k not in months:
            return _no(f"금값은 {min(months)[:4]}년 {int(min(months)[5:])}월부터 답할 수 있습니다.") | {"예시": ASKS}
        if k != last[:7]:
            text = f"{y}년 {int(k[5:])}월 말 금값은 {amount}에 {won(months[k] * grams)}이었습니다. {md(last, today)}에는 {won(v * grams)}으로, {against('그때', v, months[k])}습니다. "
            if year[4]:  # 물은 것부터
                text = f"금값은 {against(f'{year[4]}년 전', v, months[k])}습니다. {y}년 {int(k[5:])}월 말에는 {amount}에 {won(months[k] * grams)}이었고, {md(last, today)}에는 {won(v * grams)}입니다. "
    else:
        back = [(w, x[1]) for w, d in (("일주일", 7), ("한 달", 30), ("1년", 365)) if (x := at(days, base - timedelta(days=d)))]
        if back and re.search(r"작년|지난\s*해|올[랐라]|내[렸려]|떨어[졌져]|변[했화]", q):  # 물은 것부터. 때를 말하지 않으면 1년 전과 비교한다
            word = "일주일" if re.search(r"(?:지난|저번)\s*주|일주일", q) else "한 달" if re.search(r"(?:지난|저번)\s*달|한\s*달", q) else "1년"
            if x := dict(back).get(word):
                text, back = f"금값은 {against(word + ' 전', v, x)}습니다. " + text, [b for b in back if b[0] != word]
        text += ", ".join(f"{against(w + ' 전', v, x)}{'고' if n < len(back) - 1 else '습니다. '}" for n, (w, x) in enumerate(back))
        d, top = s["최고"]
        text += f"{min(months)[:4]}년 뒤로 가장 비쌌던 날은 {md(d, today)}({won(top * grams)})입니다. " if d != last else f"{min(months)[:4]}년 뒤로 가장 비싼 값입니다. "
    text += "거래소에서 사고파는 값이라, 금은방에서 살 때는 부가세 10%와 세공비가 붙어 이보다 비쌉니다."
    keep = sorted(days.items())[-250:]
    long = re.search(r"\d\s*년|재작년|추이|그동안|몇\s*년|역대", q)
    series = sorted(months.items()) if long else keep
    chart = {"꼴": "선", "제목": "금 한 돈 값", "단위": "원", "x": [k if len(k) > 7 else f"{k}-01" for k, _ in series], "값": [{"이름": "금 한 돈", "y": [round(x * DON) for _, x in series]}]}
    return {"됨": True, "답": front + text, "읽은 뜻": f"금값 {amount}", "메모": [f"출처: {CREDIT}"], "그래프": [chart], "예시": ASKS,
            "줄": _table(["무게", "값"], [("1그램", won(v)), ("한 돈(3.75g)", won(v * DON)), ("열 돈(37.5g)", won(v * 37.5)), ("100그램", won(v * 100)), ("1kg", won(v * 1000))])}
