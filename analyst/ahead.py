"""갈래마다의 앞날: 첫 화면이 지금 값 바로 아래에 보일 한 줄, 그래프, 근거를 모은다.

예측은 여기서 만들지 않는다. 이미 나온 것(전력, 가격, 발전원, 날씨, 먼지, 집값, 출생, 회사 주가)과 part6_ahead/lines.py가 다달이 내는 것(ask/lines_ahead.json)을 한 꼴로 맞춘다.

한 줄: {이름, 카드, 근거, 글, 곁, 그림, 지금, 앞, 끝}
- 카드: 이 줄이 붙을 카드의 제목에 맞는 정규식. 맞는 카드가 없으면 화면이 카드를 하나 만든다
- 근거: 「모델」 「흐름」 「범위」 「계산」. 모델이 아닌 것을 모델 예상처럼 보이지 않게 하려고 늘 함께 싣는다
- 글: 지금 값 아래에 적을 문장. 곁: 어떻게 냈고 얼마나 빗나갔는지
- 그림: {보기, 꼴, 첫, 지난, 앞: [가운데, 아래, 위], 단위}. 없을 수 있다
갈래에 낼 앞날이 없으면 까닭을 적는다(NONE). 빈칸으로 두지 않는다.
"""

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

SHEET = "ask/lines_ahead.json"
NONE = {
    "전기/요금": "전기요금표는 정부와 한국전력이 정해서 앞날을 예상하지 않습니다. 새 요금표가 나오면 바로 바꿉니다.",
    "전기/전기차": "전기차 수는 2025년 4월 것 하나만 공개되어 있어 앞날을 예상할 수 없습니다. 새 자료가 나오면 다시 봅니다.",
    "동네/병원과 안전": "사고와 화재, 지진은 숫자가 한 해에 한 번만 나와 배울 자료가 적습니다. 그래서 앞날을 예상하지 않습니다.",
    "동네/밤과 휴일": "문을 여는 약국과 병원은 신고된 시간표라 앞날을 따로 예상하지 않습니다.",
    "동네/예산": "내년 예산은 구와 시의 의회가 정합니다. 예상하지 않고, 정해지면 싣습니다.",
    "지금/차와 자전거": "빈자리의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
    "지금/공항": "기다리는 시간의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
    "지금/도서관과 민원실": "남은 자리의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
}
CARD = {  # lines.py의 이름: [붙을 카드, 보는 법의 이름, 소수 자리]
    "은행 대출 금리": [r"^은행 대출 금리", "앞으로", 2], "주택담보대출 금리": [None, None, 2], "신용대출 금리": [None, None, 2], "은행 정기예금 금리": [r"^은행 정기예금", "예금 금리", 2], "저축은행 정기예금 금리": [r"^저축은행 정기예금", None, 2],
    "국고채 3년 금리": [r"^국고채 3년", None, 2], "한국은행 기준금리": [r"^한국은행 기준금리", None, 2],
    "소비자물가": [r"^물가, ", "앞으로 물가", 1], "실업률": [r"^실업률", "앞으로 실업률", 1], "청년 실업률": [None, None, 1], "고용률": [None, None, 1], "취업자": [None, "취업자", 0], "수출": [None, "수출", 0], "수입": [None, None, 0],
    "휘발유값": [r"^전국 휘발유값", "앞으로", 0], "경유값": [None, None, 0], "전국 땅값": [r"^전국 땅값", None, 1], "전국 미분양 주택": [r"^전국 미분양", None, 0], "아파트 전세가율": [r"^아파트 전세가율", "전세가율", 1],
    "1달러": [r"^환율", "앞으로", 0], "100엔": [r"^100엔", None, 0], "1유로": [r"^1유로", None, 0], "1위안": [r"^1위안", None, 1], "금 한 돈": [r"^금 한 돈", "앞으로", 0],
    "코스피": [r"^코스피(?! 200)", "앞으로", 0], "코스닥": [r"^코스닥", None, 0], "나스닥 100": [r"^나스닥 100", "앞으로", 0], "S&P 500": [r"^S&P 500", None, 0], "다우": [r"^다우", None, 0], "필라델피아 반도체": [r"^필라델피아", None, 0],
    "전국 주민등록 인구": [r"^전국 주민등록 인구", "앞으로", 0], "혼인": [r"혼인|결혼", "혼인", 0], "장바구니": [r"^먹거리 11가지", None, 0], "초등학생 수": [None, "초등학생", 0], "중학생 수": [None, "중학생", 0], "고등학생 수": [None, "고등학생", 0],
}
FLOW = {"해마다 이맘때만큼": "지난 열 해 동안 같은 때에 움직인 만큼을 이어 본 값", "지난 한 해만큼 또": "지난 한 해의 빠르기를 이어 본 값"}
WON = ("원",)


