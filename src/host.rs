//! `pocketshell host`: runs on the server / laptop.
//!
//! Security model:
//!  * The host accepts shell sessions from exactly ONE public key (the paired phone).
//!    Anyone else is disconnected before a shell is ever started.
//!  * Pairing is only possible while no device is paired, uses a one-time random code,
//!    expires after 10 minutes, and locks after 5 wrong attempts.
//!  * All traffic is end-to-end encrypted QUIC (TLS 1.3) keyed to each device's key pair.

use std::{
    io::{Read, Write},
    sync::{Arc, Mutex},
    time::{Duration, Instant},
};

use anyhow::{Context, Result, anyhow};
use iroh::{Endpoint, PublicKey, endpoint::Connection, endpoint::presets};
use portable_pty::{CommandBuilder, PtySize, native_pty_system};
use qrcode::{QrCode, render::unicode};
use tokio::sync::mpsc;

use crate::{
    config,
    proto::{self, Hello},
};

const PAIR_WINDOW: Duration = Duration::from_secs(10 * 60);
const MAX_PAIR_ATTEMPTS: u32 = 5;

struct PairState {
    code: Option<String>,
    issued: Instant,
    failures: u32,
}

struct State {
    authorized: Option<PublicKey>,
    pairing: PairState,
}

pub async fn run(force_pair: bool, port: Option<u16>) -> Result<()> {
    let secret = config::secret_key()?;
    let mut authorized = config::authorized()?;

    if force_pair && authorized.is_some() {
        config::clear_authorized()?;
        authorized = None;
        println!("Old device removed. Pair a new one below.");
    }

    let mut builder = Endpoint::builder(presets::N0)
        .secret_key(secret)
        .relay_mode(proto::relay_mode())
        .proxy_from_env()
        .alpns(vec![proto::ALPN_PAIR.to_vec(), proto::ALPN_SHELL.to_vec()]);
    if let Some(port) = port {
        // A fixed port lets the phone reach you directly on your LAN / VPN / port-forward.
        builder = builder
            .bind_addr(format!("0.0.0.0:{port}").as_str())
            .map_err(|e| anyhow!("bad port: {e}"))?;
    }
    let endpoint = builder
        .bind()
        .await
        .map_err(|e| anyhow!("could not start network endpoint: {e}"))?;

    println!("Starting pocketshell host... (contacting relay for NAT traversal)");
    if tokio::time::timeout(Duration::from_secs(15), endpoint.online())
        .await
        .is_err()
    {
        println!(
            "Relay not reachable. Continuing in direct-only mode (same Wi-Fi, VPN or forwarded port)."
        );
    }
    let id = endpoint.id();
    let direct: Vec<String> = endpoint
        .addr()
        .ip_addrs()
        .filter(|a| !a.ip().is_loopback() && !a.ip().is_unspecified())
        .map(|a| a.to_string())
        .collect();
    if !direct.is_empty() {
        println!("Direct addresses: {}", direct.join(", "));
    }

    let code = if authorized.is_none() {
        let code = hex::encode(rand::random::<[u8; 8]>());
        let ticket = if direct.is_empty() {
            format!("{id}:{code}")
        } else {
            format!("{id}:{code}@{}", direct.join(","))
        };
        // The QR opens the web app with the ticket pre-filled. The ticket rides in the
        // #fragment, which browsers never send to the web server.
        let pair_url = format!("{}#pair={ticket}", proto::WEB_APP_URL);
        let qr = QrCode::new(pair_url.as_bytes())?
            .render::<unicode::Dense1x2>()
            .quiet_zone(true)
            .build();
        println!("\nNo device paired yet.\n");
        println!("iPhone / browser: scan this QR code with the Camera app, then tap Pair:\n{qr}");
        println!("Android (Termux) / another computer: run\n");
        println!("    pocketshell pair {ticket} --name <nickname>\n");
        println!("This code works once and expires in 10 minutes.\n");
        Some(code)
    } else {
        println!("Host key:      {id}");
        println!("Paired device: {}", authorized.as_ref().unwrap());
        println!("Pairing is CLOSED. Run `pocketshell host --pair` to replace the device.\n");
        None
    };

    let state = Arc::new(Mutex::new(State {
        authorized,
        pairing: PairState {
            code,
            issued: Instant::now(),
            failures: 0,
        },
    }));

    println!("Waiting for connections. Ctrl-C to stop.");
    loop {
        tokio::select! {
            _ = tokio::signal::ctrl_c() => break,
            incoming = endpoint.accept() => {
                let Some(incoming) = incoming else { break };
                let state = state.clone();
                tokio::spawn(async move {
                    let conn = match incoming.await {
                        Ok(c) => c,
                        Err(e) => { config::log_session(&format!("handshake failed: {e}")); return; }
                    };
                    let peer = conn.remote_id();
                    let alpn = conn.alpn().to_vec();
                    let res = if alpn == proto::ALPN_PAIR {
                        handle_pair(conn, state).await
                    } else if alpn == proto::ALPN_SHELL {
                        handle_shell(conn, state).await
                    } else {
                        Ok(())
                    };
                    if let Err(e) = res {
                        config::log_session(&format!("session with {} ended with error: {e:#}", short(&peer)));
                    }
                });
            }
        }
    }
    endpoint.close().await;
    Ok(())
}

