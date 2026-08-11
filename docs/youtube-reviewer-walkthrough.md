# YouTube compliance reviewer walkthrough

This is the operator checklist for presenting the independent **Newsroom
Editorial Intelligence** prototype to a YouTube API compliance reviewer. It
contains no password, live URL, legal-entity claim, Google Cloud identifier, or
claim of approval. Fill those facts from the actual reviewer deployment; do not
commit them.

## Before issuing access

1. Deploy one immutable, verified commit to an isolated reviewer workspace.
2. Apply its migrations to that reviewer database. Do not test reviewer
   provisioning against the permanent local SQLite database.
3. Set `NEXT_PUBLIC_DEMO_MODE=false` and set
   `NEXT_PUBLIC_PRIVACY_CONTACT_EMAIL` to the real monitored operator address.
4. Confirm the public origin uses HTTPS and these public routes work without a
   session:
   - `<PUBLIC_ORIGIN>/privacy`
   - `<PUBLIC_ORIGIN>/terms`
   - `<PUBLIC_ORIGIN>/data-deletion`
5. Confirm the central external YouTube derived-analytics approval predicate is
   false. Do not enable it merely for review.
6. Load only permitted sample/raw data through the application's normal
   collection process. Do not manufacture statistics or unlock advanced
   features.

## Create and retire the temporary reviewer account

Run the following in a one-off API shell. The password is entered twice through
the hidden interactive prompt and must never be placed in the command, a Git
file, this walkthrough, or ordinary logs.

```text
python -m app.cli create-reviewer --email <REVIEWER_EMAIL> --organization-slug <REVIEW_WORKSPACE_SLUG> --expires-at <ISO-8601-UTC-EXPIRY>
```

The current role model requires this command to create a temporary
`platform_admin` so the reviewer can inspect every current feature, including
administrative collection and quota evidence required by the audit form. This
role can make changes. Use an isolated reviewer workspace, give the reviewer a
written read-only walkthrough instruction, choose the shortest practical
expiry, and revoke the account immediately after review.

Lifecycle commands are restricted to accounts created by `create-reviewer`:

```text
python -m app.cli reset-reviewer-password --email <REVIEWER_EMAIL>
python -m app.cli expire-reviewer --email <REVIEWER_EMAIL>
python -m app.cli revoke-reviewer --email <REVIEWER_EMAIL>
```

Reset, expiry, and revocation invalidate existing sessions. Record the review
ticket, authorizer, creation time, expiry, and revocation outside the password
channel. Send the URL/email and temporary password through separate approved
channels.

## Reviewer path

1. Open `<PUBLIC_ORIGIN>/login`. Privacy, Terms, and Data deletion links must be
   visible before authentication. The reviewer must check the versioned legal
   acknowledgement before the first successful login.
2. Open `/privacy`. Show the actual account/workspace data, public YouTube API
   fields, essential cookies, purposes, 30-day public-data refresh/deletion
   boundary, optional OAuth boundary, Google Privacy Policy, Google permissions
   link, and operator contact.
3. Open `/terms`. Show independent identity, no endorsement, acceptable use,
   account/security expectations, content-owner rights, availability limits,
   and the binding YouTube Terms link.
4. Open `/data-deletion`. Explain that requests are operator-handled rather than
   automatically executed and that deleting application data does not delete
   data stored by YouTube.
5. Sign in and open `/`. The pre-approval dashboard shows recent monitored
   uploads with raw YouTube observations. It does not show rankings,
   recommendations, custom scores, or topic intelligence.
6. Open `/competitors` and a competitor detail. Show raw channel metadata,
   statistics, freshness, direct source link, and official YouTube attribution.
7. Open `/videos` and a video detail. Show raw metadata, thumbnails, lifecycle
   fields, public counts, timestamps, direct source links, and raw search/sort.
   Point out that labeled observation differences/rates are created by Newsroom
   Editorial Intelligence and are not supplied by YouTube.
8. Open `/reports` and one raw-only report. Show source links, raw statistics,
   simple movement, timestamps, freshness, CSV provenance, and the absence of
   program matching, inferred content types, competitive rankings, scores, and
   recommendations.
9. Open `/programs`. Explain that the registry is manually maintained; automatic
   candidates, matching, clip/full classification, and automated review items do
   not run before external approval. Do not create or edit a record during the
   walkthrough.
10. Open `/system/health`. Show collection schedule/freshness and provider quota
    evidence without exposing credentials.
11. Confirm derived-only navigation and API responses remain gated. OAuth, AI/ML,
    SMTP, delivery, and other credential-dependent paths are not configured just
    for the review.

On every relevant application page, the product identity remains dominant and
separate from the unmodified, linked official Developed with YouTube asset.
YouTube-sourced fields and application-created calculations are labeled
separately.

## Manual deletion-request operator handling

The public deletion route starts a manual process; it is not an automated
workflow. The operator must:

1. receive the request at the configured monitored address and record a ticket;
2. verify the requester's account/workspace authority without asking for a
   password, API key, or OAuth token;
3. record the verified scope and stop access or collection that depends on the
   requester where applicable;
4. use a reviewed administrative process to delete or correct the scoped active
   account/workspace data, authorized data, generated artifacts, and downstream
   copies, while handling backups under the published procedure;
5. complete the verified request as soon as possible and within seven calendar
   days, or document and communicate any lawful/security retention constraint;
6. confirm completion and state clearly that application deletion did not
   delete data held by YouTube.

Public/reviewer deployment remains blocked until the operator has tested this
procedure end to end on a disposable workspace and assigned an accountable
owner.

## Evidence package and form answers

Prepare screenshots with the browser address bar visible and readable at the
resolution requested by the current form. Include the Privacy page, the
homepage with YouTube attribution and Privacy link, Terms, deletion process,
raw dashboard/Video Explorer/report screens, disabled advanced surfaces, and
the login acknowledgement. Supply the exact API client URL, project number,
endpoints, quota estimates, and truthful use-case explanation from the actual
Google Cloud project and deployment. Do not infer or fabricate them.

Re-check the current official sources immediately before submission:

- [YouTube API Services Terms of Service](https://developers.google.com/youtube/terms/api-services-terms-of-service)
- [YouTube API Services Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [YouTube API Services Branding Guidelines](https://developers.google.com/youtube/terms/branding-guidelines)
- [Audit and Quota Extension Form](https://support.google.com/youtube/contact/yt_api_form?hl=en)
