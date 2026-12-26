"""입말 질문(questions_talk.json)에서 분석 종류와 기간을 맞게 고르는지, 답이 물은 것에 바로 답하는지 본다."""

import json
import unittest
from datetime import date
from pathlib import Path

from analyst.ask import planner, web, words
from tests.test_ask_page import TODAY, full

QUESTIONS = json.loads((Path(planner.__file__).with_name("questions_talk.json")).read_text(encoding="utf-8"))


def fits(want, a, b):
    if want is None:
        return True
    if isinstance(want, dict):
        return str(a) <= want["담음"] <= str(b) and (b - a).days <= want["길이"]
    first, last = want.split("~")[0], want.split("~")[-1]
    return (str(a), str(b)) == (first, last)


class WordsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()

    def plain(self, q, today=TODAY):
        return words.plain(q, today, self.data.demand.dropna(), self.data.smp["SMP"].dropna())

    def answer(self, q):
        return web.reply(q, self.data, TODAY)["답"]

    def test_talk(self):
        for q in QUESTIONS:
            with self.subTest(q["질문"]):
                steps, _ = planner.check(planner.RulePlanner().plan(q["질문"], self.data, TODAY), self.data)
                self.assertEqual(bool(steps), "종류" in q)
                if steps:
                    st = steps[0]
                    self.assertIn(st["종류"], q["종류"])
                    self.assertTrue(fits(q.get("기간"), st["시작"], st["끝"]), st)
                    self.assertTrue("비교" not in q or fits(q["비교"], st["비교_시작"], st["비교_끝"]), st)

    def test_weekdays_seen_from_other_days(self):
        self.assertIn("2026-12-19", self.plain("지난 주말 수요", date(2026, 12, 27)))
        self.assertIn("2026-12-19 ~ 2026-12-20", self.plain("지난 주말 수요", date(2026, 12, 25)))
        self.assertIn("2026-12-26 ~ 2026-12-27", self.plain("지난 주말 수요", date(2026, 12, 28)))
        self.assertIn("2026-12-14", self.plain("지난주 월요일 수요"))
        self.assertIn("2026-12-01 ~ 2027-01-10", self.plain("올겨울 수요", date(2027, 1, 10)))

    def test_standard_words_stay(self):
        for q in ("2025년 7월 수요 요약", "낮 12시 평균 수요 2025년 6월", "어제 전력수요"):
            self.assertEqual(self.plain(q), q)

    def test_part_of_day_and_unfinished_day(self):
        self.assertIn("새벽(0~5시)만 본 값", self.answer("오늘 새벽이랑 어제 새벽 비교"))
        self.assertIn("두 날 모두 자료가 있는 0~", self.answer("오늘이랑 어제 비교"))
        self.assertNotIn("만 본 값", self.answer("작년에 수요가 가장 낮은 날"))
        self.assertTrue(self.answer("어제 오후 두시 수요").startswith("14시 값은"))

    def test_direct_answers(self):
        self.assertTrue(self.answer("작년에 제일 적게 쓴 때").startswith("2025년에 전기를 가장 적게 쓴 때는"))
        self.assertIn("주말에는 평일(공휴일 제외)보다", self.answer("작년 평일이랑 주말 차이"))
        self.assertIn("원자력은", self.answer("어제 원전 비중").split("입니다.")[0])
        self.assertIn("알아듣지 못했습니다", self.answer("99.99 수요"))


if __name__ == "__main__":
    unittest.main()
