"""snapshots/now.py — 공개 now 브랜치에 정한 것만 나가는지, 지금 상태를 맞게 얹는지."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from guard import health
from snapshots import now as n
from snapshots import spare, store
from snapshots.sources import SOURCES

T = datetime(2026, 12, 27, 15, 50, tzinfo=n.KST)


def car(sid, cid="01", stat="2", **kw):
    return {"statId": sid, "chgerId": cid, "statNm": f"{sid} 충전소", "addr": "인천광역시 연수구 송도동 1", "zscode": "28185", "lat": "37.38", "lng": "126.65", "busiNm": "운영사", "busiCall": "1600-0000",
            "useTime": "24시간", "chgerType": "04", "output": "100", "stat": stat, "statUpdDt": "20261227150000", "limitYn": "N", "delYn": "N", "kind": "A0", **kw}


def crowd(code, at="2026-12-27 15:35", **kw):
    return {"AREA_CD": code, "AREA_NM": "홍대 관광특구", "AREA_CONGEST_LVL": "보통", "AREA_PPLTN_MIN": "80000", "AREA_PPLTN_MAX": "82000", "PPLTN_TIME": at, "MALE_PPLTN_RATE": "44.1", "PPLTN_RATE_20": "31.0",
            "FCST_PPLTN": [{"FCST_TIME": "2026-12-27 17:00", "FCST_CONGEST_LVL": "붐빔", "FCST_PPLTN_MIN": "90000", "FCST_PPLTN_MAX": "92000"}], **kw}


class Chargers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root, self.out = Path(self.tmp.name) / "live", Path(self.tmp.name) / "now"
        self.addCleanup(self.tmp.cleanup)

    def run_(self, rows, now=T):
        return n.chargers(self.root, self.out, "k", now, fetch=lambda key: (rows, []))

    def changed(self, now, *rows):
        store.write(self.root, next(s for s in SOURCES if s.name == "ev_status"), now, list(rows))

    def test_only_what_anyone_can_use(self):
        shut = [dict(kind="H0"), dict(limitYn="Y"), dict(delYn="Y"), dict(chgerType="11"), dict(note="외부인 이용 불가"), dict(useTime="입주민 전용"), dict(statNm="세종 버스 차고지")]
        st = self.run_([car("A")] + [car(f"X{i}", **kw) for i, kw in enumerate(shut)])
        self.assertEqual(st["상태"], {"28185": "2"})
        spots = n.load(self.out / "ev" / "list" / st["판"] / "28185.json")
        self.assertEqual(spots, [["A 충전소", "인천광역시 연수구 송도동 1", "송도동", "운영사", "24시간", [100], ""]])

    def test_changes_are_laid_on_the_last_full_list(self):
        self.assertEqual(self.run_([car("A"), car("A", "02", "3"), car("B", stat="9")])["상태"]["28185"], "230")
        self.changed(T - timedelta(minutes=5), car("A", stat="3"))  # 전체를 받기 전의 소식은 쓰지 않는다
        self.changed(T + timedelta(minutes=10), car("A", stat="3"), car("B", stat="2"), car("없는 곳"))
        self.changed(T + timedelta(minutes=20), car("A", "02", "5"))
        st = self.run_([], T + timedelta(minutes=21))
        self.assertEqual(st["상태"]["28185"], "302")
        self.assertEqual(st["때"][:16], "2026-12-27T16:10")

    def test_full_again_after_four_hours_and_keeps_two_editions(self):
        first = self.run_([car("A")])["판"]
        second = self.run_([car("A", stat="3")], T + timedelta(hours=5))
        third = self.run_([car("A")], T + timedelta(hours=10))
        self.assertEqual(second["상태"]["28185"], "3")
        self.assertEqual({p.name for p in (self.out / "ev" / "list").iterdir()}, {second["판"], third["판"]})
        self.assertNotIn(first, {second["판"], third["판"]})
        self.assertEqual(n.load(self.out / "ev" / "memo.json")["맞음(%)"], 0.0)

    def test_failed_full_list_does_not_stop_changes(self):
        self.run_([car("A")])
        self.changed(T + timedelta(hours=5), car("A", stat="3"))

        def broken(key):
            raise RuntimeError("끊김")
        st = n.chargers(self.root, self.out, "k", T + timedelta(hours=5, minutes=1), fetch=broken)
        self.assertEqual(st["상태"]["28185"], "3")

    def test_silent_for_months_is_not_called_free(self):
        self.assertEqual(self.run_([car("A", statUpdDt="20260901000000")])["상태"]["28185"], "0")

    def test_dong_from_the_nearest_neighbour(self):
        rows = [car("A"), car("B", addr="인천광역시 연수구 컨벤시아대로 1", lat="37.381"), car("C", addr="인천광역시 연수구 먼길 1", lat="37.5")]
        st = self.run_(rows)
        self.assertEqual([s[2] for s in n.load(self.out / "ev" / "list" / st["판"] / "28185.json")], ["송도동", "송도동", ""])

    def test_misspelled_ward_is_not_a_name(self):
        rows = [car(f"A{i}", addr="충청북도 청주시 흥덕구 1", zscode="43110") for i in range(3)] + [car("B", addr="충청북도 청주시 홍덕구 1", zscode="43110")]
        self.run_(rows)
        self.assertEqual(n.load(self.out / "ev" / "places.json")["43110"][2], ["흥덕구"])


class Public(unittest.TestCase):
    def test_seoul_keeps_only_crowd_and_people(self):
        """나이 · 성별 비율이나 카드 소비는 나가지 않는다."""
        want = ["홍대 관광특구", "보통", 80000, 82000, "2026-12-27 15:35", [["2026-12-27 17:00", "붐빔", 90000, 92000]]]
        self.assertEqual(n.place(crowd("POI007")), want)
        got = n.seoul("none", "k", T, fetch=lambda url: json.dumps({"SeoulRtd.citydata_ppltn": [crowd("x")]}))
        self.assertEqual(len(got), len(n.PLACES))
        self.assertEqual(got[0], want)
        self.assertEqual(n.seoul("none", "k", T, fetch=lambda url: json.dumps({"SeoulRtd.citydata_ppltn": [crowd("x", "2026-12-27 12:00")]})), [])

    def test_seoul_falls_back_to_what_was_stored(self):
        with tempfile.TemporaryDirectory() as tmp:
            code = next(iter(n.PLACES))
            store.write(tmp, next(s for s in SOURCES if s.name == "seoul_city"), T - timedelta(minutes=20), [{"AREA_CD": code, "LIVE_PPLTN_STTS": crowd(code), "LIVE_CMRCL_STTS": {"AREA_CMRCL_LVL": "바쁜"}}])

            def broken(url):
                raise OSError(url)
            self.assertEqual(n.seoul(tmp, "k", T, fetch=broken), [n.place(crowd(code))])

    def test_nothing_else_stays_in_the_branch(self):
        with tempfile.TemporaryDirectory() as tmp:
            for f in ("ev_charger.json.gz", "seoul.json", "live/a.jsonl.gz", "ev/state.json", ".git/HEAD"):
                (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / f).write_text("{}")
            with mock.patch.object(n, "seoul", return_value=[]), mock.patch.object(n, "chargers", return_value=None):
                n.main(["--root", tmp, "--out", tmp])
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"ev", ".git", "README.md", spare.MEMO})

    def test_health_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(health.now_values(tmp, T)[1])
            n.write(Path(tmp) / "seoul.json", {"곳": [n.place(crowd("x"))]})
            n.write(Path(tmp) / "ev" / "state.json", {"전체": "2026-12-27T12:00:00+09:00", "때": "2026-12-27T15:40:00+09:00"})
            for f in [*spare.FILES.values(), "air.json"]:
                n.write(Path(tmp) / f, {"때": "2026-12-27T15:30:00+09:00"})
            self.assertFalse(health.now_values(tmp, T)[1])
            self.assertIn("서울 혼잡도", health.now_values(tmp, T + timedelta(hours=3))[2])

    def test_seoul_and_chargers_go_out_even_if_the_rest_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            n.write(Path(tmp) / "parking.json", {"때": "옛것"})
            with mock.patch.object(n, "seoul", return_value=[]), mock.patch.object(n, "chargers", return_value=None), mock.patch.object(spare, "build", side_effect=KeyError("자료")):
                n.main(["--root", tmp, "--out", tmp])
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"README.md"})


NAMES = {"28185": ["연수구", {}, []], "41110": ["수원시", {}, ["팔달구"]], "41610": ["광주시", {}, []], "12270": ["남구", {}, []], "26290": ["남구", {}, []], "36110": ["세종시", {}, []]}


class Spare(unittest.TestCase):
    """값을 보내지 않으면서 0이나 옛 값을 채워 둔 곳을 「만차」나 「자리 많음」으로 내지 않는다."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root, self.out = Path(tmp.name) / "live", Path(tmp.name) / "now"
        self.out.mkdir()

    def put(self, name, at, *rows):
        store.write(self.root, next(s for s in SOURCES if s.name == name), at, list(rows))

    def build(self, now=T):
        spare.build(self.root, self.out, now, NAMES, n.recent, n.write, n.load, n.dong, n.near, n.spot)
        return {k: n.load(self.out / f) for k, f in spare.FILES.items()}

    @staticmethod
    def lot(k, free, total=100, addr="경기 수원시 팔달구 인계동 1"):
        return {"prk_center_id": k, "prk_plce_nm": k, "prk_plce_adres": addr, "pkfc_ParkingLots_total": str(total), "pkfc_Available_ParkingLots_total": str(free), "prk_plce_entrc_la": "37.26", "prk_plce_entrc_lo": "127.03"}

    def test_only_lots_that_move(self):
        for i in range(6):
            self.put("parking", T - timedelta(minutes=30 * (6 - i)), self.lot("산 곳", 50 - i), self.lot("늘 0", 0), self.lot("늘 빔", 100), self.lot("끊겼다 붙었다", 90 * (i % 2)), self.lot("넘침", 101 + i), self.lot("모르는 곳", 50 - i, addr="어디 1"))
        got = self.build()["parking"]
        self.assertEqual(got["곳"], [["41110", "팔달구", "인계동", "산 곳", "경기 수원시 팔달구 인계동 1", 100, 45]])
        self.assertEqual(got["때"][:16], "2026-12-27T15:20")

    def test_memo_carries_over_midnight_and_ends_after_a_quiet_day(self):
        for i in range(6):
            self.put("parking", T - timedelta(minutes=30 * (6 - i)), self.lot("산 곳", 50 - i))
        self.build()
        for f in (self.root / "live" / "parking").rglob("*.gz"):  # 하루가 지나 옮겨 간 회차
            f.unlink()
        self.put("parking", T + timedelta(hours=10), self.lot("산 곳", 45))
        self.assertEqual(len(self.build(T + timedelta(hours=10, minutes=5))["parking"]["곳"]), 1)
        for h in range(12, 37, 2):  # 안 온 열 시간은 그대로였는지 알 수 없어 세지 않는다
            self.put("parking", T + timedelta(hours=h), self.lot("산 곳", 45))
        self.assertEqual(self.build(T + timedelta(hours=36, minutes=5))["parking"]["곳"], [])

    def test_parking_joins_half_rounds(self):
        """서버가 느린 날은 한 회차에 일부만 온다. 앞 회차로 채워 다 모이면 내고, 모자라면 내지 않는다"""
        for i in range(6):
            self.put("parking", T - timedelta(minutes=30 * (6 - i)), self.lot("가", 50 - i), self.lot("나", 50 - i))
        self.assertEqual(len(self.build()["parking"]["곳"]), 2)
        self.put("parking", T + timedelta(hours=3), self.lot("가", 40))
        self.assertIsNone(self.build(T + timedelta(hours=3, minutes=5))["parking"])  # 「나」가 두 시간 안에 없다
        self.put("parking", T + timedelta(hours=3, minutes=12), self.lot("나", 30))
        self.put("parking", T + timedelta(hours=3, minutes=24), self.lot("나", 20))
        got = self.build(T + timedelta(hours=3, minutes=30))["parking"]
        self.assertEqual({r[3]: r[6] for r in got["곳"]}, {"가": 40, "나": 20})
        self.assertEqual(got["때"], (T + timedelta(hours=3)).isoformat(timespec="seconds"))

    def test_nothing_received_leaves_nothing(self):
        n.write(self.out / "parking.json", {"때": "옛것"})
        self.assertEqual(self.build(), dict.fromkeys(spare.FILES))

    def test_rooms(self):
        def room(k, busy, free, told="20261227153000", total=100, **kw):
            return {"stdgCd": "2818500000", "lclgvNm": "인천광역시 연수구", "pblibId": "P", "pblibNm": "연수청학도서관", "rdrmId": k, "rdrmNm": k, "tseatCnt": str(total), "useSeatCnt": str(busy), "rmndSeatCnt": str(free), "totDt": told, **kw}
        self.put("library_seat", T - timedelta(minutes=50), room("비었다 참", 3, 97), room("늘 0명", 0, 100))
        self.put("library_seat", T - timedelta(minutes=20), room("일반", 30, 70), room("장애인석", 30, 70), room("늘 0명", 0, 100), room("옛 값", 40, 60, "20261108000000"), room("비었다 참", 0, 100), room("빈칸", "", ""), room("배치도", 0, 0, total=0))
        self.assertEqual(self.build()["library_seat"]["곳"], [["28185", "연수청학도서관", "비었다 참", 100, 100], ["28185", "연수청학도서관", "일반", 100, 70]])

    def test_desks(self):
        def desk(code, name, task, wait, told="20261227154500"):
            return {"stdgCd": code, "csoSn": name, "csoNm": name, "taskNo": task, "taskNm": task, "wtngCnt": str(wait), "totDt": told}
        self.put("office_queue", T - timedelta(minutes=5), desk("2915500000", "남구청", "여권 접수", 3), desk("2915500000", "남구청", "여권 접수", 3), desk("2629000000", "부산광역시 남구", "여권접수", 2), desk("4161000000", "광주시청", "가압관계 신고", 1),
                 desk("5000000000", "제주특별자치도청", "여권신청", 4), desk("4111000000", "수원특례시청", "여권찾기", 5, "20261225120000"), desk("4115000000", "의정부시청", "여권신청", 5, "20261124054300"))
        got = self.build()["office_queue"]
        self.assertEqual(got["곳"], [["12270", "광주 남구청"], ["26290", "부산 남구청"], ["41110", "경기 수원시청"], ["41610", "경기 광주시청"], ["50", "제주특별자치도청"]])
        self.assertEqual(got["창구"], [["광주 남구청", "여권 접수", 3], ["부산 남구청", "여권접수", 2], ["경기 광주시청", "가족관계 신고", 1], ["제주특별자치도청", "여권신청", 4]])

    def test_gates(self):
        def gate(term, k, wait, hours="05:00~22:00", told="20261227155000"):
            return {"terminal": term, "gateId": k, "waitTime": wait, "waitLength": "9", "occurtime": told, "operatingTime": hours}
        self.put("departure_queue", T - timedelta(minutes=5), gate("T1", "DG3_E", "60+"), gate("T1", "DG1_W", "6", " "), gate("T2", "DG1_A", "15"), gate("T2", "DG1_B", "15", told="20261227120000"), gate("T2", "DG1_C", ""))
        self.assertEqual(self.build()["departure_queue"]["곳"], [[1, 1, "서편", 6, ""], [1, 3, "동편", 60, "05:00~22:00"], [2, 1, "A", 15, "05:00~22:00"]])
        self.put("departure_queue", T, gate("T2", "DG1_A", "9", told="20261227155900"))  # 한 회차에 1터미널이 통째로 빠졌다
        self.assertEqual(self.build()["departure_queue"]["곳"], [[1, 1, "서편", None, ""], [1, 3, "동편", None, "05:00~22:00"], [2, 1, "A", 9, "05:00~22:00"]])

    def test_only_bikes_that_move(self):
        def rack(k, n, name="108. 서교동 사거리", lat="37.5527"):
            return {"lcgvmnInstCd": "1100000000", "lcgvmnInstNm": "서울특별시", "rntstnId": k, "rntstnNm": name, "lat": lat, "lot": "126.9186", "bcyclTpkctNocs": str(n)}
        names = NAMES | {"11440": ["마포구", {}, []]}
        with mock.patch.dict(NAMES, names):
            for i in range(3):
                self.put("bike", T - timedelta(minutes=70 - 30 * i), rack("ST-10", 4 + i), rack("늘 0", 0), rack("새로 생김", i, "새 대여소", "37.5530"), rack("창고", 500 + i, "누비자운영센터"))
            self.assertEqual(self.build()["bike"]["곳"], [["11440", "", "서교동", "새 대여소", 2], ["11440", "", "서교동", "서교동 사거리", 6]])
            for i in range(3):  # 도시가 통째로 하루 넘게 멈추면 뺀다
                self.put("bike", T + timedelta(hours=26, minutes=i), rack("ST-10", 6), rack("새로 생김", 2))
            self.assertEqual(self.build(T + timedelta(hours=26, minutes=5))["bike"]["곳"], [])


if __name__ == "__main__":
    unittest.main()
