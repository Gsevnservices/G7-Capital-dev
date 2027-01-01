// Lets the test reach src/storage.js from outside: /?store=kv&key=... with PUT, GET or DELETE.
import { storage } from '../../src/storage.js';

export default {
  async fetch(request, env) {
    const q = new URL(request.url).searchParams, key = q.get('key');
    if (!key) return new Response('ready', { status: 404 });
    try {
      const store = storage({ ...env, STORAGE: q.get('store') });
      if (request.method === 'PUT') await store.put(key, new Uint8Array(await request.arrayBuffer()), request.headers.get('Content-Type'));
      else if (request.method === 'DELETE') await store.delete(key);
      else {
        const f = await store.get(key);
        return f ? new Response(f.body, { headers: { 'Content-Type': f.contentType, 'X-Size': String(f.size) } }) : new Response('null', { status: 404 });
      }
      return new Response('ok');
    } catch (e) { return new Response(e.name, { status: 500 }); }
  }
};
