"use client";

import {
  Activity,
  Bell,
  BookOpenCheck,
  ChevronRight,
  CircleDollarSign,
  ClipboardList,
  FileText,
  Gauge,
  LayoutDashboard,
  ListChecks,
  LockKeyhole,
  Menu,
  Newspaper,
  Radar,
  Search,
  Settings,
  ShieldCheck,
  Video,
  X
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  useEffect,
  useRef,
  useState,
  type ReactNode
} from "react";
import { ThemeControl } from "@/components/theme-control";
import { isDemoBuild } from "@/lib/api";
import { tenantBrandIdentity } from "@/lib/tenant-branding";
import type { UserRole } from "@/lib/types";
import {
  pathnameHasYouTubeApiPresence,
  YouTubeAttribution
} from "@/components/youtube-attribution";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  exact?: boolean;
  roles?: UserRole[];
  derived?: boolean;
}

const navigation: Array<{ label: string; items: NavItem[] }> = [
  {
    label: "Newsroom",
    items: [
      { href: "/", label: "Today", icon: LayoutDashboard, exact: true },
      { href: "/competitors", label: "Competitors", icon: Newspaper },
      { href: "/videos", label: "Videos", icon: Video },
      { href: "/topics", label: "Topics", icon: Radar, derived: true },
      { href: "/reports", label: "Reports", icon: FileText },
      { href: "/actions", label: "Actions", icon: ClipboardList, derived: true }
    ]
  },
  {
    label: "Advanced",
    items: [
      { href: "/recommendations", label: "Recommendations", icon: ListChecks, derived: true },
      { href: "/alerts", label: "Alerts", icon: Bell, derived: true }
    ]
  },
  {
    label: "Administration",
    items: [
      {
        href: "/programs",
        label: "Program registry",
        icon: BookOpenCheck,
        roles: [
          "viewer",
          "analyst",
          "editor",
          "executive",
          "administrator",
          "platform_admin"
        ]
      },
      {
        href: "/reviews",
        label: "Review queue",
        icon: ListChecks,
        derived: true,
        roles: ["editor", "administrator", "platform_admin"]
      },
      {
        href: "/system/health",
        label: "System health",
        icon: Activity,
        roles: ["administrator", "platform_admin"]
      },
      {
        href: "/settings/compliance",
        label: "Compliance",
        icon: ShieldCheck,
        roles: ["administrator", "platform_admin"]
      },
      {
        href: "/onboarding",
        label: "Setup guide",
        icon: BookOpenCheck,
        roles: ["administrator", "platform_admin"]
      }
    ]
  },
  {
    label: "Platform",
    items: [
      {
        href: "/system/cost",
        label: "Cost control",
        icon: CircleDollarSign,
        roles: ["platform_admin"]
      }
    ]
  }
];

function isCurrent(pathname: string, item: NavItem): boolean {
  return item.exact ? pathname === item.href : pathname.startsWith(item.href);
}

