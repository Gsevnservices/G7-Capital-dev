// Tests for the worker's routes, against "wrangler dev --local". Nothing here touches the internet.
import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { sendReady } from '../src/email.js';
import { indianMobile, kindOf, sizeOf } from '../src/checks.js';
import { box, cameraJpg, jpg, photoForm, png, shop, start, webp } from './local.mjs';

let s;
before(async () => { s = await start(8791); });
after(async () => { await s?.stop(); });

const NOWHERE = '00000000-0000-4000-8000-000000000000';
const bytes = (t) => new TextEncoder().encode(t);
const clearQueue = () => s.sql("UPDATE jobs SET status = 'failed' WHERE status IN ('queued','rendering')");
async function openShop(who, more) { const r = await s.call(who, 'POST', '/stella/shop', shop(more)); assert.equal(r.status, 200, JSON.stringify(r.data)); return r.data.shop; }
async function upload(who, more) { const r = await s.call(who, 'POST', '/stella/photos', photoForm(png(), more)); assert.equal(r.status, 201, JSON.stringify(r.data)); return r.data; }
const claim = async () => (await s.render('POST', '/render/claim', { worker: 'test-mac' })).data;
async function sendAll(c) {
  for (const [kind, b] of Object.entries({ reel: box('isom'), post_4x5: jpg(1080, 1350), status_9x16: jpg(1080, 1920), caption: bytes('Blue Mug\nPrice: ₹349\n') })) {
    const r = await s.render('POST', `/render/output/${c.job.id}?kind=${kind}`, b, c.job.lock);
    assert.equal(r.status, 201, kind + JSON.stringify(r.data));
  }
}
const done = (c, body = { ok: true, verify: { result: 'PASS' } }) => s.render('POST', '/render/done/' + c.job.id, body, c.job.lock);

test('without a valid session every shop route answers 401', async () => {
  for (const [m, p] of [['GET', '/stella/me'], ['POST', '/stella/shop'], ['POST', '/stella/logo'], ['POST', '/stella/photos'], ['GET', '/stella/content'], ['GET', '/stella/file/' + NOWHERE], ['DELETE', '/stella/photos/' + NOWHERE], ['GET', '/stella/nothing-here']]) {
    assert.equal((await s.call(null, m, p)).status, 401, m + p);
    assert.equal((await s.call('no-such-member', m, p)).status, 401, m + p);
  }
  assert.equal((await s.call('BROKEN', 'GET', '/stella/me')).status, 503, 'trouble at G7 must not sign the member out');
});

test('without the render token every render route answers 401', async () => {
  for (const [m, p] of [['POST', '/render/claim'], ['GET', '/render/photo/' + NOWHERE], ['GET', '/render/logo/' + NOWHERE], ['POST', '/render/output/' + NOWHERE], ['POST', '/render/progress/' + NOWHERE], ['POST', '/render/done/' + NOWHERE]]) {
    assert.equal((await s.call(null, m, p)).status, 401);
    assert.equal((await s.call('ALICE', m, p)).status, 401, 'a member is not the render worker');
    assert.equal((await s.call(null, m, p, undefined, { Authorization: 'Bearer ' + s.renderToken + 'x' })).status, 401);
  }
  assert.equal((await s.call(null, 'GET', '/stella/me', undefined, { Authorization: 'Bearer ' + s.renderToken })).status, 401, 'the render token is not a session');
});

test('only our own sites may call from a browser', async () => {
  for (const [origin, ok] of [['https://gsevnservices.github.io', true], ['http://localhost:8080', true], ['https://evil.example', false], ['https://gsevnservices.github.io.evil.example', false], ['null', false]]) {
    const pre = await s.call(null, 'OPTIONS', '/stella/me', undefined, { Origin: origin });
    assert.equal(pre.status, ok ? 204 : 403);
    assert.equal(pre.headers.get('Access-Control-Allow-Origin'), ok ? origin : null);
    assert.equal((await s.call('CORS', 'GET', '/stella/me', undefined, { Origin: origin })).headers.get('Access-Control-Allow-Origin'), ok ? origin : null);
  }
});

