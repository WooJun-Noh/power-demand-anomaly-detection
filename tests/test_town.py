"""동네의 인구 · 가게 · 일자리: 비공개 표에서 정한 것만 나가는지, 바뀐 동을 제대로 잇는지, 물은 대로 답하는지. 값은 지어냈다."""

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyst import today
from analyst.ask import town, web
from places import open as opened, tables
from tests.test_ask_page import TODAY, full

DONGS = [  # (동 코드, 시도, 시군구, 동, 지금 인구, 1년 전 코드, 1년 전 인구, 가게, 일자리)
    ("28185820", "인천광역시", "연수구", "송도1동", 30000, "28185820", 29000, 300, 9000),
    ("28185830", "인천광역시", "연수구", "송도2동", 40000, "28185830", 39000, 400, 1000),
    ("28185840", "인천광역시", "연수구", "송도3동", 50000, "28185840", 48000, 100, 2000),
    ("28275510", "인천광역시", "서해구", "청라1동", 20000, "28260510", 20100, 200, 500),  # 구가 바뀌며 코드도 바뀜
    ("28237510", "인천광역시", "부평구", "부평1동", 30000, "28237510", 31000, 500, 700),
    ("28237520", "인천광역시", "부평구", "은행동", 9000, "28237520", 9000, 50, 70),
    ("47111510", "경상북도", "포항시 남구", "송도동", 8000, "47111510", 9000, 90, 100),
    ("47111250", "경상북도", "포항시 남구", "구룡포읍", 5000, "47111250", 5000, 70, 100),
    ("47111255", "경상북도", "포항시 남구", "구룡포읍앞바다출장소", 1000, "47111255", 1000, 0, 10),
    ("41220670", "경기도", "평택시", "고덕1동", 31000, "41220660", 60000, 0, 0),  # 고덕동이 둘로 나뉨
    ("41220680", "경기도", "평택시", "고덕2동", 32000, None, 0, 0, 400),
    ("41220510", "경기도", "평택시", "중앙동", 20000, "41220510", 19000, 210, 800),
    ("11740550", "서울특별시", "강동구", "고덕1동", 25000, "11740550", 26000, 150, 900),
    ("11110600", "서울특별시", "종로구", "중앙동", 15000, "11110600", 15000, 250, 5000),
    ("11680640", "서울특별시", "강남구", "역삼1동", 24000, "11680640", 24000, 110, 8000),
    ("27170510", "대구광역시", "서구", "내당동", 12000, "27170510", 12500, 80, 600),
    ("36110510", "세종특별자치시", "", "한솔동", 18000, "36110510", 18500, 120, 300),
]


