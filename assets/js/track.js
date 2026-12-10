/* Sir Edward's: the customer's tracking page (/track/, templates/track.html).
   An order opens from its private link (/track/?o=<token>), from this browser's last order,
   or from the form: order number plus the phone number it was placed with (both must match).
   Once open, the page asks the site for the order (GET /api/orders/<token>/) every 15 seconds
   until it is delivered, collected or cancelled. */
(function () {
  var POLL_MS = 15000;
  var LAST = 'siredwards-last-order';
  var $ = function (sel) { return document.querySelector(sel); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); };
  var money = function (n) { return '$' + Number(n).toFixed(2); };
  var clock = function (iso) { return new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }); };
  var isToken = function (t) { return !!t && /^[0-9a-f-]{36}$/i.test(t); };
  var calm = !Element.prototype.animate || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  var EASE = 'cubic-bezier(.22, 1, .36, 1)';

  // the orders API (orders/views.py): resolves with the JSON body, or null for 404 (no such order);
  // rejects when the site can't be reached or answers with another error
  function api(url, body) {
    var opts = { headers: { Accept: 'application/json' } };
    if (body) {
      var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);  // Django's CSRF token, set by this page
      opts.method = 'POST';
      opts.headers['Content-Type'] = 'application/json';
      opts.headers['X-CSRFToken'] = m ? decodeURIComponent(m[1]) : '';
      opts.body = JSON.stringify(body);
    }
    return fetch(url, opts).then(function (res) {
      if (res.status === 404) return null;
      if (!res.ok) throw new Error('http_' + res.status);
      return res.json();
    });
  }

  function show(which) {
    $('[data-loading]').hidden = which !== 'loading';
    $('[data-lookup]').hidden = which !== 'lookup';
    $('[data-order]').hidden = which !== 'order';
  }

  // ------------------------------------------------------------------ finding an order by number and phone
  var token = null, timer = null, done = false, lastStatus = null;
  var form = $('[data-lookup-form]'), formBtn = form.querySelector('button');

  function lookup(note) {
    clearTimeout(timer); token = null; lastStatus = null;
    document.title = 'Track Your Order | Sir Edward\'s Restaurant';
    history.replaceState(null, '', location.pathname);
    var n = $('[data-lookup-note]'); n.textContent = note || ''; n.hidden = !note;
    $('[data-lookup-error]').hidden = true;
    show('lookup');
  }
  function lookupError(msg) { var e = $('[data-lookup-error]'); e.textContent = msg; e.hidden = false; }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var number = form.number.value.replace(/[^0-9]/g, ''), phone = form.phone.value.trim();
    if (!number) { form.number.focus(); lookupError('Enter your order number. It\'s the number after the # sign, like 1042.'); return; }
    if (phone.replace(/[^0-9]/g, '').length < 7) { form.phone.focus(); lookupError('Enter the phone number you ordered with.'); return; }
    formBtn.disabled = true; formBtn.textContent = 'Looking…';
    api('/api/orders/find/', { number: Number(number), phone: phone }).then(function (found) {
      formBtn.disabled = false; formBtn.textContent = 'Track order';
      if (!found) { lookupError('We couldn\'t find an order with that number and phone number in the last 7 days. Check both and try again, or call us.'); return; }
      open(found.token);
    }).catch(function () {
      formBtn.disabled = false; formBtn.textContent = 'Track order';
      lookupError('We can\'t reach our ordering system right now. Please try again in a minute.');
    });
  });

  $('[data-other]').addEventListener('click', function () { lookup(''); form.number.value = ''; form.number.focus(); });

  // ------------------------------------------------------------------ showing an order
  function steps(how) {
    return how === 'delivery'
      ? [['new', 'Received'], ['confirmed', 'Confirmed'], ['preparing', 'Being prepared'], ['ready', 'Ready'], ['out_for_delivery', 'On its way'], ['completed', 'Delivered']]
      : [['new', 'Received'], ['confirmed', 'Confirmed'], ['preparing', 'Being prepared'], ['ready', 'Ready for collection'], ['completed', 'Collected']];
  }
  function words(o) {
    var name = o.name ? o.name.split(' ')[0] : '';
    switch (o.status) {
      case 'new': return ['Thanks' + (name ? ', ' + name : '') + '.', 'We\'ve got your order and will call you shortly to confirm it.'];
      case 'confirmed': return ['Confirmed.', 'Your order is going to the kitchen.'];
      case 'preparing': return ['Being prepared.', 'The kitchen is cooking your order.'];
      case 'ready': return o.how === 'delivery' ? ['Ready.', 'Your order will leave with a driver shortly.'] : ['Ready for collection.', 'Come and collect it from the restaurant.'];
      case 'out_for_delivery': return ['On its way.', 'Your order is with the driver.'];
      case 'completed': return [o.how === 'delivery' ? 'Delivered.' : 'Collected.', 'Enjoy your meal, and thank you for ordering from Sir Edward\'s.'];
      case 'cancelled': return ['Cancelled.', 'This order has been cancelled. If that\'s unexpected, please call us.'];
    }
    return ['', ''];
  }

  function draw(o) {
    show('order');
    document.title = 'Order ' + o.number + ' | Sir Edward\'s Restaurant';
    $('[data-number]').textContent = '#' + o.number;
    $('[data-number-again]').textContent = '#' + o.number;
    var w = words(o);
    $('[data-headline]').textContent = w[0];
    $('[data-lead]').textContent = w[1];

    // when each stage happened (the latest time, in case staff moved it back and forward)
    var at = {};
    (o.events || []).forEach(function (e) { at[e.status] = e.at; });
    var list = steps(o.how), cur = -1;
    list.forEach(function (s, i) { if (s[0] === o.status) cur = i; });
    var was = -1;
    list.forEach(function (s, i) { if (s[0] === lastStatus) was = i; });
    var stepsEl = $('[data-steps]');
    stepsEl.hidden = o.status === 'cancelled';
    stepsEl.innerHTML = list.map(function (s, i) {
      var state = i < cur ? 'done' : i === cur ? 'now' : 'next';
      return '<li class="step step--' + state + '"' + (state === 'now' ? ' aria-current="step"' : '') + '>' +
        '<span class="step__dot" aria-hidden="true">' + (state === 'done' || (state === 'now' && o.status === 'completed') ? '<svg><use href="#i-check"/></svg>' : '') + '</span>' +
        '<span class="step__name">' + s[1] + '</span>' +
        (state !== 'next' && at[s[0]] ? '<span class="step__time">' + clock(at[s[0]]) + '</span>' : '') + '</li>';
    }).join('');
    // the stages reached since the page last looked fill in one after another: all of them when
    // the order first opens, only the new ones when its status moves on
    if (lastStatus === null) fill(stepsEl, 0, cur);
    else if (cur > was && was >= 0) fill(stepsEl, was, cur);

    $('[data-items]').innerHTML = (o.items || []).map(function (i) {
      return '<li><span>' + i.qty + ' × ' + esc(i.name) + '</span><span>' + money(i.qty * i.price) + '</span></li>';
    }).join('');
    $('[data-totals]').innerHTML =
      '<dt>Subtotal</dt><dd>' + money(o.subtotal) + '</dd>' +
      (o.how === 'delivery' ? '<dt>Delivery</dt><dd>' + money(o.delivery_fee) + '</dd>' : '') +
      '<dt class="grand">Total</dt><dd class="grand">' + money(o.total) + '</dd>';
    $('[data-facts]').innerHTML =
      (o.how === 'delivery'
        ? '<dt>Delivering to</dt><dd>' + (o.address ? esc(o.address) : '') + (o.has_location ? (o.address ? '<br>' : '') + 'The location you shared' : '') + '</dd>'
        : '<dt>Collecting from</dt><dd>Sir Edward\'s Restaurant</dd>') +
      '<dt>When</dt><dd>' + (o.time ? 'For ' + esc(o.time) : 'As soon as possible') + '</dd>' +
      '<dt>Ordered at</dt><dd>' + clock(o.created_at) + '</dd>';

    done = o.status === 'completed' || o.status === 'cancelled';
    $('[data-updated]').textContent = done ? '' : 'This page updates by itself. Last checked ' + clock(new Date().toISOString()) + '.';
    lastStatus = o.status;
  }

  // each dot fills, then the line below it grows down to the next one
  function fill(stepsEl, from, to) {
    if (calm || to < 0) return;
    var items = stepsEl.children, STEP = 280;
    for (var i = from; i <= to; i++) {
      var at = (i - from) * STEP;
      items[i].querySelector('.step__dot').animate(
        [{ backgroundColor: '#0f0d0c', borderColor: '#2c2622', transform: 'scale(.8)' }, { transform: 'scale(1.12)', offset: .6 }, {}],
        { duration: 420, delay: at, easing: EASE, fill: 'backwards' });
      if (i < to) items[i].animate([{ backgroundSize: '100% 0%' }, { backgroundSize: '100% 100%' }],
        { duration: STEP, delay: at + 180, easing: 'linear', fill: 'backwards', pseudoElement: '::after' });
    }
  }

  function load() {
    clearTimeout(timer);
    var asked = token;
    api('/api/orders/' + encodeURIComponent(asked) + '/').then(function (o) {
      if (asked !== token) return;  // switched to another order meanwhile
      if (!o) { lookup('That tracking link didn\'t work. Find your order with its number and phone number instead.'); return; }
      draw(o);
      if (!done) timer = setTimeout(load, POLL_MS);
    }).catch(function () {
      if (asked !== token) return;
      if (lastStatus === null) $('[data-loading] h1').textContent = 'We can\'t reach our ordering system right now. Trying again…';
      else $('[data-updated]').textContent = 'We can\'t reach our ordering system right now. Trying again…';
      timer = setTimeout(load, POLL_MS);
    });
  }

  function open(t) {
    token = t; lastStatus = null; done = false;
    history.replaceState(null, '', '?o=' + encodeURIComponent(t));
    try { localStorage.setItem(LAST, t); } catch (e) {}
    $('[data-loading] h1').textContent = 'Finding your order…';
    show('loading');
    load();
  }

  // check straight away when the customer comes back to the page
  document.addEventListener('visibilitychange', function () { if (!document.hidden && token && !done) load(); });

  // ------------------------------------------------------------------ start
  var fromLink = new URLSearchParams(location.search).get('o');
  var saved = null;
  try { saved = localStorage.getItem(LAST); } catch (e) {}
  if (isToken(fromLink)) open(fromLink);
  else if (fromLink) lookup('That tracking link didn\'t work. Find your order with its number and phone number instead.');
  else if (isToken(saved)) open(saved);
  else lookup('');
})();
