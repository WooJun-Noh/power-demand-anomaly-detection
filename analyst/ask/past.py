"""지난 해들의 지점별 하루 날씨. data 브랜치 history/(part4_forecast/asos_history.py가 받은 시간 기온 · 강수)를 하루로 모은다.

수집 실행에서만 쓴다. 전국 평균은 pack.json에, 지점마다의 값은 해마다 한 파일(ask/spots_<해>.json)로 내어 화면이 물을 때만 받는다.
2025년 하루 평균은 1편의 기상청 일자료와 평균 0.16°C 다르다. 일자료는 하루를 1~24시로, 여기와 매일 수집은 0~23시로 묶는다.
"""

import json
from pathlib import Path

import numpy as np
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


def older(root):
    """2023년까지의 하루 값(part4_forecast/old_days.py가 줄여 둔 history/days_<해>.csv.gz). load()와 같은 꼴. 질문 화면의 지난 날씨에만 쓴다."""
    out = [pd.read_csv(f, parse_dates=["날짜"], dtype={"지점": str}).set_index(["날짜", "지점"])[["평균", "최저", "최고", "강수"]] for f in sorted((Path(root) / "history").glob("days_20??.csv.gz"))]
    if not out:
        return store.load_spots(root)[:0]
    t = pd.concat(out).rename(columns={"평균": "기온"})
    return t[t["기온"].notna()].rename_axis(["일시", "stn"]).reindex(columns=store.SPOT)


def join(root, new):
    """지난 해들의 지점별 값과 전국 평균에 매일 모은 것(new)을 이은 두 표. 겹치는 날은 매일 모은 것을 쓴다."""
    old, nation = pd.concat([t for t in (older(root), load(root)) if len(t)] or [load(root)]), store.load_weather(root, new)
    if old.empty:
        return new, nation
    old = old[~old.index.duplicated(keep="last")]
    old = old[~old.index.get_level_values(0).isin(new.index.get_level_values(0))]
    past = store.load_weather(root, old).assign(눈쌓인곳=float("nan"))
    both = lambda a, b: pd.concat([a.astype(float), b.astype(float)]).sort_index() if len(b) else a  # noqa: E731
    return both(old, new), both(past, nation)


AIR = 2  # ask/air_<해>.json의 꼴이 바뀌면 올린다


def recent_hours(root, after):
    """매일 모은 것(raw/kma_asos)에서 after 뒤의 시간자료 → {기온 · 바람 · 습도 · 적설 · 강수 · 일조 · 시정: 시각 × 지점 번호}."""
    got = {}
    for f in sorted((Path(root) / "raw" / "kma_asos").glob("*.jsonl")):
        if f.stem > f"{after:%Y-%m-%d}":  # 파일 이름은 관측한 날이다
            for line in f.read_text(encoding="utf-8").splitlines():
                got |= {(r["tm"], str(st["stnId"])): (r.get("ta"), r.get("ws"), r.get("hm"), r.get("dsnw"), r.get("rn"), r.get("ss"), r.get("vs")) for st in json.loads(line)["stations"] for r in st.get("items", [])}
    if not got:
        return {}
    t = pd.DataFrame(list(got.values()), index=pd.MultiIndex.from_tuples(list(got)), columns=["기온", "바람", "습도", "적설", "강수", "일조", "시정"]).apply(pd.to_numeric, errors="coerce")
    return {k: (x := t[k].unstack().rename(index=pd.Timestamp).sort_index())[x.index > after + pd.Timedelta(hours=23)] for k in t}


