# G7 Scout — Production Launch Runbook

**Last updated: 28 December 2026**

---

## Pre-launch checklist

- [ ] Razorpay live keys ready (not test keys)
- [ ] Resend domain verified for `gsevnservices.in`
- [ ] Google Places API key with billing enabled
- [ ] `gsevnservices.in` DNS pointing to GitHub Pages (or Hostinger)
- [ ] `go.gsevnservices.in` CNAME ready for Cloudflare Workers route
- [ ] Rotate the Cloudflare API token (exposed in a dev session); give the new token minimal permissions
- [ ] Anthropic credits topped up, with auto-reload on
- [ ] Test the credit alert email (proof is the `email_log` row with firm `ADMIN`, kind `credit_alert`, and a Resend ID)
- [ ] Existing G7 Workspace accounts marked `product: "alex"` (section 8b)

---

## 1. Create the prod D1 database

**Done 26 Dec 2026.** `g7-scout-prod` exists and is in `wrangler.toml`. The running prod worker does not use it until the next prod deploy. For reference, this is how it was made:

```bash
source .env.local && npx wrangler d1 create g7-scout-prod
```

Copy the returned `database_id` and add to `wrangler.toml` **top-level** (not under `[env.dev]`):

```toml
[[d1_databases]]
binding = "DB"
database_name = "g7-scout-prod"
database_id = "7e70dd55-f976-48ac-af1a-dbc6870dbdce"
```

## 2. Run all migrations (0001-0018)

**0001 to 0017 done 26 Dec 2026. 0018 (privacy) is NOT applied on prod yet: run this before the worker is deployed.** Without it, sign-up, the regulars card and the contact link stop working, because Scout cannot save the consent. The command runs only what is missing:

```bash
source .env.local && npx wrangler d1 migrations apply g7-scout-prod --remote
```

The 18 migrations in order:

| Migration | Creates |
|-----------|---------|
| 0001_customers.sql | `customers`, `customer_events` |
| 0002_synced_at.sql | Adds `synced_at` column to `customers` |
| 0003_errors.sql | `errors` |
| 0004_leads.sql | Adds `place_id` to `customers`, `lead_stats` |
| 0005_lead_pool.sql | `lead_pool` |
| 0006_place_snapshots.sql | `place_snapshots` |
| 0007_firm_settings.sql | `firm_settings` |
| 0008_link_clicks.sql | `link_clicks`, `tracked_links` |
| 0009_billing.sql | `billing`, `billing_events` |
| 0010_billing_refund_id.sql | Adds `razorpay_refund_id` to `billing` |
| 0011_signups.sql | `signups` |
| 0012_cron_kv_to_d1.sql | `cron_reports`, `email_log`, `cost_daily` |
| 0013_lead_runs.sql | `lead_runs` (D1 dedup lock for daily lead generation) |
| 0014_search_log.sql | `search_log` + indexes (tracks Places searches to avoid repeats) |
| 0015_cost_opus.sql | Adds `opus` column to `cost_daily` |
| 0016_billing_payments.sql | `billing_payments` (each payment ID works once), `past_due_since` on `billing` |
| 0017_counters.sql | `counters` (login limits and daily spending limits; login protection needs it) |
| 0018_privacy.sql | `consents`, `closures`, `customer_links`; empties old full payment messages in `billing_events` |

Verify:
```bash
source .env.local && npx wrangler d1 execute g7-scout-prod --remote --command "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
```

Expected: 22 tables + `d1_migrations` = 23 in total.

## 3. Set prod secrets

Each secret must be set **without** `--env dev` (prod is the top-level environment):

```bash
npx wrangler secret put ANTHROPIC_API_KEY
npx wrangler secret put RESEND_API_KEY
npx wrangler secret put ADMIN_PASSWORD
npx wrangler secret put ADMIN_EMAIL
npx wrangler secret put GOOGLE_PLACES_KEY
npx wrangler secret put RAZORPAY_KEY_ID
npx wrangler secret put RAZORPAY_KEY_SECRET
npx wrangler secret put RAZORPAY_WEBHOOK_SECRET
npx wrangler secret put UNSUBSCRIBE_SECRET
```

**9 secrets total.** `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` must be **live keys** (prefix `rzp_live_`, not `rzp_test_`).

## 4. Set prod vars

Already in `wrangler.toml` top-level `[vars]`:

| Variable | Value | Notes |
|----------|-------|-------|
| `WORKER_URL` | `https://g7-proxy.gsevnservices.workers.dev` | Worker URL |
| `SITE_URL` | `https://gsevnservices.in` | Site URL |
| `RAZORPAY_PLAN_MONTHLY` | `plan_UFtjID2pLF9UGm` | Razorpay live monthly plan ID. `/billing/start` reads this first, KV `billing:plan:monthly` as fallback. |
| `CRON_BUDGET_MS` | `600000` | 10-minute wall-time budget for inline cron fallback |
| `COST_CAP_FIRM` | `0.25` | Max API cost per firm per IST day ($). One-time Opus intelligence run (signup/activation) is excluded — it uses separate cost buckets (`day:activation`, `day:signup`). Scheduled Opus upgrades and route refreshes are excluded too (`day:intelligence`), and so is the Monday Google rank check (`day:rank`). |

**Not set (intentional):** `ENVIRONMENT` is undefined in prod. This gates dev-only routes (they return 403/404 when `ENVIRONMENT !== 'dev'`).

**Defaults in code (not in wrangler.toml):**
- `FREE_SIGNUP_CAP_USD` defaults to `$5` a day for everything firms without a plan cost us, added together. When it is used up, new free sign-ups still work but the free analysis says "full for today".
- `WORKSPACE_CAP_FIRM_USD` (default `$5`) and `WORKSPACE_CAP_TOTAL_USD` (default `$20`): daily limits for G7 Workspace (Alex) calls. Only accounts with `product: "alex"` can call `/api/message`. Older accounts without that field are refused until it is set.
- All these limits, and the daily limits on every paid route, are counted in D1. Without the D1 database those routes refuse to spend, so section 1 must come first.
- `COST_CAP_SHARED` defaults to `$0.30` — covers shared news feed generation (industry + category feeds, generated once per industry/city per day, cached in KV). Charged to the `SHARED` cost bucket.

## 5. Prod Cloudflare Queues

**Done 26 Dec 2026.** Both queues exist and are in `wrangler.toml`. They connect to the worker at the next prod deploy.

