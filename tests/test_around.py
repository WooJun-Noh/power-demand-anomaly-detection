"""지하철역 · 정류장 · 학교 · 공원 · 소아과 · 약국. 값은 지어냈다."""

import json
import unittest
from types import SimpleNamespace

import pandas as pd

from analyst import cards, stage
from analyst.ask import around, living, match, people, rooms, town
from facts import around as build
from tests.test_people import OPEN, SPOTS, made

NAMES = [d[1] for d in made()["동"]]


def sheet():
    """역은 아이동과 젊은동 곁에만 있고, 소아과는 아이동에만, 공원은 아이동과 어른동에 많다. 강릉의 정류장과 공원은 자료에 없다."""
    near = {"아이동": [0, .4, 1, 30, 3, .2, 1, 1, 9, 4, .3, 12], "젊은동": [1, .5, 2, 40, 1, .8, 0, 1, 2, 0, 1.6, 9], "어른동": [1, 2.5, 0, 12, 1, .4, 1, 0, 8, 0, 2.0, 20]}
    rows = {}
    for at, name, *_ in made()["동"]:
        side, gu = made()["시군구"][at]
        rows[f"{side}|{gu}|{name}"] = near.get(name, [0, 3.0, 0, 10, 1, .7, 0, 0, 2, 0, 3.0, 2]) if at == 0 else [0, 90.0, 0, None, 1, .7, 1, 0, None, 0, 5.0, 2]
    return {"달": {"가게": "2026-09", "병원": "2026-09", "정류장": "2026-11", "학교": "2026-10", "공원": "2026-11"}, "칸": build.COLUMNS, "곳": rows,
            "역": [["아이", ["1호선"], "인천광역시|연수구|아이동"], ["젊은", ["1호선", "인천 1호선"], "인천광역시|연수구|젊은동"]]}


class AroundTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {rooms.SHEET: {"시도": {}}, "ask/facts.json": {"동": {"곳": SPOTS}}, "ask/open.json": OPEN, around.SHEET: sheet()}
        cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(made()))), money={"nation": {}}, live=SimpleNamespace(get=files.get))

    def ask(self, q):
        return around.reply(q, self.data)

    def test_one_place(self):
        for q, want in (("연수구 초등학교 몇 개야?", "인천 연수구에는 초등학교가 16곳 있습니다."), ("아이동에 소아과 몇 곳 있어?", "소아과가 4곳 있습니다."), ("연수구 지하철역 몇 개야?", "지하철역이 2곳 있습니다: 아이역(1호선), 젊은역(1호선, 인천 1호선)."),
                        ("어른동에서 제일 가까운 지하철역 어디야?", "가장 가까운 역은 젊은역(1호선, 인천 1호선)이고, 곧은 거리로 2.5km"), ("강릉 지하철역 있어?", "지하철역이 없습니다."), ("강릉 공원 몇 개?", "답하지 못합니다")):
            self.assertIn(want, self.ask(q)["답"], q)

    def test_names_before_other_rules(self):
        """「금사면 약국」을 금값으로, 「계곡면 초등학교」를 계곡으로 읽던 것. 약국과 소아과는 화장품 가게나 다른 병원과 묶어 세지 않는다."""
        for q, want in (("연수구 아이동 약국 몇 개야", "약국이 12곳"), ("어른동에 초등학교 몇 곳 있어?", "초등학교가 1곳"), ("젊은동 소아과 몇 개야", "소아과가 없습니다")):
            self.assertIn(want, (around.exact(q, self.data) or {}).get("답", ""), q)
            self.assertIsNone(town.exact(q, self.data.town), q)
        for q in ("연수구 약국 몇 개야", "아이동에 지금 문 연 약국 있어?", "아이동 약국 많은 편이야?"):
            self.assertIsNone(around.exact(q, self.data), q)

    def test_only_the_names(self):
        """「연수구 초등학교」처럼 이름만 적은 것과, 곳을 적지 않은 것."""
        self.assertIn("인천 연수구에는 초등학교가 16곳 있습니다.", self.ask("연수구 초등학교")["답"])
        self.assertIn("어느 동네를 물으셨는지 알 수 없습니다. 「부평구 지하철역 알려줘」처럼", self.ask("지하철역 알려줘")["답"])
        for q in ("전기 지하철역", "초등학교"):
            self.assertIsNone(self.ask(q), q)

    def test_share_of_people_nearby(self):
        for q, want in (("역세권에 사는 사람 몇 퍼센트", "지하철역에서 1km 안에 있는 동네에 사는 주민은 전국의 "), ("인천 지하철역 가까이 사는 사람 비율", "동네에 사는 주민은 인천의 "), ("강릉 역세권에 사는 사람 비율", "강원 강릉시에는 지하철역에서 1km 안에 있는 동네가 없습니다.")):
            r = self.ask(q)
            self.assertIn(want, r["답"], q)
            self.assertNotIn("넣지 못했습니다", r["답"], q)
        one = around.close(self.data.town, self.data.town.t.index, around.RAIL, 1.0)
        self.assertIn(f"전국의 {one:.1f}%입니다", self.ask("역세권에 사는 사람 몇 퍼센트")["답"])
        for q in ("인천 청년 인구 비율 역세권", "인천 지하철역 가까이 사는 사람 많은 동네"):
            self.assertNotIn("주민은 인천의", (self.ask(q) or {"답": ""})["답"], q)

    def test_ranking(self):
        for q, want in (("인천에서 지하철역 가까운 동네는?", "2곳이 지하철역에서 1km 안에 있습니다. 동네 한가운데에서 지하철역까지 가장 가까운 곳은 아이동(아이역 400m), 젊은동(젊은역 500m)"), ("공원 많은 동네는?", "인천에서 공원이 가장 많은 곳은 아이동(9곳)입니다."),
                        ("인천 역세권 동네 어디?", "2곳이 지하철역에서 1km 안에")):
            self.assertIn(want, self.ask(q)["답"], q)

    def test_cities_with_several_gus(self):
        """「경기도에서 학교 많은 시」에 수원과 용인을 구로 쪼개 남양주가 가장 많다고 답하던 것."""
        raw = json.loads(json.dumps(made()))
        raw["시군구"], one = [["경기도", "수원시 장안구"], ["경기도", "수원시 권선구"], ["경기도", "평택시"], ["경기도", "양평군"]], raw["동"][0]
        raw["동"] = [[n, f"{x}동", *one[2:]] for n, x in enumerate("가나다라")]
        near = sheet() | {"역": [], "곳": {f"경기도|{g}|{x}동": [0, 3.0, 0, 10, v, .7, 1, 1, 2, 0, 3.0, 2] for (_, g), x, v in zip(raw["시군구"], "가나다라", (30, 25, 40, 5))}}
        files = {rooms.SHEET: {"시도": {}}, "ask/facts.json": {"동": {"곳": SPOTS}}, "ask/open.json": OPEN, around.SHEET: near}
        data = SimpleNamespace(town=town.Town(raw), money={"nation": {}}, live=SimpleNamespace(get=files.get))
        said = around.reply("경기도에서 초등학교 많은 시", data)["답"]
        self.assertTrue(said.startswith("경기에서 초등학교가 가장 많은 곳은 수원시(55곳)입니다. 그다음은 평택시(40곳)"), said)
        self.assertTrue(around.reply("경기도에서 학교 많은 시", data)["답"].startswith("경기에서 학교(초등학교와 중학교, 고등학교)가 가장 많은 곳은 수원시(59곳)"))

    def test_around_a_station(self):
        """「강남역 버스 정류장 몇 개야」처럼 역 이름으로 물으면 그 역이 있는 동으로 답한다."""
        for q in ("젊은역 버스 정류장 몇 개야", "젊은역 근처 버스정류장"):
            self.assertIn("젊은역이 있는 젊은동으로 답합니다. 인천 연수구 젊은동에는 버스 정류장이 40곳", self.ask(q)["답"], q)
        self.assertIn("공원이 2곳", self.ask("젊은역 주변 공원 있어?")["답"])
        for q in ("없는역 근처 정류장 몇 개야", "젊은역 근처 카페"):
            self.assertIsNone(around.by_station(q, self.data), q)

    def test_leaves_other_questions(self):
        for q in ("강남역 근처 아파트 얼마야?", "지하철 요금 얼마야?", "초등학생 몇 명이야?", "공원 지금 붐벼?", "전국 초등학교 수", "약국 지금 문 연 데", "인천대학교 취업률"):
            self.assertIsNone(self.ask(q), q)

    def test_lines(self):
        """노선 하나의 역과, 역 하나의 노선."""
        for q, want in (("1호선 역 몇 개야", "1호선은 역이 모두 2곳입니다. 아이역(인천 연수구 아이동), 젊은역(인천 연수구 젊은동)입니다."), ("인천 1호선 역 어디 있어", "인천 1호선은 역이 모두 1곳입니다."),
                        ("젊은역 몇 호선이야?", "젊은역에는 1호선, 인천 1호선이 지나갑니다. 인천 연수구 젊은동에 있습니다."), ("강릉에 1호선 역 있어?", "강릉시에는 1호선의 역이 없습니다."), ("9호선 역 어디야", "9호선은 역 자료에 없습니다.")):
            self.assertIn(want, self.ask(q)["답"], q)
        for q in ("2호선 지금 붐벼?", "1호선 막차 언제야", "9호선 역 근처 아파트 얼마야", "분당 역 근처 카페"):
            self.assertIsNone(around.line(q, self.data), q)

    def test_station_places(self):
        """노선에서 가장 가까운 다른 역이 12km보다 멀면 자리가 틀린 것이다. 덕소역이 분당에, 망우역이 화성 앞바다에 찍혀 있던 것."""
        s = pd.read_csv(build.STATIONS)
        for name, g in s.groupby("노선"):
            at = g[["경도", "위도"]].to_numpy() * [88.0, 111.0]
            gap = ((at[:, None] - at[None]) ** 2).sum(2) ** .5
            gap[range(len(g)), range(len(g))] = 99
            self.assertEqual([(n, round(v)) for n, v in zip(g["역"], gap.min(1)) if v > 12], [], name)

    def test_mixed_conditions(self):
        """조건을 묶은 질문은 match.py가 같은 값으로 고른다."""
        around.attach(self.data)
        for q, want in (("인천에서 전세 3억 이하이고 지하철역 가까운 동네는?", "지하철역이 1km 안에 있는 동은"), ("인천에서 지하철역 450m 안이고 공원 많은 동네", "지하철역이 450m 안에 있고 공원이"), ("인천에서 역세권이고 학원 많은 동네", "아이동")):
            self.assertIn(want, around.mixed(q, self.data)["답"], q)
        self.assertEqual(match.meaning(("시설", 0), "지하철역", "멂").want, ("거리", 1.0, None))

    def test_people_use_them(self):
        r = people.reply("인천에서 아이 키우기 좋은 동네", self.data)
        self.assertIn("소아과가 1km 안에 있고, 초등학교가 500m 안에 있고, 주민 수에 비해 공원이 많은", r["답"])
        self.assertIn("이곳은 10세 미만 20.0%, 소아과 300m, 초등학교 200m, 공원 0.90곳입니다.", r["답"])
        self.assertIn("지하철역이 거의 없는 곳이라", people.reply("강릉에서 혼자 살기 좋은 동네", self.data)["답"])

    def test_home_cards(self):
        """첫 화면의 카드와 지도도 같은 자료에서 온다. 자료가 없는 곳을 0곳으로 치지 않는다."""
        t = town.Town(json.loads(json.dumps(made())))
        got = cards.near(t, sheet())
        self.assertEqual(got["지하철역"][0], 2)
        self.assertEqual(got["지하철역"][2][0][0], "인천")
        self.assertEqual([r[1] for r in got["지하철역"][2] if r[0] != "인천"], [0] * (len(got["지하철역"][2]) - 1))
        self.assertNotIn("강원", [r[0] for r in got["공원"][2]])
        share = stage.near(t, ["인천 연수구", "강원 강릉시", "없는 곳"], sheet())
        self.assertEqual((share["지하철역"][0], share["지하철역"][1:]), (round(around.close(t, t.t.index[t.t["시군구"] == "연수구"], around.RAIL, 1.0)), [0, None]))
        self.assertIsNone(cards.near(t, None))

    def test_portrait(self):

        self.assertIn("초등학교 16곳, 공원 41곳, 소아과 4곳이 있습니다.", living.reply("연수구 살기 좋아?", self.data)["답"])


