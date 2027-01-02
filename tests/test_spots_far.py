"""이레 뒤 ~ 두 주 뒤 날씨 예측(part4_forecast/spots_far.py)의 셈과, 화면의 답(analyst/ask/far.py)이 자료와 맞는지."""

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
from analyst.ask import far  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402
import spots_far as model  # noqa: E402

TODAY = date(2026, 12, 31)
SPOTS = model.maps.SPOTS


def world(n=500, seed=0):
    """날씨가 그맘때보다 얼마나 다른지를 예보가 절반쯤 맞히는 세상."""
    r = np.random.default_rng(seed)
    runs = pd.date_range("2025-08-01", periods=n)
    days = pd.date_range(runs[0], periods=n + 20)
    odd = pd.Series(np.convolve(r.normal(size=len(days) + 4), np.ones(5) / 2, "valid"), days)
    warm = 12 - 14 * np.cos(2 * np.pi * (days.dayofyear.to_numpy() - 15) / 365.25)
    real = pd.DataFrame({s: warm + 3 * odd for s in SPOTS}, index=days)
    wet = pd.DataFrame({s: (odd > .5).astype(float) for s in SPOTS}, index=days)
    actual = {"평균": real, "최저": real - 5, "최고": real + 5, "비": wet}
    x = np.zeros((n, len(model.READ), len(model.FIELDS), 36))
    for i, a in enumerate(model.READ):
        d = runs + pd.Timedelta(days=a)
        base = pd.Series(warm, days)[d].to_numpy()
        x[:, i] = (base + 3 * odd[d].to_numpy() + r.normal(size=n))[:, None, None] + r.normal(size=(n, len(model.FIELDS), 36)) * .3
    return x, runs, actual


