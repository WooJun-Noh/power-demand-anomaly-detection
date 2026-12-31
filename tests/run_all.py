"""시험 파일을 저마다 다른 프로세스로 나눠 한꺼번에 돌린다. 하나라도 틀리거나 시험이 없는 파일이 있으면 1로 끝난다.

한 프로세스로 이어 돌리면 9분이 넘게 걸린다. 셈 라이브러리가 저마다 코어를 모두 쓰려고 다투지 않게 스레드는 하나로 둔다.

    python tests/run_all.py            # 전부
    python tests/run_all.py price sun  # 이름에 이 말이 든 것만
"""

import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ONE = {k: "1" for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}


def run(path):
    start = time.time()
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", str(HERE), "-p", path.name], cwd=HERE.parent, env=ONE | os.environ, capture_output=True, text=True, encoding="utf-8", errors="replace")
    count = re.search(r"^Ran (\d+) tests? in", p.stderr, re.M)
    n = int(count[1]) if count else 0
    return path.stem, p.returncode == 0 and n > 0, n, time.time() - start, p.stdout + p.stderr


def main(words):
    files = sorted((p for p in HERE.glob("test_*.py") if not words or any(w in p.stem for w in words)), key=lambda p: -p.stat().st_size)  # 큰 것부터
    with ThreadPoolExecutor(os.cpu_count()) as pool:
        got = list(pool.map(run, files))
    bad = [g for g in got if not g[1]]
    for name, _, _, _, text in bad:
        print(f"\n{'=' * 20} {name}\n{text}")
    print("오래 걸린 것:", ", ".join(f"{name} {sec:.0f}초" for name, _, _, sec, _ in sorted(got, key=lambda g: -g[3])[:8]))
    print(f"파일 {len(got)}개, 시험 {sum(g[2] for g in got)}개. " + (f"틀린 파일 {len(bad)}개: {', '.join(g[0] for g in bad)}" if bad else "모두 통과"))
    return 1 if bad or not got else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