Dev uses Cloudflare Queues for one-firm-per-message processing. Prod needs the same setup.

### Create the queue and DLQ

```bash
source .env.local && npx wrangler queues create g7-cron-prod
source .env.local && npx wrangler queues create g7-cron-prod-dlq
```

### Add to `wrangler.toml` (top-level, not under `[env.dev]`)

```toml
[[queues.producers]]
queue = "g7-cron-prod"
binding = "CRON_QUEUE"

[[queues.consumers]]
queue = "g7-cron-prod"
max_retries = 3
dead_letter_queue = "g7-cron-prod-dlq"
max_batch_size = 1
max_batch_timeout = 0
max_concurrency = 10
```

### How it works

The cron handler (`scheduled()`) enqueues one message per firm per step:
- **prepare** jobs: news + Scout's Move + leads, in 4 pre-email slots (06:00–07:30 for 08:00 email)
- **send** jobs: load prep data, send morning email, send news email
- **weekly** jobs: weekly email, Mondays only, at the firm's chosen email time. A job handled after the Monday morning window is skipped until next week, never sent on Tuesday
- **catchup** jobs: any firm past its email time with no morning email sent

The queue consumer (`queue()`) processes one firm per message. Idempotency:
- Prepare: skips if `prep:{firm}:{day}` already exists in KV
- Send: skips if `emailAlreadySent()` returns true (D1 `email_log` table)
- Failed messages retry up to 3 times, then go to the DLQ

If `CRON_QUEUE` binding is missing, cron falls back to inline sequential processing (pre-queue behavior).

## 6. Prod cron

Already configured in `wrangler.toml` top-level:

```toml
[triggers]
crons = ["*/30 * * * *"]
```

Cron uses a **unified path**: `scheduled()` enqueues jobs to the queue whenever `env.CRON_QUEUE` is bound, regardless of `ENVIRONMENT`. Falls back to inline sequential processing only when the queue binding is absent.

Both dev and prod run the same queue-based pipeline (prepare, send, weekly, catchup). Prod additionally runs: B6 shared feed pre-generation, lead expiry, local creators, rank check, and error digest — these are gated on `ENVIRONMENT !== 'dev'`.

No action needed — cron is restored automatically on deploy.

## 7. Set up `go.gsevnservices.in` link domain

The `/go/:code` routes serve landing pages and track link clicks. To use `go.gsevnservices.in`:

1. In Cloudflare DNS for `gsevnservices.in`, add:
   ```
   CNAME  go  g7-proxy.gsevnservices.workers.dev  (proxied)
   ```

2. In the Cloudflare Workers dashboard, add a **Custom Domain** to the `g7-proxy` worker:
   ```
   go.gsevnservices.in
   ```

3. Verify: `curl -I https://go.gsevnservices.in/go/info` should return 200 or 302.

## 8. Dry run

```bash
source .env.local && npx wrangler deploy --dry-run
```

Review the output. Confirm:
- D1 binding `DB` → `g7-scout-prod`
- KV binding `G7_KV` → `df5fd3fe75ef4e619c861237df4fc83b`
- Queue binding `CRON_QUEUE` → `g7-cron-prod` (producer + consumer)
- Cron: `*/30 * * * *`
- Vars: `WORKER_URL`, `SITE_URL` (no `ENVIRONMENT`)

## 8b. Mark existing G7 Workspace accounts (BEFORE section 9)

The new worker lets only accounts with `product: "alex"` use Alex. Older accounts have no `product` field and would be locked out as soon as it goes live.

Checked 26 Dec 2026 (read-only): 26 prod accounts. 21 are `scout`, 1 is already `alex` (AFK), and 4 have no product:

- PALLAV
- TEST13
- TEST14
- YCTESTACCOUNT

Remove any code below that is not a Workspace account. Look first, then change:

```bash
set -a; source .env.local; set +a
# Look only
node scripts/set-alex-product.mjs prod PALLAV TEST13 TEST14 YCTESTACCOUNT
# Change them (Pallav only)
node scripts/set-alex-product.mjs prod PALLAV TEST13 TEST14 YCTESTACCOUNT --apply
```

Wait one minute, run the first command again, and check every line says "already alex". The script never changes an account that already has a product, and it prints only the code and the product. If accounts were added after 26 Dec 2026, check those too.

## 9. Deploy prod worker

**This command is given by Pallav only:**

```bash
source .env.local && npx wrangler deploy
```

## 10. Re-enable prod pushes

Since 27 December 2026 prod pushes are blocked on this Mac: the push address of `prod` is set to the word `DISABLED`, so `git push prod ...` fails. Reading from prod still works. `git remote -v` shows:

```
prod	https://github.com/Gsevnservices/G7-Capital.git (fetch)
prod	DISABLED (push)
```

**On launch day**, first put the real push address back (the `--push` part is needed: without it the block stays):

```bash
git remote set-url --push prod https://github.com/Gsevnservices/G7-Capital.git
git remote -v
```

The `prod (push)` line must now show the real address. Then push. This makes the new pages live on gsevnservices.in:

```bash
git push prod main
```

After the launch, block it again:

```bash
git remote set-url --push prod DISABLED
```

The block is a setting on this Mac only. A new copy of the repo does not have it.

Then set up GitHub Pages for `gsevnservices.in` custom domain in the repo settings.

## 10b. Site publishing — how scout/ pages reach gsevnservices.in

The `scout/` HTML pages (landing, today, setup, settings, pipeline, terms, privacy, refund, delivery, contact, about) are static files served by **GitHub Pages**, not by the Cloudflare Worker. The Worker only serves API routes.

**Mechanism:** The prod GitHub repo `Gsevnservices/G7-Capital` has GitHub Pages enabled on the `main` branch. When you push to `main`, GitHub automatically builds and deploys all static files (HTML, CSS, JS, images) to `gsevnservices.github.io/G7-Capital`. With the custom domain configured, `gsevnservices.in` resolves to the same Pages deployment.

**What must NOT be overwritten:** The `CNAME` file in the repo root (contains `gsevnservices.in`). Without it, GitHub Pages drops the custom domain binding.

**Workflow:**
1. All development happens on `main` branch locally
2. After prod pushes are re-enabled (section 10): push the site files only (see "Never publish" below)
3. GitHub Pages auto-deploys all scout/ pages to `gsevnservices.in`
4. `assets/env.js` routes `gsevnservices.in` hostname to the prod Worker URL

**Never publish.** GitHub Pages serves every file in the repo to anyone who types its address. These must never be on the public site:

