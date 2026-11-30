"""진단 화면(site/index.html)이 명령줄 detect.py와 같은 결과를 내는지 본다.

화면은 Pyodide 안에서 PY_RUN(파이썬 코드 문자열)을 돌린다. 이 스크립트는 그 문자열을 index.html에서 그대로
꺼내 CPython에서 돌리고, 같은 파일을 명령줄 detect.py로 돌린 결과와 방법 A · W 각각 견준다.
- 분류별 시간 수 · 구간 수
- 구간별 CSV · 시간별 CSV(내려받기 파일과 같은 내용)가 글자 단위로 같은지

    python check_site.py kpx2025.csv     # 데이터는 저장소에 넣지 않는다(1편 README 참고)

브라우저(Pyodide)의 pandas · holidays 판과 이 컴퓨터의 판이 다를 수 있으므로, 이것은 화면 코드의 계산이
명령줄과 같은지까지만 본다. 화면에서 직접 돌린 값은 part3_tool/README.md에 따로 적었다.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
COUNT_KEYS = ["이상", "공휴일(정상)", "판정 불가", "정상"]


def main() -> None:
    csv = Path(sys.argv[1]).resolve()
    country = sys.argv[2] if len(sys.argv) > 2 else "KR"
    html = (HERE.parent / "site" / "index.html").read_text(encoding="utf-8")
    code = re.search(r"const PY_RUN = `(.*?)`;", html, re.S).group(1)
    sys.path.insert(0, str(HERE))
    g: dict = {}
    exec(code, g)

    same_all = True
    with tempfile.TemporaryDirectory() as tmp:
        for m in ["A", "W"]:
            f = Path(tmp) / f"input_{m}.csv"
            shutil.copy(csv, f)
            args = [sys.executable, str(HERE / "detect.py"), str(f), "--country", country]
            if m == "W":
                args += ["--method", "W"]
            cli = subprocess.run(args, capture_output=True, text=True, check=True).stdout
            r = json.loads(g["run"](str(csv), country, None, None, m))
            seg_cli = (Path(tmp) / f"input_{m}_구간별.csv").read_text(encoding="utf-8-sig")
            hour_cli = (Path(tmp) / f"input_{m}_시간별.csv").read_text(encoding="utf-8-sig")
            cnt_cli = {k: int(v) for k, v in re.findall(r"^(이상|공휴일\(정상\)|판정 불가|정상)\s+(\d+)$", cli, re.M)}
            cnt_site = {k: r["counts"][k] for k in COUNT_KEYS}
            same = (cnt_site == cnt_cli, r["segs_csv"] == seg_cli, r["hours_csv"] == hour_cli)
            same_all &= all(same)
            print(f"방법 {m}")
            print("  화면  ", " · ".join(f"{k} {cnt_site[k]}" for k in COUNT_KEYS),
                  f"· 구간 이상 {r['nseg']['이상']} · 공휴일 {r['nseg']['공휴일(정상)']}")
            print("  명령줄", " · ".join(f"{k} {cnt_cli.get(k, 0)}" for k in COUNT_KEYS),
                  "·", re.search(r"구간 \d+개.*", cli).group(0))
            print(f"  시간 수 같음 {same[0]} · 구간별 CSV 같음 {same[1]} · 시간별 CSV 같음 {same[2]}")
    print("\n모두 같음" if same_all else "\n다른 곳이 있음")
    sys.exit(0 if same_all else 1)


if __name__ == "__main__":
    main()
