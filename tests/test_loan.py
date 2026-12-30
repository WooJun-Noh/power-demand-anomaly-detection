"""집을 사거나 돈을 빌렸을 때 다달이 갚는 돈: 손으로 셈한 값과 같고, 말하지 않은 것을 무엇으로 두었는지 밝히는지 본다."""

import json
import tempfile
import unittest
from datetime import date
from types import SimpleNamespace

from analyst.ask import loan, rates, town as towns
from tests.test_rates import sheet
from tests.test_town import fake

TODAY = date(2026, 12, 30)


class LoanTest(unittest.TestCase):
    def ask(self, q, town=None, nation=None):
        return loan.reply(q, SimpleNamespace(live={rates.SHEET: sheet()}, town=town, money={"nation": nation or {}}), TODAY)

    def test_by_hand(self):
        self.assertEqual(round(loan.each_month(3e8, 5, 360)), 1610465)
        self.assertAlmostEqual(loan.can_borrow(loan.each_month(3e8, 5, 360), 5, 360), 3e8, 2)
        self.assertEqual(loan.each_month(1.2e8, 0, 120), 1e6)

    def test_first_sentence_is_the_answer(self):  # 지어낸 표의 주택담보대출은 연 5%
        for q, said in (("5억 집 사면 한 달에 얼마 갚아?", "5억 원짜리 집을 사면서 절반인 2억 5,000만 원을 빌리면 한 달에 134만 원쯤 갚습니다. "), ("2억 있는데 6억 집 사면 한달에 얼마 갚아?", "6억 원짜리 집을 사면서 나머지 4억 원을 빌리면 한 달에 215만 원쯤"),
                        ("7억 아파트 4억 대출 받아서 사면 월 얼마?", "7억 원짜리 집을 사면서 4억 원을 빌리면 한 달에 215만 원쯤"), ("3억 대출 30년 갚으면 한달에 얼마?", "3억 원을 빌려 30년 동안 갚으면 한 달에 161만 원쯤입니다. "),
                        ("집 살 때 3억 빌리면 한 달에 얼마 내?", "3억 원을 빌려 30년 동안"), ("3억 원금균등 20년 갚으면", "3억 원을 20년 동안 원금균등으로 갚으면 첫 달에 250만 원쯤이고"), ("월 150만원 갚으면 얼마까지 빌릴 수 있어?", "한 달에 150만 원씩 30년 동안 갚으면 2억 7,942만 원쯤"),
                        ("연봉 6000이면 집 얼마짜리 살 수 있어?", "연봉 6,000만 원의 40%인 한 달 200만 원씩"), ("신용대출 5천만원 5년 갚으면 월 얼마야", "5,000만 원을 빌려 5년 동안"), ("전세 3억 대출 받으면 한달에 얼마 나가?", "3억 원을 2026년 11월 은행 전세자금대출")):
            r = self.ask(q)
            self.assertTrue(r["됨"] and r["답"].startswith(said), f"{q}: {r['답']}")

    def test_when_the_rate_changes(self):
        """「금리 내려가면 월 얼마 덜 내」에 기준금리로 답하던 것."""
        for q, said in (("금리 내려가면 월 얼마 덜 내", "1억 원을 빌렸다면 금리가 1%p 내릴 때 한 달에 5만 9,000원쯤 덜 냅니다. "), ("3억 대출인데 금리 오르면 한 달에 얼마 더 내?", "3억 원을 빌렸다면 금리가 1%p 오를 때 한 달에 18만 8,000원쯤 더 냅니다. "),
                        ("전세대출 2억인데 금리 0.5% 오르면 이자 얼마나 늘어", "2억 원을 빌렸다면 금리가 0.5%p 오를 때 한 달에 8만 3,000원쯤 더 냅니다. ")):
            r = self.ask(q)
            self.assertTrue(r["됨"] and r["답"].startswith(said), f"{q}: {r['답']}")
        for q in ("금리 내리면 집값 올라?", "금리 언제 내려가", "금리 내리면 예금 이자 얼마나 줄어", "금리 얼마나 올랐어"):
            self.assertIsNone(self.ask(q), q)

    def test_what_was_assumed_is_said(self):
        got = self.ask("5억 집 사면 한 달에 얼마 갚아?")["답"]
        for w in ("집값의 절반으로 두었습니다", "기간은 30년으로 두었습니다", "사라는 권유가 아닙니다", "2026년 11월 은행 주택담보대출 금리 평균(5.00%)으로"):
            self.assertIn(w, got)
        got = self.ask("2억 있는데 6억 집 20년 갚으면 연 4%로 한 달에 얼마? 집 사면")["답"]
        self.assertNotIn("두었습니다", got)
        self.assertIn("연 4%로 20년 동안", got)
        self.assertIn("40%로 두었고", self.ask("월급 300인데 집 얼마짜리 살 수 있어")["답"])

    def test_a_place_gives_the_price(self):
        with tempfile.TemporaryDirectory() as d:
            town = towns.Town(json.loads(json.dumps(fake(d), allow_nan=False)))
        at = town.label(*town.find("부평구")[0][0][0])
        r = self.ask("부평구 아파트 사면 한 달에 얼마 갚아?", town, {"인천": {"구": [{"구": "부평구", "84㎡(만원)": 40000, "거래": 100}], "동": [], "84㎡(만원)": 40000}})
        self.assertTrue(r["답"].startswith(f"{at}의 84㎡ 안팎 아파트(4억 원)를 사면서 절반인 2억 원을 빌리면 한 달에 107만 원쯤"), r["답"])
        self.assertIn("실거래가", r["메모"][0])
        self.assertFalse(self.ask("부평구 아파트 사면 한 달에 얼마 갚아?", town)["됨"])  # 값을 모르는 곳은 모른다고 한다

    def test_other_questions_are_left_alone(self):
        for q in ("3억으로 살 수 있는 아파트", "대출 금리 얼마야?", "인천에서 전세 3억 이하 동네", "대출 한도 얼마야?", "월급 300이면 평균이야?", "도봉구 집값 얼마야", "아파트 한 달에 몇 채 팔려?", "인천 아파트 월세 얼마야", "카페에 5천만원 쓰면", "5만원 넘는 주식"):
            self.assertIsNone(self.ask(q), q)


if __name__ == "__main__":
    unittest.main()
