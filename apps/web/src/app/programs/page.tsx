import type { Metadata } from "next";
import { FileInput, Pencil, Plus } from "lucide-react";
import Link from "next/link";
import {
  approveProgramCandidate,
  ignoreProgramCandidate,
  importKnownPrograms,
  saveProgram,
  setProgramActive
} from "@/app/_mutations";
import { FilterBar } from "@/components/filters";
import { MutationForm } from "@/components/forms";
import { ProgramForm } from "@/components/program-form";
import {
  ActionLink,
  Notice,
  PageHeader,
  ResourceBoundary,
  Section,
  StateTag,
  Timestamp
} from "@/components/ui";
import { apiGet, collectionFromPayload } from "@/lib/api";
import { getSearchValue, queryFromSearchParams } from "@/lib/format";
import { canManageProgramRegistry } from "@/lib/program-permissions";
import type {
  ApiCollection,
  AppSettings,
  ChannelSummary,
  Program,
  ProgramCandidate
} from "@/lib/types";
import { youtubeDerivedAnalyticsApproved } from "@/lib/youtube-policy";

export const metadata: Metadata = { title: "Program Registry" };

const allowedQuery = ["q", "channel_id", "slot", "active"] as const;

function scheduleLabel(program: Program) {
  const current = program.schedules.at(-1);
  if (!current) return "Schedule unavailable";
  const days = current.broadcast_days.map((day) => day.slice(0, 3)).join(", ");
  return `${current.broadcast_time.slice(0, 5)} · ${days} · ${current.timezone}`;
}

