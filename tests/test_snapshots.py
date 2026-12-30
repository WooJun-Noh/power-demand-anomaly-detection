"""snapshots/ — 가짜 응답으로 시험."""
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from snapshots import run, sources, store
from snapshots.sources import FREE, NotApproved, Source, pages, parse, rows_of, seoul

T = datetime(2026, 12, 26, 13, 0, tzinfo=run.KST)


def src(name="a", fetch=None, gap=10, **kw):
    return Source(name, "제목", "기관", FREE, "http://x", gap, fetch or (lambda key: ([{"v": 1}], [])), **kw)


class Fetch(unittest.TestCase):
    def test_xml_and_json(self):
        x = parse("<response><header><resultCode>00</resultCode></header><body><items><item><a>1</a></item>"
                  "<item><a>2</a></item></items><totalCount>2</totalCount></body></response>")
        self.assertEqual(rows_of(x), [{"a": "1"}, {"a": "2"}])
        self.assertEqual(rows_of({"items": {"item": {"a": 1}}}), [{"a": 1}])
        self.assertEqual(rows_of({"PrkRealtimeInfo": [{"a": 1}]}), [{"a": 1}])

    def test_all_pages_or_nothing(self):
        def fake(url):
            page = int(url.split("pageNo=")[1].split("&")[0])
            return json.dumps({"totalCount": 3, "items": {"item": [{"p": page}] * (2 if page == 1 else 1)}})
        self.assertEqual(len(pages("x", {}, "k", 2, fake)), 3)
        with self.assertRaises(RuntimeError):  # 둘째 쪽이 비면 반쪽을 남기지 않는다
            pages("x", {}, "k", 2, lambda u: json.dumps(
                {"totalCount": 3, "items": {"item": [{"p": 1}] if "pageNo=1&" in u else []}}))

    def test_parking_asks_only_the_cut_pages_again(self):
        """느려진 서버(2026-12-30): 끊긴 쪽만 다시 묻고, 시간이 다 되면 받은 쪽만 쌓고 몇 쪽이 빠졌는지 적는다"""
        now, asked, bad = [0], [], {}
        self.enterContext(mock.patch("time.sleep"))
        self.enterContext(mock.patch("time.monotonic", lambda: now[0]))

        def fake(url):
            page = int(url.split("pageNo=")[1].split("&")[0])
            asked.append(page)
            now[0] += 1
            if bad.get(page):
                said = bad[page].pop()
                if said.startswith("\r"):
                    return said
                raise RuntimeError(said)
            return json.dumps({"totalCount": "60", "PrkRealtimeInfo": [{"p": page}] * 2})
        bad = {2: ["요청 실패: RemoteDisconnected", "\r\n{ result_desc:'fail', result_code:'-999' }"], 25: ["요청 실패: TimeoutError"]}
        rows, errors = sources.parking("k", None, fake, 2)
        self.assertEqual((sorted({r["p"] for r in rows}), len(rows), errors), (list(range(1, 31)), 60, []))
        self.assertEqual((asked.count(2), asked.count(25), len(asked)), (3, 2, 33))
        bad = {7: ["요청 실패: TimeoutError"] * 999}
        rows, errors = sources.parking("k", None, fake, 2)
        self.assertEqual((len(rows), errors), (58, ["1쪽을 못 받음(요청 실패: TimeoutError)"]))
        for said in ("API 오류 22 LIMITED", "포털에 닿지 않는 서버"):  # 다시 물어도 같은 것은 바로 그만둔다
            asked.clear()
            bad = {p: [said] * 99 for p in range(1, 99)}
            with self.assertRaisesRegex(RuntimeError, said):
                sources.parking("k", None, fake, 2)
            self.assertLess(len(asked), 7)

    def test_parking_starts_with_the_oldest_page(self):
        """한 회차에 셋씩만 와도 다음 회차는 못 받은 쪽부터 물어, 일곱 회차면 스무 쪽이 다 모인다"""
        now, memo, seen = [0], {}, set()
        self.enterContext(mock.patch("time.sleep"))
        self.enterContext(mock.patch("time.monotonic", lambda: now[0]))
        self.enterContext(mock.patch("time.time", lambda: now[0]))
        self.enterContext(mock.patch("snapshots.sources.ThreadPoolExecutor", lambda n: mock.MagicMock(__enter__=lambda s: mock.Mock(map=map))))

        def fake(url):
            now[0] += 10
            return json.dumps({"totalCount": "40", "PrkRealtimeInfo": [{"p": int(url.split("pageNo=")[1].split("&")[0])}] * 2})
        for _ in range(7):
            now[0] += 100
            seen |= {r["p"] for r in sources.parking("k", memo, fake, 2, 30)[0]}
        self.assertEqual(seen, set(range(1, 21)))

    def test_partial_is_taken_again_at_once(self):
        got = [([{"v": 1}], ["3쪽을 못 받음"]), ([{"v": 2}], []), ([{"v": 3}], [])]
        for eager, want in ((True, 2), (False, 1)):
            root, left = self.root(), list(got)
            for i in range(3):
                run.collect(root, {"DATA_GO_KR_KEY": "k"}, T + timedelta(minutes=12 * i), [src("p", lambda key, memo=None: left.pop(0), gap=28, eager=eager)])
            self.assertEqual(len(list(root.glob("live/p/*/*"))), want)

    def root(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d)
        return d

    def test_blocked_server_asks_for_a_new_one(self):
        """포털이 막은 서버였다고 워크플로에 알려야 새 서버에서 다시 돈다"""
        out = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, out)
        for open_, want in ((False, "blocked=true\n"), (True, "")):
            (out / "o").write_text("")
            with mock.patch.dict("os.environ", {"GITHUB_OUTPUT": str(out / "o")}), mock.patch.object(run, "collect"), mock.patch.object(run, "reached", lambda: open_):
                run.main(["collect", "--root", str(out)])
            self.assertEqual((out / "o").read_text(), want)

    def test_blocked_server_gives_up_at_once(self):
        """포털이 막은 서버에서는 한 번만 두드리고 포털 자료를 모두 건너뛴다. 다른 곳(서울시)은 그대로 받는다"""
        self.addCleanup(sources.reached.cache_clear)
        for shut in (True, False):
            sources.reached.cache_clear()
            with mock.patch("http.client.HTTPSConnection.connect", side_effect=TimeoutError if shut else None) as knock, \
                    mock.patch("urllib.request.urlopen", lambda url, timeout: io.BytesIO(b"ok")):
                self.assertEqual(sources.get(sources.SEOUL + "/x"), "ok")
                self.assertEqual(knock.call_count, 0)
                for _ in range(5):
                    if shut:
                        with self.assertRaisesRegex(RuntimeError, "닿지 않는"):
                            sources.get(sources.PORTAL + "x?serviceKey=k")
                    else:
                        self.assertEqual(sources.get(sources.PORTAL + "x"), "ok")
                self.assertEqual(knock.call_count, 3 if shut else 1)

    def test_no_data_code_is_empty(self):
        self.assertEqual(pages("x", {}, "k", 2, lambda u: '{"header":{"resultCode":"03"}}'), [])

    def test_bank_keeps_branch_with_its_windows(self):
        one = {"brcd": "001", "tlwnList": [{"tlwnDsncNo": "1", "waitCusCnt": "3"}]}
        body = {"tncd": "0", "brcdListRowcount": "2", "brcdList": [one, one]}
        self.assertEqual(sources.bank_queue("k", lambda u: json.dumps(body)), ([one, one], []))
        shut = {"tncd": "404", "tncdCon": "운영 시간이 아닙니다.", "brcdListRowcount": 0, "brcdList": []}
        self.assertEqual(sources.bank_queue("k", lambda u: json.dumps(shut)), ([], []))
        with self.assertRaises(RuntimeError):
            sources.bank_queue("k", lambda u: json.dumps({**shut, "tncd": "500"}))
        with self.assertRaises(RuntimeError):
            sources.bank_queue("k", lambda u: json.dumps({"tncd": "9", "tncdCon": "오류"}))

    def test_departure_takes_the_terminal_that_works(self):
        ok = json.dumps({"totalCount": 1, "items": [{"gateId": "DG1_E"}]})

        def fake(url):
            if "T2" in url:
                raise NotApproved("활용신청 전")
            return ok
        rows, errors = sources.departure("k", fake)
        self.assertEqual((rows, errors), ([{"terminal": "T1", "gateId": "DG1_E"}], ["활용신청 전"]))

        def none(url):
            raise NotApproved("활용신청 전")
        with self.assertRaises(NotApproved):
            sources.departure("k", none)

    def test_seoul_sample_without_key(self):
        seen = []

        def fake(url):
            seen.append(url)
            return json.dumps({"CITYDATA": {"AREA_NM": "광화문·덕수궁", "AREA_CD": "POI009", "LIVE_PPLTN_STTS": [
                {"AREA_PPLTN_MIN": "1", "AREA_CONGEST_MSG": "긴 말"}], "PRK_STTS": [{"CUR_PRK_YN": "N"}],
                "ROAD_TRAFFIC_STTS": {"AVG_ROAD_DATA": {"ROAD_TRAFFIC_SPD": 16}, "ROAD_TRAFFIC_STTS": [1] * 100},
                "LIVE_CMRCL_STTS": {"AREA_SH_PAYMENT_CNT": "120"}}})
        rows, errors = seoul("", fake)
        self.assertEqual((len(rows), errors, len(seen)), (1, [], 1))
        self.assertIn("/sample/", seen[0])
        self.assertEqual(rows[0]["LIVE_PPLTN_STTS"], {"AREA_PPLTN_MIN": "1"})
        self.assertEqual(rows[0]["AVG_ROAD_DATA"], {"ROAD_TRAFFIC_SPD": 16})
        self.assertEqual(rows[0]["PRK_STTS"], [])

    def test_seoul_keeps_good_places_and_reports_bad(self):
        def fake(url):
            if "POI001" in url:
                return json.dumps({"CITYDATA": {"AREA_CD": "POI001", "LIVE_CMRCL_STTS": None}})
            return json.dumps({"RESULT": {"RESULT.CODE": "ERROR-500"}})
        rows, errors = seoul("k", fake)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(errors), 120)


