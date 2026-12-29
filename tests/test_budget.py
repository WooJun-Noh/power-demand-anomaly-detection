"""구 · 시 · 군과 시 · 도의 예산. 값은 저장소에 든 진짜 자료(analyst/history/budget.json)로 본다."""

import json
import tempfile
import unittest
from datetime import date

from analyst import cards, stage
from analyst.ask import budget, live, town
from facts import budget as shrink
from tests.test_ask_page import full
from tests.test_town import fake

TODAY = date(2026, 12, 29)


class BudgetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = budget.load()
        cls.data = full()
        with tempfile.TemporaryDirectory() as tmp:
            cls.data.town = town.Town(json.loads(json.dumps(fake(tmp))))
        cls.data.live = live.Files()

    def ask(self, q):
        return budget.reply(q, self.data, TODAY)

    def check(self, good, *pairs):
        for q, want in pairs:
            with self.subTest(q):
                r = self.ask(q)
                self.assertIsNotNone(r, q)
                self.assertEqual(r["됨"], good, r["답"])
                self.assertIn(want, r["답"])

    def test_file(self):
        """243곳이 빠짐없이 있고, 분야를 더하면 총액이 된다."""
        self.assertEqual(len(self.d["곳"]), 243)
        for k, v in self.d["곳"].items():
            self.assertEqual({len(v[0]), len(v[1]), len(v[3])}, {len(self.d["해"])}, k)
            for y, f in v[4].items():
                self.assertLessEqual(abs(sum(f) - v[0][self.d["해"].index(int(y))]), len(f), k)

    def test_one_place(self):
        self.check(True, ("부평구 예산 얼마야?", "2026년 예산은 1조 2,624억 원입니다"), ("부평구 복지 예산은?", "9,055억 원"), ("부평구 재정자립도", "14.8%"), ("연수구 재정자립도 몇 위야?", "높은 순서로 12번째"),
                   ("부평구 관광 예산", "문화와 관광 예산은"), ("부평구 재정자립도 왜 낮아?", "왜 그런지는 이 자료로 알 수 없어"))

    def test_ranks(self):
        self.check(True, ("예산 많은 도시", "창원시"), ("재정자립도 가장 높은 시", "이천시"), ("서울에서 복지 예산 비중 가장 높은 구", "노원구"))

    def test_not_ours(self):
        """교육청과 나라의 예산은 여기에 없다. 집을 사는 돈을 예산이라 부르는 것은 가로채지 않는다."""
        for q in ("교육청 예산 얼마야?", "국방 예산 얼마야?"):
            r = self.ask(q)
            self.assertTrue(r is None or not r["됨"], q)
        for q in ("부평구 전기 사용량", "3억 예산으로 살 수 있는 아파트", "예산 3억으로 부평구 아파트", "사교육비 얼마나 들어"):
            self.assertIsNone(self.ask(q), q)

        self.check(False, ("공무원인데 우리 구의 복지 예산이 다른 지역에 비해 적절한 수준인지 비교하고 싶어.", "어느 곳의 예산인지"))

    def test_chart_unit(self):
        """1조가 넘으면 조 원으로 그린다."""
        g = self.ask("부평구 예산 얼마야?")["그래프"][0]
        self.assertEqual((g["단위"], g["값"][0]["y"][-1]), ("조 원", 1.26))

    def test_says_which_budget(self):
        self.assertIn("본예산", self.ask("부평구 예산 얼마야?")["답"])

    def test_cards_and_picture(self):
        got = cards.purse(self.d)
        json.dumps(got, allow_nan=False)
        names = ["인천 부평구", "인천 연수구", "제주 제주시", "제주 서귀포시", "전남광주 북구"]
        got = stage.purse(names, self.d)["값"]
        self.assertEqual(got["자립"][2], got["자립"][3])  # 제주시와 서귀포시는 예산을 따로 짜지 않아 제주도의 값
        self.assertNotIn(None, got["자립"])
        json.dumps(got, allow_nan=False)

    def test_shrink_refuses_gaps(self):
        v = {"이름": "인천부평구", "시도": "인천", "총": [1], "자립": [1.0], "자립옛": [1.0], "축제": [None], "분야": {}, "채무": [0, 0], "자주": 1, "인당": 1, "인구": 1}
        with self.assertRaises(ValueError):
            shrink.shrink({"해": [2026], "칸": ["교육"], "곳": {"1": v}})


if __name__ == "__main__":
    unittest.main()
