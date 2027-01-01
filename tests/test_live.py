"""analyst/ask/live.py — 지어낸 지금 값으로 「지금 붐벼?」와 「빈 충전기 있어?」의 답을 시험."""
import json
import re
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from analyst.ask import easy, live, ready, web

T = datetime(2026, 12, 27, 15, 50)
WHEN = "2026-12-27 15:35"


def place(name, level, people, ahead=()):
    return [name, level, people - 2000, people, WHEN, [[f"2026-12-27 {h}:00", lv, n - 2000, n] for h, lv, n in ahead]]


def station(name, addr, dong, kws, hour="24시간", gu=""):
    return [name, addr, dong, "운영사", hour, kws, gu]


FILES = {
    "seoul.json": {"곳": [
        place("홍대 관광특구", "보통", 82000, [(17, "약간 붐빔", 86000), (18, "붐빔", 90000), (22, "여유", 40000)]),
        place("홍대입구역(2호선)", "붐빔", 50000), place("강남역", "여유", 60000, [(17, "보통", 70000), (18, "여유", 55000), (22, "여유", 30000)]),
        place("여의도한강공원", "여유", 9000), place("반포한강공원", "약간 붐빔", 12000), place("명동 관광특구", "붐빔", 70000)]},
    "ev/state.json": {"판": "12271400", "전체": "2026-12-27T14:00:00+09:00", "때": "2026-12-27T15:41:00+09:00",
                      "상태": {"28185": "2233" + "0" + "2", "28237": "3", "11680": "22", "41110": "23", "11140": "2", "26110": "3"}},
    "ev/places.json": {"28185": ["연수구", {"송도동": 2, "동춘동": 1}, []], "28237": ["부평구", {"부평동": 1}, []], "11680": ["강남구", {"역삼동": 1}, []],
                       "41110": ["수원시", {"매탄동": 1, "정자동": 1}, ["영통구", "장안구"]], "11140": ["중구", {"명동": 1}, []], "26110": ["중구", {"광복동": 1}, []]},
    "ev/list/12271400/28185.json": [station("송도 공영주차장", "인천 연수구 송도동 1", "송도동", [100, 100, -7]), station("낮에만 여는 곳", "인천 연수구 송도동 2", "송도동", [50], "09:00~12:00"),
                                    station("동춘 마트", "인천 연수구 동춘동 1", "동춘동", [-7, 200])],
    "ev/list/12271400/28237.json": [station("부평역", "인천 부평구 부평동 1", "부평동", [50])],
    "ev/list/12271400/41110.json": [station("영통", "경기 수원시 영통구 매탄동 1", "매탄동", [50], gu="영통구"), station("장안", "경기 수원시 장안구 정자동 1", "정자동", [50], gu="장안구")],
}


def ask(q, files=FILES, now=T):
    f, asked = live.Files(), []
    while True:
        try:
            return live.reply(q, f, now), asked
        except live.Missing as need:
            asked.append(need.args[0])
            f.put(need.args[0], json.dumps(files[need.args[0]]) if need.args[0] in files else "")


def say(q, **kw):
    r, _ = ask(q, **kw)
    return r and r["답"]


