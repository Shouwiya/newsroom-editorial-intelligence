import {
  AlertCircle,
  ArrowDownRight,
  ArrowRight,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  ChevronRight,
  CircleAlert,
  Clock3,
  Database,
  ExternalLink,
  FileQuestion,
  Info,
  LockKeyhole,
  RefreshCw,
  ShieldAlert,
  TriangleAlert
} from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import type { ApiResult } from "@/lib/api";
import {
  formatDateTime,
  formatPercent,
  freshnessLabel,
  sentenceCase
} from "@/lib/format";
import type {
  Freshness,
  FreshnessState,
  MetricValue,
  MomentumState,
  Provenance
} from "@/lib/types";

export function PageHeader({
  eyebrow,
  title,
  description,
  meta,
  actions
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  meta?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="page-header" data-motion-reveal="header">
      <div className="page-header__copy">
        {eyebrow ? <p className="eyebrow">{eyebrow}</p> : null}
        <h1>{title}</h1>
        {description ? <p className="page-description">{description}</p> : null}
        {meta ? <div className="page-meta">{meta}</div> : null}
      </div>
      {actions ? <div className="page-header__actions">{actions}</div> : null}
    </header>
  );
}

export function Section({
  title,
  description,
  actions,
  children,
  className = ""
}: {
  title: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`section ${className}`.trim()} data-motion-reveal="section">
      <header className="section-header">
        <div>
          <h2>{title}</h2>
          {description ? <p>{description}</p> : null}
        </div>
        {actions ? <div className="section-actions">{actions}</div> : null}
      </header>
      {children}
    </section>
  );
}

export function OperationalStrip({
  label,
  items
}: {
  label: string;
  items: Array<{
    label: string;
    value: ReactNode;
    note?: ReactNode;
    tone?: "neutral" | "good" | "attention";
  }>;
}) {
  return (
    <section className="operational-strip" aria-label={label} data-motion-reveal="summary">
      <dl data-motion-stagger="metrics">
        {items.map((item) => (
          <div className={`operational-strip__item operational-strip__item--${item.tone ?? "neutral"}`} key={item.label}>
            <dt>{item.label}</dt>
            <dd>{item.value}</dd>
            {item.note ? <span>{item.note}</span> : null}
          </div>
        ))}
      </dl>
    </section>
  );
}

export function Subsection({
  title,
  children
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="subsection">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

export function ActionLink({
  href,
  children,
  secondary = false,
  external = false
}: {
  href: string;
  children: ReactNode;
  secondary?: boolean;
  external?: boolean;
}) {
  return (
    <Link
      className={secondary ? "button button--secondary" : "button"}
      href={href}
      target={external ? "_blank" : undefined}
      rel={external ? "noreferrer" : undefined}
    >
      {children}
      {external ? <ExternalLink aria-hidden="true" /> : <ArrowRight aria-hidden="true" />}
    </Link>
  );
}

export function TextLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link className="text-link" href={href}>
      {children}
      <ChevronRight aria-hidden="true" />
    </Link>
  );
}

export function Timestamp({
  value,
  timezone = "Asia/Karachi",
  fallback = "Unknown"
}: {
  value?: string | null;
  timezone?: string;
  fallback?: string;
}) {
  if (!value) return <span>{fallback}</span>;
  return (
    <time dateTime={value} title={new Date(value).toISOString()}>
      {formatDateTime(value, timezone)}
    </time>
  );
}

export function FreshnessIndicator({
  freshness,
  compact = false
}: {
  freshness?: Freshness | null;
  compact?: boolean;
}) {
  const state: FreshnessState = freshness?.state ?? "unknown";
  const label = freshnessLabel(freshness);
  return (
    <span
      className={`freshness freshness--${state}`}
      title={
        freshness?.observed_at
          ? `${label}; observed ${formatDateTime(freshness.observed_at)}`
          : "No recent observation timestamp is available"
      }
    >
      <span className="freshness__dot" aria-hidden="true" />
      <span>{label}</span>
      {!compact && freshness?.observed_at ? (
        <span className="freshness__time">
          · <Timestamp value={freshness.observed_at} />
        </span>
      ) : null}
    </span>
  );
}

