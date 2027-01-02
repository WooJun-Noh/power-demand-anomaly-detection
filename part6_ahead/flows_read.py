"""기사 제목이 어느 흐름(flows.py)의 이야기이고 그 흐름이 강해진다는 말인지 약해진다는 말인지 나눈다. 회사마다 어느 흐름에 영향받는지도 읽는다.

제목 천만 개를 모두 AI에게 읽히면 돈이 많이 든다. 그래서 Claude에게는 흐름마다 고르게 뽑은 몇만 개만 읽히고(teach), 그 답으로 작은 분류기를 배워(learn) 나머지와 앞으로 나올 기사를 돈 들이지 않고 나눈다(sort).
흐름을 더하면 새 흐름의 후보만 더 읽히고 다시 배우면 된다. 이미 읽힌 것은 다시 읽히지 않는다.

    python -m part6_ahead.flows_read teach --titles 폴더 --out 폴더 --each 300 --dollars 2     # taught.parquet. 돈이 든다
    python -m part6_ahead.flows_read links --about 폴더 --out 폴더 --dollars 3                # links.parquet: 회사 × 흐름. 돈이 든다
    python -m part6_ahead.flows_read learn --out 폴더                                        # sorter.joblib
    python -m part6_ahead.flows_read sort --titles 폴더 --out 폴더                            # flow_말_연월.parquet(제목마다), days_말_연월.parquet(날 × 흐름), towns_ko_연월.parquet(날 × 시군구 × 흐름)

주가나 집값이 어떻게 될지는 묻지 않는다. 지난 기사라면 모델이 그 뒤를 이미 알 수 있어 시험이 거짓으로 좋아진다. 제목과 글에 적힌 것만 나누게 한다.
"""

import argparse
import json
import re
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from .flows import HOME, NAMES, F, near

MODEL, PRICE = "claude-haiku-5-5", (.05, .25)  # 묶음으로 보낼 때 백만 토큰에 몇 달러(넣는 것, 나오는 것). news_read.py와 같다
SIZE, MOST = 50, 3
TABLE = "\n".join(f"{n}. {k}: {v[1]}" for n, (k, v) in enumerate(F.items(), 1))
ASK = f"""기사 제목들을 읽고, 제목마다 아래 흐름 가운데 어느 것의 이야기인지 나누십시오. 번호 뒤의 말은 그 흐름이 「강해진다」는 것의 뜻입니다.

{TABLE}

제목마다 「제목 번호:흐름 번호와 부호」로 답하십시오.
- 부호: 제목이 그 흐름이 강해진다고 전하면 +, 약해진다고 전하면 -, 갈리거나 알 수 없으면 =. 부호를 빠뜨리지 마십시오.
- 흐름이 둘이나 셋이면 쉼표로 잇고, 가장 들어맞는 것을 앞에 둡니다. 셋까지만 적습니다.
- 낱말만 같고 그 흐름의 이야기가 아니면 넣지 않습니다. 사람 · 사건 · 연예 · 운동 경기처럼 어느 흐름도 아니면 x라고 적습니다.
- 어느 흐름도 아니지만 여러 회사의 주가나 집값에 영향을 줄 만한 세상의 변화라면 x 뒤에 그 흐름의 이름을 짧게 적습니다.
- 뒤에 어떻게 됐는지 아는 것은 쓰지 말고 제목에 적힌 것만 보십시오.

보기: 「D램 고정가 석 달째 상승…데이터센터 투자가 이끌어」가 1번이면 1:1+,2+ · 「류현진, 시즌 10승」이 2번이면 2:x · 「결혼식장 부족에 예식 비용 급등」이 3번이면 3:x예식 비용
번호를 빠뜨리지 말고 제목 하나에 답 하나씩 적으십시오."""
LINK = f"""상장회사가 사업보고서에 적은 사업 내용을 읽고, 아래 흐름 가운데 그 회사의 벌이를 실제로 움직일 만한 것을 고르십시오. 번호 뒤의 말은 그 흐름이 「강해진다」는 것의 뜻입니다.

{TABLE}

「흐름 번호 · 부호 · 세기」로 답하십시오.
- 부호: 그 흐름이 강해지면 이 회사의 벌이가 좋아지면 +, 나빠지면 -.
- 세기: 회사의 매출 대부분이 달렸으면 3, 꽤 달렸으면 2, 조금이면 1.
- 센 것부터 여덟 개까지. 모든 회사에 해당하는 말(경기, 증시)은 유난히 크게 달린 회사에만 적습니다.
- 파는 것, 손님의 업종, 쓰는 원료와 전기, 수출하는 나라, 빚, 정부 규제를 차례로 따져 보고, 글에 근거가 있는 것만 적습니다.
- 글이 적힌 뒤에 그 회사에 생긴 일은 쓰지 마십시오.

보기: 메모리 반도체 검사 장비를 만드는 회사라면 ["1+3", "5+3", "2+2", "6-1"]"""
SHAPE = {"type": "json_schema", "schema": {"type": "object", "properties": {"답": {"type": "array", "items": {"type": "string"}}}, "required": ["답"], "additionalProperties": False}}


