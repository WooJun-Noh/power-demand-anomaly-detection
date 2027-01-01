"""여러 지표의 앞날: 앞날을 미리 보지 않는지, 낸 예측을 고치지 않는지, 모델이 아닌 것을 모델이라 하지 않는지, 문장이 맞는지."""

import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1]))
from analyst import ahead  # noqa: E402
from analyst.ask import lines_ahead  # noqa: E402
from part6_ahead import lines as L  # noqa: E402

NOW = datetime(2027, 1, 20, 9)


def walk(n=260, seed=0, season=0.):
    r = np.random.default_rng(seed)
    t = pd.period_range("2005-05", periods=n, freq="M")
    return pd.Series(100 * np.exp(np.cumsum(r.normal(0, .02, n)) + season * np.sin(2 * np.pi * t.month / 12)), index=t)


def row(**kw):
    return {"이름": "1달러", "길": "경제/환율", "갈래": "범위", "단위": "원", "때": "2026-12", "값": 1335., "앞": [["2027-01", None, 1297., 1373.], ["2027-02", None, 1276., 1396.], ["2027-03", None, 1269., 1404.]],
            "지난": ["2026-11", [1341., 1335.]], "잰": {"달": 3, "빗나감": 3.3, "그대로": 3.3, "번": 120, "단위": "%", "든 비율": 77}} | kw


