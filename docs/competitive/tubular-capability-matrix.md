# Tubular capability matrix

Current as of: **13 August 2026**

Product compared: **Newsroom Editorial Intelligence**

Current production layout: **Intelligence** (canonical future selector value:
`layout_preset = "intelligence"`; no runtime preset selector exists yet)

This is a product-planning comparison, not a claim that the products are substitutes or that
Newsroom Editorial Intelligence has access to Tubular's proprietary data. Tubular descriptions
below are limited to claims on Tubular's current official public pages. Those pages describe
outcomes and product scope, not implementation internals, contractual entitlements, field-level
methodology, or a customer account configured for a particular plan.

Newsroom Editorial Intelligence is currently a tenant-scoped, YouTube-first newsroom operations
product. Its strongest present capabilities are bounded public-channel collection, raw evidence,
observation history, newsroom program governance, auditable reporting, and collection health.
It does **not** have Tubular's cross-platform index, behavioral panels, audience measurement,
commerce data, sponsorship dataset, or market-scale taxonomy.

## How to read parity

Each row separates four claims that must not be collapsed into the word "parity":

- **UI/WF** - whether the user can perform a broadly similar workflow.
- **Fn** - whether the product produces the broadly similar outcome.
- **Data** - whether the product has comparable source coverage and granularity.
- **Measure** - whether the underlying metric/measurement is comparable.

Ratings are `none`, `partial`, or `narrow`. `Narrow` means a real but deliberately smaller
equivalent, not Tubular-scale parity. No row is rated full parity.

Current status uses the same single-class vocabulary as
[`../product/CAPABILITY_MAP.md`](../product/CAPABILITY_MAP.md): `AVAILABLE_NOW`,
`APPROVAL_GATED`, `OWNED_CHANNEL_ONLY`, `EXTERNAL_DATA_REQUIRED`, or `FUTURE`.

## Performance, monitoring and delivery

