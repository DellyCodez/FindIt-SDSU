const categorySelect = document.querySelector('#category');
const typeSelect = document.querySelector('#item_type');
if (categorySelect && typeSelect) {
  const updateTypes = () => {
    for (const option of typeSelect.options) {
      if (!option.value) continue;
      const allowed = !categorySelect.value || option.dataset.categories.split(',').includes(categorySelect.value);
      option.disabled = !allowed;
      option.hidden = !allowed;
    }
    if (typeSelect.selectedOptions[0]?.disabled) typeSelect.value = '';
  };
  categorySelect.addEventListener('change', updateTypes);
  updateTypes();
}

const picker = document.querySelector('[data-photo-picker]');
const camera = document.querySelector('[data-camera-picker]');
const previews = document.querySelector('[data-photo-previews]');
const photoError = document.querySelector('[data-photo-client-error]');
if (picker && camera && previews && photoError && typeof DataTransfer === 'function') {
  const selected = [];
  let previewUrls = [];
  const showError = (message) => {
    photoError.textContent = message;
    photoError.hidden = !message;
  };
  const render = () => {
    const transfer = new DataTransfer();
    for (const file of selected) transfer.items.add(file);
    picker.files = transfer.files;
    previewUrls.forEach((url) => URL.revokeObjectURL(url));
    previewUrls = [];
    previews.replaceChildren();
    selected.forEach((file, index) => {
      const card = document.createElement('div');
      card.className = 'photo-preview';
      const img = document.createElement('img');
      img.alt = 'Selected photo ' + (index + 1);
      img.src = URL.createObjectURL(file);
      previewUrls.push(img.src);
      const caption = document.createElement('span');
      caption.className = 'preview-caption';
      caption.textContent = file.name;
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = 'Remove';
      remove.setAttribute('aria-label', 'Remove photo ' + (index + 1) + ': ' + file.name);
      remove.addEventListener('click', () => {
        selected.splice(index, 1);
        showError('');
        render();
        const remaining = previews.querySelectorAll('button');
        (remaining[Math.min(index, remaining.length - 1)] || picker).focus();
      });
      card.append(img, caption, remove);
      previews.append(card);
    });
  };
  const add = (files) => {
    let error = '';
    if (selected.length + files.length > 3) error = 'Choose no more than three photos.';
    else if (files.some((file) => file.size > 5 * 1024 * 1024)) error = 'Each photo must be 5 MB or smaller.';
    else if (files.some((file) => !/\.(jpe?g|png|webp)$/i.test(file.name))) error = 'Choose JPEG, PNG, or WebP photos.';
    if (!error) selected.push(...files);
    showError(error);
    render();
  };
  const dropZone = document.querySelector('[data-drop-zone]');
  if (dropZone) {
    dropZone.addEventListener('dragover', (event) => {
      event.preventDefault();
      dropZone.classList.add('is-dragging');
    });
    dropZone.addEventListener('dragleave', () => dropZone.classList.remove('is-dragging'));
    dropZone.addEventListener('drop', (event) => {
      event.preventDefault();
      dropZone.classList.remove('is-dragging');
      add(Array.from(event.dataTransfer.files));
    });
  }
  picker.addEventListener('change', () => add(Array.from(picker.files)));
  camera.addEventListener('change', () => {
    add(Array.from(camera.files));
    camera.value = '';
  });
}

const mainPhoto = document.querySelector('.gallery-main-image');
if (mainPhoto) {
  document.querySelectorAll('[data-gallery-thumb]').forEach((thumb) => {
    thumb.addEventListener('click', () => {
      mainPhoto.src = thumb.dataset.photoSrc;
      mainPhoto.alt = thumb.dataset.photoAlt;
      document.querySelectorAll('[data-gallery-thumb]').forEach((button) => {
        const active = button === thumb;
        button.classList.toggle('is-active', active);
        button.setAttribute('aria-pressed', String(active));
      });
    });
  });
}

const copyButton = document.querySelector('[data-copy-code]');
if (copyButton && navigator.clipboard) {
  copyButton.hidden = false;
  copyButton.addEventListener('click', async () => {
    const field = document.querySelector('#receipt-code');
    const status = document.querySelector('[data-copy-status]');
    try {
      await navigator.clipboard.writeText(field.value);
      status.textContent = 'Tracking code copied.';
    } catch {
      field.select();
      status.textContent = 'Copy the selected tracking code.';
    }
  });
}

