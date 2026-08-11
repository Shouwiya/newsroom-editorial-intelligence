import type { Metadata } from "next";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, AppSettings, Recommendation } from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";
import { RecommendationList } from "@/components/data-views";
import { AssignmentForm, PublishedVideoLinkForm } from "@/components/forms";
import { DataScope, Notice, PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { linkRecommendationVideo, mutateRecommendation } from "@/app/_mutations";

export const metadata: Metadata = { title: "Editorial action board" };

const stages = [
  ["recommended", "Recommended"],
  ["accepted", "Accepted"],
  ["in_production", "In production"],
  ["published", "Published"],
  ["measuring", "Measuring"],
  ["completed", "Completed"]
] as const;

export default async function ActionBoardPage() {
  const settingsResult = await apiGet<AppSettings>("/settings");
  if (!settingsResult.ok || !youtubeDerivedAnalyticsApproved(settingsResult.data)) {
    return (
      <>
        <PageHeader eyebrow="Policy-controlled analytics" title="Editorial action board" />
        <Notice tone="neutral" title="Unavailable before external YouTube approval">
          Recommendation-derived actions remain disabled.
        </Notice>
      </>
    );
  }
  const result = await apiGet<ApiCollection<Recommendation> | Recommendation[]>(
    "/recommendations",
    { workflow: "active", limit: 200 }
  );
  return (
    <>
      <PageHeader
        eyebrow="Decision accountability"
        title="Editorial action board"
        description="Move recommendations from evidence to ownership, production, publication, measurement, and learning."
        meta={<DataScope scope="manual" />}
      />
      <ResourceBoundary result={result}>
        {(payload) => {
          const recommendations = collectionFromPayload(payload).items;
          return (
            <div className="action-board" aria-label="Editorial recommendation workflow">
              {stages.map(([status, label]) => {
                const items = recommendations.filter((item) => item.status === status);
                return (
                  <Section
                    className="board-column"
                    key={status}
                    title={label}
                    description={`${items.length} ${items.length === 1 ? "item" : "items"}`}
                  >
                    <RecommendationList
                      recommendations={items}
                      actions={(recommendation) => (
                        <div className="recommendation-actions">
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
                  </Section>
                );
              })}
            </div>
          );
        }}
      </ResourceBoundary>
    </>
  );
}
