import { existsSync, readFileSync } from "node:fs";
import { extname, join } from "node:path";

const ROOT = join(import.meta.dirname, "..", "..");
const TYPES = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".json": "application/json",
  ".svg": "image/svg+xml",
  ".webp": "image/webp",
};
// The site's paths, mapped to the files tools/build_site.sh copies there.
const SITE = [
  [/^\/$/, "tools/site/index.html"],
  [/^\/images\/(.+)$/, "docs/images/$1"],
  [/^\/wrapped\/$/, "tools/site/wrapped/index.html"],
  [/^\/wrapped\/card\.js$/, "tools/site/wrapped/card.js"],
  [/^\/demo\/$/, "tools/site/demo/index.html"],
  [/^\/demo\/demo\.json$/, null],
  [/^\/demo\/game-ledger-panel\.js$/, "custom_components/game_ledger/frontend/game-ledger-panel.js"],
];

export async function serve(page, dataPath = "tests/ui/fixtures/demo.json") {
  const missing = [];
  await page.route("http://site.test/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const hit = SITE.find(([re]) => re.test(path));
    const file = hit && join(ROOT, hit[1] === null ? dataPath : path.replace(hit[0], hit[1]));
    if (!file || !existsSync(file)) {
      missing.push(path);
      return route.fulfill({ status: 404, body: "" });
    }
    return route.fulfill({ body: readFileSync(file), contentType: TYPES[extname(file)] });
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  return { missing, errors };
}
