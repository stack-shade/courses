"use client";

import { useCallback, useSyncExternalStore } from "react";

/**
 * Lesson completion lives in localStorage only (no accounts):
 * key "ss-courses:progress:<course>" → JSON array of completed lesson slugs.
 */
const key = (course: string) => `ss-courses:progress:${course}`;
const EVENT = "ss-progress";
const EMPTY: string[] = [];
const snapshots = new Map<string, { raw: string | null; value: string[] }>();

function read(course: string): string[] {
  let raw: string | null = null;
  try {
    raw = localStorage.getItem(key(course));
  } catch {
    return EMPTY;
  }
  const prev = snapshots.get(course);
  if (prev && prev.raw === raw) return prev.value;
  let value: string[] = EMPTY;
  try {
    const parsed = raw ? JSON.parse(raw) : [];
    value = Array.isArray(parsed) ? parsed.filter((s) => typeof s === "string") : EMPTY;
  } catch {
    value = EMPTY;
  }
  snapshots.set(course, { raw, value });
  return value;
}

function subscribe(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener(EVENT, callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener(EVENT, callback);
  };
}

export function useProgress(course: string) {
  const completed = useSyncExternalStore(
    subscribe,
    () => read(course),
    () => EMPTY,
  );
  const setDone = useCallback(
    (slug: string, done: boolean) => {
      const next = new Set(read(course));
      if (done) next.add(slug);
      else next.delete(slug);
      try {
        localStorage.setItem(key(course), JSON.stringify([...next]));
      } catch {
        // Storage unavailable: progress is simply not remembered.
      }
      window.dispatchEvent(new Event(EVENT));
    },
    [course],
  );
  const reset = useCallback(() => {
    try {
      localStorage.removeItem(key(course));
    } catch {}
    window.dispatchEvent(new Event(EVENT));
  }, [course]);
  return { completed, isDone: (slug: string) => completed.includes(slug), setDone, reset };
}
