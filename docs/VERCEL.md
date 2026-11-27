# Deploying CircularAI on Vercel

## Before you start (know the limits)
- **No WebSockets.** Chat and alerts use HTTP polling, so they work. Nothing to do.
- **No persistent disk.** Use Supabase Postgres (not SQLite). Uploaded photos (listings, scans, CVs) need
  S3-compatible storage such as Supabase Storage; until you add it, uploads will not survive between requests.
- **250 MB function limit.** `requirements.txt` (local, includes torch for training) must NOT be what Vercel installs. The lean list is `api/requirements.txt`; if Vercel ignores it, temporarily replace the root `requirements.txt` with that file before deploying.
- **Per-instance memory.** Set `USE_DB_CACHE=1` so rate limits, typing and presence are shared.

## Steps
1. Push the project to GitHub (`.env`, `db.sqlite3`, `media/` are ignored).
2. vercel.com -> Add New -> Project -> import the repo. Framework preset: Other.
3. Settings -> Environment Variables:
   - `DJANGO_DEBUG=0`, `DJANGO_SECRET_KEY=<long random>`
   - `DJANGO_ALLOWED_HOSTS=yourapp.vercel.app`, `CSRF_TRUSTED_ORIGINS=https://yourapp.vercel.app`
   - `SITE_URL=https://yourapp.vercel.app`
   - Database (Supabase, transaction pooler, port 6543) + `DB_POOLER_TRANSACTION=1`
   - `USE_DB_CACHE=1`
   - `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_TLS=1`, `DEFAULT_FROM_EMAIL`, `OWNER_EMAIL`
   - `MPESA_*`, Google/Facebook OAuth keys, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT`
4. From your computer, with the same variables in `.env`, run once:
   `python manage.py migrate` and `python manage.py createcachetable` (they hit Supabase).
   Then `python manage.py createsuperuser`.
5. Deploy. Set the M-Pesa callback to `https://yourapp.vercel.app/payments/mpesa/callback/<your secret>/`.
6. Run `python manage.py email_check you@gmail.com` locally to confirm email works before going live.

## Photos and push notifications

Vercel's disk is temporary, so uploaded photos need Supabase Storage:

1. Supabase dashboard > Storage > New bucket named `circularai`, set to **public**.
2. In Vercel add `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` (the service_role key, server only) and `SUPABASE_BUCKET`.
3. Redeploy. With the three variables unset the site keeps using local disk.

Push notifications for the app: Firebase console > Project settings > Service accounts > Generate new private key.
Paste the whole JSON as `FCM_SERVICE_ACCOUNT` in Vercel. Never commit it or put it in the app.
