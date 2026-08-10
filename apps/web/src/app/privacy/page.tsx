import type { Metadata } from "next";
import { PrivacyNotice } from "@/components/public-legal";

export const metadata: Metadata = { title: "Privacy" };
export const dynamic = "force-dynamic";

export default function PrivacyPage() {
  return <PrivacyNotice />;
}
