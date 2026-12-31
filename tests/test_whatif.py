"""「만약에」: 화면(site/sum.js · whatif.js)과 답(analyst/ask/whatif.py)이 같은 숫자를 내는지, 조건을 바꿔 묻는 말을 제대로 알아듣는지."""
import json
import re
import shutil
import subprocess
import unittest
from types import SimpleNamespace

import pandas as pd

from analyst.ask import loan, rates, whatif
from analyst.whatif import COLUMNS, middle, monthly, prices
from tests.test_settings import ROOT

read = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731


def row(name, kind, **v):
    base = {"인구": 100000, "아이와 청소년": 15.0, "20~30대": 25.0, "60세 이상": 28.0, "음식점": 12.0, "카페": 2.0, "편의점과 슈퍼": 2.0, "병원과 의원": 1.2, "학원": 3.0, "지하철역": .5, "초등학교": .4, "소아과": .3, "응급실": 1.5, "공원": 2.0, "미세먼지": 30}
    return [name, kind, *((base | v).get(c) for c in COLUMNS)]


SONGDO = {"매매 84": 73250, "전세 84": 42000, "매매 59": 68500, "전세 59": 40000, "월세 작은": 70, "보증금 작은": 500, "월세 큰": 130, "보증금 큰": 2000, "아이와 청소년": 24.5, "응급실": 3.4}
BUPYEONG = {"매매 84": 42800, "전세 84": 31000, "매매 59": 36500, "전세 59": 27000, "월세 작은": 47, "보증금 작은": 500, "월세 큰": 70, "보증금 큰": 1000}
DATA = {"때": {"인구": "2026-11", "가게": "2026-09", "금리": "2026년 11월", "집값": "2026-12-29", "미세먼지": "2025"}, "금리": {"주택담보대출": 4.96, "전세자금대출": 4.7, "정기예금": 3.79},
        "낮던 때": ["2020년 8월", 2.39], "높던 때": ["2026년 10월", 4.98], "시도": ["인천"], "별명": {}, "칸": COLUMNS,
        "곳": [row("인천 연수구 송도동", "동", **SONGDO), row("인천 부평구", "시", **BUPYEONG), row("인천", "시도", **SONGDO), row("전남 여수시", "시", **{"월세 작은": 45, "보증금 작은": 300})]}


class Town:
    """이름만 찾는 작은 표."""
    NAMES = {"송도": (0, "동"), "부평": (1, "시군구"), "부평구": (1, "시군구"), "여수": (2, "시군구")}
    t = pd.DataFrame({"시도": ["인천", "인천", "전남광주"], "시군구": ["연수구", "부평구", "여수시"], "동": ["송도동", "부평동", "학동"], "인구": [1, 1, 1]})

    def find(self, q):
        return [[(k, frozenset({n}))] for w in q.split() for name, (n, k) in self.NAMES.items() if re.fullmatch(rf"{name}(?:에|에서|동)?", w)], ""

    def total(self, rows, cols):
        return 1


class Live(dict):
    def get(self, k, d=None):
        return self[k]


def ask(q):
    live = Live({whatif.SHEET: DATA, rates.SHEET: {"달": {"주택담보대출": {"202611": 4.96}}}})
    return whatif.reply(q, SimpleNamespace(town=Town(), live=live, money={"nation": {}}))


