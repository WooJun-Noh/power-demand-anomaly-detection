"""작은 신호가 먼저 나타나고 커져 결과로 이어지는 순서를 찾는다. 다달이 나오는 지표끼리 무엇이 무엇보다 몇 달 먼저 움직이는지 본다.

    python -W ignore -m part6_ahead.early pairs --store <data 브랜치> --flows <릴리스 news-titles를 받은 폴더> --clues <clues 브랜치> [--more 달표.parquet ...] --out pairs.csv

재는 법
- 지표마다 석 달 평균이 한 해 전보다 얼마나 변했는지를 쓴다. 철마다 오르내리는 것이 지워진다. 비율(%)과 설문은 뺀 값, 나머지는 로그로 잰다.
- y의 앞으로 h달의 변화를, y 자신의 지금 값과 요즘 방향으로 먼저 설명하고, 남은 것을 x의 요즘 방향이 설명하는지 본다. y가 스스로 이어지는 것을 x가 앞선다고 잘못 읽지 않으려는 것이다.
- x는 그달에 실제로 알 수 있던 값만 쓴다(발표가 늦는 달 수만큼 늦춘다).
- 짝이 많으면 우연히 앞서 보이는 짝이 반드시 나온다. 그래서 앞 기간(PICK까지)에서 고르고 뒤 기간에서 같은 쪽으로 다시 나오는 것만 남긴다. 그래도 남을 우연의 수는 x를 여러 해씩 밀어 짝을 일부러 어긋나게 한 자료에 똑같이 해 보고 센다(luck).
gain은 모은 신호를 더하면 오차가 실제로 줄어드는지 잰다.
merged는 짝 하나하나가 아니라 작은 신호를 모두 모은 것이 앞날을 말해 주는지 잰다.
앞선다는 것은 원인이라는 뜻이 아니다. 둘 다 다른 것에 끌려 움직였을 수도 있다.
"""

import argparse
import json
from functools import partial as partial_
from pathlib import Path

import numpy as np
import pandas as pd

PICK = "2017-12"  # 여기까지로 고르고, 그 뒤로 확인한다
AHEAD = (3, 6, 12)
LATE = {"수출": 0, "수입": 0, "환율": 0, "물가": 0, "가계 연체율": 2, "기업 연체율": 2, "카드 연체율": 2,
        **dict.fromkeys(("집값", "서울 아파트값", "전세값", "서울 전세값", "두바이유", "천연가스", "석탄", "밀", "철광석", "구리", "금", "미국 주가", "중국 주가", "일본 주가", "독일 주가", "한국 긴 금리", "한국 짧은 금리", "미국 긴 금리", "일본 긴 금리"), 0),
        **dict.fromkeys(("주택 인허가", "수도권 미분양", "아파트 실거래가", "서울 실거래가", "전기 사용", "공장 전기", "서비스업 전기", "은행 주택대출", "비은행 주택대출"), 2)}  # 그달의 값을 다음 달 초까지 아는 것은 0, 두 달 늦는 것은 2, 나머지는 한 달 늦춘다
RATE = ("률", "율", "금리", "심리", "전망", "전세가율")


def months(v):
    """{'200501': 값} → 달마다의 값"""
    s = pd.Series({pd.Period(f"{k[:4]}-{k[4:]}", "M"): x for k, x in v.items() if x is not None}, dtype=float).sort_index()
    return s.reindex(pd.period_range(s.index[0], s.index[-1], freq="M"))


def packed(v):
    return pd.Series(v[1], pd.period_range(f"{v[0][:4]}-{v[0][4:]}", periods=len(v[1]), freq="M"), dtype=float)


