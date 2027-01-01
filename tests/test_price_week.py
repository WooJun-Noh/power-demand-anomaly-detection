"""모레부터 엿새 뒤까지의 도매가격 예측(part4_forecast/price_week.py)이 앞날을 미리 보지 않는지, 답(analyst/ask/price_week.py)이 물은 날만 말하는지."""

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import pretrained  # noqa: E402
import price_week as model  # noqa: E402
from analyst.ask import price_week  # noqa: E402

TODAY = date(2027, 1, 1)


def world(seed=1):
    """평일 낮이 비싼 세상."""
    r, d = np.random.default_rng(seed), pd.date_range("2025-06-01", "2026-12-31", name="날짜")
    v = 100 + np.cumsum(r.normal(size=len(d)))[:, None] * .5 + 20 * np.sin(np.arange(24) / 24 * 2 * np.pi)[None] - 25 * (d.dayofweek >= 5)[:, None] + r.normal(0, 3, (len(d), 24))
    return pd.DataFrame(v, d, range(24))


class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p, cls.day = world(), pd.Timestamp("2026-12-10")
        cls.got = model.forecast(cls.p, cls.day, None)

    def test_five_days_after_tomorrow(self):
        self.assertEqual((self.got.index[0], len(self.got)), (self.day + pd.Timedelta(days=1), 5 * 24))
        self.assertEqual(sorted(self.got["며칠 뒤"].unique()), list(model.LEADS))

    def test_never_sees_later_prices(self):
        p = self.p.copy()
        p[p.index >= self.day] *= 5
        pd.testing.assert_frame_equal(model.forecast(p, self.day, None), self.got)

    def test_table_knows_only_lead_days_before(self):
        """가격을 바꾼 날부터 lead일 안의 힌트는 그대로다."""
        for lead in model.LEADS:
            p, cut = self.p.copy(), pd.Timestamp("2026-11-20")
            p[p.index >= cut] += 500
            a, b = (model.table(x, lead).drop(columns="가격").loc[cut:cut + pd.Timedelta(days=lead - 1)] for x in (self.p, p))
            pd.testing.assert_frame_equal(a, b)

    def test_better_than_last_week(self):
        real = pd.Series(self.p.to_numpy().ravel(), pd.date_range(self.p.index[0], periods=self.p.size, freq="h")).reindex(self.got.index)
        self.assertLess((self.got["모델"] - real).abs().mean(), 8)
        mean = self.got.groupby("며칠 뒤")[["모델", "평균 아래", "평균 위"]].mean()
        self.assertTrue(((mean["평균 아래"] < mean["모델"]) & (mean["모델"] < mean["평균 위"])).all())

    def test_half_of_the_big_model(self):
        big = pd.Series(200., self.got.index)
        np.testing.assert_allclose(model.forecast(self.p, self.day, big)["모델"], (self.got["모델"] + 200) / 2, atol=.02)

    def test_needs_todays_price(self):
        with self.assertRaises(SystemExit):
            model.forecast(self.p[self.p.index < "2026-12-09"], self.day, None)

    def test_pretrained_week_is_counted_from_today(self):
        real = pretrained.ask
        pretrained.ask = lambda inputs, ahead, folder: [np.arange(ahead, dtype=float)[None] for _ in inputs]
        try:
            w = pretrained.week(pd.Series(1., pd.date_range("2026-12-01", "2026-12-09 23:00", freq="h")), [self.day], Path("."))
        finally:
            pretrained.ask = real
        last = w.iloc[-1]
        self.assertEqual((len(w), last["며칠 뒤"], last["날짜"], last["큰 모델"]), (144, 6, self.day + pd.Timedelta(days=5), 143))


