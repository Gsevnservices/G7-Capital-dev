# Stella's worker

The server behind `stella/app/`: shop profiles, photos, jobs and finished content. **Dev only for now.**

| File | What it does |
|---|---|
| `src/index.js` | All addresses, limits and rules. The limits are at the top |
| `src/checks.js` | Checks on forms, photos and finished files |
| `src/email.js` | The "Your content is ready" email |
| `migrations/0001_init.sql` | The database tables |
| `wrangler.toml` | Cloudflare settings, dev only |

## Tests

Everything runs on this computer with an empty pretend database. Nothing is sent to Cloudflare or anyone else.
Run from the main folder; it takes under a minute and needs port 8787 to be free:

```bash
source .env.local && node --test stella-worker/test/api.test.mjs stella-worker/test/pages.test.mjs
```

`test/fake-g7/` is a pretend G7 login server for these tests. Never deploy it.
