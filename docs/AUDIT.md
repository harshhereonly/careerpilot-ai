# Phase 0 audit against the master plan

Date: 2026-12-29. Scope: the whole repository, the live Supabase project, the Render and Vercel
deployments, measured against the 17-phase master plan. No features were built and no data was
changed during this audit.

## 1. What already exists

| Area | What is there |
| --- | --- |
| Repository | Monorepo `harshhereonly/careerpilot-ai` (private): `backend/`, `frontend/`, `docs/`, `scripts/`, `render.yaml`. No `extension/` yet |
| Backend | FastAPI app factory, SQLAlchemy 2 (sync, psycopg 3), Alembic, pydantic-settings config, structlog JSON logs with secret redaction, request-id and security-header middleware, one error envelope for every failure, database errors mapped to 403/409/503 |
| Auth | Supabase JWT verification against the project's public keys (ES256 today; RS256 and legacy HS256 supported), `CurrentUser` dependency, user row created on first request, anonymous and non-`authenticated` tokens refused |
| Data isolation | Every request runs as the `authenticated` role with the caller's claims, so RLS applies. Ownership helpers also hold on the privileged connection. Same-owner composite foreign keys |
| Database | 23 tables, 2 migrations, RLS on all of them. The approval rule for emails is enforced by a CHECK constraint and triggers |
| API | `GET /api/v1/health`, `/health/ready`, `GET /api/v1/me`, `GET /api/v1/analytics/summary` (eight counts) |
| Frontend | Next.js 16.5.3, TypeScript, Tailwind 4, shadcn/ui (Base UI), TanStack Query, react-hook-form and zod. Public landing page, sign-in pages, app shell with sidebar, dashboard, settings and seven placeholder module pages |
| Tests | 134 backend unit tests, 321 database tests (run on PGlite and on Supabase), 24 frontend unit tests. `scripts/check.ps1` runs everything |
| Deployment | API on Render (free), frontend on Vercel (Hobby), database on Supabase (free). Push to `main` redeploys both |
| Docs | README, ARCHITECTURE (decisions D-01 to D-20), BUILD_STATUS, docs/DATABASE, SUPABASE_SETUP, DEPLOYMENT, and now DATABASE_SCHEMA and this audit |

## 2. What works (tested)

- **Database:** migrations up, down and up again, on Supabase and PGlite.
- **RLS:** one user cannot read or change another's rows. Tested with Supabase's real roles, and "sabotage" runs proved the tests fail when a policy is removed.
- **Approval rule:** a draft cannot be sent unless the exact version was approved, and any edit withdraws approval.
- **Live sign-in** (before preview mode): register, email confirmation, sign-in, and the dashboard counts loaded with a real Supabase token.
- **Live checks:**
  - health and readiness endpoints;
  - CORS from the Vercel site;
  - protected routes return 401 without a token.
- **Frontend:**
  - all nine app pages fit a 375 px phone screen;
  - the mobile menu opens and closes;
  - lint, types, tests and build pass;
  - `npm audit` reports 0 vulnerabilities.

## 3. What is incomplete

- **Sign-in is paused (preview mode):** at your request, the live site lets anyone open the app pages without an account. No data loads in this mode. The master plan's workflow starts with "register and log in", so sign-in must be switched back on before any feature that stores your data (Phase 2).
- **Email links:** the "works on any device" email-link format is coded but not switched on, because Supabase needs custom SMTP before its templates can be edited.
- **Supabase Storage:** no buckets exist. Resumes and cover letters need private buckets.
- **Rate limiting:** the API has none.
- **Navigation:** the app has nine sections. The plan asks for fifteen.

## 4. What is missing

- **Background work:** Celery, Redis and scheduled jobs.
- **Opportunity discovery:** providers, normalization, deduplication, classification.
- **Matching and opportunity pages:** the matching engine, and the Internship and Job pages.
- **Career profile:** the profile and preferences module, with onboarding.
- **Resumes:** upload, parsing and AI analysis.
- **Core modules:** API and UI for contacts, companies and applications.
- **Chrome extension:** WXT, React, MV3, manual capture only.
- **External integrations:** Hunter (email discovery), an email verifier, Tavily or Serper (research), Gemini, Gmail OAuth.
- **Cover letters:** PDF export with WeasyPrint.
- **Data tools:** usage tracking, account deletion and data export.

