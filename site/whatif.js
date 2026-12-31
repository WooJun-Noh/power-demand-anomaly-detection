"use strict";
/* 「만약에」. 지금(A)과 만약에(D: A와 다른 것만)를 나란히 둔다. 지금을 바꾸면 만약에도 따라 바뀌고, 만약에에서 따로 고른 것만 그대로 남는다.
   곳마다의 값은 data 브랜치의 ask/whatif.json(analyst/whatif.py가 만듦)이고, 셈은 sum.js가 이 기기 안에서 한다.
   적은 값은 sessionStorage에만 두고 어디에도 보내지 않는다. 답에서 넘어올 때의 주소 뒤쪽(#)은 서버로 가지 않고, 읽은 뒤 지운다. */
(() => {
const URL_DATA = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/ask/whatif.json";
const $ = id => document.getElementById(id), KEY = "siriusnautWhatif";
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const { won } = Sum, man = v => Math.round(v / 1e4) * 1e4;
/* 받침에 맞는 토씨. 숫자와 기호는 읽는 소리로 */
const tail = w => { const c = w.trim().at(-1), k = c.charCodeAt(0) - 0xAC00; return k >= 0 && k < 11172 ? k % 28 : /[136780]/.test(c) ? c === "1" || c === "7" || c === "8" ? 8 : 1 : 0; };
const to = w => w + (tail(w) && tail(w) !== 8 ? "으로" : "로"), un = w => w + (tail(w) ? "은" : "는"), i = w => w + (tail(w) ? "이" : "가"), ul = w => w + (tail(w) ? "을" : "를");

const WAYS = { 사기: "매매", 전세: "전세", 월세: "월세" }, HOUSE = { 사기: "아파트", 전세: "아파트", 월세: "오피스텔이나 빌라" };
const SIZES = { 사기: { 큰: "84㎡ 안팎", 작은: "59㎡ 안팎" }, 전세: { 큰: "84㎡ 안팎", 작은: "59㎡ 안팎" }, 월세: { 큰: "40㎡ 넘음", 작은: "40㎡ 이하" } };
const PAYS = { "같은 돈": "다달이 같게", "원금": "원금을 똑같이", "이자만": "이자만" };
const PRICE = { 사기: "집값", 전세: "전세금", 월세: "보증금" };
const BASE = { place: "", way: "사기", size: "큰", price: null, rent: null, own: null, rate: null, years: 30, pay: "같은 돈", income: null };
let data, by, A = { ...BASE }, D = {}, opened = null;

const kind = way => way === "사기" ? "주택담보대출" : "전세자금대출";
const cell = (place, name) => { const r = by.get(place); return r ? r[data.칸.indexOf(name) + 2] : null; };
const short = p => by.get(p)?.[1] === "도" ? p : p.split(" ").at(-1);
const names = (p, q) => short(p) === short(q) && p !== q ? [p, q] : [short(p), short(q)];

/* 비워 둔 값을 채운 한쪽의 조건. 곳 · 방법 · 크기가 서로 다르면 지금에 직접 적은 집값을 만약에로 가져가지 않는다 */
function side(b) {
  const s = b ? { ...A, ...D } : { ...A };
  if (b && ["place", "way", "size"].some(k => s[k] !== A[k])) for (const k of ["price", "rent"]) if (!(k in D)) s[k] = null;
  if (b && kind(s.way) !== kind(A.way) && !("rate" in D)) s.rate = null;
  const auto = s.auto = { price: s.price === null, rent: s.rent === null, rate: s.rate === null };
  const col = { 사기: s.size === "큰" ? "매매 84" : "매매 59", 전세: s.size === "큰" ? "전세 84" : "전세 59", 월세: s.size === "큰" ? "보증금 큰" : "보증금 작은" }[s.way];
  const v = cell(s.place, col), r = cell(s.place, s.size === "큰" ? "월세 큰" : "월세 작은");
  if (auto.price) s.price = v === null ? null : v * 1e4;
  if (auto.rent) s.rent = r === null ? null : r * 1e4;
  if (auto.rate) s.rate = data.금리[kind(s.way)];
  s.known = s.price !== null && (s.way !== "월세" || s.rent !== null);
  return s;
}
/* 두 쪽을 함께 채운다. 내 돈을 적지 않았으면 사는 쪽 집값의 절반을 두 쪽에 똑같이 둔다(같은 돈으로 어떻게 달라지는지 보려고) */
function both() {
  const s = [side(false), side(true)];
  const lead = ["사기", "전세", "월세"].map(w => s.find(x => x.way === w && x.price !== null)).find(Boolean);
  const half = !lead ? 0 : lead.way === "월세" ? Math.max(...s.map(x => x.price || 0)) : man(lead.price / 2);
  for (const x of s) {
    x.auto.own = x.own === null;
    if (x.auto.own) x.own = half;
    x.half = lead && lead.way !== "월세" ? `${lead === x || lead.price === x.price ? "" : lead === s[0] ? "지금 " : "만약에 "}${lead.way === "사기" ? "집값" : "전세금"}의 절반` : "";
    if (x.known) x.sum = Sum.month(x);
  }
  return s;
}

/* 바꾼 것을 읽는 말. [「…면」, 「…고」] */
function changes([a, b]) {
  const out = [], put = (x, y) => out.push([x, y]), step = v => `${+Math.abs(v).toFixed(2)}%p`;
  if (a.place !== b.place) { const [p, q] = names(a.place, b.place); put(`${p} 대신 ${q}에 살면`, `${p} 대신 ${q}에 살고`); }
  if (a.way !== b.way) { const from = a.way === "사기" ? "사는 대신" : `${a.way} 대신`; b.way === "사기" ? put(`${from} 사면`, `${from} 사고`) : put(`${from} ${to(b.way)} 살면`, `${from} ${to(b.way)} 살고`); }
  if (a.size !== b.size) { const n = x => SIZES[x.way][x.size].replace(" 안팎", ""), k = a.way === "월세" || b.way === "월세"; k ? put(`${b.size === "큰" ? "더 넓은" : "더 작은"} 집이면`, `${b.size === "큰" ? "더 넓은" : "더 작은"} 집이고`) : put(`${n(a)} 대신 ${n(b)}이면`, `${n(a)} 대신 ${n(b)}이고`); }
  const same = a.way === b.way, moved = (n, x, y) => { const d = y - x; put(`${i(n)} ${won(Math.abs(d))} ${d > 0 ? "오르면" : "내리면"}`, `${i(n)} ${won(Math.abs(d))} ${d > 0 ? "오르고" : "내리고"}`); };
  if (same && a.price !== null && b.price !== null && a.price !== b.price && !(b.auto.price && a.auto.price)) moved(PRICE[a.way], a.price, b.price);
  if (same && b.way === "월세" && a.rent !== b.rent && a.rent !== null && b.rent !== null && !(b.auto.rent && a.auto.rent)) moved("월세", a.rent, b.rent);
  if (a.own !== b.own) put(`내 돈이 ${won(Math.abs(b.own - a.own))} ${b.own > a.own ? "더 있으면" : "덜 있으면"}`, `내 돈이 ${won(Math.abs(b.own - a.own))} ${b.own > a.own ? "더 있고" : "덜 있고"}`);
  if (kind(a.way) === kind(b.way) && a.rate !== b.rate) put(`금리가 ${step(b.rate - a.rate)} ${b.rate > a.rate ? "오르면" : "내리면"}`, `금리가 ${step(b.rate - a.rate)} ${b.rate > a.rate ? "오르고" : "내리고"}`);
  if (b.way === "사기" && same) {
    if (a.years !== b.years) put(`${a.years}년 대신 ${b.years}년 동안 갚으면`, `${a.years}년 대신 ${b.years}년 동안 갚고`);
    if (a.pay !== b.pay) put(...{ "같은 돈": ["다달이 같은 돈을 갚으면", "다달이 같은 돈을 갚고"], "원금": ["원금을 똑같이 나눠 갚으면", "원금을 똑같이 나눠 갚고"], "이자만": ["이자만 내면", "이자만 내고"] }[b.pay]);
  }
  if (a.income !== b.income && b.income) put(`소득이 ${won(b.income)}이면`, `소득이 ${won(b.income)}이고`);
  return out;
}
const phrase = c => !c.length ? "조건을 하나 바꿔 보세요" : `만약에 ${c.length > 2 ? `${["세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"][c.length - 3]} 가지를 바꾸면` : c.map((x, k) => x[k === c.length - 1 ? 0 : 1]).join(" ")}`;
const missing = s => `${by.get(s.place) ? un(s.place) : "이곳은"} ${s.way === "월세" ? "월세" : `${PRICE[s.way]}`} 자료가 없습니다. ${s.way === "월세" ? "보증금과 월세를" : `${ul(PRICE[s.way])}`} 적어 주세요.`;
function gap([a, b], c) {
  if (!a.known || !b.known) return missing(a.known ? b : a);
  const d = shown(b).total - shown(a).total, first = [a, b].some(s => s.way === "사기" && s.pay === "원금" && s.sum.loan) ? "첫 달에" : "한 달에";
  return !c.length ? `${first} ${won(shown(a).total)} 냅니다` : d ? `${first} ${won(Math.abs(d))} ${d > 0 ? "더" : "덜"} 냅니다` : `${first} 내는 돈은 같습니다`;
}
/* 화면에 적는 값. 토막을 먼저 만 원으로 줄이고 더해, 적힌 숫자끼리 더하거나 빼도 맞는다 */
function shown(s) {
  const total = man(s.sum.total), rent = man(s.sum.parts.월세), interest = Math.min(man(s.sum.parts.이자), total - rent);
  return { total, 월세: rent, 이자: interest, 원금: total - rent - interest };
}

const NAME = ["지금", "만약에"];
function bars(s) {
  const top = Math.max(1, ...s.map(x => x.known ? x.sum.total : 0));
  if (!$("bars").firstChild) $("bars").innerHTML = NAME.map((n, k) => `<div class="side${k ? " b" : ""}"><div class="who"><span>${n}</span><b></b></div><div class="stack2" aria-hidden="true"><i class="월세"></i><i class="이자"></i><i class="원금"></i></div><div class="made"></div></div>`).join("");
  s.forEach((x, k) => {
    const el = $("bars").children[k], v = x.known ? shown(x) : null;
    el.querySelector("b").textContent = v ? won(v.total) : "값 없음";
    for (const t of el.querySelectorAll(".stack2 i")) t.style.width = v ? `${x.sum.parts[t.className] / top * 100}%` : "0";
    el.querySelector(".made").innerHTML = v ? ["월세", "이자", "원금"].filter(p => v[p]).map(p => `<span><i class="${p}"></i>${p} ${won(v[p])}</span>`).join("") || "<span>빌리는 돈이 없습니다.</span>" : "";
  });
}
function facts(s) {
  const rows = [], line = (n, f, any = () => true) => { if (s.some(x => x.known && any(x))) rows.push([n, ...s.map(x => x.known ? f(x) : "값 없음")]); };
  line("빌리는 돈", x => x.sum.loan ? won(man(x.sum.loan)) : "없음");
  line("다 갚을 때까지 내는 이자", x => x.way === "사기" ? x.sum.loan ? won(man(x.sum.interest)) : "없음" : "갚는 기간이 없음", x => x.way === "사기" && x.sum.loan);
  line("마지막 달에 내는 돈", x => x.way === "사기" && x.pay !== "같은 돈" && x.sum.loan ? x.pay === "이자만" ? `원금 ${won(man(x.sum.loan))}과 이자` : won(man(x.sum.last)) : won(man(x.sum.last)), x => x.way === "사기" && x.pay !== "같은 돈" && x.sum.loan);
  line("소득에서 나가는 몫", x => x.income ? `${Math.round(x.sum.total / x.income * 100)}%` : "소득을 적지 않음", x => x.income);
  $("facts").innerHTML = rows.map(r => `<div><dt>${r[0]}</dt><dd><small>지금</small>${r[1]}</dd><dd><small>만약에</small>${r[2]}</dd></div>`).join("");
  const notes = [], save = data.금리.정기예금;
  if (s.some(x => x.way === "사기") && s.some(x => x.way !== "사기")) notes.push("이자와 월세는 내고 나면 없어지는 돈이고, 원금은 빌린 돈이 줄어드는 만큼 내 것으로 남습니다.");
  if (s[0].way !== s[1].way && s.some(x => x.way === "월세")) notes.push("월세는 오피스텔과 빌라의 값이라 아파트보다 작은 집이 많습니다.");
  const left = s.filter(x => x.known && x.sum.spare >= 1e7), one = left.length && (left.length === 1 || man(left[0].sum.spare) === man(left[1].sum.spare));
  for (const x of one ? left.slice(0, 1) : left) notes.push(`${left.length === 1 ? `${to(NAME[s.indexOf(x)] === "지금" ? "지금 조건" : "만약에 조건")} 하면 ` : one ? "" : `${NAME[s.indexOf(x)]} 조건에서는 `}내 돈 ${i(won(man(x.sum.spare)))} 남습니다. 정기예금(${save.toFixed(2)}%)에 두면 한 달 이자는 세금을 떼기 전 ${won(man(x.sum.spare * save / 1200))}쯤입니다.`);
  $("notes").innerHTML = notes.map(n => `<p>${n}</p>`).join("");
}

/* 조건의 칸. [열쇠, 이름, 꼴, 보일 때] */
const money = (k, name, hint) => ({ k, name, hint, form: "money" });
const ROWS = [
  { k: "place", name: () => "동네", form: "place", hint: s => by.get(s.place)?.[1] === "도" ? `${s.place} 전체` : s.place.split(" ").slice(0, -1).join(" ") },
  { k: "way", name: () => "사는 방법", form: "pick", list: () => WAYS, hint: s => HOUSE[s.way] },
  { k: "size", name: () => "집의 크기", form: "pick", list: s => SIZES[s.way], hint: () => "" },
  money("price", s => [...new Set(s.map(x => PRICE[x.way]))].join("과 "), s => s.auto.price ? s.price === null ? "자료가 없음" : "1년 동안의 중간값" : "직접 적은 값"),
  { ...money("rent", () => "월세", s => s.auto.rent ? s.rent === null ? "자료가 없음" : "중간값" : "직접 적은 값"), has: s => s.way === "월세" },
  money("own", () => "내 돈", s => s.auto.own ? s.half : "직접 적은 값"),
  { ...money("loan", () => "빌리는 돈", () => ""), has: s => s.known },
  { k: "rate", name: () => "금리", form: "step", by: .25, min: 0, max: 20, unit: "%", hint: s => s.auto.rate ? "은행 평균" : "직접 고른 값" },
  { k: "years", name: () => "갚는 기간", form: "step", by: 5, min: 1, max: 50, unit: "년", hint: () => "", has: s => s.way === "사기" },
  { k: "pay", name: () => "갚는 방법", form: "pick", list: () => PAYS, hint: () => "", has: s => s.way === "사기" },
  money("income", () => "한 달 소득(적지 않아도 됩니다)", () => ""),
];
const text = (r, s) => r.form === "place" ? short(s.place) : r.form === "money" ? (v => v === null ? "" : won(man(v)))(r.k === "loan" ? s.sum?.loan ?? null : s[r.k]) : r.form === "step" ? `${r.k === "rate" ? s.rate.toFixed(2) : s.years}${r.unit}` : s[r.k];
const icon = up => `<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h12${up ? "M10 4v12" : ""}"/></svg>`;
function build() {
  $("rows").innerHTML = ROWS.map((r, n) => `<div class="cond" data-n="${n}"><h3></h3>${NAME.map((side, k) => {
    const label = `aria-label="${side}, ${r.name([side_(k)])}"`, id = `f-${r.k}-${k}`;
    const field = r.form === "place" ? `<input id="${id}" type="text" role="combobox" aria-expanded="false" aria-controls="found" aria-autocomplete="list" autocomplete="off" spellcheck="false" enterkeyhint="done" ${label}>`
      : r.form === "pick" ? `<select id="${id}" ${label}></select>`
      : r.form === "money" ? `<input id="${id}" type="text" inputmode="text" autocomplete="off" enterkeyhint="done" ${label} placeholder="만 원">`
      : `<div class="step"><button type="button" data-d="-1" aria-label="${side}, ${r.name()} 내리기">${icon(false)}</button><input id="${id}" type="text" inputmode="decimal" autocomplete="off" enterkeyhint="done" ${label}><button class="up" type="button" data-d="1" aria-label="${side}, ${r.name()} 올리기">${icon(true)}</button></div>`;
    return `<div class="cell" data-k="${k}">${field}<p class="no" hidden></p><small></small></div>`; }).join("")}</div>`).join("");
}
const side_ = k => side(!!k);
function rows(s) {
  for (const el of $("rows").children) {
    const r = ROWS[el.dataset.n], has = s.map(x => !r.has || r.has(x));
    el.hidden = !has.some(Boolean);
    el.querySelector("h3").textContent = r.name(s);
    s.forEach((x, k) => {
      const box = el.querySelectorAll(".cell")[k], f = box.querySelector("input, select"), no = box.querySelector(".no");
      (box.querySelector(".step") || f).hidden = !has[k]; no.hidden = has[k];
      no.textContent = has[k] ? "" : r.k === "rent" ? "월세 없음" : r.k === "loan" ? "값 없음" : "이자만 냄";
      const v = text(r, x), other = text(r, s[0]);
      if (r.form === "pick") { const o = Object.entries(r.list(x)).map(([a, b]) => `<option value="${a}">${b}</option>`).join(""); if (f.dataset.o !== o) { f.innerHTML = o; f.dataset.o = o; } }
      if (f !== document.activeElement || r.form === "pick") f.value = v;
      box.classList.toggle("on", !!k && has[k] && (v !== other || r.k === "place" && x.place !== s[0].place || !has[0]));
      box.querySelector("small").textContent = has[k] ? r.hint(x) : "";
      for (const b of box.querySelectorAll("button")) b.disabled = b.dataset.d < 0 ? x[r.k] <= r.min : x[r.k] >= r.max;
    });
  }
  $("same").disabled = !Object.keys(D).length;
}

/* 한 칸을 고친다. 만약에를 지금과 같게 고르면 다시 지금을 따라간다 */
function put(k, key, v) {
  const s = both()[k];
  if (key === "loan") { if (v === null) return put(k, "own", null); key = "own"; v = Math.max(0, s.price - v); }
  if (!k) { A[key] = v; if (key === "way" && kind(v) !== kind(s.way)) A.rate = null; if (["place", "way", "size"].includes(key)) A.price = A.rent = null; if (JSON.stringify(D[key]) === JSON.stringify(v)) delete D[key]; }
  else {
    if (["place", "way", "size"].includes(key)) { delete D.price; delete D.rent; }
    if (key === "way") delete D.rate;
    if (v === null || v === A[key]) delete D[key]; else D[key] = v;
    if (v === null && A[key] !== null && key !== "income") D[key] = null;
  }
  draw();
}

/* 금리마다 한 달에 내는 돈. 실제 너비로 그려 글자가 줄어들지 않게 한다 */
let scale = null;
function curve(s) {
  const on = s.every(x => x.known) && s[1].sum.loan > 0;
  $("curve").hidden = !on;
  if (!on) return;
  const W = $("line").clientWidth || 320, em = parseFloat(getComputedStyle(document.documentElement).fontSize), H = Math.round(15 * em), L = 3.6 * em, R = 14, T = 2 * em, B = 1.9 * em;
  const hi = Math.max(9, Math.ceil(Math.max(...s.map(x => x.rate)) + 1)), at = (x, r) => Sum.month({ ...x, rate: r }).total, most = Math.max(...s.map(x => at(x, hi)));
  const unit = [10, 20, 50, 100, 200, 500, 1000, 2000, 5000].find(u => most / 1e4 / u <= 4.5) || 1e4, ymax = Math.ceil(most / 1e4 / unit) * unit * 1e4;
  const X = r => L + (W - L - R) * r / hi, Y = v => H - B - (H - B - T) * v / ymax;
  scale = { L, w: W - L - R, hi };
  const path = x => { let d = ""; for (let r = 0; r <= hi + 1e-9; r += .25) d += `${d ? "L" : "M"}${X(r).toFixed(1)} ${Y(at(x, r)).toFixed(1)}`; return d; };
  const alike = Math.abs(at(s[0], 3) - at(s[1], 3)) < 1, first = data["낮던 때"], last = data["높던 때"], home = s[1].way === "사기";
  let g = "";
  if (home) g += `<rect x="${X(first[1])}" y="${T}" width="${X(last[1]) - X(first[1])}" height="${H - B - T}" fill="var(--soft)"/><text x="${(X(first[1]) + X(last[1])) / 2}" y="${T - 7}" text-anchor="middle">지난 10년</text>`;
  for (let v = 0; v <= ymax / 1e4 + 1; v += unit) g += `<path d="M${L} ${Y(v * 1e4)}H${W - R}" stroke="var(--grid)"/><text x="${L - 8}" y="${Y(v * 1e4) + 4}" text-anchor="end">${v ? `${v.toLocaleString("en")}만` : "0"}</text>`;
  for (let r = 0; r <= hi; r += hi > 12 ? 5 : W < 420 && hi > 9 ? 3 : W < 420 ? 3 : 1) g += `<text x="${X(r)}" y="${H - 6}" text-anchor="middle">${r}%</text>`;
  if (!alike) g += `<path d="${path(s[0])}" fill="none" stroke="var(--a)" stroke-width="2.5"/>`;
  g += `<path d="${path(s[1])}" fill="none" stroke="var(--c)" stroke-width="2.5"/>`;
  const p = s.map(x => [X(x.rate), Y(x.sum.total)]), near = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) < 6;
  const flip = p[1][1] > p[0][1] ? [-14, 26] : [26, -14];  // 두 글이 겹치지 않게 하나는 위, 하나는 아래로
  const word = (k, dy) => { const t = `${NAME[k]} ${won(shown(s[k]).total)}`, half = t.length * .29 * em; return `<text class="now" x="${Math.min(W - R - half, Math.max(L + half, p[k][0]))}" y="${Math.min(H - B - 6, Math.max(em, p[k][1] + dy))}" text-anchor="middle">${t}</text>`; };
  if (!near) g += `<circle cx="${p[0][0]}" cy="${p[0][1]}" r="5.5" fill="var(--a)" stroke="var(--bg)" stroke-width="2"/>${word(0, flip[0])}`;
  g += `<circle cx="${p[1][0]}" cy="${p[1][1]}" r="8" fill="var(--c)" stroke="var(--bg)" stroke-width="2"/>${word(1, near ? -14 : flip[1])}`;
  $("line").innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="금리가 0%에서 ${hi}%까지 바뀔 때 한 달에 내는 돈. 만약에의 금리 ${s[1].rate.toFixed(2)}%에서 ${won(shown(s[1]).total)}입니다.">${g}</svg>`;
  $("past").textContent = home ? `은행 주택담보대출의 평균 금리는 지난 10년 동안 ${first[0]}의 ${first[1].toFixed(2)}%가 가장 낮았고 ${last[0]}의 ${last[1].toFixed(2)}%가 가장 높았습니다. 앞으로 어떻게 될지는 예상하지 않습니다.` : "";
}

const km = v => v >= 30 ? "30km 넘음" : v < 1 ? `${Math.max(10, Math.round(v * 100) * 10)}m` : `${v.toFixed(1)}km`;
const LIFE = [["사는 사람", v => `${v.toFixed(1)}%`, { "아이와 청소년": "19세까지", "20~30대": "20~30대", "60세 이상": "60세 이상" }],
  ["가장 가까운 곳까지의 곧은 거리", km, { 지하철역: "지하철역", 초등학교: "초등학교", 소아과: "소아과", 응급실: "응급실" }],
  ["주민 천 명마다", v => `${v.toFixed(1)}곳`, { 음식점: "음식점", 카페: "카페", "편의점과 슈퍼": "편의점과 슈퍼", "병원과 의원": "병원과 의원", 학원: "학원" }],
  ["주민 만 명마다", v => `${v.toFixed(1)}곳`, { 공원: "공원" }],
  ["", v => `${v}일`, { 미세먼지: "초미세먼지 나쁨" }]];
function life([a, b]) {
  if (a.place === b.place) { $("life").innerHTML = '<p class="note">만약에의 동네를 다른 곳으로 바꾸면 사는 사람, 가까운 역과 학교와 병원, 가게의 수를 나란히 보여 줍니다.</p>'; return; }
  const [p, q] = names(a.place, b.place), at = k => [cell(a.place, k), cell(b.place, k)], far = [], more = [];
  for (const k of ["지하철역", "초등학교", "소아과", "응급실"]) { const [x, y] = at(k); if (x !== null && y !== null && Math.abs(x - y) >= .3 && Math.max(x, y) / Math.min(x, y) >= 1.4 && Math.max(x, y) < 30) far.push([Math.abs(x - y), `${i(k)} ${km(Math.abs(x - y))} 더 ${y < x ? "가깝" : "멀"}`]); }
  for (const k of ["음식점", "카페", "학원", "병원과 의원"]) { const [x, y] = at(k); if (x && y && Math.max(x, y) / Math.min(x, y) >= 1.3) more.push([Math.max(x, y) / Math.min(x, y), `주민 수에 비해 ${i(k)} ${y > x ? "많" : "적"}`]); }
  const kid = at("아이와 청소년"), top = l => l.sort((m, n) => n[0] - m[0])[0]?.[1], say = [top(far), top(more), Math.abs(kid[0] - kid[1]) >= 3 ? `19세까지의 비율이 ${Math.abs(kid[0] - kid[1]).toFixed(1)}%p ${kid[1] > kid[0] ? "높" : "낮"}` : ""].filter(Boolean);
  const end = w => w.at(-1) === "멀" ? "멉니다" : w.at(-1) + "습니다";
  let g = `<p>${say.length ? `${un(q)} ${p}보다 ${say.map((w, k) => k < say.length - 1 ? `${w}고` : w.slice(0, -1) + end(w)).join(", ")}.` : `${un(q)} ${p}과 큰 차이가 없습니다.`.replace(`${p}과`, p + (tail(p) ? "과" : "와"))}</p><div class="vs top"><b>${esc(p)}</b><span></span><b>${esc(q)}</b></div>`;
  for (const [name, f, list] of LIFE) {
    if (name) g += `<h3>${name}</h3>`; else g += "<h3>지난 한 해</h3>";
    for (const [k, label] of Object.entries(list)) {
      const v = at(k), big = Math.max(...v.map(x => Math.min(x ?? 0, k in LIFE[1][2] ? 30 : Infinity)), 1e-9);
      if (v.every(x => x === null)) continue;
      g += `<div class="vs"><b>${v[0] === null ? "자료 없음" : f(v[0])}</b><span>${label}</span><b>${v[1] === null ? "자료 없음" : f(v[1])}</b><div class="wing" aria-hidden="true">${v.map(x => `<i style="width:${Math.min(100, (x ?? 0) / big * 100)}%"></i>`).join("")}</div></div>`;
    }
  }
  const t = data.때, wide = [a, b].some(s => by.get(s.place)[1] !== "동");
  $("life").innerHTML = g + `<p class="note" style="margin-top:14px">사는 사람은 ${ym(t.인구)}, 가게는 ${ym(t.가게)} 자료입니다. 초미세먼지는 ${t.미세먼지}년에 하루 평균이 「나쁨」이던 날이고, 동의 값은 그 동이 있는 시군구의 것입니다.${wide ? " 넓은 곳의 거리는 가까운 사람부터 줄을 세웠을 때 한가운데 주민의 값입니다." : ""} 어느 쪽이 살기 좋은지는 사람마다 달라 점수로 매기지 않습니다.</p>`;
}
const ym = t => `${t.slice(0, 4)}년 ${+t.slice(5)}월`;

function how() {
  const t = data.때;
  $("how").innerHTML = `<p>집값과 전세금은 최근 1년 동안(${+t.집값.slice(5, 7)}월 ${+t.집값.slice(8)}일까지) 거래된 아파트의 중간값이고, 월세는 오피스텔과 빌라의 중간값입니다. 집값은 ${data.시도.length}개 시도의 것만 있습니다.</p>
    <p>금리는 ${t.금리} 은행 평균입니다. 주택담보대출 ${data.금리.주택담보대출.toFixed(2)}%, 전세자금대출 ${data.금리.전세자금대출.toFixed(2)}%. 실제 금리는 은행과 신용, 담보에 따라 다르고, 끝까지 그대로인 것으로 계산합니다.</p>
    <p>전세금과 보증금을 빌리면 이자만 내는 것으로 봅니다. 취득세, 중개 보수, 재산세, 관리비는 넣지 않았습니다. 얼마까지 빌릴 수 있는지는 지역과 소득에 따라 한도가 따로 있으니 은행에서 확인해 보세요.</p>
    <p>집값과 금리가 앞으로 어떻게 될지는 예상하지 않습니다. 사거나 빌리라는 권유가 아닙니다.</p>`;
}

/* 자주 바꿔 보는 것. 누르면 만약에를 비우고 그것 하나만 바꾼다 */
const swap = () => A.place === "인천 부평구 부평동" ? "인천 연수구 송도동" : "인천 부평구 부평동";
const QUICK = [
  [() => "금리가 1%p 오르면", () => { A.way = "사기"; D = { rate: +(side(false).rate + 1).toFixed(2) }; }],
  [() => "금리가 1%p 내리면", () => { A.way = "사기"; D = { rate: Math.max(0, +(side(false).rate - 1).toFixed(2)) }; }],
  [() => `${short(A.place)} 대신 ${short(swap())}에 살면`, () => { D = { place: swap() }; }],
  [() => "전세 대신 사면", () => { A.way = "전세"; D = { way: "사기" }; }],
  [() => "월세 대신 전세로 살면", () => { A.way = "월세"; D = { way: "전세" }; }],
  [() => `${A.years === 20 ? 20 : 30}년 대신 ${A.years === 20 ? 30 : 20}년 동안 갚으면`, () => { A.way = "사기"; const y = A.years === 20 ? 30 : 20; A.years = y === 20 ? 30 : 20; D = { years: y }; }],
];
function quick() {
  const now = phrase(changes(both()));
  $("quick").innerHTML = QUICK.map(([n], k) => `<button type="button" data-q="${k}" aria-pressed="${now === `만약에 ${n()}`}">${n()}</button>`).join("");
}
$("quick").addEventListener("click", e => {
  const b = e.target.closest("button");
  if (!b) return;
  const k = b.dataset.q, was = A.way;
  QUICK[k][1]();
  if (was !== A.way) A.price = A.rent = A.rate = null;
  draw(true);
  $("quick").children[k].focus({ preventScroll: true });
});

function keep() { try { sessionStorage.setItem(KEY, JSON.stringify([A, D])); } catch { } }
function draw(play) {
  const s = both(), c = changes(s), g = gap(s, c).replace(/([만억]) (?=원|\d)/g, "$1\u00a0");
  $("say").textContent = phrase(c); $("gap").classList.toggle("no", !s.every(x => x.known));
  if ($("gap").textContent !== g) { $("gap").textContent = g; if (play) Motion.digits($("gap")); }
  bars(s); facts(s); rows(s); curve(s); life(s); quick(); keep();
  $("strip").innerHTML = s.every(x => x.known) ? `<span>${phrase(c)}</span><b>${g}</b>` : "";
}

/* 칸을 고칠 때 */
const spot = t => { const c = t.closest(".cell"); return c && [+c.dataset.k, ROWS[c.closest(".cond").dataset.n]]; };
$("rows").addEventListener("change", e => {
  const [k, r] = spot(e.target);
  if (r.form === "pick") return put(k, r.k, e.target.value);
  if (r.form === "place") return;
  const t = e.target.value.trim();
  let v = null;
  if (t) {
    v = r.form === "money" ? Sum.read(t) : parseFloat(t.replace(/[^\d.]/g, ""));
    if (v === null || Number.isNaN(v) || v > 1e12) v = undefined; else if (r.form === "step") v = Math.min(r.max, Math.max(r.min, r.k === "years" ? Math.round(v) : +v.toFixed(2)));
  } else if (r.k === "years") v = undefined;
  if (v !== undefined && t !== text(r, both()[k])) put(k, r.k, v);
  e.target.value = text(r, both()[k]);
});
$("rows").addEventListener("click", e => {
  const b = e.target.closest("button[data-d]");
  if (!b) return;
  const [k, r] = spot(b), now = both()[k][r.k], d = +b.dataset.d, v = r.k === "years" ? (d > 0 ? Math.floor(now / 5) + 1 : Math.ceil(now / 5) - 1) * 5 : now + d * r.by;
  put(k, r.k, Math.min(r.max, Math.max(r.min, +v.toFixed(2))));
});
$("rows").addEventListener("focusin", e => { if (e.target.matches("input")) e.target.select(); });
$("rows").addEventListener("focusout", e => { if (!e.target.matches("input")) return; const [k, r] = spot(e.target); if (r.form === "place") close(); if (r.form === "place") e.target.value = text(r, both()[k]); });
$("same").addEventListener("click", () => { D = {}; draw(true); });

/* 동네 찾기. 낱말이 모두 든 곳을 넓은 곳부터, 이름의 앞이 맞는 것부터 */
let hits = [], pick = 0;
const flat = t => t.replace(/\s+/g, "");
function find(t) {
  const words = t.trim().split(/\s+/).filter(Boolean), w = words.at(-1);
  if (!w) return [];
  const nick = Object.keys(data.별명).filter(n => n.startsWith(flat(t))).map(n => [data.별명[n], n]), rank = r => { const n = r[0].split(" ").at(-1); return n === w ? 0 : n.startsWith(w) && n.length === w.length + 1 ? 1 : n.startsWith(w) ? 2 : 3; };
  const all = data.곳.filter(r => words.every(x => r[0].includes(x)) || flat(r[0]).includes(flat(t))).map(r => [r, rank(r)]).filter(x => x[1] < 3 || words.length > 1 || flat(t).length > 1);
  all.sort((x, y) => x[1] - y[1] || "도시동".indexOf(x[0][1]) - "도시동".indexOf(y[0][1]) || y[0][data.칸.indexOf("인구") + 2] - x[0][data.칸.indexOf("인구") + 2]);
  return [...nick, ...all.map(([r]) => [r[0], ""])].filter((x, n, l) => l.findIndex(y => y[0] === x[0]) === n).slice(0, 30);
}
function close() { opened?.box.remove(); opened?.f.setAttribute("aria-expanded", "false"); opened?.f.removeAttribute("aria-activedescendant"); opened = null; }
function list(f) {
  close();
  if (!f.value.trim()) return;
  hits = find(f.value); pick = 0;
  const box = document.createElement("ul");
  box.id = "found"; box.className = "found"; box.setAttribute("role", "listbox"); box.setAttribute("aria-label", "찾은 동네");
  box.innerHTML = hits.map(([n, nick], k) => `<li id="hit-${k}" role="option" aria-selected="${!k}">${esc(n)}${nick ? ` (${esc(nick)})` : ""}</li>`).join("") || '<li class="none">이 이름의 동네를 찾지 못했습니다.</li>';
  f.closest(".cond").append(box);
  opened = { f, box };
  f.setAttribute("aria-expanded", "true");
  if (hits.length) f.setAttribute("aria-activedescendant", "hit-0");
  box.addEventListener("pointerdown", e => e.preventDefault());  // 칸이 초점을 잃으며 목록이 먼저 닫히지 않게
  box.addEventListener("click", e => { const li = e.target.closest("[role=option]"); if (li) choose(+li.id.slice(4)); });
}
function choose(n) { const { f } = opened, [k] = spot(f), name = hits[n][0]; close(); put(k, "place", name); f.value = short(name); f.blur(); }
$("rows").addEventListener("input", e => { if (spot(e.target)[1].form === "place") list(e.target); });
$("rows").addEventListener("keydown", e => {
  if (e.isComposing) return;
  if (e.key === "Enter" && !opened && e.target.matches("input")) return e.target.blur();
  if (!opened) return;
  if (e.key === "Enter") { e.preventDefault(); if (hits.length) choose(pick); }
  else if (e.key === "Escape") { close(); e.target.blur(); }
  else if (/^Arrow(Up|Down)$/.test(e.key) && hits.length) {
    e.preventDefault();
    const li = opened.box.children;
    li[pick].setAttribute("aria-selected", "false");
    pick = (pick + (e.key === "ArrowDown" ? 1 : -1) + hits.length) % hits.length;
    li[pick].setAttribute("aria-selected", "true"); li[pick].scrollIntoView({ block: "nearest" });
    opened.f.setAttribute("aria-activedescendant", `hit-${pick}`);
  }
});

/* 그래프를 누르거나 옆으로 밀어 만약에의 금리를 고른다. 위아래로 미는 것은 화면을 넘기는 데 둔다(base.css의 touch-action) */
let held = false;
const slide = e => { const r = Math.round(((e.clientX - $("line").getBoundingClientRect().left - scale.L) / scale.w * scale.hi) * 20) / 20; put(1, "rate", Math.min(scale.hi, Math.max(0, +r.toFixed(2)))); };
$("line").addEventListener("pointerdown", e => { if (e.button) return; held = true; if (e.pointerType === "mouse") { $("line").setPointerCapture(e.pointerId); slide(e); } });
$("line").addEventListener("pointermove", e => { if (held) slide(e); });
$("line").addEventListener("click", slide);
for (const t of ["pointerup", "pointercancel"]) $("line").addEventListener(t, () => { held = false; });

/* 답에서 넘어온 조건. 「#지금.동네=인천 연수구 송도동&만약에.금리=5.96」. 돈은 만 원 */
const WORD = { 동네: "place", 방법: "way", 크기: "size", 값: "price", 월세: "rent", 내돈: "own", 빌림: "loan", 금리: "rate", 기간: "years", 갚기: "pay", 소득: "income" };
function from(hash) {
  const got = [{}, {}], q = new URLSearchParams(hash.slice(1));
  for (const [key, v] of q) {
    const [s, w] = key.split("."), k = NAME.indexOf(s), name = WORD[w];
    if (k < 0 || !name) continue;
    const n = ["price", "rent", "own", "loan", "income"].includes(name) ? +v * 1e4 : ["rate", "years"].includes(name) ? +v : v;
    if (typeof n === "number" ? !(n >= 0 && n <= (name === "rate" ? 20 : name === "years" ? 50 : 1e12)) : name === "place" ? !by.has(v) : !({ way: WAYS, size: SIZES.사기, pay: PAYS }[name] || {})[v]) continue;
    got[k][name] = n;
  }
  if (!Object.keys(got[0]).length && !Object.keys(got[1]).length) return false;
  const { loan, ...a } = got[0], { loan: other, ...d } = got[1];
  A = { ...BASE, place: start(), ...a }; D = d;
  if (loan !== undefined) A.own = Math.max(0, (side(false).price ?? 2 * loan) - loan);
  if (other !== undefined) D.own = Math.max(0, (side(true).price ?? 2 * other) - other);
  for (const k in D) if (D[k] === A[k]) delete D[k];
  return true;
}
/* 처음 보일 동네: 설정한 내 동네, 없으면 송도동 */
const start = () => { const h = Prefs.home?.name; return h && by.has(h) ? h : "인천 연수구 송도동"; };
function open() {
  let had = null;
  try { had = JSON.parse(sessionStorage.getItem(KEY)); } catch { }
  const linked = location.hash.length > 1 && from(decodeURIComponent(location.hash.replace(/%(?![0-9a-f]{2})/gi, "%25")));
  if (location.hash) history.replaceState(null, "", location.pathname);
  if (linked) return;
  if (had && by.has(had[0].place) && (!had[1].place || by.has(had[1].place))) { A = { ...BASE, ...had[0] }; D = had[1]; return; }
  A = { ...BASE, place: start() };
  D = { rate: +(side(false).rate + 1).toFixed(2) };
}

/* 막대가 화면 밖으로 나갔을 때만 아래 줄을 보인다 */
new IntersectionObserver(([e]) => { $("strip").hidden = e.isIntersecting || e.boundingClientRect.top > 0 || !$("strip").innerHTML; }).observe($("bars"));
new ResizeObserver(() => { if (data) curve(both()); }).observe($("line"));
addEventListener("hashchange", () => { if (data && location.hash.length > 1) { open(); draw(true); } });

async function load() {
  const r = await fetch(new URLSearchParams(location.search).get("src") || URL_DATA, { cache: "no-cache" });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  data = await r.json();
  by = new Map(data.곳.map(x => [x[0], x]));
}
load().then(() => {
  open(); build(); how();
  $("wait").hidden = true; $("tool").hidden = false;
  draw(true);
}).catch(e => { $("wait").innerHTML = `<p>자료를 불러오지 못했습니다. 잠시 뒤에 새로 고쳐 보세요(${esc(e.message)}).</p>`; });
})();
