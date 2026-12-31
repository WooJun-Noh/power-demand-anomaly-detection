"""「내 아침」 한 장(analyst/morning.py · site/morning.js): 동네의 이름과 번호가 지도와 맞는지, 말이 값과 맞는지, 어느 동네인지가 밖으로 나가지 않는지."""
import csv
import json
import re
import subprocess
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

from analyst import morning
from part4_forecast import spots_sky

ROOT = Path(__file__).resolve().parents[1]
TOWN = "서울 성동구"
ONE = {"최저": [-2.0], "최고": [6.0], "아침": [-2.0], "비": [[0], [0], [0], [0]], "기온": [[t] for t in (0, -1, -2, 0, 4, 6, 3, 1)], "양": [[0], [0]], "바람": [3.0], "최저 체감": [-5.0], "쌓임": [0], "맑음": [80], "흐림": [5], "안개": [0]}


def sheet(today, hour=8, day="2027-01-05", ago=None, **more):
    """성동구 하나와 지점 하나뿐인 나라의 한 장"""
    m = {"시군구": [TOWN], "코드": [["11200", ""]], "섞기": [[[0, 100]]], "날씨": {"2027-01-04": {**ONE, **(ago or {})}, "2027-01-05": {**ONE, **today}, "2027-01-06": ONE}, **more.pop("m", {})}
    code = f"""const M = require({json.dumps(str(ROOT / 'site/morning.js'))}), now = M.clock(new Date("2027-01-05T{hour:02d}:00:00+09:00"));
    console.log(JSON.stringify(M.sheet({json.dumps(m)}, {json.dumps(TOWN)}, {json.dumps(day)}, {{ ...{json.dumps(more)}, now }})))"""
    return json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)


