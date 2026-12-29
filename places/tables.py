"""받은 파일을 행정동 표로. 동은 행정동 코드 앞 8자리(dong)로 잇는다.

2026년 9 · 11월 파일에서 가게의 99.9%, 사업장의 99.8%가 인구 자료의 동 코드와 맞았다.
코드는 그 달 파일의 것을 그대로 쓴다. 동이 나뉘거나 합쳐진 달 앞뒤는 바로 견줄 수 없다.
"""

import re
import zipfile

import pandas as pd

AGES = [f"{a}대" if a else "10세미만" for a in range(0, 100, 10)] + ["100세이상"]


def read_csv(f, **kw):
    """포털 파일은 cp949와 utf-8이 섞여 있다."""
    for enc in ("utf-8-sig", "cp949"):
        try:
            return pd.read_csv(f, dtype=str, encoding=enc, **kw)
        except UnicodeDecodeError:
            if hasattr(f, "seek"):
                f.seek(0)
    return pd.read_csv(f, dtype=str, encoding="cp949", encoding_errors="replace", **kw)


def number(s):
    return pd.to_numeric(s.str.replace(",", ""), errors="coerce").fillna(0)


def month(s):
    m = re.search(r"(20\d\d)\D?([01]\d)", str(s))
    if not m:
        raise ValueError(f"달을 읽을 수 없음: {s!r}")
    return f"{m[1]}-{m[2]}"


def population(path):
    """동마다 성별 · 열 살 단위 주민등록 인구. (달, 표)"""
    d = read_csv(path)
    d.columns = [c.replace(" ", "") for c in d.columns]
    out = pd.DataFrame({"dong": d["행정기관코드"].str[:8], "sido": d["시도명"], "sigungu": d["시군구명"], "name": d["읍면동명"],
                        "total": number(d["계"]), "male": number(d["남자"]), "female": number(d["여자"])})
    for sex, tag in (("남자", "m"), ("여자", "f")):
        band = {a: 0 for a in AGES}
        for c in d.columns:
            m = re.fullmatch(r"(\d+)세(이상)?" + sex, c)
            if m:
                band[AGES[min(int(m[1]) // 10, 10)]] += number(d[c])
        for a, v in band.items():
            out[f"{tag}_{a}"] = v
    ages = out.filter(regex="^[mf]_").sum(axis=1)
    if out["dong"].duplicated().any() or (ages != out["total"]).mean() > 0.01:
        raise ValueError("인구 파일의 꼴이 다름(동이 겹치거나 나이별 합이 계와 다름)")
    num = out.columns[4:]
    out[num] = out[num].astype(int)
    return month(d["기준연월"].iloc[0]), out


STORE = {"상가업소번호": "id", "상호명": "store", "상권업종대분류명": "big", "상권업종중분류코드": "mid_code",
         "상권업종중분류명": "mid", "행정동코드": "dong", "도로명주소": "addr"}


def stores(path):
    """전국 가게 목록. (달, 표) — 가게마다 한 줄"""
    parts, months = [], set()
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            ym = re.findall(r"20\d{4}", n)
            if n.lower().endswith(".csv") and ym:  # 달이 안 적힌 것은 가게 목록이 아니라 안내문(2023년 파일의 「파일열람방법.csv」)
                months.add(month(ym[-1]))
                with z.open(n) as f:
                    parts.append(read_csv(f, usecols=list(STORE)).rename(columns=STORE))
    if len(months) != 1:
        raise ValueError(f"한 분기 파일이 아님: {sorted(months)}")
    d = pd.concat(parts, ignore_index=True)
    d["dong"] = d["dong"].str[:8]
    if d["id"].duplicated().any() or len(d) < 1_000_000:
        raise ValueError(f"가게 파일의 꼴이 다름({len(d)}줄)")
    return months.pop(), d


def store_table(now, before=None):
    """동 × 업종 중분류의 가게 수. before(앞 분기)가 있으면 목록에 새로 든 수 · 빠진 수.

    번호만 바뀐 가게가 많아(2026년 2→3분기에 빠진 212,048곳 중 58,714곳) 상호와 주소가 같으면 같은 가게로 본다.
    그래도 「빠짐」은 폐업과 같지 않다. 자료를 다시 정리한 것도 섞인다.
    """
    by = ["dong", "big", "mid_code", "mid"]
    out = now.groupby(by).size().rename("stores").to_frame()
    if before is not None:
        gone, new = before[~before["id"].isin(now["id"])], now[~now["id"].isin(before["id"])]
        key = lambda d: d["store"].fillna("") + "|" + d["addr"].fillna("")
        kg, kn = key(gone), key(new)
        gone, new = gone[~kg.isin(set(kn))], new[~kn.isin(set(kg))]
        # 동 코드가 바뀌었으면 남은 가게가 가장 많이 옮겨 간 코드로 맞춘다
        both = before[["id", "dong"]].merge(now[["id", "dong"]], on="id")
        to = both.groupby("dong_x")["dong_y"].agg(lambda s: s.value_counts().index[0])
        gone = gone.assign(dong=gone["dong"].map(to).fillna(gone["dong"]))
        out = out.join(new.groupby(by).size().rename("listed_new"), how="outer")
        out = out.join(gone.groupby(by).size().rename("listed_gone"), how="outer")
    return out.fillna(0).astype(int).reset_index()


def work(path):
    """국민연금 가입 사업장. (달, 동 표, 시군구 × 업종 표)

    2025년 7월부터 법인 3명 이상 · 개인 10명 이상 사업장만 담겨 그 앞과 바로 견줄 수 없다.
    """
    d = read_csv(path)
    d.columns = [re.sub(r"\s.*", "", c.strip()) for c in d.columns]
    d["dong"] = d["고객행정동주소코드"].str[:8]
    d["sigungu_code"] = d["고객법정동주소코드"].str[:5]
    d["industry"], d["industry_name"] = d["사업장업종코드"], d["사업장업종코드명"]
    live = d["사업장가입상태코드"] == "1"
    d["workplaces"] = live.astype(int)
    d["members"], d["pension_won"] = number(d["가입자수"]).where(live, 0), number(d["당월고지금액"]).where(live, 0)
    d["joined"], d["left"] = number(d["신규취득자수"]), number(d["상실가입자수"])
    num = ["workplaces", "members", "pension_won", "joined", "left"]
    if d["members"].sum() < 5_000_000:
        raise ValueError("사업장 파일의 꼴이 다름(가입자 합이 너무 적음)")
    table = lambda by: d.groupby(by)[num].sum().astype("int64").reset_index()
    return month(d["자료생성년월"].iloc[0]), table(["dong"]), table(["sigungu_code", "industry", "industry_name"])


def latest(pop, store, job):
    """가장 최근 인구 · 가게 · 일자리를 동마다 한 줄로."""
    big = store.pivot_table(index="dong", columns="big", values="stores", aggfunc="sum", fill_value=0).add_prefix("가게_")
    big.insert(0, "가게", big.sum(axis=1))
    out = pop.merge(big.reset_index(), on="dong", how="left").merge(job, on="dong", how="left")
    num = out.columns[4:]
    out[num] = out[num].fillna(0).astype("int64")
    return out
