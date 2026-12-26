"""공개 화면을 써 보며 물은 것과 다르게 답한 질문들. 고친 뒤 다시 어긋나지 않게 둔다."""

import unittest
from datetime import date

import pandas as pd

from analyst.ask import money, web
from tests.test_ask_page import TODAY, full

GU = {"1년 거래": 100, "3달(%)": 0.1, "3년(%)": 1.0, "5년(%)": 1.0, "10년(%)": 1.0, "지수": {}}
DONG = {"거래": 100, "84㎡(만원)": 50000, "3년(%)": 1.0}
NATION = {"인천": {"지역": "인천", "마지막 거래": "2026-12-24", "1년(%)": 0.9, "3달(%)": 0.4, "5년(%)": -22.6, "지수": {},
                 "구": [GU | {"구": "부평구", "㎡당(만원)": 535, "1년(%)": 1.7, "전세 1년(%)": 6.4, "전세가율(%)": 73},
                       GU | {"구": "남동구", "㎡당(만원)": 480, "1년(%)": -0.2, "전세 1년(%)": 4.5, "전세가율(%)": 76}],
                 "동": [DONG | {"구": "연수구", "동": "송도동", "㎡당(만원)": 889, "1년(%)": 3.4, "전세가율(%)": 60},
                       DONG | {"구": "서해구", "동": "청라동", "㎡당(만원)": 776, "1년(%)": 0.9, "전세가율(%)": 58}]}}


class AskedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()
        days = pd.date_range("2026-12-15", "2026-12-25")
        now = pd.DataFrame({"기온": 5.0, "일조": 6.0}, index=days)
        then = pd.DataFrame({"기온": 3.0, "일조": 6.0}, index=[d.replace(year=2025) for d in days])
        w = cls.data.weather
        cls.data.weather = pd.concat([w[~w.index.isin(now.index.union(then.index))], now, then]).sort_index()

    def answer(self, q, today=TODAY):
        return web.reply(q, self.data, today)

    def test_much_or_little_is_compared(self):
        self.assertIn("한 주 전 같은 요일보다 평균", self.answer("작년 설날에 전기 덜 썼어?")["한줄"])
        self.assertIn("2025년 12월 25일보다", self.answer("작년 크리스마스랑 비교하면?")["한줄"])
        self.assertIn("「비교」는 답에 넣지 못했습니다", self.answer("작년 설날이랑 비교하면?")["알림"])

    def test_colder_than_last_year(self):
        self.assertIn("2.0°C 덜 추웠습니다", self.answer("이번 겨울 작년보다 추워?")["한줄"])
        self.assertTrue(self.answer("어제 작년보다 추웠어?")["한줄"].startswith("어제는 작년 같은 날보다"))
        self.assertFalse(self.answer("평소보다 추워?")["됨"])
        self.assertFalse(self.answer("작년 여름이 올해보다 더웠어?", date(2026, 12, 26))["됨"])

    def test_two_sources(self):
        head = self.answer("원전이 석탄보다 많아?")["한줄"]
        self.assertRegex(head, "(석탄이 원자력|원자력이 석탄)보다 많습니다")

    def test_two_places_and_lease_first(self):
        say = lambda q: money.reply(q, {"nation": NATION})["답"]  # noqa: E731
        self.assertTrue(say("부평구랑 남동구 중 어디가 더 올랐어?").startswith("1년 사이 아파트값 변화는 부평구가 +1.7%"))
        self.assertTrue(say("송도랑 청라 어디가 더 비싸?").startswith("아파트 1㎡ 값은 연수구 송도동이 가장 비싸 889만 원"))
        self.assertTrue(say("청라 전세 얼마").startswith("서해구 청라동 아파트 전세금은"))
        self.assertTrue(say("부평구 전세 올랐어?").startswith("부평구 전세는 1년 사이 6.4% 올랐습니다"))
        self.assertIsNone(money.reply("부평구 전기 많이 썼어?", {"nation": NATION}))

    def test_about_this_site(self):
        for q in ("누가 만들었어?", "너 뭐할 줄 알아?", "너 누구야?", "자료 어디서 가져와?"):
            self.assertTrue(self.answer(q)["됨"], q)
        self.assertIn("집값", self.answer("금값")["답"])


if __name__ == "__main__":
    unittest.main()
