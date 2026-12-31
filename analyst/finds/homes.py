"""시군구와 시도마다 아파트값과 전셋값이 한 해 사이 얼마나 달라졌는지를, 2007년부터 달마다 남긴다(발견이 「몇 년 만에」를 말하려면 지난 값이 있어야 한다).

    python -m analyst.finds.homes --work work --out store/finds/homes.json   # GitHub Actions에서(gh 필요)
    python -m analyst.finds.homes --local 폴더 --out homes.json              # 풀어 둔 원자료(폴더/<시도코드>)로

석 달과 그 한 해 앞 석 달에 모두 계약된 같은 단지, 같은 면적만 비교한다(part6_ahead/homes.py의 셈을 그대로 씀).
거래는 계약하고 30일 안에 신고하므로 다 신고된 달까지만 쓴다. 갱신한 전세는 새 계약의 값이 아니어서 뺀다.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "part4_forecast"), str(ROOT / "part6_ahead")]
import homes as ahead  # noqa: E402
from analyst.sources.base import now_kst  # noqa: E402
from part5_money import nation, realty  # noqa: E402
from part5_money.regions import REGIONS, store_name  # noqa: E402

FEW = 20  # 비교한 집이 이보다 적은 달은 비운다
KIND = {"매매": "sale12", "전세": "rent12"}


def pack(value, count):
    """처음과 끝의 빈 달을 떼고 [값(%), 비교한 집 수]로. 다섯 해가 안 되면 None."""
    value = value.where(count >= FEW)
    if value.notna().sum() < 60:
        return None
    a, b = value.first_valid_index(), value.last_valid_index()
    value, count = value[a:b], count[a:b]
    return {"시작": str(a), "값": [None if pd.isna(v) else round((float(np.exp(v)) - 1) * 100, 2) for v in value], "수": [int(n) for n in count]}


def region(name, folder, last):
    """한 시도의 {「서울」 · 「서울 종로구」: {매매, 전세, 거래}}. 거래는 달마다 팔린 아파트 수다."""
    sale, rent = realty.load(folder, REGIONS[name])
    t = ahead.panel(sale, rent, last)
    out = {}
    for what, c in KIND.items():
        v, n = t[c].unstack("구"), t[f"{c}_n"].unstack("구")
        whole = (v * n).sum(axis=1) / n.sum(axis=1)
        for k, a, b in [(name, whole, n.sum(axis=1)), *((f"{name} {REGIONS[name][str(g)]}", v[g], n[g]) for g in v)]:
            if (got := pack(a, b)):
                out.setdefault(k, {})[what] = got
    sold = t["거래"].unstack("구")
    for k, n in [(name, sold.sum(axis=1)), *((f"{name} {REGIONS[name][str(g)]}", sold[g]) for g in sold)]:
        if k in out:
            n = n[(n > 0).idxmax():]
            out[k]["거래"] = {"시작": str(n.index[0]), "값": [int(v) for v in n]}
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--work", type=Path, default=Path("work"))
    p.add_argument("--local", type=Path)
    p.add_argument("--nation", type=Path, help="다 받은 시도를 아는 파일(dashboard/nation.json)")
    a = p.parse_args(argv)
    now = now_kst()
    last = realty.settled(pd.Timestamp(now.date()))
    ready = json.loads(a.nation.read_text(encoding="utf-8")) if a.nation else REGIONS
    out = {}
    for name in REGIONS:
        if name not in ready:  # 아직 다 못 받은 시도
            continue
        folder = a.local / store_name(name) if a.local else a.work / "store"
        if not a.local:
            nation.down(store_name(name), folder)
        if not folder.exists():
            continue
        out |= region(name, folder, last)
        print(f"{name}: {sum(k.startswith(name) for k in out)}곳")
    if not out:
        raise SystemExit("집값 자료가 하나도 없음")
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"기준": str(last), "만든 때": now.isoformat(timespec="minutes"), "출처": "국토교통부 실거래가(공공데이터포털)", "곳": out}, ensure_ascii=False, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    print(f"저장: {a.out} · 기준 {last} · {len(out)}곳")


if __name__ == "__main__":
    main()
