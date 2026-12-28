#!/usr/bin/env node
/**
 * test-billing-fixes.mjs — Tests the two scoutCheckBilling() fixes:
 *
 * 1. Cancel test: activate a fresh firm, cancel it → still sees full content (grace period).
 * 2. Expire test: expire that firm → sees unlock cards on all 5 pages.
 * 3. Error test: block /billing/status for a paid firm → sees retry message, NOT unlock card.
 *
 * Usage: source .env.local && ADMIN_PASSWORD=$ADMIN_PASSWORD node scripts/test-billing-fixes.mjs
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
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
  return (await r.json()).token;
}

async function createFreshFirm(prefix, bizName) {
  const r = await fetch(DEV_WORKER + '/auth/signup-free', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      email: prefix + Date.now() + '@test.example',
      password: TEST_PASSWORD, name: prefix + ' Tester',
      businessName: bizName,
      phone: '98' + String(10000000 + Math.floor(Math.random() * 89999999)),
      language: 'en'
    })
  });
  return (await r.json()).firmCode;
}

async function activateBilling(firmCode) {
  const r = await fetch(DEV_WORKER + '/admin/test-webhook', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode, plan: 'monthly' })
  });
  return r.json();
}

async function cancelBilling(firmCode) {
  const token = await getTestToken(firmCode);
  const r = await fetch(DEV_WORKER + '/billing/cancel', {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token }
  });
  return r.json();
}

async function expireBilling(firmCode) {
  const r = await fetch(DEV_WORKER + '/admin/billing/expire', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
  return r.json();
}

async function softDelete(firmCode) {
  await fetch(DEV_WORKER + '/admin/firms/soft-delete', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });
}

/* Get visible text, properly skipping hidden ancestors */
async function getVisibleText(page) {
  return page.evaluate(() => {
    function isVisible(el) {
      while (el && el !== document.body) {
        var s = getComputedStyle(el);
        if (s.display === 'none' || s.visibility === 'hidden') return false;
        el = el.parentElement;
      }
      return true;
    }
    var walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, {
      acceptNode: function(node) {
        if (!node.parentElement || !isVisible(node.parentElement)) return NodeFilter.FILTER_REJECT;
        if (!node.textContent.trim()) return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      }
    });
    var parts = [];
    var n;
    while ((n = walk.nextNode())) { var t = n.textContent.trim(); if (t) parts.push(t); }
    return parts.join('\n');
  });
}

const PAGES = [
  { path: 'scout/result.html', name: 'result' },
  { path: 'scout/today.html', name: 'today' },
  { path: 'scout/index.html', name: 'dashboard' },
  { path: 'scout/news.html', name: 'news' },
  { path: 'scout/pipeline.html', name: 'pipeline' }
];

const firmsToDelete = [];

