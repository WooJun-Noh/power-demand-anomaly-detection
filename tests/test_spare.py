"""analyst/ask/spare.py — 지어낸 값으로 주차장 · 도서관 · 민원실의 답을 시험."""
import json
import unittest
from datetime import datetime

from analyst.ask import live, spare

T = datetime(2026, 12, 28, 10, 20)  # 월요일
AT = "2026-12-28T10:05:00+09:00"
FILES = {
    "seoul.json": {"곳": []},
    "ev/places.json": {"28185": ["연수구", {"송도동": 40, "연수동": 9}, []], "47110": ["포항시", {"송도동": 2}, ["남구", "북구"]], "28237": ["부평구", {"부평동": 5}, []], "41110": ["수원시", {"인계동": 7}, ["팔달구", "영통구"]],
                       "41130": ["성남시", {"판교동": 5}, ["분당구"]], "28155": ["영종구", {"운서동": 5}, []], "11140": ["중구", {"명동": 1}, []], "26110": ["중구", {"광복동": 1}, []], "11440": ["마포구", {"서교동": 9}, []],
                       "41610": ["광주시", {"경안동": 3}, []], "12270": ["남구", {"봉선동": 3}, []], "12300": ["북구", {"용봉동": 3}, []], "50110": ["제주시", {}, []], "30200": ["유성구", {"봉명동": 5}, []]},
    "parking.json": {"때": AT, "곳": [["28185", "", "연수동", "원인재역 주차장", "인천광역시 연수구 경원대로 285", 42, 14], ["41110", "팔달구", "인계동", "수원시청 별관", "경기 수원시 팔달구 효원로 241", 358, 234], ["41110", "영통구", "이의동", "광교 공영", "경기 수원시 영통구 1", 300, 0],
                                   ["28155", "", "", "인천국제공항 T1 장기 P1 주차장", "인천광역시 영종구 공항로 272", 2769, 154], ["28155", "", "", "인천국제공항 T2 장기 주차장", "인천광역시 영종구 제2터미널대로 446", 4404, 30], ["11140", "", "명동", "가", "서울 중구 1", 50, 0], ["26110", "", "광복동", "나", "부산 중구 1", 50, 5]]},
    "library.json": {"때": AT, "곳": [["28185", "연수청학도서관", "일반 열람실", 146, 125], ["41130", "판교도서관", "일반열람실", 140, 28], ["41130", "판교도서관", "노트북실", 60, 40], ["41130", "중앙도서관", "열람실", 100, 0], ["41610", "중앙도서관", "열람실", 80, 9]]},
    "office.json": {"때": AT, "곳": [["41130", "경기 성남시청"], ["12270", "광주 남구청"], ["41610", "경기 광주시청"], ["50", "제주특별자치도청"]],
                    "창구": [["경기 성남시청", "여권신청", 12], ["경기 성남시청", "민원접수", 3], ["광주 남구청", "여권 접수", 0], ["제주특별자치도청", "여권신청", 4]]},
    "airport.json": {"때": AT, "곳": [[1, 1, "동편", 6, ""], [1, 2, "동편", 10, "06:00~11:00"], [1, 2, "서편", 7, "06:00~11:00"], [1, 3, "동편", 60, "00:00~24:00"], [1, 3, "서편", 26, "00:00~24:00"], [2, 1, "A", 15, "00:00~24:00"], [2, 1, "B", 12, "00:00~24:00"], [2, 2, "A", 0, "17:00~19:00"]]},
    "bike.json": {"때": AT, "곳": [["11440", "", "서교동", "홍대입구역 2번출구 앞", 13], ["11440", "", "서교동", "서교동 사거리", 4], ["11440", "", "합정동", "합정역 1번출구", 0], ["11140", "", "명동", "명동성당", 5], ["30200", "", "봉명동", "봉명스타원", 21]]},
}