document.querySelectorAll('form[data-pending-label]').forEach((form) => {
  const button = form.querySelector('button[type="submit"]');
  const announcement = form.querySelector('[data-submit-status]');
  if (!button || !announcement) return;
  form.addEventListener('submit', (event) => {
    if (button.disabled) {
      event.preventDefault();
      return;
    }
    button.disabled = true;
    announcement.textContent = form.dataset.pendingLabel;
  });
  window.addEventListener('pageshow', () => {
    button.disabled = false;
    announcement.textContent = '';
  });
});

const custody = document.querySelector('#custody');
const custodyFields = document.querySelector('[data-custody-fieldset]');
const officeField = document.querySelector('[data-office-field]');
const kindFields = document.querySelectorAll('[name="kind"]');
if (custody && custodyFields && officeField && kindFields.length) {
  const updateCustody = () => {
    const current = document.querySelector('[name="kind"]:checked, input[type="hidden"][name="kind"]');
    custodyFields.hidden = current?.value !== 'Found';
    officeField.hidden = custody.value !== 'Turned in';
  };
  kindFields.forEach((field) => field.addEventListener('change', updateCustody));
  custody.addEventListener('change', updateCustody);
  updateCustody();
}

const foundOnly = document.querySelectorAll('[data-found-only]');
if (foundOnly.length && kindFields.length) {
  const updateFoundOnly = () => {
    const current = document.querySelector('[name="kind"]:checked, input[type="hidden"][name="kind"]');
    foundOnly.forEach((section) => { section.hidden = current?.value !== 'Found'; });
  };
  kindFields.forEach((field) => field.addEventListener('change', updateFoundOnly));
  updateFoundOnly();
}

const campusLocation = document.querySelector('#location');
const locationGuide = document.querySelector('[data-location-guide]');
if (campusLocation && locationGuide) {
  const directory = locationGuide.href;
  const refreshLocation = () => {
    locationGuide.href = campusLocation.selectedOptions[0]?.dataset.officeUrl || directory;
  };
  campusLocation.addEventListener('change', refreshLocation);
  refreshLocation();
}

