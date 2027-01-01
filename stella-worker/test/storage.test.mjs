// The same checks against both file stores, KV (used now) and R2 (later), so changing over holds no surprises.
import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { start } from './local.mjs';

let s;
before(async () => { s = await start(8793, { config: 'test/storage-worker/wrangler.toml' }); });
after(async () => { await s?.stop(); });

test('file store: KV and R2 behave the same', async () => {
  const at = (store, key) => `${s.base}/?store=${store}&key=${encodeURIComponent(key)}`;
  const put = async (store, key, body, type) => (await fetch(at(store, key), { method: 'PUT', body, headers: { 'Content-Type': type } })).status;
  const get = async (store, key) => { const r = await fetch(at(store, key)), b = new Uint8Array(await r.arrayBuffer()); return r.status === 200 ? { b, type: r.headers.get('Content-Type'), size: Number(r.headers.get('X-Size')) } : r.status; };
  const del = async (store, key) => (await fetch(at(store, key), { method: 'DELETE' })).status;
  const every = new Uint8Array(256).map((_, i) => i), big = new Uint8Array(25 * 1024 * 1024).fill(7);

  for (const store of ['kv', 'r2']) {
    assert.equal(await get(store, 'p/none'), 404, store + ': no such file');
    assert.equal(await put(store, 'p/one', every, 'image/png'), 200);
    assert.deepEqual(await get(store, 'p/one'), { b: every, type: 'image/png', size: 256 }, store + ': comes back unchanged');
    assert.equal(await put(store, 'p/one', every.subarray(0, 9), 'text/plain; charset=utf-8'), 200);
    assert.deepEqual(await get(store, 'p/one'), { b: every.slice(0, 9), type: 'text/plain; charset=utf-8', size: 9 }, store + ': replaced, with its new type and size');
    assert.equal(await put(store, 'o/big', big, 'video/mp4'), 200, store + ': exactly 25 MB');
    const back = await get(store, 'o/big');
    assert.equal(back.size, big.length); assert.ok(Buffer.from(back.b).equals(Buffer.from(big)));
    assert.deepEqual(s.files(store).sort(), ['o/big', 'p/one'], store + ': the files are in this store');
    assert.equal(await del(store, 'p/one'), 200);
    assert.equal(await get(store, 'p/one'), 404, store + ': gone');
    assert.deepEqual(s.files(store), ['o/big'], store + ': only that file was removed');
    assert.equal(await del(store, 'p/one'), 200, store + ': deleting twice is fine');
    assert.equal(await del(store, 'o/big'), 200);
    assert.deepEqual(s.files(store), [], store + ': empty at the end');
  }
  assert.equal(await put('kv', 'o/huge', new Uint8Array(25 * 1024 * 1024 + 1), 'video/mp4'), 500, 'KV refuses more than 25 MB');
  assert.deepEqual(s.files('kv'), []);
  assert.equal(await put('R2', 'p/typo', every, 'image/png'), 500, 'a misspelt store name is an error, not a guess');
});
