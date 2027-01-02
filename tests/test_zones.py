"""부동산 규제(어디가 언제부터, 그 뒤의 집값과 거래, 대출 한도) 답과 그 셈을 본다."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analyst.ask import zones  # noqa: E402
from part5_money import rules  # noqa: E402

NONE = SimpleNamespace(town=None)
say = lambda q: zones.reply(q, NONE)  # noqa: E731


class Rules(unittest.TestCase):
    """rules.csv가 정부가 밝힌 곳의 수와 맞는지."""

    def test_counts(self):
        rows = rules.read()
        on = lambda d, kind=rules.ZONE: {r["코드"] for r in rows if rules.level(rows, r["코드"], d, kind)}  # noqa: E731
        self.assertEqual(len(on("2023-01-05")), 4)
        for kind in (rules.ZONE, rules.HOT, rules.LAND):
            self.assertEqual(len(on("2026-12-31", kind)), 40)
            self.assertEqual(sum(c // 1000 == 11 for c in on("2026-12-31", kind)), 25)
        self.assertEqual(rules.level(rows, 28237, "2021-01-01"), 1)
        self.assertEqual(rules.level(rows, 28237, "2022-11-14"), 0)
        self.assertTrue(rules.turned(rows, 28237, "2022-11-01", "2022-11-30"))

    def test_rows(self):
        for r in rules.read():
            self.assertTrue(r["근거"] and r["시작"] and (not r["끝"] or r["끝"] > r["시작"]), r)

    def test_effect_matches_answer(self):
        """답에 적은 말(모두 줄었다, 비싼 집이 덜 올랐다)이 잰 값과 맞는지."""
        d = json.loads((ROOT / "part5_money/rules_effect.json").read_text(encoding="utf-8"))
        self.assertTrue(all(r["3달"]["거래 차(%)"] < 0 for r in d["지정"]))
        self.assertTrue(all(r["3달"]["앞 12달(%)"][0] > r["3달"]["앞 12달(%)"][1] for r in d["지정"]))
        self.assertLess(abs(d["지정 평균 3달"]["값"][0]), d["지정 평균 3달"]["값"][1])
        for r in (r for r in d["대출"] if r["시행"] != "2022-12"):
            self.assertLess(r["12달"]["같은 구 안의 차"] + r["12달"]["±"], 0)
        self.assertGreater(min(np.mean(v["12달"]) for v in d["대출 헛시험"].values()), 0)
        free = [r["3달"]["흐름 뺀 차"] for r in d["해제"] if "3달" in r]
        self.assertTrue(min(free) < 0 < max(free))

    def test_ols(self):
        rng = np.random.default_rng(0)
        x = pd.DataFrame({"t": np.repeat([0, 1], 200), "a": rng.normal(size=400)})
        y = 3 * x.t + 2 * x.a + rng.normal(size=400)
        b, se = rules.ols(y, x)
        self.assertLess(abs(b - 3), 3 * se)
        self.assertLess(abs(se - .1), .02)

    def test_hints_know_only_what_was_in_force(self):
        ix = pd.MultiIndex.from_product([[11680], pd.period_range("2025-08", "2025-10", freq="M")])
        self.assertEqual(list(rules.hints(ix, rules.read())["조정"]), [1, 1, 1])
        ix = pd.MultiIndex.from_product([[11440], pd.period_range("2025-08", "2025-10", freq="M")])
        got = rules.hints(ix, rules.read())
        self.assertEqual(list(got["조정"]), [0, 0, 1])
        self.assertEqual(list(got["조정 막 걸림"]), [0, 0, 1])


    def test_news_uses_only_the_past(self):
        """기사 단서가 그달까지의 기사만 쓰고, 동네와 전국이 모두 채워지는지."""
        day = pd.date_range("2021-01-15", periods=24, freq="MS") + pd.Timedelta(days=5)
        towns = pd.DataFrame({"날": day, "시군구": "11680", "흐름": "대출 규제", "부호": 1., "번": 0, "사실": True, "겹침": 0})
        whole = pd.DataFrame({"날": day, "흐름": "대출 규제", "일수": 5, "일강": 4, "일약": 1})
        ix = pd.MultiIndex.from_product([[11680, 11440], pd.period_range("2021-08", "2022-10", freq="M")])
        with tempfile.TemporaryDirectory() as f:
            def make(t, w):
                t.to_parquet(f"{f}/towns_ko_1.parquet")
                w.to_parquet(f"{f}/days_ko_1.parquet")
                return rules.news(f, ix)
            a = make(towns, whole)
            b = make(towns.assign(부호=np.where(day > "2022-03-31", -1., 1.)), whole.assign(일강=np.where(day > "2022-03-31", 0, 4)))
        self.assertTrue(a.notna().all().all())
        self.assertGreater(a.loc[(11680, pd.Period("2022-01")), "동네 대출 규제 기운"], .4)
        self.assertEqual(a.loc[(11440, pd.Period("2022-01")), "동네 대출 규제 기운"], 0)
        old = ix.get_level_values(1) <= pd.Period("2022-03")
        pd.testing.assert_frame_equal(a[old], b[old])
        self.assertFalse(a[~old].equals(b[~old]))


class Answers(unittest.TestCase):
    def test_answers(self):
        for q, want in {
            "강남구 규제지역이야?": "강남구는 규제지역입니다. 2016년 11월 3일부터",
            "동탄구 토지거래허가구역이야?": "토지거래허가구역이자 규제지역입니다. 2026년 7월 1일부터",
            "부평구 규제지역이야?": "지금 규제지역도, 아파트를 살 때",
            "규제지역 어디야?": "서울 25개 구 전부와 경기 15곳입니다",
            "규제지역 언제 풀려?": "언제 풀릴지는 정해지지 않았습니다",
            "토허제가 뭐야?": "허가를 먼저 받아야 하는 곳입니다",
            "부동산 규제 뭐 있어?": "큰 규제는 세 가지입니다",
            "규제하면 집값 떨어져?": "규제지역으로 묶어도 집값이 내리지는 않았습니다",
            "대출 규제 때문에 집값이 내렸어?": "대출을 더 많이 막은 비싼 집은 덜 올랐지만",
            "규제 풀리면 집값 올라?": "늘 오르지는 않았고",
            "토지거래허가구역 지정되면 거래 줄어?": "함께 묶인 두 번",
            "주담대 한도 얼마야?": "집값 15억 원까지 6억 원, 25억 원까지 4억 원",
            "20억 아파트 대출 얼마까지 돼?": "20억 원짜리 집을 살 때 주택담보대출은 4억 원을",
            "15억 넘는 아파트 대출 돼?": "15억 원이 넘는 집을 살 때 주택담보대출은 4억 원을",
            "15억 아파트 대출 얼마까지 돼?": "6억 원을 넘을 수 없습니다",
            "LTV 얼마야?": "집값에 견준 대출 한도(LTV)는",
        }.items():
            r = say(q)
            self.assertTrue(r and r["됨"], q)
            self.assertIn(want, r["답"], q)

    def test_no_forecast_and_no_advice(self):
        for q in ("대출 규제 앞으로 어떻게 될까?", "규제지역 추가될까?"):
            self.assertFalse(say(q)["됨"])
        for q in zones.ASKS:
            self.assertNotRegex(say(q)["답"], r"사세요|사는 것이 좋|추천")

    def test_selection_is_told(self):
        """걸린 곳이 더 올랐다는 값을 말할 때는 규제의 효과가 아니라는 말이 꼭 붙는다."""
        for q in ("규제하면 집값 떨어져?", "규제지역 집값 얼마나 올랐어?", "규제지역 지정되면 거래 줄어?"):
            self.assertIn("규제 때문이라고 읽으면 안 됩니다", say(q)["답"])

    def test_sources_page(self):
        self.assertIn(f'"규제지역과 토지거래허가구역": () => "{zones.SEEN}"', (ROOT / "site/sources.js").read_text(encoding="utf-8"))

    def test_not_ours(self):
        for q in ("규제지역 전세 얼마야?", "월 150만 원씩 갚으면 얼마까지 빌려?", "5억 집 사면 한 달에 얼마 갚아?", "전세 대출 한도 얼마야?", "그린벨트 규제 풀려?", "서울 집값 떨어졌어?", "대출 금리 얼마야?", "가계대출 얼마나 늘었어?"):
            self.assertIsNone(say(q), q)


if __name__ == "__main__":
    unittest.main()
