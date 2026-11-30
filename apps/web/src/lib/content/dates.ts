import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { CONTENT_ROOT } from "./fs";

/**
 * Last-modified dates for the sitemap and structured data. In CI (or with
 * GIT_DATES=1) the last commit that touched each content file, read once from
 * `git log`; elsewhere, or if git is unavailable, the file's mtime.
 */
let gitDates: Map<string, string> | null | undefined;

function loadGitDates(): Map<string, string> | null {
  if (!(process.env.CI || process.env.GIT_DATES === "1")) return null;
  try {
    const top = execFileSync("git", ["rev-parse", "--show-toplevel"], { cwd: CONTENT_ROOT, encoding: "utf8" }).trim();
    const out = execFileSync("git", ["log", "--format=%x00%cI", "--name-only", "--", path.relative(top, CONTENT_ROOT) || "."], {
      cwd: top,
      encoding: "utf8",
      maxBuffer: 64 * 1024 * 1024,
    });
    const map = new Map<string, string>();
    let date = "";
    for (const line of out.split("\n")) {
      if (line.startsWith("\0")) date = line.slice(1);
      else if (line.trim() && !map.has(line.trim())) map.set(path.join(top, line.trim()), date);
    }
    return map;
  } catch {
    return null;
  }
}

/** ISO date of the newest of the given files (missing files are skipped). */
export function lastModified(...files: string[]): string | undefined {
  if (gitDates === undefined) gitDates = loadGitDates();
  let best: string | undefined;
  for (const file of files) {
    let d = gitDates?.get(path.resolve(file));
    if (!d) {
      try {
        d = fs.statSync(file).mtime.toISOString();
      } catch {
        continue;
      }
    }
    if (!best || new Date(d) > new Date(best)) best = d;
  }
  return best;
}
