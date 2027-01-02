"use strict";
/* 자료 출처(sources.html). 자료의 이름과 낸 기관은 화면에 적혀 있고, 여기서는 언제까지의 것인지만 채운다. 이름은 화면의 것과 같아야 한다(tests/test_sources.py) */
(() => {
const day = Aside.day, month = m => `${m.slice(0, 4)}년 ${+m.slice(5)}월`;
const WHEN = {
  "전력 사용": d => `${day(d.수요.시각)} ${+d.수요.시각.slice(11, 13)}시`,
  "발전원별 발전량": d => day(d.발전원.날),
  "도매가격": d => day(d.가격.실제.날짜),
  "전기차 등록": d => `${d.전기차.해}년 ${d.전기차.달}월`,
  "아파트 실거래가": d => day(d.집값["마지막 거래"]),
  "오피스텔과 빌라 월세": d => day(d.월세.날),
  "규제지역과 토지거래허가구역": () => "2026년 12월 18일",  // analyst/ask/zones.py의 SEEN과 같게
  "주가지수": d => day(d.주가.코스피.날),
  "회사 주가": d => day(d.종목.날),
  "ETF": d => day(d.ETF.날),
  "미국 주가지수": d => `미국 ${day(d.미국["나스닥 100"].날)}`,
  "회사 실적과 배당": d => `${d.회사["배당 해"]}년`,
  "금값": d => day(d.금.날),
  "환율": d => day(d.생활.환율.날),
  "은행 금리": d => d.금리.때,
  "기름값": d => day(d.생활.기름값.날),
  "장바구니 값": d => day(d.장바구니.날),
  "물가": d => d.통계.물가.때,
  "최저임금": d => `${(d.최저임금.내년 || d.최저임금.올해)[0]}년`,
  "지난 날씨": d => day(d.날씨.날.at(-1)[0]),
  "인구": d => month(d.동네.달.인구),
  "태어난 아기": d => `${d.생활.출생.해}년 ${d.생활.출생.달}월`,
  "이사한 사람": d => d.이사.달[1],
  "시군구마다의 고용률": d => d.고용률.때,
  "시군구마다의 미분양": d => d["시군구 미분양"].때,
  "시군구마다의 땅값": d => d["시군구 땅값"].때,
  "시군구마다의 교통사고와 화재": d => `${d["시군구 사고와 불"].교통사고.해}년`,
  "결혼과 이혼": d => `${d.혼인.혼인.해}년`,
  "가게": d => month(d.동네.달.가게),
  "일자리": d => month(d.동네.달.일자리),
  "대학": d => `${d.생활.대학.해}년`,
  "병의원과 약국": d => day(d["밤과 휴일"].날),
  "축제와 장날": d => day(d["축제와 장날"].날),
  "독감과 감기": d => d.독감.때,
  "응급실": d => day(d.생활.응급실.날),
  "범죄": d => `${d.생활.범죄.해}년`,
  "예산": d => `${d.예산.해}년`
};
Aside.today().then(d => {
  for (const li of document.querySelectorAll(".when li")) try { li.lastElementChild.textContent = WHEN[li.firstElementChild.firstChild.data](d); } catch { }  // 날짜가 없는 자료는 비워 둔다
}, e => { document.getElementById("fresh").textContent = `날짜를 불러오지 못했습니다(${e.message}). 잠시 뒤에 새로 고쳐 보세요.`; });
/* 언제부터 언제까지의 자료로 답하는지. 답과 함께 미리 셈해 둔 파일에 들어 있어, 펼칠 때만 받는다 */
document.getElementById("spans").addEventListener("toggle", () => {
  const ul = document.getElementById("cover"), say = lines => { ul.replaceChildren(...lines.map(t => Object.assign(document.createElement("li"), { textContent: t }))); };
  fetch("https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/ask/ready.json").then(r => r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))).then(d => say(d["기간"].map(l => l.replace(/^- /, ""))), e => say([`불러오지 못했습니다(${e.message}). 잠시 뒤에 다시 펼쳐 보세요.`]));
}, { once: true });
})();
