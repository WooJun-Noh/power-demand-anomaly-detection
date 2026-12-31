"""축제 · 장날 · 도서관 · 박물관. 값은 지어냈다."""

import json
import unittest
from datetime import date, datetime
from types import SimpleNamespace

import pandas as pd

from analyst import cards, stage
from analyst.ask import home, rooms, town, visit, woods
from facts import visit as build
from tests.test_people import OPEN, SPOTS, made

NOW = datetime(2026, 12, 31, 14, 0)  # 목요일
FAIRS = [["구름축제", "2026-01-10", "2026-01-20", "강원 강릉시", "구름공원", "구름 만들기", "033-000-0000"],
         ["제3회 별빛축제", "2026-12-20", "2027-01-17", "인천 연수구", "별빛공원", "불빛 길", "032-000-0000"],
         ["바람개비축제", "2027-01-02", "2027-01-03", "강원 강릉시", "바람마당", "바람개비 만들기", ""],
         ["새봄꽃축제", "2026-04-10", "2026-04-12", "인천 연수구", "꽃길", "꽃 구경", ""]]
MARKETS = [["구름장", "강원 강릉시", "구름동", "27", 120, 1, 128.9, 37.7, 1], ["노을시장", "인천 연수구", "노을동", "16", 80, 0, 126.6, 37.4, 1], ["한결시장", "인천 연수구", "한결동", "", 200, 1, 126.6, 37.4, 1]]
LIBRARIES = [["한결도서관", "인천 연수구", "공", "0900-2200", "0900-1700", "0900-1700", "0HMN", "매주 월요일, 법정공휴일", 300, "032-111-1111", 126.6, 37.4, "2026-05"],
             ["노을작은도서관", "인천 연수구", "작", "1000-1800", "", "", "56", "토, 일", 20, "", 126.6, 37.4, "2026-05"],
             ["새벽도서관", "인천 연수구", "공", "0900-1800", "0900-1700", "0900-1700", "?", "둘째 월요일", 100, "", 126.6, 37.4, "2026-05"]]
MUSEUMS = [["구름박물관", "인천 연수구", "공립", "0900-1800", "0900-1800", "0MN", "매주 월요일, 1월 1일, 설날, 추석", 0, "032-222-2222", 126.6, 37.4, "2026-05"],
           ["노을미술관", "인천 연수구", "사립", "1000-1900", "1000-1900", "1", "매주 화요일", 5000, "", 126.6, 37.4, "2026-05"]]
WOODS = [["구름자연휴양림", "강원 강릉시", "공유림", 1000, 1, "숲속의집, 야영데크", "033-111-1111", 128.9, 37.7, "2026-05"], ["노을자연휴양림", "강원 강릉시", "사유림", 0, 0, "물썰매장", "", 128.8, 37.7, "2026-05"],
         ["한결자연휴양림", "강원 강릉시", "국유림", None, 1, "휴양관", "", 128.7, 37.7, "2026-05"]]
SHEET = {"날": "2026-12-29", "축제": FAIRS, "시장": MARKETS}
CULTURE = {"날": "2026-12-29", "도서관": LIBRARIES, "박물관": MUSEUMS, "휴양림": WOODS}


class VisitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files = {rooms.SHEET: {"시도": {}}, "ask/facts.json": {"동": {"곳": SPOTS}}, "ask/open.json": OPEN, visit.SHEET: SHEET, visit.CULTURE: CULTURE}
        cls.data = SimpleNamespace(town=town.Town(json.loads(json.dumps(made()))), money={"nation": {}}, live=SimpleNamespace(get=files.get))

    def said(self, q, now=NOW):
        got = visit.reply(q, self.data, now)
        return got and got["답"]

    def test_festivals(self):
        for q, want in (("이번 주말 축제 어디서 해?", "이번 주말(1/2(토)~1/3(일))에 전국에서 열리는 축제는 2개입니다. 바람개비축제"), ("별빛축제 언제까지야?", "제3회 별빛축제는 지금 열리고 있습니다."),
                        ("바람개비축제 언제야?", "2027년 1월 2일(토)부터 1월 3일(일)까지 강원 강릉시 바람마당에서 열립니다. 2일 남았습니다."), ("구름축제 언제 해?", "다음 일정은 아직 올라와 있지 않습니다."),
                        ("강릉에 이번 주말 축제 있어?", "바람개비축제(강원 강릉시, 1/2(토)~1/3(일)) 하나입니다.")):
            self.assertIn(want, self.said(q), q)

    def test_market_days(self):
        for q, want in (("구름장 언제 서?", "끝자리가 2일과 7일인 날에 장이 섭니다. 다음 장날은 2027년 1월 2일(토)입니다."), ("노을시장 오늘 장날이야?", "장날인지 확실하지 않습니다."), ("한결시장 장날 언제야?", "장날이 따로 없이 날마다 여는 시장"),
                        ("강릉에 오일장 있어?", "오일장이 서는 곳은 구름장 하나")):
            self.assertIn(want, self.said(q), q)
        self.assertEqual(visit.next_fair("16", date(2026, 12, 31)), date(2027, 1, 1))  # 31일은 세지 않는다

    def test_open_hours(self):
        for q, want in (("연수구에 일요일에 여는 도서관 있어?", "문을 여는 도서관은 1곳입니다. 한결도서관(9:00~17:00)"), ("한결도서관 월요일에 해?", "월요일에 쉬는 것으로 올라 있습니다."), ("구름박물관 내일 열어?", "쉬는 것으로 올라 있습니다."),
                        ("연수구에 월요일에 여는 미술관은?", "노을미술관"), ("연수구에 무료 박물관 있어?", "구름박물관")):
            self.assertIn(want, self.said(q), q)
        self.assertIn("1곳은 여는지 자료로 알 수 없어 뺐습니다.", self.said("연수구에 일요일에 여는 도서관 있어?"))

    def test_open_on_a_holiday_without_a_place(self):
        many = [["책숲도서관", "강원 강릉시", "공", "0900-1800", "0900-1700", "0900-1700", "HMN" if n % 10 else "", "", 10, "", 128.9, 37.7, "2026-05"] for n in range(200)]
        old = CULTURE["도서관"]
        try:
            CULTURE["도서관"] = many
            self.assertIn("새해 첫날(1월 1일 금요일)에 공공도서관은 대부분 쉽니다. 여는지 알 수 있는 200곳 가운데 20곳이 문을 엽니다.", self.said("새해 첫날 도서관 열어?", datetime(2026, 12, 30, 14, 0)))
            self.assertIn("설날(2월 7일 일요일)에 공공도서관은 대부분 쉽니다.", self.said("설날에 도서관 열어?"))
            self.assertIn("크리스마스(12월 25일 토요일)", self.said("크리스마스에 도서관 문 여나"))
        finally:
            CULTURE["도서관"] = old

    def test_woods(self):
        said = lambda q: (woods.reply(q, self.data) or {}).get("답")  # noqa: E731
        for q, want in (("강원도 자연휴양림 어디 있어?", "강원에는 자연휴양림이 3곳 있습니다."), ("강원도 캠핑장 추천", "캠핑장만 따로 모은 자료는 없어 야영장이 있는 자연휴양림으로 답합니다. 강원에는 야영장이 있는 자연휴양림이 1곳"),
                        ("구름휴양림 입장료 얼마야?", "어른 입장료는 1,000원입니다. 묵을 수 있는 곳입니다."), ("한결자연휴양림 입장료", "어른 입장료는 자료로 알 수 없습니다."), ("강원 무료 휴양림", "입장료가 무료인 자연휴양림이 1곳 있습니다. 노을자연휴양림"),
                        ("연수구에서 가까운 휴양림은?", "자연휴양림이 없습니다. 연수구 한가운데에서 가장 가까운 곳은 한결자연휴양림(강원 강릉시,"), ("썰매장 있는 휴양림", "자료에 없습니다"), ("휴양림 예약 어떻게 해", "숲나들e(foresttrip.go.kr)")):
            self.assertIn(want, said(q) or "", q)
        for q in ("휴양림 근처 집값", "캠핑하기 추워?", "오늘 캠핑 가도 돼?"):
            self.assertIsNone(said(q), q)
        self.assertEqual([build.entry(x) for x in ("무료", "0원", "일반1000원+청소년600원", "어른(개인 2000원+단체 800원)", "숲속의집5인실(비수기90000원)", "성인3000원+집라인42000원", "입장료1000+주차료3000")], [0, 0, 1000, 2000, None, 3000, 1000])

    def test_other_questions_pass_by(self):
        for q in ("전통시장 근처 집값", "전력시장 가격 언제 올라?", "주식시장 오늘 열어?", "축제 때문에 전기 많이 써?", "인천 1월 날씨", "연수구 도서관 자리 있어?", "이번 주말 비 와?", "김장 언제 해?"):
            self.assertIsNone(self.said(q), q)

    def test_named_ones_do_not_need_my_town(self):
        """「내 동네」를 고른 사람에게도 이름을 말한 축제와 시장은 그대로 묻고, 「도서관」은 그 동네의 것을 묻는다."""
        self.assertEqual([home.mine(q) for q in ("산천어축제 언제야?", "모란시장 장날 언제야?", "이번 주말 축제 어디서 해?", "일요일에 여는 도서관 있어?")], [False, False, True, True])

    def test_no_file(self):
        data = SimpleNamespace(town=self.data.town, money={"nation": {}}, live=SimpleNamespace(get=lambda p: None))
        for q in ("이번 주말 축제 어디서 해?", "구름장 장날 언제야?", "연수구 도서관 몇 곳이야?"):
            self.assertIn("자료를 받지 못했습니다", visit.reply(q, data, NOW)["답"])

    def test_front_page(self):
        got = cards.outings(SHEET, NOW.date())
        self.assertEqual([got["주말"]["수"], got["앞 수"], got["장날"]["날"], got["장날"]["값"]], [2, 1, "2027-01-01", [["노을시장", "인천 연수구", 80]]])
        many = {"축제": [["가", f"2026-{m:02}-{d:02}", "2026-12-31", p, "", "", ""] for m in range(2, 12) for d in range(1, 21) for p in ("인천 연수구", "경기 수원시")]}
        self.assertEqual(stage.fairs(["인천 연수구", "경기 수원시 장안구", "강원 강릉시"], many, NOW.date()), [200, 200, 0])
        with self.assertRaises(ValueError):
            stage.fairs(["인천 연수구"], SHEET, NOW.date())


