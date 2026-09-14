import Link from "next/link";
import { apiGet } from "@/lib/api";
import type { VideoObservations } from "@/lib/video-observations";
import { PageHeader, ResourceBoundary, Section, TableFrame, Timestamp } from "@/components/ui";
import { ObservationRecheck } from "@/components/observation-recheck";

export const metadata = { title: "Video check history" };

export default async function ObservationsPage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = await searchParams;
  const channel = typeof query.channel_id === "string" ? query.channel_id : "";
  const q = typeof query.q === "string" ? query.q : "";
  const page = Math.max(1, Math.min(100000, Math.floor(Number(query.page)) || 1));
  const result = await apiGet<VideoObservations>("/system/video-observations", { channel_id: channel, q, page });
  const href = (next: number) => `/system/observations?${new URLSearchParams({ channel_id: channel, q, page: String(next) })}`;
  return <>
    <PageHeader title="Video check history" eyebrow="Stored collection evidence" description="See what was actually observed, what changed, and which videos are due for another check." />
    <nav className="observation-controls" aria-label="Collection views"><Link href="/system/health">Collection Health</Link><Link href="/system/observations" aria-current="page">Video check history</Link></nav>
    <ResourceBoundary result={result}>{(data) => <>
      <Section title="Observation ledger" description={`Ordinary videos age out after ${data.policy.active_hours} hours, not because their views stop growing. Stored public history is retained for up to ${data.policy.retention_days} days.`}>
        <p>Successful stored checks only—not a log of every API attempt. “Unchanged” means the last two valid stored view counts match. A due time is eligibility, not a guaranteed collection time. Failures and quota delays are in Collection Health.</p>
        <form key={`${channel}:${q}`} className="observation-controls" method="get"><label>Channel<select name="channel_id" defaultValue={channel}><option value="">All channels</option>{data.channels.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label><label>Search videos<input name="q" defaultValue={q} maxLength={200} /></label><button className="button" type="submit">Apply</button><Link href="/system/observations">Clear filters</Link></form>
        <p>{data.total.toLocaleString()} videos · Status as of <Timestamp value={data.observed_at} /></p>
        <TableFrame label="Video observation ledger"><table className="data-table"><thead><tr><th>Video / channel</th><th>Published</th><th>Last stored check</th><th>Views</th><th>Last two checks</th><th>Collection state</th><th>Eligible again</th></tr></thead><tbody>{data.items.map((item) => <tr key={item.id}><td><Link href={`/videos/${item.id}`}>{item.title}</Link><br /><small>{item.channel}</small></td><td><Timestamp value={item.published_at} /></td><td>{item.last_observed_at ? <Timestamp value={item.last_observed_at} /> : "No stored check"}</td><td>{item.views?.toLocaleString() ?? "Unavailable"}</td><td>{item.view_change === null ? "No comparison" : item.view_change === 0 ? "Unchanged" : `${item.view_change > 0 ? "+" : ""}${item.view_change.toLocaleString()} views`}</td><td>{item.status}</td><td>{item.next_due_at ? <Timestamp value={item.next_due_at} /> : "—"}</td></tr>)}{!data.items.length && <tr><td colSpan={7}>No videos match this scope. Try All channels or clear the search.</td></tr>}</tbody></table></TableFrame>
        <nav className="observation-controls" aria-label="Ledger pages">{page > 1 && <Link href={href(page - 1)}>Previous</Link>}<span>Page {page}</span>{page * data.page_size < data.total && <Link href={href(page + 1)}>Next</Link>}</nav>
      </Section>
      <ObservationRecheck channels={data.channels} permitted={data.can_refresh} cooldown={data.policy.manual_cooldown_minutes} />
    </>}</ResourceBoundary>
  </>;
}
