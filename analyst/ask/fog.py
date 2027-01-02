"""「내일 안개 껴?」 「내일 아침 인천 안개 낄까?」 「작년에 안개가 제일 많이 낀 곳은?」 — 안개.

앞날은 part4_forecast/fog_ahead.py가 자정 뒤에 내는 ask/fog.json(오늘 · 내일 · 모레), 지난 해들은 ask/air_<해>.json의 「안개」 칸이다.
안개는 드물어서 확률이 절반을 넘는 날이 거의 없다. 그래서 그 달에 보통 끼는 만큼과 견주어 말한다.
"""

import re
from datetime import timedelta

from . import clear, old_air, sky, spots, words
from .spots import short
from .wind import FILL, _values, when_of

SHEET = "ask/fog.json"
ASK = r"(?<![가-힣])(?:짙은\s*|새벽\s*|아침\s*)?안개(?!꽃|등(?![가-힣]*\s*낄)|비)\S*"
OTHER = r"전기|전력|발전|미세|먼지|집값|아파트|주가|주식|영화|노래|이유|왜|관계|상관|사고"
MORE = r"때문\S*|못\S*|해야\S*|끼\S*|껴\S*|꼈\S*|낀\S*|낄\S*|생\S*|심\S*|짙\S*|자욱\S*|조심\S*|운전\S*|걷\S*|비행기\S*|배\S*|뜨\S*|떠\S*|뜰\S*|주의\S*|지역|며칠\S*|확률\S*|볼\S*|수"
CREDIT = "출처: 기상청 종관기상관측(ASOS), 미국 해양대기청 예보(GFS)와 유럽중기예보센터의 AI 날씨 모델 AIFS(ECMWF, CC BY 4.0)를 기상청 관측에 맞춰 고친 값"
HOW = clear.FOGGY
ASKS = ["내일 안개 껴?", "내일 안개 제일 많이 낄 곳은?", "작년에 안개가 가장 많이 낀 곳은?"]
FAR = "안개는 모레까지만 미리 말할 수 있습니다. 지난 일은 2024년부터 답할 수 있습니다. 예: 「내일 안개 껴?」, 「작년 인천 안개 낀 날 며칠이야?」"


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS}


def verdict(p, usual):
    """확률과 그 달에 보통 끼는 만큼 → 한마디."""
    if p >= 50:
        return "안개가 낄 것으로 예상합니다."
    if p >= 30:
        return "안개가 낄 가능성이 꽤 있습니다."
    if p >= 15:
        return "안개가 낄 수 있습니다." if p > usual else "안개가 낄 수 있지만 이맘때 보통 수준입니다."
    return "안개가 낄 가능성이 낮습니다."


