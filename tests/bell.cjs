// 아침 알림이 실제로 오는지. 공개 화면을 진짜 크롬으로 열어 알림을 켜고, 구글을 거쳐 온 첫 알림의 글을 본 뒤 끈다.
// 컨테이너의 브라우저는 구글의 알림에 붙지 못해 Actions(bell-try.yml)에서 돌린다. 알림 주소는 찍지 않는다
const { chromium } = require("playwright-core"), fs = require("fs"), os = require("os"), path = require("path");
(async () => {
  const c = await chromium.launchPersistentContext(fs.mkdtempSync(path.join(os.tmpdir(), "bell-")), { channel: "chrome", headless: false, locale: "ko-KR", timezoneId: "Asia/Seoul", permissions: ["notifications"] });
  const die = async why => { console.log("::error::" + why); await c.close(); process.exit(1); };
  await c.addInitScript(() => { if (!localStorage.siriusnaut) localStorage.siriusnaut = JSON.stringify({ town: "서울 성동구", how: "pick", intro: false }); });
  const p = await c.newPage();
  await p.goto("https://www.siriusnaut.com/site/morning.html", { waitUntil: "networkidle" });
  const at = process.env.AT;  // 받을 시각(분). 주면 켠 뒤 그 시각의 알림까지 기다린다
  if (at) await p.selectOption("#at", at);
  await p.click("#turn", { timeout: 30000 }).catch(() => die("켜는 단추가 없음"));
  await p.waitForFunction(() => document.getElementById("rung").textContent, null, { timeout: 60000 });
  const said = await p.innerText("#rung");
  console.log("켠 뒤:", said);
  if (!said.startsWith("켰습니다")) await die("켜지 못함");
  const notes = () => p.evaluate(async () => (await (await navigator.serviceWorker.ready).getNotifications()).map(n => `${n.title} / ${n.body}`));
  const wait = async s => { let got = []; for (let i = 0; i < s && !got.length; i++) { await p.waitForTimeout(1000); got = await notes(); } return got; };
  let got = await wait(60);
  console.log("온 알림:", got[0] || "없음");
  if (at && got.length) {
    await p.evaluate(async () => { for (const n of await (await navigator.serviceWorker.ready).getNotifications()) n.close(); });
    got = await wait(900);
    console.log("정한 시각에 온 알림:", new Date().toLocaleTimeString("ko-KR", { timeZone: "Asia/Seoul" }), got[0] || "없음");
  }
  await p.click("#turn");
  await p.waitForFunction(() => document.getElementById("rung").textContent.startsWith("껐습니다"), null, { timeout: 30000 });
  console.log("끈 뒤:", await p.innerText("#rung"));
  if (!(await p.innerText("#rung")).includes("지웠습니다")) await die("서버에서 지우지 못함");
  if (!got.length || /받지 못했습니다/.test(got[0])) await die("알림이 오지 않았거나 글이 비어 있음");
  await c.close();
})();
