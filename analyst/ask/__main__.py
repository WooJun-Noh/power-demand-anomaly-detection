"""질문 하나에 답 보고서 하나.

    python -m analyst.ask "2025년 7월에 평소와 다르게 쓴 시간이 있었어?" --collected data --out data/answers
    python -m analyst.ask "…" --stub      # 키가 있어도 대역 계획기 · 정해진 문장으로

ANTHROPIC_API_KEY가 없으면 저절로 대역으로 돈다.
DATA_GO_KR_KEY가 있으면 계획한 기간에 저장소에 없는 날(SMP · 날씨)을 그 자리에서 받아 --collected 에 더한다.
"""

import argparse
import re
import urllib.request
from pathlib import Path

from ..sources.base import now_kst, service_key
from . import data as data_mod
from . import llm, words
from .analyses import run
from .fetch import fill
from .left import lead
from .money import reply as money_reply
from .town import reply as town_reply
from .narrator import ClaudeNarrator, TemplateNarrator
from .planner import ClaudePlanner, StubPlanner, check, no_data
from .live import BASE, Files, Missing, reply as live_reply
from .talk import reply as talk_reply


def now_reply(question):
    """지금 붐비는지, 빈 충전기가 있는지. 필요한 파일만 공개 now 브랜치에서 받는다."""
    files = Files()
    while True:
        try:
            return live_reply(question, files, now_kst())
        except Missing as need:
            try:
                with urllib.request.urlopen(BASE + need.args[0], timeout=30) as r:
                    files.put(need.args[0], r.read().decode())
            except OSError:
                files.put(need.args[0], "")


def answer(question, data, today, cl=None, fetcher=None):
    """마크다운 보고서와 쓴 계획을 돌려준다.

    fetcher(plan, data) → (새 Data 또는 None, 메모 목록): 계획한 기간에 빠진 자료를 받아 오는 단계(없으면 건너뜀).
    """
    m = now_reply(question) or talk_reply(question, data, today) or town_reply(question, data.town) or money_reply(question, data.money, today, data.town)
    if m:
        lines = [f"# 질문: {question}", "", f"_{now_kst():%Y-%m-%d %H:%M} KST_", "", "## 답", "",
                 m["답"] if m["됨"] else f"지금 있는 자료로는 답할 수 없습니다. {m['답']}", ""]
        if m["됨"]:
            lines += ["## 숫자(코드가 계산)", "", *m["줄"], "", *(f"- {n}" for n in m["메모"]), ""]
        return "\n".join(lines), {"이해": question, "답할_수_있음": m["됨"], "분석": []}
    usage = llm.Usage()
    planner = ClaudePlanner(cl, usage) if cl else StubPlanner()
    got = []
    try:
        plan = planner.plan(question, data, today)
    except Exception as err:  # noqa: BLE001 — Claude API 오류 · 거절 · 잘린 응답이면 규칙 계획기로 계획한다
        got.append(f"Claude 계획이 실패해 규칙 계획기로 계획함({_short(err)})")
        planner = StubPlanner()
        plan = planner.plan(question, data, today)
    if fetcher and plan.get("답할_수_있음", True):
        try:
            new, fetched = fetcher(plan, data)
            got += fetched
            data = new or data
        except Exception as err:  # noqa: BLE001 — 받기가 실패해도 있는 자료로 답한다
            got.append(f"빠진 날 받기가 실패해 있는 자료로 답함({_short(err)})")
    steps, notes = check(plan, data) if plan.get("답할_수_있음", True) else ([], [])
    notes = got + notes
    said = words.spell(question)
    sections = run(said, steps, data)
    lines = [f"# 질문: {question}", "", f"_{now_kst():%Y-%m-%d %H:%M} KST · 계획: {planner.name}_", "", "## 답", ""]
    if not plan.get("답할_수_있음", True):
        lines.append(f"지금 있는 자료로는 답할 수 없습니다. {plan.get('못_하는_이유', '')}")
    elif not sections:
        lines.append(no_data(plan, data))
    else:
        narrator = ClaudeNarrator(cl, usage) if cl else TemplateNarrator()
        text, warn = narrator.write(said, sections)
        lines.append(lead(plan.get("뺀_말")) + text)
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


def _short(err):
    return f"{type(err).__name__}: " + " ".join(str(err).split())[:160]


def slug(q):
    return re.sub(r"[^0-9A-Za-z가-힣]+", "-", q).strip("-")[:40]


def main(argv=None):
    p = argparse.ArgumentParser(description="질문하면 답한다")
    p.add_argument("question")
    p.add_argument("--collected", type=Path, help="data 브랜치 폴더(없으면 2021~2025년 연간 자료만)")
    p.add_argument("--out", type=Path, default=Path("answers"))
    p.add_argument("--stub", action="store_true", help="Claude API를 부르지 않음")
    a = p.parse_args(argv)
    cl = None if a.stub else llm.client()
    today = now_kst().date()

    def fetcher(plan, data):
        changed, notes = fill(plan, data, a.collected, service_key(), today)
        return (data_mod.load(a.collected) if changed else None), notes

    text, _ = answer(a.question, data_mod.load(a.collected), today, cl, fetcher if a.collected is not None else None)
    a.out.mkdir(parents=True, exist_ok=True)
    path = a.out / f"{now_kst():%Y-%m-%d-%H%M}-{slug(a.question)}.md"
    path.write_text(text, encoding="utf-8")
    print(text)
    print(f"저장: {path}")


if __name__ == "__main__":
    main()
