"""질문 100개의 답을 사이트와 같은 계산으로 낸다.

    python tests/ai_try/say_all.py rules <나온 것.json>                  # 지금 규칙에 질문 그대로
    python tests/ai_try/say_all.py <번역한 것.json> <나온 것.json>       # 모델이 번역한 질문으로
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import say  # noqa: E402

ITEMS = json.loads((Path(__file__).parent / "items.json").read_text(encoding="utf-8"))["문항"]


def one(q):
    try:
        r = say.say(q)
        return {"물음": q, "됨": bool(r.get("됨")), "답": r.get("답", "")}
    except Exception as err:  # noqa: BLE001 — 하나가 멈춰도 나머지는 잰다
        return {"물음": q, "됨": False, "답": f"[오류] {type(err).__name__} {err}"}


if __name__ == "__main__":
    say.web.start(*(say.get(p) for p in ("ask/pack.json", "dashboard/nation.json", "dashboard/market.json", "ask/places.json")))
    made = None if sys.argv[1] == "rules" else {(r["번호"], r["차례"]): r for r in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["번역"]}
    out = []
    for it in ITEMS:
        for n, q in enumerate(it["질문"]):
            row = {"번호": it["번호"], "차례": n, "질문": q}
            if made is None:
                row["답들"] = [one(q)]
            else:
                t = made[it["번호"], n].get("나온 것")
                row |= {"번역": t, "답들": [one(x) for x in t["질문들"][:3]] if t and t["할 일"] == "번역" else []}
            out.append(row)
    Path(sys.argv[2]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(len(out), "번 물음, 됨", sum(any(a["됨"] for a in r["답들"]) for r in out))
