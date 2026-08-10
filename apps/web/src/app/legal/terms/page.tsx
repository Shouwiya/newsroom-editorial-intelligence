import type { Metadata } from "next";
import { TermsNotice } from "@/components/public-legal";

export const metadata: Metadata = { title: "Terms" };
export const dynamic = "force-dynamic";

export default function TermsPage() {
  return <TermsNotice />;
}
