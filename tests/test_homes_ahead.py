"""석 달 뒤 집값 예측(part6_ahead/homes.py)과 그 답(analyst/ask/homes_ahead.py). 값은 지어냈다."""

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst.ask import homes_ahead, live, web  # noqa: E402
from part6_ahead import homes  # noqa: E402
from tests.test_ask_page import TODAY, full, money  # noqa: E402

LAST = pd.Period("2026-11", "M")
CODES = [11110, 11140, 28125, 28155, 41111, 41113]


def deals(kind, rise=.01, seed=0):
    """시군구마다 집 40채가 다달이 팔린다. 값은 한 달에 rise씩(로그) 오르고 집마다 비싼 정도가 다르다."""
    r, months = np.random.default_rng(seed), pd.period_range("2006-01", LAST, freq="M")
    rows = []
    for c in CODES:
        level = 10 + r.normal(0, .5, 40)
        t = np.repeat(np.arange(len(months)), 40)
        won = np.exp(np.tile(level, len(months)) + rise * t + r.normal(0, .02, len(t)))
        rows.append(pd.DataFrame({"code": str(c), "unit": [f"{c}|동|1|가{i}|84" for i in np.tile(np.arange(40), len(months))], "won": won, "month": months[t], "contract": "신규"}))
    return pd.concat(rows, ignore_index=True)


