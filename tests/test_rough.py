"""snapshots/usual.py — 주는 쪽이 멈췄을 때의 어림. 지어낸 값으로 시험."""
import json
import math
import re
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from analyst.ask import live
from guard import health
from snapshots import now as n
from snapshots import parking_more, sources, spare, store, usual
from snapshots.sources import SOURCES

MON = datetime(2026, 12, 14, tzinfo=n.KST)
NAMES = {"41110": ["수원시", {"인계동": 9}, ["팔달구"]]}


def free(at):
    """낮에 차고 밤에 비는 주차장. 쉬는 날에는 늘 반쯤 빈다."""
    return 50 if usual.rest(at.date()) else round(50 + 40 * math.cos(at.hour / 24 * 2 * math.pi))


def lot(k, v, total=100, name=None):
    return {"prk_center_id": k, "prk_plce_nm": name or k, "prk_plce_adres": "경기 수원시 팔달구 인계동 1", "pkfc_ParkingLots_total": str(total), "pkfc_Available_ParkingLots_total": str(v), "prk_plce_entrc_la": "37.26", "prk_plce_entrc_lo": "127.03"}


def days(d, *more):
    return [(t, [lot("가", free(t)), *more]) for t in (MON + timedelta(minutes=30 * i) for i in range(48 * d))]


class Guess(unittest.TestCase):
    def test_follows_the_clock_not_the_last_value(self):
        e = usual.learn({}, "parking", days(4))["곳"]["가"]  # 월~목. 마지막 값은 목요일 밤 11시 반의 89
        for h in (3, 12, 20):
            at = MON + timedelta(days=4, hours=h)
            v, low, high = usual.guess(e, at)
            self.assertLessEqual(abs(v - free(at)), 8, h)
            self.assertTrue(low <= free(at) <= high)

    def test_near_the_last_value_when_it_just_stopped(self):
        book = usual.learn({}, "parking", days(4))
        at = MON + timedelta(days=4, hours=11, minutes=30)
        usual.learn(book, "parking", [(at, [lot("가", 60)])])  # 평소에는 거의 차는데 오늘은 비었다
        e = book["곳"]["가"]
        self.assertGreater(usual.guess(e, at + timedelta(hours=2))[0], usual.guess(e, at + timedelta(hours=24))[0] + 15)

    def test_never_moved_is_not_learned(self):
        book = usual.learn({}, "parking", days(2, lot("늘 0", 0), lot("넘침", 120)))
        self.assertIsNone(usual.guess(book["곳"]["늘 0"], MON + timedelta(days=2)))
        self.assertNotIn("넘침", book["곳"])

    def test_score_against_what_came_later(self):
        book = usual.learn({}, "parking", days(4))
        self.assertEqual(book["성적"], {})
        at = MON + timedelta(days=4, hours=12)
        usual.learn(book, "parking", [(at, [lot("가", 30)])])
        self.assertEqual(list(book["성적"]), ["24"])
        count, off, inside = book["성적"]["24"]
        self.assertEqual(count, 1)
        self.assertAlmostEqual(off, .2, delta=.06)
        self.assertEqual(usual.missed(book, "parking"), usual.TRIED["parking"])  # 몇 번 안 되면 미리 재 둔 값

    def test_old_reading_room_values_are_not_learned(self):
        r = {"stdgCd": "1", "pblibId": "2", "rdrmId": "3", "rmndSeatCnt": "4", "tseatCnt": "9", "totDt": "20261108000000"}
        self.assertEqual(usual.library(r, MON), ("1/2/3", None, 9))
        self.assertEqual(usual.library(r | {"totDt": f"{MON:%Y%m%d%H%M%S}"}, MON)[1], 4)


