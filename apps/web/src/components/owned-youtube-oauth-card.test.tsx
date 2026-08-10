import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  OwnedYouTubeOAuthCard,
  safeGoogleAuthorizationUrl
} from "@/components/owned-youtube-oauth-card";
import type { YouTubeOAuthStatus } from "@/lib/types";

const { refresh } = vi.hoisted(() => ({ refresh: vi.fn() }));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh })
}));

const authorizationUrl =
  "https://accounts.google.com/o/oauth2/v2/auth" +
  "?client_id=client-1" +
  "&redirect_uri=https%3A%2F%2Fapi.example.test%2Fapi%2Foauth%2Fyoutube%2Fcallback" +
  "&response_type=code" +
  "&state=signed-state";

function oauthStatus(
  overrides: Partial<YouTubeOAuthStatus> = {}
): YouTubeOAuthStatus {
  return {
    configured: true,
    connected: false,
    usable: false,
    status: "disconnected",
    scopes: [],
    analytics_collection_status: "manual_trigger_available",
    ...overrides
  };
}

afterEach(() => {
  vi.restoreAllMocks();
  refresh.mockReset();
  document.cookie =
    "gnn_csrf_token=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
});

describe("OwnedYouTubeOAuthCard", () => {
  it("keeps OAuth and manual collection actions gated by role", () => {
    render(
      <OwnedYouTubeOAuthCard
        userRole="viewer"
        initialStatus={oauthStatus({
          connected: true,
          usable: true,
          status: "connected",
          refresh_available: true
        })}
        runtimeConfigured
        credentialConnected
        authorizationUsable
      />
    );

    expect(
      screen.getByText("Manual owned-analytics collection is available")
    ).toBeInTheDocument();
    expect(
      screen.getByText(/is not a scheduled or continuous collection service/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText("Administrator access is required to manage authorization.")
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /owned channel|disconnect authorization/i })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Collect owned analytics now" })
    ).not.toBeInTheDocument();
    expect(
      screen.getByText("Your role does not permit manual owned-analytics collection.")
    ).toBeInTheDocument();
  });

  it("accepts only the expected Google OAuth authorization destination", () => {
    expect(safeGoogleAuthorizationUrl(authorizationUrl)).toBe(authorizationUrl);
    expect(
      safeGoogleAuthorizationUrl(
        authorizationUrl.replace(
          "https://accounts.google.com",
          "https://accounts.google.com.attacker.test"
        )
      )
    ).toBeNull();
    expect(
      safeGoogleAuthorizationUrl(
        "https://accounts.google.com/o/oauth2/v2/auth?response_type=token"
      )
    ).toBeNull();
  });

  it("obtains a short-lived authorization URL before navigating to Google", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ authorization_url: authorizationUrl }), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );
    let navigatedTo = "";
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement
    ) {
      navigatedTo = this.href;
    });

    render(
      <OwnedYouTubeOAuthCard
        userRole="administrator"
        initialStatus={oauthStatus()}
        runtimeConfigured
        credentialConnected={false}
        authorizationUsable={false}
      />
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Connect owned channel" })
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/oauth/youtube/start", {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" }
      });
      expect(navigatedTo).toBe(authorizationUrl);
    });
  });

  it("refuses a non-Google authorization URL returned by the API", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          authorization_url:
            "https://accounts.google.com.attacker.test/o/oauth2/v2/auth" +
            "?client_id=x&redirect_uri=https%3A%2F%2Fexample.test&response_type=code&state=x"
        }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);

    render(
      <OwnedYouTubeOAuthCard
        userRole="administrator"
        initialStatus={oauthStatus()}
        runtimeConfigured
        credentialConnected={false}
        authorizationUsable={false}
      />
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Connect owned channel" })
    );

    expect(
      await screen.findByText(
        "The authorization service returned an invalid Google destination."
      )
    ).toBeInTheDocument();
    expect(clickSpy).not.toHaveBeenCalled();
  });

  it("runs a bounded CSRF-protected manual collection for an analyst", async () => {
    document.cookie = "gnn_csrf_token=analytics%20csrf; path=/";
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          status: "succeeded",
          data_scope: "authorized_first_party_only",
          separate_from_public_metrics: true,
          requested_start_date: "2026-07-01",
          requested_end_date: "2026-07-28",
          videos_requested: 4,
          rows_received: 12,
          snapshots_created: 2,
          snapshots_updated: 3,
          snapshots_unchanged: 7,
          limitations: {
            reason: "Thumbnail reach metrics are not available in this report."
          }
        }),
        { status: 200, headers: { "content-type": "application/json" } }
      )
    );

    render(
      <OwnedYouTubeOAuthCard
        userRole="analyst"
        initialStatus={null}
        runtimeConfigured
        credentialConnected
        authorizationUsable
      />
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Collect owned analytics now" })
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/owned-analytics/collect", {
        method: "POST",
        credentials: "include",
        headers: {
          Accept: "application/json",
          "X-CSRF-Token": "analytics csrf"
        }
      });
      expect(screen.getByText("Manual collection completed")).toBeInTheDocument();
      expect(screen.getByText("2 created, 3 updated, 7 unchanged")).toBeInTheDocument();
      expect(refresh).toHaveBeenCalledOnce();
    });
    expect(
      screen.getByText("Manual collection completed").closest('[role="status"]')
    ).not.toBeNull();
  });

  it("withholds manual collection until authorization is usable", () => {
    render(
      <OwnedYouTubeOAuthCard
        userRole="analyst"
        initialStatus={oauthStatus({
          connected: true,
          usable: false,
          status: "reauthorization_required"
        })}
        runtimeConfigured
        credentialConnected
        authorizationUsable={false}
      />
    );

    expect(
      screen.queryByRole("button", { name: "Collect owned analytics now" })
    ).not.toBeInTheDocument();
    expect(
      screen.getByText(
        "A usable workspace authorization is required before manual collection can run."
      )
    ).toBeInTheDocument();
  });

  it("announces manual collection failures without exposing a false result", async () => {
    document.cookie = "gnn_csrf_token=analytics-csrf; path=/";
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          error: { message: "YouTube reporting is temporarily unavailable." }
        }),
        { status: 502, headers: { "content-type": "application/json" } }
      )
    );

    render(
      <OwnedYouTubeOAuthCard
        userRole="administrator"
        initialStatus={oauthStatus({
          connected: true,
          usable: true,
          status: "connected"
        })}
        runtimeConfigured
        credentialConnected
        authorizationUsable
      />
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Collect owned analytics now" })
    );

    const failure = await screen.findByText(
      "YouTube reporting is temporarily unavailable."
    );
    expect(failure).toHaveAttribute("role", "alert");
    expect(
      screen.queryByText("Manual collection completed")
    ).not.toBeInTheDocument();
  });

  it("sends the CSRF token when revoking a connected authorization", async () => {
    document.cookie = "gnn_csrf_token=csrf%20token; path=/";
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(oauthStatus()), {
        status: 200,
        headers: { "content-type": "application/json" }
      })
    );

    render(
      <OwnedYouTubeOAuthCard
        userRole="administrator"
        initialStatus={oauthStatus({
          connected: true,
          usable: true,
          status: "connected",
          scopes: ["https://www.googleapis.com/auth/yt-analytics.readonly"],
          refresh_available: true
        })}
        runtimeConfigured
        credentialConnected
        authorizationUsable
      />
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Disconnect authorization" })
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith("/api/oauth/youtube/disconnect", {
        method: "DELETE",
        credentials: "include",
        headers: {
          Accept: "application/json",
          "X-CSRF-Token": "csrf token"
        }
      });
      expect(
        screen.getByText("YouTube authorization disconnected and revoked.")
      ).toBeInTheDocument();
      expect(refresh).toHaveBeenCalledOnce();
    });
    expect(
      screen.queryByRole("button", { name: "Disconnect authorization" })
    ).not.toBeInTheDocument();
  });
});
