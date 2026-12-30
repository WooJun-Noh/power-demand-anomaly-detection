/* 컴퓨터 화면의 오른쪽 그림. index.html이 넓은 화면(1100px부터)에서만 불러온다. 자료는 analyst/stage.py가 낸 dashboard/stage.json이다.
   지도는 경계선 없이 그린다: 땅을 작은 점으로 나누고, 점마다 가장 가까운 동(가게들이 모인 한가운데)의 값을 칠한다.
   그림은 모두 실제 자료이고, 앞날의 값은 예상이라고 적는다. 기기에서 움직임을 줄인 사람에게는 돌지 않고, 시각은 손잡이로 옮긴다. */
"use strict";
const Stage = (() => {
const RAW = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/";
const el = document.getElementById("stage"), $$ = s => el.querySelector(s);
const cv = $$("canvas"), ctx = cv.getContext("2d"), plot = $$(".s-plot"), tip = $$(".tip"), play = $$(".s-play"), prev = $$(".s-prev"), next = $$(".s-next"), speed = $$(".s-speed"), bar = $$("input"), swap = $$(".s-swap");
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const n0 = (v, d = 0) => v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-(0(\.0+)?)$/, "$1");  // 「-0」은 0으로 적는다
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
const WARM = ramp([0, "#222d63"], [.35, "#7a4a86"], [.65, "#e2643a"], [1, "#ffdf6b"]);  // 비싸거나 심할수록 밝다
const GREEN = ramp([0, "#20405c"], [.45, "#14a88c"], [.75, "#7fdcc0"], [1, "#effff8"]);
const FAR = ramp([0, "#1f7f78"], [.3, "#4f6f9a"], [.6, "#b06a4a"], [1, "#ffb067"]);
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
      return `${when === "아침" ? "가장 추운 곳은" : "가장 따뜻한 곳은"} ${name(i)}(${n0(t[i], 1)}°C)입니다. ${when === "아침" ? "자정부터 낮 12시 사이에 " : "낮 12시부터 자정 사이에 "}` + (wet ? `${wet === p.length ? "모든 지점" : `${p.length}곳 가운데 ${wet}곳`}에서 비나 눈이 올 확률이 절반을 넘습니다.` : "비나 눈이 올 확률이 절반을 넘는 곳은 없습니다.");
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
      return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: [[`${n0(S[f].t[c.i], 1)}°C`, S[f][1] === "아침" ? "아침 최저기온" : "최고기온"], [S[f].p[c.i] < 5 ? "5% 아래" : `${5 * Math.round(S[f].p[c.i] / 5)}%`, "비나 눈이 올 확률"]] };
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
    draw(now) { paint(v, c => p.값[c.t], CHEAP, lo, hi, flat, now); labels(v, cities(p.도시, g => n0(g)), now); },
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
      const gap = ticks.length > 1 ? X(ticks[1][0]) - X(ticks[0][0]) : 1, skip = Math.ceil((Math.max(...ticks.map(t => ctx.measureText(t[1]).width)) + 10) / gap);  // 폭이 좁아 글이 붙으면 하나 걸러 적는다
      for (const [i, t] of ticks.filter((_, j) => (ticks.length - 1 - j) % skip === 0)) { ctx.fillStyle = SUB; ctx.textAlign = i ? "center" : "left"; ctx.fillText(t, X(i), H - 10); }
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
/* 하루 스물네 시간이 가로, 날이 세로인 색칠한 표. 언제 많고 비싼지가 한눈에 보인다 */
function hours({ p, lo, hi, lut, say1, tip1, ...rest }) {
  const m = { l: 96, r: 18, t: 12, b: 36 }, n = p.날.length, w = () => (W - m.l - m.r) / 24, h = () => (H - m.t - m.b) / n;
  return {
    frames: 1, start: 0, when: () => "", ...rest,
    draw(now) {
      const cw = w(), ch = h();
      p.값.forEach((row, j) => {
        const g = still ? 1 : ease(clamp((now - born - j * 26) / 420, 0, 1));
        if (!g) return;
        ctx.globalAlpha = g;
        row.forEach((v, i) => { ctx.fillStyle = lut[Math.round(clamp((v - lo) / (hi - lo), 0, 1) * 63)]; ctx.fillRect(m.l + i * cw + 1, m.t + j * ch + 1, cw - 2, ch - 2); });
        if (ch > 15 || (n - 1 - j) % 2 === 0) { const red = [0, 6].includes(new Date(p.날[j] + "T00:00Z").getUTCDay()) || (p.쉬는날 || []).includes(p.날[j]); ctx.fillStyle = red ? "#ffb08a" : SUB; ctx.font = FONT(12.5, red ? 700 : 400); ctx.textAlign = "right"; ctx.fillText(dayOf(p.날[j]).replace("월 ", "/").replace("일", ""), m.l - 9, m.t + j * ch + ch / 2 + 4.5); }
      });
      ctx.globalAlpha = 1; ctx.fillStyle = SUB; ctx.font = FONT(12.5); ctx.textAlign = "center";
      for (let i = 0; i < 24; i += 3) ctx.fillText(`${i}시`, m.l + (i + .5) * cw, H - 12);
      if (hover != null) { const j = Math.floor(hover / 24), i = hover % 24; ctx.strokeStyle = "#fff"; ctx.lineWidth = 2; ctx.strokeRect(m.l + i * cw, m.t + j * ch, cw, ch); }
    },
    hit(x, y) {
      const i = Math.floor((x - m.l) / w()), j = Math.floor((y - m.t) / h());
      return i < 0 || j < 0 || i > 23 || j >= n ? null : { key: j * 24 + i, x: m.l + (i + .5) * w(), y: m.t + (j + .5) * h(), head: `${dayOf(p.날[j])} ${i}시`, rows: [tip1(p.값[j][i])] };
    },
  };
}
function demand() {
  const p = D.수요;
  if (!p || p.날.length < 7) return null;
  const all = p.값.flat(), hi = Math.max(...all), lo = Math.min(...all), k = all.indexOf(hi), q = all.indexOf(lo), when = i => `${dayOf(p.날[Math.floor(i / 24)])} ${i % 24}시`;
  return hours({
    p, lo, hi, lut: BLUE, tip1: v => [`${n0(v * 10)}MW`, "전국 전력 사용"],
    title: p.날.length === 28 ? "네 주 동안의 전력 사용" : `${p.날.length}일의 전력 사용`, say: () => `가장 많이 쓴 때는 ${when(k)}(${n0(hi * 10)}MW), 가장 적게 쓴 때는 ${when(q)}(${n0(lo * 10)}MW)입니다.`,
    legend: bandLegend(BLUE, [`${n0(lo * 10)}MW`, `${n0(hi * 10)}MW`], "<span>밝을수록 많이 씀</span>"), note: "한 줄이 하루이고, 주말과 공휴일은 주황색으로 적었습니다. 하루가 다 찬 날만 있습니다. 출처: 한국전력거래소",
  });
}
function smp() {
  const p = D.가격;
  if (!p || p.날.length < 7) return null;
  const all = p.값.flat(), sort = [...all].sort((a, b) => a - b), lo = sort[Math.floor(sort.length * .02)], hi = sort[Math.floor(sort.length * .98)], top = Math.max(...all), k = all.indexOf(top);
  const hour = Array.from({ length: 24 }, (_, i) => p.값.reduce((s, r) => s + r[i], 0) / p.날.length), dear = hour.indexOf(Math.max(...hour)), cheap = hour.indexOf(Math.min(...hour));
  return hours({
    p, lo, hi, lut: WARM, tip1: v => [`${n0(v, 1)}원`, "1kWh 도매가격"],
    title: "전기 도매가격은 언제 비쌀까", say: () => `평균하면 ${dear}시가 가장 비싸고(${n0(hour[dear])}원) ${cheap}시가 가장 쌉니다(${n0(hour[cheap])}원). 가장 비쌌던 때는 ${dayOf(p.날[Math.floor(k / 24)])} ${k % 24}시(${n0(top)}원)입니다.`,
    legend: bandLegend(WARM, [`${n0(lo)}원`, `${n0(hi)}원`], "<span>밝을수록 비쌈</span>"), note: "한 줄이 하루입니다. 집에서 내는 전기요금이 아니라 발전소가 전기를 팔 때 받는 값(육지 SMP)입니다. 출처: 한국전력거래소",
  });
}

