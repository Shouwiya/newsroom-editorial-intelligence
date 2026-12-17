"use client";

import {
  Activity,
  CircleAlert,
  FileText,
  Gauge,
  LayoutDashboard,
  LockKeyhole,
  LogOut,
  Menu,
  Moon,
  Search,
  Settings,
  Sun,
  Library,
  UserRoundCog,
  Users,
  Video,
  X
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { isDemoBuild } from "@/lib/api";
import {
  applyThemePreference,
  persistBrowserThemePreference,
  readStoredBrowserThemePreference
} from "@/lib/theme";
import {
  normalizeTenantAccent,
  normalizeTenantLogoDataUrl,
  tenantAccentPalette,
  TENANT_IDENTITY_UPDATED_EVENT,
  tenantBrandIdentity,
  type TenantIdentityUpdatedDetail
} from "@/lib/tenant-branding";
import type { UserRole } from "@/lib/types";
import {
  pathnameHasYouTubeApiPresence,
  YouTubeAttribution
} from "@/components/youtube-attribution";
import { MotionController } from "@/components/motion-controller";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  exact?: boolean;
  roles?: UserRole[];
}

const navigation: Array<{ label: string; items: NavItem[] }> = [
  {
    label: "Overview",
    items: [
      { href: "/", label: "Today", icon: LayoutDashboard, exact: true },
      ...(process.env.NEXT_PUBLIC_AI_BETA === "true"
        ? [{ href: "/ai", label: "AI Lab · Synthetic", icon: FileText }]
        : [])
    ]
  },
  {
    label: "Content",
    items: [
      { href: "/competitors", label: "Competitors", icon: Users },
      { href: "/videos", label: "Video Explorer", icon: Video },
      {
        href: "/programs",
        label: "Programs",
        icon: Library,
        roles: ["viewer", "analyst", "editor", "executive", "administrator", "platform_admin"]
      }
    ]
  },
  {
    label: "Reporting",
    items: [{ href: "/reports", label: "Reports", icon: FileText }]
  },
  {
    label: "Operations",
    items: [
      {
        href: "/system/health",
        label: "Collection Health",
        icon: Activity,
        roles: ["administrator", "platform_admin"]
      },
      {
        href: "/data-quality",
        label: "Data Quality",
        icon: CircleAlert,
        roles: ["administrator", "platform_admin"]
      }
    ]
  },
  {
    label: "Organization",
    items: [
      { href: "/team", label: "Team & access", icon: UserRoundCog },
      { href: "/settings", label: "Organization Settings", icon: Settings }
    ]
  }
];

function isCurrent(pathname: string, item: NavItem): boolean {
  return item.exact ? pathname === item.href : pathname.startsWith(item.href);
}

function ShellYouTubeMark() {
  return (
    <svg
      className="nei-youtube-mark"
      viewBox="0 0 24 18"
      width="14"
      height="11"
      focusable="false"
      aria-hidden="true"
    >
      <rect x="0" y="0" width="24" height="18" rx="4" fill="#ff0033" />
      <path d="M10 5.25 16 9l-6 3.75Z" fill="#ffffff" />
    </svg>
  );
}


function channelAvatarFromPayload(payload: unknown, preferredName: string): string | null {
  const root = payload && typeof payload === "object" ? payload as Record<string, unknown> : null;
  const items = Array.isArray(payload)
    ? payload
    : root && Array.isArray(root.items)
      ? root.items
      : root && Array.isArray(root.data)
        ? root.data
        : [];
  const preferred = preferredName.toLocaleLowerCase();
  const normalizedPreferred = preferred.replace(/[^a-z0-9]/g, "");

  const channels = items.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const channel = item as Record<string, unknown>;
    const name = typeof channel.name === "string"
      ? channel.name
      : typeof channel.channel_name === "string"
        ? channel.channel_name
        : "";
    const handle = typeof channel.handle === "string" ? channel.handle : "";
    const thumbnail = typeof channel.thumbnail_url === "string" ? channel.thumbnail_url : "";
    return thumbnail ? [{ name, handle, thumbnail }] : [];
  });

  const exact = channels.find((channel) => {
    const name = channel.name.toLocaleLowerCase();
    return preferred.includes(name) || name.includes(preferred);
  });
  if (exact) return exact.thumbnail;

  const tokenMatch = channels.find((channel) => {
    const key = `${channel.name}${channel.handle}`.toLocaleLowerCase().replace(/[^a-z0-9]/g, "");
    if (preferred.includes("gnn") && key.includes("gnn")) return true;
    return normalizedPreferred.includes(key) || key.includes(normalizedPreferred);
  });
  return tokenMatch?.thumbnail ?? null;
}

