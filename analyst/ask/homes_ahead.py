"""「앞으로 인천 집값 오를까?」에 석 달 앞의 예상으로 답한다. 값은 part6_ahead/homes.py가 낸 ask/homes_ahead.json의 것이고, 물을 때 받는다(live.Missing).

서울 · 인천 · 경기의 구까지만 있다. 틀리는 폭을 늘 함께 말하고, 무엇을 사라거나 팔라고는 하지 않는다. 그런 질문은 money.py가 지난 기록으로 답한다.
"""

import re

from . import money
from .money import _bar, _table, _un

SHEET = "ask/homes_ahead.json"
ASK = r"오를|오르나|오르려나|내릴|내리나|내려갈|떨어질|떨어지나|뛸까|될까|어떻게\s*(?:될|되)|전망|예측|예상|앞으로|(?:석|세|3)\s*(?:달|개월)\s*(?:뒤|후)|다음\s*(?:달|분기)|내년|미래|\d+\s*(?:년|개월|달)\s*(?:뒤|후)|상승할|하락할"
FAR = r"내년|내후년|(?:\d+|한|두|몇|일)\s*(?:년|해)\s*(?:뒤|후|안)|(?:[4-9]|1\d|넉|네|다섯|여섯|여덟|열)\s*(?:달|개월)\s*(?:뒤|후)|장기|10년|미래"
NOT = r"사도|사면|살까|사야|샀|추천|팔까|팔아야|투자|돈\s*(?:을\s*)?벌|전세|월세|빌라|오피스텔|원룸|땅값|계속\s*올라|이어|인구|거래량|\d\s*억|왜|금리"
WHICH = r"어디|어느|무슨\s*(?:구|동)|제일|가장|많이|동네|지역|순위|곳"
ASKS = ["서울 집값 앞으로 오를까?", "부평구 집값 전망은?", "인천에서 집값이 제일 많이 오른 동은?"]


def months(last):
    """그 달까지 석 달. 「2026-11」 → 「9~11월」, 해가 걸치면 「12월~2월」."""
    y, m = map(int, last.split("-"))
    a = (m - 3) % 12 + 1
    return f"{a}~{m}월" if a < m else f"{a}월~{y}년 {m}월"


def will(v):
    return "거의 그대로일" if abs(v) < .3 else f"{abs(v):.1f}%쯤 {'오를' if v > 0 else '내릴'}"


def joined(got):
    """「서울은 2.6%쯤 오르고, 인천은 거의 그대로일」. 뒤에 「것으로」가 온다."""
    and_ = {"오를": "오르고", "내릴": "내리고"}
    say = [f"{_un(n)} {will(v)}" for n, (v, _), _ in got]
    return ", ".join([*(re.sub("그대로일$", "그대로이고", re.sub("오를$|내릴$", lambda m: and_[m[0]], x)) for x in say[:-1]), say[-1]])


def did(v):
    return "거의 그대로였습니다" if abs(v) < .3 else f"{abs(v):.1f}% {'올랐' if v > 0 else '내렸'}습니다"


def spots(q, nation, s):
    """질문에 나온 곳들 [(이름, [예상, 지난 석 달], 「시도」·「구」)]과 앞세울 말. 이 자료로 답하지 않을 곳이면 (None, "")."""
    said = money.sidos_in(q)
    if any(k not in s["시도"] for k in said):
        return None, ""
    if len(said) > 1 or re.search("수도권|전국", q):
        note = "아직 서울 · 인천 · 경기만 예상할 수 있어 세 곳으로 답합니다. " if "전국" in q else ""
        return [(k, s["시도"][k], "시도") for k in (said if len(said) > 1 else s["시도"]) if k in s["시도"]], note
    q, note = money.nicknamed(q, nation)
    q, old = money.renamed(q, nation)
    r, why = money.pick(q, nation)
    if why or r["지역"] not in s["구"]:
        return None, ""
    have, out = s["구"][r["지역"]], []
    for kind, p in money.places(q, r):
        gus = p.get("안") or [p["구"]]
        if kind == "동":
            note += f"동마다의 예상은 없어 {_un(p['동'])} {money._ro(p['구'])} 답합니다. "
        elif len(gus) > 1:
            note += f"{_un(p['구'])} 구마다 나눠 답합니다. "
        out += [(g, have[g], "구") for g in gus if g in have and g not in [o[0] for o in out]]
        if not any(g in have for g in gus):
            return None, ""
    if not out:
        if re.search(r"(?<![가-힣])[가-힣]{2,}(?:구|동|군|읍|면)(?=[은는이가의에\s?]|$)", q):  # 찾지 못한 동네. money.py가 그렇다고 말한다
            return None, ""
        if not said and len(nation) > money.WIDE:
            return [(k, v, "시도") for k, v in s["시도"].items()], "지역 이름이 없어, 예상할 수 있는 서울 · 인천 · 경기로 답합니다. "
        if not said:
            note += money.HERE_NOTE
        out = [(r["지역"], s["시도"][r["지역"]], "시도")]
    return out, note + old


