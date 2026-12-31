"""오늘의 발견(analyst/finds). 진짜로 오랜만인 것은 찾고, 자료가 잘못되어 생긴 가짜 변화는 찾지 않는지 본다. 값은 지어냈다."""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from analyst.ask import ready  # noqa: E402
from analyst.finds import homes, news, run, words  # noqa: E402
from analyst.finds.judge import look  # noqa: E402
from analyst.finds.lines import Line, day_full, ended, week  # noqa: E402
from tests.test_homes_ahead import LAST, deals  # noqa: E402

NOW = datetime(2026, 12, 31, 10, 0, tzinfo=run.now_kst().tzinfo)


def flat(n, seed=0, size=1.0):
    """흐름이 없이 100 언저리에서 흔들리는 값."""
    return 100 + np.random.default_rng(seed).normal(0, size, n)


def line(v, key="물가|쌀", end="2026-11", **more):
    x = pd.Series(np.asarray(v, float), pd.period_range(end=end, periods=len(v), freq="M"))
    return Line(**{"key": key, "tab": "경제/장바구니", "name": "쌀값", "x": x, "unit": "원", "ask": "쌀값 올랐어?", "source": "어디", "group": key, "digits": 0} | more)


def daily(v, key="날씨|최저|전국", end="2026-12-30", **more):
    x = pd.Series(np.asarray(v, float), pd.date_range(end=end, periods=len(v)))
    return Line(**{"key": key, "tab": "날씨/지난 날씨", "name": "전국 평균 최저기온", "x": x, "unit": "°C", "kind": "하루", "what": "관측소 97곳의 평균", "ask": "어제 추웠어?", "source": "기상청", "group": key, "need": 365, "far": 300, "steady": False} | more)


class Judge(unittest.TestCase):
    def test_find(self):
        v = np.r_[flat(100), 104, 108, 112]
        f = look(v, 102, 60, 60)
        self.assertTrue(f and f.up and f.first)

    def test_again(self):
        """예전에도 그만큼 높았으면 그때 뒤로 처음이라고 한다."""
        v = np.r_[flat(20), 115, flat(80, 1), 104, 108, 112]
        f = look(v, len(v) - 1, 60, 60)
        self.assertEqual((f.then, f.first), (20, False))

    def test_just_over(self):
        """지난 값을 간신히 넘은 것은 말하지 않는다."""
        v = np.r_[flat(50), 112, flat(50, 1), 106, 110, 112.2]
        self.assertIsNone(look(v, len(v) - 1, 60, 60))

    def test_one_jump(self):
        """한 번만 튄 값(입력 실수, 단위가 바뀐 값)은 다음 값을 기다린다."""
        for bad in (200, 1000, .1):
            self.assertIsNone(look(np.r_[flat(100), bad], 100, 60, 60))

    def test_noise(self):
        """표본에서 오는 흔들림의 세 배 안쪽이면 말하지 않는다."""
        v = np.r_[flat(100), 104, 108, 112]
        self.assertIsNone(look(v, 102, 60, 60, noise=np.full(103, 5.0)))

    def test_short(self):
        self.assertIsNone(look(np.r_[flat(40), 104, 108, 112], 42, 60, 60))

    def test_random(self):
        """아무 흐름이 없는 자료에서는 거의 찾지 않는다. 줄 300개를 다섯 해씩 훑어 줄 백에 하나꼴 아래."""
        n = sum(look(v, i, 60, 60) is not None for s in range(300) for v in [flat(120, s)] for i in range(60, 120))
        self.assertLess(n, 12)


class Data(unittest.TestCase):
    """자료가 덜 들어와 생긴 가짜 변화."""

    def test_month_not_over(self):
        x = pd.Series(1.0, pd.period_range("2026-01", "2026-12", freq="M"))
        self.assertEqual(ended(x, date(2026, 12, 31)).index[-1], pd.Period("2026-11", "M"))

    def test_day_not_full(self):
        t = pd.date_range("2026-12-29", periods=47, freq="h")  # 둘째 날은 23시간뿐
        self.assertEqual(len(day_full(pd.Series(1.0, t))[1]), 1)

    def test_holiday_week(self):
        """설과 추석이 낀 이레는 한 해 전과 요일이 같아도 쉬는 날이 어긋나므로 뺀다."""
        t = pd.date_range("2024-01-01", "2026-12-20")
        s = week(pd.Series(100.0, t), None)
        self.assertNotIn(pd.Timestamp("2026-09-25"), s.index)
        self.assertAlmostEqual(s.abs().max(), 0)


