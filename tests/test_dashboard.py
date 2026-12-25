import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst import dashboard  # noqa: E402


def demand(start, days):
    idx = pd.date_range(start, periods=days * 24, freq="h")
    return pd.Series(60000 + 10000 * np.sin(idx.hour / 24 * 2 * np.pi) + (idx.dayofweek >= 5) * -8000.0
                     + np.random.default_rng(0).normal(0, 300, len(idx)), index=idx)


class DashboardTest(unittest.TestCase):
    def test_empty(self):
        d = dashboard.build(pd.Series(dtype=float))
        self.assertEqual((d["시간"], d["날"]), ([], []))

    def test_last_30_days_with_provisional_and_confirmed(self):
        x = demand("2026-09-01", 100)
        x[pd.Timestamp("2026-12-08 10:00")] += 20000  # 앞 4주 안의 날에 넣은 이상
        d = dashboard.build(x[pd.Timestamp("2026-10-01"):], history=x[:pd.Timestamp("2026-09-30 23:00")])
        self.assertEqual(len(d["날"]), 30)
        self.assertEqual(len(d["시간"]), 30 * 24)
        status = {r["날짜"]: r["판정"] for r in d["날"]}
        self.assertEqual(status["2026-12-09"], "잠정")
        self.assertEqual(status["2026-11-10"], "확정")  # 마지막 날(12-09)에서 29일 전
        hit = [r for r in d["시간"] if r[0] == "2026-12-08T10"][0]
        self.assertEqual(hit[4], "이상")
        self.assertTrue(any(s["시작"] == "2026-12-08T10" and s["판정"] == "잠정" for s in d["구간"]))
        self.assertEqual(d["마지막 자료"], "2026-12-09T23")  # 화면이 「갱신」과 견줘 멈춘 수집을 알림
        self.assertEqual(len(hit), 7)  # 끝의 둘은 비교용 시각별 판정(z · 분류)
        self.assertIn("시각별만 구간", d)
        self.assertEqual(sum(r["시각별만"] for r in d["날"]),
                         sum(1 for r in d["시간"] if r[6] == "이상" and r[4] != "이상"))

    def test_sources_last_file(self):
        import tempfile
        root = Path(tempfile.mkdtemp())
        for name, day in (("kpx_today", "2026-12-20.json"), ("kpx_today", "2026-12-21.json"), ("kma_asos", "2026-12-19.jsonl")):
            (root / "raw" / name).mkdir(parents=True, exist_ok=True)
            (root / "raw" / name / day).write_text("{}", encoding="utf-8")
        self.assertEqual(dashboard.sources(root), {"kma_asos": "2026-12-19", "kpx_today": "2026-12-21"})

    def test_forecast_latest_day(self):
        import tempfile
        root = Path(tempfile.mkdtemp())
        self.assertIsNone(dashboard.forecast(root, pd.Series(dtype=float), pd.Series(dtype=float)))
        (root / "forecast").mkdir()
        idx = pd.date_range("2026-12-26", periods=24, freq="h")
        pd.DataFrame({"모델": 60000, "지난주 같은 시각": 61000, "만든 시각": "2026-12-26 00:01"}, index=idx).to_csv(
            root / "forecast" / "2026-12-26.csv", index_label="시각", encoding="utf-8-sig")
        real = pd.Series(59000.0, index=idx[:5])  # 새벽 5시까지만 들어온 날
        f = dashboard.forecast(root, real, pd.Series(dtype=float))
        self.assertEqual((f["날짜"], len(f["시간"]), f["채점"]), ("2026-12-26", 24, []))
        self.assertEqual(f["시간"][0], [0, 60000, 59000, None])
        self.assertIsNone(f["시간"][5][2])


if __name__ == "__main__":
    unittest.main()
