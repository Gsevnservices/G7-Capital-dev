// Tests for the four pages in stella/app/, in a real browser on this computer. Text checks only, no screenshots.
// The pages talk to the local worker. G7's sign-in address is answered by the test itself, so nothing leaves this computer.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { after, before, test } from 'node:test';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';
import { box, png, shop, start } from './local.mjs';

const REPO = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const SITE = 'http://localhost:8080', APP = SITE + '/stella/app/';
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.woff2': 'font/woff2' };
let s, browser;
before(async () => {
  s = await start(8787);
  /* The test hands the pages to the browser itself, so Chrome sees them as public and would not let them call this computer */
  browser = await chromium.launch({ args: ['--disable-features=LocalNetworkAccessChecks'] });
});
after(async () => { await browser?.close(); await s?.stop(); });

/* A fresh browser on a phone-sized screen. outside = every address that should not have been asked for. */
async function visitor({ who, mustChange = false, width = 375 } = {}) {
  const context = await browser.newContext({ viewport: { width, height: 760 }, acceptDownloads: true, permissions: ['clipboard-read', 'clipboard-write'] });
  const outside = [], errors = [], logins = [];
  await context.route('**/*', async (route) => {
    const u = new URL(route.request().url());
    if (u.origin === s.base) return route.continue();
    if (u.origin === SITE || u.hostname === 'gsevnservices.in') {                       // the site's files, straight from this folder
      const f = path.join(REPO, path.normalize(decodeURIComponent(u.pathname)));
      return fs.existsSync(f) && fs.statSync(f).isFile() ? route.fulfill({ body: fs.readFileSync(f), contentType: TYPES[path.extname(f)] || 'application/octet-stream' }) : route.fulfill({ status: 404, body: 'no such page' });
    }
    if (u.hostname === 'g7-proxy-dev.gsevnservices.workers.dev') {
      const headers = { 'Access-Control-Allow-Origin': SITE, 'Access-Control-Allow-Headers': 'authorization, content-type' };
      if (route.request().method() === 'OPTIONS') return route.fulfill({ status: 204, headers });
      if (u.pathname === '/auth/login') {
        const b = route.request().postDataJSON(); logins.push(b.firmCode);
        return b.password === 'right' ? route.fulfill({ headers, json: { token: 'test-session-' + b.firmCode, firmCode: b.firmCode, firmName: 'Sharma Crockery', mustChangePassword: mustChange } }) : route.fulfill({ status: 401, headers, json: { error: 'Unauthorized' } });
      }
      if (u.pathname === '/data/load') return route.fulfill({ headers, json: { data: u.searchParams.get('type') === 'kb' ? 'my own data' : null } });
      if (u.pathname === '/auth/logout' || u.pathname === '/auth/validate') return route.fulfill({ status: u.pathname.endsWith('validate') ? 401 : 200, headers, json: {} });
    }
    outside.push(u.href); return route.abort();
  });
  const page = await context.newPage();
  page.setDefaultTimeout(10000);
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('console', (m) => { if (m.type() === 'error' && !/status of 4\d\d/.test(m.text())) errors.push(m.text()); });
  page.on('dialog', (d) => d.accept());
  if (who) { await page.goto(APP + 'app.css'); await page.evaluate((t) => localStorage.setItem('g7_session_token', t), 'test-session-' + who); }
  const finish = async () => { await context.close(); assert.deepEqual(errors, [], 'errors on the page'); assert.deepEqual(outside, [], 'asked for something outside'); };
  return { page, finish, logins, errors };
}
const at = (page, name) => page.waitForURL(APP + name);
const fits = async (page) => assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), 'the page is wider than the phone: ' + page.url());
const makeShop = async (who) => assert.equal((await s.call(who, 'POST', '/stella/shop', shop())).status, 200);
async function fillShop(page) {
  for (const [k, v] of Object.entries({ name: 'Sharma Crockery', area: 'Civil Lines', city: 'Bareilly', address: 'Shop 4, Station Road', phone: '98370 12456', whatsapp: '+91 98370 12456' })) await page.fill('#' + k, v);
  await page.selectOption('#category', 'food');
}

