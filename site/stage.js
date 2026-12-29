/* 컴퓨터 화면의 오른쪽 그림. index.html이 넓은 화면(1100px부터)에서만 불러온다. 자료는 analyst/stage.py가 낸 dashboard/stage.json이다.
   지도는 경계선 없이 그린다: 땅을 작은 점으로 나누고, 점마다 가장 가까운 동(가게들이 모인 한가운데)의 값을 칠한다.
   그림은 모두 실제 자료이고, 앞날의 값은 예상이라고 적는다. 기기에서 움직임을 줄인 사람에게는 돌지 않고, 시각은 손잡이로 옮긴다. */
"use strict";
const Stage = (() => {
const RAW = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/";
const el = document.getElementById("stage"), $$ = s => el.querySelector(s);
const cv = $$("canvas"), ctx = cv.getContext("2d"), plot = $$(".s-plot"), tip = $$(".tip"), play = $$(".s-play"), prev = $$(".s-prev"), next = $$(".s-next"), speed = $$(".s-speed"), bar = $$("input"), swap = $$(".s-swap");
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const n0 = (v, d = 0) => v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d });
const pm = (v, d = 1) => `${v > 0 ? "+" : ""}${n0(v, d)}`;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v)), mix = (a, b, t) => a + (b - a) * t, ease = t => 1 - (1 - t) ** 3;
const dayOf = d => `${+d.slice(5, 7)}월 ${+d.slice(8, 10)}일(${"일월화수목금토"[new Date(d.slice(0, 10) + "T00:00Z").getUTCDay()]})`;
const INK = "#eceefa", SUB = "#aeb4cf", GROUND = "#0b1437", LINE = "#26315c", NONE = "#1a2449";
const FONT = (px, w = 400) => `${w} ${px}px "Sirius Sans", "Apple SD Gothic Neo", "Malgun Gothic", sans-serif`;
let D = null, W = 0, H = 0, scene = null, at = 0, running = false, last = 0, born = 0, raf = 0, hover = null;

/* 색: 값의 자리(0~1)를 예순네 칸으로 나눈 색띠. 같은 색끼리 모아 한 번에 칠한다 */
function ramp(...stops) {
  const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16)), at = stops.map(([p, c]) => [p, rgb(c)]);
  return Array.from({ length: 64 }, (_, i) => {
    const p = i / 63, k = Math.max(1, at.findIndex(s => s[0] >= p)), [a, x] = at[k - 1], [b, y] = at[k];
    return `rgb(${x.map((v, j) => Math.round(mix(v, y[j], (p - a) / (b - a)))).join()})`;
  });
}
const HEAT = ramp([0, "#3f5bff"], [.22, "#6f9bff"], [.34, "#a9c6ff"], [.5, "#dfe3ee"], [.68, "#ffc46b"], [.84, "#ff8f45"], [1, "#f0532d"]);  // -15~35°C
const BOTH = ramp([0, "#5a9bff"], [.25, "#3f6fd0"], [.5, "#56608a"], [.75, "#c9683c"], [1, "#ff9152"]);  // 내림 파랑, 그대로 회색, 오름 주황
const BLUE = ramp([0, "#26387a"], [.45, "#3f74e6"], [.75, "#8fb6ff"], [1, "#f2f6ff"]);
const CHEAP = ramp([0, "#ffdf6b"], [.3, "#d9b04a"], [.62, "#7f7a6e"], [1, "#34437c"]);  // 쌀수록 밝다

