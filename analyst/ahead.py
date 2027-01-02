"""갈래마다의 앞날: 첫 화면이 지금 값 바로 아래에 보일 한 줄, 그래프, 근거를 모은다.

예측은 여기서 만들지 않는다. 이미 나온 것(전력, 가격, 발전원, 날씨, 먼지, 집값, 출생, 회사 주가)과 part6_ahead/lines.py가 다달이 내는 것(ask/lines_ahead.json)을 한 꼴로 맞춘다.

한 줄: {이름, 카드, 근거, 글, 곁, 그림, 지금, 앞, 끝, 폭, 짧게, 못함}
- 카드: 이 줄이 붙을 카드의 제목에 맞는 정규식. 맞는 카드가 없으면 화면이 카드를 하나 만든다
- 근거: 「모델」 「흐름」 「범위」 「계산」. 모델이 아닌 것을 모델 예상처럼 보이지 않게 하려고 늘 함께 싣는다
- 화면은 예상을 글로 늘어놓지 않고 지난 값의 그래프에서 이어 그린다(우준 1/1 「예상치를 그래프의 연장선 처럼 그리는게 보기 편하지 않아?」). 글자는 「끝」과 「앞」, 「폭」만 짧게 적는다. 「짧게」가 있으면 「앞」 대신 적는다
- 글: 답과 화면 읽어 주는 프로그램이 읽는 문장. 곁: 어떻게 냈고 얼마나 빗나갔는지. 못함: 되짚어 보면 「지금 값 그대로」보다 더 빗나간 것
- 그림: {보기, 꼴, 첫, 지난, 앞: [가운데, 아래, 위], 되짚음, 단위, 자리}. 첫은 지난 값의 첫 달이나 날. 보기가 있으면 그 이름의 큰 그래프가 되고, 없으면 작은 그림만 된다. 되짚음은 지난 값과 같은 길이로, 그때 미리 냈을 예상이다(옮김이 있으면 그때의 값을 거의 그대로 내놓은 것)
  걸음(달 수)이 있으면 그만큼씩 건너뛴 달이고, 여럿이면 [[이름, 지난 값과 예상을 이은 값]]과 지난 값의 수(지난수)를 쓴다
갈래에 낼 앞날이 없으면 까닭을 적는다(NONE). 빈칸으로 두지 않는다.
"""

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from . import store
from .ask.facts import josa

