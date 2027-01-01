"""⑤ 답 쓰기 — 코드가 낸 숫자를 문장으로 푼다.

Claude가 쓴 문장 속 숫자는 모두 분석 결과(또는 질문)에 있는 숫자여야 한다. 하나라도 없는 숫자가 있으면
그 문장을 버리고 정해진 틀의 문장을 쓴다 — 숫자는 코드, Claude는 문장만.
"""

import re

from . import llm

SCHEMA = {
    "type": "object",
    "properties": {"답": {"type": "string", "description": "질문에 대한 답. 한국어 3~6문장"}},
    "required": ["답"],
    "additionalProperties": False,
}

SYSTEM = """너는 전력 데이터 분석 결과를 사용자에게 풀어 주는 사람이다. 주어진 분석 결과만 근거로 질문에 답한다.
- 숫자는 분석 결과에 적힌 값을 그대로 옮긴다(단위 · 쉼표 포함). 새로 계산하거나 반올림하거나 어림하지 않는다.
- 결과에 없는 사실(원인 단정 · 다른 해와의 비교 · 일반 상식으로 채운 숫자)을 쓰지 않는다. 원인은 「~와 함께 나타났다」 수준으로만.
- 결론을 첫 문장에. 3~6문장. 한국어. 마크다운 표나 제목은 쓰지 않는다."""

NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers(text):
    out = set()
    for t in NUM.findall(text):
        t = t.replace(",", "").rstrip(".")
        out.add(t)
        if "." in t:
            out.add(t.rstrip("0").rstrip("."))
    return out


def unknown_numbers(answer, allowed_text):
    allowed = numbers(allowed_text)
    return sorted(n for n in numbers(answer) if n not in allowed)


def _mw(v):
    return f"{v:,}MW"


def ro(word):
    """받침이 있으면 「으로」, 없거나 ㄹ이면 「로」."""
    return "으로" if (ord(word[-1]) - 0xAC00) % 28 not in (0, 8) else "로"


def _now(f):
    """아직 다 지나지 않은 날의 첫 문장: 지금 값이 많은 편인지. 견줄 값이 없으면 빈 문자열."""
    gap = f.get("한 주 전보다(%)")
    if gap is None:
        return ""
    than = "과 비슷하게 전기를" if abs(gap) < .5 else f"보다 전기를 {abs(gap):.1f}% {'더' if gap > 0 else '덜'}"
    return f"{f['마지막 시각'][:10]}은 {int(f['마지막 시각'][-3:-1])}시까지 일주일 전 같은 시각{than} 썼습니다. {_latest(f)} "


def _latest(f):
    return f"가장 최근 값은 {f['마지막 시각']}의 {_mw(f['마지막 값'])}입니다."


def _ends(st, f):
    """가장 많이 쓴 때와 가장 적게 쓴 때 한 문장, 있으면 평일과 주말의 평균까지."""
    s = f"{_when(st, f['최대 시각'])}에 {_mw(f['최대'])}로 가장 많았고, {_when(st, f['최소 시각'])}에 {_mw(f['최소'])}로 가장 적었습니다."
    if "평일 평균" in f and "주말 평균" in f:
        s += f" {'공휴일을 뺀 ' if f.get('공휴일 뺌') else ''}평일에는 평균 {_mw(f['평일 평균'])}, 주말에는 {_mw(f['주말 평균'])}를 썼습니다."
    return s


def _run(r):
    """이상 구간의 시각. 같은 날이면 날짜를 한 번만 적는다."""
    (day, a), (last, b) = r["시작"].split(), r["끝"].split()
    if r["시작"] == r["끝"]:
        return r["시작"]
    return f"{day} {int(a[:-1])}~{int(b[:-1])}시" if day == last else f"{r['시작']}~{r['끝']}"


def _rests(f):
    """비교한 두 기간에 든 공휴일의 수가 다르면 그 말. 쉬는 날에는 전기를 덜 써서, 말하지 않으면 해마다 달라진 것으로 읽힌다."""
    if "쉰 날" not in f:
        return ""
    new, old = ((", ".join(x[:3]) + (" 등" if len(x) > 3 else "")) for x in f["쉰 날"])
    who = f"평일과 겹친 공휴일이 한쪽은 {len(f['쉰 날'][0])}일({new}), 다른 쪽은 {len(f['쉰 날'][1])}일({old})이라" if new and old else f"{new or old}은 공휴일이라"
    return f" {who} 그 차이도 섞여 있습니다. 쉬는 날에는 전기를 덜 씁니다."


