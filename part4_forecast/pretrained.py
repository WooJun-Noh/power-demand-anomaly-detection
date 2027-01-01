"""미리 학습된 공개 모델 Chronos-2(Amazon, Apache-2.0)로 앞날의 시간마다 값을 맞힌다. 가격(learn_ways.PRICE_BIG) · 발전원(gen_mix.mix_big) · 며칠 뒤 수요(week_ahead.BIG) 예측에 섞는다.

세계 여러 분야의 시계열로 이미 학습된 모델이라, 우리 자료로 따로 가르치지 않는다. 가격은 지난 값 4,096시간만 보고 다음 24시간을 낸다.
발전원은 넷을 함께, 날씨 예보와 쉬는 날도 알려 준다(--frame). 우리 모델과 배운 자료가 달라 틀리는 때가 달라서 섞으면 오차가 줄어든다(README의 가격 절).
가중치(478MB)는 저장소에 두지 않고 쓸 때 받으며, 받은 파일이 시험한 것과 같은지 확인한다. 자료를 밖으로 보내지 않는다.

    pip install torch --index-url https://download.pytorch.org/whl/cpu && pip install chronos-forecasting==3.0.0
    python part4_forecast/pretrained.py --store store --date 2027-01-02            # store/price_forecast/big/2027-01-02.csv
    python part4_forecast/pretrained.py --store store --past 2026-09-01 2026-12-30 --out big.csv  # 지난 날들(learn_past.py가 읽음)
    python part4_forecast/pretrained.py --store store --past 2024-06-30 2026-12-25 --week --out big_week.csv  # 엿새씩, 이틀에 한 번
    python part4_forecast/pretrained.py --frame 표.csv --want 가스,석탄 --out 답.csv   # 표의 끝에 빈 칸으로 둔 시각을 채운다. 다른 열은 힌트
"""

import argparse
import hashlib
import subprocess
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
WEEK = 6  # 내일부터 엿새의 가격도 한 번에 낸다(price_week.py가 모레부터의 것을 읽음)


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