def write_air(root, folder):
    """지난 해들의 바람 · 습도 · 체감온도 · 쌓인 눈 · 볕이 난 시간 · 안개가 낀 시간을 해마다 한 파일로(ask/old_air.py가 읽는다). 다 지나간 해는 한 번만 만든다."""
    from part4_forecast import clear_ahead, snow_ahead, wind_damp
    names = pd.read_csv(wind_damp.sky.NAMES, dtype=str).set_index("stnId")["stnNm"]
    files = {int(f.name[5:9]): f for f in sorted((Path(root) / "history").glob("asos_20??_바람.csv.gz"))}
    if not files:
        return
    read = lambda y, k: pd.read_csv(files[y].with_name(f"asos_{y}_{k}.csv.gz"), index_col="시각", parse_dates=True).astype(float) if files[y].with_name(f"asos_{y}_{k}.csv.gz").exists() else None  # noqa: E731
    lat = clear_ahead.lat_of()
    end = read(max(files), "바람").index.max().normalize()
    new = recent_hours(root, end)
    for y in sorted({*files, *([] if not new else new["기온"].index.year)}):
        path = Path(folder) / f"air_{y}.json"
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if old.get("판") == AIR and len(old["칸"]["바람"]) >= 365 and y < end.year:
            continue
        parts = {k: [t for t in (read(y, k) if y in files else None, new[k][new[k].index.year == y] if new else None) if t is not None and len(t)] for k in ("기온", "바람", "습도", "적설", "강수", "일조", "시정")}
        x = {k: pd.concat(v).rename(columns=names) if v else pd.DataFrame() for k, v in parts.items()}
        before = read(y - 1, "적설").tail(24).rename(columns=names) if y - 1 in files else None  # 1월 1일에 새로 쌓인 눈은 전날 마지막 깊이를 빼야 한다
        whole = pd.date_range(f"{y}-01-01", x["기온"].index.max(), freq="h")
        x = {k: t.reindex(whole) for k, t in x.items()}
        d, cols = wind_damp.daily(x["기온"], x["바람"], x["습도"]), list(x["기온"].columns)
        deep = x["적설"].reindex(columns=cols)
        rec = deep.columns[deep.notna().any()]
        added = snow_ahead.new_snow(deep[rec], x["기온"][rec], x["강수"].reindex(columns=rec))
        if before is not None and len(added):
            last = before.reindex(columns=rec).fillna(0).iloc[-1]
            added.iloc[0] = (added.iloc[0] - last).clip(lower=0)
        depth = deep[rec].fillna(0).where(x["기온"][rec].notna()).resample("D").max()
        warm = x["기온"][rec].resample("D").min() > 3
        depth = depth.mask(pd.DataFrame(np.isin(depth.index.month, range(5, 11))[:, None] | (warm & (depth.shift(1).fillna(0) == 0)).to_numpy(), depth.index, rec), 0).where(depth.notna())  # 눈이 있을 수 없는 날의 튄 값
        out = {"바람": d[wind_damp.WIND], "습도": d[wind_damp.DAMP].round(), "건조": d[wind_damp.DRY], "체감": d[wind_damp.COLD].combine_first(d[wind_damp.HOT]),
               "눈": depth, "새눈": added, "해": clear_ahead.hours(x["일조"], x["기온"].notna()), "안개": clear_ahead.foggy(x["시정"], x["습도"])}
        cell = lambda v: None if pd.isna(v) else int(v) if v == int(v) else round(float(v), 1)  # noqa: E731
        path.write_text(json.dumps({"판": AIR, "시작": f"{y}-01-01", "지점": cols, "위도": [lat.get(c, 36.5) for c in cols], "칸": {k: [[cell(v) for v in row] for row in t.reindex(columns=cols).to_numpy()] for k, t in out.items()}}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def write_years(spots, folder):
    """지점 이름이 붙은 표를 해마다 한 파일로. 값이 그대로면 글자도 그대로라 커밋이 생기지 않는다."""
    from .data import pack_spots
    for y, t in spots[["기온", "최저", "최고", "강수"]].groupby(spots.index.get_level_values(0).year):
        path = Path(folder) / f"spots_{y}.json"
        path.write_text(json.dumps(pack_spots(t, None), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
