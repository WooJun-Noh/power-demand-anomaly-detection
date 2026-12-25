"""질문에 쓸 자료 — 연간 파일(2021~2025)과 data 브랜치에 쌓인 자료를 한 시간축으로 잇는다."""

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .. import store
from ..sources.kpx_gen import FUELS
from ..analyses import anomaly

HISTORY = Path(__file__).resolve().parents[1] / "history"


@dataclass
class Data:
    demand: pd.Series   # 시각 → MW
    weather: pd.DataFrame  # 날짜 → 일조(시간) · 기온(°C), 97개 지점 평균
    smp: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=["SMP", "예측수요"], dtype=float))
    gen: pd.DataFrame = field(default_factory=lambda: pd.DataFrame(columns=list(FUELS.values()), dtype=float))
    model: pd.Series = field(default_factory=lambda: pd.Series(dtype=float))  # 매일 자정에 낸 우리 모델의 예측(MW)

    def ranges(self, s):
        """값이 있는 날짜 구간 목록 [(시작, 끝), …] — 하루라도 비면 끊는다."""
        s = s.dropna()
        if s.empty:
            return []
        days = pd.Series(s.index.normalize().unique())
        gap = days.diff() != pd.Timedelta(days=1)
        return [(g.iloc[0].date(), g.iloc[-1].date()) for _, g in days.groupby(gap.cumsum())]

    def coverage_text(self):
        def fmt(rs):
            return ", ".join(f"{a}~{b}" for a, b in rs) or "없음"
        return (f"- 전국 시간별 전력수요(MW): {fmt(self.ranges(self.demand))}\n"
                f"- 전국 날씨(하루 일조시간 합 · 평균기온, 기상청 ASOS 97개 지점 평균): "
                f"{fmt(self.ranges(self.weather['기온']))}\n"
                f"- SMP(육지, 원/kWh) · 하루 전 예측수요(MW): {fmt(self.ranges(self.smp['SMP']))}\n"
                f"- 발전원별 발전량(원자력 · 석탄 · 가스 · 태양광 등 9가지): {fmt(self.ranges(self.gen.sum(axis=1, min_count=1)))}\n"
                f"- 우리 모델이 자정에 낸 그날 수요 예측(MW): {fmt(self.ranges(self.model))}")


def load_model(root):
    """data 브랜치 forecast/<날짜>.csv(part4_forecast/live.py)를 이어 붙인다."""
    files = sorted((Path(root) / "forecast").glob("20*.csv"))
    if not files:
        return pd.Series(dtype=float)
    return pd.concat([pd.read_csv(f, index_col="시각", parse_dates=True)["모델"].astype(float) for f in files])


def load(collected=None):
    hist = pd.concat([anomaly.load_year_csv(f) for f in sorted(HISTORY.glob("kpx_20??.csv"))])
    w = pd.read_csv(HISTORY / "weather_2025.csv", index_col=0, parse_dates=True)
    if collected is not None and Path(collected).exists():
        x = store.with_history(store.load_demand(collected), hist)
        cw = store.load_weather(collected)
        if not cw.empty:
            w = pd.concat([w[~w.index.isin(cw.index)], cw]).sort_index()
        return Data(x, w, store.load_smp(collected), store.load_gen(collected), load_model(collected))
    return Data(hist, w)
