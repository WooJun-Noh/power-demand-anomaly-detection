"""세금과 보험료를 뺀 월급, 실업급여, 퇴직금(analyst/ask/pay.py). 표에 적힌 값과 같은지, 다른 질문을 가로채지 않는지."""

import unittest
from datetime import date

from analyst import cards
from analyst.ask import home, pay, trip

DAY = date(2027, 1, 2)


def say(q, day=DAY):
    return pay.reply(q, day)["답"]


class TaxTest(unittest.TestCase):
    def test_income_tax_is_the_table(self):
        """근로소득 간이세액표에 적힌 값. (월급, 본인까지의 부양가족, 소득세)"""
        for month, family, tax in ((2_300_000, 1, 29_160), (2_800_000, 1, 56_800), (3_000_000, 1, 74_350), (3_550_000, 1, 132_110), (3_000_000, 2, 56_850), (3_000_000, 3, 31_940), (3_000_000, 4, 26_690),
                                   (5_000_000, 1, 335_470), (5_000_000, 2, 306_710), (5_000_000, 3, 237_850), (5_000_000, 4, 219_100), (10_000_000, 1, 1_507_400), (10_000_000, 2, 1_431_570), (10_000_000, 3, 1_200_840), (10_000_000, 4, 1_170_840)):
            self.assertEqual(pay.income_tax(month, family), tax, (month, family))

    def test_take_home(self):
        """다른 계산기(2026-02-27 간이세액표, 2027년 보험료율)가 낸 한 달 실수령액과 10원 안에서 같다."""
        for year, won in ((3000, 2_235_760), (4000, 2_923_983), (5000, 3_556_606), (6000, 4_177_300), (7000, 4_800_043), (8000, 5_342_676), (9000, 5_917_790), (10000, 6_504_083), (11000, 7_080_356), (12000, 7_584_400)):
            self.assertAlmostEqual(pay.cut(year * 1e4 / 12)["실수령"], won, delta=10, msg=year)

    def test_more_pay_is_more_money(self):
        got = [pay.cut(m * 1e5)["실수령"] for m in range(5, 400)]
        self.assertEqual(got, sorted(got))

    def test_going_back(self):
        for net in (2e6, 3e6, 5e6, 9e6):
            self.assertAlmostEqual(pay.cut(pay.gross(net))["실수령"], net, delta=3000)