// Campus map is a reference dialog only: the trigger is type="button" and sits
// outside the wizard's submit/validation path. Escape and native close fire the
// `close` event, which is where focus returns to the button that opened it.
const campusMapDialog = document.getElementById('campus-map-dialog');
const campusMapTriggers = document.querySelectorAll('[data-campus-map-open]');
if (campusMapDialog && campusMapTriggers.length && typeof campusMapDialog.showModal === 'function') {
  const closeMapButton = campusMapDialog.querySelector('[data-campus-map-close]');
  const modeButtons = campusMapDialog.querySelectorAll('[data-campus-map-mode]');
  const panels = campusMapDialog.querySelectorAll('[data-campus-map-panel]');
  const switchImageButtons = campusMapDialog.querySelectorAll('[data-campus-map-switch-image]');
  const notice = campusMapDialog.querySelector('[data-campus-map-notice]');
  const iframe = campusMapDialog.querySelector('[data-campus-map-iframe]');
  const viewport = campusMapDialog.querySelector('[data-campus-map-viewport]');
  const mapImage = campusMapDialog.querySelector('[data-campus-map-img]');
  const zoomLabel = campusMapDialog.querySelector('[data-campus-map-zoom-label]');
  const zoomInButton = campusMapDialog.querySelector('[data-campus-map-zoom="in"]');
  const zoomOutButton = campusMapDialog.querySelector('[data-campus-map-zoom="out"]');
  const zoomResetButton = campusMapDialog.querySelector('[data-campus-map-zoom="reset"]');

  const MIN_ZOOM = 1;
  const MAX_ZOOM = 4;
  const ZOOM_STEP = 0.5;
  let currentMode = 'interactive';
  let iframeLoaded = false;
  let iframeFailed = false;
  let loadTimer = null;
  let mapTrigger = null;
  let zoom = MIN_ZOOM;
  let panX = 0;
  let panY = 0;
  let activePointer = null;
  let dragStartX = 0;
  let dragStartY = 0;
  let dragOriginX = 0;
  let dragOriginY = 0;

  const clampPan = (nextX, nextY, targetZoom) => {
    if (!viewport) return { x: 0, y: 0 };
    const vw = viewport.clientWidth;
    const vh = viewport.clientHeight;
    if (!vw || !vh) return { x: 0, y: 0 };
    const aspect = mapImage?.naturalWidth && mapImage?.naturalHeight
      ? mapImage.naturalWidth / mapImage.naturalHeight
      : 1.5;
    const fittedW = Math.min(vw, vh * aspect);
    const fittedH = fittedW / aspect;
    const maxX = Math.max(0, (fittedW * targetZoom - vw) / 2);
    const maxY = Math.max(0, (fittedH * targetZoom - vh) / 2);
    return {
      x: Math.min(maxX, Math.max(-maxX, nextX)),
      y: Math.min(maxY, Math.max(-maxY, nextY)),
    };
  };

  const applyTransform = () => {
    if (!viewport) return;
    const clamped = clampPan(panX, panY, zoom);
    panX = clamped.x;
    panY = clamped.y;
    viewport.style.setProperty('--map-x', `${panX.toFixed(1)}px`);
    viewport.style.setProperty('--map-y', `${panY.toFixed(1)}px`);
    viewport.style.setProperty('--map-zoom', String(zoom));
    if (zoomLabel) zoomLabel.textContent = `${Math.round(zoom * 100)}%`;
    if (zoomOutButton) zoomOutButton.disabled = zoom <= MIN_ZOOM;
    if (zoomInButton) zoomInButton.disabled = zoom >= MAX_ZOOM;
    if (zoomResetButton) zoomResetButton.disabled = zoom === MIN_ZOOM && panX === 0 && panY === 0;
  };

  const setZoom = (nextZoom) => {
    const clampedZoom = Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, nextZoom));
    if (clampedZoom === zoom) return;
    const ratio = clampedZoom / zoom;
    panX *= ratio;
    panY *= ratio;
    zoom = clampedZoom;
    applyTransform();
  };

  const resetView = () => {
    zoom = MIN_ZOOM;
    panX = 0;
    panY = 0;
    applyTransform();
  };

  const syncNotice = () => {
    if (!notice) return;
    notice.hidden = !(currentMode === 'interactive' && iframeFailed);
  };

  const setMode = (mode) => {
    currentMode = mode === 'image' ? 'image' : 'interactive';
    panels.forEach((panel) => {
      panel.hidden = panel.dataset.campusMapPanel !== currentMode;
    });
    modeButtons.forEach((button) => {
      button.setAttribute('aria-pressed', String(button.dataset.campusMapMode === currentMode));
    });
    syncNotice();
    if (currentMode === 'image') {
      requestAnimationFrame(applyTransform);
    }
  };

  const startLoadWatch = () => {
    clearTimeout(loadTimer);
    if (iframeLoaded || iframeFailed || currentMode !== 'interactive') return;
    loadTimer = setTimeout(() => {
      if (campusMapDialog.open && !iframeLoaded && currentMode === 'interactive') {
        iframeFailed = true;
        syncNotice();
      }
    }, 6000);
  };

  iframe?.addEventListener('load', () => {
    iframeLoaded = true;
    iframeFailed = false;
    clearTimeout(loadTimer);
    syncNotice();
  });
  iframe?.addEventListener('error', () => {
    iframeFailed = true;
    clearTimeout(loadTimer);
    syncNotice();
  });

  modeButtons.forEach((button) => {
    button.addEventListener('click', () => setMode(button.dataset.campusMapMode));
  });
  switchImageButtons.forEach((button) => {
    button.addEventListener('click', () => {
      setMode('image');
      viewport?.focus({ preventScroll: true });
    });
  });

  zoomInButton?.addEventListener('click', () => setZoom(zoom + ZOOM_STEP));
  zoomOutButton?.addEventListener('click', () => setZoom(zoom - ZOOM_STEP));
  zoomResetButton?.addEventListener('click', resetView);
  mapImage?.addEventListener('load', applyTransform);

  if (viewport) {
    const stopDrag = (event) => {
      if (activePointer === null || (event.pointerId !== undefined && event.pointerId !== activePointer)) return;
      if (typeof viewport.hasPointerCapture === 'function' && viewport.hasPointerCapture(activePointer)) {
        try { viewport.releasePointerCapture(activePointer); } catch { /* ignore */ }
      }
      activePointer = null;
      viewport.classList.remove('is-dragging');
    };
    viewport.addEventListener('pointerdown', (event) => {
      if (event.pointerType === 'mouse' && event.button !== 0) return;
      activePointer = event.pointerId;
      dragStartX = event.clientX;
      dragStartY = event.clientY;
      dragOriginX = panX;
      dragOriginY = panY;
      viewport.classList.add('is-dragging');
      if (typeof viewport.setPointerCapture === 'function') {
        try { viewport.setPointerCapture(event.pointerId); } catch { /* ignore */ }
      }
    });
    viewport.addEventListener('pointermove', (event) => {
      if (activePointer === null || event.pointerId !== activePointer) return;
      panX = dragOriginX + (event.clientX - dragStartX);
      panY = dragOriginY + (event.clientY - dragStartY);
      applyTransform();
    });
    viewport.addEventListener('pointerup', stopDrag);
    viewport.addEventListener('pointercancel', stopDrag);
    viewport.addEventListener('lostpointercapture', stopDrag);
    viewport.addEventListener('keydown', (event) => {
      const panSteps = { ArrowLeft: [48, 0], ArrowRight: [-48, 0], ArrowUp: [0, 48], ArrowDown: [0, -48] };
      if (panSteps[event.key]) {
        event.preventDefault();
        panX += panSteps[event.key][0];
        panY += panSteps[event.key][1];
        applyTransform();
      } else if (event.key === '+' || event.key === '=') {
        event.preventDefault();
        setZoom(zoom + ZOOM_STEP);
      } else if (event.key === '-') {
        event.preventDefault();
        setZoom(zoom - ZOOM_STEP);
      } else if (event.key === '0') {
        event.preventDefault();
        resetView();
      }
    });
  }

  window.addEventListener('resize', () => {
    if (campusMapDialog.open && currentMode === 'image') applyTransform();
  });

  campusMapTriggers.forEach((trigger) => {
    trigger.addEventListener('click', () => {
      if (campusMapDialog.open) return;
      mapTrigger = trigger;
      campusMapDialog.showModal();
      startLoadWatch();
      if (currentMode === 'image') applyTransform();
      (closeMapButton || campusMapDialog).focus({ preventScroll: true });
    });
  });
  closeMapButton?.addEventListener('click', () => campusMapDialog.close());
  campusMapDialog.addEventListener('click', (event) => {
    if (event.target === campusMapDialog) campusMapDialog.close();
  });
  campusMapDialog.addEventListener('close', () => {
    clearTimeout(loadTimer);
    if (mapTrigger?.isConnected) mapTrigger.focus({ preventScroll: true });
    mapTrigger = null;
  });
}

