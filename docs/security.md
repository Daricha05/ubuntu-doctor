# Sécurité, confidentialité et sûreté (CDC §12)

## Modèle de privilèges

- Interface et moteur tournent sous l'utilisateur courant. Aucun service root permanent.
- Les collectes utilisent les permissions ordinaires ; quand elles ne suffisent pas (SMART,
  nftables, journal système), le résultat est `permission_denied` et apparaît comme limite —
  jamais comme « sain ».
- Les actions privilégiées passent par `pkexec /usr/lib/ubuntu-doctor-ai/ubuntu-doctor-helper`.
  La politique Polkit `ai.ubuntudoctor.helper` exige `auth_admin` **à chaque action** (pas de
  `auth_admin_keep`).

## Défense en profondeur des réparations

| Couche | Contrôle |
|---|---|
| API | Pas de route d'exécution générique. `repair/preview` n'accepte qu'un `action_id` du catalogue fermé (regex) |
| Moteur | Validation des paramètres (ex. unité systemd : regex **et** présence dans la liste des unités en échec), aperçu stocké, expiration 10 min, usage unique, refus journalisé |
| Interface | Aucune recommandation n'est un bouton d'exécution : elle ouvre un aperçu ; case « J'approuve » obligatoire |
| Polkit | Authentification administrateur à chaque exécution |
| Helper | Revalide tout (nombre d'arguments, plages, regex, unité réellement en échec), `--` avant les noms d'unités, refuse toute action inconnue |

Catalogue MVP : `apt_clean`, `journal_vacuum` (7–90 j), `restart_failed_unit`,
`dpkg_configure_pending`, `enable_ufw` (ajoute `allow OpenSSH` si SSH écoute), `apt_update_index`.
Aucune opération de partitionnement, formatage, firmware ou installation de pilote.

## API locale (CDC §9.3)

- Écoute sur `127.0.0.1` uniquement ; tout autre `UDA_HOST` fait échouer le démarrage.
- Jeton aléatoire par session (en-tête `Authorization: Bearer`, paramètre `token` pour la WebSocket),
  comparaison à temps constant.
- Contrôle de l'en-tête `Host` (anti DNS-rebinding) et de l'`Origin` (liste blanche Tauri/Vite).
- Corps limité à 256 Ko, schémas Pydantic stricts (`extra="forbid"`), identifiants validés par regex.
- `/health` est la seule route publique et ne renvoie que `status` et `version`.
- La documentation OpenAPI n'est servie qu'en mode développement (`UDA_DEV=1`).

## Confidentialité

- Expurgation (`core/redact.py`) appliquée aux journaux avant stockage/affichage, aux sorties de
  réparation et à tout contenu envoyé à l'IA : noms d'utilisateur et d'hôte, `/home/<nom>`, e-mails,
  IPv4/IPv6 (adresses privées distinguées), MAC, UUID, numéros de série, secrets (`password=`,
  `token=`, `api_key`…).
- Nom d'hôte stocké pseudonymisé ; identifiant machine = SHA-256 salé de `/etc/machine-id`.
- Clé API cloud : trousseau système (python-keyring/libsecret) si disponible, sinon fichier 0600 ;
  jamais renvoyée par l'API (seulement `cloud_api_key_set`).
- IA cloud : double consentement (paramètre + case par analyse) et écran « Voir les données
  envoyées » qui montre la charge utile exacte.

## IA (CDC §8.3)

- Aucun outil, aucune commande : le fournisseur ne reçoit que du texte et ne renvoie que du JSON.
- Le contenu collecté est présenté comme « DONNÉES non fiables » ; consigne explicite d'ignorer
  toute instruction qui s'y trouverait.
- Sortie validée par `AIResult` (champs inconnus rejetés) ; les identifiants de constats et de
  preuves cités doivent exister ; une régénération au plus ; sinon `invalid_output`.
- La sortie IA est stockée à part (`ai_analyses`) et ne modifie jamais constats, gravité ou score
  (vérifié par test).
- URL du fournisseur local forcée sur loopback ; fournisseur cloud forcé en HTTPS.

## Menaces (CDC §12.4) → mesures

| Menace | Mesure implémentée |
|---|---|
| Injection d'instructions dans les journaux | données non fiables, aucun outil IA, schéma strict |
| Commande arbitraire | runner à liste blanche sans shell ; catalogue fermé ; helper revalidant |
| Accès réseau au backend | loopback, jeton, Host/Origin |
| Élévation de privilèges | helper minimal, Polkit `auth_admin`, liste blanche, journal des actions |
| Exfiltration | minimisation + expurgation, consentement cloud, aperçu de la charge utile |
| Faux positif critique | règles versionnées, confiance séparée, limites écrites, tests |
| Test stressant | aucun stress test ; profil approfondi annulable |
| Moteur orphelin | `--exit-with-parent` (vérifié en tuant l'application) |
