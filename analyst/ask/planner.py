"""① 계획기 — 질문을 {분석 종류, 기간} 목록으로 바꾼다.

ClaudePlanner는 Claude API(구조화 출력)로, StubPlanner는 키 없이 낱말과 날짜 규칙으로 고른다.
어느 쪽이든 결과는 check()를 거쳐 자료가 있는 기간으로 맞춘다.
"""

import re
from datetime import date, timedelta

import pandas as pd

from . import llm
from .analyses import KINDS

SCHEMA = {
    "type": "object",
    "properties": {
        "이해": {"type": "string", "description": "질문을 한 문장으로 다시 쓴 것"},
        "답할_수_있음": {"type": "boolean"},
        "못_하는_이유": {"type": "string", "description": "답할 수 없으면 그 이유, 아니면 빈 문자열"},
        "분석": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "종류": {"type": "string", "enum": list(KINDS)},
                    "시작": {"type": "string", "description": "YYYY-MM-DD"},
                    "끝": {"type": "string", "description": "YYYY-MM-DD"},
                    "비교_시작": {"type": "string", "description": "비교일 때만 YYYY-MM-DD, 아니면 빈 문자열"},
                    "비교_끝": {"type": "string", "description": "비교일 때만 YYYY-MM-DD, 아니면 빈 문자열"},
                },
                "required": ["종류", "시작", "끝", "비교_시작", "비교_끝"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["이해", "답할_수_있음", "못_하는_이유", "분석"],
    "additionalProperties": False,
}

SYSTEM = """너는 전력 데이터 분석 프로그램의 계획기다. 사용자의 질문을 읽고, 아래 분석 중 무엇을 어느 기간에 돌릴지 JSON으로만 정한다.
숫자를 계산하거나 답을 쓰지 않는다. 분석은 1~3개. 기간은 반드시 「있는 자료」 안에서 고른다.
질문이 기간을 말하지 않으면 있는 자료의 가장 최근 4주를 쓴다. 「작년」「지난달」 같은 말은 오늘 날짜로 푼다.
「월」만 말하면 그 달 1일~말일, 「계절」은 여름 6~8월 · 겨울 12~2월(같은 해 1~2월과 12월) · 봄 3~5월 · 가을 9~11월.
있는 자료로 답할 수 없는 질문(다른 원천이 필요하거나 기간에 자료가 없음)은 답할_수_있음=false와 이유를 적는다."""


def prompt(question, data, today):
    kinds = "\n".join(f"- {k}: {v}" for k, v in KINDS.items())
    return f"오늘: {today}\n\n있는 자료:\n{data.coverage_text()}\n\n분석:\n{kinds}\n\n질문: {question}"


class ClaudePlanner:
    name = "Claude"

    def __init__(self, cl, usage):
        self.cl, self.usage = cl, usage

    def plan(self, question, data, today):
        return llm.ask_json(self.cl, self.usage, SYSTEM, prompt(question, data, today), SCHEMA)


# ---------- 키 없이 도는 대역 ----------

SEASON = {"봄": (3, 5), "여름": (6, 8), "가을": (9, 11)}


def _month_range(y, m):
    a = date(y, m, 1)
    b = (pd.Timestamp(a) + pd.offsets.MonthEnd(0)).date()
    return a, b


def _periods(q, today, last):
    """질문에서 기간을 순서대로 뽑는다. 해가 없으면 자료의 마지막 해."""
    out = []
    pat = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})|(?:(\d{4})년\s*)?(\d{1,2})월(?:\s*(\d{1,2})일)?|(?:(\d{4})년\s*)?(봄|여름|가을|겨울)")
    year = last.year
    for m in pat.finditer(q):
        if m.group(1):
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            out.append((d, d))
        elif m.group(5):
            y = int(m.group(4)) if m.group(4) else year
            year = y
            if m.group(6):
                d = date(y, int(m.group(5)), int(m.group(6)))
                out.append((d, d))
            else:
                out.append(_month_range(y, int(m.group(5))))
        else:
            y = int(m.group(7)) if m.group(7) else year
            year = y
            if m.group(8) == "겨울":
                out.append((date(y, 12, 1), date(y, 12, 31)))
            else:
                a, b = SEASON[m.group(8)]
                out.append((date(y, a, 1), _month_range(y, b)[1]))
    if not out and "작년" in q:
        out.append((date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)))
    return out


class StubPlanner:
    name = "대역(규칙)"

    def plan(self, question, data, today):
        last = data.demand.dropna().index.max().date()
        ps = _periods(question, today, last) or [(last - timedelta(days=27), last)]
        q = question
        if re.search(r"비교|대비|보다|차이", q) and len(ps) >= 2:
            kind = "비교"
        elif re.search(r"날씨|기온|온도|일조|햇빛|더위|추위", q):
            kind = "날씨관계"
        elif re.search(r"이상|평소|특이|튀|벗어", q):
            kind = "이상"
        else:
            kind = "요약"
        (a, b) = ps[0]
        a2, b2 = ps[1] if kind == "비교" else ("", "")
        return {"이해": question, "답할_수_있음": True, "못_하는_이유": "",
                "분석": [{"종류": kind, "시작": str(a), "끝": str(b), "비교_시작": str(a2), "비교_끝": str(b2)}]}


def check(plan, data):
    """날짜를 읽고, 자료가 있는 범위로 줄이고, 고친 것을 메모로 남긴다."""
    first = data.demand.dropna().index.min().date()
    last = data.demand.dropna().index.max().date()
    out, notes = [], []
    for st in plan.get("분석", [])[:3]:
        try:
            a, b = date.fromisoformat(st["시작"]), date.fromisoformat(st["끝"])
            a2 = date.fromisoformat(st["비교_시작"]) if st.get("비교_시작") else None
            b2 = date.fromisoformat(st["비교_끝"]) if st.get("비교_끝") else None
        except ValueError:
            notes.append(f"날짜를 읽지 못해 뺀 분석: {st}")
            continue
        if a > b:
            a, b = b, a
        if b < first or a > last:
            notes.append(f"{st['종류']} {a}~{b}: 수요 자료({first}~{last}) 밖이라 뺌")
            continue
        if a < first or b > last:
            notes.append(f"{st['종류']} {a}~{b} → 자료가 있는 {max(a, first)}~{min(b, last)}로 줄임")
            a, b = max(a, first), min(b, last)
        out.append({"종류": st["종류"], "시작": a, "끝": b, "비교_시작": a2, "비교_끝": b2})
    return out, notes