test('sign in, set up the shop, upload, watch it get made, download, delete, sign out', async () => {
  const { page, finish, logins } = await visitor();
  /* Sign in */
  await page.goto(APP + 'index.html');
  await page.getByRole('heading', { name: 'Sign in to Stella' }).waitFor();
  assert.equal(await page.getByRole('link', { name: 'Request early access' }).getAttribute('href'), '../index.html#access');
  await fits(page);
  await page.fill('#username', 'shopkeeper'); await page.fill('#password', 'wrong'); await page.click('#submit');
  await page.getByText('Wrong username or password').waitFor();
  await page.evaluate(() => localStorage.setItem('g7_deal_history', '["the last member"]'));
  await page.fill('#password', 'right'); await page.click('#submit');
  await at(page, 'setup.html');
  assert.deepEqual(logins, ['SHOPKEEPER', 'SHOPKEEPER']);
  assert.deepEqual(await page.evaluate(() => [localStorage.g7_deal_history, localStorage.g7_firm_knowledge_base]), [null, 'my own data'].map((v) => v ?? undefined), "the last member's data is gone, this member's is loaded");

  /* Set up the shop */
  await page.locator('#page').waitFor(); await fits(page);
  assert.equal(await page.inputValue('#name'), 'Shop SHOPKEEPER', 'starts with the name on the account');
  await fillShop(page);
  assert.deepEqual([await page.inputValue('#accent'), await page.inputValue('#accent2')], ['#7a3b1d', '#f0c987'], 'the suggested colours follow the kind of shop');
  await page.fill('#accent', '#123456'); await page.selectOption('#category', 'fashion');
  assert.equal(await page.inputValue('#accent'), '#123456', 'a colour the member chose is kept');
  await page.fill('#phone', '12345'); await page.click('#submit');
  await page.getByText('Phone must be a real 10-digit').waitFor();
  assert.equal(await page.getAttribute('#phone', 'aria-invalid'), 'true');
  await page.fill('#phone', '98370 12456');
  await page.setInputFiles('#logo', { name: 'logo.png', mimeType: 'image/png', buffer: Buffer.from(png()) });
  await page.click('#submit');
  await at(page, 'upload.html');
  const row = s.sql('SELECT * FROM shops WHERE owner_user_id = ?', 'SHOPKEEPER')[0];
  assert.deepEqual([row.phone, row.category, row.accent, row.city], ['9837012456', 'fashion', '#123456', 'Bareilly']); assert.ok(row.logo_key);

  /* Upload */
  await page.getByText('You have 5 uploads left today').waitFor(); await fits(page);
  const pick = (name, b) => page.setInputFiles('#photo', { name, mimeType: 'image/jpeg', buffer: Buffer.from(b) });
  await pick('IMG_1.HEIC', box('heic'));
  await page.getByText('choose Most Compatible').waitFor();
  await pick('renamed.jpg', box('heic'));
  await page.getByText('choose Most Compatible').waitFor();
  await pick('mug.png', png(300, 200)); await page.locator('#preview').waitFor();
  assert.ok(await page.evaluate(async () => { const i = document.getElementById('preview'); await i.decode(); return i.naturalWidth === 300; }), 'the preview shows the photo');
  await page.fill('#product_name', '<img src=x onerror=alert(1)>'); await page.fill('#price', '349'); await page.fill('#mrp', '300'); await page.click('#submit');
  await page.getByText('MRP must be higher than the price').waitFor();
  await page.fill('#mrp', '499'); await page.fill('#offer', '10% OFF');
  await page.clock.install();
  await page.click('#submit');

  /* My content: waiting */
  await at(page, 'content.html');
  const card = page.locator('.job');
  await card.getByText('Queued').waitFor(); await fits(page);
  assert.equal(await card.locator('.doing').textContent(), "Stella's studio is busy right now", 'the Mac has not been heard from yet');
  assert.match(await card.locator('.hint').textContent(), /saved and will be made soon\. Please look here/, 'no email is promised to a shop that gave none');
  assert.equal(await card.locator('h2').textContent(), '<img src=x onerror=alert(1)>', 'a name is shown as text, never run');
  assert.match(await card.textContent(), /₹349 ₹499 · 10% OFF/);
  assert.equal(s.sql("SELECT COUNT(*) AS n FROM jobs WHERE status = 'queued'")[0].n, 1);

  /* The Mac takes the job; the page notices by itself after 5 seconds, and follows each step */
  const c = (await s.render('POST', '/render/claim', {})).data;
  await page.clock.fastForward(4000); assert.equal(await card.locator('.chip').textContent(), 'Queued');
  await page.clock.fastForward(1500); await card.getByText('Making', { exact: true }).waitFor();
  await card.locator('.spinner').evaluate((el) => { el.dataset.same = 'yes'; });
  const list = () => card.locator('.steps li').evaluateAll((all) => all.map((li) => (li.className || '-') + ' ' + li.textContent));
  const names = ['Photo received', 'Cutting out your product', 'Setting the scene', 'Making the reel', 'Checking every detail', 'Ready'];
  for (const [n, step] of ['cutout', 'scene', 'reel', 'checking'].entries()) {
    assert.equal((await s.render('POST', '/render/progress/' + c.job.id, { step }, c.job.lock)).status, 200);
    await page.clock.fastForward(5000); await card.locator('.steps li.now', { hasText: names[n + 1] }).waitFor();
    assert.deepEqual(await list(), names.map((t, i) => (i <= n ? 'ok ' : i === n + 1 ? 'now ' : '- ') + t));
  }
  assert.equal(await card.locator('.doing').textContent(), 'Stella is making your content');
  assert.match(await card.locator('.hint').textContent(), /Usually ready in about a minute\. You can close this page\. Add your email/);
  assert.match(await card.locator('.time').textContent(), /^\d+ s$/);
  assert.equal(await card.locator('.spinner').getAttribute('data-same'), 'yes', 'the spinner was not drawn again'); await fits(page);
  const picture = Uint8Array.from(await page.evaluate(async () => { const k = document.createElement('canvas'); k.width = 108; k.height = 135; k.getContext('2d').fillRect(0, 0, 108, 135); return [...new Uint8Array(await (await new Promise((r) => k.toBlob(r, 'image/jpeg'))).arrayBuffer())]; }));
  for (const [kind, b] of [['reel', box('isom')], ['post_4x5', picture], ['status_9x16', picture], ['caption', new TextEncoder().encode('Mug\nPrice: ₹349 <b>')]]) assert.equal((await s.render('POST', `/render/output/${c.job.id}?kind=${kind}`, b, c.job.lock)).status, 201);
  assert.equal((await s.render('POST', '/render/done/' + c.job.id, { ok: true, verify: { result: 'PASS' } }, c.job.lock)).data.status, 'done');
  await page.clock.fastForward(5000); await card.locator('.chip.done').waitFor();

  /* Ready: picture, reel, downloads, caption */
  await card.locator('.shot img').waitFor(); await fits(page);
  assert.equal(await card.locator('.shot img').evaluate((i) => i.naturalWidth), 108);
  for (const [name, f] of [['Download reel', 'stella-reel.mp4'], ['Download post', 'stella-post.jpg'], ['Download status', 'stella-status.jpg']]) {
    const [d] = await Promise.all([page.waitForEvent('download'), card.getByRole('button', { name }).click()]);
    assert.equal(d.suggestedFilename(), f);
    assert.deepEqual(new Uint8Array(fs.readFileSync(await d.path())), f.endsWith('mp4') ? box('isom') : picture);
  }
  await card.getByRole('button', { name: 'Copy caption' }).click(); await card.getByText('Copied').waitFor();
  assert.equal(await page.evaluate(() => navigator.clipboard.readText()), 'Mug\nPrice: ₹349 <b>');
  await card.getByRole('button', { name: 'Play reel' }).click(); await card.locator('video').waitFor();
  assert.match(await card.locator('video').getAttribute('src'), /^blob:/);

  /* Change the shop, delete, sign out */
  await page.goto(APP + 'setup.html'); await page.getByText('Your logo is saved').waitFor();
  assert.equal(await page.inputValue('#phone'), '9837012456');
  await page.fill('#area', 'Rampur Garden'); await page.click('#submit'); await page.getByText('Saved.').waitFor();
  await page.goto(APP + 'index.html'); await at(page, 'content.html');
  await card.getByRole('button', { name: 'Delete' }).click(); await page.getByText('Nothing here yet').waitFor();
  assert.equal(s.files().length, 1, 'only the logo is left');
  await page.click('#signOut'); await at(page, 'index.html'); await page.locator('#form').waitFor();
  assert.equal(await page.evaluate(() => localStorage.getItem('g7_session_token')), null);
  await finish();
});