class SayTest(unittest.TestCase):
    def test_numbers_are_read(self):
        for q, want in (("연봉 4200", 4.2e7), ("연봉 4천2백", 4.2e7), ("연봉 3,600만원", 3.6e7), ("월급 2500000원", 2.5e6), ("연봉 1억 2천", 1.2e8), ("연봉 삼천오백", 3.5e7), ("월급 이백오십만원", 2.5e6), ("연봉 삼천만원", 3e7), ("월급 3백", 3e6)):
            self.assertEqual(pay.amounts(q), [want], q)
        self.assertEqual(pay.amounts("연봉 5천 3년차"), [5e7])
        self.assertEqual(pay.amounts("연봉 4000이랑 5000"), [4e7, 5e7])

    def test_first_sentence(self):
        for q, want in (("연봉 4000이면 실수령 얼마야?", "연봉 4,000만 원이면 한 달에 292만 4,000원쯤 받습니다."), ("첫 월급 250만원인데 세금 떼고 얼마", "월급 250만 원이면 한 달에 223만 6,000원쯤"), ("월급 300이면 얼마 떼?", "월급 300만 원이면 한 달에 265만 5,000원쯤"),
                        ("연봉 1억이면 한 달에 얼마 들어와", "연봉 1억 원이면 한 달에 650만 4,000원쯤"), ("세후 300 받으려면 연봉 얼마야?", "한 달에 300만 원을 손에 쥐려면 연봉이 4,110만 원쯤"), ("실수령 250이면 연봉 얼마야", "한 달에 250만 원을 손에 쥐려면"),
                        ("연봉 4000이랑 5000 실수령 차이", "한 달에 받는 돈은 연봉 4,000만 원이면 292만 4,000원, 연봉 5,000만 원이면"), ("최저임금 세후 월급", "최저임금인 시급 10,700원으로 일주일에 40시간 일한 월급"), ("4대보험 얼마나 떼", "월급이 300만 원이면 보험료와 세금으로"),
                        ("실업급여 얼마 받아?", "실업급여는 하루에 68,480원에서 70,568원 사이입니다."), ("실업급여 몇 달 받아 3년 일했어", "고용보험에 3년 들었으면 실업급여를 180일(50세부터는 210일) 동안"), ("55살인데 7년 다니고 잘렸어 실업급여", "고용보험에 7년 들었으면 실업급여를 240일 동안"),
                        ("자진퇴사해도 실업급여 나와?", "실업급여는 그만두기 전 18개월 동안"), ("작년에 그만뒀는데 실업급여 얼마야", "실업급여는 하루에 66,048원에서 68,100원"), ("월급 300으로 3년 일하면 퇴직금 얼마야", "월급 300만 원으로 3년 일하면 퇴직금은 888만 원쯤"), ("퇴직금 8개월 일했는데 받아?", "8개월 일했으면 퇴직금이 없습니다.")):
            self.assertTrue(say(q).startswith(want), (q, say(q)[:80]))

    def test_one_insurance(self):
        self.assertTrue(say("국민연금 얼마 내").startswith("2027년에 국민연금은 월급의 5%를 냅니다."))
        self.assertTrue(say("국민연금 올해 올랐어?").startswith("네, 2027년에 월급의 4.75%에서 5%로"))
        self.assertTrue(say("월급 400 건강보험료").startswith("월급이 400만 원이면 건강보험으로 한 달에 136,610원"))
        self.assertTrue(say("신입 연봉 3200인데 월급 얼마 찍혀").startswith("연봉 3,200만 원이면 한 달에"))
        for q in ("국민연금 몇 살부터 받아", "국민연금이 삼성전자 얼마나 갖고 있어", "건강보험 가입자 몇 명", "실손보험료 얼마야"):
            self.assertIsNone(pay.reply(q, DAY), q)

    def test_age_said_in_passing(self):
        self.assertIn("240일 동안", pay.reply("7년 다니고 잘렸어 실업급여", DAY, "55살인데 7년 다니고 잘렸어 실업급여")["답"])

    def test_family_pays_less(self):
        self.assertIn("본인까지 부양가족이 4명", say("아이 둘 외벌이 연봉 6천 실수령"))
        self.assertIn("본인까지 부양가족이 4명", say("연봉 5천만원 4인 가족 실수령액"))
        self.assertGreater(pay.cut(5e6, 4)["실수령"], pay.cut(5e6)["실수령"])

    def test_same_everywhere(self):
        self.assertIn("사는 곳과 상관없이", say("인천 사는데 실업급여 얼마 나와"))
        for q in ("실업급여 얼마 받아?", "연봉 4000 실수령 얼마야?", "퇴직금 얼마야"):
            self.assertRegex(q, home.NONE)

    def test_later_years_say_so(self):
        self.assertTrue(say("연봉 4000 실수령", date(2028, 1, 3)).startswith("2027년의 보험료율과 세금표로 계산했습니다."))
        self.assertIn("6월까지의 한도", say("연봉 1억 실수령", date(2027, 7, 1)))
        self.assertNotIn("6월까지의 한도", say("연봉 4000 실수령", date(2027, 7, 1)))

    def test_other_questions_pass(self):
        for q in ("월급 평균 얼마야?", "월급 300이면 평균보다 많아?", "연봉 7천인데 대출 얼마까지 나와", "실업급여 받는 사람 몇 명", "최저임금 얼마야", "주 20시간 알바하면 한 달에 얼마", "월급 300인데 송도 살면 월급의 몇 퍼센트 나가?", "3억 빌리면 한 달 이자 얼마야?",
                  "혼자 살면 한 달 생활비 얼마야?", "공무원 월급 얼마야", "전기요금 한 달에 얼마", "작년 연봉 평균 얼마였어", "집 팔면 세금 얼마", "실업률 얼마야"):
            self.assertIsNone(pay.reply(q, DAY), q)

    def test_card_has_the_same_numbers(self):
        rows = {r[0]: r for r in cards.takehome()["표"]}
        self.assertEqual(rows[4000][:3], [4000, 333.3, 292.4])


class SeaTest(unittest.TestCase):
    def test_homes_by_the_sea(self):
        gu = lambda n, v: {"구": n, "84㎡(만원)": v, "1년 거래": 500, "1년(%)": 1.0}  # noqa: E731
        nation = {"강원": {"지역": "강원", "구": [gu("춘천시", 20000), gu("강릉시", 29000), gu("동해시", 27000), gu("속초시", 36000)]}, "경북": {"지역": "경북", "구": [gu("포항 남구", 21000), gu("안동시", 15000)]}}
        text = trip.homes("바닷가 집값 싼 도시 어디야?", nation)["답"]
        self.assertIn("가장 싼 곳은 경북 포항 남구(2억 1,000만 원)", text)
        self.assertNotIn("안동", text)
        self.assertIn("가장 싼 곳은 동해시", trip.homes("강원도 바닷가 집값 제일 싼 곳", nation)["답"])
        self.assertIsNone(trip.homes("송도 집값이 바다 전망 때문에 비싼가요", nation))
        self.assertIn("동해안(강원·경북)의 바다에 닿은", trip.homes("동해안 아파트 제일 싼 도시", nation)["답"])
        for q in ("속초 바닷가 아파트 얼마", "바닷가 날씨 어때", "집값 싼 도시 어디야", "바닷가 카페 많은 곳"):
            self.assertIsNone(trip.homes(q, nation), q)

    def test_names_of_the_shore(self):
        self.assertTrue(trip.shores("바닷가 도시 어디 있어")["답"].startswith("바다에 닿은 시·군·구는 전국에"))
        self.assertFalse(trip.shores("충북 바닷가 지역 어디야")["됨"])
        self.assertIsNone(trip.shores("인구 많은 바닷가 도시"))


if __name__ == "__main__":
    unittest.main()
