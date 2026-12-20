"""질문 하나에 답 보고서 하나.

    python -m analyst.ask "2025년 7월에 평소와 다르게 쓴 시간이 있었어?" --collected data --out data/answers
    python -m analyst.ask "…" --stub      # 키가 있어도 대역 계획기 · 정해진 문장으로

ANTHROPIC_API_KEY가 없으면 저절로 대역으로 돈다.
DATA_GO_KR_KEY가 있으면 계획한 기간에 저장소에 없는 날(SMP · 날씨)을 그 자리에서 받아 --collected 에 더한다.
"""

import argparse
import re
from pathlib import Path

from ..sources.base import now_kst, service_key
from . import data as data_mod
from . import llm
from .analyses import RUN
from .fetch import fill
from .narrator import ClaudeNarrator, TemplateNarrator
from .planner import ClaudePlanner, StubPlanner, check


def answer(question, data, today, cl=None, fetcher=None):
    """마크다운 보고서와 쓴 계획을 돌려준다.

    fetcher(plan, data) → (새 Data 또는 None, 메모 목록): 계획한 기간에 빠진 자료를 받아 오는 단계(없으면 건너뜀).
    """
    usage = llm.Usage()
    planner = ClaudePlanner(cl, usage) if cl else StubPlanner()
    plan = planner.plan(question, data, today)
    got = []
    if fetcher and plan.get("답할_수_있음", True):
        new, got = fetcher(plan, data)
        data = new or data
    steps, notes = check(plan, data) if plan.get("답할_수_있음", True) else ([], [])
    notes = got + notes
    sections = []
    for st in steps:
        facts, lines = RUN[st["종류"]](data, st["시작"], st["끝"], a2=st["비교_시작"], b2=st["비교_끝"])
        sections.append((st, facts, lines))
    lines = [f"# 질문: {question}", "", f"_{now_kst():%Y-%m-%d %H:%M} KST · 계획: {planner.name}_", "", "## 답", ""]
    if not plan.get("답할_수_있음", True):
        lines.append(f"지금 있는 자료로는 답할 수 없습니다. {plan.get('못_하는_이유', '')}")
    elif not sections:
        lines.append("자료가 있는 기간에 맞는 분석이 없었습니다. " + " ".join(notes))
    else:
        narrator = ClaudeNarrator(cl, usage) if cl else TemplateNarrator()
        text, warn = narrator.write(question, sections)
        lines.append(text)
        if warn:
            notes.append(warn)
    lines += ["", "## 계획", "", f"- 이해: {plan.get('이해', question)}"]
    for st in steps:
        extra = f" · 비교 {st['비교_시작']}~{st['비교_끝']}" if st["비교_시작"] else ""
        lines.append(f"- {st['종류']}: {st['시작']}~{st['끝']}{extra}")
    lines += [f"- 메모: {n}" for n in notes]
    if sections:
        lines += ["", "## 숫자(코드가 계산)", ""]
        for _, _, sec in sections:
            lines += sec + [""]
    lines += ["## 자료와 한계", "", data.coverage_text(),
              "- 2026년 1월~12월 15일 수요는 아직 없음(2026년 연간 파일이 나오면 채움). "
              "시간별 수요는 날짜로 받는 API가 없어 질문 때 받아 올 수 없습니다.",
              f"- 실행: {usage.text()}", ""]
    return "\n".join(lines), plan


def slug(q):
    return re.sub(r"[^0-9A-Za-z가-힣]+", "-", q).strip("-")[:40]


def main(argv=None):
    p = argparse.ArgumentParser(description="질문하면 답한다")
    p.add_argument("question")
    p.add_argument("--collected", type=Path, help="data 브랜치 폴더(없으면 2025년 연간 자료만)")
    p.add_argument("--out", type=Path, default=Path("answers"))
    p.add_argument("--stub", action="store_true", help="Claude API를 부르지 않음")
    a = p.parse_args(argv)
    cl = None if a.stub else llm.client()
    today = now_kst().date()
    fetcher = None
    if a.collected is not None:
        def fetcher(plan, data):
            changed, notes = fill(plan, data, a.collected, service_key(), today)
            return (data_mod.load(a.collected) if changed else None), notes
    text, _ = answer(a.question, data_mod.load(a.collected), today, cl, fetcher)
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{now_kst():%Y-%m-%d-%H%M}-{slug(a.question)}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
