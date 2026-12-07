(function () {
  'use strict';
  var dialog = document.getElementById('match-suggestions');
  if (!dialog) return;

  var previousFocus = document.activeElement;
  var tiles = Array.prototype.slice.call(dialog.querySelectorAll('[data-match-tile]'));
  var perPage = 3;
  var page = 1;
  var pages = Math.ceil(tiles.length / perPage);
  var label = dialog.querySelector('[data-match-page-label]');
  var previous = dialog.querySelector('[data-match-prev]');
  var next = dialog.querySelector('[data-match-next]');
  var closeButton = dialog.querySelector('[data-match-dialog-close]');

  function render() {
    tiles.forEach(function (tile, index) {
      tile.hidden = index < (page - 1) * perPage || index >= page * perPage;
    });
    if (previous) previous.hidden = page <= 1;
    if (next) next.hidden = page >= Math.max(1, pages);
    if (label) {
      label.textContent = tiles.length
        ? 'Showing ' + ((page - 1) * perPage + 1) + '–' + Math.min(page * perPage, tiles.length) + ' of ' + tiles.length
        : 'No suggestions';
    }
  }

  function restoreFocus() {
    var target = document.querySelector('[data-match-dialog-return]');
    if (target && document.contains(target)) target.focus();
    else if (previousFocus && document.contains(previousFocus)) previousFocus.focus();
  }

  if (previous) previous.addEventListener('click', function () {
    if (page > 1) { page -= 1; render(); }
  });
  if (next) next.addEventListener('click', function () {
    if (page < pages) { page += 1; render(); }
  });
  if (closeButton) closeButton.addEventListener('click', function () { dialog.close(); });
  dialog.addEventListener('click', function (event) { if (event.target === dialog) dialog.close(); });
  dialog.addEventListener('close', restoreFocus);

  render();
  if (!dialog.open) {
    if (typeof dialog.showModal === 'function') dialog.showModal();
    else dialog.setAttribute('open', '');
  }
  if (closeButton) closeButton.focus();
}());