def day(s):
    d = date.fromisoformat(s)
    return f"{d.month}월 {d.day}일({'월화수목금토일'[d.weekday()]})"


def many(v):
    """사람 수처럼 큰 수는 만 단위로 읽는다."""
    return f"{v / 1e4:,.0f}만 " if v >= 1e6 else f"{v / 1e4:,.1f}만 " if v >= 1e5 else f"{round(v, -2):,.0f}"


def said(v, unit, dd):
    if unit in ("명", "호", "건"):
        return f"{many(v)}{unit}"
    if unit == "원" and v >= 1e5:
        return f"{round(v, -3):,.0f}원"
    return f"{v:,.{dd}f}{' ' if unit.startswith('억') else ''}{unit}".replace(" 억", "억")


def span(lo, hi, unit, dd):
    a, b = said(lo, unit, dd), said(hi, unit, dd)
    tail = next((u for u in ("만 명", "억 달러", unit) if u and a.endswith(u) and b.endswith(u)), "")
    return f"{a[:len(a) - len(tail)].strip()}~{b}"


def when(t, now):
    """「2027-03」 → 「3월」. 해가 다르면 해도 적는다. 이어진 겨울의 1 · 2월은 그대로 읽힌다."""
    y, _, m = t.partition("-")
    if not m:
        return f"{y}년"
    return f"{int(m)}월" if (int(y) - now.year) * 12 + int(m) - now.month < 11 else f"{y}년 {int(m)}월"


def gap(v, unit):
    return f"{v:.{2 if v < 1 else 1}f}{unit}"


def _marked(x):
    """실제로 내놓은 예상이 얼마나 맞았는지. 세 번은 채점한 뒤부터 말한다."""
    c = x.get("채점")
    return f" 여기에 내놓은 예상은 {c['번']}번 채점해 {c['든']}번이 범위 안에 들었습니다." if c and c["번"] >= 3 else ""


def basis(x):
    """어떻게 냈고 얼마나 빗나갔는지."""
    z, u = x["잰"], x["잰"].get("단위", "%")
    if x["갈래"] == "가능성":
        return f"직접 만든 모델의 예상입니다. 지난 10년을 달마다 되짚어 보니 가장 그럴듯하다고 본 쪽이 {z['맞힘']}% 맞았습니다. 늘 그대로라고 했다면 {z['늘 그대로']}%입니다."
    if x["갈래"] == "셈":
        return f"이미 태어난 아기 수로 계산한 값입니다. 같은 방법으로 지난 해들을 {z['달']}년 앞서 계산해 보니 평균 {gap(z['빗나감'], '%')} 빗나갔습니다."
    if x["갈래"] == "범위":
        years = max(1, round(z["번"] / 12))
        return f"모델의 예측이 아니라 지난 움직임으로 본 범위입니다. 지난 {years}년을 되짚어 보면 열에 여덟은 이만큼 안에서 움직였습니다. 여러 방법을 시험했지만 꾸준히 더 잘 맞는 것이 없어 범위만 보입니다." + _marked(x)
    head = "직접 만든 모델의 예상입니다." if x["갈래"] == "모델" else f"모델의 예측이 아니라 {FLOW[x['규칙']]}입니다."
    return f"{head} 지난 10년을 {'한 해' if z['달'] > 6 else '석 달'} 앞서 되짚어 보니 평균 {gap(z['빗나감'], u)} 빗나갔습니다. 지금 값이 그대로라고 봤다면 {gap(z['그대로'], u)}입니다." + _marked(x)