def sentence(st, f, lines):
    """분석 하나의 사실(dict)로 정해진 틀의 문장을 만든다. 숫자는 모두 f에 있는 값."""
    k = st["종류"]
    span = f"{st['시작']}~{st['끝']}" if st["시작"] != st["끝"] else f"{st['시작']}"
    a2, b2 = st.get("비교_시작"), st.get("비교_끝")
    then = f"{a2}~{b2}" if a2 != b2 else f"{a2}"
    if f is None:
        return lines[0]
    if k == "요약":
        if f.get("지난 시간", 24) < 6 and "하루의 한때" not in f:  # 자정부터 새벽까지는 가장 많이 · 적게 쓴 때를 말할 만큼 시간이 지나지 않았다
            return _now(f).strip() or _latest(f)
        return (_now(f) or f"{span} 전국에서 쓴 전기는 평균 {_mw(f['평균'])}입니다. ") + _ends(st, f)
    if k == "이상":
        w = f.get("지난주보다(%)")
        week = "" if w is None else f" 일주일 전 같은 시각보다는 평균 {abs(w):.1f}% {'더' if w > 0 else '덜'} 썼습니다."
        if f.get("판정 불가 시간") and f["판정 불가 시간"] == f["전체 시간"]:
            return (f"{span}에 평소와 달랐는지는 아직 알 수 없습니다. 앞뒤 4주에서 같은 요일 자료가 3주치는 있어야 비교할 수 있는데 "
                    "아직 모자랍니다." + week)
        usual = f.get("평소보다(%)")
        if not f["이상 시간"] and usual is not None and re.search(r"많|적|더|덜|늘|줄|비교", f.get("물은 말", "")):
            how = "평소와 비슷하게" if abs(usual) < 1 else f"평소보다 평균 {abs(usual):.1f}% {'많이' if usual > 0 else '적게'}"
            much = f"{span} 전국에서 쓴 전기는 평균 {_mw(f['평균'])}입니다. " if "얼마나" in f["물은 말"] and "평균" in f else ""  # 「얼마나 썼어? 평소보다 많아?」
            s = (f"{much}{span}에는 {how} 썼습니다. 앞뒤 4주의 같은 요일, 같은 시각과 비교했습니다. 이상하다고 할 만큼(2.5표준편차 넘게) 벗어난 시간은 없었습니다.")
        elif not f["이상 시간"]:
            s = (f"{span}에는 평소와 다르게 쓴 시간이 없었습니다. 앞뒤 4주의 같은 요일, 같은 시각과 비교해 "
                 "2.5표준편차 넘게 벗어난 때를 찾아본 결과입니다(공휴일 제외).")
        else:
            top = f["가장 큰 이상 구간"]
            s = (f"{span}에는 평소와 다르게 쓴 시간이 {f['이상 시간']}시간({f['이상 구간 수']}개 구간) 있었습니다. "
                 f"가장 크게 벗어난 때는 {_run(top)}이고, 평소보다 {'많이' if top['방향'] == '높음' else '적게'} 썼습니다(최대 z {top['최대 z']:.2f}).")
        if f.get("판정 불가 시간"):
            s += f" 자료가 모자라 판단하지 못한 시간도 {f['판정 불가 시간']}시간 있습니다."
        if f["공휴일(정상) 시간"]:
            s += f" 공휴일이라 평소와 달랐던 {f['공휴일(정상) 시간']}시간은 따로 셌습니다."
        return s
    if k == "비교":
        f1, f2, d = f["기간"], f["비교 기간"], f["평균 차이"]
        more = "더" if d > 0 else "덜"
        same = abs(f["평균 차이(%)"]) < .1
        if f.get("최대를 물음"):
            up = f["최대 차이"]
            return (f"전기를 가장 많이 쓴 때를 비교하면 {span}에는 {_when(st, f1['최대 시각'])}에 {_mw(f1['최대'])}, {then}에는 {_when({'시작': st['비교_시작'], '끝': st['비교_끝']}, f2['최대 시각'])}에 {_mw(f2['최대'])}였습니다. "
                    + (f"{span}{'의 최대가' } {abs(up):,}MW({abs(up) / f2['최대'] * 100:.1f}%) {'높' if up > 0 else '낮'}습니다." if up else "두 값이 같습니다.")
                    + f" 평균은 각각 {_mw(f1['평균'])}와 {_mw(f2['평균'])}입니다." + (f" {f['견준 시각']} 비교했습니다." if "견준 시각" in f else ""))
        return ((f"{span}에는 {then}만큼 전기를 썼습니다(평균 차이 {abs(d):,}MW). " if same else
                 f"{span}에는 {then}보다 전기를 평균 {abs(f['평균 차이(%)']):.1f}%({abs(d):,}MW) {more} 썼습니다. ")
                + f"평균은 각각 {_mw(f1['평균'])}와 {_mw(f2['평균'])}, 최대는 {_mw(f1['최대'])}와 {_mw(f2['최대'])}입니다." + (f" {f['견준 시각']} 비교했습니다." if "견준 시각" in f else "") + _rests(f))
    if k == "날씨관계":
        r = f["기온 상관계수"]
        much = lambda v: f"{abs(v):,}MW {'많' if v > 0 else '적'}"  # noqa: E731
        way = f"기온이 {'높은' if r > 0 else '낮은'} 날일수록 전기를 많이 쓰는 경향이 {'뚜렷합니다' if abs(r) >= .6 else '약하게나마 보입니다'}."
        return ((way if abs(r) >= .3 else "기온과 전기 사용량 사이에 뚜렷한 관계는 보이지 않습니다.")
                + f" {span}의 {'자료가 있는 ' if '빠진 날' in f else ''}평일 {f['평일 수']}일(공휴일 제외)을 보면 기온이 1°C 높을 때마다 하루 평균 수요가 {much(f['기온 기울기(MW/°C)'])}"
                + (f"았고(상관계수 {f['기온 상관계수']:.2f}), 햇빛이 1시간 길 때마다 {much(f['일조 기울기(MW/시간)'])}았습니다(상관계수 {f['일조 상관계수']:.2f}). " if "일조 상관계수" in f
                   else f"았습니다(상관계수 {f['기온 상관계수']:.2f}). ")
                + "함께 움직였다는 뜻일 뿐, 그것이 원인이라는 뜻은 아닙니다.")
    if k == "가격":
        s = (f"{span} 도매가격(SMP)은 평균 {f['평균']:,.2f}원/kWh였습니다. {_when(st, f['최고 시각'])}에 "
             f"{f['최고']:,.2f}원/kWh로 가장 비쌌고, {_when(st, f['최저 시각'])}에 {f['최저']:,.2f}원/kWh로 가장 쌌습니다.")
        if "정해진 값" in f:
            s = s.replace("원/kWh였습니다. ", "원/kWh입니다. ", 1).replace("가장 비쌌고", "가장 비싸고", 1).replace("가장 쌌습니다", "가장 쌉니다", 1)
        if f["자료 시간"] > 24:
            s += (f" 시간대별로 보면 {f['가장 비싼 시간대']}시가 평균 {f['가장 비싼 시간대 평균']:,.2f}원/kWh로 가장 비쌌고, "
                  f"{f['가장 싼 시간대']}시가 {f['가장 싼 시간대 평균']:,.2f}원/kWh로 가장 쌌습니다.")
        if "비교" in f:
            c = f["비교"]
            more = "비쌌" if c["차이"] > 0 else "쌌"
            s = (f"{span} 도매가격(SMP)은 {then}보다 평균 {abs(c['차이']):,.2f}원/kWh {more}습니다. "
                 f"평균은 각각 {c['앞 평균']:,.2f}원/kWh와 {c['평균']:,.2f}원/kWh입니다." + (f" {c['견준 시각']} 비교했습니다." if "견준 시각" in c else ""))
        elif "해" in f:
            top = max(f["해"], key=lambda r: r["평균"])
            s = f"도매가격(SMP)이 가장 비쌌던 해는 {top['해']}년입니다. 연평균은 " + ", ".join(f"{r['해']}년{r['까지']} {r['평균']:,.2f}원/kWh" for r in f["해"]) + "입니다. " + s
        return s
    if k == "가격예측":
        s = (f"우리 모델은 {f['예측한 날']} 도매가격(SMP)을 평균 {f['평균']:,}원/kWh로 예측했습니다. {f['가장 비쌀 시각']}시에 "
             f"{f['그때 예측']:,}원/kWh로 가장 비싸고, {f['가장 쌀 시각']}시에 {f['그때 최소 예측']:,}원/kWh로 가장 쌀 것으로 봤습니다.")
        if "범위" in f:
            (a, b), (c, d) = f["범위"]["비쌀 때"], f["범위"]["쌀 때"]
            s += f" 대개 {f['가장 비쌀 시각']}시는 {a:,.0f}~{b:,.0f}원, {f['가장 쌀 시각']}시는 {c:,.0f}~{d:,.0f}원 사이에 듭니다."
        if "채점" in f:
            s += f" 실제 가격이 나온 {f['채점']['시간']}시간을 비교하면 평균 {f['채점']['평균 절대 오차']:,}원/kWh 빗나갔습니다."
        else:
            s += " 실제 가격은 아직 나오지 않아 비교하지 못했습니다."
        return s + " 지난 자료로 시험했을 때는 평균 8.0원/kWh쯤 빗나갔고, 가장 비싼 시각은 잘 맞히지 못했습니다." + f.get("실제 성적", "")
    if k == "연도별":
        a, b, top = f["해"][0], f["해"][-1], f["최대가 가장 큰 해"]
        d = f["처음과 끝 평균 차이(%)"]
        return (f"연평균 수요는 {a['해']}년 {_mw(a['평균'])}에서 {b['해']}년 {_mw(b['평균'])}로 {abs(d):.1f}% "
                f"{'늘었' if d > 0 else '줄었'}습니다. 전기를 가장 많이 쓴 순간은 {top['최대 시각']}({_mw(top['최대'])})입니다.")
    if k == "며칠예측":
        d = f["날마다"]
        top, low = max(d, key=lambda r: r["최대"]), min(d, key=lambda r: r["최대"])
        many = f"{top['날']} {top['가장 많이 쓸 시각']}시에 전기를 가장 많이 쓸 것으로 예측합니다. 약 {_mw(top['최대'])}이고, 대개 {_mw(top['아래'])}~{_mw(top['위'])} 사이에 듭니다. "
        if len(d) == 1:
            if f.get("적은 때를 물음"):
                return (f"{top['날']} {top['가장 적게 쓸 시각']}시에 전기를 가장 적게 쓸 것으로 예측합니다. 약 {_mw(top['최소'])}입니다. 가장 많이 쓸 때는 {top['가장 많이 쓸 시각']}시({_mw(top['최대'])})입니다. "
                        f"지난 자료로 시험했을 때는 시간마다 평균 {top['시험 오차(%)']}% 빗나갔습니다." + top.get("실제 성적", ""))
            if "지난주 최대" in top:
                gap = round((top["최대"] / top["지난주 최대"] - 1) * 100, 1)
                many = (f"{top['날']}은 공휴일({top['공휴일']})이라 평일보다 전기를 덜 쓸 것으로 봅니다. {many.removeprefix(top['날']).strip()} " if "공휴일" in top and gap < -.5 else many)
                many += f"{top.get('견준 날', '일주일 전 같은 요일')}의 최대({_mw(top['지난주 최대'])})" + ("와 거의 같습니다. " if abs(gap) < .5 else f"보다 {abs(gap)}% {'많' if gap > 0 else '적'}습니다. ")
            return (many + f"가장 적게 쓸 때는 {top['가장 적게 쓸 시각']}시({_mw(top['최소'])})입니다. "
                    f"지난 자료로 시험했을 때는 시간마다 평균 {top['시험 오차(%)']}% 빗나갔습니다." + top.get("실제 성적", ""))
        return (many + f"{d[0]['날']}부터 {d[-1]['날']}까지의 예측이고, 이 가운데 최대 사용량이 가장 적은 날은 {low['날']}, {_mw(low['최대'])}입니다. "
                f"먼 날일수록 잘 맞지 않습니다. 지난 자료로 시험했을 때 첫날은 시간마다 평균 {d[0]['시험 오차(%)']}%, 마지막 날은 {d[-1]['시험 오차(%)']}% 빗나갔습니다." + d[0].get("실제 성적", ""))
    if k == "예측":
        s = ""
        if "우리 모델" in f:
            g = f["우리 모델"]
            if "고친 예측" in g and st["시작"] == st["끝"]:
                x = g["고친 예측"]
                gap = x["더 씀(%)"]
                # 더 쓴 시간과 덜 쓴 시간이 상쇄되면 평균 차이는 0에 가까워도 시간마다는 빗나갔을 수 있다
                gap = "" if gap is None else f"자정에 낸 예측이 시간마다 평균 {g['평균 절대 오차(%)']:.1f}% 빗나가, " if abs(gap) < 1 and "평균 절대 오차(%)" in g else f"자정에 낸 예측보다 평균 {abs(gap):.1f}% {'더' if gap > 0 else '덜'} 쓰고 있어, "
                return (f"남은 시간에는 {int(x['가장 많이 쓸 시각'][:-1])}시에 {_mw(x['예측'])}로 가장 많이 쓸 것으로 봅니다. 대개 {_mw(x['아래'])}~{_mw(x['위'])} 사이에 듭니다. "
                        f"{'지금까지 ' + gap if gap else '지금까지의 실제 값을 보고 '}{x['부터']}시부터는 예측을 고쳤습니다.")
            s = (f"우리 모델은 {g['예측한 날']} {g['가장 많이 쓸 시각']}에 {_mw(g['그때 예측'])}로 가장 많이, "
                 f"{int(g['가장 적게 쓸 시각'][:-1])}시에 {_mw(g['그때 최소 예측'])}로 가장 적게 쓸 것으로 예측했습니다.")
            if "채점 시간" in g:
                s += f" 실제 값이 들어온 {g['채점 시간']}시간을 비교하면 평균 {_mw(g['평균 절대 오차'])}({g['평균 절대 오차(%)']:.1f}%) 빗나갔습니다."
        if "평균 오차" not in f:
            return s
        s += " " if s else ""
        more, twin, miss = "적었" if f["평균 오차"] > 0 else "많았", f.get("같은 시간"), f"시간마다 평균 {f['평균 절대 오차']:,}MW({f['평균 절대 오차(%)']:.1f}%) 빗나갔습니다. "
        if twin:
            hours = "같은 시간에" if twin["모두"] else f"그 가운데 {twin['시간']}시간에"
            s += (f"{hours} 전력거래소가 하루 전에 낸 예측은 평균 {twin['평균 절대 오차']:,}MW({twin['평균 절대 오차(%)']:.1f}%) 빗나갔습니다. "
                  f"{span}을 모두 보면 전력거래소 예측은 {miss}")
        else:
            s += f"{span} 전력거래소가 하루 전에 낸 예측은 {miss}"
        return s + (f"전력거래소 예측은 실제보다 평균 {abs(f['평균 오차']):,}MW {more}습니다. 가장 크게 빗나간 때는 "
                    f"{f['최대 오차 시각']}(예측 {f['그때 예측']:,}MW · 실제 {f['그때 실제']:,}MW)입니다.")
    if k == "발전원":
        top = f["발전원"][:3]
        s = (f"{span} 전기를 가장 많이 만든 것은 {top[0]['이름']}{ro(top[0]['이름'])}, 전체의 {top[0]['비중']:.1f}%입니다. "
             + ", ".join(f"{r['이름']} {r['비중']:.1f}%({r['평균']:,}MW)" for r in top) + f" 순이고, 모두 합치면 평균 {f['합계 평균']:,}MW입니다.")
        if "태양광 최대" in f:
            s += f" 태양광은 {_when(st, f['태양광 최대 시각'])}에 {f['태양광 최대']:,}MW로 가장 많았습니다."
        return s
    return lines[0]


