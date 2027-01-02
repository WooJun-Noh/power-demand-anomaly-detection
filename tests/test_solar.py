"""내일 태양광 예측: 앞날을 미리 보지 않는지, 예측을 고치지 않는지, 화면의 답이 자료와 맞는지."""

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import solar_ahead  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402

try:
    import sklearn  # noqa: F401

    import solar
except ImportError:
    solar = None


@unittest.skipIf(solar is None, "scikit-learn이 없음")
class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.day, cls.weather = pd.Timestamp("2026-06-10"), solar.load_weather()["2026-01-01":"2026-06-10"]
        cls.real = solar.load_real()["2026-01-01":"2026-06-12"]

    def test_does_not_see_yesterday_or_later(self):
        """전날과 그 뒤의 발전량이 있든 없든 예측이 같다."""
        full = solar.predict(solar.make_table(self.real, self.weather, "2026-06-12"), self.day)
        cut = solar.predict(solar.make_table(self.real[:"2026-06-08"], self.weather, self.day), self.day)
        # 배우는 줄은 전날(6월 9일)까지 들어갈 수 있으므로 힌트만 견준다
        a, b = (solar.inputs(solar.make_table(r, self.weather, self.day)).loc["2026-06-10"] for r in (self.real, self.real[:"2026-06-08"]))
        pd.testing.assert_frame_equal(a, b)
        self.assertEqual(len(full), len(cut))
        r = self.real["2026-06-10"]
        self.assertLess((cut["모델"] - r).abs().mean(), (cut["최근 이레 평균"] - r).abs().mean() * 3)

    def test_alike_days(self):
        """닮은 날 모델은 그날과 그 뒤의 발전량을 보지 않고, 힌트가 빈 날에는 빈 값을 낸다."""
        t = solar.make_table(self.real, self.weather, self.day)
        old, new = solar.whole_days(t[t.index < self.day]), t[t.index >= self.day]
        got = solar.alike_days(old, new)
        np.testing.assert_allclose(got, solar.alike_days(old, new.assign(정답=9e4)))
        self.assertTrue(np.isfinite(got).all())
        self.assertTrue(np.isnan(solar.alike_days(old, new.assign(기온=np.nan))).all())
        self.assertEqual(set(pd.read_csv(solar.ALIKE, index_col=0).index) - {"곧은 몫", "닮은 폭", "흔들림"}, {g for g, _ in solar.GROUPS})

    def test_run_keeps_old_and_scores(self):
        with tempfile.TemporaryDirectory() as d:
            store, keep = Path(d), (solar.load_real, solar.load_weather)
            solar.load_real, solar.load_weather = lambda s=None: self.real, lambda new=None: self.weather
            days = pd.date_range(self.day + pd.Timedelta(days=1), periods=5)
            keep_far, solar.far_days = solar.far_days, lambda run: self.weather.tail(5).set_axis(days)
            try:
                solar.run(store, self.day, pd.Timestamp("2026-06-09 22:30"))
                p = store / "solar_forecast" / "2026-06-10.csv"
                old = p.read_bytes()
                solar.run(store, self.day, pd.Timestamp("2026-06-10 03:00"))
                self.assertEqual(p.read_bytes(), old)
            finally:
                solar.load_real, solar.load_weather, solar.far_days = *keep, keep_far
            s = json.loads((store / "ask" / "solar.json").read_text(encoding="utf-8"))
            g = pd.read_csv(p, index_col="시각", parse_dates=True)
            self.assertEqual(len(g), 24)
            self.assertEqual(g["모델"].iloc[0], 0)
            self.assertEqual(s["채점"]["날 수"], 1)
            first = s["날"]["2026-06-10"]
            self.assertTrue(all(lo <= round(v, -1) + 10 and v <= hi + 10 for lo, v, hi in zip(first["시각 아래"], first["예상"], first["시각 위"], strict=True)))
            self.assertEqual([v.get("며칠 뒤") for v in s["날"].values()], [None, 2, 3, 4, 5, 6])
            self.assertEqual(len(pd.read_csv(store / "solar_forecast" / "far_scores.csv")), 2)  # 발전량이 있는 6월 11 · 12일
            self.assertAlmostEqual(s["채점"]["모델"], (g["모델"] - self.real["2026-06-10"].fillna(0)).abs().mean(), delta=1)

    def test_hour_limits(self):
        """시각마다의 범위는 예상을 품고, 해가 없으면 0이며, 모델들의 답이 갈릴수록 넓다."""
        at = pd.date_range("2026-06-10", periods=24, freq="h")
        sun = np.clip(np.sin((np.arange(24) - 5) / 15 * np.pi), 0, None) * 5000
        g = pd.DataFrame({k: sun for k in ("모델", "나무", "신경망", "닮은 날", solar.BASE, "네 주")}, at)
        w = pd.read_csv(solar.HOURS, index_col="무엇")
        near, apart = solar.hour_limits(g, w), solar.hour_limits(g.assign(**{"닮은 날": sun * .7, "신경망": sun * 1.2}), w)
        for each in (near, apart):
            self.assertTrue((each["아래"].between(0, g["모델"]) & (each["위"] >= g["모델"])).all())
            self.assertEqual(each[sun <= 0].abs().sum().sum(), 0)
        self.assertGreater((apart["위"] - apart["아래"])[at[12]], (near["위"] - near["아래"])[at[12]])
        self.assertTrue(np.isfinite(solar.hour_limits(g.assign(**{"닮은 날": np.nan}), w)).all().all())

    def test_sun_of_six_hours_is_split(self):
        f = np.array([10, 40, 100, 150, 80, 50.])[:, None]
        self.assertEqual(solar.split(f)[:, 0].tolist(), [10, 70, 100, 200, 80, 20])
        self.assertEqual(solar.climb(np.array([0, 1, 3, 3, 4, 4.])[:, None] * 10800)[:, 0].tolist(), [0, 1, 2, 0, 1, 0])

    def test_the_ai_forecast_takes_half(self):
        """AI 예보는 여섯 시간의 합만 바꾸고 그 안의 모양은 남긴다. 그것이 빈 날은 세 예보로 낸 것 그대로다."""
        mean = np.array([100, 300, 400, 400, 200, 0.])[:, None]
        got = solar.lean(mean, np.array([[400.], [np.nan], [50]]), [1, 1, 1])[:, 0]
        self.assertEqual(got.tolist(), [150, 450, 400, 400, 150, 0])
        self.assertEqual(solar.calm(np.array([0, 2, 5, 5.])[:, None] * 21600)[:, 0].tolist(), [2, 3, 0])
        w = self.weather.tail(3).copy()
        w.loc[w.index[0], solar.SMART] = np.nan
        t, n = solar.with_ai(w), len(solar.SMART)
        self.assertEqual(list(t), solar.COLUMNS)
        self.assertTrue((t.iloc[0] == w.iloc[0][solar.COLUMNS]).all())
        self.assertEqual(t.iloc[1, :n].tolist(), w.iloc[1][solar.SMART].tolist())
        self.assertTrue((t.iloc[1, n:] == w.iloc[1][solar.COLUMNS[n:]]).all())