- `CLAUDE.md`
- `docs/`
- `wrangler.toml`
- `migrations/`
- `scripts/`
- `tests/`
- `cloudflare-worker.js` (the worker file)
- `passwords.js` (part of the worker)

A plain `git push prod main` publishes all of them, so do not use it as it stands. Until the Cloudflare move, push to prod only from a branch made from `prod/main` that holds the site files alone. After the move, publish only a folder with the site files. Afterwards, open each address above on `https://gsevnservices.in/` and check it says 404. A file that was public once stays readable in the repo's history until the repo is private.

**Dev site:** Separate repo `Gsevnservices/G7-Capital-dev`, deployed via `devlocal` branch push. URL: `gsevnservices.github.io/G7-Capital-dev`.

## 11. Post-deploy checks

### Every dev-only /admin/* route returns 403 or 404 on prod

All 24 dev-only admin routes are gated on `ENVIRONMENT !== 'dev'`. Run each one and confirm none returns 200 or leaks data:

```bash
PROD=https://g7-proxy.gsevnservices.workers.dev
BODY='{"adminPassword":"test"}'

# 1. /admin/test-session — creates test auth sessions
curl -s $PROD/admin/test-session -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 2. /admin/test-create-from-pending — creates firm from pending signup
curl -s $PROD/admin/test-create-from-pending -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 3. /admin/test-welcome-email — sends test welcome email
curl -s $PROD/admin/test-welcome-email -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 4. /admin/test-free-nudge — sends test free-tier nudge
curl -s $PROD/admin/test-free-nudge -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 5. /admin/test-webhook — simulates billing webhook
curl -s $PROD/admin/test-webhook -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 6. /admin/leads/dry-run — dry-run lead generation
curl -s $PROD/admin/leads/dry-run -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 7. /admin/d1 — arbitrary D1 SELECT queries
curl -s $PROD/admin/d1 -X POST -H 'Content-Type: application/json' -d '{"adminPassword":"test","query":"SELECT 1"}' | jq .error
# 8. /admin/rebuild-profile — re-derives lead profile
curl -s $PROD/admin/rebuild-profile -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 9. /admin/firms/soft-delete — deletes firms
curl -s $PROD/admin/firms/soft-delete -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 10. /admin/firms/restore — restores soft-deleted firms
curl -s $PROD/admin/firms/restore -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 11. /admin/cron/simulate — runs cron pipeline on demand
curl -s $PROD/admin/cron/simulate -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 12. /admin/cron/report — reads per-firm cron reports
curl -s $PROD/admin/cron/report -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 13. /admin/billing/create-plan — creates Razorpay monthly plan
curl -s $PROD/admin/billing/create-plan -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 14. /admin/test-news-email — sends test news email
curl -s $PROD/admin/test-news-email -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 15. /admin/backfill-type-rules — backfills type rules
curl -s $PROD/admin/backfill-type-rules -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 16. /admin/backfill-email-index — backfills email index
curl -s $PROD/admin/backfill-email-index -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 17. /admin/feed-test — tests feed generation
curl -s $PROD/admin/feed-test -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 18. /admin/scout-reset — resets Scout state for a firm
curl -s $PROD/admin/scout-reset -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 19. /admin/reset-scout-usage — resets Scout usage counter
curl -s $PROD/admin/reset-scout-usage -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 20. /admin/run-prod-tasks — runs prod-only cron jobs on dev
curl -s $PROD/admin/run-prod-tasks -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 21. /admin/budget-check — reads what the daily cost cap counts for a firm
curl -s $PROD/admin/budget-check -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 22. /admin/firms/deleted — lists soft-deleted firm codes
curl -s $PROD/admin/firms/deleted -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 23. /admin/billing/plan-check — looks up the monthly plan ID in Razorpay
curl -s $PROD/admin/billing/plan-check -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 24. /admin/test-reset-link — sends a password reset and returns its token (test addresses only)
curl -s $PROD/admin/test-reset-link -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error
# 25. /admin/run-retention — runs the nightly privacy clean-up now
curl -s $PROD/admin/run-retention -X POST -H 'Content-Type: application/json' -d "$BODY" | jq .error

# Every response must be "dev only" (403) or "Not found" (404).
# "Forbidden", "forbidden" or "Invalid admin password" means the route is NOT dev-gated: it only rejected the test password.
# If ANY route returns 200 or leaks data, it is a CRITICAL security issue.
```

### Admin routes that stay open on prod

These 28 work on prod on purpose. Every one except the retired one needs the admin password in the request body, and an address that gets it wrong 5 times in 15 minutes is blocked for an hour.

| Route | Why it is open |
|---|---|
| `/admin/create-firm` | Create an account by hand from admin.html. Refuses a code that already exists. |
| `/admin/list-firms` | The firm list in admin.html. |
| `/admin/set-firm-flags` | Mark a firm as a test firm or pause its daily jobs. |
| `/admin/cron-pause` | Emergency stop for the daily jobs. |
| `/admin/reset-password` | Help a member who has lost their password and email. |
| `/admin/firm-usage` | See how many Alex calls a firm has used. |
| `/admin/reset-usage` | Give a firm its Alex allowance back. |
| `/admin/run-morning` | Run the morning news job again after a failure. Costs money. |
| `/admin/regen-move` | Rebuild one firm's Scout's Move. Costs money. |
| `/admin/email/morning` | Re-send or preview one firm's morning email. |
| `/admin/email/weekly` | Send or preview one firm's weekly email. Sends only on Monday morning, from the firm's email time; a dry run works any day. |
| `/admin/email/news` | Re-send or preview one firm's news email. |
| `/admin/email/actions` | Retired. Only answers that it has been removed; does nothing, so it asks for no password. |
| `/admin/links/create` | Create a tracked link for a firm. |
| `/admin/leads/regen-messages` | Rewrite a firm's lead messages. Costs money. |
| `/admin/regen-news` | Rebuild today's news for a firm. Costs money. |
| `/admin/cost-today` | See today's spending. |
| `/admin/cron-status` | See whether the daily jobs ran. |
| `/admin/scout-stats` | Totals shown in admin.html. |
| `/admin/set-plan` | Change a firm's old-style plan label (free or paid). Does not touch Razorpay billing. |
| `/admin/scout-usage` | See a firm's Scout usage. |
| `/admin/analysis-failures` | See which analyses failed and why. |
| `/admin/generate-leads` | Run one firm's daily leads by hand. Costs money. |
| `/admin/leads` | Look up a firm's leads for support. |
| `/admin/errors` | The error log in admin.html. |
| `/admin/billing/activate` | Give a real firm a paid plan by hand, for example after a bank transfer. |
| `/admin/billing/expire` | End a firm's plan by hand. |
| `/admin/billing/list` | See every firm's plan and payment status. |

