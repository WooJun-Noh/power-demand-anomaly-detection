"""회사 주가의 폭과 다음 실적 예측(part6_ahead/firms.py)과 그 답(analyst/ask/firm_ahead.py)."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import pandas as pd

from analyst import cards
from analyst.ask import firm_ahead, live
from part6_ahead import firms, stocks_raw

STOCKS = {"날": "2026-12-29", "출처": "금융위원회", "종목": {n: ["코스피", 1000, 5000, 1.0, 2.0, 3.0, 4.0] for n in ("삼성전자", "삼성전자우", "현대차")}}
SHEET = {"만든 때": "2026-12-31 15:00", "날": "2026-12-29", "분기": [2026, 4], "점수": {}, "회사": {"삼성전자": [-10.2, 11.7, 63], "현대차": [-8.0, 8.4, None]}}


def prices(folder, n=30, seed=0):
    g, days = np.random.default_rng(seed), pd.bdate_range("2024-01-02", periods=420)
    rows = []
    for j in range(n):
        s = .005 + .03 * j / n
        c = np.maximum(500, 10000 * np.exp(np.cumsum(g.normal(0, s, len(days))))).round()
        rows.append(pd.DataFrame({"날": days, "코드": f"{j + 1:05d}0", "이름": f"회사{j}", "시장": np.int8(j % 2), "종가": c, "대비": np.diff(c, prepend=c[0]), "시가": c, "고가": c * (1 + s), "저가": c * (1 - s), "거래량": 1000, "거래대금": c * 1000, "주식수": 10**6, "시가총액": c * 1e6}))
    p = pd.concat(rows)
    for y, d in p.groupby(p["날"].dt.year):
        d.to_parquet(Path(folder) / f"price_{y}.parquet", index=False)
    return p


class Width(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.p = prices(cls.dir.name)
        cls.days, cls.w, cls.names = firms.load(cls.dir.name)
        cls.codes = firms.wanted(cls.names)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_only_past(self):
        """앞날의 값을 바꿔도 힌트와 배우는 표본은 그대로다."""
        i = 380
        a, ta = firms.look(self.w, i, self.codes), firms.table(self.w, self.codes, i)
        w = {k: v.copy() for k, v in self.w.items()}
        for v in w.values():
            v.iloc[i + 1:] = 99.0
        pd.testing.assert_frame_equal(a, firms.look(w, i, self.codes))
        pd.testing.assert_frame_equal(ta, firms.table(w, self.codes, i))

    def test_wilder_is_wider(self):
        i = len(self.days) - 1
        r = firms.Width(firms.table(self.w, self.codes, i))(firms.look(self.w, i, self.codes))
        self.assertTrue((r["아래"] < 0).all() and (r["위"] > 0).all())
        self.assertGreater((r["위"] - r["아래"]).iloc[-5:].min(), (r["위"] - r["아래"]).iloc[:5].max())

    def test_split_is_not_a_fall(self):
        """액면분할로 값이 반이 된 날의 등락은 거래소가 준 대비로 센다."""
        with tempfile.TemporaryDirectory() as d:
            p = prices(d, 2)
            day = p["날"].iloc[300]
            for f in Path(d).glob("*.parquet"):
                q = pd.read_parquet(f)
                hit = (q["코드"] == "000010") & (q["날"] >= day)
                q.loc[hit, ["종가", "대비", "고가", "저가"]] /= 2
                q.to_parquet(f)
            self.assertLess(firms.load(d)[1]["등락"]["000010"].abs().max(), .2)

    def test_new_and_preferred_are_left_out(self):
        self.assertEqual(list(firms.wanted(pd.DataFrame({"이름": ["가", "가우", "가스팩1호", "가리츠"]}, index=["000010", "000015", "000020", "000030"]))), ["000010"])


def accounts(folder, late=()):
    rows = []
    for j in range(40):
        for y in range(2019, 2027):
            for q, day in ((1, "0515"), (2, "0814"), (3, "1114"), (4, "0320")):
                if (y, q) > (2026, 3):
                    continue
                filed = f"{y + (q == 4)}{day}" if (j, y, q) not in late else late[j, y, q]
                for name, sj, v in (("매출액", "IS", 100 + y - 2019), ("영업이익", "IS", 10 + (y - 2019) * (1 if j % 2 else -1)), ("자산총계", "BS", 1000), ("자본총계", "BS", 500), ("부채총계", "BS", 500)):
                    flow = sj == "IS"
                    rows.append((f"{filed}{j:06d}", f"{j:08d}", f"{j + 1:05d}0", str(y), q, "CFS", sj, name, v * 4 if flow and q == 4 else v, v * q if flow and q in (2, 3) else np.nan, "KRW"))
    d = pd.DataFrame(rows, columns=["rcept_no", "corp_code", "stock_code", "bsns_year", "분기", "fs_div", "sj_div", "account_nm", "thstrm_amount", "thstrm_add_amount", "currency"])
    for y, g in d.groupby("bsns_year"):
        g.to_parquet(Path(folder) / f"accounts_{y}.parquet", index=False)


class Profit(unittest.TestCase):
    def test_quarters_and_clues(self):
        with tempfile.TemporaryDirectory() as d:
            accounts(d, {(3, 2025, 4): "20260710"})  # 3번 회사는 2025년 사업보고서를 이듬해 7월에 고쳐 냈다
            k = firms.quarters(d)
            self.assertEqual(k.loc[("00000001", 2026 * 4 + 1), "op"], 17)  # 누적에서 앞 분기를 뺀 값
            self.assertEqual(k.loc[("00000001", 2025 * 4 + 3), "op"], 16)
            x = firms.clues(k)
            first = x.xs(2026 * 4, level=1)       # 1분기 보고서까지 보고 5월 20일에 판단
            self.assertFalse(first.loc["00000003", "known"])  # 그때는 고친 값을 알 수 없었다
            self.assertTrue(first.loc["00000001", "known"])
            self.assertEqual(first.loc["00000001", "up"], 1)
            self.assertEqual(first.loc["00000002", "up"], 0)
            self.assertTrue(x.xs(2026 * 4 + 2, level=1)["up"].isna().all())  # 아직 오지 않은 분기
            r = firms.Profit(x, 2026 * 4 + 2)(x.xs(2026 * 4 + 2, level=1))
            self.assertGreater(r.loc["00000001", "p"], .5)
            self.assertLess(r.loc["00000002", "p"], .5)


class Raw(unittest.TestCase):
    def test_due(self):
        names = pd.DataFrame({"report_nm": ["[기재정정]분기보고서 (2026.09)", "사업보고서 (2025.12)", "분기보고서 (2026.03)", "반기보고서 (2026.06)"]})
        self.assertEqual(stocks_raw.due(names), [(2025, "11011"), (2026, "11012"), (2026, "11013"), (2026, "11014")])

    def test_filings_end(self):
        """마지막 쪽이 꼭 100건이고 그다음 쪽에도 같은 것이 오면 거기서 끝낸다. 전에는 끝없이 받았다."""
        page = [{"rcept_no": str(i), "rcept_dt": "20260105", "corp_code": "1", "corp_name": "가", "stock_code": "", "corp_cls": "Y", "report_nm": "분기보고서 (2025.09)"} for i in range(100)]
        with mock.patch.object(stocks_raw, "rows", lambda *a, **k: page):
            self.assertEqual(len(stocks_raw.filings("k", pd.Timestamp("2026-01-01"), pd.Timestamp("2026-02-01"))), 100)

    def test_merge_takes_the_new(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "a.parquet"
            stocks_raw.merge(f, pd.DataFrame({"k": [1, 2], "v": [1, 2]}), ["k"])
            stocks_raw.merge(f, pd.DataFrame({"k": [2, 3], "v": [9, 3]}), ["k"])
            self.assertEqual(pd.read_parquet(f)["v"].tolist(), [1, 9, 3])


class Answer(unittest.TestCase):
    def setUp(self):
        self.data = SimpleNamespace(live=live.Files())
        self.data.live.put(firm_ahead.SHEET, json.dumps(SHEET))
        self.data.live.put("dashboard/stocks.json", json.dumps(STOCKS))

    def ask(self, q):
        return firm_ahead.reply(q, self.data)

    def test_width_and_profit(self):
        r = self.ask("삼성전자 앞으로 오를까?")
        self.assertIn("오를지 내릴지는 맞히지 못해", r["답"])
        self.assertIn("10% 내린 값과 12% 오른 값 사이", r["답"])
        self.assertIn("2026년 10~12월 영업이익은 한 해 전보다 늘 가능성을 63%로 봅니다", r["답"])
        self.assertTrue(self.ask("삼성전자 다음 분기 실적 좋아질까?")["답"].startswith("삼성전자의 2026년 10~12월 영업이익은"))

    def test_leaves_others_alone(self):
        for q in ("삼성전자 주가 얼마야?", "삼성전자 작년 실적은?", "앞으로 집값 오를까?", "삼성전자 전기요금 오를까?", "삼성전자랑 현대차 중에 뭐가 오를까?"):
            self.assertIsNone(self.ask(q), q)

    def test_does_not_fetch_for_other_topics(self):
        """날씨나 집값의 「내일」 「앞으로」에 회사 목록을 받지 않는다. 휴대폰이 받을 것이 늘어 느려진다."""
        empty = SimpleNamespace(live=live.Files())
        for q in ("내일 비 와?", "앞으로 집값 오를까?", "환율 오를까?", "다음 주 날씨 예보"):
            self.assertIsNone(firm_ahead.reply(q, empty), q)
            self.assertIsNone(firm_ahead.reply(q, empty, last=True), q)
        with self.assertRaises(live.Missing):
            firm_ahead.reply("에코프로 앞으로 어떨까?", empty, last=True)

    def test_which_moves_less(self):
        """「뭐가 더 안정적이야」는 한 달 사이 움직일 폭이 좁은 쪽을 말한다."""
        s = {"날": "2026-12-30", "회사": {}}
        with mock.patch.object(firm_ahead, "of", side_effect=lambda n, s: {"가전자": [-10, 12], "나화학": [-20, 25]}[n]):
            got = firm_ahead.calm(["나화학", "가전자"], s, "나화학이랑 가전자 중 뭐가 더 안정적이야")["답"]
            self.assertTrue(got.startswith("주가가 더 적게 움직일 것으로 보는 회사는 가전자입니다."), got)
            self.assertIn("더 크게 움직일 것으로 보는 회사는 나화학입니다.", firm_ahead.calm(["나화학", "가전자"], s, "나화학이랑 가전자 중 뭐가 더 위험해")["답"])
        self.assertNotRegex(got, r"사세요|파세요|추천|유망|매수|매도")

    def test_no_sheet(self):
        self.data.live.put(firm_ahead.SHEET, "")
        self.assertIsNone(self.ask("삼성전자 오를까?"))

    def test_headlines_on_the_front(self):
        """첫 화면의 기사: 큰 회사 차례, 회사마다 하나, 주가를 두고 하는 말과 이름만 나온 기사와 오래된 기사는 뺀다."""
        s = {"만든 때": "2026-12-31T19:17+09:00", "기사": {"가전자": [["2026-12-31", "ㄱ일보", "가전자 목표가 올린 증권사", "https://a/1"], ["2026-12-31", "ㄱ일보", "나화학, 가전자에 납품", "https://a/2"], ["2026-12-30", "ㄱ일보", "가전자, 새 공장 연다", "https://a/3"]],
                                                          "나화학": [["2026-12-30", "ㄴ경제", "나화학, 가전자에 납품", "https://a/2"]], "다건설": [["2026-12-01", "ㄴ경제", "다건설, 새 다리 놓는다", "https://a/4"]]}}
        got = cards.headlines(s, {"종목": {"나화학": [1, 0, 5], "가전자": [1, 0, 9], "다건설": [1, 0, 7], "라상사": [1, 0, 3]}})
        self.assertEqual([(r[0], r[4]) for r in got["곳"]], [("가전자", "https://a/3"), ("나화학", "https://a/2")])
        self.assertIsNone(cards.headlines(s | {"기사": {}}, {"종목": {"가전자": [1, 0, 9]}}))

    def test_never_recommends(self):
        for q in ("삼성전자 사도 될까?", "현대차 전망 어때?"):
            self.assertNotRegex(self.ask(q)["답"], r"사세요|파세요|추천|유망|매수|매도")


if __name__ == "__main__":
    unittest.main()
