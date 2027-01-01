"""활용신청을 받아 여는 자료: 출산 · 혼인, 전국 응급실, 환율, 대학, 오피스텔 · 빌라 월세. 값은 지어냈다."""

import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest import mock

import pandas as pd

from analyst.ask import births, births_town, facts, live, rooms, town, web
from facts import openapi
from part5_money import small
from part5_money.realty_fetch import Refused
from tests.test_ask_money import money
from tests.test_ask_page import TODAY, full
from tests.test_births_town import sheet as cradle
from tests.test_facts import sheet
from tests.test_live import T as NOW
from tests.test_town import fake as towns

SIDES = ["서울", "부산", "대구", "인천", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "경북", "경남", "제주"]


class HospitalNameTest(unittest.TestCase):
    def test_name_without_its_foundation(self):
        for name, want in (("의료법인 (한성의료재단)동의병원", "동의병원"), ("의료법인한성의료재단 동의병원", "동의병원"), ("의료법인 한성의료재단 )동의병원", "동의병원"), ("의료법인 길의료재단 길병원", "길병원"), ("(의)한성재단 한성병원", "한성재단 한성병원"), ("서울대학교병원", "서울대학교병원")):
            self.assertEqual(openapi.short(name), want)


def people():
    years = [str(y) for y in range(2000, 2026)]
    down = lambda top, step: {y: round(top - step * i, 3) for i, y in enumerate(years)}  # noqa: E731
    yearly = {"합계출산율": {"전국": down(1.5, .03)} | {s: down(1.4 + i / 100, .03) for i, s in enumerate([*SIDES, "광주", "전남"])},
              "출생아": {"전국": {y: 600_000 - 14_000 * i for i, y in enumerate(years)}, "인천": {y: 30_000 - 600 * i for i, y in enumerate(years)}},
              "혼인": {"전국": {y: 300_000 - 3_000 * i for i, y in enumerate(years)}}, "이혼": {"전국": {y: 100_000 for y in years}}, "사망": {"전국": {y: 250_000 + 5_000 * i for i, y in enumerate(years)}},
              "초혼 남": {"전국": down(34, 0)}, "초혼 여": {"전국": down(31.5, 0)}, "기대수명": {"전국": {y: 76 + .3 * i for i, y in enumerate(years)}}}
    months = [f"{p.year}{p.month:02d}" for p in pd.period_range("2023-11", "2026-10", freq="M")]
    monthly = {k: {s: {m: n * (11 if m[:4] == "2026" else 10) for m in months} for s, n in [("전국", 2000), *((s, 100 + i) for i, s in enumerate([*SIDES, "전남광주"]))]} for k in ("출생아", "혼인", "이혼", "사망")}
    return {"해": yearly, "달": monthly}


def coming_births():
    v = lambda guess, have, past: {"예상(%)": guess, "지난 열두 달": have, "앞으로 열두 달": round(have * (1 + guess / 100)), "지난 변화(%)": past}  # noqa: E731
    return {"출처": "국가데이터처 인구동향조사(KOSIS)", "기준": "2026-10", "끝": "2027-10", "잰 달": 120, "폭": {"전국": 7.9, "시도": 8.5}, "지난 예측": [["2024-10", 6.6, 7.7], ["2025-10", 3.2, 12.8]],
            "곳": {"전국": v(2.1, 284068, 12.8), "서울": v(4.6, 52084, 16.5), "인천": v(1.5, 18511, 12.3)}}


def schools():
    rows = {"1": ["인하대학교", "대학", "인천", "사립", "본교", "대학교"], "2": ["서울대학교", "대학", "서울", "국립", "본교", "대학교"], "3": ["서울과학기술대학교", "대학", "서울", "국립", "본교", "대학교"],
            "4": ["작은대학교", "대학", "인천", "사립", "본교", "대학교"], "5": ["인하공업전문대학", "전문대학", "인천", "사립", "본교", "전문대학"], "6": ["국립강원대학교", "대학", "강원", "국립", "본교", "대학교"], "7": ["국립강원대학교", "대학", "강원", "국립", "제2캠퍼스", "대학교"]}
    job = {"1": [68.5, 2961, 2029], "2": [70.0, 2000, 1400], "3": [75.0, 2000, 1500], "4": [100.0, 10, 10], "5": [80.0, 1000, 800], "6": [60.0, 1000, 600], "7": [50.0, 400, 200]}
    return {"해": 2025, "학교": rows, "값": {"취업률": job, "충원율": {k: [90.0 + int(k), 1000, 900 + 10 * int(k)] for k in rows}, "경쟁률": {k: [5.0 + int(k)] for k in rows}, "중도탈락률": {k: [int(k), 1000, 10 * int(k)] for k in rows}}}


