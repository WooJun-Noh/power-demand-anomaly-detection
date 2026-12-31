"use strict";
/* 「내 아침」 한 장에 적을 말과 값을 고른다. 화면을 만지지 않아, 화면(morning.html)과 첫 화면의 한 줄, 화면이 없는 곳(서비스 워커)에서 똑같이 쓴다.
   sheet(m, town, day, { air, alert, finds, now })  m: 전국의 재료(data 브랜치 dashboard/morning.json, analyst/morning.py가 만듦), town: 내 동네(「서울 성동구」), day: 「2026-12-31」
   전국의 것을 한꺼번에 받아 여기서 고르므로, 어느 동네인지는 기기 밖으로 나가지 않는다. */
const Morning = (() => {
const RAW = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/";
const FILES = { m: `${RAW}data/dashboard/morning.json`, air: `${RAW}now/air.json`, alert: `${RAW}now/alert.json`, finds: `${RAW}data/dashboard/finds.json` };
const PARTS = ["새벽", "오전", "오후", "밤"], WEEK = "일월화수목금토";
const num = (v, d = 0) => v.toLocaleString("ko-KR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/^-(0(\.0+)?)$/, "$1");
const batchim = w => { const c = w.charCodeAt(w.length - 1) - 0xAC00; return c >= 0 && c < 11172 && c % 28 > 0; };
/* 한국의 지금: { day: 「2026-12-31」, hour: 9.5, at: 견줄 수 있는 때 } */
function clock(t = new Date()) {
  const s = new Date(+t + 9 * 36e5).toISOString();
  return { day: s.slice(0, 10), hour: +s.slice(11, 13) + s.slice(14, 16) / 60, at: +t };
}
const shift = (day, n) => new Date(Date.parse(day) + n * 864e5).toISOString().slice(0, 10);
const short = day => `${+day.slice(5, 7)}/${+day.slice(8)}`;
const long = day => `${+day.slice(5, 7)}월 ${+day.slice(8)}일 ${WEEK[new Date(day).getUTCDay()]}요일`;
/* 처음 펼칠 날. 저녁 여섯 시부터는 내일의 한 장이다 */
const start = now => now.hour >= 18 ? shift(now.day, 1) : now.day;

/* 지점마다의 값을 우리 동네의 값으로 섞는다. 빠진 지점은 남은 지점의 몫을 키운다 */
function mix(v, how) {
  let s = 0, w = 0;
  for (const [i, k] of how) if (v && v[i] != null) { s += v[i] * k; w += k; }
  return w ? s / w : null;
}
function sky(m, i, day) {
  const d = m.날씨 && m.날씨[day], how = m.섞기 && m.섞기[i];
  if (!d || !how) return null;
  const one = k => mix(d[k], how), all = k => d[k] && d[k].map(v => mix(v, how));
  return { 기온: all("기온"), 아침: one("아침") ?? one("최저"), 최저: one("최저"), 최고: one("최고"), 비: all("비"), 양: all("양"), 바람: one("바람"), 추위: one("최저 체감"), 더위: one("최고 체감"), 쌓임: one("쌓임"), 맑음: one("맑음"), 흐림: one("흐림"), 안개: one("안개"), 잼: !!d.잼 };
}
/* 비인지 눈인지. 그때의 기온이 0°C 아래면 눈, 3°C 아래면 둘 다 말한다(analyst/ask/sky.py의 what과 같은 자리에서 가른다) */
function kind(w, parts) {
  const t = parts.flatMap(p => w.기온 ? w.기온.slice(p * 2, p * 2 + 2) : [(w.최저 + w.최고) / 2]), low = Math.min(...t), high = Math.max(...t), mid = t.reduce((a, b) => a + b, 0) / t.length;
  return mid < 0 && high < 3 ? "눈" : mid >= 3 && low >= 0 ? "비" : "비나 눈";
}
function during(p) {
  const a = p[0], b = p[p.length - 1];
  if (p.length === 4) return "하루 종일";
  if (p.length === 1) return `${PARTS[a]}에`;
  if (b - a + 1 !== p.length) return `${p.slice(0, -1).map(k => PARTS[k]).join(", ")}${batchim(PARTS[p[p.length - 2]]) ? "과" : "와"} ${PARTS[b]}에`;
  return a === 0 ? `${PARTS[b]}까지` : b === 3 ? `${PARTS[a]}부터` : `${PARTS[a]}부터 ${PARTS[b]}까지`;
}
/* 올 비나 눈: { parts, kind, sure: 60% 넘는지, top: 가장 높은 확률 }. 지나간 때는 뺀다 */
function wet(w, from) {
  if (!w.비) return null;
  const left = [0, 1, 2, 3].filter(p => p >= from && w.비[p] != null), sure = left.filter(p => w.비[p] >= 60), maybe = left.filter(p => w.비[p] >= 40), parts = sure.length ? sure : maybe;
  return parts.length ? { parts, kind: kind(w, parts), sure: sure.length > 0, top: Math.max(...parts.map(p => w.비[p])) } : null;
}
/* 앞날과의 기온 차이. 아침과 낮이 함께 움직였으면 하루로, 한쪽만 크게 움직였으면 그쪽으로 말한다 */
function warmth(w, b, word, late) {  // word: 「어제」, late: 아침이 지났는지
  const r = Math.round, day = w.최고, cold = day < 10, hot = day >= 27, feel = up => cold ? up ? "덜 춥겠습니다" : "춥겠습니다" : hot ? up ? "덥겠습니다" : "덜 덥겠습니다" : up ? "따뜻하겠습니다" : "서늘하겠습니다";
  if (!b) return cold ? `낮에도 ${r(day)}도까지만 오르겠습니다` : `낮에 ${r(day)}도까지 오르겠습니다`;
  const a = r(w.아침) - r(b.아침), c = r(day) - r(b.최고);
  if (late || Math.sign(a) === Math.sign(c) && Math.min(Math.abs(a), Math.abs(c)) >= 2) {
    const n = late ? c : Math.round((a + c) / 2);
    if (Math.abs(n) >= 2) return `${late ? "낮이 " : ""}${word}보다 ${Math.abs(n)}도쯤 ${feel(n > 0)}`;
  } else if (Math.max(Math.abs(a), Math.abs(c)) >= 3) {
    const [when, n] = Math.abs(a) >= Math.abs(c) ? ["아침이", a] : ["낮이", c];
    return `${when} ${word}보다 ${Math.abs(n)}도쯤 ${feel(n > 0)}`;
  }
  return cold && day < 5 ? `${word}만큼 춥겠습니다` : hot ? `${word}만큼 덥겠습니다` : `기온은 ${word}와 비슷하겠습니다`;
}

/* ── 특보. 구역의 이름이 시군구와 달라 맞춰 본다(analyst/ask/warn.py의 covers) ── */
const SEOUL = { 동남권: "서초 강남 송파 강동", 동북권: "노원 성북 중랑 성동 강북 도봉 동대문 광진", 서남권: "강서 양천 구로 영등포 동작 관악 금천", 서북권: "은평 종로 마포 서대문 중 용산" };
const SIDE = { 경상북도: "경북", 경상남도: "경남", 충청북도: "충북", 충청남도: "충남", 전라북도: "전북", 전라남도: "전남광주" };
function covers([name, inside, cut], town) {
  const [side, gu = ""] = town.split(" "), stem = gu.replace(/[시군구]$/, "");
  if (/바다|해상/.test(name)) return null;
  if (/^서해5도/.test(name)) return town === "인천 옹진군" ? inside : null;
  if (/^울릉도/.test(name)) return stem === "울릉" ? [] : null;
  if (!(SIDE[name] === side || name.startsWith(side) || side === "전남광주" && /^(?:광주|전남)/.test(name))) return null;
  if (!inside.length) return [];
  const own = side === "전남광주" && gu.endsWith("구") ? "광주" : stem;
  const hit = inside.filter(x => side === "서울" && /권$/.test(x) ? (SEOUL[x.replace(/^서울/, "")] || "").split(" ").includes(stem) : x.startsWith(own) || gu.endsWith("구") && x.startsWith(side));
  return cut ? hit.some(x => !/(?:산지|평지|산간|도서|[동서남북중]+부)$/.test(x)) ? null : [] : hit.length ? hit : null;  // 「봉화산지 제외」이면 봉화의 나머지에는 내려져 있다
}
function warnings(alert, town, day, now) {
  const w = alert && alert.특보;
  if (!w || now.at - Date.parse(w["받은 때"]) > 3 * 36e5) return [];
  const out = [], add = (rows, k) => { for (const r of rows || []) for (const a of r[k]) { const got = covers(a, town); if (got) { const part = got.filter(x => /[가-힣]+(?:산지|평지|도서|[동서남북]부|면|도)$/.test(x) || /[가-힣]/.test(x) && town.split(" ")[1] && x.replace(/^서울/, "") !== x); out.push({ 이름: r[0], 때: k === 2 ? r[1] : "", 곳: part.join(", ") }); break; } } };
  add(w.지금, 1);
  add(w.예비, 2);
  return out.filter(x => day === now.day || x.때.startsWith(`${day.slice(5, 7)}월 ${day.slice(8)}일`));  // 내일의 한 장에는 내일 시작하는 것만
}

/* ── 미세먼지. 이용 조건이 변경금지라 평균을 내지 않고, 우리 동네에서 가장 높은 측정소의 값을 그대로 적는다 ── */
const AREA = { 경기북부: "고양 구리 남양주 동두천 양주 의정부 파주 포천 가평 연천", 영동: "강릉 동해 삼척 속초 고성 양양 태백" };
function zone(town) {
  const [side, gu = ""] = town.split(" "), stem = gu.replace(/[시군구]$/, ""), has = k => AREA[k].split(" ").includes(stem);
  return side === "경기" ? has("경기북부") ? "경기북부" : "경기남부" : side === "강원" ? has("영동") ? "영동" : "영서" : side === "전남광주" ? gu.endsWith("구") ? "광주" : "전남" : side;
}
function dust(air, m, i, town, day, now) {
  if (!air) return null;
  const grade = g => g === "매우나쁨" ? "매우 나쁨" : g, will = ((air.예보 || {})[day] || {}).초미세먼지, say = will && grade(will[zone(town)]) || null, [code, gu] = m.코드[i] || [];
  if (day !== now.day) return say && { 등급: say, 예보: say };
  const all = air.곳.filter(r => r[0] === code && (!r[1] || !gu || r[1] === gu) && r[5] != null && now.at - Date.parse(`${r[9]}+09:00`) < 4 * 36e5), live = all.filter(r => r[4] === "도시대기"), top = (live.length ? live : all).sort((a, b) => b[5] - a[5])[0];
  return top ? { 값: top[5], 등급: grade(top[6]), 측정소: top[3], 여럿: (live.length ? live : all).length > 1, 때: +top[9].slice(11, 13), 예보: say } : say && { 등급: say, 예보: say };
}
function sun(alert, m, i, day) {  // 그날 가장 높은 자외선지수
  const s = alert && alert.자외선, code = (m.코드[i] || [])[0];
  if (!s || !code) return null;
  const v = s.곳[code] || (Object.entries(s.곳).find(([k]) => k.slice(0, 4) === code.slice(0, 4)) || [])[1], t0 = Date.parse(`${s.발표}+09:00`);
  if (!v) return null;
  const today = v.filter((x, k) => x != null && clock(t0 + k * 108e5).day === day);
  return today.length ? Math.max(...today) : null;
}
const bad = g => /나쁨/.test(g || "");

/* ── 한 장 ── */
function sheet(m, town, day, { air = null, alert = null, finds = null, now = clock() } = {}) {
  const i = m.시군구.indexOf(town), today = day === now.day, w = i < 0 ? null : sky(m, i, day);
  if (!w) return null;
  const ago = shift(day, -1), b = sky(m, i, ago), word = today ? "어제" : "오늘", part = today ? Math.floor(now.hour / 6) : 0, late = today && now.hour >= 10;
  const line = (d, x) => { const n = sky(m, i, shift(d, 1)), t = x.기온 || []; const v = [...t, n && n.기온 ? n.기온[0] : t[t.length - 1]], top = v.indexOf(Math.max(...v)), low = v.indexOf(Math.min(...v)); if (x.최고 > v[top]) v[top] = x.최고; if (low > 0 && low < 4 && x.최저 < v[low]) v[low] = x.최저; return v; };  // 0시부터 24시까지 세 시간마다
  const rain = wet(w, part), air_ = dust(air, m, i, town, day, now), uv = sun(alert, m, i, day), warns = warnings(alert, town, day, now), own = line(day, w), was_ = b ? line(ago, b) : null, night = Math.min(...own.slice(7)), plunge = was_ && Math.round(night) <= Math.round(w.아침) - 3 && Math.min(...was_.slice(7)) - night >= 5;
  const feel = plunge ? `밤에는 ${Math.round(night) || 0}도까지 떨어지겠습니다` : warmth(w, b, word, late);
  const r = Math.round, gu = town.split(" ").pop(), ga = x => x + (batchim(x) ? "이" : "가");

  /* 머리글: 먼저 알아야 할 것부터 두 마디 */
  const looks = w.맑음 >= 55 ? "맑고" : w.흐림 >= 55 ? "흐리고" : "";
  const first = rain ? `${during(rain.parts)} ${ga(rain.kind)} ${rain.sure ? "오겠고" : "올 수 있고"}` : air_ && bad(air_.등급) ? `미세먼지가 「${air_.등급}」이고` : looks;
  const title = `${first ? `${first}, ` : ""}${feel}`.replace(/^(맑고|흐리고), /, "$1 ");

  const take = [];
  if (rain && rain.sure) take.push(w.쌓임 >= 50 ? "눈이 쌓일 수 있으니 미끄럽지 않은 신발을 신으세요." : "우산을 챙기세요.");
  else if (rain) take.push("작은 우산을 넣어 두면 좋습니다.");
  if (w.추위 != null && w.추위 <= -10) take.push(`바람까지 더하면 ${r(w.추위)}도로 느껴집니다. 장갑과 목도리를 챙기세요.`);
  if (w.더위 != null && w.더위 >= 33) take.push(`한낮에는 ${r(w.더위)}도로 느껴집니다. 물을 자주 드세요.`);
  if (air_ && bad(air_.등급)) take.push("밖에 오래 있으면 마스크를 쓰세요.");
  if (w.안개 >= 40) take.push("아침에 안개가 낄 수 있습니다.");
  if (w.바람 >= 9) take.push(`바람이 초속 ${r(w.바람)}m까지 붑니다.`);
  if (uv >= 6) take.push("햇볕이 강해 자외선 차단제를 바르는 것이 좋습니다.");

  /* 값과, 바로 앞날보다 달라진 만큼 */
  const rows = [], costs = [], moved = (n, unit, d = 0) => Math.abs(n) < .5 / 10 ** d ? "그대로" : `${num(Math.abs(n), d)}${unit} ${n > 0 ? "오름" : "내림"}`, tell = k => b ? moved(r(w[k]) - r(b[k]), "도") : "";
  rows.push({ 이름: "아침 기온", 값: `${r(w.아침) || 0}도`, 차: b ? tell("아침") : "" }, { 이름: "낮 기온", 값: `${r(w.최고) || 0}도`, 차: tell("최고") });
  if (rain && w.양 && w.양[1] >= .5) rows.push({ 이름: rain.kind, 값: `${num(w.양[1], w.양[1] < 10 ? 1 : 0)}mm까지`, 글: `${during(rain.parts).replace(/에$/, "")} 확률은 ${r(rain.top / 5) * 5}%입니다.${rain.kind === "눈" ? " 양은 녹였을 때의 값입니다." : ""}` });
  if (air_) rows.push({ 이름: "초미세먼지", 값: air_.값 != null ? `${air_.값}, ${air_.등급}` : air_.등급, 나쁨: bad(air_.등급), 글: air_.값 != null ? `${air_.여럿 ? "동네에서 가장 높은 " : ""}${air_.측정소} 측정소의 ${air_.때}시 값입니다.${air_.예보 ? ` 하루 예보는 「${air_.예보}」입니다.` : ""}` : "국립환경과학원의 예보입니다." });
  const oil = m.기름, cost = oil && oil.값[i];
  if (cost && Date.parse(day) - Date.parse(oil.날) < 4 * 864e5) {
    const was = oil.앞 && shift(oil.날, -1) === oil.앞.날 && oil.앞.값[i], [p, name, dong] = oil["싼 곳"][i] || [];
    costs.push({ 이름: "휘발유", 값: `${num(cost)}원`, 차: was ? moved(cost - was, "원") : "", 글: `${short(oil.날)} 평균입니다.${p && p < cost ? ` 가장 싼 곳은 ${name}${dong ? `(${dong})` : ""}, ${num(p)}원입니다.` : ""}` });
  }
  for (const [n, v, d, at] of m.돈 || []) if (Date.parse(day) - Date.parse(at) < 6 * 864e5) costs.push(n === "코스피" ? { 이름: "코스피", 값: num(v), 차: moved(d, "%", 1), 글: `${short(at)}에 장을 마친 값입니다.` } : { 이름: "1달러", 값: `${num(v)}원`, 차: moved(d, "원", 1), 글: `${short(at)} 기준환율입니다.` });

  /* 동네에서 있는 일 */
  const place = town.split(" ").slice(0, 2).join(" "), here = (m.동네 && m.동네[day] || {})[place] || {}, news = [], off = (m["쉬는 날"] || {})[day], next = (m["쉬는 날"] || {})[shift(day, 1)], holy = x => x.replace(/^신정연휴$|^신정$/, "새해 첫날").replace(/^기독탄신일$/, "크리스마스"), when = today ? "오늘" : "내일";
  if (off) news.push(`${when}은 ${holy(off)}, 쉬는 날입니다.`);
  else if (next) news.push(`${today ? "내일" : "모레"}는 ${holy(next)}, 쉬는 날입니다.`.replace("내일는", "내일은"));
  if (here.장날) news.push(`${here.장날.slice(0, 3).join(", ")} 장날입니다.`);
  for (const [n, end, first] of (here.축제 || []).slice(0, 2)) news.push(end === day && first ? `${n}가 ${when} 열립니다.`.replace(/(.)가 /, (_, c) => ga(c) + " ") : end === day ? `${n}, ${when} 끝납니다.` : first ? `${n}, ${when} 시작해 ${short(end)}까지 합니다.` : `${n}, ${short(end)}까지 합니다.`);
  for (const [n, end, first] of (here.청약 || []).slice(0, 2)) news.push(`${n} 청약을 ${end === day ? `${when}까지` : first ? `${when}부터 ${short(end)}까지` : `${short(end)}까지`} 받습니다.`);
  const side = town.split(" ")[0], fresh = finds && Math.abs(Date.parse(now.day) - Date.parse(finds.날)) <= 864e5 ? [...((finds.동네 || {})[town] || []), ...((finds.동네 || {})[side] || []), ...(finds.오늘 || []).filter(f => f && !f.지역)].filter((f, k, all) => f && f.제목 && !(side === "전남광주" && f.제목.startsWith(gu.endsWith("구") ? "전남 " : "광주 ")) && all.findIndex(x => x.열쇠 === f.열쇠) === k).slice(0, 2) : [];
  const s = m.해 && m.해[day] && m.섞기 && m.섞기[i], rise = s && m.해[day].map(v => r(mix(v, s)));
  return { day, town, 동네: gu, 날: long(day), 오늘: today, 앞: word, 앞잼: !!(b && b.잼), 제목: `${title}.`, 챙길: take.slice(0, 2), 특보: warns, 날씨: w, 앞날씨: b, 선: own, 앞선: was_, 비: rain, 해: rise, 표: rows, 값: costs, 소식: news, 발견: fresh };
}
/* 재료를 받는다. 날씨가 든 것만 꼭 있어야 하고, 나머지는 없으면 없는 대로 적는다 */
async function load(get = u => fetch(u, { cache: "no-cache" })) {
  const one = async k => { const r = await get(FILES[k]); if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); };
  const [m, ...rest] = await Promise.allSettled(["m", "air", "alert", "finds"].map(one));
  if (m.status !== "fulfilled") throw m.reason;
  const [air, alert, finds] = rest.map(r => r.status === "fulfilled" ? r.value : null);
  return { m: m.value, air, alert, finds };
}
/* 알림 한 통. 화면의 한 장과 같은 말로 짓는다(sw.js) */
function note(s) {
  if (!s) return { title: "내 아침", body: "날씨 자료를 받지 못했습니다. 눌러서 다시 열어 보세요." };
  const [a, b] = s.표, warn = s.특보.map(w => w.때 ? `${w.이름}가 있습니다.` : `${w.이름}가 내려져 있습니다.`);
  return { title: `${s.오늘 ? "" : "내일 "}${s.제목.replace(/\.$/, "")}`, body: [`${s.동네}, 아침 ${a.값} 낮 ${b.값}.`, ...[...new Set(warn)].slice(0, 2), ...s.챙길, ...s.소식.slice(0, 1)].join(" ") };
}
return { sheet, note, load, clock, shift, start, FILES, PARTS, short };
})();
if (typeof module !== "undefined") module.exports = Morning;
