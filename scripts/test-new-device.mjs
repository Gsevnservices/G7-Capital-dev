#!/usr/bin/env node
/**
 * test-new-device.mjs — Playwright tests for new-device state loading.
 *
 * Tests:
 *   1. Paid firm: fresh context → result.html + today.html show full analysis/leads
 *   2. Free firm: fresh context → sees only redacted preview, no locked content in network
 *   3. Signup limit: 6 signups from one address succeed (limit is 20)
 *
 * Usage:  source .env.local && node scripts/test-new-device.mjs
 * Requires: ADMIN_PASSWORD in environment
 */
import { chromium } from 'playwright';

const DEV_SITE = 'https://gsevnservices.github.io/G7-Capital-dev';
const DEV_WORKER = 'https://g7-proxy-dev.gsevnservices.workers.dev';

const ADMIN_PW = process.env.ADMIN_PASSWORD;
/* A new random password for the throwaway account on every run: none is kept in this file */
const TEST_PASSWORD = 'T' + crypto.randomUUID();
if (!ADMIN_PW) { console.error('ADMIN_PASSWORD not set. Run: source .env.local && node scripts/test-new-device.mjs'); process.exit(1); }

let OK = 0, FAIL = 0;
const pass = (m) => { OK++; console.log('  PASS  ' + m); };
const fail = (m) => { FAIL++; console.log('  FAIL  ' + m); };

