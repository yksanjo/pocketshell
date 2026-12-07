# pocketshell

**Run Claude Code on your laptop from your iPhone. No SSH, no open ports, no accounts.**

pocketshell is a private, peer-to-peer terminal from your phone to your server or laptop.
One Rust binary runs on both ends. Only the one phone you pair can ever get a shell.

<p align="center">
  <img src="docs/pocketshell-demo.gif" width="300" alt="Demo: scan the QR code, unlock with Face ID, pair, then run Claude Code on the laptop from an iPhone"><br>
  <sub>Real iPhone recording: scan, Face ID, pair, then Claude Code running on the laptop. <a href="docs/pocketshell-demo.mp4">Full-quality MP4</a></sub>
</p>

## Install

```sh
brew install yksanjo/pocketshell/pocketshell
```

No Homebrew? Download the file for your system (macOS or Linux, Intel or ARM) from the [Releases page](https://github.com/yksanjo/pocketshell/releases), unpack it, and put `pocketshell` on your `PATH`. Linux binaries need glibc 2.35 or newer (Ubuntu 22.04, Debian 12 and later).

Or build from source (Rust 1.85+): `git clone https://github.com/yksanjo/pocketshell && cd pocketshell && cargo build --release`. The binary is `target/release/pocketshell`.

## Try it in 60 seconds

On the laptop or server:

```sh
pocketshell host
```

It shows a QR code. Scan it with your iPhone camera: the web app opens with the pairing code filled in. Tap **Pair**, unlock with Face ID, tap **Open terminal**, and you have a real shell in a PTY (vim, htop and tab completion all work). Start `claude` there and keep working from your phone.

Phone app (no install, runs in Safari): https://yksanjo.github.io/pocketshell/ . Illustrated [User Manual (PDF)](docs/pocketshell-user-manual.pdf).

```
phone (Safari or Termux)                      server / laptop
  you type  ──── encrypted QUIC (iroh) ────▶  real shell in a PTY
  screen    ◀─────────────────────────────── live output
```

## Terminal-only phone (Termux on Android)

Install [Termux](https://termux.dev), build the same way (`pkg install rust`), then:

```sh
pocketshell pair <ticket> --name web
pocketshell connect web                          # live interactive terminal
pocketshell run web -- systemctl restart nginx   # one-off command, returns its exit code
```

To disconnect, press Enter, then type `~.`.

## iPhone / any browser (no install)

`web/` is the same client compiled to WebAssembly, with an [xterm.js](https://xtermjs.org) terminal.
Scanning the QR code is the easy way. Or open the hosted page in Safari, paste the ticket from `pocketshell host`, tap **Pair**, then **Open terminal**.
Tip: add it to your Home Screen (Share → Add to Home Screen) for a full-screen app.

- **Face ID lock.** On first open the page offers to create a passkey. With the WebAuthn PRF extension (Safari on iOS 18+), Face ID derives an AES-256-GCM key that encrypts the browser's pocketshell key, so only ciphertext is stored and nothing on the phone can open a shell without your face. Browsers without PRF fall back to a Face ID gate in front of an unencrypted key, and the page says so. It locks when reloaded, when you tap **Lock now**, and after 5 minutes in the background.
- The browser's key is generated once and kept in the page's local storage. Clearing Safari's website data deletes it; pair again with `pocketshell host --pair`.
- Browsers can't send raw UDP, so browser sessions always go through an iroh relay. Traffic is still end-to-end encrypted between the page's key and the host's key.
- The helper row gives you esc, tab, a sticky ctrl, arrows, ^C/^D and a few symbols that are awkward on the iOS keyboard.

**Tested on:** iPhone (iOS 18.2, Safari) with Face ID passkey encryption, and Chrome on macOS, against a macOS host.

> **Safari note:** iroh's default relay hostnames end in a trailing dot (`use1-1.relay.n0.iroh.link.`), which Safari can't connect to. pocketshell uses the undotted spellings on both the host and the browser (`RELAYS` in `src/proto.rs` and `web/src/lib.rs`). Keep the two lists identical, because the browser dials the relay URL the host publishes.

Build it yourself: `rustup target add wasm32-unknown-unknown`, `cargo install wasm-pack`, `brew install llvm`, then `web/build.sh`. The output in `web/www/` is plain static files.

## Commands

| Command | Where | What it does |
|---|---|---|
| `host [--port N] [--pair]` | server | Waits for your phone. `--pair` replaces the paired device. |
| `pair <ticket> --name X` | phone | Pairs once with a host. |
| `connect [X] [--addr ip:port]` | phone | Opens a full interactive shell. vim, htop and tab completion all work. |
| `run X [--addr ip:port] -- cmd` | phone | Runs one command and streams its output back. |
| `unpair` | server | Revokes the phone, for example if it's lost. |
| `unpair X` | phone | Forgets a host. |
| `whoami` | either | Shows this device's key and its pairings. |

## Security model

- **Identity is a key pair.** Each device creates an Ed25519 key on first run (`~/.pocketshell/secret.key`, mode 600). The host's address is its public key, and all traffic is encrypted with QUIC and TLS 1.3, bound to those keys.
- **Exactly one allowed device.** The host stores a single authorized public key. Any other device is disconnected before a shell process is started, and the attempt is logged.
- **One-time pairing.** Pairing is only open while nothing is paired. The 64-bit code is checked in constant time, burned after use, expires after 10 minutes, and locks after 5 wrong tries.
- **Audit log.** Every pairing, session, command and rejection goes to `~/.pocketshell/sessions.log`.
- **Revocable.** Run `pocketshell unpair` on the host to cut off a lost phone immediately.

## Security limits

pocketshell is a young (0.1) personal project and has not had an independent security review. Know what it does not protect against:

- **The paired phone gets your full shell.** It can do anything the user running `pocketshell host` can do. Don't run the host as root.
- **The pairing ticket and QR code work like a one-time password.** Until a device pairs, whoever uses them first wins. Don't paste or show them anywhere others can see.
- **Your keys live on disk.** Anyone who can read `~/.pocketshell/secret.key` on either device can act as that device. On Windows the file's permissions are not restricted; Windows hosts are untested.
- **Browsers without the WebAuthn PRF extension store the key unencrypted** in the page's local storage, behind a Face ID prompt only.
- **Relays can't read your traffic,** but by default iroh's public relays can see that two devices are connecting and when. Use `--port` with a direct network path to avoid them.
- **The audit log is a plain local file.** Someone with access to the host account can edit it.

Found a weakness? Please open a GitHub issue, or for anything sensitive, contact the maintainer privately through their GitHub profile before posting details.

## Networking

By default, iroh's public relays help the two devices find each other and punch through NATs. Relays only forward encrypted bytes and can't read them. Most connections then upgrade to a direct path.

To run with **zero third parties**, use `host --port 4433` and connect over the same Wi-Fi, a VPN, or a forwarded UDP port. The pairing ticket includes the host's direct addresses, and if the relay is unreachable, the host keeps running in direct-only mode.

## Ideas for next steps

- Require a fingerprint before connecting (`termux-fingerprint` on Android).
- Self-host an `iroh-relay` and point both ends at it.
- Pinned one-tap commands, for example `pocketshell run web restart-nginx`.
- Reconnect automatically and resume the session after the phone switches networks.
- Wrap the client in a Tauri mobile app for iPhone.

## About this project

I am not a programmer by background. I built pocketshell with AI coding tools and test it on my own iPhone and Mac. The code is open, so please read it before you trust it with a shell, and see the security limits above. Bug reports and review are very welcome.

## License

Licensed under either of [MIT](LICENSE-MIT) or [Apache-2.0](LICENSE-APACHE), at your option.
