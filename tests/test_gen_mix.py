"""발전원 예측(part4_forecast/gen_mix.py)이 앞날을 미리 보지 않는지, 화면의 답(analyst/ask/gen_ahead.py)이 자료와 맞는지."""

import json
import sys
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import gen_ahead  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402

try:
    import sklearn  # noqa: F401

    import gen_mix
except ImportError:
    gen_mix = None


@unittest.skipIf(gen_mix is None, "scikit-learn이 없음")
class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g, cls.near = gen_mix.load_gen(), gen_mix.load_near()
        cls.day = pd.Timestamp("2026-06-10")

    def test_does_not_see_unknown_days(self):
        """자정에는 그제까지만 안다. 어제부터의 발전량을 바꿔도 입력이 같아야 한다."""
        for a in (*gen_mix.AHEAD, *gen_mix.FAR, 8, 13, 14, 15):
            own = self.near.loc[[self.day + pd.Timedelta(days=a - 1)]]
            changed = self.g.copy()
            changed[changed.index >= self.day - pd.Timedelta(days=1)] = 9e4
            pd.testing.assert_frame_equal(gen_mix.make_table(self.g, own, self.near, a), gen_mix.make_table(changed, own, self.near, a))

    def test_sun_hint_does_not_see_unknown_days(self):
        real, sun = self.g["태양광"], gen_mix.solar.load_weather()
        for a in gen_mix.AHEAD:
            when = self.day + pd.Timedelta(days=a - 1)
            changed = real.where(real.index < self.day - pd.Timedelta(days=1), 9e4)
            old, new = (gen_mix.sun_guess(r, sun, a, when)[f"{when:%Y-%m-%d}"] for r in (real, changed))
            pd.testing.assert_series_equal(old, new)
            self.assertEqual(len(old), 24)
            self.assertEqual(old.iloc[0], 0)
            self.assertGreater(old.iloc[12], 1000)

    def test_sun_hint_is_empty_without_forecast(self):
        sun = gen_mix.solar.load_weather()
        sun = sun[sun.index < self.day]
        self.assertTrue(gen_mix.sun_guess(self.g["태양광"][:"2026-06-08"], sun, 1, self.day)[f"{self.day:%Y-%m-%d}"].isna().all())

    def test_sun_hint_uses_ai_forecast_when_there_is_one(self):
        solar = gen_mix.solar
        real, sun, day = self.g["태양광"], solar.load_weather(), f"{self.day:%Y-%m-%d}"
        ai, none, same = sun.copy(), sun.copy(), sun.copy()
        ai.loc[self.day, solar.SMART] = ai.loc[self.day, solar.SMART] * 2
        none.loc[self.day, solar.SMART] = np.nan
        same.loc[self.day, solar.SMART] = sun.loc[self.day, solar.COLUMNS[:len(solar.SMART)]].to_numpy()
        old, more, a, b = (gen_mix.sun_guess(real, w, 1, self.day)[day].sum() for w in (sun, ai, none, same))
        self.assertGreater(more, old * 1.2)
        self.assertEqual(a, b)  # 못 받은 날은 세 예보로 낸 것

    def test_big_model_frame_and_mix(self):
        import pretrained
        days = [self.day, self.day + pd.Timedelta(days=1)]
        weather, sun = {i + 1: self.near.loc[[d]] for i, d in enumerate(days)}, gen_mix.solar.load_weather()
        changed = self.g.copy()
        changed[changed.index >= self.day - pd.Timedelta(days=1)] = 9e4
        t, u = (gen_mix.big_frame(g, self.near, weather, self.day, sun) for g in (self.g, changed))
        pd.testing.assert_frame_equal(t, u)  # 어제부터의 발전량은 보지 않는다
        given, when = pretrained.split(t, gen_mix.BIG_KINDS)
        self.assertEqual((when[0], len(when)), (self.day - pd.Timedelta(days=1), 72))
        self.assertEqual(given["target"].shape[0], 4)
        self.assertGreaterEqual(given["target"].shape[1], gen_mix.BIG_LONG)
        self.assertEqual(set(given["future_covariates"]), set(gen_mix.BIG_HINTS))
        with self.assertRaises(SystemExit):
            pretrained.split(t.assign(바람=np.nan), gen_mix.BIG_KINDS)
        p = pd.DataFrame(100.0, when, [*gen_mix.KINDS, gen_mix.REST])
        q = gen_mix.mix_big(p, pd.DataFrame(200.0, when[24:48], gen_mix.BIG_KINDS))
        self.assertEqual((q["원자력"].iloc[24], q["가스"].iloc[24], q["태양광"].iloc[24], q["가스"].iloc[0]), (200, 130, 100, 100))
        self.assertIs(gen_mix.mix_big(p, None), p)

    def test_nuclear_gap_is_filled(self):
        z = gen_mix.make_table(self.g, self.near.loc[[self.day]], self.near, 1)
        p = np.tile([20000.0, 20000, 15000, 4000, 1000], (24, 1))
        out = gen_mix.finish(p, p, p, z)
        self.assertAlmostEqual(out[gen_mix.KINDS].sum(axis=1).iloc[0], 60000, 3)
        self.assertEqual(out["원자력"].nunique(), 1)
        self.assertTrue(gen_mix.burned(out).between(0, 100).all())

    def test_alike_days(self):
        """닮은 날 모델은 힌트가 빈 날에도 답을 내고, 배우는 날에 없는 날의 답은 쓰지 않는다."""
        x = gen_mix.make_table(self.g, self.near, self.near, 1)["2025-01-01":"2026-06-10"]
        past, y = gen_mix.ready(x, self.g, self.day - pd.Timedelta(days=1))
        z = x[x.index.normalize() == self.day].copy()
        got = gen_mix._part((gen_mix.NEAR, past, y, z))
        self.assertEqual(got.shape, (24, len(gen_mix.KINDS)))
        self.assertLess(abs(got.sum(axis=1).mean() / self.g.loc[f"{self.day:%Y-%m-%d}", gen_mix.KINDS].sum(axis=1).mean() - 1), .1)
        z["햇빛 차이"] = np.nan
        self.assertTrue(np.isfinite(gen_mix._part((gen_mix.NEAR, past.assign(**{"햇빛 차이": 0.0}), y, z))).all())
        self.assertEqual(set(pd.read_csv(gen_mix.WEIGHTS, index_col=0).index) - set(gen_mix.alike.MODEL), {g for g, _ in gen_mix.GROUPS} - {gen_mix.WIND})

    def test_wind_map(self):
        """바람 지도는 며칠 뒤인지에 맞는 것이 붙고, 닮은 날 모델만 보며, 지도가 없는 날은 그대로다."""
        x = gen_mix.make_table(self.g, self.near, self.near, 1)["2025-01-01":"2026-06-10"]
        wind = gen_mix.with_wind(x, 1)
        maps = [c for c in wind if c.startswith(gen_mix.WIND)]
        self.assertEqual(len(maps), len(gen_mix.spots_map.CELLS))
        want = gen_mix.spots_map.damp_of([3], pd.DatetimeIndex([self.day]))[0, :, 3].mean(axis=0)
        z = x[x.index.normalize() == self.day]
        self.assertTrue(np.allclose(gen_mix.with_wind(z, 3)[maps].iloc[0], want))
        late = z.set_axis(z.index + pd.Timedelta(days=3650))
        self.assertIs(gen_mix.with_wind(late, 1), late)
        past, y = gen_mix.ready(wind, self.g, self.day - pd.Timedelta(days=1))
        now, storm = wind.loc[z.index], wind.loc[z.index].assign(**{c: 150.0 for c in maps})
        near, far = (gen_mix._part((gen_mix.NEAR, past, y, t))[:, 3].mean() for t in (now, storm))
        self.assertGreater(far, near + 300)  # 온 나라에 바람이 세면 신재생이 는다
        few = past["2026-05":]
        self.assertTrue(np.array_equal(*(gen_mix._part(("나무", few, y.loc[few.index], t)) for t in (now, storm))))

    def test_width_follows_the_hour(self):
        """낮이 새벽보다, 쉬는 날이 평일보다 넓다. 모레부터는 하루가 한 값이다."""
        day = pd.Timestamp("2027-01-04")
        p = pd.DataFrame(50.0, pd.date_range(day, periods=72, freq="h"), [*gen_mix.KINDS, gen_mix.REST, "비중"])
        got = [v["폭"] for v in gen_mix.sheet(p, day)["날"].values()]
        self.assertGreater(got[0][12], 1.5 * got[0][3])
        self.assertEqual(len(set(got[2])), 1)
        rest, work = (gen_mix.widths(pd.date_range(d, periods=24, freq="h"), 3.0) for d in ("2027-01-01", "2027-01-04"))
        self.assertTrue((rest > work).all())

    def test_broken_days_are_left_out(self):
        self.assertTrue(self.g["2025-12-20":"2025-12-29"].isna().all(axis=None))