def person(code, sido, gu, name, n):
    row = {"dong": code, "sido": sido, "sigungu": gu, "name": name, "total": n, "male": n // 2, "female": n - n // 2}
    for s in "mf":
        row |= {f"{s}_{a}": 0 for a in tables.AGES}
    return row | {"m_40대": n // 2, "f_40대": n - n // 2 - n // 10, "f_70대": n // 10}


def fake(root):
    root = Path(root)
    for f in ("population", "stores", "work"):
        (root / f).mkdir(parents=True)
    old = pd.DataFrame([person(d[5], d[1], {"28260510": "서구"}.get(d[5], d[2]), "고덕동" if d[5] == "41220660" else d[3], d[6]) for d in DONGS if d[5]])
    now = pd.DataFrame([person(*d[:5]) for d in DONGS])
    for ym, t in (("2025-11", old), ("2026-09", old), ("2026-10", now), ("2026-11", now)):
        t.to_csv(root / "population" / f"{ym}.csv.gz", index=False)
    shops = [(d[0], b, i, m, d[7] if m == "비알코올" else 0) for d in DONGS for i, (b, m) in enumerate([(opened.BIG[k % 10], m) for k, m in enumerate(opened.MID)]) if d[7] or m == "한식"]
    shops += [("41220660", "음식", 0, "비알코올", 777)]
    pd.DataFrame([(*x, 11, 22) for x in shops], columns=["dong", "big", "mid_code", "mid", "stores", "listed_new", "listed_gone"]).to_csv(root / "stores" / "2026-09.csv.gz", index=False)
    pd.DataFrame([(d[0], 3, d[8], 123456789, 5, 6) for d in DONGS], columns=["dong", "workplaces", "members", "pension_won", "joined", "left"]).to_csv(root / "work" / "2026-11.csv.gz", index=False)
    return opened.build(root)


class TownTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:
            cls.raw = json.loads(json.dumps(fake(d), allow_nan=False))
        cls.data = full()
        cls.data.town = town.Town(cls.raw)

    def answer(self, q):
        return web.reply(q, self.data, TODAY)

    def test_only_agreed_columns_go_out(self):
        """나가는 것은 인구 · 가게 수 · 일자리 수뿐이다. 칸을 더하려면 먼저 물을 것 [우준 결정 2026-12-27]."""
        self.assertEqual(self.raw["칸"], ["인구", "남자", *opened.OLD, "앞인구", "가게", *opened.BIG, *opened.MID, "일자리"])
        self.assertEqual(set(self.raw), {"달", "시군구", "칸", "못견줌", "동"})
        self.assertNotIn("123456789", json.dumps(self.raw))

    def test_totals_are_kept(self):
        t = self.data.town.t
        self.assertEqual((t["인구"].sum(), t["앞인구"].sum()), (sum(d[4] for d in DONGS), sum(d[6] for d in DONGS)))
        self.assertEqual((t["가게"].sum(), t["일자리"].sum()), (sum(d[7] for d in DONGS) + 777, sum(d[8] for d in DONGS)))

    def test_moved_dong_is_followed_and_split_dong_is_not_compared(self):
        self.assertIn("1년 전보다 100명(0.5%) 줄었습니다", self.answer("청라1동 인구")["답"])
        self.assertIn("1년 전과는 비교하지 못합니다", self.answer("평택 고덕1동 인구")["답"])
        self.assertIn("1년 전보다 4,000명(5.1%) 늘었습니다", self.answer("평택시 인구")["답"])
        self.assertFalse(self.answer("평택 고덕1동 가게 몇 개야")["됨"])  # 가게 자료에는 아직 고덕동 하나로 있다
        self.assertIn("987곳", self.answer("평택시 카페 몇 개야")["답"])

    def test_renamed_kind_stops(self):
        with tempfile.TemporaryDirectory() as d:
            fake(d)
            f = Path(d) / "stores" / "2026-09.csv.gz"
            t = pd.read_csv(f)
            t[t["mid"] != "비알코올"].to_csv(f, index=False)
            with self.assertRaises(ValueError):
                opened.build(d)

    def test_place(self):
        for q, want in (("송도에 사람 얼마나 살아?", "인천 연수구 송도1~3동에는 120,000명이 삽니다"), ("포항 송도동 인구", "경북 포항시 남구 송도동에는 8,000명"),
                        ("인천 연수구 송도3동 인구", "송도3동에는 50,000명"), ("구룡포읍 인구", "6,000명"), ("세종 인구", "세종에는 18,000명"), ("우리나라 인구 몇 명이야", "전국에는"),
                        ("중앙동 인구", "이름이 같은 곳이 2곳"), ("중앙동에 미용실 몇 개야?", "이름이 같은 곳이 2곳"), ("송도에 카페 몇 개야?", "카페가 800곳"), ("연수구에 일하는 사람 몇 명?", "12,000명"), ("작년 송도 인구", "116,000명이 살았습니다"),
                        ("부평 은행동 인구", "은행동에는 9,000명"), ("송도에 노인 얼마나 살아?", "60세 이상은 12,000명")):
            r = self.answer(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)
        self.assertIn("포항시 남구 송도동에도", self.answer("송도 인구")["알림"])
        self.assertEqual(self.answer("송도3동 인구")["알림"], "")

    def test_order_and_pairs(self):
        for q, want in (("인천에서 카페가 제일 많은 동은?", "부평구 부평1동(500곳)"), ("인천에서 인구 제일 적은 구는?", "서해구(20,000명)"), ("인구가 가장 많이 늘어난 도시는?", "평택시(4,000명 늘어남)"), ("인구 제일 많이 준 도시", "줄어듦)"),
                        ("일자리 제일 많은 동네", "연수구 송도1동(9,000명)"), ("사람 많이 사는 곳", "송도3동(50,000명)"), ("부평구랑 연수구 인구 비교", "인천 연수구에 사람이 더 많이"),
                        ("인천에서 부평구랑 연수구 중 카페 어디가 많아?", "인천 연수구에 카페가 더 많습니다"), ("송도 어떤 동네야?", "120,000명이 살고, 가게가 800곳")):
            r = self.answer(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)

    def test_only_gu_when_asked_for_gu(self):
        """「구」만 물으면 시를 섞지 않는다. 이 시험 자료에는 군이 없다."""
        r = self.answer("인구가 제일 많은 구는?")
        self.assertIn("사람이 가장 많이 사는 구는 인천 연수구(120,000명)", r["답"])
        self.assertNotIn("평택시", r["답"])
        self.assertIn("평택시", self.answer("인구가 제일 많은 시군구는?")["답"])

    def test_grew_and_did_not_shrink(self):
        a = self.answer("인천에서 인구 늘어난 구 어디야")["답"]
        self.assertIn("1년 사이 인구가 가장 많이 늘어난 구는 연수구(4,000명 늘어남)", a)
        for q in ("인천에서 인구 줄지 않은 구 어디 있어", "인천에서 인구 안 줄어든 구"):
            self.assertIn("1년 사이 인구가 줄지 않은 구는 3곳 가운데 1곳입니다. 가장 많이 늘어난 곳은 연수구", self.answer(q)["답"], q)
        self.assertIn("늘지 않은 구는 3곳 가운데 2곳입니다. 가장 많이 준 곳은 부평구", self.answer("인천에서 인구 늘지 않은 구")["답"])
        self.assertIn("1,000명(2.5%) 줄었습니다", self.answer("부평구 인구 줄지 않았어?")["답"])

    def test_more_than_a_number(self):
        self.assertTrue(self.answer("평택시 인구 5만 넘어?")["한줄"].endswith("평택시 인구는 5만 명이 넘습니다."))
        self.assertTrue(self.answer("평택시 인구 100만 넘어?")["한줄"].endswith("평택시 인구는 100만 명을 넘지 않습니다."))
        a = self.answer("인구 3만 넘는 동네 어디야")
        self.assertIn("인구가 3만 명을 넘는 동네는 모두", a["한줄"])
        self.assertIn("송도3동(50,000명)", a["답"])
        self.assertNotIn("중앙동", a["답"])  # 2만 명
        self.assertRegex(self.answer("서울에서 인구 500만 넘는 동 있어?")["한줄"], "서울에 인구가 500만 명을 넘는 .+ 없습니다")
        self.assertNotIn("넘", self.answer("평택시 60세 이상 몇 명이야")["답"])

    def test_says_what_it_does_not_know(self):
        for q, want in (("마곡동 인구", "「마곡동」은 찾지 못했습니다"), ("카페 폐업 많은 동네", "답하지 않습니다"), ("송도동에 카페가 몇 개 망했어?", "답하지 않습니다"), ("송도 유동인구", "지나다니는 사람 수는 없습니다"), ("우리 동네 인구", "어느 동네인지"),
                        ("스타벅스 많은 동네", "브랜드별 수는 없습니다"), ("인천 서구 인구", "서해구와 검단구")):
            r = self.answer(q)
            self.assertFalse(r["됨"], q)
            self.assertIn(want, r["답"], q)
        self.assertIn("늘었는지 줄었는지는 이 자료로 알 수 없어", self.answer("송도 카페 늘었어?")["알림"])
        self.assertIn("실제 일자리는 이보다 많습니다", self.answer("연수구 직장인 수")["답"])

    def test_leaves_other_questions_alone(self):
        for q in ("오늘 전기 얼마나 쓰고 있어?", "어제 날씨 어땠어?", "인천 집값 요즘 어때?", "코스피 요즘 어때?", "사람들이 전기 많이 쓰는 시간", "제일 추운 동네는?", "안녕", "비싼 동네 어디야"):
            self.assertIsNone(town.reply(q, self.data.town), q)

    def test_no_data(self):
        self.assertFalse(town.reply("송도 인구", None)["됨"])

    def test_first_screen(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(today.towns(d))
            (Path(d) / "ask").mkdir()
            (Path(d) / "ask" / "places.json").write_text(json.dumps(self.raw), encoding="utf-8")
            got = today.towns(d)
        self.assertEqual((got["늘어난"][0], got["가게"][0], got["일자리"][0]), (["경기 평택시", 4000], ["경기 평택시", 987], ["인천 연수구", 12000]))
        self.assertEqual(got["도시"][0], ["인천", 179000])


if __name__ == "__main__":
    unittest.main()