def ask(q, files=FILES, now=T):
    f, asked = live.Files(), []
    while True:
        try:
            return live.reply(q, f, now), asked
        except live.Missing as need:
            asked.append(need.args[0])
            f.put(need.args[0], json.dumps(files[need.args[0]]) if need.args[0] in files else "")


def say(q, **kw):
    r, _ = ask(q, **kw)
    return r and r["답"]


class Parking(unittest.TestCase):
    def test_says_first_that_the_town_has_none(self):
        text = say("송도에 지금 빈 주차장 있어?")
        self.assertTrue(text.startswith("인천 연수구 송도동에는 빈자리를 실시간으로 알려 주는 주차장이 없습니다."), text)
        self.assertIn("「원인재역 주차장」에는 지금 42자리 가운데 14자리가 비어 있습니다(오전 10시 5분 기준)", text)
        self.assertIn("없습니다. 인천에서는", say("부평구 주차장 자리 있어?"))

    def test_city_ward_and_name(self):
        r, asked = ask("수원에 빈 주차장 있어?")
        self.assertTrue(r["답"].startswith("경기 수원시에는 지금 빈자리가 있는 주차장이 1곳 있습니다(오전 10시 5분 기준). 「수원시청 별관」에 234자리가 비어 있습니다."), r["답"])
        self.assertIn("한국교통안전공단", r["메모"][0])
        self.assertEqual(asked, ["ev/places.json", "parking.json"])
        self.assertIn("「광교 공영」에는 지금 빈자리가 없습니다", say("영통구 주차장 자리 있어?"))
        self.assertIn("154자리", say("인천공항 1터미널 주차장 자리 있어?"))
        self.assertNotIn("154자리", say("인천공항 2터미널 주차장 자리 있어?"))

    def test_says_when_the_source_is_down(self):
        """자료를 주는 서버가 며칠 멈췄는데 「잠시 뒤에 다시」라고만 하던 것."""
        files = {k: v for k, v in FILES.items() if k != "parking.json"}
        for q in ("수원에 빈 주차장 있어?", "인천공항 주차장 자리 있어?"):
            r = spare.reply(q, files, T)
            self.assertFalse(r["됨"])
            self.assertIn("한국교통안전공단의 서버에서 값이 들어오지 않고", r["답"])
            self.assertFalse(any("주차" in x for x in r["예시"]))

    def test_asks_back(self):
        self.assertIn("이름이 같은 곳이 여럿", say("중구 주차장 빈자리"))
        self.assertIn("동네 이름을 넣어", say("근처 주차장 자리 있어?"))
        self.assertIn("「꿈나래」", say("꿈나래 주차장 자리 있어?"))

    def test_not_in_the_data(self):
        self.assertIn("요금 자료는 없습니다", say("수원 주차 요금 얼마야?"))
        self.assertIn("지금 값만", say("내일 수원 주차장 자리 있을까?"))
        self.assertIn("값이 들어오지 않고", say("수원 주차장 자리 있어?", now=datetime(2026, 12, 28, 15)))


class Library(unittest.TestCase):
    def test_town_and_one(self):
        self.assertTrue(say("성남 도서관에 자리 있어?").startswith("경기 성남시 도서관 2곳의 열람실에는 지금 68자리가 남아 있습니다"))
        self.assertTrue(say("판교도서관 자리 있어?").startswith("판교도서관(경기 성남시) 열람실에는 지금 68자리가 남아 있습니다"))
        self.assertIn("송도동만 따로 나눈 자료가 없어", say("송도 도서관 자리 있어?"))
        self.assertIn("알려 주는 도서관이 없습니다. 인천에서는 「연수청학도서관」", say("부평구 도서관 자리 있어?"))

    def test_same_name(self):
        self.assertIn("이름이 같은 도서관이 여럿", say("중앙도서관 자리 있어?"))
        self.assertIn("지금 남은 자리가 없습니다", say("성남 중앙도서관 자리 있어?"))
        self.assertIn("「국립중앙」", say("국립중앙도서관 자리 있어?"))
        for q in ("도서관에 자리 있어?", "아이랑 갈만한 도서관 지금 자리 있어?"):  # 동네를 안 적으면 전국에서 많이 남은 곳으로 답한다
            self.assertTrue(say(q).startswith("지역 이름이 없어 전국으로 답합니다. 지금 자리가 가장 많이 남은 도서관은 인천 연수구의 「연수청학도서관」이고, 125자리가 비어 있습니다"), say(q))

    def test_night(self):
        files = FILES | {"library.json": FILES["library.json"] | {"때": "2026-12-28T23:00:00+09:00"}}
        self.assertTrue(say("성남 도서관에 자리 있어?", files=files, now=datetime(2026, 12, 28, 23, 10)).startswith("도서관이 문을 닫았을 수 있는"))