class Same(unittest.TestCase):
    CASES = [{"방법": w, "값": p, "월세": 7e5, "내돈": o, "금리": r, "기간": y, "갚기": b} for w in ("사기", "전세", "월세") for p, o in ((7.325e8, 3.6625e8), (5e8, 0), (3e8, 4e8)) for r in (0, 2.39, 4.96) for y in (1, 20, 30) for b in ("같은 돈", "원금", "이자만")]

    @unittest.skipUnless(shutil.which("node"), "node가 없음")
    def test_screen_and_answer(self):
        """화면의 셈이 파이썬의 셈과 원 단위까지 같다"""
        js = ("const S=require(process.argv[1]),c=JSON.parse(require('fs').readFileSync(0));"
              "console.log(JSON.stringify(c.map(s=>{const m=S.month({way:s.방법,price:s.값,rent:s.월세,own:s.내돈,rate:s.금리,years:s.기간,pay:s.갚기});return [m.loan,m.spare,m.parts.이자,m.parts.원금,m.parts.월세,m.total,m.last,m.interest,S.won(m.total)]})))")
        got = json.loads(subprocess.run(["node", "-e", js, str(ROOT / "site/sum.js")], input=json.dumps(self.CASES), capture_output=True, text=True, check=True).stdout)
        for s, g in zip(self.CASES, got):
            m = whatif.month(s)
            for a, b in zip(g, [m[k] for k in ("빌림", "남음", "이자", "원금", "월세", "모두", "끝", "이자 모두")]):
                self.assertAlmostEqual(a, b, delta=.01, msg=s)
            self.assertEqual(g[-1], whatif.won(m["모두"]))

    @unittest.skipUnless(shutil.which("node"), "node가 없음")
    def test_written_money(self):
        said = {"7억 3천": 7.3e8, "7.3억": 7.3e8, "5000만 원": 5e7, "73250": 7.325e8, "7억 3,250만 원": 7.325e8, "3백": 3e6, "백만": None, "": None}
        out = subprocess.run(["node", "-e", "const S=require(process.argv[1]);console.log(JSON.stringify(JSON.parse(process.argv[2]).map(S.read)))", str(ROOT / "site/sum.js"), json.dumps(list(said))], capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), list(said.values()))

    def test_loan(self):
        m = whatif.month({"방법": "사기", "값": 5e8, "월세": None, "내돈": 2e8, "금리": 4.96, "기간": 30, "갚기": "같은 돈"})
        self.assertAlmostEqual(m["모두"], loan.each_month(3e8, 4.96, 360))
        self.assertAlmostEqual(m["원금"] + m["이자"], m["모두"])


class Said(unittest.TestCase):
    def test_town(self):
        r = ask("만약에 송도 대신 부평에 살면?")
        self.assertIn("송도동 대신 부평구에서 84㎡ 안팎 아파트를 사면 한 달에 163만 원 덜 냅니다.", r["답"])
        self.assertIn("응급실이 1.9km 더 가깝", r["답"])
        self.assertEqual(r["만약에"], "지금.동네=인천 연수구 송도동&만약에.동네=인천 부평구")
        for q in ("송도에서 부평으로 이사하면?", "송도 말고 부평에 살면 어때?"):
            self.assertEqual(ask(q)["만약에"], r["만약에"], q)

    def test_no_price(self):
        r = ask("송도 대신 여수에 살면?")
        self.assertIn("집값 자료가 없습니다", r["답"])
        self.assertIn("월세로 살 때 한 달에 25만 원 덜 냅니다", r["답"])

    def test_rate(self):
        self.assertIn("1억 원을 빌렸다면 금리가 1%p 오를 때", ask("금리가 1%p 오르면?")["답"])
        self.assertIn("한 달에 196만 원에서 219만 원으로 늘어납니다", ask("송도 아파트 살 때 금리가 1%p 오르면?")["답"])
        self.assertIn("한 달에 143만 원에서 161만 원", ask("금리 4%에서 5%로 오르면 3억 기준 얼마 더 내?")["답"])

    def test_term_and_amount(self):
        self.assertIn("이자는 1억 355만 원 적습니다", ask("3억 빌리면 30년 말고 20년에 갚으면 얼마 차이나?")["답"])
        self.assertIn("한 달에 54만 원 더 냅니다", ask("3억 대신 4억 빌리면?")["답"])

    def test_way_and_size(self):
        self.assertIn("전세 대신 사면 한 달에 175만 원 더 냅니다", ask("송도에서 전세 대신 집 사면?")["답"])
        self.assertIn("한 달에 26만 원 덜 냅니다", ask("송도에서 84㎡ 대신 59㎡ 사면?")["답"])
        r = ask("전세 대신 사면 한 달에 얼마 더 내?")  # 동네를 말하지 않으면 인천의 값으로 보여 주고 그렇다고 밝힌다
        self.assertIn("지역 이름이 없어 인천으로 답합니다. 인천에서 전세 대신 사면", r["답"])
        self.assertIn("전세 대신 월세로 살면", ask("송도에서 전세랑 월세 중에 뭐가 나아?")["답"])
        self.assertIn("45만 원은 빌린 돈이 줄어드는 원금", ask("송도에서 전세 대신 집 사면?")["답"])  # 화면의 원금과 같다

    def test_no_forecast(self):
        r = ask("집값이 10% 떨어지면?")
        self.assertIn("집값이 실제로 그렇게 될지는 예상하지 않습니다", r["답"])

    def test_share(self):
        self.assertIn("소득 300만 원의 65%", ask("월급 300인데 송도 살면 월급의 몇 퍼센트 나가?")["답"])

    def test_others_pass(self):
        for q in ("금리 오르면 집값 떨어져?", "금리 오르면 주가는?", "송도 대신 어디 살면 좋아?", "전세 월세 싼 동네는?", "월세 말고 전세 얼마야?", "전세보다 사는 게 나아?", "버스 대신 지하철 타면?", "석탄 대신 태양광 쓰면?", "내일 비 오면?", "금리 요즘 어때?", "송도 아파트 얼마야?"):
            self.assertIsNone(ask(q), q)


