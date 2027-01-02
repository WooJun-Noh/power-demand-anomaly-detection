"""「내일 저녁 바람 세?」 「내일 아침 서울 체감온도」 「내일 몇 시에 바람 제일 세?」 — 하루 안의 바람 · 습도 · 체감온도. wind.py가 날과 곳을 읽은 뒤 부른다.

값은 part4_forecast/wind_hours.py가 자정 뒤에 내는 ask/wind_hours.json의 것(세 시간마다, 엿새 뒤까지)이고, 물을 때 받는다(live.Missing). 그 사이의 시각은 곧은 선으로 잇는다.
"""

import re

from . import hours, spots

SHEET = "ask/wind_hours.json"
PARTS = (("출근", r"출근\S*|등교\S*", (6, 9)), ("퇴근", r"퇴근\S*|하교\S*", (18,)), ("새벽", r"새벽", (3, 6)), ("아침", r"아침", (6, 9)), ("오전", r"오전", (6, 9)), ("점심", r"점심", (12,)),
         ("오후", r"오후", (12, 15)), ("저녁", r"저녁", (18,)), ("밤", r"(?<![가-힣])밤", (21,)), ("낮", r"(?<![가-힣])(?:한|대)?낮(?=에|\s|\?|$)", (12, 15)))
CALL = {"출근": "출근 무렵", "퇴근": "퇴근 무렵"}
NAME = {"바람": "바람", "습도": "습도", "체감": "체감온도"}
UNIT = {"바람": "m/s", "습도": "%", "체감": "°C"}
HOW = {"바람": "바람은 그 시각과 앞뒤 한 시간씩의 평균입니다. 순간적으로는 이보다 훨씬 세게 불 수 있습니다.", "습도": "습도는 그 시각과 앞뒤 한 시간씩의 평균입니다. 50% 아래를 건조한 편, 75% 이상을 습한 편이라고 불렀습니다(이 프로그램이 정한 선).",
       "체감": "체감온도는 그 시각의 기온과 바람(5~9월에는 습도) 예상으로 기상청 식에 따라 셈했습니다. 하루에서 가장 낮은(높은) 값은 따로 예상하므로 조금 다를 수 있습니다."}
WORD = {"바람": ("약할", "셀"), "습도": ("낮을", "높을"), "체감": ("낮을", "높을")}


def when(q, at, most):
    """(부르는 말, 시각이나 시각들). at은 「오후 3시」를 찾은 것. 하루의 때를 묻지 않았으면 None."""
    if at:
        h = hours.of_day(at)
        return None if h is None else ("", h)
    if most and re.search(r"몇\s*시|어느\s*(?:시간|때)|언제", q):
        return "", None
    return next(((name, part) for name, pat, part in PARTS if re.search(pat, q)), None)


def between(a, b):
    """「3시부터 6시까지」 → 그사이에 든 세 시간 칸들. 하나도 들지 않으면 첫 시각."""
    return (f"{a}시부터 {b}시까지", tuple(t for t in range(0, 24, 3) if a <= t <= b)) if any(a <= t <= b for t in range(0, 24, 3)) else ("", a)


def _at(rows, h, last):
    """h시의 값들. rows는 그날의 시각 여덟, last는 이튿날 0시(없으면 21시 값)."""
    i, w = divmod(h, 3)
    a, b = rows[i], rows[i + 1] if i < 7 else last or rows[7]
    return [x if not w or x is None or y is None else x + (y - x) * w / 3 for x, y in zip(a, b)]


def _say(kind, v):
    return f"{v:.0f}%" if kind == "습도" else f"{v + 0:.1f}{UNIT[kind]}"


def _mean(v, here):
    x = [v[k] for k in here if v[k] is not None]
    return sum(x) / len(x) if x else None


