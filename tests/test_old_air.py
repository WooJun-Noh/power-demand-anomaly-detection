"""지난 해들의 바람 · 습도 · 체감온도 · 쌓인 눈: 줄인 파일(past.write_air)과 답(ask/old_air.py)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from analyst.ask import live, old_air, past, wind
from tests.test_ask_page import full

TODAY = date(2026, 12, 26)
IDS = {"100": "대관령", "108": "서울"}


def history(root):
    """2025 · 2026년. 바람은 서울 3m/s에 2025-04-12만 15m/s, 습도는 7월만 90%, 눈은 2025-12-04 서울 5cm."""
    (root / "history").mkdir(parents=True)
    for y in (2025, 2026):
        t = pd.date_range(f"{y}-01-01", "2026-12-23 23:00" if y == 2026 else f"{y}-12-31 23:00", freq="h")
        cold = np.where(t.month.isin([12, 1, 2]), -5.0, 20.0)
        x = {k: pd.DataFrame({s: v for s in IDS}, index=t, dtype=float) for k, v in {"기온": cold, "바람": 3.0, "습도": np.where(t.month == 7, 90, 50), "강수": np.nan, "적설": np.nan}.items()}
        x["바람"].loc[x["바람"].index.normalize() == "2025-04-12", "108"] = 15
        x["바람"]["100"] += 2
        snow = t.normalize().isin(pd.to_datetime(["2025-12-04", "2026-01-10"]))
        x["적설"].loc[snow, "108"], x["강수"].loc[snow, "108"] = 5.0, 0.5
        x["적설"].loc[snow, "100"], x["강수"].loc[snow, "100"] = 20.0, 1.0
        x["적설"].loc[t.normalize() == f"{y}-08-01", "108"] = 3.0  # 한여름에 튄 값
        for k, v in x.items():
            v.rename_axis("시각").to_csv(root / "history" / f"asos_{y}_{k}.csv.gz")


class OldAir(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            history(root)
            raw = root / "raw" / "kma_asos"
            raw.mkdir(parents=True)
            for day, ws in (("2026-12-23", "99"), ("2026-12-24", "11")):  # 이미 있는 날은 지난 자료를 쓴다
                rows = [{"stnId": i, "items": [{"tm": f"{day} {h:02d}:00", "ta": "-3", "ws": ws, "hm": "40", "rn": "", "dsnw": ""} for h in range(24)]} for i in IDS]
                (raw / f"{day}.jsonl").write_text(json.dumps({"stations": rows}), encoding="utf-8")
            past.write_air(root, root)
            cls.files = {f"ask/air_{y}.json": (root / f"air_{y}.json").read_text(encoding="utf-8") for y in (2025, 2026)}
            (root / "air_2025.json").write_text(cls.files["ask/air_2025.json"].replace("대관령", "바뀐곳"), encoding="utf-8")
            past.write_air(root, root)
            cls.kept = (root / "air_2025.json").read_text(encoding="utf-8")

    def setUp(self):
        self.d = full()
        self.d.spot_years, self.d.live = [2025, 2026], live.Files()
        for k, v in self.files.items():
            self.d.live.put(k, v)

    def say(self, q):
        r = old_air.snow(q, self.d, TODAY) or wind.reply(q, self.d, TODAY)
        return r["답"] if r else None

    def test_files(self):
        self.assertIn("바뀐곳", self.kept)  # 다 지난 해는 다시 만들지 않는다
        wind_ = json.loads(self.files["ask/air_2026.json"])["칸"]["바람"]
        self.assertEqual((wind_[-2], wind_[-1]), ([5, 3], [11, 11]))
        snow = json.loads(self.files["ask/air_2025.json"])["칸"]
        self.assertEqual(sum(r[1] or 0 for r in snow["새눈"]), 5)
        self.assertEqual(sum(r[1] or 0 for r in snow["눈"]), 5)

    def test_wind_and_damp(self):
        self.assertIn("서울에서 바람이 가장 셌던 날은 2025년 4월 12일(15.0m/s)", self.say("작년에 서울 바람 가장 셌던 날은?"))
        self.assertIn("가장 셌던 곳은 서울(15.0m/s, 4월 12일)", self.say("작년에 바람이 가장 셌던 곳은?"))
        self.assertIn("2025년 7월 서울의 습도는 평균 90%", self.say("2025년 7월 서울 습도는?"))
        self.assertIn("가장 높았던 달은 7월(90%)", self.say("습도가 가장 높은 달은?"))
        self.assertIn("2025년 7월에 습도가 더 높았습니다", self.say("2025년 7월과 2026년 6월 서울 습도 비교"))

    def test_feels_like(self):
        self.assertIn("가장 낮았던 곳은 대관령(-", self.say("작년 1월 체감온도 제일 낮았던 곳은?"))
        self.assertIn("견주지 않습니다", self.say("2025년 7월과 2025년 1월 체감온도 비교"))

    def test_snow(self):
        self.assertIn("새로 쌓인 날은 1일이고, 새로 쌓인 깊이를 모두 더하면 5.0cm", self.say("2025년 12월 서울 눈 얼마나 쌓였어?"))
        self.assertIn("가장 깊이 쌓인 곳은 대관령(20.0cm", self.say("작년에 눈 가장 많이 쌓인 곳은?"))
        self.assertIn("처음 쌓인 날은 2025년 12월 4일입니다(5.0cm)", self.say("작년 서울 첫눈 언제 왔어?"))
        self.assertIn("2026년 1월 10일입니다", self.say("서울에 마지막으로 눈 언제 왔어?"))
        self.assertIn("서울 1월 10일", self.say("눈 언제 왔어?"))
        self.assertIn("눈이 쌓인 적이 없습니다", self.say("2025년 8월 서울 눈 쌓였어?"))

    def test_left_to_others(self):
        for q in ("내일 서울 눈 와?", "눈 오는 날 전기 더 써?", "작년 서울 비 많이 왔어?", "12월 20일 서울 눈 쌓였어?"):
            self.assertIsNone(old_air.snow(q, self.d, TODAY), q)

    def test_asks_for_every_year_at_once(self):
        self.d.live = live.Files()
        with self.assertRaises(live.Missing) as e:
            old_air.reply("습도가 가장 높은 달은?", "습도", self.d, TODAY)
        self.assertEqual(e.exception.args, ("ask/air_2025.json", "ask/air_2026.json"))


if __name__ == "__main__":
    unittest.main()
