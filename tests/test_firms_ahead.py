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
                for name, sj, v in (("매출액", "IS", 100 + y - 2019), ("영업이익", "IS", 10 + (y - 2019) * (1 if j % 2 else -1)), ("당기순이익(손실)", "IS", 8), ("자산총계", "BS", 1000), ("자본총계", "BS", 500), ("부채총계", "BS", 500)):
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


PRICE = {"만든 때": "2027-01-01 15:00", "날": "2026-12-29", "끝": ["2027-01-07", "2027-01-29", "2027-04-02"], "재료": ["주가 흐름", "재무제표", "기사", "시장과 환율", "평소"], "점수": [], "되짚음": None,
         "회사": {"삼성전자": {"지금": 181100, "앞": [[180500, 166300, 199300], [184000, 149300, 221500], [174600, 130600, 257000]], "까닭": [0.8, 0.4, 0.9, -0.1, -0.4], "되짚음": [23, 12, 9.8, 9.5],
                          "결과": {"한 주": ["2026-12-21", "2026-12-29", 180000, 181100]}, "맞힘": {"한 주": [4, 3, 2.1, 2.4]}}}}


class Price(unittest.TestCase):
    """주가를 값 하나로 예측하고 채점하는 것(part6_ahead/price.py)."""

    @classmethod
    def setUpClass(cls):
        from part6_ahead import price
        cls.dir, cls.m = tempfile.TemporaryDirectory(), price
        d = Path(cls.dir.name)
        prices(d, 40)
        accounts(d)
        days = pd.bdate_range("2023-12-01", "2025-09-30")
        g = np.random.default_rng(3)
        walk = lambda a, s: a * np.exp(np.cumsum(g.normal(0, s, len(days))))  # noqa: E731
        pd.DataFrame({"코스피": walk(2500, .01), "코스닥": walk(800, .01), "달러": walk(1300, .004), "엔": walk(900, .004), "국고채": 3 + np.cumsum(g.normal(0, .02, len(days))), "나스닥 100": walk(18000, .01)}, index=days).rename_axis("날").to_parquet(d / "outside.parquet")
        for m in pd.period_range("2024-01", "2025-08", freq="M"):
            at = [t for t in days if m.start_time <= t <= m.end_time]
            pd.DataFrame([(f"{t:%Y-%m-%d} 1{j % 8}:00", "ㄱ", f"회사{j} 새 공장 {t:%m%d}", f"회사{j}", float(j % 3 - 1), 300, 1., 2., 0.) for t in at for j in range(0, 40, 3)], columns=["때", "언론사", "제목", "회사", "말투", "낱말", "나쁨", "좋음", "불확실"]).to_parquet(d / f"news_{m.strftime('%Y%m')}.parquet")
            pd.DataFrame([(f"{t:%Y-%m-%d}", 100, 0., 10, 0., 1., 1.) for t in at], columns=["날", "기사", "말투", "증시기사", "증시말투", "나쁨", "좋음"]).to_parquet(d / f"all_{m.strftime('%Y%m')}.parquet")
        cls.p = price.Panel(d)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_only_past(self):
        """판단하는 날 뒤의 주가와 기사를 지워도 그날의 힌트는 그대로다."""
        import copy
        i, q = 340, copy.copy(self.p)
        a = self.p.look(i)
        q.w = {k: v.copy() for k, v in self.p.w.items()}
        for v in q.w.values():
            v.iloc[i + 1:] = 99.
        q.price, q.market, q.out = q.w["종가"], q.market.where(np.arange(len(q.market)) <= i, 9.), q.out.copy()
        q.out.iloc[i + 1:] = 9.
        pd.testing.assert_frame_equal(a, q.look(i))

    def test_late_news_belongs_to_the_next_day(self):
        """오후 3시 30분이 지나 잡힌 기사는 다음 거래일의 것이다."""
        r = self.p.news.rows
        r = r[r["때"] >= f"{self.p.days[0]:%Y-%m-%d}"]
        late = r["때"].str[11:] > "15:30"
        same = self.p.days[r["자리"]].strftime("%Y-%m-%d") == r["때"].str[:10]
        self.assertTrue(late.any() and not same[late].any() and same[~late].all())

    def test_new_year_before_the_market_opens(self):
        """새해 첫 거래일 전에는 그해의 기사만 있고 주가가 없다. 지난해의 회사 이름으로 읽는다."""
        d = Path(self.dir.name)
        new = [d / f"{k}_202601.parquet" for k in ("news", "all")]
        try:
            for f in new:
                pd.read_parquet(d / f.name.replace("202601", "202508")).replace(regex={"2025-08": "2026-01"}).to_parquet(f)
            self.assertEqual(len(self.m.News(d, self.p.days, self.p.codes).rows), len(self.p.news.rows))
        finally:
            for f in new:
                f.unlink(missing_ok=True)

    def test_no_news_keeps_its_place(self):
        """기사가 없는 회사의 자리는 그날 기사가 난 회사가 몇 곳이든 같다. 달라지면 회사가 아니라 날짜를 외운다."""
        x = pd.DataFrame(np.random.default_rng(2).normal(size=(50, len(self.m.USED))), columns=self.m.USED)
        few = x.assign(n5=[1.] * 5 + [0.] * 45, tone5=[2.] * 5 + [0.] * 45)
        many = x.assign(n5=[1.] * 30 + [0.] * 20, tone5=[2.] * 30 + [0.] * 20)
        a, b = self.m.rank(few), self.m.rank(many)
        self.assertEqual((a["n5"].iloc[-1], a["tone5"].iloc[-1]), (-.5, 0))
        self.assertEqual((b["n5"].iloc[-1], b["tone5"].iloc[-1]), (-.5, 0))
        self.assertGreater(a["n5"].iloc[0], -.5)

    def test_titles_learn_only_from_the_past(self):
        """제목의 점수는 그 기사보다 앞의 기사와, 그때까지 나온 등락으로만 배운다. 뒤의 주가를 바꿔도 앞의 점수는 그대로다."""
        p, m = self.p, self.m
        with mock.patch.multiple(m.Words, FIRST=60, EVERY=40, LEAST=50):
            a = m.Words(p.news, p.line, p.market)
            at = p.news.rows["자리"]
            line = p.line.copy()
            line.iloc[300:] += np.random.default_rng(1).normal(0, 1, line.iloc[300:].shape)
            b = m.Words(p.news, line, p.market)
            cut = int(at.min()) + 60
            safe = cut + (300 - cut) // 40 * 40
            self.assertTrue(a.score[at < cut].isna().all() and a.score[at < safe].notna().any())
            np.testing.assert_allclose(a.score[at < safe], b.score[at < safe])
            self.assertFalse(np.allclose(a.score[at >= safe + 40], b.score[at >= safe + 40], equal_nan=True))

    def test_predict_and_score(self):
        """나눈 까닭을 더하면 예상이 되고, 낸 예상은 다시 돌려도 바뀌지 않으며, 그날이 오면 채점한다."""
        p, m = self.p, self.m
        with mock.patch.dict(m.TREE, n_estimators=5, min_child_samples=20), tempfile.TemporaryDirectory() as out:
            i = len(p.days) - 1 - 21
            parts, span = m.predict(p, p.w, i)
            for h in m.AHEAD:
                whole = m.Price(m.lessons(p, i), h)
                x = p.look(i)
                np.testing.assert_allclose(parts[h].drop(columns="기사").sum(axis=1), whole.tree.predict(m.rank(x)[whole.REST]) * m.steady(x, h) * m.PART, atol=1e-9)
                self.assertTrue((parts[h]["기사"][x["n21"] == 0] == 0).all() and (parts[h]["기사"][x["n21"] > 0] != 0).any())  # 기사가 없는 회사의 예상은 기사로 움직이지 않는다
                self.assertTrue((span[h][0] < 0).all() and (span[h][1] > 0).all())
            d = Path(out)
            g = {k: v for h in m.AHEAD for s in [parts[h].sum(axis=1)] for k, v in ((f"{h}", s), (f"아래{h}", s + span[h][0]), (f"위{h}", s + span[h][1]))}
            (pd.DataFrame(g) * 1e4).round().astype(int).to_csv(d / f"{p.days[i]:%Y-%m-%d}.csv", index_label="코드")
            rows, firm, new = m.score(p, d)
            self.assertEqual([r["기간"] for r in rows], ["한 주", "한 달"])  # 석 달은 아직이다
            c = parts[21].index[0]
            made, end, guess, real = new[c]["한 달"]
            self.assertEqual(real, int(p.price[c].iloc[-1]))
            self.assertAlmostEqual(guess / (p.price[c].iloc[i] * np.exp(parts[21].loc[c].sum())), 1, delta=.002)
            self.assertEqual(firm["한 달"][c][0], 1)

    def test_tick_and_days(self):
        self.assertEqual([self.m.tick(v) for v in (1234.4, 3212, 181140, 1157400)], [1234, 3210, 181100, 1157000])
        self.assertEqual(self.m.opens(pd.Timestamp("2026-12-29"), (1, 2)), ["2026-12-30", "2027-01-04"])
        self.assertAlmostEqual(float(self.m.miss(pd.Series([np.log(2)]), pd.Series([0.])).iloc[0]), 100)
        self.assertAlmostEqual(float(self.m.miss(pd.Series([0.]), pd.Series([np.log(2)])).iloc[0]), 100)


