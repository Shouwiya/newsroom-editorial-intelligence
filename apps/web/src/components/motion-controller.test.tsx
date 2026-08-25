import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MotionController } from "@/components/motion-controller";

const originalIntersectionObserver = window.IntersectionObserver;
const originalMatchMedia = window.matchMedia;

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
  it("reveals each observed region once and assigns bounded stagger indices", async () => {
    setReducedMotion(false);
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
    await vi.waitFor(() => expect(header).toHaveAttribute("data-motion-state", "pending"));
    expect(observe).toHaveBeenCalledWith(header);
    expect(screen.getByText("First metric")).toHaveAttribute("data-motion-index", "0");
    expect(screen.getByText("Second metric")).toHaveAttribute("data-motion-index", "1");

    act(() => {
      callback?.(
        [{ isIntersecting: true, target: header } as unknown as IntersectionObserverEntry],
        {} as IntersectionObserver
      );
    });

    expect(header).toHaveAttribute("data-motion-state", "visible");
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
    await vi.waitFor(() => expect(screen.getByText("Motion header")).toHaveAttribute("data-motion-state", "visible"));
    expect(screen.getByText("First metric").closest("section")).toHaveAttribute("data-motion-state", "visible");
    expect(observer).not.toHaveBeenCalled();
  });

  it("cannot leave content permanently hidden when an observer never reports", () => {
    vi.useFakeTimers();
    setReducedMotion(false);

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
    act(() => vi.advanceTimersByTime(96));
    expect(header).toHaveAttribute("data-motion-state", "pending");

    act(() => vi.advanceTimersByTime(1400));

    expect(header).toHaveAttribute("data-motion-state", "visible");
  });

  it("registers streamed route content that arrives after the shell effect", () => {
    setReducedMotion(true);
    render(
      <main id="main-content">
        <MotionController routeKey="/streamed" />
        <div data-testid="stream-target" />
      </main>
    );

    const streamed = document.createElement("section");
    streamed.dataset.motionReveal = "section";
    screen.getByTestId("stream-target").appendChild(streamed);

    return vi.waitFor(() => expect(streamed).toHaveAttribute("data-motion-state", "visible"));
  });
});
