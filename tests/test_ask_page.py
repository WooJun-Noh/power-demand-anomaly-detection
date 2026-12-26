"""질문 화면(site/ask.html): 화면이 받는 파일만으로 답이 나오는지, 자료 묶음이 원본과 같은지, 못 하는 질문을 거르는지."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analyst.ask import data as data_mod, web  # noqa: E402
from tests.test_ask import fake_data  # noqa: E402

TODAY = date(2026, 12, 26)


def full():
    """쌓인 자료가 다 있는 꼴(값은 지어냄)."""
    d = fake_data()
    idx = pd.date_range("2026-11-01", "2026-12-26 23:00", freq="h")
    d.demand = data_mod.store.with_history(pd.Series(range(60000, 60000 + len(idx)), idx, dtype=float)[:-13], data_mod.load().demand)
    d.smp = pd.DataFrame({"SMP": 100.0 + idx.hour, "예측수요": 61000.0}, index=idx)
    d.gen = pd.DataFrame({k: 1000.0 * (i + 1) for i, k in enumerate(d.gen.columns)}, index=idx[:-24])
    d.smp = pd.concat([data_mod.load_smp_history(), d.smp])
    d.price_model = pd.Series(100.0 + pd.RangeIndex(24), pd.date_range("2026-12-27", periods=24, freq="h"))
    d.model = pd.Series(60000.0 + idx[-24:].hour, idx[-24:])
    return d


class PageTest(unittest.TestCase):
    def test_listed_files_are_enough(self):
        html = (ROOT / "site" / "ask.html").read_text(encoding="utf-8")
        files = re.findall(r'"([^"]+)"', re.search(r"const FILES = \[(.*?)\];", html, re.S)[1])
        with tempfile.TemporaryDirectory() as tmp:
            for f in files:
                (Path(tmp) / f).parent.mkdir(parents=True, exist_ok=True)
                (Path(tmp) / f).parent.joinpath("__init__.py").touch()  # 화면도 이 파일은 빈 것으로 만든다
                shutil.copy(ROOT / f, Path(tmp) / f)
            code = "from analyst.ask import web; web.start(''); print(web.ask('2025년 7월에 평소와 다른 시간 있었어?'))"
            out = subprocess.run([sys.executable, "-c", code], cwd=tmp, capture_output=True, text=True, check=True).stdout
        r = json.loads(out)
        self.assertTrue(r["됨"])
        self.assertTrue(r["그래프"][0]["점"])

    def test_first_page_questions_are_on_ask_page(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        qs = re.findall(r'"([^"]+\?|[^"]*비교)"', re.search(r"const ASKS = \{(.*?)\};", html, re.S)[1])
        self.assertGreaterEqual(len(qs), 9)
        chips = re.search(r"const CHIPS = \[(.*?)\];", (ROOT / "site" / "ask.html").read_text(encoding="utf-8"), re.S)[1]
        for q in qs:
            self.assertIn(f'"{q}"', chips, "질문 화면의 예시에도 있어야 한다")

    def test_pack_round_trip(self):
        d = full()
        new = data_mod.unpack(json.loads(json.dumps(data_mod.pack(d))))
        for name in data_mod.FREQ:
            a, b = (getattr(x, name).dropna(how="all") for x in (d, new))  # 묶음은 빈 날도 칸을 채워 둔다
            kw = {"check_names": False, "check_freq": False, "atol": 0.006, "rtol": 0}
            (pd.testing.assert_series_equal if isinstance(a, pd.Series) else pd.testing.assert_frame_equal)(a, b, **kw)

    def test_questions_can_and_cannot(self):
        d = full()
        for name, least in (("questions_can.json", 50), ("questions_can_holdout.json", 23)):
            qs = json.loads((ROOT / "analyst" / "ask" / name).read_text(encoding="utf-8"))
            hit = [q for q in qs["답해야 함"] if web.reply(q, d, TODAY)["됨"]]
            hit += [q for q in qs["못 한다고 해야 함"] if not web.reply(q, d, TODAY)["됨"]]
            self.assertGreaterEqual(len(hit), least, sorted(set(sum(qs.values(), [])) - set(hit)))

    def test_every_kind_has_answer_and_chart(self):
        d = full()
        for q in ("2025년 3월 요약", "2025년 3월과 4월 비교", "2025년 3월 기온과 수요", "어제 SMP", "오늘 예측", "해마다 수요 추이", "어제 발전원 비중"):
            r = web.reply(q, d, TODAY)
            self.assertTrue(r["됨"] and r["그래프"], q)
            json.dumps(r, allow_nan=False)
            for g in r["그래프"]:
                self.assertTrue(all(len(s["y"]) == len(g["x"]) for s in g["값"]), q)

    def test_price_forecast_and_history(self):
        d = full()
        r = web.reply("내일 저녁 6시 도매가격은?", d, TODAY)
        self.assertTrue(r["답"].startswith("18시의 예측 값은 118.0원/kWh"), r["답"])
        self.assertEqual(r["그래프"][0]["값"][0]["이름"], "우리 모델")
        r = web.reply("2022년과 2025년 SMP 비교", d, TODAY)
        self.assertIn("앞 기간이 82.99원/kWh 비쌌습니다", r["답"])
        self.assertIn("2022년 193.75원/kWh", web.reply("해마다 도매가격 추이", d, TODAY)["답"])
        d.price_model = d.price_model[:0]
        self.assertFalse(web.reply("내일 도매가격은?", d, TODAY)["됨"])

    def test_asked_hour_comes_first(self):
        self.assertTrue(web.reply("오늘 저녁 7시 예측은?", full(), TODAY)["답"].startswith("19시의 예측 값은 60,019MW"))

    def test_not_judged_is_not_called_normal(self):
        d = full()
        d.demand = d.demand["2026-12-12":]
        self.assertIn("아직 판정할 수 없습니다", web.reply("12월 20일 평소와 달랐어?", d, TODAY)["답"])


if __name__ == "__main__":
    unittest.main()
