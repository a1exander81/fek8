() => {
  // fek8: always dark, plus the before/after divider on finished swaps.
  document.body.classList.add("dark");

  const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

  const setPos = (cmp, pct) => {
    const p = Math.min(100, Math.max(0, pct));
    cmp._pos = p;
    cmp.style.setProperty("--pos", `${p}%`);
    cmp.dataset.edge = p <= 0.5 ? "after" : p >= 99.5 ? "before" : "";
    const knob = cmp.querySelector(".fs-cmp-knob");
    if (knob) {
      knob.setAttribute("aria-valuenow", String(Math.round(p)));
      knob.setAttribute("aria-valuetext", `${Math.round(p)}% before, ${100 - Math.round(p)}% after`);
    }
  };

  // when a result arrives the divider sweeps once from all-before to the middle
  const sweep = (cmp) => {
    if (reduceMotion.matches) return setPos(cmp, 50);
    const t0 = performance.now();
    const step = (now) => {
      if (cmp._touched) return;
      const k = Math.min(1, (now - t0) / 600);
      setPos(cmp, 100 - 50 * (k === 1 ? 1 : 1 - Math.pow(2, -10 * k)));
      if (k < 1) requestAnimationFrame(step);
    };
    setPos(cmp, 100);
    requestAnimationFrame(step);
  };
  const setup = () => document.querySelectorAll(".fs-cmp").forEach((cmp) => {
    if (cmp._ready) return;
    cmp._ready = true;
    sweep(cmp);
  });
  // Gradio renders after this runs and re-renders often, so these patches re-apply on every DOM change.
  const dropNames = {
    "fs-drop-src": "Drop face photos or a face set (.fsz)",
    "fs-drop-dst": "Drop photos or videos",
    "fs-drop-set-src": "Drop photos or videos of one person",
    "fs-drop-set": "Drop a face set (.fsz) to edit it",
    "fs-drop-extras": "Drop photos or videos to process",
  };
  const baseTitle = document.title || "fek8";
  const patch = () => {
    // Gradio measures tab widths with hidden copies of the tab bar; keep them out of focus and screen readers
    document.querySelectorAll(".tab-container.visually-hidden").forEach((el) => {
      if (!el.inert) { el.inert = true; el.setAttribute("aria-hidden", "true"); }
    });
    // the visible drop-zone text is drawn in CSS, so give each zone the same accessible name
    for (const [cls, name] of Object.entries(dropNames)) {
      document.querySelectorAll(`.${cls} button.boundedheight, .${cls} input[type="file"]`).forEach((el) => {
        if (el.getAttribute("aria-label") !== name) el.setAttribute("aria-label", name);
      });
    }
    // on narrow screens the tabs that don't fit move into a menu whose button is an unlabelled icon
    document.querySelectorAll(".tabs .overflow-menu > button").forEach((el) => {
      if (el.getAttribute("aria-label") !== "More tabs") el.setAttribute("aria-label", "More tabs");
    });
    // Gradio names each radio button on its own, so a set of options isn't one group: arrow keys do nothing
    // and every option is a separate Tab stop. One name per block makes it a real radio group.
    document.querySelectorAll(".block[id]").forEach((block) => {
      const name = `fs-radio-${block.id}`;
      block.querySelectorAll('input[type="radio"]').forEach((el) => { if (el.name !== name) el.name = name; });
    });
    // empty picture boxes carry aria-label="Empty value" on a plain div, which has no role to name
    document.querySelectorAll(".unpadded_box[aria-label]:not([role])").forEach((el) => el.removeAttribute("aria-label"));
    // one main landmark around the tabs
    const app = document.querySelector(".gradio-container main, .gradio-container .main");
    if (app && !app.getAttribute("role") && app.tagName !== "MAIN") app.setAttribute("role", "main");
    // the browser tab shows swap progress, so it can be followed from another window
    const prog = document.querySelector("#fs-progress .fs-prog[data-pct]");
    const want = prog ? `${prog.dataset.pct}% · ${baseTitle}` : document.querySelector("#fs-progress .fs-prog.is-done") ? `Done · ${baseTitle}` : baseTitle;
    if (document.title !== want) document.title = want;
  };
  new MutationObserver(() => { setup(); patch(); }).observe(document.body, { childList: true, subtree: true });
  patch();

  // drag anywhere on the picture
  document.addEventListener("pointerdown", (e) => {
    const frame = e.target.closest && e.target.closest(".fs-cmp-frame");
    if (!frame || e.button !== 0) return;
    const cmp = frame.closest(".fs-cmp");
    cmp._touched = true;
    const move = (ev) => {
      const r = frame.getBoundingClientRect();
      setPos(cmp, ((ev.clientX - r.left) / r.width) * 100);
    };
    const end = () => {
      frame.removeEventListener("pointermove", move);
      frame.removeEventListener("pointerup", end);
      frame.removeEventListener("pointercancel", end);
    };
    move(e);
    frame.setPointerCapture(e.pointerId);
    frame.addEventListener("pointermove", move);
    frame.addEventListener("pointerup", end);
    frame.addEventListener("pointercancel", end);
  });

  // the knob is a keyboard slider
  document.addEventListener("keydown", (e) => {
    const knob = e.target.closest && e.target.closest(".fs-cmp-knob");
    if (!knob) return;
    const cmp = knob.closest(".fs-cmp");
    const p = cmp._pos ?? 50;
    const d = e.shiftKey ? 10 : 2;
    const next = { ArrowLeft: p - d, ArrowDown: p - d, ArrowRight: p + d, ArrowUp: p + d, PageDown: p - 10, PageUp: p + 10, Home: 0, End: 100 }[e.key];
    if (next === undefined) return;
    e.preventDefault();
    cmp._touched = true;
    setPos(cmp, next);
  });

  // videos: the swapped clip leads, the original follows from the same moment (offset = trim start)
  const parts = (el) => {
    const cmp = el.closest(".fs-cmp");
    if (!cmp) return null;
    return {
      cmp,
      after: cmp.querySelector('video[data-role="after"]'),
      before: cmp.querySelector('video[data-role="before"]'),
      offset: Number(cmp.dataset.offset) || 0,
    };
  };
  const clock = (s) => {
    s = Math.max(0, Math.floor(s || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };
  const follow = (p, force) => {
    if (!p.before || !p.after || p.before.readyState < 1) return;
    const want = Math.min(p.after.currentTime + p.offset, (p.before.duration || Infinity) - 0.05);
    if (force || Math.abs(p.before.currentTime - want) > 0.12) p.before.currentTime = want;
  };
  const paint = (p) => {
    const a = p.after;
    p.cmp.toggleAttribute("data-playing", !a.paused && !a.ended);
    const play = p.cmp.querySelector(".fs-cmp-play");
    if (play) play.setAttribute("aria-label", a.paused || a.ended ? "Play" : "Pause");
    const seek = p.cmp.querySelector(".fs-cmp-seek");
    if (seek && a.duration) {
      seek.value = String(Math.round((a.currentTime / a.duration) * 1000));
      seek.style.setProperty("--fill", `${(a.currentTime / a.duration) * 100}%`);
    }
    const time = p.cmp.querySelector(".fs-cmp-time");
    if (time) time.textContent = a.duration ? `${clock(a.currentTime)} / ${clock(a.duration)}` : clock(a.currentTime);
  };

  document.addEventListener("click", (e) => {
    const play = e.target.closest && e.target.closest(".fs-cmp-play");
    if (play) {
      const p = parts(play);
      if (p.after.paused || p.after.ended) p.after.play().catch(() => {});
      else p.after.pause();
      return;
    }
    const mute = e.target.closest && e.target.closest(".fs-cmp-mute");
    if (mute) {
      const p = parts(mute);
      p.after.muted = !p.after.muted;
      p.cmp.toggleAttribute("data-muted", p.after.muted);
      mute.setAttribute("aria-label", p.after.muted ? "Unmute" : "Mute");
    }
  });

  document.addEventListener("input", (e) => {
    if (!e.target.matches || !e.target.matches(".fs-cmp-seek")) return;
    const p = parts(e.target);
    if (!p.after.duration) return;
    p.after.currentTime = (Number(e.target.value) / 1000) * p.after.duration;
    follow(p, true);
    paint(p);
  });

  // media events don't bubble, so listen in the capture phase
  for (const type of ["loadedmetadata", "play", "pause", "ended", "seeked", "timeupdate"]) {
    document.addEventListener(type, (e) => {
      const v = e.target;
      if (!(v instanceof HTMLVideoElement) || !v.dataset.role) return;
      const p = parts(v);
      if (!p || !p.after) return;
      if (v.dataset.role === "before") {
        if (type === "loadedmetadata") follow(p, true);
        return;
      }
      if (type === "play") { follow(p, true); if (p.before) p.before.play().catch(() => {}); }
      if (type === "pause" || type === "ended") { if (p.before) p.before.pause(); follow(p, true); }
      if (type === "seeked" || type === "loadedmetadata") follow(p, true);
      if (type === "timeupdate") follow(p, false);
      paint(p);
    }, true);
  }
}
