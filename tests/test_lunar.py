"""음력 달력: 공휴일 달력과 맞는지, 손 없는 날과 보름."""

import unittest
from datetime import date, timedelta

from analyst.ask import days, lunar

TODAY = date(2027, 1, 2)


class LunarTest(unittest.TestCase):
    def test_calendar(self):
        """달이 끊기지 않고 이어지고, 설날과 추석, 부처님 오신 날이 공휴일 달력과 같다."""
        for (*_, a, n), (*_, b, _) in zip(lunar.MONTHS, lunar.MONTHS[1:]):
            self.assertEqual(a + timedelta(days=n), b)
        for y in range(2024, 2036):
            names = dict((n, d) for d, n in days.calendar(y))
            for n, md in (("설날", (1, 1)), ("부처님 오신 날", (4, 8))):
                self.assertEqual(lunar.lunar(names[n])[1:3], md, (y, n))
        self.assertEqual(lunar.solar(2028, 8, 15), date(2028, 10, 3))
        self.assertEqual([lunar.lunar(date(1990, 1, 27)), lunar.lunar(date(1939, 12, 31))], [(1990, 1, 1, False), None])

    def test_first_sentence(self):
        for q, said in (("오늘 음력 며칠이야", "1월 2일(토)은 음력 2026년 11월 25일입니다."), ("음력 3월 5일은 양력으로 언제야?", "음력 3월 5일은 양력으로 2027년 4월 11일(일)입니다."),
                        ("음력 생일이 5월 20일인데 올해 양력으로 언제야", "음력 5월 20일은 양력으로 2027년 6월 24일(목)입니다."), ("1990년 음력 3월 2일 양력으로", "1990년 음력 3월 2일은 양력으로 1990년 3월 28일(수)입니다. 다음에 돌아오는 날은 2027년 4월 8일"),
                        ("다음 보름 언제야", "다음 보름은 2027년 1월 22일(금)입니다."), ("정월대보름 언제야", "정월 대보름은 2027년 2월 21일(일)입니다."), ("음력 설 언제야", "2027년 설날은 2월 7일(일)입니다."),
                        ("이번 달 손없는 날", "2027년 1월 손 없는 날은 6일, 7일, 16일, 17일, 26일, 27일입니다. 이 가운데 주말은 16일(토), 17일(일)입니다."), ("손 없는 날 언제야", "가장 가까운 손 없는 날은 1월 6일(수)입니다. 그 뒤로 한 달 안에는 1월 7일(목), "), ("1월 15일 손 없는 날이야", "1월 15일(금)은 손 없는 날이 아닙니다."),
                        ("이번 주말 손 없는 날이야?", "이번 주말에는 손 없는 날이 없습니다. 그 뒤로 가장 가까운 날은 1월 16일(토)"), ("이번 주 손 없는 날", "이번 주에는 남은 손 없는 날이 없습니다. 그 뒤로 가장 가까운 날은 1월 6일(수)"),
                        ("손 없는 날이 뭐야", "손 없는 날은 음력 날짜가 9나 0으로"), ("윤달 언제야", "다음 윤달은 2028년 윤5월입니다.")):
            got = lunar.reply(q, TODAY)
            self.assertTrue(got and got["됨"] and got["답"].startswith(said), f"{q}: {got}")

    def test_left_to_others(self):
        for q in ("보름 동안 전기 얼마나 썼어", "설날 언제야", "손 없는 날 이사 비용 비싸?", "보름달 보여?", "오늘 며칠이야", "음력이 뭐야"):
            self.assertIsNone(lunar.reply(q, TODAY), q)
        self.assertFalse(lunar.reply("1920년 음력 1월 1일", TODAY)["됨"])
