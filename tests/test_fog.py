"""안개가 낄 확률(part4_forecast/fog_ahead.py)의 셈과, 화면의 답(analyst/ask/fog.py)이 자료와 맞는지."""

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import fog  # noqa: E402
from analyst.ask.live import Files  # noqa: E402
import fog_ahead as model  # noqa: E402

TODAY = date(2026, 12, 30)


class Predict(unittest.TestCase):
    def ask(self, see, dew, wind, ai=None):
        """시정(m), 이슬점, 바람을 온 나라에 똑같이 준 예보. 10월의 비 안 오는 날."""
        first = pd.Timestamp("2026-10-09")
        days = pd.DatetimeIndex([first + pd.Timedelta(days=a) for a in model.DAYS])
        one = np.array([wind, 0, 286, 60 if see > 5000 else 90, 60, see, 280, 281, dew, 5], "f4")
        x = np.broadcast_to(one[None, None, :, None], (3, 4, 10, len(model.sky.GRID))).copy()
        t = pd.DataFrame({"최저": 7.0, "최고": 21.0, "비": 5.0}, index=pd.MultiIndex.from_product([days, list(model.sky_mix.rain_cells())], names=["날짜", "지점"]))
        if ai is not None:  # (기온, 비, 이슬점, 바람 둘)
            ai = np.broadcast_to(np.array(ai, "f4")[None, None, :, None], (3, 3, 5, len(model.sky.GRID)))
        return model.predict(x, t, first, ai)

    def test_follows_forecast(self):
        damp, dry = self.ask(300, 280.8, .8), self.ask(24000, 272, 4)
        self.assertEqual(len(damp), 3 * 97)
        self.assertGreater(damp["안개"].mean(), 15)  # 낀 비율은 보통 6.7%
        self.assertLess(dry["안개"].mean(), 6)
        self.assertTrue(damp["보통"].notna().all())

    def test_ai_forecast_moves_it(self):
        damp, dry = (self.ask(3000, 279.5, 1.5, (281, 0, dew, wind, 0)) for dew, wind in ((280.9, .5), (272, 5)))
        self.assertEqual(len(damp), 3 * 97)
        self.assertGreater(damp["안개"].mean(), dry["안개"].mean() + 5)
        fit = pd.read_csv(model.FIT_AI, index_col=["며칠 뒤", "칸"])
        self.assertTrue(fit.loc[(1, model.SMART), "폭"].gt(0).all())
        self.assertFalse(pd.read_csv(model.FIT)["칸"].str.startswith("AI").any())  # 못 받은 날의 계수에는 없다

    def test_kept_trees_say_the_same(self):
        try:
            from sklearn.ensemble import HistGradientBoostingClassifier
        except ImportError:
            self.skipTest("scikit-learn 없음")
        r, spots = np.random.default_rng(0), list(model.sky_mix.rain_cells())[:10]
        t = pd.DataFrame(r.normal(size=(600, 4)).astype("f4"), columns=list("가나다라"), index=pd.MultiIndex.from_product([model.DAYS, spots, pd.date_range("2026-01-01", periods=20)], names=model.INDEX))
        m = HistGradientBoostingClassifier(max_iter=20, random_state=0).fit(model.where(t), t["가"] + t["나"] > 0)
        with tempfile.TemporaryDirectory() as tmp:
            model.keep_trees(m, model.where(t).columns, Path(tmp) / "t.npz")
            np.testing.assert_allclose(model.see_trees(t, Path(tmp) / "t.npz"), 100 * m.predict_proba(model.where(t))[:, 1], atol=.01)

    def test_index_does_not_take_averages(self):
        self.assertIn(":UGRD:10 m above", model.FIELDS)  # 하늘 높은 곳의 10mb를 집지 않는다

    def test_score_and_sheet(self):
        ids = pd.read_csv(model.sky.NAMES, dtype=str)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("raw/kma_asos", "forecast/fog"):
                (root / d).mkdir(parents=True)
            for day, more in (("2026-12-28", {}), ("2026-12-29", {"vs": "40"})):  # 시정을 모으기 전의 날은 세지 않는다
                rows = [{"stnId": i, "items": [{"tm": f"{day} {h:02d}:00", "ta": "1", "hm": "98"} | more for h in range(24)]} for i in ids["stnId"]]
                (root / "raw" / "kma_asos" / f"{day}.jsonl").write_text(json.dumps({"stations": rows}), encoding="utf-8")
            for made in ("2026-12-28", "2026-12-30"):
                pd.DataFrame({"안개": 40.0, "보통": 5.0}, index=pd.MultiIndex.from_product([pd.date_range(made, periods=2), ids["stnNm"]], names=["날짜", "지점"])).to_csv(root / "forecast" / "fog" / f"{made}.csv")
            model.run(root, pd.Timestamp("2026-12-30"))
            s, d = pd.read_csv(root / "forecast" / "fog_scores.csv"), json.loads((root / "ask" / "fog.json").read_text(encoding="utf-8"))
        self.assertEqual(len(s), 1)
        self.assertEqual((s["며칠 뒤"][0], s["낀 곳"][0], s["확률 점수"][0], s["보통 때로 말했다면"][0]), (1, 97, .36, .9025))
        self.assertEqual((d["지난 날"], d["실제"]["안개"][0][0], d["예상"]["안개"][1][0]), (["2026-12-29"], 24, 40))


