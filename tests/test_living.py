"""「여기 살기 좋아?」처럼 동네를 통째로 묻는 말. 값은 지어냈다."""

import json
import unittest
from types import SimpleNamespace

from analyst.ask import living, money, rooms, town, web, words
from places import open as opened
from tests.test_ask_page import TODAY, full

COL = ["인구", "남자", *opened.OLD, "앞인구", "가게", *opened.BIG, *opened.MID, "일자리"]


def row(at, name, people=10000, **more):
    v = dict.fromkeys(COL, 0) | {"인구": people, "남자": people // 2, "앞인구": people - 100, "10세미만": people // 10, "20대": people // 4, "40대": people // 2, "70대": people - people // 10 - people // 4 - people // 2,
                                 "가게": 500, "음식": 100, "비알코올": 20, "종합 소매": 20, "의원": 10, "일반 교육": 10, "일자리": 1000} | more
    return [at, name, *v.values()]


def made():
    """인천 두 구와 서울 한 구, 강원 한 도시. 가동은 아이와 학원이 많고 비싸다. 라동은 아파트 거래가 몇 건뿐이다."""
    young = {"10세미만": 3000, "20대": 2000, "40대": 4000, "70대": 1000, "일반 교육": 60, "종합 소매": 5}
    dongs = [row(0, "가람1동", **young), row(0, "가람2동", **young), row(1, "나래동"), row(1, "라온동"), row(2, "마루동"), row(3, "바다동"), row(4, "중앙동"), row(2, "중앙동")]
    return {"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"},
            "시군구": [["인천광역시", "연수구"], ["인천광역시", "계양구"], ["서울특별시", "강서구"], ["강원특별자치도", "강릉시"], ["부산광역시", "강서구"]], "칸": COL, "못견줌": [], "동": dongs}


def deal(gu, dong=None, buy=30000, lease=20000, n=500):
    return {"구": gu, "거래": n, "84㎡(만원)": buy, "전세 84㎡(만원)": lease} | ({"동": dong} if dong else {})


NATION = {"인천": {"지역": "인천", "84㎡(만원)": 40000, "전세 84㎡(만원)": 25000, "시": [], "구": [deal("연수구", buy=60000, lease=30000), deal("계양구")],
                 "동": [deal("연수구", "가람동", 80000, 40000), deal("계양구", "나래동"), deal("계양구", "라온동", 20000, 30000, 5)]}}
RENT = {"시도": {"인천": {"모두": {"모두 작은": [900, 45, 500, 100, 9000]}, "구": {"연수구": {"모두 작은": [400, 70, 500, 50, 12000]}, "계양구": {"모두 작은": [500, 40, 300, 50, 8000]}}, "동": {"연수구": {"가람동": {"모두 작은": [100, 75, 500, 50, 12000]}}, "계양구": {}}}}}
FACTS = {"동": {"곳": {"인천광역시|연수구|가람1동": [126.60, 37.40], "인천광역시|연수구|가람2동": [126.60, 37.45], "인천광역시|계양구|나래동": [126.70, 37.50]}}}
OPEN = {"응급실": {"날": "2026-12-29", "곳": [["하나병원", "지역응급의료기관", "인천 연수구", "연수구", 126.60, 37.41], ["작은의원", "응급실운영신고기관", "인천 연수구", "연수구", 126.60, 37.40]]}}


class LivingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {rooms.SHEET: RENT, "ask/facts.json": FACTS, "ask/open.json": OPEN}
        cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(made()))), money={"nation": NATION}, live=SimpleNamespace(get=files.get))

    def ask(self, q):
        return living.reply(q, self.data)

    def test_says_how_the_place_differs(self):
        r = self.ask("가람동 살기 좋아?")
        self.assertTrue(r["됨"])
        for want in ("인천 평균과 무엇이 다른지로 답합니다.", "인천 연수구 가람1·2동은 인천 평균보다 아이와 청소년이 많이 살고 주민 수에 비해 학원이 많은 곳입니다.", "편의점과 슈퍼는 인천 평균보다 적습니다.",
                     "매매 8억 원, 전세 4억 원이 중간값입니다.", "인천 전체(4억 원)의 2.0배입니다.", "월세는 75만 원(보증금 500만 원)쯤입니다.", "20,000명이 살고, 가게가 1,000곳 있습니다. 인구는 1년 전보다 200명(1.0%) 늘었습니다.", "가장 가까운 응급실은 하나병원이고, 곧은 거리로 1.1km에서 4.4km"):
            self.assertIn(want, r["답"])
        self.assertIn("행정안전부", r["메모"][0])

    def test_few_deals_give_no_price(self):
        """거래가 몇 건뿐이라 전세가 매매보다 비싸게 나온 동의 값은 넣지 않는다."""
        r = self.ask("라온동 살기 어때?")
        self.assertIn("거래가 적어 값을 넣지 않았습니다", r["답"])
        self.assertNotIn("2억 원", r["답"])
        self.assertIn("강원의 아파트값은 아직 다 모으지 못해", self.ask("강릉 살기 어때?")["답"])

    def test_two_places_side_by_side(self):
        r = self.ask("연수구랑 계양구 중에 어디가 살기 나아?")
        for want in ("아파트값은 계양구가 더 쌉니다(84㎡ 안팎 중간값 계양구 3억 원, 연수구 6억 원).", "월세는 계양구가 더 쌉니다(계양구 40만 원, 연수구 70만 원).", "학원이 더 많은 곳은 연수구", "아이와 청소년이 더 많은 곳은 연수구"):
            self.assertIn(want, r["답"])
        self.assertEqual(self.ask("연수구 계양구 살기 어디가 좋아")["답"], r["답"])

    def test_who_will_live_there_comes_first(self):
        self.assertIn("60세 이상은 전체의", self.ask("부모님 모시고 살기 좋아? 연수구")["답"])
        self.assertIn("아이와 청소년은 전체의", self.ask("계양구 아이 키우기 좋아?")["답"])
        self.assertNotIn("넣지 못했습니다", self.ask("발령 나서 연수구로 이사 가는데 살기 어때요")["답"])

    def test_what_is_not_about_one_place(self):
        for q in ("인천에서 살기 좋은 동네", "5억이면 살 만한 아파트 인천", "연수구 집값 어때?", "내일 연수구 추워?", "연수구 날씨 살기 좋아?"):
            self.assertIsNone(self.ask(q), q)
        self.assertIn("어느 동네인지 알 수 없습니다", self.ask("여기 살기 좋아?")["답"])
        self.assertIn("이름이 같은 곳이 여럿입니다", self.ask("중앙동 살기 좋아?")["답"])
        self.assertTrue(self.ask("연수구 살기 좋은 곳이야?")["됨"])

    def test_every_column_is_there(self):
        """표의 칸 수가 줄마다 같다."""
        for q in ("가람동 살기 좋아?", "연수구랑 계양구 중에 어디가 살기 나아?", "강릉 살기 어때?", "인천 살기 어때?"):
            self.assertEqual(len({line.count("|") for line in self.ask(q)["줄"] if line.startswith("|")}), 1, q)

    def test_page_answers_without_live_files(self):
        data = full()
        data.town, data.money = self.data.town, None
        r = web.reply("가람동은 어떤 동네야?", data, TODAY)
        self.assertTrue(r["한줄"].startswith("인천 연수구 가람1·2동은 인천 평균보다"), r["답"])


class DearTest(unittest.TestCase):
    """「비싼 편이야?」에 1년 변화만 말하던 것."""

    def test_against_the_whole_city(self):
        self.assertEqual(money.dearer("수성구", 58500, 40700, "대구", "아파트는"), "수성구 아파트는 84㎡ 안팎의 중간값이 5억 8,500만 원으로, 대구 전체(4억 700만 원)보다 44% 비쌉니다. ")
        self.assertIn("와 비슷합니다", money.dearer("북구", 40000, 40700, "대구", "아파트는"))
        for q, hit in (("수성구 아파트 비싸?", True), ("창원 월세 비싼 편이야?", True), ("송도 전세 싼가요?", False), ("가장 비싼 동네", False), ("비싸진 동네", False)):
            self.assertEqual(bool(money.re.search(money.DEARER, q)), hit, q)

    def test_rent_by_district(self):
        got = [("창원 진해구", [1, 36]), ("창원 성산구", [1, 45]), ("창원 의창구", [1, 63])]
        self.assertEqual(rooms.by_side("경남", [9, 45], 1, got, "월세"), "월세를 경남 전체(45만 원)와 비교하면 의창구는 비싸고, 성산구는 같고, 진해구는 쌉니다. ")
        self.assertEqual(rooms.by_side("서울", [9, 70], 1, [("서울 마포구", [1, 75])], "월세"), "서울 마포구의 월세는 서울 전체(70만 원)보다 5만 원 비쌉니다. ")


class WordsTest(unittest.TestCase):
    def test_spelling_and_order(self):
        for q, want in (("이번주 토욜 부산 날시", "이번주 토요일 부산 날씨"), ("도매가격 0원 된 적 올해 있어?", "올해 도매가격 0원 된 적 있어?"), ("태양광 오늘 얼마나 나와", "태양광 오늘 얼마나 나와 예상"), ("오늘 태양광 지금까지 얼마나 나와", "오늘 태양광 지금까지 얼마나 나와"),
                        ("카페 하기 좋은 동네 부산", "카페 경쟁이 덜한 동네 부산"), ("인천에 응급실 있는 구", "인천에 응급실 많은 구"), ("세종 살면 병원 멀어?", "세종 응급실 먼 동네"), ("서울 말고 경기도에서 전세 3억", "경기도에서 전세 3억"),
                        ("서울 말고 인구 제일 많은 도시", "서울 말고 인구 제일 많은 도시"), ("산책하기 좋은 곳", "산책하기 좋은 곳")):
            self.assertEqual(words.typo(q), want)

    def test_growing_places(self):
        """「인구 제일 많이 는 시」가 인구가 가장 많은 도시로 답하던 것."""
        import re
        self.assertTrue(re.search(town.GREW, "인구 제일 많이 는 시"))
        self.assertFalse(re.search(town.GREW, "사는 동네"))


if __name__ == "__main__":
    unittest.main()
