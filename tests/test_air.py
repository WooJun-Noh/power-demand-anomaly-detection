"""snapshots/air.py와 analyst/ask/air.py — 지어낸 값으로 지금 미세먼지와 예보를 시험."""
import json
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from analyst.ask import air, live, ready
from snapshots import air as make, now, spare
from snapshots.sources import NotApproved

NAMES = {"11440": ["마포구", {"서교동": 9}, []], "28237": ["부평구", {"부평동": 5}, []], "28185": ["연수구", {"송도동": 40}, []], "41130": ["성남시", {"분당동": 5}, ["분당구", "수정구"]], "41610": ["광주시", {}, []],
         "12300": ["북구", {}, []], "12270": ["남구", {}, []], "12130": ["여수시", {}, []], "26200": ["영도구", {}, []], "51150": ["강릉시", {}, []], "26110": ["중구", {}, []], "11140": ["중구", {}, []], "36110": ["세종시", {}, []]}
T = datetime(2026, 12, 29, 9, 5)  # 화요일
NOW = T.replace(tzinfo=now.KST)


def raw(name, sido, pm25, g25, pm10, g10, at="2026-12-29 08:00", **kw):
    return {"stationName": name, "sidoName": sido, "mangName": "도시대기", "dataTime": at, "pm25Value": pm25, "pm25Grade1h": g25, "pm10Value": pm10, "pm10Grade1h": g10, "pm25Flag": None, "pm10Flag": None} | kw


REAL = [raw("마포구", "서울", "11", "1", "22", "1"), raw("부평", "인천", "10", "1", "26", "1"), raw("삼산", "인천", "40", "3", "90", "3"), raw("부평역", "인천", "80", "4", "160", "4", mangName="도로변대기"),
        raw("송도", "인천", "-", None, "35", "2", pm25Flag="통신장애"), raw("정자동", "경기", "17", "2", "20", "1"), raw("건국동", "전남광주", "34", "2", "40", "2"), raw("여수", "전남광주", "9", "1", "12", "1"),
        raw("태종대", "부산", "20", "2", "31", "2"), raw("옛값", "부산", "99", "4", "99", "3", at="2026-12-28 19:00"), raw("모름", "부산", "9", "1", "9", "1"), raw("빈값", "부산", "-", None, "-", None)]
ADDR = {"마포구": "서울 마포구 포은로 6길 10", "부평": "인천 부평구 백범로 577번길 20 (십정동)", "삼산": "인천 부평구 체육관로 60 (삼산동)", "부평역": "인천 부평구 광장로 16 (부평동)", "송도": "인천 연수구 갯벌로 12 (송도동)",
        "정자동": "경기 성남시 분당구 내정로 1 (정자동)", "건국동": "광주 북구 하서로 1 (건국동)", "여수": "전남 여수시 시청로 1", "태종대": "부산 영도구 전망로 24", "옛값": "부산 영도구 1", "빈값": "부산 영도구 2"}
ZONES = ["서울", "제주", "전남", "광주", "부산", "영동", "영서", "경기남부", "경기북부", "인천"]


def told(day, code, at, **grade):
    return {"informData": day, "informCode": code, "dataTime": f"{at} 발표", "informCause": "○ 바람이 약해 쌓입니다.", "informGrade": ",".join(f"{z} : {grade.get(z, '보통')}" for z in ZONES)}


SOON = [told("2026-12-30", "PM25", "2026-12-28 17시", 인천="좋음"), told("2026-12-30", "PM25", "2026-12-28 23시", 인천="나쁨", 영동="좋음"), told("2026-12-30", "PM10", "2026-12-28 23시"), told("2026-12-29", "PM25", "2026-12-28 23시"), told("2026-12-29", "PM10", "2026-12-28 23시"),
        told("2026-12-28", "PM25", "2026-12-28 23시")]


def portal(asked=None, real=REAL, broken=()):
    def get(path, params, key, size, **kw):
        name = path.rsplit("/", 1)[1]
        if asked is not None:
            asked.append(name)
        if name in broken:
            raise broken[name]
        if name == "getMsrstnList":
            return [{"stationName": k, "addr": v} for k, v in ADDR.items()]
        return real if name == "getCtprvnRltmMesureDnsty" else SOON if params["searchDate"] == "2026-12-28" else []
    return get


def build(out, at=NOW, **kw):
    return make.build(Path(out), "열쇠", at, NAMES, now.load, now.write, spare.region, now.dong, portal(**kw))