const categoryRail = document.querySelector('.catalog-categories .category-index');
const selectedCategory = categoryRail?.querySelector('[aria-current="page"]');
if (selectedCategory) {
  const revealCategory = () => {
    const rail = categoryRail.getBoundingClientRect();
    const selected = selectedCategory.getBoundingClientRect();
    if (selected.left < rail.left) categoryRail.scrollLeft += selected.left - rail.left;
    else if (selected.right > rail.right) categoryRail.scrollLeft += selected.right - rail.right;
  };
  revealCategory();
  window.matchMedia('(max-width: 800px)').addEventListener('change', revealCategory);
}

const wizard = document.querySelector('.report-wizard');
if (wizard) {
  const steps = Array.from(wizard.querySelectorAll('[data-wizard-step]'));
  const progress = wizard.querySelector('[data-wizard-progress]');
  const next = wizard.querySelector('[data-wizard-next]');
  const back = wizard.querySelector('[data-wizard-back]');
  const summary = wizard.querySelector('[data-wizard-summary]');
  const hints = {
    Electronics: 'Mention the color, case or visible wear. Keep serial numbers private.',
    Bags: 'Describe the material, straps, pockets or visible patches.',
    Drinkware: 'Describe the lid, material or a visible sticker.',
    Keys: 'Mention the fob or ring. Save a unique detail for a private claim.',
    Clothing: 'Describe the fabric, color, or an identifiable design.',
    Accessories: 'Describe the shape, color, or case.',
  };
  const hint = wizard.querySelector('[data-category-hint]');
  function updateHint() {
    hint.textContent = hints[categorySelect.value] || 'Include the color, material or a visible mark.';
  }
  function updateSummary() {
    const fields = new FormData(wizard);
    for (const field of summary.querySelectorAll('[data-review]')) {
      const name = field.dataset.review;
      if (name === 'photos') {
        const count = ['photos', 'camera_photo'].flatMap((key) => fields.getAll(key)).filter((file) => file.size).length;
        field.textContent = count ? String(count) : 'None selected';
      } else {
        field.textContent = fields.get(name) || (name === 'location' ? 'Unknown' : 'Unspecified');
      }
    }
  }
  let active = Math.max(0, steps.findIndex((step) => step.dataset.error === 'yes' || step.querySelector('[aria-invalid="true"], .field-error:not([hidden])')));
  function showStep(focus = false) {
    steps.forEach((step, index) => {
      step.hidden = index !== active;
      const marker = progress.children[index];
      marker.classList.toggle('step-done', index < active);
      if (index === active) marker.setAttribute('aria-current', 'step');
      else marker.removeAttribute('aria-current');
    });
    back.hidden = active === 0;
    next.hidden = active === steps.length - 1;
    if (next.hidden) updateSummary();
    if (focus) steps[active].querySelector('h2').focus();
  }
  function advance() {
    const fields = Array.from(steps[active].querySelectorAll('input, select, textarea'));
    const invalid = fields.find((field) => !field.closest('[hidden]') && !field.checkValidity());
    if (invalid) {
      invalid.reportValidity();
      return;
    }
    active += 1;
    showStep(true);
  }
  next.addEventListener('click', advance);
  back.addEventListener('click', () => {
    active -= 1;
    showStep(true);
  });
  wizard.addEventListener('keydown', (event) => {
    if (event.key !== 'Enter' || next.hidden || !event.target.matches('input:not([type=button]):not([type=file])')) return;
    event.preventDefault();
    advance();
  });
  categorySelect.addEventListener('change', updateHint);
  updateHint();
  progress.hidden = false;
  summary.hidden = false;
  showStep();
}

