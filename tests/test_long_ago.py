"""여러 해 전의 인구: 답하는 것과 첫 화면에 올리는 값."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards, stage
from analyst.ask import long_ago, topic, town, town_stats
from tests.test_births_town import GU

TODAY = date(2027, 1, 1)
YEARS = [str(y) for y in range(2015, 2026)]


def line(a, b):
    return [[round(a + (b - a) * i / 10) for i in range(11)], [100.0] * 11]


def sheet():
    at = {"전국": [[51500000, 51600000, 51700000, 51800000, 51850000, 51800000, 51600000, 51400000, 51300000, 51200000, 51100000], [100.0] * 11],
          "서울": line(10022181, 9299548), "경기": line(12500000, 13700000), "인천": line(2900000, 3050000), "대구": line(2487829, 2353032), "세종": line(210000, 390000),
          "서울 강남구": line(581760, 555000), "서울 송파구": line(667000, 645000), "인천 부평구": line(555000, 490000), "인천 연수구": line(320000, 405000), "인천 강화군": line(67000, 69000),
          "경기 수원시": line(1184000, 1190000), "경기 화성시": line(596525, 995000), "제주 제주시": line(455000, 484000), "대구 군위군": [[None] * 8 + [22964, 22700, 22452], [100.0] * 11]}
    return {"값": {"인구": {"판": [], "해": YEARS, "값": at}}}


class LongAgoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_match import made
        raw = json.loads(json.dumps(made()))
        raw["시군구"], one = GU, raw["동"][0]
        raw["동"] = [[n, f"{'송도' if gu[1] == '연수구' else '가' + str(n)}동", *one[2:]] for n, gu in enumerate(GU)]
        raw.pop("집값"), raw.pop("방")
        cls.data = SimpleNamespace(live={town_stats.SHEET: sheet()}, town=town.Town(raw))

    def ask(self, q, by=long_ago):
        return by.reply(q, self.data, TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("10년 사이 인구가 가장 많이 늘어난 시는?", "2015년 말부터 2025년 말까지 인구가 가장 많이 늘어난 시는 경기 화성시(398,475명, 66.8%)입니다."),
                        ("인천에서 10년 사이 인구 제일 많이 준 구", "인천에서는 2015년 말부터 2025년 말까지 인구가 가장 많이 줄어든 구는 부평구(65,000명, 11.7%)입니다."),
                        ("5년 동안 인구가 가장 많이 늘어난 시도", "2020년 말부터 2025년 말까지 인구가 가장 많이 늘어난 시도는 경기(600,000명, 4.6%)입니다."),
                        ("서울 인구 천만 언제 깨졌어", "서울 인구는 2016년에 1,000만 명 아래로 내려갔습니다."), ("우리나라 인구 제일 많았던 해는?", "2015년부터 2025년 사이에 전국 인구가 가장 많았던 해는 2019년으로, 51,850,000명이었습니다."),
                        ("우리나라 인구 언제부터 줄었어", "전국 인구는 2020년부터 6년 내리 줄었습니다."), ("2018년 부평구 인구", "2018년 말 인천 부평구 인구는 535,500명이었습니다."),
                        ("부평구랑 연수구 인구 10년 전이랑 비교", "2015년 말부터 2025년 말까지 인천 부평구 인구는 65,000명(11.7%) 줄었고, 인천 연수구 인구는 85,000명(26.6%) 늘었습니다."), ("서울 인구 추이", "서울 인구는 2015년 말보다 722,633명(7.2%) 줄었습니다.")):
            with self.subTest(q):
                self.assertTrue(self.ask(q)["답"].startswith(said), self.ask(q)["답"])

    def test_what_it_must_say(self):
        self.assertIn("2015년 것부터 있어", self.ask("20년 전 서울 인구")["답"])
        self.assertIn("군위군이 2023년 7월에", long_ago.redrawn(["대구"], 2016))
        self.assertEqual(long_ago.redrawn(["대구"], 2024), "")
        self.assertNotIn("군위군", self.ask("서울 인구 10년 전보다 줄었어?")["답"])
        self.assertFalse(self.ask("1990년 서울 인구")["됨"])
        for r in (self.ask("서울 인구 추이"), self.ask("10년 사이 인구가 가장 많이 줄어든 구는?")):
            self.assertTrue(r["그래프"] and r["줄"])

    def test_leaves_the_rest_alone(self):
        for q in ("송도동 인구 5년 전보다", "인구가 가장 많이 늘어난 도시는?", "작년보다 인천 인구 늘었어?", "10년 뒤 인천 인구", "서울 노인 인구 10년 전보다", "부평구 집값 10년 전보다", "인천 1인 가구 추이", "10년 전 서울 날씨", "일본 인구 추이", "인구가 왜 줄어 10년 동안", "2027년 인구"):
            with self.subTest(q):
                self.assertIsNone(self.ask(q))
        empty = SimpleNamespace(live={town_stats.SHEET: {"값": {}}}, town=self.data.town)
        self.assertIsNone(long_ago.reply("서울 인구 추이", empty, TODAY))  # 표를 아직 못 받은 때

    def test_through_the_whole_line(self):
        self.assertTrue(topic.reply("부평구 인구 10년 동안 얼마나 줄었어", self.data, TODAY, None, None)["답"].startswith("인천 부평구 인구는 10년 사이 "))

    def test_map_and_cards(self):
        got = stage.decade(["서울 강남구", "경기 수원시 영통구", "대구 군위군"], sheet()["값"]["인구"])
        self.assertEqual(got, {"부터": 2015, "까지": 2025, "값": [-4.6, .5, None]})
        self.assertIsNone(stage.decade(["서울 강남구"], None))
        card = cards.decade(sheet())
        self.assertEqual((card["늘어난"][0], card["줄어든"][0], card["수"]), (["경기 화성시", 398475, 66.8], ["인천 부평구", -65000, -11.7], 8))
        self.assertIsNone(cards.decade({"값": {}}))


if __name__ == "__main__":
    unittest.main()
