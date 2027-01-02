# Deploying Parakh free of charge

A free Render web service serves the website, the API (under `/api`) and label reading. A free Supabase project
holds the database, including uploaded photos. No payment card or custom domain is needed.

## 1. Database (Supabase)

1. Sign up at supabase.com and create a project on the Free plan, region **Southeast Asia (Singapore)**.
   Save the database password.
2. Choose **Connect**, copy the **Session pooler** string and put the password in place of `[YOUR-PASSWORD]`.
   Use letters and digits in the password, so it needs no escaping in the address.

## 2. Website (Render)

1. Choose **New + → Blueprint** and select this repository.
2. Paste the connection string into `PARAKH_DATABASE_URL`, then choose **Apply**.
3. When the service is live, run `python scripts/smoke_deploy.py https://your-address`.

Each push to `main` redeploys. The database is updated when the service starts.

## 3. Keep it awake

A free service sleeps after 15 minutes without visitors, which also stops reminders. Create a free monitor
(for example at uptimerobot.com or cron-job.org) that requests `https://your-address/api/health` every 10 minutes.

## What the free plans limit

- Pages and label reading are slow: a label can take a minute or more.
- The database holds 500 MB in all and has no backups. Each user may store 10 MB of photos, kept 30 days.
- Render allows 750 free hours a month, enough for one service that is always awake.
- Supabase pauses a project that is unused for a week.

## Making an administrator

Sign up on the site, then in Supabase's **SQL editor** run:

```sql
update users set role = 'admin' where email = 'you@example.com';
```