## 5. What needs fixing or redesigning

1. **Opportunities are per user.** The plan needs one global copy of each discovered listing, matched to many users. This is a schema redesign; DATABASE_SCHEMA.md shows the proposed shape. The table is empty, so no data is lost, but it is still a production schema change that needs your approval.
2. **`companies` are per user.** Discovered listings need a shared company record. Keep the user's own company records and add a link.
3. **Phase numbering.** BUILD_STATUS used the old 3-phase plan. It now follows the 17 phases.
4. **Preferences in JSON.** Discovery and matching filter on preferences, so they should be real columns in a `user_preferences` table.
5. **Resume versions.** A single integer cannot keep originals unchanged. Add a `resume_versions` table.
6. **Approval audit.** Approval is recorded on the draft row. The plan asks for an audit record; add an append-only `approval_records` table.

## 6. What to reuse as is

- The auth, RLS session and ownership layer.
- Error handling, logging and middleware.
- The test harness, including the PGlite runner and the sabotage-proof RLS tests.
- `email_drafts` and its approval invariant.
- `user_integrations` and `integration_secrets` for Gmail tokens (encrypted, never visible to browser roles).
- `conversations`, `email_messages` and `follow_up_tasks`.
- `contacts`, `suppression_list` (Do Not Contact) and `email_verifications`.
- The frontend shell, auth pages, landing page and the Render and Vercel setup.

## 7. Security review

| Item | Finding |
| --- | --- |
| Secrets | None in git. `.env` is ignored. A test fails if `.env.example` ever holds a value for a secret-like name |
| Frontend keys | Only the Supabase publishable key and public URLs reach the browser |
| OAuth tokens | Encrypted with a server key; the table has no grants for browser roles |
| Preview mode | Safe for data, because the API still demands a verified token for every request. But it is a public app with no account, which is not the plan's intended product |
| Rate limiting | Missing. Needed before AI and email-provider endpoints exist |
| Earlier incident | A database password was once typed into `.env.example` during setup. It was removed and never committed. If it is still in use anywhere, reset it |
| Dependencies | Next.js advisories fixed by upgrading to 16.5.3; `npm audit` is clean |

## 8. Risks and dependencies

| Risk | Impact | Suggested handling |
| --- | --- | --- |
| **Hosting free tiers** | Render free sleeps after 15 minutes and cannot run a background worker; Supabase free pauses after about a week idle. Scheduled discovery every six hours needs a worker that is always running | Before Phase 4: Render Starter (about $7/month) for the API, a worker service, and managed Redis (Render Key Value or Upstash) |
| **Source terms of use** | Greenhouse, Lever, Adzuna, Remotive and Arbeitnow each have their own access rules, rate limits and attribution terms. Not yet verified | Phase 4 starts with a written review of each source's current terms. A source is only built if its use is permitted |
| **Gmail API** | Sending and reading Gmail needs sensitive/restricted OAuth scopes. Unverified apps are limited to test users; public use needs Google's verification and possibly a security assessment | Personal use works in "testing" mode with your own account. Plan verification before SaaS launch |
| **Supabase email** | The shared sender allows only a few emails per hour and blocks template edits | Custom SMTP (Resend, Brevo or SendGrid) |
| **Paid APIs** | Gemini, Hunter, a verifier, Tavily or Serper: each needs an account and a key | Each gets a provider interface, usage records and a clear "not configured" state |
| **WeasyPrint** | Needs native Pango libraries; awkward on Windows, fine on Render's Linux | Generate PDFs on the server only |
| **Docker** | The engine does not start on this machine | Keep Supabase Cloud; tests use PGlite |

## 9. Recommended order

The plan's phase order holds. Two adjustments:

1. **Close Phase 1 first.** It is mostly done; what remains is:
   - switch sign-in back on;
   - create the private Storage buckets with policies;
   - add rate limiting;
   - re-verify the live token path.
2. **Phase 4 depends on hosting.** Phases 2 and 3 run on the free tiers. From Phase 4 on, the always-on worker and Redis are needed, so the hosting decision should be made before then.

Then continue in the plan's order: Phase 2, profile and preferences; Phase 3, resumes; Phase 4, discovery; and so on through Phase 17.
