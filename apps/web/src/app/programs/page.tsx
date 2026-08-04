import type { Metadata } from "next";
import { FileInput, Pencil, Plus } from "lucide-react";
import Link from "next/link";
import {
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
import type { ApiCollection, ChannelSummary, Program } from "@/lib/types";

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
  const [programResult, channelResult] = await Promise.all([
    apiGet<ApiCollection<Program>>("/programs", query),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      limit: 200
    })
  ]);
  const channels = channelResult.ok
    ? collectionFromPayload(channelResult.data).items
    : [];

  return (
    <>
      <PageHeader
        eyebrow="Newsroom configuration"
        title="Program Registry"
        description="Maintain approved multilingual names, hosts, slots, upload windows, and effective-dated schedule history for configured channels."
        actions={
          <ActionLink href="#new-program">
            <Plus aria-hidden="true" />
            Add program
          </ActionLink>
        }
      />
      <Section
        title="Registered programs"
        description="Registry data is editable evidence for later deterministic matching; it does not change collected YouTube records by itself."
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
        <Notice tone="neutral" title="Safe initial-data import">
          <FileInput aria-hidden="true" /> The import adds the supplied 7 PM, 8 PM,
          and 10 PM groups only where a matching channel is already configured. It
          never creates channels and is safe to repeat.
        </Notice>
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
                  Add a program below, import the known groups, or clear the current
                  filters.
                </Notice>
              );
            }
            return (
              <div className="program-card-grid" aria-label="Program Registry entries">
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
                        <Pencil aria-hidden="true" /> Edit
                      </Link>
                      <MutationForm
                        action={setProgramActive}
                        fields={{
                          program_id: program.id,
                          is_active: String(!program.is_active)
                        }}
                        label={program.is_active ? "Deactivate" : "Activate"}
                        tone="quiet"
                      />
                    </div>
                  </article>
                ))}
              </div>
            );
          }}
        </ResourceBoundary>
      </Section>
      <Section
        title="Add program"
        description="The canonical name is also stored as an approved exact alias. Additional aliases remain separate structured records."
        className="program-create-section"
      >
        <div id="new-program" />
        {channelResult.ok ? (
          channels.length ? (
            <ProgramForm action={saveProgram} channels={channels} />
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
      </Section>
    </>
  );
}