def first(st, f):
    """시각을 콕 집어 물었으면 그 시각의 값을 맨 앞에 답한다."""
    at = (f or {}).get("물은 시각")
    if not at:
        return ""
    unit = "원/kWh" if st["종류"].startswith("가격") else "MW"
    what = "예측값" if st["종류"].endswith("예측") else "평균" if at["날 수"] > 1 else "가격" if st["종류"] == "가격" else "값"
    return f"{at['시']}시 {what}은 {at['값']:,}{unit}입니다. "


MUCH = r"(?:많이|적게|덜|더)\s*(?:쓴|썼|쓰|써)"  # 많은지 적은지를 묻는 말. 견줄 것을 말하지 않아도 견주어 답한다
FUEL = {"원자력": (r"원자력|원전", ["원자력"]), "석탄": (r"석탄|유연탄|국내탄", ["유연탄", "국내탄"]), "가스": (r"가스|LNG", ["가스"]), "태양광": (r"태양광", ["태양광"]),
        "수력": (r"수력", ["수력"]), "유류": (r"유류", ["유류"]), "신재생": (r"신재생|재생에너지", ["신재생"])}


def versus(question, span, f):
    """발전원 둘을 견주는 물음이면 어느 쪽이 많은지부터 답한다. 아니면 빈 문자열."""
    rows = {r["이름"]: r for r in f["발전원"]}
    said = [(k, sum(rows[n]["비중"] for n in names if n in rows), sum(rows[n]["평균"] for n in names if n in rows))
            for k, (pat, names) in FUEL.items() if re.search(pat, question)]
    if len(said) != 2 or not re.search(r"보다|비교|차이|어느|어떤|뭐가|중에?\s|더\s", question):
        return ""
    (a, p, v), (b, q, w) = sorted(said, key=lambda r: -r[2])
    ga = lambda n: n + ("이" if (ord(n[-1]) - 0xAC00) % 28 else "가")  # noqa: E731
    un = lambda n: n + ("은" if (ord(n[-1]) - 0xAC00) % 28 else "는")  # noqa: E731
    return f"{span} 발전량은 {ga(a)} {b}보다 많습니다. {un(a)} {p:.1f}%({v:,}MW), {un(b)} {q:.1f}%({w:,}MW)입니다." + (" 집이나 공장에서 바로 쓰는 태양광은 이 자료에 들어 있지 않습니다." if "태양광" in (a, b) else "")


