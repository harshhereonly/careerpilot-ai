# Deployment: Render (API) and Vercel (web app)

You create the accounts and enter the secrets; nothing secret is in the repository. Both services deploy
from the GitHub repository `harshhereonly/careerpilot-ai` on every push to `main`.

## 1. API on Render

1. Sign in to Render with GitHub (the `harshhereonly` account, which owns the private repository).
2. **New** -> **Blueprint**, pick `careerpilot-ai`. Render reads `render.yaml` and creates `careerpilot-api`.
3. It asks for the values marked secret. Use the same values as your local root `.env`:

| Variable | Value |
| --- | --- |
| `DATABASE_URL` | Your Supabase **Session pooler** string, with the real password |
| `SUPABASE_URL` | `https://vgbadezmkxkboxpsoiid.supabase.co` |
| `SECRETS_ENCRYPTION_KEY` | The key from your `.env`. Keep it the same everywhere: tokens encrypted with one key cannot be read with another |
| `CORS_ORIGINS` | Your Vercel address from step 2, no trailing slash. Leave a placeholder now and update it after |

4. Deploy. When it is live, open `https://<your-service>.onrender.com/api/v1/health/ready`. It should say
   `{"status":"ok","checks":{"database":"ok"}}`.

The free plan sleeps after a while without traffic; the first request afterwards can take about a minute.

## 2. Web app on Vercel

1. Sign in to Vercel with GitHub, **Add New** -> **Project**, import `careerpilot-ai`.
2. Set **Root Directory** to `frontend`. Vercel detects Next.js.
3. Environment variables:

| Variable | Value |
| --- | --- |
| `NEXT_PUBLIC_SUPABASE_URL` | `https://vgbadezmkxkboxpsoiid.supabase.co` |
| `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Your publishable key (`sb_publishable_...`), never the secret key |
| `NEXT_PUBLIC_API_BASE_URL` | Your Render address, e.g. `https://careerpilot-api.onrender.com` |

4. Deploy, then copy the address Vercel gives you.

## 3. Connect them

1. **Render**: set `CORS_ORIGINS` to the Vercel address. Render redeploys.
2. **Supabase**: Authentication -> URL Configuration. Set the Site URL to the Vercel address and add
   `<vercel address>/auth/callback` to the Redirect URLs. Keep the localhost entries for development.

## What is not verified

`render.yaml` and this guide have not been run against Render or Vercel yet. In particular, Python 3.13
on Render has not been tried: development uses 3.14 locally. The first deploy is the test; send the build
log if it fails.

## Email discovery, research and the extension (Phases 9-11)

Set these on the Render service (Environment), never in the frontend:

| Variable | Where to get it |
| --- | --- |
| `HUNTER_API_KEY` | hunter.io → Dashboard → API. The free plan has a small monthly quota |
| `TAVILY_API_KEY` *or* `SERPER_API_KEY` | tavily.com → API keys, or serper.dev → API key. Tavily is used when both are set |
| `EMAIL_LOOKUP_DAILY_LIMIT`, `RESEARCH_DAILY_LIMIT`, `AI_DAILY_LIMIT` | Optional per-user daily caps (defaults 25, 10, 60) |

Without them the pages still work and explain that the provider is not configured.

**Extension.** `cd extension && npm install && npm run build`, then load `extension/.output/chrome-mv3`
unpacked in `chrome://extensions`. Put its ID in `NEXT_PUBLIC_EXTENSION_ID` on Vercel so Settings →
Browser extension → Connect can hand over the session. To refresh sessions on its own the extension
also needs `WXT_SUPABASE_PUBLISHABLE_KEY` at build time (public key; copy `.env.example` to `.env`).
