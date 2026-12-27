"""지난 해들의 지점별 하루 날씨. data 브랜치 history/(part4_forecast/asos_history.py가 받은 시간 기온 · 강수)를 하루로 모은다.

수집 실행에서만 쓴다. 전국 평균은 pack.json에, 지점마다의 값은 해마다 한 파일(ask/spots_<해>.json)로 내어 화면이 물을 때만 받는다.
2025년 하루 평균은 1편의 기상청 일자료와 평균 0.16°C 다르다. 일자료는 하루를 1~24시로, 여기와 매일 수집은 0~23시로 묶는다.
"""

import json
from pathlib import Path

import pandas as pd

from .. import store

ENOUGH = 20  # 기온이 이만큼은 있어야 그날의 평균 · 최저 · 최고로 쓴다


def load(root):
    """(날짜, 지점 번호) → store.SPOT. 시간자료로 받지 않은 일조와 쌓인 눈은 빈 값이다."""
    out = []
    for f in sorted((Path(root) / "history").glob("asos_20??_기온.csv.gz")):
        rain = f.with_name(f.name.replace("기온", "강수"))
        if not rain.exists():
            continue
        ta, rn = (pd.read_csv(x, index_col="시각", parse_dates=True).astype(float) for x in (f, rain))
        g, day = ta.groupby(ta.index.normalize()), rn.index.normalize()
        t = pd.concat({"기온": g.mean(), "최저": g.min(), "최고": g.max(), "강수": rn.groupby(day).sum()}, axis=1).stack(level=1)  # 비가 없는 시간은 빈 칸이다
        out.append(t[g.count().stack().reindex(t.index) >= ENOUGH])
    if not out:
        return store.load_spots(root)[:0]
    return pd.concat(out).rename_axis(["일시", "stn"]).reindex(columns=store.SPOT)


def join(root, new):
    """지난 해들의 지점별 값과 전국 평균에 매일 모은 것(new)을 이은 두 표. 겹치는 날은 매일 모은 것을 쓴다."""
    old, nation = load(root), store.load_weather(root, new)
    if old.empty:
        return new, nation
    old = old[~old.index.get_level_values(0).isin(new.index.get_level_values(0))]
    past = store.load_weather(root, old).assign(눈쌓인곳=float("nan"))
    both = lambda a, b: pd.concat([a.astype(float), b.astype(float)]).sort_index() if len(b) else a  # noqa: E731
    return both(old, new), both(past, nation)


def write_years(spots, folder):
    """지점 이름이 붙은 표를 해마다 한 파일로. 값이 그대로면 글자도 그대로라 커밋이 생기지 않는다."""
    from .data import pack_spots
    for y, t in spots[["기온", "최저", "최고", "강수"]].groupby(spots.index.get_level_values(0).year):
        path = Path(folder) / f"spots_{y}.json"
        path.write_text(json.dumps(pack_spots(t, None), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
