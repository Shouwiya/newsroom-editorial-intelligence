"use client";

import { useEffect } from "react";

const REVEAL_SELECTOR = [
  ".page-header",
  ".section",
  ".operational-strip",
  "[data-motion-reveal]"
].join(",");

const STAGGER_SELECTOR = "[data-motion-stagger]";
const FALLBACK_MS = 1400;
const HYDRATION_SETTLE_MS = 32;
const ACTIVATION_DELAY_MS = 64;

function reveal(element: HTMLElement) {
  element.dataset.motionState = "visible";
}

export function MotionController({ routeKey }: { routeKey: string }) {
  useEffect(() => {
    const motionRoot = document.getElementById("main-content");
    if (!motionRoot) return;
    const root: HTMLElement = motionRoot;

    const reducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    const registered = new Set<HTMLElement>();
    let intersectionObserver: IntersectionObserver | null = null;
    let streamObserver: MutationObserver | null = null;
    let registrationTimer: number | null = null;
    let activationTimer: number | null = null;
    let fallbackTimer: number | null = null;

    function registerTargets() {
      root.querySelectorAll<HTMLElement>(STAGGER_SELECTOR).forEach((group) => {
        Array.from(group.children).slice(0, 8).forEach((child, index) => {
          if (child instanceof HTMLElement) child.dataset.motionIndex = String(index);
        });
      });

      root.querySelectorAll<HTMLElement>(REVEAL_SELECTOR).forEach((target) => {
        if (registered.has(target)) return;
        registered.add(target);
        target.dataset.motionState = reducedMotion ? "visible" : "pending";
        intersectionObserver?.observe(target);
      });
    }

    function scheduleRegistration() {
      if (registrationTimer !== null) return;
      registrationTimer = window.setTimeout(() => {
        registrationTimer = null;
        registerTargets();
      }, HYDRATION_SETTLE_MS);
    }

    function activate() {
      root.dataset.motionReady = reducedMotion ? "reduced" : "true";
      if (!reducedMotion && typeof window.IntersectionObserver === "function") {
        intersectionObserver = new IntersectionObserver(
          (entries) => {
            entries.forEach((entry) => {
              if (!entry.isIntersecting) return;
              const target = entry.target as HTMLElement;
              reveal(target);
              intersectionObserver?.unobserve(target);
            });
          },
          { rootMargin: "0px 0px -12%", threshold: 0.06 }
        );
      }

      streamObserver = new MutationObserver(scheduleRegistration);
      streamObserver.observe(root, { childList: true, subtree: true });
      scheduleRegistration();
      fallbackTimer = window.setTimeout(() => {
        registerTargets();
        if (!reducedMotion) registered.forEach(reveal);
        streamObserver?.disconnect();
      }, FALLBACK_MS);
    }

    function scheduleActivation() {
      activationTimer = window.setTimeout(activate, ACTIVATION_DELAY_MS);
    }

    if (document.readyState === "complete") {
      scheduleActivation();
    } else {
      window.addEventListener("load", scheduleActivation, { once: true });
    }

    return () => {
      window.removeEventListener("load", scheduleActivation);
      if (activationTimer !== null) window.clearTimeout(activationTimer);
      if (fallbackTimer !== null) window.clearTimeout(fallbackTimer);
      if (registrationTimer !== null) window.clearTimeout(registrationTimer);
      streamObserver?.disconnect();
      intersectionObserver?.disconnect();
      delete root.dataset.motionReady;
    };
  }, [routeKey]);

  return null;
}
