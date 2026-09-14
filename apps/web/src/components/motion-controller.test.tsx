import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MotionController } from "@/components/motion-controller";

const originalIntersectionObserver = window.IntersectionObserver;
const originalMatchMedia = window.matchMedia;
const originalAnimate = HTMLElement.prototype.animate;
const animate = vi.fn(() => ({ cancel: vi.fn(), onfinish: null }));
beforeEach(() => {
  animate.mockClear();
  HTMLElement.prototype.animate = animate as unknown as typeof HTMLElement.prototype.animate;
});

function setReducedMotion(matches: boolean) {
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    value: vi.fn().mockReturnValue({ matches })
  });
}

function fixture() {
  return render(
    <main id="main-content">
      <MotionController routeKey="/motion-test" />
      <header className="page-header">Motion header</header>
      <section data-motion-reveal="section">
        Motion section
        <div data-motion-stagger="metrics">
          <span>First metric</span>
          <span>Second metric</span>
        </div>
      </section>
    </main>
  );
}

afterEach(() => {
  HTMLElement.prototype.animate = originalAnimate;
  vi.useRealTimers();
  vi.restoreAllMocks();
  Object.defineProperty(window, "IntersectionObserver", {
    configurable: true,
    writable: true,
    value: originalIntersectionObserver
  });
  Object.defineProperty(window, "matchMedia", {
    configurable: true,
    writable: true,
    value: originalMatchMedia
  });
});

describe("MotionController", () => {
  it("keeps initially visible regions in a bounded motion state", () => {
    vi.useFakeTimers();
    setReducedMotion(false);
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      bottom: 100,
      height: 100,
      left: 0,
      right: 100,
      top: 0,
      width: 100,
      x: 0,
      y: 0,
      toJSON: () => ({})
    });

    fixture();
    const header = screen.getByText("Motion header");

    act(() => vi.advanceTimersByTime(120));
    expect(document.getElementById("main-content")).toHaveAttribute("data-motion-ready", "true");
    expect(header).not.toHaveAttribute("data-motion-state");
    expect(animate).toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1200));
    expect(header).not.toHaveAttribute("data-motion-state");
  });

  it("reveals each offscreen region once without mutating stagger children", async () => {
    setReducedMotion(false);
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
      bottom: 2100,
      height: 100,
      left: 0,
      right: 100,
      top: 2000,
      width: 100,
      x: 0,
      y: 2000,
      toJSON: () => ({})
    });
    let callback: IntersectionObserverCallback | undefined;
    const observe = vi.fn();
    const unobserve = vi.fn();
    const disconnect = vi.fn();

    class TestObserver {
      constructor(next: IntersectionObserverCallback) {
        callback = next;
      }
      observe = observe;
      unobserve = unobserve;
      disconnect = disconnect;
    }

    Object.defineProperty(window, "IntersectionObserver", {
      configurable: true,
      value: TestObserver
    });

    fixture();
    const header = screen.getByText("Motion header");
    await vi.waitFor(() => expect(observe).toHaveBeenCalledWith(header));
    expect(header).not.toHaveAttribute("data-motion-state");
    expect(observe).toHaveBeenCalledWith(header);
    expect(screen.getByText("First metric")).not.toHaveAttribute("data-motion-index");
    expect(screen.getByText("Second metric")).not.toHaveAttribute("data-motion-index");

    act(() => {
      callback?.(
        [{ isIntersecting: true, target: header } as unknown as IntersectionObserverEntry],
        {} as IntersectionObserver
      );
    });

    expect(header).not.toHaveAttribute("data-motion-state");
    expect(animate).toHaveBeenCalledTimes(1);
    expect(unobserve).toHaveBeenCalledWith(header);
  });

  it("shows all content immediately when reduced motion is requested", async () => {
    setReducedMotion(true);
    const observer = vi.fn();
    Object.defineProperty(window, "IntersectionObserver", {
      configurable: true,
      value: observer
    });

    fixture();

    await vi.waitFor(() => expect(document.getElementById("main-content")).toHaveAttribute("data-motion-ready", "reduced"));
    expect(screen.getByText("Motion header")).not.toHaveAttribute("data-motion-state");
    expect(screen.getByText("First metric").closest("section")).not.toHaveAttribute("data-motion-state");
    expect(observer).not.toHaveBeenCalled();
  });

  it("uses the scroll visibility check when an observer never reports", () => {
    vi.useFakeTimers();
    setReducedMotion(false);
    let top = 2000;
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(() => ({
      bottom: top + 100,
      height: 100,
      left: 0,
      right: 100,
      top,
      width: 100,
      x: 0,
      y: top,
      toJSON: () => ({})
    }));

    class SilentObserver {
      observe() {}
      unobserve() {}
      disconnect() {}
    }

    Object.defineProperty(window, "IntersectionObserver", {
      configurable: true,
      value: SilentObserver
    });

    fixture();
    const header = screen.getByText("Motion header");
    act(() => vi.advanceTimersByTime(120));
    expect(animate).not.toHaveBeenCalled();

    act(() => vi.advanceTimersByTime(1400));
    expect(animate).not.toHaveBeenCalled();

    top = 100;
    act(() => {
      window.dispatchEvent(new Event("scroll"));
      vi.advanceTimersByTime(32);
    });

    expect(header).not.toHaveAttribute("data-motion-state");
    expect(animate).toHaveBeenCalled();
  });

  it("leaves streamed route content visible without a broad mutation observer", async () => {
    setReducedMotion(false);
    render(
      <main id="main-content">
        <MotionController routeKey="/streamed" />
        <div data-testid="stream-target" />
      </main>
    );

    await vi.waitFor(() => expect(document.getElementById("main-content")).toHaveAttribute("data-motion-ready", "true"));
    const streamed = document.createElement("section");
    streamed.dataset.motionReveal = "section";
    screen.getByTestId("stream-target").appendChild(streamed);

    expect(streamed).not.toHaveAttribute("data-motion-state", "pending");
    expect(streamed).not.toHaveAttribute("data-motion-state");
  });
});
