"""회사의 배당과 실적. 값은 지어냈다."""

import io
import json
import tempfile
import unittest
import zipfile
from datetime import date
from unittest import mock

from analyst import cards, stage
from analyst.ask import company, facts, live
from facts import dart

TODAY = date(2026, 12, 29)
YEAR = lambda *v: [2025, *v]  # noqa: E731
PART = lambda *v: ["3분기", *v]  # noqa: E731
SHEET = {"만든 때": "2026-12-29T17:20", "출처": "DART", "해": 2025, "올해": 2026, "회사": {
    "삼성전자": ["1", [2025, 12, [1668, 1446, 1444], [111000, 98000, 98000], 24.6, [1669, 1447, 1445]], YEAR([3336000, 3008000, 2589000], [436000, 327000, 65000], [450000, 344000, 154000], 4400000, 1300000), PART([5006000, 2398000], [2542000, 235000], [2000000, 250000], 6000000, 1500000)],
    "SK하이닉스": ["2", [2025, 12, [3000, 2204, 1200], [20000, 15000, 8000], 10.0, None], YEAR([970000, 661000, 327000], [470000, 234000, -77000], [400000, 197000, -91000], 1100000, 500000), PART([1500000, 640000], [900000, 280000], [700000, 250000], 1800000, 500000)],
    "한국전력": ["3", [2025, 12, [1542, 213, 0], [9900, 1367, 0], 11.0, None], YEAR([970000, 940000, 882000], [135000, 83000, -45000], [87000, 36000, -47000], 480000, 2050000), PART([740000, 737000], [-10000, 115000], [-20000, 73000], 460000, 2060000)],
    "쪼갠회사": ["4", None, None, None],
    "은행지주": ["5", [2025, 12, [4000, 3000, 3000], [15000, 12000, 12000], 27.0, None], YEAR([None] * 3, [80000, 78000, 60000], [58000, 50000, 46000], 600000, 7000000), None],
    "안준회사": ["6", [2025, 12, [0, 0, 0], [0, 0, 0], None, None], YEAR([1000, 900, 800], [-50, 30, 20], [-60, 20, 10], 500, 1500), PART([700, 720], [-40, -60], [-45, -70], 450, 1550)]}}
STOCKS = {"날": "2026-12-23", "출처": "금융위원회 주식시세정보", "종목": {
    "삼성전자": ["KOSPI", 100000, 6000000, 1.0, -5.0, 60.0, 130.0], "삼성전자우": ["KOSPI", 80000, 650000, 1.0, -5.0, 60.0, 130.0], "SK하이닉스": ["KOSPI", 500000, 4000000, 2.0, -6.0, 100.0, 700.0],
    "은행지주": ["KOSPI", 80000, 300000, 1.0, 1.0, 10.0, 20.0], "한국전력": ["KOSPI", 27150, 174293, 9.3, -10.2, -43.8, 45.0], "안준회사": ["KOSDAQ", 5000, 1000, 1.0, 1.0, 10.0, None], "쪼갠회사": ["KOSDAQ", 1000, 900, None, None, None, None]}}


class CompanyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = mock.Mock(live=live.Files())
        cls.data.live.put(company.SHEET, json.dumps(SHEET))
        cls.data.live.put(facts.STOCKS, json.dumps(STOCKS))

    def ask(self, q):
        return company.reply(q, self.data, TODAY)

    def check(self, good, *pairs):
        for q, want in pairs:
            with self.subTest(q):
                r = self.ask(q)
                self.assertIsNotNone(r, q)
                self.assertEqual(r["됨"], good, r["답"])
                self.assertIn(want, r["답"])
                self.assertNotRegex(r["답"], r"None|nan|을를|이가 |  ")

    def test_dividend(self):
        self.check(True, ("삼성전자 배당 얼마야?", "2025년 몫으로 한 주에 1,668원을 배당했습니다"), ("삼성전자우 배당금", "1,669원"), ("한전 배당", "2024년(213원)보다 7.2배로 늘었습니다"), ("안준회사 배당 줘?", "배당을 하지 않았습니다"),
                   ("삼성전자 100주 있으면 배당 얼마 받아?", "166,800원"), ("작년 삼성전자 배당금", "2025년"), ("2024년 삼성전자 배당", "1,446원"), ("내년 삼성전자 배당 얼마 줄까?", "앞으로의 배당은 알 수 없어"), ("배당이 뭐야?", "주주에게 나눠 주는 것"))
        self.check(False, ("쪼갠회사 배당", "찾지 못했습니다"))

    def test_dividend_ranks(self):
        self.check(True, ("배당 많이 주는 회사", "한국전력입니다(5.7%)"), ("배당 총액 가장 많은 회사", "삼성전자입니다(11.1조 원)"), ("삼성전자랑 한전 중에 배당 많이 주는 곳", "한국전력이 더 높습니다"))
        self.assertNotIn("한국전력", self.ask("배당수익률이 높으면서 최근 3년간 배당을 꾸준히 지급한 국내 기업을 찾아줘.")["답"])  # 2023년에 배당하지 않았다
        r = self.ask("배당주 추천해 줘 배당 높은 회사")
        self.assertIn("사거나 팔라는 뜻이 아닙니다", r["답"])

    def test_earnings(self):
        self.check(True, ("삼성전자 실적", "2026년 1~9월 영업이익은 254.2조 원입니다"), ("삼성전자 매출", "500.6조 원"), ("삼성전자 적자야?", "2026년에는 적자가 아닙니다"), ("한전 영업이익은?", "영업손실은 1.0조 원"), ("2024년 한전 영업이익", "8.3조 원"), ("2023년 한전 영업이익", "영업손실은 4.5조 원"),
                   ("은행지주 영업이익", "2025년 영업이익은 8.0조 원"), ("삼성전자랑 하이닉스 영업이익 비교", "삼성전자가 더 많습니다"), ("영업이익이 가장 많은 회사는?", "삼성전자"))
        self.check(False, ("은행지주 매출", "은행과 보험"))

    def test_worth_and_debt(self):
        self.check(True, ("삼성전자 PER", "PER은"), ("한전 부채비율", "448%"), ("안준회사 PER 알려줘", "PER을 계산할 수 없습니다"))
        self.check(False, ("PER 낮은 회사", "줄 세우지는 않습니다"))

    def test_leaves_other_questions(self):
        for q in ("부평구 카페 매출", "우리나라 수출", "전력수요 얼마야", "삼성전자 주가 얼마야?", "삼성전자 1년 전에 샀으면 얼마 벌었어", "현대차 주식 1년 동안 얼마 벌었을까", "집값 순위"):
            self.assertIsNone(self.ask(q), q)
        self.check(False, ("배당 얼마야?", "어느 회사인지"))

    def test_cards_and_picture(self):
        for f in (cards.firms, stage.firms):
            got = f(SHEET, STOCKS)
            json.dumps(got, allow_nan=False)
            self.assertEqual(got["배당"][0][0], "삼성전자")


