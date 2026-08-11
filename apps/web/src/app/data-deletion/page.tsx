import type { Metadata } from "next";
import { DataDeletionNotice } from "@/components/public-legal";

export const metadata: Metadata = { title: "Data deletion" };
export const dynamic = "force-dynamic";

export default function DataDeletionPage() {
  return <DataDeletionNotice />;
}