class Office(unittest.TestCase):
    def test_waiting(self):
        self.assertTrue(say("성남시청 지금 몇 명 기다려?").startswith("경기 성남시청 민원실에는 지금 15명이 기다리고 있습니다(오전 10시 5분 기준). 여권신청에 12명, 민원접수에 3명입니다."))
        self.assertIn("광주 남구청 여권 창구에는 지금 기다리는 사람이 없습니다", say("광주 남구청 여권 대기 몇 명?"))
        self.assertIn("제주특별자치도청 민원실에는 지금 4명", say("제주도청 민원실 대기"))
        self.assertIn("가장 많은 곳은 경기 성남시청(15명)", say("구청 민원실 지금 얼마나 기다려?"))
        self.assertIn("지금 값이 들어오지 않고", say("경기도 광주시청 민원실 대기"))

    def test_closed_or_unknown(self):
        for now in (datetime(2026, 12, 27, 10), datetime(2026, 12, 28, 19), datetime(2027, 1, 1, 10)):
            files = FILES | {"office.json": FILES["office.json"] | {"때": now.isoformat() + "+09:00"}}
            self.assertIn("문을 닫은 시간", say("성남시청 지금 몇 명 기다려?", files=files, now=now))
        self.assertIn("자료에 없습니다", say("연수구청 민원실 사람 많아?"))
        self.assertIn("주민센터", say("주민센터 줄 길어?"))


class Departure(unittest.TestCase):
    def test_both_terminals(self):
        r, asked = ask("인천공항 출국장 지금 얼마나 기다려?")
        self.assertEqual(asked, ["airport.json"])
        self.assertTrue(r["답"].startswith("인천공항 출국장은 지금 1터미널에서 7~60분 이상, 2터미널에서 12~15분을 기다립니다(오전 10시 5분 기준). "
                                          "1터미널은 2번 출국장이 7~10분으로 가장 짧고, 3번 출국장이 26~60분 이상으로 가장 깁니다. 1터미널 2번 출국장은 오전 11시에 닫습니다. 2터미널은 1번 출국장만 열려 있고 12~15분입니다."), r["답"])
        self.assertIn("인천국제공항공사", r["메모"][0])
        self.assertTrue(say("공항 보안검색 얼마나 걸려?").startswith("공항 이름이 없어 인천공항으로 답합니다."))

    def test_closed_gates_are_not_short_waits(self):
        self.assertIn("지금 7~60분 이상 기다립니다", say("인천공항 1터미널 얼마나 기다려?"))  # 닫힌 1번의 6분은 빠진다
        self.assertIn("지금 열려 있지 않습니다. 자료에", say("인천공항 1터미널 1번 출국장 얼마나 기다려?"))
        self.assertIn("운영 시간은 17:00부터 19:00까지", say("인천공항 2터미널 2번 출국장 얼마나 기다려?"))
        self.assertIn("4번 출국장이 없습니다", say("인천공항 2터미널 4번 출국장 얼마나 기다려?"))

    def test_missing_gate_is_said(self):
        files = FILES | {"airport.json": {"때": AT, "곳": FILES["airport.json"]["곳"] + [[1, 5, "동편", None, "05:00~22:00"]]}}
        self.assertIn("1터미널 5번 출국장은 열려 있지만 지금 값이 들어오지 않아 뺐습니다", say("인천공항 출국장 얼마나 기다려?", files=files))
        self.assertIn("5번 출국장은 열려 있지만", say("인천공항 1터미널 5번 출국장 얼마나 기다려?", files=files))

    def test_not_in_the_data(self):
        self.assertIn("인천공항만", say("김포공항 보안검색 줄 길어?"))
        self.assertIn("지금 값만", say("인천공항 몇 시에 가야 안 붐벼?"))
        self.assertIn("입국장", say("인천공항 입국심사 얼마나 기다려?"))
        self.assertIn("154자리", say("인천공항 1터미널 주차장 자리 있어?"))
        self.assertIn("받지 못했습니다", say("인천공항 출국장 얼마나 기다려?", now=datetime(2026, 12, 28, 15)))


