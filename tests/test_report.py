"""가상 수요로 어제 보고서를 시험한다.

    python -m unittest discover -s tests
"""

import unittest

import numpy as np
import pandas as pd

from analyst import report
from analyst.analyses import anomaly


def fake_demand(weeks=10, spike_day=None):
    idx = pd.date_range("2025-03-03", periods=weeks * 168, freq="h")
    rng = np.random.default_rng(0)
    v = 60000 + 8000 * np.sin((idx.hour - 6) / 24 * 2 * np.pi) + rng.normal(0, 300, len(idx))
    x = pd.Series(v, index=idx)
    if spike_day is not None:
        x[spike_day + " 10:00":spike_day + " 12:00"] += 6000
    return x


class TestReport(unittest.TestCase):
    def test_spike_yesterday_is_anomaly_with_past_only_reason(self):
        x = fake_demand(spike_day="2025-05-07")
        d = anomaly.judge_day(x[:"2025-05-07 23:00"], "2025-05-07", country="")
        hit = d[d["분류"] == "이상"]
        self.assertEqual(list(hit.index.hour), [10, 11, 12])
        self.assertTrue(all("앞 4주" in r and "앞뒤" not in r for r in hit["이유"]))

    def test_confirmed_is_28_days_back(self):
        x = fake_demand(spike_day="2025-04-09")
        day, d = anomaly.judge_confirmed(x[:"2025-05-07 23:00"], "2025-05-07", country="")
        self.assertEqual(day, pd.Timestamp("2025-04-09"))
        self.assertEqual(list(d[d["분류"] == "이상"].index.hour), [10, 11, 12])

    def test_markdown_has_both_sections(self):
        x = fake_demand(spike_day="2025-05-07")
        text = report.build(x[:"2025-05-07 23:00"], "2025-05-07")
        self.assertIn("2025-05-07(수) 전력수요 보고서", text)
        self.assertIn("어제 판정(잠정)", text)
        self.assertIn("2025-04-09(수) 확정 판정", text)
        self.assertIn("| 10~12시 | 이상 | 높음 |", text)

    def test_collect_failure_is_shown_on_top(self):
        x = fake_demand(spike_day="2025-05-07")
        text = report.build(x[:"2025-05-07 23:00"], "2025-05-07", collect_failed=True)
        self.assertIn("수집이 일부 실패했습니다", text.split("## 하루 요약")[0])
        self.assertNotIn("수집이 일부 실패", report.build(x[:"2025-05-07 23:00"], "2025-05-07"))

    def test_scale_default_unchanged_and_hour_scale_differs_by_hour(self):
        # 기본(global)은 전체 기간 차이의 표준편차 하나, hour는 시각마다 다른 값
        import detect
        x = fake_demand(spike_day="2025-05-07")
        g = detect.classify(x, "", scale="global")
        h = detect.classify(x, "", scale="hour")
        self.assertEqual((g["차이"] / g["z"]).dropna().round(6).nunique(), 1)
        self.assertGreater((h["차이"] / h["z"]).dropna().round(6).nunique(), 1)
        self.assertTrue(g.equals(detect.classify(x, "")))
        with self.assertRaises(ValueError):
            detect.classify(x, "", scale="day")

    def test_hour_scale_comparison_lists_hour_only_hours(self):
        x = fake_demand(spike_day="2025-05-07")
        base = anomaly.judge_day(x[:"2025-05-07 23:00"], "2025-05-07", country="")
        hour = base.copy()
        hour.loc[pd.Timestamp("2025-05-07 03:00"), ["분류", "방향", "z"]] = ["이상", "낮음", -2.7]
        lines = report.compare_lines(base, hour)
        self.assertIn("- 시각별 방식에서만 「이상」: 03시(낮음, z -2.70)", lines)
        self.assertIn("비교용", report.build(x[:"2025-05-07 23:00"], "2025-05-07"))

    def test_too_little_history(self):
        x = fake_demand(weeks=2)
        text = report.build(x, "2025-03-12")
        self.assertIn("3주 미만", text)


if __name__ == "__main__":
    unittest.main()
