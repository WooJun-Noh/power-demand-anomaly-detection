"""며칠 뒤 예측(week_ahead.py)이 남긴 파일을 읽는다. 첫 화면과 질문 기능도 쓰므로 학습 도구를 불러오지 않는다."""

from pathlib import Path

import pandas as pd

AGAIN = Path(__file__).with_name("week_again.csv")  # 낮(12시)과 밤(21시)에 다시 낸 것의 오차율과 폭. 내일이 1
FAR = Path(__file__).with_name("week_far.csv")  # 이레 뒤 ~ 두 주 뒤(week_far.py)의 같은 표. 만든 날이 0
FILE = Path(__file__).with_name("week_ahead.csv")  # 며칠 뒤마다: 검증 오차율과, 그날 최대 수요 열에 아홉이 들어온 폭


def load(path) -> pd.DataFrame:
    """<만든 날>.csv → 시각별 예측과, 그날에 맞는 오차율 · 폭. 만든 날 치를 「하루 뒤」로 센다."""
    p = pd.read_csv(path, index_col="시각", parse_dates=True)["모델"].astype(float)
    made, _, hour = Path(path).stem.partition("_")
    days = (p.index.normalize() - pd.Timestamp(made)).days
    if hour:  # 낮이나 밤에 다시 낸 것
        table = pd.read_csv(AGAIN, index_col=["낸 때", "며칠 뒤"]).loc[int(hour)].reindex(days)
    elif Path(path).parent.name == "far":
        table = pd.read_csv(FAR, index_col="며칠 뒤").reindex(days)
    else:
        table = pd.read_csv(FILE, index_col="며칠 뒤").reindex(days + 1)
    return pd.DataFrame({"예측": p}).join(table.set_axis(p.index))


def latest(root, far=False) -> pd.DataFrame:
    """data 브랜치의 가장 최근 예측. 그날 낮이나 밤에 다시 낸 날은 새것으로 바꾼다. far면 두 주 뒤까지를 잇는다. 없으면 빈 표."""
    folder = Path(root) / "forecast" / "week"
    files = sorted(folder.glob("20*.csv"))
    if not files:
        return pd.DataFrame()
    week = load(files[-1])
    for path in sorted((folder / "again").glob(f"{files[-1].stem}_*.csv")):
        new = load(path)
        week = pd.concat([week[~week.index.isin(new.index)], new]).sort_index()
    if far and (path := folder / "far" / files[-1].name).exists():
        new = load(path)
        week = pd.concat([week, new[new.index > week.index[-1]]])
    return week


def top_days(week: pd.DataFrame) -> pd.DataFrame:
    """날마다 최대 수요와 그 시각, 열에 아홉이 들어올 범위."""
    by_day = week.groupby(week.index.normalize())
    top, width = by_day["예측"].agg(["max", "idxmax"]), by_day["최대 폭(%)"].first() / 100
    return pd.DataFrame({"최대": top["max"], "시": top["idxmax"].dt.hour, "아래": top["max"] * (1 - width), "위": top["max"] * (1 + width)})
