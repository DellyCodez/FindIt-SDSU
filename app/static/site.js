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
  moreFilters.addEventListener('keydown', (event) => {
    if (event.key === 'Escape' && moreFilters.open) {
      moreFilters.open = false;
      moreFilters.querySelector('summary').focus();
    }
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
