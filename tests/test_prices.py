"""품목마다의 물가 답: 얼마나 올랐는지가 먼저이고, 다른 분야의 질문을 가로채지 않는지 본다."""

import json
import re
import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards
from analyst.ask import easy, prices
from tests.test_rates import months

TODAY = date(2026, 12, 30)
T, Y = months("201611"), [str(y) for y in range(1990, 2026)]
ITEMS = {  # 이름: (분류번호, 10년 전, 1년 전, 지금)
    "총지수": ("0", 80, 100, 103), "라면": ("B01A01109", 75, 100, 101.5), "쌀": ("A01A01101", 60, 100, 100.9), "사과": ("A03A01601", 60, 100, 84), "배추": ("A02A01701", 99, 100, 72), "무": ("A02A01708", 99, 100, 90), "달걀": ("A05A01405", 60, 100, 100.3),
    "전기료": ("C01D05101", 82, 100, 100), "도시가스": ("C01D05201", 70, 100, 100.4), "상수도료": ("C01D04101", 80, 100, 102.4), "시내버스료": ("E01G032010", 80, 100, 99.9), "도시철도료": ("E01G031020", 80, 100, 100), "외식": ("F01", 72, 100, 103), "김밥": ("F01K01127", 60, 100, 104.7),
    "커피(외식)": ("F01K01134", 90, 100, 100.1), "빵": ("B01A01115", 60, 100, 106.2), "자장면": ("F01K01118", 60, 100, 101.9), "사립대학교납입금": ("E01J031030", 95, 100, 102.8), "국공립대학교납입금": ("E01J031020", 100, 100, 100), "담배": ("B09B02101", 100, 100, 100), "배": ("A03A01602", 60, 100, 90)}


def sheet():
    out = {}
    for k, (c, old, was, now) in ITEMS.items():
        m = [old if t < "202001" else was if t <= "202511" else now for t in T]
        if k == "전기료":  # 7월과 8월에만 내려갔다가 돌아온다
            m = [v * .88 if t[4:] in ("07", "08") else v for t, v in zip(T, m)]
        out[k] = [c, m, [old / 2 if y < "2010" else old if y < "2020" else was for y in Y]]
    out["마라탕"] = ["F01K01122", [None if t < "202501" else 100 if t <= "202511" else 102.6 for t in T], [100 if y == "2025" else None for y in Y]]
    return {"판": ["202611", ""], "달": T, "해": Y, "값": out, "본 날": "2026-12-30"}


