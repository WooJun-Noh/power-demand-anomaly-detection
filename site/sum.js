"use strict";
/* 「만약에」 화면의 셈. 화면을 건드리지 않는 것만 모아 두어, tests/test_whatif.py가 파이썬의 셈(analyst/ask/loan.py)과 같은지 그대로 돌려 본다.
   돈의 단위는 원이다. 한쪽의 조건 s = { way: "사기" | "전세" | "월세", price: 집값이나 보증금, rent, own: 내 돈, rate(%), years, pay: "같은 돈" | "원금" | "이자만" } */
const Sum = (() => {
const each = (v, r, n) => { const x = r / 1200; return x ? v * x / (1 - (1 + x) ** -n) : v / n; };  // 원리금균등: 다달이 갚는 돈
/* → { loan, spare: 남는 내 돈, parts: { 이자, 원금, 월세 }(첫 달), total, last: 마지막 달, interest: 다 갚을 때까지 내는 이자 } */
function month(s) {
  const loan = Math.max(0, s.price - s.own), spare = Math.max(0, s.own - s.price), n = s.years * 12, first = loan * s.rate / 1200;
  let back = 0, last = first, all = first * n;
  if (s.way === "사기" && s.pay !== "이자만" && loan) {
    if (s.pay === "원금") { back = loan / n; last = back * (1 + s.rate / 1200); all = first * (n + 1) / 2; }
    else { last = each(loan, s.rate, n); back = last - first; all = last * n - loan; }
  }
  const rent = s.way === "월세" ? s.rent : 0;
  return { loan, spare, parts: { 이자: first, 원금: back, 월세: rent }, total: first + back + rent, last: last + rent, interest: all };
}
/* 「124만 원」. 백만 원이 안 되면 천 원까지. rates.won과 같다 */
function won(v) {
  const small = v < 1e6, k = small ? round(v / 1000) : round(v / 1e4) * 10, rest = k % 10, man = Math.floor(k / 10), eok = Math.floor(man / 1e4), m = man % 1e4;
  return [eok ? `${eok}억` : "", m ? `${m.toLocaleString("en")}만` : "", rest && small ? `${rest},000` : ""].filter(Boolean).join(" ") + (rest && small ? "원" : k ? " 원" : "0원");
}
const round = v => { const f = Math.floor(v), d = v - f; return d === .5 ? f + f % 2 : Math.round(v); };  // 파이썬의 round와 같게(딱 절반이면 짝수로)
/* 적은 돈을 읽는다. 「7억 3천」 「7.3억」 「5000만 원」 「73250」(만 원). 읽지 못하면 null */
function read(t) {
  const s = t.replace(/[\s,원]/g, "");
  if (/^\d+(\.\d+)?$/.test(s)) return +s * 1e4;
  const m = /^(?:(\d+(?:\.\d+)?)억)?(?:(\d+)천(?:만)?|(\d+)백(?:만)?|(\d+)만?)?$/.exec(s);
  return !m || !s ? null : Math.round((m[1] || 0) * 1e8 + (m[2] || 0) * 1e7 + (m[3] || 0) * 1e6 + (m[4] || 0) * 1e4);
}
return { each, month, won, read };
})();
if (typeof module === "object") module.exports = Sum;