async function visitAllPages(token, firmCode, browser) {
  const results = [];
  for (const pg of PAGES) {
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    await page.goto(DEV_SITE + '/' + pg.path, { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [token, firmCode]);
    await page.reload({ waitUntil: 'networkidle' });
    await page.waitForTimeout(5000);
    const text = await getVisibleText(page);
    results.push({ name: pg.name, text });
    await ctx.close();
  }
  return results;
}

console.log('');
console.log('=======================================');
console.log('  Billing Fixes Test');
console.log('=======================================');
console.log('');

try {
  /* ── Create fresh firm and activate billing ── */
  console.log('--- Setup: create + activate ---');
  const firmCode = await createFreshFirm('bilfix', 'Billing Fix Test');
  if (!firmCode) { fail('Could not create firm'); process.exit(1); }
  firmsToDelete.push(firmCode);
  pass('Created firm ' + firmCode);

  const actResult = await activateBilling(firmCode);
  if (actResult.ok) pass('Activated billing: ' + actResult.plan);
  else { fail('Could not activate billing'); process.exit(1); }

  const token = await getTestToken(firmCode);
  console.log('');

  /* ── Test 1: Cancel → still sees full content (grace period) ── */
  console.log('--- Test 1: Cancel → still paid (grace) ---');
  const cancelResult = await cancelBilling(firmCode);
  if (cancelResult.ok || cancelResult.cancelAtPeriodEnd) pass('Cancelled billing');
  else fail('Cancel failed: ' + JSON.stringify(cancelResult));

  /* Check /billing/status returns isActive: true */
  const statusAfterCancel = await fetch(DEV_WORKER + '/billing/status', {
    headers: { 'Authorization': 'Bearer ' + token }
  }).then(r => r.json());
  if (statusAfterCancel.isActive === true) pass('isActive = true after cancel (grace period)');
  else fail('isActive should be true after cancel, got: ' + JSON.stringify(statusAfterCancel));

  const browser1 = await chromium.launch({ headless: true });
  const cancelResults = await visitAllPages(token, firmCode, browser1);
  await browser1.close();

  for (const r of cancelResults) {
    const hasUnlock = r.text.includes('Unlock your full plan') || r.text.includes('Unlock your leads') ||
                      r.text.includes('Unlock your customers') || r.text.includes('Unlock Scout');
    if (!hasUnlock) pass(r.name + ': no unlock card (cancelled but in grace)');
    else fail(r.name + ': shows unlock card for cancelled-in-grace firm!');
  }
  console.log('');

  /* ── Test 2: Expire → sees unlock cards ── */
  console.log('--- Test 2: Expire → sees unlock cards ---');
  const expResult = await expireBilling(firmCode);
  if (expResult.ok) pass('Expired billing');
  else fail('Expire failed: ' + JSON.stringify(expResult));

  /* Check /billing/status returns isActive: false */
  const statusAfterExpire = await fetch(DEV_WORKER + '/billing/status', {
    headers: { 'Authorization': 'Bearer ' + token }
  }).then(r => r.json());
  if (statusAfterExpire.isActive === false) pass('isActive = false after expire');
  else fail('isActive should be false after expire, got: ' + JSON.stringify(statusAfterExpire));

  const browser2 = await chromium.launch({ headless: true });
  const expireResults = await visitAllPages(token, firmCode, browser2);
  await browser2.close();

  for (const r of expireResults) {
    if (r.name === 'result') {
      /* result.html has different free layout */
      const hasFreeContent = r.text.includes('Unlock') || r.text.includes('HOW SCOUT WORKS') || r.text.includes('No analysis');
      if (hasFreeContent) pass(r.name + ': shows free/unlock content for expired firm');
      else fail(r.name + ': missing free content for expired firm');
    } else {
      const hasUnlock = r.text.includes('Unlock');
      if (hasUnlock) pass(r.name + ': shows unlock for expired firm');
      else fail(r.name + ': missing unlock for expired firm. First 200 chars: ' + r.text.slice(0, 200));
    }
  }
  console.log('');

  /* ── Test 3: Block /billing/status → retry message, NOT unlock ── */
  console.log('--- Test 3: Block billing → retry message ---');
  /* Use TEST18 (paid firm) but block the billing endpoint */
  const paidToken = await getTestToken('TEST18');

  const browser3 = await chromium.launch({ headless: true });
  for (const pg of PAGES) {
    const ctx = await browser3.newContext();
    const page = await ctx.newPage();

    /* Block /billing/status requests */
    await page.route('**/billing/status**', route => route.abort('connectionrefused'));

    await page.goto(DEV_SITE + '/' + pg.path, { waitUntil: 'commit' });
    await page.evaluate(([t, f]) => {
      localStorage.setItem('g7_session_token', t);
      localStorage.setItem('g7_session_firm', f);
    }, [paidToken, 'TEST18']);
    await page.reload({ waitUntil: 'networkidle' });
    /* Wait longer — retry adds 1s delay */
    await page.waitForTimeout(8000);

    const text = await getVisibleText(page);
    const hasRetry = text.includes('load your account') || text.includes('Tap to retry');
    const hasUnlock = text.includes('Unlock your full plan') || text.includes('Unlock your leads') ||
                      text.includes('Unlock your customers') || text.includes('Unlock Scout');

    if (hasRetry) pass(pg.name + ': shows retry message on error');
    else fail(pg.name + ': missing retry message. First 300 chars: ' + text.slice(0, 300));

    if (!hasUnlock) pass(pg.name + ': no unlock card on error');
    else fail(pg.name + ': shows unlock card on error (should show retry)');

    await ctx.close();
  }
  await browser3.close();
  console.log('');

  /* ── Test 4: Invalid token (401) → redirects to login with next= ── */
  console.log('--- Test 4: Invalid token → login redirect ---');
  const browser4 = await chromium.launch({ headless: true });
  for (const pg of PAGES) {
    const ctx = await browser4.newContext();
    const page = await ctx.newPage();

    await page.goto(DEV_SITE + '/' + pg.path, { waitUntil: 'commit' });
    /* Set an invalid token — server will return 401 */
    await page.evaluate(() => {
      localStorage.setItem('g7_session_token', 'invalid_expired_token_12345');
      localStorage.setItem('g7_session_firm', 'FAKE999');
    });
    await page.reload({ waitUntil: 'commit' });

    /* Wait for the redirect to login.html */
    try {
      await page.waitForURL('**/login.html**', { timeout: 15000 });
      const url = page.url();
      const hasNext = url.includes('next=scout/' + pg.name);
      /* Check both the page name in the path and the next param format */
      const nextParam = new URL(url).searchParams.get('next') || '';
      const correctNext = nextParam.includes('scout/');
      if (correctNext) pass(pg.name + ': redirected to login with next=' + nextParam);
      else fail(pg.name + ': redirected to login but next param wrong: ' + url);
    } catch (e) {
      /* Did not redirect — check what happened */
      const finalUrl = page.url();
      const text = await getVisibleText(page).catch(() => '');
      if (finalUrl.includes('login.html')) {
        pass(pg.name + ': redirected to login');
      } else {
        fail(pg.name + ': did not redirect to login. URL: ' + finalUrl + ' Text: ' + text.slice(0, 200));
      }
    }

    await ctx.close();
  }
  await browser4.close();

} finally {
  for (const f of firmsToDelete) { await softDelete(f); }
  if (firmsToDelete.length > 0) console.log('  Cleaned up: ' + firmsToDelete.join(', '));
}

console.log('');
console.log('=======================================');
console.log('  Results: ' + OK + ' passed, ' + FAIL + ' failed');
console.log('=======================================');
console.log('');
if (FAIL > 0) process.exit(1);