class Make(unittest.TestCase):
    def test_keeps_the_values_as_they_came(self):
        with tempfile.TemporaryDirectory() as out:
            self.assertEqual(build(out), (9, 2))
            d = now.load(Path(out) / "air.json")
        rows = {r[3]: r for r in d["곳"]}
        self.assertEqual(rows["삼산"], ["28237", "", "삼산동", "삼산", "도시대기", 40, "나쁨", 90, "나쁨", "2026-12-29T08:00"])
        self.assertEqual(rows["송도"][5:9], [None, None, 35, "보통"])
        self.assertFalse({"옛값", "모름", "빈값"} & set(rows))
        self.assertEqual(d["때"], "2026-12-29T08:00+09:00")
        self.assertEqual(d["예보"]["2026-12-30"]["초미세먼지"]["인천"], "나쁨")  # 늦게 나온 예보가 앞의 것을 덮는다
        self.assertNotIn("2026-12-28", d["예보"])

    def test_asks_the_portal_no_more_than_needed(self):
        with tempfile.TemporaryDirectory() as out:
            build(out)
            asked = []
            build(out, NOW + timedelta(minutes=12), asked=asked)
            self.assertEqual(asked, ["getCtprvnRltmMesureDnsty"])
            build(out, NOW + timedelta(minutes=60), asked=asked)
            self.assertEqual(asked[1:], ["getCtprvnRltmMesureDnsty", "getMinuDustFrcstDspth", "getMinuDustFrcstDspth"])

    def test_keeps_the_old_values_for_three_hours_only(self):
        broken = {"getCtprvnRltmMesureDnsty": RuntimeError("serviceKey=비밀"), "getMinuDustFrcstDspth": RuntimeError("x")}
        with tempfile.TemporaryDirectory() as out:
            build(out)
            self.assertEqual(build(out, NOW + timedelta(hours=1), broken=broken), (9, 2))
            self.assertEqual(build(out, NOW + timedelta(minutes=70), real=REAL[:2]), (9, 2))  # 반 넘게 빠져서 온 회차
            self.assertEqual(build(out, NOW + timedelta(hours=3), broken=broken)[0], 0)
            self.assertFalse((Path(out) / "air.json").exists())

    def test_quiet_before_approval(self):
        with tempfile.TemporaryDirectory() as out:
            no = NotApproved("활용신청 전")
            self.assertEqual(build(out, broken={"getMsrstnList": no, "getCtprvnRltmMesureDnsty": no, "getMinuDustFrcstDspth": no}), (0, 0))
            self.assertFalse((Path(out) / "air.json").exists())

    def test_midnight(self):
        self.assertEqual(make.when("2026-12-28 24:00"), datetime(2026, 12, 29))
        self.assertIsNone(make.when(None))

    def test_now_branch_may_hold_it(self):
        self.assertLessEqual({make.FILE, make.MEMO}, now.OPEN)


with tempfile.TemporaryDirectory() as _d:
    build(_d)
    FILES = {"air.json": now.load(Path(_d) / "air.json"), "ev/places.json": NAMES}


def ask(q, at=T, files=FILES):
    f = live.Files()
    for k in ("air.json", "ev/places.json", air.OURS):
        f.put(k, json.dumps(files[k]) if k in files else "")
    return air.reply(q, f, at)


def say(q, **kw):
    r = ask(q, **kw)
    return r and r["답"]


