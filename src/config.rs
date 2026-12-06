//! Where pocketshell keeps its keys and pairing state.
//!
//! Everything lives in one folder: `$POCKETSHELL_HOME`, or `~/.pocketshell`.
//!
//!   secret.key     this device's private key (hex). Never leaves the device.
//!   authorized     host only: the ONE public key allowed to connect.
//!   hosts.json     client only: nickname -> host public key.
//!   sessions.log   host only: one line per accepted / rejected connection.

use std::{
    collections::BTreeMap,
    fs,
    io::Write,
    path::PathBuf,
    str::FromStr,
    time::{SystemTime, UNIX_EPOCH},
};

use anyhow::{Context, Result, bail};
use iroh::{PublicKey, SecretKey};

pub fn dir() -> Result<PathBuf> {
    let dir = match std::env::var_os("POCKETSHELL_HOME") {
        Some(d) => PathBuf::from(d),
        None => {
            let home = std::env::var_os("HOME").context("HOME is not set")?;
            PathBuf::from(home).join(".pocketshell")
        }
    };
    if !dir.exists() {
        fs::create_dir_all(&dir)?;
        restrict(&dir, 0o700)?;
    }
    Ok(dir)
}

/// Write a file that only the current user can read.
fn write_private(path: &PathBuf, contents: &str) -> Result<()> {
    let mut opts = fs::OpenOptions::new();
    opts.write(true).create(true).truncate(true);
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut f = opts.open(path)?;
    f.write_all(contents.as_bytes())?;
    restrict(path, 0o600)?;
    Ok(())
}

#[allow(unused_variables)]
fn restrict(path: &PathBuf, mode: u32) -> Result<()> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(path, fs::Permissions::from_mode(mode))?;
    }
    Ok(())
}

/// Load this device's identity, creating it on first run.
pub fn secret_key() -> Result<SecretKey> {
    let path = dir()?.join("secret.key");
    if path.exists() {
        let hex = fs::read_to_string(&path)?;
        let bytes: [u8; 32] = hex::decode(hex.trim())?
            .try_into()
            .map_err(|_| anyhow::anyhow!("secret.key is corrupt"))?;
        Ok(SecretKey::from_bytes(&bytes))
    } else {
        let key = SecretKey::generate();
        write_private(&path, &hex::encode(key.to_bytes()))?;
        Ok(key)
    }
}

// ---------- host side ----------

pub fn authorized() -> Result<Option<PublicKey>> {
    let path = dir()?.join("authorized");
    if !path.exists() {
        return Ok(None);
    }
    let s = fs::read_to_string(path)?;
    let s = s.trim();
    if s.is_empty() {
        return Ok(None);
    }
    Ok(Some(
        PublicKey::from_str(s).context("authorized file is corrupt")?,
    ))
}

pub fn set_authorized(key: &PublicKey) -> Result<()> {
    write_private(&dir()?.join("authorized"), &key.to_string())
}

pub fn clear_authorized() -> Result<bool> {
    let path = dir()?.join("authorized");
    if path.exists() {
        fs::remove_file(path)?;
        Ok(true)
    } else {
        Ok(false)
    }
}

pub fn log_session(line: &str) {
    let ts = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let entry = format!("{ts} {line}\n");
    eprint!("[pocketshell] {line}\r\n");
    if let Ok(dir) = dir() {
        let mut opts = fs::OpenOptions::new();
        opts.create(true).append(true);
        #[cfg(unix)]
        {
            use std::os::unix::fs::OpenOptionsExt;
            opts.mode(0o600);
        }
        if let Ok(mut f) = opts.open(dir.join("sessions.log")) {
            let _ = f.write_all(entry.as_bytes());
        }
    }
}

// ---------- client side ----------

pub fn hosts() -> Result<BTreeMap<String, String>> {
    let path = dir()?.join("hosts.json");
    if !path.exists() {
        return Ok(BTreeMap::new());
    }
    Ok(serde_json::from_str(&fs::read_to_string(path)?)?)
}

pub fn save_host(name: &str, encoded: &str) -> Result<()> {
    let mut all = hosts()?;
    all.insert(name.to_string(), encoded.to_string());
    write_private(
        &dir()?.join("hosts.json"),
        &serde_json::to_string_pretty(&all)?,
    )
}

pub fn remove_host(name: &str) -> Result<bool> {
    let mut all = hosts()?;
    let existed = all.remove(name).is_some();
    write_private(
        &dir()?.join("hosts.json"),
        &serde_json::to_string_pretty(&all)?,
    )?;
    Ok(existed)
}

/// Accept either a saved nickname or a raw host key (`<key>[@ip:port,...]`).
pub fn resolve_host(name_or_key: &str) -> Result<crate::client::HostAddr> {
    if let Some(k) = hosts()?.get(name_or_key) {
        return crate::client::HostAddr::parse(k);
    }
    match crate::client::HostAddr::parse(name_or_key) {
        Ok(h) => Ok(h),
        Err(_) => bail!(
            "unknown host '{name_or_key}'. Pair first with: pocketshell pair <ticket> --name {name_or_key}"
        ),
    }
}
