// ═══════════════════════════════════════════════════════════════
// STELLA WORKER: shops, photos, jobs and finished content.
//
//   /stella/...  for the shop pages. Needs a G7 session.
//   /render/...  for the Mac that makes the content. Needs RENDER_TOKEN.
//
// Rules kept everywhere in this file:
//   - every shop query names the shop of the signed-in member
//   - someone else's file or photo answers "not found", like one that does not exist
//   - file keys are random; nothing about the shop is in them
//   - logs hold no names, numbers, addresses or tokens
// ═══════════════════════════════════════════════════════════════
import { Problem, OUTPUTS, TYPES, checkOutput, checkProduct, checkShop, kindOf, readBody, sizeOf } from './checks.js';
import { sendReady } from './email.js';
import { storage } from './storage.js';

/* ── Limits: change them here ── */
const UPLOADS_PER_DAY = 5;              // per shop, per day in India
const PHOTO_MAX = 15 * 1024 * 1024;
const LOGO_MAX = 2 * 1024 * 1024;
const PIXELS_MAX = 110e6;               // a small file can unpack to a huge picture
const LOCK_MS = 15 * 60 * 1000;         // a job held longer than this goes back to the queue
const TRIES_MAX = 3;
const CONTENT_SHOWN = 60;               // newest jobs on My content
const STEPS = ['cutout', 'scene', 'reel', 'checking'];   // what the Mac reports while it works, in this order
const STUDIO_QUIET_MS = 2 * 60 * 1000;  // not heard from the Mac for this long: My content says the studio is busy
const HEARTBEAT_MS = 30 * 1000;         // write the heartbeat this often at most, to keep database writes low
const ORIGINS = ['https://gsevnservices.github.io', 'http://localhost:8080'];