export default async function ProgramsPage({
  searchParams
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const query = queryFromSearchParams(params, allowedQuery);
  const settingsResult = await apiGet<AppSettings>("/settings");
  const derivedEnabled =
    settingsResult.ok && youtubeDerivedAnalyticsApproved(settingsResult.data);
  const canManageRegistry =
    settingsResult.ok &&
    canManageProgramRegistry(settingsResult.data.user_role);
  const [programResult, channelResult, candidateResult] = await Promise.all([
    apiGet<ApiCollection<Program>>("/programs", query),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      limit: 200
    }),
    derivedEnabled && canManageRegistry ? apiGet<
      ApiCollection<ProgramCandidate> & {
        window_days: number;
        minimum_occurrences: number;
      }
    >("/programs/candidates") : Promise.resolve({
      ok: true as const,
      data: { items: [], total: 0, window_days: 0, minimum_occurrences: 0 }
    })
  ]);
  const channels = channelResult.ok
    ? collectionFromPayload(channelResult.data).items
    : [];
  const candidates = candidateResult.ok ? candidateResult.data.items : [];
  const selectedCandidateId = getSearchValue(params, "candidate");
  const selectedCandidate = candidates.find(
    (candidate) => candidate.id === selectedCandidateId
  );

  return (
    <>
      <PageHeader
        eyebrow="Newsroom configuration"
        title="Program Registry"
        description={
          canManageRegistry
            ? "Configure each known show's channel, names, schedule, typical duration and playlist."
            : "Review the newsroom's manually maintained program identities and schedules."
        }
        actions={
          canManageRegistry ? (
            <ActionLink href="#new-program">
              <Plus aria-hidden="true" />
              Add program
            </ActionLink>
          ) : undefined
        }
      />
      {!canManageRegistry ? (
        <Notice tone="neutral" title="Read-only Program Registry access">
          You can inspect manual registry records. An organization administrator must
          create, edit, import, activate, or deactivate them.
        </Notice>
      ) : null}
      {canManageRegistry ? <Section
        title="Guided setup"
        description={
          derivedEnabled
            ? "Approve recurring names found in recent uploads, edit a suggestion first, or ignore it. Suggestions never create programs on their own."
            : "Add only the known program groups supplied by newsroom administrators. Automatic candidate discovery is disabled."
        }
        actions={
          <MutationForm
            action={importKnownPrograms}
            fields={{}}
            label="Import known groups"
            tone="secondary"
            icon="send"
          />
        }
      >
        <Notice tone="neutral" title="Known groups are safe to repeat">
          <FileInput aria-hidden="true" /> The import adds the supplied 7 PM, 8 PM,
          and 10 PM groups only for channels that are already configured.
        </Notice>
        <Notice tone="neutral" title="Reference workbook unchanged">
          Known groups are preset newsroom configuration, not an automatic workbook
          importer. Confirm current schedules and alternative names before relying on them.
        </Notice>
        {derivedEnabled && candidateResult.ok ? (
          candidates.length ? (
            <div className="program-candidate-grid" aria-label="Recurring program candidates">
              {candidates.map((candidate) => (
                <article className="program-candidate-card" key={candidate.id}>
                  <header>
                    <div>
                      <p className="eyebrow">{candidate.channel_name}</p>
                      <h3>{candidate.likely_name}</h3>
                    </div>
                    <StateTag state="review" />
                  </header>
                  <p>
                    Repeated in {candidate.occurrence_count} uploads across{" "}
                    {candidate.distinct_days} day{candidate.distinct_days === 1 ? "" : "s"}.
                    {candidate.likely_slot
                      ? ` Likely slot ${candidate.likely_slot.slice(0, 5)} PKT.`
                      : " No reliable slot is available."}
                  </p>
                  <details>
                    <summary>View sample titles</summary>
                    <ul className="program-candidate-samples">
                      {candidate.sample_videos.map((sample) => (
                        <li key={sample.video_id}>
                          <a href={sample.source_url} target="_blank" rel="noreferrer">
                            {sample.title}
                          </a>
                        </li>
                      ))}
                    </ul>
                  </details>
                  <div className="program-card__actions">
                    <MutationForm
                      action={approveProgramCandidate}
                      fields={{ candidate_id: candidate.id }}
                      label="Approve"
                    />
                    <Link
                      className="button button--secondary"
                      href={`/programs?candidate=${encodeURIComponent(candidate.id)}#new-program`}
                    >
                      <Pencil aria-hidden="true" /> Edit
                    </Link>
                    <MutationForm
                      action={ignoreProgramCandidate}
                      fields={{ candidate_id: candidate.id }}
                      label="Ignore"
                      tone="quiet"
                    />
                  </div>
                </article>
              ))}
            </div>
          ) : (
            <Notice tone="neutral" title="No recurring candidates need a decision">
              Candidates appear only when the same title segment occurs in at least two
              recent uploads and is not already in the registry.
            </Notice>
          )
        ) : derivedEnabled ? (
          <Notice tone="warning" title="Candidate assistance unavailable">
            {!candidateResult.ok ? candidateResult.error.message : "Candidate assistance is unavailable."}
          </Notice>
        ) : null}
      </Section> : null}
      <Section
        title="Registered programs"
        description={
          derivedEnabled
            ? "Approved manual identities and current slots used by the externally authorized matching workflow."
            : "Manually maintained program identities and schedules. Automatic matching remains locked."
        }
      >
        <FilterBar
          action="/programs"
          search={{
            value: getSearchValue(params, "q"),
            placeholder: "Search programs, aliases, or hosts",
            label: "Search Program Registry"
          }}
          selects={[
            {
              name: "channel_id",
              label: "Channel",
              value: getSearchValue(params, "channel_id"),
              options: channels.map((channel) => ({
                value: String(channel.id),
                label: channel.name
              }))
            },
            {
              name: "slot",
              label: "Slot",
              value: getSearchValue(params, "slot"),
              options: [
                { value: "19:00", label: "7 PM" },
                { value: "20:00", label: "8 PM" },
                { value: "22:00", label: "10 PM" }
              ]
            },
            {
              name: "active",
              label: "State",
              value: getSearchValue(params, "active"),
              options: [
                { value: "true", label: "Active" },
                { value: "false", label: "Inactive" }
              ]
            }
          ]}
        />
        <ResourceBoundary result={programResult}>
          {(payload) => {
            const programs = collectionFromPayload(payload).items;
            if (programs.length === 0) {
              return (
                <Notice tone="neutral" title="No programs match this view">
                  {canManageRegistry
                    ? "Add a program below, import the known groups, or clear the current filters."
                    : "No manual registry records match the current filters."}
                </Notice>
              );
            }
            return (
              <div className="program-card-grid" aria-label="Program Registry entries" data-motion-stagger="cards">
                {programs.map((program) => (
                  <article className="program-card" key={program.id}>
                    <header>
                      <div>
                        <p className="eyebrow">{program.channel_name}</p>
                        <h3>{program.canonical_name}</h3>
                      </div>
                      <StateTag state={program.is_active ? "active" : "inactive"} />
                    </header>
                    <dl>
                      <div>
                        <dt>Latest schedule record</dt>
                        <dd>{scheduleLabel(program)}</dd>
                      </div>
                      <div>
                        <dt>Aliases</dt>
                        <dd>{Math.max(0, program.aliases.length - 1)} approved variants</dd>
                      </div>
                      <div>
                        <dt>Hosts</dt>
                        <dd>
                          {program.hosts.length
                            ? program.hosts.map((host) => host.name).join(", ")
                            : "Not recorded"}
                        </dd>
                      </div>
                      <div>
                        <dt>Updated</dt>
                        <dd><Timestamp value={program.updated_at} /></dd>
                      </div>
                    </dl>
                    <div className="program-card__actions">
                      <Link className="button button--secondary" href={`/programs/${program.id}`}>
                        {canManageRegistry ? <Pencil aria-hidden="true" /> : null}
                        {canManageRegistry ? "Edit" : "View details"}
                      </Link>
                      {canManageRegistry ? (
                        <MutationForm
                          action={setProgramActive}
                          fields={{
                            program_id: program.id,
                            is_active: String(!program.is_active)
                          }}
                          label={program.is_active ? "Deactivate" : "Activate"}
                          tone="quiet"
                        />
                      ) : null}
                    </div>
                  </article>
                ))}
              </div>
            );
          }}
        </ResourceBoundary>
      </Section>
      {canManageRegistry ? <Section
        title="Add program"
        description="Choose a channel and program name, then add the schedule and identification evidence you know. Unknown details can stay blank."
        className="program-create-section"
      >
        <div id="new-program" />
        {channelResult.ok ? (
          channels.length ? (
            <>
              {selectedCandidate ? (
                <Notice tone="neutral" title="Editing recurring candidate">
                  Review the suggested channel, name, and slot before approving it.
                </Notice>
              ) : null}
              <ProgramForm
                action={saveProgram}
                channels={channels}
                candidate={selectedCandidate}
              />
            </>
          ) : (
            <Notice tone="warning" title="Configure a channel first">
              Programs must belong to an existing monitored channel. No channel was
              added automatically.
            </Notice>
          )
        ) : (
          <Notice tone="warning" title="Configured channels unavailable">
            {channelResult.error.message}
          </Notice>
        )}
      </Section> : null}
    </>
  );
}
