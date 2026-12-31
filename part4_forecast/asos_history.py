"""지난 한 해의 지점별 시간 기온 · 강수 · 바람 · 습도 · 쌓인 눈 · 햇빛이 난 시간 · 시정 · 구름(기상청 ASOS 시간자료). 앞날의 날씨 예상을 맞추고 채점할 실측으로 쓴다.

매일 수집(analyst/sources/kma_asos.py)은 2026년 11월부터라 지난 자료가 없다. 같은 서비스에서 지점마다 한 달씩(744줄) 받는다.
data 브랜치 history/asos_<해>_기온.csv.gz · _강수 · _바람(m/s) · _습도(%) · _적설(cm) · _일조(시간) · _시정(10m) · _구름(0~10).csv.gz(시각 × 지점 번호). 비가 없는 시간은 빈 칸, 받지 못한 달은 줄이 비어 있어 다시 돌리면 그 달만 받는다.

    DATA_GO_KR_KEY=… python -m part4_forecast.asos_history 2025 store/history
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import pandas as pd

from analyst.sources import kma_asos
from analyst.sources.base import fetch_all_pages, now_kst, service_key

COLS = {"ta": "기온", "rn": "강수", "ws": "바람", "hm": "습도", "dsnw": "적설", "ss": "일조", "vs": "시정", "dc10Tca": "구름"}


def month(key, stn, first, last):
    params = {"serviceKey": key, "dataType": "JSON", "dataCd": "ASOS", "dateCd": "HR", "startDt": f"{first:%Y%m%d}", "startHh": "00",
              "endDt": f"{last:%Y%m%d}", "endHh": "23", "stnIds": stn}
    try:
        rows = kma_asos.slim(fetch_all_pages(kma_asos.URL, params, rows=800))
    except RuntimeError as err:
        if "NO_DATA" in str(err):  # 그때는 없던 지점
            return pd.DataFrame(columns=["tm", *COLS, "stn"])
        print(f"못 받음: {stn} {first:%Y-%m} ({str(err)[:120]})", flush=True)
        return None
    t = pd.DataFrame(rows, columns=["tm", *COLS])
    return t.assign(stn=stn, tm=pd.to_datetime(t["tm"])).drop_duplicates("tm")


def main(year, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    paths = {c: folder / f"asos_{year}_{name}.csv.gz" for c, name in COLS.items()}
    end = min(pd.Timestamp(f"{year}-12-31"), pd.Timestamp(now_kst().date() - timedelta(days=2)))
    hours = pd.date_range(f"{year}-01-01", end + pd.Timedelta(hours=23), freq="h", name="시각")
    out = {c: (pd.read_csv(p, index_col="시각", parse_dates=True) if p.exists() else pd.DataFrame()).reindex(index=hours, columns=kma_asos.stations()).astype(float)
           for c, p in paths.items()}
    have = (out["ta"].notna() & (out["ss"].notna() | out["vs"].notna())).groupby(out["ta"].index.month).any()  # 햇빛과 시정은 나중에 더했다
    jobs = [(s, a, min(a + pd.offsets.MonthEnd(0), end)) for a in pd.date_range(hours[0], end, freq="MS") for s in out["ta"] if not have.at[a.month, s]]
    key, lost = service_key(), 0
    with ThreadPoolExecutor(6) as ex:
        for i, t in enumerate(ex.map(lambda j: month(key, *j), jobs), 1):
            lost += t is None
            if t is not None and len(t):
                for c in COLS:
                    out[c].loc[t["tm"], t["stn"].iloc[0]] = pd.to_numeric(t[c], errors="coerce").to_numpy()
            if i % 97 == 0:
                print(f"{i}/{len(jobs)}", flush=True)
    for c, p in paths.items():
        out[c].to_csv(p, encoding="utf-8", compression={"method": "gzip", "mtime": 0})
    print(f"{year}년: 요청 {len(jobs)}개 가운데 {lost}개 못 받음, 기온이 있는 칸 {out['ta'].notna().mean().mean():.1%}")
    return lost


if __name__ == "__main__":
    sys.exit(1 if main(int(sys.argv[1]), sys.argv[2]) else 0)
