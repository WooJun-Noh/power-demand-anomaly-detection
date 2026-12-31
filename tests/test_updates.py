"""업데이트 기록(site/updates.py): PR 제목에서 날마다의 기록을 만드는 것."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "site"))
import updates  # noqa: E402


def pull(n, title, at, sha=None):
    return {"number": n, "title": title, "merged_at": at, "merge_commit_sha": sha or f"s{n}"}


PULLS = [pull(1, "수집기 만들기", "2026-11-01T00:00:00Z"), pull(2, "환율 · 기름값에 답하기", "2026-12-30T14:59:00Z"), pull(3, "[1] *별* 고치기", "2026-12-30T15:00:00Z"), pull(4, "닫기만 한 것", None), pull(5, "섞어 본 결과 기록", "2026-12-31T03:00:00Z"), pull(6, "시험 차례 바꾸기", "2026-12-31T04:00:00Z")]
FILES = {"s6": ["tests/run_all.py", "site/updates.py", "analyst/README.md"], "s2": ["analyst/ask/oil.py"]}


class Updates(unittest.TestCase):
    def test_days_and_kinds(self):
        """합쳐진 것만, 한국 날짜로 나눠, 새것부터"""
        b = updates.build(PULLS, FILES)
        self.assertEqual((b["수"], b["마지막"], list(b["날"])), (5, "2026-12-31 13:00", ["2026-12-31", "2026-12-30", "2026-11-01"]))
        self.assertEqual([(i[0], i[2]) for i in b["날"]["2026-12-31"]], [(6, 2), (5, 2), (3, 1)])
        self.assertEqual(b["날"]["2026-12-30"], [[2, "환율, 기름값에 답하기", 0, "23:59"]])

    def test_files(self):
        """화면은 최근 30일만 받고, 깃허브에는 달마다 전부 남는다"""
        with tempfile.TemporaryDirectory() as d:
            updates.write(updates.build(PULLS, FILES), Path(d), date(2026, 12, 31))
            got = json.loads((Path(d) / "updates.json").read_text(encoding="utf-8"))
            self.assertEqual((got["수"], got["처음"], list(got["날"])), (5, "2026-11-01", ["2026-12-31", "2026-12-30"]))
            self.assertIn("수집기 만들기", (Path(d) / "2026-11.md").read_text(encoding="utf-8"))
            page = (Path(d) / "README.md").read_text(encoding="utf-8")
            self.assertIn(r"- \[1\] \*별\* 고치기 ([#3](https://github.com/", page)
            self.assertNotIn("수집기 만들기", page)

    def test_every_page_leads_here(self):
        self.assertIn('href="updates.html"', (ROOT / "site/settings.html").read_text(encoding="utf-8"))
        self.assertIn('"updates/updates.json"', (ROOT / "sw.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
