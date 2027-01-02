"""하루 안의 기온: 내는 것(part4_forecast/day_temps.py)과 답(analyst/ask/hours.py)."""

import json
import re
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.ask import data, hours, sky, web
from part4_forecast import day_temps, sky_mix, spots_sky
from tests.test_ask_page import TODAY, full
from tests.test_sky import grid

ROOT = Path(__file__).resolve().parents[1]
#            0시  3시  6시  9시 12시 15시 18시 21시 아침
STILL = [-1.0, -3, -5, -2, 3, 5, 2, 0, -5]  # 해 뜰 무렵이 가장 추운 날
FALLS = [4.0, 3, 2, 3, 5, 3, -1, -5, 2]  # 낮부터 추워지는 날. 하루 최저는 밤늦게 나온다


def with_hours(d):
    """둘째 날(12/27)만 낮부터 추워진다."""
    days = d.sky.index.get_level_values(0)
    for i, k in enumerate([*hours.CLOCK, hours.MORNING]):
        d.sky[k] = np.where(days == pd.Timestamp("2026-12-27"), FALLS[i], STILL[i])
    d.sky["최저"], d.sky["최고"] = np.where(days == pd.Timestamp("2026-12-27"), -7.0, -5.0), 5.0
    return d


class HoursTest(unittest.TestCase):
    def setUp(self):
        self.d = with_hours(full())
        self.d.sky = data.unpack(data.pack(self.d)).sky  # 화면이 받는 파일을 거친 값으로

    def say(self, q):
        return web.reply(q, self.d, TODAY)

    def test_morning_is_not_the_lowest_of_the_day(self):
        a = self.say("내일 아침 서울 몇 도야?")
        self.assertIn("아침 최저기온은 2.0°C쯤", a["한줄"])
        self.assertIn("밤늦은 때이고, 그때는 -7.0°C까지", a["답"])
        self.assertNotIn("밤늦은", self.say("모레 아침 서울 몇 도야?")["답"])
        for q in ("내일 서울 최저기온", "내일 서울 추워?"):
            self.assertIn("이 최저기온은 아침이 아니라 밤늦게 나올 것으로 봅니다. 아침에는 2.0°C쯤입니다.", self.say(q)["답"], q)
        self.assertNotIn("이 최저기온은", self.say("모레 서울 최저기온")["답"])

    def test_every_part_of_the_day(self):
        for q, want in (("내일 새벽 서울 추워?", "3시 3.0°C, 6시 2.0°C"), ("내일 점심때 서울 추워?", "12시 5.0°C"), ("내일 저녁 서울 기온", "18시 -1.0°C, 21시 -5.0°C"), ("내일 퇴근할 때 서울 추워?", "18시 -1.0°C, 21시 -5.0°C"),
                        ("내일 밤 서울 몇 도까지 떨어져?", "21시 -5.0°C, 자정 -1.0°C"), ("내일 저녁 7시 서울 몇 도야", "19시 서울 기온은 -2.3°C"), ("내일 오후 3시에 서울 추워?", "15시 서울 기온은 3.0°C"),
                        ("내일 몇 시에 제일 추워?", "가장 추울 때는 아침이 아니라 밤늦은 때"), ("모레 서울 몇 시에 제일 추워?", "가장 추울 때는 아침 6시 무렵"), ("내일 서울에서 제일 따뜻한 시간 언제야", "가장 따뜻할 때는 12시 무렵")):
            a = self.say(q)
            self.assertTrue(a["됨"], q)
            self.assertIn(want, a["답"], q)

    def test_midnight_belongs_to_the_next_day(self):
        """「오늘 밤 12시」를 물으면 하루 전체의 값으로 답하던 것. 이튿날 0시의 값이다."""
        for q in ("오늘 밤 12시에 서울 몇 도야", "자정에 서울 몇 도야", "오늘 밤 12시에 몇 도야 서울"):
            self.assertIn("내일 0시 서울 기온은 4.0°C쯤", self.say(q)["답"], q)
        self.assertIn("오늘 19시 서울 기온은", self.say("오늘 저녁 7시 서울 몇 도")["답"])
        self.assertIn("내일 22시 서울 기온은", self.say("내일 밤 10시 서울 몇 도")["답"])
        for q in ("내일 0시 서울 몇 도", "내일 새벽 0시 서울 몇 도야"):  # 0시를 낮 12시로 읽던 것
            self.assertIn("내일 0시 서울 기온은 4.0°C쯤", self.say(q)["답"], q)

    def test_from_one_hour_to_another(self):
        """「3시부터 6시까지 몇 도야?」를 하루 전체로 답하던 것."""
        for q, want in (("내일 오후 3시부터 6시까지 서울 몇 도야?", "15시부터 18시까지 서울 기온은 3.0°C에서 -1.0°C로 내려갈"), ("내일 3시에서 6시 사이 서울 추워?", "15시부터 18시까지 서울 기온은 3.0°C에서 -1.0°C로 내려갈"),
                        ("내일 오전 6시부터 오후 6시까지 서울 기온 어때?", "그사이 가장 따뜻할 때는 12시 무렵(5.0°C)"), ("오늘 밤 9시부터 내일 아침 9시까지 서울 몇 도야?", "21시부터 이튿날 9시까지 서울 기온은 0.0°C에서 3.0°C로 올라갈"),
                        ("모레 새벽 3시부터 6시까지 서울 영하야?", "영하로 내려갈 것으로"), ("내일 낮 12시부터 3시까지 서울 추워?", "12시부터 15시까지 서울 기온은 5.0°C에서 3.0°C로")):
            a = self.say(q)
            self.assertTrue(a["됨"], q)
            self.assertIn(want, a["답"], q)
        self.assertIn("14시 서울 기온은 3.7°C", self.say("내일 낮 2시 서울 몇 도야?")["답"])  # 「낮」 때문에 하루 최고로 답하던 것

    def test_an_hour_stays_inside_the_day(self):
        """세 시간 사이를 이은 값이 그날의 최저보다 낮게 나와, 최저 -6.7°C인 날의 23시를 -6.8°C라 하던 것."""
        self.assertIn("23시 서울 기온은 -2.3°C", self.say("내일 밤 11시 서울 몇 도")["답"])
        self.d.sky["최저"] = -1.0
        self.assertIn("23시 서울 기온은 -1.0°C", self.say("내일 밤 11시 서울 몇 도")["답"])

    def test_the_width_of_that_day_and_place(self):
        """폭이 있는 예보면 그날 · 그곳의 폭을 말하고, 없으면 전국의 폭을 말한다."""
        self.assertIn(f"열에 아홉은 {hours.MISS[hours.MORNING][1]}°C 넘게", self.say("내일 아침 서울 몇 도야?")["답"])
        for i, k in enumerate(day_temps.KEYS):
            self.d.sky[f"{k}폭"] = 5.0 + i / 10
        self.assertIn("열에 아홉은 5.8°C 넘게", self.say("내일 아침 서울 몇 도야?")["답"])
        self.assertIn("열에 아홉은 5.6°C 넘게", self.say("내일 저녁 7시 서울 몇 도")["답"])
        self.assertIn("열에 아홉은 5.8°C 넘게", self.say("내일 밤 서울 몇 도야?")["답"])

    def test_below_zero_is_a_yes_or_no(self):
        for q, want in (("내일 저녁 서울 영하야?", "내일 저녁에 서울은 영하일 것으로"), ("내일 아침에 서울 영하로 떨어져?", "내일 아침에 서울은 영하로 내려가지 않을 것으로"), ("내일 등교할 때 부산 영하야?", "영하로 내려가지 않을 것으로"), ("모레 밤에 서울 영하야?", "영하일 것으로")):
            self.assertIn(want, self.say(q)["한줄"], q)

    def test_several_days_and_places(self):
        self.assertRegex(self.say("이번 주말 아침 서울 추워?")["답"], r"아침 최저기온은 .*-5\.0°C.*2\.0°C")
        self.assertIn("서울", self.say("내일 아침 서울이랑 부산 어디가 더 추워?")["답"])
        self.assertTrue(self.say("내일 아침 제일 추운 곳 어디야?")["됨"])

    def test_other_questions_are_left_alone(self):
        for q in ("내일 아침에 비 와?", "어제 아침 서울 몇 도였어?", "내일 저녁 전기 많이 써?", "내일 낮 최고기온", "내일 아침 미세먼지 어때"):
            got = hours.reply(q, self.d, TODAY)
            self.assertIsNone(got, q)

    def test_without_hours_the_day_low_is_said_to_be_so(self):
        d = full()
        self.assertFalse(hours.ready(d))
        a = web.reply("내일 아침 서울 몇 도야?", d, TODAY)
        self.assertIn("하루 최저기온으로 답합니다", a["알림"])

    def test_this_morning_is_still_a_forecast(self):
        self.assertIn("오늘 잰 기온은 내일 들어와", self.say("오늘 아침 서울 몇 도였어?")["알림"] + self.say("오늘 아침 서울 몇 도였어?")["답"])

    def test_rain_or_snow_by_the_hour_it_falls(self):
        """하루 최저와 최고의 가운데는 영하지만 비는 따뜻한 낮에 온다."""
        at = pd.MultiIndex.from_tuples([(pd.Timestamp("2026-12-27"), "서울")])
        row = lambda chance, temps: pd.DataFrame([[-9.0, 5.0, *chance, *temps]], at, ["최저", "최고", *spots_sky.PARTS, *hours.CLOCK, hours.MORNING])  # noqa: E731
        self.assertEqual(sky.what(row([0, 0, 80, 10], [4, 3, 3, 4, 5, 5, 3, -6, 3])), "비")
        self.assertEqual(sky.what(row([0, 0, 80, 40], [4, 3, 3, 4, 5, 5, 3, -6, 3])), "비나 눈")
        self.assertEqual(sky.what(row([0, 0, 10, 80], [4, 3, 3, 4, 5, 5, -2, -6, 3])), "눈")
        self.assertEqual(sky.what(row([0, 0, 80, 10], [4, 3, 3, 4, 5, 5, 3, -6, 3])[["최저", "최고", *spots_sky.PARTS]]), "눈")  # 시각마다의 값이 없으면 전처럼

    def test_widths_are_the_measured_ones(self):
        t = pd.read_csv(day_temps.SCORE, index_col=["칸", "며칠 뒤"])["폭"]
        self.assertEqual(hours.MISS[hours.MORNING], [round(float(v), 1) for v in t[hours.MORNING]])
        self.assertEqual(hours.MISS["시각"], [round(float(max(t[k, a] for k in hours.CLOCK)), 1) for a in range(1, 8)])

    def test_made_with_the_daily_forecast(self):
        days = pd.date_range("2026-12-27", periods=7)
        first = spots_sky.look(grid(7))
        self.assertTrue(set(day_temps.KEYS) <= set(first))

        def other(temp):
            x = np.full((7, 14, len(spots_sky.GRID)), temp)
            x[:, 10:] = 0
            return sky_mix.look(x)
        plain = spots_sky.predict(first, list(range(1, 8)), days, spots_sky.load_fit())
        run = lambda temp: (lambda more: day_temps.add(sky_mix.mix(plain, first, more, days, sky_mix.load_fit()), first, more, days))({k: other(temp) for k in sky_mix.SOURCES})  # noqa: E731
        cool, warm = run(5.0), run(8.0)
        for t in (cool, warm):
            self.assertFalse(t[day_temps.KEYS].isna().any().any())
            for k in day_temps.KEYS:
                self.assertTrue((t[k] >= t["최저"] - 1e-9).all() and (t[k] <= t["최고"] + 1e-9).all(), k)
        self.assertGreater(warm["15시"].mean(), cool["15시"].mean() + 1)
        wide = [f"{k}폭" for k in day_temps.KEYS]
        self.assertTrue(cool[wide].apply(lambda c: c.between(.8, 15)).all(axis=None))
        self.assertGreater(cool.loc[days[6], wide].mean(axis=None), cool.loc[days[0], wide].mean(axis=None))

    def test_missing_columns_are_added_without_touching_the_rest(self):
        """하루 안의 기온 없이 낸 날은 다음 실행이 그 칸만 더한다."""
        from unittest import mock
        at = pd.MultiIndex.from_product([pd.date_range("2026-12-27", periods=2), ["서울"]], names=["날짜", "지점"])
        old = pd.DataFrame({"최저": [-7.0, -5.0], "최고": 5.0, "비": 40.0}, at)
        new = pd.DataFrame({"최저": -99.0, "최고": 99.0, "비": 0.0} | {k: -8.0 for k in day_temps.KEYS}, at)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "forecast" / "sky" / "2026-12-27.csv"
            path.parent.mkdir(parents=True)
            old.to_csv(path)
            import sys
            sys.path.insert(0, str(ROOT / "part4_forecast"))
            import day_temps as inner
            import rain_hours as inner_rain
            import sky_mix as inner_mix
            with mock.patch.object(sys, "argv", ["x", "--store", tmp, "--date", "2026-12-27"]), mock.patch.object(spots_sky, "download"), mock.patch.object(spots_sky, "look"), mock.patch.object(spots_sky, "predict", return_value=old), \
                    mock.patch.object(inner_mix, "download"), mock.patch.object(inner_mix, "mix"), mock.patch.object(inner, "add", return_value=new), mock.patch.object(inner_rain, "add", side_effect=lambda t, *_: t), mock.patch.object(spots_sky, "with_maps", side_effect=lambda t, *_: t):
                spots_sky.main()
                first = path.read_text(encoding="utf-8")
                spots_sky.main()
            self.assertEqual(path.read_text(encoding="utf-8"), first)
            t = pd.read_csv(path, index_col=["날짜", "지점"], parse_dates=["날짜"])
        self.assertEqual(t[["최저", "최고", "비"]].to_numpy().tolist(), old.to_numpy().tolist())
        self.assertEqual(t["아침"].tolist(), [-7.0, -5.0])  # 앞서 낸 최저 아래로는 가지 않는다

    def test_the_page_loads_the_new_file(self):
        self.assertIn('"analyst/ask/hours.py"', (ROOT / "site" / "worker.js").read_text(encoding="utf-8"))
        run = (ROOT / ".github" / "workflows" / "collect-run.yml").read_text(encoding="utf-8")
        self.assertTrue(re.search(r'head -n 1 "store/forecast/sky/\$DAY\.csv".*grep -q 아침', run))
        self.assertTrue(json.dumps(hours.MISS))


if __name__ == "__main__":
    unittest.main()