class BuildTest(unittest.TestCase):
    def test_where(self):
        for a, b in (("경기도 수원시 장안구 송죽동 1", "경기 수원시 장안구"), ("전라남도 여수시 중앙동", "전남광주 여수시"), ("세종특별자치시 한솔동", "세종"), ("서울특별시", ""), ("", "")):
            self.assertEqual(build.where(a), b)

    def test_old_wards_of_incheon(self):
        for n, text, want in (("인천 서구", "마전도서관 인천광역시 서구 원당대로 1", "인천 검단구"), ("인천 서구", "석남도서관 인천광역시 서구 서달로 1", "인천 서해구"), ("인천 중구", "영종도서관", "인천 영종구"), ("인천 중구", "율목도서관", "인천 제물포구"), ("인천 동구", "송림도서관", "인천 제물포구"), ("", "", "")):
            self.assertEqual(build.new_gu(n, text), want)
        self.assertEqual(build.settle(["인천 서구"], pd.DataFrame([{"이름": "검단도서관", "경도": "", "위도": ""}]), {"인천광역시|서해구|한결동": [126.6, 37.5]}), ["인천 검단구"])

    def test_shut(self):
        for a, b in (("매주 월요일, 1월 1일, 설날, 추석", "0MN"), ("월+법정공휴일", "0HMN"), ("토,일", "56"), ("둘째 월요일", "?"), ("연중무휴", ""), ("휴관중", "X"), ("", "?")):
            self.assertEqual("".join(sorted(build.shut(a))), "".join(sorted(b)), a)

    def test_span(self):
        self.assertEqual([build.span(*x) for x in (("09:00", "18:00"), ("00:00", "00:00"), ("", ""), ("18:00", "09:00"))], ["0900-1800", "", "", ""])

    def test_festivals_drop_whole_years_and_repeats(self):
        row = {"RDNMADR": "강원특별자치도 강릉시 길 1", "LNMADR": "", "INSTT_NM": "강원특별자치도 강릉시", "OPAR": "마당", "FSTVL_CO": "놀이+공연", "PHONE_NUMBER": "", "경도": "", "위도": ""}
        d = pd.DataFrame([row | dict(zip(("FSTVL_NM", "FSTVL_START_DATE", "FSTVL_END_DATE", "REFERENCE_DATE"), x)) for x in
                          (("제1회 구름축제", "2027-01-02", "2027-01-03", "2026-10-01"), ("2027 구름축제", "2027-01-02", "2027-01-03", "2026-11-01"), ("아무때나축제", "2027-01-01", "2027-12-31", "2026-11-01"))])
        got = build.festivals(d, {}, date(2026, 12, 31))
        self.assertEqual([(r[0], r[3], r[5]) for r in got], [("2027 구름축제", "강원 강릉시", "놀이, 공연")])


if __name__ == "__main__":
    unittest.main()
