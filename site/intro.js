"use strict";
/* 사이트를 열 때마다 보이는 첫 장면. 늘 3.6초쯤이다. 영상 파일 없이 logo.svg의 조각을 움직인다.
   낫표가 열리고 그 사이에 질문이 적히면, 글이 별 하나로 모이고 낫표가 닫혀 표지가 된다. 이름이 이어진 뒤 머리의 로고 자리로 옮겨 가고, 어둠은 별 속으로 줄어든다.
   설치한 앱에서는 기기가 먼저 흰 바탕에 표지를 띄운다. 로고가 두 번 나오지 않게, 그 표지에서 어둠이 번지고 낫표가 열리는 것으로 시작한다(html.app). 그 뒤와 전체 길이는 같다.
   덮을지는 index.html의 머리에서 정한다(html.intro). 누르거나 굴리면 바로 넘어가고, 느린 기기에서는 그만둔다 */
(async () => {
  const root = document.documentElement;
  if (!root.classList.contains("intro")) return;
  window.introOn = true;
  const quit = () => root.classList.remove("intro");
  /* 낫표 사이에 적힐 질문. 분야를 먼저 고르고(바로 앞에 나온 분야는 빼고) 그 안에서 하나를 고른다.
     모두 첫 화면의 예시 질문(answer.js의 ASKS)이라 넣으면 바로 답이 나온다. 휴대폰에서 글자가 작아지지 않게 13자까지만 쓴다(tests/test_ask_page.py) */
  const WORDS = [
    ["내일 전기 얼마나 쓸까?", "어제 원자력 비중은?", "인천에 전기차 몇 대야?"],
    ["인천 집값 요즘 어때?", "서울 원룸 월세 얼마야?", "인천 전세 얼마야?"],
    ["코스피 요즘 어때?", "오늘 환율 얼마야?", "기준금리 얼마야?", "라면값 많이 올랐나?"],
    ["내일 비 와?", "주말에 비 와?", "내일 해 몇 시에 떠?", "지금 미세먼지 어때?"],
    ["송도는 어떤 동네야?", "부평구 예산 얼마야?"],
    ["지금 홍대 붐벼?", "강남역은 언제 한산해?", "송도에 빈 충전기 있어?"],
  ];
  const any = a => a[Math.floor(Math.random() * a.length)], READ = 1180, OUT = 2350, END = 3150;
  let last = -1;
  try { last = +(localStorage.siriusnautWord ?? -1); } catch { }
  const field = any(WORDS.map((_, i) => i).filter(i => i !== last)), TEXT = any(WORDS[field]);
  try { localStorage.siriusnautWord = field; } catch { }
  const late = ms => new Promise((_, no) => setTimeout(() => no(new Error("늦음")), ms));
  let logo;
  try {
    const face = document.fonts.load(`600 40px "Sirius Sans"`, TEXT).catch(() => { });
    logo = await Promise.race([window.introLogo || Promise.reject(new Error("없음")), late(1500)]);
    await Promise.race([face, late(700)]).catch(() => { });
  } catch { return quit(); }
  const show = () => {
    const home = document.querySelector(".home i"), at = home.getBoundingClientRect();
    if (!at.width || scrollY > 0) return quit();
    const svg = new DOMParser().parseFromString(logo, "image/svg+xml").documentElement, [vx, vy, vw, vh] = svg.getAttribute("viewBox").split(" ").map(Number);
    const [, tx, ty, k] = /translate\(([-\d.]+) ([-\d.]+)\) scale\(([\d.]+)\)/.exec(svg.querySelector("g").getAttribute("transform")).map(Number);
    const W = innerWidth, H = innerHeight, w = Math.min(W * .78, 640), u = w / vw, h = vh * u, unit = k * u;  // unit: 줄이지 않은 표지에서 한 칸(64칸 가운데)의 픽셀
    const sx = (tx + 32 * k - vx) * u, sy = (ty + 32 * k - vy) * u;  // 로고 안에서 별의 자리
    const make = (tag, cls, parent) => { const e = document.createElement(tag); e.className = cls; e.setAttribute("aria-hidden", "true"); parent.append(e); return e; };
    const lit = make("div", "intro-lit", document.body), dark = make("div", "intro-dark", document.body);  // 어둠이 줄어든 바깥에서는 글자색 로고(lit)가 보인다
    const logos = [lit, dark].map(box => { const s = document.importNode(svg, true); s.style.cssText = `position:absolute;left:0;top:0;width:${w}px;height:${h}px;transform-origin:0 0;overflow:visible`; box.append(s); return s; });
    const words = make("div", "intro-words", dark), chars = [...TEXT].map(c => { const s = document.createElement("span"); s.textContent = c === " " ? "\u00a0" : c; words.append(s); return s; });
    const skip = make("p", "intro-skip", dark);
    skip.textContent = "누르면 넘어갑니다";
    const app = root.classList.contains("app"), seal = logos[0].cloneNode(true);
    if (app) { lit.style.background = "#fff"; lit.style.color = "#141414"; seal.lastElementChild.remove(); logos[0].replaceWith(seal); }  // 어둠이 번지기 전에 보이는, 이름 없는 표지
    const S = logos[1], [open, close] = S.querySelectorAll("g:first-of-type > path"), star = S.querySelector("circle"), name = [...S.querySelectorAll("g:last-of-type > path")];
    /* 질문이 화면 폭에 들어가는 크기. 글자는 표지의 27칸 높이다 */
    words.style.fontSize = "100px";
    const em = words.offsetWidth / 100, size = Math.min(W * .84 / (em * 27 + 84), H * .34 / 64, 4.4), zoom = size / unit;
    words.style.fontSize = `${27 * size}px`;
    const box = words.offsetWidth, place = chars.map(c => c.offsetLeft + c.offsetWidth / 2 - box / 2), edge = chars.map(c => c.offsetLeft + c.offsetWidth);
    const top = H / 2 - words.offsetHeight / 2;
    const part = (t, a, b) => Math.min(1, Math.max(0, (t - a) / (b - a))), io = p => p < .5 ? 4 * p ** 3 : 1 - (2 - 2 * p) ** 3 / 2, eo = p => 1 - (1 - p) ** 3, hop = p => 1 + 2.2 * (p - 1) ** 3 + 1.2 * (p - 1) ** 2;
    const SEAL = 96 / (54.5 * unit), DARK = 420, START = app ? 460 : 300, EACH = Math.min(92, (1036 - START) / chars.length), len = open.getTotalLength();
    const paint = t => {
      // 1. 낫표가 그어지고, 글자가 적히는 만큼 벌어진다
      const born = app ? 1 : 0, wake = app ? part(t, 280, 520) : part(t, 60, 420);
      if (app && t >= DARK && seal.isConnected) { seal.replaceWith(logos[0]); lit.style.background = lit.style.color = ""; if (bar) bar.content = "#000000"; }
      if (bar && t >= OUT + 300 && bar.content !== paper) bar.content = paper;
      for (const q of born ? [] : [open, close]) { q.style.strokeDasharray = `${len * eo(part(t, 60, 420))} 999`; q.style.visibility = t > 60 ? "" : "hidden"; }
      const gone = io(part(t, READ, 1620));
      let wide = 0;
      chars.forEach((c, i) => {
        const e = eo(part(t, START + i * EACH, START + i * EACH + 190));
        wide += (edge[i] - (i ? edge[i - 1] : 0)) * e;
        // 2. 글자가 별의 자리로 모인다
        c.style.opacity = e * (1 - part(gone, .55, .95));
        c.style.transform = `translate(${-place[i] * gone}px, ${(1 - e) * 14}px) scale(${1 - .82 * gone})`;
      });
      words.style.transform = `translate(${W / 2 - wide / 2}px, ${top}px)`;  // 적힌 만큼을 늘 가운데에 둔다
      const gap = Math.max(0, wide / 2 / size - 1) * (1 - io(part(t, 1230, 1700))), lift = 5 * (1 - io(part(t, 1230, 1700))) * eo(wake);
      open.style.transform = `translate(${-gap}px, ${-lift}px)`; close.style.transform = `translate(${gap}px, ${lift}px)`;
      star.setAttribute("r", Math.max(born * 7.2 * (1 - io(part(t, 280, 480))), 7.2 * hop(part(t, 1430, 1760)), 0));
      // 3. 표지가 물러나고 이름이 이어진다
      const m = io(part(t, 1640, 2080));
      name.forEach((z, i) => { const e = eo(part(t, 1760 + i * 28, 2040 + i * 28)); z.style.opacity = e; z.style.transform = `translateX(${(1 - e) * -160}px)`; });
      // 4. 머리의 로고 자리로 옮겨 간다
      const g = io(part(t, OUT, OUT + 620)), z0 = app ? SEAL + (zoom - SEAL) * io(part(t, 240, 560)) : zoom, z1 = z0 + (1 - z0) * m, X = (W / 2 - sx * z1) * (1 - m) + (W - w) / 2 * m, Y = (H / 2 - sy * z1) * (1 - m) + (H - h) / 2 * m;
      const z = z1 + (at.width / w - z1) * g, x = X + (at.left - X) * g, y = Y + (at.top - Y) * g;
      for (const s of [...logos, seal]) s.style.transform = `translate(${x}px, ${y}px) scale(${z})`;
      dark.style.clipPath = t < OUT ? app && t < DARK ? `circle(${Math.hypot(W, H) * .55 * eo(part(t, 120, DARK)) ** 2}px at ${W / 2}px ${H / 2}px)` : "" : `circle(${Math.hypot(W, H) * (1 - io(part(t, OUT + 40, OUT + 780)))}px at ${x + sx * z}px ${y + sy * z}px)`;
      lit.style.visibility = t < OUT && !(app && t < DARK) ? "hidden" : "";
      skip.style.opacity = t > 700 && t < OUT ? 1 : 0;
    };
    const bar = app && document.querySelector("meta[name=theme-color]"), paper = bar && bar.content;  // 앱의 위쪽 띠도 어둠을 따라간다
    let t = 0, hold = 450, before = 0, n = 0, slow = 0;
    const jump = () => { t = Math.max(t, OUT); }, events = ["pointerdown", "wheel", "keydown", "touchmove"];
    const end = () => { for (const e of events) removeEventListener(e, jump); dark.remove(); lit.remove(); if (bar) bar.content = paper; home.style.visibility = ""; removeEventListener("resize", turn); t = Infinity; };
    for (const e of events) addEventListener(e, jump, { passive: true });
    const turn = () => {  // 크기가 달라지면 자리가 어긋나 그만둔다. 앱은 켜지면서 화면의 크기가 한 번 더 정해지기도 해서, 아직 표지만 보이는 때면 새 크기로 다시 시작한다
      if (innerWidth === W && innerHeight === H) return;
      const fresh = app && t < 120;
      end();
      if (fresh) show();
    };
    addEventListener("resize", turn);
    home.style.visibility = "hidden";
    paint(0);
    quit();
    const tick = now => {
      if (t === Infinity) return;
      const d = before ? now - before : 16;
      before = now;
      if (++n > 3 && n < 14 && d > 90) slow++;
      if (t === READ && hold > 0) hold -= d;  // 다 적힌 질문을 읽을 틈
      else t = t < READ ? Math.min(READ, t + Math.min(d, 50)) : t + Math.min(d, 50);
      if (slow > 4 || t >= END) return end();
      paint(t);
      requestAnimationFrame(tick);
    };
    if (/[?&]intro=(\d+)/.test(location.search)) return paint(+RegExp.$1);  // 한 장면만 멈춰 보기(시험할 때)
    requestAnimationFrame(tick);
  };
  show();
})();
