"""며칠 뒤 예측(week_ahead.py)이 남긴 파일을 읽는다. 첫 화면과 질문 기능도 쓰므로 학습 도구를 불러오지 않는다."""

from pathlib import Path

import pandas as pd

FILE = Path(__file__).with_name("week_ahead.csv")  # 며칠 뒤마다: 검증 오차율과, 그날 최대 수요 열에 아홉이 들어온 폭


def load(path) -> pd.DataFrame:
    """<만든 날>.csv → 시각별 예측과, 그날에 맞는 오차율 · 폭. 만든 날 치를 「하루 뒤」로 센다."""
    p = pd.read_csv(path, index_col="시각", parse_dates=True)["모델"].astype(float)
    ahead = (p.index.normalize() - pd.Timestamp(Path(path).stem)).days + 1
    return pd.DataFrame({"예측": p}).join(pd.read_csv(FILE, index_col="며칠 뒤").reindex(ahead).set_axis(p.index))


def latest(root) -> pd.DataFrame:
    """data 브랜치의 가장 최근 파일. 없으면 빈 표."""
    files = sorted((Path(root) / "forecast" / "week").glob("20*.csv"))
    return load(files[-1]) if files else pd.DataFrame()


def top_days(week: pd.DataFrame) -> pd.DataFrame:
    """날마다 최대 수요와 그 시각, 열에 아홉이 들어올 범위."""
    by_day = week.groupby(week.index.normalize())
    top, width = by_day["예측"].agg(["max", "idxmax"]), by_day["최대 폭(%)"].first() / 100
    return pd.DataFrame({"최대": top["max"], "시": top["idxmax"].dt.hour, "아래": top["max"] * (1 - width), "위": top["max"] * (1 + width)})
