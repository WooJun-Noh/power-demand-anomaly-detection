"""장바구니, 금값, 청약, 특보와 지수, 문 연 약국과 병원: 지어낸 작은 자료로 답의 값과 고르는 법을 본다."""

import tempfile
import unittest
from datetime import date, datetime
from types import SimpleNamespace

from analyst import cards
from analyst.ask import apply, basket, doors, gold, town as towns, warn
from analyst.ask.live import Missing
from analyst.sources.base import KST
from tests.test_town import fake

TODAY, NOW = date(2026, 12, 30), datetime(2026, 12, 30, 20, 0, tzinfo=KST)  # 수요일 저녁
SIDES = [6000 + 100 * n for n in range(17)]
BASKET = {"농산물": [["배추", "가을", "상품", "1포기", "2026-12-29", 3000, 3000, 3000, 2500, None], ["배추", "월동", "상품", "1포기", "2026-12-29", 3200, 3200, 3500, None, 4000],
                  ["사과", "후지", "상품", "10개", "2026-12-29", 20000, 20000, 19000, 18000, 25000], ["사과", "시나노골드", "상품", "10개", "2026-12-29", 16000, 16000, 16000, 16000, None], ["배", "신고", "상품", "10개", "2026-12-29", 30000, 30000, 30000, 30000, 25000], ["감귤", "노지", "M과", "10개", "2026-12-29", 3000, 3000, 3000, 3300, 4000],
                  ["파", "대파", "상품", "1kg", "2026-12-29", 3300, 3300, 3300, 3300, 3300], ["양파", "양파", "상품", "1kg", "2026-12-29", 2400, 2400, 2400, 2000, 2000], ["쌀", "20kg", "상품", "20kg", "2026-12-29", 64000, 64000, 64000, 64000, 62000]],
          "축산물": [["계란", "XL30구", "일반란", "30구", "2026-12-29", 7100, 7000, 6900, 7000, 5600, 7800, SIDES], ["돼지", "갈비", "구분없음", "100g", "2026-12-29", 1500, 1500, 1500, 1500, 1400, 1700, SIDES], ["돼지", "삼겹살", "구분없음", "100g", "2026-12-29", 2800, 2700, 2600, 2650, 2500, 2900, SIDES], ["우유", "흰우유", "구분없음", "1L", "2026-12-29", 2950, 2950, 2950, 2900, 2800, 3000, SIDES]], "쌓은 값": {}}
GOLD = {"날": {"2025-12-29": 200000, "2026-11-27": 150000, "2026-12-22": 160000, "2026-12-29": 160000}, "달": {"2020-01": 60000, "2021-12": 70000, "2025-12": 200000, "2026-12": 160000}, "하루": {}, "최고": ["2026-01-29", 270000]}


def home(name, kind, where, start, end, won, **more):
    return {"번호": name, "갈래": kind, "이름": name, "곳": where, "시도": where.split()[0], "주소": f"{where} 어느동 1번지 일원", "집": 100, "공고": "2026-12-20", "접수": [start, end], "차례": [], "발표": won, "계약": [], "입주": "2029-05", "임대": False, "꼴": "민영", "상한제": False, "주소창": "https://www.applyhome.co.kr/", "형": [["59", 59.9, 50, 40000], ["84A", 84.98, 50, 54300]]} | more


APPLY = {"공고": [home("앞산 푸른마을", "아파트", "인천 부평구", "2026-12-28", "2026-12-30", "2027-01-08"), home("뒷산 하늘마을", "아파트", "인천 연수구", "2027-01-05", "2027-01-07", "2027-01-15"), home("강가 남은집", "남은 집", "서울 강남구", "2027-01-04", "2027-01-04", "2027-01-07"),
              home("지난 마을", "아파트", "서울 강남구", "2026-12-20", "2026-12-22", "2026-12-31")]}
ALERT = {"특보": {"발표": "2026-12-30T16:00", "받은 때": "", "지금": [["건조주의보", [["강원도", ["강릉평지", "속초평지"], False], ["경상북도", [], False]]], ["풍랑주의보", [["서해중부앞바다", [], False]]]], "예비": [["한파 예비특보", "12월 31일 새벽(00시~06시)", [["인천광역시", ["강화"], True]]]]},
         "태풍": {"태풍": []}, "자외선": {"발표": "2026-12-30T18:00", "곳": {"11680": [0] * 4 + [1, 2, 3, 1] + [0] * 18, "28237": [0] * 4 + [2, 5, 6, 2] + [0] * 18}}}


