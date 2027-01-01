// Starts Stella's own server on this Mac with an empty database, for test_render_worker.py.
// One question per line in, one answer per line out. Nothing reaches the internet.
import fs from 'node:fs';
import readline from 'node:readline';
import { photoForm, shop, start } from '../../stella-worker/test/local.mjs';

const s = await start(8795);
const say = (x) => process.stdout.write(JSON.stringify(x) + '\n');
const does = {
  sql: (q) => s.sql(q.text, ...(q.args || [])),
  files: () => s.files(),
  shop: (q) => s.call(q.who, 'POST', '/stella/shop', shop(q.more)),
  logo: (q) => s.call(q.who, 'POST', '/stella/logo', new Uint8Array(fs.readFileSync(q.file))),
  upload: (q) => s.call(q.who, 'POST', '/stella/photos', photoForm(new Uint8Array(fs.readFileSync(q.file)), q.more)),
  content: (q) => s.call(q.who, 'GET', '/stella/content'),
  remove: (q) => s.call(q.who, 'DELETE', '/stella/photos/' + q.id),
  file: async (q) => Buffer.from((await s.call(q.who, 'GET', q.url)).bytes).toString('base64'),
  claim: () => s.render('POST', '/render/claim', { worker: 'other' })
};
say({ base: s.base, token: s.renderToken });
for await (const line of readline.createInterface({ input: process.stdin })) {
  try { const q = JSON.parse(line), r = await does[q.do](q); say(r?.status ? { status: r.status, data: r.data } : { data: r }); } catch (e) { say({ error: String(e) }); }
}
await s.stop();
