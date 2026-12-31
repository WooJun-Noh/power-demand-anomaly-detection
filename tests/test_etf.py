"""국내에 상장된 ETF와 미국 지수의 정리(part5_money/etf.py)와 답(analyst/ask/etf.py). 값은 지어냈다."""

import json
import re
import unittest
from datetime import date
from types import SimpleNamespace

import pandas as pd

from analyst import cards
from analyst.ask import closed
from analyst.ask import etf as ask
from analyst.ask.live import Files
from part5_money import etf

DAYS = pd.bdate_range("2023-11-01", "2026-12-29")


def row(day, code, name, close, vs=0, index="", ends=0, net=1e12):
    return {"basDt": f"{day:%Y%m%d}", "srtnCd": code, "itmsNm": name, "clpr": str(close), "vs": str(vs), "nPptTotAmt": str(net), "trPrc": "1e9", "bssIdxIdxNm": index, "bssIdxClpr": str(ends)}


class 정리(unittest.TestCase):
    def frame(self, closes, vs):
        d = pd.date_range("2026-01-05", periods=len(closes))
        return pd.DataFrame({"종가": map(float, closes), "대비": map(float, vs)}, index=d)

    def test_쪼갠_날은_이어_붙인다(self):
        price, whole = etf.joined(self.frame([10000, 5100, 5200], [0, 100, 100]))  # 둘로 쪼갠 날의 기준가격은 5,000원
        self.assertEqual([round(v) for v in price], [5000, 5100, 5200])
        self.assertAlmostEqual(whole.iloc[-1] / whole.iloc[0], price.iloc[-1] / price.iloc[0], 6)

    def test_분배금을_나눠_준_날은_값만_내리고_분배금까지_넣은_값은_그대로다(self):
        price, whole = etf.joined(self.frame([10000, 9800], [0, 0]))  # 분배락 200원
        self.assertEqual(list(price), [10000, 9800])
        self.assertAlmostEqual(whole.iloc[-1] / whole.iloc[0], 1, 6)

    def test_미국이_쉰_날과_아직_끝나지_않은_날은_뺀다(self):
        raw = [row(pd.Timestamp(d), "1", "가", 1, index="NASDAQ 100", ends=v) for d, v in (("2026-12-23", 100), ("2026-12-24", 101), ("2026-12-28", 102), ("2026-12-29", 102), ("2026-12-22", 0))]
        s = etf.index(raw, "NASDAQ 100")
        self.assertEqual((str(s.index[-1].date()), s.iloc[-1], len(s)), ("2026-12-28", 102, 3))

    def test_분배금과_횟수(self):
        self.assertEqual(etf.paid(self.frame([10000, 9800, 9900, 9850], [0, 0, 100, 0]), pd.Timestamp("2026-01-05")), [250, 2])
        self.assertEqual(etf.paid(self.frame([10000, 5000], [0, 0]), pd.Timestamp("2026-01-05")), [0, 0])  # 쪼갠 날은 분배가 아니다

    def test_없어진_것은_빼고_순자산이_큰_차례로_낸다(self):
        raw = [row(d, f"{n:06}", f"가짜 {n}", 1000 + i + n, vs=1 if i else 0, net=n * 1e9) for n in range(1, 811) for i, d in enumerate(DAYS[-5:])]
        raw += [row(d, "999999", "없어진 것", 1000) for d in DAYS[-9:-3]] + [row(d, "000810", "옛 이름", 1, vs=0) for d in DAYS[-7:-5]]
        out = etf.build(etf.table(raw + [row(d, "888888", "오래된 것", 1000 + i, vs=1 if i else 0, net=1) for i, d in enumerate(DAYS)]))
        self.assertNotIn("없어진 것", out["종목"])
        self.assertEqual(next(iter(out["종목"])), "가짜 810")
        self.assertEqual(out["옛 이름"], {"옛 이름": "가짜 810"})
        old = dict(zip(out["칸"], out["종목"]["오래된 것"]))
        self.assertEqual((old["코드"], old["종가"], old["하루"]), ("888888", 999 + len(DAYS), round(100 / (998 + len(DAYS)), 2)))
        self.assertGreater(old["3년"], old["1년"])
        self.assertIsNone(out["종목"]["가짜 810"][out["칸"].index("1년")])
        self.assertEqual(out["비교한 날"]["올해"], "2025-12-31")

    def test_덜_왔으면_내지_않는다(self):
        with self.assertRaises(RuntimeError):
            etf.build(etf.table([row(d, "1", "가", 1) for d in DAYS[-3:]]))


