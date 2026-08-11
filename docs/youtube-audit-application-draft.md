# YouTube API Services audit application draft

Status: safe submission template only; not submitted.

Prepared against the form and policies available on 12 August 2026.

API client: **Newsroom Editorial Intelligence**.

Applicant basis: **individual user**.

Product status: independent prototype/product. It is not owned, sponsored,
endorsed, or commissioned by Gourmet News Network, any configured newsroom,
Google, or YouTube.

This file deliberately contains no password, API key, OAuth secret, private
address, phone number, personal email address, or Google Cloud identifier. Fill
private answers directly in the submission session or in an access-controlled
worksheet outside Git.

## Source of truth and confidence key

Current official sources:

- [Audit and quota extension form](https://support.google.com/youtube/contact/yt_api_form?hl=en-GB)
- [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [Complying with YouTube's Developer Policies](https://developers.google.com/youtube/terms/developer-policies-guide)
- [Additional policies for derived metrics and data storage](https://developers.google.com/youtube/terms/derived-metrics-policy)
- [YouTube API Services Terms of Service](https://developers.google.com/youtube/terms/api-services-terms-of-service)
- [Required Minimum Functionality](https://developers.google.com/youtube/terms/required-minimum-functionality)
- [Branding Guidelines](https://developers.google.com/youtube/terms/branding-guidelines)
- [Current quota calculator](https://developers.google.com/youtube/v3/determine_quota_cost)

Confidence labels mean:

- **VERIFIED**: supported by current code, repository documentation, an explicit
  fact supplied for this milestone, or the cited official source.
- **NEEDS USER INPUT**: a personal, commercial, legal, relationship, consent, or
  submission decision that the repository cannot establish.
- **NEEDS DEPLOYMENT INFO**: depends on the eventual HTTPS reviewer deployment.
- **NEEDS GOOGLE CLOUD INFO**: must be copied from the exact Google Cloud project
  and its current quota/credential configuration without exposing a secret.

## Section 1: Request type

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| Select the reason for your request | **[USER MUST PROVIDE]** whether YouTube requested a re-audit. If no re-audit was requested, ask YouTube support which first-option route to use for an initial Analytics & Reporting amendment request while retaining default quota. Do not select “keep current quota (requested to complete re-audit)” unless that statement is true. | The current form offers only “Complete a compliance audit to request additional quota” and “Complete a compliance audit to keep current quota (requested to complete re-audit).” Section 5 separately permits “No change/Default quota.” The current derived-metrics policy directs Analytics & Reporting applicants to this form. The quota model below does not justify extra quota for the five-channel pilot. | **NEEDS USER INPUT** |

This wording conflict should not be hidden. If YouTube confirms that the first
option is the correct initial-audit route, select it and still choose **No
change/Default quota (10K quota points)** in Section 5.

## Section 2: Organisation and contact information

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| Are you applying? | As an individual user. | Explicit milestone instruction. | **VERIFIED** |
| Your full legal name | **[USER MUST PROVIDE]** | The repository cannot establish legal identity. | **NEEDS USER INPUT** |
| Your organisation's legal name | `self` | The form explicitly instructs individual applicants to write `self`. | **VERIFIED** |
| Parent company name (if applicable) | `self` | The applicant is an individual and the product is independent. Confirm this remains legally accurate at submission. | **VERIFIED** |
| Your organisation's primary website | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended structure: `https://<DOMAIN>/`. | The form requires HTTPS. No public domain has been selected or deployed. | **NEEDS DEPLOYMENT INFO** |
| Country | **[USER MUST PROVIDE]** | Personal/legal contact fact; do not infer from the local timezone. | **NEEDS USER INPUT** |
| Street address | **[USER MUST PROVIDE]** | Private contact detail; never commit it. | **NEEDS USER INPUT** |
| City | **[USER MUST PROVIDE]** | Private contact detail; never commit it. | **NEEDS USER INPUT** |
| State/province/county/region | **[USER MUST PROVIDE]** | Private contact detail; never commit it. | **NEEDS USER INPUT** |
| Postcode | **[USER MUST PROVIDE]** | Private contact detail; never commit it. | **NEEDS USER INPUT** |
| Category | **[USER MUST PROVIDE]** the closest option shown by the live form. If no accurate newsroom-software option exists, use `Other` and specify `Independent newsroom analytics and reporting software`. | The live category choices are rendered by the form's selector and are not enumerated in its public page text. Product purpose is supported by `README.md:1` and `docs/product-scope.md:5`. | **NEEDS USER INPUT** |
| Please specify “Other” business vertical | Conditional answer: `Independent newsroom analytics and reporting software`. Otherwise leave blank. | Same product evidence as above. | **VERIFIED** if `Other` is selected |
| Organisation size/type | Independent developer/sole trader. | Explicit individual-applicant basis; this option exists in the current form. | **VERIFIED** |
| Please specify “Other” business type | Leave blank. | `Independent developer/sole trader` is an exact form option. | **VERIFIED** |
| Primary contact - Name | **[USER MUST PROVIDE]** | Must be the real applicant/contact. | **NEEDS USER INPUT** |
| Primary contact - Email | **[USER MUST PROVIDE]** | Must be a real monitored address; do not commit it. | **NEEDS USER INPUT** |
| Primary technical contact | **[USER MUST PROVIDE]** Proposed: select `Same as primary contact (name and email)`, unless another real person will own technical correspondence. | This is a staffing/contact decision, not a code fact. | **NEEDS USER INPUT** |
| Technical contact - Name | Leave blank if “same as primary” is selected; otherwise **[USER MUST PROVIDE]**. | Conditional current-form field. | **NEEDS USER INPUT** |
| Technical contact - Email | Leave blank if “same as primary” is selected; otherwise **[USER MUST PROVIDE]**. | Conditional current-form field. | **NEEDS USER INPUT** |
| Primary business contact | **[USER MUST PROVIDE]** Proposed: select `Same as primary contact (name and email)`, unless another real person owns commercial discussions. | This is a staffing/contact decision, not a code fact. | **NEEDS USER INPUT** |
| Business contact - Name | Leave blank if “same as primary” is selected; otherwise **[USER MUST PROVIDE]**. | Conditional current-form field. | **NEEDS USER INPUT** |
| Business contact - Email | Leave blank if “same as primary” is selected; otherwise **[USER MUST PROVIDE]**. | Conditional current-form field. | **NEEDS USER INPUT** |

## Section 3: Business model and Google contacts

### Describe your organisation's work as it relates to YouTube

**Proposed answer (VERIFIED):**

> Newsroom Editorial Intelligence is an independent product prototype for
> newsroom and digital editorial teams. It monitors a user-selected set of
> public YouTube channels through the official YouTube Data API, records
> periodic channel and video observations, shows recent upload activity with
> collection freshness and source provenance, and creates structured
> stored-data reports. Its independent value is recurring collection and quota
> orchestration, reporting windows, freshness and missing-data handling,
> workspace and role controls, operational review workflows, immutable report
> lineage, and newsroom-oriented organization. The current pre-approval product
> shows raw YouTube metadata and statistics plus clearly labeled simple
> subtraction/division calculations. It does not scrape YouTube, download
> audiovisual content, retrieve comment text or captions, upload or modify
> YouTube content, or present itself as affiliated with a newsroom, Google, or
> YouTube.
>
> We are separately requesting acceptance of the Analytics & Reporting
> amendment for the explicitly disclosed derived features below. Automatic
> program matching, clip/full-show and custom content/event classification,
> topic analysis, advanced performance scores, cross-channel comparisons,
> recommendations, and advanced report/export sections remain fail-closed and
> unavailable unless YouTube accepts the use case and the deployment and
> workspace approval controls are all enabled. No approval is claimed today.

Repository evidence: public provider and field selection at
`apps/api/app/providers/youtube.py:338-355` and `:429-552`; scheduler at
`apps/api/app/services/scheduler.py:23-26` and `:174-226`; central external gate
at `apps/api/app/youtube_policy.py:14-44`; raw-only report at
`apps/api/app/services/stored_reports.py:692-835`; independent identity and
legal disclosures at `apps/web/src/components/public-legal.tsx:42-138`.

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| Who is your target audience? | Select `Media companies and broadcasters` and `Other`; specify `Newsroom and digital editorial teams`. Do not select advertiser, creator, general-public, or internal-company-only categories unless the actual launch plan changes. | `docs/product-scope.md:5-18`; the application is workspace-authenticated and newsroom-oriented. | **VERIFIED** |
| Please specify “Other” target audience | `Newsroom and digital editorial teams`. | Same evidence. | **VERIFIED** |
| How does your API client monetise or generate revenue? | **[USER MUST PROVIDE]**. Select only the model that is true at submission. The repository contains no billing or advertising implementation and must not be used to infer a business model. | No Stripe/billing/ad provider is implemented; `docs/product-scope.md` does not make a revenue claim. | **NEEDS USER INPUT** |
| Please specify “Other” revenue model | Conditional: **[USER MUST PROVIDE]**, otherwise leave blank. | Commercial fact unavailable in code. | **NEEDS USER INPUT** |
| If advertising was selected: do you sell advertisements or sponsorships on/within YouTube content or the embedded player? | Proposed `Not applicable` only if no advertising model is selected. If advertising will be used, **[USER MUST PROVIDE]** the truthful answer. | The current client has no embedded YouTube player and no advertising implementation (`rg` finds no YouTube embed/player integration in application code). | **NEEDS USER INPUT** |
| If yes, have you obtained prior written approval from YouTube? | Leave blank unless the preceding answer is yes. Never claim approval without the written approval. | No approval exists in the repository and this milestone expressly says not to claim one. | **NEEDS USER INPUT** |
| Do you currently have a designated Google Partner Manager or YouTube Partner Manager? | **[USER MUST PROVIDE]**. If none, select `No, I do not have a Google representative`. | A personal/external relationship cannot be inferred from the repository. | **NEEDS USER INPUT** |
| Representative name | Conditional **[USER MUST PROVIDE]**; otherwise leave blank. | Current-form conditional field. | **NEEDS USER INPUT** |
| Representative email | Conditional **[USER MUST PROVIDE]**; otherwise leave blank. | Current-form conditional field. | **NEEDS USER INPUT** |
| Team/division (if known) | Conditional **[USER MUST PROVIDE]**; otherwise leave blank. | Current-form conditional field. | **NEEDS USER INPUT** |
| Please specify the “Other” Google team | Conditional **[USER MUST PROVIDE]**; otherwise leave blank. | Current-form conditional field. | **NEEDS USER INPUT** |
| How did you first learn about the YouTube Data API? | **[USER MUST PROVIDE]** from the live selector; use the free-text field only if needed. | Personal history cannot be inferred. | **NEEDS USER INPUT** |
| Please specify how you learned about the API | Conditional **[USER MUST PROVIDE]**; otherwise leave blank. | Current-form conditional field. | **NEEDS USER INPUT** |
| Content owner ID(s) | Proposed: leave blank/not applicable. Before submission, confirm the applicant does not manage content through YouTube Content Manager. Do not enter configured public channel IDs here. | The application does not use CMS or `onBehalfOfContentOwner`; provider requests use `id` or `forHandle` (`apps/api/app/providers/youtube.py:338-355`). | **NEEDS USER INPUT** |
| Associated YouTube channel URL | Leave blank unless a real Content Owner ID is supplied. | Conditional current-form field; configured monitored channels are not evidence of CMS ownership. | **NEEDS USER INPUT** |
| Additional Content owner ID fields | Do not add fields unless real IDs exist. | One API client/project is planned; no CMS integration exists. | **NEEDS USER INPUT** |
| Google Ads customer ID(s) | Proposed: leave blank. Confirm the applicant does not manage third-party campaigns under an applicant-owned customer ID. | No Google Ads integration exists in the code. | **NEEDS USER INPUT** |
| Additional Google Ads customer ID fields | Do not add fields unless real IDs exist. | No Google Ads integration exists. | **NEEDS USER INPUT** |

## Section 4: API client overview and access information

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| API client name | `Newsroom Editorial Intelligence` | `README.md:1`, `apps/web/src/app/layout.tsx:11-16`, and `apps/api/app/main.py:64`. | **VERIFIED** |
| Does this API client name contain the word “YouTube”? | No. | The exact product name above does not contain the word. | **VERIFIED** |
| Primary access URL | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended structure: `https://app.<DOMAIN>/`. | No HTTPS staging site exists yet. | **NEEDS DEPLOYMENT INFO** |
| Privacy policy URL | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended structure: `https://<DOMAIN OR APP>/privacy`. | Route exists at `apps/web/src/app/privacy/page.tsx`; the final origin and public reachability require staging. | **NEEDS DEPLOYMENT INFO** |
| Terms of Service URL (optional) | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended structure: `https://<DOMAIN OR APP>/terms`. | Route exists at `apps/web/src/app/terms/page.tsx`; the final origin requires staging. | **NEEDS DEPLOYMENT INFO** |
| Is your API client publicly accessible? | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended answer: `Yes`. Do not select yes until the HTTPS URL is reachable by Google without VPN or local-network access. | The current repository is local; deployment is explicitly outside this milestone. | **NEEDS DEPLOYMENT INFO** |
| Demo account username or email | **[AVAILABLE AFTER STAGING DEPLOYMENT]**. Create a temporary reviewer account and transmit its email privately. Never commit it here. | `apps/api/app/cli.py:75-107` and `:161-220`; `docs/youtube-reviewer-walkthrough.md:27-55`. | **NEEDS DEPLOYMENT INFO** |
| Demo account password | **[AVAILABLE AFTER STAGING DEPLOYMENT]**. Generate through the hidden interactive prompt and transmit separately from the URL/email. Never commit it. | Same reviewer tooling; password is entered with `getpass` and stored only as a hash. | **NEEDS DEPLOYMENT INFO** |
| Login URL (if different from primary URL) | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Intended structure: `https://app.<DOMAIN>/login`. | Login route exists at `apps/web/src/app/login/page.tsx`. | **NEEDS DEPLOYMENT INFO** |
| Special instructions for access | **[AVAILABLE AFTER STAGING DEPLOYMENT]** Use the proposed reviewer instructions immediately below. Replace placeholders only in the private submission. | Reviewer walkthrough and fail-closed policy implementation. | **NEEDS DEPLOYMENT INFO** |
| Demo account credentials waiver acknowledgement | **[USER MUST PROVIDE]** by personally reading and checking the current waiver at submission. | This is a legal attestation, not an engineering fact. | **NEEDS USER INPUT** |

**Proposed special access instructions:**

> Sign in at the supplied login URL with the temporary reviewer account. The
> account is limited by an expiry and is provisioned in an isolated reviewer
> workspace with representative public API data. It can inspect all legally
> available pre-approval features, including raw dashboard, Competitors, Video
> Explorer, raw reports/CSV, collection freshness, provenance, quota health,
> legal pages, and the manually maintained Program Registry. Advanced
> approval-dependent functions are intentionally disabled and visibly
> unavailable; the account cannot bypass that external-approval gate. Please do
> not edit or delete sample records. Credentials will be revoked after review.

The current role model gives this temporary account `platform_admin` and that
role can make changes. Therefore the isolated workspace and written “do not
mutate” instruction are essential; this limitation is disclosed under reviewer
concerns below.

## Section 5: Use cases and quota extension details

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| How many project numbers are you adding? | `1` | Developer Policies require exactly one project per API client; the code uses one global project quota ledger (`apps/api/app/services/quota.py:107`). | **VERIFIED**, subject to Cloud confirmation |
| Project 1 - Google Cloud project number | **[USER MUST PROVIDE]** from Google Cloud directly in the form. Do not commit it here. | The repository intentionally contains no project number. | **NEEDS GOOGLE CLOUD INFO** |
| Project 1 - Use case category (or categories) | Select `Analytics and reporting`. Do not select upload/account management, tools for creators/advertisers, brand deals, copyright, education/research, hardware, or website/embed categories. | Current product monitors statistics and generates reports; it does not upload, mutate, embed, advertise, or perform rights management. `apps/api/app/providers/youtube.py:338-552`; `apps/api/app/services/stored_reports.py:692-835`. | **VERIFIED** |
| Project 1 - Others (please specify) | Leave blank unless the live form requires elaboration. If required: `Authenticated newsroom monitoring of selected public channels and stored-data reporting`. | Core use-case description above. | **VERIFIED** |
| Does this API client require users to sign in with their Google Account (OAuth 2.0)? | `No`. User access uses local application accounts; public monitoring uses a server-side API key. Optional read-only OAuth for a workspace's own channel analytics exists in code but is not required, is not part of the reviewer configuration, and must remain disabled until separately configured and evidenced. | Local login/session code at `apps/api/app/api/auth.py:89-177`; optional scopes at `apps/api/app/config.py:247-270`; optional Analytics endpoint at `apps/api/app/services/owned_analytics.py:19-32`. | **VERIFIED** |
| Agreement for additional derived metrics/data storage | **[USER MUST PROVIDE]** by reading and accepting the live amendment only when ready to request the disclosed Analytics & Reporting use case. Do not imply that checking it means YouTube has accepted the use case. | Current form and derived-metrics policy; gate remains false by default at `apps/api/app/config.py:320-338` and `apps/api/app/youtube_policy.py:14-44`. | **NEEDS USER INPUT** |
| Expected API usage volume | **[USER MUST PROVIDE]** by selecting the smallest live-form band that contains the modelled five-channel steady state of about **1,440 standard-bucket units/day**, with a capped first-day model up to about **1,930 units/day**. The current public HTML does not expose the dropdown choices, so choose only after viewing them. Label this estimate as modelled, not observed. | Quota model below. | **NEEDS USER INPUT** |
| Required evidence - Privacy policy screenshots | **[AVAILABLE AFTER STAGING DEPLOYMENT]** | Route/content exists, but the form requires deployment screenshots with the address bar. See evidence checklist. | **NEEDS DEPLOYMENT INFO** |
| Required evidence - Homepage screenshot showing privacy link and YouTube branding | **[AVAILABLE AFTER STAGING DEPLOYMENT]** | Authenticated app shell includes legal links and page-specific YouTube attribution (`apps/web/src/components/app-shell.tsx:311-325`, `:356-359`). Must be visually verified at the final origin. | **NEEDS DEPLOYMENT INFO** |
| Required evidence - Terms of Service documentation | **[AVAILABLE AFTER STAGING DEPLOYMENT]** | Terms route/content exists; final URL and rendered capture are pending. | **NEEDS DEPLOYMENT INFO** |
| Conditional evidence - OAuth flow screenshots | Not applicable for the proposed `No` OAuth answer and reviewer configuration. If optional owned-channel OAuth is later enabled for this submission, change the answer to match reality and supply consent, scopes, connection, revocation, and deletion evidence. | OAuth is optional and currently not required. | **VERIFIED** for the proposed reviewer scope |
| Conditional evidence - Upload interface screenshots | Not applicable. | No YouTube upload method or UI exists. | **VERIFIED** |
| Conditional evidence - Player/embed screenshots | Not applicable. | No embedded YouTube player exists; the product links to YouTube source pages. | **VERIFIED** |
| Conditional evidence - Dashboard/feature screenshots | **[AVAILABLE AFTER STAGING DEPLOYMENT]** | Analytics and reporting is selected. See the exact screenshot plan in `docs/youtube-audit-evidence-checklist.md`. | **NEEDS DEPLOYMENT INFO** |
| Select endpoints planned for Project 1 | Select only `youtube.channels.list`, `youtube.playlistItems.list`, and `youtube.videos.list`. Leave every other endpoint unselected, including `youtube.search.list` and `youtube.videos.insert`. | Exact provider calls at `apps/api/app/providers/youtube.py:338-355`, `:429-448`, and `:529-552`; repository-wide search finds no routine `search.list` provider call. | **VERIFIED** |
| What total quota are you requesting for Project 1? | `No change/Default quota (10K quota points)`. | Five-channel pilot model below; application default at `apps/api/app/config.py:109-117`. | **VERIFIED** as a modelled recommendation |
| Above-default total per day quota | Leave blank/not applicable. | No additional standard-bucket quota is justified for the initial pilot. | **VERIFIED** |
| Above-default peak per minute quota | Leave blank/not applicable. | Only required if above-default quota is selected. Measured peak traffic is not available. | **VERIFIED** |
| Above-default detailed justification | Leave blank/not applicable. | No above-default request is proposed. | **VERIFIED** |
| `youtube.search.list` separate quota - total/day, peak/min, justification | Leave all blank; do not select the endpoint. | Routine tracking does not use `search.list`; `docs/youtube-collection.md:75`. | **VERIFIED** |
| `youtube.videos.insert` separate quota - total/day, peak/min, justification | Leave all blank; do not select the endpoint. | Product performs no uploads or write actions. | **VERIFIED** |
| Project 2 through Project 10 repeated fields | Not displayed/not applicable because project count is `1`. Do not add unrelated projects to this form or shard quota. | One-project-per-client policy; `docs/quota-budget.md:5-7`. | **VERIFIED** |

The current form says feature-specific questions may dynamically expand after a
use case and expected-volume selection. Those dynamic labels are not present in
the public page source. If new Analytics & Reporting questions appear in the
signed-in form, copy their exact wording into a private worksheet and answer
them from the disclosures below; do not improvise or omit them.

## Proposed Analytics & Reporting disclosure

**Proposed umbrella answer:**

> We request acceptance of the Analytics & Reporting amendment for the specific
> future features listed below. They analyze public YouTube Data API fields for
> authenticated newsroom users and add newsroom organization, not official
> YouTube classifications or recommendations. Every application-created result
> will be labeled as independently generated and not supplied or approved by
> YouTube. These features are currently disabled by a deny-by-default external
> approval predicate, deployment flags, and per-workspace acceptance. Internal
> configuration alone does not represent YouTube approval. We will not enable a
> disclosed feature until YouTube accepts the applicable use case; material new
> uses will be submitted before activation.

| Intended derived feature | API inputs and method | User-facing output and purpose | Cross-channel/content-owner scope | Retention intent | Current state and explicit question for YouTube |
|---|---|---|---|---|---|
| Automatic program matching | Video title, publication time, duration, uploads/official-playlist membership, plus user-maintained program aliases, schedules, and deterministic rules. | Suggested/matched newsroom program, confidence/evidence, and an editorial review item; organizes uploads under a manually maintained Program Registry. | Matching is constrained to programs configured for the same monitored channel; later reports may aggregate matched programs across selected channels. | Keep the derived mapping only as long as approved and necessary, at most 36 months if eligible. Never preserve source titles/descriptions inside mapping evidence beyond their applicable 30-day refresh/deletion period. | Disabled pending approval (`collection.py:793-797`). **Please explicitly confirm that this additive deterministic mapping qualifies under content categorization/tagging and may feed authenticated reports.** |
| Clip/full-show classification | Program match, video title, duration, publication/schedule window, playlist membership, and user-approved rules. | Independently created `clip`, `full program`, `unknown`, or `excluded` label and review suggestion for newsroom organization. It does not replace YouTube's category. | Per video and its same-channel Program Registry; later aggregate report sections may span selected channels. | Same bounded derived-record intent; source metadata remains on the 30-day refresh/deletion lifecycle. | Disabled pending approval (`upload_classification.py:174-257`; collection gate at `collection.py:793-797`). **Please confirm this content-type inference is acceptable as additive categorization.** |
| Custom format and event typing | `snippet.liveBroadcastContent`, `liveStreamingDetails`, title, description, tags, duration, thumbnails, and timestamps. Raw lifecycle fields remain separately displayed without inference. | Independently created Short/standard format and livestream/Premiere/custom event-type labels, with uncertainty/review state. | Per video; no audience or sensitive-trait inference. | Same bounded derived-record intent. Raw metadata still follows the 30-day rule. | Provider classification executes only when externally approved (`youtube.py:627-639`), and persistence strips it otherwise (`collection.py:628-670`). **Please confirm Short/standard and custom livestream/Premiere typing are permitted additive categorization.** |
| Topic grouping and topic intelligence | Video titles, descriptions, tags, category ID, publication data, and possibly later approved deterministic/ML analysis. | Application-created topical tags, topic timelines, coverage density, and newsroom groupings clearly distinguished from YouTube categories. | May group videos from multiple selected public channels/content owners inside one private workspace. | Derived topic links/aggregates only as accepted, at most 36 months if eligible; source text remains refresh/delete within 30 days. | Automatic topic creation is gated (`collection.py:802-812`); AI flags default false and no model provider is implemented. **Please confirm cross-channel additive newsroom topic grouping and its report/export use.** |
| Additional performance calculations | Timestamped public view/like/comment/subscriber observations and publication time. Simple arithmetic movement remains in the current raw product. Future formulas may include velocity, acceleration, comparable-age ratios, percentiles, custom scores, momentum labels, and outlier flags. | Clearly labeled independent metrics used to prioritize editorial review and explain observation changes; never presented as YouTube metrics, unique reach, watch time, or revenue. | Some comparisons use the same channel's historical uploads; explicitly approved views may compare selected channels/content owners. | Statistical observations and approved derived metrics up to 36 calendar months only after acceptance and only if implemented; current public-stat retention remains at most 30 days. | Advanced calculations and their sorts/filters are gated (`videos.py:129-158`; `collection.py:802-877`). **Please confirm the named formulas/labels and comparable-age/cross-channel contexts.** |
| Cross-channel comparisons and aggregations | Public channel/video statistics and approved derived metrics for channels deliberately selected by the workspace. | Authenticated comparison tables, historical analysis, and rankings for newsroom planning. No “war,” “battle,” harassment, brigading, or creator-rivalry framing; the set is not represented as all of YouTube. | Yes, across public channels/content owners. | Public statistical observations and approved derived metrics up to 36 months only after acceptance; metadata 30 days. | Competitive rankings/scoreboards are absent pre-approval. **Please explicitly approve private cross-channel comparison, ranking, and export/report presentation.** |
| Recommendations, alerts, and operational intelligence | Approved performance metrics, topic groupings, classifications, selected-channel activity, and human newsroom settings. | Evidence-linked review alerts and proposed newsroom actions. They do not publish to YouTube, automate editorial decisions, or claim YouTube endorsement. | May use evidence across selected channels/content owners. | Retain the approved derived evidence only as necessary and within the accepted period; redact/delete embedded source metadata on its shorter lifecycle. | Generation and presentation are gated; AI phrasing defaults false. **Please confirm evidence-linked recommendations/alerts are within the accepted Analytics & Reporting use case.** |
| Advanced HTML/CSV reports and future Excel export | Stored raw fields, approved derived fields, timestamps, provenance, and report-window configuration. Report/export generation makes zero additional provider calls. | Private newsroom reports and exports containing approved classifications, comparisons, scores, and recommendations with independent-source labels. | Potentially yes, for selected monitored channels. | Report/artifact copies inherit field-level retention; expired source data triggers report redaction and deletion of managed files. | Only a pre-approval raw-only HTML/CSV path is available now; XLSX returns controlled unavailable status (`report_xlsx.py:10-42`). **Please confirm accepted derived data may appear in authenticated reports/CSV/future XLSX under the same labels and retention controls.** |
| Future AI/ML-assisted analysis | Only the disclosed API metadata/statistics and user-supplied newsroom data, with a separately reviewed provider and data flow. | Possible assisted topic grouping, classification, or wording of already evidenced recommendations; no protected-trait profiling, surveillance, or autonomous publishing. | Could include the selected cross-channel set only if approved. | No retention claim until a provider, contract, and exact data lifecycle are separately reviewed. | Not implemented; all AI flags default false (`config.py:337-363`). **This is disclosed as future scope only; we will notify YouTube and seek approval before any materially new AI/ML use.** |

The request does **not** include financial projections, viewer sentiment,
demographic/audience inference, political/religious/health or other sensitive
inference, brand-safety claims, unique reach, competitor watch time, competitor
retention, audiovisual downloads, captions, comment text, user profiling, or
write actions.

## Data storage and retention disclosure

### Current pre-approval behavior

- Public channel/video metadata and public statistics are configured for no more
  than 30 days before refresh, redaction, or deletion. The root deployment
  example uses a 28-day metadata refresh target and 30-day metadata/statistics
  retention; validated overrides cannot exceed 30 days
  (`config.py:363-380`, `retention.py:122-146`).
- The daily retention job deletes expired public video/channel statistic
  snapshots, deletes expired playlist memberships and derived rows, redacts
  stale channel/video metadata, redacts affected stored report payloads, and
  deletes report files only when they resolve inside the configured owned report
  storage root (`retention.py:681-981`).
- Manual imports that copy YouTube data are marked as public-import data and use
  the same retention classification (`retention.py:149-167`); a manual copy is
  not a retention bypass.
- Raw report/CSV snapshots inherit source-field retention. Report generation
  makes zero provider calls and expired managed artifacts are redacted/deleted.
- Advanced derived analytics are deny-by-default. Approval requires the external
  deployment boolean, advanced flag, deployment acceptance timestamp, and
  per-workspace acceptance (`youtube_policy.py:14-44`). An internal checkbox or
  date alone is insufficient.
- Optional Authorized Data is separate: read-only OAuth scopes are
  `yt-analytics.readonly` and `youtube.readonly`; access tokens are encrypted,
  authorization is periodically rechecked at no more than 30 days, and an
  explicit purge removes authorized snapshots, credentials, and affected
  reports (`config.py:263-270`; `retention.py:1000-1086`). OAuth is not required
  or enabled for the proposed reviewer environment.

Current limitation to disclose: metadata redaction retains stable database
identity and operational linkage, including canonical YouTube video/channel IDs
and first-seen timestamps, while names, titles, descriptions, tags, thumbnails,
category, duration, lifecycle fields, uploads playlist, and cursor are removed
(`retention.py:395-437`). Before submission, obtain a field-level policy basis
for retained identifiers or implement a broader deletion path. Also verify
backup expiry and any artifact outside `REPORT_STORAGE_PATH`; the worker warns
but cannot delete an unmanaged external copy.

### Intended behavior only after accepted Analytics & Reporting use

- Store public values from statistical endpoints (views, likes, comment counts,
  subscriber count, channel total views/video count) and accepted derived
  metrics for no more than **36 calendar months**, but only after YouTube accepts
  the disclosed use case and code/configuration is deliberately changed and
  verified. The current code does not enable this extended public-stat window.
- Keep titles, channel/creator names, descriptions, tags, thumbnails, category
  and other non-statistical metadata on the 30-day refresh/deletion lifecycle.
  Do not embed those fields indefinitely in reports, exports, derived evidence,
  backups, or review records.
- Treat 36 months as a maximum, not a default entitlement, and apply the shorter
  lifecycle whenever the accepted use case or necessity does not support the
  longer period.
- Keep Authorized Data governed by active user consent and its separate
  revocation/deletion lifecycle; do not use the public-data amendment as a
  substitute for authorization.

This distinction follows the current additional policy: accepted clients may
retain statistical endpoint data and accepted derived metrics for up to 36
months, while titles, creator names, descriptions, and comment text remain under
the 30-day refresh/deletion rule.

## Current API methods and collection behavior

The public collector sends server-side, read-only HTTPS requests to
`https://www.googleapis.com/youtube/v3`. It does not use scraping, browser
cookies, `search.list`, write methods, or multiple projects to evade quota.

| Method | Current purpose and fields | Call pattern/cadence | Current official cost |
|---|---|---|---:|
| `channels.list` | Resolves an ID or handle and retrieves channel ID/etag, title, description, custom URL/handle, country, default language, thumbnails, uploads-playlist ID, subscriber count, total views, video count, and hidden-subscriber flag. | Normally one call per active channel on each 15-minute collection cycle for channel statistics; also needed if an uploads playlist is missing. `maxResults=1`. | 1 unit/call |
| `playlistItems.list` | Walks the resolved uploads playlist for video IDs, playlist-item etag, title, description, publication time, and thumbnails. | Starts at the newest page each 15-minute discovery cycle, `maxResults=50`; stops at the stored boundary. Initial import allows 4 pages normally, a requested historical import up to 50, and incremental backlog recovery grows from 10 to 50 pages. Every additional page is another call. | 1 unit/call |
| `videos.list` | Retrieves batches of up to 50 IDs with snippet, content details, public statistics, status and live-stream details: title, description, publication time, tags, category ID, default language, thumbnails, raw `liveBroadcastContent`, duration, views, likes, comments, scheduled/actual start/end, concurrent viewers, upload status, and privacy status. | At least one batch for a normal non-empty newest playlist page; more batches when playlist traversal or age-tier-due IDs exceed 50. Recent videos are due at 15 minutes (<6h), 30 minutes (6-24h), and 120 minutes (24-48h); older completed videos leave the automatic horizon. Upcoming/in-progress raw lifecycle records remain on the 15-minute tier. | 1 unit/call |

The corresponding stored raw inventory is narrower than the requested field
mask:

- Channel rows store the canonical channel ID, title/name, handle/custom URL,
  one default thumbnail URL, description, uploads-playlist ID, country, default
  language, refresh/cursor state and provenance. Channel snapshots store the
  public subscriber, total-view and video counts; a hidden subscriber count is
  stored as `null`, not zero. The requested channel etag and
  `hiddenSubscriberCount` boolean are not persisted as standalone fields.
- Video rows store the canonical video ID, title, description, tags, category
  ID, publication time, duration seconds, thumbnail map, default language,
  availability, metadata refresh/hash, provenance, provider item etag and raw
  lifecycle payload. Raw lifecycle includes `liveBroadcastContent`, scheduled
  start, actual start/end and concurrent viewers when returned. Video snapshots
  store observed-at time, views, likes, comments and concurrent viewers when
  available; missing/hidden values remain `null`.
- Operational rows store collection jobs, endpoint request/units, cursor and
  freshness timestamps. They do not store the API key in a model or return it to
  the browser.

Sources: implementation at `apps/api/app/providers/youtube.py:25-50`,
`:338-355`, `:404-552`; cadence at
`apps/api/app/services/scheduler.py:23-26`, `:174-226` and
`apps/api/app/services/collection.py:211-335`; official costs at the
[quota calculator](https://developers.google.com/youtube/v3/determine_quota_cost),
[channels.list](https://developers.google.com/youtube/v3/docs/channels/list),
[playlistItems.list](https://developers.google.com/youtube/v3/docs/playlistItems/list),
and [videos.list](https://developers.google.com/youtube/v3/docs/videos/list).
The current calculator (updated 1 June 2026) assigns 1 unit to each method,
provides 10,000 daily units for the combined “other endpoints” bucket, and resets
at midnight Pacific Time. Retries and every page request also cost quota.

### Modelled quota, not observed production traffic

Assumptions:

1. 96 quarter-hour cycles per day.
2. Normal active non-empty channel cycle: one `channels.list`, one newest-page
   `playlistItems.list`, and one `videos.list` batch = 3 units/channel/cycle.
3. A deliberately conservative first-day ceiling models one capped initial
   cycle as 1 channel request + 50 playlist pages + 50 video batches = 101 units
   per channel, followed by 95 normal cycles. A 24-hour lookback usually stops
   much sooner; this is not a traffic observation.
4. Retries, exceptional backlogs, and more than 50 separately due videos add
   calls. The application reserves 20% of its configured 10,000-unit budget for
   discovery/retry/emergency classes, leaving 8,000 ordinary units.

| Active channels | Modelled steady/day | Conservative capped first day | Fits Google's 10K standard bucket? | Fits 8K ordinary application budget? |
|---:|---:|---:|---|---|
| 5 | 1,440 | 1,930 | Yes | Yes |
| 10 | 2,880 | 3,860 | Yes | Yes |
| 25 | 7,200 | 9,650 | Steady yes; capped first day has little headroom | Steady yes; capped first day may defer ordinary work |
| 50 | 14,400 | 19,300 | No at current cadence | No |

**Recommendation:** request **no additional quota** for the initial five-channel
pilot. Measure real endpoint counts and peak-per-minute usage in the eventual
Google Cloud project before seeking an increase. Ten channels also fit the
model. Twenty-five is close enough to the application's protected reserve that
rollout/backfill needs deliberate staging. Fifty channels require cadence/request
optimization or a later evidence-backed extension; do not request a large
arbitrary quota now.

The exact measured current allocation, usage graphs, and peak request rate are
**NEEDS GOOGLE CLOUD INFO**. The application's own quota ledger is an operational
guardrail, not Google billing reconciliation: a database transaction rollback
can roll back its ledger row (`docs/quota-budget.md:24-35`).

## Section 6: Additional evidence and documentation requirements

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| Evidence quality standards | Capture at least 1280x720, readable text, browser address bar visible, and descriptive filenames. Keep each upload below 10 MB and follow the live uploader's one-file instruction. | Current form Section 6. | **VERIFIED** |
| Architecture diagram (optional but recommended) | **[AVAILABLE AFTER STAGING DEPLOYMENT]**. Prepare a sanitized diagram showing browser -> web/API -> tenant database/report storage -> server-side YouTube Data API, plus scheduler/worker and quota/retention boundaries. No secrets or private hostnames. | Architecture components exist in the repository; actual deployment does not. | **NEEDS DEPLOYMENT INFO** |
| User flow diagrams (optional but recommended) | **[AVAILABLE AFTER STAGING DEPLOYMENT]**. Include reviewer login, raw collection/view/report path, deletion request, and visibly gated advanced path. | Current reviewer walkthrough and routes. | **NEEDS DEPLOYMENT INFO** |
| Other supporting materials (optional) | Upload a concise PDF containing endpoint/cadence table, quota model, retention matrix, derived-feature disclosure, and reviewer route map. Do not upload this Git template without replacing deployment placeholders in a private copy. | This draft and the paired evidence checklist. | **NEEDS DEPLOYMENT INFO** |

See `docs/youtube-audit-evidence-checklist.md` for the exact safe collection and
screenshot plan.

## Section 7: Attestations and submission

Every checkbox is a personal/legal attestation. Code cannot make it on the
applicant's behalf.

| Current field/question | Proposed answer | Evidence | Confidence |
|---|---|---|---|
| YouTube API Services Terms of Service acknowledgement | **[USER MUST PROVIDE]** after reading the live terms. | Current form requires it. | **NEEDS USER INPUT** |
| Google Privacy Policy acknowledgement | **[USER MUST PROVIDE]** after reading the live policy. | Current form requires it. | **NEEDS USER INPUT** |
| Developer policies/change-notification acknowledgement | **[USER MUST PROVIDE]**. Accept only if prepared to track changes, notify YouTube of use-case changes, and seek approval before continuing a changed use. | Current form requires it; repository docs are not a substitute. | **NEEDS USER INPUT** |
| Termination understanding | **[USER MUST PROVIDE]** after reading the live statement. | Current form requires it. | **NEEDS USER INPUT** |
| Demo account terms waiver (if applicable) | **[USER MUST PROVIDE]** when reviewer credentials are supplied. | Current form requires it when applicable. | **NEEDS USER INPUT** |
| Accuracy of information/truthfulness | **[USER MUST PROVIDE]** only after replacing all placeholders, rechecking the deployed build, and verifying Google Cloud data. | Current form requires true, complete, accurate answers. | **NEEDS USER INPUT** |
| Consent to processing submission data, including automated/LLM systems | **[USER MUST PROVIDE]** after reading the live consent. | Current form requires it. | **NEEDS USER INPUT** |
| Support recording consent | **[USER MUST PROVIDE]** after reading the live consent. | Current form requires it. | **NEEDS USER INPUT** |
| Submit | Do not submit from this milestone. Submit only after every blocker below is closed and the user performs the attestations. | Explicit milestone restriction. | **VERIFIED** |

## Verified current application inventory

- **Collection and provenance:** official Data API public provider, explicit
  `YouTube Public Data API` provenance, canonical IDs, periodic snapshots,
  collection jobs and per-endpoint usage. No public web scraping or media
  download (`docs/compliance.md:3-22`).
- **Scheduling:** one centralized quarter-hour planner in `Asia/Karachi`; it
  enqueues durable jobs and workers perform provider calls. The web process does
  not start the scheduler (`docs/youtube-collection.md:115-157`).
- **Authentication:** local application account, password hash, HTTP-only session
  cookie, CSRF cookie/header, role checks, session revocation, legal-notice
  acceptance, and access expiry (`models.py:90-124`, `security.py:40-159`,
  `api/auth.py:89-177`).
- **Tenant/workspace isolation:** channel, report, topic, recommendation,
  collection and administration queries are scoped by authenticated
  `organization_id`; reports additionally validate selected channels belong to
  the same organization (`stored_reports.py:680-688`).
- **Reviewer tooling:** hidden interactive password, expiry, reset, immediate
  expiry/revocation and session invalidation; account must be created only in an
  isolated deployed reviewer workspace (`cli.py:75-107`, `:161-282`).
- **Current report:** immutable stored snapshot, regeneration lineage, raw-only
  HTML/print and CSV, source links, timestamps/freshness, raw statistics and
  simple observation movement, zero provider calls at generation. Pre-approval
  reports exclude program, format, event-type, topic, ranking, score and
  recommendation fields (`stored_reports.py:692-835`, `:1133-1364`,
  `:1438-1514`).
- **Video Explorer CSV:** raw metadata/statistics/lifecycle, source provenance,
  and clearly labeled arithmetic observation values remain. Derived filters
  return 409 and derived headers are omitted before approval
  (`api/videos.py:133-158`, `:1063-1307`).
- **XLSX:** not available. The UI reports it disabled and the endpoint returns a
  controlled error because the approved spreadsheet runtime is unavailable
  (`services/report_xlsx.py:10-42`). Do not tell a reviewer that Excel works.
- **Privacy/Terms/deletion:** public routes describe actual data, 30-day public
  lifecycle, independent identity, optional OAuth boundary, seven-day verified
  deletion-request target, Google Privacy link and YouTube Terms link
  (`public-legal.tsx:42-240`). A real monitored operator email is still required.
- **Attribution:** an official, unmodified Developed with YouTube image links to
  YouTube on pages with API presence; raw and independent values are explicitly
  distinguished (`youtube-attribution.tsx:1-40`).
- **Optional OAuth:** not required for public monitoring. If configured later,
  it is read-only and first-party-only, and retrieves bounded daily video rows
  for owned channels from the YouTube Analytics API. It does not collect
  impressions, CTR or revenue (`owned_analytics.py:19-32`, `:265-328`).
- **Optional non-Data-API endpoint:** when and only when that OAuth path is
  configured and manually invoked, the service calls
  `GET https://youtubeanalytics.googleapis.com/v2/reports` (YouTube Analytics
  `reports.query`) for at most 50 locally known owned-channel videos and a
  1-28-day window. It requests `day,video` dimensions and estimated minutes
  watched, average view duration/percentage, subscribers gained/lost. These are
  not public competitor calls and are not included in the Data API quota table
  or proposed reviewer configuration. OAuth authorization also uses Google's
  standard authorization, token and revocation endpoints; they are not YouTube
  Data API methods.
- **Required Minimum Functionality:** no embedded player, upload, comment action,
  playlist mutation or other YouTube write feature is implemented, so the
  feature-specific player/write minimums are not represented as current
  capabilities. Source records link back to YouTube.

## Potential Reviewer Concerns

| Concern | Why a reviewer may object | Current mitigation | Status before submission | Explicitly disclose? |
|---|---|---|---|---|
| Form route versus no quota increase | Section 1's initial-audit option says “request additional quota,” but the model supports retaining 10K. | Section 5 recommends no change and this draft avoids pretending a re-audit was requested. | Obtain routing confirmation or a real re-audit instruction. | Yes |
| Cross-channel newsroom analytics | Comparing unrelated channel owners can look like surveillance, rivalry, or an undisclosed leaderboard. | Authenticated selected-channel workspace; no sensitive/user profiling; advanced comparisons fail closed; intended framing avoids harassment. | Needs explicit use-case acceptance and exact screenshot/wording review. | Yes |
| Program matching and clip/full inference | These infer content category/type from API metadata, which the base guide prohibits absent the amendment. | Collection, API, UI, filters, review queue, CSV and reports are gated; manual Program Registry remains separate. | Needs explicit Analytics & Reporting acceptance. | Yes |
| Short/live/Premiere custom typing | Raw lifecycle fields are permitted, but the application's custom type is additive inference. | Raw `liveBroadcastContent`/lifecycle stays separate; custom typing is not computed or exposed pre-approval. | Needs explicit acceptance/clarification. | Yes |
| Topic grouping and future ML | Cross-video topic inference could replace YouTube categories or infer sensitive traits. | Topics are additive and distinct; automatic generation and AI flags are off; no model provider exists; prohibited sensitive inference is outside scope. | Needs explicit acceptance and a new review before any future provider is enabled. | Yes |
| Scores, momentum, rankings and recommendations | These are derived metrics and could be mistaken for YouTube-supplied facts or encourage rivalry. | Fail-closed gate and independent-source labels; no pre-approval exposure. | Needs explicit acceptance and final UX review. | Yes |
| 36-month storage | A reviewer may think the client already retains all API data for 36 months. | Current public statistics/metadata remain at most 30 days; requested extension is limited to accepted statistics/derived metrics, never general metadata. | Code/configuration change and retention tests are required only after acceptance, before activation. | Yes |
| Stable IDs after metadata expiry | Current redaction preserves canonical video/channel IDs and operational linkage. A reviewer may require deletion, not just redaction, when data cannot be refreshed. | Descriptive metadata and snapshots are removed; issue is documented, not concealed. | Obtain explicit field-level policy basis or implement broader deletion before submission. | Yes |
| Reports, CSV and backups | Copies can silently outlive source rows. Unmanaged artifact paths and backups cannot be deleted by the application worker. | Managed report artifacts are deleted/redacted with source expiry; raw exports are gated and provenance-labeled. | Verify backup/artifact lifecycle end to end in staging and document the operator. | Yes |
| Reviewer account has write-capable role | The form asks for full access, while the current temporary `platform_admin` can mutate the isolated workspace. | Short expiry, isolated workspace, written do-not-edit instructions, audit trail and immediate revocation. | Prefer a reviewer-safe permission design later or explicitly accept and test the isolated-workspace mitigation before issuing credentials. | Yes |
| Privacy/deletion operator | Legal pages intentionally show a blocking warning if no real monitored contact is configured. | Public routes and truthful operator-handled process exist; seven-day target is stated. | Configure real contact, legal review, deletion owner and a tested request runbook. | Yes |
| Branding evidence | Attribution exists only on paths with API presence; the form asks for a homepage capture with privacy link and YouTube branding. | Authenticated shell contains both attribution and legal links; app name contains no YouTube mark. | Verify both are visible/readable in one final screenshot at the deployed origin and meet size/placement rules. | Yes |
| Credential/project restrictions | Code keeps the key server-side, but Git cannot prove the live key belongs to exactly one project/client or has correct API and IP restrictions. | Environment-only secret, redacted logs, one global quota ledger. | Capture Google Cloud restriction evidence without exposing the key value. | Yes |
| Independent value | A reviewer may see a raw API-data redisplay. | Recurring collection, freshness/missing-data treatment, workspace/role isolation, reporting windows, immutable lineage, operational review and quota/retention controls add independent workflow value. | Demonstrate these workflows, not only tables of counts. | Yes |
| Optional OAuth code exists | A reviewer may assume OAuth is active despite the proposed “No” answer. | Public use does not require OAuth; reviewer config will leave it disabled; legal pages disclose it as optional future functionality. | Verify deployed status is not configured. If enabled later, amend form/evidence before use. | Yes |
| XLSX placeholder | UI shape could be mistaken for a working export. | Capability reports unavailable and endpoint fails safely. | State clearly that current exports are HTML/print and CSV only. | Yes |
| Repository documentation drift | Some older text still says a basic report may include program/classification fields (`docs/report-methodology.md:19-24`) and that retention misses report/artifact descendants (`docs/compliance.md:108-115`; `docs/known-limitations.md:84-105`), while current code uses a pre-approval raw-only path and managed artifact cleanup. A reviewer could see contradictory claims. | This application draft cites the current code and states the narrower behavior. | Reconcile the older compliance/methodology documents against current code before using repository documents as evidence. Do not silently rely on the stale claims. | Yes |

## Exact blockers before truthful submission

1. Obtain YouTube/form routing confirmation for an initial Analytics & Reporting
   amendment request that does not need more than default quota, or confirm a
   genuine re-audit request exists.
2. Supply every personal/contact/commercial/Google-relationship answer and
   personally accept all required attestations.
3. Select and verify the one exact Google Cloud project; record its numeric
   project number, enabled API, credential identifier (not secret), API/IP
   restrictions, actual quota allocation, measured usage, and project ownership.
4. Deploy the exact reviewed commit to an HTTPS staging/reviewer environment and
   fill the primary, privacy, terms, deletion and login URLs.
5. Configure a real monitored privacy/deletion contact and complete appropriate
   legal/privacy review for the applicant and deployment jurisdiction.
6. Resolve or obtain an explicit policy basis for canonical YouTube IDs and
   operational linkages retained after metadata expiry.
7. Verify retention/deletion end to end for database descendants, managed and
   unmanaged report artifacts, exports, logs and backups; retain test evidence.
8. Keep the external derived-analytics predicate false, verify prohibited data
   is absent in the deployed build, and obtain explicit acceptance for each
   derived feature before any activation.
9. Create representative permitted raw data and a temporary expiring reviewer
   account in an isolated staging workspace; privately transmit and later revoke
   credentials.
10. Capture the required high-quality screenshots/evidence from the deployed
    origin, including visible address bar, privacy link, attribution, gating,
    quota/freshness and raw report behavior.
11. Reconcile any dynamically expanded Analytics & Reporting questions in the
    signed-in live form with this disclosure and answer every new field.
12. Reconcile stale repository compliance/report wording with the current
    fail-closed report and retention implementation before sharing internal
    documentation as evidence.
13. Re-read the current official sources immediately before submission, replace
    placeholders only in the private form, verify all answers against the exact
    deployed commit, and submit manually. Do not claim approval until YouTube
    explicitly accepts the use case.
