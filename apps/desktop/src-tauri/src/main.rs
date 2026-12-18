// Ubuntu Doctor AI — processus desktop (ubuntu-doctor-desktop).
//
// Rôle : lancer le moteur local (ubuntu-doctor-engine) sous l'utilisateur courant,
// lui transmettre un jeton de session aléatoire, lire le port effectif annoncé
// sur sa sortie standard, puis exposer {base_url, token} à l'interface via la
// commande `backend_config`. Le moteur est arrêté à la fermeture de l'application.
// Aucune élévation de privilèges ici : les actions privilégiées passent par Polkit.
#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::io::{BufRead, BufReader};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::thread;

use serde::Serialize;
use tauri::{Manager, RunEvent, State};

const PROD_ENGINE: &str = "/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-engine";

#[derive(Clone, Serialize)]
struct BackendConfig {
    base_url: String,
    token: String,
}

#[derive(Default)]
struct Engine {
    child: Mutex<Option<Child>>,
    config: Mutex<Option<BackendConfig>>,
    error: Mutex<Option<String>>,
}

#[tauri::command]
fn backend_config(state: State<'_, Engine>) -> Result<BackendConfig, String> {
    if let Some(cfg) = state.config.lock().unwrap().clone() {
        return Ok(cfg);
    }
    Err(state
        .error
        .lock()
        .unwrap()
        .clone()
        .unwrap_or_else(|| "moteur en cours de démarrage".into()))
}

fn session_token() -> String {
    let mut buf = [0u8; 32];
    getrandom::fill(&mut buf).expect("générateur aléatoire indisponible");
    buf.iter().map(|b| format!("{b:02x}")).collect()
}

/// Commande de lancement du moteur :
/// - `UDA_ENGINE_CMD` (chemin d'un exécutable) si défini ;
/// - en production, le lanceur installé par le paquet .deb ;
/// - en développement, `python3 -m app` depuis le dossier backend du dépôt.
fn engine_command() -> Command {
    if let Ok(custom) = std::env::var("UDA_ENGINE_CMD") {
        return Command::new(custom);
    }
    if PathBuf::from(PROD_ENGINE).exists() {
        return Command::new(PROD_ENGINE);
    }
    let backend = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../backend");
    let venv = backend.join(".venv/bin/python");
    let python = if venv.exists() { venv } else { PathBuf::from("python3") };
    let mut cmd = Command::new(python);
    cmd.args(["-m", "app"]).current_dir(backend);
    cmd
}

fn start_engine(app: &tauri::AppHandle) {
    let token = session_token();
    let mut cmd = engine_command();
    cmd.args(["--port", "0", "--exit-with-parent"])
        .env("UDA_SESSION_TOKEN", &token)
        .env_remove("UDA_HOST") // loopback imposé
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::inherit());

    let state = app.state::<Engine>();
    let mut child = match cmd.spawn() {
        Ok(c) => c,
        Err(e) => {
            *state.error.lock().unwrap() = Some(format!("impossible de lancer le moteur : {e}"));
            return;
        }
    };
    let stdout = child.stdout.take().expect("stdout du moteur");
    *state.child.lock().unwrap() = Some(child);

    let handle = app.clone();
    thread::spawn(move || {
        let reader = BufReader::new(stdout);
        for line in reader.lines().map_while(Result::ok) {
            let Ok(v) = serde_json::from_str::<serde_json::Value>(&line) else { continue };
            if v.get("event").and_then(|e| e.as_str()) == Some("ready") {
                let port = v.get("port").and_then(|p| p.as_u64()).unwrap_or(0);
                let st = handle.state::<Engine>();
                *st.config.lock().unwrap() = Some(BackendConfig {
                    base_url: format!("http://127.0.0.1:{port}"),
                    token: token.clone(),
                });
            }
        }
        // sortie standard fermée : le moteur s'est arrêté
        let st = handle.state::<Engine>();
        if st.config.lock().unwrap().is_none() {
            *st.error.lock().unwrap() = Some("le moteur s'est arrêté au démarrage".into());
        }
    });
}

fn stop_engine(app: &tauri::AppHandle) {
    if let Some(mut child) = app.state::<Engine>().child.lock().unwrap().take() {
        let _ = child.kill();
        let _ = child.wait();
    }
}

fn main() {
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .manage(Engine::default())
        .invoke_handler(tauri::generate_handler![backend_config])
        .setup(|app| {
            start_engine(app.handle());
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("erreur au démarrage de Ubuntu Doctor AI");

    app.run(|handle, event| {
        if let RunEvent::Exit = event {
            stop_engine(handle);
        }
    });
}
