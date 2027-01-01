"""「내일 오존 어때?」 「오늘 서울 오존주의보 뜰까?」 「작년 오존 심한 날 며칠이야?」

앞날은 part4_forecast/ozone.py가 자정 뒤에 남기는 ask/ozone.json(시도 17곳, 엿새 뒤까지)이다. 지금 잰 오존은 자료에 없어 오늘의 예측으로 답하고 그렇다고 밝힌다.
지난 일은 확정자료로 센 해마다의 날수와 달마다의 평균으로 답한다. 값은 ppb로 오고 ppm으로 말한다.
"""

import re
from datetime import datetime, timedelta

from . import air
from .live import SIDO
from .money import _table
from .spare import Asked

PLACES = "서울 인천 경기 강원 충북 충남 세종 대전 전북 전남 광주 경북 대구 경남 부산 울산 제주".split()
SHEET = "ask/ozone.json"
WORD = r"오존(?!\s*(?:층|살균|발생기|세탁|수|소독|냄새))"
GRADES = [(30.5, "좋음"), (90.5, "보통"), (150.5, "나쁨"), (1e9, "매우 나쁨")]
ALERT = "오존주의보 기준(한 시간 평균 0.12ppm)"
PAST = r"작년|지난해|재작년|올해|그동안|역대|최근\s*몇\s*년|(?<!\d)20\d\d\s*년?"
SEASON = r"언제\S*\s*(?:제일|가장|많|높|심)|(?:제일|가장)\s*(?:많|높|심|나쁜)\S*\s*(?:때|달|철|계절)|몇\s*월|무슨\s*(?:달|계절)|어느\s*(?:달|계절)|(?:봄|여름|가을|겨울)(?:에|철|이|엔)"
MEAN = r"기준|뜻|무슨\s*말|뭐야|뭔가|이란|무엇|왜\s|위험|해로|몸에"
SAID = rf"{WORD}|주의보|경보|예보|예측|농도|수치|뜰까\S*|떠\S*|뜨\S*|뜬\S*|내릴까\S*|내려\S*|발령\S*|높을까\S*|심할까\S*|올라\S*|조심\S*|위험\S*"
CREDIT = "미국 해양대기청의 날씨 · 에어로졸 예보와 국립환경과학원 확정 측정값(2023~2025년)으로 배운 AI"
ASKS = ["내일 서울 오존 어때?", "내일 미세먼지 어때?", "오존은 몇 월에 제일 높아?"]


def grade(v):
    return next(name for top, name in GRADES if v < top)


def ppm(v):
    return f"{v / 1000:.3f}"


def _no(text):
    return {"됨": False, "답": text, "예시": ASKS[:2]}


def _ok(text, read, memo, lines=(), chart=None):
    return {"됨": True, "답": " ".join(text.split()), "읽은 뜻": read, "메모": memo, "줄": list(lines), "그래프": [chart] if chart else [], "예시": ASKS}


def found(q, files):
    """질문의 시도들과, 시도보다 작은 곳을 말했는지, 모르는 곳을 말했는지."""
    names, out, small = files.get("ev/places.json"), [], False
    clean = re.sub(rf"{SAID}|{air.AHEAD}|{air.OUT}|{air.LATER}|{air.SKY}|{PAST}", " ", q)
    if not names:
        return [k for k in PLACES if re.search(rf"(?<![가-힣]){k}", clean)], False, False
    for part in re.split(air.PAIR, clean):
        a = Asked(part, names)
        if a.lost:
            return [], False, True
        if a.any:
            city = air.merged(a, part, names)
            got = [city] if city else air.zones(a.at[0][0] if a.at else "", a.side, SIDO.values(), names)
            out += [{"경기남부": "경기", "경기북부": "경기", "영서": "강원", "영동": "강원"}.get(k, k) for k in got]
            small |= bool(a.at) and not city
    return list(dict.fromkeys(out)), small, False


def years(q, d, places, today):
    """지난 해마다 기준을 넘은 날수."""
    t, have = d["넘은 날"], sorted({y for v in d["넘은 날"].values() for y in v})
    want = [m for m in re.findall(r"20\d\d", q)] + [str(today.year - n) for n, w in ((0, r"올해"), (1, r"(?<!재)작년|지난해"), (2, r"재작년")) if re.search(w, q)]
    got = [y for y in want if y in have]
    front = "" if got or not want else f"{want[0]}년의 확정된 오존 값은 아직 공개되지 않아 {have[-1]}년까지의 값으로 답합니다. "
    got = got or have
    if places:
        text = ". ".join(f"{p}에서 측정소 한 곳이라도 {ALERT}에 이른 날은 " + ", ".join(f"{y}년 {t[p][y]}일" for y in got) for p in places) + "입니다."
    else:
        y = got[-1]
        top = sorted(t, key=lambda k: -t[k][y])
        text = f"{y}년에 측정소 한 곳이라도 {ALERT}에 이른 날이 가장 많은 곳은 {top[0]}({t[top[0]][y]}일)입니다. 그다음은 " + ", ".join(f"{k}({t[k][y]}일)" for k in top[1:4]) + " 순입니다. 측정소가 많은 곳일수록 날수도 많아집니다."
    return _ok(front + text + " 주의보를 실제로 몇 번 냈는지는 자료에 없습니다.", f"{' · '.join(places) or '전국'}의 오존이 높았던 날", ["출처: 국립환경과학원 대기오염도 확정자료"],
               _table(["곳", *(f"{y}년" for y in have)], [(k, *(f"{t[k][y]}일" for y in have)) for k in (places or sorted(t, key=lambda k: -t[k][have[-1]]))]))


