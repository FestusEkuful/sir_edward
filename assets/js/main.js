/* Sir Edward's: shared page behaviour (phone menu, header on scroll, scroll reveals, saved dishes) */
(function () {
  var calm = !Element.prototype.animate || (window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  var EASE = 'cubic-bezier(.22, 1, .36, 1)';

  // phone menu
  var btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) {
    btn.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', open); btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    });
    nav.querySelectorAll('a').forEach(function (a) { a.addEventListener('click', function () { nav.classList.remove('is-open'); btn.setAttribute('aria-expanded', 'false'); }); });
  }

  // header: a dark blurred ground and a shorter bar once the page is scrolled
  var header = document.querySelector('.header');
  if (header) {
    var onScroll = function () { header.classList.toggle('is-scrolled', window.scrollY > 40); };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }

  // scroll reveals: these fade up as they come into view, once, the ones arriving together a
  // beat apart. Anything already on screen when the page opens is left as it is, and nothing
  // moves for visitors who ask for less motion. Divider lines inside them draw in (see the CSS for .is-waiting).
  var REVEAL = [
    '.section > .wrap > .eyebrow', '.section > .wrap > .h2', '.mini-divider', '.dish',   // homepage
    '.about__media', '.about__grid > div:last-child',
    '.mdish', '.drinks-block > .board__word', '.dgroup', '.board__foot',                // menu page
    '.info__bar'                                                                         // both
  ].join(',');
  if (!calm && 'IntersectionObserver' in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.filter(function (e) { return e.isIntersecting; }).forEach(function (e, i) {
        var el = e.target;
        io.unobserve(el);
        el.animate([{ opacity: 0, transform: 'translateY(16px)' }, { opacity: 1, transform: 'none' }],
          { duration: 900, delay: i * 90, easing: EASE, fill: 'backwards' });
        el.classList.remove('is-waiting');
      });
    }, { rootMargin: '0px 0px -8% 0px' });
    document.querySelectorAll(REVEAL).forEach(function (el) {
      if (el.getBoundingClientRect().top < window.innerHeight) return;
      el.classList.add('is-waiting');
      io.observe(el);
    });
  }

  // save buttons on the homepage's dish cards: the heart pops when a dish is saved
  document.querySelectorAll('.dish__fav').forEach(function (f) {
    f.addEventListener('click', function () {
      var on = f.getAttribute('aria-pressed') !== 'true';
      f.setAttribute('aria-pressed', on);
      f.querySelector('use').setAttribute('href', on ? '#i-heart-solid' : '#i-heart');
      if (on && !calm) f.querySelector('svg').animate([{ transform: 'scale(1)' }, { transform: 'scale(1.4)' }, { transform: 'scale(1)' }], { duration: 450, easing: EASE });
    });
  });
})();