class Morning(unittest.TestCase):
    def test_towns_follow_the_map(self):
        rows = list(csv.DictReader((ROOT / "analyst/history/towns.csv").read_text(encoding="utf-8").splitlines()))
        names = [t["n"] if isinstance(t, dict) else t for t in json.loads((ROOT / "site/where.json").read_text(encoding="utf-8"))["시군구"]]
        self.assertEqual({r["시군구"] for r in rows}, set(names))
        self.assertTrue(all(re.fullmatch(r"\d{5}", r["코드"]) for r in rows))

    def test_yesterday_is_measured_only_when_whole(self):
        """하루가 다 모이지 않은 날을 잰 값이라고 하면, 낮 기온이 아침 것이 된다"""
        names = list(pd.read_csv(spots_sky.NAMES, dtype=str).itertuples(index=False))[:3]
        def write(root, hours):  # noqa: E306
            f = Path(root) / "raw/kma_asos/2027-01-04.jsonl"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"stations": [{"stnId": n.stnId, "items": [{"tm": f"2027-01-04 {h:02d}:00", "ta": str(h - 5)} for h in range(hours)]} for n in names]}), encoding="utf-8")
        with tempfile.TemporaryDirectory() as root:
            write(root, 24)
            got = morning.measured(root, date(2027, 1, 4), [n.stnNm for n in names])
            self.assertEqual((got["최저"], got["최고"], got["아침"], got["잼"]), ([-5.0] * 3, [18.0] * 3, [-2.0] * 3, True))
            write(root, 10)
            self.assertIsNone(morning.measured(root, date(2027, 1, 4), [n.stnNm for n in names]))

    def test_calm_day(self):
        s = sheet({})
        self.assertEqual(s["제목"], "맑고 기온은 어제와 비슷하겠습니다.")
        self.assertEqual((s["챙길"], s["표"][0]["값"], s["표"][0]["차"]), ([], "-2도", "그대로"))

    def test_rain_that_has_passed_is_not_said(self):
        wet = {"비": [[0], [80], [0], [0]]}
        self.assertIn("오전에", sheet(wet)["제목"])
        self.assertIn("우산을 챙기세요.", sheet(wet)["챙길"])
        self.assertNotIn("오전", sheet(wet, hour=13)["제목"])

    def test_snow_and_rain_go_by_the_temperature(self):
        for temp, word in ((-4, "눈이"), (1, "비나 눈이"), (8, "비가")):
            self.assertIn(f"오후에 {word} 오겠고", sheet({"비": [[0], [0], [70], [0]], "기온": [[temp]] * 8, "최저": [temp], "최고": [temp]})["제목"])
        self.assertIn("올 수 있고", sheet({"비": [[0], [0], [45], [0]]})["제목"])

    def test_change_is_told_with_the_right_sign(self):
        up = sheet({}, ago={"아침": [-8.0], "최저": [-8.0], "최고": [0.0]})
        self.assertIn("어제보다 6도쯤 덜 춥겠습니다", up["제목"])
        self.assertEqual(up["표"][0]["차"], "6도 오름")
        self.assertIn("어제보다 6도쯤 춥겠습니다", sheet({}, ago={"아침": [4.0], "최저": [4.0], "최고": [12.0]})["제목"])

    def test_cold_night_after_a_mild_day(self):
        self.assertIn("밤에는 -9도까지", sheet({"기온": [[t] for t in (0, -1, -2, 0, 4, 6, 0, -9)]})["제목"])

    def test_dust_is_one_station_as_it_is(self):
        """이용 조건이 변경금지라 평균을 내지 않는다. 오래된 값은 지금처럼 적지 않는다"""
        spot = lambda name, v, grade, at: ["11200", "", "", name, "도시대기", v, grade, 50, "보통", at]  # noqa: E731
        air = {"곳": [spot("가", 20, "보통", "2027-01-05T08:00"), spot("나", 41, "나쁨", "2027-01-05T08:00")], "예보": {}}
        row = sheet({}, air=air)["표"][-1]
        self.assertEqual(row["값"], "41, 나쁨")
        self.assertIn("나 측정소의 8시", row["글"])
        self.assertNotIn("초미세먼지", [r["이름"] for r in sheet({}, hour=20, air=air)["표"]])

    def test_warning_reaches_only_its_town(self):
        alert = {"특보": {"받은 때": "2027-01-05T07:50:00+09:00", "지금": [["한파주의보", [["서울", ["서울동북권"]]]], ["강풍주의보", [["서울", ["서울서남권"]]]], ["풍랑주의보", [["서해중부먼바다", []]]]], "예비": []}}
        self.assertEqual([w["이름"] for w in sheet({}, alert=alert)["특보"]], ["한파주의보"])

    def test_warning_left_out_of_the_hills_only(self):
        """「봉화산지 제외」는 봉화군이 빠졌다는 말이 아니다"""
        js = (ROOT / "site/morning.js").read_text(encoding="utf-8").replace("return { sheet,", "return { covers, sheet,")
        ask = lambda area, town: json.loads(subprocess.run(["node", "-e", js + f"\nconsole.log(JSON.stringify(Morning.covers({json.dumps(area)}, {json.dumps(town)})))"], capture_output=True, text=True, check=True).stdout)  # noqa: E731
        area = ["경상북도", ["고령", "봉화산지"], True]
        self.assertEqual([ask(area, t) for t in ("경북 봉화군", "경북 고령군", "경북 경주시")], [[], None, []])

    def test_finds_are_of_here_or_the_nation(self):
        """성동구의 한 장에 대구의 일을 적지 않는다"""
        find = lambda key, where: {"열쇠": key, "제목": key, "글": "", "지역": where}  # noqa: E731
        finds = {"날": "2027-01-05", "오늘": [find("나라", None), find("대구", "대구")], "동네": {TOWN: [find("성동", TOWN)], "대구": [find("대구", "대구")]}}
        self.assertEqual([f["제목"] for f in sheet({}, finds=finds)["발견"]], ["성동", "나라"])

    def test_note_is_the_same_words(self):
        """알림은 화면과 같은 말로 온다. 자료를 받지 못했으면 날씨를 지어내지 않는다"""
        code = lambda x: f"const M = require({json.dumps(str(ROOT / 'site/morning.js'))}); console.log(JSON.stringify(M.note({x})))"  # noqa: E731
        ask = lambda x: json.loads(subprocess.run(["node", "-e", code(x)], capture_output=True, text=True, check=True).stdout)  # noqa: E731
        s = sheet({"비": [[0], [80], [0], [0]]})
        self.assertEqual(ask(json.dumps(s)), {"title": s["제목"].rstrip("."), "body": "성동구, 아침 -2도 낮 6도. 우산을 챙기세요."})
        self.assertTrue(ask(json.dumps(sheet({}, hour=21, day="2027-01-06")))["title"].startswith("내일 "))
        self.assertIn("받지 못했습니다", ask("null")["body"])

    def test_missing_parts_do_not_break_it(self):
        self.assertIsNone(sheet({}, day="2027-01-09"))
        self.assertEqual(sheet({}, m={"기름": None, "돈": None, "동네": None, "해": None, "쉬는 날": None})["값"], [])

    def test_town_never_leaves(self):
        """받는 주소에 동네가 들어가면, 어느 동네인지가 밖으로 나간다"""
        code = (ROOT / "site/morning.js").read_text(encoding="utf-8")
        for url in re.findall(r"`\$\{RAW\}([^`]*)`", code):
            self.assertNotIn("$", url)
        self.assertNotIn("fetch(", (ROOT / "site/sheet.js").read_text(encoding="utf-8").replace("await fetch(u, ", ""))

    def test_collect_makes_it(self):
        self.assertIn("python -m analyst.morning --collected store --out store/dashboard", (ROOT / ".github/workflows/collect-run.yml").read_text(encoding="utf-8"))
        self.assertTrue(callable(morning.main))


if __name__ == "__main__":
    unittest.main()
