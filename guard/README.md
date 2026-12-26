# guard — 다시 받을 수 없는 자료 지키기

**멈춤 알림**: `health.py`가 순간 자료 실행마다 Healthchecks.io에 신호를 보냅니다. 신호가 끊기면(이 코드가 돌지 않아도) 그쪽에서 메일을 보냅니다.

- 기다리는 시간은 `CHECKS`에 있습니다. `STORE_TOKEN`이 끝나기 30일 전부터는 문제 신호를 보냅니다.
- 필요한 Secret은 `HC_API_KEY`(read-write)입니다. 없으면 상태만 기록에 찍습니다.
- `laptop-backup`은 노트북의 백업 프로그램이 스스로 신호를 보내는 자리입니다. 사흘 넘게 신호가 없으면 메일이 갑니다.

**사본**: 노트북이 비공개 저장소의 자료를 내려받아 아이클라우드에 둡니다. 다시 받을 수 없는 것은 셋입니다.

| 자료 | 있는 곳 |
|---|---|
| 순간 자료의 지난 날 | `business-data` 릴리스 `snapshots-YYYY-MM`의 `<원천>_<날짜>.jsonl.gz` |
| 순간 자료의 오늘 | `business-data`의 `live` 브랜치 |
| 전력 원자료 | 이 저장소 `data` 브랜치의 `raw/` |

`tables`와 `licenses` 브랜치는 포털에서 다시 받을 수 있습니다.
릴리스 파일은 GitHub API가 `digest`(sha256)를 알려 주므로, 사본의 sha256과 같은지 보면 됩니다.