/* ── 땅 ── */
let dots = null;  // 동마다 [가로 km, 세로 km, 시군구, 인구, 땅으로 볼 거리]
const KX = 111.32 * Math.cos(36.3 * Math.PI / 180), KY = 110.95, km = (lng, lat) => [(lng - 127.8) * KX, (36 - lat) * KY];
function land() {
  const a = D.동, out = [];
  for (let i = 0; i < a.length; i += 4) { const [x, y] = km(a[i] / 1000, a[i + 1] / 1000); out.push([x, y, a[i + 2], a[i + 3], 0]); }
  for (const p of out) {  // 이웃이 먼 시골 동은 넓게, 도시의 동은 좁게 본다
    const near = [1e9, 1e9, 1e9, 1e9];
    for (const q of out) { const d = (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2; if (d < near[3]) { near[3] = d; near.sort((m, n) => m - n); } }
    p[4] = near[1] > (/옹진군|신안군|울릉군/.test(D.시군구[p[2]]) ? 20 : 200) ? 4 : clamp(Math.sqrt(near[3]) * .85, 1.6, 10);  // 이웃이 먼 섬은 둘레만 칠한다
  }
  return out;
}
const views = new Map();
/* sides: 보일 시도(없으면 전국). 화면에 맞춘 점들 {x, y, t(시군구), r(사람이 빽빽한 정도 0~1), w(가까운 지점과 무게)} */
function view(sides, room) {
  const key = [sides, W, H].join("|");
  if (views.has(key)) return views.get(key);
  const mine = dots.filter(p => !sides || sides.includes(D.시군구[p[2]].split(" ")[0])), far = p => !sides && p[0] > 175;  // 울릉도는 바다 건너 멀어 지도 크기를 정할 때 뺀다
  const body = mine.filter(p => !far(p) && !(sides && /옹진군/.test(D.시군구[p[2]])));
  const x0 = Math.min(...body.map(p => p[0])), x1 = Math.max(...body.map(p => p[0])), y0 = Math.min(...body.map(p => p[1])), y1 = Math.max(...body.map(p => p[1]));
  const k = Math.min((W - room.x * 2) / (x1 - x0), (H - room.y * 2) / (y1 - y0)), ox = W / 2 - (x0 + x1) / 2 * k, oy = H / 2 - (y0 + y1) / 2 * k;
  const put = (x, y) => [x * k + ox, y * k + oy], step = clamp(H / 88, 6.5, 11), bin = 12, grid = new Map(), cells = [], count = new Map();
  for (const p of mine) { const g = `${Math.floor(p[0] / bin)},${Math.floor(p[1] / bin)}`; grid.has(g) ? grid.get(g).push(p) : grid.set(g, [p]); }
  for (let j = 0, y = step / 2; y < H; y += step * .866, j++) for (let x = step / 2 + (j % 2) * step / 2; x < W; x += step) {
    const gx = (x - ox) / k, gy = (y - oy) / k, bx = Math.floor(gx / bin), by = Math.floor(gy / bin);
    let best = null, d = 1e9;
    for (let a = bx - 1; a <= bx + 1; a++) for (let b = by - 1; b <= by + 1; b++) for (const p of grid.get(`${a},${b}`) || []) { const e = Math.hypot(p[0] - gx, p[1] - gy); if (e < d) { d = e; best = p; } }
    if (best && d <= Math.max(sides ? Math.min(best[4], sides.length > 1 ? 8 : 4.8) : best[4] * 1.2, step / k * .6)) { cells.push({ x, y, t: best[2], p: best, gx, gy }); count.set(best, (count.get(best) || 0) + 1); }
  }
  // 산이라 동의 한가운데가 먼 자리는 바다처럼 비므로, 둘레가 거의 땅인 빈자리를 메운다
  const row = step * .866, id = (x, y) => `${Math.round(x / step * 2)},${Math.round((y - step / 2) / row)}`, have = new Map(cells.map(c => [id(c.x, c.y), c]));
  const SIDE = [[1, 0], [-1, 0], [.5, 1], [-.5, 1], [.5, -1], [-.5, -1]], fill = (x, y, c) => { const e = { x, y, t: c.t, p: c.p, gx: (x - ox) / k, gy: (y - oy) / k }; have.set(id(x, y), e); cells.push(e); count.set(c.p, count.get(c.p) + 1); };
  const beside = (x, y) => SIDE.map(([dx, dy]) => have.get(id(x + dx * step, y + dy * row))).filter(Boolean);
  const empty = () => { const out = []; for (let j = 0, y = step / 2; y < H; y += row, j++) for (let x = step / 2 + (j % 2) * step / 2; x < W; x += step) if (!have.has(id(x, y))) out.push([x, y]); return out; };
  for (let again = 0; again < 3; again++) for (const [x, y, n] of empty().map(([x, y]) => [x, y, beside(x, y)])) if (n.length > 3) fill(x, y, n[again % n.length]);
  let holes = empty(), sea = new Set();  // 바깥 바다와 이어지지 않은 빈자리는 모두 땅이다
  const open = new Map(holes.map(h => [id(...h), h])), todo = holes.filter(([x, y]) => x < step * 1.6 || y < step * 1.6 || x > W - step * 1.6 || y > H - step * 1.6);
  while (todo.length) { const h = todo.pop(), i = id(...h); if (sea.has(i)) continue; sea.add(i); for (const [dx, dy] of SIDE) { const j = id(h[0] + dx * step, h[1] + dy * row); if (open.has(j) && !sea.has(j)) todo.push(open.get(j)); } }
  holes = holes.filter(h => !sea.has(id(...h)));
  for (let again = 0; holes.length && again < 12; again++) holes = holes.filter(([x, y]) => { const n = beside(x, y); if (n.length < 2) return true; fill(x, y, n[again % n.length]); return false; });
  for (const c of cells) c.r = clamp((Math.log10(c.p[3] / (count.get(c.p) * (step / k) ** 2 * .866) + 1) - 1) / 3.1, 0, 1);
  const mid = new Map();  // 시군구의 이름표 자리: 사람이 많은 쪽으로 기운 한가운데
  for (const p of mine) { const m = mid.get(p[2]) || [0, 0, 0]; m[0] += p[0] * p[3]; m[1] += p[1] * p[3]; m[2] += p[3]; mid.set(p[2], m); }
  const v = { cells, step, put, mid: t => { const m = mid.get(t); return m && put(m[0] / m[2], m[1] / m[2]); } };
  views.set(key, v);
  return v;
}

/* ── 지도 장면이 함께 쓰는 그리기 ── */
function paint(v, value, lut, lo, hi, size, now) {
  const bins = new Map(), wave = still ? 1 : (now - born) / 900;
  for (const c of v.cells) {
    const grown = still ? 1 : ease(clamp(wave * 1.8 - (1 - c.y / H) * .8, 0, 1));
    if (!grown) continue;
    const got = value(c), key = got == null ? -1 : Math.round(clamp((got - lo) / (hi - lo), 0, 1) * 63);
    bins.has(key) ? bins.get(key).push(c, grown) : bins.set(key, [c, grown]);
  }
  for (const [key, list] of bins) {
    ctx.fillStyle = key < 0 ? NONE : lut[key];
    ctx.beginPath();
    for (let i = 0; i < list.length; i += 2) { const c = list[i], r = v.step * .47 * size(c) * list[i + 1]; ctx.moveTo(c.x + r, c.y); ctx.arc(c.x, c.y, r, 0, 7); }
    ctx.fill();
  }
  if (hover != null && typeof hover === "number") {  // 가리킨 시군구에 테두리
    ctx.strokeStyle = "#fff"; ctx.lineWidth = 1.2; ctx.beginPath();
    for (const c of v.cells) if (c.t === hover) { const r = v.step * .5; ctx.moveTo(c.x + r, c.y); ctx.arc(c.x, c.y, r, 0, 7); }
    ctx.stroke();
  }
}
function label(x, y, name, value, now, small) {
  const seen = still ? 1 : clamp((now - born - 500) / 300, 0, 1);
  if (!seen) return;
  ctx.globalAlpha = seen; ctx.textAlign = "center"; ctx.lineJoin = "round"; ctx.strokeStyle = "rgba(11,20,55,.86)"; ctx.lineWidth = 5;
  const big = H > 700 ? 1.16 : 1, put = (t, px, w, c, dy) => { ctx.font = FONT(px * big, w); ctx.strokeText(t, x, y + dy * big); ctx.fillStyle = c; ctx.fillText(t, x, y + dy * big); };
  put(name, small ? 12 : 13, 400, "#d3d8ee", value ? -3 : 5);
  if (value) put(value, small ? 13 : 17, 700, "#fff", small ? 12 : 15);
  ctx.globalAlpha = 1;
}
/* 이름표가 서로 겹치면 뒤엣것을 뺀다. list: [시군구 번호, 이름, 값] */
function labels(v, list, now, small) {
  const used = [], h = (small ? 30 : 38) * (H > 700 ? 1.16 : 1);
  for (const [t, name, value] of list) {
    let p = v.mid(t);
    if (!p) continue;
    if (!small && SHIFT[name]) p = [p[0] + SHIFT[name][0], p[1] + SHIFT[name][1]];
    ctx.font = FONT(small ? 13 : 17, 700);
    const w = Math.max(ctx.measureText(value || "").width, name.length * 12.5) / 2 + 4;
    if (p[0] < w || p[0] > W - w || used.some(u => Math.abs(u[0] - p[0]) < u[2] + w && Math.abs(u[1] - p[1]) < h)) continue;
    used.push([p[0], p[1], w]);
    label(p[0], p[1], name, value, now, small);
  }
}
const nearest = (v, x, y) => { let best = null, d = v.step * 1.6; for (const c of v.cells) { const e = Math.hypot(c.x - x, c.y - y); if (e < d) { d = e; best = c; } } return best; };
const town = name => D.시군구.indexOf(name);
const bandLegend = (lut, ends, more = "") => `<span class="band"><i style="background:linear-gradient(90deg,${lut.filter((_, i) => i % 7 === 0).join()})"></i><em>${ends[0]}</em><em>${ends[1]}</em></span>${more}`;
const flat = () => 1, some = i => { const x = Math.sin(i * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); };  // 볼 때마다 같은 흩어진 값

/* ── 장면들. frames: 시각의 수, pace: 한 장면이 넘어가기까지의 초(느리게, 보통, 빠르게), rest: 다 돈 뒤 서 있을 자리, loop: 되풀이 ── */
const SHIFT = { 서울: [22, -14], 인천: [-24, 6], 울산: [14, -10], 부산: [6, 12] };  // 가까운 도시끼리 겹치지 않게
const CITY = { 서울: "서울 중구", 인천: "인천 남동구", 대전: "대전 서구", 대구: "대구 중구", 광주: "전남광주 서구", 울산: "울산 남구", 부산: "부산 연제구", 제주: "제주 제주시" };

function weather() {
  const w = D.날씨, today = kstDay();
  const S = w && w.장면.filter(s => s[0] >= today);
  if (!S || !S.length) return null;
  const from = S.findIndex(s => s[0] > today), v = view(null, { x: 60, y: H * .025 + 8 }), at0 = w.지점.map(([, lng, lat]) => km(lng, lat)), first = Math.max(0, from);
  for (const c of v.cells) if (!c.w) {  // 가까운 지점 넷의 값을 거리에 따라 섞는다
    const near = at0.map(([x, y], i) => [i, (x - c.gx) ** 2 + (y - c.gy) ** 2 + 4]).sort((a, b) => a[1] - b[1]).slice(0, 4), sum = near.reduce((s, r) => s + 1 / r[1], 0);
    c.w = near.map(([i, d]) => [i, 1 / d / sum]);
  }
  const sum = (c, a) => c.w.reduce((s, [i, k]) => s + (a[i] ?? 0) * k, 0);
  for (const s of S) { s.t = v.cells.map(c => sum(c, s[2])); s.p = v.cells.map(c => sum(c, s[3])); }
  v.cells.forEach((c, i) => { c.i = i; });
  const drops = Array.from({ length: Math.min(1500, v.cells.length) }, (_, i) => ({ c: v.cells[Math.floor(some(i + .9) * v.cells.length)], cut: 25 + some(i) * 75, off: some(i + .3), dx: some(i + .6) * 10 - 5 }));
  const cities = Object.entries(CITY).map(([n, k]) => [town(k), n, w.지점.findIndex(p => p[0] === n)]), name = i => w.지점[i][0];
  return {
    title: "앞으로 며칠, 아침과 낮의 기온", frames: S.length, pace: [10, 6, 3.5], loop: true, start: first,
    when: f => `${dayOf(S[f][0])} ${S[f][1]}`,
    say: f => {
      const [, when, t, p] = S[f], i = t.indexOf(when === "아침" ? Math.min(...t) : Math.max(...t)), wet = p.filter(x => x >= 50).length;
      return `${when === "아침" ? "가장 추운 곳은" : "가장 따뜻한 곳은"} ${name(i)}(${n0(t[i], 1)}°C)입니다. ` + (wet ? `${wet === p.length ? "모든 지점" : `${p.length}곳 가운데 ${wet}곳`}에서 비나 눈이 올 확률이 절반을 넘습니다.` : "비나 눈이 올 확률이 절반을 넘는 곳은 없습니다.");
    },
    legend: bandLegend(HEAT, ["-15°C", "35°C"], `<span><svg width="16" height="14" aria-hidden="true"><path d="M5 1v5M11 6v5" stroke="#cfe0ff" stroke-width="1.6" stroke-linecap="round"/></svg>비나 눈이 올 확률. 많이 내릴수록 높습니다</span>`),
    note: "기상청 지점마다의 예상을 가까운 곳끼리 이어 칠했습니다. 먼 날일수록 잘 맞지 않습니다. 출처: 유럽중기예보센터(ECMWF, CC BY 4.0)와 미국 해양대기청 예보를 섞고 기상청 관측에 맞춰 고친 값",
    alive: () => !still,
    draw(now, a, b, t) {
      const A = S[a], B = S[b];
      paint(v, c => mix(A.t[c.i], B.t[c.i], t), HEAT, -15, 35, flat, now);
      const cold = mix(Math.min(...A[2]), Math.min(...B[2]), t), sec = still ? .5 : now / 1000;
      ctx.lineCap = "round";
      for (const snow of [true, false]) {
        ctx.beginPath();
        for (const d of drops) {
          const i = d.c.i, p = mix(A.p[i], B.p[i], t);
          if (p < Math.max(30, d.cut) || (mix(A.t[i], B.t[i], t) < 1.5) !== snow) continue;
          const q = (sec * (snow ? .45 : 1.3) + d.off) % 1, x = d.c.x + d.dx + (snow ? Math.sin((q + d.off) * 6) * 3 : 0), y = d.c.y - 26 + q * 30;
          if (snow) { ctx.moveTo(x + 2.2, y); ctx.arc(x, y, 2.2, 0, 7); } else { ctx.moveTo(x, y); ctx.lineTo(x, y + 7); }
        }
        if (snow) { ctx.fillStyle = "#ffffff"; ctx.fill(); ctx.strokeStyle = "rgba(11,20,55,.7)"; ctx.lineWidth = 1.2; ctx.stroke(); } else { ctx.strokeStyle = "rgba(11,20,55,.6)"; ctx.lineWidth = 3.4; ctx.stroke(); ctx.strokeStyle = "#e4eeff"; ctx.lineWidth = 1.6; ctx.stroke(); }
      }
      labels(v, cities.filter(c => c[2] >= 0).map(([k, n, i]) => [k, n, `${n0(mix(A[2][i], B[2][i], t), 0)}°`]), now);
      return cold;
    },
    hit(x, y, f) {
      const c = nearest(v, x, y);
      return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: [[`${n0(S[f].t[c.i], 1)}°C`, S[f][1] === "아침" ? "최저기온" : "최고기온"], [S[f].p[c.i] < 5 ? "5% 아래" : `${5 * Math.round(S[f].p[c.i] / 5)}%`, "비나 눈이 올 확률"]] };
    },
  };
}

