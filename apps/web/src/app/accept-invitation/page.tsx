import type { Metadata } from "next";
import { InvitationAcceptance } from "@/components/invitation-acceptance";

export const metadata: Metadata = { title: "Accept invitation" };

export default function AcceptInvitationPage() {
  return <main className="auth-page"><InvitationAcceptance /></main>;
}
