/* 답을 내보내기 전에 AI(Claude)가 질문과 답을 나란히 보게 하는 중간 서버(Cloudflare Workers). 우준 결정 2027-01-01.
   화면(site/check.js)은 켠 사람의 것만 보낸다. 셈은 지금처럼 화면 안의 프로그램이 하고, 여기서는 「보임 · 바꿔 묻기 · 답 못 함」 가운데 하나만 정한다.
   질문과 답은 어디에도 저장하지 않고 기록(log)에도 찍지 않는다. 남기는 것은 날마다 쓴 돈과 횟수, 그리고 한 사람의 횟수를 세려고 주소(IP)를 되돌릴 수 없게 바꾼 값(그날만)뿐이다.
   열쇠(ANTHROPIC_API_KEY)와 섞는 글(SALT)은 .github/workflows/checker.yml이 Cloudflare에 넣는다. */
import PROMPT from "./prompt.js";

const SITES = ["https://www.siriusnaut.com", "https://siriusnaut.com", "https://woojun-noh.github.io", "https://siriusnaut.localhost", "http://siriusnaut.localhost", "siriusnaut://localhost"];  // 뒤의 셋은 설치한 앱
const MODEL = "claude-sonnet-5-6", PRICE = { input_tokens: 2, output_tokens: 10, cache_read_input_tokens: .1, cache_creation_input_tokens: 2.5 };  // 토큰 하나에 백만분의 몇 달러(2027-01-01 공식 문서)
// 하루 1.6달러 · 한 달 50달러(우준 결정). 매달 나오는 크레딧 100달러의 절반이다. 2027년 1월은 시험과 예측 학습에 쓴 것이 있어 40달러까지만 쓴다
const DAY = 1.6e6, MONTH = 50e6, LESS = { "2027-01": 40e6 }, HOLD = 8e4;  // HOLD: 부르기 전에 미리 잡아 두는 돈. 끝나면 실제로 쓴 만큼으로 고친다
const MINE = 20, CALLS = 60;  // 한 사람이 하루에 물을 수 있는 수, 부를 수 있는 수(한 물음에 세 번까지)
const SCHEMA = { type: "object", additionalProperties: false, required: ["정함", "어긋난 것", "질문들", "알릴 말"], properties: {
  "정함": { type: "string", enum: ["보임", "바꿔 묻기", "답 못 함"] }, "어긋난 것": { type: "array", items: { type: "string" } },
  "질문들": { type: "array", items: { type: "string" } }, "알릴 말": { type: "string" } } };

const day = () => new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);
/* 실수로 적은 전화번호 · 주민등록번호 · 카드번호 · 메일 주소는 AI에게 넘기지 않는다. 금액(「500000000원」)은 그대로 둔다 */
const clean = q => q.replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, " ").replace(/\s+/g, " ").trim()
  .replace(/[^\s@]+@[^\s@]+\.[A-Za-z]+/g, "(메일)")
  .replace(/(?<!\d)(?:\d{6}[ -]?[1-8]\d{6}|(?:\d{4}[ -]?){3}\d{4}|01[016-9][ -]?\d{3,4}[ -]?\d{4}|0\d{1,2}[ -]\d{3,4}[ -]\d{4})(?!\d|\s*(?:원|만|억|명|kWh|MW))/g, "(번호)");
const text = (v, most) => typeof v === "string" && v.trim() && v.length <= most ? clean(v) : null;

/* 화면이 보낸 것을 AI에게 보일 글로. 모양이 다르면 null */
function told(d) {
  const q = text(d && d["질문"], 200), before = d && d["앞"] ? text(d["앞"], 200) : "", turns = d && d["차례"];
  if (!q || before === null || !Array.isArray(turns) || !turns.length || turns.length > 3) return null;
  const log = [];
  for (const [i, t] of turns.entries()) {
    if (!Array.isArray(t) || !t.length || t.length > 3) return null;
    for (const r of t) {
      const asked = text(r && r["질문"], 200), said = text(r && r["답"], 700);
      if (!asked || !said) return null;
      log.push(`[${i + 1}번째] 프로그램에 넣은 질문: ${asked}\n${r["됨"] === true ? "답" : "거절"}: ${said}`);
    }
  }
  return `오늘은 ${day()}입니다.\n${before ? `앞에서 나눈 질문: ${before}\n` : ""}질문: ${q}\n\n${log.join("\n")}\n\n마지막 답을 보고 정해 주세요.` + (turns.length === 3 ? " 더는 바꿔 물을 수 없으니 「보임」이나 「답 못 함」만 고르세요." : "");
}

