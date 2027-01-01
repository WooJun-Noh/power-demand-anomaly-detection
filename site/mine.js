"use strict";
/* 첫 화면에서 설정한 동네(Prefs의 town, 시군구 하나)의 값만 골라 카드로 낸다.
   of(갈래, 보는 법들, d, s)는 [{ ...카드, at: 큰 값으로 올릴 보는 법의 번호(없으면 아래에만 둔다) }]. d와 s는 index.html의 got과 bulk이다.
   시군구의 값은 stage.json(지도와 같은 값), 시도의 값은 today.json에 있다. 시군구 값이 없으면 시도 값을 쓰고 제목에 그 시도를 적는다. 둘 다 없으면 카드를 내지 않는다. */
const Mine = (() => {
const SIDES = { 광주: ["광주", "전남과 광주"], 전남: ["전남", "전남과 광주"] };  // 자료마다 합친 이름과 나눈 이름이 섞여 있다
const pick = (rows, h) => { for (const n of SIDES[h.side] || [h.side]) { const r = (rows || []).find(r => r[0] === n); if (r) return r; } return null; };
/* 실거래가 자료의 시군구. 설정의 「성남시 분당구」를 여기서는 「성남 분당구」로 적고, 세종은 「세종시」 하나다 */
const ward = (rows, h) => { const n = h.gu ? h.gu.replace(/시 (?=\S+구$)/, " ") : `${h.side}시`; return (rows || []).find(r => r[0] === n); };
/* 몇 번째인지. 가운데보다 아래면 반대쪽에서 센다 */
function order(v, i, [high, low], what, side, say) {  // side: 1이면 늘 위에서, -1이면 늘 아래에서 센다
  const all = v.filter(x => x != null).sort((a, b) => b - a), up = all.indexOf(v[i]) + 1, down = all.length - all.lastIndexOf(v[i]), top = side ? side > 0 : up <= down;
  const same = all.filter(x => x === v[i]).length, k = top ? up : down, mid = all[Math.floor(all.length / 2)];
  return { all: all.length, mid, say: k === 1 && same > 1 && say ? `${what} ${all.length}곳 가운데 ${same}곳이 ${say(v[i])}입니다.` : `${what} ${all.length}곳 가운데 ${k === 1 ? "가장" : `${k}번째로`} ${top ? high : low}.` };
}
const MANY = ["많습니다", "적습니다"], DEAR = ["비쌉니다", "쌉니다"], HIGH = ["높습니다", "낮습니다"], FAR = ["멉니다", "가깝습니다"];
/* 지도의 보는 법: 갈래 → 이름 → [카드 제목, 순위의 말, 값을 적는 법, 덧붙일 말] */
const MAPS = {
  "전기/전기차": { "주민 100명에": ["주민 100명에 전기차", MANY, v => `${num(v, 2)}대`] },
  "집값/매매": { "84㎡ 아파트 중간값": ["84㎡(34평) 아파트 한 채 값", DEAR, v => eok(Math.round(v * 1e4)), "그해 실제로 거래된 전용면적 80~86㎡ 아파트의 중간값입니다. 출처: 국토교통부 실거래가"], 미분양: ["주민 1,000명에 미분양 주택", MANY, v => `${num(v, 1)}호`, "지었거나 짓고 있는데 아직 팔리지 않은 집입니다. 시에 딸린 구는 시 전체의 값입니다. 출처: 국토교통부 미분양현황(KOSIS)"], 땅값: ["한 해 동안 바뀐 땅값", ["많이 올랐습니다", "적게 오르거나 내렸습니다"], v => sign(v), "그 지역의 땅을 모두 합친 평균입니다. 출처: 한국부동산원 전국지가변동률조사(KOSIS)"], 빈집: ["전체 집 가운데 빈집", HIGH, v => `${num(v, 1)}%`, "11월 1일에 사람이 살지 않던 집이라, 이사하느라 비었거나 새로 지은 집도 들어 있습니다. 시에 딸린 구는 시 전체의 값입니다. 출처: 국가데이터처 주택총조사(KOSIS)"] },
  "집값/전월세": { "오피스텔 월세": ["원룸 크기 오피스텔 월세", DEAR, v => `${num(v)}만 원`, () => ROOM], "빌라 월세": ["원룸 크기 빌라 월세", DEAR, v => `${num(v)}만 원`, () => ROOM], "원룸 월세 1년 변화": ["원룸 크기 오피스텔과 빌라의 월세, 1년 사이", HIGH, v => sign(v), () => WENT], "아파트 월세 1년 변화": ["아파트 월세, 1년 사이", ["많이 올랐습니다", "적게 오르거나 내렸습니다"], v => sign(v), "두 해에 새로 맺은 계약을 같은 단지, 같은 크기의 집끼리 비교했습니다. 보증금이 2억 원을 넘는 계약은 뺐습니다. 출처: 국토교통부 실거래가"] },
  "경제/기름값": { "휘발유 1리터": ["휘발유 1리터", DEAR, v => `${num(v)}원`] },
  "날씨/미세먼지": { "나빴던 날": ["초미세먼지가 나빴던 날", MANY, v => `${num(v)}일`, "하루 평균이 35µg/m³를 넘은 날을 셌습니다. 출처: 국립환경과학원 대기오염도 확정자료"] },
  "동네/인구": { "1년 사이 늘거나 준 사람": ["1년 사이 늘거나 준 사람", ["많이 늘었습니다", "많이 줄었습니다"], v => sign(v)], "10년 사이 늘거나 준 사람": ["10년 사이 늘거나 준 사람", ["많이 늘었습니다", "많이 줄었습니다"], v => sign(v), "해마다 12월 말의 주민등록 인구를 견주었습니다. 출처: 행정안전부 주민등록 인구(KOSIS)"], "이사로 늘거나 준 사람": ["이사로 늘거나 준 사람", ["많이 늘었습니다", "많이 줄었습니다"], v => sign(v), "이사 온 사람에서 떠난 사람을 뺀 수를 주민 수로 나눴습니다. 태어나고 세상을 떠난 사람은 넣지 않았습니다. 출처: 국가데이터처 국내인구이동통계(KOSIS)"], "65세 이상": ["주민 가운데 65세 이상", HIGH, v => `${num(v, 1)}%`, "시에 딸린 구는 시 전체의 값입니다. 출처: 국가데이터처 e-지방지표(KOSIS)"], "혼자 사는 집": ["전체 가구 가운데 혼자 사는 집", HIGH, v => `${num(v, 1)}%`, "시에 딸린 구는 시 전체의 값입니다. 출처: 국가데이터처 e-지방지표(KOSIS)"] },
  "동네/가게와 일자리": { 가게: ["주민 1,000명에 가게", MANY, v => `${num(v)}곳`], 일자리: ["주민 1,000명에 일자리", MANY, v => `${num(v)}개`, "국민연금에 가입한 사업장에서 일하는 사람을 셌습니다. 직원이 적은 사업장과 공무원, 교사는 빠져 있습니다."], 고용률: ["고용률", HIGH, v => `${num(v, 1)}%`, "15세가 넘은 주민 가운데 일하는 사람의 비율입니다. 출처: 국가데이터처 지역별고용조사(KOSIS)"] },
  "동네/역과 학교": { 지하철역: ["지하철역에서 1km 안에 사는 사람", MANY, v => `${num(v)}%`], 초등학교: ["초등학교에서 500m 안에 사는 사람", MANY, v => `${num(v)}%`], 소아과: ["소아과에서 1km 안에 사는 사람", MANY, v => `${num(v)}%`] },
  "동네/병원과 안전": { "가장 가까운 응급실까지": ["가장 가까운 응급실까지", FAR, v => `${num(v, 1)}km`, "동마다의 직선거리를 사는 사람 수로 평균했습니다."], 교통사고: ["주민 1,000명에 교통사고", MANY, v => `${num(v, 1)}건`, "경찰에 신고된 사고만 셌습니다. 시에 딸린 구는 시 전체의 값입니다. 출처: 경찰청 교통사고통계(KOSIS)"], 화재: ["주민 1만 명에 화재", MANY, v => `${num(v, 1)}건`, "산과 들, 자동차에서 난 불도 셌습니다. 시에 딸린 구는 시 전체의 값입니다. 출처: 소방청 화재통계(KOSIS)"], 의사: ["주민 1,000명에 의사", MANY, v => `${num(v, 1)}명`, "병원과 의원에서 일하는 의사이고, 치과의사와 한의사도 셌습니다. 시에 딸린 구는 시 전체의 값입니다. 출처: 국가데이터처 e-지방지표(KOSIS)"] },
  "동네/밤과 휴일": { "일요일에 여는 약국": ["주민 10만 명에 일요일에 여는 약국", MANY, v => `${num(v)}곳`, "여는 시간은 약국이 적어 낸 것이라 실제와 다를 수 있습니다. 출처: 국립중앙의료원"] },
  "동네/축제와 장날": { "지난 한 해의 축제": ["지난 한 해 동안 열린 축제", MANY, v => `${num(v)}개`, "지자체가 전국문화축제표준데이터에 올린 축제만 셌습니다."] },
  "동네/예산": { 재정자립도: ["재정자립도", HIGH, v => `${num(v, 1)}%`], "복지에 쓰는 몫": ["예산에서 복지에 쓰는 몫", ["큽니다", "작습니다"], v => `${num(v, 1)}%`], "한 사람에 예산": ["주민 한 사람에 예산", MANY, v => `${num(v)}만 원`] }
};
/* 시도마다의 막대: 갈래 → 이름 → [카드 제목, 순위의 말, 값을 적는 법, 막대에서 뺀 시도까지 모두 든 표] */
const BARS = {
  "집값/대출": { "값의 절반을 빌리면": ["84㎡ 아파트값의 절반을 빌리면 한 달에", MANY, v => `${num(v)}만 원`] },
  "날씨/미세먼지": { 지금: ["지금 가장 높은 측정소의 초미세먼지", HIGH, v => `${num(v)}µg/m³`, null, "15까지가 「좋음」, 35까지가 「보통」, 75까지가 「나쁨」입니다. 우리 구나 시의 값은 아래의 「지금 미세먼지 어때?」를 눌러 보세요."], "내일 예상": ["내일 하루 평균 초미세먼지", HIGH, v => `${num(v)}µg/m³`, null, "15까지가 「좋음」, 35까지가 「보통」, 75까지가 「나쁨」입니다. 직접 만든 모델의 예상입니다."], "내일 오존": ["내일 오존이 가장 높을 때의 값", HIGH, v => `${v.toFixed(3)}ppm`, null, "0.030까지가 「좋음」, 0.090까지가 「보통」, 0.150까지가 「나쁨」입니다. 직접 만든 모델의 예상입니다."] },
  "지금/차와 자전거": { "빈 충전기": ["지금 비어 있는 전기차 충전기", MANY, v => `${num(v)}대`, d => d.지금.충전기.시도], "주차장 빈자리": ["지금 비어 있는 주차장 자리", MANY, v => `${num(v)}자리`, d => d.지금.주차장.시도] }
};

function sky(modes, h, i) {
  const t = modes.findIndex(m => m.n === "기온"), r = modes.findIndex(m => m.n === "비나 눈");
  if (t < 0) return [];
  const T = modes[t].f, R = r < 0 ? null : modes[r].f, days = [...new Set(T.map(f => f[2]))].filter(d => dayGap(d) > 0).map(d => T.map((f, k) => f[2] === d ? k : -1).filter(k => k >= 0)).filter(k => k.length === 2);
  if (!days.length) return [];
  const [a, b] = days[0], deg = k => num(T[k][1][i], 1), wet = k => R[k][1][i], pct = v => v < 5 ? "5% 아래" : v >= 95 ? "95% 이상" : `${v}%`, near = "가까운 관측 지점 세 곳의 예상을 거리에 따라 섞은 값입니다.";
  // 비나 눈의 확률은 하루의 앞(새벽과 오전)과 뒤(오후와 밤)로 나뉘어 있다. 하루 전체의 확률은 둘보다 높을 수 있어 하나로 합쳐 적지 않는다
  const half = R && [`오전까지 ${pct(wet(a))}`, `오후부터 ${pct(wet(b))}`], late = R && wet(b) >= wet(a);
  const body = table(["날", "아침", "낮", ...R ? ["비나 눈, 오전까지", "오후부터"] : []], days.map(([x, y]) => [`${+T[x][2].slice(5, 7)}/${+T[x][2].slice(8)}(${"일월화수목금토"[new Date(T[x][2]).getUTCDay()]})`, `${deg(x)}°C`, `${deg(y)}°C`, ...R ? [pct(wet(x)), pct(wet(y))] : []]));
  const out = [{ at: t, title: `${h.name}, 내일 아침과 낮의 기온`, big: `${deg(a)}~${deg(b)}°C`, line: R ? `비나 눈이 올 확률은 ${half[0]}, ${half[1]}입니다.` : "", notes: [near, AHEAD_FROM], body }];
  if (R) out.push({ at: r, title: `${h.name}, 내일 ${late ? "오후부터 밤까지" : "새벽부터 오전까지"} 비나 눈이 올 확률`, big: pct(late ? wet(b) : wet(a)), line: `${late ? "오전까지는" : "오후부터는"} ${pct(late ? wet(a) : wet(b))}입니다.`, notes: [near, AHEAD_FROM], body });
  return out;
}
/* 그림의 값이 아닌 자료에서 내는 카드. 그림이 전국이나 다른 곳의 것인데 큰 값으로 올릴 때는 그렇다고 적는다 */
const ALL = " 그래프는 전국의 값입니다.";
const named = (modes, n) => modes.findIndex(m => m.n === n);
const MORE = {
  "집값/매매": (d, s, h) => {
    const all = homes(d.집값)[h.side], g = all && ward(all.구, h);
    return [g && { title: `${h.name} 아파트값`, big: `1년 사이 ${ended(g[1])}`, line: `전세는 ${ended(g[2])}.`, notes: ["같은 단지, 같은 면적끼리 비교한 값입니다. 출처: 국토교통부 실거래가"] },
      all && all["1년(%)"] != null && { title: `${h.side} 아파트값`, big: `1년 사이 ${ended(all["1년(%)"])}`, line: all["3달(%)"] == null ? "" : `석 달 전보다는 ${ended(all["3달(%)"])}.`, mini: all.흐름 && { 값: all.흐름 } }];
  },
  "집값/전월세": (d, s, h) => { const g = ward((homes(d.집값)[h.side] || {}).구, h); return [g && g[3] != null && { title: `${h.name}의 전세금`, big: `집값의 ${num(g[3])}%`, line: `1년 사이 전세가 ${ended(g[2])}.`, notes: ["이 비율이 높으면 집값이 내릴 때 전세금을 다 돌려받지 못할 위험이 커집니다. 출처: 국토교통부 실거래가"] }]; },
  "집값/청약": (d, s, h) => {
    if (!d.청약) return [];
    const L = d.청약.값.filter(r => (SIDES[h.side] || [h.side]).includes(r[1].split(" ")[0])), when = r => r[3] === r[4] ? day(r[3]) : `${day(r[3])}~${day(r[4])}`, a = L[0], n = (pick(d.청약.시도, h) || [0, 0])[1];  // 목록은 전국에서 이른 스무 건뿐이라 수는 시도의 표에서 읽는다
    return [{ at: 0, title: `${h.side}에서 접수하고 있거나 곧 접수할 청약`, big: `${num(n)}건`, line: a ? `가장 이른 것은 ${a[0]}(${a[1]})이고, ${when(a)}에 접수합니다.` : n ? "" : "새 모집공고가 나오면 여기에 나옵니다.", notes: ["출처: 한국부동산원 청약홈"], body: a && table(["이름", "곳", "접수"], L.map(r => [r[0], r[1], when(r)])) }];
  },
  "경제/장바구니": (d, s, h) => { const r = d.장바구니 && pick(d.장바구니.달걀, h), all = r && d.장바구니.고기.find(x => x[0] === "달걀"); return [r && { title: `${h.side}의 달걀 한 판(30개)`, big: `${num(r[1])}원`, line: all ? `전국 평균은 ${num(all[2])}원입니다.` : "", notes: ["조사한 가게가 많지 않아 날마다 크게 바뀔 수 있습니다. 다른 먹거리는 전국의 값만 있습니다. 출처: 축산물품질평가원"] }]; },
  "집값/앞으로": (d, s, h, i, modes) => {
    const p = d["집값 예상"], v = p.시도[h.side], g = v && ward(p.구[h.side], h), say = x => Math.abs(x) < .3 ? "거의 그대로" : `${num(Math.abs(x), 1)}%쯤 ${x > 0 ? "오름" : "내림"}`, risk = (x, w) => Math.abs(x) < w ? "빗나가는 폭이 더 커서, 오르내리는 방향도 틀릴 수 있습니다." : "";
    return [g && { at: modes.findIndex(m => m.n === h.side), ai: true, title: `${h.name} 아파트값, 앞으로 석 달`, big: say(g[1]), line: `${risk(g[1], p.폭.구)} 그래프는 ${h.side} 전체입니다.`.trim(), notes: [`${p.앞}에 팔린 값과 ${p.뒤}에 팔릴 값을 비교한 예상입니다. 열에 아홉은 실제와의 차이가 ${p.폭.구}%p 안이었습니다. 사거나 팔라는 뜻이 아닙니다.`] }];
  },
  "경제/일과 물가": (d, s, h, i, modes) => {
    const p = d["시도 물가"], j = d.통계 && d.통계.실업률, a = p && pick(p.시도, h), b = j && pick(j.시도, h), whole = (v, all) => Math.abs(v - all) < .05 ? "전국과 같습니다." : `전국(${num(all, 1)}%)보다 ${v > all ? "높습니다" : "낮습니다"}.`;
    return [a && { at: named(modes, "물가"), title: `${h.side} 물가, ${p.때}`, big: `한 해 사이 ${num(Math.abs(a[1]), 1)}% ${a[1] < 0 ? "내림" : "오름"}`, line: `${d.통계 && d.통계.물가 ? whole(a[1], d.통계.물가.값) : ""}${ALL}`.trim(), notes: ["출처: 국가데이터처 소비자물가조사"] }, b && { at: named(modes, "실업률"), title: `${b[0]} 실업률, ${j.때}`, big: `${num(b[1], 1)}%`, line: whole(b[1], j.값) + ALL, notes: ["출처: 국가데이터처 경제활동인구조사"] }];
  },
  "날씨/해 뜨는 때": (d, s, h) => { const k = Object.keys(d.해).find(k => dayGap(k) === 1), r = k && pick(d.해[k], h); return [r && { at: 0, title: `${r[0]}, 내일 해 뜨는 시각`, big: r[1], line: `${r[2]}에 지고, 낮은 ${r[3]}입니다.${r[0] === "서울" ? "" : " 그래프는 서울의 시각입니다."}` }]; },
  // 특보는 내 동네에 없더라도 접지 않는다(KEEP). 구역의 이름이 시군구와 달라 내 동네 것인지는 질문의 답(warn.py)이 가린다
  "날씨/특보와 자외선": (d, s, h) => { const u = d.지금 && d.지금.자외선, r = u && pick(u.시도, h); return [r && { title: `${r[0]}의 자외선지수, ${dayName(u.날)}`, big: `${r[1]} (${r[2]})`, line: "하루 가운데 가장 높을 때의 값입니다.", notes: ["출처: 기상청 생활기상지수"] }]; },
  "동네/인구": (d, s, h, i) => { const n = s.동네 && s.동네.사람 && s.동네.사람[i]; return [n && { title: `${h.name}에 사는 사람`, big: `${num(n)}명`, line: `${+s.동네.달.slice(0, 4)}년 ${+s.동네.달.slice(5)}월의 주민등록 인구입니다.`, notes: ["출처: 행정안전부 주민등록 인구"] }]; },
  "동네/출생": (d, s, h, i, modes) => {
    const b = s.아기, v = b && b.값[i], w = d.생활 && d.생활.출생, r = w && pick(w.시도, h);
    const src = ["출처: 국가데이터처 인구동향조사"], rate = named(modes, "합계출산율");
    return [v && { at: 0, title: `${h.name}에서 ${b.해}년에 태어난 아기`, big: `${num(v[0])}명`, line: ALL.trim(), notes: src }, v && v[1] != null && { at: rate, title: `${h.name}, ${b.해}년 합계출산율`, big: `${num(v[1], 2)}명`, line: `전국은 ${num(b.전국, 2)}명입니다.${ALL}`, notes: src },
      r && { at: v ? undefined : 0, title: `${r[0]}에서 ${w.해}년 ${w.달}월까지 태어난 아기`, big: `${num(r[1])}명`, line: `한 해 전 같은 때보다 ${num(Math.abs(r[2]), 1)}% ${r[2] < 0 ? "적습니다" : "많습니다"}.${v ? "" : ALL}`, notes: src }];
  },
  "동네/병원과 안전": (d, s, h) => { const n = d.통계 || {}; return [["사고", "교통사고로 숨진 사람", "명"], ["화재", "불이 난 횟수", "건"]].map(([k, t, u]) => { const r = n[k] && pick(n[k].시도, h); return r && { title: `${r[0]}에서 ${n[k].때} ${t}`, big: `${num(r[1])}${u}`, line: `전국은 ${num(n[k].값)}${u}입니다.` }; }); }
};
/* 카드는 없어도 질문에는 지역으로 답하는 갈래 */
const ASKED = new Set(["날씨/지난 날씨", "지금/도서관과 민원실"]);

function of(path, modes, d, s) {
  const h = Prefs.home, i = h && s && s.시군구 ? s.시군구.indexOf(h.name) : -1, out = [];
  if (!h) return out;
  if (path === "날씨/예보") return i < 0 ? out : sky(modes, h, i);
  modes.forEach((m, at) => {
    const a = m.k === "map" && i >= 0 && (MAPS[path] || {})[m.n], b = m.k === "bars" && (BARS[path] || {})[m.n];
    if (a) {
      const last = m.f[m.f.length - 1], v = last[1][i], [title, words, say, note] = a;
      if (v == null) return;
      const change = title.endsWith("늘거나 준 사람"), o = order(last[1], i, words, "시군구", change && Math.sign(v), say), past = m.years ? m.f.map(f => f[1][i]) : [], old = m.f.length > 10 ? m.f[m.f.length - 11] : null;
      out.push({ at, title: `${h.name}, ${m.years ? `${last[0]}년 ` : ""}${title}`, big: say(v), line: change && Math.abs(v) < .05 ? "거의 그대로입니다." : change ? o.say : `${o.say} 중간값은 ${say(o.mid)}입니다.`,
        notes: [typeof note === "function" ? note() : note, old && old[1][i] != null ? `10년 전(${old[0]}년)에는 ${say(old[1][i])}이었습니다.` : ""], mini: past.filter(x => x != null).length > 2 && { 값: past } });
    }
    if (b) {
      const all = b[3] ? b[3](d).map(r => [r[0], r[1]]) : m.r, r = pick(all, h), [title, words, say, , note] = b;
      if (!r) return;
      if (!pick(m.r, h)) m.r.push(r);
      out.push({ at, title: `${r[0]}, ${title}`, big: say(r[1]), line: order(all.map(x => x[1]), all.indexOf(r), words, "시도").say, notes: [note], ai: m.n === "내일 예상" });
    }
  });
  if (MORE[path]) try { out.push(...MORE[path](d, s || {}, h, i, modes).filter(Boolean)); } catch (e) { console.warn(path, e); }
  return out;
}
const KEEP = new Set(["날씨/특보와 자외선"]);
return { of, folds: path => !KEEP.has(path), asked: path => ASKED.has(path), asks: path => ASKED.has(path) || path in MAPS || path in BARS || path in MORE || path === "날씨/예보" };
})();