class Answer(unittest.TestCase):
    def setUp(self):
        places = ["서울", "인천", "춘천", "제주"]
        self.data = SimpleNamespace(live=Files(), sky=pd.DataFrame(), town=None, spot_years=[], spots=pd.DataFrame())
        self.data.live.put(fog.SHEET, json.dumps({"만든 날": "2026-12-30", "지점": places, "날": ["2026-12-30", "2026-12-31", "2027-01-01"], "예상": {"안개": [[2, 5, 10, 0], [8, 35, 55, 1], [3, 18, 4, 0]], "보통": [[3, 6, 12, 2]] * 3},
                                                  "지난 날": ["2026-12-29"], "실제": {"안개": [[0, 3, 5, 0]]}}))

    def ask(self, q):
        return fog.reply(q, self.data, TODAY)

    def test_answers(self):
        for q, want in (("내일 인천 안개 껴?", "2026-12-31 인천에는 안개가 낄 가능성이 꽤 있습니다. 확률은 35%이고, 12월에는 보통 5%입니다."), ("내일 아침 춘천 안개 낄까?", "춘천에는 안개가 낄 것으로 예상합니다."), ("내일 서울 안개", "낄 가능성이 낮습니다"),
                        ("내일 안개 껴?", "관측 지점 4곳 가운데 2곳입니다. 확률이 가장 높은 곳은 춘천(55%)"), ("이번 주 안개 끼는 날", "춘천(55%, 31일)"), ("어제 인천 안개 꼈어?", "2026-12-29 인천에는 안개가 끼었습니다. 앞이 1km도 안 보인 시각이 3번"),
                        ("어제 안개 꼈어?", "4곳 가운데 2곳입니다. 오래 끼었던 곳은 춘천(5시간)"), ("글피 안개 껴?", "모레까지만"), ("내일 서울이랑 인천 중에 어디가 안개 더 껴?", "인천이 더 높습니다."), ("내일 안개 때문에 비행기 못 떠?", "춘천(55%)")):
            with self.subTest(q):
                self.assertIn(want, self.ask(q)["답"])

    def test_leaves_other_questions(self):
        for q in ("안개꽃 가격", "내일 맑아?", "내일 미세먼지 안개처럼 껴?", "내일 비 와?"):
            with self.subTest(q):
                self.assertIsNone(self.ask(q))


if __name__ == "__main__":
    unittest.main()