| Competitor capability (Tubular public page) | Newsroom problem addressed | Our equivalent and current implementation status | Data requirement | YouTube/policy status | Priority and newsroom improvement | Parity: UI/WF; Fn; Data; Measure |
| --- | --- | --- | --- | --- | --- | --- |
| Viewpoint **My Content Performance**: cross-platform video performance, recent gains, all-time context and at-a-glance insights ([T2]) | A manager needs a rapid shift-level read before opening a detailed explorer | **A07/A09 - AVAILABLE_NOW.** Today and Video Explorer show current raw YouTube observations, freshness and transparent movement; there is no dedicated production Content Performance workspace | Existing stored YouTube metadata and observations | Raw fields and simple disclosed arithmetic can remain available; any advanced score or forecast stays gated ([Y2], [Y3]) | **P0.** Recompose current evidence into the Intelligence page grammar: decision strip, one coordinated chart, activity and dense table | `partial`; `narrow`; `narrow`; `narrow` |
| Viewpoint **Competitive**: recent views, engagements and uploads, time windows and up to four creators ([T2]) | Editors need to inspect other publishers without opening many disconnected pages | **A08 - AVAILABLE_NOW** for independently viewable raw monitored-channel evidence. **B09** cross-channel scoreboards remain a separate gated capability and are not part of this row | Current configured YouTube channels and observations | Keep raw channels attributable and avoid unapproved custom ranking/gamification; derived comparison requires explicit acceptance ([Y2], [Y3]) | **P0.** Build Channel Intelligence split view and raw comparison controls that never imply audience or competitive score parity | `partial`; `narrow`; `narrow`; `narrow` |
| Intelligence **Video Intelligence**: search/filter a broad social-video universe and build lists, reports and dashboards ([T1]) | Analysts need a fast, inspectable content inventory | **A09 - AVAILABLE_NOW.** Video Explorer has robust search, filters, sorting, columns, pagination, export and observation evidence, but only for monitored YouTube inventory | Stored records from configured channels | Allowed only within current field, retention, attribution and derived-gate boundaries ([Y1], [Y2]) | **P0.** Preserve the dense table and add coordinated selection/inspector behavior; do not imply universe-scale discovery | `narrow`; `narrow`; `none`; `narrow` |
| Intelligence **Video Ratings** at 1/2/3/7/30 days and historical cumulative growth ([T1]) | Newsrooms need fairer like-age evidence instead of comparing a new upload with an old one | **A05 - AVAILABLE_NOW** only as actual stored observation checkpoints, coverage and simple movement. We do not claim Tubular's standardized ratings product | Repeated stored observations with valid timestamps and source continuity | Direct arithmetic/graphs over API observations may remain with disclosure; custom scores/percentiles stay gated ([Y2], [Y3]) | **P0.** Add honest publication-age charts with actual-window labels, unavailable states and no interpolation | `partial`; `narrow`; `narrow`; `none` |
| Intelligence **Creator Intelligence**: searchable creator profiles, content, filters, custom dashboards and reports ([T1]) | A newsroom wants one place to understand each monitored publisher | **A08 - AVAILABLE_NOW** as bounded detail for channels already configured, not a creator-discovery universe | Public records for configured YouTube channels | Raw public profile and statistics can remain; demographics, inferred attributes and derived rankings cannot be substituted ([Y2]) | **P0.** Make channel detail entity-first: overview, uploads, evidence, provenance and health | `partial`; `narrow`; `none`; `narrow` |
| **Influencer Identification / creator discovery** across a broad creator universe, with filtering, audience and sponsorship evidence ([T13]) | Newsrooms need to find relevant publishers or creators they are not already monitoring | **E17 - FUTURE** for a deliberately bounded YouTube channel-finding workflow. Resolving a known ID, handle or URL is available, but discovery is not; Tubular-scale breadth, audience and sponsorship evidence are not available | A narrow workflow could use official YouTube search/resolution under quota; market-scale, cross-platform, audience and sponsorship discovery would require D01/D02/D05/D06 data | Search results must keep YouTube attribution, retention and quota controls; public API data must not be used to infer demographics, affinities or sponsorships ([Y1], [Y2]) | **P2.** Validate the newsroom discovery question and quota budget before UI work; keep configured-channel intelligence distinct from broad discovery | `none`; `none`; `none`; `none` |
| Custom video/creator **lists** used across search and Trending ([T1], [T3]) | Analysts repeatedly reconstruct the same working set | **E03 - FUTURE.** Filters exist, but there is no complete server-owned saved-view/list contract | Tenant-scoped saved-query/list records plus existing inventory | Each saved view must preserve the source feature's policy/role gate; saving a prohibited filter cannot bypass it | **P1.** Define owner, sharing, default, URL precedence, audit and deletion semantics | `partial`; `none`; `none`; `none` |
| Custom **dashboards** ([T1]) | Teams want a role-specific persistent summary | **E04 - FUTURE.** Fixed pages and stored reports are not a dashboard builder | Typed widget registry over existing/gated/owned/external capabilities | Every widget must reapply its original source, tenant, role and approval gate | **P2.** Defer until shared chart/table primitives and saved views are stable | `none`; `none`; `none`; `none` |
| CSV export, custom reports, scheduled inbox reports, API/BI direct connect ([T1], [T7]) | Analysts need evidence outside the app and repeatable executive delivery | **A10/A12/A14 - AVAILABLE_NOW** for raw CSV, stored reports and a scheduled email foundation. **E09** customer API/BI connectors are separate and future | Stored report snapshots; optional SMTP for email; a future supported customer API | Raw/derived separation must survive export and delivery; credentials remain server-side; provider calls are not made during report generation | **P1.** Finish recipient/schedule UX and export auditability before adding a customer API | `partial`; `partial`; `narrow`; `narrow` |
| Viewpoint simple at-a-glance dashboards designed for broad stakeholder use ([T2]) | Executives need a screenshot-ready answer without learning the analyst tool | **E01 - FUTURE** for the production Intelligence visual system, while **A07/A12** provide working underlying views | Existing application APIs and report snapshots | Design integration cannot weaken gating, freshness or provenance | **P0.** Implement the approved Intelligence tokens, shell and one Today vertical slice before expanding page by page | `partial`; `partial`; `narrow`; `narrow` |
| Contextual in-product insight panels that explain a chart or next question ([T8]) | Managers need interpretation close to the evidence, not a wall of methodology | **B10 - APPROVAL_GATED** when the panel creates a YouTube-derived recommendation. Static methodology and raw factual summaries can remain ungated | Approved derived evidence, or strictly factual stored raw evidence | Recommended actions/custom interpretation must remain fail-closed until the accepted use case and disclosure are in place ([Y2], [Y3]) | **P2.** First build an evidence inspector; add recommendations only to an explicitly accepted subset | `partial`; `none`; `none`; `none` |

