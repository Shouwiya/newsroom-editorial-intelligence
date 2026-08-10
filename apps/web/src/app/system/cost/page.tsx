import type { Metadata } from "next";
import { apiGet } from "@/lib/api";
import type { AuthenticatedUser, CostSummary, QuotaStatus } from "@/lib/types";
import { formatCompactNumber, formatCurrency, formatPercent } from "@/lib/format";
import {
  EmptyState,
  ErrorState,
  MetricReadout,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  TableFrame,
  Timestamp
} from "@/components/ui";

export const metadata: Metadata = { title: "Cost control" };

export default async function CostControlPage() {
  const userResult = await apiGet<AuthenticatedUser>("/auth/me");
  if (!userResult.ok || userResult.data.role !== "platform_admin") {
    return (
      <>
        <PageHeader
          eyebrow="Restricted platform evidence"
          title="Cost control"
          description="Provider quota and vendor operating-cost evidence is available only to the platform owner."
        />
        <Notice tone="neutral" title="Platform-owner access required">
          Organization administrators can review availability and collection freshness in
          System health without access to vendor costs or global budgets.
        </Notice>
      </>
    );
  }

  const [costResult, quotaResult] = await Promise.all([
    apiGet<CostSummary>("/system/costs"),
    apiGet<QuotaStatus>("/system/quota")
  ]);
  return (
    <>
      <PageHeader
        eyebrow="Operating budget"
        title="Cost control"
        description="Quota, hosted-model, embedding, delivery, storage, report, and worker usage—without inventing costs the service cannot observe."
      />
      <Section title="Monthly estimate" description="Estimated spend is directional and retains its collection timestamp.">
        <ResourceBoundary result={costResult}>
          {(costs) => (
            <>
              <div className="metric-grid">
                <MetricReadout
                  metric={{
                    label: "Estimated month",
                    value: formatCurrency(costs.estimated_monthly_total, costs.currency ?? "USD"),
                    provenance: {
                      source: "Platform cost ledger",
                      observation_window: costs.period ?? "Current month",
                      last_updated: costs.generated_at,
                      definition: "Observed usage plus the configured projection method.",
                      limitation: "Provider invoices remain authoritative."
                    }
                  }}
                />
                <MetricReadout
                  metric={{
                    label: "Monthly budget",
                    value: formatCurrency(costs.monthly_budget, costs.currency ?? "USD"),
                    provenance: {
                      source: "Manual administrative configuration",
                      observation_window: costs.period ?? "Current month",
                      last_updated: costs.generated_at,
                      definition: "Configured operating-cost alert threshold."
                    }
                  }}
                />
              </div>
              <CostTable costs={costs} />
            </>
          )}
        </ResourceBoundary>
      </Section>

      <Section title="Official API quota" description="Quota units are an operational budget, not a currency charge.">
        {quotaResult.ok ? (
          <div className="definition-cards">
            <div><span>Status</span><StateTag state={quotaResult.data.status} /></div>
            <div><span>Used</span><strong>{formatCompactNumber(quotaResult.data.used)}</strong></div>
            <div><span>Remaining</span><strong>{formatCompactNumber(quotaResult.data.remaining)}</strong></div>
            <div><span>Reset</span><strong><Timestamp value={quotaResult.data.reset_at} /></strong></div>
          </div>
        ) : (
          <ErrorState
            status={quotaResult.error.status}
            message={quotaResult.error.message}
            correlationId={quotaResult.error.correlationId}
          />
        )}
      </Section>

      <Notice tone="neutral" title="Cost-control policy">
        Deterministic analysis runs before any language-model call; summaries are cached by evidence hash; hosted calls should never run for every video snapshot.
      </Notice>
    </>
  );
}

function CostTable({ costs }: { costs: CostSummary }) {
  if (!costs.items?.length) {
    return (
      <EmptyState
        compact
        title="No itemized usage is available"
        description="Configure provider ledgers before treating the monthly estimate as complete."
      />
    );
  }
  return (
    <TableFrame label="Operating cost by category">
      <table className="data-table">
        <thead>
          <tr>
            <th scope="col">Category</th>
            <th scope="col">Usage</th>
            <th scope="col">Estimated cost</th>
            <th scope="col">Budget</th>
            <th scope="col">Budget used</th>
            <th scope="col">State</th>
          </tr>
        </thead>
        <tbody>
          {costs.items.map((item) => (
            <tr key={item.category}>
              <th scope="row">{item.category}</th>
              <td>{formatCompactNumber(item.current_usage)} {item.unit ?? ""}</td>
              <td>{formatCurrency(item.estimated_cost, costs.currency ?? "USD")}</td>
              <td>{formatCurrency(item.budget, costs.currency ?? "USD")}</td>
              <td>
                {item.budget && item.estimated_cost !== null && item.estimated_cost !== undefined
                  ? formatPercent(item.estimated_cost / item.budget)
                  : "—"}
              </td>
              <td><StateTag state={item.status} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </TableFrame>
  );
}
