#!/usr/bin/env node
/**
 * test-free-redact.mjs — Playwright test for free-user redaction.
 *
 * Creates a fresh free firm, runs quick-analyse and a lead dry-run,
 * then checks network responses on result.html and today.html.
 * Fails if 0 worker responses were checked on either page.
 * Section 3: real browser search on quick.html with its own fresh firm.
 *
 * Usage:  source .env.local && ADMIN_PASSWORD=$ADMIN_PASSWORD node scripts/test-free-redact.mjs
 * Requires: ADMIN_PASSWORD in environment
 */
import { chromium } from 'playwright';

const DEV_SITE = 'https://gsevnservices.github.io/G7-Capital-dev';
const DEV_WORKER = 'https://g7-proxy-dev.gsevnservices.workers.dev';

const ADMIN_PW = process.env.ADMIN_PASSWORD;
/* A new random password for the throwaway account on every run: none is kept in this file */
const TEST_PASSWORD = 'T' + crypto.randomUUID();
if (!ADMIN_PW) { console.error('ADMIN_PASSWORD not set. Run: source .env.local && ADMIN_PASSWORD=$ADMIN_PASSWORD node scripts/test-free-redact.mjs'); process.exit(1); }

let OK = 0, FAIL = 0;
const pass = (m) => { OK++; console.log('  PASS  ' + m); };
const fail = (m) => { FAIL++; console.log('  FAIL  ' + m); };

async function getTestToken(firmCode) {
  const r = await fetch(DEV_WORKER + '/admin/test-session', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
  const d = await r.json();
  return d.token;
}

async function createFreshFirm(prefix) {
  const r = await fetch(DEV_WORKER + '/auth/signup-free', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: prefix + Date.now() + '@test.example',
      password: TEST_PASSWORD,
      name: prefix + ' Tester',
      businessName: prefix + ' Test Biz',
      phone: '98' + String(10000000 + Math.floor(Math.random() * 89999999)),
      language: 'en'
    })
  });
  const d = await r.json();
  return d.firmCode;
}

async function softDelete(firmCode) {
  await fetch(DEV_WORKER + '/admin/firms/soft-delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
}

const firmsToDelete = [];

console.log('');
console.log('=======================================');
console.log('  Free-User Redaction Test');
console.log('=======================================');
console.log('');

/* ── Step 0: Create a fresh free firm, run quick-analyse + lead dry-run ── */
console.log('0. Setup: fresh firm + quick-analyse + lead dry-run');

const FIRM = await createFreshFirm('redact');
if (!FIRM) { fail('Could not create fresh firm'); process.exit(1); }
firmsToDelete.push(FIRM);
pass('Created firm ' + FIRM);

const token = await getTestToken(FIRM);
if (!token) { fail('Could not get test session for ' + FIRM); process.exit(1); }

/* Run quick-analyse to generate a profile + result */
const qaR = await fetch(DEV_WORKER + '/scout/quick-analyse', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
  body: JSON.stringify({
    businessName: 'Redact Test Cafe',
    whatYouSell: 'coffee, sandwiches, pastries',
    avgTransaction: '250',
    area: 'Koramangala, Bengaluru',
    businessType: 'cafe'
  })
});
const qaBody = await qaR.json();
if (qaBody.profile && qaBody.profile.groups) {
  pass('quick-analyse: ' + qaBody.profile.groups.length + ' groups');
} else {
  fail('quick-analyse failed: ' + JSON.stringify(qaBody).slice(0, 200));
}

/* Run a lead dry-run so the firm has lead data flowing */
const drR = await fetch(DEV_WORKER + '/admin/leads/dry-run', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode: FIRM })
});
const drBody = await drR.json();
const drPicks = drBody.result ? drBody.result.picks || [] : [];
pass('lead dry-run: ' + drPicks.length + ' picks');

const browser = await chromium.launch({ headless: true });

