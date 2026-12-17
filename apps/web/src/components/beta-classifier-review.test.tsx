import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { BetaClassifierReview, type ClassifierReviewData } from "./beta-classifier-review";
import { BetaReportTabs } from "./beta-report-tabs";
import ReportsPage from "@/app/reports/page";
import { apiGet } from "@/lib/api";

vi.mock("next/form", () => ({ default: ({ children, scroll, ...props }: React.ComponentProps<"form"> & { scroll?: boolean }) => {
  void scroll;
  return <form {...props}>{children}</form>;
} }));
vi.mock("@/lib/api", async original => ({ ...(await original<typeof import("@/lib/api")>()), apiGet: vi.fn() }));
afterEach(() => { cleanup(); vi.unstubAllEnvs(); vi.clearAllMocks(); });
const filters = { channel: "", program: "", prediction: "", q: "" };
const data: ClassifierReviewData = {
  synthetic: false, research_only: true, accuracy: null,
  generated_at: "2026-10-29T00:00:00Z", expires_at: "2026-11-27T00:00:00Z",
  model: { family: "lightgbm", model_sha256: "model-checksum", threshold: .36 },
  totals: { videos: 2500, counts: { clip: 2405, full_program: 90, unknown: 5 }, episode_candidates: 7, program_inboxes: 8 },
  channels: ["GNN", "Geo"], programs: ["Khabar Hai"], view: "groups", total: 1, offset: 0, limit: 20,
  items: [{ video_id: "abcdefghijk", channel: "GNN", title: 'Actual title <script>alert("x")</script>',
    duration_seconds: 245, published_at: "2026-10-28T15:00:00Z", observed_at: "2026-10-28T20:00:00Z",
    source: "youtube_api", view_count: 200, classification: { prediction: "clip", confidence: .7,
      probabilities: { clip: .7, full_program: .2, unknown: .1 }, decision_type: "predicted", model_version: "test" },
    program: "Khabar Hai", program_basis: "Exact phrase", episode_date: null, date_basis: "No explicit date" }],
  groups: [{ channel: "GNN", program: "Khabar Hai", episode_date: null, videos: ["abcdefghijk"], matching_uploads: 12, counts: { clip: 12 } }]
};
it("keeps Excel and real-data reviews as separate navigable tabs", () => {
  render(<BetaReportTabs active="classifier" />);
  expect(screen.getByRole("link", { name: "Real-data AI review" })).toHaveAttribute("aria-current", "page");
  expect(screen.getByRole("link", { name: "Excel report demo" })).toHaveAttribute("href", "/reports");
});
it("retains the selected Excel date when switching demo tabs", () => {
  render(<BetaReportTabs active="classifier" reportDate="2026-10-18" />);
  expect(screen.getByRole("link", { name: "Excel report demo" })).toHaveAttribute("href", "/reports?report_date=2026-10-18");
  expect(screen.getByRole("link", { name: "Real-data AI review" })).toHaveAttribute("href", "/reports?demo=classifier&report_date=2026-10-18");
});
it("shows actual metadata with explicit unverified predictions, not fabricated accuracy or episode dates", () => {
  const { container } = render(<BetaClassifierReview data={data} filters={filters} />);
  expect(screen.getByText("Not measured")).toBeInTheDocument();
  expect(screen.getByText(/Excel report demo in the other tab remains synthetic/)).toBeInTheDocument();
  expect(screen.getByText("Episode unresolved · not assigned to a full upload")).toBeInTheDocument();
  expect(screen.getByText("Proposed clip")).toBeInTheDocument();
  expect(screen.getByText("70.0% top-class score")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: data.items[0]!.title })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghijk");
  expect(container.querySelector("script")).toBeNull();
  const form = screen.getByRole("form", { name: "Filter real-data predictions" });
  expect(within(form).getByRole("combobox", { name: "Channel" })).toHaveAttribute("name", "channel");
  expect(within(form).getByRole("searchbox", { name: "Search titles" })).toHaveAttribute("maxLength", "200");
  expect(screen.getByRole("link", { name: /Browse all matching uploads/ }).getAttribute("href")).toContain("channel=GNN");
  expect(screen.getByText(/Showing 1 of 12/)).toBeInTheDocument();
});
it("keeps selected scope in pagination and CSV export", () => {
  render(<BetaClassifierReview data={{ ...data, view: "uploads", total: 60, offset: 20 }} filters={{ ...filters, channel: "GNN", q: "budget" }} />);
  expect(screen.getByRole("link", { name: "Next" }).getAttribute("href")).toContain("offset=40");
  expect(screen.getByRole("link", { name: "Previous" }).getAttribute("href")).toContain("channel=GNN");
  expect(screen.getByRole("link", { name: /Download prediction/ })).toHaveAttribute("href", "/api/ai-beta/classifier-review/export.csv?channel=GNN&q=budget");
});
it("explains an empty result without substituting synthetic videos", () => {
  render(<BetaClassifierReview data={{ ...data, view: "uploads", total: 0, items: [], groups: [] }} filters={filters} />);
  expect(screen.getByText(/No fallback data was substituted/)).toBeInTheDocument();
});
it("shows Geo header evidence and date conflicts separately from unchanged ML type", () => {
  const item = { ...data.items[0]!, channel: "Geo", program: "Capital Talk",
    episode_date: "2026-11-05", episode_method: "explicit_title" as const,
    geo_evidence: { headers: ["Hamid Mir – Capital Talk – Geo News | 4th November 2026"],
      playlist_check: "supported", date_conflict: true, own_show_supported: true,
      description_dates: ["2026-11-04"], publisher_type: "clip" as const } };
  render(<BetaClassifierReview data={{ ...data, items: [item] }} filters={filters} />);
  expect(screen.getByText(/Title date takes priority; conflicting description date retained/)).toBeInTheDocument();
  expect(screen.getByLabelText("Geo description header evidence")).toHaveTextContent("4th November 2026");
  expect(screen.getByText("Proposed clip")).toBeInTheDocument();
  expect(screen.getByText(/Synthetic-calibrated score, not verified real-data confidence/)).toBeInTheDocument();
});
it("does not present a Khanzada vlog with a copied programme header as an ordinary clip", () => {
  render(<BetaClassifierReview data={{ ...data, items: [{ ...data.items[0]!,
    channel: "Geo", description_scope_exclusion: "non_programme" }] }} filters={filters} />);
  expect(screen.getByText(/Explicit vlog \/ non-TV format/)).toBeInTheDocument();
  expect(screen.queryByText(/Explicit short-form upload/)).not.toBeInTheDocument();
});
it.each(["Report Card", "Capital Talk", "Shahzaib Khanzada"])("labels %s sequence proposals with that show's full boundaries", program => {
  const item = { ...data.items[0]!, channel: "Geo", program,
    episode_date: "2026-10-27", episode_method: "geo_upload_sequence" as const,
    anchor_video_id: "abcdefghij1", next_anchor_video_id: "abcdefghij2" };
  const summary = { channel: "Geo", program, playlist_id: "PLReportCard",
    title: "Report Card Clips October 2026", item_count: 125, api_requests: 99,
    observed_at: data.generated_at, matched_uploads: 41, new_program_matches: 34,
    sequence_proposals: 0, max_interval_hours: 36, classifications_changed: 0,
    sequence_enabled: false, geo_sequence_enabled: true, geo_sequence_proposals: 13,
    geo_sequence_pending: 2 };
  render(<BetaClassifierReview data={{ ...data, items: [item], playlist_programs: [summary] }} filters={filters} />);
  expect(screen.getByText(new RegExp(`13 provisional ${program} episode links`))).toBeInTheDocument();
  expect(screen.getByText(new RegExp(`Provisional ${program} episode link:`))).toBeInTheDocument();
  expect(screen.getByRole("link", { name: `Previous ${program} full programme`, hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghij1");
  expect(screen.getByRole("link", { name: `Next ${program} full programme`, hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghij2");
  expect(screen.getByText(/Each Geo show's boundaries are separate/)).toBeInTheDocument();
  expect(screen.queryByText(/Publication-order episode linking is disabled/)).not.toBeInTheDocument();
});
it("distinguishes verified playlist membership from tentative sequence grouping and unchanged ML", () => {
  const enriched = { ...data, items: [{ ...data.items[0]!, episode_date: "2026-10-27", episode_method: "upload_sequence" as const, dated_anchor_candidate: true, anchor_video_id: "abcdefghij1", next_anchor_video_id: "abcdefghij2" }],
    playlist_research: { playlist_id: "PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp", title: "Khabar Hai", item_count: 4935,
      api_requests: 101, observed_at: "2026-10-29T08:07:00Z", matched_uploads: 28, new_program_matches: 24,
      sequence_proposals: 16, max_interval_hours: 36, classifications_changed: 0, anchor_type_disagreements: 1 } };
  render(<BetaClassifierReview data={enriched} filters={filters} />);
  expect(screen.getByRole("region", { name: "Playlist grouping experiment" })).toHaveTextContent("101 API requests");
  expect(screen.getByText(/Refreshing this page makes no YouTube API calls/)).toBeInTheDocument();
  expect(screen.getByText(/Tentative episode link from publication sequence/)).toBeInTheDocument();
  expect(screen.getByText(/anchor pattern disagrees with the model type/)).toBeInTheDocument();
  expect(screen.getByText(/not a real-trained classifier or measured accuracy/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "View source playlist", hidden: true })).toHaveAttribute("href", "https://www.youtube.com/playlist?list=PLNSD0EXJ-HpIpegrHsSBKLgCSym6cZflp");
  expect(screen.getByRole("link", { name: "Previous dated upload", hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=abcdefghij1");
});
it("renders all reference GNN shows and their individual source lists without repeating the legacy alias", () => {
  const programs = ["Khabar Hai", "LWDSM", "News Edge"];
  const summaries = programs.map((program, i) => ({
    program, playlist_id: `PLshow${i}`, title: program, item_count: 100,
    api_requests: 4, observed_at: "2026-10-29T08:07:00Z", matched_uploads: 28,
    new_program_matches: 24, sequence_proposals: 8, max_interval_hours: 36, classifications_changed: 0,
    playlists: [{ playlist_id: `PLshow${i}`, title: `${program} official playlist`, item_count: 100, api_requests: 4 }]
  }));
  render(<BetaClassifierReview data={{ ...data, programs, playlist_programs: summaries, playlist_research: summaries[0] }} filters={filters} />);
  expect(screen.getAllByRole("region", { name: "Playlist grouping experiment" })).toHaveLength(3);
  for (const [i, program] of programs.entries()) {
    expect(screen.getByRole("heading", { name: `Playlist-assisted grouping · GNN ${program}` })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: `${program} official playlist`, hidden: true })).toHaveAttribute("href", `https://www.youtube.com/playlist?list=PLshow${i}`);
    expect(within(screen.getByRole("combobox", { name: "Program" })).getByRole("option", { name: program })).toBeInTheDocument();
  }
});
it("loads the new tab only in beta and preserves the production Reports route", async () => {
  vi.stubEnv("NEI_AI_BETA", "true");
  vi.stubEnv("NEI_METADATA_DEMO", "false");
  vi.mocked(apiGet).mockImplementation(async path => ({ ok: true,
    data: path === "/ai-beta/programme-playlists" ? { status: "not_checked", enabled: false, programs: [], sources: [] } : data,
    status: 200 }));
  render(await ReportsPage({ searchParams: Promise.resolve({ demo: "classifier", channel: "GNN" }) }));
  expect(apiGet).toHaveBeenCalledWith("/ai-beta/classifier-review", expect.objectContaining({ channel: "GNN", view: "groups" }));
  expect(screen.getByRole("link", { name: "Excel report demo" })).toBeInTheDocument();
  expect(apiGet).toHaveBeenCalledWith("/ai-beta/programme-playlists");
  cleanup(); vi.mocked(apiGet).mockClear();
  vi.stubEnv("NEI_AI_BETA", "false");
  vi.mocked(apiGet).mockResolvedValue({ ok: true, data: { items: [], total: 0 }, status: 200 });
  render(await ReportsPage({ searchParams: Promise.resolve({ demo: "classifier" }) }));
  expect(apiGet).not.toHaveBeenCalledWith("/ai-beta/classifier-review", expect.anything());
  expect(apiGet).not.toHaveBeenCalledWith("/ai-beta/programme-playlists");
  expect(screen.queryByRole("link", { name: "Real-data AI review" })).not.toBeInTheDocument();
});

it("labels Geo monthly membership separately and does not advertise GNN sequence guesses for it", () => {
  const geo = { channel: "Geo", program: "Report Card", playlist_id: "PLgeo", title: "Report Card Full October 2026",
    item_count: 100, api_requests: 6, observed_at: "2026-10-29T08:07:00Z", matched_uploads: 20,
    new_program_matches: 5, sequence_proposals: 0, max_interval_hours: 36, classifications_changed: 0,
    sequence_enabled: false };
  render(<BetaClassifierReview data={{ ...data, playlist_programs: [geo] }} filters={filters} />);
  const region = screen.getByRole("region", { name: "Playlist grouping experiment" });
  expect(within(region).getByRole("heading", { name: "Playlist-assisted grouping · Geo Report Card" })).toBeInTheDocument();
  expect(region).toHaveTextContent("Undated uploads stay in the program inbox");
  expect(region).toHaveTextContent("Publication-order episode linking is disabled");
  expect(region).not.toHaveTextContent("0 tentative episode links use video publication order");
  expect(screen.queryByRole("heading", { name: /GNN Report Card/ })).not.toBeInTheDocument();
});

it.each([
  [undefined, "episode"],
  ["", "episode"],
  ["episode", "episode"],
])("opens the daily worksheet with basis %s resolved to %s", async (requested, expected) => {
  vi.stubEnv("NEI_AI_BETA", "true"); vi.stubEnv("NEI_METADATA_DEMO", "false");
  vi.mocked(apiGet).mockResolvedValue({ ok: false, status: 503, error: { code: "unavailable", status: 503, message: "test boundary" } });
  render(await ReportsPage({ searchParams: Promise.resolve({ demo: "classifier", view: "daily", report_date: "2026-10-27", ...(requested === undefined ? {} : { basis: requested }) }) }));
  expect(apiGet).toHaveBeenCalledWith("/ai-beta/classifier-review/daily-report", { report_date: "2026-10-27", basis: expected });
});

it.each(["2026-10-26", "2026-10-27", "2026-10-28"])("redirects a legacy upload-date programme link for %s before fetching the wrong totals", async day => {
  vi.stubEnv("NEI_AI_BETA", "true"); vi.stubEnv("NEI_METADATA_DEMO", "false");
  await expect(ReportsPage({ searchParams: Promise.resolve({ demo: "classifier", view: "daily", report_date: day, basis: "publication" }) }))
    .rejects.toMatchObject({ digest: expect.stringContaining(`/reports?demo=classifier&view=daily&basis=episode&report_date=${day}`) });
  expect(apiGet).not.toHaveBeenCalled();
});

it("keeps deliberate upload-day evidence separate from the programme report", async () => {
  vi.stubEnv("NEI_AI_BETA", "true"); vi.stubEnv("NEI_METADATA_DEMO", "false");
  vi.mocked(apiGet).mockResolvedValue({ ok: false, status: 503, error: { code: "unavailable", status: 503, message: "test boundary" } });
  render(await ReportsPage({ searchParams: Promise.resolve({ demo: "classifier", view: "published", report_date: "2026-10-27" }) }));
  expect(apiGet).toHaveBeenCalledWith("/ai-beta/classifier-review/daily-report", { report_date: "2026-10-27", basis: "publication" });
  expect(screen.getByRole("heading", { name: "Upload-day evidence" })).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Daily program & clip report" })).not.toBeInTheDocument();
});

it.each([["ARY", "The Reporters"], ["Samaa", "Straight Talk"]])("shows %s publisher/model conflicts without pretending to confirm an episode", (channel, program) => {
  const research = { channel, program, playlist_id: "PLaudit", title: `${program} Full Programs`,
    item_count: 10, api_requests: 3, observed_at: "2026-10-29T08:07:00Z", matched_uploads: 5,
    new_program_matches: 2, sequence_proposals: 0, max_interval_hours: 36, classifications_changed: 0,
    sequence_enabled: false, playlist_type_conflicts: 1 };
  render(<BetaClassifierReview data={{ ...data, view: "uploads", playlist_programs: [research],
    items: [{ ...data.items[0]!, channel, program, playlist_type_conflict: true }] }} filters={filters} />);
  expect(screen.getByText(/Publisher playlist type conflicts with the model/)).toHaveTextContent("excluded from daily worksheet totals");
  const region = screen.getByRole("region", { name: "Playlist grouping experiment" });
  expect(region).toHaveTextContent("Publication-order episode linking is disabled");
  expect(region).toHaveTextContent("1 publisher playlist/model type conflicts require review");
  expect(screen.getByText(/Program:.*Episode:/)).toHaveTextContent("Episode: Unresolved");
});

it("separates an approved publisher full-program report rule from the original ML clip prediction", () => {
  const policy = { classification: "full_program", method: "publisher_playlist_rule", report_date: "2026-10-27",
    date_method: "upload_date_pkt", reason: "Publisher-designated full programme", playlist_id: "PLlnT0gly5Xc7Xi7NZLFH2jAs6giXV_vCh" };
  render(<BetaClassifierReview data={{ ...data, view: "uploads", items: [{ ...data.items[0]!, channel: "Samaa",
    program: "Straight Talk", playlist_type_conflict: true, report_policy: policy }] }} filters={filters} />);
  expect(screen.getByText(/Upload-date report: Full programme by/)).toHaveTextContent("Original ML prediction: Clip");
  expect(screen.getByText(/Upload-date report: Full programme by/)).toHaveTextContent("2026-10-27 (PKT upload date)");
  expect(screen.queryByText(/Review required; excluded from daily worksheet totals/)).not.toBeInTheDocument();
});

it("labels Nuqta description links as proposals and preserves the frozen clip score", () => {
  const research = { channel: "Dunya", program: "Nuqta e Nazar", playlist_id: "PLaH3tDQQle4s3FRgpDluBkDoi8ZnM3Ve9",
    title: "Nuqta e Nazar", item_count: 4452, api_requests: 92, observed_at: "2026-11-06T10:00:00Z",
    matched_uploads: 4, new_program_matches: 0, sequence_proposals: 0, max_interval_hours: 36,
    classifications_changed: 0, sequence_enabled: false, description_show_matches: 26,
    description_dates: 4, description_episode_proposals: 11, description_unresolved: 11,
    publisher_rule_uploads: 4 };
  render(<BetaClassifierReview data={{ ...data, view: "uploads", playlist_programs: [research],
    items: [{ ...data.items[0]!, channel: "Dunya", program: "Nuqta e Nazar", episode_date: "2026-10-28",
      episode_method: "description_match", anchor_video_id: "Sb-_VffV8w4" }] }} filters={filters} />);
  expect(screen.getByText(/Tentative episode link from an exact shared synopsis/)).toHaveTextContent("Copied descriptions can be wrong");
  expect(screen.getByRole("link", { name: "Full-programme synopsis source", hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=Sb-_VffV8w4");
  expect(screen.getByRole("region", { name: "Playlist grouping experiment" })).toHaveTextContent("Upload order alone is not used");
  expect(screen.getByText("Proposed clip")).toBeInTheDocument();
});

it("uses Nuqta upload order first without requiring an identical synopsis", () => {
  const research = { channel: "Dunya", program: "Nuqta e Nazar", playlist_id: "PLaH3tDQQle4s3FRgpDluBkDoi8ZnM3Ve9",
    title: "Nuqta e Nazar", item_count: 4452, api_requests: 92, observed_at: "2026-11-06T10:00:00Z",
    matched_uploads: 4, new_program_matches: 0, sequence_proposals: 0, max_interval_hours: 36,
    classifications_changed: 0, sequence_enabled: false, nuqta_sequence_enabled: true,
    nuqta_sequence_proposals: 14, nuqta_sequence_supported: 8, description_show_matches: 26 };
  render(<BetaClassifierReview data={{ ...data, view: "uploads", playlist_programs: [research],
    items: [{ ...data.items[0]!, channel: "Dunya", program: "Nuqta e Nazar", episode_date: "2026-10-27",
      episode_method: "nuqta_upload_sequence", episode_check: "unavailable",
      anchor_video_id: "p06ZbchQhJM", next_anchor_video_id: "Sb-_VffV8w4" }] }} filters={filters} />);
  const region = screen.getByRole("region", { name: "Playlist grouping experiment" });
  expect(region).toHaveTextContent("Description matching is secondary");
  expect(region).not.toHaveTextContent("Publication-order episode linking is disabled");
  expect(screen.getByText(/Synopsis cross-check:/)).toHaveTextContent("not required for this provisional link");
  expect(screen.getByText(/Provisional Nuqta episode link:/)).toHaveTextContent("Late uploads can break this rule");
  expect(screen.getByRole("link", { name: "Previous full-programme upload", hidden: true })).toHaveAttribute("href", "https://www.youtube.com/watch?v=p06ZbchQhJM");
});

it("shows On the Front's separate validators without turning duration into a type decision", () => {
  const research = { channel: "Dunya", program: "On the Front", playlist_id: "PLaH3tDQQle4tvfUAWO-JmauO_98HatgaF",
    title: "On the Front", item_count: 4806, api_requests: 101, observed_at: "2026-11-06T12:00:00Z",
    matched_uploads: 45, new_program_matches: 36, sequence_proposals: 0, max_interval_hours: 36,
    classifications_changed: 0, sequence_enabled: false, nuqta_sequence_enabled: false,
    nuqta_sequence_proposals: 0, dunya_sequence_enabled: true, dunya_sequence_proposals: 33,
    publisher_rule_uploads: 45, publisher_full_program_rule_uploads: 4, publisher_clip_rule_uploads: 41 };
  render(<BetaClassifierReview data={{ ...data, view: "uploads", playlist_programs: [research],
    items: [{ ...data.items[0]!, channel: "Dunya", program: "On the Front", episode_method: "dunya_upload_sequence",
      episode_check: "unavailable", anchor_video_id: "previous001", next_anchor_video_id: "following01",
      type_checks: { show_title: true, duration_seconds: 2100, duration_reference_seconds: 1500,
        duration_indication: "25_minutes_or_more", possible_full_program: true,
        publisher_types: [], automatic_duration_decision: false } }] }} filters={filters} />);
  const region = screen.getByRole("region", { name: "Playlist grouping experiment" });
  expect(region).toHaveTextContent("33 provisional episode links");
  expect(region).toHaveTextContent("4 full uploads and 41 clips");
  expect(region).toHaveTextContent("Playlist membership is one validator, not a requirement for existence");
  expect(screen.getByText(/Type evidence checks:/)).toHaveTextContent("not a confirmed one");
  expect(screen.getByText(/Duration is supporting evidence only/)).toHaveTextContent("never an automatic clip/full decision");
  expect(screen.getByText(/Provisional On the Front episode link/)).toBeInTheDocument();
  expect(screen.getByText("Proposed clip")).toBeInTheDocument();
});

it("labels a publisher clip as clip even when the original model said full programme", () => {
  render(<BetaClassifierReview data={{ ...data, view: "uploads", items: [{ ...data.items[0]!,
    classification: { ...data.items[0]!.classification, prediction: "full_program" },
    report_policy: { classification: "clip", method: "publisher_playlist_rule", report_date: "2026-10-27",
      date_method: "upload_date_pkt", reason: "Publisher Chunks list", playlist_id: "PLaH3tDQQle4son29_5q4JN5M8niCDct_t" } }] }} filters={filters} />);
  expect(screen.getByText(/Upload-date report: Clip by/)).toHaveTextContent("Original ML prediction: Full program");
});

it("discloses the long-form reporting override separately from the frozen model prediction", () => {
  render(<BetaClassifierReview data={{ ...data, view: "uploads", items: [{ ...data.items[0]!,
    channel: "Geo", program: "Shahzaib Khanzada", episode_date: "2026-10-26",
    geo_evidence: { headers: ["Aaj Shahzeb Khanzada Kay Saath | 26 October 2026"], playlist_check: "supported",
      date_conflict: false, own_show_supported: true, description_dates: ["2026-10-26"],
      publisher_type: "clip", content_format: "youtube_exclusive" } }] }} filters={filters} />);
  expect(screen.getByText("YouTube-exclusive vlog")).toBeInTheDocument();
  expect(screen.getByText(/This is a show\/date reporting association/)).toHaveTextContent("not a confirmed TV programme excerpt");
  expect(screen.getByText("70.0% top-class score")).toBeInTheDocument();
  expect(screen.getByText("Proposed clip")).toBeInTheDocument();
});
