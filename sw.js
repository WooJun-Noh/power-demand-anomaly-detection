"use strict";
/* 설치한 앱(과 사이트)이 연결 없이도 열리게 한다. 늘 새것을 먼저 받고, 받지 못할 때만 담아 둔 것을 준다. 그래서 사이트를 고치면 이 파일을 건드리지 않아도 다음에 열 때 새 화면이 나온다.
   범위가 사이트 전체여야 해서 저장소 맨 위에 둔다. 화면이 받는 파일을 새로 더하면 SHELL에도 넣는다(tests/test_app.py가 빠진 것을 잡는다).
   계산 도구(Pyodide와 pandas, 42MB쯤)와 worker.js, 파이썬 파일은 담지 않는다. 휴대폰에 담기에는 크고, 물을 때 새로 받는 자료가 있어야 답이 맞는다. */
importScripts("site/morning.js");  // 아침 알림의 글을 짓는다. 화면과 같은 코드다
const SHELL = ["./", "site/ask.html", "site/dashboard.html", "site/", "site/settings.html", "site/sources.html", "site/updates.html", "site/morning.html", "site/whatif.html",
  "site/base.css", "site/home.css", "site/finds.css", "site/answer.css", "site/aside.css", "site/morning.css", "site/whatif.css", "site/fonts/fonts.css", "site/fonts/core.woff2", "site/fonts/more.woff2",
  "site/prefs.js", "site/app.js", "site/motion.js", "site/check.js", "site/answer.js", "site/where.js", "site/glance.js", "site/view.js", "site/trend.js", "site/mine.js", "site/finds.js", "site/intro.js", "site/aside.js", "site/settings.js", "site/sources.js", "site/updates.js", "site/table.js", "site/morning.js", "site/sheet.js", "site/bell.js", "site/sum.js", "site/whatif.js",
  "site/logo.svg", "site/icon.svg", "site/map.json", "site/where.json"];
