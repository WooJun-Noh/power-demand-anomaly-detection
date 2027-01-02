"""예보 지도에서 닮은 날을 찾아 지점마다의 기온과 비를 맞히는 모델(part4_forecast/spots_map.py)."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import spots_map as model  # noqa: E402

DAYS = pd.date_range("2026-01-01", periods=240)


def world(seed=0):
    """→ (지도, 실제). 모든 지점의 기온이 먼 격자 하나의 폭을 따라가게 만든다."""
    r = np.random.default_rng(seed)
    x = np.abs(r.normal(size=(len(DAYS), 3, 7, len(model.CELLS)))) + 1
    x[:, :, 0] = 10
    x[:, :, 1] = r.normal(size=(len(DAYS), 1, 1)) * 2 + 8
    y = 10 + 2 * (x[:, 0, 1, :1] - 8) + np.zeros(len(model.SPOTS))
    actual = {k: pd.DataFrame(y, DAYS, model.SPOTS) for k in model.TEMPS} | {k: pd.DataFrame((y > 10).astype(float), DAYS, model.SPOTS) for k in model.RAIN}
    return (x, np.ones(len(DAYS), int), DAYS), actual


class TestSpotsMap(unittest.TestCase):
    def test_finds_what_near_cells_cannot_show(self):
        maps, actual = world()
        target = np.arange(len(DAYS)) >= 200
        got = model.guess(maps, actual, ["기온", "비"], target, ~target)
        real = actual["평균"].to_numpy()[target]
        self.assertLess(np.abs(got["평균"] - real).mean(), .4 * np.abs(real - 10).mean())
        self.assertTrue(((got["비"] >= 0) & (got["비"] <= 100)).all())
        self.assertGreater(got["비"][real > 12].mean(), got["비"][real < 8].mean() + 40)

    def test_later_days_are_not_used(self):
        maps, actual = world()
        target, use = np.arange(len(DAYS)) == 200, np.arange(len(DAYS)) < 200
        first = model.guess(maps, actual, ["기온"], target, use)["평균"]
        changed = {k: v.where((v.index < DAYS[200])[:, None] & np.ones(97, bool), 99.0) for k, v in actual.items()}
        self.assertTrue(np.allclose(first, model.guess(maps, changed, ["기온"], target, use)["평균"]))

    def test_feels_like_only_in_its_season(self):
        maps, actual = world()
        actual[model.COLD] = actual["평균"].where(np.isin(DAYS.month, model.WINTER)[:, None] & np.ones(97, bool))
        got = model.guess(maps, actual, [model.COLD], np.arange(len(DAYS)) >= 110, np.arange(len(DAYS)) < 110)[model.COLD]  # 4월 21일부터
        self.assertFalse(np.isnan(got[:10]).any())
        self.assertTrue(np.isnan(got[10:]).all())

    def test_todays_map_joins_the_bundle(self):
        base = np.load(model.FILE)
        self.assertEqual(base["x"].shape[1:], (7, 4, len(model.FIELDS), len(model.CELLS)))
        n, day = int((base["x"][:, 0, 3, 0, 0] != model.EMPTY).sum()), pd.Timestamp("2027-03-01")
        v = {k: np.full((7, 168), 5.0) for k in ("평균", "최저", *model.sky.CLOCK)} | {"최고": np.full((7, 168), 9.0), "비": np.ones((7, 4, 168))}
        with tempfile.TemporaryDirectory() as tmp:
            path = model.keep(tmp, day, v, {k: v for k in model.sky_mix.SOURCES})
            before = path.read_bytes()
            model.keep(tmp, day, {}, {})  # 한 번 남긴 지도는 고치지 않는다
            self.assertEqual(path.read_bytes(), before)
            x, ahead, days = model.load(tmp, day)
            self.assertEqual(len(model.load(tmp, day - pd.Timedelta(days=1))[0]), n * 7)  # 그날 뒤의 지도는 읽지 않는다
        self.assertEqual(len(x), (n + 1) * 7)
        self.assertEqual((days[-7], days[-1], ahead[-1]), (day, day + pd.Timedelta(days=6), 7))
        self.assertTrue(np.allclose(x[-1, :, 1], 4) and np.allclose(x[-1, :, 3], np.log1p(1), atol=.01))

    def test_a_day_without_the_ai_forecast_uses_three_maps(self):
        day = pd.Timestamp("2027-03-01")
        v = {k: np.full((7, 168), 5.0) for k in ("평균", "최저", *model.sky.CLOCK)} | {"최고": np.full((7, 168), 9.0), "비": np.ones((7, 4, 168))}
        with tempfile.TemporaryDirectory() as tmp:
            model.keep(tmp, day, v, {k: v for k in model.sky_mix.SOURCES if k != "유럽 AI"})
            three = model.load(tmp, day)
            model.keep(tmp, day + pd.Timedelta(days=1), v, {k: v for k in model.sky_mix.SOURCES})
            four = model.load(tmp, day + pd.Timedelta(days=1))
            plain = model.load(tmp, day + pd.Timedelta(days=1), smart=False)
        self.assertEqual((three[0].shape[1], four[0].shape[1]), (3, 4))
        self.assertIn(day, three[2])
        self.assertEqual(len(plain[0]), len(three[0]) + 7)
        self.assertLess(len(four[0]), len(three[0]))  # 셋뿐인 날의 지도는 넷을 쓸 때 빠진다
        self.assertEqual(plain[0].shape[1], 3)
        self.assertGreater(min(x[0].min() for x in (three, four, plain)), -100)  # 빈 자리가 값으로 새지 않는다

    def test_wind_and_damp_maps(self):
        maps, actual = world()
        days, r = DAYS, np.random.default_rng(1)
        damp = r.normal(size=(len(days), 2, len(model.DAMP_FIELDS), len(model.CELLS))) + 5
        damp[:, :, 0] = r.normal(size=(len(days), 1, 1)) * 10 + 60
        damp[3], damp[230] = np.nan, np.nan  # 바람 · 습도 지도가 없는 날
        real = damp[:, 0, 0, :1] + np.zeros(len(model.SPOTS))
        actual = {k: pd.DataFrame(real, days, model.SPOTS) for k in model.WINDS}
        target = np.arange(len(days)) >= 200
        got = model.guess(maps, actual, ["바람"], target, ~target, damp)["습도"]
        self.assertTrue(np.isnan(got[30]).all() and not np.isnan(np.delete(got, 30, 0)).any())
        self.assertLess(np.nanmean(np.abs(got - real[target])), .5 * np.nanmean(np.abs(real[target] - 60)))

    def test_todays_damp_map_joins_the_bundle(self):
        day, shape = pd.Timestamp("2027-03-01"), (1, 7, 8, 3, 168)
        x = np.zeros(shape)
        x[:, :, :, 0], x[:, :, :, 1], x[:, :, :, 2] = 3, 4, 50  # 바람 5m/s, 습도 50%
        x[:, :, 0, 2] = 10
        with tempfile.TemporaryDirectory() as tmp:
            model.keep_damp(tmp, day, {"미국": x, "평균": x})
            self.assertFalse(list((Path(tmp) / "forecast" / "maps").glob("20*.npz")))  # 기온 · 비 지도와 섞이지 않는다
            got = model.damp_of(np.array([1, 1]), pd.DatetimeIndex([day, "2028-01-01"]), tmp)
        self.assertEqual(got[0, 0, :, 0].tolist(), [45, 10, 50, 50, 30, 40])
        self.assertTrue(np.isnan(got[1]).all())

    def test_blend_keeps_what_has_no_answer(self):
        at = pd.MultiIndex.from_product([DAYS[:1], ["서울", "부산"]], names=["날짜", "지점"])
        got = model.blend(pd.DataFrame({"최저": [0.0, 4.0], "큰비": 7.0}, at), pd.DataFrame({"최저": [2.0, np.nan], "아침": 1.0}, at))
        self.assertEqual(got["최저"].tolist(), [1.0, 4.0])
        self.assertEqual(list(got), ["최저", "큰비"])


if __name__ == "__main__":
    unittest.main()