def grouped(question, st, f, span):
    """요일 · 달 · 계절 가운데 어디가 가장 많고 적은지."""
    name, rows, price = f["갈래"]["이름"], f["갈래"]["값"], st["종류"] == "가격"
    if len(rows) < 2:
        return f"{span}에는 {name}끼리 비교할 만큼 자료가 모이지 않았습니다."
    val = lambda r: f"{r[1]:,.2f}원/kWh" if price else _mw(round(r[1]))  # noqa: E731
    top, low = max(rows, key=lambda r: r[1]), min(rows, key=lambda r: r[1])
    ends = [("비쌌던" if price else "많이 쓴", top), ("쌌던" if price else "적게 쓴", low)]
    if re.search(r"(?<!비)(?:싼|싸|쌌)|적게|적은|적었|낮|덜|최저|최소", question) and not re.search(r"많|높|비싼|비싸|비쌌|최고|최대", question):
        ends.reverse()
    what = "도매가격(SMP)이" if price else "전기를"
    s = (f"{span}에 {what} 평균적으로 가장 {ends[0][0]} {name}은 {ends[0][1][0]}({val(ends[0][1])})입니다. "
         f"가장 {ends[1][0]} {name}은 {ends[1][1][0]}({val(ends[1][1])})입니다.")
    full = {"요일": 7, "달": 12, "계절": 4}[name]
    if name == "달" and re.search(r"월별|달마다|매달|매월|월마다", question) and not re.search(r"제일|가장|젤|최고|최대|최저|최소", question):  # 「월별로 정리해줘」는 어느 달이 가장 많은지를 물은 것이 아니다
        s += " 달마다 보면 " + ", ".join(f"{r[0]} {val(r)}" for r in rows) + "입니다."
    return s + (f" 자료가 넉넉한 {name} {len(rows)}개만 비교했습니다." if len(rows) < full else "") + (" 공휴일도 포함한 평균입니다." if name == "요일" else "")