class BuildTest(unittest.TestCase):
    def test_same_stop_from_two_cities(self):
        """옆 도시 버스가 서는 정류장은 두 번 실려 있어도 하나다. 길 건너(번호가 다름)와 먼 곳의 같은 번호는 따로 센다."""
        d = pd.DataFrame([("시청", 37.4, 126.7, 38515), ("시청", 37.4001, 126.7001, 38515), ("시청", 37.4002, 126.7002, 38516), ("역앞", 35.1, 129.0, 38515), ("마을", 36.0, 127.0, None), ("마을", 36.0, 127.0, None)],
                         columns=["정류장명", "위도", "경도", "모바일단축번호"])
        self.assertEqual(len(build.stops(d)), 4)

    def test_stations(self):
        st = {(n, ls[0]): ls for n, ls, _ in build.stations()}
        self.assertEqual(st["부평", "1호선"], ["1호선", "인천 1호선"])
        self.assertGreater(len({k for k in st if k[0] == "시청"}), 1)  # 서울과 부산의 시청역은 다른 역이다
        d = pd.read_csv(build.STATIONS)
        self.assertEqual(len(build.placed(d)), len(d))
        self.assertFalse(d.duplicated(["역", "노선"]).any())


if __name__ == "__main__":
    unittest.main()