class Answer(unittest.TestCase):
    def setUp(self):
        day = lambda k: {"예상": [0] * 8 + [k, 3 * k, 5 * k, 6 * k, 7 * k, 6 * k, 5 * k, 3 * k, k] + [0] * 7, "하루": 37 * k, "아래": 27 * k, "위": 47 * k, "이레": 18500, "예보 수": 3, "만든 시각": "2026-12-28 22:30"}  # noqa: E731
        self.sheet = {"날": {"2026-12-29": day(500), "2026-12-30": day(1000)}, "잰 것": {"날 수": 530.0, "오차": 172.0, "비례 오차": 204.0, "하루 빗나감": 11.6, "이레 빗나감": 50.0}, "채점": {"날 수": 0}}
        self.data = SimpleNamespace(live=Files())
        self.data.live.put("ask/solar.json", json.dumps(self.sheet))

    def ask(self, q):
        return solar_ahead.reply(q, self.data, date(2026, 12, 29))

    def test_answers(self):
        for q, want in (("내일 태양광 많이 나올까?", "내일(12월 30일) 태양광은 하루 37,000MWh쯤"), ("내일 태양광 많이 나올까?", "보다 100% 많습니다"), ("내일 몇 시에 태양광이 제일 많아?", "12시에서 13시 사이에 평균 7,000MW"),
                        ("오늘 태양광 얼마나 나올까", "오늘(12월 29일)"), ("오늘 태양광 얼마나 나올까", "과 비슷합니다"), ("모레 태양광은 어떨까?", "말씀하신 날의 태양광 예상은 아직 없습니다. 내일(12월 30일)"),
                        ("태양광 예측 잘 맞아?", "평균 12% 빗나갔습니다"), ("태양광 예측 잘 맞아?", "이제 쌓이기 시작")):
            r = self.ask(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)

    def test_against_another_day(self):
        """「오늘 태양광 어제보다 많이 나올까」에 지난 이틀을 견주어 답하던 것."""
        self.assertTrue(self.ask("내일 태양광 오늘보다 많이 나올까")["답"].startswith("내일 태양광은 오늘보다 많이 나올 것으로 예상합니다. 내일 예상은 하루 37,000MWh쯤이고, 오늘 예상은 18,500MWh입니다. 내일이 100% 많습니다."))
        gen = lambda last, mw: pd.DataFrame({"태양광": [float(mw)] * 48}, index=pd.date_range(end=f"{last} 23:00", periods=48, freq="h"))  # noqa: E731
        q = "오늘 태양광 어제보다 많이 나올까"
        for last, mw, want in (("2026-12-28", 1000, "오늘 태양광은 어제보다 적게 나올 것으로 예상합니다. 오늘 예상은 하루 18,500MWh쯤이고, 어제 24,000MWh가 나왔습니다. 오늘이 23% 적습니다."), ("2026-12-28", 760, "오늘 태양광은 어제와 비슷하게"),
                               ("2026-12-27", 300, "오늘 태양광은 12월 27일보다 많이")):
            self.data.gen = gen(last, mw)
            self.assertTrue(self.ask(q)["답"].startswith(want), self.ask(q)["답"])
        self.assertIn("2.6배입니다. 어제 발전량은 아직 들어오지 않아 12월 27일과 비교했습니다.", self.ask(q)["답"])

    def test_hours(self):
        d = self.sheet["날"]["2026-12-30"]
        d |= {"시각 아래": [v * 7 // 10 for v in d["예상"]], "시각 위": [v * 13 // 10 for v in d["예상"]]}
        self.data.live.put("ask/solar.json", json.dumps(self.sheet))
        for q, want in (("내일 낮 12시 태양광 몇 MW야?", "12시에서 13시 사이의 태양광은 평균 7,000MW쯤"), ("내일 낮 12시 태양광 몇 MW야?", "열에 아홉은 4,900~9,100MW"), ("내일 오후 3시 태양광 예상", "15시에서 16시 사이의 태양광은 평균 3,000MW쯤"),
                        ("내일 밤 9시 태양광 나와?", "거의 나오지 않을"), ("내일 오전 태양광 얼마나 나올까", "오전(5~12시) 태양광은 15,000MWh쯤"), ("내일 오전 태양광 얼마나 나올까", "41%입니다")):
            self.assertIn(want, self.ask(q)["답"], q)
        self.assertNotIn("열에 아홉", self.ask("오늘 낮 12시 태양광 예상")["답"])  # 시각마다의 범위가 아직 없던 날

    def test_days_ahead(self):
        for k in range(2, 7):
            d = {**self.sheet["날"]["2026-12-30"], "네 주": 20000, "며칠 뒤": k, "빗나감": 14.5, "하루": 10000 * k}
            d.pop("이레")
            self.sheet["날"][str(date(2026, 12, 29) + timedelta(days=k))] = d
        self.data.live.put("ask/solar.json", json.dumps(self.sheet))
        for q, want in (("모레 태양광은?", "모레(12월 31일) 태양광은 하루 20,000MWh쯤"), ("모레 태양광은?", "최근 네 주 평균(20,000MWh)과 비슷"), ("목요일 태양광 많이 나올까?", "목요일(12월 31일)"), ("엿새 뒤 태양광 예상", "엿새 뒤(1월 4일)"),
                        ("이번 주말 태양광 많이 나올까?", "1월 2일(토)부터 1월 3일(일)까지"), ("이번 주 태양광 예상", "12월 30일(수)부터 1월 4일(월)까지"), ("다음 달 태양광 예상", "엿새 뒤까지만"), ("내일 태양광 많이 나올까?", "내일(12월 30일)"), ("오늘 태양광 얼마나 나올까", "오늘(12월 29일)")):
            r = self.ask(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)

    def test_before_tonight(self):
        del self.sheet["날"]["2026-12-30"]
        self.data.live.put("ask/solar.json", json.dumps(self.sheet))
        self.assertIn("밤 10시가 지나면 나옵니다. 먼저 오늘 것", self.ask("내일 태양광 많이 나올까?")["답"])
        self.data.live.put("ask/solar.json", json.dumps(self.sheet | {"날": {"2026-12-20": self.sheet["날"]["2026-12-29"]}}))
        self.assertFalse(self.ask("내일 태양광 많이 나올까?")["됨"])

    def test_leaves_others_alone(self):
        for q in ("어제 태양광 얼마나 나왔어?", "태양광 해마다 늘고 있어?", "내일 태양광 때문에 가격 내려갈까?", "내일 비 와?", "작년과 올해 태양광 비교", "오늘 태양광 비중", "태양광 주가 전망", "태양광이 제일 많이 나오는 달"):
            self.assertIsNone(self.ask(q), q)

    def test_asks_for_the_file(self):
        with self.assertRaises(Missing):
            solar_ahead.reply("내일 태양광 많이 나올까?", SimpleNamespace(live=Files()), date(2026, 12, 29))


if __name__ == "__main__":
    unittest.main()