### /billing/status works

```bash
# Should return { "status": "none", "isActive": false } for unauthenticated
curl -s https://g7-proxy.gsevnservices.workers.dev/billing/status | jq .
# Expected: { "error": "unauthorized" }
```

### Razorpay webhook URL

Set in Razorpay Dashboard → Settings → Webhooks:
```
https://g7-proxy.gsevnservices.workers.dev/billing/webhook
```
Events to subscribe: `subscription.activated`, `subscription.charged`, `subscription.pending`, `subscription.halted`, `subscription.cancelled`, `payment.captured`, `payment.failed`, `refund.processed`, `payment.dispute.created`, `payment.dispute.under_review`, `payment.dispute.action_required`, `payment.dispute.won`, `payment.dispute.lost`, `payment.dispute.closed`.

The `payment.dispute.*` events email the admin about a chargeback, with the date to answer by. If they are not ticked in Razorpay, no email comes.

### Live payment + refund

1. Sign up a real firm on `gsevnservices.in`
2. Complete Razorpay payment (live mode)
3. Confirm `/billing/status` returns `isActive: true`
4. Trigger refund via Settings page within 7 days
5. Confirm refund processed, `isActive: false`

**Who can refund themselves in Settings:** only a firm whose first payment Scout itself recorded, within 7 days, once. Older firms, firms without a payment ID and firms switched on by hand are refused, and the admin gets a "Scout payment needs attention" email: look the payment up in Razorpay and refund it there if it is due.

---

## Prod vs dev differences

| Item | Prod | Dev |
|------|------|-----|
| Worker name | `g7-proxy` | `g7-proxy-dev` |
| KV namespace | `df5fd3fe...` | `25f358b1...` |
| D1 database | `g7-scout-prod` (created, not yet deployed) | `g7-scout-dev` |
| `SITE_URL` | `https://gsevnservices.in` | `https://gsevnservices.github.io/G7-Capital-dev` |
| `WORKER_URL` | `https://g7-proxy.gsevnservices.workers.dev` | `https://g7-proxy-dev.gsevnservices.workers.dev` |
| `ENVIRONMENT` | undefined | `"dev"` |
| Cron pipeline | Queue + shared feeds + expire/creators/rank/error-digest | Queue + email pipeline only |
| Razorpay keys | Live (`rzp_live_*`) | Test (`rzp_test_*`) |
| Dev-only admin routes (24) | Return 403/404 | Active |
| Prod admin routes (28) | Listed with reasons in section 11 | Active |

## Turning dev cron back on

Dev's daily jobs were switched off on 26 Dec 2026 to stop all spending: the cron list for dev in `wrangler.toml` is empty, and all 324 dev accounts are set to `cronPaused: true`.

**A paused firm gets nothing.** While `cronPaused` is `true`, a firm gets no leads, no Scout emails and no paid AI or Google calls, from the daily jobs or from the site. (Still sent on purpose: payment receipts, payment failed, plan cancelled and refund notices, password links, the "recovery email changed" warning, and the welcome email at sign-up.) So turning cron on is not enough: also un-pause each firm you want to work with, as in step 3. This also applies when you test by hand on the dev site.

1. Check that Anthropic has credits, and soft-delete test firms you no longer need, so they don't cost money.
2. In `wrangler.toml`, under `[env.dev.triggers]`, change `crons = []` to:

   ```toml
   crons = ["*/30 * * * *"]
   ```

   To keep it off, leave the empty list in place. If the lines are deleted, dev copies the prod cron.
3. Unpause only the firms you want:

   ```bash
   source .env.local
   for F in PSH967 VGM917 TEST18 TEST19 TEST20 TEST21; do
     curl -s -X POST https://g7-proxy-dev.gsevnservices.workers.dev/admin/set-firm-flags \
       -H 'Content-Type: application/json' \
       -d "{\"adminPassword\":\"$ADMIN_PASSWORD\",\"firmCode\":\"$F\",\"cronPaused\":false}"; echo
   done
   ```

   Each line should say `"success":true` and `"cronPaused":false`.
4. Deploy dev: `source .env.local && npx wrangler deploy --env dev`. The output should show `schedule: */30 * * * *`.
5. The first jobs run at the next half hour. A firm whose email time has already passed that day may get a late catch-up email.

## Code that still assumes dev

| File | Line | Issue | Risk |
|------|------|-------|------|
| `cloudflare-worker.js` | ~11085 | Hard-coded `gsevnservices.github.io/G7-Capital/scout/r.html` for QR link URLs | QR links point to old GitHub Pages instead of `gsevnservices.in` — **fix before launch** |
| `cloudflare-worker.js` | ~7784 | Fallback `env.SITE_URL \|\| 'https://gsevnservices.github.io/G7-Capital'` | Safe — prod sets `SITE_URL`, but fallback is wrong if var is ever unset |
| `cloudflare-worker.js` | ~1206, ~1217 | Fallback `env.WORKER_URL \|\| 'https://g7-proxy-dev.gsevnservices.workers.dev'` | Safe — prod sets `WORKER_URL`, but fallback points to dev |
| `cloudflare-worker.js` | ~1338 | Password reset link resolver references `G7-Capital-dev` for GitHub Pages origin | Only triggers for GitHub Pages origin, not `gsevnservices.in` — harmless in prod |
| `assets/env.js` | 4-7 | Routes `gsevnservices.in` to prod worker, everything else to dev | Correct — no issue |

**Fixed (12 Dec 2026):**
- Line ~11085 QR URL now uses `env.SITE_URL + '/scout/r.html?f='` instead of hard-coded GitHub Pages URL.
- Morning email now sends BEFORE news/move build (both dev and prod cron paths). This prevents slow AI calls or cron timeouts from blocking the email.
- Per-run cron reports stored as `cron:run:<startedAt>` with 3-day TTL for debugging.