class Outage(unittest.TestCase):
    """쌓기 → 배우기 → 내기 → 답하기를 이어서."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.out = Path(tmp.name) / "live", Path(tmp.name) / "now"
        n.write(self.out / "ev" / "places.json", NAMES)

    def put(self, name, at, *rows):
        return store.write(self.root, next(s for s in SOURCES if s.name == name), at, list(rows))

    def build(self, at):
        usual.update(self.root, now=at)
        spare.build(self.root, self.out, at, NAMES, n.recent, n.write, n.load, n.dong, n.near, n.spot)
        return n.load(self.out / "parking.json")

    def say(self, q, at):
        f = live.Files()
        for p in ("ev/places.json", "parking.json"):
            f.put(p, (self.out / p).read_text() if (self.out / p).exists() else None)
        return live.reply(q, f, at.replace(tzinfo=None))

    def fill(self, *more):
        for at, rows in days(2, *more):
            self.put("parking", at, *rows, lot("나", free(at) // 2))
        return MON + timedelta(days=2)

    def test_half_then_nothing_then_too_long(self):
        end = self.fill()
        self.assertEqual([len(r) for r in self.build(end)["곳"]], [7, 7])
        raw = sorted((self.root / "live").rglob("*.gz"))
        self.put("parking", end + timedelta(hours=6), lot("가", 40))  # 한 곳만 들어온다
        got = self.build(end + timedelta(hours=6, minutes=10))
        self.assertEqual([len(r) for r in got["곳"]], [7, 8])
        self.assertEqual(got["곳"][1][7][2:], ["2026-12-15T23:30", 44])
        text = self.say("수원에 빈 주차장 있어?", end + timedelta(hours=6, minutes=12))
        self.assertIn("2곳 가운데 1곳은 새 값이 들어오지 않아, 마지막 실제 값(어제 오후 11시 30분)", text["답"])
        self.assertIn("평균 전체 자리의 10%쯤 달랐습니다", text["답"])
        self.assertTrue(any("실제" in x for x in text["줄"]) and any("어림(어제 오후 11시 30분에는 44)" in x for x in text["줄"]))

        late = end + timedelta(hours=20)
        self.assertEqual([len(r) for r in self.build(late)["곳"]], [8, 8])
        one = self.say("가 주차장 수원 인계동 자리 있어?", late)["답"]
        self.assertIn("어림합니다", one)
        bad = health.now_values(self.out, late)[2]
        self.assertIn("주차장(값이 안 와 2곳 가운데 2곳을 어림)", bad)
        self.assertEqual(len(sorted((self.root / "live").rglob("*.gz"))), len(raw) + 1)  # 어림을 원자료에 쌓지 않는다

        gone = end + timedelta(days=3, hours=7)
        self.assertIsNone(self.build(gone))
        self.assertIn("지금은 알 수 없습니다", self.say("수원에 빈 주차장 있어?", gone)["답"])

    def test_one_lot_says_the_range_and_the_last_value(self):
        for at, rows in days(2):
            self.put("parking", at, *rows)
        at = MON + timedelta(days=2, hours=12)
        self.build(at)
        text = self.say("수원에 빈 주차장 있어?", at)["답"]
        self.assertRegex(text, r"「가」에는 지금 100자리 가운데 약 \d+자리가 비어 있을 것으로 어림합니다\(\d+~\d+자리, 낮 12시 기준\)\. 새 값이 들어오지 않아, 어제 오후 11시 30분의 실제 값\(89자리\)")

    def test_airport_lots_come_from_the_airport(self):
        end = self.fill(lot("공", 500, 2000, "김포국제공항 국내선 제1주차장"))
        self.put("parking", end - timedelta(minutes=20), lot("공", 480, 2000, "김포국제공항 국내선 제1주차장"))
        self.build(end)
        for i in range(4):
            self.put("airport_parking", end + timedelta(hours=5, minutes=20 * i), {"aprKor": "김포국제공항", "parkingAirportCodeName": "국내선 제1주차장", "parkingFullSpace": 2000, "parkingIstay": 1700 + i}, {"aprKor": "무안국제공항", "parkingAirportCodeName": "여객주차장", "parkingFullSpace": 2467, "parkingIstay": 0})
        got = {r[3]: r for r in self.build(end + timedelta(hours=6, minutes=10))["곳"]}
        self.assertEqual(got["김포국제공항 국내선 제1주차장"][5:], [2000, 297])
        self.assertEqual(len(got["가"]), 8)
        self.assertIn("한국공항공사", self.say("수원에 빈 주차장 있어?", end + timedelta(hours=6, minutes=12))["메모"][0])
        memo = n.load(self.out / spare.MEMO)["parking"]["값"]["공"]
        self.build(end + timedelta(hours=6, minutes=30))
        self.assertEqual(n.load(self.out / spare.MEMO)["parking"]["값"]["공"], memo)  # 같은 회차를 두 번 세지 않는다

    def test_city_lots_join_or_replace_the_national_ones(self):
        end = self.fill(lot("42202-19299-00001-00-1", 50, 103, "수성못공영주차장"))
        names = NAMES | {"27260": ["수성구", "대구", []], "30230": ["대덕구", "대전", []], "12130": ["여수시", "전남", []], "28110": ["영종구", "인천", []]}
        n.write(self.out / "ev" / "places.json", names)
        for i in range(5):
            at = end + timedelta(minutes=20 * i)
            self.put("suseong_parking", at, {"prkPlceId": "155-2-000063", "prkPlceNm": "수성못공영주차장", "parkngCo": "105", "mrgnParkngCo": str(77 - i)}, {"prkPlceId": "없는 번호", "parkngCo": "9", "mrgnParkngCo": "1"})
            self.put("yeosu_parking", at, {"id": "13", "placeName": "이순신광장(주차관제센터)", "address": "전남 여수시 (중앙동) 중앙동 6", "ecnt": 102, "ucnt": 99 + i, "acnt": 3 - i, "availabilityReceived": True}, {"id": "99", "placeName": "꺼진 곳", "address": "전남 여수시 1", "ecnt": 5, "acnt": i, "availabilityReceived": False})
            self.put("daejeon_parking", at, {"name": "신탄진역 앞 공영주차장", "address": "신탄진동 140-25", "구": "대덕구", "totalQty": "75", "resQty": str(50 - i)})
            self.put("incheon_parking", at, {"floor": "T1 단기주차장지하1층", "parking": str(519 + i - 4), "parkingarea": "520"}, {"floor": "T1 장기 P2 주차장", "parking": str(2500 if i == 0 else 2800 + i), "parkingarea": "2581"})
            self.put("parking", at + timedelta(minutes=1), lot("가", 50 + i), lot("42202-19299-00001-00-1", 9 * i, 103, "수성못공영주차장"))  # 전국 값은 쓰지 않는다
        usual.update(self.root, now=at)
        spare.build(self.root, self.out, at + timedelta(minutes=5), names, n.recent, n.write, n.load, n.dong, n.near, n.spot)
        got = {r[3]: r for r in n.load(self.out / "parking.json")["곳"]}
        self.assertEqual(got["수성못공영주차장"][5:], [105, 73])
        when = n.load(self.out / "parking.json")["시군구마다"]
        self.assertEqual(when["27260"][:16], at.isoformat()[:16])  # 전국에서 가장 오래된 때가 아니라 그곳의 값을 받은 때
        self.assertEqual(got["이순신광장 공영주차장"][:1] + got["이순신광장 공영주차장"][4:], ["12130", "전남 여수시 중앙동 6", 102, 0])
        self.assertEqual(got["신탄진역 앞 공영주차장"][:1] + got["신탄진역 앞 공영주차장"][4:], ["30230", "대전광역시 대덕구 신탄진동 140-25", 75, 46])
        self.assertEqual(got["인천국제공항 T1 단기주차장지하1층"][5:], [520, 1])
        self.assertNotIn("꺼진 곳 공영주차장", got)
        self.assertEqual(got["인천국제공항 T1 장기 P2 주차장"][5:], [2581, 0])  # 내내 넘쳐 0이어도, 댄 차의 수가 바뀌므로 만차로 답한다

    def test_says_when_its_own_town_was_heard(self):
        at = self.build(self.fill()) and MON + timedelta(days=2)
        d = n.load(self.out / "parking.json")
        v = [r[:7] for r in d["곳"]]
        code, heard = v[0][0], at - timedelta(minutes=5)
        n.write(self.out / "parking.json", {"때": at.isoformat(), "받은 때": (at - timedelta(minutes=80)).isoformat(), "시군구마다": {code: heard.isoformat()}, "곳": [r for r in v if r[0] == code], "어긋남(%)": 9})
        said = self.say(f"{NAMES[code][0]} 주차장 자리 있어?", at)["답"]
        self.assertIn(live.clock(heard.replace(tzinfo=None), at.replace(tzinfo=None)), said)
        self.assertNotIn("늦게", said)

    def test_seoul_lots(self):
        row = lambda code, name, addr, full, busy, on="1": {"PKLT_CD": code, "PKLT_NM": name, "ADDR": addr, "PRK_STTS_YN": on, "TPKCT": full, "NOW_PRK_VHCL_CNT": busy, "BSC_PRK_CRG": 430}  # noqa: E731
        text = json.dumps({"GetParkingInfo": {"list_total_count": 5, "RESULT": {"CODE": "INFO-000"}, "row": [row("171721", "세종로 공영주차장(시)", "종로구 세종로 80-1", 1260.0, 28.0), row("171730", "종묘주차장 공영주차장(시)", "종로구 훈정동 2-0", 1312.0, 1400.0), row("2877728", "양재역 공영주차장(시)", "서초구 양재동 23-0", 885.0, 169.0), row("171", "명일파출소 공영주차장(시)", "강동구 명일동 1", 9.0, 2.0), row("1", "꺼진 공영주차장(시)", "중구 1", 9.0, 0.0, "0")]}}, ensure_ascii=False)
        rows, _ = sources.seoul_parking("k", lambda url: text)
        self.assertNotIn("BSC_PRK_CRG", rows[0])
        got = [(r[parking_more.ID], r[parking_more.NAME], r[parking_more.ADDR], r[parking_more.TOTAL], r[parking_more.FREE]) for r in parking_more.turned("seoul_parking", [(MON, rows)], {})[0][1]]
        self.assertEqual(got, [("03172-11291-00001-00-1", "세종로 공영주차장", "서울특별시 종로구 세종로 80-1", 1260, 1232), ("03135-11291-00001-00-1", "종묘 공영주차장", "서울특별시 종로구 훈정동 2", 1312, 0), ("06749-19299-00001-00-1", "양재역 공영주차장", "서울특별시 서초구 양재동 23", 885, 716), ("seoul_parking/171", "명일파출소 공영주차장", "서울특별시 강동구 명일동 1", 9, 7)])
        with self.assertRaisesRegex(RuntimeError, "INFO-100"):
            sources.seoul_parking("k", lambda url: '{"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키"}}')

    def test_one_national_number_per_lot(self):
        for source in ("incheon_parking", "suseong_parking", "seoul_parking"):
            ids = [r[parking_more.ID] for r in parking_more.places(source).values() if r[parking_more.ID]]
            self.assertEqual(len(ids), len(set(ids)), source)

    def test_daejeon_keeps_counted_lots_and_finds_the_district(self):
        def reply(url):
            page = int(re.search(r"pageNo=(\d+)", url)[1])
            if page == 2:
                raise RuntimeError("끊김")
            v = {1: [{"name": "가", "address": "대덕구 신탄진동 1", "totalQty": ""}, {"name": "나", "address": "신탄진동 140-25", "totalQty": "75", "resQty": "5"}], 3: [{"name": "다", "address": "대전서구대덕대로216", "totalQty": "9", "resQty": "5"}]}[page]
            return json.dumps({"response": {"body": {"items": v, "totalCount": 103}}}, ensure_ascii=False)
        rows, errors = sources.daejeon("k", reply)
        self.assertEqual(errors, ["2쪽: 끊김"])
        self.assertEqual([(r["name"], r.get("구")) for r in rows], [("나", "대덕구"), ("다", None)])
        self.assertEqual([x[0][parking_more.ADDR] for x in parking_more.daejeon(rows, {})], ["대전광역시 대덕구 신탄진동 140-25", "대전광역시 서구 대덕대로216"])

    def test_first_run_learns_from_past_day_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for at, rows in days(2):
                self.put("parking", at, *rows)
            for _, day, folder in store.past_days(self.root, "2026-12-16"):
                store.bundle(folder, Path(tmp) / f"parking_{day}.jsonl.gz")
                for f in folder.iterdir():
                    f.unlink()
            past = lambda name, day: [f] if (f := Path(tmp) / f"{name}_{day}.jsonl.gz").exists() else []  # noqa: E731
            at = MON + timedelta(days=2, hours=1)
            self.assertEqual(usual.update(self.root, past, at)["parking"], 96)
            self.assertEqual(usual.update(self.root, past, at)["parking"], 0)
            self.assertIn("꼴", usual.load(self.root, "parking")["곳"]["가"])


class Seoul(unittest.TestCase):
    NOW = datetime(2026, 12, 14, 18, 10)
    ROW = ["강남역", "보통", 40000, 42000, "2026-12-14 12:00", [["2026-12-14 15:00", "약간 붐빔", 60000, 62000], ["2026-12-14 18:00", "붐빔", 80000, 82000], ["2026-12-14 21:00", "보통", 50000, 52000]]]

    def test_their_own_forecast_fills_in(self):
        got = live.today({"곳": [self.ROW]}, self.NOW)["강남역"]
        self.assertEqual((got[1], got[3], got[4], len(got[5]), got[6]), ("붐빔", 82000, "2026-12-14 18:00", 1, "2026-12-14 12:00"))
        f = live.Files()
        f.put("seoul.json", json.dumps({"곳": [self.ROW]}))
        text = live.crowd("지금 강남역 붐벼?", f, self.NOW)["답"]
        self.assertTrue(text.startswith("새 값이 낮 12시 뒤로 들어오지 않아, 서울시가 그때 낸 예상으로 답합니다."), text)
        self.assertIn("많이 붐빕니다(오후 6시 기준)", text)
        self.assertEqual(live.today({"곳": [self.ROW]}, self.NOW + timedelta(hours=5)), {})

    def test_kept_for_half_a_day(self):
        at = self.NOW.replace(tzinfo=n.KST)
        self.assertEqual(n.kept([], {"곳": [self.ROW]}, at), [self.ROW])
        self.assertEqual(n.kept([["강남역", "여유"]], {"곳": [self.ROW]}, at), [["강남역", "여유"]])
        self.assertEqual(n.kept([], {"곳": [self.ROW]}, at + timedelta(hours=7)), [])


if __name__ == "__main__":
    unittest.main()
