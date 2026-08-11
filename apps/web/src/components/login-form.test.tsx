import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LoginForm } from "@/components/login-form";

const { replace, refresh } = vi.hoisted(() => ({
  replace: vi.fn(),
  refresh: vi.fn()
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace, refresh })
}));

afterEach(() => {
  vi.restoreAllMocks();
  replace.mockReset();
  refresh.mockReset();
});

describe("LoginForm legal acknowledgement", () => {
  it("requires acknowledgement and submits it with credentials", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({}), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );
    const { container } = render(<LoginForm />);
    const checkbox = screen.getByRole("checkbox", { name: /Privacy Notice/ });

    expect(checkbox).toBeRequired();
    expect(screen.getByRole("link", { name: "Privacy Notice" })).toHaveAttribute(
      "href",
      "/privacy"
    );
    expect(screen.getByRole("link", { name: "Terms of Use" })).toHaveAttribute(
      "href",
      "/terms"
    );

    fireEvent.change(screen.getByLabelText("Email"), {
      target: { value: "reviewer@example.test" }
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "TemporaryReviewer!123" }
    });
    fireEvent.click(checkbox);
    fireEvent.submit(container.querySelector("form")!);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
    const request = fetchMock.mock.calls[0]!;
    expect(request[0]).toBe("/api/auth/login");
    expect(JSON.parse(String((request[1] as RequestInit).body))).toEqual({
      email: "reviewer@example.test",
      password: "TemporaryReviewer!123",
      privacy_policy_accepted: true
    });
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/"));
  });
});
