//! The phone side: `pair`, `connect`, `run`.

use std::{
    io::{Read, Write},
    net::SocketAddr,
    str::FromStr,
    time::Duration,
};

use anyhow::{Context, Result, anyhow, bail};
use crossterm::terminal;
use iroh::{Endpoint, EndpointAddr, PublicKey, endpoint::Connection, endpoint::presets};
use tokio::sync::mpsc;

use crate::{
    config,
    proto::{self, Hello},
};

async fn endpoint() -> Result<Endpoint> {
    Endpoint::builder(presets::N0)
        .secret_key(config::secret_key()?)
        .relay_mode(proto::relay_mode())
        .proxy_from_env()
        .bind()
        .await
        .map_err(|e| anyhow!("could not start network endpoint: {e}"))
}

async fn dial(ep: &Endpoint, host: &HostAddr, alpn: &[u8]) -> Result<Connection> {
    eprintln!(
        "Connecting to {}...",
        host.key.to_string().chars().take(10).collect::<String>()
    );
    let mut addr = EndpointAddr::new(host.key);
    for a in &host.direct {
        addr = addr.with_ip_addr(*a);
    }
    tokio::time::timeout(Duration::from_secs(30), ep.connect(addr, alpn))
        .await
        .map_err(|_| anyhow!("timed out reaching host (is `pocketshell host` running?)"))?
        .map_err(|e| anyhow!("could not reach host: {e}"))
}

/// Host key plus optional direct IP:port hints (used when relays are unreachable).
pub struct HostAddr {
    pub key: PublicKey,
    pub direct: Vec<SocketAddr>,
}

impl HostAddr {
    /// Parses `<key>` or `<key>@ip:port,ip:port`.
    pub fn parse(s: &str) -> Result<Self> {
        let (key, addrs) = s.split_once('@').unwrap_or((s, ""));
        let key = PublicKey::from_str(key.trim()).context("bad host key")?;
        let direct = addrs
            .split(',')
            .filter(|a| !a.trim().is_empty())
            .map(|a| a.trim().parse().context("bad direct address"))
            .collect::<Result<Vec<SocketAddr>>>()?;
        Ok(Self { key, direct })
    }

    pub fn with_extra(mut self, extra: Option<SocketAddr>) -> Self {
        if let Some(a) = extra {
            self.direct.insert(0, a);
        }
        self
    }

    pub fn encode(&self) -> String {
        if self.direct.is_empty() {
            self.key.to_string()
        } else {
            let d: Vec<String> = self.direct.iter().map(|a| a.to_string()).collect();
            format!("{}@{}", self.key, d.join(","))
        }
    }
}

pub async fn pair(ticket: &str, name: &str) -> Result<()> {
    // Ticket: <host-key>:<code>[@ip:port,...]
    // Accept the bare ticket or the pairing link from the QR code (…#pair=<ticket>).
    let ticket = ticket.trim();
    let ticket = ticket.rsplit_once("#pair=").map_or(ticket, |(_, t)| t);
    let (head, addrs) = ticket.split_once('@').unwrap_or((ticket, ""));
    let (id, code) = head
        .split_once(':')
        .context("ticket should look like <host-key>:<code>")?;
    let host = HostAddr::parse(&if addrs.is_empty() {
        id.to_string()
    } else {
        format!("{id}@{addrs}")
    })?;

    let ep = endpoint().await?;
    let conn = dial(&ep, &host, proto::ALPN_PAIR).await?;
    let (mut send, mut recv) = conn.open_bi().await?;
    send.write_all(code.as_bytes()).await?;
    send.finish()?;
    let reply = String::from_utf8_lossy(&recv.read_to_end(256).await?).to_string();
    conn.close(0u32.into(), b"bye");
    ep.close().await;

    if reply == "OK" {
        config::save_host(name, &host.encode())?;
        println!("Paired. Connect any time with:  pocketshell connect {name}");
        Ok(())
    } else {
        bail!("host refused pairing: {}", reply.trim_start_matches("NO "))
    }
}

/// Restores the terminal even if we exit early.
struct RawGuard;
impl Drop for RawGuard {
    fn drop(&mut self) {
        let _ = terminal::disable_raw_mode();
    }
}

