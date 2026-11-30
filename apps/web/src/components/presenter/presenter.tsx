"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Icon } from "@astryxdesign/core/Icon";
import { Card } from "@astryxdesign/core/Card";
import { HStack, VStack } from "@astryxdesign/core/Stack";
import { Text } from "@astryxdesign/core/Text";
import { Heading } from "@astryxdesign/core/Heading";
import { Button } from "@astryxdesign/core/Button";
import { Kbd } from "@astryxdesign/core/Kbd";
import { Dialog } from "@astryxdesign/core/Dialog";
import { Banner } from "@astryxdesign/core/Banner";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  Download,
  Expand,
  Eye,
  Grid3x3,
  Keyboard,
  Moon,
  NotebookPen,
  MonitorSpeaker,
  Printer,
  Sun,
  Video,
  VideoOff,
} from "lucide-react";
import type { Deck } from "@/lib/content/slides";
import { animSteps } from "@/lib/content/anim";
import { useColorMode } from "@/app/providers";
import { SlideView, type DiagramMap } from "./slide-view";
import { Webcam } from "./webcam";

export interface PresenterProps {
  deck: Deck;
  diagrams: DiagramMap;
  deckId: string;
  backHref: string;
  backLabel: string;
  pptxHref?: string;
}

const KEYS: [string, string][] = [
  ["→ Space PageDown", "Next step or slide"],
  ["← PageUp", "Previous step or slide"],
  ["Home End", "First / last slide"],
  ["F", "Full screen"],
  ["N", "Speaker notes"],
  ["P", "Presenter view (new window)"],
  ["O", "Slide overview"],
  ["W", "Webcam on / off"],
  ["Shift W", "Webcam size"],
  ["R", "Reveal quiz answer"],
  ["T", "Light / dark"],
  ["?", "This help"],
];

function readHash(total: number): number {
  const n = parseInt(window.location.hash.replace("#", ""), 10);
  return Number.isFinite(n) ? Math.min(Math.max(n - 1, 0), total - 1) : 0;
}

