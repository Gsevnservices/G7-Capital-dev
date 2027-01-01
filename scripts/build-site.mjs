// G7 Capital: builds the folder that goes on Cloudflare Pages.
//
//   node scripts/build-site.mjs dev  main        ->  dist/g7-site-dev
//   node scripts/build-site.mjs prod prod/main   ->  dist/g7-site
//
// It copies ONLY the site files listed below, and only files saved in git at the given
// branch, so half-finished work and private files can never slip in. It also writes the
// Cloudflare settings files: _headers (security headers) and _redirects (keeps .html addresses).
// It stops with an error if anything private, or any kind of file it does not know, shows up.
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [, , site, ref = 'main'] = process.argv;
if (site !== 'dev' && site !== 'prod') fail('Say which site: dev or prod.');
const NAME = site === 'prod' ? 'g7-site' : 'g7-site-dev';
const OUT = path.join(REPO, 'dist', NAME);

/* ── 1. What may be published ── */
const FOLDERS = ['assets', 'scout', 'workspace', 'aria', 'stella', 'alex'];
const FILE_TYPES = ['.html', '.js', '.css', '.png', '.jpg', '.jpeg', '.webp', '.svg', '.ico', '.woff2'];
const EXTRA = ['assets/fonts/OFL.txt']; // the font licence has to travel with the fonts

/* ── 2. What must never be published (a second check, on the finished folder) ── */
const NEVER = [
  /(^|\/)claude\.md$/i, /(^|\/)agents\.md$/i, /\.md$/i, /(^|\/)docs(\/|$)/i, /(^|\/)wrangler\./i,
  /(^|\/)migrations(\/|$)/i, /(^|\/)scripts(\/|$)/i, /(^|\/)tests?(\/|$)/i, /(^|\/)stella-engine(\/|$)/i,
  /cloudflare-worker/i, /(^|\/)passwords\.js$/i, /(^|\/)package(-lock)?\.json$/i, /(^|\/)node_modules(\/|$)/i,
  /(^|\/)CNAME$/i, /(^|\/)\./, /\.(sql|toml|env|map|sh|py|mjs|cjs)$/i, /^(?!assets\/fonts\/OFL\.txt$).*\.txt$/i
];

/* ── 3. Pages anyone may find in a search engine. Every other page is hidden. ── */
const PUBLIC = [
  'index.html', 'alex/index.html', 'aria/index.html', 'stella/index.html',
  ...['about', 'contact', 'delivery', 'landing', 'pricing', 'privacy', 'refund', 'signup', 'terms', 'security'].map(n => 'scout/' + n + '.html')
];

function fail(msg) { console.error('BUILD STOPPED: ' + msg); process.exit(1); }
const git = (...a) => execFileSync('git', a, { cwd: REPO, maxBuffer: 1e9 });

/* ── Copy ── */
const all = git('ls-tree', '-r', '-z', '--name-only', ref).toString().split('\0').filter(Boolean);
const wanted = all.filter(f => (!f.includes('/') && f.endsWith('.html')) || FOLDERS.includes(f.split('/')[0]));
const files = wanted.filter(f => {
  if (path.basename(f) === '.DS_Store') return false;
  if (FILE_TYPES.includes(path.extname(f).toLowerCase()) || EXTRA.includes(f)) return true;
  fail('do not know this kind of file: ' + f + '. Add its type to FILE_TYPES if it belongs on the site.');
});
if (!files.includes('index.html')) fail('no homepage found at ' + ref);
/* Files are written over the old ones, not deleted first: macOS can leave copies such as
   "404 2.html" behind when a folder is deleted and made again quickly. */
const written = new Set();
const put = (f, data) => { written.add(f); const to = path.join(OUT, f); fs.mkdirSync(path.dirname(to), { recursive: true }); fs.writeFileSync(to, data); };
for (const f of files) put(f, git('show', ref + ':' + f));
/* Without a 404 page Cloudflare answers unknown addresses with the homepage */
if (!files.includes('404.html')) put('404.html', fs.readFileSync(path.join(REPO, '404.html')));

/* ── _headers ── */
const pages = files.filter(f => f.endsWith('.html') && f !== '404.html');
const text = f => fs.readFileSync(path.join(OUT, f), 'utf8');
const BASE = {
  'default-src': "'self'", 'script-src': "'self' 'unsafe-inline'", 'style-src': "'self' 'unsafe-inline'", 'font-src': "'self' data:",
  'img-src': "'self' data:", 'connect-src': "'self' https://g7-proxy.gsevnservices.workers.dev https://g7-proxy-dev.gsevnservices.workers.dev",
  'frame-src': "'none'", 'worker-src': "'none'", 'form-action': "'self'", 'object-src': "'none'", 'base-uri': "'self'"
};
/* The rule is the page's own <meta> rule. Older pages have none: they get the same base rule,
   plus the outside addresses they already load. */
