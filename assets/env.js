// G7 Capital — Environment routing
// Determines which Cloudflare Worker to talk to based on the current hostname.
// Load this file BEFORE auth.js, scout.js, or workspace.js on every page.
var G7_WORKER_URL = (function () {
  var h = location.hostname;
  if (h === 'gsevnservices.in' || h === 'www.gsevnservices.in')
    return 'https://g7-proxy.gsevnservices.workers.dev';
  return 'https://g7-proxy-dev.gsevnservices.workers.dev';
})();

/* ─────────────────────────────────────────────────────────────
   SAFE BUTTONS
   Never put names or other data inside onclick="...": a name with a
   quote breaks the button, and a hostile one can run code.
   Use  '<button ' + act('fnName', arg1, arg2) + '>'  instead.
   The data sits in an attribute and is passed to fnName as plain text.
   ACT_EL passes the element itself, ACT_CHECKED its checkbox state.
   actChange() does the same for onchange.
   ───────────────────────────────────────────────────────────── */
var ACT_EL = { _act: 'el' };
var ACT_CHECKED = { _act: 'checked' };
function _actAttr(event, args) {
  var json = JSON.stringify(args.slice(1)).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  return 'data-' + event + '="' + args[0] + '" data-args="' + json + '"';
}
function act() { return _actAttr('act', Array.prototype.slice.call(arguments)); }
function actChange() { return _actAttr('actchange', Array.prototype.slice.call(arguments)); }
function _actRun(e, attr) {
  var el = e.target.closest ? e.target.closest('[data-' + attr + ']') : null;
  if (!el || el.disabled) return;
  if (el.tagName === 'A' && el.getAttribute('href') === '#') e.preventDefault();
  var fn = window[el.getAttribute('data-' + attr)];
  if (typeof fn !== 'function') return;
  fn.apply(el, JSON.parse(el.getAttribute('data-args') || '[]').map(function (a) {
    if (a && a._act === 'el') return el;
    if (a && a._act === 'checked') return el.checked;
    return a;
  }));
}
document.addEventListener('click', function (e) { _actRun(e, 'act'); });
document.addEventListener('change', function (e) { _actRun(e, 'actchange'); });
