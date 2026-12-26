"""가짜 응답으로 수집기를 시험한다(네트워크 없음).

    python -m unittest discover -s tests
"""

import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from analyst import collect
from analyst.sources import base, kma_asos, kpx_now, kpx_smp, kpx_solar, kpx_today


def fake_response(items, total, code="00"):
    return {"response": {"header": {"resultCode": code, "resultMsg": "NORMAL_SERVICE"},
                         "body": {"items": {"item": items}, "totalCount": total}}}


class FakeGet:
    """페이지 번호에 맞춰 응답을 돌려주고, 받은 요청을 기록한다."""

    def __init__(self, total, code="00"):
        self.total, self.code, self.calls = total, code, []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        return fake_response([{"pageNo": params["pageNo"]}], self.total, self.code)


class TestBase(unittest.TestCase):
    def test_paging_reads_every_page(self):
        get = FakeGet(total=250)
        pages = base.fetch_all_pages("u", {}, rows=100, get=get)
        self.assertEqual(len(pages), 3)
        self.assertEqual([c[1]["pageNo"] for c in get.calls], [1, 2, 3])

    def test_error_code_stops(self):
        with self.assertRaises(RuntimeError):
            base.fetch_all_pages("u", {}, get=FakeGet(total=1, code="30"))

    def test_no_total_count_means_one_page(self):
        pages = base.fetch_all_pages("u", {}, get=lambda u, p: {"anything": 1})
        self.assertEqual(len(pages), 1)


class TestRetry(unittest.TestCase):
    def test_remote_disconnect_is_retried(self):
        import http.client
        from unittest import mock
        calls = []

        class Res:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok": 1}'

        def fake_open(url, timeout):
            calls.append(1)
            if len(calls) == 1:
                raise http.client.RemoteDisconnected("Remote end closed connection without response")
            return Res()
        with mock.patch("urllib.request.urlopen", fake_open), mock.patch("time.sleep"):
            self.assertEqual(base.http_get_json("u", {}), {"ok": 1})
        self.assertEqual(len(calls), 2)


class TestReach(unittest.TestCase):
    def check(self, effects, key="K"):
        from unittest import mock
        with mock.patch("http.client.HTTPSConnection.connect", side_effect=effects) as conn, \
                mock.patch.dict(os.environ, {base.KEY_ENV: key}):
            return collect.main(["check"]), conn.call_count

    def test_blocked_after_three_timeouts(self):
        self.assertEqual(self.check(TimeoutError("timed out")), (1, 3))

    def test_one_drop_is_not_blocked(self):
        self.assertEqual(self.check([ConnectionResetError(), None]), (0, 2))

    def test_no_key_does_not_connect(self):
        self.assertEqual(self.check(TimeoutError(), key=""), (0, 0))


class TestRequestLimit(unittest.TestCase):
    """12분마다 실행돼도 하루 100번 한도를 넘지 않는다."""

    def run_day(self, fail_at=()):
        from datetime import datetime, timedelta
        from unittest import mock
        times, start = [], datetime(2026, 12, 22, 0, 1, tzinfo=base.KST)
        with tempfile.TemporaryDirectory() as root:
            for i in range(120):
                now = start + timedelta(minutes=12 * i)

                def get(url, params, now=now, i=i):
                    if i in fail_at:
                        raise RuntimeError("timed out")
                    if url == kpx_today.URL:
                        times.append(now)
                    return fake_response([{}], 1)
                jobs = [mock.Mock(NAME=m.NAME, collect=lambda r, k, m=m: m.collect(r, k, get=get))
                        for m in (kpx_now, kpx_today)]
                with mock.patch.object(collect, "plugins", return_value=jobs), \
                        mock.patch.object(collect, "now_kst", return_value=now), \
                        mock.patch.object(kpx_now, "now_kst", return_value=now), \
                        mock.patch.object(kpx_today, "now_kst", return_value=now), \
                        mock.patch.dict(os.environ, {base.KEY_ENV: "K"}):
                    self.assertEqual(collect.main(["hourly", "--out", root]), 1 if i in fail_at else 0)
        return times

    def test_every_other_run_and_last_value_kept(self):
        times = self.run_day()
        self.assertLessEqual(len(times), 62)
        self.assertEqual(times[-1].strftime("%H:%M"), "23:49")
        self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])).seconds, 24 * 60)

    def test_failed_run_is_retried_by_the_next(self):
        times = [t.strftime("%H:%M") for t in self.run_day(fail_at=(2,))]
        self.assertEqual(times[:2], ["00:01", "00:37"])


