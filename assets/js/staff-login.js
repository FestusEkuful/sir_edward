/* Sir Edward's staff sign-in (templates/staff/login.html): the eye button in the password box
   shows or hides what was typed. The button stays hidden if this script doesn't run. */
(function () {
  var btn = document.querySelector('.field__reveal');
  var input = btn && document.getElementById(btn.getAttribute('aria-controls'));
  if (!input) return;
  btn.hidden = false;
  btn.addEventListener('click', function () {
    var show = input.type === 'password';
    input.type = show ? 'text' : 'password';
    btn.setAttribute('aria-pressed', String(show));
    btn.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    input.focus();
  });
  // hide it again before sending, so the browser never saves it as plain text in form history
  input.form.addEventListener('submit', function () { input.type = 'password'; });
})();
