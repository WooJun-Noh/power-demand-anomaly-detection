#!/bin/bash
# out/*.json과 out/chart/*.json을 data 브랜치의 dashboard/에 올린다. 한 실행에서 두 번 불러도 된다(지수와 주가를 집값보다 먼저 올린다).
set -e
git fetch -q origin data
if [ -d store ]; then git worktree remove --force store; fi
git worktree add -q store FETCH_HEAD
cd store
git checkout -q -B data
mkdir -p dashboard
cp ../out/*.json dashboard/
if [ -d ../out/chart ]; then mkdir -p dashboard/chart && cp ../out/chart/*.json dashboard/chart/; fi  # 기간마다의 그래프(charts.py)
git add dashboard
if git diff --cached --quiet; then exit 0; fi
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
git commit -qm "money: $(TZ=Asia/Seoul date '+%Y-%m-%d %H:%M KST')"
for i in 1 2 3 4 5; do
  if git push -q origin data; then exit 0; fi
  git fetch -q origin data && git rebase -q -X theirs FETCH_HEAD || exit 1
  sleep $((i * 5))
done
exit 1
