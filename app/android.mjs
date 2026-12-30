/* 「tauri android init」이 만든 것(app/gen/android)에 우리 것을 더한다. 만든 것은 저장소에 두지 않으므로 설치 파일을 만들 때마다 돌린다 */
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const APP = dirname(fileURLToPath(import.meta.url)), MAIN = join(APP, "gen/android/app/src/main");
function change(file, was, is) {
  const p = join(MAIN, file), s = readFileSync(p, "utf8");
  if (s.split(was).length !== 2) throw new Error(`${file}: 고칠 자리를 찾지 못함: ${was}`);
  writeFileSync(p, s.replace(was, is));
}

copyFileSync(join(APP, "android/MainActivity.kt"), join(MAIN, "java/io/github/woojunnoh/siriusnaut/MainActivity.kt"));
// 「내 동네」를 현재 위치로 고를 때만 묻는다
change("AndroidManifest.xml", '<uses-permission android:name="android.permission.INTERNET" />', `<uses-permission android:name="android.permission.INTERNET" />
    <uses-permission android:name="android.permission.ACCESS_COARSE_LOCATION" />
    <uses-permission android:name="android.permission.ACCESS_FINE_LOCATION" />`);
// 여는 동안 보이는 바탕은 늘 흰색이다. 첫 장면이 흰 바탕의 표지에서 이어진다
const style = more => `<?xml version="1.0" encoding="utf-8"?>
<resources>
    <style name="Theme.siriusnaut" parent="Theme.MaterialComponents.DayNight.NoActionBar">
        <item name="android:windowBackground">@android:color/white</item>${more}
    </style>
</resources>
`;
for (const [dir, more] of [["values", ""], ["values-night", ""], ["values-v31", '\n        <item name="android:windowSplashScreenBackground">@android:color/white</item>'], ["values-night-v31", '\n        <item name="android:windowSplashScreenBackground">@android:color/white</item>']]) {
  mkdirSync(join(MAIN, "res", dir), { recursive: true });
  writeFileSync(join(MAIN, "res", dir, "themes.xml"), style(more));
}
if (!readFileSync(join(MAIN, "AndroidManifest.xml"), "utf8").includes("@style/Theme.siriusnaut")) throw new Error("앱의 모양 이름이 바뀜");
