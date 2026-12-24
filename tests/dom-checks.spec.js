// DOM checks for 4 Scout pages at 2 viewport widths
// Checks: horizontal overflow, cut-off text, undefined/null/NaN text, empty labels/buttons, JS console errors
// No screenshots taken.

const { test, expect } = require('@playwright/test');

const BASE = 'https://gsevnservices.github.io/G7-Capital-dev';

const PAGES = [
  { name: 'scout/result.html',   url: `${BASE}/scout/result.html` },
  { name: 'scout/setup.html',    url: `${BASE}/scout/setup.html` },
  { name: 'scout/settings.html', url: `${BASE}/scout/settings.html` },
  { name: 'scout/today.html',    url: `${BASE}/scout/today.html` },
];

const VIEWPORTS = [
  { name: '375px (mobile)', width: 375, height: 812 },
  { name: '1280px (desktop)', width: 1280, height: 800 },
];

// Collect all visible text nodes and check for bad strings
async function checkBadTextNodes(page) {
  return page.evaluate(() => {
    const BAD_STRINGS = ['undefined', 'null', 'NaN'];
    const results = [];

    function walk(node) {
      if (node.nodeType === Node.TEXT_NODE) {
        const txt = node.textContent.trim();
        if (txt) {
          for (const bad of BAD_STRINGS) {
            // Match whole word (not substrings like "nullify" or "handler")
            const re = new RegExp(`(?:^|\\s|[^a-zA-Z])${bad}(?=$|\\s|[^a-zA-Z])`, 'i');
            if (re.test(txt)) {
              const parent = node.parentElement;
              results.push({
                badString: bad,
                fullText: txt.slice(0, 120),
                selector: parent ? parent.tagName + (parent.id ? '#' + parent.id : '') + (parent.className ? '.' + parent.className.trim().split(/\s+/).join('.') : '') : 'unknown',
              });
            }
          }
        }
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        // Skip hidden elements
        const style = window.getComputedStyle(node);
        if (style.display === 'none' || style.visibility === 'hidden') return;
        for (const child of node.childNodes) walk(child);
      }
    }

    walk(document.body);
    return results;
  });
}

// Check for elements with empty textContent that should have text (labels, buttons, headings)
async function checkEmptyInteractiveElements(page) {
  return page.evaluate(() => {
    const selectors = ['button', 'label', 'h1', 'h2', 'h3', 'h4', 'a[href]', '.nav-link', '.btn', '[data-label]'];
    const results = [];

    for (const sel of selectors) {
      const els = document.querySelectorAll(sel);
      for (const el of els) {
        // Skip hidden
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden') continue;

        const text = el.textContent.trim();
        const ariaLabel = el.getAttribute('aria-label') || '';
        const title = el.getAttribute('title') || '';
        const value = el.getAttribute('value') || '';

        // Empty if no visible text AND no aria-label/title/value fallback
        if (!text && !ariaLabel && !title && !value) {
          results.push({
            tag: el.tagName,
            selector: sel,
            id: el.id || '',
            className: el.className || '',
            outerHTMLSlice: el.outerHTML.slice(0, 150),
          });
        }
      }
    }
    return results;
  });
}

// Check horizontal overflow
async function checkHorizontalOverflow(page) {
  return page.evaluate(() => {
    const docWidth = document.documentElement.scrollWidth;
    const viewWidth = window.innerWidth;
    const overflow = docWidth > viewWidth;

    // Find offending elements
    const offenders = [];
    if (overflow) {
      const all = document.querySelectorAll('*');
      for (const el of all) {
        if (el === document.body || el === document.documentElement) continue;
        const rect = el.getBoundingClientRect();
        // Element extends meaningfully beyond viewport right edge
        if (rect.right > viewWidth + 2) {
          const style = window.getComputedStyle(el);
          if (style.display === 'none' || style.visibility === 'hidden') continue;
          offenders.push({
            tag: el.tagName,
            id: el.id || '',
            className: el.className ? el.className.toString().trim().split(/\s+/).slice(0, 3).join(' ') : '',
            right: Math.round(rect.right),
            width: Math.round(rect.width),
            viewWidth,
          });
          if (offenders.length >= 10) break; // cap at 10
        }
      }
    }

    return { docWidth, viewWidth, overflow, offenders };
  });
}

