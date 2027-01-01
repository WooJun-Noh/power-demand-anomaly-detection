"""공개된 자료를 받아, 질문 화면과 같은 순서(web.start → ask → give → again)로 답을 찍어 본다. 브라우저가 막힌 곳에서 walk.cjs 대신 쓴다.

    python tests/say.py <질문 파일(한 줄에 하나)>
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analyst.ask import web  # noqa: E402

RAW = "https://raw.githubusercontent.com/WooJun-Noh/power-demand-anomaly-detection/"
GOT = {}


def get(path):
    if path.startswith("analyst/"):  # 저장소에 있는 옛 자료
        return (Path(__file__).resolve().parents[1] / path).read_text(encoding="utf-8")
    if path not in GOT:
        branch = "data/" if path.startswith(("ask/", "dashboard/")) else "now/"  # site/worker.js와 같은 규칙
        try:
            GOT[path] = urllib.request.urlopen(RAW + branch + urllib.request.quote(path), timeout=60).read().decode()
        except urllib.error.URLError as err:
            print(f"[못 받음] {path} {err}")
            GOT[path] = ""
    return GOT[path]


def say(q, before=""):  # before: 바로 앞에 물은 것
    r = json.loads(web.ask(q, "", before))
    for _ in range(12):
        if "받을 것" not in r:
            break
        for p in [r["받을 것"], *(r.get("함께") or [])]:
            web.give(p, get(p))
        r = json.loads(web.again(q, "", before))
    return r


if __name__ == "__main__":
    web.start(*(get(p) for p in ("ask/pack.json", "dashboard/nation.json", "dashboard/market.json", "ask/places.json")))
    for n, q in enumerate(filter(None, map(str.strip, Path(sys.argv[1]).read_text(encoding="utf-8").splitlines())), 1):
        r = say(q)
        print(f"\n### {n}. {q}\n{'' if r.get('됨') else '[못 함] '}{r.get('답', r)}")