def fund(code, close, net, year, three=None, index="", more=1.0, deal=100):
    return [code, close, net, deal, .5, -1.2, 2.0, 5.0, year, year, three, year + more, three and three + 3 * more, index, [close + 100, "2026-11-03"], [close - 500, "2026-02-02"], 415 if more else 0, 12 if more else 0]


NAMES = {"KODEX 200": fund("069500", 38120, 215000, 40.1, 60.0, "코스피 200", deal=9000), "TIGER 미국S&P500": fund("360750", 25000, 180000, 12.3, 70.0, "S&P 500"), "TIGER 미국나스닥100": fund("133690", 170000, 90000, 20.5, 110.0, "NASDAQ 100"),
         "KODEX 레버리지": fund("122630", 60000, 50000, 88.0, 90.0, "코스피 200"), "KODEX 반도체": fund("091160", 50000, 30000, 95.2, 150.0, "KRX 반도체"), "KODEX 200선물인버스2X": fund("252670", 1000, 20000, -60.0, -80.0, "코스피 200 선물"),
         "TIGER 반도체TOP10": fund("396500", 21000, 15000, 99.9, None, "FnGuide 반도체TOP10 지수"), "RISE 200": fund("148020", 38000, 12000, 39.9, 59.0, "코스피 200"), "ACE KRX금현물": fund("411060", 22000, 11000, 33.0, 80.0, "KRX 금현물지수", 0), "TIGER 미국배당다우존스": fund("458730", 13000, 10000, 5.5, 20.0, "Dow Jones U.S. Dividend 100"),
         "SOL 작은배당": fund("000001", 10000, 300, 300.0, None, "")}
MONTHS = [str(m) for m in pd.period_range("2023-12", "2026-12", freq="M")]
ETFS = {"날": "2026-12-29", "비교한 날": {"주": "2026-12-24", "1년": "2025-12-29"}, "출처": etf.SOURCE, "칸": etf.COLUMNS, "종목": NAMES, "옛 이름": {"KBSTAR 200": "RISE 200"}, "달": MONTHS,
        "흐름": {k: [round(v[1] * (.5 + .5 * i / 36)) for i in range(37)] for k, v in NAMES.items()}}


def made(end, year):
    s = pd.Series([end * (.6 + .4 * i / (len(DAYS) - 2)) for i in range(len(DAYS) - 1)], index=DAYS[:-1])
    from part5_money.market import moves, state, weeks
    return {**state(s), **weeks(s), **moves(s), "앞날": "2026-12-24"} | {"1년(%)": year}


US = {"날": "2026-12-28", "ETF 날": "2026-12-29", "출처": etf.SOURCE, "지수": {"나스닥 100": made(27924.64, 9.6) | {"ETF": {"원화": ["TIGER 미국나스닥100", 20.5], "환헤지": ["KODEX 미국나스닥100(H)", 8.8]}}, "S&P 500": made(7418.97, 8.1), "다우": made(50481.92, 4.4), "필라델피아 반도체": made(9825.07, 30.3)}}