def open_(store, clues, more=()):
    """달 × 지표의 표. 공개된 것만 읽고, more로 준 표(달을 줄로, 지표를 칸으로)를 옆에 붙인다."""
    ask = lambda n: json.loads((Path(store) / f"ask/{n}.json").read_text(encoding="utf-8"))
    f, long, rates, d = ask("figures")["지표"], ask("long"), ask("rates")["달"], {}
    for k in ("실업률", "청년 실업률", "고용률", "취업자", "자영업자", "가계대출", "미분양", "땅값", "전세가율", "실업급여", "온라인쇼핑"):
        d[k] = months(f[k]["전국"])
    for k in ("대출", "예금"):
        if k in rates:
            d[f"{k} 금리"] = months(rates[k])
    d["환율"], d["수출"], d["수입"], d["물가"] = packed(long["환율"]["달러"]), packed(long["무역"]["수출"]), packed(long["무역"]["수입"]), packed(long["물가"]["총지수"])
    for k in ("농축수산물", "경유", "전세", "월세"):
        if k in long["물가"]:
            d[f"{k} 물가"] = packed(long["물가"][k])
    mood = pd.read_parquet(Path(clues) / "mood.parquet")
    mood.index = pd.DatetimeIndex(mood.index).to_period("M")
    mood = mood.groupby(level=0).last()
    for k in ("뉴스심리", "소비심리", "집값 전망", "금리 전망", "물가 전망", "업황 전망", "제조업 전망", "수출 전망", "원자재값 전망", "판매값 전망", "신규수주 전망"):
        d[f"{k}" if "전망" in k or "심리" in k else k] = mood[k].dropna()
    t = pd.DataFrame(d)
    for m in more:
        x = pd.read_parquet(m)
        x.index = pd.PeriodIndex(x.index, freq="M")
        t = t.join(x, how="outer")
    return t[t.index >= "2000-01"]


# 한국은행의 표(flows_nums.py early)에서 쓸 지표. 짝을 재 보기 전(2027-01-02)에 골랐다: 표마다 전체를 뜻하는 것과, 이름만 보아 먼저 움직일 만한 것. 이름: (표 번호, 항목의 꼴, 둘째의 꼴)
PICKS = {
    "선행지수": ("901Y067", "선행지수순환변동치", ""), "동행지수": ("901Y067", "동행지수순환변동치", ""), "경제심리": ("513Y001", "순환변동치", ""),
    "지금 경기 심리": ("511Y002", "현재경기판단CSI", ""), "앞날 경기 심리": ("511Y002", "향후경기전망CSI", ""), "쓸 돈 심리": ("511Y002", "^소비지출전망CSI", ""), "일자리 심리": ("511Y002", "취업기회전망CSI", ""), "빚 심리": ("511Y002", "가계부채전망CSI", ""),
    "제조업 체감": ("512Y013", "^제 조 업", ""), "서비스업 체감": ("512Y013", "^서비스업", ""), "수출기업 체감": ("512Y013", "^수출기업", ""), "내수기업 체감": ("512Y013", "^내수기업", ""), "대기업 체감": ("512Y013", "^대 기 업", ""), "중소기업 체감": ("512Y013", "^중소기업", ""),
    "가계 연체율": ("901Y054", "^가계대출", "은행전체"), "기업 연체율": ("901Y054", "^기업대출", "은행전체"), "카드 연체율": ("901Y054", "^신용카드", "은행전체"),
    "코스피 시가총액": ("901Y014", "^KOSPI_시가총액", ""), "코스닥 시가총액": ("901Y014", "^KOSDAQ_시가총액", ""), "코스피 거래대금": ("901Y014", "^KOSPI_거래대금 일평균", ""), "코스닥 거래대금": ("901Y014", "^KOSDAQ_거래대금 일평균", ""),
    "투자자 예탁금": ("901Y056", "투자자 예탁금", ""), "빚내서 산 주식": ("901Y056", "신용융자", ""), "주식 미수금": ("901Y056", "위탁매매 미수금", ""), "외국인 순매수": ("901Y055", r"^외국인\(순매수\)", "거래대금"), "개인 순매수": ("901Y055", r"^개인\(순매수\)", "거래대금"),
    "소매판매": ("901Y100", "^총지수$", "불변"), "내구재 판매": ("901Y100", "^내구재", "불변"), "옷 판매": ("901Y100", "^의복", "불변"), "백화점 판매": ("901Y098", "^백화점", "불변"), "편의점 판매": ("901Y098", "^편의점", "불변"), "승용차 판매": ("901Y100", "^승용차", "불변"),
    "전산업 생산": ("901Y033", "^전산업", "원계열"), "광공업 생산": ("901Y033", "^광공업", "원계열"), "건설업 생산": ("901Y033", "^건설업", "원계열"), "음식점업": ("901Y038", "^음식점 및 주점업", ""), "숙박업": ("901Y038", "^숙박업", ""), "화물 운송업": ("901Y038", "^도로 화물 운송업", ""), "인력공급업": ("901Y038", "^고용알선", ""), "학원": ("901Y038", "^학원", ""), "광고업": ("901Y038", "^광고업", ""),
    "가동률": ("901Y025", "제조업", ""), "재고율": ("901Y026", "제조업", ""), "설비투자": ("901Y066", "^원지수", ""),
    # 아래는 표가 늦게 들어와 같은 날 나중에 골랐다. 항목의 이름과 시작한 해만 보고 골랐다(2010년 뒤에 시작한 표는 고르는 기간이 짧아 뺐다)
    "기계 수주": ("901Y018", r"^총수주액\(선박제외\)", ""), "건설 수주": ("901Y020", "^총수주액$", ""), "주택 수주": ("901Y020", "^주택$", ""), "공공 건설 수주": ("901Y020", "^공공부문", ""), "건설 기성": ("901Y104", "^총기성액", "^불변$"), "주택 인허가": ("901Y105", "^전국", ""), "수도권 미분양": ("901Y074", "^수도권", ""),
    "집값": ("901Y062", "^총지수$", ""), "서울 아파트값": ("901Y062", r"^아파트\(서울\)", ""), "전세값": ("901Y063", "^총지수$", ""), "서울 전세값": ("901Y063", r"^아파트\(서울\)", ""), "아파트 실거래가": ("901Y089", "^전국", ""), "서울 실거래가": ("901Y089", "^서울", ""),
    "고용보험 든 사람": ("901Y083", "^합계", ""), "제조업 고용": ("901Y083", "^제조업", ""), "건설업 고용": ("901Y083", "^건설업", ""), "숙박 음식 고용": ("901Y083", "^숙박 및", ""), "전기 사용": ("901Y019", "^총사용량", ""), "공장 전기": ("901Y019", "^제조업", ""), "서비스업 전기": ("901Y019", "^서비스업", ""),
    "두바이유": ("902Y003", "Dubai", ""), "천연가스": ("902Y003", "^천연가스", ""), "석탄": ("902Y003", "^유연탄", ""), "밀": ("902Y003", "^소맥", ""), "철광석": ("902Y003", "^철광석", ""), "구리": ("902Y003", "^구리", ""), "금": ("902Y003", "^금$", ""),
    "미국 주가": ("902Y002", "^미국", ""), "중국 주가": ("902Y002", "^중국", ""), "일본 주가": ("902Y002", "^일본", ""), "독일 주가": ("902Y002", "^독일", ""), "한국 긴 금리": ("902Y023", "^장기", "^한국"), "한국 짧은 금리": ("902Y023", "^단기", "^한국"), "미국 긴 금리": ("902Y023", "^장기", "^미국"), "일본 긴 금리": ("902Y023", "^장기", "^일본"),
    "교역조건": ("403Y005", "^순상품", ""), "은행 주택대출": ("151Y005", "^주택관련대출-예금은행", ""), "비은행 주택대출": ("151Y005", "^주택관련대출-비은행", ""), "신협 대출 금리": ("121Y007", "^신협", ""),
}


