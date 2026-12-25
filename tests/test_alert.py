"""자동 알림: 걸릴 때만 걸리고, 같은 문제로 이슈를 두 번 열지 않는지 본다."""

import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from analyst import alert


class AlertTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        items = [{"baseDatetime": f"{t:%Y%m%d%H%M%S}", "currPwrTot": "60000"}
                 for t in pd.date_range("2027-01-05", "2027-01-05 09:55", freq="5min")]
        self.put("raw/kpx_today/2027-01-05.json", json.dumps({"pages": [{"item": items}]}))
        for name in alert.DAILY:
            self.put(f"raw/{name}/2027-01-04.jsonl", "")
        self.put("forecast/2027-01-05.csv", "")
        self.score(2.0)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def score(self, rate):
        self.put("forecast/scores.csv", f"날짜,모델,모델 오차율(%)\n2027-01-04,1500,{rate}\n")

    def test_quiet_when_fine(self):
        self.assertEqual(alert.check(self.root, pd.Timestamp("2027-01-05 10:20")), {})

    def test_each_problem(self):
        self.score(8.1)
        self.assertEqual(list(alert.check(self.root, pd.Timestamp("2027-01-05 10:20"))), ["수요 예측이 크게 빗나감"])
        self.assertEqual(list(alert.check(self.root, pd.Timestamp("2027-01-05 14:00"))),
                         ["전력수요 수집이 멈춤", "수요 예측이 크게 빗나감"])
        later = alert.check(self.root, pd.Timestamp("2027-01-08 04:00"))
        self.assertIn("오늘 수요 예측이 없음", later)
        self.assertIn("날씨(ASOS) 수집이 멈춤", later)
        self.assertNotIn("수요 예측이 크게 빗나감", later)  # 지난 일은 다시 알리지 않는다

    def test_sync_opens_once_and_closes(self):
        calls = []

        def fake(*args):
            calls.append(args[:3])
            return json.dumps([{"number": 7, "title": "가"}, {"number": 8, "title": "나"}])
        done = alert.sync({"나": "그대로", "다": "새 문제"}, "Me/repo", "Me", gh=fake)
        self.assertEqual(done, ["알림: 다", "닫음: 가"])
        self.assertIn(("issue", "close", "7"), calls)


if __name__ == "__main__":
    unittest.main()
