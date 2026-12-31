"use strict";
/* 주식의 오르내림: 코스피 · 회사 · ETF · 미국 지수 가운데 하나를 골라, 하루 사이의 변화를 먼저 보이고 한 달부터 10년까지 기간을 바꿔 가며 본다.
   증권 앱에서 보는 차례를 따른다(우준 12/31 「전년대비 몇 퍼센트 딱 하나는 크게 궁금하지 않아서」).
   값은 part5_money/charts.py가 날마다 낸다: first.json(지수와 큰 열 곳), names.json(모든 이름), rank_s · rank_e.json(순위), s0~s63 · e0~e63(나머지 회사와 ETF). 그림은 view.js의 lineChart가 그린다. */
const Trend = (() => {
const BASE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/chart/";
const KIND = {
  "경제/주가지수": { key: "지수", of: ["코스피", "코스닥", "코스피 200"], head: "다른 지수" },
  "경제/미국 증시": { key: "지수", of: ["나스닥 100", "S&P 500", "다우", "필라델피아 반도체"], head: "다른 지수", us: 1 },
  "경제/회사 주가": { key: "회사", file: "s", head: "시가총액이 큰 회사", find: "다른 회사 찾기, 예: 카카오", u: "원", cap: "시가총액", it: "회사", n: "곳", all: "코스피와 코스닥" },
  "경제/ETF": { key: "ETF", file: "e", head: "순자산이 큰 ETF", find: "다른 ETF 찾기, 예: 나스닥", u: "원", cap: "순자산", it: "ETF", n: "개" }
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const nf = (v, d = 0) => Math.abs(v).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
const get = f => fetch(BASE + f + ".json").then(r => r.ok ? r.json() : Promise.reject(Error(r.status)));
let first, names, span = "1개월";
const NICK = { 네이버: "NAVER", 한전: "한국전력", 삼전: "삼성전자", 하닉: "SK하이닉스", 현차: "현대차", 엔솔: "LG에너지솔루션", 포스코: "POSCO", 삼바: "삼성바이오로직스" };  // 사람들이 부르는 이름
const chosen = {}, found = {}, shown = {};  // 갈래마다 고른 것과, 찾아서 더한 것, 아래 목록에 펼친 수

const pct = v => `${v > 0 ? "+" : v < 0 ? "−" : ""}${nf(v, Math.abs(v) >= 100 ? 0 : 1)}%`;
const way = v => v > 0 ? "up" : v < 0 ? "down" : "flat";
const day = (s, full) => `${full || s.slice(0, 4) !== String(new Date().getFullYear()) ? `${s.slice(0, 4)}년 ` : ""}${+s.slice(5, 7)}월${s.length > 7 ? ` ${+s.slice(8)}일` : ""}`;
const won = (v, k) => k.u ? `${nf(v, Number.isInteger(v) ? 0 : 2)}원` : nf(v, 2);
const part = c => [...c].reduce((a, x) => (a * 7 + x.charCodeAt(0)) % 64, 0);

/* 이 갈래에서 고를 수 있는 것 [[찾는 이름, 흐름]]. 찾아서 더한 것이 맨 앞에 온다 */
function list(path) {
  const k = KIND[path], box = first && first[k.key];
  if (!box) return [];
  const all = k.of ? k.of.filter(n => box[n]).map(n => [n, { ...box[n], 이름: n }]) : box.차례.map(c => [c, { 축: box.축, 날짜: box.날짜, ...box.종목[c] }]);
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
/* 순위: 큰 순, 많이 오른 순, 많이 내린 순, 거래대금 순. 머리에는 하루 사이에 오른 수를 적는다. 한 종목을 크게 내세우면 사라는 말로 읽힌다 */
const AGO = ["하루", "1개월", "3개월", "1년", "5년"], SMALL = 1000;  // 줄의 7번째 칸부터의 기간과, 작은 것으로 볼 크기(억 원). 답(analyst/ask)과 같은 기준이다
const board = {}, sorted = {};  // 받은 표와, 갈래마다 고른 순서
const eok = v => v >= 1e4 ? `${nf(v / 1e4, v >= 1e7 ? 0 : 1)}조 원` : `${nf(v, v && v < 10 ? 1 : 0)}억 원`;
function rank(path) {
  const k = KIND[path], b = first && k.file && first[k.key], c = b && b["하루 수"];
  if (!c) return null;
  const same = c[2] ? `, 그대로인 ${k.it}는 ${nf(c[2])}${k.n}` : "";
  return { n: "순위", k: "trend", rank: 1, path, top: { title: `하루 사이 오른 ${k.it}, ${day(b.날짜)} 종가`, big: `${nf(c[0])}${k.n}`, line: `${k.all ? `${k.all}에서 ` : ""}내린 ${k.it}는 ${nf(c[1])}${k.n}${same}입니다.${k.file === "e" ? " 레버리지와 인버스는 뺐습니다." : ""}` } };
}
function table(el, path) {
  const k = KIND[path], o = sorted[path] ||= { by: "cap", span: "하루", market: "전체", small: false, twice: false, n: 20 }, b = board[k.file];
  const pick = (name, now, of, cls) => `<div class="${cls}" role="group" aria-label="${name}">${of.map(([v, t]) => `<button type="button" data-k="${name}" data-v="${v}" aria-pressed="${v === now}">${t}</button>`).join("")}</div>`;
  const check = (key, t) => `<label><input type="checkbox" data-k="${key}"${o[key] ? " checked" : ""}>${t}</label>`;
  el.innerHTML = `<div class="board">${pick("순서", o.by, [["cap", `${k.cap}<span> 큰 순</span>`], ["up", "<span>많이 </span>오른 순"], ["down", "<span>많이 </span>내린 순"], ["paid", "거래대금<span> 큰 순</span>"]], "order")}
    ${pick("기간", o.span, AGO.map(a => [a, a]), "ago")}<div class="sieve">${k.file === "s" ? pick("시장", o.market, ["전체", "코스피", "코스닥"].map(a => [a, a]), "ago") : ""}${check("small", `작은 ${k.it}도 넣기`)}${k.file === "e" ? check("twice", "레버리지, 인버스도 넣기") : ""}</div>
    <div class="rows" aria-live="polite"></div></div>`;
  const out = el.querySelector(".rows");
  const fill = () => {
    const i = 6 + AGO.indexOf(o.span), move = o.by === "up" || o.by === "down";
    const all = board[k.file].줄.filter(r => (k.file === "e" ? o.twice || !r[2] : o.market === "전체" || r[2] === (o.market === "코스닥" ? 1 : 0)) && (o.small || r[4] >= SMALL) && r[5] && (!move || r[i] != null));
    const v = o.by === "cap" ? [...all].sort((x, y) => y[4] - x[4]) : o.by === "paid" ? [...all].sort((x, y) => y[5] - x[5]) : all.filter(r => o.by === "up" ? r[i] > 0 : r[i] < 0).sort((x, y) => o.by === "up" ? y[i] - x[i] : x[i] - y[i]);
    const sub = r => o.by === "paid" ? `거래대금 ${eok(r[5])}` : `${k.cap} ${eok(r[4])}`;
    const row = (r, n) => `<li><button type="button" data-c="${esc(r[0])}"><i>${n + 1}</i><span>${esc(r[1])}</span><small>${sub(r)}</small><span class="v">${nf(r[3], Number.isInteger(r[3]) ? 0 : 2)}</span><b class="${r[i] == null ? "" : way(r[i])}">${r[i] == null ? "–" : o.span === "하루" ? `${r[i] > 0 ? "+" : r[i] < 0 ? "−" : ""}${nf(r[i], 2)}%` : pct(r[i])}</b></button></li>`;
    const where = k.file === "s" ? o.market === "전체" ? "코스피와 코스닥의" : `${o.market}의` : "국내에 상장된", rule = [
      `${where} ${k.it} 가운데 ${o.small ? "" : `${k.cap}이 1,000억 원 이상이고 `}그날 거래된 ${nf(all.length)}${k.n}를 줄 세웠습니다.`.replace("곳를", "곳을"),
      !o.small && (k.file === "s" ? "작은 회사는 적은 돈으로도 값이 크게 움직여 뺐습니다." : "작은 ETF는 거래가 적어 종가가 제값과 어긋나는 날이 있어 뺐습니다."),
      k.file === "e" && !o.twice && "레버리지와 인버스도 뺐습니다.", o.span !== "하루" && k.file === "s" && "주식을 쪼개거나 새로 찍은 때의 앞 값은 지금 기준으로 고쳤습니다.", k.file === "e" && o.span === "하루" && "분배금을 나눠 준 날은 그만큼을 뺀 값과 비교했습니다.", o.span !== "하루" && k.file === "e" && "나눠 준 분배금은 넣지 않았습니다."].filter(Boolean).join(" ");
    out.innerHTML = `<p class="unit"><span>${day(board[k.file].날짜)} 종가(원)</span><span>${o.span} 사이</span></p><ol>${v.slice(0, o.n).map(row).join("") || `<li class="note">${o.by === "up" ? "오른" : "내린"} 것이 없습니다.</li>`}</ol>${v.length > o.n ? `<button type="button" class="longer">${Math.min(30, v.length - o.n)}${k.n} 더 보기</button>` : ""}<p class="unit rule">${rule}</p>`;
  };
  const ready = () => { if (el.contains(out)) fill(); };
  if (b) fill();
  else { out.innerHTML = '<span class="sk"></span>'; get(`rank_${k.file}`).then(r => { board[k.file] = r; ready(); }, () => { if (el.contains(out)) out.innerHTML = '<p class="note">순위를 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</p>'; }); }
  const again = () => { o.n = 20; if (board[k.file]) fill(); };
  el.querySelector(".board").onclick = e => {
    const t = e.target.closest("button");
    if (!t) return;
    if (t.dataset.k) {
      o[{ 순서: "by", 기간: "span", 시장: "market" }[t.dataset.k]] = t.dataset.v;
      for (const x of t.parentNode.children) x.setAttribute("aria-pressed", String(x === t));
      again();
    } else if (t.dataset.c) { if (o.span !== "하루") span = o.span; choose(path, t.dataset.c, 1, 0); }
    else if (t.matches(".longer")) { const at = o.n; o.n += 30; fill(); const next = out.querySelectorAll("li button")[at]; if (next) next.focus({ preventScroll: true }); }
  };
  el.querySelector(".board").onchange = e => { o[e.target.dataset.k] = e.target.checked; again(); };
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
  if (m.rank) return table(el, m.path);
  const { path } = m, k = KIND[path], [id, t] = now(path), have = Object.keys(t.기간), s = have.includes(span) ? span : have[have.length - 1], g = t.기간[s];
  const [p, v, hi, hiAt, lo, loAt] = g, on = d => id === "S&P 500" && d < "2020-08" ? `${day(d.slice(0, 7), 1)} 평균` : day(d), long = !/개월/.test(s);
  const say = `${s === "전체" ? `${day(id === "S&P 500" ? t.첫.slice(0, 7) : t.첫, 1)}부터 지금까지` : `${s} 사이`} ${v ? `${won(v, k)} ${v > 0 ? "올랐습니다" : "내렸습니다"}` : "그대로입니다"}. 가장 높았던 종가는 ${on(hiAt)} ${won(hi, k)}, 가장 낮았던 종가는 ${on(loAt)} ${won(lo, k)}입니다.`;
  const why = [s === "전체" && k.file && t.첫 < "2020-01-10" && "주가가 공개된 자료는 2020년부터입니다.", (s === "10년" || s === "전체") && id === "S&P 500" && "2020년 7월까지는 달마다의 평균입니다.", k.file === "s" && long && "주식을 쪼개거나 새로 찍은 때의 앞 값은 지금 기준으로 고쳤습니다.", t.분배락 && "이날은 분배금을 나눠 주는 날이어서, 하루의 변화는 그만큼을 뺀 값과 비교했습니다.", k.file === "e" && long && "나눠 준 분배금은 넣지 않았습니다.", k.us && long && "환율은 넣지 않았습니다."].filter(Boolean).join(" ");
  const row = ([c, name, v, p]) => `<li><button type="button" data-c="${esc(c)}" data-n="1" aria-pressed="${c === id}"><span>${esc(name)}</span><span>${k.u ? nf(v) : nf(v, 2)}</span><b class="${p == null ? "" : way(p)}">${p == null ? "–" : `${p > 0 ? "+" : p < 0 ? "−" : ""}${nf(p, 2)}%`}</b></button></li>`;
  const mine = list(path), brief = ([c, r]) => [c, r.이름, r.값, r.하루 && r.하루[1]];
  /* 아래 목록. 「더 보기」를 누르면 순위의 표를 받아 모든 회사를 큰 차례로 잇는다 */
  const rows = () => {
    const b = shown[path] && board[k.file];
    if (!b) return mine.map(brief);
    const top = b.줄.slice(0, shown[path]).map(r => [r[0], r[1], r[3], r[6]]);
    return [...mine.filter(r => !top.some(t => t[0] === r[0])).map(brief), ...top];
  };
  const rest = () => !rank(path) ? "" : shown[path] && board[k.file] ? shown[path] < board[k.file].줄.length ? `<button type="button" class="longer" data-m="1">${Math.min(30, board[k.file].줄.length - shown[path])}${k.n} 더 보기(모두 ${nf(board[k.file].줄.length)}${k.n})</button>` : "" : `<button type="button" class="longer" data-m="1">${k.it} 더 보기</button>`;
  el.innerHTML = `<div class="trend"><div class="choose">${k.find ? `<label class="find"><span class="sr">${k.find}</span><input type="search" placeholder="${k.find}" autocomplete="off" enterkeyhint="search"></label><ol class="hits" hidden></ol>` : ""}<div class="names" role="group" aria-label="${k.it || "지수"} 고르기">${mine.map(([c, r]) => `<button type="button" data-c="${esc(c)}" aria-pressed="${c === id}">${esc(r.이름)}</button>`).join("")}</div></div><div class="flow"><div class="spans n${have.length}" role="group" aria-label="기간">${have.map(h => `<button type="button" aria-pressed="${h === s}"><span>${h}</span><b class="${way(t.기간[h][0])}">${pct(t.기간[h][0])}</b></button>`).join("")}</div><div class="plot"></div><p class="over">${say}</p>${why ? `<p class="unit">${why}</p>` : ""}</div>
    <div class="quotes"><p class="unit"><span>${k.head}</span><span>하루 사이</span></p><ol>${rows().map(row).join("")}</ol><p class="ways"><span class="rest">${rest()}</span>${rank(path) ? '<button type="button" class="longer">많이 오른 순, 내린 순으로 보기</button>' : ""}</p></div></div>`;
  const strip = el.querySelector(".names"), held = strip.querySelector('[aria-pressed="true"]');
  if (held) strip.scrollLeft = held.offsetLeft - strip.offsetLeft - 60;  // 옆으로 미는 줄에서 고른 이름이 보이게 한다
  const q = piece(t, s), color = getComputedStyle(document.documentElement).getPropertyValue(p < 0 ? "--down" : "--up").trim();
  line(el.querySelector(".plot"), { n: `${t.이름} ${s}`, u: k.u || "", s: [[t.이름, q.v]], x: q.x, lab: q.at, dd: k.u ? 0 : 2, base: q.v[0] }, color);
  el.querySelector(".spans").onclick = e => { const b = e.target.closest("button"); if (!b) return; span = b.firstChild.textContent; again(el, m, line, `.spans [aria-pressed="true"]`); };
  const more = () => {
    const at = el.querySelectorAll(".quotes li").length;
    shown[path] = (shown[path] || mine.length) + 30;
    el.querySelector(".quotes ol").innerHTML = rows().map(row).join("");
    el.querySelector(".rest").innerHTML = rest();
    const next = el.querySelectorAll(".quotes li button")[at];
    if (next) next.focus({ preventScroll: true });
  };
  el.querySelector(".trend").onclick = e => {
    const b = e.target.closest("[data-c]"), l = e.target.closest(".longer");
    if (b) return choose(path, b.dataset.c, b.dataset.n);
    if (!l) return;
    if (!l.dataset.m) return changed(1);
    if (board[k.file]) return more();
    l.textContent = "불러오는 중";
    get(`rank_${k.file}`).then(r => { board[k.file] = r; if (el.contains(l)) more(); }, () => { l.textContent = "받지 못했습니다. 다시 받기"; });
  };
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
    const all = names[k.key], hit = [...all.filter(r => flat(r[0]) === w), ...all.filter(r => flat(r[0]).startsWith(w) && flat(r[0]) !== w), ...all.filter(r => flat(r[0]).indexOf(w) > 0)].slice(0, 8);
    out.innerHTML = hit.map(([n, c]) => `<li><button type="button" data-c="${esc(c)}" data-n="1"><span>${esc(n)}</span></button></li>`).join("") || '<li class="note">그런 이름이 없습니다. 이름의 일부만 적어 보세요.</li>';
  };
  box.onfocus = () => { if (!names) get("names").then(r => { names = r; show(); }, () => { out.hidden = false; out.innerHTML = '<li class="note">이름을 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</li>'; }); };
  box.oninput = show;
  box.onkeydown = e => { if (e.key === "Enter" && !e.isComposing) { const b = out.querySelector("button"); if (b) b.click(); } };
}
let changed = () => {};  // 다시 그리게 한다. 수를 주면 그 번째 보는 법으로 옮긴다
function choose(path, c, far, to) {
  const set = () => { chosen[path] = c; changed(to); if (to != null) return; const b = document.querySelector('.names [aria-pressed="true"]'), v = document.getElementById("view"); if (v.getBoundingClientRect().top < 0) v.scrollIntoView(); if (b) b.focus({ preventScroll: true }); };  // 아래 목록에서 골라도 바뀐 그래프가 보이게 위로 올린다
  if (!far || list(path).some(r => r[0] === c)) return set();
  const k = KIND[path];
  get(k.file + part(c)).then(r => { (found[path] ||= []).unshift([c, { 축: r.축, 날짜: r.날짜, ...r.종목[c] }]); found[path].length = Math.min(3, found[path].length); set(); },
    () => { const o = document.querySelector(".hits, .board .rows"); if (o) o.innerHTML = '<li class="note">값을 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</li>'; });
}
const load = () => get("first").then(r => { first = r; }, () => { first ||= null; });
return { has: p => p in KIND, waits: p => p in KIND && first === undefined, load, mode, rank, draw, on: f => { changed = f; } };
})();
