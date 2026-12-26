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


def sentence(st, f, lines):
    """분석 하나의 사실(dict)로 정해진 틀의 문장을 만든다. 숫자는 모두 f에 있는 값."""
    k = st["종류"]
    span = f"{st['시작']}~{st['끝']}" if st["시작"] != st["끝"] else f"{st['시작']}"
    if f is None:
        return lines[0]
    if k == "요약":
        s = (f"{span} 전국 수요는 평균 {_mw(f['평균'])}였고, 가장 많이 쓴 때는 {f['최대 시각']}({_mw(f['최대'])}), "
             f"가장 적게 쓴 때는 {f['최소 시각']}({_mw(f['최소'])})입니다.")
        if "평일 평균" in f and "주말 평균" in f:
            s += f" 평일 평균은 {_mw(f['평일 평균'])}, 주말 평균은 {_mw(f['주말 평균'])}입니다."
        return s
    if k == "이상":
        if f.get("판정 불가 시간") and f["판정 불가 시간"] == f["전체 시간"]:
            return (f"{span}은 평소와 달랐는지 아직 판정할 수 없습니다. 앞뒤 4주에 견줄 같은 요일의 자료가 3주는 있어야 하는데 "
                    "모자랍니다.")
        if not f["이상 시간"]:
            s = f"{span}에는 앞뒤 4주 같은 요일·같은 시각보다 2.5표준편차 넘게 벗어난 시간(공휴일 제외)이 없었습니다."
        else:
            top = f["가장 큰 이상 구간"]
            s = (f"{span}에 평소와 다르게 쓴 시간은 {f['이상 시간']}시간({f['이상 구간 수']}개 구간)이고, "
                 f"가장 크게 벗어난 이상 구간은 {top['시작']}~{top['끝']}({top['방향']}, 최대 z {top['최대 z']:.2f})입니다.")
        if f.get("판정 불가 시간"):
            s += f" 자료가 모자라 판정하지 못한 시간이 {f['판정 불가 시간']}시간 있습니다."
        if f["공휴일(정상) 시간"]:
            s += f" 공휴일이라 평소와 달랐던 시간은 {f['공휴일(정상) 시간']}시간으로 따로 셌습니다."
        return s
    if k == "비교":
        f1, f2, d = f["기간"], f["비교 기간"], f["평균 차이"]
        more = "많았" if d > 0 else "적었"
        return (f"{span} 평균은 {_mw(f1['평균'])}, {st['비교_시작']}~{st['비교_끝']} 평균은 {_mw(f2['평균'])}로, "
                f"앞 기간이 {abs(d):,}MW({abs(f['평균 차이(%)']):.1f}%) {more}습니다. "
                f"최대는 {_mw(f1['최대'])}와 {_mw(f2['최대'])}입니다.")
    if k == "날씨관계":
        return (f"{span} 평일 {f['평일 수']}일을 보면 하루 평균 수요와 기온의 상관계수는 {f['기온 상관계수']:.2f}"
                f"(1°C에 {f['기온 기울기(MW/°C)']:+,}MW), 일조와의 상관계수는 {f['일조 상관계수']:.2f}"
                f"(1시간에 {f['일조 기울기(MW/시간)']:+,}MW)입니다. 상관은 원인을 말하지 않습니다.")
    if k == "가격":
        s = (f"{span} SMP(육지)는 평균 {f['평균']:,.2f}원/kWh였고, 가장 비쌌던 때는 {f['최고 시각']}"
             f"({f['최고']:,.2f}원/kWh), 가장 쌌던 때는 {f['최저 시각']}({f['최저']:,.2f}원/kWh)입니다.")
        if f["자료 시간"] > 24:
            s += (f" 하루 중에는 {f['가장 비싼 시간대']}시가 평균 {f['가장 비싼 시간대 평균']:,.2f}원/kWh로 가장 비쌌고 "
                  f"{f['가장 싼 시간대']}시가 {f['가장 싼 시간대 평균']:,.2f}원/kWh로 가장 쌌습니다.")
        if "비교" in f:
            c = f["비교"]
            more = "비쌌" if c["차이"] > 0 else "쌌"
            s = (f"{span} SMP(육지) 평균은 {f['평균']:,.2f}원/kWh, {st['비교_시작']}~{st['비교_끝']} 평균은 {c['평균']:,.2f}원/kWh로, "
                 f"앞 기간이 {abs(c['차이']):,.2f}원/kWh {more}습니다.")
        elif "해" in f:
            s = "SMP(육지)의 해마다 평균은 " + ", ".join(f"{r['해']}년{r['까지']} {r['평균']:,.2f}원/kWh" for r in f["해"]) + "입니다. " + s
        return s
    if k == "가격예측":
        s = (f"우리 모델은 {f['예측한 날']} SMP(육지)를 평균 {f['평균']:,}원/kWh로 예측했습니다. 가장 비쌀 때는 {f['가장 비쌀 시각']}시"
             f"({f['그때 예측']:,}원/kWh), 가장 쌀 때는 {f['가장 쌀 시각']}시({f['그때 최소 예측']:,}원/kWh)입니다.")
        if "채점" in f:
            s += f" 지금까지 실제 가격이 나온 {f['채점']['시간']}시간에서는 평균 {f['채점']['평균 절대 오차']:,}원/kWh 차이 났습니다."
        else:
            s += " 아직 실제 가격과 견준 시간은 없습니다."
        return s + " 시험에서는 평균 8.1원/kWh쯤 빗나갔고, 가장 비싼 시각은 잘 못 맞힙니다."
    if k == "연도별":
        a, b, top = f["해"][0], f["해"][-1], f["최대가 가장 큰 해"]
        d = f["처음과 끝 평균 차이(%)"]
        return (f"해마다의 평균 수요는 {a['해']}년 {_mw(a['평균'])}에서 {b['해']}년 {_mw(b['평균'])}로 {abs(d):.1f}% "
                f"{'늘었' if d > 0 else '줄었'}습니다. 가장 많이 쓴 순간은 {top['최대 시각']}({_mw(top['최대'])})입니다.")
    if k == "예측":
        s = ""
        if "우리 모델" in f:
            g = f["우리 모델"]
            s = (f"우리 모델은 {g['예측한 날']}에 {g['가장 많이 쓸 시각']}에 가장 많은 {_mw(g['그때 예측'])}, "
                 f"{g['가장 적게 쓸 시각']}에 가장 적은 {_mw(g['그때 최소 예측'])}를 쓸 것으로 예측했습니다.")
            if "채점 시간" in g:
                s += f" 실제 값이 들어온 {g['채점 시간']}시간에서는 평균 {_mw(g['평균 절대 오차'])}({g['평균 절대 오차(%)']:.1f}%) 차이 났습니다."
        if "평균 오차" not in f:
            return s
        s += " " if s else ""
        more = "많았" if f["평균 오차"] > 0 else "적었"
        return s + (f"{span} 전력거래소의 하루 전 예측수요는 실제와 평균 {f['평균 절대 오차']:,}MW({f['평균 절대 오차(%)']:.1f}%) 차이 났고, "
                    f"평균으로는 실제가 예측보다 {abs(f['평균 오차']):,}MW {more}습니다. 가장 크게 빗나간 때는 "
                    f"{f['최대 오차 시각']}(예측 {f['그때 예측']:,}MW · 실제 {f['그때 실제']:,}MW)입니다.")
    if k == "발전원":
        top = f["발전원"][:3]
        s = (f"{span} 발전량은 " + ", ".join(f"{r['이름']} {r['비중']:.1f}%({r['평균']:,}MW)" for r in top)
             + f" 순으로 많았고, 합계는 평균 {f['합계 평균']:,}MW였습니다.")
        if "태양광 최대" in f:
            s += f" 태양광이 가장 많았던 때는 {f['태양광 최대 시각']}({f['태양광 최대']:,}MW)입니다."
        return s
    return lines[0]