def official(folder, picks=None):
    """한국은행의 표들 → 달 × 지표. 받지 못한 표의 것은 뺀다. 한 이름에 여러 줄이 걸리면 그 지표를 쓰지 않는다(고른 꼴이 잘못된 것이다)."""
    out, tables = {}, {}
    for name, (code, item, second) in (picks or PICKS).items():
        f = Path(folder) / f"early_{code}.parquet"
        if not f.exists():
            continue
        d = tables.setdefault(code, pd.read_parquet(f))
        d = d[d["항목"].str.contains(item) & d["둘째"].str.contains(second)]
        if d.empty or d.duplicated("달").any():
            print(f"{name}: 걸린 것 {d[['항목', '둘째', '셋째']].drop_duplicates().to_numpy().tolist()[:5]}")
            continue
        out[name] = pd.Series(d["값"].to_numpy(), pd.PeriodIndex(d["달"].str[:4] + "-" + d["달"].str[4:], freq="M")).sort_index()
    return pd.DataFrame(out)


def move(s):
    """한 해 전보다 얼마나 변했나(석 달 평균끼리). 지표가 보통 흔들리는 크기로 나눈다."""
    v = s.rolling(3).mean() if s.name.endswith(RATE) or (s.dropna() <= 0).any() else np.log(s.rolling(3).mean())
    g = v.diff(12)
    return g / g[g.index <= PICK].std()


def known(s):
    """그달 말에 알 수 있던 값. 모르는 지표는 한 달 늦게 나온다고 본다."""
    return s.shift(LATE.get(s.name, 1))


def table(d):
    """{이름: (변화 g, 그달에 알 수 있던 요즘 방향 k)}"""
    out = {}
    for c in d:
        g = move(d[c])
        if g[g.index <= PICK].count() >= 72 and g[g.index > PICK].count() >= 60:
            out[c] = g, known(g - g.shift(3))
    return out


