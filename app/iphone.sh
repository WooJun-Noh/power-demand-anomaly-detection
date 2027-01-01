#!/usr/bin/env bash
# 맥에 이은 아이폰에 Siriusnaut을 깐다. 무료 Apple 계정이면 7일 뒤에 열리지 않으므로, 그때 다시 돌리면 덮어 깔린다(고른 설정은 남는다).
#   app/iphone.sh          아이폰에 깐다
#   app/iphone.sh ready    만들 준비만 한다(.github/workflows/app-iphone.yml이 쓴다)
# 처음 한 번: App Store에서 Xcode를 받아 열고 Settings › Accounts에 Apple 계정을 더한다. 아이폰은 선으로 잇고 「이 컴퓨터를 신뢰」를 누른 뒤,
# 설정 › 개인정보 보호 및 보안 › 개발자 모드를 켠다. 깐 뒤 처음 열 때는 설정 › 일반 › VPN 및 기기 관리에서 내 계정을 신뢰한다.
set -euo pipefail
cd "$(dirname "$0")"
need() { command -v "$1" > /dev/null || { echo "$2"; exit 1; }; }

need xcodebuild "Xcode가 없습니다. App Store에서 받아 한 번 연 뒤에 다시 해 주세요."
xcodebuild -version > /dev/null 2>&1 || { echo "Xcode를 아직 쓸 수 없습니다. 이렇게 한 번 해 주세요: sudo xcode-select -s /Applications/Xcode.app && sudo xcodebuild -runFirstLaunch"; exit 1; }
need node "Node.js가 없습니다. https://nodejs.org 에서 받아 주세요."
need rustup "Rust가 없습니다. https://rustup.rs 에서 받아 주세요."

rustup target add aarch64-apple-ios aarch64-apple-ios-sim
npm ci --no-audit --no-fund
node make.mjs
npm run -s tauri -- icon icon/icon.json > /dev/null   # ios init이 아이콘을 찾는다
rm -rf gen/apple
npm run -s tauri -- ios init --ci
npm run -s tauri -- icon icon/icon.json > /dev/null   # 새로 만든 아이폰 쪽에도 넣는다
node ios.mjs
[ "${1:-}" = ready ] && exit 0

# 누구의 이름으로 서명할지. Xcode에 더한 계정에서 읽고, 못 읽으면 직접 적게 한다
if [ -z "${APPLE_DEVELOPMENT_TEAM:-}" ]; then
  teams=$( (defaults read com.apple.dt.Xcode IDEProvisioningTeamByIdentifier 2> /dev/null || defaults read com.apple.dt.Xcode IDEProvisioningTeams 2> /dev/null || true) | sed -n 's/.*teamID = "*\([A-Z0-9]\{10\}\)"*;.*/\1/p' | sort -u)
  if [ "$(printf '%s' "$teams" | grep -c .)" != 1 ]; then
    echo "서명할 팀을 하나로 정하지 못했습니다. 찾은 것: ${teams:-없음}"
    echo "Xcode의 Settings › Accounts에서 팀 번호(열 글자)를 보고 이렇게 해 주세요: APPLE_DEVELOPMENT_TEAM=팀번호 app/iphone.sh"
    exit 1
  fi
  export APPLE_DEVELOPMENT_TEAM=$teams
fi
npm run -s tauri -- ios run --release --no-watch
