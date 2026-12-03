//! OSone – the window in Rust.
//!
//! This is the same interface as the Electron app, shown by the system's web view (WebKitGTK)
//! inside a small Rust program. It uses the services the `osone` package set up
//! (speech, language model, audio, orchestrator): it starts them when it opens and stops them
//! when it closes, so the AI runs only while a window is open.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::collections::HashMap;
use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::Command;
use std::time::{Duration, Instant};

use tauri::{WebviewUrl, WebviewWindowBuilder};

const SERVICES: [&str; 5] = ["osone-ollama", "osone-speech", "osone-livekit", "osone-orchestrator", "osone-voice"];

fn home() -> PathBuf {
    PathBuf::from(std::env::var("HOME").unwrap_or_else(|_| ".".into()))
}

/// `~/.config/osone/desktop.env`, written by OSone's installer: where the orchestrator is and the login for it.
fn desktop_env() -> HashMap<String, String> {
    let config = std::env::var("XDG_CONFIG_HOME").map(PathBuf::from).unwrap_or_else(|_| home().join(".config"));
    let text = std::fs::read_to_string(config.join("osone/desktop.env")).unwrap_or_default();
    text.lines()
        .filter_map(|line| line.trim().split_once('='))
        .filter(|(key, _)| key.starts_with("OSONE_"))
        .map(|(key, value)| (key.to_string(), value.trim().to_string()))
        .collect()
}

fn installed_services() -> Vec<&'static str> {
    let units = std::env::var("XDG_CONFIG_HOME").map(PathBuf::from).unwrap_or_else(|_| home().join(".config")).join("systemd/user");
    SERVICES.into_iter().filter(|name| units.join(format!("{name}.service")).exists()).collect()
}

fn systemctl(action: &[&str], units: &[&str]) {
    if units.is_empty() {
        return;
    }
    let _ = Command::new("systemctl").arg("--user").args(action).args(units).status();
}

/// Start the services and wait until the orchestrator answers (at most a minute).
fn start_services(orchestrator: &str) {
    systemctl(&["start"], &installed_services());
    let address = orchestrator.trim_start_matches("http://").trim_end_matches('/').to_string();
    let Ok(socket) = address.parse::<SocketAddr>() else { return };
    let began = Instant::now();
    while began.elapsed() < Duration::from_secs(60) {
        if TcpStream::connect_timeout(&socket, Duration::from_millis(500)).is_ok() {
            return;
        }
        std::thread::sleep(Duration::from_millis(500));
    }
}

fn stop_services() {
    systemctl(&["stop", "--no-block"], &installed_services());
}

fn main() {
    let env = desktop_env();
    let orchestrator = env.get("OSONE_ORCHESTRATOR_URL").cloned().unwrap_or_else(|| "http://127.0.0.1:8787".into());
    let token = env.get("OSONE_CLIENT_TOKEN").cloned().unwrap_or_default();
    let manage_services = std::env::var("OSONE_RUST_NO_SERVICES").is_err();
    if manage_services {
        start_services(&orchestrator);
    }

    // The interface asks `window.osone` for its settings, exactly as in the Electron app.
    let config = serde_json::json!({
        "orchestratorUrl": orchestrator,
        "clientToken": token,
        "version": concat!(env!("CARGO_PKG_VERSION"), " Rust"),
    });
    let mut script = format!("window.osone = {{ shell: 'tauri', config: {config}, getConfig: async () => ({config}) }};");
    if std::env::var("OSONE_RUST_PROBE").is_ok() {
        // For the build check: tell the orchestrator what this web view can do.
        script.push_str(
            r#"
            window.addEventListener('load', () => setTimeout(async () => {
              const c = window.osone.config;
              const report = {
                userAgent: navigator.userAgent, secureContext: window.isSecureContext,
                peerConnection: typeof RTCPeerConnection, getUserMedia: typeof (navigator.mediaDevices && navigator.mediaDevices.getUserMedia),
                audioContext: typeof (window.AudioContext || window.webkitAudioContext), webSocket: typeof WebSocket,
                rendered: document.getElementById('root') ? document.getElementById('root').childElementCount : -1,
                text: document.body.innerText.slice(0, 120),
              };
              try {
                const s = await navigator.mediaDevices.getUserMedia({ audio: true });
                report.microphone = 'ok: ' + s.getAudioTracks().map(t => t.label).join(', ');
              } catch (e) { report.microphone = 'failed: ' + e.name + ' ' + e.message; }
              try {
                const pc = new RTCPeerConnection(); pc.createDataChannel('x');
                const offer = await pc.createOffer(); report.offer = offer.sdp.length + ' bytes of SDP'; pc.close();
              } catch (e) { report.offer = 'failed: ' + e.name + ' ' + e.message; }
              try {
                await fetch(c.orchestratorUrl + '/osone/local/client-report', { method: 'POST',
                  headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + c.clientToken }, body: JSON.stringify(report) });
              } catch (e) { console.error('report failed', e); }
            }, 4000));
            "#,
        );
    }

    let app = tauri::Builder::default()
        .setup(move |app| {
            let window = WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("OSone")
                .inner_size(1440.0, 900.0)
                .min_inner_size(960.0, 640.0)
                .maximized(true)
                .initialization_script(&script)
                .build()?;

            // Microphone and the audio connection: switched on in the web view, and the request
            // for the microphone is granted (the page is OSone's own interface, loaded from this program).
            #[cfg(target_os = "linux")]
            window.with_webview(|webview| {
                use webkit2gtk::{PermissionRequestExt, SettingsExt, WebViewExt};
                let view = webview.inner();
                if let Some(settings) = WebViewExt::settings(&view) {
                    settings.set_enable_media_stream(true);
                    settings.set_enable_webrtc(true);
                    settings.set_enable_mediasource(true);
                    settings.set_media_playback_requires_user_gesture(false);
                }
                view.connect_permission_request(|_, request| {
                    request.allow();
                    true
                });
            })?;
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("OSone konnte nicht gestartet werden");

    app.run(move |_handle, event| {
        if let tauri::RunEvent::Exit = event {
            if manage_services {
                stop_services();
            }
        }
    });
}
