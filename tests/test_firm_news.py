"""회사 이름과 기사를 잇기(part5_money/articles.py)와 그 답(analyst/ask/firm_news.py). 제목은 지어냈거나 모양만 본떴다."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from analyst.ask import facts, firm_news
from analyst.ask.live import Files
from part5_money.articles import CALLED, add, alike, finder, notices, when

NAMES = ["삼성전자", "삼성전자우", "LG", "LG전자", "SK", "SK하이닉스", "현대차", "현대차증권", "대상", "레이", "한화", "한화에어로스페이스", "효성", "원"]


def seen(title, url="https://www.newspim.com/news/view/20261231000001", press="newspim.com", at="202612310800", said=None):
    return [at, press, title, url, said]


class 잇기(unittest.TestCase):
    def test_이름이_낱말로_들어_있을_때만_잇는다(self):
        f = finder(NAMES)
        for title, want in (("삼성전자, 새 휴대폰 공개", ["삼성전자"]), ("삼성전자·SK하이닉스 약세", ["삼성전자", "SK하이닉스"]), ("조현준 효성 회장 신년사", ["효성"]), ("한화에어로, 자주포 양산", []), ("SK하닉 배당금", []),
                            ("지성, 연기대상 대상 수상", []), ("대상, 김치 신제품 출시", ["대상"]), ("[신제품] 대상, 김치 출시", ["대상"]), ("2027 첫 곡 플레이리스트", []), ("코스피 4000원 시대", []),
                            ("현대차證 \"목표가 상향\"", []), ("현대차증권 \"삼성전자 목표가 상향\"", ["삼성전자"]), ("LG전자, CES서 'LG 온스파이어' 공개", ["LG전자"]), ("외인, 삼성전자우 담았다", ["삼성전자우"]), ("한화, 엔비디아 수주전 참여", ["한화"])):
            self.assertEqual(f(title), want, title)

    def test_기사가_부르는_이름은_상장된_이름으로_잇는다(self):
        f = finder([*NAMES, "LG씨엔에스", "SK텔레콤"], CALLED)
        for title, want in (("LG CNS, 전자결제 사업 맡는다", ["LG씨엔에스"]), ("SKT·LG, 함께 연구소", ["SK텔레콤", "LG"]), ("LG전자, 새 공장", ["LG전자"])):
            self.assertEqual(f(title), want, title)

    def test_경기와_인사_부고_기사는_뺀다(self):
        f = finder(NAMES)
        for title in ("한화, FA 투수 영입", "LG 3-0 완파한 KT", "[인사] 삼성전자", "[부고] 홍길동(현대차 부장)씨 별세", "한화 반등, 마운드 재건에 달렸다", "LG로 보낸다, 두 투수 맞바꾼 거래", "영화 속 '효성'이 현실로"):
            self.assertEqual(f(title), [], title)

    def test_같은_일을_다룬_기사는_하나만_두고_오래된_것은_버린다(self):
        self.assertTrue(alike("현대로템, 해병대용 K2 전차 3729억 규모 양산 계약", "현대로템, 해병대용 K2 전차 3729억원 규모 수주"))
        self.assertFalse(alike("삼성전자, 새 휴대폰 공개", "삼성전자, 내년 배당 늘린다"))
        f = finder(NAMES)
        old = {"삼성전자": [["2026-11-01", "뉴스핌", "오래된 삼성전자 기사", "https://a.kr/1"]], "SK": [["2026-12-20", "뉴스핌", "SK, 지난주의 기사", "https://a.kr/2"]]}
        got = add(old, [seen("삼성전자, 새 휴대폰을 공개했다"), seen("새 휴대폰을 공개한 삼성전자", "https://www.newspim.com/2"), seen("삼성전자, 새해 공장 증설", press="unknown.com")], f, "2026-12-01")
        self.assertEqual([x[2] for x in got["삼성전자"]], ["삼성전자, 새 휴대폰을 공개했다"])
        self.assertIn("SK", got)

    def test_날짜(self):
        self.assertEqual(when(seen("가", at="202612301600")), "2026-12-31")  # 세계시 16시는 다음 날 새벽 1시
        self.assertEqual(when(seen("가", said="202612292330")), "2026-12-30")
        self.assertIsNone(when(seen("가", "https://a.kr/news/2026/12/01/1")))  # 옛 기사가 늦게 잡힌 것

    def test_공시(self):
        def get(path, key, **ask):
            r = [{"corp_code": "1", "rcept_dt": "20261230", "rcept_no": "20261230000001", "report_nm": "단일판매ㆍ공급계약체결   "}, {"corp_code": "9", "rcept_dt": "20261230", "rcept_no": "2", "report_nm": "남의 것"}]
            return json.dumps({"status": "000", "list": r} if ask["pblntf_ty"] == "I" else {"status": "013"})
        self.assertEqual(notices("k", date(2026, 12, 1), date(2026, 12, 31), {"1": "삼성전자"}, get), {"삼성전자": [["2026-12-30", "단일판매ㆍ공급계약체결", "20261230000001"]]})


class 답(unittest.TestCase):
    def setUp(self):
        self.data = SimpleNamespace(live=Files())
        self.data.live.put(facts.STOCKS, json.dumps({"종목": {n: [] for n in NAMES}}))
        self.data.live.put(firm_news.SHEET, json.dumps({"출처": "GDELT", "기사": {"삼성전자": [["2026-12-31", "뉴스핌", "삼성전자, 새 휴대폰 공개", "https://a.kr/1"]]}, "공시": {"삼성전자": [["2026-12-30", "분기보고서", "123"]], "SK": [["2026-12-29", "주요사항보고서", "7"]]}}))

    def test_기사와_공시(self):
        r = firm_news.reply("삼성전자 뉴스 알려줘", self.data)
        self.assertIn("기사 1개와 공시 1건", r["답"])
        self.assertEqual(r["소식"]["공시"][0][2], firm_news.DART + "123")
        self.assertEqual(firm_news.reply("삼성전자우 공시 있어?", self.data)["소식"]["먼저"], "공시")
        self.assertIn("공시 1건입니다. 최근 30일 사이의 기사는 찾지 못했습니다", firm_news.reply("SK 소식 있어?", self.data)["답"])
        self.assertFalse(firm_news.reply("현대차 뉴스", self.data)["됨"])

    def test_있었던_일을_세어_적고_ai가_나눴다고_밝힌다(self):
        s = self.data.live.get(firm_news.SHEET)
        self.data.live.put(firm_news.SHEET, json.dumps(s | {"일": {"삼성전자": {"투자": 3, "소송과 제재": 1}}}))
        r = firm_news.reply("삼성전자 뉴스 알려줘", self.data)["답"]
        self.assertIn("찾은 일은 투자 3건, 소송과 제재 1건입니다. AI가", r)
        price = {"됨": True, "출처": "금융위원회 주식시세정보(한국거래소)"}
        self.assertEqual(firm_news.attach("삼성전자 주가 얼마야?", self.data, price)["소식"]["있었던 일"], "투자 3건, 소송과 제재 1건")

    def test_회사를_말하지_않았거나_소식을_묻지_않았으면_넘긴다(self):
        for q in ("오늘 뉴스 알려줘", "공시지가 알려줘", "삼성전자 주가 얼마야?"):
            self.assertIsNone(firm_news.reply(q, self.data), q)

    def test_주가_답에만_붙인다(self):
        price, weather = {"됨": True, "출처": "금융위원회 주식시세정보(한국거래소)"}, {"됨": True, "출처": "기상청"}
        self.assertIn("소식", firm_news.attach("삼성전자 주가 얼마야?", self.data, price))
        self.assertEqual(firm_news.attach("삼성전자 주가 얼마야?", self.data, weather), weather)
        self.assertEqual(firm_news.attach("삼성전자랑 SK 주가 비교", self.data, price), price)
        self.data.live.put(firm_news.SHEET, "")
        self.assertEqual(firm_news.attach("삼성전자 주가 얼마야?", self.data, price), price)


if __name__ == "__main__":
    unittest.main()
