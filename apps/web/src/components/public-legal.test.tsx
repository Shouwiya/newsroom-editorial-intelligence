import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  DataDeletionNotice,
  PrivacyNotice,
  TermsNotice
} from "@/components/public-legal";

afterEach(() => {
  vi.unstubAllEnvs();
});

describe("public legal disclosures", () => {
  it("describes actual YouTube data, essential cookies, retention, and deletion", () => {
    render(<PrivacyNotice />);

    expect(screen.getByRole("heading", { name: "Privacy notice" })).toBeVisible();
    expect(screen.getByText(/Public YouTube video IDs/)).toBeVisible();
    expect(screen.getByText(/HTTP-only access-token cookie/)).toBeVisible();
    expect(screen.getByText(/refresh or deletion within 30 days/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Google Privacy Policy" })).toHaveAttribute(
      "href",
      "https://policies.google.com/privacy"
    );
    expect(screen.getByRole("link", { name: "Google security settings page" })).toBeVisible();
    expect(screen.getByRole("link", { name: "data deletion request page" })).toHaveAttribute(
      "href",
      "/data-deletion"
    );
  });

  it("states independent identity and binding YouTube terms without endorsement", () => {
    render(<TermsNotice />);

    expect(screen.getByRole("heading", { name: "Terms of use" })).toBeVisible();
    expect(screen.getByText(/not owned, sponsored, endorsed, or commissioned/)).toBeVisible();
    expect(screen.getByRole("link", { name: "YouTube Terms of Service" })).toHaveAttribute(
      "href",
      "https://www.youtube.com/t/terms"
    );
    expect(screen.getByText(/you agree to be bound/)).toBeVisible();
  });

  it("provides a truthful public deletion process and configured operator contact", () => {
    vi.stubEnv("NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL", "privacy@example.test");
    render(<DataDeletionNotice />);

    expect(screen.getByRole("heading", { name: "Request data deletion" })).toBeVisible();
    expect(screen.getByText(/not an automated deletion form/i)).toBeVisible();
    expect(screen.getByText(/within seven calendar days/)).toBeVisible();
    expect(screen.getByRole("link", { name: "privacy@example.test" })).toHaveAttribute(
      "href",
      expect.stringMatching(/^mailto:privacy@example\.test\?subject=/)
    );
    expect(screen.getByText(/does not delete.*stored by YouTube/i)).toBeVisible();
  });

  it("fails visibly closed when the operator contact is not configured", () => {
    vi.stubEnv("NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL", "");
    render(<DataDeletionNotice />);

    expect(screen.getByText(/Public deployment is blocked/)).toBeVisible();
    expect(screen.queryByRole("link", { name: /@/ })).not.toBeInTheDocument();
  });
});