fn short(k: &PublicKey) -> String {
    k.to_string().chars().take(10).collect()
}

async fn handle_pair(conn: Connection, state: Arc<Mutex<State>>) -> Result<()> {
    let peer = conn.remote_id();
    let (mut send, mut recv) = conn.accept_bi().await?;
    let offered = recv.read_to_end(64).await?;

    let verdict: Result<(), &str> = {
        let mut st = state.lock().unwrap();
        if st.authorized.is_some() {
            Err("this host is already paired")
        } else if st.pairing.code.is_none() {
            Err("pairing is closed")
        } else if st.pairing.issued.elapsed() > PAIR_WINDOW {
            st.pairing.code = None;
            Err("pairing code expired; restart the host")
        } else if proto::constant_time_eq(
            offered.as_slice(),
            st.pairing.code.as_ref().unwrap().as_bytes(),
        ) {
            st.pairing.code = None; // one-time: burn it, even if saving fails
            match config::set_authorized(&peer) {
                Ok(()) => {
                    st.authorized = Some(peer);
                    Ok(())
                }
                Err(_) => Err("could not save pairing"),
            }
        } else {
            st.pairing.failures += 1;
            if st.pairing.failures >= MAX_PAIR_ATTEMPTS {
                st.pairing.code = None;
                Err("wrong code; too many attempts, pairing locked")
            } else {
                Err("wrong code")
            }
        }
    };

    match verdict {
        Ok(()) => {
            config::log_session(&format!("PAIRED new device {peer}. Pairing is now closed."));
            send.write_all(b"OK").await?;
        }
        Err(why) => {
            config::log_session(&format!("rejected pairing from {}: {why}", short(&peer)));
            send.write_all(format!("NO {why}").as_bytes()).await?;
        }
    }
    send.finish()?;
    conn.closed().await;
    Ok(())
}

