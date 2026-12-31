/* 두 가지를 맡는 서버(Cloudflare Workers): 답하지 못한 질문 받기와 아침 알림(아래의 /bell).
   질문은 화면에서 「이 질문 보내기」를 누른 때만 불린다(site/answer.js).
   질문 글과 날짜(한국 시간)만 남긴다. 주소(IP) · 기기 · 시각은 저장하지 않는다. 90일이 지나면 지운다. */
const SITES = ["https://www.siriusnaut.com", "https://siriusnaut.com", "https://woojun-noh.github.io"];  // 앞의 것이 대표 주소. 나머지는 이리로 넘어오지만, 넘어가는 동안 함께 받는다
const KEEP = 90, LONGEST = 200, A_DAY = 300;  // 하루에 300개까지만 받는다(장난으로 채워도 무료 범위를 넘지 않게)

/* 실수로 적은 전화번호 · 주민등록번호 · 카드번호 · 메일 주소는 지우고 남긴다 */
const clean = q => q.replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, " ").replace(/\s+/g, " ").trim()
  .replace(/[^\s@]+@[^\s@]+\.[A-Za-z]+/g, "(메일)")
  .replace(/\d(?:[ -]?\d){8,}/g, "(번호)");

const day = (ago = 0) => new Date(Date.now() + 9 * 36e5 - ago * 864e5).toISOString().slice(0, 10);

/* 아침 알림(site/bell.js, sw.js). 저장하는 것은 알림을 보낼 주소와 받을 시각뿐이다(우준 결정 2026-12-31). 어느 동네인지는 오지 않는다.
   보내는 것은 내용 없는 신호이고, 글은 받은 기기가 스스로 짓는다. 서명 열쇠(BELL_KEY)는 asked.yml이 한 번 만들어 Cloudflare에만 둔다. */
const PUSH = /^(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|(?:[a-z0-9-]+\.)+push\.apple\.com|(?:[a-z0-9-]+\.)+notify\.windows\.com)$/;  // 브라우저 회사의 알림 주소로만 보낸다
const RING = "* 20-23,0-1 * * *", MANY = 3000, AT_ONCE = 40, LATE = 120;  // 한국의 5시부터 10시 59분까지 1분마다. 한 번에 40곳(무료 범위는 50곳), 두 시간 넘게 늦은 것은 보내지 않는다
const b64 = bytes => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const open = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const words = o => b64(new TextEncoder().encode(JSON.stringify(o)));
const minute = now => Math.floor((now + 9 * 36e5) / 6e4) % 1440;
const next = (at, now) => (Math.floor(now / 6e4) + ((at - minute(now) + 1439) % 1440) + 1) * 6e4;  // 다음번 그 시각
const known = url => { try { const u = new URL(url); return url.length < 1200 && u.protocol === "https:" && !u.port && !u.username && PUSH.test(u.hostname); } catch { return false; } };

