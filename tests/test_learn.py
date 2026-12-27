"""스스로 배우기(learn.py · learn_ways.py): 우연에 속아 방법을 바꾸지 않는지, 나빠지면 되돌리는지, 미래 값을 안 보는지."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part4_forecast"))

import learn  # noqa: E402
import learn_ways  # noqa: E402

N = 200
DAYS = pd.date_range("2027-01-01", periods=N, name="날짜")


def scores(gain, seed=0):
    """「지금」의 오차와, 날마다 gain(비율)만큼 작은 「새것」의 오차. 둘 다 날마다 크게 오르내린다."""
    r = np.random.default_rng(seed)
    base = 1200 * np.exp(r.normal(0, .4, N))
    return pd.DataFrame({"지금": base, "새것": base * (1 - np.asarray(gain)) + r.normal(0, 60, N)}, index=DAYS)


class Learn(unittest.TestCase):
    def test_swaps_when_clearly_better(self):
        used, state = learn.replay(scores(np.full(N, .1)), "지금")
        self.assertEqual(state["지금"], "새것")
        self.assertGreaterEqual((used == "지금").sum(), learn.MIN_DAYS)  # 채점한 날이 모자랄 때는 안 바꾼다

    def test_two_lucky_days_do_not_swap(self):
        g = np.zeros(N)
        g[[50, 51]] = .95
        self.assertEqual(learn.replay(scores(g), "지금")[1]["기록"], [])

    def test_small_or_no_gain_does_not_swap(self):
        for g in (0, .003, -.1):
            self.assertEqual(learn.replay(scores(np.full(N, g)), "지금")[1]["기록"], [])

    def test_rolls_back_when_worse_after_swap(self):
        g = np.full(N, .1)
        g[80:] = -.15
        used, state = learn.replay(scores(g), "지금")
        self.assertEqual([r["일"] for r in state["기록"]], ["바꿈", "되돌림"])
        self.assertEqual(state["지금"], "지금")
        self.assertLess((used == "새것").to_numpy().nonzero()[0][-1], 80 + 60)

    def test_does_not_see_the_day_itself(self):
        s = scores(np.full(N, .1))
        a = learn.step(s, learn.start("지금"), DAYS[90])
        s.loc[DAYS[90]:, "새것"] = 1e9
        self.assertEqual(a, learn.step(s, learn.start("지금"), DAYS[90]))

    def test_state_survives_missing_method(self):
        """코드에서 없앤 방법을 쓰고 있었어도 멈추지 않는다."""
        self.assertEqual(learn.step(scores(np.zeros(N)), learn.start("없어진 방법"), DAYS[-1])["지금"], "없어진 방법")

    def test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "learn" / "수요"
            self.assertEqual(learn.turn(folder, pd.Series(dtype=float, index=pd.DatetimeIndex([])), 20, "2027-01-01", "가"), "가")
            t = pd.date_range("2027-01-01", periods=24, freq="h")
            pd.DataFrame({"가": 110.0, "나": 95.0}, index=t).to_csv(folder / "2027-01-01.csv", index_label="시각")
            learn_ways.note(folder, DAYS[0], 100)
            learn_ways.note(folder, DAYS[1], 124)
            learn.turn(folder, pd.Series(100.0, index=t), 20, "2027-01-02", "가")
            got = learn.summary(tmp, "2027-01-02")["수요"]
            self.assertEqual((got["지금"], got["잰 날"], got["배움"]["시간"], got["배움"]["앞"]), ("가", 1, 124, 100))
            self.assertEqual([(r["방법"], r["지금 오차"], r["오차"], r["까닭"]) for r in got["겨루기"]], [("나", 10, 5, "날이 모자람")])

    def test_shift_needs_a_week_and_weights_recent(self):
        e = pd.DataFrame({"가": [0.0] * 10 + [1.0] * 5}, index=DAYS[:15])
        self.assertEqual(learn_ways.shift(e[:6], 5, 1), 0.0)
        self.assertGreater(learn_ways.shift(e, 5, 1)["가"], 1 / 3)

    def test_recent_error_ignores_the_day_and_later(self):
        with tempfile.TemporaryDirectory() as tmp:
            for d in DAYS[:3]:
                pd.DataFrame({"가": 100.0}, index=pd.date_range(d, periods=24, freq="h")).to_csv(Path(tmp) / f"{d:%Y-%m-%d}.csv", index_label="시각")
            real = pd.Series(110.0, index=pd.date_range(DAYS[0], periods=72, freq="h"))
            e = learn_ways.recent_error(Path(tmp), "가", DAYS[2], real)
            self.assertEqual(list(e.index), list(DAYS[:2]))
            self.assertTrue(np.allclose(e["하루"], .1))
            self.assertEqual(learn_ways.level(e), 0.0)  # 이레가 안 되면 고치지 않는다

    def test_temperature_starts_with_past_three_weeks(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "learn" / "기온"
            learn_ways.begin_temp(folder)
            plain = pd.concat({pd.Timestamp(f.stem): pd.read_csv(f, index_col=0)["그대로"] for f in folder.glob("20*.csv")})
            more = learn_ways.temp_shift(folder, "2026-12-28", plain + 1)  # 모든 지점에서 1도씩 낮게 예상했다면
            self.assertEqual(len(more), 97)
            self.assertTrue(np.allclose(more, .65))
            self.assertEqual(learn.turn(folder, plain + 1, 50, "2026-12-28", "그대로"), learn_ways.LAST)
            self.assertEqual(learn.summary(tmp, "2026-12-28")["기온"]["되짚은 날"], 21)

    def test_each_fix_uses_its_own_errors(self):
        """「신경망만 쓰고 고치기」는 신경망의 지난 오차로, 「고치기」는 두 모델 평균의 지난 오차로 고친다."""
        with tempfile.TemporaryDirectory() as tmp:
            for d in DAYS[:8]:
                t = pd.date_range(d, periods=24, freq="h", name="시각")
                pd.DataFrame({"두 모델 평균": 100.0, learn_ways.NET: 80.0}, index=t).to_csv(Path(tmp) / f"{d:%Y-%m-%d}.csv")
            real = pd.Series(100.0, pd.date_range(DAYS[0], periods=24 * 8, freq="h"))
            e = learn_ways.demand_errors(Path(tmp), DAYS[8], real)
        self.assertAlmostEqual(learn_ways.level(e[learn_ways.LAST]), 0)
        self.assertAlmostEqual(learn_ways.level(e[learn_ways.NET_LAST]), .125)  # 25% 낮았으니 그 절반만 올린다

    def test_demand_starts_with_past_months(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "learn" / "수요"
            learn.save_state(folder, learn.start(learn_ways.LAST))
            mine = folder / "2026-12-26.csv"
            mine.write_text("시각,두 모델 평균\n2026-12-26 00:00:00,1\n", encoding="utf-8")
            learn_ways.begin_demand(folder)
            self.assertEqual(len(list(folder.glob("20*.csv"))), learn.WINDOW)
            self.assertIn(",1\n", mine.read_text(encoding="utf-8"))  # 미리 내 둔 예측은 덮지 않음
            self.assertEqual(learn.load_state(folder, "")["되짚음"], "2026-12-26")
            self.assertEqual(learn.load_state(folder, "")["지금"], learn_ways.DEMAND_FIRST)
            for f in folder.glob("20*.csv"):
                f.unlink()
            learn_ways.begin_demand(folder)
            self.assertFalse(list(folder.glob("20*.csv")))  # 한 번만 넣음

    def test_temperature_far_days_get_half(self):
        plain = pd.DataFrame({"서울": 0.0}, index=DAYS[:7])
        got = learn_ways.temp(plain, learn_ways.LAST, pd.Series({"서울": 2.0}))
        self.assertEqual(got["서울"].tolist(), [2.0] * 4 + [1.0] * 3)
        pd.testing.assert_frame_equal(learn_ways.temp(plain, "그대로", pd.Series({"서울": 2.0})), plain)


if __name__ == "__main__":
    unittest.main()