def rest(y, h):
    """y의 앞으로 h달의 변화 가운데 y 자신으로 설명되지 않는 것. 앞뒤 기간을 따로 맞춘다. 같은 것을 x에서도 빼기 위해 쓴 칸도 준다."""
    g, _ = y
    Z = pd.DataFrame({"지금": known(g.rename("y")), "방향": known((g - g.shift(3)).rename("y")), "방향2": known((g.shift(3) - g.shift(6)).rename("y"))})
    return g.shift(-h) - g, Z


def partial(t, Z, x):
    """(상관, 겹치는 것을 감안한 t값, 줄 수). Z로 설명되는 것을 양쪽에서 뺀다."""
    q = np.isfinite(t) & np.isfinite(x) & np.isfinite(Z).all(1)
    if q.sum() < 48:
        return 0., 0., int(q.sum())
    A = np.column_stack([np.ones(q.sum()), Z[q]])
    out = [v[q] - A @ np.linalg.lstsq(A, v[q], rcond=None)[0] for v in (t, x)]
    a, b = (v / (v.std() + 1e-12) for v in out)
    return float((a * b).mean()), a, b


def sure(a, b, lag):
    u = a * b
    r, v, n = u.mean(), u - u.mean(), len(u)
    var = (v @ v + 2 * sum((1 - k / (lag + 1)) * (v[k:] @ v[:-k]) for k in range(1, lag + 1))) / n
    return r / np.sqrt(max(var, 1e-9) / n)


def judge(d, slide=0, least=2.5, again=1.65):
    """짝마다 (x, y, h, 앞 기간의 상관과 t, 뒤 기간의 상관과 t, 남았나). slide를 주면 x를 그만큼 돌려 일부러 어긋나게 한다."""
    made, rows = table(d), []
    at = d.index
    first, last = at <= PICK, at > PICK
    for yn, y in made.items():
        for h in AHEAD:
            t, Z = rest(y, h)
            tv, Zv = t.reindex(at).to_numpy(), Z.reindex(at).to_numpy()
            tv1 = np.where(at + h <= pd.Period(PICK, "M"), tv, np.nan)  # 고를 때 뒤 기간의 값을 미리 보지 않게
            for xn, x in made.items():
                if xn == yn or kin(xn, yn):
                    continue
                k = x[1].reindex(at)
                if slide:
                    v = k.dropna()
                    k = pd.Series(np.roll(v.to_numpy(), slide), v.index).reindex(at)
                k = k.to_numpy()
                got = []
                for q, goal in ((first, tv1), (last, tv)):
                    r = partial(goal[q], Zv[q], k[q])
                    got.append((r[0], sure(r[1], r[2], h + 2)) if not np.isscalar(r[1]) else (0., 0.))
                (r1, t1), (r2, t2) = got
                rows.append((xn, yn, h, r1, t1, r2, t2, abs(t1) >= least, abs(t1) >= least and r1 * r2 > 0 and abs(t2) >= again))
    return pd.DataFrame(rows, columns=["먼저", "나중", "달", "앞 상관", "앞 t", "뒤 상관", "뒤 t", "고름", "남음"])


SAME = [("실업률", "청년 실업률", "고용률", "취업자", "실업급여"), ("업황 전망", "제조업 전망", "신규수주 전망", "수출 전망", "제조업 체감", "서비스업 체감", "수출기업 체감", "내수기업 체감", "대기업 체감", "중소기업 체감", "경제심리"), ("소비심리", "경제심리", "지금 경기 심리", "앞날 경기 심리", "쓸 돈 심리", "일자리 심리"),
        ("선행지수", "동행지수"), ("가계 연체율", "기업 연체율", "카드 연체율"), ("코스피 시가총액", "코스닥 시가총액", "투자자 예탁금", "빚내서 산 주식", "주식 미수금"), ("코스피 거래대금", "코스닥 거래대금"), ("외국인 순매수", "개인 순매수"), ("소매판매", "내구재 판매", "승용차 판매", "옷 판매", "백화점 판매"), ("전산업 생산", "광공업 생산", "동행지수", "가동률"), ("음식점업", "숙박업"), ("대출 금리", "예금 금리", "신협 대출 금리", "한국 긴 금리", "한국 짧은 금리"), ("물가", "농축수산물 물가", "경유 물가"), ("전세 물가", "월세 물가", "전세값", "서울 전세값"),
        ("건설 수주", "주택 수주", "공공 건설 수주"), ("미분양", "수도권 미분양"), ("집값", "서울 아파트값", "아파트 실거래가", "서울 실거래가"), ("취업자", "고용률", "고용보험 든 사람", "제조업 고용", "건설업 고용", "숙박 음식 고용"), ("전기 사용", "공장 전기", "서비스업 전기"), ("가계대출", "은행 주택대출", "비은행 주택대출"), ("두바이유", "경유 물가")]


