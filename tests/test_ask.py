import json
import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst.ask import llm, narrator, planner  # noqa: E402
from analyst.ask.__main__ import answer  # noqa: E402
from analyst.ask import fetch  # noqa: E402
from analyst.ask.data import Data  # noqa: E402
from analyst import store  # noqa: E402


def fake_data():
    idx = pd.date_range("2025-01-01", "2025-06-30 23:00", freq="h")
    x = pd.Series(60000 + 10000 * np.sin(idx.hour / 24 * 2 * np.pi)
                  + np.random.default_rng(1).normal(0, 300, len(idx)), index=idx)
    days = pd.date_range("2025-01-01", "2025-06-30")
    w = pd.DataFrame({"일조": np.linspace(3, 9, len(days)), "기온": np.linspace(0, 25, len(days))}, index=days)
    return Data(x, w)


class FakeClient:
    """client.beta.messages.create 를 흉내 — 정해 둔 JSON을 차례로 돌려준다."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        text = json.dumps(self.replies.pop(0), ensure_ascii=False)
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=text)],
                               usage=SimpleNamespace(input_tokens=1000, output_tokens=200))


class AskTest(unittest.TestCase):
    def test_check_clips_to_data_and_drops_outside(self):
        plan = {"분석": [
            {"종류": "요약", "시작": "2024-12-01", "끝": "2025-01-31", "비교_시작": "", "비교_끝": ""},
            {"종류": "이상", "시작": "2026-03-01", "끝": "2026-03-31", "비교_시작": "", "비교_끝": ""},
            {"종류": "요약", "시작": "3월", "끝": "", "비교_시작": "", "비교_끝": ""}]}
        steps, notes = planner.check(plan, fake_data())
        self.assertEqual(len(steps), 1)
        self.assertEqual(steps[0]["시작"], date(2025, 1, 1))
        self.assertEqual(len(notes), 3)

    def test_stub_reads_months_and_compare(self):
        p = planner.StubPlanner().plan("2025년 3월과 2월을 비교해줘", fake_data(), date(2026, 12, 16))
        st = p["분석"][0]
        self.assertEqual((st["종류"], st["시작"], st["끝"], st["비교_시작"], st["비교_끝"]),
                         ("비교", "2025-03-01", "2025-03-31", "2025-02-01", "2025-02-28"))

    def test_rule_planner_periods(self):
        last, today = date(2026, 12, 16), date(2026, 12, 16)
        cases = {"2025년 2분기": (date(2025, 4, 1), date(2025, 6, 30)),
                 "2025년 11월 둘째 주": (date(2025, 11, 8), date(2025, 11, 14)),
                 "2025년 6~8월": (date(2025, 6, 1), date(2025, 8, 31)),
                 "작년 하반기": (date(2025, 7, 1), date(2025, 12, 31)),
                 "지난달": (date(2026, 11, 1), date(2026, 11, 30)),
                 "2025년 최대 수요": (date(2025, 1, 1), date(2025, 12, 31)),
                 "2025년 겨울(1~2월)": (date(2025, 1, 1), date(2025, 2, 28))}
        for q, want in cases.items():
            self.assertEqual(planner._periods(q, today, last)[0], want, q)

    def test_rule_planner_days_and_weeks_from_today(self):
        today = date(2026, 12, 16)  # 수요일
        cases = {"어제 수요": (date(2026, 12, 15), date(2026, 12, 15)),
                 "오늘 수요": (today, today),
                 "지난주 SMP": (date(2026, 12, 7), date(2026, 12, 13)),
                 "이번 주 수요": (date(2026, 12, 14), today)}
        for q, want in cases.items():
            self.assertEqual(planner._periods(q, today, date(2026, 12, 10))[0], want, q)

    def test_rule_planner_moves_unsaid_year_back_when_no_data(self):
        # 2025년 1년 + 2026년 12월 며칠: 「봄」은 2026년 봄에 자료가 없으니 2025년 봄
        idx = pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h").append(
            pd.date_range("2026-12-10", "2026-12-16 23:00", freq="h"))
        d = Data(pd.Series(60000.0, index=idx), fake_data().weather)
        st = planner.RulePlanner().plan("봄과 가을 수요 비교", d, date(2026, 12, 17))["분석"][0]
        self.assertEqual((st["시작"], st["끝"], st["비교_시작"], st["비교_끝"]),
                         ("2025-03-01", "2025-05-31", "2025-09-01", "2025-11-30"))
        st = planner.RulePlanner().plan("2026년 봄 수요", d, date(2026, 12, 17))["분석"][0]
        self.assertEqual(st["시작"], "2026-03-01")  # 해를 말했으면 옮기지 않음

    def test_claude_failure_falls_back_to_rules(self):
        class Broken:
            beta = SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: (_ for _ in ()).throw(RuntimeError("API 529 overloaded"))))
        text, plan = answer("2025년 3월 수요 요약", fake_data(), date(2026, 12, 16), Broken())
        self.assertIn("Claude 계획이 실패해 규칙 계획기로 계획함", text)
        self.assertIn("Claude 문장 쓰기가 실패해 정해진 문장으로 답함", text)
        self.assertIn("2025-03-01~2025-03-31 전국에서 쓴 전기는 평균", text)

    def test_analysis_error_does_not_stop_answer(self):
        from analyst.ask import analyses
        old = analyses.RUN["요약"]
        import analyst.ask.analyses as m
        m.RUN["요약"] = lambda *a, **k: (_ for _ in ()).throw(KeyError("칸"))
        try:
            text, _ = answer("2025년 3월 수요 요약", fake_data(), date(2026, 12, 16))
        finally:
            m.RUN["요약"] = old
        self.assertIn("요약 분석(2025-03-01~2025-03-31)이 실패했습니다: KeyError", text)

    def test_biggest_anomaly_outside_top10_table(self):
        # 공휴일 구간이 |z| 상위 10개를 다 채워도 답 문장은 가장 큰 「이상」 구간을 쓴다(예전에는 멈춤)
        f = {"이상 시간": 2, "이상 구간 수": 1, "공휴일(정상) 시간": 50,
             "구간": [{"시작": "2025-01-28 10시", "끝": "2025-01-28 12시", "분류": "공휴일(정상)", "방향": "낮음", "최대 z": 5.0}],
             "가장 큰 이상 구간": {"시작": "2025-01-09 11시", "끝": "2025-01-09 12시", "분류": "이상", "방향": "높음", "최대 z": 2.6}}
        st = {"종류": "이상", "시작": date(2025, 1, 1), "끝": date(2025, 1, 31)}
        self.assertIn("2025-01-09 11~12시이고, 평소보다 많이 썼습니다(최대 z 2.60)", narrator.sentence(st, f, [""]))

    def test_check_drops_unknown_kind(self):
        steps, notes = planner.check({"분석": [{"종류": "주가", "시작": "2025-01-01", "끝": "2025-01-02"}]}, fake_data())
        self.assertEqual(steps, [])
        self.assertIn("모르는 분석 종류", notes[0])

    def test_rule_planner_says_when_it_cannot(self):
        p = planner.RulePlanner().plan("삼성전자 주가 알려줘", fake_data(), date(2026, 12, 16))
        self.assertFalse(p["답할_수_있음"])

    def test_guard_rejects_numbers_not_in_results(self):
        body = "- 평균 71,849MW · 최대 80,950MW(2026-12-16 09시)"
        self.assertEqual(narrator.unknown_numbers("평균은 71,849MW였습니다.", body), [])
        self.assertEqual(narrator.unknown_numbers("평균은 약 72,000MW였습니다.", body), ["72000"])

    def test_answer_with_stub(self):
        text, _ = answer("2025년 3월 수요 요약해줘", fake_data(), date(2026, 12, 16))
        self.assertIn("2025-03-01~2025-03-31 요약", text)
        self.assertIn("Claude API를 부르지 않음", text)

    def test_answer_with_fake_claude_and_guard(self):
        plan = {"이해": "3월 요약", "답할_수_있음": True, "못_하는_이유": "",
                "분석": [{"종류": "요약", "시작": "2025-03-01", "끝": "2025-03-31", "비교_시작": "", "비교_끝": ""}]}
        cl = FakeClient([plan, {"답": "3월 평균은 약 99,999MW였습니다."}])
        text, _ = answer("3월은?", fake_data(), date(2026, 12, 16), cl)
        self.assertEqual(len(cl.calls), 2)
        self.assertEqual(cl.calls[0]["fallbacks"], "default")
        self.assertIn("정해진 문장으로 바꿈", text)  # 지어낸 숫자 99,999는 버려짐
        self.assertIn(f"{llm.MODEL} 2회", text)

    def test_unanswerable(self):
        plan = {"이해": "", "답할_수_있음": False, "못_하는_이유": "주가 자료가 없습니다.", "분석": []}
        text, _ = answer("원유 재고는?", fake_data(), date(2026, 12, 16), FakeClient([plan]))
        self.assertIn("답할 수 없습니다. 주가 자료가 없습니다.", text)


def smp_page(day, base=100.0):
    items = []
    for h in range(1, 25):
        for area in ("육지", "제주"):
            items.append({"areaName": area, "date": day.replace("-", ""), "hour": f"{h:02d}", "smp": base + h,
                          "mlfd": 60000.0 + h, "jlfd": 600.0, "slfd": 60600.0 + h})
    return {"response": {"header": {"resultCode": "00"},
                         "body": {"items": {"item": items}, "totalCount": "48"}}}


class FetchTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_planner_picks_price_and_forecast(self):
        d = fake_data()
        self.assertEqual(planner.RulePlanner().plan("2025년 3월 SMP 어땠어?", d, date(2026, 12, 20))["분석"][0]["종류"], "가격")
        self.assertEqual(planner.RulePlanner().plan("2025년 3월 예측수요는 맞았어?", d, date(2026, 12, 20))["분석"][0]["종류"], "예측")

    def test_question_fetches_missing_smp_then_answers(self):
        calls = []

        def get(url, params):
            calls.append(params["date"])
            if params["date"] == "20250303":
                return {"response": {"header": {"resultCode": "00"}, "body": {"items": "", "totalCount": "0"}}}
            return smp_page(f"{params['date'][:4]}-{params['date'][4:6]}-{params['date'][6:]}")

        today = date(2026, 12, 20)

        def fetcher(plan, data):
            changed, notes = fetch.fill(plan, data, self.root, "KEY", today, smp_get=get)
            return (Data(data.demand, data.weather, store.load_smp(self.root)) if changed else None), notes

        text, _ = answer("2025년 3월 1일~3일 SMP 어땠어?", fake_data(), today, fetcher=fetcher)
        self.assertEqual(calls, ["20250301", "20250302", "20250303"])
        self.assertIn("SMP 2일을 방금 받아", text)
        self.assertIn("0건으로 답해", text)
        self.assertIn("2025-03-01~2025-03-02", text)  # 받은 이틀로 줄여 답함
        self.assertIn("평균 112.50원/kWh", text)  # 101~124의 평균
        # 0건인 날은 저장하지 않아 다음 질문 때 다시 시도
        self.assertFalse((self.root / "raw" / "kpx_smp" / "2025-03-03.jsonl").exists())
        # 받은 날은 다시 부르지 않음
        calls.clear()
        fetch.fill({"분석": [{"종류": "가격", "시작": "2025-03-01", "끝": "2025-03-02"}]},
                   fake_data(), self.root, "KEY", today, smp_get=get)
        self.assertEqual(calls, [])

    def test_stops_when_portal_is_down(self):
        calls = []

        def down(url, params):
            calls.append(params["date"])
            raise RuntimeError("timed out")

        changed, notes = fetch.fill({"분석": [{"종류": "가격", "시작": "2025-03-01", "끝": "2025-03-30"}]},
                                    fake_data(), self.root, "KEY", date(2026, 12, 20), smp_get=down)
        self.assertFalse(changed)
        self.assertEqual(len(calls), fetch.STOP_AFTER)
        self.assertIn("나머지 27일은 받지 않고", " ".join(notes))

    def test_generation_mix_fetched_and_answered(self):
        def get(url, params):
            day = params["baseDate"]
            items = [{"baseDatetime": f"{day}{h:02d}{m:02d}00", "fuelPwr1": 500, "fuelPwr2": 100, "fuelPwr3": 20000,
                      "fuelPwr4": 22000, "fuelPwr5": 0, "fuelPwr6": 15000, "fuelPwr7": 300, "fuelPwr8": 2000,
                      "fuelPwr9": 8000 if 10 <= h <= 14 else 0}
                     for h in range(24) for m in range(0, 60, 5)]
            return {"response": {"header": {"resultCode": "00"},
                                 "body": {"items": {"item": items}, "totalCount": str(len(items))}}}

        today = date(2026, 12, 20)

        def fetcher(plan, data):
            changed, notes = fetch.fill(plan, data, self.root, "KEY", today, gen_get=get)
            return (Data(data.demand, data.weather, data.smp, store.load_gen(self.root)) if changed else None), notes

        p = planner.RulePlanner().plan("2025년 3월 2일 원자력 비중은?", fake_data(), today)
        self.assertEqual(p["분석"][0]["종류"], "발전원")
        text, _ = answer("2025년 3월 2일 원자력 비중은?", fake_data(), today, fetcher=fetcher)
        self.assertIn("발전원별 발전량 1일을 방금 받아", text)
        self.assertIn("원자력", text)
        self.assertIn("(자료 24시간", text)
        self.assertIn("2025-03-02 10시", text)  # 태양광 최대 시각(첫 시각)

    def test_gen_time_from_hhmm(self):
        from analyst.store import _when
        self.assertEqual(_when({"baseDate": "20250302", "baseTime": "1305"}, pd.Timestamp("2025-03-02")),
                         pd.Timestamp("2025-03-02 13:05"))

    def test_no_key_no_fetch(self):
        changed, notes = fetch.fill({"분석": [{"종류": "가격", "시작": "2025-03-01", "끝": "2025-03-02"}]},
                                    fake_data(), self.root, None, date(2026, 12, 20))
        self.assertFalse(changed)
        self.assertIn("인증키가 없어", notes[0])

    def test_forecast_error(self):
        from analyst.sources.base import save_raw
        save_raw(self.root, "kpx_smp", "2025-03-03", {"pages": [smp_page("2025-03-03")]})
        data = fake_data()
        data = Data(data.demand, data.weather, store.load_smp(self.root))
        self.assertEqual(data.smp.index[0], pd.Timestamp("2025-03-03 00:00"))  # 「01」은 0시 칸
        text, _ = answer("2025년 3월 3일 예측은 얼마나 맞았어?", data, date(2026, 12, 20))
        self.assertIn("하루 전에 낸 예측은 시간마다 평균", text)
        self.assertIn("둘 다 있는 24시간", text)

    def test_model_forecast_answers_today_without_official(self):
        d = fake_data()
        idx = pd.date_range("2025-06-30", periods=24, freq="h")
        d.model = pd.Series(np.where(idx.hour == 18, 70000.0, 60000.0), index=idx)
        text, _ = answer("오늘 수요 예측은?", d, date(2025, 6, 30))
        self.assertIn("2025-06-30 18시에 70,000MW로 가장 많이", text)
        self.assertIn("실제 값이 들어온 24시간", text)

    def test_yearly_trend(self):
        idx = pd.date_range("2022-01-01", "2024-12-31 23:00", freq="h")
        d = Data(pd.Series(50000.0 + 1000 * (idx.year - 2022), index=idx), fake_data().weather)
        text, _ = answer("해마다 수요가 어떻게 변했어?", d, date(2025, 6, 30))
        self.assertIn("2022년 50,000MW에서 2024년 52,000MW로 4.0% 늘었습니다", text)
        text, _ = answer("2023년부터 2024년까지 수요 추이", d, date(2025, 6, 30))
        self.assertIn("2023년 51,000MW에서 2024년 52,000MW", text)

    def test_anomaly_judged_within_its_year(self):
        """2025년 판정은 다른 해 자료를 붙여도 그대로다."""
        from analyst.ask.analyses import anomalies
        idx = pd.date_range("2025-01-01", "2025-12-31 23:00", freq="h")
        x = pd.Series(60000 + 9000 * np.sin(idx.hour / 4) + np.random.default_rng(2).normal(0, 500, len(idx)), index=idx)
        x.iloc[4000:4005] += 20000
        old = pd.Series(np.random.default_rng(3).uniform(3e4, 9e4, 8784), index=pd.date_range("2024-01-01", periods=8784, freq="h"))
        w = fake_data().weather
        one, _ = anomalies(Data(x, w), "2025-06-01", "2025-06-30")
        two, _ = anomalies(Data(pd.concat([old, x]), w), "2025-06-01", "2025-06-30")
        self.assertEqual(one, two)


if __name__ == "__main__":
    unittest.main()
