import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { ObservationRecheck } from "./observation-recheck";

const mocks = vi.hoisted(() => ({ request: vi.fn(), router: { refresh: vi.fn() } }));
vi.mock("next/navigation", () => ({ useRouter: () => mocks.router }));
vi.mock("@/app/_mutations", () => ({ requestObservationRecheck: mocks.request }));
beforeEach(() => {
  vi.useFakeTimers();
  mocks.request.mockReset().mockResolvedValue({ status: "success", message: "Request queued, not completed." });
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
});
afterEach(() => { cleanup(); vi.useRealTimers(); });
function fixture(permitted = true) {
  return render(<ObservationRecheck channels={[{ id: "a", name: "Channel A" }]} permitted={permitted} cooldown={30} />);
}
async function start() {
  fireEvent.change(screen.getByLabelText("Channel to recheck"), { target: { value: "a" } });
  await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Start timed rechecks" })); });
}
it("requires a channel, bounds frequency, and automatically stops after one hour", async () => {
  fixture();
  expect(screen.getByRole("button", { name: "Start timed rechecks" })).toBeDisabled();
  await start();
  expect(mocks.request).toHaveBeenCalledWith("a");
  await act(async () => { await vi.advanceTimersByTimeAsync(30 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(1);
  await act(async () => { await vi.advanceTimersByTimeAsync(60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(2);
  await act(async () => { await vi.advanceTimersByTimeAsync(60 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("status")).toHaveTextContent("Timed rechecks ended");
});
it("stops on request errors and respects read-only roles", async () => {
  const view = fixture(false);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
  view.rerender(<ObservationRecheck channels={[{ id: "a", name: "A" }]} permitted cooldown={30} />);
  mocks.request.mockResolvedValue({ status: "error", message: "Quota unavailable" });
  await start();
  await act(async () => { await vi.advanceTimersByTimeAsync(120 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("status")).toHaveTextContent("Quota unavailable");
});
it("stops future work on stop or unmount without claiming to cancel queued jobs", async () => {
  const view = fixture();
  await start();
  fireEvent.click(screen.getByRole("button", { name: "Stop rechecks" }));
  await act(async () => { await vi.advanceTimersByTimeAsync(40 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(1);
  await start();
  view.unmount();
  await act(async () => { await vi.advanceTimersByTimeAsync(40 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(2);
});
it("does not queue work in hidden tabs or overlap a slow request", async () => {
  fixture();
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
  await start();
  expect(mocks.request).not.toHaveBeenCalled();
  Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
  mocks.request.mockReturnValue(new Promise(() => {}));
  await act(async () => { await vi.advanceTimersByTimeAsync(40 * 60_000); });
  expect(mocks.request).toHaveBeenCalledTimes(1);
});