/* 시군구마다의 값 하나를 칠한 전국 지도 */
const NAMED = t => /구$/.test(D.시군구[t]) ? called(t).replace(/^경\S (\S+)시 /, "$1 ") : D.시군구[t].split(" ").slice(1).join(" ") || D.시군구[t];
function map({ value, lut, lo, hi, tip1, names, size = flat, over, ...rest }) {
  const v = view(null, { x: 60, y: H * .025 + 8 });
  return {
    frames: 1, start: 0, when: () => "", ...rest,
    draw(now, a) { paint(v, c => value(c.t, a), lut, lo, hi, size, now); if (over) over(v, now); labels(v, names(a), now); },
    hit(x, y, f) { const c = nearest(v, x, y); return c && { key: c.t, x: c.x, y: c.y, head: called(c.t), rows: tip1(c.t, f) }; },
  };
}
const cities = (own, say) => Object.entries(CITY).map(([n, k]) => { const g = (own || {})[n]; return [town(k), n, g == null ? "" : say(g)]; });  // 도시 전체의 값. 구 하나의 값을 도시 이름 밑에 적지 않는다
const order = a => a.map((g, t) => [t, g]).filter(r => r[1] != null).sort((x, y) => y[1] - x[1]);
const swaps = (list, where) => ({ swap: list.map(k => [k, k]), picked: list.includes(where) ? where : list[0] });
function cars() {
  const p = D.전기차;
  if (!p) return null;
  const got = order(p.값);
  return map({
    value: t => p.값[t], lut: GREEN, lo: 0, hi: 2.2, names: () => cities(p.도시, g => n0(g, 1)), tip1: t => [[p.값[t] == null ? "뺀 곳" : `${n0(p.값[t], 1)}대`, "주민 100명에"]],
    title: "전기차는 어디에 많을까", say: () => `주민 100명에 ${n0(p.평균, 1)}대꼴입니다. 가장 많은 곳은 ${called(got[0][0])}(${n0(got[0][1], 1)}대), 가장 적은 곳은 ${called(got[got.length - 1][0])}(${n0(got[got.length - 1][1], 1)}대)입니다.`,
    legend: bandLegend(GREEN, ["0대", "2.2대 이상"]), note: `${p.때[0]}년 ${p.때[1]}월에 등록된 자가용만 셌습니다. 주민 수에 비한 대수가 전국 평균의 두 배를 넘는 ${p.값.length - got.length}곳은 다른 곳에서 타는 차가 등록되어 있을 수 있어 비워 뒀습니다. 제주와 울릉도는 실제로 전기차가 많은 섬이라 그대로 뒀습니다. 출처: 한국교통안전공단, 행정안전부 주민등록 인구`,
  });
}
function rents(where) {
  const p = D.월세;
  if (!p) return null;
  const s = swaps(["오피스텔", "빌라"], where), v = p.값[s.picked], got = order(v), ends = i => `${called(got[i][0])}(${n0(got[i][1])}만 원)`;
  return map({
    ...s, value: t => v[t], lut: BLUE, lo: 25, hi: 90, names: () => cities(p.도시[s.picked], g => `${n0(g)}만`), tip1: t => [[v[t] == null ? "계약이 적음" : `${n0(v[t])}만 원`, `원룸 크기 ${s.picked} 월세`]],
    title: `원룸 크기 ${s.picked} 월세`, say: () => `시군구 가운데 가장 비싼 곳은 ${ends(0)}, 가장 싼 곳은 ${ends(got.length - 1)}입니다.`,
    legend: bandLegend(BLUE, ["25만 원", "90만 원"]), note: "전용 40㎡ 이하인 집의 최근 1년 새 계약에서 가운데 있는 값(중간값)이고, 보증금이 5,000만 원 이하인 계약만 썼습니다. 계약이 적은 곳은 비워 뒀습니다. 출처: 국토교통부 실거래가",
  });
}
function dust() {
  const p = D.먼지;
  if (!p) return null;
  const n = p.해.length, val = (t, f) => (p.값[t] || [])[f] ?? null, own = Object.keys(p.값).map(Number).filter(t => !p.대신.includes(t));
  const avg = f => { const a = own.map(t => val(t, f)).filter(x => x != null); return a.reduce((x, y) => x + y, 0) / a.length; };
  return {
    ...map({
      value: val, lut: WARM, lo: 0, hi: 50, names: f => cities(p.도시[f], g => `${n0(g)}일`), tip1: (t, f) => [[val(t, f) == null ? "자료 없음" : `${val(t, f)}일`, p.대신.includes(t) ? "시도의 값" : "나쁨인 날"]],
      title: "초미세먼지가 나빴던 날", when: f => `${p.해[f]}년`,
      say: f => { const got = own.map(t => [t, val(t, f)]).filter(r => r[1] != null).sort((a, b) => b[1] - a[1]); return `시군구마다 평균 ${n0(avg(f))}일이었습니다. 가장 많은 곳은 ${called(got[0][0])}(${got[0][1]}일)입니다.`; },
      legend: bandLegend(WARM, ["0일", "50일"]), note: `하루 평균이 35㎍/㎥를 넘은 날입니다. ${p.해[0]}년부터 계속 잰 측정소만 썼고, 그런 측정소가 없는 곳은 시도의 값으로 칠했습니다. 출처: 국립환경과학원 대기오염도 확정자료`,
    }), frames: n, pace: [6, 4, 2], rest: n - 1,
  };
}
function shops(where) {
  const p = D.가게;
  if (!p) return null;
  const s = swaps(["일자리", "가게"], where), v = p[s.picked], got = order(v), job = s.picked === "일자리", hi = job ? 800 : 110, lut = job ? BLUE : GREEN, unit = job ? "명" : "곳", m = p.달[job ? 1 : 0];
  return map({
    ...s, value: t => v[t], lut, lo: job ? 100 : 35, hi, names: () => cities(p.도시[s.picked], g => n0(g)), tip1: t => [[v[t] == null ? "자료 없음" : `${n0(v[t])}${unit}`, `주민 1,000명에 ${s.picked}`]],
    title: job ? "일하러 가는 곳은 어디일까" : "가게는 어디에 모여 있을까", say: () => `주민 1,000명에 ${job ? "일하는 사람" : "가게"}가 가장 많은 곳은 ${called(got[0][0])}(${n0(got[0][1])}${unit})이고, 그다음은 ${called(got[1][0])}(${n0(got[1][1])}${unit})입니다.`.replace("사람가", "사람이"),
    legend: bandLegend(lut, [`${n0(job ? 100 : 35)}${unit}`, `${n0(hi)}${unit} 이상`]), note: `${+m.slice(0, 4)}년 ${+m.slice(5)}월 자료를 사는 사람 수로 나눈 값입니다. ${job ? "직원이 적은 사업장과 공무원, 교사는 빠져 있고, 본사 주소로 신고한 직장은 본사가 있는 곳으로 잡힙니다. 출처: 국민연금공단 가입 사업장" : "학원, 병원, 사무소도 셌습니다. 출처: 소상공인시장진흥공단 상가정보"}, 행정안전부 주민등록 인구`,
  });
}
/* 구와 시, 군의 살림. 인천의 새 구는 옛 구의 값이다(analyst/stage.py의 purse) */
function purse(where) {
  const p = D.예산;
  if (!p) return null;
  const s = swaps(["자립", "복지", "한 사람"], where), k = s.picked, v = p.값[k], got = order(v), pct = k !== "한 사람", [lo, hi] = { 자립: [5, 55], 복지: [10, 70], "한 사람": [200, 2000] }[k], lut = { 자립: BLUE, 복지: WARM, "한 사람": GREEN }[k], unit = x => pct ? `${n0(x, 1)}%` : `${n0(x)}만 원`, low = got[got.length - 1];
  return map({
    ...s, swap: [["자립", "재정자립도"], ["복지", "복지의 몫"], ["한 사람", "한 사람에"]], value: t => v[t], lut, lo, hi, names: () => cities(p.도시[k], g => pct ? `${n0(g)}%` : `${n0(g)}만`), tip1: t => [[v[t] == null ? "자료 없음" : unit(v[t]), { 자립: "재정자립도", 복지: "예산에서 복지의 몫", "한 사람": "주민 한 사람의 예산" }[k]]],
    title: { 자립: "살림을 스스로 꾸리는 곳은 어디일까", 복지: "예산을 복지에 많이 쓰는 곳은 어디일까", "한 사람": "주민 한 사람에게 돌아가는 예산" }[k],
    say: () => ({ 자립: `스스로 거둔 돈의 비율이 가장 높은 곳은 ${called(got[0][0])}(${unit(got[0][1])}), 가장 낮은 곳은 ${called(low[0])}(${unit(low[1])})입니다.`, 복지: `복지의 몫이 가장 큰 곳은 ${called(got[0][0])}(${unit(got[0][1])}), 가장 작은 곳은 ${called(low[0])}(${unit(low[1])})입니다. 사람이 많이 사는 큰 도시의 구에서 높습니다.`, "한 사람": `${called(got[0][0])}(${unit(got[0][1])})이 가장 많고 ${called(low[0])}(${unit(low[1])})가 가장 적습니다. 사람이 적은 군일수록 많습니다.` })[k],
    legend: bandLegend(lut, [unit(lo).replace(".0", ""), `${unit(hi).replace(".0", "")} 이상`]), note: `${p.해}년 본예산이고, 도시 이름 밑의 값은 시청의 것입니다. ${{ 자립: "지방세와 세외수입이 일반회계 예산에서 차지하는 비율입니다.", 복지: "기초연금과 보육료처럼 법으로 정해진 돈이 대부분입니다.", "한 사람": "일반회계 예산을 주민 수로 나눈 값입니다." }[k]} 구가 있는 시는 시 전체의 값이고, 인천의 새 구는 옛 구의 값, 제주는 제주도의 값입니다. 출처: 지방재정365`,
  });
}
function clinics() {
  const p = D.응급실;
  if (!p) return null;
  const got = order(p.값);
  return map({
    value: t => p.값[t], lut: FAR, lo: 0, hi: 25, names: () => [], tip1: t => [[p.값[t] == null ? "섬으로 된 군" : `${n0(p.값[t], 1)}km`, "가장 가까운 응급실까지"]],
    over(v, now) { const g = still ? 1 : clamp((now - born - 700) / 500, 0, 1); ctx.globalAlpha = g; for (const [, lng, lat] of p.자리) { const [x, y] = v.put(...km(lng, lat)); ctx.beginPath(); ctx.arc(x, y, 3.4, 0, 7); ctx.fillStyle = "#fff"; ctx.fill(); ctx.strokeStyle = GROUND; ctx.lineWidth = 1.4; ctx.stroke(); } ctx.globalAlpha = 1; },
    title: "응급실은 얼마나 가까울까", say: () => `시군구 가운데 가장 먼 곳은 ${called(got[0][0])}(평균 ${n0(got[0][1], 1)}km)입니다. 흰 점은 응급실 ${n0(p.수)}곳입니다.`,
    legend: bandLegend(FAR, ["가까움", "25km 이상"]), note: "동마다 가게들이 모인 한가운데에서 지도 위의 곧은 거리로 재어, 사는 사람 수로 평균한 값입니다. 실제로 가는 길은 더 멉니다. 급할 때는 119에 전화해 주세요. 출처: 국립중앙의료원, 소상공인시장진흥공단, 행정안전부",
  });
}

