"""날마다의 하루 평균 미세먼지: 받아 잇는 곳(facts/dust_days.py)과 답(analyst/ask/dust_days.py). 값은 지어냈다."""

import json
import re
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

from analyst.ask import air, dust_days as ask, live
from facts import dust_days as make
from tests.test_ask_page import full

NOW = datetime(2026, 12, 30, 14, 0)  # 수요일
TODAY = NOW.date()
NAMES = {"11680": ["강남구", {"역삼동": 9}, []], "11440": ["마포구", {"서교동": 9}, []], "28237": ["부평구", {"부평동": 5, "삼산동": 5}, []], "28185": ["연수구", {"송도동": 40}, []], "26110": ["중구", {}, []], "11140": ["중구", {}, []],
         "12300": ["북구", {}, []], "12130": ["여수시", {}, []], "41171": ["안양시", {"비산동": 5}, ["만안구", "동안구"]]}
WHERE = [["28237", "", "부평동", "부평", air.CITY], ["28237", "", "삼산동", "삼산", air.CITY], ["28185", "", "송도동", "송도", air.CITY], ["28237", "", "부평동", "부평역", "도로변대기"],
         ["12300", "", "", "건국동", air.CITY], ["12130", "", "", "여수", air.CITY]]
D = timedelta(days=1)


def line(start, end, base, **special):
    """start부터 end까지 base이고, special의 날(d1224=56)만 다른 값."""
    v = [base] * ((end - start).days + 1)
    for k, x in special.items():
        v[(date(end.year, int(k[1:3]), int(k[3:])) - start).days] = x
    return v


def station(day, name, fine, coarse):
    return {"msurDt": str(day), "msrstnName": name, "pm25Value": fine, "pm10Value": coarse}


