# Installation, mise à jour, désinstallation (CDC §16)

## Construire le paquet

Sur Ubuntu (de préférence la version ciblée) :

```bash
scripts/setup-dev.sh                 # WebKitGTK, Rust, Node, venv
PYVER=3.12 packaging/build-deb.sh    # Ubuntu 24.04 LTS  → dist/ubuntu-doctor-ai_0.1.0_amd64.deb
PYVER=3.10 packaging/build-deb.sh    # Ubuntu 22.04 LTS
SKIP_DESKTOP=1 packaging/build-deb.sh   # moteur seul (CI, serveurs sans affichage)
```

`PYVER` doit correspondre au paquet `python3` de la version d'Ubuntu ciblée : les dépendances
Python sont embarquées sous forme de wheels binaires pour cette version (pas de dépendance aux
paquets `python3-*` de la distribution, dont les versions — Pydantic notamment — sont trop anciennes).

## Contenu du paquet

| Chemin | Rôle |
|---|---|
| `/usr/bin/ubuntu-doctor-ai` | application desktop (Tauri) |
| `/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-engine` | lanceur du moteur (`python3 -sE`) |
| `/usr/lib/ubuntu-doctor-ai/site/` | moteur + dépendances embarquées |
| `/usr/lib/ubuntu-doctor-ai/ubuntu-doctor-helper` | helper privilégié (root:root 0755) |
| `/usr/share/polkit-1/actions/ai.ubuntudoctor.helper.policy` | politique Polkit |
| `/usr/share/ubuntu-doctor-ai/diagnostic-rules/ruleset.json` | règles et seuils versionnés |
| `/usr/share/applications/ubuntu-doctor-ai.desktop`, icônes hicolor | intégration bureau |

Dépendances requises : `python3 (>= PYVER)`, `libwebkit2gtk-4.1-0`, `libgtk-3-0`, `pkexec`,
`util-linux`, `iproute2`, `systemd`. Recommandées (capacités supplémentaires, affichées comme
manquantes dans **Paramètres › Outils système** si absentes) : `smartmontools`, `lm-sensors`,
`pciutils`, `usbutils`, `nvme-cli`, `ufw`, `iputils-ping`. Suggérée : `ollama`.

## Installer

```bash
sudo apt install ./dist/ubuntu-doctor-ai_0.1.0_amd64.deb
```

Pour des journaux système complets, l'utilisateur doit appartenir au groupe `adm` (ou
`systemd-journal`). Sans cela l'analyse des journaux est partielle et le rapport l'indique.
La lecture SMART nécessite généralement les droits root : sans eux, les disques apparaissent
comme « non testables » (jamais comme sains).

## Mises à jour

`apt install` d'une version plus récente : les données utilisateur
(`~/.local/share/ubuntu-doctor-ai/`) ne sont jamais touchées ; les migrations SQLite s'appliquent
au démarrage du moteur.

## Désinstaller

```bash
sudo apt remove ubuntu-doctor-ai
```

Les données utilisateur restent. Pour les supprimer : **Paramètres › Supprimer toutes les données
locales** avant la désinstallation, ou `rm -rf ~/.local/share/ubuntu-doctor-ai`.

## Publication

1. Construire sur un runner propre (voir `.github/workflows/ci.yml`).
2. Vérifier `dist/*.deb.sha256`.
3. Signer : `dpkg-sig --sign builder dist/*.deb` ou publier via un dépôt APT signé (`reprepro`/`aptly`).
4. Lister dans les notes de version les versions d'Ubuntu **réellement testées**.

## AppImage / Flatpak

Envisageables après validation (CDC §16.1). Points à traiter : accès aux interfaces système
(`/sys`, `/proc`, `smartctl`, `journalctl`) et appel du helper Polkit hors du bac à sable Flatpak.