def pick(x, now):
    """문장에 적을 달. 오늘에서 석 달쯤 뒤, 인구와 학생 수는 가장 먼 것."""
    if len(x["앞"]) > 6 or x["갈래"] == "셈":
        return x["앞"][-1]
    y, m = map(int, x["때"].split("-"))
    n = (now.year - y) * 12 + now.month - m + 3
    return x["앞"][min(len(x["앞"]), max(1, n)) - 1]


def line(x, now):
    """lines.py의 한 지표를 화면의 한 줄로."""
    card, view, dd = CARD[x["이름"]]
    u, name = x["단위"], x["이름"]
    out = {"이름": name, "카드": card, "근거": {"셈": "계산", "가능성": "모델"}.get(x["갈래"], x["갈래"]), "곁": basis(x)}
    if x["갈래"] == "가능성":
        p = x["가능성"]
        first = max(p, key=p.get)
        out |= {"글": f"{when(x['끝'], now)}까지 그대로일 가능성은 {p['그대로']}%, 오를 가능성은 {p['오름']}%, 내릴 가능성은 {p['내림']}%로 봅니다.", "지금": said(x["값"], u, dd), "앞": f"{first} {p[first]}%" if first == "그대로" else f"{'오를' if first == '오름' else '내릴'} 가능성 {p[first]}%", "끝": when(x["끝"], now)}
        return out
    t, m, lo, hi = pick(x, now)
    rise = name in ("소비자물가", "전국 땅값")
    a, b = (said(m, u, dd) if m is not None else None), span(lo, hi, u, dd)
    out |= {"지금": said(x["값"], u, dd), "앞": f"{a}쯤" if a else b, "끝": when(t, now), "잰": [gap(x["잰"][k], x["잰"].get("단위", "%")) for k in ("빗나감", "그대로")] + [x["잰"].get("든 비율"), x.get("채점")]}
    if name == "전국 주민등록 인구":
        less = lambda v: abs(round(v - x["값"], -3))  # noqa: E731
        out["글"] = f"1년 뒤에는 지금보다 {less(m):,}명쯤 {'줄' if m < x['값'] else '늘'} 것으로 봅니다." + (f" 열에 여덟은 {less(lo):,}명 주는 것과 {less(hi):,}명 {'주' if hi < x['값'] else '느'}는 것 사이입니다." if lo < x["값"] else "")
        out["앞"] = f"{less(m):,}명 {'줄어듦' if m < x['값'] else '늘어남'}"
    elif rise:
        out["글"] = f"{when(t, now)}에는 한 해 전보다 {a}쯤 오를 것으로 봅니다. 열에 여덟은 {b} 사이입니다."
    elif a is None:
        out["글"] = f"{when(t, now)}에는 {b} 사이일 것으로 봅니다." + (" 오를지 내릴지는 예상하지 않습니다." if u in WON or not u else "")
    else:
        out["글"] = f"{when(t, now)}에는 {a}쯤으로 봅니다. " + ("" if x["갈래"] == "셈" else f"열에 여덟은 {b} 사이입니다.")
    if view and "지난" in x:
        k = 1e4 if u in ("명", "호", "건") and x["값"] >= 1e5 else 1
        n = lambda v: None if v is None else round(v / k, 2 if dd or k > 1 else 1)  # noqa: E731
        out["그림"] = {"보기": view, "꼴": "years" if len(x["때"]) == 4 else "month", "첫": x["지난"][0], "지난": [n(v) for v in x["지난"][1]], "앞": [[n(v) for v in r[1:]] for r in x["앞"]], "단위": ("만 " if k > 1 else "") + u, "자리": 1 if k > 1 else dd} | ({"지금": True} if x.get("날마다") else {})
    return out


