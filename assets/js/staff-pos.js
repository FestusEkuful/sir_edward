/* Sir Edward's: New order (templates/staff/new_order.html). Front of house builds a phone or
   walk-in order: tap a dish to add it, adjust in the order panel, fill in who it's for, place it.
   Prices shown here are for the person taking the order; the server prices it again from the menu
   (orders/services.py place_staff_order), so what's charged is always the menu price.
   The order being built is kept in this tab's sessionStorage, so a reload doesn't lose it.
   Along the top, the orders in progress (refreshed every 15 seconds), to answer "is mine ready?". */
(function () {
  var S = window.Staff, $ = S.$, esc = S.esc, money = S.money, icon = S.icon;
  var MAX_QTY = 20, MAX_LINES = 30, QUEUE_MS = 15000, SAVE_KEY = 'se-new-order';
  var body = document.body.dataset;
  var FEE = Number(body.deliveryFee);
  var MENU = JSON.parse($('#menu-data').textContent);
  var byId = {};
  MENU.forEach(function (item) { byId[item.id] = item; });

  var form = $('[data-form]');
  var cart = {};          // {item id: quantity}, in the order they were added
  var category = '', query = '';

  function field(name) { return form.elements[name]; }
  function channel() { return form.querySelector('input[name=channel]:checked').value; }
  function how() { return form.querySelector('input[name=how]:checked').value; }
  // can this item go in this kind of order right now?
  function sellable(item) { return item.available && (!item.walk_in_only || channel() === 'walk_in'); }

  // ------------------------------------------------------------------ the menu
  function drawMenu() {
    var q = query.toLowerCase();
    var shown = MENU.filter(function (item) {
      return (!category || item.category === category) && (!q || item.name.toLowerCase().indexOf(q) !== -1);
    });
    $('[data-grid]').innerHTML = shown.map(function (item) {
      var qty = cart[item.id] || 0, ok = sellable(item);
      var why = !item.available ? 'Sold out' : !ok ? 'Walk-in only' : '';
      // a dish with a photo shows it; drinks have none, so theirs is a short tile of words only
      var badges = (qty ? '<span class="dish__qty">' + qty + '</span>' : '') + (why ? '<span class="dish__why">' + why + '</span>' : '');
      return '<button class="dish' + (qty ? ' dish--in' : '') + (item.photo ? '' : ' dish--text') + '" type="button" data-add="' + esc(item.id) + '"' + (ok ? '' : ' disabled') +
        ' aria-label="Add ' + esc(item.name) + ', ' + money(item.price) + (qty ? ' (' + qty + ' in the order)' : '') + (why ? ': ' + why : '') + '">' +
        (item.photo ? '<span class="dish__photo"><img src="' + esc(item.photo) + '" alt="" loading="lazy">' + badges + '</span>' : badges) +
        '<span class="dish__cat">' + esc(item.category) + '</span>' +
        '<span class="dish__name">' + esc(item.name) + '</span>' +
        '<span class="dish__price">' + money(item.price) + '</span>' +
      '</button>';
    }).join('');
    $('[data-menu-nomatch]').hidden = shown.length > 0;
  }

  $('[data-cats]').addEventListener('click', function (e) {
    var chip = e.target.closest('[data-cat]'); if (!chip) return;
    category = chip.dataset.cat;
    this.querySelectorAll('[data-cat]').forEach(function (c) { c.setAttribute('aria-pressed', c === chip); });
    drawMenu();
  });
  $('[data-menu-find]').addEventListener('input', function (e) { query = e.target.value.trim(); drawMenu(); });
  $('[data-grid]').addEventListener('click', function (e) {
    var btn = e.target.closest('[data-add]'); if (!btn) return;
    add(btn.dataset.add, 1);
  });

  // ------------------------------------------------------------------ the order
  function add(id, by) {
    var qty = (cart[id] || 0) + by;
    if (by > 0 && !cart[id] && Object.keys(cart).length >= MAX_LINES) { S.toast('That\'s as many different items as one order can hold.'); return; }
    if (qty > MAX_QTY) { S.toast('Up to ' + MAX_QTY + ' of one item per order.'); qty = MAX_QTY; }
    if (qty <= 0) delete cart[id]; else cart[id] = qty;
    changed();
  }

  function lines() { return Object.keys(cart).filter(function (id) { return byId[id]; }); }
  function subtotal() { return lines().reduce(function (sum, id) { return sum + byId[id].price * cart[id]; }, 0); }
  function total() { return subtotal() + (how() === 'delivery' ? FEE : 0); }
  function count() { return lines().reduce(function (n, id) { return n + cart[id]; }, 0); }

  var placing = false;   // an order is on its way to the server
  function drawCart() {
    var ids = lines();
    $('[data-lines]').innerHTML = ids.length ? ids.map(function (id) {
      var item = byId[id], bad = !sellable(item);
      return '<div class="line' + (bad ? ' line--bad' : '') + '">' +
        '<div class="line__what"><b>' + esc(item.name) + '</b><span>' + (bad ? (item.available ? 'Walk-in only: take it off' : 'Sold out: take it off') : money(item.price) + ' each') + '</span></div>' +
        '<div class="stepper">' +
          '<button type="button" data-step="' + esc(id) + '" data-by="-1" aria-label="One less ' + esc(item.name) + '">' + icon(cart[id] === 1 ? 'trash' : 'minus') + '</button>' +
          '<output aria-live="polite">' + cart[id] + '</output>' +
          '<button type="button" data-step="' + esc(id) + '" data-by="1" aria-label="One more ' + esc(item.name) + '"' + (bad ? ' disabled' : '') + '>' + icon('plus') + '</button>' +
        '</div>' +
        '<span class="line__sum">' + money(item.price * cart[id]) + '</span>' +
      '</div>';
    }).join('') : '<p class="cart__empty">' + icon('cart') + 'Tap dishes on the menu to add them.</p>';

    var delivery = how() === 'delivery';
    $('[data-subtotal]').textContent = money(subtotal());
    form.querySelectorAll('[data-fee-row]').forEach(function (el) { el.hidden = !delivery; });
    $('[data-fee]').textContent = money(FEE);
    $('[data-total]').textContent = money(total());
    var n = count(), place = $('[data-place]');
    // while an order is being placed the button stays locked with its spinner, even if the cart is redrawn
    place.disabled = !n || placing;
    place.classList.toggle('is-busy', placing);
    if (placing) { place.setAttribute('aria-busy', 'true'); place.innerHTML = '<span class="spinner" aria-hidden="true"></span>Placing…'; }
    else { place.removeAttribute('aria-busy'); place.textContent = n ? 'Place order · ' + money(total()) : 'Place order'; }
    var fab = $('[data-cart-open]');
    fab.hidden = !n;
    $('[data-fab-text]').textContent = n + ' item' + (n === 1 ? '' : 's') + ' · ' + money(total());
  }

  $('[data-lines]').addEventListener('click', function (e) {
    var btn = e.target.closest('[data-step]'); if (!btn) return;
    add(btn.dataset.step, Number(btn.dataset.by));
  });
  $('[data-clear]').addEventListener('click', function () {
    if (count() && !window.confirm('Clear this order and start again?')) return;
    reset();
  });

  // walk-ins collect; phone orders can be delivered. The labels say what's needed for each.
  function drawType() {
    var phone = channel() === 'phone';
    var delivery = form.querySelector('input[name=how][value=delivery]');
    delivery.disabled = !phone;
    if (!phone && delivery.checked) form.querySelector('input[name=how][value=collection]').checked = true;
    $('[data-name-hint]').textContent = phone ? '' : '(optional)';
    $('[data-phone-hint]').textContent = phone ? '' : '(optional)';
    field('name').required = phone;
    field('phone').required = phone;
    var isDelivery = how() === 'delivery';
    $('[data-address]').hidden = !isDelivery;
    field('address').required = isDelivery;
  }
  form.addEventListener('change', function (e) {
    if (e.target.name === 'channel' || e.target.name === 'how') { drawType(); changed(); }
    else save();
  });
  form.addEventListener('input', function () { hideError(); save(); });

  function changed() { drawMenu(); drawCart(); hideError(); save(); }

  // ------------------------------------------------------------------ keep it across a reload
  function save() {
    try {
      sessionStorage.setItem(SAVE_KEY, JSON.stringify({
        cart: cart, channel: channel(), how: how(),
        name: field('name').value, phone: field('phone').value, address: field('address').value,
        time: field('time').value, notes: field('notes').value
      }));
    } catch (e) { /* private browsing: nothing kept */ }
  }
  function restore() {
    var saved;
    try { saved = JSON.parse(sessionStorage.getItem(SAVE_KEY) || 'null'); } catch (e) { saved = null; }
    if (!saved) return;
    Object.keys(saved.cart || {}).forEach(function (id) { if (byId[id]) cart[id] = saved.cart[id]; });
    form.querySelector('input[name=channel][value=' + (saved.channel === 'phone' ? 'phone' : 'walk_in') + ']').checked = true;
    drawType();
    if (saved.how === 'delivery' && saved.channel === 'phone') form.querySelector('input[name=how][value=delivery]').checked = true;
    ['name', 'phone', 'address', 'time', 'notes'].forEach(function (k) { field(k).value = saved[k] || ''; });
  }
  function reset() {
    cart = {};
    ['name', 'phone', 'address', 'time', 'notes'].forEach(function (k) { field(k).value = ''; });
    try { sessionStorage.removeItem(SAVE_KEY); } catch (e) { /* nothing kept anyway */ }
    drawType(); changed();
  }

  // ------------------------------------------------------------------ placing it
  var MESSAGES = {
    missing_name: ['name', 'Add the customer\'s name.'],
    missing_phone: ['phone', 'Add a phone number we can call back on (at least 5 digits).'],
    missing_address: ['address', 'Add the delivery address.'],
    no_items: [null, 'Add at least one item.'],
    unknown_item: [null, 'Something in this order has sold out or come off the menu. Reload the page to see the menu as it is now.'],
    bad_quantity: [null, 'Up to ' + MAX_QTY + ' of one item per order.'],
    too_long: [null, 'One of the boxes has too much in it. Shorten the note or the address.']
  };
  function showError(msg, fieldName) {
    var p = $('[data-error]'); p.textContent = msg; p.hidden = false;
    if (fieldName) field(fieldName).focus();
  }
  function hideError() { $('[data-error]').hidden = true; }

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    if (placing) return;
    var phone = channel() === 'phone';
    // the server checks all of this too; checking here saves a round trip
    if (lines().some(function (id) { return !sellable(byId[id]); })) return showError('Take off the items marked in red first.');
    if (phone && !field('name').value.trim()) return showError(MESSAGES.missing_name[1], 'name');
    if (phone && field('phone').value.replace(/\D/g, '').length < 5) return showError(MESSAGES.missing_phone[1], 'phone');
    if (how() === 'delivery' && !field('address').value.trim()) return showError(MESSAGES.missing_address[1], 'address');

    placing = true;
    drawCart();
    S.post(body.placeUrl, {
      channel: channel(), how: how(),
      items: lines().map(function (id) { return { id: id, qty: cart[id] }; }),
      name: field('name').value, phone: field('phone').value, address: field('address').value,
      time: field('time').value, notes: field('notes').value
    }).then(function (r) {
      if (r.ok) {
        S.toast('Order #' + r.body.order.id + ' placed for ' + r.body.order.customer_name + '. It\'s with the kitchen.', 'good');
        reset();
        closeCart();
        loadQueue();
        return;
      }
      if (r.status === 403) { S.toast('Your account can\'t place orders. Ask the manager.'); return; }
      var m = MESSAGES[r.body.error] || [null, 'That didn\'t work. Check the order and try again.'];
      showError(m[1], m[0]);
    }).catch(function () {
      showError('Couldn\'t reach the server. Check the connection and try again: the order hasn\'t been placed.');
    }).then(function () { placing = false; drawCart(); });
  });

  // ------------------------------------------------------------------ on a phone: the order slides up
  function openCart() { document.body.classList.add('cart-open'); $('[data-cart-close]').focus(); }
  function closeCart() { document.body.classList.remove('cart-open'); }
  $('[data-cart-open]').addEventListener('click', openCart);
  $('[data-cart-close]').addEventListener('click', closeCart);
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') closeCart(); });

  // ------------------------------------------------------------------ orders in progress, along the top
  function loadQueue() {
    var since = new Date(); since.setHours(0, 0, 0, 0);
    return fetch(body.ordersUrl + '?since=' + encodeURIComponent(since.toISOString()), { headers: { Accept: 'application/json' } })
      .then(function (res) {
        if (res.status === 401 || res.status === 403) { S.signedOut(); return null; }
        return res.ok ? res.json() : null;
      })
      .then(function (data) {
        if (!data) return;
        var active = data.orders.filter(function (o) { return o.status !== 'completed' && o.status !== 'cancelled'; }).reverse();
        $('[data-queue-n]').textContent = active.length || '';
        $('[data-queue]').innerHTML = active.length ? active.map(function (o) {
          return '<a class="qcard" href="' + body.boardUrl + '">' +
            '<span class="qcard__top"><b>#' + o.id + '</b><span class="pill pill--' + o.status + '">' + S.STAGE[o.status] + '</span></span>' +
            '<span class="qcard__who">' + esc(o.customer_name) + '</span>' +
            '<span class="qcard__meta">' + (o.fulfilment === 'delivery' ? 'Delivery' : 'Collect') + ' · ' + S.CHANNEL[o.channel] + ' · ' + S.ago(o.created_at) + '</span>' +
          '</a>';
        }).join('') : '<p class="queue__empty">Nothing in progress.</p>';
      })
      .catch(function () { /* try again next time */ });
  }

  // ------------------------------------------------------------------ start
  restore();
  drawType();
  drawMenu();
  drawCart();
  loadQueue();
  setInterval(loadQueue, QUEUE_MS);
})();
