"""첫 화면 탭의 카드 값(analyst/cards.py): 자료가 없거나 깨져도 나머지는 나오고, 화면에 적는 말과 값이 어긋나지 않는지 본다."""

import contextlib
import io
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from analyst import cards, stage
from analyst.ask import bill, oil


class CardsTest(unittest.TestCase):
    def test_nothing_yet(self):
        with tempfile.TemporaryDirectory() as tmp:
            got = cards.build(Path(tmp), datetime(2027, 1, 5, 10))
        self.assertEqual({k for k, v in got.items() if v and k != "생활"}, {"해", "낮", "기록", "예산", "최저임금", "실수령", "전기요금"})  # 해 뜨는 때와 낮의 길이, 전기요금은 계산이고, 예산은 저장소에 있다
        self.assertEqual(got["기록"], {"전력": [], "가격": []})
        self.assertEqual((got["최저임금"]["올해"], got["최저임금"]["내년"]), ([2027, 10700, 3.7], None))
        self.assertFalse(any(got["생활"].values()))
        json.dumps(got, allow_nan=False)

    def test_record_counts_only_what_was_said_before_the_day(self):
        """하루가 시작된 뒤에 다시 낸 예측을 섞으면 실제보다 잘 맞는 것처럼 보인다."""
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "forecast").mkdir()
            pd.DataFrame({"날짜": ["2027-01-03", "2027-01-04"], "만든 시각": ["2027-01-03 00:12", "2027-01-04 09:30"], "모델": [1500.4, 300.0], "지난주 같은 시각": [2000.0, 2000.0], "전력거래소 예측": [None, 900.0], "모델 오차율(%)": [2.1, 0.4]}).to_csv(Path(tmp) / "forecast" / "scores.csv", index=False)
            self.assertEqual(cards.record(tmp), {"전력": [["2027-01-03", 1500.4, 2000.0, None, 2.1]], "가격": []})

    def test_solar_waits_for_its_day(self):
        s = {"날": {"2027-01-05": dict.fromkeys(("예상", "하루", "이레", "아래", "위", "딴것"), 1)}, "잰 것": {}, "채점": []}
        self.assertEqual(list(cards.solar(s, date(2027, 1, 5))["날"]["2027-01-05"]), ["예상", "하루", "이레", "아래", "위"])
        self.assertIsNone(cards.solar(s, date(2027, 1, 6)))  # 지난 날의 예상은 내지 않는다

    def test_solar_with_the_days_after(self):
        """모레 뒤의 예상에는 「이레」가 없다. 이것 때문에 카드가 통째로 빠지던 것."""
        near = {"예상": [1] * 24, "하루": 50, "이레": 45, "네 주": 44, "아래": 40, "위": 60}
        far = {k: v for k, v in near.items() if k != "이레"}
        got = cards.solar({"날": {"2027-01-05": near, "2027-01-06": far, "2027-01-07": far}, "잰 것": {}, "채점": []}, date(2027, 1, 5))
        self.assertEqual(list(got["날"]), ["2027-01-05"])
        self.assertEqual(got["며칠"], [[f"2027-01-0{n}", 50, 40, 60] for n in (5, 6, 7)])

    def test_coming_dust_drops_days_gone_by(self):
        s = {"날": {f"2027-01-0{n}": {"서울": [20, 10, 35, 5]} for n in (4, 5, 6)}, "빗나감": [3.8, 3.7], "만든 날": "2027-01-04"}
        self.assertEqual(list(cards.coming_dust(s, date(2027, 1, 5))["날"]), ["2027-01-05", "2027-01-06"])
        self.assertIsNone(cards.coming_dust(s, date(2027, 1, 6)))  # 멈춘 예측은 카드에 올리지 않는다

    def test_coming_ozone_drops_days_gone_by(self):
        """오존 예측을 답에서만 쓰고 첫 화면에 올리지 않던 것."""
        s = {"만든 날": "2027-01-04", "날": {"2027-01-04": {"서울": [27.0, 15, 40, 0]}, "2027-01-05": {"서울": [30.0, 18, 44, 1]}}, "빗나감": [6.0, 6.4], "달마다": {"서울": [30] * 12, "제주": [41] * 12}}
        got = cards.coming_ozone(s, date(2027, 1, 5))
        self.assertEqual((list(got["날"]), got["빗나감"], got["달마다"][0]), (["2027-01-05"], [6.0, 6.4], 36))
        self.assertIsNone(cards.coming_ozone(s, date(2027, 1, 6)))  # 멈춘 예측은 카드에 올리지 않는다

    def test_wind_keeps_the_coming_days(self):
        s = {"만든 날": "2027-01-04", "지점": ["서울", "흑산도"], "날": ["2027-01-04", "2027-01-05", "2027-01-06"], "빗나감": {"최저 체감": [1.4, 1.5]},
             "예상": {"최저 체감": [[-5.0, 1.0]] * 3, "최대 바람": [[3.0, 9.0]] * 3, "습도": [[50, 80]] * 3}}
        got = cards.wind(s, date(2027, 1, 5))
        self.assertEqual(got["날"][0], ["2027-01-05", "최저 체감", 1, ["흑산도", 9.0], {"서울": [-5.0, 3.0, 50]}])
        self.assertEqual((len(got["날"]), got["곳"], got["빗나감"]), (2, 2, {"최저 체감": 1.5}))
        self.assertIsNone(cards.wind(s, date(2027, 1, 6)))  # 멈춘 예상은 카드에 올리지 않는다

    def test_bill_card_says_what_the_answer_says(self):
        """카드의 요금은 물었을 때의 답과 같고, 여름에는 구간이 넓어진다."""
        winter, summer = cards.bills(date(2026, 12, 30)), cards.bills(date(2027, 7, 5))
        self.assertIn(f"{winter['값'][2][1]:,}원", bill.reply("이번 달 전기 300kWh 썼는데 요금 얼마야?", date(2026, 12, 30))["답"])
        self.assertEqual((winter["구간"], summer["구간"], summer["여름 구간"]), ([200, 400], [300, 450], [300, 450]))
        self.assertGreater(winter["값"][2][1], summer["값"][2][1])
        self.assertEqual((winter["지남"], summer["지남"]), (False, True))
        self.assertEqual(winter["히터"][0], 135)

    def test_mortgage_card(self):
        d = {"달": {"주택담보대출": {"202610": 4.5, "202611": 6.0}}}
        side = lambda v: {"구": [{"구": "가구"}], "84㎡(만원)": v, "거래": 500, "전세 84㎡(만원)": 10_000}  # noqa: E731
        got = cards.mortgage(d, {"인천": side(40_000), "서울": side(100_000), "만든 날": "2026-12-30"})
        self.assertEqual([r[:2] for r in got["시도"]], [["서울", 1_000_000_000], ["인천", 400_000_000]])
        self.assertAlmostEqual(got["시도"][1][2], 1_199_101, delta=2)  # 2억 원, 연 6%, 30년: 0.005/(1-1.005^-360)
        self.assertEqual((got["금리"], got["때"]), (6.0, "2026년 11월"))

    def test_one_broken_file_leaves_the_rest(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ask").mkdir()
            (Path(tmp) / "ask" / "open.json").write_text(json.dumps({"환율": {"날": {"2027-01-04": {}}}, "인구동향": people()}), encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()) as said:
                got = cards.build(Path(tmp), datetime(2027, 1, 5, 10))
        self.assertIsNone(got["생활"]["환율"])
        self.assertIn("::warning::첫 화면 카드를 만들지 못함: 환율", said.getvalue())
        self.assertEqual(got["생활"]["출생"]["전국"], [330, 10.0])

    def test_births_compare_the_same_months(self):
        got = cards.born(people())
        self.assertEqual([got["해"], got["달"], got["출산율"]], [2026, 3, [2025, .8]])  # 지난해 4월 뒤는 넣지 않는다
        self.assertEqual(got["시도"], [["서울", 330, 10.0]])

    def test_past_birth_forecasts_are_named_by_the_month_they_end(self):
        """2025년 10월에 낸 예상은 2026년 10월까지의 것이다. 한 해 이르게 적던 것."""
        s = {"기준": "2026-10", "끝": "2027-10", "폭": {"전국": 7.9}, "잰 달": 120, "지난 예측": [["2025-10", 3.2, 12.8]], "곳": {"전국": {"앞으로 열두 달": 290104, "예상(%)": 2.1, "지난 열두 달": 284068}}}
        got = cards.coming(s)
        self.assertEqual([got["지난 예측"], got["끝"]], [[["2026년 10월", 3.2, 12.8]], "2027년 10월"])
        months = {f"{y}{m:02d}": 100 for y in (2025, 2026) for m in range(1, 13)}
        self.assertEqual(stage.births({"출생아": {"전국": months}}, s)["지난"], [["2026-10", 3.2, 12.8]])

    def test_fuel_takes_whole_days_only(self):
        hours = pd.date_range("2026-12-01", "2026-12-28 09:00", freq="h")
        g = pd.DataFrame(0.0, index=hours, columns=["원자력", "유연탄", "국내탄", "가스", "태양광", "신재생", "수력", "유류", "양수"])
        g["원자력"], g["유연탄"] = 60.0, 40.0
        got = cards.fuel(g)
        self.assertEqual(got["날"], "2026-12-27")
        self.assertEqual(got["비중"][:2], [["원자력", 60.0, 60.0], ["석탄", 40.0, 40.0]])
        self.assertNotIn("양수", dict((r[0], r[1]) for r in got["비중"]))

    def test_highway_stations_are_told_by_name(self):
        for name in ("대보건설㈜이천(하남)주유소/충전소", "대보건설(주) 성남(구리방향)주유소", "대보유통㈜ 청통(대구)주유소/충전소"):
            self.assertTrue(oil.on_highway(name, ""), name)
        for name in ("(주)우양네트웍스 하마정주유소", "㈜신우 홍성지점", "신우(주)주유소", "(유)미래이앤에스", "대보3주유소"):
            self.assertFalse(oil.on_highway(name, ""), name)

    def test_colleges_wait_until_almost_all_are_in(self):
        self.assertIsNone(cards.jobs({"해": 2025, "학교": {str(n): {} for n in range(10)}, "값": {"취업률": {str(n): {} for n in range(8)}}}))

    def test_sunrise_is_the_same_as_the_answer(self):
        got = cards.sunrise(date(2026, 12, 29))
        self.assertEqual(list(got), ["2026-12-29", "2026-12-30", "2026-12-31"])
        self.assertEqual(got["2026-12-30"][0][:3], ["서울", "오전 7시 46분", "오후 5시 22분"])


def people():
    months = {f"2025{m:02d}": 100 for m in range(1, 13)} | {f"2026{m:02d}": 110 for m in range(1, 4)}
    return {"달": {"출생아": {"전국": months, "서울": months}}, "해": {"합계출산율": {"전국": {"2024": .75, "2025": .8}}}}


if __name__ == "__main__":
    unittest.main()
