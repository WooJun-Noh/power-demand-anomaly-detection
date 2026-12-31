"""조건을 묶어 동네 찾기와, 둘이 함께 움직였는지 묻는 질문. 값은 지어냈다."""

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import pandas as pd

from analyst.ask import match, town, web
from part5_money.realty_fetch import COLS, FIRST, months
from places import homes, open as opened, rooms, tables
from tests.test_ask_page import TODAY, full

NOW = datetime(2026, 12, 27)


def made(n=30):
    """인천 동 n곳 + 서울 한 곳. 번호가 클수록 젊은 사람이 많고, 비싸고, 인구가 준다. 집값 변화는 인구와 관계없게 둔다."""
    col = ["인구", "남자", *opened.OLD, "앞인구", "가게", *opened.BIG, *opened.MID, "일자리"]
    rows = []
    for i in range(n + 1):
        v = dict.fromkeys(col, 0) | {"인구": 10000, "남자": 5000, "20대": 1000 + 50 * i, "40대": 9000 - 50 * i, "앞인구": 9900 + 10 * i + (i >= 15), "가게": 500, "비알코올": 10 + i, "의원": 5, "일자리": 1000 * (i + 1)}
        rows.append([0 if i < n else 1, f"가{i + 1}동" if i < n else "나동", *v.values()])
    home = [[i, 100, 300 + 10 * i, 20000 + 1000 * i, 15000 + 1000 * i, [2.0, -1.0, .5][i % 3], 3.0, 70.0, 40 + i] for i in range(n - 2)]
    return {"달": {"인구": "2026-11", "앞인구": "2025-11", "가게": "2026-09", "일자리": "2026-11"}, "시군구": [["인천광역시", "부평구"], ["서울특별시", "중구"]],
            "칸": col, "못견줌": [], "동": rows, "집값": {"시도": {"인천": {"이어짐(%)": 95.0, "마지막 거래": "2026-12-24"}}, "칸": homes.COLS, "동": home},
            "방": {"시도": {"인천": {"이어짐(%)": 95.0}, "서울": {"이어짐(%)": 96.0}}, "칸": rooms.COLS, "동": [[i, 30 + i, 500, 5000 + 100 * i] for i in range(n - 1)] + [[n, 70, 1000, 20000]]}}


class MatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = full()
        cls.data.town = town.Town(json.loads(json.dumps(made())))

    def ask(self, q):
        return web.reply(q, self.data, TODAY)

    def test_finds_towns_that_meet_every_condition(self):
        r = self.ask("인천에서 젊은 사람이 많고 전세가 3억 아래인 동네")
        # 20~30대 비율의 인천 전체는 가15동과 가16동 사이, 전세 3억은 가16동까지
        self.assertEqual(r["한줄"], "인천에서 20~30대 비율이 인천 전체(17.2%)보다 높고 전세금이 3억 원 이하인 동은 28곳 가운데 1곳입니다.")
        self.assertIn("가16동(20~30대 비율 17.5%, 전세금 3억 원)입니다.", r["답"])
        self.assertIn("알 수 없는 2개 동은 뺐습니다", r["답"])
        self.assertIn("국토교통부", r["출처"])

    def test_reads_conditions(self):
        for q, want in (("전세 2억에서 2억 5천 사이고 카페 많은 동네", "전세금이 2억 원에서 2억 5,000만 원 사이이고 카페가"), ("카페 20곳 이상이고 전세 싼 동네", "카페가 20곳 이상이고 전세금이 인천 중간값"),
                        ("5억으로 집 살 수 있고 학원 적은 곳", "아파트값이 5억 원 이하이고 학원이"), ("젊고 싼 동네 추천해줘", "20~30대 비율이 인천 전체(17.2%)보다 높고 아파트값이"),
                        ("인구 늘고 집값 안 오른 동네", "인구가 늘었고 아파트값이 오르지 않은"), ("20대 비율 15% 이상이고 전세 4억 이하", "20대 비율이 15% 이상이고 전세금이 4억 원 이하인"),
                        ("전세 3억 이하 중에 카페 제일 많은 동네", "그 가운데 카페가 가장 많은 곳은 가16동"), ("인구 늘어난 동네 중에 집값 제일 많이 떨어진 곳", "아파트값이 가장 많이 내린 곳은"),
                        ("전세 2억 중반이고 카페 많은 동네", "전세금이 2억 4,000만 원에서 2억 6,999만 원 사이이고"), ("전세 4억 이하이고 카페 20곳 넘는 동네", "전세금이 비싼 곳부터 가"),
                        ("인천이랑 서울 중에 카페 많고 일자리 많은 동네", "인천과 서울에서 카페가"), ("카페 많고 일자리 많은 동네", "전국에서 카페가 전국 중간값")):
            r = self.ask(q)
            self.assertTrue(r["됨"], q)
            self.assertIn(want, r["답"], q)

    def test_none_is_an_answer(self):
        r = self.ask("전세 1억 이하고 젊은 사람 많은 동네")
        self.assertTrue(r["됨"])
        self.assertTrue(r["한줄"].endswith("동은 없습니다."))
        self.assertIn("전세금이 1억 원 이하인 동은 0곳", r["답"])

    def test_together_or_not(self):
        r = self.ask("인구가 줄어든 동네는 집값도 내렸어?")
        self.assertIn("인구가 줄어든 동이라고 아파트값이 더 내리지는 않았습니다", r["한줄"])
        self.assertEqual(r["그래프"][0]["꼴"], "점")
        self.assertEqual(len(r["그래프"][0]["x"]), len(r["그래프"][0]["이름표"]))
        r = self.ask("젊은 사람 많은 동네가 집값도 비싸?")
        self.assertIn("20~30대 비율이 높은 동은 아파트 1㎡ 값이 더 비싼 편입니다", r["한줄"])
        self.assertIn("원인이라는 뜻은 아닙니다", r["답"])
        r = self.ask("인구가 늘어난 동네는 전세도 올랐어?")
        self.assertIn("모두 대부분 올랐습니다", r["한줄"])

    def test_says_what_is_missing(self):
        for q, want in (("서울에서 젊은 사람 많고 전세 싼 동네", "아직 인천뿐입니다"), ("편의점 많고 월세 오른 동네", "월세가 올랐는지"), ("집값 오른 동네에 가게도 늘었어?", "가게가 늘었는지"),
                        ("카페 개업 많고 집값 싼 동네", "답하지 않습니다")):
            r = self.ask(q)
            self.assertFalse(r["됨"], q)
            self.assertIn(want, r["답"], q)
        self.assertIn("「공원」은 답에 넣지 못했습니다", self.ask("공원 많고 전세 비싸고 젊은 동네")["알림"])
        self.assertIn("인천으로 답합니다", self.ask("젊은 사람 많고 전세 비싼 동네")["알림"])

    def test_monthly_rent(self):
        """월세는 오피스텔과 빌라의 값이고, 아파트라고 말했을 때만 작은 아파트의 값이다."""
        r = self.ask("카페 적고 월세 싼 동네")
        self.assertIn("월세가 인천 중간값(44만 원)보다 싼", r["답"])
        self.assertIn("오피스텔과 빌라에서", r["답"])
        for q in ("월세 50만 원 이하이고 젊은 사람 많은 동네", "월세 50 이하이고 젊은 사람 많은 동네", "50만원 이하 월세이고 젊은 사람 많은 동네"):
            self.assertIn("월세가 50만 원 이하이고 20~30대 비율이", self.ask(q)["답"], q)
        self.assertIn("작은 아파트 월세가 인천 중간값(54만 원)보다 싼", self.ask("카페 적고 아파트 월세 싼 동네")["답"])
        self.assertIn("오피스텔과 빌라 전세금이 6,000만 원 이하인", self.ask("카페 적고 빌라 전세 6천만 원 이하인 동네")["답"])
        self.assertIn("오피스텔과 빌라 전세금이 6,000만 원 이하인", self.ask("카페 적고 빌라 전세 6,000만원 이하인 동네")["답"])
        self.assertIn("월세가 40만 원에서 49만 원 사이인", self.ask("카페 많고 월세 40만원대인 동네")["답"])
        self.assertIn("사고파는 값은 없습니다", self.ask("빌라 싸고 젊은 사람 많은 동네")["답"])

    def test_rent_where_home_prices_are_missing(self):
        """서울은 아파트값이 없어도 월세만 있으면 답하고, 집값까지 물으면 못 한다고 한다."""
        raw = made()
        self.assertNotIn("아직 인천뿐", match.reply("서울에서 월세 싸고 젊은 사람 많은 동네", town.Town(raw))["답"])
        self.assertIn("아직 인천뿐", match.reply("서울에서 월세 싸고 집값 싼 동네", town.Town(raw))["답"])
        del raw["방"]
        self.assertIn("아직 받지 못했습니다", match.reply("월세 싸고 젊은 사람 많은 동네", town.Town(raw))["답"])

    def test_leaves_one_condition_and_other_questions_alone(self):
        for q in ("젊은 사람이 가장 많은 동네는?", "3억으로 살 수 있는 동네", "인천에서 집값이 제일 많이 오른 동은?", "부평구랑 연수구 인구 비교", "많이 오른 동 집값이 계속 올라?", "추운 날 전기를 더 써?",
                  "집을 샀으면 전세보다 나았어?", "인천 집값 요즘 어때?", "코스피 오르면 집값도 올라?", "부평구 전세 얼마야?"):
            self.assertIsNone(match.reply(q, self.data.town), q)

    def test_no_home_prices_yet(self):
        raw = made()
        del raw["집값"]
        r = match.reply("젊은 사람 많고 전세 싼 동네", town.Town(raw))
        self.assertFalse(r["됨"])
        self.assertIn("아직 받지 못했습니다", r["답"])
        self.assertTrue(match.reply("젊은 사람 많고 카페 많은 동네", town.Town(raw))["됨"])


