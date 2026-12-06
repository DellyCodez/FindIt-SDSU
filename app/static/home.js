// Home page interactions. Everything here is optional: the page reads fine without it.
(() => {
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // Floating objects drift a little with the pointer
  const floats = document.querySelector('.hero-floats');
  const hero = document.querySelector('.hero');
  if (floats && hero && !reduce && window.matchMedia('(pointer: fine)').matches) {
    hero.addEventListener('pointermove', (event) => {
      const box = hero.getBoundingClientRect();
      floats.style.setProperty('--mx', ((event.clientX - box.left) / box.width - .5).toFixed(3));
      floats.style.setProperty('--my', ((event.clientY - box.top) / box.height - .5).toFixed(3));
    });
    hero.addEventListener('pointerleave', () => { floats.style.setProperty('--mx', 0); floats.style.setProperty('--my', 0); });
  }

  // Words light up as the big statement scrolls into view
  const statement = document.querySelector('.reveal-words');
  if (statement && !reduce) {
    const text = statement.textContent.trim();
    statement.setAttribute('aria-label', text);
    statement.textContent = '';
    const spans = text.split(/\s+/).map((part) => {
      const span = document.createElement('span'); span.className = 'w'; span.textContent = part; span.setAttribute('aria-hidden', 'true');
      statement.append(span, ' ');
      return span;
    });
    statement.classList.add('is-armed');
    const update = () => {
      const box = statement.getBoundingClientRect();
      const progress = Math.min(1, Math.max(0, (window.innerHeight * .85 - box.top) / (box.height + window.innerHeight * .35)));
      const lit = Math.round(progress * spans.length);
      spans.forEach((span, i) => span.classList.toggle('is-lit', i < lit));
    };
    let ticking = false;
    window.addEventListener('scroll', () => { if (!ticking) { ticking = true; requestAnimationFrame(() => { update(); ticking = false; }); } }, { passive: true });
    update();
  }

  // Count up the live numbers once they are on screen
  const tickers = document.querySelectorAll('.ticker[data-count]');
  if (tickers.length && !reduce && 'IntersectionObserver' in window) {
    const run = (el) => {
      const target = Number(el.dataset.count) || 0;
      const start = performance.now(), duration = 1100;
      const step = (now) => {
        const t = Math.min(1, (now - start) / duration);
        el.textContent = Math.round(target * (1 - Math.pow(1 - t, 4)));
        if (t < 1) requestAnimationFrame(step);
      };
      el.textContent = '0';
      requestAnimationFrame(step);
    };
    const seen = new IntersectionObserver((entries) => {
      entries.forEach((entry) => { if (entry.isIntersecting) { run(entry.target); seen.unobserve(entry.target); } });
    }, { threshold: .6 });
    tickers.forEach((el) => seen.observe(el));
  }

  // Step tabs with a sliding thumb for the phone demo
  const steps = document.querySelector('[data-steps]');
  if (steps) {
    const tabs = [...steps.querySelectorAll('[role="tab"]')];
    const thumb = steps.querySelector('.steps-thumb');
    const note = document.querySelector('[data-step-note]');
    const notes = {};
    const template = document.querySelector('template[data-notes]');
    if (template) template.content.querySelectorAll('[data-for]').forEach((el) => { notes[el.dataset.for] = el.textContent; });
    let auto = null;
    const moveThumb = (tab) => {
      thumb.style.setProperty('--tx', `${tab.offsetLeft}px`);
      thumb.style.setProperty('--tw', `${tab.offsetWidth}px`);
      thumb.style.setProperty('--ty', `${tab.offsetTop}px`);
      thumb.style.setProperty('--th', `${tab.offsetHeight}px`);
    };
    const select = (tab, focus) => {
      tabs.forEach((other) => {
        const on = other === tab;
        other.setAttribute('aria-selected', String(on));
        other.tabIndex = on ? 0 : -1;
        document.getElementById(other.getAttribute('aria-controls')).hidden = !on;
      });
      if (note && notes[tab.dataset.step]) note.textContent = notes[tab.dataset.step];
      moveThumb(tab);
      if (focus) tab.focus();
    };
    const stopAuto = () => { clearInterval(auto); auto = null; };
    tabs.forEach((tab, i) => {
      tab.addEventListener('click', () => { stopAuto(); select(tab); });
      tab.addEventListener('keydown', (event) => {
        const delta = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
        if (event.key === 'Home' || event.key === 'End') { event.preventDefault(); stopAuto(); select(tabs[event.key === 'Home' ? 0 : tabs.length - 1], true); }
        if (delta) { event.preventDefault(); stopAuto(); select(tabs[(i + delta + tabs.length) % tabs.length], true); }
      });
    });
    window.addEventListener('resize', () => moveThumb(tabs.find((t) => t.getAttribute('aria-selected') === 'true')));
    select(tabs[0]);
    if (!reduce && 'IntersectionObserver' in window) {
      new IntersectionObserver(([entry]) => {
        if (entry.isIntersecting && auto === null && !steps.dataset.touched) {
          auto = setInterval(() => {
            const current = tabs.findIndex((t) => t.getAttribute('aria-selected') === 'true');
            select(tabs[(current + 1) % tabs.length]);
          }, 3800);
        } else if (!entry.isIntersecting) stopAuto();
      }, { threshold: .5 }).observe(steps.closest('section'));
      steps.addEventListener('pointerdown', () => { steps.dataset.touched = '1'; stopAuto(); });
      steps.addEventListener('focusin', () => { steps.dataset.touched = '1'; stopAuto(); });
    }
  }
})();