class Crowd(unittest.TestCase):
    def test_one_place_says_when(self):
        r, asked = ask("지금 홍대 붐벼?")
        self.assertTrue(r["답"].startswith("홍대 관광특구는 지금 크게 붐비지 않습니다(오후 3시 35분 기준)."), r["답"])
        self.assertIn("8만~8만 2,000명쯤", r["답"])
        self.assertIn("홍대입구역(2호선)은 「붐빔」", r["답"])
        self.assertIn("서울특별시", r["메모"][0])
        self.assertEqual(asked, ["seoul.json"])

    def test_later_and_when(self):
        self.assertIn("오후 6시에 많이 붐빌", say("이따 저녁 6시에 홍대 붐빌까?"))
        self.assertIn("오후 10시쯤 가장 한산할", say("강남역은 언제 한산해?"))
        self.assertIn("까지만 답할 수 있습니다", say("다음 주 토요일 홍대 붐벼?"))
        self.assertIn("지난 때", say("어제 홍대 붐볐어?"))

    def test_rank_and_compare(self):
        self.assertIn("가장 붐비는 곳은 명동 관광특구", say("지금 서울에서 제일 붐비는 곳은?"))
        self.assertIn("가장 붐비는 곳은 명동 관광특구", say("택시 하는데 지금 사람 제일 많이 몰린 데 어디야"))
        self.assertIn("가장 한산한 곳은 여의도한강공원", say("한강공원 중에 한산한 곳은?"))
        self.assertIn("홍대 관광특구가 더 붐빕니다", say("홍대랑 강남역 중에 어디가 더 붐벼?"))

    def test_nowhere_is_crowded(self):
        """새벽에 「보통」인 공원을 가장 붐비는 곳이라고 하던 것."""
        files = {"seoul.json": {"곳": [place("북서울꿈의숲", "보통", 5000), place("여의도", "여유", 54000)]}}
        a = say("지금 서울에서 제일 붐비는 곳은?", files=files)
        self.assertIn("평소보다 붐비는 곳은 없습니다", a)
        self.assertIn("사람은 여의도에 가장 많습니다", a)

    def test_board_tells_later(self):
        """첫 화면의 앞날은 서울시가 낸 예상 그대로다. 지난 때의 예상은 말하지 않고, 예상이 없으면 비운다."""
        now, p = datetime(2026, 12, 27, 16, 10), lambda *a: ["성수카페거리", "붐빔", 30000, 32000, "2026-12-27 16:00", [["2026-12-27 16:00", "붐빔", 90000, 92000], *a]]
        self.assertEqual(live._later(p(["2026-12-27 18:00", "붐빔", 34000, 36000], ["2026-12-27 19:00", "보통", 9000, 9500]), now), "성수카페거리는 오후 6시에 3만 4,000~3만 6,000명으로 가장 많을 것으로 봅니다.")
        self.assertEqual(live._later(p(["2026-12-28 01:00", "여유", 900, 1000]), now), "성수카페거리는 사람이 줄어 내일 오전 1시에는 900~1,000명쯤일 것으로 봅니다.")
        self.assertEqual(live._later(p(), now), "")
        self.assertEqual(live._flow([["", 9], ["2026-12-27 17:00", 12]], now), "오후 5시에는 붐비는 곳이 12곳으로 늘 것으로 봅니다.")
        self.assertEqual(live._flow([["", 9], ["2026-12-27 17:00", 0]], now), "오후 5시에는 붐비는 곳이 없을 것으로 봅니다.")
        self.assertIn("늘지 않을", live._flow([["", 9], ["2026-12-27 17:00", 9]], now))
        self.assertEqual(live._flow([["", 9]], now), "")

    def test_same_number_everywhere(self):
        """그래프와 첫 화면 표가 같은 수를 쓴다. 앞날은 점선이다."""
        files = live.Files()
        files.put("seoul.json", json.dumps(FILES["seoul.json"]))
        for k in ("ev/state.json", "ev/places.json", "parking.json", "library.json", "office.json", "airport.json", "bike.json", "air.json", "alert.json"):
            files.put(k, "")
        top = live.board(files, T)["서울"]["붐비는 곳"]
        self.assertEqual(ask("지금 서울에서 제일 붐비는 곳은?")[0]["그래프"][0]["값"][0]["y"], [r[2] for r in top])
        self.assertEqual(ask("지금 서울에서 제일 붐비는 곳은?")[0]["그래프"][0]["말"], [r[1] for r in top])
        many = [r[2] for r in live.board(files, T)["서울"]["사람 많은 곳"]]  # 「사람이 많은 곳」에 붐비는 단계 순서의 여덟 곳만 적어 목동과 홍대가 빠졌던 것
        self.assertEqual(many, sorted((live.mid(p) for p in FILES["seoul.json"]["곳"]), reverse=True)[:8])
        self.assertIn("지난 때에", say("크리스마스 때 명동 사람 얼마나 있었어"))
        line = ask("지금 홍대 붐벼?")[0]["그래프"][0]["값"][0]
        self.assertEqual(line["y"][0], 81000)
        self.assertTrue(line["점선"])

    def test_unknown_place_is_said(self):
        self.assertIn("재는 곳이 아니거나", say("지금 송도 붐벼?"))

    def test_other_questions_pass(self):
        for q in ("송도에 사람 얼마나 살아?", "강남구에 일하는 사람이 몇 명이야?", "오늘 전기 얼마나 쓰고 있어?", "홍대 집값 어때?", "인구가 가장 많이 늘어난 도시는?", "인천에서 카페가 제일 많은 동은?", "휴대폰 충전 어떻게 해?", "안녕"):
            self.assertIsNone(ask(q)[0], q)
            self.assertEqual(ask(q)[1], [], q)  # 이 자료와 상관없는 질문에는 아무것도 받지 않는다

    def test_old_values_are_not_called_now(self):
        self.assertIn("지금 값을 받지 못했습니다", say("지금 홍대 붐벼?", now=datetime(2026, 12, 27, 20)))
        self.assertIn("받지 못했습니다", say("지금 홍대 붐벼?", files={}))
        self.assertTrue(say("지금 홍대 붐벼?", now=datetime(2026, 12, 27, 17)).startswith("새 값이 늦게 들어오고 있어 85분 전 값으로"))