export function AppShell({
  children,
  role,
  organizationName,
  brandingName,
  timezone,
  derivedAnalyticsEnabled = false
}: {
  children: ReactNode;
  role?: UserRole | (string & {});
  organizationName?: string | null;
  brandingName?: string | null;
  timezone?: string | null;
  derivedAnalyticsEnabled?: boolean;
}) {
  const pathname = usePathname();
  const tenant = tenantBrandIdentity({
    organizationName,
    brandingName
  });
  const [openPathname, setOpenPathname] = useState<string | null>(null);
  const open = openPathname === pathname;
  const [mobileNavigation, setMobileNavigation] = useState(false);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const navigationRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const query = window.matchMedia?.("(max-width: 64rem)");
    if (!query) {
      return;
    }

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
        (document.activeElement === firstFocusable ||
          !navigationElement?.contains(document.activeElement))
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

  const publicPath = [
    "/login",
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
            <span className="demo-ribbon__label">Synthetic demo</span>
            <span>Sign in to the isolated demo organization.</span>
          </div>
        ) : null}
        {children}
      </div>
    );
  }

  return (
    <div className="app-shell">
      {isDemoBuild ? (
        <div className="demo-ribbon" role="status">
          <span className="demo-ribbon__label">Synthetic demo</span>
          <span>Not connected to live YouTube data. Exports remain marked as demo.</span>
        </div>
      ) : null}

      <header className="mobile-header">
        <button
          ref={menuButtonRef}
          className="icon-button"
          type="button"
          aria-label={open ? "Close navigation" : "Open navigation"}
          aria-expanded={open}
          aria-controls="primary-navigation"
          onClick={() =>
            setOpenPathname((value) => (value === pathname ? null : pathname))
          }
        >
          {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        </button>
        <Link className="mobile-brand" href="/" onClick={() => setOpenPathname(null)}>
          <span className="brand-mark" aria-hidden="true">NEI</span>
          <span>Newsroom Editorial Intelligence</span>
        </Link>
      </header>

      {open && mobileNavigation ? (
        <button
          className="nav-scrim"
          type="button"
          aria-label="Close navigation"
          onClick={() => {
            setOpenPathname(null);
            window.setTimeout(() => menuButtonRef.current?.focus(), 0);
          }}
        />
      ) : null}

      <aside
        ref={navigationRef}
        className={`side-rail${open ? " side-rail--open" : ""}`}
        id="primary-navigation"
        aria-label="Primary"
        aria-hidden={mobileNavigation && !open ? true : undefined}
        aria-modal={mobileNavigation && open ? true : undefined}
        role={mobileNavigation && open ? "dialog" : undefined}
        inert={mobileNavigation && !open}
      >
        <Link className="brand" href="/" onClick={() => setOpenPathname(null)}>
          <span className="brand-mark" aria-hidden="true">NEI</span>
          <span className="brand-copy">
            <strong>Editorial Intelligence</strong>
            <small>Newsroom decision system</small>
          </span>
        </Link>

        <nav className="side-nav">
          {navigation.map((group) => {
            const visibleItems = group.items.filter(
              (item) =>
                (!item.derived || derivedAnalyticsEnabled) &&
                (!item.roles || (role ? item.roles.includes(role as UserRole) : false))
            );
            if (!visibleItems.length) return null;
            return (
            <div className="nav-group" key={group.label}>
              <p className="nav-group__label">{group.label}</p>
              {visibleItems.map((item) => {
                const Icon = item.icon;
                const current = isCurrent(pathname, item);
                return (
                  <Link
                    className={`nav-link${current ? " nav-link--current" : ""}`}
                    href={item.href}
                    aria-current={current ? "page" : undefined}
                    key={item.href}
                    onClick={() => setOpenPathname(null)}
                  >
                    <Icon aria-hidden="true" />
                    <span>{item.label}</span>
                    {current ? <ChevronRight className="nav-link__arrow" aria-hidden="true" /> : null}
                  </Link>
                );
              })}
            </div>
            );
          })}
        </nav>

        <div className="rail-footer">
          <Link
            className={`nav-link${pathname === "/settings" ? " nav-link--current" : ""}`}
            href="/settings"
            aria-current={pathname === "/settings" ? "page" : undefined}
            onClick={() => setOpenPathname(null)}
          >
            <Settings aria-hidden="true" />
            <span>Account settings</span>
          </Link>
          <nav className="rail-legal-links" aria-label="Legal and privacy">
            <Link href="/privacy">Privacy</Link>
            <Link href="/terms">Terms</Link>
            <Link href="/data-deletion">Data deletion</Link>
          </nav>
          <SignOutButton />
        </div>
      </aside>

      <div className="workspace">
        <div className="context-bar">
          <div className="context-bar__scope">
            <span className="context-label">Workspace</span>
            <strong>{tenant.displayName}</strong>
            {tenant.displayName !== tenant.organizationName ? (
              <span className="context-sublabel">{tenant.organizationName}</span>
            ) : null}
          </div>
          <div className="context-bar__items">
            <span className="context-item">
              <span className="context-label">Timezone</span>
              <strong>{timezone ?? "Workspace default"}</strong>
            </span>
            <Link className="context-search" href="/videos">
              <Search aria-hidden="true" />
              <span>Search intelligence</span>
              <kbd>/</kbd>
            </Link>
            <ThemeControl />
            {derivedAnalyticsEnabled ? (
              <Link className="icon-button" href="/alerts" aria-label="Open alerts">
                <Bell aria-hidden="true" />
              </Link>
            ) : null}
            <Link
              className="avatar-link"
              href="/settings"
              aria-label={`Open ${tenant.displayName} account and organization settings`}
              title={tenant.displayName}
            >
              {tenant.initials}
            </Link>
          </div>
        </div>
        <main className="page-content" id="main-content">
          {children}
          {pathnameHasYouTubeApiPresence(pathname) ? <YouTubeAttribution /> : null}
        </main>
      </div>
    </div>
  );
}

function SignOutButton() {
  const [pending, setPending] = useState(false);

  async function signOut() {
    setPending(true);
    const csrfToken = document.cookie
      .split("; ")
      .find((cookie) => cookie.startsWith("gnn_csrf_token="))
      ?.split("=")
      .slice(1)
      .join("=");
    const base = (process.env.NEXT_PUBLIC_API_BASE_URL ?? "/api").replace(/\/+$/, "");
    try {
      await fetch(`${base}/auth/logout`, {
        method: "POST",
        credentials: "include",
        headers: csrfToken ? { "x-csrf-token": decodeURIComponent(csrfToken) } : {}
      });
    } finally {
      window.location.assign("/login");
    }
  }

  return (
    <button
      className="nav-link nav-link--button"
      type="button"
      disabled={pending}
      onClick={signOut}
    >
      <LockKeyhole aria-hidden="true" />
      <span>{pending ? "Signing out…" : "Sign out"}</span>
    </button>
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
