"""독감과 감기(facts/flu.py, analyst/ask/flu.py)."""

import http.client
import io
import unittest
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import mock

from analyst.ask import flu
from facts import flu as pull

TODAY = date(2027, 1, 2)


def weeks(n, end=date(2026, 12, 20)):
    return [(end - timedelta(weeks=i)).isoformat() for i in range(n)][::-1]


def sheet():
    """세 해치. 가을에 오르고 봄에 내리며, 마지막 겨울은 12월 첫 주에 54로 가장 많다."""
    s = {}
    for d in weeks(160):
        m = date.fromisoformat(d).month
        s[d] = {9: 5.0, 10: 12.0, 11: 30.0, 12: 40.0, 1: 35.0, 2: 20.0}.get(m, 4.0)
    s["2026-12-06"], s["2026-12-13"], s["2026-12-20"] = 54.0, 45.0, 41.2
    last = weeks(3)
    return {"본 날": "2027-01-02", "주": s, "나이": {"1-6세": dict.fromkeys(last, 30.0), "7-12세": dict.fromkeys(last, 110.0), "13-18세": dict.fromkeys(last, 90.0), "65세 이상": dict.fromkeys(last, 9.0)},
            "입원": {k: dict(zip(weeks(104), [100] * 103 + [v], strict=True)) for k, v in {"독감": 1700, "코로나19": 60, "RSV": 300, "마이코플라즈마": 100, "감기": 900}.items()}}


def say(q, d=None):
    return flu.reply(q, SimpleNamespace(town=None, live=SimpleNamespace(get=lambda path: d or sheet())), TODAY)


class Pull(unittest.TestCase):
    def test_weeks_start_on_the_sunday_of_new_years_week(self):
        self.assertEqual(pull.sunday(2026, 52), date(2026, 12, 20))
        self.assertEqual(pull.sunday(2026, 1), date(2025, 12, 28))

    def test_opens_again_when_the_portal_hangs_up(self):
        class Shy:
            left = 2

            def open(self, url, timeout):
                if self.left:
                    self.left -= 1
                    raise http.client.RemoteDisconnected("끊김")
                return io.BytesIO(b"ok")
        with mock.patch.object(pull.time, "sleep"):
            self.assertEqual(pull.enter(Shy()), b"ok")
            gone = Shy()
            gone.left = 9
            self.assertRaises(OSError, pull.enter, gone)

    def test_odd_tables_stop(self):
        d = {"주": dict.fromkeys(weeks(640), 10.0), "나이": dict.fromkeys(pull.AGES, {}), "입원": {"독감": dict.fromkeys(weeks(60), 1)}}
        pull.check(d, None)
        for bad in (d | {"주": dict.fromkeys(weeks(100), 10.0)}, d | {"주": d["주"] | {"2026-12-20": 900.0}}, d | {"나이": {}}, d | {"입원": {"독감": {}}}):
            self.assertRaises(ValueError, pull.check, bad, None)
        self.assertRaises(ValueError, pull.check, d, {"주": {"2026-12-27": 1.0}})  # 지난번 것보다 앞선다


class Answers(unittest.TestCase):
    def test_now(self):
        a = say("독감 요즘 유행이야?")["답"]
        self.assertTrue(a.startswith("독감은 12월 초보다 줄었지만 아직 크게 유행하고 있습니다."), a)
        self.assertIn("1,000명 가운데 41.2명", a)
        self.assertIn("유행기준(12.9명)의 3.2배", a)

    def test_age_and_others(self):
        self.assertIn("7~12세", say("독감은 몇 살이 가장 많이 걸려?")["답"])
        self.assertIn("110명", say("초등학생 독감 많아?")["답"])
        cold = say("요즘 감기 환자 늘었어?")["답"]
        self.assertIn("900명", cold)
        self.assertIn("독감은 여기에 들어 있지 않습니다.", cold)
        self.assertNotIn("널리", cold)  # 입원한 수와 의원 환자의 비율은 견줄 수 없다
        self.assertTrue(say("독감으로 입원한 사람 몇 명")["답"].startswith("독감으로 입원한 사람은 한 달 전보다 늘었습니다."))
        self.assertIn("60명", say("코로나 다시 유행해?")["답"])

    def test_never_says_when_it_ends(self):
        self.assertTrue(say("독감 언제 끝나?")["답"].startswith("언제 끝날지는 예상하지 않아 지난 겨울들로 답합니다."))

    def test_leaves_other_questions(self):
        for q in ("독감 약국 어디 열어 부평", "코로나 전보다 집값 올랐어?", "내일 날씨 어때?", "독감 관련주", "감기약 이름", "소아과 많은 동네"):
            self.assertIsNone(say(q), q)

    def test_a_season_without_a_known_line(self):
        """유행기준을 아직 안 적은 해(다음 가을)에는 유행인지 말하지 않고 수만 말한다."""
        d = sheet()
        d["주"] = {(date.fromisoformat(k) + timedelta(weeks=52)).isoformat(): v for k, v in d["주"].items()}
        d["나이"] = {k: {(date.fromisoformat(t) + timedelta(weeks=52)).isoformat(): v for t, v in x.items()} for k, x in d["나이"].items()}
        a = say("독감 요즘 유행이야?", d)["답"]
        self.assertIn("41.2명", a)
        self.assertNotRegex(a, "유행기준|유행하고|None")

    def test_card_and_graph(self):
        self.assertIn(41.2, str(flu.card(sheet())) and [v for v in flu.card(sheet()).values() if isinstance(v, float)])
        self.assertTrue(flu.lines(sheet()))


if __name__ == "__main__":
    unittest.main()
