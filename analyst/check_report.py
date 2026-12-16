"""어제 보고서(그날까지의 자료만)와 detect.py 1년 전체 실행(앞뒤 4주)의 판정을 견준다.

    python -m analyst.check_report 수요.csv

매일 아침 돌리는 보고서는 미래 자료가 없어 기준선을 앞 4주로만 만든다.
1편 데이터(2025년)에서 그 차이가 얼마나 되는지 시간 단위로 센다.
"""

import sys

import pandas as pd

from .analyses import anomaly


def main(path):
    x = anomaly.load_year_csv(path)
    full = anomaly.detect.classify(x)["분류"]
    days = pd.date_range(x.index.min().normalize(), x.index.max().normalize(), freq="D")
    past = pd.concat([anomaly.judge_day(x, d)["분류"] for d in days])
    t = pd.crosstab(full.rename("1년 전체(앞뒤 4주)"), past.rename("어제 보고서(앞 4주)"))
    print(t.to_string())
    both = full.isin(["이상"]) & past.isin(["이상"])
    print(f"\n「이상」 — 1년 전체 {int((full == '이상').sum())}시간 · 어제 보고서 {int((past == '이상').sum())}시간 · "
          f"둘 다 {int(both.sum())}시간")


if __name__ == "__main__":
    main(sys.argv[1])
