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
import { useEffect, useRef, useState, type ReactNode } from "react";
import { isDemoBuild } from "@/lib/api";

interface NavItem {
  href: string;
  label: string;
  icon: typeof LayoutDashboard;
  exact?: boolean;
}

const navigation: Array<{ label: string; items: NavItem[] }> = [
  {
    label: "Briefing",
    items: [{ href: "/", label: "Today", icon: LayoutDashboard, exact: true }]
  },
  {
    label: "Intelligence",
    items: [
      { href: "/competitors", label: "Competitors", icon: Newspaper },
      { href: "/videos", label: "Video explorer", icon: Video },
      { href: "/programs", label: "Program registry", icon: BookOpenCheck },
      { href: "/reviews", label: "Review queue", icon: ListChecks },
      { href: "/topics", label: "Topic radar", icon: Radar }
    ]
  },
  {
    label: "Decisions",
    items: [
      { href: "/recommendations", label: "Recommendations", icon: ListChecks },
      { href: "/actions", label: "Action board", icon: ClipboardList }
    ]
  },
  {
    label: "Reporting",
    items: [
      { href: "/reports", label: "Reports", icon: FileText },
      { href: "/alerts", label: "Alerts", icon: Bell }
    ]
  },
  {
    label: "Operations",
    items: [
      { href: "/system/health", label: "System health", icon: Activity },
      { href: "/system/cost", label: "Cost control", icon: CircleDollarSign }
    ]
  }
];

function isCurrent(pathname: string, item: NavItem): boolean {
  return item.exact ? pathname === item.href : pathname.startsWith(item.href);
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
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

  if (pathname === "/login") {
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
          <span className="brand-mark" aria-hidden="true">GNN</span>
          <span>Editorial Intelligence</span>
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
          <span className="brand-mark" aria-hidden="true">GNN</span>
          <span className="brand-copy">
            <strong>Editorial Intelligence</strong>
            <small>Newsroom decision system</small>
          </span>
        </Link>

        <nav className="side-nav">
          {navigation.map((group) => (
            <div className="nav-group" key={group.label}>
              <p className="nav-group__label">{group.label}</p>
              {group.items.map((item) => {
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
          ))}
        </nav>

        <div className="rail-footer">
          <Link
            className={`nav-link${pathname.startsWith("/settings/compliance") ? " nav-link--current" : ""}`}
            href="/settings/compliance"
            aria-current={pathname.startsWith("/settings/compliance") ? "page" : undefined}
            onClick={() => setOpenPathname(null)}
          >
            <ShieldCheck aria-hidden="true" />
            <span>Compliance</span>
          </Link>
          <Link
            className={`nav-link${pathname === "/settings" ? " nav-link--current" : ""}`}
            href="/settings"
            aria-current={pathname === "/settings" ? "page" : undefined}
            onClick={() => setOpenPathname(null)}
          >
            <Settings aria-hidden="true" />
            <span>Settings</span>
          </Link>
          <Link className="nav-link" href="/onboarding" onClick={() => setOpenPathname(null)}>
            <BookOpenCheck aria-hidden="true" />
            <span>Setup guide</span>
          </Link>
          <SignOutButton />
        </div>
      </aside>

      <div className="workspace">
        <div className="context-bar">
          <div className="context-bar__scope">
            <span className="context-label">Organization</span>
            <strong>Gourmet News Network</strong>
          </div>
          <div className="context-bar__items">
            <span className="context-item">
              <span className="context-label">Timezone</span>
              <strong>Asia/Karachi</strong>
            </span>
            <Link className="context-search" href="/videos">
              <Search aria-hidden="true" />
              <span>Search intelligence</span>
              <kbd>/</kbd>
            </Link>
            <Link className="icon-button" href="/alerts" aria-label="Open alerts">
              <Bell aria-hidden="true" />
            </Link>
            <Link className="avatar-link" href="/settings" aria-label="Open account and organization settings">
              GN
            </Link>
          </div>
        </div>
        <main className="page-content" id="main-content">
          {children}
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
      <span className="brand-mark" aria-hidden="true">GNN</span>
      <div>
        <strong>GNN Editorial Intelligence</strong>
        <span>Evidence for newsroom decisions</span>
      </div>
      <Gauge aria-hidden="true" />
    </div>
  );
}
