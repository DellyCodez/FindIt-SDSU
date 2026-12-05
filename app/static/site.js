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
    const office = campusLocation.selectedOptions[0]?.dataset.office;
    locationGuide.href = office ? directory + '#' + office : directory;
  };
  campusLocation.addEventListener('change', refreshLocation);
  refreshLocation();
}
