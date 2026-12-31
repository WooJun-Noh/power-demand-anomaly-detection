// 앱 아이콘을 만든다: node site/app/icons.cjs. 표지는 site/icon.svg의 도형 그대로이고, 고르신 로고 보기(12/30)와 같은 흰 바탕에 검은 표지다.
// icon: 컴퓨터(모서리를 둥글게), mask: 안드로이드(기기가 모양대로 자르므로 표지를 가운데로 모음), apple: 아이폰(모서리는 기기가 자름)
const { chromium } = require("playwright");
const fs = require("fs"), path = require("path");
const mark = /<path[^>]*\/><circle[^>]*\/>/.exec(fs.readFileSync(path.join(__dirname, "../icon.svg"), "utf8"))[0];
const TALL = 54.5;  // 64칸 가운데 표지의 높이
(async () => {
  const b = await chromium.launch(), p = await b.newPage();
  for (const [name, size, part, round] of [["icon-192", 192, .59, .22], ["icon-512", 512, .59, .22], ["mask-192", 192, .5, 0], ["mask-512", 512, .5, 0], ["apple-180", 180, .59, 0]]) {
    const k = size * part / TALL, off = size / 2 - 32 * k;
    await p.setViewportSize({ width: size, height: size });
    await p.setContent(`<body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" style="display:block"><rect width="${size}" height="${size}" rx="${size * round}" fill="#fff"/><g color="#141414" transform="translate(${off} ${off}) scale(${k})">${mark}</g></svg>`);
    await p.screenshot({ path: path.join(__dirname, `${name}.png`), omitBackground: round > 0 });
  }
  // badge: 안드로이드의 위쪽 띠에 뜨는 알림 표시. 기기가 모양만 쓰므로 바탕 없이 흰 표지만 둔다
  await p.setViewportSize({ width: 96, height: 96 });
  await p.setContent(`<body style="margin:0"><svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" style="display:block"><g color="#fff" transform="translate(${48 - 32 * 1.45} ${48 - 32 * 1.45}) scale(1.45)">${mark}</g></svg>`);
  await p.screenshot({ path: path.join(__dirname, "badge-96.png"), omitBackground: true });
  await b.close();
})();