def _when(st, at):
    """하루만 볼 때는 날짜를 되풀이하지 않고 시각만."""
    return f"{int(at.split()[1][:-1])}시" if st["시작"] == st["끝"] else at


def direct(question, st, f):
    """가장 많은 · 적은 때, 지금 값, 평일과 주말 차이처럼 하나를 콕 집어 물었으면 그것만 짧게 답한다. 아니면 빈 문자열."""
    if not f or f.get("물은 시각"):
        return ""
    span = f"{st['시작']}~{st['끝']}" if st["시작"] != st["끝"] else f"{st['시작']}"
    most = re.search(r"제일|가장|젤|최고|최대|최저|최소|피크", question)
    if "갈래" in f:
        return grouped(question, st, f, span)
    red = "(공휴일 제외)" if f.get("공휴일 뺌") else ""
    if st["종류"] == "요약":
        if re.search(r"주말|평일", question) and re.search(r"차이|덜|더|비교|보다|적|많|줄|늘", question) and "평일 평균" in f and "주말 평균" in f:
            d = f["주말 평균"] - f["평일 평균"]
            return (f"{span} 주말에는 평일{red}보다 전기를 평균 {_mw(abs(d))}({abs(d) / f['평일 평균'] * 100:.1f}%) {'더' if d > 0 else '덜'} 썼습니다. "
                    f"평균은 평일이 {_mw(f['평일 평균'])}, 주말이 {_mw(f['주말 평균'])}입니다.")
        if most and re.search(r"시간대|보통|하루\s*중|하루에|쓰는\s*(?:시간|시각|때)", question) and "많이 쓰는 시간대" in f:
            if re.search(r"적게|적은|낮|덜", question) and not re.search(r"많|높", question):
                return f"{span} 시간대별로 평균을 내면 전기를 {f['적게 쓰는 시간대']}시에 가장 적게 씁니다({_mw(f['그때 최소 평균'])})."
            return (f"{span} 시간대별로 평균을 내면 전기를 {f['많이 쓰는 시간대']}시에 가장 많이 쓰고({_mw(f['그때 평균'])}), "
                    f"{f['적게 쓰는 시간대']}시에 가장 적게 씁니다({_mw(f['그때 최소 평균'])}).")
        low = re.search(r"적게|적은|적었|낮|최저|최소|덜", question)
        high = re.search(r"많|높|최고|최대|피크", question)
        if most and bool(low) != bool(high):
            w = "최소" if low else "최대"
            return f"{span}에 전기를 가장 {'적게' if low else '많이'} 쓴 때는 {_when(st, f[w + ' 시각'])}, {_mw(f[w])}입니다. {'하루' if st['시작'] == st['끝'] else '이 기간'} 평균은 {_mw(f['평균'])}입니다."
        if "하루 평균보다(%)" in f and re.search(MUCH, question) and not re.search(r"보다|비교|대비|비해", question):
            gap = f["하루 평균보다(%)"]
            than = "하루 평균과 비슷하게 전기를" if abs(gap) < .5 else f"하루 평균보다 전기를 {abs(gap):.1f}% {'더' if gap > 0 else '덜'}"
            return f"{span} {f['하루의 한때'].split('(')[0]}에는 {than} 썼습니다. 이 시간대의 평균은 {_mw(f['평균'])}입니다. " + _ends(st, f)
        if "견줌" in f and re.search(MUCH, question):
            gap = f["견줌"]["차이(%)"]
            than = f"{'과' if f['견줌']['때'].endswith('일') else '와'} 비슷하게 전기를" if abs(gap) < .5 else f"보다 전기를 평균 {abs(gap):.1f}% {'더' if gap > 0 else '덜'}"
            return f"{span}에는 {f['견줌']['때']}{than} 썼습니다. 평균은 {_mw(f['평균'])}입니다. " + _ends(st, f)
        if re.search(r"지금|현재", question) and "까지" not in question and st["시작"] == st["끝"]:
            if _now(f):
                return _now(f) + f"지금까지 평균은 {_mw(f['평균'])}이고, {_when(st, f['최대 시각'])}에 {_mw(f['최대'])}로 가장 많이 썼습니다."
            return f"{_latest(f)} 이날 평균은 {_mw(f['평균'])}이고, {_when(st, f['최대 시각'])}에 {_mw(f['최대'])}로 가장 많이 썼습니다."
    if st["종류"] == "가격" and "비교" not in f and re.search(r"주말|평일", question) and "평일 평균" in f and "주말 평균" in f:
        d = f["주말 평균"] - f["평일 평균"]
        return (f"{span} 도매가격(SMP)은 주말이 평일{red}보다 평균 {abs(d):,.2f}원/kWh({abs(d) / f['평일 평균'] * 100:.1f}%) {'비쌌' if d > 0 else '쌌'}습니다. "
                f"평균은 평일이 {f['평일 평균']:,.2f}원/kWh, 주말이 {f['주말 평균']:,.2f}원/kWh입니다.")
    clock = re.search(r"시간대|보통|하루\s*중|하루에|(?:싼|비싼)\s*(?:시간|시각|때)", question)  # 「싼 시간」은 하루 중 어느 때인지, 「쌌던 시간」은 그 한 시각
    if st["종류"] == "가격" and (most or clock) and "비교" not in f:
        if clock and f["자료 시간"] > 24:
            return (f"{span} 도매가격(SMP)은 시간대별로 평균을 내면 {f['가장 비싼 시간대']}시가 가장 비싸고({f['가장 비싼 시간대 평균']:,.2f}원/kWh), "
                    f"{f['가장 싼 시간대']}시가 가장 쌉니다({f['가장 싼 시간대 평균']:,.2f}원/kWh).")
        low, high = re.search(r"(?<!비)(?:쌌|싼|싸|쌀)|낮|최저", question), re.search(r"비싸|비쌌|비싼|비쌀|높|최고", question)
        if bool(low) != bool(high):
            w = "최저" if low else "최고"
            return (f"{span}에 도매가격(SMP)이 가장 {'쌌던' if low else '비쌌던'} 때는 {_when(st, f[w + ' 시각'])}, {f[w]:,.2f}원/kWh입니다. "
                    f"{'하루' if st['시작'] == st['끝'] else '이 기간'} 평균은 {f['평균']:,.2f}원/kWh입니다.")
    if st["종류"] == "예측" and "채점 시간" in f.get("우리 모델", {}) and re.search(r"오차|정확|맞|틀|빗나", question):
        g = f["우리 모델"]
        s = f"실제 값이 들어온 {g['채점 시간']}시간을 비교하면 우리 모델의 예측은 평균 {_mw(g['평균 절대 오차'])}({g['평균 절대 오차(%)']:.1f}%) 빗나갔습니다."
        return s + (" " + sentence(st, {k: v for k, v in f.items() if k != "우리 모델"}, []) if "평균 오차" in f else "")
    if st["종류"] == "가격예측" and "채점" in f and re.search(r"오차|정확|맞|틀|빗나|잘\s*(?:돼|되)", question):  # 얼마나 맞는지를 물었으면 그것부터
        whole = sentence(st, f, [])
        score = f" 실제 가격이 나온 {f['채점']['시간']}시간을 비교하면 평균 {f['채점']['평균 절대 오차']:,}원/kWh 빗나갔습니다."
        return f"실제 가격이 나온 {f['채점']['시간']}시간을 비교하면 우리 모델의 도매가격(SMP) 예측은 평균 {f['채점']['평균 절대 오차']:,}원/kWh 빗나갔습니다." + whole.split(score)[1] + " " + whole.split(score)[0]
    if st["종류"] == "발전원" and most and "태양광 최대" in f and re.search(r"태양광", question) and re.search(r"언제|시간|몇\s*시|때|날", question) and re.search(r"많|높|최대|최고", question):
        return f"{span} 태양광은 {_when(st, f['태양광 최대 시각'])}에 {f['태양광 최대']:,}MW로 가장 많이 나왔습니다. " + "".join(f"{'하루' if st['시작'] == st['끝'] else '이 기간'} 평균은 {r['평균']:,}MW이고, 전체 발전량의 {r['비중']:.1f}%입니다." for r in f["발전원"] if r["이름"] == "태양광")
    if st["종류"] == "발전원" and not most:
        add = re.search(r"합치|합쳐|합하|합계|더하면", question)
        two = "" if add else versus(question, span, f)
        if two:
            return two
        said = re.sub(r"원전", "원자력", re.sub(r"(?<!유연)석탄", "유연탄 국내탄", re.sub(r"LNG", "가스", question)))
        rows = [r for r in f["발전원"] if r["이름"] in said]
        if add and len(rows) > 1:
            return (f"{span} {', '.join(r['이름'] for r in rows)}을 합치면 전체 발전량의 {sum(r['비중'] for r in rows):.1f}%({sum(r['평균'] for r in rows):,}MW)입니다. ".replace("가스을", "가스를").replace("유류을", "유류를").replace("양수을", "양수를")
                    + ", ".join(f"{r['이름']} {r['비중']:.1f}%({r['평균']:,}MW)" for r in rows) + f"이고, 전체는 평균 {f['합계 평균']:,}MW입니다.")
        if rows:
            s = f"{span} 발전량에서 " + ", ".join(f"{r['이름']}은 {r['비중']:.1f}%({r['평균']:,}MW)".replace("가스은", "가스는").replace("유류은", "유류는").replace("양수은", "양수는") for r in rows)
            s += f"입니다. 전체는 평균 {f['합계 평균']:,}MW입니다."
            if "신재생" in said and (sun := next((r for r in f["발전원"] if r["이름"] == "태양광"), None)):  # 이 자료의 신재생에는 태양광이 들어 있지 않다
                new = next(r for r in rows if r["이름"] == "신재생")
                s += f" 이 자료의 신재생에는 태양광이 들어 있지 않습니다. " + ("" if sun in rows else f"태양광은 {sun['비중']:.1f}%입니다. ") + f"둘을 합치면 {new['비중'] + sun['비중']:.1f}%입니다."
            if "태양광" in said and "태양광 최대" in f:
                s += f" 태양광은 {_when(st, f['태양광 최대 시각'])}에 {f['태양광 최대']:,}MW로 가장 많았습니다."
            return s
    return ""