def first(st, f):
    """시각을 콕 집어 물었으면 그 시각의 값을 맨 앞에 답한다."""
    at = (f or {}).get("물은 시각")
    if not at:
        return ""
    unit = "원/kWh" if st["종류"].startswith("가격") else "MW"
    what = ("예측 " if st["종류"].endswith("예측") else "") + ("값" if at["날 수"] == 1 else "평균")
    return f"{at['시']}시의 {what}은 {at['값']:,}{unit}입니다. "


def extra(question, st, f):
    """묻는 말에 꼭 붙여야 하는 단서: 물은 발전원, 자료가 빈 기간, 원인은 말하지 못함."""
    out = ""
    if f and st["종류"] == "발전원":
        for r in f["발전원"][3:]:  # 물은 발전원이 위 셋에 없으면 따로 말한다
            if r["이름"] in question:
                out += f" {r['이름']}은 {r['비중']:.1f}%({r['평균']:,}MW)입니다."
    if f and "자료 시간" in f and st["종류"] != "예측":
        asked = ((st["끝"] - st["시작"]).days + 1) * 24
        if f["자료 시간"] < 0.9 * asked:
            out += f" 이 기간 {asked:,}시간 가운데 자료가 있는 {f['자료 시간']:,}시간만 본 값입니다."
    if f and re.search(r"왜|이유|원인|때문", question) and st["종류"] != "이상":
        out += " 왜 그랬는지는 이 숫자만으로 알 수 없습니다."
    return out


def template(question, sections):
    """규칙 경로 · Claude 문장이 대조에 걸렸을 때의 답."""
    def told(f):  # 오늘 예측만 물었으면 전력거래소 예측의 채점은 문장에서 뺀다(숫자 표에는 남음)
        if f and "우리 모델" in f and not re.search(r"거래소|오차|정확|맞|틀|빗나", question):
            return {k: v for k, v in f.items() if k != "평균 오차"}
        return f
    s = " ".join(first(st, f) + sentence(st, told(f), lines) + extra(question, st, f) for st, f, lines in sections)
    if "내일" in question and any(st["종류"] == "예측" for st, _, _ in sections):
        s += " 내일 하루의 예측은 자정이 지나 오늘 수요가 다 모인 뒤에 만듭니다."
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