class PricesTest(unittest.TestCase):
    def ask(self, q):
        return prices.reply(q, SimpleNamespace(live={prices.SHEET: sheet()}, town=None), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("라면값 많이 올랐나", "2026년 11월 라면값은 1년 전보다 1.5% 올랐습니다. 같은 기간 전체 물가는 3.0% 올라, 라면값이 덜 오른 편입니다."), ("작년보다 전기 요금 오른 거야?", "2026년 11월 전기 요금은 1년 전과 같습니다. 같은 기간 전체 물가는 3.0% 올랐습니다."),
                        ("짜장면값 20년 전보다 얼마나 올랐어?", "2025년 짜장면값은 20년 전보다 233.3% 올랐습니다."), ("10년 전보다 외식비 얼마나 올랐어?", "2026년 11월 외식비는 10년 전보다 43.1% 올랐습니다."), ("2020년보다 라면값 얼마나 올랐어?", "2026년 11월 라면값은 2020년 평균보다 1.5% 올랐습니다."),
                        ("커피값이랑 빵값 중에 뭐가 더 많이 올랐어?", "2026년 11월 물가에서 1년 전보다 빵값이 더 많이 올랐습니다. 빵값은 +6.2%, 카페 커피값은 +0.1%입니다."), ("공공요금 얼마나 올랐어?", "2026년 11월 물가에서 1년 전보다 수도 요금은 2.4%, 도시가스 요금은 0.4% 올랐습니다. 전기 요금, 지하철 요금은 그대로입니다. 시내버스 요금은 0.1% 내렸습니다."),
                        ("요즘 제일 많이 오른 먹거리는?", "2026년 11월 물가에서 1년 전보다 가장 많이 오른 먹거리는 빵값으로, 6.2% 올랐습니다."), ("제일 많이 내린 과일은?", "제일"), ("등록금 올랐어?", "2026년 11월 물가에서 1년 전보다 사립대 등록금이 올랐습니다."), ("배값 올랐어?", "2026년 11월 배값은 1년 전보다 10.0% 내렸습니다.")):
            got = self.ask(q)
            if said == "제일":  # 과일이 둘뿐이라 줄 세우지 않는다
                self.assertFalse(got["됨"])
                continue
            self.assertTrue(got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
            self.assertIn("KOSIS", got["메모"][-1])

    def test_when_it_went_up(self):
        self.assertTrue(self.ask("담배값 언제 올랐어?")["답"].startswith("2016년 11월부터 보면 담뱃값이 한 달 사이 1% 넘게 오른 때는 없습니다."))
        got = self.ask("전기 요금 언제 올랐어?")["답"]  # 여름마다 내렸다가 돌아오는 9월을 오른 때라고 하지 않는다
        self.assertTrue(got.startswith("전기 요금이 한 달 사이 1% 넘게 오른 가장 최근 때는 2020년 1월로, 22.0% 올랐습니다."), got)

    def test_what_is_missing_is_said_first(self):
        for q, said in (("라면 한 봉지 얼마야?", "몇 원인지는 자료에 없어"), ("서울 김밥 가격 올랐어?", "시도마다의 값은"), ("계란값 내년에 오를까?", "앞날의 물가는 예상하지 않아"), ("사과값 왜 이렇게 비싸?", "왜 그런지는"), ("마라탕값 5년 전보다 올랐어?", "마라탕값은 2025년부터 조사한 품목이라")):
            got = self.ask(q)["답"]
            self.assertTrue(got.startswith(said), f"{q}: {got}")
            self.assertTrue(easy.NOTICE.search(got.split(". ")[0] + "."), q)  # 화면이 알림으로 가른다

    def test_words_inside_other_words(self):
        """「돈가스값」을 가스 요금으로, 「소금값」을 금값으로 읽던 것."""
        at = {k: ("AAAA", [], []) for k in ("돈가스", "도시가스", "소금")}
        for q, k in (("돈가스값 올랐어?", "돈가스"), ("가스값 올랐어?", "도시가스"), ("도시가스 요금 올랐어?", "도시가스"), ("소금값 올랐어?", "소금")):
            self.assertEqual([a for a, _ in prices.named(q, at)], [k], q)
        self.assertIsNone(re.search(prices.NOT, "소금값 올랐어?"))
        self.assertTrue(re.search(prices.NOT, "금값 올랐어?"))

    def test_other_fields_keep_their_questions(self):
        for q in ("물가 작년보다 얼마나 올랐어?", "휘발유값 올랐어?", "부평에 치킨집 몇 개야?", "전기요금 얼마야?", "내일 전기 요금 싸?", "전기요금 왜 이렇게 많이 나와?", "가스비 많이 나오겠네", "수원 주차 요금 얼마야?", "인하대 등록금 얼마야?", "인천 집값 올랐어?", "월급 많이 올랐어?", "금값 올랐어?",
                  "배 타고 갈 수 있어?", "감이 안 와 얼마야", "커피 가게 많은 동네는?", "제일 많이 오른 회사는?", "요즘 제일 많이 오른 동네는?", "배추 도매가격 얼마야?", "내일 비 와?", "라면"):
            self.assertIsNone(self.ask(q), q)

    def test_card_uses_the_same_numbers(self):
        c = cards.goods(sheet())
        self.assertEqual([c["때"], c["값"][0], c["먹거리"][0]], ["2026년 11월", ["라면값", 1.5, 35.3], ["빵값", 6.2]])
        self.assertLess(c["내린"][0][1], c["내린"][-1][1])
        json.dumps(c, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
