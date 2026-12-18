# Stratégie de tests et résultats (CDC §15)

## Automatisés — `make test`

| Niveau | Outil | Fichiers | Résultat (17/12/2026) |
|---|---|---|---|
| Unitaires collecteurs et parseurs | pytest | `backend/tests/test_collectors.py` (faux `/proc` + `/sys`, sorties `smartctl` réelles anonymisées) | ✅ |
| Runner sûr, expurgation, config | pytest | `backend/tests/test_core.py` | ✅ |
| Règles, corrélation, score | pytest | `backend/tests/test_rules.py` | ✅ |
| IA (schéma, consentement, fournisseur simulé, injection) | pytest + `httpx.MockTransport` | `backend/tests/test_ai.py` | ✅ |
| Intégration API, sécurité, WebSocket, rapports, réparation | pytest + TestClient | `backend/tests/test_api.py` | ✅ |
| **Total backend** | | | **50 réussis** |
| Frontend (composants, i18n, formatage) | Vitest + Testing Library | `apps/desktop/src/__tests__/` | **6 réussis**, `tsc --noEmit` sans erreur |

## Vérifications manuelles effectuées

Environnement : Ubuntu 24.04.5 LTS, x86_64, machine virtuelle (virtio, sans DMI, sans capteurs).

1. **Moteur réel** : processus lancé (`python -m app --port 0`), diagnostic standard via HTTP,
   suivi des 7 types d'événements par WebSocket, PDF téléchargé et relu visuellement.
2. **Interface dans un navigateur headless** (Chrome + Playwright) : 16 captures, parcours
   diagnostic → constats → réparation simulée → thème sombre ; aucune erreur JavaScript.
3. **Paquet `.deb`** (PYVER=3.12) installé avec `apt`, moteur lancé par le lanceur installé sous un
   utilisateur **non privilégié** : session complète, dossier de données 0700, base 0600 ;
   constats obtenus : pertes de paquets (ICMP filtré → confiance faible), UFW inactif, mises à jour
   de sécurité en attente, ports exposés, SMART non testable (droits), capteurs absents.
4. **Helper privilégié** : 7 tentatives d'abus refusées (action inconnue, plage, `;reboot`, unité
   commençant par `-`, `;id`, argument en trop, `format-disk`) ; `apt-clean` et `journal-vacuum 30`
   exécutés ; refus si non lancé en root.
5. **Application Tauri** compilée (`cargo build`, sans avertissement) et lancée sous Xvfb : moteur
   démarré par l'application, jeton transmis, tableau de bord alimenté en direct.
   Arrêt brutal de l'application (`kill -9`) → moteur arrêté en moins de 4 s.
6. **Paquet complet** (binaire release + moteur, 12,6 Mo) installé, application lancée depuis
   `/usr/bin/ubuntu-doctor-ai` par un utilisateur normal : clic « Diagnostic rapide », progression
   WebSocket dans WebKitGTK, constats affichés ; fermeture → moteur arrêté.
   Ce test a révélé et fait corriger un défaut : sans la feature `custom-protocol`, le binaire release
   chargeait le serveur de développement au lieu de l'interface embarquée.

## Non vérifié ici (à faire avant bêta)

- Machine **physique** (SMART réel, capteurs, batterie, throttling, GPU dédié).
- **Ubuntu 22.04** (`PYVER=3.10`).
- Dialogue **Polkit** réel (aucun démon polkit/D-Bus système dans l'environnement de build).
- Ollama réel et fournisseur cloud réel (testés avec un transport HTTP simulé).

## Matrice de validation matérielle (CDC §15.2)

| Configuration | Statut |
|---|---|
| VM x86_64 Ubuntu 24.04, virtio, sans capteurs | ✅ testé |
| Intel portable (batterie, coretemp, throttling) | ⏳ |
| AMD bureau (k10temp, GPU dédié AMD/NVIDIA) | ⏳ |
| SSD NVMe / SSD SATA / HDD | ⏳ (parseurs testés sur sorties `smartctl` de référence) |
| Avec / sans accès SMART complet | 🟡 sans accès testé |
| Ubuntu 22.04 LTS | ⏳ |

## Mesures de qualité à suivre (CDC §15.4)

Taux de réussite par collecteur (`diagnostic_modules.status/coverage`), faux positifs par règle
(revue technicien → `findings.status = ignored`), durée médiane par profil (`started_at/completed_at`),
crashs et timeouts (`errors_json`, `rule_errors_json`). Ces données sont déjà enregistrées par session.
