/* The menu item form in the admin: the preview follows the focus and zoom sliders, and shows
   a newly chosen photo straight away, before it is saved. */
document.addEventListener('DOMContentLoaded', function () {
  var preview = document.querySelector('[data-preview]');
  if (!preview) return;
  var x = document.getElementById('id_focus_x'), y = document.getElementById('id_focus_y'), z = document.getElementById('id_zoom');
  var file = document.getElementById('id_photo');
  var imgs = preview.querySelectorAll('[data-src-target]');

  // show each slider's value beside it
  [x, y, z].forEach(function (input) {
    if (!input) return;
    var out = document.createElement('output');
    out.className = 'sx-value';
    input.after(out);
    var show = function () { out.textContent = input === z ? Number(input.value).toFixed(2) + '×' : input.value + '%'; };
    input.addEventListener('input', show);
    show();
  });

  function frame() {
    imgs.forEach(function (img) {
      img.style.setProperty('--pos', x.value + '% ' + y.value + '%');
      img.style.setProperty('--z', z.value);
    });
  }
  [x, y, z].forEach(function (input) { if (input) input.addEventListener('input', frame); });

  if (file) file.addEventListener('change', function () {
    if (!file.files[0]) return;
    var url = URL.createObjectURL(file.files[0]);
    imgs.forEach(function (img) { img.src = url; });
    preview.dataset.empty = '';
    frame();
  });
});
