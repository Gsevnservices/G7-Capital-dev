/* customer-notice.js — the notice an end customer reads before joining a business's list
   (scout/r.html and scout/link.html). The words come from the worker, which also saves them,
   so what is saved is exactly what was shown. */
var BOARD_LINK = 'https://www.meity.gov.in/data-protection-framework';

/* Draws the notice and the empty tick box into el. Returns the tick box. */
function drawCustomerNotice(el, n, detailsUrl) {
  el.textContent = '';
  var line = function(label, text) {
    var p = document.createElement('p'), b = document.createElement('strong');
    b.textContent = label + ': ';
    p.appendChild(b);
    /* Two phrases inside the text become links */
    var links = { '"Leave or change my details"': detailsUrl, 'Data Protection Board of India': BOARD_LINK };
    text.split(/("Leave or change my details"|Data Protection Board of India)/).forEach(function(part) {
      if (!links[part]) { p.appendChild(document.createTextNode(part)); return; }
      var a = document.createElement('a');
      a.href = links[part]; a.textContent = part;
      if (part[0] !== '"') { a.target = '_blank'; a.rel = 'noopener'; }
      p.appendChild(a);
    });
    el.appendChild(p);
  };
  var h = document.createElement('h2');
  h.textContent = n.title;
  el.appendChild(h);
  line('What', n.what); line('Why', n.why); line('Who', n.who); line('Your choice', n.choice); line('Complaints', n.complaints);
  var label = document.createElement('label'), box = document.createElement('input'), span = document.createElement('span');
  box.type = 'checkbox'; box.id = 'agree'; box.checked = false;
  span.textContent = n.tick;
  label.appendChild(box); label.appendChild(span);
  el.appendChild(label);
  return box;
}

/* The private link to this person's own details is kept on their phone only */
function keepDetailsToken(code, token) {
  if (token) try { localStorage.setItem('scout_me_' + code, token); } catch (e) {}
}