test('shop: saved, tidied and updated in place', async () => {
  const me = await s.call('SHOP1', 'GET', '/stella/me');
  assert.deepEqual(me.data, { user: { firmCode: 'SHOP1', firmName: 'Shop SHOP1' }, shop: null, uploads_left_today: 5 });
  const a = await openShop('SHOP1');
  assert.equal(a.phone, '9837012456'); assert.equal(a.handle, '@sharma.crockery'); assert.equal(a.accent, '#8A3F60'); assert.equal(a.has_logo, false);
  assert.ok(!('owner_user_id' in a) && !('logo_key' in a));
  const b = await openShop('SHOP1', { name: '  Sharma   Steel ', id: NOWHERE, owner_user_id: 'SHOP2' });
  assert.equal(b.id, a.id); assert.equal(b.name, 'Sharma Steel');
  assert.equal(s.sql('SELECT COUNT(*) AS n FROM shops WHERE owner_user_id = ?', 'SHOP1')[0].n, 1);
  assert.equal(s.sql('SELECT COUNT(*) AS n FROM shops WHERE owner_user_id = ?', 'SHOP2')[0].n, 0, 'the form cannot name another owner');
});

test('shop: wrong details are refused, with the field named', async () => {
  const wrong = { name: ['', 'A', 'x'.repeat(41), 'Bad\u202Ename'], category: ['', 'jewellery', null], area: [''], city: [''], address: ['', 'abc'], phone: ['', '12345', '5837012456', '9999999999', '98XXXXXXXX', '9876543210', '+1 9837012456'],
    whatsapp: ['', '0581-2345678'], email: ['nope', 'a@b', 'a@b.com, c@d.com'], language: ['hindi', ''], handle: ['has space', '<b>'], accent: ['red', '#12345', '#1234567', 'url(x)'], accent2: ['', '#GGGGGG'] };
  let n = 0;
  for (const [field, values] of Object.entries(wrong)) for (const v of values) {
    const r = await s.call('WRONG' + (n++ >> 3), 'POST', '/stella/shop', shop({ [field]: v }));   // several accounts, because of the speed limit
    assert.equal(r.status, 400, field + ': ' + v); assert.equal(r.data.field, field); assert.ok(r.data.message);
  }
  for (const body of ['not json', '[]', 'null', '""']) assert.equal((await s.call('WRONGX', 'POST', '/stella/shop', body)).status, 400);
  assert.equal((await s.call('WRONGX', 'POST', '/stella/shop', 'x'.repeat(20000))).status, 413);
  for (const v of ['98370 12456', '+91-98370-12456', '919837012456', '(098370)12456']) assert.equal(indianMobile(v), '9837012456');
  assert.equal(indianMobile('9198370124'), '9198370124', 'a number that starts with 91 is kept whole');
});

test('logo: PNG only, 2 MB at most, and the old one is removed', async () => {
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', png())).status, 409, 'needs a shop first');
  const { id } = await openShop('LOGO');
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', jpg())).status, 415);
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', bytes('<svg onload=alert(1)>'))).status, 415);
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', png(40, 30, 2 * 1024 * 1024))).status, 413);
  const logos = () => s.files().filter((k) => k.startsWith('l/'));
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', png())).status, 200);
  const first = logos();
  assert.equal((await s.call('LOGO', 'POST', '/stella/logo', png(50, 50))).status, 200);
  assert.equal(first.length, 1); assert.equal(logos().length, 1); assert.notEqual(logos()[0], first[0]);
  assert.equal((await s.call('LOGO', 'GET', '/stella/me')).data.shop.has_logo, true);
  const got = await s.render('GET', '/render/logo/' + id);
  assert.equal(got.status, 200); assert.deepEqual(got.bytes, png(50, 50));
});