**Fixed (13 Dec 2026):**
- **Scalable two-phase morning pipeline.** Cron now splits into PREPARE (news + Scout's Move built in 4 pre-email slots, hash-distributed) and SEND (leads + emails at the firm's configured time). 20s wall-time budget per invocation with pending continuation — no firm is ever skipped. Per-firm step reports in `cron:report:{day}:{firm}` (3-day TTL). Tested with 15 firms: all got prep (news=ok, move=ok) and send completed with moveMissing=false.
- New admin routes: `POST /admin/cron/simulate` (runs pipeline for a simulated IST slot, `force` flag clears dedupe keys), `POST /admin/cron/report` (reads per-firm step reports).
- Account upgraded to **Workers Paid plan** (14 Dec 2026). `CRON_BUDGET_MS = 600000` set for dev. Pipeline uses wall-time budgeting (10 min budget on Paid).

**Fixed (14 Dec 2026):**
- **Leads moved to prepare step.** Lead generation now runs alongside news + Scout's Move in 06:00–07:30 prep slots. The 08:00 send step is email-only (reads leads from prep). Falls back to running leads if prep was missed.
- **CRON_BUDGET_MS env var.** Wall-time budget is now configurable via `CRON_BUDGET_MS` setting (default 20s). Set to 600000 after upgrading to Workers Paid.
- **Resend 429 retry.** `sendEmail` now retries on HTTP 429 with `retry-after` header pause (min 1.5s, max 2 retries).
- **late_send logging.** `_sendForFirm` logs `late_send` with minutes late when a firm's email is sent more than 30 min after its scheduled time.
- **`runLeadsForFirm` no longer requires market context.** The hard `no_context` guard was removed from `runLeadsForFirm`. Leads now run with the lead profile alone (which contains areas + ownTypes). Market context is still used if present (for `ownCategory` extraction); `ownTypes[0]` is the fallback. Self-healing profile rebuild still requires context (returns `no_context` only if the profile is also missing).
- **simulate `force` optimised.** Only clears dedupe keys for the current slot's firms, not all firms.
- **15-firm test results (14 Dec 2026):** 5 Jaipur, 5 Pune, 5 Ahmedabad. All firms had no market context (new accounts). **15/15 morning emails sent** to `delivered@resend.dev` with captured Resend IDs. 8/15 got leads (31 total); 7 got 0 due to Workers Free subrequest limit (1,000/invocation) exhausted by concurrent test runs — not a production concern at normal cadence.

  | Code   | City      | Leads | Resend ID |
  |--------|-----------|-------|-----------|
  | JAI101 | Jaipur    | 0*    | 01a2743b-daa2-77d7-a754-83d09ee62ff2 |
  | JAI202 | Jaipur    | 0*    | 01a2743b-dc23-7be6-a226-667660e8f6d6 |
  | JAI303 | Jaipur    | 0*    | 01a2743b-dc57-738f-86b9-e878eda63b49 |
  | JAI404 | Jaipur    | 0*    | 01a2743b-dc82-728a-8b1d-e02495e1dca9 |
  | JAI505 | Jaipur    | 0*    | 01a2743b-e040-7c13-a884-c090b75a310e |
  | PNE101 | Pune      | 0*    | 01a2743b-f867-7dca-9fb0-9345bddcfac1 |
  | PNE202 | Pune      | 0*    | 01a2743b-f3ee-7e5e-8306-3d3385175a89 |
  | PNE303 | Pune      | 5     | 01a2743c-b819-7634-a1dd-ea60dddfd4e7 |
  | PNE404 | Pune      | 5     | 01a2743c-988e-7c03-ba15-e0dcbe024c1c |
  | PNE505 | Pune      | 5     | 01a2743c-b6fe-7e44-90f4-3598d5402b2b |
  | AHM101 | Ahmedabad | 5     | 01a27436-ae48-773b-ad94-db5e40490774 |
  | AHM202 | Ahmedabad | 0†    | 01a27436-cb7e-7e19-96e5-ebc538cf9d84 |
  | AHM303 | Ahmedabad | 5     | 01a27436-d541-7191-995d-05bfa2f27137 |
  | AHM404 | Ahmedabad | 3     | 01a27437-82d0-720c-9cfb-6bb09772d75e |
  | AHM505 | Ahmedabad | 3     | 01a27437-e805-7c6c-bd39-92dab4fc8952 |

  *Subrequest limit hit during concurrent test runs. †Coaching center — query returned no matching places after type filtering.
  AHM firms processed by real dev cron at 10:30 IST. JAI/PNE via `POST /admin/email/morning`.
  All 15 test firms soft-deleted after the test.

- **KV write optimization (migration 0012).** Moved cost tracking, cron reports, and email dedupe from KV to D1. Three new tables: `cost_daily` (atomic upsert — no read-modify-write race), `cron_reports` (per-firm per-day, merged across prep/send phases), `email_log` (morning/news/weekly/freenudge dedupe). All have KV fallback when D1 is unavailable.

  | | Before | After |
  |---|--------|-------|
  | KV writes/firm/day | ~17 | ~6 |
  | D1 rows/firm/day | 0 | ~8 |
  | 100 firms × 30 days KV | 51,000 | 18,000 |
  | 100 firms × 30 days D1 | 0 | 24,000 |
  | KV included (Paid) | 1,000,000/mo | 1,000,000/mo |
  | D1 included (Paid) | — | 50,000,000/mo |

  65% fewer KV writes. Both well within included allowances at 100+ firms.
  Atomic D1 `INSERT ... ON CONFLICT ... SET usd = usd + ?` eliminates the KV read-modify-write race in `flushCost`.

**Fixed (15 Dec 2026):**
- **Cloudflare Queues for cron.** Cron handler now enqueues one job per firm per step onto a Cloudflare Queue (`CRON_QUEUE`). Queue consumer processes one firm per message with max 3 retries and a dead-letter queue. Eliminates subrequest-limit failures at scale. Falls back to inline processing if queue binding is absent.
- **Lead cap enforcement at D1 save point.** Exactly 5 leads per firm per IST day, max 3 per group. Enforced by counting existing D1 rows before each insert — works across re-runs, generate calls, and cron. `_balancePick` Pass 4 (relaxCap) removed.
- **Quick-analyse group prompt tightened.** Groups must be places where people who would pay for the firm's service can be found. Service vs B2B distinction added. Example: for a dental clinic, groups are "parents at schools" (they need dental care) not "wedding venues" (they don't).