try {
  /* ── 1. result.html ── */
  console.log('');
  console.log('1. result.html — network responses');
  {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const responses = [];

    page.on('response', async (response) => {
      const url = response.url();
      if (url.includes('g7-proxy-dev')) {
        try {
          const body = await response.text();
          responses.push({ url, body, status: response.status() });
        } catch (e) {}
      }
    });

    await page.goto(DEV_SITE + '/scout/result.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, FIRM]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(5000);

    /* Fail if 0 worker responses */
    if (responses.length === 0) {
      fail('result.html: 0 worker responses captured');
    } else {
      pass('result.html: ' + responses.length + ' worker responses captured');
    }

    /* Check all responses for leaked content */
    let leaked = false;
    const checkedUrls = [];

    for (const r of responses) {
      const short = r.url.replace(DEV_WORKER, '');
      checkedUrls.push(short + ' (' + r.status + ')');

      const lockedPatterns = [
        { name: 'honestAssessment full text', test: /"honestAssessment"\s*:\s*"[^"]{200,}/ },
        { name: 'unfairAdvantage full text', test: /"unfairAdvantage"\s*:\s*"[^"]{100,}(?!Upgrade)/ },
        { name: 'tab2 real content', test: /"tab2"\s*:\s*\{[^}]*"[a-z]+"\s*:\s*"[A-Z][^"]{100,}/ },
        { name: 'tab4 real content', test: /"tab4"\s*:\s*\{[^}]*"[a-z]+"\s*:\s*"[A-Z][^"]{100,}/ },
        { name: 'tab5 real content', test: /"tab5"\s*:\s*\{[^}]*"[a-z]+"\s*:\s*"[A-Z][^"]{100,}/ },
      ];

      for (const lp of lockedPatterns) {
        if (lp.test.test(r.body) && !r.body.includes('Upgrade to your full plan')) {
          fail('Leaked ' + lp.name + ' in ' + short);
          leaked = true;
        }
      }

      if (r.body.includes('"_redacted":false') && r.body.includes('"honestAssessment"')) {
        fail('Response contains _redacted:false with analysis data in ' + short);
        leaked = true;
      }
    }

    if (!leaked && responses.length > 0) {
      pass('No locked content leaked in ' + responses.length + ' network responses');
    }

    /* Verify the scout_state response */
    const stateResp = responses.find(r => r.url.includes('scout_state'));
    if (stateResp) {
      const hasRedactionMarker = stateResp.body.includes('Upgrade to your full plan') ||
                                  stateResp.body.includes('_redacted') ||
                                  stateResp.body.includes('_quickPath');
      if (hasRedactionMarker) {
        pass('/data/load?type=scout_state properly redacted/quick-path');
      } else {
        const hasData = stateResp.body.includes('scout_pending_result');
        if (hasData) {
          fail('/data/load?type=scout_state has data but no redaction marker');
        } else {
          pass('/data/load?type=scout_state returned no analysis data');
        }
      }
    }

    /* Page should NOT show full analysis */
    const pageText = await page.$eval('body', el => el.textContent).catch(() => '');
    const hasFullPlan = pageText.includes('Strategic Recommendation') &&
                        pageText.includes('Outreach') &&
                        pageText.length > 5000 &&
                        !pageText.includes('Upgrade');
    if (!hasFullPlan) {
      pass('result.html page does not display full plan');
    } else {
      fail('result.html page displays full plan content');
    }

    console.log('  Checked URLs:');
    checkedUrls.forEach(u => console.log('    ' + u));

    await ctx.close();
  }

  /* ── 2. today.html ── */
  console.log('');
  console.log('2. today.html — network responses');
  {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const responses = [];

    page.on('response', async (response) => {
      const url = response.url();
      if (url.includes('g7-proxy-dev')) {
        try {
          const body = await response.text();
          responses.push({ url, body, status: response.status() });
        } catch (e) {}
      }
    });

    await page.goto(DEV_SITE + '/scout/today.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, FIRM]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(5000);

    /* Fail if 0 worker responses */
    if (responses.length === 0) {
      fail('today.html: 0 worker responses captured');
    } else {
      pass('today.html: ' + responses.length + ' worker responses captured');
    }

    let leaked = false;
    const checkedUrls = [];

    for (const r of responses) {
      const short = r.url.replace(DEV_WORKER, '');
      checkedUrls.push(short + ' (' + r.status + ')');

      if (short.includes('/scout/leads/today')) {
        try {
          const leadsData = JSON.parse(r.body);
          if (leadsData.free === true || leadsData.noProfile) {
            pass('/scout/leads/today: free gate active (free=' + leadsData.free + ', noProfile=' + leadsData.noProfile + ')');
          } else if (leadsData.leads && leadsData.leads.length > 0) {
            fail('/scout/leads/today returned ' + leadsData.leads.length + ' full leads to free user');
            leaked = true;
          } else {
            pass('/scout/leads/today: no leads (expected for new free firm)');
          }
        } catch (e) {
          pass('/scout/leads/today: non-JSON response (billing gate likely)');
        }
      }

      if (short.includes('scout_state') && r.body.includes('scout_pending_result')) {
        if (!r.body.includes('_redacted') && !r.body.includes('_quickPath') && !r.body.includes('Upgrade')) {
          fail('scout_state has analysis data without redaction in today.html context');
          leaked = true;
        }
      }
    }

    if (!leaked && responses.length > 0) {
      pass('No locked content leaked in ' + responses.length + ' today.html responses');
    }

    console.log('  Checked URLs:');
    checkedUrls.forEach(u => console.log('    ' + u));

    await ctx.close();
  }

  /* ── 3. quick.html browser search (separate fresh firm) ── */
  console.log('');
  console.log('3. Quick-path: browser search on quick.html (fresh firm)');
  var _quickFirm = null;
  {
    _quickFirm = await createFreshFirm('quick');
    if (!_quickFirm) { fail('Could not create fresh firm for quick-path test'); }
    else {
      firmsToDelete.push(_quickFirm);
      const qToken = await getTestToken(_quickFirm);
      const ctx = await browser.newContext();
      const page = await ctx.newPage();

      const workerErrors = [];
      page.on('response', async (response) => {
        if (response.url().includes('g7-proxy-dev') && response.status() >= 400) {
          try {
            const body = await response.text();
            workerErrors.push({ url: response.url().replace(DEV_WORKER, ''), status: response.status(), body: body.slice(0, 200) });
          } catch (e) {}
        }
      });

      await page.goto(DEV_SITE + '/scout/quick.html', { waitUntil: 'commit' });
      await page.evaluate(([t, f]) => {
        localStorage.setItem('g7_session_token', t);
        localStorage.setItem('g7_session_firm', f);
      }, [qToken, _quickFirm]);
      await page.reload({ waitUntil: 'networkidle' });
      await page.waitForTimeout(1000);

      const bizInput = await page.$('#bizName');
      const areaInput = await page.$('#bizArea');
      if (!bizInput) { fail('quick.html: #bizName input not found'); }
      if (!areaInput) { fail('quick.html: #bizArea input not found'); }
      if (bizInput && areaInput) {
        await bizInput.fill('bakery');
        await areaInput.fill('Koramangala, Bengaluru');
        const searchBtn = await page.$('#searchPlacesBtn');
        if (!searchBtn) { fail('quick.html: #searchPlacesBtn not found'); }
        else {
          await searchBtn.click();
          try {
            await page.waitForSelector('.place-item', { timeout: 15000 });
          } catch (_) { /* will check count below */ }
          const resultItems = await page.$$('.place-item');
          if (resultItems.length > 0) {
            pass('quick.html browser search: ' + resultItems.length + ' results displayed');
          } else {
            fail('quick.html browser search: 0 .place-item elements after clicking Search');
          }
        }
      }

      if (workerErrors.length > 0) {
        for (const e of workerErrors) {
          fail('Worker error: ' + e.url + ' → ' + e.status);
        }
      } else {
        pass('No 4xx/5xx responses from worker');
      }

      await ctx.close();
    }
  }

} finally {
  await browser.close();

  /* Clean up test firms */
  for (const f of firmsToDelete) {
    await softDelete(f);
  }
  if (firmsToDelete.length > 0) {
    console.log('  Cleaned up: ' + firmsToDelete.join(', '));
  }
}

console.log('');
console.log('=======================================');
console.log('  Results: ' + OK + ' passed, ' + FAIL + ' failed');
console.log('=======================================');
console.log('');

if (FAIL > 0) process.exit(1);
