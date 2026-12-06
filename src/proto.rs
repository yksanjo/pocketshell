//! The tiny wire protocol spoken inside the encrypted QUIC stream.
//!
//! Every message is a frame:  [kind: u8][len: u32 big-endian][payload]

use anyhow::{Result, bail};
use serde::{Deserialize, Serialize};
use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};

/// Where the browser client is hosted; the pairing QR code links here.
pub const WEB_APP_URL: &str = "https://yksanjo.github.io/pocketshell/";

/// ALPN for the one-time pairing handshake.
pub const ALPN_PAIR: &[u8] = b"pocketshell/pair/1";
/// ALPN for shell sessions and one-off commands.
pub const ALPN_SHELL: &[u8] = b"pocketshell/shell/1";

// client -> host
pub const HELLO: u8 = 1;
pub const DATA: u8 = 2; // keystrokes (client->host) or terminal output (host->client)
pub const RESIZE: u8 = 3;
// host -> client
pub const EXIT: u8 = 4;
pub const ERROR: u8 = 5;

const MAX_FRAME: usize = 1 << 20;

#[derive(Serialize, Deserialize, Debug)]
#[serde(tag = "mode", rename_all = "lowercase")]
pub enum Hello {
    /// Interactive terminal: you type, the server answers, live.
    Shell { cols: u16, rows: u16, term: String },
    /// Run one command, stream its output back, return its exit code.
    Exec { cmd: String, cols: u16, rows: u16 },
}

pub async fn write_frame<W: AsyncWrite + Unpin>(w: &mut W, kind: u8, payload: &[u8]) -> Result<()> {
    let mut buf = Vec::with_capacity(5 + payload.len());
    buf.push(kind);
    buf.extend_from_slice(&(payload.len() as u32).to_be_bytes());
    buf.extend_from_slice(payload);
    w.write_all(&buf).await?;
    Ok(())
}

/// Returns `None` on a clean end of stream.
pub async fn read_frame<R: AsyncRead + Unpin>(r: &mut R) -> Result<Option<(u8, Vec<u8>)>> {
    let mut head = [0u8; 5];
    match r.read_exact(&mut head).await {
        Ok(_) => {}
        Err(e) if e.kind() == std::io::ErrorKind::UnexpectedEof => return Ok(None),
        Err(e) => return Err(e.into()),
    }
    let len = u32::from_be_bytes([head[1], head[2], head[3], head[4]]) as usize;
    if len > MAX_FRAME {
        bail!("frame too large ({len} bytes)");
    }
    let mut payload = vec![0u8; len];
    r.read_exact(&mut payload).await?;
    Ok(Some((head[0], payload)))
}

pub fn resize_payload(cols: u16, rows: u16) -> [u8; 4] {
    let c = cols.to_be_bytes();
    let r = rows.to_be_bytes();
    [c[0], c[1], r[0], r[1]]
}

pub fn parse_resize(p: &[u8]) -> Option<(u16, u16)> {
    if p.len() != 4 {
        return None;
    }
    Some((
        u16::from_be_bytes([p[0], p[1]]),
        u16::from_be_bytes([p[2], p[3]]),
    ))
}

/// Compare secrets without leaking how many bytes matched.
pub fn constant_time_eq(a: &[u8], b: &[u8]) -> bool {
    if a.len() != b.len() {
        return false;
    }
    a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

/// n0's public relays, written WITHOUT the trailing dot iroh uses by default
/// ("use1-1.relay.n0.iroh.link."). Safari/WebKit fails TLS and WebSocket connections
/// to trailing-dot hostnames, and the host publishes its relay URL for browsers to dial,
/// so the CLI and the web client must both use these exact spellings.
pub const RELAYS: [&str; 4] = [
    "https://use1-1.relay.n0.iroh.link/",
    "https://usw1-1.relay.n0.iroh.link/",
    "https://euc1-1.relay.n0.iroh.link/",
    "https://aps1-1.relay.n0.iroh.link/",
];

pub fn relay_mode() -> iroh::RelayMode {
    iroh::RelayMode::Custom(iroh::RelayMap::try_from_iter(RELAYS).expect("valid relay URLs"))
}
