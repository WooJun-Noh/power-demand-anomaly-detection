"""세상의 흐름을 기사로 재는 코드(part6_ahead/flows*.py)."""

import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from part6_ahead import flows, flows_nums, flows_raw, flows_read, words
from part6_ahead.flows_place import where


class Flows(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name)

    def swap(self, where, name, new):
        p = mock.patch.object(where, name, new)
        p.start()
        self.addCleanup(p.stop)

    def test_list(self):
        assert len(flows.NAMES) == len(set(flows.NAMES)) >= 133
        assert set(flows.HOME) <= set(flows.NAMES)
        assert all(len(v) == 6 and all(v[:4]) for v in flows.F.values())
        # 이미 나눈 기사의 번호가 어긋나지 않게 차례는 바꾸지 않고 끝에만 더한다
        assert flows.NAMES[0] == "메모리 값"
        assert flows.NAMES[99] == "보험 업황"

    def test_near(self):
        for title, flow, lang in [("D램 고정가 석 달째 상승", "메모리 값", "ko"), ("스트레스 DSR 3단계 시행…대출 한도 줄어", "대출 규제", "ko"), ("Fed holds interest rates steady", "미국 금리", "en")]:
            assert flow in flows.near(title, lang), title

    def test_parse(self):
        assert flows_read.parse(["1+", "2-", "3x", "4=", "5 : +"], 5) == [1, -1, 9, 0, 1]
        assert flows_read.parse(["1+"], 5) == [None] * 5  # 많이 빠뜨린 답은 번호가 밀렸을 수 있어 모두 버린다
        assert flows_read.parse(["1+", "3-"], 2) == [None] * 2  # 없는 번호가 있어도

    def test_once(self):
        d = pd.DataFrame({"때": ["2026-01-02 09:00", "2026-01-02 08:00", "2026-01-03 08:00"], "언론사": ["나", "가", "다"], "제목": ["같은 제목"] * 3, "번": 1, "말투": 0., "낱말": 1, "나쁨": 0., "좋음": 0.})
        got = flows_raw.once(d)
        assert got["번"].tolist() == [2, 1]
        assert got["언론사"].tolist() == ["가", "다"]

    def test_where(self):
        for title, codes in [("인천 검단신도시 분양", ("28290",)), ("구리 가격 사상 최고", ()), ("화성 탐사선 착륙", ()), ("경기 광주시 역세권 분양", ("41610",)), ("광주 아파트 미분양", ()), ("수원 영통 재건축", ("41111", "41113", "41115", "41117"))]:
            assert where(title) == codes, title

    def test_daily_cut(self):
        """장이 끝난 뒤의 기사는 다음 날 것으로 센다."""
        d = pd.DataFrame({"때": ["2026-01-02 15:29", "2026-01-02 15:31"], "제목": ["가", "나"], "번": [1, 2], "말투": [1., -1.]})
        x = pd.DataFrame({"줄": [0, 1], "흐름": [0, 0], "확률": [.9, .9], "부호": [.5, -.5], "겹침": [0, 3], "바로": [0, 2], "사실": [False, True]})
        got = flows_read.daily(d, x)
        one = got[got["흐름"] == flows.NAMES[0]].set_index("날")
        assert one.loc["2026-01-02", ["수", "강", "약"]].tolist() == [1, .5, 0]
        assert one.loc["2026-01-03", ["수", "강", "약"]].tolist() == [1, 0, .5]
        assert one["사실수"].tolist() == [0, .25] and one["사실약"].tolist() == [0, .125]  # 넷이 함께 다룬 일은 저마다 넷에 하나
        assert one["일수"].tolist() == [1, .25] and one["빨리"].tolist() == [0, .5]
        assert one["드문수"].tolist() == [1, 0] and one["드문약"].tolist() == [0, 0]  # 널리 다뤄진 것은 드문 것에 안 센다
        assert got[got["흐름"] == "전체"]["수"].sum() == 2

    def test_learn_and_sort(self):
        tmp_path = self.tmp
        r, rows = np.random.default_rng(0), []
        for n in range(600):
            k, up, real = ["AI · 데이터센터 투자", "메모리 값"][n % 2], n // 2 % 2, n % 3 > 0
            word = {"AI · 데이터센터 투자": "데이터센터 투자", "메모리 값": "D램 가격"}[k]
            rows.append((f"2026-01-{n % 28 + 1:02d} 09:00", f"{word} {'급증' if up else '급감'} {r.integers(1000)}호 {n}" if real else f"{word} 연예인 결혼 소식 {n}", "ko", k, (1 if up else -1) if real else 9))
        pd.DataFrame(rows, columns=["때", "제목", "말", "흐름", "부호"]).to_parquet(tmp_path / "lessons.parquet")
        flows_read.learn(tmp_path)
        t = tmp_path / "titles"
        t.mkdir()
        pd.DataFrame({"때": ["2026-02-02 09:00"] * 3, "제목": ["데이터센터 투자 급증", "D램 가격 급감", "데이터센터 투자 연예인 결혼 소식"], "번": 1, "말투": 0.}).to_parquet(t / "ko_202602.parquet")
        pd.DataFrame([(f"2026-01-01 {n}", f"당국, 지난달 {n}호 발표" if n % 2 else f"지금 안 사면 늦는다 충격 {n}", "ko", 0 if n % 2 else 3) for n in range(200)], columns=["때", "제목", "말", "종류"]).to_parquet(tmp_path / "kinds.parquet")
        flows_read.learn_kinds(tmp_path)
        flows_read.sort(t, tmp_path)
        assert len(pd.read_parquet(tmp_path / "kind_ko_202602.parquet")) == 3  # 흐름에 안 걸린 제목에도 종류를 단다
        got = pd.read_parquet(tmp_path / "flow_ko_202602.parquet").set_index("제목")
        assert set(got.index) == {"데이터센터 투자 급증", "D램 가격 급감"}
        assert got.loc["데이터센터 투자 급증", "부호"] > 0 > got.loc["D램 가격 급감", "부호"]
        pd.DataFrame({"코드": ["000001"], "이름": ["가나전자"]}).to_parquet(t / "price_2026.parquet")
        pd.DataFrame({"때": ["2026-02-02 16:00"] * 2, "제목": ["가나전자, D램 가격 급감", "없는회사 D램 가격 급감"], "회사": ["가나전자", "없는회사"]}).to_parquet(t / "news_202602.parquet")
        flows_read.firms(t, tmp_path)
        got = pd.read_parquet(tmp_path / "firm_202602.parquet")
        assert got["코드"].tolist() == ["000001"] and f"{got['날'][0]:%Y-%m-%d}" == "2026-02-03" and flows.NAMES[got["흐름"][0]] == "메모리 값"

    def test_fits(self):
        """새로 찾은 흐름은 낱말이 너무 넓거나, 있는 흐름과 겹치면 버린다."""
        x = {"갈래": "소비 · 문화", "뜻": "가", "누가": "나", "영어": "wedding", "집값": False}
        titles = ["예식장 부족에 예식 비용 급등"] * 5 + ["D램 가격 상승"] * 5 + ["동네 소식"] * 990
        found = [x | {"이름": "결혼과 예식 비용", "우리말": "예식"}, x | {"이름": "겹침", "우리말": "D램"}, x | {"이름": "넓음", "우리말": "소식"}, x | {"이름": "안 됨", "우리말": "("}]
        assert [k["이름"] for k in flows_read.fits(found, titles)] == ["결혼과 예식 비용"]

    def test_more(self):
        """스스로 찾아 더한 흐름은 목록 끝에 붙는다."""
        tmp_path = self.tmp
        import json
        import os
        import subprocess
        import sys
        f = tmp_path / "more.json"
        f.write_text(json.dumps([{"이름": "결혼과 예식 비용", "갈래": "소비 · 문화", "뜻": "가", "누가": "나", "수치": "기사", "우리말": "예식", "영어": "wedding", "집값": True}], ensure_ascii=False), encoding="utf-8")
        code = "from part6_ahead.flows import *; print(NAMES[-1] == '결혼과 예식 비용', HOME[-1] == NAMES[-1], near('예식 비용 급등') == NAMES[-1:])"
        got = subprocess.run([sys.executable, "-c", code], env=os.environ | {"FLOWS_MORE": str(f)}, capture_output=True, text=True, check=True)
        assert got.stdout.split() == ["True"] * 3

    def test_tied(self):
        """글에 없는 말을 근거로 댄 것은 버린다."""
        a = [{"근거": "메모리 검사장비", "흐름": "메모리 값", "세기": 3}, {"근거": "온라인 게임", "흐름": "게임 규제와 새 게임", "세기": 3}]
        assert flows_read.tied(a, "당사는 메모리  검사장비를 만든다") == [("메모리 값", 3)]

    def test_words(self):
        """처음 나타나 늘어나는 말은 울리고, 늘 나오던 말은 울리지 않는다."""
        assert {"우한", "폐렴", "우한 폐렴"} <= words.split("우한에서 폐렴이 번져") | words.split("우한 폐렴")
        rows = []
        for n, day in enumerate(pd.date_range("2019-10-01", "2020-01-20").strftime("%Y-%m-%d")):
            rows += [(day, "", 3000), (day, "증시", 30)] + ([(day, "폐렴", n - 90)] if n > 92 else [])
        x = words.alarms(pd.DataFrame(rows, columns=["날", "말", "수"]))
        assert x["말"].tolist() == ["폐렴"] and x["날"][0] < pd.Timestamp("2020-01-20")

    def test_codes(self):
        from part6_ahead.flows_place import codes
        assert codes("경기도", "수원시 장안구") == ["41111"] and len(codes("경기", "수원시")) == 4 and codes("인천광역시", "(구)동구") == ["28125"]
        assert codes("서울특별시", "중  구") == ["11140"] and codes("부산", "중구") == ["26110"] and codes("전국", "") == []

    def test_grown_and_falls(self):
        """커졌다는 것은 그날까지의 제목만으로 정하고, 두 달이 다 지나지 않은 날은 재지 않는다."""
        days = pd.date_range("2024-01-01", periods=60)
        d = pd.DataFrame({"날": [f"{t:%Y-%m-%d}" for t in days] * 2, "말": ["커짐"] * 60 + ["그대로"] * 60, "수": [10 if t < pd.Timestamp("2024-01-20") else 50 for t in days] + [10] * 60})
        x = pd.DataFrame({"날": [pd.Timestamp("2024-01-07")] * 2, "말": ["커짐", "그대로"], "이번 주": [70, 70], "지난주": 0, "평소": 0.})
        g = words.grown(d, x)
        assert g["말"].tolist() == ["커짐"]
        assert g["커진 날"].iat[0] == pd.Timestamp("2024-02-04")  # 두 주 뒤(1/21)에는 아직 세 배가 아니다
        close = pd.Series([100.] * 30 + [85.] * 70, index=pd.date_range("2024-01-01", periods=100))
        drop, n = words.falls(close, pd.Timestamp("2024-01-10"))
        assert abs(drop + .15) < 1e-9 and n == 21
        assert words.falls(close, pd.Timestamp("2024-03-30")) == (None, None)

    def test_bank_keeps_what_came(self):
        """표 하나가 안 와도 이미 받은 표는 남고, 덜 받은 표는 쓰지 않는다."""
        from facts import stats
        row = {"ITEM_NAME1": "가", "TIME": "202401", "DATA_VALUE": "1"}

        def fetch(url, **k):
            if "/BAD/" in url and "/1/" not in url:
                raise TimeoutError
            return {"StatisticSearch": {"list_total_count": 2 if "/BAD/" in url else 1, "row": [row]}}
        self.swap(stats, "fetch", fetch)
        self.swap(flows_nums.time, "sleep", lambda s: None)
        assert flows_nums.bank("k", {"덜": ("BAD", "M"), "다": ("OK", "M")})["표"].tolist() == ["다"]

    def test_early_narrows_big_tables_and_skips_what_is_there(self):
        """줄이 많은 표는 업종마다의 것을 빼고 전체만 묻고, 이미 받은 표는 다시 묻지 않는다."""
        from facts import stats
        asked = []

        def fetch(url, **k):
            asked.append(url)
            if "StatisticItemList" in url:
                return {"StatisticItemList": {"row": [{"GRP_CODE": g, "ITEM_CODE": c, "ITEM_NAME": n} for g, c, n in (("Group1", "AA", "업황"), ("Group2", "C1", "식료품"), ("Group2", "99", "전산업"))]}}
            big = "/BIG/" in url and not url.endswith("/%3F/99")
            return {"StatisticSearch": {"list_total_count": 50000 if big else 1, "row": [{"ITEM_NAME1": "업황", "ITEM_NAME2": None, "TIME": "202401", "DATA_VALUE": "1"}]}}
        self.swap(stats, "fetch", fetch)
        self.swap(flows_nums.time, "sleep", lambda s: None)
        self.swap(flows_nums, "EARLY", {"큰": "BIG", "작은": "OK"})
        flows_nums.early("k", self.tmp)
        assert len(pd.read_parquet(self.tmp / "early_BIG.parquet")) == 1 and (self.tmp / "early_OK.parquet").exists()
        n = len(asked)
        flows_nums.early("k", self.tmp)
        assert len(asked) == n == 6

    def test_early_cuts_what_hangs(self):
        """답이 끝나지 않는 부름은 끊고 다음 표로 넘어간다. 세는 것부터 멈추는 표는 좁혀서 묻는다."""
        from facts import stats
        with self.assertRaises(TimeoutError), flows_nums.hold(1):
            time.sleep(5)

        def fetch(url, **k):
            if "StatisticItemList" in url:
                return {"StatisticItemList": {"row": [{"GRP_CODE": g, "ITEM_CODE": c, "ITEM_NAME": n} for g, c, n in (("Group1", "AA", "전국"), ("Group2", "99", "합계"))]}}
            if "/HANG/" in url or "/BIG/" in url and not url.endswith("/%3F/99"):
                raise TimeoutError
            if "/LESS/" in url and "/2/" in url:  # 둘이 있다고 하고 하나만 준다
                return {"StatisticSearch": {"list_total_count": 2, "row": []}}
            return {"StatisticSearch": {"list_total_count": 2 if "/LESS/" in url else 1, "row": [{"ITEM_NAME1": "전국", "TIME": "202401", "DATA_VALUE": "1"}]}}
        self.swap(stats, "fetch", fetch)
        self.swap(flows_nums, "EARLY", {"멈춤": "HANG", "큰": "BIG", "덜": "LESS", "작은": "OK"})
        flows_nums.early("k", self.tmp, pause=0)
        assert sorted(f.name for f in self.tmp.glob("early_*")) == ["early_BIG.parquet", "early_LESS.parquet", "early_OK.parquet"]

    def test_shelf_puts_new_names_on_the_second_release(self):
        """있던 이름은 첫 곳에, 새 이름은 둘째 곳에 올린다. 닿지 못한 것과 없는 것을 다른 번호로 끝낸다."""
        gh = self.tmp / "gh"
        gh.write_text("""#!/bin/bash
echo "$@" >> "$LOG"
case "$*" in
  *tags/news-titles-2*) echo "gh: Not Found (HTTP 404)" >&2; exit 1 ;;
  *tags/news-titles*) [ -z "$DOWN" ] || { echo "HTTP 502" >&2; exit 1; }; echo ko_202701.parquet ;;
esac
""")
        gh.chmod(0o755)
        log = self.tmp / "log"

        def run(*a, down=""):
            log.write_text("")
            env = {**os.environ, "PATH": f"{self.tmp}:{os.environ['PATH']}", "LOG": str(log), "STORE": "o/s", "DOWN": down}
            return subprocess.run(["bash", str(Path(flows.__file__).parent / "shelf.sh"), *a], env=env, capture_output=True, check=False).returncode, [x for x in log.read_text().splitlines() if x.startswith("release")]
        code, did = run("put", "t/ko_202701.parquet", "t/ko_202702.parquet")
        assert code == 0 and did[0].startswith("release create news-titles-2") and did[1].startswith("release upload news-titles-2 t/ko_202702.parquet -R") and did[2].startswith("release upload news-titles t/ko_202701.parquet -R")
        code, did = run("take", "ko_*.parquet", "t")
        assert code == 0 and len(did) == 1
        assert run("take", "press_*", "t") == (1, []) and run("take", "ko_*", "t", down="1") == (2, []) and run("put", "a", down="1")[0] != 0

    def test_spread(self):
        t = ["포스코퓨처엠, 광양에 연산 4만5000톤 전구체 공장 준공", "포스코퓨처엠 연산 4.5만t 광양 전구체 공장 준공", "국제 유가 사흘째 하락", "포스코퓨처엠 광양 전구체 공장 준공"]
        assert flows_read.spread(t, ["2026-01-01 09:00", "2026-01-01 15:00", "2026-01-01 09:00", "2026-01-02 09:00"]).tolist() == [[1, 0], [1, 0], [0, 0], [0, 0]]
        assert flows_read.spread(t, ["2026-01-01 09:00", "2026-01-01 11:00", "2026-01-01 09:00", "2026-01-02 09:00"])[0].tolist() == [1, 1]


if __name__ == "__main__":
    unittest.main()