def rents():
    v = lambda n: {"오피스텔 작은": [100, 50 + n, 1000, 60, 9000], "오피스텔 큰": [3, None, None, 2, None], "빌라 작은": [200, 40 + n, 500, 80, 8000], "빌라 큰": [50, 70, 2000, 90, 15000], "모두 작은": [300, 45 + n, 700, 140, 8500], "모두 큰": [53, 70, 2000, 92, 15000]}  # noqa: E731
    return {"칸": small.COLS, "시도": {"인천": {"날": "2026-12-28", "모두": v(0), "구": {"부평구": v(5), "연수구": v(20)}, "동": {"부평구": {"부평동": v(6), "산곡동": v(-3)}, "연수구": {"송도동": v(30)}}}}}


def opened():
    won = {f"{p}": {"달러": 1300.0 + i, "엔": 900.0 + i} for i, p in enumerate(pd.period_range("2025-12", "2026-11", freq="M"))}
    return {"인구동향": people(), "대학": schools(), "환율": {"달": won, "날": {"2026-12-22": {"달러": 1337.2, "엔": 827.0}, "2026-12-23": {"달러": 1337.6, "엔": 827.6}}},
            "응급실": {"날": "2026-12-28", "곳": [["부평큰병원", "권역응급의료센터", "인천 부평구", "부평구", 126.7, 37.45], ["신고병원", "응급실운영신고기관", "인천 부평구", "부평구", 126.7, 37.45], ["먼병원", "지역응급의료기관", "서울 강남구", "강남구", 127.5, 37.45]]}}


class AnswerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()
        with tempfile.TemporaryDirectory() as d:
            cls.data.town = town.Town(json.loads(json.dumps(towns(d))))
        cls.data.money = money()
        cls.data.live = live.Files()
        for k, v in ((facts.SHEET, sheet(cls.data.town)), (facts.OPEN, opened()), (rooms.SHEET, rents()), (births.AHEAD, coming_births()), (births_town.SHEET, cradle())):
            cls.data.live.put(k, json.dumps(v))
        cls.data.live.put("ask/around.json", "")
        cls.data.live.put("ask/lines_ahead.json", "")  # 여러 지표의 앞날이 없을 때의 답을 본다. 있을 때는 test_lines_ahead.py
        cls.real, web.now_kst = web.now_kst, lambda: NOW

    @classmethod
    def tearDownClass(cls):
        web.now_kst = cls.real

    def check(self, ok, *pairs):
        for q, want in pairs:
            r = web.reply(q, self.data, TODAY)
            json.dumps(r, allow_nan=False)
            self.assertEqual(r["됨"], ok, f"{q} → {r['답']}")
            self.assertIn(want, r["답"], q)

    def test_births(self):
        self.check(True, ("출산율이 어떻게 변했어?", "2025년 합계출산율은 0.75명입니다. 2024년(0.78명)보다 0.03명 내렸습니다"), ("출산율이 가장 높은 시도는?", "가장 높은 시도는 전남"), ("출산율 가장 낮은 지역", "가장 낮은 시도는 서울"),
                   ("부평구 출산율", "2025년 인천 부평구의 합계출산율은"), ("올해 혼인 건수 작년보다 늘었어?", "1월부터 10월까지 220,000건입니다. 2025년 같은 때(200,000건)보다 10.0% 늘었습니다"),
                   ("10월에 아기 몇 명 태어났어?", "2026년 10월 태어난 아기는 22,000명"), ("출생아보다 사망자가 더 많아?", "사망자가 125,000명 더 많습니다"), ("평균 결혼 나이는?", "남자 34.0세, 여자 31.5세"),
                   ("올해 출산율은?", "올해 출산율은 아직 나오지 않아"), ("광주 올해 출생아 수", "전남광주 전체로"), ("출산율이 가장 높았던 해는?", "합계출산율이 가장 높았던 해는 2000년"), ("왜 출산율이 낮아?", "이 자료로 알 수 없고"))
        self.check(True, ("최근 10년간 우리나라 출산율과 혼인 건수가 어떻게 변했어?", "합계출산율은 2015년"), ("최근 10년간 우리나라 출산율과 혼인 건수가 어떻게 변했어?", "혼인은 2015년"), ("출산율 5년 동안 얼마나 변했어?", "합계출산율은 2020년"))
        self.check(False, ("내년 혼인 건수 예상", "태어날 아기 수만 한 해 앞까지"), ("1950년 출산율", "2000년부터 2025년까지"))

    def test_births_ahead(self):
        """앞날은 태어날 아기 수만, 빗나가는 폭과 함께 말한다. 없는 곳과 먼 앞날은 그렇다고 밝힌다."""
        self.check(True, ("내년에 아기가 더 많이 태어날까?", "2026년 11월부터 2027년 10월까지 열두 달 동안 태어날 아기는 290,000명쯤으로, 지난 열두 달보다 2.1% 많을"), ("내년에 아기가 더 많이 태어날까?", "늘지 줄지도 틀릴 수"),
                   ("내년에 아기가 더 많이 태어날까?", "실제로는 12.8% 늘었습니다"), ("내년 출산율 예상", "태어날 아기 수로 답합니다"), ("10년 뒤 출산율은?", "앞으로 열두 달로 답합니다"), ("부평구 내년 출생아 수 예상", "인천 전체로"),
                   ("서울이랑 인천 내년에 아기 몇 명 태어날까?", "서울 54,500명쯤, 인천 18,800명쯤"), ("광주 앞으로 아기 태어나는 수 늘까?", "전국으로 답합니다"), ("서울이랑 광주 내년에 아기 몇 명 태어날까?", "광주는 이어진 자료가 짧아"))

    def test_other_questions_keep_their_answers(self):
        for q in ("신혼부부 살기 좋은 동네", "부평구에 카페 몇 곳 있어?", "인천 집값", "우리나라 인구 1년 사이 얼마나 줄었어?"):
            self.assertNotIn("KOSIS", str(web.reply(q, self.data, TODAY).get("메모")), q)

    def test_emergency_outside_incheon(self):
        self.check(True, ("부평구에 응급실 어디 있어?", "응급실은 1곳입니다. 부평큰병원(권역응급의료센터)"), ("부평구 응급실", "신고한 병원도 1곳"), ("강남구 응급실 어디 있어?", "먼병원"), ("인천에서 응급실이 먼 동네", "응급실이 가장 먼 동네는"))
        self.check(True, ("서울에 응급실 많은 구 어디야", "응급실이 가장 많은 곳은 강남구(1곳)입니다"), ("응급실 제일 많은 도시", "가장 많은 곳은 서울"), ("응급실 없는 구 어디야", "하나도 없는 곳은"), ("응급실 가장 적은 구", "응급의료기관이 하나도 없는 곳은"))
        self.check(False, ("내 주변 응급실", "어느 동네의 응급실인지"))

    def test_college(self):
        self.check(True, ("인하대 취업률은?", "인하대의 취업률은 68.5%입니다. 취업 대상자 2,961명 가운데 2,029명"), ("취업률이 가장 높은 대학은?", "서울과학기술대"), ("서울대 취업률", "서울대의 취업률은 70.0%"), ("전문대 취업률 순위", "인하공업전문대"),
                   ("인하대랑 서울대 취업률 비교", "서울대가 더 높습니다"), ("강원대 취업률", "제2캠퍼스는 50.0%"), ("인하대 경쟁률", "6.0 대 1"), ("지역별 대학 취업률", "가장 높은 곳은"), ("신입생을 가장 못 채운 대학은?", "충원율이 가장 낮은"))
        self.check(True, ("전국 대학 평균 취업률은?", "4년제 대학의 취업률은 모두 합쳐"), ("대학별 취업률과 졸업 후 진로 비교", "진학하거나 취업했는지는 자료에 없습니다"))
        self.check(False, ("인하대 등록금 얼마야?", "등록금과 입학 점수"), ("없는대 취업률", "찾지 못했습니다"), ("대학 취업률 추이", "해마다 어떻게 변했는지는"), ("간호학과 취업률", "학과나 계열마다의 값은 없고"))

    def test_college_by_owner(self):
        """「경쟁률 낮은 국립대 어디야」에 그 이름의 대학을 찾지 못했다고 하던 것."""
        self.check(True, ("취업률 제일 높은 국립대", "취업률이 가장 높은 국립 4년제 대학은 서울과학기술대"), ("사립대 취업률 순위", "그다음은 인하대(68.5%)입니다. 2곳을 비교했고"), ("취업률 높은 국공립 대학", "국공립 4년제 대학은"), ("지방대 취업률", "지역마다 합치면"))

    def test_college_half_received(self):
        """받다 만 자료로는 순위와 평균을 말하지 않는다."""
        d = opened()
        n = d["대학"]
        n["덜"], first = True, next(iter(n["값"]["취업률"]))
        n["값"]["취업률"] = {first: n["값"]["취업률"][first]}
        self.data.live.put("ask/open.json", json.dumps(d))
        try:
            self.check(False, ("취업률이 가장 높은 대학은?", "아직 받는 중이라 순위나 평균을"), ("지역별 대학 취업률", "아직 받는 중"))
        finally:
            self.data.live.put("ask/open.json", json.dumps(opened()))

    def test_rooms(self):
        self.check(True, ("부평구 오피스텔 월세 얼마야?", "인천 부평구에서 오피스텔 월세는 55만 원(보증금 1,000만 원)입니다"), ("부평역 원룸 월세", "인천 부평구 부평동에서"), ("부평구 빌라 전세 얼마야?", "빌라 전세 보증금은 8,000만 원"), ("송도 오피스텔 월세", "연수구 송도동에서"),
                   ("인천에서 원룸 월세가 가장 싼 동네는?", "부평구 산곡동(42만 원)"), ("인천 월세 50만 원 이하 원룸", "50만 원 이하인 동은 3곳 가운데 1곳"), ("보증금 500에 월세 50 되는 동네 인천에 있어", "보증금 500만 원에 월세 50만 원이면, 오피스텔과 빌라의 월세 중간값이 이 안에 드는 동은 3곳 가운데 1곳입니다. 싼 곳부터 부평구 산곡동(42만 원, 보증금 700만 원)입니다"), ("부평구 오피스텔 집값 얼마야", "팔린 값은 아파트만 있어 월세로 답합니다"), ("보증금 500 월세 50 인천 어디 살까", "이 안에 드는 동은 3곳 가운데 1곳"), ("인천에서 혼자 살기 싼 동네", "가장 싼 동은 부평구 산곡동(42만 원)"), ("부평구 자취방 월세", "단독주택의 원룸은 자료에 없습니다"))
        self.assertNotIn("오피스텔", web.reply("부평구 아파트 전세", self.data, TODAY)["답"])

    def test_cheapest_city_is_not_a_county(self):
        """「월세 제일 싼 시」에 군을 답하지 않는다."""
        d = rents()
        gu = d["시도"]["인천"]["구"]
        gu |= {"강화군": {k: [v[0], v[1] and v[1] - 20, *v[2:]] for k, v in gu["부평구"].items()}, "옹진군": gu["부평구"]}
        self.data.live.put(rooms.SHEET, json.dumps(d))
        try:
            self.check(True, ("인천에서 월세 제일 싼 시", "가장 싼 시나 구는 부평구(50만 원)입니다. 그다음은 연수구(65만 원)입니다. 계약이 10건 이상인 2곳"), ("인천에서 월세 제일 싼 군", "가장 싼 군은 강화군(30만 원)입니다"),
                       ("인천에서 월세 제일 싼 구", "가장 싼 구는 부평구(50만 원)입니다"), ("인천에서 월세 제일 싼 시군구", "가장 싼 시군구는 강화군(30만 원)입니다"))
        finally:
            self.data.live.put(rooms.SHEET, json.dumps(rents()))

    def test_rent_went_up_or_down(self):
        """월세가 올랐는지 물으면 지금 값만 말하지 않는다. 흔들림보다 작은 변화는 올랐다고 잘라 말하지 않는다."""
        d = rents()
        up = lambda w, j=(None, 3, None): {k: [*w, *j] for k in ("모두 작은", "오피스텔 작은", "빌라 작은")}  # noqa: E731
        one = lambda **gu: {"까지": "202612", "모두": up((3.0, 900, .2), (-2.0, 90, .4)), "구": gu, "동": {"부평구": {"부평동": up((4.1, 40, .7)), "산곡동": up((1.0, 22, .9)), "갈산동": up((-2.4, 30, .6))}}}  # noqa: E731
        d["시도"]["인천"]["변화"] = one(부평구=up((3.4, 300, .3), (1.2, 40, .5)), 연수구=up((.2, 200, .3)), 계양구=up((-1.9, 80, .5)))
        self.data.live.put(rooms.SHEET, json.dumps(d))
        try:
            self.check(True, ("부평구 원룸 월세 작년보다 올랐어?", "인천 부평구의 오피스텔과 빌라 월세는 1년 사이 3.4% 올랐습니다. 월세의 지금 중간값이 50만 원(보증금 700만 원)이니, 한 달에 2만 원쯤 오른 셈입니다."), ("부평구 원룸 월세 작년보다 올랐어?", "인천 전체는 3.0% 올랐습니다"),
                       ("연수구 오피스텔 월세 올랐어?", "1년 사이 거의 그대로였습니다"), ("산곡동 오피스텔 월세 올랐어?", "1.0%쯤 올랐지만 뚜렷하지는 않습니다"), ("송도 오피스텔 월세 올랐어?", "송도동에는 두 해에 모두 계약된 집이 모자라 연수구 전체로 답합니다"),
                       ("인천에서 월세가 가장 많이 오른 구", "가장 많이 오른 곳은 부평구(+3.4%)입니다. 뚜렷하게 오른 곳은 여기뿐입니다"), ("인천에서 월세 떨어진 구 어디야", "가장 많이 내린 곳은 계양구(-1.9%)"), ("부평구에서 월세 떨어진 동네", "가장 많이 내린 동은 갈산동(-2.4%)"),
                       ("부평구랑 연수구 원룸 월세 어디가 더 올랐어", "부평구가 더 많이 올랐습니다. 부평구는 3.4% 올랐고, 연수구는 거의 그대로였습니다"), ("부평구 원룸 전세랑 월세 중에 뭐가 더 올랐어", "월세가 더 올랐습니다"),
                       ("부평구 원룸 월세 3년 전보다 올랐어?", "자료가 2025년 1월부터 있어 1년 사이의 변화로 답합니다"), ("부평구 원룸 월세 왜 올랐어", "까닭은 이 자료로 알 수 없어 얼마나 오르내렸는지만 답합니다"), ("앞으로 부평구 원룸 월세 오를까?", "오를지 내릴지는 예상하지 않아, 지난 1년의 변화로 답합니다"),
                       ("부평구 오피스텔 월세 얼마야?", "오피스텔 월세는 55만 원"))
        finally:
            self.data.live.put(rooms.SHEET, json.dumps(rents()))

    def test_same_building_pairs(self):
        """새 건물이 들어서 중간값이 오른 것을 오른 것으로 보지 않고, 보증금을 올리고 월세를 내린 계약을 내린 것으로 보지 않는다."""
        rows = [("28237", ym, "부평동", f"집{n}", 30.0 + n % 2, won, dep) for n in range(30) for ym, won, dep in (("202503", 50, 1000), ("202603", 48, 1400 + 618))]
        rows += [("28237", "202604", "부평동", f"새집{n}", 30.0, 90, 1000) for n in range(40)]
        d = pd.DataFrame(rows, columns=["code", "ym", "dong", "unit", "m2", "won", "deposit"])
        got = small.moves({"오피스텔": d, "빌라": d.iloc[:0]}, {"28237": "부평구"}, pd.Period("202612", "M"))
        v = got["구"]["부평구"]["모두 작은"]
        self.assertEqual([v[1], *v[3:]], [30, None, 0, None])
        self.assertAlmostEqual(v[0], (48 + 2018 * .005) / 55 * 100 - 100, places=1)
        self.assertEqual(got["동"]["부평구"]["부평동"]["오피스텔 작은"][1], 30)
        self.assertEqual(small.shift(pd.Series([.1] * 19))[0], None)

    def test_rooms_side_by_side(self):
        """둘을 물었는데 하나만 답하지 않는다."""
        self.check(True, ("원룸 구하는데 부평이랑 송도 중에 어디가 더 싸", "부평구가 더 쌉니다. 부평구 50만 원, 연수구 송도동 75만 원으로 25만 원 차이입니다. 오피스텔만 보면 부평구 55만 원, 연수구 송도동 80만 원이고, 빌라만 보면"),
                   ("원룸 월세 부평구랑 송도 어디가 비싸", "연수구 송도동이 더 비쌉니다"), ("부평동, 산곡동, 송도동 오피스텔 월세 비교", "부평구 산곡동이 47만 원으로 가장 쌉니다. 그다음은 부평구 부평동(56만 원), 연수구 송도동(80만 원)"),
                   ("부평구랑 연수구 빌라 전세 어디가 싸", "부평구, 연수구의 빌라 전세 보증금은 8,000만 원으로 같습니다"), ("산곡 오피스텔 월세", "부평구 산곡동에서 오피스텔 월세는 47만 원"),
                   ("부평구 오피스텔 월세랑 전세 얼마", "오피스텔 전세 보증금은 9,000만 원"), ("오피스텔이랑 빌라 월세 어디가 싸 부평구", "빌라 월세는 45만 원"), ("인천 빌라 전세 8천만원 이하 동네", "8,000만 원 이하인 동은 3곳 가운데 3곳"))
        self.assertEqual(web.reply("부평구, 송도동, 산곡동 오피스텔 월세 비교", self.data, TODAY)["한줄"], "오피스텔 월세는 부평구 산곡동이 47만 원으로 가장 쌉니다.")
        self.check(False, ("없는데랑 저기랑 원룸 월세 비교", "어느 동네를 비교할지"), ("가람대 나래대 월세", "어느 동네인지는 알 수 없습니다"))

    def test_side_by_side_and_cash(self):
        self.check(True, ("부평구랑 강남구 응급실 비교", "응급실은 인천 부평구 1곳, 서울 강남구 1곳으로 같습니다"), ("일본 돈 1만엔이면 얼마야", "10,000엔은 82,760원입니다. 12월 23일 환율(100엔에 827.6원)"), ("100달러면 한국 돈으로 얼마", "100달러는 133,760원"))
        for q in ("전기차 제일 많은 시도", "전기차 제일 많은 도"):
            self.check(True, (q, "전국의 시도 가운데 전기차가 가장 많은 곳은"))
        a = web.reply("인천이랑 서울 전기차 어디가 많아", self.data, TODAY)["답"]
        self.assertRegex(a, r"전기차는 인천에 [\d,]+대, 서울에 [\d,]+대 등록")

    def test_joined_city_names(self):
        self.assertEqual(web._old_names({"답": "전남광주 북구와 전남광주 여수시, 전남광주 전체, 전남광주 시군구", "줄": ["| 전남광주 광산구 |"]}), {"답": "광주 북구와 전남 여수시, 전남광주 전체, 전남광주 시군구", "줄": ["| 광주 광산구 |"]})

    def test_won_today(self):
        self.check(True, ("달러 환율 작년보다 올랐어?", "달러 환율은 2025년 12월 마지막 날(1,300.0원)보다 37.6원(2.9%) 올랐습니다. "), ("환율 지난달보다 내렸어?", "2026년 11월 마지막 날(1,311.0원)보다"), ("지난달 환율", "2026년 11월 마지막 날의 환율은"))
        self.check(True, ("달러 지금 얼마예요", "1달러에 1,337.6원"), ("환율 얼마야?", "12월 23일 환율은 1달러에 1,337.6원입니다. 바로 앞 날(12월 22일)보다 0.4원 올랐습니다"), ("엔화 환율", "100엔에 827.6원"), ("올해 환율 어땠어?", "2026년 원/달러 환율은 38원 올랐습니다"), ("2026년 3월 환율", "1달러에 1,303.0원"))
        self.check(True, ("달러 올랐어?", "달러 환율은 지난달 마지막 날(1,311.0원)보다 26.6원(2.0%) 올랐습니다. "), ("원화 가치 떨어졌어?", "그래서 달러 환율로 답합니다. 달러 환율은 지난달 마지막 날"))  # 2019년부터의 변화로 답하던 것
        one = {"달": {"2026-11": {"달러": 1341.1}, "2026-12": {"달러": 1336.7}}, "날": {d: {"달러": v} for d, v in (("2026-12-18", 1349.9), ("2026-12-24", 1338.2), ("2026-12-28", 1335.4), ("2026-12-29", 1336.7))}}
        for q, want in (("지난주 달러 올랐어?", "지난주 마지막 날(2026-12-24)의 달러 환율은 1,338.2원으로, 그 앞 주 마지막 날(1,349.9원)보다 11.7원(0.9%) 내렸습니다"), ("이번주 환율 떨어졌어?", "지난주 마지막 날(1,338.2원)보다 1.5원(0.1%) 내렸습니다"), ("지난주보다 달러 올랐어?", "지난주 마지막 날(1,338.2원)보다")):
            with mock.patch.object(facts, "won_months", return_value=pd.Series([1341.1, 1336.7], index=pd.period_range("2026-11", periods=2, freq="M"))):
                self.assertIn(want, facts.won(q, {}, None, date(2026, 12, 29), one)["답"], q)
        self.check(False, ("달러 왜 올랐어?", "왜 움직였는지는 이 자료로 알 수 없습니다"))
        for q in ("2026년 원달러 환율 평균", "올해 평균 환율 얼마야"):  # 한 해의 흐름만 말하고 평균은 말하지 않던 것
            self.check(True, (q, "2026년 원/달러 환율은 평균 1,308.6원쯤입니다(1달러 기준). 달마다 마지막 날의 값 12개를 평균한 것이라"), (q, "2025년 평균(1,414.6원)보다 105.9원 낮습니다"))
        self.check(True, ("이번 달 평균 환율", "2026년 12월 22일부터 23일까지 원/달러 환율은 평균 1,337.4원입니다"))
        self.check(False, ("내일 환율 오를까?", "앞으로의 환율은"), ("파운드 환율", "달러와 엔, 유로, 위안만"))