## Content, trends and opportunities

| Competitor capability (Tubular public page) | Newsroom problem addressed | Our equivalent and current implementation status | Data requirement | YouTube/policy status | Priority and newsroom improvement | Parity: UI/WF; Fn; Data; Measure |
| --- | --- | --- | --- | --- | --- | --- |
| **ContentGraph** machine-learning categories/topics and cross-platform creator portfolios ([T4]) | A newsroom wants content organized beyond literal title search | **B05 - APPROVAL_GATED.** Topic/category schema and UI groundwork exist, but automatic application taxonomy is suppressed; raw platform category/lifecycle fields remain distinct | Approved YouTube inputs, reviewed taxonomy/model provenance and adequate multilingual training/evaluation data | Content tagging is an additional-derived use case subject to the amendment and clear distinction from API data ([Y3]); sensitive-trait inference remains prohibited ([Y2]) | **P2.** Seek explicit tagging acceptance and validate Urdu/Roman Urdu/English quality before any live output | `partial`; `none`; `none`; `none` |
| **Trending** creator/topic/hashtag/category velocity, rising/falling state, time windows and top videos ([T3]) | Editors want to see a developing story before the editorial window closes | **B06 - APPROVAL_GATED.** Observation machinery exists; no approved production Trends output exists | Repeated observations plus an approved entity/topic definition; market-scale parity would additionally need a broader provider | Raw time series are allowed, but custom trend status, momentum and category inference remain gated until explicit acceptance ([Y2], [Y3]) | **P1 after approval.** Use evidence-backed new/rising/persistent/fading labels with window coverage and confidence disclosure | `partial`; `none`; `none`; `none` |
| Viewpoint **Content Opportunity**: high-view/low-upload under-represented topics ([T2]) | Editors need a defensible place to look for coverage whitespace | **B07 - APPROVAL_GATED.** There is no truthful active demand-versus-supply product | Approved topic/trend evidence; true audience demand may require external behavioral data | Do not turn raw view/upload counts into an unapproved recommendation or audience-demand claim ([Y2], [Y3]) | **P2 after Trends.** Show the evidence and why it qualifies; never invent demand, confidence or a recommendation | `partial`; `none`; `none`; `none` |
| **Creator Comparison** with cross-platform growth, audience interests, demographics and sponsorships ([T1]) | Strategy teams want one comparative publisher view | **B09 - APPROVAL_GATED** for YouTube-derived cross-channel ranking. Full Tubular-like comparison is also impossible without D01/D02/D05/D06 data | Approved public-derived metrics plus separately licensed audience/sponsorship/multi-platform datasets | A derived amendment does not create missing audience or sponsorship data rights; every external source must be identified separately | **P2.** Start with selectable raw series and explicit non-ranking language; defer other tabs until the data exists | `partial`; `none`; `none`; `none` |
| **Newsroom-governed analogue, not a claimed Tubular capability:** application-created clip, full-program or event typing is adjacent to, but not equivalent to, ContentGraph classification ([T4]) | Editors want consistent workload and format slices | **B01/B02/B03/B04 - APPROVAL_GATED.** Deterministic rules and governance flows exist but generation/exposure fail closed; manual Program Registry remains available | Approved YouTube metadata inputs plus newsroom-maintained rules and human corrections | YouTube's guide disallows pre-approval category/type inference; accepted content tagging still needs amendment compliance and labeling ([Y2], [Y3]) | **P1 for audit clarity, P2 for activation.** Keep raw lifecycle fields visible and custom types unmistakably application-created | `partial`; `none`; `none`; `none` |
| Social-video **listening** with Boolean queries, mentions, related topics/sounds and broad discovery ([T6]) | Desk teams want to monitor a story beyond a fixed channel list | **D07 - EXTERNAL_DATA_REQUIRED.** Current search covers stored monitored inventory only | Lawful market-scale search/index/firehose or explicitly bounded platform APIs | API terms, quota, retention and provenance apply per source; a UI query builder cannot create source coverage | **P3.** Keep a future unavailable architecture separate from saved search over owned inventory | `partial`; `none`; `none`; `none` |

