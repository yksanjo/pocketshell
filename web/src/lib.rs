//! pocketshell browser client: the same protocol as the CLI's `pair` / `connect`,
//! compiled to WebAssembly so Safari on an iPhone can be the "phone" side.
//!
//! Browsers cannot send raw UDP, so every connection goes through an iroh relay.
//! The relay only forwards QUIC packets that are end-to-end encrypted between this
//! page's key and the host's key; it cannot read them.

use std::str::FromStr;

use futures::{StreamExt, channel::mpsc};
use iroh::{
    Endpoint, EndpointAddr, PublicKey, SecretKey,
    endpoint::{Connection, RecvStream, SendStream, presets},
};
use wasm_bindgen::prelude::*;

// Must match src/proto.rs in the CLI.
const ALPN_PAIR: &[u8] = b"pocketshell/pair/1";
const ALPN_SHELL: &[u8] = b"pocketshell/shell/1";
const HELLO: u8 = 1;
const DATA: u8 = 2;
const RESIZE: u8 = 3;
const EXIT: u8 = 4;
const ERROR: u8 = 5;
const MAX_FRAME: usize = 1 << 20;

// Same list as RELAYS in src/proto.rs. No trailing dots: Safari can't connect to
// "use1-1.relay.n0.iroh.link." (iroh's default spelling), and the host must publish
// the same spelling the browser dials.
const RELAYS: [&str; 4] = [
    "https://use1-1.relay.n0.iroh.link/",
    "https://usw1-1.relay.n0.iroh.link/",
    "https://euc1-1.relay.n0.iroh.link/",
    "https://aps1-1.relay.n0.iroh.link/",
];

fn relay_mode() -> iroh::RelayMode {
    iroh::RelayMode::Custom(iroh::RelayMap::try_from_iter(RELAYS).expect("valid relay URLs"))
}

fn err(msg: impl std::fmt::Display) -> JsError {
    JsError::new(&msg.to_string())
}

// ---------- on-page diagnostics ----------
// iroh's internal log, kept in memory so the page can show it (phones have no console).
thread_local! {
    static LOG: std::cell::RefCell<String> = const { std::cell::RefCell::new(String::new()) };
}

struct LogWriter;
impl std::io::Write for LogWriter {
    fn write(&mut self, buf: &[u8]) -> std::io::Result<usize> {
        LOG.with(|l| {
            let mut l = l.borrow_mut();
            l.push_str(&String::from_utf8_lossy(buf));
            if l.len() > 200_000 {
                let cut = l.len() - 150_000;
                let cut = (cut..l.len()).find(|&i| l.is_char_boundary(i)).unwrap_or(0);
                l.drain(..cut);
            }
        });
        Ok(buf.len())
    }
    fn flush(&mut self) -> std::io::Result<()> {
        Ok(())
    }
}

/// Returns and clears the log collected since the last call.
#[wasm_bindgen]
pub fn take_logs() -> String {
    LOG.with(|l| std::mem::take(&mut *l.borrow_mut()))
}

#[wasm_bindgen(start)]
fn start() {
    console_error_panic_hook::set_once();
    use tracing_subscriber::{filter::LevelFilter, fmt, prelude::*};
    let layer = fmt::layer()
        .without_time() // SystemTime panics in browsers
        .with_ansi(false)
        .with_target(true)
        .with_writer(|| LogWriter)
        .with_filter(tracing_subscriber::filter::filter_fn(|m| {
            let t = m.target();
            let lvl = *m.level();
            if t.starts_with("iroh") || t.starts_with("noq") {
                lvl <= tracing::Level::DEBUG
            } else {
                lvl <= tracing::Level::INFO
            }
        }))
        .with_filter(LevelFilter::DEBUG);
    let _ = tracing_subscriber::registry().with(layer).try_init();
}

/// This browser's identity and network endpoint.
#[wasm_bindgen]
pub struct Node {
    ep: Endpoint,
}

#[wasm_bindgen]
impl Node {
    /// `secret_hex`: 32 random bytes as hex, generated once and kept in the browser.
    /// The host authorizes exactly the public key derived from it.
    pub async fn spawn(secret_hex: String) -> Result<Node, JsError> {
        let bytes: [u8; 32] = hex::decode(secret_hex.trim())
            .map_err(err)?
            .try_into()
            .map_err(|_| err("secret key must be 32 bytes"))?;
        let ep = Endpoint::builder(presets::N0)
            .secret_key(SecretKey::from_bytes(&bytes))
            .relay_mode(relay_mode())
            .bind()
            .await
            .map_err(|e| err(format!("could not start network endpoint: {e}")))?;
        Ok(Node { ep })
    }

    /// This browser's public key (what the host stores when you pair).
    pub fn public_key(&self) -> String {
        self.ep.id().to_string()
    }

    /// The relay(s) this browser is reachable through, for diagnostics.
    pub fn relay_info(&self) -> String {
        let urls: Vec<String> = self.ep.addr().relay_urls().map(|u| u.to_string()).collect();
        if urls.is_empty() { "none yet".into() } else { urls.join(", ") }
    }

    /// Resolves once a relay connection is up.
    pub async fn online(&self) {
        self.ep.online().await;
    }

