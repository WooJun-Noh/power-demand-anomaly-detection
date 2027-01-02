"""며칠 뒤 예측: 그때 모르는 수요가 힌트에 섞이지 않는지, 앞날을 묻는 말을 맞게 읽는지 본다."""

import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "part4_forecast"))

from analyst import today as home  # noqa: E402
from analyst.ask import ahead, data, web  # noqa: E402
from part4_forecast import week_top  # noqa: E402

TODAY = date(2026, 12, 26)  # 토요일


def week_frame(first="2026-12-27", days=6):
    idx = pd.date_range(first, periods=24 * days, freq="h")
    return pd.DataFrame({"예측": 60000 + idx.hour * 100.0 + (idx.day == 29) * 9000, "오차율(%)": 2.5, "최대 폭(%)": 5.0}, index=idx)


class TableTest(unittest.TestCase):
    def test_no_future_demand(self):
        import sun_hints
        import week_ahead
        rng = np.random.default_rng(0)
        idx = pd.date_range("2025-03-01", "2025-05-31 23:00", freq="h")
        x = pd.Series(rng.normal(60000, 5000, len(idx)), idx)
        cols = [f"기온_{h:02d}" for h in range(0, 24, 3)] + ["일사_03_09", "일사_09_15", "일사_15_21"] + sun_hints.COLUMNS + sun_hints.WIDE_COLUMNS
        days = pd.date_range("2025-03-01", "2025-05-31")
        gfs = pd.DataFrame(rng.normal(10, 3, (len(days), len(cols))), days, cols)
        target = pd.Timestamp("2025-05-20")
        for a in week_ahead.DAYS:
            known = target - pd.Timedelta(days=a)  # 이날까지의 수요와 하루 뒤 예보만 안다
            y, near = x.copy(), gfs.copy()
            y[known + pd.Timedelta(days=1):] = 1.0
            near[known + pd.Timedelta(days=1):] = 99.0
            one, two = (week_ahead.make_table(v, gfs, n, a).loc["2025-05-20"].drop(columns="수요") for v, n in ((x, gfs), (y, near)))
            self.assertFalse(one.isna().any().any(), a)
            self.assertLessEqual({*sun_hints.HINTS, *sun_hints.WIDE}, set(one))
            pd.testing.assert_frame_equal(one, two)
            self.assertEqual(one["어제 같은 시각"].iloc[5], x[known + pd.Timedelta(hours=5)])

    def test_ai_sunlight_takes_the_place(self):
        import sun_hints
        import week_ahead
        days, wide, ai = pd.date_range("2026-06-01", periods=3), sun_hints.WIDE_COLUMNS, sun_hints.SMART_COLUMNS
        gfs = pd.DataFrame(1.0, days, wide).join(pd.DataFrame(2.0, days, ai)).assign(기온_00=5.0)
        row = lambda v: dict.fromkeys(wide, 3.0) | dict.fromkeys(ai, v) | {"기온_00": 6.0}  # noqa: E731
        past, ahead = week_ahead.smart(gfs, {2: row(4.0), 3: row(float("nan"))})
        self.assertTrue((past[wide] == 2).all(axis=None) and (past["기온_00"] == 5).all())
        self.assertEqual([set(w) for w in ahead.values()], [{*wide, "기온_00"}] * 2)
        self.assertEqual([ahead[a][wide[0]] for a in (2, 3)], [4, 3])  # 못 받은 날은 그대로
        past, ahead = week_ahead.smart(gfs, {2: dict.fromkeys(wide, 3.0)})
        self.assertTrue((past[wide] == 1).all(axis=None) and not set(ai) & set(past))
        self.assertEqual(ahead[2], dict.fromkeys(wide, 3.0))

    def test_shares(self):
        import week_ahead
        for way in week_ahead.WAYS:
            for a in week_ahead.DAYS:
                self.assertAlmostEqual(sum(week_ahead.shares(way, a).values()), 1)
        self.assertEqual([week_ahead.shares("새 방법", a)["나무"] for a in (2, 3, 4)], [.15, .2, .25])
        self.assertEqual([week_ahead.shares(week_ahead.CITY, a)["나무"] for a in (2, 3, 4)], [.3, .4, .5])
        self.assertEqual(week_ahead.shares("전 방법", 2)["나무"], .5)

    def test_falls_back_without_sun(self):
        """전국의 햇빛이나 습도를 하루라도 못 받으면 그것 없이 낸다."""
        from unittest import mock

        import sun_hints
        import week_ahead
        day = pd.Timestamp("2025-05-20")
        idx = pd.date_range("2025-03-01", day - pd.Timedelta(hours=1), freq="h")
        x = pd.Series(60000 + idx.hour * 100.0, idx)
        days = pd.date_range("2025-03-01", day)
        base = [f"기온_{h:02d}" for h in range(0, 24, 3)] + ["일사_03_09", "일사_09_15", "일사_15_21"]
        gfs = pd.DataFrame(10.0, days, base + sun_hints.COLUMNS + sun_hints.WIDE_COLUMNS)
        used = []

        def mix(jobs, ways, days):
            used.append(ways[0])
            return [rows["지난주 같은 시각"] for _, rows in jobs]
        with mock.patch.object(week_ahead, "mix", mix):
            full = {a: dict.fromkeys(gfs, 10.0) for a in week_ahead.DAYS}
            week, way = week_ahead.predict(x, gfs, full, day, {"새 방법": .01, "전 방법": .02})
            self.assertEqual((len(week), way, week["모델"].iloc[0]), (144, "새 방법", 60600))
            seen = []

            def ask(frame):  # 미리 학습된 모델은 오늘부터의 수요를 보지 못하고, 답이 있는 시각만 10% 섞인다
                seen.append(frame)
                return pd.Series(50000.0, week.index[:24])
            mixed, way = week_ahead.predict(x, gfs, full, day, {"새 방법": .01}, ask)
            self.assertEqual((way, mixed["모델"].iloc[0], mixed["모델"].iloc[30]), ("새 방법 · 큰 모델 있음", 59540, week["모델"].iloc[30]))
            frame = seen[0]
            self.assertEqual((frame["수요"].last_valid_index(), len(frame[day:]), pd.infer_freq(frame.index)), (day - pd.Timedelta(hours=1), 168, "h"))
            self.assertFalse(frame[day:].drop(columns="수요").isna().any(axis=None))
            pd.testing.assert_frame_equal(week_ahead.predict(x, gfs, full, day, {"새 방법": .01}, lambda frame: None)[0], week)
            full[5] = dict.fromkeys(base + sun_hints.COLUMNS, 10.0)
            self.assertEqual(week_ahead.predict(x, gfs, full, day, {})[1], week_ahead.CITY)
            full[4] = dict.fromkeys(base, 10.0)
            week, way = week_ahead.predict(x, gfs, full, day, {"새 방법": .01, "전 방법": .02})
            self.assertEqual((way, week["모델"].iloc[0]), ("전 방법", 61200))
        self.assertEqual(used, ["새 방법", "새 방법", "새 방법", week_ahead.CITY, "전 방법"])

    def test_saved_sun_must_be_from_last_night(self):
        import sun_hints
        import week_ahead
        day = pd.Timestamp("2026-12-31")
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(week_ahead.saved_sun(Path(tmp), day).empty)
            (Path(tmp) / "solar_forecast").mkdir()
            pd.DataFrame(1.0, pd.date_range(day, periods=6, name="날짜"), sun_hints.WIDE_COLUMNS).to_csv(Path(tmp) / "solar_forecast" / "far_weather.csv")
            self.assertEqual(len(week_ahead.saved_sun(Path(tmp), day)), 6)
            self.assertTrue(week_ahead.saved_sun(Path(tmp), day + pd.Timedelta(days=1)).empty)


    def test_again_knows_only_until_then(self):
        """다시 낼 때는 그 시각까지의 수요만 쓰고, 오늘 남은 시간은 고친 예측으로 채운다."""
        from unittest import mock

        import week_ahead
        day = pd.Timestamp("2026-12-29")
        real = pd.Series(60000.0, index=pd.date_range("2026-12-01", day + pd.Timedelta(hours=11), freq="h"))
        got = {}

        def predict(x, gfs, weather, tomorrow, more, ask):
            got.update(x=x, gfs=gfs, weather=weather, tomorrow=tomorrow)
            return pd.DataFrame({"모델": 1}, index=pd.date_range(tomorrow, periods=24, freq="h", name="시각")), "새 방법"
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(week_ahead, "predict", predict), \
                mock.patch.object(week_ahead.live, "known", lambda recent, path: (recent, pd.DataFrame({"기온_00": 1.0}, pd.date_range("2026-12-01", "2026-12-30")))):
            root = Path(tmp)
            (root / "forecast" / "weather").mkdir(parents=True)
            self.assertEqual(week_ahead.again(root, day, 12, real), "자정 예측이 없음")
            pd.DataFrame({"모델": 58000}, index=pd.date_range(day, periods=24, freq="h", name="시각")).to_csv(root / "forecast" / "2026-12-29.csv")
            pd.DataFrame({"기온_00": [2.0, 3.0]}, index=pd.DatetimeIndex(["2026-12-30", "2026-12-31"], name="날짜")).to_csv(root / "forecast" / "weather" / "2026-12-29.csv")
            self.assertEqual(week_ahead.again(root, day, 12, real[:-1]), "11시 수요가 아직 없음")
            self.assertTrue(week_ahead.again(root, day, 12, real).startswith("다시 예측함"))
            self.assertTrue(week_ahead.again(root, day, 12, real).startswith("이미 있음"))
        self.assertEqual((got["tomorrow"], got["weather"], got["gfs"].index[-1]), (pd.Timestamp("2026-12-30"), {1: {"기온_00": 2.0}}, day))
        self.assertEqual(got["x"].index[-1], day + pd.Timedelta(hours=23))
        self.assertTrue((got["x"][:day + pd.Timedelta(hours=11)] == 60000).all())
        self.assertTrue(got["x"][day + pd.Timedelta(hours=12):].between(58500, 60500).all())


