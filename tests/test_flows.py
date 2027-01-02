"""세상의 흐름을 기사로 재는 코드(part6_ahead/flows*.py)."""

import numpy as np
import pandas as pd
import pytest

from part6_ahead import flows, flows_raw, flows_read
from part6_ahead.flows_place import where


def test_list():
    assert len(flows.NAMES) == len(set(flows.NAMES)) >= 133
    assert set(flows.HOME) <= set(flows.NAMES)
    assert all(len(v) == 6 and all(v[:4]) for v in flows.F.values())
    # 이미 나눈 기사의 번호가 어긋나지 않게 차례는 바꾸지 않고 끝에만 더한다
    assert flows.NAMES[0] == "메모리 값"
    assert flows.NAMES[99] == "보험 업황"


@pytest.mark.parametrize(("title", "flow", "lang"), [
    ("D램 고정가 석 달째 상승", "메모리 값", "ko"), ("스트레스 DSR 3단계 시행…대출 한도 줄어", "대출 규제", "ko"), ("Fed holds interest rates steady", "미국 금리", "en")])
def test_near(title, flow, lang):
    assert flow in flows.near(title, lang)


def test_parse():
    got = flows_read.parse(["1:1+,2-", "2:x", "3:x예식 비용", "4:100=,20+,5+,6+", "5:30="], 5)
    assert got == [((0, 1), (1, -1), ""), ((), (), ""), ((), (), "예식 비용"), ((99, 19, 4), (0, 1, 1), ""), ((29,), (0,), "")]
    assert flows_read.parse(["1:1+"], 5) == [None] * 5  # 많이 빠뜨린 답은 번호가 밀렸을 수 있어 모두 버린다
    assert flows_read.parse(["1:999+"], 1) == [None]


def test_once():
    d = pd.DataFrame({"때": ["2026-01-02 09:00", "2026-01-02 08:00", "2026-01-03 08:00"], "언론사": ["나", "가", "다"], "제목": ["같은 제목"] * 3, "번": 1, "말투": 0., "낱말": 1, "나쁨": 0., "좋음": 0.})
    got = flows_raw.once(d)
    assert got["번"].tolist() == [2, 1]
    assert got["언론사"].tolist() == ["가", "다"]


@pytest.mark.parametrize(("title", "codes"), [
    ("인천 검단신도시 분양", ("28290",)), ("구리 가격 사상 최고", ()), ("화성 탐사선 착륙", ()), ("경기 광주시 역세권 분양", ("41610",)), ("광주 아파트 미분양", ()), ("수원 영통 재건축", ("41111", "41113", "41115", "41117"))])
def test_where(title, codes):
    assert where(title) == codes


def test_daily_cut():
    """장이 끝난 뒤의 기사는 다음 날 것으로 센다."""
    d = pd.DataFrame({"때": ["2026-01-02 15:29", "2026-01-02 15:31"], "제목": ["가", "나"], "번": [1, 2], "말투": [1., -1.]})
    x = pd.DataFrame({"줄": [0, 1], "흐름": [0, 0], "확률": [.9, .9], "부호": [.5, -.5]})
    got = flows_read.daily(d, x)
    one = got[got["흐름"] == flows.NAMES[0]].set_index("날")
    assert one.loc["2026-01-02", ["수", "강", "약"]].tolist() == [1, .5, 0]
    assert one.loc["2026-01-03", ["수", "강", "약"]].tolist() == [1, 0, .5]
    assert got[got["흐름"] == "전체"]["수"].sum() == 2


def test_learn_and_sort(tmp_path):
    pytest.importorskip("sklearn")
    r = np.random.default_rng(0)
    words = {0: "데이터센터 투자", 5: "메모리 가격"}
    rows = []
    for n in range(400):
        k, up = [0, 5, None][n % 3], n % 2
        rows.append((f"2026-01-{n % 28 + 1:02d} 09:00", f"{words.get(k, '연예인 결혼 소식')} {'급증' if up else '급감'} {r.integers(1000)}호 {n}", "ko", [] if k is None else [k], [] if k is None else [1 if up else -1], ""))
    d = pd.DataFrame(rows, columns=["때", "제목", "말", "흐름들", "부호들", "빠진"])
    d.to_parquet(tmp_path / "taught.parquet")
    flows_read.learn(tmp_path)
    t = tmp_path / "titles"
    t.mkdir()
    pd.DataFrame({"때": ["2026-02-02 09:00"] * 3, "제목": ["데이터센터 투자 급증 소식", "메모리 가격 급감", "연예인 결혼 소식 전해"], "번": 1, "말투": 0.}).to_parquet(t / "ko_202602.parquet")
    flows_read.sort(t, tmp_path)
    got = pd.read_parquet(tmp_path / "flow_ko_202602.parquet").set_index("제목")
    assert set(got.index) == {"데이터센터 투자 급증 소식", "메모리 가격 급감"}
    assert got.loc["데이터센터 투자 급증 소식", "부호"] > 0 > got.loc["메모리 가격 급감", "부호"]
