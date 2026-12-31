#!/bin/bash
# 비공개 저장소(STORE)의 charts 브랜치에서 날마다의 종가 묶음을 받아 새 날을 더하고(charts.py), 커밋 하나로 새로 쓴다. 저장소가 커지지 않는다.
# 이 실행의 기록은 누구나 본다. 묶음의 내용은 찍지 않는다.
set -e
if [ -z "$STORE_TOKEN" ]; then echo "::notice::STORE_TOKEN이 없어 건너뜀"; exit 0; fi
if [ "$(GH_TOKEN="$STORE_TOKEN" gh api "repos/$STORE" --jq .private)" != true ]; then echo "::error::$STORE 가 비공개가 아니거나 토큰이 닿지 않음"; exit 1; fi
pip install -q pyarrow
rm -rf box && git clone -q --depth 1 -b charts "https://x-access-token:${STORE_TOKEN}@github.com/${STORE}.git" box
# 포털이 잠깐 끊기면 답이 읽는 5년과 올해의 변화가 하루 동안 빠지므로, 1분 쉬었다 두 번 더 해 본다
for n in 1 2 3; do
  python part5_money/charts.py --store box --out out/chart --mend out && break
  if [ "$n" = 3 ]; then exit 1; fi
  sleep 60
done
cd box && rm -rf out
git checkout -q --orphan new
git add -A
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -qm "charts: $(TZ=Asia/Seoul date '+%Y-%m-%d')"
git push -q --force origin new:charts
cd .. && rm -rf box
