"""places/ — 작은 가짜 파일로 시험."""
import http.client
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import pandas as pd

from places import link, portal, run, tables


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


def shop(lot, dong, addr="인천광역시 남동구 구월동 1-2", lon="126.70", lat="37.45", sigungu="남동구"):
    return {"sido": "28", "sigungu": sigungu, "bjd": lot[:10], "dong": dong, "dong_name": "동" + dong[-1], "lot": lot, "addr": addr, "lon": lon, "lat": lat}


class Link(unittest.TestCase):
    A, B = "2820010100", "2820010200"
    SHOPS = pd.DataFrame([shop(A + "100010001", "2820052100"), shop(A + "100010001", "2820052100"), shop(A + "100010001", "2820052200"),
                          shop(A + "100020001", "2820052200", lon="126.71"), shop(A + "100020005", "2820052200", lon="126.71"),
                          shop(B + "100070000", "2820055000", "인천광역시 남동구 간석동 7"), shop("282001010010001", "2820052100")])

    def test_ways_to_join(self):
        known = link.lots(self.SHOPS)
        self.assertEqual(len(known), 4)
        d = pd.DataFrame([(self.A, "1-1", None, None), (self.A, "2-9", None, None), (self.B, "산 99", None, None),
                          (self.A, "55", 126.7101, 37.45), (self.A, "55", 127.5, 37.45), (self.A, "", None, None)],
                         columns=["bjd", "jibun", "lon", "lat"])
        t = link.attach(d, known)
        self.assertEqual(t["how"].tolist(), ["번지", "본번", "한 동", "가까움", "모름", "모름"])
        self.assertEqual(t["dong"].tolist(), ["28200521", "28200522", "28200550", "28200522", "", ""])

    def test_lot_code(self):
        j = pd.Series(["12-3", "산 12", "1234", "", "12345", "가-1"])
        self.assertEqual(link.lot_code(pd.Series([self.A] * 6), j).tolist(),
                         [self.A + "100120003", self.A + "200120000", self.A + "112340000", "", "", ""])

    def test_names_and_shares(self):
        t = link.shares(self.SHOPS)
        self.assertEqual(t.loc[t.bjd == self.B, ["bjd_name", "share"]].values.tolist(), [["간석동", 1.0]])
        self.assertAlmostEqual(t[t.bjd == self.A].share.sum(), 1, places=3)
        d = pd.DataFrame({"addr": ["인천광역시 강화군 삼산면 매음리 647-5", "경기도 수원시 장안구 파장동 산 3"], "sigungu": ["강화군", "수원시 장안구"]})
        self.assertEqual(link.bjd_name(d).tolist(), ["삼산면 매음리", "파장동"])

    def test_help_file_is_not_a_store_list(self):
        """2023년 파일에는 가게 목록 사이에 달이 안 적힌 안내문이 들어 있다."""
        row = {"상가업소번호": "1", "상호명": "가", "상권업종대분류명": "음식", "상권업종중분류코드": "I2", "상권업종중분류명": "한식", "행정동코드": "1111051500", "도로명주소": "길"}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "store.zip"
            with zipfile.ZipFile(f, "w") as z:
                z.writestr("[필독]파일열람방법.csv", "메모장으로 여세요")
                z.writestr("상가_인천_202306.csv", pd.DataFrame([row]).to_csv(index=False))
            with self.assertRaisesRegex(ValueError, r"1줄"):  # 안내문에서 멈추지 않고 줄 수를 세는 데까지 간다
                tables.stores(f)

    def test_run_makes_link_once_per_file(self):
        back = {v: k for k, v in link.COLS.items()}

        def download(pk, uddi, path):
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("상가_인천_202609.csv", self.SHOPS.rename(columns=back).to_csv(index=False))
            return Path(path)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(portal, "download", side_effect=download) as got, \
                mock.patch.object(portal, "versions", lambda pk: [("상가(상권)정보_20260630", "b"), ("상가(상권)정보_20260930", "a")]):
            done = {}
            run.links(d, done, d)
            run.links(d, done, d)
            self.assertEqual((got.call_count, got.call_args[0][1]), (1, "a"))
            t = pd.read_csv(Path(d) / "link/lots/28.csv.gz", dtype=str)
            self.assertEqual(t["dong"].tolist(), ["28200521", "28200522", "28200522", "28200550"])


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
