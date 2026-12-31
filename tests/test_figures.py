"""나라의 통계(KOSIS 지표): 받는 것과 답하는 것."""

import json
import re
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from analyst import cards, stage
from analyst.ask import figures
from facts import figures as fetch

TODAY = date(2026, 12, 29)
SIDES = ("서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주")


def months(first, last):
    return [f"{y}{m:02d}" for y in range(first, last + 1) for m in range(1, 13) if (y, m) <= (2026, 11)]


def sheet():
    """값을 알아보기 쉽게 지어낸 표."""
    T, Y = months(2014, 2026), [str(y) for y in range(2016, 2026)]
    row = lambda unit, kind, whole, side=None: {"단위": unit, "전국": whole, "때": kind} | ({"시도": side} if side else {})  # noqa: E731
    jobs = dict.fromkeys(T, 3.0) | {"202511": 2.2, "202611": 2.0}
    price = {t: 100 + 2 * (int(t[:4]) - 2014) for t in T}
    d = {"실업률": row("%", "월", jobs, {k: {"202611": 2.7 if k in ("서울", "경북") else 1 + n / 20} for n, k in enumerate(SIDES)}), "청년 실업률": row("%", "월", dict.fromkeys(T, 5.0)),
         "소비자물가": row("지수", "월", price), "생활물가": row("지수", "월", price), "교통사고 사망자": row("명", "년", dict(zip(Y, (4292, 4185, 3781, 3349, 3081, 2916, 2735, 2551, 2521, 2549))), {k: {"2025": 100 + n} for n, k in enumerate(SIDES)}),
         "1인가구 비율": row("%", "년", dict(zip(Y, range(27, 37))), {k: {"2024": 30, "2025": 30 + n} for n, k in enumerate(SIDES)}), "1인가구": row("가구", "년", dict.fromkeys(Y, 8_000_000), {k: {"2025": 100_000 + n} for n, k in enumerate(SIDES)}),
         "전력판매": row("GWh", "년", {"2024": 100, "2025": 100}), "산업용 전력": row("GWh", "년", {"2024": 50, "2025": 51}), "상업용 전력": row("GWh", "년", {"2024": 26, "2025": 25}), "주택용 전력": row("GWh", "년", {"2024": 24, "2025": 24})}
    for n, k in enumerate(("월급", "정규직 월급", "비정규직 월급")):
        d[k] = row("만원", "월", {f"{y}08": [300, 400, 200][n] + y - 2020 for y in range(2014, 2027)})
    return {"본 날": "2026-12-29", "지표": d}


