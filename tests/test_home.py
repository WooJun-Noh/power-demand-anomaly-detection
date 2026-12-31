"""설정한 동네(analyst/ask/home.py, site/where.js, site/mine.js): 이름을 읽는 법, 어떤 질문을 바꾸는지, 위치를 시군구로 읽는 표."""

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analyst.ask import home, ready  # noqa: E402

NAMES = json.loads((ROOT / "site" / "map.json").read_text(encoding="utf-8"))["시군구"]


def answer(ok, line, note="", body=()):
    return {"됨": ok, "답": note + line, "한줄": line, "알림": note, "본문": list(body)}


class HomeTest(unittest.TestCase):
    def test_every_town_has_a_name(self):
        for n in NAMES:
            full, side, calls = home.names(n)
            self.assertTrue(full.startswith(side) and calls[-1] == side, n)
        self.assertEqual(home.names("전남광주 여수시"), ("전남 여수시", "전남", ["여수시", "전남"]))
        self.assertEqual(home.names("전남광주 북구"), ("광주 북구", "광주", ["광주 북구", "광주"]))
        self.assertEqual(home.names("경기 수원시 영통구")[2], ["수원시 영통구", "수원시", "경기"])
        self.assertEqual(home.names("세종"), ("세종", "세종", ["세종"]))

    def test_unknown_names_are_refused(self):
        for n in ("", "서울", "세종 조치원읍", "평양 중구", "서울 강남구 역삼동", "<b>", "서울 " + "가" * 50 + "구"):
            self.assertIsNone(home.names(n), n)

    def test_only_questions_that_differ_by_place(self):
        for q in ("내일 비 와?", "지금 미세먼지 어때?", "경유 얼마야?", "집값 많이 올랐어?", "제일 싼 주유소는?", "빈 충전기 있어?", "젊은 사람이 가장 많은 동네는?"):
            self.assertTrue(home.mine(q), q)
        for q in ("오늘 전기 얼마나 쓰고 있어?", "코스피 요즘 어때?", "오늘 환율 얼마야?", "집값이 제일 비싼 구는?", "미세먼지가 가장 심한 지역은?", "3억 빌리면 한 달 이자 얼마야?"):
            self.assertFalse(home.mine(q), q)

    def test_widens_until_there_is_an_answer(self):
        asked = []

        def ask(q):
            asked.append(q)
            return answer(True, "2026년 11월 경기의 실업률은 2.0%입니다.") if q.startswith("경기") else answer(False, "모르는 말입니다.")
        r = home.reply("실업률 얼마야?", "경기 수원시 영통구", None, ask)
        self.assertEqual(asked, ["수원시 영통구 실업률 얼마야?", "수원시 실업률 얼마야?", "경기 실업률 얼마야?"])
        self.assertEqual((r["동네"], r["알림"]), ("경기 수원시 영통구", "경기 수원시 영통구만의 자료가 없어 경기로 답합니다. "))

    def test_says_when_there_is_nothing_for_the_place(self):
        r = home.reply("땅값 많이 올랐어?", "부산 해운대구", None, lambda q: answer(q[0] == "땅", "땅값은 1년 전보다 2.5% 올랐습니다."))
        self.assertEqual((r["알림"], "동네" in r), ("부산 해운대구의 자료가 따로 없어 전국 값으로 답합니다. ", False))
        r = home.reply("작년 여름과 겨울 비교", "부산 해운대구", None, lambda q: answer(q[0] == "작", "전기를 평균 2.4% 더 썼습니다."))
        self.assertEqual(r["알림"], "")  # 전력수요는 본디 전국 값뿐이라 토를 달지 않는다

    def test_live_questions_that_name_a_place_stay(self):
        for q in ready.LIVE_ASKS:
            self.assertEqual(bool(ready.HERE.search(q)), q not in ("지금 미세먼지 어때?", "지금 기상특보 있어?", "오늘 자외선 지수 어때?"), q)

    def test_site_can_read_every_name(self):
        """「전남광주」를 광주와 전남으로 나누는 법이 화면(prefs.js)과 여기(home.py)에서 같아야 한다."""
        gu = set(re.findall(r'"(.+?)"', re.search(r"const GWANGJU = \[(.*?)\]", (ROOT / "site" / "prefs.js").read_text(encoding="utf-8"))[1]))
        self.assertEqual({n for n in NAMES if home.names(n)[1] == "광주"}, {f"전남광주 {g}" for g in gu})