const RAW = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/";
const DATA = ["data/dashboard/today.json", "data/dashboard/stage.json", "data/dashboard/finds.json", "data/dashboard/summary.json", "data/ask/ready.json", "data/ask/whatif.json", "now/ready.json", "data/dashboard/morning.json", "now/air.json", "now/alert.json", "updates/updates.json"].map(p => RAW + p);  // 마지막으로 받은 값
const SCREEN = "siriusnaut-screen", VALUE = "siriusnaut-value", BELL = "siriusnaut-bell", PAGE_WAIT = 4000, DATA_WAIT = 8000;
const full = p => new URL(p, registration.scope).href, NAMES = new Set(SHELL.map(full));
const name = url => url.split(/[?#]/)[0].replace(/index\.html$/, "");  // 「?q=질문」이 붙어도 같은 화면이다
const fresh = url => fetch(url, { cache: "no-cache" });  // 브라우저가 십 분 동안 다시 묻지 않고 옛것을 쓰는 일이 없게
const late = ms => new Promise((_, no) => setTimeout(() => no(new Error("늦음")), ms));
const keep = async (box, key, r) => { if (r.ok) await (await caches.open(box)).put(key, r); };

addEventListener("install", e => {
  skipWaiting();
  e.waitUntil(caches.open(SCREEN).then(c => c.addAll(SHELL.map(p => new Request(full(p), { cache: "no-cache" })))));
});
addEventListener("activate", e => e.waitUntil((async () => {
  for (const k of await caches.keys()) if (k.startsWith("siriusnaut-") && k !== SCREEN && k !== VALUE && k !== BELL) await caches.delete(k);
  await clients.claim();
  await Promise.allSettled(DATA.map(u => fetch(u).then(r => keep(VALUE, u, r))));  // 처음 열었을 때 화면이 받은 것은 여기를 거치지 않았다
})()));

/* 담아 둔 화면으로 연 창. 그 창에는 나머지 파일도 담아 둔 것을 주어, 새 글과 옛 모양이 섞이지 않게 한다 */
const old = new Set();

async function page(e) {
  const key = name(e.request.url), kept = await caches.match(key, { cacheName: SCREEN });
  const get = fetch(e.request.url, { cache: "no-cache", redirect: "manual" });
  try {
    const r = await (kept ? Promise.race([get, late(PAGE_WAIT)]) : get);
    if (r.status >= 500 && kept) throw new Error(r.status);
    if (r.ok) e.waitUntil(Promise.all([keep(SCREEN, key, r.clone()), refill(r.headers.get("last-modified"))]).catch(() => { }));
    return r;
  } catch (err) {
    get.catch(() => { });
    if (!kept) throw err;
    old.add(e.resultingClientId);
    return kept;
  }
}
/* 사이트가 바뀌었으면 아직 열어 보지 않은 화면의 파일까지 모두 새로 담는다. GitHub Pages는 한 번에 올린 파일의 고친 때가 모두 같다 */
async function refill(at) {
  if (!at) return;
  const c = await caches.open(SCREEN);
  await Promise.all([...NAMES].map(async u => {
    const had = await c.match(u);
    if (!had || had.headers.get("last-modified") !== at) await keep(SCREEN, u, await fresh(u));
  }));
}
async function part(e) {
  const key = name(e.request.url), kept = () => caches.match(key, { cacheName: SCREEN });
  if (old.has(e.clientId)) { const r = await kept(); if (r) return r; }
  try {
    const r = await fresh(e.request.url);
    if (!r.ok) throw new Error(r.status);
    e.waitUntil(keep(SCREEN, key, r.clone()).catch(() => { }));
    return r;
  } catch (err) {
    const r = await kept();
    if (r) return r;
    throw err;
  }
}
/* 자료. 담아 둔 값을 줄 때는 x-kept를 달아, 화면이 옛 값이라고 밝히게 한다(app.js의 App.kept) */
async function value(e) {
  const key = name(e.request.url), get = fetch(e.request), kept = await caches.match(key, { cacheName: VALUE });
  e.waitUntil(get.then(r => keep(VALUE, key, r.clone())).catch(() => { }));  // 늦게 온 것도 담아 두었다가 다음에 쓴다
  try {
    const r = await (kept ? Promise.race([get, late(DATA_WAIT)]) : get);
    if (!r.ok && kept) throw new Error(r.status);
    return r.clone();
  } catch (err) {
    if (!kept) throw err;
    const h = new Headers(kept.headers);
    h.set("x-kept", "1");
    return new Response(kept.body, { status: 200, headers: h });
  }
}
addEventListener("fetch", e => {
  if (e.request.method !== "GET") return;
  const key = name(e.request.url);
  if (DATA.includes(key)) e.respondWith(value(e));
  else if (NAMES.has(key)) e.respondWith(e.request.mode === "navigate" ? page(e) : part(e));
});

/* 아침 알림(site/bell.js). 서버는 내용 없는 신호만 보낸다. 여기서 전국의 재료를 받아 이 기기에 적어 둔 동네의 글을 지으므로, 어느 동네인지는 밖으로 나가지 않는다.
   신호를 받고 아무것도 띄우지 않으면 브라우저가 알림을 끊으므로, 자료를 받지 못한 때에도 하나는 띄운다 */
const bell = async () => { const r = await caches.match("/bell", { cacheName: BELL }); return r ? r.json() : null; };
async function get(url) {
  try { const r = await Promise.race([fetch(url, { cache: "no-cache" }), late(DATA_WAIT)]); if (r.ok) return r; } catch { }
  return await caches.match(url, { cacheName: VALUE }) || new Response("", { status: 504 });
}
async function ring() {
  const own = await bell(), now = Morning.clock();
  let s = null;
  try { const got = await Morning.load(get); s = Morning.sheet(got.m, own.town, Morning.start(now), { ...got, now }); } catch { }
  const { title, body } = own && !own.town ? { title: "내 아침", body: "동네를 고르면 그 동네의 아침을 알려 드립니다." } : Morning.note(s);
  await registration.showNotification(title, { body, lang: "ko", tag: "morning", icon: full("site/app/icon-192.png"), badge: full("site/app/badge-96.png") });
}
addEventListener("push", e => e.waitUntil(ring()));
addEventListener("notificationclick", e => {
  e.notification.close();
  e.waitUntil((async () => {
    const url = full("site/morning.html"), open = (await clients.matchAll({ type: "window" })).find(c => name(c.url) === url);
    return open ? open.focus() : clients.openWindow(url);
  })());
});
/* 브라우저가 알림 주소를 새로 바꾼 때. 서버의 옛 주소를 새 주소로 바꿔 적는다 */
addEventListener("pushsubscriptionchange", e => e.waitUntil((async () => {
  const own = await bell();
  if (!own) return;
  const s = e.newSubscription || await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(atob(own.key.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0)) });
  const r = await fetch(own.to, { method: "POST", body: JSON.stringify({ "주소": s.endpoint, "때": own.at, "옛": own.url }), credentials: "omit", referrerPolicy: "no-referrer" });
  if (r.ok) await (await caches.open(BELL)).put("/bell", new Response(JSON.stringify({ ...own, url: s.endpoint })));
})()));
