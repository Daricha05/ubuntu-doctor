# Ubuntu Doctor AI

Application desktop de diagnostic, d'audit et d'assistance à la maintenance pour Ubuntu.
Elle collecte l'état matériel et logiciel de la machine, applique des **règles déterministes
versionnées**, relie chaque constat à des **preuves datées et sourcées**, sépare **gravité** et
**confiance**, calcule un **score indicatif** (avec sa couverture) et propose des recommandations.
L'IA (locale ou cloud) est **facultative** et n'a aucun pouvoir d'action.

> Implémentation de référence du cahier des charges v1.0 (17/12/2026) — périmètre MVP P0 + P1,
> et une partie du P2 (prévisualisation/exécution contrôlée des réparations, comparaison avant/après).

## Architecture

```
┌──────────────────────────── ubuntu-doctor-desktop (Tauri 2, Rust) ───────────────────────────┐
│  Interface React/TypeScript (WebKitGTK)  ──HTTP/WS loopback + jeton──►  ubuntu-doctor-engine │
│  lance le moteur, génère le jeton,                                      (Python, FastAPI)    │
│  expose {port, jeton} via `backend_config`                              utilisateur courant  │
└──────────────────────────────────────────────────────────────────────────────────────────────┘
        ubuntu-doctor-engine : collecteurs (agent) → règles → corrélation → score → SQLite → rapports
                                │                                   └─► IA facultative (Ollama / API cloud)
                                └─ actions approuvées ──► pkexec ──► ubuntu-doctor-helper (root, liste blanche)
```

| Dossier | Contenu |
|---|---|
| `apps/desktop/` | Interface React/TS (12 écrans), `src-tauri/` processus desktop Rust |
| `backend/app/collectors/` | Agent système : 12 collecteurs normalisés (contrat §6.1) |
| `backend/app/diagnostics/` | Moteur de règles (39 règles), corrélation, score, pipeline et événements |
| `backend/app/ai/` | Fournisseurs Ollama / API compatible OpenAI, consignes versionnées, validation stricte |
| `backend/app/repair/` | Catalogue fermé d'actions, prévisualisation → approbation → Polkit → contrôle |
| `backend/app/reports/` | Rapports PDF (ReportLab) et JSON |
| `backend/app/database/` | SQLite, migrations versionnées, dépôt |
| `shared/diagnostic-rules/` | `ruleset.json` : seuils, poids, versions (source de vérité des règles) |
| `shared/api-contracts/` | OpenAPI + schémas JSON (constat, mesure, sortie IA…) |
| `packaging/` | Helper privilégié, politique Polkit, construction du `.deb` |
| `docs/` | Architecture, API, sécurité, règles, installation, guide utilisateur, tests, traçabilité CDC |

## Démarrage rapide (développement)

```bash
make setup          # dépendances Ubuntu, Rust, venv Python, npm
make test           # 50 tests backend + 6 tests frontend + vérif. helper
make dev            # application desktop Tauri (lance le moteur automatiquement)
make dev-browser    # variante sans Tauri : moteur :8765 + interface http://127.0.0.1:1420
```

Moteur seul : `cd backend && UDA_DEV=1 python3 -m app --port 8765` (affiche le jeton en mode dev ;
documentation interactive sur `/docs`).

## Paquet .deb

```bash
PYVER=3.12 make deb      # Ubuntu 24.04 LTS
PYVER=3.10 make deb      # Ubuntu 22.04 LTS
sudo apt install ./dist/ubuntu-doctor-ai_0.1.0_amd64.deb
```

Voir [`docs/installation.md`](docs/installation.md).

## Ce qui a été vérifié

Voir [`docs/testing.md`](docs/testing.md) : tests automatisés, exécution réelle du moteur (HTTP + WebSocket),
paquet `.deb` installé et lancé sous un utilisateur non privilégié, helper testé contre des
injections, application Tauri compilée et lancée (WebKitGTK) avec le moteur. Les limites de cette
validation (pas de machine physique, pas de Polkit actif) y sont listées.

## Licence

Voir `LICENSE` (licence définitive à confirmer — CDC Annexe C).
