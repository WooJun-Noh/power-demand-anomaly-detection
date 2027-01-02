// 움직임이 끝나는 순간 글이 당겨지지 않는지, 갈래마다 같은 구실의 글자가 같은 크기인지, 보는 법을 바꿀 때 단추가 제자리에 있는지 잰다(우준 12/31).
// node tests/still.cjs [주소] [그림을 둘 폴더]. 1분쯤 걸리고, 어긋난 곳이 있으면 1로 끝난다
const fs = require("fs"), { chromium } = (() => { try { return require("playwright"); } catch { return require("playwright-core"); } })();
const [base = "https://www.siriusnaut.com/", out] = process.argv.slice(2);
if (out) fs.mkdirSync(out, { recursive: true });
/* 화면 안에서 도는 것들 */
const kit = () => {
  const nap = ms => new Promise(r => setTimeout(r, ms));
  const seen = e => e.checkVisibility({ visibilityProperty: true, contentVisibilityAuto: true });
  /* 글자 하나하나의 자리. 스스로 미끄러지는 상자(오늘의 발견) 안에서도 재려고 root에서부터 센다 */
  const glyphs = root => { const o = [], at = root.getBoundingClientRect(), r = document.createRange(), t = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); for (let n; (n = t.nextNode());) if (seen(n.parentElement) && !n.parentElement.closest("script, style, .tip")) for (let i = 0; i < n.data.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); const q = r.getBoundingClientRect(); if (q.width) o.push([n.data[i], q.left - at.left, q.top - at.top]); } return o; };
  /* 도는 움직임을 끝나기 바로 앞에 세워 재고, 끝낸 뒤에 다시 잰다. 둘이 다르면 그만큼 튄 것이다 */
  window.__jolt = async root => {
    root.getBoundingClientRect();
    await document.fonts.ready;  // 처음 나온 글자의 글꼴 조각이 재는 사이에 오면 그 글자만 폭이 바뀐다. 움직임이 튄 것이 아니다
    const run = document.getAnimations().filter(a => a.effect.getComputedTiming().endTime < 1e5);
    for (const a of run) { a.pause(); a.currentTime = a.effect.getComputedTiming().endTime - .01; }
    const was = glyphs(root);
    for (const a of run) a.finish();
    await nap(30);
    const now = glyphs(root);
    if (was.map(q => q[0]).join("") !== now.map(q => q[0]).join("")) return { run: run.length, far: 0, at: "" };  // 그사이 새 자료가 와서 글이 바뀐 때. 튄 것이 아니다
    let far = 0, at = "";
    was.forEach((g, i) => { const d = Math.max(Math.abs(g[1] - now[i][1]), Math.abs(g[2] - now[i][2])); if (d > far) { far = d; at = was.slice(Math.max(0, i - 6), i + 1).map(q => q[0]).join(""); } });
    return { run: run.length, far, at };
  };
  window.__nap = nap;
};
(async () => {
  const b = await chromium.launch(process.env.CHANNEL ? { channel: process.env.CHANNEL } : {}), kept = new Map(), bad = [], LONG = "경남 창원시 마산합포구";
  const looks = [[1920, 950, 1, 1, ""], [1536, 864, 1.25, 1, ""], [1280, 720, 1.5, 1.25, LONG], [1024, 768, 1, 1, LONG], [390, 844, 3, 1, ""], [390, 844, 3, 1.25, LONG], [320, 640, 2, 1, LONG]];
  await Promise.all(looks.map(async ([w, h, d, size, town]) => {
    const look = `${w}px${size > 1 ? " 큰 글자" : ""}${town ? " 동네" : ""}`, no = s => bad.push(`${look} | ${s}`);
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: d, isMobile: w < 700, hasTouch: w < 700, locale: "ko-KR", timezoneId: "Asia/Seoul", serviceWorkers: "block" });
    await c.addInitScript(kit);
    await c.addInitScript(p => localStorage.setItem("siriusnaut", p), JSON.stringify({ size, town, how: town && "pick", intro: false }));
    await c.route(/raw\.githubusercontent/, async r => { const u = r.request().url(); if (!kept.has(u)) kept.set(u, r.fetch().then(async x => ({ status: x.status(), headers: x.headers(), body: await x.body() }))); try { await r.fulfill(await kept.get(u)); } catch { await r.abort().catch(() => { }); } });
    const p = await c.newPage();
    p.on("pageerror", e => no(`화면 오류 ${e.message}`));
    await p.goto(`${base}#날씨/예보`, { waitUntil: "networkidle" });
    await p.waitForFunction(() => got && bulk !== undefined && land !== undefined, null, { timeout: 30000 }).catch(() => no("자료를 못 받음"));
    await p.waitForTimeout(1200);
    const rows = [], all = await p.evaluate(() => Object.entries(TREE).flatMap(([a, s]) => Object.keys(s).map(k => [a, k])));
    for (const [a, k] of all) {
      rows.push(...await p.evaluate(async ([a, k]) => {
        const out = [], $ = id => document.getElementById(id), y = e => +(e.getBoundingClientRect().top + scrollY).toFixed(1);
        const one = async name => {
          const j = await __jolt(document.querySelector("main")), H = $("head"), px = {}, V = H.querySelector(".big");
          for (const [role, sel] of [["큰 값", ".head .big"], ["큰 값의 단위", ".head .big small"], ["제목", ".head .t"], ["설명", ".head .d"], ["보는 법", ".modes button"], ["내 동네", ".tools .town"], ["상태", ".status"], ["단위", ".stage .unit"], ["그래프의 글자", ".stage .chart text:not(.nm)"], ["막대의 이름", ".bars div > span"], ["막대의 값", ".bars b"], ["순위의 이름", ".rank li b"], ["카드 제목", ".fact h3"], ["카드 값", ".fact .v"], ["카드 설명", ".fact .l"], ["질문", ".q > summary"]])
            for (const e of document.querySelectorAll(`#view ${sel}`)) if (e.checkVisibility()) { const m = e.ownerSVGElement && e.getScreenCTM(); (px[role] ||= new Set()).add(+(parseFloat(getComputedStyle(e).fontSize) * (m ? m.a : 1)).toFixed(1)); }
          out.push({ name, text: V ? V.textContent : "", ...j, px: Object.fromEntries(Object.entries(px).map(([r, s]) => [r, [...s]])), lines: V ? Math.round(V.offsetHeight / parseFloat(getComputedStyle(V).lineHeight)) : 0, head: y(H.checkVisibility() ? H : $("stage")), big: V && y(V), tools: y($("modes").parentElement), modes: $("modes").hidden ? null : y($("modes")), stage: y($("stage")), tall: H.offsetHeight, off: innerWidth < 1280 ? 0 : (() => { const q = e => e.getBoundingClientRect(), A = q(document.querySelector(".ask")), V = q($("view")), L = q(document.querySelector(".links")), F = $("finds"), R = q(F); return Math.max(Math.abs(A.left - V.left), Math.abs(A.right - V.right), F.hidden ? 0 : R.left < V.right ? Math.abs(R.left - V.left) : Math.abs(R.left - L.left)); })() });
        };
        pickTopic(a, k); for (let i = 0; i < 150 && LIVE(`${a}/${k}`) && !live; i++) await __nap(20);  // 지금 값이 오기 전에는 앞 갈래의 화면이 남아 있다
        await __nap(20); await one(`${a}/${k}`);
        const M = $("modes");
        for (let i = 1; !M.hidden && i < M.children.length; i++) { M.children[i].click(); await __nap(20); await one(`${a}/${k}/${M.children[i].textContent}`); }
        return out;
      }, [a, k]));
      if (out) await p.screenshot({ path: `${out}/${w}_${size}_${a}_${k.replace(/ /g, "")}.png`, scale: "css" });
    }
    const f = await p.evaluate(async () => { const b = document.querySelector("#finds .list > li:not(.on) > button"); if (!b || !b.checkVisibility()) return null; b.click(); await __nap(20); return __jolt(document.querySelector("#finds .list")); });
    if (f && f.far > .5) no(`움직임이 끝나며 ${f.far.toFixed(1)}px 튐: 오늘의 발견 (${f.at})`);
    if (process.env.ALL) console.log(look, "발견", f && f.run);
    const sizes = {};
    for (const r of rows) {
      if (r.far > .5) no(`움직임이 끝나며 ${r.far.toFixed(1)}px 튐: ${r.name} 「${r.text}」 (${r.at})`);
      for (const [role, s] of Object.entries(r.px)) for (const q of s) ((sizes[role] ||= new Map()).get(q) || sizes[role].set(q, []).get(q)).push(r.name);
    }
    for (const [role, m] of Object.entries(sizes)) if (m.size > 1) no(`「${role}」의 크기가 ${m.size}가지: ${[...m].map(([q, l]) => `${q}px ${l.length}곳(${l[0]})`).join(", ")}`);
    for (const [a, k] of all) {
      const l = rows.filter(r => r.name === `${a}/${k}` || r.name.startsWith(`${a}/${k}/`));
      for (const [what, key] of [["큰 값", "big"], ["보는 법", "modes"]]) if (Math.max(...l.map(r => r[key])) - Math.min(...l.map(r => r[key])) > 1) no(`보는 법을 바꾸면 「${what}」의 자리가 움직임: ${a}/${k} ${l.map(r => r[key]).join(", ")}`);
    }
    const off = rows.filter(r => r.off > 1);  // 질문 칸 · 본문 · 오른쪽 칸의 양 끝이 한 줄인지(우준 1/2 「화면 비율이 안 맞는 것처럼 느껴지지?」)
    if (off.length) no(`본문의 끝이 질문 칸과 ${Math.max(...off.map(r => r.off)).toFixed(0)}px 어긋남: ${off.length}곳(${off[0].name})`);
    if (w >= 1000 && new Set(rows.map(r => Math.round(r.head))).size > 1) no(`갈래마다 머리의 자리가 다름: ${[...new Set(rows.map(r => Math.round(r.head)))]}`);
    if (process.env.ALL) console.log(look, "\n" + rows.map(r => [r.name, r.text, r.run, r.far.toFixed(2), r.lines, "head", r.head, "big", r.big, "tall", r.tall, "modes", r.modes, "stage", r.stage].join(" | ")).join("\n"));
    /* 값이 움직이는 다른 화면 */
    for (const [n, path] of [["보고", "site/dashboard.html"], ["아침", "site/morning.html"], ["만약에", "site/whatif.html"]]) {
      await p.goto(base + path, { waitUntil: "commit" });
      let most = 0;
      for (let i = 0; i < 12; i++) {
        await p.waitForTimeout(150);
        const j = await p.evaluate(() => document.body && window.__jolt ? __jolt(document.querySelector("main") || document.body) : { run: 0, far: 0 }).catch(() => ({ run: 0, far: 0 }));
        most = Math.max(most, j.run);
        if (j.far > .5) no(`움직임이 끝나며 ${j.far.toFixed(1)}px 튐: ${n} (${j.at})`);
      }
      if (n === "만약에") for (let i = 0; i < 2; i++) {  // 조건을 바꾸면 큰 값이 바뀐다
        const j = await p.evaluate(async i => { const b = document.querySelectorAll(".quick button")[i]; if (!b) return { run: 0, far: 0 }; b.click(); await __nap(40); return __jolt(document.getElementById("gap")); }, i);
        most = Math.max(most, j.run);
        if (j.far > .5) no(`움직임이 끝나며 ${j.far.toFixed(1)}px 튐: 만약에의 큰 값 (${j.at})`);
      }
      if (process.env.ALL) console.log(look, n, "움직임", most);
    }
    await c.close();
  }));
  await b.close();
  for (const s of bad.sort()) console.log(s);
  console.log(`어긋난 곳 ${bad.length}`);
  process.exitCode = bad.length ? 1 : 0;
})();
