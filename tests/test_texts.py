"""본문까지 읽어도 되는 글을 모으는 코드(part6_ahead/texts.py)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from part6_ahead import texts

ONE = """<li><a href="/briefing/pressReleaseView.do?newsId={}&amp;pageIndex=1"><span class="text"><strong>{}</strong>
<span class="lead"> 문성혁 장관은 &ldquo;점검&rdquo;한다. </span> <span class="source"> <span>2020.02.03</span> <span>해양수산부</span> </span></span></a></li>"""


class Texts(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def swap(self, where, name, new):
        p = mock.patch.object(where, name, new)
        p.start()
        self.addCleanup(p.stop)

    def test_items(self):
        got = texts.items(ONE.format(1, "가") + ONE.format(2, "나 &amp; 다"))
        assert got == [("1", "2020-02-03", "해양수산부", "가", "문성혁 장관은 “점검”한다."), ("2", "2020-02-03", "해양수산부", "나 & 다", "문성혁 장관은 “점검”한다.")]

    def test_day_stops(self):
        """마지막 쪽에서 멈추고, 같은 쪽이 되풀이돼도 끝난다."""
        asked = []

        def get(url):
            asked.append(url)
            page = int(url.split("pageIndex=")[1].split("&")[0])
            return "".join(ONE.format(min(page, 2) * 100 + n, "가") for n in range(20))
        self.swap(texts, "get", get)
        self.swap(texts.time, "sleep", lambda s: None)
        assert len(texts.day("2020-02-03")) == 40 and len(asked) == 3

    def test_press_skips_one_bad_day_but_stops_when_all_is_down(self):
        """하루만 답이 없으면 그날만 빼고 받고, 이틀을 이어 못 받으면 아무것도 바꾸지 않고 멈춘다."""
        import pandas as pd

        def run(bad):
            def day(t):
                if t in bad:
                    raise TimeoutError
                return [(f"{t}-{n}", t, "부", "가", "나") for n in range(12)]
            self.swap(texts, "day", day)
            texts.press("2025-01-01", "2025-01-31", self.tmp)
        run({"2025-01-09", "2025-01-10"})
        assert not (self.tmp / "press_2025.parquet").exists()
        run({"2025-01-09", "2025-01-20"})
        assert pd.read_parquet(self.tmp / "press_2025.parquet")["날"].nunique() == 29

    def test_lines(self):
        """본문은 문장으로 갈라 제목과 나란히 두고, 날만 있는 글은 그날 밤의 것으로 둔다."""
        tmp_path = self.tmp
        import pandas as pd
        pd.DataFrame([["1", "2024-03-05", "기획재정부", "물가 대책 발표", "정부는 배추 값이 크게 올랐다고 밝혔다. 짧다. 비축한 배추를 이달 안에 시장에 더 풀기로 했다."]], columns=["번호", "날", "부처", "제목", "글"]).to_parquet(tmp_path / "press_2024.parquet")
        texts.lines(tmp_path, tmp_path / "o")
        d = pd.read_parquet(tmp_path / "o/pr_202403.parquet")
        assert d["때"].unique().tolist() == ["2024-03-05 23:00"] and len(d) == 3 and d["글"].nunique() == 1 and d["제목"][0] == "물가 대책 발표"


if __name__ == "__main__":
    unittest.main()
