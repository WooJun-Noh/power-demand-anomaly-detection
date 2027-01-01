"""바람 · 눈 · 안개처럼 카드가 따로 없는 예상의 성적(analyst/marks.py)."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyst import marks


class Marks(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for d in ("forecast", "gen_forecast"):
            (self.root / d).mkdir()

    def put(self, name, rows):
        pd.DataFrame(rows).to_csv(self.root / name, index=False)

    def test_one_day_ahead_against_a_guess(self):
        day = lambda i: f"{pd.Timestamp('2027-01-01') + pd.Timedelta(days=i):%Y-%m-%d}"  # noqa: E731
        self.put("forecast/fog_scores.csv", [{"날짜": day(i), "며칠 뒤": a, "확률 점수": .03 + a, "보통 때로 말했다면": 1.02} for i in range(40) for a in (0, 1)])
        self.put("gen_forecast/scores.csv", [{"날짜": day(i), "며칠 뒤": 1, "비중 오차": 1.0, "지난주와 같다면": 2.0 if i else .5} for i in range(3)])
        fog, gen = marks.sheet(self.root)
        self.assertEqual((fog["날 수"], fog["처음"], fog["빗나감"], fog["기준"], fog["이긴 날"]), (30, day(10), 103.0, 102.0, 0))
        self.assertEqual((gen["날 수"], gen["빗나감"], gen["기준"], gen["이긴 날"]), (3, 1.0, 1.5, 2))
        self.assertEqual([r["이름"] for r in marks.behind([fog, gen])], ["안개가 낄 확률"])

    def test_days_without_a_guess_are_left_out(self):
        """기준을 적기 전에 채점한 줄만 있으면 견줄 수 없어 내지 않는다."""
        self.put("forecast/wind_scores.csv", [{"날짜": "2026-12-31", "며칠 뒤": 1, "값": "습도", "평균 차이": 3.0, "지점 수": 97}])
        self.assertEqual(marks.sheet(self.root), [])
        self.put("forecast/wind_scores.csv", [{"날짜": "2026-12-31", "며칠 뒤": 1, "값": k, "평균 차이": 3.0, "전날 그대로라면": w} for k, w in (("습도", 4.0), ("최저 습도", 9.0), ("최대 바람", None))])
        self.assertEqual([(r["이름"], r["기준"]) for r in marks.sheet(self.root)], [("평균 습도", 4.0)])


if __name__ == "__main__":
    unittest.main()