def months(d, places):
    """달마다의 평균."""
    v = d["달마다"]
    name = places[0] if len(places) == 1 else "전국"
    m = v[name] if name in v else [sum(x[i] for x in v.values()) / len(v) for i in range(12)]
    top, low = max(range(12), key=lambda i: m[i]), min(range(12), key=lambda i: m[i])
    return _ok(f"{name}의 오존은 {top + 1}월에 가장 높습니다. 하루 가운데 가장 높은 때의 값이 {top + 1}월에는 평균 {ppm(m[top])}ppm, 가장 낮은 {low + 1}월에는 {ppm(m[low])}ppm이었습니다. 햇볕이 강하고 더운 한낮에 많이 생기고, 장마철인 7월에는 낮아지는 편입니다.",
               f"{name}의 달마다 오존", ["출처: 국립환경과학원 대기오염도 확정자료(2023~2025년)", "측정소마다 하루 가운데 가장 높은 한 시간 값을 평균했습니다."], (),
               {"꼴": "막대", "제목": f"{name}의 달마다 오존(하루 최고)", "단위": "ppm", "x": [f"{i + 1}월" for i in range(12)], "값": [{"이름": "평균", "y": [round(x / 1000, 3) for x in m]}]})


def ahead(q, d, places, small, today):
    """오늘부터 엿새 뒤까지의 예측."""
    now = re.search(r"지금|현재|실시간|방금", q)
    want, far = air.days(q, today) if re.search(rf"{air.AHEAD}|글피|주말|다음|요일|뒤|예보", q) else ([today], False)
    if far and not re.search(r"다음\s*주", q):
        want = [today + timedelta(days=n) for n in range(7)]
    have = [x for x in sorted(set(want)) if f"{x:%Y-%m-%d}" in d["날"]]
    last = datetime.strptime(max(d["날"]), "%Y-%m-%d").date()
    if not have:
        return _no(f"오존 예측은 {air.called(last, today)}까지만 있습니다." if want and min(want) > last else "오존 예측을 아직 받지 못했습니다. 예측은 하루에 한 번, 자정이 지나 새로 만듭니다.")
    day = lambda x: d["날"][f"{x:%Y-%m-%d}"]  # noqa: E731
    front = "지금 잰 오존은 자료에 없어 오늘의 예측으로 답합니다. " if now else "오존은 하루에 하나씩 예측해 시간마다 나누어 답하지 못합니다. " if re.search(air.LATER, q) else ""
    front += f"예측은 구나 시마다 하지 않아 {' · '.join(places)} 전체로 답합니다. " if small else ""
    rows = [(air.called(x, today), k, ppm(day(x)[k][0]), f"{ppm(day(x)[k][1])}~{ppm(day(x)[k][2])}", grade(day(x)[k][0]), f"{day(x)[k][3]}%") for x in have for k in (places or sorted(day(x), key=lambda k: -day(x)[k][0]))]
    top = [(x, k, *day(x)[k]) for x in have for k in (places or day(x))]
    worst, risk = max(top, key=lambda r: r[2]), max(top, key=lambda r: r[5])
    who = lambda r: " ".join(w for w in (air.called(r[0], today) if len(have) > 1 else "", r[1] if len(places) != 1 else "") if w)  # noqa: E731
    span = air.called(have[0], today) + (f"부터 {air.called(have[-1], today)}까지" if len(have) > 1 else "")
    if len(top) == 1:
        text = f"{span} {worst[1]}의 오존은 가장 높을 때 {ppm(worst[2])}ppm쯤으로 예측합니다. 「{grade(worst[2])}」에 드는 값입니다. 열에 아홉은 {ppm(worst[3])}~{ppm(worst[4])}ppm에 듭니다."
    elif places:
        text = f"{span} {'' if len(places) > 1 else places[0] + '의 '}오존은 가장 높을 때 " + ", ".join(f"{who(r)} {ppm(r[2])}ppm" for r in top) + f"쯤으로 예측합니다. {'모두 ' if len({grade(r[2]) for r in top}) == 1 else '가장 높은 값은 '}「{grade(worst[2])}」에 듭니다."
    else:
        text = f"{span} 오존이 가장 높을 곳은 {who(worst)}이고, 가장 높을 때 {ppm(worst[2])}ppm쯤으로 예측합니다. 「{grade(worst[2])}」에 드는 값입니다."
    if risk[5] >= 5 or "주의보" in q or "경보" in q:
        where = "어느 시도든" if not places and risk[5] < 1 else f"{who(risk) or risk[1]}에서"
        text += f" {where} 측정소 한 곳이라도 {ALERT}에 이를 가능성은 " + (f"{risk[5]}%입니다." if risk[5] >= 1 else "1%가 되지 않습니다.") + (" 오존주의보를 지금 냈는지는 자료에 없습니다." if re.search("주의보|경보", q) else "")
    if worst[2] >= 90.5 or risk[5] >= 30:
        text += " 오존은 햇볕이 강한 오후 2시부터 5시 사이에 높으니 그때의 바깥 운동은 줄이시는 것이 좋습니다."
    text += f" {air.called(last, today)} 뒤는 아직 예측이 없습니다." if want and max(want) > last else ""
    start = datetime.strptime(d["만든 날"], "%Y-%m-%d").date()
    miss = [d["빗나감"][(x - start).days] for x in have if 0 <= (x - start).days < len(d["빗나감"])]
    memo = [f"출처: {CREDIT}({d['만든 날']}에 예측)", "하루 가운데 가장 높은 한 시간 값을 시도 안의 측정소마다 구해 평균한 것입니다. 0.030ppm까지가 「좋음」, 0.090까지가 「보통」, 0.150까지가 「나쁨」입니다."]
    memo += [f"2025년으로 시험했을 때 평균 {ppm(max(miss))}ppm 빗나갔습니다. 그달 평균으로 짐작하면 0.010ppm 빗나갑니다. 주의보 기준을 넘은 날은 셋에 하나쯤만 50% 넘게 미리 말했습니다."] if miss else []
    chart = {"꼴": "선", "제목": f"{places[0]}의 오존 예측(하루 최고)", "단위": "ppm", "x": [f"{x:%m-%d}" for x in have], "값": [{"이름": "예측", "점선": True, "y": [round(day(x)[places[0]][0] / 1000, 3) for x in have]}]} if len(places) == 1 and len(have) > 2 else None
    return _ok(front + text, f"{span} {' · '.join(places) or '전국'}의 오존 예측", memo, _table(["날", "곳", "예측(ppm)", "범위", "등급", "주의보 기준에 이를 가능성"], rows) if len(rows) > 1 else (), chart)