class Panel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = homes.panel(deals("sale"), deals("rent", .005, 1), LAST)

    def test_change_is_between_the_same_homes(self):
        row = self.p.loc[(11110, LAST)]
        self.assertAlmostEqual(row["sale3"], .03, delta=.01)
        self.assertAlmostEqual(row["sale12"], .12, delta=.01)
        self.assertAlmostEqual(row["rent12"], .06, delta=.01)
        self.assertEqual((row["sale3_n"], row["거래"]), (40, 40))

    def test_new_expensive_homes_do_not_look_like_a_rise(self):
        s = deals("sale", 0)
        new = s[(s["month"] == LAST) & (s["code"] == "11110")].assign(won=lambda d: d["won"] * 5, unit=lambda d: d["unit"] + "새집")
        p = homes.panel(pd.concat([s, new], ignore_index=True), deals("rent", 0, 1), LAST)
        self.assertAlmostEqual(p.loc[(11110, LAST), "sale3"], 0, delta=.01)

    def test_prediction_does_not_see_later_months(self):
        """기준 달 뒤의 거래가 달라져도 그달의 예측은 같다."""
        day = pd.Period("2025-06", "M")
        got = []
        for change in (0, 1):
            s = deals("sale", .002)
            s.loc[s["month"] > day, "won"] *= 1 + change
            p = homes.panel(s, deals("rent", .001, 1), LAST)
            got.append(homes.predict(homes.hints(p), *homes.answers(p), day, LAST - 1))
        pd.testing.assert_frame_equal(*got)
        self.assertEqual(list(got[0].columns), [homes.MIX, homes.TREES, homes.LINE, homes.AGAIN, homes.SAME])

    def test_unreported_months_wait(self):
        """달이 끝나고 보름이 지나야 기준 달이 된다."""
        self.assertEqual(str(homes.base_month(date(2026, 12, 14))), "2026-10")
        self.assertEqual(str(homes.base_month(date(2026, 12, 15))), "2026-11")
        self.assertEqual(str(homes.base_month(date(2027, 1, 2))), "2026-11")

    def test_run_keeps_old_guesses_and_scores_them(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(homes, "FIRST", pd.Period("2026-05", "M")), mock.patch.object(homes, "ENOUGH", 5):
            folder, day = Path(tmp), date(2026, 12, 29)
            way, base, guess, real = homes.run(self.p, day, folder)
            self.assertEqual((way, str(base), len(list(folder.glob("20*.csv")))), (homes.MIX, "2026-11", 7))
            self.assertAlmostEqual(guess[homes.AGAIN].mean(), 2.4, delta=.2)  # 3%를 견준 집 수(40채)만큼만 믿어 당긴 값
            scores = homes.learn.load_scores(folder)
            self.assertEqual(f"{scores.index[-1]:%Y-%m}", "2026-07")  # 10월까지만 다 신고됐다
            before = (folder / "2026-06-01.csv").read_text()
            homes.run(self.p * 2, day, folder)
            self.assertEqual(before, (folder / "2026-06-01.csv").read_text())
            self.assertEqual(json.loads((folder / "state.json").read_text())["되짚음"], "2026-10-01")
            s = homes.sheet(self.p, folder, way, base, guess, real, datetime(2026, 12, 29))
            self.assertEqual((s["기준"], s["끝"], s["잰 달"]), ("2026-11", "2027-02", 3))
            self.assertEqual(set(s["시도"]), {"서울", "인천", "경기"})
            json.dumps(s, allow_nan=False)


SHEET = {"출처": "국토교통부", "기준": "2026-11", "끝": "2027-02", "잰 달": 120, "폭": {"구": 4.7, "시도": 4.8}, "시도": {"인천": [.5, .6]},
         "구": {"인천": {"서해구": [-1.2, .1], "연수구": [6.0, 1.6]}}, "지난 예측": [{"기준": "2026-07", "인천": [.4, .7]}]}


class Answer(unittest.TestCase):
    def ask(self, q, sheet=SHEET):
        d = full()
        d.money, d.live = money(), live.Files()
        d.live.put(homes_ahead.SHEET, json.dumps(sheet) if sheet else "")
        return web.reply(q, d, TODAY)

    def test_says_the_guess_and_how_far_off_it_can_be(self):
        r = self.ask("인천 집값 앞으로 오를까?")
        self.assertIn("앞으로 석 달 동안 0.5%쯤 오를 것으로", r["한줄"])
        for want in ("9~11월에 팔린 값과 12월~2027년 2월에", "4.8%p 안", "방향도 틀릴 수", "사거나 팔라는 뜻이 아닙니다"):
            self.assertIn(want, r["답"])
        self.assertIn("2026년 8~10월", " ".join(r["줄"]))
        self.assertIn("1.2%쯤 내릴", self.ask("서해구 집값 전망")["한줄"])
        self.assertIn("석 달보다 먼 앞날", self.ask("인천 집값 내년에 오를까?")["답"])
        self.assertNotIn("방향도", self.ask("연수구 집값 오를까?")["답"])  # 틀리는 폭보다 크게 오를 때

    def test_two_places_and_no_ranking(self):
        self.assertIn("연수구는 6.0%쯤 오르고, 서해구는 1.2%쯤 내릴 것으로", self.ask("연수구랑 서해구 집값 전망")["한줄"])
        self.assertIn("순위를 매기지 않습니다", self.ask("인천에서 앞으로 집값 제일 많이 오를 구는?")["답"])

    def test_other_questions_stay_with_the_past(self):
        for q in ("인천 집 사도 돼?", "인천 전세 오를까?", "인천 집값 요즘 어때?", "서울 집값 오를까?", "부평구 집값 오를까?"):
            self.assertNotIn("예상합니다", self.ask(q)["답"], q)
        self.assertIn("앞으로 오를지", self.ask("인천 집값 오를까?", None)["답"])  # 못 받았으면 지난 기록으로

    def test_waits_for_the_file(self):
        d = full()
        d.money, d.live = money(), live.Files()
        with self.assertRaises(live.Missing):
            web.reply("인천 집값 오를까?", d, TODAY)

    def test_months(self):
        self.assertEqual([homes_ahead.months(m) for m in ("2026-03", "2026-11", "2027-02", "2027-01")], ["1~3월", "9~11월", "12월~2027년 2월", "11월~2027년 1월"])
        self.assertEqual([homes_ahead._span(m) for m in ("2026-07", "2026-10", "2026-12")], ["2026년 8~10월", "2026년 11월~2027년 1월", "2027년 1~3월"])


if __name__ == "__main__":
    unittest.main()
