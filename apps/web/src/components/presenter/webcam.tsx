"use client";

import { useEffect, useRef, useState } from "react";
import { Banner } from "@astryxdesign/core/Banner";

const SIZES = [16, 22, 30]; // % of the shorter viewport side
const POS_KEY = "ss-courses:webcam-pos";

/**
 * Draggable circular webcam overlay for recording. The camera is requested
 * only when this mounts (the presenter pressed W) and released on unmount.
 */
export function Webcam({ size, onError }: { size: number; onError: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [pos, setPos] = useState<{ x: number; y: number }>({ x: 0.97, y: 0.95 });
  const drag = useRef<{ dx: number; dy: number } | null>(null);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(POS_KEY) ?? "null");
      if (saved && typeof saved.x === "number" && typeof saved.y === "number") setPos(saved);
    } catch {}
  }, []);

  useEffect(() => {
    let stream: MediaStream | null = null;
    let cancelled = false;
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("This browser cannot share a camera with web pages.");
      return;
    }
    navigator.mediaDevices
      .getUserMedia({ video: { width: { ideal: 720 }, height: { ideal: 720 }, facingMode: "user" }, audio: false })
      .then((s) => {
        if (cancelled) {
          s.getTracks().forEach((t) => t.stop());
          return;
        }
        stream = s;
        if (video.current) video.current.srcObject = s;
      })
      .catch((e: Error) => setError(e.name === "NotAllowedError" ? "Camera permission was denied." : `Camera unavailable: ${e.message}`));
    return () => {
      cancelled = true;
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  useEffect(() => {
    if (!error) return;
    const t = setTimeout(onError, 4000);
    return () => clearTimeout(t);
  }, [error, onError]);

  if (error) {
    return (
      <aside className="absolute end-4 top-4 z-10 ss-no-print">
        <Banner status="warning" title="Webcam" description={error} />
      </aside>
    );
  }

  const vmin = SIZES[size] ?? SIZES[0];
  // Position is the circle's far corner as a fraction of the viewport, so it stays on-screen on resize.
  const style = {
    width: `${vmin}vmin`,
    height: `${vmin}vmin`,
    left: `calc(${pos.x * 100}% - ${pos.x * vmin}vmin)`,
    top: `calc(${pos.y * 100}% - ${pos.y * vmin}vmin)`,
  };

  return (
    <figure
      className="ss-webcam"
      style={style}
      aria-label="Webcam preview (drag to move)"
      onPointerDown={(e) => {
        (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
        const r = (e.currentTarget as HTMLElement).getBoundingClientRect();
        drag.current = { dx: e.clientX - r.left, dy: e.clientY - r.top };
      }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        const el = e.currentTarget as HTMLElement;
        const w = el.offsetWidth;
        const vw = window.innerWidth;
        const vh = window.innerHeight;
        const left = Math.min(Math.max(e.clientX - drag.current.dx, 0), vw - w);
        const top = Math.min(Math.max(e.clientY - drag.current.dy, 0), vh - w);
        setPos({ x: vw === w ? 0 : left / (vw - w), y: vh === w ? 0 : top / (vh - w) });
      }}
      onPointerUp={() => {
        drag.current = null;
        try {
          localStorage.setItem(POS_KEY, JSON.stringify(pos));
        } catch {}
      }}>
      <video ref={video} autoPlay muted playsInline />
    </figure>
  );
}