class ReadTest(unittest.TestCase):
    def test_days(self):
        d = lambda m, n: date(2027 if m == 1 else 2026, m, n)  # noqa: E731
        for q, a, b in (("내일 수요", d(12, 27), d(12, 27)), ("내일모레 수요", d(12, 28), d(12, 28)), ("글피 수요", d(12, 29), d(12, 29)),
                        ("다음 주 화요일 수요", d(12, 29), d(12, 29)), ("다음 주 수요", d(12, 28), d(1, 3)), ("사흘 뒤 수요", d(12, 29), d(12, 29)),
                        ("앞으로 일주일 예측", d(12, 27), d(1, 2)), ("이번 주말 예측", d(12, 27), d(12, 27)), ("월요일에 얼마나 쓸까", d(12, 28), d(12, 28)),
                        ("1월 1일 수요 예측", d(1, 1), d(1, 1)), ("다음 주 월요일이랑 화요일", d(12, 28), d(12, 29)), ("내일이랑 모레", d(12, 27), d(12, 28))):
            self.assertEqual(ahead.find(q, TODAY)[:2], (a, b), q)

    def test_past_is_not_ahead(self):
        for q in ("이번 주 수요 지난주보다 늘었어?", "월요일 평균 수요", "12월 25일 수요 예측", "어제 수요", "지난주 화요일 수요", "2025년 12월 28일 예측", "다음 달 수요"):
            self.assertIsNone(ahead.find(q, TODAY), q)


