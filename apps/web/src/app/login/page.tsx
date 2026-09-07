import type { Metadata } from "next";
import Link from "next/link";
import { LoginForm } from "@/components/login-form";
import { YouTubeAttribution } from "@/components/youtube-attribution";
import { safeReturnPath } from "@/lib/navigation";

export const metadata: Metadata = { title: "Sign in" };

export default async function LoginPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const requested = Array.isArray(params.next) ? params.next[0] : params.next;
  const returnTo = safeReturnPath(requested);
  const passwordChanged =
    (Array.isArray(params.password_changed)
      ? params.password_changed[0]
      : params.password_changed) === "true";
  return (
    <main className="login-page" id="main-content">
      <section className="login-panel" aria-labelledby="login-title">
        <div className="login-brand">
          <span className="brand-mark" aria-hidden="true">NEI</span>
          <span>Newsroom Editorial Intelligence</span>
        </div>
        <p className="eyebrow">Secure newsroom access</p>
        <h1 id="login-title">Sign in</h1>
        <p className="page-description">
          Access is limited by organization and role. Sessions use HTTP-only credentials and CSRF protection.
        </p>
        {passwordChanged ? (
          <p className="form-status form-status--success" role="status">
            Password changed. Sign in again with the new password.
          </p>
        ) : null}
        <LoginForm returnTo={returnTo} />
        <p className="login-help">
          Credentials are provisioned by a workspace administrator. No default password is displayed in the product.
        </p>
        <nav className="login-legal-links" aria-label="Legal">
          <Link href="/privacy">Privacy</Link>
          <Link href="/terms">Terms</Link>
          <Link href="/data-deletion">Data deletion</Link>
        </nav>
        <p className="login-prototype-note">
          Independent prototype. Not sponsored, owned, or commissioned by any configured newsroom, Google, or YouTube.
        </p>
        <YouTubeAttribution />
      </section>
    </main>
  );
}
