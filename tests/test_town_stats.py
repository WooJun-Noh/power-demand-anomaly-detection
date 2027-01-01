"""구와 시, 군마다의 빈집 · 어린이집 · 의사 · 외국인 · 한 반 학생 수: 답하는 것과 받아 낸 표."""

import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

from analyst.ask import topic, town, town_stats
from facts import stats
from tests.test_births_town import GU

TODAY = date(2026, 12, 31)
YEARS = [str(y) for y in range(2015, 2026)]


def sheet():
    v = lambda n, r: [[n * 2] * 9 + [n + 10, n], [r + 1] * 9 + [r + .5, r]]  # noqa: E731
    at = {"전국": v(20000, 8.5), "서울": v(3000, 4.0), "인천": v(2000, 7.0), "경기": v(5000, 6.0), "세종": v(300, 9.0), "서울 강남구": v(900, 3.0), "서울 송파구": v(800, 3.5), "인천 부평구": v(700, 6.7), "인천 연수구": v(600, 9.1), "인천 서구": v(650, 7.3),
          "인천 강화군": v(100, 20.0), "경기 수원시": v(1500, 5.0), "경기 화성시": v(1600, 5.5), "제주 제주시": v(400, 14.6)}
    one = {k: [r, r] for k, (_, r) in at.items()}
    return {"값": {k: {"판": [], "해": YEARS, "값": one if "학급" in k else at} for k in stats.LIFE}}


class TownStatsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_match import made
        raw = json.loads(json.dumps(made()))
        raw["시군구"], one = GU, raw["동"][0]
        raw["동"] = [[n, f"{'송도' if gu[1] == '연수구' else '가' + str(n)}동", *one[2:]] for n, gu in enumerate(GU)]
        raw.pop("집값"), raw.pop("방")
        cls.town = town.Town(raw)

    def ask(self, q):
        return town_stats.reply(q, SimpleNamespace(live={town_stats.SHEET: sheet()}, town=self.town), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("빈집 많은 곳 어디야", "2025년에 빈집이 가장 많은 곳은 경기 화성시(1,600채)입니다."), ("빈집 비율 제일 높은 시군구", "2025년에 빈집의 비율이 가장 높은 곳은 인천 강화군(20.0%)입니다."), ("부평구 어린이집 몇 개야", "2025년 인천 부평구의 어린이집은 700곳입니다."),
                        ("외국인 제일 많은 구는?", "2025년에 등록을 마친 외국인이 가장 많은 구는 서울 강남구(900명)입니다."), ("인천에서 자동차 많은 구", "2025년에 인천에서 등록된 자동차가 가장 많은 구는 부평구(700대)입니다."), ("우리나라 빈집 몇 채", "2025년 전국의 빈집은 20,000채입니다. 전체 집의 8.5%입니다."),
                        ("초등학교 한 반에 몇 명이야", "2025년 전국의 초등학교 한 반의 학생은 평균 8.5명입니다."), ("연수구 중학교 한 반에 몇 명", "2025년 인천 연수구의 중학교 한 반의 학생은 평균 9.1명입니다. 전국 평균(8.5명)보다 많"), ("연수구랑 부평구 어린이집 비교", "2025년 어린이집은 인천 부평구가 더 많습니다."),
                        ("어린이집 적은 구 어디야", "2025년에 어린이집이 가장 적은 구는 인천 연수구(600곳)입니다."), ("혼자 사는 사람 많은 구 어디야", "2025년에 혼자 사는 집이 가장 많은 구는 서울 강남구(900가구)입니다."), ("부평구 1인 가구 몇 집이야", "2025년 인천 부평구의 혼자 사는 집은 700가구입니다."), ("65세 이상 비율 가장 높은 시군구", "2025년에 65세 이상 주민의 비율이 가장 높은 곳은 인천 강화군(20.0%)입니다."), ("노인 비율 제일 낮은 구는?", "2025년에 65세 이상 주민의 비율이 가장 낮은 구는 서울 강남구(3.0%)입니다."), ("부평구 문화시설 몇 개야", "2025년 인천 부평구의 문화시설은 700곳입니다."), ("2024년 부평구 빈집", "2024년 인천 부평구의 빈집은 710채입니다.")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
        got = self.ask("부평구 빈집 몇 채야")["답"]
        self.assertIn("전체 집의 6.7%로, 전국(8.5%)보다 낮고, 인천 안의 4곳 가운데 가장 낮습니다. 2024년(710채)보다 1.4% 줄었습니다. 10년 전(2015년)에는 1,400채, 전체 집의 7.7%였습니다.", got)

    def test_what_is_missing_is_said_first(self):
        for q, said in (("송도동 어린이집 몇 개", "동마다 나눈 값은 없어 인천 연수구 전체로"), ("서해구 빈집 몇 채야", "인천의 중구와 동구, 서구는 2026년 7월에"), ("수원에서 제일 오래된 아파트 동네", "아파트만 따로 센 값은 없어 모든 집으로 답합니다. 동네나 단지마다 나눈 값은 없어 시군구의 값으로"), ("오래된 아파트 많은 동네", "아파트만 따로 센 값은 없어 모든 집으로 답합니다. 동마다 나눈 값은 없어")):
            self.assertTrue(self.ask(q)["답"].startswith(said), f"{q}: {self.ask(q)['답']}")
        with mock.patch.object(town_stats, "asked", return_value=None), mock.patch.dict(stats.LIFE):
            self.assertTrue(self.ask("부평구 빈집 몇 채") is None)  # 이름이 같은 곳이 하나뿐이면 답하지 않는다
        self.assertFalse(self.ask("2010년 부평구 빈집")["됨"])

    def test_other_questions_pass(self):
        for q in ("부산 1인 가구 비율", "고령인구 많은 동네", "우리나라 의사 몇 명이야", "인천 외국인 몇 명", "전국에 자동차 몇 대야", "외국인 순매수", "자동차 보험료 올랐어", "의사 연봉 얼마야", "빈집 살 수 있는 곳", "내년에 빈집 늘까", "어린이집 몇 시에 열어", "의사 많고 카페 많은 동네", "부평구 초등학교 몇 개야", "인천에서 아이 키우기 좋은 동네", "외국인 많은 시도는?", "모르는역 어린이집 몇 개", "부평구 전기자동차 몇 대", "부평구 오래된 아파트 시세"):
            self.assertIsNone(self.ask(q), q)
        self.assertIn("빈자리, 평가는 자료에 없습니다", topic.none("우리 동네 어린이집 추천")["답"])

    def test_sheet(self):
        """광주와 전남은 표에서 「12」 아래에 옛 번호로 온다. 합이 전국과 다르면 내지 않는다."""
        codes = [f"{s}{n:02d}0" for s in ("11", "23", "31", "1224", "1236") for n in range(1, 47)][:228]

        def get(url, off=0):
            ids = {i for name, (tbl, *i) in stats.LIFE.items() if f"tblId={tbl}&" in url for i in i}
            rows = [("00", "전국", 228 * 10 + 20 + off), ("29", "세종특별자치시", 20), *((c, f"{c}구", 10) for c in codes)]
            return [{"C1": c, "C1_NM": n, "ITM_ID": i, "PRD_DE": y, "DT": str(v)} for i in sorted(ids) for y in ("2024", "2025") for c, n, v in (rows if "objL1=ALL" in url else rows[:1])]
        got = stats.towns("열쇠", {}, get)
        self.assertEqual(set(got["값"]), set(stats.LIFE))
        one = got["값"]["빈집"]
        self.assertEqual([one["해"], one["값"]["전국"][0], one["값"]["광주 1224010구"][0], "전남 1236010구" in one["값"]], [["2024", "2025"], [2300, 2300], [10, 10], True])
        self.assertEqual(got["값"]["자동차"]["값"]["서울 11010구"][1], [1.0, 1.0])
        with mock.patch.object(stats, "table", side_effect=lambda key, tbl, get, **q: stats_rows(q)):
            self.assertEqual(stats.towns("열쇠", {"값": {k: {"판": ["2025", "", stats.WAY]} for k in stats.LIFE}}, get)["판"], ["2025"])  # 새 것이 없으면 다시 받지 않는다
        with self.assertRaises(ValueError):
            stats.towns("열쇠", {}, lambda url: get(url, off=5000))


def stats_rows(q):
    if q.get("objL1") == "ALL":
        raise AssertionError("다시 받음")
    return [{"PRD_DE": "2025"}]


if __name__ == "__main__":
    unittest.main()
