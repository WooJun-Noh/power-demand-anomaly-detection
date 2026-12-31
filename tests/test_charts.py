"""기간마다의 오르내림(part5_money/charts.py)과, 그 값을 읽는 답(facts.stock · etf.index). 값은 지어냈다."""

import copy
import re
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from analyst.ask import facts, money
from part5_money import charts

DAYS = pd.bdate_range("2020-01-02", "2026-12-29")


def firm(code, name, close, vs=None, days=DAYS, many=1e6):  # 거래량이 없으면 멈춘 적이 없는 것으로 본다
    s = pd.Series(close, index=days, dtype=float)
    return pd.DataFrame({"날": days, "코드": code, "이름": name, "종가": s.values, "대비": (s.diff().fillna(0) if vs is None else vs).values, "주식수": many})


def grow(first, last, days=DAYS):
    return pd.Series([first + (last - first) * i / (len(days) - 1) for i in range(len(days))], index=days).round()


class 이어_붙이기(unittest.TestCase):
    def test_쪼갠_날의_앞_값을_고친다(self):
        d = pd.DataFrame({"종가": [50000., 51000., 10400.], "대비": [0., 1000., 200.]})  # 다섯으로 쪼갠 날의 기준가격은 10,200원
        self.assertEqual([round(v) for v in charts.adjusted(d)], [10000, 10200, 10400])

    def test_합치거나_아무_일도_없는_날(self):
        self.assertEqual([round(v) for v in charts.adjusted(pd.DataFrame({"종가": [100., 1050.], "대비": [0., 50.]}))], [1000, 1050])
        self.assertEqual(list(charts.adjusted(pd.DataFrame({"종가": [100., 110., 99.], "대비": [0., 10., -11.]}))), [100, 110, 99])


    def halted(self, reopen, vs, n):
        """이틀 멈췄다가 넷째 날 다시 열린 회사."""
        return [round(v) for v in charts.adjusted(pd.DataFrame({"종가": [1000., 1000., 1000., float(reopen)], "대비": [0., 0., 0., float(vs)], "주식수": [n, n, n, 1000.], "거래량": [5., 0., 0., 9.]}))]

    def test_오래_멈췄다_열린_날은_주식_수를_함께_본다(self):
        self.assertEqual(self.halted(2100, 100, 1000.), [1000, 1000, 1000, 2100])  # 주식 수가 그대로면 값이 정말 두 배가 된 것이다
        self.assertEqual(self.halted(520, 20, 1000.), [1000, 1000, 1000, 520])
        self.assertEqual(self.halted(4400, 100, 3000.), [3000, 3000, 3000, 4400])  # 셋을 하나로 합쳤다
        self.assertEqual(self.halted(210, 10, 200.), [200, 200, 200, 210])  # 다섯으로 쪼갰다
        self.assertEqual(self.halted(5000, 0, 1700.), [5000])  # 감자와 새 주식이 겹쳐 견줄 수 없으면 앞을 버린다


class 흐름(unittest.TestCase):
    def setUp(self):
        self.d = pd.concat([firm("000001", "큰회사", grow(1000, 2000)), firm("000002", "새회사", grow(500, 400, DAYS[-300:]), days=DAYS[-300:]), firm("000003", "없어진회사", grow(10, 20, DAYS[:900]), days=DAYS[:900])], ignore_index=True)

    def test_기간마다의_변화(self):
        ax, got = charts.many(self.d)
        self.assertEqual(set(got), {"000001", "000002"})  # 지금 없는 회사는 뺀다
        a = got["000001"]
        self.assertEqual(list(a["기간"]), ["1개월", "3개월", "1년", "5년", "전체"])  # 자료가 2020년부터라 10년은 없다
        self.assertEqual((a["값"], a["첫"], a["기간"]["전체"][0]), (2000, "2020-01-02", 100.0))
        self.assertEqual(list(got["000002"]["기간"]), ["1개월", "3개월", "1년", "전체"])
        for k in ("날", "주", "달"):
            self.assertLessEqual(len(a[k]), len(ax[k]))
            self.assertEqual(a[k][-1], 2000)
        self.assertLess(len(got["000002"]["달"]), len(ax["달"]))  # 상장하기 앞은 떼어 내고, 화면은 끝을 맞춰 읽는다

    def test_지수는_옛_값과_이어_10년을_낸다(self):
        old = pd.Series([1000.0] * 700, index=pd.bdate_range(end="2019-12-30", periods=700))
        got = charts.alone(grow(2000, 5000), pd.concat([pd.Series({pd.Timestamp("2016-12-28"): 2026.46}), old]))
        self.assertEqual(got["기간"]["10년"][0], 146.7)
        self.assertEqual(got["기간"]["10년"][1], 2973.54)  # 지수는 소수 둘째 자리까지

    def test_나눠_담는_자리는_화면과_같다(self):
        js = (Path(__file__).parents[1] / "site" / "trend.js").read_text(encoding="utf-8")
        self.assertIn("(a * 7 + x.charCodeAt(0)) % 64", js)
        self.assertEqual(charts.part("005930"), ((((((48 * 7 + 48) * 7 + 53) * 7 + 57) * 7 + 51) * 7) + 48) % 64)