/* ── Small helpers ── */
const id = () => crypto.randomUUID();
const json = (data, status = 200) => Response.json(data, { status, headers: { 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff' } });
const notFound = () => new Problem(404, 'not_found', 'We could not find that.');
const IST = 5.5 * 3600e3, DAY = 86400e3;
const startOfToday = (now) => Math.floor((now + IST) / DAY) * DAY - IST;
const event = (env, shopId, type, detail = '') =>
  env.DB.prepare('INSERT INTO events (id, shop_id, type, detail, created_at) VALUES (?,?,?,?,?)').bind(id(), shopId, type, String(detail).slice(0, 1000), Date.now());

async function readJson(request, max = 16 * 1024) {
  try {
    return JSON.parse(new TextDecoder().decode(await readBody(request, max, 'That is too much text.')) || '{}');
  } catch (e) {
    if (e instanceof Problem) throw e;
    throw new Problem(400, 'invalid', 'The request could not be read.');
  }
}

function file(object, name) {
  return new Response(object.body, { headers: {
    'Content-Type': object.contentType, 'Content-Length': String(object.size), 'Content-Disposition': `attachment; filename="${name}"`,
    'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'
  } });
}

/* Deletes files. A file that will not go is written down by its random key, so it can be removed later. */
async function dropFiles(env, shopId, keys) {
  const store = storage(env), results = await Promise.allSettled(keys.map((k) => store.delete(k)));
  const left = keys.filter((_, i) => results[i].status === 'rejected');
  if (left.length) await event(env, shopId, 'file_cleanup_needed', left.join(' ')).run();
}

/* ═══════════════ WHO IS ASKING ═══════════════ */

/* Asks the existing G7 worker whether the session is valid. Stella never sees or stores login data. */
async function member(request, env) {
  const auth = request.headers.get('Authorization') || '';
  if (!/^Bearer [\w.~+/=-]{8,512}$/.test(auth)) throw new Problem(401, 'signed_out', 'Please sign in.');
  let reply, who;
  try {
    reply = await env.G7.fetch('https://g7/auth/validate', { headers: { Authorization: auth } });
    who = reply.ok ? await reply.json() : null;
  } catch { reply = null; }
  if (reply && (reply.status === 401 || reply.status === 403)) throw new Problem(401, 'signed_out', 'Please sign in again.');
  /* Any other trouble is ours, not the member's: do not sign them out */
  if (!who) throw new Problem(503, 'try_again', 'We could not check your sign-in just now. Please try again in a minute.');
  if (who.valid !== true || typeof who.firmCode !== 'string' || !who.firmCode) throw new Problem(401, 'signed_out', 'Please sign in again.');
  const slow = new Problem(429, 'slow_down', 'Too many requests. Please wait a minute.');
  if (!(await env.RATE_ALL.limit({ key: who.firmCode })).success) throw slow;
  if (request.method !== 'GET' && !(await env.RATE_CHANGE.limit({ key: who.firmCode })).success) throw slow;
  return { firmCode: who.firmCode, firmName: String(who.firmName || '') };
}

const shopOf = (env, user) => env.DB.prepare('SELECT * FROM shops WHERE owner_user_id = ?').bind(user.firmCode).first();

async function needShop(env, user) {
  const shop = await shopOf(env, user);
  if (!shop) throw new Problem(409, 'no_shop', 'Please set up your shop first.');
  return shop;
}

/* What the shop's own pages may see */
function publicShop(s) {
  if (!s) return null;
  const { id, name, category, area, city, address, phone, whatsapp, email, language, handle, accent, accent2 } = s;
  return { id, name, category, area, city, address, phone, whatsapp, email, language, handle, accent, accent2, has_logo: !!s.logo_key };
}

/* Counts uploads from the audit trail, so deleting a photo does not give the turn back */
async function uploadsLeft(env, shop) {
  const used = await env.DB.prepare("SELECT COUNT(*) AS n FROM events WHERE shop_id = ? AND type = 'photo_uploaded' AND created_at >= ?").bind(shop.id, startOfToday(Date.now())).first('n');
  return Math.max(0, UPLOADS_PER_DAY - used);
}

/* ═══════════════ SHOP ROUTES ═══════════════ */

async function getMe(request, env, user) {
  const shop = await shopOf(env, user);
  return json({ user, shop: publicShop(shop), uploads_left_today: shop ? await uploadsLeft(env, shop) : UPLOADS_PER_DAY });
}

async function saveShop(request, env, user) {
  const s = checkShop(await readJson(request)), now = Date.now(), cols = Object.keys(s);
  await env.DB.prepare(
    `INSERT INTO shops (id, owner_user_id, created_at, updated_at, ${cols.join(', ')}) VALUES (?,?,?,?,${cols.map(() => '?').join(',')})
     ON CONFLICT(owner_user_id) DO UPDATE SET updated_at = excluded.updated_at, ${cols.map((c) => `${c} = excluded.${c}`).join(', ')}`
  ).bind(id(), user.firmCode, now, now, ...Object.values(s)).run();
  const shop = await shopOf(env, user);
  await event(env, shop.id, shop.created_at === now ? 'shop_created' : 'shop_updated').run();
  return json({ shop: publicShop(shop) });
}

async function saveLogo(request, env, user) {
  const shop = await needShop(env, user);
  const b = await readBody(request, LOGO_MAX, 'The logo is over 2 MB. Please choose a smaller file.');
  const size = kindOf(b) === 'png' && sizeOf(b, 'png');
  if (!size || !size[0] || !size[1]) throw new Problem(415, 'wrong_type', 'The logo must be a PNG file.', 'logo');
  if (size[0] * size[1] > 40e6) throw new Problem(413, 'too_big', 'The logo has too many pixels. Please choose a smaller one.', 'logo');
  const key = 'l/' + id();
  await storage(env).put(key, b, TYPES.png);
  try {
    await env.DB.batch([
      env.DB.prepare('UPDATE shops SET logo_key = ?, updated_at = ? WHERE id = ?').bind(key, Date.now(), shop.id),
      event(env, shop.id, 'logo_saved')
    ]);
  } catch (e) { await dropFiles(env, shop.id, [key]); throw e; }
  if (shop.logo_key) await dropFiles(env, shop.id, [shop.logo_key]);
  return json({ ok: true });
}

async function addPhoto(request, env, user) {
  const shop = await needShop(env, user);
  const big = 'The photo is over 15 MB. Please choose a smaller one.';
  const type = request.headers.get('Content-Type') || '';
  if (!type.startsWith('multipart/form-data')) throw new Problem(415, 'wrong_type', 'Please send the photo with the form.');
  const body = await readBody(request, PHOTO_MAX + 64 * 1024, big);           // a little extra for the words
  let form;
  try { form = await new Response(body, { headers: { 'Content-Type': type } }).formData(); } catch { throw new Problem(400, 'invalid', 'The request could not be read.'); }

  const photo = form.get('photo');
  if (!photo || typeof photo === 'string' || !photo.size) throw new Problem(400, 'invalid', 'Please choose a photo.', 'photo');
  if (photo.size > PHOTO_MAX) throw new Problem(413, 'too_big', big, 'photo');
  const b = new Uint8Array(await photo.arrayBuffer()), kind = kindOf(b);
  if (kind === 'heic') throw new Problem(415, 'heic', 'This photo is in the HEIC format. On iPhone: Settings, Camera, Formats, Most Compatible. Then take the photo again.', 'photo');
  if (!['jpg', 'png', 'webp'].includes(kind)) throw new Problem(415, 'wrong_type', 'The photo must be a JPG, PNG or WEBP file.', 'photo');
  const size = sizeOf(b, kind);
  if (!size || !size[0] || !size[1]) throw new Problem(415, 'wrong_type', 'This photo looks damaged. Please try another one.', 'photo');
  if (size[0] * size[1] > PIXELS_MAX) throw new Problem(413, 'too_big', 'This photo has too many pixels. Please choose a smaller one.', 'photo');
  const p = checkProduct(form);

  /* Take one of today's turns in a single step, so two uploads at once cannot share the last one */
  const now = Date.now(), turn = id();
  const took = await env.DB.prepare(
    `INSERT INTO events (id, shop_id, type, detail, created_at) SELECT ?1, ?2, 'photo_uploaded', '', ?3
     WHERE (SELECT COUNT(*) FROM events WHERE shop_id = ?2 AND type = 'photo_uploaded' AND created_at >= ?4) < ?5`
  ).bind(turn, shop.id, now, startOfToday(now), UPLOADS_PER_DAY).run();
  if (!took.meta.changes) throw new Problem(429, 'daily_limit', `You have used today's ${UPLOADS_PER_DAY} uploads. Please come back tomorrow.`);

  const photoId = id(), jobId = id(), key = 'p/' + id();
  try {
    await storage(env).put(key, b, TYPES[kind]);
    await env.DB.batch([
      env.DB.prepare('INSERT INTO photos (id, shop_id, r2_key, original_name, product_name, price, mrp, offer, width, height, bytes, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)')
        .bind(photoId, shop.id, key, String(photo.name || '').replace(/\p{Cc}/gu, '').slice(0, 120), p.product_name, p.price, p.mrp, p.offer, size[0], size[1], b.length, now),
      env.DB.prepare("INSERT INTO jobs (id, shop_id, photo_id, kind, status, created_at, updated_at) VALUES (?,?,?,'cinematic','queued',?,?)").bind(jobId, shop.id, photoId, now, now),
      env.DB.prepare('UPDATE events SET detail = ? WHERE id = ?').bind('job ' + jobId, turn)
    ]);
  } catch (e) {
    await dropFiles(env, shop.id, [key]);
    await env.DB.prepare('DELETE FROM events WHERE id = ?').bind(turn).run();   // our fault: give the turn back
    throw e;
  }
  return json({ photo_id: photoId, job_id: jobId, status: 'queued', uploads_left_today: await uploadsLeft(env, shop) }, 201);
}

/* Why a photo failed, in words for the shop. The Mac's own notes are for us. */
function reasonFor(error) {
  const e = String(error || '');
  if (/no clear product/i.test(e)) return 'Stella could not find one clear product in this photo. Try a brighter photo with the whole product in view.';
  if (/product check/i.test(e)) return 'The product did not come out exactly as in your photo, so Stella did not use it. Try a sharper photo on a plain background.';
  if (/damaged|not a JPG/i.test(e)) return 'This photo could not be opened. Please try another one.';
  return 'Something went wrong on our side, not with your photo. Please send it again.';
}

async function getContent(request, env, user) {
  const shop = await needShop(env, user), now = Date.now();
  const [jobs, outputs, heart] = await env.DB.batch([
    env.DB.prepare(`SELECT j.id, j.status, j.step, j.error, j.created_at, j.updated_at, p.id AS photo_id, p.product_name, p.price, p.mrp, p.offer
                    FROM jobs j JOIN photos p ON p.id = j.photo_id WHERE j.shop_id = ? ORDER BY j.created_at DESC, j.rowid DESC LIMIT ?`).bind(shop.id, CONTENT_SHOWN),
    env.DB.prepare(`SELECT o.id, o.job_id, o.kind, o.bytes FROM outputs o JOIN jobs j ON j.id = o.job_id
                    WHERE o.shop_id = ? AND j.status = 'done' AND o.kind != 'verify'`).bind(shop.id),
    env.DB.prepare('SELECT seen_at FROM heartbeat WHERE id = 1')
  ]);
  const files = {};
  for (const o of outputs.results) (files[o.job_id] ??= {})[o.kind] = { url: '/stella/file/' + o.id, bytes: o.bytes };
  return json({
    shop: publicShop(shop), uploads_left_today: await uploadsLeft(env, shop), now,      // now: the phone's own clock may be wrong
    studio_online: now - (heart.results[0]?.seen_at || 0) <= STUDIO_QUIET_MS,
    jobs: jobs.results.map(({ step, error, ...j }) => ({ ...j, step: j.status === 'rendering' ? step || STEPS[0] : null, reason: j.status === 'failed' ? reasonFor(error) : null, outputs: files[j.id] || {} }))
  });
}

async function getFile(request, env, user, fileId) {
  const o = await env.DB.prepare(
    "SELECT o.kind, o.r2_key FROM outputs o JOIN shops s ON s.id = o.shop_id JOIN jobs j ON j.id = o.job_id WHERE o.id = ? AND s.owner_user_id = ? AND j.status = 'done'"
  ).bind(fileId, user.firmCode).first();
  const object = o && await storage(env).get(o.r2_key);
  if (!object) throw notFound();
  return file(object, OUTPUTS[o.kind].name);
}

async function deletePhoto(request, env, user, photoId) {
  const shop = await needShop(env, user);
  const photo = await env.DB.prepare('SELECT r2_key FROM photos WHERE id = ? AND shop_id = ?').bind(photoId, shop.id).first();
  if (!photo) throw notFound();
  const ofPhoto = 'job_id IN (SELECT id FROM jobs WHERE photo_id = ?)';
  const known = (await env.DB.prepare(`SELECT r2_key FROM outputs WHERE ${ofPhoto}`).bind(photoId).all()).results.map((o) => o.r2_key).concat(photo.r2_key);
  /* Files first: if this fails the rows are still there, and the member can press delete again */
  const store = storage(env);
  await Promise.all(known.map((k) => store.delete(k)));
  const [gone] = await env.DB.batch([
    env.DB.prepare(`DELETE FROM outputs WHERE ${ofPhoto} RETURNING r2_key`).bind(photoId),
    env.DB.prepare('DELETE FROM jobs WHERE photo_id = ?').bind(photoId),
    env.DB.prepare('DELETE FROM photos WHERE id = ?').bind(photoId),
    event(env, shop.id, 'photo_deleted', 'photo ' + photoId)
  ]);
  /* A file that arrived in between */
  await dropFiles(env, shop.id, gone.results.map((o) => o.r2_key).filter((k) => !known.includes(k)));
  return json({ ok: true });
}

/* ═══════════════ RENDER ROUTES (the Mac) ═══════════════ */

async function needRenderToken(request, env) {
  if (!env.RENDER_TOKEN) throw new Problem(503, 'not_set_up', 'RENDER_TOKEN is not set on this worker.');
  const hash = (s) => crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  const [a, b] = await Promise.all([hash(request.headers.get('Authorization') || ''), hash('Bearer ' + env.RENDER_TOKEN)]);
  if (!crypto.subtle.timingSafeEqual(a, b)) throw new Problem(401, 'signed_out', 'Wrong render token.');
}

/* Remembers that the Mac is there. Runs after the answer has gone out, so it never slows the Mac down. */
async function heartbeat(env) {
  const now = Date.now();
  try { await env.DB.prepare('UPDATE heartbeat SET seen_at = ?1 WHERE id = 1 AND seen_at < ?2').bind(now, now - HEARTBEAT_MS).run(); } catch (e) { console.error('heartbeat:', e.name); }
}

async function claim(request, env) {
  const body = await readJson(request), now = Date.now();
  const worker = String(body?.worker || 'mac').replace(/[^\w-]/g, '').slice(0, 40) || 'mac';
  /* Jobs whose computer went quiet: back to the queue, or failed after the last try */
  const stale = await env.DB.prepare(
    `UPDATE jobs SET status = CASE WHEN attempts >= ?1 THEN 'failed' ELSE 'queued' END, error = 'No answer for 15 minutes', locked_by = NULL, locked_at = NULL, updated_at = ?2
     WHERE status = 'rendering' AND locked_at < ?3 RETURNING id, shop_id, status`
  ).bind(TRIES_MAX, now, now - LOCK_MS).all();
  if (stale.results.length) await env.DB.batch(stale.results.map((j) => event(env, j.shop_id, j.status === 'failed' ? 'job_failed' : 'job_requeued', `job ${j.id}: no answer for 15 minutes`)));

  /* One statement finds and takes the job, so two computers can never get the same one */
  const lock = worker + ':' + id();
  const job = await env.DB.prepare(
    `UPDATE jobs SET status = 'rendering', step = NULL, attempts = attempts + 1, locked_by = ?1, locked_at = ?2, updated_at = ?2
     WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY created_at, rowid LIMIT 1) AND status = 'queued' RETURNING *`
  ).bind(lock, now).first();
  if (!job) return json({ job: null });

  const [photos, shops] = await env.DB.batch([
    env.DB.prepare('SELECT * FROM photos WHERE id = ?').bind(job.photo_id),
    env.DB.prepare('SELECT * FROM shops WHERE id = ?').bind(job.shop_id),
    event(env, job.shop_id, 'job_claimed', `job ${job.id}, try ${job.attempts}`)
  ]);
  const p = photos.results[0], s = shops.results[0];
  if (!p || !s) return json({ job: null });                                    // deleted in this very moment
  const { email, ...shop } = publicShop(s);                                    // the engine has no use for the email address
  return json({
    job: { id: job.id, kind: job.kind, attempt: job.attempts, lock },
    photo: { id: p.id, url: '/render/photo/' + p.id, product_name: p.product_name, price: p.price, mrp: p.mrp, offer: p.offer, width: p.width, height: p.height, bytes: p.bytes },
    shop: { ...shop, logo_url: s.logo_key ? '/render/logo/' + s.id : null }
  });
}

async function renderFile(env, row, key, name) {
  const object = row && row[key] && await storage(env).get(row[key]);
  if (!object) throw notFound();
  return file(object, name);
}
const renderPhoto = async (request, env, _, photoId) => renderFile(env, await env.DB.prepare('SELECT r2_key FROM photos WHERE id = ?').bind(photoId).first(), 'r2_key', 'photo');
const renderLogo = async (request, env, _, shopId) => renderFile(env, await env.DB.prepare('SELECT logo_key FROM shops WHERE id = ?').bind(shopId).first(), 'logo_key', 'logo.png');

/* The job, if this computer still holds it */
async function heldJob(request, env, jobId) {
  const job = await env.DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(jobId).first();
  if (!job) throw notFound();
  if (job.status !== 'rendering' || job.locked_by !== request.headers.get('X-Job-Lock')) throw new Problem(409, 'lock_lost', 'This job is no longer yours.');
  return job;
}

/* What the Mac is doing now. Steps only go forward, so a late message cannot turn the list back. */
async function saveProgress(request, env, _, jobId) {
  const step = (await readJson(request))?.step, n = STEPS.indexOf(step);
  if (n < 0) throw new Problem(400, 'invalid', 'step must be one of: ' + STEPS.join(', '));
  const saved = await env.DB.prepare(
    `UPDATE jobs SET step = ?1, updated_at = ?2 WHERE id = ?3 AND status = 'rendering' AND locked_by = ?4 AND (step IS NULL OR step IN (${STEPS.slice(0, n + 1).map((s) => `'${s}'`).join(',')}))`
  ).bind(step, Date.now(), jobId, request.headers.get('X-Job-Lock') || '').run();
  if (!saved.meta.changes) await heldJob(request, env, jobId);                 // gone or taken over: says so. Only late: fine
  return json({ ok: true });
}

/* Stores one output. Sending the same kind again replaces the earlier file. */
async function storeOutput(env, job, kind, b) {
  checkOutput(kind, b);
  const key = 'o/' + id();
  const old = await env.DB.prepare('SELECT r2_key FROM outputs WHERE job_id = ? AND kind = ?').bind(job.id, kind).first();
  await storage(env).put(key, b, TYPES[OUTPUTS[kind].type]);
  let saved;
  try {
    /* Only if the job is still there and still ours */
    saved = await env.DB.prepare(
      `INSERT INTO outputs (id, job_id, shop_id, kind, r2_key, bytes, created_at)
       SELECT ?1, id, shop_id, ?2, ?3, ?4, ?5 FROM jobs WHERE id = ?6 AND status = 'rendering' AND locked_by = ?7
       ON CONFLICT(job_id, kind) DO UPDATE SET id = excluded.id, r2_key = excluded.r2_key, bytes = excluded.bytes, created_at = excluded.created_at`
    ).bind(id(), kind, key, b.length, Date.now(), job.id, job.locked_by).run();
  } catch (e) { await dropFiles(env, job.shop_id, [key]); throw e; }
  if (!saved.meta.changes) { await dropFiles(env, job.shop_id, [key]); throw new Problem(409, 'lock_lost', 'This job is no longer yours.'); }
  if (old) await dropFiles(env, job.shop_id, [old.r2_key]);
}

async function saveOutput(request, env, _, jobId) {
  const kind = new URL(request.url).searchParams.get('kind');
  if (!Object.hasOwn(OUTPUTS, kind)) throw new Problem(400, 'invalid', 'kind must be one of: ' + Object.keys(OUTPUTS).join(', '));
  const job = await heldJob(request, env, jobId);
  await storeOutput(env, job, kind, await readBody(request, OUTPUTS[kind].max, `${kind} is too big.`));
  return json({ ok: true }, 201);
}

async function finish(request, env, _, jobId) {
  const body = await readJson(request, 256 * 1024), job = await heldJob(request, env, jobId);
  if (typeof body?.ok !== 'boolean') throw new Problem(400, 'invalid', 'Send ok: true or false.');
  if (body.verify) await storeOutput(env, job, 'verify', new TextEncoder().encode(JSON.stringify(body.verify)));

  let error = body.ok ? null : String(body.error || 'No reason given').slice(0, 500);
  if (body.ok) {
    const have = (await env.DB.prepare('SELECT kind FROM outputs WHERE job_id = ?').bind(jobId).all()).results.map((o) => o.kind);
    const lacking = ['reel', 'post_4x5', 'status_9x16', 'caption'].filter((k) => !have.includes(k));
    if (lacking.length) throw new Problem(400, 'incomplete', 'Still missing: ' + lacking.join(', '));
    /* Stella's promise is that the product is never changed. Content that failed that check must not reach the shop. */
    if (body.verify?.result !== 'PASS') error = 'The product check did not pass';
  }
  const status = !error ? 'done' : job.attempts >= TRIES_MAX ? 'failed' : 'queued';
  const saved = await env.DB.prepare(
    "UPDATE jobs SET status = ?, error = ?, locked_by = NULL, locked_at = NULL, updated_at = ? WHERE id = ? AND status = 'rendering' AND locked_by = ?"
  ).bind(status, error, Date.now(), jobId, job.locked_by).run();
  if (!saved.meta.changes) throw new Problem(409, 'lock_lost', 'This job is no longer yours.');
  await event(env, job.shop_id, { done: 'job_done', failed: 'job_failed', queued: 'job_requeued' }[status], `job ${jobId}, try ${job.attempts}${error ? ': ' + error : ''}`).run();

  if (status === 'done') {
    /* The job is finished whatever happens to the email */
    try {
      const shop = await env.DB.prepare('SELECT name, email FROM shops WHERE id = ?').bind(job.shop_id).first();
      const photo = await env.DB.prepare('SELECT product_name FROM photos WHERE id = ?').bind(job.photo_id).first();
      if (shop && photo) await event(env, job.shop_id, ...await sendReady(env, shop, photo, jobId)).run();
    } catch (e) { console.error('ready email:', e.name); }
  }
  return json({ status, attempts: job.attempts });
}

/* ═══════════════ ADDRESSES ═══════════════ */

const UUID = '([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})';
const ROUTES = [
  ['GET', '/stella/me', getMe],
  ['POST', '/stella/shop', saveShop],
  ['POST', '/stella/logo', saveLogo],
  ['POST', '/stella/photos', addPhoto],
  ['GET', '/stella/content', getContent],
  ['GET', '/stella/file/' + UUID, getFile],
  ['DELETE', '/stella/photos/' + UUID, deletePhoto],
  ['POST', '/render/claim', claim],
  ['GET', '/render/photo/' + UUID, renderPhoto],
  ['GET', '/render/logo/' + UUID, renderLogo],
  ['POST', '/render/progress/' + UUID, saveProgress],
  ['POST', '/render/output/' + UUID, saveOutput],
  ['POST', '/render/done/' + UUID, finish]
].map(([method, path, run]) => ({ method, path: new RegExp('^' + path + '$'), run }));

async function answer(request, env, ctx) {
  const { pathname } = new URL(request.url);
  /* Who is asking comes first, so a stranger learns nothing about which addresses exist */
  let user = null;
  if (pathname.startsWith('/stella/')) user = await member(request, env);
  else if (pathname.startsWith('/render/')) { await needRenderToken(request, env); ctx.waitUntil(heartbeat(env)); }
  else throw notFound();
  const found = ROUTES.filter((r) => r.path.test(pathname));
  const route = found.find((r) => r.method === request.method);
  if (!route) throw found.length ? new Problem(405, 'wrong_method', 'That does not work here.') : notFound();
  return route.run(request, env, user, pathname.match(route.path)[1]);
}

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get('Origin'), known = ORIGINS.includes(origin);
    let response;
    if (request.method === 'OPTIONS') response = new Response(null, { status: known ? 204 : 403 });
    else {
      try { response = await answer(request, env, ctx); } catch (e) {
        if (e instanceof Problem) response = json({ error: e.code, message: e.message, field: e.field }, e.status);
        else {
          /* The first folder of the address only: ids and messages can say too much */
          console.error('error on', request.method, new URL(request.url).pathname.split('/').slice(0, 3).join('/'), e?.name);
          response = json({ error: 'server', message: 'Something went wrong on our side. Please try again.' }, 500);
        }
      }
    }
    response.headers.set('Vary', 'Origin');
    if (known) {
      response.headers.set('Access-Control-Allow-Origin', origin);
      response.headers.set('Access-Control-Allow-Methods', 'GET, POST, DELETE, OPTIONS');
      response.headers.set('Access-Control-Allow-Headers', 'Authorization, Content-Type');
      response.headers.set('Access-Control-Max-Age', '3600');
    }
    return response;
  }
};