def ask(inputs: list, ahead: int, folder: Path, long: int = LONG) -> list:
    """입력마다 (맞힐 것, ahead)의 가운데 값."""
    import torch
    from chronos import Chronos2Pipeline
    model = Chronos2Pipeline.from_pretrained(str(fetch(folder)), device_map="cpu", dtype=torch.float32)
    with torch.inference_mode():
        got = model.predict(inputs, prediction_length=ahead, batch_size=16, context_length=long)
    return [np.asarray(g)[:, g.shape[1] // 2] for g in got]


def split(t: pd.DataFrame, want: list) -> tuple:
    """시각마다의 표 → (모델에 줄 것, 채울 시각들). want가 모두 빈 끝부분이 채울 곳이고, 나머지 열은 힌트다."""
    t = t.asfreq("h")
    n = t.index.get_loc(t[want].dropna(how="all").index[-1]) + 1
    hints = {c: t[c].to_numpy("float32") for c in t.columns.drop(want)}
    if any(np.isnan(v[n:]).any() for v in hints.values()):
        raise SystemExit("앞날의 힌트가 비어 있음 — 내지 않음")
    return {"target": t[want].to_numpy("float32")[:n].T, "past_covariates": {c: v[:n] for c, v in hints.items()}, "future_covariates": {c: v[n:] for c, v in hints.items()}}, t.index[n:]


def fill(t: pd.DataFrame, want: list, folder: Path) -> pd.DataFrame:
    given, when = split(t, want)
    return pd.DataFrame(ask([given], len(when), folder)[0].T, when.rename("시각"), want)


def outside(python: str, frame: pd.DataFrame, want: str, out: Path, seconds: int = 240) -> pd.Series | None:
    """이 모델을 깔아 둔 다른 파이썬으로 frame의 want를 채워 out에 남긴다. 제때 못 하면 까닭을 적고 None."""
    with tempfile.TemporaryDirectory() as folder:
        table = Path(folder) / "frame.csv"
        frame.to_csv(table, index_label="시각", encoding="utf-8")
        try:
            subprocess.run([python, __file__, "--frame", table, "--want", want, "--out", out], check=True, timeout=seconds)
            return pd.read_csv(out, index_col="시각", parse_dates=True)[want]
        except (OSError, subprocess.SubprocessError, KeyError, ValueError) as e:
            print(f"::warning::미리 학습된 모델 없이 냄: {e!r}")
            return None


def predict(values: pd.Series, days, folder: Path) -> pd.Series:
    """days의 24시간을 하루 앞의 값까지만 보고 낸다(가운데 값)."""
    middle = [g[0] for g in ask([{"target": w} for w in windows(values, days)], 24, folder)]
    index = pd.DatetimeIndex([d + pd.Timedelta(hours=h) for d in pd.DatetimeIndex(days) for h in range(24)], name="시각")
    return pd.Series(np.concatenate(middle), index, name="큰 모델").clip(lower=0)


def week(values: pd.Series, days, folder: Path) -> pd.DataFrame:
    """days(내일)마다 그 앞의 값까지만 보고 엿새를 이어 낸다. 며칠 뒤는 오늘에서 센 날수."""
    got = [g[0].reshape(WEEK, 24) for g in ask([{"target": w} for w in windows(values, days)], WEEK * 24, folder)]
    return pd.DataFrame([(d + pd.Timedelta(days=k), h, k + 1, max(float(g[k, h]), 0)) for d, g in zip(pd.DatetimeIndex(days), got) for k in range(WEEK) for h in range(24)], columns=["날짜", "시각", "며칠 뒤", "큰 모델"])


def load(store: Path, day) -> pd.Series | None:
    """그날 치를 남겨 두었으면 24시간, 아니면 None."""
    path = store / KEEP / f"{pd.Timestamp(day):%Y-%m-%d}.csv"
    return pd.read_csv(path, index_col="시각", parse_dates=True)["큰 모델"] if path.exists() else None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--store", type=Path, help="data 브랜치를 연 폴더")
    ap.add_argument("--date", help="예측할 날(기본: 내일)")
    ap.add_argument("--past", nargs=2, help="지난 날들의 첫날과 마지막 날")
    ap.add_argument("--out", type=Path, help="--past나 --frame의 답을 남길 파일")
    ap.add_argument("--frame", type=Path, help="채울 표(CSV, 첫 열이 시각)")
    ap.add_argument("--want", help="표에서 채울 열들. 쉼표로 나눔")
    ap.add_argument("--model", type=Path, default=Path(tempfile.gettempdir()) / "chronos-2", help="가중치를 둘 폴더")
    ap.add_argument("--week", action="store_true", help="--past에서 하루가 아니라 엿새씩, 이틀에 한 번")
    args = ap.parse_args()
    if args.frame:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        t = pd.read_csv(args.frame, index_col=0, parse_dates=True)
        return fill(t, args.want.split(","), args.model).round(1).to_csv(args.out, encoding="utf-8")
    import price_live
    from analyst import store as collected
    wide = price_live.all_prices(collected.load_smp(args.store)["SMP"].dropna())
    values = pd.Series(wide.to_numpy().ravel(), pd.date_range(wide.index[0], periods=wide.size, freq="h"))
    if args.past and args.week:
        return week(values, pd.date_range(*args.past, freq="2D"), args.model).round(2).to_csv(args.out, index=False, encoding="utf-8")
    if args.past:
        return predict(values, pd.date_range(*args.past), args.model).round(2).to_csv(args.out, encoding="utf-8")
    day = pd.Timestamp(args.date) if args.date else pd.Timestamp.now("Asia/Seoul").tz_localize(None).normalize() + pd.Timedelta(days=1)
    path = args.store / KEEP / f"{day:%Y-%m-%d}.csv"
    far = path.parent / "week" / path.name
    if path.exists() and far.exists():
        return print(f"이미 있음: {path.name}")
    if pd.isna(values.reindex([day - pd.Timedelta(hours=1)]).iloc[0]):
        raise SystemExit(f"{day:%Y-%m-%d} 예측 못 함 — 전날 가격이 아직 없음")
    far.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        out = predict(values, [day], args.model)
        out.round(2).to_csv(path, encoding="utf-8")
        print(f"큰 모델: {path.name} 평균 {out.mean():.1f}원")
    w = week(values, [day], args.model)
    w.set_index(pd.DatetimeIndex(w["날짜"] + pd.to_timedelta(w["시각"], unit="h"), name="시각"))[["큰 모델"]].round(2).to_csv(far, encoding="utf-8")


if __name__ == "__main__":
    main()