def pay(rate, won=3e8, n=360):
    r = rate / 1200
    return won * r / (1 - (1 + r) ** -n)


def goods(rows, names, now):
    """품목 하나의 석 달 뒤. 지금을 100으로 둔 값이라 몇 % 달라질지로 적는다."""
    for x in rows:
        if x["이름"] in names:
            t, m, lo, hi = x["앞"][-1]
            way = lambda v: "지금과 비슷할" if abs(v - 100) < 1 else f"지금보다 {abs(v - 100):.0f}% {'오를' if v > 100 else '내릴'}"  # noqa: E731
            sign = lambda v: f"{v - 100:+.0f}%".replace("-", "−")  # noqa: E731
            text = f"{when(t, now)}에는 {way(m)} 것으로 봅니다. 열에 여덟은 {sign(lo)}~{sign(hi)}입니다." if m is not None else f"{when(t, now)}에는 지금보다 {sign(lo)}~{sign(hi)} 사이일 것으로 봅니다."
            yield x["이름"], text, x, sign(m) if m is not None else f"{sign(lo)}~{sign(hi)}", when(t, now)


def days(d, root, now):
    """이미 내고 있는 예측을 그 지표가 있는 갈래에 붙인다."""
    out, today = {}, now.date().isoformat()
    put = lambda path, name, card, text, note, now_=None, then=None, end=None, pic=None, kind="모델": out.setdefault(path, []).append({"이름": name, "카드": card, "근거": kind, "글": text, "곁": note} | {k: v for k, v in (("지금", now_), ("앞", then), ("끝", end), ("그림", pic)) if v})  # noqa: E731
    mw = lambda v: f"{round(v, -2):,.0f}"  # noqa: E731
    soon = [r for r in d.get("앞으로") or [] if r[0] > today]
    if soon:
        r = soon[0]
        put("전기/사용량", "전국 전력 사용", r"^전국 전력 사용", f"{day(r[0])}에는 {r[2]}시쯤 최대 {mw(r[1])}MW로 봅니다. 열에 아홉은 {mw(r[3])}~{mw(r[4])}MW 사이입니다.", "직접 만든 모델의 예상입니다. 맞힌 기록은 「예상」에 있습니다.", d.get("수요") and f"{d['수요']['값']:,}MW", f"최대 {mw(r[1])}MW", day(r[0]),
            {"보기": "앞으로 며칠", "꼴": "days", "첫": r[0], "지난": [], "앞": [x[1:2] + x[3:5] for x in soon], "단위": "MW", "자리": 0} if len(soon) > 1 else None)
    p = d.get("가격") or {}
    if p.get("예측"):
        f, a = p["예측"], p.get("실제")
        mean = lambda v: sum(v) / len(v)  # noqa: E731
        put("전기/도매가격", "전기 도매가격", r"도매가격", f"{day(f['날짜'])}에는 평균 {mean(f['값']):.1f}원으로 봅니다.", "직접 만든 모델의 예상입니다. 맞힌 기록은 「예상」에 있습니다.", a and f"{mean(a['값']):.1f}원", f"{mean(f['값']):.1f}원", day(f["날짜"]))
    path = Path(root) / "ask/gen_mix.json"
    if path.exists() and d.get("발전원"):
        g = json.loads(path.read_text(encoding="utf-8"))["날"]
        rows = [k for k in sorted(g) if k >= today][:7]

        def part(k, n):  # 석탄 · 가스 · 원자력은 GW, 「비중」은 석탄과 가스가 모두에서 차지하는 몫(%)이다. 둘로 그 시각의 모두를 되짚는다
            v = g[k]
            return 100 * sum(v[n]) / sum((c + s) / p * 100 for c, s, p in zip(v["석탄"], v["가스"], v["비중"]))
        if rows:
            k = rows[1] if len(rows) > 1 else rows[0]
            one = {n: part(k, n) for n in ("석탄", "가스", "원자력")}
            top = max(one, key=one.get)
            was = {r[0]: r[1] for r in d["발전원"]["비중"]}
            put("전기/발전원", "전기를 만드는 것", r"무엇으로 만들었나", f"{day(k)}에는 " + ", ".join(f"{n} {v:.0f}%" for n, v in sorted(one.items(), key=lambda r: -r[1])) + "로 봅니다. 나머지는 태양광과 바람, 물입니다.", "직접 만든 모델의 예상입니다. 석탄과 가스를 더한 몫은 시간마다 평균 1.4%p쯤 빗나갑니다.",
                was.get(top) and f"{top} {was[top]:.0f}%", f"{top} {one[top]:.0f}%", day(k), len(rows) > 1 and {"보기": "앞으로 며칠", "꼴": "days", "첫": rows[0], "여럿": [[n, [round(part(r, n), 1) for r in rows]] for n in one], "단위": "%", "자리": 0})
    h = d.get("집값 예상")
    if h:
        say = lambda v: "지금과 비슷할" if abs(v) < .3 else f"{abs(v):.1f}% {'오를' if v > 0 else '내릴'}"  # noqa: E731
        for i, (k, v) in enumerate(h["시도"].items()):
            put("집값/매매", f"{k} 아파트값", r"아파트 한 채 값$" if i == 0 else rf"^{k} 아파트값", f"{k}은 석 달 뒤 {say(v[0])} 것으로 봅니다. 열에 아홉은 이보다 {h['폭']['시도']}%p 안으로 빗나갔습니다.".replace("경기은", "경기는"), "직접 만든 모델의 예상입니다. 빗나가는 폭이 커서 방향도 틀릴 수 있습니다. 자세한 것은 「앞으로」에 있습니다.", None, f"{v[0]:+.1f}%".replace("-", "−"), h["뒤"])
    e = (d.get("생활") or {}).get("출생 예상")
    if e:
        n = e["곳"][0]
        put("동네/출생", "태어나는 아기", r"^태어난 아기|아기", f"앞으로 열두 달에는 약 {n[1]:,}명으로 봅니다. 지난 열두 달보다 {abs(n[2])}% {'많습니다' if n[2] > 0 else '적습니다'}.", f"직접 만든 모델의 예상입니다. 열에 아홉은 {e['폭']}%p 안으로 빗나가, 늘지 줄지도 틀릴 수 있습니다.", None, f"{n[1]:,}명", e["끝"] + "까지")
    f = d.get("회사 예상")
    if f:
        price = {r[0]: r[1] for r in (d.get("종목") or {}).get("종목", [])}
        for r in f["곳"]:
            if r[0] in price:
                a, b = (f"{round(price[r[0]] * (1 + v / 100), -2):,.0f}" for v in r[1:3])
                put("경제/회사 주가", r[0], rf"^{r[0]}, " if r is not f["곳"][0] else rf"^(?:{r[0]}|시가총액이 큰)", f"{'' if r is not f['곳'][0] else r[0] + ' 주가는 '}한 달 뒤에는 {a}~{b}원 사이일 것으로 봅니다. 오를지 내릴지는 예상하지 않습니다.", "직접 만든 모델이 본 움직일 폭입니다. 열에 여덟쯤이 이 안에 듭니다. 사거나 팔라는 뜻이 아닙니다.", *((f"{price[r[0]]:,}원", f"{a}~{b}원", "한 달 뒤") if r is f["곳"][0] else ()))  # 나머지는 고를 때만 보인다
    w = d.get("날씨") or {}
    t = [r for r in w.get("예상") or [] if r[0] > today]
    if t:
        put("날씨/지난 날씨", "전국 평균기온", r"전국 평균기온$", f"{day(t[0][0])}에는 {t[0][1]:.1f}°C로 봅니다. 열에 아홉은 {t[0][2]}°C 넘게 빗나가지 않았습니다.".replace("-", "−"), "여러 나라의 예보를 섞고 관측에 맞춰 고친 값입니다.", f"{w['날'][-1][1]}°C".replace("-", "−"), f"{t[0][1]:.1f}°C".replace("-", "−"), day(t[0][0]),
            len(t) > 1 and {"보기": "앞으로 며칠", "꼴": "days", "첫": t[0][0], "지난": [], "앞": [[r[1], round(r[1] - r[2], 1), round(r[1] + r[2], 1)] for r in t], "단위": "°C", "자리": 1})
    a = (d.get("먼지 예상") or {}).get("날") or {}
    k = next((k for k in sorted(a) if k > today), None)
    if k and "서울" in a[k]:
        v = a[k]["서울"]
        put("날씨/미세먼지", "서울 초미세먼지", r"^지금 초미세먼지", f"{day(k)} 서울은 하루 평균 {v[0]:.0f}µg/m³로 봅니다. 대개 {v[1]}~{v[2]} 사이입니다.", "직접 만든 모델의 예상입니다. 다른 곳은 「내일 예상」에 있습니다.", None, f"{v[0]:.0f}µg/m³", day(k))
    return out