SHEET = "ask/lines_ahead.json"
NONE = {
    "전기/요금": "전기요금표는 정부와 한국전력이 정해서 앞날을 예상하지 않습니다. 새 요금표가 나오면 바로 바꿉니다.",
    "전기/전기차": "전기차 수는 2025년 4월 것 하나만 공개되어 있어 앞날을 예상할 수 없습니다. 새 자료가 나오면 다시 봅니다.",
    "동네/병원과 안전": "독감은 가장 심한 때가 해마다 11월에서 2월까지 달라서, 의사 수와 사고, 화재는 숫자가 한 해에 한 번만 나와서 앞날을 예상하지 않습니다.",
    "동네/밤과 휴일": "문을 여는 약국과 병원은 신고된 시간표라 앞날을 따로 예상하지 않습니다.",
    "동네/예산": "내년 예산은 구와 시의 의회가 정합니다. 예상하지 않고, 정해지면 싣습니다.",
    "지금/차와 자전거": "빈자리의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
    "지금/공항": "기다리는 시간의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
    "지금/도서관과 민원실": "남은 자리의 앞날은 2027년 2월 말부터 예상할 수 있습니다. 그때 두 달치 기록이 모입니다.",
}
CARD = {  # lines.py의 이름: [붙을 카드, 큰 그래프로 볼 때의 이름, 소수 자리]
    "은행 대출 금리": [r"^은행 대출 금리", "대출", 2], "주택담보대출 금리": [None, "주택담보대출", 2], "신용대출 금리": [None, None, 2], "은행 정기예금 금리": [r"^은행 정기예금", "예금", 2], "저축은행 정기예금 금리": [r"^저축은행 정기예금", None, 2],
    "한국은행 기준금리": [r"^한국은행 기준금리", "기준금리", 2], "국고채 3년 금리": [r"^국고채 3년", "국고채", 2],
    "소비자물가": [r"^물가, ", "물가", 1], "실업률": [r"^실업률", "실업률", 1], "청년 실업률": [None, "청년 실업률", 1], "고용률": [None, None, 1], "취업자": [None, "취업자", 0], "수출": [None, "수출", 0], "수입": [None, "수입", 0],
    "휘발유값": [r"^전국 휘발유값", "휘발유", 0], "경유값": [None, "경유", 0], "전국 땅값": [r"^전국 땅값", None, 1], "전국 미분양 주택": [r"^전국 미분양", None, 0], "아파트 전세가율": [r"^아파트 전세가율", "전세가율", 1],
    "1달러": [r"^환율", "1달러", 0], "100엔": [r"^100엔", "100엔", 0], "1유로": [r"^1유로", "1유로", 0], "1위안": [r"^1위안", "1위안", 1], "금 한 돈": [r"^금 한 돈", "금 한 돈", 0],
    "코스피": [r"^코스피(?! 200)", "코스피", 0], "코스닥": [r"^코스닥", "코스닥", 0], "나스닥 100": [r"^나스닥 100", "나스닥 100", 0], "S&P 500": [r"^S&P 500", "S&P 500", 0], "다우": [r"^다우", "다우", 0], "필라델피아 반도체": [r"^필라델피아", "반도체", 0],
    "전국 주민등록 인구": [r"^전국 주민등록 인구", "전국 인구", 0], "혼인": [r"혼인|결혼", "혼인", 0], "장바구니": [r"^먹거리 11가지", "먹거리 11가지", 0], "초등학생 수": [None, "초등학생", 0], "중학생 수": [None, "중학생", 0], "고등학생 수": [None, "고등학생", 0],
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
        return f"직접 만든 모델의 예상치일 뿐입니다. 지난 10년을 달마다 되짚어 보니 가장 그럴듯하다고 본 쪽이 {z['맞힘']}% 맞았습니다. 늘 그대로라고 했다면 {z['늘 그대로']}%입니다." + _marked(x)
    if x["갈래"] == "셈":
        return f"이미 태어난 아기 수로 계산한 값입니다. 같은 방법으로 지난 해들을 {z['달']}년 앞서 계산해 보니 평균 {gap(z['빗나감'], '%')} 빗나갔습니다."
    if x["갈래"] == "범위":
        years = max(1, round(z["번"] / 12))
        return f"모델의 예측이 아니라 지난 움직임으로 본 범위입니다. 지난 {years}년을 되짚어 보면 열에 여덟은 이만큼 안에서 움직였습니다. 모델이 배우기에는 아직 자료가 모자라 범위만 보입니다." + _marked(x)
    head = "직접 만든 모델의 예상치일 뿐입니다." if x["갈래"] == "모델" else f"예상치일 뿐이고, 모델의 예측이 아니라 {FLOW[x['규칙']]}입니다."
    past = f"{max(1, round(z.get('번', 120) / 12))}년"
    lost = " 그대로라고 보는 것보다 아직 잘 맞지 않으니 참고만 하세요." if worse(x) else ""
    hit, up = z.get("방향") or (None, None)  # 늘 오르던 때에는 늘 오른다고만 해도 많이 맞는다. 그것과 함께 적는다
    way = f" 오를지 내릴지는 {hit}% 맞혔습니다. 늘 {'오른다' if up >= 50 else '내린다'}고 했다면 {max(up, 100 - up)}%입니다." if hit is not None else ""
    won = z.get("든 비율")  # 열에 여덟이 든다고 잡은 범위가 실제로는 좁았던 것
    thin = f" 그때그때 미리 잡았을 범위에 실제로 든 것은 {won}%라, 범위보다 더 빗나갈 수 있습니다." if won is not None and won < 70 else ""
    return f"{head} 지난 {past}을 {'한 해' if z['달'] > 6 else '석 달'} 앞서 되짚어 보니 평균 {gap(z['빗나감'], u)} 빗나갔습니다. 지금 값이 그대로라고 봤다면 {gap(z['그대로'], u)}입니다.{lost}{way}{thin}" + _marked(x)


def quick(x, now):
    """20일까지의 값으로 그 달 전체를 어림한 것(수출과 수입)."""
    z = x.get("속보")
    if not z:
        return ""
    m = when(z["달"], now)
    return f" {m}은 관세청이 낸 1일부터 20일까지의 {x['이름']} {said(z['20일'], x['단위'], 0)}로 한 달 전체를 {said(x['앞'][0][1], x['단위'], 0)}쯤으로 어림했습니다. 이 방법은 지난 {round(z['번'] / 12)}년 동안 평균 {gap(z['빗나감'], '%')} 빗나갔습니다."


def worse(x):
    """되짚어 보면 「지금 값 그대로」보다 더 빗나간 것. 숨기지 않고 그렇다고 적는다."""
    return x["갈래"] == "모델" and x["잰"]["빗나감"] >= x["잰"]["그대로"]


def moved(x):
    """앞서 냈을 예상이 그때의 값을 거의 그대로 옮긴 것인지(환율). 그러면 예상의 선이 실제 선을 뒤로 민 모양이 되어, 뒤따라 맞힌 것처럼 보인다(우준 1/2)."""
    old, n = x["지난"][1], x["잰"]["달"]
    t = [(b, now, was) for b, now, was in zip(x["되짚음"][n:], old[n:], old) if None not in (b, now, was)]
    return bool(t) and sum(abs(b - was) for b, _, was in t) < .1 * sum(abs(now - was) for _, now, was in t)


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
        out |= {"폭": f"오름 {p['오름']}%, 내림 {p['내림']}%", "글": f"{when(x['끝'], now)}까지 그대로일 가능성은 {p['그대로']}%, 오를 가능성은 {p['오름']}%, 내릴 가능성은 {p['내림']}%로 봅니다.", "지금": said(x["값"], u, dd), "앞": f"{first} {p[first]}%" if first == "그대로" else f"{'오를' if first == '오름' else '내릴'} 가능성 {p[first]}%", "끝": when(x["끝"], now)}
        if x.get("앞"):
            out["그림"] = drawn(x, view, dd)
        return out
    t, m, lo, hi = pick(x, now)
    rise = name in ("소비자물가", "전국 땅값")
    a, b = (said(m, u, dd) if m is not None else None), span(lo, hi, u, dd)
    out |= {"지금": said(x["값"], u, dd), "앞": f"{a}쯤" if a else b, "끝": when(t, now), **({"폭": b} if a and x["갈래"] != "셈" else {}), **({"못함": True} if worse(x) else {}), "잰": [gap(x["잰"][k], x["잰"].get("단위", "%")) for k in ("빗나감", "그대로")] + [x["잰"].get("든 비율"), x.get("채점")]}
    if name == "전국 주민등록 인구":
        less = lambda v: abs(round(v - x["값"], -3))  # noqa: E731
        out["글"] = f"1년 뒤에는 지금보다 {less(m):,}명쯤 {'줄' if m < x['값'] else '늘'} 것으로 봅니다." + (f" 열에 여덟은 {less(lo):,}명 주는 것과 {less(hi):,}명 {'주' if hi < x['값'] else '느'}는 것 사이입니다." if lo < x["값"] else "")
        out |= {"앞": f"{less(m):,}명 {'줄어듦' if m < x['값'] else '늘어남'}", "끝": f"{t[:4]}년 {when(t, now).split()[-1]}까지"}  # 지금 값도 11월이라 해를 적지 않으면 지난 일로 읽힌다
        del out["폭"]
    elif rise:
        out["글"] = f"{when(t, now)}에는 한 해 전보다 {a}쯤 오를 것으로 봅니다. 열에 여덟은 {b} 사이입니다."
    elif a is None:
        out["글"] = f"{when(t, now)}에는 {b} 사이일 것으로 봅니다." + (" 오를지 내릴지는 예상하지 않습니다." if u in WON or not u else "")
    else:
        out["글"] = f"{when(t, now)}에는 {a}쯤으로 봅니다. " + ("" if x["갈래"] == "셈" else f"열에 여덟은 {b} 사이입니다.") + quick(x, now)
    if "지난" in x:
        out["그림"] = drawn(x, view, dd) | {"짚음": [r[0] for r in x["앞"]].index(t)}
    return out


def drawn(x, view, dd):
    """지난 값에 예상을 이은 그림."""
    u = x["단위"]
    k = 1e4 if u in ("명", "호", "건") and x["값"] >= 1e5 else 1
    n = lambda v: None if v is None else round(v / k, 2 if dd or k > 1 else 1)  # noqa: E731
    old, ahead_ = x["지난"][1], [[n(v) for v in r[1:]] for r in x["앞"]]
    if x["갈래"] == "가능성":  # 석 달 뒤 한 점만 낸다. 그 사이는 잇는다
        ahead_ = [[None] * 3] * 2 + ahead_
    return {"보기": view, "꼴": "years" if len(x["때"]) == 4 else "month", "첫": x["지난"][0], "지난": [n(v) for v in old], "앞": ahead_, "단위": ("만 " if k > 1 else "") + u, "자리": 1 if k > 1 else dd,
            **({"되짚음": [n(v) for v in x["되짚음"]], "앞서": x["잰"]["달"], **({"옮김": True} if moved(x) else {})} if x.get("되짚음") else {}), **({"지금": True} if x.get("날마다") else {})}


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


DAYS = 21  # 날마다의 그림에 실을 지난 날 수


def tried(name, make, none):
    """지난 값이 없으면 예상만 그린다. 그 때문에 앞날이 통째로 빠지지 않게 한다."""
    try:
        return make()
    except Exception as err:  # noqa: BLE001
        print(f"::warning::그래프에 이을 지난 값을 읽지 못함: {name} ({type(err).__name__}: {err})")
        return none


def shares(g):
    """날마다 석탄, 가스, 원자력의 몫(%). 24시간이 거의 다 찬 날만."""
    fuel = {"석탄": ["유연탄", "국내탄"], "가스": ["가스"], "원자력": ["원자력"]}
    use = [c for c in g.columns if c != "양수"]
    day_ = g.groupby(g.index.normalize())
    s = day_.sum()[day_.size() >= 20]
    return {n: {f"{k:%Y-%m-%d}": 100 * s.loc[k, cols].sum() / s.loc[k, use].sum() for k in s.index} for n, cols in fuel.items()}


def lit(g):
    """날마다의 태양광 발전량(MWh). 해가 떠 있는 시간이 다 있는 날만."""
    s = g["태양광"].dropna()
    s = s[(s.index.hour >= 6) & (s.index.hour <= 19)]
    day_ = s.groupby(s.index.normalize())
    return {f"{k:%Y-%m-%d}": v for k, v in day_.sum()[day_.size() == 14].items()}


def mixed(rows, first, old):
    """발전원 셋의 몫: 지난 날들에 예상을 잇는다."""
    gone = pd.date_range(end=pd.Timestamp(first) - pd.Timedelta(days=1), periods=DAYS).strftime("%Y-%m-%d")
    gone = gone[next((i for i, k in enumerate(gone) if all(k in old.get(n, {}) for n, _ in rows)), len(gone)):]
    return {"보기": "앞으로 며칠", "꼴": "days", "첫": gone[0] if len(gone) else first, "지난수": len(gone), "여럿": [[n, [round(old[n][k], 1) if k in old[n] else None for k in gone] + v] for n, v in rows], "단위": "%", "자리": 0}


def homes(h, k):
    """시도의 아파트값을 지금을 100으로 둔 줄로. 석 달마다 같은 단지끼리 견준 변화를 거꾸로 이어 간다."""
    steps = (h.get("석 달마다") or {}).get(k)
    if not steps or not h.get("기준"):
        return None
    v = [100.]
    for p in reversed(steps):
        v.insert(0, v[0] / (1 + p / 100))
    end = pd.Period(h["기준"], "M")
    m, w = h["시도"][k][0], h["폭"]["시도"]
    return {"보기": f"{k} 아파트값", "꼴": "month", "걸음": 3, "첫": str(end - 3 * len(steps)), "지난": [round(x, 1) for x in v], "앞": [[round(100 + x, 1) for x in (m, m - w, m + w)]], "단위": "", "자리": 1, "말": "지금을 100으로 둔 값. 석 달씩 묶어, 같은 단지와 면적끼리 비교했습니다."}


def born(root, count, wide, show=36):
    """열두 달 동안 태어난 아기(만 명). 예상은 열두 달 뒤 한 점이다."""
    v = json.loads((Path(root) / "facts/births_long.json").read_text(encoding="utf-8"))["출생아"]["전국"]
    s = pd.Series({pd.Period(f"{k[:4]}-{k[4:6]}", "M"): n for k, n in v.items()}, dtype=float).sort_index().rolling(12).sum().dropna().iloc[-show:] / 1e4
    return {"보기": "태어난 아기", "꼴": "month", "첫": str(s.index[0]), "지난": [round(x, 2) for x in s], "앞": [[None] * 3] * 11 + [[round(count * k / 1e4, 2) for k in (1, 1 - wide / 100, 1 + wide / 100)]], "단위": "만 명", "자리": 1, "말": "그 달까지 열두 달 동안 태어난 아기입니다."}


def dusty(root):
    """서울의 날마다의 초미세먼지."""
    v = json.loads((Path(root) / "ask/dust_days.json").read_text(encoding="utf-8"))["전국"]
    return dict(zip(pd.date_range(v["시작"], periods=len(v["곳"]["서울"][0])).strftime("%Y-%m-%d"), v["곳"]["서울"][0]))


def days(d, root, now):
    """이미 내고 있는 예측을 그 지표가 있는 갈래에 붙인다."""
    out, today = {}, now.date().isoformat()
    put = lambda path, name, card, text, note, now_=None, then=None, end=None, pic=None, kind="모델", short=None, wide=None: out.setdefault(path, []).append({"이름": name, "카드": card, "근거": kind, "글": text, "곁": note} | {k: v for k, v in (("지금", now_), ("앞", then), ("끝", end), ("그림", pic), ("짧게", short), ("폭", wide)) if v})  # noqa: E731
    mw = lambda v: f"{round(v, -2):,.0f}"  # noqa: E731
    bare = lambda v: None if v is None or pd.isna(v) else round(float(v), 1)  # noqa: E731

    def drawing(view, past, then, unit, dd):
        """날마다의 그림. past는 날 → 값, then은 [날, 가운데, 아래, 위]. 사이에 빈 날이 있으면 비워 두고 잇는다."""
        if not then:
            return None
        last = max((k for k in past if k < then[0][0]), default=None)
        old = pd.date_range(end=last, periods=DAYS).strftime("%Y-%m-%d") if last else []
        first = old[0] if last else then[0][0]
        at = {r[0]: r[1:] for r in then}
        days_ = pd.date_range(pd.Timestamp(last) + pd.Timedelta(days=1) if last else then[0][0], then[-1][0]).strftime("%Y-%m-%d")
        return {"보기": view, "꼴": "days", "첫": first, "지난": [bare(past.get(k)) for k in old], "앞": [[bare(v) for v in at.get(k, [None] * 3)] for k in days_], "단위": unit, "자리": dd, "짚음": next((i for i, k in enumerate(days_) if k > today and k in at), len(days_) - 1)}
    full = lambda s: s.groupby(s.index.normalize())  # noqa: E731
    dated = lambda s: {f"{k:%Y-%m-%d}": v for k, v in s.items()}  # noqa: E731
    soon = [r for r in d.get("앞으로") or [] if r[0] > today]
    if soon:
        r = soon[0]
        used = tried("전력", lambda: store.load_demand(root).dropna(), pd.Series(dtype=float, index=pd.DatetimeIndex([])))
        top = dated(full(used).max()[full(used).size() >= 20]) if len(used) else {}
        hours = [h for h in (d.get("예측") or {}).get("시간", []) if h[1] is not None] if (d.get("예측") or {}).get("날짜") == today else []
        now_top = max(hours, key=lambda h: h[1]) if hours else None
        put("전기/사용량", "전국 전력 사용", r"^전국 전력 사용", f"{day(r[0])}에는 {r[2]}시쯤 최대 {mw(r[1])}MW로 봅니다. 열에 아홉은 {mw(r[3])}~{mw(r[4])}MW 사이입니다.", "직접 만든 모델의 예상입니다. 맞힌 기록은 「예상」에 있습니다.", d.get("수요") and f"{d['수요']['값']:,}MW", f"최대 {mw(r[1])}MW", day(r[0]),
            drawing("하루의 최대", {k: v for k, v in top.items() if k < today}, ([[today, now_top[1], *(now_top[4:6] if len(now_top) > 5 else (None, None))]] if now_top else []) + [x[:2] + x[3:5] for x in soon], "MW", 0))
    p = d.get("가격") or {}
    if p.get("예측"):
        f, a = p["예측"], p.get("실제")
        mean = lambda v: sum(v) / len(v)  # noqa: E731
        rows = [[f["날짜"], mean(f["값"]), None, None], *(r[:4] for r in p.get("며칠") or [])]
        k, v, lo, hi = next((r for r in rows if r[0] > today), rows[0])
        put("전기/도매가격", "전기 도매가격", r"도매가격", f"{day(k)}에는 평균 {v:.1f}원으로 봅니다." + (f" 열에 여덟은 {lo:.0f}~{hi:.0f}원 사이입니다." if lo is not None else ""), "직접 만든 모델의 예상입니다. 맞힌 기록은 「예상」에 있습니다.", a and f"{mean(a['값']):.1f}원", f"평균 {v:.1f}원", day(k),
            drawing("앞으로 며칠" if len(rows) > 1 else None, tried("가격", lambda: dated(full(store.load_smp(root)["SMP"].dropna()).mean()), {}), rows, "원", 1), wide=f"{lo:.0f}~{hi:.0f}원" if lo is not None else None)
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
                was.get(top) and f"{top} {was[top]:.0f}%", f"{top} {one[top]:.0f}%", day(k), len(rows) > 1 and mixed([[n, [round(part(r, n), 1) for r in rows]] for n in one], rows[0], tried("발전원", lambda: shares(store.load_gen(root)), {})))
    sun = [r for r in (d.get("태양광") or {}).get("며칠") or [] if r[0] >= today]
    r = next((r for r in sun if r[0] > today), None)
    if r:
        put("전기/발전원", "태양광 발전량", r"태양광", f"{day(r[0])}에는 하루 {mw(r[1])}MWh로 봅니다. {mw(r[2])}~{mw(r[3])}MWh 사이일 것으로 봅니다.", "직접 만든 모델의 예상치일 뿐입니다.", None, f"{mw(r[1])}MWh쯤", day(r[0]),
            drawing("앞으로의 태양광", tried("태양광", lambda: lit(store.load_gen(root)), {}), sun, "MWh", 0), wide=f"{mw(r[2])}~{mw(r[3])}MWh")
    h = d.get("집값 예상")
    if h:
        say = lambda v: "지금과 비슷할" if abs(v) < .3 else f"{abs(v):.1f}% {'오를' if v > 0 else '내릴'}"  # noqa: E731
        for i, (k, v) in enumerate(h["시도"].items()):
            put("집값/매매", f"{k} 아파트값", r"아파트 한 채 값$" if i == 0 else rf"^{k} 아파트값", f"{k}은 석 달 뒤 {say(v[0])} 것으로 봅니다. 열에 아홉은 이보다 {h['폭']['시도']}%p 안으로 빗나갔습니다.".replace("경기은", "경기는"), "직접 만든 모델의 예상입니다. 빗나가는 폭이 커서 방향도 틀릴 수 있습니다. 자세한 것은 「앞으로」에 있습니다.", None, f"{v[0]:+.1f}%".replace("-", "−"), h["뒤"], homes(h, k), short=f"{k} 아파트값 {v[0]:+.1f}%".replace("-", "−"), wide=f"±{h['폭']['시도']}%p")
            out["집값/매매"][-1] |= {"지금": f"{v[1]:+.1f}%".replace("-", "−"), "지금때": f"지난 석 달({h['앞']})"} if len(v) > 1 and v[1] is not None else {}
    e = (d.get("생활") or {}).get("출생 예상")
    if e:
        n = e["곳"][0]
        put("동네/출생", "태어나는 아기", r"^태어난 아기|아기", f"앞으로 열두 달에는 약 {n[1]:,}명으로 봅니다. 지난 열두 달보다 {abs(n[2])}% {'많습니다' if n[2] > 0 else '적습니다'}.", f"직접 만든 모델의 예상입니다. 열에 아홉은 {e['폭']}%p 안으로 빗나가, 늘지 줄지도 틀릴 수 있습니다.", None, f"{n[1]:,}명", e["끝"] + "까지", tried("출생", lambda: born(root, n[1], e["폭"]), None), short=f"열두 달 동안 {n[1]:,}명쯤", wide=f"{round(n[1] * (1 - e['폭'] / 100), -3):,.0f}~{round(n[1] * (1 + e['폭'] / 100), -3):,.0f}명")
    f = d.get("회사 예상")
    if f:
        price, said_ = {r[0]: r[1] for r in (d.get("종목") or {}).get("종목", [])}, f.get("주가")
        for n, (name, (was, v)) in enumerate(said_["값"].items() if said_ else ()):
            m, lo, hi = v[1]
            end = f"{int(said_['끝'][1][5:7])}월 {int(said_['끝'][1][8:])}일"
            put("경제/회사 주가", name, rf"^{name}, " if n else rf"^(?:{name}|시가총액이 큰)", f"{josa(name, '은', '는')} {end}에 {m:,}원쯤일 것으로 봅니다. 범위는 {lo:,}~{hi:,}원입니다.", "직접 만든 모델의 예상치일 뿐입니다. 주가 흐름과 재무제표, 기사, 환율, 금리를 함께 보고 냈습니다. " + (f"지난 시험에서 실제 값이 이런 범위에 든 것은 {said_['안'][1]:.0%}였습니다. " if (said_.get("안") or [1, 1])[1] < .7 else "") + "사거나 팔라는 뜻이 아닙니다.", f"{was:,}원", f"{m:,}원쯤", end, wide=f"{lo:,}~{hi:,}원")
            if n:
                out["경제/회사 주가"][-1]["접음"] = True  # 회사를 고를 때와 「모든 지표」에만 보인다
        for r in f["곳"] if not said_ else ():
            if r[0] in price:
                a, b = (f"{round(price[r[0]] * (1 + v / 100), -2):,.0f}" for v in r[1:3])
                put("경제/회사 주가", r[0], rf"^{r[0]}, " if r is not f["곳"][0] else rf"^(?:{r[0]}|시가총액이 큰)", f"{'' if r is not f['곳'][0] else r[0] + ' 주가는 '}한 달 뒤에는 {a}~{b}원 사이일 것으로 봅니다. 오를지 내릴지는 예상하지 않습니다.", "직접 만든 모델이 본 움직일 폭입니다. 열에 여덟쯤이 이 안에 듭니다. 사거나 팔라는 뜻이 아닙니다.", *((f"{price[r[0]]:,}원", f"{a}~{b}원", "한 달 뒤") if r is f["곳"][0] else ()))  # 나머지는 고를 때만 보인다
    w = d.get("날씨") or {}
    t = [r for r in w.get("예상") or [] if r[0] > today]
    if t:
        put("날씨/지난 날씨", "전국 평균기온", r"전국 평균기온$", f"{day(t[0][0])}에는 {t[0][1]:.1f}°C로 봅니다. 열에 아홉은 {t[0][2]}°C 넘게 빗나가지 않았습니다.".replace("-", "−"), "여러 나라의 예보를 섞고 관측에 맞춰 고친 값입니다.", f"{w['날'][-1][1]}°C".replace("-", "−"), f"{t[0][1]:.1f}°C".replace("-", "−"), day(t[0][0]),
            drawing("앞으로 며칠", {r[0]: r[1] for r in w["날"]}, [[r[0], r[1], r[1] - r[2], r[1] + r[2]] for r in w["예상"] if r[0] >= today], "°C", 1))
    a = (d.get("먼지 예상") or {}).get("날") or {}
    k = next((k for k in sorted(a) if k > today), None)
    if k and "서울" in a[k]:
        v = a[k]["서울"]
        put("날씨/미세먼지", "서울 초미세먼지", r"^지금 초미세먼지", f"{day(k)} 서울은 하루 평균 {v[0]:.0f}µg/m³로 봅니다. 대개 {v[1]}~{v[2]} 사이입니다.", "직접 만든 모델의 예상입니다. 다른 곳은 「내일 예상」에 있습니다.", None, f"{v[0]:.0f}µg/m³", day(k),
            drawing("서울, 앞으로 며칠", tried("먼지", lambda: dusty(root), {}), [[k_, *a[k_]["서울"][:3]] for k_ in sorted(a) if k_ >= today and "서울" in a[k_]], "µg/m³", 0), short=f"서울 {v[0]:.0f}µg/m³쯤", wide=f"{v[1]}~{v[2]}")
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
        man = lambda r: round(pay(r) / 1e4)  # noqa: E731
        t, mid, lo, hi = pick(home, now)
        won = lambda r: None if r is None else round(pay(r) / 1e4, 1)  # noqa: E731
        pic = drawn(home, None, 2) | {"짚음": [r[0] for r in home["앞"]].index(t)}
        pic |= {"보기": "3억 원을 빌리면", "단위": "만 원", "자리": 0, "지난": [won(v) for v in pic["지난"]], "앞": [[won(v) for v in r] for r in pic["앞"]], **({"되짚음": [won(v) for v in pic["되짚음"]]} if "되짚음" in pic else {})}
        out["집값/대출"] = {"줄": [{"이름": "3억 원을 빌려 30년 동안 갚는 돈", "카드": r"^3억 원을", "근거": home["갈래"], "글": f"{when(t, now)}에 빌리면 한 달에 " + (f"{man(mid)}만 원쯤으로 봅니다. 열에 여덟은 " if mid is not None else "") + f"{man(lo)}만~{man(hi)}만 원 사이입니다.", "곁": basis(home) + " 주택담보대출 금리의 예상으로 계산했습니다.", "지금": f"{man(home['값'])}만 원", "앞": f"{man(mid)}만 원쯤" if mid is not None else f"{man(lo)}만~{man(hi)}만 원", "끝": when(t, now), "그림": pic} | ({"폭": f"{man(lo)}만~{man(hi)}만 원"} if mid is not None else {})]}
        rate = line(home, now)  # 갚는 돈 아래에 붙으므로 무엇의 값인지 함께 적는다
        out["집값/대출"]["줄"].insert(0, rate | {"카드": r"값의 절반을 빌리면$", "글": "주택담보대출 금리는 " + rate["글"], "짧게": "대출 금리 " + rate["앞"]})
    cost = d.get("장바구니")
    if cost and rows:
        box = out.setdefault("경제/장바구니", {"줄": []})["줄"]
        for (name, text, x, then, end), card in ((g, c) for names, c in ((("달걀",), r"^달걀 한 판"), (("국산돼지고기",), r"^삼겹살"), ([cost["채소"]["오른"][0][0]] if cost["채소"]["오른"] else [], r"많이 .*채소$"), ([cost["과일"]["내린"][0][0]] if cost["과일"]["내린"] else [], r"많이 .*과일$")) for g in goods(rows, names, now)):
            label = "돼지고기" if name == "국산돼지고기" else name
            lo, hi = (f"{v - 100:+.0f}%".replace("-", "−") for v in x["앞"][-1][2:])
            box.append({"이름": label, "카드": card, "근거": x["갈래"], "글": f"{label}값은 {text}", "곁": basis(x), "앞": then, "끝": end, **({"폭": f"{lo}~{hi}"} if x["앞"][-1][1] is not None else {}), **({"그림": drawn(x, None, 0) | {"단위": "", "말": "지금을 100으로 둔 값입니다."}} if "지난" in x else {})})
        rest = [g for g in goods(rows, [x["이름"] for x in rows if x.get("품목") and x["갈래"] == "흐름"], now)]
        if rest:
            out["경제/장바구니"]["품목"] = {"끝": rest[0][4], "값": sorted([[("돼지고기" if n == "국산돼지고기" else n), round(x["앞"][-1][1] - 100, 1)] for n, _, x, _, _ in rest], key=lambda r: -r[1])}
    for k, v in NONE.items():
        out.setdefault(k, {"줄": []})["까닭"] = v
    return out