test('upload: type is judged by the first bytes, size and words are checked', async () => {
  assert.equal((await s.call('UP0', 'POST', '/stella/photos', photoForm())).status, 409, 'needs a shop first');
  for (const who of ['UP1', 'UP2']) await openShop(who);
  const send = (who, form) => s.call(who, 'POST', '/stella/photos', form);
  assert.equal((await send('UP1', photoForm(null))).data.field, 'photo');
  assert.equal((await send('UP1', photoForm(bytes('GIF89a and then a lot of other things')))).status, 415);
  assert.equal((await send('UP1', photoForm(box('isom'), {}, 'video.jpg'))).status, 415, 'a video named .jpg');
  const heic = await send('UP1', photoForm(box('heic'), {}, 'IMG_1.HEIC'));
  assert.equal(heic.status, 415); assert.equal(heic.data.error, 'heic'); assert.match(heic.data.message, /Most Compatible/);
  assert.equal((await send('UP1', photoForm(png().subarray(0, 14)))).status, 415);
  assert.equal((await send('UP1', photoForm(jpg(20000, 20000)))).status, 413, 'too many pixels');
  assert.equal((await send('UP1', photoForm(png(40, 30, 15 * 1024 * 1024)))).status, 413);
  assert.equal((await s.call('UP1', 'POST', '/stella/photos', { photo: 'x' })).status, 415);
  for (const [field, v] of [['product_name', ''], ['product_name', 'x'.repeat(41)], ['price', ''], ['price', '0'], ['price', '-5'], ['price', '3.5'], ['price', 'free'], ['price', '12345678'], ['mrp', '349'], ['mrp', '300'], ['offer', 'x'.repeat(21)]]) {
    const r = await send('UP2', photoForm(png(), { [field]: v }));
    assert.equal(r.status, 400, field + ': ' + v); assert.equal(r.data.field, field);
  }
  assert.equal(s.files().filter((k) => k.startsWith('p/')).length, s.sql('SELECT COUNT(*) AS n FROM photos')[0].n, 'refused photos leave nothing behind');
  assert.equal((await s.call('UP2', 'GET', '/stella/me')).data.uploads_left_today, 5, 'refused photos do not use up a turn');

  for (const [b, w, h] of [[png(41, 31), 41, 31], [jpg(1200, 900), 1200, 900], [webp(640, 480), 640, 480]]) {
    const r = await send('UP1', photoForm(b, { price: '₹1,349', mrp: '1499', offer: '10% OFF' }));
    assert.equal(r.status, 201); assert.equal(r.data.status, 'queued');
    const row = s.sql('SELECT * FROM photos WHERE id = ?', r.data.photo_id)[0];
    assert.deepEqual([row.width, row.height, row.price, row.mrp, row.offer, row.bytes], [w, h, 1349, 1499, '10% OFF', b.length]);
    assert.match(row.r2_key, /^p\/[0-9a-f-]{36}$/, 'the key says nothing about the shop');
  }
});

test('upload: JPGs as phones and programs write them are accepted, also over 2 MB', async () => {
  for (const [n, kinds] of [['exif'], ['jfif'], ['adobe'], ['jfif', 'exif', 'icc'], ['exif', 'icc', 'adobe']].entries()) {
    const b = cameraJpg(kinds, 4032, 3024, n > 2 ? 3e6 : 0);
    if (n % 5 === 0) await openShop('CAMERA');
    const r = await s.call('CAMERA', 'POST', '/stella/photos', photoForm(b));
    assert.equal(r.status, 201, kinds + JSON.stringify(r.data));
    const row = s.sql('SELECT width, height, bytes FROM photos WHERE id = ?', r.data.photo_id)[0];
    assert.deepEqual([row.width, row.height, row.bytes], [4032, 3024, b.length], 'the size of the photo, not of the small picture inside it');
  }
});

test('upload: a photo of nearly 15 MB is accepted', async () => {
  await openShop('BIG');
  assert.equal((await s.call('BIG', 'POST', '/stella/photos', photoForm(png(40, 30, 15 * 1024 * 1024 - 2000)))).status, 201);
});

