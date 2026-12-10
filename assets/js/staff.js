/* Sir Edward's: the staff page (/staff/, templates/staff.html).
   Signs staff in, shows every order in progress in columns by stage, and moves orders along.
   Cards are kept short so a busy evening fits on one screen: the number, the wait, the items,
   a note and one button for the next stage. Tapping a card opens the whole order in a side
   panel (customer, address, total, history, going back a step, cancelling).
   New and changed orders arrive live (Supabase Realtime); the board also re-checks every
   30 seconds in case the connection dropped. While any order is New, a chime repeats every
   few seconds, so an order can't sit unnoticed. */
(function () {
  var CHIME_EVERY_MS = 6000;
  var RECHECK_MS = 30000;
  var LATE_NEW_MIN = 5;   // a New order waiting this long is marked late

  var db = window.sirDb;
  var $ = function (sel) { return document.querySelector(sel); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var money = function (n) { return '$' + Number(n).toFixed(2); };
  var clock = function (iso) { return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };

  function show(which) {
    $('[data-login]').hidden = which !== 'login';
    $('[data-start]').hidden = which !== 'start';
    $('[data-board]').hidden = which !== 'board';
    document.querySelectorAll('[data-signed-in]').forEach(function (el) { el.hidden = which === 'login'; });
    if (which === 'login') document.querySelectorAll('dialog[open]').forEach(function (d) { d.close(); });
  }
  if (!db) { $('[data-setup]').hidden = false; return; }

  // ------------------------------------------------------------------ the stages
  var LABEL = { 'new': 'New', confirmed: 'Confirmed', preparing: 'Preparing', ready: 'Ready', out_for_delivery: 'Out for delivery', completed: 'Done', cancelled: 'Cancelled' };
  function next(o) {
    switch (o.status) {
      case 'new': return ['confirmed', 'Confirm'];
      case 'confirmed': return ['preparing', 'Start cooking'];
      case 'preparing': return ['ready', 'Mark ready'];
      case 'ready': return o.fulfilment === 'delivery' ? ['out_for_delivery', 'Out for delivery'] : ['completed', 'Collected'];
      case 'out_for_delivery': return ['completed', 'Delivered'];
    }
    return null;
  }
  function back(o) {
    switch (o.status) {
      case 'confirmed': return 'new';
      case 'preparing': return 'confirmed';
      case 'ready': return 'preparing';
      case 'out_for_delivery': return 'ready';
      case 'completed': return o.fulfilment === 'delivery' ? 'out_for_delivery' : 'ready';
      case 'cancelled': return 'new';
    }
    return null;
  }
  function finishedWord(o) { return o.status === 'cancelled' ? 'Cancelled' : o.fulfilment === 'delivery' ? 'Delivered' : 'Collected'; }
  function eventWord(e, o) { return e.status === 'new' ? 'Placed by the customer' : e.status === 'completed' ? (o.fulfilment === 'delivery' ? 'Delivered' : 'Collected') : LABEL[e.status]; }
  var isFinished = function (o) { return o.status === 'completed' || o.status === 'cancelled'; };

  // ------------------------------------------------------------------ signing in
  var me = null;

  function checkStaff() {
    return db.rpc('staff_me').then(function (res) {
      if (res.error || !res.data) {
        return db.auth.signOut().then(function () {
          loginError(res.error ? 'We couldn\'t check your account. Please try again.' : 'This account isn\'t on the staff list. Ask the manager to add you.');
        });
      }
      me = res.data;
      $('[data-me]').textContent = me;
      show('start');
      $('[data-start-btn]').focus();
    });
  }
  function loginError(msg) { show('login'); var el = $('[data-login-error]'); el.textContent = msg; el.hidden = !msg; }

  $('[data-login-form]').addEventListener('submit', function (e) {
    e.preventDefault();
    var f = e.target.elements, btn = e.target.querySelector('button');
    if (!f.email.value.trim() || !f.password.value) { loginError('Enter your email and password.'); return; }
    btn.disabled = true; btn.textContent = 'Signing in…';
    db.auth.signInWithPassword({ email: f.email.value.trim(), password: f.password.value }).then(function (res) {
      btn.disabled = false; btn.textContent = 'Sign in';
      if (res.error) { loginError(/invalid/i.test(res.error.message) ? 'That email and password don\'t match. Try again.' : 'We couldn\'t sign you in. Check the connection and try again.'); return; }
      f.password.value = '';
      return checkStaff();
    });
  });

  $('[data-signout]').addEventListener('click', function () {
    stopLive(); db.auth.signOut().then(function () { me = null; loginError(''); });
  });

  // ------------------------------------------------------------------ sound and screen
  var audio = null, soundOn = true, chimeTimer = null;

  function chime() {
    if (!audio || !soundOn) return;
    var t = audio.currentTime;
    [[880, 0], [1320, 0.2], [880, 0.6], [1320, 0.8]].forEach(function (n) {
      var o = audio.createOscillator(), g = audio.createGain();
      o.type = 'sine'; o.frequency.value = n[0];
      g.gain.setValueAtTime(0.0001, t + n[1]);
      g.gain.exponentialRampToValueAtTime(0.5, t + n[1] + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + n[1] + 0.35);
      o.connect(g).connect(audio.destination); o.start(t + n[1]); o.stop(t + n[1] + 0.4);
    });
  }
  function alerting(on) {
    if (on && !chimeTimer) { chime(); chimeTimer = setInterval(chime, CHIME_EVERY_MS); }
    if (!on && chimeTimer) { clearInterval(chimeTimer); chimeTimer = null; }
  }
  function keepAwake() {
    if ('wakeLock' in navigator && !document.hidden) navigator.wakeLock.request('screen').catch(function () {});
  }

  // browsers only allow sound after a tap, so each shift starts with one
  $('[data-start-btn]').addEventListener('click', function () {
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch (e) { audio = null; }
    keepAwake();
    show('board');
    startLive();
  });
  $('[data-sound]').addEventListener('click', function (e) {
    soundOn = !soundOn;
    e.target.setAttribute('aria-pressed', soundOn); e.target.textContent = soundOn ? 'Sound on' : 'Sound off';
    if (soundOn) chime();
  });

  // ------------------------------------------------------------------ the board
  var orders = [], seen = null, channel = null, recheck = null, ticker = null, loadTimer = null;
  var query = '', openId = null;
  var drawer = $('[data-drawer]'), finishedDialog = $('[data-finished-dialog]');

  function startOfToday() { var d = new Date(); d.setHours(0, 0, 0, 0); return d.toISOString(); }
  function mins(iso) { return Math.max(0, Math.floor((Date.now() - new Date(iso)) / 60000)); }
  function ago(iso) { var m = mins(iso); return m < 1 ? 'Now' : m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min'; }
  function mapUrl(o) { return 'https://www.google.com/maps/search/?api=1&query=' + o.lat.toFixed(6) + ',' + o.lng.toFixed(6); }
  function byId(id) { for (var i = 0; i < orders.length; i++) if (orders[i].id === id) return orders[i]; return null; }
  function lastBy(o) { var e = (o.events || []).filter(function (x) { return x.by; }).pop(); return e ? e.by : null; }

  function matches(o) {
    if (!query) return true;
    var q = query.toLowerCase().replace(/^#/, ''), digits = q.replace(/[^0-9]/g, '');
    if (String(o.id) === q) return true;
    if (String(o.customer_name).toLowerCase().indexOf(q) !== -1) return true;
    return digits.length >= 3 && String(o.phone).replace(/[^0-9]/g, '').indexOf(digits) !== -1;
  }

  // a short card: enough for the kitchen; the rest is one tap away
  function card(o) {
    var n = next(o);
    var late = o.status === 'new' && mins(o.created_at) >= LATE_NEW_MIN;
    var fresh = seen && !seen[o.id];
    return '<article class="ocard' + (o.status === 'new' ? ' ocard--new' : '') + (late ? ' ocard--late' : '') + (fresh ? ' ocard--fresh' : '') + '" data-id="' + o.id + '">' +
      '<header class="ocard__head"><span class="ocard__no">#' + o.id + '</span>' +
        '<span class="tag tag--' + o.fulfilment + '">' + (o.fulfilment === 'delivery' ? 'Delivery' : 'Collect') + '</span>' +
        (o.wanted_time ? '<span class="ocard__for">For ' + esc(o.wanted_time) + '</span>' : '') +
        '<span class="ocard__age" data-age="' + esc(o.created_at) + '" title="Ordered at ' + clock(o.created_at) + '">' + ago(o.created_at) + '</span></header>' +
      '<ul class="ocard__items">' + (o.items || []).map(function (i) { return '<li><b>' + i.qty + '</b> ' + esc(i.name) + '</li>'; }).join('') + '</ul>' +
      (o.notes ? '<p class="ocard__notes">' + esc(o.notes) + '</p>' : '') +
      '<div class="ocard__foot">' +
        '<button class="ocard__more" type="button" data-open aria-label="Order ' + o.id + ' details, ' + esc(o.customer_name) + '"><span>' + esc(o.customer_name) + '</span></button>' +
        (n ? '<button class="sbtn sbtn--primary" type="button" data-to="' + n[0] + '">' + n[1] + '</button>' : '') +
      '</div></article>';
  }

  // the whole order, in the side panel
  function detail(o) {
    var n = next(o), b = back(o);
    var events = (o.events || []).map(function (e) {
      return '<li><span>' + esc(eventWord(e, o)) + (e.by ? ' · ' + esc(e.by) : '') + '</span><time>' + clock(e.at) + '</time></li>';
    }).join('');
    return '<div data-id="' + o.id + '">' +
      '<p class="d-status"><span class="tag tag--' + o.fulfilment + '">' + (o.fulfilment === 'delivery' ? 'Delivery' : 'Collection') + '</span> ' +
        '<b>' + (isFinished(o) ? finishedWord(o) : LABEL[o.status]) + '</b> · ordered ' + clock(o.created_at) + ' (' + (mins(o.created_at) < 1 ? 'just now' : ago(o.created_at) + ' ago') + ')</p>' +
      '<p class="d-when">' + (o.wanted_time ? 'Wanted for <b>' + esc(o.wanted_time) + '</b>' : 'Wanted as soon as possible') + '</p>' +
      '<ul class="d-items">' + (o.items || []).map(function (i) { return '<li><span><b>' + i.qty + '×</b> ' + esc(i.name) + '</span><span>' + money(i.qty * i.price) + '</span></li>'; }).join('') + '</ul>' +
      '<dl class="d-totals"><dt>Subtotal</dt><dd>' + money(o.subtotal) + '</dd>' +
        (o.fulfilment === 'delivery' ? '<dt>Delivery</dt><dd>' + money(o.delivery_fee) + '</dd>' : '') +
        '<dt class="grand">Total</dt><dd class="grand">' + money(o.total) + '</dd></dl>' +
      (o.notes ? '<p class="ocard__notes ocard__notes--full"><b>Note:</b> ' + esc(o.notes) + '</p>' : '') +
      '<h3>Customer</h3>' +
      '<p class="d-who"><strong>' + esc(o.customer_name) + '</strong><br><a href="tel:' + esc(String(o.phone).replace(/[^0-9+]/g, '')) + '">' + esc(o.phone) + '</a></p>' +
      (o.fulfilment === 'delivery'
        ? '<p class="d-who">' + (o.address ? esc(o.address) : '<i>No address typed: use the map pin</i>') +
          (o.lat != null ? '<br><a href="' + mapUrl(o) + '" target="_blank" rel="noopener">Open map pin (accurate to ' + o.location_accuracy + ' m)</a>' : '') + '</p>'
        : '') +
      '<h3>History</h3><ol class="d-history">' + events + '</ol>' +
      '<div class="d-actions">' +
        (n ? '<button class="sbtn sbtn--primary" type="button" data-to="' + n[0] + '">' + n[1] + '</button>' : '') +
        (b ? '<button class="sbtn" type="button" data-to="' + b + '">' + (o.status === 'cancelled' ? 'Restore order' : isFinished(o) ? 'Reopen' : 'Back a step') + '</button>' : '') +
        (o.status !== 'cancelled' ? '<button class="sbtn sbtn--danger" type="button" data-cancel>Cancel order</button>' : '') +
      '</div></div>';
  }

  function openOrder(id) {
    var o = byId(id); if (!o) return;
    openId = id;
    $('[data-d-title]').textContent = 'Order #' + o.id;
    $('[data-d-body]').innerHTML = detail(o);
    if (finishedDialog.open) finishedDialog.close();
    if (!drawer.open) drawer.showModal();
  }
  drawer.addEventListener('close', function () { openId = null; });

  function draw() {
    var active = orders.filter(function (o) { return !isFinished(o); });
    var shown = active.filter(matches);
    document.querySelectorAll('[data-col]').forEach(function (col) {
      var mine = shown.filter(function (o) { return o.status === col.dataset.col; });
      col.querySelector('[data-n]').textContent = mine.length || '';
      col.querySelector('[data-list]').innerHTML = mine.length ? mine.map(card).join('') : '<p class="col__empty">' + (query ? 'No match' : 'Nothing here') + '</p>';
    });
    $('[data-nomatch]').hidden = !query || shown.length > 0;

    var finished = orders.filter(isFinished).filter(matches)
      .sort(function (a, b) { return new Date(b.updated_at) - new Date(a.updated_at); });
    $('[data-finished-n]').textContent = orders.filter(isFinished).length || '';
    $('[data-finished]').innerHTML = finished.length ? finished.map(function (o) {
      return '<li data-id="' + o.id + '"><button class="fin-row" type="button" data-open>' +
        '<span class="ocard__no">#' + o.id + '</span><span class="fin fin--' + o.status + '">' + finishedWord(o) + ' ' + clock(o.updated_at) + '</span>' +
        '<span class="fin__who">' + esc(o.customer_name) + '</span><span>' + money(o.total) + '</span></button></li>';
    }).join('') : '<li class="col__empty">' + (query ? 'No finished orders match your search.' : 'Nothing finished yet today.') + '</li>';

    if (openId !== null && drawer.open) {
      var o = byId(openId);
      if (o) $('[data-d-body]').innerHTML = detail(o);
    }

    var waiting = active.filter(function (o) { return o.status === 'new'; }).length;
    document.title = (waiting ? '(' + waiting + ') New order' + (waiting > 1 ? 's' : '') + ' · ' : '') + 'Orders | Sir Edward\'s Staff';
    alerting(waiting > 0);
    seen = {};
    orders.forEach(function (o) { seen[o.id] = true; });
  }

  function load() {
    clearTimeout(loadTimer);
    return db.rpc('staff_orders', { p_since: startOfToday() }).then(function (res) {
      if (res.error) {
        if (/not_staff|JWT/i.test(res.error.message)) { stopLive(); db.auth.signOut(); loginError('Your session has ended. Please sign in again.'); }
        else live('down');
        return;
      }
      orders = res.data || [];
      draw();
    }).catch(function () { live('down'); });
  }
  function soon() { clearTimeout(loadTimer); loadTimer = setTimeout(load, 300); }

  function live(state) {
    var el = $('[data-live]');
    el.className = 'live live--' + state;
    el.textContent = state === 'up' ? 'Live' : state === 'down' ? 'Reconnecting…' : 'Connecting…';
  }

  function startLive() {
    load();
    channel = db.channel('staff-orders')
      .on('postgres_changes', { event: '*', schema: 'public', table: 'orders' }, soon)
      .subscribe(function (status) {
        if (status === 'SUBSCRIBED') { live('up'); load(); }   // catch up on anything missed while away
        else if (status === 'CHANNEL_ERROR' || status === 'TIMED_OUT' || status === 'CLOSED') live('down');
      });
    recheck = setInterval(load, RECHECK_MS);
    ticker = setInterval(function () {
      document.querySelectorAll('[data-age]').forEach(function (el) { el.textContent = ago(el.dataset.age); });
    }, 30000);
  }
  function stopLive() {
    if (channel) { db.removeChannel(channel); channel = null; }
    clearInterval(recheck); clearInterval(ticker); alerting(false); orders = []; seen = null;
  }

  // ------------------------------------------------------------------ search, panels
  $('[data-find]').addEventListener('input', function (e) { query = e.target.value.trim(); draw(); });
  $('[data-finished-open]').addEventListener('click', function () { finishedDialog.showModal(); });
  document.querySelectorAll('dialog').forEach(function (d) {
    d.querySelector('[data-close]').addEventListener('click', function () { d.close(); });
    d.addEventListener('click', function (e) { if (e.target === d) d.close(); });  // tap outside to close
  });

  // ------------------------------------------------------------------ moving orders along
  var toastTimer = null;
  function toast(msg) {
    var t = $('[data-toast]'); t.textContent = msg; t.hidden = false;
    clearTimeout(toastTimer); toastTimer = setTimeout(function () { t.hidden = true; }, 6000);
  }

  document.addEventListener('click', function (e) {
    var act = e.target.closest('[data-to], [data-cancel]');
    var el = e.target.closest('[data-id]');
    if (!el) return;
    var id = Number(el.dataset.id);
    if (!act) {
      // anywhere else on a card (or a finished row) opens the order
      if (e.target.closest('[data-open]') || (e.target.closest('.ocard') && !e.target.closest('a'))) openOrder(id);
      return;
    }
    var to = act.hasAttribute('data-cancel') ? 'cancelled' : act.dataset.to;
    if (to === 'cancelled' && !window.confirm('Cancel order #' + id + '? The customer will see it as cancelled on their tracking page.')) return;
    el.querySelectorAll('button').forEach(function (x) { x.disabled = true; });
    db.rpc('set_order_status', { p_order: id, p_status: to }).then(function (res) {
      if (res.error) throw res.error;
      return load();
    }).catch(function () {
      el.querySelectorAll('button').forEach(function (x) { x.disabled = false; });
      toast('Couldn\'t update order #' + id + '. Check the connection and try again.');
    });
  });

  document.addEventListener('visibilitychange', function () {
    if (!document.hidden && !$('[data-board]').hidden) { keepAwake(); load(); }
  });

  // ------------------------------------------------------------------ start
  db.auth.getSession().then(function (res) {
    if (res.data && res.data.session) checkStaff(); else loginError('');
  });
})();