export function StateTag({
  state,
  children
}: {
  state?: string | null;
  children?: ReactNode;
}) {
  const normalized = (state ?? "unknown").toLowerCase().replaceAll(" ", "_");
  return (
    <span className={`state-tag state-tag--${normalized}`}>
      {children ?? sentenceCase(state)}
    </span>
  );
}

export function MomentumTag({ state }: { state?: MomentumState | string | null }) {
  const normalized = state ?? "insufficient_data";
  let Icon = ArrowRight;
  if (normalized === "accelerating" || normalized === "breakout") Icon = ArrowUpRight;
  if (normalized === "slowing" || normalized === "underperforming") Icon = ArrowDownRight;
  return (
    <span className={`momentum momentum--${normalized}`}>
      <Icon aria-hidden="true" />
      {sentenceCase(normalized)}
    </span>
  );
}

export function DataScope({
  scope
}: {
  scope: "public" | "owned" | "derived" | "manual" | "external" | "synthetic";
}) {
  const labels = {
    public: "YouTube public data",
    owned: "Workspace authorized analytics",
    derived: "Editorial Intelligence derived metric",
    manual: "Manual editorial input",
    external: "External trend source",
    synthetic: "Synthetic demo fixture"
  };
  return (
    <span className={`data-scope data-scope--${scope}`}>
      <Database aria-hidden="true" />
      {labels[scope]}
    </span>
  );
}

export function MetricReadout({
  metric,
  format,
  className = ""
}: {
  metric: MetricValue;
  format?: (value: number | string | null) => string;
  className?: string;
}) {
  const value =
    format?.(metric.value) ??
    (metric.value === null || metric.value === undefined ? "—" : String(metric.value));
  return (
    <div className={`metric-readout ${className}`.trim()}>
      <div className="metric-readout__heading">
        <span>{metric.label}</span>
        <MethodologyDisclosure provenance={metric.provenance} label={metric.label} />
      </div>
      <div className="metric-readout__value">
        {value}
        {metric.unit ? <span>{metric.unit}</span> : null}
      </div>
      {metric.change !== null && metric.change !== undefined ? (
        <div
          className={`metric-change metric-change--${
            metric.direction ?? (metric.change > 0 ? "up" : metric.change < 0 ? "down" : "flat")
          }`}
        >
          {metric.change > 0 ? "+" : ""}
          {formatPercent(metric.change)}
          <span> versus comparison window</span>
        </div>
      ) : (
        <div className="metric-readout__context">
          {metric.provenance.observation_window ?? "Observation window unavailable"}
        </div>
      )}
    </div>
  );
}

