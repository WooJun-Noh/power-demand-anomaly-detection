#!/bin/bash
# 비공개 저장소(STORE)의 릴리스에서 파일을 내려받고 올린다. 릴리스 하나에는 파일을 1,000개까지만 둘 수 있어 news-titles가 차면 news-titles-2에 둔다.
#   shelf.sh take '꼴' 폴더     두 곳 모두에서 이름이 꼴에 맞는 것을 받는다. 이미 있는 파일은 그대로 둔다. 맞는 것이 하나도 없으면 1, 닿지 못하면 2로 끝난다(닿지 못한 것을 「아직 없음」으로 읽으면 쌓아 둔 달을 사흘 치로 덮는다)
#   shelf.sh put 파일 ...       이미 있는 이름은 있던 곳에 바꿔 올리고, 새 이름은 둘째 곳에 올린다
set -euo pipefail
FIRST=news-titles SECOND=news-titles-2
names() {  # 릴리스의 파일 이름들. 릴리스가 아직 없으면 아무것도 내지 않고, 닿지 못하면 2로 끝난다
  local out
  if out=$(gh api "repos/$STORE/releases/tags/$1" --jq '.assets[].name' 2>&1); then echo "$out"; elif grep -q "HTTP 404" <<< "$out"; then return 0; else echo "$1 에 닿지 못함" >&2; return 2; fi
}

case "$1" in
  take)
    found=1
    for tag in $FIRST $SECOND; do
      all=$(names $tag) || exit 2
      hit=""
      while read -r n; do [[ "$n" == $2 ]] && hit=1; done <<< "$all"
      [ -n "$hit" ] || continue
      gh release download $tag -R "$STORE" -p "$2" -D "$3" --skip-existing || exit 2
      found=0
    done
    exit $found ;;
  put)
    shift
    have=$(names $FIRST)
    old=() new=()
    for f in "$@"; do if grep -qxF "$(basename "$f")" <<< "$have"; then old+=("$f"); else new+=("$f"); fi; done
    if [ ${#new[@]} -gt 0 ]; then
      gh api "repos/$STORE/releases/tags/$SECOND" --silent 2> /dev/null || gh release create $SECOND -R "$STORE" --title $SECOND --notes "news-titles가 1,000개로 차서 이어 두는 곳" --latest=false
      gh release upload $SECOND "${new[@]}" -R "$STORE" --clobber
    fi
    [ ${#old[@]} -eq 0 ] || gh release upload $FIRST "${old[@]}" -R "$STORE" --clobber ;;
esac
