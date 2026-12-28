"""오늘부터 엿새 뒤까지의 전국 평균기온 예상. week_ahead.py가 받아 둔 날씨 예보(미국 해양대기청 GFS)를 읽어 기상청 97개 지점 평균에 맞춘다.

예보는 12개 도시 평균이라 97개 지점 평균과 조금 다르다. 다른 만큼을 달마다 더해 고친다(outlook_fix.csv, 2025년으로 구함).
2026-12-30부터는 다른 예보 둘을 섞은 지점별 예상(spots_ahead.py)이 있으면 그 평균을 대신 쓴다.
첫 화면과 질문 기능도 쓰므로 학습 도구를 불러오지 않는다.

    python part4_forecast/outlook.py later.csv    # 고칠 값과 폭을 다시 구함. later.csv는 날짜 · a(며칠 뒤) · mean(예보 기온)
"""

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
FIX, WIDTH = HERE / "outlook_fix.csv", HERE / "outlook_width.csv"
HISTORY = HERE.parent / "analyst" / "history"


def mean_temp(gfs):
    return gfs.filter(like="기온_").mean(axis=1, skipna=False)


def fixed(temp):
    """예보 기온(날짜 색인)을 97개 지점 평균에 맞춘 것."""
    return temp + pd.read_csv(FIX, index_col="달")["더할 값"].reindex(temp.index.month).to_numpy()


def latest(root):
    """날짜 → 기온(°C) · 폭(열에 아홉이 들어온 차이). 가장 최근에 받은 예보가 없으면 빈 표."""
    folder = Path(root) / "forecast"
    files = sorted((folder / "weather").glob("20*.csv"))
    near = pd.read_csv(folder / "gfs.csv", index_col="날짜", parse_dates=True) if (folder / "gfs.csv").exists() else pd.DataFrame()
    if near.empty:
        return pd.DataFrame()
    made = near.index.max()
    rows = near[near.index == made]
    if files and pd.Timestamp(files[-1].stem) == made:
        rows = pd.concat([rows, pd.read_csv(files[-1], index_col="날짜", parse_dates=True)])
    t, width = fixed(mean_temp(rows)).dropna(), pd.read_csv(WIDTH, index_col="며칠 뒤")["폭"]
    from part4_forecast import spots_ahead
    spots = folder / "spots" / f"{made:%Y-%m-%d}.csv"
    if spots.exists() and spots_ahead.is_mixed(root, spots.stem):  # 다른 예보를 섞은 지점별 예상이 있으면 그 평균이 더 잘 맞는다
        t = pd.read_csv(spots, index_col="날짜", parse_dates=True).mean(axis=1)
        width = pd.read_csv(HERE / "mix_score.csv", index_col="며칠 뒤")["전국 폭"].round(1)
    ahead = (t.index - made).days + 1
    return pd.DataFrame({"기온": t.round(1), "폭": width.reindex(ahead).to_numpy()}, index=t.index)


def tune(path):
    """2025년 하루 뒤 예보와 실측으로 달마다 고칠 값을, 며칠 뒤 예보로 폭을 구한다. 폭은 고칠 값을 구할 때 그 주를 뺀 값으로 잰다."""
    real = pd.read_csv(HISTORY / "weather_2025.csv", index_col=0, parse_dates=True)["기온"]
    gap = (real - mean_temp(pd.read_csv(HISTORY / "gfs_2025.csv", index_col="날짜", parse_dates=True))).dropna()
    gap.groupby(gap.index.month).mean().round(2).rename_axis("달").rename("더할 값").to_csv(FIX, encoding="utf-8")

    def without(day):  # 그 앞뒤 사흘을 빼고 구한 그달의 고칠 값
        g = gap[(gap.index.month == day.month) & (abs((gap.index - day).days) > 3)]
        return g.mean()
    later = pd.read_csv(path, parse_dates=["날짜"])
    near = pd.DataFrame({"날짜": gap.index, "a": 1, "mean": (real - gap).reindex(gap.index).to_numpy()})
    d = pd.concat([near, later[later["날짜"].isin(real.index)]])
    d["차이"] = (d["mean"] + d["날짜"].map(without) - d["날짜"].map(real)).abs()
    out = d.groupby("a")["차이"].agg(["mean", lambda v: v.quantile(.9), "count"])
    out.columns = ["평균 차이", "폭", "날 수"]
    out = out.reindex(range(1, 8)).interpolate().rename_axis("며칠 뒤").round({"평균 차이": 2, "폭": 1, "날 수": 0})
    out.to_csv(WIDTH, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    tune(sys.argv[1])
