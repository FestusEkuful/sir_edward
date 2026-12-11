/* Sir Edward's staff screens: small helpers the board and the new-order screen both use.
   Loaded before each screen's own script; everything hangs off window.Staff. */
window.Staff = (function () {
  var $ = function (sel, root) { return (root || document).querySelector(sel); };
  var esc = function (s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  };
  var money = function (n) { return '$' + Number(n).toFixed(2); };
  var clock = function (iso) { return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };
  var mins = function (iso) { return Math.max(0, Math.floor((Date.now() - new Date(iso)) / 60000)); };
  var ago = function (iso) {
    var m = mins(iso);
    return m < 1 ? 'Now' : m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min';
  };
  var icon = function (name) { return '<svg class="i" aria-hidden="true"><use href="#i-' + name + '"></use></svg>'; };

  var STAGE = { 'new': 'New', confirmed: 'Confirmed', preparing: 'Preparing', ready: 'Ready', out_for_delivery: 'Out for delivery', completed: 'Done', cancelled: 'Cancelled' };
  var CHANNEL = { online: 'Online', phone: 'Phone', walk_in: 'Walk-in' };

  // Django turns away a POST without the CSRF token from its cookie
  function csrfToken() {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  // the session has ended (or the account lost its role): back to the sign-in page
  function signedOut() {
    var login = document.body.dataset.loginUrl || '/staff/login/';
    window.location.href = login + '?next=' + encodeURIComponent(location.pathname);
  }

  // POST JSON; resolves to {ok, status, body}. Signed out: off to the sign-in page.
  function post(url, data) {
    return fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken(), Accept: 'application/json' },
      body: JSON.stringify(data)
    }).then(function (res) {
      if (res.status === 401) { signedOut(); return new Promise(function () {}); }
      return res.json().catch(function () { return {}; }).then(function (body) {
        return { ok: res.ok, status: res.status, body: body };
      });
    });
  }

  var toastTimer = null;
  function toast(msg, kind) {
    var t = $('[data-toast]');
    if (!t) return;
    t.textContent = msg;
    t.className = 'toast' + (kind ? ' toast--' + kind : '');
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { t.hidden = true; }, kind === 'good' ? 4000 : 6000);
  }

  return { $: $, esc: esc, money: money, clock: clock, mins: mins, ago: ago, icon: icon,
           STAGE: STAGE, CHANNEL: CHANNEL, csrfToken: csrfToken, signedOut: signedOut, post: post, toast: toast };
})();
