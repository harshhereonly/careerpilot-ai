# Opportunity discovery (master plan Phases 4–6)

CareerPilot collects internships and jobs from official, public or keyed APIs only. It does not
scrape LinkedIn, Indeed, Naukri or any site that forbids it.

## Sources and their terms (checked 2026-12-29)

| Source | Access | What its terms ask | Default |
|---|---|---|---|
| Arbeitnow | Public JSON API, no key | Link back to Arbeitnow; light use | On |
| Greenhouse job boards | Public board API, no key | Boards are published by each company for job seekers; only list companies you choose (`GREENHOUSE_BOARDS`) | On (needs boards) |
| Lever job boards | Public postings API, no key | Same as Greenhouse (`LEVER_COMPANIES`) | On (needs companies) |
| Adzuna | Free developer key | Show "Jobs by Adzuna"; send users to Adzuna's own links; one account per person | On (needs key) |
| Remotive | Public API | Link back and name Remotive; no resubmitting to other job boards; **showing jobs to collect sign-ups breaches its terms**; at most 4 calls a day; the free API now returns only 10 jobs | **Off** |

Remotive is off because CareerPilot shows listings only to signed-in users. Turn it on
(`DISCOVERY_SOURCES=...,remotive`) only with Remotive's permission or its paid API.

Every listing stores its source, the source's link and the attribution text, and the UI shows them
on every card. Apply links always go to the source.

## How a cycle runs

1. For each enabled source, a `discovery_runs` row records status, counts and any error.
2. Requests are spaced at least a second apart; 429 and 5xx answers are retried with backoff (and
   `Retry-After` is honoured). One failing source never stops the others.
3. Each listing is normalized (`app/modules/discovery/normalize.py`): HTML removed, type
   (internship / full-time / part-time / contract / other, with the reason), work mode, experience
   level, internship length, deadline and skills (only those literally named).
4. Duplicates: a fingerprint of normalized company, title and city recognizes the same job on
   several sources. It is stored once; every source is kept in `listing_sources`.
5. Listings expire when past their deadline, older than `OPPORTUNITY_EXPIRY_DAYS`, or no longer
   returned by a source that succeeded in the last 72 hours.
6. Every user with a profile or preferences is re-matched (`app/modules/matching`).

## Scheduling

- **Celery beat** (`celery -A app.worker worker --beat`) runs it every `DISCOVERY_INTERVAL_HOURS`.
  Needs `REDIS_URL` and an always-on worker.
- **GitHub Actions** (`.github/workflows/discovery.yml`) calls `POST /api/v1/discovery/run` with
  `X-Cron-Secret` every 6 hours. Works on Render's free plan.
- **By hand:** `python -m app.cli.discover [source ...]`.

The web app never waits for discovery; it reads what is already stored.

## Matching

Weights (`MATCH_WEIGHTS`, out of 100): skills 35, role 25, experience and projects 15, education
and eligibility 10, location and work mode 10, other preferences 5. Each part returns a 0–1 score
with the reasons and gaps behind it, and the best-fitting resume is recommended. Listings scoring at
least `MATCH_MIN_SCORE` (and of a type the user wants) appear as matches. The score compares a
profile with a listing; it is never presented as a chance of being hired.
