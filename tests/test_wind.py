"""바람 · 습도 · 체감온도 예측(part4_forecast/wind_damp.py)의 셈과, 화면의 답(analyst/ask/wind.py)이 자료와 맞는지."""

import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import wind, wind_hours  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402

try:
    import wind_damp as model
    import wind_hours as hourly
except ImportError:  # eccodes가 없는 곳
    model = None


@unittest.skipIf(model is None, "예보를 읽는 도구가 없음")
class Predict(unittest.TestCase):
    def forecast(self, run, speed=3.0, damp=60.0, ai=None):
        x = np.zeros((1, 7, 8, 3, len(model.GRID)), "f4")
        x[:, :, :, 0], x[:, :, :, 2] = speed, damp
        places = list(model.sky_mix.rain_cells())
        on = pd.MultiIndex.from_tuples([(a, s, run + pd.Timedelta(days=a)) for a in range(1, 8) for s in places], names=["며칠 뒤", "지점", "날짜"])
        x = {"미국": x, "평균": x}
        if ai is not None:
            x[model.SMART] = np.broadcast_to(np.array([speed, 0, ai], "f4")[None, None, None, :, None], x["미국"].shape)
        return model.hints(x, pd.DatetimeIndex([run]), pd.DataFrame({"최저": -5.0, "최고": 5.0, "비": 10.0}, index=on))

    def test_feels_like_matches_official_table(self):
        """기상청 표: 영하 5°C에 초속 5m면 영하 11°C쯤, 33°C에 습도 70%면 35°C쯤."""
        t = pd.Series([-5.0, 15.0, 5.0])
        got = model.chill(t, pd.Series([5.0, 5.0, 1.0]))
        self.assertAlmostEqual(got[0], -11.2, delta=.3)
        self.assertEqual(got[1:].tolist(), [15.0, 5.0])  # 따뜻하거나 바람이 거의 없으면 기온 그대로
        self.assertAlmostEqual(model.muggy(pd.Series([33.0]), pd.Series([70.0]))[0], 35, delta=.8)

    def test_wind_field_is_near_the_ground(self):
        line = "1:0:d=2026122906:UGRD:10 mb:9 hour fcst:"
        self.assertFalse(any(k in line for k in model.FIELDS))

    def test_prediction_follows_forecast(self):
        run, fit = pd.Timestamp("2026-01-10"), model.load_fit()
        calm, storm = (model.apply(self.forecast(run, v), fit) for v in (2.0, 9.0))
        self.assertEqual(len(calm), 7 * 97)
        self.assertGreater((storm["최대 바람"] - calm["최대 바람"]).xs(1, level=0).median(), 2)
        self.assertLess((storm["최저 체감"] - calm["최저 체감"]).xs(1, level=0).median(), 0)
        self.assertTrue((storm["최저 체감"] <= -5).all())
        self.assertTrue(calm["최고 체감"].isna().all())  # 겨울에는 내지 않는다
        self.assertTrue((calm["최저 습도"] <= calm["습도"]).all())

    def test_ai_forecast(self):
        """AI 예보가 습하다고 하면 더 습하게 낸다. 여섯 시간마다의 값은 세 시간마다로 곧게 잇는다."""
        run, fit = pd.Timestamp("2026-01-10"), model.load_fit(model.FIT_AI)
        dry, wet = (model.apply(self.forecast(run, ai=v), fit) for v in (35.0, 85.0))
        self.assertFalse(dry[["최대 바람", "습도", "최저 습도", "최저 체감"]].isna().any(axis=None))
        self.assertGreater((wet["습도"] - dry["습도"]).median(), 8)
        self.assertFalse([c for c in model.load_fit() if c.startswith(model.SMART)])  # AI 예보를 못 받은 날의 계수
        t = np.arange(30.0)[None, :, None] * np.ones((1, 1, len(model.GRID)))
        x = model.three_hours(t * 0 + 290, t * 0 + 290, t, -t)
        self.assertEqual(x.shape, (1, 7, 8, 3, len(model.GRID)))
        self.assertEqual(x[0, 0, :, 0, 0].tolist(), [.5, 1, 1.5, 2, 2.5, 3, 3.5, 4])  # 12시간 뒤(밤 9시)가 0, 18시간 뒤(새벽 3시)가 1
        self.assertEqual((x[0, 1, 0, 0, 0], x[0, 6, 7, 1, 0]), (4.5, -28))
        self.assertTrue((x[:, :, :, 2] == 100).all())

    def test_width_follows_the_place_and_the_day(self):
        """바람이 평소보다 센 날과 두 예보가 갈린 날에 넓고, 지점마다 다르다."""
        run, fit = pd.Timestamp("2026-01-10"), model.load_fit()
        got = {}
        for v in (2.0, 9.0):
            t = self.forecast(run, v)
            got[v] = model.widths(model.apply(t, fit), t)
        self.assertFalse(got[2.0].isna().any(axis=None))
        self.assertTrue((got[9.0]["최대 바람 폭"] > got[2.0]["최대 바람 폭"]).mean() > .9)
        self.assertGreater(got[2.0].xs(7, level=0)["습도 폭"].median(), got[2.0].xs(1, level=0)["습도 폭"].median())
        self.assertGreater(got[2.0].xs(1, level=0)["최대 바람 폭"].nunique(), 50)

    def test_every_three_hours(self):
        """센 바람의 예보에는 센 바람을, 습한 예보에는 높은 습도를 시각마다 낸다. 화면이 읽는 표에는 체감온도까지 담긴다."""
        run, got = pd.Timestamp("2026-01-10"), {}
        for v, damp in ((2.0, 40.0), (9.0, 90.0)):
            x = np.zeros((1, 7, 8, 3, len(model.GRID)), "f4")
            x[:, :, :, 0], x[:, :, :, 2] = v, damp
            got[v] = hourly.predict({"미국": x, "평균": x}, run, None)
            self.assertEqual(hourly.predict({"미국": x, "평균": x, model.SMART: x}, run, None).shape, got[v].shape)
        calm, storm = got[2.0], got[9.0]
        self.assertEqual(calm.shape, (7 * 97, 8 * 4))
        self.assertFalse(calm.isna().any(axis=None))
        for h in hourly.AT:
            self.assertGreater((storm[f"바람 {h}시"] - calm[f"바람 {h}시"]).xs(pd.Timestamp("2026-01-11"), level=0).median(), 1)
        self.assertGreater((storm["습도 15시"] - calm["습도 15시"]).median(), 10)
        self.assertTrue((storm["습도 0시"] <= 100).all() and (calm["바람 3시 폭"] > 0).all())
        sheet = hourly.sheet(storm, pd.DataFrame(-5.0, index=storm.index, columns=[f"{h}시" for h in hourly.AT]), run + pd.Timedelta(days=1))
        self.assertEqual((len(sheet["바람"]), len(sheet["바람"][0]), len(sheet["바람"][0][0])), (7, 8, 97))
        self.assertLess(max(sheet["체감"][0][5]), -5)
        self.assertNotIn("체감", hourly.sheet(storm, pd.DataFrame(index=storm.index), run))  # 시각마다의 기온이 없는 날