class Lines(unittest.TestCase):
    def test_no_peeking(self):
        """뒤의 값을 바꿔도 그 전에 낸 예측은 그대로다."""
        s, it = walk(season=.1), L.WORK | {"꼴": "비", "이름": "x"}
        a = L.walk(s, it)
        t = s.index[-30]
        s2 = s.copy()
        s2[s2.index > t] *= 3
        b = L.walk(s2, it)
        same = lambda d: d[d.t <= t].set_index(["t", "h"])[["낸 값", *L.RULES]]  # noqa: E731
        pd.testing.assert_frame_equal(same(a), same(b))
        self.assertFalse(np.allclose(a["낸 값"].tail(3), b["낸 값"].tail(3)))

    def test_together_no_peeking(self):
        """묶어 배운 것도 뒤의 값을 바꾼다고 앞의 예측이 달라지지 않는다. 시장의 힌트도 같다."""
        items = [(L.WIDE | {"꼴": "비", "이름": n}, walk(seed=i)) for i, n in enumerate("가나")]
        market = L.drivers(walk(seed=5), walk(seed=6), walk(seed=7), walk(seed=8) / 50, walk(seed=9))
        t = items[0][1].index[-30]
        later = lambda s: s.where(s.index <= t, s * 3)  # noqa: E731
        a = L.together(items, "환율", market)
        b = L.together([(it, later(s)) for it, s in items], "환율", market.apply(later))
        for n in "가나":
            pd.testing.assert_frame_equal(*(d[n][d[n].t <= t].drop(columns="답").reset_index(drop=True) for d in (a, b)))
            self.assertFalse(np.allclose(a[n]["낸 값"].tail(3), b[n]["낸 값"].tail(3)))

    def test_heard_no_peeking(self):
        """사람들이 내다보는 금리를 더해 배울 때도 뒤의 값은 보지 않고, 그 값이 앞날을 미리 알려 주면 덜 빗나간다."""
        r = np.random.default_rng(3)
        t = pd.period_range("2008-07", periods=200, freq="M")
        step = pd.Series(r.normal(0, .1, 200), t)
        s, view = 4 + step.cumsum(), 100 + 100 * step.shift(-2)  # 조사가 두 달 뒤의 움직임을 안다. 모델은 한 달 늦은 금리와 함께 봐 한 달 뒤의 것을 안다
        it = L.WIDE | {"꼴": "차", "이름": "x"}
        d = L.walk(s, it, since=t[0])
        a = L.heard(d, view.dropna())
        miss = lambda z: (z["답"] - z["낸 값"]).abs()[z.t >= t[100]].mean()  # noqa: E731
        self.assertLess(miss(a), miss(d))
        cut = t[150]
        late = lambda x, n=0: x.where(x.index <= cut + n, x + 1)  # noqa: E731
        b = L.heard(L.walk(late(s), it, since=t[0]), late(view.dropna(), 1))
        key = lambda z: z[z.t <= cut].set_index(["t", "h"])["낸 값"]  # noqa: E731
        pd.testing.assert_series_equal(key(a), key(b))

    def test_looking_back(self):
        """되짚은 예상은 그때 냈을 값이 석 달 뒤 자리에 놓인다."""
        s, it = walk(), L.WORK | {"꼴": "비", "이름": "x"}
        d, a = L.walk(s, it), L.ahead(s, it)
        r = d[(d.h == 3)].iloc[-10]
        self.assertAlmostEqual(a["되짚음"][r.t + 3], s[r.t] * np.exp(r["낸 값"]))

    def test_season(self):
        """철이 뚜렷하면 이맘때의 움직임이 「그대로」보다 덜 빗나간다."""
        z = L.ahead(walk(season=.3), L.FLOW | {"이름": "x"})["잰"]
        self.assertLess(z["빗나감"], z["그대로"] * .6)

    def test_wide_says_no_way(self):
        """범위만 보는 것은 가운데가 지금 값이고 위아래가 같은 비율이다."""
        a = L.ahead(walk(), L.WIDE | {"이름": "x"})
        for _, m, lo, hi in a["앞"]:
            self.assertAlmostEqual(m, a["값"])
            self.assertAlmostEqual(np.log(hi / m), np.log(m / lo))
        self.assertTrue(60 <= a["잰"]["든 비율"] <= 95)

    def test_month_not_over(self):
        s = walk(261)
        self.assertEqual(str(s.index[-1]), "2027-01")
        early, late = L.nearest(s, datetime(2027, 1, 4)), L.nearest(s, NOW)
        self.assertEqual((str(early.index[-1]), early.iloc[-1]), ("2026-12", s.iloc[-1]))
        self.assertEqual(str(late.index[-1]), "2027-01")

    def test_made_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            s = {"만든 때": "2027-01-20T09:00", "지표": [row()]}
            L.note(Path(d), s)
            s2 = {"만든 때": "2027-02-02T09:00", "지표": [row(앞=[["2027-01", None, 0., 1.]]), row(때="2027-01", 앞=[["2027-02", None, 1300., 1400.]], 지난=["2026-12", [1335., 1380.]])]}
            made = L.note(Path(d), s2)
            self.assertEqual(made[(made["때"] == "2026-12") & (made["달"] == "2027-01")]["아래"].tolist(), [1297.])
            L.score(made, s2)
            self.assertEqual(s2["지표"][1]["채점"], {"번": 1, "든": 0})
            s2["만든 때"] = "2027-01-31T09:00"  # 아직 끝나지 않은 달은 세지 않는다
            del s2["지표"][1]["채점"]
            L.score(made, s2)
            self.assertNotIn("채점", s2["지표"][1])

    def test_value_after_width(self):
        """범위만 냈던 때에 값을 새로 내면 덧붙여 남기고, 먼저 낸 줄은 그대로 둔다."""
        with tempfile.TemporaryDirectory() as d:
            L.note(Path(d), {"만든 때": "2027-01-20T09:00", "지표": [row()]})
            new = [row(갈래="모델", 앞=[["2027-01", 1340., 1300., 1380.]])]
            made = L.note(Path(d), {"만든 때": "2027-01-21T09:00", "지표": new})
            self.assertEqual(made[made["달"] == "2027-01"]["아래"].tolist(), [1297., 1300.])
            again = L.note(Path(d), {"만든 때": "2027-01-22T09:00", "지표": [row(갈래="모델", 앞=[["2027-01", 1999., 1., 2.]])]})
            self.assertEqual(len(again), len(made))

    def test_pupils(self):
        """해마다 똑같이 태어나면 학생 수도 그대로다."""
        born = {f"{y}{m:02d}": 1000 for y in range(1995, 2026) for m in range(1, 13)}
        a = L.pupils({str(y): 72000 for y in range(2011, 2027)}, born, 7, 12)
        self.assertEqual([r[1] for r in a["앞"]], [72000.] * 5)

    def test_words(self):
        x = ahead.line(row(), NOW)
        self.assertEqual(x["글"], "3월에는 1,269~1,404원 사이일 것으로 봅니다. 오를지 내릴지는 예상하지 않습니다.")
        self.assertIn("모델의 예측이 아니라", x["곁"])
        self.assertNotIn("채점", x["곁"])
        self.assertIn("5번 채점해 4번이 범위 안에", ahead.line(row(채점={"번": 5, "든": 4}), NOW)["곁"])
        y = ahead.line(row(이름="실업률", 갈래="모델", 단위="%", 때="2026-11", 값=2., 앞=[["2026-12", 3., 2.5, 3.5], ["2027-01", 3.2, 2.7, 3.8]]), NOW)
        self.assertEqual(y["글"], "1월에는 3.2%쯤으로 봅니다. 열에 여덟은 2.7~3.8% 사이입니다.")
        self.assertEqual(ahead.said(29139000, "명", 0), "2,914만 명")

    def test_honest(self):
        """그대로라고 보는 것보다 못한 것, 늘 오른다고만 한 것, 범위가 좁았던 것을 숨기지 않는다."""
        x = row(갈래="모델", 앞=[["2027-03", 1350., 1269., 1404.]], 되짚음=[None, 1320.])
        x["잰"] |= {"빗나감": 3.4, "방향": [67, 75], "든 비율": 40}
        y = ahead.line(x, NOW)
        for say in ("예상치일 뿐입니다", "아직 잘 맞지 않으니", "67% 맞혔습니다. 늘 오른다고 했다면 75%", "실제로 든 것은 40%"):
            self.assertIn(say, y["곁"])
        self.assertTrue(y["못함"])
        g = y["그림"]
        self.assertEqual((len(g["되짚음"]), len(g["앞"]), g["짚음"]), (len(g["지난"]), 1, 0))

    def test_homes_line(self):
        """석 달마다의 변화를 거꾸로 이어 지금이 100이 된다."""
        g = ahead.homes({"기준": "2026-11", "시도": {"서울": [2., 1.]}, "폭": {"시도": 5.}, "석 달마다": {"서울": [25., 100.]}}, "서울")
        self.assertEqual((g["첫"], g["지난"], g["앞"]), ("2026-05", [40., 50., 100.], [[102., 97., 107.]]))

    def test_shares(self):
        """발전원의 GW를 몫으로 옮긴다."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "ask").mkdir()
            day = {"석탄": [20] * 24, "가스": [10] * 24, "원자력": [20] * 24, "비중": [50] * 24}
            (Path(d) / "ask/gen_mix.json").write_text(json.dumps({"날": {"2027-01-20": day, "2027-01-21": day}}), encoding="utf-8")
            got = ahead.build(d, NOW, {"발전원": {"비중": [["석탄", 40.]]}})["전기/발전원"]["줄"][0]
        self.assertIn("석탄 33%, 원자력 33%, 가스 17%", got["글"])

    def test_every_place_has_word(self):
        """예상하지 않는 갈래에는 까닭이 있다."""
        out = ahead.build("/없는 곳", NOW, {})
        self.assertEqual(set(out), set(ahead.NONE))
        self.assertTrue(all(v["까닭"].endswith(("다.",)) for v in out.values()))

    def test_ask(self):
        sheet = {"지표": [row(날마다=True)]}
        data = SimpleNamespace(live=SimpleNamespace(get=lambda p: sheet))
        r = lines_ahead.reply("환율 앞으로 어떻게 될까?", data, NOW.date())
        self.assertIn("1달러 환율은 지금 1,335원입니다. 3월에는", r["답"])
        sheet["지표"] = [row(이름=n, 갈래=k, 길="경제/금리", 단위="%") for n, k in (("신용대출 금리", "모델"), ("은행 대출 금리", "범위"), ("주택담보대출 금리", "범위"))]
        self.assertIn("신용대출 금리는 직접 만든 모델의 예상입니다.", lines_ahead.reply("대출 이자 앞으로 오를까?", data, NOW.date())["답"])
        for q in ("담배값 오를까?", "미국 금리 내릴까?", "대출 규제 앞으로 어떻게 될까?"):
            self.assertIsNone(lines_ahead.reply(q, data, NOW.date()), q)
        for q in ("환율 얼마야?", "금리 내리면 집값 오를까?", "부산 인구 앞으로 줄까?", "작년 환율 전망", "내일 환율 오를까?", "다음 주 기름값 오를까?"):
            self.assertIsNone(lines_ahead.reply(q, data, NOW.date()), q)


if __name__ == "__main__":
    unittest.main()