class Store(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)

    def test_collect_gap_and_failure(self):
        def boom(key):
            raise RuntimeError("막힘")

        def no(key):
            raise NotApproved("활용신청 전")
        ss = [src("bad", boom), src("no", no), src("ok")]
        env = {"DATA_GO_KR_KEY": "k"}
        st = run.collect(self.root, env, T, ss)
        self.assertIn("막힘", st["bad"]["problem"])
        self.assertEqual(st["no"]["problem"], "활용신청 전")
        self.assertEqual(st["ok"]["rows"], 1)
        run.collect(self.root, env, T + timedelta(minutes=5), ss)
        self.assertEqual(len(list(self.root.glob("live/ok/*/*"))), 1)
        run.collect(self.root, env, T + timedelta(minutes=12), ss)
        self.assertEqual(len(list(self.root.glob("live/ok/*/*"))), 2)

    def test_empty_is_fine_only_where_expected(self):
        env = {"DATA_GO_KR_KEY": "k"}
        full = src("q", lambda key: ([{"v": 1}], []), may_be_empty=True)
        shut = src("q", lambda key: ([], []), may_be_empty=True)
        run.collect(self.root, env, T, [full])
        later = T + timedelta(days=5)
        st = run.collect(self.root, env, later, [shut, src("b", lambda key: ([], []))])
        self.assertEqual((st["q"]["problem"], st["b"]["problem"]), ("", "RuntimeError: 0줄"))
        self.assertEqual(len(list(Path(self.root).glob("live/q/*/*"))), 1)
        self.assertEqual(run.stale(st, later, [shut]), [])
        later = T + timedelta(days=9)
        self.assertEqual(len(run.stale(run.collect(self.root, env, later, [shut]), later, [shut])), 1)

    def test_weekly_source_rests_after_failure(self):
        calls = []

        def boom(key):
            calls.append(1)
            raise RuntimeError("막힘")
        ss = [src("big", boom, gap=10000)]
        for hours in (0, 1, 7):
            run.collect(self.root, {"DATA_GO_KR_KEY": "k"}, T + timedelta(hours=hours), ss)
        self.assertEqual(len(calls), 2)

    def test_archive_deletes_only_after_check(self):
        s = src()
        for i in range(2):
            store.write(self.root, s, T + timedelta(minutes=i), [{"i": i}, {"i": i}])
        store.write(self.root, s, T + timedelta(days=1), [{"i": 9}])
        box = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, box)
        broken = [True]

        def gh(*a):
            if a[1] == "view":
                raise subprocess.CalledProcessError(1, "gh")
            if a[1] == "upload":
                shutil.copy(a[3], box)
            if a[1] == "download":
                Path(a[6]).mkdir()
                data = (box / a[4]).read_bytes()
                (Path(a[6]) / a[4]).write_bytes(data[:-3] if broken[0] else data)
        with self.assertRaises(RuntimeError):
            run.archive(self.root, "2026-12-27", gh)
        self.assertEqual(len(list(self.root.glob("live/a/2026-12-26/*"))), 2)
        broken[0] = False
        self.assertEqual(run.archive(self.root, "2026-12-27", gh), 1)
        self.assertFalse((self.root / "live/a/2026-12-26").exists())
        self.assertTrue((self.root / "live/a/2026-12-27").exists())
        got = list(store.read(box / "a_2026-12-26.jsonl.gz"))
        self.assertEqual([r["i"] for _, r in got], [0, 0, 1, 1])
        self.assertEqual(got[2][0], "2026-12-26T13:01:00+09:00")

    def test_alert_opens_once_and_closes(self):
        s, calls, titles = src(), [], []

        def gh(*a):
            calls.append(a[1])
            return json.dumps([{"number": 7, "title": t} for t in titles])
        (self.root / "status.json").write_text(json.dumps({"a": {"last_ok": T.isoformat()}}))
        run.alert(self.root, gh, T + timedelta(hours=5), [s])
        self.assertEqual(calls, ["list"])
        run.alert(self.root, gh, T + timedelta(hours=7), [s])
        self.assertEqual(calls[-1], "create")
        titles.append(run.ISSUE)
        run.alert(self.root, gh, T + timedelta(hours=8), [s])
        self.assertEqual(calls[-1], "list")
        run.alert(self.root, gh, T + timedelta(hours=1), [s])
        self.assertEqual(calls[-1], "close")

    def test_every_source_has_terms(self):
        self.assertTrue(all(s.license and s.page.startswith("http") for s in sources.SOURCES))
        self.assertEqual(len({s.name for s in sources.SOURCES}), len(sources.SOURCES))


if __name__ == "__main__":
    unittest.main()