def extra(question, st, f):
    """묻는 말에 꼭 붙여야 하는 단서: 물은 발전원, 자료가 빈 기간, 원인은 말하지 못함."""
    out = f" {f['하루의 한때']}만 본 값입니다." if f and "하루의 한때" in f else ""
    if f and st["종류"] == "발전원":
        for r in f["발전원"][3:] if not direct(question, st, f) else []:  # 물은 발전원이 위 셋에 없으면 따로 말한다
            if r["이름"] in question:
                out += f" {r['이름']}은 {r['비중']:.1f}%({r['평균']:,}MW)입니다."
    if f and "자료 시간" in f and st["종류"] != "예측":
        a, b = map(int, re.search(r"(\d+)~(\d+)시", f["하루의 한때"]).groups()) if "하루의 한때" in f else (0, 23)
        asked = ((st["끝"] - st["시작"]).days + 1) * (b - a + 1)
        today = "한 주 전보다(%)" in f or "지난 시간" in f  # 오늘은 아직 지나지 않은 시간이 빈 것이라 밝힐 일이 아니다
        if f["자료 시간"] < 0.9 * asked and not today and "견준 시각" not in f.get("비교", {}):
            out += f" 이 기간 {asked:,}시간 가운데 자료가 있는 {f['자료 시간']:,}시간으로 계산했습니다."
    if f and st["종류"] == "발전원" and re.search(r"늘|줄|추세|추이|증가|감소", question) and (st["끝"] - st["시작"]).days < 60:
        out += " 모은 기간이 짧아 늘고 있는지 줄고 있는지는 아직 알 수 없습니다."
    if f and "비교" not in f and "지난 네 주 평균" in f and re.search(r"왜|이유|원인|때문|싼\s*편|비싼\s*편|(?:이렇게|많이|더|좀)\s*(?:싸|싼|비싸|비싼|쌌|비쌌)|평소", question):
        gap = (f["평균"] / f["지난 네 주 평균"] - 1) * 100
        out += f" 지난 네 주 평균({f['지난 네 주 평균']:,.2f}원/kWh)" + ("과 비슷합니다." if abs(gap) < 3 else f"보다 {abs(gap):.0f}% {'비쌉니다' if gap > 0 else '쌉니다'}.")
        if (r := f.get("쉬는 날")) and gap < -3 and r["평일보다(%)"] < 0:
            return out + f" {'주말이라' if r['이름'] == '주말' else '공휴일(' + r['이름'] + ')이라'} 전기를 덜 쓰는 날입니다. 지난 1년 동안 주말과 공휴일의 도매가격은 평일보다 평균 {abs(r['평일보다(%)']):.0f}% 쌌습니다. 다른 까닭이 더 있는지는 이 숫자만으로 알 수 없습니다."
    if f and re.search(r"왜|이유|원인|때문", question) and st["종류"] != "이상":
        out += " 왜 그랬는지는 이 숫자만으로 알 수 없습니다."
    return out


