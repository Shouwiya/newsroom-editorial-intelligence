# YouTube audit evidence checklist

This checklist supports the safe draft in
`docs/youtube-audit-application-draft.md`. It creates no Google Cloud resource,
deployment, reviewer account, screenshot, or submission. Store completed values
and credentials outside Git in an access-controlled submission workspace.

## Evidence handling rules

- Never capture or upload an API key value, OAuth client secret, refresh/access
  token, session cookie, CSRF token, password, database URL, private address,
  secret-manager path, or raw environment file.
- Project numbers, contact data, deployed URLs and reviewer credentials belong
  in the private submission, not this repository.
- Use the exact commit reviewed for the application. Record its commit hash and
  deployment release ID privately.
- Use representative public YouTube data collected through normal application
  flows. Do not manufacture statistics or enable demo/derived modes for review.
- Before capture, keep the external derived-analytics approval predicate false
  and verify Advanced/AI flags remain false.
- Current form evidence minimum: 1280x720, clear readable text, browser address
  bar visible, descriptive filename, supported JPEG/PNG/PDF, and each upload
  under 10 MB. Re-check the live uploader before packaging because its file
  rules may change.

## Google Cloud information to collect privately

### Project identity and ownership

- [ ] Google Cloud project display name.
- [ ] Numeric project number required by the form.
- [ ] Project ID for internal cross-checking; do not confuse it with the numeric
      project number.
- [ ] Billing-account state, if any, without exposing account/payment details.
- [ ] Owner/applicant relationship to the project and confirmation that the
      applicant controls the credentials assigned to this API client.
- [ ] Confirmation that this one project is used exclusively for this one API
      client, rather than quota sharding or multiple unrelated clients.
- [ ] Current project support/re-audit correspondence, if any, to resolve the
      Section 1 request-type question.

### Enabled APIs and credentials

- [ ] YouTube Data API v3 is enabled in the exact project.
- [ ] Record the API credential's display name and non-secret identifier only.
- [ ] Confirm the API key value is never exposed to the browser, screenshots,
      logs, Git, tickets, or form attachments.
- [ ] API restriction: key allows only YouTube Data API v3.
- [ ] Application restriction appropriate to the server-side deployment,
      normally fixed egress IP restriction. Record exact allowed egress IPs in
      the private operator record, not Git.
- [ ] If fixed egress is unavailable, document the exact alternative restriction
      and risk decision before submission; do not falsely claim IP restriction.
- [ ] Confirm there are no unnecessary unrestricted duplicate keys.
- [ ] Record key creation/rotation owner and emergency revocation process.

### Quota allocation and measured use

- [ ] Standard combined “other endpoints” daily allocation (expected default:
      10,000 units, but copy the live value).
- [ ] Separate `search.list` bucket allocation (not used by this client).
- [ ] Separate `videos.insert` bucket allocation (not used by this client).
- [ ] Daily usage chart for a representative reviewer/staging period.
- [ ] Per-method request counts for `channels.list`, `playlistItems.list`, and
      `videos.list`.
- [ ] Measured peak requests per minute and time window.
- [ ] Evidence that routine collection makes no `search.list`, `videos.insert`,
      or other endpoint calls.
- [ ] Compare measured use with the model: five-channel steady estimate 1,440
      units/day; capped first-day model 1,930 units/day.
- [ ] Record retry/pagination anomalies and explain any difference from model.
- [ ] Confirm quota resets and application accounting use Pacific Time.
- [ ] Screenshot quota and method metrics with project number/contact/account
      details cropped where not required, but without altering measured values.

### Optional OAuth information - collect only if later enabled

The proposed reviewer submission answers that Google sign-in is not required and
keeps OAuth disabled. Do not create or configure OAuth for this milestone. If a
future submission enables owned-channel Analytics, collect:

- [ ] OAuth client display name and non-secret client ID.
- [ ] Exact authorized redirect URIs and HTTPS origin.
- [ ] OAuth consent-screen publishing/testing state, app identity, support email,
      authorized domains, privacy URL and terms URL.
- [ ] Exact scopes: expected read-only `yt-analytics.readonly` and
      `youtube.readonly`; remove any scope not actively used.