test('every page sends each visitor to the right place', async () => {
  for (const name of ['setup.html', 'upload.html', 'content.html']) {
    const a = await visitor(); await a.page.goto(APP + name); await at(a.page, 'index.html'); await a.page.locator('#form').waitFor(); await a.finish();
  }
  const old = await visitor({ who: 'expired-session' }); await old.page.goto(APP + 'content.html'); await at(old.page, 'index.html'); await old.page.locator('#form').waitFor(); await old.finish();
  const fresh = await visitor({ who: 'NEWSHOP' }); await fresh.page.goto(APP + 'upload.html'); await at(fresh.page, 'setup.html'); await fresh.finish();
  await makeShop('HASSHOP');
  const back = await visitor({ who: 'HASSHOP' }); await back.page.goto(APP + 'index.html'); await at(back.page, 'content.html'); await back.finish();
});

test('trouble at G7 shows a message and does not sign the member out', async () => {
  const v = await visitor({ who: 'BROKEN' });
  await v.page.goto(APP + 'content.html'); await v.page.getByText('We could not check your sign-in').waitFor();
  assert.ok(await v.page.evaluate(() => localStorage.getItem('g7_session_token')));
  v.errors.splice(0);                                       // the browser notes the 503 itself
  await v.finish();
});

test('an account with a password set by G7 goes to the change-password page', async () => {
  const v = await visitor({ mustChange: true });
  await v.page.goto(APP + 'index.html'); await v.page.fill('#username', 'FIRST'); await v.page.fill('#password', 'right');
  await Promise.all([v.page.waitForRequest(SITE + '/change-password.html'), v.page.click('#submit')]);
  await v.page.waitForURL(SITE + '/change-password.html');
  assert.equal(await v.page.evaluate(() => localStorage.getItem('g7_after_change')), 'stella/app/index.html');
  await v.page.context().close();
});

