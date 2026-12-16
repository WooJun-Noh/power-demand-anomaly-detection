import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst.ask import llm, narrator, planner  # noqa: E402
from analyst.ask.__main__ import answer  # noqa: E402
from analyst.ask.data import Data  # noqa: E402


def fake_data():
    idx = pd.date_range("2025-01-01", "2025-06-30 23:00", freq="h")
    x = pd.Series(60000 + 10000 * np.sin(idx.hour / 24 * 2 * np.pi)
                  + np.random.default_rng(1).normal(0, 300, len(idx)), index=idx)
    days = pd.date_range("2025-01-01", "2025-06-30")
    w = pd.DataFrame({"일조": np.linspace(3, 9, len(days)), "기온": np.linspace(0, 25, len(days))}, index=days)
    return Data(x, w)


class FakeClient:
    """client.beta.messages.create 를 흉내 — 정해 둔 JSON을 차례로 돌려준다."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        text = json.dumps(self.replies.pop(0), ensure_ascii=False)
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


class AskTest(unittest.TestCase):
    def test_check_clips_to_data_and_drops_outside(self):
        plan = {"분석": [
            {"종류": "요약", "시작": "2024-12-01", "끝": "2025-01-31", "비교_시작": "", "비교_끝": ""},
            {"종류": "이상", "시작": "2026-03-01", "끝": "2026-03-31", "비교_시작": "", "비교_끝": ""},
            {"종류": "요약", "시작": "3월", "끝": "", "비교_시작": "", "비교_끝": ""}]}
        steps, notes = planner.check(plan, fake_data())
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["시작"], date(2025, 1, 1))
        self.assertEqual(len(notes), 3)

    def test_stub_reads_months_and_compare(self):
        p = planner.StubPlanner().plan("2025년 3월과 2월을 비교해줘", fake_data(), date(2026, 12, 16))
        st = p["분석"][0]
        self.assertEqual((st["종류"], st["시작"], st["끝"], st["비교_시작"], st["비교_끝"]),
                         ("비교", "2025-03-01", "2025-03-31", "2025-02-01", "2025-02-28"))

    def test_rule_planner_periods(self):
        last, today = date(2026, 12, 16), date(2026, 12, 16)
        cases = {"2025년 2분기": (date(2025, 4, 1), date(2025, 6, 30)),
                 "2025년 11월 둘째 주": (date(2025, 11, 8), date(2025, 11, 14)),
                 "2025년 6~8월": (date(2025, 6, 1), date(2025, 8, 31)),
                 "작년 하반기": (date(2025, 7, 1), date(2025, 12, 31)),
                 "지난달": (date(2026, 11, 1), date(2026, 11, 30)),
                 "2025년 최대 수요": (date(2025, 1, 1), date(2025, 12, 31)),
                 "2025년 겨울(1~2월)": (date(2025, 1, 1), date(2025, 2, 28))}
        for q, want in cases.items():
            self.assertEqual(planner._periods(q, today, last)[0], want, q)

    def test_rule_planner_says_when_it_cannot(self):
        p = planner.RulePlanner().plan("삼성전자 주가 알려줘", fake_data(), date(2026, 12, 16))
        self.assertFalse(p["답할_수_있음"])

    def test_guard_rejects_numbers_not_in_results(self):
        body = "- 평균 71,849MW · 최대 80,950MW(2026-12-16 09시)"
        self.assertEqual(narrator.unknown_numbers("평균은 71,849MW였습니다.", body), [])
        self.assertEqual(narrator.unknown_numbers("평균은 약 72,000MW였습니다.", body), ["72000"])

    def test_answer_with_stub(self):
        text, _ = answer("2025년 3월 수요 요약해줘", fake_data(), date(2026, 12, 16))
        self.assertIn("2025-03-01~2025-03-31 요약", text)
        self.assertIn("Claude API를 부르지 않음", text)

    def test_answer_with_fake_claude_and_guard(self):
        plan = {"이해": "3월 요약", "답할_수_있음": True, "못_하는_이유": "",
                "분석": [{"종류": "요약", "시작": "2025-03-01", "끝": "2025-03-31", "비교_시작": "", "비교_끝": ""}]}
        cl = FakeClient([plan, {"답": "3월 평균은 약 99,999MW였습니다."}])
        text, _ = answer("3월은?", fake_data(), date(2026, 12, 16), cl)
        self.assertEqual(len(cl.calls), 2)
        self.assertEqual(cl.calls[0]["fallbacks"], "default")
        self.assertIn("정해진 문장으로 바꿈", text)  # 지어낸 숫자 99,999는 버려짐
        self.assertIn(f"{llm.MODEL} 2회", text)

    def test_unanswerable(self):
        plan = {"이해": "", "답할_수_있음": False, "못_하는_이유": "주가 자료가 없습니다.", "분석": []}
        text, _ = answer("삼성전자 주가는?", fake_data(), date(2026, 12, 16), FakeClient([plan]))
        self.assertIn("답할 수 없습니다. 주가 자료가 없습니다.", text)


if __name__ == "__main__":
    unittest.main()
