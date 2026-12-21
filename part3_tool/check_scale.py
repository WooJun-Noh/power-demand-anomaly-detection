"""z의 분모를 시각마다 따로 내면 어떻게 달라지나 — 전체 표준편차(기본) 대 시각별 표준편차.

detect.py 방법 A는 z = 차이 / (전체 기간 차이의 표준편차)다. 그런데 차이의 흔들림은 시각마다 다르다
(새벽은 작고 낮은 크다). 그러면 같은 2.5라도 흔들림이 큰 시각은 더 잘 걸리고 작은 시각은 덜 걸린다.
그래서 같은 시각(0~23시)끼리 낸 표준편차로 나누는 방법(scale="hour")을 따로 만들어 두 가지를 견준다.
기본값은 바꾸지 않는다 — 어느 쪽이 맞는지는 정답 표시가 있는 데이터에서만 말할 수 있다.

1) 1편 데이터(2025년 전국 수요): 정답 표시가 없다. 시각별 표준편차 · 시각별 걸린 시간 · 두 방법이 함께 건 시간만 센다.
2) LEAD 건물 200개(2편과 같이 튜닝용 100 · 검증용 100으로 나눔): 사람이 표시한 이상과 견줘 정밀도 · 재현율 · F1 · 오탐률과,
   표시 구간이 시작한 뒤 처음 걸릴 때까지 걸린 시간(탐지 지연)을 낸다.

    python check_scale.py 한국전력거래소_시간별_전국_전력수요량.csv [--fig ../figures/04_scale_by_hour.png]

LEAD 데이터는 part2_building/data/에 있어야 한다(2편 01 · 04 스크립트를 한 번 돌리면 내려받아진다). 없으면 2)는 건너뛴다.
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import detect
from check_lead import DATA, HOURS, country_of

SCALES = ("global", "hour")
NAME = {"global": "전체 표준편차(기본)", "hour": "시각별 표준편차"}


def national(csv: Path, fig: Path = None) -> None:
    x = detect.to_series(detect.read_any(csv))
    runs = {s: detect.classify(x, "KR", scale=s) for s in SCALES}
    diff = runs["global"]["차이"]
    by_h = diff.groupby(diff.index.hour).std()
    print("[1편 데이터 · 2025년 전국 수요] 정답 표시 없음 — 어느 쪽이 맞는지는 여기서 말하지 않는다")
    print(f"차이의 표준편차: 전체 {diff.std():,.1f}MW · 시각별 {by_h.min():,.1f}MW({by_h.idxmin()}시) ~ "
          f"{by_h.max():,.1f}MW({by_h.idxmax()}시)")
    cnt = {}
    for s, d in runs.items():
        hit = d["분류"] == "이상"
        cnt[s] = hit.groupby(d.index.hour).sum()
        seg = detect.segments(d)
        print(f"  {NAME[s]}: 이상 {int(hit.sum())}시간 · 공휴일(정상) {int((d['분류'] == '공휴일(정상)').sum())}시간 · "
              f"이상 구간 {int((seg['분류'] == '이상').sum()) if len(seg) else 0}개")
    a, b = (runs[s]["분류"] == "이상" for s in SCALES)
    print(f"  둘 다 이상 {int((a & b).sum())}시간 · 전체만 {int((a & ~b).sum())}시간 · 시각별만 {int((~a & b).sum())}시간")
    t = pd.DataFrame({"표준편차(MW)": by_h.round(0).astype(int), "전체로 이상": cnt["global"].astype(int),
                      "시각별로 이상": cnt["hour"].astype(int)})
    t.index.name = "시"
    print(t.to_string())
    if fig:
        draw(by_h, diff.std(), t, fig)


def draw(by_h, overall, t, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager as fm
    for name in ("NanumGothic", "Noto Sans CJK KR", "WenQuanYi Zen Hei", "Malgun Gothic", "AppleGothic"):
        if any(f.name == name for f in fm.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break
    plt.rcParams["axes.unicode_minus"] = False
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.2))
    ax1.bar(by_h.index, by_h.values, color="#9DB4D3")
    ax1.axhline(overall, color="#D64545", lw=1.5, label=f"전체 표준편차 {overall:,.0f}MW")
    ax1.set_xlabel("시각")
    ax1.set_ylabel("차이의 표준편차 (MW)")
    ax1.set_title("시각마다 흔들림이 다르다")
    ax1.legend(frameon=False)
    w = 0.4
    ax2.bar(t.index - w / 2, t["전체로 이상"], w, color="#D64545", label="전체 표준편차(기본)")
    ax2.bar(t.index + w / 2, t["시각별로 이상"], w, color="#3B6FB6", label="시각별 표준편차")
    ax2.set_xlabel("시각")
    ax2.set_ylabel("「이상」 시간 수")
    ax2.set_title("어느 시각에 걸리나 (2025년 · 정답 표시 없음)")
    ax2.legend(frameon=False)
    for ax in (ax1, ax2):
        ax.set_xticks(range(0, 24, 3))
        ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=110)
    print(f"그림: {path}")


def lags(det: pd.Series, lab: pd.Series) -> list:
    """표시 구간마다 시작부터 처음 걸린 시각까지 몇 시간인가(구간 안에서 한 번도 안 걸리면 뺌)."""
    out = []
    grp = (lab != lab.shift()).cumsum()
    for _, g in lab[lab].groupby(grp[lab]):
        hit = det.loc[g.index]
        if hit.any():
            out.append(int(np.argmax(hit.to_numpy())))
    return out


def lead() -> None:
    for name, part in (("튜닝용", slice(None, 100)), ("검증용", slice(100, None))):
        lead_split(name, part)


def lead_split(title: str, part: slice) -> None:
    if not (DATA / "lead1.0-small.csv").exists():
        print("\n[LEAD] part2_building/data/lead1.0-small.csv가 없어 건너뜀")
        return
    d = pd.read_csv(DATA / "lead1.0-small.csv", parse_dates=["timestamp"])
    m = pd.read_csv(DATA / "bdg2_metadata.csv").dropna(subset=["building_id_kaggle"])
    tz = dict(zip(m["building_id_kaggle"].astype(int), m["timezone"]))
    ids = np.sort(d["building_id"].unique())
    test = np.random.default_rng(0).permutation(ids)[part]  # 2편 · check_lead.py와 같은 나눔(앞 100 튜닝 · 뒤 100 검증)
    res = {s: {"tp": 0, "fp": 0, "fn": 0, "tn": 0, "lag": [], "segs": 0} for s in SCALES}
    for b in test:
        g = d[d["building_id"] == b].set_index("timestamp").reindex(HOURS)
        c, sub = country_of(tz[b])
        lab = g["anomaly"].fillna(0).astype(int).eq(1)
        for s in SCALES:
            r = detect.classify(g["meter_reading"], c, sub, scale=s)
            det = r["분류"] == "이상"
            x = res[s]
            x["tp"] += int((det & lab).sum())
            x["fp"] += int((det & ~lab).sum())
            x["fn"] += int((~det & lab).sum())
            x["tn"] += int((~det & ~lab).sum())
            x["lag"] += lags(det, lab)
            x["segs"] += int(((lab != lab.shift()) & lab).sum())
    print(f"\n[LEAD {title} 건물 100개] 사람이 표시한 이상과 견줌(시간 단위)")
    print("방법 | 정탐 | 오탐 | 미탐 | 정밀도 | 재현율 | F1 | 오탐률 | 걸린 표시 구간 | 지연 중앙값(시간)")
    for s in SCALES:
        x = res[s]
        p, r = x["tp"] / (x["tp"] + x["fp"]), x["tp"] / (x["tp"] + x["fn"])
        fpr = x["fp"] / (x["fp"] + x["tn"])
        print(f"{NAME[s]} | {x['tp']:,} | {x['fp']:,} | {x['fn']:,} | {p:.3f} | {r:.3f} | {2 * p * r / (p + r):.3f} | "
              f"{fpr:.4f} | {len(x['lag'])}/{x['segs']} | {np.median(x['lag']) if x['lag'] else float('nan'):.0f}")
    print("오탐률 = 오탐 / 표시 없는 시간 전체. 판정 불가 시간은 「걸리지 않음」으로 셌다(check_lead.py와 같음).")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("csv", type=Path, help="한국전력거래소 시간별 전국 전력수요량 CSV(1편 데이터)")
    p.add_argument("--fig", type=Path, default=None, help="그림을 저장할 경로(선택)")
    a = p.parse_args()
    national(a.csv, a.fig)
    lead()


if __name__ == "__main__":
    main()
