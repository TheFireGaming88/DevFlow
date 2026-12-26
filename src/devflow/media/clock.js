// Runs in the page before its own scripts. Time stands still and moves one frame at a time,
// so that every frame of a video shows exactly its own moment, however long it takes to draw.
(() => {
  const realFrame = window.requestAnimationFrame.bind(window);
  const realEvery = window.setInterval.bind(window);
  const realStop = window.clearInterval.bind(window);
  const RealDate = Date;
  const epoch = RealDate.UTC(2026, 0, 1, 12);
  let now = 0;
  let count = 0;
  let frames = new Map();
  const timers = new Map();
  const born = new WeakMap(); // when an animation was first seen
  let seed = 1;

  window.performance.now = () => now;
  window.Date = class extends RealDate {
    constructor(...given) { given.length ? super(...given) : super(epoch + now); }
    static now() { return epoch + now; }
  };
  Math.random = () => { // the same page gives the same picture (mulberry32)
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  window.requestAnimationFrame = (call) => { frames.set(++count, call); return count; };
  window.cancelAnimationFrame = (id) => { frames.delete(id); };
  const later = (call, wait, every, given) => {
    wait = Math.max(Number(wait) || 0, 0);
    timers.set(++count, { at: now + wait, call, every: every ? Math.max(wait, 1) : 0, given });
    return count;
  };
  window.setTimeout = (call, wait, ...given) => later(call, wait, false, given);
  window.setInterval = (call, wait, ...given) => later(call, wait, true, given);
  window.clearTimeout = window.clearInterval = (id) => { timers.delete(id); };

  const report = (error) => console.error(error?.stack || String(error));
  const guarded = (call, ...given) => {
    try { typeof call === "function" ? call(...given) : (0, eval)(call); } catch (error) { report(error); }
  };
  const ring = (until) => { // every timer due by then, in order
    for (let i = 0; i < 100000; i++) {
      let next = null;
      for (const [id, timer] of timers) {
        if (timer.at <= until && (!next || timer.at < next[1].at)) next = [id, timer];
      }
      if (!next) return;
      const [id, timer] = next;
      now = Math.max(now, timer.at);
      if (timer.every) timer.at += timer.every; else timers.delete(id);
      guarded(timer.call, ...timer.given);
    }
  };
  // While the page loads, what it put off "for a moment" still happens.
  const loading = realEvery(() => ring(0), 10);

  const seek = (video, seconds) => new Promise((done) => {
    video.pause();
    const wanted = Math.max(seconds - Number(video.dataset.at || 0), 0) + Number(video.dataset.from || 0);
    const time = Number.isFinite(video.duration) ? Math.min(wanted, Math.max(video.duration - 0.05, 0)) : wanted;
    if (video.readyState >= 2 && Math.abs(video.currentTime - time) < 0.001) return done();
    video.addEventListener("seeked", done, { once: true });
    video.addEventListener("error", done, { once: true });
    video.currentTime = time;
  });

  window.__devflow = {
    async ready() {
      await document.fonts.ready;
      await Promise.all([...document.images].map((i) => i.decode().catch(() => report(`this picture cannot be shown: ${i.getAttribute("src")}`))));
      await Promise.all([...document.querySelectorAll("video")].map((v) => v.readyState >= 2 || v.error ? null : new Promise((done) => {
        for (const kind of ["loadeddata", "error"]) v.addEventListener(kind, done, { once: true });
        v.preload = "auto"; v.load();
      })));
      await window.ready;
      realStop(loading);
    },
    // `hurry`: on the way to a later moment. Scripts run, nothing is drawn: a stage leaves what it
    // would have drawn in `owed`, so that a page that draws only once is not left empty.
    owed: new Map(),
    hurry: false,
    async to(time, hurry = false) {
      this.hurry = hurry;
      ring(time);
      now = time;
      const due = frames;
      frames = new Map();
      for (const call of due.values()) guarded(call, now);
      for (const animation of document.getAnimations()) {
        if (!born.has(animation)) { born.set(animation, now); animation.pause(); }
        animation.currentTime = now - born.get(animation);
      }
      await Promise.all([...document.querySelectorAll("video")].filter((v) => !v.error).map((v) => seek(v, now / 1000)));
      if (hurry) return;
      for (const draw of this.owed.values()) guarded(draw);
      this.owed.clear();
      await new Promise((done) => realFrame(() => realFrame(done)));
    },
    // The page's own soundtrack(context, seconds), rendered without playing it.
    async sound(seconds) {
      if (typeof window.soundtrack !== "function") return null;
      const rate = 48000;
      const context = new OfflineAudioContext(2, Math.ceil(seconds * rate), rate);
      await window.soundtrack(context, seconds);
      const made = await context.startRendering();
      const left = made.getChannelData(0);
      const right = made.getChannelData(1);
      let peak = 0;
      for (const side of [left, right]) for (const v of side) peak = Math.max(peak, Math.abs(v));
      const scale = peak > 0.89 ? 0.89 / peak : 1; // too loud would crackle
      const bytes = new Uint8Array(left.length * 4);
      const view = new DataView(bytes.buffer);
      const put = (at, value) => view.setInt16(at, Math.max(-1, Math.min(1, value)) * 32767, true);
      for (let i = 0; i < left.length; i++) { put(i * 4, left[i] * scale); put(i * 4 + 2, right[i] * scale); }
      let text = "";
      for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
      return btoa(text);
    },
  };
})();
