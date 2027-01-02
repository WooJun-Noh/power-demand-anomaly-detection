"""맑고 흐림 예측(part4_forecast/clear_ahead.py)의 셈과, 화면의 답(analyst/ask/clear.py)이 자료와 맞는지."""

import json
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast")]
from analyst.ask import clear, sky, sun, words  # noqa: E402
from analyst.ask.live import Files, Missing  # noqa: E402
import clear_ahead as model  # noqa: E402

TODAY = date(2026, 12, 30)


class Predict(unittest.TestCase):
    def ask(self, part, wet, ai=None):
        """대기 밖 햇빛의 part만큼이 땅에 닿는다는 예보."""
        first = pd.Timestamp("2026-12-29")
        days = pd.DatetimeIndex([first + pd.Timedelta(days=a) for a in model.sky.DAYS])
        x = {k: model.top(days) * part for k in model.NAMES}
        if ai is not None:
            x[model.SMART] = model.top(days) * ai
        t = pd.DataFrame({"최저": -5.0, "최고": 4.0, "비": wet}, index=pd.MultiIndex.from_product([days, list(model.near())], names=["날짜", "지점"]))
        return model.predict(x, t, first)

    def test_follows_forecast(self):
        fine, grey = self.ask(.7, 3.0), self.ask(.15, 80.0)
        self.assertEqual(len(fine), 7 * 97)
        self.assertGreater(fine["맑음"].median(), 80)
        self.assertGreater(grey["흐림"].median(), 60)
        self.assertLess(grey["맑음"].max(), 30)
        self.assertGreater((fine["해"] - grey["해"]).min(), 20)

    def test_ai_forecast_corrects_the_answer(self):
        plain, fine, grey = self.ask(.45, 20.0), self.ask(.45, 20.0, .7), self.ask(.45, 20.0, .15)
        self.assertTrue((fine["맑음"] > grey["맑음"]).all() and (fine["흐림"] < grey["흐림"]).all())
        self.assertGreater(fine["맑음"].median(), plain["맑음"].median())
        self.assertLess(grey["맑음"].median(), plain["맑음"].median())
        pd.testing.assert_frame_equal(self.ask(.45, 20.0, np.nan), plain)  # 못 받은 날은 고치지 않는다
        six = model.spread(np.ones((3, len(model.LAT))))
        self.assertEqual(six.shape, (6, len(model.LAT)))
        self.assertTrue((six[::2] == six[1::2]).all())

    def test_sunlight_outside_the_air(self):
        t = model.top(pd.DatetimeIndex(["2026-06-21", "2026-12-21"]))
        self.assertTrue((t.sum(1)[0] > 2 * t.sum(1)[1]).all())
        self.assertGreater(t[0, 3].mean(), 1150)  # 여름 한낮

    def test_real_values(self):
        t = pd.date_range("2026-12-21", periods=48, freq="h")
        lit = pd.DataFrame({"서울": np.where((t.hour >= 8) & (t.hour < 18), np.where(t.day == 21, 1.0, 0.0), np.nan)}, t)
        h = model.hours(lit, lit.notna() | True)
        self.assertEqual(h["서울"].tolist(), [10, 0])
        self.assertEqual(model.share(h)["서울"].tolist(), [1, 0])  # 해가 떠 있는 시간보다 길게 재어도 1을 넘지 않는다
        self.assertTrue(model.hours(lit * np.nan, lit.notna() | True)["서울"].isna().all())  # 일조를 재지 않은 날은 흐린 날이 아니다
        fog = model.foggy(pd.DataFrame({"서울": np.where(t.hour == 6, 50.0, 2000.0)}, t), pd.DataFrame({"서울": np.where(t.day == 21, 97.0, 60.0)}, t))
        self.assertEqual(fog["서울"].tolist(), [1, 0])  # 눈보라나 먼지로 안 보인 것은 세지 않는다

    def test_score_and_sheet(self):
        ids = pd.read_csv(model.sky.NAMES, dtype=str)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for d in ("raw/kma_asos", "forecast/clear"):
                (root / d).mkdir(parents=True)
            rows = [{"stnId": i, "items": [{"tm": f"2026-12-29 {h:02d}:00", "ta": "1", "ss": "1.0" if 9 <= h < 18 else ""} for h in range(24)]} for i in ids["stnId"]]
            (root / "raw" / "kma_asos" / "2026-12-29.jsonl").write_text(json.dumps({"stations": rows}), encoding="utf-8")
            for made in ("2026-12-28", "2026-12-30"):
                days = pd.date_range(made, periods=2)
                pd.DataFrame({"해": 80.0, "맑음": 90.0, "흐림": 2.0}, index=pd.MultiIndex.from_product([days, ids["stnNm"]], names=["날짜", "지점"])).to_csv(root / "forecast" / "clear" / f"{made}.csv")
            model.run(root, pd.Timestamp("2026-12-30"))
            s = pd.read_csv(root / "forecast" / "clear_scores.csv").iloc[0]
            d = json.loads((root / "ask" / "clear.json").read_text(encoding="utf-8"))
        self.assertEqual((s["며칠 뒤"], s["맑음 곳"], s["맑음 맞은 곳"], s["흐림 말한 곳"]), (1, 97, 97, 0))
        self.assertEqual((d["만든 날"], d["지난 날"], len(d["성적"]), len(d["위도"])), ("2026-12-30", ["2026-12-29"], 7, 97))


