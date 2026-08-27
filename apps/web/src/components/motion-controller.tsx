"use client";

import { useEffect } from "react";

const REVEAL_SELECTOR = [
  ".page-header",
  ".section",
  ".operational-strip",
  "[data-motion-reveal]"
].join(",");

const FALLBACK_MS = 1400;
const ACTIVATION_DELAY_MS = 72;
// Keep the bounded motion state alive long enough for the final 8-item stagger
// (420ms + 7 * 48ms) to finish before returning the page to static steady state.
const STEADY_STATE_MS = 840;

function isInitiallyVisible(element: HTMLElement): boolean {
  const bounds = element.getBoundingClientRect();
  return bounds.bottom >= 0 && bounds.top <= window.innerHeight * 0.94;
}

function reveal(element: HTMLElement, cleanupTimers: Set<number>) {
  element.dataset.motionState = "visible";
  const timer = window.setTimeout(() => {
    delete element.dataset.motionState;
    cleanupTimers.delete(timer);
  }, STEADY_STATE_MS);
  cleanupTimers.add(timer);
}

export function MotionController({ routeKey }: { routeKey: string }) {
  useEffect(() => {
    const motionRoot = document.getElementById("main-content");
    if (!motionRoot) return;
    const root: HTMLElement = motionRoot;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    let intersectionObserver: IntersectionObserver | null = null;
    let activationTimer: number | null = null;
    let activationFrame: number | null = null;
    let settleFrame: number | null = null;
    let fallbackTimer: number | null = null;
    const cleanupTimers = new Set<number>();

    function activate() {
      if (reducedMotion) {
        root.dataset.motionReady = "reduced";
        return;
      }

      const targets = Array.from(root.querySelectorAll<HTMLElement>(REVEAL_SELECTOR));
      if (typeof window.IntersectionObserver === "function") {
        intersectionObserver = new IntersectionObserver((entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const target = entry.target as HTMLElement;
            intersectionObserver?.unobserve(target);
            reveal(target, cleanupTimers);
          });
        }, { rootMargin: "0px 0px -12%", threshold: 0.06 });
      }

      targets.forEach((target) => {
        if (isInitiallyVisible(target) || !intersectionObserver) {
          target.dataset.motionState = "visible";
          return;
        }
        target.dataset.motionState = "pending";
        intersectionObserver.observe(target);
      });
      root.dataset.motionReady = "true";
      targets
        .filter((target) => target.dataset.motionState === "visible")
        .forEach((target) => reveal(target, cleanupTimers));

      fallbackTimer = window.setTimeout(() => {
        root.querySelectorAll<HTMLElement>('[data-motion-state="pending"]').forEach((target) => {
          intersectionObserver?.unobserve(target);
          reveal(target, cleanupTimers);
        });
        intersectionObserver?.disconnect();
      }, FALLBACK_MS);
    }

    function scheduleActivation() {
      activationTimer = window.setTimeout(() => {
        activationFrame = window.requestAnimationFrame(() => {
          settleFrame = window.requestAnimationFrame(activate);
        });
      }, ACTIVATION_DELAY_MS);
    }

    if (document.readyState === "complete") {
      scheduleActivation();
    } else {
      window.addEventListener("load", scheduleActivation, { once: true });
    }

    return () => {
      window.removeEventListener("load", scheduleActivation);
      if (activationTimer !== null) window.clearTimeout(activationTimer);
      if (activationFrame !== null) window.cancelAnimationFrame(activationFrame);
      if (settleFrame !== null) window.cancelAnimationFrame(settleFrame);
      if (fallbackTimer !== null) window.clearTimeout(fallbackTimer);
      cleanupTimers.forEach((timer) => window.clearTimeout(timer));
      intersectionObserver?.disconnect();
      delete root.dataset.motionReady;
    };
  }, [routeKey]);

  return null;
}