test('daily limit: 5 a day, also when many arrive at once; deleting does not give a turn back', async () => {
  const { id } = await openShop('DAILY');
  const all = await Promise.all(Array.from({ length: 9 }, () => s.call('DAILY', 'POST', '/stella/photos', photoForm())));
  assert.deepEqual(all.map((r) => r.status).sort(), [201, 201, 201, 201, 201, 429, 429, 429, 429]);
  assert.equal(all.find((r) => r.status === 429).data.error, 'daily_limit');
  assert.equal((await s.call('DAILY', 'DELETE', '/stella/photos/' + all.find((r) => r.status === 201).data.photo_id)).status, 200);
  assert.equal((await s.call('DAILY', 'POST', '/stella/photos', photoForm())).status, 429);
  s.sql("UPDATE events SET created_at = created_at - 86400000 WHERE shop_id = ? AND type = 'photo_uploaded'", id);
  assert.equal((await s.call('DAILY', 'POST', '/stella/photos', photoForm())).status, 201, 'the next day works again');
});

test('speed limit: too many changes in a minute answers 429', async () => {
  const all = await Promise.all(Array.from({ length: 30 }, () => s.call('FAST', 'POST', '/stella/shop', {})));
  assert.ok(all.some((r) => r.status === 429 && r.data.error === 'slow_down'));
  assert.equal((await s.call('SLOW', 'POST', '/stella/shop', {})).status, 400, 'other accounts are not affected');
});

/* The next tests share one queue, so they run one after another and each starts with an empty queue. */

test('claim: two computers never get the same job, oldest first', async () => {
  clearQueue();
  await openShop('CLAIM');
  const ids = [];
  for (let i = 0; i < 4; i++) ids.push((await upload('CLAIM')).job_id);
  const got = await Promise.all(Array.from({ length: 12 }, claim));
  const jobs = got.filter((g) => g.job).map((g) => g.job.id);
  assert.equal(jobs.length, 4); assert.deepEqual([...jobs].sort(), [...ids].sort());
  clearQueue();
  const older = (await upload('CLAIM')).job_id;
  const c = await claim();
  assert.equal(c.job.id, older); assert.equal(c.job.attempt, 1);
  assert.equal(c.shop.phone, '9837012456'); assert.ok(!('email' in c.shop)); assert.equal(c.photo.price, 349); assert.equal(c.shop.logo_url, null);
  const photo = await s.render('GET', c.photo.url);
  assert.equal(photo.status, 200); assert.deepEqual(photo.bytes, png()); assert.equal(photo.headers.get('Content-Type'), 'image/png');
  assert.equal((await claim()).job, null, 'nothing left');
});

test('a job with no answer for 15 minutes goes back to the queue, and the first computer loses it', async () => {
  clearQueue();
  await openShop('STALE');
  const { job_id } = await upload('STALE');
  const first = await claim();
  s.sql('UPDATE jobs SET locked_at = locked_at - 14 * 60000 WHERE id = ?', job_id);
  assert.equal((await claim()).job, null, 'still held at 14 minutes');
  s.sql('UPDATE jobs SET locked_at = locked_at - 2 * 60000 WHERE id = ?', job_id);
  const second = await claim();
  assert.equal(second.job.id, job_id); assert.equal(second.job.attempt, 2); assert.notEqual(second.job.lock, first.job.lock);
  assert.equal((await s.render('POST', `/render/output/${job_id}?kind=caption`, bytes('late'), first.job.lock)).status, 409);
  assert.equal((await done(first, { ok: false })).status, 409);
  s.sql('UPDATE jobs SET locked_at = 0, attempts = 3 WHERE id = ?', job_id);
  assert.equal((await claim()).job, null);
  assert.equal(s.sql('SELECT status FROM jobs WHERE id = ?', job_id)[0].status, 'failed', 'quiet on the third try');
});

