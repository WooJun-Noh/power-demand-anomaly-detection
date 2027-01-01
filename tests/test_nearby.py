"""관측 지점이 없는 시와 군, 구와 동의 날씨를 가까운 지점으로 바꾸어 답하는 것과, 말을 바꾸어 다시 묻는 것. 값은 지어냈다."""

import re
import unittest
from datetime import date
from types import SimpleNamespace

import pandas as pd

from analyst.ask import aside, nearby, town, words

CITIES = ("서울", "인천", "부산", "대구", "광주", "대전", "울산", "세종", "홍성", "파주", "동두천", "춘천", "속초", "통영", "수원", "전주", "진주", "창원", "원주", "이천", "양평", "합천", "목포", "강릉", "울릉도")
WHERE = [("인천광역시", "부평구", "부평1동"), ("인천광역시", "중구", "신포동"), ("부산광역시", "중구", "남포동"), ("부산광역시", "부산진구", "부전동"), ("서울특별시", "마포구", "서교동"), ("전북특별자치도", "전주시 덕진구", "금암동"),
         ("경상남도", "창녕군", "장마면"), ("경상남도", "진주시", "상대동"), ("전남광주통합특별시", "북구", "우산동"), ("전남광주통합특별시", "목포시", "하당동"), ("울산광역시", "남구", "삼산동"), ("대구광역시", "달서구", "월성1동"),
         ("대전광역시", "유성구", "온천1동"), ("경기도", "수원시 팔달구", "인계동")]
PEOPLE = {"인천광역시": 1_500_000, "부산광역시": 3_200_000, "서울특별시": 9_000_000, "울산광역시": 1_100_000, "대구광역시": 2_300_000, "대전광역시": 1_400_000}


def places():
    cols = list(dict.fromkeys(["인구", "앞인구", "남자", *town.AGES, "일자리", "가게", *town.BIG, *(c for k in town.KINDS for c in k[2])]))
    rows = [[i, d, *[float(PEOPLE.get(a, 400_000)) if c == "인구" else 10.0 for c in cols]] for i, (a, g, d) in enumerate(WHERE)]
    return town.Town({"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"}, "칸": cols, "시군구": [(a, g) for a, g, _ in WHERE], "못견줌": [], "동": rows})


class NearbyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        at = pd.MultiIndex.from_product([pd.date_range("2026-12-01", periods=2), CITIES])
        cls.data = SimpleNamespace(town=places(), spots=pd.DataFrame({"기온": 1.0}, index=at))

    def say(self, q):
        return nearby.reply(q, self.data, lambda x: {"됨": True, "답": x, "알림": ""})

    def test_city_without_a_station(self):
        for q, want in (("내일 김포 추워?", "김포에는 기상청 관측 지점이 없어 가장 가까운 파주 값으로 답합니다. 내일 파주 추워?"),
                        ("내일 의정부 비 와?", "의정부에는 기상청 관측 지점이 없어 가장 가까운 동두천 값으로 답합니다. 내일 동두천 비 와?"),
                        ("부평 내일 추워?", "부평에는 기상청 관측 지점이 없어 인천 값으로 답합니다. 인천 내일 추워?"),
                        ("내일 우산 필요해? 부평구야", "부평구에는 기상청 관측 지점이 없어 인천 값으로 답합니다. ")):
            self.assertTrue(self.say(q)["답"].startswith(want), self.say(q)["답"])
        self.assertIsNone(self.say("내일 서울 추워?"))
        self.assertIsNone(self.say("김포 아파트 전세"))  # 날씨가 아니다

    def test_same_name_in_two_places(self):
        self.assertIn("고성은 강원과 경남에 있어", self.say("내일 고성 추워?")["답"])
        self.assertIn("속초 값으로", self.say("내일 강원 고성 추워?")["답"])
        self.assertIn("중구는 여러 도시에 있어", self.say("내일 중구 추워?")["답"])
        self.assertIn("부산 값으로", self.say("내일 부산 중구 추워?")["답"])

    def test_words_that_look_like_towns(self):
        """「우산」은 광주 우산동이, 「장마」는 창녕 장마면이 아니다."""
        for q in ("내일 우산 필요해?", "올해 장마 언제 시작해"):
            self.assertIsNone(self.say(q), q)

    def test_a_province_before_its_city_is_one_place(self):
        """「강원 속초 추워?」를 강원과 속초를 견주라는 말로 읽어 두 곳을 비교하던 것."""
        for q, want in (("강원 속초 추워?", "속초 추워?"), ("경기도 파주 내일 비 와?", "파주 내일 비 와?"), ("경상남도 창원 내일 날씨", "창원 내일 날씨"), ("전남광주 여수시 내일 기온", "여수시 내일 기온"),
                        ("제주 서귀포 바람 세?", "서귀포 바람 세?"), ("인천 강화 내일 추워?", "강화 내일 추워?"), ("충북 충주 안개 껴?", "충주 안개 껴?"), ("강원 속초랑 강릉 어디가 더 추워", "속초랑 강릉 어디가 더 추워")):
            self.assertEqual(nearby.drop_side(q), want)
        for q in ("경기랑 파주 어디가 더 추워", "경기 파주 비교 내일 기온", "경기도 추워?", "전남 광주 추워?", "경기 광주 내일 추워?", "강원 고성 추워?", "강원 속초 집값", "경북 포항 인구", "경북 안동 미세먼지"):
            self.assertEqual(nearby.drop_side(q), q)

    def test_names_that_look_like_other_words(self):
        """처인구에는 「인구」가, 충남 예산에는 나라의 「예산」이 들어 있어 날씨를 묻는 줄 몰랐다."""
        for q in ("예산군 날씨", "예산 내일 추워?", "광명 내일 추워?"):
            self.assertIn("가장 가까운", self.say(q)["답"], q)
        self.assertFalse(re.search(nearby.OTHER, "용인 처인구 내일 추워"))
        for q in ("인천 예산 얼마야", "올해 예산 날씨 때문에 늘었어?".replace("날씨", "얼마나"), "부평구 인구"):
            self.assertIsNone(self.say(q), q)

    def test_two_places_with_one_station(self):
        r = self.say("김포랑 파주 중에 내일 어디가 추워?")
        self.assertFalse(r["됨"])
        self.assertIn("파주 한 곳으로 같아서", r["답"])

    def test_a_ward_named_after_its_city(self):
        """「부산진구 날씨」에서 부산을 이미 말한 줄 알고 이름을 통째로 떼어 전국 값을 부산 값이라고 답하던 것."""
        for q, want in (("부산진구 날씨", "부산 날씨"), ("내일 부산진구 추워?", "내일 부산 추워?"), ("부산 부산진구 날씨", "부산 날씨"), ("부산진구 안개 껴?", "부산 안개 껴?")):
            self.assertEqual(self.say(q)["답"], f"부산진구에는 기상청 관측 지점이 없어 부산 값으로 답합니다. {want}")
        self.assertEqual([words.typo(q) for q in ("부산 진구 집값", "부산시 진구에 초등학교", "당진 구경")], ["부산진구 집값", "부산진구에 초등학교", "당진 구경"])

    def test_sights(self):
        self.assertEqual(self.say("전주 한옥마을 토요일 날씨")["답"], "한옥마을만 따로 잰 날씨는 없어 그 도시의 값으로 답합니다. 전주 토요일 날씨")

    def test_every_near_station_is_written_once(self):
        names = [n for v in nearby.CLOSE.values() for n in v.split()]
        self.assertEqual(len(names), len(set(names)))
        self.assertFalse(set(nearby.CLOSE) & set(names))