/// Interactive session: you talk to the server's shell, it talks back.
pub async fn connect(host: &str, addr: Option<SocketAddr>) -> Result<i32> {
    let host = config::resolve_host(host)?.with_extra(addr);
    let ep = endpoint().await?;
    let conn = dial(&ep, &host, proto::ALPN_SHELL).await?;
    let (mut send, mut recv) = conn.open_bi().await?;

    let (cols, rows) = terminal::size().unwrap_or((80, 24));
    let term = std::env::var("TERM").unwrap_or_else(|_| "xterm-256color".into());
    proto::write_frame(
        &mut send,
        proto::HELLO,
        &serde_json::to_vec(&Hello::Shell { cols, rows, term })?,
    )
    .await?;

    eprintln!("Connected. Type `~.` at the start of a line to disconnect.\r");
    terminal::enable_raw_mode()?;
    let _guard = RawGuard;

    // Keyboard -> channel. Raw stdin bytes, read on a plain thread.
    let (key_tx, mut key_rx) = mpsc::channel::<Vec<u8>>(64);
    std::thread::spawn(move || {
        let mut stdin = std::io::stdin();
        let mut buf = [0u8; 1024];
        loop {
            match stdin.read(&mut buf) {
                Ok(0) | Err(_) => break,
                Ok(n) => {
                    if key_tx.blocking_send(buf[..n].to_vec()).is_err() {
                        break;
                    }
                }
            }
        }
    });

    // Keyboard + window size -> host.
    let sender = tokio::spawn(async move {
        let mut last_size = (cols, rows);
        let mut at_line_start = true;
        let mut pending_tilde = false;
        let mut tick = tokio::time::interval(Duration::from_millis(300));
        loop {
            tokio::select! {
                keys = key_rx.recv() => {
                    let Some(keys) = keys else { break };
                    let mut out = Vec::with_capacity(keys.len() + 1);
                    for b in keys {
                        // SSH-style escape: Enter, then `~.` disconnects.
                        if pending_tilde {
                            pending_tilde = false;
                            if b == b'.' { return; }
                            out.push(b'~');
                        }
                        if at_line_start && b == b'~' { pending_tilde = true; at_line_start = false; continue; }
                        at_line_start = b == b'\r' || b == b'\n';
                        out.push(b);
                    }
                    if !out.is_empty() && proto::write_frame(&mut send, proto::DATA, &out).await.is_err() { break; }
                }
                _ = tick.tick() => {
                    if let Ok(size) = terminal::size()
                        && size != last_size {
                            last_size = size;
                            let _ = proto::write_frame(&mut send, proto::RESIZE, &proto::resize_payload(size.0, size.1)).await;
                        }
                }
            }
        }
    });

    let code = tokio::select! {
        code = pump_output(&mut recv) => code?,
        _ = sender => { eprint!("\r\n[disconnected]\r\n"); 0 }
    };
    drop(_guard);
    conn.close(0u32.into(), b"bye");
    ep.close().await;
    Ok(code)
}

/// One-off command: `pocketshell run web -- systemctl restart nginx`.
pub async fn run(host: &str, cmd: &str, addr: Option<SocketAddr>) -> Result<i32> {
    let host = config::resolve_host(host)?.with_extra(addr);
    let ep = endpoint().await?;
    let conn = dial(&ep, &host, proto::ALPN_SHELL).await?;
    let (mut send, mut recv) = conn.open_bi().await?;
    let (cols, rows) = terminal::size().unwrap_or((120, 40));
    proto::write_frame(
        &mut send,
        proto::HELLO,
        &serde_json::to_vec(&Hello::Exec {
            cmd: cmd.into(),
            cols,
            rows,
        })?,
    )
    .await?;
    let code = pump_output(&mut recv).await?;
    conn.close(0u32.into(), b"bye");
    ep.close().await;
    Ok(code)
}

/// Host -> screen, until the host sends the exit code.
async fn pump_output(recv: &mut iroh::endpoint::RecvStream) -> Result<i32> {
    let mut stdout = std::io::stdout();
    loop {
        match proto::read_frame(recv).await {
            Ok(Some((proto::DATA, bytes))) => {
                stdout.write_all(&bytes)?;
                stdout.flush()?;
            }
            Ok(Some((proto::EXIT, p))) if p.len() == 4 => {
                return Ok(i32::from_be_bytes([p[0], p[1], p[2], p[3]]));
            }
            Ok(Some((proto::ERROR, p))) => bail!("host error: {}", String::from_utf8_lossy(&p)),
            Ok(Some(_)) => {}
            Ok(None) => return Ok(0),
            Err(e) => bail!(
                "connection closed by host ({e}). If this keeps happening, this device may not be paired"
            ),
        }
    }
}