**Fixed (24 Dec 2026):**
- **Distance filtering.** Every lead candidate must be within the profile's `customerTravelKm` of the home coordinates. Neighbouring locality searches use a reduced search radius (`max(1, travelKm - distToLocality)`). Candidates beyond the limit are dropped and logged. `distFromHome` is saved on every lead's D1 record.
- **Pool distance filter.** `writePool()` now skips candidates beyond travel distance from home, preventing out-of-range entries from accumulating in the lead pool.
- **Queue consumer concurrency.** `max_concurrency = 10` set in wrangler.toml. Without it, Cloudflare autoscale was conservative with small batches — firms processed nearly sequentially. At 10 concurrent consumers, 500 firms fit in the 90-min prep window.
- **News prefetch removed.** Cron/simulate no longer pre-fetches industry and city feeds before enqueuing. With parallel queue consumers, feeds are cached in KV by the first consumer per industry — subsequent consumers hit cache. The sequential prefetch added latency for negligible benefit.
- **`/admin/cron/simulate` firms filter.** `firms` array in the request body targets specific firms, bypassing slot matching. Dev-only.
- **Prod merge.** Aria subpage (commit 8abc889) merged into local main — clean merge, no conflicts.

**Fixed (25 Dec 2026):**
- **Unified cron path.** `scheduled()` now enqueues jobs to the queue whenever `env.CRON_QUEUE` is bound, regardless of `ENVIRONMENT`. Inline sequential processing is a fallback only when the queue binding is absent. Dev and prod share the same pipeline code (prepare, send, weekly, catchup). Prod-only blocks (B6 shared feeds, lead expiry, creators, rank, error digest) remain gated on `ENVIRONMENT !== 'dev'`.
- **Plan ID from env var.** `/billing/start` and billing cancel/resubscribe now read `env.RAZORPAY_PLAN_MONTHLY` first, with KV key `billing:plan:monthly` as fallback. Prod `[vars]` in wrangler.toml: `RAZORPAY_PLAN_MONTHLY = "plan_UFtjID2pLF9UGm"`.
- **Prod vars in wrangler.toml.** `CRON_BUDGET_MS = "600000"`, `COST_CAP_FIRM = "0.25"`. `COST_CAP_SHARED` defaults to `$0.30` in code (shared news generation).
- **Opus cost excluded from daily cap.** The one-time intelligence run (signup/activation) flushes cost to separate day buckets (`day:activation`, `day:signup`), not the plain `day` used by `budgetCheck`. No code change needed — already the case.
- **`/admin/billing/create-plan` dev-gated.** Route now returns 403 when `ENVIRONMENT !== 'dev'`. Total dev-only admin routes: 13.
- **Admin routes kept for prod:** `/admin/billing/activate` (manual billing activation for support), `/admin/billing/expire` (manual billing expiry), `/admin/billing/list` (billing overview). All require `ADMIN_PASSWORD`.
- **`scout/about.html` added.** Two paragraphs: what Scout does, operated by G7 Capital, Bengaluru. Linked from footer of all scout policy pages.
- **Admin rate limiting.** 5 wrong passwords from one IP in 15 min → IP blocked for 1 hour. KV keys: `admin:block:{ip}` (1h TTL), `admin:fails:{ip}` (15min TTL). Block check at admin entry point; fail recording on all 27 operational admin routes.
- **7 more routes dev-gated (total 20).** `/admin/test-news-email`, `/admin/backfill-type-rules`, `/admin/backfill-email-index`, `/admin/feed-test`, `/admin/scout-reset`, `/admin/reset-scout-usage`, `/admin/run-prod-tasks` now return 403/404 when `ENVIRONMENT !== 'dev'`.
- **Per-lead fit reason from Haiku.** `generateLeadMessages` now asks Haiku for a `fit_reason` per lead (using lead name, type, rating). Overrides the route-level pitch if present; falls back if Haiku omits it. No extra API call.
- **2 more dev-only routes (total 22).** `/admin/firms/deleted` (soft-deleted firm codes) and `/admin/budget-check` (what the daily cap counts). Both read-only, used by `scripts/verify-leads.sh`.
- **1 more dev-only route (total 23).** `/admin/billing/plan-check` asks Razorpay (read-only) whether the monthly plan ID exists for the worker's keys. Dev's `RAZORPAY_PLAN_MONTHLY` was a placeholder, which broke upgrades; it is now the test-mode plan. Prod keeps the live plan.
- **1 more dev-only route (total 24).** `/admin/test-reset-link` runs the real password-reset code and returns the token, so `tests/e2e-journey.spec.js` can prove a reset link works once. It only works for firms whose email is on Resend's test domain (`@resend.dev`).
- **Future days refused.** `/admin/cron/simulate` returns `future_day_requires_dry_run` for a day after today (IST) unless `dryRun: true`. `/admin/generate-leads` always refuses one. A real run on a future day blocks that day's real morning run.
- **`/admin/run-prod-tasks` route.** Dev-only. Runs all 5 prod-only cron jobs (B6 shared feeds, lead expiry, local creators, rank check, error digest) on demand. Returns detailed JSON report with timing and cost per section.

---

## Plan requirements

### Workers Paid plan required ($5/month)

The Workers Free plan has these hard limits that block production use with more than 2-3 firms:
- **1,000 KV writes/day** — exhausted during 15-firm test; production needs ~6 KV writes + ~8 D1 rows per firm per day (after migration 0012)
- **1,000 subrequests per invocation** — leads + AI calls for 5+ firms exceed this
- **100s HTTP timeout** — simulate route can't process more than 2-3 firms
- **No `limits.cpu_ms`** — can't raise the 30s CPU time limit

After upgrading, set `CRON_BUDGET_MS = 600000` (10 min) in Cloudflare dashboard.

### Resend plan

Free plan: 100 emails/day, 3,000/month. For N paying firms:
- Morning email: 1 per firm per day = N/day
- News email: 1 per firm per day = N/day
- Weekly email: 1 per firm per week
- Budget alerts, billing receipts: occasional

**Sizing:** Up to 50 firms → Free plan is sufficient (100 emails/day handles 50 morning + 50 news). Beyond 50 firms → Resend Pro ($20/month, 50,000 emails/month).

---

## Post-launch fixes

Known small faults, left on purpose until after launch.

