"""시험 기간의 한 주(2025-12-01 ~ 12-07)에 실제 수요 · 모델 · 지난주 같은 시각을 겹쳐 그린다.

    python part4_forecast/train.py --out 폴더
    python part4_forecast/plot_week.py 폴더/forecast_test.csv
"""

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams["font.family"] = "NanumGothic"
INK, SUB = "#191919", "#666666"

p = pd.read_csv(sys.argv[1], index_col="시각", parse_dates=True).loc["2025-12-01":"2025-12-07"] / 1000
fig, ax = plt.subplots(figsize=(7.5, 4.8), dpi=200)
ax.plot(p.index, p["지난주 같은 시각"], color="#f47230", lw=1.6, ls=(0, (4, 2)), label="단순 기준(지난주 같은 시각)")
ax.plot(p.index, p["모델"], color="#257de0", lw=2, label="학습시킨 모델")
ax.plot(p.index, p["실제"], color=INK, lw=2, label="실제 수요")
ax.set_title("2025년 12월 첫 주: 실제 수요와 두 가지 예측", loc="left", color=INK, fontsize=14, pad=38)
ax.legend(loc="lower left", bbox_to_anchor=(-0.01, 1.0), ncol=3, frameon=False, fontsize=10, labelcolor=INK,
          handlelength=1.8, columnspacing=1.2)
ax.set_ylabel("천 MW", color=SUB)
ax.set_xlim(p.index[0], p.index[-1])
ax.xaxis.set_major_locator(mdates.DayLocator())
ax.set_xticks(pd.date_range("2025-12-01", periods=7) + pd.Timedelta(hours=12),
              [f"{d.day}일({'월화수목금토일'[d.dayofweek]})" for d in pd.date_range("2025-12-01", periods=7)])
ax.grid(axis="y", color="#e6e6e6", lw=0.8)
ax.tick_params(colors=SUB, length=0)
for s in ("top", "right", "left"):
    ax.spines[s].set_visible(False)
ax.spines["bottom"].set_color("#cccccc")
out = Path(__file__).resolve().parents[1] / "figures" / "05_forecast_week.png"
fig.savefig(out, bbox_inches="tight", facecolor="white")
print(out)