- [ ] YouTube Analytics API enabled state.
- [ ] Consent-flow screenshots explaining purpose and scope.
- [ ] In-app connection status, disconnect action, Google permissions-page link,
      provider revocation result, local credential deletion and Authorized Data
      purge evidence.
- [ ] Thirty-day-or-shorter authorization recheck setting and failure behavior.
- [ ] Confirmation that only organization-owned, first-party channel data is
      requested and that public competitor data is not treated as authorized.

## Deployment and URL evidence

- [ ] Public product URL: `https://<DOMAIN>/`
- [ ] Application URL: `https://app.<DOMAIN>/`
- [ ] Privacy URL: `https://<DOMAIN OR APP>/privacy`
- [ ] Terms URL: `https://<DOMAIN OR APP>/terms`
- [ ] Data deletion URL: `https://<DOMAIN OR APP>/data-deletion`
- [ ] Reviewer login URL: `https://app.<DOMAIN>/login`
- [ ] All URLs use valid HTTPS, work from a clean external browser, and do not
      require VPN/local DNS.
- [ ] Privacy, Terms and deletion pages are visible before login.
- [ ] `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` resolves to a real monitored operator
      address; the blocking “not configured” warning is absent.
- [ ] Product name is exactly `Newsroom Editorial Intelligence` and contains no
      YouTube trademark or abbreviation.
- [ ] Independent-product disclaimer is accurate and visible; no GNN, configured
      newsroom, Google or YouTube ownership/endorsement claim appears.
- [ ] Official YouTube attribution is readable, unmodified, not the most
      prominent page element, clickable, and links to YouTube on every page with
      API data/presence.
- [ ] Raw YouTube fields and independent calculations are visually distinct.
- [ ] No embedded player exists in the submitted client. If one is added later,
      re-audit Required Minimum Functionality and Referer behavior before use.
- [ ] Security headers, cookie flags, CORS, proxy trust and host/origin settings
      are verified for the final deployment.
- [ ] Exact deployed commit/release is recorded; no unreviewed code is running.

## Reviewer account and workspace plan

- [ ] Create an isolated reviewer workspace/database; never use the permanent
      local SQLite database.
- [ ] Populate only permitted representative public API observations through the
      normal official collector.
- [ ] Confirm `DEMO_MODE=false` and `NEXT_PUBLIC_DEMO_MODE=false`.
- [ ] Confirm `YOUTUBE_DERIVED_ANALYTICS_EXTERNAL_APPROVAL=false`, advanced
      derived metrics false, advanced intelligence false, and all AI flags false.
- [ ] Create the reviewer only after deployment with the interactive command in
      `docs/youtube-reviewer-walkthrough.md`; do not place the password on a
      command line.
- [ ] Use the shortest practical `--expires-at` time.
- [ ] Record account creator, approval ticket, creation time, expiry and intended
      review window outside the password channel.
- [ ] Send URL/email and password through separate approved private channels.
- [ ] Tell the reviewer that the current `platform_admin` role is write-capable
      and request read-only walkthrough behavior in the isolated workspace.
- [ ] Test login, legal acknowledgement, access expiry and session revocation.
- [ ] Verify the reviewer can see all legally available pre-approval features and
      cannot bypass the derived-analytics gate.
- [ ] After review, run the dedicated expire/revoke command, verify existing
      sessions fail, and record completion.

## Exact screenshot plan

Capture from the final HTTPS reviewer origin with a clean browser profile. Keep
the address bar visible. Recommended minimum resolution is 1440x900 so the
1280x720 requirement remains satisfied after safe cropping.