class CollectTest(unittest.TestCase):
    def test_kosis_reads_every_page(self):
        rows = [{"itmNm": "전국", "prdDe": str(y), "val": f"{y},000"} for y in range(3)]
        get = lambda url, p: json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 3, "items": {"item": rows[(p["pageNo"] - 1) * 2:p["pageNo"] * 2]}}}})  # noqa: E731
        self.assertEqual(openapi.kosis("k", 1, 9, get), {"전국": {"0": 0, "1": 1000, "2": 2000}})

    def test_long_births_leave_the_screen_table_short(self):
        """예측이 배울 달마다 값은 처음부터 모두 담고, 화면이 읽는 표에는 최근 세 해만 둔다."""
        months = [f"{y}{m:02d}" for y in range(2015, 2026) for m in range(1, 13)]
        sides = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주"]

        def get(url, ask):
            n, many = ask["STAT_JIPYO_ID"], ask["SRV_RN"]
            monthly = {i for pair in openapi.MONTHLY.values() for i in pair}
            whole = {p[0] for p in openapi.MONTHLY.values()} | set(openapi.YEARLY.values())
            when = (months if n in monthly else [str(y) for y in range(2000, 2026)])[-many:]
            items = [{"itmNm": s, "prdDe": w, "val": "0.8" if n == 13 else "100"} for s in (["전국"] if n in whole else sides) for w in when]
            return json.dumps({"response": {"header": {"resultCode": "00"}, "body": {"totalCount": len(items), "items": {"item": items}}}})

        long = {}
        out = openapi.people("열쇠", get, long)
        self.assertEqual({k: len(v["서울"]) for k, v in long.items()}, {"출생아": 132, "혼인": 132})
        self.assertEqual(out, openapi.people("열쇠", get))
        self.assertEqual(sorted(out["달"]["출생아"]["전국"])[0], "202301")

    def test_college_goes_on_after_the_daily_limit(self):
        left = [4]
        school = "".join(f"<item><schlId>{n}</schlId><schlKrnNm>가{n}대학교</schlKrnNm><schlDivCd>02</schlDivCd><schlDivNm>대학</schlDivNm><znNm>인천</znNm><estbDivNm>사립</estbDivNm><clgcpDivNm>본교</clgcpDivNm><schlKndNm>대학교</schlKndNm></item>" for n in range(3))
        ok = "<response><header><resultCode>00</resultCode></header><body><items>{}</items></body></response>"

        def get(url, p):
            if url == openapi.SCHOOLS:
                return ok.format(school)
            left[0] -= 1
            if left[0] < 0:
                raise Refused("HTTP 429")
            return ok.format("<item><indctVal1>200</indctVal1><indctVal2>50</indctVal2><indctVal3>100</indctVal3><indctVal4>" + ("50" if "Employment" in url else "25") + "</indctVal4></item>")

        got, why = openapi.colleges("k", {}, get, workers=1)
        self.assertTrue(got["덜"] and why)
        self.assertEqual(got["값"]["취업률"]["0"], [50.0, 100, 50])
        left[0] = 100
        got, why = openapi.colleges("k", got, get, workers=1)
        self.assertEqual((why, got.get("덜"), len(got["값"]["중도탈락률"])), ("", None, 3))

    def test_won_keeps_what_it_got(self):
        n = [0]

        def get(key, day):
            n[0] += 1
            if n[0] > 12:
                raise TimeoutError
            return "[]" if day == "2026-12-25" else json.dumps([{"result": 1, "cur_unit": "USD", "deal_bas_r": "1,335.4"}])

        got = {}
        self.assertEqual(openapi.won("k", got, date(2026, 12, 28), get, rest=0), "TimeoutError")
        self.assertEqual(got["날"]["2026-12-28"], {"달러": 1335.4})
        self.assertNotIn("2026-12-25", got["날"])
        self.assertIn("2026-11", got["달"])
        with self.assertRaises(Refused):
            openapi.won("k", {}, date(2026, 12, 28), lambda *_: '[{"result": 3}]', rest=0)

    def test_small_rent(self):
        """갱신 계약과 아주 싼 건물은 빼고, 보증금 5,000만 원이 넘는 월세는 월세에 넣지 않는다."""
        def item(name, won, deposit, kind="신규", m2="30"):
            return f"<item><umdNm>부평동</umdNm><jibun>1</jibun><offiNm>{name}</offiNm><mhouseNm>{name}</mhouseNm><excluUseAr>{m2}</excluUseAr><monthlyRent>{won}</monthlyRent><deposit>{deposit}</deposit><contractType>{kind}</contractType></item>"
        body = "".join([item("가", 50, "1,000")] * 3 + [item("가", 10, "9,000"), item("가", 90, 500, "갱신"), item("공공", 5, 100), item("나", 0, "8,000")])
        get = lambda url, p: f"<response><header><resultCode>000</resultCode></header><body><items>{body}</items><totalCount>7</totalCount></body></response>"  # noqa: E731
        with tempfile.TemporaryDirectory() as d:
            store, today, left = Path(d), datetime(2026, 12, 28), dict.fromkeys(small.URL, 1000)
            self.assertEqual(small.update(store, {"28237": "부평구"}, "k", today, left, get), [])
            self.assertTrue(small.complete(store, {"28237": "부평구"}, today))
            self.assertEqual(left["빌라"], 1000 - 24)
            s = small.summary(store, {"28237": "부평구"}, today)
        lost = set()

        def shaky(url, p):  # 달마다 처음 한 번은 연결이 끊긴다
            if (url, p["DEAL_YMD"]) not in lost:
                lost.add((url, p["DEAL_YMD"]))
                raise OSError("끊김")
            return get(url, p)
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(small.update(Path(d), {"28237": "부평구"}, "k", today, dict.fromkeys(small.URL, 1000), shaky), [])
            self.assertTrue(small.complete(Path(d), {"28237": "부평구"}, today))
        self.assertEqual(s["동"]["부평구"]["부평동"]["오피스텔 작은"], [39, 50, 1000, 13, 8000])
        self.assertEqual(s["모두"]["모두 작은"][0], 78)


if __name__ == "__main__":
    unittest.main()