export function AppShell({
  children,
  role,
  tenantId,
  organizationName,
  brandingName,
  brandingAccent,
  brandingLogoDataUrl,
  defaultAppearance = "dark",
  timezone,
  derivedAnalyticsEnabled = false
}: {
  children: ReactNode;
  role?: UserRole | (string & {});
  tenantId?: string | number | null;
  organizationName?: string | null;
  brandingName?: string | null;
  brandingAccent?: string | null;
  brandingLogoDataUrl?: string | null;
  defaultAppearance?: "light" | "dark";
  timezone?: string | null;
  derivedAnalyticsEnabled?: boolean;
}) {
  const pathname = usePathname();
  const [tenantOverride, setTenantOverride] = useState<({
    sourceTenantId?: string | number | null;
    sourceOrganizationName?: string | null;
    sourceBrandingName?: string | null;
    sourceBrandingAccent?: string | null;
    sourceBrandingLogoDataUrl?: string | null;
    sourceDefaultAppearance?: "light" | "dark";
  } & TenantIdentityUpdatedDetail) | null>(null);
  const tenantInput = tenantOverride &&
    tenantOverride.sourceTenantId === tenantId &&
    tenantOverride.sourceOrganizationName === organizationName &&
    tenantOverride.sourceBrandingName === brandingName &&
    tenantOverride.sourceBrandingAccent === brandingAccent &&
    tenantOverride.sourceBrandingLogoDataUrl === brandingLogoDataUrl &&
    tenantOverride.sourceDefaultAppearance === defaultAppearance
    ? tenantOverride
    : {
        organizationName,
        brandingName,
        accentColor: brandingAccent,
        logoDataUrl: brandingLogoDataUrl,
        defaultAppearance
      };
  const tenant = tenantBrandIdentity(tenantInput);
  const [openPathname, setOpenPathname] = useState<string | null>(null);
  const open = openPathname === pathname;
  const [mobileNavigation, setMobileNavigation] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(defaultAppearance);
  const [channelAvatar, setChannelAvatar] = useState<{ key: string; url: string } | null>(null);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [loggingOut, setLoggingOut] = useState(false);
  const [logoutError, setLogoutError] = useState("");
  const profileControlRef = useRef<HTMLDivElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const navigationRef = useRef<HTMLElement>(null);

  useEffect(() => {
    function updateTenantIdentity(event: Event) {
      const detail = (event as CustomEvent<TenantIdentityUpdatedDetail>).detail;
      if (!detail?.organizationName || !detail.brandingName) return;
      setTenantOverride({
        sourceTenantId: tenantId,
        sourceOrganizationName: organizationName,
        sourceBrandingName: brandingName,
        sourceBrandingAccent: brandingAccent,
        sourceBrandingLogoDataUrl: brandingLogoDataUrl,
        sourceDefaultAppearance: defaultAppearance,
        organizationName: detail.organizationName,
        brandingName: detail.brandingName,
        accentColor: detail.accentColor === undefined ? brandingAccent : detail.accentColor,
        logoDataUrl: detail.logoDataUrl === undefined ? brandingLogoDataUrl : detail.logoDataUrl,
        defaultAppearance: detail.defaultAppearance ?? defaultAppearance
      });
    }
    window.addEventListener(TENANT_IDENTITY_UPDATED_EVENT, updateTenantIdentity);
    return () => window.removeEventListener(
      TENANT_IDENTITY_UPDATED_EVENT,
      updateTenantIdentity
    );
  }, [brandingAccent, brandingLogoDataUrl, brandingName, defaultAppearance, organizationName, tenantId]);

  useEffect(() => {
    const root = document.documentElement;
    const syncTheme = () => {
      const resolved = root.dataset.theme;
      if (resolved === "dark" || resolved === "light") setTheme(resolved);
    };
    syncTheme();
    const observer = new MutationObserver(syncTheme);
    observer.observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    if (readStoredBrowserThemePreference() !== null) return;
    const tenantDefault = tenantInput.defaultAppearance === "light" ? "light" : "dark";
    applyThemePreference(document.documentElement, tenantDefault, tenantDefault === "dark");
    document.documentElement.dataset.themePreference = "organization";
  }, [tenantInput.defaultAppearance]);

  useEffect(() => {
    if (!profileMenuOpen) return;
    const closeOnOutsidePointer = (event: PointerEvent) => {
      if (event.target instanceof Node && !profileControlRef.current?.contains(event.target)) {
        setProfileMenuOpen(false);
      }
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setProfileMenuOpen(false);
      profileControlRef.current?.querySelector<HTMLButtonElement>(".nei-avatar")?.focus();
    };
    document.addEventListener("pointerdown", closeOnOutsidePointer);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutsidePointer);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [profileMenuOpen]);

  async function logOut() {
    if (loggingOut) return;
    setLoggingOut(true);
    setLogoutError("");
    const csrfCookie = document.cookie
      .split(";")
      .map((value) => value.trim())
      .find((value) => value.startsWith("gnn_csrf_token="))
      ?.slice("gnn_csrf_token=".length);
    if (!csrfCookie) {
      setLogoutError("We could not verify this sign-out request. Refresh the page and try again.");
      setLoggingOut(false);
      return;
    }
    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST",
        credentials: "same-origin",
        headers: { "x-csrf-token": decodeURIComponent(csrfCookie) }
      });
      if (!response.ok) throw new Error("Sign-out request failed.");
      // A completed sign-out must win over any in-flight workspace navigation
      // and discard the authenticated client-router cache.
      window.location.replace("/login");
    } catch {
      setLogoutError("We could not sign you out. Check your connection and try again.");
      setLoggingOut(false);
    }
  }

  useEffect(() => {
    const query = window.matchMedia?.("(max-width: 56.25rem)");
    if (!query) return;
    const syncNavigationMode = () => {
      setMobileNavigation(query.matches);
      if (!query.matches) setOpenPathname(null);
    };
    syncNavigationMode();
    query.addEventListener("change", syncNavigationMode);
    return () => query.removeEventListener("change", syncNavigationMode);
  }, []);

  useEffect(() => {
    if (!mobileNavigation || !open) return;
    const navigationElement = navigationRef.current;
    const focusableElements = Array.from(
      navigationElement?.querySelectorAll<HTMLElement>(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
      ) ?? []
    );
    const firstFocusable = focusableElements.at(0);
    const lastFocusable = focusableElements.at(-1);
    const previousOverflow = document.body.style.overflow;
    const focusTimer = window.setTimeout(() => firstFocusable?.focus(), 0);
    document.body.style.overflow = "hidden";

    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpenPathname(null);
        window.setTimeout(() => menuButtonRef.current?.focus(), 0);
        return;
      }
      if (event.key !== "Tab" || !firstFocusable || !lastFocusable) return;
      if (
        event.shiftKey &&
        (document.activeElement === firstFocusable || !navigationElement?.contains(document.activeElement))
      ) {
        event.preventDefault();
        lastFocusable.focus();
      } else if (!event.shiftKey && document.activeElement === lastFocusable) {
        event.preventDefault();
        firstFocusable.focus();
      }
    }

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      window.clearTimeout(focusTimer);
      document.removeEventListener("keydown", handleKeyDown);
      document.body.style.overflow = previousOverflow;
    };
  }, [mobileNavigation, open]);

  useEffect(() => {
    let disposed = false;
    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");
    const preferredName = `${tenantInput.brandingName ?? ""} ${tenantInput.organizationName ?? ""}`.trim() || "GNN";
    const tenantKey = tenantId === null || tenantId === undefined
      ? `${tenantInput.organizationName ?? ""}\u0000${tenantInput.brandingName ?? ""}`
      : String(tenantId);

    void fetch(`${base}/channels?kind=owned&limit=25`, { credentials: "include" })
      .then(async (response) => response.ok ? response.json() as Promise<unknown> : null)
      .then((payload) => {
        if (disposed) return;
        const logo = channelAvatarFromPayload(payload, preferredName);
        if (logo) setChannelAvatar({ key: tenantKey, url: logo });
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === "AbortError") return;
        // Keep initials when no owned-channel image is available.
      });

    return () => {
      disposed = true;
    };
  }, [tenantId, tenantInput.brandingName, tenantInput.organizationName]);

  const publicPath = [
    "/login",
    "/accept-invitation",
    "/privacy",
    "/terms",
    "/data-deletion",
    "/legal/privacy",
    "/legal/terms"
  ].includes(pathname);

  if (publicPath) {
    return (
      <div className="auth-shell">
        {isDemoBuild ? (
          <div className="demo-ribbon" role="status">
            <span className="demo-ribbon__label">{process.env.NEXT_PUBLIC_AI_BETA === "true" ? "Isolated AI beta" : "Synthetic demo"}</span>
            <span>Sign in to the isolated demo organization.</span>
          </div>
        ) : null}
        {children}
      </div>
    );
  }

  const closeNavigation = () => setOpenPathname(null);
  const topbarName = tenant.organizationName;
  const accountName = tenant.displayName;
  const orgMark = (tenantInput.brandingName || accountName || topbarName || "GNN").replace(/[^A-Za-z0-9]/g, "").slice(0, 3).toUpperCase() || "GNN";
  const accentColor = normalizeTenantAccent(tenantInput.accentColor);
  const accentPalette = tenantAccentPalette(accentColor);
  const configuredLogoUrl = normalizeTenantLogoDataUrl(tenantInput.logoDataUrl);
  const tenantAvatarKey = tenantId === null || tenantId === undefined
    ? `${tenantInput.organizationName ?? ""}\u0000${tenantInput.brandingName ?? ""}`
    : String(tenantId);
  const channelAvatarUrl = channelAvatar?.key === tenantAvatarKey ? channelAvatar.url : null;
  const identityLogoUrl = configuredLogoUrl ?? channelAvatarUrl;
  const brandingStyle = accentPalette
    ? ({
        "--tenant-accent-light": accentPalette.light,
        "--tenant-accent-light-hover": accentPalette.lightHover,
        "--tenant-on-accent-light": accentPalette.lightOnAccent,
        "--tenant-accent-dark": accentPalette.dark,
        "--tenant-accent-dark-hover": accentPalette.darkHover,
        "--tenant-on-accent-dark": accentPalette.darkOnAccent,
        "--tenant-accent-shell": accentPalette.dark
      } as CSSProperties)
    : undefined;

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    persistBrowserThemePreference(next);
    applyThemePreference(document.documentElement, next, next === "dark");
  }

  return (
    <div
      id="nei-newsroom-canvas"
      className={open && mobileNavigation ? "is-nav-open" : undefined}
      data-theme={theme}
      data-craft="final"
      data-design="signal"
      data-refinement="editorial"
      data-variant="analytical"
      data-color-system="graphite-slate"
      data-view={pathname === "/" ? "today" : "application"}
      data-chart="movement"
      data-sample-state="normal"
      data-prototype="version-c"
      data-derived-analytics={derivedAnalyticsEnabled ? "enabled" : "locked"}
      data-timezone={timezone ?? undefined}
      data-tenant-accent={accentPalette ? "custom" : "default"}
      style={brandingStyle}
    >
      <div className="nei-app">
        <header className="nei-topbar d-navbar">
          <Link className="nei-product" href="/" onClick={closeNavigation} aria-label="Editorial Intelligence Newsroom decision system">
            <span className="nei-product-mark" aria-hidden="true">NEI</span>
            <span className="nei-product-copy">
              <b>Newsroom</b>
              <span>Editorial intelligence</span>
            </span>
          </Link>

          <div className="nei-contextbar">
            <button
              ref={menuButtonRef}
              className="nei-menu-toggle d-btn d-btn-square"
              type="button"
              aria-label={open ? "Close navigation" : "Open navigation"}
              aria-expanded={open}
              aria-controls="primary-navigation"
              onClick={() => setOpenPathname((value) => (value === pathname ? null : pathname))}
            >
              {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
            </button>

            <div className="nei-org-context">
              <div className="nei-org-logo" role="img" aria-label={`${topbarName} organization mark`}>
                {configuredLogoUrl ? (
                  <img
                    className="nei-org-logo-image"
                    src={configuredLogoUrl}
                    alt=""
                    width={38}
                    height={28}
                  />
                ) : orgMark}
              </div>
              <div>
                <span className="nei-eyebrow">Organization</span>
                <b title={topbarName}>{topbarName}</b>
              </div>
            </div>

            <div className="nei-context-spacer" />

            <Link className="nei-command-search" href="/videos" aria-label="Search newsroom">
              <Search aria-hidden="true" />
              <span>Search newsroom</span>
            </Link>

            <span className="nei-sample-state">{process.env.NEXT_PUBLIC_AI_BETA === "true" ? "Local AI beta" : process.env.NEXT_PUBLIC_METADATA_DEMO === "true" ? "Stored API data" : isDemoBuild ? "Sample data" : "Live data"}</span>

            <button
              className="nei-theme-toggle d-btn"
              type="button"
              aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
              aria-pressed={theme === "dark"}
              onClick={toggleTheme}
            >
              {theme === "dark" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
              <span>{theme === "dark" ? "Light mode" : "Dark mode"}</span>
            </button>

            <div className="nei-profile-control" ref={profileControlRef}>
              <button
                className="nei-avatar"
                type="button"
                aria-label={`Open ${accountName} account and organization settings`}
                aria-haspopup="true"
                aria-expanded={profileMenuOpen}
                aria-controls="nei-profile-menu"
                title={accountName}
                onClick={() => {
                  setLogoutError("");
                  setProfileMenuOpen((open) => !open);
                }}
              >
                {identityLogoUrl ? (
                  <img
                    className="nei-avatar-image"
                    src={identityLogoUrl}
                    alt=""
                    width={28}
                    height={28}
                    loading="eager"
                    referrerPolicy="no-referrer"
                  />
                ) : (
                  tenant.initials
                )}
              </button>
              {profileMenuOpen ? (
                <div className="nei-profile-menu" id="nei-profile-menu" aria-label="Account menu">
                  <span className="nei-profile-menu__account">{accountName}</span>
                  <Link href="/settings" onClick={() => setProfileMenuOpen(false)}>
                    <Settings aria-hidden="true" />
                    <span>Settings</span>
                  </Link>
                  <button type="button" onClick={logOut} disabled={loggingOut}>
                    <LogOut aria-hidden="true" />
                    <span>{loggingOut ? "Signing out…" : "Log out"}</span>
                  </button>
                  {logoutError ? <p role="alert">{logoutError}</p> : null}
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <div className="nei-body">
          {open && mobileNavigation ? (
            <button
              className="nei-nav-scrim"
              type="button"
              aria-label="Close navigation"
              onClick={() => {
                closeNavigation();
                window.setTimeout(() => menuButtonRef.current?.focus(), 0);
              }}
            />
          ) : null}

          <aside
            ref={navigationRef}
            className="nei-sidebar"
            id="primary-navigation"
            aria-label="Primary"
            aria-hidden={mobileNavigation && !open ? true : undefined}
            aria-modal={mobileNavigation && open ? true : undefined}
            role={mobileNavigation && open ? "dialog" : undefined}
            inert={mobileNavigation && !open}
          >
            <div className="nei-sidebar-scroll">
              {navigation.map((group) => {
                const visibleItems = group.items.filter(
                  (item) => !item.roles || (role ? item.roles.includes(role as UserRole) : false)
                );
                if (!visibleItems.length) return null;
                return (
                  <nav className="nei-nav-group" key={group.label} aria-label={group.label}>
                    <div className="nei-nav-label">{group.label}</div>
                    <ul className="nei-nav-list d-menu">
                    {visibleItems.map((item) => {
                      const Icon = item.icon;
                      const current = isCurrent(pathname, item);
                      return (
                        <li key={item.href}><Link
                          className={`nei-nav-item${current ? " is-active" : ""}`}
                          href={item.href}
                          aria-current={current ? "page" : undefined}
                          onClick={closeNavigation}
                        >
                          <Icon aria-hidden="true" />
                          <span>{item.label}</span>
                        </Link></li>
                      );
                    })}
                    </ul>
                  </nav>
                );
              })}
            </div>

            <div className="nei-sidebar-foot">
              <div className="nei-service-state"><ShellYouTubeMark /><span>{process.env.NEXT_PUBLIC_AI_BETA === "true" ? "Isolated beta · see tab data source" : "YouTube public data"}</span></div>
              <p><LockKeyhole aria-hidden="true" /> Advanced Intelligence remains locked until external approval.</p>
              <nav className="nei-legal-links" aria-label="Legal and data controls">
                <Link href="/privacy" onClick={closeNavigation}>Privacy</Link>
                <Link href="/terms" onClick={closeNavigation}>Terms</Link>
                <Link href="/data-deletion" onClick={closeNavigation}>Data deletion</Link>
              </nav>
            </div>
          </aside>

          <main className="nei-main" id="main-content">
            <div className={
              pathname === "/"
                ? undefined
                : pathname === "/competitors"
                  ? "page-content page-content--fluid"
                  : "page-content"
            }>{children}</div>
            {pathnameHasYouTubeApiPresence(pathname) ? (
              <div className="nei-youtube-attribution"><YouTubeAttribution /></div>
            ) : null}
            <MotionController routeKey={pathname} />
          </main>
        </div>
      </div>
    </div>
  );
}

export function PrintBrand() {
  return (
    <div className="print-brand">
      <span className="brand-mark" aria-hidden="true">NEI</span>
      <div>
        <strong>Newsroom Editorial Intelligence</strong>
        <span>Evidence for newsroom decisions</span>
      </div>
      <Gauge aria-hidden="true" />
    </div>
  );
}
