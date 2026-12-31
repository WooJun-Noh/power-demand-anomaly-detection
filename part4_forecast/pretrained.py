"""미리 학습된 공개 모델 Chronos-2(Amazon, Apache-2.0)로 내일 24시간을 맞힌다. 가격 예측에 30% 섞는다(learn_ways.PRICE_BIG).

세계 여러 분야의 시계열로 이미 학습된 모델이라, 우리 자료로 따로 가르치지 않는다. 지난 값 4,096시간만 보고 다음 24시간을 낸다.
날씨도 요일도 모르지만, 우리 모델과 배운 자료가 달라 틀리는 때가 달라서 섞으면 오차가 줄어든다(README의 가격 절).
가중치(478MB)는 저장소에 두지 않고 쓸 때 받으며, 받은 파일이 시험한 것과 같은지 확인한다. 자료를 밖으로 보내지 않는다.

    pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install chronos-forecasting==3.0.0
    python part4_forecast/pretrained.py --store store --date 2027-01-02            # store/price_forecast/big/2027-01-02.csv
    python part4_forecast/pretrained.py --store store --past 2026-09-01 2026-12-30 --out big.csv  # 지난 날들(learn_past.py가 읽음)
"""

import argparse
import hashlib
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]

URL = "https://autogluon.s3.amazonaws.com/chronos-2/"  # 만든 곳(AWS)이 공개한 자리
FILES = {"config.json": "ef1143bfdc9c0376d9a056eefca46cb4b1ec3d0ffacd541ff56feb40fb708031",
         "model.safetensors": "ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42"}
LONG = 4096  # 보는 지난 시간. 1,024시간이면 7.49원, 4,096시간이면 7.38원(혼자 낸 검증 오차)
KEEP = "price_forecast/big"  # data 브랜치에 날마다 남기는 자리


def fetch(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        path = folder / name
        if not path.exists():
            urllib.request.urlretrieve(URL + name, path)
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != want:
                path.unlink()
                raise SystemExit(f"{name}: 시험한 파일과 다름 — 쓰지 않음")
    return folder


def windows(values: pd.Series, days, long: int = LONG) -> list:
    """날마다 그날 0시 앞의 값 long개. 그날과 그 뒤의 값은 들어가지 않는다."""
    v = values.asfreq("h")
    return [v[v.index < d].to_numpy("float32")[-long:] for d in pd.DatetimeIndex(days)]


def predict(values: pd.Series, days, folder: Path) -> pd.Series:
    """days의 24시간을 하루 앞의 값까지만 보고 낸다(가운데 값)."""
    import torch
    from chronos import Chronos2Pipeline
    model = Chronos2Pipeline.from_pretrained(str(fetch(folder)), device_map="cpu", dtype=torch.float32)
    with torch.inference_mode():
        got = model.predict([{"target": w} for w in windows(values, days)], prediction_length=24, batch_size=16, context_length=LONG)
    middle = [np.asarray(g)[0][len(g[0]) // 2] for g in got]
    index = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in pd.DatetimeIndex(days) for h in range(24)], name="시각")
    return pd.Series(np.concatenate(middle), index, name="큰 모델").clip(lower=0)


def load(store: Path, day) -> pd.Series | None:
    """그날 치를 남겨 두었으면 24시간, 아니면 None."""
    path = store / KEEP / f"{pd.Timestamp(day):%Y-%m-%d}.csv"
    return pd.read_csv(path, index_col="시각", parse_dates=True)["큰 모델"] if path.exists() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, required=True, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 내일)")
    ap.add_argument("--past", nargs=2, help="지난 날들의 첫날과 마지막 날")
    ap.add_argument("--out", type=Path, help="--past를 남길 파일")
    ap.add_argument("--model", type=Path, default=Path(tempfile.gettempdir()) / "chronos-2", help="가중치를 둘 폴더")
    args = ap.parse_args()
    import price_live
    from analyst import store as collected
    wide = price_live.all_prices(collected.load_smp(args.store)["SMP"].dropna())
    values = pd.Series(wide.to_numpy().ravel(), pd.date_range(wide.index[0], periods=wide.size, freq="h"))
    if args.past:
        return predict(values, pd.date_range(*args.past), args.model).round(2).to_csv(args.out, encoding="utf-8")
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize() + pd.Timedelta(days=1)
    path = args.store / KEEP / f"{day:%Y-%m-%d}.csv"
    if path.exists():
        return print(f"이미 있음: {path.name}")
    if pd.isna(values.reindex([day - pd.Timedelta(hours=1)]).iloc[0]):
        raise SystemExit(f"{day:%Y-%m-%d} 예측 못 함 — 전날 가격이 아직 없음")
    out = predict(values, [day], args.model)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.round(2).to_csv(path, encoding="utf-8")
    print(f"큰 모델: {path.name} 평균 {out.mean():.1f}원")


if __name__ == "__main__":
    main()
