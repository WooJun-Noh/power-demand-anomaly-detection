"""구와 시, 군마다 태어난 아기: 답하는 것과 받아 낸 표."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards
from analyst.ask import births_town, town
from facts import stats

TODAY = date(2026, 12, 30)
GU = [["서울특별시", "강남구"], ["서울특별시", "송파구"], ["인천광역시", "부평구"], ["인천광역시", "연수구"], ["인천광역시", "서해구"], ["경기도", "수원시 영통구"], ["경기도", "수원시 팔달구"], ["경기도", "화성시 동탄구"], ["제주특별자치도", "제주시"], ["인천광역시", "강화군"]]
YEARS = [str(y) for y in range(2014, 2026)]


def sheet():
    v = lambda n, r: [[n * 2] * 10 + [n - 100, n], [1.2] * 10 + [r - .05, r]]  # noqa: E731
    at = {"전국": v(254000, .8), "서울": v(45000, .63), "인천": v(16000, .85), "경기": v(76000, .85), "세종": v(3000, 1.06), "서울 강남구": v(2900, .68), "서울 송파구": v(3500, .7), "인천 부평구": v(2700, .78), "인천 연수구": v(2500, .9), "인천 서구": v(4500, .94),
          "인천 강화군": v(200, 1.12), "경기 수원시": v(7000, .79), "경기 수원시 영통구": v(2500, .84), "경기 화성시": v(8000, 1.09), "제주 제주시": v(2600, .88)}
    return {"판": ["2025", "", stats.SHAPE], "해": YEARS, "값": at, "본 날": "2026-12-30"}


class BirthsTownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_match import made
        raw = json.loads(json.dumps(made()))
        raw["시군구"], one = GU, raw["동"][0]
        raw["동"] = [[n, f"{'송도' if gu[1] == '연수구' else '가' + str(n)}동", *one[2:]] for n, gu in enumerate(GU)]
        raw.pop("집값"), raw.pop("방")
        cls.town = town.Town(raw)

    def ask(self, q):
        return births_town.reply(q, SimpleNamespace(live={births_town.SHEET: sheet()}, town=self.town), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("요즘 태어난 아기 많은 구", "2025년에 태어난 아기가 가장 많은 구는 인천 서구(4,500명)입니다."), ("출산율 가장 높은 시군구는?", "2025년에 합계출산율이 가장 높은 곳은 인천 강화군(1.12명)입니다."), ("부평구 출산율은?", "2025년 인천 부평구의 합계출산율은 0.78명으로 전국(0.80명)보다 낮고"),
                        ("부평구 태어난 아기 몇 명이야?", "2025년 인천 부평구에서 태어난 아기는 2,700명입니다. 2024년(2,600명)보다 3.8% 늘었습니다."), ("인천에서 아기가 제일 많이 태어난 곳은?", "2025년에 인천에서 태어난 아기가 가장 많은 곳은 서구(4,500명)입니다."),
                        ("연수구랑 부평구 출산율 비교", "2025년 합계출산율은 인천 연수구가 더 높습니다."), ("영통구 출생아 수", "2025년 경기 수원시 영통구에서 태어난 아기는 2,500명입니다."), ("제주시 출산율", "2025년 제주 제주시의 합계출산율은")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")

    def test_what_is_missing_is_said_first(self):
        for q, said in (("송도동 출생아 수", "동마다 나눈 값은 없어 인천 연수구"), ("서해구 출생아 수", "인천의 중구와 동구, 서구는 2026년 7월에"), ("팔달구 출산율", "팔달구는 따로 나눈 값이 없어 경기 수원시"), ("동탄구 출산율", "동탄구는 따로"), ("올해 강남구 출생아 수", "구와 시, 군의 값은 한 해에 한 번 나와")):
            got = self.ask(q)["답"]
            self.assertTrue(got.startswith(said) and "답합니다. " in got, f"{q}: {got}")
        self.assertIn("화성시(8,000명)가 가장 많습니다", self.ask("요즘 태어난 아기 많은 구")["답"])

    def test_the_rest_stays_with_the_sido_answers(self):
        for q in ("출산율이 가장 높은 시도는?", "출산율이 어떻게 변했어?", "서울 출산율은?", "내년에 부평구 아기 더 많이 태어날까?", "부평구 혼인 건수", "부평구 집값 올랐어?"):
            self.assertIsNone(self.ask(q), q)

    def test_sheet_splits_wards_and_checks_the_sum(self):
        """시에 딸린 구는 「경기 수원시 장안구」로 담고 합에는 넣지 않는다. 합이 전국과 다르면 내지 않는다."""
        sides, rows = [c for c in stats.SIDES if c != "29"], []

        def put(code, name, n):
            rows.extend({"C1": code, "C1_NM": name, "ITM_ID": i, "PRD_DE": y, "DT": v} for y in ("2024", "2025") for i, v in (("T1", str(n)), ("T2", "0.8")))
        for c in sides:
            put(c, stats.SIDES[c], 15)
            for k in range(14):
                put(f"{c}{k + 2:01d}10" if k < 8 else f"{c}{k - 8 + 2}20", f"{stats.SIDES[c]}가{k}구", 10)
        put("29", "세종특별자치시", 10)
        put("31010", "수원시", 60)
        put("31011", "장안구", 25)
        put("00", "전국", 16 * 14 * 10 + 10 + 60)
        get = lambda url: [r for r in rows if r["C1"] == "00" and r["ITM_ID"] == "T1" and r["PRD_DE"] == "2025"] if "newEstPrdCnt" in url else rows  # noqa: E731
        got = stats.births("열쇠", {}, get)
        self.assertEqual([got["값"]["경기 수원시"][0][-1], got["값"]["경기 수원시 장안구"][0][-1], got["판"][2]], [60, 25, stats.SHAPE])
        self.assertIs(stats.births("열쇠", got, get), got)  # 새로 나온 것이 없으면 그대로
        rows[-4:] = [r | {"DT": "9999"} if r["ITM_ID"] == "T1" else r for r in rows[-4:]]
        with self.assertRaises(ValueError):
            stats.births("열쇠", {}, get)

    def test_card(self):
        c = cards.cradles(sheet())
        self.assertEqual([c["해"], c["많은"][0], c["높은"][0][0], c["낮은"][0][0], c["전국"]], [2025, ["경기 화성시", 8000, 1.09, 7900], "인천 강화군", "서울 강남구", .8])


if __name__ == "__main__":
    unittest.main()