async function who(request, env) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(env.SALT), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const ip = request.headers.get("cf-connecting-ip") || "", near = ip.includes(":") ? ip.split(":").slice(0, 4).join(":") : ip;  // IPv6는 한 집이 앞 네 덩이를 함께 쓴다
  return btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(day() + near))).slice(0, 12)));
}

/* 한 번 묻는다. [상태 번호, 돌려줄 것] */
async function judge(env, user, id, first) {
  const today = day(), month = today.slice(0, 7), sql = (q, ...v) => env.DB.prepare(q).bind(...v);
  const one = await sql("INSERT INTO who (day, id, q, n) VALUES (?1, ?2, ?3, 1) ON CONFLICT (day, id) DO UPDATE SET q = q + ?3, n = n + 1 WHERE q + ?3 <= ?4 AND n < ?5", today, id, first ? 1 : 0, MINE, CALLS).run();
  if (!one.meta.changes) return [429, { "왜": "사람" }];
  const held = await env.DB.batch([
    sql("INSERT INTO spent (day, micro, n) VALUES (?1, 0, 0) ON CONFLICT (day) DO NOTHING", today),
    sql("UPDATE spent SET micro = micro + ?2, n = n + 1 WHERE day = ?1 AND micro + ?2 <= ?3 AND (SELECT SUM(micro) FROM spent WHERE day >= ?4) + ?2 <= ?5", today, HOLD, DAY, `${month}-01`, LESS[month] || MONTH)]);
  if (!held[1].meta.changes) return [429, { "왜": "하루" }];
  const settle = micro => sql("UPDATE spent SET micro = micro + ?2 WHERE day = ?1", today, Math.ceil(micro) - HOLD).run();
  const r = await fetch("https://api.anthropic.com/v1/messages", { method: "POST", signal: AbortSignal.timeout(25000), headers: { "x-api-key": env.ANTHROPIC_API_KEY, "anthropic-version": "2026-10-21", "content-type": "application/json" },
    body: JSON.stringify({ model: MODEL, max_tokens: 3000, system: [{ type: "text", text: PROMPT, cache_control: { type: "ephemeral" } }], messages: [{ role: "user", content: user }], output_config: { effort: "low", format: { type: "json_schema", schema: SCHEMA } } }) }).catch(() => null);
  if (!r) return [502, { "왜": "AI" }];  // 끊긴 것은 돈이 들었을 수 있어 잡아 둔 것을 그대로 둔다
  if (!r.ok) { await settle(0); return [502, { "왜": "AI", "번호": r.status }]; }
  const m = await r.json(), u = m.usage || {};
  await settle(Object.entries(PRICE).reduce((n, [k, v]) => n + (u[k] || 0) * v, 0));
  if (m.stop_reason !== "end_turn") return [502, { "왜": "AI" }];
  try {
    const t = JSON.parse(m.content.filter(b => b.type === "text").at(-1).text), asks = t["질문들"].map(q => clean(q).slice(0, 200)).filter(Boolean).slice(0, 3);
    return [200, { "정함": t["정함"] === "바꿔 묻기" && !asks.length ? "답 못 함" : t["정함"], "질문들": asks, "알릴 말": clean(t["알릴 말"]).slice(0, 300) }];
  } catch { return [502, { "왜": "AI" }]; }
}

export default {
  async fetch(request, env, ctx) {
    const from = request.headers.get("origin");
    const say = (status, body) => new Response(typeof body === "string" ? body : JSON.stringify(body), { status, headers: { "access-control-allow-origin": SITES.includes(from) ? from : SITES[0], vary: "origin", "content-type": `${typeof body === "string" ? "text/plain" : "application/json"}; charset=utf-8`, "cache-control": "no-store" } });
    if (request.method === "GET") return say(200, "열려 있습니다.");
    if (request.method !== "POST") return say(405, "");
    if (!SITES.includes(from)) return say(403, "");
    if ((Number(request.headers.get("content-length")) || Infinity) > 30000) return say(413, "");
    if (!env.ANTHROPIC_API_KEY || !env.SALT) return say(503, "");
    let d;
    try { d = JSON.parse(await request.text()); } catch { return say(400, ""); }
    const user = told(d);
    if (!user) return say(400, "");
    const job = who(request, env).then(id => judge(env, user, id, d["차례"].length === 1)).catch(() => [502, { "왜": "서버" }]);
    ctx.waitUntil(job);  // 기다리다 창을 닫아도 쓴 돈은 끝까지 적는다
    return say(...await job);
  },
  async scheduled(event, env) {
    await env.DB.prepare("DELETE FROM who WHERE day < ?1").bind(day()).run();
  }
};
