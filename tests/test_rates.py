"""금리(한국은행) 답: 결론이 먼저이고, 없는 것은 없다고 밝히는지 본다."""

import json
import unittest
from datetime import date
from types import SimpleNamespace

from analyst import cards, stage
from analyst.ask import rates
from facts import stats

TODAY = date(2026, 12, 30)


def months(first, last="202611"):
    out, t = [], first
    while t <= last:
        out.append(t)
        t = rates.back(t, -1)
    return out


def sheet():
    """지어낸 표. 2025년 11월까지 4%, 그 뒤 달마다 조금씩 올라 2026년 11월에 5%."""
    T = months("201501")
    up = lambda now, was: {t: was if t <= "202511" else round(was + (now - was) * (months("202511").index(t)) / 12, 2) for t in T}  # noqa: E731
    d = {k: up(5.0, 4.0) for k in stats.RATES} | {"가계대출": up(5.1, 4.3), "신용대출": up(6.4, 5.4), "전세자금대출": up(4.7, 3.9), "정기예금": up(3.8, 2.8), "적금": up(3.6, 2.8), "고정형 주택담보대출": up(5.0, 4.1), "변동형 주택담보대출": up(4.9, 4.2)}
    bond = {"날": {"2026-12-28": 3.5, "2026-12-29": 3.51}, "달": dict.fromkeys(T, 2.95) | {"202612": 3.51}}
    return {"달": d, "기준금리": [["2015-01-02", 2.0], ["2025-05-29", 2.5], ["2026-08-27", 3.0], ["2026-11-26", 3.25]], "기준금리 본 날": "20261227", "시장": dict.fromkeys(stats.MARKET, bond), "본 날": "2026-12-30"}


class RatesTest(unittest.TestCase):
    def ask(self, q, d=None):
        return rates.reply(q, SimpleNamespace(live={rates.SHEET: sheet() if d is None else d}, town=None), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("대출 금리 요즘 몇 퍼센트야?", "2026년 11월 은행 가계대출 금리는 평균 5.10%입니다. "), ("주담대 금리 올랐어?", "2026년 11월 은행 주택담보대출 금리는 평균 5.00%로, 1년 전(4.00%)보다 1.00%p 올랐습니다."),
                        ("기준금리 얼마야?", "한국은행 기준금리는 3.25%입니다. 2026-11-26에 3.00%에서 0.25%p 올랐습니다. 2025-05-29부터 3번 잇달아 올라"), ("기준금리 언제 올랐어?", "기준금리를 마지막으로 올린 날은 2026-11-26입니다."),
                        ("고정금리랑 변동금리 뭐가 더 낮아?", "2026년 11월 주택담보대출은 고정형이 변동형보다 0.10%p 높습니다."), ("예금이랑 적금 금리 비교", "2026년 11월 정기예금(1년)이 정기적금보다 0.20%p 높습니다."),
                        ("마이너스 통장 이자 몇 프로야?", "2026년 11월 은행 신용대출 금리는 평균 6.40%입니다."), ("2024년 대출 금리는?", "2024년 은행 가계대출 금리는 평균 4.30%였습니다."), ("국고채 3년 금리", "2026-12-29 국고채 3년 금리는 3.51%입니다."),
                        ("작년 기준금리는?", "2025년 12월 말 기준금리는 2.50%였습니다. 지금은 3.25%로, 그때보다 0.75%p 올랐습니다. 그해에는 5월 29일에 2.50%로 바뀌었습니다.")):
            got = self.ask(q)
            self.assertTrue(got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
            self.assertIn("한국은행", got["메모"][0])

    def test_interest_on_a_loan(self):
        got = self.ask("3억 빌리면 한 달 이자 얼마야?")["답"]
        self.assertTrue(got.startswith("3억 원을 2026년 11월 은행 주택담보대출 금리 평균(5.00%)으로 빌리면 이자는 한 달에 125만 원쯤입니다."), got)
        self.assertIn("한 달에 161만 원쯤", got)  # 3억, 연 5%, 360번 = 1,610,465원
        self.assertIn("2억 원을 연 4.5%로 빌리면 이자는 한 달에 75만 원쯤", self.ask("연 4.5%로 2억 30년 대출하면 원리금 얼마야")["답"])  # 「2억 30년」을 2억 30만 원으로 읽던 것
        self.assertNotIn("원리금균등", self.ask("신용대출 3000만원 이자 한 달 얼마")["답"])
        self.assertIn("이자는 380만 원쯤입니다. 이자의 15.4%를 세금으로 떼면 321만 원쯤", self.ask("예금 1억 넣으면 이자 얼마야")["답"])
        self.assertIn("가계대출 금리는 평균", self.ask("연봉 5천 대출 이자")["답"])

    def test_what_is_missing_is_said_first(self):
        for q, said in (("코픽스 금리", "코픽스는 자료에 없어 변동형"), ("카카오뱅크 대출 금리 얼마야?", "은행마다의 금리는 자료에 없어"), ("저축은행 예금 금리", "은행이 아닌 곳의 금리는"), ("디딤돌 대출 금리", "나라가 정해 두는 정책 상품"),
                        ("내년에 금리 내릴까?", "앞날의 금리는 예상하지 않아"), ("금리 왜 올랐어?", "왜 그런지는 이 자료로 알 수 없어"), ("12월 대출 금리 얼마야?", "12월 값은 아직 나오지 않아 가장 최근인 2026년 11월")):
            got = self.ask(q)["답"]
            self.assertTrue(got.startswith(said) and ("답합니다. " in got), f"{q}: {got}")
        self.assertIn("정기예금", self.ask("금리 높은 은행 어디야?")["답"])
        for q in ("미국 기준금리 얼마야?", "금리가 오르면 집값이 떨어져?"):
            self.assertFalse(self.ask(q)["됨"], q)
        self.assertFalse(self.ask("대출 금리 얼마야?", {})["됨"])

    def test_other_fields_keep_their_questions(self):
        for q in ("3억으로 살 수 있는 아파트", "도서관 대출 많은 책", "월세 전환 이자율", "대출 한도 얼마야?", "인천 전세 얼마야?", "전기 도매가격 얼마야?"):
            self.assertIsNone(self.ask(q), q)

    def test_changes_keep_only_the_days_it_moved(self):
        self.assertEqual(stats.changes({"20260101": 2.5, "20260102": 2.5, "20260103": 2.75}), [["2026-01-01", 2.5], ["2026-01-03", 2.75]])

    def test_cards_and_picture_use_the_same_numbers(self):
        c = cards.loans(sheet())
        self.assertEqual([c["때"], c["대출"][0], c["기준"][0], c["이자"][0][1]], ["2026년 11월", ["가계대출", 5.1, rates.monthly(sheet(), "가계대출")["202610"], 4.3], ["2026-11-26", 3.25, .25], 416667])
        s = stage.loans(sheet())
        self.assertEqual([len(s["때"]), [n for n, _ in s["값"]]], [len(s["값"][0][1]), ["주택담보대출", "정기예금(1년)", "기준금리"]])
        json.dumps([c, s], allow_nan=False)


if __name__ == "__main__":
    unittest.main()