class Answer(unittest.TestCase):
    def setUp(self):
        self.data = SimpleNamespace(live=live.Files())
        self.data.live.put(firm_ahead.SHEET, json.dumps(SHEET))
        self.data.live.put("dashboard/stocks.json", json.dumps(STOCKS))
        self.data.live.put(firm_ahead.PRICE, json.dumps(PRICE))

    def ask(self, q):
        return firm_ahead.reply(q, self.data)

    def test_one_price_and_record(self):
        """값 하나와 예상치라는 말, 맞힌 기록, 규칙보다 못했다는 것까지 그대로 말한다."""
        r = self.ask("삼성전자 앞으로 얼마 될까?")
        for w in ("한 달 뒤(1월 29일) 184,000원쯤", "지금 181,100원보다 1.6% 높은 값", "예상치일 뿐", "149,300원과 221,500원 사이", "12월 21일에 낸 한 주 뒤 예상은 180,000원이었고, 12월 29일 실제 값은 181,100원이라 0.6% 빗나갔습니다",
                  "4번 가운데 오르내림을 3번 맞혔습니다", "23번 가운데 12번 맞혔고, 값은 평균 9.8% 빗나가 그대로일 것이라고만 했을 때보다 더 빗나갔습니다(9.5%)", "2026년 10~12월 영업이익은 한 해 전보다 늘 가능성을 63%로 봅니다"):
            self.assertIn(w, r["답"])
        self.assertEqual(r["그래프"][0]["x"][2], "최근 기사")
        self.assertTrue(self.ask("삼성전자 다음 분기 실적 좋아질까?")["답"].startswith("삼성전자의 2026년 10~12월 영업이익은"))
        for q in ("삼성전자 석 달 뒤 주가는?", "삼성전자 목표 주가 알려줘", "삼성전자 주가 예상치는?"):
            self.assertIn("184,000원", self.ask(q)["답"], q)

    def test_front_page(self):
        """첫 화면: 회사마다 예상 주가가 「앞」과 「끝」에 실리고, 첫 회사가 아닌 것은 카드를 따로 만들지 않는다."""
        from datetime import datetime
        from analyst import ahead
        two = PRICE | {"회사": PRICE["회사"] | {"현대차": {"지금": 318000, "앞": [[316000, 290500, 349500]] * 3, "까닭": [0, 0, 0, 0, -.6]}}}
        got = cards.firms_ahead(SHEET, STOCKS, two)
        rows = ahead.days({"회사 예상": got}, "없는 폴더", datetime(2027, 1, 1))["경제/회사 주가"]
        self.assertEqual([(r["이름"], r["지금"], r["앞"], r["끝"], r.get("접음")) for r in rows], [("삼성전자", "181,100원", "184,000원쯤", "1월 29일", None), ("현대차", "318,000원", "316,000원쯤", "1월 29일", True)])
        self.assertNotIn("주가", cards.firms_ahead(SHEET, STOCKS))

    def test_width_when_no_price(self):
        """예상 주가가 없는 회사는 움직일 폭으로 답한다."""
        r = self.ask("현대차 앞으로 오를까?")["답"]
        self.assertIn("8% 내린 값과 8% 오른 값 사이", r)
        self.assertNotIn("원쯤", r)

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
