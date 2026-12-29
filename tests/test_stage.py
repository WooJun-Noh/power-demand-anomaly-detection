"""컴퓨터 화면의 그림 자료(analyst/stage.py): 자료가 없어도 멈추지 않고, 지난 날은 빼고, 화면이 부르는 이름과 어긋나지 않는지 본다."""

import contextlib
import io
import json
import re
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from analyst import stage

ROOT = Path(__file__).resolve().parents[1]


class StageTest(unittest.TestCase):
    def test_nothing_yet(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as said:
            got = stage.build(tmp, datetime(2027, 1, 5, 10))
        self.assertEqual(got, {"전기": None, "주가": None})
        self.assertIn("::warning::컴퓨터 화면의 그림 자료를 만들지 못함: 땅", said.getvalue())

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
        self.assertEqual(got, {"날": "2027-01-05", "값": [1800, 2000, 1790, None]})

    def test_homes_are_yearly_prices(self):
        """달마다의 지수로 낸 한 해의 오르내림은 카드의 값과 크게 다르다. 그림에는 해마다의 값을 쓴다."""
        gu = {"구": "수원 영통구", "해마다 84㎡(만원)": {"2025": 60000, "2026": 70000}, "지수": {}}
        nation = {"경기": {"구": [gu], "5년(%)": -11.6, "마지막 거래": "2026-12-27"}}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "dashboard").mkdir()
            (Path(tmp) / "dashboard" / "nation.json").write_text(json.dumps(nation), encoding="utf-8")
            got = stage.homes(tmp, ["경기 화성시", "경기 수원시 영통구"])
        self.assertEqual([got["해"], got["값"], got["같은 집 5년(%)"]], [["2025", "2026"], {"1": [60000, 70000]}, {"경기": -11.6}])

    def test_every_tab_has_a_picture(self):
        js = (ROOT / "site" / "stage.js").read_text(encoding="utf-8")
        tabs = json.loads(re.search(r"const ASKS = (\{.*?\n\});", (ROOT / "site" / "answer.js").read_text(encoding="utf-8"), re.S)[1])
        scenes = re.findall(r"(\S+): \w+", re.search(r"const SCENES = \{(.*?)\};", js)[1])
        self.assertEqual(sorted(scenes), sorted(tabs))

    def test_pictures_leave_time_to_read(self):
        """장면이 너무 빨리 넘어간다는 말을 들었다(2026-12-29). 보통 속도에서는 한 장면을 3초 이상 보인다."""
        js = (ROOT / "site" / "stage.js").read_text(encoding="utf-8")
        paces = [json.loads(p) for p in re.findall(r"pace: (\[[\d., ]+\])", js)]
        self.assertEqual(len(paces), 3)
        for slow, usual, fast in paces:
            self.assertTrue(slow > usual > fast and usual >= 3)


if __name__ == "__main__":
    unittest.main()
