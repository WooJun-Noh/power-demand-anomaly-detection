"""회사 기사의 제목을 Claude가 읽고, 그 소식이 앞으로 한 달 그 회사의 주가에 좋은지 나쁜지를 -3에서 3으로 매긴다.

    python -m part6_ahead.news_read --stocks 폴더 --out 폴더 --begin 2025-08 --end 2026-12 --dollars 15

지난 기사에 점수를 매겨 시험할 때는 모델이 배운 때보다 뒤의 기사만 써야 한다. 그 앞의 기사는 모델이 뒤에 주가가 어떻게 됐는지를 이미 알 수 있다.
Claude Haiku 4.5는 2025년 7월까지의 글로 배웠으므로 2025년 8월부터가 공정하다. 제목 원문은 비공개 저장소에만 두고, 이 저장소의 실행 기록에는 개수와 쓴 돈만 찍는다.
"""

import argparse
import json
import time
from pathlib import Path

import pandas as pd

MODEL, PRICE = "claude-haiku-4-5", (.5, 2.5)  # 묶음으로 보낼 때 백만 토큰에 몇 달러(넣는 것, 나오는 것)
SIZE = 40                                    # 한 번에 읽는 제목 수
ASK = """한국 상장회사의 기사 제목들을 읽고, 제목마다 그 소식이 그 회사의 주가에 앞으로 한 달 동안 어떤 영향을 줄지 정수 하나로 답하십시오.

3: 아주 좋은 새 소식(큰 계약, 뚜렷한 실적 개선, 신약 승인 등)
2: 좋은 소식
1: 조금 좋은 소식
0: 주가와 상관없거나, 좋고 나쁨이 갈리거나, 이미 오르내린 주가를 전하는 것뿐이거나, 그 회사 이야기가 아닌 것
-1: 조금 나쁜 소식
-2: 나쁜 소식
-3: 아주 나쁜 새 소식(큰 손실, 횡령, 대규모 유상증자, 거래정지 등)

홍보나 사회공헌 기사는 0입니다. 대부분의 제목은 0이나 1, -1입니다. 제목의 순서대로 점수만 답하십시오."""
SHAPE = {"type": "json_schema", "schema": {"type": "object", "properties": {"점수": {"type": "array", "items": {"type": "integer"}}}, "required": ["점수"], "additionalProperties": False}}


def todo(stocks, out, begin, end):
    """아직 읽지 않은 제목들 {달: 표}."""
    got = {}
    for f in sorted(Path(stocks).glob("news_*.parquet")):
        m = f.stem[5:]
        if begin <= m <= end:
            d = pd.read_parquet(f, columns=["제목", "회사"]).drop_duplicates()
            was = Path(out) / f"read_{m}.parquet"
            if was.exists():
                d = d.merge(pd.read_parquet(was)[["제목", "회사"]], how="left", indicator=True).query("_merge == 'left_only'").drop(columns="_merge")
            if len(d):
                got[m] = d.reset_index(drop=True)
    return got


def body(rows):
    lines = "\n".join(f"{n}. [{r.회사}] {' '.join(r.제목.split())}" for n, r in enumerate(rows.itertuples(), 1))
    return dict(model=MODEL, max_tokens=1000, system=ASK, messages=[{"role": "user", "content": f"제목 {len(rows)}개입니다.\n\n{lines}"}], output_config={"format": SHAPE})


def scores(message, n):
    """답에서 점수 n개. 개수가 어긋나면 어느 제목의 것인지 알 수 없으므로 버린다."""
    if message.stop_reason != "end_turn":
        return None
    got = json.loads(next(b.text for b in message.content if b.type == "text"))["점수"]
    return [max(-3, min(3, v)) for v in got] if len(got) == n else None


def main(argv=None):
    import anthropic
    a = argparse.ArgumentParser()
    a.add_argument("--stocks", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--begin", required=True)
    a.add_argument("--end", required=True)
    a.add_argument("--dollars", type=float, required=True, help="이만큼 넘게 들 것 같으면 보내지 않는다")
    a.add_argument("--wait", type=int, default=200, help="결과를 기다리는 분")
    a = a.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()
    parts = {f"{m}-{n}": d.iloc[n:n + SIZE] for m, d in todo(a.stocks, a.out, a.begin.replace("-", ""), a.end.replace("-", "")).items() for n in range(0, len(d), SIZE)}
    if not parts:
        print("읽을 제목 없음")
        return
    one = body(next(iter(parts.values())))
    size = client.messages.count_tokens(**{k: v for k, v in one.items() if k != "max_tokens"}).input_tokens
    guess = len(parts) * (size * PRICE[0] + SIZE * 3 * PRICE[1]) / 1e6
    print(f"제목 {sum(map(len, parts.values()))}개, 묶음 {len(parts)}개, 들 돈 {guess:.2f}달러쯤", flush=True)
    if guess > a.dollars:
        raise SystemExit("정한 금액을 넘어 보내지 않음")
    batch = client.messages.batches.create(requests=[{"custom_id": k, "params": body(d)} for k, d in parts.items()])
    until = time.time() + a.wait * 60
    while batch.processing_status != "ended":
        if time.time() > until:
            client.messages.batches.cancel(batch.id)
            raise SystemExit("기다리는 시간을 넘어 멈춤")
        time.sleep(30)
        batch = client.messages.batches.retrieve(batch.id)
    print("묶음 번호", batch.id, flush=True)
    got, spent, lost = {}, 0, 0
    for r in client.messages.batches.results(batch.id):
        v = None
        if r.result.type == "succeeded":
            u = r.result.message.usage
            spent += (u.input_tokens * PRICE[0] + u.output_tokens * PRICE[1]) / 1e6
            v = scores(r.result.message, len(parts[r.custom_id]))
        if v is None:
            lost += 1
            continue
        got.setdefault(r.custom_id[:6], []).append(parts[r.custom_id].assign(점수=v))
    for m, v in got.items():
        f = a.out / f"read_{m}.parquet"
        d = pd.concat([*([pd.read_parquet(f)] if f.exists() else []), *v], ignore_index=True)
        d.astype({"점수": "int8"}).to_parquet(f, index=False)
    print(f"읽음 {sum(len(d) for v in got.values() for d in v)}개, 못 쓴 묶음 {lost}개, 쓴 돈 {spent:.2f}달러")


if __name__ == "__main__":
    main()