def reply(q, data, now):
    if data.live is None or not now or not re.search(WORD, q):
        return None
    today = now.date()
    if re.search(MEAN, q) and not re.search(rf"{PAST}|오늘|내일|모레|지금", q):
        return _ok("오존은 자동차와 공장에서 나온 물질이 강한 햇볕을 받아 생기는 기체입니다. 눈과 목을 자극하고 마스크로는 걸러지지 않습니다. 한 시간 평균이 0.12ppm 이상이면 오존주의보, 0.3ppm 이상이면 경보, 0.5ppm 이상이면 중대경보를 냅니다. 0.030ppm까지가 「좋음」, 0.090ppm까지가 「보통」입니다.",
                   "오존의 뜻과 기준", ["기준: 대기환경보전법 시행규칙(경보), 에어코리아(등급)"])
    q = re.sub(r"내일\s*모레", "모레", air.dated(q, today))
    if re.search(r"어제|그제|그저께|지난\s*(?:주|달)|저번|이번\s*달|[었았]", q) and not re.search(PAST, q):
        return _no("지난 며칠의 오존은 자료에 없습니다. 확정된 값은 한 해 단위로 나오며 2025년까지 있습니다. 「내일 오존 어때?」나 「2025년 서울 오존 심한 날 며칠이야?」는 답할 수 있습니다.")
    d = data.live.get(SHEET)
    if not d or not d.get("날"):
        return _no("오존 예측을 아직 받지 못했습니다. 예측은 하루에 한 번, 자정이 지나 새로 만듭니다.")
    places, small, lost = found(q, data.live)
    if lost:
        return _no("어느 곳인지 찾지 못했습니다. 시나 도의 이름을 넣어 물어보세요. 예: 「내일 서울 오존 어때?」")
    if re.search(PAST, q):
        return years(q, d, places, today)
    if re.search(SEASON, q) and not re.search(r"오늘|내일|모레|지금|이번\s*주|다음\s*주", q):
        return months(d, places)
    if d["만든 날"] < f"{today - timedelta(days=1):%Y-%m-%d}":
        return _no("오늘의 오존 예측을 아직 만들지 못했습니다. 예측은 하루에 한 번, 자정이 지나 새로 만듭니다.")
    r = ahead(q, d, places, small, today)
    if r["됨"] and re.search(r"미세|먼지|황사", q):  # 「서울 미세먼지랑 오존 어때?」는 둘 다 답한다
        dust = air.reply(re.sub(r"\s+", " ", re.sub(rf"(?:이?랑|하고|와|과)?\s*{WORD}(?:이?랑|하고|와|과|은|는|이|가)?", " ", q)).strip(), data.live, now)
        if dust and dust["됨"]:
            r |= {"답": f"{r['답']} {dust['답']}", "메모": r["메모"] + dust["메모"]}
    return r
