"""자료 출처(site/sources.html): 화면 아래에 늘어놓지 않고 한 곳에 모으되, 밝혀야 할 출처가 빠지지 않는지."""
import re
import unittest

from tests.test_settings import PAGES, ROOT

read = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
MUST = """한국전력거래소 기상청 국토교통부 금융위원회 한국거래소 금융감독원 지방재정365 행정안전부 소상공인시장진흥공단 국민연금공단 서울특별시 SKT KT 한국환경공단 한국교통안전공단
한국지역정보개발원 인천국제공항공사 에어코리아 오피넷 한국농수산식품유통공사 축산물품질평가원 한국부동산원 한국수출입은행 한국은행 연방준비은행 유럽중앙은행 국립환경과학원 국가데이터처
KOSIS 최저임금위원회 국립중앙의료원 경찰청 질병관리청 대학알리미 지적기본통계 유럽중기예보센터 해양대기청 국가철도공단 한국교육시설안전원 건강보험심사평가원 SGIS 공공누리 vuski/admdongkor 82chart""".split()


class Sources(unittest.TestCase):
    def test_nothing_is_lost(self):
        """지도의 경계(공공누리, CC BY 4.0)와 유럽 예보(CC BY 4.0)는 출처를 밝히는 것이 쓰는 조건이다"""
        page = read("site/sources.html")
        self.assertEqual([m for m in MUST if m not in page], [])
        self.assertEqual(page.count("CC BY 4.0"), 2)

    def test_one_line_below(self):
        """화면 아래에는 링크 한 줄만 둔다(우준 12/30)"""
        for page in PAGES:
            if page not in ("site/settings.html", "site/sources.html", "site/updates.html"):
                up = "site/" if page == "index.html" else ""
                self.assertIn(f'<footer class="from"><a href="{up}sources.html">자료 출처</a>', read(page), page)
        self.assertIn('href="sources.html"', read("site/settings.html"))

    def test_dates_have_their_row(self):
        """이름이 어긋나면 그 자료의 날짜만 말없이 빈다"""
        rows = re.findall(r"<li><span>([^<]+)<small>", read("site/sources.html"))
        self.assertEqual(len(rows), len(set(rows)))
        self.assertEqual(set(re.findall(r'^  "([^"]+)": d =>', read("site/sources.js"), re.M)) - set(rows), set())


if __name__ == "__main__":
    unittest.main()
