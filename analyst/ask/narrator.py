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


def template(question, sections):
    """키가 없거나 Claude 문장이 대조에 걸렸을 때: 각 분석의 첫 사실 줄을 잇는다."""
    firsts = [next((l[2:] for l in lines if l.startswith("- ")), lines[0]) for _, lines in sections]
    return " ".join(firsts)


class ClaudeNarrator:
    def __init__(self, cl, usage):
        self.cl, self.usage = cl, usage

    def write(self, question, sections):
        body = "\n\n".join("\n".join(lines) for _, lines in sections)
        ans = llm.ask_json(self.cl, self.usage, SYSTEM, f"질문: {question}\n\n분석 결과:\n{body}", SCHEMA)["답"]
        bad = unknown_numbers(ans, body + "\n" + question)
        if bad:
            return template(question, sections), f"Claude 문장에 분석 결과에 없는 숫자({', '.join(bad[:5])})가 있어 정해진 문장으로 바꿈"
        return ans, ""


class TemplateNarrator:
    def write(self, question, sections):
        return template(question, sections), ""
