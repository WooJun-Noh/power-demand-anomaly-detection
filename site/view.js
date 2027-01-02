"use strict";
/* 첫 화면의 큰 그림. 고른 갈래의 자료를 눈금이 있는 그래프, 시군구 경계 지도, 막대 가운데 하나로 그린다.
   modes(갈래, d, s)가 보는 법의 목록을 내고 draw가 그린다. d는 today.json에 「지금」을 더한 것, s는 stage.json(그래프와 지도의 값), 지도의 땅은 map.json이다.
   보는 법 하나는 { n: 이름, k: "line" | "map" | "bars" | "trend"(주식, trend.js), u: 단위, card: 큰 값으로 올릴 카드의 제목, top: 맞는 카드가 없을 때 대신 적을 { title, big, line }, ... } */
const View = (() => {
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const wide = matchMedia("(min-width: 1000px)");
const paper = () => Prefs.dark ? "#161616" : "#ffffff";

/* ── 색. OKLab에서 섞어, 단계 사이의 밝기 차이가 고르게 보이게 한다 ── */
const lin = v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4, gam = v => Math.round(255 * clamp(v <= .0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - .055));
function lab(h) {
  const [r, g, b] = [1, 3, 5].map(i => lin(parseInt(h.slice(i, i + 2), 16)));
  const l = Math.cbrt(.4122214708 * r + .5363325363 * g + .0514459929 * b), m = Math.cbrt(.2119034982 * r + .6806995451 * g + .1073969566 * b), s = Math.cbrt(.0883024619 * r + .2817188376 * g + .6299787005 * b);
  return [.2104542553 * l + .793617785 * m - .0040720468 * s, 1.9779984951 * l - 2.428592205 * m + .4505937099 * s, .0259040371 * l + .7827717662 * m - .808675766 * s];
}
function rgb([L, a, b]) {
  const l = (L + .3963377774 * a + .2158037573 * b) ** 3, m = (L - .1055613458 * a - .0638541728 * b) ** 3, s = (L - .0894841775 * a - 1.291485548 * b) ** 3;
  return "#" + [4.0767416621 * l - 3.3077115913 * m + .2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - .3413193965 * s, -.0041960863 * l - .7034186147 * m + 1.707614701 * s].map(v => gam(v).toString(16).padStart(2, "0")).join("");
}
const mix = (a, b, t) => { const p = lab(a), q = lab(b); return rgb(p.map((v, i) => v + (q[i] - v) * t)); };
// 값이 클수록 바탕에서 멀어진다(밝은 화면은 진하게, 어두운 화면은 밝게)
const ramp = (c, n) => Array.from({ length: n }, (_, i) => {
  const [, a, b] = lab(c), t = i / (n - 1), L = Prefs.dark ? .32 + t * .5 : .955 - t * .53, k = .12 + .78 * Math.sin(Math.min(1, t * 1.1 + .1) * Math.PI * .66);
  return rgb([L, a * k, b * k]);
});
const TEMP = () => Prefs.dark ? ["#93abf7", "#5c84d8", "#3d619f", "#2c4463", "#574534", "#9b6636", "#e48f50"] : ["#31479f", "#4a78c4", "#86aede", "#c3d8ee", "#f3e6d3", "#f0bd8c", "#dd7f4d"];
const BOTH = () => Prefs.dark ? ["#e58f80", "#b0604f", "#6b403a", "#3a3a3a", "#51456f", "#7f68b6", "#b7a0f2"] : ["#a8483a", "#d58f7f", "#efd3ca", "#ececec", "#d3cdea", "#a18ed4", "#6a45b4"];

/* ── 값과 날짜를 적는 법 ── */
const nf = (v, d) => v.toLocaleString("ko-KR", { minimumFractionDigits: d ?? 0, maximumFractionDigits: d ?? 0 });
const PART = { "%": 1, "°C": 1, "km": 1, "억 원": 1, "만 명": 1, "조 원": 1 };
function say(v, m, plain) {
  if (v == null) return "자료 없음";
  const d = m.dd ?? (m.u === "" ? 0 : m.x === "month" && m.u === "원" ? 1 : Math.abs(v) >= 100 ? 0 : PART[m.u] ?? (Number.isInteger(v) ? 0 : m.u === "대" ? 2 : 1));
  const s = (m.sign && v > 0 ? "+" : "") + nf(v, d).replace(/^-(?=0(\.0+)?$)/, "").replace("-", "−");
  return plain || !m.u ? s : s + (/^[a-zµ]/i.test(m.u) ? "\u2009" : "") + m.u;
}
const WD = "일월화수목금토", dayOf = (s, n = 0) => { const d = new Date(s.slice(0, 10) + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d; };
const ymd = (s, n) => dayOf(s, n).toISOString().slice(0, 10), md = d => `${d.getUTCMonth() + 1}/${d.getUTCDate()}(${WD[d.getUTCDay()]})`;
const clock = m => { const h = Math.floor(m / 60); return `${h ? h < 12 ? "오전 " : h === 12 ? "낮 " : "오후 " : ""}${h % 12 || h}시 ${m % 60}분`; };
const kst = t => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(t);
const wideOf = t => [...t].reduce((a, c) => a + (/[가-힣]/.test(c) ? 11.5 : /\d/.test(c) ? 7.6 : /[,. ]/.test(c) ? 3.8 : 7), 0);

/* 가로 눈금: { at: 자리의 이름, t: [[자리, 글]], v: 세로로 나눌 자리 } */
const FIRSTS = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334];
function axis(m, n, big) {
  if (m.x === "hour") return { at: i => `${i}시`, t: (big ? [0, 3, 6, 9, 12, 15, 18, 21] : [0, 6, 12, 18]).map(i => [i, `${i}시`]) };
  if (m.x === "hours") {
    const D = Math.ceil(n / 24), step = Math.max(1, Math.ceil(D / (big ? 8 : 4))), days = Array.from({ length: D }, (_, d) => d), name = d => md(dayOf(m.start, d));
    return { at: i => `${name(Math.floor(i / 24))} ${i % 24}시`, v: days.map(d => d * 24), t: days.filter(d => d % step === 0).flatMap(d => D <= 2 ? [[d * 24, name(d)], [d * 24 + 12, "12시"]] : [[d * 24, name(d)]]) };
  }
  if (m.x === "days") {
    const step = Math.max(1, Math.ceil(n / (big ? 8 : 4))), of = i => { const d = dayOf(m.start, i); return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일`; };
    return { at: of, t: Array.from({ length: n }, (_, i) => i).filter(i => (n - 1 - i) % step === 0).map(i => [i, of(i)]) };
  }
  if (m.x === "dates") {  // 거래일의 날짜. 석 달까지는 고르게 몇 개만, 더 길면 달이 바뀌는 곳에 적는다
    const L = m.lab, on = s => `${+s.slice(5, 7)}월 ${+s.slice(8)}일`, step = Math.max(1, Math.round((n - 1) / (big ? 6 : 3))), turn = L.map((s, i) => [i, s]).filter(([i, s]) => i && s.slice(0, 7) !== L[i - 1].slice(0, 7)), far = turn.length > 6;
    return { at: i => `${L[i].slice(0, 4)}년 ${on(L[i])}`, t: far ? turn.filter((_, k) => k % (big ? 2 : 3) === 0).map(([i, s]) => [i, `${s.slice(2, 4)}년 ${+s.slice(5, 7)}월`]) : L.map((s, i) => [i, on(s)]).filter(([i]) => (n - 1 - i) % step === 0) };
  }
  if (m.x === "month") {
    const L = m.lab, ys = L.map((s, i) => [i, s]).filter(z => z[1].endsWith("-01")), step = Math.max(1, Math.ceil(ys.length / (big ? 10 : 5)));
    return { at: i => `${L[i].slice(0, 4)}년 ${+L[i].slice(5)}월`, t: L.length < 30 ? L.map((s, i) => [i, `${s.slice(2, 4)}년 ${+s.slice(5)}월`]).filter((_, i) => i % (big ? 4 : 8) === 0) : ys.filter((_, i) => (ys.length - 1 - i) % step === 0).map(([i, s]) => [i, s.slice(0, 4)]) };
  }
  if (m.x === "years") { const step = Math.max(1, Math.ceil(n / (big ? 10 : 5))); return { at: i => `${m.first + i}년`, t: Array.from({ length: n }, (_, i) => i).filter(i => (n - 1 - i) % step === 0).map(i => [i, String(m.first + i)]) }; }
  if (m.x === "year") return { at: i => { const d = dayOf("2026-01-01", i * (m.every || 1)); return `${d.getUTCMonth() + 1}월 ${d.getUTCDate()}일`; }, t: FIRSTS.map((i, k) => [i / (m.every || 1), `${k + 1}월`]).filter((_, k) => big || k % 3 === 0) };
  return { at: i => m.lab[i], t: m.lab.map((s, i) => [i, s]).filter((_, i) => big || n <= 6 || i % Math.ceil(n / 6) === 0) };
}
function ticks(lo, hi, k) {
  const raw = (hi - lo) / k || 1, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].map(z => z * p).find(z => z >= raw * .82), o = [];
  for (let v = Math.floor(lo / s + 1e-9) * s; v <= hi + s * .35 + 1e-9; v += s) o.push(+v.toFixed(6));
  return o;
}

/* ── 그래프. s: [[이름, 값들, 갈래]]. 갈래 g는 견줄 옅은 선, d는 예상(점선). band는 예상의 범위 ── */
function lineChart(el, m, color) {
  const z = Prefs.scale, W = el.clientWidth / z, big = W > 640, H = big ? clamp(innerHeight - 520, 300, 460) : 250, n = Math.max(...m.s.map(s => s[1].length)), sun = m.sun;
  const all = [...m.s.flatMap(s => s[1]), ...(m.band ? m.band.flat() : [])].filter(v => v != null);
  let lo = Math.min(...all), hi = Math.max(...all);
  if (m.zero) lo = Math.min(0, lo);
  const Y = sun ? [360, 540, 720, 900, 1080, 1200] : ticks(lo, hi, big ? 5 : 4), top = Y[Y.length - 1];
  lo = sun ? 280 : Math.min(lo, Y[0]); hi = sun ? 1230 : Math.max(hi, top);
  const dd = m.u === "" || Y.every(Number.isInteger) ? 0 : Y.every(q => Number.isInteger(+(q * 10).toFixed(4))) ? 1 : 2;
  const yl = v => sun ? clock(v).replace(" 0분", "") : say(v, { ...m, dd }, true), G = Math.max(...Y.map(v => wideOf(yl(v)))) + 12;
  const multi = m.s.length > 1, dots = m.s.some(z => z[2] === "d"), names = big && multi && !m.keys && !m.pair, R = names ? Math.max(...m.s.map(s => s[0].length)) * 13 + 22 : 8, T = 26, B = 28, ax = axis(m, n, big);
  const x = i => G + 1 + i / (n - 1 || 1) * (W - R - G - 2), y = v => T + (hi - v) / (hi - lo) * (H - T - B);
  const path = (v, hop) => { let s = "", pen = 0; v.forEach((z, i) => { if (z == null) { if (!hop) pen = 0; return; } s += `${pen ? "L" : "M"}${x(i).toFixed(1)} ${y(z).toFixed(1)}`; pen = 1; }); return s; };
  const tint = [color, "var(--ink)", mix(color, paper(), .45), "var(--base)", mix(color, Prefs.dark ? "#ffffff" : "#000000", .45)];
  let k = 0;
  const S = m.s.map(([nm, v, kind]) => ({ nm, v, kind, c: kind === "g" ? "var(--faint)" : m.hue ? color : (kind === "d" || kind === "p") && !m.each ? m.plain ? "var(--sub)" : color : multi && dots && !m.each ? "var(--ink)" : tint[(m.pair ? k++ >> 1 : k++) % 5] }));
  if (S.length === 1) S[0].c = color;
  if (m.s.some(z => z[2] === "g") && !dots) S[1].c = color;
  let g = "";
  for (const v of ax.v || []) if (v) g += `<line x1="${x(v)}" x2="${x(v)}" y1="${T}" y2="${H - B}" stroke="var(--soft)"/>`;
  for (const v of Y) g += `<line x1="${G}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" stroke="${v === 0 && lo < 0 ? "var(--edge)" : "var(--line)"}"/>`;
  if (m.base != null) g += `<line x1="${G}" x2="${W - R}" y1="${y(m.base)}" y2="${y(m.base)}" stroke="var(--edge)" stroke-dasharray="2 4"/>`;  // 처음 값. 선이 이 위에 있으면 오른 것이다
  if (m.band) {
    const [a, b] = m.band, I = a.map((_, i) => i).filter(i => a[i] != null);
    if (I.length > 1) g += `<path class="draw" d="M${I.map(i => `${x(i).toFixed(1)} ${y(b[i]).toFixed(1)}`).join("L")}L${[...I].reverse().map(i => `${x(i).toFixed(1)} ${y(a[i]).toFixed(1)}`).join("L")}Z" ${m.plain ? 'fill="var(--sub)" fill-opacity=".16"' : `fill="${mix(color, paper(), .8)}"`}/>`;
  }
  if (sun) g += `<path class="draw" d="${path(S[0].v)}L${[...S[1].v.keys()].reverse().map(i => `${x(i).toFixed(1)} ${y(S[1].v[i]).toFixed(1)}`).join("L")}Z" fill="${mix(color, paper(), .9)}"/>`;
  if (m.now != null) g += `<line x1="${x(m.now)}" x2="${x(m.now)}" y1="${T - 8}" y2="${H - B}" stroke="var(--ink)" stroke-dasharray="2 3"/>`;
  g += `<g class="draw">${[...S].sort((a, b) => (a.kind === "g" ? 0 : 1) - (b.kind === "g" ? 0 : 1)).map(s => `<path d="${path(s.v, s.kind === "d")}" fill="none" stroke="${s.c}"${s.kind === "p" ? ' stroke-opacity=".6"' : ""} stroke-width="${s.kind === "g" ? 1.6 : s.kind === "p" ? 1.5 : n > 300 ? 1.8 : 2.4}" stroke-linejoin="round" stroke-linecap="round"${s.kind === "d" && (m.keys || n < 200 || s.v.filter(z => z != null).length < 3) ? ' stroke-dasharray="1 5"' : ""}/>`).join("")}</g>`;
  for (const v of Y) g += `<text x="${G - 9}" y="${y(v) + 4.5}" text-anchor="end">${yl(v)}</text>`;
  if (m.u) g += `<text x="${G}" y="${T - 12}"${m.now != null && x(m.now) < G + 60 ? ' visibility="hidden"' : ""}>${m.u}</text>`;
  let end = -99, high = false;  // high: 선의 이름이 「지금」과 같은 높이에 적혔는지
  for (const [i, t] of ax.t) {  // 가로 눈금의 글이 서로 겹치면 뒤의 것을 뺀다
    const X = x(i), w = wideOf(t), an = X < G + 14 ? 0 : X > W - R - 14 ? 1 : .5;
    if (X - w * an < end + 8) continue;
    end = X + w * (1 - an);
    g += `<text x="${X}" y="${H - 6}" text-anchor="${["start", "middle", "end"][an * 2]}">${t}</text>`;
  }
  if (names) {  // 넓으면 선 끝에 이름을 바로 적는다. 가까운 이름끼리는 벌린다
    const L = S.map(s => { const i = s.v.findLastIndex(v => v != null); return { s, i, x: x(i), y: y(s.v[i]) }; }).sort((a, b) => a.y - b.y);
    for (let i = 1; i < L.length; i++) if (L[i].y - L[i - 1].y < 18) L[i].y = L[i - 1].y + 18;
    for (const l of L) {
      const near = l.x > W - R - 8 || !dots ? [] : S.flatMap(q => [1, 2, 3].map(j => q.v[l.i + j])).filter(v => v != null), up = near.length && near.reduce((a, b) => a + b, 0) / near.length < l.s.v[l.i], Y = l.y + (near.length ? up ? -9 : 19 : 4.5);
      if (l.i === m.now && Y < T + 7) high = true;
      g += `<text class="nm" x="${l.x + 9}" y="${Y}" style="fill:${l.s.kind === "g" ? "var(--sub)" : l.s.c}">${esc(l.s.nm)}</text>`;
    }
  }
  if (m.now != null) {
    const left = m.now > n * .8 || high;
    g += `<text x="${x(m.now) + (left ? -6 : 6)}" y="${T - 10}" text-anchor="${left ? "end" : "start"}" style="fill:var(--ink)">${m.nowt || "지금"}</text>`;
  }
  const last = S.find(s => !s.kind) || S[0], li = last.v.findLastIndex(v => v != null);
  if (S.length < 4 && n < 500 && !sun && last.kind !== "g") g += `<circle class="pop" cx="${x(li)}" cy="${y(last.v[li])}" r="4.5" fill="${last.c}" stroke="var(--bg)" stroke-width="2"/>`;
  if (m.mark != null) {  // 예상의 값을 그 자리에 바로 적는다. 가운데가 없으면 범위의 위아래를 적는다
    const d = S.find(s => s.kind === "d"), v = d && d.v[m.mark], X = x(m.mark), an = X > W - R - 34 ? "end" : "middle", at = (v, dy) => `<text class="nm" x="${Math.min(X + (an === "end" ? 8 : 0), W)}" y="${y(v) + dy}" text-anchor="${an}" style="fill:${m.plain ? "var(--sub)" : color}">${say(near(v), m)}</text>`, near = v => { const k = 10 ** Math.max(0, Math.floor(Math.log10(Math.abs(v) || 1)) - (m.near || 3) + 1); return v >= 1e4 ? Math.round(v / k) * k : v; }, [a, b] = m.band || [[], []];
    const from = last.v[li];
    g += v != null ? `<circle class="pop" cx="${X}" cy="${y(v)}" r="4.5" fill="var(--bg)" stroke="${d.c}" stroke-width="2"/>${at(v, v >= from ? -12 : 22)}` : b[m.mark] != null ? at(b[m.mark], -8) + at(a[m.mark], 18) : "";
  }
  const keys = m.keys ? `<div class="keys">${m.keys.map(([k, t]) => `<span><svg viewBox="0 0 20 8" aria-hidden="true">${k === "band" ? `<path d="M0 0H20V8H0Z" ${m.plain ? 'fill="var(--sub)" fill-opacity=".22"' : `fill="${mix(color, paper(), .7)}"`}/>` : `<path d="M1 4H19" stroke="${k === "real" ? last.c : m.plain ? "var(--sub)" : color}" stroke-width="${k === "p" ? 1.5 : 2.5}" stroke-linecap="round"${k === "d" ? ' stroke-dasharray="1 5"' : ""}${k === "p" ? ' stroke-opacity=".6"' : ""}/>`}</svg>${esc(t)}</span>`).join("")}</div>` : multi && (!big || m.pair) ? `<div class="keys">${S.filter(s => !m.pair || s.kind !== "d").map(s => `<span><svg viewBox="0 0 20 8" aria-hidden="true"><path d="M1 4H19" stroke="${s.c}" stroke-width="2.5" stroke-linecap="round"${s.kind === "d" ? ' stroke-dasharray="1 5"' : ""}/></svg>${esc(s.nm)}</span>`).join("")}${m.pair ? `<span><svg viewBox="0 0 20 8" aria-hidden="true"><path d="M1 4H19" stroke="var(--sub)" stroke-width="2.5" stroke-linecap="round" stroke-dasharray="1 5"/></svg>${WHO[m.plain ? "흐름" : "모델"]}</span>` : ""}</div>` : "";
  el.innerHTML = `${keys}<div class="chart" tabindex="0" role="img" aria-label="${esc(m.n)} 그래프. 좌우 화살표로 값을 볼 수 있습니다"><svg height="${H * z}" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">${g}<g class="cur" visibility="hidden"><line y1="${T - 8}" y2="${H - B}" stroke="var(--ink)"/>${S.map(s => `<circle r="4.5" fill="${s.c}" stroke="var(--bg)" stroke-width="2"/>`).join("")}</g></svg><div class="tip" aria-live="polite"></div></div>${m.note ? `<p class="unit">${m.note}</p>` : ""}`;
  /* 손을 대거나 화살표를 누르면 그 자리의 값을 보인다 */
  const box = el.querySelector(".chart"), cur = box.querySelector(".cur"), tip = box.querySelector(".tip"), marks = cur.querySelectorAll("circle");
  let now = -1;
  const put = i => {
    now = i = clamp(Math.round(i), 0, n - 1);
    const X = x(i);
    let t = "";
    cur.setAttribute("visibility", "visible"); cur.firstChild.setAttribute("x1", X); cur.firstChild.setAttribute("x2", X);
    S.forEach((s, j) => {
      const v = s.v[i], none = v == null || s.kind === "d" && S.some(q => !q.kind && q.v[i] === v);  // 예상의 첫 점은 실제와 이으려고 둔 것이라 두 번 적지 않는다
      marks[j].setAttribute("visibility", none ? "hidden" : "visible");
      if (none) return;
      marks[j].setAttribute("cx", X); marks[j].setAttribute("cy", y(v));
      t += `<div><span style="color:${s.kind === "g" ? "var(--sub)" : s.c}">${esc(s.nm)}</span><b>${sun ? clock(v) : say(v, m)}</b></div>`;
      if (s.kind === "d" && m.band && m.band[0][i] != null && m.band[0][i] !== m.band[1][i]) t += `<div class="h"><span>범위</span><span>${say(m.band[0][i], m)}~${say(m.band[1][i], m)}</span></div>`;
    });
    if (!t && m.band && m.band[0][i] != null) t = `<div><span>범위</span><b>${say(m.band[0][i], m)}~${say(m.band[1][i], m)}</b></div>`;  // 가운데를 예측하지 않고 폭만 보는 것
    tip.innerHTML = `<div class="h">${ax.at(i)}</div>${t || "자료 없음"}`;
    tip.classList.add("on");
    const w = tip.offsetWidth;
    tip.style.transform = `translate(${X * z + 14 + w > W * z ? Math.max(0, X * z - w - 14) : X * z + 14}px, ${T * z + 2}px)`;
  };
  const off = () => { cur.setAttribute("visibility", "hidden"); tip.classList.remove("on"); };
  box.onpointermove = box.onpointerdown = e => put(((e.clientX - box.getBoundingClientRect().left) / z - G - 1) / (W - R - G - 2) * (n - 1));
  box.onpointerleave = box.onblur = off;
  box.onkeydown = e => { const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (d) { e.preventDefault(); put(now < 0 ? li : now + d); } };
}

/* ── 지도. f: [[이름, 시군구 256곳의 값, 날]]. 때가 여럿이면 넘겨 볼 수 있다. gray는 값이 없는 곳을 부르는 말 ── */
const CITY = { 서울: "서울 중구", 인천: "인천 미추홀구", 대전: "대전 서구", 대구: "대구 중구", 광주: "광주 서구", 울산: "울산 남구", 부산: "부산 연제구", 제주: "제주 제주시", 강릉: "강원 강릉시" };
const NEARBY = ["인천 부평구", "경기 수원시 영통구", "경기 고양시 일산동구", "경기 남양주시", "경기 용인시 처인구", "경기 파주시", "경기 김포시"];
const FULL = [158, 0, 830, 1350], NEAR = [312, 82, 338, 356], NEAR_TALL = [306, -10, 350, 569.3];  // 보는 자리(왼쪽, 위, 너비, 높이)
const PACE = [5, 3, 1.5];  // 한 장면을 보이는 초: 느리게 · 보통 · 빠르게
let picked = null, playing = 0, pace = 1;
const stop = () => { clearInterval(playing); playing = 0; };
const ranked = v => v.map((z, i) => [z, i]).filter(z => z[0] != null).sort((a, b) => b[0] - a[0]);
function cuts(m) {
  if (m.cuts) return m.cuts;
  const v = m.f.flatMap(f => f[1]).filter(z => z != null).sort((a, b) => a - b), at = q => v[Math.floor(q * (v.length - 1))];
  const gap = Math.min(...[.17, .34, .5, .67].map((q, i) => at([.34, .5, .67, .84][i]) - at(q)).filter(z => z > 0), at(1) - at(0) || 1), p = 10 ** Math.floor(Math.log10(gap)), st = [5, 2, 1].map(z => z * p).find(z => z <= gap * 1.0001) || p;
  return [...new Set([.17, .34, .5, .67, .84].map(q => +(Math.round(at(q) / st) * st).toPrecision(6)))];
}
const PLAY = '<svg width="14" height="16" viewBox="0 0 14 16" aria-hidden="true"><path d="M1 1l12 7-12 7z" fill="currentColor"/></svg>', STOP = '<svg width="14" height="16" viewBox="0 0 14 16" aria-hidden="true"><path d="M1 1h4v14H1zM9 1h4v14H9z" fill="currentColor"/></svg>';
function mapView(el, m, color, g) {
  stop();
  pace = PACE[Prefs.get("pace")] ? Prefs.get("pace") : 1;
  const home = Prefs.home, mine = home ? g.시군구.indexOf(home.name) : -1;  // 설정한 동네. 수도권이면 수도권부터 보인다
  if (picked == null && mine >= 0) picked = mine;
  let at = m.at ?? m.f.length - 1, near = !m.sky && mine >= 0 && ["서울", "인천", "경기"].includes(home.side), low = false, box = near ? NEAR : FULL;
  const C = cuts(m), K = m.kind === "temp" ? TEMP() : m.kind === "both" ? BOTH() : ramp(color, C.length + 1), hue = v => v == null ? "var(--soft)" : K[C.filter(c => v >= c).length];
  const many = m.f.length > 1, names = g.시군구, part = C.every(Number.isInteger) ? 0 : 1, vals = () => m.f[at][1];
  const stamp = (f, i) => m.years ? (m.f.length <= 8 ? f[0] : i % 5 === 0 ? "’" + f[0].slice(2) : "") : f[0].endsWith("낮") ? "" : f[0].split("/")[1].split("(")[0] + "일";
  el.innerHTML = `<div class="mapbox"><div class="mapcol"><div class="map" style="--r:${box[2] / box[3]}"><svg class="base" viewBox="${box.join(" ")}" role="img" aria-label="시군구 지도. ${esc(m.n)}. 값은 옆의 목록에 있습니다"><g class="land">${g.길.map((d, i) => `<path data-i="${i}" d="${d}"/>`).join("")}</g><g>${g.시도.map(d => `<path class="sd" d="${d}"/>`).join("")}</g><path class="pick" d=""/></svg><svg class="pins" aria-hidden="true"></svg><div class="tip"></div></div></div>
    <div class="aside"><div class="zoom" role="group" aria-label="지도 범위"><button type="button" aria-pressed="${!near}">전국</button><button type="button" aria-pressed="${near}">수도권</button></div><p class="unit">${esc(m.unit || m.n)}${m.u ? `, ${m.u}` : ""}${m.f[m.f.length - 1][1].some(z => z == null) ? `. 옅은 회색은 ${m.gray || "자료 없음"}` : ""}</p>
    <div class="scale">${K.map((k, i) => `<span style="--k:${k}"><i>${i ? say(C[i - 1], { ...m, dd: part }, true) : ""}</i></span>`).join("")}</div>
    ${many ? `<div class="time"><button type="button" class="play"></button><div class="stops">${m.f.map((f, i) => `<button type="button" aria-label="${f[0]}" aria-pressed="false">${stamp(f, i)}</button>`).join("")}<i class="run"></i></div></div><div class="when"><p></p><div class="pace" role="group" aria-label="넘어가는 속도">${["느리게", "보통", "빠르게"].map((t, i) => `<button type="button" aria-pressed="${i === pace}">${t}</button>`).join("")}</div></div>` : ""}<div class="rank"></div></div></div>`;
  const one = q => el.querySelector(q), svg = one("svg"), land = [...svg.querySelectorAll(".land path")], map = one(".map"), pins = one(".pins"), tip = one(".tip"), pick = one(".pick"), rank = one(".rank");
  /* 시 전체의 값뿐이라 구마다 같은 값을 넣은 시는 이름표와 순위에 시 이름으로 적는다. 그런 시가 아니면 null */
  const town = i => (/^(\S+ \S+시) \S+구$/.exec(names[i]) || [])[1];
  const wholes = V => {
    const alike = {};
    names.forEach((_, i) => { const c = town(i); if (c) alike[c] = c in alike && alike[c] !== V[i] ? NaN : V[i]; });
    return i => { const c = town(i); return c && V[i] != null && alike[c] === V[i] ? c : null; };
  };
  /* 지도 위의 이름표. 가장 높고 낮은 곳과 큰 도시를 겹치지 않을 만큼만 적는다 */
  const pin = () => {
    const v = vals(), used = [], W = map.clientWidth / Prefs.scale, H = map.clientHeight / Prefs.scale, last = n => n.split(" ").pop(), whole = wholes(v), short = i => i < 0 ? "" : whole(i) ? last(whole(i)) : /^\S+ \S+시 \S+구$/.test(names[i]) && !near ? names[i].split(" ").slice(1).join(" ").replace("시 ", " ") : /^\S+ \S+구$/.test(names[i]) && (!near || names.filter(n => last(n) === last(names[i])).length > 1) ? names[i] : last(names[i]);  // 「중구」는 여러 도시에 있어 도시 이름을 붙인다
    let t = "";
    const put = (i, nm) => {
      if (i < 0 || v[i] == null) return;
      const s = say(v[i], m, true), w = Math.max(nm.length * 13, s.length * 8.5) / 2 + 4, x = (g.자리[i][0] - box[0]) / box[2] * W, X = Math.abs(Math.min(Math.max(x, w), W - w) - x) < 18 ? Math.min(Math.max(x, w), W - w) : x, Y = (g.자리[i][1] - box[1]) / box[3] * H - (i === mine && !near ? 18 : 0);  // 작은 동네는 테두리가 글자에 겹치므로 위로 올린다
      if (X < w || X > W - w || Y < 18 || Y > H - 20 || used.some(u => Math.abs(u[0] - X) < u[2] + w && Math.abs(u[1] - Y) < 34)) return;
      used.push([X, Y, w]);
      t += `<text x="${X}" y="${Y - 3}">${nm}</text><text class="b" x="${X}" y="${Y + 13}">${s}</text>`;
    };
    put(mine, short(mine));
    if (near || !m.sky) { const o = ranked(v); for (const [, i] of [...o.slice(0, 2), ...o.slice(-2)]) put(i, short(i)); }
    if (near) for (const n of NEARBY) { const i = names.indexOf(n); if (i >= 0) put(i, short(i)); }
    else for (const [c, n] of Object.entries(CITY)) put(names.indexOf(n), !m.sky && n.endsWith("구") ? `${c} ${n.split(" ").pop()}` : c);
    pins.setAttribute("viewBox", `0 0 ${W} ${H}`);
    pins.innerHTML = t;
  };
  const mark = i => pick.setAttribute("d", i == null ? "" : g.길[i]);
  const list = () => {
    const days = m.days && m.days[m.f[at][2]];
    if (days) {  // 날씨는 순위보다 큰 도시들의 하루를 보인다
      const D = Object.entries(days), all = D.flatMap(([, z]) => [z[0], z[1]]), a = Math.min(...all), b = Math.max(...all), s = b - a || 1;
      rank.innerHTML = `<h3>${md(dayOf(m.f[at][2]))} 하루의 최저와 최고, 비나 눈이 올 확률</h3><div class="week">${D.map(([c, [l, h, r]]) => `<div><span>${c}</span><span class="lo">${nf(l, 1).replace("-", "−")}°</span><i style="--a:${(l - a) / s * 100}%;--b:${(b - h) / s * 100}%;--w:${s / Math.max(.1, h - l) * 100}%;--p:${h - l >= s ? 0 : (l - a) / (s - (h - l)) * 100}%"></i><span>${nf(h, 1).replace("-", "−")}°</span><span class="r">${r < 5 ? "<5%" : r >= 95 ? "95%+" : `${Math.round(r / 5) * 5}%`}</span></div>`).join("")}</div>`;
      return;
    }
    // 시 전체의 값뿐인 시는 순위에 한 번만 적는다
    const V = vals(), whole = wholes(V);
    const o = ranked(V), once = o.filter(([, i], k) => !whole(i) || o.findIndex(z => whole(z[1]) === whole(i)) === k), me = picked != null && vals()[picked] != null ? o.findIndex(z => z[0] === V[picked]) + 1 : 0;  // 값이 같으면 같은 차례다(위의 큰 값 옆 글과 같게)
    const shown = low ? once.slice(-8).reverse() : once.slice(0, 8), edge = shown.length && shown[shown.length - 1][0], tied = once.filter(([v]) => say(v, m) === say(edge, m)).length - shown.filter(([v]) => say(v, m) === say(edge, m)).length;  // 목록이 끝난 뒤에도 같은 값으로 적힐 곳. 셋이 넘으면 밝힌다
    rank.innerHTML = `${me ? `<p class="mine"><span>${names[picked]}<small>${o.length}곳 가운데 ${me}번째</small></span><b>${say(vals()[picked], m)}</b></p>` : ""}<div class="sw" role="group" aria-label="차례"><button type="button" aria-pressed="${!low}">높은 곳</button><button type="button" aria-pressed="${low}">낮은 곳</button></div><ol>${shown.map(([v, i], k) => `<li><button type="button" data-i="${i}" aria-pressed="${i === picked}"><span>${once.findIndex(z => z[0] === v) + 1}</span><span>${whole(i) || names[i]}</span><b>${say(v, m)}</b></button></li>`).join("")}</ol>${tied > 2 ? `<p class="unit">${say(edge, m)}인 곳이 ${nf(tied, 0)}곳 더 있습니다.</p>` : ""}`;
  };
  const stops = many ? [...el.querySelectorAll(".stops button")] : [];
  const paint = () => {
    const v = vals();
    land.forEach((p, i) => p.setAttribute("fill", hue(v[i])));
    stops.forEach((b, i) => b.setAttribute("aria-pressed", String(i === at)));
    if (many) { one(".run").style.transform = `translateX(${(at + .5) / stops.length * one(".stops").clientWidth}px)`; one(".when p").textContent = m.f[at][0] + (m.years ? "년" : ""); }
    pin(); list(); mark(picked);
  };
  const hide = () => { tip.classList.remove("on"); mark(picked); };
  const show = (i, e) => {
    mark(i);
    const q = map.getBoundingClientRect(), x = e ? e.clientX - q.left : (g.자리[i][0] - box[0]) / box[2] * q.width, y = e ? e.clientY - q.top : (g.자리[i][1] - box[1]) / box[3] * q.height;
    tip.innerHTML = `<div class="h">${names[i]}</div><div><b>${say(vals()[i], m)}</b></div>`;
    tip.classList.add("on");
    const w = tip.offsetWidth;
    tip.style.transform = `translate(${clamp(x + 14 + w > q.width ? x - w - 14 : x + 14, 0, Math.max(0, q.width - w))}px, ${Math.max(0, y - 58)}px)`;
  };
  svg.onpointermove = e => { const i = e.target.dataset.i; i != null ? show(+i, e) : hide(); };
  svg.onpointerleave = hide;
  svg.onclick = e => { const i = e.target.dataset.i; picked = i == null || +i === picked ? null : +i; list(); mark(picked); if (i != null) show(+i, e); };
  rank.onclick = e => {
    const b = e.target.closest("button");
    if (!b) return;
    const i = b.dataset.i;
    if (i) picked = +i === picked ? null : +i; else low = b.textContent === "낮은 곳";
    list();
    (i ? rank.querySelector(`[data-i="${i}"]`) : [...rank.querySelectorAll(".sw button")][+low]).focus({ preventScroll: true });
    if (i) picked == null ? hide() : show(picked);
  };
  rank.onpointerover = e => { const b = e.target.closest("[data-i]"); if (b && e.pointerType === "mouse") show(+b.dataset.i); };
  rank.onpointerleave = hide;
  const zoom = one(".zoom");
  zoom.onclick = e => {
    const b = e.target.closest("button");
    if (!b || b.getAttribute("aria-pressed") === "true") return;
    for (const q of zoom.children) q.setAttribute("aria-pressed", String(q === b));
    near = b.textContent !== "전국";
    const from = box, to = near ? NEAR_TALL : FULL, t0 = performance.now(), ms = Motion.on() ? 480 : 1;
    pins.innerHTML = "";
    const step = t => {
      const p = clamp((t - t0) / ms), k = p < .5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2;
      box = from.map((v, i) => v + (to[i] - v) * k);
      svg.setAttribute("viewBox", box.join(" "));
      if (p < 1) requestAnimationFrame(step); else pin();
    };
    requestAnimationFrame(step);
  };
  if (many) {
    const key = one(".play"), rest = () => { stop(); key.innerHTML = PLAY; key.setAttribute("aria-label", "재생"); };
    const run = () => { stop(); playing = setInterval(() => { if (!key.isConnected) return stop(); at = (at + 1) % m.f.length; paint(); }, PACE[pace] * 1000); };
    rest();
    one(".stops").onclick = e => { const i = stops.indexOf(e.target.closest("button")); if (i >= 0) { rest(); at = i; paint(); } };  // 직접 고른 장면은 저절로 넘기지 않는다
    key.onclick = () => { if (playing) return rest(); key.innerHTML = STOP; key.setAttribute("aria-label", "멈춤"); at = (at + 1) % m.f.length; paint(); run(); };
    one(".pace").onclick = e => { const all = [...one(".pace").children], i = all.indexOf(e.target.closest("button")); if (i < 0) return; pace = i; Prefs.set("pace", i); all.forEach((b, k) => b.setAttribute("aria-pressed", String(k === i))); if (playing) run(); };
  }
  paint();
}

/* ── 막대. r: [[이름, 값, 견줄 값, 값 대신 적을 글, 이름 아래에 적을 곳]], full: 끝이 정해진 값이면 그 끝(없으면 가장 큰 값이 끝까지 찬다) ── */
function barView(el, m) {
  const v = m.r.flatMap(r => [r[1], r[2] ?? 0]), lo = Math.min(0, ...v), hi = Math.max(0, m.full || 0, ...v), s = hi - lo || 1, z = -lo / s, text = r => r[3] && !m.sign ? r[3] : say(r[1], m), room = Math.max(...m.r.map(r => wideOf(text(r)))) / 12.5 + 1;
  const at = f => `calc((100% - ${room.toFixed(1)}rem) * ${+f.toFixed(4)})`, soft = n => n.replace(/(?<=[가-힣]{2})(도서관|문화센터|솔루션|로직스|타워)/g, "\u200b$1");  // 긴 이름이 꺾여야 하면 뜻이 나뉘는 데서
  const row = ([n, a, c, note, where]) => {
    const past = c != null && c >= a && (c - a) / s < .16;  // 견줄 줄이 값의 글과 겹치면 글을 그 뒤로 민다
    return `<div${Prefs.home && n === Prefs.home.side ? ' class="me"' : ""}><span>${esc(soft(n))}${where || note && m.sign ? `<small>${esc(where || note)}</small>` : ""}</span><i class="${a < 0 ? "neg" : ""}" style="--x:${at(a < 0 ? z + a / s : z)};--w:${at(Math.max(.004, Math.abs(a) / s))};${c != null ? `--m:${at(z + c / s)};` : ""}">${c != null ? "<u></u>" : ""}<b${past ? ` style="left:calc(${at(z + c / s)} + 10px)"` : ""}>${esc(text([n, a, c, note]))}</b></i></div>`;
  };
  el.innerHTML = `${m.cmp ? `<div class="keys"><span><svg viewBox="0 0 20 8" aria-hidden="true"><path d="M0 0h20v8H0z" fill="var(--c)"/></svg>${esc(m.unit || m.n)}</span><span><svg viewBox="0 0 20 8" aria-hidden="true"><path d="M10 0v8" stroke="var(--ink)" stroke-width="2"/></svg>${esc(m.cmp)}</span></div>` : `<p class="unit">${esc(m.unit || m.n)}</p>`}<div class="bars">${m.r.map(row).join("")}</div>`;
}

/* ── 갈래마다 보는 법. 자료가 없는 것은 빠진다 ── */
const months = L => L.map(x => x.includes("-") ? x : `${x.slice(0, 4)}-${x.slice(4)}`);
const map = (n, u, v, more = {}) => v && { n, k: "map", u, f: [["", v]], ...more };
const line = (n, u, s, more = {}) => s && s.length && s.every(r => r[1] && r[1].some(v => v != null)) && { n, k: "line", u, s, ...more };
const bars = (n, u, r, more = {}) => r && r.length && { n, k: "bars", u, r, ...more };
const two = (t, n) => { if (!t) return null; const k = Math.max(0, t.날.length - n); return { start: t.날[k], v: t.날.slice(k).flatMap((_, i) => t.값[k + i]) }; };  // 최근 며칠의 시간마다의 값
/* 관측 지점의 값을 시군구로 옮긴다: 그 시군의 지점이 있으면 그 값, 없으면 사람이 사는 가운데(site/center.py)에서 가까운 세 지점의 거리 가중 평균. 섞기만 하면 강릉이 대관령 때문에 3도나 낮아진다 */
function spread(points, v, g) {
  const [[a, b, c], [d, e, f]] = g.식, at = points.map(p => [a * p[1] + b * p[2] + c, d * p[1] + e * p[2] + f]).map((p, i) => [...p, v[i]]).filter(p => p[2] != null);
  const bare = n => n.split(" ").pop().replace(/[시군]$/, "").replace("울릉도", "울릉"), own = {};
  points.forEach((p, i) => { if (v[i] != null) own[CITY[p[0]] || bare(p[0])] = v[i]; });  // 큰 도시의 지점은 지도에서 그 도시의 이름을 적는 구에 넣는다(「광주」는 경기 광주시가 아니다)
  return g.사람.map(([x, y], i) => {
    const has = own[g.시군구[i]] ?? own[bare(g.시군구[i])];
    if (has != null) return has;
    const near = at.map(p => [Math.hypot(p[0] - x, p[1] - y) + 4, p[2]]).sort((p, q) => p[0] - q[0]).slice(0, 3), w = near.reduce((s, p) => s + 1 / p[0] ** 2, 0);
    return near.reduce((s, p) => s + p[1] / p[0] ** 2, 0) / w;
  });
}
const ahead = (h, city, more) => {  // 석 달 뒤 집값의 예상과, 앞서 한 예상이 얼마나 맞았는지
  const past = [...h.지난].reverse().filter(r => r[1][city]), guess = [...past.map(r => r[1][city][0]), h.시도[city][0]];
  return line(city, "%", [["실제", [...past.map(r => r[1][city][1]), null]], ["예상", guess, "d"]], { lab: [...past.map(r => r[0].replace(/^\d+년 /, "")), "앞으로"], sign: 1, zero: 1, band: [guess.map(v => v - h.폭.시도), guess.map(v => v + h.폭.시도)],
    note: "석 달마다 변할 만큼을 미리 예상한 값과 실제로 변한 값입니다. 옅은 띠는 열에 아홉이 든 폭입니다.", ...more });
};
/* 지난 값에 이어 앞날을 그린다. 가운데를 예측하지 않는 것은 범위의 띠만 있다. x는 analyst/ahead.py의 한 줄 */
const WHO = { 모델: "직접 만든 모델의 예상", 흐름: "지난 흐름을 이은 값(모델 아님)", 계산: "태어난 아기 수로 센 값(모델 아님)", 범위: "예상" };  // 그림 위의 이름표. 모델의 예상은 갈래의 색, 모델이 아닌 것은 회색이다
/* 그림에 보일 만큼만 자른다. 예상이 오른쪽에서 눈에 띄게, 휴대폰에서는 지난 값을 짧게 둔다. 작은 그림(tiny)은 더 짧다 */
function cut(g, tiny) {
  const P = g.지난 || [], F = g.앞 || [], f = F.length, room = g.꼴 === "month" ? tiny ? Math.max(12, f * 3) : innerWidth < 700 ? Math.max(24, f * 3) : 48 : g.꼴 === "days" ? tiny ? 10 : innerWidth < 700 ? 14 : 21 : 99, off = Math.max(0, P.length - room);
  return { P: P.slice(off), F, W: g.되짚음 && g.되짚음.slice(off), off };
}
const future = x => {
  const g = x.그림, L = [], { P, F, W, off } = cut(g), N = P.length, step = g.걸음 || 1, plain = x.근거 !== "모델", more = { of: x.이름, plain, dd: g.자리, note: esc([g.말, W && g.옮김 && `얇은 선이 실제 선을 석 달 뒤로 민 모양인 것은 모델이 오를지 내릴지를 찾지 못해 그때의 값을 거의 그대로 내놓았기 때문입니다. 뒤따라 맞힌 것이 아닙니다.`, x.곁].filter(Boolean).join(" ")), card: new RegExp(x.카드 || `^${x.이름}$`) };
  if (g.여럿) {  // 여러 줄은 색으로 가르고, 예상은 같은 색의 점선으로 잇는다
    const n = g.지난수 || 0, skip = Math.max(0, n - (innerWidth < 700 ? 10 : 21)), all = g.여럿.map(([k, v]) => [k, v.slice(skip)]), m = n - skip;
    return line(g.보기, g.단위, all.flatMap(([k, v]) => m ? [[k, v.map((z, i) => i < m ? z : null)], [`${k} 예상`, v.map((z, i) => i < m - 1 ? null : z), "d"]] : [[k, v, "d"]]), { ...more, each: 1, pair: m ? 1 : 0, zero: 1, lab: all[0][1].map((_, i) => md(dayOf(g.첫, i + skip))), ...(m ? { now: m - 1, nowt: "어제까지" } : {}) });
  }
  if (g.꼴 === "month") for (let i = 0, [y, k] = g.첫.split("-").map(Number), t = y * 12 + k - 1 + off * step; i < N + F.length; i++, t += step) L.push(`${Math.floor(t / 12)}-${String(t % 12 + 1).padStart(2, "0")}`);
  const join = N ? [...Array(N - 1).fill(null), P[N - 1]] : [], at = j => [...join, ...F.map(r => r[j])], mid = F.some(r => r[0] != null), wide = F.some(r => r[1] != null), none = F.map(() => null), ends = F.map((r, i) => r[0] != null || r[1] != null ? i : -1).filter(i => i >= 0);
  const s = [N && [x.이름, [...P, ...none]], W && [`${g.앞서 > 6 ? "한 해" : "석 달"} 앞서 냈을 예상${g.옮김 ? "(그때 값과 거의 같음)" : ""}`, [...W, ...none], "p"], mid && ["예상", at(0), "d"]].filter(Boolean);
  return line(g.보기 || x.이름, g.단위, s, { ...more, band: wide ? [at(1), at(2)] : null, mark: N + (g.짚음 ?? ends[ends.length - 1]), keys: [N && ["real", "지난 값"], mid && ["d", x.근거 === "범위" ? "예상" : WHO[x.근거]], wide && ["band", mid ? "범위" : "지난 움직임으로 본 범위(모델 아님)"], W && ["p", s[1][0]]].filter(Boolean),
    ...(N ? { now: N - 1, nowt: g.지금 ? "지금" : g.꼴 === "month" ? `${+L[N - 1].slice(5)}월까지` : g.꼴 === "years" ? `${+g.첫 + N - 1}년` : `${md(dayOf(g.첫, off + N - 1)).replace(/\(.*/, "")}까지` } : {}),
    ...(g.꼴 === "month" ? { x: "month", lab: L } : g.꼴 === "years" ? { x: "years", first: +g.첫 } : { lab: Array.from({ length: N + F.length }, (_, i) => md(dayOf(g.첫, i + off))) }) });
};
/* 글자 옆에 두는 작은 그림. 지난 값은 실선, 예상은 이어지는 점선, 범위는 옅은 띠. 큰 그래프가 지도나 막대일 때와 카드에서 쓴다 */
function trail(x) {
  let g = x.그림;
  if (!g) return "";
  if (g.여럿) { const [, v] = g.여럿[0], n = g.지난수 || 0; g = { ...g, 지난: v.slice(0, n), 앞: v.slice(n).map(z => [z, null, null]) }; }
  const { P, F } = cut(g, 1), N = P.length, v = [...P, ...F.flat()].filter(z => z != null), lo = Math.min(...v), hi = Math.max(...v), n = N + F.length, X = i => (4 + i / (n - 1 || 1) * 112).toFixed(1), Y = z => (5 + (hi - z) / (hi - lo || 1) * 34).toFixed(1), c = x.근거 === "모델" ? "var(--c)" : "var(--sub)";
  const pts = F.map((r, i) => [N + i, ...r]), mid = [...(N ? [[N - 1, P[N - 1]]] : []), ...pts.filter(r => r[1] != null)], band = [...(N ? [[N - 1, 0, P[N - 1], P[N - 1]]] : []), ...pts.filter(r => r[2] != null)];
  let d = "", pen = 0;
  P.forEach((z, i) => { if (z == null) { pen = 0; return; } d += `${pen ? "L" : "M"}${X(i)} ${Y(z)}`; pen = 1; });
  const end = mid[mid.length - 1];
  return `<svg class="trail" viewBox="0 0 120 44" aria-hidden="true">${band.length > 1 ? `<path d="M${band.map(r => `${X(r[0])} ${Y(r[3])}`).join("L")}L${[...band].reverse().map(r => `${X(r[0])} ${Y(r[2])}`).join("L")}Z" fill="${c}" fill-opacity=".18"/>` : ""}<path d="${d}" fill="none" stroke="var(--ink)" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round"/>${mid.length > 1 ? `<path d="M${mid.map(r => `${X(r[0])} ${Y(r[1])}`).join("L")}" fill="none" stroke="${c}" stroke-width="2.4" stroke-linecap="round" stroke-dasharray=".1 4.6"/><circle cx="${X(end[0])}" cy="${Y(end[1])}" r="3" fill="var(--bg)" stroke="${c}" stroke-width="1.8"/>` : ""}</svg>`;
}
/* 갈래마다의 보는 법에 앞날을 끼운다. 선 그래프로 시작하는 갈래는 맨 앞에, 지도나 막대로 시작하는 갈래는 둘째에. 큰 값이 전국의 값 하나인 기름값과 장바구니는 선을 먼저 둔다.
   이미 있는 그래프와 이름이 같으면 예상을 이은 쪽만 두고, 그보다 훨씬 긴 것은 처음 해를 이름에 적어 남긴다 */
const LINE_FIRST = new Set(["경제/기름값", "경제/장바구니", "날씨/지난 날씨"]);
function outlook(path, list, d) {
  const box = d.앞날 && d.앞날[path], trend = list[0] && list[0].k === "trend", rows = box ? box.줄.filter(x => x.그림 && (x.그림.보기 || trend)) : [], k = box && box.품목;
  if (trend) { const x = rows.find(x => x.이름 === list[0].top.name), m = x && future(x); return m ? [list[0], { ...m, n: "맞힌 기록" }, ...list.slice(1)] : list; }
  const all = rows.map(future).filter(Boolean), have = new Set(all.map(m => m.n));
  list = list.map(m => !have.has(m.n) ? m : m.lab && m.lab.length > 100 ? { ...m, n: `${m.n}, ${m.lab[0].slice(0, 4)}년부터` } : null).filter(Boolean);
  if (k) all.push(bars("석 달 뒤", "%", k.값, { sign: 1, dd: 0, unit: `${k.끝}에는 지금보다 얼마나 다를지, 지난 열 해 같은 때의 움직임으로 본 값`, card: /^먹거리/ }));
  const at = LINE_FIRST.has(path) || list[0] && list[0].k === "line" && list[0].x !== "hour" && list[0].x !== "hours" && list[0].x !== "year" ? 0 : 1;
  return [...list.slice(0, at), ...all, ...list.slice(at)];
}
/* 다른 갈래에 실린 앞날의 그래프를 가져온다. 없으면 null */
const rowsOf = (d, path) => (d.앞날 && d.앞날[path] || { 줄: [] }).줄;
const borrow = (d, path, name, n) => { const x = rowsOf(d, path).find(x => x.이름 === name && x.그림), m = x && future(x); return m ? { ...m, ...(n ? { n } : {}) } : null; };
const babies = (b, n, more) => {
  if (!b) return null;
  const lab = [], N = b.값.length, pad = n ? 12 : 0;
  for (let i = 0, y = +b.시작.slice(0, 4), k = +b.시작.slice(4); i < N + pad; i++) { lab.push(`${y}-${String(k).padStart(2, "0")}`); if (++k > 12) { k = 1; y++; } }
  const real = [...b.값.map(v => v / 100), ...Array(pad).fill(null)], one = ["태어난 아기", real];
  return line("열두 달 동안 태어난 아기", "만 명", n ? [one, ["예상", [...Array(N - 1).fill(null), real[N - 1], ...Array(11).fill(null), b.예상[0] / 100], "d"]] : [one], { x: "month", lab, zero: 1, ...more });
};
const sent = (r, n = 12) => r.slice(0, n).map(x => [x[0].replace("·", ", "), x[1]]);
/* 집값 지도의 회색. 거래를 다 모으지 못한 시도가 있으면 어디이고 언제 채우는지 적는다 */
const thin = h => { const no = h["모으는 곳"] || [], by = h["다 모을 날"]; return !no.length ? "거래가 적은 곳" : `거래가 적은 곳이거나 아직 모으고 있는 곳(${no.join(", ")})입니다.${by ? ` ${+by.slice(5, 7)}월 ${+by.slice(8)}일까지 채웁니다.` : ""}`; };
const lives = (s, k, n, u, unit, more) => { const r = s && s["사는 모습"] && s["사는 모습"][k]; return r ? [map(n, u, r.값, { unit: `${r.해}년 ${unit}`, dd: 1, ...more })] : []; };  // e-지방지표의 시군구 값
const MODES = {
  "예상/한눈에": (d, s) => d.한눈 && d.한눈.내일.length ? [{ n: "한눈에", k: "glance", of: d.한눈, top: Glance.head(d.한눈, Prefs.home) }] : MODES["예상/내일과 이번 주"](d, s),
  "예상/내일과 이번 주": (d, s) => {
    const a = s && s.예측 && s.예측.앞, p = d.가격 && d.가격.예측, from = kst(new Date()), t = (d.날씨 && d.날씨.예상 || []).filter(r => r[0] > from), sun = (d.태양광 && d.태양광.며칠 || []).filter(r => r[0] >= from), days = r => ({ lab: r.map(x => md(dayOf(x[0]))) });
    const e = s && s.예측, real = e ? e.실제.slice(-72) : [], k = real.findLastIndex(v => v != null), fit = a && k > 0 && ymd(e.시작, e.실제.length / 24) === a.시작.slice(0, 10), was = d.가격 && d.가격.실제, join = p && was && ymd(was.날짜, 1) === d.가격.예측.날짜, more = { keys: [["real", "지난 값"], ["d", WHO.모델]] };
    return [fit ? line("전력 사용", "MW", [["실제", [...real.slice(0, k + 1), ...Array(real.length - k - 1 + a.값.length).fill(null)]], ["예상", [...Array(k).fill(null), real[k], ...e.예측.slice(-72).slice(k + 1), ...a.값], "d"]], { x: "hours", start: ymd(e.시작, e.실제.length / 24 - 3), now: k, ...more }) : a && line("전력 사용", "MW", [["예상", a.값, "d"]], { x: "hours", start: a.시작 }),
      join ? line("도매가격", "원", [["실제", [...was.값, ...Array(24).fill(null)]], ["예상", [...Array(23).fill(null), was.값[23], ...p.값], "d"]], { x: "hours", start: was.날짜, now: 23, nowt: "자정", card: /도매가격/, ...more }) : p && line("도매가격", "원", [["예상", p.값, "d"]], { x: "hour", card: /도매가격/ }), borrow(d, "전기/발전원", "태양광 발전량", "태양광") || sun.length > 1 && line("태양광", "MWh", [["예상", sun.map(r => r[1]), "d"]], { ...days(sun), zero: 1, band: [sun.map(r => r[2]), sun.map(r => r[3])], card: /태양광/ }),
      borrow(d, "날씨/지난 날씨", "전국 평균기온", "평균기온") || t.length > 1 && line("평균기온", "°C", [["예상", t.map(r => r[1]), "d"]], { ...days(t), band: [t.map(r => r[1] - r[2]), t.map(r => r[1] + r[2])], card: /평균기온/ })];
  },
  "예상/몇 달 뒤": (d, s) => { const h = d["집값 예상"], f = d["회사 예상"]; return [...(h ? Object.keys(h.시도).map(c => ({ ...(borrow(d, "집값/매매", `${c} 아파트값`) || ahead(h, c)), card: null, n: `${c} 집값`, top: { title: `${c} 아파트값, 앞으로 석 달`, ai: true, big: `${say(h.시도[c][0], { u: "%", sign: 1 })}`, line: Math.abs(h.시도[c][0]) < h.폭.시도 ? "빗나가는 폭이 더 커서, 오르내리는 방향도 틀릴 수 있습니다." : "" } })) : []), ((m => m && { ...m, card: /태어날 아기/ })(borrow(d, "동네/출생", "태어나는 아기", "태어날 아기"))) || babies(s && s.출생, s && s.출생 && s.출생.예상, { n: "태어날 아기", card: /태어날 아기/ }), f && f.주가 ? bars("한 달 뒤 주가", "%", Object.entries(f.주가.값).map(([k, [now, v]]) => [k, (v[1][0] / now - 1) * 100]), { sign: 1, unit: "지금 주가와 비교한 한 달 뒤 예상. 시가총액이 큰 차례", card: /^회사 주가/ }) : f && bars("회사 주가의 폭", "%p", f.곳.map(r => [r[0], r[2] - r[1], null, `${Math.round(r[1])}% ~ +${Math.round(r[2])}%`]), { unit: "막대가 길수록 크게 움직일 것으로 봅니다", card: /주가가 움직일 폭/ })]; },
  "예상/모든 지표": d => {
    const all = Object.values(d.앞날 || {}).flatMap(v => v.줄).filter((x, i, a) => x.잰 && x.근거 !== "범위" && a.findIndex(y => y.이름 === x.이름) === i), gain = all.map(x => [x.이름, Math.round((1 - parseFloat(x.잰[0]) / parseFloat(x.잰[1])) * 100)]).sort((a, b) => b[1] - a[1]);
    return [bars("얼마나 잘 맞나", "%", gain, { dd: 0, unit: "「지금 값이 그대로」라고 볼 때보다 덜 빗나간 만큼. 0보다 작으면 더 빗나간 것입니다. 지난 10년을 되짚어 잰 값" })];
  },
  "예상/맞힌 기록": (d, s) => { const f = s && s.예측, e = d.기록 && d.기록.전력.filter(r => r[4] != null); return [f && line("시간마다", "MW", [["예상", f.예측, "d"], ["실제", f.실제]], { x: "hours", start: f.시작 }), e && e.length > 2 && line("빗나간 정도", "%", [["평균", e.map(r => r[4])]], { lab: e.map(r => md(dayOf(r[0]))), zero: 1 })]; },
  "지금/붐비는 곳": d => { const s = d.지금 && d.지금.서울; return s ? [bars("사람이 많은 곳", "명", (s["사람 많은 곳"] || s["붐비는 곳"]).map(r => [r[0].replaceAll("·", ", "), r[2]]).sort((a, b) => b[1] - a[1]), { unit: "지금 있는 사람" }), s.흐름.length > 2 && line("앞으로 몇 시간", "곳", [["붐비는 곳", s.흐름.slice(0, 12).map((r, i) => i ? null : r[1])], ["예상", s.흐름.slice(0, 12).map(r => r[1]), "d"]], { plain: 1, zero: 1, dd: 0, lab: s.흐름.slice(0, 12).map(r => r[0] ? `${+r[0].slice(11, 13)}시` : "지금"), keys: [["d", "서울시가 낸 예상"]], mark: s.흐름.slice(0, 12).reduce((a, r, i, v) => i && r[1] > v[a][1] ? i : a, 1), card: /^서울 주요 장소/ })] : []; },
  "지금/차와 자전거": d => { const { 충전기: c, 주차장: p, 자전거: k } = d.지금 || {}; return [c && bars("빈 충전기", "대", sent(c.시도)), p && bars("주차장 빈자리", "자리", sent(p.시도), { card: /주차장/ }), k && bars("남은 자전거", "대", sent(k.도시), { card: /자전거/ })]; },
  "지금/공항": d => { const g = d.지금 && d.지금.출국장; return [g && bars("길면 기다리는 시간", "분", g.곳.map(r => [r[0], +(/(\d+)분/.exec(r[1]) || [0, 0])[1], null, r[1]]))]; },
  "지금/도서관과 민원실": d => { const { 도서관: b, 민원실: o } = d.지금 || {}, busy = o && o.곳.filter(r => r[1]); return [b && bars("남은 자리", "자리", b["많은 곳"].map(r => [r[0], r[2], null, null, r[1]])), busy && bars("민원실에서 기다리는 사람", "명", sent(busy), { card: /민원실/ })]; },
  "날씨/예보": (d, s, g) => {
    if (!s || !s.날씨 || !g) return [];
    const { 지점: p, 장면: all } = s.날씨, today = kst(new Date()), at = Math.max(0, all.findIndex(r => r[0] > today)), days = Object.fromEntries((d.날씨 && d.날씨.하늘 || []).map(r => [r[0], r[3]]));
    const of = (i, fix) => all.map(r => [`${md(dayOf(r[0]))} ${r[1]}`, spread(p, r[i], g).map(fix), r[0]]), more = { k: "map", at, days, sky: 1 };
    return [{ n: "기온", u: "°C", kind: "temp", cuts: heat(all.flatMap(r => r[2])), f: of(2, v => Math.round(v * 10) / 10), ...more }, { n: "비나 눈", unit: "비나 눈이 올 확률", u: "%", dd: 0, cuts: [10, 30, 50, 70, 90], f: of(3, v => Math.round(v / 5) * 5), card: /비나 눈/, ...more }];
  },
  "날씨/특보와 자외선": d => { const u = d.지금 && d.지금.자외선, flat = u && !Prefs.home && u.시도.every(r => r[1] === u.시도[0][1]); return [u && !flat && bars("자외선", "", u.시도.map(r => [r[0], r[1], null, `${r[1]} ${r[2]}`]), { unit: `${md(dayOf(u.날))} 하루 가운데 가장 높은 자외선지수(11부터 위험)`, full: 11, dd: 0 })]; },
  "날씨/미세먼지": (d, s) => {
    const w = d["먼지 예상"], days = Object.keys(w ? w.날 : {}).sort().filter(k => k > kst(new Date())), first = days[0];
    const now = d.지금 && d.지금.미세먼지, o = d["오존 예상"], air = Object.keys(o ? o.날 : {}).sort().find(k => k > kst(new Date()));
    return [now && bars("지금", "µg/m³", now.시도.map(r => [r[0], r[5]]).sort((a, b) => b[1] - a[1]), { unit: "시도마다 지금 가장 높은 측정소의 초미세먼지", dd: 0 }),
      first && bars("내일 예상", "µg/m³", Object.entries(w.날[first]).sort((a, b) => b[1][0] - a[1][0]).map(([k, v]) => [k, v[0]]), { unit: `${md(dayOf(first))} 하루 평균 초미세먼지`, dd: 0, card: /^내일 초미세먼지$/ }),
      air && bars("내일 오존", "ppm", Object.entries(o.날[air]).sort((a, b) => b[1][0] - a[1][0]).map(([k, v]) => [k, v[0] / 1000]), { unit: `${md(dayOf(air))} 하루 가운데 가장 높은 때의 오존`, dd: 3, card: /오존$/ }),
      s && s.먼지 && { n: "나빴던 날", unit: "한 해 가운데 초미세먼지가 나빴던 날", k: "map", u: "일", years: 1, card: /나빴던 날$/, f: s.먼지.해.map((y, j) => [String(y), Array.from({ length: s.시군구.length }, (_, i) => (s.먼지.값[i] || [])[j] ?? null)]) }];
  },
  "날씨/해 뜨는 때": (d, s) => [s && s.해 && line(`${s.해.해}년 서울`, "", [["지는 때", s.해.값.map(r => r[1])], ["뜨는 때", s.해.값.map(r => r[0])]], { x: "year", every: 5, sun: 1 })],
  "날씨/지난 날씨": (d, s) => [s && s.기온 && line("올해와 작년", "°C", [[`${s.기온.해 - 1}년`, s.기온.작년, "g"], [`${s.기온.해}년`, s.기온.올해]], { x: "year" })],
  "전기/사용량": (d, s) => {
    const f = d.예측, out = [], fortnight = s && two(s.수요, 14);
    if (f) {
      const real = f.시간.map(r => r[2]), last = real.findLastIndex(v => v != null), today = f.날짜 === kst(new Date()), fix = new Map((today && d["고친 예측"] || []).map(r => [r[0], r.slice(1)]));
      const of = h => fix.get(h) || [f.시간[h][1], f.시간[h][4] ?? null, f.시간[h][5] ?? null], tail = i => f.시간.map((_, h) => h < last || last > 22 ? null : h === last ? real[h] : of(h)[i]);
      const old = s && s.수요 && s.수요.날.indexOf(ymd(f.날짜, -7)), week = s && s.수요 && old >= 0 ? s.수요.값[old].map(v => v == null ? null : v * 10) : null;
      out.push(line(today ? "오늘" : md(dayOf(f.날짜)), "MW", [week && [`지난주 ${WD[dayOf(f.날짜).getUTCDay()]}요일`, week, "g"], last >= 0 && [today ? "오늘" : "실제", real], last < 23 && ["예상", tail(0), "d"]].filter(Boolean), { x: "hour", band: last < 23 ? [tail(1), tail(2)] : null, now: today && last >= 0 && last < 23 ? last : null, nowt: Date.now() - Date.parse(d.갱신) > 54e5 ? `${last}시까지` : "" }));  // 받은 지 오래된 자료의 끝을 「지금」이라고 하지 않는다
    }
    return [...out, fortnight && line("지난 2주", "MW", [["사용량", fortnight.v.map(v => v == null ? null : v * 10)]], { x: "hours", start: fortnight.start })];
  },
  "전기/도매가격": (d, s) => {
    const { 실제: a, 예측: b } = d.가격 || {}, past = s && two(s.가격, 14), join = a && b && ymd(a.날짜, 1) === b.날짜;
    return [join ? line("오늘과 내일", "원", [["실제", [...a.값, ...Array(24).fill(null)]], ["예상", [...Array(23).fill(null), a.값[23], ...b.값], "d"]], { x: "hours", start: a.날짜, now: 23, nowt: "자정" })
      : a ? line("하루", "원", [["실제", a.값]], { x: "hour" }) : b && line("하루", "원", [["예상", b.값, "d"]], { x: "hour" }), past && line("지난 2주", "원", [["도매가격", past.v]], { x: "hours", start: past.start })];
  },
  "전기/발전원": (d, s) => [d.발전원 && bars("하루의 몫", "%", d.발전원.비중.map(r => r.slice(0, 3)), { unit: `${md(dayOf(d.발전원.날))} 하루`, cmp: "최근 4주 평균" }), s && s.전기 && line("시간마다", "MW", Object.entries(s.전기.값), { x: "hours", start: s.전기.시작, zero: 1 }),
    d.태양광 && (d.태양광.며칠 || []).length > 1 && line("앞으로의 태양광", "MWh", [["예상", d.태양광.며칠.map(r => r[1]), "d"]], { lab: d.태양광.며칠.map(r => md(dayOf(r[0]))), zero: 1, band: [d.태양광.며칠.map(r => r[2]), d.태양광.며칠.map(r => r[3])], card: /태양광/ })],
  "전기/요금": d => [d.전기요금 && bars("한 달 요금", "만 원", d.전기요금.값.map(r => [`${r[0]}kWh`, r[1] / 1e4]), { unit: `${d.전기요금.달}월에 쓴 양마다의 요금(저압)`, dd: 1 }), d.전기요금 && bars("1kWh의 값", "원", d.전기요금.단계.map((r, i) => [[`${d.전기요금.구간[0]}까지`, d.전기요금.구간.join("~"), `${d.전기요금.구간[1]} 넘게`][i], parseFloat(r[2])]), { unit: "한 달에 쓴 양(kWh)마다 1kWh의 값(저압, 세금 빼고)", dd: 1, card: /^누진세/ })],
  "전기/전기차": (d, s) => [s && s.전기차 && map("주민 100명에", "대", s.전기차.값)],
  "경제/주가지수": (d, s) => Trend.mode("경제/주가지수", rowsOf(d, "경제/주가지수")) ? [Trend.mode("경제/주가지수", rowsOf(d, "경제/주가지수"))] : s && s.주가 ? ["코스피", "코스닥"].filter(n => s.주가[n]).map(n => line(n, "", [[n, s.주가[n]]], { x: "month", lab: s.주가.달, card: new RegExp(`^${n}`) })) : [],
  "경제/미국 증시": (d, s) => Trend.mode("경제/미국 증시", rowsOf(d, "경제/미국 증시")) ? [Trend.mode("경제/미국 증시", rowsOf(d, "경제/미국 증시"))] : s && s.미국 ? Object.entries(s.미국.값).map(([n, v]) => line(n.replace("필라델피아 ", ""), "", [[n, v]], { x: "month", lab: s.미국.달, card: new RegExp(`^${n.replace("&", "&(?:amp;)?")}`) })) : [],
  "경제/회사 주가": d => [Trend.mode("경제/회사 주가") || d.종목 && bars("1년 사이 주가", "%", d.종목.종목.filter(r => r[3] != null).map(r => [r[0], r[3], null, `${nf(r[1])}원`]), { sign: 1 }), Trend.rank("경제/회사 주가"), d.회사 && bars("영업이익", "조 원", d.회사.이익.map(r => [r[0], r[1] / 1e4, r[2] == null ? null : r[2] / 1e4]), { unit: `${d.회사.올해}년 ${d.회사.때}`, cmp: "한 해 전", card: /영업이익이 가장 많은/ })],
  "경제/ETF": d => { const e = d.ETF; if (!e) return []; return [Trend.mode("경제/ETF", rowsOf(d, "경제/ETF")) || bars("1년 사이 값", "%", e.종목.filter(r => r[4] != null).map(r => [r[0], r[4], null, `${nf(r[1])}원`]), { sign: 1, unit: "순자산이 큰 열 ETF의 1년 사이 변화(분배금 빼고)" }), ...(Trend.rank("경제/ETF") ? [Trend.rank("경제/ETF")] : [bars("순자산", "조 원", e.종목.map(r => [r[0], r[2] / 1e4]), { dd: 1 }),
    bars("많이 오르내린 것", "%", [...e.큰.위, ...e.큰.아래].map(r => [r[0], r[4]]), { sign: 1, unit: "순자산 1,000억 원이 넘는 ETF의 1년 사이 변화", card: /^ETF 가운데/ })])]; },
  "경제/환율": (d, s) => s && s.환율 ? [["1달러", "달러", /^환율/], ["100엔", "엔", /엔/], ["1유로", "유로", /유로/], ["1위안", "위안", /위안/]].filter(r => s.환율[r[1]]).map(([n, k, card]) => line(n, "원", [[n, s.환율[k]]], { x: "month", lab: s.환율.달, card })) : [],
  "경제/금": d => { const g = d.금; return g ? [line(`${g.첫.slice(0, 4)}년부터`, "만 원", [["금 한 돈", g.흐름]], { x: "month", lab: since(g.첫, g.흐름.length), zero: 1 }), line("최근 1년", "만 원", [["금 한 돈", g.날마다.map(r => r[1])]], { lab: g.날마다.map(r => md(dayOf(r[0]))) })] : []; },
  "경제/기름값": (d, s) => { const o = d.생활 && d.생활.기름값; return [s && s.생활 && map("휘발유 1리터", "원", s.생활.값), o && o.흐름.length > 7 && line("날마다", "원", [["전국 휘발유", o.흐름]], { x: "days", start: ymd(o.날, 1 - o.흐름.length), dd: 0 })]; },
  "경제/장바구니": d => { const g = d.장바구니; if (!g) return []; const both = k => [...g[k].오른, ...[...g[k].내린].reverse()].map(r => [r[0], r[4], null, `${nf(r[2])}원`]);
    return [bars("장바구니", "%", g.값.map(r => [r[0], Math.round((r[2] / r[3] - 1) * 1e3) / 10, null, `${nf(r[2])}원`]).sort((a, b) => b[1] - a[1]), { unit: "1년 전보다 바뀐 값", sign: 1 }), bars("채소", "%", both("채소"), { unit: "한 달 사이 많이 오르내린 채소", sign: 1, card: /^한 달 사이 가장 많이 .*채소/ }), bars("과일", "%", both("과일"), { unit: "한 달 사이 많이 오르내린 과일", sign: 1, card: /^한 달 사이 가장 많이 .*과일/ })]; },
  "경제/금리": (d, s) => {
    if (!s || !s.금리) return [];
    const n = d["나라 금리"], lab = months(s.금리.때), some = n => ({ s: s.금리.값.map(([k, v]) => [k, v.slice(-n)]), lab: lab.slice(-n) }), short = some(61);
    return [line("2001년부터", "%", s.금리.값, { x: "month", lab, zero: 1 }), line("최근 5년", "%", short.s, { x: "month", lab: short.lab, zero: 1 }), n && line("미국과의 차이", "%p", [["미국 금리에서 한국 금리를 뺀 값", n.흐름]], { x: "month", lab: since(n.첫, n.흐름.length), zero: 1, sign: 1, dd: 2, card: /^미국과 한국/ })];
  },
  "경제/일과 물가": (d, s) => {
    const of = (n, u, card) => { const b = s && s.통계 && s.통계[n]; return b && line(n, u, Array.isArray(b.값[0]) ? b.값 : [[n, b.값]], { x: "month", lab: months(b.때), zero: 1, card }); };
    return [of("물가", "%", /^물가, /), of("실업률", "%", /^실업률/), of("월급", "만 원", /^월급/), d.실수령 && bars("실수령액", "만 원", d.실수령.표.map(r => [r[0] < 10000 ? `${r[0].toLocaleString()}만 원` : "1억 원", r[2]]), { unit: "연봉마다 세금과 보험료를 떼고 한 달에 받는 돈", dd: 0, card: /의 실수령액/ })];
  },
  "집값/매매": (d, s) => [s && s.집값 && { n: "84㎡ 아파트 중간값", k: "map", u: "억 원", years: 1, cuts: [2, 3, 4, 6, 9, 14], gray: thin(s.집값), f: s.집값.해.map((y, j) => [y, Array.from({ length: s.시군구.length }, (_, i) => { const v = s.집값.값[i] && s.집값.값[i][j]; return v == null ? null : v / 1e4; })]) }, s && s.미분양 && map("미분양", "호", s.미분양.값, { unit: `${s.미분양.때} 미분양 주택, 주민 1,000명에`, dd: 1, cuts: [.1, .5, 1, 3, 6], card: /^미분양이 가장 많은/ }), s && s.땅값 && map("땅값", "%", s.땅값.값, { unit: `${s.땅값.때}까지 한 해 동안 바뀐 땅값`, kind: "both", dd: 1, cuts: [-.6, -.3, -.1, .1, 1, 2.5], card: /^땅값이 가장 많이 오른/ }), ...lives(s, "빈집", "빈집", "%", "전체 집 가운데 사람이 살지 않는 집", { cuts: [4, 7, 10, 14, 18], head: "빈집의 비율이 가장 높은 곳", low: "낮은" })],
  "집값/전월세": (d, s) => [...(s && s.월세 ? [...Object.entries(s.월세.값).map(([k, v]) => map(`${k} 월세`, "만 원", v, k === "오피스텔" ? { card: /^원룸 크기 오피스텔/ } : { head: `${k} 월세 중간값이 가장 비싼 곳`, low: "싼" })), s.월세.변화 && map("원룸 월세 1년 변화", "%", s.월세.변화.값, { unit: `${s.월세.변화.때}까지 1년과 그 앞 1년의 원룸 크기 월세`, kind: "both", dd: 1, cuts: [-3, -1.5, -.5, .5, 2, 3.5], card: /^원룸 크기 월세가 가장 많이 오른/ })] : []), s && s["아파트 월세"] && map("아파트 월세 1년 변화", "%", s["아파트 월세"].값, { unit: `${s["아파트 월세"].때}까지 1년과 그 앞 1년의 아파트 월세`, kind: "both", dd: 1, gray: thin(s.집값 || {}), cuts: [-3, -1.5, -.5, .5, 4, 8], head: "1년 사이 아파트 월세가 가장 많이 오른 곳", low: "적게 오르거나 많이 내린" })],
  "집값/앞으로": d => { const of = d["집값 예상"] ? Object.keys(d["집값 예상"].시도).sort((a, b) => Prefs.home ? (b === Prefs.home.side) - (a === Prefs.home.side) : 0) : [], go = of.map(c => borrow(d, "집값/매매", `${c} 아파트값`, c)).filter(Boolean).map((m, i) => ({ ...m, card: new RegExp(`^${of[i]} `) })); return [...go, ...of.map(c => ahead(d["집값 예상"], c, { card: new RegExp(`^${c} `), ...(go.length ? { n: `${c}, 맞힌 기록` } : {}) }))]; },
  "집값/대출": d => [d.대출 && bars("값의 절반을 빌리면", "만 원", d.대출.시도.map(r => [r[0], Math.round(r[2] / 1e4)]), { unit: "84㎡ 아파트값의 절반을 30년 동안 갚을 때 한 달에", dd: 0 }), d.대출 && bars("빌린 돈마다", "만 원", d.대출["빌린 돈"].map(r => [`${r[0]}억 원`, Math.round(r[2] / 1e4)]), { unit: "30년 동안 갚을 때 한 달에", dd: 0, card: /^3억 원을/ })],
  "집값/청약": d => { const c = d.청약; if (!c) return []; const price = c.값.filter(r => r[7] && /^8[45]/.test(r[6])).sort((a, b) => b[7] - a[7]).slice(0, 12);
    return [bars("시도마다", "건", c.시도.map(r => [r[0], r[1]]), { unit: "접수하고 있거나 곧 접수할 청약", dd: 0 }), bars("분양가", "억 원", price.map(r => [r[0].replace(/\(.*?\)/g, ""), r[7] / 1e4]), { unit: "84㎡ 안팎에서 가장 비싼 층의 분양가", dd: 1 })]; },
  "동네/축제와 장날": (d, s) => [s && s.축제 && map("지난 한 해의 축제", "개", s.축제, { unit: "지난 한 해 동안 열린 축제", dd: 0, cuts: [1, 3, 5, 8, 12] })],
  "동네/밤과 휴일": (d, s) => [s && s["일요일 약국"] && map("일요일에 여는 약국", "곳", s["일요일 약국"], { unit: "주민 10만 명에 일요일에 여는 약국", dd: 0, cuts: [4, 7, 10, 13, 16] })],
  "동네/인구": (d, s) => [s && s.동네 && map("1년 사이 늘거나 준 사람", "%", s.동네.값, { kind: "both", cuts: [-2, -1, -.3, .3, 1, 2] }), s && s["인구 10년"] && map("10년 사이 늘거나 준 사람", "%", s["인구 10년"].값, { unit: `${s["인구 10년"].부터}년 말부터 ${s["인구 10년"].까지}년 말까지 늘거나 준 비율`, kind: "both", cuts: [-15, -8, -2, 2, 10, 25], card: /^10년 사이 인구가 가장 많이 줄어든/ }), s && s.이사 && map("이사로 늘거나 준 사람", "%", s.이사.값, { unit: `${s.이사.해}년에 이사로 늘거나 준 사람, 주민 수에 견준 비율`, kind: "both", cuts: [-2, -1, -.3, .3, 1, 2], card: /^이사로 사람이 가장 많이 늘어난/ }), ...lives(s, "고령인구", "65세 이상", "%", "주민 가운데 65세 이상의 비율", { cuts: [15, 20, 25, 30, 40], head: "65세 이상의 비율이 가장 높은 곳", low: "낮은" }), ...lives(s, "혼자 사는 집", "혼자 사는 집", "%", "전체 가구 가운데 혼자 사는 집의 비율", { cuts: [30, 34, 38, 42, 46], head: "혼자 사는 집의 비율이 가장 높은 곳", low: "낮은" })],
  "동네/출생": (d, s) => { const f = d.생활 && d.생활.출산율; return [babies(s && s.출생, !(d.앞날 && d.앞날["동네/출생"]) && s && s.출생 && s.출생.예상, { n: "1981년부터" }), f && line("합계출산율", "명", [["합계출산율", f.값]], { x: "years", first: f.첫, zero: 1, dd: 2, card: /합계출산율/ })]; },
  "동네/가게와 일자리": (d, s) => s && s.가게 ? [map("가게", "곳", s.가게.가게, { unit: "주민 1,000명에 가게", dd: 0 }), map("일자리", "개", s.가게.일자리, { unit: "주민 1,000명에 일자리", dd: 0, card: /^일하는 사람/ }), s.고용률 && map("고용률", "%", s.고용률.값, { unit: `${s.고용률.때} 고용률(15세가 넘은 주민 가운데 일하는 사람)`, dd: 1, cuts: [55, 60, 65, 70, 75], card: /^고용률이/ })] : [],
  "동네/역과 학교": (d, s) => s && s.둘레 ? [map("지하철역", "%", s.둘레.지하철역, { unit: "지하철역에서 1km 안에 사는 사람", dd: 0, cuts: [1, 20, 40, 60, 80] }), map("초등학교", "%", s.둘레.초등학교, { unit: "초등학교에서 500m 안에 사는 사람", dd: 0, card: /^초등학교에서/ }), map("소아과", "%", s.둘레.소아과, { unit: "소아과에서 1km 안에 사는 사람", dd: 0, card: /^소아과에서/ })] : [],
  "동네/병원과 안전": (d, s) => [s && s.독감 && line("독감", "명", s.독감.이름.map((n, i) => i ? [n, s.독감.값[i]] : [n, s.독감.값[i], "g"]), { lab: s.독감.주, zero: 1, unit: "동네 의원을 찾은 환자 1,000명 가운데 독감이 의심되는 사람, 그날부터 한 주", card: /^독감이 의심되는/ }), s && s.응급실 && map("가장 가까운 응급실까지", "km", s.응급실.값), s && s.교통사고 && map("교통사고", "건", s.교통사고.값, { unit: `${s.교통사고.해}년 교통사고, 주민 1,000명에`, dd: 1, card: /교통사고가 많은/ }), s && s.화재 && map("화재", "건", s.화재.값, { unit: `${s.화재.해}년 화재, 주민 1만 명에`, dd: 1, card: /화재가 많은/ }), ...lives(s, "의사", "의사", "명", "병원에서 일하는 의사, 주민 1,000명에", { cuts: [1.5, 2, 2.5, 3.5, 5], head: "주민 수에 비해 의사가 가장 많은 곳", low: "적은" })],
  "동네/예산": (d, s) => s && s.예산 ? [["자립", "재정자립도", "%", { card: /^재정자립도가 가장 높은/ }], ["복지", "복지에 쓰는 몫", "%", { head: "예산에서 복지의 몫이 가장 큰 곳", low: "작은" }], ["한 사람", "한 사람에 예산", "만 원", { head: "주민 한 사람에 돌아가는 예산이 가장 많은 곳", low: "적은" }]].map(([k, n, u, more]) => map(n, u, s.예산.값[k], more)) : []
};
/* 「2016년 12월」부터 n달의 이름 */
function since(first, n) { const [, y, k] = /(\d+)년 (\d+)월/.exec(first); return Array.from({ length: n }, (_, i) => { const t = +y * 12 + +k - 1 + i; return `${Math.floor(t / 12)}-${String(t % 12 + 1).padStart(2, "0")}`; }); }
/* 기온의 색 구간. 겨울에는 영하를, 여름에는 더위를 나눠 보이게 그때의 폭에 맞춘다 */
function heat(v) { const a = v.filter(x => x != null), mid = 3 * Math.round((Math.min(...a) + Math.max(...a)) / 6), step = Math.max(3, Math.ceil((Math.max(...a) - Math.min(...a)) / 7)); return [-2.5, -1.5, -.5, .5, 1.5, 2.5].map(k => Math.round(mid + k * step)); }

const LANDS = new Set(["전기/전기차", "집값/매매", "집값/전월세", "경제/기름값", "날씨/예보", "날씨/미세먼지", "동네/인구", "동네/가게와 일자리", "동네/역과 학교", "동네/병원과 안전", "동네/밤과 휴일", "동네/축제와 장날", "동네/예산"]);  // 지도의 땅(map.json)을 받아야 하는 갈래
const modes = (path, d, s, g) => outlook(path, (MODES[path](d, s, g) || []).filter(m => m && (m.k !== "map" || g && g.시군구.length === m.f[0][1].length)), d);
/* 지도의 보는 법에 맞는 카드가 없을 때, 값이 가장 높은 곳을 큰 값으로 삼는다 */
function top(m, g) {
  if (m.top) return m.top;
  const o = ranked(m.f[m.f.length - 1][1]), a = o[0], z = o[o.length - 1];
  return { title: m.head, big: g.시군구[a[1]], line: `${say(a[0], m)}입니다. 가장 ${m.low} 곳은 ${g.시군구[z[1]]}(${say(z[0], m)})입니다.` };
}
function draw(el, m, big, g) {
  stop();
  const color = getComputedStyle(document.documentElement).getPropertyValue(`--${big}`).trim();
  ({ line: lineChart, map: mapView, bars: barView, trend: Trend.draw, glance: Glance.draw })[m.k](el, m, color, g, lineChart);
}
return { MODES, modes, trail, draw, stop, top, lands: p => LANDS.has(p), wide };
})();
