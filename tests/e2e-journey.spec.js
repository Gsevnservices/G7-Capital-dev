// End-to-end journey tests for Scout on the DEV site and DEV worker.
//
// Run:  set -a; source .env.local; set +a; npx playwright test e2e-journey --workers=4 --reporter=line
//
// - Every test makes its own new firm and soft-deletes it at the end.
// - Payment is simulated with /admin/test-webhook (no real Razorpay checkout).
// - Emails go to Resend's test address, never to a person.
// - No screenshots or traces. Tokens and passwords are never printed.
// - Spends real AI and Google money (about $1 to $2 a run). Each test prints its cost.
// - The worker allows 20 sign-ups an hour from one address, so at most 2 runs an hour.

const { test, expect } = require('@playwright/test');

const SITE = 'https://gsevnservices.github.io/G7-Capital-dev';
const API = 'https://g7-proxy-dev.gsevnservices.workers.dev';
const KEEP = ['PSH967', 'VGM917', 'TEST18', 'TEST19', 'TEST20', 'TEST21']; // never delete these

// A real Google listing, searched by name on the quick form
const LISTING = { name: 'Third Wave Coffee', area: 'Koramangala, Bangalore', sells: 'Speciality coffee, sandwiches and desserts', avg: '400' };

test.use({ screenshot: 'off', trace: 'off', video: 'off', actionTimeout: 20000, navigationTimeout: 45000 });
test.describe.configure({ mode: 'parallel', timeout: 480000 });

// ── Helpers ──────────────────────────────────────────────────