async fn handle_shell(conn: Connection, state: Arc<Mutex<State>>) -> Result<()> {
    let peer = conn.remote_id();
    let allowed = state.lock().unwrap().authorized == Some(peer);
    if !allowed {
        config::log_session(&format!("REJECTED shell from unknown device {peer}"));
        conn.close(1u32.into(), b"not authorized");
        return Ok(());
    }

    let (mut send, mut recv) = conn.accept_bi().await?;
    let (kind, payload) = proto::read_frame(&mut recv).await?.context("no hello")?;
    if kind != proto::HELLO {
        anyhow::bail!("expected hello");
    }
    let hello: Hello = serde_json::from_slice(&payload)?;

    // Start the program inside a pseudo-terminal, so things like vim, htop and
    // tab-completion behave exactly as they would locally.
    let (cols, rows, mut cmd) = match &hello {
        Hello::Shell { cols, rows, term } => {
            let shell = std::env::var("SHELL").unwrap_or_else(|_| "/bin/sh".into());
            config::log_session(&format!("shell session opened by {}", short(&peer)));
            let mut c = CommandBuilder::new(shell);
            c.arg("-l");
            c.env(
                "TERM",
                if term.is_empty() {
                    "xterm-256color"
                } else {
                    term
                },
            );
            (*cols, *rows, c)
        }
        Hello::Exec { cmd, cols, rows } => {
            config::log_session(&format!("exec by {}: {cmd}", short(&peer)));
            let mut c = CommandBuilder::new("/bin/sh");
            c.args(["-c", cmd]);
            c.env("TERM", "dumb");
            (*cols, *rows, c)
        }
    };
    if let Some(home) = std::env::var_os("HOME") {
        cmd.cwd(home);
    }

    let pty = native_pty_system();
    let pair = pty.openpty(PtySize {
        rows,
        cols,
        pixel_width: 0,
        pixel_height: 0,
    })?;
    let mut child = pair.slave.spawn_command(cmd)?;
    drop(pair.slave);
    let master = pair.master;
    let mut pty_reader = master.try_clone_reader()?;
    let mut pty_writer = master.take_writer()?;

    // PTY output -> channel (blocking reads happen on their own thread).
    let (out_tx, mut out_rx) = mpsc::channel::<Vec<u8>>(64);
    std::thread::spawn(move || {
        let mut buf = [0u8; 8192];
        loop {
            match pty_reader.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    if out_tx.blocking_send(buf[..n].to_vec()).is_err() {
                        break;
                    }
                }
            }
        }
    });

    // Keystrokes -> PTY (also on its own thread).
    let (in_tx, in_rx) = std::sync::mpsc::channel::<Vec<u8>>();
    std::thread::spawn(move || {
        while let Ok(bytes) = in_rx.recv() {
            if pty_writer.write_all(&bytes).is_err() {
                break;
            }
            let _ = pty_writer.flush();
        }
    });

    // Child exit code.
    let mut killer = child.clone_killer();
    let exit = tokio::task::spawn_blocking(move || child.wait());

    // Network -> keystrokes / resize.
    let input_task = tokio::spawn(async move {
        while let Ok(Some((kind, payload))) = proto::read_frame(&mut recv).await {
            match kind {
                proto::DATA => {
                    if in_tx.send(payload).is_err() {
                        break;
                    }
                }
                proto::RESIZE => {
                    if let Some((cols, rows)) = proto::parse_resize(&payload) {
                        let _ = master.resize(PtySize {
                            rows,
                            cols,
                            pixel_width: 0,
                            pixel_height: 0,
                        });
                    }
                }
                _ => {}
            }
        }
        // Phone disconnected: drop master (hangs up the terminal).
    });

    // Terminal output -> network.
    while let Some(chunk) = out_rx.recv().await {
        if proto::write_frame(&mut send, proto::DATA, &chunk)
            .await
            .is_err()
        {
            break;
        }
    }

    // Output has ended: the program exited (or the phone went away).
    input_task.abort();
    let code = match tokio::time::timeout(Duration::from_secs(2), exit).await {
        Ok(Ok(Ok(status))) => status.exit_code() as i32,
        _ => {
            let _ = killer.kill();
            -1
        }
    };
    let _ = proto::write_frame(&mut send, proto::EXIT, &code.to_be_bytes()).await;
    let _ = send.finish();
    config::log_session(&format!(
        "session with {} closed (exit {code})",
        short(&peer)
    ));
    // Give the client a moment to read the exit frame before the connection drops.
    let _ = tokio::time::timeout(Duration::from_secs(3), conn.closed()).await;
    Ok(())
}