| Severity | Fault | Where |
|---|---|---|
| Medium | A firm with few areas and only 1 or 2 groups on after a refresh can still get 2 short mornings (0 or 1 lead) before the next refresh. After 2 short mornings (under 5 leads) the refresh is allowed after 2 days instead of 7. In a 16-day test: 6 short mornings, was 9. Getting 5 every day would need a refresh about every 3 days. | `refreshWaitMs`, `_runLeadsV2` |
| Medium | A group the owner turned off can come back under a new name when Google's place type also differs: "Dentists" off, "Dental Clinics" on; "Corporate Offices" off, "IT Companies" on. The AI is told not to do this, but for choices made before 27 Dec 2026 the first refresh does not tell it. | `ownerSaidNo`, `ownerOffNote` |
| Low | Same, in an AI outage for a firm whose profile is missing: "Fitness Centres" off, "Gyms" on (the plain profile has no place types). | `plainLeadProfile` |
| Low | Free leads: part of a group name can stay ("Gyms love us" for "Gyms & Fitness Centres"). | `hideGroupNames` |
| Low | Free leads: a lead name shortened by the AI can read badly ("Hi Smile business"), and a sentence can start with a small "businesses". | `hideGroupNames` |
| Low | A check-in from a phone whose clock is slow can lose to the older saved plan, without a message. Found by reading, not tested. | `analysisTime`, `keepFullAnalysis` |
| Low | A Settings page left open during a refresh, then used, turns off the new groups it did not show. | `POST /scout/lead-profile`, confirm |
| Low | A group turned on during a lead run may not be searched until the next refresh. | `_queuePtr` saved by the lead run |
| Low | Weekly email: a win is not counted if the customer was added weeks ago, marked Won on the Customers page, and a reply is logged for them later the same day through the lead buttons. The two places write times in different formats, so the later event sorts first. | `cloudflare-worker.js`, `WON_ONCE` (sort by `REPLACE(e.at, ' ', 'T')`) |
| Medium | Regulars page shows the firm code (also the owner's login code) instead of the business name if Google was not connected when regulars was set up. Connecting Google later does not correct it until regulars is saved again. The printed card says only "Welcome". | regulars setup, `regular:code:` |
| Medium | The language picked in the full analysis form is ignored for messages: Hindi or Tamil still gives Hinglish. For Hindi, choosing it in Setup or Settings works. | `scout/onboard.html` |
| Medium | A Zomato or Swiggy link pasted without https, with spaces, or as the app's share text is accepted but gives a dead button. | order links save |
| Medium | The bring-back message for regulars is always English, and without a Google listing reads "We miss you at . 10% off". | regulars bring-back |
| Low | If an AI message over 500 characters is cut exactly through an emoji, the whole Today list goes blank. Very rare. | `generateLeadMessages` (`slice(0, 500)`), `scout/today.html` |
| Low | Setup: Print before Finish says "Regulars not set up yet". | `scout/setup.html`, regulars setup |
| Low | Two joins by one phone at the same instant make a duplicate regular. A real double tap does not. | `POST /r/join` |
| Low | The Zomato box accepts any website, including look-alikes and Swiggy links. Only the owner sees them. The buttons appear only if Google is connected, and the analysis does not use the links. | order links save |
| Low | "My link" with a zoma.to short link shows customers a "leaving" page. | My link redirect |
| Low | After a language switch, reminders for leads already contacted keep the old language. Hindi reply drafts come in Hinglish when the AI is down. | `regenBatch5`, reply drafts |
| Low | The quick form loses its 3 answers on reload, and shows only "unauthorized" if the session has ended. | `scout/quick.html` |
| Low | Renamed groups (the app has no rename button, only the server route): new leads still come under the old name, a name of only spaces is accepted, and two groups with the same name can't be switched separately. | `POST /scout/lead-profile` |
| Medium | News: if Google and Bing both fail at the first run after midnight, every firm sharing those feeds has no news and no news email all day, even if the feeds are back at 00:30: the empty result is kept for the day. Next day is normal. | `fetchIndustryFeeds`, `fetchCategoryFeeds` |
| Medium | News: one AI error during a firm's preparation slot means no news email that day. The later retry redoes leads, not news. Opening the dashboard usually brings the page back. | `_prepareForFirm` (`keep` when `newsStatus` is `error`) |
| Medium | Small towns see the same city stories on several days: about 70% repeats with 3 to 6 local stories a week. Nothing remembers earlier days, and stories up to 7 days old show no date. | city feed, `buildDailyNews` |
| Medium | When Google News fails and Bing is used, links on the page are broken and the email has no links or source names. The Bing link format was not checked live. | `_parseRssItems`, `emailSafeUrl` |
| Medium | Before the firm's preparation slot (about 6:00 to 7:30 for 08:00) the News page says "No news yet — Scout is getting set up", even to old customers. An empty day or a server error shows the same text. | `GET /scout/news`, `scout/news.html` |
| Low | News: the $0.30 SHARED cap never counts anything, because feeds are free and nothing is booked to it. | SHARED bucket |
| Low | News feeds are shared per full address, not per city, so two areas of one city fetch the same (free) feeds twice. | city feed key |
| Low | News: "Lucknow, Uttar Pradesh" searches the whole state. City names in Hindi script, and firms with no city, share one slot, so a Delhi firm can get Lucknow news. | city feed key |
| Low | News: the same story can appear twice, if the AI repeats a number or two outlets word it differently. | news picker |
| Low | News: a bad or cut-off AI answer gives 2 or 3 plain headlines with no "Do this" for the day. | news picker |
| Low | News: the AI's own words are not checked, so a made-up number or a pasted web address can show as plain text (never as a link). Story titles and links always come from the feed. | news picker |
| Low | News: stories dated in the future are kept and put first. | `_parseRssItems` |
| Low | A tampered unsubscribe link changes nothing but says "You're unsubscribed". Opening a real link unsubscribes at once, so a mail scanner could trigger it. | unsubscribe page |
| Low | If the mail service refuses only the news email, it is not retried. The same send job delivered twice at the same instant sends two news emails. | `sendNewsEmail` |
| Low | `/scout/news` answers with error 500 when the AI is down. | `GET /scout/news` |
| Low | Feed and AI calls for news have no time limit. Found by reading, not tested. | news feeds and picker |

---

## Privacy: how it works

- **Consent.** Sign-up has three empty boxes (notice, Terms, 18 or older). The server refuses the sign-up without all three, and saves the account, time, notice version and exact words in `consents`. The regulars card and the contact link do the same for end customers. If you change the words, give the notice a new version in both the page and the worker.
- **End customers.** "Leave or change my details" opens `scout/my-details.html`. They type their number and choose to stop messages or be removed: an entry they made themselves is erased. A record the owner made is marked "Asked to be removed — please delete" on the Customers page, because anyone could type somebody else's number.
- **Closing an account** (Settings > My data). Billing stops first; if Razorpay does not confirm, the account stays open and says so. Then the login is locked, every session ends, and an email gives a private download link for 30 days (link and old password both needed). Erased after 1 year.
- **Reopening a closed account** on prod has no button yet (`/admin/firms/restore` is dev-only). Within the year a developer can do it: delete its row in `closures`, remove `deleted_at` from the account record and put the email index back. The nightly job never erases a reopened account.
- **Nightly clean-up, 02:30 IST**, on prod and dev (only when the cron is on): closed accounts after 1 year; logs, errors and email records after 1 year; leads never used after 30 days, except the Google place ID; leftover search results after 30 days; payment records 8 years after closing. Results are in the cron report under `retention`; faults go to the error email.
- **Backups.** Cloudflare can restore the database to any minute of the last 30 days on the paid plan (7 days on the free plan). Erased data stays in that history until it runs out. **After any restore, run the clean-up again, and erase again the customers deleted since then.**
- **Data Protection Board link.** On 28 December 2026 we could not confirm a working Board website, so the pages link to the IT Ministry's data-protection page. Change it once the Board's complaint page is live (`signup.html`, `privacy.html`, `assets/customer-notice.js`).
- **Not built:** the notice in other Indian languages. The page tells people to write in for it. Ask the lawyer what is needed before 13 May 2027.

## If data leaks: breach plan

**A breach is** any unauthorised access, leak, loss or change of personal data. If unsure, treat it as one.

**In charge:** Pallav. **Backup:** [name, phone]. **Lawyer:** [name, phone].

**First hour**
1. Write down the time you found out. All deadlines run from here.
2. Stop it: switch off the affected route, change the exposed key or password, end all sessions.
3. Save the evidence: export logs, take notes. Delete nothing.

**Within 6 hours: CERT-In (applies now).** Email incident@cert-in.org.in or call 1800-11-4949. Say what happened, when, which systems, and what you have done.

**Without delay: Data Protection Board (from 13 May 2027).** What happened, how big, when, where, and the likely effect. Report every personal data breach, even a small one.

**Without delay: every affected person (from 13 May 2027; good practice now).** By email or in the app. If it is a firm's customer data, tell the firm at once and help it inform its customers.

**Within 72 hours: full report to the Board.** Updated details, cause, fixes, anything known about who did it, steps to stop a repeat, and proof that people were told.

**Also tell:** the supplier involved and the lawyer.

**Message to affected people:** "On [date] we found that [what happened]. It involved your [data]. This could mean [likely effect]. We have [action taken]. Please [change your password / watch for suspicious messages]. Questions: [name], [email, phone]. We are sorry."

**Afterwards:** write one page on cause, fix and dates. Keep logs for at least one year. Practise this once a year.

---

## Risks

1. **Prod D1 not connected yet.** The database is ready, but until the new worker is deployed, any route that touches D1 returns null or skips silently. Billing, leads, customers, errors, link tracking all depend on D1.

2. **Prod cron runs full schedule.** First deploy will trigger news generation, digest, creators, rank, expire cycles immediately on the next 30-min mark. If no firms exist in prod KV, these are no-ops, but monitor the first few runs.

3. **CORS.** Browsers may read the API only from `https://gsevnservices.in` and `https://www.gsevnservices.in` on prod, and only from `https://gsevnservices.github.io` on dev. The dev origin covers every GitHub Pages site of the same account, because an origin has no folder. A new site address must be added to `CORS_PROD` in the worker first, or the site stops working there.

3b. **Page rules (CSP) are a stopgap.** Every page carries a `<meta>` rule that limits what it loads and where it can send data. It still allows inline scripts, and a `<meta>` rule cannot stop other sites from framing the page. Real headers come with the Cloudflare move. A new outside service must be added to the rule of the page that uses it. Before launch, make one test-mode payment on dev and check the Razorpay window opens and closes normally.

3c. **Passwords.** Stored with PBKDF2-SHA256, a random salt and 100,000 rounds. That is the most Cloudflare Workers allows: on 28 December 2026 we ran it on Cloudflare's own servers, and 100,001 rounds was refused ("iteration counts above 100000 are not supported"). It works on a computer with `wrangler dev`, so test this only on Cloudflare. OWASP advises 600,000 rounds, so the 10-character minimum, the password rules and the login limits carry more of the weight. The rules are in `passwords.js`, next to the list of the 10,000 most common passwords (SecLists, MIT licence, noted in the file). Refused at sign-up, reset, change and admin reset: anything on the list, a listed word with a few digits or signs around it, repeats, keyboard runs, and the owner's phone number, email name or username. At sign-up the username does not exist yet, so only the other checks apply there. The worker imports this file, so the two are always deployed together.

4. **Admin brute-force protection.** All `/admin/*` routes have KV-based rate limiting: 5 wrong passwords from one IP in a 15-minute window → that IP is blocked for 1 hour. KV keys: `admin:block:{ip}` (1h TTL) and `admin:fails:{ip}` (15min TTL). No rate limiting on non-admin routes beyond cost caps — monitor for abuse after launch.

5. **Morning email deduplication.** Dedupe keys are stored in KV with TTLs. Prod KV is empty — no risk of false deduplication, but the first morning email run will generate for all paid firms simultaneously.

6. **Workers Free plan limits.** See "Plan requirements" above. Must upgrade before launch.

7. **KV Free vs Paid tier.** Even on Workers Paid, KV may still be on the Free tier (1,000 writes/day, resets midnight UTC). The Workers Paid plan includes 1M KV writes/month only if the account's billing plan covers KV. Verify via Cloudflare dashboard → Workers & Pages → Plan → check "KV" shows paid tier. The 15 Dec 2026 test hit the 1,000/day limit after ~60 firm creation+analysis cycles. Production at steady state uses ~6 KV writes/firm/day (after migration 0012), so 100 firms = 600 writes/day — fits the free tier. But test/development cycles burn through it fast.

8. **Queue DLQ monitoring.** Messages that fail 3 times land in `g7-cron-prod-dlq`. The worker reads this queue itself and lists each lost job at the top of the next day's admin error email (`Scout errors — date`, needs `ADMIN_EMAIL`). A message in the DLQ means a firm missed its morning pipeline. `/admin/cron/simulate` is dev-only and can't re-trigger it on prod; use `/admin/run-morning` (one firm at a time; the morning email only sends 06:00–11:00 IST, or up to an hour after a later chosen time).