const moreFilters = document.querySelector('.compact-filter .extra-filters');
if (moreFilters) {
  const filterSummary = moreFilters.querySelector('summary');
  const closeFilters = () => {
    moreFilters.open = false;
    filterSummary.focus();
  };
  moreFilters.querySelectorAll('[data-close-filters]').forEach((button) => {
    button.addEventListener('click', closeFilters);
  });
  moreFilters.addEventListener('toggle', () => {
    if (moreFilters.open) moreFilters.querySelector('[data-close-filters]').focus({ preventScroll: true });
  });
  moreFilters.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && moreFilters.open) closeFilters();
  });
}

// Theme toggle: explicit choice is remembered; otherwise the OS setting wins.
const themeToggle = document.querySelector('[data-theme-toggle]');
if (themeToggle) {
  const root = document.documentElement;
  const systemDark = matchMedia('(prefers-color-scheme: dark)');
  const current = () => root.dataset.theme || (systemDark.matches ? 'dark' : 'light');
  const label = () => {
    const next = current() === 'dark' ? 'light' : 'dark';
    themeToggle.setAttribute('aria-label', `Switch to ${next} theme`);
  };
  themeToggle.addEventListener('click', () => {
    const next = current() === 'dark' ? 'light' : 'dark';
    root.dataset.theme = next;
    try { localStorage.setItem('findit-theme', next); } catch (error) { /* private mode: choice lasts for this page */ }
    label();
  });
  systemDark.addEventListener('change', label);
  label();
}

// Press "/" anywhere to jump to the search box, like most search-first tools.
document.addEventListener('keydown', (event) => {
  if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
  const target = event.target;
  if (target.closest('input, textarea, select, [contenteditable="true"]')) return;
  const search = document.querySelector('input[type="search"], input[name="q"]');
  if (!search) return;
  event.preventDefault();
  search.focus();
  search.select();
});

