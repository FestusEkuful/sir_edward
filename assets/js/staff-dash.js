/* Sir Edward's staff dashboard (templates/staff/dashboard.html): the figures count up from zero
   while the cards settle in, then the page is marked .is-settled so staff.css stops holding
   back the takings chart's tooltip. The page already holds the real figures; this only animates
   them, and does nothing for anyone who has asked their device for less motion. */
(function () {
  var dash = document.querySelector('.dash');
  if (!dash) return;
  if (!window.requestAnimationFrame || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches)) return;

  setTimeout(function () { dash.classList.add('is-settled'); }, 1600);

  var DURATION = 900;
  var ease = function (t) { return 1 - Math.pow(1 - t, 3); };
  var NUMBER = /\d[\d,]*(?:\.\d+)?/;

  // "1,234.50", "07" (padded by the template), "$18.40": write v the way the original was written
  function formatter(raw) {
    var decimals = (raw.split('.')[1] || '').length;
    var grouped = raw.indexOf(',') >= 0;
    var pad = raw.length > 1 && raw.charAt(0) === '0' && raw.indexOf('.') < 0 ? raw.length : 0;
    return function (v) {
      var s = v.toFixed(decimals);
      if (grouped) {
        var parts = s.split('.');
        parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
        s = parts.join('.');
      }
      while (s.length < pad) s = '0' + s;
      return s;
    };
  }

  // the figure is the element's last text node (the business figures start with an icon)
  dash.querySelectorAll('.stat__n, .biz__value').forEach(function (el) {
    var node = el.lastChild;
    if (!node || node.nodeType !== 3) return;
    var text = node.nodeValue;
    var m = text.match(NUMBER);
    if (!m) return;
    var target = parseFloat(m[0].replace(/,/g, ''));
    if (!(target > 0)) return;
    var before = text.slice(0, m.index), after = text.slice(m.index + m[0].length);
    var format = formatter(m[0]);
    var show = function (v) { node.nodeValue = before + format(v) + after; };

    // start with the card's own rise (its delay is the --d the stylesheet gives it)
    var card = el.closest('.dash > *');
    var delay = 150 + (parseFloat(getComputedStyle(card).getPropertyValue('--d')) || 0) * 1000;
    show(0);
    var start = null;
    requestAnimationFrame(function step(now) {
      if (start === null) start = now + delay;
      var t = Math.min(1, Math.max(0, (now - start) / DURATION));
      if (t < 1) { show(target * ease(t)); requestAnimationFrame(step); }
      else node.nodeValue = text;   // end on exactly what the page said
    });
  });
})();
