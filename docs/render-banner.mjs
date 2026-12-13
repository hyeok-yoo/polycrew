// Renders docs/banner.html to docs/banner.png and docs/banner.ko.png (2x, for the two READMEs) and
// docs/social-preview.png (1280x640, for GitHub's social preview, which is uploaded by hand in Settings).
// Needs playwright-core (PLAYWRIGHT_CORE env = path to the package), a local Chrome, and the Bahnschrift and
// Pretendard fonts (Bahnschrift ships with Windows 10+).
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core");
const here = path.dirname(fileURLToPath(import.meta.url));
const CHROME = process.env.CHROME || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const browser = await chromium.launch({ executablePath: CHROME, args: ["--force-color-profile=srgb"] });
for (const [scale, name, lang] of [[2, "banner.png", "en"], [2, "banner.ko.png", "ko"], [1, "social-preview.png", "en"]]) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 640 }, deviceScaleFactor: scale });
  await page.goto(pathToFileURL(path.join(here, "banner.html")).href + "?lang=" + lang);
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: path.join(here, name) });
  await page.close();
}
await browser.close();