def reply(question, data):
    """앞으로의 집값을 물었으면 답, 아니면 None."""
    nation = (data.money or {}).get("nation")
    if not nation or data.live is None or not re.search(r"집값|아파트|부동산|집\s*(?:값|가격)", question) or not re.search(ASK, question) or re.search(NOT, question) or re.search(money.POWER, question) or money.then_year(question, 0) is not None:
        return None
    s = data.live.get(SHEET)
    if not s:
        return None
    got, note = spots(question, nation, s)
    if not got:
        return None
    before, after, wide = months(s["기준"]), months(s["끝"]), s["폭"]["구" if any(k == "구" for *_, k in got) else "시도"]
    which = bool(re.search(WHICH, question)) and len(got) == 1 and got[0][2] == "시도"
    if len(got) == 1:
        name, (v, past), _ = got[0]
        text = f"{name} 아파트값은 앞으로 석 달 동안 {will(v)} 것으로 예상합니다. {before}에 팔린 값과 {after}에 팔릴 값을 비교한 예상입니다. 그 전의 석 달과 {before} 사이에는 {did(past)}. "
        unsure = abs(v) < wide
    else:
        text = f"앞으로 석 달 동안 아파트값이 {joined(got[:4])} 것으로 예상합니다. {before}에 팔린 값과 {after}에 팔릴 값을 비교한 예상입니다. "
        unsure = any(abs(v) < wide for _, (v, _), _ in got)
    text += f"지난 {round(s['잰 달'] / 12)}년을 같은 방법으로 예상해 보니, 열에 아홉은 실제와의 차이가 {wide}%p 안이었습니다. " + ("그래서 오르내리는 방향도 틀릴 수 있습니다. " if unsure else "")
    text += "2022년처럼 흐름이 갑자기 바뀌는 때는 맞히지 못했습니다. "
    if which:
        text += "어느 구가 더 오를지는 순위를 매기지 않습니다. 구마다의 예상 차이보다 빗나가는 폭이 더 크기 때문입니다. "
    if re.search(FAR, question):
        text += "석 달보다 먼 앞날은 예상하지 않습니다. 여섯 달 뒤와 열두 달 뒤도 시험해 봤지만 간단한 계산보다 나은 것이 없었습니다. "
    text += "사거나 팔라는 뜻이 아닙니다."
    rows = [[n, f"{v:+.1f}%", f"{p:+.1f}%"] for n, (v, p), _ in got]
    if len(got) == 1 and got[0][2] == "시도":
        rows += [[g, f"{v:+.1f}%", f"{p:+.1f}%"] for g, (v, p) in s["구"][got[0][0]].items()]
    lines = _table(["곳", "앞으로 석 달(예상)", "지난 석 달(실제)"], rows)
    past = [r for r in s["지난 예측"] if any(n in r for n, _, k in got if k == "시도")]
    if past:
        names = [n for n, _, k in got if k == "시도"]
        lines += ["", "앞서 한 예상과 실제", *_table(["석 달", *(f"{n} 예상 → 실제" for n in names)], [[_span(r["기준"]), *(f"{r[n][0]:+.1f}% → {r[n][1]:+.1f}%" if n in r else "–" for n in names)] for r in past[::-1]])]
    return {"됨": True, "답": note + text, "읽은 뜻": " · ".join(n for n, *_ in got) + " 집값의 석 달 앞 예상", "메모": [f"출처: 직접 만든 모델, {s['출처']}"],
            "줄": lines, "그래프": [_bar("지난 석 달과 앞으로 석 달의 변화", "%", [("지난 석 달", got[0][1][1]), ("앞으로 석 달(예상)", got[0][1][0])]) if len(got) == 1 else _bar("앞으로 석 달의 변화 예상", "%", [(n, v) for n, (v, _), _ in got])], "예시": ASKS}


def _span(base):
    """기준 달에서 석 달 뒤까지. 「2026-07」 → 「2026년 8~10월」."""
    y, m = map(int, base.split("-"))
    end = f"{y + (m + 3 > 12)}-{(m + 2) % 12 + 1}"
    return f"{y + (m == 12)}년 {months(end)}"
