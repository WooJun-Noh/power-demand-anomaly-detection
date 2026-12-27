"""모인 질문(wrangler d1 execute --json의 출력)을 고칠 목록으로 바꾼다. 같은 질문은 한 줄로 묶고 많이 온 것부터 적는다.

python -m asked.listing <받은 JSON> <쓸 CSV>
이 실행의 기록은 누구나 보므로 질문은 찍지 않고 개수만 찍는다.
"""
import csv
import json
import re
import sys


def rows(got):
    """[{results: [{day, q}]}] → [질문, 온 횟수, 처음 온 날, 마지막에 온 날]. 띄어쓰기와 물음표만 다르면 같은 질문이다."""
    same = {}
    for r in got[0]["results"]:
        same.setdefault(re.sub(r"[\s?!.~]", "", r["q"]) or r["q"], []).append((r["day"], r["q"]))
    out = [[max(v)[1], len(v), min(v)[0], max(v)[0]] for v in same.values()]
    return sorted(sorted(out, key=lambda r: r[3], reverse=True), key=lambda r: -r[1])


def main(src, dst):
    with open(src, encoding="utf-8") as f:
        out = rows(json.load(f))
    with open(dst, "w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerows([["질문", "횟수", "처음", "마지막"], *out])
    print(f"서로 다른 질문 {len(out)}개")


if __name__ == "__main__":
    main(*sys.argv[1:])