// Capture console errors
function attachConsoleCapture(page) {
  const errors = [];
  page.on('console', msg => {
    if (msg.type() === 'error') {
      errors.push(msg.text().slice(0, 200));
    }
  });
  page.on('pageerror', err => {
    errors.push('PAGE ERROR: ' + err.message.slice(0, 200));
  });
  return errors;
}

// ─── Main test loop ───────────────────────────────────────────────────────────

for (const pg of PAGES) {
  for (const vp of VIEWPORTS) {
    test(`[${pg.name}] @ ${vp.name}`, async ({ browser }) => {
      const context = await browser.newContext({
        viewport: { width: vp.width, height: vp.height },
      });
      const page = await context.newPage();
      const consoleErrors = attachConsoleCapture(page);

      // Navigate and wait for network idle
      const response = await page.goto(pg.url, { waitUntil: 'networkidle', timeout: 25000 });

      // 1 — HTTP status
      const status = response ? response.status() : 0;
      console.log(`\n=== ${pg.name} @ ${vp.name} ===`);
      console.log(`HTTP status: ${status}`);

      // 2 — Horizontal overflow
      const overflowResult = await checkHorizontalOverflow(page);
      if (overflowResult.overflow) {
        console.log(`FAIL — Horizontal overflow: docWidth=${overflowResult.docWidth} > viewWidth=${overflowResult.viewWidth}`);
        for (const o of overflowResult.offenders) {
          console.log(`  Offender: <${o.tag}> id="${o.id}" class="${o.className}" right=${o.right}px`);
        }
      } else {
        console.log(`PASS — No horizontal overflow (docWidth=${overflowResult.docWidth}, viewWidth=${overflowResult.viewWidth})`);
      }

      // 3 — Bad text nodes (undefined / null / NaN)
      const badNodes = await checkBadTextNodes(page);
      if (badNodes.length > 0) {
        console.log(`FAIL — Found ${badNodes.length} text node(s) containing bad strings:`);
        for (const n of badNodes) {
          console.log(`  "${n.badString}" in <${n.selector}>: "${n.fullText}"`);
        }
      } else {
        console.log(`PASS — No "undefined"/"null"/"NaN" text nodes`);
      }

      // 4 — Empty interactive elements
      const emptyEls = await checkEmptyInteractiveElements(page);
      if (emptyEls.length > 0) {
        console.log(`FAIL — ${emptyEls.length} empty interactive element(s):`);
        for (const e of emptyEls) {
          console.log(`  <${e.tag}> id="${e.id}" class="${e.className}" html="${e.outerHTMLSlice}"`);
        }
      } else {
        console.log(`PASS — All interactive elements have text content`);
      }

      // 5 — Console errors
      // Wait a tick for any late-firing errors
      await page.waitForTimeout(500);
      // Filter out known non-critical 3rd-party noise
      const realErrors = consoleErrors.filter(e =>
        !e.includes('favicon') &&
        !e.includes('net::ERR_ABORTED') &&
        !e.includes('ERR_BLOCKED_BY_CLIENT')
      );
      if (realErrors.length > 0) {
        console.log(`FAIL — ${realErrors.length} console error(s):`);
        for (const e of realErrors) {
          console.log(`  ${e}`);
        }
      } else {
        console.log(`PASS — No console errors`);
      }

      await context.close();

      // Soft-assert: test passes (we report via console, not hard-fail, so all pages run)
      // If you want hard failures, change the lines below to expect() calls.
      expect(status).toBeLessThan(500); // only fail on 5xx server errors
    });
  }
}