class Ours(unittest.TestCase):
    """우리 모델의 숫자(part4_forecast/dust.py)를 공식 예보 뒤에 붙인다."""
    DAY = {"인천": [21.4, 12, 34, 4], "서울": [40.2, 24, 61, 63], "부산": [12, 7, 20, 0], "경기": [18, 10, 30, 1]}
    SHEET = FILES | {air.OURS: {"만든 날": "2026-12-29", "빗나감": [3.8, 3.7, 3.8, 4.1], "날": dict.fromkeys(["2026-12-29", "2026-12-30", "2026-12-31", "2027-01-01"], DAY)}}

    def test_after_the_official_grade(self):
        text = say("내일 인천 미세먼지 어때?", files=self.SHEET)
        self.assertTrue(text.startswith("내일 인천은 초미세먼지 「나쁨」"))
        self.assertIn("예측한 하루 평균 초미세먼지는 내일 인천 21㎍/㎥(12~34)입니다", text)
        self.assertIn("가장 높을 곳은 내일 서울 40㎍/㎥(24~61, 「나쁨」일 가능성 63%)", say("내일 미세먼지 어때?", files=self.SHEET))

    def test_beyond_the_official_days(self):
        text = say("글피 부산 미세먼지", files=self.SHEET)
        self.assertIn("내일까지만 나와 있습니다", text)
        self.assertIn("글피 부산 12㎍/㎥(7~20)입니다", text)
        self.assertFalse(ask("1월 5일 서울 미세먼지", files=self.SHEET)["됨"])  # 나흘 뒤부터는 없다

    def test_next_week_and_named_days(self):
        """예측이 엿새 뒤까지 있을 때. 2026-12-29는 화요일이다."""
        at = T.replace(year=2026, month=12, day=29)
        far = FILES | {air.OURS: {"만든 날": "2026-12-29", "빗나감": [3.7, 3.5, 3.7, 3.9, 4.2, 4.7, 5.1], "날": {f"{at.date() + timedelta(days=n)}": self.DAY for n in range(7)}}}
        text = say("다음 주 부산 미세먼지 어때?", files=far, at=at)
        self.assertIn("1월 4일(월) 부산 12㎍/㎥(7~20)입니다. 예측은 1월 4일까지만 있습니다.", text)
        self.assertIn("1월 2일(토) 부산 12㎍/㎥(7~20), 1월 3일(일) 부산 12㎍/㎥(7~20)입니다", say("이번 주말 부산 미세먼지 어때?", files=far, at=at))
        self.assertEqual(air.days("다음 주 월요일 미세먼지", at.date())[0], [date(2027, 1, 4)])
        self.assertEqual(air.days("주말 미세먼지", date(2027, 1, 3))[0], [date(2027, 1, 3)])  # 일요일에 묻는 주말은 오늘이다
        self.assertEqual(air.days(air.dated("1월 3일 미세먼지", at.date()), at.date())[0], [date(2027, 1, 3)])
        self.assertEqual(air.days("나흘 뒤 아침 미세먼지", at.date())[0], [date(2027, 1, 2)])  # 「아침」을 오늘로 읽지 않는다
        self.assertEqual(air.days("저녁 미세먼지 예보", at.date())[0], [at.date()])
        self.assertIn("AI의 예측도 1월 4일까지만", say("다음 주말 부산 미세먼지 어때?", files=far, at=at))

    def test_ready_answer_has_the_number(self):
        """미리 셈한 답에만 숫자가 빠지던 것. 예측은 now 폴더가 아니라 data 브랜치에서 따로 받는다."""
        with tempfile.TemporaryDirectory() as here, tempfile.TemporaryDirectory() as more:
            for k, v in self.SHEET.items():
                p = Path(more if k == air.OURS else here) / k
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(json.dumps(v), encoding="utf-8")
            q = "내일 서울 미세먼지 어때?"
            self.assertIn("40㎍/㎥", ready.build_now(here, T, more)["답"][q]["답"])
            self.assertNotIn("㎍/㎥", ready.build_now(here, T)["답"][q]["답"])

    def test_answers_without_the_live_values(self):
        """「오늘 미세먼지 마스크 써야 돼?」가 에어코리아의 값을 받지 못한 때에 거절되던 것. AI의 예측으로 답한다."""
        lost = {k: v for k, v in self.SHEET.items() if k != "air.json"}
        text = say("오늘 서울 미세먼지 마스크 써야 돼?", files=lost)
        self.assertTrue(text.startswith("미세먼지 지금 값을 받지 못해 AI의 예측으로 답합니다."), text)
        self.assertIn("오늘 서울 40㎍/㎥(24~61, 「나쁨」일 가능성 63%)입니다. 「나쁨」에 드는 값이라", text)
        self.assertIn("인천 전체의 값입니다", say("오늘 부평구 마스크 써야 돼?", files=lost))
        self.assertIn("「나쁨」 단계까지는 가지 않을 것으로 봅니다", say("내일 인천 미세먼지 마스크 써야 돼?", files=lost))
        self.assertIn("40㎍/㎥", say("내일 서울 미세먼지 어때?", files={air.OURS: lost[air.OURS]}))
        for q in ("지금 서울 미세먼지 어때?", "오늘 까치동 미세먼지 어때?", "1월 9일 미세먼지"):
            self.assertFalse(ask(q, files=lost)["됨"], q)
        quiet = self.SHEET | {"air.json": self.SHEET["air.json"] | {"예보": {}}}
        self.assertTrue(say("내일 서울 미세먼지 어때?", files=quiet).startswith("미세먼지 예보를 받지 못해 AI의 예측으로"))

    def test_this_weekend(self):
        """「이번 주말」의 「이번 주」만 지워져 「말」을 찾지 못했다고 하던 것."""
        self.assertNotIn("「말」", say("이번 주말 미세먼지 어때?", files=self.SHEET))

    def test_old_sheet_is_not_used(self):
        self.assertNotIn("AI", say("내일 인천 미세먼지 어때?", files=self.SHEET | {air.OURS: self.SHEET[air.OURS] | {"만든 날": "2026-12-27"}}))