class WhereTest(unittest.TestCase):
    def test_table_follows_the_map(self):
        t = json.loads((ROOT / "site" / "where.json").read_text(encoding="utf-8"))
        self.assertEqual(t["시군구"], NAMES)
        self.assertTrue(all(len(p) >= 2 and len(p) % 2 == 0 for p in t["점"]))

    @unittest.skipUnless(shutil.which("node"), "node가 있을 때만")
    def test_known_places(self):
        places = {"서울 중구": (37.5663, 126.9779), "인천 부평구": (37.5075, 126.7218), "인천 연수구": (37.3925, 126.6390), "경기 수원시 영통구": (37.2595, 127.0466), "세종": (36.4800, 127.2890),
                  "부산 해운대구": (35.1631, 129.1636), "전남광주 여수시": (34.7604, 127.6622), "전남광주 서구": (35.1595, 126.8526), "제주 제주시": (33.4996, 126.5312), "경북 울릉군": (37.4845, 130.9057), None: (35.68, 139.76)}
        code = ("global.document = { currentScript: { src: 'http://x/where.js' } };const fs = require('fs');"
                "const W = eval(fs.readFileSync('site/where.js', 'utf8') + ';Where'), t = JSON.parse(fs.readFileSync('site/where.json', 'utf8'));"
                "console.log(JSON.stringify(JSON.parse(process.argv[1]).map(([a, b]) => W.town(t, b, a))))")
        out = subprocess.run(["node", "-e", code, json.dumps(list(places.values()))], cwd=ROOT, capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out), list(places))

    def test_position_never_leaves(self):
        """좌표를 저장하거나 주소에 넣는 코드가 생기면 화면에 적은 약속이 깨진다."""
        js = (ROOT / "site" / "where.js").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"fetch\(([^)]*)\)", js), ["`${at}where.json`"])
        self.assertEqual(len(re.findall(r"coords\.", js)), 3)
        self.assertNotRegex(js, r"localStorage|sendBeacon|XMLHttp|WebSocket|console")
        for page in ("index.html", "site/settings.js", "site/answer.js", "site/mine.js"):
            self.assertNotIn("geolocation", (ROOT / page).read_text(encoding="utf-8"))


class MineTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node 없음")
    def test_city_wards_and_sejong_find_their_homes(self):
        """설정은 「성남시 분당구」, 실거래가 자료는 「성남 분당구」로 적어 구가 있는 도시와 세종에는 집값 카드가 나오지 않던 것."""
        code = re.search(r"^const ward = .*$", (ROOT / "site" / "mine.js").read_text(encoding="utf-8"), re.M)[0]
        rows = [["성남 분당구"], ["세종시"], ["해운대구"], ["화성시"]]
        asks = [{"side": "경기", "gu": "성남시 분당구"}, {"side": "세종", "gu": ""}, {"side": "부산", "gu": "해운대구"}, {"side": "경기", "gu": "없는시"}]
        run = f"{code};console.log(JSON.stringify({json.dumps(asks, ensure_ascii=False)}.map(h => (ward({json.dumps(rows, ensure_ascii=False)}, h) || [null])[0])))"
        self.assertEqual(json.loads(subprocess.run(["node", "-e", run], capture_output=True, text=True, check=True, encoding="utf-8").stdout), ["성남 분당구", "세종시", "해운대구", None])

    def test_cards_point_at_real_views(self):
        """mine.js가 가리키는 보는 법의 이름이 view.js에 있어야 한다. 이름을 바꾸면 내 동네의 큰 값이 조용히 사라진다."""
        js, view = ((ROOT / "site" / f).read_text(encoding="utf-8") for f in ("mine.js", "view.js"))
        modes = view[view.index("const MODES"):]
        for name in ["84㎡ 아파트 중간값", "휘발유 1리터", "일요일에 여는 약국", "나빴던 날", "값의 절반을 빌리면", "내일 예상", "빈 충전기", "주차장 빈자리", "주민 100명에", *re.findall(r'named\(modes, "(.+?)"\)', js)]:
            self.assertIn(f'"{name}"', modes)
            self.assertIn(name, js)
        paths = set(re.findall(r'"((?:%s)/[^"]+)"' % "|".join(ready.QUESTIONS), js))
        self.assertLessEqual(paths, {f"{a}/{b}" for a, subs in ready.QUESTIONS.items() for b in subs})


if __name__ == "__main__":
    unittest.main()