def kin(a, b):
    """같은 것을 조금 달리 잰 짝. 앞서는 것이 나와도 뜻이 없다."""
    return any(a in s and b in s for s in SAME) or " " in a and " " in b and a.split()[0] == b.split()[0] and a.split()[0] == "가게"


def merged(d, slide=0):
    """작은 신호 여럿을 모았을 때. y마다 앞 기간에서 잰 상관을 무게로 모든 지표의 요즘 방향을 더하고, 그 합이 뒤 기간에서 y의 앞날을 설명하는지 본다. 뚜렷한 것만 고르지 않고 약한 것도 모두 넣는다."""
    made, at, rows = table(d), d.index, []
    first, last = at <= PICK, at > PICK
    K = {n: x[1].reindex(at) for n, x in made.items()}
    K = {n: (k - k[first].mean()) / k[first].std() for n, k in K.items()}
    for yn, y in made.items():
        for h in AHEAD:
            t, Z = rest(y, h)
            tv, Zv = t.reindex(at).to_numpy(), Z.reindex(at).to_numpy()
            tv1, s, n = np.where(at + h <= pd.Period(PICK, "M"), tv, np.nan), np.zeros(len(at)), 0
            for xn, k in K.items():
                if xn == yn or kin(xn, yn):
                    continue
                k = k.to_numpy()
                if slide:
                    q = np.isfinite(k)
                    k = k.copy()
                    k[q] = np.roll(k[q], slide)
                r = partial(tv1[first], Zv[first], k[first])[0]
                s, n = s + r * np.nan_to_num(k).clip(-3, 3), n + 1
            r = partial(tv[last], Zv[last], s[last])
            lamps = (s[last] - np.nanmean(s[first])) / np.nanstd(s[first])
            rows.append((yn, h, n, r[0], sure(r[1], r[2], h + 2) if not np.isscalar(r[1]) else 0., *low(tv[last], lamps)))
    return pd.DataFrame(rows, columns=["나중", "달", "모은 수", "뒤 상관", "뒤 t", "나쁜 쪽일 때", "그 밖"])


def gain(d, slide=0, h=3, trust=(.25, .5, 1.)):
    """모은 신호를 더하면 뒤 기간의 오차가 줄어드나. y 자신만으로 한 것의 몇 배인지를, 신호를 얼마나 믿을지(trust)마다 낸다. 맞추는 것은 모두 앞 기간에서만 한다."""
    made, at, rows = table(d), d.index, []
    first, last = at <= PICK, at > PICK
    K = {n: x[1].reindex(at) for n, x in made.items()}
    K = {n: ((k - k[first].mean()) / k[first].std()).to_numpy().copy() for n, k in K.items()}
    if slide:
        for k in K.values():
            q = np.isfinite(k)
            k[q] = np.roll(k[q], slide)
    for yn, y in made.items():
        t, Z = rest(y, h)
        tv, Zv = t.reindex(at).to_numpy(), Z.reindex(at).to_numpy()
        tv1, ok = np.where(at + h <= pd.Period(PICK, "M"), tv, np.nan), np.isfinite(Zv).all(1)
        s = sum((partial(tv1[first], Zv[first], k[first])[0] * np.nan_to_num(k).clip(-3, 3) for n, k in K.items() if n != yn and not kin(n, yn)), np.zeros(len(at)))
        q, A = first & np.isfinite(tv1) & ok, np.column_stack([np.ones(len(at)), Zv])
        miss, u = (v - A @ np.linalg.lstsq(A[q], v[q], rcond=None)[0] for v in (tv, s))
        b, q = (u[q] @ miss[q]) / (u[q] @ u[q] + 1e-12), last & np.isfinite(tv) & ok
        rows.append((yn, *(np.abs(miss[q] - c * b * u[q]).mean() / np.abs(miss[q]).mean() for c in trust)))
    return pd.DataFrame(rows, columns=["나중", *trust]).set_index("나중")


