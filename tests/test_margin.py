"""전력 예비율: 5분마다의 원자료를 추리는 셈(store.load_margin)과 화면의 답(analyst/ask/margin.py), 첫 화면의 값(cards.spare)이 맞는지."""

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
sys.path[:0] = [str(ROOT)]
from analyst import cards, store  # noqa: E402
from analyst.ask import data as data_mod, margin  # noqa: E402

TODAY = date(2026, 12, 30)
NOW = datetime(2026, 12, 30, 11, 0)


def _page(rows):
    return {"response": {"body": {"items": {"item": [{"baseDatetime": f"{t:%Y%m%d%H%M%S}", "suppAbility": a, "currPwrTot": u, "suppReservePwr": a - u} for t, a, u in rows]}}}}


def _write(root, day, lows, end="23:55"):
    """하루치 5분 값. lows는 {시각: 수요}, 나머지는 70,000MW. 공급능력은 100,000MW."""
    folder = Path(root) / "raw" / "kpx_today"
    folder.mkdir(parents=True, exist_ok=True)
    t = pd.date_range(day, f"{day} {end}", freq="5min")
    (folder / f"{day}.json").write_text(json.dumps({"pages": [_page([(x, 100000, lows.get(f"{x:%H:%M}", 70000)) for x in t])]}), encoding="utf-8")


class MarginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.empty = store.load_margin(tmp)
            _write(tmp, "2026-12-27", {"18:00": 76000}, end="12:00")  # 저녁이 빈 날은 뺀다
            _write(tmp, "2026-12-28", {"09:00": 80000, "18:00": 78000})
            _write(tmp, "2026-12-29", {"17:30": 82000})
            _write(tmp, "2026-12-30", {"09:30": 79000, "10:50": 75000}, end="10:50")
            cls.m = store.load_margin(tmp)

    def setUp(self):
        self.d = data_mod.Data(pd.Series(dtype=float), pd.DataFrame(columns=["일조", "기온"], dtype=float))
        self.d.margin = self.m

    def ask(self, q, now=NOW):
        return margin.reply(q, self.d, TODAY, now)

    def test_collected(self):
        self.assertEqual(self.empty, {})
        self.assertEqual(self.m["지금"], ["2026-12-30T10:50", 100000, 75000])
        self.assertEqual(sorted(self.m["날"]), ["2026-12-28", "2026-12-29", "2026-12-30"])
        self.assertEqual(self.m["날"]["2026-12-28"], ["2026-12-28T09:00", 25.0, 20000, 100000, 80000])

    def test_survives_packing(self):
        self.assertEqual(data_mod.unpack(json.loads(json.dumps(data_mod.pack(self.d)))).margin, self.m)

    def test_now(self):
        r = self.ask("지금 전력 예비율 얼마야?")
        self.assertTrue(r["답"].startswith("지금 전력 예비율은 33.3%로, 여유가 있습니다. 오전 10시 50분에 공급능력 100,000MW 가운데 75,000MW를 쓰고 있어 25,000MW가 남았습니다."), r["답"])
        self.assertIn("마지막으로 들어온 값은 오전 10시 50분의 것입니다", self.ask("전기 남아?", datetime(2026, 12, 30, 20, 0))["답"])  # 수집이 멈추면 지금이라 하지 않는다
        self.assertTrue(self.ask("부산 전기 부족해?")["답"].startswith("전기가 얼마나 남았는지는 전국을 합친 값만 있어"))

    def test_level(self):
        self.assertEqual([margin.level(5000, 6), margin.level(7000, 8), margin.level(15000, 20)], ["경보가 나올 만큼 모자랍니다", "빠듯한 편입니다", "여유가 있습니다"])

    def test_lowest_and_past(self):
        self.assertIn("예비율이 가장 낮았던 때는 2026-12-29 오후 5시 30분, 22.0%입니다", self.ask("예비율이 가장 낮았던 때는?")["답"])
        self.assertIn("25.0%입니다", self.ask("그제 예비율 얼마였어?")["답"])
        for q in ("작년 여름 예비율", "11월 예비율 얼마였어?", "내년에 전기 부족해?"):
            self.assertFalse(self.ask(q)["됨"], q)

    def test_nuclear(self):
        self.d.gen = pd.DataFrame({"원자력": 20000.0}, pd.date_range("2026-12-20", periods=240, freq="h"))
        self.assertIn("전기가 모자랍니다", self.ask("원전 멈추면 전기 부족해?")["답"])  # 남은 18,000MW보다 원자력이 크다

    def test_leaves_others(self):
        for q in ("전기차 충전기 부족해?", "병원 부족한 동네", "전기기사 인력 부족해?", "전기요금 여유", "오늘 전기 얼마나 써?", "도매가격 여유"):
            self.assertIsNone(self.ask(q), q)

    def test_no_data(self):
        self.d.margin = {}
        self.assertFalse(self.ask("예비율 얼마야?")["됨"])

    def test_card(self):
        s = cards.spare(self.m)
        self.assertEqual((s["율"], s["공급"], s["수요"], s["날"][1]), (33.3, 100000, 75000, ["2026-12-29", "2026-12-29T17:30", 22.0, 18000]))


if __name__ == "__main__":
    unittest.main()
