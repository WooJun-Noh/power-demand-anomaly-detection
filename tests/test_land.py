"""구와 시, 군마다의 땅값: 답하는 것과 받아 낸 표."""

import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards, stage
from analyst.ask import land, topic
from facts import stats
from tests import test_town_stats

TODAY = date(2027, 1, 1)
MONTHS = [stats.shift("202611", n) for n in range(-120, 1)]


def sheet():
    ts = [t for n, t in enumerate(MONTHS) if t[4:] in ("11", "12") or n > 106]
    far = ts.index("202511")
    v = lambda ten, year: [100.0] + [100 + ten - 10] * (far - 1) + [100.0 + ten] * (len(ts) - far - 1) + [round((100 + ten) * (1 + year / 100), 3)]  # noqa: E731
    at = {"전국": v(30, 2.5), "서울": v(50, 5), "인천": v(20, 1), "경기": v(40, 2), "세종": v(50, 1.5), "제주": v(5, -1), "서울 강남구": v(60, 5.6), "서울 송파구": v(50, 7), "인천 부평구": v(20, 1.2), "인천 연수구": v(25, 2), "인천 강화군": v(10, .5),
          "인천 검단구": [None] * (len(ts) - 3) + [100.0, 101.0, 102.0], "경기 수원시": v(35, 2.2), "경기 화성시": v(45, 3), "제주 제주시": v(4, -1)}
    return {"때": ts, "값": at}


class LandTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_town_stats.TownStatsTest.setUpClass()
        cls.town = test_town_stats.TownStatsTest.town

    def ask(self, q):
        return land.reply(q, SimpleNamespace(live={land.SHEET: sheet()}, town=self.town), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("땅값 제일 많이 오른 시군구", "2026년 11월까지 한 해 동안 땅값이 가장 많이 오른 곳은 서울 송파구(+7.0%)입니다."), ("땅값 내린 곳 어디야?", "2026년 11월까지 한 해 동안 땅값이 가장 많이 내린 곳은 제주 제주시(-1.0%)입니다."),
                        ("10년 사이 땅값이 가장 많이 오른 구는?", "2026년 11월까지 10년 동안 땅값이 가장 많이 오른 구는 서울 강남구(+69.0%)입니다."), ("수원 땅값 올랐어?", "경기 수원시 땅값은 2026년 11월까지 한 해 동안 2.2% 올랐습니다. 전국은 2.5% 올랐습니다."),
                        ("서울에서 땅값 제일 비싼 구", "땅값이 한 평에 얼마인지는 자료에 없어 얼마나 올랐는지로 답합니다. 2026년 11월까지 한 해 동안 서울에서 땅값이 가장 많이 오른 곳은 송파구(+7.0%)입니다."), ("땅값 가장 많이 오른 시도는?", "2026년 11월까지 한 해 동안 땅값이 가장 많이 오른 곳은 서울(+5.0%)입니다."),
                        ("수원이랑 화성 땅값 비교", "2026년 11월까지 한 해 동안 땅값은 경기 화성시에서 더 많이 올랐습니다."), ("올해 수원 땅값 얼마나 올랐어", "2027년 값은 아직 나오지 않아 2026년 것으로 답합니다. 경기 수원시 땅값은 2026년 들어 11월까지 "),
                        ("땅값 많이 오른 동네", "동마다 나눈 값은 없어 구와 시, 군으로 답합니다.")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
            self.assertNotRegex(got["답"], r"None|nan|\d 년")

    def test_young_district(self):
        """2026년 7월에 나뉜 구는 그때부터의 값과 인천 전체의 값으로 답한다."""
        got = land.one(sheet()["값"], sheet()["때"], "인천 검단구", sheet()["때"].index("202511"), len(sheet()["때"]) - 1, "2026년 11월까지 한 해 동안", "")
        self.assertTrue(got["답"].startswith("인천 검단구 땅값은 2026년 9월부터 11월까지 2.0% 올랐습니다."), got["답"])
        self.assertIn("인천 전체는 2026년 11월까지 한 해 동안 1.0% 올랐습니다.", got["답"])

    def test_others_pass(self):
        for q in ("땅값 얼마나 올랐어?", "내년에 수원 땅값 오를까?", "수원 공시지가 얼마야", "수원 땅 살까?", "땅값 오르면 집값도 올라?", "수원 집값 올랐어?"):
            self.assertIsNone(self.ask(q), q)
        self.assertFalse(self.ask("2005년 수원 땅값")["됨"])

    def test_cards_and_map(self):
        got = cards.land_towns(sheet())
        self.assertEqual([got["때"], got["많이"][0][:2], got["적게"][0][0], got["열 해"][0][0], got["내린"]], ["2026년 11월", ["서울 송파구", 7.0], "제주 제주시", "서울 강남구", 1])
        self.assertEqual(stage.land_prices(["경기 수원시 영통구", "인천 검단구", "서울 강남구"], sheet())["값"], [2.2, None, 5.6])

    def test_sheet(self):
        """달마다의 오름을 이어 곱한다. 중간에 생긴 곳은 그때부터, 없어진 곳과 「(구)」는 넣지 않는다. 합쳐진 전남광주는 옛 이름으로 나눈다."""
        places = [("10", "전국"), ("11", "서울"), ("41", "경기"), ("41280", "고양시"), ("41281", "덕양구"), ("12", "전남광주"), ("12110", "동구"), ("12130", "여수시"), ("28", "인천"), ("28300", "검단구"), ("11900", "(구)옛구"), *((c, c) for c in ("26", "27", "29", "30", "31", "36", "46", "51", "43", "44", "52", "47", "48", "50")),
                  *((f"{c}{n:02d}0", f"{n}{'구' if c == '11' else '군'}") for c in ("11", "26", "27", "30", "31", "43", "44", "47", "48") for n in range(40, 65)), *((f"47{n}0", f"{n}군") for n in range(70, 75))]

        def get(url, last="0.1"):
            q = dict(x.split("=") for x in url.split("?")[1].split("&"))
            if "newEstPrdCnt" in q:
                return [{"PRD_DE": "202611", "LST_CHN_DE": "x"}]
            return [{"C1": c, "C1_NM": n, "PRD_DE": m, "DT": last} for m in MONTHS if q["startPrdDe"] <= m <= q["endPrdDe"] for c, n in places if n != "검단구" or m >= "202607"]
        got = stats.land("열쇠", {}, get)
        v = got["값"]["경기 고양시 덕양구"]
        self.assertEqual([v[0], v[-1], got["때"][0], got["때"][-1]], [100.0, round(100 * 1.001 ** 120, 3), "201611", "202611"])
        self.assertEqual([got["값"]["인천 검단구"][-6:], got["값"]["인천 검단구"][-7]], [[round(100 * 1.001 ** n, 3) for n in range(6)], None])
        self.assertEqual([k for k in got["값"] if "옛구" in k or "전남광주" in k], [])
        self.assertTrue({"광주 동구", "전남 여수시", "경기 고양시"} <= set(got["값"]))
        self.assertIs(stats.land("열쇠", got, get), got)
        with self.assertRaises(ValueError):
            stats.land("열쇠", {}, lambda url: get(url, "9"))

    def test_topic_reaches_it(self):
        data = SimpleNamespace(live={land.SHEET: sheet()}, town=self.town)
        self.assertEqual(topic.land.reply("수원 땅값 올랐어?", data, TODAY)["메모"], [f"출처: {land.CREDIT}"])


if __name__ == "__main__":
    unittest.main()
