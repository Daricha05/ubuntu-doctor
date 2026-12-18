# Architecture

## Processus (CDC §5.2)

| Processus | Technologie | Privilèges | Rôle |
|---|---|---|---|
| `ubuntu-doctor-desktop` | Tauri 2 (Rust) + React/TS | utilisateur | Fenêtre, navigation, lancement et arrêt du moteur |
| `ubuntu-doctor-engine` | Python 3.10+, FastAPI, Uvicorn | utilisateur | API locale, collecte, règles, score, stockage, IA, rapports |
| `ubuntu-doctor-helper` | `sh`, via `pkexec` | root, à la demande | 6 actions de maintenance prédéfinies, paramètres revalidés |

Démarrage :

1. Tauri génère un jeton de 256 bits (`getrandom`) et lance le moteur avec `UDA_SESSION_TOKEN`,
   `--port 0 --exit-with-parent`.
2. Le moteur ouvre un socket sur `127.0.0.1` (port libre), écrit `{"event":"ready","port":…}`
   sur sa sortie standard et ne journalise jamais le jeton.
3. Tauri lit le port et expose `{base_url, token}` à l'interface par la commande `backend_config`.
4. À la fermeture, Tauri tue le moteur ; si Tauri est tué brutalement, le moteur détecte la
   disparition de son parent et s'arrête (vérifié).

## Pipeline de diagnostic (CDC §7.1)

```
collecte → normalisation (Measurement) → règles par domaine → constats + preuves
        → corrélation inter-domaines → score (déterministe, versionné) → IA facultative → rapport
```

- **Collecteurs** (`backend/app/collectors/`) : chacun renvoie des `Measurement` typées
  (`collector_id, component, metric, value, unit, source, collected_at, status, quality`) et des
  données structurées (inventaire). Une exception dans un collecteur est capturée : le module est
  marqué `failed`, la session continue (NFR-004, vérifié par test).
- **Exécution des outils** (`core/runner.py`) : liste blanche de binaires, liste d'arguments (jamais
  de shell), timeout, limite de sortie, locale `C`, statuts `unavailable / permission_denied /
  timeout / error` au lieu d'exceptions.
- **Profils** : `quick` (sans journaux, sans ping, SMART `-H -A`), `standard` (+ journaux 24 h,
  réseau, sécurité, `dpkg --audit`, temps de démarrage), `deep` (échantillonnage CPU 5 s, journaux
  7 jours, 10 pings, journal d'autotest SMART ; **aucun stress test**).
- **Sessions** exécutées une à la fois dans un thread dédié, annulables entre deux collecteurs.
- **Événements** : `diagnostic_started, module_started, finding_detected, module_completed,
  ai_analysis_started, diagnostic_completed, diagnostic_failed` sur WebSocket ; repli de polling
  `GET /diagnostics/{id}/events` utilisé automatiquement par l'interface.

## Moteur de règles

- `shared/diagnostic-rules/ruleset.json` : version du jeu de règles, version de la formule de
  score, poids des domaines, pénalités, **tous les seuils**, métadonnées de chaque règle.
- `backend/app/diagnostics/rules/*.py` : une fonction par règle (`@rule("storage.nvme_wear")`).
  Un test vérifie que chaque règle du JSON est implémentée et inversement.
- Une règle qui lève une exception est isolée (`rule_errors` dans la session).
- Corrélations explicites (`engine.correlate`) : elles relèvent la confiance d'un cran et ajoutent
  une limite écrite « renforce l'hypothèse … sans en apporter la preuve ».

## Données (CDC §10)

SQLite dans `~/.local/share/ubuntu-doctor-ai/` (dossier 0700, base 0600). Tables du CDC plus
`measurements` (mesures brutes séparées des constats) et `schema_migrations`. Migrations SQL
versionnées dans `backend/app/database/migrations/`. Rétention configurable appliquée à
l'enregistrement des paramètres ; purge complète disponible.

## Interface

React 19 + React Router (HashRouter, compatible `tauri://`). 12 écrans : tableau de bord,
diagnostic, constats, matériel, performance, thermique, sécurité, assistant IA, historique,
rapports, centre de réparation, paramètres. Français/anglais, thème clair/sombre/système,
navigation clavier, `aria-*`, mouvements réduits respectés.