const called = t => D.시군구[t].replace(/^전남광주 (?=\S+구$)/, "광주 ").replace(/^전남광주 /, "전남 ");  // 2026년 7월에 합쳐졌지만 시군구는 부르던 대로 적는다(web._old_names와 같게)
const won = p => [p >= 1e4 && `${n0(Math.floor(p / 1e4))}억`, p % 1e4 && `${n0(p % 1e4)}만`].filter(Boolean).join(" ") + " 원";  // 만 원 단위
const AROUND = [["서울 중구", "서울"], ["인천 남동구", "인천"], ["경기 수원시 팔달구", "수원"], ["경기 고양시 덕양구", "고양"], ["경기 성남시 분당구", "분당"], ["경기 평택시", "평택"], ["경기 파주시", "파주"], ["경기 포천시", "포천"], ["경기 양평군", "양평"], ["경기 이천시", "이천"], ["경기 김포시", "김포"], ["경기 가평군", "가평"], ["경기 안산시 단원구", "안산"], ["경기 의정부시", "의정부"], ["경기 남양주시", "남양주"]];
function homes(where) {
  const h = D.집값;
  if (!h) return null;
  const all = ["서울", "인천", "경기"], side = all.includes(where) ? [where] : all, v = view(side, { x: 30, y: H * .06 + 12 }), n = h.해.length, lg = Math.log10;
  const keys = Object.keys(h.값).map(Number).filter(t => side.includes(D.시군구[t].split(" ")[0])), val = (t, f) => (h.값[t] || [])[f] ?? null;
  const short = t => D.시군구[t].split(" ").slice(1).join(" ").replace(/^(\S+)시 (?=\S+구$)/, "$1 "), eok = p => `${n0(p / 1e4, 1)}억`;
  const same = side.map(k => [k, h["같은 집 5년(%)"][k]]).filter(r => r[1] != null).map(([k, p]) => `${k} ${pm(p)}%`).join(", ");
  return {
    title: `${side.length > 1 ? "서울, 인천, 경기" : where} 84㎡(34평) 아파트값, ${h.해[0]}년부터`, frames: n, pace: [5, 3, 1.5], rest: n - 1, start: 0,
    swap: [["수도권", "수도권"], ...all.map(a => [a, a])], picked: side.length > 1 ? "수도권" : where,
    when: f => `${h.해[f]}년`,
    say: f => {
      const got = keys.map(t => [val(t, f), t]).filter(r => r[0] != null).sort((a, b) => b[0] - a[0]);
      return got.length ? `가장 비싼 곳은 ${short(got[0][1])}(${won(got[0][0])}), 가장 싼 곳은 ${short(got[got.length - 1][1])}(${won(got[got.length - 1][0])})입니다.` : "";
    },
    legend: bandLegend(BLUE, ["1억 원", "30억 원"]),
    note: `그해 팔린 전용면적 80~86㎡ 아파트의 중간값이고, ${dayOf(h["마지막 거래"]).replace(/\(.\)/, "")} 거래까지입니다. 새 아파트가 섞여 같은 집의 오르내림과는 다릅니다. 같은 집끼리 비교하면 5년 전보다 ${side.length > 1 ? `${same}입니다` : `${n0(Math.abs(h["같은 집 5년(%)"][where]), 1)}% ${h["같은 집 5년(%)"][where] > 0 ? "올랐습니다" : "내렸습니다"}`}. 매매를 권유하는 것이 아닙니다. 출처: 국토교통부 실거래가`,
    draw(now, a, b, t) {
      paint(v, c => { const p = val(c.t, a), q = val(c.t, b); return p == null || q == null ? (t < .5 ? p : q) && lg(t < .5 ? p : q) : mix(lg(p), lg(q), t); }, BLUE, 4, lg(3e5), c => .8 + .2 * c.r, now);
      labels(v, side.length > 1 ? AROUND.map(([k, s]) => [town(k), s, ""]) : [...keys].sort((p, q) => val(q, n - 1) - val(p, n - 1)).map(k => { const p = val(k, t < .5 ? a : b); return [k, short(k), p == null ? "" : eok(p)]; }), now, true);
    },
    hit(x, y, f) { const c = nearest(v, x, y), p = c && val(c.t, f); return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: [[p == null ? "자료 없음" : won(p), `${h.해[f]}년 중간값`]] }; },
  };
}

