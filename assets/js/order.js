/* Sir Edward's: online ordering on the menu page.
   The order is kept in this browser (localStorage) until it is placed. Placing it sends it
   to the site (POST /api/orders/, orders/views.py), which works out the prices again from the
   menu, and takes the guest to their tracking page (/track/). */
(function () {
  var KEY = 'siredwards-order';

  var dishes = {};
  document.querySelectorAll('[data-dish]').forEach(function (el) {
    dishes[el.dataset.id] = { name: el.dataset.name, price: parseFloat(el.dataset.price), el: el };
  });

  var order = {};
  try { order = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { order = {}; }
  Object.keys(order).forEach(function (id) { if (!dishes[id] || !(order[id] > 0)) delete order[id]; });

  var cart = document.getElementById('cart');
  // the delivery fee set in the admin (Orders > Shop settings), written into the page
  var DELIVERY_FEE = parseFloat(cart.dataset.deliveryFee) || 0;
  var $ = function (sel) { return cart.querySelector(sel); };
  var money = function (n) { return '$' + n.toFixed(2); };
  var how = function () { return cart.querySelector('input[name="how"]:checked').value; };

  // a little movement when the order changes (none for visitors who ask for less motion)
  var calm = !Element.prototype.animate || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  var EASE = 'cubic-bezier(.22, 1, .36, 1)';

  function save() { try { localStorage.setItem(KEY, JSON.stringify(order)); } catch (e) {} }

  function stepper(id, name) {
    var q = order[id];
    return '<span class="qty" role="group" aria-label="' + name + ' quantity">' +
      '<button type="button" data-dec="' + id + '" aria-label="Remove one ' + name + '"><svg aria-hidden="true"><use href="#i-minus"/></svg></button>' +
      '<output aria-live="polite">' + q + '</output>' +
      '<button type="button" data-inc="' + id + '" aria-label="Add one more ' + name + '"><svg aria-hidden="true"><use href="#i-plus"/></svg></button></span>';
  }

  function totals() {
    var count = 0, sub = 0;
    Object.keys(order).forEach(function (id) { count += order[id]; sub += order[id] * dishes[id].price; });
    var fee = count && how() === 'delivery' ? DELIVERY_FEE : 0;
    return { count: count, sub: sub, fee: fee, total: sub + fee };
  }

  function render(focusId, focusWhich) {
    // the control on each dish
    Object.keys(dishes).forEach(function (id) {
      var d = dishes[id], ctl = d.el.querySelector('[data-ctl]');
      ctl.innerHTML = order[id]
        ? stepper(id, d.name)
        : '<button class="add" type="button" data-inc="' + id + '" aria-label="Add ' + d.name + ' to your order"><svg aria-hidden="true"><use href="#i-plus"/></svg></button>';
    });
    // the order panel
    var t = totals();
    $('[data-empty]').hidden = t.count > 0;
    $('[data-filled]').hidden = t.count === 0;
    $('[data-lines]').innerHTML = Object.keys(order).map(function (id) {
      var d = dishes[id];
      return '<li class="cart__line"><h3>' + d.name + '</h3>' + stepper(id, d.name) +
        '<small>' + money(d.price) + ' each · ' + money(d.price * order[id]) + '</small></li>';
    }).join('');
    $('[data-sub]').textContent = money(t.sub);
    $('[data-fee]').textContent = t.fee ? money(t.fee) : 'Free';
    cart.querySelectorAll('[data-total]').forEach(function (el) { el.textContent = money(t.total); });
    // the header badge and the floating bar
    document.querySelectorAll('[data-count]').forEach(function (el) { el.textContent = t.count || ''; });
    var bar = document.querySelector('.orderbar');
    bar.hidden = t.count === 0 || cart.open;
    bar.querySelector('[data-bar]').textContent = t.count + (t.count === 1 ? ' item · ' : ' items · ') + money(t.total);
    // keep keyboard focus on the control that was pressed
    if (focusId) {
      var scope = cart.open ? cart : dishes[focusId].el;
      var next = scope.querySelector('[data-' + focusWhich + '="' + focusId + '"]') || scope.querySelector('[data-inc="' + focusId + '"]');
      if (next) next.focus();
      feedback(focusId, focusWhich, scope);
    }
  }

  // the first add grows the quantity control in from the + button; after that the number ticks
  // up or down, and every add gives the order badge in the header a small bump
  function feedback(id, which, scope) {
    if (calm) return;
    var up = which === 'inc';
    var inc = scope.querySelector('[data-inc="' + id + '"]');
    var qty = inc && inc.closest('.qty');
    if (!qty) return;
    if (up && order[id] === 1 && !cart.open) {
      qty.animate([{ opacity: 0, transform: 'scale(.6)' }, { opacity: 1, transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.34, 1.56, .64, 1)' });
    } else {
      qty.querySelector('output').animate([{ opacity: 0, transform: 'translateY(' + (up ? 7 : -7) + 'px)' }, { opacity: 1, transform: 'none' }], { duration: 280, easing: EASE });
    }
    if (up) document.querySelectorAll('[data-count]').forEach(function (b) {
      b.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.35)' }, { transform: 'scale(1)' }], { duration: 450, easing: EASE });
    });
  }

  document.addEventListener('click', function (e) {
    var inc = e.target.closest('[data-inc]'), dec = e.target.closest('[data-dec]');
    if (inc) { var i = inc.dataset.inc; order[i] = (order[i] || 0) + 1; save(); render(i, 'inc'); }
    if (dec) { var j = dec.dataset.dec; order[j] = (order[j] || 0) - 1; if (order[j] <= 0) delete order[j]; save(); render(j, 'dec'); }
    if (e.target.closest('[data-cart]')) { cart.showModal(); render(); }
    // header 'Order now': check out when there is an order, otherwise go to the dishes
    if (e.target.closest('[data-order-now]')) {
      if (totals().count) { cart.showModal(); render(); }
      else document.getElementById('order').scrollIntoView({ behavior: 'smooth' });
    }
  });
  cart.querySelector('[data-close]').addEventListener('click', function () { cart.close(); });
  cart.addEventListener('click', function (e) { if (e.target === cart) cart.close(); });
  cart.addEventListener('close', function () { render(); });

  // 'Use my current location': the phone's location goes into the order as a Google Maps
  // link the driver can open. The typed address stays for the flat number, gate code, etc.
  // A location that is exact enough (ACCURATE metres) makes the typed address optional.
  var ACCURATE = 100;
  var loc = null; // { lat, lng, acc }
  var addr = cart.querySelector('[data-address]');
  var addrInput = addr.querySelector('input');
  var locBtn = cart.querySelector('[data-locate]');
  var locLabel = locBtn.querySelector('span');
  var locStatus = cart.querySelector('[data-loc-status]');
  var mapUrl = function (l) { return 'https://www.google.com/maps/search/?api=1&query=' + l.lat.toFixed(6) + ',' + l.lng.toFixed(6); };
  var addrRequired = function () { return how() === 'delivery' && !(loc && loc.acc <= ACCURATE); };

  function showLoc(html) { locStatus.innerHTML = html; locStatus.hidden = !html; addrInput.required = addrRequired(); }

  // the browser only shares a location with a secure (https) page
  if ('geolocation' in navigator && window.isSecureContext) locBtn.hidden = false;

  // A phone's first reading is often rough (Wi-Fi or cell towers) and sharpens as GPS locks on,
  // so keep listening for up to LISTEN_MS, stop as soon as a reading is ACCURATE, else use the best one.
  var LISTEN_MS = 10000;
  var watchId = null, timer = null, best = null;

  function finish(err) {
    if (watchId === null) return;
    navigator.geolocation.clearWatch(watchId); clearTimeout(timer); watchId = null;
    locBtn.disabled = false;
    if (best) {
      loc = best;
      locLabel.textContent = 'Update my location';
      var check = ' <a href="' + mapUrl(loc) + '" target="_blank" rel="noopener">Check it on the map</a> · <button type="button" data-loc-clear>Remove</button>';
      showLoc(loc.acc <= ACCURATE
        ? 'Location added. Add your house or flat number above so the driver finds your door.' + check
        : 'We found you to within about ' + loc.acc + ' m, which isn\'t exact enough on its own. Please type your address too.' + check);
    } else {
      loc = null;
      locLabel.textContent = 'Use my current location';
      showLoc(err && err.code === err.PERMISSION_DENIED
        ? 'Location is turned off for this site. Type your address above, or allow location in your browser settings and try again.'
        : 'We couldn\'t find your location. Type your address above instead.');
    }
  }

  locBtn.addEventListener('click', function () {
    if (watchId !== null) return;
    best = null;
    locBtn.disabled = true; locLabel.textContent = 'Finding your location…';
    watchId = navigator.geolocation.watchPosition(function (p) {
      var acc = Math.round(p.coords.accuracy);
      if (!best || acc < best.acc) best = { lat: p.coords.latitude, lng: p.coords.longitude, acc: acc };
      if (best.acc <= ACCURATE) finish();
      else locLabel.textContent = 'Getting a closer fix… (' + best.acc + ' m)';
    }, function (err) {
      // only a refusal ends it early: a passing error while GPS warms up is waited out
      if (err.code === err.PERMISSION_DENIED) finish(err);
    }, { enableHighAccuracy: true, maximumAge: 0 });
    timer = setTimeout(finish, LISTEN_MS);
  });

  locStatus.addEventListener('click', function (e) {
    if (!e.target.closest('[data-loc-clear]')) return;
    loc = null; locLabel.textContent = 'Use my current location';
    showLoc('');
    locBtn.focus();
  });

  // delivery or collection: the address is asked for only for delivery
  cart.querySelectorAll('input[name="how"]').forEach(function (r) {
    r.addEventListener('change', function () {
      addr.hidden = how() !== 'delivery'; addrInput.required = addrRequired();
      render();
    });
  });

  // send the order to the kitchen (the site works out the prices again from the menu, so the
  // total on the tracking page is the one that counts), then go to its tracking page
  var form = cart.querySelector('[data-checkout]');
  var submit = form.querySelector('button[type="submit"]');
  var sent = cart.querySelector('[data-sent]');
  var telLink = document.querySelector('#contact a[href^="tel:"]');
  var callUs = telLink ? ' call us on <a href="' + telLink.getAttribute('href') + '">' + telLink.textContent + '</a>' : ' call us';
  var problems = {
    missing_name: 'Please add your name.',
    missing_phone: 'Please check your phone number.',
    missing_address: 'Please type your delivery address.',
    unknown_item: 'Something in your order can\'t be ordered online right now. Please refresh the page and try again, or' + callUs + '.',
    too_many_orders: 'We\'ve just had several orders from this phone number. To change an order, please' + callUs + '.'
  };
  function problem(html) { sent.innerHTML = html; sent.hidden = false; sent.classList.add('is-error'); }

  // Django turns away a POST without the CSRF token from its cookie (set by the menu page)
  function csrfToken() {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var bad = Array.prototype.filter.call(form.querySelectorAll('input[required]'), function (i) { return !i.value.trim(); });
    if (bad.length) { bad[0].focus(); bad[0].reportValidity && bad[0].reportValidity(); return; }
    var f = form.elements, del = how() === 'delivery';
    var payload = {
      items: Object.keys(order).map(function (id) { return { id: id, qty: order[id] }; }),
      how: how(),
      name: f.name.value.trim(),
      phone: f.phone.value.trim(),
      address: del ? f.address.value.trim() : '',
      lat: del && loc ? loc.lat : null,
      lng: del && loc ? loc.lng : null,
      acc: del && loc ? loc.acc : null,
      time: f.time.value || null,
      notes: f.notes.value.trim()
    };
    var label = submit.innerHTML;
    submit.disabled = true; submit.textContent = 'Placing your order…';
    sent.hidden = true; sent.classList.remove('is-error');
    fetch('/api/orders/', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: JSON.stringify(payload)
    }).then(function (res) {
      // 201 {number, token}, or 400 {error: 'missing_name'} and the like
      return res.json().catch(function () { return {}; }).then(function (body) {
        if (!res.ok || !body.token) throw new Error(body.error || 'http_' + res.status);
        return body;
      });
    }).then(function (placed) {
      order = {}; save();
      try { localStorage.setItem('siredwards-last-order', placed.token); } catch (err) {}
      window.location.href = '/track/?o=' + encodeURIComponent(placed.token);
    }).catch(function (err) {
      submit.disabled = false; submit.innerHTML = label; render();
      problem(problems[err && err.message] || 'We couldn\'t place your order. Please try again, or' + callUs + '.');
    });
  });

  render();
})();
