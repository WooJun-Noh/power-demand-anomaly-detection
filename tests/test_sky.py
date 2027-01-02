"""앞날의 비 · 눈과 최저 · 최고기온: 고칠 값(part4_forecast/spots_sky.py)과 답(analyst/ask/sky.py)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.ask import data, ever, live, sky, web, wind, words
from part4_forecast import rain_hours, sky_mix, spots_sky
from tests.test_ask_page import TODAY, full


def grid(days, temp=5.0, mm=0.0):
    """download()가 내는 꼴. mm는 하루 내내 고르게 온다."""
    x = np.full((days, 9, 4, len(spots_sky.GRID)), temp)
    x[:, :, 3] = np.linspace(0, mm, 9)[None, :, None] + 100  # 앞선 날에 쌓인 양은 빼고 읽어야 한다
    return x


class SkyTest(unittest.TestCase):
    def setUp(self):
        self.d = full()
        self.d.sky = data.unpack(data.pack(self.d)).sky  # 화면이 받는 파일을 거친 값으로

    def say(self, q):
        return web.reply(q, self.d, TODAY)

    def test_fitted_numbers(self):
        fit, names = spots_sky.load_fit(), set(pd.read_csv(spots_sky.NAMES)["stnNm"])
        self.assertEqual(set(fit[0].index.get_level_values(1)), names)
        days = pd.date_range("2026-12-27", periods=7)
        v = spots_sky.look(grid(7, mm=16.0))
        self.assertTrue(np.allclose(v["비"], 4.0))
        wet, dry = spots_sky.predict(v, list(range(1, 8)), days, fit), spots_sky.predict(spots_sky.look(grid(7)), list(range(1, 8)), days, fit)
        self.assertEqual(len(wet), 7 * len(names))
        self.assertFalse(wet.isna().any().any())
        self.assertGreater(wet.loc[days[0], "비"].min(), 60)
        self.assertLess(dry.loc[days[0], "비"].mean(), 15)
        self.assertGreater(wet.loc[days[0], "비"].mean(), wet.loc[days[6], "비"].mean())  # 먼 날일수록 덜 자신한다
        for t in (wet, dry):
            self.assertTrue((t["최저"] <= t["최고"]).all() and (t["적게"] <= t["많게"]).all() and t["비"].between(0, 100).all())
            self.assertTrue((t["비"] >= t[spots_sky.PARTS].max(axis=1) - 1e-9).all())
        self.assertGreater(wet.loc[days[6], "최고폭"].mean(), wet.loc[days[0], "최고폭"].mean())

    def test_mix_with_other_forecasts(self):
        """네 예보가 모두 비를 말하면 확률이 높고, 더 따뜻한 예보를 섞으면 기온이 그쪽으로 간다."""
        days = pd.date_range("2026-12-27", periods=7)
        first = spots_sky.look(grid(7))
        plain = spots_sky.predict(first, list(range(1, 8)), days, spots_sky.load_fit())

        def other(temp, mm):
            x = np.full((7, 14, len(spots_sky.GRID)), temp)
            x[:, 10:] = mm / 4
            return sky_mix.look(x)
        run = lambda temp, mm: sky_mix.mix(plain, first, {k: other(temp, mm) for k in sky_mix.SOURCES}, days, sky_mix.load_fit())  # noqa: E731
        same, warm, wet = run(5.0, 0.0), run(8.0, 0.0), run(5.0, 16.0)
        for t in (same, warm, wet):
            self.assertEqual(list(t), [*spots_sky.COLUMNS, sky_mix.HEAVY])
            self.assertFalse(t.isna().any().any())
            self.assertTrue((t["적게"] <= t["많게"]).all() and (t[sky_mix.HEAVY] <= t["비"]).all())
            self.assertTrue((t["최저"] <= t["최고"]).all() and (t["비"] >= t[spots_sky.PARTS].max(axis=1)).all())
        self.assertAlmostEqual((warm["최고"] - same["최고"]).mean(), 2.5, delta=.6)  # AI 예보(몫 반)와 나머지 셋 가운데 둘이 3도씩 높다
        self.assertGreater(wet["비"].mean(), same["비"].mean() + 20)
        self.assertGreater(run(5.0, 80.0)[sky_mix.HEAVY].mean(), wet[sky_mix.HEAVY].mean() + 10)
        self.assertGreater(wet["많게"].mean(), same["많게"].mean())
        mean = lambda temp: sky_mix.mean_temp(first, {k: other(temp, 0.0) for k in sky_mix.SOURCES}, days, sky_mix.load_fit()[0])  # noqa: E731
        self.assertEqual(mean(5.0).shape, (7, 97))
        self.assertAlmostEqual((mean(8.0) - mean(5.0)).to_numpy().mean(), 2.5, delta=.4)
        self.assertGreater(same.loc[days[6], "최고폭"].mean(), same.loc[days[0], "최고폭"].mean())
        split = run(12.0, 0.0)  # 예보가 서로 크게 갈린 날은 빗나갈 폭도 넓다
        for key in ("최저폭", "최고폭"):
            self.assertTrue((split[key] > same[key]).mean() > .9)
            self.assertLess(split[key].max(), 15)
        part = {k: other(8.0, 16.0) for k in sky_mix.SOURCES if k != "유럽 AI"}  # AI 예보만 못 받은 날
        got = sky_mix.mix(plain, first, part, days, sky_mix.load_fit())
        self.assertFalse(got.isna().any().any())
        self.assertAlmostEqual((got["최고"] - same["최고"]).mean(), 2, delta=.6)
        self.assertGreater(got["비"].mean(), same["비"].mean() + 20)
        self.assertAlmostEqual((sky_mix.mean_temp(first, part, days, sky_mix.load_fit()[0]) - mean(5.0)).to_numpy().mean(), 2, delta=.4)

    def test_only_the_ai_forecast_may_be_missing(self):
        from unittest import mock
        good, bad = (lambda run, ahead: np.zeros((14, len(spots_sky.GRID)))), mock.Mock(side_effect=OSError("없음"))
        for broken, left in (("유럽 AI", ["유럽", "미국 평균"]), ("유럽", None)):
            with mock.patch.dict(sky_mix.SOURCES, {k: bad if k == broken else good for k in sky_mix.SOURCES}):
                if left:
                    self.assertEqual(list(sky_mix.download(None)), left)
                else:
                    self.assertRaises(OSError, sky_mix.download, None)

    def test_six_hourly_values_become_a_day(self):
        """AI 예보는 밤 9시부터 여섯 시간마다의 기온과 쌓인 비다. 0시부터 세 시간마다의 기온과 여섯 시간마다의 비로 바꾼다."""
        x = sky_mix.shape(np.array([[0.0], [6], [12], [6], [0], [-6]]), np.array([[0.0], [6], [12], [12], [18], [18]]))[:, 0]
        self.assertEqual(x[:8].tolist(), [3, 6, 9, 12, 9, 6, 3, 0])
        self.assertEqual((x[8], x[9]), (12, 0))
        self.assertEqual(x[10:].tolist(), [6, 3, 3, 3])

    def test_rain_amounts_of_the_average_forecast(self):
        """미국 평균 예보의 강수는 시각에 따라 지난 세 시간 또는 여섯 시간의 양이다. 한 시간에 1mm씩 오면 여섯 시간에 6mm가 돼야 한다."""
        import types
        from unittest import mock
        keys = [":TMP:2 m", ":TMAX:2 m", ":TMIN:2 m", ":APCP:", "끝"]

        def get(url, start=None, end=None):
            h = int(url.split(".f")[1][:3])
            return "\n".join(f"{i}:{i}:d{k}" for i, k in enumerate(keys)).encode() if url.endswith("idx") else (h, start)
        read = lambda m: np.full(3, (6.0 if m[0] % 6 == 0 else 3.0) if m[1] == 3 else 273.15 + m[1])  # noqa: E731
        with mock.patch.dict("sys.modules", fetch_gfs=types.SimpleNamespace(get=get)), mock.patch.object(sky_mix, "read", read):
            x = sky_mix.gefs(pd.Timestamp("2026-12-27"), 2)
        self.assertEqual(x.shape, (14, 3))
        self.assertTrue(np.allclose(x[10:], 6))
        self.assertTrue(np.allclose(x[8], 1) and np.allclose(x[9], 0))

    def test_reads_only_the_newest(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(spots_sky.latest(tmp).empty)
            folder = Path(tmp) / "forecast" / "sky"
            folder.mkdir(parents=True)
            t = self.d.sky.rename_axis(["날짜", "지점"])
            t.to_csv(folder / "2026-12-25.csv")
            t.assign(비=7.0).to_csv(folder / "2026-12-26.csv")
            got = spots_sky.latest(tmp)
        self.assertEqual(got.index.get_level_values(0).min(), pd.Timestamp("2026-12-26"))
        self.assertTrue((got["비"] == 7).all())

    def test_rain(self):
        for q in ("내일 서울 비 와?", "서울 내일 비 올까?", "내일 서울 비 예보", "서울 내일 강수 확률은?"):
            self.assertEqual(self.say(q)["한줄"], "내일 서울에 눈이 올 것으로 예상합니다.", q)
            self.assertIn("확률은 80%", self.say(q)["답"], q)
        self.assertIn("오후에 올 가능성이 가장 높습니다", self.say("내일 서울 비 와?")["답"])
        self.assertIn("오늘 서울에 비나 눈이 오지 않을", self.say("서울 비 와?")["한줄"])
        self.assertIn("내일 밤 서울에 비나 눈이 올 가능성은 낮습니다", self.say("내일 저녁에 서울 비 와?")["한줄"])
        self.assertIn("눈이 아니라 비", self.say("내일 부산 눈 와?")["답"])
        self.assertIn("서울 80%, 부산 10%", self.say("내일 비 와?")["답"])
        self.assertIn("가장 높은 곳은 대관령(90%)", self.say("내일 비 제일 많이 오는 곳은 어디야?")["한줄"])
        self.assertIn("서울이 더 높습니다", self.say("내일 서울이랑 부산 비 와?")["한줄"])
        self.assertIn("내일(80%), 2027년 1월 1일(60%)", self.say("서울 언제 비 와?")["한줄"])
        self.assertIn("그 뒤는 아직 예상이 없습니다", self.say("다음 주 서울 비 와?")["답"])

    def test_heavy_rain(self):
        s = self.d.sky
        s["최저"], s["최고"] = 22.0, 28.0
        self.assertIn("큰비가 올 확률은 오늘 자료에 없습니다", self.say("내일 서울 폭우 와?")["답"])  # 다른 예보를 못 받은 날
        self.assertNotIn("큰비", self.say("내일 서울 비 와?")["답"])
        s["큰비"] = 0.0
        s.loc[("2026-12-27", "서울"), "큰비"], s.loc[("2026-12-27", "대관령"), "큰비"] = 45, 62
        for q in ("내일 서울 비 와?", "내일 서울 비 많이 와?", "내일 서울 폭우 와?", "내일 서울 큰 비 올까?"):
            self.assertIn("30mm가 넘는 큰비가 올 확률은 45%", self.say(q)["답"], q)
        self.assertIn("큰비가 올 가능성은 낮습니다(5% 아래)", self.say("내일 부산 호우 올까?")["답"])
        self.assertNotIn("큰비", self.say("내일 부산 비 와?")["답"])
        self.assertIn("확률이 높은 곳은 대관령(60%), 서울(45%)", self.say("내일 폭우 와?")["답"])

    def test_umbrella_and_laundry(self):
        self.assertEqual(self.say("내일 서울 우산 챙겨야 해?")["한줄"], "내일 서울은 우산을 챙기는 것이 좋습니다.")
        self.assertEqual(self.say("서울 우산 필요해?")["한줄"], "오늘 서울은 우산이 없어도 될 것 같습니다.")
        self.assertIn("말리지 않는 것이 좋습니다", self.say("내일 서울 빨래 널어도 돼?")["한줄"])
        self.assertIn("세차를 해도 될 것", self.say("내일 부산 세차해도 돼?")["한줄"])

    def test_laundry_drying(self):
        """「잘 마를까」를 모르는 말이라고 하던 것. 비가 안 올 날에는 습도와 바람도 보고 답한다."""
        self.assertIn("말리지 않는 것이 좋습니다", self.say("내일 서울 빨래 잘 마를까?")["한줄"])
        self.d.live, places = live.Files(), ["부산", "서울"]
        self.d.sky.loc[("2026-12-27", "부산"), ["최저", "최고"]] = 20.0, 30.0
        for damp, blow, want in ((40, 3.0, "잘 마를 것 같습니다"), (70, 3.0, "잘 마를 것 같습니다"), (85, 3.0, "보통으로 마를 것 같습니다"), (95, 11.0, "더디게 마를 것 같습니다. 바람이 세니")):
            row = {"습도": [[damp] * 2] * 2, "최대 바람": [[blow] * 2] * 2}
            self.d.live.put(wind.SHEET, json.dumps({"만든 날": "2026-12-26", "지점": places, "날": ["2026-12-26", "2026-12-27"], "예상": row}))
            self.assertIn(want, self.say("내일 부산 빨래 잘 마를까?")["답"])
        self.d.sky.loc[("2026-12-27", "부산"), ["최저", "최고"]] = -9.0, -1.0
        self.assertIn("얼 수 있고", self.say("내일 부산 빨래 잘 말라?")["답"])

    def test_will_tomorrow_break_the_record(self):
        top = self.d.demand.max()
        for times, want in ((.5, "넘지 않을 것으로 예측합니다"), (.99, "넘을 수도 있습니다"), (1.1, "넘을 것으로 예측합니다")):
            self.d.week = pd.DataFrame({"예측": top * times, "오차율(%)": 1.5, "최대 폭(%)": 3.0}, pd.date_range("2026-12-27", periods=72, freq="h"))
            got = self.say("내일 최대 수요 기록 깰까?")["답"]
            self.assertIn(f"내일은 역대 최고 기록을 {want}", got)
            self.assertRegex(got, r"역대 최고는 .+MW입니다")
        self.assertIn("아직 없습니다", ever.will_break("30일 뒤 최대 수요 기록 깰까?", self.d, TODAY)["답"])
        for q in ("어제 최대수요 기록 깼어?", "내일 태양광 기록 깰까?", "역대 최대수요는 언제였어?"):
            self.assertIsNone(ever.will_break(q, self.d, TODAY), q)

    def test_what_time(self):
        """「몇 시에 와?」 「언제 그쳐?」에는 여섯 시간씩 나눈 확률로 답한다."""
        for q in ("내일 서울 몇 시에 비 와?", "내일 서울 비 언제 그쳐?"):
            got = self.say(q)["답"]
            self.assertRegex(got, r"때마다의 확률은 새벽 .+, 오전 .+, 오후 .+, 밤 .+입니다\. 여섯 시간씩")
        self.assertRegex(self.say("내일 몇 시에 비 와?")["답"], r"절반을 넘는 곳(은 .+에 가장 많습니다\(새벽 \d+곳|이 없습니다)")
        self.assertNotIn("여섯 시간씩", self.say("내일 서울 비 와?")["답"])

    def test_three_hours(self):
        """세 시간마다의 확률이 있는 날에는 몇 시에 오는지, 말한 시각에 오는지를 그것으로 답한다."""
        for k, v in zip(sky.THREE, (5, 10, 20, 55, 75, 60, 30, 10)):
            self.d.sky[k] = float(v)
        self.d.sky = data.unpack(data.pack(self.d)).sky
        for q in ("내일 서울 몇 시에 비 와?", "내일 서울 비 언제 그쳐?"):
            got = self.say(q)
            self.assertIn("확률이 절반을 넘는 때는 9~18시이고, 가장 높은 때는 12~15시(75%)입니다. 18시가 지나면 절반 아래로 내려갑니다.", got["답"])
            self.assertIn(f"{sky.HIT[1]}%에 실제로", got["답"])
            self.assertEqual(got["그래프"][0]["값"][0]["y"], [5, 10, 20, 55, 75, 60, 30, 10])
        self.assertIn("9~12시에 확률이 절반을 넘는 곳이 가장 많습니다(", self.say("내일 몇 시에 비 와?")["답"])
        for q, want in (("내일 서울 오후 3시에 비 와?", "내일 15~18시 서울에"), ("내일 오전 9시에 서울 비 와?", "내일 9~12시 서울에"), ("내일 저녁 8시에 비 와?", "내일 18~21시에는"), ("오늘 밤 1시에 서울 비 와?", "내일 0~3시 서울에")):
            self.assertIn(want, self.say(q)["답"], q)
        self.assertIn("12~18시이고", self.say("내일 서울 오후 몇 시에 비 와?")["답"])
        self.assertNotIn("15~18시", self.say("내일 서울 3시에 세차해도 돼?")["답"])
        self.d.sky[sky.THREE] = 2.0
        self.assertIn("모든 때가 5% 아래", self.say("내일 서울 몇 시에 비 와?")["답"])
        self.d.sky[sky.THREE] = 30.0
        self.assertIn("절반을 넘는 때는 없고", self.say("내일 서울 몇 시에 비 와?")["답"])

    def test_from_hour_to_hour(self):
        """「3시부터 6시까지」는 그사이의 세 시간 칸 가운데 가장 높은 확률로 답한다."""
        for k, v in zip(sky.THREE, (5, 10, 20, 55, 75, 60, 30, 10)):
            self.d.sky[k] = float(v)
        for q, want in (("내일 서울 3시부터 6시까지 비 와?", ("내일 15~18시 서울에", "60%", "세 시간씩 나누어 예상한 값입니다")), ("내일 오전 10시에서 오후 2시 사이에 서울 비 올까?", ("내일 10~14시 서울에", "75%", "가장 높은 때의 것")),
                        ("내일 밤 10시부터 1시까지 서울 비 와?", ("내일 22~24시 서울에", "10%")), ("내일 오후 2~5시에 비 와?", ("내일 14~17시에는",)), ("3시부터 6시까지 서울 비 와?", ("15~18시 서울에",))):
            got = self.say(q)["답"]
            for w in want:
                self.assertIn(w, got, q)

    def test_short_words(self):
        now = lambda q, m=1, d=2: words.weather_soon(q, date(2027, m, d))  # noqa: E731
        for q, want in (("이번 달 추워?", "이번 달 추울까?"), ("1월에 눈 많이 와?", "이번 달 눈 많이 올까?"), ("이번 달 서울 추워?", "이번 달 서울 추울까?"), ("올봄 언제 따뜻해져?", "봄 언제 와?"), ("서울 언제 따뜻해져?", "서울 추위 언제 풀려?"),
                        ("오늘 광주 언제 그쳐?", "오늘 광주 비 언제 그쳐?"), ("눈 언제 그쳐?", "오늘 눈 언제 그쳐?"), ("장마 언제 그쳐?", "장마 언제 그쳐?"), ("2월 추워?", "2월 추워?")):
            self.assertEqual(" ".join(now(q).split()), want)
        self.assertEqual(now("이번 달 추워?", 1, 20), "이번 달 추워?")  # 스무 날이 지났으면 지난 기록으로 답한다
        self.assertEqual(now("언제 따뜻해져?", 8), "언제 따뜻해져?")

    def test_a_named_hour_without_the_three_hour_columns(self):
        self.assertRegex(self.say("내일 서울 오후 3시에 비 와?")["답"], r"내일 오후 서울에 .+ 여섯 시간씩 나누어 예상한 값입니다")

    def test_three_hour_model(self):
        """비가 오는 세 시간의 확률이 오르고, 하루 확률보다 높지 않으며, 답에 적은 적중 비율은 시험한 값이다."""
        s = pd.read_csv(rain_hours.SCORE, index_col="며칠 뒤")
        self.assertEqual([round(100 * v) for v in s["절반 넘게 말한 칸에 온 비율"]], sky.HIT)
        self.assertTrue((s["확률 점수"] < s["그맘때라면"]).all())
        self.assertEqual(sky.THREE, rain_hours.KEYS)
        days = pd.date_range("2026-12-27", periods=7)
        x = grid(7)
        x[:, 5:, 3] += 9  # 12시와 15시 사이에만 온다
        first, other = spots_sky.look(x), np.full((7, 14, len(spots_sky.GRID)), 5.0)
        other[:, 10:] = 0
        other[:, 12] = 9
        self.assertTrue(np.allclose(first["비 세 시간"].sum(axis=1), 9) and np.allclose(first["비 세 시간"][:, 4], 9))
        got = rain_hours.add(pd.DataFrame({"비": 60.0}, index=pd.MultiIndex.from_product([days, sky_mix.rain_cells()], names=["날짜", "지점"])), first, {k: sky_mix.look(other) for k in sky_mix.SOURCES}, days)
        self.assertFalse(got.isna().any().any())
        self.assertEqual(got.loc[days[0], rain_hours.KEYS].mean().idxmax(), "비 12시")
        self.assertLess(got.loc[days[0], "비 0시"].mean(), 10)
        self.assertLessEqual(rain_hours.tidy(got)[rain_hours.KEYS].max().max(), 60)

    def test_low_and_high(self):
        for q, want in (("내일 서울 최저기온", "내일 서울 최저기온은 -8.0°C쯤"), ("내일 서울 최고기온은 몇 도야?", "내일 서울 최고기온은 1.0°C쯤"), ("오늘 서울 최고기온", "오늘 서울 최고기온은 4.0°C쯤"),
                        ("내일 서울 영하로 떨어져?", "내일 서울은 영하로 내려갈"), ("내일 부산 영하야?", "내일 부산은 영하로 내려가지 않을"), ("내일 서울 일교차", "내일 서울 일교차는 9.0°C쯤"),
                        ("내일 최저기온 제일 낮은 곳", "최저기온이 가장 낮을 곳은 대관령(-14.0°C)"), ("내일 전국 최저기온", "내일 전국 최저기온은")):
            self.assertIn(want, self.say(q)["한줄"], q)
        self.assertIn("최저기온이 2.0°C, 최고기온이 2.5°C 넘게 빗나가지", self.say("내일 서울 최저기온")["답"])
        self.assertIn("최저기온은 -8.0°C, 최고기온은 1.0°C쯤입니다", self.say("내일 서울 추워?")["답"])

    def test_places_past_a_number(self):
        """「이번 주 영하 10도 이하로 내려가는 날 있어?」에 지난 기록으로 답하거나 알아듣지 못하던 것."""
        said = lambda q: self.say(q)["답"]  # noqa: E731
        self.assertIn("기상청 지점 3곳 가운데 1곳입니다. 대관령(-14.0°C)입니다.", said("내일 영하 10도 아래로 내려가는 곳 어디야"))
        self.assertIn("한 곳도 없습니다. 가장 낮을 곳은 대관령(-14.0°C)입니다.", said("내일 영하 20도 아래로 내려가는 곳 있어?"))
        self.assertIn("서울은 12월 27일 최저기온이 영하 8도 아래로 내려갈 것으로 예상합니다", said("내일 서울 영하 8도 아래로 내려가?"))
        self.assertIn("영하 12도 아래로 내려가지 않을 것으로", said("모레 서울 영하 12도 이하로 내려가?"))
        self.assertIn("부산(10.0°C)", said("내일 10도 넘는 곳 어디야"))
        self.assertIsNone(ever.coming("지난주에 영하 10도 아래로 내려간 곳 있어?", self.d, TODAY))
        self.assertIsNone(ever.coming("내일 체감온도 영하 10도 아래인 곳", self.d, TODAY))

    def test_not_taken(self):
        for q in ("열흘 뒤 비 와?", "내일 강남구 비 와?", "내일 비 오면 전기 덜 써?", "내일 습도 높아?"):
            self.assertFalse(self.say(q)["됨"], q)
        self.assertIn("「강남구」 날씨는 따로 없습니다", self.say("내일 강남구 비 와?")["답"])
        self.assertIn("어제 서울에 비나 눈은 오지 않았습니다", self.say("어제 서울 비 왔어?")["답"])
        self.d.sky = pd.DataFrame()
        self.assertIn("아직 받지 못했습니다", self.say("내일 비 와?")["답"])


if __name__ == "__main__":
    unittest.main()
