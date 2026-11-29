// Reopen Windows: videos - the part in each page.
//
// Reports this page's videos (place, paused or playing) to the extension,
// and after a restore puts a saved one back. While a restore's plan lasts, a
// video that starts by itself in a page nobody has clicked in yet is paused:
// a browser starts a restored tab's video as soon as the tab is shown, and a
// site may start it again after it was paused (measured 2026-11-29: YouTube
// did, twice).

(() => {
  let ins = null;          // {item, guardUntil, holdUntil, plan} from the extension
  let applied = false;
  let target = null;       // the video the saved one was put back into
  let held = null;         // a saved playing video waiting for the sound to come back
  let localGuard = 0;      // a tab put back late (loaded when shown) is guarded a while too
  const told = new WeakSet();
  // A site that starts a video again every time it is paused would make it
  // flicker: after this many pauses it is left playing (YouTube needs 3-4:
  // page loaded, tab shown, ad over, its own "continue")
  const MAX_PAUSES = 10;
  const pauses = new WeakMap();

  function now() { return Date.now() / 1000; }

  // Tells page.js whether the page's own play() is refused now:
  // wait (not known yet), guard (refused until the page is used), open.
  function mode() {
    if (!ins) return "open";
    if (held) return "guard";                              // waits for the sound
    if (!guarding()) return "open";
    if (ins.item && !ins.item.paused) return "open";       // its saved video plays (its ad first)
    return "guard";
  }
  let modeTimer = null;
  function setMode(m) {
    const root = document.documentElement;
    if (root) root.setAttribute("data-reopen-windows", m || mode());
    clearTimeout(modeTimer);
    if (!m && ins && guarding()) {                         // open again when the guard ends
      modeTimer = setTimeout(() => setMode(), (Math.max(ins.guardUntil, localGuard) - now()) * 1000 + 50);
    }
  }
  setMode("wait");

  function send(msg) {
    try {
      chrome.runtime.sendMessage(msg).catch(() => {});
    } catch (e) { /* the extension was updated: this page reports again after a reload */ }
  }

  function videos() {
    return [...document.querySelectorAll("video, audio")];
  }

  // The page's main video: the one with a length that is playing, else the largest.
  function mainVideo() {
    const all = videos().filter(v => v.duration > 0 || v.duration === Infinity);
    return all.find(v => !v.paused) ||
      all.sort((a, b) => (b.clientWidth * b.clientHeight) - (a.clientWidth * a.clientHeight))[0] || null;
  }

  function adShowing() {     // YouTube plays an ad in the same video element first
    return !!document.querySelector(".ad-showing, .ad-interrupting");
  }

  function isLive(v) {
    return v.duration === Infinity || !!document.querySelector(".ytp-live");
  }

  // Watching a live stream at its live edge (not behind it): it comes back
  // live, not at a moment that is old by then.
  function atEdge(v) {
    if (!isLive(v) || !v.seekable.length) return isLive(v);
    return v.seekable.end(v.seekable.length - 1) - v.currentTime < 15;
  }

  // The saved moment can still be reached: always in a normal video (also a
  // live stream that has ended meanwhile), in a live stream only while the
  // site keeps it.
  function reachable(v, t) {
    if (!isLive(v)) return true;
    for (let i = 0; i < v.seekable.length; i++) {
      if (v.seekable.start(i) <= t && t <= v.seekable.end(i)) return true;
    }
    return false;
  }

  let reported = 0;
  function report() {
    const items = videos().filter(v => v.duration > 0 || v.duration === Infinity).map(v => ({
      position: isFinite(v.currentTime) ? v.currentTime : 0,
      duration: isFinite(v.duration) ? v.duration : -1,
      paused: v.paused && v !== held,          // held for the sound: it was playing
      ad: adShowing(),
      live: isLive(v),
      edge: atEdge(v),
      width: v.clientWidth, height: v.clientHeight,
      at: now(),
    }));
    if (!items.length && !reported) return;      // a page without videos says nothing
    reported = items.length;
    send({type: "media", items: items});
  }

  function clicked() {       // the user has interacted with this page
    return navigator.userActivation && navigator.userActivation.hasBeenActive;
  }

  function guarding() {
    return ins && now() < Math.max(ins.guardUntil, localGuard);
  }

  function title() {
    return document.title.slice(0, 50);
  }

  function apply() {
    if (applied || !ins || !ins.item) return;
    const v = mainVideo();
    if (!v || adShowing()) return;
    const item = ins.item;
    applied = true;
    target = v;
    localGuard = now() + 60;
    setTimeout(() => setMode(), 0);
    let where = "";
    if (item.edge && isLive(v)) {
      where = "live";
    } else if (item.position > 0 && reachable(v, item.position)) {
      if (Math.abs(v.currentTime - item.position) > 1) v.currentTime = item.position;
      where = `at ${Math.round(item.position)} s`;
    } else if (item.position > 0) {
      where = `where the site starts it (${Math.round(item.position)} s is no longer kept)`;
    }
    let state;
    if (item.paused) {
      if (!clicked()) v.pause();
      state = clicked() ? "playing (you started it)" : "paused";
    } else if (ins.holdUntil > now() && !clicked()) {
      // the sound is still off: wait at the saved moment, so nothing is missed
      v.pause();
      held = v;
      setTimeout(release, (ins.holdUntil - now()) * 1000);
      state = "waiting for the sound";
    } else {
      if (v.paused) v.play().catch(() => {});
      state = "playing";
    }
    send({type: "done", text: `"${title()}" back ${where}, ${state}`});
  }

  function release(why) {
    if (!held) return;
    const v = held;
    held = null;
    setMode();
    v.play().catch(() => {});
    send({type: "log", text: `"${title()}" playing now ${why || "(the sound did not come back in time)"}`});
  }

  function onPlay(e) {
    const v = e.target;
    if (!(v instanceof HTMLMediaElement) || v.paused) return;   // one start fires "play" and "playing"
    if (ins && ins.item && !applied) {
      apply();
      if (applied) return;
    }
    if (clicked()) return;                               // you started it
    if (v !== held && !guarding()) return;
    const playing = ins.item && !ins.item.paused;
    if (v !== held && playing && (v === target || adShowing())) return;   // the saved playing one, or its ad
    const n = (pauses.get(v) || 0) + 1;
    pauses.set(v, n);
    if (n > MAX_PAUSES) {
      if (n === MAX_PAUSES + 1) {
        send({type: "log", text: `"${title()}" started again ${MAX_PAUSES} times after being paused: left playing`});
      }
      if (v === held) held = null;
      return;
    }
    v.pause();
    if (v === held) return;                              // waits for the sound
    if (!told.has(v)) {
      told.add(v);
      send({type: "paused", text: `paused "${title()}"${adShowing() ? " (an ad)" : ""}: it started by itself`});
    }
  }

  let timer = null;
  function soon() {
    clearTimeout(timer);
    timer = setTimeout(report, 300);
  }

  for (const ev of ["play", "playing"]) document.addEventListener(ev, onPlay, true);
  for (const ev of ["pause", "seeked", "loadedmetadata", "emptied", "ended"]) document.addEventListener(ev, () => {
    soon();
    if (ev === "loadedmetadata") apply();
  }, true);
  setInterval(report, 5000);         // the place moves on while playing
  setTimeout(report, 500);

  function take(newIns) {
    if (!newIns || (ins && ins.plan === newIns.plan)) {     // nothing to do, or this plan is here already
      setMode();
      return;
    }
    ins = newIns;
    applied = false;
    setMode();
    apply();
    for (const v of videos()) if (!v.paused) onPlay({target: v});
  }

  chrome.runtime.onMessage.addListener(msg => {
    if (msg.type === "plan") take(msg.ins);
    else if (msg.type === "resume") release("(the sound is on again)");
  });
  try {
    chrome.runtime.sendMessage({type: "hello"}).then(take).catch(() => setMode("open"));
  } catch (e) {
    setMode("open");             // no extension context: never hold the page's videos back
  }
})();