class Bike(unittest.TestCase):
    def test_town_station_and_service(self):
        self.assertTrue(say("서교동에 자전거 남아 있어?").startswith("서울 마포구 서교동에는 지금 자전거가 남은 대여소가 2곳 있고, 남은 자전거는 모두 17대입니다(오전 10시 5분 기준). 「홍대입구역 2번출구 앞」에 13대"))
        self.assertIn("「합정역 1번출구」 대여소에는 지금 남은 자전거가 없습니다", say("합정역에 따릉이 있어?"))
        self.assertIn("서울에는 지금 자전거가 남은 대여소가 3곳", say("따릉이 지금 몇 대 남았어?"))
        self.assertIn("21대", say("타슈 있어?"))

    def test_not_in_the_data(self):
        self.assertIn("공영자전거가 없습니다. 답할 수 있는 곳은 서울", say("송도에 자전거 있어?"))
        self.assertIn("요금 자료는 없습니다", say("따릉이 요금 얼마야?"))
        self.assertIn("반납할 자리", say("따릉이 반납할 자리 있어?"))
        self.assertIn("지금 값만", say("내일 서교동 자전거 있을까?"))
        self.assertIn("어느 동네인지", say("근처에 자전거 있어?"))
        self.assertIsNone(say("자전거 도로 어디야?"))


class Others(unittest.TestCase):
    def test_other_questions_pass(self):
        for q in ("도서관 많은 동네는?", "주차장 넓은 아파트", "강남구 인구", "시청역 근처 집값", "구청 근처 카페 몇 개야?", "오늘 전기 얼마나 쓰고 있어?"):
            self.assertEqual(ask(q), (None, []), q)

    def test_old_gwangju_is_not_the_one_in_gyeonggi(self):
        self.assertEqual(live.find("광주 북구", FILES["ev/places.json"])[1], [("12300", "")])
        self.assertEqual(live.find("경기도 광주", FILES["ev/places.json"])[1], [("41610", "")])
        self.assertEqual(len(live.find("광주", FILES["ev/places.json"])[1]), 3)

    def test_board(self):
        f = live.Files()
        for k, v in FILES.items():
            f.put(k, json.dumps(v))
        f.put("ev/state.json", "")
        f.put("air.json", "")
        f.put("alert.json", "")
        b = live.board(f, T)
        self.assertEqual((b["주차장"]["빈"], b["도서관"]["빈"], b["민원실"]["곳"][0]), (437, 202, ["경기 성남시청", 15]))
        self.assertEqual(b["출국장"]["터미널"], [[1, "7~60분 이상"], [2, "12~15분"]])
        self.assertEqual((b["자전거"]["합"], b["자전거"]["도시"][0]), (43, ["서울", 22, 4]))
        self.assertNotIn("민원실", live.board(f, datetime(2026, 12, 28, 12, 59).replace(day=27)))


if __name__ == "__main__":
    unittest.main()