class Make(unittest.TestCase):
    def test_a_missing_value_is_not_zero(self):
        self.assertEqual([make.number(x) for x in ("12.0", "7.25", "0", "-", None, "nan")], [12, 7.2, None, None, None, None])

    def test_new_values_join_the_old(self):
        old = {"시작": "2026-12-26", "곳": {"가": [[10, None, 12], [20, None, 22]], "나": [[1, 1, 1], [None] * 3]}}
        got = make.merge(old, {"가": {date(2026, 12, 27): (11, 21), date(2026, 12, 28): (None, None), date(2026, 12, 29): (13, 23)}})
        self.assertEqual(got, {"시작": "2026-12-26", "곳": {"가": [[10, 11, 12, 13], [20, 21, 22, 23]], "나": [[1, 1, 1, None], [None] * 4]}})  # 빈 값이 앞의 값을 지우지 않는다
        self.assertEqual(make.merge(got, {}, 2)["시작"], "2026-12-28")
        self.assertIsNone(make.merge(None, {}))

    def test_broken_machines_are_left_out(self):
        b = make.sober({"시작": "2026-04-22", "곳": {"금천구": [[4561, 20], [4621, 30]], "강남구": [[20, 21], [40, 41]], "마포구": [[22, 60], [44, 30]], "중구": [[70, 6], [90, 4]]}})["곳"]
        self.assertEqual(b["금천구"], [[None, 20], [None, 30]])
        self.assertEqual(b["마포구"], [[22, None], [44, 30]])  # 초미세먼지는 미세먼지에 들어 있어 더 많을 수 없다
        self.assertEqual(b["중구"], [[70, 6], [90, 4]])  # 조금 높거나 조금 어긋난 값은 둔다

    def test_seoul(self):
        asked = []
        gus = [f"{c}구" for c in "가나다라마바사아자차카타파하거너더러머버서어저처커"]

        def fetch(url):
            self.assertIn("/비밀/json/DailyAverageAirQuality/", url)
            day = re.search(r"/(\d{8})/$", url)[1]
            asked.append(day)
            if day == "20261228":
                raise OSError("비밀")
            rows = [{"MSRMT_DT": day, "MSRSTN_NM": g, "PM": "30.0", "FPM": "0.0" if g == "가구" else "12.0"} for g in gus] + [{"MSRMT_DT": day, "MSRSTN_NM": "강남대로", "PM": "99", "FPM": "99"}]
            return json.dumps({"DailyAverageAirQuality": {"row": rows}})
        old = {"시작": "2026-12-20", "곳": {g: [[10, None] + [10] * 7, [20, None] + [20] * 7] for g in gus}}
        b = make.seoul("비밀", old, TODAY, fetch)
        self.assertEqual(sorted(asked), ["20261221", *(f"202612{d}" for d in range(23, 30))])  # 빠진 날과, 늦게 고쳐질 수 있는 마지막 며칠
        self.assertEqual(b["곳"]["나구"][0], [10, 12, 10, 12, 12, 12, 12, 12, 10, 12])
        self.assertEqual((b["곳"]["가구"][0][1], b["곳"]["가구"][1][1]), (None, 30))
        self.assertNotIn("강남대로", b["곳"])

    def nation(self, folder, out, old, asked):
        def fetch(path, params, key, size):
            if path.endswith("getCtprvnMesureLIst"):
                return [{"dataTime": f"2026-12-{d}", "seoul": "14", "incheon": "13" if params["itemCode"] == "PM25" else "31"} for d in (28, 29)]
            asked.append((params["inqBginDt"], params["inqEndDt"]))
            a, b = (datetime.strptime(params[k], "%Y%m%d").date() for k in ("inqBginDt", "inqEndDt"))
            return [station(a + D * i, n, f, c) for i in range((b - a).days + 1) for n, f, c in (("부평", "40", "60"), ("삼산", "38", "60"), ("송도", "12", "30"), ("부평역", "90", "160"), ("건국동", "36", "50"), ("여수", "9", "15"), ("모르는곳", "5", "5"))]
        return make.nation("열쇠", old, folder, out, [[*r[:4], r[4]] for r in WHERE], NAMES, TODAY, fetch)

    def test_nation(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second, asked = Path(tmp) / "a", Path(tmp) / "b", []
            side, count = self.nation(Path(tmp) / "none", first, {}, asked)
            self.assertEqual((side["시작"], side["곳"]["인천"]), ("2026-12-28", [[13, 13], [31, 31]]))
            self.assertEqual((min(asked)[0], max(asked)[1]), (f"{TODAY - D * make.BACK:%Y%m%d}", "20261229"))
            f = json.loads((first / "dust_days" / "28.json").read_text(encoding="utf-8"))
            self.assertEqual((sorted(f["곳"]), f["자리"]["송도"]), (["부평", "부평역", "삼산", "송도"], ["28185", "", "송도동", air.CITY]))
            self.assertEqual(count["곳"]["인천"][0][-1], [1, 0, 2, 0])  # 도로변 측정소는 세지 않는다
            self.assertEqual((count["곳"]["광주"][0][-1], count["곳"]["전남"][0][-1]), ([0, 0, 1, 0], [1, 0, 0, 0]))
            asked.clear()
            again, _ = self.nation(first, second, {"전국": side}, asked)
            self.assertEqual(min(asked)[0], f"{TODAY - D * (1 + make.AGAIN):%Y%m%d}")  # 다음부터는 마지막 며칠만
            self.assertEqual(again, side)
            self.assertEqual(json.loads((second / "dust_days" / "28.json").read_text(encoding="utf-8")), f)


A, Z, S = date(2025, 1, 1), date(2026, 12, 29), date(2026, 9, 1)
SEOUL = {"시작": f"{A}", "곳": {"강남구": [line(A, Z, 14, d1224=50, d1223=36, d0214=80, d1227=12), line(A, Z, 28, d1224=70, d0214=160)], "마포구": [line(A, Z, 16, d1224=60, d1223=40, d0214=80, d1227=18), line(A, Z, 30, d1224=78, d0214=160)]}
         | {f"{c}구": [line(A, Z, 15, d1224=55, d1223=38, d0214=80), line(A, Z, 29, d1224=74, d0214=160)] for c in "가나다라마바사아자차카타파하거너더러머버서어저"}}
N = date(2026, 11, 29)
SIDES = ["부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
O, OZ = date(2023, 1, 1), date(2025, 12, 31)
SHEET = {"서울": SEOUL, "전국": {"시작": f"{N}", "곳": {k: [line(N, Z, 10 + i, **({"d1224": 45} if k in ("인천", "경기") else {})), line(N, Z, 25)] for i, k in enumerate(SIDES)}},
         "세기": {"시작": f"{S}", "곳": {k: [line(S, Z, [5, 1, 0, 0], d1103=[1, 1, 4, 0]), line(S, Z, [6, 0, 0, 0])] for k in SIDES}},
         "확정": {"시작": f"{O}", "곳": {k: line(O, OZ, 20, d0311=50, d1224=30) for k in ["서울", *SIDES]}}, "본 날": f"{TODAY}"}
INCHEON = {"시작": f"{S}", "곳": {"부평": [line(S, Z, 12, d1224=50, d1229=15), line(S, Z, 20)], "삼산": [line(S, Z, 14, d1224=40, d1223=37), line(S, Z, 27)], "송도": [line(S, Z, 13), line(S, Z, 28)], "부평역": [line(S, Z, 90), line(S, Z, 90)]},
           "자리": {r[3]: [*r[:3], r[4]] for r in WHERE if r[0][:2] == "28"}}


class Answer(unittest.TestCase):
    def setUp(self):
        self.d = full()
        self.d.live = live.Files()
        for k, v in {ask.SHEET: SHEET, ask.PLACES: NAMES, "ask/dust_days/28.json": INCHEON}.items():
            self.d.live.put(k, json.dumps(v))

    def reply(self, q, now=NOW):
        r = ask.reply(q, self.d, now)
        json.dumps(r, allow_nan=False)
        return r

    def say(self, q, ok=True):
        r = self.reply(q)
        self.assertIsNotNone(r, q)
        self.assertEqual(r["됨"], ok, f"{q} → {r['답']}")
        return r["답"]

    def test_weekend(self):
        text = self.say("지난 주말 미세먼지 어땠어?")
        self.assertTrue(text.startswith("12월 26~27일에 초미세먼지가 「나쁨」인 날은 시도 17곳 어디에도 없었습니다."), text)
        text = self.say("지난 주말 서울 미세먼지 어땠어?")
        self.assertIn("하루 평균은 12월 26일 「좋음」(15㎍/㎥), 27일 「좋음」(15㎍/㎥)입니다", text)
        self.assertEqual(self.say("지난 주말에 애 데리고 나갔는데 미세먼지 괜찮았나"), self.say("지난 주말 미세먼지 어땠어?"))

    def test_no_picture_of_zeros(self):
        self.assertEqual(self.reply("지난 주말 미세먼지 어땠어?")["그래프"], [])
        self.assertTrue(self.reply("이번 달 미세먼지 나쁨인 날 며칠")["그래프"])

    def test_how_many_bad_days(self):
        self.assertIn("가장 많았던 시도는 서울(2일)입니다. 그다음은 경기(1일), 인천(1일)입니다. 하루도 없었던 시도는 14곳", self.say("이번 달 미세먼지 나쁨인 날 며칠"))
        self.assertTrue(self.say("이번 달 서울 미세먼지 나쁨인 날 며칠이야?").startswith("12월 1~29일 서울에서 초미세먼지가 「나쁨」인 날은 2일(12월 23일, 24일)입니다."))
        self.assertIn("「나쁨」인 날은 12월 24일 하루입니다", self.say("이번 달 인천 미세먼지 나쁨인 날 며칠이야?"))
        self.assertIn("부평 측정소 1일, 삼산 측정소 2일", self.say("이번 달 부평구 미세먼지 나쁨인 날 며칠이야?"))
        self.assertIn("「나쁨」인 날은 11월 3일 하루입니다", self.say("지난달 부산 미세먼지 나쁨인 날 며칠이야?"))  # 시도의 하루 평균이 없는 때는 측정소의 등급으로

    def test_says_the_values_are_not_final(self):
        for q in ("지난 주말 미세먼지 어땠어?", "어제 서울 미세먼지 어땠어?", "어제 부평구 미세먼지 어땠어?"):
            self.assertIn("확정 전", self.reply(q)["메모"][0], q)
        self.assertNotIn("확정 전", self.reply("2025년 3월 11일 부산 미세먼지")["메모"][0])

    def test_one_day(self):
        text = self.say("어제 서울 미세먼지 어땠어?")
        self.assertTrue(text.startswith("어제(12월 29일) 서울은 초미세먼지와 미세먼지가 모두 「좋음」이었습니다."), text)
        self.assertIn("마포구(16㎍/㎥)가 가장 높고 강남구(14㎍/㎥)가 가장 낮았습니다", text)
        self.assertIn("초미세먼지 14~15㎍/㎥, 미세먼지 20~27㎍/㎥", self.say("어제 부평구 미세먼지 어땠어?"))  # 측정소끼리 평균을 내지 않는다
        self.assertIn("「나쁨」 이상인 시도는 16곳", self.say("2025년 3월 11일 미세먼지 어땠어?"))
        self.assertIn("50㎍/㎥로 「나쁨」", self.say("2025년 3월 11일 부산 미세먼지"))
        self.assertIn("경기는", self.say("이번 주 월요일 경기도 미세먼지"))

    def test_worst_day_and_place(self):
        self.assertIn("가장 심했던 날은 2월 14일이고, 하루 평균이 80㎍/㎥(「매우 나쁨」)였습니다", self.say("올해 서울에서 미세먼지 제일 심했던 날은?"))
        self.assertIn("가장 많았던 측정소는 부평구 삼산(2일)입니다", self.say("이번 달 인천에서 미세먼지 제일 심한 동네는?"))
        self.assertIn("가장 심했던 날은 12월 24일입니다. 시도 17곳 가운데 3곳이 「나쁨」 이상", self.say("이번 달 미세먼지 제일 심했던 날은?"))
        self.assertIn("마지막으로 「나쁨」이었던 날은 12월 24일입니다", self.say("서울 미세먼지 마지막으로 나빴던 날은?"))

    def test_grades_only(self):
        """하루 평균의 숫자 없이 등급만 아는 때에는 가장 심했던 날을 하나로 말하지 않는다."""
        self.assertIn("가장 나빴던 날은 「보통」으로, 11월 5일, 6일입니다", self.say_with([5, 6], "지난달 부산 미세먼지 어땠어?"))
        text = self.say_with([5, 6], "11월 첫째 주 미세먼지 제일 심한 지역은?")
        self.assertIn("「나쁨」인 날은 하루도 없었습니다. 「보통」인 날이 가장 많았던 시도는 부산(2일)입니다", text)
        self.assertIn("「좋음」인 날이 가장 많았던 시도는", self.say("지난달 공기 제일 좋았던 지역은?"))

    def say_with(self, days, q):
        half = {k: [line(S, Z, [5, 1, 0, 0], **({f"d11{d:02d}": [1, 5, 0, 0] for d in days} if k == "부산" else {})), line(S, Z, [6, 0, 0, 0])] for k in SIDES}
        self.d.live.put(ask.SHEET, json.dumps(SHEET | {"세기": {"시작": f"{S}", "곳": half}}))
        return self.say(q)

    def test_two_times_or_places(self):
        self.assertIn("11월보다 더 심했습니다", self.say("서울 이번 달이 지난달보다 미세먼지 심해?"))
        text = self.say("올겨울 서울 미세먼지 작년보다 심해?")
        self.assertIn("2025년 12월 1~29일에는 29일 가운데 0일, 12월 1~29일에는 29일 가운데 2일", text)  # 같은 날까지만 비교한다
        text = self.say("작년보다 올해 부산 미세먼지 줄었어?")
        self.assertIn("두 해 모두 9월 1일부터 12월 29일까지의 값으로 비교합니다", text)
        self.assertIn("더 심했습니다", self.say("이번 달 서울이랑 부산 미세먼지 어디가 더 심했어?"))

    def test_reads_only_what_is_asked(self):
        """기간을 나타내는 말이 동네 이름으로 읽히거나(「동안」 → 동안구), 반쯤 지워져 모르는 말로 남던 것."""
        for q in ("지난 2주 동안 서울 미세먼지 어땠나요", "올 가을 미세먼지 심했어?", "작년 크리스마스 미세먼지 어땠어?", "12월에 미세먼지 가장 심했던 도시는", "어제 강남구 공기질"):
            text = self.say(q)
            self.assertNotIn("답에 넣지 못했습니다", text, q)
            self.assertNotIn("안양", text)
        self.assertTrue(self.say("어제 비 와서 미세먼지 줄었어?").startswith("비가 얼마나 줄였는지는 따로 가려내지 못해"))
        self.assertIn("「까치동」은 찾지 못했습니다", self.say("까치동 어제 미세먼지 어땠어?", False))

    def test_says_since_when(self):
        self.assertIn("올해 것은 9월 1일부터 있습니다", self.say("5월 대구 미세먼지 어땠어?", False))
        self.assertIn("9월 1일부터 있어 그날부터 봅니다", self.say("올해 부산 미세먼지 나쁨인 날 며칠이야?"))
        early = datetime(2026, 12, 31, 0, 30)
        self.assertIn("아직 나오지 않았습니다. 12월 29일까지 있습니다", self.reply("어제 서울 미세먼지 어땠어?", early)["답"].replace("그제(12월 29일)", "12월 29일"))

    def test_leaves_the_rest_to_others(self):
        for q in ("내일 서울 미세먼지 어때?", "지금 미세먼지 어때?", "이번 주 미세먼지 어때?", "부평구 미세먼지 줄었어?", "봄에 미세먼지가 가장 심한 지역은?", "작년 봄에 미세먼지 어땠어", "2024년 서울 미세먼지 나쁨 며칠?", "어제 서울 추웠어?", "공기업 채용 언제였어?"):
            self.assertIsNone(self.reply(q), q)

    def test_dates_to_come(self):
        """날짜로 말한 앞날은 예보와 예측으로 답하는 air.py에 넘긴다."""
        for q in ("1월 2일 서울 미세먼지", "31일 미세먼지 어때?", "1월 5일 아침 부평구 미세먼지"):
            self.assertIsNone(self.reply(q), q)
        self.assertIn("12월 24일", self.say("12월 24일 서울 미세먼지"))
        self.assertIn("1월 2일", self.say("1월 2일 서울 미세먼지 어땠어?"))

    def test_without_the_files(self):
        self.d.live = live.Files()
        with self.assertRaises(live.Missing):
            self.reply("어제 미세먼지 어땠어?")
        self.d.live.put(ask.SHEET, json.dumps(SHEET))
        self.d.live.put(ask.PLACES, "")  # 미리 셈할 때(ready.py)
        self.say("지난 주말 미세먼지 어땠어?")
        self.say("지난 주말 부산 미세먼지 어땠어?")
        self.say("어제 부평구 미세먼지 어땠어?", False)

    def test_power(self):
        r = ask.power("미세먼지 심한 날 전기 더 써?", self.d)
        self.assertIn("전기", r["답"])
        for q in ("미세먼지 심한 날 나들이", "미세먼지 때문에 석탄 발전 줄여?", "지난주 수요랑 미세먼지 관계"):
            self.assertIsNone(ask.power(q, self.d), q)

    def test_rain(self):
        """비가 온 날과 다음 날. 사흘 가운데 하루 비가 오고, 비 온 날은 10, 다음 날은 15, 전날은 20인 자료."""
        days = pd.date_range("2025-01-01", periods=150)
        block = {"시작": "2025-01-01", "곳": {k: [(10, 15, 20)[n % 3] for n in range(150)] for k in ("인천", "서울")}}
        d = SimpleNamespace(live=SimpleNamespace(get=lambda p: {"확정": block}), weather=pd.DataFrame({"비온곳": [90 if n % 3 == 0 else 0 for n in range(150)], "곳": 97}, index=days))
        for q in ("비 오면 미세먼지 줄어?", "비 온 다음날 미세먼지 줄어?", "비 오고 나면 공기 깨끗해?"):
            r = ask.rain(q, d)
            self.assertIn("비가 온 날은 오지 않은 날보다 초미세먼지가 43% 적었습니다.", r["답"], q)
            self.assertIn("비 오기 전날보다 25% 적었습니다(20.0㎍/㎥에서 15.0㎍/㎥)", r["답"], q)
        for q in ("내일 비 와? 미세먼지는?", "비 오는 날 전기 더 써?", "내일 비 오면 미세먼지 줄어?", "미세먼지 심한 날 며칠"):
            self.assertIsNone(ask.rain(q, d), q)


if __name__ == "__main__":
    unittest.main()
