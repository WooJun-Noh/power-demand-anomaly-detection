"""앞 질문에 이어 묻기(analyst/ask/follow.py)."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.ask import follow  # noqa: E402

TOWN = SimpleNamespace(at=dict.fromkeys(("인천", "수원", "부산", "서울", "부평", "연수구", "송도"), []))


class FollowTest(unittest.TestCase):
    def test_joins(self):
        for before, q, full in (
            ("내일 부산 날씨 알려줘.", "그럼 모레는?", "모레 부산 날씨 알려줘"),
            ("인천과 수원의 최근 아파트 가격을 비교해 줘.", "그럼 전세가격은 어느 쪽이 더 비싸?", "인천과 수원 전세가격은 어느 쪽이 더 비싸?"),
            ("최근 전력수요 추세를 알려줘.", "작년 같은 기간과 비교하면?", "최근 전력수요 추세를 작년 같은 기간과 비교"),
            ("삼성전자 최근 주가를 알려줘.", "그럼 SK하이닉스와 비교하면?", "삼성전자 SK하이닉스 최근 주가 비교"),
            ("부평 집값 어때", "연수구는?", "연수구 집값 어때"),
            ("삼성전자 주가 얼마야?", "배당은?", "삼성전자 배당 얼마야"),
            ("송도 카페 몇 개야?", "편의점은?", "송도 편의점 몇 개야"),
            ("인천 집값 요즘 어때?", "거기 지하철역 가까워?", "인천 지하철역 가까워?"),
        ):
            self.assertEqual(follow.join(before, q, TOWN), full)

    def test_leaves_new_questions(self):
        for before, q in (("인천 집값 요즘 어때?", "코스피 어때?"), ("인천 집값 요즘 어때?", "미세먼지 어때?"), ("내일 비 와?", "금값 얼마야?"),
                          ("", "모레는?"), ("내일 부산 날씨", "서울에서 전세 4억 이하이고 지하철역 가까운 동네는?"), ("내일 부산 날씨", "내일 비 와?")):
            self.assertIsNone(follow.join(before, q, TOWN), q)

    def test_tells_how_it_read(self):
        r = follow.reply("내일 부산 날씨 알려줘", "모레는?", lambda q: {"됨": True, "답": "0.5°C입니다.", "알림": ""}, TOWN)
        self.assertEqual(r["답"], "앞 질문에 이어 「모레 부산 날씨 알려줘」로 보고 답합니다. 0.5°C입니다.")
        self.assertIsNone(follow.reply("내일 부산 날씨 알려줘", "모레는?", lambda q: {"됨": False, "답": ""}, TOWN))


if __name__ == "__main__":
    unittest.main()
