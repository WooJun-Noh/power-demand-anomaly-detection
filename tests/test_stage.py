"""첫 화면의 그림 자료(analyst/stage.py): 자료가 없어도 멈추지 않고, 지난 날은 빼고, 화면이 부르는 이름과 어긋나지 않는지 본다."""

import contextlib
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from analyst import morning, stage

ROOT = Path(__file__).resolve().parents[1]


class StageTest(unittest.TestCase):
    def test_nothing_yet(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as said:
            got = stage.build(tmp, datetime(2027, 1, 5, 10))
        self.assertEqual({k for k, v in got.items() if v}, {"해"})  # 해 뜨는 때는 계산이라 늘 있다
        self.assertIn("::warning::컴퓨터 화면의 그림 자료를 만들지 못함: 땅", said.getvalue())

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_a_station_speaks_for_its_own_city(self):
        """강릉의 지도 값이 가까운 대관령과 섞여 3도나 낮게 나오던 것. 지점이 있는 시군은 그 값을 그대로 쓴다."""
        js = (ROOT / "site" / "view.js").read_text(encoding="utf-8")
        code = re.search(r"^const CITY = .*?;$", js, re.M)[0] + re.search(r"^function spread\(.*?^}", js, re.M | re.S)[0]
        spots = [["강릉", 128.892, 37.77], ["대관령", 128.708, 37.672], ["광주", 126.896, 35.187], ["속초", 128.586, 38.196]]
        land = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))
        land = {"시군구": [n.replace("전남광주 서구", "광주 서구") for n in land["시군구"]], "사람": land["사람"], "식": land["식"]}  # 이름은 화면(index.html의 called)처럼 고쳐 넣는다
        run = f"{code};console.log(JSON.stringify(spread({json.dumps(spots)}, [-8, -17, -5, null], {json.dumps(land, ensure_ascii=False)})))"
        got = dict(zip(land["시군구"], json.loads(subprocess.run(["node", "-e", run], cwd=ROOT, capture_output=True, text=True, check=True, encoding="utf-8").stdout)))
        self.assertEqual((got["강원 강릉시"], got["광주 서구"]), (-8, -5))
        self.assertNotEqual(got["경기 광주시"], -5)  # 이름만 같은 경기 광주시에는 넣지 않는다
        self.assertTrue(-17 < got["강원 속초시"] < -5)  # 값이 빠진 지점은 이웃으로 채운다

    def test_islands_and_coasts_use_where_people_live(self):
        """울릉군이 백령도와 강화, 파주의 값으로 채워지고, 바닷가의 삼척이 태백과 섞여 5도 낮던 것."""
        land = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))
        self.assertEqual(len(land["사람"]), len(land["시군구"]))
        points = [["울릉도", 130.899, 37.481], ["백령도", 124.713, 37.974], ["동해", 129.124, 37.507], ["태백", 128.989, 37.17], ["정선군", 128.646, 37.382]]
        got = dict(zip(land["시군구"], morning.mixes(points, land)))
        self.assertEqual(got["경북 울릉군"], [[0, 100]])
        self.assertEqual(got["강원 삼척시"][0][0], 2)
        self.assertGreater(got["강원 삼척시"][0][1], 50)

    def test_weather_starts_today_and_splits_the_day(self):
        names = ["서울", "제주", "없는곳"]
        rows = pd.MultiIndex.from_product([pd.to_datetime(["2027-01-04", "2027-01-05"]), names])
        sky = pd.DataFrame({"최저": -3.0, "최고": 4.0, "새벽": 10.0, "오전": 60.0, "오후": 20.0, "밤": 5.0}, index=rows)
        with mock.patch.object(stage.spots_sky, "latest", return_value=sky):
            got = stage.weather("", {"서울": [127.0, 37.6], "제주": [126.5, 33.5]}, date(2027, 1, 5))
        self.assertEqual([p[0] for p in got["지점"]], ["서울", "제주"])  # 자리를 모르는 지점은 뺀다
        self.assertEqual(got["장면"], [["2027-01-05", "아침", [-3.0, -3.0], [60, 60]], ["2027-01-05", "낮", [4.0, 4.0], [20, 20]]])

    def test_gas_price_of_a_ward_is_the_city(self):
        s = {"시군구": {"경기 수원시": {"날": "2027-01-05", "값": [1800.4]}, "서울 중구": {"날": "2027-01-04", "값": [1999.6]}, "세종 세종시": {"날": "2027-01-05", "값": [1790]}}}
        got = stage.fuel(["경기 수원시 영통구", "서울 중구", "세종", "경기 화성시"], s)
        self.assertEqual([got["날"], got["값"], got["도시"]["서울"], got["도시"]["부산"]], ["2027-01-05", [1800, 2000, 1790, None], 2000, None])

    def test_town_signs_are_the_last_year(self):
        """65세 이상 · 혼자 사는 집 · 의사 · 빈집 지도. 두 번째 줄(비율)을 쓰고, 시에 딸린 구는 시의 값을, 아직 안 나온 곳은 비워 둔다."""
        d = {"값": {"빈집": {"해": ["2024", "2025"], "값": {"경기 수원시": [[900, 1000], [3.9, 4.26]], "서울 중구": [[90, None], [5.1, None]]}}}}
        self.assertEqual(stage.per_head(["경기 수원시 영통구", "서울 중구", "서울 종로구"], d, "빈집"), {"해": 2025, "값": [4.3, None, None]})

    def test_homes_are_yearly_prices(self):
        """달마다의 지수로 낸 한 해의 오르내림은 카드의 값과 크게 다르다. 그림에는 해마다의 값을 쓴다."""
        gu = lambda name, v: {"구": name, "해마다 84㎡(만원)": {"2025": 60000, "2026": v}, "지수": {}}  # noqa: E731
        nation = {k: {"구": [gu(name, v)], "5년(%)": -11.6, "마지막 거래": "2026-12-27"} for k, name, v in (("경기", "수원 영통구", 70000), ("광주", "북구", 40000), ("세종", "세종시", 50000), ("부산", "북구", 45000))}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "dashboard").mkdir()
            (Path(tmp) / "dashboard" / "nation.json").write_text(json.dumps(nation), encoding="utf-8")
            got, late = (stage.homes(tmp, ["경기 화성시", "경기 수원시 영통구", "전남광주 북구", "세종", "부산 북구"], day) for day in (date(2027, 1, 1), date(2027, 2, 1)))
        self.assertEqual([got["해"], got["값"]], [["2025", "2026"], {"1": [60000, 70000], "2": [60000, 40000], "3": [60000, 50000], "4": [60000, 45000]}])
        self.assertEqual(got["모으는 곳"], [k for k in stage.REGIONS if k not in nation])
        self.assertEqual((got["다 모을 날"], late["다 모을 날"]), ("2027-01-03", ""))  # 그날이 지났는데도 덜 찼으면 언제라고 말하지 않는다

    def tabs(self):
        subs = json.loads(re.search(r"const ASKS = (\{.*?\n\});", (ROOT / "site" / "answer.js").read_text(encoding="utf-8"), re.S)[1])
        return [f"{big}/{small}" for big, x in subs.items() for small in x]

    def modes(self):
        """갈래마다 그림을 고르는 코드(view.js의 MODES)."""
        js = re.search(r"^const MODES = \{(.*?)^\};", (ROOT / "site" / "view.js").read_text(encoding="utf-8"), re.S | re.M)[1]
        parts = re.split(r'^  "([^"]+/[^"]+)": ', js, flags=re.M)
        return dict(zip(parts[1::2], parts[2::2]))

    def test_every_tab_has_a_picture(self):
        self.assertEqual(list(self.modes()), self.tabs())

    def test_every_tab_has_its_own_picture(self):
        """작은 갈래를 눌러도 화면의 선이 그대로이던 것(2026-12-30). 갈래마다 제 그래프나 지도가 있어야 한다."""
        made = {k: re.findall(r"\b(?:map|line|bars|ahead|babies|sent|of)\(|k: \"(?:map|glance)\"", v) for k, v in self.modes().items()}
        self.assertEqual([k for k, v in made.items() if not v], [])
        self.assertEqual(len(set(self.modes().values())), len(made))

    def test_maps_wait_for_the_land(self):
        """지도를 그리는 갈래만 땅(map.json)을 받는다. 빠뜨리면 그 갈래의 지도가 조용히 사라진다."""
        js = (ROOT / "site" / "view.js").read_text(encoding="utf-8")
        lands = set(json.loads(f'[{re.search(r"const LANDS = new Set\(\[(.*?)\]", js)[1]}]'))
        self.assertEqual(lands, {k for k, v in self.modes().items() if re.search(r"\bmap\(\"|\bmap\(`|=> map\(|k: \"map\"", v)})

    def test_map_has_every_town(self):
        land = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))
        self.assertEqual({len(land[k]) for k in ("시군구", "길", "자리")}, {256})
        self.assertEqual(len(set(land["시군구"])), 256)

    def test_pictures_leave_time_to_read(self):
        """장면이 너무 빨리 넘어간다는 말을 들었다(2026-12-29). 보통 속도에서는 한 장면을 3초 이상 보이고, 빠르기를 고를 수 있어야 한다."""
        js = (ROOT / "site" / "view.js").read_text(encoding="utf-8")
        slow, usual, fast = json.loads(re.search(r"const PACE = (\[[\d., ]+\])", js)[1])
        self.assertTrue(slow > usual > fast and usual >= 3)
        for word in ("느리게", "보통", "빠르게"):
            self.assertIn(word, js)

    def test_only_full_days_make_the_grid(self):
        s = pd.Series(range(72), index=pd.date_range("2027-01-01", periods=72, freq="h"), dtype=float)
        s["2027-01-02 05:00"] = float("nan")
        got = stage.grid(s, 1)
        self.assertEqual([got["날"], len(got["값"]), got["값"][1][0]], [["2027-01-01", "2027-01-03"], 2, 48])

    def test_city_label_is_the_whole_city(self):
        """구 하나의 값을 도시 이름 밑에 적지 않는다."""
        v = [10, 30, 5, 7]
        got = stage.city(["서울 중구", "서울 종로구", "전남광주 동구", "전남광주 목포시"], lambda ids: sum(v[i] for i in ids) / len(ids) if ids else None)
        self.assertEqual({k: x for k, x in got.items() if x is not None}, {"서울": 20, "광주": 5})


if __name__ == "__main__":
    unittest.main()
