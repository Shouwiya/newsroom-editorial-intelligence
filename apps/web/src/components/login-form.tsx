"use client";

import { LockKeyhole, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { safeReturnPath } from "@/lib/navigation";

interface LoginError {
  detail?: string;
  message?: string;
  error?: { message?: string };
}

export function LoginForm({ returnTo = "/" }: { returnTo?: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError("");
    const form = new FormData(event.currentTarget);
    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");

    try {
      const response = await fetch(`${base}/auth/login`, {
        method: "POST",
        credentials: "include",
        headers: { "content-type": "application/json", accept: "application/json" },
        body: JSON.stringify({
          email: String(form.get("email") ?? ""),
          password: String(form.get("password") ?? ""),
          privacy_policy_accepted: form.get("privacy_policy_accepted") === "on"
        })
      });
      if (!response.ok) {
        const payload = (await response.json().catch(() => ({}))) as LoginError;
        setError(
          payload.error?.message ??
            payload.message ??
            payload.detail ??
            "Sign-in failed. Check the credentials and try again."
        );
        return;
      }
      router.replace(safeReturnPath(returnTo, window.location.origin));
      router.refresh();
    } catch {
      setError("The authentication service is unavailable.");
    } finally {
      setPending(false);
    }
  }

  return (
    <form className="login-form" onSubmit={submit}>
      <label>
        <span>Email</span>
        <input
          name="email"
          type="email"
          inputMode="email"
          autoComplete="username"
          required
          autoFocus
        />
      </label>
      <label className="legal-acceptance">
        <input name="privacy_policy_accepted" type="checkbox" required />
        <span>
          I have read and agree to the <Link href="/privacy">Privacy Notice</Link> and{" "}
          <Link href="/terms">Terms of Use</Link>, including the use of YouTube API
          Services described there.
        </span>
      </label>
      <label>
        <span>Password</span>
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          required
        />
      </label>
      {error ? <p className="form-status form-status--error" role="alert">{error}</p> : null}
      <button className="button" type="submit" disabled={pending}>
        {pending ? <LoaderCircle className="spin" aria-hidden="true" /> : <LockKeyhole aria-hidden="true" />}
        {pending ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
