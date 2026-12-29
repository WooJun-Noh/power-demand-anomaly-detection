"""못 하는 것이 섞인 질문(questions_left.json)에서 답에 넣지 못한 말을 밝히는지, 다 답한 질문에는 그 말을 붙이지 않는지 본다."""

import json
import unittest
from pathlib import Path

from analyst.ask import left, planner, web
from tests.test_ask_money import money
from tests.test_ask_page import TODAY, full

QUESTIONS = json.loads(Path(planner.__file__).with_name("questions_left.json").read_text(encoding="utf-8"))
NOTE = "답에 넣지 못했습니다"


class LeftTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()
        cls.data.money = money()

    def answer(self, q):
        return web.reply(q, self.data, TODAY)

    def test_mixed(self):
        """빠진 말을 「」로 적어 밝히거나, 답하지 않은 까닭을 말한다."""
        for q in QUESTIONS:
            if not q["뺀 말"]:
                continue
            with self.subTest(q["질문"]):
                a = self.answer(q["질문"])
                self.assertIn(q["뺀 말"], a["답"])
                if a["됨"]:
                    self.assertRegex(a["답"].split(". ")[0], rf"{NOTE}|자료에 없어 .+ 답합니다")  # 뒤엣것은 가까운 자료로 바꿔 답한다고 밝힌 것

    def test_whole(self):
        for q in QUESTIONS:
            if q["뺀 말"]:
                continue
            with self.subTest(q["질문"]):
                self.assertNotIn(NOTE, self.answer(q["질문"])["답"])

    def test_ordinary_questions_have_no_note(self):
        """이미 맞게 답하던 전력 질문에 쓸데없는 말이 붙지 않는다."""
        for name in ("questions", "questions_holdout", "questions_talk"):
            for q in json.loads(Path(planner.__file__).with_name(f"{name}.json").read_text(encoding="utf-8")):
                if q["질문"] == "작년 7월 폭염 때 사용량":  # 폭염인 날만 고르지는 못하므로 밝히는 것이 맞다
                    continue
                with self.subTest(q["질문"]):
                    self.assertFalse(planner.RulePlanner().plan(q["질문"], self.data, TODAY).get("뺀_말"))

    def test_same_day_twice(self):
        """「12월 25일 크리스마스」를 두 기간으로 읽어 같은 날끼리 견주지 않는다."""
        plan = planner.RulePlanner().plan("2025년 12월 25일 크리스마스 수요는 평소와 달랐어?", self.data, TODAY)
        self.assertEqual([(s["종류"], s["시작"], s["끝"]) for s in plan["분석"]], [("이상", "2025-12-25", "2025-12-25")])

    def test_periods_answered_one_by_one(self):
        plan = planner.RulePlanner().plan("2025년 7월과 8월에 평소와 달랐던 시간", self.data, TODAY)
        self.assertEqual([s["시작"] for s in plan["분석"]], ["2025-07-01", "2025-08-01"])

    def test_lead(self):
        self.assertEqual(left.lead([]), "")
        self.assertEqual(left.lead(["인구"]), "「인구」는 답에 넣지 못했습니다. 나머지만 답합니다. ")
        self.assertEqual(left.lead(["환율"], after=""), "「환율」은 답에 넣지 못했습니다. ")


if __name__ == "__main__":
    unittest.main()