class Charge(unittest.TestCase):
    def test_dong(self):
        r, asked = ask("송도에 빈 충전기 있어?")
        self.assertTrue(r["답"].startswith("인천 연수구 송도동에는 지금 비어 있는 충전기가 2대 있습니다(오후 3시 41분 기준). 급속이 2대, 완속이 0대입니다."), r["답"])
        self.assertIn("「송도 공영주차장」(인천 연수구 송도동 1)에는 급속 2대 가운데 2대", r["답"])
        self.assertIn("문을 닫은 1곳도 뺐습니다", r["답"])
        self.assertEqual(asked[-1], "ev/list/12271400/28185.json")

    def test_gu_kind_and_ward(self):
        self.assertIn("비어 있는 급속 충전기가 없습니다", say("부평구에 빈 급속 충전기 있어?"))
        self.assertIn("경기 수원시 영통구에는 지금 비어 있는 충전기가 1대", say("영통구 빈 충전기"))
        self.assertIn("이름이 같은 곳이 여럿", say("중구에 빈 충전기 있어?"))
        self.assertIn("전국에는 지금 비어 있는 충전기가 7대", say("전국에 빈 충전기 몇 대야?"))

    def test_near_me_asks_for_a_name(self):
        """휴대폰의 위치를 쓰지 않는다."""
        r, _ = ask("근처 빈 충전기 있어?")
        self.assertFalse(r["됨"])
        self.assertIn("동네 이름을 넣어", r["답"])

    def test_list_and_state_that_do_not_match_are_not_used(self):
        files = FILES | {"ev/list/12271400/28185.json": FILES["ev/list/12271400/28185.json"][:1]}
        self.assertIn("받지 못했습니다", say("송도에 빈 충전기 있어?", files=files))

    def test_not_in_the_data(self):
        for q, want in (("충전 요금 얼마야?", "요금 자료는 없습니다"), ("수소 충전소 어디 있어?", "수소충전소 자료는 없습니다"), ("어제 송도 충전기 비었어?", "지금 상태만")):
            self.assertIn(want, say(q))


class ManyChargers(unittest.TestCase):
    def test_most_is_not_free_now(self):
        """「충전소 많은 구 어디」에 지금 빈 것을 시도로 말하던 것."""
        self.assertTrue(say("전기차 충전소 많은 구 어디").startswith("전국에서 전기차 충전기가 가장 많은 구는 인천 연수구("), say("전기차 충전소 많은 구 어디"))
        self.assertIn("지금 비어 있는", say("빈 충전기 많은 구 어디"))
        self.assertIn("가장 많은 시도는", say("충전기 많은 지역"))


class Page(unittest.TestCase):
    def test_web_asks_for_files_then_answers(self):
        web.start("")
        web.DATA.live.put("ev/state.json", "{}")
        real, live_now = web.now_kst, T
        web.now_kst = lambda: live_now
        try:
            r, asked = json.loads(web.ask("지금 홍대 붐벼?")), []
            while "받을 것" in r:
                asked.append(r["받을 것"])
                web.give(asked[-1], json.dumps(FILES.get(asked[-1])))
                r = json.loads(web.again("지금 홍대 붐벼?"))
        finally:
            web.now_kst = real
        self.assertEqual(asked, ["seoul.json"])
        self.assertTrue(r["한줄"].startswith("홍대 관광특구는 지금"))

    def test_ready_for_the_first_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            for k, v in FILES.items():
                (Path(tmp) / k).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / k).write_text(json.dumps(v), encoding="utf-8")
            out = ready.build_now(tmp, T)
        self.assertEqual(list(out["답"]), [q for q in live.LIVE_ASKS if not re.search("주차장|도서관|출국장|자전거|미세먼지|특보|자외선", q)])  # 이것들의 값은 여기 없다(test_spare.py, test_air.py, test_life.py)
        b = out["지금"]
        self.assertEqual(b["서울"]["단계"], [["붐빔", 2], ["약간 붐빔", 1], ["보통", 1], ["여유", 2]])
        self.assertEqual(b["충전기"]["합"], [7, 5, 1])
        self.assertEqual(ready.build_now("없는 폴더", T), {"만든 시각": "2026-12-27 15:50", "답": {}, "못 함": [*easy.LIVE_ASKS, "태풍 와?", "꽃가루 심해?"], "지금": {}})

    def test_base_is_the_same_as_the_page(self):
        js = (Path(__file__).parent.parent / "site" / "worker.js").read_text(encoding="utf-8")
        data = re.search(r'const DATA = "(.*?)data/";', js)[1]
        self.assertEqual(live.BASE, data + "now/")


if __name__ == "__main__":
    unittest.main()