/* 가로 막대. rows: { n: 이름, v: 값, t: 막대 끝의 글, of: 뒤에 깔 전체, from: 시작(걸리는 시간의 폭처럼), c: 색 }. 0보다 작으면 왼쪽으로 뻗는다 */
function bars({ rows, tip1, ...rest }) {
  const lo = Math.min(0, ...rows.map(r => r.v)), hi = Math.max(...rows.map(r => r.of || r.v)), n = rows.length;
  ctx.font = FONT(14); const L = Math.min(230, Math.max(...rows.map(r => ctx.measureText(r.n).width)) + 20), m = { l: L + (lo < 0 ? 62 : 0), r: 130, t: 10, b: 10 };
  const X = v => m.l + (v - lo) / (hi - lo || 1) * (W - m.l - m.r), row = Math.min(54, (H - m.t - m.b) / n), top = (H - row * n) / 2, Y = i => top + (i + .5) * row, th = Math.min(24, row * .56);
  return {
    frames: 1, start: 0, when: () => "", ...rest,
    draw(now) {
      rows.forEach((r, i) => {
        const g = still ? 1 : ease(clamp((now - born - i * 45) / 620, 0, 1)), y = Y(i), a = X(r.from || 0), b = mix(a, X(r.v), g), box = (p, q, c) => { ctx.fillStyle = c; ctx.beginPath(); ctx.roundRect(Math.min(p, q), y - th / 2, Math.max(2, Math.abs(q - p)), th, 4); ctx.fill(); };
        if (hover === i) { ctx.fillStyle = "rgba(255,255,255,.06)"; ctx.fillRect(0, y - row / 2, W, row); }
        if (r.of) box(X(0), X(r.of), NONE);
        box(a, b, r.c);
        ctx.font = FONT(14); ctx.fillStyle = INK; ctx.textAlign = "right"; ctx.fillText(r.n, L - 12, y + 5);
        ctx.globalAlpha = g; ctx.font = FONT(14, 700); ctx.textAlign = r.v < 0 ? "right" : "left"; ctx.fillText(r.t, r.v < 0 ? b - 8 : Math.max(b, r.of ? X(r.of) : b) + 9, y + 5); ctx.globalAlpha = 1;
      });
      if (lo < 0) { ctx.strokeStyle = "#5a668f"; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(X(0), top); ctx.lineTo(X(0), top + row * n); ctx.stroke(); }
    },
    hit(x, y) { const i = Math.floor((y - top) / row); return rows[i] ? { key: i, x: Math.min(x, W - 210), y: Y(i), head: rows[i].n, rows: tip1(rows[i]) } : null; },
  };
}
const key = (c, t, dash) => `<span><svg width="18" height="8" aria-hidden="true"><path d="M1 4h16" stroke="${c}" stroke-width="3" stroke-linecap="round"${dash ? ' stroke-dasharray="5 5"' : ""}/></svg>${t}</span>`;
const chip = (c, t) => `<span><svg width="12" height="12" aria-hidden="true"><rect width="12" height="12" rx="3" fill="${c}"/></svg>${t}</span>`;
/* 회사: 한 해의 주가, 올해 영업이익, 지난해 배당을 지금 주가로 나눈 값 */
function firms(where) {
  const c = D.회사, s = swaps(["주가", ...(c && c.이익.length ? ["영업이익"] : []), ...(c && c.배당.length ? ["배당"] : [])], where), last = "출처: 금융감독원 전자공시(DART)";
  if (s.picked === "영업이익") {
    const rows = [...c.이익].sort((a, b) => b[1] - a[1]).map(r => ({ n: r[0], v: r[1], t: `${n0(r[1], 1)}조`, c: r[1] < 0 ? "#5a9bff" : "#14a88c", all: r })), up = rows.filter(r => r.all[1] > r.all[2]).length;
    return bars({
      ...s, rows, tip1: r => [[`${n0(r.all[1], 1)}조 원`, `${c.올해}년 ${r.all[3]}`], [`${n0(r.all[2], 1)}조 원`, "한 해 전 같은 때"]],
      title: `큰 회사들은 ${c.올해}년에 얼마나 벌었을까`, say: () => `${rows[0].n}의 영업이익이 ${n0(rows[0].v, 1)}조 원으로 가장 많습니다. ${rows.length}곳 가운데 ${up}곳이 한 해 전 같은 때보다 더 벌었습니다.`,
      legend: chip("#14a88c", `${c.올해}년 ${rows[0].all[3]} 영업이익`) + (rows.some(r => r.v < 0) ? chip("#5a9bff", "손실") : ""), note: `시가총액이 큰 회사들입니다. 자회사까지 더한 값입니다. ${last}`,
    });
  }
  if (s.picked === "배당") {
    const rows = c.배당.map(r => ({ n: r[0], v: r[1], t: `${n0(r[1], 1)}%`, c: "#c29208", all: r }));
    return bars({
      ...s, rows, tip1: r => [[`${n0(r.all[2])}원`, `${c["배당 해"]}년 몫, 한 주에`], [`${n0(r.all[1], 1)}%`, "지금 주가로 나눈 값"]],
      title: "큰 회사들은 배당을 얼마나 줬을까", say: () => `시가총액이 가장 큰 ${rows[0].n}는 ${c["배당 해"]}년 몫으로 한 주에 ${n0(rows[0].all[2])}원을 나눠 줬고, 지금 주가의 ${n0(rows[0].v, 1)}%입니다.`,
      legend: chip("#c29208", `${c["배당 해"]}년 배당을 지금 주가로 나눈 값`), note: `시가총액이 큰 차례이고, 배당하지 않은 회사는 뺐습니다. 앞으로도 그만큼 준다는 뜻도, 사라는 뜻도 아닙니다. ${last}, 금융위원회 주식시세정보(한국거래소)`,
    });
  }
  const p = D.종목;
  if (!p) return null;
  const rows = [...p.종목].sort((a, b) => b[2] - a[2]).map(r => ({ n: r[0], v: r[2], t: `${pm(r[2])}%`, c: r[2] < 0 ? "#5a9bff" : "#e2643a", all: r })), up = rows.filter(r => r.v > 0).length;
  return bars({
    ...s, rows, tip1: r => [[`${n0(r.all[1])}원`, "종가"], [`${pm(r.all[2])}%`, "1년"], [`${pm(r.all[3])}%`, "1달"]],
    title: "시가총액이 큰 회사들의 한 해", say: () => `${rows.length}종목 가운데 ${up}종목이 한 해 전보다 올랐습니다. 가장 많이 오른 것은 ${rows[0].n}(${pm(rows[0].v)}%)입니다.`,
    legend: chip("#e2643a", "올랐습니다") + chip("#5a9bff", "내렸습니다"), note: `${dayOf(p.날)} 종가까지이고, 배당은 넣지 않았습니다. 지난 기록일 뿐 매매를 권유하는 것이 아닙니다. 출처: 금융위원회 주식시세정보(한국거래소)`,
  });
}