def build(root, now, d):
    """{갈래: {줄: [...], 까닭: 글}}. d는 today.json에 실을 나머지."""
    out = {k: {"줄": v} for k, v in days(d, root, now).items()}
    path = Path(root) / SHEET
    rows = json.loads(path.read_text(encoding="utf-8"))["지표"] if path.exists() else []
    for x in rows:
        if x["이름"] in CARD:
            out.setdefault(x["길"], {"줄": []})["줄"].append(line(x, now))
    by = {x["이름"]: x for x in rows}
    order = list(CARD)
    for v in out.values():
        v["줄"].sort(key=lambda x: order.index(x["이름"]) if x["이름"] in order else -1)
    home = by.get("주택담보대출 금리")
    if home and d.get("대출"):
        t, _, lo, hi = pick(home, now)
        man = lambda r: round(pay(r) / 1e4)  # noqa: E731
        out["집값/대출"] = {"줄": [{"이름": "3억 원을 빌려 30년 동안 갚는 돈", "카드": r"^3억 원을", "근거": "범위", "글": f"{when(t, now)}에 빌리면 한 달에 {man(lo)}만~{man(hi)}만 원일 것으로 봅니다.", "곁": basis(home) + " 주택담보대출 금리의 범위로 계산했습니다.", "지금": f"{man(home['값'])}만 원", "앞": f"{man(lo)}만~{man(hi)}만 원", "끝": when(t, now)}]}
        out["집값/대출"]["줄"].insert(0, line(home, now) | {"카드": r"값의 절반을 빌리면$", "글": "주택담보대출 금리는 " + line(home, now)["글"]})
    cost = d.get("장바구니")
    if cost and rows:
        box = out.setdefault("경제/장바구니", {"줄": []})["줄"]
        for (name, text, x, then, end), card in ((g, c) for names, c in ((("달걀",), r"^달걀 한 판"), (("국산돼지고기",), r"^삼겹살"), ([cost["채소"]["오른"][0][0]] if cost["채소"]["오른"] else [], r"많이 .*채소$"), ([cost["과일"]["내린"][0][0]] if cost["과일"]["내린"] else [], r"많이 .*과일$")) for g in goods(rows, names, now)):
            label = "돼지고기" if name == "국산돼지고기" else name
            box.append({"이름": label, "카드": card, "근거": x["갈래"], "글": f"{label}값은 {text}", "곁": basis(x), "앞": then, "끝": end})
        rest = [g for g in goods(rows, [x["이름"] for x in rows if x.get("품목") and x["갈래"] == "흐름"], now)]
        if rest:
            out["경제/장바구니"]["품목"] = {"끝": rest[0][4], "값": sorted([[("돼지고기" if n == "국산돼지고기" else n), round(x["앞"][-1][1] - 100, 1)] for n, _, x, _, _ in rest], key=lambda r: -r[1])}
    for k, v in NONE.items():
        out.setdefault(k, {"줄": []})["까닭"] = v
    return out
