/* 답하지 못한 질문을 받는 곳(Cloudflare Workers). 화면에서 「이 질문 보내기」를 누른 때만 불린다(site/answer.js).
   질문 글과 날짜(한국 시간)만 남긴다. 주소(IP) · 기기 · 시각은 저장하지 않는다. 90일이 지나면 지운다. */
const SITES = ["https://www.siriusnaut.com", "https://siriusnaut.com", "https://woojun-noh.github.io"];  // 앞의 것이 대표 주소. 나머지는 이리로 넘어오지만, 넘어가는 동안 함께 받는다
const KEEP = 90, LONGEST = 200, A_DAY = 300;  // 하루에 300개까지만 받는다(장난으로 채워도 무료 범위를 넘지 않게)

/* 실수로 적은 전화번호 · 주민등록번호 · 카드번호 · 메일 주소는 지우고 남긴다 */
const clean = q => q.replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, " ").replace(/\s+/g, " ").trim()
  .replace(/[^\s@]+@[^\s@]+\.[A-Za-z]+/g, "(메일)")
  .replace(/\d(?:[ -]?\d){8,}/g, "(번호)");

const day = (ago = 0) => new Date(Date.now() + 9 * 36e5 - ago * 864e5).toISOString().slice(0, 10);

export default {
  async fetch(request, env) {
    const from = request.headers.get("origin");
    const say = (status, body) => new Response(body, { status, headers: { "access-control-allow-origin": SITES.includes(from) ? from : SITES[0], vary: "origin", "content-type": "text/plain; charset=utf-8", "cache-control": "no-store" } });
    if (request.method === "GET") return say(200, "열려 있습니다.");  // 여는 실행이 확인할 때 쓴다. 모인 질문은 여기서 볼 수 없다
    if (request.method !== "POST") return say(405, "");
    if (!SITES.includes(from)) return say(403, "");
    if ((Number(request.headers.get("content-length")) || Infinity) > 2000) return say(413, "");  // 길이를 안 밝힌 것도 받지 않는다
    const q = clean(await request.text());
    if (!q || q.length > LONGEST) return say(400, "");
    const { meta } = await env.DB.prepare("INSERT INTO asked (day, q) SELECT ?1, ?2 WHERE (SELECT COUNT(*) FROM asked WHERE day = ?1) < ?3").bind(day(), q, A_DAY).run();
    return meta.changes ? say(200, "받았습니다.") : say(429, "");
  },
  async scheduled(event, env) {
    await env.DB.prepare("DELETE FROM asked WHERE day < ?1").bind(day(KEEP)).run();
  }
};