def lately(question, st, f):
    """「요즘 도매가격 싼 편이야?」의 첫 문장. 지난 1년의 평균과 1년 전 같은 때에 견준다. 그런 질문이 아니면 빈 글."""
    r = (f or {}).get("지난 1년과")
    if st["종류"] != "가격" or not r or "비교" in f or not re.search(r"(?:싼|비싼)\s*편|비싸|싸|비싼가|싼가|비쌌|쌌", question) or re.search(r"언제|몇\s*시|시간|제일|가장|날", question):
        return ""
    than = lambda v: "과 비슷합니다" if abs(f["평균"] / v - 1) < .03 else f"보다 {abs(f['평균'] / v - 1) * 100:.0f}% {'비쌉니다' if f['평균'] > v else '쌉니다'}"  # noqa: E731
    return f"요즘 도매가격(SMP)은 지난 1년 평균({r['1년 평균']:,.2f}원/kWh){than(r['1년 평균'])}. 1년 전 같은 때의 평균({r['1년 전 같은 때']:,.2f}원/kWh){than(r['1년 전 같은 때'])}. "


def rest_of_day(question, sections):
    """「오늘 전기 언제 제일 많이 써?」를 하루가 덜 지났을 때 물으면, 지금까지 가운데서가 아니라 남은 시간의 예측까지 넣어 답한다. 아니면 빈 문자열."""
    if len(sections) != 2 or [st["종류"] for st, _, _ in sections] != ["요약", "예측"] or not all(f for _, f, _ in sections) or re.search(r"[쓴썼]", question):
        return ""
    (st, f, _), x = sections[0], sections[1][1].get("우리 모델", {}).get("고친 예측")
    low, high = re.search(r"적게|적은|낮|최저|최소|덜", question), re.search(r"많|높|최고|최대|피크", question)
    if not x or "최대" not in f or st["시작"] != st["끝"] or bool(low) == bool(high) or not re.search(r"제일|가장|젤|최고|최대|최저|최소|피크", question):
        return ""
    w, how = ("최소", "적게") if low else ("최대", "많이")
    at, v = (x["가장 적게 쓸 시각"], x["가장 적은 예측"]) if low else (x["가장 많이 쓸 시각"], x["예측"])
    if (v < f[w]) if low else (v > f[w]):
        return (f"{st['시작']}에 전기를 가장 {how} 쓸 때는 {int(at[:-1])}시, {_mw(v)}로 예측합니다. " + ("" if low else f"대개 {_mw(x['아래'])}~{_mw(x['위'])} 사이에 듭니다. ")
                + f"지금까지는 {_when(st, f[w + ' 시각'])}에 {_mw(f[w])}로 가장 {how} 썼습니다. {x['부터']}시부터는 지금까지의 실제 값을 보고 고친 예측입니다.")
    return f"{st['시작']}에 전기를 가장 {how} 쓴 때는 {_when(st, f[w + ' 시각'])}, {_mw(f[w])}입니다. 남은 시간에도 이보다 {'덜' if low else '더'} 쓰지 않을 것으로 봅니다. 남은 시간 가운데서는 {int(at[:-1])}시에 {_mw(v)}로 가장 {how} 쓸 것으로 예측합니다."


