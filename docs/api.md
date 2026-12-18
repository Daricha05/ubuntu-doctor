# API locale

Base : `http://127.0.0.1:<port>/api/v1` — port annoncé par le moteur au démarrage (8765 par défaut en développement).

Authentification : `Authorization: Bearer <jeton de session>` sur toutes les routes sauf `/health`. WebSocket : `?token=<jeton>`.
Contrat complet : `shared/api-contracts/openapi.json` (généré par `make contracts`).

| Méthode | Route | Description |
|---|---|---|
| GET | `/health` | État du moteur (public, minimal) |
| GET | `/system/overview` | Vue d'ensemble en direct |
| GET | `/system/hardware` | Inventaire matériel |
| GET | `/system/os` | Distribution et noyau |
| GET | `/system/processes` | Processus et consommation |
| GET | `/system/sensors` | Capteurs disponibles |
| GET | `/system/storage` | Disques, partitions et santé accessible |
| GET | `/system/network` | Interfaces et état réseau |
| GET | `/system/capabilities` | Outils système présents / manquants |
| POST | `/diagnostics/quick` | Lancer un diagnostic rapide (202) |
| POST | `/diagnostics/full` | Lancer un diagnostic complet (202) |
| GET | `/diagnostics/latest` | Dernière session terminée |
| GET | `/diagnostics/{diag_id}` | État, résumé, score et constats d'une session |
| GET | `/diagnostics/{diag_id}/findings` | Constats filtrables (severity, confidence, module, status) |
| PATCH | `/diagnostics/findings/{uid}` | Changer l'état d'un constat |
| GET | `/diagnostics/{diag_id}/measurements` | Mesures brutes normalisées |
| GET | `/diagnostics/{diag_id}/modules-data` | Données structurées par module |
| POST | `/diagnostics/{diag_id}/cancel` | Annuler une session en cours |
| GET | `/diagnostics/{diag_id}/events` | Progression et événements (repli de polling) |
| POST | `/diagnostics/{diag_id}/ai-analysis` | Demander une analyse IA |
| POST | `/diagnostics/{diag_id}/ai-preview` | Voir les données qui seraient envoyées à l'IA |
| GET | `/diagnostics/{diag_id}/ai-analyses` | Analyses IA de la session |
| GET | `/history` | Lister les sessions |
| GET | `/history/compare` | Comparer deux sessions (avant/après) |
| GET | `/history/metrics` | Historique d'une métrique |
| DELETE | `/history/{diag_id}` | Supprimer une session |
| POST | `/history/purge` | Supprimer toutes les données locales (confirmation requise) |
| GET | `/reports/{diag_id}` | Rapport JSON |
| GET | `/reports/{diag_id}/pdf` | Télécharger le PDF |
| GET | `/reports/{diag_id}/json` | Télécharger le JSON |
| GET | `/repair/actions` | Catalogue des actions autorisées |
| POST | `/repair/preview` | Prévisualiser une action autorisée |
| POST | `/repair/execute` | Exécuter une action approuvée (aperçu à usage unique) |
| GET | `/repair/history` | Journal des actions |
| GET | `/settings` | Lire les paramètres |
| PUT | `/settings` | Mettre à jour les paramètres |
| WS | `/ws/diagnostics/{diag_id}?token=…` | Événements de progression |

## Lancer une analyse

```http
POST /api/v1/diagnostics/full
Authorization: Bearer …
Content-Type: application/json

{"modules": ["hardware","cpu","memory","storage","gpu","thermal","network","system","security"], "include_ai": true, "test_level": "standard"}
```

Réponse `202` :

```json
{"diagnostic_id": "diag_3f2a…", "status": "queued", "progress": 0}
```

## Événements

`diagnostic_started`, `module_started`, `finding_detected`, `module_completed`, `ai_analysis_started`, `diagnostic_completed`, `diagnostic_failed` — chaque message : `{event, diagnostic_id, progress, module?, finding_id?, message?}`. Si la WebSocket tombe, `GET /diagnostics/{id}/events` renvoie l'état et l'historique des événements.

## Codes d'erreur

| Code | Cas |
|---|---|
| 401 | jeton absent ou invalide |
| 403 | `Host` ou `Origin` non autorisé |
| 404 | session/constat introuvable |
| 409 | aperçu de réparation expiré, déjà utilisé ou devenu invalide |
| 413 | requête trop volumineuse |
| 422 | entrée invalide (schéma strict) ou action non autorisée |