test('uploads used up, a failed job, and the live site', async () => {
  await makeShop('FULL'); const id = s.sql('SELECT id FROM shops WHERE owner_user_id = ?', 'FULL')[0].id;
  for (let i = 0; i < 5; i++) { const f = new FormData(); f.set('photo', new Blob([png()])); f.set('product_name', 'Cup ' + i); f.set('price', '99'); assert.equal((await s.call('FULL', 'POST', '/stella/photos', f)).status, 201); }
  s.sql("UPDATE jobs SET status = 'failed' WHERE shop_id = ?", id);
  const v = await visitor({ who: 'FULL', width: 1280 });
  await v.page.goto(APP + 'upload.html'); await v.page.getByText("You have used today's uploads").waitFor(); assert.ok(await v.page.isDisabled('#submit'));
  await v.page.goto(APP + 'content.html'); await v.page.getByText('Something went wrong on our side').first().waitFor();
  assert.equal(await v.page.getByRole('link', { name: 'Try another photo' }).first().getAttribute('href'), 'upload.html');
  assert.deepEqual(await v.page.locator('.job h2').allTextContents(), ['Cup 4', 'Cup 3', 'Cup 2', 'Cup 1', 'Cup 0'], 'newest first'); await fits(v.page);
  await v.page.goto('https://gsevnservices.in/stella/app/index.html'); await v.page.getByText('Stella is not open here yet').waitFor();
  await v.finish();
});

/* A real photo made by the browser. turn: adds a phone's "this photo lies on its side" note */
async function photo(page, w, h, { type = 'image/jpeg', clear = false, turn = false } = {}) {
  const b = Buffer.from(await page.evaluate(async ([w, h, type, clear]) => {
    const k = document.createElement('canvas'); k.width = w; k.height = h; const c = k.getContext('2d');
    if (!clear) { c.fillStyle = '#ccc'; c.fillRect(0, 0, w, h); }
    c.fillStyle = '#c00'; c.fillRect(0, 0, w / 4, h / 4);                              // one red corner, to see which way is up
    return [...new Uint8Array(await (await new Promise((r) => k.toBlob(r, type, 0.9))).arrayBuffer())];
  }, [w, h, type, clear]));
  return turn ? Buffer.concat([b.subarray(0, 2), Buffer.from('ffe10022457869660000' + '4d4d002a00000008' + '0001' + '0112000300000001' + '00060000' + '00000000', 'hex'), b.subarray(2)]) : b;
}
/* What the server got: type, size, and the colour near each corner */
async function received(page, who) {
  const row = s.sql('SELECT p.* FROM photos p JOIN shops s ON s.id = p.shop_id WHERE s.owner_user_id = ? ORDER BY p.created_at DESC', who)[0];
  const f = await s.render('GET', '/render/photo/' + row.id);
  const corners = await page.evaluate(async (b) => { const i = await createImageBitmap(new Blob([new Uint8Array(b)])), k = document.createElement('canvas'); k.width = i.width; k.height = i.height; const c = k.getContext('2d'); c.drawImage(i, 0, 0);
    return [[20, 20], [i.width - 20, 20], [20, i.height - 20], [i.width - 20, i.height - 20]].map(([x, y]) => { const d = c.getImageData(x, y, 1, 1).data; return d[3] < 9 ? 'clear' : d[0] > 150 && d[1] < 80 ? 'red' : 'grey'; }); }, [...f.bytes]);
  return { type: f.headers.get('Content-Type'), size: [row.width, row.height], corners, exif: Buffer.from(f.bytes.subarray(0, 400)).includes('Exif'), name: row.original_name };
}

