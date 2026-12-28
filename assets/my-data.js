/* my-data.js — turns the "Download my data" answer into one file any browser can open and print.
   Used by scout/settings.html and scout/my-data.html. */
var MY_DATA_TITLES = { account: 'Your account', agreements: 'What you agreed to', businessAnswers: 'Your business answers', analysis: 'Your analysis', customers: 'Your customers', leads: 'Your leads', messages: 'Messages', customerHistory: 'Customer history', plan: 'Your plan', payments: 'Your payments', emailsSent: 'Emails we sent you', settings: 'Your settings', otherSavedItems: 'Other saved items', workspace: 'G7 Workspace' };

function myDataFile(d) {
  var esc = function(v) { return String(v == null ? '' : v).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;'); };
  /* "yourName" → "Your name" */
  var words = function(k) { k = String(k).replace(/[_-]+/g, ' ').replace(/([a-z])([A-Z])/g, '$1 $2').toLowerCase(); return k.charAt(0).toUpperCase() + k.slice(1); };
  var plain = function(v) { return v === null || typeof v !== 'object'; };
  var empty = function(v) { return v === null || v === undefined || v === '' || (typeof v === 'object' && !Object.keys(v).length); };
  var show = function(v) {
    if (empty(v)) return '<p class="none">Nothing saved.</p>';
    if (plain(v)) return '<span>' + esc(v).replace(/\n/g, '<br>') + '</span>';
    if (Array.isArray(v)) {
      if (v.every(plain)) return '<ul>' + v.map(function(x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
      if (v.every(function(x) { return x && !Array.isArray(x) && Object.keys(x).every(function(k) { return plain(x[k]); }); })) {
        var cols = [];
        v.forEach(function(x) { Object.keys(x).forEach(function(k) { if (cols.indexOf(k) === -1 && v.some(function(y) { return !empty(y[k]); })) cols.push(k); }); });
        return '<div class="wide"><table><tr>' + cols.map(function(k) { return '<th>' + esc(words(k)) + '</th>'; }).join('') + '</tr>' +
          v.map(function(x) { return '<tr>' + cols.map(function(k) { return '<td>' + esc(x[k]).replace(/\n/g, '<br>') + '</td>'; }).join('') + '</tr>'; }).join('') + '</table></div>';
      }
      return v.map(function(x) { return '<div class="item">' + show(x) + '</div>'; }).join('');
    }
    return '<dl>' + Object.keys(v).filter(function(k) { return !empty(v[k]); }).map(function(k) { return '<dt>' + esc(words(k)) + '</dt><dd>' + show(v[k]) + '</dd>'; }).join('') + '</dl>';
  };
  var body = Object.keys(d).filter(function(k) { return typeof d[k] === 'object'; }).map(function(k) {
    return '<h2>' + esc(MY_DATA_TITLES[k] || words(k)) + '</h2>' + show(d[k]);
  }).join('');
  return '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>My Scout data</title><style>' +
    'body{font-family:Arial,sans-serif;color:#222;line-height:1.5;max-width:1000px;margin:0 auto;padding:24px 16px;font-size:14px}h1{font-weight:400}h2{margin:32px 0 8px;font-size:18px;border-bottom:1px solid #C9A84C}' +
    'table{border-collapse:collapse}th,td{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}th{background:#f6f3ea}.wide{overflow-x:auto}dt{font-weight:bold;margin-top:8px}dd{margin:0 0 0 12px}.item{border-left:2px solid #eee;padding-left:10px;margin:10px 0}.none{color:#777}' +
    '</style></head><body><h1>My Scout data</h1><p>Made on ' + esc(new Date(d.madeAt || Date.now()).toLocaleString('en-IN')) + '. This file has personal details. Keep it safe.</p>' + body + '</body></html>';
}

/* Saves the file on this device */
function saveMyData(d) {
  var url = URL.createObjectURL(new Blob([myDataFile(d)], { type: 'text/html;charset=utf-8' }));
  var a = document.createElement('a');
  a.href = url; a.download = 'my-scout-data-' + new Date().toISOString().slice(0, 10) + '.html';
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(function() { URL.revokeObjectURL(url); }, 60000);
}