// Remove anything that looks like a token from text before printing it
const clean = (s) => String(s).replace(/\x1b\[[0-9;]*m/g, '').replace(/[0-9a-f]{8}-[0-9a-f-]{27,}/gi, '[hidden]').replace(/[0-9a-f]{24,}/gi, '[hidden]').replace(/\s+/g, ' ').slice(0, 260);

async function api(method, path, { token, body } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const r = await fetch(API + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  let json = {};
  try { json = await r.json(); } catch (e) { /* not JSON */ }
  return { status: r.status, json };
}
const admin = (path, body) => api('POST', path, { body: { adminPassword: process.env.ADMIN_PASSWORD, ...body } });
async function d1(query) {
  const r = await admin('/admin/d1', { query });
  if (r.status !== 200) throw new Error('D1 query failed: ' + r.status + ' ' + (r.json.error || ''));
  return r.json.results;
}

let counter = 0;
function newOwner(info) {
  const id = Date.now().toString(36) + info.parallelIndex + (counter++);
  return { biz: LISTING.name + ' E2E', name: 'Test Owner', email: `delivered+e2e${id}@resend.dev`, phone: '9' + String(Date.now()).slice(-9), password: 'E2e-' + id + '-pass' };
}

// Runs one named step. A failure is printed and remembered, and later steps still run.
function stepper(label) {
  const failures = [];
  const step = async (name, fn) => {
    try {
      const note = await fn();
      console.log(`PASS | ${label} | ${name}${note ? ' | ' + clean(note) : ''}`);
      return true;
    } catch (e) {
      failures.push(name);
      console.log(`FAIL | ${label} | ${name} | ${clean(e.message)}`);
      return false;
    }
  };
  return { step, failures };
}

async function signUp(owner) {
  const r = await api('POST', '/auth/signup-free', { body: { businessName: owner.biz, name: owner.name, email: owner.email, phone: owner.phone, password: owner.password } });
  if (!r.json.token) throw new Error('sign-up failed: ' + r.status + ' ' + (r.json.error || ''));
  return { firm: r.json.firmCode, token: r.json.token };
}

// Put the session in the browser the same way signup.html does
async function openAs(page, s, path) {
  await page.goto(SITE + '/scout/terms.html');
  await page.evaluate((v) => {
    localStorage.setItem('g7_session_token', v.token);
    localStorage.setItem('g7_firm_code', v.firm);
    localStorage.setItem('g7_session_firm', v.firm);
  }, s);
  await page.goto(SITE + path);
}

async function quickAnalyse(s) {
  const r = await api('POST', '/scout/quick-analyse', { token: s.token, body: { businessName: LISTING.name, whatYouSell: LISTING.sells, avgTransaction: LISTING.avg, area: LISTING.area, language: 'English', businessType: 'cafe' } });
  if (r.status !== 200) throw new Error('quick analysis: ' + r.status + ' ' + (r.json.detail || r.json.error || ''));
}
const profileOf = async (s) => (await api('GET', '/scout/lead-profile', { token: s.token })).json.profile;

// Simulated payment: the same activation work as the real webhook, including the Opus upgrade.
async function pay(s) {
  const r = await admin('/admin/test-webhook', { event: 'subscription.activated', firmCode: s.firm, plan: 'monthly' });
  if (r.status !== 200) throw new Error('test-webhook: ' + r.status + ' ' + (r.json.error || ''));
  // The Opus upgrade runs on the queue, a minute or two after the reply
  await expect.poll(async () => (await profileOf(s)).source || 'opus', { timeout: 300000, intervals: [5000] }).not.toBe('sonnet_preview');
}

// Print the cost, soft-delete the firm, then prove it from the stored records.
async function finish(label, s, step) {
  if (!s || !s.firm) return;
  await step('cost recorded', async () => {
    const rows = await d1(`SELECT day, usd FROM cost_daily WHERE firm_code = '${s.firm}'`);
    console.log(`COST | ${label} | ${s.firm} | ${rows.reduce((a, r) => a + r.usd, 0).toFixed(4)}`);
  });
  await step('test firm soft-deleted', async () => {
    if (KEEP.includes(s.firm)) throw new Error('refusing to delete a protected firm');
    const r = await admin('/admin/firms/soft-delete', { firmCode: s.firm });
    expect(r.status).toBe(200);
    const bill = await d1(`SELECT status FROM billing WHERE firm_code = '${s.firm}'`);
    expect(bill[0] && bill[0].status).toBe('cancelled');
    const mail = await d1(`SELECT value_json FROM firm_settings WHERE firm_code = '${s.firm}' AND key = 'morningEmail'`);
    expect(JSON.parse(mail[0].value_json).on).toBe(false);
    // Cloudflare KV can serve the old record for up to a minute, so keep checking
    await expect.poll(async () => ((await admin('/admin/firms/deleted', {})).json.firms || []).some((f) => f.firmCode === s.firm), { timeout: 90000, intervals: [5000] }).toBe(true);
    return s.firm;
  });
}

test.beforeAll(() => {
  if (!process.env.ADMIN_PASSWORD) throw new Error('Load .env.local first (see the top of this file)');
});

// ── 1. Free sign-up to results page ──────────────────────────
test('1 free signup to results', async ({ page }, info) => {
  const L = '1 free signup'; const { step, failures } = stepper(L); const o = newOwner(info); const s = {};
  try {
    await step('sign-up form creates the account', async () => {
      await page.goto(SITE + '/scout/signup.html?plan=free');
      await page.fill('#businessName', LISTING.name); await page.fill('#yourName', o.name);
      await page.fill('#email', o.email); await page.fill('#phone', o.phone);
      await page.fill('#password', o.password); await page.fill('#confirmPassword', o.password);
      await page.click('#submitBtn');
      await expect(page.locator('#successOverlay')).toHaveClass(/show/, { timeout: 30000 });
      s.firm = (await page.locator('#successFirmCode').textContent()).trim();
      s.token = await page.evaluate(() => localStorage.getItem('g7_session_token'));
      expect(s.firm).toMatch(/^[A-Z0-9]{6,8}$/);
      return s.firm;
    });
    await step('browser remembers which firm signed up', async () => {
      // scout.js files every saved item under g7_session_firm; without it two firms on one phone share data
      expect(await page.evaluate(() => localStorage.getItem('g7_session_firm'))).toBe(s.firm);
    });
    await step('real Google listing found and picked', async () => {
      await page.click('#successBtn'); await page.waitForURL(/quick\.html/);
      await page.fill('#bizName', LISTING.name); await page.fill('#bizArea', LISTING.area);
      await page.click('#searchPlacesBtn');
      await page.locator('.place-item').first().click({ timeout: 30000 });
      return page.locator('.place-item .place-name').first().textContent();
    });
    await step('quick analysis finishes', async () => {
      await page.locator('#step1Next button').click();
      await page.fill('#whatSell', LISTING.sells); await page.fill('#avgSpend', LISTING.avg);
      await page.locator('#step2 .next-btn').click();
      await page.click('#submitBtn');
      await page.waitForURL(/result\.html/, { timeout: 150000 });
    });
    await step('headline', async () => {
      const h = page.locator('.free-headline');
      await expect(h).toHaveText(/Scout found [1-9]\d* businesses .*that could (hire|buy from)/, { timeout: 45000 });
      return h.textContent();
    });
    await step('exactly 1 lead, with a name and a message', async () => {
      await expect(page.locator('.free-lead-card')).toHaveCount(1);
      await expect(page.locator('.free-lead-name')).not.toBeEmpty();
      await expect(page.locator('.free-lead-msg')).not.toBeEmpty();
    });
    await step('blurred rows shown and really blurred', async () => {
      const rows = page.locator('.blurred-row'); const n = await rows.count();
      expect(n).toBeGreaterThan(0);
      const blur = await rows.first().evaluate((e) => [e, ...e.querySelectorAll('*')].some((x) => /blur/.test(getComputedStyle(x).filter)));
      expect(blur).toBe(true);
      return n + ' rows';
    });
    await step('blurred businesses are not sent to the browser', async () => {
      const r = await api('GET', '/scout/free-preview', { token: s.token });
      for (const row of r.json.blurredRows) expect(Object.keys(row).sort()).toEqual(['distance', 'group']);
    });
    await step('projection line', async () => {
      const p = page.locator('.free-projection');
      await expect(p).toHaveText(/Win \d+.\d+ new customers a month = .*new revenue/);
      return p.textContent();
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 2. Free user on paid pages ───────────────────────────────
test('2 free user is locked out of paid pages', async ({ page }, info) => {
  const L = '2 free locked'; const { step, failures } = stepper(L); let s = {};
  try {
    s = await signUp(newOwner(info));
    for (const [path, text] of [['today', 'Unlock your full plan'], ['pipeline', 'Unlock your customers'], ['index', 'Unlock your full plan'], ['news', 'Unlock your full plan']]) {
      await step(`${path}.html shows the unlock card`, async () => {
        await openAs(page, s, `/scout/${path}.html`);
        await expect(page.getByText(text, { exact: true }).first()).toBeVisible({ timeout: 30000 });
        await expect(page.locator('a[href="pricing.html"]:visible').first()).toBeVisible();
      });
    }
    await step('full analysis returns 402', async () => {
      expect((await api('GET', '/scout/full-analysis', { token: s.token })).status).toBe(402);
    });
    await step("today's leads return no leads", async () => {
      const r = await api('GET', '/scout/leads/today', { token: s.token });
      expect(r.status === 402 || r.json.free === true).toBe(true);
      expect((r.json.leads || []).length).toBe(0);
      return 'status ' + r.status;
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 3. Payment, Opus upgrade, Today page ─────────────────────
test('3 payment activates and upgrades', async ({ page }, info) => {
  const L = '3 payment'; const { step, failures } = stepper(L); let s = {};
  try {
    s = await signUp(newOwner(info));
    await step('free profile is the Sonnet preview', async () => { await quickAnalyse(s); expect((await profileOf(s)).source).toBe('sonnet_preview'); });
    await step('payment runs the Opus upgrade', async () => {
      await pay(s);
      const opus = async () => ((await d1(`SELECT opus FROM cost_daily WHERE firm_code = '${s.firm}' AND day LIKE '%:activation'`))[0] || {}).opus || 0;
      await expect.poll(opus, { timeout: 30000 }).toBeGreaterThan(0);
      return 'Opus $' + (await opus()).toFixed(4);
    });
    await step('billing is active', async () => {
      const b = (await api('GET', '/billing/status', { token: s.token })).json;
      expect(b.isActive).toBe(true); expect(b.status).toBe('active');
    });
    await step('profile is v2 with routes', async () => {
      const p = await profileOf(s);
      expect(p.version).toBe(2); expect(p.routes.length).toBeGreaterThanOrEqual(4);
      return p.routes.length + ' routes';
    });
    await step('today.html loads for the paid user', async () => {
      const errors = []; page.on('pageerror', (e) => errors.push(e.message));
      await openAs(page, s, '/scout/today.html');
      await expect(page.locator('#leadsSection')).toBeVisible({ timeout: 45000 });
      await expect(page.locator('.unlock-card:visible')).toHaveCount(0);
      expect(page.url()).toContain('today.html');
      expect(errors).toEqual([]);
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 4. Settings: routes ──────────────────────────────────────
test('4 settings routes switch off and on', async ({ page }, info) => {
  const L = '4 settings'; const { step, failures } = stepper(L); let s = {}; let name = '';
  try {
    s = await signUp(newOwner(info));
    // As a step, so a failure here is printed like any other
    await step('quick analysis builds the routes', () => quickAnalyse(s));
    // Plain activation: this test does not need the Opus upgrade
    await admin('/admin/billing/activate', { firmCode: s.firm, plan: 'monthly', sendEmail: false });
    const btn = page.locator('#finderContent .s-toggle[data-gidx="0"]');
    const stored = async () => { const p = await profileOf(s); return { group: p.groups[0].enabled !== false, route: p.routes.find((r) => r.name === name).enabled !== false }; };
    await step('routes list matches the profile', async () => {
      const p = await profileOf(s); name = p.groups[0].name;
      await openAs(page, s, '/scout/settings.html');
      await expect(page.locator('#finderContent .sg-name')).toHaveText(p.groups.map((g) => g.name), { timeout: 45000 });
      return p.groups.length + ' routes';
    });
    for (const on of [false, true]) {
      const word = on ? 'On' : 'Off';
      await step(`switch ${word}: saved for the page and the lead search`, async () => {
        await btn.click(); await expect(btn).toHaveText(word);
        await expect.poll(stored, { timeout: 20000 }).toEqual({ group: on, route: on });
      });
      await step(`still ${word} after reload`, async () => {
        await page.reload(); await expect(btn).toHaveText(word, { timeout: 45000 });
      });
    }
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 5. Cancel ────────────────────────────────────────────────
test('5 cancel keeps access until period end', async ({ page }, info) => {
  const L = '5 cancel'; const { step, failures } = stepper(L); let s = {}; let end = '';
  try {
    s = await signUp(newOwner(info));
    await admin('/admin/billing/activate', { firmCode: s.firm, plan: 'monthly', sendEmail: false });
    await step('cancel button works', async () => {
      end = (await api('GET', '/billing/status', { token: s.token })).json.currentPeriodEnd;
      page.on('dialog', (d) => d.accept());
      await openAs(page, s, '/scout/settings.html');
      await page.locator('#cancelPlanBtn').click({ timeout: 45000 });
      await expect(page.locator('#planContent')).toContainText('Access ends', { timeout: 20000 });
      await expect(page.locator('#cancelPlanBtn')).toHaveCount(0);
    });
    await step('status changes to "cancels at period end"', async () => {
      const b = (await api('GET', '/billing/status', { token: s.token })).json;
      expect(b.cancelAtPeriodEnd).toBe(true);
      return 'status stays "' + b.status + '" with cancelAtPeriodEnd = true';
    });
    await step('access stays and the end date is unchanged', async () => {
      const b = (await api('GET', '/billing/status', { token: s.token })).json;
      expect(b.isActive).toBe(true); expect(b.currentPeriodEnd).toBe(end);
      expect(new Date(end).getTime()).toBeGreaterThan(Date.now() + 29 * 86400000);
      expect((await api('GET', '/scout/full-analysis', { token: s.token })).status).toBe(200);
      return 'until ' + end.slice(0, 10);
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 6. Forgot password ───────────────────────────────────────
test('6 forgot password', async ({ page }, info) => {
  const L = '6 reset'; const { step, failures } = stepper(L); const o = newOwner(info); let s = {}; let reset = {}; const fresh = o.password + '-new';
  try {
    s = await signUp(o);
    await step('forgot-password page accepts the email', async () => {
      await page.goto(SITE + '/forgot-password.html');
      await page.locator('form input').first().fill(o.email);
      const reply = page.waitForResponse((r) => r.url().includes('/auth/forgot-password') && r.request().method() === 'POST');
      await page.locator('form button[type=submit]').click();
      expect((await reply).status()).toBe(200);
    });
    await step('reset email accepted by Resend', async () => {
      const r = await admin('/admin/test-reset-link', { firmCode: s.firm });
      reset = r.json; expect(reset.sent).toBe(true); expect(reset.emailId).toBeTruthy();
    });
    await step('reset link sets a new password', async () => {
      await page.goto(SITE + '/reset-password.html#t=' + reset.token);
      await page.fill('#newPassword', fresh); await page.fill('#confirmPassword', fresh);
      await page.click('#rpBtn'); await page.waitForURL(/login\.html\?reset=1/, { timeout: 30000 });
    });
    await step('the same link fails the second time', async () => {
      const r = await api('POST', '/auth/reset-password', { body: { token: reset.token, newPassword: fresh + '2' } });
      expect(r.status).toBe(400);
    });
    await step('new password works, old one does not', async () => {
      expect((await api('POST', '/auth/login', { body: { firmCode: s.firm, password: o.password } })).status).toBe(401);
      const r = await api('POST', '/auth/login', { body: { firmCode: s.firm, password: fresh } });
      expect(r.status).toBe(200);
    });
    await step('old session is signed out', async () => {
      await expect.poll(async () => (await api('GET', '/auth/validate', { token: s.token })).status, { timeout: 75000, intervals: [3000] }).toBe(401);
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 7. Expired session ───────────────────────────────────────
test('7 expired session goes to login with next=', async ({ page }, info) => {
  const L = '7 expiry'; const { step, failures } = stepper(L); const o = newOwner(info); let s = {};
  try {
    s = await signUp(o);
    await api('POST', '/auth/logout', { token: s.token }); // ends the session on the server only
    // Cloudflare KV can keep accepting a signed-out session for up to a minute (measured: 49 s)
    await new Promise((r) => setTimeout(r, 70000));
    expect((await api('GET', '/auth/validate', { token: s.token })).status).toBe(401);
    for (const p of ['today', 'index', 'pipeline', 'news', 'result', 'settings', 'history', 'checkin', 'setup', 'onboard']) {
      await step(`${p}.html`, async () => {
        await openAs(page, s, `/scout/${p}.html`);
        await page.waitForURL(/login\.html/, { timeout: 20000 });
        expect(new URL(page.url()).searchParams.get('next')).toBe(`scout/${p}.html`);
      });
    }
    await step('signing in returns to the page', async () => {
      await page.goto(SITE + '/login.html?product=scout&next=scout/settings.html');
      await page.fill('#firmCode', s.firm); await page.fill('#password', o.password);
      await page.click('#signinBtn'); await page.waitForURL(/scout\/settings\.html/, { timeout: 45000 });
    });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});

// ── 8. Dry-run morning ───────────────────────────────────────
test('8 dry-run morning writes nothing', async ({}, info) => {
  const L = '8 dry run'; const { step, failures } = stepper(L); let s = {};
  const TABLES = ['customers', 'customer_events', 'lead_runs', 'lead_pool', 'search_log', 'email_log', 'cron_reports', 'firm_settings', 'billing_events', 'errors'];
  const snapshot = async () => {
    const out = {};
    for (const t of TABLES) out[t] = (await d1(`SELECT COUNT(*) AS n FROM ${t} WHERE firm_code = '${s.firm}'`))[0].n;
    out.cost = (await d1(`SELECT COALESCE(SUM(usd),0) AS n FROM cost_daily WHERE firm_code = '${s.firm}'`))[0].n;
    out.profile = JSON.stringify(await profileOf(s)).length;
    return out;
  };
  try {
    s = await signUp(newOwner(info));
    await step('firm set up and paid', async () => { await quickAnalyse(s); await pay(s); });
    let before = {}; let row = {};
    await step('snapshot before', async () => { before = await snapshot(); });
    await step('dry run gives a would-send morning email', async () => {
      const r = await admin('/admin/cron/simulate', { istTime: '08:00', phase: 'send', dryRun: true, firms: [s.firm] });
      expect(r.status).toBe(200); expect(r.json.dryRun).toBe(true);
      row = r.json.firms[0] || {};
      expect(row.action).toBe('dry_run_send'); expect(row.morningEmailStatus).toBe('dry_run');
      const d = row.dryLeads || {};
      return `leads=${row.leadCount}, would search ${(d.wouldSearch || []).length}, would spend $${d.wouldSpendUsd}`;
    });
    await step('no email was sent', async () => { expect(row.morningEmailResendId || null).toBe(null); });
    await step('nothing was written or spent', async () => { expect(await snapshot()).toEqual(before); });
  } finally { await finish(L, s, step); }
  expect(failures).toEqual([]);
});