## Audience, commercial and cross-platform measurement

| Competitor capability (Tubular public page) | Newsroom problem addressed | Our equivalent and current implementation status | Data requirement | YouTube/policy status | Priority and newsroom improvement | Parity: UI/WF; Fn; Data; Measure |
| --- | --- | --- | --- | --- | --- | --- |
| Viewpoint **My Audience** demographics and posting-time heatmaps ([T2]) | Owned-channel teams want to understand who watches and when | **C04 - OWNED_CHANNEL_ONLY.** OAuth infrastructure exists, but owned demographics and the production audience workspace are not implemented | Authorized YouTube Analytics reports with supported scopes/dimensions | Must remain visible only to the authorizing owner/representatives, with consent, revocation, deletion and privacy controls ([Y1], [Y2]) | **P2.** Validate exact API reports and unavailable segments before designing the page | `partial`; `none`; `none`; `none` |
| **Audience Also Watches** and overlap by creators/videos/categories/topics ([T1]) | Editors want adjacent audience interests and commissioning ideas | **D01 - EXTERNAL_DATA_REQUIRED.** No lawful source or implementation exists | Licensed behavioral/viewership panel or partner dataset covering the requested entities | Do not estimate affinities or audience composition from public YouTube API data ([Y2]) | **P3.** Preserve an honest unavailable state; never proxy overlap with shared words or commenters | `none`; `none`; `none`; `none` |
| Public/competitor **demographics** ([T1], [T2]) | Commercial/editorial teams want audience composition for other publishers | **D02 - EXTERNAL_DATA_REQUIRED.** Not implemented and not estimated | Licensed competitor-audience dataset with methodology and use rights | Public YouTube data cannot be used to estimate demographics or audience composition ([Y2]) | **P3.** Continue to say "not available for public competitor data" | `none`; `none`; `none`; `none` |
| **Audience Ratings**: unique viewers, minutes watched, 30-second views, reach/frequency and TV-like GRP/TRP ([T5]) | Commercial teams need standardized attention and reach, not subscriber proxies | **D03 - EXTERNAL_DATA_REQUIRED.** No comparable measurement exists | Validated cross-platform audience measurement dataset | Do not estimate watch time or unique reach, and never relabel views/subscribers as audience/reach ([Y2]) | **P3.** Do not design KPI cards until a real measurement contract and methodology are selected | `none`; `none`; `none`; `none` |
| **Consumer Insights**: shopping affinity, market share, website visits and search behavior tied to viewership ([T9]) | Revenue teams want to connect content exposure with downstream behavior | **D04 - EXTERNAL_DATA_REQUIRED.** Not implemented | Lawfully sourced commerce/browser/search behavioral panels and usage rights | These are not YouTube API metrics; any future adjacent presentation must clearly separate sources and comply with privacy/consent terms ([Y1], [Y2]) | **P3.** Keep outside the roadmap until a concrete provider and newsroom revenue use case exist | `none`; `none`; `none`; `none` |
| **DealMaker** sponsored-video, partnership and campaign benchmark data ([T10]) | Commercial teams want partner history and realistic campaign expectations | **D05 - EXTERNAL_DATA_REQUIRED.** Public metadata is insufficient and no sponsorship dataset exists | Licensed sponsorship/campaign dataset or explicit first-party campaign records | Do not infer sponsorship, paid views, CPM or financial performance from public YouTube data ([Y2]); approved financial projections have special amendment rules ([Y3]) | **P3.** Require a data contract before designing the workflow | `none`; `none`; `none`; `none` |
| Multi-platform standardized intelligence across YouTube, Facebook, Instagram, Twitch and others ([T1]) | A newsroom wants one operating view across distribution platforms | **D06 - EXTERNAL_DATA_REQUIRED.** The product is YouTube-only today | Official/licensed adapter and normalized contract for each platform | Each source retains its own terms, retention and provenance; unlike metrics must not be presented as equivalent without methodology | **P2/P3.** Add one lawful platform at a time after the YouTube production baseline is stable | `partial`; `none`; `none`; `none` |

## Public-research disposition for requested enterprise families