class AnswerTest(unittest.TestCase):
    def setUp(self):
        self.data = data.load()
        self.data.week = week_frame()

    def test_answers(self):
        r = web.reply("모레 저녁 7시 수요", self.data, TODAY)
        self.assertTrue(r["답"].startswith("19시 예측값은 61,900MW입니다."), r["답"])
        last = week_frame().index[0].normalize() - pd.Timedelta(days=7)
        d = replace(self.data, demand=pd.Series(80000.0, index=pd.date_range(last, periods=48, freq="h")))
        self.assertIn("일주일 전 같은 요일의 최대(80,000MW)보다", web.reply("내일 전기 많이 쓸까 적게 쓸까", d, TODAY)["답"])
        r = web.reply("다음 주에 전기 제일 많이 쓸 날은?", self.data, TODAY)
        self.assertIn("12월 29일(화) 23시에 전기를 가장 많이 쓸 것으로 예측합니다. 약 71,300MW", r["답"])
        self.assertIn("~2027년 1월 1일", r["읽은 뜻"])  # 예측이 없는 날은 뺀다
        self.assertEqual(r["그래프"][0]["제목"], "앞으로의 전력수요 예측")

    def test_holiday_is_compared_with_a_working_day(self):
        """2027년 1월 1일을 크리스마스와 견주어 「2.8% 적다」고 하던 것. 공휴일은 바로 앞의 평일과, 평일은 공휴일이 아닌 같은 요일과 견준다."""
        hours = pd.date_range("2026-12-14", "2026-12-31 23:00", freq="h")
        d = replace(self.data, week=week_frame("2027-01-01", 8), demand=pd.Series(80000.0 + 100 * hours.day, index=hours))
        said = lambda q, today=date(2026, 12, 31): web.reply(q, d, today)["답"]  # noqa: E731
        got = said("내일 전기 많이 쓸까 적게 쓸까")
        self.assertIn("공휴일(새해 첫날)이라 평일보다 전기를 덜 쓸 것으로", got)
        self.assertIn("평일인 12월 31일(목)의 최대(83,100MW)보다", got)
        self.assertNotIn("일주일 전", got)
        self.assertIn("공휴일이 아니었던 12월 18일(금)의 최대(81,800MW)보다", said("1월 8일 전기 많이 쓸까", date(2027, 1, 7)))

    def test_refuses(self):
        for q in ("열흘 뒤 수요", "모레 전기값", "내일 서울 수요", "모레 날씨", "다음 달 수요", "모레 비트코인"):
            self.assertFalse(web.reply(q, self.data, TODAY)["됨"], q)

    def test_pack(self):
        got = data.unpack(data.pack(self.data)).week
        pd.testing.assert_frame_equal(got, self.data.week, check_freq=False)


