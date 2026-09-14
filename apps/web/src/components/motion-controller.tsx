"use client";

import { useEffect } from "react";

const REVEAL_SELECTOR = [
  ".page-header",
  ".section",
  ".operational-strip",
  "[data-motion-reveal]"
].join(",");

const ACTIVATION_DELAY_MS = 72;

function isInitiallyVisible(element: HTMLElement): boolean {
  const bounds = element.getBoundingClientRect();
  return bounds.bottom >= 0 && bounds.top <= window.innerHeight * 0.92;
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
    const pending = new Set<HTMLElement>();
    const animations = new Set<Animation>();
    let targets: HTMLElement[] = [];

    function reveal(target: HTMLElement) {
      if (!pending.delete(target)) return;
      intersectionObserver?.unobserve(target);
      // WAAPI does not rewrite server-rendered attributes or inline styles.
      // Descendants may still be selectively hydrating when this effect runs.
      if (typeof target.animate !== "function") return;
      const cells = Array.from(target.querySelectorAll<HTMLElement>("[data-motion-stagger] > *"));
      if (target.hasAttribute("data-motion-stagger")) cells.push(...Array.from(target.children) as HTMLElement[]);
      const elements = target.hasAttribute("data-motion-stagger") ? cells : [target, ...cells];
      elements.forEach((element, index) => {
        const animation = element.animate([
          { opacity: 0, transform: "translateY(-12px)" },
          { opacity: 1, transform: "translateY(0)" }
        ], { duration: 560, delay: Math.min(index, 7) * 64, easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" });
        animation.id = element === target ? "nei-motion-reveal" : "nei-motion-stagger";
        animations.add(animation);
        animation.onfinish = () => { animations.delete(animation); animation.cancel(); };
      });
    }

    function revealVisiblePending() {
      pending.forEach((target) => {
        if (!isInitiallyVisible(target)) return;
        intersectionObserver?.unobserve(target);
        reveal(target);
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
            reveal(target);
          });
        }, { rootMargin: "0px 0px -8%", threshold: 0.08 });
      }

      // Keep offscreen content accessible; animate once when it enters the viewport.
      targets.forEach((target) => {
        pending.add(target);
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
      animations.forEach((animation) => animation.cancel());
      intersectionObserver?.disconnect();
      delete root.dataset.motionReady;
    };
  }, [routeKey]);

  return null;
}
