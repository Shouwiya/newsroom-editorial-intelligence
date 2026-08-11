import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import {
  addProgramMatchRule,
  addUploadClassificationRule,
  deleteProgramMatchRule,
  deleteUploadClassificationRule,
  saveProgram
} from "@/app/_mutations";
import {
  MutationForm,
  ProgramMatchRuleForm,
  UploadClassificationRuleForm
} from "@/components/forms";
import { ProgramForm } from "@/components/program-form";
import { Notice, PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  Program,
  ProgramMatchRule,
  UploadClassificationRule
} from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";

export const metadata: Metadata = { title: "Edit Program" };

export default async function EditProgramPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const settingsResult = await apiGet<AppSettings>("/settings");
  const derivedEnabled =
    settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);
  const [programResult, channelResult, matchRulesResult, classificationRulesResult] = await Promise.all([
    apiGet<Program>(`/programs/${encodeURIComponent(id)}`),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      limit: 200
    }),
    derivedEnabled ? apiGet<ProgramMatchRule[]>(
      `/programs/${encodeURIComponent(id)}/match-rules`
    ) : Promise.resolve({ ok: true as const, data: [] }),
    derivedEnabled ? apiGet<UploadClassificationRule[]>(
      `/programs/${encodeURIComponent(id)}/upload-classification-rules`
    ) : Promise.resolve({ ok: true as const, data: [] })
  ]);

  return (
    <>
      <PageHeader
        eyebrow="Program Registry"
        title="Edit program"
        description="Update approved identity and effective-dated schedules without changing historical YouTube observations."
        actions={
          <Link className="button button--secondary" href="/programs">
            <ArrowLeft aria-hidden="true" /> Back to registry
          </Link>
        }
      />
      {derivedEnabled ? <Section
        title="Registry entry"
        description="Schedule periods on the same broadcast day cannot overlap. Preserve the prior period and add a new effective range when a slot changes."
      >
        <ResourceBoundary result={programResult}>
          {(program) => (
            <ResourceBoundary result={channelResult}>
              {(payload) => (
                <ProgramForm
                  action={saveProgram}
                  channels={collectionFromPayload(payload).items}
                  program={program}
                />
              )}
            </ResourceBoundary>
          )}
        </ResourceBoundary>
      </Section> : null}
      {derivedEnabled ? <Section
        title="Approved deterministic match rules"
        description="These channel-scoped rules run after official playlist membership and exact aliases. Adding or removing a rule re-evaluates affected videos without overriding manual corrections."
      >
        <ProgramMatchRuleForm action={addProgramMatchRule} programId={id} />
        {matchRulesResult.ok ? (
          matchRulesResult.data.length ? (
            <div className="managed-channel-list program-match-rule-list">
              {matchRulesResult.data.map((rule) => (
                <article key={rule.id}>
                  <div>
                    <strong>{rule.pattern}</strong>
                    <p className="muted">
                      {rule.rule_type === "regex"
                        ? "Approved regular expression"
                        : "Approved contains phrase"}
                    </p>
                  </div>
                  <MutationForm
                    action={deleteProgramMatchRule}
                    fields={{ program_id: id, rule_id: rule.id }}
                    label="Remove rule"
                    tone="danger"
                    confirmMessage="Remove this approved match rule and re-evaluate affected videos?"
                  />
                </article>
              ))}
            </div>
          ) : (
            <Notice tone="neutral" title="No approved rules">
              Exact approved aliases remain available without any extra rule.
            </Notice>
          )
        ) : (
          <Notice tone="warning" title="Match rules unavailable">
            The registry entry is still editable, but its match rules could not be loaded.
          </Notice>
        )}
      </Section> : null}
      <Section
        title="Approved clip and full-program rules"
        description="Only approved playlist or title rules auto-classify uploads. Alias shape, upload timing, and duration remain supporting evidence and cannot classify a video by themselves."
      >
        <UploadClassificationRuleForm
          action={addUploadClassificationRule}
          programId={id}
        />
        {classificationRulesResult.ok ? (
          classificationRulesResult.data.length ? (
            <div className="managed-channel-list program-match-rule-list">
              {classificationRulesResult.data.map((rule) => (
                <article key={rule.id}>
                  <div>
                    <strong>{rule.pattern}</strong>
                    <p className="muted">
                      {rule.classification === "full_program"
                        ? "Full program"
                        : rule.classification === "clip"
                          ? "Clip / chunk"
                          : "Excluded"}
                      {" / "}{rule.evidence_type.replaceAll("_", " ")}
                    </p>
                  </div>
                  <MutationForm
                    action={deleteUploadClassificationRule}
                    fields={{ program_id: id, rule_id: rule.id }}
                    label="Remove rule"
                    tone="danger"
                    confirmMessage="Remove this approved classification rule and re-evaluate affected videos?"
                  />
                </article>
              ))}
            </div>
          ) : (
            <Notice tone="neutral" title="No approved classification rules">
              Videos remain unknown until approved evidence or a manual correction exists.
            </Notice>
          )
        ) : (
          <Notice tone="warning" title="Classification rules unavailable">
            Registry identity is still editable, but classification rules could not be loaded.
          </Notice>
        )}
      </Section>
    </>
  );
}
