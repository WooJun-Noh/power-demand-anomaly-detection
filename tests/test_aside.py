"""묻기 전에 한 말과 바닷가를 떼고 다시 묻는 것(analyst/ask/aside.py), 「전주가」를 주가로 읽지 않는 것."""

import json
import tempfile
import unittest
from datetime import date
from types import SimpleNamespace

import pandas as pd

from analyst.ask import aside, fuel, topic, town, words
from tests.test_town import fake as towns

NO = {"됨": False, "답": "모릅니다."}


class AsideTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(towns(d)))))

    def answer(self, q, knows):
        """knows에 있는 질문에만 답하는 프로그램에 물었을 때."""
        plain = lambda x: {"됨": True, "답": x, "알림": ""} if x in knows else NO  # noqa: E731
        ask = lambda x: aside.answer(x, self.data, ask, plain, date(2026, 12, 28))  # noqa: E731
        return ask(q)

    def test_who_is_asking_is_dropped(self):
        for who in ("할머니인데", "공장 전기 담당인데", "손주가 있는데", "수험생이라서", "우리 아빠 생신인데", "신혼부부인데"):
            self.assertEqual(self.answer(f"{who} 내일 추워?", {"내일 추워?"})["답"], "내일 추워?", who)

    def test_place_is_kept(self):
        self.assertEqual(self.answer("부평에 사는데 내일 비 와?", {"부평 내일 비 와?"})["답"], "부평 내일 비 와?")
        self.assertEqual(self.answer("우리 할머니가 인천 사시는데 내일 추워?", {"인천 내일 추워?"})["답"], "인천 내일 추워?")

    def test_other_words_are_told(self):
        a = self.answer("비트코인 샀는데 내일 추워?", {"내일 추워?"})
        self.assertTrue(a["답"].startswith("「비트코인 샀는데」는 답에 넣지 못했습니다."), a)
        for q in ("사람 많이 사는데 병원 적은 동네", "3억 있는데 병원 적은 동네", "미국 사는데 병원 적은 동네"):  # 물음의 한쪽을 버리고 답하지 않는다
            self.assertFalse(self.answer(q, {"병원 적은 동네"})["됨"], q)

    def test_seaside(self):
        for q in ("속초 해변 내일 추워?", "속초 바닷가 내일 추워?"):
            a = self.answer(q, {"속초 내일 추워?"})
            self.assertTrue(a["답"].startswith("바닷가만 따로 본 날씨는 없어"), q)
        self.assertEqual(self.answer("여수 밤바다 추울까", {"여수 밤 추울까"})["됨"], True)

    def test_charger_by_the_city(self):
        """충전기 주소에 없는 동네 이름이면 도시 이름을 붙여 다시 찾는다."""
        data = SimpleNamespace(town=self.data.town, live=object())
        again = lambda q: {"됨": True, "답": q} if q == "서해구 청라 빈 충전기 있나" else {"됨": False, "답": "「청라에」는 찾지 못했습니다."}  # noqa: E731
        self.assertTrue(topic.charger_town("청라에 빈 충전기 있나", data, again)["됨"])
        self.assertIsNone(topic.charger_town("송도에 빈 충전기 있나", data, again))  # 인천과 포항, 두 곳
        self.assertIsNone(topic.charger_town("없는곳에 빈 충전기 있나", data, again))
        self.assertIsNone(topic.charger_town("청라에 사람 많아?", data, again))

    def test_city_is_not_stock(self):
        self.assertEqual(words.typo("전주가 군산보다 인구 많아?"), "전주는 군산보다 인구 많아?")
        self.assertEqual(words.typo("손주가 초등학생인데"), "손주는 초등학생인데")
        self.assertEqual(words.typo("이번주가 지난주보다 추워?"), "이번 주는 지난주보다 추워?")
        for q in ("한전주가 어때", "삼성전자 주가 어때", "주가 많이 올랐어?"):
            self.assertEqual(words.typo(q), q)

    def test_soldier_son_and_heating_bill(self):
        self.assertEqual(self.answer("군대 간 아들 송도에 있는데 내일 추워?", {"송도 내일 추워?"})["답"], "송도 내일 추워?")
        r = self.answer("가스비 많이 나오겠네 이번 주 계속 추워?", {"이번 주 계속 추워?"})
        self.assertEqual(r["답"], "가스비나 난방비가 얼마나 나올지는 자료에 없어 날씨로만 답합니다. 이번 주 계속 추워?")
        self.assertIn("난방비가 얼마나 나올지는 자료에 없습니다", self.answer("난방비 많이 나올까", set())["답"])

    def test_always_hot_place_is_a_whole_year(self):
        """한겨울에 「제일 더운 도시」를 물으면 어제가 아니라 지난 한 해로 답한다. 때를 말했으면 그대로 둔다."""
        q = "우리나라에서 제일 더운 도시 어디야"
        self.assertTrue(self.answer(q, {q, f"작년에 {q}"})["답"].startswith("때를 말하지 않아 2025년 한 해로 답합니다. 작년에"))
        self.assertIn("작년에 비 가장 많이 온 곳은", self.answer("비 많이 오는 지역", {"작년에 비 가장 많이 온 곳은 어디야?"})["답"])
        for q in ("어제 전국에서 제일 추운 곳", "제일 추운 곳은 어디야?", "이번 주 제일 추운 지역"):
            self.assertEqual(self.answer(q, {q})["답"], q)

    def test_spoken_endings_and_new_year(self):
        self.assertEqual(words.typo("계양구 집값 요즘 어떰"), "계양구 집값 요즘 어때")
        self.assertEqual(words.typo("제일 추운 데가 어디임?"), "제일 추운 곳이 어디야?")
        self.assertEqual(words.this_new_year("이번 주 금요일 새해인데 전기 덜 쓰나"), "새해 첫날 전기 덜 쓰나")
        self.assertEqual(words.this_new_year("금요일에 부산 추워?"), "금요일에 부산 추워?")

    def test_these_days_needs_the_whole_month(self):
        """쌓인 발전원 자료가 며칠뿐이면 「요즘」도 지난 자료를 이어 붙인다."""
        t = pd.DataFrame({"원자력": 1.0}, index=pd.date_range("2026-11-20", "2026-12-27 23:00", freq="h"))
        self.assertTrue(fuel.whole_month(t))
        self.assertFalse(fuel.whole_month(t[t.index >= pd.Timestamp(date(2026, 12, 19))]))
        self.assertFalse(fuel.whole_month(t[:0]))


if __name__ == "__main__":
    unittest.main()
