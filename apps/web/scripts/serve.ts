/** Serve out/ the way GitHub Pages does, under /courses/. Usage: bun scripts/serve.ts [port] */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const OUT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../out");
const port = Number(process.argv[2] ?? 4600);

Bun.serve({
  port,
  fetch(req) {
    const url = new URL(req.url);
    if (url.pathname === "/" || url.pathname === "/courses") return Response.redirect(`/courses/`, 301);
    if (!url.pathname.startsWith("/courses/")) return new Response("Not under /courses/", { status: 404 });
    const rel = decodeURIComponent(url.pathname.slice("/courses".length));
    let file = path.join(OUT, rel);
    if (!file.startsWith(OUT)) return new Response("Bad path", { status: 400 });
    if (fs.existsSync(file) && fs.statSync(file).isDirectory()) {
      if (!rel.endsWith("/")) return Response.redirect(url.pathname + "/" + url.search, 301);
      file = path.join(file, "index.html");
    }
    if (!fs.existsSync(file) && fs.existsSync(file + ".html")) file += ".html";
    if (fs.existsSync(file)) return new Response(Bun.file(file));
    return new Response(Bun.file(path.join(OUT, "404.html")), { status: 404, headers: { "Content-Type": "text/html" } });
  },
});
console.log(`Serving ${OUT} at http://localhost:${port}/courses/`);