/* 지금 값(now 브랜치)으로 그리는 것들. 40분이 지난 것은 첫 화면과 똑같이 쓰지 않는다 */
const at0 = t => `${+t.slice(11, 13) < 12 ? "오전" : "오후"} ${+t.slice(11, 13) % 12 || 12}시 ${+t.slice(14, 16)}분`;
async function spare(where) {
  const d = await Ask.now(), l = d && d.지금;
  if (!l) return null;
  const s = swaps(["충전기", "주차장"].filter(k => l[k]), where), p = l[s.picked];
  if (!p) return null;
  const car = s.picked === "충전기", got = new Map(p.시도.map(r => [r[0], r[1] / r[2] * 100])), num = new Map(p.시도.map(r => [r[0], r])), side = t => D.시군구[t].split(" ")[0], list = [...got].sort((a, b) => b[1] - a[1]), lo = Math.floor(list[list.length - 1][1] / 10) * 10, hi = Math.ceil(list[0][1] / 10) * 10;
  const say = k => k === "전남광주" ? "전남과 광주" : k;
  return map({
    ...s, value: t => got.get(side(t)) ?? null, lut: GREEN, lo, hi, names: () => cities(Object.fromEntries(Object.entries(CITY).map(([n, k]) => [n, got.get(k.split(" ")[0])])), g => `${n0(g)}%`),
    tip1: t => { const r = num.get(side(t)); return r ? [[`${n0(r[1])}${car ? "대" : "자리"}`, `${say(r[0])}에서 비어 있음`], [`${n0(r[2])}${car ? "대" : "자리"}`, "전체"]] : [["자료 없음", ""]]; },
    title: car ? "지금 비어 있는 전기차 충전기" : "지금 비어 있는 주차장 자리", say: () => `${at0(p.때)}에 빈 곳의 비율이 가장 높은 시도는 ${say(list[0][0])}(${n0(list[0][1])}%), 가장 낮은 시도는 ${say(list[list.length - 1][0])}(${n0(list[list.length - 1][1])}%)입니다.`,
    legend: bandLegend(GREEN, [`${lo}%`, `${hi}% 비어 있음`]), note: car ? "시도마다 누구나 쓸 수 있는 충전기 가운데 비어 있는 몫입니다. 고장 난 것도 전체에 넣었습니다. 출처: 한국환경공단 전기자동차 충전소 정보" : "시도마다 빈자리 수를 실시간으로 알려 주는 주차장만 셌습니다. 그런 주차장이 몇 곳뿐인 시도도 있습니다. 출처: 한국교통안전공단 주차정보",
  });
}
async function gates() {
  const d = await Ask.now(), g = d && d.지금 && d.지금.출국장;
  if (!g || !g.곳.length) return null;
  const rows = g.곳.map(([n, t]) => { const v = (t.match(/\d+/g) || [0]).map(Number), hi = v[v.length - 1]; return { n, v: hi, from: v.length > 1 ? v[0] : 0, t, c: hi > 40 ? "#ff6b3d" : hi > 20 ? "#f2b63c" : "#14a88c" }; }), best = [...rows].sort((a, b) => a.v - b.v)[0];
  return bars({
    rows, tip1: r => [[r.t, "기다리는 시간"]], title: "인천공항 출국장에서 기다리는 시간", say: () => `${at0(g.때)}에 열려 있는 출국장 ${rows.length}곳 가운데 ${best.n}이 가장 짧습니다(${best.t}).`,
    legend: chip("#14a88c", "20분까지") + chip("#f2b63c", "40분까지") + chip("#ff6b3d", "40분 넘게"), note: "막대는 가장 짧게 걸릴 때부터 가장 오래 걸릴 때까지입니다. 체크인 줄은 자료에 없습니다. 출처: 인천국제공항공사 출국장 혼잡도",
  });
}
async function seats() {
  const d = await Ask.now(), b = d && d.지금 && d.지금.도서관;
  if (!b || !b["많은 곳"].length) return null;
  const rows = b["많은 곳"].map(r => ({ n: r[0], v: r[2], of: r[3], t: `${n0(r[2])}자리`, c: "#14a88c", all: r }));
  return bars({
    rows, tip1: r => [[`${n0(r.v)}자리`, "비어 있음"], [`${n0(r.of)}자리`, "전체"], [r.all[1], ""]], title: "열람실 자리가 많이 남은 도서관", say: () => `${at0(b.때)}에 도서관 ${n0(b.곳)}곳의 ${n0(b.전체)}자리 가운데 ${n0(b.빈)}자리가 비어 있습니다.`,
    legend: chip("#14a88c", "남은 자리") + chip(NONE, "앉은 자리"), note: "남은 자리를 실시간으로 알려 주는 도서관만 셌습니다. 문 여는 시간은 자료에 없습니다. 출처: 행정안전부, 한국지역정보개발원 공공도서관 열람실 실시간 정보",
  });
}

