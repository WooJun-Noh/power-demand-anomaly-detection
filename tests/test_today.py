"""첫 화면 요약(analyst/today.py): 없는 자료는 비우고, 지난 예측을 앞날 예측처럼 내지 않는지 본다."""

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyst import today


class TodayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = pd.Timestamp("2027-01-05 10:05", tz="Asia/Seoul").to_pydatetime()

    def forecast(self, day):
        idx = pd.date_range(day, periods=24, freq="h", name="시각")
        path = self.root / "price_forecast" / f"{day}.csv"
        path.parent.mkdir(exist_ok=True)
        pd.DataFrame({"모델": range(24)}, index=idx).to_csv(path)

    def test_empty(self):
        got = today.build(self.root, self.now)
        self.assertEqual([got["수요"], got["예측"], got["어제"]], [None] * 3)
        self.assertEqual(got["가격"], {"실제": None, "예측": None, "채점": None})
        self.assertIn("전력수요 수집이 멈춤", [p["제목"] for p in got["문제"]])
        json.dumps(got)

    def test_weather_uses_whole_days_only(self):
        d = self.root / "raw" / "kma_asos"
        d.mkdir(parents=True)
        for day, hours in ((24, 24), (25, 10)):
            items = [{"tm": f"2026-12-{day} {h:02d}:00", "ss": "0.1", "ta": "2.0"} for h in range(hours)]
            (d / f"2026-12-{day}.jsonl").write_text(json.dumps({"stations": [{"stnId": "90", "items": items}]}) + "\n", encoding="utf-8")
        got = today.weather(self.root)
        self.assertEqual(got["날"], [["2026-12-24", 2.0, 2.4]])
        self.assertIsInstance(got["작년"], float)

    def test_money_for_each_tab(self):
        gu = lambda n, v: {"구": n, "1년(%)": v, "전세 1년(%)": None, "전세가율(%)": 60.0}  # noqa: E731
        home = {"마지막 거래": "2026-12-24", "1년(%)": 1.0, "지수": {f"2026-{m:02d}": m for m in range(1, 13)},
                "구": [gu("가구", None), gu("나구", 1.0), gu("다구", 3.0)], "동": [{"구": "다구", "동": "라동", "1년(%)": 5.0, "거래": 30}]}
        d = self.root / "dashboard"
        d.mkdir(parents=True, exist_ok=True)
        (d / "nation.json").write_text(json.dumps({"인천": home, "서울": home | {"1년(%)": 15.0, "84㎡(만원)": 109000}}), encoding="utf-8")
        got = today.money(self.root)
        self.assertEqual([g[0] for g in got["집값"]["구"]], ["다구", "나구"])  # 견줄 거래가 모자란 구는 뺀다
        self.assertEqual((got["집값"]["동"], got["집값"]["흐름"][-1]), ([["다구 라동", 5.0, 30]], 12))
        self.assertEqual({k: (h["1년(%)"], h["84㎡(만원)"]) for k, h in got["집값"]["다른 곳"].items()}, {"서울": (15.0, 109000)})
        self.assertIsNone(got["주가"])

    def test_demand_last_week(self):
        x = pd.Series(100.0, pd.date_range("2027-01-01", "2027-01-05 09:00", freq="h"))
        self.assertIsNone(today.demand_now(x)["지난주"])
        x[pd.Timestamp("2026-12-29 09:00")] = 80.0
        self.assertEqual(today.demand_now(x.sort_index()), {"시각": "2027-01-05T09", "값": 100, "지난주": 80})

    def test_prices(self):
        smp = pd.Series(90.0, pd.date_range("2027-01-04", periods=47, freq="h"))  # 1월 5일은 한 시간이 빔
        self.forecast("2027-01-05")
        got = today.prices(self.root, smp)
        self.assertEqual((got["실제"]["날짜"], got["예측"]["날짜"]), ("2027-01-04", "2027-01-05"))
        smp[pd.Timestamp("2027-01-05 23:00")] = 90.0  # 실제가 다 들어오면 그날 예측은 싣지 않는다
        got = today.prices(self.root, smp)
        self.assertEqual((got["실제"]["날짜"], got["예측"]), ("2027-01-05", None))


if __name__ == "__main__":
    unittest.main()