test('progress: each step shows on My content, only forward, and only from the computer that holds the job', async () => {
  clearQueue();
  await openShop('STEPS');
  const { job_id, photo_id } = await upload('STEPS');
  const seen = async () => { const j = (await s.call('STEPS', 'GET', '/stella/content')).data.jobs[0]; return [j.status, j.step]; };
  const tell = (c, step) => s.render('POST', '/render/progress/' + job_id, { step }, c.job.lock);
  assert.deepEqual(await seen(), ['queued', null]);
  const c = await claim();
  assert.deepEqual(await seen(), ['rendering', 'cutout'], 'before the first message');
  for (const step of ['cutout', 'scene', 'reel', 'checking']) { assert.equal((await tell(c, step)).status, 200); assert.deepEqual(await seen(), ['rendering', step]); }
  assert.equal((await tell(c, 'scene')).status, 200); assert.deepEqual(await seen(), ['rendering', 'checking'], 'a late message changes nothing');
  for (const bad of ['ready', '', null, "x' OR 1=1"]) assert.equal((await tell(c, bad)).status, 400);
  assert.equal((await tell({ job: { lock: 'someone-else' } }, 'reel')).status, 409);
  await done(c, { ok: false, error: 'x' });
  assert.deepEqual(await seen(), ['queued', null]);
  const again = await claim(); assert.deepEqual(await seen(), ['rendering', 'cutout'], 'a new try starts from the beginning');
  assert.equal((await tell(c, 'reel')).status, 409, 'the earlier try has lost the job');
  await sendAll(again); await done(again); assert.deepEqual(await seen(), ['done', null]);
  await s.call('STEPS', 'DELETE', '/stella/photos/' + photo_id);
  assert.equal((await tell(again, 'reel')).status, 404);
});

test('studio: offline after 2 minutes without a word from the Mac, back with its next question', async () => {
  clearQueue();
  await openShop('STUDIO');
  const online = async () => (await s.call('STUDIO', 'GET', '/stella/content')).data.studio_online;
  const soon = async (want) => { for (let i = 0; i < 40 && await online() !== want; i++) await new Promise((r) => setTimeout(r, 50)); assert.equal(await online(), want); };
  s.sql('UPDATE heartbeat SET seen_at = 0'); await claim(); await soon(true);
  s.sql('UPDATE heartbeat SET seen_at = ?', Date.now() - 115000); assert.equal(await online(), true);
  s.sql('UPDATE heartbeat SET seen_at = ?', Date.now() - 125000); assert.equal(await online(), false);
  await s.call(null, 'POST', '/render/claim', {}, { Authorization: 'Bearer wrong' }); assert.equal(await online(), false, 'only the real Mac counts');
  await claim(); await soon(true);
  const at = Date.now() - 10000; s.sql('UPDATE heartbeat SET seen_at = ?', at); await claim(); await new Promise((r) => setTimeout(r, 300));
  assert.equal(s.sql('SELECT seen_at FROM heartbeat')[0].seen_at, at, 'written twice a minute at most');
});

test('a failed job tells the shop why, in plain words', async () => {
  await openShop('WHY'); const { job_id } = await upload('WHY');
  for (const [error, want] of [['No clear product was found in the photo', /one clear product/], ['The product check did not pass: reel', /exactly as in your photo/], ['The photo is damaged and cannot be opened', /could not be opened/], ['The server refused a step (500)', /on our side/], [null, /on our side/]]) {
    s.sql("UPDATE jobs SET status = 'failed', error = ? WHERE id = ?", error, job_id);
    assert.match((await s.call('WHY', 'GET', '/stella/content')).data.jobs[0].reason, want);
  }
});

