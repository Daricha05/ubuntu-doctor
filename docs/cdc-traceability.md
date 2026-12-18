# Traçabilité cahier des charges → implémentation

État : ✅ implémenté et testé · 🟡 implémenté partiellement / à valider sur matériel réel · ⏳ hors MVP (prévu)

## Exigences fonctionnelles (§4)

| Exigence | État | Implémentation |
|---|---|---|
| MOD-001 Tableau de bord | ✅ | `pages/Dashboard.tsx` : score + explication + couverture, alertes, indicateurs en direct, couverture des modules, lancement rapide/complet |
| MOD-002 Inventaire matériel | ✅ | `collectors/hardware.py` (DMI, PCI, USB, UEFI/BIOS), `pages/SystemPages.tsx#Hardware` ; source et disponibilité par propriété ; valeurs génériques du firmware rejetées |
| MOD-003 CPU | ✅ | `collectors/cpu.py` : modèle, cœurs/threads, charge, utilisation, fréquences, compteurs de throttling ; MCE via journaux sans surinterprétation |
| MOD-004 Mémoire | ✅ | `collectors/memory.py` : totale, disponible, cache, swap, PSI, ECC/EDAC ; test spécialisé recommandé (memtest86+) |
| MOD-005 Stockage | ✅ 🟡 | `collectors/storage.py` : lsblk, montages, espace, SMART ATA/NVMe (`smartctl -j`) ; règles média, secteurs, usure, avertissements NVMe, température, lecture seule ; sauvegarde en P1. Attributs constructeurs à valider sur parc réel |
| MOD-006 GPU | ✅ 🟡 | `collectors/power_gpu.py` : DRM, pilote lié, lspci, `nvidia-smi` si présent ; erreurs GPU des journaux |
| MOD-007 Thermique | ✅ | `collectors/thermal.py` : hwmon + thermal zones, seuils déclarés par le pilote, ventilateurs ; absence → non testable |
| MOD-008 Alimentation | ✅ | batterie (santé, cycles, charge), secteur ; aucune conclusion sur l'absence de capteur |
| MOD-009 Carte mère/firmware | ✅ | DMI board/bios ; aucune mise à jour firmware proposée |
| MOD-010 Ubuntu/Kernel | ✅ | os-release, noyau, uptime, unités en échec, reboot-required, `dpkg --audit`, temps de démarrage, noyau « tainted » |
| MOD-011 Pilotes | 🟡 | modules noyau chargés, GPU sans pilote ; changement de pilote = recommandation à confirmer (pas d'action d'installation dans le catalogue MVP) |
| MOD-012 Réseau | ✅ | interfaces, route par défaut, DNS, ping vers cibles configurables (validées) avec cible indiquée |
| MOD-013 Sécurité | ✅ | UFW (+ nftables), ports en écoute, mises à jour/sécurité (simulation APT), mises à jour automatiques, `PermitRootLogin` |
| MOD-014 Performance | ✅ | processus CPU/mémoire, I/O wait ; optimisations via centre de réparation (réversibles signalées) |
| MOD-015 Journaux | ✅ | `collectors/logs.py` : fenêtre configurable, regroupement, 10 motifs reliés aux composants, expurgation avant stockage |
| MOD-016 Moteur | ✅ | 39 règles versionnées, constats/preuves/causes/gravité/confiance, corrélation non causale |
| MOD-017 Assistant IA | ✅ | Ollama / API compatible OpenAI / désactivé, sortie JSON validée, aucune commande |
| MOD-018 Centre de réparation | ✅ 🟡 | aperçu, approbation, Polkit, journalisation, contrôle post-action ; Polkit non testé dans l'environnement de build (pas de démon) |
| MOD-019 Historique | ✅ | sessions horodatées, comparaison, suppression, export, purge |
| MOD-020 Rapports | ✅ | PDF + JSON avec versions moteur/règles/formule |

## Critères d'acceptation MVP (§15.3)

| # | Critère | Vérification |
|---|---|---|
| 23 | Installation et démarrage sur les versions ciblées | `.deb` installé et moteur lancé sur Ubuntu 24.04 (Python 3.12) ; application Tauri lancée sous WebKitGTK. **22.04 non testé** |
| 24 | Pas de propriété inventée | statuts `unavailable/permission_denied`, rejet des valeurs génériques DMI (`test_hardware_dmi_and_placeholders`) |
| 25 | Hors ligne | aucune dépendance réseau hors ping/IA ; tests exécutés sans Internet |
| 26 | Preuve ou limite pour chaque constat | `test_quick_diagnostic_full_flow` vérifie chaque constat |
| 27 | Échec de collecteur isolé et visible | `test_collector_failure_is_isolated` |
| 28 | Confiance séparée de la gravité | schéma + UI (`components.test.tsx`) |
| 29 | Couverture et domaines non évalués | `test_score_excludes_unevaluated_domains_and_reflects_findings` |
| 30 | IA désactivable | `test_disabled_provider_does_not_block` |
| 31 | IA validée, aucune action | `test_validate_output_*`, `test_ai_never_changes_findings` |
| 32 | Persistance locale et export | SQLite + `/reports/{id}/pdf|json` |
| 33 | Aucune réparation sans validation | `test_repair_requires_preview_and_explicit_approval` + helper |
| 34 | Tests sécurité/compatibilité bloquants | tests sécurité API passés ; **compatibilité multi-machines à réaliser** |

## Restant avant la bêta (§14, semaines 7–8)

- Campagne sur machines physiques (Intel/AMD, SATA/NVMe/HDD, portable/fixe, avec/sans capteurs) :
  calibrer les seuils, mesurer faux positifs/négatifs par règle (§15.4).
- Valider Ubuntu 22.04 (`PYVER=3.10`) et le parcours Polkit sur un bureau réel.
- Choisir le modèle IA local par défaut et le fournisseur cloud (Annexe C).
- Licence, nom de domaine, identité visuelle, signature des paquets.
- Tests E2E desktop automatisés (Playwright contre `vite` est en place côté navigateur ; WebDriver Tauri à ajouter).

## Post-MVP (§18)

Surveillance prolongée et alertes de tendance (1.1), tests guidés et GPU avancé (1.2), rollback (1.3),
édition technicien multi-machines (2.0) — l'historique `metrics_history`, la comparaison de sessions et
le catalogue de réparation sont prévus pour être étendus.
