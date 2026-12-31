"""「지금 전력 예비율 얼마야?」 「내일 전기 부족할까?」 「예비율이 가장 낮았던 때는?」 「원전이 멈추면 전기 부족해?」에 답한다.

예비율은 공급능력에서 지금 쓰는 전기를 뺀 것(예비력)을 쓰는 전기로 나눈 값이다. store.load_margin이 5분마다의 원자료(전력거래소 오늘전력수급현황)에서
마지막 값과, 날마다 예비율이 가장 낮았던 때를 추려 pack.json의 「여유」에 싣는다. 하루가 온전히 모인 2026-12-18부터의 값이라 그 전은 답하지 못한다.
"""

import re
from datetime import date, datetime, timedelta

from .easy import oclock

ASK = r"예비율|예비력|예비\s*전력|공급\s*능력|블랙\s*아웃|대정전|순환\s*(?:정전|단전)|전력\s*(?:수급\s*)?(?:경보|비상)"
POWER = r"(?<![가-힣])(?:전기|전력)(?!\s*(?:차|요금|세|료|기사|공사|기술|자동차|인력|회사))"
SHORT = r"부족|모자[라랄]|모자란|충분|넉넉|여유|빠듯|남아(?!있는\s*자리)|남는|남나|남았|동나|바닥"
OTHER = r"충전기|충전소|배터리|주차|예산|병원|의사|응급실|사람|인력|주가|주식|가격|SMP|smp|도매|비중|태양광|집값|월세|화력|석탄|가스"
CREDIT = "출처: 한국전력거래소 오늘전력수급현황"
HOW = ("예비율은 지금 쓰는 전기에 비해 더 만들어 보낼 수 있는 전기가 얼마나 남았는지를 나타냅니다. 고장 나거나 고치는 중인 발전소는 공급능력에서 빠집니다.")
STEP = "예비력이 5,500MW 아래로 내려가면 전력수급 경보가 「준비」 단계부터 나옵니다."
WHOLE = "전기가 얼마나 남았는지는 전국을 합친 값만 있어 전국으로 답합니다. "
ASKS = ["지금 전력 예비율 얼마야?", "예비율이 가장 낮았던 때는?", "내일 전기 부족할까?", "오늘 전기 얼마나 쓰고 있어?"]
ALERT = 5500


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def _ok(text, title, chart=None, lines=()):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": title, "메모": [CREDIT, *([] if HOW in text else [HOW])], "줄": list(lines), "그래프": [chart] if chart else [], "예시": ASKS}


def _clock(t):
    return oclock(*map(int, t[11:16].split(":")))


def level(spare, rate):
    """남은 정도를 한마디로. 10%는 정부가 여유가 있다고 볼 때 흔히 쓰는 선이다."""
    return "경보가 나올 만큼 모자랍니다" if spare < ALERT else "빠듯한 편입니다" if rate < 10 else "여유가 있습니다"


def _lowest(days):
    """날마다의 줄 가운데 예비율이 가장 낮은 것."""
    return min(days.values(), key=lambda r: r[1])


def _chart(days):
    return {"꼴": "선", "제목": "날마다 가장 낮았던 예비율", "단위": "%", "x": sorted(days), "값": [{"이름": "예비율", "y": [round(days[d][1], 1) for d in sorted(days)]}]} if len(days) > 2 else None


def _table(days):
    return ["| 날 | 가장 낮았던 때 | 예비율 | 예비력 |", "| --- | --- | --- | --- |", *(f"| {d} | {_clock(r[0])} | {r[1]:.1f}% | {r[2]:,.0f}MW |" for d, r in sorted(days.items(), reverse=True))]


def _low(days, front=""):
    r = _lowest(days)
    return (f"{front}예비율이 가장 낮았던 때는 {r[0][:10]} {_clock(r[0])}, {r[1]:.1f}%입니다. 그때 공급능력은 {r[3]:,.0f}MW, 쓰던 전기는 {r[4]:,.0f}MW로 {r[2]:,.0f}MW가 남았습니다. ")


def coming(data, day, days):
    """그날 가장 많이 쓸 때의 예측을, 요즘 이레의 빠듯했던 때 공급능력 가운데 가장 적었던 것과 비교한다."""
    from .analyses import coming_days
    f = coming_days(data, day, day)[0] if len(data.week) else None
    if not f:
        return None
    top, last = f["날마다"][0], [days[d][3] for d in sorted(days)[-7:]]
    left = min(last) - top["최대"]
    head = f"{day}에 전기가 {'모자라지 않을 것으로' if left >= ALERT else '빠듯할 수 있다고'} 봅니다. "
    return (head + f"{top['가장 많이 쓸 시각']}시에 {top['최대']:,}MW로 가장 많이 쓸 것으로 예측합니다. 최근 {len(last)}일 동안 가장 빠듯했던 때마다 공급능력은 {min(last):,.0f}~{max(last):,.0f}MW였습니다. "
            + f"그 가운데 가장 적은 만큼만 갖추면 {left:,.0f}MW({left / top['최대'] * 100:.0f}%)가 남습니다. "
            + "발전소가 갑자기 멈추는 일은 이 계산에 들어 있지 않습니다.")


def nuclear(data, days):
    """원전이 모두 멈춘다면. 공급능력에서 원자력이 내던 만큼을 뺀다."""
    g = data.gen["원자력"].dropna()[-24 * 7:] if len(data.gen) else []
    if not len(g):
        return None
    r, n = _lowest({d: days[d] for d in sorted(days)[-14:]}), float(g.mean())
    gap = r[2] - n
    return (f"원전이 한꺼번에 모두 멈춘다면 {'가장 많이 쓰는 때에는 전기가 모자랍니다' if gap < 0 else '남는 전기가 크게 줄지만 바로 모자라지는 않습니다'}. 원자력은 요즘 평균 {n:,.0f}MW를 만드는데, 최근 {min(len(days), 14)}일 가운데 가장 빠듯했던 때(예비율 {r[1]:.1f}%)에 남아 있던 전기는 {r[2]:,.0f}MW였습니다. "
            "남은 전기에서 원자력이 만들던 만큼을 그대로 뺀 계산입니다. 한두 기가 멈출 때는 이와 다릅니다.")