export function MethodologyDisclosure({
  provenance,
  label = "metric"
}: {
  provenance: Provenance;
  label?: string;
}) {
  return (
    <details className="methodology">
      <summary aria-label={`Show methodology for ${label}`}>
        <Info aria-hidden="true" />
      </summary>
      <div className="methodology__popover">
        <strong>Metric methodology</strong>
        <dl>
          <div>
            <dt>Definition</dt>
            <dd>{provenance.definition ?? "Definition not supplied"}</dd>
          </div>
          <div>
            <dt>Window</dt>
            <dd>{provenance.observation_window ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd>{provenance.source}</dd>
          </div>
          <div>
            <dt>Last updated</dt>
            <dd>
              {provenance.last_updated ? (
                <Timestamp value={provenance.last_updated} />
              ) : (
                "Not supplied"
              )}
            </dd>
          </div>
          <div>
            <dt>Sample</dt>
            <dd>{provenance.sample_size ?? "Not supplied"}</dd>
          </div>
          <div>
            <dt>Confidence</dt>
            <dd>{provenance.confidence ?? "Not supplied"}</dd>
          </div>
          {provenance.limitation ? (
            <div>
              <dt>Limitation</dt>
              <dd>{provenance.limitation}</dd>
            </div>
          ) : null}
        </dl>
      </div>
    </details>
  );
}

export function Notice({
  tone = "info",
  title,
  children
}: {
  tone?: "info" | "warning" | "critical" | "success" | "neutral";
  title: string;
  children?: ReactNode;
}) {
  const icons = {
    info: Info,
    warning: TriangleAlert,
    critical: ShieldAlert,
    success: CheckCircle2,
    neutral: CircleAlert
  };
  const Icon = icons[tone];
  return (
    <div className={`notice notice--${tone}`} role={tone === "critical" ? "alert" : "status"}>
      <Icon aria-hidden="true" />
      <div>
        <strong>{title}</strong>
        {children ? <div className="notice__body">{children}</div> : null}
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  compact = false
}: {
  title: string;
  description: string;
  action?: ReactNode;
  compact?: boolean;
}) {
  return (
    <div className={`empty-state${compact ? " empty-state--compact" : ""}`}>
      <FileQuestion aria-hidden="true" />
      <h3>{title}</h3>
      <p>{description}</p>
      {action ? <div className="empty-state__action">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  status,
  message,
  correlationId
}: {
  status: number;
  message: string;
  correlationId?: string;
}) {
  const permission = status === 401 || status === 403;
  const Icon = permission ? LockKeyhole : AlertCircle;
  return (
    <div className="error-state" role="alert">
      <Icon aria-hidden="true" />
      <div>
        <h2>{permission ? "Access is restricted" : "Intelligence is unavailable"}</h2>
        <p>{message}</p>
        {correlationId ? (
          <p className="correlation-id">
            Reference: <code>{correlationId}</code>
          </p>
        ) : null}
        {!permission ? (
          <Link className="button button--secondary" href="">
            <RefreshCw aria-hidden="true" />
            Retry
          </Link>
        ) : status === 401 ? (
          <Link className="button" href="/login">
            Sign in
          </Link>
        ) : null}
      </div>
    </div>
  );
}

export function ResourceBoundary<T>({
  result,
  children
}: {
  result: ApiResult<T>;
  children: (data: T) => ReactNode;
}) {
  if (!result.ok) {
    return (
      <ErrorState
        status={result.error.status}
        message={result.error.message}
        correlationId={result.error.correlationId}
      />
    );
  }
  return <>{children(result.data)}</>;
}

export function TableFrame({
  label,
  children,
  footer
}: {
  label: string;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="table-frame">
      <p className="table-scroll-hint" aria-hidden="true">
        Swipe horizontally to view more columns
      </p>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={label}>
        {children}
      </div>
      {footer ? <div className="table-footer">{footer}</div> : null}
    </div>
  );
}

export function Thumbnail({
  src,
  title,
  className = ""
}: {
  src?: string | null;
  title: string;
  className?: string;
}) {
  if (!src) {
    return (
      <span className={`thumbnail thumbnail--empty ${className}`.trim()} aria-hidden="true">
        <VideoGlyph />
      </span>
    );
  }
  return (
    // The adjacent linked title is the accessible name; empty alt avoids duplicate speech.
    <img
      className={`thumbnail ${className}`.trim()}
      src={src}
      alt=""
      loading="lazy"
      width={112}
      height={63}
      referrerPolicy="no-referrer"
      data-source-title={title}
    />
  );
}

function VideoGlyph() {
  return (
    <svg viewBox="0 0 32 20" focusable="false" aria-hidden="true">
      <rect x="1" y="1" width="30" height="18" rx="2" />
      <path d="m13 6 7 4-7 4Z" />
    </svg>
  );
}

export function DefinitionList({
  items
}: {
  items: Array<{ label: string; value: ReactNode }>;
}) {
  return (
    <dl className="definition-list">
      {items.map((item) => (
        <div key={item.label}>
          <dt>{item.label}</dt>
          <dd>{item.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Deadline({ value }: { value?: string | null }) {
  return (
    <span className="deadline">
      <CalendarClock aria-hidden="true" />
      {value ? <Timestamp value={value} /> : "No deadline"}
    </span>
  );
}

export function UpdatedAt({ value }: { value?: string | null }) {
  return (
    <span className="updated-at">
      <Clock3 aria-hidden="true" />
      {value ? (
        <>
          Updated <Timestamp value={value} />
        </>
      ) : (
        "Update time unknown"
      )}
    </span>
  );
}
