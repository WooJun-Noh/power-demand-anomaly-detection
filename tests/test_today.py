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