function towns() {
  const p = D.동네;
  if (!p) return null;
  const v = view(null, { x: 60, y: H * .025 + 8 }), got = p.값.map((g, t) => [t, g]).filter(r => r[1] != null).sort((a, b) => b[1] - a[1]), short = t => D.시군구[t].split(" ").slice(1).join(" ");
  const up = got.filter(r => r[1] > 0).length;
  return {
    title: "사람이 모이는 곳, 떠나는 곳", frames: 1, start: 0, when: () => "",
    say: () => `한 해 사이 시군구 ${got.length}곳 가운데 ${up}곳에서 사람이 늘고, ${got.length - up}곳에서 줄었습니다. 가장 많이 늘어난 곳은 ${called(got[0][0])}(${pm(got[0][1])}%)입니다.`,
    legend: bandLegend(BOTH, ["4% 줄어듦", "4% 늘어남"], `<span><svg width="26" height="12" aria-hidden="true"><circle cx="4" cy="6" r="2" fill="${SUB}"/><circle cx="17" cy="6" r="5" fill="${SUB}"/></svg>점이 클수록 빽빽하게 삽니다</span>`),
    note: `${+p.달.slice(0, 4)}년 ${+p.달.slice(5)}월 주민등록 인구를 한 해 전과 비교했습니다. 출처: 행정안전부 주민등록 인구, 소상공인시장진흥공단 상가정보(동의 자리)`,
    draw(now) { paint(v, c => p.값[c.t], BOTH, -4, 4, c => .46 + .6 * c.r, now); labels(v, [...got.slice(0, 7), ...got.slice(-4)].map(([t, g]) => [t, /구$/.test(D.시군구[t]) ? called(t).replace(/^경\S (\S+)시 /, "$1 ") : short(t), `${pm(g)}%`]), now, true); },
    hit(x, y) { const c = nearest(v, x, y), g = c && p.값[c.t]; return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: [[g == null ? "자료 없음" : `${pm(g)}%`, "한 해 사이 인구"]] }; },
  };
}

