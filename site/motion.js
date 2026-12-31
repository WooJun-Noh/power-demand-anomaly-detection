"use strict";
/* 모든 화면이 함께 쓰는 움직임. 기기나 설정에서 움직임을 줄인 사람에게는 아무것도 하지 않는다.
   글과 값은 처음부터 맞는 채로 화면에 있고, 보이는 순간에 한 번만 움직인다. 그래서 여기서 무엇이 잘못돼도 내용은 남는다. */
const Motion = (() => {
window.Prefs ||= { get: () => 1, on() { }, scale: 1, dark: matchMedia("(prefers-color-scheme: dark)").matches, calm: matchMedia("(prefers-reduced-motion: reduce)").matches };  // 옛 화면이 남아 prefs.js 없이 열린 때
const OUT = "cubic-bezier(.2, .75, .25, 1)";
const on = () => !Prefs.calm && !!Element.prototype.animate && "IntersectionObserver" in window;
const go = (el, frames, ms, delay = 0, ease = OUT) => el.animate(frames, { duration: ms, delay, easing: ease, fill: "backwards" });

/* 보이면 바로, 아직 아래에 있거나 접혀 있으면 보이는 순간에 한 번 f를 부른다. 함께 보인 것에는 차례(i)를 준다 */
const todo = new WeakMap();
const eye = "IntersectionObserver" in window && new IntersectionObserver(list => {
  let i = 0;
  for (const e of list) if (e.isIntersecting) { eye.unobserve(e.target); todo.get(e.target)(i++); }
});
function seen(els, f) {
  if (!on()) return;
  let i = 0;
  for (const el of els) {
    const r = el.getBoundingClientRect(), shown = r.height && r.top < innerHeight && r.bottom > 0 && (!el.checkVisibility || el.checkVisibility());
    if (shown) f(el, i++); else { todo.set(el, k => f(el, k)); eye.observe(el); }
  }
}

/* 숫자가 아래에서 한 자리씩 올라와 앉는다. 중간에 틀린 값을 보이지 않고, 끝나면 보통 글로 되돌린다.
   글자를 하나씩 상자에 담으면 이웃한 글자끼리 당겨 붙는 간격(커닝)이 사라져 폭이 달라지고, 되돌리는 순간 글이 옆으로 당겨진다(우준 12/31).
   그래서 담기 전에 글자마다의 자리를 재어 두고, 담은 뒤에 같은 자리로 맞춘다. 단위처럼 작게 적은 것(small)은 움직이지 않는다 */
function digits(el) {
  if (!on() || !el) return;
  const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), texts = [], r = document.createRange();
  for (let n; (n = walk.nextNode());) if (/\d/.test(n.data) && !n.parentElement.closest("small")) texts.push(n);
  if (!texts.length) return;
  const runs = texts.map(text => ({ text, box: document.createElement("span"), chars: [...text.data].map((c, i) => { r.setStart(text, i); r.setEnd(text, i + 1); return { c, was: r.getBoundingClientRect() }; }) }));
  for (const { box, chars } of runs) {
    let word = null;  // 숫자를 하나씩 상자에 담으면 그 사이에서도 줄이 바뀐다. 올라오는 동안에도 「23만 원」이 갈라지지 않게 띄어 쓴 데까지 묶는다
    for (const q of chars) {
      if (q.c === " ") { box.append(q.c); word = null; continue; }
      if (!word) { word = document.createElement("span"); word.style.whiteSpace = "nowrap"; box.append(word); }
      q.el = document.createElement("span");
      q.el.textContent = q.c;
      if (/\d/.test(q.c)) q.el.style.display = "inline-block";
      word.append(q.el);
    }
  }
  for (const { text, box } of runs) text.replaceWith(box);
  for (const { chars } of runs) for (const q of chars) if (q.el) q.now = q.el.getBoundingClientRect();
  const level = (a, b) => Math.abs(a.top + a.bottom - b.top - b.bottom) < a.height;  // 같은 줄인가. 숫자의 상자와 쉼표의 상자는 높이가 달라 가운데로 견준다
  let i = 0, last = null;
  for (const { chars } of runs) {
    let p = null;
    for (const q of chars) {
      if (!q.el) continue;
      if (p && level(p.was, q.was) && level(p.now, q.now)) q.el.style.marginLeft = `${(q.was.left - p.was.left) - (q.now.left - p.now.left)}px`;
      p = q;
    }
    for (const q of chars) if (q.el && /\d/.test(q.c)) last = go(q.el, [{ transform: "translateY(100%)", clipPath: "inset(0 0 100% 0)" }, { transform: "none", clipPath: "inset(0)" }], 520, 60 + 45 * Math.min(i++, 9));
  }
  const back = () => { for (const { text, box } of runs) box.replaceWith(text); };
  last.finished.then(back, back);
}

/* 새로 나온 것이 차례로 올라온다. x를 주면 옆에서 들어온다(탭을 넘긴 쪽) */
const enter = (els, x = 0) => seen([...els], (el, i) => {
  go(el, [{ opacity: 0, transform: x ? `translateX(${x}px)` : "translateY(18px)" }, { opacity: 1, transform: "none" }], 460, Math.min(i * 55, 385));
  el.querySelectorAll(":scope > .v, :scope > .n").forEach(digits);
});

/* 그래프 하나. 선은 흐르는 쪽으로 그어지고(.flow), 막대는 0에서 자라고(.bar), 점은 튀어나온다(.pop) */
const play = box => seen([box], () => {
  const bars = box.querySelectorAll(".bar"), pops = box.querySelectorAll(".pop"), flow = box.querySelector(".flow");
  box.querySelectorAll(".flow").forEach(p => go(p, [{ clipPath: "inset(-8px 100% -8px -8px)" }, { clipPath: "inset(-8px -8px -8px -8px)" }], 1000, 80, "cubic-bezier(.45, .05, .25, 1)"));
  box.querySelectorAll(".area").forEach(p => go(p, [{ opacity: 0 }, { opacity: getComputedStyle(p).opacity }], 600, 700));
  bars.forEach((b, i) => go(b, [{ transform: "scaleX(0)" }, { transform: "none" }], 620, 60 + Math.min(i * 45, 540)));
  box.querySelectorAll(".val").forEach((t, i) => go(t, [{ opacity: 0 }, { opacity: 1 }], 260, 380 + Math.min(i * 45, 540)));
  pops.forEach((p, i) => go(p, [{ transform: "scale(0)" }, { transform: "scale(1.35)", offset: .6 }, { transform: "none" }], 360, (flow ? 850 : 60) + Math.min(i * 14, 560)));
});

/* el이 from이 있던 자리에서 제자리로 옮겨 온다. 다른 글 위를 지나는 동안에도 읽히게 바탕색을 깔았다가 걷는다 */
function fly(el, from) {
  if (!on()) return;
  const css = getComputedStyle(document.documentElement), paper = css.getPropertyValue("--bg"), sheet = { color: css.getPropertyValue("--ink"), backgroundColor: paper, boxShadow: `0 0 0 6px ${paper}` };
  const a = from.getBoundingClientRect(), b = el.getBoundingClientRect();
  go(el, [{ transform: `translate(${a.left - b.left}px, ${a.top - b.top + (a.height - b.height) / 2}px)`, ...sheet }, { ...sheet, offset: .5 }, { transform: "none" }], 560);
}
/* 위에 새것이 끼어 밀려난 것들이, 있던 자리에서 미끄러져 내려온다 */
const push = (els, dy) => { if (on()) for (const el of els) go(el, [{ transform: `translateY(${-dy}px)` }, { transform: "none" }], 460); };
/* f가 자리를 바꿔 놓은 것들이, 한순간에 튀지 않고 있던 높이에서 미끄러져 온다 */
function glide(els, f) {
  const was = on() && [...els].map(e => e.offsetTop);
  f();
  if (was) [...els].forEach((e, i) => { if (e.offsetTop !== was[i]) push([e], e.offsetTop - was[i]); });
}

return { on, seen, enter, digits, play, fly, push, glide, scroll: () => on() ? "smooth" : "auto" };
})();
