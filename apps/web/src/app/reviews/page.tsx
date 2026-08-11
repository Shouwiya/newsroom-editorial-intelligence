import type { Metadata } from "next";
import Link from "next/link";
import { decideReviewItem, syncReviewQueue } from "@/app/_mutations";
import { FilterBar } from "@/components/filters";
import { MutationForm, ReviewDecisionForm } from "@/components/forms";
import {
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";
import { apiGet, collectionFromPayload } from "@/lib/api";
import {
  formatPercent,
  getSearchValue,
  queryFromSearchParams,
  sentenceCase
} from "@/lib/format";
import type { ApiCollection, AppSettings, AuthenticatedUser, ReviewItem } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";

export const metadata: Metadata = { title: "Review Queue" };

const allowedQuery = ["status", "item_type"] as const;

const itemTypes = [
  "unresolved_program_match",
  "ambiguous_live_event",
  "proposed_alias",
  "possible_program_name",
  "possible_host_change",
  "possible_slot_change",
  "outside_upload_window",
  "duplicate_full_program_candidate",
  "uncertain_upload_classification"
];

export default async function ReviewsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const settingsResult = await apiGet<AppSettings>("/settings");
  const derivedEnabled =
    settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);
  if (!derivedEnabled) {
    return (
      <>
        <PageHeader
          eyebrow="Editorial governance"
          title="Review Queue"
          description="Automated classification review is disabled before external approval."
        />
        <Notice tone="neutral" title="No automated inference is available">
          Program candidates, event typing, program matching, and clip/full suggestions are
          not generated or exposed in the pre-approval state.
        </Notice>
      </>
    );
  }
  const status = getSearchValue(params, "status") || "pending";
  const query = {
    ...queryFromSearchParams(params, allowedQuery),
    status
  };
  const [reviewResult, userResult] = await Promise.all([
    apiGet<ApiCollection<ReviewItem>>("/review-items", query),
    apiGet<AuthenticatedUser>("/auth/me")
  ]);
  const canSync =
    userResult.ok &&
    ["editor", "administrator", "platform_admin"].includes(userResult.data.role);
  const canDecide =
    userResult.ok && ["administrator", "platform_admin"].includes(userResult.data.role);

  return (
    <>
      <PageHeader
        eyebrow="Editorial governance"
        title="Review Queue"
        description="Review deterministic exceptions and newsroom proposals without allowing suggestions to silently change canonical registry data."
        actions={
          canSync ? (
            <MutationForm
              action={syncReviewQueue}
              fields={{}}
              label="Sync stored evidence"
              icon="send"
            />
          ) : undefined
        }
      />
      <Notice tone="neutral" title="Approval records a decision, not a registry mutation">
        Approved aliases, names, hosts, or slots must still be entered through the Program
        Registry. Queue synchronization uses stored database evidence and consumes zero
        YouTube API quota.
      </Notice>
      <Section
        title="Items requiring review"
        description="Pending is the default view. Closed and deferred decisions remain auditable."
      >
        <FilterBar
          action="/reviews"
          selects={[
            {
              name: "status",
              label: "Status",
              value: status,
              options: [
                { value: "pending", label: "Pending" },
                { value: "deferred", label: "Deferred" },
                { value: "approved", label: "Approved" },
                { value: "rejected", label: "Rejected" },
                { value: "resolved", label: "Source resolved" },
                { value: "all", label: "All statuses" }
              ]
            },
            {
              name: "item_type",
              label: "Item type",
              value: getSearchValue(params, "item_type"),
              options: itemTypes.map((value) => ({
                value,
                label: sentenceCase(value)
              }))
            }
          ]}
        />
        <ResourceBoundary result={reviewResult}>
          {(payload) => {
            const items = collectionFromPayload(payload).items;
            if (!items.length) {
              return (
                <Notice tone="neutral" title="No review items match this view">
                  Sync stored evidence or select another status. No canonical data is changed
                  by an empty queue.
                </Notice>
              );
            }
            return (
              <div className="review-card-grid" aria-label="Administrative review items">
                {items.map((item) => (
                  <article className="review-card" key={item.id}>
                    <header>
                      <div>
                        <span className="eyebrow">{sentenceCase(item.item_type)}</span>
                        <h2>
                          {item.video_title ??
                            item.program_name ??
                            item.channel_name ??
                            "Editorial proposal"}
                        </h2>
                      </div>
                      <StateTag state={item.status} />
                    </header>
                    <p>{item.suggested_action}</p>
                    <dl className="review-card__facts">
                      <div><dt>Source</dt><dd>{sentenceCase(item.source)}</dd></div>
                      <div><dt>Confidence</dt><dd>{item.confidence == null ? "Not supplied" : formatPercent(item.confidence)}</dd></div>
                      <div><dt>Created</dt><dd><Timestamp value={item.created_at} /></dd></div>
                      <div><dt>History</dt><dd>{item.history.length} records</dd></div>
                    </dl>
                    <div className="review-card__links">
                      {item.video_id ? <Link href={`/videos/${item.video_id}`}>Open video</Link> : null}
                      {item.program_id ? <Link href={`/programs/${item.program_id}`}>Open program</Link> : null}
                    </div>
                    <details>
                      <summary>Evidence and proposal</summary>
                      <strong>Stored evidence</strong>
                      <pre>{JSON.stringify(item.evidence, null, 2)}</pre>
                      <strong>Proposed changes</strong>
                      <pre>{JSON.stringify(item.proposed_changes, null, 2)}</pre>
                    </details>
                    {item.reviewer_note ? (
                      <p className="muted">Reviewer note: {item.reviewer_note}</p>
                    ) : null}
                    {canDecide ? (
                      <ReviewDecisionForm
                        action={decideReviewItem}
                        itemId={item.id}
                        status={item.status}
                        proposedChanges={item.proposed_changes}
                      />
                    ) : null}
                  </article>
                ))}
              </div>
            );
          }}
        </ResourceBoundary>
      </Section>
    </>
  );
}