TRUST = .25  # 모은 신호가 말하는 것의 얼마만큼만 옮기나
NOTES = ["낸 날", "무엇", "때", "낸 값", "고친 값", "답"]


def taught(e, K, h=3, least=60):
    """e(못 맞힌 나머지)를 모은 신호로 설명한 값. 무게는 PICK까지의 답으로만 배운다. K는 달 × 지표의 그달에 알 수 있던 요즘 방향."""
    at = K.index
    y, V = e.reindex(at).to_numpy(float), K.to_numpy(float)
    q = (at + h <= pd.Period(PICK, "M")) & np.isfinite(y)
    if q.sum() < least:
        return pd.Series(np.nan, at)
    V = V[:, np.isfinite(V[q]).sum(0) >= 48]
    V = V[:, np.nanstd(V[q], 0) > 0]
    Z, v = np.nan_to_num((V - np.nanmean(V[q], 0)) / np.nanstd(V[q], 0)).clip(-3, 3), y[q] - y[q].mean()
    s = Z @ ((Z[q] - Z[q].mean(0)).T @ v / q.sum() / v.std())
    s = s - s[q].mean()
    return pd.Series((s[q] @ v) / (s[q] @ s[q]) * s, at)


def homes_left(price, h=3):
    """서울 아파트 실거래가지수의 앞으로 h달의 변화(%) 가운데 제 지난 움직임으로 설명되지 않는 것. 집값 모델은 2016년부터의 예측만 있어, 신호의 무게는 더 긴 이 지수로 배운다."""
    g = 100 * np.log(price.rolling(3).mean())
    y, past = g.shift(-h) - g, pd.DataFrame({j: (g - g.shift(j)).shift(2) for j in (3, 12)})
    q = (g.index + h <= pd.Period(PICK, "M")) & y.notna() & past.notna().all(axis=1)
    A = np.column_stack([np.ones(len(g)), past])
    return y - A @ np.linalg.lstsq(A[q], y[q].to_numpy(), rcond=None)[0]


def watch(d, homes, guesses, path, today):
    """모은 신호로 고친 석 달 뒤의 값을 미리 적어 두고(적은 값은 고치지 않는다) 답이 나오면 고치지 않은 것과 견준다. 예측에는 쓰지 않는다. homes는 ask/homes_ahead.json, guesses는 flows_lines.guesses의 것."""
    K = pd.DataFrame({n: x[1] for n, x in table(d).items()}).reindex(d.index)
    old = pd.read_csv(path, dtype={"때": str}) if Path(path).exists() else pd.DataFrame(columns=NOTES)
    seen, new, real = set(zip(old["무엇"], old["때"], strict=True)), [], {}
    fix = taught(homes_left(d["서울 실거래가"]), K)
    for k, v in homes["시도"].items():
        new.append((f"{k} 집값", homes["기준"], v[0], fix.get(pd.Period(homes["기준"], "M"))))
    for r in homes["지난 예측"]:
        real |= {(f"{k} 집값", r["기준"]): v[1] for k, v in r.items() if k != "기준"}
    for k, g in guesses.items():
        g = g[g["h"] == 3].set_index("t")
        fix = taught(g["답"] - g["낸 값"], K)
        new += [(k, str(t), v, fix.get(t)) for t, v in g["낸 값"][g["답"].isna()].items()]
        real |= {(k, str(t)): v for t, v in g["답"].dropna().items()}
    rows = [(today, k, t, v, v + TRUST * f, np.nan) for k, t, v, f in new if (k, t) not in seen and f is not None and np.isfinite(f)]
    out = pd.concat([x for x in (old, pd.DataFrame(rows, columns=NOTES)) if len(x)], ignore_index=True) if rows or len(old) else old
    out["답"] = [v if pd.notna(v) else real.get(k, np.nan) for v, k in zip(out["답"], zip(out["무엇"], out["때"], strict=True), strict=True)]
    out.to_csv(path, index=False, encoding="utf-8", float_format="%.5f")
    a, b = ((out["답"] - out[c]).abs() for c in ("낸 값", "고친 값"))
    print(f"모은 신호로 고쳐 적어 둔 것 {len(out)}개(새로 {len(rows)}개), 답이 나온 것 {int(a.notna().sum())}개, 그 가운데 나아진 것 {int((b < a).sum())}개")
    return out


def low(t, s):
    """모은 신호가 아래쪽(한 편차 아래)일 때와 그 밖일 때, y가 앞으로 나빠진 정도의 평균."""
    q = np.isfinite(t)
    a, b = q & (s < -1), q & (s >= -1)
    return (float(t[a].mean()) if a.sum() >= 6 else np.nan), (float(t[b].mean()) if b.sum() >= 6 else np.nan)


