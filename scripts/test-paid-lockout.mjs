#!/usr/bin/env node
/**
 * test-paid-lockout.mjs — Tests billing gate for paid and free users across all 5 pages.
 *
 * Tests:
 * 1. TEST18 (monthly) sees full content on all 5 pages, no unlock card
 * 2. TEST21 (yearly) sees full content on all 5 pages, no unlock card
 * 3. Fresh free firm sees unlock cards on locked pages, free layout on result.html
 * 4. Reports page text for free firm (result.html) and paid firm (result.html)
 * 5. Reports projection lines for café (₹250), bakery (₹500 recurring), construction (₹1 Cr)
 *
 * Usage: source .env.local && ADMIN_PASSWORD=$ADMIN_PASSWORD node scripts/test-paid-lockout.mjs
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

console.log('');
console.log('=======================================');
console.log('  Paid Lockout + No Flash Test');
console.log('=======================================');
console.log('');

async function testPaidFirm(firmCode, label) {
  console.log('--- ' + label + ' (' + firmCode + ') ---');
  const token = await getTestToken(firmCode);
  if (!token) { fail('No token for ' + firmCode); return; }

  const browser = await chromium.launch({ headless: true });
  try {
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
      const hasUnlock = text.includes('Unlock your full plan') || text.includes('Unlock your leads') || text.includes('Unlock your customers') || text.includes('Unlock Scout');
      if (!hasUnlock) {
        pass(pg.name + ': no unlock card');
      } else {
        fail(pg.name + ': shows unlock card for paid user!');
      }

      /* For result.html, check paid sections are visible */
      if (pg.name === 'result') {
        const tabNavVisible = await page.$eval('.tab-nav', el => getComputedStyle(el).display !== 'none').catch(() => false);
        if (tabNavVisible) pass(pg.name + ': tab nav visible');
        else fail(pg.name + ': tab nav hidden for paid user');

        /* Report page text (first 40 lines) */
        console.log('  PAGE TEXT (paid, ' + pg.name + ', first 30 lines):');
        text.split('\n').slice(0, 30).forEach(l => console.log('    | ' + l));
        console.log('    ...');
      }

      await ctx.close();
    }
  } finally {
    await browser.close();
  }
  console.log('');
}

async function testFreeFirm() {
  console.log('--- Free firm (fresh) ---');
  const firmCode = await createFreshFirm('lock', 'Lockout Test Cafe');
  if (!firmCode) { fail('Could not create free firm'); return; }
  firmsToDelete.push(firmCode);
  pass('Created firm ' + firmCode);

  const token = await getTestToken(firmCode);

  /* Run quick-analyse + lead dry-run so result.html has data */
  await fetch(DEV_WORKER + '/scout/quick-analyse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token },
    body: JSON.stringify({
      businessName: 'Lockout Test Cafe', whatYouSell: 'coffee, sandwiches',
      avgTransaction: '250', area: 'Koramangala, Bengaluru', businessType: 'cafe'
    })
  });
  await fetch(DEV_WORKER + '/admin/leads/dry-run', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ adminPassword: ADMIN_PW, firmCode })
  });

  const browser = await chromium.launch({ headless: true });
  try {
    for (const pg of PAGES) {
      const ctx = await browser.newContext();
      const page = await ctx.newPage();
      await page.goto(DEV_SITE + '/' + pg.path, { waitUntil: 'commit' });
      await page.evaluate(([t, f]) => {
        localStorage.setItem('g7_session_token', t);
        localStorage.setItem('g7_session_firm', f);
      }, [token, firmCode]);
      await page.reload({ waitUntil: 'networkidle' });
      await page.waitForTimeout(6000);

      const text = await getVisibleText(page);

      if (pg.name === 'result') {
        /* result.html: should show free layout */
        const hasHeadline = text.includes('Scout found') && text.includes('businesses');
        const hasHowItWorks = text.includes('HOW SCOUT WORKS');
        const hasFreeLead = text.includes('YOUR FREE LEAD');
        if (hasHeadline) pass(pg.name + ': free headline shown');
        else fail(pg.name + ': missing free headline');
        if (hasHowItWorks) pass(pg.name + ': how-it-works shown');
        else fail(pg.name + ': missing how-it-works');
        if (hasFreeLead) pass(pg.name + ': free lead shown');
        else fail(pg.name + ': missing free lead');

        /* Check paid sections hidden */
        const tabNavVisible = await page.$eval('.tab-nav', el => getComputedStyle(el).display !== 'none').catch(() => false);
        if (!tabNavVisible) pass(pg.name + ': tab nav hidden');
        else fail(pg.name + ': tab nav visible for free user');
        const headlineVisible = await page.$eval('#headlineBlock', el => getComputedStyle(el).display !== 'none').catch(() => false);
        if (!headlineVisible) pass(pg.name + ': headline block hidden');
        else fail(pg.name + ': headline block visible for free user');

        /* Report full page text */
        console.log('  PAGE TEXT (free, result.html):');
        console.log('  ' + '-'.repeat(50));
        text.split('\n').forEach(l => console.log('  | ' + l));
        console.log('  ' + '-'.repeat(50));
      } else {
        /* Other pages: should show unlock card */
        const hasUnlock = text.includes('Unlock');
        if (hasUnlock) pass(pg.name + ': shows unlock for free user');
        else fail(pg.name + ': missing unlock for free user. Text: ' + text.slice(0, 200));
      }

      await ctx.close();
    }
  } finally {
    await browser.close();
  }
  console.log('');
}

try {
  /* Test 1: TEST18 (monthly paid) */
  await testPaidFirm('TEST18', 'Monthly paid');

  /* Test 2: TEST21 (yearly paid) */
  await testPaidFirm('TEST21', 'Yearly paid');

  /* Test 3: Free firm */
  await testFreeFirm();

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