class Answer(unittest.TestCase):
    def setUp(self):
        places, days = ["서울", "부산", "강릉", "제주"], [f"{TODAY + timedelta(days=i)}" for i in range(7)]
        fair = [[70, 80, 90, 20], [2, 2, 5, 0], [95, 99, 97, 15], [55, 40, 90, 10], [30, 95, 87, 5], [68, 77, 87, 13], [68, 78, 89, 13]]
        self.sheet = {"만든 날": days[0], "지점": places, "위도": [37.5, 35.0, 38.0, 33.5], "날": days, "예상": {"맑음": fair, "흐림": [[max(0, 85 - x) for x in r] for r in fair], "해": [[x * .9 for x in r] for r in fair]},
                      "지난 날": ["2026-12-28", "2026-12-29"], "실제": {"해": [[80, 10, 40, 5], [90, 85, 70, 60]]}, "성적": ["성적"] * 7}
        wet = pd.DataFrame({"비": 5.0}, index=pd.MultiIndex.from_product([pd.to_datetime(days), places]))
        self.data = SimpleNamespace(live=Files(), sky=wet, town=None, spot_years=[], spots=pd.DataFrame())
        self.data.live.put(clear.SHEET, json.dumps(self.sheet))

    def ask(self, q):
        return clear.reply(q, self.data, TODAY)

    def test_answers(self):
        for q, want in (("내일 서울 맑아?", "2026-12-31 서울은 흐릴 것으로 예상합니다. 맑을 확률은 5% 아래, 흐릴 확률은 85%"), ("모레 서울 날씨 좋아?", "2027-01-01 서울은 맑을 것으로 예상합니다."), ("내일 맑아?", "전국 대부분 지역이 흐릴 것으로 예상합니다. 맑을 확률은 주요 도시 3곳이 모두 5% 아래입니다."),
                        ("모레 가장 맑은 곳은?", "가장 맑을 곳은 부산(95% 이상)"), ("모레 제일 흐린 곳은?", "가장 흐릴 곳은 제주(70%)"), ("이번 주 서울에서 제일 맑은 날", "2026-12-30~2027-01-03 서울에서 가장 맑을 날은 2027-01-01(맑을 확률 95% 이상)"),
                        ("모레 서울이랑 제주 중에 어디가 더 맑아?", "서울이 더 맑을 것으로 예상합니다. 맑을 확률은 서울 95% 이상, 제주 15%"), ("어제 서울 맑았어?", "2026-12-29 서울은 맑았습니다. 볕이 난 시간은 8.6시간"), ("12월 28일 부산 해 났어?", "2026-12-28 부산은 흐렸습니다."),
                        ("모레 일조시간", "볕이 날 시간은 전국 평균 6.7시간"), ("모레 서울 별 보여?", "밤하늘은 따로 맞히지 않아 낮의 맑고 흐림으로 답합니다. 2027-01-01 서울은 맑을"), ("내일 하늘 어때?", "흐릴 것으로 예상")):
            with self.subTest(q):
                self.assertIn(want, self.ask(q)["답"])

    def test_good_weather_counts_rain(self):
        self.data.sky.loc[pd.Timestamp("2027-01-01"), "비"] = 70.0
        self.assertIn("날씨가 가장 좋을 날은 2027-01-04", self.ask("앞으로 일주일 서울에서 날씨 제일 좋은 날")["답"])
        self.assertIn("날씨가 좋지 않을 것으로", self.ask("모레 서울 날씨 좋아?")["답"])

    def test_leaves_other_questions(self):
        for q in ("맑은 날 전기 덜 써?", "내일 태양광 많이 나올까?", "내일 미세먼지 맑아?", "내일 비 와?", "주식 시장 흐름", "내일 서울 습해?", "피부가 맑아", "내일 해 몇 시에 떠?", "하늘채 아파트 가격"):
            with self.subTest(q):
                self.assertIsNone(self.ask(q))

    def test_sunrise(self):
        q = "1월 1일 정동진 해돋이 볼 수 있어?"
        got = clear.sunrise(q, sun.reply(q, TODAY), self.data, TODAY)["답"]
        self.assertTrue(got.startswith("2027-01-01 정동진은 맑을 것으로 예상합니다."), got)
        self.assertIn("오전 7시 39분에 해가", got)
        q = "1월 1일 정동진 해돋이 시각"
        self.assertTrue(clear.sunrise(q, sun.reply(q, TODAY), self.data, TODAY)["답"].startswith("2027-01-01 정동진에서는"))

    def test_clearest_place_for_sunrise(self):
        """「해돋이 어디가 맑아」에 맑을 확률을 갖고도 「구름이 낄지는 자료에 없어」라던 것."""
        self.sheet["지점"] = ["울산", "부산", "강릉", "성산"]
        self.data.live.put(clear.SHEET, json.dumps(self.sheet))
        q = "새해 첫날 해돋이 어디가 맑아"
        got = clear.sunrise(q, sun.reply(q, TODAY), self.data, TODAY)["답"]
        self.assertTrue(got.startswith("2027-01-01 이름난 해돋이 자리 가운데 맑을 확률이 가장 높은 곳은 해운대, 정동진, 간절곶입니다(95% 이상). 그다음은 성산일출봉(15%)입니다."), got)
        self.assertNotIn("자료에 없어", got)
        q = "1월 20일 해돋이 어디가 맑아"  # 예상이 닿지 않는 날
        self.assertIn("구름이 낄지는 자료에 없어", clear.sunrise(q, sun.reply(q, TODAY), self.data, TODAY)["답"])

    def test_today_said_as_a_date(self):
        """12월 30일에 「12월 30일 서울 맑아?」를 물으면 지난날로 읽어, 자료가 아직 없다고 하던 것."""
        self.assertEqual(self.ask("12월 30일 서울 맑아?")["답"], self.ask("오늘 서울 맑아?")["답"])
        for q in ("작년 12월 30일 서울 맑아?", "2025년 12월 30일 서울 맑아?", "12월 30일부터 비 와?"):
            self.assertNotEqual((sky.days(q, TODAY) or [None])[0], TODAY, q)

    def test_glance_and_missing(self):
        self.assertEqual(clear.glance(self.data, date(2026, 12, 31), ["서울"]), " 하늘은 흐릴 것으로 예상합니다.")
        self.assertEqual(clear.glance(SimpleNamespace(live=None), TODAY), "")
        self.assertEqual(clear.verdict(65, 5, 55), clear.BOTH)  # 「맑을 것으로 예상합니다. 눈이 올 확률은 55%입니다」라고 하던 것
        self.assertEqual(clear.verdict(65, 5, 40), "맑을 것으로 예상합니다.")
        self.assertEqual(clear.verdict(5, 80, 90), "흐릴 것으로 예상합니다.")
        self.data.live = Files()
        with self.assertRaises(Missing):
            self.ask("내일 맑아?")