| # | Suggested filename and page | What it must demonstrate | Must not be visible |
|---:|---|---|---|
| 1 | `01-public-product-or-app-home.png` - `https://<DOMAIN>/` or authenticated `https://app.<DOMAIN>/` | Recognizable product identity, independent-prototype positioning, visible Privacy link, and official YouTube attribution on the page used as homepage evidence. If the public site and app are separate, capture both and explain which is the API client entry point. | Private tabs/bookmarks, personal profile, secrets, unrelated tenant data. |
| 2 | `02-reviewer-login.png` - `/login` | Product name, login route, Privacy/Terms/data-deletion links, independent identity, and no default credential disclosure. | Entered password, password manager pop-up, cookies/tokens, personal email unless it is the temporary reviewer address required privately. |
| 3 | `03-privacy-youtube-data.png` - `/privacy` | Public YouTube fields, purposes, source distinction, 30-day lifecycle, optional OAuth boundary, Google Privacy link, deletion link, security/sharing and real operator contact. Use multiple pages in one PDF if needed. | Private address, API key, internal environment values. |
| 4 | `04-terms-independent-use.png` - `/terms` | Independent identity/no endorsement, acceptable use, source/content-owner rights, YouTube Terms link, privacy/deletion navigation. | Personal/legal data not already intentionally public. |
| 5 | `05-data-deletion-process.png` - `/data-deletion` | Request steps, identity/authority verification, seven-day handling target, OAuth revocation boundary, and statement that application deletion does not delete YouTube data. | Real user deletion requests or personal email content. |
| 6 | `06-raw-dashboard.png` - `/` after login | Recent uploads ordered factually, raw counts, timestamps/freshness, no rankings/recommendations/scores/topics, and official attribution. | Derived sections, demo ribbon, secrets, browser developer tools. |
| 7 | `07-video-explorer-raw.png` - `/videos` | Raw search/sort, raw views/likes/comments, publication/observation times, lifecycle fields, provenance/source links, independent-calculation label, and absence of derived filters. | Prohibited derived fields, URL query containing a prohibited filter, private notes. |
| 8 | `08-competitor-and-attribution.png` - `/competitors/<id>` | Selected public channel metadata/statistics, freshness, direct source link, and clickable official Developed with YouTube attribution. | Claims of ownership/endorsement, cross-channel scoreboards. |
| 9 | `09-raw-report.png` and optionally `09b-raw-report-print.pdf` - `/reports/<id>` | Executive summary, key uploads, recent activity, alphabetical non-ranked channel sections, exceptions, detailed evidence, methodology, source links, zero provider calls during generation, and raw CSV availability. | Program matching, clip/full/custom event types, topics, competitive rankings, scores, recommendations, enabled Excel claim. |
| 10 | `10-derived-features-disabled.png` - one representative gated view plus Settings if safe | Advanced functionality is unavailable pending external approval; internal acceptance alone cannot unlock it. Capture a clear disabled state rather than an error containing internals. | Environment variable values, policy evidence paths, secrets, stale prohibited rows. |
| 11 | `11-collection-quota-health.png` - `/system/health` | 15-minute schedule, latest success/freshness, provider configured state, quota day/limit/usage, per-endpoint counts and reset time without key value. | API key, database URL, internal hostnames/IPs unless intentionally submitted, stack traces. |
| 12 | `12-program-registry-manual.png` - `/programs` | Program Registry is manually maintained and automatic candidates/matching/classification/review items are unavailable before approval. Do not edit a record. | Any inferred candidate/match/classification or sensitive editorial notes. |

Before using screenshot 1 for the form's “homepage screenshot,” verify in the
actual viewport that the Privacy link and YouTube attribution are simultaneously
visible and readable. The public login page currently has legal links but no
YouTube attribution; authenticated API-data pages have both via the app shell.
Do not submit a misleading composite image. If the live form expects a public
unauthenticated homepage specifically, that is a deployment/product blocker to
resolve before capture.

## Required form upload package

- [ ] Privacy policy screenshots or a short PDF with page URL/address bar,
      YouTube-specific data/purpose, Google Privacy link and deletion lifecycle.
- [ ] Homepage screenshot with visible privacy link and YouTube branding.
- [ ] Terms of Service documentation, preferably a rendered PDF plus URL.
- [ ] Analytics & Reporting dashboard/feature screenshots showing current raw
      behavior and approval-dependent disabled state.
- [ ] Optional sanitized architecture diagram.
- [ ] Optional user-flow diagram.
- [ ] Optional supporting PDF containing the endpoint inventory, quota model,
      retention matrix, derived-feature disclosure and reviewer route map.
- [ ] Confirm each upload is supported, readable, descriptively named and under
      the live form's size limit.
- [ ] Open every final attachment outside the authoring tool and visually inspect
      it before upload.

## Architecture diagram content plan

The sanitized diagram should show:

