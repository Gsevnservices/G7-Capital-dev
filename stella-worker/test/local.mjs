// Starts Stella's worker on this computer with an empty database and file store, and helps the tests talk to it.
import { spawn, execFileSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath } from 'node:url';
import zlib from 'node:zlib';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.join(HERE, '..');
const WRANGLER = path.join(ROOT, '..', 'node_modules', 'wrangler', 'bin', 'wrangler.js');

/* The local Cloudflare runtime now and then fails to start for no lasting reason, so it gets a second chance */
export async function start(port, options) {
  try { return await startOnce(port, options); } catch (e) { console.error('second try:', e.message.slice(0, 200)); return startOnce(port, options); }
}

/* STELLA_TEST_STORE=r2 runs the tests with the R2 switch made exactly as README.md describes it, in a passing copy of the settings */
const STORE = process.env.STELLA_TEST_STORE || 'kv';
function settings(port) {
  if (STORE === 'kv') return 'wrangler.toml';
  const text = fs.readFileSync(path.join(ROOT, 'wrangler.toml'), 'utf8').replace('STORAGE = "kv"', 'STORAGE = "r2"').replace(/^# (\[\[env\.dev\.r2_buckets|binding = "BUCKET"|bucket_name = )/gm, '$1');
  const name = `wrangler.r2-test-${port}.toml`;
  fs.writeFileSync(path.join(ROOT, name), text);
  return name;
}

/* config: another worker than Stella's own, without a database */
async function startOnce(port, { config } = {}) {
  const store = fs.mkdtempSync(path.join(os.tmpdir(), 'stella-test-'));
  const renderToken = 'test-' + crypto.randomUUID();
  /* The test worker must never see real Cloudflare keys */
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(CLOUDFLARE|CF)_|TOKEN|PASSWORD|API_KEY|SECRET/.test(k)));
  Object.assign(env, { CLOUDFLARE_LOAD_DEV_VARS_FROM_DOT_ENV: 'false', WRANGLER_SEND_METRICS: 'false', CI: '1' });
  const own = config || settings(port);
  if (!config) execFileSync(process.execPath, [WRANGLER, 'd1', 'migrations', 'apply', 'g7-stella-dev', '--local', '--env', 'dev', '--persist-to', store], { cwd: ROOT, env, stdio: 'pipe' });
  const child = spawn(process.execPath, [WRANGLER, 'dev', '-c', own, ...(config ? [] : ['-c', 'test/fake-g7/wrangler.toml']), '--env', 'dev', '--local', '--port', String(port), '--inspector-port', String(port + 1000),
    '--persist-to', store, '--var', 'RENDER_TOKEN:' + renderToken], { cwd: ROOT, env, stdio: ['ignore', 'pipe', 'pipe'] });
  let log = '';
  child.stdout.on('data', (d) => { log += d; });
  child.stderr.on('data', (d) => { log += d; });
  const base = 'http://localhost:' + port;
  const stop = async () => {
    if (child.exitCode === null) { const gone = new Promise((r) => child.once('exit', r)); child.kill('SIGINT'); await Promise.race([gone, new Promise((r) => setTimeout(r, 5000))]); }
    fs.rmSync(store, { recursive: true, force: true });
    if (own.startsWith('wrangler.r2-test-')) fs.rmSync(path.join(ROOT, own), { force: true });
  };
  for (let i = 0; ; i++) {
    const up = child.exitCode === null && /Ready on/.test(log) && await fetch(base + '/').then((r) => r.status === 404, () => false);
    if (up) break;
    if (i > 240 || child.exitCode !== null) { await stop(); throw new Error('the local worker did not start:\n' + log.slice(-1500)); }
    await new Promise((r) => setTimeout(r, 250));
  }

  /* Looks straight into the local database and the local file store */
  const find = (kind, table) => {
    const dir = path.join(store, 'v3', kind);
    for (const f of fs.readdirSync(dir, { recursive: true }).filter((n) => n.endsWith('.sqlite') && !n.includes('metadata'))) {
      const db = new DatabaseSync(path.join(dir, f), { timeout: 5000 });
      if (db.prepare("SELECT 1 FROM sqlite_master WHERE name = ?").get(table)) return db;
      db.close();
    }
    throw new Error('no local ' + table);
  };
  const query = (kind, table, sql, args) => { const db = find(kind, table); try { return /^\s*select/i.test(sql) ? db.prepare(sql).all(...args) : db.prepare(sql).run(...args); } finally { db.close(); } };
  return {
    base, stop, renderToken, log: () => log,
    sql: (text, ...args) => query('d1', 'shops', text, args),
    files: (kind = STORE) => { const table = kind === 'kv' ? '_mf_entries' : '_mf_objects'; return query(kind, table, 'SELECT key FROM ' + table, []).map((o) => o.key); },
    /* A shop member's call */
    async call(who, method, route, body, headers = {}) {
      const h = { ...headers };
      if (who) h.Authorization = 'Bearer test-session-' + who;
      const raw = body === undefined || body instanceof FormData || body instanceof Uint8Array || typeof body === 'string';
      const r = await fetch(base + route, { method, headers: raw ? h : { 'Content-Type': 'application/json', ...h }, body: raw ? body : JSON.stringify(body) });
      const bytes = new Uint8Array(await r.arrayBuffer());
      let data = null;
      try { data = JSON.parse(new TextDecoder().decode(bytes)); } catch { /* a file */ }
      return { status: r.status, data, bytes, headers: r.headers };
    },
    /* The Mac's call */
    render(method, route, body, lock) { return this.call(null, method, route, body, { Authorization: 'Bearer ' + renderToken, ...(lock ? { 'X-Job-Lock': lock } : {}) }); }
  };
}

