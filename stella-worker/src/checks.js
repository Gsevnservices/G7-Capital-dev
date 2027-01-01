// ═══════════════════════════════════════════════════════════════
// Stella worker: checks on everything that comes in.
// Files are judged by their first bytes, never by their name.
// ═══════════════════════════════════════════════════════════════

export const CATEGORIES = ['fashion', 'supermart', 'crockery', 'food']; // the engine's templates
export const LANGUAGES = ['english', 'hinglish'];

/* An error the page may show to the member as it is */
export class Problem extends Error {
  constructor(status, code, message, field) {
    super(message);
    this.status = status;
    this.code = code;
    this.field = field;
  }
}

/* One line of plain text: tidy spaces, no hidden characters, right length */
function line(value, field, label, min, max) {
  const s = String(value ?? '').normalize('NFC').replace(/\s+/g, ' ').trim();
  if (/[\p{Cc}\p{Cs}\u200B\u200E\u200F\u202A-\u202E\u2060-\u2069\uFEFF]/u.test(s)) throw new Problem(400, 'invalid', `${label} has characters we cannot use.`, field);
  if (s.length < min) throw new Problem(400, 'invalid', min > 1 && s ? `${label} is too short.` : `Please fill in: ${label}.`, field);
  if (s.length > max) throw new Problem(400, 'invalid', `${label} is too long. Use up to ${max} characters.`, field);
  return s;
}

/* An Indian mobile number, saved as 10 digits. 98765 43210, +91 98765-43210 and 09876543210 all work. */
export function indianMobile(value, field, label) {
  const digits = String(value ?? '').replace(/[\s()-]/g, '').replace(/^(\+91|0091|91(?=\d{10}$)|0)/, '');
  const made_up = /^(\d)\1{6}/.test(digits) || /(\d)\1{6}$/.test(digits) || digits === '9876543210';
  if (!/^[6-9]\d{9}$/.test(digits) || made_up) throw new Problem(400, 'invalid', `${label} must be a real 10-digit Indian mobile number.`, field);
  return digits;
}

function choice(value, field, label, allowed) {
  if (!allowed.includes(value)) throw new Problem(400, 'invalid', `Please choose: ${label}.`, field);
  return value;
}