function rule(f) {
  const h = text(f), meta = h.match(/http-equiv="Content-Security-Policy"\s+content="([^"]*)"/);
  let r;
  if (meta) r = meta[1];
  else {
    const c = { ...BASE };
    if (/fonts\.googleapis\.com/.test(h)) { c['style-src'] += ' https://fonts.googleapis.com'; c['font-src'] += ' https://fonts.gstatic.com'; }
    if (/cdnjs\.cloudflare\.com/.test(h)) { c['script-src'] += ' https://cdnjs.cloudflare.com'; c['connect-src'] += ' https://cdnjs.cloudflare.com'; c['img-src'] += ' blob:'; c['worker-src'] = 'blob:'; }
    if (/formspree\.io/.test(h)) c['connect-src'] += ' https://formspree.io';
    if (/www\.youtube\.com\/embed/.test(h)) c['frame-src'] = 'https://www.youtube.com';
    if (/youtube-nocookie\.com/.test(h)) c['frame-src'] = 'https://www.youtube-nocookie.com';
    r = Object.entries(c).map(e => e.join(' ')).join('; ');
  }
  return r + "; frame-ancestors 'none'"; // no other site may show this page inside its own
}
const mic = f => /SpeechRecognition|getUserMedia|MediaRecorder/.test(text(f));
const permissions = on => 'camera=(), microphone=(' + (on ? 'self' : '') + '), geolocation=()';
/* Every address a page answers on: /x.html, /x, and /folder/ for index pages */
const addresses = f => f.endsWith('index.html') ? ['/' + f, '/' + f.slice(0, -10)] : ['/' + f, '/' + f.slice(0, -5)];

const rules = pages.map(rule), usual = [...rules].sort((a, b) => rules.filter(x => x === b).length - rules.filter(x => x === a).length)[0];
const H = ['# Made by scripts/build-site.mjs. Do not edit by hand.', '/*',
  '  Strict-Transport-Security: max-age=86400',
  '  X-Frame-Options: DENY',
  '  X-Content-Type-Options: nosniff',
  '  ! Referrer-Policy', '  Referrer-Policy: strict-origin-when-cross-origin',
  '  Permissions-Policy: ' + permissions(false),
  '  Content-Security-Policy: ' + usual,
  '  X-Robots-Tag: noindex, nofollow',
  '  ! Access-Control-Allow-Origin'];
pages.forEach((f, i) => {
  const L = [];
  if (rules[i] !== usual) L.push('  ! Content-Security-Policy', '  Content-Security-Policy: ' + rules[i]);
  if (mic(f)) L.push('  ! Permissions-Policy', '  Permissions-Policy: ' + permissions(true));
  if (site === 'prod' && PUBLIC.includes(f)) L.push('  ! X-Robots-Tag');
  if (L.length) for (const a of addresses(f)) H.push(a, ...L);
});
if (site === 'prod') {
  H.push('/assets/*', '  ! X-Robots-Tag');
  /* The pages.dev addresses are copies: keep them out of search engines (this comes last, so it wins) */
  for (const h of ['https://:project.pages.dev/*', 'https://:version.:project.pages.dev/*']) H.push(h, '  X-Robots-Tag: noindex, nofollow');
}
if (H.filter(l => /^(\/|https:)/.test(l)).length > 100) fail('more than 100 header rules (Cloudflare\'s limit)');
if (H.some(l => l.length > 2000)) fail('a header line is over 2,000 characters (Cloudflare\'s limit)');
put('_headers', H.join('\n') + '\n');

/* ── _redirects: serve /x.html as it is. By default Cloudflare shortens it to /x, which breaks
      the password-change page, the phone menu and "back to my page" after login. ── */
put('_redirects', pages.map(f => { const [full, short] = addresses(f); return full + ' ' + short + ' 200'; }).join('\n') + '\n');

/* ── Last check, on what is really in the folder ── */
const list = () => fs.readdirSync(OUT, { recursive: true, withFileTypes: true }).filter(e => !e.isDirectory()).map(e => path.relative(OUT, path.join(e.parentPath, e.name)));
/* Remove anything this build did not write (old files, macOS copies), then make sure it is gone */
for (const f of list()) if (!written.has(f)) fs.rmSync(path.join(OUT, f), { force: true });
const made = list(), extra = made.filter(f => !written.has(f));
if (extra.length || made.length !== written.size) fail('the folder does not hold exactly the files of this build: ' + (extra.join(', ') || 'some are missing'));
const bad = made.filter(f => NEVER.some(n => n.test(f)));
if (bad.length) { fs.rmSync(OUT, { recursive: true, force: true }); fail('private files in the folder: ' + bad.join(', ')); }
console.log(`${NAME}: ${made.length} files, ${pages.length} pages, from ${ref} (${git('rev-parse', '--short', ref).toString().trim()}). No private files.`);
