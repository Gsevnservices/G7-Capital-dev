// ─────────────────────────────────────────────────────────────
// Marks existing G7 Workspace accounts with product: "alex", so
// the new worker lets them use Alex. See docs/LAUNCH.md section 8b.
//
// Look only (default):  node scripts/set-alex-product.mjs prod CODE1 CODE2
// Really change them:   node scripts/set-alex-product.mjs prod CODE1 CODE2 --apply
//
// Prints firm codes and the product field only. Never touches an
// account that already has a product, and changes no other field.
// Needs CLOUDFLARE_API_TOKEN (run: set -a; source .env.local; set +a)
// ─────────────────────────────────────────────────────────────
const SPACES = { prod: 'df5fd3fe75ef4e619c861237df4fc83b', dev: '25f358b17843460c9429d88dcaca569f' };
const args = process.argv.slice(2);
const apply = args.includes('--apply');
const [where, ...codes] = args.filter((a) => a !== '--apply');
if (!SPACES[where] || !codes.length) { console.log('Usage: node scripts/set-alex-product.mjs prod|dev CODE... [--apply]'); process.exit(1); }

const CF = 'https://api.cloudflare.com/client/v4/accounts';
const headers = { Authorization: 'Bearer ' + process.env.CLOUDFLARE_API_TOKEN };
const account = process.env.CLOUDFLARE_ACCOUNT_ID || ((await (await fetch(CF, { headers })).json()).result || [])[0]?.id;
if (!account) { console.log('Could not reach the Cloudflare account. Load .env.local first.'); process.exit(1); }
const urlOf = (code) => `${CF}/${account}/storage/kv/namespaces/${SPACES[where]}/values/${encodeURIComponent('auth:users:' + code)}`;

let failed = 0;
for (const raw of codes) {
  const code = raw.toUpperCase();
  const got = await fetch(urlOf(code), { headers });
  if (!got.ok) { console.log(code, '| not found, skipped'); failed++; continue; }
  const user = await got.json();
  if (user.product) { console.log(code, '| already', user.product, '| left alone'); continue; }
  if (!apply) { console.log(code, '| product missing | would set to alex'); continue; }
  const put = await fetch(urlOf(code), { method: 'PUT', headers, body: JSON.stringify({ ...user, product: 'alex' }) });
  console.log(code, put.ok ? '| set to alex' : '| FAILED ' + put.status);
  if (!put.ok) failed++;
}
process.exit(failed ? 1 : 0);
