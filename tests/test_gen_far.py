"""이레 뒤 ~ 두 주 뒤의 발전원 예측(part4_forecast/gen_far.py)이 앞날을 미리 보지 않는지, 화면이 읽는 파일에 이어지는지."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
import gen_far as model  # noqa: E402
import gen_mix  # noqa: E402


class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g, cls.near = gen_mix.load_gen()["2025":], gen_mix.load_near()
        cls.maps, cls.runs = model.spots_far.load()
        cls.day = pd.Timestamp("2026-05-06")
        cls.got = model.predict(cls.g, cls.near, cls.maps, cls.runs, cls.day)

    def test_covers_the_second_week(self):
        self.assertEqual((self.got.index[0], len(self.got)), (self.day + pd.Timedelta(days=7), 8 * 24))
        real = gen_mix.burned(self.g).reindex(self.got.index)
        self.assertLess((self.got["비중"] - real).abs().mean(), 6)

    def test_does_not_see_the_future(self):
        """어제부터의 발전량과 내일부터의 하루 뒤 예보를 바꿔도 예측이 그대로여야 한다."""
        g, near = self.g.copy(), self.near.copy()
        g[self.day - pd.Timedelta(days=1):] = 9e4
        near[self.day + pd.Timedelta(days=1):] = 99.
        pd.testing.assert_frame_equal(model.predict(g, near, self.maps, self.runs, self.day), self.got)

    def test_joins_the_sheet(self):
        """앞의 두 예측이 다 있을 때만 만들고, 오늘부터 두 주 뒤까지를 한 파일에 잇는다."""
        day = f"{self.day:%Y-%m-%d}"
        with tempfile.TemporaryDirectory() as d, mock.patch.object(model.gen_mix, "load_gen", lambda s: self.g), mock.patch.object(model.spots_far, "load", lambda *a: (self.maps, self.runs)), \
                mock.patch.object(model.live, "known", lambda *a: (None, self.near)), mock.patch.object(model.collected, "load_demand", lambda s: None), mock.patch.object(model, "predict", lambda *a: self.got):
            store = Path(d)
            (store / "gen_forecast" / "far").mkdir(parents=True)
            (store / "ask").mkdir()
            model.run(store, self.day)
            self.assertFalse((store / "gen_forecast" / "later").exists())
            for path, first, n in ((store / "gen_forecast", 0, 2), (store / "gen_forecast" / "far", 2, 5)):
                self.got[:24 * n].set_axis(pd.date_range(self.day + pd.Timedelta(days=first), periods=24 * n, freq="h")).to_csv(path / f"{day}.csv", index_label="시각")
            model.run(store, self.day)
            sheet = json.loads((store / "ask" / "gen_mix.json").read_text(encoding="utf-8"))
            self.assertEqual((len(sheet["날"]), max(sheet["날"])), (15, "2026-05-20"))
            self.assertEqual({len(sheet[k]) for k in ("빗나감", "지난주로 짐작", "폭")}, {15})
            scores = pd.read_csv(store / "gen_forecast" / "later_scores.csv")
        self.assertEqual(scores["며칠 뒤"].tolist(), list(model.DAYS))


if __name__ == "__main__":
    unittest.main()
