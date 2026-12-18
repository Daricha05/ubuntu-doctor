# Règles de diagnostic et score

Jeu de règles **2026.12.0** · formule de score **score-v1** · source : `shared/diagnostic-rules/ruleset.json`.

Les seuils sont des valeurs initiales **à calibrer sur le parc de référence** (CDC §7.5, §17). Toute modification d'un seuil ou d'une règle doit incrémenter `ruleset_version` ; la version est enregistrée dans chaque session et chaque rapport.

## Niveaux

- **Gravité** : `critical`, `high`, `medium`, `low`, `info` (CDC §7.3).
- **Confiance** (indépendante de la gravité) : `confirmed`, `high`, `medium`, `low`, `not_testable` (CDC §7.4).
- Un constat `not_testable` décrit une limite : la donnée n'existe pas ou n'est pas accessible. Il ne pénalise pas le score et n'est jamais interprété comme « sain ».

## Règles

| Identifiant | Module | Titre | Version |
|---|---|---|---|
| `storage.smart_overall_failed` | storage | Autotest SMART global en échec | 1 |
| `storage.smart_media_errors` | storage | Erreurs média signalées par le disque | 1 |
| `storage.smart_sector_issues` | storage | Secteurs réalloués ou en attente | 1 |
| `storage.nvme_critical_warning` | storage | Avertissement critique NVMe | 1 |
| `storage.nvme_wear` | storage | Usure avancée du SSD NVMe | 1 |
| `storage.disk_temperature` | storage | Température disque élevée | 1 |
| `storage.low_free_space` | storage | Espace disque faible | 1 |
| `storage.readonly_fs` | storage | Système de fichiers monté en lecture seule | 1 |
| `storage.smart_not_testable` | storage | Santé SMART non évaluable | 1 |
| `storage.io_errors_in_logs` | storage | Erreurs d'E/S stockage dans les journaux | 1 |
| `memory.low_available` | memory | Mémoire disponible faible | 1 |
| `memory.pressure` | memory | Pression mémoire élevée | 1 |
| `memory.swap_heavy` | memory | Swap fortement utilisé | 1 |
| `memory.ecc_errors` | memory | Erreurs mémoire ECC | 1 |
| `memory.oom_events` | memory | Processus tués par manque de mémoire | 1 |
| `cpu.sustained_load` | cpu | Charge CPU soutenue élevée | 1 |
| `cpu.high_temperature` | thermal | Température processeur élevée | 1 |
| `cpu.thermal_throttling` | cpu | Indices de limitation thermique | 1 |
| `cpu.hardware_errors` | cpu | Erreurs matérielles signalées par le noyau (MCE) | 1 |
| `thermal.no_sensors` | thermal | Températures non mesurables | 1 |
| `power.battery_worn` | power | Batterie usée | 1 |
| `gpu.no_driver` | gpu | GPU sans pilote chargé | 1 |
| `gpu.errors_in_logs` | gpu | Erreurs GPU dans les journaux | 1 |
| `system.failed_units` | system | Services systemd en échec | 1 |
| `system.reboot_required` | system | Redémarrage requis | 1 |
| `system.dpkg_issues` | system | Paquets dans un état incohérent | 1 |
| `system.slow_boot` | system | Démarrage lent | 1 |
| `system.not_lts` | system | Version Ubuntu non LTS | 1 |
| `network.no_default_route` | network | Aucune route par défaut | 1 |
| `network.no_dns` | network | Aucun serveur DNS configuré | 1 |
| `network.packet_loss` | network | Pertes de paquets | 1 |
| `network.high_latency` | network | Latence réseau élevée | 1 |
| `security.firewall_inactive` | security | Pare-feu UFW inactif | 1 |
| `security.security_updates` | security | Mises à jour de sécurité en attente | 1 |
| `security.updates_pending` | security | Mises à jour disponibles | 1 |
| `security.public_listeners` | security | Services en écoute sur le réseau | 1 |
| `security.ssh_root_login` | security | Connexion SSH root par mot de passe autorisée | 1 |
| `security.no_auto_updates` | security | Mises à jour automatiques désactivées | 1 |
| `performance.high_iowait` | performance | Attente d'E/S élevée | 1 |

## Seuils

| Clé | Valeur |
|---|---|
| `fs_free_pct_low` | 10 |
| `fs_free_pct_critical` | 3 |
| `fs_free_bytes_min` | 2147483648 |
| `mem_available_pct_low` | 10 |
| `mem_psi_some_avg60_high` | 20 |
| `swap_used_pct_high` | 80 |
| `cpu_load_ratio_15m_high` | 1.5 |
| `cpu_temp_high_margin_c` | 5 |
| `cpu_temp_fallback_high_c` | 90 |
| `disk_temp_high_c` | 65 |
| `nvme_percentage_used_high` | 90 |
| `battery_health_low_pct` | 60 |
| `battery_health_critical_pct` | 40 |
| `log_io_errors_high` | 5 |
| `ping_loss_pct_high` | 20 |
| `ping_rtt_ms_high` | 300 |
| `boot_time_s_slow` | 90 |
| `security_updates_warn` | 1 |
| `updates_pending_warn` | 50 |
| `iowait_pct_high` | 30 |

## Score (CDC §7.5)

```
pénalité(constat)   = pénalité[gravité] × facteur[confiance]
pénalité(domaine)   = min(max_domain_penalty, Σ pénalités des constats du domaine)
S = 100 − Σ(poids_d × pénalité_d) / Σ(poids des domaines évalués)
```

| Gravité | Pénalité |
|---|---|
| critical | 60 |
| high | 35 |
| medium | 15 |
| low | 5 |
| info | 0 |

| Confiance | Facteur |
|---|---|
| confirmed | 1.0 |
| high | 0.85 |
| medium | 0.6 |
| low | 0.3 |
| not_testable | 0.0 |

| Domaine | Poids |
|---|---|
| storage | 20 |
| cpu_thermal | 15 |
| memory | 15 |
| system | 15 |
| security | 10 |
| gpu | 10 |
| network | 5 |
| power | 5 |
| other | 5 |

- Un domaine est **évalué** si au moins une mesure de l'un de ses modules a été obtenue ; il est marqué **partiel** si un autre de ses modules n'a rien fourni.
- Les domaines non évalués sont **exclus** du calcul (jamais comptés à 100) et listés dans `not_evaluated` ; la **couverture** = poids évalués / poids totaux.
- Le score est un indicateur synthétique, **pas une probabilité de panne** ; l'interface et le rapport l'écrivent systématiquement.

## Corrélations

| Signaux | Effet |
|---|---|
| Erreurs d'E/S dans les journaux + indicateurs SMART défavorables | confiance des erreurs de journal +1 cran, liens croisés, limite « sans preuve formelle » |
| Throttling + température CPU élevée | confiance du throttling +1 cran |
| Événements OOM + pression/disponibilité mémoire | liens croisés |

## Ajouter une règle

1. Déclarer la règle (`version`, `module`, titres fr/en) et ses seuils dans `ruleset.json`, incrémenter `ruleset_version`.
2. Implémenter la fonction `@rule("domaine.nom")` dans `backend/app/diagnostics/rules/`.
3. Retourner des `Finding` avec au moins une `Evidence` (ou une limite explicite), une gravité et une confiance distinctes.
4. Ajouter des tests (cas positif, cas sain, données absentes) dans `backend/tests/test_rules.py`.
