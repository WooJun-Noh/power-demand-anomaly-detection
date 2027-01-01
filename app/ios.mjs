/* 「tauri ios init」이 만든 것(app/gen/apple)에 우리 것을 더한다. 만든 것은 저장소에 두지 않으므로 앱을 만들 때마다 돌린다. Info.plist에 더할 것은 Info.ios.plist에 있다 */
import { copyFileSync, existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const APP = dirname(fileURLToPath(import.meta.url)), IOS = join(APP, "gen/apple"), SET = join(IOS, "Assets.xcassets/Mark.imageset");
if (!existsSync(join(IOS, "LaunchScreen.storyboard"))) throw new Error("gen/apple의 모양이 바뀜: LaunchScreen.storyboard가 없음");
copyFileSync(join(APP, "iphone/LaunchScreen.storyboard"), join(IOS, "LaunchScreen.storyboard"));
mkdirSync(SET, { recursive: true });
copyFileSync(join(APP, "iphone/mark.svg"), join(SET, "mark.svg"));
writeFileSync(join(SET, "Contents.json"), JSON.stringify({ images: [{ idiom: "universal", filename: "mark.svg" }], info: { author: "xcode", version: 1 }, properties: { "preserves-vector-representation": true } }));
