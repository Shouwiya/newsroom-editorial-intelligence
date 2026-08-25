import type { Metadata } from "next";
import { apiGet } from "@/lib/api";
import type { AuthenticatedUser, InvitationPage, TeamMemberPage, UserRole } from "@/lib/types";
import { formatDateTime, sentenceCase } from "@/lib/format";
import { InviteMemberForm, MemberActions, RevokeInvitation } from "@/components/team-management";
import { OperationalStrip, PageHeader, Section } from "@/components/ui";

export const metadata: Metadata = { title: "Team" };
const rosterRoles = new Set(["executive", "administrator", "platform_admin"]);
const adminRoles = new Set(["administrator", "platform_admin"]);
const filterRoles: UserRole[] = ["viewer", "analyst", "editor", "executive", "administrator"];

export default async function TeamPage({ searchParams }: { searchParams?: Promise<Record<string, string | string[] | undefined>> }) {
  const params: Record<string, string | string[] | undefined> = await (searchParams ?? Promise.resolve({}));
  const me = await apiGet<AuthenticatedUser>("/auth/me");
  if (!me.ok) return <><PageHeader eyebrow="Organization" title="Team & access" description="Organization-scoped employee access." /><p className="empty-state">{me.error.message}</p></>;
  const canList = rosterRoles.has(me.data.role);
  const canManage = adminRoles.has(me.data.role);
  const search = typeof params.search === "string" ? params.search : "";
  const role = typeof params.role === "string" ? params.role : "";
  const status = typeof params.status === "string" ? params.status : "";
  const roster = canList ? await apiGet<TeamMemberPage>("/users", { search, role, status, limit: 200 }) : null;
  const invitations = canManage ? await apiGet<InvitationPage>("/invitations", { status: "pending", limit: 200 }) : null;
  const members = roster?.ok ? roster.data.items : [];
  const pending = invitations?.ok ? invitations.data.items : [];
  return <>
    <PageHeader eyebrow="Organization" title="Team & access" description="Manage newsroom employees inside the current organization boundary." actions={canManage ? <a className="button" href="#invite-member">+ Invite member</a> : null} />
    <OperationalStrip label="Team access" items={[
      { label: "Members", value: canList && roster?.ok ? roster.data.total : 1, note: canList ? "In this filtered organization roster" : "Your account" },
      { label: "Pending invitations", value: canManage && invitations?.ok ? invitations.data.total : "—", note: canManage ? "72-hour secure links" : "Administrator only" },
      { label: "Your role", value: sentenceCase(me.data.role), note: canManage ? "Member management enabled" : "Read-only access" },
      { label: "Workspace boundary", value: "This organization", note: "No tenant switching" }
    ]} />
    {canManage ? <section id="invite-member" aria-label="Invite member" data-motion-reveal="form"><InviteMemberForm /></section> : null}
    {canList ? <Section title="Members" description="Search and filter the current organization's employee roster.">
      <form className="filter-bar team-filters" method="get">
        <label className="search-field">Search team<input name="search" defaultValue={search} placeholder="Name or email" /></label>
        <label className="select-field">Role<select name="role" defaultValue={role}><option value="">All roles</option>{filterRoles.map((item) => <option key={item} value={item}>{sentenceCase(item)}</option>)}</select></label>
        <label className="select-field">Status<select name="status" defaultValue={status}><option value="">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
        <button className="button" type="submit">Apply</button>
      </form>
      {roster && !roster.ok ? <p className="form-status form-status--error">{roster.error.message}</p> : members.length ? <div className="table-scroll"><table className="data-table team-table"><thead><tr><th>Member</th><th>Role</th><th>Status</th><th>Last login</th>{canManage ? <th>Actions</th> : null}</tr></thead><tbody>{members.map((member) => <tr key={member.id}><td data-label="Member"><strong>{member.name}</strong><small>{member.email}</small></td><td data-label="Role">{sentenceCase(member.role)}</td><td data-label="Status"><span className={`status-pill ${member.is_active ? "status-pill--fresh" : "status-pill--stale"}`}>{member.is_active ? "Active" : "Inactive"}</span></td><td data-label="Last login">{member.last_login_at ? formatDateTime(member.last_login_at) : "Never"}</td>{canManage ? <td data-label="Actions"><MemberActions member={member} currentUserId={String(me.data.id)} /></td> : null}</tr>)}</tbody></table></div> : <p className="empty-state">No members match this view.</p>}
    </Section> : null}
    {canManage ? <Section title="Pending invitations" description="Only active, unexpired invitations for this organization are shown.">
      {invitations && !invitations.ok ? <p className="form-status form-status--error">{invitations.error.message}</p> : pending.length ? <div className="table-scroll"><table className="data-table team-table"><thead><tr><th>Employee</th><th>Role</th><th>Expires</th><th>Status</th><th>Actions</th></tr></thead><tbody>{pending.map((invitation) => <tr key={invitation.id}><td data-label="Employee"><strong>{invitation.name}</strong><small>{invitation.email}</small></td><td data-label="Role">{sentenceCase(invitation.role)}</td><td data-label="Expires">{formatDateTime(invitation.expires_at)}</td><td data-label="Status">Pending</td><td data-label="Actions"><RevokeInvitation invitation={invitation} /></td></tr>)}</tbody></table></div> : <p className="empty-state">No pending invitations.</p>}
    </Section> : null}
    <Section title="Your access" description="This identity is revalidated by the API on every authenticated request."><dl className="access-summary"><div><dt>Name</dt><dd>{me.data.name}</dd></div><div><dt>Email</dt><dd>{me.data.email}</dd></div><div><dt>Role</dt><dd>{sentenceCase(me.data.role)}</dd></div><div><dt>Status</dt><dd>{me.data.is_active ? "Active" : "Inactive"}</dd></div></dl></Section>
  </>;
}
