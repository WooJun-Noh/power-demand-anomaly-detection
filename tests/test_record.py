"""실제로 낸 예상의 성적(analyst/ask/record.py)과 기온 · 비 채점(part4_forecast/spots_score.py)."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path += [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import record  # noqa: E402

ONE = {"날 수": 5, "빗나감": 0.8, "그맘때라면": 1.0, "전날 그대로라면": 3.5}
MARKS = {"값": {"평균": {"1": ONE}, "최저": {"1": ONE | {"빗나감": 1.5}}, "최고": {"1": ONE | {"빗나감": 1.4}},
               "비": {"1": {"날 수": 5, "맞힌 비율": 80, "한쪽만 말했다면": 77, "온 곳": 100}}}, "날": [["2026-12-31", 0.8, 1.5, 1.4, 64.0]]}


def data(days=5, off=10.0, marks=MARKS):
    at = pd.date_range("2026-12-27", periods=days * 24, freq="h")
    real = pd.Series(100.0, index=at)
    return SimpleNamespace(model=real * 1.02, demand=real, price_model=real + off, smp=pd.DataFrame({"SMP": real}), marks=marks)


class RecordTest(unittest.TestCase):
    def test_weather(self):
        r = record.reply("기온 예측 얼마나 맞아?", data())
        self.assertTrue(r["됨"])
        for x in ("5일", "0.8°C", "1.5°C", "80%", "77%", "이릅니다"):
            self.assertIn(x, r["답"])
        self.assertTrue(record.reply("어제 비 예보 맞았어?", data())["답"].startswith("하루만 따로 세지 않고"))

    def test_all(self):
        r = record.reply("너 예측 얼마나 맞아?", data())
        for x in ("2.0%", "10.0원", "0.8°C"):
            self.assertIn(x, r["답"])

    def test_leaves_others(self):
        for q in ("전기 예측은 얼마나 맞아?", "집값 예상 얼마나 맞아?", "내일 비 예보 맞아?", "내일 서울 추워?", "어제 예측 맞았어?", "태양광 예측 얼마나 맞아?"):
            self.assertIsNone(record.reply(q, data()), q)

    def test_began(self):
        """예측이 언제부터 맞기 시작했는지. 잰 것(since.json)이 없으면 다른 갈래가 답한다."""
        d, none = data(), {"겨룸": 0, "판정": "아직 결과가 없음"}
        d.live = {}
        self.assertIsNone(record.began("예측이 언제부터 맞기 시작했어?", d))
        d.live = {record.SINCE: {"갈래": {"한 달 뒤 주가": none, "내일 기온": none | {"겨룸": 3, "이긴 수": 2, "밑천": 1.2, "판정": "아직 모름"}}}}
        self.assertTrue(record.reply("주가 예측 맞기 시작했어?", d)["답"].startswith("아직 모릅니다. 주가 예측 1가지"))
        self.assertIn("결과가 나온 것은 1가지", record.reply("예측이 언제부터 맞기 시작했어?", d)["답"])
        d.live[record.SINCE]["갈래"]["내일 기온"] |= {"판정": "맞기 시작함", "밑천": 900.0, "시작한 때": "2027-02-03", "알아본 때": "2027-04-01"}
        self.assertIn("내일 기온은 2027년 2월 3일쯤부터", record.reply("예측이 언제부터 맞기 시작했어?", d)["답"])
        for q in ("기온 예측 얼마나 맞아?", "언제부터 추워져?", "내일 예보 맞아?"):
            self.assertIsNone(record.began(q, d), q)

    def test_after(self):
        self.assertIn("시험 때보다 많이", record.after(data(), "가격", 5.0))
        self.assertNotIn("시험 때보다", record.after(data(), "가격", 9.0))
        self.assertIn("0.8°C", record.after(data(), "기온"))
        self.assertEqual(record.after(data(days=2, marks={}), "가격") + record.after(data(marks={}), "기온"), "")  # 셀 날이 모자라면 말하지 않는다
        self.assertFalse(record.reply("기온 예측 얼마나 맞아?", data(marks={}))["됨"])


class ScoreTest(unittest.TestCase):
    def test_score(self):
        import tempfile
        import spots_map as maps
        import spots_score
        days, names = pd.date_range("2024-01-01", "2024-12-31"), maps.SPOTS
        flat = lambda v: pd.DataFrame(np.full((len(days), len(names)), v, float), index=days, columns=names)  # noqa: E731
        actual = {maps.MEAN: flat(5), "최저": flat(0), "최고": flat(10), "비": flat(0)}
        with tempfile.TemporaryDirectory() as tmp:
            for k in ("sky", "spots"):
                (Path(tmp) / "forecast" / k).mkdir(parents=True)
            to = pd.DatetimeIndex(["2024-12-30", "2024-12-31", "2025-01-01"], name="날짜")
            pd.DataFrame(6.0, index=to, columns=names).to_csv(Path(tmp) / "forecast/spots/2024-12-30.csv")
            at = pd.MultiIndex.from_product([to, names], names=["날짜", "지점"])
            pd.DataFrame({"최저": -3.0, "최고": 10.0, "최저폭": 2.0, "최고폭": 2.0, "비": 80.0}, index=at).to_csv(Path(tmp) / "forecast/sky/2024-12-30.csv")
            s = spots_score.score(Path(tmp), actual)
        self.assertEqual(s["날짜"].max(), "2024-12-31")  # 실제 값이 없는 날은 세지 않는다
        one = s[s["며칠 뒤"] == 1].set_index("값")
        self.assertEqual([one.at[k, "빗나감"] for k in ("평균", "최저", "최고")], [1, 3, 0])
        self.assertEqual([one.at["최저", "범위 안"], one.at["최고", "범위 안"], one.at["비", "맞힌 비율"]], [0, 100, 0])
        self.assertAlmostEqual(one.at["비", "빗나감"], 0.64)
        self.assertEqual(spots_score.sheet(s)["값"]["최고"]["1"]["빗나감"], 0)

    def test_clock(self):
        """세 시간마다의 기온과 아침도 채점표에 적고, 화면의 성적에는 넣지 않는다."""
        import tempfile
        import spots_map as maps
        import spots_score
        import spots_sky as sky
        days, names = pd.date_range("2024-01-01", "2024-12-31"), maps.SPOTS
        flat = lambda v: pd.DataFrame(np.full((len(days), len(names)), v, float), index=days, columns=names)  # noqa: E731
        actual = {maps.MEAN: flat(5), "최저": flat(0), "최고": flat(10), "비": flat(0), sky.MORNING: flat(1)} | {k: flat(5) for k in sky.CLOCK}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "forecast/sky").mkdir(parents=True)
            at = pd.MultiIndex.from_product([pd.DatetimeIndex(["2024-12-30", "2024-12-31", "2025-01-01"]), names], names=["날짜", "지점"])
            said = {"최저": 0.0, "최고": 10.0, "비": 0.0, sky.MORNING: 4.0, sky.MORNING + "폭": 2.0} | {k: 5.0 + (i < 4) for i, k in enumerate(sky.CLOCK)} | {k + "폭": 2.0 for k in sky.CLOCK}
            pd.DataFrame(said, index=at).to_csv(Path(tmp) / "forecast/sky/2024-12-30.csv")
            s = spots_score.score(Path(tmp), actual)
        one = s[s["며칠 뒤"] == 1].set_index("값")
        self.assertEqual([one.at[spots_score.TEMPS, k] for k in ("빗나감", "치우침", "범위 안", "지점 수")], [.5, .5, 100, len(names)])
        self.assertEqual([one.at[sky.MORNING, k] for k in ("빗나감", "범위 안")], [3, 0])
        self.assertEqual(set(spots_score.sheet(s)["값"]), {"최저", "최고", "비"})


if __name__ == "__main__":
    unittest.main()
