import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PrivacyNotice, TermsNotice } from "@/components/public-legal";

describe("public legal disclosures", () => {
  it("describes actual YouTube data, retention, deletion, and revocation boundaries", () => {
    render(<PrivacyNotice />);

    expect(screen.getByRole("heading", { name: "Privacy notice" })).toBeVisible();
    expect(screen.getByText(/official YouTube Data API/)).toBeVisible();
    expect(screen.getByText(/no more than 30 days/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Google Privacy Policy" })).toHaveAttribute(
      "href",
      "https://policies.google.com/privacy"
    );
    expect(screen.getByRole("link", { name: "Google security settings page" })).toBeVisible();
    expect(screen.getByText(/operator must add a monitored contact/)).toBeVisible();
  });

  it("states independent prototype and YouTube terms boundaries", () => {
    render(<TermsNotice />);

    expect(screen.getByRole("heading", { name: "Terms of use" })).toBeVisible();
    expect(screen.getByText(/not endorsed by Google, YouTube/)).toBeVisible();
    expect(screen.getByRole("link", { name: "YouTube Terms of Service" })).toHaveAttribute(
      "href",
      "https://www.youtube.com/t/terms"
    );
    expect(screen.getByText(/Advanced AI-derived intelligence is disabled/)).toBeVisible();
  });
});