function fuel() {
  const p = D.생활;
  if (!p) return null;
  const v = view(null, { x: 60, y: H * .025 + 8 }), got = p.값.map((g, t) => [t, g]).filter(r => r[1] != null).sort((a, b) => a[1] - b[1]), lo = got[Math.floor(got.length * .03)][1], hi = got[Math.floor(got.length * .97)][1], low = got[0], top = got[got.length - 1];
  return {
    title: "휘발유는 어디가 쌀까", frames: 1, start: 0, when: () => "",
    say: () => `시군구 평균으로 가장 싼 곳은 ${called(low[0])}(${n0(low[1])}원), 가장 비싼 곳은 ${called(top[0])}(${n0(top[1])}원)입니다.`,
    legend: bandLegend(CHEAP, [`${n0(lo)}원`, `${n0(hi)}원`]),
    note: `${dayOf(p.날)} 시군구마다 주유소의 휘발유 1리터 평균값입니다. 출처: 한국석유공사 오피넷`,
    draw(now) { paint(v, c => p.값[c.t], CHEAP, lo, hi, flat, now); labels(v, Object.entries(CITY).map(([n, k]) => [town(k), n, p.값[town(k)] ? n0(p.값[town(k)]) : ""]), now); },
    hit(x, y) { const c = nearest(v, x, y), g = c && p.값[c.t]; return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: [[g == null ? "자료 없음" : `${n0(g)}원`, "휘발유 1리터"]] }; },
  };
}

/* 서울 121곳. 동그라미의 크기는 사람 수, 색은 붐비는 단계. 지금부터 열두 시간의 예상을 이어 보인다 */
let crowd = null;
const LEVEL = ["여유", "보통", "약간 붐빔", "붐빔"], LEVELS = ["#3d5cc0", "#7f9dff", "#f2b63c", "#ff6b3d"];
async function seoul() {
  if (!crowd || Date.now() - crowd.when > 6e5) crowd = { when: Date.now(), 곳: await fetch(RAW + "now/seoul.json").then(r => r.json()).then(d => d.곳) };
  const now = new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 16).replace("T", " "), rows = crowd.곳.filter(r => r[5] && r[5].length);
  const times = rows[0] && rows[0][5].map(x => x[0]).filter(t => t > now), t0 = rows.map(r => r[4]).sort()[rows.length >> 1];
  if (!rows.length || !times.length || (Date.parse(now.replace(" ", "T") + "Z") - Date.parse(t0.replace(" ", "T") + "Z")) > 36e5) return null;  // 한 시간이 지난 것은 지금이라고 하지 않는다
  const P = rows.map(r => {
    const later = new Map(r[5].map(x => [x[0], x]));
    return { n: r[0].replace(/ ?관광특구$/, ""), f: [[r[1], (r[2] + r[3]) / 2], ...times.map(t => later.has(t) ? [later.get(t)[1], (later.get(t)[2] + later.get(t)[3]) / 2] : null)] };
  });
  for (const p of P) { p.f = p.f.map((x, i) => x || p.f.slice(0, i).reverse().find(Boolean)); p.m = Math.max(...p.f.map(x => x[1])); }
  const pack = () => {  // 큰 것부터 가운데에 가까운 빈자리에 놓는다. 가장 커질 때의 크기로 자리를 잡아 겹치지 않는다
    let k = Math.sqrt(W * H * .6 / P.reduce((s, p) => s + p.m, 0) / Math.PI);
    for (let again = 0; again < 14; again++, k *= .95) {
      const put = [];
      let ok = true;
      for (const p of [...P].sort((a, b) => b.m - a.m)) {
        const r = Math.max(4, Math.sqrt(p.m) * k) + 1.5;
        let set = false;
        for (let s = 0; s < 6000 && !set; s++) {
          const a = s * 2.399963, d = Math.sqrt(s) * 7, x = W / 2 + Math.cos(a) * d * Math.max(1, W / H), y = H / 2 + Math.sin(a) * d * Math.max(1, H / W);
          if (x < r || x > W - r || y < r || y > H - r || put.some(q => Math.hypot(q.x - x, q.y - y) < q.r + r)) continue;
          put.push({ x, y, r }); p.x = x; p.y = y; set = true;
        }
        if (!set) { ok = false; break; }
      }
      if (ok) break;
    }
    return k;
  };
  const k = pack(), rank = l => LEVEL.indexOf(l), hour = t => `${+t.slice(11, 13) < 12 ? "오전" : "오후"} ${+t.slice(11, 13) % 12 || 12}시`, rad = q => Math.max(4, Math.sqrt(q) * k);
  const lines = (n, r) => {  // 동그라미 안에 들어가는 이름만 적는다
    ctx.font = FONT(12.5, 700);
    const words = n.replace(/\(.*?\)/g, "").replace(/(?<=..)(디지털단지역|단지역|입구역|터미널역|한강공원|공원|골목시장|시장|카페거리|거리|광장|대교|병원)$/, " $1").trim().split(/[ ·]+/), half = Math.ceil(words.length / 2);
    const out = words.length > 1 ? [words.slice(0, half).join(" "), words.slice(half).join(" ")] : words;
    return out.every(x => ctx.measureText(x).width < r * 1.75) && r > 12 * out.length ? out : null;
  };
  return {
    title: "서울에서 붐비는 곳", frames: times.length + 1, pace: [7, 4, 2], start: 0, rest: 0,
    when: f => f ? `${hour(times[f - 1])} 예상` : `${hour(t0)}${+t0.slice(14) ? ` ${+t0.slice(14)}분` : ""}`,
    say: f => {
      const many = P.filter(p => rank(p.f[f][0]) >= 2), top = [...P].sort((a, b) => rank(b.f[f][0]) - rank(a.f[f][0]) || b.f[f][1] - a.f[f][1])[0];
      return many.length ? `${P.length}곳 가운데 ${many.length}곳이 평소보다 붐${f ? "빌 것으로 봅니다" : "빕니다"}. 가장 붐비는 곳은 ${top.n}입니다.` : `평소보다 붐비는 곳이 ${f ? "없을 것으로 봅니다" : "없습니다"}.`;
    },
    legend: LEVEL.map((l, i) => `<span><svg width="12" height="12" aria-hidden="true"><circle cx="6" cy="6" r="5.5" fill="${LEVELS[i]}"/></svg>${l}</span>`).join("") + "<span>크기는 사람 수</span>",
    note: "단계는 그곳의 평소와 비교한 것이라, 사람이 많아도 「여유」일 수 있습니다. 동그라미의 자리는 지도의 위치가 아닙니다. 출처: 서울특별시 실시간 도시데이터(SKT, KT 통신 자료로 추정)",
    draw(now, a, b, t) {
      P.forEach((p, i) => {
        const g = still ? 1 : ease(clamp((now - born - Math.hypot(p.x - W / 2, p.y - H / 2)) / 500, 0, 1)), r = mix(rad(p.f[a][1]), rad(p.f[b][1]), t) * g, l = rank((t < .5 ? p.f[a] : p.f[b])[0]);
        if (r <= 0) return;
        ctx.fillStyle = LEVELS[l]; ctx.beginPath(); ctx.arc(p.x, p.y, r, 0, 7); ctx.fill();
        if (hover === p) { ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.stroke(); }
        const s = g > .9 && lines(p.n, r);
        if (s) { ctx.fillStyle = l ? GROUND : "#fff"; ctx.textAlign = "center"; s.forEach((x, j) => ctx.fillText(x, p.x, p.y + 4.5 + (j - (s.length - 1) / 2) * 15)); }
      });
    },
    hit(x, y, f) {
      const p = P.map(p => [Math.hypot(p.x - x, p.y - y) - rad(p.f[f][1]), p]).sort((a, b) => a[0] - b[0])[0];
      return p[0] < 6 && { key: p[1], x: p[1].x, y: p[1].y, head: p[1].n, rows: [[p[1].f[f][0], ""], [`약 ${n0(Math.round(p[1].f[f][1] / 100) * 100)}명`, f ? "예상" : ""]] };
    },
  };
}

