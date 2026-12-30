"""답하지 못한 질문 받기(asked/): 누른 때만 보내고, 질문과 날짜만 남기고, 90일이 지나면 지우는지."""
import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import unittest

from asked import listing

ROOT = pathlib.Path(__file__).resolve().parent.parent
RUN = """
import w, * as all from %s;
const ran = [];
const env = { DB: { prepare: sql => ({ bind: (...v) => ({ run: async () => { ran.push([sql, v]); return { meta: { changes: 1 } }; } }) }) } };
const site = "https://www.siriusnaut.com", bare = "https://siriusnaut.com", old = "https://woojun-noh.github.io";
const post = (body, origin = site, length = String(new TextEncoder().encode(body).length)) => w.fetch(new Request("https://x.dev/", { method: "POST", body, headers: { ...(origin && { origin }), ...(length && { "content-length": length }), "cf-connecting-ip": "203.0.113.7", "user-agent": "phone" } }), env).then(r => r.status);
const out = { ok: await post("  부산에  지진 났어?\\n") };
out.saved = ran.length;
out.bad = [await post("가", "https://evil.example"), await post("가", null), await post("가", site, null), await post("가", site, "2001"), await post("  "), await post("가".repeat(201))];
out.after = ran.length;
out.seen = [];
for (const o of [site, bare, old, "https://evil.example"]) out.seen.push((await w.fetch(new Request("https://x.dev/", { headers: { origin: o } }), env)).headers.get("access-control-allow-origin"));
out.old = await post("옛 주소에서", old);
ran.pop();
await w.scheduled({}, env);
out.ran = [...ran];
out.names = Object.keys(all);
ran.length = 0;
for (const q of ["010-1234-5678 전화", "a.b@c.com 메일", "900101-1234567", "2025년 12월 25일 강남 전기 1000MW 넘었어?"]) await post(q);
out.clean = ran.map(r => r[1][1]);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node 없음")
class Box(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # .js는 node가 옛 모듈로 읽을 수 있어 글자째 넘긴다
        code = "data:text/javascript;base64," + __import__("base64").b64encode((ROOT / "asked/worker.js").read_bytes()).decode()
        got = subprocess.run(["node", "--input-type=module", "-e", RUN % json.dumps(code)], capture_output=True, text=True, encoding="utf-8")
        assert not got.returncode, got.stderr
        cls.got = json.loads(got.stdout)

    def test_no_other_names(self):
        self.assertEqual(self.got["names"], ["default"])  # 값을 따로 내보내면 Workers가 시작하지 못함

    def test_only_from_the_site(self):
        self.assertEqual((self.got["ok"], self.got["saved"]), (200, 1))
        self.assertEqual(self.got["bad"], [403, 403, 413, 413, 400, 400])
        self.assertEqual(self.got["after"], 1)  # 막은 것은 하나도 저장하지 않음

    def test_every_address(self):
        new, bare, old = "https://www.siriusnaut.com", "https://siriusnaut.com", "https://woojun-noh.github.io"
        self.assertEqual((self.got["seen"], self.got["old"]), ([new, bare, old, new], 200))

    def test_question_and_day_only(self):
        sql, values = self.got["ran"][0]
        self.assertRegex(values[0], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual(values[1:], ["부산에 지진 났어?", 300])

    def test_sql(self):
        db = sqlite3.connect(":memory:")
        db.executescript((ROOT / "asked/schema.sql").read_text(encoding="utf-8"))
        put, drop = self.got["ran"]
        for i in range(4):
            db.execute(put[0], ["2026-12-27", f"질문 {i}", 3])
        self.assertEqual(db.execute("SELECT COUNT(*) FROM asked").fetchone()[0], 3)  # 하루에 받는 수를 넘으면 안 받음
        cut = drop[1][0]
        db.executemany("INSERT INTO asked VALUES (?, ?)", [["2020-01-01", "옛것"], [cut, "딱 90일"]])
        db.execute(drop[0], [cut])
        self.assertEqual({r[0] for r in db.execute("SELECT q FROM asked")} & {"옛것", "딱 90일"}, {"딱 90일"})

    def test_numbers_that_point_to_a_person(self):
        self.assertEqual(self.got["clean"], ["(번호) 전화", "(메일) 메일", "(번호)", "2025년 12월 25일 강남 전기 1000MW 넘었어?"])


class Page(unittest.TestCase):
    def test_sends_only_on_click(self):
        js = (ROOT / "site/answer.js").read_text(encoding="utf-8")
        offer = js[js.index("async function offer"):js.index("/* box에 답을 그린다.")]
        self.assertEqual(js.count('method: "POST"'), 1)
        self.assertLess(offer.index('addEventListener("click"'), offer.index('method: "POST"'))

    def test_full_answer_does_not_ask_to_send(self):
        """물은 것에 다 답하고 어떻게 읽었는지만 알릴 때는 질문을 보내 달라고 하지 않는다."""
        js = (ROOT / "site/answer.js").read_text(encoding="utf-8")
        picked = re.search(r"const PICKED = /(.+)/g;", js)[1]
        for say in ("이번 주는 오늘 시작해서 지난주 월요일과 비교해 답합니다.", "서구는 여러 도시에 있어, 집값 자료가 있는 인천으로 답합니다. 인천 서구는 2026년 7월에 서해구와 검단구로 나뉘어 두 곳으로 답합니다.",
                    "날씨가 좋은지는 비나 눈이 올 확률이 낮은지로 답합니다.", "어제 발전량은 아직 들어오지 않아 가장 최근 날로 답합니다.", "오늘 값은 아직 나오지 않아 가장 최근인 12월 28일 값으로 답합니다.",
                    "때를 말하지 않아 2025년 한 해로 답합니다.", "김포에는 기상청 관측 지점이 없어 가장 가까운 파주 값으로 답합니다.", "한옥마을만 따로 잰 날씨는 없어 그 도시의 값으로 답합니다.",
                    "출근 시간과 퇴근 시간을 나누어 답합니다.", "전기장판의 소비전력을 100W, 하루 1.5시간 켠다고 보고 답합니다.", "김장철을 11월로 보고 답합니다."):
            self.assertEqual(re.sub(picked, "", say), "", say)
        self.assertNotEqual(re.sub(picked, "", "「길이」는 답에 넣지 못했습니다."), "")

    def test_warns_of_trading_only_on_prices(self):
        """「매매를 권유하는 것이 아닙니다」는 집값과 주가 답에만 붙인다."""
        js = (ROOT / "site/answer.js").read_text(encoding="utf-8")
        money = re.search(r"const money = /(.+?)/\.test", js)[1]
        for src in ("국토교통부 실거래가(공공데이터포털)", "국토교통부 오피스텔 · 연립다세대 전월세 실거래가", "금융위원회 지수시세정보(한국거래소)"):
            self.assertRegex(src, money)
        for src in ("국가철도공단 역 위치와 국토교통부 버스정류장 위치", "경찰청 범죄 발생 지역별 통계, 국토교통부 지적기본통계집계"):
            self.assertNotRegex(src, money)

    def test_says_the_same_days(self):
        keep = re.search(r"KEEP = (\d+)", (ROOT / "asked/worker.js").read_text(encoding="utf-8"))[1]
        for f in ("site/answer.js", "site/settings.html"):  # 질문 모음의 안내는 설정의 「질문 기록」으로 옮김
            self.assertIn(f"{keep}일이 지나면 지웁니다", (ROOT / f).read_text(encoding="utf-8"))


class Listing(unittest.TestCase):
    def test_same_question_in_one_line(self):
        got = [{"results": [{"day": "2026-12-27", "q": "지진 났어?"}, {"day": "2026-12-29", "q": "지진났어"}, {"day": "2026-12-30", "q": "환율은?"}]}]
        self.assertEqual(listing.rows(got), [["지진났어", 2, "2026-12-27", "2026-12-29"], ["환율은?", 1, "2026-12-30", "2026-12-30"]])
        self.assertEqual(listing.rows([{"results": []}]), [])


if __name__ == "__main__":
    unittest.main()
