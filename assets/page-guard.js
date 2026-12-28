// G7 Capital: small safety steps, loaded first on every page.

// 1. Test copies of the site must stay out of search engines. Only the real address may be listed.
(function () {
  var h = location.hostname;
  if (h === 'gsevnservices.in' || h === 'www.gsevnservices.in') return;
  var m = document.createElement('meta');
  m.name = 'robots';
  m.content = 'noindex, nofollow';
  document.head.appendChild(m);
})();

// 2. An older version of the settings page kept the admin password in this browser. Remove it.
try { localStorage.removeItem('g7_admin_pw'); } catch (e) {}
