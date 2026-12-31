"""2023년까지의 지점별 하루 날씨. 그맘때 값(지난 십 년의 평균)을 구하는 데 쓴다.

2024년부터는 asos_history.py가 시간 자료를 그대로 두지만, 그 앞은 하루 값만 있으면 된다. 같은 서비스에서 지점마다 한 달씩 받아 하루로 줄여
data 브랜치 history/days_<해>.csv.gz에 둔다. 이미 받은 달은 건너뛴다. 한 해에 요청이 1,164번이라 하루에 다섯 해까지만 받을 것(하루 한도를 매일 수집과 함께 쓴다).

- 기온은 24시간이 다 있는 날만, 강수는 하루 합(비가 없으면 0), 바람은 매시 값 가운데 가장 센 것, 눈은 가장 깊이 쌓인 때

    DATA_GO_KR_KEY=… python -m part4_forecast.old_days 2023 store/history
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from analyst.sources import kma_asos
from analyst.sources.base import service_key
from part4_forecast.asos_history import COLS, month

KEY = ["날짜", "지점"]
MORNING = range(3, 10)  # 아침 최저를 찾는 시각(sky_mix.py와 같음)


def shrink(t):
    """한 지점의 시간 자료 → 하루 한 줄."""
    t = t.assign(**{c: pd.to_numeric(t[c], errors="coerce") for c in COLS})
    day = t["tm"].dt.normalize().rename("날짜")
    g = t.groupby([day, t["stn"].rename("지점")])
    whole = g["ta"].count() == 24
    out = pd.DataFrame({"평균": g["ta"].mean().round(2), "최저": g["ta"].min(), "최고": g["ta"].max(),
                        "아침": t[t["tm"].dt.hour.isin(MORNING)].groupby([day, t["stn"].rename("지점")])["ta"].min()}).where(whole)
    return out.assign(강수=g["rn"].sum().round(1), 바람=g["ws"].max(), 습도=g["hm"].mean().round(1), 적설=g["dsnw"].max(), 일조=g["ss"].sum(min_count=1).round(1), 시정=g["vs"].min())


def main(year, folder):
    path = Path(folder) / f"days_{year}.csv.gz"
    path.parent.mkdir(parents=True, exist_ok=True)
    have = pd.read_csv(path, parse_dates=["날짜"], dtype={"지점": str}).set_index(KEY) if path.exists() else pd.DataFrame()
    done = {(d.month, s) for d, s in have.index} if len(have) else set()
    jobs = [(s, a, a + pd.offsets.MonthEnd(0)) for a in pd.date_range(f"{year}-01-01", periods=12, freq="MS") for s in kma_asos.stations() if (a.month, s) not in done]
    key, parts, lost = service_key(), [have] if len(have) else [], 0
    with ThreadPoolExecutor(6) as ex:
        for i, t in enumerate(ex.map(lambda j: month(key, *j), jobs), 1):
            lost += t is None
            if t is not None and len(t):
                parts.append(shrink(t))
            if i % 97 == 0:
                print(f"{i}/{len(jobs)}, 못 받음 {lost}", flush=True)
    if parts:
        d = pd.concat(parts).sort_index()
        d.to_csv(path, encoding="utf-8", compression={"method": "gzip", "mtime": 0})
        print(f"{year}년: 요청 {len(jobs)}개 가운데 {lost}개 못 받음, 하루 평균기온이 있는 줄 {d['평균'].notna().sum()} / {len(d)}")
    return lost


if __name__ == "__main__":
    sys.exit(1 if main(int(sys.argv[1]), sys.argv[2]) else 0)