class Made(unittest.TestCase):
    def test_few_trades(self):
        n = {"인천": {"구": [{"구": "서구", "거래": 12, "84㎡(만원)": 5}, {"구": "동구", "거래": 90, "84㎡(만원)": 30000, "전세 84㎡(만원)": 31000, "59㎡(만원)": 20000, "전세 59㎡(만원)": 15000}], "동": []}}
        self.assertEqual(prices(n, ("인천", "서구", ""), "시군구"), [None] * 4)
        self.assertEqual(prices(n, ("인천", "동구", ""), "시군구"), [None, None, 20000, 15000])

    def test_middle_is_by_people(self):
        d = pd.DataFrame({"인구": [10, 80, 10], "역": [50.0, 1.0, .1]})
        self.assertEqual(middle(d, "역"), 1.0)

    def test_monthly(self):
        s = {"시도": {"인천": {"모두": {"모두 작은": [9, 50, 500, 0, 0]}, "구": {}, "동": {}}}}
        self.assertEqual(monthly(s, ("인천", "", ""), "시도"), [50, 500, None, None])


class Screen(unittest.TestCase):
    def test_nothing_leaves(self):
        """적은 값은 이 기기 밖으로 나가지 않는다고 화면에 적었다"""
        code = read("site/whatif.js")
        self.assertEqual(len(re.findall(r"\bfetch\(", code)), 1)
        self.assertNotIn("localStorage", code)
        self.assertNotRegex(code, r"sendBeacon|XMLHttpRequest|WebSocket")
        self.assertIn("이 기기 밖으로 나가지 않고", read("site/whatif.html"))

    def test_same_words(self):
        """답이 만든 주소의 말을 화면이 모두 안다"""
        words = set(re.findall(r"([가-힣]+): \"", re.search(r"const WORD = \{(.*?)\}", read("site/whatif.js"))[1]))
        self.assertLessEqual({"동네", "방법", "크기", "값", "월세", "내돈", "빌림", "금리", "기간", "갚기", "소득"}, words)

    def test_built_before_ready(self):
        y = read(".github/workflows/collect-run.yml")
        self.assertLess(y.index("analyst.whatif --collected"), y.index("analyst.ask.ready --collected"))


if __name__ == "__main__":
    unittest.main()
