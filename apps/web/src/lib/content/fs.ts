import fs from "node:fs";
import path from "node:path";

/**
 * Root of the course content. Defaults to the repository's `courses/` folder;
 * set CONTENT_ROOT (relative to apps/web or absolute) to build against
 * fixtures, e.g. CONTENT_ROOT=fixtures/courses.
 */
export const CONTENT_ROOT = path.resolve(process.cwd(), process.env.CONTENT_ROOT || "../../courses");


export function contentPath(...parts: string[]): string {
  return path.join(CONTENT_ROOT, ...parts);
}

export function exists(file: string): boolean {
  try {
    return fs.statSync(file).isFile();
  } catch {
    return false;
  }
}

export function readText(file: string): string | null {
  try {
    return fs.readFileSync(file, "utf8");
  } catch {
    return null;
  }
}

export function readJson<T>(file: string): T | null {
  const text = readText(file);
  if (text === null) return null;
  try {
    return JSON.parse(text) as T;
  } catch (error) {
    console.warn(`[content] invalid JSON in ${file}: ${(error as Error).message}`);
    return null;
  }
}

export function listFiles(dir: string): string[] {
  try {
    return fs
      .readdirSync(dir, { withFileTypes: true })
      .filter((entry) => entry.isFile())
      .map((entry) => entry.name)
      .sort();
  } catch {
    return [];
  }
}