def params(system, text, room):
    return {"model": MODEL, "max_tokens": room, "system": system, "thinking": {"type": "disabled"}, "messages": [{"role": "user", "content": text}], "output_config": {"effort": "low", "format": SHAPE}}


def ask(todo, dollars, out_tokens, wait=150):
    """{이름: params} → {이름: 답의 목록}. 들 돈을 먼저 어림해 dollars를 넘으면 보내지 않는다."""
    import anthropic
    client = anthropic.Anthropic()
    some = list(todo.values())[:: max(len(todo) // 5, 1)][:5]
    tokens = np.mean([client.messages.count_tokens(**{k: v for k, v in p.items() if k != "max_tokens"}).input_tokens for p in some])
    guess = len(todo) * (tokens * PRICE[0] + out_tokens * PRICE[1]) / 1e6
    print(f"묶음 {len(todo)}개, 하나에 {tokens:.0f}토큰, 들 돈 {guess:.2f}달러쯤", flush=True)
    if guess > dollars:
        raise SystemExit("정한 금액을 넘어 보내지 않음")
    batch = client.messages.batches.create(requests=[{"custom_id": k, "params": p} for k, p in todo.items()])
    print("묶음 번호", batch.id, flush=True)
    until = time.time() + wait * 60
    while batch.processing_status != "ended":
        if time.time() > until:
            client.messages.batches.cancel(batch.id)
            raise SystemExit("기다리는 시간을 넘어 멈춤")
        time.sleep(20)
        batch = client.messages.batches.retrieve(batch.id)
    got, paid, lost = {}, 0, 0
    for r in client.messages.batches.results(batch.id):
        if r.result.type != "succeeded":
            lost += 1
            continue
        m = r.result.message
        paid += (m.usage.input_tokens * PRICE[0] + m.usage.output_tokens * PRICE[1]) / 1e6
        try:
            got[r.custom_id] = json.loads(next(b.text for b in m.content if b.type == "text"))["답"] if m.stop_reason == "end_turn" else None
        except (ValueError, KeyError, StopIteration):
            lost += 1
    print(f"받은 묶음 {len(got)}개, 못 쓴 묶음 {lost}개, 쓴 돈 {paid:.2f}달러", flush=True)
    return got


# ── 본보기 뽑기와 읽히기 ─────────────────────────────

def sample(folder, lang, each, plain, old, seed=0):
    """흐름마다 each개씩의 후보와, 아무 흐름에도 안 걸린 plain개. 달마다 고르게 뽑고 이미 읽힌 제목은 뺀다."""
    files, r, got = sorted(Path(folder).glob(f"{lang}_*.parquet")), np.random.default_rng(seed), []
    if not files:
        return pd.DataFrame(columns=["때", "제목", "말"])
    had = pd.Series(old["흐름들"].map(list).tolist() if len(old) else [], dtype=object).explode().value_counts() if len(old) else {}
    want = {k: max(each - int(had.get(n, 0)), 0) for n, k in enumerate(NAMES)}
    for f in files:
        d = pd.read_parquet(f, columns=["때", "제목"]).drop_duplicates("제목")
        d = d[~d["제목"].isin(old["제목"])] if len(old) else d
        d = d.sample(min(len(d), 25000), random_state=seed)
        d["걸린"] = [near(t, lang) for t in d["제목"]]
        none = d[d["걸린"].str.len() == 0]
        got.append(none.sample(min(len(none), plain // len(files) + 1), random_state=seed))
        x = d.explode("걸린").dropna(subset=["걸린"])
        for k, g in x.groupby("걸린"):
            n = want[k] / len(files) * 1.3
            n = int(n) + (r.random() < n % 1)
            if n:
                got.append(d.loc[g.sample(min(len(g), n), random_state=seed).index])
    d = pd.concat(got).drop_duplicates("제목")
    return d.assign(말=lang)[["때", "제목", "말"]].sample(frac=1, random_state=seed).reset_index(drop=True)


def parse(answers, n):
    """「3:12+,4-」 꼴의 답 n개 → [(흐름 번호들, 부호들, 빠진 흐름의 이름)]. 못 읽은 것은 None."""
    at = {}
    for a in answers or []:
        m = re.match(r"\s*(\d+)\s*:\s*(.*)$", a)
        if not m:
            continue
        rest = m[2].strip()
        if rest[:1] in "xX":
            at[int(m[1])] = ((), (), rest[1:].strip(" :-"))
            continue
        k = [(int(a) - 1, {"+": 1, "-": -1, "=": 0}[b]) for a, b in re.findall(r"(\d+)\s*([+\-=])", rest) if 0 < int(a) <= len(NAMES)][:MOST]
        if k:
            at[int(m[1])] = (tuple(a for a, _ in k), tuple(b for _, b in k), "")
    return [at.get(i) for i in range(1, n + 1)] if len(at) >= n * .9 else [None] * n


def teach(titles, out, each, plain, dollars):
    f = Path(out) / "taught.parquet"
    old = pd.read_parquet(f) if f.exists() else pd.DataFrame(columns=["제목", "흐름들"])
    d = pd.concat([sample(titles, "ko", each, plain, old), sample(titles, "en", each // 3, plain // 3, old)], ignore_index=True)
    parts = {f"t{n}": d.iloc[n:n + SIZE] for n in range(0, len(d), SIZE)}
    text = lambda g: f"제목 {len(g)}개입니다.\n\n" + "\n".join(f"{n}. {' '.join(t.split())}" for n, t in enumerate(g["제목"], 1))
    got = ask({k: params(ASK, text(g), 2500) for k, g in parts.items()}, dollars, SIZE * 9)
    rows = [(*r, *v) for k, g in parts.items() for r, v in zip(g.itertuples(index=False), parse(got.get(k), len(g))) if v]
    new = pd.DataFrame(rows, columns=["때", "제목", "말", "흐름들", "부호들", "빠진"])
    new = pd.concat([old, new], ignore_index=True) if len(old) else new
    new.to_parquet(f, compression="zstd", index=False)
    print("본보기", len(new), "흐름이 있는 것", int((new["흐름들"].str.len() > 0).sum()), "목록에 없다는 것", int((new["빠진"] != "").sum()))


def links(about, out, dollars, room=3500):
    """사업보고서의 글마다 → (코드, 해, 흐름, 세기에 부호를 붙인 값)."""
    d = pd.concat([pd.read_parquet(f).assign(해=int(f.stem.split("_")[1])) for f in sorted(Path(about).glob("about_*.parquet"))], ignore_index=True)
    d = d[d["글"].str.len() > 300].reset_index(drop=True)
    f = Path(out) / "links.parquet"
    old = pd.read_parquet(f) if f.exists() else None
    if old is not None:
        d = d[~(d["코드"] + d["해"].astype(str)).isin(set(old["코드"] + old["해"].astype(str)))]
    got = ask({f"c{r.코드}-{r.해}": params(LINK, r.글[:room], 300) for r in d.itertuples()}, dollars, 60)
    rows = []
    for k, v in got.items():
        code, year = k[1:].split("-")
        for a in (v or [])[:8]:
            m = re.match(r"\s*(\d+)\s*[·:]?\s*([+\-])\s*[·:]?\s*([123])", a)
            if m and 0 < int(m[1]) <= len(NAMES):
                rows.append((code, int(year), NAMES[int(m[1]) - 1], int(m[3]) * (1 if m[2] == "+" else -1)))
    new = pd.DataFrame(rows, columns=["코드", "해", "흐름", "세기"]).drop_duplicates(["코드", "해", "흐름"])
    new = new if old is None else pd.concat([old, new], ignore_index=True)
    new.to_parquet(f, compression="zstd", index=False)
    print("회사와 해", new.groupby(["코드", "해"]).ngroups, "이은 것", len(new))


# ── 배운 분류기 ─────────────────────────────

BITS = 2 ** 18
MIX = 2654435761  # 글자 조각 번호에 흐름 번호를 섞는 홀수


def letters(titles):
    """제목 → 글자 조각이 있는지를 담은 큰 표. 숫자는 0으로 바꿔 값이 아니라 꼴을 본다."""
    from sklearn.feature_extraction.text import HashingVectorizer
    ko = HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=BITS, alternate_sign=False, binary=True, norm="l2", dtype=np.float32)
    return ko.transform([re.sub(r"\d", "0", " ".join(str(t).lower().split())) for t in titles])


def crossed(X, flow):
    """글자 조각과, 글자 조각에 그 줄의 흐름을 섞은 것을 나란히. 「상승」이 흐름마다 다른 뜻일 수 있어서다."""
    from scipy import sparse
    k = np.repeat(np.asarray(flow, np.int64) + 1, np.diff(X.indptr))
    mixed = sparse.csr_matrix((X.data, ((X.indices.astype(np.int64) + k * 1000003) * MIX >> 8) % BITS, X.indptr), X.shape)
    return sparse.hstack([X, mixed], format="csr", dtype=np.float32)


def fit_flows(X, has, jobs=-1):
    """흐름마다 「이 흐름의 이야기인가」. 본보기가 15개도 없으면 배우지 않는다(늘 아니라고 함)."""
    from joblib import Parallel, delayed
    from sklearn.linear_model import LogisticRegression

    def one(y):
        if y.sum() < 15:
            return np.zeros(BITS, np.float32), -20.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", FutureWarning)
            m = LogisticRegression(C=12, max_iter=200).fit(X, y)
        return m.coef_[0].astype(np.float32), float(m.intercept_[0])
    got = Parallel(jobs)(delayed(one)(has[:, k]) for k in range(has.shape[1]))
    return np.stack([w for w, _ in got], 1), np.array([b for _, b in got], np.float32)


def fit_signs(X, flow, sign):
    from sklearn.linear_model import LogisticRegression
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        return LogisticRegression(C=6, max_iter=300).fit(crossed(X, flow), sign)


def chance(X, W, b):
    return 1 / (1 + np.exp(-(X @ W + b)))


def wide(d):
    has = np.zeros((len(d), len(NAMES)), np.int8)
    for n, ks in enumerate(d["흐름들"]):
        has[n, list(ks)] = 1
    return has


def cut(p, has):
    """흐름마다 맞힌 것과 놓친 것이 함께 가장 나은(F1) 문턱. 본보기가 적으면 모두의 문턱 쪽으로 당긴다."""
    at = np.arange(.1, .91, .05)

    def f1(P, H):
        hit = np.array([((P >= a) & (H > 0)).sum(0) for a in at], float)
        return 2 * hit, np.array([(P >= a).sum(0) for a in at]) + H.sum(0)
    top, low = f1(p, has)
    allof = top.sum(1) / low.sum(1)
    each = (top + 60 * allof[:, None]) / (low + 60)
    return at[each.argmax(0)].astype(np.float32)


def learn(out):
    """말마다 나눔과 부호를 배운다. 다섯에 하나를 떼어 두고 재고, 문턱도 거기서 고른 뒤 모두로 다시 배운다."""
    import joblib
    taught = pd.read_parquet(Path(out) / "taught.parquet")
    made, notes = {}, {}
    for lang, d in taught.groupby("말"):
        d = d.reset_index(drop=True)
        X, has, part = letters(d["제목"]), wide(d), pd.util.hash_pandas_object(d["제목"], index=False).to_numpy() % 5
        a, b = part > 0, part == 0
        W, c = fit_flows(X[a], has[a])
        p = chance(X[b], W, c)
        bar = cut(p, has[b])
        guess = p >= bar
        x = d[["흐름들", "부호들"]].assign(줄=range(len(d))).explode(["흐름들", "부호들"]).dropna()
        row, flow, sign = x["줄"].to_numpy(int), x["흐름들"].to_numpy(int), x["부호들"].to_numpy(int)
        m = fit_signs(X[row[part[row] > 0]], flow[part[row] > 0], sign[part[row] > 0])
        q = part[row] == 0
        s = m.predict(crossed(X[row[q]], flow[q]))
        sure = (s != 0) & (sign[q] != 0)
        notes[lang] = {"본보기": len(d), "떼어 둔 것": int(b.sum()), "맞다고 한 것 가운데 맞은 비율": float((guess & (has[b] > 0)).sum() / max(guess.sum(), 1)), "있는 것 가운데 찾은 비율": float((guess & (has[b] > 0)).sum() / has[b].sum()),
                       "부호가 같은 비율": float((s == sign[q]).mean()), "둘 다 세다거나 약하다고 한 것 가운데 반대인 비율": float((s != sign[q])[sure].mean())}
        each = pd.DataFrame({"흐름": NAMES, "본보기": has.sum(0), "맞은": (guess & (has[b] > 0)).sum(0) / np.maximum(guess.sum(0), 1), "찾은": (guess & (has[b] > 0)).sum(0) / np.maximum(has[b].sum(0), 1)})
        print(lang, json.dumps(notes[lang], ensure_ascii=False))
        print(each.sort_values("찾은").head(25).round(2).to_string(index=False), flush=True)
        W, c = fit_flows(X, has)
        m = fit_signs(X[row], flow, sign)
        made[lang] = {"W": W, "b": c, "문턱": bar, "부호": m, "흐름": NAMES}
    joblib.dump({"말": made, "잰 값": notes}, Path(out) / "sorter.joblib", compress=3)


def split(titles, lang, sorter, size=50000):
    """제목들 → (줄, 흐름 번호, 확률, 부호 -1~1). 부호는 「강해진다」일 확률에서 「약해진다」일 확률을 뺀 것."""
    m, out = sorter["말"][lang], []
    for n in range(0, len(titles), size):
        X = letters(titles[n:n + size])
        p = chance(X, m["W"], m["b"])
        p[p < m["문턱"]] = 0
        low = np.sort(p, 1)[:, -MOST][:, None]
        row, flow = np.nonzero((p > 0) & (p >= low))
        if len(row):
            q = m["부호"].predict_proba(crossed(X[row], flow))
            c = list(m["부호"].classes_)
            out.append(pd.DataFrame({"줄": row + n, "흐름": flow.astype("int16"), "확률": p[row, flow].astype("float32"), "부호": (q[:, c.index(1)] - q[:, c.index(-1)]).astype("float32")}))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame(columns=["줄", "흐름", "확률", "부호"])


def daily(d, x):
    """날 × 흐름의 표. 오후 세 시 반이 지난 기사는 다음 날의 것으로 센다(그날 종가로 예측할 때 알 수 있던 것만 남게)."""
    day = (pd.to_datetime(d["때"]) + pd.Timedelta(hours=8, minutes=30)).dt.normalize()
    x = x.assign(날=day.to_numpy()[x["줄"]], 번=d["번"].to_numpy()[x["줄"]], 말투=d["말투"].to_numpy()[x["줄"]], 강=x["부호"].clip(lower=0), 약=-x["부호"].clip(upper=0))
    out = x.groupby(["날", "흐름"]).agg(수=("줄", "size"), 번=("번", "sum"), 강=("강", "sum"), 약=("약", "sum"), 말투=("말투", "mean")).reset_index()
    whole = pd.DataFrame({"날": day, "번": d["번"], "말투": d["말투"]}).groupby("날").agg(수=("번", "size"), 번=("번", "sum"), 말투=("말투", "mean")).reset_index()
    out["흐름"] = [NAMES[k] for k in out["흐름"]]
    return pd.concat([out, whole.assign(흐름="전체", 강=0., 약=0.)], ignore_index=True)[["날", "흐름", "수", "번", "강", "약", "말투"]]


def towns(d, x):
    """집에 관한 흐름의 기사를 시군구와 이은 표: 날, 시군구 코드, 흐름, 부호, 번. 제목에 동네가 나온 것만."""
    from .flows_place import where
    x = x[x["흐름"].isin([NAMES.index(k) for k in HOME])]
    at = pd.Series({n: where(d["제목"].iat[n]) for n in x["줄"].unique()}, dtype=object)
    day = (pd.to_datetime(d["때"]) + pd.Timedelta(hours=8, minutes=30)).dt.normalize()
    x = x.assign(시군구=x["줄"].map(at), 날=day.to_numpy()[x["줄"]], 번=d["번"].to_numpy()[x["줄"]])
    x = x[x["시군구"].str.len().between(1, 12)].explode("시군구")
    return x.assign(흐름=[NAMES[k] for k in x["흐름"]])[["날", "시군구", "흐름", "부호", "번"]].reset_index(drop=True)


def sort(titles, out, again=False):
    import joblib
    sorter = joblib.load(Path(out) / "sorter.joblib")
    for f in sorted(Path(titles).glob("??_*.parquet")):
        g = Path(out) / f"flow_{f.name}"
        if f.name[:2] not in sorter["말"] or g.exists() and not again:
            continue
        d = pd.read_parquet(f).reset_index(drop=True)
        x = split(d["제목"].tolist(), f.name[:2], sorter)
        x.join(d[["때", "제목"]], on="줄").drop(columns="줄").to_parquet(g, compression="zstd", compression_level=12, index=False)
        if f.name[:2] == "ko":
            towns(d, x).to_parquet(Path(out) / f"towns_{f.name}", compression="zstd", index=False)
        daily(d, x).to_parquet(Path(out) / f"days_{f.name}", compression="zstd", index=False)
        print(f"{f.stem}: 제목 {len(d):,}개 가운데 흐름이 있는 것 {x['줄'].nunique():,}개", flush=True)


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=["teach", "links", "learn", "sort"])
    p.add_argument("--titles", type=Path)
    p.add_argument("--about", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--each", type=int, default=300)
    p.add_argument("--plain", type=int, default=12000)
    p.add_argument("--dollars", type=float, default=0)
    p.add_argument("--again", action="store_true", help="이미 나눈 달도 새 분류기로 다시 나눈다")
    a = p.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "teach":
        teach(a.titles, a.out, a.each, a.plain, a.dollars)
    elif a.what == "links":
        links(a.about, a.out, a.dollars)
    elif a.what == "learn":
        learn(a.out)
    else:
        sort(a.titles, a.out, a.again)


if __name__ == "__main__":
    main()
