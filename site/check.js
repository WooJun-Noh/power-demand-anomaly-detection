"use strict";
/* 답이 질문에 맞는지 AI(Claude)에게 확인받는다. 설정의 「AI가 답 확인」을 켠 사람이 직접 적은 질문만 보낸다(우준 결정 2027-01-01).
   셈은 지금처럼 이 브라우저 안의 프로그램이 한다. AI는 「보임 · 바꿔 묻기 · 답 못 함」을 정할 뿐이고, 바꿔 물으라고 하면 그 질문으로 다시 셈해 또 확인받는다(세 번까지).
   AI가 10초 안에 답하지 않거나 서버가 꺼졌거나 오늘 쓸 양이 다 찼으면 프로그램의 답을 「AI가 확인하지 않은 답」이라고 밝히고 보인다. 서버는 checker/worker.js */
const Check = (() => {
  const WHERE = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/data/ask/check.json";  // 서버의 주소. 비어 있으면 AI를 권하지도 부르지도 않는다
  const WAIT = 10000, TURNS = 3, KEEP = "siriusnautCheck";
  const day = () => new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Seoul" }).format(new Date());
  let where = null;
  const server = () => where = where || fetch(WHERE, { cache: "no-cache" }).then(r => r.ok ? r.json() : {}).then(d => d["주소"] || "")
    .then(u => u && App.own ? fetch(u, { credentials: "omit", referrerPolicy: "no-referrer" }).then(r => r.ok ? u : "") : u)  // 설치한 앱에서는 서버에 닿는지부터 본다
    .catch(() => { where = null; return ""; });

  /* 내 동네로 답한 것이면 그 이름을 가린다. 질문에 직접 적은 이름은 그대로 둔다 */
  function hide(text, r, said) {
    const h = r["동네"] && Prefs.home;
    if (!h) return text;
    const bare = w => w.replace(/[시군구]$/, ""), all = [r["동네"], h.name, h.gu, h.side, ...h.gu.split(" ")].flatMap(w => [w, bare(w)]).filter(w => w.length > 1 && !said.includes(bare(w)));
    return [...new Set(all)].sort((a, b) => b.length - a.length).reduce((t, w) => t.replace(new RegExp(`(?<![가-힣])${w}`, "g"), "내 동네"), text).replace(/내 동네(?: 내 동네)+/g, "내 동네");
  }

  /* 같은 질문을 다시 보이면(다른 화면에 갔다가 돌아왔을 때) 새로 부르지 않고 앞의 것을 쓴다. 이 창을 닫으면 사라진다 */
  const kept = () => { try { return JSON.parse(sessionStorage[KEEP]) || []; } catch { return []; } };
  const keep = (k, v) => { try { sessionStorage[KEEP] = JSON.stringify([...kept().filter(x => x[0] !== k), [k, v]].slice(-20)); } catch { } };

  /* 숫자를 지어낸 글은 보이지 않는다. 질문과 답에 있는 숫자만 쓸 수 있다 */
  const nums = s => (s.match(/\d[\d,.]*/g) || []).map(n => n.replace(/[,.]+$/, "").replace(/,/g, ""));
  function honest(t, said, good) {
    const had = new Set(nums(said));
    return nums(t).every(n => had.has(n)) ? t : good ? "질문에 적으신 조건 가운데 답에 쓰지 못한 것이 있습니다." : "";
  }

  /* first: 프로그램의 첫 답 [답, 시각]. ask(질문): 바꾼 질문의 답을 셈한다. step(글): 기다리는 동안의 말.
     돌려주는 것 { how: "보임" | "답 못 함" | "못 함", got: [{ q, r, when }], say: 알릴 말, why: 확인하지 못한 까닭, turned: got이 바꿔 물은 것인지, apart: 첫 답이 질문과 어긋난다고 보았는지 } */
  async function run(q, before, first, ask, step) {
    const key = [day(), Prefs.get("town"), first[0]["이음"] ? before : "", q].join("\n"), old = (kept().find(x => x[0] === key) || [])[1], turns = [];
    let got = [{ q, r: first[0], when: first[1] }], left = WAIT, apart = false;
    const again = async qs => { const out = []; for (const x of qs) { const [r, when] = await ask(x); out.push({ q: x, r, when }); } return out; };
    if (old) return { ...old, got: old.turned ? await again(old.turned) : got, turned: !!old.turned };
    const to = await server(), stop = why => ({ how: "못 함", got, say: "", why, apart, turned: got[0].q !== q || got.length > 1 });
    if (!to) return stop("AI");
    for (let n = 1; ; n++) {
      turns.push(got.map(({ q: x, r }) => ({ "질문": x, "됨": !!r["됨"], "답": hide(String(r["답"]).replace(/\s+/g, " ").trim(), r, `${before} ${q}`).slice(0, 700) })));
      step("답이 질문에 맞는지 확인하고 있습니다.");
      const at = performance.now(), off = new AbortController(), bell = setTimeout(() => off.abort(), left);
      const t = await fetch(to, { method: "POST", body: JSON.stringify({ "질문": q, "앞": before, "차례": turns }), credentials: "omit", referrerPolicy: "no-referrer", signal: off.signal })
        .then(async r => r.ok || r.status === 429 ? r.json() : {}).catch(() => ({}));
      clearTimeout(bell);
      left -= performance.now() - at;
      if (!t["정함"]) return stop(t["왜"] || "AI");
      if (t["정함"] === "바꿔 묻기" && n < TURNS) {
        apart = true;
        const next = [...new Set(t["질문들"].map(x => x.replace(/(?:\()?(?:우리|내) 동네(?:\))?(?:의|는|은)?\s*/g, "").trim()))].filter(Boolean);  // 동네는 프로그램이 설정에서 넣는다
        if (!next.length || left < 500) return stop("AI");
        step("질문을 바꿔 다시 계산하고 있습니다.");
        got = await again(next);
        continue;
      }
      const how = t["정함"] === "보임" && got.some(g => g.r["됨"]) ? "보임" : "답 못 함";
      const end = { how, say: honest(t["알릴 말"] || "", [q, before, ...turns.flat().flatMap(x => [x["질문"], x["답"]])].join(" "), how === "보임"), why: "" };
      keep(key, { ...end, turned: n > 1 ? got.map(g => g.q) : null });
      return { ...end, got, turned: n > 1 };
    }
  }
  return { server, run };
})();
