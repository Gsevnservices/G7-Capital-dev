// ═══════════════════════════════════════════════════════════════
// Stella worker: the "Your content is ready" email, sent with Resend.
// Returns [event type, detail]. The detail never holds the address.
// ═══════════════════════════════════════════════════════════════

const safe = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export async function sendReady(env, shop, photo, jobId, send = fetch) {
  const link = env.SITE_URL + '/stella/app/content.html';
  const subject = 'Your content is ready';
  const text = `Hello ${shop.name},\n\nThe content for ${photo.product_name} is ready: a reel, a post, a WhatsApp Status picture and a caption.\n\nOpen My content: ${link}\n\nStella, G7 Capital`;
  if (!env.RESEND_API_KEY) return ['email_not_sent', `No RESEND_API_KEY on this worker. Subject: ${subject}. Text: ${text}`];
  if (!shop.email) return ['email_not_sent', 'The shop has not given an email address.'];
  try {
    const r = await send('https://api.resend.com/emails', {
      method: 'POST',
      headers: { Authorization: 'Bearer ' + env.RESEND_API_KEY, 'Content-Type': 'application/json', 'Idempotency-Key': 'stella-ready-' + jobId },
      body: JSON.stringify({
        from: env.MAIL_FROM, to: [shop.email], subject, text,
        html: `<p>Hello ${safe(shop.name)},</p><p>The content for ${safe(photo.product_name)} is ready: a reel, a post, a WhatsApp Status picture and a caption.</p><p><a href="${safe(link)}">Open My content</a></p><p>Stella, G7 Capital</p>`
      }),
      signal: AbortSignal.timeout(10000)
    });
    return r.ok ? ['email_sent', subject] : ['email_failed', 'Resend answered ' + r.status];
  } catch (e) {
    return ['email_failed', 'Could not reach Resend: ' + e.name];
  }
}