/* ── 시간이 가로로 흐르는 그림: 선이 그어지며 끝까지 가고, 가리키면 그때의 값이 나온다 ── */
function flow({ n, lo, hi, step, axis, ticks, body, rows, ...rest }) {
  const m = { l: 58, r: 96, t: 22, b: 34 }, X = i => m.l + i / (n - 1) * (W - m.l - m.r), Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b);
  return {
    frames: 1, start: 0, when: () => "", grow: 1600, ...rest,
    draw(now) {
      const g = still ? 1 : clamp((now - born) / 1600, 0, 1), e = g < .5 ? 2 * g * g : 1 - (2 - 2 * g) ** 2 / 2, edge = X(e * (n - 1));
      ctx.font = FONT(12.5); ctx.lineWidth = 1;
      for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) { ctx.strokeStyle = LINE; ctx.beginPath(); ctx.moveTo(m.l, Y(v)); ctx.lineTo(W - m.r, Y(v)); ctx.stroke(); ctx.fillStyle = SUB; ctx.textAlign = "right"; ctx.fillText(axis(v), m.l - 8, Y(v) + 4); }
      for (const [i, t] of ticks) { ctx.fillStyle = SUB; ctx.textAlign = i ? "center" : "left"; ctx.fillText(t, X(i), H - 10); }
      ctx.save(); ctx.beginPath(); ctx.rect(0, 0, edge + (g < 1 ? 1 : 12), H); ctx.clip(); body(X, Y, "그림", e); ctx.restore();
      if (g < 1) { ctx.strokeStyle = "#ffd23f"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(edge, m.t); ctx.lineTo(edge, H - m.b); ctx.stroke(); }
      ctx.globalAlpha = still ? 1 : clamp((now - born - 1400) / 300, 0, 1); body(X, Y, "이름"); ctx.globalAlpha = 1;
      if (hover != null) { ctx.strokeStyle = "#fff"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(X(hover), m.t); ctx.lineTo(X(hover), H - m.b); ctx.stroke(); }
    },
    hit(x, y) { if (x < m.l - 10 || x > W - m.r + 10) return null; const i = clamp(Math.round((x - m.l) / (W - m.l - m.r) * (n - 1)), 0, n - 1); return { key: i, x: X(i), y: Math.min(y, H - 160), ...rows(i) }; },
  };
}
const FUEL = { 원자력: "#4d8dff", 석탄: "#e2643a", 가스: "#14a88c", 태양광: "#c29208", "그 밖": "#9d7cf0" };
function power() {
  const p = D.전기;
  if (!p) return null;
  const kinds = Object.keys(FUEL), n = p.값.원자력.length, base = Date.parse(p.시작 + ":00:00Z"), when = i => new Date(base + i * 36e5).toISOString();
  const top = [Array(n).fill(0)];
  kinds.forEach((k, j) => { top.push(top[j].map((v, i) => v + (p.값[k][i] || 0))); });
  const sum = top[kinds.length], peak = sum.indexOf(Math.max(...sum)), hi = Math.ceil(Math.max(...sum) / 2e4) * 2e4, sun = p.값.태양광, noon = sun.indexOf(Math.max(...sun.map(v => v || 0)));
  const hour = i => { const h = +when(i).slice(11, 13); return `${dayOf(when(i))} ${h}시`; };
  return flow({
    n, lo: 0, hi, step: 2e4, axis: v => v ? `${v / 1e4}만` : "0", ticks: Array.from({ length: n }, (_, i) => i).filter(i => +when(i).slice(11, 13) % 12 === 0).map(i => [i, +when(i).slice(11, 13) ? "낮 12시" : dayOf(when(i))]),
    title: "하루의 전기는 이렇게 만들어집니다",
    say: () => `${hour(peak)}에 ${n0(sum[peak])}MW로 가장 많이 만들었습니다. 태양광은 ${+when(noon).slice(11, 13)}시쯤 가장 많아 전체의 ${n0(sun[noon] / sum[noon] * 100)}%\u2060였습니다.`,
    legend: kinds.map(k => `<span><svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="${FUEL[k]}"/></svg>${k}</span>`).join("") + "<span>단위 MW</span>",
    note: "집이나 공장에서 바로 쓰는 태양광은 들어 있지 않습니다. 「그 밖」은 다른 신재생과 수력, 유류입니다. 출처: 한국전력거래소",
    body(X, Y, part) {
      if (part === "이름") { ctx.textAlign = "left"; ctx.font = FONT(13, 700); kinds.forEach((k, j) => { const a = top[j][n - 1], b = top[j + 1][n - 1]; if (Y(a) - Y(b) > 13) { ctx.fillStyle = INK; ctx.fillText(k, X(n - 1) + 10, (Y(a) + Y(b)) / 2 + 4); } }); return; }
      kinds.forEach((k, j) => {
        ctx.beginPath(); for (let i = 0; i < n; i++) ctx[i ? "lineTo" : "moveTo"](X(i), Y(top[j + 1][i])); for (let i = n - 1; i >= 0; i--) ctx.lineTo(X(i), Y(top[j][i]));
        ctx.closePath(); ctx.fillStyle = FUEL[k]; ctx.fill(); ctx.strokeStyle = GROUND; ctx.lineWidth = 2; ctx.stroke();
      });
    },
    rows: i => ({ head: hour(i), rows: [[`${n0(sum[i])}MW`, "모두"], ...kinds.map(k => [p.값[k][i] == null ? "없음" : n0(p.값[k][i]), k, FUEL[k]]).reverse()] }),
  });
}
function stocks() {
  const p = D.주가;
  if (!p) return null;
  const n = p.달.length, IDX = [["코스피", "#4d8dff"], ["코스닥", "#e2643a"]], rel = Object.fromEntries(IDX.map(([k]) => [k, p[k].map(v => v / p[k][0] * 100)])), all = IDX.flatMap(([k]) => rel[k]);
  const lo = Math.floor(Math.min(...all) / 25) * 25, hi = Math.ceil(Math.max(...all) / 25) * 25, step = [25, 50, 100].find(s => (hi - lo) / s <= 7) || 200, month = m => `${m.slice(0, 4)}년 ${+m.slice(5)}월`, moved = k => rel[k][n - 1] - 100;
  return flow({
    n, lo, hi, step, axis: v => n0(v), ticks: p.달.map((m, i) => [i, m]).filter(([i, m]) => m.endsWith("-01") && i > 1 || !i).map(([i, m]) => [i, i ? `${m.slice(0, 4)}년` : ""]),
    title: "코스피와 코스닥의 5년",
    say: () => `${month(p.달[0])} 말과 비교하면 ${IDX.map(([k]) => `${k}는 ${n0(Math.abs(moved(k)))}% ${moved(k) > 0 ? "올랐" : "내렸"}`).join("고, ")}습니다.`,
    legend: IDX.map(([k, c]) => `<span><svg width="18" height="8" aria-hidden="true"><path d="M1 4h16" stroke="${c}" stroke-width="3" stroke-linecap="round"/></svg>${k}</span>`).join("") + `<span>${month(p.달[0])} 말을 100으로 봄</span>`,
    note: `달마다 마지막 거래일의 종가이고, ${dayOf(p.날)}까지입니다. 지난 기록일 뿐 매매를 권유하는 것이 아닙니다. 출처: 금융위원회 지수시세정보(한국거래소)`,
    body(X, Y, part) {
      if (part === "이름") { ctx.textAlign = "left"; IDX.forEach(([k]) => { const y = Y(rel[k][n - 1]); ctx.fillStyle = INK; ctx.font = FONT(13, 700); ctx.fillText(k, X(n - 1) + 11, y - 2); ctx.fillStyle = SUB; ctx.font = FONT(13); ctx.fillText(n0(p[k][n - 1], 2), X(n - 1) + 11, y + 14); }); return; }
      ctx.strokeStyle = "#5a668f"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(X(0), Y(100)); ctx.lineTo(X(n - 1), Y(100)); ctx.stroke();
      IDX.forEach(([k, c]) => {
        ctx.beginPath(); rel[k].forEach((v, i) => ctx[i ? "lineTo" : "moveTo"](X(i), Y(v))); ctx.strokeStyle = c; ctx.lineWidth = 2.6; ctx.lineJoin = "round"; ctx.stroke();
        ctx.beginPath(); ctx.arc(X(n - 1), Y(rel[k][n - 1]), 5, 0, 7); ctx.fillStyle = c; ctx.fill(); ctx.strokeStyle = GROUND; ctx.lineWidth = 2; ctx.stroke();
      });
    },
    rows: i => ({ head: `${month(p.달[i])} 말`, rows: IDX.map(([k, c]) => [n0(p[k][i], 2), k, c]) }),
  });
}

