"""data 브랜치에 쌓인 자료를 질문 화면(site/ask.html)이 받을 작은 파일 하나로 줄인다. 수집 실행마다 새로 쓴다.

    python -m analyst.ask.pack --collected store --out store/ask/pack.json
"""

import argparse
import json
from pathlib import Path

from ..sources.base import now_kst
from . import past
from .data import load_collected, pack


def main(argv=None):
    p = argparse.ArgumentParser(description="질문 화면용 자료 묶기")
    p.add_argument("--collected", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    out = {"만든 시각": f"{now_kst():%Y-%m-%d %H:%M}"} | pack(data := load_collected(a.collected))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    past.write_years(data.spots, a.out.parent)
    past.write_air(a.collected, a.out.parent)
    a.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"질문 화면 자료: {a.out} ({a.out.stat().st_size / 1024:.0f}KB)")


if __name__ == "__main__":
    main()
