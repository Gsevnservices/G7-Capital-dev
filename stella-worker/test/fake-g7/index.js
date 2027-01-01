// Pretend G7 worker: a token "test-session-ABC" belongs to the account "ABC".
// It answers /auth/validate with the same three fields as the real one.
export default {
  fetch(request) {
    const token = (request.headers.get('Authorization') || '').replace('Bearer ', '');
    if (new URL(request.url).pathname !== '/auth/validate') return new Response('no', { status: 404 });
    if (token === 'test-session-BROKEN') return new Response('broken', { status: 500 });
    const code = /^test-session-([A-Z0-9]+)$/.exec(token)?.[1];
    return code ? Response.json({ valid: true, firmCode: code, firmName: 'Shop ' + code }) : Response.json({ error: 'Unauthorized' }, { status: 401 });
  }
};