class Predict(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x, cls.runs, cls.actual = world()

    def test_learns_more_than_the_season(self):
        target = np.asarray(self.runs >= self.runs[-60])
        first = self.runs[target][0]
        got = model.guess(self.x, self.runs, self.actual, 10, target, lambda d: np.asarray(d < first), np.asarray(self.actual["평균"].index < first))
        real = self.actual["평균"].reindex(self.runs[target] + pd.Timedelta(days=10)).to_numpy()
        gap, same = got["평균"]
        self.assertLess(abs(gap + same - real).mean(), .7 * abs(same - real).mean())

    def test_does_not_see_later_days(self):
        """배우면 안 되는 날의 실제 값을 바꿔도 예상이 그대로여야 한다."""
        target = np.asarray(self.runs == self.runs[-30])
        day = self.runs[-30]
        use = np.asarray(self.actual["평균"].index < day)
        later = {k: pd.DataFrame(np.where(use[:, None], v, v + 50), v.index, v.columns) for k, v in self.actual.items()}
        a, b = (model.guess(self.x, self.runs, y, 9, target, lambda d: np.asarray(d < day), use) for y in (self.actual, later))
        for k in model.KEYS:
            np.testing.assert_allclose(np.sum(a[k], axis=0), np.sum(b[k], axis=0))

    def test_ai_forecast_when_it_is_there(self):
        """AI 예보가 있는 날은 그것까지, 없는 날과 열하루 뒤부터는 나머지 칸만으로 낸다."""
        r, last = np.random.default_rng(1), np.asarray(self.runs >= self.runs[-40])
        ai = np.stack([(self.actual["평균"].reindex(self.runs + pd.Timedelta(days=a)).mean(axis=1).to_numpy()[:, None, None] + r.normal(size=(len(self.runs), 3, 36)) * .3) for a in model.READ], axis=1)
        ai[-20:] = np.nan
        both = np.concatenate([self.x, ai], axis=2)
        known, use = (lambda d: np.asarray(d < self.runs[-40])), np.asarray(self.actual["평균"].index < self.runs[-40])
        for ahead, same in ((8, slice(20, None)), (model.SMART_LAST + 1, slice(None))):
            new, old = (np.sum(model.guess(v, self.runs, self.actual, ahead, last, known, use)["평균"], axis=0) for v in (both, self.x))
            np.testing.assert_allclose(new[same], old[same])
            real = self.actual["평균"].reindex(self.runs[last] + pd.Timedelta(days=ahead)).to_numpy()
            if ahead == 8:
                self.assertLess(abs(new - real)[:20].mean(), .5 * abs(old - real)[:20].mean())

    def test_days_of_the_ai_forecast(self):
        t = np.arange(4. * len(model.READ) - 1)[:, None] * np.ones(36)
        x = model.days_of(t, np.cumsum(np.arange(len(model.READ)))[:, None] * np.ones(36))
        self.assertEqual(x.shape, (len(model.READ), len(model.SMART), 36))
        self.assertEqual(x[[0, 1, -1], 0, 0].tolist(), [1.5, 5.5, 33.])
        self.assertEqual(x[[0, -1], 1, 0].tolist(), [3, 2])
        np.testing.assert_allclose(np.expm1(x[[0, 3, -1], 2, 0]), [1, 4, 8])

    def test_rain_stops_at_ten_days(self):
        day = pd.Timestamp(TODAY)
        at = pd.MultiIndex.from_product([[day + pd.Timedelta(days=k) for k in (7, 10, 11, 14)], ["서울"]])
        t = model.tidy(pd.DataFrame({"평균": 0., "최저": 3., "최고": -3., "비": 1.4, "그맘때": 0., "그맘때 비": .2}, index=at), day)
        self.assertEqual(t["비"].isna().tolist(), [False, False, True, True])
        self.assertLessEqual(t["비"].max(), 99)
        self.assertTrue((t["최저"] <= t["최고"]).all())

    def test_packed_maps(self):
        x, runs = model.load()
        self.assertEqual(x.shape[1:], (len(model.READ), len(model.FIELDS) + len(model.SMART), 36))
        ai = np.isnan(x[:, :, len(model.FIELDS):]).any(axis=(1, 2, 3))
        self.assertTrue(.01 < ai.mean() < .1)  # 파일이 없던 마흔 날
        self.assertTrue(np.isfinite(x[:, :, :len(model.FIELDS)]).all() and runs.is_unique and len(runs) > 1000)
        self.assertTrue(-60 < x[:, :, 3].min() and x[:, :, 3].max() < 40)  # 윗공기는 섭씨

    def test_width_follows_place_and_season(self):
        """겨울에 두 배, 부산에서 절반으로 빗나가게 만들면 폭도 그렇게 나온다."""
        days, r = pd.date_range("2024-01-01", "2025-12-31"), np.random.default_rng(0)
        cold = np.exp(.35 * np.cos(2 * np.pi * days.dayofyear / 365.25))
        e = pd.concat([pd.DataFrame({"날짜": days, "며칠 뒤": a, "지점": s, "차이": abs(r.normal(size=len(days))) * k * cold}) for a in (7, 8) for s, k in (("서울", 2.), ("부산", 1.))], ignore_index=True)
        w = model.widths(pd.DatetimeIndex(["2027-01-01", "2027-07-02"]), [3., 3.], model.fit_width(e))
        self.assertTrue(1.7 < w.at[w.index[0], "서울"] / w.at[w.index[0], "부산"] < 2.3)
        self.assertTrue(1.7 < w.at[w.index[0], "서울"] / w.at[w.index[1], "서울"] < 2.4)

    def test_scores_against_the_season(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "forecast" / "far" / "2026-12-20.csv"
            path.parent.mkdir(parents=True)
            days = pd.date_range("2026-12-27", periods=2)
            at = pd.MultiIndex.from_product([days, SPOTS], names=["날짜", "지점"])
            pd.DataFrame({"평균": 1., "최저": 0., "최고": 2., "비": 50., "그맘때": 4., "그맘때 비": 0.}, index=at).to_csv(path)
            real = pd.DataFrame(0., index=days[:1], columns=SPOTS)
            s = model.score(d, {"평균": real, "최저": real, "최고": real, "비": real + 1}).set_index("값")
        self.assertEqual(s["며칠 뒤"].unique().tolist(), [7])
        self.assertEqual((s.at["평균", "평균 차이"], s.at["평균", "그맘때 값이라면"]), (1, 4))
        self.assertEqual((s.at["비", "평균 차이"], s.at["비", "그맘때 값이라면"]), (.25, 1))


class Answer(unittest.TestCase):
    def setUp(self):
        near = pd.date_range(TODAY, periods=7)
        at = pd.MultiIndex.from_product([near, ["서울", "부산"]])
        self.data = SimpleNamespace(sky=pd.DataFrame({"최저": -5., "최고": 5., "비": 10.}, index=at), spots=pd.DataFrame(), live=Files(),
                                    spots_ahead=pd.DataFrame({"서울": -1., "부산": 4.}, index=near))
        days = [f"{d:%Y-%m-%d}" for d in pd.date_range("2027-01-07", periods=8)]
        rows = lambda a, b: [[a, b]] * 8  # noqa: E731
        rain = [[70, 10] if i <= 3 else [None, None] for i in range(8)]
        self.sheet = {"만든 날": "2026-12-31", "지점": ["서울", "부산"], "날": days, "폭": {"평균": [2.4, 2.5, 2.7, 2.8, 2.9, 3., 3.1, 3.2], "최저": [3.0] * 8, "최고": [4.0] * 8},
                      "값": {"평균": rows(-4., 3.), "최저": rows(-8., -1.), "최고": rows(0., 7.), "비": rain, "그맘때": rows(-1., 3.2), "그맘때 비": rows(20, 20)}}
        self.data.live.put(far.SHEET, json.dumps(self.sheet))

    def ask(self, q):
        return far.reply(q, self.data, TODAY)

    def test_one_far_day(self):
        text = self.ask("1월 9일 서울 비 와?")["답"]
        for part in ("서울에 눈이 올 것으로 예상", "70%", "-4.0°C", "3.0°C 낮습니다", "아흐레", "2.7°C"):
            self.assertIn(part, text)

    def test_width_of_the_place_and_day(self):
        self.sheet["그날 폭"] = [[3. + i / 10, 2.] for i in range(8)]
        self.sheet["끝의 폭"] = {"최저": [[4. + i / 10, 3.] for i in range(8)], "최고": [[5., 4.]] * 8}
        self.data.live.put(far.SHEET, json.dumps(self.sheet))
        self.assertIn("열에 여덟이 3.2°C", self.ask("1월 9일 서울 추워?")["답"])
        self.assertIn("열에 여덟이 2.0°C", self.ask("1월 9일 부산 추워?")["답"])
        self.assertIn("열에 여덟이 2.6°C", self.ask("1월 9일 추워?")["답"])  # 전국은 지점들의 평균
        self.assertIn("최저기온은 열에 여덟이 4.2°C", self.ask("1월 9일 서울 최저기온")["답"])
        self.assertIn("최고기온은 열에 여덟이 4.0°C", self.ask("1월 9일 부산 최고기온")["답"])

    def test_part_of_a_far_day(self):
        """이레 뒤부터는 때마다의 예상이 없다. 아침은 최저로, 낮은 최고로 답하고 그렇다고 밝힌다."""
        for q, want in (("1월 12일 부산 아침 기온", ("아침만 따로 예상하지 않아 하루 최저기온으로", "부산 최저기온은 -1.0°C")), ("1월 12일 아침 7시 서울 몇 도야?", ("아침 7시만 따로", "서울 최저기온은 -8.0°C")),
                        ("1월 12일 낮에 서울 추워?", ("낮만 따로", "서울 최고기온은 0.0°C")), ("1월 12일 저녁 서울 추워?", ("저녁만 따로 예상하지 않아 하루 전체로", "평균기온은 -4.0°C")),
                        ("1월 9일 아침 서울 비 와?", ("하루 전체로", "70%")), ("1월 12일 서울 아침 최저기온", ("최저기온은 -8.0°C",))):
            text = self.ask(q)["답"]
            for part in want:
                self.assertIn(part, text, q)
        self.assertNotIn("따로", self.ask("1월 12일 서울 아침 최저기온")["답"])
        self.assertIsNone(self.ask("내일 아침 서울 추워?"))
        self.assertIn("최저기온은 1월 9일 -8.0°C, 1월 10일 -8.0°C", self.ask("다음 주말 서울 최저기온")["답"])
        self.assertIn("일교차는 8.0°C", self.ask("1월 9일 서울 일교차")["답"])

    def test_rain_after_ten_days_is_unknown(self):
        text = self.ask("12일 뒤 서울 비 와?")["답"]
        self.assertIn("아직 알 수 없습니다", text)
        self.assertIn("열흘 가운데 2일꼴", text)
        self.assertNotIn("확률은", text)

    def test_joins_near_and_far(self):
        r = self.ask("다음 주 서울 날씨")
        self.assertEqual(len(r["그래프"][0]["x"]), 7)
        self.assertIn("가장 추울 날은 1월 7일(평균 -4.0°C)", r["답"])

    def test_places(self):
        self.assertIn("더 낮을 곳은 서울(-4.0°C)", self.ask("다음 주말 서울이랑 부산 어디가 더 추워?")["답"])
        self.assertIn("더 높은 곳은 서울(70%)", self.ask("다음 주말 서울이랑 부산 어디가 비 더 많이 와?")["답"])

    def test_leaves_other_questions(self):
        for q in ("내일 비 와?", "모레 서울 추워?", "다음 주말 바람 세?", "다음 주말 전기 얼마나 써?", "1월 9일에 비 왔어?", "다음 주 더 추워져?", "다음 주말 미세먼지 어때?", "다음 주말 눈 쌓여?"):
            self.assertIsNone(self.ask(q), q)

    def test_against_this_week(self):
        """이번 주의 지난 날은 관측으로, 다음 주의 뒤쪽은 먼 예상으로 잇는다."""
        past = pd.MultiIndex.from_product([pd.date_range("2026-12-25", periods=6), ["서울", "부산"]])
        self.data.spots = pd.DataFrame({"기온": [6., 12.] * 6}, index=past)
        ask = lambda q: far.change(q, self.data, TODAY)  # noqa: E731
        r = ask("다음 주 서울 더 추워져?")  # 이번 주: 6 · 6 · 6 · -1 · -1 · -1 · -1, 다음 주: -1 셋과 -4 넷
        self.assertIn("이번 주보다 평균 4.7°C 낮을 것으로", r["답"])
        self.assertIn("이번 주(12월 28일~1월 3일)에는 2.0°C, 다음 주(1월 4일~1월 10일)에는 -2.7°C", r["답"])
        self.assertEqual(len(r["그래프"][0]["x"]), 14)
        self.assertIn("이번 주말보다 평균 3.0°C 낮을", ask("다음 주말 서울이 이번 주말보다 추워?")["답"])
        self.assertIn("뚜렷이 보이지 않습니다", ask("서울 추위 언제 풀려?")["답"])
        self.assertIn("더위를 말할 때가 아닙니다", ask("더위 언제 꺾여?")["답"])
        self.sheet["값"]["평균"] = [[3., 3.]] * 8
        self.data.live.put(far.SHEET, json.dumps(self.sheet))
        self.assertIn("1월 6일쯤부터 기온이 오를", ask("서울 추위 언제 풀려?")["답"])
        for q in ("다음 주 비 더 와?", "다음 주 언제 제일 추워?", "다음 주 전기 더 많이 써?", "내일 더 추워?", "다음 주말 서울이랑 부산 어디가 더 추워?", "작년보다 추워?", "다음 주 서울 날씨"):
            self.assertIsNone(ask(q), q)

    def test_too_far(self):
        r = self.ask("1월 20일 서울 날씨")
        self.assertFalse(r["됨"])
        self.assertIn("두 주 뒤까지만", r["답"])

    def test_fetches_only_when_needed(self):
        self.data.live = Files()
        self.assertIsNone(self.ask("내일 비 와?"))
        with self.assertRaises(Missing):
            self.ask("다음 주말 비 와?")
        self.data.live.put(far.SHEET, "")  # 못 받았으면 앞의 답(엿새까지)으로 넘긴다
        self.assertIsNone(self.ask("다음 주말 비 와?"))


if __name__ == "__main__":
    unittest.main()