/* 선 몇 개가 흐르는 그림. lines: [{ n: 이름, c: 색, v: 값들, dash }], band: [아래들, 위들] */
function trail({ lines, band, end, ...rest }) {
  return flow({
    ...rest,
    body(X, Y, part) {
      if (part === "이름") {
        const tags = lines.map(l => { const i = l.v.findLastIndex(v => v != null); return { l, i, y: Y(l.v[i]) }; }).sort((a, b) => a.y - b.y);
        tags.forEach((t, k) => { if (k && t.y - tags[k - 1].y < 18) t.y = tags[k - 1].y + 18; });
        ctx.textAlign = "left"; for (const { l, i, y } of tags) { if (l.mute) continue; ctx.fillStyle = INK; ctx.font = FONT(13, 700); ctx.fillText(end ? end(l, i) : l.n, X(i) + 11, y + 4); }
        return;
      }
      const run = (v, f) => { let on = false; v.forEach((y, i) => { if (y == null) { on = false; return; } f(i, y, on); on = true; }); };
      if (band) { const at = band[0].map((v, i) => v == null || band[1][i] == null ? null : i).filter(i => i != null); if (at.length) { ctx.beginPath(); at.forEach((i, k) => ctx[k ? "lineTo" : "moveTo"](X(i), Y(band[1][i]))); [...at].reverse().forEach(i => ctx.lineTo(X(i), Y(band[0][i]))); ctx.closePath(); ctx.fillStyle = "rgba(174,180,207,.2)"; ctx.fill(); } }
      for (const l of lines) {
        ctx.beginPath(); run(l.v, (i, y, on) => ctx[on ? "lineTo" : "moveTo"](X(i), Y(y))); ctx.strokeStyle = l.c; ctx.lineWidth = l.w || 2.4; ctx.lineJoin = "round"; ctx.setLineDash(l.dash ? [6, 5] : []); ctx.stroke(); ctx.setLineDash([]);
        const i = l.v.findLastIndex(v => v != null); if (!l.mute && i >= 0) { ctx.beginPath(); ctx.arc(X(i), Y(l.v[i]), 4.5, 0, 7); ctx.fillStyle = l.c; ctx.fill(); ctx.strokeStyle = GROUND; ctx.lineWidth = 2; ctx.stroke(); }
      }
    },
  });
}
const later = (t, h) => new Date(Date.parse(t + ":00:00Z") + h * 36e5).toISOString();
/* 전력수요의 예측. past: 지난 며칠의 예측과 실제, 아니면 앞으로 일주일 */
function guess(past) {
  const p = D.예측;
  if (!p) return null;
  const n1 = p.예측.length, gap = p.앞 ? Math.round((Date.parse(p.앞.시작 + ":00:00Z") - Date.parse(p.시작 + ":00:00Z")) / 36e5) : n1, cut = past ? 0 : Math.max(0, n1 - 48), n = (past ? n1 : gap + (p.앞 ? p.앞.값.length : 0)) - cut;
  const fill = v => Array.from({ length: n }, (_, i) => v[i + cut] ?? null), real = fill(p.실제), model = Array.from({ length: n }, (_, i) => p.예측[i + cut] ?? (p.앞 && !past ? p.앞.값[i + cut - gap] : null) ?? null), low = fill(p.아래), high = fill(p.위);
  const all = [...real, ...model, ...low, ...high].filter(v => v != null), lo = Math.floor(Math.min(...all) / 1e4) * 1e4, hi = Math.ceil(Math.max(...all) / 1e4) * 1e4, when = i => later(p.시작, i + cut), hour = i => `${dayOf(when(i))} ${+when(i).slice(11, 13)}시`;
  const both = real.map((v, i) => v == null || model[i] == null ? null : Math.abs(v - model[i]) / v * 100).filter(v => v != null), miss = both.reduce((a, b) => a + b, 0) / (both.length || 1), today = kstDay(), ahead = model.map((v, i) => when(i).slice(0, 10) > today ? v ?? 0 : 0), top = ahead.indexOf(Math.max(...ahead));
  const inside = real.map((v, i) => v == null || low[i] == null ? null : v >= low[i] && v <= high[i]).filter(v => v != null);
  return trail({
    n, lo, hi, step: 1e4, axis: v => `${v / 1e4}만`, ticks: Array.from({ length: n }, (_, i) => i).filter(i => +when(i).slice(11, 13) === 12).map(i => [i || 1, dayOf(when(i)).replace(/^\d+월 /, "")]),
    lines: [{ n: "AI 예상", c: "#ffd23f", v: model, dash: true, mute: past }, { n: "실제", c: "#4d8dff", v: real, w: 2.8, mute: !past }], band: [low, high],
    title: past ? "전력 예측은 얼마나 맞았을까" : "앞으로 일주일, 전기를 얼마나 쓸까",
    say: () => past ? `실제 값이 들어온 ${both.length}시간을 비교하면 시간마다 평균 ${n0(miss, 1)}% 빗나갔습니다.${inside.length ? ` 실제 값의 ${n0(inside.filter(Boolean).length / inside.length * 100)}%가 띠 안에 들었습니다.` : ""}` : `${hour(top)}에 약 ${n0(Math.round(model[top] / 100) * 100)}MW로 가장 많이 쓸 것으로 봅니다. 먼 날일수록 잘 맞지 않습니다.`,
    legend: key("#4d8dff", "실제") + key("#ffd23f", "AI 예상", true) + `<span><svg width="18" height="12" aria-hidden="true"><rect width="18" height="12" rx="2" fill="rgba(174,180,207,.35)"/></svg>열에 아홉이 들 것으로 본 범위</span>`,
    note: `하루가 시작되기 전에 낸 예측만 그렸습니다. ${low.some((v, i) => v == null && model[i] != null) ? "띠가 없는 날은 범위를 내지 않은 날입니다. " : ""}단위 MW. 출처: 직접 만든 모델, 한국전력거래소`,
    rows: i => ({ head: hour(i), rows: [...(real[i] == null ? [] : [[`${n0(real[i])}MW`, "실제", "#4d8dff"]]), ...(model[i] == null ? [] : [[`${n0(model[i])}MW`, "예상", "#ffd23f"]]), ...(low[i] == null ? [] : [[`${n0(low[i])}~${n0(high[i])}`, "범위"]])] }),
  });
}
function heat() {
  const p = D.기온;
  if (!p) return null;
  const n = 365, date = i => new Date(Date.UTC(2025, 0, 1 + i)).toISOString().slice(5, 10), both = p.올해.map((v, i) => v == null || p.작년[i] == null ? null : v - p.작년[i]), live = both.filter(v => v != null), warm = live.filter(v => v > 0).length, md = i => `${+date(i).slice(0, 2)}월 ${+date(i).slice(3)}일`;
  const cold = p.올해.reduce((m, v, i) => v != null && (m < 0 || v < p.올해[m]) ? i : m, -1), hot = p.올해.reduce((m, v, i) => v != null && (m < 0 || v > p.올해[m]) ? i : m, -1);
  return trail({
    n, lo: -15, hi: 35, step: 10, axis: v => `${v}°C`, ticks: [0, 2, 4, 6, 8, 10].map(m => [Math.round((Date.UTC(2025, m, 1) - Date.UTC(2025, 0, 1)) / 864e5), `${m + 1}월`]),
    lines: [{ n: `${p.해 - 1}년`, c: "#7a86b3", v: p.작년, w: 1.6, mute: true }, { n: `${p.해}년`, c: "#ff8f45", v: p.올해, w: 2.2 }],
    title: `${p.해}년 기온, 지난해와 나란히`, say: () => `${p.해}년에 가장 추운 날은 ${md(cold)}(${n0(p.올해[cold], 1)}°C), 가장 더운 날은 ${md(hot)}(${n0(p.올해[hot], 1)}°C)이었습니다. 지난해 같은 날보다 따뜻한 날이 ${live.length}일 가운데 ${warm}일입니다.`,
    legend: key("#ff8f45", `${p.해}년`) + key("#7a86b3", `${p.해 - 1}년`), note: `전국 97개 지점의 하루 평균기온이고, ${dayOf(p.날)}까지입니다. 출처: 기상청 종관기상관측(ASOS)`,
    rows: i => ({ head: md(i), rows: [[p.올해[i] == null ? "아직" : `${n0(p.올해[i], 1)}°C`, `${p.해}년`, "#ff8f45"], [p.작년[i] == null ? "없음" : `${n0(p.작년[i], 1)}°C`, `${p.해 - 1}년`, "#7a86b3"]] }),
  });
}
function won4() {
  const p = D.환율;
  if (!p) return null;
  const C = [["달러", "#4d8dff"], ["엔", "#e2643a"], ["유로", "#14a88c"], ["위안", "#c29208"]], n = p.달.length, rel = Object.fromEntries(C.map(([k]) => [k, p[k].map(v => v / p[k][0] * 100)])), all = C.flatMap(([k]) => rel[k]), lo = Math.floor(Math.min(...all) / 10) * 10, hi = Math.ceil(Math.max(...all) / 10) * 10, month = m => `${m.slice(0, 4)}년 ${+m.slice(5)}월`, moved = k => rel[k][n - 1] - 100, unit = k => k === "엔" ? "100엔" : `1${k}`;
  return trail({
    n, lo, hi, step: 10, axis: v => n0(v), ticks: p.달.map((m, i) => [i, m]).filter(([i, m]) => m.endsWith("-01")).map(([i, m]) => [i, `${m.slice(0, 4)}년`]), lines: C.map(([k, c]) => ({ n: k, c, v: rel[k] })),
    title: "네 나라 돈의 다섯 해", say: () => `${month(p.달[0])} 말과 비교하면 ${C.map(([k]) => `${k} ${pm(moved(k))}%`).join(", ")}입니다. 오르면 그 나라 돈이 비싸진 것입니다.`,
    legend: C.map(([k, c]) => key(c, k)).join("") + `<span>${month(p.달[0])} 말을 100으로 봄</span>`, note: `달마다 마지막 날의 값이고, ${dayOf(p.날)}까지입니다. 은행에서 바꿀 때는 수수료가 붙어 이 값과 다릅니다. 출처: 한국수출입은행 환율정보(매매기준율)`,
    rows: i => ({ head: `${month(p.달[i])} 말`, rows: C.map(([k, c]) => [`${n0(p[k][i], 1)}원`, unit(k), c]) }),
  });
}
/* 빌릴 때와 맡길 때의 금리, 그리고 둘이 따라 움직이는 기준금리 */
function loans() {
  const p = D.금리;
  if (!p) return null;
  const COLOR = ["#e2643a", "#14a88c", "#ffd23f"], n = p.때.length, month = t => `${t.slice(0, 4)}년 ${+t.slice(4)}월`, pct = v => v == null ? "–" : `${n0(v, 2)}%`, [home, , base] = p.값.map(r => r[1]), top = home.indexOf(Math.max(...home)), low = home.indexOf(Math.min(...home));
  return trail({
    n, lo: 0, hi: Math.ceil(Math.max(...home)), step: 2, axis: v => `${n0(v)}%`, ticks: p.때.map((t, i) => [i, t]).filter(([, t]) => +t.slice(0, 4) % 5 === 0 && t.endsWith("01")).map(([i, t]) => [i, `${t.slice(0, 4)}년`]),
    lines: p.값.map(([name, v], i) => ({ n: name, c: COLOR[i], v })), title: "빌릴 때와 맡길 때의 금리",
    say: () => `${month(p.때[n - 1])} 은행 주택담보대출 금리는 평균 ${pct(home[n - 1])}, 한국은행 기준금리는 ${pct(base[n - 1])}입니다. 주택담보대출은 ${month(p.때[top])}에 ${pct(home[top])}로 가장 높았고, ${month(p.때[low])}에 ${pct(home[low])}로 가장 낮았습니다.`,
    legend: p.값.map(([name], i) => key(COLOR[i], name)).join(""), note: "대출과 예금은 은행이 그달에 새로 빌려주거나 받은 돈의 평균이고, 기준금리는 그달 마지막 날의 값입니다. 출처: 한국은행 경제통계시스템(ECOS)",
    rows: i => ({ head: month(p.때[i]), rows: p.값.map(([name, v], j) => [pct(v[i]), name, COLOR[j]]) }),
  });
}
/* 물가, 실업률, 월급의 긴 흐름. 값의 띄엄띄엄한 정도가 달라(물가와 실업률은 달마다, 월급은 한 해에 한 번) 저마다 눈금을 고른다 */
function living(where) {
  const p = D.통계;
  if (!p) return null;
  const s = swaps(["물가", "실업률", "월급"].filter(k => p[k]), where), k = s.picked, q = p[k], n = q.때.length, month = t => `${t.slice(0, 4)}년 ${+t.slice(4)}월`, pay = k === "월급", unit = v => pay ? `${n0(v, 1)}만 원` : `${n0(v, 1)}%`;
  const all = q.값.flatMap(r => r[1]), step = pay ? 100 : 2, lo = Math.min(0, Math.floor(Math.min(...all) / step) * step), hi = Math.ceil(Math.max(...all) / step) * step, COLOR = ["#4d8dff", "#ffd23f"], [a, b] = q.값.map(r => r[1]), top = a.indexOf(Math.max(...a));
  const say = {
    물가: () => `${month(q.때[n - 1])} 소비자물가는 한 해 전보다 ${unit(a[n - 1])} ${a[n - 1] < 0 ? "내렸" : "올랐"}습니다. 가장 가파르게 오른 때는 ${month(q.때[top])}(${unit(a[top])})입니다.`.replace("-", ""),
    실업률: () => `${month(q.때[n - 1])} 실업률은 ${unit(a[n - 1])}, 15~29세 청년은 ${unit(b[n - 1])}입니다. 해마다 겨울에 높아졌다가 봄이 지나면 내려갑니다.`,
    월급: () => `${month(q.때[n - 1])}에 정규직은 평균 ${unit(a[n - 1])}, 비정규직은 ${unit(b[n - 1])}을 받았습니다. 차이는 ${month(q.때[0])} ${unit(a[0] - b[0])}에서 ${unit(a[n - 1] - b[n - 1])}으로 벌어졌습니다.`,
  }[k];
  return trail({
    ...s, n, lo, hi, step, axis: v => pay ? n0(v) : `${n0(v)}%`, ticks: q.때.map((t, i) => [i, t]).filter(([i, t]) => +t.slice(0, 4) % 5 === 0 && q.때.findIndex(x => x.slice(0, 4) === t.slice(0, 4)) === i).map(([i, t]) => [i, `${t.slice(0, 4)}년`]),
    lines: q.값.map(([name, v], i) => ({ n: name, c: COLOR[i], v })), title: { 물가: "물가가 한 해 사이 오른 만큼", 실업률: "실업률, 모두와 청년", 월급: "정규직과 비정규직의 월급" }[k], say,
    legend: q.값.map(([name], i) => key(COLOR[i], name)).join(""), note: { 물가: "생활물가는 자주 사는 것들만 모은 물가입니다.", 실업률: "일자리를 찾는 것을 그만둔 사람은 들어가지 않습니다.", 월급: "비정규직에는 짧은 시간만 일하는 사람도 들어 있습니다." }[k] + " 출처: KOSIS 국가통계포털",
    rows: i => ({ head: month(q.때[i]), rows: q.값.map(([name, v], j) => [unit(v[i]), name, COLOR[j]]) }),
  });
}
function sunup() {
  const p = D.해;
  if (!p) return null;
  const n = p.값.length, hm = t => `${Math.floor(t / 60) < 12 ? "오전" : "오후"} ${Math.floor(t / 60) % 12 || 12}시 ${Math.round(t % 60)}분`, date = i => new Date(Date.UTC(p.해, 0, 1 + i * 5)).toISOString().slice(0, 10), long = p.값.map(([a, b]) => b - a), hi = long.indexOf(Math.max(...long)), lo = long.indexOf(Math.min(...long)), span = v => `${Math.floor(v / 60)}시간 ${Math.round(v % 60)}분`, today = (Date.parse(kstDay()) - Date.UTC(p.해, 0, 1)) / 864e5 / 5;
  return flow({
    n, lo: 240, hi: 1260, step: 120, axis: v => `${v / 60}시`, ticks: [0, 2, 4, 6, 8, 10].map(m => [(Date.UTC(p.해, m, 1) - Date.UTC(p.해, 0, 1)) / 864e5 / 5, `${m + 1}월`]),
    title: "서울의 낮은 언제 길까", say: () => `낮은 6월에 가장 길어 ${span(long[hi])}쯤이고, 12월에 가장 짧아 ${span(long[lo])}쯤입니다. 노란 선은 오늘입니다.`,
    legend: chip("#c29208", "해가 떠 있는 동안"), note: "해의 윗부분이 수평선에 닿는 때입니다. 산이나 건물에 가린 곳은 다릅니다. 날짜와 위도, 경도로 계산한 값입니다.",
    body(X, Y, part) {
      if (part === "이름") { if (today >= 0 && today <= n - 1) { ctx.strokeStyle = "#ffd23f"; ctx.lineWidth = 2; ctx.beginPath(); ctx.moveTo(X(today), Y(1230)); ctx.lineTo(X(today), Y(260)); ctx.stroke(); ctx.fillStyle = "#ffd23f"; ctx.font = FONT(13, 700); ctx.textAlign = today > n * .9 ? "right" : "left"; ctx.fillText("오늘", X(today) + (today > n * .9 ? -7 : 7), Y(1215)); } ctx.fillStyle = INK; ctx.font = FONT(13, 700); ctx.textAlign = "left"; ctx.fillText("해 지는 때", X(n - 1) + 10, Y(p.값[n - 1][1]) + 4); ctx.fillText("해 뜨는 때", X(n - 1) + 10, Y(p.값[n - 1][0]) + 4); return; }
      const g = ctx.createLinearGradient(0, Y(1200), 0, Y(300)); g.addColorStop(0, "#8a5a1c"); g.addColorStop(.5, "#ffdf6b"); g.addColorStop(1, "#8a5a1c");
      ctx.beginPath(); p.값.forEach(([, b], i) => ctx[i ? "lineTo" : "moveTo"](X(i), Y(b))); for (let i = n - 1; i >= 0; i--) ctx.lineTo(X(i), Y(p.값[i][0])); ctx.closePath(); ctx.fillStyle = g; ctx.globalAlpha = .85; ctx.fill(); ctx.globalAlpha = 1;
    },
    rows: i => ({ head: dayOf(date(i)), rows: [[hm(p.값[i][0]), "해 뜸"], [hm(p.값[i][1]), "해 짐"], [span(long[i]), "낮"]] }),
  });
}
function babies() {
  const p = D.출생;
  if (!p) return null;
  const n0y = +p.시작.slice(0, 4), m0 = +p.시작.slice(4), n = p.값.length + 12, month = i => { const m = m0 - 1 + i; return `${n0y + Math.floor(m / 12)}년 ${m % 12 + 1}월`; }, last = p.값[p.값.length - 1], [want, wide, pct] = p.예상, man = v => `${n0(v / 100, 1)}만`;
  const next = Array(n).fill(null), up = Array(n).fill(null), dn = Array(n).fill(null);
  for (let i = 0; i <= 12; i++) { const k = p.값.length - 1 + i, t = i / 12; next[k] = mix(last, want, t); up[k] = next[k] * (1 + wide / 100 * t); dn[k] = next[k] * (1 - wide / 100 * t); }
  const real = [...p.값, ...Array(12).fill(null)], low = p.값.indexOf(Math.min(...p.값));
  return trail({
    n, lo: 0, hi: 9000, step: 2000, axis: v => v ? `${v / 100}만` : "0", ticks: Array.from({ length: n }, (_, i) => i).filter(i => (m0 - 1 + i) % 60 === 12 * ((5 - n0y % 5) % 5)).map(i => [i, month(i).slice(0, 5)]),
    lines: [{ n: "실제", c: "#4d8dff", v: real, mute: true }, { n: "예상", c: "#ffd23f", v: next, dash: true }], band: [dn, up], end: () => `${man(want)} 명`,
    title: "한 해에 태어나는 아기, 1981년부터", say: () => `${month(p.값.length - 1)}까지 열두 달 동안 약 ${man(last)} 명이 태어났습니다. 가장 적었던 때는 ${month(low)}까지의 열두 달(${man(p.값[low])} 명)입니다. 앞으로 열두 달은 ${n0(Math.abs(pct), 1)}% ${pct > 0 ? "많을" : "적을"} 것으로 봅니다.`,
    legend: key("#4d8dff", "지난 열두 달을 더한 수") + key("#ffd23f", "AI 예상", true), note: `예상의 띠는 지난 예상이 열에 아홉 들어온 폭(±${n0(wide, 1)}%)이고, 늘지 줄지도 틀릴 수 있습니다. 출처: 국가데이터처 인구동향조사, 직접 만든 모델`,
    rows: i => ({ head: `${month(i)}까지 열두 달`, rows: [[`${man(real[i] ?? next[i])} 명`, real[i] == null ? "예상" : "태어난 아기", real[i] == null ? "#ffd23f" : "#4d8dff"]] }),
  });
}
/* 몇 달 뒤를 본 예상이 얼마나 맞았는지. rows: [언제, 예상(%), 실제(%) 또는 null] */
function honest({ rows, wide, ...rest }) {
  const all = rows.flatMap(r => [r[1], r[2] ?? r[1] + wide, r[2] ?? r[1] - wide]), lo = Math.floor(Math.min(0, ...all) / 2) * 2, hi = Math.ceil(Math.max(...all) / 2) * 2, m = { l: 58, r: 26, t: 26, b: 40 }, n = rows.length, X = i => m.l + (i + .5) * (W - m.l - m.r) / n, Y = v => m.t + (hi - v) / (hi - lo) * (H - m.t - m.b), step = hi - lo > 16 ? 5 : 2;
  return {
    frames: 1, start: 0, when: () => "", ...rest,
    legend: chip("#4d8dff", "실제") + `<span><svg width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="5" fill="none" stroke="#ffd23f" stroke-width="2.4"/></svg>AI 예상</span><span>옅은 띠는 열에 아홉이 든 폭</span>`,
    draw(now) {
      ctx.font = FONT(12.5); ctx.lineWidth = 1;
      for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) { ctx.strokeStyle = v ? LINE : "#5a668f"; ctx.beginPath(); ctx.moveTo(m.l, Y(v)); ctx.lineTo(W - m.r, Y(v)); ctx.stroke(); ctx.fillStyle = SUB; ctx.textAlign = "right"; ctx.fillText(`${pm(v, 0)}%`, m.l - 9, Y(v) + 4); }
      rows.forEach(([t, a, b], i) => {
        const g = still ? 1 : ease(clamp((now - born - i * 110) / 600, 0, 1)), x = X(i), w = Math.min(34, (W - m.l - m.r) / n * .42), next = b == null;
        if (hover === i) { ctx.fillStyle = "rgba(255,255,255,.06)"; ctx.fillRect(X(i) - (W - m.l - m.r) / n / 2, m.t - 8, (W - m.l - m.r) / n, H - m.t - m.b + 16); }
        ctx.globalAlpha = g;
        if (next) { ctx.fillStyle = "rgba(255,210,63,.18)"; ctx.fillRect(x - w / 2, Y(a + wide), w, Y(a - wide) - Y(a + wide)); }
        else { ctx.fillStyle = "#4d8dff"; ctx.beginPath(); ctx.roundRect(x - w / 2, Math.min(Y(0), Y(b * g)), w, Math.max(2, Math.abs(Y(b * g) - Y(0))), 4); ctx.fill(); }
        ctx.strokeStyle = "#ffd23f"; ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(x, Y(a), 7, 0, 7); ctx.fillStyle = GROUND; ctx.fill(); ctx.stroke();
        ctx.fillStyle = next ? "#ffd23f" : SUB; ctx.font = FONT(12.5, next ? 700 : 400); ctx.textAlign = "center"; ctx.fillText(t, x, H - 14);
        ctx.fillStyle = INK; ctx.font = FONT(13, 700); if (next) ctx.fillText(`${pm(a)}%`, x, Y(a) - 14);
        ctx.globalAlpha = 1;
      });
    },
    hit(x) { const i = Math.floor((x - m.l) / ((W - m.l - m.r) / n)); return rows[i] ? { key: i, x: X(i), y: H * .4, head: rows[i][3] || rows[i][0], rows: [[`${pm(rows[i][1])}%`, "예상", "#ffd23f"], [rows[i][2] == null ? "아직 모름" : `${pm(rows[i][2])}%`, "실제", "#4d8dff"]] } : null; },
  };
}
const ym = t => `${t.slice(2, 4)}년 ${+t.slice(5)}월`;
function ahead(where) {
  const p = D.예상;
  if (!p) return null;
  const s = swaps(Object.keys(p.이번), where), k = s.picked, plus = (t, n) => { const m = +t.slice(0, 4) * 12 + +t.slice(5) - 1 + n; return `${Math.floor(m / 12)}-${String(m % 12 + 1).padStart(2, "0")}`; };
  const past = p.지난.filter(r => r[1][k]), off = past.reduce((a, r) => a + Math.abs(r[1][k][0] - r[1][k][1]), 0) / past.length;
  return honest({
    ...s, rows: [...past.map(([t, v]) => [ym(plus(t, 3)), ...v[k], `${ym(plus(t, 3))}까지 석 달`]), [ym(p.끝), p.이번[k], null, `${ym(p.끝)}까지 석 달`]], wide: p.폭,
    title: `${k} 아파트값, 석 달 뒤 예상은 맞았을까`, say: () => `지난 여섯 번의 예상은 실제와 평균 ${n0(off, 1)}%p 달랐습니다. 앞으로 석 달은 ${n0(Math.abs(p.이번[k]), 1)}% ${p.이번[k] > 0 ? "오를" : "내릴"} 것으로 보지만, 열에 아홉이 든 폭이 ±${n0(p.폭, 1)}%p라 방향도 틀릴 수 있습니다.`.replace("지난 여섯 번", `지난 ${past.length}번`),
    note: "지난 예상은 그때까지의 자료만으로 다시 해 본 것입니다. 사거나 팔라는 뜻이 아닙니다. 출처: 직접 만든 모델, 국토교통부 실거래가",
  });
}
function cradle() {
  const p = D.출생;
  if (!p) return null;
  const off = p.지난.reduce((a, r) => a + Math.abs(r[1] - r[2]), 0) / p.지난.length;
  return honest({
    rows: [...p.지난.map(r => [ym(r[0]), r[1], r[2], `${ym(r[0])}까지 열두 달`]), [ym(p.끝), p.예상[2], null, `${ym(p.끝)}까지 열두 달`]], wide: p.예상[1],
    title: "한 해 뒤 아기 수, 예상은 맞았을까", say: () => `지난 ${p.지난.length}번의 예상은 실제와 평균 ${n0(off, 1)}%p 달랐습니다. 앞으로 열두 달은 ${n0(Math.abs(p.예상[2]), 1)}% ${p.예상[2] > 0 ? "늘" : "줄"} 것으로 보지만, 방향도 틀릴 수 있습니다.`,
    note: "앞의 열두 달과 비교해 태어난 아기가 몇 % 늘거나 주는지입니다. 지난 예상은 그때까지의 자료만으로 다시 해 본 것입니다. 출처: 직접 만든 모델, 국가데이터처 인구동향조사",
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

/* 큰 갈래/작은 갈래마다 그림 하나. answer.js의 ASKS와 이름이 같아야 한다(tests/test_stage.py가 확인) */
const SCENES = {
  "전기/사용량": demand, "전기/도매가격": smp, "전기/발전원": power, "전기/전기차": cars,
  "집값/매매": homes, "집값/전월세": rents, "집값/앞으로": ahead,
  "경제/주가지수": stocks, "경제/회사 주가": firms, "경제/환율": won4, "경제/금리": loans, "경제/기름값": fuel, "경제/일과 물가": living,
  "날씨/예보": weather, "날씨/지난 날씨": heat, "날씨/미세먼지": dust, "날씨/해 뜨는 때": sunup,
  "동네/인구": towns, "동네/출생": babies, "동네/가게와 일자리": shops, "동네/병원과 안전": clinics, "동네/예산": purse,
  "지금/붐비는 곳": seoul, "지금/차와 자전거": spare, "지금/공항": gates, "지금/도서관과 민원실": seats,
  "예상/내일과 이번 주": () => guess(false), "예상/몇 달 뒤": cradle, "예상/맞힌 기록": () => guess(true)
};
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
