"use strict";
/* 「매일 보고」와 「요금 진단」의 표를 휴대폰에 맞춘다. 모양은 base.css의 「좁은 화면의 표」에 있다.
   class="opt"인 칸은 좁은 화면에서 감추고 「모든 칸 보기」로 펼친다. class="stack"인 표는 한 줄을 두 줄로 접는다. */
const Tables = {
  fit() {
    document.querySelectorAll(".scroll").forEach(s => {
      const t = s.querySelector("table");
      if (!t) return;
      let foot = s.nextElementSibling;
      if (!foot || !foot.classList.contains("foot")) {
        s.insertAdjacentHTML("afterend", '<div class="foot"><span class="note">표를 옆으로 밀면 더 보입니다.</span><button type="button" class="cols"></button></div>');
        foot = s.nextElementSibling;
        foot.lastElementChild.addEventListener("click", () => { t.classList.toggle("all"); Tables.fit(); });
      }
      foot.classList.toggle("has", !!t.querySelector(".opt"));
      foot.lastElementChild.textContent = t.classList.contains("all") ? "간단히 보기" : "모든 칸 보기";
      s.classList.toggle("wide", s.scrollWidth > s.clientWidth + 1);
    });
  },
  /* 판정 도구가 쓰는 「5.1표준편차 높음」을 풀어 쓴다 */
  why: s => s.replace(/같은 요일·같은 시각보다 ([\d.]+)표준편차 (높음|낮음)/g, "같은 요일·같은 시각보다 $2. 평소 오르내리는 폭의 $1배만큼 벗어남").replace(" · 공휴일 아님", ", 공휴일 아님").replace("기독탄신일", "크리스마스"),
};
addEventListener("resize", () => Tables.fit());
