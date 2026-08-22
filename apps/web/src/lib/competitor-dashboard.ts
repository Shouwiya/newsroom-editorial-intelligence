import type { ChannelSummary, TodayDashboardV2 } from "@/lib/types";

export interface CompetitiveBoardEntry {
  channel: ChannelSummary;
  dashboard: TodayDashboardV2;
  owned: boolean;
}

export interface UploadShareDatum {
  channelId: string;
  channelName: string;
  thumbnailUrl: string | null;
  observedUploads: number;
  percentage: number;
  owned: boolean;
}

export interface UploadShareResult {
  totalObservedUploads: number;
  entries: UploadShareDatum[];
  complete: boolean;
}

export function buildUploadShare(
  entries: CompetitiveBoardEntry[],
  expectedChannelIds: string[]
): UploadShareResult {
  const expected = new Set(expectedChannelIds);
  const represented = new Set(entries.map((entry) => String(entry.channel.id)));
  const totalObservedUploads = entries.reduce(
    (total, entry) => total + entry.dashboard.summary.uploads_observed,
    0
  );

  return {
    totalObservedUploads,
    complete:
      expected.size > 0 &&
      [...expected].every((channelId) => represented.has(channelId)),
    entries: entries.map((entry) => ({
      channelId: String(entry.channel.id),
      channelName: entry.channel.name,
      thumbnailUrl: entry.channel.thumbnail_url ?? null,
      observedUploads: entry.dashboard.summary.uploads_observed,
      percentage:
        totalObservedUploads > 0
          ? (entry.dashboard.summary.uploads_observed / totalObservedUploads) * 100
          : 0,
      owned: entry.owned
    }))
  };
}
