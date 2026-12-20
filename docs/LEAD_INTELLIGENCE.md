# Lead Intelligence System (v2)

## Overview

The v2 lead intelligence system replaces the single-pass Sonnet profile generation with a multi-pass Opus analysis that produces structured search routes, geocoded areas, and a scored search queue.

## Architecture

### Signup Flow

1. User submits business info via `/scout/quick-analyse`
2. `generateIntelligenceProfile()` calls Opus 5.5 with a 5-pass prompt:
   - **Pass 1 — Understand**: users, payers, influencers, gatekeepers, triggers, seasons, travel distance, competition, substitutes
   - **Pass 2 — Generate routes**: WHO × WHERE × WHEN × RELATIONSHIP (10–15 candidates)
   - **Pass 3 — Score**: 6 axes (buyLikelihood, dealSize, mapsPrecision, phoneReachability, volume, novelty), composite cutoff 5.0
   - **Pass 4 — Critic**: removes implausible, competitor, generic, low-volume routes
   - **Pass 5 — Search specs**: precise Google place type, keywords, buyer/partner pitch
3. Home area + up to 8 neighbour localities geocoded via Google Geocoding API
4. Search queue built: route × locality, sorted by effective score (route score × distance multiplier)
5. Profile saved with `version: 2`, backward-compatible `groups` field for existing code

### Daily Lead Run (`_runLeadsV2`)

1. **Pool first**: use leftover places from `lead_pool` KV (purge expired, filter competitors + no-phone)
2. **Skip if enough**: if pool has ≥5 candidates, go straight to pick+save
3. **Walk search queue** from `_queuePtr`:
   - Check `search_log` (D1): skip if previous search found 0 new places
   - **Free IDs-only Text Search** (`placesTextSearchIdsOnly`): field mask `places.id`, $0/call. Checks for new place IDs not already in `customers`
   - **Skip if no new IDs**: log and advance pointer
   - **Paid Text Search** (`placesTextSearchRestricted`): $0.035/call, `includedType` for strict type filtering, `locationRestriction` rectangle
   - Light filter: `filterPlacesCandidates` (already-sent, phone, competitor)
   - Log to `search_log` D1 table
   - Max 2 paid searches per day
4. **Pick top 5** balanced across routes (3-pass: 1→2→3 per route)
5. **Place Details** only for picks missing phone
6. **Enrich** + classify phone + determine channels
7. **Generate messages** via Haiku
8. **Save** to D1 `customers` table, update route stats, cache to KV

### V2 Dispatch in `runLeadsForFirm`

- `profileJson.version === 2` → dispatch to `_runLeadsV2()`
- Existing firms without v2 profile → `upgradeToIntelligenceProfile()` on next scheduled run (Opus call)
- V1 profiles continue to use the existing search path

## Search Log (D1)

Migration: `migrations/0014_search_log.sql`

```sql
CREATE TABLE search_log (
  id, firm_code, route_id, query, area, page, day,
  new_count, total_count, created_at
);
```

Indexes: `(firm_code, route_id, area, new_count)` for skip-empty lookups, `(firm_code, day)` for daily reporting.

Functions:
- `_logSearch()` — write after every search
- `_getLastSearch()` — read before searching (skip if `new_count = 0`)

## Learning (Spec 6)

### Route Stats

Each route in `profileJson.routes[].stats` tracks: `produced`, `contacted`, `won`, `notRelevant`.

Updated in the `/scout/leads/action` handler when user marks leads.

### Queue Re-sorting

On feedback:
- **Won leads**: route gets a boost multiplier (up to 2.0×)
- **High not-relevant rate** (>50% of produced, ≥5 not-relevant): route gets 0.5× penalty
- Search queue re-sorted by `effectiveScore × learningMultiplier`

### Refresh

When >80% of search queue is consumed:
1. Flag set in KV (`scout:refresh:{firm}`) with spent route stats
2. Next daily run detects flag → calls `upgradeToIntelligenceProfile()` to regenerate routes
3. New profile replaces old, fresh queue starts from pointer 0

## Cost Estimates

### Per Signup

| Item | Cost |
|------|------|
| Opus 5.5 intelligence calls ×2 (~2K in, ~4K out each, $4/$20 per M) | ~$0.18 |
| Geocoding (1 home + ~6 neighbours) | ~$0.035 |
| Free lead preview (1 Text Search + 0–1 Details) | ~$0.045 |
| **Total** | **~$0.26** |

### Per Day (Existing Firm)

| Item | Cost |
|------|------|
| Free IDs-only Text Search (pre-checks) | $0 |
| Paid Text Search (max 2/day) | $0.07 |
| Place Details (only picks missing phone) | $0.05 |
| Haiku messages (5 leads) | ~$0.01 |
| **Total** | **~$0.13** |

Refresh day (every few weeks): add ~$0.18 for two Opus calls.

## Key Files

- `cloudflare-worker.js`:
  - `generateIntelligenceProfile()` — Opus multi-pass profile generation
  - `_runLeadsV2()` — queue-based daily lead run
  - `upgradeToIntelligenceProfile()` — v1→v2 upgrade
  - `_logSearch()` / `_getLastSearch()` — search log D1 operations
  - `placesTextSearchIdsOnly()` — free IDs-only search
  - `placesTextSearchRestricted()` — paid search with strict type + locationRestriction
  - `geocodeAddress()` — Google Geocoding API
- `migrations/0014_search_log.sql` — D1 migration

## Model Constants

```javascript
var OPUS_MODEL = 'claude-opus-5-5';   // $4/M input, $20/M output
var HAIKU_MODEL = 'claude-haiku-5-5'; // $0.10/M input, $0.50/M output
```
