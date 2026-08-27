import { NextResponse, type NextRequest } from "next/server";
import { safeReturnPath } from "@/lib/navigation";

const publicPaths = [
  "/login",
  "/accept-invitation",
  "/privacy",
  "/terms",
  "/data-deletion",
  "/legal/terms",
  "/legal/privacy"
];

function contentSecurityPolicy(nonce: string): string {
  const development = process.env.NODE_ENV === "development";
  const enforceHttps = process.env.ENFORCE_HTTPS_CSP === "true";
  const configuredApi = process.env.NEXT_PUBLIC_API_BASE_URL;
  let apiOrigin = "";
  try {
    apiOrigin = configuredApi?.startsWith("http")
      ? new URL(configuredApi).origin
      : "";
  } catch {
    apiOrigin = "";
  }
  return [
    "default-src 'self'",
    `script-src 'self' 'nonce-${nonce}' 'strict-dynamic'${development ? " 'unsafe-eval'" : ""}`,
    development
      ? "style-src 'self' 'unsafe-inline'"
      : `style-src 'self' 'nonce-${nonce}'`,
    "img-src 'self' blob: data: https://developers.google.com https://i.ytimg.com https://yt3.ggpht.com https://yt3.googleusercontent.com https://*.ggpht.com",
    "font-src 'self' data:",
    `connect-src 'self'${apiOrigin ? ` ${apiOrigin}` : ""}${development ? " http://127.0.0.1:8000 http://localhost:8000 ws://127.0.0.1:* ws://localhost:*" : ""}`,
    "media-src 'none'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
    "worker-src 'self' blob:",
    ...(development || !enforceHttps ? [] : ["upgrade-insecure-requests"])
  ].join("; ");
}

export function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  const nonce = Buffer.from(crypto.randomUUID()).toString("base64");
  const csp = contentSecurityPolicy(nonce);
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("content-security-policy", csp);
  const configuredPublicUrl = process.env.PUBLIC_APP_URL;
  if (process.env.APP_ENV === "production" && configuredPublicUrl) {
    const expectedHost = new URL(configuredPublicUrl).host;
    if (request.headers.get("host") !== expectedHost) {
      const response = NextResponse.json(
        { error: { code: "untrusted_host", message: "The requested host is not allowed." } },
        { status: 421 }
      );
      response.headers.set("content-security-policy", csp);
      return response;
    }
  }
  if (pathname === "/api" || pathname.startsWith("/api/")) {
    const response = NextResponse.next({ request: { headers: requestHeaders } });
    response.headers.set("content-security-policy", csp);
    return response;
  }
  const isPublic = publicPaths.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`)
  );
  const accessToken = request.cookies.get("gnn_access_token")?.value;

  if (!accessToken && !isPublic) {
    const login = new URL("/login", request.url);
    login.searchParams.set(
      "next",
      safeReturnPath(
        `${request.nextUrl.pathname}${request.nextUrl.search}`,
        request.nextUrl.origin
      )
    );
    const response = NextResponse.redirect(login);
    response.headers.set("content-security-policy", csp);
    return response;
  }

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("content-security-policy", csp);
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|robots.txt).*)"]
};
