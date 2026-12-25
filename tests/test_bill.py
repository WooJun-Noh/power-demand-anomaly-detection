"""전기요금: 시간대와 단가를 손으로 셈한 값과 견준다."""

import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "part3_tool"))

import bill  # noqa: E402


def band(day, hour):
    r = bill.classify(pd.DatetimeIndex([f"{day} {hour:02d}:00"])).iloc[0]
    return r["계절"], r["시간대"], bool(r["할인"])


class BillTest(unittest.TestCase):
    def test_bands(self):
        for day, hour, want in [
            ("2026-07-15", 14, ("여름", "중간부하", False)), ("2026-07-15", 15, ("여름", "최대부하", False)),
            ("2026-07-15", 20, ("여름", "최대부하", False)), ("2026-07-15", 21, ("여름", "중간부하", False)),
            ("2026-07-15", 22, ("여름", "경부하", False)), ("2026-07-15", 7, ("여름", "경부하", False)),
            ("2026-01-14", 9, ("겨울", "최대부하", False)), ("2026-01-14", 12, ("겨울", "중간부하", False)),
            ("2026-01-14", 18, ("겨울", "최대부하", False)), ("2026-01-14", 19, ("겨울", "중간부하", False)),
            ("2026-04-18", 16, ("봄·가을", "중간부하", False)),  # 토요일의 최대부하 시간
            ("2026-04-18", 13, ("봄·가을", "중간부하", True)), ("2026-04-18", 14, ("봄·가을", "중간부하", False)),
            ("2026-04-19", 11, ("봄·가을", "경부하", True)),     # 일요일
            ("2026-05-05", 16, ("봄·가을", "경부하", False)),    # 어린이날(화)
            ("2026-07-18", 12, ("여름", "중간부하", False)),     # 여름 토요일은 할인 없음
        ]:
            self.assertEqual(band(day, hour), want, (day, hour))

    def test_flat_month_by_hand(self):
        """2026년 7월 내내 100kW: 평일 22일(제헌절 17일은 공휴일) · 토 4일 · 일요일과 공휴일 5일."""
        x = pd.Series(100.0, index=pd.date_range("2026-07-01", "2026-07-31 23:00", freq="h"))
        off = (bill.detect.holiday_names(x.index, "KR") != "").to_numpy() | (x.index.dayofweek == 6)
        rest = int(off.sum() / 24)
        sat = int(((x.index.dayofweek == 5) & ~off).sum() / 24)
        work = 31 - rest - sat
        low = (work + sat) * 10 + rest * 24
        mid = work * 8 + sat * 14
        high = work * 6
        self.assertEqual(low + mid + high, 744)
        r = bill.monthly(x, "선택Ⅱ").iloc[0]
        self.assertEqual([r["경부하"], r["중간부하"], r["최대부하"]], [low * 100, mid * 100, high * 100])
        self.assertAlmostEqual(r["전력량요금(원)"], 100 * (low * 116.0 + mid * 163.8 + high * 229.0), delta=1)
        self.assertEqual(r["기본요금(원)"], 100 * 8320)

    def test_options_and_shift(self):
        x = pd.Series(100.0, index=pd.date_range("2026-06-01", "2026-08-10 23:00", freq="h"))
        t = bill.options(x)
        self.assertEqual(t["셈한 달"].tolist(), [2, 2, 2])  # 열흘뿐인 8월은 뺀다
        self.assertEqual(t["가장 싼 것보다(원)"].min(), 0)
        self.assertEqual(t.loc[t["합(원)"].idxmin(), "선택요금"], "선택Ⅲ")  # 하루 내내 고르게 쓰면 기본요금이 비싼 쪽이 싸다
        s = bill.shift(x, "선택Ⅱ").iloc[0]
        self.assertAlmostEqual(s["중간부하로(원)"], s["옮긴 양"] * (229.0 - 163.8), delta=1)


if __name__ == "__main__":
    unittest.main()
