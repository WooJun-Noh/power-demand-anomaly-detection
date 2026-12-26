"""카페가 남는 비율을 동네마다 내고 질문 하나에 답한다.

    python -m cafe.run --licenses <licenses 브랜치> --tables <tables 브랜치> --out <폴더> [--homes <집값 폴더>] [--ask "구월동에 카페를 열면 버틸까?"]

<out>/<시도>.json · <시도>.md(읽는 표). 입력도 결과도 비공개 저장소의 자료다. 공개 화면 · 공개 저장소의 실행 기록에 결과를 찍지 않는다.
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


def table(r):
    """휴대폰에서 읽을 표. 구마다 오래 버티는 동부터."""
    out = [f"# {r['도시']} 카페, 얼마나 버티나", "", f"{r['본 기간'][0]}부터 {r['기준일']}까지 카페 {r['지켜본 카페']:,}곳을 지켜봤고 {r['닫은 카페']:,}곳이 닫았습니다. "
           f"연 지 한 달을 넘긴 카페 100곳 가운데 1년 뒤 {r['전체']['1']}곳, 3년 뒤 {r['전체']['3']}곳, 5년 뒤 {r['전체']['5']}곳이 남는 속도입니다.", "",
           "- 지난 기록으로 본 비율이지 성공 예측이 아닙니다. 주인이 바뀌어도 인허가가 이어지면 버틴 것으로 셉니다.",
           "- 「3년 뒤」의 괄호는 그 동네의 참값이 있을 만한 80% 범위입니다. 판단 칸이 비면 전체와 다르다고 말하기 어려운 동네입니다."]
    if r["아직 없는 자료"]:
        out.append(f"- 아직 덜 받은 자료가 {len(r['아직 없는 자료'])}개 있어 숫자가 바뀔 수 있습니다.")
    for gu in sorted({x["구"] for x in r["동"]}):
        out += ["", f"## {gu}", "", "| 동 | 지금 카페 | 3년 뒤 | 1년에 연 곳/닫은 곳 | 카페 하나에 주민 | 아파트 ㎡당(만원) | 판단 |", "|---|---:|---:|---:|---:|---:|---|"]
        for x in sorted((x for x in r["동"] if x["구"] == gu), key=lambda x: x["닫는 속도(배)"]):
            v = answer.verdict(x)
            say = "표본 적음" if "알 수 없" in v else "빨리 닫는 편" if "빨리" in v else "오래 버티는 편" if "오래" in v else ""
            low, high = x.get("3년 범위", ["-", "-"])
            out.append(f"| {x['동']} | {x['카페']} | {x['남는 비율']['3']} ({low}~{high}) | {x['1년 연 곳']}/{x['1년 닫은 곳']} | "
                       f"{round(x['주민'] / x['카페']) if x['카페'] else '-'} | {x.get('아파트 ㎡당(만원)', '-')} | {say} |")
    return "\n".join(out) + "\n"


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
    (a.out / f"{a.city}.md").write_text(table(r), encoding="utf-8")
    print(f"{a.city}: 카페 {len(d):,}곳(닫은 곳 포함) · 동 {len(r['동'])} · 빠진 자료 {len(miss)}")
    if a.ask:
        print(answer.text(r, shares, a.ask))
        if miss:
            print(f"아직 덜 받은 자료가 {len(miss)}개 있어 숫자가 바뀔 수 있습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
