// fek8 landing page: a sideways walk through four rooms.
// The track is a native horizontal scroll-snap container, so touch swipes and trackpads just work.
// This script adds: wheel and keys turn whole pages, the nav follows along, and each room fades by its distance from centre.
(() => {
  const track = document.getElementById('track');
  const panels = [...track.querySelectorAll('.panel')];
  const navLinks = [...document.querySelectorAll('.dots a')];
  const progress = document.getElementById('progress');
  const prev = document.querySelector('.arrow-prev');
  const next = document.querySelector('.arrow-next');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)');
  let index = 0;

  const width = () => track.clientWidth || 1;
  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));

  function goTo(i, instant) {
    i = clamp(i, 0, panels.length - 1);
    track.scrollTo({ left: i * width(), behavior: instant || reduce.matches ? 'auto' : 'smooth' });
  }

  // ---- before/after: drag the divider, or use the arrow keys on its handle
  const cmp = document.getElementById('cmp');
  const knob = cmp.querySelector('.cmp-knob');
  const REST = 50;
  let pos = REST, touched = false, swept = false;
  function setPos(p) {
    pos = clamp(p, 0, 100);
    cmp.style.setProperty('--pos', pos + '%');
    cmp.dataset.edge = pos < 18 ? 'after' : pos > 82 ? 'before' : '';
    const b = Math.round(pos);
    knob.setAttribute('aria-valuenow', b);
    knob.setAttribute('aria-valuetext', `${b}% before, ${100 - b}% after`);
  }
  // the first time the room opens, the divider sweeps once from all-before to its resting place
  function sweep() {
    if (swept) return;
    swept = true;
    if (reduce.matches || touched) return;
    const t0 = performance.now() + 350;
    setPos(100);
    const step = (now) => {
      if (touched) return;
      const k = clamp((now - t0) / 900, 0, 1);
      setPos(100 - (100 - REST) * (k === 1 ? 1 : 1 - Math.pow(2, -10 * k)));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  const follow = (e) => { const r = cmp.getBoundingClientRect(); setPos(((e.clientX - r.left) / r.width) * 100); };
  let drag = null;
  cmp.addEventListener('pointerdown', (e) => {
    // on touch only the handle drags; a swipe elsewhere on the picture still moves between rooms
    if (e.button !== 0 || (e.pointerType === 'touch' && !e.target.closest('.cmp-knob'))) return;
    touched = true; drag = e.pointerId;
    cmp.setPointerCapture(drag);
    follow(e);
  });
  cmp.addEventListener('pointermove', (e) => { if (e.pointerId === drag) follow(e); });
  for (const end of ['pointerup', 'pointercancel']) cmp.addEventListener(end, (e) => { if (e.pointerId === drag) drag = null; });
  knob.addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const to = { ArrowLeft: pos - 5, ArrowDown: pos - 5, ArrowRight: pos + 5, ArrowUp: pos + 5, PageDown: pos - 20, PageUp: pos + 20, Home: 0, End: 100 }[e.key];
    if (to === undefined) return;
    e.preventDefault(); touched = true; setPos(to);
  });

  // ---- position: fades, nav state, progress
  let ticking = false;
  function paint() {
    ticking = false;
    const x = track.scrollLeft, w = width();
    panels.forEach((p, i) => {
      const s = clamp((i * w - x) / w, -1, 1);
      p.style.setProperty('--s', s.toFixed(4));
      p.style.setProperty('--d', Math.abs(s).toFixed(4));
    });
    assemble();
    const max = (panels.length - 1) * w;
    progress.style.width = (max > 0 ? (x / max) * 100 : 0) + '%';
    const now = clamp(Math.round(x / w), 0, panels.length - 1);
    if (now !== index) setActive(now);
  }
  function setActive(i) {
    index = i;
    document.body.dataset.room = i;
    if (panels[i].contains(cmp)) sweep();
    navLinks.forEach((a, n) => a.setAttribute('aria-current', n === i ? 'true' : 'false'));
    prev.disabled = i === 0;
    next.disabled = i === panels.length - 1;
    const id = panels[i].id;
    if (location.hash !== '#' + id) history.replaceState(null, '', i === 0 ? location.pathname : '#' + id);
  }
  // while the rooms move, their layers get will-change; it comes off when the scroll settles
  let settle = 0;
  const still = () => { clearTimeout(settle); track.classList.remove('is-moving'); };
  track.addEventListener('scroll', () => {
    if (!ticking) { ticking = true; requestAnimationFrame(paint); }
    track.classList.add('is-moving');
    clearTimeout(settle); settle = setTimeout(still, 250);
  }, { passive: true });
  track.addEventListener('scrollend', still);
  addEventListener('resize', () => { goTo(index, true); paint(); });

  // ---- vertical wheel turns one page at a time (a trackpad's sideways swipe stays native)
  let wheelLock = false, wheelTimer = 0, lockedAt = 0, acc = 0;
  track.addEventListener('wheel', (e) => {
    if (e.ctrlKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;
    // a room taller than the screen scrolls itself first (phones and short windows)
    const room = panels[index];
    const canScroll = room.scrollHeight > room.clientHeight + 1;
    if (canScroll) {
      const atTop = room.scrollTop <= 0, atEnd = room.scrollTop + room.clientHeight >= room.scrollHeight - 1;
      if ((e.deltaY > 0 && !atEnd) || (e.deltaY < 0 && !atTop)) return;
    }
    e.preventDefault();
    clearTimeout(wheelTimer);
    wheelTimer = setTimeout(() => { if (performance.now() - lockedAt > 450) { wheelLock = false; acc = 0; } }, 160);
    if (wheelLock) return;
    acc += e.deltaY;
    if (Math.abs(acc) < 24) return;
    wheelLock = true; lockedAt = performance.now();
    goTo(index + Math.sign(acc));
    acc = 0;
  }, { passive: false });

  // ---- keys
  addEventListener('keydown', (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const t = e.target;
    // these use the arrow keys themselves: the 3D viewer turns, a long command scrolls sideways
    if (t.closest && t.closest('input, textarea, select, [contenteditable], model-viewer, .cmd code, .cmp-knob')) return;
    const map = { ArrowRight: 1, ArrowLeft: -1, PageDown: 1, PageUp: -1 };
    if (e.key in map) { e.preventDefault(); goTo(index + map[e.key]); }
    else if (e.key === ' ' && !(t.closest && t.closest('button, a'))) { e.preventDefault(); goTo(index + (e.shiftKey ? -1 : 1)); }
    else if (e.key === 'Home') { e.preventDefault(); goTo(0); }
    else if (e.key === 'End') { e.preventDefault(); goTo(panels.length - 1); }
  });

  // ---- nav, arrows, "Scroll", "Back to start"
  document.addEventListener('click', (e) => {
    const go = e.target.closest('[data-go]');
    const step = e.target.closest('[data-step]');
    if (go) { e.preventDefault(); goTo(+go.dataset.go); }
    else if (step) { goTo(index + +step.dataset.step); }
  });

  // ---- the 3D disguise: a real model in <model-viewer>, worn by the mask on Home
  const model = document.getElementById('disguise3d');
  // keyboard focus lands inside the viewer's shadow DOM, where :focus-visible on the element never matches
  let keyboard = false;
  addEventListener('keydown', () => { keyboard = true; }, true);
  addEventListener('pointerdown', () => { keyboard = false; }, true);
  if (model) {
    model.addEventListener('focusin', () => model.classList.toggle('is-key-focus', keyboard));
    model.addEventListener('focusout', () => model.classList.remove('is-key-focus'));
  }
  // its three parts come together when it first appears, drift apart as Home leaves and meet again on the way back: the model carries an
  // "assemble" animation, 0 s apart to 1 s together, and the scroll position sets the time in it.
  // "assemble-narrow" keeps the parts closer, so the stage, no wider than the mask, doesn't cut them off
  const modelRoom = panels.findIndex((p) => p.contains(model));
  let partsReady = false, partsAt = 1, partsRaf = 0, partsLast = 0, partsPace = 450; // slower the first time, so it is seen
  function assemble() {
    if (!partsReady || partsRaf) return;
    partsLast = performance.now();
    partsRaf = requestAnimationFrame(moveParts);
  }
  function partsGoal() {
    const away = Math.abs(modelRoom - track.scrollLeft / width());
    return reduce.matches ? 1 : clamp((0.7 - away) / 0.6, 0, 1);
  }
  function moveParts(now) {
    const goal = partsGoal();
    // follow a little behind the scroll, so the parts click together just after the room stops
    partsAt += (goal - partsAt) * (1 - Math.exp(-Math.max(0, now - partsLast) / partsPace));
    partsLast = now;
    const done = Math.abs(goal - partsAt) < 0.002;
    if (done) { partsAt = goal; partsPace = 200; }
    model.currentTime = Math.min(partsAt, 0.999); // 1 would wrap round to 0
    partsRaf = done ? 0 : requestAnimationFrame(moveParts);
  }
  if (model) model.addEventListener('load', () => {
    model.parentElement.classList.add('is-on');
    if (!model.availableAnimations.includes('assemble')) return;
    pickSpread();
    model.pause();
    partsReady = true;
    partsAt = reduce.matches ? 1 : 0;
    assemble();
  });
  function pickSpread() {
    const name = model.clientWidth < model.clientHeight * 1.4 ? 'assemble-narrow' : 'assemble';
    if (model.animationName !== name) model.animationName = name;
  }
  addEventListener('resize', () => { if (partsReady) { pickSpread(); assemble(); } });
  let viewerLoaded = false;
  function loadViewer() {
    if (viewerLoaded || !model) return;
    viewerLoaded = true;
    const s = document.createElement('script');
    s.type = 'module'; s.src = 'assets/vendor/model-viewer.min.js';
    document.head.appendChild(s);
  }
  if (model) {
    // with a mouse you can drag it round; on touch, a swipe still moves between rooms
    const fine = matchMedia('(hover: hover) and (pointer: fine)');
    const setControls = () => model.toggleAttribute('camera-controls', fine.matches);
    const setRotate = () => model.toggleAttribute('auto-rotate', !reduce.matches);
    setControls(); setRotate();
    fine.addEventListener('change', setControls);
    reduce.addEventListener('change', setRotate);
    // after the page itself, so the headline and the mask never wait for the 3D
    if (document.readyState === 'complete') loadViewer(); else addEventListener('load', loadViewer);
  }

  // ---- copy buttons
  document.querySelectorAll('.copy-btn').forEach((btn) => {
    btn.setAttribute('aria-label', 'Copy command');
    btn.addEventListener('click', async () => {
      const text = btn.previousElementSibling.textContent;
      try { await navigator.clipboard.writeText(text); } catch { return; }
      btn.textContent = 'Copied'; btn.classList.add('is-done');
      clearTimeout(btn._t);
      btn._t = setTimeout(() => { btn.textContent = 'Copy'; btn.classList.remove('is-done'); }, 1600);
    });
  });

  // ---- a long command fades at its cut edge until it's scrolled to the end
  document.querySelectorAll('.cmd code').forEach((code) => {
    const check = () => code.classList.toggle('is-clipped', code.scrollLeft + code.clientWidth < code.scrollWidth - 2);
    code.addEventListener('scroll', check, { passive: true });
    addEventListener('resize', check);
    check();
  });

  // ---- start where the link points
  const start = panels.findIndex((p) => '#' + p.id === location.hash);
  setActive(Math.max(0, start));
  requestAnimationFrame(() => { if (start > 0) goTo(start, true); paint(); });
})();