def reply(q, data, today, now):
    """예비율 · 전기가 모자랄지를 물었으면 답 dict, 아니면 None."""
    from .money import SIDO
    from .planner import _periods
    if not (re.search(ASK, q) or re.search(POWER, q) and re.search(SHORT, q)) or re.search(OTHER, re.sub(r"원전|원자력", "", q)):
        return None
    m = data.margin
    if not m:
        return _no("전력 예비율 자료를 받지 못했습니다. 잠시 뒤 다시 물어봐 주세요.")
    days, (t, able, used) = m["날"], m["지금"]
    first = min(days)
    since = date.fromisoformat(first)
    if re.search(r"원전|원자력", q):
        text = nuclear(data, days) if re.search(r"멈추|멈춘|멈출|없으면|없어|없애|끄|꺼|중단|고장|탈원전", q) else None
        return text and _ok(text, "원전이 모두 멈출 때 남는 전기", _chart(days), _table(days))
    if re.search(r"내년|다음\s*달|(?:올|내년|다음)\s*(?:봄|여름|가을)|앞으로\s*몇", q):
        return _no("전기를 얼마나 쓸지는 두 주 뒤까지만 예측해, 그 뒤에 모자랄지는 답하지 못합니다. 내일 모자랄지는 답할 수 있습니다.")
    try:
        ps = _periods(q, today, today)
    except ValueError:
        return None
    if ps and ps[0][1] < since or not ps and re.search(r"역대|작년|지난해|재작년|20(?:1\d|2[0-5])", q):
        return _no(f"예비율은 {first}부터 모으고 있어 그 전은 답하지 못합니다. 그 뒤로는 언제 가장 낮았는지 답할 수 있습니다.")
    front = WHOLE if re.search(r"우리\s*(?:집|동네|아파트)|저희", q) or any(re.search(p, q) for p in SIDO.values()) else ""
    ahead = [today + timedelta(days=n) for n, w in ((1, r"내일"), (2, r"모레"), (3, r"글피")) if re.search(w, q)] or [date(today.year + 1, 1, 1)] * bool(re.search(r"새해\s*첫\s*날|신정", q)) or [a for a, _ in ps if a > today]
    if ahead:
        text = coming(data, ahead[0], days)
        return _ok(front + text, f"{ahead[0]} 전력 여유", _chart(days), _table(days)) if text else _no("전기를 얼마나 쓸지는 두 주 뒤까지만 예측합니다. 그날의 예측은 아직 없습니다.")
    seen = {d: r for d, r in days.items() if not ps or str(ps[0][0]) <= d <= str(ps[0][1])}
    high = re.search(r"(?:제일|가장)\s*(?:높|많|넉넉|여유)|최고|최대", q)
    front += "가장 높았던 때는 자료가 없어, 가장 낮았던 때로 답합니다. 날마다 가장 빠듯했던 때의 값만 모으고 있습니다. " if high else ""
    low = re.search(r"(?:제일|가장|최저|최소)|언제|낮았|적었|빠듯|적(?:이|은|도)?\s*(?:있|없)", q)
    if ps and not (ps[0] == (today, today) and not low):
        if not seen:
            return _no("그날의 예비율 자료가 없습니다.")
        short = f" {first}부터 모은 값입니다." if str(ps[0][0]) < first else ""
        a, b = min(seen), max(seen)
        text = _low(seen, f"{a}~{b} 가운데 " if a != b else "")
        return _ok(front + text + f"이 정도면 {level(_lowest(seen)[2], _lowest(seen)[1])}. " + STEP + short, f"예비율 {a}~{b}" if a != b else f"예비율 {a}", _chart(seen), _table(seen))
    if low:
        return _ok(front + _low(days, f"{first}부터 모은 자료에서 ") + f"이 정도면 {level(_lowest(days)[2], _lowest(days)[1])}. " + STEP, "예비율이 가장 낮았던 때", _chart(days), _table(days))
    spare, rate = able - used, (able - used) / used * 100
    stale = (now.replace(tzinfo=None) - datetime.fromisoformat(t)).total_seconds() > 2 * 3600
    when = f"{t[:10] + ' ' if t[:10] != str(today) else ''}{_clock(t)}"
    text = f"{'마지막으로 들어온 값은 ' + when + '의 것입니다. ' if stale else ''}{'그때' if stale else '지금'} 전력 예비율은 {rate:.1f}%로, {level(spare, rate)}. {when}에 공급능력 {able:,.0f}MW 가운데 {used:,.0f}MW를 쓰고 있어 {spare:,.0f}MW가 남았습니다. "
    if re.search(r"뭐|뭔|무엇|무슨\s*(?:뜻|말)|뜻(?:이|은|\s|\?|$)|의미|설명", q):
        front += HOW + " "
    rest = data.fixed["예측"].dropna() if len(data.fixed) else []
    if len(rest) and not stale:
        at, top = rest.idxmax(), round(float(rest.max()) / 100) * 100
        if at.date() == today and top > used:
            text += f"오늘 가장 많이 쓸 {at.hour}시에는 {top:,}MW로 예측해, 공급능력이 그대로라면 그때 예비율은 {(able - top) / top * 100:.0f}%쯤입니다. "
    return _ok(front + text + STEP, "지금 전력 예비율", _chart(days), _table(days))
