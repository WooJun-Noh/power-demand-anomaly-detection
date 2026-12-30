"use strict";
/* 현재 위치를 시군구 이름으로 바꾼다. 좌표는 이 안에서만 쓰고 저장하거나 보내지 않는다. 표(where.json)는 여기서 처음 쓸 때만 받는다(site/where.py가 만듦) */
const Where = (() => {
const at = document.currentScript.src.replace(/[^/]*$/, ""), FLAT = Math.cos(36.3 * Math.PI / 180);
let table = null;
const load = () => table ||= fetch(`${at}where.json`).then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))).catch(e => { table = null; throw e; });
/* 가장 가까운 점의 시군구. 15km 안에 점이 없으면(바다나 나라 밖) null */
function town(t, lon, lat) {
  const X = lon * 1000 * FLAT, Y = lat * 1000;
  let best = 135 ** 2, got = null;
  t.점.forEach((p, i) => {
    let x = 0, y = 0;
    for (let k = 0; k < p.length; k += 2) {
      x += p[k]; y += p[k + 1];
      const d = (x * FLAT - X) ** 2 + (y - Y) ** 2;
      if (d < best) { best = d; got = t.시군구[i]; }
    }
  });
  return got;
}
/* → { town, rough: 오차가 3km를 넘는지 } 또는 { why: "no"(허용하지 않음) | "lost"(찾지 못함) | "out"(나라 밖) } */
async function find() {
  if (!navigator.geolocation) return { why: "lost" };
  let p;
  try { p = await new Promise((ok, no) => navigator.geolocation.getCurrentPosition(ok, no, { timeout: 15000, maximumAge: 6e5 })); } catch (e) { return { why: e.code === 1 ? "no" : "lost" }; }
  try { const n = town(await load(), p.coords.longitude, p.coords.latitude); return n ? { town: n, rough: p.coords.accuracy > 3000 } : { why: "out" }; } catch { return { why: "lost" }; }
}
/* 현재 위치를 고른 사람이 사이트를 다시 열었을 때. 브라우저가 이미 허용한 때만 확인하고, 새로 묻지 않는다 */
async function follow() {
  if (Prefs.get("how") !== "here" || !navigator.permissions) return;
  try { if ((await navigator.permissions.query({ name: "geolocation" })).state !== "granted") return; } catch { return; }
  const r = await find();
  if (r.town && Prefs.get("how") === "here" && r.town !== Prefs.get("town")) Prefs.set("town", r.town);
}
return { find, follow, load, town };
})();
