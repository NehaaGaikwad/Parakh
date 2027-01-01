import { useEffect, useState } from "react";

const TILT = ".card:not(.skeleton), .aisle-grid a, .gallery-main, .hero, .slot, .guide";

const reducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/**
 * One delegated listener that feeds the pointer position into CSS variables, so any matching
 * surface can tilt in 3D. --px/--py run from -0.5 to 0.5 across the element.
 */
export function usePointerTilt(): void {
  useEffect(() => {
    if (reducedMotion() || !window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    let current: HTMLElement | null = null;
    const reset = () => {
      current?.style.removeProperty("--px");
      current?.style.removeProperty("--py");
      current = null;
    };
    const move = (event: PointerEvent) => {
      const target = (event.target as Element | null)?.closest?.<HTMLElement>(TILT) ?? null;
      if (target !== current) reset();
      if (!target) return;
      current = target;
      const box = target.getBoundingClientRect();
      target.style.setProperty("--px", ((event.clientX - box.left) / box.width - 0.5).toFixed(3));
      target.style.setProperty("--py", ((event.clientY - box.top) / box.height - 0.5).toFixed(3));
    };
    document.addEventListener("pointermove", move, { passive: true });
    document.documentElement.addEventListener("pointerleave", reset);
    return () => {
      document.removeEventListener("pointermove", move);
      document.documentElement.removeEventListener("pointerleave", reset);
    };
  }, []);
}

/** Counts up to the target once it is known. */
export function useCountUp(target: number, duration = 1100): number {
  const [value, setValue] = useState(0);
  useEffect(() => {
    if (reducedMotion()) { setValue(target); return; }
    let frame = 0;
    const started = performance.now();
    const step = (now: number) => {
      const progress = Math.min(1, (now - started) / duration);
      setValue(Math.round(target * (1 - (1 - progress) ** 3)));
      if (progress < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    // Frames pause in background tabs; make sure the real figure always lands.
    const settle = window.setTimeout(() => setValue(target), duration + 100);
    return () => { cancelAnimationFrame(frame); window.clearTimeout(settle); };
  }, [target, duration]);
  return value;
}
