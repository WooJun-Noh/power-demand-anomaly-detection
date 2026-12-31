"use strict";
/* 주식의 오르내림: 코스피 · 회사 · ETF · 미국 지수 가운데 하나를 골라, 하루 사이의 변화를 먼저 보이고 한 달부터 10년까지 기간을 바꿔 가며 본다.
   증권 앱에서 보는 차례를 따른다(우준 12/31 「전년대비 몇 퍼센트 딱 하나는 크게 궁금하지 않아서」).
   값은 part5_money/charts.py가 날마다 낸다: first.json(지수와 큰 열 곳), names.json(모든 이름), s0~s63 · e0~e63(나머지 회사와 ETF). 그림은 view.js의 lineChart가 그린다. */
const Trend = (() => {
const BASE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/chart/";
const KIND = {
  "경제/주가지수": { key: "지수", of: ["코스피", "코스닥", "코스피 200"], head: "다른 지수" },
  "경제/미국 증시": { key: "지수", of: ["나스닥 100", "S&P 500", "다우", "필라델피아 반도체"], head: "다른 지수", us: 1 },
  "경제/회사 주가": { key: "회사", file: "s", head: "시가총액이 큰 회사", find: "회사 찾기", u: "원" },
  "경제/ETF": { key: "ETF", file: "e", head: "순자산이 큰 ETF", find: "ETF 찾기", u: "원" }
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const nf = (v, d = 0) => Math.abs(v).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
const get = f => fetch(BASE + f + ".json").then(r => r.ok ? r.json() : Promise.reject(Error(r.status)));
let first, names, span = "1년";
const NICK = { 네이버: "NAVER", 한전: "한국전력", 삼전: "삼성전자", 하닉: "SK하이닉스", 현차: "현대차", 엔솔: "LG에너지솔루션", 포스코: "POSCO", 삼바: "삼성바이오로직스" };  // 사람들이 부르는 이름
const chosen = {}, found = {};  // 갈래마다 고른 것과, 찾아서 더한 것

const pct = v => `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf(v, Math.abs(v) >= 100 ? 0 : 1)}%`;
const way = v => v > 0 ? "up" : v < 0 ? "down" : "flat";
const day = (s, full) => `${full || s.slice(0, 4) !== String(new Date().getFullYear()) ? `${s.slice(0, 4)}년 ` : ""}${+s.slice(5, 7)}월${s.length > 7 ? ` ${+s.slice(8)}일` : ""}`;
const won = (v, k) => k.u ? `${nf(v, Number.isInteger(v) ? 0 : 2)}원` : nf(v, 2);
const part = c => [...c].reduce((a, x) => (a * 7 + x.charCodeAt(0)) % 64, 0);

/* 이 갈래에서 고를 수 있는 것 [[찾는 이름, 흐름]]. 찾아서 더한 것이 맨 앞에 온다 */
function list(path) {
  const k = KIND[path], box = first && first[k.key];
  if (!box) return [];
  const all = k.of ? k.of.filter(n => box[n]).map(n => [n, { ...box[n], 이름: n }]) : Object.entries(box.종목).map(([c, t]) => [c, { 축: box.축, 날짜: box.날짜, ...t }]);
  return [...(found[path] || []).filter(f => !all.some(a => a[0] === f[0])), ...all];
}
function now(path) { const all = list(path); return all.find(r => r[0] === chosen[path]) || all[0]; }
/* 하루 사이의 변화를 적는 말. 바뀐 값과 폭을 함께 적는다 */
function moved(t, k) {
  if (!t.하루) return "";
  const [v, p] = t.하루;
  return v ? `하루 전보다 ${won(v, k)}(${nf(p, 2)}%) ${v > 0 ? "올랐습니다" : "내렸습니다"}.` : "하루 전과 같습니다.";
}
/* view.js의 보는 법 하나. 자료를 받지 못했으면 없는 것으로 친다 */
function mode(path) {
  const r = first && now(path), k = KIND[path];
  if (!r) return null;
  const t = r[1];
  return { n: "오르내림", k: "trend", path, top: { title: `${t.이름}, ${k.us ? "미국 " : ""}${day(t.날짜)} 종가`, big: k.u ? `${nf(t.값)}원` : nf(t.값, 2), line: moved(t, k), way: t.하루 ? way(t.하루[0]) : "" } };
}
/* 고른 기간의 값과 날. 한 해까지는 날과 주, 그보다 길면 달마다의 끝 값 */
function piece(t, s) {
  const [k, n] = { "1개월": ["날", 0], "3개월": ["날", 0], "1년": ["주", 0], "5년": ["달", 61], "10년": ["달", 121], "전체": ["달", 0] }[s];
  let v = t[k], at = t.축[k].slice(-v.length);
  if (s === "1개월") { const d = new Date(at[at.length - 1] + "T00:00:00Z"), was = d.getUTCDate(); d.setUTCMonth(d.getUTCMonth() - 1); if (d.getUTCDate() !== was) d.setUTCDate(0); const from = d.toISOString().slice(0, 10), i = Math.max(0, at.findLastIndex(x => x <= from)); v = v.slice(i); at = at.slice(i); }
  if (n) { v = v.slice(-n); at = at.slice(-n); }
  return { v, at, x: k === "달" ? "month" : "dates" };
}
function draw(el, m, _, __, line) {
  const { path } = m, k = KIND[path], [id, t] = now(path), have = Object.keys(t.기간), s = have.includes(span) ? span : have.includes("1년") ? "1년" : have[have.length - 1], g = t.기간[s];
  const [p, v, hi, hiAt, lo, loAt] = g, on = d => id === "S&P 500" && d < "2020-08" ? `${day(d.slice(0, 7), 1)} 평균` : day(d), long = !/개월/.test(s);
  const say = `${s === "전체" ? `${day(id === "S&P 500" ? t.첫.slice(0, 7) : t.첫, 1)}부터 지금까지` : `${s} 사이`} ${v ? `${won(v, k)} ${v > 0 ? "올랐습니다" : "내렸습니다"}` : "그대로입니다"}. 가장 높았던 종가는 ${on(hiAt)} ${won(hi, k)}, 가장 낮았던 종가는 ${on(loAt)} ${won(lo, k)}입니다.`;
  const why = [s === "전체" && k.file && t.첫 < "2020-01-10" && "주가가 공개된 자료는 2020년부터입니다.", (s === "10년" || s === "전체") && id === "S&P 500" && "2020년 7월까지는 달마다의 평균입니다.", k.file === "s" && long && "주식을 쪼개거나 새로 찍은 때의 앞 값은 지금 기준으로 고쳤습니다.", k.file === "e" && long && "나눠 준 분배금은 넣지 않았습니다.", k.us && long && "환율은 넣지 않았습니다."].filter(Boolean).join(" ");
  const row = ([c, r]) => `<li><button type="button" data-c="${esc(c)}" aria-pressed="${c === id}"><span>${esc(r.이름)}</span><span>${k.u ? nf(r.값) : nf(r.값, 2)}</span><b class="${r.하루 ? way(r.하루[0]) : ""}">${r.하루 ? `${r.하루[1] > 0 ? "+" : r.하루[1] < 0 ? "−" : ""}${nf(r.하루[1], 2)}%` : "–"}</b></button></li>`;
  el.innerHTML = `<div class="trend"><div class="flow"><div class="spans n${have.length}" role="group" aria-label="기간">${have.map(h => `<button type="button" aria-pressed="${h === s}"><span>${h}</span><b class="${way(t.기간[h][0])}">${pct(t.기간[h][0])}</b></button>`).join("")}</div><div class="plot"></div><p class="over">${say}</p>${why ? `<p class="unit">${why}</p>` : ""}</div>
    <div class="quotes">${k.find ? `<label class="find"><span class="sr">${k.find}</span><input type="search" placeholder="${k.find}" autocomplete="off" enterkeyhint="search"></label><ol class="hits" hidden></ol>` : ""}<p class="unit"><span>${k.head}</span><span>하루 사이</span></p><ol>${list(path).map(row).join("")}</ol></div></div>`;
  const q = piece(t, s), color = getComputedStyle(document.documentElement).getPropertyValue(p < 0 ? "--down" : "--up").trim();
  line(el.querySelector(".plot"), { n: `${t.이름} ${s}`, u: k.u || "", s: [[t.이름, q.v]], x: q.x, lab: q.at, dd: k.u ? 0 : 2, base: q.v[0] }, color);
  el.querySelector(".spans").onclick = e => { const b = e.target.closest("button"); if (!b) return; span = b.firstChild.textContent; again(el, m, line, `.spans [aria-pressed="true"]`); };
  el.querySelector(".quotes").onclick = e => { const b = e.target.closest("[data-c]"); if (b) choose(path, b.dataset.c, b.dataset.n); };
  if (k.find) finder(el, path, k);
}
/* 기간만 바꾸면 머리의 값은 그대로이므로 그림만 다시 그린다 */
function again(el, m, line, focus) { draw(el, m, 0, 0, line); el.querySelector(focus).focus({ preventScroll: true }); }

/* 이름으로 찾기. 모든 이름은 처음 누를 때 받는다 */
function finder(el, path, k) {
  const box = el.querySelector(".find input"), out = el.querySelector(".hits"), flat = s => s.toLowerCase().replace(/\s/g, "");
  const show = () => {
    const w = flat(NICK[flat(box.value)] || box.value);
    out.hidden = !w;
    if (!w) return;
    if (!names) { out.innerHTML = '<li class="note">이름을 불러오는 중입니다.</li>'; return; }
    const all = names[k.key], hit = [...all.filter(r => flat(r[0]) === w), ...all.filter(r => flat(r[0]).startsWith(w) && flat(r[0]) !== w), ...all.filter(r => flat(r[0]).indexOf(w) > 0)].slice(0, 6);
    out.innerHTML = hit.map(([n, c]) => `<li><button type="button" data-c="${esc(c)}" data-n="1"><span>${esc(n)}</span></button></li>`).join("") || '<li class="note">그런 이름이 없습니다. 이름의 일부만 적어 보세요.</li>';
  };
  box.onfocus = () => { if (!names) get("names").then(r => { names = r; show(); }, () => { out.hidden = false; out.innerHTML = '<li class="note">이름을 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</li>'; }); };
  box.oninput = show;
  box.onkeydown = e => { if (e.key === "Enter" && !e.isComposing) { const b = out.querySelector("button"); if (b) b.click(); } };
}
let changed = () => {};
function choose(path, c, far) {
  const set = () => { chosen[path] = c; changed(); const b = document.querySelector('.quotes [aria-pressed="true"]'); if (b) b.focus({ preventScroll: true }); };
  if (!far || list(path).some(r => r[0] === c)) return set();
  const k = KIND[path];
  get(k.file + part(c)).then(r => { (found[path] ||= []).unshift([c, { 축: r.축, 날짜: r.날짜, ...r.종목[c] }]); found[path].length = Math.min(3, found[path].length); set(); },
    () => { const o = document.querySelector(".hits"); if (o) o.innerHTML = '<li class="note">값을 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</li>'; });
}
const load = () => get("first").then(r => { first = r; }, () => { first ||= null; });
return { has: p => p in KIND, waits: p => p in KIND && first === undefined, load, mode, draw, on: f => { changed = f; } };
})();
