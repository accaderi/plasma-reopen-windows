// Reopen Windows: videos - the part that talks to plasma-reopen-windows.
//
// Content scripts (one per page and frame) report their videos here; the
// program on this computer asks for the list when it saves, and sends what
// to put back when it restores ("plan"). Nothing leaves this computer.

const HOST = "org.plasma_reopen_windows.browser";
let port = null;
let plan = null;                 // {items: [{url, position, paused, live}], until}
const media = new Map();         // "tab:frame" -> {tab, frame, url, items: [...]}, kept up to date

// The same address, whatever changes while it is used: the #part, and the
// place in a video some sites add (YouTube's t=).
function pageKey(url) {
  try {
    const u = new URL(url);
    u.hash = "";
    for (const p of ["t", "start", "si", "pp"]) u.searchParams.delete(p);
    return u.toString().replace(/\/$/, "");
  } catch (e) {
    return url || "";
  }
}

function connect() {
  try {
    port = chrome.runtime.connectNative(HOST);
  } catch (e) {
    port = null;
    return;
  }
  port.onMessage.addListener(fromHost);
  port.onDisconnect.addListener(() => {
    port = null;
    setTimeout(connect, 10000);        // the program was updated, or is not installed yet
  });
}

function log(text) {
  if (port) port.postMessage({type: "log", text: text});
}

// What a page should do with its videos now: put a saved one back (once,
// whenever its tab first loads: a tab in the background loads only when it
// is shown), and pause the ones that start by themselves while the plan lasts.
function instructionsFor(url) {
  if (!plan) return null;
  const key = pageKey(url);
  const item = plan.items.find(i => pageKey(i.url) === key && !i.done);
  if (!item && Date.now() / 1000 > plan.until) return null;
  return {item: item || null, guardUntil: plan.until, holdUntil: plan.holdUntil || 0, plan: plan.until};
}

async function fromHost(msg) {
  if (msg.type === "list") {
    const tabs = await chrome.tabs.query({});
    const byId = new Map(tabs.map(t => [t.id, t]));
    const out = [];
    for (const m of media.values()) {
      const t = byId.get(m.tab);
      if (!t) continue;
      for (const v of m.items) {
        out.push(Object.assign({}, v, {url: t.url, title: t.title, window: t.windowId, active: t.active,
                                       frame: m.frame}));
      }
    }
    port.postMessage({type: "list", id: msg.id, media: out});
  } else if (msg.type === "plan") {
    // the same plan again (the helper was started again): what is back stays back
    if (plan && plan.until === msg.until) {
      port.postMessage({type: "plan", id: msg.id, ok: true});
      return;
    }
    plan = {items: msg.items || [], until: msg.until || 0, holdUntil: msg.hold_until || 0};
    // pages already open (a profile loaded while the browser runs)
    const tabs = await chrome.tabs.query({});
    for (const t of tabs) {
      const ins = instructionsFor(t.url);
      if (ins) chrome.tabs.sendMessage(t.id, {type: "plan", ins: ins}).catch(() => {});
    }
    port.postMessage({type: "plan", id: msg.id, ok: true});
  } else if (msg.type === "resume") {
    // the sound is on again: saved playing videos waiting for it start now
    if (plan) plan.holdUntil = 0;
    for (const t of await chrome.tabs.query({})) chrome.tabs.sendMessage(t.id, {type: "resume"}).catch(() => {});
    port.postMessage({type: "resume", id: msg.id, ok: true});
  }
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!sender.tab) return;
  const key = sender.tab.id + ":" + sender.frameId;
  if (msg.type === "media") {
    if (msg.items.length) media.set(key, {tab: sender.tab.id, frame: sender.frameId, items: msg.items});
    else media.delete(key);
  } else if (msg.type === "hello") {
    reply(instructionsFor(sender.tab.url));
    return;
  } else if (msg.type === "done") {
    // a saved video is back: not given to another page with the same address
    if (plan) {
      const item = plan.items.find(i => pageKey(i.url) === pageKey(sender.tab.url) && !i.done);
      if (item) item.done = true;
    }
    log(msg.text);
  } else if (msg.type === "paused" || msg.type === "log") {
    log(msg.text);
  }
});

chrome.tabs.onRemoved.addListener(tab => {
  for (const k of [...media.keys()]) if (k.startsWith(tab + ":")) media.delete(k);
});

// Pages open before the extension was added (or updated) have no page part
// yet: Chrome adds it only to pages loaded later. Added to them now.
chrome.runtime.onInstalled.addListener(async () => {
  for (const t of await chrome.tabs.query({})) {
    if (!/^(https?|file):/.test(t.url || "")) continue;
    const target = {tabId: t.id, allFrames: true};
    chrome.scripting.executeScript({target, files: ["page.js"], world: "MAIN"}).catch(() => {});
    chrome.scripting.executeScript({target, files: ["content.js"]}).catch(() => {});
  }
});

connect();
