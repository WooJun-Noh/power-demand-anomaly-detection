"use strict";
/* 아침 알림을 켜고 끈다. 서버(asked/worker.js의 /bell)로 보내는 것은 알림을 보낼 주소와 받을 시각뿐이다(우준 결정 2026-12-31).
   동네는 보내지 않고, 신호를 받은 sw.js가 읽을 수 있게 이 기기의 저장소(Cache)에 적어 둔다. sw.js는 Prefs를 읽지 못한다.
   Prefs의 bell: 받을 시각(0시부터의 분, 「420」은 7시). 비면 끈 것이다 */
const Bell = (() => {
const WHERE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/ask/bell.json", BOX = "siriusnaut-bell", KEY = "/bell";
const can = !App.own && "serviceWorker" in navigator && "PushManager" in window && "Notification" in window && "caches" in window;
let place = null;
/* 서버의 주소와 여는 열쇠. 아직 열지 않았거나 닫았으면 null */
const server = () => place ||= fetch(WHERE, { cache: "no-cache" }).then(r => r.ok ? r.json() : null).then(d => d && d["주소"] && d["열쇠"] ? d : null).catch(() => null).then(d => { if (!d) place = null; return d; });
const read = async () => { const r = await (await caches.open(BOX)).match(KEY); return r ? r.json() : null; };
const write = async d => { const c = await caches.open(BOX); await (d ? c.put(KEY, new Response(JSON.stringify(d))) : c.delete(KEY)); };
const post = (to, d) => fetch(to, { method: "POST", body: JSON.stringify(d), credentials: "omit", referrerPolicy: "no-referrer" }).then(r => r.status, () => 0);
const bytes = s => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), c => c.charCodeAt(0));
const sub = async () => { const reg = await navigator.serviceWorker.getRegistration(); return reg ? reg.pushManager.getSubscription() : null; };
const ready = () => Promise.race([navigator.serviceWorker.ready, new Promise((_, no) => setTimeout(() => no(new Error("늦음")), 15000))]);

/* "none"(이 기기에서는 안 됨) | "home"(아이폰은 홈 화면에 추가한 뒤에) | "blocked"(기기에서 막아 둠) | "off" | "on" */
async function state() {
  if (!can) return App.how ? "home" : "none";
  if (!await server()) return Prefs.get("bell") ? "on" : "none";
  if (Notification.permission === "denied") return "blocked";
  return Prefs.get("bell") && await sub() ? "on" : "off";
}
/* 켜거나 시각을 바꾼다. 누른 때에 불러야 하고, 허락을 묻는 것이 맨 먼저여야 한다(아이폰). → "" | "no" | "fail" */
async function on(at) {
  if (await Notification.requestPermission() !== "granted") return "no";
  const to = await server(), had = await read();
  let s = null;
  try {
    if (!to) throw new Error("닫힘");
    const reg = await ready();
    s = await reg.pushManager.getSubscription() || await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes(to["열쇠"]) });
    await write({ town: Prefs.get("town"), at, to: to["주소"], key: to["열쇠"], url: s.endpoint });  // 첫 신호가 바로 오므로 먼저 적는다
    const got = await post(to["주소"], { "주소": s.endpoint, "때": at, ...(had && had.url !== s.endpoint && { "옛": had.url }) });
    if (got !== 200) throw new Error(got);
    Prefs.set("bell", String(at));
    return "";
  } catch {
    await write(had);
    if (!had && s) await s.unsubscribe().catch(() => { });
    return "fail";
  }
}
/* 끈다. 서버에 닿지 못해도 이 기기의 주소를 없애므로 더는 오지 않고, 서버는 다음 아침에 없어진 주소인 것을 알고 지운다 */
async function off() {
  const had = await read(), s = await sub().catch(() => null);
  if (Prefs.get("bell")) Prefs.set("bell", "");
  await write(null);
  if (s) await s.unsubscribe().catch(() => { });
  return !had || await post(had.to, { "주소": had.url, "끄기": true }) === 200;  // 서버에서도 지웠는지
}
/* 다른 화면에서 동네를 바꾸거나 처음 설정으로 되돌린 때, 브라우저가 알림 주소를 새로 준 때를 따라간다 */
let busy = null;
async function follow() {
  if (!can || Prefs.edited) return;
  const had = await read(), at = +Prefs.get("bell");
  if (!at) return had ? off() : null;
  if (Notification.permission !== "granted") return off();
  const s = await sub();
  if (!had || !s) return;  // 다시 켜는 것은 누른 때만
  if (s.endpoint !== had.url && await post(had.to, { "주소": s.endpoint, "때": at, "옛": had.url }) !== 200) return;
  if (s.endpoint !== had.url || had.town !== Prefs.get("town")) await write({ ...had, town: Prefs.get("town"), url: s.endpoint });
}
const sync = () => busy = (busy || Promise.resolve()).then(follow).catch(() => { });
Prefs.on(sync);
sync();
/* 켜고 끄는 동안 follow가 끼어들지 않게 줄을 세운다 */
const turn = f => (...a) => { const p = f(...a); busy = p.catch(() => { }); return p; };
return { state, on: turn(on), off: turn(off), TIMES: [300, 330, 360, 390, 420, 450, 480, 510, 540, 570], say: at => `${Math.floor(at / 60)}시${at % 60 ? ` ${at % 60}분` : ""}` };
})();
