"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Icon } from "@astryxdesign/core/Icon";
import { ChevronLeft, ChevronRight, MoveHorizontal, Pause, Play, RotateCcw } from "lucide-react";
import { animCaptions, animInterval, animSteps, type AnimSpec } from "@/lib/content/anim";
import { AnimFrame } from "./frames";

/** True when the reader asked the OS for reduced motion. */
export function useReducedMotion(): boolean {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const mq = window.matchMedia?.("(prefers-reduced-motion: reduce)");
    if (!mq) return;
    setReduced(mq.matches);
    const on = () => setReduced(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduced;
}

/**
 * An animated, steppable figure for one ```anim block in an article.
 *
 * Server render (and readers without JavaScript): the final frame plus the
 * list of every step caption. After hydration it resets to the first step
 * and autoplays once when it scrolls into view, stopping on the last step.
 * With reduced motion nothing autoplays and transitions are instant.
 */
export function AnimFigure({ spec }: { spec: AnimSpec }) {
  const total = animSteps(spec);
  const last = total - 1;
  const captions = animCaptions(spec);
  const interval = animInterval(spec);
  const [step, setStep] = useState(last);
  const [prev, setPrev] = useState<number | undefined>(undefined);
  const [isPlaying, setPlaying] = useState(false);
  const [isReady, setReady] = useState(false);
  const reduced = useReducedMotion();
  const root = useRef<HTMLElement>(null);
  const hasAutoplayed = useRef(false);
  const stepRef = useRef(last);

  // Hydrated: start from the first step. Motion is switched on a frame later
  // so the jump from the server's final frame to step 1 is not animated.
  useEffect(() => {
    stepRef.current = 0;
    setStep(0);
    const raf = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(raf);
  }, []);

  const go = useCallback(
    (n: number) => {
      const cur = stepRef.current;
      const next = Math.min(Math.max(n, 0), last);
      stepRef.current = next;
      setPrev(next === cur + 1 ? cur : undefined);
      setStep(next);
    },
    [last],
  );

  // Autoplay once when at least 40% of the figure is on screen.
  useEffect(() => {
    if (!isReady || reduced || hasAutoplayed.current || !root.current || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting) && !hasAutoplayed.current) {
          hasAutoplayed.current = true;
          setPlaying(true);
          io.disconnect();
        }
      },
      { threshold: 0.4 },
    );
    io.observe(root.current);
    return () => io.disconnect();
  }, [isReady, reduced]);

  useEffect(() => {
    if (!isPlaying) return;
    if (step >= last) {
      setPlaying(false);
      return;
    }
    const t = setTimeout(() => go(step + 1), interval);
    return () => clearTimeout(t);
  }, [isPlaying, step, last, interval, go]);

  const togglePlay = useCallback(() => {
    if (isPlaying) return setPlaying(false);
    hasAutoplayed.current = true;
    if (step >= last) go(0);
    setPlaying(true);
  }, [isPlaying, step, last, go]);

  const manual = (n: number) => {
    hasAutoplayed.current = true;
    setPlaying(false);
    go(n);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const k = e.key;
    if (k === "ArrowRight") manual(step + 1);
    else if (k === "ArrowLeft") manual(step - 1);
    else if (k === "Home") manual(0);
    else if (k === "End") manual(last);
    else if ((k === " " || k === "k") && e.target === e.currentTarget) togglePlay();
    else return;
    e.preventDefault();
  };

  const motion = isReady && !reduced;

  return (
    <figure
      ref={root}
      className="ss-anim"
      data-type={spec.type}
      data-ready={isReady ? "true" : undefined}
      data-motion={motion ? "true" : undefined}>
      <header className="ss-anim-head-row">
        <strong className="ss-anim-title">{spec.title}</strong>
        <span className="ss-anim-count" aria-hidden="true">
          {step + 1} / {total}
        </span>
      </header>
      <section
        className="ss-anim-stage"
        tabIndex={0}
        role="group"
        aria-roledescription="animation"
        aria-label={`${spec.title}. Use the left and right arrow keys to step, space to play or pause.`}
        onKeyDown={onKeyDown}>
        <AnimFrame spec={spec} step={step} prev={prev} motion={motion} />
      </section>
      {(spec.type === "graph" || spec.type === "sequence") && (
        <p className="ss-anim-scroll-hint">
          <Icon icon={MoveHorizontal} size="sm" />
          <span>Swipe to explore the full diagram</span>
        </p>
      )}
      <p className="ss-anim-caption" aria-live="polite">
        <span className="ss-visually-hidden">
          Step {step + 1} of {total}:{" "}
        </span>
        {captions[step]}
      </p>
      <nav className="ss-anim-controls" aria-label={`${spec.title} controls`}>
        <IconButton label="Restart" tooltip="Restart" variant="ghost" size="sm" icon={<Icon icon={RotateCcw} size="sm" />} onClick={() => {
          go(0);
          hasAutoplayed.current = true;
          setPlaying(!reduced);
        }} />
        <IconButton label="Previous step" tooltip="Previous (←)" variant="ghost" size="sm" icon={<Icon icon={ChevronLeft} size="sm" />} onClick={() => manual(step - 1)} isDisabled={step === 0} />
        <IconButton
          label={isPlaying ? "Pause" : step >= last ? "Play from the start" : "Play"}
          tooltip={isPlaying ? "Pause (space)" : "Play (space)"}
          variant="secondary"
          size="sm"
          icon={<Icon icon={isPlaying ? Pause : Play} size="sm" />}
          onClick={togglePlay}
        />
        <IconButton label="Next step" tooltip="Next (→)" variant="ghost" size="sm" icon={<Icon icon={ChevronRight} size="sm" />} onClick={() => manual(step + 1)} isDisabled={step === last} />
        <ol className="ss-anim-dots">
          {captions.map((c, i) => (
            <li key={i}>
              <button
                type="button"
                className="ss-anim-dot"
                aria-label={`Step ${i + 1}: ${c}`}
                aria-current={i === step ? "step" : undefined}
                data-done={i < step ? "true" : undefined}
                onClick={() => manual(i)}
              />
            </li>
          ))}
        </ol>
      </nav>
      {spec.caption && <figcaption className="ss-anim-figcaption">{spec.caption}</figcaption>}
      <details className="ss-anim-steps">
        <summary>All {total} steps</summary>
        <ol>
          {captions.map((c, i) => (
            <li key={i}>{c}</li>
          ))}
        </ol>
      </details>
    </figure>
  );
}

/** Slide version: no controls; the presenter drives `step` from the keyboard. */
export function AnimStage({ spec, step, prev, isAnimated = false }: { spec: AnimSpec; step?: number; prev?: number; isAnimated?: boolean }) {
  const total = animSteps(spec);
  const s = Math.min(Math.max(step ?? total - 1, 0), total - 1);
  const captions = animCaptions(spec);
  return (
    <figure className="ss-anim ss-anim-slide" data-type={spec.type} data-motion={isAnimated ? "true" : undefined} data-ready="true">
      <section className="ss-anim-stage">
        <AnimFrame spec={spec} step={s} prev={prev} motion={isAnimated} />
      </section>
      <p className="ss-anim-caption" aria-live={isAnimated ? "polite" : undefined}>
        <span className="ss-anim-step-tag">
          {s + 1}/{total}
        </span>{" "}
        {captions[s]}
      </p>
    </figure>
  );
}