def reply(data, kind, day, said, where, asked, low, credit):
    """day는 「2027-01-03」, asked는 when()의 것, low는 약한(낮은) 쪽을 물었는지. 자료가 아직 없으면 None(하루 전체로 답한다)."""
    from .wind import damp, eun, ro, strong
    d = data.live.get(SHEET)
    if not d or day not in d.get("날", []) or kind not in d:
        return None
    i, (name, part), rows = d["날"].index(day), asked, d[kind][d["날"].index(day)]
    last = d[kind][i + 1][0] if i + 1 < len(d["날"]) else None
    place = {s: k for k, s in enumerate(d["지점"])}
    here = [place[s] for s in (said[0][1] if said else d["지점"]) if s in place]
    line = [_mean(r, here) for r in rows]
    if not here or None in line:
        return None
    at, city, cold = [f"{t}시" for t in d["시각"]], said[0][0] if said else "전국", kind == "체감" and int(day[5:7]) in (10, 11, 12, 1, 2, 3, 4)
    end, who = min if cold or low and kind != "체감" else max, NAME[kind] + ("이" if kind == "바람" else "가")
    miss = d["빗나감"][kind if kind != "체감" else "추위" if cold else "더위"][i]
    memo = [credit, HOW[kind], f"{d['만든 날']}부터의 예상이고, 날마다 밤 9시쯤 새로 만듭니다. 2024년부터 2026년까지로 시험하면 이만큼 앞의 날은 평균 {miss}{'%포인트' if kind == '습도' else UNIT[kind]} 빗나갔습니다."]
    chart = {"꼴": "선", "제목": f"{day} {city} {NAME[kind]} 예상", "단위": UNIT[kind], "x": at, "값": [{"이름": "예상", "y": [round(x, 0 if kind == "습도" else 1) for x in line]}]}
    bars = lambda pairs, label: {"꼴": "막대", "제목": f"{day} {label} {NAME[kind]} 예상", "단위": UNIT[kind], "x": [k for k, _ in pairs], "값": [{"이름": "예상", "y": [round(x, 1) for _, x in pairs]}]}  # noqa: E731
    out = lambda text, label, c=chart: {"됨": True, "답": " ".join(text.split()), "읽은 뜻": f"{day} {label} {NAME[kind]} 예상", "메모": memo, "줄": [], "그래프": [c]}  # noqa: E731
    if part is None:  # 몇 시에 가장 센지
        if len(said) > 1 or where:
            return None
        end = min if low else max
        k = line.index(end(line))
        text = f"{day} {city}에서 {who} 가장 {WORD[kind][end is max]} 때는 {at[k]} 무렵으로 예상합니다. 그때 {_say(kind, line[k])}쯤입니다."
        if max(line) - min(line) < {"바람": .7, "습도": 8, "체감": 2}[kind]:
            return out(text + " 다만 하루 내내 거의 비슷합니다.", f"{city} 시각마다")
        k = line.index((max if end is min else min)(line))
        return out(text + f" 가장 {WORD[kind][end is min]} 때는 {at[k]} 무렵이고 {_say(kind, line[k])}쯤입니다.", f"{city} 시각마다")
    if isinstance(part, int):
        cells, label, near = [_at(rows, part, last)], f"{part}시쯤", [min(round(part / 3), 7)]
    else:
        cells, label, near = [rows[t // 3] for t in part], name if "부터" in name else f"{CALL.get(name, name)}({'~'.join(f'{t}시' for t in part)})", [t // 3 for t in part]
    pick = [None if None in c else sum(c) / len(c) if kind == "습도" else end(c) for c in zip(*cells)]  # 바람은 그때 가운데 센 쪽, 체감온도는 추운(더운) 쪽
    small = low or cold
    if len(said) > 1:
        pairs = sorted(((k, x) for k, s in said if (x := _mean(pick, [place[v] for v in s if v in place])) is not None), key=lambda p: p[1], reverse=not small)
        if len(pairs) < 2:
            return None
        text = f"{day} {label} {eun(NAME[kind])} " + ", ".join(f"{k} {_say(kind, x)}" for k, x in pairs) + "쯤으로 예상합니다."
        near_same = abs(pairs[0][1] - pairs[-1][1]) < {"습도": 3}.get(kind, .5)
        text += " 거의 같습니다." if near_same else f" {pairs[0][0]}에서 {'가장' if len(pairs) > 2 else '더'} {'약합니다' if small and kind == '바람' else '셉니다' if kind == '바람' else '낮습니다' if small else '높습니다'}."
        return out(text, label, bars(pairs, label))
    if where:
        order = sorted(((spots.short(d["지점"][k]), pick[k]) for k in here if pick[k] is not None), key=lambda p: p[1], reverse=not small)
        text = f"{day} {label} {f'{city}에서 ' if said else ''}{who} 가장 {WORD[kind][not small]} 곳은 {ro(order[0][0], f'({_say(kind, order[0][1])})')} 예상합니다."
        text += " 그다음은 " + ", ".join(f"{k}({_say(kind, x)})" for k, x in order[1:4]) + " 순입니다." if len(order) > 3 else ""
        return out(text, label, bars(order[:10], label))
    v = _mean(pick, here)
    note = {"바람": f"기상청이 쓰는 말로 바람이 {strong(v)}.", "습도": f"습도는 {damp(v)}입니다.", "체감": ""}[kind]
    text = f"{day} {label} {city}의 {eun(NAME[kind])} {_say(kind, v)}쯤으로 예상합니다{f'(관측 지점 {len(here)}곳 평균)' if len(here) > 1 else ''}. {note}"
    wide = d.get(f"{kind} 폭")
    if len(here) == 1 and wide and (w := max((x for t in near if (x := wide[i][t][here[0]]) is not None), default=None)) is not None:
        text += f" 실제 값은 열에 아홉 번꼴로 {_say(kind, max(v - w, 0))}에서 {_say(kind, min(v + w, 100))} 사이에 듭니다."
    k = line.index(end(line))
    if kind == "체감" and k not in near:
        text += f" 하루 가운데 가장 {WORD[kind][end is max]} 때는 {at[k]} 무렵입니다."
    if not said:
        text += " 큰 도시는 " + ", ".join(f"{c} {_say(kind, pick[place[c]])}" for c in spots.CITIES if c in place and pick[place[c]] is not None) + "쯤입니다."
    return out(text, f"{label} {city}")