const SCENES = { 전기: power, 지금: seoul, 집값: homes, 동네: towns, 생활: fuel, 주가: stocks, 날씨: weather };
const kstDay = () => new Date(Date.now() + 9 * 36e5).toISOString().slice(0, 10);

/* ── 돌리기 ── */
function words() {
  const f = Math.round(at) % scene.frames;
  $$(".s-when").textContent = scene.when(f);
  $$(".s-say").textContent = scene.say(f);
  if (scene.frames > 1) { bar.value = f; bar.setAttribute("aria-valuetext", scene.when(f)); bar.style.setProperty("--at", `${f / (scene.frames - 1) * 100}%`); }
  prev.disabled = !scene.loop && f === 0; next.disabled = !scene.loop && f === scene.frames - 1;
  cv.setAttribute("aria-label", `${scene.title}. ${scene.when(f)} ${scene.say(f)}`);
}
const HOLD = .78, KEY = "stage-speed";  // 한 장면의 열에 여덟쯤은 가만히 있고, 나머지에 다음으로 옮겨 간다
let pace = 1, glide = null;  // pace: 고른 속도(다음에 열 때도 쓴다), glide: 앞뒤 단추로 옮겨 가는 중
try { const v = localStorage.getItem(KEY); if (v === "0" || v === "2") pace = +v; } catch {}
const marks = () => { for (const b of speed.querySelectorAll("button")) b.setAttribute("aria-pressed", +b.value === pace); };
function button() {
  play.innerHTML = running ? '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 4h3v12H6zM11 4h3v12h-3z"/></svg>멈춤' : '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 3.5v13l11-6.5z"/></svg>재생';
}
function tick(now) {
  raf = 0;
  if (!scene) return;
  const dt = Math.min(64, now - last);
  last = now;
  if (running && now - born > 900) {
    at += dt / (scene.pace[pace] * 1000);
    if (at >= scene.frames - (scene.loop ? 0 : 1)) {
      if (scene.loop) at -= scene.frames; else { at = scene.rest; running = false; button(); }
    }
  }
  if (glide && (glide.p += dt / 450) >= 1) glide = null;
  const n = scene.frames, back = glide && glide.by < 0, from = n < 2 ? 0 : glide && !back ? (at - 1 + n) % n : Math.floor(at);
  const t = glide ? back ? 1 - glide.p : glide.p : clamp((at - from - HOLD) / (1 - HOLD), 0, 1), b = scene.loop ? (from + 1) % n : Math.min(from + 1, n - 1);
  ctx.clearRect(0, 0, W, H);
  scene.draw(now, from, n > 1 ? b : 0, n > 1 ? t * t * (3 - 2 * t) : 0);
  const face = glide ? at : n > 1 ? (from + (t > .5 ? 1 : 0)) % n : 0;
  if (scene.face !== face) { scene.face = face; const keep = at; at = face; words(); at = keep; }
  if (running || glide || now - born < 2000 || (scene.alive && scene.alive() && !paused)) wake();
}
let paused = false, held = false;  // paused: 멈춤을 눌러 비와 눈까지 멎음, held: 고른 장면에 머무름
const wake = () => { if (!raf) raf = requestAnimationFrame(t => { if (!last || t - last > 500) last = t; tick(t); }); };
function size() {
  const r = plot.getBoundingClientRect(), k = Math.min(devicePixelRatio || 1, 2);
  if (!r.width || (Math.round(r.width) === W && Math.round(r.height) === H)) return false;
  W = Math.round(r.width); H = Math.round(r.height);
  cv.width = W * k; cv.height = H * k;
  ctx.setTransform(k, 0, 0, k, 0, 0);
  views.clear();
  return true;
}
let asked = 0, topic = "", place = "";
/* quiet: 창의 크기가 바뀌거나, 멈춰 놓고 볼 곳만 바꿀 때. 보던 시각과 멈춤을 그대로 둔다 */
async function show(name, where = "", quiet = false) {
  const me = ++asked;
  topic = name; place = where;
  if (!D) return;
  size();
  const made = await Promise.resolve().then(() => SCENES[name] && SCENES[name](where)).catch(() => null);
  if (me !== asked) return;
  el.classList.toggle("empty", !made);
  if (!made) { scene = null; $$("h2").textContent = ""; $$(".s-say").textContent = "지금은 그림으로 보일 자료를 받지 못했습니다. 잠시 뒤에 다시 눌러 보세요."; return; }
  const kept = Math.round(at);
  scene = made; hover = null; glide = null; tip.hidden = true; if (!quiet) paused = held = false;
  at = quiet ? Math.min(kept, scene.frames - 1) : still ? scene.rest ?? scene.start : scene.start; born = quiet ? -1e4 : performance.now(); last = 0;
  running = quiet ? running && scene.frames > 1 : !still && scene.frames > 1;
  $$("h2").textContent = scene.title;
  $$(".s-legend").innerHTML = scene.legend;
  $$(".s-note").textContent = scene.note;
  $$(".s-time").hidden = scene.frames < 2;
  bar.max = scene.frames - 1;
  swap.innerHTML = (scene.swap || []).map(([v, t]) => `<button type="button" value="${v}" aria-pressed="${v === scene.picked}">${t}</button>`).join("");
  scene.face = null;
  button(); words(); wake();
  if (size()) return show(name, where, quiet);  // 글이 바뀌어 그림 자리가 달라졌으면 그 크기로 다시 놓는다
}

