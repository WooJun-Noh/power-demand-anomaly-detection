"""집값 · 주식 질문: 알맞은 답을 고르는지, 앞날 · 종목 · 없는 지역을 거르는지."""

import json
import sys
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst.ask import web  # noqa: E402
from analyst.ask.__main__ import answer  # noqa: E402
from tests.test_ask import fake_data  # noqa: E402

MONTHS = [str(p) for p in pd.period_range("2015-01", "2026-12", freq="M")]


def money():
    def gu(name, y1):
        return {"구": name, "1년 거래": 1000, "㎡당(만원)": 500, "3달(%)": 0.5, "1년(%)": y1, "3년(%)": 3.0, "5년(%)": -4.0,
                "10년(%)": None, "전세 1년(%)": 2.0, "전세가율(%)": 70.0, "지수": {m: 90 + i / 15 for i, m in enumerate(MONTHS)}}

    def dong(g, name, y1):
        return {"구": g, "동": name, "거래": 300, "㎡당(만원)": 600, "84㎡(만원)": 52300, "1년(%)": y1, "3년(%)": None, "전세가율(%)": 66.0}

    def bought(rate, win):
        return {"해": 4, "굴린 이자": rate, "견준 수": 5000, "산 분기 수": 40, "처음": "2012Q1", "끝": "2022Q4", "산 쪽이 나은 비율(%)": win,
                "산 쪽이 나은 분기(%)": 50.0, "차이 가운데(%)": 1.0, "나쁜 10%": -20.0, "좋은 10%": 40.0, "분기별": {"2012Q1": 5.0, "2012Q2": -1.0}}
    idx = {"날": "2026-12-24", "종가": 4000.5, "하루(%)": 0.3, "1달(%)": 1.0, "3달(%)": 2.0, "1년(%)": 30.0, "3년(%)": 50.0, "올해(%)": 28.0,
           "1년 최고": 4200.0, "최고에서(%)": -4.7, "1년 최저": 3000.0, "하루 흔들림(%)": 1.2, "달마다": {m: 2000.0 for m in MONTHS},
           "규칙": {"처음": "2021-02", "끝": "2026-11", "사서 들고 있기": {"한 해(%)": 5.0, "옮긴 횟수": 1}, "열 달 평균": {"한 해(%)": 4.0, "옮긴 횟수": 9}}}
    seoul = {"지역": "서울", "처음": "2006-01", "마지막 거래": "2026-12-23", "3달(%)": 1.0, "1년(%)": 9.0, "5년(%)": 10.0,
             "지수": {m: 95.0 for m in MONTHS}, "구": [gu("강남구", 8.0), gu("중구", 3.0)], "동": [dong("강남구", "대치동", 7.0)], "샀으면": [], "이어짐": None}
    return {"nation": {"인천": {"지역": "인천", "처음": "2006-01", "마지막 거래": "2026-12-24", "3달(%)": 0.4, "1년(%)": 1.2, "5년(%)": -3.0,
                       "지수": {m: 95.0 for m in MONTHS}, "구": [gu("연수구", 4.0), gu("서해구", -1.0)],
                       "동": [dong("서해구", "청라동", -0.5), dong("서해구", "가좌동", 1.0), dong("연수구", "송도동", 5.0)],
                       "샀으면": [bought(0.03, 55.0), bought(0.05, 44.0)],
                       "이어짐": {"분기 수": 50, "상관 평균": -0.1, "상관이 양인 분기(%)": 40, "많이 오른 동의 다음 2년(%)": 3.0,
                               "모든 동의 다음 2년(%)": 5.0, "분기별": [{"분기": "2015Q1", "상관": 0.2}]}},
                       "서울": seoul},
            "market": {"지수": {"코스피": idx, "코스닥": idx, "코스피 200": idx}}}


class MoneyAskTest(unittest.TestCase):
    def setUp(self):
        self.d = fake_data()
        self.d.money = money()

    def ask(self, q):
        r = web.reply(q, self.d, date(2026, 12, 26))
        json.dumps(r, allow_nan=False)
        for g in r.get("그래프", []):
            self.assertTrue(all(len(s["y"]) == len(g["x"]) for s in g["값"]), q)
        return r

    def test_index_since_the_end_of_last_year(self):
        """「작년 말보다」에 작년 한 해 동안 오른 만큼을 답하던 것."""
        for q in ("코스피 작년 말보다 얼마나 올랐어", "코스피 지난해 연말 대비 얼마나 올랐어"):
            self.assertIn("올해 들어 28.0% 올랐습니다", self.ask(q)["답"], q)

    def test_picks_the_right_answer(self):
        for q, want in (("인천 집값 요즘 어때?", "인천 아파트 집값"), ("청라동 아파트 얼마야?", "서해구 청라동"), ("청라 집값", "서해구 청라동"),
                        ("서울 집값", "서울 아파트"), ("강남 아파트 얼마나 올랐어?", "강남구 아파트"), ("대치동 집값", "강남구 대치동"),
                        ("연수구 전세가율은?", "연수구 아파트"), ("어느 구가 많이 올랐어 집값", "인천 구별"), ("어느 동 집값이 많이 올랐어?", "동별"),
                        ("집을 샀으면 전세보다 나았어?", "샀을 때와 전세로"), ("많이 오른 동 집값이 계속 올라?", "계속 올랐는지"),
                        ("코스피 요즘 어때?", "코스피 흐름"), ("코스닥 1년 동안 얼마나 올랐어?", "코스닥 흐름"),
                        ("주식 사고팔면 돈 벌 수 있어?", "사고팔 때와"), ("내가 돈을 벌 수 있어?", "사고팔 때와")):
            r = self.ask(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["읽은 뜻"], q)

    def test_deposit_over_years_it_does_not_have(self):
        """「강남구 전세 5년 동안 얼마나 올랐어」에 말없이 1년의 변화로 답하던 것."""
        said = "전세의 변화는 1년 사이의 것만 계산해 두어 그 값으로 답합니다."
        for q, want in (("강남구 전세 5년 동안 얼마나 올랐어?", True), ("강남구 전세 1년 동안 얼마나 올랐어?", False), ("강남구 전세 얼마야?", False)):
            self.assertEqual(said in self.ask(q)["답"], want, q)
        self.assertNotIn("「지난」", self.ask("지난 5년 동안 집값 제일 많이 오른 구")["답"])

    def test_never_predicts_or_picks(self):
        for q in ("인천 집값 내년에 오를까?", "어디 아파트 사야 해?", "청라동 아파트 사도 돼?", "코스피 내년 전망은?", "지금 주식 사도 될까?"):
            self.assertTrue(self.ask(q)["답"].startswith("앞으로 오를지"), q)
        for q in ("주식 종목 추천해줘", "부산 집값은?", "수원동 집값은?"):
            self.assertFalse(self.ask(q)["됨"], q)

    def test_power_questions_are_untouched(self):
        self.assertIn("요약", self.ask("2025년 3월 전력수요 요약")["읽은 뜻"])
        self.assertFalse(self.ask("우리 아파트 전기 사용량은?")["됨"])

    def test_without_data_says_so(self):
        self.d.money = {}
        self.assertFalse(self.ask("인천 집값")["됨"])
        self.assertFalse(self.ask("코스피")["됨"])

    def test_command_line_and_coverage(self):
        text, plan = answer("청라동 집값", self.d, date(2026, 12, 26))
        self.assertIn("5억 2,300만 원", text)
        self.assertIn("국토교통부", text)
        self.assertIn("아파트 실거래가(인천 · 서울", self.d.coverage_text())


if __name__ == "__main__":
    unittest.main()
