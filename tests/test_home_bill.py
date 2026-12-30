"""집 전기요금: 한전이 올린 「사용량별 요금표」와 같은 값이 나오는지, 물은 말의 결론이 먼저 나오는지 본다."""

import unittest
from datetime import date
from unittest import mock

from analyst.ask import bill

TODAY = date(2026, 12, 30)
# 한전 사이버지점 「저압_주택용전력 사용량별 전기요금표.xls」(2023.5.16 기준, 기금 3.7%)의 줄: 사용량, 기타계절 청구금액, 하계 청구금액
KEPCO = [(1, 1170, 1170), (8, 2250, 2250), (202, 32800, 31800), (302, 58790, 48040), (402, 91470, 74020), (452, 109750, 93710)]


class HomeBillTest(unittest.TestCase):
    def test_same_as_the_table_kepco_publishes(self):
        with mock.patch.object(bill, "FUND", 37):  # 그 표를 낸 때의 기금은 1천분의 37이었다
            for k, usual, hot in KEPCO:
                self.assertEqual([bill.cost(k)["청구"], bill.cost(k, True)["청구"]], [usual, hot], k)

    def test_parts_add_up_by_hand(self):
        c = bill.cost(300)  # 200×120 + 100×214.6 = 45,460 / 300×(9+5) = 4,200 / 합 51,260 / 부가세 5,126 / 기금 1,384 → 1,380
        self.assertEqual(c, {"청구": 57760, "기본": 1600, "사용": 45460, "기후 · 연료": 4200, "세금": 6506, "단계": 2})
        self.assertEqual(bill.cost(1200, False, True)["사용"] - bill.cost(1000, False, True)["사용"], 147240)  # 200×736.2
        self.assertEqual(bill.cost(1200)["사용"] - bill.cost(1000)["사용"], 61460)  # 봄가을에는 200×307.3

    def test_going_back_from_the_money(self):
        for k in (1, 150, 200, 201, 399, 400, 401, 700):
            v = bill.cost(k)["청구"]
            self.assertLessEqual(bill.cost(bill.used_for(v, False, False, bill.LOW))["청구"], v)
            self.assertGreaterEqual(bill.used_for(v, False, False, bill.LOW), k)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("이번 달 전기 300kWh 썼는데 요금 얼마야?", "12월에 300kWh를 쓰면 전기요금은 57,760원입니다. "), ("전기 350키로 쓰면 얼마 나와?", "12월에 350kWh를 쓰면 전기요금은 70,640원입니다. "),
                        ("여름에 500kWh 쓰면 전기세 얼마?", "8월에 500kWh를 쓰면 전기요금은 110,280원입니다. "), ("전기요금 10만원 나왔는데 몇 kWh 쓴거야?", "12월 전기요금이 100,000원이면 427kWh쯤 쓴 것입니다. "),
                        ("전기세 5만 3천원이면 얼마나 쓴 거야?", "12월 전기요금이 53,000원이면 281kWh쯤"), ("누진세 몇 kWh부터야?", "12월에는 200kWh를 넘을 때와 400kWh를 넘을 때"), ("7월 누진 구간", "7월에는 300kWh를 넘을 때와 450kWh를"),
                        ("1500W 히터 하루 5시간 켜면 전기요금 얼마 나와?", "1,500W를 하루 5시간씩 30일 켜면 225kWh를 쓰고, 전기요금은 77,450원쯤 늘어납니다. "), ("우리 집 전기요금 계산해줘", "한 달에 몇 kWh를 썼는지"), ("전기요금 얼마야?", "한 달에 몇 kWh를 썼는지")):
            r = bill.reply(q, TODAY)
            self.assertTrue(r["됨"] and r["답"].startswith(said), f"{q}: {r['답']}")
            self.assertIn("한국전력", r["메모"][0])
        self.assertFalse(bill.reply("에어컨 하루 8시간 켜면 전기요금 얼마야?", TODAY)["됨"])
        self.assertIn("2027년 1분기 값으로", bill.reply(bill.ASKS[0], date(2027, 4, 1))["답"])  # 석 달마다 바뀌는 값이 지난 것이면 밝힌다

    def test_other_questions_are_left_alone(self):
        for q in ("전기요금 올랐어?", "전기요금 언제 싸?", "내일 도매가격 얼마야?", "가게 전기요금 얼마 나와?", "오늘 전기 얼마나 쓰고 있어?", "집값 얼마야?", "전기차 충전 요금 얼마야?", "지하철 요금 얼마야", "작년보다 전기 요금 오른 거야?"):
            self.assertIsNone(bill.reply(q, TODAY), q)


if __name__ == "__main__":
    unittest.main()
