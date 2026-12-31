"""가 볼 만한 곳. 값은 지어냈다."""

import json
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from analyst import cards
from analyst.ask import rooms, town, trip, visit
from facts import visit as build
from tests.test_people import OPEN, SPOTS, made
from tests.test_visit import CULTURE, SHEET

TODAY = date(2026, 12, 31)
SIGHTS = [["구름해수욕장", "강원 강릉시", "관광지", "모래가 고운 바닷가입니다", "033-000-1111", 128.9, 37.7, "2026-05"], ["노을전망대", "강원 강릉시", "관광지", "", "", 128.8, 37.7, "2026-05"],
          ["한결산성관광지", "강원 강릉시", "관광지", "돌로 쌓은 성", "", 128.7, 37.7, "2026-05"], ["별빛사", "강원 강릉시", "관광지", "오래된 사찰", "", 128.7, 37.7, "2026-05"], ["너른들관광지", "경기 여주시", "관광지", "", "", 126.9, 37.4, "2026-05"]]


class TripTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {rooms.SHEET: {"시도": {}}, "ask/facts.json": {"동": {"곳": SPOTS}}, "ask/open.json": OPEN, visit.SHEET: SHEET, visit.CULTURE: CULTURE | {"관광지": SIGHTS}}
        cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(made()))), money={"nation": {}}, live=SimpleNamespace(get=files.get))

    def said(self, q):
        return (trip.reply(q, self.data, TODAY) or {}).get("답")

    def test_places_in_a_town(self):
        for q, want in (("강릉 가볼 만한 곳 알려줘", "지자체가 관광지로 올린 곳은"), ("강릉 놀러 가는데 날씨랑 갈 곳", "4곳입니다."), ("강원도 명소", "추천 순위가 아닙니다."), ("강원 여행 가면 어디 가", "구름해수욕장"),
                        ("강원 해수욕장 어디 있어?", "해수욕장은 구름해수욕장 하나입니다."), ("강원 절 어디 있어", "절은 별빛사 하나입니다."), ("강원 부모님 모시고 갈 만한 곳", "부모님과 가기 좋은지는 자료에 없습니다."),
                        ("강원 주차장 있는 관광지", "「주차장」은 답에 넣지 못했습니다.")):
            self.assertIn(want, self.said(q) or "", q)

    def test_a_town_without_any(self):
        """지자체가 하나도 올리지 않은 곳은 박물관과 가까운 관광지로."""
        got = self.said("연수구 가볼만한 곳")
        self.assertIn("박물관과 미술관이 2곳 있습니다. 구름박물관, 노을미술관입니다. 지자체가 관광지로 올린 곳은 자료에 없습니다.", got)
        self.assertIn("제3회 별빛축제(12/20(일)~1/17(일))", got)

    def test_around_a_town(self):
        """「인천 근교」는 인천 안이 아니라 둘레를 물은 것이다."""
        got = self.said("인천 근교 가볼만한 곳")
        self.assertIn("인천 밖에서 가까운 관광지는 너른들관광지(경기 여주시, ", got)
        self.assertNotIn("박물관과 미술관", got)

    def test_one_place(self):
        self.assertIn("한결산성관광지는 강원 강릉시에 있습니다. 강릉시가 올린 소개는 「돌로 쌓은 성」입니다.", trip.named("한결산성 어디 있어?", self.data, TODAY)["답"])
        self.assertIn("033-000-1111", self.said("구름해수욕장 전화번호 알려줘"))
        for q in ("집값 제일 비싼 동네 어디야", "부평역 어디 있어", "한결산성 근처 카페 어디 있어", "내일 제일 추운 곳 어디야"):
            self.assertIsNone(trip.named(q, self.data, TODAY), q)

    def test_is_there_a_sea(self):
        """「○○에 바다 있어?」는 관광지 목록이 아니라 바다에 닿아 있는지부터. 갈리는 곳은 말하지 않는다."""
        for q, want in (("서울에 바다 있어?", "아니요, 서울은 바다에 닿아 있지 않습니다."), ("연수구에도 바닷가 있나?", "네, 인천 연수구는 바다에 닿아 있습니다. 다만 지자체가 관광지로 올린 바닷가는 자료에 없어"),
                        ("강릉 바다 있어?", "네, 강릉시는 바다에 닿아 있습니다. 강원 강릉시에서 지자체가"), ("서울에 바다 볼 수 있는 곳 있어?", "서울은 바다에 닿아 있지 않습니다.")):
            self.assertTrue((self.said(q) or "").startswith(want), (q, self.said(q)))
        self.assertTrue(self.said("강릉 바다 어디 있어?").startswith("강원 강릉시에서 지자체가"))
        self.assertIsNone(trip.by_sea({"경기 파주시"}))
        self.assertTrue(trip.by_sea({"경기 안산시 상록구", "경기 안산시 단원구"}))
        names = set(json.loads((Path(__file__).resolve().parents[1] / "site/map.json").read_text(encoding="utf-8"))["시군구"])
        self.assertEqual((trip.SEA | trip.UNSURE) - names, set())

    def test_without_a_place(self):
        r = trip.reply("겨울에 가볼 만한 곳", self.data, TODAY)
        self.assertFalse(r["됨"])
        self.assertIn("어느 지역으로 가시는지", r["답"])
        self.assertIn("바람개비축제(강원 강릉시)", r["답"])
        self.assertIn("비교하지 못합니다", self.said("관광지 제일 많은 도시"))

    def test_other_questions_pass_by(self):
        for q in ("이사 갈 만한 곳 추천 강원", "강릉 관광지 근처 집값", "내일 놀러가기 좋은 날씨야?", "주말에 놀러 가도 돼?", "구름해수욕장 날씨", "파리 가볼만한 곳", "강릉 맛집 가볼만한 곳", "강원 관광객 몇 명", "신혼부부 살 만한 곳", "지금 붐비는 관광지", "온천동 카페 몇 개야", "한결산성 어디가 집값 비싸"):
            self.assertIsNone(self.said(q), q)

    def test_no_file(self):
        data = SimpleNamespace(town=self.data.town, money={"nation": {}}, live=SimpleNamespace(get=lambda p: None))
        self.assertIn("자료를 받지 못했습니다", trip.reply("강릉 가볼 만한 곳", data, TODAY)["답"])
        self.assertIsNone(trip.named("한결산성 어디 있어?", data, TODAY))

    def test_front_page(self):
        got = cards.sights({"관광지": SIGHTS})
        self.assertEqual([got["수"], got["값"][0][0], got["값"][0][1].count("(강릉시)")], [5, "강원", 3])

    def test_build(self):
        row = {"TRRSRT_SE": "관광지", "LNMADR": "", "INSTT_NM": "강원특별자치도 강릉시", "PHONE_NUMBER": "", "경도": "128.9", "위도": "37.7"}
        d = pd.DataFrame([row | dict(zip(("TRRSRT_NM", "RDNMADR", "TRRSRT_INTRCN", "REFERENCE_DATE"), x)) for x in
                          (("구름 국민관광지", "강원특별자치도 강릉시 길 1", "박물관", "2024-01-01"), ("구름국민관광지", "", "구름(雲)이 낮게 깔리는 골짜기", "2026-01-01"), ("구름육교", "", "길을 건너는 다리", "2026-01-01"))])
        self.assertEqual([r[:4] for r in build.sights(d, {})], [["구름국민관광지", "강원 강릉시", "관광지", "구름이 낮게 깔리는 골짜기"]])
        self.assertEqual(build.intro("박물관"), "")


if __name__ == "__main__":
    unittest.main()
