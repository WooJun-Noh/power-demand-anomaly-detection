"""금리와 품목 물가 받기(facts/stats.py): 열쇠를 찍지 않고, 하나가 실패해도 나머지와 지난번 것을 지키는지 본다."""

import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from facts import stats


class StatsTest(unittest.TestCase):
    def test_pages_until_the_end(self):
        def get(url):
            start = int(url.split("/kr/")[1].split("/")[0])
            return {"StatisticSearch": {"list_total_count": 3, "row": [{"TIME": f"20260{start + n}", "DATA_VALUE": "4.5" if n else ""} for n in range(2 if start == 1 else 1)]}}
        self.assertEqual(stats.ecos("열쇠", "표", "M", "202601", "202603", "항목", get), {"202602": 4.5})
        self.assertEqual(stats.ecos("열쇠", "표", "M", "a", "b", "c", lambda u: {"RESULT": {"CODE": "INFO-200"}}), {})
        with self.assertRaises(ValueError):
            stats.ecos("열쇠", "표", "M", "a", "b", "c", lambda u: {"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다"}})

    def test_prices_are_kept_when_nothing_is_new(self):
        old = {"판": ["202611", "2026-12-18"], "값": {"라면": []}}
        self.assertIs(stats.prices("열쇠", old, lambda u: [{"PRD_DE": "202611", "LST_CHN_DE": "2026-12-18"}]), old)

    def test_prices_of_a_new_item_have_gaps(self):
        names = {"0": "총지수", "B01A01109": "라면", "A01A01101": "쌀", "C01D05101": "전기료", "F01K01122": "마라탕", **{f"Z{n:03d}": f"품목{n}" for n in range(400)}}

        def get(url):
            if "newEstPrdCnt" in url:
                return [{"PRD_DE": "202611", "LST_CHN_DE": "x"}]
            q = dict(x.split("=") for x in url.split("?")[1].split("&"))
            if q["prdSe"] == "Y":
                times = ["2024", "2025"]
            else:
                times, t = [], q["startPrdDe"]
                while t <= q["endPrdDe"]:
                    times.append(t)
                    t = stats.shift(t, 1)
            return [{"C2": c, "C2_NM": n, "PRD_DE": t, "DT": "100.5"} for t in times for c, n in names.items() if n != "마라탕" or t >= "2025"]
        got = stats.prices("열쇠", {}, get)
        self.assertEqual([len(got["달"]), got["달"][0], got["달"][-1], got["해"]], [121, "201611", "202611", ["2024", "2025"]])
        self.assertEqual([got["값"]["마라탕"][1][0], got["값"]["마라탕"][1][-1], got["값"]["마라탕"][2]], [None, 100.5, [None, 100.5]])

    def test_a_failure_keeps_the_rest_and_hides_the_key(self):
        key = "ABCDEF1234567890"
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"ECOS_KEY": key, "KOSIS_KEY": key}), mock.patch.object(stats, "rates", side_effect=OSError(f"https://ecos/{key}/json")), \
                mock.patch.object(stats, "prices", return_value={"값": {"라면": 1}}), mock.patch.object(stats, "births", return_value={"값": {}}), mock.patch.object(stats, "price_towns", return_value={"값": {}}), mock.patch.object(stats, "towns", return_value={"값": {}}), contextlib.redirect_stdout(io.StringIO()) as said:
            old, new = Path(tmp) / "old", Path(tmp) / "new"
            old.mkdir()
            self.assertEqual(stats.main(["--old", str(old), "--out", str(new)]), 1)
            self.assertEqual(sorted(p.name for p in new.iterdir()), ["births_town.json", "prices.json", "prices_towns.json", "town_stats.json"])
            today = json.loads((new / "prices.json").read_text(encoding="utf-8"))["본 날"]
            self.assertEqual(date.fromisoformat(today).isoformat(), today)
        self.assertIn("::warning::rates", said.getvalue())
        self.assertNotIn(key, said.getvalue())


if __name__ == "__main__":
    unittest.main()
