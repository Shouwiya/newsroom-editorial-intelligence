"use client";

import { CirclePlay, LoaderCircle } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type {
  OwnedAnalyticsCollectionResult,
  YouTubeOAuthStatus
} from "@/lib/types";
import {
  DefinitionList,
  Notice,
  StateTag,
  Timestamp
} from "@/components/ui";

interface OwnedYouTubeOAuthCardProps {
  userRole?: string | null;
  initialStatus: YouTubeOAuthStatus | null;
  runtimeConfigured: boolean;
  credentialConnected: boolean;
  authorizationUsable: boolean;
  statusError?: string | null;
}

function apiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");
}

function cookieValue(name: string): string | null {
  const raw = document.cookie
    .split("; ")
    .find((cookie) => cookie.startsWith(`${name}=`))
    ?.split("=")
    .slice(1)
    .join("=");
  if (!raw) return null;
  try {
    return decodeURIComponent(raw);
  } catch {
    return null;
  }
}

function errorMessage(payload: unknown, fallback: string): string {
  if (!payload || typeof payload !== "object") return fallback;
  const source = payload as Record<string, unknown>;
  const nested =
    source.error && typeof source.error === "object"
      ? (source.error as Record<string, unknown>)
      : null;
  if (typeof nested?.message === "string") return nested.message;
  if (typeof source.detail === "string") return source.detail;
  if (typeof source.message === "string") return source.message;
  return fallback;
}

