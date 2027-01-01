"""물은 것을 답이 쓰지 않았으면 앞에 밝히는지(analyst/ask/heed.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.ask import heed  # noqa: E402


def said(q, text, **more):
    return heed.add(q, {"됨": True, "답": text} | more)["답"]


class HeedTest(unittest.TestCase):
    def test_tells(self):
        for q, text, tell in (
            ("월급이 3% 올랐는데 물가가 4% 올랐다면 손해야?", "2026년 8월 월급 평균은 330만 원입니다.", "「물가」는 답에 넣지 못했습니다."),
            ("연봉 5천이면 인천에서 집 살 수 있어?", "연봉의 40%로 갚으면 3억 원쯤을 빌려 집을 사는 셈입니다.", "「인천」은 답에 넣지 못했습니다."),
            ("금리가 내려가면 예금 이자도 줄어들어?", "은행 정기예금 금리는 평균 3.79%입니다.", "하나가 바뀌면 다른 것이 어떻게 되는지는 셈하지 못했습니다."),
            ("지진 자주 나는 지역", "2025년 지진은 79번입니다.", "어디인지는 가르지 못했습니다."),
            ("오늘보다 내일 체감온도가 더 낮을까?", "내일 가장 낮은 체감온도는 -12.2°C로 예상합니다.", "두 때를 나란히 비교하지는 못했습니다."),
            ("배당 높은 주식은 무조건 좋은 투자야?", "배당수익률이 가장 높은 회사는 현대엘리베이터입니다.", "유리한지, 좋은지는 판단하지 않습니다."),
        ):
            self.assertTrue(said(q, text).startswith(tell), (q, said(q, text)))

    def test_leaves_right_answers(self):
        for q, text in (
            ("서울 용산 전세 작년보다 올랐어?", "용산구 전세는 1년 사이 6.7% 올랐습니다."),
            ("제주도 서귀포 비 와?", "오늘 서귀포에 비나 눈이 올 것으로 예상합니다."),
            ("다음 주가 이번 주보다 추워?", "다음 주 전국 기온은 이번 주와 비슷합니다."),
            ("청주 미세먼지 내일 어때", "예보는 구나 시마다 나오지 않아 충북 전체로 답합니다. 내일 충북은 「좋음」입니다."),
            ("카페 하려는데 우유값 올랐어?", "우유값은 1년 전보다 0.2% 올랐습니다."),
            ("전국 소아과 몇 곳", "전국에는 소아과가 3,183곳 있습니다."),
            ("대구 달서구 아파트 얼마야", "달서구의 84㎡ 아파트는 4억 원입니다."),
        ):
            self.assertEqual(said(q, text), text, q)

    def test_refuses_when_it_read_nothing(self):
        text = "2026년 12월 5일~2027년 1월 1일에는 작년 같은 때보다 전기를 평균 1.8%(1,185MW) 더 썼습니다."
        self.assertFalse(heed.add("1년 전보다 늘어난 거야?", {"됨": True, "답": text})["됨"])
        for q in ("전기 1년 전보다 늘어난 거야?", "작년 평일이랑 주말 차이", "작년 여름과 겨울 비교", "2026년 요약해줘", "지난달보다 많이 썼어?"):
            self.assertTrue(heed.add(q, {"됨": True, "답": text})["됨"], q)

    def test_reads_lists_and_refusals(self):
        r = {"됨": True, "답": "두 곳을 비교했습니다.", "줄": ["부산 아파트 3억 원", "대구 아파트 2억 원"]}
        self.assertEqual(heed.add("부산이랑 대구 집값", r), r)
        r = {"됨": False, "답": "아직 답하지 못하는 질문입니다."}
        self.assertEqual(heed.add("인천 지하철 몇 시까지", r), r)


if __name__ == "__main__":
    unittest.main()