def luck(d, what, times=20, seed=0):
    """짝을 일부러 어긋나게 한 자료에 똑같이 한 결과들. 진짜로 남은 수와 견준다."""
    from joblib import Parallel, delayed
    return Parallel(-1)(delayed(what)(d, slide=int(k)) for k in np.random.default_rng(seed).integers(30, 150, times))


def small_first(folder, lang="ko", weeks=1):
    """적게 다뤄진 기사가 먼저 늘고 널리 다뤄진 기사가 뒤따르는가, 아니면 거꾸로인가. 흐름마다 주마다의 수를 로그로 바꾸고, 다음 주의 한쪽을 이번 주의 두 쪽으로 어림했을 때 다른 쪽의 몫을 낸다.

    → 흐름마다 (적은 것 → 널리, 그 t, 널리 → 적은 것, 그 t). 전체 기사 수의 움직임과 해마다의 철은 빼고 본다."""
    d = pd.concat([pd.read_parquet(f) for f in sorted(Path(folder).glob(f"days_{lang}_*.parquet"))], ignore_index=True)
    d["주"] = pd.to_datetime(d["날"]).dt.to_period("W-SUN").dt.start_time
    d["널리"] = d["수"] - d["드문수"]
    flat = {k: d.pivot_table(index="주", columns="흐름", values=k, aggfunc="sum").asfreq("7D") for k in ("수", "드문수", "널리")}
    whole = flat["수"]["전체"]
    good = whole > whole.median() * .3
    out = {}
    for k in flat["수"].columns.drop("전체"):
        a, b = (np.log1p(flat[c][k].fillna(0)) - np.log(whole) for c in ("드문수", "널리"))
        if flat["수"][k].mean() < 20:
            continue
        a, b = (v.where(good) - v.where(good).rolling(53, center=True, min_periods=26).mean() for v in (a, b))
        row = []
        for x, y in ((a, b), (b, a)):
            t = pd.DataFrame({"x": x / x.std(), "y": y / y.std(), "뒤": (y / y.std()).shift(-weeks)}).dropna()
            X = np.c_[np.ones(len(t)), t["x"], t["y"]]
            w, *_ = np.linalg.lstsq(X, t["뒤"], rcond=None)
            e = t["뒤"] - X @ w
            row += [w[1], w[1] / np.sqrt(e.var() * np.linalg.inv(X.T @ X)[1, 1])]
        out[k] = row
    return pd.DataFrame(out, index=["적은 것 → 널리", "t", "널리 → 적은 것", "t "]).T


# 주식 시장에 나쁜 쪽(결과를 보기 전인 2027-01-02에 적음). +는 강해지는 것이, -는 약해지는 것이 나쁜 쪽이다
BAD = {"미국 금리": 1, "한국 금리": 1, "물가": 1, "환율": 1, "국제 유가": 1, "중동 정세": 1, "전염병": 1, "미국 관세와 무역 협상": 1, "미국과 중국의 다툼": 1, "남북 관계": 1, "선거와 정국": 1, "은행과 빚의 위험": 1, "부동산 PF와 건설 위기": 1, "경기와 성장": -1, "증시로 드는 돈": -1, "메모리 값": -1, "중국 경기와 부양책": -1}