class Years(unittest.TestCase):
    def setUp(self):
        self.data = SimpleNamespace(live=Files(), sky=pd.DataFrame(), town=None, spot_years=[2025, 2026], spots_ahead=pd.DataFrame(),
                                    spots=pd.DataFrame({"기온": 0.0}, index=pd.MultiIndex.from_product([pd.date_range("2025-01-01", "2026-12-28"), ["서울", "부산"]])))
        for y in (2025, 2026):
            t = pd.date_range(f"{y}-01-01", f"{y}-12-31" if y == 2025 else "2026-12-28")
            lit = [[0.0 if d.month == 7 else 9.0, 9.0 if y == 2025 else 3.0] for d in t]
            self.data.live.put(f"ask/air_{y}.json", json.dumps({"판": 2, "시작": f"{y}-01-01", "지점": ["서울", "부산"], "위도": [37.5, 35.0], "칸": {"해": lit, "안개": [[0, 0]] * len(t)}}))

    def ask(self, q):
        return clear.reply(q, self.data, TODAY)["답"]

    def test_counts(self):
        self.assertIn("2025년 1월 서울에서 맑은 날은 31일 가운데 31일입니다. 흐린 날은 0일이고, 볕이 난 시간을 모두 더하면 279시간", self.ask("작년 1월 서울 맑은 날 며칠이야?"))
        self.assertIn("맑은 날이 가장 많았던 곳은 부산(365일)", self.ask("작년에 맑은 날이 제일 많은 곳은?"))
        self.assertIn("흐린 날이 가장 많은 달은 7월(31일)", self.ask("작년 서울 흐린 날이 제일 많은 달은?"))
        self.assertIn("2025-07-03 서울은 흐렸습니다.", self.ask("2025년 7월 3일 서울 맑았어?"))

    def test_two_years_up_to_the_same_day(self):
        got = self.ask("부산은 작년이랑 올해 중에 언제가 더 맑았어?")
        self.assertIn("맑은 날은 2025년(12월 28일까지)에 더 많았습니다.", got)
        self.assertIn("362일", got)


class Weekend(unittest.TestCase):
    def test_bare_weekend_is_the_coming_one(self):
        """「주말 날씨」에 그저께 날씨를 답하던 것."""
        self.assertEqual(words.coming_day("주말 날씨", TODAY), "이번 주말 날씨")
        for q in ("지난 주말 날씨", "주말에 추웠어?", "주말 전기 사용량", "평일이랑 주말 기온 차이", "이번 주말 날씨"):
            with self.subTest(q):
                self.assertEqual(words.coming_day(q, TODAY), q)


if __name__ == "__main__":
    unittest.main()
