# Deploying FRESH ORANGE online

The chosen route is **Render** (managed Django + PostgreSQL, HTTPS included,
deploys from the owner's GitHub repository (the owner chose a public code repository; business data stays in the private database behind login)). `render.yaml` and `build.sh`
automate package installation, logo restoration, static files, database
migrations, and creation of the initial Super Admin.

## Cost and limits — read this first
- **Free test setup (current `render.yaml`):** the web service sleeps after
  15 minutes idle (~1 minute to wake) and the **free PostgreSQL database
  expires after 30 days**. Use sample data only.
- **Real business use:** upgrade the web service and database to paid plans
  before entering real farmer debts. Confirm current prices on Render before
  paying; paid PostgreSQL also provides proper recovery options.

## Owner authorization required
Muse can prepare, upload, configure, deploy, and test the system, but the
GitHub and Render accounts must belong to the business owner. The minimum
owner actions are:

1. Connect/authorize GitHub when Muse provides the secure connect link.
2. Create or sign in to Render (GitHub sign-in is easiest) and approve access
   to the `Fresh-orange` repository.
3. During Render Blueprint creation, enter a strong password (12+ characters)
   for `DJANGO_SUPERUSER_PASSWORD`. The username is `admin`. This password is
   entered only in Render, never in Git or chat.
4. Approve the free Blueprint creation.

After that, Muse verifies the build, HTTPS URL, login, database writes, and
major modules.

## What the Blueprint creates
- Web service: `fresh-orange` (Django + Gunicorn, Frankfurt region)
- PostgreSQL: `fresh-orange-db`
- Generated Django secret key
- `DJANGO_DEBUG=False`, Africa/Addis_Ababa timezone
- Health check: `/healthz/`
- Super Admin: username `admin`, password from the Render environment

The build runs `ensure_superuser`, which creates the admin only if it does
not already exist and never resets an existing password on redeploy.

## After first login
1. Sign in at the live URL as `admin`.
2. Remove `DJANGO_SUPERUSER_PASSWORD` from the Render web service environment.
3. Create employee accounts inside FRESH ORANGE with only the modules each
   person needs.
4. Do **not** run `seed_demo` on the live system — it creates demo
   users and sample records.
5. To change the admin password later, use the account/password controls in
   the system or Django admin; do not put a new password in Git.

## Backups and recovery
Farmer debts live in PostgreSQL, so backups are essential once real data is
entered:
- Upgrade from the free database before real use.
- Export key reports regularly (Reports → Excel) and keep copies outside
  Render.
- Take periodic `pg_dump` backups using the External Database URL from the
  Render database page, and test restoring one before relying on it.

## Custom domain (optional)
Render service → Settings → Custom Domains → add a domain such as
`system.freshorange.et`, then add the DNS record Render shows at the domain
registrar. HTTPS is issued automatically.

## Production checklist
- [ ] Live HTTPS URL opens and `/healthz/` returns `{"status": "ok", ...}`
- [ ] Admin login works; `DJANGO_SUPERUSER_PASSWORD` removed from Render
- [ ] Demo accounts/data never created live
- [ ] Paid database before entering real farmer debts
- [ ] Employee accounts use least-privilege module access
- [ ] Backup export taken and stored outside Render
