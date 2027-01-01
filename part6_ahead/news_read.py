"""회사 기사의 제목을 Claude가 읽고 무슨 일인지(사건의 종류), 새 소식인지, 글이 좋게 썼는지 나쁘게 썼는지를 나눈다.

    python -m part6_ahead.news_read --stocks 폴더 --out 폴더 --begin 2020-01 --end 2026-12 --dollars 8

주가에 좋을지 나쁠지는 묻지 않는다. 지난 기사라면 모델이 그 뒤의 주가를 이미 알 수 있어, 그 답으로 시험하면 거짓으로 좋아 보인다. 제목에 적힌 사실만 나누게 한다.
제목 원문은 비공개 저장소에만 두고, 실행 기록에는 개수와 쓴 돈만 찍는다. 묶음(Batches)으로 보내 반값으로 읽는다.
"""

import argparse
import json
import re
import time
from pathlib import Path

import pandas as pd

MODEL, PRICE = "claude-haiku-5-5", (.05, .25)  # 묶음으로 보낼 때 백만 토큰에 몇 달러(넣는 것, 나오는 것)
SIZE = 25                                      # 한 번에 읽는 제목 수
KINDS = {"A": "실적", "B": "수주", "C": "자금", "D": "환원", "E": "인수", "F": "분쟁", "G": "법", "H": "사고", "I": "허가", "J": "신제품", "K": "투자", "L": "정책", "M": "평가", "N": "시세", "O": "상장", "P": "인사", "Q": "홍보", "R": "그 밖"}
ASK = """한국 상장회사의 기사 제목들을 읽고, 제목마다 그 번호와 세 글자로 답하십시오. 대괄호 안이 살필 회사입니다.

첫 글자는 사건의 종류입니다.
A 실적: 매출 · 이익의 발표나 전망, 판매량, 점유율
B 수주: 수주, 공급 · 수출 계약, 납품
C 자금: 유상증자, 전환사채, 회사채, 대출, 신용등급, 자금난
D 환원: 배당, 자사주 사기 · 없애기, 무상증자, 액면분할
E 인수: 인수, 합병, 매각, 분할, 지분 사고팔기, 합작
F 분쟁: 경영권 다툼, 대주주나 행동주의 펀드와의 갈등, 승계
G 법: 소송, 수사, 압수수색, 횡령, 과징금, 제재, 세무조사
H 사고: 사고, 화재, 리콜, 결함, 파업, 노사 갈등, 정보 유출, 가동 중단
I 허가: 신약 임상 · 승인, 기술 수출, 특허, 인증
J 신제품: 신제품, 새 기술, 새 서비스, 업무협약
K 투자: 공장 · 설비 투자, 증설, 착공, 새 사업과 해외 진출
L 정책: 정부 정책, 규제, 관세, 금리, 업황, 원자재값
M 평가: 증권사의 목표주가 · 투자의견
N 시세: 주가가 오르내린 것을 전함, 특징주
O 상장: 상장, 거래정지, 상장폐지, 지수에 들고 남
P 인사: 대표 · 임원 인사, 조직 개편, 채용
Q 홍보: 행사, 사회공헌, 수상, 할인, 광고
R 그 밖: 위의 어느 것도 아니거나 그 회사 이야기가 아님

둘째 글자는 제목에 적힌 사실이 그 회사에 좋은 일이면 +, 나쁜 일이면 -, 갈리거나 알 수 없으면 0입니다. 뒤에 주가가 어떻게 됐는지 아는 것은 쓰지 마십시오.
셋째 글자는 이번에 처음 알려진 일을 전하면 1, 이미 알려진 일의 되풀이 · 해설 · 분석 · 전망이면 0입니다.

보기: 「삼성전기, AI 서버용 MLCC 1.1조 공급계약」이 1번이면 1B+1, 「[특징주] 한미반도체, 급락」이 2번이면 2N-1, 「카카오 151억 과징금 2심 시작」이 3번이면 3G-0.
번호를 빠뜨리지 말고 제목 하나에 답 하나씩 적으십시오."""
SHAPE = {"type": "json_schema", "schema": {"type": "object", "properties": {"답": {"type": "array", "items": {"type": "string"}}}, "required": ["답"], "additionalProperties": False}}


def todo(stocks, out, begin, end):
    """아직 읽지 않은 제목들 {달: 표}."""
    got = {}
    for f in sorted(Path(stocks).glob("news_*.parquet")):
        m = f.stem[5:]
        if begin <= m <= end:
            d = pd.read_parquet(f, columns=["제목", "회사"]).drop_duplicates()
            was = Path(out) / f"event_{m}.parquet"
            if was.exists():
                d = d.merge(pd.read_parquet(was)[["제목", "회사"]], how="left", indicator=True).query("_merge == 'left_only'").drop(columns="_merge")
            if len(d):
                got[m] = d.reset_index(drop=True)
    return got