test('three failed tries make the job failed', async () => {
  clearQueue();
  await openShop('FAIL3');
  const { job_id } = await upload('FAIL3');
  for (const [n, want] of [[1, 'queued'], [2, 'queued'], [3, 'failed']]) {
    const c = await claim();
    assert.equal(c.job.id, job_id); assert.equal(c.job.attempt, n);
    const r = await done(c, { ok: false, error: 'the outline was not found' });
    assert.equal(r.data.status, want);
  }
  assert.equal((await claim()).job, null);
  const seen = (await s.call('FAIL3', 'GET', '/stella/content')).data.jobs[0];
  assert.equal(seen.status, 'failed'); assert.ok(!('error' in seen), 'the technical reason is not shown to the shop');
});

test('finished content: complete, checked, and only for its owner', async () => {
  clearQueue();
  const { id } = await openShop('OWNER'); await openShop('OTHER');
  const { job_id, photo_id } = await upload('OWNER');
  const c = await claim();
  assert.equal((await done(c)).status, 400, 'nothing was sent yet');
  for (const [kind, b, want] of [['reel', jpg(), 415], ['post_4x5', png(), 415], ['caption', new Uint8Array([0xFF, 0xFE, 0]), 415], ['verify', bytes('{oops'), 415], ['poster', jpg(), 400], ['toString', jpg(), 400], ['caption', bytes('x'.repeat(11000)), 413]])
    assert.equal((await s.render('POST', `/render/output/${job_id}?kind=${kind}`, b, c.job.lock)).status, want, kind);
  assert.equal((await s.render('POST', `/render/output/${job_id}?kind=caption`, bytes('x'), 'wrong-lock')).status, 409);
  await sendAll(c);
  const before = s.files().filter((k) => k.startsWith('o/')).length;
  await sendAll(c);
  assert.equal(s.files().filter((k) => k.startsWith('o/')).length, before, 'sending again replaces the files');

  const early = (await s.call('OWNER', 'GET', '/stella/content')).data.jobs[0];
  assert.equal(early.status, 'rendering'); assert.deepEqual(early.outputs, {});
  assert.equal((await s.call('OWNER', 'GET', '/stella/file/' + s.sql('SELECT id FROM outputs WHERE job_id = ?', job_id)[0].id)).status, 404, 'not before it is done');

  assert.equal((await done(c)).data.status, 'done');
  assert.equal((await done(c)).status, 409, 'cannot be finished twice');
  const ready = (await s.call('OWNER', 'GET', '/stella/content')).data.jobs[0];
  assert.deepEqual(Object.keys(ready.outputs).sort(), ['caption', 'post_4x5', 'reel', 'status_9x16']);
  const reel = await s.call('OWNER', 'GET', ready.outputs.reel.url);
  assert.equal(reel.status, 200); assert.deepEqual(reel.bytes, box('isom')); assert.equal(reel.headers.get('Content-Type'), 'video/mp4'); assert.equal(reel.headers.get('X-Content-Type-Options'), 'nosniff');

  for (const o of Object.values(ready.outputs)) {
    assert.equal((await s.call('OTHER', 'GET', o.url)).status, 404);
    assert.equal((await s.call('NOSHOP', 'GET', o.url)).status, 404);
    assert.equal((await s.call(null, 'GET', o.url)).status, 401);
  }
  assert.equal((await s.call('OTHER', 'DELETE', '/stella/photos/' + photo_id)).status, 404);
  assert.deepEqual((await s.call('OTHER', 'GET', '/stella/content')).data.jobs, []);
  assert.equal((await s.call('OWNER', 'GET', ready.outputs.reel.url)).status, 200, 'still there');

  const trail = s.sql('SELECT type, detail FROM events WHERE shop_id = ?', id);
  const mail = trail.find((e) => e.type === 'email_not_sent');
  assert.match(mail.detail, /Your content is ready/); assert.match(mail.detail, /stella\/app\/content\.html/);
  assert.ok(!trail.some((e) => /@|98370/.test(e.detail)), 'no address or number in the audit trail');
});

