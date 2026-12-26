"""앞날의 전국 평균기온(part4_forecast/outlook.py)과 「내일 추워?」 답."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from analyst.ask import data, web
from part4_forecast import outlook
from tests.test_ask_page import TODAY, full

TEMPS = [f"기온_{h:02d}" for h in range(0, 24, 3)]


def gfs(first, values):
    t = pd.DataFrame({c: values for c in TEMPS}, index=pd.date_range(first, periods=len(values), name="날짜"))
    return t.assign(일사_03_09=0.0)


class OutlookTest(unittest.TestCase):
    def test_reads_only_the_newest(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "forecast"
            (folder / "weather").mkdir(parents=True)
            self.assertTrue(outlook.latest(tmp).empty)
            gfs("2026-12-25", [9.0, 1.0]).to_csv(folder / "gfs.csv")
            gfs("2026-12-26", [7.0, 7.0]).to_csv(folder / "weather" / "2026-12-25.csv")  # 어제 받은 것은 쓰지 않는다
            self.assertEqual(list(outlook.latest(tmp).index), [pd.Timestamp("2026-12-26")])
            gfs("2026-12-27", [2.0, 3.0]).to_csv(folder / "weather" / "2026-12-26.csv")
            t = outlook.latest(tmp)
        add = pd.read_csv(outlook.FIX, index_col="달").at[12, "더할 값"]
        self.assertEqual(t["기온"].tolist(), [round(v + add, 1) for v in (1.0, 2.0, 3.0)])
        self.assertEqual(t["폭"].tolist(), pd.read_csv(outlook.WIDTH)["폭"].tolist()[:3])

    def test_answers(self):
        d = full()
        d.outlook = data.unpack(data.pack(d)).outlook  # 화면이 받는 파일을 거친 값으로
        say = lambda q, day=TODAY: web.reply(q, d, day)  # noqa: E731
        for q in ("내일 추워?", "내일 날씨 알려줘", "내일 오늘보다 추워?", "12월 27일 날씨"):
            self.assertTrue(say(q)["한줄"].startswith("내일 전국 평균기온은 -1.0°C쯤"), q)
            self.assertIn("오늘(2.0°C)보다 3.0°C 낮습니다", say(q)["답"], q)
        self.assertTrue(say("오늘 추워?")["한줄"].startswith("오늘 전국 평균기온은 2.0°C쯤"))
        self.assertIn("서울만의 예보는 없어", say("서울 내일 추워?")["알림"])
        self.assertIn("가장 추울 날은 내일(-1.0°C)", say("날씨 예보")["답"])
        self.assertIn("그 뒤의 날은 아직 예상이 없습니다", say("다음 주 추워?")["답"])
        for q in ("내일 비 와?", "열흘 뒤 날씨", "내일 비트코인 날씨"):
            self.assertFalse(say(q)["됨"], q)
        self.assertFalse(say("내일 추워?", TODAY + timedelta(days=30))["됨"])  # 묵은 예보로 답하지 않는다
        self.assertIn("12월 24일", web.human(say("12월 24일 날씨")["답"], date(2026, 12, 26)))

    def test_demand_question_is_not_taken(self):
        d = full()
        self.assertNotIn("기온", web.reply("내일 전기 얼마나 쓸까?", d, TODAY)["답"])


if __name__ == "__main__":
    unittest.main()
