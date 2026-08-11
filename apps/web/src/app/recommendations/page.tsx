import type { Metadata } from "next";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, AppSettings, Recommendation } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { RecommendationList } from "@/components/data-views";
import {
  AssignmentForm,
  MutationForm,
  PublishedVideoLinkForm,
  RecommendationLabForm
} from "@/components/forms";
import { FilterBar, Pagination } from "@/components/filters";
import {
  DataScope,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section
} from "@/components/ui";
import {
  generateRecommendation,
  linkRecommendationVideo,
  mutateRecommendation
} from "@/app/_mutations";

export const metadata: Metadata = { title: "Recommendations" };

const allowedQuery = [
  "q",
  "status",
  "priority",
  "topic",
  "owner",
  "workflow",
  "cursor"
] as const;

export default async function RecommendationsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const settingsResult = await apiGet<AppSettings>("/settings");
  if (!settingsResult.ok || !youtubeDerivedAnalyticsApproved(settingsResult.data)) {
    return (
      <>
        <PageHeader eyebrow="Policy-controlled analytics" title="Recommendation lab" />
        <Notice tone="neutral" title="Unavailable before external YouTube approval">
          Derived recommendations remain disabled.
        </Notice>
      </>
    );
  }
  const query = queryFromSearchParams(params, allowedQuery);
  const mutation = getSearchValue(params, "mutation");
  const result = await apiGet<ApiCollection<Recommendation> | Recommendation[]>(
    "/recommendations",
    query
  );

  return (
    <>
      <PageHeader
        eyebrow="Editorial decision support"
        title="Recommendation lab"
        description="Turn structured evidence and editor-verified facts into reviewable title, thumbnail, timing, and format directions."
        meta={<DataScope scope="derived" />}
      />
      <Notice tone="neutral" title="Editorial judgment remains authoritative">
        Suggested language must stay within the verified facts entered below. Estimated outcomes are ranges, not promises.
      </Notice>
      {mutation === "recommendation-generated" ? (
        <Notice tone="success" title="Evidence-based directions generated">
          The new recommendation is in the review queue below.
        </Notice>
      ) : null}
      <Section
        title="Build a direction"
        description="The service compares relevant winners, losers, saturation, timing, and owned-channel history before producing editorial options."
      >
        <RecommendationLabForm action={generateRecommendation} />
      </Section>
      <Section
        title="Review queue"
        description="Every recommendation retains its evidence, owner, decision history, limitations, and eventual outcome."
      >
        <FilterBar
          action="/recommendations"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search recommendation or topic",
            label: "Search recommendations"
          }}
          selects={[
            {
              name: "status",
              label: "Status",
              value: getSearchValue(params, "status"),
              options: [
                { value: "recommended", label: "Recommended" },
                { value: "accepted", label: "Accepted" },
                { value: "in_production", label: "In production" },
                { value: "published", label: "Published" },
                { value: "measuring", label: "Measuring" },
                { value: "completed", label: "Completed" },
                { value: "rejected", label: "Rejected" },
                { value: "expired", label: "Expired" }
              ]
            },
            {
              name: "priority",
              label: "Priority",
              value: getSearchValue(params, "priority"),
              options: [
                { value: "high", label: "High" },
                { value: "standard", label: "Standard" },
                { value: "low", label: "Low" }
              ]
            },
            {
              name: "workflow",
              label: "Workflow",
              value: getSearchValue(params, "workflow"),
              options: [
                { value: "active", label: "Active board" },
                { value: "closed", label: "Closed" },
                { value: "assigned", label: "Assigned" },
                { value: "unassigned", label: "Unassigned" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={result}>
          {(payload) => {
            const collection = collectionFromPayload(payload);
            return (
              <>
                <RecommendationList
                  recommendations={collection.items}
                  actions={(recommendation) => (
                    <div className="recommendation-actions">
                      {recommendation.status === "recommended" ? (
                        <>
                          <MutationForm
                            action={mutateRecommendation}
                            fields={{ id: String(recommendation.id), action: "accept" }}
                            label="Accept"
                            icon="check"
                          />
                          <MutationForm
                            action={mutateRecommendation}
                            fields={{ id: String(recommendation.id), action: "reject" }}
                            label="Reject"
                            tone="danger"
                            icon="reject"
                          />
                        </>
                      ) : null}
                      <AssignmentForm
                        action={mutateRecommendation}
                        recommendationId={String(recommendation.id)}
                        currentAssignee={recommendation.assigned_user}
                      />
                      {["accepted", "in_production"].includes(recommendation.status ?? "") &&
                      !recommendation.linked_video_id ? (
                        <PublishedVideoLinkForm
                          action={linkRecommendationVideo}
                          recommendationId={String(recommendation.id)}
                        />
                      ) : null}
                    </div>
                  )}
                />
                <Pagination
                  pathname="/recommendations"
                  nextCursor={collection.next_cursor}
                  previousCursor={collection.previous_cursor}
                  params={query}
                />
              </>
            );
          }}
        </ResourceBoundary>
      </Section>
    </>
  );
}
