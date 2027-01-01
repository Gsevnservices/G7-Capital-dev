// ═══════════════════════════════════════════════════════════════
// STELLA APP: shared helpers for the pages in stella/app/
// Load order: page-guard.js, env.js, then this file.
//
// It does not load auth.js: that file only knows the scout/ and workspace/
// folders and would send people to addresses that do not exist from here.
// The session is the same one: same storage keys, same "Authorization: Bearer" header.
// ═══════════════════════════════════════════════════════════════
/* global G7_WORKER_URL */
'use strict';

var Stella = (function () {

  /* ── 1. Where Stella's worker lives. Dev only for now: on the live site this is empty. ── */
  var STELLA_API_DEV = 'https://g7-stella-dev.gsevnservices.workers.dev';
  var STELLA_API_LOCAL = 'http://localhost:8787';
  var API = location.hostname === 'gsevnservices.github.io' ? STELLA_API_DEV : location.hostname === 'localhost' ? STELLA_API_LOCAL : '';

  /* The engine's four shop types, each with its two usual colours */
  var CATEGORIES = {
    fashion:   { label: 'Fashion and clothing',  colours: ['#1F5C57', '#E2B04A'] },
    supermart: { label: 'Supermart and kirana',  colours: ['#C0392B', '#F2C230'] },
    crockery:  { label: 'Crockery and home',     colours: ['#8A3F60', '#C9A84C'] },
    food:      { label: 'Food and bakery',       colours: ['#7A3B1D', '#F0C987'] }
  };

  /* Saved data of the other products. Cleared when the member changes, as login.html does. */
  var FIRM_KEYS = ['g7_firm_config', 'g7_firm_knowledge_base', 'g7_deal_history', 'g7_calibration_log', 'g7_onboarded', 'g7_pending_result', 'g7_view_deal_id'];

  /* ── 2. Small helpers ── */
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function rupees(n) { return '₹' + Number(n).toLocaleString('en-IN'); }
  function token() { return localStorage.getItem('g7_session_token'); }
  function problem(message, code, field) { var e = new Error(message); e.code = code; e.field = field; return e; }
  function go(page) { location.replace(page); }

  function forgetSession() {
    ['g7_session_token', 'g7_session_firm', 'g7_session_name', 'g7_must_change'].concat(FIRM_KEYS).forEach(function (k) { localStorage.removeItem(k); });
  }

  /* Shows a message on the page. kind: 'error', 'ok' or nothing for a plain note */
  function say(text, kind, id) {
    var el = $(id || 'message');
    el.textContent = text || '';
    el.className = 'message' + (kind ? ' ' + kind : '');
    el.hidden = !text;
    if (text && kind === 'error') el.scrollIntoView({ block: 'nearest' });
  }

  /* Marks the wrong field, if the worker named one, and shows the message */
  function showProblem(e) {
    clearMarks();
    var field = e.field && $(e.field);
    if (field) { field.setAttribute('aria-invalid', 'true'); field.focus(); }
    say(e.message, 'error');
  }
  function clearMarks() { document.querySelectorAll('[aria-invalid]').forEach(function (el) { el.removeAttribute('aria-invalid'); }); }

  /* Turns a button off while its work runs, so a second tap cannot send twice */
  function busy(button, text) {
    var before = button.textContent;
    button.disabled = true;
    if (text) button.textContent = text;
    return function () { button.disabled = false; button.textContent = before; };
  }

  /* ── 3. Talking to Stella's worker ── */

  /* Turns any bad answer into an Error with a readable message */
  function readAnswer(status, data) {
    if (status === 401) { forgetSession(); go('index.html'); throw problem('Please sign in again.', 'signed_out'); }
    if (status < 200 || status > 299) throw problem((data && data.message) || 'Something went wrong. Please try again.', data && data.error, data && data.field);
    return data;
  }

  var OFFLINE = 'We could not reach Stella. Check your internet and try again.';

  /* api('/stella/me'), api('/stella/shop', 'POST', {...}) or api('/stella/logo', 'POST', file) */
  async function api(path, method, body) {
    var headers = { Authorization: 'Bearer ' + token() }, r;
    if (body && !(body instanceof Blob)) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(body); }
    try { r = await fetch(API + path, { method: method || 'GET', headers: headers, body: body }); } catch (e) { throw problem(OFFLINE, 'offline'); }
    return readAnswer(r.status, await r.json().catch(function () { return null; }));
  }

  /* A finished file, as a Blob. Files need the session, so a plain link would not work. */
  async function getFile(path) {
    var r;
    try { r = await fetch(API + path, { headers: { Authorization: 'Bearer ' + token() } }); } catch (e) { throw problem(OFFLINE, 'offline'); }
    if (!r.ok) readAnswer(r.status, await r.json().catch(function () { return null; }));
    return r.blob();
  }

  /* Sends a form and reports progress from 0 to 100 (fetch cannot do that) */
  function sendForm(path, form, onProgress) {
    return new Promise(function (resolve, reject) {
      var x = new XMLHttpRequest();
      x.open('POST', API + path);
      x.setRequestHeader('Authorization', 'Bearer ' + token());
      x.upload.onprogress = function (e) { if (e.lengthComputable) onProgress(Math.round(100 * e.loaded / e.total)); };
      x.onerror = x.onabort = function () { reject(problem(OFFLINE, 'offline')); };
      x.onload = function () {
        var data = null;
        try { data = JSON.parse(x.responseText); } catch (e) { /* not JSON */ }
        try { resolve(readAnswer(x.status, data)); } catch (e) { reject(e); }
      };
      x.send(form);
    });
  }

  /* ── 4. Signing in and out, with the existing G7 accounts ── */

  async function signIn(username, password) {
    var name = username.trim(), r, d;
    name = name.indexOf('@') > -1 ? name.toLowerCase() : name.toUpperCase();
    if (!name || !password) throw problem('Please enter both your username and password.');
    try {
      r = await fetch(G7_WORKER_URL + '/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ firmCode: name, password: password }) });
    } catch (e) { throw problem('We could not reach G7. Check your internet and try again.'); }
    d = await r.json().catch(function () { return {}; });
    if (r.status === 401) throw problem('Wrong username or password. Check both and try again.');
    if (!r.ok || !d.token) throw problem(d.message || (typeof d.error === 'string' && d.error.indexOf(' ') > 0 ? d.error : 'Could not sign in just now. Please try again in a moment.'));
    forgetSession();
    localStorage.setItem('g7_session_token', d.token);
    localStorage.setItem('g7_session_firm', d.firmCode);
    localStorage.setItem('g7_session_name', d.firmName || '');
    if (d.mustChangePassword) localStorage.setItem('g7_must_change', '1');
    await loadFirmData();
  }

  /* The same step login.html takes: the Alex workspace on this device must find this member's own data,
     not an empty workspace and not the last member's. If it fails, signing in still works. */
  async function loadFirmData() {
    async function load(type) {
      var r = await fetch(G7_WORKER_URL + '/data/load?type=' + type, { headers: { Authorization: 'Bearer ' + token() } });
      return r.ok ? (await r.json()).data : null;
    }
    try {
      var all = await Promise.all(['config', 'kb', 'deals', 'calibrations'].map(load));
      if (all[0]) { localStorage.setItem('g7_firm_config', JSON.stringify(all[0])); localStorage.setItem('g7_onboarded', 'true'); }
      if (all[1]) localStorage.setItem('g7_firm_knowledge_base', all[1]);
      if (all[2]) localStorage.setItem('g7_deal_history', JSON.stringify(all[2]));
      if (all[3]) localStorage.setItem('g7_calibration_log', JSON.stringify(all[3]));
      if (all[0] && all[0].firmName) localStorage.setItem('g7_session_name', all[0].firmName);
    } catch (e) { /* not needed for Stella */ }
  }

  async function signOut() {
    if (!confirm('Sign out of ' + (localStorage.getItem('g7_session_name') || 'Stella') + '?')) return;
    try { await fetch(G7_WORKER_URL + '/auth/logout', { method: 'POST', headers: { Authorization: 'Bearer ' + token() } }); } catch (e) { /* this device is signed out anyway */ }
    forgetSession();
    go('index.html');
  }

  /* An account with a password set by G7 must choose its own first */
  function mustChange() {
    if (localStorage.getItem('g7_must_change') !== '1' || !token()) return false;
    localStorage.setItem('g7_after_change', 'stella/app/index.html');
    go('../../change-password.html');
    return true;
  }

  /* ── 5. Start of every page except the first: who is this, and do they have a shop? ──
     Returns { user, shop, uploads_left_today }, or null when the page is about to change. */
  async function open(needsShop) {
    if (!API || !token()) { go('index.html'); return null; }
    if (mustChange()) return null;
    var out = $('signOut');
    if (out) out.addEventListener('click', signOut);
    try {
      var me = await api('/stella/me');
      if (needsShop && !me.shop) { go('setup.html'); return null; }
      $('loading').hidden = true;
      $('page').hidden = false;
      return me;
    } catch (e) {
      $('loading').hidden = true;
      if (e.code !== 'signed_out') say(e.message, 'error', 'trouble');
      return null;
    }
  }

  return { $: $, esc: esc, rupees: rupees, say: say, showProblem: showProblem, clearMarks: clearMarks, busy: busy, go: go, api: api, getFile: getFile, sendForm: sendForm,
    signIn: signIn, open: open, mustChange: mustChange, hasSession: function () { return !!token(); }, isOpen: !!API, CATEGORIES: CATEGORIES };
})();
