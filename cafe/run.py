"""카페가 남는 비율을 동네마다 내고 질문 하나에 답한다.

    python -m cafe.run --licenses <licenses 브랜치> --tables <tables 브랜치> --out <폴더> [--homes <집값 폴더>] [--ask "구월동에 카페를 열면 버틸까?"]

<out>/<시도>.json. 입력도 결과도 비공개 저장소의 자료다. 공개 화면 · 공개 저장소의 실행 기록에 결과를 찍지 않는다.
"""

import argparse
import datetime as dt
import json
from pathlib import Path

import pandas as pd

from places import link

from . import answer, shops

CITY = {"인천": ("인천광역시", "28")}


def homes(store, shares, lots, asof):
    """행정동마다 최근 한 해 아파트 매매 ㎡당 값의 가운데값(만 원). 거래가 20건 안 되면 비운다."""
    from part5_money.realty_fetch import read
    names = {c: n for c, n in shares.assign(c=shares["bjd"].str[:5]).drop_duplicates("c")[["c", "sigungu"]].values}
    d = pd.concat([read(store, "sale", c).assign(sigungu=n) for c, n in names.items()], ignore_index=True)
    day = pd.to_datetime(d["ymd"], format="%Y%m%d", errors="coerce")
    d = d[(day > asof - pd.DateOffset(years=1)) & (d["cancel"].str.strip() == "") & (d["how"] != "직거래")]
    code = shares.drop_duplicates("bjd")[["sigungu", "bjd_name", "bjd"]]
    d = link.attach(d.merge(code, left_on=["sigungu", "dong"], right_on=["sigungu", "bjd_name"], how="left")
                    .drop(columns=["dong", "how"]), lots)
    per = (pd.to_numeric(d["price"], errors="coerce") / pd.to_numeric(d["area"], errors="coerce")).groupby(d["dong"]).agg(["median", "size"])
    print(f"집값: {len(d):,}건 중 행정동에 이은 것 {(d['dong'] != '').mean():.1%}")
    return per.loc[(per["size"] >= 20) & (per.index != ""), "median"]


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--licenses", type=Path, required=True)
    p.add_argument("--tables", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--homes")
    p.add_argument("--city", default="인천", choices=list(CITY))
    p.add_argument("--ask")
    a = p.parse_args(argv)
    sido, code = CITY[a.city]
    t, have, miss = shops.read(a.licenses, sido)
    if not len(t):
        print(f"{a.city}의 인허가 자료가 아직 없음")
        return 1
    text = {"dtype": str}
    shares = pd.read_csv(a.tables / "link/shares.csv.gz", **text)
    shares = shares[shares["bjd"].str[:2] == code]
    lots = pd.read_csv(a.tables / f"link/lots/{code}.csv.gz", dtype={"lot": str, "bjd": str, "dong": str})
    people = pd.read_csv(a.tables / "dong_latest.csv.gz", dtype={"dong": str})
    state = json.loads((a.licenses / "state.json").read_text(encoding="utf-8"))
    codes = [c for c, n in shops.REGIONS.items() if n in have]
    got = min(at for k in shops.CAFE for c, at in state[k]["regions"].items() if c in codes)
    asof = pd.Timestamp(got) - dt.timedelta(days=2)  # 인허가 자료는 이틀 늦다
    d = shops.prepare(t, shares, lots)
    r = answer.summary(d, people, asof, a.city, homes(a.homes, shares, lots, asof) if a.homes else None)
    r["아직 없는 자료"] = miss
    r["아직 없는 구"] = sorted({m.split(" ", 2)[2] for m in miss if m.startswith("cafe ")})
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{a.city}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{a.city}: 카페 {len(d):,}곳(닫은 곳 포함) · 동 {len(r['동'])} · 빠진 자료 {len(miss)}")
    if a.ask:
        print(answer.text(r, shares, a.ask))
        if miss:
            print(f"아직 덜 받은 자료가 {len(miss)}개 있어 숫자가 바뀔 수 있습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
