"""「아이 키우기 좋은 동네」처럼 누가 살지를 말하고 동네를 찾는 질문. 값은 지어냈다."""

import json
import unittest
from types import SimpleNamespace

from analyst.ask import living, people, rooms, topic, town, web
from places import open as opened
from tests.test_ask_page import TODAY, full

COL = ["인구", "남자", *opened.OLD, "앞인구", "가게", *opened.BIG, *opened.MID, "일자리"]
N = 14  # 인천 한 구의 동 수


def row(at, name, people=10000, **more):
    v = dict.fromkeys(COL, 0) | {"인구": people, "남자": people // 2, "앞인구": people, "10세미만": 500, "10대": 500, "20대": 1000, "30대": 1000, "40대": 4000, "60대": 3000, "가게": 300, "의원": 5, "일반 교육": 10, "종합 소매": 20, "수의": 1, "일자리": 1000} | more
    return [at, name, *v.values()]


def made():
    """인천 연수구 열넷: 아이동은 아이와 병원과 학원이 많고, 젊은동은 20~30대와 편의점이 많고, 어른동은 60세 이상과 병원이 많다. 일터동은 일하는 사람이 더 많고 작은동은 주민이 적다."""
    dongs = [row(0, "아이동", **{"10세미만": 2000, "30대": 1500, "의원": 20, "일반 교육": 60}), row(0, "젊은동", **{"20대": 3000, "30대": 3000, "종합 소매": 60}), row(0, "어른동", **{"60대": 6000, "의원": 30}),
             row(0, "일터동", 10000, **{"10세미만": 3000, "의원": 90, "일반 교육": 90, "일자리": 20000}), row(0, "작은동", 900, **{"10세미만": 300, "의원": 90, "일반 교육": 90, "일자리": 0})]
    dongs += [row(0, f"보통{k}동") for k in "가나다라마바사아자"[:N - 5]] + [row(1, f"강릉{k}동", **({"30대": 2500, "종합 소매": 40} if k == "가" else {})) for k in "가나다라마바"] + [row(2, "중앙동"), row(3, "중앙동")]
    names = [d[1] for d in dongs]
    home = lambda n: [names.index(n), 100, 500, {"아이동": 60000}.get(n, 40000), {"아이동": 45000, "젊은동": 20000}.get(n, 30000), 1, 1, 70, 60]  # noqa: E731
    room = lambda n: [names.index(n), {"젊은동": 40}.get(n, 60), 500, 9000]  # noqa: E731
    mine = [n for n in names if not n.startswith(("강릉", "중앙"))]
    return {"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"},
            "시군구": [["인천광역시", "연수구"], ["강원특별자치도", "강릉시"], ["서울특별시", "중구"], ["부산광역시", "중구"]], "칸": COL, "못견줌": [], "동": dongs,
            "집값": {"시도": {"인천": {}}, "칸": ["거래", "㎡당(만원)", "84㎡(만원)", "전세 84㎡(만원)", "1년(%)", "전세 1년(%)", "전세가율(%)", "작은 월세(만원)"], "동": [home(n) for n in mine]},
            "방": {"시도": {"인천": {}}, "칸": ["월세(만원)", "보증금(만원)", "전세(만원)"], "동": [room(n) for n in mine]}}


SPOTS = {f"인천광역시|연수구|{n}": [126.60, 37.40] for n in ("아이동", "젊은동", "어른동", "일터동", "작은동")} | {f"인천광역시|연수구|보통{k}동": [126.90, 37.40] for k in "가나다라마바사아자"}
OPEN = {"응급실": {"날": "2026-12-29", "곳": [["하나병원", "지역응급의료기관", "인천 연수구", "연수구", 126.60, 37.41]]}}


class PeopleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {rooms.SHEET: {"시도": {}}, "ask/facts.json": {"동": {"곳": SPOTS}}, "ask/open.json": OPEN}
        cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(made()))), money={"nation": {}}, live=SimpleNamespace(get=files.get))

    def ask(self, q):
        return people.reply(q, self.data)

    def test_says_what_it_chose(self):
        """고른 조건을 맨 앞에 밝히고, 첫 문장이 결론이다."""
        r = self.ask("인천에서 아이 키우기 좋은 동네")
        self.assertTrue(r["답"].startswith("아이 키우기 좋은지는 사람마다 기준이 달라, 10세 미만 비율이 높고, 주민 수에 비해 병원과 의원이 많고, 학원이 많은 동네를 골라 답합니다. "
                                          "인천에서 세 조건에 모두 맞는 동네는 12곳 가운데 아이동 한 곳입니다. 이곳은 10세 미만 20.0%, 병원과 의원 2.0곳, 학원 6.0곳입니다."), r["답"])
        for want in ("주민이 5,000명보다 적은 1곳, 사는 사람보다 일하는 사람이 많은 1곳은 빼고 비교했습니다.", "전세금은 아이동 4억 5,000만 원쯤입니다.", "어린이집은 구와 시, 군마다의 수만 있어 넣지 않았습니다."):
            self.assertIn(want, r["답"])
        self.assertEqual(r["줄"][2].split(" | ")[0], "| 아이동")

    def test_each_person_gets_other_conditions(self):
        for q, best, chose in (("혼자 살기 좋은 동네 인천", "젊은동", "20~30대 비율이 높고, 월세가 싸고, 주민 수에 비해 편의점과 슈퍼가 많은"), ("인천에서 부모님 모시기 좋은 곳", "어른동", "주민 수에 비해 병원과 의원이 많고, 응급실이 3km 안에 있고, 60세 이상 비율이 높은"),
                               ("신혼부부 살기 좋은 동네 인천", "젊은동", "30대 비율이 높고, 아파트 전세금이 싸고, 주민 수에 비해 편의점과 슈퍼가 많은"), ("혼자 사시는 어머니 모실 만한 동네 추천 인천", "어른동", "응급실이 3km 안에 있고"), ("사회초년생인데 살만한 동네 있어? 인천", "젊은동", "월세가 싸고")):
            r = self.ask(q)
            self.assertIn(best, r["답"], q)
            self.assertIn(chose, r["답"], q)

    def test_what_was_asked_comes_first(self):
        r = self.ask("인천에서 전세 3억 이하이고 아이 키우기 좋은 동네")
        self.assertIn("그 조건은 빼고 답합니다.", r["답"])  # 아이동은 4억 5,000만 원이라 들어가지 않는다
        self.assertIn("말씀하신 조건에 더해", r["답"])
        self.assertNotIn("아이동", r["답"])
        r = self.ask("인천에서 전세 1억 이하이고 아이 키우기 좋은 동네")
        self.assertFalse(r["됨"])
        self.assertTrue(r["답"].startswith("인천에서 비교한 12곳 가운데 아파트 전세금이 1억 원 이하인 동네가 없습니다."), r["답"])

    def test_missing_prices_are_said(self):
        r = self.ask("강릉에서 신혼부부 살기 좋은 동네")
        self.assertIn("강원 강릉시의 아파트 전세금 자료는 아직 다 모으지 못해 그 조건을 빼고 답합니다.", r["답"])
        self.assertIn("강릉가동", r["답"])
        self.assertIn("「조용」은 답에 넣지 못했습니다", self.ask("조용하고 아이 키우기 좋은 동네 인천")["답"])

    def test_no_place_means_incheon(self):
        self.assertTrue(self.ask("아이 키우기 좋은 동네")["답"].startswith("지역 이름이 없어 인천으로 답합니다."))
        self.assertIn("이름이 같은 곳이 여럿입니다", self.ask("중구에서 아이 키우기 좋은 동네")["답"])
        self.assertIn("어디인지 찾지 못했습니다", self.ask("알프스에서 아이 키우기 좋은 동네")["답"])

    def test_leaves_other_questions(self):
        for q in ("송도는 아이 키우기 좋은 동네야?", "5억이면 살 만한 아파트 인천", "부모님 모시고 가기 좋은 곳", "아이랑 놀러 가기 좋은 곳", "혼자 살면 한 달 생활비 얼마야?", "노인 많은 동네", "아이 많은 동네는?", "인천 집값", "산책하기 좋은 곳", "카페 차리기 좋은 동네"):
            self.assertFalse(people.wanted(q), q)
        self.assertIsNone(living.reply("인천에서 살기 좋은 동네", self.data))
        self.assertIsNone(topic.places("부모님 모시고 가기 좋은 곳", self.data))

    def test_place_to_move_into(self):
        r = self.ask("신혼인데 인천에서 전세 4억 이하로 갈만한 데")
        self.assertIn("말씀하신 조건에 더해", r["답"])
        self.assertNotIn("답에 넣지 못했습니다", r["답"])
        self.assertFalse(people.wanted("아이랑 주말에 갈만한 데"))

    def test_who(self):
        for q, want in (("혼자 사시는 어머니", ["부모님"]), ("대학생 혼자", ["대학생"]), ("중학생 딸", ["학생"]), ("노인 많은 동네 혼자", ["혼자"]), ("신혼부부 아이 낳고", ["아이", "신혼"]), ("60대인데", ["부모님"]), ("고양이", ["동물"])):
            self.assertEqual(people.who(q), want, q)

    def test_table_and_page(self):
        r = self.ask("인천에서 살기 좋은 동네")
        self.assertEqual(len({line.count("|") for line in r["줄"] if line.startswith("|")}), 1)
        data = full()
        data.town, data.money, data.live = self.data.town, None, self.data.live
        r = web.reply("인천에서 부모님 모시기 좋은 동네는?", data, TODAY)
        self.assertTrue(r["한줄"].startswith("인천에서 세 조건에 모두 맞는 동네는"), r)
        self.assertIn("골라 답합니다.", r["알림"])

    def test_card(self):
        c = people.card(self.data.town, self.data.live, {})
        self.assertEqual([(x[0], x[2]) for x in c["사람"]], [("아이 키우기", "아이동"), ("혼자 살기", "젊은동"), ("부모님 모시기", "어른동"), ("신혼부부", "젊은동")])
        self.assertIn(["월세", "40만 원"], c["사람"][1][3])


if __name__ == "__main__":
    unittest.main()
