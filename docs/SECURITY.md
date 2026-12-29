# Security and data handling

What protects user data in CareerPilot, and where each control is tested.

## Identity and isolation

- The API verifies Supabase access tokens (JWKS) and derives the user from the token only.
  No endpoint accepts a `user_id` from the client (`tests/test_api_auth.py` checks the OpenAPI
  schema for one).
- Every API route needs a valid token unless it is on a short public list. The test calls every
  documented route without a token and expects 401. Scheduler routes (`/discovery/run`,
  `/gmail/sync-all`) need `X-Cron-Secret` instead.
- User-owned tables have row-level security, policies keyed to the token's `sub`, and same-owner
  composite foreign keys, so one user's row cannot point at another's
  (`tests/db/test_schema.py`, `tests/db/test_rls.py`).
- Queries also filter by owner on top of RLS; other users' rows return 404.

## Secrets

- No secret is in the repository or the frontend. `.env.example` lists names only.
- Gmail OAuth tokens are Fernet-encrypted (`SECRETS_ENCRYPTION_KEY`, rotatable) in
  `integration_secrets`, which the client-facing database role cannot read at all.
  They are revoked at Google and deleted on disconnect or account deletion.
- OAuth uses PKCE and a single-use, hashed, 15-minute `state`.
- Logs never contain tokens (tested).

## Email safety

- No email is sent without an explicit human approval of the exact version, followed by a confirm
  on Send. The database withdraws an approval when the text changes.
- Follow-ups are prepared as drafts that need approval. They are cancelled on reply, rejection,
  bounce, unsubscribe or Do Not Contact.
- Unsubscribe replies and bounces add the address to the suppression list. Suppressed and Do Not
  Contact addresses cannot be approved or sent to.
- Plain-text email only: no tracking pixels or link rewriting.
- Daily send limit per user plus a hard server cap. Every send is metered.

## Abuse and cost limits

- Per-user rate limits on expensive endpoints. Daily caps on AI generations, email lookups,
  research runs and sends (`app/core/usage.py`). Returns 429 with code `usage_limit`.
- Upload size and type limits on resumes and imports.

## Headers

- API: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`.
- Web: `nosniff`, `X-Frame-Options: DENY`, `frame-ancestors 'none'`, a restrictive
  `Permissions-Policy` and `strict-origin-when-cross-origin` referrers.

## User rights

- **Export:** Settings → Your data → Export my data (`GET /api/v1/account/export`). This downloads
  every row the user owns as JSON, without stored credentials.
- **Delete:** Settings → Your data → Delete my account (`POST /api/v1/account/delete`). It needs the
  phrase `DELETE MY ACCOUNT` and the sign-in email. It deletes stored files, revokes Gmail, and
  removes every owned row through one cascade from `users`. It also deletes the Supabase sign-in
  when `SUPABASE_SECRET_KEY` is set on the API. Without that key, remove the sign-in in the
  Supabase dashboard. Shared job listings are not personal data and stay.

## Not done or not verified

- No third-party penetration test. No Content Security Policy for scripts yet: the Supabase and
  API origins would need listing first.
- Google verification for the restricted `gmail.readonly` scope is required before users outside
  the OAuth test-user list can connect Gmail.
