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
import {
  DefinitionList,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";
import { apiGet, collectionFromPayload } from "@/lib/api";
import { canManageProgramRegistry } from "@/lib/program-permissions";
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
  const canManageRegistry =
    settingsResult.ok &&
    canManageProgramRegistry(settingsResult.data.user_role);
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
        title={canManageRegistry ? "Edit program" : "Program details"}
        description={
          canManageRegistry
            ? "Update the manually approved identity and effective-dated schedules without changing historical YouTube observations."
            : "Review the manually maintained registry record. Administrator access is required to change it."
        }
        actions={
          <Link className="button button--secondary" href="/programs">
            <ArrowLeft aria-hidden="true" /> Back to registry
          </Link>
        }
      />
      <Section
        title="Registry entry"
        description={
          canManageRegistry
            ? "Maintain the approved program identity and schedule manually. Schedule periods on the same broadcast day cannot overlap."
            : "This record is manual newsroom configuration, not an automatic YouTube classification."
        }
      >
        <ResourceBoundary result={programResult}>
          {(program) => canManageRegistry ? (
            <ResourceBoundary result={channelResult}>
              {(payload) => (
                <ProgramForm
                  action={saveProgram}
                  channels={collectionFromPayload(payload).items}
                  program={program}
                />
              )}
            </ResourceBoundary>
          ) : (
            <DefinitionList
              items={[
                { label: "Program", value: program.canonical_name },
                { label: "Channel", value: program.channel_name },
                { label: "Typical full-episode duration", value:
                  program.typical_duration_min_minutes != null || program.typical_duration_max_minutes != null
                    ? `${program.typical_duration_min_minutes ?? "Unspecified"} to ${program.typical_duration_max_minutes ?? "unspecified"} minutes`
                    : "Not configured" },
                {
                  label: "State",
                  value: <StateTag state={program.is_active ? "active" : "inactive"} />
                },
                {
                  label: "Aliases",
                  value: program.aliases.length
                    ? program.aliases.map((alias) => alias.alias).join(", ")
                    : "None recorded"
                },
                {
                  label: "Hosts",
                  value: program.hosts.length
                    ? program.hosts.map((host) => host.name).join(", ")
                    : "None recorded"
                },
                {
                  label: "Schedules",
                  value: program.schedules.length
                    ? program.schedules
                        .map(
                          (schedule) =>
                            `${schedule.broadcast_time.slice(0, 5)} ${schedule.timezone}`
                        )
                        .join(", ")
                    : "None recorded"
                },
                {
                  label: "Updated",
                  value: <Timestamp value={program.updated_at} />
                }
              ]}
            />
          )}
        </ResourceBoundary>
      </Section>
      {!derivedEnabled ? (
        <Notice tone="neutral" title="Automated program intelligence is locked">
          The manual Program Registry remains available. Automatic matching, clip/full
          classification, and their rules remain unavailable until the external
          YouTube-derived analytics approval gate is satisfied.
        </Notice>
      ) : null}
      {derivedEnabled ? <Section
        title="Approved deterministic match rules"
        description={
          canManageRegistry
            ? "These channel-scoped rules run after official playlist membership and exact aliases. Adding or removing a rule re-evaluates affected videos without overriding manual corrections."
            : "Approved automatic rules are visible here in read-only form. An administrator manages them."
        }
      >
        {canManageRegistry ? (
          <ProgramMatchRuleForm action={addProgramMatchRule} programId={id} />
        ) : null}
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
                  {canManageRegistry ? (
                    <MutationForm
                      action={deleteProgramMatchRule}
                      fields={{ program_id: id, rule_id: rule.id }}
                      label="Remove rule"
                      tone="danger"
                      confirmMessage="Remove this approved match rule and re-evaluate affected videos?"
                    />
                  ) : null}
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
            {canManageRegistry
              ? "The registry entry is still editable, but its match rules could not be loaded."
              : "The manual registry record remains available, but its approved match rules could not be loaded."}
          </Notice>
        )}
      </Section> : null}
      {derivedEnabled ? <Section
        title="Approved clip and full-program rules"
        description={
          canManageRegistry
            ? "Only approved playlist or title rules auto-classify uploads. Alias shape, upload timing, and duration remain supporting evidence and cannot classify a video by themselves."
            : "Approved classification rules are visible here in read-only form. An administrator manages them."
        }
      >
        {canManageRegistry ? (
          <UploadClassificationRuleForm
            action={addUploadClassificationRule}
            programId={id}
          />
        ) : null}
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
                  {canManageRegistry ? (
                    <MutationForm
                      action={deleteUploadClassificationRule}
                      fields={{ program_id: id, rule_id: rule.id }}
                      label="Remove rule"
                      tone="danger"
                      confirmMessage="Remove this approved classification rule and re-evaluate affected videos?"
                    />
                  ) : null}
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
            {canManageRegistry
              ? "Registry identity is still editable, but classification rules could not be loaded."
              : "The manual registry record remains available, but its approved classification rules could not be loaded."}
          </Notice>
        )}
      </Section> : null}
    </>
  );
}
