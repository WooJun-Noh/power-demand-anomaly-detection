#!/bin/bash
# 서명 없는 APK에 서명한다: app/sign.sh <서명 없는 APK> <만들 APK> <열쇠 폴더>
# 열쇠 폴더에는 siriusnaut.p12와 password.txt가 있다. 저장소에는 두지 않는다. 도구: apt-get install apksigner zipalign
set -euo pipefail
zipalign -c -p 4 "$1" || { echo "정렬되지 않은 APK입니다" >&2; exit 1; }
apksigner sign --ks "$3/siriusnaut.p12" --ks-type PKCS12 --ks-pass "file:$3/password.txt" --ks-key-alias siriusnaut --out "$2" "$1"
apksigner verify --print-certs "$2" | grep -i "SHA-256 digest" | head -1
