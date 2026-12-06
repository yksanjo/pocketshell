import init, { Node, take_logs } from "./pkg/pocketshell_web.js?v=8";

const $ = (id) => document.getElementById(id);
const LS_SECRET = "pocketshell.secret";
const LS_HOST = "pocketshell.host";

function setStatus(text, color) {
  $("statustext").textContent = text;
  $("dot").style.background = `var(--${color})`;
}
function show(id) {
  for (const s of document.querySelectorAll(".screen")) s.classList.toggle("on", s.id === id);
}
const hex = (bytes) => Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
const short = (k) => k.slice(0, 10) + "…";

let node = null;
let session = null;

// ---------- diagnostics (no console on a phone) ----------
const T0 = performance.now();
const events = [];
let irohLog = "";
let wasmReady = false;
function diag(msg) { events.push(`[${((performance.now() - T0) / 1000).toFixed(1)}s] ${msg}`); }
function pullLogs() {
  if (!wasmReady) return;
  irohLog += take_logs();
  if (irohLog.length > 120000) irohLog = irohLog.slice(-100000);
}
setInterval(pullLogs, 1000);
function diagText() {
  pullLogs();
  return [
    `pocketshell web diagnostics  ${new Date().toISOString()}`,
    `page: ${location.origin}${location.pathname}`,
    `browser: ${navigator.userAgent}`,
    `online (navigator): ${navigator.onLine}`,
    `this key: ${node ? node.public_key() : "(not started)"}`,
    `relay: ${node ? node.relay_info() : "(not started)"}`,
    `paired host: ${localStorage.getItem("pocketshell.host") || "(none)"}`,
    `protection: ${loadVault()?.mode || "none"}`,
    "", "--- events ---", ...events, "", "--- iroh log ---", irohLog || "(empty)",
  ].join("\n");
}

// ---------- Face ID / passkey vault ----------
// mode "prf":  the iroh secret key is AES-GCM encrypted with a key that only the
//              passkey can produce (WebAuthn PRF). Nothing usable is stored in the clear.
// mode "gate": the browser has no PRF support; Face ID is required to start, but the
//              key itself is stored unencrypted. Weaker, and the UI says so.
const LS_VAULT = "pocketshell.vault";
const enc8 = new TextEncoder();
const rand = (n) => crypto.getRandomValues(new Uint8Array(n));
const b64 = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf)));
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const loadVault = () => { try { return JSON.parse(localStorage.getItem(LS_VAULT)); } catch { return null; } };

async function aesKey(prfOut) {
  const base = await crypto.subtle.importKey("raw", prfOut, "HKDF", false, ["deriveKey"]);
  return crypto.subtle.deriveKey(
    { name: "HKDF", hash: "SHA-256", salt: new Uint8Array(32), info: enc8.encode("pocketshell vault v1") },
    base, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
}

// One Face ID prompt. Returns the PRF output (ArrayBuffer) or undefined if unsupported.
async function assertPasskey(credId, salt) {
  const cred = await navigator.credentials.get({ publicKey: {
    challenge: rand(32),
    rpId: location.hostname,
    allowCredentials: [{ type: "public-key", id: credId }],
    userVerification: "required",
    timeout: 60000,
    extensions: salt ? { prf: { eval: { first: salt } } } : {},
  } });
  return cred.getClientExtensionResults().prf?.results?.first;
}

function friendly(e) {
  if (e?.name === "NotAllowedError") return "Cancelled or timed out. Tap the button to try again.";
  return String(e?.message || e);
}

async function setupFaceId() {
  const salt = rand(32);
  const cred = await navigator.credentials.create({ publicKey: {
    rp: { name: "pocketshell", id: location.hostname },
    user: { id: rand(16), name: "pocketshell", displayName: "pocketshell" },
    challenge: rand(32),
    pubKeyCredParams: [{ type: "public-key", alg: -7 }, { type: "public-key", alg: -257 }],
    authenticatorSelection: { authenticatorAttachment: "platform", residentKey: "preferred", userVerification: "required" },
    timeout: 60000,
    extensions: { prf: { eval: { first: salt } } },
  } });
  const ext = cred.getClientExtensionResults().prf;
  let prfOut = ext?.results?.first;
  // Safari reports PRF support at creation but only returns output on a sign-in: second prompt.
  if (!prfOut && ext?.enabled !== false) {
    prfOut = await assertPasskey(cred.rawId, salt);
  }

  // Keep the existing identity (so an existing pairing survives), or make one.
  const secret = localStorage.getItem(LS_SECRET) || hex(rand(32));
  if (prfOut) {
    const iv = rand(12);
    const ct = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aesKey(prfOut), enc8.encode(secret));
    localStorage.setItem(LS_VAULT, JSON.stringify({ v: 1, mode: "prf", cred: b64(cred.rawId), salt: b64(salt), iv: b64(iv), ct: b64(ct) }));
    localStorage.removeItem(LS_SECRET);
  } else {
    localStorage.setItem(LS_SECRET, secret);
    localStorage.setItem(LS_VAULT, JSON.stringify({ v: 1, mode: "gate", cred: b64(cred.rawId) }));
  }
  return secret;
}