class 답(unittest.TestCase):
    def setUp(self):
        split = grow(10000, 20000)
        cut = DAYS.get_loc(pd.Timestamp("2026-06-01"))
        raw = split.copy()
        raw.iloc[:cut] *= 5  # 6월 1일에 다섯으로 쪼갰다
        vs = split.diff().fillna(0)
        vs.iloc[:cut] *= 5
        self.d = pd.concat([firm("000001", "쪼갠회사", raw, vs), firm("000002", "새회사", grow(500, 400, DAYS[-300:]), days=DAYS[-300:])], ignore_index=True)
        self.out = charts.mend_stocks({"날": "2026-12-29", "비교한 날": {}, "출처": "출처", "종목": {"쪼갠회사": ["KOSPI", 20000, 20000, None, None, None, None], "새회사": ["KOSDAQ", 400, 400, None, None, None, None]}}, self.d)

    def ask(self, q, d=None):
        return facts.stock(q, d or self.out)["답"]

    def test_쪼갠_회사도_변화를_낸다(self):
        x = self.out["종목"]["쪼갠회사"]
        self.assertEqual(len(x), 8)
        self.assertTrue(all(0 < v < 101 for v in x[3:]))
        self.assertEqual(self.out["길게"]["쪼갠회사"][:2], [100.0, "2020-01-02"])
        self.assertIsNone(self.out["종목"]["새회사"][7])
        self.assertIn("새회사", self.out["하루"]["변화"])

    def test_하루부터_짧은_차례로_답한다(self):
        a = self.ask("쪼갠회사 주가 어때?")
        self.assertRegex(a, r"^쪼갠회사의 12월 29일 종가는 20,000원이고, 하루 전")
        self.assertLess(a.index("한 달 사이"), a.index("1년 사이"))
        self.assertLess(a.index("1년 사이"), a.index("5년 사이"))

    def test_물은_기간을_먼저_답한다(self):
        self.assertRegex(self.ask("쪼갠회사 5년 수익률"), r"^쪼갠회사는 5년 사이 \d")
        self.assertRegex(self.ask("쪼갠회사 1년 동안 올랐어?"), r"^쪼갠회사는 1년 사이 \d")
        a = self.ask("쪼갠회사 10년 동안 얼마나 올랐어?")
        self.assertIn("2020년부터만 있어", a)
        self.assertIn("100.0% 올랐습니다", a)

    def test_올해와_역대_최고가와_하루의_순위(self):
        self.assertRegex(self.ask("쪼갠회사 올해 얼마나 올랐어?"), r"^쪼갠회사는 올해 들어 \d")
        self.assertIn("2026년 12월 29일의 20,000원", self.ask("쪼갠회사 역대 최고가 얼마야?"))
        self.assertIn("하루 사이 가장 많이 오른 종목은", self.ask("오늘 가장 많이 오른 종목"))
        self.assertIn("올해 들어 가장 많이 떨어진 종목은 새회사", self.ask("올해 가장 많이 떨어진 종목"))
        self.assertIn("1년 사이 가장 많이 오른 종목은", self.ask("1년 동안 가장 많이 오른 종목"))
        for q in ("쪼갠회사 1년 최고가", "쪼갠회사 주가 어때?", "쪼갠회사 10주 얼마"):
            self.assertEqual(self.ask(q).count("종가는 20,000원"), 1, q)

    def test_새해_첫_거래일_전의_올해는_지난해로_밝힌다(self):
        data = SimpleNamespace(live={facts.STOCKS: self.out}, town=None, money=None)
        a = facts.reply("삼성전자 말고 쪼갠회사 주가 올해 얼마나 올랐어?", data, date(2027, 1, 2))["답"]
        self.assertRegex(a, r"^올해 거래된 값은 아직 자료에 없어 지난해로 답합니다. 쪼갠회사는 2026년 들어 \d")
        self.assertNotIn("올해 들어", a)

    def test_새_칸이_없는_옛_자료로도_답한다(self):
        d = copy.deepcopy(self.out)
        for k in ("길게", "하루", "1년"):
            del d[k]
        for v in d["종목"].values():
            del v[7]
        for q in ("쪼갠회사 주가 어때?", "쪼갠회사 5년 수익률", "쪼갠회사 10년 동안 올랐어?", "쪼갠회사랑 새회사 중에 뭐가 더 올랐어?"):
            self.assertTrue(self.ask(q, d))

    def test_지수의_옛_값은_열_해_앞을_답한다(self):
        x = {"달마다": {"2020-01": 2100.0, "2025-12": 4000.0, "2026-12": 5000.0}, "날": "2026-12-29", "종가": 5000.0, "1달(%)": 1.0, "1년(%)": 25.0, "1년 최고": 5000.0, "최고에서(%)": 0.0}
        charts.mend_index(x, pd.Series({pd.Timestamp("2016-12-28"): 2000.0, pd.Timestamp("2019-12-30"): 2050.0, pd.Timestamp("2020-01-31"): 1.0}))
        self.assertEqual(x["옛 달마다"], {"2016-12": 2000.0, "2019-12": 2050.0})
        self.assertIn("10년 사이 150.0% 올랐습니다", money.since("코스피", x, "10년"))
        self.assertIn("2016년 12월의 마지막 종가는 2,000.00", money.since("코스피", x, "10년"))
        self.assertIn("10년 사이에는 150.0%", money.runs(x))
        x["옛 값은 평균"] = True
        self.assertIn("2016년 12월의 평균은", money.since("S&P 500", x, "10년"))

    def test_같은_쪽으로_움직인_것끼리_묶는다(self):
        self.assertEqual(money.together([("한 달", 1.0), ("1년", -2.0), ("5년", -3.0)]), "한 달 사이에는 1.0% 올랐고, 1년 사이에는 2.0%, 5년 사이에는 3.0% 내렸습니다. ")
        self.assertTrue(re.search("그대로였습니다", money.together([("한 달", 0.0)])))
        self.assertEqual(money.together([]), "")


if __name__ == "__main__":
    unittest.main()
