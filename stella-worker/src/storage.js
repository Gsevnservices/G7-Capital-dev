// ═══════════════════════════════════════════════════════════════
// Where Stella keeps files: photos, logos and finished content. Only this file knows which store is used.
//
//   STORAGE = "kv"   Workers KV, binding FILES. Used on dev now. 25 MB a file at most.
//   STORAGE = "r2"   R2, binding BUCKET. For real shops later. See README.md, "Moving to R2".
//
//   put(key, bytes, contentType)
//   get(key)      → { body, contentType, size }, or null if there is no such file
//   delete(key)   → fine too if the file is already gone
// ═══════════════════════════════════════════════════════════════
const KV_MAX = 25 * 1024 * 1024;

const kv = (files) => ({
  async put(key, bytes, contentType) {
    if (bytes.byteLength > KV_MAX) throw new RangeError('KV holds files up to 25 MB');
    await files.put(key, bytes, { metadata: { contentType, size: bytes.byteLength } });
  },
  async get(key) {
    const { value, metadata } = await files.getWithMetadata(key, 'stream');
    return value && { body: value, contentType: metadata.contentType, size: metadata.size };
  },
  delete: (key) => files.delete(key)
});

const r2 = (bucket) => ({
  async put(key, bytes, contentType) { await bucket.put(key, bytes, { httpMetadata: { contentType } }); },
  async get(key) {
    const o = await bucket.get(key);
    return o && { body: o.body, contentType: o.httpMetadata.contentType, size: o.size };
  },
  delete: (key) => bucket.delete(key)
});

export function storage(env) {
  if (env.STORAGE === 'r2') return r2(env.BUCKET);
  if (env.STORAGE === 'kv') return kv(env.FILES);
  throw new Error('STORAGE must be "kv" or "r2"');      // a typing mistake must not quietly pick the wrong store
}
