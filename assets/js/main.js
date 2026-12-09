/* Sir Edward's: shared page behaviour (phone menu, saved dishes) */
(function () {
  // phone menu
  var btn = document.querySelector('.menu-btn'), nav = document.getElementById('nav');
  if (btn && nav) {
    btn.addEventListener('click', function () {
      var open = nav.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', open); btn.setAttribute('aria-label', open ? 'Close menu' : 'Open menu');
    });
    nav.querySelectorAll('a').forEach(function (a) { a.addEventListener('click', function () { nav.classList.remove('is-open'); btn.setAttribute('aria-expanded', 'false'); }); });
  }

  // save buttons on the homepage's dish cards
  document.querySelectorAll('.dish__fav').forEach(function (f) {
    f.addEventListener('click', function () {
      var on = f.getAttribute('aria-pressed') !== 'true';
      f.setAttribute('aria-pressed', on);
      f.querySelector('use').setAttribute('href', on ? '#i-heart-solid' : '#i-heart');
    });
  });
})();
