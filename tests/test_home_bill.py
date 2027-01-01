"""집 전기요금: 한전이 올린 「사용량별 요금표」와 같은 값이 나오는지, 물은 말의 결론이 먼저 나오는지 본다."""

import importlib.util
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pandas as pd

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
        r = bill.reply("에어컨 하루 8시간 켜면 전기요금 얼마야?", TODAY)  # 에어컨은 제품과 날씨마다 크게 달라 하나로 정하지 않고 세 경우로 답한다
        self.assertTrue(r["답"].startswith("에어컨을 하루 8시간씩 한 달 틀면 8월 전기요금이 적게는 31,690원, 많게는 147,960원쯤 늘어납니다."), r["답"])
        self.assertIn("2027년 1분기 값으로", bill.reply(bill.ASKS[0], date(2027, 4, 1))["답"])  # 석 달마다 바뀌는 값이 지난 것이면 밝힌다

    def test_appliances_without_watts(self):
        """소비전력을 적지 않으면 흔한 값으로 보고, 그렇게 보았다고 먼저 말한다."""
        say = lambda q: bill.reply(q, TODAY)["답"]  # noqa: E731
        self.assertTrue(say("전기장판 하루종일 틀면 얼마 나와").startswith("전기장판의 소비전력을 200W로 보고 답합니다. 200W를 하루 24시간씩 30일 켜면 144kWh를 쓰고, "))
        self.assertTrue(say("전기히터 전기세 많이 나와?").startswith("전기히터의 소비전력을 1,500W로, 하루 5시간 켠다고 보고 답합니다. 1,500W를 하루 5시간씩 30일 켜면 225kWh를 쓰고, 전기요금은 77,450원쯤"))
        self.assertIn("하루 20분씩 30일 켜면 15kWh를", say("드라이기 하루 20분 쓰면 전기세 얼마 나와"))
        self.assertIn("하루 1시간 30분씩 30일", say("온풍기 하루 1시간 30분 켜면 전기요금 얼마"))
        self.assertNotIn("소비전력을 200W로 보고", say("전기장판 100W 하루 8시간 켜면 전기요금 얼마"))
        self.assertTrue(say("전기장판이랑 히터 중에 뭐가 전기 더 먹어").split("답합니다. ")[1].startswith("같은 시간 켜면 전기히터가 전기를 더 많이 씁니다. 전기장판의 7.5배"))
        for q in ("전기장판 값 얼마야", "선풍기 가격 올랐어?", "TV 얼마야"):
            self.assertIsNone(bill.reply(q, TODAY), q)

    def test_saving_and_the_time_of_day(self):
        say = lambda q: bill.reply(q, TODAY)["답"]  # noqa: E731
        self.assertTrue(say("전기 아끼는 법 알려줘").startswith("전기요금은 누진 단계를 넘을 때 크게 뜁니다. 12월에 450kWh를 쓰면"))
        self.assertTrue(say("전기세 아끼려면 몇 시에 세탁기 돌려").startswith("보통의 주택용 요금제는 언제 써도 1kWh의 값이 같아"))
        for q in ("전기요금 언제 싸?", "주말에 전기요금 더 싸?", "전기요금 비싼 시간"):
            self.assertTrue(say(q).startswith("보통의 주택용"), q)
        self.assertTrue(say("가게 하는데 전기 언제 싸?").startswith("작은 가게가 많이 쓰는 일반용(갑)Ⅰ 요금제는 언제 써도"))

    def test_holidays_and_hungry_appliances(self):
        say = lambda q: (bill.reply(q, TODAY) or {}).get("답", "")  # noqa: E731
        for q in ("새해 첫날 전기요금 할인돼?", "추석에 전기세 감면돼?"):
            self.assertTrue(say(q).startswith("집 전기요금은 공휴일이나 주말이라고 할인되지 않습니다."), q)
        for q in ("전기 많이 먹는 가전 뭐야", "가전제품 중에 전기 제일 많이 먹는 거"):
            self.assertIn("온풍기, 전기히터처럼 열을 내는 것이 전기를 많이 씁니다.", say(q), q)
        self.assertNotIn("집 전기요금은", say("공장 전기요금 주말에 싸?"))

    def test_factory_on_days_off(self):
        """「공장 전기요금 주말에 싸?」를 「공장」 때문에 답하지 못한다고 하고, 「산업용 전기 밤에 싸?」에 도매가격으로 답하던 것."""
        for q in ("공장 전기요금 주말에 싸?", "공장은 일요일 전기 요금 할인돼?", "공장 토요일 전기요금"):
            self.assertTrue(bill.bands(q, TODAY)["답"].startswith("공장의 전기요금은 일요일과 공휴일에 하루 내내 가장 싼 값"), q)
        self.assertIn("밤 10시~아침 8시에 전기요금이 가장 쌉니다", bill.bands("산업용 전기 밤에 싸?", TODAY)["답"])
        self.assertTrue(bill.bands("가게 전기요금 주말에 싸?", TODAY)["답"].startswith("작은 가게가 많이 쓰는 일반용(갑)Ⅰ 요금제는 언제 써도"))
        self.assertIsNone(bill.bands("주말에 전기요금 할인돼?", TODAY))

    def test_when_factories_pay_most(self):
        """시간대와 단가는 「내 전기요금 진단」(part3_tool/bill.py)과 같아야 한다."""
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))
        try:
            spec = importlib.util.spec_from_file_location("tool_bill", Path(__file__).resolve().parents[1] / "part3_tool" / "bill.py")
            tool = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(tool)
        finally:
            sys.path.pop(0)
        self.assertEqual(bill.BANDS, tool.RATES["선택Ⅱ"][1])
        for mon, name in ((1, "겨울"), (4, "봄·가을"), (7, "여름"), (11, "겨울"), (9, "봄·가을")):
            day = pd.date_range(f"2026-{mon:02d}-{11 if mon == 11 else 14}", periods=24, freq="h")
            want = [round(float(v), 1) for v in tool.unit_price(tool.classify(day), "선택Ⅱ")]
            r = bill.reply(f"공장 전기 {mon}월에 몇 시가 제일 비싸", TODAY)
            self.assertEqual(r["그래프"][0]["값"][0]["y"], want, mon)
        self.assertTrue(r["답"].startswith("9월 평일에는 오후 3~9시에 전기요금이 가장 비쌉니다."))
        self.assertTrue(bill.reply("산업용 전기 언제 쓰는 게 싸", TODAY)["답"].startswith("12월에는 밤 10시~아침 8시에 전기요금이 가장 쌉니다."))
        for q in ("공장 돌리는데 도매가격 제일 싼 시간대 언제야", "가게 전기요금 얼마 나와?", "상가 월세 언제 싸"):
            self.assertIsNone(bill.reply(q, TODAY), q)

    def test_other_questions_are_left_alone(self):
        for q in ("전기요금 올랐어?", "전기요금 언제 쌌어?", "내일 도매가격 얼마야?", "가게 전기요금 얼마 나와?", "오늘 전기 얼마나 쓰고 있어?", "집값 얼마야?", "전기차 충전 요금 얼마야?", "지하철 요금 얼마야", "작년보다 전기 요금 오른 거야?"):
            self.assertIsNone(bill.reply(q, TODAY), q)


if __name__ == "__main__":
    unittest.main()