    /// Pairs with a host. Ticket: `<host-key>:<code>[@ip:port,...]` (addresses are
    /// ignored; browsers can only use the relay). Returns the host key on success.
    pub async fn pair(&self, ticket: String) -> Result<String, JsError> {
        let ticket = ticket.trim();
        let head = ticket.split_once('@').map_or(ticket, |(h, _)| h);
        let (key, code) = head
            .split_once(':')
            .ok_or_else(|| err("ticket should look like <host-key>:<code>"))?;
        let key = PublicKey::from_str(key.trim()).map_err(|_| err("bad host key in ticket"))?;

        let conn = self.dial(key, ALPN_PAIR).await?;
        let (mut send, mut recv) = conn.open_bi().await.map_err(err)?;
        send.write_all(code.trim().as_bytes()).await.map_err(err)?;
        send.finish().map_err(err)?;
        let reply = recv.read_to_end(256).await.map_err(err)?;
        conn.close(0u32.into(), b"bye");
        let reply = String::from_utf8_lossy(&reply).to_string();
        if reply == "OK" {
            Ok(key.to_string())
        } else {
            Err(err(format!(
                "host refused pairing: {}",
                reply.trim_start_matches("NO ")
            )))
        }
    }

    /// Opens an interactive shell. `on_data(Uint8Array)` gets terminal output;
    /// `on_close(String)` is called once when the session ends, with the reason.
    pub async fn connect(
        &self,
        host_key: String,
        cols: u16,
        rows: u16,
        on_data: js_sys::Function,
        on_close: js_sys::Function,
    ) -> Result<Session, JsError> {
        let key = PublicKey::from_str(host_key.trim()).map_err(|_| err("bad host key"))?;
        let conn = self.dial(key, ALPN_SHELL).await?;
        let (mut send, recv) = conn.open_bi().await.map_err(err)?;

        let hello = serde_json::json!({
            "mode": "shell", "cols": cols, "rows": rows, "term": "xterm-256color"
        });
        write_frame(&mut send, HELLO, hello.to_string().as_bytes())
            .await
            .map_err(err)?;

        let (tx, mut rx) = mpsc::unbounded::<(u8, Vec<u8>)>();
        wasm_bindgen_futures::spawn_local(async move {
            while let Some((kind, payload)) = rx.next().await {
                if write_frame(&mut send, kind, &payload).await.is_err() {
                    break;
                }
            }
            let _ = send.finish();
        });
        let reader_conn = conn.clone();
        wasm_bindgen_futures::spawn_local(async move {
            let reason = pump_output(recv, &on_data).await;
            let reason = match reason {
                Ok(r) => r,
                Err(e) => match reader_conn.close_reason() {
                    Some(r) => format!("connection closed: {r}"),
                    None => format!("connection lost: {e}"),
                },
            };
            let _ = on_close.call1(&JsValue::NULL, &JsValue::from_str(&reason));
        });

        Ok(Session { tx, conn })
    }

    async fn dial(&self, key: PublicKey, alpn: &[u8]) -> Result<Connection, JsError> {
        self.ep
            .connect(EndpointAddr::new(key), alpn)
            .await
            .map_err(|e| err(format!("could not reach host (is `pocketshell host` running?): {e}")))
    }
}

/// A live shell session.
#[wasm_bindgen]
pub struct Session {
    tx: mpsc::UnboundedSender<(u8, Vec<u8>)>,
    conn: Connection,
}

#[wasm_bindgen]
impl Session {
    /// Keystrokes to the host.
    pub fn write(&self, data: &[u8]) {
        let _ = self.tx.unbounded_send((DATA, data.to_vec()));
    }

    pub fn resize(&self, cols: u16, rows: u16) {
        let mut p = Vec::with_capacity(4);
        p.extend_from_slice(&cols.to_be_bytes());
        p.extend_from_slice(&rows.to_be_bytes());
        let _ = self.tx.unbounded_send((RESIZE, p));
    }

    pub fn close(&self) {
        self.tx.close_channel();
        self.conn.close(0u32.into(), b"bye");
    }
}

async fn write_frame(send: &mut SendStream, kind: u8, payload: &[u8]) -> Result<(), String> {
    let mut buf = Vec::with_capacity(5 + payload.len());
    buf.push(kind);
    buf.extend_from_slice(&(payload.len() as u32).to_be_bytes());
    buf.extend_from_slice(payload);
    send.write_all(&buf).await.map_err(|e| e.to_string())
}

/// Host -> on_data, until the shell exits. Ok(reason) for a clean end.
async fn pump_output(mut recv: RecvStream, on_data: &js_sys::Function) -> Result<String, String> {
    loop {
        let mut head = [0u8; 5];
        recv.read_exact(&mut head).await.map_err(|e| e.to_string())?;
        let len = u32::from_be_bytes([head[1], head[2], head[3], head[4]]) as usize;
        if len > MAX_FRAME {
            return Err(format!("frame too large ({len} bytes)"));
        }
        let mut payload = vec![0u8; len];
        recv.read_exact(&mut payload).await.map_err(|e| e.to_string())?;
        match head[0] {
            DATA => {
                let arr = js_sys::Uint8Array::from(payload.as_slice());
                let _ = on_data.call1(&JsValue::NULL, &arr);
            }
            EXIT if len == 4 => {
                let code = i32::from_be_bytes([payload[0], payload[1], payload[2], payload[3]]);
                return Ok(format!("shell exited (code {code})"));
            }
            ERROR => return Ok(format!("host error: {}", String::from_utf8_lossy(&payload))),
            _ => {}
        }
    }
}
