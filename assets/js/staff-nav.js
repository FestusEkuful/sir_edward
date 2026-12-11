/* Sir Edward's staff screens: show that something is happening between a tap and the next page.
   Loaded on every staff page (templates/staff/shell.html and panel.html).
   - Following a link or sending a form to another page: a thin orange bar runs along the top and
     the page dims a little (staff.css .is-navigating), after a short pause so quick loads don't
     flash it.
   - A form button with data-busy-label (Sign in, Search) shows a spinner and that label, and
     can't be pressed twice.
   Links that open in a new tab, download a file (the CSV export has the download attribute),
   call or email, or jump within the page are left alone, as are forms a script sends itself
   (the new-order form). Coming back with the browser's Back button puts everything back. */
(function () {
  var root = document.documentElement;
  var bar = document.createElement('div');
  bar.className = 'nav-progress';
  bar.setAttribute('aria-hidden', 'true');
  document.body.appendChild(bar);
  var timer = null;

  function start() {
    clearTimeout(timer);
    timer = setTimeout(function () {
      root.classList.add('is-navigating');
      var main = document.getElementById('main');
      if (main) main.setAttribute('aria-busy', 'true');
    }, 120);
  }

  function busy(btn) {
    if (btn.classList.contains('is-busy')) return;
    btn.dataset.idleHtml = btn.innerHTML;
    btn.innerHTML = '<span class="spinner" aria-hidden="true"></span>' + btn.dataset.busyLabel.replace(/[&<>]/g, '');
    btn.classList.add('is-busy');
    // disabled after the form has gathered what it sends, not before
    setTimeout(function () { btn.disabled = true; }, 0);
  }

  function stop() {
    clearTimeout(timer);
    root.classList.remove('is-navigating');
    var main = document.getElementById('main');
    if (main) main.removeAttribute('aria-busy');
    document.querySelectorAll('.is-busy[data-idle-html]').forEach(function (btn) {
      btn.innerHTML = btn.dataset.idleHtml;
      btn.classList.remove('is-busy');
      btn.disabled = false;
      delete btn.dataset.idleHtml;
    });
  }

  document.addEventListener('click', function (e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target.closest('a[href]');
    if (!a || (a.target && a.target !== '_self') || a.hasAttribute('download')) return;
    var url = new URL(a.href, location.href);
    if (url.origin !== location.origin) return;   // also tel: and mailto:
    if (url.pathname === location.pathname && url.search === location.search && url.hash) return;
    start();
  });

  document.addEventListener('submit', function (e) {
    if (e.defaultPrevented) return;
    var form = e.target;
    if (form.target && form.target !== '_self') return;
    var btn = e.submitter && e.submitter.hasAttribute('data-busy-label') ? e.submitter : form.querySelector('[data-busy-label]');
    if (btn) busy(btn);
    start();
  });

  // the Back button can show this page again from memory, exactly as it was left
  window.addEventListener('pageshow', function (e) { if (e.persisted) stop(); });
})();