class FileTest(unittest.TestCase):
    def test_width_and_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "forecast" / "week"
            folder.mkdir(parents=True)
            week_frame()[["예측"]].rename(columns={"예측": "모델"}).to_csv(folder / "2026-12-26.csv", index_label="시각")
            w = week_top.latest(tmp)
            table = pd.read_csv(week_top.FILE, index_col="며칠 뒤")
            self.assertEqual(w["최대 폭(%)"].iloc[0], table.at[2, "최대 폭(%)"])   # 자정에 본 내일은 이틀 뒤
            self.assertEqual(w["최대 폭(%)"].iloc[-1], table.at[7, "최대 폭(%)"])
            again = folder / "again"
            again.mkdir()
            new = pd.read_csv(week_top.AGAIN, index_col=["낸 때", "며칠 뒤"])["최대 폭(%)"]
            for hour, days, value in ((12, 1, 1.0), (21, 6, 2.0)):
                week_frame(days=days)[["예측"]].rename(columns={"예측": "모델"}).assign(모델=value).to_csv(again / f"2026-12-26_{hour}.csv", index_label="시각")
                w = week_top.latest(tmp)
                self.assertEqual((len(w), w["예측"].iloc[0], w["최대 폭(%)"].iloc[0]), (144, value, new[hour, 1]))
                self.assertEqual(w["예측"].iloc[-1] == 2.0, hour == 21)
            self.assertEqual(w["최대 폭(%)"].iloc[-1], new[21, 6])
            rows = home.week(tmp, pd.Timestamp("2026-12-28 09:00"))
            self.assertEqual([r[0] for r in rows], ["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"])  # 지난 날과 오늘은 뺀다


if __name__ == "__main__":
    unittest.main()