async function unlock() {
  const v = loadVault();
  if (v.mode === "prf") {
    const prfOut = await assertPasskey(unb64(v.cred), unb64(v.salt));
    if (!prfOut) throw new Error("This browser didn't return the passkey's key. Use Safari (iOS 18+).");
    try {
      const pt = await crypto.subtle.decrypt({ name: "AES-GCM", iv: unb64(v.iv) }, await aesKey(prfOut), unb64(v.ct));
      return new TextDecoder().decode(pt);
    } catch { throw new Error("Wrong passkey: could not decrypt this browser's key."); }
  }
  await assertPasskey(unb64(v.cred));
  return localStorage.getItem(LS_SECRET);
}

function vaultLabel() {
  const v = loadVault();
  if (!v) return "Not protected: anyone with this phone unlocked can open the terminal.";
  if (v.mode === "prf") return "Protected by Face ID: the key is encrypted and only your passkey can unlock it.";
  return "Face ID required to start, but this browser can't encrypt the key (no passkey PRF support). Use Safari on iOS 18+ for full protection.";
}

async function main() {
  await init({ module_or_path: "./pkg/pocketshell_web_bg.wasm?v=8" });
  wasmReady = true;
  diag("wasm loaded");
  const m = location.hash.match(/^#pair=(.+)$/);
  if (m) { $("ticket").value = decodeURIComponent(m[1]); history.replaceState(null, "", location.pathname); }

  if (loadVault()) { setStatus("locked", "dim"); show("lock"); }
  else { setStatus("not protected", "warn"); show("setup"); }
}

async function guarded(btn, errEl, fn) {
  btn.disabled = true; errEl.textContent = "";
  try { await start(await fn()); }
  catch (e) { errEl.textContent = friendly(e); }
  finally { btn.disabled = false; }
}
$("unlockbtn").onclick = () => guarded($("unlockbtn"), $("lockerr"), unlock);
$("setupbtn").onclick = () => guarded($("setupbtn"), $("setuperr"), setupFaceId);
$("skipbtn").onclick = () => guarded($("skipbtn"), $("setuperr"), async () => {
  let s = localStorage.getItem(LS_SECRET);
  if (!s) { s = hex(rand(32)); localStorage.setItem(LS_SECRET, s); }
  return s;
});
$("resetbtn").onclick = () => {
  const b = $("resetbtn");
  if (b.dataset.armed !== "1") { b.dataset.armed = "1"; b.textContent = "Tap again to erase this browser's key and pairing"; return; }
  localStorage.removeItem(LS_VAULT); localStorage.removeItem(LS_SECRET); localStorage.removeItem(LS_HOST);
  location.reload();
};
$("lockbtn").onclick = () => location.reload(); // drops the decrypted key from memory
$("protectbtn").onclick = () => { location.reload(); }; // back to setup screen

// iOS freezes Safari when the screen locks or you switch apps, which kills the
// connection. The host keeps the shell alive (tmux), so when we come back we
// simply reconnect. After 5 minutes away we auto-lock first, then resume after
// unlock.
let hiddenAt = 0;
let resumeWanted = false; // a terminal session was open when we went to the background
const LS_RESUME = "ps_resume"; // sessionStorage: survives the auto-lock reload
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    hiddenAt = Date.now();
    resumeWanted = !!session;
    return;
  }
  const away = hiddenAt ? Date.now() - hiddenAt : 0;
  if (node && loadVault() && away > 5 * 60 * 1000) {
    if (resumeWanted) sessionStorage.setItem(LS_RESUME, "1");
    location.reload();
  } else if (resumeWanted && away > 3000) {
    // Short app switches keep the live connection; anything longer is likely dead.
    diag("back after " + Math.round(away / 1000) + "s; reconnecting");
    resumeWanted = false;
    connectSession();
  }
});