class Answer(unittest.TestCase):
    def setUp(self):
        places = ["서울", "부산", "대관령", "제주"]
        days, past = [f"2026-12-{d}" for d in (30, 31)] + [f"2027-01-0{d}" for d in range(1, 6)], ["2026-12-28", "2026-12-29"]
        rows = {"최대 바람": [3.0, 6.0, 9.5, 14.2], "습도": [45, 60, 80, 70], "최저 습도": [30, 40, 60, 55], "최저 체감": [-8.0, 1.0, -15.0, 3.0], "최고 체감": [None] * 4}
        shift = lambda v, i: [None if x is None else x + i for x in v]  # noqa: E731
        self.sheet = {"만든 날": days[0], "지점": places, "날": days, "예상": {k: [shift(v, i) for i in range(7)] for k, v in rows.items()}, "지난 날": past, "실제": {k: [v, v] for k, v in rows.items()},
                      "빗나감": {k: [1.0] * 7 for k in rows}, "폭": {k: [2.0] * 7 for k in rows}}
        self.data = SimpleNamespace(live=Files(), sky=pd.DataFrame(), town=None, spot_years=[])
        self.data.live.put(wind.SHEET, json.dumps(self.sheet))

    def ask(self, q):
        return wind.reply(q, self.data, date(2026, 12, 30))

    def test_answers(self):
        for q, want in (("내일 서울 바람 세?", "4.0m/s로 예상합니다. 기상청이 쓰는 말로 바람이 약간 강합니다."), ("내일 바람 제일 센 곳은?", "가장 셀 곳은 제주(15.2m/s)로 예상"), ("내일 바람 세?", "4곳 가운데 2곳입니다"),
                        ("오늘 서울 습도", "평균 습도는 45%로 예상합니다. 습도는 건조한 편입니다. 하루 가운데 가장 낮을 때는 30%쯤입니다."), ("내일 서울 체감온도", "-7.0°C로 예상"), ("내일 서울 바람 불고 추워?", "가장 센 바람은 4.0m/s쯤입니다."),
                        ("어제 부산 바람 많이 불었어?", "2026-12-29 부산의 가장 센 바람은 6.0m/s였습니다."), ("12월 28일 서울 습도", "2026-12-28 서울의 평균 습도는 45%였습니다."), ("내일 서울이랑 부산 중에 어디가 더 건조해?", "서울이 더 낮습니다"),
                        ("주말에 서울 바람 세?", "바람이 가장 셀 날은 2027-01-03(7.0m/s)"), ("내일 바람 안 부는 곳", "가장 약할 곳은 서울(4.0m/s)로 예상")):
            with self.subTest(q):
                self.assertIn(want, self.ask(q)["답"])

    def test_says_the_range_of_one_place(self):
        self.assertNotIn("열에 아홉 번꼴", self.ask("내일 서울 바람 세?")["답"])  # 폭이 없던 예전 파일
        self.sheet["그날 폭"] = {"최대 바람": [[1.0, 1.5, 2.5, 3.0]] * 7, "습도": [[9, 9, 9, 40]] * 7}
        self.data.live.put(wind.SHEET, json.dumps(self.sheet))
        r = self.ask("내일 서울 바람 세?")
        self.assertIn("열에 아홉 번꼴로 3.0m/s에서 5.0m/s 사이에 듭니다.", r["답"])
        self.assertNotIn("열에 아홉은", r["메모"][-1])  # 전국을 통틀은 폭을 함께 말하지 않는다
        self.assertIn("31%에서 100% 사이에 듭니다. 하루 가운데", self.ask("내일 제주 습도")["답"])
        self.assertIn("열에 아홉은 2.0°C", self.ask("내일 서울 체감온도")["메모"][-1])

    def test_which_day(self):
        """「이번 주 체감온도 제일 낮은 날」에 날을 말하지 않고, 「낮은」을 한낮으로 읽던 것."""
        got = self.ask("이번 주 체감온도 제일 낮은 날 언제야")["답"]
        self.assertTrue(got.startswith("2026-12-30~2027-01-03 전국에서 체감온도가 가장 낮을 날은 2026-12-30("), got)
        self.assertIn("그날 체감온도가 가장 낮을 곳은 대관령(-15.0°C)입니다.", got)
        self.assertIn("바람이 가장 셀 날은 2027-01-03(", self.ask("이번 주말 바람 제일 센 날")["답"])
        self.data.live.put(wind_hours.SHEET, "")  # 시각마다의 예상을 아직 받지 못한 날
        self.assertTrue(self.ask("내일 아침 출근할 때 서울 체감온도")["답"].startswith("체감온도는 시각마다의 예상이 아직 없어 하루 전체로 답합니다."))

    def test_hours_of_a_day(self):
        places, n = self.sheet["지점"], range(7)
        blow = [[1.0 + h * .5 + k for k in range(4)] for h in range(8)]  # 21시에 가장 세고 제주가 가장 세다
        cold = [[-10.0 + h + k for k in range(4)] for h in range(8)]
        self.data.live.put(wind_hours.SHEET, json.dumps({"만든 날": "2026-12-30", "지점": places, "날": self.sheet["날"], "시각": list(range(0, 24, 3)), "바람": [blow] * 7, "바람 폭": [[[1.0] * 4] * 8] * 7,
                           "습도": [[[40 + 5 * h] * 4 for h in range(8)]] * 7, "습도 폭": [[[10] * 4] * 8] * 7, "체감": [cold] * 7, "빗나감": {k: [1.0] * 7 for k in ("바람", "습도", "추위", "더위")}}))
        for q, want in (("내일 저녁 서울 바람 세?", "내일 저녁(18시) 서울의 바람은 4.0m/s쯤"), ("내일 저녁 서울 바람 세?", "3.0m/s에서 5.0m/s 사이에 듭니다."), ("내일 오후 4시 서울 바람", "내일 16시쯤 서울의 바람은 3.7m/s쯤"),
                        ("내일 몇 시에 바람 제일 세?", "가장 셀 때는 21시 무렵"), ("내일 아침 서울 체감온도", "내일 아침(6시~9시) 서울의 체감온도는 -8.0°C쯤"), ("내일 아침 체감온도 제일 낮은 곳", "가장 낮을 곳은 서울(-8.0°C)로"),
                        ("내일 저녁 서울이랑 부산 바람 어디가 더 세?", "부산에서 더 셉니다."), ("내일 오후 3시 부산 습도", "내일 15시쯤 부산의 습도는 65%쯤"), ("내일 오후 3시부터 6시까지 서울 바람 세?", "내일 15시부터 18시까지 서울의 바람은 4.0m/s쯤"), ("내일 1시부터 2시까지 서울 바람", "내일 13시쯤 서울의 바람은")):
            with self.subTest(q):
                self.assertIn(want, self.ask(q)["답"].replace("2026-12-31", "내일"))
        self.assertTrue(self.ask("주말 아침 서울 바람 세?")["답"].startswith("바람은 하루씩 물을 때만 시각을 나누어 답할 수 있어"))
        self.assertTrue(self.ask("어제 아침 서울 바람")["답"].startswith("바람은 지난 날에는 시각마다의 값이 없어"))
        self.assertIn("4.0m/s로 예상합니다.", self.ask("내일 서울 바람 세?")["답"])  # 때를 묻지 않으면 하루의 가장 센 바람

    def test_leaves_other_questions(self):
        for q in ("풍력 발전 비중", "바람 쐬러 갈 만한 곳", "체감 물가", "내일 비 와?", "건조기 전기 얼마나 써?", "내일 미세먼지 어때?", "습도가 높으면 전기를 더 써?", "내일 비 오고 바람 불어?"):
            with self.subTest(q):
                self.assertIsNone(self.ask(q))

    def test_says_what_it_does_not_have(self):
        for q in ("작년 서울 바람", "3주 뒤 서울 습도", "그제 말고 12월 1일 서울 습도"):
            with self.subTest(q):
                self.assertFalse(self.ask(q)["됨"])

    def test_asks_for_file_first(self):
        with self.assertRaises(Missing):
            wind.reply("내일 바람 세?", SimpleNamespace(live=Files(), sky=pd.DataFrame()), date(2026, 12, 30))


if __name__ == "__main__":
    unittest.main()