class FiguresTest(unittest.TestCase):
    def ask(self, q):
        return figures.reply(q, SimpleNamespace(live={figures.SHEET: sheet()}, town=None), TODAY)

    def test_first_sentence_is_the_answer(self):
        for q, said in (("요즘 실업률 얼마야?", "2026년 11월 실업률은 2.0%입니다. 1년 전(2.2%)보다 0.2%p 내렸습니다"), ("물가 작년보다 얼마나 올랐어?", "소비자물가는 1년 전보다 1.6% 올랐습니다"), ("월급 평균 얼마야?", "2026년 8월 월급 평균은 306만 원입니다"),
                        ("교통사고 사망자가 줄었어?", "2025년 교통사고 사망자는 2,549명으로, 2024년(2,521명)보다 1.1% 늘었습니다"), ("실업률이 가장 높은 시도는?", "가장 높은 시도는 서울, 경북 2곳(2.7%)입니다"),
                        ("전기를 어디에 가장 많이 써?", "산업용으로 전체의 51.0%")):
            got = self.ask(q)
            self.assertTrue(got["됨"], q)
            self.assertIn(said, got["답"], q)
            self.assertIn("KOSIS", json.dumps(got, ensure_ascii=False), q)

    def test_the_month_that_was_asked(self):
        """「8월 물가」에 말없이 11월 값을, 「12월 실업률」에 한 해 전 12월 값을 답하던 것."""
        self.assertTrue(self.ask("8월 물가 얼마나 올랐어")["답"].startswith("2026년 8월 소비자물가는 1년 전보다"))
        self.assertTrue(self.ask("2025년 3월 물가")["답"].startswith("2025년 3월 소비자물가는"))
        for q in ("12월 물가 얼마나 올랐어", "이번 달 실업률"):
            self.assertTrue(self.ask(q)["답"].startswith("12월 값은 아직 나오지 않아 가장 최근인 2026년 11월 값으로 답합니다. "), q)
        self.assertTrue(self.ask("작년 12월 실업률")["답"].startswith("2025년 12월 실업률은"))
        self.assertFalse(self.ask("2003년 5월 물가")["됨"])

    def test_year_of_the_biggest_rise(self):
        """「물가 제일 많이 오른 해」에 달을 답하던 것."""
        got = self.ask("물가 제일 많이 오른 해는?")["답"]  # 해마다 2씩 오르므로 첫해의 오름폭이 가장 크다
        self.assertTrue(got.startswith("한 해 전체로 소비자물가가 가장 많이 오른 해는 2015년(+2.0%)입니다. 그다음은 2016년(+2.0%), 2017년(+1.9%)입니다."), got)
        self.assertIn("가장 적게 오른 해는 2025년", self.ask("물가 제일 적게 오른 해는?")["답"])  # 다 차지 않은 2026년은 넣지 않는다

    def test_years_not_surveyed_are_not_zero(self):
        """주택보급률의 조사하지 않은 해가 0으로 들어와 「가장 낮았던 때는 2005년(0.0%)」이라고 답하던 것."""
        s = sheet()
        s["지표"]["주택보급률"] = {"단위": "%", "때": "년", "전국": dict.fromkeys(map(str, range(2005, 2010)), 0) | {str(y): 100.5 + (y - 2010) / 4 for y in range(2010, 2024)}, "시도": {k: {"2005": 0, "2023": 95 + n} for n, k in enumerate(SIDES)}}
        got = figures.reply("주택보급률 제일 낮았던 때", SimpleNamespace(live={figures.SHEET: s}, town=None), TODAY)["답"]
        self.assertNotIn("2005", got)
        self.assertIn("가장 낮았던 때는 2010년으로 100.5%", got)
        rows = {fetch.WANT["주택보급률"][1]: {"전국": {"2005": 0.0, "2010": 100.5}}, fetch.WANT["주택보급률"][2]: {"서울": {"2005": 0.0, "2010": 94.4}}}
        with mock.patch.object(fetch, "kosis", lambda key, number, many: rows[number]):
            one = fetch.one("열쇠", "주택보급률")
        self.assertEqual((one["전국"], one["시도"]), ({"2010": 100.5}, {"서울": {"2010": 94.4}}))

    def test_year_of_the_biggest_change(self):
        """「월급 제일 많이 오른 해」에 지금 값만, 「1인 가구 제일 많이 늘어난 해」에 시도의 순위를 답하던 것."""
        for q, said in (("월급 제일 많이 오른 해", "월급 평균이 가장 많이 오른 해는 2015년입니다. 2014년 8월(294만 원)보다 0.3% 올랐습니다(295만 원)."), ("교통사고 사망자 제일 많이 줄어든 해", "교통사고 사망자가 가장 많이 줄어든 해는 2019년입니다. 2018년(3,781명)보다 11.4% 줄었습니다(3,349명)."),
                        ("혼자 사는 집 비율 가장 많이 오른 해", "해는 2017년입니다."), ("실업률 제일 낮았던 때", "실업률이 가장 낮았던 때는 2026년 11월로 2.0%였습니다.")):
            self.assertIn(said, self.ask(q)["답"], q)
        self.assertNotIn("오른 해는", self.ask("실업률 가장 많이 오른 때")["답"])  # 달마다 있는 값은 어느 달과 비교할지 정해지지 않는다

    def test_says_when_it_answers_wider(self):
        self.assertTrue(self.ask("혼자 사는 사람이 가장 많은 동은?")["답"].startswith("시와 군, 구까지 나눈 값은 없어 시도로 답합니다"))
        self.assertIn("앞날은 예상하지 않아", self.ask("내년에 실업률 오를까?")["답"])
        self.assertFalse(self.ask("1990년 실업률 얼마였어?")["됨"])
        for q in ("집값 얼마야?", "전기 요금 얼마야?", "삼성전자 주가 올랐어?"):  # 다른 자료가 답할 것
            self.assertIsNone(self.ask(q), q)

    def test_is_my_pay_above_average(self):
        """「월급 300이면 평균보다 많은 거야?」에 평균만 말하고 많은지는 말하지 않던 것. 지어낸 평균은 306만 원이다."""
        for q, said in (("월급 300이면 평균보다 많은 거야?", "월급 300만 원이면 평균보다 6만 원 적습니다. 2026년 8월"), ("월급 450만 원 받는데 많은 편이야?", "월급 450만 원이면 평균보다 144만 원 많습니다."), ("월급 305면 평균이야?", "평균과 거의 같습니다."),
                        ("연봉 1억이면 많이 버는 거지?", "연봉은 자료에 없어 열두 달로 나눈 월급으로 답합니다. 한 달에 833만 3,000원쯤이면 평균보다"), ("비정규직 월급 200이면 평균이야?", "월급 200만 원이면 비정규직 평균보다 6만 원 적습니다."),
                        ("시급 12000원이면 최저임금보다 많아?", "시급 12,000원은 2026년 최저임금보다 1,680원 많습니다. "), ("시급 1만원이면 최저임금 위반이야?", "시급 10,000원은 2026년 최저임금보다 320원 적습니다. ")):
            self.assertIn(said, self.ask(q)["답"], q)
        for q in ("월급 평균 얼마야?", "월급 2026년에 올랐어?", "월급 10년 전보다", "8월 월급"):
            self.assertIsNone(figures.my_pay(q), q)
        self.assertTrue(self.ask("월급 10년 전이랑 비교")["답"].startswith("2026년 8월 월급 평균은 306만 원"))  # 정규직과 비정규직의 비교가 아니다

    def test_minimum_wage(self):
        for q, said in (("내년 최저임금 얼마야?", "2027년 최저임금은 한 시간에 10,700원입니다. 2026년(10,320원)보다 3.7% 오릅니다."), ("최저시급 얼마예요", "2026년 최저임금은 한 시간에 10,320원입니다. 2025년(10,030원)보다 2.9% 올랐습니다."),
                        ("최저시급 5년 전보다 얼마나 올랐어", "2021년(8,720원)보다 18.3% 올랐습니다"), ("2020년 최저임금", "2020년 최저임금은 한 시간에 8,590원입니다"), ("하루 8시간 최저임금이면 얼마", "8시간을 일하면 82,560원"), ("편의점 알바 시급 얼마야", "10,320원")):
            got = self.ask(q)
            self.assertTrue(got["됨"], q)
            self.assertIn(said, got["답"], q)
        self.assertIn("월급으로는 2,236,300원", self.ask("내년 최저임금 얼마야?")["답"])  # 고용노동부 발표(2026-08-05)와 같다
        self.assertFalse(self.ask("2030년 최저임금 얼마")["됨"])
        self.assertIn("아직 정해지지 않았습니다", figures.reply("내년 최저임금", SimpleNamespace(live=None, town=None), date(2027, 3, 1))["답"])

    def test_reads_the_right_topic(self):
        """「실업급여」가 급여로, 「비정규직 비율」이 월급으로, 「온실가스」가 가스 발전으로 읽히던 것."""
        want = lambda q: next((k for p, k in figures.TOPICS if re.search(p, q)), None)  # noqa: E731
        for q, key in (("실업급여 받는 사람 수", "실업급여"), ("비정규직 비율", "비정규직 비율"), ("비정규직 월급 얼마야", "비정규직 월급"), ("온실가스 줄었어", "온실가스"), ("청소년 흡연율", "청소년 흡연율"), ("흡연율 얼마야?", "흡연율"), ("혼자 살면 한달 생활비 얼마", "1인가구 소비"),
                       ("4인 가족 생활비 얼마", "4인가구 소비"), ("한 달 생활비 평균 얼마야?", "가구 소비"), ("우리나라 빚 있는 집 평균 얼마", "가구 빚"), ("우리나라 빚 얼마", "나라 빚"), ("국가채무 비율", "나라 빚 비율"), ("나라가 진 빚이 얼마나 늘었어", "나라 빚"), ("할머니 혼자 사시는 집이 얼마나 많아", "독거노인 비율"), ("작년 화재로 죽은 사람", "화재 사망자"), ("불 제일 많이 나는 지역", "화재"),
                       ("노인 혼자 사는 집 몇 프로", "독거노인 비율"), ("혼자 사는 사람 얼마나 돼", "1인가구 비율"), ("의사 가장 부족한 시도", "의사"), ("청소년 스마트폰 중독 심각해?", "청소년 스마트폰 과의존"), ("몇 시간이나 일해 우리나라 사람", "근로시간"), ("아파트 새로 짓는 거 줄었어?", "주택 착공")):
            self.assertEqual(want(q), key, q)

    def test_new_topics(self):
        d = sheet()
        Y = [str(y) for y in range(2012, 2026)]
        d["지표"] |= {"땅값": {"단위": "지수", "때": "월", "전국": {t: 100 * 1.02 ** (int(t[:4]) - 2014 + (int(t[4:]) - 1) / 12) for t in months(2014, 2026)}},
                    "전세가율": {"단위": "%", "때": "월", "전국": {"202510": 68.2, "202610": 69.2}, "시도": {k: {"202610": 60 + n} for n, k in enumerate(SIDES)}},
                    "지진": {"단위": "번", "때": "년", "전국": dict.fromkeys(Y, 80) | {"2025": 79}}, "규모 3 이상 지진": {"단위": "번", "때": "년", "전국": dict.fromkeys(Y, 4)},
                    "화재": {"단위": "건", "때": "년", "전국": dict.fromkeys(Y, 38000), "시도": {k: {"2025": 1000 + n} for n, k in enumerate(SIDES) if k not in ("광주", "전남")}},
                    "의사": {"단위": "명", "때": "년", "전국": {"2022": 112321, "2023": 114699}, "시도": {k: {"2023": 1000 + n} for n, k in enumerate(SIDES)}},
                    "온실가스": {"단위": "백만톤", "때": "년", "전국": {"2023": 705.1, "2024": 691.6}}, "나라 빚": {"단위": "조원", "때": "년", "전국": {"2024": 1175.0, "2025": 1305.2}}, "나라 빚 비율": {"단위": "%", "때": "년", "전국": {"2025": 48.8}}}
        ask = lambda q: figures.reply(q, SimpleNamespace(live={figures.SHEET: d}, town=None), TODAY)  # noqa: E731
        for q, said in (("땅값 많이 올랐어?", "2026년 11월 땅값은 1년 전보다 2.0% 올랐습니다"), ("서울 전세가율", "2026년 10월 서울의 아파트 전세가율은 60.0%입니다"), ("올해 지진 몇 번 났어", "올해 값은 아직 나오지 않아 가장 최근인 2025년 값으로 답합니다. 2025년 지진은 79번입니다"),
                        ("지진 났어?", "방금 난 지진은 이 자료로 알 수 없으니"), ("광주 화재 몇 건", "광주는 이 자료에 없어 전국으로 답합니다"), ("화재 제일 많은 시도", "광주, 전남의 값은 이 자료에 없어 넣지 못했습니다"), ("의사 몇 명이야", "이 자료에는 2023년 값까지만 올라와 있습니다"), ("온실가스 줄었어", "6억 9,160만 톤으로, 2023년(7억 510만 톤)보다 1.9% 줄었습니다"),
                        ("나라 빚 얼마야", "2025년 나라 빚은 1,305.2조 원입니다. 2024년(1,175.0조 원)보다 11.1% 늘었습니다. 한 해 국내총생산(GDP)의 48.8%에 해당합니다")):
            got = ask(q)
            self.assertTrue(got and got["됨"], q)
            self.assertIn(said, got["답"], q)
        self.assertNotIn("물가", ask("땅값 많이 올랐어?")["답"])
        for q in ("전세가율이 뭐야", "인천에서 전세가율이 높은 구는?", "땅값 싼 동네", "우리 동네 산불 났어?"):  # 다른 답이 맡는다
            self.assertIsNone(ask(q), q)
        self.assertIn("119", ask("불났어 어떡해")["답"])
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ask").mkdir()
            (Path(tmp) / figures.SHEET).write_text(json.dumps(d), encoding="utf-8")
            got = cards.build(Path(tmp), datetime(2026, 12, 29, 17))
        self.assertEqual((got["통계"]["땅값"]["값"], got["통계"]["땅값"]["해"][0], got["통계"]["지진"]["값"], got["최저임금"]["내년"]), (2.0, [2025, 2.0], 79, [2027, 10700, 3.7]))

    def test_monthly_rates_become_an_index(self):
        self.assertEqual(fetch.chain({"202602": 1.0, "202601": 10.0}), {"202601": 110.0, "202602": 111.1})

    def test_waits_for_the_file(self):
        self.assertIsNone(figures.reply("실업률 얼마야?", SimpleNamespace(live=None, town=None), TODAY))
        self.assertFalse(figures.reply("실업률 얼마야?", SimpleNamespace(live={}, town=None), TODAY)["됨"])

    def test_every_topic_is_fetched(self):
        self.assertLessEqual({k for _, k in figures.TOPICS} - {"학생"} | set(figures.SCHOOL), set(fetch.WANT))  # 「학생」은 초 · 중 · 고를 더해 만든다
        self.assertLessEqual({k for _, k in figures.TOPICS}, set(figures.ABOUT))

    def test_one_keeps_only_whole_country_and_sides(self):
        """「천명」은 명으로 바꾸고, 시도의 합계 줄은 버린다."""
        rows = {248: {"전국": {"202610": 28000, "202611": 28500}}, 249: {"계": {"202611": 28500}, "서울": {"202611": 5000.5}, "없어진 곳": {"202001": 1}}}
        real, fetch.kosis = fetch.kosis, lambda key, number, many: rows[number]
        try:
            got = fetch.one("열쇠", "취업자")
        finally:
            fetch.kosis = real
        self.assertEqual(got, {"단위": "명", "전국": {"202610": 28_000_000, "202611": 28_500_000}, "시도": {"서울": {"202611": 5_000_500}}, "때": "월"})

    def test_cards_and_picture(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "ask").mkdir()
            (Path(tmp) / figures.SHEET).write_text(json.dumps(sheet()), encoding="utf-8")
            got = cards.build(Path(tmp), datetime(2026, 12, 29, 17))["통계"]
        self.assertEqual((got["물가"]["값"], got["실업률"]["값"], got["실업률"]["작년"], got["월급"]["정규직"], got["사고"]["작년"]), (1.6, 2.0, 2.2, 406, 2521))
        self.assertEqual(got["용도"]["값"][0], ["산업용", 51, 51.0])
        self.assertIsNone(got["미분양"])  # 못 받은 것은 비워 둔다
        json.dumps(got, allow_nan=False)
        self.assertEqual({k: [len(v) == len(p["때"]) for _, v in p["값"]] for k, p in stage.nation(sheet()["지표"]).items()}, {"물가": [True, True], "실업률": [True, True], "월급": [True, True]})


if __name__ == "__main__":
    unittest.main()
