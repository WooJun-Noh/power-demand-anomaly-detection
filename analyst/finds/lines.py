"""무엇을 훑는지. 한 줄(Line)은 한 가지 값을 때마다 늘어놓은 것이다.

- 모두 이미 화면과 답에 공개한 자료만 쓴다. 공개하지 않기로 한 것(가게 폐업 예측, 카페 생존 등)은 넣지 않는다.
- 아직 끝나지 않은 달과 24시간이 다 차지 않은 날은 뺀다. 덜 찬 값은 늘 특별해 보인다.
- 철을 타는 값은 한 해 전 같은 때와 비교한 변화로 바꾸고, 다달이 들쭉날쭉한 수(출생아, 수출)는 석 달을 더해서 본다(명절이 옮겨 다니는 것도 덜 탄다).
- 집값은 두 때에 모두 팔린 같은 집끼리 비교한 변화만 쓴다. 지수로 내면 새로 지은 집이 섞여 틀어진다.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import holidays
import numpy as np
import pandas as pd

from .. import store
from ..ask import data as ask_data, facts, past, prices, rates, unsold
from ..cards import FUELS

CALL = {"세탁료": "세탁소 요금", "미용료": "미용실 요금", "목욕료": "목욕탕 요금", "이삿짐운송료": "이사 비용", "서적": "책값", "보험서비스료": "보험료", "자동차수리비": "자동차 수리비", "헬스클럽이용료": "헬스장 이용료", "월세": "월세", "전세": "전세", "감기약": "감기약값"}  # 물가표의 품목을 부르는 이름. 답(prices.py)도 알아듣는 말로
INSTEAD = {"월세": "월세 얼마야?", "전세": "서울 전세 얼마나 올랐어?"} | {k: "물가 얼마나 올랐어?" for k in ("국내단체여행비", "해외단체여행비", "약국조제료")}  # 그 품목만 물으면 답하지 못하는 것
OFF = holidays.country_holidays("KR")
SPREAD = 10.0  # 같은 집끼리 비교한 한 해 변화가 집마다 흩어진 정도(%p). 서울 10.1, 부산 8.0(2026-12-31, 집을 반으로 갈라 잼)
MONTH, YEARS5 = 60, 60
OLD = {"M": 3, "D": 3}  # 마지막 값이 이보다 오래됐으면(달, 날) 발견으로 내지 않는다


@dataclass
class Line:
    key: str                 # 「물가|쌀」
    tab: str                 # 첫 화면의 갈래 「경제/장바구니」
    name: str                # 문장에 쓸 이름 「쌀값」
    x: pd.Series             # 때 → 값. 때는 Period("M")나 Timestamp(날)
    unit: str = "%"
    kind: str = "값"         # 값: 그 자체, 변화: 한 해 전보다 몇 %, 차이: 한 해 전보다 몇 %포인트, 그리고 하루에 하나인 것은 words.py가 이름으로 고른다
    what: str = ""           # 근거에 적을 설명 「신규 취급액 평균」
    source: str = ""
    ask: str = ""            # 이어서 물을 질문
    place: str | None = None # 그 동네에만 해당하면 이름
    group: str = ""          # 같은 이야기로 볼 묶음. 한 묶음에서는 두 주에 하나만 말한다
    need: int = MONTH
    far: int = YEARS5
    noise: pd.Series | None = None
    steady: bool = True
    skip: int = 1
    front: bool = True       # 첫 화면(전국)에 낼 수 있는지
    near: bool = False       # 그 동네를 정한 사람에게 보일지
    least: float = 0.0       # 크기가 이보다 작은 변화는 기록이라도 말하지 않는다
    weight: float = 0.0      # 고를 때 더하는 무게
    raw: pd.Series | None = None  # 변화로 바꾸기 앞의 값. 근거에 적는다
    digits: int = 1
    more: dict = field(default_factory=dict)

    @property
    def freq(self):
        return "M" if isinstance(self.x.index, pd.PeriodIndex) else "D"


# 자주 사거나 내는 것만 본다. 사백여 가지를 모두 보면 낯선 품목이 자리를 채운다
GOODS = ("쌀 배추 무 양파 파 마늘 감자 고구마 오이 호박 상추 시금치 토마토 사과 배 귤 포도 복숭아 수박 딸기 바나나 고춧가루 국산쇠고기 수입쇠고기 국산돼지고기 닭고기 달걀 고등어 갈치 오징어 김 라면 국수 두부 빵 떡 우유 치즈 식용유 설탕 소금 "
         "아이스크림 비스킷 스낵과자 초콜릿 김치 즉석식품 냉동식품 편의점도시락 커피 생수 탄산음료 소주 맥주 막걸리 휘발유 경유 등유 전기료 도시가스 상수도료 지역난방비 공동주택관리비 월세 전세 시내버스료 도시철도료 택시료 열차료 "
         "국제항공료 국내항공료 휴대전화료 외래진료비 치과진료비 약국조제료 감기약 담배 화장지 세탁세제 종이기저귀 샴푸 기초화장품 컴퓨터 휴대전화기 TV 냉장고 세탁기 에어컨 소형승용차 중형승용차 RV승용차 자동차수리비 자동차보험료 주차료 보험서비스료 "
         "외식 김밥 자장면 짬뽕 냉면 칼국수 삼겹살(외식) 치킨 피자 햄버거 떡볶이 돈가스 커피(외식) 구내식당식사비 영화관람료 헬스클럽이용료 골프장이용료 PC방이용료 노래방이용료 호텔숙박료 콘도이용료 해외단체여행비 국내단체여행비 "
         "초등학생학원비 중학생학원비 고등학생학원비 사립대학교납입금 산후조리원이용료 미용료 목욕료 세탁료 이삿짐운송료 배송및배달이용료 스트리밍서비스이용료 반려동물용품 서적 침대 소파 운동화 스마트워치").split()
STAPLE = {"쌀", "배추", "달걀", "우유", "라면", "국산돼지고기", "휘발유", "전기료", "도시가스", "월세", "외식", "치킨", "커피(외식)", "컴퓨터", "휴대전화기", "사과", "국산쇠고기", "빵", "양파", "자동차보험료"}
FAMILY = {"사과 배 귤 포도 복숭아 수박 딸기 바나나": "과일", "배추 무 양파 파 마늘 감자 고구마 오이 호박 상추 시금치 토마토": "채소", "김밥 자장면 짬뽕 냉면 칼국수 삼겹살(외식) 치킨 피자 햄버거 떡볶이 돈가스 외식": "외식",
          "컴퓨터 휴대전화기 TV 스마트워치": "전자제품", "휘발유 경유 등유": "기름값", "초등학생학원비 중학생학원비 고등학생학원비": "학원비", "국제항공료 국내항공료 해외단체여행비 국내단체여행비": "여행"}


def periods(d):
    """{「202611」이나 「2026-11」: 값} → 달마다의 줄. 사이에 빈 달은 비워 둔다."""
    s = pd.Series({pd.Period(k if "-" in k else f"{k[:4]}-{k[4:6]}", "M"): v for k, v in d.items() if v is not None}, dtype=float).sort_index()
    return s.asfreq("M") if len(s) else s


def ended(s, today):
    """끝난 달까지만. 마지막 달 뒤가 아니라 가운데가 빈 줄은 빈 뒤부터 쓴다."""
    s = s[s.index < pd.Period(today, "M")]
    gap = np.where(s.isna())[0]
    return s.iloc[gap[-1] + 1:] if len(gap) else s


def rise(s, n=12):
    return (s / s.shift(n) - 1).dropna() * 100


class Room:
    """data 브랜치의 파일을 읽는다. 하나가 없거나 깨져도 나머지 줄은 훑는다."""

    def __init__(self, root, today):
        self.root, self.today, self.lost = Path(root), today, []

    def read(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def lines(self):
        out = []
        for f in (goods, stats, sides, towns, loans, money, america, births, homes, power, price, fuel, weather, dust, oil):
            try:
                out += [x for x in f(self) if len(x.x) > 1]
            except Exception as err:  # noqa: BLE001
                print(f"::warning::발견: {f.__name__} 줄을 만들지 못함 ({type(err).__name__}: {err})")
                self.lost.append(f.__name__)
        return out


def goods(r):
    sheet, out = prices.Sheet(r.read(prices.SHEET)), []
    for k in GOODS:
        if k not in sheet.at:
            continue
        s = ended(periods(sheet.m(k)), r.today)
        group = next((g for ks, g in FAMILY.items() if k in ks.split()), k)
        out.append(Line(f"물가|{k}", "경제/장바구니" if group in ("과일", "채소") else "경제/일과 물가", CALL.get(k, prices.nice(k)), rise(s), kind="변화", what="소비자물가", source="국가데이터처 소비자물가조사",
                        ask=INSTEAD.get(k) or f"{CALL.get(k, prices.nice(k))} 1년 동안 얼마나 올랐어?", group=f"물가 {group}", weight=.5 if k in STAPLE else 0, far=36 if k in STAPLE else 60, least=0 if k in ("월세", "전세") else 3 if k in STAPLE else 5))
    for k, name in (("총지수", "소비자물가"), ("농축수산물", "농축수산물값")):
        out.append(Line(f"물가|{k}", "경제/일과 물가", name, rise(ended(periods(sheet.m(k)), r.today)), kind="변화", what="소비자물가", source="국가데이터처 소비자물가조사", ask="물가 얼마나 올랐어?", group=f"물가 {k}", weight=1, far=36))
    return out


def stats(r):
    d = r.read("ask/figures.json")["지표"]
    whole = lambda k: ended(periods(d[k]["전국"]), r.today)  # noqa: E731
    out = []

    def add(k, x, tab="경제/일과 물가", name=None, source="국가데이터처", ask=None, **more):
        out.append(Line(f"지표|{k}", tab, name or k, x.dropna(), source=source, ask=ask or f"{k} 알려 줘", group=more.pop("group", k), far=more.pop("far", 36), **more))
    for k in ("실업률", "청년 실업률", "고용률", "청년 고용률", "노인 고용률"):
        s = whole(k)
        add(k, s - s.shift(12), unit="%포인트", kind="차이", what="경제활동인구조사", ask=f"{k} 얼마야?", raw=s, group="일자리", weight=.5)
    for k in ("수출", "수입", "온라인쇼핑"):
        s = whole(k).rolling(3).sum().dropna()
        add(k, rise(s), kind="석 달 변화", name={"온라인쇼핑": "온라인쇼핑으로 산 돈"}.get(k, f"{k}액"), what="석 달을 더한 값", source="관세청" if k != "온라인쇼핑" else "국가데이터처", ask=f"{k if k == '온라인쇼핑' else k + '액'} 얼마나 돼?", weight=.5, group="무역" if k != "온라인쇼핑" else k)
    add("소비자심리지수", whole("소비자심리지수"), unit="", kind="값", source="한국은행", digits=0, ask="소비자심리지수 알려 줘")
    add("가계대출", rise(whole("가계대출")), kind="변화", name="가계대출", tab="집값/대출", source="한국은행", what="예금은행과 비은행 가계대출 잔액")
    add("실업급여", rise(whole("실업급여")), kind="변화", name="실업급여를 받은 사람", source="고용노동부")
    add("미분양", whole("미분양"), unit="호", kind="값", name="미분양 주택", tab="집값/매매", source="국토교통부", digits=0, ask="미분양 몇 채야?")
    add("땅값", rise(whole("땅값")), kind="변화", tab="집값/매매", source="한국부동산원", ask="전국 땅값 얼마나 올랐어?")
    add("전세가율", whole("전세가율"), kind="값", name="아파트 전세가율", tab="집값/전월세", source="한국부동산원", ask="전세가율 얼마야?")
    return out


def sides(r):
    """시도마다의 미분양과 전세가율."""
    d, out = r.read("ask/figures.json")["지표"], []
    for k, name, unit, digits, tab, source in (("미분양", "미분양 주택", "호", 0, "집값/매매", "국토교통부"), ("전세가율", "아파트 전세가율", "%", 1, "집값/전월세", "한국부동산원")):
        for side, v in d[k]["시도"].items():
            x = ended(periods(v), r.today).dropna()
            if k == "미분양" and x.tail(60).max() < 1000:  # 몇백 채 안에서 오르내리는 곳은 한 단지로도 기록이 바뀐다
                continue
            out.append(Line(f"시도|{k}|{side}", tab, f"{'전남과 광주' if side == '전남광주' else side} {name}", x, unit=unit, digits=digits, source=source, ask=f"{'광주' if side == '전남광주' else side} {name} 알려 줘", place=side, near=True, group=k))
    return out


def towns(r):
    """시군구마다의 미분양. 5년 사이 1,000호를 넘은 적이 있는 곳만 본다(몇백 호 안에서 오르내리는 곳은 한 단지로도 기록이 바뀐다)."""
    d, out = r.read(unsold.SHEET), []
    for k, v in d["값"].items():
        x = ended(periods(dict(zip(d["달"], v, strict=True))), r.today).dropna()
        if " " in k and len(x) and x.max() >= 1000:
            out.append(Line(f"시군구|미분양|{k}", "집값/매매", f"{k} 미분양 주택", x, unit="호", digits=0, source="국토교통부", ask=f"{k} 미분양 얼마나 돼?", group="미분양"))
    return out


def loans(r):
    d = r.read(rates.SHEET)
    names = {"주택담보대출": ("주택담보대출 금리", "대출 금리", 1), "신용대출": ("신용대출 금리", "대출 금리", 0), "전세자금대출": ("전세자금대출 금리", "대출 금리", 0), "중소기업대출": ("중소기업 대출 금리", "기업 금리", 0),
             "정기예금": ("정기예금 금리", "예금 금리", .5), "저축은행 정기예금": ("저축은행 정기예금 금리", "예금 금리", 0)}
    out = [Line(f"금리|{k}", "경제/금리", n, ended(periods(d["달"][k]), r.today), what="그달 새로 맺은 계약의 평균", source="한국은행", ask=f"{n} 얼마야?", group=g, weight=w, digits=2, far=36) for k, (n, g, w) in names.items() if k in d["달"]]
    return out + [Line(f"시장금리|{k}", "경제/금리", f"{k}물 금리", ended(periods(d["시장"][k]["달"]), r.today), what="한 달 평균", source="한국은행", ask="국고채 금리 얼마야?", group="국고채", digits=2, far=36) for k in ("국고채 3년", "국고채 10년")]


def money(r):
    coin, out = r.read("ask/open.json")["환율"], []
    for k, unit in (("달러", "1달러"), ("엔", "100엔"), ("유로", "1유로"), ("위안", "1위안")):
        s = facts.won_months(coin, k)
        out.append(Line(f"환율|{k}", "경제/환율", f"{k} 환율", ended(s.asfreq("M"), r.today), unit="원", what=f"{unit}의 달 마지막 날 값", source="한국수출입은행", ask=f"{k} 환율 얼마야?", group="환율", weight=.7, far=36, digits=0 if k in ("달러", "유로") else 1, more={"앞": unit}))
    gold = ended(periods(r.read("ask/gold.json")["달"]), r.today)
    out.append(Line("금|한 해", "경제/금", "금값", rise(gold), kind="변화", what="1g의 달 마지막 날 값", source="금융위원회(한국거래소)", ask="금값 얼마야?", group="금", weight=.7, far=36))
    for k, x in r.read("dashboard/market.json")["지수"].items():
        if k in ("코스피", "코스닥"):
            s = ended(periods(x["달마다"]), r.today)
            out.append(Line(f"지수|{k}|석 달", "경제/주가지수", k, rise(s, 3), kind="석 달 새", what="달 마지막 날 지수", source="금융위원회(한국거래소)", ask=f"{k} 어때?", group="주가지수", weight=.5, skip=2, far=36))
    return out


def america(r):
    return [Line(f"지수|{k}|석 달", "경제/미국 증시", k, rise(ended(periods(x["달마다"]), r.today), 3), kind="석 달 새", what="달 마지막 날 지수", source="금융위원회(한국거래소)", ask=f"{k} 어때?", group="미국 증시", weight=.5, skip=2, far=36)
            for k, x in r.read("dashboard/us.json")["지수"].items()]


def births(r):
    d, out = r.read("facts/births_long.json"), []
    for k, name in (("출생아", "태어난 아기"), ("혼인", "결혼한 부부")):
        s = ended(periods(d[k]["전국"]), r.today).rolling(3).sum().dropna()
        out.append(Line(f"인구|{k}", "동네/출생", name, rise(s), kind="석 달 변화", what="석 달을 더한 수", source="국가데이터처 인구동향조사", ask="출산율 얼마야?" if k == "출생아" else "결혼 얼마나 해?", group=k, weight=1, far=36, noise=100 * np.sqrt(2 / s)))
    return out


def homes(r):
    """시도와 시군구의 아파트값과 전셋값. homes.py가 만든 기록을 읽는다."""
    d, out = r.read("finds/homes.json"), []
    names = {}
    for n in r.read("dashboard/stage.json")["시군구"]:
        side, *gu = n.split()
        if side == "전남광주" and gu and gu[0].endswith("구"):
            side = "광주"
        names[f"{side} {' '.join(gu)}".replace("시 ", " ").strip()] = n
    names["세종 세종시"] = "세종"
    for k, v in d["곳"].items():
        side = " " not in k
        place = {"광주": "전남광주"}.get(k, k) if side else names.get(k, k)
        if k == "세종 세종시":
            continue  # 시도의 세종과 같은 값이다
        said = k if side else place.replace("전남광주", "광주")
        for what, name in (("매매", "아파트값"), ("전세", "아파트 전셋값")):
            if what not in v:
                continue
            t = pd.period_range(v[what]["시작"], periods=len(v[what]["값"]), freq="M")
            x, n = pd.Series(v[what]["값"], t, dtype=float), pd.Series(v[what]["수"], t, dtype=float)
            ok = x.notna() & (n >= (300 if side else 50))
            cut = np.where(~ok)[0]
            x, n = (z.iloc[cut[-1] + 1:] if len(cut) else z for z in (x, n))
            for far in (60, 36):  # 첫 화면은 다섯 해, 그 동네를 정한 사람에게는 세 해
                out.append(Line(f"집값|{k}|{what}|{far}", "집값/매매" if what == "매매" else "집값/전월세", f"{said} {name}", x, kind="변화", what="두 때에 모두 계약된 같은 집끼리 비교", source="국토교통부 실거래가", ask=f"{said} {'아파트값' if what == '매매' else '전세'} 얼마나 올랐어?",
                                place=place, group=f"집값 {k.split()[0]}", far=far, need=60, noise=SPREAD / np.sqrt(n), skip=2, front=far == 60, near=far == 36, weight=1 if side else .3, more={"수": n}))
        if "거래" in v:  # 팔린 아파트 수. 석 달을 더해 한 해 전과 비교한다
            s = pd.Series(v["거래"]["값"], pd.period_range(v["거래"]["시작"], periods=len(v["거래"]["값"]), freq="M"), dtype=float).rolling(3).sum().dropna()
            low = np.where((s < (1000 if side else 200)).to_numpy())[0]
            s = s.iloc[low[-1] + 1:] if len(low) else s
            out.append(Line(f"거래|{k}", "집값/매매", f"{said}에서 팔린 아파트", rise(s), kind="석 달 변화", source="국토교통부 실거래가", ask=f"{said} 아파트 거래량 작년보다 줄었어?", place=place, group="거래" if side else f"거래 {k.split()[0]}", far=36, noise=100 * np.sqrt(2 / s), skip=2,
                            front=side, near=True, weight=.5 if side else 0, least=20, digits=0))
    return out


def day_full(s):
    """24시간이 다 찬 날의 시간 값 묶음."""
    s = s.dropna()
    g = s.groupby(s.index.normalize())
    n = g.size()
    return g, n.index[n == 24]


def power(r):
    s = store.with_history(store.load_demand(r.root), store.load_history(ask_data.HISTORY.glob("kpx_20??.csv")))
    g, ok = day_full(s)
    one = dict(unit="만 kW", what="한 시간 평균", source="한국전력거래소", group="전력 사용", need=700, far=700, steady=False, digits=0)
    y = week(g.mean()[ok], r)
    return [Line("전기|이레", "전기/사용량", "전기", y, kind="이레", source="한국전력거래소", ask="지난주 전기 얼마나 썼어?", group="전력 사용 이레", need=365, far=365, steady=False, skip=7, weight=.5),
            Line("전기|최대", "전기/사용량", "하루 중 전기를 가장 많이 쓴 때의 사용량", g.max()[ok] / 10, kind="하루", ask="어제 전기 얼마나 썼어?", weight=1, **one),
            Line("전기|최소", "전기/사용량", "하루 중 전기를 가장 적게 쓴 때의 사용량", g.min()[ok] / 10, kind="하루", ask="어제 전기 얼마나 썼어?", **one)]


def week(x, r, **more):
    """이레 평균을 한 해 전 같은 이레(364일 앞, 요일이 같음)와 비교한 변화(%). 쉬는 날이 끼어 견줄 수 없는 이레는 뺀다."""
    x = x.asfreq("D")
    off = pd.Series([d in OFF for d in x.index], x.index)
    odd = off | off.shift(1, fill_value=False) | off.shift(-1, fill_value=False)
    s, bad = x.rolling(7).mean(), odd.rolling(7).max() > 0
    return ((s / s.shift(364) - 1) * 100)[~(bad | bad.shift(364, fill_value=True))].dropna()


def price(r):
    old, new = ask_data.load_smp_history(), store.load_smp(r.root)["SMP"].dropna()
    old = old.iloc[:, 0] if isinstance(old, pd.DataFrame) else old
    g, ok = day_full(pd.concat([old[~old.index.isin(new.index)], new]).sort_index())
    x = g.mean()[ok]
    return [Line("전기|가격", "전기/도매가격", "전기 도매가격", x[x.index <= pd.Timestamp(r.today)], unit="원", kind="하루", what="1kWh의 하루 평균", source="한국전력거래소", ask="어제 전기 도매가격 얼마였어?", group="도매가격", need=365, far=365, steady=False)]


def fuel(r):
    texts = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(ask_data.HISTORY.glob("gen_20??.json"))]
    old = pd.concat([pd.DataFrame(t["칸"], dtype=float, index=pd.date_range(t["시작"], periods=len(t["칸"]["원자력"]), freq="h")) for t in texts])
    new = store.load_gen(r.root)
    g, ok = day_full(pd.concat([old, new[new.index > old.index[-1]]]).dropna(how="all").assign(칸=1)["칸"])
    whole = pd.concat([old, new[new.index > old.index[-1]]]).dropna(how="all")
    m = whole.groupby(whole.index.normalize()).mean().fillna(0).loc[ok]
    out = []
    for k, cols in FUELS:
        if k in ("원자력", "석탄", "가스", "태양광"):
            out.append(Line(f"발전|{k}", "전기/발전원", f"{k} 발전의 비중", m[cols].sum(axis=1) / m.sum(axis=1) * 100, kind="하루", what="하루 발전량에서의 몫", source="한국전력거래소", ask=f"어제 {k} 비중 얼마야?", group="발전원", need=365, far=365, steady=False))
    return out


STATION = {"서울": "108", "인천": "112", "대전": "133", "대구": "143", "광주": "156", "울산": "152", "부산": "159", "제주": "184"}


def weather(r):
    """전국 평균과 여덟 도시. 지난겨울(지난여름)의 어느 날보다 추우면(더우면) 말한다. 그래서 far가 300일이다."""
    t = past.join(r.root, store.load_spots(r.root))[0]  # 지난 기록은 하루 이틀 늦게 쌓이므로, 날마다 모은 어제까지의 값을 잇는다
    n = t["기온"].groupby(level=0).count()
    m = t.groupby(level=0).mean()[["최저", "최고", "기온", "강수"]][n >= 85].asfreq("D")
    out = []
    for city, x in [("전국", m), *((c, t.xs(i, level=1).asfreq("D")) for c, i in STATION.items())]:
        whole = city == "전국"
        one = dict(tab="날씨/지난 날씨", unit="°C", what="관측소 97곳의 평균" if whole else "한 시간마다 잰 기온 가운데 {}", source="기상청", need=365, far=300, steady=False, ask=f"어제 {city} 날씨 어땠어?", weight=1 if whole else 0,
                   place=None if whole else {"광주": "전남광주"}.get(city, city), near=not whole, front=whole)
        said = "전국 평균" if whole else city
        out += [Line(f"날씨|최저|{city}", name=f"{said} 최저기온", x=x["최저"].dropna(), kind="하루", group="추위와 더위", **one | {"what": one["what"].format("가장 낮은 값")}), Line(f"날씨|최고|{city}", name=f"{said} 최고기온", x=x["최고"].dropna(), kind="하루", group="추위와 더위", **one | {"what": one["what"].format("가장 높은 값")}),
                Line(f"날씨|하루 새|{city}", name=f"{city} 평균기온", x=x["기온"].diff().dropna(), kind="하루 새", group="하루 새 기온", raw=x["기온"], **one)]
        rain = x["강수"].dropna()
        if not whole:
            out.append(Line(f"날씨|비|{city}", name=f"{city} 하루 강수량", x=rain, kind="하루", group="비", **one | {"unit": "mm", "what": "하루 동안 내린 비와 눈", "front": True, "ask": f"{city} 비 얼마나 왔어?"}))
    return out


def dust(r):
    d = r.read("ask/dust_days.json")["서울"]
    rows = [v[0] for v in d["곳"].values()]
    n = min(map(len, rows))
    t = pd.DataFrame([v[:n] for v in rows], columns=pd.date_range(d["시작"], periods=n)).astype(float)
    return [Line("먼지|서울", "날씨/미세먼지", "서울의 초미세먼지", t.mean()[t.count() >= 20], unit="µg/m³", kind="하루", what="스물다섯 구의 하루 평균", source="서울특별시", ask="어제 서울 미세먼지 어땠어?", group="미세먼지", need=365, far=365, steady=False)]


def oil(r):
    d = r.read("ask/oil.json")["나라"]
    return [Line(f"기름|{k}", "경제/기름값", f"전국 {k}값", pd.Series({pd.Timestamp(t): v[i] for t, v in d.items() if v[i]}, dtype=float).sort_index(), unit="원", kind="요즘", what="1L의 전국 평균", source="한국석유공사 오피넷", ask=f"{k}값 얼마야?",
                 group="기름값", need=240, far=240, weight=.5, digits=0) for i, k in enumerate(("휘발유", "경유"))]