class 답(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        live = Files()
        live.put(ask.ETFS, json.dumps(ETFS))
        live.put(ask.US, json.dumps(US))
        cls.data = SimpleNamespace(live=live, money={"market": {"지수": {"코스피": made(6000, 45.0) | {"날": "2026-12-29"}, "코스닥": made(900, 3.0)}}})

    def say(self, q):
        return ask.reply(q, self.data, date(2026, 12, 31))

    def test_알아듣고_결론부터_답한다(self):
        for q, want in (("나스닥 얼마야?", "나스닥 100의 12월 28일 종가는 27,924.64이고, 하루 전보다"), ("나스닥 1년 동안 얼마나 올랐어?", "나스닥 100은 1년 사이 9.6% 올랐습니다"), ("S&P 500 1년 수익률은?", "^S&P 500은 1년 사이 8.1% 올랐습니다"),
                        ("에스앤피 올해 얼마나 올랐어", "^S&P 500은 올해 들어"), ("다우지수 어때", "^다우의 12월 28일 종가는"), ("필라델피아 반도체 지수 한 달", "^필라델피아 반도체는 한 달 사이"), ("미국 증시 요즘 어때?", "^미국의 주가지수는 한 달 사이"),
                        ("코스피랑 나스닥 중에 뭐가 더 올랐어?", "^1년 사이 코스피가 더 많이 올랐습니다"), ("나스닥 가장 높았던 날은?", "나스닥 100이 지난 1년 사이 가장 높았던 날은 12월 28일"), ("나스닥 3만 넘은 적 있어?", "나스닥 100이 30,000을 넘은 적은 없습니다"),
                        ("KODEX 200 1년 수익률은?", "^KODEX 200은 1년 사이 40.1% 올랐습니다. 12월 29일 종가는 38,120원"), ("코덱스200 어때", "^KODEX 200의 12월 29일 종가는 38,120원이고, 하루 전보다"), ("kodex 200 3년 수익률", "^KODEX 200은 3년 사이 60.0% 올랐습니다"), ("KBSTAR 200 수익률", "^RISE 200의 12월"),
                        ("069500 얼마", "^KODEX 200의 12월"), ("타이거 나스닥 100 수익률", "^TIGER 미국나스닥100의 .*1년 사이에는 20.5%"), ("타이거 미국S&P500 1년", "^TIGER 미국S&P500은 1년 사이 12.3%"), ("KODEX 200이랑 TIGER 미국나스닥100 뭐가 더 올랐어?", "^1년 사이 KODEX 200이 더 많이"),
                        ("순자산이 가장 큰 ETF는?", "가장 큰 것은 KODEX 200\\(21.5조 원\\)"), ("1년 사이 가장 많이 오른 ETF는?", "가장 많이 오른 것은 TIGER 반도체TOP10"), ("반도체 ETF 뭐 있어?", "^「반도체」 ETF 가운데 순자산이 가장 큰 것은 KODEX 반도체"), ("금 ETF 수익률", "ACE KRX금현물"),
                        ("ETF가 뭐야?", "^ETF는 여러 주식이나"), ("레버리지 ETF 오래 들고 있어도 돼?", "^레버리지 ETF는"), ("KODEX 레버리지 1년 수익률", "^KODEX 레버리지는 1년 사이 88.0%"), ("곱버스 ETF 1년", "KODEX 200선물인버스2X"), ("QQQ 1년 수익률", "TIGER 미국나스닥100은 1년 사이"),
                        ("KODEX 200 10주 사면 얼마야", "^KODEX 200 10주는 381,200원"), ("KODEX 200 최고가", "^KODEX 200의 지난 1년 최고가는 38,220원"), ("KODEX 200 분배금 얼마나 줘?", "^KODEX 200은 지난 1년 동안 분배금을 12번, 모두 합쳐 한 주에 약 415원"), ("배당 ETF 추천해줘", "「배당」 ETF 가운데 순자산이 가장 큰 것은 TIGER 미국배당다우존스"), ("분배금 가장 많이 주는 ETF", "분배금을 가장 많이 나눠 준 것은"), ("월배당 ETF 뭐 있어", "^달마다 분배금을 나눠 준 ETF"), ("인버스가 뭐야?", "^레버리지 ETF는"), ("이번 주 제일 많이 오른 ETF", "^국내에 상장된 ETF 가운데 이번 주 들어"), ("인버스 빼고 거래대금 큰 ETF", "가장 많이 거래된 국내에 상장된 ETF는 KODEX 200\\("),
                        ("레버리지까지 넣어서 1년 동안 제일 많이 내린 ETF", "^레버리지와 인버스를 넣은 .*가장 많이 내린 것은 KODEX 200선물인버스2X"), ("10년 동안 제일 많이 오른 ETF", "^10년 사이의 변화는 줄 세워 두지 않아 5년 사이로"), ("나스닥이 뭐야?", "나스닥은 애플"), ("ETF랑 주식 차이가 뭐야", "^ETF는 여러"), ("KODEX 200 2년 동안 얼마나 올랐어", "^KODEX 200은 2년 사이")):
            with self.subTest(q):
                r = self.say(q)
                self.assertTrue(r and r["됨"], r)
                self.assertRegex(r["답"], want)
                self.assertNotRegex(r["답"], r"None|nan|  |\d\.00원|코스피 자료|하루 늦게")
                self.assertRegex(r["답"], r"(다|요)\.$")
                self.assertTrue(r["메모"][0].startswith("출처: 금융위원회 증권상품시세정보"))

    def test_레버리지와_인버스는_경고하고_순위에서_뺀다(self):
        self.assertIn("두 배가 되지 않습니다", self.say("KODEX 레버리지 수익률")["답"])
        r = self.say("많이 떨어진 ETF")
        self.assertNotRegex(r["답"], "인버스2X")
        self.assertIn("뺐습니다", r["답"])
        self.assertNotIn("작은배당", self.say("제일 많이 오른 ETF")["답"])  # 순자산이 작은 것
        self.assertIn("환율이 들어 있지 않습니다", self.say("나스닥 얼마야")["답"])
        self.assertIn("종합지수는 자료에 없어", self.say("나스닥 얼마야")["답"])
        self.assertNotIn("종합지수", self.say("나스닥 100 얼마야")["답"])

    def test_앞일과_추천은_답하지_않는다(self):
        self.assertIn("알 수 없습니다", self.say("나스닥 내년에 오를까?")["답"])
        self.assertIn("무엇을 살지는 답하지 않습니다", self.say("ETF 뭐 사야 돼?")["답"])

    def test_없는_것은_없다고_한다(self):
        for q in ("애플 주가 얼마야?", "KODEX 떡볶이 수익률", "떡볶이 ETF 있어?", "ETF 수수료 제일 싼 거", "엔비디아 얼마야?"):
            with self.subTest(q):
                self.assertFalse(self.say(q)["됨"])

    def test_미국_시장이_여는_때(self):
        for q, want in (("1월 1일에 미국 증시 열어?", ["쉽니다", "새해 첫날"]), ("미국 증시 몇 시에 열려?", ["밤 11시 30분에 열어 이튿날 아침 6시에 닫습니다", "3월 14일부터는", "빨라"]),
                        ("미국 증시 휴장일 언제야?", ["앞으로 쉬는 평일은", "1월 18일(월"]), ("나스닥 1월 5일에 하나", ["엽니다", "1월 5일 밤 11시 30분"])):
            with self.subTest(q):
                r = self.say(q)
                self.assertTrue(r["됨"])
                for w in want:
                    self.assertIn(w, r["답"])
        self.assertEqual(closed.us_hours(date(2026, 7, 6)), ("밤 10시 30분", "이튿날 아침 5시"))
        self.assertEqual(closed.us_hours(date(2027, 11, 26)), ("밤 11시 30분", "이튿날 새벽 3시"))  # 추수감사절 다음 날은 세 시간 일찍 닫는다

    def test_다른_질문은_건드리지_않는다(self):
        for q in ("코스피 요즘 어때?", "삼성전자 주가 얼마야?", "미국 금리 지금 몇 퍼센트야?", "다우기술 주가", "애플 매장 어디 있어", "에이스 침대 매장", "부평구 카페 몇 개야", "120000 원으로 살 수 있는 것", "타이거 우즈 누구야", "오늘 전기 얼마나 써?", "하나로마트 문 열어?", "달러 환율 얼마야?", "플러스 되는 동네"):
            with self.subTest(q):
                self.assertIsNone(self.say(q))

    def test_카드(self):
        c = cards.etfs(ETFS)
        self.assertEqual((c["종목"][0][0], c["모두"], c["큰"]["수"]), ("KODEX 200", len(NAMES), 8))
        self.assertFalse([r for r in c["종목"] if re.search("레버리지|인버스", r[0])])
        self.assertEqual(cards.america(US)["나스닥 100"]["종가"], 27924.64)


if __name__ == "__main__":
    unittest.main()