class Flow(unittest.TestCase):
    """12분마다 도는 흐름."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)

    def go(self, lines, hours=0):
        with mock.patch.object(run, "Room", lambda root, today: mock.Mock(lines=lambda: lines)):
            return run.run(self.root, NOW + timedelta(hours=hours))  # 자료가 없으니 하루 소식은 비어 있다

    HIGH = np.r_[flat(100), 104, 108, 112]

    def test_wait(self):
        """처음 온 값은 한 시간 뒤에도 그대로일 때 말한다."""
        self.assertEqual(self.go([line(self.HIGH)])[0]["오늘"], [])
        self.assertEqual(self.go([line(self.HIGH)], .5)[0]["오늘"], [])
        got = self.go([line(self.HIGH)], 1.2)[0]
        self.assertEqual(len(got["오늘"]), 1)
        self.assertIn("가장 비쌉니다", got["오늘"][0]["제목"])
        self.assertEqual(json.loads((self.root / "dashboard/finds.json").read_text())["오늘"], got["오늘"])
        self.assertEqual(self.go([line(self.HIGH)], 2)[1], [])  # 같은 말을 또 하지 않는다

    def test_changing(self):
        """한 시간 사이에 값이 바뀌면 다시 기다린다."""
        self.go([line(self.HIGH)])
        self.assertEqual(self.go([line(np.r_[self.HIGH[:-1], 118])], 1.2)[1], [])
        self.assertEqual(len(self.go([line(np.r_[self.HIGH[:-1], 118])], 2.4)[1]), 1)

    def test_taken_back(self):
        """말한 뒤에 자료가 고쳐져 더는 맞지 않으면 거둔다."""
        self.go([line(self.HIGH)])
        self.assertEqual(len(self.go([line(self.HIGH)], 1.2)[0]["오늘"]), 1)
        self.assertEqual(self.go([line(np.r_[self.HIGH[:-1], 99])], 2)[0]["오늘"], [])

    def test_next_question(self):
        """이어 묻는 질문을 고치면 이미 말한 것에도 새 질문이 붙고, 그 질문은 미리 셈할 목록에 든다."""
        x = [line(self.HIGH)]
        self.go(x)
        self.go(x, 1.2)
        x[0].ask = "고친 질문?"
        self.assertEqual(self.go(x, 2)[0]["오늘"][0]["물음"], "고친 질문?")
        self.assertEqual(ready.found(self.root), ["고친 질문?"])
        self.assertEqual(ready.found(self.root / "없음"), [])

    def test_rebased(self):
        """기준이 바뀌어 지난 값이 모두 달라진 줄은 사흘 동안 쉰다."""
        self.go([line(self.HIGH)])
        new = np.r_[flat(103) * .8, 104 * 1.2]
        self.assertEqual(self.go([line(new[1:])], 1.2)[1], [])
        self.assertIn("바뀐 날", json.loads((self.root / "finds/seen.json").read_text())["물가|쌀"])

    def test_old(self):
        """자료가 멈춰 오래된 값은 새 일처럼 말하지 않는다."""
        x = [line(self.HIGH, end="2026-06")]
        self.go(x)
        self.assertEqual(self.go(x, 1.2)[1], [])

    def test_a_day(self):
        """하루에 셋, 큰 갈래마다 하나까지."""
        tabs = ["경제/장바구니", "경제/금리", "집값/매매", "전기/사용량", "날씨/지난 날씨"]
        x = [line(self.HIGH, key=f"줄|{t}", tab=t) for t in tabs]
        self.go(x)
        got = self.go(x, 1.2)[0]["오늘"]
        self.assertEqual(len(got), 3)
        self.assertEqual(len({a["갈래"].split("/")[0] for a in got}), 3)

    def test_least(self):
        x = [line(self.HIGH, least=200)]
        self.go(x)
        self.assertEqual(self.go(x, 1.2)[1], [])

    def test_town(self):
        """동네의 발견은 그 동네에만 두고 첫 화면에는 올리지 않는다."""
        x = [line(self.HIGH, place="서울 성동구", near=True, front=False)]
        self.go(x)
        got = self.go(x, 1.2)[0]
        self.assertEqual((got["오늘"], len(got["동네"]["서울 성동구"])), ([], 1))

    def test_nothing(self):
        got = self.go([line(flat(100))])[0]
        self.assertEqual((got["훑은 수"], got["오늘"], got["요즘"], got["동네"]), (1, [], [], {}))


class Words(unittest.TestCase):
    def say(self, x):
        f = run.judge(x)
        return words.write(x, f, NOW.date()), words.chart(x, f)

    def test_josa(self):
        self.assertEqual([words.josa(a, "이가") for a in ("쌀값", "월세", "TV", "코스닥")], ["쌀값이", "월세가", "TV가", "코스닥이"])

    def test_change(self):
        (title, text), g = self.say(line(np.r_[flat(100) - 100, 4, 8, 12], kind="변화", unit="%", digits=1))
        self.assertEqual(title, "쌀값이 한 해 사이 12.0% 올랐습니다")
        self.assertIn("가장 많이 오른 것입니다", text)
        self.assertEqual((g["짚은"], g["그때"], g["값"][-1]), (len(g["값"]) - 1, None, 12))

    def test_brief(self):
        """휴대폰의 한 줄에 들어갈 제목. 무엇이 얼마나, 언제에 견준 것인지가 남아야 한다."""
        x = line(np.r_[flat(100) - 95, 9, 13, 17], kind="변화", name="커피값", unit="%")
        self.assertEqual(words.brief(x, run.judge(x)), "커피값 한 해 새 17% 상승")
        x = line(np.r_[flat(100), 104, 108, 112], name="달러 환율", unit="원")
        self.assertRegex(words.brief(x, run.judge(x)), r"^달러 환율 \d+년 이후 최고$")

    def test_day(self):
        (title, text), g = self.say(daily(np.r_[flat(20), 80, flat(380, 1), 80.5]))
        self.assertEqual(title, "12월 30일 전국 평균 최저기온이 1년 1개월 만에 가장 낮았습니다")
        self.assertIn("2025년 12월 14일(80.0°C)", text)
        self.assertEqual(g["때"][g["그때"]], "2025-12-14")

    def test_since(self):
        """그때 값이 지금보다 덜했으면 「이만큼」이었다고 하지 않는다."""
        v = np.r_[flat(20), 111.5, flat(80, 1), 104, 108, 112]
        (_, text), _ = self.say(line(v))
        self.assertIn("뒤로 이만큼 비싼 적이 없습니다", text)
        (_, text), _ = self.say(line(np.where(v == 111.5, 113, v)))
        self.assertIn("이만큼 비싼 것은", text)

    def test_no_cause(self):
        """까닭을 아는 것처럼 말하지 않는다."""
        for x in (line(Flow.HIGH), daily(np.r_[flat(400), 80])):
            (a, b), _ = self.say(x)
            self.assertNotRegex(a + b, "때문|덕분|탓|영향")


class Homes(unittest.TestCase):
    def test_region(self):
        """시도와 시군구마다 한 해 사이의 변화와 팔린 수."""
        with mock.patch.object(homes.realty, "load", lambda folder, codes: (deals("sale")[lambda d: d["code"].str.startswith("11")], deals("rent", .005, 1)[lambda d: d["code"].str.startswith("11")])):
            got = homes.region("서울", Path("."), LAST)
        self.assertEqual(set(got), {"서울", "서울 종로구", "서울 중구"})
        x = got["서울 종로구"]
        self.assertAlmostEqual(x["매매"]["값"][-1], (np.exp(.12) - 1) * 100, delta=1.5)
        self.assertEqual((x["거래"]["값"][-1], got["서울"]["거래"]["값"][-1]), (40, 80))
        self.assertGreaterEqual(min(x["매매"]["수"]), homes.FEW)


def move(v, end="2026-12-30", **more):
    """날마다 1쯤씩 오르내리다가 끝이 v만큼 움직인 줄."""
    x = pd.Series(100 + np.r_[np.arange(120) % 2, 119 % 2 + v], pd.date_range(end=end, periods=121)).astype(float)
    return news.Move(**{"key": "금", "tab": "경제/금", "name": "금값", "x": x, "unit": "원", "source": "어디", "ask": "금값 얼마야?", "what": "금 1g의 값", "rate": False} | more)


class News(unittest.TestCase):
    """하루 소식. 평소보다 크게 움직인 것만, 날마다 다른 것으로."""
    TODAY = NOW.date()

    def test_big_only(self):
        self.assertEqual(news.pick([move(1)], [], self.TODAY), [])
        x, = news.pick([move(-5)], [], self.TODAY)
        self.assertEqual((x["제목"], x["짧게"]), ("금값이 하루 사이 5원 내렸습니다", "금값 하루 새 5원 하락"))
        self.assertEqual(x["글"], "12월 29일에는 101원, 12월 30일에는 96원입니다. 앞선 석 달에는 하루에 보통 1원쯤 움직였습니다.")
        g = x["그래프"]
        self.assertEqual([g["값"][i] for i in (g["앞"], g["짚은"])], [101, 96])

    def test_quiet_line(self):
        """멈춰 있던 값이 조금 움직인 것은 큰 움직임이 아니다."""
        flat_x = pd.Series(np.r_[np.full(120, 100.0), 100.3], pd.date_range(end="2026-12-30", periods=121))
        self.assertEqual(news.pick([move(0, x=flat_x, floor=1.5)], [], self.TODAY), [])

    def test_old_value(self):
        self.assertEqual(news.pick([move(5, end="2026-12-27")], [], self.TODAY), [])
        self.assertEqual(len(news.pick([move(5, end="2026-12-28", gap=5)], [], self.TODAY)), 1)
        self.assertEqual(news.pick([move(5, end="2027-01-01")], [], self.TODAY), [])  # 아직 오지 않은 날

    def test_question_day(self):
        """소식은 하루 더 걸려 있으므로 「어제」가 아니라 날짜로 묻는다."""
        x, = news.pick([move(5, ask="어제 날씨 어땠어?")], [], self.TODAY)
        self.assertEqual(x["물음"], "12월 30일 날씨 어땠어?")

    def test_not_again(self):
        """한 갈래에서 하나씩, 어제와 그제 말한 것은 쉰다."""
        got = news.pick([move(5), move(9, key="은", name="은값")], [], self.TODAY)
        self.assertEqual([x["제목"][:2] for x in got], ["은값"])
        self.assertEqual(news.pick([move(5, end="2026-12-31")], news.pick([move(5)], [], self.TODAY), self.TODAY + timedelta(days=1)), [])

    def test_same_weekday(self):
        """쉬는 날이 낀 날은 지난주와 견주지 않는다."""
        x = pd.Series(1.0, pd.date_range("2026-12-01", "2026-12-30"))
        d = move(0, x=x, week=True, rate=True).step
        self.assertNotIn(pd.Timestamp("2026-12-25"), d.index)
        self.assertIn(pd.Timestamp("2026-12-30"), d.index)

    def test_fixed_data(self):
        """자료가 고쳐지면 다시 쓰고, 평소만큼만 움직인 것이 되면 뺀다."""
        shown, log = news.run([move(5)], {"금"}, [], self.TODAY)
        self.assertEqual(len(shown), 1)
        self.assertIn("6원 올랐", news.run([move(6)], set(), log, self.TODAY)[0][0]["제목"])
        self.assertEqual(news.run([move(1)], set(), log, self.TODAY)[0], [])
        self.assertEqual(len(news.run([move(5)], set(), log, self.TODAY + timedelta(days=1))[0]), 1)  # 새것이 나오기 전에는 어제의 것을 둔다
        self.assertEqual(news.run([move(5)], set(), log, self.TODAY + timedelta(days=2))[0], [])


class Screen(unittest.TestCase):
    """첫 화면(site/finds.js)이 무엇을 맨 앞에 두는지."""

    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_order(self):
        root = Path(__file__).resolve().parents[1]
        code = re.search(r"^function sort\(.*?^}", (root / "site" / "finds.js").read_text(encoding="utf-8"), re.M | re.S)[0]
        f = lambda k, day="2026-12-31": {"열쇠": k, "날": day, "제목": k}  # noqa: E731
        d = {"오늘": [f("가"), f("나")], "요즘": [f("다", "2026-12-29")], "동네": {"서울 성동구": [f("라"), f("가")], "서울": [f("마")], "전남광주": [f("바")]}, "소식": [f("사") | {"소식": True}]}

        def show(d, home, today="2026-12-31"):
            run = f'const MOST = 8, dayGap = d => (Date.parse(d) - Date.parse("{today}")) / 864e5, Prefs = {{ home: {json.dumps(home)} }};{code};const g = sort({json.dumps(d)});console.log(JSON.stringify([g.fresh, g.list.map(x => x.열쇠).join("")]))'
            return json.loads(subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True, encoding="utf-8").stdout)

        self.assertEqual(show(d, None), [True, "가나사다"])
        self.assertEqual(show(d, {"name": "서울 성동구", "side": "서울"}), [True, "가나사라마다"])  # 내 동네의 것은 오늘의 것 다음에
        self.assertEqual(show(d, {"name": "광주 북구", "side": "광주"}), [True, "가나사바다"])
        self.assertEqual(show(d, None, "2027-01-01"), [False, "사가나다"])  # 자정이 지났는데 자료가 아직 어제 것이면 「오늘」이라 하지 않는다
        self.assertEqual(show({"오늘": [], "요즘": [], "동네": {}}, None), [False, ""])


if __name__ == "__main__":
    unittest.main()
