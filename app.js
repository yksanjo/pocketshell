import init, { Node } from "./pkg/pocketshell_web.js";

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

async function main() {
  await init();

  // This browser's identity: generated once, kept in localStorage.
  let secret = localStorage.getItem(LS_SECRET);
  if (!secret) {
    secret = hex(crypto.getRandomValues(new Uint8Array(32)));
    localStorage.setItem(LS_SECRET, secret);
  }
  setStatus("starting…", "dim");
  node = await Node.spawn(secret);
  for (const el of document.querySelectorAll(".mykey")) el.textContent = node.public_key();

  setStatus("reaching relay…", "warn");
  node.online().then(() => { if (!session) setStatus("online", "ok"); });

  // Allow #pair=<ticket> links.
  const m = location.hash.match(/^#pair=(.+)$/);
  if (m) { $("ticket").value = decodeURIComponent(m[1]); history.replaceState(null, "", location.pathname); }

  route();
}

function route() {
  const host = localStorage.getItem(LS_HOST);
  if (host) { $("hostkey").textContent = short(host); show("home"); }
  else show("pair");
}

$("pairbtn").onclick = async () => {
  const ticket = $("ticket").value.replace(/^\s*pocketshell pair\s+/, "").replace(/\s+--name.*$/, "").trim();
  if (!ticket) return;
  $("pairbtn").disabled = true; $("pairerr").textContent = "";
  setStatus("pairing…", "warn");
  try {
    const hostKey = await node.pair(ticket);
    localStorage.setItem(LS_HOST, hostKey);
    $("ticket").value = "";
    setStatus("paired", "ok");
    route();
  } catch (e) {
    $("pairerr").textContent = String(e.message || e);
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

$("connectbtn").onclick = async () => {
  const host = localStorage.getItem(LS_HOST);
  $("connectbtn").disabled = true; $("connerr").textContent = "";
  setStatus("connecting…", "warn");
  show("termscreen");
  if (!termOpened) { term.open($("term")); termOpened = true; }
  term.reset();
  fit.fit();
  try {
    session = await node.connect(host, term.cols, term.rows,
      (bytes) => term.write(bytes),
      (reason) => endSession(reason));
    setStatus("connected", "ok");
    term.focus();
  } catch (e) {
    endSession(String(e.message || e));
  } finally { $("connectbtn").disabled = false; }
};

function endSession(reason) {
  const wasLive = !!session;
  session = null;
  $("app").style.height = "";
  show("home");
  let msg = reason;
  if (/not authorized/i.test(reason)) {
    msg = "Rejected: this browser is not the paired device. Run `pocketshell host --pair` on the computer and pair again.";
    setStatus("rejected", "bad");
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
    else if (k === "bye") { if (session) { session.close(); endSession("disconnected"); } }
    else if (KEYS[k]) send(KEYS[k]);
    term.focus();
  });
}

main().catch((e) => {
  setStatus("failed to start", "bad");
  document.querySelector(".screen.on, #pair").classList.add("on");
  $("pairerr").textContent = "Could not start: " + (e.message || e);
});