function colour(value, field, label) {
  if (typeof value !== 'string' || !/^#[0-9a-f]{6}$/i.test(value)) throw new Problem(400, 'invalid', `${label} must look like #B0567E.`, field);
  return value.toUpperCase();
}

/* The shop profile form */
export function checkShop(b) {
  if (!b || typeof b !== 'object' || Array.isArray(b)) throw new Problem(400, 'invalid', 'Please fill in the form.');
  const handle = String(b.handle ?? '').trim().replace(/^@/, '');
  if (handle && !/^[A-Za-z0-9._]{1,30}$/.test(handle)) throw new Problem(400, 'invalid', 'Instagram name can have letters, numbers, dots and underscores only.', 'handle');
  const email = String(b.email ?? '').trim();
  if (email && (email.length > 120 || !/^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/.test(email))) throw new Problem(400, 'invalid', 'Please check the email address.', 'email');
  return {
    name: line(b.name, 'name', 'Shop name', 2, 40),
    category: choice(b.category, 'category', 'What you sell', CATEGORIES),
    area: line(b.area, 'area', 'Area', 2, 40),
    city: line(b.city, 'city', 'City', 2, 40),
    address: line(b.address, 'address', 'Address', 5, 120),
    phone: indianMobile(b.phone, 'phone', 'Phone'),
    whatsapp: indianMobile(b.whatsapp, 'whatsapp', 'WhatsApp'),
    email,
    language: choice(b.language, 'language', 'Caption language', LANGUAGES),
    handle: handle && '@' + handle,
    accent: colour(b.accent, 'accent', 'Main colour'),
    accent2: colour(b.accent2, 'accent2', 'Second colour')
  };
}

function rupees(value, field, label) {
  const s = String(value ?? '').replace(/[₹,\s]/g, '');
  if (!/^\d{1,7}$/.test(s) || Number(s) < 1) throw new Problem(400, 'invalid', `${label} must be a whole number in rupees, such as 349.`, field);
  return Number(s);
}

/* The words that go with a photo */
export function checkProduct(form) {
  const price = rupees(form.get('price'), 'price', 'Price');
  const mrp = String(form.get('mrp') ?? '').trim() ? rupees(form.get('mrp'), 'mrp', 'MRP') : null;
  if (mrp !== null && mrp <= price) throw new Problem(400, 'invalid', 'MRP must be higher than the price. Leave it empty if there is no MRP.', 'mrp');
  return {
    product_name: line(form.get('product_name'), 'product_name', 'Product name', 2, 40),
    price,
    mrp,
    offer: line(form.get('offer'), 'offer', 'Offer', 0, 20)
  };
}

/* ── Pictures ── */

const ascii = (b, at, n) => String.fromCharCode(...b.subarray(at, at + n));

/* What a file really is: jpg, png, webp, heic, mp4 or null */
export function kindOf(b) {
  if (b.length < 16) return null;
  if (b[0] === 0xFF && b[1] === 0xD8 && b[2] === 0xFF) return 'jpg';
  if (b[0] === 0x89 && ascii(b, 1, 7) === 'PNG\r\n\x1a\n') return 'png';
  if (ascii(b, 0, 4) === 'RIFF' && ascii(b, 8, 4) === 'WEBP') return 'webp';
  if (ascii(b, 4, 4) === 'ftyp') return /^(heic|heix|hevc|hevx|heim|heis|mif1|msf1|avif)$/.test(ascii(b, 8, 4)) ? 'heic' : 'mp4';
  return null;
}

/* Width and height, read from the file's header. Null when the header makes no sense. */
export function sizeOf(b, kind) {
  const v = new DataView(b.buffer, b.byteOffset, b.byteLength);
  try {
    if (kind === 'png') return ascii(b, 12, 4) === 'IHDR' ? [v.getUint32(16), v.getUint32(20)] : null;
    if (kind === 'webp') {
      const part = ascii(b, 12, 4);
      if (part === 'VP8 ') return [v.getUint16(26, true) & 0x3FFF, v.getUint16(28, true) & 0x3FFF];
      if (part === 'VP8L') { const n = v.getUint32(21, true); return [(n & 0x3FFF) + 1, ((n >>> 14) & 0x3FFF) + 1]; }
      if (part === 'VP8X') return [(v.getUint32(24, true) & 0xFFFFFF) + 1, (v.getUint32(26, true) >>> 8) + 1];
      return null;
    }
    /* JPG: walk from block to block until the one that holds the size */
    for (let at = 2; at + 9 < b.length;) {
      if (b[at] !== 0xFF) return null;
      const mark = b[at + 1];
      if (mark === 0xFF) { at++; continue; }
      if (mark >= 0xC0 && mark <= 0xCF && ![0xC4, 0xC8, 0xCC].includes(mark)) return [v.getUint16(at + 7), v.getUint16(at + 5)];
      at += 2 + v.getUint16(at + 2);
    }
  } catch { /* the file ends too early */ }
  return null;
}

export const TYPES = { jpg: 'image/jpeg', png: 'image/png', webp: 'image/webp', mp4: 'video/mp4', txt: 'text/plain; charset=utf-8', json: 'application/json' };
const MB = 1024 * 1024;

/* What the render worker may send back */
export const OUTPUTS = {
  reel: { type: 'mp4', max: 25 * MB, name: 'stella-reel.mp4' },
  post_4x5: { type: 'jpg', max: 8 * MB, name: 'stella-post.jpg' },
  status_9x16: { type: 'jpg', max: 8 * MB, name: 'stella-status.jpg' },
  caption: { type: 'txt', max: 10 * 1024, name: 'stella-caption.txt' },
  verify: { type: 'json', max: 200 * 1024, name: 'stella-check.json' }
};

export function checkOutput(kind, b) {
  const want = OUTPUTS[kind].type;
  let ok;
  if (want === 'txt' || want === 'json') {
    try {
      const s = new TextDecoder('utf-8', { fatal: true }).decode(b);
      ok = !!s.trim() && !s.includes('\0') && (want === 'txt' || !!JSON.parse(s));
    } catch { ok = false; }
  } else ok = kindOf(b) === want;
  if (!ok) throw new Problem(415, 'wrong_type', `${kind} must be a ${want} file.`);
}

/* Reads a request body, and stops as soon as it is over the limit, whatever size it claimed to be */
export async function readBody(request, max, message) {
  const tooBig = () => new Problem(413, 'too_big', message);
  if (Number(request.headers.get('Content-Length') || 0) > max) throw tooBig();
  if (!request.body) return new Uint8Array(0);
  const parts = [];
  let total = 0;
  for await (const part of request.body) {
    total += part.byteLength;
    if (total > max) throw tooBig();
    parts.push(part);
  }
  const all = new Uint8Array(total);
  let at = 0;
  for (const part of parts) { all.set(part, at); at += part.byteLength; }
  return all;
}