def sheet():
    days = {}
    for k in range(1, 7):
        d = TODAY + timedelta(days=k)
        days[f"{d}"] = {"평균": 100. + k, "시각": [90. + k + h for h in range(24)]} | ({"아래": 90. + k, "위": 110. + k} if k > 1 else {})
    return {"만든 시각": "2027-01-01 09:05", "이레": 120., "날": days, "잰 것": {f"{k}": {"오차": 9., "지난주라면": 11., "비슷한 날이라면": 10.} for k in range(2, 7)}, "채점": {"날 수": 0}}


class Answer(unittest.TestCase):
    def say(self, q, got=None):
        r = price_week.reply(q, SimpleNamespace(live=SimpleNamespace(get=lambda path: got or sheet())), TODAY)
        return r and r["답"]

    def test_days(self):
        for q, want in (("모레 도매가격 얼마야?", ("1월 3일(일)", "평균 102원", "18원 쌉니다", "92~112원")),
                        ("다음 주 월요일 도매가격 얼마?", ("1월 4일(월)",)),
                        ("글피 SMP 몇 원?", ("1월 4일(월)",)),
                        ("1월 5일 전력 도매가격 예상", ("1월 5일(화)",)),
                        ("이번 주말 도매가격 쌀까?", ("1월 2일(토)부터 1월 3일(일)까지",)),
                        ("다음 주 전력가격 오를까?", ("1월 7일(목)까지만 예측해", "1월 4일(월)부터 1월 7일(목)까지")),
                        ("엿새 뒤까지 도매가격 추이", ("1월 2일(토)부터 1월 7일(목)까지",)),
                        ("1월 20일 도매가격 예상", ("엿새 뒤까지만 예측합니다",)),
                        ("모레 오후 2시 도매가격", ("1월 3일(일) 14시에서 15시 사이의 도매가격(SMP)은 106원", "하루로는 평균 102원")),
                        ("모레 밤 12시 도매가격", ("1월 3일(일) 23시에서 24시",)),
                        ("모레 도매가격 내일보다 쌀까?", ("내일의 예측(101원)",))):
            said = self.say(q)
            self.assertIsNotNone(said, q)
            for w in want:
                self.assertIn(w, said, q)

    def test_leaves_other_questions(self):
        for q in ("내일 도매가격 얼마야?", "지난주 도매가격 얼마였어?", "이번 주 도매가격 언제 제일 싸?", "모레 전기 얼마나 쓸까?", "모레 태양광 때문에 도매가격 떨어질까?", "도매가격 다음 달 오를까?", "모레 전기요금 얼마야?", "오늘 SMP 얼마?", "모레 사과 도매가격 얼마야?", "금요일이 토요일보다 도매가격 비싸?"):
            self.assertIsNone(self.say(q), q)

    def test_old_sheet_is_not_used(self):
        """받은 예상이 모두 지난 날이면 나서지 않는다."""
        old = sheet() | {"날": {"2026-12-30": {"평균": 100., "시각": [100.] * 24}}}
        self.assertIsNone(self.say("모레 도매가격 얼마야?", old))

    def test_tomorrow_before_the_hourly_forecast(self):
        """시각마다의 내일 예측이 나오기 전에는 엿새치 예측으로 답한다. 첫 화면 카드에는 값이 있는데 답은 없다고 하던 것."""
        def said(q, last):
            model = pd.DataFrame({"예측": [1.]}, index=pd.DatetimeIndex([f"{last}"]))
            r = price_week.reply(q, SimpleNamespace(live=SimpleNamespace(get=lambda path: sheet()), price_model=model), TODAY)
            return r and r["답"]
        self.assertIn("1월 2일(토)의 도매가격(SMP)은 평균 101원/kWh쯤", said("내일 도매가격 얼마야?", TODAY))
        self.assertIn("1월 2일(토)의 도매가격(SMP)은 23시에", said("내일 도매가격 몇 시에 제일 비싸?", TODAY))
        self.assertIsNone(said("내일 도매가격 얼마야?", TODAY + timedelta(days=1)))


if __name__ == "__main__":
    unittest.main()
