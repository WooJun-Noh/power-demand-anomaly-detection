"""회사 기사를 일로 나눠 세기(part5_money/happened.py)와 그 답. 제목은 지어냈다."""

import json
import unittest
from types import SimpleNamespace

from part5_money.happened import TRIES, Reader, count, groups, update


def art(title, day="2026-12-20", name="가나전자", url=None):
    return [name, day, "뉴스핌", title, url or f"https://a.kr/{title}"]


class 읽는이:
    """물음에 정해 둔 답을 주는 가짜."""
    paid, dollars = 0., 1.

    def __init__(self, kind, same):
        self.kind, self.pick, self.asked = kind, same, []

    def kinds(self, rows):
        self.asked += [r[3] for r in rows]
        return [self.kind(r[3]) for r in rows]

    def same(self, name, kind, rows):
        return self.pick(rows)


class 나눠_세기(unittest.TestCase):
    def test_묶음_답을_읽고_어긋나면_버린다(self):
        self.assertEqual(groups(["1:1", "2:0", "3:1"], 3), [1, 0, 1])
        self.assertEqual(groups(["1:1", "2:1", "3:1", "4:2"], 5), [1, 1, 1, 2, 0])
        for bad in (["1:1"], ["1:1", "1:2", "3:1"], ["1:1", "2:1", "4:1"], ["모름", "2:1", "3:1"]):
            self.assertIsNone(groups(bad, 3), bad)

    def test_같은_일은_한_건으로_세고_많은_것부터_적는다(self):
        self.assertEqual(count([["G", 1], ["B", 1], ["B", 1], ["B", 2]]), {"수주": 2, "소송과 제재": 1})

    def test_주가를_두고_하는_말은_읽지_않고_그_회사의_일이_아니면_뺀다(self):
        r = 읽는이(lambda t: "B", lambda rows: [0 if "다라" in x[4] else 1 for x in rows])
        got, wait = update({}, [art("가나전자, 100억 수주"), art("가나전자 100억 공급계약"), art("다라기계, 가나전자에 장비 공급"), art("[특징주] 가나전자, 수주에 급등")], r, "2026-12-01")
        self.assertEqual(sorted(x[4] for x in got["가나전자"]), ["가나전자 100억 공급계약", "가나전자, 100억 수주"])
        self.assertEqual((count(got["가나전자"]), wait), ({"수주": 1}, []))
        self.assertNotIn("[특징주] 가나전자, 수주에 급등", r.asked)

    def test_쌓은_것을_잇고_서른_날이_지난_것은_버린다(self):
        old = {"회사": {"가나전자": [["B", 1, *art("가나전자, 100억 수주")[1:]], ["G", 1, *art("가나전자 과징금", "2026-11-01")[1:]]]}}
        r = 읽는이(lambda t: "B", lambda rows: [1] * len(rows))
        got, _ = update(old, [art("가나전자, 100억 수주"), art("가나전자 수주 뒷이야기", "2026-12-21")], r, "2026-12-01")
        self.assertEqual([x[4] for x in got["가나전자"]], ["가나전자 수주 뒷이야기", "가나전자, 100억 수주"])
        self.assertEqual(r.asked, ["가나전자 수주 뒷이야기"])

    def test_못_읽은_제목은_기다리다가_몇_번_뒤에_버린다(self):
        for r in (읽는이(lambda t: None, None), 읽는이(lambda t: "B", lambda rows: None)):
            old = {"기다림": [[*art("가나전자, 수주"), TRIES - 2]]}
            got, wait = update(old, [art("가나전자, 새 공장")], r, "2026-12-01")
            self.assertEqual((got, sorted(x[5] for x in wait)), ({}, [1, TRIES - 1]))
            self.assertEqual([x[5] for x in update({"기다림": wait}, [], r, "2026-12-01")[1]], [2])
            r.paid = 1.  # 정한 금액이 차서 못 읽은 것은 횟수로 치지 않는다
            self.assertEqual(len(update({"기다림": wait}, [], r, "2026-12-01")[1]), 2)

    def test_정한_금액을_넘으면_더_묻지_않는다(self):
        asked = []
        m = SimpleNamespace(usage=SimpleNamespace(input_tokens=6_000_000, output_tokens=0), stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps({"답": ["1:1"]}))])
        r = Reader(SimpleNamespace(messages=SimpleNamespace(create=lambda **b: asked.append(b) or m)), .5)
        rows = [["B", 0, *art("가나전자, 수주")[1:]]]
        self.assertEqual((r.same("가나전자", "B", rows), r.same("가나전자", "B", rows), len(asked)), ([1], None, 1))
        self.assertIn("가나전자", asked[0]["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()