class TurnedTest(unittest.TestCase):
    def test_now_is_today(self):
        for q in ("서울 추워?", "부산 날씨", "날씨"):
            self.assertEqual(aside.today_sky(q), f"오늘 {q}")
        for q in ("어제 서울 추웠어?", "앞으로 추워?", "연말에 추워?", "일주일 뒤 날씨"):
            self.assertEqual(aside.today_sky(q), q)

    def test_asked_in_words_we_can_count(self):
        ok = lambda x: {"됨": True, "답": x, "알림": ""}  # noqa: E731
        for q, want in (("서울에서 제일 돈 많은 구", "재정자립도가 가장 높은 구"), ("가장 취업 안 되는 곳 어디", "실업률이 가장 높은 시도는?"), ("강원도에서 병원 제일 먼 데", "응급실이 제일 먼 데")):
            self.assertIn(want, aside.turned(q, ok)["답"])
        self.assertIsNone(aside.turned("서울에서 인구 제일 많은 구", ok))
        self.assertIn("가장 최근의 1월", aside.far_month("내년 1월에 많이 추울까", date(2026, 12, 29), ok)["알림"])

    def test_place_said_last_or_with_family(self):
        d = SimpleNamespace(town=places())
        self.assertEqual(aside.place_last("내일 우산 필요해? 부평이야", d), "부평 내일 우산 필요해")
        self.assertEqual(aside.kin("우리 엄마 진주 사시는데 거기 이번 주 비 소식 있어?", d), "진주 이번 주 비 소식 있어?")

    def test_spoken_words(self):
        for q, want in (("미국 돈 얼마야", "달러 얼마야"), ("달러 1년 전이랑 비교", "달러 1년 전보다 올랐어?"), ("연말정산 때문에 그러는데 평균 소득 얼마야", "평균 소득 얼마야"), ("경북에서 제일 큰 도시", "경북에서 인구 제일 많은 도시"),
                        ("내일 서울 출근할 때 추울까", "내일 서울 아침에 추울까"), ("출근할 때 전기 얼마나 써", "출근 시간 전기 얼마나 써"), ("새벽 3시에 전기 제일 적게 쓰는 거 맞아?", "전기 하루 중 몇 시에 제일 적게 써?")):
            self.assertEqual(" ".join(words.typo(q).split()), want)


class CityTest(unittest.TestCase):
    def test_metropolitan_cities(self):
        """「광역시」는 동이 아니라 광역시끼리 줄 세운다."""
        t = places()
        self.assertIn("사람이 가장 많이 사는 광역시는 부산", town.reply("인구 제일 많은 광역시", t)["답"])
        self.assertIn("광역시", town.reply("광역시 인구 순위", t)["답"].split("입니다")[0])
        self.assertIn("넘는 시도는", town.reply("인구 100만 넘는 시도", t)["답"])
        self.assertNotIn("동네는", town.reply("인구 100만 안 되는 구", t)["답"])


if __name__ == "__main__":
    unittest.main()
