"""places/ — 작은 가짜 파일로 시험."""
import http.client
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from places import portal, run, tables


def shops(rows):
    return pd.DataFrame(rows, columns=["id", "store", "dong", "addr"]).assign(big="음식", mid_code="I2", mid="한식")


class Tables(unittest.TestCase):
    def test_same_shop_with_new_id_is_not_open_or_closed(self):
        before = shops([("1", "가", "11110515", "길1"), ("2", "나", "11110515", "길2"), ("3", "다", "11110515", "길3")])
        now = shops([("1", "가", "11110515", "길1"), ("9", "나", "11110515", "길2"), ("4", "라", "11110515", "길3")])
        t = tables.store_table(now, before).iloc[0]
        self.assertEqual((t.stores, t.listed_new, t.listed_gone), (3, 1, 1))

    def test_gone_shop_follows_new_dong_code(self):
        before = shops([("1", "가", "28140510", "길1"), ("2", "나", "28140510", "길2")])
        now = shops([("1", "가", "28125510", "길1")])
        t = tables.store_table(now, before)
        self.assertEqual(t[["dong", "stores", "listed_gone"]].values.tolist(), [["28125510", 1, 1]])

    def test_no_previous_quarter_has_no_change_columns(self):
        self.assertNotIn("listed_gone", tables.store_table(shops([("1", "가", "11110515", "길")])))

    def test_population_checks_ages(self):
        row = {"행정기관코드": "1111051500", "기준연월": "2026-11-30", "시도명": "서울", "시군구명": "종로구", "읍면동명": "청운",
               "계": "1,003", "남자": "1,001", "여자": "2", "0세남자": "1,000", "110세이상 남자": "1", "35세여자": "2"}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.csv"
            pd.DataFrame([row]).to_csv(f, index=False, encoding="cp949")
            ym, t = tables.population(f)
            self.assertEqual((ym, t.dong[0], t["m_10세미만"][0], t["m_100세이상"][0], t["f_30대"][0]), ("2026-11", "11110515", 1000, 1, 2))
            pd.DataFrame([{**row, "계": "9"}]).to_csv(f, index=False, encoding="cp949")
            with self.assertRaises(ValueError):
                tables.population(f)

    def test_month(self):
        self.assertEqual([tables.month(s) for s in ("202609", "2026-11-30", "2026-11")], ["2026-09", "2026-11", "2026-11"])
        self.assertEqual(run.months_between("2025-12", "2026-03"), 3)


class Portal(unittest.TestCase):
    def test_stops_at_captcha(self):
        answers = iter(['{"status": true, "atchFileId": "F", "fileDetailSn": 1}', '{"needCaptcha": true}'])
        with mock.patch.object(portal, "_text", lambda *a: next(answers)), self.assertRaises(portal.Limited):
            portal.download("1", "uddi:x", "/nonexistent")

    def test_asks_again_when_cut_off(self):
        good = mock.MagicMock()
        good.read.return_value = "답".encode()
        cut = mock.MagicMock()
        cut.read.side_effect = http.client.IncompleteRead(b"")
        with mock.patch.object(portal.time, "sleep"), \
                mock.patch.object(portal.urllib.request, "urlopen", side_effect=[ConnectionResetError(), cut, good]):
            self.assertEqual(portal._text("https://x"), "답")

    def test_unreachable_machine_rests_then_fails(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(portal, "reachable", lambda: False):
            f = Path(d) / "done.json"
            for day, code in ((run.dt.datetime.now(run.dt.timezone.utc).date().isoformat(), 0), ("2020-01-01", 1)):
                f.write_text(f'{{"_reached": "{day}"}}')
                self.assertEqual(run.main(["--root", d]), code)

    def test_late_run_starts_no_new_file(self):
        with mock.patch.object(run, "late", lambda: True), \
                mock.patch.object(portal, "versions", lambda pk: [("인구_20261130", "u")]), \
                mock.patch.object(portal, "download", side_effect=AssertionError):
            run.simple("x", {}, run.POP, None, "x")

    def test_stores_downloads_each_file_once(self):
        vs = [(f"소상공인시장진흥공단_상가(상권)정보_{d}", d) for d in ("20260930", "20260630", "20260331", "20251231")]
        got = []

        def download(pk, uddi, path):
            got.append(uddi)
            Path(path).write_text(uddi)
            return Path(path)
        ym = {"20260930": "2026-09", "20260630": "2026-06", "20260331": "2026-03"}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(portal, "versions", lambda pk: vs), \
                mock.patch.object(portal, "download", download), \
                mock.patch.object(tables, "stores", lambda f: (ym[f.read_text()], shops([("1", "가", "11110515", "길")]))):
            done = {}
            run.stores(d, done, d)
            self.assertEqual(got, ["20260930", "20260630", "20260331"])
            self.assertEqual(list(done.values()), ["2026-09", "2026-06"])


if __name__ == "__main__":
    unittest.main()
