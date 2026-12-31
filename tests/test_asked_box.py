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


BELL = """
import w from %s;
const { kty, crv, x, y, d } = await crypto.subtle.exportKey("jwk", (await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"])).privateKey);
const table = new Map(), sent = [], out = {};
let reply = 201;
globalThis.fetch = async (url, o) => { sent.push([url, o]); return new Response(null, { status: reply }); };
const run = (sql, v) => {
  if (sql.startsWith("DELETE FROM bell")) return { meta: { changes: +table.delete(v[0]) } };
  if (sql.startsWith("UPDATE OR REPLACE")) { const had = table.delete(v[3]); if (had) table.set(v[0], { at: v[1], due: v[2] }); return { meta: { changes: +had } }; }
  if (sql.startsWith("UPDATE bell")) { table.get(v[0]).due = v[1]; return { meta: { changes: 1 } }; }
  if (sql.startsWith("INSERT INTO bell")) { if (table.size >= v[3]) return { meta: { changes: 0 } }; table.set(v[0], { at: v[1], due: v[2] }); return { meta: { changes: 1 } }; }
  if (sql.startsWith("SELECT url")) return { results: [...table].filter(r => r[1].due <= v[0]).slice(0, v[1]).map(([url, r]) => ({ url, at: r.at })) };
  throw new Error(sql);
};
const env = { BELL_KEY: JSON.stringify({ kty, crv, x, y, d }), DB: { prepare: sql => ({ bind: (...v) => ({ run: async () => run(sql, v), all: async () => run(sql, v), sql, v }) }), batch: async a => a.map(s => run(s.sql, s.v)) } };
const say = async (body, origin = "https://www.siriusnaut.com") => { const b = JSON.stringify(body); return (await w.fetch(new Request("https://x.dev/bell", { method: "POST", body: b, headers: { origin, "content-length": String(b.length) } }), env)).status; };
const real = Date.now, kst = t => { Date.now = () => Date.parse(`2027-01-05T${t}:00+09:00`); }, tell = () => [...table].map(([u, r]) => [u, r.at, new Date(r.due + 9 * 36e5).toISOString().slice(0, 16)]);
const A = "https://fcm.googleapis.com/fcm/send/a", B = "https://web.push.apple.com/b", tick = async () => { sent.length = 0; await w.scheduled({ cron: "* 20-23,0-1 * * *" }, env); return sent.length; };
kst("21:00");
out.bad = [await say({ 주소: "https://evil.example/a", 때: 420 }), await say({ 주소: "http://fcm.googleapis.com/a", 때: 420 }), await say({ 주소: "https://fcm.googleapis.com.evil.example/a", 때: 420 }), await say({ 주소: "https://fcm.googleapis.com@evil.example/a", 때: 420 }), await say({ 주소: A, 때: 421 }), await say({ 주소: A, 때: "420" }), await say({ 주소: A, 때: 1200 }), await say({ 주소: A }), await say(null), await say({ 주소: A, 때: 420 }, "https://evil.example")];
out.quiet = sent.length;
reply = 410; out.fake = [await say({ 주소: A, 때: 420 }), table.size];
reply = 201; out.on = [await say({ 주소: A, 때: 420 }), tell()];
const [url, o] = sent.at(-1), [head, body, sign] = /t=([^,]+)/.exec(o.headers.authorization)[1].split("."), pub = /k=(.+)$/.exec(o.headers.authorization)[1];
const raw = s => Buffer.from(s, "base64url");
out.push = { url, body: o.body ?? null, claims: JSON.parse(raw(body)), alg: JSON.parse(raw(head)).alg, len: raw(pub).length,
  good: await crypto.subtle.verify({ name: "ECDSA", hash: "SHA-256" }, await crypto.subtle.importKey("raw", raw(pub), { name: "ECDSA", namedCurve: "P-256" }, false, ["verify"]), raw(sign), new TextEncoder().encode(`${head}.${body}`)), same: await (await w.fetch(new Request("https://x.dev/bell"), env)).text() === pub };
sent.length = 0;
out.time = [await say({ 주소: A, 때: 480 }), await say({ 주소: B, 때: 420, 옛: A }), sent.length, tell()];
kst("06:59"); Date.now = (f => () => f() + 864e5)(Date.now); out.early = await tick();
Date.now = () => Date.parse("2027-01-06T07:00:20+09:00"); out.due = [await tick(), await tick(), tell()];
Date.now = () => Date.parse("2027-01-07T07:00:20+09:00"); reply = 503; out.busy = [await tick(), tell()];
Date.now = () => Date.parse("2027-01-07T07:11:00+09:00"); reply = 201; out.again = [await tick(), tell()];
Date.now = () => Date.parse("2027-01-08T09:30:00+09:00"); out.late = [await tick(), tell()];
Date.now = () => Date.parse("2027-01-09T07:00:00+09:00"); reply = 410; out.gone = [await tick(), table.size];
reply = 201; await say({ 주소: A, 때: 420 }); out.off = [await say({ 주소: A, 끄기: true }), table.size];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node 없음")
class Bell(unittest.TestCase):
    """아침 알림(/bell): 주소와 시각만 남기고, 브라우저 회사로만 보내고, 하루에 한 번 제때 보내는지"""
    @classmethod
    def setUpClass(cls):
        code = "data:text/javascript;base64," + __import__("base64").b64encode((ROOT / "asked/worker.js").read_bytes()).decode()
        got = subprocess.run(["node", "--input-type=module", "-e", BELL % json.dumps(code)], capture_output=True, text=True, encoding="utf-8")
        assert not got.returncode, got.stderr
        cls.got = json.loads(got.stdout)

    def test_only_real_push_addresses(self):
        self.assertEqual((self.got["bad"], self.got["quiet"]), ([400] * 9 + [403], 0))
        self.assertEqual(self.got["fake"], [422, 0])  # 브라우저 회사가 모르는 주소는 저장하지 않음

    def test_signal_is_empty_and_signed(self):
        p = self.got["push"]
        self.assertEqual((p["body"], p["alg"], p["len"], p["good"], p["same"]), (None, "ES256", 65, True, True))
        self.assertEqual((p["claims"]["aud"], p["claims"]["sub"]), ("https://fcm.googleapis.com", "https://www.siriusnaut.com"))

    def test_once_a_day_on_time(self):
        g, a, b = self.got, "https://fcm.googleapis.com/fcm/send/a", "https://web.push.apple.com/b"
        self.assertEqual(g["on"], [200, [[a, 420, "2027-01-06T07:00"]]])
        self.assertEqual(g["time"], [200, 200, 0, [[b, 420, "2027-01-06T07:00"]]])  # 바꿀 때는 새로 보내지 않음
        self.assertEqual((g["early"], g["due"]), (0, [1, 0, [[b, 420, "2027-01-07T07:00"]]]))
        self.assertEqual((g["busy"], g["again"]), ([1, [[b, 420, "2027-01-07T07:10"]]], [1, [[b, 420, "2027-01-08T07:00"]]]))
        self.assertEqual(g["late"], [0, [[b, 420, "2027-01-09T07:00"]]])  # 두 시간 넘게 늦으면 그날은 보내지 않음

    def test_gone_and_off_are_deleted(self):
        self.assertEqual((self.got["gone"], self.got["off"]), ([1, 0], [200, 0]))

    def test_sql(self):
        """주소와 시각 말고는 둘 칸이 없다"""
        db = sqlite3.connect(":memory:")
        db.executescript((ROOT / "asked/schema.sql").read_text(encoding="utf-8"))
        self.assertEqual([r[1] for r in db.execute("PRAGMA table_info(bell)")], ["url", "at", "due"])
        sql = [q for q in re.findall(r'"((?:DELETE|UPDATE|INSERT|SELECT)[^"]+)"', (ROOT / "asked/worker.js").read_text(encoding="utf-8")) if " bell" in q]
        self.assertEqual(len(sql), 6)
        for q in sql:
            db.execute(q, [1] * len(set(re.findall(r"\?\d", q))))
        crons = json.loads((ROOT / "asked/wrangler.json").read_text(encoding="utf-8"))["triggers"]["crons"]
        self.assertIn(re.search(r'RING = "([^"]+)"', (ROOT / "asked/worker.js").read_text(encoding="utf-8"))[1], crons)

    def test_screen_says_what_is_kept(self):
        read = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
        self.assertIn("알림을 보낼 주소와 시각만 서버에 저장하고, 끄면 지웁니다", read("site/settings.html"))
        self.assertIn("어느 동네인지는 보내지 않습니다", read("site/sheet.js"))
        for p in ("site/bell.js", "sw.js"):  # 서버로 보내는 것에 동네가 없다
            for sent in re.findall(r'\{ "주소":[^;]*', read(p)):
                self.assertNotIn("town", sent.split("===")[0].split("});")[0], p)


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
