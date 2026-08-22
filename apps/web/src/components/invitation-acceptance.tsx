"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import type { UserRole } from "@/lib/types";
import { sentenceCase } from "@/lib/format";

type Inspection = { status: "valid" | "expired" | "revoked" | "accepted"; organization_name?: string; name?: string; email?: string; role?: UserRole; expires_at?: string };

export function InvitationAcceptance() {
  const tokenRef = useRef("");
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [error, setError] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [pending, setPending] = useState(true);
  useEffect(() => {
    const value = new URLSearchParams(window.location.hash.replace(/^#/, "")).get("token") ?? "";
    tokenRef.current = value;
    if (!value) {
      void Promise.resolve().then(() => {
        setError("This invitation link is invalid or no longer available.");
        setPending(false);
      });
      return;
    }
    void fetch("/api/invitation-access/inspect", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token: value }) })
      .then(async (response) => { if (!response.ok) throw new Error(); return response.json() as Promise<Inspection>; })
      .then((data) => setInspection(data)).catch(() => setError("This invitation link is invalid or no longer available.")).finally(() => setPending(false));
  }, []);
  async function accept(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError("");
    const data = new FormData(event.currentTarget); const password = String(data.get("password") ?? "");
    if (password !== String(data.get("confirm_password") ?? "")) { setError("Passwords do not match."); return; }
    setPending(true);
    const response = await fetch("/api/invitation-access/accept", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ token: tokenRef.current, password }) });
    setPending(false);
    if (!response.ok) { setError("This invitation can no longer be accepted."); return; }
    setAccepted(true);
  }
  if (pending && !inspection) return <div className="auth-card"><p>Checking secure invitation…</p></div>;
  if (accepted) return <div className="auth-card"><h1>Invitation accepted</h1><p>Your account is ready. Review the required notices during normal sign-in.</p><Link className="button" href="/login">Continue to sign in</Link></div>;
  if (error && !inspection) return <div className="auth-card"><h1>Invitation unavailable</h1><p>{error}</p><Link href="/login">Return to sign in</Link></div>;
  if (inspection?.status !== "valid") return <div className="auth-card"><h1>Invitation unavailable</h1><p>This invitation is {inspection?.status ?? "invalid"} and cannot be used.</p><Link href="/login">Return to sign in</Link></div>;
  return <div className="auth-card invitation-acceptance"><p className="eyebrow">Team invitation</p><h1>Join {inspection.organization_name}</h1><p>You were invited as <strong>{sentenceCase(inspection.role ?? "viewer")}</strong>.</p><dl><dt>Name</dt><dd>{inspection.name}</dd><dt>Email</dt><dd>{inspection.email}</dd></dl><form onSubmit={accept}><label>Create password<input name="password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" /></label><label>Confirm password<input name="confirm_password" type="password" minLength={12} maxLength={1024} required autoComplete="new-password" /></label>{error ? <p className="form-status form-status--error">{error}</p> : null}<button className="button" disabled={pending}>{pending ? "Accepting…" : "Accept invitation"}</button></form></div>;
}