class Answer(unittest.TestCase):
    def setUp(self):
        share = [60, 58, 57, 57, 58, 59, 60, 61, 60, 57, 54, 51, 50, 51, 54, 57, 60, 62, 64, 65, 64, 63, 62, 61]
        day = {"비중": share, "가스": [20.0] * 12 + [15.0] + [22.0] * 6 + [25.0] + [22.0] * 4, "석탄": [18.0] * 24, "원자력": [20.1] * 24}
        self.sheet = {"만든 날": "2026-12-29", "날": {"2026-12-29": day, "2026-12-30": day | {"비중": share[12:] + share[:12]}, "2026-12-31": day, "2027-01-01": day | {"비중": [x - 9 for x in share], "석탄": [15.0] * 24}}, "빗나감": [1.6, 1.9, 2.1, 2.1], "지난주로 짐작": [3.4] * 4, "폭": [3.4, 4.0, 4.5, 4.6]}
        self.data = SimpleNamespace(live=Files())
        self.data.live.put(gen_ahead.SHEET, json.dumps(self.sheet))

    def ask(self, q):
        return gen_ahead.reply(q, self.data, date(2026, 12, 29))

    def test_every_weekend_is_not_the_next_one(self):
        """「주말에 원자력 비중 높아져?」는 늘 그런지를 묻는 말이다. 최근 4주를 비교하는 fuel_hours.py에 넘긴다."""
        for q in ("주말에 원자력 비중 높아져?", "주말에 석탄 비중 평일보다 낮아?"):
            self.assertIsNone(self.ask(q), q)
        self.assertIsNotNone(self.ask("주말에 석탄 발전 많이 할까?"))

    def test_answers(self):
        for q, want in (("오늘 전기 언제 쓰면 깨끗해?", "오전 11시부터 오후 2시까지로 예상합니다. 이때 석탄과 가스의 비중은 51%"), ("전기 언제 쓰는 게 친환경이야?", "가장 높을 오후 6시부터 오후 9시까지는 64%"),
                        ("내일 화력발전 비중은?", "내일 전기의 59%쯤"), ("내일 가스 발전 많이 할까?", "오후 7시쯤 25,000MW로 가장 많고, 낮 12시쯤 15,000MW"), ("탄소 적은 시간대는?", "오전 11시부터"), ("오늘 화력 발전 비중", "오늘 전기의 59%쯤"), ("세탁기 언제 돌리면 친환경이야?", "오전 11시부터"), ("내일 원전 얼마나 돌릴까", "평균 20,100MW, 전체의"),
                        ("내일 전기는 무엇으로 만들어?", "내일 전기는 가스"), ("모레 석탄 발전 얼마나 할까?", "2026-12-31 석탄 발전은 평균 18,000MW"), ("내일 전기 언제 쓰면 깨끗해?", "낮과 저녁 가운데서는")):
            r = self.ask(q)
            self.assertTrue(r and r["됨"], q)
            self.assertIn(want, r["답"], q)
            self.assertEqual(len(r["그래프"][0]["값"][0]["y"]), 24)

    def test_hours(self):
        """시각을 말하면 그 시각의 값으로 답한다. 시각의 숫자를 날짜로 읽지 않는다."""
        for q, want in (("내일 오후 7시 가스 발전량 몇 MW야?", "내일 오후 7시쯤의 가스 발전은 25,000MW쯤"), ("모레 낮 12시 가스 발전량", "2026-12-31 낮 12시쯤의 가스 발전은 15,000MW쯤"), ("오늘 낮 12시 화력 비중", "전기의 50%쯤"),
                        ("내일 오후 2시 원전 발전량", "내일 원자력 발전은 평균 20,100MW"), ("내일 몇 시에 석탄 발전 제일 많아?", "석탄 발전은 평균 18,000MW")):
            self.assertIn(want, self.ask(q)["답"], q)
        self.sheet["날"]["2026-12-29"]["폭"] = [4.0] * 24
        self.data.live.put(gen_ahead.SHEET, json.dumps(self.sheet))
        self.assertIn("열에 아홉은 46~54%", self.ask("오늘 낮 12시 화력 비중")["답"])

    def test_range_beside_the_share(self):
        """폭이 있으면 괄호로 범위를 붙이고, 없던 예전 파일에서는 그대로 답한다."""
        self.assertNotIn("(", self.ask("오늘 전기 언제 쓰면 깨끗해?")["답"])
        self.sheet["날"]["2026-12-29"]["폭"] = [2.0] * 9 + [5.0] * 8 + [2.0] * 7
        self.data.live.put(gen_ahead.SHEET, json.dumps(self.sheet))
        r = self.ask("오늘 전기 언제 쓰면 깨끗해?")
        self.assertIn("비중은 51%(46~56%)이고", r["답"])
        self.assertIn("오후 9시까지는 64%(62~66%)입니다", r["답"])
        self.assertIn("열에 아홉", r["메모"][-1])

    def test_later_days(self):
        self.assertIn("덜 태우고 전기를 만들 날은 2027-01-01로 예상합니다. 하루 평균 비중은 50%", self.ask("이번 주 전기 언제 쓰면 깨끗해?")["답"])
        self.assertIn("가장 적을 날은 2027-01-01(15,000MW)", self.ask("이번 주 석탄 발전 예상")["답"])
        self.assertIn("2026-12-31 석탄과 가스를 가장 덜", self.ask("모레 전기 언제 쓰면 깨끗해?")["답"])
        self.assertIn("2027-01-01까지 있습니다", self.ask("닷새 뒤 석탄 발전 예상")["답"])

    def test_two_weeks_ahead(self):
        """이레 뒤부터는 지난주를 아직 모르므로 견주는 말도 바뀐다."""
        day = self.sheet["날"]["2026-12-29"]
        days = {f"{pd.Timestamp('2026-12-29') + pd.Timedelta(days=i):%Y-%m-%d}": day for i in range(15)}
        self.data.live.put(gen_ahead.SHEET, json.dumps(self.sheet | {"날": days, "빗나감": [2.0] * 15, "지난주로 짐작": [3.4] * 15}))
        r = self.ask("열흘 뒤 석탄 발전 예상")
        self.assertIn("2027-01-08 석탄 발전은 평균 18,000MW", r["답"])
        self.assertIn("2027-01-10 석탄 발전은", self.ask("열이틀 뒤 석탄 발전 예상")["답"])  # 「이틀 뒤」로 읽지 않는다
        self.assertIn("2027-01-04 석탄 발전은", self.ask("엿새 뒤 석탄 발전 예상")["답"])
        self.assertIn("두세 주 전 같은 요일과 같다고 짐작하면", r["메모"][1])
        self.assertIn("지난주와 같다고 짐작하면", self.ask("모레 석탄 발전 얼마나 할까?")["메모"][1])

    def test_leaves_others_alone(self):
        for q in ("어제 석탄 발전 얼마나 했어?", "내일 전기 얼마나 쓸까?", "작년 원전 비중", "내일 가스비 오를까?", "내일 태양광 많이 나올까?", "오늘 공기 깨끗해?", "전기차 언제 사야 해?", "한국가스공사 주가 내일 오를까", "요즘 원전 비중은?", "오늘 원전 비중은?", "내일 미세먼지 어때?"):
            self.assertIsNone(self.ask(q), q)

    def test_past_hours_are_not_recommended(self):
        at = lambda h: gen_ahead.reply("오늘 전기 언제 쓰면 깨끗해?", self.data, date(2026, 12, 29), datetime(2026, 12, 29, h, 5))["답"]  # noqa: E731
        self.assertIn("오늘 남은 시간에 석탄과 가스를 가장 덜 태우고 전기를 만들 때는 오후 2시부터 오후 5시까지", at(14))
        self.assertIn("오늘은 거의 지나서 내일로 답합니다. 내일", at(23))
        self.assertTrue(at(18))

    def test_old_sheet(self):
        self.data.live.put(gen_ahead.SHEET, json.dumps(self.sheet | {"날": {"2026-12-20": self.sheet["날"]["2026-12-29"]}}))
        self.assertFalse(self.ask("내일 석탄 발전 많이 할까?")["됨"])

    def test_asks_for_the_file(self):
        with self.assertRaises(Missing):
            gen_ahead.reply("오늘 전기 언제 쓰면 깨끗해?", SimpleNamespace(live=Files()), date(2026, 12, 29))


if __name__ == "__main__":
    unittest.main()