def body(rows):
    lines = "\n".join(f"{n}. [{r.회사}] {' '.join(r.제목.split())}" for n, r in enumerate(rows.itertuples(), 1))
    return dict(model=MODEL, max_tokens=1500, system=ASK, thinking={"type": "disabled"}, messages=[{"role": "user", "content": f"제목 {len(rows)}개입니다.\n\n{lines}"}], output_config={"effort": "low", "format": SHAPE})


def read(message, n):
    """번호가 붙은 답에서 n개. 못 읽은 것은 None이고, 번호가 겹치거나 열에 하나 넘게 빠지면 묶음을 버린다."""
    if message.stop_reason != "end_turn":
        return None
    try:
        got = json.loads(next(b.text for b in message.content if b.type == "text"))["답"]
    except (ValueError, KeyError, StopIteration):
        return None
    found = [(int(m[1]), m[2]) for g in got if (m := re.fullmatch(r"(\d+)\D*?([A-R][-+0][01])", g.replace(" ", "")))]
    at = dict(found)
    return [at.get(i) for i in range(1, n + 1)] if len(at) == len(found) and len(at) >= n * .9 and max(at) <= n else None


def main(argv=None):
    import anthropic
    a = argparse.ArgumentParser()
    a.add_argument("--stocks", type=Path, required=True)
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--begin", default="2020-01")
    a.add_argument("--end", default="2099-12")
    a.add_argument("--dollars", type=float, required=True, help="이만큼 넘게 들 것 같으면 보내지 않는다")
    a.add_argument("--wait", type=int, default=100, help="결과를 기다리는 분")
    a = a.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    client, spent = anthropic.Anthropic(), 0
    for size in (SIZE, SIZE // 3):  # 답을 못 쓴 묶음은 작게 나눠 한 번만 더 읽힌다
        spent += once(client, a, size, spent)


def once(client, a, size, spent):
    """아직 읽지 않은 제목을 size개씩 묶어 읽히고 남긴다 → 쓴 돈."""
    parts = {f"{m}-{n}": d.iloc[n:n + size] for m, d in todo(a.stocks, a.out, a.begin.replace("-", ""), a.end.replace("-", "")).items() for n in range(0, len(d), size)}
    if not parts:
        print("읽을 제목 없음")
        return 0
    one = body(next(iter(parts.values())))
    tokens = client.messages.count_tokens(**{k: v for k, v in one.items() if k != "max_tokens"}).input_tokens
    guess = len(parts) * (tokens * PRICE[0] + size * 8 * PRICE[1]) / 1e6
    print(f"제목 {sum(map(len, parts.values()))}개, 묶음 {len(parts)}개, 들 돈 {guess:.2f}달러쯤", flush=True)
    if spent + guess > a.dollars:
        raise SystemExit("정한 금액을 넘어 보내지 않음")
    batch = client.messages.batches.create(requests=[{"custom_id": k, "params": body(d)} for k, d in parts.items()])
    print("묶음 번호", batch.id, flush=True)
    until = time.time() + a.wait * 60
    while batch.processing_status != "ended":
        if time.time() > until:
            client.messages.batches.cancel(batch.id)
            raise SystemExit("기다리는 시간을 넘어 멈춤")
        time.sleep(20)
        batch = client.messages.batches.retrieve(batch.id)
    got, paid, lost = {}, 0, 0
    for r in client.messages.batches.results(batch.id):
        v = None
        if r.result.type == "succeeded":
            u = r.result.message.usage
            paid += (u.input_tokens * PRICE[0] + u.output_tokens * PRICE[1]) / 1e6
            v = read(r.result.message, len(parts[r.custom_id]))
        elif lost == 0 and r.result.type == "errored":
            print("첫 오류:", r.result.error.error.type, r.result.error.error.message[:200])
        if v is None:
            lost += 1
            continue
        got.setdefault(r.custom_id[:6], []).append(parts[r.custom_id].assign(답=v))
    for m, v in got.items():
        f = a.out / f"event_{m}.parquet"
        d = pd.concat([*([pd.read_parquet(f)] if f.exists() else []), *v], ignore_index=True)
        d.to_parquet(f, compression="zstd", index=False)
    print(f"읽음 {sum(len(d) for v in got.values() for d in v)}개, 못 쓴 묶음 {lost}개, 쓴 돈 {paid:.2f}달러", flush=True)
    return paid


if __name__ == "__main__":
    main()
