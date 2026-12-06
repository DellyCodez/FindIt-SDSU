// Runs before first paint (not deferred) so a saved theme never flashes. Kept external for the strict CSP.
try {
  var saved = localStorage.getItem('findit-theme');
  if (saved === 'dark' || saved === 'light') document.documentElement.dataset.theme = saved;
} catch (error) { /* storage blocked: follow the system theme */ }