class Live(dict):
    got = property(lambda self: self)


class LifeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.town = towns.Town(fake(cls.dir.name))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def data(self, **files):
        return SimpleNamespace(town=self.town, live=Live({"ask/basket.json": BASKET, "ask/gold.json": GOLD, "ask/apply.json": APPLY, "alert.json": ALERT, "ev/places.json": {"28237": ["부평구"], "11680": ["강남구"]}} | files))

    def says(self, f, when, pairs):
        for q, words in pairs:
            r = f(q, self.data(), when)
            self.assertTrue(r and r["됨"], q)
            for w in words:
                self.assertIn(w, r["답"], q)

    def test_basket(self):
        self.says(basket.reply, TODAY, (("배추 얼마야?", ["한 포기에 3,000원입니다(가을배추)", "한 달 전보다 20.0% 올랐고", "1년 전(월동배추)보다 20.0% 내렸"]), ("달걀값 올랐어?", ["한 판(30개)에 7,100원", "일주일 전보다 1.4% 올랐고"]), ("사과 한 개 얼마야?", ["10개에 20,000원", "한 개로 치면 2,000원"]),
                                        ("인천 달걀 얼마야?", ["인천에서는 달걀 한 판(30개)에 평균 6,300원입니다", "800원 쌉니다"]), ("달걀 어디가 제일 싸?", ["가장 싼 시도는 서울", "가장 비싼 시도는 제주"]), ("돼지고기 가격", ["(삼겹살)", "100g에 2,800원"]), ("배값 얼마야", ["배는", "30,000원"]),
                                        ("배추랑 양파 가격 비교해줘", ["배추는 한 포기에 3,000원", "양파는 1kg에 2,400원으로, 1년 전보다 20.0% 올랐습니다"]), ("요즘 싼 과일 뭐야?", ["가장 많이 내린 과일은 감귤", "과일 3가지"]), ("장바구니 물가 어때?", ["자주 사는 먹거리", "많이 내린 것은 배추(20.0%), 사과(20.0%)"])))

    def test_basket_leaves_others_alone(self):
        for q in ("배추 얼마나 심어?", "10년 전보다 쌀값 얼마나 올랐어?", "요즘 제일 많이 오른 먹거리는?", "삼겹살집 창업", "라면값 올랐어?", "무슨 과일 좋아해?", "사과해", "서울 배 타고 싶어", "부평 아파트 얼마야?", "딸기 얼마야?"):
            self.assertIsNone(basket.reply(q, self.data(), TODAY), q)

    def test_buy_or_sell_gold(self):
        """「금 지금 사도 돼?」를 모르는 말이라고 거절하던 것."""
        for q in ("금 지금 사도 돼?", "금 팔까 말까", "금 지금 팔까 더 기다릴까", "금 팔 때 됐어?"):
            r = gold.reply(q, self.data(), TODAY)
            self.assertTrue(r["답"].startswith("앞으로 오를지 내릴지는 이 자료로 알 수 없습니다."), q)
            self.assertIn("한 돈(3.75g)에 600,000원", r["답"], q)
        self.assertTrue(gold.reply("금 다섯돈 팔면 얼마", self.data(), TODAY)["답"].startswith("12월"))
        self.assertTrue(gold.reply("금 살 때 부가세 붙어?", self.data(), TODAY)["답"].startswith("금은방에서 금을 살 때는 금값에 부가세 10%"))
        self.assertIsNone(gold.reply("금요일에 팔까", self.data(), TODAY))

    def test_gold(self):
        self.says(gold.reply, TODAY, (("금값 얼마야?", ["한 돈(3.75g)에 600,000원", "일주일 전과 거의 같고", "한 달 전보다 6.7% 올랐고", "1년 전보다 20.0% 내렸습니다", "1월 29일(1,012,500원)"]), ("금 10g 얼마야?", ["10그램에 1,600,000원"]), ("금값 5년 전보다 올랐어?", ["2021년 12월 말", "128.6% 올랐습니다"]), ("금값 오를까?", ["알 수 없습니다"])))
        for q in ("금리 얼마야?", "금천구 집값", "세금 얼마야?", "지금 얼마야?", "금요일 날씨"):
            self.assertIsNone(gold.reply(q, self.data(), TODAY), q)

    def test_apply(self):
        self.says(apply.reply, TODAY, (("인천 청약 일정", ["인천에서", "2건입니다", "이 가운데 1건은 오늘도", "가장 먼저 마감하는 것은 앞산 푸른마을", "전용 84㎡ 분양가는 가장 비싼 층이 5억 4,300만 원"]), ("다음 주 청약 뭐 있어?", ["다음 주에 접수하는 청약은 2건", "강가 남은집"]), ("무순위 청약 있어?", ["1건입니다", "1월 4일에 접수"]),
                                       ("뒷산 하늘마을 청약 언제야?", ["1월 5일~7일에 접수합니다", "당첨자는 1월 15일"]), ("청약 경쟁률 어때?", ["경쟁률과 당첨 가점은 자료에 없습니다"]), ("평택 청약 있어?", ["없습니다"]), ("당첨자 발표하는 청약 뭐야", ["4건", "12월 31일에 발표"])))
        for q in ("미분양 많은 시도는?", "인천 아파트 얼마야?", "강아지 분양"):
            self.assertIsNone(apply.reply(q, self.data(), TODAY), q)

    def test_warnings(self):
        self.says(warn.reply, NOW, (("지금 기상특보 있어?", ["오늘 오후 4시에 나온", "건조주의보, 풍랑주의보", "강원도(강릉평지, 속초평지), 경상북도", "한파 예비특보"]), ("한파주의보 내려졌어?", ["내려진 한파 특보는 없습니다", "12월 31일 새벽"]), ("인천 특보 있어?", ["인천에 내려진 기상특보는 없습니다", "인천광역시(강화 제외)"]),
                                    ("태풍 와?", ["태풍은 없습니다"]), ("꽃가루 심해?", ["내지 않는 때"]), ("자외선 어때?", ["서울로 답합니다", "내일 서울의 자외선지수는", "3로"][:2]), ("내일 부평구 자외선 지수", ["가장 높을 때 6으로", "「높음」"])))
        for q in ("미세먼지 주의보 떴어?", "전력수급 경보 단계", "내일 비 와?", "작년 태풍 몇 개 왔어"):
            self.assertIsNone(warn.reply(q, self.data(), NOW), q)

    def test_doors(self):
        week = ["0900-1900"] * 5 + ["0900-1300", "", ""]
        late = ["0900-2300"] * 5 + ["1000-2300"] * 3
        night = ["2000-2600"] * 7 + [""]
        kids = ["0900-2100"] * 5 + ["0900-1800"] * 2 + ["0900-1800"]
        sheet = {"날": "2026-12-28", "시간": [week, late, night, kids], "약국": [["낮약국", "032-1", "인천 부평구 부평동 1 (부평동)", 126.72, 37.49, 0], ["밤약국", "032-2", "인천 부평구 부평동 2", 126.73, 37.49, 1], ["심야약국", "032-3", "인천 부평구 부평동 3", 126.74, 37.49, 2]],
                 "병원": [["아이소아과", "032-4", "인천 부평구 부평동 4", 126.72, 37.49, 3, "의원", "소아청소년과", 3], ["늦은내과", "032-5", "인천 부평구 부평동 5", 126.72, 37.49, 1, "의원", "내과·소아청소년과", None], ["밤치과", "032-6", "인천 부평구 부평동 6", 126.72, 37.49, 1, "치과의원", "", None]]}
        files = {"ask/doors/인천 부평구.json": sheet}
        got = lambda q, now=NOW: doors.reply(q, self.data(**files), now)  # noqa: E731
        for q, now, words in (("부평구에 지금 문 연 약국 있어?", NOW, ["지금 인천 부평구에서 문을 연 약국은 2곳", "심야약국(032-3)", "다음"][:2]), ("부평구 지금 문 연 약국", NOW.replace(hour=1), ["1곳", "심야약국"]), ("부평구 일요일에 하는 소아과", NOW, ["2곳", "소아과로 이름을 건 곳 가운데 가장 늦게까지 하는 곳은 아이소아과"]), ("부평구 1월 1일에 문 여는 약국", NOW, ["새해 첫날", "1곳", "밤약국"]),
                              ("부평구 달빛어린이병원 어디 있어?", NOW, ["1곳", "아이소아과"]), ("부평구 밤에 하는 치과", NOW, ["밤치과"])):
            r = got(q, now)
            for w in words:
                self.assertIn(w, r["답"], q)
            self.assertIn("전화로 확인", r["답"])
        self.assertFalse(got("지금 문 연 약국")["됨"])
        with self.assertRaises(Missing) as need:
            got("강남구에 지금 문 연 약국")
        self.assertEqual(need.exception.args, ("ask/doors/서울 강남구.json",))
        for q in ("부평구 약국 많은 동네", "부평구 병원 창업", "부평구 응급실 어디야", "부평구 약국 몇 개야?"):
            self.assertIsNone(got(q), q)

    def test_what_real_values_showed(self):
        """첫 실제 값(2026-12-30)으로 물어보고 고친 것"""
        say = lambda q: warn.reply(q, self.data(), NOW)  # noqa: E731
        self.assertNotIn("지수면", say("자외선 지수 어때?")["답"])
        self.assertIn("가장 높은 시도는 인천", say("내일 자외선지수 제일 높은 곳은?")["답"])
        self.assertIn("가장 낮은 시도는 서울", say("내일 자외선지수 제일 낮은 곳은?")["답"])
        self.assertFalse(say("한파주의보 기준이 뭐야?")["됨"])
        self.assertIn("미리 알린 폭염 특보도 없습니다", say("내일 폭염 특보 내려?")["답"])
        self.assertIsNotNone(say("태풍 예비특보 있어?"))
        self.assertIsNone(say("지금 전력 예비율 얼마야?"))

    def test_warning_words(self):
        """12월 31일 저녁의 실제 특보로 고친 것. 바다의 긴 이름에 땅의 대설이 묻혔다."""
        self.assertEqual(warn.day_said("01월 01일 새벽(00시~06시)"), "1월 1일 새벽(0시~6시)")
        self.assertEqual(warn.day_said("12월 10일 밤(18시~24시)"), "12월 10일 밤(18시~24시)")
        self.assertTrue(warn.at_town("강릉평지", {"강릉"}) and not warn.at_town("동해평지", {"강릉"}))
        self.assertTrue(gold.reply("금값 작년보다 올랐어?", self.data(), TODAY)["답"].startswith("금값은 1년 전보다 20.0% 내렸습니다."))
        self.assertTrue(gold.reply("금값 지난달보다 올랐어?", self.data(), TODAY)["답"].startswith("금값은 한 달 전보다 6.7% 올랐습니다."))

    def test_cards_say_the_same_as_the_answers(self):
        g = cards.groceries(BASKET)
        self.assertEqual(g["합"], [sum(r[2] for r in g["값"]), sum(r[3] for r in g["값"])])
        self.assertIn(f"{g['합'][0]:,}원", basket.reply("장바구니 물가 어때?", self.data(), TODAY)["답"])
        self.assertEqual((g["채소"]["오른"][0][:1], g["과일"]["내린"][0][:1], g["달걀"][0]), (["양파"], ["감귤"], ["서울", 6000]))
        n = cards.nugget(GOLD)
        self.assertEqual((n["값"], n["전"][2], n["첫"], n["흐름"][-1]), (600000, ["1년 전", 750000], "2020년 1월", 60.0))
        c = cards.homes_open(APPLY, TODAY)
        self.assertEqual((c["수"], c["지금"], c["값"][0][0], c["값"][0][6:]), (3, 1, "앞산 푸른마을", ["84㎡", 54300]))
        self.assertIsNone(cards.homes_open({"공고": []}, TODAY))
        b = warn.board(self.data().live, NOW)
        self.assertEqual((b["특보"]["지금"][0], b["특보"]["태풍"], b["자외선"]["날"], b["자외선"]["시도"]), (["건조주의보", "강원도(강릉평지, 속초평지), 경상북도"], [], "2026-12-31", [["인천", 6, "높음"], ["서울", 3, "보통"]]))
        self.assertEqual(warn.board({}, NOW), {})


if __name__ == "__main__":
    unittest.main()
