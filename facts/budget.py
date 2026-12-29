"""지방재정365에서 받은 시도 · 시군구의 예산을 analyst/history/budget.json으로 줄인다.

    python -m facts.budget 받은파일.json

지방재정365(www.lofin365.go.kr)는 나라 밖에서 들어오는 연결을 막아 GitHub Actions에서는 받을 수 없다(12/29에 실행기 여섯 가지로 확인). 그래서 국내 컴퓨터의 브라우저로 받는다.
그해 본예산은 봄에 올라오므로 한 해에 한 번이면 된다. 받는 법은 facts/budget.js 맨 위에 있다. 이용 조건은 출처를 밝히면 누구나 영리 목적으로도 쓸 수 있다는 것이다.
"""

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "analyst" / "history" / "budget.json"


def shrink(raw):
    """{"해", "칸"(분야), "분야 해", "곳": {「인천 부평구」 · 「인천」(시청): [총(백만 원, 해마다), 재정자립도(%, 해마다), 옛 방식 자립도, 축제(백만 원, 해마다), {해: 분야마다}, 채무 비율(%), 채무(백만 원), 자주도(%), 한 사람(천 원), 인구]}}"""
    out, last = {}, len(next(iter(raw["곳"].values()))["총"])
    years = list(range(2026 - last + 1, 2027)) if "해" not in raw else raw["해"]
    for v in raw["곳"].values():
        name = v["이름"].removeprefix(v["시도"])
        key = v["시도"] if name == "본청" else f"{v['시도']} {name}"
        if any(len(v[k]) != len(years) or None in v[k] for k in ("총", "자립", "축제")):
            raise ValueError(f"{key}: 빈 해가 있음")
        for y, f in v["분야"].items():
            if abs(sum(f) - v["총"][years.index(int(y))]) > len(f):
                raise ValueError(f"{key} {y}: 분야의 합이 총액과 다름")
        out[key] = [v["총"], [round(x, 1) for x in v["자립"]], round(v["자립옛"][-1], 1), v["축제"], v["분야"], *v["채무"], v["자주"], v["인당"], v["인구"]]
    if len(out) != 243:
        raise ValueError(f"243곳이 아님: {len(out)}")
    return {"출처": "지방재정365", "해": years, "칸": [k.replace("ㆍ", "·") for k in raw["칸"]], "곳": out}


if __name__ == "__main__":
    got = shrink(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    OUT.write_text(json.dumps(got, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(OUT, OUT.stat().st_size, got["곳"]["인천 부평구"])
