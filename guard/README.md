# guard — 다시 받을 수 없는 자료 지키기

**점검**: `health.py`가 순간 자료 실행마다 기록에 `점검 <이름>: 정상/문제 · 까닭`을 한 줄씩 찍습니다. 매일 아침 점검이 가장 최근 `snapshots` 실행의 이 줄을 읽습니다.

- 가장 최근 실행이 두 시간보다 오래되었으면 줄이 정상이어도 멈춘 것입니다.
- 순간 자료가 6시간 넘게 멈추면 GitHub 이슈로도 알립니다(`snapshots/`).

**사본**: 노트북이 비공개 저장소의 자료를 내려받아 아이클라우드에 둡니다. 다시 받을 수 없는 것은 셋입니다.

| 자료 | 있는 곳 |
|---|---|
| 순간 자료의 지난 날 | `business-data` 릴리스 `snapshots-YYYY-MM`의 `<원천>_<날짜>.jsonl.gz` |
| 순간 자료의 오늘 | `business-data`의 `live` 브랜치 |
| 전력 원자료 | 이 저장소 `data` 브랜치의 `raw/` |

`tables`와 `licenses` 브랜치는 포털에서 다시 받을 수 있습니다.
릴리스 파일은 GitHub API가 `digest`(sha256)를 알려 주므로, 사본의 sha256과 같은지 보면 됩니다.

노트북은 백업을 온전히 끝낼 때마다 `business-data` 저장소 `main`의 맨 위 커밋에 글을 하나 남깁니다. 읽기만 되는 토큰(Contents: Read-only)으로 됩니다.

    POST /repos/WooJun-Noh/business-data/commits/<sha>/comments
    {"body": "백업 {\"at\": \"2026-12-27T21:00:00+09:00\", \"through\": \"2026-12-26\"}"}

`through`는 그날까지의 묶음을 하나도 빠짐없이 받아 sha256까지 맞춘 마지막 날입니다. 하나라도 어긋나면 남기지 않습니다.
