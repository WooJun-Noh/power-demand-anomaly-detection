"""나라마다의 정책금리 · 은행이 아닌 곳의 금리 · 시도마다의 물가 · 공휴일 답. 물은 곳의 값인지, 언제까지의 값인지 밝히는지 본다."""

import copy
import json
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

from analyst import cards
from analyst.ask import days, policy, prices, prices_towns, rates
from facts import stats
from tests.test_prices import ITEMS
from tests.test_prices import sheet as goods
from tests.test_rates import months
from tests.test_rates import sheet as bank

TODAY = date(2026, 12, 30)


def sheet(lately=True):
    d = bank()
    T = months("201501")
    d["달"] |= {"저축은행 정기예금": {t: 4.1 if t > "202511" else 2.7 for t in T}, "저축은행 가계대출": dict.fromkeys(T, 13.0), "저축은행 신용대출": dict.fromkeys(T, 14.0), "새마을금고 정기예탁금": dict.fromkeys(T, 3.8), "새마을금고 대출": dict.fromkeys(T, 5.1)}
    d["나라"] = {"한국": {"끝": "202611", "바뀐 때": [["2000-01", 4.75], ["2022-11", 3.25], ["2025-05", 2.5], ["2026-11", 3.25]]}, "미국": {"끝": "202611", "바뀐 때": [["2000-01", 5.5], ["2008-12", .125], ["2022-12", 4.375], ["2026-09", 3.875]]},
                "일본": {"끝": "202611", "바뀐 때": [["2000-08", .25], ["2026-09", 1.25]]}, "튀르키예": {"끝": "202611", "바뀐 때": [["2002-02", 57.0], ["2026-10", 36.0]]}, "인도": {"끝": "202609", "바뀐 때": [["2000-01", 8.0], ["2025-12", 5.25]]},
                "유로 지역": {"끝": "202611", "바뀐 때": [["2000-01", 3.0], ["2026-09", 2.5]]}, "스위스": {"끝": "202611", "바뀐 때": [["2000-01", 1.75], ["2025-06", 0.0]]}}
    if lately:
        d["나라"]["미국"]["요즘"] = {"날": "2026-12-28", "값": 4.25, "바뀐 날": "2026-12-10"}
    return d


def towns():
    W = list(stats.TOWNS.values())
    row = lambda k, n: [round(k + n / 10, 1) for n in range(17)]  # noqa: E731
    taxi = [[13.6 if w == "대전" else 0.0 for w in W], row(20, 1), row(40, 1)]
    return {"판": ["202611", ""], "시도": W, "달": months("201611"), "총지수": {w: [100 + n / 10 for n in range(121)] for w in W}, "값": {k: [row(2, 0), row(15, 0), row(24, 0)] for k in ITEMS} | {"택시료": taxi}}