def pile(flows, close, lang="ko", begin="2020-07-01", end="2024-12-31"):
    """작은 변동이 여럿 겹친 때 뒤에 시장이 더 흔들리거나 내리는가. 날마다 조금 세진(평소 흔들림의 0.7~2배) 흐름의 수, 크게(2배 넘게) 세진 흐름의 수, 그 가운데 나쁜 쪽인 것의 수를 센다.

    → 셈마다 뒤따른 코스피(21일 · 63일의 등락, 그 크기, 그 사이 가장 많이 내린 폭)와의 차례 상관과, 때를 돌려 맞춘 것보다 큰 비율."""
    from .flows_check import strength
    p, rows = np.log(close), []
    after_ = {}
    for h in (21, 63):
        r = p.shift(-h) - p
        after_ |= {(h, "등락"): r, (h, "움직인 크기"): r.abs(), (h, "가장 많이 내린 폭"): p - p[::-1].rolling(h, min_periods=h).min()[::-1].shift(-1)}
    when = (p.index >= begin) & (p.index <= end)
    for part in ("", "사실", "드문", "일"):
        v = strength(flows, lang, p.index, part)["tone21"].set_axis(p.index)
        bad = pd.DataFrame({k: v[k] * sign for k, sign in BAD.items()})
        sums = {"조금 세지거나 약해진 흐름": ((v.abs() > .7) & (v.abs() <= 2)).sum(axis=1), "크게 세지거나 약해진 흐름": (v.abs() > 2).sum(axis=1), "나쁜 쪽으로 조금": ((bad > .7) & (bad <= 2)).sum(axis=1), "나쁜 쪽으로 모두": (bad > .7).sum(axis=1), "나쁜 쪽의 합": bad.sum(axis=1)}
        for name, s in sums.items():
            for (h, what), y in after_.items():
                d = pd.DataFrame({"s": s, "y": y})[when].dropna().rank().to_numpy()
                c = np.corrcoef(d.T)[0, 1]
                turn = np.array([np.corrcoef(np.roll(d[:, 0], k), d[:, 1])[0, 1] for k in range(63, len(d) - 63, 7)])
                half = len(d) // 2
                rows.append({"기사": part or "모두", "센 것": name, "뒤": h, "무엇": what, "상관": c, "우연보다 큰 비율": (turn < c).mean(), "앞": np.corrcoef(d[:half].T)[0, 1], "뒤쪽": np.corrcoef(d[half:].T)[0, 1]})
    return pd.DataFrame(rows)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["pairs", "merged", "gain", "watch"])
    p.add_argument("--store", type=Path, required=True)
    p.add_argument("--clues", type=Path, required=True)
    p.add_argument("--more", type=Path, nargs="*", default=())
    p.add_argument("--bank", type=Path, help="한국은행의 표(early_번호.parquet)를 받은 폴더")
    p.add_argument("--out", type=Path)
    p.add_argument("--brent", type=Path)
    p.add_argument("--gold", type=Path)
    a = p.parse_args(argv)
    d = open_(a.store, a.clues, a.more)
    if a.bank:
        d = d.join(official(a.bank), how="outer")
    if a.what == "watch":
        from .flows_lines import guesses
        homes = json.loads((a.store / "ask/homes_ahead.json").read_text(encoding="utf-8"))
        watch(d, homes, guesses(a.store, a.brent, a.gold, since="2006-01"), a.out, f"{pd.Timestamp.now(tz='Asia/Seoul'):%Y-%m-%d}")
        return
    if a.what == "merged":
        m, l = merged(d), luck(d, merged)
        for h in AHEAD:
            g, e = m[m["달"] == h], [x[x["달"] == h] for x in l]
            print(f"{h}달 뒤: 모은 신호가 뒤 기간에서 맞는 쪽으로 t 2를 넘은 지표 {(g['뒤 t'] > 2).sum()}/{len(g)}개(어긋나게 하면 {np.mean([(x['뒤 t'] > 2).sum() for x in e]):.1f}개), 상관의 평균 {g['뒤 상관'].mean():.3f}(어긋나게 하면 {np.mean([x['뒤 상관'].mean() for x in e]):.3f} ± {np.std([x['뒤 상관'].mean() for x in e]):.3f})")
        print(m.sort_values("뒤 t", ascending=False).head(40).round(2).to_string(index=False))
        return
    if a.what == "gain":
        for h in AHEAD:
            g, l = gain(d, h=h), luck(d, partial_(gain, h=h))
            print(f"{h}달 뒤의 오차(신호 없이 한 것의 몇 배):", "  ".join(f"{c} 만큼 믿으면 {g[c].mean():.3f}, {(g[c] < 1).sum()}/{len(g)}가지가 줄어듦(어긋나게 하면 {np.mean([x[c].mean() for x in l]):.3f} ± {np.std([x[c].mean() for x in l]):.3f})" for c in g))
            print(g.sort_values(.25).head(25).round(3).to_string())
        return
    j, l = judge(d), luck(d, judge)
    print(f"지표 {len(table(d))}가지, 짝 {len(j)}개. 고른 것 {j['고름'].sum()}개(일부러 어긋나게 하면 {np.mean([x['고름'].sum() for x in l]):.0f}개), 뒤 기간에도 남은 것 {j['남음'].sum()}개(어긋나게 하면 {np.mean([x['남음'].sum() for x in l]):.1f}개)")
    if a.out:
        j.to_csv(a.out, index=False, float_format="%.3f")
    print(j[j["남음"]].sort_values("뒤 t", key=abs, ascending=False).head(60).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
