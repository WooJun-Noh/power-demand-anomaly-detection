"""달과 철의 전력수요 예측(part4_forecast/season.py)이 앞날을 미리 보지 않는지, 답(analyst/ask/season.py)이 물은 것에만 나서는지."""

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import season as model  # noqa: E402
from analyst.ask import season, web  # noqa: E402

TODAY = date(2027, 1, 1)


def world(seed=1):
    """추울수록, 더울수록, 평일일수록 많이 쓰는 세상."""
    r, d = np.random.default_rng(seed), pd.date_range("2014-01-01", "2026-12-31")
    warm = pd.Series(13 - 14 * np.cos(2 * np.pi * (d.dayofyear.to_numpy() - 15) / 365.25) + np.convolve(r.normal(size=len(d) + 4), np.ones(5), "valid"), d)
    day = d[d >= "2021-01-01"]
    use = 55000 + 900 * np.maximum(15 - warm[day], 0) + 1800 * np.maximum(warm[day] - 22, 0) - 9000 * (day.dayofweek >= 5) + r.normal(0, 600, len(day))
    return pd.DataFrame({"최대": use * 1.15, "평균": use}), warm


class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.y, cls.t = world()
        cls.months = list(pd.period_range("2026-01", periods=3, freq="M"))
        cls.got = model.guess(cls.y, cls.t, cls.months)

    def test_never_sees_later_days(self):
        y, t = self.y.copy(), self.t.copy()
        y[y.index >= "2026-01-01"] *= 3
        t[t.index >= "2026-01-01"] += 20
        again = model.guess(y, t, self.months)
        for m in self.months:
            for k in model.KINDS:
                np.testing.assert_allclose(again[m][k], self.got[m][k])

    def test_close_to_the_truth(self):
        for m in self.months:
            days = self.y[self.y.index.to_period("M") == m]
            self.assertLess(abs(np.median(self.got[m]["평균"]) / days["평균"].mean() - 1), .06)
            self.assertLess(abs(np.median(self.got[m]["최대"]) / days["최대"].max() - 1), .08)

    def test_season_is_never_below_its_months(self):
        top = model.whole(self.got, self.months, "최대")
        for m in self.months:
            self.assertTrue((top >= self.got[m]["최대"]).all())

    def test_known_days_are_kept(self):
        """달이 다 지났으면 실제 값 그대로다."""
        known = self.y[self.y.index.to_period("M") == self.months[0]].assign(폭=0.)
        got = model.guess(self.y, self.t, self.months[:1], known)[self.months[0]]
        self.assertAlmostEqual(float(np.median(got["최대"])), known["최대"].max(), places=3)

    def test_thin_year_is_skipped(self):
        """반이 빈 해의 값은 지난해 값으로 쓰지 않는다."""
        y = self.y.drop(self.y.index[(self.y.index >= "2026-02-05") & (self.y.index < "2026-03-01")])
        days = pd.date_range("2027-02-01", "2027-02-28")
        self.assertEqual(model.before(y, days, "최대"), self.y["최대"]["2025-02-01":"2025-02-28"].max())

    def test_spans(self):
        names = [n for n, _ in model.spans(pd.Period("2027-01"))]
        self.assertEqual(names, [f"2027-0{m}" for m in range(1, 10)] + ["2026~2027년 겨울", "2027년 여름"])


def sheet():
    rows = []
    for name, ms in model.spans(pd.Period("2027-01")):
        for k, v in (("최대", 90000.), ("평균", 70000.)):
            v += 1000 * (ms[0].month if len(ms) == 1 else 5)
            rows.append({"기간": name, "첫날": f"{ms[0].start_time:%Y-%m-%d}", "끝날": f"{ms[-1].end_time:%Y-%m-%d}", "값": k, "예측": v, "아래": v * .95, "위": v * 1.05, "지난해": None if name == "2027-02" else v / 1.02,
                         "역대 최고를 넘을 확률(%)": 5. if k == "최대" else None, "가장 높을 달(%)": "12:4 1:62 2:34" if len(ms) > 1 and k == "최대" else None})
    return {"만든 날": "2027-01-01", "역대": ["2024-08-20", 97115], "첫해": 2021, "기간": rows, "잰 것": {k: {"오차율(%) 달": 3.2, "지난 해라면(%) 달": 3.6} for k in ("최대", "평균")}}


class Answer(unittest.TestCase):
    def setUp(self):
        demand = pd.Series([80000., 87334.], pd.to_datetime(["2026-12-20 09:00", "2026-12-28 09:00"]))
        self.data = SimpleNamespace(live=SimpleNamespace(get=lambda path: sheet()), demand=demand)

    def say(self, q):
        r = season.reply(q, self.data, TODAY)
        return r and r["답"]

    def test_answers(self):
        for q, want in (("올겨울 전기 최대 얼마나 될까?", ("이번 겨울에", "95,000MW쯤", "12월 28일 9시의 87,334MW", "1월에 나올 확률이 62%", "5%로 봅니다")),
                        ("3월에 전기 얼마나 쓸까?", ("3월에는", "평균 73,000MW쯤 쓸 것으로", "지난해 3월", "2% 많습니다")),
                        ("다음 달 전기 사용량 예상", ("2월에는",)),
                        ("다음 달 전기 작년보다 많이 쓸까?", ("견주지 못합니다",)),
                        ("올여름 전력 피크 언제쯤 올까?", ("올여름에", "확률")),
                        ("역대 최고 전력수요 넘을까?", ("97,115MW(2024년 8월 20일)를 넘을 확률은 5%",)),
                        ("앞으로 석 달 전기 수요 예상", ("1월부터 3월까지", "3월에 전기를 가장 많이"))):
            said = self.say(q)
            self.assertIsNotNone(said, q)
            for w in want:
                self.assertIn(w, said, q)

    def test_leaves_other_questions(self):
        for q in ("1월 전기요금 얼마나 나올까?", "서울 2월 전기 얼마나 쓸까?", "2월에 우리집 전기 얼마나 쓸까?", "지난겨울 최대전력 얼마였어?", "올겨울 전기 최대 찍은 날 언제야?", "다음 주 전기 얼마나 쓸까?",
                  "1월 5일 전기 얼마나 쓸까?", "12월 전기 얼마나 쓸까?", "다음 달 태양광 많이 나올까?", "올겨울 추울까?", "이번 달 전기 얼마나 썼어?", "내일 전기 얼마나 쓸까?", "올겨울 전기 부족할까?", "내년 1월에 전기 얼마나 쓸까?"):
            self.assertIsNone(self.say(q), q)

    def test_honest_about_the_gain(self):
        r = season.reply("3월에 전기 얼마나 쓸까?", self.data, TODAY)
        self.assertTrue(any("크게 낫지는 않습니다" in x for x in r["줄"]))

    def test_past_dates_get_last_year(self):
        """지난 기간의 답에서 오늘보다 뒤인 날짜는 지난해의 것이다."""
        self.assertEqual(web._which_year("2026년 12월 1일~2027년 1월 1일에 가장 추웠던 날은 12월 26일입니다.", TODAY), "2026년 12월 1일~2027년 1월 1일에 가장 추웠던 날은 2026년 12월 26일입니다.")


if __name__ == "__main__":
    unittest.main()
