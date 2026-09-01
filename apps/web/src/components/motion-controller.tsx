"use client";

import { useEffect } from "react";

const REVEAL_SELECTOR = [
  ".page-header",
  ".section",
  ".operational-strip",
  "[data-motion-reveal]"
].join(",");

const ACTIVATION_DELAY_MS = 72;
// Keep the state through the final 8-item stagger (560ms + 7 * 64ms), then
// return the page to a static steady state so entrance motion cannot rerun.
const STEADY_STATE_MS = 1200;

function isInitiallyVisible(element: HTMLElement): boolean {
  const bounds = element.getBoundingClientRect();
  return bounds.bottom >= 0 && bounds.top <= window.innerHeight * 0.92;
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
    let visibilityFrame: number | null = null;
    const cleanupTimers = new Set<number>();
    let targets: HTMLElement[] = [];

    function revealVisiblePending() {
      root.querySelectorAll<HTMLElement>('[data-motion-state="pending"]').forEach((target) => {
        if (!isInitiallyVisible(target)) return;
        intersectionObserver?.unobserve(target);
        reveal(target, cleanupTimers);
      });
    }

    function scheduleVisibilityCheck() {
      if (visibilityFrame !== null) return;
      visibilityFrame = window.requestAnimationFrame(() => {
        visibilityFrame = null;
        revealVisiblePending();
      });
    }

    function activate() {
      if (reducedMotion) {
        root.dataset.motionReady = "reduced";
        return;
      }

      targets = Array.from(root.querySelectorAll<HTMLElement>(REVEAL_SELECTOR));
      if (typeof window.IntersectionObserver === "function") {
        intersectionObserver = new IntersectionObserver((entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const target = entry.target as HTMLElement;
            intersectionObserver?.unobserve(target);
            reveal(target, cleanupTimers);
          });
        }, { rootMargin: "0px 0px -8%", threshold: 0.08 });
      }

      // Establish the hidden state only after the route settles. Visible regions
      // animate on the next frame; below-the-fold regions wait for the viewport.
      targets.forEach((target) => {
        target.dataset.motionState = "pending";
        intersectionObserver?.observe(target);
      });
      root.dataset.motionReady = "true";
      activationFrame = window.requestAnimationFrame(revealVisiblePending);
      window.addEventListener("scroll", scheduleVisibilityCheck, { passive: true });
      window.addEventListener("resize", scheduleVisibilityCheck, { passive: true });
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
      window.removeEventListener("scroll", scheduleVisibilityCheck);
      window.removeEventListener("resize", scheduleVisibilityCheck);
      if (activationTimer !== null) window.clearTimeout(activationTimer);
      if (activationFrame !== null) window.cancelAnimationFrame(activationFrame);
      if (settleFrame !== null) window.cancelAnimationFrame(settleFrame);
      if (visibilityFrame !== null) window.cancelAnimationFrame(visibilityFrame);
      cleanupTimers.forEach((timer) => window.clearTimeout(timer));
      intersectionObserver?.disconnect();
      targets.forEach((target) => delete target.dataset.motionState);
      delete root.dataset.motionReady;
    };
  }, [routeKey]);

  return null;
}
