import type { Metadata } from "next";
import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { saveProgram } from "@/app/_mutations";
import { ProgramForm } from "@/components/program-form";
import { PageHeader, ResourceBoundary, Section } from "@/components/ui";
import { apiGet, collectionFromPayload } from "@/lib/api";
import type { ApiCollection, ChannelSummary, Program } from "@/lib/types";

export const metadata: Metadata = { title: "Edit Program" };

export default async function EditProgramPage({
  params
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const [programResult, channelResult] = await Promise.all([
    apiGet<Program>(`/programs/${encodeURIComponent(id)}`),
    apiGet<ApiCollection<ChannelSummary> | ChannelSummary[]>("/channels", {
      limit: 200
    })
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
      <Section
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
      </Section>
    </>
  );
}