- **Alerts:** No current official public Tubular page reviewed on 13 August 2026 verified a
  product alert inbox, alert-delivery contract, or alert-management workflow. This matrix makes
  no Tubular alert-parity claim. Newsroom Editorial Intelligence's derived alerts remain `B11 -
  APPROVAL_GATED`; a distinct usable operational inbox is `E15 - FUTURE`.
- **SSO / enterprise workflows:** No current official public Tubular page reviewed on 13 August
  2026 verified an SSO protocol, identity-provider contract, or role/permission model. This matrix
  makes no Tubular SSO or enterprise-identity parity claim. Newsroom Editorial Intelligence SSO
  remains `E11 - FUTURE`.

## What to emulate and what not to claim

### Useful product principles to emulate

- Entity-first navigation: channel/creator to uploads, reports and evidence.
- A manager-readable summary above analyst-grade filters and tables.
- Coordinated chart/table selection and explicit time windows.
- Saved working sets, repeatable delivery and progressive disclosure.
- Charts that answer a named newsroom question rather than decorate a page.

### Claims the current product must not make

- "Tubular parity," "same data," "same reach," "same audience," or "same ratings."
- Market-scale discovery when only configured channels are collected.
- Audience, demographic, affinity, watch-time, reach, sponsorship or commerce estimates from
  public YouTube metadata.
- A content taxonomy, trend, opportunity, score, forecast, ranking or recommendation while the
  relevant external derived-metrics approval remains false.
- Cross-platform equivalence before per-platform data contracts and methodology exist.

## Official source register

Tubular sources were reviewed on 13 August 2026:

- **[T1]** [Tubular Intelligence](https://tubularlabs.com/products/tubular-intelligence/) -
  Video Intelligence, Trending, Video Ratings, ContentGraph, audience and creator solutions,
  reports/dashboards/CSV and Direct Connect.
- **[T2]** [Tubular Viewpoint](https://tubularlabs.com/products/tubular-viewpoint/) - My Content
  Performance, My Audience, Competitive and Explore.
- **[T3]** [Tubular Trending](https://tubularlabs.com/trending/) - velocity, time frames,
  search/filtering and top videos.
- **[T4]** [Tubular ContentGraph](https://tubularlabs.com/contentgraph/) - proprietary
  machine-learning categories, topics and creator portfolios.
- **[T5]** [Tubular Audience Ratings](https://tubularlabs.com/products/audience-ratings/) -
  unique viewers, minutes watched, 30-second views and audience measurement.
- **[T6]** [Tubular Social Video Listening](https://tubularlabs.com/solutions/social-video-listening/) -
  broad query/listening workflows described by Tubular.
- **[T7]** [Tubular API](https://tubularlabs.com/resources/tubular-api/) - API, BI and scheduled
  data-delivery positioning.
- **[T8]** [Tubular contextual insights announcement](https://tubularlabs.com/?p=25954) -
  in-product contextual insight panels.
- **[T9]** [Tubular Consumer Insights](https://tubularlabs.com/products/consumer-insights) -
  commerce, website and search behavior connected to social-video viewership.
- **[T10]** [Tubular DealMaker](https://tubularlabs.com/products/dealmaker/) - sponsored-video,
  campaign and partnership performance.
- **[T11]** [Tubular products overview](https://tubularlabs.com/products/) - product-family scope.
- **[T12]** [Tubular citation guidelines](https://tubularlabs.com/privacy/tubular-labs-citations-guidelines/) -
  attribution expectations for Tubular-sourced materials.
- **[T13]** [Tubular Influencer Identification](https://tubularlabs.com/solutions/influencer-identification/) -
  public positioning for broad creator discovery, filtering, audience overlap, sponsored-history
  evaluation and reporting.

YouTube sources were reviewed on 13 August 2026; the official text remains authoritative:

- **[Y1]** [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- **[Y2]** [Complying with YouTube's Developer Policies](https://developers.google.com/youtube/terms/developer-policies-guide)
- **[Y3]** [Additional policies for derived metrics and data storage](https://developers.google.com/youtube/terms/derived-metrics-policy)
- **[Y4]** [Required Minimum Functionality](https://developers.google.com/youtube/terms/required-minimum-functionality)
- **[Y5]** [Policy revision history](https://developers.google.com/youtube/terms/revision-history)

This matrix is engineering/product analysis, not legal advice and not evidence of YouTube
approval. It should be revalidated immediately before any audit submission or activation of an
`APPROVAL_GATED` capability.
