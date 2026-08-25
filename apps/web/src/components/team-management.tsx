"use client";

import { useActionState, useMemo, useState } from "react";
import { useFormStatus } from "react-dom";
import { inviteMember, revokeInvitation, updateMemberAccess, type MutationState } from "@/app/_mutations";
import type { TeamMember, UserInvitation, UserRole } from "@/lib/types";
import { sentenceCase } from "@/lib/format";

const initial: MutationState = { status: "idle", message: "" };
const roles: UserRole[] = ["viewer", "analyst", "editor", "executive", "administrator"];

function Submit({ children, danger = false }: { children: React.ReactNode; danger?: boolean }) {
  const { pending } = useFormStatus();
  return <button className={danger ? "button button--danger" : "button"} disabled={pending}>{pending ? "Saving…" : children}</button>;
}

function Result({ state }: { state: MutationState }) {
  return state.status === "idle" ? null : <p className={`form-status form-status--${state.status}`} role="status">{state.message}</p>;
}

export function InviteMemberForm() {
  const [state, action] = useActionState(inviteMember, initial);
  const [copyStatus, setCopyStatus] = useState<"idle" | "copied" | "failed">("idle");
  const link = useMemo(() => state.invitationToken && typeof window !== "undefined"
    ? `${window.location.origin}/accept-invitation#token=${encodeURIComponent(state.invitationToken)}`
    : "", [state.invitationToken]);

  async function copyInvitationLink() {
    try {
      await navigator.clipboard.writeText(link);
      setCopyStatus("copied");
    } catch {
      setCopyStatus("failed");
    }
  }

  return <div className="team-invite panel">
    <div><strong>Invite member</strong><small>Create a 72-hour, single-use invitation. No email is sent.</small></div>
    <form action={action} className="team-invite__form">
      <label>Name<input name="name" required maxLength={160} autoComplete="name" /></label>
      <label>Email<input name="email" required maxLength={320} type="email" autoComplete="email" /></label>
      <label>Role<select name="role" defaultValue="editor">{roles.map((role) => <option key={role} value={role}>{sentenceCase(role)}</option>)}</select></label>
      <Submit>Create invitation</Submit>
    </form>
    <Result state={state} />
    {link ? <div className="invitation-link"><label>Secure invitation URL<input readOnly value={link} onFocus={(event) => event.currentTarget.select()} /></label><button className="button button--secondary" type="button" onClick={() => void copyInvitationLink()}>{copyStatus === "copied" ? "Copied" : "Copy link"}</button><small aria-live="polite">{copyStatus === "failed" ? "Copy failed. Select the URL and copy it manually." : "Copy and send this secure invitation link to the employee. It is shown only from this creation response."}</small></div> : null}
  </div>;
}

export function MemberActions({ member, currentUserId }: { member: TeamMember; currentUserId: string }) {
  const [roleState, roleAction] = useActionState(updateMemberAccess, initial);
  const [statusState, statusAction] = useActionState(updateMemberAccess, initial);
  const self = member.id === currentUserId;
  if (self) return <small>Current account</small>;
  return <div className="member-actions">
    <form action={roleAction} onSubmit={(event) => { if (!confirm("Change this employee's role? Their existing sessions will be invalidated.")) event.preventDefault(); }}>
      <input type="hidden" name="user_id" value={member.id} />
      <select name="role" defaultValue={member.role}>{roles.map((role) => <option key={role} value={role}>{sentenceCase(role)}</option>)}</select>
      <Submit>Change</Submit>
    </form>
    <form action={statusAction} onSubmit={(event) => { if (!confirm(member.is_active ? "Deactivate this employee? Existing sessions will stop working immediately." : "Reactivate this employee? They must sign in again.")) event.preventDefault(); }}>
      <input type="hidden" name="user_id" value={member.id} /><input type="hidden" name="is_active" value={String(!member.is_active)} />
      <Submit danger={member.is_active}>{member.is_active ? "Deactivate" : "Reactivate"}</Submit>
    </form>
    <Result state={roleState.status !== "idle" ? roleState : statusState} />
  </div>;
}

export function RevokeInvitation({ invitation }: { invitation: UserInvitation }) {
  const [state, action] = useActionState(revokeInvitation, initial);
  return <form action={action} onSubmit={(event) => { if (!confirm("Revoke this invitation? The link will stop working immediately.")) event.preventDefault(); }}>
    <input type="hidden" name="invitation_id" value={invitation.id} /><Submit danger>Revoke</Submit><Result state={state} />
  </form>;
}
