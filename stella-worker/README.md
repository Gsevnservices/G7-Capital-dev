# Stella's worker

The server behind `stella/app/`: shop profiles, photos, jobs and finished content. **Dev only for now.**

| File | What it does |
|---|---|
| `src/index.js` | All addresses, limits and rules. The limits are at the top |
| `src/checks.js` | Checks on forms, photos and finished files |
| `src/storage.js` | Where files are kept: Workers KV now, R2 later |
| `src/email.js` | The "Your content is ready" email |
| `migrations/` | The database tables. 0002 adds the steps and the heartbeat |
| `wrangler.toml` | Cloudflare settings, dev only |

## Tests

Everything runs on this computer with an empty pretend database. Nothing is sent to Cloudflare or anyone else.
Run from the main folder; it takes about 30 seconds and needs ports 8787, 8791 and 8793 to be free:

```bash
source .env.local && node --test stella-worker/test/*.test.mjs
```

The same tests with files in R2 instead of KV:

```bash
source .env.local && STELLA_TEST_STORE=r2 node --test stella-worker/test/*.test.mjs
```

`test/fake-g7/` is a pretend G7 login server and `test/storage-worker/` holds both file stores side by side. Never deploy either.

## Moving to R2 (before real shops)

KV holds files up to 25 MB, so a finished reel may not be bigger than that (`src/checks.js`).

1. Turn on R2 in the Cloudflare dashboard and create the bucket `g7-stella-dev`.
2. In `wrangler.toml`, set `STORAGE = "r2"` and remove the `#` from the three R2 lines.
3. Run the tests, then deploy.

Files already in KV do not move by themselves. Copy them first, or start with an empty database.
