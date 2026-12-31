"""지난 해들의 하루 날씨(part4_forecast/old_days.py)가 시간 자료를 바르게 줄이고, 받은 달을 다시 받지 않는지."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from part4_forecast import old_days
from part4_forecast.asos_history import COLS


def hours(stn, first, n):
    """기온은 시각과 같고, 비는 낮 12시에만 2.5mm."""
    tm = pd.date_range(first, periods=n, freq="h")
    t = pd.DataFrame({"tm": tm, **{c: "" for c in COLS}, "stn": stn})
    return t.assign(ta=[str(x) for x in tm.hour], rn=["2.5" if h == 12 else "" for h in tm.hour])


class OldDays(unittest.TestCase):
    def test_shrink(self):
        d = old_days.shrink(hours("108", "2020-01-01", 47))
        first, second = d.iloc[0], d.iloc[1]
        self.assertEqual(first[["평균", "최저", "최고", "아침", "강수"]].tolist(), [11.5, 0, 23, 3, 2.5])
        self.assertTrue(second[["평균", "최저", "최고", "아침"]].isna().all())  # 한 시간이 빈 날의 기온은 쓰지 않는다
        self.assertEqual(second["강수"], 2.5)

    def test_does_not_ask_twice(self):
        asked = []

        def month(key, stn, first, last):
            asked.append((stn, first.month))
            return None if (stn, first.month) == ("90", 2) else hours(stn, first, 24)
        with tempfile.TemporaryDirectory() as f, mock.patch.object(old_days, "month", month), mock.patch.object(old_days.kma_asos, "stations", lambda: ["90", "108"]):
            self.assertEqual(old_days.main(2020, f), 1)
            self.assertEqual(len(asked), 24)
            asked.clear()
            old_days.main(2020, f)
            self.assertEqual(asked, [("90", 2)])
            self.assertEqual(len(pd.read_csv(Path(f) / "days_2020.csv.gz")), 23)


if __name__ == "__main__":
    unittest.main()