test('content that failed the product check never reaches the shop', async () => {
  clearQueue();
  await openShop('CHECK');
  const { job_id } = await upload('CHECK');
  for (const [verify, want] of [[{ result: 'FAIL' }, 'queued'], [undefined, 'queued'], [{ result: 'FAIL' }, 'failed']]) {
    const c = await claim(); await sendAll(c);
    assert.equal((await done(c, { ok: true, verify })).data.status, want);
  }
  assert.equal((await s.call('CHECK', 'GET', '/stella/file/' + s.sql('SELECT id FROM outputs WHERE job_id = ?', job_id)[0].id)).status, 404);
});

test('delete removes the photo, its content and every file', async () => {
  clearQueue();
  await openShop('DELETE');
  const old = s.files();
  const { photo_id, job_id } = await upload('DELETE');
  const c = await claim(); await sendAll(c); await done(c);
  assert.equal(s.files().length, old.length + 6, 'photo, four outputs and the check report');
  assert.equal((await s.call('DELETE', 'DELETE', '/stella/photos/' + photo_id)).status, 200);
  assert.deepEqual(s.files().sort(), old.sort());
  for (const [table, col, v] of [['photos', 'id', photo_id], ['jobs', 'id', job_id], ['outputs', 'job_id', job_id]]) assert.equal(s.sql(`SELECT COUNT(*) AS n FROM ${table} WHERE ${col} = ?`, v)[0].n, 0, table);
  assert.equal((await s.call('DELETE', 'DELETE', '/stella/photos/' + photo_id)).status, 404);
  /* Deleted while the Mac is still working on it */
  const again = await upload('DELETE'); const busy = await claim();
  assert.equal((await s.call('DELETE', 'DELETE', '/stella/photos/' + again.photo_id)).status, 200);
  assert.equal((await s.render('POST', `/render/output/${again.job_id}?kind=reel`, box('isom'), busy.job.lock)).status, 404);
  assert.deepEqual(s.files().sort(), old.sort());
});

test('email: sent once per job with safe text, and a failure is only noted', async () => {
  const env = { RESEND_API_KEY: 'pretend', MAIL_FROM: 'Stella <stella@mail.gsevnservices.in>', SITE_URL: 'https://site.example' };
  const who = { name: 'A <b>shop</b>', email: 'delivered@resend.dev' }, what = { product_name: 'Mug & "cup"' };
  let sent;
  const ok = async (url, o) => { sent = { url, ...o, body: JSON.parse(o.body) }; return new Response('{}'); };
  assert.deepEqual(await sendReady(env, who, what, 'job1', ok), ['email_sent', 'Your content is ready']);
  assert.equal(sent.headers['Idempotency-Key'], 'stella-ready-job1'); assert.deepEqual(sent.body.to, ['delivered@resend.dev']);
  assert.match(sent.body.html, /A &lt;b&gt;shop&lt;\/b&gt;/); assert.match(sent.body.html, /https:\/\/site\.example\/stella\/app\/content\.html/);
  assert.equal((await sendReady(env, who, what, 'j', async () => new Response('', { status: 500 })))[0], 'email_failed');
  assert.equal((await sendReady(env, who, what, 'j', async () => { throw new TypeError('x'); }))[0], 'email_failed');
  assert.equal((await sendReady(env, { ...who, email: '' }, what, 'j', ok))[0], 'email_not_sent');
});

test('file kinds and sizes are read correctly', () => {
  assert.deepEqual([png(), jpg(), webp(), box('heic'), box('mif1'), box('isom'), bytes('hello there, general')].map(kindOf), ['png', 'jpg', 'webp', 'heic', 'heic', 'mp4', null]);
  assert.deepEqual(sizeOf(jpg(4000, 3000), 'jpg'), [4000, 3000]); assert.deepEqual(sizeOf(webp(12000, 9000), 'webp'), [12000, 9000]);
  assert.equal(sizeOf(jpg().subarray(0, 12), 'jpg'), null);
});

test('the log holds no tokens, numbers or addresses', () => {
  assert.ok(!/98370|resend\.dev|test-session-|Sharma/.test(s.log()) && !s.log().includes(s.renderToken + '"'), 'something private is in the log');
});