class BuildTest(unittest.TestCase):
    def test_dividend(self):
        row = lambda se, a, b, c, kind="": {"se": se, "thstrm": a, "frmtrm": b, "lwfr": c, "stock_knd": kind, "stlm_dt": "2025-12-31"}  # noqa: E731
        items = [row("현금배당금총액(백만원)", "990,000", "136,700", "-"), row("(연결)현금배당성향(%)", "11.03", "3.8", "-"), row("주당 현금배당금(원)", "1,542", "213", "-", "보통주"), row("주당 현금배당금(원)", "-", "-", "-", "우선주")]
        self.assertEqual(dart.dividend(items), [12, [1542, 213, 0], [9900, 1367, 0], 11, None])
        self.assertIsNone(dart.dividend([]))
        self.assertEqual(dart.sane([2025, 12, [1809965900, 17, 100], [18.1, 1493.7, 50], 5.9, None])[2:4], [[None, 17, 100], [18.1, None, 50]])  # 한 주의 칸에 총액을, 총액에 다른 단위를 적은 회사가 있다

    def test_account(self):
        row = lambda fs, sj, name, v, cur="KRW": {"corp_code": "1", "fs_div": fs, "sj_div": sj, "account_nm": name, "thstrm_amount": v, "frmtrm_amount": "", "currency": cur}  # noqa: E731
        got = dart.account([row("OFS", "IS", "매출액", "100,000,000"), row("CFS", "IS", "매출액", "300,000,000"), row("CFS", "IS", "영업이익(손실)", "-50,000,000"), row("CFS", "BS", "자본총계", "1,000,000,000"), row("CFS", "BS", "부채총계", "9", "USD")], ("thstrm_amount", "frmtrm_amount"))["1"]
        self.assertEqual((got["매출액"], got["영업이익"], got["자본총계"], got["부채총계"]), ([3, None], [-.5, None], 10, None))

    def test_build_asks_only_what_is_missing(self):
        """두 번째부터는 이미 받은 보고서를 다시 받지 않는다. 해가 바뀌어도 새 사업보고서가 나올 때까지는 앞의 것을 그대로 둔다."""
        names = {f"회사{i}": f"{i:06d}" for i in range(2100)}
        page = io.BytesIO()
        with zipfile.ZipFile(page, "w") as z:
            z.writestr("CORPCODE.xml", "<result>" + "".join(f"<list><corp_code>{c}</corp_code><stock_code>{c}</stock_code></list>" for c in names.values()) + "</result>")
        asked = []

        def get(path, key, **ask):
            asked.append((path, ask.get("bsns_year"), ask.get("reprt_code"), len(ask.get("corp_code", "").split(","))))
            if path == "corpCode.xml":
                return page.getvalue()
            if path == "alotMatter.json":
                return json.dumps({"status": "000", "list": [{"se": "주당 현금배당금(원)", "stock_knd": "보통주", "thstrm": "100", "frmtrm": "90", "lwfr": "80", "stlm_dt": "2025-12-31"}, {"se": "현금배당금총액(백만원)", "thstrm": "100", "frmtrm": "90", "lwfr": "80", "stlm_dt": "2025-12-31"}]})
            if (ask["bsns_year"], ask["reprt_code"]) not in ((2025, "11011"), (2026, "11012")):
                return json.dumps({"status": "013"})
            return json.dumps({"status": "000", "list": [{"corp_code": c, "fs_div": "CFS", "sj_div": "IS", "account_nm": "매출액", "thstrm_amount": "300,000,000", "thstrm_add_amount": "200,000,000", "currency": "KRW"} for c in ask["corp_code"].split(",")]})
        stocks = {"날": "2026-08-20", "종목": dict.fromkeys(names)}
        first, _ = dart.build("k", stocks, names, {}, date(2026, 8, 20), get, rest=0)
        self.assertEqual((first["해"], first["올해"], first["회사"]["회사7"][2][1][0], first["회사"]["회사7"][3][:2]), (2025, 2026, 3, ["반기", [2, None]]))
        self.assertEqual(first["회사"]["회사7"][1][:3], [2025, 12, [100, 90, 80]])
        asked.clear()
        again, _ = dart.build("k", stocks, names, first, date(2026, 8, 24), get, rest=0)
        self.assertEqual(again["회사"], first["회사"])
        self.assertEqual({a[2] for a in asked if a[0] == "fnlttMultiAcnt.json"}, {"11014"})  # 더 새 보고서가 나왔는지만 묻는다
        self.assertFalse([a for a in asked if a[0] == "alotMatter.json"])
        january, _ = dart.build("k", stocks, names, first, date(2027, 1, 5), get, rest=0)
        self.assertEqual((january["해"], january["올해"], january["회사"]), (2025, 2026, first["회사"]))

    def test_no_key_is_skipped(self):
        with mock.patch.dict("os.environ", {"DART_KEY": ""}), tempfile.TemporaryDirectory() as d:
            self.assertEqual(dart.main(["--stocks", f"{d}/a", "--out", f"{d}/b"]), 0)

    def test_key_is_not_printed(self):
        with self.assertRaises(RuntimeError) as e:
            dart.rows("x.json", "SECRET", lambda *a, **k: json.dumps({"status": "800", "message": "SECRET"}))
        self.assertNotIn("SECRET", str(e.exception))


if __name__ == "__main__":
    unittest.main()
