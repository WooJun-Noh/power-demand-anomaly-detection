"""첫 화면의 「한눈에」(analyst/glance.py): 오를지 내릴지를 언제 말하고 언제 말하지 않는지"""

import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from analyst import ahead, glance

ROOT = Path(__file__).parent.parent
DAY = pd.Timestamp("2027-01-02")


class TestGlance(unittest.TestCase):
    def test_colour_only_when_it_beats_always_one_way(self):
        """환율(48 대 58)과 S&P 500(67 대 75)처럼 늘 오른다고 하는 것보다 못하면 방향을 말하지 않는다"""
        self.assertEqual(glance.trust(69, 53), "또렷")
        self.assertEqual(glance.trust(65, 60), "조금")
        self.assertEqual([glance.trust(*x) for x in ((48, 58), (67, 75), (72, 72))], ["모름"] * 3)
        self.assertEqual(glance.trust(70, 35), "조금")  # 늘 내린다고만 해도 65%인 때

    def test_tally_counts_only_told_days(self):
        i = pd.date_range("2026-01-01", periods=100)
        old = pd.Series(100., i)
        real = old + np.where(np.arange(100) % 2, 10., -10.)
        new = old + np.where(np.arange(100) % 2, 8., -8.)
        new.iloc[:20] = 100.1  # 거의 그대로라고 본 날은 세지 않는다
        got = glance.tally(new, old, real)
        self.assertEqual((got["맞힘"], got["말한 몫"], got["오른 몫"]), (100, 80, 50))
        self.assertIsNone(glance.tally(new[:10], old[:10], real[:10]))

    def test_small_move_is_the_same(self):
        row = lambda then: glance.one(DAY, {}, 100, then, 5, 8, 1)["말"]  # noqa: E731
        self.assertEqual([row(v) for v in (101.9, 98.1, 103, 97)], [0, 0, 1, -1])

    def test_power_is_hushed_by_tomorrow_s_width(self):
        """171MW 차이에 「오름」이라 하던 것. 채점은 그날 0시의 예상이라 덜 빗나가므로, 내일의 폭이 더 넓으면 그것으로 거른다"""
        i = pd.date_range("2026-10-01", "2027-01-02 15:00", freq="h")
        used = pd.Series(70000. + 2000 * (i.dayofyear.to_numpy() % 2), i)
        guess = used.resample("D").max() + 100
        def say(top, wide):
            d = {"앞으로": [["2027-01-03", top, 0, top - wide, top + wide]], "고친 예측": [["16", 71000]]}
            with mock.patch.object(glance.stage, "used", return_value=used), mock.patch.object(glance, "learned", return_value={k: pd.Series([v]) for k, v in guess.items()}):
                return glance.power(ROOT, d, DAY)["말"]
        self.assertEqual([say(max(71000, used.iloc[-1]) + gap, wide) for gap, wide in ((171, 3000), (171, 100), (2500, 3000))], [0, 1, 1])

    def test_oil_looks_only_back(self):
        """그날의 값을 보고 그날을 맞히지 않는다"""
        i = pd.date_range("2026-12-01", periods=20)
        s = pd.Series(1800. - np.arange(20), i)
        self.assertAlmostEqual(glance.tomorrow_oil(s).iloc[-1], 1780)
        late = s.copy()
        late.iloc[-1] += 50
        self.assertEqual(glance.tomorrow_oil(s)[i[-1]], glance.tomorrow_oil(late)[i[-1]])

    def test_oil_before_nine(self):
        """오늘 값이 아직 안 들어온 이른 아침에도 내일을 낸다"""
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "ask").mkdir()
            for last in ("2027-01-01", "2027-01-02"):
                days = pd.date_range(end=last, periods=80)
                rows = {f"{k:%Y-%m-%d}": [1900 - j + 3 * np.sin(j), 1800 - j + 3 * np.cos(j)] for j, k in enumerate(days)}
                (Path(t) / "ask/oil.json").write_text(json.dumps({"나라": rows}), encoding="utf-8")
                self.assertEqual([r["이름"] for r in glance.oil(t, DAY)], ["휘발유값", "경유값"])
            self.assertEqual(glance.oil(t, DAY + pd.Timedelta(days=3)), [])  # 며칠 멈춘 자료로는 말하지 않는다

    def test_missing_parts_do_not_stop_the_rest(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(glance.build(t, DAY.tz_localize("Asia/Seoul"), {}), {"오늘": "2027-01-02", "내일": [], "뒤": []})

    def test_line_that_only_repeats_the_past(self):
        """석 달 앞서 낸 예상이 그때 값을 옮긴 것이면 그렇다고 적는다(우준 1/2, 환율)"""
        old = [1000, 1100, 1050, 1200, 1300, 1250, 1400]
        x = {"지난": ["2026-06", old], "되짚음": [None] * 3 + [v + 2 for v in old[:4]], "잰": {"달": 3}}
        self.assertTrue(ahead.moved(x))
        self.assertFalse(ahead.moved(x | {"되짚음": [None] * 3 + [v + 60 for v in old[:4]]}))

    def test_paths_are_real(self):
        tabs = json.loads(re.search(r"const ASKS = (\{.*?\n\});", (ROOT / "site/answer.js").read_text(encoding="utf-8"), re.S)[1])
        for path, _ in glance.LATER:
            a, b = path.split("/")
            self.assertIn(b, tabs[a])

    def test_first_screen(self):
        """처음 열면 맨 앞 갈래의 「한눈에」가 뜬다(우준 1/2)"""
        page, settings, js = ((ROOT / f).read_text(encoding="utf-8") for f in ("index.html", "site/settings.js", "site/answer.js"))
        self.assertIn('const START = ["예상", "한눈에"]', page)
        self.assertIn("go(...(here() || first() || START))", page)
        self.assertIn('<option value="">예상, 한눈에</option>', settings)
        self.assertEqual(re.search(r'const ASKS = \{\n  "([^"]+)": \{\n    "([^"]+)"', js).groups(), ("예상", "한눈에"))

    def test_first_screen_stays_bare(self):
        """열자마자 보이는 것은 내일의 네 칸뿐이고(우준 1/2 「한눈에 첫 페이지 너무 난잡해」), 이름은 제 그림 바로 위에 있다(우준 1/2 「초미세먼지의 그래프가 2,3번째 그래프가 다 그걸 가리키는 듯한」)"""
        js, css = ((ROOT / f).read_text(encoding="utf-8") for f in ("site/glance.js", "site/home.css"))
        first = json.loads(re.search(r"const FIRST = (\[.*?\]);", js)[1])
        self.assertLessEqual(len(first), 4)
        source = (ROOT / "analyst/glance.py").read_text(encoding="utf-8")
        for name in first:
            self.assertIn(name.removesuffix("값"), source)
        cell = re.search(r"return `<li>(.*?)</li>`", js)[1]
        self.assertEqual(re.findall(r'<(?:span class="([\w-]+)"|(b)>|(i)>)', cell), [("nm", "", ""), ("", "b", ""), ("", "", "i"), ("was-at", "", ""), ("to", "", "")])
        self.assertIn('grid-template: "n" auto "i" auto "v" auto', css)
        part = css[css.index("/* 「한눈에」(glance.js)"):css.index("/* 그림 아래의 세 줄")]
        self.assertNotIn("border", part[part.index(".gl h2"):])  # 칸은 선이 아니라 간격으로 나눈다(우준 1/2 「통일감 있게 빼」)
        self.assertGreaterEqual(min(int(x) for x in re.findall(r"--far: (\d+)px", part)), 40)
        self.assertEqual(float(re.search(r"const NOW_AT = ([\d.]+);", js)[1]) * 100, float(re.search(r"\.was-at \{[^}]*margin-left: (\d+)%", part)[1]))  # 오늘 값은 오늘의 점 바로 아래다


if __name__ == "__main__":
    unittest.main()
