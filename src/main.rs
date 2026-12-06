//! pocketshell: a private, peer-to-peer terminal from your phone to your machine.
//!
//! One binary, two roles:
//!   on the server:  pocketshell host
//!   on the phone:   pocketshell pair <ticket> --name web
//!                   pocketshell connect web
//!                   pocketshell run web -- systemctl restart nginx

mod client;
mod config;
mod host;
mod proto;

use std::net::SocketAddr;

use anyhow::Result;
use clap::{Parser, Subcommand};

#[derive(Parser)]
#[command(
    name = "pocketshell",
    version,
    about = "Private peer-to-peer terminal from your phone to your server"
)]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}

#[derive(Subcommand)]
enum Cmd {
    /// Run on the server/laptop: wait for your paired phone.
    Host {
        /// Forget the currently paired device and print a fresh pairing code.
        #[arg(long)]
        pair: bool,
        /// Listen on a fixed UDP port (handy for LAN, VPN or port-forwarding).
        #[arg(long)]
        port: Option<u16>,
    },
    /// Run on the phone: pair with a host using the ticket it printed.
    Pair {
        ticket: String,
        /// A nickname for this host, e.g. `web` or `laptop`.
        #[arg(long, default_value = "default")]
        name: String,
    },
    /// Open a live interactive terminal on a paired host.
    Connect {
        #[arg(default_value = "default")]
        host: String,
        /// Try this direct IP:port first (e.g. 192.168.1.20:4433).
        #[arg(long)]
        addr: Option<SocketAddr>,
    },
    /// Run a single command on a paired host and print its output.
    Run {
        host: String,
        /// Try this direct IP:port first.
        #[arg(long)]
        addr: Option<SocketAddr>,
        #[arg(last = true, required = true)]
        command: Vec<String>,
    },
    /// Host: revoke the paired device (e.g. phone lost). Client: forget a host.
    Unpair {
        /// On a client, the host nickname to forget. Omit on the host.
        host: Option<String>,
    },
    /// Print this device's public key and paired hosts.
    Whoami,
}

#[tokio::main]
async fn main() {
    let cli = Cli::parse();
    match real_main(cli).await {
        Ok(code) => std::process::exit(code),
        Err(e) => {
            let _ = crossterm::terminal::disable_raw_mode();
            eprintln!("error: {e:#}");
            std::process::exit(1);
        }
    }
}

async fn real_main(cli: Cli) -> Result<i32> {
    let code = match cli.cmd {
        Cmd::Host { pair, port } => {
            host::run(pair, port).await?;
            0
        }
        Cmd::Pair { ticket, name } => {
            client::pair(&ticket, &name).await?;
            0
        }
        Cmd::Connect { host, addr } => client::connect(&host, addr).await?,
        Cmd::Run {
            host,
            addr,
            command,
        } => client::run(&host, &command.join(" "), addr).await?,
        Cmd::Unpair { host: Some(name) } => {
            if config::remove_host(&name)? {
                println!("Forgot host '{name}'.");
            } else {
                println!("No host named '{name}'.");
            }
            0
        }
        Cmd::Unpair { host: None } => {
            if config::clear_authorized()? {
                println!(
                    "Paired device revoked. It can no longer connect. Restart `pocketshell host` to pair again."
                );
            } else {
                println!("No device was paired.");
            }
            0
        }
        Cmd::Whoami => {
            println!("This device: {}", config::secret_key()?.public());
            if let Some(k) = config::authorized()? {
                println!("Allowed phone (host role): {k}");
            }
            for (name, key) in config::hosts()? {
                println!("Host '{name}': {key}");
            }
            0
        }
    };
    Ok(code)
}
