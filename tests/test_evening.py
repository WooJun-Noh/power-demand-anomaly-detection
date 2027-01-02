"""내일부터의 지역별 날씨 예상을 저녁에 내는 것(part4_forecast/evening.py)과, 그때도 오늘 치가 빠지지 않는 것."""

import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import pandas as pd

from analyst import morning
from part4_forecast import spots_ahead, spots_sky

evening, ROOT = spots_sky.evening, Path(__file__).parents[1]
TODAY, NEXT = pd.Timestamp("2026-12-27"), pd.Timestamp("2026-12-28")


class Evening(unittest.TestCase):
    def test_target(self):
        for at, ok, want in (("2026-12-27 19:59", True, TODAY), ("2026-12-27 20:10", True, NEXT), ("2026-12-27 21:10", False, TODAY), ("2026-12-28 00:10", True, NEXT)):
            self.assertEqual(evening.target(pd.Timestamp(at), lambda run: ok), want, at)  # noqa: B023

    def test_today_stays(self):
        with tempfile.TemporaryDirectory() as tmp:
            for k in ("sky", "spots", "snow"):
                (Path(tmp) / "forecast" / k).mkdir(parents=True)
            for made, v in ((TODAY, 1.0), (NEXT, 2.0)):
                days = pd.date_range(made, periods=7, name="날짜")
                at = pd.MultiIndex.from_product([days, ["서울", "부산"]], names=["날짜", "지점"])
                pd.DataFrame(v, at, spots_sky.COLUMNS).to_csv(Path(tmp) / f"forecast/sky/{made:%Y-%m-%d}.csv")
                pd.DataFrame({"쌓임": v}, at).to_csv(Path(tmp) / f"forecast/snow/{made:%Y-%m-%d}.csv")
                pd.DataFrame(v, days, ["서울", "부산"]).to_csv(Path(tmp) / f"forecast/spots/{made:%Y-%m-%d}.csv")
            with mock.patch.object(evening, "now", return_value=TODAY + pd.Timedelta(hours=21)):
                sky, (near, wide) = spots_sky.latest(tmp), spots_ahead.latest(tmp)
            self.assertEqual([sky.loc[(d, "서울"), "쌓임"] for d in pd.date_range(TODAY, periods=8)], [1.0] + [2.0] * 7)
            self.assertEqual(near["서울"].tolist(), [1.0] + [2.0] * 7)
            self.assertEqual(wide["서울"].iloc[0], wide["서울"].iloc[1])  # 둘 다 하루 앞의 예상이다
            with mock.patch.object(evening, "now", return_value=NEXT + pd.Timedelta(hours=1)):
                self.assertEqual(spots_sky.latest(tmp).index[0][0], NEXT)
                self.assertEqual(spots_ahead.latest(tmp)[0].index[0], NEXT)
            got = morning.weather(tmp, date(2026, 12, 27), [("서울", 0, 0), ("부산", 0, 0)])
            self.assertEqual([got[f"2026-12-{d}"]["최저"][0] for d in (27, 28, 29)], [1.0, 2.0, 2.0])

    def test_steps(self):
        run = (ROOT / ".github/workflows/collect-run.yml").read_text(encoding="utf-8")
        self.assertEqual(run.count("DAY=${SKY_DAY:-$(TZ=Asia/Seoul date +%F)}"), 6)
        self.assertLess(run.index("evening.py)"), run.index("SKY_DAY:-"))
        self.assertIn("pip install -q eccodes", run[run.index("지역별 날씨 예상을 낼 날"):run.index("evening.py)")])  # 이것이 없어 1월 2일 저녁 첫 회차가 오늘로 냈다
        self.assertEqual(len(re.findall(r'\[ "\$MODE" = daily \] \|\| \[ "\$\(TZ=Asia/Seoul date \+%H\)" = 00 \]', run)), 3)


if __name__ == "__main__":
    unittest.main()