class PolicyTest(unittest.TestCase):
    def ask(self, q, d=None):
        return rates.reply(q, SimpleNamespace(live={rates.SHEET: d or sheet()}, town=None), TODAY)

    def test_the_rate_of_a_country(self):
        for q, said in (("일본 금리 몇이야", "2026년 11월 말 일본의 정책금리는 1.25%입니다. 2026년 9월에 0.25%에서 1.00%p 올랐습니다."), ("미국 기준금리 지금 몇 프로야", "2026년 12월 미국의 정책금리는 4.00~4.25%입니다. 2026년 12월에 3.75~4.00%에서 0.25%p 올랐습니다."),
                        ("2022년 미국 금리", "2022년 12월 말 미국의 정책금리는 4.25~4.50%였습니다."), ("미국 금리 언제 내렸어", "미국이 정책금리를 마지막으로 내린 때는 2026년 9월입니다."), ("독일 금리", "독일은 유로를 함께 쓰는 나라라 유로 지역의 금리로 답합니다. 2026년 11월 말 유로 지역의"),
                        ("미국 주택담보대출 금리", "다른 나라의 대출이나 예금, 국채 금리는 자료에 없어"), ("미국 금리 올해 몇 번 올렸어", "미국은 2026년에 정책금리를 1번 올리고(12월) 1번 내렸습니다(9월)."), ("엔화 금리", "2026년 11월 말 일본의"), ("금리 제일 높은 나라", "7곳 가운데 정책금리가 가장 높은 곳은 튀르키예(36.00%)입니다."), ("금리 가장 낮은 나라 어디야", "7곳 가운데 정책금리가 가장 낮은 곳은 스위스(0.00%)입니다.")):
            got = self.ask(q)
            self.assertTrue(got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")
        self.assertFalse(self.ask("베트남 금리")["됨"])
        self.assertIn("인도는 그보다 앞의 값", self.ask("금리 제일 높은 나라")["답"])

    def test_two_countries(self):
        for q in ("한미 금리차 얼마나 나", "우리나라 금리 미국보다 낮아?", "한국이랑 미국 금리 차이는?"):
            got = self.ask(q)["답"]
            self.assertTrue(got.startswith("2026년 12월 기준으로 미국의 정책금리가 한국보다 1.00%p 높습니다. 미국은 4.00~4.25%, 한국은 3.25%입니다."), f"{q}: {got}")  # 뉴스처럼 윗값끼리
            self.assertNotIn("아직 들어 있지 않습니다", got)  # 둘 다 이번 달 값이다
        got = self.ask("미국이랑 일본 금리 비교")["답"]
        self.assertTrue(got.startswith("2026년 11월 말 기준으로 미국의 정책금리가 일본보다 2.75%p 높습니다."), got)
        self.assertIn("그 뒤 2026년 12월에 미국이 4.00~4.25%로 올려, 일본의 금리가 그대로라면 차이는 3.00%p입니다.", got)
        self.assertIn("그 뒤에 바뀌었다면 아직 들어 있지 않습니다", self.ask("한미 금리차", sheet(False))["답"])

    def test_places_that_are_not_banks(self):
        for q, said in (("저축은행 금리 얼마야", "2026년 11월 저축은행 정기예금 금리는 평균 4.10%입니다."), ("저축은행 예금 이자가 은행보다 높아?", "2026년 11월 저축은행 정기예금이 은행 정기예금(1년)보다 0.30%p 높습니다."), ("저축은행 신용대출 금리", "2026년 11월 저축은행 신용대출 금리는 평균 14.00%입니다."),
                        ("새마을금고 대출 금리", "2026년 11월 새마을금고 대출 금리는 평균 5.10%입니다."), ("저축은행 적금 금리", "은행이 아닌 곳의 적금 금리는 자료에 없어"), ("저축은행에 1억 넣으면 이자 얼마야", "1억 원을 2026년 11월 저축은행 정기예금 금리 평균(4.10%)으로 1년 맡기면 이자는 410만 원쯤입니다."),
                        ("은행에 돈 넣는 거랑 저축은행에 넣는 거랑 이자 차이", "2026년 11월 저축은행 정기예금이 은행"), ("새마을금고 이자 몇 프로 줘", "2026년 11월 새마을금고 정기예탁금 금리는"), ("기준금리 올해 몇 번 올렸어", "한국은행은 2026년에 기준금리를 2번 올렸습니다(8월, 11월). 2.50%에서 3.25%가 됐습니다."), ("한국은행 다음 금리 결정 언제야", "금리를 다음에 언제 정하는지는 자료에 없어"), ("카드론 금리", "그곳의 금리는 자료에 없어 은행 평균으로 답합니다. 2026년 11월 은행 신용대출")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")

    def test_lately_is_left_out_when_it_fails(self):
        fed = {"refRates": [{"effectiveDate": "2026-12-09", "targetRateTo": 4.0}, {"effectiveDate": "2026-12-10", "targetRateTo": 4.25}, {"effectiveDate": "2026-12-28", "targetRateTo": 4.25}]}
        ecb = {"structure": {"dimensions": {"observation": [{"values": [{"id": "2026-12-28"}, {"id": "2026-12-29"}]}]}}, "dataSets": [{"series": {"0:0": {"observations": {"0": [2.5], "1": [2.5]}}}}]}
        self.assertEqual(stats.lately(lambda u: fed if u == stats.FED else ecb), {"미국": {"날": "2026-12-28", "값": 4.25, "바뀐 날": "2026-12-10"}, "유로 지역": {"날": "2026-12-29", "값": 2.5, "바뀐 날": ""}})
        with mock.patch("builtins.print"):
            self.assertEqual(stats.lately(mock.Mock(side_effect=OSError)), {})

    def test_cards(self):
        c = cards.nations(sheet())
        self.assertEqual([c["미국"], c["미국 때"], c["한국"], c["차이"], c["표"][0], len(c["흐름"])], ["4.00~4.25%", "2026-12-28", 3.25, 1.0, ["튀르키예", "36.00%", "57.00%"], 121])
        self.assertEqual(cards.loans(sheet())["다른 곳"][0], ["저축은행 정기예금", 4.1, 4.1, 2.7])
        self.assertEqual(cards.loans(bank())["다른 곳"], [])
        r = cards.regions(towns())
        self.assertEqual([r["때"], r["시도"][0][:2], len(r["시도"])], ["2026년 11월", ["제주", 3.6], 17])
        json.dumps([c, r], allow_nan=False)


class TownsTest(unittest.TestCase):
    def ask(self, q, d=None):
        g = copy.deepcopy(goods())
        g["값"]["택시료"] = ["E01G032020", g["값"]["라면"][1], g["값"]["라면"][2]]
        return prices.reply(q, SimpleNamespace(live={prices.SHEET: g, prices_towns.SHEET: d or towns()}, town=None), TODAY)

    def test_the_place_that_was_asked(self):
        for q, said in (("부산 라면값 올랐어?", "2026년 11월 부산의 라면값은 1년 전보다 2.1% 올랐습니다."), ("광주 물가 상승률", "2026년 11월 광주의 소비자물가는 1년 전보다 2.4% 올랐습니다."), ("서울이랑 부산 중에 어디가 물가 더 많이 올랐어", "2026년 11월 소비자물가는 1년 전보다 부산이 조금 더 많이 올랐습니다. 부산 +2.1%, 서울 +2.0%"),
                        ("물가 제일 많이 오른 지역", "1년 사이 소비자물가가 가장 많이 오른 시도는 제주입니다."), ("물가 제일 적게 오른 도시 어디야", "1년 사이 소비자물가가 가장 적게 오른 시도는 서울입니다."), ("택시비 어디가 제일 많이 올랐어", "1년 사이 택시 요금이 가장 많이 오른 시도는 대전입니다. 2026년 11월에 1년 전보다 13.6% 올랐습니다. 16곳은 그대로입니다."),
                        ("10년 동안 물가 가장 많이 오른 시도", "10년 사이 소비자물가가 가장 많이 오른 시도는 제주입니다."), ("서울이 부산보다 물가 비싸?", "어느 곳의 물가가 더 비싼지는 자료로 알 수 없어"), ("부산에서 제일 많이 오른 먹거리", "2026년 11월 부산에서 1년 전보다 가장 많이 오른 먹거리는"),
                        ("서울 라면값 2020년보다 얼마나 올랐어", "시도마다의 값은 1년, 5년, 10년 전과 비교한 것만 있어 전국 값으로")):
            got = self.ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertTrue(got["답"].startswith(said), f"{q}: {got['답']}")

    def test_the_whole_country_is_left_to_others(self):
        self.assertIsNone(self.ask("물가 작년보다 얼마나 올랐어?"))
        self.assertTrue(self.ask("라면값 많이 올랐나")["답"].startswith("2026년 11월 라면값은"))


class DaysTest(unittest.TestCase):
    def test_holidays(self):
        for q, said in (("설날 언제야", "2027년 설날은 2월 7일(일)입니다. 오늘부터 39일 남았습니다. 연휴는 2월 6일(토)부터 2월 8일(월)까지이고, 2월 9일(화)은 대체공휴일입니다."), ("작년 추석 언제였어?", "2025년 추석은 10월 6일(월)이었습니다."), ("다음 공휴일 언제야?", "다음 공휴일은 2027년 1월 1일(금) 새해 첫날입니다."),
                        ("오늘 무슨 요일이야?", "오늘은 2026년 12월 30일(수)입니다."), ("추석까지 며칠 남았어?", "2027년 추석은 9월 15일(수)입니다."), ("다음달 설 연휴 며칠부터야", "2027년 설날은"), ("내년에 쉬는 날 며칠이나 돼", "2027년에 토요일과"), ("2월에 쉬는 날 며칠이야", "2027년 2월에 토요일과 일요일이 아닌 공휴일은 2일입니다."), ("다음 달 공휴일 언제야", "2027년 1월에"), ("4월 공휴일 언제야", "2027년 4월에는 공휴일이 없습니다."), ("내년 공휴일 알려줘", "2027년에 토요일과 일요일이 아닌 공휴일은")):
            got = days.reply(q, TODAY)
            self.assertTrue(got and got["답"].startswith(said), f"{q}: {got and got['답']}")
            self.assertFalse(got["메모"][0].endswith("."), q)  # 화면이 마침표를 붙여 이어 쓴다
        for q in ("설날에 전기 얼마나 써?", "추석 연휴 때 전기 얼마나 썼지", "오늘 전기 얼마나 쓰고 있어?", "크리스마스에 눈 와?", "공휴일에 전기 덜 써?", "내일 며칠 만에 추워져?", "내일 추워?"):
            self.assertIsNone(days.reply(q, TODAY), q)


if __name__ == "__main__":
    unittest.main()
