"""snapshots/now.py — 공개 now 브랜치에 정한 것만 나가는지, 지금 상태를 맞게 얹는지."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from guard import health
from snapshots import now as n
from snapshots import store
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
            self.assertEqual({p.name for p in Path(tmp).iterdir()}, {"ev", ".git", "README.md"})

    def test_health_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertTrue(health.now_values(tmp, T)[1])
            n.write(Path(tmp) / "seoul.json", {"곳": [n.place(crowd("x"))]})
            n.write(Path(tmp) / "ev" / "state.json", {"전체": "2026-12-27T12:00:00+09:00", "때": "2026-12-27T15:40:00+09:00"})
            self.assertFalse(health.now_values(tmp, T)[1])
            self.assertIn("서울 혼잡도", health.now_values(tmp, T + timedelta(hours=3))[2])


if __name__ == "__main__":
    unittest.main()
