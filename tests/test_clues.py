"""기사와 공시, 보도자료를 숫자로 만드는 것(part6_ahead/customs.py, news_read.py)."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

from part6_ahead import customs, lines, news_read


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
            self.assertEqual(customs.TITLE.search(t).groups(), want)
        self.assertIsNone(customs.TITLE.search("2026년 11월 수출입 현황 확정치"))

    def test_numbers(self):
        """보도자료의 글에서 수출과 수입을 뽑고, 천 단위 쉼표와 띄어쓰기에 흔들리지 않는다."""
        self.assertEqual(customs.read("ㅇ (12.1.～12.20.) 수출 304억 달러, 수입 301억 달러로 전년 동기 대비 수출 △2.0%(6.2억 달러↓) 감소"), (304., 301.))
        self.assertEqual(customs.read("수출은 1,012억 달러, 수입은 501.5억 달러"), (1012., 501.5))
        self.assertEqual(customs.read("확정치를 알립니다"), (None, None))

    def test_month(self):
        """산업통상부의 한 달 값. 쌓아 온 값(1~11월 누적 수출 1조 518억 달러, 수입 7,082억 달러)을 그 달의 값으로 읽지 않는다."""
        old = "- 1~11월 누적 수출 1조 518억 달러, 수입 7,082억 달러, 수지 +3,436억 달러 * 11월 수출 1,216억 달러(+100.2%), 수입 730억 달러(+42.4%), 수지 486억 달러 흑자 "
        self.assertEqual(customs.month(old), (1216., 730.))
        self.assertEqual(customs.month(old + "【총괄】‘26.11월 수출은 전년 동월 대비 100.2% 증가한 1,216.4억 달러, 수입은 42.4% 증가한 730.3억 달러"), (1216.4, 730.3))
        self.assertEqual(customs.month_of("2026년 12월 및 연간 수출입 동향 2026 년"), "2026-12")
        self.assertIsNone(customs.month_of("2026년 11 월 정보통신산업(ICT) 수출입 동향"))

    def test_announced(self):
        """통계에 없는 바로 다음 달만 잇고, 이미 있는 달은 건드리지 않는다."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "learn" / "앞날"
            f.mkdir(parents=True)
            (f / "trade.csv").write_text("달,수출,수입,번호\n2026-11,1,1,1\n2026-12,1413,797.2,2\n2027-02,5,5,3\n", encoding="utf-8")
            got = customs.announced(d, "수출", pd.Series([1154., 1217.], pd.period_range("2026-10", periods=2, freq="M")))
        self.assertEqual((got.tolist(), str(got.index[-1])), ([1154., 1217., 1413.], "2026-12"))

    def test_days(self):
        """2026년 12월 20일까지 관세청이 적은 일하는 날은 15.5일이다."""
        self.assertEqual(customs.days(pd.period_range("2026-12", "2026-12", freq="M"), 20).iloc[0], 15.5)

    def test_this_month_is_not_seen(self):
        """그 달 전체의 값은 그 달을 어림하는 데 쓰지 않는다. 20일까지의 값이 없는 달은 어림하지 않는다."""
        t = pd.period_range("2017-01", "2026-12", freq="M")
        part = pd.Series(300 + 20 * np.sin(np.arange(len(t))), t)
        s = (part * customs.days(t) / customs.days(t, 20) * 1.1).iloc[:-1]
        got = lines.flash(s, part)
        self.assertEqual(got["달"], "2026-12")
        self.assertLess(got["앞"][1], got["앞"][0])
        self.assertLess(got["빗나감"], 5)
        other = s.copy()
        other.iloc[-1] *= 2
        a, b = (customs.whole(np.log(v), np.log(part)) for v in (s, other))
        self.assertEqual(a[t[-2]], b[t[-2]])
        self.assertIsNone(lines.flash(s, part.iloc[:-1]))

    def test_seed(self):
        d = customs.load("없는 곳")
        self.assertGreater(len(d), 110)
        self.assertTrue(d["수출"].dropna().between(150, 1000).all())


if __name__ == "__main__":
    unittest.main()