class TwoCities(unittest.TestCase):
    def test_cities_are_not_mixed(self):
        """서울은 인구가 줄고 집값이 오르고 인천은 반대일 때, 섞어서 「인구가 준 동네가 더 올랐다」고 하지 않는다."""
        raw = made()
        for i in range(30):
            row = [1, f"다{i + 1}동", *raw["동"][i][2:]]
            row[2 + raw["칸"].index("앞인구")] += 500
            raw["동"].append(row)
            raw["집값"]["동"].append([31 + i, 100, 1500, 120000, 60000, 9.0, 5.0, 50.0, 70])
        raw["집값"]["시도"]["서울"] = {"이어짐(%)": 93.0, "마지막 거래": "2026-12-24"}
        t = town.Town(raw)
        r = match.reply("인구가 줄어든 동네는 집값도 내렸어?", t)["답"]
        self.assertTrue(r.startswith("지역 이름이 없어 인천으로 답합니다. 서울은 이름을 넣어 물어보시면 답합니다. 인천에서"), r)
        self.assertIn("서울에서 20~30대 비율이 서울 전체", match.reply("서울에서 젊은 사람 많고 전세 싼 동네", t)["답"])


def deal(kind, code, day, dong, jibun, apt, won, contract="신규"):
    row = {"ymd": day, "dong": dong, "jibun": jibun, "apt": apt, "area": "84.9", "floor": "3", "built": "2000"}
    return row | ({"price": str(won), "cancel": "", "how": "중개거래"} if kind == "sale" else {"deposit": str(won), "monthly": "0", "contract": contract})


class HomesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        store = self.root / "homes" / "36"  # 세종은 시군구가 하나라 작게 만들 수 있다
        sale = [deal("sale", "36110", f"2026{m:02d}10", "가람동", "10", "옛집", 30000 + m) for m in range(1, 13) for _ in range(2)]
        sale += [deal("sale", "36110", "20261201", "가람동", "99", "새집", 90000)]  # 가게가 없는 번지라 못 잇는다
        rent = [deal("rent", "36110", "20261105", "가람동", "10", "옛집", 20000) for _ in range(6)] + [deal("rent", "36110", "20261105", "가람동", "10", "옛집", 1, "갱신") for _ in range(20)]
        for kind, rows in (("sale", sale), ("rent", rent)):
            (store / kind).mkdir(parents=True)
            pd.DataFrame(rows)[COLS[kind]].to_csv(store / kind / "36110.csv.gz", index=False)
        self.book = {f"{k}/36110": months(FIRST[k], "202612") for k in FIRST}
        (store / "months.json").write_text(json.dumps(self.book))
        (self.root / "link/lots").mkdir(parents=True)
        pd.DataFrame([("3611010100", "36110510", "세종시", "가람동", "한솔동", 5, .5), ("3611010100", "36110520", "세종시", "가람동", "도담동", 5, .5)],
                     columns=["bjd", "dong", "sigungu", "bjd_name", "dong_name", "shops", "share"]).to_csv(self.root / "link/shares.csv.gz", index=False)
        pd.DataFrame([("3611010100100100000", "3611010100", "36110510", 127, 36, 5), ("3611010100100200000", "3611010100", "36110520", 127, 36, 5)],
                     columns=["lot", "bjd", "dong", "lon", "lat", "shops"]).to_csv(self.root / "link/lots/36.csv.gz", index=False)

    def build(self, now=lambda c: c, rows=None):
        return homes.build(self.root, self.root / "homes", NOW, now, rows or {"36110510": 7})

    def test_deals_go_to_the_right_dong(self):
        got = self.build()
        self.assertEqual(got["시도"]["세종"], {"이어짐(%)": 96.0, "마지막 거래": "2026-12-10"})
        self.assertEqual([r[:5] for r in got["동"]], [[7, 24, round(30006.5 / 84.9), 30006, 20000]])  # 갱신 계약과 못 이은 집은 들어가지 않는다

    def test_moved_dong_and_dong_without_row(self):
        self.assertEqual(self.build(lambda c: "36110999", {"36110999": 3})["동"][0][0], 3)
        self.assertEqual(self.build(rows={"36110520": 1})["동"], [])

    def test_gwangju_has_its_own_folder(self):
        """광주는 시군구 코드(12…)의 앞 두 자리가 아니라 「12-gwangju」에 있다. 광주만 집값에서 빠져 있던 것(2026-12-31)."""
        gwangju = set(homes.REGIONS["광주"])
        store = self.root / "homes" / "12-gwangju"
        store.mkdir(parents=True)
        (store / "months.json").write_text(json.dumps({f"{k}/{c}": months(FIRST[k], "202612") for k in FIRST for c in gwangju}))
        self.assertEqual(homes.stores(self.root / "homes", NOW)["광주"], store)

    def test_city_still_being_collected_is_left_out(self):
        self.book["sale/36110"] = self.book["sale/36110"][:-1]
        self.book["sale/36110"].remove("202611")
        (self.root / "homes/36/months.json").write_text(json.dumps(self.book))
        self.assertIsNone(self.build())


class RoomsTest(unittest.TestCase):
    def test_rents_go_to_the_right_dong(self):
        """번지로 행정동을 찾고, 갱신 계약 · 보증금이 큰 계약 · 큰 집은 월세에 넣지 않는다. 덜 받은 시도는 내지 않는다."""
        HomesTest.setUp(self)
        store = self.root / "rooms" / "36"
        store.mkdir(parents=True)
        row = lambda won, jibun="10", m2="30", deposit="500", again="신규": {"ym": "202611", "umdNm": "가람동", "jibun": jibun, "offiNm": "가", "mhouseNm": "가", "excluUseAr": m2, "monthlyRent": str(won), "deposit": deposit, "contractType": again}  # noqa: E731
        rows = [row(40 + i) for i in range(11)] + [row(300, again="갱신")] * 9 + [row(300, deposit="9,000")] * 9 + [row(300, m2="60")] * 9 + [row(90, jibun="20")] * 10
        for kind in ("offi", "villa"):
            pd.DataFrame(rows if kind == "offi" else rows[:0], columns=list(rows[0])).to_csv(store / f"{kind}_36110.csv.gz", index=False)
        book = {f"{k}/36110": months("202501", "202612") for k in ("오피스텔", "빌라")}
        (store / "months.json").write_text(json.dumps(book))
        build = lambda: rooms.build(self.root, self.root / "rooms", NOW, lambda c: c, {"36110510": 7, "36110520": 9})  # noqa: E731
        self.assertEqual(build(), {"시도": {"세종": {"이어짐(%)": 100.0}}, "칸": rooms.COLS, "동": [[7, 45, 500, None], [9, 90, 500, None]]})
        book["빌라/36110"].remove("202610")
        (store / "months.json").write_text(json.dumps(book))
        self.assertIsNone(build())


if __name__ == "__main__":
    unittest.main()
