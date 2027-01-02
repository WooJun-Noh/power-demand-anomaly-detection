"""스스로 배우기(learn.py · learn_ways.py): 우연에 속아 방법을 바꾸지 않는지, 나빠지면 되돌리는지, 미래 값을 안 보는지."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def test_small_but_steady_gain_swaps(self):
        s = scores(np.zeros(N))
        for gain, want in ((.004, "새것"), (.0004, "지금")):  # 작아도 날마다 꾸준하면 쌓는다. 있으나 마나 한 차이는 그대로 둔다
            s["새것"] = s["지금"] * (1 - gain) + np.random.default_rng(1).normal(0, .3, N)
            self.assertEqual(learn.replay(s, "지금")[1]["지금"], want)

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

    def test_temperature_starts_with_past_months(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "learn" / "기온"
            folder.mkdir(parents=True)
            pd.DataFrame({learn_ways.LAST: 1.5, "그대로": 1.0}, index=pd.Index(["서울"], name="지점")).to_csv(folder / "2026-12-28.csv")
            learn.save_state(folder, learn.start(learn_ways.LAST) | {"되짚음": "2026-12-27"})
            learn_ways.begin_temp(folder)
            live = pd.read_csv(folder / "2026-12-28.csv", index_col=0)
            self.assertEqual(live.loc["서울", [learn_ways.LAST, "그대로"]].tolist(), [1.5, 1.0])  # 그날 미리 낸 값은 그대로
            self.assertEqual(set(live), set(learn_ways.TEMP))
            (folder / "2026-12-28.csv").unlink()
            learn_ways.begin_temp(folder)
            self.assertFalse((folder / "2026-12-28.csv").exists())  # 한 번만 넣음
            plain = pd.concat({pd.Timestamp(f.stem): pd.read_csv(f, index_col=0)["그대로"] for f in folder.glob("20*.csv")})
            more = learn_ways.temp_shift(folder, "2026-12-28", plain + 1)  # 모든 지점에서 1도씩 낮게 예상했다면
            self.assertEqual(len(more), 97)
            self.assertTrue(np.allclose(more, .65))
            self.assertEqual(learn.turn(folder, plain + 1, 50, "2026-12-28", "그대로"), learn_ways.SMART_LAST)
            self.assertEqual(learn.summary(tmp, "2026-12-28")["기온"]["되짚은 날"], 118)
            for f in folder.glob("20*.csv"):  # 다른 예보를 못 받은 날은 건너뛴다
                pd.read_csv(f, index_col=0)[["그대로"]].to_csv(f)
            self.assertEqual(learn_ways.temp_shift(folder, "2026-12-28", plain + 1, learn_ways.MIXED), 0.0)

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
        self.assertAlmostEqual(learn_ways.level(e[learn_ways.NET_MIX]), .125)

    def test_cold_and_hot_hints(self):
        """추위와 더위 힌트는 난방 · 냉방이 필요한 만큼의 온도이고, 달라고 할 때만 들어간다."""
        import neural
        t = pd.DataFrame(1.0, pd.date_range("2026-01-01", periods=3, freq="h"),
                         [*neural.AS_RATIO, neural.UNIT, *neural.TEMPS, "요일", "휴일 종류", "시각"])
        t["예보 기온"] = [-3.0, 15.0, 30.0]
        x = neural.prepare(t, degrees=True)
        self.assertEqual(x["예보 기온 추위"].tolist(), [15, 0, 0])
        self.assertEqual(x["예보 기온 더위"].tolist(), [0, 0, 8])
        self.assertEqual(neural.prepare(t).columns.tolist(), [c for c in x if not c.endswith((" 추위", " 더위"))])

    def test_two_nets_are_averaged_then_fixed(self):
        """두 신경망을 반씩 섞고 빗나간 만큼 고친다. 필요한 모델만 학습한다."""
        t = pd.DataFrame({"수요": 0.0}, pd.date_range("2027-01-05", periods=24, freq="h"))
        asked = []

        class Pool:
            def __init__(self, n): pass
            def __enter__(self): return self
            def __exit__(self, *a): pass
            def map(self, f, jobs):
                asked.extend(k for k, *_ in jobs)
                return [pd.Series(100.0 if k == "신경망" else 120.0, t.index) for k, *_ in jobs]
        errors = {learn_ways.NET_MIX: pd.DataFrame({"하루": .1}, index=pd.date_range("2026-12-28", periods=8))}
        with mock.patch.object(learn_ways, "ProcessPoolExecutor", Pool):
            out = learn_ways.demand(t, t, [learn_ways.NET_MIX], errors)
        self.assertEqual(sorted(asked), ["신경망", "신경망(추위 · 더위)"])
        self.assertTrue(np.allclose(out[learn_ways.NET_MIX], 110 * 1.05))
        asked.clear()
        with mock.patch.object(learn_ways, "ProcessPoolExecutor", Pool):
            out = learn_ways.demand(t, t, [learn_ways.SUN_LAST], {learn_ways.SUN_LAST: errors[learn_ways.NET_MIX]})
        self.assertEqual(sorted(asked), sorted(f"{k}#{i}" for k in learn_ways.SUN_NETS for i in range(learn_ways.TURNS)))
        self.assertTrue(np.allclose(out[learn_ways.SUN_LAST], 120 * 1.05))
        self.assertEqual(learn_ways.possible(t, learn_ways.SUN_LAST), learn_ways.NET_MIX)  # 햇빛 예보를 못 받은 날
        self.assertEqual(learn_ways.possible(t, learn_ways.WIDE_LAST), learn_ways.NET_MIX)
        import sun_hints
        sunny = t.join(pd.DataFrame(1.0, t.index, sun_hints.HINTS))
        self.assertEqual(learn_ways.possible(sunny, learn_ways.WIDE_LAST), learn_ways.SUN_LAST)  # 전국의 햇빛만 못 받은 날
        self.assertEqual(learn_ways.possible(sunny, learn_ways.ALIKE), learn_ways.SUN_LAST)
        full = sunny.join(pd.DataFrame(1.0, t.index, sun_hints.WIDE))
        self.assertEqual(learn_ways.possible(full, learn_ways.WIDE_LAST), learn_ways.WIDE_LAST)
        self.assertEqual(learn_ways.possible(full, learn_ways.ALIKE), learn_ways.ALIKE)
        self.assertEqual(learn_ways.possible(sunny, learn_ways.HOURLY), learn_ways.SUN_LAST)
        self.assertEqual(learn_ways.possible(sunny, learn_ways.AI_SUN), learn_ways.SUN_LAST)
        self.assertEqual(learn_ways.possible(full, learn_ways.AI_SUN), learn_ways.HOURLY)
        self.assertEqual(learn_ways.possible(full.join(pd.DataFrame(1.0, t.index, sun_hints.SMART)), learn_ways.AI_SUN), learn_ways.AI_SUN)

    def test_share_by_hour(self):
        """새벽에는 닮은 날 모델이, 낮에는 신경망이 맞으면 몫이 그쪽으로 반만 옮겨 간다. 그날의 실제 값은 보지 않는다."""
        t = pd.date_range("2027-01-01", periods=24 * 60, freq="h", name="시각")
        real = pd.Series(100.0, t)
        dawn = t.hour < 6
        net, near = real + np.where(dawn, 10.0, 0), real - np.where(dawn, 0, 10.0)
        share = learn_ways.hour_share(net, near, real)
        self.assertEqual(share.tolist(), [.75] * 6 + [.25] * 18)
        self.assertEqual(learn_ways.hour_share(net[:24 * 20], near[:24 * 20], real[:24 * 20]).tolist(), [.5] * 24)  # 한 달이 안 되면 반씩
        walked = learn_ways.walk_by_hour(net, near, real)
        other = real.copy()
        other["2027-02-20":] = 900.0
        pd.testing.assert_series_equal(walked[:"2027-02-20"], learn_ways.walk_by_hour(net, near, other)[:"2027-02-20"])
        self.assertAlmostEqual(walked["2027-02-20 01:00"], 102.5)
        with tempfile.TemporaryDirectory() as tmp:
            for d, g in pd.DataFrame({learn_ways.WIDE: net, learn_ways.ALIKE: (net + near) / 2}).groupby(t.normalize()):
                g.to_csv(Path(tmp) / f"{d:%Y-%m-%d}.csv")
            np.testing.assert_allclose(learn_ways.past_share(Path(tmp), "2027-03-02", real), share)
            self.assertEqual(set(learn_ways.past_share(Path(tmp), "2027-01-10", real)), {.5})

    def test_alike(self):
        """닮은 날 모델은 요일과 날씨에 따라 달라지는 수요를 배우고, 그날과 그 뒤의 수요는 보지 않는다."""
        import alike
        import neural
        index = pd.date_range("2025-01-01", "2025-07-19 23:00", freq="h")
        day = (index.normalize() - index[0]).days.to_numpy()
        warm = 15 + 10 * np.sin(day / 9)
        t = pd.DataFrame(1.0, index, [*neural.AS_RATIO, neural.UNIT, "휴일 종류", "공휴일"])
        t[["휴일 종류", "공휴일"]] = 0.0
        t["요일"], t["시각"] = index.dayofweek, index.hour
        t["예보 기온"] = warm + index.hour / 10
        t["예보 하루 평균 기온"] = t["어제 예보 기온"] = warm
        t[neural.UNIT] = 60000.0
        t["수요"] = 60000 * (1 - .2 * (index.dayofweek >= 5) + .01 * (warm - 15) + .05 * np.sin(index.hour / 24 * 2 * np.pi))
        days = pd.date_range("2025-07-13", "2025-07-19")
        got = alike.predict_days(t, days)
        self.assertEqual(len(got), 168)
        self.assertLess((got / t["수요"].reindex(got.index) - 1).abs().max(), .02)
        other = t.copy()
        other.loc["2025-07-15":, "수요"] *= 2
        pd.testing.assert_series_equal(alike.predict_days(other, days)[:"2025-07-15"], got[:"2025-07-15"])
        pd.testing.assert_series_equal(alike.fit_predict(t[:"2025-07-12"], t["2025-07-13":"2025-07-13"]), got["2025-07-13"], check_names=False, check_freq=False)
        self.assertEqual(set(pd.read_csv(alike.FILE, index_col=0).index), {*(g for g, _ in alike.GROUPS), *alike.MODEL})

    def test_each_net_sees_only_its_own_hints(self):
        import neural
        import sun_hints
        t = pd.DataFrame(1.0, pd.date_range("2027-01-05", periods=24, freq="h"), ["수요", *sun_hints.HINTS, *sun_hints.WIDE]).join(pd.DataFrame(2.0, pd.date_range("2027-01-05", periods=24, freq="h"), sun_hints.SMART))
        seen = {}
        with mock.patch.object(neural, "fit_predict", lambda past, today, degrees, turn: seen.update({(degrees, turn): (set(past), set(today), today["많은 곳 시각"].iloc[0] if "많은 곳 시각" in today else None)})):
            for turn, kind in enumerate(("신경망", learn_ways.SUN_NETS[0], learn_ways.WIDE_NETS[0], learn_ways.AI_NETS[0])):
                learn_ways._demand_part((f"{kind}#{turn}", t, t))
        every = {"수요", *sun_hints.HINTS, *sun_hints.WIDE}
        for turn, (w, sun) in enumerate((({"수요"}, None), ({"수요", *sun_hints.HINTS}, None), (every, 1), (every, 2))):  # 마지막은 같은 칸에 AI 예보까지 섞은 햇빛을 본다
            self.assertEqual(seen[False, turn], (w, w, sun))

    def test_new_way_is_added_to_days_already_made(self):
        """되짚은 예측을 넣을 때, 그날 미리 내 둔 값은 그대로 두고 없던 방법의 칸만 더한다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            day = pd.read_csv(Path(learn_ways.__file__).with_name("learn_demand.csv"), index_col="시각", parse_dates=True).index[-1].normalize()
            pd.DataFrame({learn_ways.NET: 1}, pd.date_range(day, periods=24, freq="h", name="시각")).to_csv(folder / f"{day:%Y-%m-%d}.csv")
            learn.save_state(folder, learn.start(learn_ways.NET_MIX) | {"되짚음": "2026-12-26"})
            learn_ways.begin_demand(folder)
            got = pd.read_csv(folder / f"{day:%Y-%m-%d}.csv", index_col=0)
            self.assertTrue((got[learn_ways.NET] == 1).all())
            self.assertTrue((got[learn_ways.AI_SUN] > 30000).all())
            self.assertNotIn(learn_ways.ALIKE, got)  # 그날은 새 방법만 되짚었다
            self.assertTrue((pd.read_csv(folder / "2026-12-20.csv", index_col=0)[learn_ways.ALIKE] > 30000).all())
            self.assertEqual(learn.load_state(folder, "")["지금"], learn_ways.DEMAND_FIRST)

    def test_sun_hints(self):
        """여섯 시간 평균을 세 시간씩으로 풀고, 그날 뒤의 예보는 보지 않는다."""
        import sun_hints
        days = pd.date_range("2026-06-01", periods=10)
        g = pd.DataFrame(20.0, days, [f"기온_{h:02d}" for h in range(0, 24, 3)] + sun_hints.COLUMNS)
        g[["햇빛_06", "햇빛_21"]], g["햇빛_12"], g["햇빛_15"] = 0.0, 600.0, 400.0  # 오전에 맑고 오후에 흐린 날
        index = pd.date_range(days[0], periods=240, freq="h")
        x = pd.Series(60000.0 + 100 * index.hour + 1000 * (index.normalize() - days[0]).days, index)  # 하루에 1,000MW씩 오르는 수요
        h = sun_hints.hints(index, g, x)
        self.assertEqual(list(h), sun_hints.HINTS)
        self.assertEqual(h.at[pd.Timestamp("2026-06-09 10:00"), "햇빛 시각"], 600)
        self.assertEqual(h.at[pd.Timestamp("2026-06-09 13:00"), "햇빛 시각"], 200)
        self.assertEqual(h.at[pd.Timestamp("2026-06-10 10:00"), "어제 밤 - 지난주 밤"], 7000)
        self.assertEqual(h.at[pd.Timestamp("2026-06-10 10:00"), "어제 밤 이음"], 7000 - 6000)  # 지난주 + 7,000과 어제의 차이
        self.assertFalse(h["2026-06-09":].isna().any(axis=None))
        later, y = g.copy(), x.copy()
        later.loc["2026-06-10"] += 9
        y["2026-06-09":] += 5000  # 9일의 힌트는 9일의 수요를 모른다
        pd.testing.assert_frame_equal(h[:"2026-06-09"], sun_hints.hints(index, later, y)[:"2026-06-09"])

    def test_way_that_was_dropped_is_never_chosen(self):
        days = pd.date_range("2026-08-01", periods=100)
        s = pd.DataFrame({"가": 100.0, "나": 80.0}, days) + np.random.default_rng(0).normal(0, 1, (100, 2))
        self.assertEqual(learn.step(s, learn.start("가"), "2026-11-10")["지금"], "나")
        self.assertEqual(learn.step(s, learn.start("가") | {"그만둠": ["나"]}, "2026-11-10")["지금"], "가")

    def test_vacation(self):
        """휴가철은 8월 2일을 꼭대기로 앞뒤 열엿새이고, 해마다 같으며, 다른 철에는 모두 0이다."""
        import sun_hints
        v = sun_hints.vacation(pd.to_datetime(["2026-08-02 13:00", "2026-07-25", "2026-08-09", "2027-08-02", "2026-12-31", "2026-07-17", "2026-08-25"], format="mixed"))
        self.assertEqual(list(v), sun_hints.VACATION)
        self.assertEqual(v["휴가철"].tolist(), [1, .5, 1 - 7 / 16, 1, 0, 0, 0])
        self.assertEqual(v["지난주 휴가철"].tolist(), [1 - 7 / 16, 1 / 16, 1, 1 - 7 / 16, 0, 0, 0])
        self.assertEqual(v["휴가 한가운데"].tolist(), [1, 0, 1, 1, 0, 0, 0])
        self.assertEqual(v.iloc[4].tolist(), [0, 0, 0, 0])

    def test_wide_hints(self):
        """전국의 햇빛을 시각마다 펴고, 며칠 뒤를 볼 때 「어제」 자리에는 그때 아는 마지막 날의 예보를 쓴다."""
        import sun_hints
        days = pd.date_range("2026-06-01", periods=12)
        w = pd.DataFrame(0.0, days, sun_hints.WIDE_COLUMNS)
        w["많은 곳_12"] = range(12)
        w["곳20_12"] = 5.0
        index = pd.date_range(days[0], periods=288, freq="h")
        h = sun_hints.wide_hints(index, w)
        self.assertEqual(list(h), sun_hints.WIDE)
        at = pd.Timestamp("2026-06-10 13:00")
        self.assertEqual(h.loc[at, ["많은 곳 시각", "많은 곳 이은", "많은 곳 이은 - 어제", "많은 곳 이은 - 지난주", "많은 곳 하루 - 어제", "곳20 이은"]].tolist(), [9, 9, 1, 7, .5, 5])
        self.assertEqual(h.at[pd.Timestamp("2026-06-10 02:00"), "많은 곳 시각"], 0)
        far = sun_hints.wide_hints(index, w + 100, w, 3)
        self.assertEqual(far.at[at, "많은 곳 이은 - 어제"], 103)
        self.assertTrue(sun_hints.wide_hints(index, w.drop(days[4]).asfreq("D")).loc["2026-06-05"].isna().any(axis=None))
        old = sun_hints.load_wide()
        self.assertEqual(old.index[0], pd.Timestamp("2022-01-01"))
        self.assertFalse(old[:"2026-12-24"].isna().any(axis=None))

    def test_price_starts_with_new_way_unless_it_has_moved(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            learn.save_state(folder, learn.start(learn_ways.PRICE[0]))
            learn_ways.begin_price(folder)
            self.assertEqual(learn.load_state(folder, "")["지금"], learn_ways.PRICE_FIRST)
            days = sorted(folder.glob("20*.csv"))
            self.assertEqual(len(days), learn.WINDOW)
            self.assertEqual(set(pd.read_csv(days[0], index_col=0)), set(learn_ways.PRICE) - {learn_ways.STALE})
            learn.save_state(folder, learn.start(learn_ways.PRICE[0]) | {"기록": [{"일": "되돌림"}]})
            learn_ways.begin_price(folder)
            self.assertEqual(learn.load_state(folder, "")["지금"], learn_ways.PRICE[0])  # 스스로 바꾼 것은 건드리지 않음

    def test_demand_starts_with_past_months(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "learn" / "수요"
            learn.save_state(folder, learn.start(learn_ways.LAST))
            mine = folder / "2026-12-26.csv"
            mine.write_text("시각,두 모델 평균\n2026-12-26 00:00:00,1\n", encoding="utf-8")
            learn_ways.begin_demand(folder)
            self.assertEqual(len(list(folder.glob("20*.csv"))), learn.WINDOW + 2)  # 끝의 이틀은 가장 나중에 더한 방법만
            self.assertIn(",1,", mine.read_text(encoding="utf-8"))  # 미리 내 둔 예측은 덮지 않음
            self.assertEqual(learn.load_state(folder, "")["되짚음"], "2027-01-01")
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