class TestSources(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        kma_asos.PAUSE = 0

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop(kpx_now.URL_ENV, None)

    def read_lines(self, source, day):
        path = Path(self.root) / "raw" / source / f"{day}.jsonl"
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]

    def test_solar_walks_back_and_stops_at_first_empty_day(self):
        published = {"20261101", "20261102"}

        def get(url, params):
            get.calls.append(params["tradeYmd"])
            n = 432 if params["tradeYmd"] in published else 0
            return fake_response([{"tradeYmd": params["tradeYmd"]}] if n else [], n)
        get.calls = []
        kpx_solar.LOOKBACK, old = 3, kpx_solar.LOOKBACK
        try:
            msg = kpx_solar.collect(self.root, "K", date(2026, 11, 4), get=get)
            self.assertEqual(get.calls, ["20261101", "20261102", "20261103"])  # 11-03이 0건이라 11-04는 묻지 않음
            self.assertIn("2026-11-01~2026-11-02 2일 저장", msg)
            self.assertFalse((Path(self.root) / "raw" / "kpx_solar" / "2026-11-03.jsonl").exists())
            get.calls.clear()
            kpx_solar.collect(self.root, "K", date(2026, 11, 4), get=get)
            self.assertEqual(get.calls, ["20261103"])  # 받은 날은 다시 묻지 않음
        finally:
            kpx_solar.LOOKBACK = old

    def test_smp_asks_yesterday_and_today(self):
        get = FakeGet(total=1)
        kpx_smp.collect(self.root, "K", date(2026, 12, 15), get=get)
        self.assertEqual([c[1]["date"] for c in get.calls], ["20261215", "20261216"])
        self.assertTrue(get.calls[0][0].endswith("/getSmpWithForecastDemand"))
        self.assertEqual(self.read_lines("kpx_smp", "2026-12-16")[0]["date"], "20261216")

    def test_asos_asks_every_station_for_24_hours(self):
        get = FakeGet(total=24)
        kma_asos.collect(self.root, "K", date(2026, 12, 15), get=get)
        self.assertEqual(len(get.calls), 97)
        p = get.calls[0][1]
        self.assertEqual((p["startDt"], p["startHh"], p["endDt"], p["endHh"]),
                         ("20261215", "00", "20261215", "23"))
        rec = self.read_lines("kma_asos", "2026-12-15")[0]
        self.assertEqual(len(rec["stations"]), 97)

    def test_asos_keeps_only_listed_fields(self):
        page = {"response": {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": {"item": [
            {"tm": "2026-12-15 00:00", "ta": "1.0", "ss": "", "stnNm": "서울", "pa": "1020"}]}}}}
        rows = kma_asos.slim([page])
        self.assertEqual(rows, [{k: ({"tm": "2026-12-15 00:00", "ta": "1.0", "ss": ""}).get(k)
                                 for k in kma_asos.KEEP}])

    def test_asos_keeps_going_when_some_stations_fail(self):
        good = FakeGet(total=24)

        def get(url, params):
            if params["stnIds"] in ("90", "93"):
                raise RuntimeError("timed out")
            return good(url, params)
        msg = kma_asos.collect(self.root, "K", date(2026, 12, 15), get=get)
        self.assertIn("실패 2개: 90 93", msg)
        rec = self.read_lines("kma_asos", "2026-12-15")[0]
        self.assertEqual(len(rec["stations"]), 95)

    def test_asos_stops_after_five_failures_in_a_row(self):
        calls = []

        def get(url, params):
            calls.append(1)
            raise RuntimeError("timed out")
        with self.assertRaises(RuntimeError):
            kma_asos.collect(self.root, "K", date(2026, 12, 15), get=get)
        self.assertEqual(len(calls), 5)

    def test_now_uses_default_url(self):
        get = FakeGet(total=1)
        kpx_now.collect(self.root, "K", get=get)
        self.assertEqual(get.calls[0][0], kpx_now.URL)

    def test_today_overwrites_the_day_file(self):
        for n in (1, 2):
            kpx_today.collect(self.root, "K", get=FakeGet(total=n))
        files = list((Path(self.root) / "raw" / "kpx_today").glob("*.json"))
        self.assertEqual(len(files), 1)
        rec = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertEqual(base.find_key(rec, "totalCount"), 2)

    def test_now_appends_one_line_per_run(self):
        os.environ[kpx_now.URL_ENV] = "https://example.invalid/now"
        for _ in range(2):
            kpx_now.collect(self.root, "K", get=FakeGet(total=1))
        files = list((Path(self.root) / "raw" / "kpx_now").glob("*.jsonl"))
        self.assertEqual(len(files), 1)
        self.assertEqual(len(files[0].read_text(encoding="utf-8").splitlines()), 2)