export function Presenter({ deck, diagrams, deckId, backHref, backLabel, pptxHref }: PresenterProps) {
  const total = deck.slides.length;
  const [index, setIndex] = useState(0);
  // Step of an `anim` slide; the right arrow walks through it before moving on.
  const [anim, setAnim] = useState<{ step: number; prev?: number }>({ step: 0 });
  const [isNotes, setNotes] = useState(false);
  const [isOverview, setOverview] = useState(false);
  const [isHelp, setHelp] = useState(false);
  const [isRevealed, setRevealed] = useState(false);
  const [isWebcam, setWebcam] = useState(false);
  const [webcamSize, setWebcamSize] = useState(1);
  const [isIdle, setIdle] = useState(false);
  const [isPresenterView, setPresenterView] = useState(false);
  const [startedAt] = useState(() => Date.now());
  const [now, setNow] = useState(() => Date.now());
  const channel = useRef<BroadcastChannel | null>(null);
  const { mode, toggle } = useColorMode();

  const stepsOf = useCallback((i: number) => {
    const s = deck.slides[i];
    return s?.layout === "anim" && s.anim ? animSteps(s.anim) : 0;
  }, [deck]);

  const go = useCallback(
    (i: number, broadcast = true, step?: number) => {
      const next = Math.min(Math.max(i, 0), total - 1);
      setIndex(next);
      setRevealed(false);
      const st = step ?? 0;
      setAnim({ step: st });
      if (broadcast) channel.current?.postMessage({ type: "goto", index: next, step: st });
    },
    [total],
  );

  const setStep = useCallback((step: number, prev?: number, broadcast = true) => {
    setAnim({ step, prev });
    if (broadcast) channel.current?.postMessage({ type: "step", step, prev });
  }, []);

  /** Next anim step if there is one, else the next slide. */
  const forward = useCallback(() => {
    const steps = stepsOf(index);
    if (steps && anim.step < steps - 1) setStep(anim.step + 1, anim.step);
    else if (index < total - 1) go(index + 1);
  }, [stepsOf, index, anim.step, setStep, go, total]);

  /** Previous anim step if there is one, else the previous slide (an anim slide shows its last step). */
  const backward = useCallback(() => {
    if (stepsOf(index) && anim.step > 0) setStep(anim.step - 1);
    else if (index > 0) go(index - 1, true, Math.max(0, stepsOf(index - 1) - 1));
  }, [stepsOf, index, anim.step, setStep, go]);

  // Initial slide from the URL hash; presenter view from ?view=presenter.
  useEffect(() => {
    setIndex(readHash(total));
    setPresenterView(new URLSearchParams(window.location.search).get("view") === "presenter");
    const onHash = () => go(readHash(total));
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, [total, go]);

  useEffect(() => {
    const url = `${window.location.pathname}${window.location.search}#${index + 1}`;
    if (window.location.hash !== `#${index + 1}`) history.replaceState(null, "", url);
  }, [index]);

  // Audience and presenter windows stay in step.
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    const ch = new BroadcastChannel(`ss-deck:${deckId}`);
    channel.current = ch;
    ch.onmessage = (e: MessageEvent<{ type: string; index: number; revealed?: boolean; step?: number; prev?: number }>) => {
      if (e.data?.type === "goto") go(e.data.index, false, e.data.step);
      if (e.data?.type === "step") setStep(e.data.step ?? 0, e.data.prev, false);
      if (e.data?.type === "reveal") setRevealed(Boolean(e.data.revealed));
    };
    return () => ch.close();
  }, [deckId, go, setStep]);

  const reveal = useCallback(() => {
    setRevealed((r) => {
      channel.current?.postMessage({ type: "reveal", revealed: !r });
      return !r;
    });
  }, []);

  const fullscreen = useCallback(() => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void document.documentElement.requestFullscreen?.();
  }, []);

  const openPresenter = useCallback(() => {
    const url = `${window.location.pathname}?view=presenter#${index + 1}`;
    window.open(url, `ss-presenter-${deckId}`, "popup,width=1280,height=800");
  }, [index, deckId]);

  // Keyboard shortcuts.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(target.tagName))) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const k = e.key;
      if (k === "ArrowRight" || k === "PageDown" || (k === " " && !e.shiftKey)) {
        e.preventDefault();
        forward();
      } else if (k === "ArrowLeft" || k === "PageUp" || (k === " " && e.shiftKey)) {
        e.preventDefault();
        backward();
      } else if (k === "Home") go(0);
      else if (k === "End") go(total - 1, true, Math.max(0, stepsOf(total - 1) - 1));
      else if (k === "f" || k === "F") fullscreen();
      else if (k === "n" || k === "N") setNotes((v) => !v);
      else if (k === "o" || k === "O") setOverview((v) => !v);
      else if (k === "p" || k === "P") openPresenter();
      else if (k === "W") setWebcamSize((s) => (s + 1) % 3);
      else if (k === "w") setWebcam((v) => !v);
      else if (k === "r" || k === "R") reveal();
      else if (k === "t" || k === "T") toggle();
      else if (k === "?") setHelp((v) => !v);
      else if (k === "Escape") {
        setOverview(false);
        setHelp(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go, forward, backward, stepsOf, total, fullscreen, openPresenter, reveal, toggle]);

  // Hide the toolbar and cursor when the mouse is still (clean recordings).
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout>;
    const wake = () => {
      setIdle(false);
      clearTimeout(timer);
      timer = setTimeout(() => setIdle(true), 2500);
    };
    wake();
    window.addEventListener("pointermove", wake);
    window.addEventListener("keydown", wake);
    return () => {
      clearTimeout(timer);
      window.removeEventListener("pointermove", wake);
      window.removeEventListener("keydown", wake);
    };
  }, []);

  useEffect(() => {
    if (!isPresenterView) return;
    const t = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(t);
  }, [isPresenterView]);

  const slide = deck.slides[index];
  if (!slide) return null;

  const printDeck = (
    <section className="ss-print-deck" aria-hidden="true">
      {deck.slides.map((s) => (
        <SlideView key={s.index} slide={s} total={total} deckTitle={deck.title} diagrams={diagrams} />
      ))}
    </section>
  );

  if (isPresenterView) {
    const next = deck.slides[index + 1];
    const elapsed = Math.floor((now - startedAt) / 1000);
    return (
      <main className="ss-presenter" aria-label="Presenter view">
        <HStack gap={3} vAlign="center" justify="between" className="col-span-2">
          <HStack gap={2} vAlign="center">
            <IconButton label="Previous" variant="secondary" icon={<Icon icon={ChevronLeft} size="sm" />} onClick={backward} />
            <IconButton label="Next" variant="primary" icon={<Icon icon={ChevronRight} size="sm" />} onClick={forward} />
            <Text weight="semibold" hasTabularNumbers>
              Slide {index + 1} / {total}
              {stepsOf(index) > 0 && ` · step ${anim.step + 1} / ${stepsOf(index)}`}
            </Text>
          </HStack>
          <Text type="large" weight="semibold" hasTabularNumbers>
            {String(Math.floor(elapsed / 60)).padStart(2, "0")}:{String(elapsed % 60).padStart(2, "0")}
          </Text>
          <HStack gap={2}>
            {slide.layout === "quiz" && <Button label={isRevealed ? "Hide answer" : "Reveal answer"} variant="secondary" size="sm" onClick={reveal} />}
            <IconButton label={mode === "dark" ? "Light mode" : "Dark mode"} variant="ghost" icon={<Icon icon={mode === "dark" ? Sun : Moon} size="sm" />} onClick={toggle} />
          </HStack>
        </HStack>
        <VStack gap={3} className="min-h-0">
          <SlideView slide={slide} total={total} deckTitle={deck.title} diagrams={diagrams} isRevealed={isRevealed} animStep={anim.step} animPrev={anim.prev} />
        </VStack>
        <VStack gap={4} className="min-h-0">
          <VStack gap={2}>
            <Text type="label" color="secondary">
              Next
            </Text>
            {next ? (
              <SlideView slide={next} total={total} deckTitle={deck.title} diagrams={diagrams} hasChrome={false} />
            ) : (
              <Text color="secondary">End of deck</Text>
            )}
          </VStack>
          <Text type="label" color="secondary">
            Speaker notes
          </Text>
          <Text as="div" className="ss-presenter-notes">
            {slide.notes || "No notes for this slide."}
          </Text>
        </VStack>
      </main>
    );
  }

  return (
    <main className="ss-deck" data-idle={isIdle && !isOverview && !isHelp ? "true" : "false"} aria-label={`${deck.title} slides`}>
      <section
        className="ss-deck-stage"
        onClick={(e) => {
          // A click on the slide advances (anim steps first), except on links, buttons or selected text.
          if ((e.target as HTMLElement).closest("a, button, input, textarea, select")) return;
          if (window.getSelection()?.toString()) return;
          forward();
        }}>
        <SlideView
          key={slide.index}
          slide={slide}
          total={total}
          deckTitle={deck.title}
          diagrams={diagrams}
          isRevealed={isRevealed}
          isAnimated
          animStep={anim.step}
          animPrev={anim.prev}
        />
      </section>

      {isNotes && (
        <aside className="ss-deck-notes" aria-label="Speaker notes">
          <VStack gap={2} maxWidth={960} className="mx-auto w-full">
            <Text type="label" color="secondary">
              Notes · slide {index + 1}
            </Text>
            <Text as="p" type="large">
              {slide.notes || "No notes for this slide."}
            </Text>
          </VStack>
        </aside>
      )}

      {isWebcam && <Webcam size={webcamSize} onError={() => setWebcam(false)} />}

      {isOverview && (
        <section className="ss-deck-overview" aria-label="Slide overview">
          <VStack gap={4} maxWidth={1600} className="mx-auto w-full">
            <HStack gap={3} justify="between" vAlign="center">
              <Heading level={2}>{deck.title}</Heading>
              <Button label="Close overview" variant="secondary" onClick={() => setOverview(false)} />
            </HStack>
            <nav className="ss-deck-overview-grid" aria-label="Slides">
              {deck.slides.map((s) => (
                <button
                  key={s.index}
                  type="button"
                  className="ss-thumb"
                  aria-current={s.index === index ? "true" : undefined}
                  aria-label={`Go to slide ${s.index + 1}: ${s.title}`}
                  onClick={() => {
                    go(s.index);
                    setOverview(false);
                  }}>
                  <SlideView slide={s} total={total} deckTitle={deck.title} diagrams={diagrams} />
                </button>
              ))}
            </nav>
          </VStack>
        </section>
      )}

      <nav className="ss-deck-bar ss-no-print" aria-label="Slide controls">
        <Card padding={2} elevation="med">
          <HStack gap={1} vAlign="center" wrap="wrap" justify="center">
            <IconButton label={backLabel} tooltip={backLabel} variant="ghost" icon={<Icon icon={ArrowLeft} size="sm" />} href={backHref} />
            <IconButton label="Previous" tooltip="Previous (←)" variant="ghost" icon={<Icon icon={ChevronLeft} size="sm" />} onClick={backward} isDisabled={index === 0 && anim.step === 0} />
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              {index + 1} / {total}
            </Text>
            <IconButton
              label="Next"
              tooltip="Next (→)"
              variant="ghost"
              icon={<Icon icon={ChevronRight} size="sm" />}
              onClick={forward}
              isDisabled={index === total - 1 && anim.step >= stepsOf(index) - 1}
            />
            {slide.layout === "quiz" && (
              <IconButton label={isRevealed ? "Hide answer" : "Reveal answer"} tooltip="Reveal (R)" variant="ghost" icon={<Icon icon={Eye} size="sm" />} onClick={reveal} />
            )}
            <IconButton label="Slide overview" tooltip="Overview (O)" variant="ghost" icon={<Icon icon={Grid3x3} size="sm" />} onClick={() => setOverview((v) => !v)} />
            <IconButton label={isNotes ? "Hide notes" : "Show notes"} tooltip="Notes (N)" variant="ghost" icon={<Icon icon={NotebookPen} size="sm" />} onClick={() => setNotes((v) => !v)} />
            <IconButton label="Open presenter view" tooltip="Presenter view (P)" variant="ghost" icon={<Icon icon={MonitorSpeaker} size="sm" />} onClick={openPresenter} />
            <IconButton
              label={isWebcam ? "Turn webcam off" : "Turn webcam on"}
              tooltip="Webcam (W)"
              variant="ghost"
              icon={<Icon icon={isWebcam ? VideoOff : Video} size="sm" />}
              onClick={() => setWebcam((v) => !v)}
            />
            <IconButton label={mode === "dark" ? "Light mode" : "Dark mode"} tooltip="Theme (T)" variant="ghost" icon={<Icon icon={mode === "dark" ? Sun : Moon} size="sm" />} onClick={toggle} />
            <IconButton label="Full screen" tooltip="Full screen (F)" variant="ghost" icon={<Icon icon={Expand} size="sm" />} onClick={fullscreen} />
            <IconButton label="Print or save as PDF" tooltip="Print / PDF" variant="ghost" icon={<Icon icon={Printer} size="sm" />} onClick={() => window.print()} />
            {pptxHref && <IconButton label="Download .pptx" tooltip="Download .pptx" variant="ghost" icon={<Icon icon={Download} size="sm" />} href={pptxHref} />}
            <IconButton label="Keyboard shortcuts" tooltip="Shortcuts (?)" variant="ghost" icon={<Icon icon={Keyboard} size="sm" />} onClick={() => setHelp(true)} />
          </HStack>
        </Card>
      </nav>

      <Dialog isOpen={isHelp} onOpenChange={setHelp} width={480} padding={6}>
        <VStack gap={2}>
          <HStack gap={2} justify="between" vAlign="center">
            <Heading level={2}>Keyboard shortcuts</Heading>
            <Button label="Close" variant="ghost" size="sm" onClick={() => setHelp(false)} />
          </HStack>
          {KEYS.map(([keys, what]) => (
            <HStack key={keys} gap={3} justify="between" vAlign="center">
              <HStack gap={1}>
                {keys.split(" ").map((k) => (
                  <Kbd key={k} keys={k} />
                ))}
              </HStack>
              <Text color="secondary">{what}</Text>
            </HStack>
          ))}
          <Banner status="info" title="Webcam" description="The camera is only requested when you press W, and it never leaves your browser." />
        </VStack>
      </Dialog>

      {printDeck}
    </main>
  );
}
