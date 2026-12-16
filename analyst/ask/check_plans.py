"""설계도 4단계의 완성 기준 — 미리 적어 둔 질문 10개에서 계획기가 맞는 분석 · 기간을 고른 수를 센다.

    python -m analyst.ask.check_plans          # 키가 있으면 Claude, 없으면 대역
    python -m analyst.ask.check_plans --stub

맞음 = 첫 분석의 종류와 기간(비교면 두 기간 모두)이 정답과 같음. 「오늘」은 2026-12-16으로 고정한다.
"""

import argparse
import json
from datetime import date
from pathlib import Path

from . import data as data_mod
from . import llm
from .planner import ClaudePlanner, StubPlanner, check

TODAY = date(2026, 12, 16)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--stub", action="store_true")
    p.add_argument("--holdout", action="store_true", help="규칙을 만들 때 보지 않은 질문 10개(questions_holdout.json)")
    a = p.parse_args(argv)
    qs = json.loads(Path(__file__).with_name("questions_holdout.json" if a.holdout else "questions.json").read_text(encoding="utf-8"))
    data = data_mod.load()
    usage = llm.Usage()
    cl = None if a.stub else llm.client()
    planner = ClaudePlanner(cl, usage) if cl else StubPlanner()
    ok = 0
    for q in qs:
        steps, _ = check(planner.plan(q["질문"], data, TODAY), data)
        got = steps[0] if steps else {}
        want = (q["종류"], q["시작"], q["끝"], q.get("비교_시작"), q.get("비교_끝"))
        have = (got.get("종류"), str(got.get("시작")), str(got.get("끝")),
                str(got["비교_시작"]) if got.get("비교_시작") else None,
                str(got["비교_끝"]) if got.get("비교_끝") else None)
        hit = want == have
        ok += hit
        print(f"{'O' if hit else 'X'} {q['질문']}\n   정답 {want}\n   계획 {have}")
    print(f"\n{planner.name}: {ok}/{len(qs)} · {usage.text()}")


if __name__ == "__main__":
    main()