class TestCli(unittest.TestCase):
    def test_no_key_exits_ok(self):
        os.environ.pop(base.KEY_ENV, None)
        self.assertEqual(collect.main(["daily", "--out", tempfile.gettempdir()]), 0)

    def test_daily_skips_sources_already_saved(self):
        root = tempfile.mkdtemp()
        full = json.dumps({"pages": [{"response": {"body": {"totalCount": "3"}}}]})
        for name, day in (("kma_asos", "2026-12-15"), ("kpx_smp", "2026-12-15"),
                          ("kpx_smp", "2026-12-16"), ("kpx_gen", "2026-12-15"), ("kpx_solar", "2026-12-15")):
            p = Path(root) / "raw" / name
            p.mkdir(parents=True, exist_ok=True)
            (p / f"{day}.jsonl").write_text(full + "\n", encoding="utf-8")
        os.environ[base.KEY_ENV] = "K"
        try:
            self.assertEqual(collect.main(["daily", "--out", root, "--date", "2026-12-15"]), 0)
        finally:
            os.environ.pop(base.KEY_ENV, None)

    def test_half_received_weather_is_received_again(self):
        """새벽 회차가 09시까지만 받은 날은 그날 뒤 회차와 다음 날 회차가 다시 받는다."""
        root = tempfile.mkdtemp()
        p = Path(root) / "raw" / "kma_asos"
        p.mkdir(parents=True)
        for day, hours in ((15, 24), (16, 10), (17, 10)):
            items = [{"tm": f"2026-12-{day} {h:02d}:00", "ta": "1.0"} for h in range(hours)]
            (p / f"2026-12-{day}.jsonl").write_text(json.dumps({"stations": [{"stnId": "90", "items": items}]}) + "\n", encoding="utf-8")
        self.assertTrue(kma_asos.done(root, date(2026, 12, 15)))
        self.assertFalse(kma_asos.done(root, date(2026, 12, 17)))
        self.assertFalse(kma_asos.done(root, date(2026, 12, 18)))
        self.assertEqual(kma_asos.unfinished(root, date(2026, 12, 17)), [date(2026, 12, 16)])

    def test_empty_answer_is_not_done(self):
        # 아침 회차가 0건을 받아 저장했어도 그날 뒤 회차가 다시 받게 한다
        from analyst.sources import kpx_gen, kpx_smp, kpx_solar
        root = tempfile.mkdtemp()
        empty = json.dumps({"pages": [{"response": {"body": {"totalCount": "0"}}}]})
        full = json.dumps({"pages": [{"response": {"body": {"totalCount": "288"}}}]})
        day = date(2026, 12, 15)
        for name in ("kpx_gen", "kpx_solar", "kpx_smp"):
            p = Path(root) / "raw" / name
            p.mkdir(parents=True)
            (p / "2026-12-15.jsonl").write_text(empty + "\n", encoding="utf-8")
        self.assertFalse(kpx_gen.done(root, day))
        self.assertFalse(kpx_solar.done(root, day))
        self.assertFalse(kpx_smp.done(root, day))
        with (Path(root) / "raw" / "kpx_gen" / "2026-12-15.jsonl").open("a", encoding="utf-8") as f:
            f.write(full + "\n")  # 뒤 회차가 행이 든 응답을 덧붙임
        self.assertTrue(kpx_gen.done(root, day))

    def test_plugins_are_found_by_schedule(self):
        self.assertEqual([m.NAME for m in collect.plugins("hourly")], ["kpx_now", "kpx_today"])
        self.assertEqual([m.NAME for m in collect.plugins("daily")], ["kma_asos", "kpx_gen", "kpx_smp", "kpx_solar"])



if __name__ == "__main__":
    unittest.main()