/* ── Pretend data ── */
export const shop = (more) => ({ name: 'Sharma Crockery', category: 'crockery', area: 'Civil Lines', city: 'Bareilly', address: 'Shop 4, Station Road', phone: '+91 98370 12456', whatsapp: '09837012456',
  email: 'delivered@resend.dev', language: 'hinglish', handle: 'sharma.crockery', accent: '#8a3f60', accent2: '#C9A84C', ...more });

const crc = (b) => { let c = ~0; for (const x of b) { c ^= x; for (let k = 0; k < 8; k++) c = c & 1 ? (c >>> 1) ^ 0xEDB88320 : c >>> 1; } return ~c >>> 0; };
export function png(w = 40, h = 30, extra = 0) {
  const part = (name, data) => { const b = Buffer.alloc(12 + data.length); b.writeUInt32BE(data.length); b.write(name, 4, 'latin1'); data.copy(b, 8); b.writeUInt32BE(crc(b.subarray(4, 8 + data.length)), 8 + data.length); return b; };
  const head = Buffer.alloc(13); head.writeUInt32BE(w); head.writeUInt32BE(h, 4); head[8] = 8; head[9] = 2;
  return new Uint8Array(Buffer.concat([Buffer.from('\x89PNG\r\n\x1a\n', 'latin1'), part('IHDR', head), part('IDAT', zlib.deflateSync(Buffer.alloc(h * (w * 3 + 1), 120))), ...(extra ? [part('tEXt', Buffer.alloc(extra, 97))] : []), part('IEND', Buffer.alloc(0))]));
}
/* Headers only: enough for a check that reads the first bytes */
export const jpg = (w = 800, h = 600) => new Uint8Array([0xFF, 0xD8, 0xFF, 0xE0, 0, 4, 0, 0, 0xFF, 0xC4, 0, 3, 0, 0xFF, 0xC2, 0, 11, 8, h >> 8, h & 255, w >> 8, w & 255, 1, 0, 0, 0, 0xFF, 0xD9]);
/* A JPG as real cameras and programs write it. kinds: 'exif' (phones), 'jfif', 'icc' (colour profile), 'adobe'. extra: more bytes, for a big file */
export function cameraJpg(kinds, w = 4032, h = 3024, extra = 0) {
  const part = (mark, data) => Buffer.concat([Buffer.from([0xFF, mark, (data.length + 2) >> 8, (data.length + 2) & 255]), data]);
  const heads = { jfif: () => part(0xE0, Buffer.from('JFIF\0\x01\x01\0\0\x01\0\x01\0\0', 'latin1')),
    exif: () => part(0xE1, Buffer.concat([Buffer.from('Exif\0\0MM\0*\0\0\0\x08\0\0', 'latin1'), Buffer.from([0xFF, 0xD8, 0xFF, 0xC0, 0, 11, 8, 0, 120, 0, 160]), Buffer.alloc(30000)])),   // with its own small picture inside
    icc: () => Buffer.concat([1, 2].map((n) => part(0xE2, Buffer.concat([Buffer.from('ICC_PROFILE\0', 'latin1'), Buffer.from([n, 2]), Buffer.alloc(60000)])))),
    adobe: () => part(0xEE, Buffer.from('Adobe\0d\0\0\0\0\x01', 'latin1')) };
  return new Uint8Array(Buffer.concat([Buffer.from([0xFF, 0xD8]), ...kinds.map((k) => heads[k]()), part(0xDB, Buffer.alloc(65, 1)),
    part(0xC0, Buffer.from([8, h >> 8, h & 255, w >> 8, w & 255, 3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1])), part(0xDA, Buffer.from([3, 1, 0, 2, 0x11, 3, 0x11, 0, 63, 0])), Buffer.alloc(extra, 85), Buffer.from([0xFF, 0xD9])]));
}
export function webp(w = 640, h = 480) { const b = Buffer.alloc(40); b.write('RIFF', 0); b.write('WEBP', 8); b.write('VP8X', 12); b.writeUIntLE(w - 1, 24, 3); b.writeUIntLE(h - 1, 27, 3); return new Uint8Array(b); }
export const box = (brand) => new Uint8Array(Buffer.concat([Buffer.from([0, 0, 0, 24]), Buffer.from('ftyp' + brand), Buffer.alloc(400, 7)]));
export function photoForm(bytes = png(), more = {}, name = 'IMG 1.jpg') {
  const f = new FormData();
  if (bytes) f.set('photo', new Blob([bytes], { type: 'image/jpeg' }), name);
  for (const [k, v] of Object.entries({ product_name: 'Blue Mug', price: '349', ...more })) f.set(k, v);
  return f;
}