class Answer(unittest.TestCase):
    def test_town(self):
        text = say("송도 미세먼지 어때?")
        self.assertIn("미세먼지는 「보통」입니다", text)
        self.assertIn("송도 측정소가 잰 값은 미세먼지 35㎍/㎥(「보통」)입니다", text)
        text = say("지금 부평구 미세먼지 어때?")
        self.assertIn("초미세먼지를 잰 측정소 2곳 가운데 가장 높은 곳은 삼산(40㎍/㎥, 「나쁨」)입니다", text)  # 도로변은 대표로 쓰지 않는다
        self.assertNotIn("평균", text)
        self.assertTrue(say("분당 미세먼지 지금").startswith("지금 경기 성남시 분당구") or "분당구의" in say("분당 미세먼지 지금"))
        self.assertIn("서교동에는 측정소가 없어 서울 마포구 값으로", say("홍대 미세먼지 지금"))

    def test_country_and_ranking(self):
        self.assertIn("「보통」인 곳이", say("지금 미세먼지 어때?"))
        text = say("지금 미세먼지 제일 심한 곳은?")
        self.assertIn("가장 높은 측정소는 인천 부평구 삼산이고, 40㎍/㎥(「나쁨」)", text)
        self.assertIn("「나쁨」 이상인 측정소는 1곳", text)
        self.assertIn("가장 낮은 측정소는 전남광주 여수시 여수", say("지금 공기 제일 좋은 곳은?"))

    def test_gwangju_and_jeonnam_are_told_apart(self):
        self.assertIn("광주의 공기는 지금", say("광주 미세먼지 어때?"))
        self.assertIn("34㎍/㎥", say("광주 미세먼지 어때?"))
        self.assertIn("전남의 공기는", say("전남 미세먼지 지금"))
        self.assertIn("9㎍/㎥", say("전남 미세먼지 지금"))
        self.assertIn("내일 광주는", say("내일 광주 미세먼지"))
        self.assertIn("이름이 같은 곳이 여럿", say("중구 미세먼지 지금"))

    def test_forecast(self):
        text = say("내일 부평 미세먼지")
        self.assertIn("예보는 구나 시마다 나오지 않아 인천 전체로 답합니다. 내일 인천은 초미세먼지 「나쁨」, 미세먼지 「보통」으로 예보됐습니다.", text)
        self.assertIn("「나쁨」 이상일 것으로 예보된 곳은 인천입니다", say("내일 미세먼지 어때?"))
        self.assertIn("영서는 초미세먼지와 미세먼지 모두 「보통」, 영동은 초미세먼지 「좋음」", say("내일 강릉 미세먼지"))
        self.assertIn("내일까지만", say("모레 미세먼지"))
        self.assertIn("내일까지만", say("내일모레 서울 미세먼지 어때?")[:40])
        self.assertIn("내일 인천은", say("12월 30일 인천 미세먼지"))
        self.assertFalse(ask("새해 첫날 미세먼지 어때?")["됨"])
        self.assertIn("내일 서울은", say("내일 서울이랑 인천 미세먼지"))
        self.assertTrue(any("바람이 약해" in x for x in ask("내일 인천 미세먼지")["메모"]))

    def test_today_says_both(self):
        text = say("오늘 서울 미세먼지 어때?")
        self.assertIn("지금", text)
        self.assertIn("오늘 하루 서울은 초미세먼지와 미세먼지 모두 「보통」으로 예보됐습니다", text)

    def test_leaves_the_past_to_the_yearly_record(self):
        for q in ("부평구 미세먼지 줄었어?", "미세먼지가 가장 심한 지역은?", "2024년 겨울 미세먼지", "어제 미세먼지 어땠어?", "이번 겨울 미세먼지 심해?", "12월 20일 미세먼지", "서울 미세먼지 심한 편이야?", "미세먼지 부평구가 연수구보다 심해?", "공기청정기 추천", "지금 홍대 붐벼?"):
            self.assertIsNone(ask(q), q)

    def test_without_values(self):
        self.assertFalse(ask("지금 미세먼지 어때?", files={"ev/places.json": NAMES})["됨"])
        self.assertIsNone(ask("부산 미세먼지", files={"ev/places.json": NAMES}))  # 지난 기록이 대신 답한다
        self.assertFalse(ask("지금 미세먼지 어때?", at=T + timedelta(hours=3))["됨"])
        self.assertFalse(ask("근처 미세먼지 지금")["됨"])

    def test_board(self):
        f = live.Files()
        for k, v in FILES.items():
            f.put(k, json.dumps(v))
        b = air.board(f, T)["미세먼지"]
        self.assertEqual(b["단계"], [["매우 나쁨", 0], ["나쁨", 1], ["보통", 3], ["좋음", 3]])
        self.assertEqual((b["곳"], b["시도"][0]), (7, ["인천", 1, 0, 1, 0, 40]))
        self.assertEqual(b["내일"]["날"], "2026-12-30")
        self.assertEqual(air.dated("31일 미세먼지", date(2026, 12, 29)), "모레 미세먼지")


if __name__ == "__main__":
    unittest.main()
