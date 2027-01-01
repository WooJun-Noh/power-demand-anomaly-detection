"use strict";
/* 주식의 오르내림: 코스피 · 회사 · ETF · 미국 지수 가운데 하나를 골라, 하루 사이의 변화를 먼저 보이고 한 달부터 10년까지 기간을 바꿔 가며 본다.
   증권 앱에서 보는 차례를 따른다(우준 12/31 「전년대비 몇 퍼센트 딱 하나는 크게 궁금하지 않아서」).
   값은 part5_money/charts.py가 날마다 낸다: first.json(지수와 큰 열 곳), names.json(모든 이름), rank_s · rank_e.json(순위), s0~s63 · e0~e63(나머지 회사와 ETF). 그림은 view.js의 lineChart가 그린다. */
const Trend = (() => {
const BASE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/dashboard/chart/";
const KIND = {
  "경제/주가지수": { key: "지수", of: ["코스피", "코스닥", "코스피 200"], head: "지수" },
  "경제/미국 증시": { key: "지수", of: ["나스닥 100", "S&P 500", "다우", "필라델피아 반도체"], head: "지수", us: 1 },
  "경제/회사 주가": { key: "회사", file: "s", head: "시가총액이 큰 회사", find: "이름으로 찾기, 예: 카카오", u: "원", cap: "시가총액", it: "회사", n: "곳", all: "코스피와 코스닥" },
  "경제/ETF": { key: "ETF", file: "e", head: "순자산이 큰 ETF", find: "이름으로 찾기, 예: 나스닥", u: "원", cap: "순자산", it: "ETF", n: "개" }
};
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const nf = (v, d = 0) => Math.abs(v).toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
const get = f => fetch(BASE + f + ".json").then(r => r.ok ? r.json() : Promise.reject(Error(r.status)));
let first, names, span = "1개월";
const NICK = { 네이버: "NAVER", 한전: "한국전력", 삼전: "삼성전자", 하닉: "SK하이닉스", 현차: "현대차", 엔솔: "LG에너지솔루션", 포스코: "POSCO", 삼바: "삼성바이오로직스" };  // 사람들이 부르는 이름
const chosen = {}, found = {};  // 갈래마다 고른 것과, 큰 열 곳 말고 골라서 받은 것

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
/* 고른 회사와 ETF의 앞날: 한 주, 한 달, 석 달 뒤의 값 하나와 범위. 회사는 part6_ahead/price.py, ETF는 funds.py가 낸다. 지수는 analyst/ahead.py가 낸다 */
const given = {};  // 갈래마다 analyst/ahead.py가 낸 지수의 앞날
const will = {};  // 회사(s)와 ETF(e)마다의 예상. 그래프와 함께 받아, 줄이 뒤늦게 늘어나 아래가 밀리는 일이 없게 한다
const mine = (k, id, t) => will[k.file] && (k.file === "s" ? will.s.회사[t.이름] : will.e.ETF[id]);
function outlook(path, id, t) {
  const k = KIND[path], far = (n, m = 0) => { const d = new Date(t.날짜 + "T00:00:00Z"); if (m) { const was = d.getUTCDate(); d.setUTCMonth(d.getUTCMonth() + m); if (d.getUTCDate() !== was) d.setUTCDate(0); } d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  let o = null;
  if (k.of) {  // 지수: 달마다의 예상(part6_ahead/lines.py). 그 달의 지금 값에 견준 비율로 옮겨, 그날의 종가에 잇는다
    const x = given[path] && given[path].find(x => x.이름 === id && x.그림), g = x && x.그림, was = g && g.지난[g.지난.length - 1];
    if (was) o = { 근거: x.근거, 곁: x.곁, 끝: g.앞.map((_, i) => far(0, i + 1)), 앞: g.앞.map(r => r.map(v => v == null ? null : v / was * t.값)) };
  } else {
    const w = mine(k, id, t), f = w && will[k.file], at = f ? f.끝.map((_, i) => i).filter(i => f.끝[i] > t.날짜) : [];
    const won = at.map(i => [i, (f.안 || [])[i]]).filter(x => x[1]), thin = won.some(x => x[1] < .7) ? ` 지난 시험에서 실제 값이 이런 범위에 든 것은 ${won.map(([i, v]) => `${["한 주", "한 달", "석 달"][i]} 뒤 ${Math.round(v * 100)}%`).join(", ")}였습니다.` : "";
    if (at.length && t.값 / w.지금 > .6 && t.값 / w.지금 < 1.6) o = { 근거: k.file === "s" ? "모델" : "흐름", 곁: k.file === "s" ? `${day(f.날)} 종가와 재무제표, 기사, 환율, 금리를 함께 보고 냈습니다.${thin}` : `지난 세 해의 꾸준한 흐름을 이은 값입니다.${thin}`, 끝: at.map(i => f.끝[i]), 앞: at.map(i => w.앞[i]) };
  }
  if (!o) return null;
  const days = s => (Date.parse(s) - Date.parse(t.날짜)) / 864e5, room = { "1개월": 32, "3개월": 94 }[span] || 1e4, i = Math.max(0, o.끝.findLastIndex(s => days(s) <= room)), [m, lo, hi] = o.앞[i], c = v => { const s = 10 ** Math.max(0, Math.floor(Math.log10(v)) - 3); return nf(Math.round(v / s) * s); }, u = k.u || "";
  return { ...o, 색: o.근거 === "모델" ? `var(--${(t.기간[span] || [0])[0] < 0 ? "down" : "up"})` : "", 이름: t.이름, 몇째: i, 끝말: day(o.끝[i]), 말: m == null ? `${c(lo)}~${c(hi)}${u}` : `${c(m)}${u}쯤`, 폭: m == null ? "" : `${c(lo)}~${c(hi)}${u}`, 글: `${day(o.끝[i])}에는 ${m == null ? `${c(lo)}~${c(hi)}${u} 사이일` : `${c(m)}${u}쯤일`} 것으로 봅니다.` };
}
/* 종가 뒤에 이을 자리: 가로축에 더할 날과, 그날마다의 [가운데, 아래, 위]. 예상한 날 사이는, 가운데는 곧게, 폭은 지난 날수의 제곱근으로 넓어지게 잇는다 */
function onward(t, q, o) {
  const from = Date.parse(t.날짜), at = o.끝.slice(0, o.몇째 + 1).map(s => Date.parse(s)), last = at[at.length - 1], lab = [], val = [], monthly = q.x === "month";
  const point = ms => {
    const i = Math.max(0, at.findIndex(a => a >= ms)), a = i ? at[i - 1] : from, p = i ? o.앞[i - 1] : [t.값, t.값, t.값], n = o.앞[i], f = (ms - a) / (at[i] - a), mid = (r, j) => r[0] ?? (r[1] + r[2]) / 2, c = mid(p) + (mid(n) - mid(p)) * f, w = i ? f : Math.sqrt(f), side = j => c + (p[j] - mid(p)) + ((n[j] - mid(n)) - (p[j] - mid(p))) * w;
    return [n[0] == null ? null : c, side(1), side(2)];
  };
  if (monthly) o.끝.slice(0, o.몇째 + 1).forEach((s, i) => { lab.push(s.slice(0, 7)); val.push(o.앞[i]); });
  else for (let ms = from + 864e5 * (q.week ? 7 : 1); ; ms += 864e5 * (q.week ? 7 : 1)) { const e = Math.min(ms, last), w = new Date(e).getUTCDay(); if (q.week || e === last || w % 6) { lab.push(new Date(e).toISOString().slice(0, 10)); val.push(point(e)); } if (ms >= last) break; }
  return { lab, val };
}
/* view.js의 보는 법 하나. 자료를 받지 못했으면 없는 것으로 친다 */
function mode(path, rows) {
  if (rows) given[path] = rows;
  const r = first && now(path), k = KIND[path];
  if (!r) return null;
  const t = r[1];
  return { n: "오르내림", k: "trend", path, top: { title: `${t.이름}, ${k.us ? "미국 " : ""}${day(t.날짜)} 종가`, swap: path, name: t.이름, big: k.u ? `${nf(t.값)}원` : nf(t.값, 2), line: moved(t, k), way: t.하루 ? way(t.하루[0]) : "", next: outlook(path, r[0], t) } };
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
  return { v, at, x: k === "달" ? "month" : "dates", week: k === "주" };
}
function draw(el, m, _, __, line) {
  if (m.rank) return table(el, m.path);
  const { path } = m, k = KIND[path], [id, t] = now(path), have = Object.keys(t.기간), s = have.includes(span) ? span : have[have.length - 1], g = t.기간[s];
  const [p, v, hi, hiAt, lo, loAt] = g, on = d => id === "S&P 500" && d < "2020-08" ? `${day(d.slice(0, 7), 1)} 평균` : day(d), long = !/개월/.test(s);
  const say = `${s === "전체" ? `${day(id === "S&P 500" ? t.첫.slice(0, 7) : t.첫, 1)}부터 지금까지` : `${s} 사이`} ${v ? `${won(v, k)} ${v > 0 ? "올랐습니다" : "내렸습니다"}` : "그대로입니다"}. 가장 높았던 종가는 ${on(hiAt)} ${won(hi, k)}, 가장 낮았던 종가는 ${on(loAt)} ${won(lo, k)}입니다.`;
  const why = [s === "전체" && k.file && t.첫 < "2020-01-10" && "주가가 공개된 자료는 2020년부터입니다.", (s === "10년" || s === "전체") && id === "S&P 500" && "2020년 7월까지는 달마다의 평균입니다.", k.file === "s" && long && "주식을 쪼개거나 새로 찍은 때의 앞 값은 지금 기준으로 고쳤습니다.", t.분배락 && "이날은 분배금을 나눠 주는 날이어서, 하루의 변화는 그만큼을 뺀 값과 비교했습니다.", k.file === "e" && long && "나눠 준 분배금은 넣지 않았습니다.", k.us && long && "환율은 넣지 않았습니다."].filter(Boolean).join(" ");
  el.innerHTML = `<div class="trend"><div class="flow"><div class="spans n${have.length}" role="group" aria-label="기간">${have.map(h => `<button type="button" aria-pressed="${h === s}"><span>${h}</span><b class="${way(t.기간[h][0])}">${pct(t.기간[h][0])}</b></button>`).join("")}</div><div class="plot"></div><p class="over">${say}</p>${why ? `<p class="unit">${why}</p>` : ""}</div></div>`;
  const q = piece(t, s), color = getComputedStyle(document.documentElement).getPropertyValue(p < 0 ? "--down" : "--up").trim();
  const o = outlook(path, id, t), go = o && onward(t, q, o), n = q.v.length, pad = go ? go.lab.map(() => null) : [], ahead = go ? [...Array(n - 1).fill(null), q.v[n - 1]] : [], mid = go && go.val.some(r => r[0] != null), plain = o && o.근거 !== "모델", was = before(k, id, q);
  line(el.querySelector(".plot"), { n: `${t.이름} ${s}`, u: k.u || "", s: [[t.이름, [...q.v, ...pad]], ...(was ? [["한 달 앞서 냈을 예상", [...was, ...pad], "p"]] : []), ...(mid ? [["예상", [...ahead, ...go.val.map(r => r[0])], "d"]] : [])], x: q.x, lab: [...q.at, ...(go ? go.lab : [])], dd: k.u ? 0 : Math.abs(t.값) >= 1000 ? 0 : 1, base: q.v[0],
    ...(go ? { hue: 1, plain, band: [1, 2].map(j => [...ahead, ...go.val.map(r => r[j])]), mark: n + pad.length - 1, near: 4, now: n - 1, nowt: "지금", keys: [["real", "종가"], ...(was ? [["p", "한 달 앞서 냈을 예상"]] : []), ...(mid ? [["d", plain ? "예상" : "직접 만든 모델의 예상"]] : []), ["band", mid ? "범위" : plain ? "지난 움직임으로 본 범위(모델 아님)" : "직접 만든 모델이 본 범위"]] } : {}) }, color);
  if (go) el.querySelector(".plot").insertAdjacentHTML("beforeend", `<p class="unit">${mid && !plain ? "직접 만든 모델의 " : ""}예상치일 뿐이고, 사거나 팔라는 뜻이 아닙니다.${o.곁 ? ` ${esc(o.곁.replace(/^직접 만든 모델의 예상치일 뿐입니다\. /, ""))}` : ""}</p>`);
  lately(el.querySelector(".flow"), k, t);
  proof(el.querySelector(".flow"), k, id, t, () => draw(el, m, 0, 0, line));
  el.querySelector(".spans").onclick = e => { const b = e.target.closest("button"); if (!b) return; span = b.firstChild.textContent; again(el, m, line, `.spans [aria-pressed="true"]`); told(outlook(path, id, t)); };
}
/* 한 달 앞서 냈던 예상을 지난 값 위에 겹친다. 예상한 날 사이는 곧게 잇는다. 한 해가 안 되는 기간에는 점이 몇 개뿐이라 그리지 않는다 */
function before(k, id, q) {
  const r = k.file === "s" && (q.week || q.x === "month") && (kept[part(id)] || {})[id];
  if (!r || r.length < 3) return null;
  const e = r.map(x => [Date.parse(x[1]), x[2]]), month = q.x === "month", by = new Map(r.map(x => [x[1].slice(0, 7), x[2]]));
  const v = q.at.map(d => { if (month) return by.get(d.slice(0, 7)) ?? null; const t = Date.parse(d), i = e.findIndex(x => x[0] >= t); return i < 0 || !i && e[0][0] !== t ? null : e[i][0] === t ? e[i][1] : e[i - 1][1] + (e[i][1] - e[i - 1][1]) * (t - e[i - 1][0]) / (e[i][0] - e[i - 1][0]); });
  const at = v.flatMap((x, i) => x == null ? [] : [i]);
  for (let j = 1; j < at.length; j++) for (let i = at[j - 1] + 1; i < at[j]; i++) v[i] = v[at[j - 1]] + (v[at[j]] - v[at[j - 1]]) * (i - at[j - 1]) / (at[j] - at[j - 1]);  // 한 달에 두 번이 들어 건너뛴 달
  return at.length > 2 ? v : null;
}
/* 그래프 아래: 최근 30일 기사에서 찾은, 그 회사에 있었던 일(part5_money/happened.py). 종류를 누르면 그것만 본다. 기사 제목을 그대로 보이고 원문으로 잇는다. 주가의 까닭이라고 적지 않는다 */
let events;
function lately(el, k, t) {
  if (k.file !== "s") return;
  el.insertAdjacentHTML("beforeend", '<section class="lately"><h3>최근 한 달에 있었던 일</h3><div><span class="sk"></span></div></section>');
  const out = el.querySelector(".lately div"), web = u => /^https:\/\//.test(u) ? u : "";
  let only = "", n = 4;
  const show = () => {
    const by = new Map();  // 일 하나: 종류와 번호가 같은 기사들. 새 기사가 앞에 온다
    for (const r of events.회사[t.이름] || events.회사[t.이름.replace(/\d?우[A-C]?$/, "")] || []) { const id = `${r[0]} ${r[1]}`; by.set(id, [...(by.get(id) || []), r]); }
    const all = [...by.values()], kinds = {};
    if (!all.length) { out.innerHTML = '<p class="unit">수주, 소송, 투자 같은 일을 다룬 기사를 찾지 못했습니다. 모든 기사를 모으는 것은 아니어서, 없었다는 뜻은 아닙니다.</p>'; return; }
    for (const [[kind]] of all) kinds[kind] = (kinds[kind] || 0) + 1;
    const v = all.filter(g => !only || g[0][0] === only);
    out.innerHTML = `<div class="ago" role="group" aria-label="일의 종류">${Object.entries(kinds).sort((a, b) => b[1] - a[1]).map(([kind, c]) => `<button type="button" data-v="${esc(kind)}" aria-pressed="${kind === only}">${esc(kind)} ${c}건</button>`).join("")}</div>
      <ul class="news">${v.slice(0, n).map(g => `<li><a href="${esc(web(g[0][5]))}" target="_blank" rel="noopener noreferrer">${esc(g[0][4])}</a><small>${esc(g[0][3])}, ${day(g[0][2])}${g.length > 1 ? `, 같은 일의 기사 ${g.length - 1}개 더` : ""}</small></li>`).join("")}</ul>${v.length > n ? `<button type="button" class="longer">${v.length - n}건 더 보기</button>` : ""}
      <p class="unit">AI가 기사 제목만 읽고 나누고 세어서 틀릴 수 있습니다. 주가가 움직인 까닭이라는 뜻은 아닙니다. 기사는 <a href="https://www.gdeltproject.org/" target="_blank" rel="noopener noreferrer">GDELT Project</a>가 모은 것이고, 모든 기사가 있지는 않습니다.</p>`;
  };
  out.onclick = e => {
    const b = e.target.closest("button");
    if (!b) return;
    const at = n;
    if (b.matches(".longer")) n = 1e3; else { only = only === b.dataset.v ? "" : b.dataset.v; n = 4; }
    show();
    const to = b.matches(".longer") ? out.querySelectorAll(".news a")[at] : [...out.querySelectorAll(".ago button")].find(x => x.dataset.v === b.dataset.v);
    if (to) to.focus({ preventScroll: true });
  };
  if (events) show();
  else fetch(BASE.replace("dashboard/chart/", "ask/firm_events.json")).then(r => r.ok ? r.json() : Promise.reject(Error(r.status))).then(r => { events = r; if (el.contains(out)) show(); }, () => { if (el.contains(out)) out.parentNode.remove(); });
}
/* 그래프 아래: 무엇이 예상을 얼마나 움직였는지와, 지난 예상이 맞았는지. 회사만 있다 */
const WHY = { "주가 흐름": "주가 흐름", 재무제표: "재무제표", 기사: "최근 기사", "시장과 환율": "시장, 환율, 금리", 평소: "비슷한 크기 회사의 평소" }, kept = {};  // kept: 회사 묶음마다의 지난 예상(ask/price)
function proof(el, k, id, t, redraw) {
  const w = mine(k, id, t), f = will[k.file];
  if (k.file !== "s" || !w) return;
  const top = Math.max(...w.까닭.map(Math.abs), .1), neg = w.까닭.some(v => v < 0), z = neg ? 50 : 0, sum = Math.round((w.앞[1][0] / w.지금 - 1) * 1000) / 10, b = w.되짚음;
  const bars = f.재료.map((n, i) => [WHY[n] || n, w.까닭[i]]).map(([n, v]) => `<div><span>${n}</span><i><u class="${way(v)}" style="left:${v < 0 ? z - Math.abs(v) / top * 50 : z}%;width:${Math.max(.6, Math.abs(v) / top * (neg ? 50 : 100))}%"></u></i><b>${pct(v)}</b></div>`).join("");
  const than = b && (b[2] < b[3] - .05 ? "그대로일 것이라고만 한 것보다 덜 빗나갔습니다" : b[2] > b[3] + .05 ? "그대로일 것이라고만 한 것보다 더 빗나갔습니다" : "그대로일 것이라고만 한 것과 같습니다");
  el.insertAdjacentHTML("beforeend", `<div class="proof"><section><h3>한 달 뒤 예상을 움직인 것</h3><div class="why">${bars}</div><p class="unit">모두 더하면 ${pct(sum)}, ${nf(w.앞[1][0])}원입니다. ${w.까닭[2] === 0 ? "최근 한 달 사이 이 회사 이름이 든 기사가 거의 없어 기사는 보태지 않았습니다." : ""}</p></section>
    <section><h3>지난 예상이 맞았나</h3>${b ? `<p>${nf(b[0])}번 가운데 오르내림을 ${nf(b[1])}번 맞혔습니다. 값은 평균 ${nf(b[2], 1)}% 빗나가, ${than}(${nf(b[3], 1)}%).</p>` : ""}<div class="past"><span class="sk"></span></div></section></div>`);
  const out = el.querySelector(".past"), n = part(id);
  let all = 0;
  const show = () => {
    const r = [...(kept[n][id] || [])].reverse(), head = r.some(x => x[5]);
    out.innerHTML = r.length ? `<table><thead><tr><th>이날의 값</th><th>한 달 앞선 예상</th><th>실제</th><th>빗나감</th><th>방향</th></tr></thead><tbody>${(all ? r : r.slice(0, 6)).map(([, e, g, y, hit]) => `<tr><td>${e.slice(0, 4) === t.날짜.slice(0, 4) ? day(e) : day(e, 1)}</td><td>${nf(g)}</td><td>${nf(y)}</td><td>${nf((Math.max(g, y) / Math.min(g, y) - 1) * 100, 1)}%</td><td${hit ? "" : ' class="off"'}>${hit ? "맞힘" : "틀림"}</td></tr>`).join("")}</tbody></table>${r.length > 6 && !all ? `<button type="button" class="longer">${r.length - 6}번 더 보기</button>` : ""}${head ? '<p class="unit">2026년까지의 것은 그때까지의 자료만으로 배워 지난 때로 되짚어 본 시험입니다. 그 뒤는 미리 내고 고치지 않은 예상입니다.</p>' : ""}` : '<p class="unit">한 달이 지난 예상이 아직 없습니다. 2027년 1월 말부터 여기에 적습니다.</p>';
    const more = out.querySelector(".longer");
    if (more) more.onclick = () => { all = 1; show(); };
  };
  if (kept[n]) show();
  else fetch(BASE.replace("dashboard/chart/", `ask/price/s${n}.json`)).then(r => r.ok ? r.json() : Promise.reject(Error(r.status))).then(r => { kept[n] = r; if (!el.contains(out)) return; if (before(k, id, piece(t, span in t.기간 ? span : Object.keys(t.기간).pop()))) redraw(); else show(); }, () => { if (el.contains(out)) out.innerHTML = '<p class="unit">지난 예상을 받지 못했습니다.</p>'; });
}
/* 기간만 바꾸면 머리의 값은 그대로이므로 그림만 다시 그린다 */
function again(el, m, line, focus) { draw(el, m, 0, 0, line); el.querySelector(focus).focus({ preventScroll: true }); }

/* 큰 값 위의 이름을 누르면 열리는 고르는 창(우준 12/31 「181,100원 위에 있는 삼성전자를 눌렀을 때 변경할 수 있게」). 휴대폰은 아래에서 올라오고, 넓으면 이름 아래에 뜬다.
   순위의 표로 모든 회사를 큰 차례로 잇되, 아래로 밀 때마다 예순 곳씩 그린다. 이름을 적으면 그 자리에서 거른다 */
let box;
function open(path, by) {
  const k = KIND[path], id = now(path)[0], flat = s => s.toLowerCase().replace(/\s/g, "");
  if (!box) {
    box = document.createElement("dialog");
    box.className = "picker";
    document.body.append(box);
    box.addEventListener("click", e => { if (e.target === box) box.close(); });  // 창 바깥
  }
  box.setAttribute("aria-label", `${k.it || "지수"} 고르기`);
  box.innerHTML = `<div class="in"><div class="bar"><h2 tabindex="-1">${k.it || "지수"} 고르기</h2><button type="button" class="shut">닫기</button></div>
    ${k.find ? `<input type="search" aria-label="${k.find}" placeholder="${k.find}" autocomplete="off" enterkeyhint="search">` : ""}<p class="unit"><span>${k.head}</span><span>하루 사이</span></p><ol></ol></div>`;
  const ol = box.querySelector("ol"), input = box.querySelector("input"), head = box.querySelector(".unit span");
  const row = ([c, name, v, p]) => `<li><button type="button" data-c="${esc(c)}"${c === id ? ' aria-current="true"' : ""}><span>${esc(name)}</span><span>${v == null ? "" : k.u ? nf(v) : nf(v, 2)}</span><b class="${p == null ? "" : way(p)}">${p == null ? "" : `${p > 0 ? "+" : p < 0 ? "−" : ""}${nf(p, 2)}%`}</b></button></li>`;
  const note = t => { ol.innerHTML = `<li class="note">${t}</li>`; };
  let all = [], n = 0;
  const grow = () => { if (n < all.length) { ol.insertAdjacentHTML("beforeend", all.slice(n, n += 60).map(row).join("")); } };
  const fill = () => {
    const w = input ? flat(NICK[flat(input.value)] || input.value) : "", b = board[k.file], big = b ? b.줄.map(r => [r[0], r[1], r[3], r[6]]) : list(path).map(([c, r]) => [c, r.이름, r.값, r.하루 && r.하루[1]]);
    head.textContent = w ? "찾은 것" : k.head;
    if (w && !names) return note("이름을 불러오는 중입니다.");
    if (w) {
      const at = new Map(big.map(r => [r[0], r])), hit = names[k.key].filter(r => flat(r[0]).includes(w)), order = r => flat(r[0]) === w ? 0 : flat(r[0]).startsWith(w) ? 1 : 2;
      all = hit.sort((x, y) => order(x) - order(y)).map(([name, c]) => at.get(c) || [c, name]);
    } else all = big;
    ol.innerHTML = ""; ol.scrollTop = n = 0;
    grow();
    if (!all.length) note("그런 이름이 없습니다. 이름의 일부만 적어 보세요.");
  };
  fill();
  ol.onscroll = () => { if (ol.scrollTop + ol.clientHeight > ol.scrollHeight - 400) grow(); };
  if (k.file && !board[k.file]) get(`rank_${k.file}`).then(r => { board[k.file] = r; if (ol.isConnected) fill(); }, () => {});  // 받지 못하면 큰 열 곳과 찾기만 쓴다
  if (k.find && !names) get("names").then(r => { names = r; if (ol.isConnected && input.value) fill(); }, () => { if (ol.isConnected && input.value) note("이름을 받지 못했습니다. 닫았다가 다시 열어 보세요."); });
  if (input) { input.oninput = fill; input.onkeydown = e => { if (e.key === "Enter" && !e.isComposing) { const b = ol.querySelector("button"); if (b) b.click(); } }; }
  box.querySelector(".in").onclick = e => { const b = e.target.closest("[data-c]"); if (b) choose(path, b.dataset.c, 1); else if (e.target.closest(".shut")) box.close(); };
  const at = by.getBoundingClientRect();
  box.style.setProperty("--x", `${at.left}px`); box.style.setProperty("--y", `${at.bottom + 10}px`);
  box.showModal();
  (input && matchMedia("(hover: hover)").matches ? input : box.querySelector("h2")).focus();  // 휴대폰에서 자판이 목록을 가리지 않게 한다
}
document.addEventListener("click", e => { const b = e.target.closest(".swap"); if (b && first) open(b.dataset.path, b); });
let told = () => {};  // 기간을 바꾸면 그 기간에 맞는 앞날의 짧은 값도 바꾼다
let changed = () => {};  // 다시 그리게 한다. 수를 주면 그 번째 보는 법으로 옮긴다
function choose(path, c, far, to) {
  const set = () => {
    chosen[path] = c;
    if (box && box.open) box.close();
    changed(to);
    if (to != null) return;
    const v = document.getElementById("view"), b = document.querySelector("#head .swap");
    if (v.getBoundingClientRect().top < 0) v.scrollIntoView();
    if (b) b.focus({ preventScroll: true });
  };
  if (!far || list(path).some(r => r[0] === c)) return set();
  const k = KIND[path];
  get(k.file + part(c)).then(r => { (found[path] ||= []).unshift([c, { 축: r.축, 날짜: r.날짜, ...r.종목[c] }]); found[path].length = Math.min(3, found[path].length); set(); },
    () => { const o = document.querySelector("dialog[open] ol, .board .rows"); if (o) o.innerHTML = '<li class="note">값을 받지 못했습니다. 잠시 뒤에 다시 해 보세요.</li>'; });
}
const load = () => Promise.all([get("first"), ...[["s", "firm_price"], ["e", "etf_price"]].map(([k, f]) => fetch(BASE.replace("dashboard/chart/", `ask/${f}.json`)).then(r => r.json()).then(r => { will[k] = r; }).catch(() => {}))]).then(([r]) => { first = r; }, () => { first ||= null; });
return { has: p => p in KIND, waits: p => p in KIND && first === undefined, load, mode, rank, draw, on: (f, g) => { changed = f; told = g; } };
})();
