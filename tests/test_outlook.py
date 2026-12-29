"""앞날의 전국 평균기온(part4_forecast/outlook.py)과 「내일 추워?」 답."""

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from analyst.ask import data, web
from part4_forecast import outlook, spots_ahead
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
        d.spots_ahead = pd.DataFrame()
        self.assertIn("서울 예보를 아직 받지 못해 전국 평균으로", say("서울 내일 추워?")["알림"])
        self.assertIn("가장 추울 날은 내일(-1.0°C)", say("날씨 예보")["답"])
        self.assertIn("그 뒤는 아직 예상이 없습니다", say("다음 주 추워?")["답"])
        for q in ("이번 주에 제일 추운 날 언제야", "이번 주 날씨 어때"):  # 지난 날이 아니라 오늘부터 일요일까지
            self.assertRegex(say(q)["답"], r"내일\s?\(?-1\.0°C", q)
        for q in ("열흘 뒤 비 와?", "열흘 뒤 날씨", "내일 비트코인 날씨"):
            self.assertFalse(say(q)["됨"], q)
        self.assertFalse(say("내일 추워?", TODAY + timedelta(days=30))["됨"])  # 묵은 예보로 답하지 않는다
        self.assertIn("12월 24일", web.human(say("12월 24일 날씨")["답"], date(2026, 12, 26)))

    def test_half_empty_year_is_not_called_the_year(self):
        d = full()
        d.weather = pd.concat([d.weather, pd.DataFrame({"일조": 1.0, "기온": [5.0, 2.0, 3.0]}, index=pd.date_range("2026-12-23", periods=3))])
        r = web.reply("올해 가장 추웠던 날은?", d, TODAY)
        self.assertTrue(r["한줄"].startswith("자료가 있는 3일 가운데 가장 추웠던 날은"), r["답"])
        self.assertNotIn(f"{TODAY.year}년 전국", r["답"])
        self.assertIn("3일의 자료만 있어", web.reply("올해 날씨 어땠어?", d, TODAY)["답"])

    def test_places(self):
        """곳을 말한 앞날의 기온. 자료를 화면이 받는 파일을 거친 값으로 바꿔 묻는다."""
        d = full()
        got = data.unpack(data.pack(d))
        d.spots_ahead, d.spots_width = got.spots_ahead, got.spots_width
        say = lambda q: web.reply(q, d, TODAY)  # noqa: E731
        for q in ("내일 서울 추워?", "서울 내일 날씨 알려줘", "내일 서울 몇 도야?"):
            self.assertTrue(say(q)["한줄"].startswith("내일 서울 평균기온은 -3.0°C쯤"), q)
        self.assertIn("오늘(0.0°C)보다 3.0°C 낮습니다", say("내일 서울 추워?")["답"])
        self.assertIn("어제(1.0°C)보다 4.0°C 낮습니다", say("내일 서울 어제보다 추워?")["답"])
        self.assertIn("1월 1일 서울 평균기온은 2.0°C쯤", say("서울 새해 첫날 날씨")["답"])
        self.assertNotIn("작년 같은 날은", say("내일 서울 작년보다 추워?")["답"])  # 이 시험 자료에는 지난 해의 지역 날씨가 없다
        with_sky, d.sky = d.sky, pd.DataFrame()
        self.assertIn("최저 · 최고기온 예상을 아직 받지 못해", say("내일 서울 최저기온")["알림"])
        self.assertFalse(say("내일 서울 비 와?")["됨"])
        d.sky = with_sky
        self.assertTrue(say("내일 서울이랑 부산 중 어디가 더 추워?")["한줄"].startswith("내일은 서울이 더 추울"))
        for q in ("내일 제일 추운 곳은 어디야?", "내일 어디가 제일 추워?"):
            self.assertIn("가장 추울 곳은 대관령(-9.0°C)", say(q)["한줄"], q)
        self.assertIn("가장 따뜻할 곳은 부산", say("내일 어디가 제일 따뜻해?")["한줄"])
        self.assertIn("서울 -3.0°C, 부산 6.0°C", say("내일 지역별 기온")["답"])
        for q, why in (("내일 서울 강남구 추워?", "「강남구」 날씨는 따로 없습니다"),
                       ("서울 열흘 뒤 날씨", "아직 없습니다"), ("내일 서울 전기 얼마나 써?", "지역별로 나눠 볼 수 없습니다")):
            self.assertFalse(say(q)["됨"], q)
            self.assertIn(why, say(q)["답"], q)

    def test_spots_file(self):
        """가장 최근에 받은 파일만 읽고, 폭은 며칠 뒤인가를 따라 넓어진다. 고칠 값은 지점 97곳에 다 있다."""
        fix = pd.read_csv(spots_ahead.FIX, index_col="지점")
        self.assertEqual(set(fix.index), set(pd.read_csv(spots_ahead.NAMES)["stnNm"]))
        self.assertTrue(fix[spots_ahead.MONTHS + ["폭"]].notna().all().all())
        self.assertTrue(set(" ".join(fix["격자"]).split()) <= set(spots_ahead.GRID))
        grid = pd.DataFrame(1.0, index=pd.date_range("2026-12-31", periods=2), columns=spots_ahead.GRID)
        t = spots_ahead.fixed(grid, fix)
        self.assertAlmostEqual(t.iloc[0]["서울"], 1 + fix.at["서울", "12월"])
        self.assertAlmostEqual(t.iloc[1]["서울"], 1 + fix.at["서울", "1월"])
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(spots_ahead.latest(tmp)[0].empty)
            folder = Path(tmp) / "forecast" / "spots"
            folder.mkdir(parents=True)
            t.to_csv(folder / "2026-12-30.csv", index_label="날짜")
            t.set_axis(pd.date_range("2027-01-01", periods=2)).to_csv(folder / "2026-12-31.csv", index_label="날짜")
            near, wide = spots_ahead.latest(tmp)
        self.assertEqual(near.index[0], pd.Timestamp("2027-01-01"))
        self.assertGreaterEqual(wide.iloc[1]["서울"], wide.iloc[0]["서울"])

    def test_mixed_forecast_is_used_for_the_country(self):
        """다른 예보를 섞은 날에만 지점별 예상의 평균을 전국 값으로 쓰고, 폭도 그 방법의 것을 쓴다."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "forecast"
            (folder / "spots").mkdir(parents=True)
            gfs("2026-12-30", [9.0]).to_csv(folder / "gfs.csv")
            pd.DataFrame({"서울": [2.0, 3.0], "부산": [4.0, 5.0]}, index=pd.date_range("2026-12-30", periods=2, name="날짜")).to_csv(folder / "spots" / "2026-12-30.csv")
            before, wide = outlook.latest(tmp), spots_ahead.latest(tmp)[1]
            pd.DataFrame({"날짜": ["2026-12-30"], "방법": ["세 예보를 섞고 최근 오차만큼 고치기"]}).to_csv(folder / "spots" / "ways.csv", index=False)
            after, narrow = outlook.latest(tmp), spots_ahead.latest(tmp)[1]
        self.assertEqual(len(before), 1)
        self.assertEqual(after["기온"].tolist(), [3.0, 4.0])
        self.assertFalse(after["폭"].isna().any())
        self.assertLess(narrow.iloc[0].mean(), wide.iloc[0].mean())

    def test_demand_question_is_not_taken(self):
        d = full()
        self.assertNotIn("기온", web.reply("내일 전기 얼마나 쓸까?", d, TODAY)["답"])


if __name__ == "__main__":
    unittest.main()
