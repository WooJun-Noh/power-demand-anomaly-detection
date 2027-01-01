"""구와 시, 군마다의 미분양: 답하는 것과 받아 낸 표."""

import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards
from analyst.ask import topic, town_stats, unsold, words
from facts import stats
from tests import test_town_stats

TODAY = date(2027, 1, 1)
MONTHS = [stats.shift("202611", n) for n in range(-60, 1)]


def sheet():
    v = lambda a, b: [a] * 48 + [b] * 12 + [b + 50]  # noqa: E731
    at = {"전국": v(3000, 4000), "인천": v(900, 1000), "경기": v(1500, 2000), "서울": v(50, 40), "세종": v(0, 0), "인천 부평구": v(500, 300), "인천 연수구": v(100, 400), "인천 강화군": [0] * 61, "인천 검단구": [None] * 56 + [200] * 5,
          "경기 수원시": v(700, 900), "경기 화성시": v(800, 600), "서울 강남구": v(50, 40)}
    done = {k: [None if x is None else x // 4 for x in s] for k, s in at.items()}
    return {"달": MONTHS, "값": at, "다 지은 것": done}


class UnsoldTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_town_stats.TownStatsTest.setUpClass()
        cls.town = test_town_stats.TownStatsTest.town

    def ask(self, q, who=unsold):
        return who.reply(q, SimpleNamespace(live={unsold.SHEET: sheet(), town_stats.SHEET: test_town_stats.sheet()}, town=self.town), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("미분양 많은 동네 어디야", "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. 2026년 11월에 미분양 주택이 가장 많은 곳은 경기 수원시(950호)입니다."), ("수원 미분양 얼마나 돼?", "2026년 11월 경기 수원시에는 미분양 주택이 950호 있습니다. 이 가운데 237호는 다 짓고도"),
                        ("미분양 가장 많이 늘어난 구는?", "1년 사이 미분양 주택이 가장 많이 늘어난 구는 "), ("3년 사이 인천에서 미분양 줄어든 구는?", "3년 사이 인천에서 미분양 주택이 가장 많이 줄어든 구는 부평구(150호)입니다. 500호에서 350호가"), ("악성 미분양 얼마나 돼?", "2026년 11월 전국에는 다 짓고도 팔리지 않은 집이 1,012호 있습니다."),
                        ("준공 후 미분양 가장 많은 시도는?", "2026년 11월에 다 짓고도 팔리지 않은 집이 가장 많은 곳은 경기("), ("인천에서 미분양 없는 곳", "2026년 11월에 인천에서 미분양 주택이 하나도 없는 곳은 4곳 가운데 1곳입니다. 강화군입니다."), ("부평구랑 연수구 미분양 비교", "2026년 11월 미분양 주택은 인천 연수구가 더 많습니다."), ("강화군 미분양 있어?", "2026년 11월 인천 강화군에는 미분양 주택이 없습니다.")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
            self.assertNotRegex(got["답"], r"None|nan|\(0호\)")

    def test_others_pass(self):
        for q in ("미분양 몇 채야?", "미분양 영향으로 집값 떨어질까", "내년에 미분양 늘까?", "인천 미분양", "미분양이 가장 많은 시도는?", "미분양 사도 돼?"):
            self.assertIsNone(self.ask(q), q)
        self.assertFalse(self.ask("2015년 수원 미분양")["됨"])

    def test_marriage_and_divorce_rate(self):
        for q, said in (("이혼율 얼마야", "2025년 전국의 이혼율은 주민 1천 명에 8.5건꼴입니다."), ("혼인율 가장 높은 시군구는?", "2025년에 혼인율이 가장 높은 곳은 인천 강화군(20.0건꼴)입니다."), ("부평구 이혼 몇 건이야", "2025년 인천 부평구의 이혼은 700건입니다."), ("경로당 많은 동네", "동마다 나눈 값은 없어 구와 시, 군으로 답합니다. 2025년에 경로당과 노인복지관이 가장 많은 곳은 경기 화성시"), ("인천 이혼율", "2025년 인천의 이혼율은 주민 1천 명에 7.0건꼴입니다. 전국(8.5건꼴)보다 낮"), ("이혼율 가장 높은 시도는?", "2025년에 이혼율이 가장 높은 시도는 ")):
            got = self.ask(q, town_stats)
            self.assertTrue(got and got["답"].startswith(said), f"{q}: {got and got['답']}")
        self.assertIn(town_stats.VITAL, self.ask("이혼율 얼마야", town_stats)["메모"][0])
        for q in ("올해 이혼 건수 작년보다 늘었어?", "작년에 결혼한 사람 몇 명이야?", "교통사고 사망자 많은 구", "결혼 비용 얼마야", "이혼 소송 어떻게 해"):
            self.assertIsNone(self.ask(q, town_stats), q)

    def test_plain_words(self):
        for q, said in (("제주도에서 다 짓고 안 팔린 집 많은 데 어디야", "제주도에서 악성 미분양 많은 데 어디야"), ("세종시 아파트 안 팔린 거 있어?", "세종시 미분양 있어?"), ("작년에 세상 떠난 사람 몇 명이야", "작년에 사망자 몇 명이야"), ("서울 떠난 사람 몇 명이야", "서울 떠난 사람 몇 명이야")):
            self.assertEqual(words.typo(q), said)

    def test_cards(self):
        got = cards.unsold(sheet())
        self.assertEqual([got["때"], got["많은"][0], got["없는"], got["늘어난"][0][0], got["다 지은"]["전국"]], ["2026년 11월", ["경기 수원시", 950, 237, 900], 1, "경기 수원시", 1012])
        self.assertEqual(cards.weddings(test_town_stats.sheet())["이혼"]["높은"][0], ["인천 강화군", 20.0, 100])

    def test_sheet(self):
        """한 번에 여섯 달씩 받아 잇고, 합이 전국과 다르면 내지 않는다. 합쳐진 전남광주는 옛 이름으로 나눈다."""
        asked = []

        def get(url, off=0):
            q = dict(x.split("=") for x in url.split("?")[1].split("&"))
            if "newEstPrdCnt" in q:
                return [{"PRD_DE": "202611", "LST_CHN_DE": "x"}]
            asked.append((q["startPrdDe"], q["endPrdDe"]))
            ms = [m for m in MONTHS if q["startPrdDe"] <= m <= q["endPrdDe"]]
            sides = ["서울", "부산", "대구", "인천", "대전", "울산", "경기", "강원", "충북", "충남", "전북", "경북", "경남", "제주"]
            rows = [(s, f"{n}구", 2) for s in sides for n in range(15)] + [(s, "계", 30) for s in sides] + [("세종", "계", 5 + off), ("세종", "세종시", 5), ("전남광주", "동구", 3), ("전남광주", "서구", 4), *(("전남광주", f"{n}군", 1) for n in range(13)), ("전남광주", "계", 20)]
            return [{"C1_NM": s, "C2_NM": n, "PRD_DE": m, "DT": str(v)} for m in ms for s, n, v in rows]
        got = stats.unsold("열쇠", {}, get)
        self.assertEqual([got["값"][k][-1] for k in ("전국", "광주", "전남", "광주 동구", "전남 0군", "세종")], [445, 7, 13, 3, 1, 5])
        self.assertEqual([got["달"], asked[0], asked[10]], [MONTHS, ("202111", "202204"), ("202611", "202611")])
        self.assertIs(stats.unsold("열쇠", got, get), got)
        with self.assertRaises(ValueError):
            stats.unsold("열쇠", {}, lambda url: [r | {"DT": "9"} if r.get("C2_NM") == "0구" else r for r in get(url)])

    def test_home_solar(self):
        got = topic.bill.reply("집에 태양광 5kW 달면 전기세 얼마나 줄어? 월 600kWh 써", TODAY)["답"]
        self.assertTrue(got.startswith("지붕에 5kW를 달면 한 달에 525kWh쯤 나와, 600kWh를 쓰는 집의 1월 전기요금이"), got)
        self.assertTrue(topic.bill.reply("베란다 태양광 효과 있어?", TODAY)["답"].startswith("베란다에 0.4kW를"))
        for q in ("태양광 발전소 수익 얼마야", "내일 태양광 많이 나올까?", "태양광 설치비 얼마야"):
            self.assertIsNone(topic.bill.panel(q, TODAY), q)


if __name__ == "__main__":
    unittest.main()
