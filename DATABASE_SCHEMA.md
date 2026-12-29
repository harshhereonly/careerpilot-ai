# Database schema

Last updated: 2026-12-29 (master plan, Phase 0 audit).

This file maps the **master plan's logical entities** to the tables that actually exist, so nothing gets
built twice. Column-level detail, constraints, triggers and RLS for the existing tables are in
[docs/DATABASE.md](docs/DATABASE.md). The migrations in `backend/migrations/versions/` are the source of
truth.

## Current state

- **Database:** Supabase PostgreSQL 17, migrations `0001_initial_schema` and `0002_rls_and_triggers`
  applied. `alembic check` reports no drift.
- **Tables:** 23. Every user-owned table has a `user_id`, RLS policies keyed on `auth.uid()`, and
  composite same-owner foreign keys, so a row can never point at another user's row.
- **Data:** one real user account (yours) and no product data yet. No table has been used by a feature
  other than the dashboard counts.

## Entity map

Legend: ✅ exists and fits · 🔁 exists, needs changes · ➕ missing · ♻️ covered by another table.

| Master-plan entity | Existing table | Status | Notes |
| --- | --- | --- | --- |
| profiles | `users`, `candidate_profiles` | 🔁 | `users` mirrors `auth.users`. `candidate_profiles` has headline, school, degree, graduation date, location, links, `target_roles` and a JSON `preferences`. Needs education entries, skills and the Phase 2 fields as real columns |
| user_preferences | `candidate_profiles.preferences` (JSON) | ➕ | Recommend a real `user_preferences` table, because discovery and matching filter on these fields |
| resumes | `resumes` | ✅ | Storage path, file metadata, parsed text and data, `is_default`, `version` |
| resume_versions | `resumes.version` | 🔁 | A single integer today. Needs a `resume_versions` table so originals are kept unchanged |
| resume_extracted_facts | `candidate_facts` | ♻️ | Has category, fact, source and a `verified` flag. Needs a link to the resume version it came from |
| resume_skills | `resume_skills` | ✅ | |
| opportunities | `opportunities` | 🔁 **redesign** | Today it is **owned by a user** and stores `match_score` on the row. The plan needs one global copy per listing, shared by all users. See "Redesign" below |
| opportunity_sources | none | ➕ | One row per source reference of a listing (for deduplication and attribution) |
| opportunity_skills | none | ➕ | |
| discovery_runs | none | ➕ | |
| opportunity_matches | `opportunities.match_score`, `match_analysis` | ➕ | Per user × opportunity, with the explanation |
| user_opportunity_preferences / saved_opportunities | none | ➕ | Save, dismiss and interested per user. One table can serve both entities |
| applications | `applications` | 🔁 | Exists. Status values must become the plan's ten, and it must point at a global opportunity |
| application_status_history | none | ➕ | |
| opportunity_notes | `applications.notes` | 🔁 | Notes without an application need their own table |
| companies | `companies` | 🔁 | User-owned today. Discovered listings need a global company record too (see "Redesign") |
| contacts | `contacts` | ✅ | Includes `email_status`, `status`, tags |
| contact_history | `activity_logs`, `conversations` | ♻️ | |
| Do Not Contact | `suppression_list` | ✅ | Per user, by email or domain |
| discovered_emails | `contact_sources` (partly) | ➕ | Needs provider, confidence and usage per discovered address |
| email_verification | `email_verifications` | ✅ | |
| company_research | `company_research` | 🔁 | Sources are a JSON column. The plan needs one row per source with title, URL and retrieval date |
| research_sources | none | ➕ | |
| email_drafts | `email_drafts` | ✅ | Strongest piece so far: the approval rule is enforced by the database (see docs/DATABASE.md) |
| cover_letters | `applications.cover_letter` (text) | ➕ | Needs versions, PDF storage path and links to opportunity and application |
| approval_records | `email_drafts.approved_at/approved_version`, `activity_logs` | ➕ | Recommend a dedicated append-only table for the audit trail |
| email_accounts | `user_integrations` + `integration_secrets` | ✅ | OAuth tokens are encrypted and unreadable to browser roles |
| email_threads | `conversations` | ♻️ | Has `gmail_thread_id` |
| sent_emails / received_replies | `email_messages` (`direction`) | ♻️ | Has `gmail_message_id`, classification and confidence |
| follow_up_tasks | `follow_up_tasks` | ✅ | |
| activity_logs | `activity_logs` | ✅ | |
| usage_records | none | ➕ | Needed for provider quotas and SaaS limits |
| (extra) | `outreach_campaigns`, `attachments`, `user_settings` | ✅ | Keep. `user_settings` already holds daily send limit, pause switch and follow-up rules |

## Redesign: global opportunities

The plan says one discovered listing is stored once and matched to many users. Today `opportunities`
and `companies` belong to a single user, so that rule is broken at the schema level.

Recommended shape (to be confirmed in Phase 4, by migration, with your approval):

1. **Global, not user-owned:** `opportunities`, `opportunity_sources`, `opportunity_skills`,
   `discovery_runs`, plus a global company record for listings. Signed-in users can read them. Only
   the backend's system role can write them.
2. **User-owned:** `opportunity_matches`, `saved_opportunities`, `applications`, notes. Each points at
   a global opportunity.
3. **Manual fallback:** an opportunity a user adds by hand stays private to that user.
4. **Companies:** the user's own `companies` stays for contacts and research. It gets an optional link
   to the global company.

The current `opportunities` table holds no rows, so the change loses no data. It is still a schema
change to production and will not be applied without your approval.