def reply(question, data, today):
    q = re.sub(r"때문에|탓에", " ", words.spell(question))
    if data.live is None or not re.search(ASK, q) or re.search(OTHER, q):
        return None
    if re.search(rf"{clear.PAST_YEAR}|{old_air.MONTH}", q):
        return clear.years(q, data, today, fog=True) or _no(FAR)
    d = data.live.get(SHEET)
    if not d or not d.get("날"):
        return _no("안개 예상을 받지 못했습니다. 잠시 뒤에 다시 물어봐 주세요.")
    got = when_of(q, today, d["날"][0], d["날"][-1])
    if not got:
        return clear.years(q, data, today, fog=True) or _no(FAR)
    a, b, past, rest = got
    if re.search(r"언제|(?:이번\s*주|금주)(?!\s*[월화수목금토일]요일|\s*말)", q) and not past:
        a = today
    at = {s: i for i, s in enumerate(d["지점"])}
    said, rest = spots.find(rest, list(at))
    where = bool(re.search(spots.WHERE, rest))
    from .planner import cannot
    bare = re.sub("|".join([ASK, spots.WHERE, words.MOST, FILL, MORE]), " ", rest)
    if re.search(r"[가-힣]{2}", bare) and (small := spots.too_small(bare)):
        return _no(spots.no_small(small, "내일 인천 안개 껴?"))
    if re.search(r"[가-힣]{2}", bare) and (why := cannot(bare)):
        return _no(why)
    days = [f"{a + timedelta(days=i)}" for i in range((b - a).days + 1)]
    v = _values(d, "실제" if past else "예상", "안개", days, at)
    if not v:
        if past and a >= today - timedelta(days=2):
            return _no("그날의 안개 기록은 아직 없습니다. 어제 값은 오전 10시쯤 들어옵니다.")
        return (clear.years(f"{a.year}년 {a.month}월 {a.day}일 " + " ".join(k for k, _ in said) + " 안개", data, today, fog=True) if past else None) or _no(FAR)
    have = sorted(v)
    when = have[0] if len(have) == 1 else f"{have[0]}~{have[-1]}"
    late = " 그 뒤는 아직 미리 말하지 못합니다." if not past and f"{b}" > have[-1] else ""
    memo = ["출처: 기상청 종관기상관측(ASOS)", HOW] if past else [CREDIT, HOW, "2024~2026년으로 시험했을 때 확률이 20%를 넘는다고 말한 곳은 셋 가운데 하나꼴로 실제로 끼었고, 안개가 낀 곳의 절반 가까이를 그렇게 미리 말했습니다. 고속도로나 강가처럼 좁은 곳의 안개는 알 수 없으니 운전할 때는 도로 안내를 함께 보세요."]
    out = lambda text, chart=None: {"됨": True, "답": " ".join((text + late).split()), "읽은 뜻": f"{when} 안개 {'실제' if past else '예상'}", "메모": memo, "줄": [], "그래프": [chart] if chart else [], "예시": [x for x in ASKS if x != question]}  # noqa: E731
    bar = lambda title, pairs: {"꼴": "막대", "제목": title, "단위": "%", "x": [k for k, _ in pairs], "값": [{"이름": "확률", "y": [round(x) for _, x in pairs]}]}  # noqa: E731
    name, stations = said[0] if said else ("전국", list(at))
    if past:
        day = have[-1]
        foggy = sorted(((v[day][s], s) for s in stations if v[day].get(s)), reverse=True)
        if len(stations) == 1:
            return out(f"{day} {name}에는 안개가 " + (f"끼었습니다. 앞이 1km도 안 보인 시각이 {foggy[0][0]:.0f}번 있었습니다(매시 정각)." if foggy else "끼지 않았습니다."))
        return out(f"{day} {name}에서 안개가 낀 곳은 관측 지점 {sum(s in v[day] for s in stations)}곳 가운데 {len(foggy)}곳입니다." + (" 오래 끼었던 곳은 " + ", ".join(f"{short(s)}({h:.0f}시간)" for h, s in foggy[:5]) + "입니다." if foggy else ""))
    u = _values(d, "예상", "보통", days, at)
    mean = lambda t, day, s: clear._mean(t, at, s, day)  # noqa: E731
    if len(said) > 1:
        day = have[0]
        pairs = sorted(((k, mean(v, day, s)) for k, s in said), key=lambda p: -p[1])
        return out(f"{day}에 안개가 낄 확률은 " + ("모두 비슷합니다. " if pairs[0][1] - pairs[-1][1] < 5 else f"{sky.ga(pairs[0][0])} {'가장' if len(pairs) > 2 else '더'} 높습니다. ") + ", ".join(f"{k} {sky.odds(x)}" for k, x in pairs) + "입니다.", bar(f"{day} 안개가 낄 확률", pairs))
    if len(have) > 1 and said and not where:
        line = [(x, mean(v, x, stations)) for x in have]
        pick = max(line, key=lambda p: p[1])
        return out(f"{when} {name}에서 안개가 낄 확률이 가장 높은 날은 {pick[0]}({sky.odds(pick[1])})입니다. " + ("나머지 " + ", ".join(f"{int(x[8:])}일 {sky.odds(p)}" for x, p in line if x != pick[0]) + "입니다."), bar(f"{name} 안개가 낄 확률", [(x[5:], p) for x, p in line]))
    if len(stations) == 1:
        day = have[0]
        p, usual = v[day][stations[0]], u[day][stations[0]]
        return out(f"{day} {name}에는 {verdict(p, usual)} 확률은 {sky.odds(p)}이고, {int(day[5:7])}월에는 보통 {sky.odds(usual)}입니다." + (" 안개는 대개 새벽부터 아침 사이에 낍니다." if p >= 15 else ""))
    top = {s: max(v[x].get(s, 0) for x in have) for s in stations}
    order = sorted(top.items(), key=lambda p: -p[1])
    many = sum(p >= 20 for _, p in order)
    head = f"{when}{f' {name}에서' if said else '에'} 안개를 조심할 곳(확률 20% 이상)은 관측 지점 {len(order)}곳 가운데 {many}곳입니다. " if many else f"{when}{f' {name}에서' if said else '에'} 안개가 낄 만한 곳은 거의 없습니다. "
    top_day = "" if len(have) == 1 else f", {int(max(have, key=lambda x: v[x].get(order[0][0], 0))[8:])}일"
    text = head + f"확률이 가장 높은 곳은 {short(order[0][0])}({sky.odds(order[0][1])}{top_day})이고, 그다음은 " + ", ".join(f"{short(k)}({sky.odds(p)})" for k, p in order[1:5]) + "입니다."
    if not said and not where:
        text += " 주요 도시는 " + ", ".join(f"{c} {sky.odds(top[c])}" for c in spots.CITIES if c in top) + "입니다."
    return out(text, bar(f"{when} 안개가 낄 확률", [(short(k), p) for k, p in order[:10]]))