/* 직접 고른 장면은 다시 「재생」을 누를 때까지 그대로 둔다 */
const stay = f => { running = false; held = true; glide = null; at = f; button(); words(); scene.face = f; };
const step = by => { const n = scene.frames, f = (Math.round(at) % n + by + n) % n; stay(f); if (!still) glide = { by, p: 0 }; wake(); };
play.addEventListener("click", () => { running = !running; paused = held = !running; glide = null; at = running ? scene.loop || at < scene.frames - 1.01 ? at : 0 : Math.round(at) % scene.frames; last = 0; button(); words(); wake(); });
bar.addEventListener("input", () => { stay(+bar.value); wake(); });
prev.addEventListener("click", () => step(-1)); next.addEventListener("click", () => step(1));
speed.addEventListener("click", e => { if (!e.target.value) return; pace = +e.target.value; try { localStorage.setItem(KEY, pace); } catch {} marks(); });
marks();
swap.addEventListener("click", e => { if (e.target.value) show(topic, e.target.value, held); });
cv.addEventListener("pointermove", e => {
  if (!scene || !scene.hit) return;
  const r = cv.getBoundingClientRect(), got = scene.hit(e.clientX - r.left, e.clientY - r.top, scene.face || 0);
  if ((got ? got.key : null) !== hover) { hover = got ? got.key : null; wake(); }
  tip.hidden = !got;
  if (!got) return;
  tip.replaceChildren(Object.assign(document.createElement("span"), { textContent: got.head }), ...got.rows.map(([v, k, c]) => {
    const row = document.createElement("div"), b = document.createElement("b");
    if (c) { const i = document.createElement("i"); i.style.background = c; row.append(i); }
    b.textContent = v; row.append(b, k ? ` ${k}` : "");
    return row;
  }));
  tip.style.left = `${clamp(got.x > W / 2 ? got.x - tip.offsetWidth - 16 : got.x + 16, 4, W - tip.offsetWidth - 4)}px`;
  tip.style.top = `${clamp(got.y - tip.offsetHeight / 2, 4, H - tip.offsetHeight - 4)}px`;
});
cv.addEventListener("pointerleave", () => { hover = null; tip.hidden = true; wake(); });
let rz;
new ResizeObserver(() => { clearTimeout(rz); rz = setTimeout(() => { if (D && scene && size()) show(topic, place, true); }, 120); }).observe(plot);

/* 땅(land.json)은 한 달에 한 번쯤, 값(stage.json)은 수집할 때마다 바뀐다. 둘의 시군구 차례가 달라도 이름으로 맞춘다 */
const get = n => fetch(`${RAW}data/dashboard/${n}.json`).then(r => { if (!r.ok) throw r.status; return r.json(); });
Promise.all([get("stage"), get("land"), document.fonts.load(FONT(13, 700)).catch(() => 0)]).then(([d, l]) => {
  const at = l.시군구.map(n => d.시군구.indexOf(n));
  for (let i = 2; i < l.동.length; i += 4) l.동[i] = at[l.동[i]];
  D = d; D.동 = l.동; dots = land().filter(p => p[2] >= 0);
  if (topic) show(topic, place);
}).catch(() => document.body.classList.add("solo"));  // 자료를 못 받으면 한 줄짜리 화면으로 돌아간다
return { show };
})();