def template(question, sections):
    """규칙 경로 · Claude 문장이 대조에 걸렸을 때의 답."""
    def told(f):  # 오늘 예측만 물었으면 전력거래소 예측의 채점은 문장에서 뺀다(숫자 표에는 남음)
        if f and "우리 모델" in f and not re.search(r"거래소|오차|정확|맞|틀|빗나", question):
            return {k: v for k, v in f.items() if k != "평균 오차"}
        if f and len(f.get("날마다", ())) == 1 and re.search(r"(?:제일|가장|젤)\s*(?:적|덜|낮)", question):
            return f | {"적은 때를 물음": True}
        if f and "최대 차이" in f and re.search(r"피크|최대\s*(?:전력|수요|부하|값|치)|최고\s*(?:수요|전력)", question):
            return f | {"최대를 물음": True}
        return f
    s = rest_of_day(question, sections) or " ".join((direct(question, st, f) or lately(question, st, f) + first(st, f) + sentence(st, told(f), lines)) + extra(question, st, f) for st, f, lines in sections)
    if (part := re.search(r" [가-힣\s]+\([\d~시, ]+\)만 본 값입니다\.", s)) and s.count(part[0]) > 1:  # 두 분석이 같은 말을 붙였으면 맨 뒤에 한 번만
        s = s.replace(part[0], "", s.count(part[0]) - 1)
    kinds = {st["종류"] for st, _, _ in sections}
    if "내일" in question and "예측" in kinds and "며칠예측" not in kinds:
        s += " 내일 예측은 자정이 지나 오늘 자료가 다 모이면 나옵니다."
    if "며칠예측" in kinds and re.search(r"(?:어제|오늘|그제|지난|작년|평소)\S*\s*.*(?:보다|비해|비교|대비)|(?:보다|비해|비교|대비).*(?:어제|오늘|그제|지난|작년)", question):
        s += " 예측을 지난 값과 바로 비교해 드리지는 못합니다. 지난 날은 따로 물어보세요."
    return s


def _short(err):
    return f"{type(err).__name__}: " + " ".join(str(err).split())[:160]


class ClaudeNarrator:
    def __init__(self, cl, usage):
        self.cl, self.usage = cl, usage

    def write(self, question, sections):
        body = "\n\n".join("\n".join(lines) for _, _, lines in sections)
        try:
            ans = llm.ask_json(self.cl, self.usage, SYSTEM, f"질문: {question}\n\n분석 결과:\n{body}", SCHEMA)["답"]
        except Exception as err:  # noqa: BLE001 — API 오류 · 거절 · 잘린 응답 · 모양이 다른 JSON
            return template(question, sections), f"Claude 문장 쓰기가 실패해 정해진 문장으로 답함({_short(err)})"
        bad = unknown_numbers(ans, body + "\n" + question)
        if bad:
            return template(question, sections), f"Claude 문장에 분석 결과에 없는 숫자({', '.join(bad[:5])})가 있어 정해진 문장으로 바꿈"
        return ans, ""


class TemplateNarrator:
    def write(self, question, sections):
        return template(question, sections), ""
