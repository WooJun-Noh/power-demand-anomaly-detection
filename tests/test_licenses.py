"""licenses/ — 가짜 응답으로 시험."""
import datetime as dt
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from licenses import api, run, tables


def shop(no, opened="2020-01-10", closed="", code="01", detail="영업", addr="서울특별시 종로구 청운동 1-2", **more):
    return {"OPN_ATMY_GRP_CD": "3000000", "MNG_NO": no, "BPLC_NM": "가게", "LCPMT_YMD": opened, "CLSBIZ_YMD": closed,
            "SALS_STTS_CD": code, "DTL_SALS_STTS_NM": detail, "LOTNO_ADDR": addr, "ROAD_NM_ADDR": "길 1", "TELNO": "02", **more}


def answer(rows, total=None):
    return json.dumps({"response": {"header": {"resultCode": "0"}, "body": {"totalCount": total or len(rows), "items": {"item": rows}}}})


class Api(unittest.TestCase):
    def test_reads_every_page_and_counts_calls(self):
        def get(url, timeout, retries):
            n = int(url.split("pageNo=")[1].split("&")[0])
            return answer([shop(str(i)) for i in range((n - 1) * 100, min(n * 100, 250))], 250)
        b = api.Budget(0, 500)
        with mock.patch.object(api, "get", get):
            self.assertEqual(len(api.fetch_all("vet", "k", b, {})), 250)
        self.assertEqual(b.used, 3)

    def test_half_table_is_thrown_away(self):
        with mock.patch.object(api, "get", lambda *a, **k: answer([shop("1")], 90)), self.assertRaises(RuntimeError):
            api.fetch_all("vet", "k", api.Budget(0, 500), {})

    def test_waits_and_asks_again_when_cut_off(self):
        got = iter([RuntimeError("끊김"), RuntimeError("끊김"), answer([shop("1")])])

        def get(*a, **k):
            x = next(got)
            if isinstance(x, Exception):
                raise x
            return x
        b = api.Budget(0, 500)
        with mock.patch.object(api, "get", get), mock.patch.object(api.time, "sleep") as nap:
            self.assertEqual(len(api.fetch_all("vet", "k", b, {})), 1)
        self.assertEqual((b.used, nap.call_count), (3, 2))

    def test_stops_at_limit(self):
        with mock.patch.object(api, "get", lambda *a, **k: answer([shop("1")], 9000)), self.assertRaises(api.Spent):
            api.fetch_all("vet", "k", api.Budget(440, 500), {})


class Tables(unittest.TestCase):
    def test_dong(self):
        for a, want in (("서울특별시 종로구 종로1가 1", "서울특별시 종로구 종로1가"), ("경기도 화성시 봉담읍 상리 3", "경기도 화성시 봉담읍"),
                        ("서울특별시 강남구 역삼동 1 101동", "서울특별시 강남구 역삼동"), ("", "")):
            self.assertEqual(tables.dong(a), want)

    def test_home_addresses_and_phones_are_not_kept(self):
        t = tables.table("online", [shop("1")])
        self.assertFalse({"TELNO", "BPLC_NM", "LOTNO_ADDR", "ROAD_NM_ADDR"} & set(t))
        self.assertEqual(t.DONG[0], "서울특별시 종로구 청운동")

    def test_survival(self):
        rows = [shop("1"), shop("2", closed="2020-06-01", code="03", detail="폐업"), shop("3", closed="2022-06-01", code="03", detail="폐업"),
                shop("4", code="03", detail="폐업"), shop("5", code="05", detail="전출"), shop("6", code="04", detail="영업정지")]
        d = tables.dates(tables.table("cafe", rows))
        s = tables.survival(d, "2023-12-31").iloc[0]
        self.assertEqual((s.opened, s.no_close_date, s.alive_1y, s.alive_3y), (5, 1, .75, .5))
        self.assertNotIn("alive_5y", s)
        f = tables.flow(d).set_index("year")
        self.assertEqual((f.opened[2020], f.closed[2020], f.closed[2022]), (5, 1, 1))


class Run(unittest.TestCase):
    def test_fills_then_replaces_changed_shops(self):
        asked = []

        def fetch(kind, key, budget, q):
            asked.append(q)
            return [shop("1", closed="2026-01-01", code="03")] if api.UPDATED in q else [shop("1"), shop("2")]
        with tempfile.TemporaryDirectory() as d, mock.patch.object(run, "REGIONS", {"3000000": "종로구"}), \
                mock.patch.object(api, "fetch_all", fetch):
            st, later = {}, time.monotonic() + 60
            run.work(Path(d), "vet", st, "k", later)
            run.work(Path(d), "vet", st, "k", later)  # 같은 날에는 다시 묻지 않는다
            self.assertEqual(len(asked), 1)
            st["regions"]["3000000"] = (api.today() - dt.timedelta(days=1)).isoformat()
            run.work(Path(d), "vet", st, "k", later)
            t = run.load(Path(d) / "vet/3000000.csv.gz")
            self.assertEqual(t[["MNG_NO", "SALS_STTS_CD"]].values.tolist(), [["1", "03"], ["2", "01"]])

    def test_fills_incheon_first(self):
        asked = []
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(run, "REGIONS", {"1": "서울특별시 종로구", "2": "인천광역시 연수구", "3": "경기도 수원시"}), \
                mock.patch.object(api, "fetch_all", lambda kind, key, budget, q: asked.append(q[api.REGION]) or []):
            run.work(Path(d), "cafe", {}, "k", time.monotonic() + 60)
        self.assertEqual(asked, ["2", "1", "3"])


if __name__ == "__main__":
    unittest.main()
