# Guide utilisateur

## Lancer un diagnostic

- **Tableau de bord › Diagnostic rapide** : quelques secondes, sans journaux ni test réseau.
- **Diagnostic complet** : choisir le profil (rapide, standard, approfondi) et les modules.
  Le profil approfondi dure plus longtemps, ne lance **aucun stress test** et peut être annulé.
- Un diagnostic est **en lecture seule** : rien n'est modifié sur la machine.

## Lire les résultats

Chaque constat affiche :

- une **gravité** (critique → info) et, séparément, une **confiance** (confirmé → non testable) ;
- les **preuves** : mesure, valeur, unité, source (fichier `/sys`, commande, outil) et heure ;
- les **causes possibles**, les **recommandations** par priorité et les **limites** du test ;
- la vue technique (identifiant de règle et version, composant, corrélations).

« Non testable » signifie que la machine ne fournit pas l'information (capteur absent, droits
insuffisants, contrôleur non compatible). Ce n'est **jamais** un signe de bonne santé.

Le **score indicatif** résume les constats ; il est accompagné de sa couverture et des domaines non
évalués. Ce n'est pas une probabilité de panne.

## Assistant IA (facultatif)

Désactivé par défaut. Dans **Paramètres › Intelligence artificielle** :

- **Local (Ollama)** : installer Ollama, `ollama pull llama3.1:8b`, choisir « local ». Rien ne quitte la machine.
- **Cloud** : URL HTTPS d'une API compatible OpenAI, modèle, clé API, et consentement. Un second
  consentement est demandé à chaque analyse ; « Voir les données envoyées » montre la charge exacte
  (déjà expurgée).

L'assistant explique, résume et propose des vérifications. Il ne modifie ni la gravité ni le score
et n'exécute aucune commande.

## Centre de réparation

1. Depuis un constat, **Préparer l'action** (ou choisir une action du catalogue).
2. Lire l'aperçu : description, impacts, réversibilité, commande exacte, estimation.
3. Cocher **J'approuve cette action**, puis **Exécuter** (authentification administrateur) ou
   **Simuler**. **Refuser** est journalisé.
4. Un contrôle post-action est affiché et enregistré.

Pour un technicien : relancer un diagnostic après l'intervention puis **Historique › Comparer**
(constats résolus, nouveaux, persistants, évolution du score).

## Rapports

**Rapports** : export PDF (résumé, couverture, preuves, recommandations, limites, versions) et
JSON (session complète + mesures brutes). Les fichiers restent locaux ; le partage est volontaire.

## Données et confidentialité

Tout est stocké dans `~/.local/share/ubuntu-doctor-ai/`. Rétention configurable ; suppression
complète dans **Paramètres**.
