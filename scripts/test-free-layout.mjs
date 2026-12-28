#!/usr/bin/env node
/**
 * test-free-layout.mjs — Playwright test for free-user first screen layout.
 *
 * Creates two fresh free firms:
 *   1. Construction firm in Bareilly (₹1 Cr typical sale)
 *   2. Café in Koramangala (₹250 typical sale)
 *
 * For each: runs quick-analyse + lead dry-run, opens result.html,
 * and reports the full page text in order and projection line.
 * Also checks that locked pages (today, index, news) show unlock cards.
 *
 * Usage:  source .env.local && ADMIN_PASSWORD=$ADMIN_PASSWORD node scripts/test-free-layout.mjs
 */
import { chromium } from 'playwright';

const DEV_SITE = 'https://gsevnservices.github.io/G7-Capital-dev';
const DEV_WORKER = 'https://g7-proxy-dev.gsevnservices.workers.dev';

const ADMIN_PW = process.env.ADMIN_PASSWORD;
/* A new random password for the throwaway account on every run: none is kept in this file */
const TEST_PASSWORD = 'T' + crypto.randomUUID();
if (!ADMIN_PW) { console.error('ADMIN_PASSWORD not set'); process.exit(1); }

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

async function createFreshFirm(prefix, bizName, bizType, whatYouSell, avgTransaction, area) {
  const r = await fetch(DEV_WORKER + '/auth/signup-free', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: prefix + Date.now() + '@test.example',
      password: TEST_PASSWORD,
      name: prefix + ' Tester',
      businessName: bizName,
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
console.log('  Free-User Layout Test');
console.log('=======================================');
console.log('');

async function testFirm(label, bizName, bizType, whatYouSell, avgTransaction, area) {
  console.log('--- ' + label + ' ---');
  const prefix = label.replace(/\s+/g, '').toLowerCase().slice(0, 6);
  const firmCode = await createFreshFirm(prefix, bizName, bizType, whatYouSell, avgTransaction, area);
  if (!firmCode) { fail(label + ': could not create firm'); return; }
  firmsToDelete.push(firmCode);
  pass('Created firm ' + firmCode);

  const token = await getTestToken(firmCode);
  if (!token) { fail(label + ': could not get token'); return; }

  /* Run quick-analyse to generate a profile */
  const qaR = await fetch(DEV_WORKER + '/scout/quick-analyse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
    body: JSON.stringify({ businessName: bizName, whatYouSell, avgTransaction: String(avgTransaction), area, businessType: bizType })
  });
  const qaBody = await qaR.json();
  if (qaBody.profile && qaBody.profile.groups) {
    pass('quick-analyse: ' + qaBody.profile.groups.length + ' groups');
  } else {
    fail('quick-analyse failed: ' + JSON.stringify(qaBody).slice(0, 200));
  }

  /* Run lead dry-run so free preview is generated */
  const drR = await fetch(DEV_WORKER + '/admin/leads/dry-run', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
  const drBody = await drR.json();
  const drPicks = drBody.result ? drBody.result.picks || [] : [];
  pass('lead dry-run: ' + drPicks.length + ' picks');

  /* Open result.html and report page text */
  const browser = await chromium.launch({ headless: true });
  try {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();

    /* Collect console errors */
    const consoleErrors = [];
    page.on('console', msg => { if (msg.type() === 'error') consoleErrors.push(msg.text()); });

    await page.goto(DEV_SITE + '/scout/result.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, firmCode]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(6000);

    /* Get visible text in order */
    const pageText = await page.$eval('body', el => {
      /* Get all visible text nodes in order */
      var walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT, {
        acceptNode: function(node) {
          var p = node.parentElement;
          if (!p) return NodeFilter.FILTER_REJECT;
          var s = getComputedStyle(p);
          if (s.display === 'none' || s.visibility === 'hidden' || s.opacity === '0') return NodeFilter.FILTER_REJECT;
          if (node.textContent.trim().length === 0) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_ACCEPT;
        }
      });
      var parts = [];
      var n;
      while ((n = walk.nextNode())) {
        var t = n.textContent.trim();
        if (t) parts.push(t);
      }
      return parts.join('\n');
    });

    console.log('');
    console.log('  PAGE TEXT (' + label + '):');
    console.log('  ' + '-'.repeat(50));
    pageText.split('\n').forEach(line => console.log('  | ' + line));
    console.log('  ' + '-'.repeat(50));

    /* Check key elements */
    const hasHeadline = pageText.includes('Scout found') && pageText.includes('businesses');
    const hasHowItWorks = pageText.includes('HOW SCOUT WORKS') || pageText.includes('How Scout works');
    const hasFreeLead = pageText.includes('YOUR FREE LEAD') || pageText.includes('Your free lead');
    const hasWaiting = pageText.includes('MORE ARE WAITING') || pageText.includes('more are waiting');
    const hasUnlock = pageText.includes('3,000/month');
    const hasProjection = pageText.includes('new customers a month');
    const hasGuarantee = pageText.includes('Fully refundable');

    if (hasHeadline) pass('Headline present'); else fail('Missing headline');
    if (hasHowItWorks) pass('How Scout works present'); else fail('Missing How Scout works');
    if (hasFreeLead) pass('Your free lead present'); else fail('Missing Your free lead');
    if (hasWaiting) pass('N more waiting present'); else fail('Missing N more waiting');
    if (hasUnlock) pass('Unlock CTA present'); else fail('Missing unlock CTA');
    if (hasProjection) pass('Projection line present'); else fail('Missing projection line');
    if (hasGuarantee) pass('Guarantee present'); else fail('Missing guarantee');

    /* Check hire vs buy from */
    if (bizType === 'construction') {
      if (pageText.includes('hire')) pass('Uses "hire" for service biz');
      else fail('Missing "hire" for service biz — got: ' + (pageText.includes('buy from') ? 'buy from' : 'neither'));
    } else {
      if (pageText.includes('buy from')) pass('Uses "buy from" for product biz');
      else fail('Missing "buy from" for product biz — got: ' + (pageText.includes('hire') ? 'hire' : 'neither'));
    }

    /* Check nav gating */
    const navText = await page.$eval('nav', el => el.textContent).catch(() => '');
    const hasToday = navText.includes('Today');
    const hasCustomers = navText.includes('Customers');
    const hasDashboard = navText.includes('Dashboard');
    if (!hasToday && !hasCustomers && !hasDashboard) {
      pass('Nav gated: no Today/Customers/Dashboard');
    } else {
      fail('Nav not fully gated: ' + navText.trim().replace(/\s+/g, ' '));
    }

    /* No paid metric cards visible */
    const metricVisible = await page.$eval('.metric-cards', el => getComputedStyle(el).display !== 'none').catch(() => false);
    if (!metricVisible) pass('Metric cards hidden'); else fail('Metric cards visible');

    /* No setup card visible */
    const setupVisible = await page.$eval('#setupCard', el => getComputedStyle(el).display !== 'none').catch(() => false);
    if (!setupVisible) pass('Setup card hidden'); else fail('Setup card visible');

    if (consoleErrors.length > 0) {
      console.log('  Console errors:');
      consoleErrors.forEach(e => console.log('    ' + e.slice(0, 150)));
    }

    /* Test locked pages: today.html */
    console.log('  Checking locked pages...');
    await page.goto(DEV_SITE + '/scout/today.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, firmCode]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(3000);
    const todayText = await page.$eval('body', el => el.textContent).catch(() => '');
    if (todayText.includes('Unlock') || todayText.includes('unlock')) {
      pass('today.html shows unlock for free user');
    } else {
      fail('today.html missing unlock card');
    }

    /* Test locked pages: index.html (dashboard) */
    await page.goto(DEV_SITE + '/scout/index.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, firmCode]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(3000);
    const dashText = await page.$eval('body', el => el.textContent).catch(() => '');
    if (dashText.includes('Unlock') || dashText.includes('unlock')) {
      pass('index.html shows unlock for free user');
    } else {
      fail('index.html missing unlock card');
    }

    /* Test locked pages: news.html */
    await page.goto(DEV_SITE + '/scout/news.html', { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, firmCode]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(3000);
    const newsText = await page.$eval('body', el => el.textContent).catch(() => '');
    if (newsText.includes('Unlock') || newsText.includes('unlock')) {
      pass('news.html shows unlock for free user');
    } else {
      fail('news.html missing unlock card');
    }

    await ctx.close();
  } finally {
    await browser.close();
  }
  console.log('');
}

try {
  /* Test 1: Construction firm in Bareilly, ₹1 Cr sale */
  await testFirm(
    'Construction Bareilly',
    'Bareilly Buildcon',
    'construction',
    'construction services, building, renovation',
    10000000,
    'Bareilly, Uttar Pradesh'
  );

  /* Test 2: Café in Koramangala, ₹250 sale */
  await testFirm(
    'Café Koramangala',
    'Koramangala Coffee',
    'cafe',
    'coffee, sandwiches, pastries',
    250,
    'Koramangala, Bengaluru'
  );

  /* Vagmine example (calculation only — not a test firm) */
  console.log('--- Vagmine Example (₹1 Cr typical sale) ---');
  console.log('  Rate: 1% (over ₹1 lakh)');
  console.log('  Raw: 5 × 30 × 0.01 = 1.5');
  console.log('  Range: 1–2 customers/month');
  console.log('  Revenue: ₹1,00,00,000 – ₹2,00,00,000');
  console.log('  Line: "Win 1–2 new customers a month = ₹1,00,00,000–₹2,00,00,000 in new revenue."');
  console.log('');

} finally {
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
