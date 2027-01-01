"""기사와 공시, 보도자료를 숫자로 만드는 것(part6_ahead/clues_raw.py, news_read.py)."""

import json
import unittest
from types import SimpleNamespace

from part6_ahead import clues_raw, news_read


def said(*answers, stop="end_turn"):
    return SimpleNamespace(stop_reason=stop, content=[SimpleNamespace(type="text", text=json.dumps({"답": list(answers)}))])


class Reading(unittest.TestCase):
    def test_numbers_keep_the_place(self):
        """답이 번호대로 제자리에 놓이고, 하나 빠진 것은 빈칸으로 남는다."""
        got = news_read.read(said(*[f"{n}B+1" for n in range(1, 12) if n != 4], "12N-0"), 12)
        self.assertEqual(got[:4], ["B+1"] * 3 + [None])
        self.assertEqual(got[-1], "N-0")

    def test_bad_answers_are_dropped(self):
        """번호가 겹치거나, 많이 빠지거나, 없는 번호가 있거나, 끊긴 답은 버린다. 한 줄씩 밀린 답을 받아들이지 않으려는 것이다."""
        for m, n in ((said("1B+1", "1A+1", "2A+1"), 3), (said("1B+1"), 3), (said("1B+1", "2B+1", "4B+1"), 3), (said("1B+1", stop="max_tokens"), 1), (said("1Z+1"), 1)):
            self.assertIsNone(news_read.read(m, n))


class Press(unittest.TestCase):
    def test_title(self):
        for t, want in (("’24년 6월 1일 ~ 6월 20일 수출입 현황", ("24", "6", "20")), ("2017년 12월 1일 ∼ 12월 10일 수출입 현황", ("17", "12", "10"))):
            self.assertEqual(clues_raw.TITLE.search(t).groups(), want)
        self.assertIsNone(clues_raw.TITLE.search("2026년 11월 수출입 현황 확정치"))


if __name__ == "__main__":
    unittest.main()
