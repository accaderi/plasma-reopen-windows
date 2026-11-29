// Reopen Windows: videos - the part in the page's own world.
//
// Pausing a video when it starts is a split second late: the first sound is
// already out (measured 2026-11-29: a tab loaded when clicked started its
// video audibly). So while the extension protects this page after a restore
// (content.js sets data-reopen-windows on <html>), the page's own play()
// is refused the way Chrome refuses autoplay (sites expect that and show the
// video paused). After a click or a key in the page, play() always works.
// The extension's own play() (content.js, another world) is not affected.

(() => {
  const proto = HTMLMediaElement.prototype;
  if (proto.play.__reopenWindows) return;
  const play = proto.play;

  function mode() {
    return document.documentElement ? document.documentElement.getAttribute("data-reopen-windows") : null;
  }

  function used() {
    return navigator.userActivation && navigator.userActivation.hasBeenActive;
  }

  function refused() {
    return Promise.reject(new DOMException("play() refused: this page was restored and not used yet",
                                           "NotAllowedError"));
  }

  function guarded(...args) {
    if (used()) return play.apply(this, args);
    const m = mode();
    if (m === "guard") return refused();
    if (m !== "wait") return play.apply(this, args);
    // the extension has not said yet whether this page is protected (a few ms)
    return new Promise((resolve, reject) => {
      const start = Date.now();
      const look = () => {
        const now = mode();
        if (now === "wait" && Date.now() - start < 1500) return setTimeout(look, 15);
        if (now === "guard" && !used()) return refused().catch(reject);
        play.apply(this, args).then(resolve, reject);
      };
      look();
    });
  }
  guarded.__reopenWindows = true;
  proto.play = guarded;
})();