// Main navigation: a highlight glides between links, and Browse opens a small menu.
const nav = document.querySelector('[data-nav]');
if (nav) {
  const glide = nav.querySelector('.nav-glide');
  const links = [...nav.querySelectorAll('.nav-link')];
  const menu = nav.querySelector('[data-menu]');
  const trigger = menu && menu.querySelector('button');
  const finePointer = matchMedia('(hover: hover) and (pointer: fine)').matches;
  let closeTimer = null;

  const moveGlide = (link) => {
    if (!link) { glide.classList.remove('is-on'); return; }
    glide.style.setProperty('--x', `${link.offsetLeft}px`);
    glide.style.setProperty('--w', `${link.offsetWidth}px`);
    glide.classList.add('is-on');
  };
  const resting = () => (menu && menu.classList.contains('is-open') ? trigger : nav.querySelector('[data-current]'));
  const setMenu = (open) => {
    if (!menu) return;
    clearTimeout(closeTimer);
    menu.classList.toggle('is-open', open);
    trigger.setAttribute('aria-expanded', String(open));
    moveGlide(open ? trigger : resting());
  };

  links.forEach((link) => {
    link.addEventListener('pointerenter', () => moveGlide(link));
    link.addEventListener('focus', () => moveGlide(link));
  });
  nav.addEventListener('pointerleave', () => moveGlide(resting()));
  nav.addEventListener('focusout', (event) => {
    if (nav.contains(event.relatedTarget)) return;
    setMenu(false);
  });

  if (menu) {
    let hoverOpenedAt = 0;
    trigger.addEventListener('click', () => {
      const open = menu.classList.contains('is-open');
      // A click right after hover opened the menu should not close it again.
      if (open && performance.now() - hoverOpenedAt < 500) return;
      setMenu(!open);
    });
    if (finePointer) {
      menu.addEventListener('pointerenter', () => {
        if (!menu.classList.contains('is-open')) hoverOpenedAt = performance.now();
        setMenu(true);
      });
      menu.addEventListener('pointerleave', () => { closeTimer = setTimeout(() => setMenu(false), 160); });
    }
    menu.addEventListener('keydown', (event) => {
      const items = [...menu.querySelectorAll('.nav-panel a')];
      const index = items.indexOf(document.activeElement);
      if (event.key === 'Escape' && menu.classList.contains('is-open')) { setMenu(false); trigger.focus(); }
      if (event.key === 'ArrowDown') { event.preventDefault(); setMenu(true); items[(index + 1) % items.length].focus(); }
      if (event.key === 'ArrowUp' && index >= 0) { event.preventDefault(); (items[index - 1] || trigger).focus(); }
    });
    document.addEventListener('click', (event) => { if (!menu.contains(event.target)) setMenu(false); });
  }

  addEventListener('resize', () => moveGlide(resting()));
  document.fonts.ready.then(() => { glide.classList.add('no-anim'); moveGlide(resting()); glide.offsetWidth; glide.classList.remove('no-anim'); });
}

// Staff photo comparison: one zoom level and one focus point shared by every frame,
// so moving over the found item's photo shows the same spot in the claimant's photo.
document.querySelectorAll('[data-photo-compare]').forEach((compare) => {
  const controls = compare.querySelector('[data-zoom-controls]');
  const frames = compare.querySelectorAll('.compare-frame');
  let x = 50;
  let y = 50;
  const focusAt = (nextX, nextY) => {
    x = Math.min(100, Math.max(0, nextX));
    y = Math.min(100, Math.max(0, nextY));
    compare.style.setProperty('--zx', `${x}%`);
    compare.style.setProperty('--zy', `${y}%`);
  };
  const setZoom = (level) => {
    compare.style.setProperty('--zoom', String(level));
    compare.classList.toggle('is-zoomed', level > 1);
    controls.querySelectorAll('[data-zoom]').forEach((button) => {
      button.setAttribute('aria-pressed', String(Number(button.dataset.zoom) === level));
    });
  };
  controls.hidden = false;
  controls.addEventListener('click', (event) => {
    const button = event.target.closest('[data-zoom]');
    if (button) setZoom(Number(button.dataset.zoom));
  });
  const steps = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] };
  frames.forEach((frame) => {
    frame.addEventListener('pointermove', (event) => {
      if (!compare.classList.contains('is-zoomed')) return;
      const box = frame.getBoundingClientRect();
      focusAt(((event.clientX - box.left) / box.width) * 100, ((event.clientY - box.top) / box.height) * 100);
    });
    frame.addEventListener('keydown', (event) => {
      const step = steps[event.key];
      if (!step || !compare.classList.contains('is-zoomed')) return;
      event.preventDefault();
      focusAt(x + step[0], y + step[1]);
    });
  });
  const switcher = compare.querySelector('[data-compare-switch]');
  if (switcher) {
    const sets = compare.querySelectorAll('[data-compare-set]');
    const show = (id) => {
      sets.forEach((set) => { set.hidden = set.dataset.compareSet !== id; });
      switcher.querySelectorAll('[data-compare-show]').forEach((button) => {
        button.setAttribute('aria-pressed', String(button.dataset.compareShow === id));
      });
    };
    switcher.hidden = false;
    switcher.addEventListener('click', (event) => {
      const button = event.target.closest('[data-compare-show]');
      if (button) show(button.dataset.compareShow);
    });
    show(sets[0].dataset.compareSet);
  }
});

