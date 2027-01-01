"""이사한 사람과 시군구의 고용률: 답하는 것과 받아 낸 표, 첫 화면에 올리는 값."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards, stage
from analyst.ask import jobs_town, moves, topic, town
from facts import stats
from tests.test_births_town import GU

TODAY = date(2027, 1, 1)
YEARS = [str(y) for y in range(2015, 2026)]


def place(a, b, n, **more):
    return {"해": [[a] * 11, [b] * 11], "열두 달": [a, b], "그 앞": [a, b + 100], "인구": n} | more


def sheet():
    at = {"전국": {"해": [[6000000] * 11] * 2, "열두 달": [6060000] * 2, "그 앞": [6000000] * 2, "인구": 51000000},
          "서울": place(400000, 430000, 9000000, 어디로=[["경기 고양시", 9000], ["경기 화성시", 8000], ["경기", 280000], ["인천", 40000], ["강원", 20000], ["충남", 15000]]),
          "경기": place(500000, 460000, 13000000, 어디로=[["서울", 230000]]), "인천": place(150000, 130000, 3000000), "세종": place(20000, 19000, 390000),
          "서울 강남구": place(70000, 74000, 550000), "서울 송파구": place(60000, 58000, 650000), "인천 부평구": place(40000, 45000, 480000, 어디로=[["인천 서구", 5000], ["경기 부천시", 4000], ["인천 계양구", 3000], ["경기", 20000]]),
          "인천 연수구": place(50000, 42000, 400000), "인천 강화군": place(5000, 4000, 69000), "경기 수원시": place(90000, 98000, 1190000), "경기 화성시": place(120000, 100000, 1000000), "제주 제주시": place(30000, 31000, 480000)}
    return {"판": [], "달": "202611", "해": YEARS, "값": at}


def works():
    v = lambda r: [[r - 1] * 9 + [r - .5, r], [100.0] * 11]  # noqa: E731
    return {"판": [], "반": "상반기", "해": [str(y) for y in range(2016, 2027)], "값": {"서울 강남구": v(60.0), "서울 송파구": v(63.0), "인천 부평구": v(61.0), "인천 연수구": v(62.0), "인천 강화군": v(73.0), "경기 수원시": v(62.5), "경기 화성시": v(66.0), "제주 제주시": v(68.0)}}


class MovesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_match import made
        raw = json.loads(json.dumps(made()))
        raw["시군구"], one = GU, raw["동"][0]
        raw["동"] = [[n, f"{'송도' if gu[1] == '연수구' else '가' + str(n)}동", *one[2:]] for n, gu in enumerate(GU)]
        raw.pop("집값"), raw.pop("방")
        cls.data = SimpleNamespace(live={moves.SHEET: sheet(), jobs_town.SHEET: works()}, town=town.Town(raw))

    def ask(self, q, by=moves):
        return by.reply(q, self.data, TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("사람들이 제일 많이 이사 온 도시는?", "최근 1년 동안 이사로 사람이 가장 많이 늘어난 도시는 "), ("이사 제일 많이 온 시군구는?", "최근 1년 동안 이사로 사람이 가장 많이 늘어난 곳은 경기 화성시(20,000명)입니다."),
                        ("사람이 제일 많이 빠져나간 시군구는?", "최근 1년 동안 이사로 사람이 가장 많이 줄어든 곳은 경기 수원시(8,000명)입니다."), ("서울 떠나는 사람 어디로 가?", "2025년에 서울을 떠난 사람이 가장 많이 간 곳은 경기(280,000명)입니다."),
                        ("서울에서 경기도 어디로 많이 이사 가?", "2025년에 서울을 떠나 경기로 간 사람이 가장 많이 간 곳은 경기 고양시(9,000명)입니다. 그다음은 경기 화성시(8,000명)입니다. 경기로 간 사람은 모두 280,000명입니다."), ("서울 떠나서 경기도 어디로 가장 많이 가?", "2025년에 서울을 떠나 경기로"), ("부평구 사람 많이 빠져나가?", "최근 1년 동안 인천 부평구에서는 떠난 사람이 이사 온 사람보다 5,000명 더 많았습니다."), ("부평구에서 어디로 많이 이사 가?", "2025년에 인천 부평구를 떠난 사람이 가장 많이 간 곳은 인천 서구(5,000명)입니다."),
                        ("서울에서 경기로 이사 간 사람 몇 명이야?", "2025년에 서울에서 경기로 이사 간 사람은 280,000명입니다."), ("부평구랑 연수구 중에 사람이 더 많이 떠나는 곳은?", "최근 1년 동안 이사로 사람이 더 많이 줄어든 곳은 인천 부평구입니다. 인천 부평구에서는 5,000명 줄었고, 인천 연수구에서는 8,000명 늘었습니다."), ("작년에 이사한 사람 몇 명이야?", "2026년은 11월까지 나와,")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
        got = self.ask("부평구 사람 많이 빠져나가?")["답"]
        self.assertIn("40,000명이 들어오고 45,000명이 나갔습니다. 주민 1천 명에 10명꼴로 줄어든 셈", got)
        self.assertNotIn("나눈 값은 없어", got)

    def test_when_people_move(self):
        """「이사 비수기가 언제야」를 거절하고 「이사 제일 많이 하는 달」에 한 해의 수를 답하던 것."""
        live = {moves.SHEET: sheet() | {"달마다": {y: [520000, 700000, 600000, *[500000] * 7, 450000, 530000] for y in ("2024", "2025")}}}
        ask = lambda q: moves.reply(q, SimpleNamespace(live=live, town=self.data.town), TODAY)  # noqa: E731
        for q in ("이사 비수기가 언제야", "이사 몇 월이 한가해", "이사 언제 하는 게 싸", "이사하기 좋은 달"):
            self.assertTrue(ask(q)["답"].startswith("이사하는 사람이 가장 적은 달은 11월(45.0만 명)입니다."), q)
        for q in ("이사 제일 많이 하는 달", "몇 월에 이사 많이 해", "이사철 언제야", "이사 성수기 언제야", "이사 많이 하는 계절"):
            self.assertTrue(ask(q)["답"].startswith("이사하는 사람이 가장 많은 달은 2월(70.0만 명)입니다."), q)
        self.assertTrue(ask("2월에 이사 많이 해?")["답"].startswith("2월에 이사하는 사람은 한 달 평균보다 33% 많습니다. 70.0만 명으로 열두 달 가운데 가장 많습니다. 그다음은 3월(60.0만 명), 12월(53.0만 명)이고, 가장 적은 달은 11월(45.0만 명)입니다."))
        self.assertTrue(ask("서울에서 이사 제일 많이 하는 달")["답"].startswith("달마다의 수는 전국만"))
        self.assertIn("이사 비용이 달마다 얼마나 다른지는 자료가 없어", ask("이사 언제 하는 게 싸")["답"])
        for q in ("이사하기 좋은 날씨 언제", "손 없는 날 언제야", "사람들이 제일 많이 이사 온 도시는?"):
            self.assertIsNone(moves.season(q, SimpleNamespace(live=live, town=self.data.town)), q)

    def test_what_is_missing_is_said(self):
        self.assertTrue(self.ask("청년들이 제일 많이 떠나는 시군구는?")["답"].startswith("나이대마다 나눈 값은 없어"))
        self.assertFalse(self.ask("2010년에 부평구로 이사 온 사람 몇 명?")["됨"])

    def test_other_questions_pass(self):
        for q in ("이사 가기 좋은 동네 추천", "이사 가는데 부천 전세 얼마야", "이사 비용 얼마야", "내년에 서울 떠나는 사람 늘까", "대표 이사 누구야", "외국인 자금 유입", "인구가 가장 많이 늘어난 도시는?", "지금 사람 많은 곳", "지금 인천에서 사람이 가장 많이 몰리는 곳이 어디야?", "부평구 인구 몇 명이야"):
            self.assertIsNone(self.ask(q), q)

    def test_jobs(self):
        for q, said in (("고용률이 가장 높은 시군구는?", "인천 강화군(73"), ("부평구 고용률 얼마야?", "61"), ("일자리 구하기 쉬운 시 어디야?", "고용률")):
            got = self.ask(q, jobs_town)
            self.assertTrue(got and got["됨"] and said in got["답"], f"{q}: {got}")
        for q in ("고용률 얼마야", "청년 고용률 높은 구", "고용률이 가장 높은 시도는?", "취업 잘 되는 학과"):
            self.assertIsNone(self.ask(q, jobs_town), q)

    def test_first_screen(self):
        got = cards.movers(sheet())
        self.assertEqual([got["해"], got["달"], got["늘어난"][0], got["줄어든"][0], got["비율"][0]], [2025, ["2025년 12월", "2026년 11월"], ["경기 화성시", 20000, 2.0], ["경기 수원시", -8000, -.7], "경기 화성시"])
        self.assertEqual([cards.employed(works())[k] for k in ("때", "수")], ["2026년 상반기", 8])
        self.assertEqual(cards.employed(works())["높은"][0], ["인천 강화군", 73.0, 72.5])
        names = ["경기 수원시 영통구", "인천 연수구", "인천 검단구"]
        self.assertEqual(stage.movers(names, sheet()), {"해": 2025, "값": [-.67, 2.0, None]})
        self.assertEqual(stage.workers(names, works()), {"때": "2026년 상반기", "값": [62.5, 62.0, None]})
        self.assertEqual([stage.old(n) for n in ("전남광주 북구", "전남광주 목포시", "서울 북구")], ["광주 북구", "전남 목포시", "서울 북구"])


SIDE = {c: n for c, n in stats.AREAS.items() if c not in ("42", "45")}


def kosis(url):
    """KOSIS가 주는 꼴. 광주와 전남의 구와 군은 2026년 7월부터 「12」로 시작하는 번호로 바뀌어 그 앞의 줄과 함께 온다."""
    q = dict(p.split("=", 1) for p in url.split("?")[1].split("&"))
    items, one = q["itmId"].replace("%2B", "+").split("+"), lambda c, n, i, t, v, **m: {"C1": c, "C1_NM": n, "ITM_ID": i, "PRD_DE": t, "DT": str(v), "LST_CHN_DE": "x"} | m
    codes = [f"{s}{n:03d}" for s in SIDE if s != "36" for n in range(1, 16)][:228]
    if q["tblId"] == stats.MOVES:
        months = lambda a, b: [t for t in (stats.shift(a, n) for n in range(60)) if t <= b]  # noqa: E731
        ts = ["202611"] if "newEstPrdCnt" in q else months(q["startPrdDe"], q["endPrdDe"]) if q["prdSe"] == "M" else ["2024", "2025"]
        put = {"T10": 20000, "T31": 6000, "T40": 50000, "T32": 5500, "T50": 50000}
        return [one(c, n, i, t, put[i]) for i in items for t in ts for c, n in [("00", "전국"), *SIDE.items(), *((c, f"{c}구") for c in codes)]]
    if q["tblId"] == stats.FLOWS:
        return [one(a, "", "T70", "2025", v, C2=b, C2_NM="") for a in q["objL1"].replace("%2B", "+").split("+") for b, v in (("11001", 900), ("11", 3000), ("26001", 800), ("26", 2000))]
    if q["tblId"] == stats.JOBS_TOWN:
        ts = ["202601"] if "1101" == q["objL1"] else ["202502", "202501", "202601"]
        codes = [f"{s}{n:02d}" for s in stats.SIDES if stats.SIDES[s] != "세종" for n in range(1, 16)][:228]
        return [one(c, f"{c}구", i, t, 60.5 if i == "T12" else 100) for c in codes for i in items for t in ts]
    return [one("00", "전국", "T002", "2025", 51000000), *(one(c, f"{c}구", "T002", "2025", 100000) for c in codes)]


class SheetTest(unittest.TestCase):
    def test_moves(self):
        got = stats.moves("열쇠", {}, kosis)
        self.assertEqual([got["달"], got["해"]], ["202611", ["2024", "2025"]])
        one = got["값"]["서울 11002구"]
        self.assertEqual([one["해"], one["열두 달"], one["인구"]], [[[56000, 56000], [55500, 55500]], [672000, 666000], 100000])
        self.assertEqual([one["어디로"], got["값"]["전국"]["열두 달"]], [[["서울 11001구", 900], ["부산 26001구", 800]], [240000, 240000]])
        self.assertEqual([got["달마다"]["2025"], sorted(got["달마다"])], [[20000] * 12, ["2021", "2022", "2023", "2024", "2025"]])
        self.assertIs(stats.moves("열쇠", got, kosis), got)  # 새 것이 없으면 다시 받지 않는다
        with self.assertRaises(ValueError):
            stats.moves("열쇠", {}, lambda url: [r for r in kosis(url) if len(r["C1"]) == 2 or r["C1"] < "30"])

    def test_jobs_town(self):
        """철에 따라 달라 가장 최근 것과 같은 반기끼리만 담는다."""
        got = stats.jobs_town("열쇠", {}, kosis)
        self.assertEqual([got["반"], got["해"], got["값"]["서울 1101구"]], ["상반기", ["2025", "2026"], [[60.5, 60.5], [100, 100]]])
        with self.assertRaises(ValueError):
            stats.jobs_town("열쇠", {}, lambda url: kosis(url)[:600])


if __name__ == "__main__":
    unittest.main()
