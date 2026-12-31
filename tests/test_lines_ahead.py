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