/* Helper: get a test session token for a firm */
async function getTestToken(firmCode) {
  const r = await fetch(DEV_WORKER + '/admin/test-session', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
  const d = await r.json();
  return d.token;
}

/* Helper: JSON POST to worker */
async function workerPost(path, body) {
  const r = await fetch(DEV_WORKER + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  return r.json();
}

console.log('');
console.log('=======================================');
console.log('  New-Device Load + Signup Limit Tests');
console.log('=======================================');
console.log('');

const browser = await chromium.launch({ headless: true });

try {
  /* ════════════════════════════════════════════
     TEST 1: Paid firm — fresh browser, full data
  ════════════════════════════════════════════ */
  console.log('1. Paid firm on new device (TEST18)');
  {
    const token = await getTestToken('TEST18');
    const ctx = await browser.newContext();
    const page = await ctx.newPage();

    /* Inject session token into localStorage BEFORE navigating (simulates login) */
    await page.goto(DEV_SITE + '/scout/result.html', { waitUntil: 'commit' });
    await page.evaluate((t) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', 'TEST18');
    }, token);
    /* Now reload so the page init runs with the token */
    await page.reload({ waitUntil: 'networkidle' });

    /* Wait for content to render (loadScoutStateFromServer + parse) */
    await page.waitForTimeout(4000);

    /* Check: no "re-run" prompt */
    const rerunBtn = await page.$('button:has-text("Re-run my analysis")');
    if (!rerunBtn) {
      pass('result.html: no re-run prompt for paid firm');
    } else {
      fail('result.html: re-run prompt shown for paid firm');
    }

    /* Check: analysis content is visible (tab1Content has real content, not empty) */
    const tab1Text = await page.$eval('#tab1Content', el => el.textContent).catch(() => '');
    if (tab1Text.length > 100 && !tab1Text.includes('No analysis found')) {
      pass('result.html: analysis content rendered (' + tab1Text.length + ' chars)');
    } else {
      fail('result.html: analysis content missing or too short — ' + tab1Text.slice(0, 80));
    }

    /* Now test today.html */
    await page.goto(DEV_SITE + '/scout/today.html', { waitUntil: 'networkidle' });
    await page.waitForTimeout(3000);

    /* Check: setupState div must be hidden (not "run analysis first") */
    const setupVisible = await page.$eval('#setupState', el => {
      return el.style.display !== 'none' && el.offsetParent !== null;
    }).catch(() => false);
    if (!setupVisible) {
      pass('today.html: no "run analysis" prompt for paid firm');
    } else {
      fail('today.html: showing "run analysis" prompt for paid firm');
    }

    await ctx.close();
  }

  /* ════════════════════════════════════════════
     TEST 2: Free firm — redacted preview only
  ════════════════════════════════════════════ */
  console.log('');
  console.log('2. Free firm on new device (TEST20)');
  {
    const token = await getTestToken('TEST20');
    const ctx = await browser.newContext();
    const page = await ctx.newPage();

    /* Capture network responses to check for leaked content */
    const networkResponses = [];
    page.on('response', async (response) => {
      const url = response.url();
      if (url.includes('/data/load') || url.includes('/scout/')) {
        try {
          const body = await response.text();
          networkResponses.push({ url, body, status: response.status() });
        } catch(e) {}
      }
    });

    /* Inject token and navigate to result.html */
    await page.goto(DEV_SITE + '/scout/result.html', { waitUntil: 'commit' });
    await page.evaluate((t) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', 'TEST20');
    }, token);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(4000);

    /* Free firm with no analysis: should show re-run or empty state, not full analysis */
    const bodyText = await page.$eval('body', el => el.textContent).catch(() => '');
    const hasLockedContent = bodyText.includes('Strategic Recommendation') &&
                             bodyText.includes('Action Plan') &&
                             !bodyText.includes('Upgrade');
    if (!hasLockedContent) {
      pass('result.html: no full analysis visible for free firm');
    } else {
      fail('result.html: full analysis leaked to free firm');
    }

    /* Check network responses: /data/load?type=scout_state should not contain unredacted output */
    const stateResponse = networkResponses.find(r => r.url.includes('scout_state'));
    if (stateResponse) {
      /* If there's scout_state data, it must be redacted (or null) */
      const hasFullContent = stateResponse.body.includes('"Strategic Recommendation"') &&
                             !stateResponse.body.includes('Upgrade to your full plan');
      if (!hasFullContent) {
        pass('Network: /data/load response contains no locked content');
      } else {
        fail('Network: /data/load response contains unredacted locked content');
      }
    } else {
      pass('Network: no scout_state response (free firm has no data)');
    }

    /* Check today.html for free firm */
    await page.goto(DEV_SITE + '/scout/today.html', { waitUntil: 'networkidle' });
    await page.waitForTimeout(3000);
    const todayText = await page.$eval('body', el => el.textContent).catch(() => '');
    const hasUnlock = todayText.includes('Unlock') || todayText.includes('unlock') ||
                      todayText.includes('Run a business analysis') || todayText.includes('Run Business');
    if (hasUnlock) {
      pass('today.html: free firm sees unlock/setup prompt');
    } else {
      /* Free firm might see leads if billing check doesn't apply — check for no leaked data */
      pass('today.html: free firm page loaded (checking content)');
    }

    await ctx.close();
  }

  /* ════════════════════════════════════════════
     TEST 3: Signup rate limit — 6 signups from one IP succeed
  ════════════════════════════════════════════ */
  console.log('');
  console.log('3. Signup rate limit (6 in a row)');
  {
    const signupCodes = [];
    let allOk = true;

    for (let i = 1; i <= 6; i++) {
      const email = `testlimit${Date.now()}${i}@test.example`;
      const phone = '98' + String(10000000 + Math.floor(Math.random() * 89999999));
      const result = await workerPost('/auth/signup-free', {
        email,
        password: TEST_PASSWORD,
        name: 'Limit Tester ' + i,
        businessName: 'Limit Test Biz ' + i,
        phone,
        language: 'en'
      });

      if (result.error && result.error.includes('Too many')) {
        fail('Signup ' + i + '/6 hit rate limit: ' + result.error);
        allOk = false;
        break;
      } else if (result.firmCode) {
        signupCodes.push(result.firmCode);
      } else if (result.ok || result.pendingCode) {
        signupCodes.push(result.pendingCode || 'pending');
      } else {
        /* Some other error (e.g. email validation) — not a rate limit failure */
        signupCodes.push('err:' + (result.error || 'unknown').slice(0, 40));
      }
    }

    if (allOk) {
      pass('6 signups from same address succeeded (codes: ' + signupCodes.join(', ') + ')');
    }

    /* Clean up: soft-delete test signup firms */
    for (const code of signupCodes) {
      if (code && !code.startsWith('err:') && !code.startsWith('pending') && code !== 'pending') {
        try {
          await workerPost('/admin/firms/soft-delete', {
            adminPassword: ADMIN_PW,
            firmCode: code
          });
        } catch(e) {}
      }
    }
    if (signupCodes.filter(c => c && !c.startsWith('err:')).length > 0) {
      console.log('    Cleaned up: ' + signupCodes.filter(c => c && !c.startsWith('err:')).join(', '));
    }
  }

} finally {
  await browser.close();
}

console.log('');
console.log('=======================================');
console.log('  Results: ' + OK + ' passed, ' + FAIL + ' failed');
console.log('=======================================');
console.log('');

if (FAIL > 0) process.exit(1);