1. Reviewer/user browser over HTTPS.
2. Next.js web client and FastAPI application boundary.
3. Local account/session/CSRF and organization/role authorization.
4. One tenant-scoped application database and managed report storage.
5. One centralized scheduler/worker path; the web process does not collect.
6. Server-side API key -> one Google Cloud project -> official YouTube Data API.
7. The three read-only methods only.
8. Global quota ledger/reserve, retries and circuit breaker before provider calls.
9. Snapshot/freshness/provenance path into raw dashboard/Video Explorer/report/CSV.
10. Daily retention and deletion/redaction path, including managed artifact
    cleanup and a separate operator backup lifecycle.
11. A visible closed gate around program matching, classifications, topics,
    scores, comparisons, recommendations and advanced reports/exports.
12. Optional OAuth/YouTube Analytics in a separate dashed “not configured for
    reviewer submission” boundary.

Do not show API keys, OAuth secrets, database credentials, private IP addresses,
or internal production hostnames.

## User-flow evidence plan

- [ ] Reviewer opens login and reads Privacy/Terms/deletion pages.
- [ ] Reviewer accepts the current legal notices and signs in.
- [ ] Reviewer views recent raw uploads and source attribution.
- [ ] Reviewer searches/sorts Video Explorer using raw fields and downloads the
      raw CSV.
- [ ] Reviewer opens a stored raw-only report and print view; generation shows
      zero provider requests.
- [ ] Reviewer inspects channel freshness, collection jobs and quota usage.
- [ ] Reviewer sees the manually maintained Program Registry without automatic
      matching/candidates/classification.
- [ ] Reviewer sees the approval-dependent feature boundary remains closed.
- [ ] Operator expires/revokes the reviewer after review.
- [ ] Separate deletion-request diagram: request -> verify authority -> identify
      account/workspace/source descendants/artifacts/backups -> delete/redact ->
      verify -> respond within seven days.

## Retention and deletion evidence

- [ ] Record configured metadata refresh, metadata retention, public-statistics
      retention, authorized-data retention and authorization-recheck days from
      non-secret runtime status/configuration.
- [ ] Prove public metadata/statistic validated overrides cannot exceed 30 days
      before amendment acceptance.
- [ ] On a disposable staging database, capture a dry-run retention plan and one
      executed retention test covering public video/channel snapshots, metadata,
      playlist membership, collection payload, derived descendants, stored
      report content and managed HTML/CSV artifacts.
- [ ] Verify manually imported YouTube copies receive the same public-data class.
- [ ] Inventory every report/export/artifact location and prove whether it is
      inside the managed storage root.
- [ ] Document backup creation, retention, expiry, restore and deletion behavior;
      test deletion propagation/restoration without using the permanent database.
- [ ] Resolve stable canonical YouTube IDs and operational linkage retained after
      metadata redaction: obtain explicit policy basis or implement/test broader
      deletion before submission.
- [ ] If optional OAuth is ever enabled, test provider revocation, local
      credential deletion, Authorized Data purge, affected report redaction and
      session-visible status in a disposable workspace.
- [ ] Preserve test logs that contain counts/status only, not source payloads or
      secrets.

## Final pre-submission reconciliation

- [ ] Re-open the current form and official policy pages on submission day.
- [ ] Confirm its section order, labels, options, dynamic Analytics & Reporting
      questions, evidence limits and attestations have not changed.
- [ ] Replace every **[USER MUST PROVIDE]** and **[AVAILABLE AFTER STAGING
      DEPLOYMENT]** placeholder in the private submission, not in Git.
- [ ] Confirm every answer describes the exact deployed commit and configuration.
- [ ] Confirm current raw functionality separately from future requested features.
- [ ] Confirm no answer claims YouTube acceptance, GNN ownership/endorsement,
      deployed availability, measured traffic, OAuth operation or XLSX support
      unless independently evidenced at submission time.
- [ ] Confirm no screenshot or attachment exposes secrets or unrelated tenant/user
      data.
- [ ] Confirm five-channel pilot quota recommendation remains supported by actual
      Google Cloud measurements; revise only from evidence.
- [ ] Confirm all advanced and AI features remain fail-closed.
- [ ] Have the individual applicant personally review all private contact data and
      every required attestation.
- [ ] Submit manually only after the blockers in the application draft are closed.

Stop after submission preparation. Approval-dependent functionality must remain
disabled until YouTube explicitly accepts the disclosed use case.
