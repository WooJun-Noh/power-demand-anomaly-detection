"""data 브랜치 원본 → 분석용 표 변환 시험."""

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyst import store


def page(items):
    return {"response": {"header": {"resultCode": "00"}, "body": {"items": {"item": items}, "totalCount": len(items)}}}


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_demand_hour_mean_needs_9_samples(self):
        items = [{"baseDatetime": f"20261216{h:02d}{m:02d}00", "currPwrTot": 1000 * (h + 1) + m}
                 for h in (0, 1) for m in range(0, 60, 5)]
        items = items[:12 + 7]  # 1시는 7개뿐
        d = self.root / "raw" / "kpx_today"
        d.mkdir(parents=True)
        (d / "2026-12-16.json").write_text(json.dumps({"pages": [page(items)]}), encoding="utf-8")
        s = store.load_demand(self.root)
        self.assertAlmostEqual(s[pd.Timestamp("2026-12-16 00:00")], 1027.5)
        self.assertTrue(pd.isna(s[pd.Timestamp("2026-12-16 01:00")]))

    def test_missing_hours_filled_with_generation_total(self):
        """수요가 빈 시간은 그날 발전량 합계로 메우고, 있는 시간과 수요를 하나도 못 받은 날은 그대로 둔다."""
        d = self.root / "raw" / "kpx_today"
        d.mkdir(parents=True)
        items = [{"baseDatetime": f"2026121610{m:02d}00", "currPwrTot": 70000} for m in range(0, 60, 5)]
        (d / "2026-12-16.json").write_text(json.dumps({"pages": [page(items)]}), encoding="utf-8")
        g = self.root / "raw" / "kpx_gen"
        g.mkdir(parents=True)
        for day in ("20261215", "20261216"):
            rows = [{"baseDatetime": f"{day}{h:02d}{m:02d}00", "fuelPwr1": 9, "fuelPwr8": 60000, "fuelPwrTot": 50000 + h}
                    for h in (10, 11, 12) for m in range(0, 60, 5)][:-5]  # 12시는 7개뿐
            (g / f"{day[:4]}-{day[4:6]}-{day[6:]}.jsonl").write_text(json.dumps({"date": day, "pages": [page(rows)]}) + "\n", encoding="utf-8")
        s = store.load_demand(self.root)
        self.assertEqual(list(s.index), [pd.Timestamp("2026-12-16 10:00"), pd.Timestamp("2026-12-16 11:00")])
        self.assertEqual(list(s), [70000, 50011])  # 발전원을 더한 60,009가 아니라 합계

    def test_with_history_fills_empty_hours(self):
        idx = pd.date_range("2026-12-16", periods=24, freq="h")
        now, old = pd.Series(1.0, index=idx), pd.Series(2.0, index=idx)
        now.iloc[5] = float("nan")
        x = store.with_history(now, old)
        self.assertEqual((x.iloc[5], x.iloc[6]), (2.0, 1.0))

    def test_demand_drops_bad_rows_and_duplicates(self):
        items = [{"baseDatetime": f"2026121610{m:02d}00", "currPwrTot": 70000} for m in range(0, 60, 5)]
        items += [{"baseDatetime": "2026121610xx00", "currPwrTot": 1},      # 시각을 못 읽음
                  {"baseDatetime": "20261216100500", "currPwrTot": 0},      # 0은 값이 아님(같은 시각 앞 줄을 덮지 않음)
                  {"baseDatetime": "20261216101000", "currPwrTot": None}]   # 빈 값
        d = self.root / "raw" / "kpx_today"
        d.mkdir(parents=True)
        (d / "2026-12-16.json").write_text(json.dumps({"pages": [page(items)]}), encoding="utf-8")
        s = store.load_demand(self.root)
        self.assertEqual(s[pd.Timestamp("2026-12-16 10:00")], 70000)

    def test_weather_sum_sunshine_mean_temp_then_average_stations(self):
        def st(stn, ss, ta):
            items = [{"stnId": stn, "tm": f"2026-12-15 {h:02d}:00", "ss": ss, "ta": ta} for h in range(24)]
            return {"stnId": stn, "pages": [page(items)]}
        rec = {"stations": [st("90", "0.5", "2.0"), st("93", "", "4.0")]}
        d = self.root / "raw" / "kma_asos"
        d.mkdir(parents=True)
        (d / "2026-12-15.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
        w = store.load_weather(self.root)
        self.assertAlmostEqual(w.loc["2026-12-15", "일조"], 12.0)  # 빈 값 지점은 일조 평균에서 빠짐
        self.assertAlmostEqual(w.loc["2026-12-15", "기온"], 3.0)

    def test_weather_reads_slim_items_too(self):
        items = [{"tm": f"2026-12-16 {h:02d}:00", "ss": "1.0", "ta": "5.0"} for h in range(24)]
        rec = {"stations": [{"stnId": "90", "items": items}]}
        d = self.root / "raw" / "kma_asos"
        d.mkdir(parents=True)
        (d / "2026-12-16.jsonl").write_text(json.dumps(rec) + "\n", encoding="utf-8")
        w = store.load_weather(self.root)
        self.assertAlmostEqual(w.loc["2026-12-16", "일조"], 24.0)
        self.assertAlmostEqual(w.loc["2026-12-16", "기온"], 5.0)

    def test_weather_low_high_and_rain(self):
        def st(stn, ta, rn, snow):
            return {"stnId": stn, "items": [{"tm": f"2026-12-25 {h:02d}:00", "ss": "", "ta": str(ta + h % 2), "rn": rn if h == 3 else "", "dsnw": snow} for h in range(24)]}
        d = self.root / "raw" / "kma_asos"
        d.mkdir(parents=True)
        (d / "2026-12-25.jsonl").write_text(json.dumps({"stations": [st("90", -4, "3.0", "1.2"), st("93", 0, "0.0", ""), st("95", -2, "", "")]}) + "\n", encoding="utf-8")
        w = store.load_weather(self.root).loc["2026-12-25"]
        self.assertEqual([w[c] for c in ("최저", "최고", "강수", "비온곳", "눈쌓인곳", "곳")], [-2, -1, 1, 1, 1, 3])

    def test_half_received_day_is_left_out(self):
        """새벽에 받아 09시까지만 있는 날로는 하루 평균을 내지 않는다."""
        items = [{"tm": f"2026-12-24 {h:02d}:00", "ss": "0.0", "ta": "-3.0"} for h in range(10)]
        d = self.root / "raw" / "kma_asos"
        d.mkdir(parents=True)
        (d / "2026-12-24.jsonl").write_text(json.dumps({"stations": [{"stnId": "90", "items": items}]}) + "\n", encoding="utf-8")
        self.assertEqual(len(store.load_weather(self.root)), 0)

    def test_with_history_keeps_one_hourly_axis(self):
        h = pd.Series(1.0, index=pd.date_range("2025-12-30", periods=48, freq="h"))
        c = pd.Series(2.0, index=pd.date_range("2026-01-02", periods=24, freq="h"))
        s = store.with_history(c, h)
        self.assertEqual(len(s), 4 * 24)
        self.assertTrue(s["2025-12-31"].eq(1).all() and s["2026-01-01"].isna().all())


if __name__ == "__main__":
    unittest.main()
