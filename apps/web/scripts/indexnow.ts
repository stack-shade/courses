/**
 * Submit every URL in the built sitemap (out/sitemap.xml) to IndexNow
 * (Bing, Yandex, Seznam, Naver and others share submissions).
 * The key is served from public/<key>.txt at https://stack-shade.github.io/courses/<key>.txt.
 * Run after a successful deploy: bun scripts/indexnow.ts
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const KEY = "28872d6d9140c64cc1bc9df06aa6cc1c";
const HOST = "stack-shade.github.io";
const KEY_LOCATION = `https://${HOST}/courses/${KEY}.txt`;
const ENDPOINT = "https://api.indexnow.org/indexnow";
const BATCH = 10_000;

const sitemap = path.join(ROOT, "out/sitemap.xml");
if (!fs.existsSync(sitemap)) {
  console.error(`[indexnow] ${sitemap} not found; run the build first`);
  process.exit(1);
}
if (!fs.existsSync(path.join(ROOT, "public", `${KEY}.txt`))) {
  console.error(`[indexnow] key file public/${KEY}.txt is missing`);
  process.exit(1);
}
const urls = [...fs.readFileSync(sitemap, "utf8").matchAll(/<loc>\s*([^<\s]+)\s*<\/loc>/g)]
  .map((m) => m[1].replace(/&amp;/g, "&"))
  .filter((u) => new URL(u).host === HOST);
console.log(`[indexnow] ${urls.length} URLs from out/sitemap.xml`);

let failed = false;
for (let i = 0; i < urls.length; i += BATCH) {
  const urlList = urls.slice(i, i + BATCH);
  const res = await fetch(ENDPOINT, {
    method: "POST",
    headers: { "Content-Type": "application/json; charset=utf-8" },
    body: JSON.stringify({ host: HOST, key: KEY, keyLocation: KEY_LOCATION, urlList }),
  });
  const body = (await res.text()).slice(0, 300);
  console.log(`[indexnow] batch ${i / BATCH + 1}: ${urlList.length} URLs -> HTTP ${res.status} ${res.statusText}${body ? " " + body : ""}`);
  // 200 OK and 202 Accepted are success; 4xx means the key or URLs were rejected.
  if (res.status !== 200 && res.status !== 202) failed = true;
}
process.exit(failed ? 1 : 0);
