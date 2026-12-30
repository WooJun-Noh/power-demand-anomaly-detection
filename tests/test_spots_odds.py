"""예보 지도에서 닮은 날을 찾아 안개와 눈의 확률을 내는 모델(part4_forecast/spots_odds.py)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import fog_ahead  # noqa: E402
import snow_ahead  # noqa: E402
import spots_odds as model  # noqa: E402

DAYS = pd.date_range("2026-01-01", periods=240)


def world():
    """첫 지도가 넓게 높은 날에만 안개가 낀다. 지점은 셋."""
    r = np.random.default_rng(0)
    level = r.normal(size=(len(DAYS), 1))
    maps = {"시정": level + r.normal(size=(len(DAYS), 20)) * .3, "딴것": r.normal(size=(len(DAYS), 20))}, np.ones(len(DAYS), int), DAYS
    return maps, pd.DataFrame(np.repeat(level > .5, 3, axis=1).astype(float), DAYS, ["가", "나", "다"])


class TestOdds(unittest.TestCase):
    def test_finds_days_alike(self):
        maps, real = world()
        got = model.forecast(maps, real, DAYS[200], [1, 2])
        self.assertEqual(list(got.index), [(DAYS[200], s) for s in "가나다"])
        target = np.arange(len(DAYS)) >= 200
        p, y = model.guess(maps, real, target, ~target), real.to_numpy()[target] > 0
        self.assertTrue(((p >= 0) & (p <= 100)).all())
        self.assertGreater(p[y].mean(), p[~y].mean() + 40)

    def test_later_days_are_not_used(self):
        maps, real = world()
        changed = pd.concat([real[real.index < DAYS[200]], 1 - real[real.index >= DAYS[200]]])
        pd.testing.assert_series_equal(model.forecast(maps, real, DAYS[200], [1]), model.forecast(maps, changed, DAYS[200], [1]))

    def test_without_todays_map(self):
        maps, real = world()
        p = pd.Series([10.0, 30], pd.MultiIndex.from_product([[DAYS[0]], ["가", "나"]]))
        self.assertIsNone(model.forecast(maps, real, pd.Timestamp("2028-01-01"), [1]))
        self.assertIs(model.blend(p, None), p)
        self.assertEqual(model.blend(p, p.iloc[:1] + 20).tolist(), [20, 30])

    def test_fog_map_keeps_what_was_forecast(self):
        x = np.zeros((3, 4, len(fog_ahead.FIELDS), 168))
        x += np.array([3, 4, 285, 80, 100, 1000, 281, 280, 278, 60])[:, None]
        day = pd.Timestamp("2027-03-01")
        with tempfile.TemporaryDirectory() as tmp:
            path = model.keep_fog(tmp, day, x)
            before = path.read_bytes()
            model.keep_fog(tmp, day, x * 0)  # 한 번 남긴 지도는 고치지 않는다
            self.assertEqual(path.read_bytes(), before)
            v, ahead, days = model.fog_maps(tmp, day)
            self.assertEqual(len(model.fog_maps(tmp, day - pd.Timedelta(days=1))[1]), len(ahead) - 3)  # 그날 뒤의 지도는 읽지 않는다
        self.assertEqual((days[-3], ahead[-1]), (day, 3))
        for name, want in {"시정": 3, "포화": 2, "바람": 5, "구름": 60, "위습도": 80, "역전": 5, "땅": 1, "섞임": np.log(100), "이슬": 278}.items():
            with self.subTest(name):
                self.assertTrue(np.allclose(v[name][-1], want, atol=.25))

    def test_missing_fog_map_is_left_out(self):
        x = np.full((3, 4, len(fog_ahead.FIELDS), 168), 280.0)
        x[1, 0, 3] = np.nan
        self.assertEqual((model.pack_fog(x) == model.EMPTY).any(axis=(1, 2, 3)).tolist(), [False, True, False])

    def test_snow_maps_match_the_bundle(self):
        v, ahead, days = model.snow_maps(months=[1])
        self.assertEqual(set(v), set(model.SNOW))
        self.assertEqual(set(days.month), {1})
        self.assertTrue(all(np.isfinite(t).all() and len(t) == len(ahead) for t in v.values()))

    def test_new_observations_join_the_old(self):
        ids = pd.read_csv(model.sky.NAMES, dtype=str)
        with tempfile.TemporaryDirectory() as tmp:
            for d in ("history", "raw/kma_asos"):
                (Path(tmp) / d).mkdir(parents=True)
            old = pd.DataFrame({ids["stnId"][0]: 500.0}, pd.date_range("2026-12-25", periods=24, freq="h", name="시각"))
            old.to_csv(Path(tmp) / "history" / "asos_2026_시정.csv.gz")
            for day in ("2026-12-25", "2026-12-26", "2026-12-27"):
                rows = [{"stnId": ids["stnId"][0], "items": [{"tm": f"{day} {h:02d}:00", "vs": "40"} for h in range(24)]}]
                (Path(tmp) / "raw" / "kma_asos" / f"{day}.jsonl").write_text(json.dumps({"stations": rows}), encoding="utf-8")
            got, = model.hourly(tmp, {"vs": "시정"}, pd.Timestamp("2026-12-27"))
        self.assertEqual(got[ids["stnNm"][0]].tolist(), [500] * 24 + [40] * 24)  # 옛 자료가 먼저이고, 만드는 날부터는 보지 않는다

    def test_places_without_snow_gauge_are_left_out(self):
        hours = pd.date_range("2026-01-01", periods=72, freq="h")
        same = lambda v: pd.DataFrame(float(v), hours, ["가", "나"])  # noqa: E731
        depth = pd.DataFrame({"가": [0.0] * 30 + [5.0] * 42, "나": np.nan}, hours)
        self.assertEqual(snow_ahead.piled(depth, same(-3), same(1)).to_dict("list"), {"가": [0, 1, 0]})


if __name__ == "__main__":
    unittest.main()