async function responsePayload(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

function statusFromPayload(
  payload: unknown,
  fallback: YouTubeOAuthStatus | null
): YouTubeOAuthStatus | null {
  if (!payload || typeof payload !== "object") return null;
  const source = payload as Record<string, unknown>;
  if (
    typeof source.configured !== "boolean" ||
    typeof source.connected !== "boolean" ||
    typeof source.usable !== "boolean" ||
    typeof source.status !== "string" ||
    !Array.isArray(source.scopes) ||
    typeof source.analytics_collection_status !== "string"
  ) {
    return null;
  }
  return {
    ...(fallback ?? {
      configured: source.configured,
      connected: source.connected,
      usable: source.usable,
      status: source.status,
      scopes: [],
      analytics_collection_status: source.analytics_collection_status
    }),
    ...(source as unknown as YouTubeOAuthStatus)
  };
}

function collectionResultFromPayload(
  payload: unknown
): OwnedAnalyticsCollectionResult | null {
  if (!payload || typeof payload !== "object") return null;
  const source = payload as Record<string, unknown>;
  if (
    source.status !== "succeeded" ||
    typeof source.videos_requested !== "number" ||
    typeof source.rows_received !== "number" ||
    typeof source.snapshots_created !== "number" ||
    typeof source.snapshots_updated !== "number" ||
    typeof source.snapshots_unchanged !== "number"
  ) {
    return null;
  }
  return source as unknown as OwnedAnalyticsCollectionResult;
}

export function safeGoogleAuthorizationUrl(value: unknown): string | null {
  if (typeof value !== "string") return null;
  try {
    const url = new URL(value);
    if (
      url.origin !== "https://accounts.google.com" ||
      url.pathname !== "/o/oauth2/v2/auth" ||
      url.searchParams.get("response_type") !== "code" ||
      !url.searchParams.get("client_id") ||
      !url.searchParams.get("redirect_uri") ||
      !url.searchParams.get("state")
    ) {
      return null;
    }
    return url.toString();
  } catch {
    return null;
  }
}

function navigateToAuthorization(url: string) {
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.target = "_self";
  anchor.rel = "noopener";
  anchor.hidden = true;
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
}

export function OwnedYouTubeOAuthCard({
  userRole,
  initialStatus,
  runtimeConfigured,
  credentialConnected,
  authorizationUsable,
  statusError
}: OwnedYouTubeOAuthCardProps) {
  const router = useRouter();
  const [status, setStatus] = useState(initialStatus);
  const [pendingAction, setPendingAction] = useState<
    "connect" | "disconnect" | "collect" | null
  >(null);
  const [collectionResult, setCollectionResult] =
    useState<OwnedAnalyticsCollectionResult | null>(null);
  const [mutationMessage, setMutationMessage] = useState<{
    tone: "error" | "success";
    text: string;
  } | null>(null);

  const configured = status?.configured ?? runtimeConfigured;
  const connected = status?.connected ?? credentialConnected;
  const usable = status?.usable ?? authorizationUsable;
  const isAdministrator = ["administrator", "platform_admin"].includes(userRole ?? "");
  const canCollectForRole = ["administrator", "platform_admin", "analyst", "editor"].includes(
    userRole ?? ""
  );
  const connectionStatus =
    status?.status ??
    (configured ? (connected ? "status_unavailable" : "disconnected") : "credentials_required");
  const scopes = status?.scopes ?? [];
  const analyticsCollectionStatus =
    status?.analytics_collection_status ?? "manual_trigger_available";
  const canCollect =
    usable &&
    canCollectForRole &&
    analyticsCollectionStatus === "manual_trigger_available";

  async function connect() {
    setPendingAction("connect");
    setMutationMessage(null);
    try {
      const response = await fetch(`${apiBaseUrl()}/oauth/youtube/start`, {
        method: "GET",
        credentials: "include",
        headers: { Accept: "application/json" }
      });
      const payload = await responsePayload(response);
      if (!response.ok) {
        throw new Error(
          errorMessage(payload, "YouTube authorization could not be started.")
        );
      }
      const source =
        payload && typeof payload === "object"
          ? (payload as Record<string, unknown>)
          : {};
      const authorizationUrl = safeGoogleAuthorizationUrl(
        source.authorization_url
      );
      if (!authorizationUrl) {
        throw new Error(
          "The authorization service returned an invalid Google destination."
        );
      }
      navigateToAuthorization(authorizationUrl);
    } catch (error) {
      setMutationMessage({
        tone: "error",
        text:
          error instanceof Error
            ? error.message
            : "YouTube authorization could not be started."
      });
    } finally {
      setPendingAction(null);
    }
  }

  async function disconnect() {
    const csrfToken = cookieValue("gnn_csrf_token");
    if (!csrfToken) {
      setMutationMessage({
        tone: "error",
        text: "The security token is missing. Refresh the page and try again."
      });
      return;
    }

    setPendingAction("disconnect");
    setMutationMessage(null);
    try {
      const response = await fetch(`${apiBaseUrl()}/oauth/youtube/disconnect`, {
        method: "DELETE",
        credentials: "include",
        headers: {
          Accept: "application/json",
          "X-CSRF-Token": csrfToken
        }
      });
      const payload = await responsePayload(response);
      if (!response.ok) {
        throw new Error(
          errorMessage(payload, "YouTube authorization could not be disconnected.")
        );
      }
      const nextStatus = statusFromPayload(payload, status);
      if (!nextStatus) {
        throw new Error(
          "YouTube authorization was disconnected, but its updated status was invalid."
        );
      }
      setStatus(nextStatus);
      setCollectionResult(null);
      setMutationMessage({
        tone: "success",
        text: "YouTube authorization disconnected and revoked."
      });
      router.refresh();
    } catch (error) {
      setMutationMessage({
        tone: "error",
        text:
          error instanceof Error
            ? error.message
            : "YouTube authorization could not be disconnected."
      });
    } finally {
      setPendingAction(null);
    }
  }

  async function collectOwnedAnalytics() {
    const csrfToken = cookieValue("gnn_csrf_token");
    if (!csrfToken) {
      setMutationMessage({
        tone: "error",
        text: "The security token is missing. Refresh the page and try again."
      });
      return;
    }

    setPendingAction("collect");
    setCollectionResult(null);
    setMutationMessage(null);
    try {
      const response = await fetch(`${apiBaseUrl()}/owned-analytics/collect`, {
        method: "POST",
        credentials: "include",
        headers: {
          Accept: "application/json",
          "X-CSRF-Token": csrfToken
        }
      });
      const payload = await responsePayload(response);
      if (!response.ok) {
        throw new Error(
          errorMessage(payload, "Owned analytics could not be collected.")
        );
      }
      const result = collectionResultFromPayload(payload);
      if (!result) {
        throw new Error(
          "Owned analytics collection completed, but its result was invalid."
        );
      }
      setCollectionResult(result);
      setMutationMessage(null);
      router.refresh();
    } catch (error) {
      setMutationMessage({
        tone: "error",
        text:
          error instanceof Error
            ? error.message
            : "Owned analytics could not be collected."
      });
    } finally {
      setPendingAction(null);
    }
  }

  return (
    <div className="integration-card oauth-card">
      <CirclePlay aria-hidden="true" />
      <div>
        <h3>YouTube Analytics authorization</h3>
        <div className="oauth-status-tags">
          <StateTag state={connectionStatus} />
          <StateTag state={configured ? "credentials_configured" : "credentials_required"} />
          <StateTag state={usable ? "authorization_usable" : "authorization_not_usable"} />
        </div>
        <p>
          Authorization is restricted to workspace first-party YouTube data and remains
          separate from public competitor metrics.
        </p>

        <Notice
          tone={
            analyticsCollectionStatus === "manual_trigger_available"
              ? "info"
              : "warning"
          }
          title={
            analyticsCollectionStatus === "manual_trigger_available"
              ? "Manual owned-analytics collection is available"
              : "Owned-analytics collection is unavailable"
          }
        >
          <StateTag state={analyticsCollectionStatus} /> Collection runs only when an
          authorized user triggers it. It covers locally known recent owned-channel videos,
          remains separate from public competitor metrics, and is not a scheduled or
          continuous collection service. This targeted report does not collect
          thumbnail impressions or thumbnail CTR.
        </Notice>

        <DefinitionList
          items={[
            {
              label: "Stored connection",
              value: connected ? "Connected" : "Not connected"
            },
            {
              label: "Refresh token",
              value: connected
                ? status?.refresh_available
                  ? "Available when access renewal is required"
                  : "Not available"
                : "Not applicable"
            },
            {
              label: "Last token refresh",
              value: status?.last_refreshed_at ? (
                <Timestamp value={status.last_refreshed_at} />
              ) : (
                "No refresh recorded"
              )
            },
            {
              label: "Authorization review",
              value: status?.authorization_review_due ? (
                <>
                  Review due
                  {status.authorization_review_due_at ? (
                    <> by <Timestamp value={status.authorization_review_due_at} /></>
                  ) : null}
                </>
              ) : status?.authorization_review_due_at ? (
                <>Scheduled for <Timestamp value={status.authorization_review_due_at} /></>
              ) : (
                "Not scheduled"
              )
            }
          ]}
        />

        {scopes.length ? (
          <details className="oauth-scopes">
            <summary>Inspect authorized scopes ({scopes.length})</summary>
            <ul>
              {scopes.map((scope) => (
                <li key={scope}><code>{scope}</code></li>
              ))}
            </ul>
          </details>
        ) : null}

        {status?.missing_scopes?.length ? (
          <Notice tone="warning" title="Authorization scopes are incomplete">
            Reauthorize to review the missing scopes:{" "}
            {status.missing_scopes.join(", ")}.
          </Notice>
        ) : null}

        {canCollect ? (
          <div className="oauth-collection-actions">
            <button
              className="button button--secondary"
              type="button"
              disabled={pendingAction !== null}
              aria-busy={pendingAction === "collect"}
              onClick={collectOwnedAnalytics}
            >
              {pendingAction === "collect" ? (
                <LoaderCircle className="spin" aria-hidden="true" />
              ) : null}
              {pendingAction === "collect"
                ? "Collecting owned analytics..."
                : "Collect owned analytics now"}
            </button>
            <small>
              Runs a bounded manual import for up to 28 days and 50 locally known
              recent videos per owned channel.
            </small>
          </div>
        ) : !usable ? (
          <small>
            A usable workspace authorization is required before manual collection can run.
          </small>
        ) : !canCollectForRole ? (
          <small>Your role does not permit manual owned-analytics collection.</small>
        ) : (
          <small>Manual collection is unavailable in the current service state.</small>
        )}

        {collectionResult ? (
          <Notice tone="success" title="Manual collection completed">
            <DefinitionList
              items={[
                {
                  label: "Coverage",
                  value:
                    collectionResult.requested_start_date &&
                    collectionResult.requested_end_date
                      ? `${collectionResult.requested_start_date} to ${collectionResult.requested_end_date}`
                      : "Coverage dates unavailable"
                },
                {
                  label: "Videos requested",
                  value: collectionResult.videos_requested ?? 0
                },
                {
                  label: "Rows received",
                  value: collectionResult.rows_received ?? 0
                },
                {
                  label: "Snapshots",
                  value: `${collectionResult.snapshots_created ?? 0} created, ${
                    collectionResult.snapshots_updated ?? 0
                  } updated, ${
                    collectionResult.snapshots_unchanged ?? 0
                  } unchanged`
                }
              ]}
            />
            {collectionResult.limitations?.reason ? (
              <small>{collectionResult.limitations.reason}</small>
            ) : null}
          </Notice>
        ) : null}

        {statusError ? (
          <p className="form-status form-status--error" role="alert">
            {statusError}
          </p>
        ) : null}

        {isAdministrator ? (
          <div className="button-row oauth-actions">
            {configured ? (
              <button
                className="button"
                type="button"
                disabled={pendingAction !== null}
                onClick={connect}
              >
                {pendingAction === "connect" ? (
                  <LoaderCircle className="spin" aria-hidden="true" />
                ) : null}
                {connected ? "Reauthorize owned channel" : "Connect owned channel"}
              </button>
            ) : (
              <button className="button" type="button" disabled>
                Connection unavailable
              </button>
            )}
            {connected ? (
              <button
                className="button button--danger"
                type="button"
                disabled={pendingAction !== null}
                onClick={disconnect}
              >
                {pendingAction === "disconnect" ? (
                  <LoaderCircle className="spin" aria-hidden="true" />
                ) : null}
                Disconnect authorization
              </button>
            ) : null}
          </div>
        ) : (
          <small>Administrator access is required to manage authorization.</small>
        )}

        {!configured ? (
          <small>
            Runtime OAuth client credentials and token encryption must be configured
            before authorization can begin.
          </small>
        ) : null}

        {mutationMessage ? (
          <p
            className={`form-status form-status--${mutationMessage.tone}`}
            role={mutationMessage.tone === "error" ? "alert" : "status"}
          >
            {mutationMessage.text}
          </p>
        ) : null}
      </div>
    </div>
  );
}
