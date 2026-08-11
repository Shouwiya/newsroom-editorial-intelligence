# Compliance and data governance

## Collection boundary

Automated YouTube collection uses only the official YouTube Data and authorized
Analytics APIs. The product does not scrape pages, harvest sessions, evade
anti-bot controls, shard quota across disposable projects, download competitor
audiovisual content, or obtain captions through unofficial extraction.
Competitor impressions, CTR, retention, watch time, audience demographics, and
revenue are not public and are never inferred as supplied metrics.

## Provenance

Defined persistent labels are `YouTube Public Data API`, `GNN Authorized YouTube
Analytics`, `GNN Editorial Intelligence Derived Metric`, `Manual Editorial
Input`, `External Trend Source`, and `Synthetic Demo Data`. `External Trend
Source` is reserved in the schema; no external-trend provider is implemented in
this release. The two `GNN` values are legacy internal provenance identifiers,
not public product branding or evidence of sponsorship; renaming them would
create unnecessary migration risk. Derived topics and estimates remain visibly distinct from
YouTube categories. Synthetic and live records cannot share a report without
an explicit mixed-source warning.

## Basic reporting and advanced policy gates

`BASIC_REPORTING_ENABLED` defaults to true. `report-v2` basic reports read only
stored source records and bounded deterministic mappings/differences, make zero
provider requests during generation, and remain available without advanced
policy acceptance. They do not unlock topic inference, AI classification,
recommendations, model phrasing, or any other advanced derived intelligence.

The explicit advanced defaults are:

```dotenv
BASIC_REPORTING_ENABLED=true
ADVANCED_DERIVED_INTELLIGENCE_ENABLED=false
AI_TOPIC_CLUSTERING_ENABLED=false
AI_VIDEO_CLASSIFICATION_ENABLED=false
AI_RECOMMENDATION_PHRASING_ENABLED=false
```

`ADVANCED_DERIVED_METRICS_ENABLED` defaults to false. Live YouTube-derived
metrics are available only when all of these technical gates are present:

1. `ADVANCED_DERIVED_METRICS_ENABLED=true`;
2. a deployment-level `POLICY_AMENDMENT_ACCEPTED_AT` timestamp; and
3. a per-organization reviewed policy reference followed by administrator
   acceptance in Settings, which records actor and time.

Removing either runtime setting or organization acceptance stops new live
derivation, suppresses direct per-video advanced derived fields, prevents stored live
metrics from affecting video list/export filtering or ordering, and redacts
persisted recommendation content/outcomes, policy-tagged alert evidence, topic
analytics/timeline/coverage, and dashboard consumers. Legacy or explicitly
policy-dependent report rows disappear from the archive and their detail,
print, CSV, and delivery routes return 409. Basic `report-v2` snapshots remain
available because they exclude those advanced sections. Demo and appropriately
licensed manual data remain separately usable. These controls record an
internal decision; they do not confer platform or legal permission.

The read-side gate is still not a complete revocation or purge. Protected topic,
recommendation, and alert search/type/topic/priority filters operate on the
policy-redacted presentation, and negative-search revocation regressions cover
the protected values. An unfiltered archive can still disclose that a generic
policy-limited row exists, without its original identity or evidence. Already
written report HTML/CSV files also remain on the host filesystem even though
API access is blocked. Enforce artifact access/deletion and decide whether
generic redacted-row existence is acceptable before enabling live derivation.

The official [YouTube API Services Developer
Policies](https://developers.google.com/youtube/terms/developer-policies) and
[compliance guide](https://developers.google.com/youtube/terms/developer-policies-guide)
remain authoritative and can change. The guide distinguishes permitted simple
calculations from additional derived-metric/storage use cases that require an
approved, audited use case. The deployment operator must map each implemented calculation to its
approved basis, obtain counsel review where needed, and use the [YouTube API
compliance audit](https://support.google.com/youtube/contact/yt_api_form)
process before live activation of an advanced use case. The exact Google Cloud
project, accepted use case, approval state/date, evidence reference, retention
rules, and enabled model features must be recorded in organization compliance
settings before any advanced gate is enabled. Do not treat this engineering
summary as a legal interpretation or as proof that an audit is or is not
required for a particular deployment.

## Retention and deletion

The current policies limit temporarily stored non-authorized YouTube API Data,
including public statistics, to 30 calendar days. Public competitor statistics
therefore default to 30-day retention. Separately authorized owned analytics
may be retained longer when necessary and lawful, but authorization must be
re-verified at least every 30 days; the deployment default review interval is
28 days. The application records the authorization time, exposes the next
review deadline in OAuth status, and blocks token refresh and collection after
that deadline until an administrator reconnects.

The retention worker resolves organization-specific settings and deletes
expired public/authorized video and channel statistic snapshots, owned
Analytics snapshots, and old derived metrics calculated from public videos. It
also redacts stale public video title, description, tags, category, thumbnail,
and language fields, plus stale public channel handle, thumbnail, description,
country, and language fields, marking affected records stale.
Configured inventory identity and operational fields remain, including
channel/video IDs, channel name, uploads-playlist ID, publication time, and
duration. Some can originate in a live provider response, so their continued
storage still needs an explicit field-level policy basis or a broader deletion
path.

That worker is not a lineage-aware deletion engine. It does not find or remove
API-derived values or references already embedded in topics/video-topic links,
recommendations/outcomes, alert evidence, report content and local HTML/CSV
artifacts, or thumbnail-analysis rows. Disconnecting OAuth also revokes/deletes
the credential without immediately deleting previously collected owned
Analytics snapshots. Before live activation, the operator therefore needs a tracked,
audited deletion workflow that covers database descendants and local artifacts
within the applicable deadline. Product requirements do not override the API
terms.

The UI displays the unmodified thumbnail URL with source-video context and an
external source link. No production thumbnail-download/OCR pipeline is included
in this release. Any future image processing must use HTTPS, public-network
resolution, type/size limits, decompression-bomb protection, and image-only
decoding, and must prohibit facial recognition, identity, emotion,
protected-trait, or sensitive-trait inference.

## Privacy and authorization

Owned analytics is organization-isolated and optional. OAuth scopes are
read-only; tokens are encrypted at rest, never returned to the browser, and
revoked/deleted by an administrator through the implemented disconnect path.
The bounded manual report collects watch time, average view duration/percentage,
and subscriber gains/losses. It does not request revenue, impressions, or
impression CTR. Manual transcript text is accepted only when the organization
has the right to supply it.

The product exposes truthful independent-prototype disclosures at `/privacy`
and `/terms`, plus an operator-handled request process at `/data-deletion`.
The login flow records versioned Privacy Notice and Terms acceptance before
YouTube-powered features are available. Pages containing YouTube API content
or operations display the official Developed with YouTube attribution asset,
source wording, and the boundary between API fields and application-created
calculations. Before live operation, the deployment operator must configure
`NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL`, obtain jurisdiction-appropriate legal
review, verify the end-to-end deletion process (including report artifacts and
backups), and name the operational data owner. This document is an engineering
control summary, not legal advice.
