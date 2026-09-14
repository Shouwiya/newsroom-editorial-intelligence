import { notFound } from "next/navigation";
import { AiBetaSearch } from "@/components/ai-beta-search";
import { PageHeader, Notice } from "@/components/ui";

export default function AiPage() {
  if (process.env.NEI_AI_BETA !== "true") notFound();
  return <>
    <PageHeader eyebrow="Synthetic research workspace" title="AI Evidence Lab"
      description="Explore fictional news coverage through local semantic search and reranking." />
    <Notice tone="warning" title="Beta · fictional data, not current news">
      This entire instance uses synthetic records. Transcript dates are fictional; dashboard publication
      dates and counts are simulated fixtures. No live collector runs here. Search returns passages,
      not generated answers. A high score does not prove that a passage answers your question.
    </Notice>
    <AiBetaSearch />
  </>;
}
