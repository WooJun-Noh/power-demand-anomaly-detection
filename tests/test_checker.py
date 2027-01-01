"""AI가 답을 확인하는 중간 서버(checker/)와 화면(site/check.js): 상한을 넘기지 않는지, 켠 사람의 것만 보내는지, 안 되면 프로그램의 답으로 돌아오는지."""
import base64
import json
import pathlib
import re
import shutil
import sqlite3
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
read = lambda p: (ROOT / p).read_text(encoding="utf-8")  # noqa: E731
RUN = """
import { DatabaseSync } from "node:sqlite";
import w, * as all from %s;
const db = new DatabaseSync(":memory:"); db.exec(%s);
const bind = sql => ({ bind: (...v) => { const run = async () => ({ meta: { changes: Number(db.prepare(sql).run(...v).changes) } }); return { run }; } });
const env = { ANTHROPIC_API_KEY: "k", SALT: "s", DB: { prepare: bind, batch: async a => { const out = []; for (const x of a) out.push(await x.run()); return out; } } };
const out = { names: Object.keys(all) }, sent = [], site = "https://www.siriusnaut.com";
const good = (정함 = "보임", 질문들 = [], stop = "end_turn") => () => Response.json({ stop_reason: stop, usage: { input_tokens: 500, output_tokens: 300, cache_read_input_tokens: 8600, cache_creation_input_tokens: 0 }, content: [{ type: "text", text: JSON.stringify({ 정함, "어긋난 것": [], 질문들, "알릴 말": "" }) }] });
let reply = good();
globalThis.fetch = async (url, o) => { sent.push([url, o]); const r = reply(); if (r instanceof Error) throw r; return r; };
const real = Date.now, at = t => { Date.now = () => Date.parse(t + "+09:00"); }, rows = (t = "spent") => db.prepare(`SELECT * FROM ${t}`).all().map(r => Object.values(r));
const body = (q = "내일 비 와?", turns = 1) => ({ 질문: q, 앞: "", 차례: Array.from({ length: turns }, () => [{ 질문: q, 됨: true, 답: "내일은 비가 옵니다." }]) });
const post = async (d, { origin = site, ip = "1.1.1.1", length } = {}) => {
  const b = typeof d === "string" ? d : JSON.stringify(d), jobs = [];
  const r = await w.fetch(new Request("https://x.dev/", { method: "POST", body: b, headers: { ...(origin && { origin }), "content-length": length ?? String(new TextEncoder().encode(b).length), "cf-connecting-ip": ip } }), env, { waitUntil: p => jobs.push(p) });
  await Promise.all(jobs);
  const t = await r.text();
  return [r.status, t ? JSON.parse(t) : null];
};
at("2027-02-10T12:00:00");
out.bad = [];
for (const [d, o] of [[body(), { origin: "https://evil.example" }], [body(), { origin: null }], [body(), { length: "30001" }], ["{", {}], [{ 질문: "가" }, {}], [body("가".repeat(201)), {}], [body("가", 4), {}], [{ ...body(), 차례: [[{ 질문: "가", 됨: true, 답: "가".repeat(701) }]] }, {}]]) out.bad.push((await post(d, o))[0]);
out.quiet = [sent.length, rows().length];
out.ok = await post(body("010-1234-5678 a@b.com 5000000000000000원 내일 비 와?"));
out.asked = { url: sent[0][0], head: sent[0][1].headers, body: JSON.parse(sent[0][1].body) };
out.spent = rows(); out.who = rows("who");
reply = good("바꿔 묻기", ["가", "나", "다", "라"]); out.turn = await post(body("가", 2));
reply = good("바꿔 묻기", []); out.none = await post(body("가", 2));
reply = good("보임", [], "max_tokens"); out.cut = await post(body("가", 2));
out.before = rows()[0][1];
reply = () => new Response("", { status: 529 }); out.busy = [await post(body("가", 2)), rows()[0][1]];
reply = () => new Error("끊김"); out.lost = [await post(body("가", 2)), rows()[0][1]];
reply = good(); db.exec("DELETE FROM who; DELETE FROM spent");
let n = 0; while ((await post(body()))[0] === 200) n++;
out.mine = [n, await post(body("가", 2)), (await post(body(), { ip: "2.2.2.2" }))[0]];
n = 21; while ((await post(body("가", 2)))[0] === 200) n++;
out.calls = n;
n = 0; const v6 = i => `2001:db8:1:2:${i}::1`; while (n < 30 && (await post(body(), { ip: v6(n + 1) }))[0] === 200) n++;
out.v6 = n;
const cap = async (t, ...put) => { at(t); db.exec("DELETE FROM who; DELETE FROM spent"); for (const [d, m] of put) db.prepare("INSERT INTO spent VALUES (?, ?, 1)").run(d, m); return await post(body()); };
out.caps = [await cap("2027-02-10T12:00:00", ["2027-02-10", 1519999]), await cap("2027-02-10T12:00:00", ["2027-02-10", 1520001]), await cap("2027-02-10T12:00:00", ["2027-02-03", 49950000]), await cap("2027-02-10T12:00:00", ["2027-01-31", 49950000]), await cap("2027-01-10T12:00:00", ["2027-01-02", 39950000])].map(r => [r[0], r[1]["왜"] ?? ""]);
at("2027-02-11T00:05:00"); await w.scheduled({}, env); out.left = rows("who").length;
out.off = (await (async () => { const k = env.ANTHROPIC_API_KEY; env.ANTHROPIC_API_KEY = ""; const r = await post(body()); env.ANTHROPIC_API_KEY = k; return r; })())[0];
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node 없음")
class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        as_url = lambda t: "data:text/javascript;base64," + base64.b64encode(t.encode()).decode()  # noqa: E731
        code = as_url(read("checker/worker.js").replace('"./prompt.js"', json.dumps(as_url(read("checker/prompt.js")))))
        got = subprocess.run(["node", "--experimental-sqlite", "--input-type=module"], input=RUN % (json.dumps(code), json.dumps(read("checker/schema.sql"))), capture_output=True, text=True, encoding="utf-8")
        if "node:sqlite" in got.stderr and got.returncode:
            raise unittest.SkipTest("node에 sqlite 없음")
        assert not got.returncode, got.stderr
        cls.got = json.loads(got.stdout)

    def test_only_from_the_site_and_in_shape(self):
        self.assertEqual(self.got["names"], ["default"])
        self.assertEqual(self.got["bad"], [403, 403, 413, 400, 400, 400, 400, 400])
        self.assertEqual(self.got["quiet"], [0, 0])  # 막은 것은 AI로 가지도, 돈으로 세지도 않음

    def test_what_is_sent(self):
        a, b = self.got["asked"], self.got["asked"]["body"]
        self.assertEqual((self.got["ok"][0], a["url"], a["head"]["anthropic-version"]), (200, "https://api.anthropic.com/v1/messages", "2026-10-21"))
        self.assertEqual((b["model"], b["output_config"]["effort"], b["system"][0]["cache_control"]), ("claude-sonnet-5-6", "low", {"type": "ephemeral"}))
        said = b["messages"][0]["content"]
        self.assertTrue(said.startswith("오늘은 2027-02-10입니다.\n질문: (번호) (메일) 5000000000000000원 내일 비 와?\n\n[1번째]"), said)
        self.assertTrue(said.endswith("답: 내일은 비가 옵니다.\n\n마지막 답을 보고 정해 주세요."), said)

    def test_real_cost_is_written(self):
        self.assertEqual(self.got["spent"], [["2027-02-10", 500 * 2 + 300 * 10 + 860, 1]])  # 미리 잡은 8센트가 실제 값으로 바뀜
        self.assertEqual(self.got["who"][0][2:], [1, 1])
        self.assertNotIn("1.1.1.1", json.dumps(self.got["who"]))

    def test_odd_answers(self):
        self.assertEqual(self.got["turn"][1]["질문들"], ["가", "나", "다"])
        self.assertEqual(self.got["none"][1]["정함"], "답 못 함")
        self.assertEqual(self.got["cut"], [502, {"왜": "AI"}])
        self.assertEqual(self.got["busy"], [[502, {"왜": "AI", "번호": 529}], self.got["before"]])  # 거절된 것은 돈으로 세지 않음
        self.assertEqual(self.got["lost"], [[502, {"왜": "AI"}], self.got["before"] + 80000])  # 끊긴 것은 잡아 둔 대로 셈

    def test_one_person_a_day(self):
        self.assertEqual(self.got["mine"], [20, [200, {"정함": "보임", "질문들": [], "알릴 말": ""}], 200])
        self.assertEqual((self.got["calls"], self.got["v6"], self.got["left"]), (60, 20, 0))

    def test_never_over_the_caps(self):
        self.assertEqual(self.got["caps"], [[200, ""], [429, "하루"], [429, "하루"], [200, ""], [429, "하루"]])
        self.assertEqual(self.got["off"], 503)


class Words(unittest.TestCase):
    def test_same_prompt_as_measured(self):
        """서버가 쓰는 글은 tests/ai_try에서 잰 그 글이다."""
        here = ROOT / "tests/ai_try"
        names = {}
        for file, starts in (("translate.py", ["SYSTEM = "]), ("bench.py", ["PART = ", "CHECK = "])):
            text = (here / file).read_text(encoding="utf-8")
            for s in starts:
                i = text.index("\n" + s) + 1
                exec(text[i:re.compile(r'"""\n|\]\n').search(text, text.rindex('"""', i, text.index("\n\n\n", i) if s == "SYSTEM = " else text.index("CHECK_SCHEMA = ")) if s != "PART = " else i).end()], names)
        want = names["CHECK"].replace("{menu}", (here / "menu2.txt").read_text(encoding="utf-8").strip())
        self.assertEqual(re.search(r"export default `(.*)`;", read("checker/prompt.js"), re.S)[1], want)

    def test_screen_says_what_happens(self):
        page, worker = read("site/settings.html"), read("checker/worker.js")
        mine = re.search(r"MINE = (\d+)", worker)[1]
        self.assertIn(f"하루 {mine}개까지 확인하고", page)
        self.assertIn(f"확인받을 수 있는 {mine}개", read("site/answer.js"))
        for s in ("미국 회사 Anthropic", "저장하지 않습니다", "2년까지"):
            self.assertIn(s, page)

    def test_sent_only_when_turned_on(self):
        js = read("site/answer.js")
        self.assertEqual(len(re.findall(r"AI\.run\(", js)), 1)
        self.assertIn('Prefs.get("ai") === "on" && (await AI.server())) return checked();', js)
        self.assertRegex(js, r'Prefs\.set\("ai", "on"\); go\(\);')
        self.assertIn('ai: "" }', read("site/prefs.js"))  # 고르기 전에는 꺼져 있음

    def test_nothing_kept_on_the_server(self):
        self.assertEqual(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+) \(([^)]*)", read("checker/schema.sql")),
                         [("spent", "day TEXT PRIMARY KEY, micro INTEGER NOT NULL, n INTEGER NOT NULL"), ("who", "day TEXT NOT NULL, id TEXT NOT NULL, q INTEGER NOT NULL, n INTEGER NOT NULL, PRIMARY KEY (day, id")])
        self.assertNotIn("console.", read("checker/worker.js"))
        self.assertFalse(json.loads(read("checker/wrangler.json"))["observability"]["enabled"])

    def test_key_never_runs_on_pull_requests(self):
        flow = read(".github/workflows/checker.yml")
        self.assertNotRegex(flow, r"(?m)^  pull_request")
        self.assertIn("if: github.ref == 'refs/heads/main'", flow)


if __name__ == "__main__":
    unittest.main()