test('the phone makes the photo smaller, turns it upright and keeps see-through pictures', async () => {
  await makeShop('PHONE');
  const { page, finish } = await visitor({ who: 'PHONE' });
  const send = async (name, buffer) => {
    await page.goto(APP + 'upload.html'); await page.locator('#page').waitFor();
    await page.setInputFiles('#photo', { name, mimeType: 'image/jpeg', buffer });
    await page.fill('#product_name', 'Mug'); await page.fill('#price', '349'); await page.click('#submit'); await at(page, 'content.html');
    return received(page, 'PHONE');
  };
  assert.deepEqual(await send('IMG_1.jpg', await photo(page, 6000, 4000)), { type: 'image/jpeg', size: [2400, 1600], corners: ['red', 'grey', 'grey', 'grey'], exif: false, name: 'IMG_1.jpg' });
  assert.deepEqual(await send('IMG_2.jpg', await photo(page, 3000, 2000, { turn: true })), { type: 'image/jpeg', size: [1600, 2400], corners: ['grey', 'red', 'grey', 'grey'], exif: false, name: 'IMG_2.jpg' }, 'on its side: turned upright');
  assert.deepEqual((await send('small.webp', await photo(page, 800, 600, { type: 'image/webp' }))), { type: 'image/jpeg', size: [800, 600], corners: ['red', 'grey', 'grey', 'grey'], exif: false, name: 'small.jpg' }, 'never made bigger');
  assert.deepEqual(await send('cut.png', await photo(page, 3000, 3000, { type: 'image/png', clear: true })), { type: 'image/png', size: [2400, 2400], corners: ['red', 'clear', 'clear', 'clear'], exif: false, name: 'cut.png' });
  await finish();
});

test('a photo that cannot be opened is explained; a JPG works as a logo', async () => {
  await makeShop('LOGOJPG');
  const { page, finish } = await visitor({ who: 'LOGOJPG' });
  await page.goto(APP + 'upload.html'); await page.locator('#page').waitFor();
  await page.click('#submit'); await page.getByText('Please choose a photo.').waitFor();
  await page.setInputFiles('#photo', { name: 'notes.jpg', mimeType: 'image/jpeg', buffer: Buffer.from('not a picture at all, sorry') });
  await page.getByText('could not be opened').waitFor(); await page.click('#submit'); await page.getByText('could not be opened').waitFor();
  const big = await photo(page, 5000, 4000);
  await page.goto(APP + 'setup.html'); await page.locator('#page').waitFor();
  await page.setInputFiles('#logo', { name: 'logo.jpg', mimeType: 'image/jpeg', buffer: big }); await page.click('#submit'); await page.getByText('Saved. New content').waitFor();
  const id = s.sql('SELECT id FROM shops WHERE owner_user_id = ?', 'LOGOJPG')[0].id, got = await s.render('GET', '/render/logo/' + id);
  assert.equal(got.headers.get('Content-Type'), 'image/png'); assert.ok(got.bytes.length < 2 * 1024 * 1024);
  await finish();
});

test('waiting card: promises an email only with an address; the studio goes quiet and comes back', async () => {
  await makeShop('QUIET'); const f = new FormData(); f.set('photo', new Blob([png()])); f.set('product_name', 'Cup'); f.set('price', '99');
  assert.equal((await s.call('QUIET', 'POST', '/stella/photos', f)).status, 201);
  const beat = (ago) => s.sql('UPDATE heartbeat SET seen_at = ?', Date.now() - ago);
  beat(0);
  const { page, finish } = await visitor({ who: 'QUIET' });
  await page.goto(APP + 'content.html');
  await page.getByText("Usually ready in about a minute. You can close this page \u2014 we'll email you when it's ready.").waitFor();
  beat(125000); await page.getByText("Stella's studio is busy right now").waitFor(); await page.getByText("Your content is saved and will be made soon \u2014 we'll email you.").waitFor();
  beat(0); await page.getByText('Stella is making your content').waitFor();
  await page.emulateMedia({ reducedMotion: 'reduce' }); assert.equal(await page.locator('.spinner').evaluate((el) => getComputedStyle(el).animationName), 'none');
  await finish();
});