async function start(secret) {
  diag("starting endpoint");
  setStatus("starting…", "dim");
  node = await Node.spawn(secret);
  for (const el of document.querySelectorAll(".mykey")) el.textContent = node.public_key();

  setStatus("reaching relay…", "warn");
  diag("endpoint started; waiting for relay");
  node.online().then(() => { diag("online via relay " + node.relay_info()); if (!session) setStatus("online", "ok"); });
  route();
  if (sessionStorage.getItem(LS_RESUME)) {
    sessionStorage.removeItem(LS_RESUME);
    if (localStorage.getItem(LS_HOST)) connectSession();
  }
}

function route() {
  for (const el of document.querySelectorAll(".protection")) el.textContent = vaultLabel();
  const locked = !!loadVault();
  $("lockbtn").style.display = locked ? "" : "none";
  $("protectbtn").style.display = locked ? "none" : "";
  const host = localStorage.getItem(LS_HOST);
  // A pairing link (#pair=...) always wins: the user is (re-)pairing, even if a host is saved.
  if ($("ticket").value.trim()) show("pair");
  else if (host) { $("hostkey").textContent = short(host); show("home"); }
  else show("pair");
}

$("pairbtn").onclick = async () => {
  const ticket = $("ticket").value.replace(/^\s*pocketshell pair\s+/, "").replace(/\s+--name.*$/, "").trim();
  if (!ticket) return;
  $("pairbtn").disabled = true; $("pairerr").textContent = "";
  setStatus("pairing…", "warn");
  diag("pair: dialing host " + ticket.slice(0, 10) + "… (relay: " + node.relay_info() + ")");
  try {
    const hostKey = await node.pair(ticket);
    localStorage.setItem(LS_HOST, hostKey);
    diag("paired with " + hostKey.slice(0, 10));
    $("ticket").value = "";
    setStatus("paired", "ok");
    route();
  } catch (e) {
    $("pairerr").textContent = String(e.message || e);
    diag("pair failed: " + String(e.message || e));
    setStatus("pairing failed", "bad");
  } finally { $("pairbtn").disabled = false; }
};

$("forgetbtn").onclick = () => {
  localStorage.removeItem(LS_HOST);
  route();
};

// ---------- terminal ----------
const term = new Terminal({
  fontFamily: "ui-monospace, Menlo, monospace",
  fontSize: 13,
  cursorBlink: true,
  scrollback: 5000,
  theme: { background: "#000000" },
});
const fit = new FitAddon.FitAddon();
term.loadAddon(fit);
let termOpened = false;
let ctrlArmed = false;
const enc = new TextEncoder();

function send(str) { if (session) session.write(enc.encode(str)); }

term.onData((d) => {
  if (ctrlArmed && d.length === 1) {
    const c = d.toUpperCase().charCodeAt(0);
    if (c >= 64 && c <= 95) d = String.fromCharCode(c - 64);
    ctrlArmed = false; $("ctrlkey").classList.remove("armed");
  }
  send(d);
});

// Touch scrolling. xterm.js only scrolls on touch when the program hasn't
// enabled mouse reporting; tmux (mouse on) does, so swipes did nothing, and iOS
// never fires wheel events. Translate vertical swipes into synthetic wheel
// events: xterm encodes them as mouse-wheel reports and tmux scrolls its history
// (wheel-up enters copy mode; scrolling back to the bottom leaves it).
{
  const el = $("term");
  let lastY = null, acc = 0;
  const active = () => term.modes.mouseTrackingMode !== "none";
  el.addEventListener("touchstart", (e) => {
    lastY = e.touches.length === 1 && active() ? e.touches[0].clientY : null;
    acc = 0;
  }, { passive: true, capture: true });
  el.addEventListener("touchmove", (e) => {
    if (lastY === null || e.touches.length !== 1) return;
    const t = e.touches[0];
    acc += t.clientY - lastY; lastY = t.clientY;
    e.preventDefault(); e.stopPropagation();
    const step = Math.max(8, (el.clientHeight / term.rows) * 0.8); // ~one line per step
    const target = el.querySelector(".xterm-screen") || el;
    while (Math.abs(acc) >= step) {
      const down = acc > 0; // finger down = look at older output = wheel up
      acc += down ? -step : step;
      target.dispatchEvent(new WheelEvent("wheel", {
        deltaY: down ? -1 : 1, deltaMode: 1, clientX: t.clientX, clientY: t.clientY,
        bubbles: true, cancelable: true,
      }));
    }
  }, { passive: false, capture: true });
  el.addEventListener("touchend", () => { lastY = null; }, { capture: true });
}

