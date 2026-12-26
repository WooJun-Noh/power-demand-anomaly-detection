# guard — 다시 받을 수 없는 자료 지키기

| 하는 일 | 어디에 | 언제 |
|---|---|---|
| 사본(`copy.py`) | Hugging Face의 비공개 자료 저장소 `business-data-copy` | 세 시간마다, 하루 묶음이 생기면 바로 |
| 되살리기 시험(`restore-check.yml`) | Actions | 일요일 12:10 |
| 살아 있다는 신호(`health.py`) | Healthchecks.io | 순간 자료 실행마다 |

- 사본은 올린 뒤 도로 내려받아 원본과 같은지 봅니다. 저장소가 비공개가 아니면 올리지 않습니다.
- GitHub가 통째로 없어져도 잃는 것은 마지막 세 시간쯤입니다.
- 되살리려면 `HF_TOKEN`을 두고 `python -m guard.copy --restore 2026-12-26 --into out`.
- 신호가 끊기면(이 코드가 돌지 않아도) Healthchecks.io가 메일을 보냅니다. 기다리는 시간은 `health.py`의 `CHECKS`에 있습니다.
- 필요한 Secret: `HF_TOKEN`(Write), `HC_API_KEY`(read-write). 없으면 그 일만 건너뜁니다.
- `STORE_TOKEN`이 끝나기 30일 전부터 문제 신호를 보냅니다. Hugging Face 무료 비공개 용량은 100GB입니다.
