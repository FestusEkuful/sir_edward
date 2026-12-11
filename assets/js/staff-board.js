/* Sir Edward's: the live boards (templates/staff/board.html, staff/views.py BOARDS).
   One script for three screens, picked by <body data-view>:
     orders      front of house: every order in progress. A chime repeats while any order is New,
                 so one can't sit unnoticed.
     kitchen     tickets to cook, with big items and a timer. One chime when a ticket arrives.
     deliveries  delivery orders ready to go and on the road, with call and map buttons, made for
                 a phone. One chime when an order is ready to pick up.
   Figures for the day across the top, a tab per stage, the orders as cards; tapping a card opens
   the whole order in a side panel. Each person sees only the
   buttons their role allows: the server lists them for each order ("moves", from
   staff/roles.py) and checks them again when one is pressed. The board asks for the orders every
   few seconds. */
(function () {
  var S = window.Staff, $ = S.$, esc = S.esc, money = S.money, clock = S.clock, mins = S.mins, ago = S.ago, icon = S.icon;
  var CHIME_EVERY_MS = 6000;
  var POLL_MS = 5000;
  var LATE_MIN = { 'new': 5, confirmed: 10, preparing: 25, ready: 15 };  // waiting this long at a stage: marked late

  var VIEW = document.body.dataset.view;
  var ORDERS_URL = document.body.dataset.ordersUrl;
  var MOVE_URL = document.body.dataset.moveUrl;  // ends /0/status/: the 0 becomes the order number

  var VIEWS = {
    orders: { keep: function () { return true; }, alertOn: 'new', repeat: true, waiting: 'New order' },
    kitchen: { keep: function () { return true; }, alertOn: 'confirmed', repeat: false, waiting: 'To cook' },
    deliveries: { keep: function (o) { return o.fulfilment === 'delivery'; }, alertOn: 'ready', repeat: false, waiting: 'To pick up' }
  };
  var view = VIEWS[VIEW];

  // ------------------------------------------------------------------ the stages
  function next(o) {
    switch (o.status) {
      case 'new': return ['confirmed', 'Confirm'];
      case 'confirmed': return ['preparing', 'Start cooking'];
      case 'preparing': return ['ready', 'Mark ready'];
      case 'ready': return o.fulfilment === 'delivery' ? ['out_for_delivery', 'Take out'] : ['completed', 'Collected'];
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
  // may the signed-in person make this move? (the server decides; see staff/roles.py)
  function can(o, to) { return !!to && (o.moves || []).indexOf(to) !== -1; }
  var isFinished = function (o) { return o.status === 'completed' || o.status === 'cancelled'; };
  function finishedWord(o) { return o.status === 'cancelled' ? 'Cancelled' : o.fulfilment === 'delivery' ? 'Delivered' : 'Collected'; }
  function eventWord(e, o) {
    if (e.status === 'new') return o.channel === 'online' ? 'Placed by the customer' : 'Taken (' + S.CHANNEL[o.channel].toLowerCase() + ')';
    if (e.status === 'completed') return o.fulfilment === 'delivery' ? 'Delivered' : 'Collected';
    return S.STAGE[e.status];
  }
  // when it reached the stage it's at now: what the "late" marks and the kitchen's timer count from
  function stageSince(o) {
    for (var i = (o.events || []).length - 1; i >= 0; i--) if (o.events[i].status === o.status) return o.events[i].at;
    return o.created_at;
  }
  function late(o) { return LATE_MIN[o.status] && mins(stageSince(o)) >= LATE_MIN[o.status]; }

  // the order's chips: how it's leaving us and how it came in
  function chips(o) {
    return '<span class="otag otag--' + o.fulfilment + '">' + icon(o.fulfilment === 'delivery' ? 'deliveries' : 'orders') +
        (o.fulfilment === 'delivery' ? 'Delivery' : 'Collection') + '</span>' +
      (o.channel !== 'online' ? '<span class="otag">' + icon(o.channel === 'phone' ? 'phone' : 'people') + S.CHANNEL[o.channel] + '</span>' : '') +
      (o.wanted_time ? '<span class="otag otag--time">' + icon('clock') + 'For ' + esc(o.wanted_time) + '</span>' : '');
  }
  function telLink(o) { return 'tel:' + String(o.phone).replace(/[^0-9+]/g, ''); }
  function mapUrl(o) {
    var q = o.lat != null ? o.lat.toFixed(6) + ',' + o.lng.toFixed(6) : o.address;
    return 'https://www.google.com/maps/search/?api=1&query=' + encodeURIComponent(q);
  }
  function itemCount(o) { return (o.items || []).reduce(function (n, i) { return n + i.qty; }, 0); }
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
  function show(which) {
    $('[data-start]').hidden = which !== 'start';
    $('[data-board]').hidden = which !== 'board';
  }

  // browsers only allow sound after a tap, so each shift starts with one
  $('[data-start-btn]').addEventListener('click', function () {
    try { audio = audio || new (window.AudioContext || window.webkitAudioContext)(); audio.resume(); } catch (e) { audio = null; }
    keepAwake();
    show('board');
    startPolling();
  });
  $('[data-sound]').addEventListener('click', function (e) {
    var btn = e.currentTarget;
    soundOn = !soundOn;
    btn.setAttribute('aria-pressed', soundOn);
    btn.setAttribute('aria-label', soundOn ? 'Sound on' : 'Sound off');
    btn.title = soundOn ? 'Sound on' : 'Sound off';
    btn.querySelector('use').setAttribute('href', soundOn ? '#i-sound' : '#i-mute');
    if (soundOn) chime();
  });

  // ------------------------------------------------------------------ the cards
  var orders = [], seen = null, lastStatus = null, poller = null, ticker = null;
  var loaded = false;   // until the first orders arrive, the page's grey placeholders stay
  // order id -> the stage it's being moved to, while that's saving. Kept here rather than on the
  // button, because the board redraws every few seconds: the spinner has to survive that.
  var pending = {};
  var query = '', openId = null;
  var drawer = $('[data-drawer]');

  function byId(id) { for (var i = 0; i < orders.length; i++) if (orders[i].id === id) return orders[i]; return null; }

  function matches(o) {
    if (!query) return true;
    var q = query.toLowerCase().replace(/^#/, ''), digits = q.replace(/[^0-9]/g, '');
    if (String(o.id) === q || String(o.id).indexOf(q) === 0 && /^\d+$/.test(q)) return true;
    if (String(o.customer_name).toLowerCase().indexOf(q) !== -1) return true;
    return digits.length >= 3 && o.phone && String(o.phone).replace(/[^0-9]/g, '').indexOf(digits) !== -1;
  }

  // the status, in words, as a soft pill
  function pill(o) {
    var word = isFinished(o) ? finishedWord(o) : VIEW === 'kitchen' ? KITCHEN_WORD[o.status] : S.STAGE[o.status];
    return '<span class="pill pill--' + o.status + '">' + esc(word) + '</span>';
  }
  var KITCHEN_WORD = { confirmed: 'To cook', preparing: 'Cooking', ready: 'Ready to go' };

  // the first dish with a photo; an order of drinks only (they have none) goes without
  function photo(o) {
    var withPhoto = (o.items || []).filter(function (i) { return i.photo; });
    if (!withPhoto.length) return '';
    var lines = (o.items || []).length;
    return '<div class="oc__photo"><img src="' + esc(withPhoto[0].photo) + '" alt="" loading="lazy" decoding="async">' +
      (lines > 1 ? '<span class="oc__more">+' + (lines - 1) + '</span>' : '') + '</div>';
  }

  function since(o) { return VIEW === 'orders' ? o.created_at : stageSince(o); }
  function ageLine(o) {
    if (isFinished(o)) return clock(o.updated_at);
    var t = since(o), isLate = late(o);
    return '<span class="oc__age' + (isLate ? ' is-late' : '') + '" data-age="' + esc(t) + '" title="' + (VIEW === 'orders' ? 'Ordered' : 'At this stage since') + ' ' + clock(t) + '">' +
      icon('clock') + '<span>' + (mins(t) < 1 ? 'Just now' : ago(t) + ' ago') + '</span>' + (isLate ? '<b>Late</b>' : '') + '</span>';
  }

  // a button that moves the order on; while a move of this order is saving, every such button
  // is off and the one that was tapped shows a spinner
  function moveButton(o, cls, to, label) {
    var saving = pending[o.id], on = saving === to;
    return '<button class="sbtn' + (cls ? ' ' + cls : '') + (on ? ' is-busy' : '') + '" type="button" ' +
      (to === 'cancelled' ? 'data-cancel' : 'data-to="' + to + '"') + (saving ? ' disabled' : '') + (on ? ' aria-busy="true"' : '') + '>' +
      (on ? '<span class="spinner" aria-hidden="true"></span>' : '') + label + '</button>';
  }

  // the card's buttons: the next stage (dark), cancel (outlined) when allowed; finished orders show how they ended
  function actions(o) {
    if (isFinished(o)) {
      return '<div class="oc__actions"><span class="oc__done oc__done--' + o.status + '">' + (o.status === 'cancelled' ? icon('close') : icon('check')) + finishedWord(o) + '</span></div>';
    }
    var n = next(o), out = '';
    if (n && can(o, n[0])) out += moveButton(o, 'sbtn--primary', n[0], n[1]);
    if (VIEW === 'deliveries') {
      out += '<div class="oc__pair">' +
        (o.phone ? '<a class="sbtn" href="' + telLink(o) + '">' + icon('phone') + 'Call</a>' : '') +
        (o.lat != null || o.address ? '<a class="sbtn" href="' + mapUrl(o) + '" target="_blank" rel="noopener">' + icon('pin') + 'Map</a>' : '') +
      '</div>';
    } else if (can(o, 'cancelled') && VIEW === 'orders') {
      out += moveButton(o, '', 'cancelled', 'Cancel order');
    }
    return out ? '<div class="oc__actions">' + out + '</div>' : '';
  }

  // where a delivery is going (the Collection tag already says the rest)
  function where(o) {
    if (o.fulfilment !== 'delivery' || o.address == null) return '';
    return '<p class="oc__where">' + icon('pin') + '<span>' + (o.address ? esc(o.address) : 'No address typed: use the map pin') + '</span></p>';
  }

  // one order, the same card on every board; the kitchen's has no prices or customer details
  function card(o) {
    var count = itemCount(o);
    var cls = 'oc oc--' + VIEW + (late(o) && !isFinished(o) ? ' oc--late' : '') + (seen && !seen[o.id] ? ' oc--fresh' : '') + (isFinished(o) ? ' oc--finished' : '');
    return '<article class="' + cls + '" data-id="' + o.id + '">' +
      '<header class="oc__head"><h3 class="oc__no">#' + o.id + '</h3>' + pill(o) +
        '<button class="icon-btn oc__open" type="button" data-open aria-label="Order ' + o.id + ' in full">' + icon('more') + '</button></header>' +
      '<div class="oc__chips">' + chips(o) + '</div>' +
      '<div class="oc__who"><span class="avatar" aria-hidden="true">' + esc(String(o.customer_name || '?').charAt(0).toUpperCase()) + '</span>' +
        '<span><b>' + esc(o.customer_name) + '</b>' + ageLine(o) + '</span></div>' +
      '<div class="oc__body">' + photo(o) + '<div class="oc__list">' +
        '<p class="oc__count">' + count + ' item' + (count === 1 ? '' : 's') + '</p>' +
        '<ul class="oc__items">' + (o.items || []).map(function (i) { return '<li><b>' + i.qty + 'x</b> ' + esc(i.name) + '</li>'; }).join('') + '</ul>' +
      '</div></div>' +
      (o.notes ? '<p class="oc__note">' + esc(o.notes) + '</p>' : '') +
      (VIEW === 'kitchen' ? '' : where(o) + '<p class="oc__total"><span>Total</span><b>' + money(o.total) + '</b></p>') +
      actions(o) +
    '</article>';
  }

  // the whole order, in the side panel
  function detail(o) {
    var n = next(o), b = back(o);
    var events = (o.events || []).map(function (e) {
      return '<li><span>' + esc(eventWord(e, o)) + (e.by ? ' · ' + esc(e.by) : '') + '</span><time>' + clock(e.at) + '</time></li>';
    }).join('');
    return '<div data-id="' + o.id + '">' +
      '<p class="d-status">' + pill(o) + chips(o) + '</p>' +
      '<p class="d-when">Ordered ' + clock(o.created_at) + ' (' + (mins(o.created_at) < 1 ? 'just now' : ago(o.created_at) + ' ago') + ') · ' +
        (o.wanted_time ? 'wanted for <b>' + esc(o.wanted_time) + '</b>' : 'as soon as possible') + '</p>' +
      '<ul class="d-items">' + (o.items || []).map(function (i) { return '<li><span><b>' + i.qty + '×</b> ' + esc(i.name) + '</span><span>' + money(i.qty * i.price) + '</span></li>'; }).join('') + '</ul>' +
      '<dl class="d-totals"><dt>Subtotal</dt><dd>' + money(o.subtotal) + '</dd>' +
        (o.fulfilment === 'delivery' ? '<dt>Delivery</dt><dd>' + money(o.delivery_fee) + '</dd>' : '') +
        '<dt class="grand">Total</dt><dd class="grand">' + money(o.total) + '</dd></dl>' +
      (o.notes ? '<p class="oc__note oc__note--full"><b>Note:</b> ' + esc(o.notes) + '</p>' : '') +
      '<h3>Customer</h3>' +
      '<p class="d-who"><strong>' + esc(o.customer_name) + '</strong>' + (o.phone ? '<br><a href="' + telLink(o) + '">' + esc(o.phone) + '</a>' : '') + '</p>' +
      (o.fulfilment === 'delivery' && o.address != null
        ? '<p class="d-who">' + (o.address ? esc(o.address) : '<i>No address typed: use the map pin</i>') +
          (o.lat != null ? '<br><a href="' + mapUrl(o) + '" target="_blank" rel="noopener">Open map pin (accurate to ' + o.location_accuracy + ' m)</a>' : '') + '</p>'
        : '') +
      '<h3>History</h3><ol class="d-history">' + events + '</ol>' +
      '<div class="d-actions">' +
        (n && can(o, n[0]) ? moveButton(o, 'sbtn--primary', n[0], n[1]) : '') +
        (can(o, b) ? moveButton(o, '', b, o.status === 'cancelled' ? 'Restore order' : isFinished(o) ? 'Reopen' : 'Back a step') : '') +
        (can(o, 'cancelled') ? moveButton(o, 'sbtn--danger', 'cancelled', 'Cancel order') : '') +
      '</div></div>';
  }

  function openOrder(id) {
    var o = byId(id); if (!o) return;
    openId = id;
    $('[data-d-title]').textContent = 'Order #' + o.id;
    $('[data-d-body]').innerHTML = detail(o);
    if (!drawer.open) drawer.showModal();
  }
  drawer.addEventListener('close', function () { openId = null; });

  // ------------------------------------------------------------------ drawing the board
  var STAGES = ['new', 'confirmed', 'preparing', 'ready', 'out_for_delivery'];
  var TAB_KEY = 'se-board-tab-' + VIEW;
  var tab = sessionStorage.getItem(TAB_KEY) || 'all';
  if (!document.querySelector('[data-tab="' + tab + '"]')) tab = 'all';

  // this board's own stages, from its tabs: All means all of these, never another board's
  var MINE = [].map.call(document.querySelectorAll('[data-tab]'), function (b) { return b.dataset.tab; })
    .filter(function (k) { return k !== 'all' && k !== 'finished'; });
  function inTab(o, key) {
    if (key === 'finished') return isFinished(o);
    if (key === 'all') return MINE.indexOf(o.status) !== -1;
    return o.status === key;
  }

  // average minutes from confirmed to ready, over today's orders that got that far
  function prepMinutes(list) {
    var spans = list.map(function (o) {
      var c = null, r = null;
      (o.events || []).forEach(function (e) { if (e.status === 'confirmed' && !c) c = e.at; if (e.status === 'ready' && !r) r = e.at; });
      return c && r ? (new Date(r) - new Date(c)) / 60000 : null;
    }).filter(function (m) { return m != null && m >= 0; });
    return spans.length ? Math.round(spans.reduce(function (a, b) { return a + b; }, 0) / spans.length) : null;
  }

  // the figures across the top: today so far, for this board
  function stats(mine) {
    var n = function (key) { return mine.filter(function (o) { return inTab(o, key); }).length; };
    var prep = prepMinutes(mine);
    var cards = {
      orders: [
        ['orders', 'Orders today', mine.filter(function (o) { return o.status !== 'cancelled'; }).length],
        ['bell', 'Waiting to confirm', n('new')],
        ['kitchen', 'In the kitchen', n('confirmed') + n('preparing')],
        ['check', 'Ready', n('ready')],
        ['deliveries', 'On the road', n('out_for_delivery')],
        ['clock', 'Average prep', prep == null ? '–' : prep + '<small> min</small>']
      ],
      kitchen: [
        ['orders', 'To cook', n('confirmed')],
        ['kitchen', 'Cooking', n('preparing')],
        ['check', 'Ready to go', n('ready')],
        ['clock', 'Average prep', prep == null ? '–' : prep + '<small> min</small>']
      ],
      deliveries: [
        ['orders', 'To pick up', n('ready')],
        ['deliveries', 'On the road', n('out_for_delivery')],
        ['check', 'Delivered today', mine.filter(function (o) { return o.status === 'completed'; }).length]
      ]
    }[VIEW];
    return cards.map(function (c) {
      return '<li class="bstat"><span class="bstat__label"><span class="bstat__icon" aria-hidden="true">' + icon(c[0]) + '</span>' + c[1] + '</span><b class="bstat__n">' + c[2] + '</b></li>';
    }).join('');
  }

  var EMPTY = {
    all: { orders: 'No orders in progress. New ones appear here as they come in.', kitchen: 'Nothing to cook right now.', deliveries: 'No deliveries waiting.' },
    finished: { orders: 'Nothing finished yet today.', deliveries: 'Nothing delivered yet today.' }
  };

  function draw() {
    if (!loaded) {
      document.querySelectorAll('[data-tab]').forEach(function (b) { b.setAttribute('aria-pressed', String(b.dataset.tab === tab)); });
      return;
    }
    var mine = orders.filter(view.keep);
    var active = mine.filter(function (o) { return !isFinished(o); });

    $('[data-stats]').innerHTML = stats(mine);
    document.querySelectorAll('[data-tab]').forEach(function (b) {
      var k = b.dataset.tab, count = mine.filter(function (o) { return inTab(o, k) && matches(o); }).length;
      b.querySelector('[data-n]').textContent = count ? '(' + count + ')' : '';
      b.setAttribute('aria-pressed', String(k === tab));
      b.classList.toggle('btab--alert', k === view.alertOn && count > 0);
    });

    var shown = mine.filter(function (o) { return inTab(o, tab) && matches(o); });
    if (tab === 'finished') shown.sort(function (a, b) { return new Date(b.updated_at) - new Date(a.updated_at); });
    // the earliest stage first (it needs a hand soonest), then whoever has waited longest
    else shown.sort(function (a, b) { return STAGES.indexOf(a.status) - STAGES.indexOf(b.status) || new Date(since(a)) - new Date(since(b)); });
    $('[data-list]').innerHTML = shown.length ? shown.map(card).join('')
      : '<p class="ogrid__empty">' + (query ? 'No orders match “' + esc(query) + '”.' : (EMPTY[tab] || {})[VIEW] || 'Nothing here right now.') + '</p>';

    if (openId !== null && drawer.open) {
      var o = byId(openId);
      if (o) $('[data-d-body]').innerHTML = detail(o);
    }

    // alerts: on Orders, a chime that repeats while anything is New; elsewhere, one per arrival
    var waiting = active.filter(function (o) { return o.status === view.alertOn; });
    if (view.repeat) alerting(waiting.length > 0);
    else if (lastStatus && waiting.some(function (o) { return lastStatus[o.id] !== view.alertOn; })) chime();
    document.title = (waiting.length ? '(' + waiting.length + ') ' + view.waiting + ' · ' : '') + document.title.replace(/^\(\d+\) [^·]+· /, '');

    seen = {}; lastStatus = {};
    orders.forEach(function (o) { seen[o.id] = true; lastStatus[o.id] = o.status; });
  }

  document.querySelectorAll('[data-tab]').forEach(function (b) {
    b.addEventListener('click', function () {
      tab = b.dataset.tab; sessionStorage.setItem(TAB_KEY, tab); draw();
    });
  });

  function startOfToday() { var d = new Date(); d.setHours(0, 0, 0, 0); return d.toISOString(); }

  // one request at a time. Asked again while one is on its way (a poll, or a change just saved),
  // another follows straight after it, and the older answer is dropped unshown: it may be from
  // before the change.
  var inflight = null, queued = null;
  function load() {
    if (inflight) {
      if (!queued) queued = inflight.then(function () { queued = null; return load(); });
      return queued;
    }
    inflight = fetch(ORDERS_URL + '?since=' + encodeURIComponent(startOfToday()), { headers: { Accept: 'application/json' } })
      .then(function (res) {
        if (res.status === 401 || res.status === 403) { S.signedOut(); return; }
        if (!res.ok) throw new Error('http_' + res.status);
        return res.json().then(function (data) {
          live('up');
          if (queued) return;
          orders = data.orders || [];
          loaded = true;
          draw();
        });
      })
      .catch(function () { live('down'); })
      .then(function () { inflight = null; });
    return inflight;
  }

  function live(state) {
    var el = $('[data-live]');
    el.className = 'live live--' + state;
    el.textContent = state === 'up' ? 'Live' : state === 'down' ? 'Reconnecting…' : 'Connecting…';
  }

  function startPolling() {
    load();
    poller = setInterval(load, POLL_MS);
    // the ages and "late" marks move on between loads
    ticker = setInterval(function () {
      draw();
    }, 30000);
  }

  // ------------------------------------------------------------------ search, panels
  $('[data-find]').addEventListener('input', function (e) { query = e.target.value.trim(); draw(); });
  document.querySelectorAll('dialog').forEach(function (d) {
    d.querySelector('[data-close]').addEventListener('click', function () { d.close(); });
    d.addEventListener('click', function (e) { if (e.target === d) d.close(); });  // tap outside to close
  });

  // ------------------------------------------------------------------ moving orders along
  document.addEventListener('click', function (e) {
    var act = e.target.closest('[data-to], [data-cancel]');
    var el = e.target.closest('[data-id]');
    if (!el) return;
    var id = Number(el.dataset.id);
    if (!act) {
      // the card's menu button, or anywhere on the card that isn't a button or link, opens the order
      if (e.target.closest('[data-open]') || (e.target.closest('.oc') && !e.target.closest('a, button'))) openOrder(id);
      return;
    }
    var to = act.hasAttribute('data-cancel') ? 'cancelled' : act.dataset.to;
    if (pending[id]) return;
    if (to === 'cancelled' && !window.confirm('Cancel order #' + id + '? The customer will see it as cancelled on their tracking page.')) return;
    pending[id] = to;
    draw();
    var done = function () { delete pending[id]; draw(); };
    S.post(MOVE_URL.replace('/0/', '/' + id + '/'), { status: to }).then(function (r) {
      if (r.ok) {
        // the answer is the order as it is now: show it straight away, then catch up on the rest
        var i = orders.indexOf(byId(id));
        if (i !== -1 && r.body.order) orders[i] = r.body.order;
        done();
        return load();
      }
      if (r.body.error === 'not_allowed') {
        // someone else moved it on meanwhile: show the board as it is now
        S.toast('Order #' + id + ' has just been changed by someone else. The board is up to date again.');
        return load().then(done);
      }
      throw new Error(r.body.error || 'http_' + r.status);
    }).catch(function () {
      done();
      S.toast('Couldn\'t update order #' + id + '. Check the connection and try again.');
    });
  });

  document.addEventListener('visibilitychange', function () {
    if (!document.hidden && !$('[data-board]').hidden) { keepAwake(); load(); }
  });

  // ------------------------------------------------------------------ start
  show('start');
  $('[data-start-btn]').focus();
})();