(() => {
  const swapResults = async (url, push = true) => {
    const resultsPane = document.querySelector('.catalog-results');
    if (!resultsPane) {
      window.location.href = url;
      return;
    }
    try {
      const response = await fetch(url, { headers: { 'X-Requested-With': 'fetch' } });
      if (!response.ok || response.redirected) {
        window.location.href = response.url || url;
        return;
      }
      const html = await response.text();
      const doc = new DOMParser().parseFromString(html, 'text/html');
      const nextResults = doc.querySelector('.catalog-results');
      if (!nextResults) throw new Error('Missing .catalog-results');
      resultsPane.replaceWith(nextResults);
      const rail = document.querySelector('.catalog-categories .category-index');
      const nextRail = doc.querySelector('.catalog-categories .category-index');
      if (rail && nextRail) rail.innerHTML = nextRail.innerHTML;
      if (doc.title) document.title = doc.title;
      if (push) history.pushState({ catalogUrl: url }, '', url);
    } catch {
      window.location.href = url;
    }
  };

  document.addEventListener('click', (event) => {
    const link = event.target.closest(
      '.catalog-categories .category-index a[href], .catalog-results .pagination a[href], .catalog-results .market-toolbar a[href]'
    );
    if (!link || event.defaultPrevented) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    swapResults(link.href, true);
  });

  window.addEventListener('popstate', () => {
    if (document.querySelector('.catalog-results')) {
      swapResults(window.location.href, false);
    }
  });
})();

document.querySelector('[data-toggle-password]')?.addEventListener('change', (event) => {
  const show = event.target.checked;
  document.querySelectorAll('#password, #confirm').forEach((input) => {
    input.type = show ? 'text' : 'password';
  });
});

// Query explorer on the database page: accessible tabs (arrow keys move between questions).
const explorer = document.querySelector('[data-query-explorer]');
if (explorer) {
  const tabs = [...explorer.querySelectorAll('[role="tab"]')];
  const select = (tab, focus) => {
    for (const other of tabs) {
      const selected = other === tab;
      other.setAttribute('aria-selected', String(selected));
      other.tabIndex = selected ? 0 : -1;
      document.getElementById(other.getAttribute('aria-controls')).hidden = !selected;
    }
    if (focus) tab.focus();
  };
  explorer.classList.add('is-enhanced');
  select(tabs.find((tab) => tab.getAttribute('aria-selected') === 'true') || tabs[0], false);
  tabs.forEach((tab, index) => {
    tab.addEventListener('click', () => select(tab, false));
    tab.addEventListener('keydown', (event) => {
      const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[event.key];
      if (step) { event.preventDefault(); select(tabs[(index + step + tabs.length) % tabs.length], true); }
      if (event.key === 'Home') { event.preventDefault(); select(tabs[0], true); }
      if (event.key === 'End') { event.preventDefault(); select(tabs[tabs.length - 1], true); }
    });
  });
}

// ER diagram: hovering or focusing a table dims everything it is not linked to.
(() => {
  const diagram = document.querySelector('[data-er]');
  if (!diagram) return;
  const tables = [...diagram.querySelectorAll('.er-table')];
  const edges = [...diagram.querySelectorAll('.er-edge')];
  const trace = (name) => {
    diagram.classList.toggle('is-focus', Boolean(name));
    tables.forEach((table) => {
      const linked = Boolean(name) && (table.dataset.table === name || table.dataset.links.split(' ').includes(name));
      table.classList.toggle('is-active', linked);
      table.toggleAttribute('data-current', table.dataset.table === name);
    });
    edges.forEach((edge) => edge.classList.toggle('is-active', Boolean(name) && (edge.dataset.from === name || edge.dataset.to === name)));
  };
  tables.forEach((table) => {
    table.addEventListener('pointerenter', () => trace(table.dataset.table));
    table.addEventListener('focus', () => trace(table.dataset.table));
    table.addEventListener('pointerleave', () => trace(null));
    table.addEventListener('blur', () => trace(null));
  });
})();
