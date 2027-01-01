"""아이가 태어나면 나라에서 주는 돈과 육아휴직 급여(analyst/ask/child_aid.py). 자료를 받지 않고 답하는지, 다른 질문을 가로채지 않는지."""

import unittest
from datetime import date
from pathlib import Path

from analyst.ask import child_aid, home

DAY = date(2027, 1, 1)
ROOT = Path(__file__).resolve().parent.parent


def say(q, day=DAY):
    return child_aid.reply(q, day)["답"]


class ChildAidTest(unittest.TestCase):
    def test_money_for_a_new_baby(self):
        """「아기 낳으면 얼마 줘」에 태어난 아기 수로 답하던 것."""
        for q in ("아기 낳으면 얼마 줘", "아기 낳으면 얼마 받아?", "출산지원금 얼마야", "애 낳으면 나라에서 얼마 나와", "새해에 태어난 아기는 지원금 얼마 받아"):
            self.assertTrue(say(q).startswith("2027년에 아이가 태어나면 아이맞이지원금을 첫째 1,000만 원, 둘째 1,200만 원, 셋째부터 1,500만 원"), q)
        self.assertIn("셋째부터는 아이맞이지원금 1,500만 원", say("셋째 낳으면 혜택 뭐 있어"))
        for q in ("둘째 낳으면 얼마 받아", "둘째 계획 중인데 나라에서 뭐 해줘"):
            self.assertIn("둘째는 아이맞이지원금 1,200만 원", say(q), q)

    def test_first_sentence_is_what_was_asked(self):
        self.assertTrue(say("아이맞이지원금 언제부터 줘").startswith("아이맞이지원금은 2027년 7월에 시작합니다."))
        self.assertTrue(say("아동기본수당 얼마야").startswith("아동기본수당은 13세가 되기 전까지 한 달에 20만 원"))
        self.assertTrue(say("부모급여 얼마야").startswith("부모급여는"))
        self.assertTrue(say("첫만남이용권 얼마야").startswith("첫만남이용권은 첫째 200만 원"))
        self.assertTrue(say("육아휴직 급여 얼마야").startswith("육아휴직 급여는"))
        self.assertTrue(say("육아휴직 몇 년까지 돼").startswith("육아휴직은 한 사람이 1년까지"))

    def test_town_money_is_not_known(self):
        self.assertTrue(say("인천시 출산지원금 얼마야").startswith("시, 군, 구가 따로 주는 출산지원금은 자료에 없어"))

    def test_later_years_say_when_it_was_checked(self):
        self.assertTrue(say("아기 낳으면 얼마 받아?", date(2028, 1, 1)).startswith("2027년 1월에 확인한 금액입니다."))

    def test_other_questions_pass(self):
        for q in ("작년에 아기 몇 명 태어났어", "작년에 아기 얼마나 태어났어", "출산율이 어떻게 변했어?", "아이 키우기 좋은 동네", "육아휴직 많이 써?", "어린이집 많은 동네", "출산하면 병원비 얼마야", "아기 데리고 갈 만한 곳"):
            self.assertIsNone(child_aid.reply(q, DAY), q)

    def test_home_town_is_not_added(self):
        for q in ("아기 낳으면 얼마 받아?", "부모급여 얼마야?", "육아휴직 급여 얼마야?"):
            self.assertRegex(q, home.NONE)


class MarketDayTest(unittest.TestCase):
    def test_homes_only_run_does_not_stop_the_stocks(self):
        """새벽에 집값만 손으로 받은 날, 오후의 저절로 도는 실행이 「오늘은 했다」며 주가까지 건너뛰던 것."""
        text = (ROOT / ".github/workflows/money-run.yml").read_text(encoding="utf-8")
        self.assertIn("did money_day.json && did market_day.json", text)
        self.assertIn('echo "MODE=market" >> "$GITHUB_ENV"', text)
        self.assertLess(text.index("out/market_day.json"), text.index("part5_money/market.py"))  # 받다가 멈춰도 하루에 한 번만


if __name__ == "__main__":
    unittest.main()