function refit() {
  if (!termOpened) return;
  // Keep the terminal above the iOS keyboard.
  if (window.visualViewport) $("app").style.height = window.visualViewport.height + "px";
  fit.fit();
  if (session) session.resize(term.cols, term.rows);
}
window.visualViewport?.addEventListener("resize", refit);
window.addEventListener("orientationchange", () => setTimeout(refit, 300));
window.addEventListener("resize", refit);

let connGen = 0; // bumps on every connect so a stale session's close callback is ignored
$("connectbtn").onclick = () => connectSession();

async function connectSession() {
  const host = localStorage.getItem(LS_HOST);
  if (!host || !node) return;
  const gen = ++connGen;
  if (session) { const old = session; session = null; try { old.close(); } catch {} }
  $("connectbtn").disabled = true; $("connerr").textContent = "";
  setStatus("connecting…", "warn");
  show("termscreen");
  if (!termOpened) { term.open($("term")); termOpened = true; }
  term.reset(); // the host (tmux) redraws the full screen on attach
  fit.fit();
  try {
    const s = await node.connect(host, term.cols, term.rows,
      (bytes) => { if (gen === connGen) term.write(bytes); },
      (reason) => { if (gen === connGen) endSession(reason); });
    if (gen !== connGen) { s.close(); return; }
    session = s;
    setStatus("connected", "ok");
    term.focus();
  } catch (e) {
    if (gen === connGen) endSession(String(e.message || e));
  } finally { if (gen === connGen) $("connectbtn").disabled = false; }
}

function endSession(reason) {
  diag("session ended: " + reason);
  const wasLive = !!session;
  session = null;
  $("app").style.height = "";
  show("home");
  let msg = reason;
  if (/not authorized/i.test(reason)) {
    msg = "Rejected: this browser is not the paired device. Run `pocketshell host --pair` on the computer and pair again.";
    setStatus("rejected", "bad");
    // The host no longer accepts this key: go to the Pair screen so a new ticket can be used.
    localStorage.removeItem(LS_HOST);
    show("pair");
    $("pairerr").textContent = "Your computer no longer accepts this phone. Scan the new QR code from `pocketshell host --pair` (or paste its ticket) and tap Pair.";
  } else if (/could not reach|timed out|no route|addressing/i.test(reason)) {
    msg = "Host offline: " + reason;
    setStatus("host offline", "bad");
  } else {
    setStatus(wasLive ? "disconnected" : "error", wasLive ? "dim" : "bad");
  }
  $("connerr").textContent = msg;
}

// Helper keys. preventDefault on pointerdown keeps the iOS keyboard open.
const KEYS = { esc: "\x1b", tab: "\t", left: "\x1b[D", right: "\x1b[C", up: "\x1b[A", down: "\x1b[B", "^C": "\x03", "^D": "\x04" };
for (const b of document.querySelectorAll("#keys button")) {
  b.addEventListener("pointerdown", (e) => e.preventDefault());
  b.addEventListener("click", () => {
    const k = b.dataset.k;
    if (b.dataset.s) send(b.dataset.s);
    else if (k === "ctrl") { ctrlArmed = !ctrlArmed; b.classList.toggle("armed", ctrlArmed); }
    else if (k === "kbd") term.focus();
    else if (k === "bye") { if (session) { connGen++; session.close(); endSession("disconnected"); } }
    else if (KEYS[k]) send(KEYS[k]);
    term.focus();
  });
}

for (const b of document.querySelectorAll(".diagbtn")) b.onclick = () => { $("diagtext").textContent = diagText(); $("diag").classList.add("on"); };
$("diagclose").onclick = () => $("diag").classList.remove("on");
$("diagcopy").onclick = async () => {
  const t = diagText();
  $("diagtext").textContent = t;
  try { await navigator.clipboard.writeText(t); $("diagcopy").textContent = "Copied"; }
  catch { $("diagcopy").textContent = "Select & copy manually"; }
  setTimeout(() => ($("diagcopy").textContent = "Copy"), 2000);
};

main().catch((e) => {
  diag("startup failed: " + (e.message || e));
  setStatus("failed to start", "bad");
  show("setup");
  $("setuperr").textContent = "Could not start: " + (e.message || e);
});