/* 신호 하나. 받은 곳이 답한 번호를 돌려준다(201이면 보냄, 404와 410이면 없어진 주소) */
function ringer(env) {
  const own = JSON.parse(env.BELL_KEY), pub = b64([4, ...open(own.x), ...open(own.y)]), passes = {};
  const pass = async aud => {
    const key = await crypto.subtle.importKey("jwk", { kty: own.kty, crv: own.crv, x: own.x, y: own.y, d: own.d }, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
    const said = `${words({ typ: "JWT", alg: "ES256" })}.${words({ aud, exp: Math.floor(Date.now() / 1000) + 12 * 3600, sub: SITES[0] })}`;
    return `${said}.${b64(await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, new TextEncoder().encode(said)))}`;
  };
  return { pub, async ring(url) {
    const { origin } = new URL(url);
    const t = await (passes[origin] ||= pass(origin));
    return fetch(url, { method: "POST", redirect: "manual", signal: AbortSignal.timeout(10000), headers: { authorization: `vapid t=${t}, k=${pub}`, ttl: "7200", urgency: "high", topic: "morning" } }).then(r => r.status, () => 0);
  } };
}
async function bell(request, env, say) {
  if (!env.BELL_KEY) return say(503, "");
  const { pub, ring } = ringer(env);
  if (request.method === "GET") return say(200, pub);
  let d;
  try { d = JSON.parse(await request.text()); } catch { return say(400, ""); }
  const url = d && d["주소"], at = d && d["때"], was = d && d["옛"], sql = (q, ...v) => env.DB.prepare(q).bind(...v).run();
  if (typeof url !== "string" || !known(url)) return say(400, "");
  if (d["끄기"] === true) { await sql("DELETE FROM bell WHERE url = ?1", url); return say(200, "껐습니다."); }
  if (!Number.isInteger(at) || at < 300 || at > 570 || at % 30) return say(400, "");
  const due = next(at, Date.now());
  // 시각만 바꾸거나 브라우저가 주소를 새로 준 때
  if ((await sql("UPDATE OR REPLACE bell SET url = ?1, at = ?2, due = ?3 WHERE url = ?4", url, at, due, typeof was === "string" ? was : url)).meta.changes) return say(200, "바꿨습니다.");
  // 처음이면 바로 한 번 보내 본다. 실제로 있는 주소만 남고, 켠 사람은 알림이 어떻게 오는지 본다
  const got = await ring(url);
  if (got < 200 || got > 299) return say(422, String(got));
  const { meta } = await sql("INSERT INTO bell (url, at, due) SELECT ?1, ?2, ?3 WHERE (SELECT COUNT(*) FROM bell) < ?4", url, at, due, MANY);
  return meta.changes ? say(200, "켰습니다.") : say(429, "");
}
async function morning(env, now = Date.now()) {
  if (!env.BELL_KEY) return;
  const { results } = await env.DB.prepare("SELECT url, at FROM bell WHERE due <= ?1 ORDER BY due LIMIT ?2").bind(now, AT_ONCE).all();
  if (!results.length) return;
  const { ring } = ringer(env), later = "UPDATE bell SET due = ?2 WHERE url = ?1";
  await env.DB.batch(await Promise.all(results.map(async ({ url, at }) => {
    const late = (minute(now) - at + 1440) % 1440 > LATE, got = late ? 200 : await ring(url);
    if (got === 404 || got === 410) return env.DB.prepare("DELETE FROM bell WHERE url = ?1").bind(url);  // 알림을 끄거나 앱을 지운 기기
    return env.DB.prepare(later).bind(url, got >= 200 && got < 300 ? next(at, now) : now + 6e5);  // 못 보냈으면 10분 뒤에 다시
  })));
}

export default {
  async fetch(request, env) {
    const from = request.headers.get("origin");
    const say = (status, body) => new Response(body, { status, headers: { "access-control-allow-origin": SITES.includes(from) ? from : SITES[0], vary: "origin", "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
    const path = new URL(request.url).pathname;
    if (request.method === "GET" && path === "/bell") return bell(request, env, say);
    if (request.method === "GET") return say(200, "열려 있습니다.");  // 여는 실행이 확인할 때 쓴다. 모인 질문은 여기서 볼 수 없다
    if (request.method !== "POST") return say(405, "");
    if (!SITES.includes(from)) return say(403, "");
    if ((Number(request.headers.get("content-length")) || Infinity) > 2000) return say(413, "");  // 길이를 안 밝힌 것도 받지 않는다
    if (path === "/bell") return bell(request, env, say);
    const q = clean(await request.text());
    if (!q || q.length > LONGEST) return say(400, "");
    const { meta } = await env.DB.prepare("INSERT INTO asked (day, q) SELECT ?1, ?2 WHERE (SELECT COUNT(*) FROM asked WHERE day = ?1) < ?3").bind(day(), q, A_DAY).run();
    return meta.changes ? say(200, "받았습니다.") : say(429, "");
  },
  async scheduled(event, env) {
    if (event.cron === RING) return morning(env);
    await env.DB.prepare("DELETE FROM asked WHERE day < ?1").bind(day(KEEP)).run();
  }
};
